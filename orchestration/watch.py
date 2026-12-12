"""Following the live output of what is running in a repository, for `l5-watch`.

`l5-watch` prints, as it happens, what every run of the repository records,
what its agents say and do and what its test suite prints, and what every
`l5-inspect` is doing, each line opening with the date and time it happened
and then the story or the inspection it came from. This module is all of it
but the arguments: what is running, what is read for each, and the lines in
the order they are printed. It writes nothing, in any working tree or git
directory.

**What is running is asked of locks.** A run holds its story's run lock for as
long as its process lives, and an `l5-inspect` the inspection lock of the tree
it inspects, so a look at each (`exclusive_lock.look`, which keeps nothing)
says what is going whatever the files on disk say. The runs are the run locks
in the repository's common git directory that are held, and one whose lock
cannot be read is taken at the status it recorded. Where no status can be read
either, a run being followed goes on being followed until its lock or its
state can be read, and one that is not is not taken to be going. The
inspections are the working trees whose inspection lock is held. Where that
lock cannot be read at a look, an inspection is taken at what it recorded too,
which is its log: one being followed goes on being followed unless the log,
read at that look, holds its ending, and one not followed yet is found at the
first look that can read the lock. An inspection a run makes is part of that
run and is followed with it.

**A look costs no git command unless something has appeared** — a run, an
inspection or a working tree it had not seen. The working trees are listed by
git once, and again when the common git directory's own listing of them shows
one that is new; where each tree's inspection lock lives is asked once for
each. A tree that goes is forgotten, so one made again where it stood is new,
though no look fell between the two: git writes one file of a linked tree's
entry once, as it makes the tree, and a look that finds that file written at
another time has found another tree. Nothing in a tree that has gone or been
made again is read on from where the old one's files had been read to. A
listing git could not give is asked for again at the next look, and so is where
a lock lives where git could not be started to say. Everything else a look does
is to look at locks and read what has been added to the files it follows. The
tree the watch was started in may itself be removed while it goes; git is then
asked from the common git directory.

**The locks are looked at before the logs are read.** So a run found to have
ended has already written everything it will, and what is read after that look
is the last of it. A run's end is then said from the status it recorded. That
holds only until something else takes the lock, which it may do in the moments
between the look at the lock and the reading of the files. So a lock found
free is looked at again just before what its holder wrote last is read. An
`l5-inspect` that has taken it meanwhile is followed on once the end of the
one before it has been said, and is not said to have ended itself. A story
being run again is followed on too, and the events printed say how the run
before ended where that run recorded it: one that was killed recorded nothing.

**A look prints nothing until it has read everything** it will and worked out
what has ended. Printing lasts for as long as nobody reads what is printed, as
a paused terminal or a pager holds it, and a look that stood still partway
would go on from what it had found before. So whatever starts, ends or is
written while the lines wait to be read is met by the next look, as what
happens between two looks is.

**What is read for a run** is its events.log, its own log, the inspection log
of its tree and the copy of what its suite prints. A run already going when the
watch begins is joined near the end of them: the last few events, and the last
few lines of whichever log was written last. One of them that could not be
read then, or could not be looked for, is joined in the same way at the first
look that can read it, and is never read out from its beginning. A run that
starts while the watch goes is read from where its files stood before it
started, and one that ended and starts again from the last place read, so
nothing it writes is missed or printed twice. Each file is opened, read a
piece at a time and closed within one look, because on Windows a run cannot
replace a file somebody holds open. A line is printed once it is finished: the
bytes after the last line feed are kept until the rest of the line arrives.

**Whose a tree's inspection log is** has to be worked out, because every
inspection made in the tree, by `l5-inspect` or by a run, appends to the one
file. The lock of a run, and of an `l5-inspect`, has a file whose time is when
its process took it, and the two are refused beside each other in one tree. So
where the log was last written before that time, nothing in it is what is
followed now, and it is passed over. A lock's file that the system will not let
its holder date keeps the time it had, and what went before is then judged by
that older time. For a run the time gone by is the one its lock's file carried
as the watch began to follow it, because the story may be run again, and the
file dated anew, before the run's tree has been found. The time an
`l5-inspect` took its lock also tells it from the next in its tree, so the end
of the first is said even where no look found the lock free between them. Where
a run and an `l5-inspect` have both written there since the last look, what
each writes first tells them apart: an `l5-inspect` marks its beginning, and a
run opens each turn of its own inspection with the change it made
(`story_inspection.ORIGIN`), which no `l5-inspect` does. So though one ended
and the other began between two looks, no line is printed for one that did not
write it.

**Within one look** the lines are put in the order they were written as far as
that can be known: what an agent or a suite wrote before anything new began,
then the run's new events, then what was written after something new began.

**What an agent's log means is not known here.** A renderer is handed in, one
for each log, and every line that is not the harness's own goes to it. It
gives what the line says and the moment the record says it was written, where
it says one. The harness's own lines in those logs are the ones that open each
agent's turn and each run of the suite, the ones an `l5-inspect` marks its
beginning and its ending with, and the list a run's inspection writes of the
files it did not read, which is shown as one line.

**Every line opens with when it happened**, in brackets, in the date-and-time
form `local_time` declares and in local time, and then with the name of what
it is about. An agent's line takes the moment its record carries, where local
time can show it, and every line made from one record takes the same. An
event's line takes the opening its line in events.log has, exactly as written
there, moved to the front; each further line of an event that runs over
several carries no time, and is set out by blank space as wide as one, so its
name stands where the names around it stand. Any other line made from what a
file holds — what a suite prints, an agent's line whose record carries no
time or one local time cannot show, as Windows' cannot a moment before 1970
or after 3000, a line the harness wrote there — takes the time the file had
last been written as the read that gave it began, or the time of that read
where that is earlier, on joining as when reading onward. So what piled up
while the lines waited to be read, or while a file could not be read, is never
dated as new. The watch's own lines — that something is followed, where a run
works, that something ended or is still going, that nothing is running, that
something could not be read — take the time they are said, by the clock the
watch is given.

**What cannot be read is said once and costs only itself.** A file that is
missing is one that has not been written yet, and is tried again at the next
look without a word; one that cannot be read is named once and tried again
too. The end of a run or an inspection waits a few looks for such a file, so
that where it can be read again by then the last of what was written there is
printed before the end is said. An inspection's log that has gone by the time
its end is said, as it has where its working tree was removed, is not waited
for: what the inspection found, unless that had been read already, is said to
be unknown.

Nothing printed carries a control character or an escape sequence, whoever
wrote it: `printable` sees to every line on its way out.
"""
from __future__ import annotations

import errno
import os
import re
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path
from typing import Callable, Iterator, Protocol

import agent_runner
import claude_log
import exclusive_lock
import harness_config
import inspection
import local_time
import plan_approval
import run_status
import story_coordinator
import story_inspection
import story_lookup
import worktrees

PROCESS = "l5-watch"

#: How long the watch waits between one look and the next.
LOOK_SECONDS = 1.0

#: How long something shows nothing new before a line says it is still going,
#: and how long after that line the next one comes while the silence lasts.
QUIET_SECONDS = 120
QUIET_AGAIN_SECONDS = 300

#: How many of a run's last events, and of the last lines of the log written
#: last, are printed on joining something already going.
JOINED_EVENTS = 5
JOINED_LINES = 5

#: How much of the end of a file is looked through for those: its last
#: `JOIN_EVENT_LINES` lines for the events, which may be several lines each,
#: and its last `JOIN_RECORDS` for a log, most of whose records say nothing to
#: a person, and no more of either once `JOIN_BYTES` have been read.
JOIN_EVENT_LINES = 50
JOIN_RECORDS = 400
JOIN_BYTES = 4 * 1024 * 1024

#: How many looks may find a file shut before the end of what wrote it is said
#: without the last of it.
UNREAD_LOOKS = 5

#: The file git writes in a linked working tree's entry, in the common git
#: directory, once and as it makes the tree, so its time says which tree made
#: at a path is the one standing there.
MADE_WITH_THE_TREE = "commondir"

#: The most of what something last said that a line saying it is still going
#: repeats.
DOING_CHARS = 200

#: What is said while nothing is running.
NOTHING_RUNNING = "nothing is running here; watching for what starts"
NO_INSPECTION_RUNNING = "no inspection is running here; watching for one that starts"


class Renderer(Protocol):
    """What turns the lines of an agent's log into lines a person reads."""

    def timed_lines(self, written: str) -> tuple[list[str], float | None]:
        """What one line of the log says, which may be nothing, and the moment
        it says it was written, in seconds since the epoch, or None where it
        says none."""


#: What makes a renderer for one log, given the tree its agent works in.
MakeRenderer = Callable[[Path], Renderer]


# --------------------------------------------------------------------------
# The harness's own lines in the logs
# --------------------------------------------------------------------------


def _pattern(template: str, **fields: str) -> re.Pattern:
    """`template` as a pattern, each of its fields read by the one given."""
    read = re.escape(template)
    for name, pattern in fields.items():
        read = read.replace(re.escape(f"{{{name}}}"), f"(?P<{name}>{pattern})")
    return re.compile(read)


#: The line the agent runner opens each agent's turn with, and the line each
#: run of the suite opens its part of the suite's copy with.
_STAGE = _pattern(agent_runner.TURN_OPENING, stage=".*")
_SUITE = _pattern(story_coordinator.SUITE_BEGAN, when=".*")

#: What a run's own inspection is of, which the line opening each of its turns
#: names. An `l5-inspect` names a part of the tree there, or the whole of it.
_A_RUNS_CHANGE = _pattern(story_inspection.ORIGIN, story_id=".*")

#: The line `story_inspection.write_detail` heads the list of files an
#: inspection did not read with. The list is the lines that follow it, up to
#: the blank line the next section of the log opens with.
_UNREAD = re.compile(
    f"===== (?P<position>{'|'.join(map(re.escape, inspection.POSITIONS))}) "
    "inspection: .* =====")

#: What each name in that list opens with. A list may be longer than joining a
#: log reads, so a name may be met with its heading out of sight.
_UNREAD_NAMES = ("trimmed to the file cap: ", "left out of scope: ")


def _bare(line: str) -> str:
    """`line` without the spacing around it where it may be one of these, and
    nothing where it cannot be, so a record of millions of characters is not
    looked through for one."""
    return line.strip() if line.startswith("=====") else ""


def _opened_by_a_run(stage: str) -> bool:
    """Whether a run opened the turn of `stage`, in a tree's inspection log,
    for an inspection of its own."""
    return _A_RUNS_CHANGE.fullmatch(stage.partition(":")[2]) is not None


# --------------------------------------------------------------------------
# What reaches the terminal
# --------------------------------------------------------------------------

#: Escape sequences, whole: the ones that carry text of their own up to a
#: terminator, the ones that carry parameters, and the short ones. The second
#: alternative of each opening is its one-character form.
_ESCAPES = re.compile(
    r"(?:\x1b[\]PX^_]|[\x90\x98\x9d-\x9f])[^\x07\x1b\x90-\x9f]*(?:\x07|\x1b\\|\x9c)"
    r"|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"
    r"|\x1b[ -/]*[0-~]")
_SPACING = re.compile("[\t\n\x0b\x0c\r\x1c-\x1f\x85\u2028\u2029]")
_CONTROLS = re.compile(
    "[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f"
    "\u202a-\u202e\u2066-\u2069]")
_SURROGATES = re.compile("[\ud800-\udfff]")
UNKNOWN_CHARACTER = "\ufffd"

#: How every line printed opens: the time it is given, in brackets, as
#: `append_event` opens each line of events.log. It is spelled here once, and
#: reads an event's own opening as it writes every other line's.
OPENING = "[{when}] "
_OPENING = _pattern(OPENING, when=".*?")


def _showable(moment: float) -> bool:
    """Whether `moment` can be written in local time, as `_opening` writes it:
    not where the system's local time cannot show it, as Windows' cannot a
    moment before 1970 or after 3000."""
    try:
        local_time.written(moment)
    except (OSError, OverflowError, ValueError):
        return False
    return True


def _opening(moment: float) -> str:
    """The opening of a line given `moment`, in local time."""
    return OPENING.format(when=local_time.written(moment))


def printable(text: str) -> str:
    """`text` as one line a terminal can be sent whatever wrote it.

    Escape sequences are taken out whole, a tab or any other spacing becomes a
    space, every other control character goes, the ones that reorder what is
    beside them included, and half a character becomes the sign for one that
    could not be read.
    """
    text = _CONTROLS.sub("", _SPACING.sub(" ", _ESCAPES.sub("", text)))
    return _SURROGATES.sub(UNKNOWN_CHARACTER, text).rstrip()


class NobodyReading(Exception):
    """What the watch prints is read by nobody any more."""


def print_line(line: str) -> None:
    """Print one line and hand it on at once, to whatever standard output is."""
    try:
        print(line, flush=True)
    except OSError as error:
        # A pipe nobody reads answers EPIPE, and on Windows EINVAL.
        if error.errno in (errno.EPIPE, errno.EINVAL, errno.ESHUTDOWN):
            raise NobodyReading from error
        raise


def _print_no_more() -> None:
    """Point standard output at nothing, so what it still holds for a reader
    that has gone is not tried again, and complained of, as the process exits."""
    try:
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, sys.stdout.fileno())
        os.close(nowhere)
    except (OSError, ValueError, AttributeError):
        pass


# --------------------------------------------------------------------------
# One file, read onward
# --------------------------------------------------------------------------


def _written(path: Path) -> int:
    """When the file at `path` was last written, or 0 where that cannot be
    said."""
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


class Log:
    """A file read onward from a place in it, a finished line at a time.

    `place` is where the next read begins. It is None where the file was there
    before the watch could look at it and has not been joined yet: it is then
    joined near its end before anything is read onward, because reading it
    from its beginning would print all it ever held. What has been read of a
    line that is not finished is held, so no byte is read twice however long
    the line. `refused` says whether the last try at it failed, `missing`
    whether the last read of what was added to it found no file there, and
    `stood` when it had last been written as that read began. `line_at` is
    where in the file the line `new_lines` gave last begins.

    `when` is the time, in seconds since the epoch, a line the last read or
    join gave is printed with where it carries none of its own that local time
    can show: when the file had last been written as that read began, or the
    time of the read by `clock` where that is earlier. So what was written
    before the read is never dated later than the read that found it.
    """

    def __init__(self, path: Path, place: int | None = 0,
                 clock: Callable[[], float] = time.time):
        self.path = path
        self.place = place
        self.refused = False
        self.missing = False
        self.stood = 0
        self.when = 0.0
        self.line_at = 0
        self._held: list[bytes] = []
        self._clock = clock

    def _looked_at(self) -> os.stat_result:
        """The file as a read of it begins, with `when` set for that read.
        Raises the `OSError` the system gave, `when` then left as it was."""
        now = self._clock()
        stands = self.path.stat()
        self.when = min(stands.st_mtime_ns / 1e9, now)
        return stands

    @property
    def joined(self) -> bool:
        """Whether there is a place in it to read onward from."""
        return self.place is not None

    def new_lines(self) -> Iterator[str]:
        """Every line finished since the last read, oldest first.

        Read in pieces of `run_status.PIECE_BYTES`, the file open only while
        one is read. A file that is not there yet has none. One that cannot be
        read raises the `OSError` the system gave, with its place kept, once
        the lines read before that have been given.
        """
        self.missing = False
        try:
            stands = self._looked_at()
            size, self.stood = stands.st_size, stands.st_mtime_ns
            self._taken_back(size)
            while self.place < size:
                with open(self.path, "rb") as log:
                    log.seek(self.place)
                    piece = log.read(min(run_status.PIECE_BYTES, size - self.place))
                if not piece:
                    return
                begins = self._after_last_line()
                self.place += len(piece)
                first, *rest = piece.split(b"\n")
                self._held.append(first)
                for part in rest:
                    line, self._held = b"".join(self._held), [part]
                    self.line_at, begins = begins, begins + len(line) + 1
                    yield line.decode("utf-8", "replace")
        except FileNotFoundError:
            self.missing = True

    def _taken_back(self, size: int) -> None:
        """Go back where the file is shorter than what was read of it.

        A write that fails partway is cut off again, which takes back the
        unfinished line held here. A file shorter than that is another file
        in this one's place, and is new from its beginning.
        """
        if size >= self.place:
            return
        after_last_line = self._after_last_line()
        self.begin_at(after_last_line if size >= after_last_line else 0)

    def _after_last_line(self) -> int:
        """Where the line that is not finished begins."""
        return self.place - sum(map(len, self._held))

    def begin_at(self, place: int) -> None:
        """Read on from `place`, letting go of any unfinished line held."""
        self.place, self._held = place, []

    def join(self, count: int) -> list[str]:
        """The last finished lines, at most `count`, read from the end of the
        file, with the place set after them. A file that is not there yet has
        none, and is read from its beginning once it is. Raises as
        `new_lines` does, with the file still to be joined."""
        try:
            self._looked_at()
            lines, place = run_status.last_lines(self.path, count, enough=JOIN_BYTES)
        except FileNotFoundError:
            lines, place = [], 0
        self.begin_at(place)
        return [line.decode("utf-8", "replace") for line in lines]

    def pass_over(self, since: int) -> bool:
        """Go to the end of the file where it was last written before `since`,
        and answer whether it was. Raises as `new_lines` does."""
        try:
            stands = self.path.stat()
        except FileNotFoundError:
            return False
        if stands.st_mtime_ns >= since:
            return False
        self.begin_at(stands.st_size)
        return True


# --------------------------------------------------------------------------
# What each file says
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Said:
    """One line to print about something followed.

    `text` stands after its name: an agent's line and a suite's set in from
    the ones the harness wrote, which is what `set_in` says. `opens` is
    whether something new began here, an agent's turn or a run of the suite.
    `at` is the moment the time the line opens with names: the one its record
    carries, where local time can show it, or, for any other line made from
    what a file holds, the `when` of the read that gave it. It is None for a
    line of the watch's own, which is given the time it is said.
    """

    text: str = ""
    set_in: bool = True
    opens: bool = False
    at: float | None = None


#: How an inspection is said to have ended where it wrote no ending, and where
#: whether it did cannot be known: its log could not be read, or is no longer
#: there to be, as it is not once its working tree has been removed.
UNFINISHED = Said("the inspection has ended without finishing", set_in=False)
UNREAD_END = Said("the inspection has ended, and what it found cannot be said, "
                  "because its log could not be read", set_in=False)


class Reader:
    """One of the files read for something followed, as lines to print."""

    def __init__(self, log: Log, shown: bool):
        self.log = log
        self._shown = shown

    def read(self, lines: Iterator[str] | list[str]) -> Iterator[Said]:
        """What the next lines of the file say."""
        raise NotImplementedError

    def pause(self, ending: bool = False) -> Iterator[Said]:
        """What is due at the end of a look, `ending` where nothing more is
        coming."""
        yield from ()

    def join(self) -> list[str]:
        """The last lines of the file that what is followed wrote, with the
        file to be read on from there. Raises as `Log.join` does."""
        return self.log.join(JOIN_RECORDS)

    def written(self) -> int:
        """When what is followed last wrote to the file, or 0 where it has
        not."""
        return _written(self.log.path)


class SuiteReader(Reader):
    """The copy of what a run's suite prints, as lines to print."""

    def read(self, lines: Iterator[str] | list[str]) -> Iterator[Said]:
        for line in lines:
            opening = _SUITE.fullmatch(_bare(line))
            if opening:
                line = f"began at {opening['when']}"
            # A blank line says nothing, so it is not one to print.
            text = f"suite: {line}" if self._shown and line.strip() else ""
            if text or opening:
                yield Said(text, opens=opening is not None, at=self.log.when)


class AgentReader(Reader):
    """A log agents write to, as lines to print, each saying whose it is.

    `speaker` names the agent whose lines are being read. It is taken from
    the line that opens each turn, and asked of `who` where a line comes
    before any such line has been read.
    """

    def __init__(self, log: Log, render: Renderer, shown: bool,
                 who: Callable[[], str]):
        super().__init__(log, shown)
        self._render = render
        self._who = who
        self.speaker = ""
        #: The list of unread files being read: its inspection's position and
        #: how many there have been.
        self._unread: list | None = None
        self._unread_grew = False

    def read(self, lines: Iterator[str] | list[str]) -> Iterator[Said]:
        for line in lines:
            turn = _STAGE.fullmatch(_bare(line))
            unread = _UNREAD.fullmatch(_bare(line))
            if self._unread is not None:
                if line.strip() and not turn and not unread:
                    self._unread[1] += 1
                    self._unread_grew = True
                    continue
                yield from self._list_ended()
            if turn:
                yield from self.turn(turn["stage"])
            elif unread:
                self._unread, self._unread_grew = [unread["position"], 0], True
            elif not line.startswith(_UNREAD_NAMES):
                # A name met outside its list is one whose heading was out of
                # sight, or whose list has been said: nobody's words.
                yield from self.line(line)

    def turn(self, stage: str) -> Iterator[Said]:
        """An agent's turn opens. The run's events say so, so this does not."""
        self.speaker = stage.partition(":")[0]
        yield Said(opens=True)

    def line(self, line: str) -> Iterator[Said]:
        """What one line of the log says, each line of it at the moment its
        record carries where local time can show it, or at the time of the
        read where it carries none or one local time cannot show."""
        # A blank line is the one the harness sets its own lines off with.
        if not self._shown or not line.strip():
            return
        said, moment = self._render.timed_lines(line)
        at = (moment if moment is not None and _showable(moment)
              else self.log.when)
        for one in said:
            self.speaker = self.speaker or self._who()
            yield Said(f"{self.speaker}: {one}", at=at)

    def pause(self, ending: bool = False) -> Iterator[Said]:
        """What is due at the end of a look: the list of unread files, once a
        whole look has added nothing to it or nothing more is coming."""
        if self._unread is not None and (ending or not self._unread_grew):
            yield from self._list_ended()
        self._unread_grew = False

    def _list_ended(self) -> Iterator[Said]:
        (position, count), self._unread = self._unread, None
        yield Said(
            f"the {position} inspection did not read {count} "
            f"file{'' if count == 1 else 's'}, which {self.log.path} names",
            set_in=False, at=self.log.when)


class TreeInspectionReader(AgentReader):
    """A tree's inspection log, read for one thing that inspects the tree: the
    run working in it, or an `l5-inspect`.

    Every inspection of the tree appends to the one log. `since` is when what
    is followed took its lock. Nothing else writes here while it holds it, so
    a log last written before then holds nothing of its, however long the log
    is and whatever stands at its end.
    """

    def __init__(self, log: Log, render: Renderer, shown: bool, since: int = 0):
        super().__init__(log, render, shown, lambda: "inspector")
        self.since = since

    def written(self) -> int:
        when = super().written()
        return when if when >= self.since else 0

    def join(self) -> list[str]:
        if self.log.pass_over(self.since):
            return []
        return self.its_own(super().join())

    def its_own(self, records: list[str]) -> list[str]:
        """The end of `records`, the last lines of a log written since
        `since`, that is certainly what is followed's."""
        raise NotImplementedError


class RunInspectionReader(TreeInspectionReader):
    """A tree's inspection log, read for the run working in the tree.

    An `l5-inspect` made in the same tree before the run wrote to the same
    log, and what it wrote is not the run's. Where the log was last written
    before the run took its lock all of it is passed over. Where the run has
    written there by the time it is first read, what an `l5-inspect` wrote
    stands between the two marks it made, so what lies between them is passed
    over: `another` is whether what is being read is such an inspection's. One
    that died left no second mark, so a turn a run opened ends that too, and
    what follows it is the run's whatever stood before it. Nothing else ends
    it, however many looks that takes: every inspection a run makes opens its
    turn that way, and an `l5-inspect` may have begun in the tree before a
    look finds that the run has ended.
    """

    another = False

    def its_own(self, records: list[str]) -> list[str]:
        """What follows the last line that opens a turn. A run writes nothing
        here before it opens one, so that turn is the run's, and where none is
        among `records` it is further back and they all are."""
        opened = [at for at, line in enumerate(records)
                  if _STAGE.fullmatch(_bare(line))]
        return records[opened[-1]:] if opened else records

    def line(self, line: str) -> Iterator[Said]:
        mark = inspection.read_mark(_bare(line))
        if mark is not None:
            # What stands before a mark is not the run's going on, so it opens
            # something new.
            self.another = mark.act == inspection.BEGAN
            yield Said(opens=True)
        elif not self.another:
            yield from super().line(line)

    def turn(self, stage: str) -> Iterator[Said]:
        if _opened_by_a_run(stage):
            self.another = False
        if not self.another:
            yield from super().turn(stage)


class InspectionReader(TreeInspectionReader):
    """A tree's inspection log, read for the `l5-inspect` going in the tree.

    `begun` is whether the beginning of the inspection being read has been
    written, and `ended` what it said it found and filed, or None until it has
    said so. `run_since` is where in the log the first turn a run opened since
    that beginning stands, which says the inspection was over by then, or None
    where none has been met. What is read is this inspection's only between
    its beginning and whichever of those comes first: a run may have inspected
    the tree before it, or after it was killed, and written to the same log.

    One inspection may follow another between two looks, so a beginning read
    while another's is open says that other's end first. `beginnings` counts
    the ones read, and `began` is the one a log was joined after, where it was
    in sight.
    """

    begun = False
    ended: str | None = None
    run_since: int | None = None
    beginnings = 0
    began: inspection.Mark | None = None

    @property
    def writing(self) -> bool:
        """Whether what is read next is this inspection's."""
        return self.begun and self.ended is None and self.run_since is None

    def join(self) -> list[str]:
        self.began, self.begun, self.run_since = None, False, None
        return super().join()

    def its_own(self, records: list[str]) -> list[str]:
        """What follows the last beginning, which is the first thing an
        `l5-inspect` writes.

        Where a turn a run opened comes after it, this inspection has written
        nothing yet. Where neither is among `records` the beginning is further
        back and they all are this inspection's. There may then be none of
        them, the last being too long to read back over, so whether it has
        begun is asked of the place the log is read on from.
        """
        self.begun = self.log.place > 0
        for at in range(len(records) - 1, -1, -1):
            line = _bare(records[at])
            turn = _STAGE.fullmatch(line)
            if turn and _opened_by_a_run(turn["stage"]):
                self.begun = False
                return []
            mark = inspection.read_mark(line)
            if mark is not None and mark.act == inspection.BEGAN:
                self.began = mark
                return records[at + 1:]
        return records

    def line(self, line: str) -> Iterator[Said]:
        mark = inspection.read_mark(_bare(line))
        if mark is None:
            if self.writing:
                yield from super().line(line)
        elif mark.act == inspection.ENDED:
            self.ended = mark.said
        else:
            if self.begun:
                yield self.ending()
            self.begun, self.ended, self.run_since = True, None, None
            self.beginnings += 1
            yield Said(beginning(mark), set_in=False, opens=True, at=self.log.when)

    def ending(self) -> Said:
        """That the inspection being read has ended, with what it said it
        found where it said so. What is read after this is another's."""
        found, self.ended, self.begun = self.ended, None, False
        return UNFINISHED if found is None else Said(
            f"the inspection has ended: {found}", set_in=False)

    def turn(self, stage: str) -> Iterator[Said]:
        """An inspection records no events, so the scope each turn is over is
        said from the line that opens it."""
        if self.run_since is None and _opened_by_a_run(stage):
            self.run_since = self.log.line_at
        if not self.writing:
            return
        yield from super().turn(stage)
        over = stage.partition(":")[2]
        if over:
            yield Said(f"inspecting {over}", set_in=False, at=self.log.when)


def beginning(mark: inspection.Mark) -> str:
    """When an `l5-inspect` began and what it is inspecting, in words."""
    return f"began at {mark.when}, over {mark.said}"


# --------------------------------------------------------------------------
# What is followed
# --------------------------------------------------------------------------


@dataclass
class Followed:
    """Something being followed: its name, and what it last said and when.

    `doing_or_before` is whether `doing_since` is only the latest that what it
    last said can have been written, which may have been earlier. `waited` is
    how many looks its end has waited for a file of its that could not be
    read.
    """

    name: str
    shown_at: float = 0.0
    quiet_at: float | None = None
    doing: str = ""
    doing_since: float | None = None
    doing_or_before: bool = False
    waited: int = 0


@dataclass
class Run(Followed):
    """One story's run: the folder it records itself in and the files read.

    `there_before` is whether the files of a folder not found yet may have
    been there before the watch could look for them, so that they are joined
    near their ends once they are found and not read out from their
    beginnings. `taken` is when its process took its story's lock, by the time
    the lock's file carried as the watch began to follow it, or 0 where that
    could not be read. `inspected` is the one of `readers` that reads the
    inspection log of its tree.
    """

    story_id: str = ""
    there_before: bool = False
    taken: int = 0
    folder: run_status.RunFolder | None = None
    events: Log | None = None
    readers: list[Reader] = field(default_factory=list)
    inspected: RunInspectionReader | None = None


@dataclass
class Inspecting(Followed):
    """One `l5-inspect`, by the tree it inspects, and when it took the lock of
    that tree, which tells it from the next to take it, or 0 while that has
    not been read."""

    tree: Path = Path()
    lock: Path = Path()
    taken: int = 0
    reader: InspectionReader | None = None


class Watch:
    """Everything running in a repository, followed one look at a time.

    `target_root` is any working tree of the repository. `only` is the one
    story followed where one was named. `inspections_only` follows the
    inspections and no run, and `events_only` leaves out what agents and
    suites print. `renderer` makes what renders an agent's log, `say` prints a
    line and `clock` is the time, each handed in so a test supplies its own.
    """

    def __init__(
        self,
        target_root: Path,
        config: dict,
        *,
        renderer: MakeRenderer = claude_log.Renderer,
        only: str = "",
        inspections_only: bool = False,
        events_only: bool = False,
        say: Callable[[str], None] = print_line,
        clock: Callable[[], float] = time.time,
    ):
        self._root = target_root
        self._config = config
        self._renderer = renderer
        self._only = only
        self._inspections_only = inspections_only
        self._shown = not events_only
        self._print = say
        self._clock = clock
        common, problems = worktrees.common_git_dir(target_root)
        if common is None:
            raise WatchError(
                f"what is running here cannot be found, because the "
                f"repository's common git directory cannot be: "
                f"{'; '.join(problems)}")
        self._common = common
        #: Every working tree, as git lists them with the branch each is on,
        #: and where each one's inspection lock lives.
        self._trees: list[tuple[Path, str]] = []
        self._locks: dict[Path, Path] = {}
        #: When git made each one whose lock is known, or 0 where that has not
        #: been read, as it never is of the primary, which keeps no such file.
        self._made: dict[Path, int] = {}
        #: Whether this look has asked git for them, which is enough for one
        #: look; whether they are still to be listed, because git has not been
        #: asked or could not say; whether they ever have been; and whether
        #: git is to be asked again where one's lock lives, because it could
        #: not be started.
        self._listed = False
        self._unlisted = True
        self._ever_listed = False
        self._unasked = False
        #: The working trees the common git directory lists that are among
        #: them, by the name of each one's entry there, and the entries that
        #: are of none, each with when it last changed: one being made is
        #: listed before git can say where.
        self._placed: dict[str, Path] = {}
        self._unplaced: dict[str, int] = {}
        #: Every run seen, by story: the ones followed, and the places to
        #: read the rest from should they start.
        self._runs: dict[str, Run] = {}
        self._following: set[str] = set()
        #: Whether this look could look for the folder of every run followed.
        self._folders_looked_for = True
        #: Whether what runs are going has been found out yet. One already
        #: going when it first is, is joined.
        self._runs_known = False
        self._inspecting: dict[Path, Inspecting] = {}
        #: How long each tree's inspection log was at the last look that found
        #: its lock free and could look for the runs and for their folders, or
        #: where the part of it ends that belongs to an inspection followed
        #: there and over since. None where that is not known, and an
        #: `l5-inspect` found going there is then joined.
        self._logged: dict[Path, int | None] = {}
        self._problems: set[str] = set()
        #: The lines the look being made will print at its end, or None where
        #: none is being made.
        self._kept: list[str] | None = None
        self._looked = False
        self._idle = False
        #: Whether the one story followed has ended.
        self.finished = False

    # -- one look -----------------------------------------------------------

    def look(self) -> None:
        """Look once: find what is running, print what is new, say what ended.

        Every line is kept until the look has read everything, and they are
        then printed in order, however the look ended.
        """
        self._kept = []
        try:
            self._find_and_read()
        finally:
            kept, self._kept = self._kept, None
            for line in kept:
                self._print(line)

    def _find_and_read(self) -> None:
        """All of a look but the printing."""
        self._listed, self._folders_looked_for = False, True
        # The trees first, because a run whose lock cannot be read is taken at
        # the status recorded in its tree, which may have been made since the
        # last look.
        self._notice_new_trees()
        found = [] if self._inspections_only else self._runs_going()
        going = sorted(self._following) if found is None else found
        inspecting, logged, unread = (
            ({}, {}, set()) if self._only else self._inspections_going())
        # The one story named was going when the watch began, so it is joined
        # at the first look whatever has become of it since.
        starting = [self._only] if self._only and not self._looked else going
        for story_id in starting:
            if story_id not in self._following:
                self._or_say(story_id, lambda: self._start_run(story_id))
        for tree, place in inspecting.items():
            # One in a tree made again since this look noticed the trees is
            # left for the next, which finds that tree as the new one it is.
            if tree not in self._inspecting and not self._made_again(tree):
                self._or_say(tree, lambda: self._start_inspection(tree, place))
        for story_id in sorted(self._following):
            self._or_say(story_id, lambda: self._read_run(
                self._runs[story_id], ended=story_id not in going))
        # A run is read from no further on than where its tree's log stood
        # before the run was found going. So how long each log is now is kept
        # only once the runs have been read, because the tree of one being
        # followed already may have been found at this look. And it is not kept
        # where the runs, or the folder of one being followed, could not be
        # looked for, because one found at a later look may have written by
        # now. It is kept before the inspections are read, because the end of
        # one sets it to where that inspection's log was read to, or to where
        # a run has written there since.
        if found is not None and self._folders_looked_for:
            self._logged.update(logged)
        for tree in sorted(self._inspecting):
            self._or_say(tree, lambda: self._read_inspection(
                tree, going=None if tree in unread else tree in inspecting))
        self._say_nothing_is_running()
        self._looked = True
        self._runs_known = self._runs_known or found is not None

    def _or_say(self, what: object, act: Callable[[], None]) -> None:
        """Do one thing of a look, or say why the system would not let it be
        done, so what one thing met costs only itself."""
        try:
            act()
        except OSError as error:
            self._problem(f"{what} could not be followed: {error}")

    def is_going(self, story_id: str) -> bool:
        """Whether the run of `story_id` is going, by one look at its lock."""
        return self._goes(
            story_id, story_coordinator.look_at_run(self._common, story_id))

    def running(self) -> list[str]:
        """What is running now, each by its name, printing only what could
        not be read."""
        self._notice_new_trees()
        going, _, _ = self._inspections_going()
        return [
            self._name(story_id) for story_id in self._runs_going(every=True) or ()
        ] + [self._inspection_name(tree) for tree in going]

    def _runs_going(self, every: bool = False) -> list[str] | None:
        """The stories whose runs are going, and, at the first sight of one
        that is not, where its files stand. None where the runs could not be
        looked for.

        Its lock is looked at again once they are measured, because a run that
        started in between may have written some of what was measured. It is
        one already going, and not one whose files are known up to its start.
        """
        if self._only and not every:
            return [self._only] if self.is_going(self._only) else []
        try:
            looks = story_coordinator.look_at_runs(self._common)
        except OSError as error:
            self._problem(f"the runs could not be looked for in {self._common}: "
                          f"{error}")
            return None
        going = []
        for story_id, look in looks.items():
            if self._goes(story_id, look):
                going.append(story_id)
            elif story_id not in self._runs:
                standing = self._as_it_stands(story_id)
                if self.is_going(story_id):
                    going.append(story_id)
                else:
                    self._runs[story_id] = standing
        return going

    def _goes(self, story_id: str, look: exclusive_lock.Look) -> bool:
        """Whether a run is going, from a look at its lock.

        Where the look could not say, the run is taken at the status it
        recorded. Where no status can be read either, nothing says that a run
        being followed has ended or that any other is going, so each is left
        as it was.
        """
        if look.answer != exclusive_lock.CANNOT_SAY:
            return look.answer == exclusive_lock.HELD
        if look.problem:
            self._problem(f"{look.problem}; its run is taken at the status it "
                          f"recorded")
        folder, _ = self._find_folder(story_id)
        state = run_status._try_load_state(folder.path) if folder else None
        if state is None:
            return story_id in self._following
        return story_coordinator.run_is_going(look, state.status)

    def _inspections_going(
        self
    ) -> tuple[dict[Path, int | None], dict[Path, int | None], set[Path]]:
        """The trees an `l5-inspect` is going in, each with how long its log
        was when none was; how long the log is now of every tree none is going
        in; and the trees whose lock could not be read, of which neither is
        known.

        The log is measured before the lock is looked at, so an inspection
        that takes the lock just after finds nothing of its own counted.
        """
        going, logged, unread = {}, {}, set()
        for tree in self._locks:
            size = self._size_of(inspection.findings_paths(tree, self._config)[1])
            goes = self._inspection_goes(tree)
            if goes is None:
                unread.add(tree)
            elif goes:
                going[tree] = self._logged.get(tree)
            else:
                logged[tree] = size
        return going, logged, unread

    def _inspection_goes(self, tree: Path) -> bool | None:
        """Whether an `l5-inspect` is going in `tree`, by one look at its
        lock, or None where that cannot be said.

        A lock with no file is one nothing has taken yet, except where an
        inspection is being followed in the tree: its file was there when the
        inspection was found, and goes only with the tree.
        """
        look = exclusive_lock.look(
            self._locks[tree], inspection.INSPECTION_LOCK_NAMED)
        if look.answer != exclusive_lock.CANNOT_SAY:
            return look.answer == exclusive_lock.HELD
        if look.problem:
            self._problem(look.problem)
        return None if look.problem or tree in self._inspecting else False

    @staticmethod
    def _size_of(path: Path) -> int | None:
        """How long the file at `path` is, 0 where there is none, or None
        where that cannot be said."""
        try:
            return path.stat().st_size
        except FileNotFoundError:
            return 0
        except OSError:
            return None

    # -- the working trees ----------------------------------------------------

    def _notice_new_trees(self) -> None:
        """List the working trees where there is one not seen yet, and forget
        the ones that have gone, or that others have been made in the place of.

        The common git directory holds an entry for each linked tree. One that
        git has not finished making has an entry before git can say where the
        tree is, so an entry no listed tree answers to is asked about again
        when it has changed, and not before.
        """
        entries = self._common / "worktrees"
        try:
            names = os.listdir(entries)
        except OSError as error:
            # Git takes the listing away with the last linked tree. Where the
            # common git directory is not there either, no tree has gone: the
            # disk has, as one over a network does for a moment.
            if isinstance(error, FileNotFoundError) and os.path.isdir(self._common):
                names = []
            else:
                self._problem(f"the working trees could not be looked for: {error}")
                names = [*self._placed, *self._unplaced]
        self._forget_trees({name for name, tree in self._placed.items()
                            if name not in names or self._made_again(tree)})
        # Read of each entry by itself, so one that goes as it is looked at
        # takes nothing from the others.
        unplaced = {name: _written(entries / name)
                    for name in names if name not in self._placed}
        if self._unlisted or self._unasked or any(
                self._unplaced.get(name) != when for name, when in unplaced.items()):
            self._list_trees()
        self._unplaced = {name: when for name, when in unplaced.items()
                          if name not in self._placed}

    def _made_again(self, tree: Path) -> bool:
        """Whether the working tree at this path is another than the one that
        was listed there, which was removed and this one made since.

        Told by when git made it, which costs a look at one file and no git
        command. A time that cannot be read says nothing, and the first that
        can be is taken for the listed tree's own.
        """
        if tree not in self._locks:
            return False
        made = _written(self._locks[tree].parent / MADE_WITH_THE_TREE)
        if not self._made.get(tree):
            self._made[tree] = made
        return made not in (0, self._made[tree])

    def _forget_trees(self, names: set[str]) -> None:
        """Let go of the trees that stood at these entries and of what was in
        them, so that one made again at the same path is seen as the new one
        it is and its files are read from their beginnings.

        An inspection being followed in one is over, and its log has gone with
        the tree, so it is said here to have ended, with what it found where
        that had been read. A run being followed may go on in a tree made
        again, so it is followed on and only the places in its files are let
        go of; one that is not being followed is forgotten, and is measured
        afresh at the next look.
        """
        for name in names:
            tree = self._placed.pop(name)
            self._trees = [one for one in self._trees if one[0] != tree]
            self._locks.pop(tree, None)
            self._made.pop(tree, None)
            self._logged.pop(tree, None)
            # A listing made just before this, as looking for one story's run
            # may make one, may be of the tree that stood here before.
            self._listed = False
            one = self._inspecting.pop(tree, None)
            if one is not None:
                self._say(one, UNREAD_END if one.reader.ended is None
                          else one.reader.ending())
            for run in list(self._runs.values()):
                if run.folder is None or run.folder.tree != tree:
                    continue
                if run.story_id in self._following:
                    run.there_before = False
                    self._open(run, run.folder)
                else:
                    del self._runs[run.story_id]

    @property
    def _repository(self) -> Path:
        """Where git is asked about the repository: the tree the watch was
        started in, or the common git directory once that tree has gone."""
        return self._root if self._root.is_dir() else self._common

    def _list_trees(self) -> None:
        """Ask git for the working trees, and where each new one's inspection
        lock lives, once in a look.

        Where git cannot give them the ones known stand, and it is asked again
        at the next look. So it is where git could not be started to say where
        a lock lives. Where it was started and could not say, it is not asked
        again until something else has appeared.
        """
        if self._listed:
            return
        self._listed, self._unasked = True, False
        why = "git gave none"
        try:
            trees = worktrees.working_trees(self._repository)
        except OSError as error:
            trees, why = [], str(error)
        self._unlisted = not trees
        if self._unlisted:
            self._problem(
                f"the working trees of the repository at {self._common} could not "
                f"be listed, so what goes on in one not known yet is not followed "
                f"until they can be: {why}")
        self._trees = trees or self._trees or [(self._root, "")]
        for tree, _ in self._trees:
            if tree in self._locks or not tree.is_dir():
                continue
            # A tree that has appeared since they were first listed had no log
            # before that. Of one that was there, nothing is known yet.
            self._logged.setdefault(tree, 0 if self._ever_listed else None)
            try:
                lock, problem = inspection.inspection_lock_path(tree)
            except OSError as error:
                lock, problem, self._unasked = None, str(error), True
            if lock is None:
                self._problem(f"an inspection of {tree} could not be looked for: "
                              f"{problem}")
                continue
            self._locks[tree] = lock
            entry = lock.parent
            if entry.parent.resolve() == (self._common / "worktrees").resolve():
                self._placed[entry.name] = tree
                self._made[tree] = _written(entry / MADE_WITH_THE_TREE)
        self._ever_listed = self._ever_listed or not self._unlisted

    def _home(self, story_id: str) -> Path | None:
        """The tree standing on the story's branch, from the trees listed."""
        branch = story_coordinator.story_branch(self._config, story_id)
        return next((tree for tree, on in self._trees if on == branch), None)

    def _name(self, story_id: str, folder: run_status.RunFolder | None = None) -> str:
        """The story as every command names it, from its artifact in the tree
        its run works in, or, before there is one, in the tree watched from or
        on its branch. Its number alone where the system would not let that be
        looked up."""
        tree = folder.tree if folder else self._home(story_id) or self._root
        try:
            return run_status.name_of(self._repository, self._config, story_id, tree)
        except OSError as error:
            self._problem(f"the brief of {story_id} could not be looked up, so "
                          f"it is named by its number alone: {error}")
            return story_id

    def _find_folder(self, story_id: str) -> tuple[run_status.RunFolder | None, bool]:
        """Where a run's folder is, and whether everywhere it might be could
        be looked in."""
        if self._unlisted:
            self._list_trees()
        try:
            folder, looked = run_status.find_run_folder(
                story_id, self._config, self._trees, self._home(story_id))
            for runs in looked:
                # Where the system will not let a directory be looked in, the
                # search above may have answered that the folder is not there.
                try:
                    os.stat(runs / story_id)
                except (FileNotFoundError, NotADirectoryError):
                    pass
        except OSError as error:
            self._problem(f"the run folder of {story_id} could not be looked "
                          f"for: {error}")
            return None, False
        return folder, not self._unlisted

    # -- following a run ------------------------------------------------------

    def _as_it_stands(self, story_id: str) -> Run:
        """A run that is not going, with its files to be read, should it
        start, from where they end now."""
        run = Run(name=story_id, story_id=story_id, there_before=True)
        self._find_its_folder(run)
        for log in self._logs(run):
            log.place = self._size_of(log.path)
        return run

    @staticmethod
    def _logs(run: Run) -> list[Log]:
        return [run.events, *(reader.log for reader in run.readers)] if run.events else []

    def _find_its_folder(self, run: Run) -> bool:
        """Read the run's files from the folder it has now, where that is not
        the one they are read from already. Answers whether the folder could
        be looked for everywhere it might be."""
        folder, sure = self._find_folder(run.story_id)
        if folder is not None and folder != run.folder:
            self._open(run, folder)
        elif folder is None and sure:
            run.folder = run.events = run.inspected = None
            run.readers = []
        run.there_before = run.there_before and not sure
        return sure

    def _open(self, run: Run, folder: run_status.RunFolder) -> None:
        """Read the run's files in `folder`, each from its beginning, or, where
        they may have been there before the watch could look, once it has been
        joined near its end."""
        place = None if run.there_before else 0
        run.folder = folder
        run.events = Log(folder.path / run_status.EVENTS_LOG, place, self._clock)
        own = Log(harness_config.run_log_path(folder.tree, self._config, run.story_id),
                  place, self._clock)
        run.inspected = RunInspectionReader(
            Log(inspection.findings_paths(folder.tree, self._config)[1], place,
                self._clock),
            self._renderer(folder.tree), self._shown)
        run.readers = [
            AgentReader(own, self._renderer(folder.tree), self._shown,
                        lambda: self._stage_writing(run.name, folder.path, own)),
            run.inspected,
            SuiteReader(Log(folder.path / story_coordinator.SUITE_COPY, place,
                            self._clock),
                        self._shown),
        ]

    def _pass_over_earlier_inspections(self, run: Run) -> None:
        """Have the inspection log of the run's tree read for the run from no
        further back than where the run's process began.

        What the log held at the look before the run was found going was there
        before that, and so was all of it where nothing has been written to it
        since the run took its lock.
        """
        if run.inspected is None or run.folder is None:
            return
        run.inspected.since = run.taken
        log = run.inspected.log
        if not log.joined:
            return
        stood = self._logged.get(run.folder.tree) or 0
        if stood > log.place:
            log.begin_at(stood)
        # An l5-inspect going there at the look before has ended since, and
        # what it wrote last comes before anything of the run's.
        run.inspected.another = run.folder.tree in self._inspecting
        try:
            log.pass_over(run.inspected.since)
        except OSError:
            log.place = None

    def _stage_writing(self, name: str, run_dir: Path, log: Log) -> str:
        """The stage whose agent was writing to the run's log when it was last
        written, or "agent" where the run's history does not say."""
        try:
            stage = run_status.stage_at(run_dir, _written(log.path) / 1e9)
        except (OSError, ValueError) as error:
            self._problem(f"which stage's agent is writing for {name} cannot be "
                          f"said until its next turn, because the run's history "
                          f"could not be read: {error}")
            stage = ""
        return stage or "agent"

    def _start_run(self, story_id: str) -> None:
        """Follow a run from here on, saying so."""
        # The tree it works in may have been made, or moved to its branch,
        # since the trees were listed.
        self._list_trees()
        run = self._runs.get(story_id)
        if run is None:
            run = self._runs[story_id] = Run(
                name=story_id, story_id=story_id, there_before=not self._runs_known)
        self._following.add(story_id)
        run.shown_at, run.quiet_at = self._clock(), None
        run.doing, run.doing_since = "", None
        run.waited = 0
        # Read here and not once its folder has been found, which may be looks
        # from now, with the story run again by then and its lock dated anew.
        run.taken = _written(
            self._common / story_coordinator.RUN_LOCK_TEMPLATE.format(
                story_id=story_id))
        sure = self._find_its_folder(run)
        run.name = self._name(story_id, run.folder)
        self._pass_over_earlier_inspections(run)
        if run.folder is not None:
            where = f" in {run.folder.tree}"
        elif sure:
            where = ", which has recorded nothing yet"
        else:
            where = ", whose folder could not be looked for yet"
        self._say(run, Said(f"following its run{where}", set_in=False))

    def _join_run(self, run: Run) -> None:
        """Print the end of what a run already going has written, of each of
        its files that has not been joined yet and can be read now, and read
        on from there."""
        if not run.events.joined:
            for line in _the_last_events(self._guarded(
                    run.events, lambda: run.events.join(JOIN_EVENT_LINES))):
                self._say_event(run, line)
        if all(reader.log.joined for reader in run.readers):
            return
        last = max(run.readers, key=lambda reader: reader.written())
        for reader in run.readers:
            if reader.log.joined:
                continue
            records = self._guarded(reader.log, reader.join)
            if reader is last:
                for said in _the_last_of(reader, records):
                    self._say(run, said)

    def _read_run(self, run: Run, ended: bool) -> None:
        """Print what a run has written since the last look, and how it ended
        where it has.

        `ended` is whether the look found that it had as it began, and more
        may have happened in the moments since. So where the run's tree has
        been made again since the look noticed the trees, nothing is read of
        it until the next look has noticed. And a run that had ended is looked
        at again before its files are read. Where its story is being run again
        it is followed on. Where it is not, how it ended is read then too,
        because the story may be running again by the time the last of those
        files has been read.
        """
        if run.folder is not None and self._made_again(run.folder.tree):
            return
        sure = self._find_where_it_works(run)
        self._folders_looked_for = self._folders_looked_for and sure
        ended = ended and not self.is_going(run.story_id)
        how = self._how_it_ended(run, sure) if ended else ""
        if run.events is not None:
            self._join_run(run)
            reading = [self._read(reader, ended) for reader in run.readers]
            opened = [self._say_until_something_opens(run, said) for said in reading]
            for line in self._guarded_lines(run.events):
                self._say_event(run, line)
            for opening, said in zip(opened, reading):
                for one in chain([opening] if opening else [], said):
                    self._say(run, one)
        if not ended:
            run.waited = 0
            self._say_still_going(run)
        elif not self._end_waits(
                run, not sure or any(log.refused for log in self._logs(run))):
            self._say(run, Said(how, set_in=False))
            self._following.discard(run.story_id)
            self.finished = self.finished or run.story_id == self._only

    @staticmethod
    def _end_waits(one: Followed, shut: bool) -> bool:
        """Whether the end of something is not to be said yet, because what
        may hold the last of what it wrote is `shut`. It is tried again at the
        next look, and where it stays shut it holds the end back until
        `UNREAD_LOOKS` looks have met it so."""
        if not shut:
            return False
        one.waited += 1
        return one.waited < UNREAD_LOOKS

    def _find_where_it_works(self, run: Run) -> bool:
        """Find the run's folder where it has none yet or may have another.

        A run makes its working tree and its folder after it takes its lock,
        and until it has, a folder another tree holds for the story is an
        earlier run's. Answers whether the folder could be looked for
        everywhere it might be.
        """
        home = self._home(run.story_id)
        if run.folder is not None and (home is None or run.folder.tree == home):
            return True
        before = run.folder
        sure = self._find_its_folder(run)
        if run.folder is not None and run.folder != before:
            self._pass_over_earlier_inspections(run)
            run.name = self._name(run.story_id, run.folder)
            self._say(run, Said(f"its run is working in {run.folder.tree}",
                                set_in=False))
        return sure

    def _how_it_ended(self, run: Run, sure: bool) -> str:
        """How a run ended, by the status it recorded. `sure` is whether its
        folder could be looked for."""
        if run.folder is None:
            return ("its run has ended, having recorded nothing" if sure else
                    "its run has ended, and how it ended cannot be said, "
                    "because its folder could not be looked for")
        state = run_status._try_load_state(run.folder.path)
        if state is None:
            return ("its run has ended, and how it ended cannot be said, "
                    "because its state could not be read")
        if state.status == story_coordinator.RUNNING_STATUS:
            return "its run has ended: its process has gone without recording how"
        return f"its run has ended: {state.status}"

    def _say_event(self, run: Run, line: str) -> None:
        """Print one line of a run's events, opening with the time it was
        recorded as events.log has it, and keep what it says the run is
        doing. An event whose words hold a line feed is several lines here,
        and only the first carries its time: each of the rest opens with
        blank space as wide as a time, so its name stands where the names
        around it stand."""
        when, opening, words = _stamped(line)
        if when is not None:
            run.doing, run.doing_since = words, min(when, self._clock())
        if line.strip():
            self._say(run, Said(words, set_in=False),
                      opening or " " * len(_opening(self._clock())))

    # -- following an inspection ------------------------------------------------

    def _inspection_name(self, tree: Path) -> str:
        """An inspection by its tree: the tree's own name, or where it is when
        another tree has the same name."""
        alike = sum(1 for other in self._locks if other.name == tree.name)
        return f"inspection ({tree.name if alike == 1 else tree})"

    def _start_inspection(self, tree: Path, place: int | None) -> None:
        """Follow an `l5-inspect` from here on, saying so.

        One that started since the last look is read from `place`, where the
        log stood before it. Where that is not known, as it is not of one
        already going at the first look, the log is joined near its end.
        """
        taken = _written(self._locks[tree])
        reader = InspectionReader(
            Log(inspection.findings_paths(tree, self._config)[1], place, self._clock),
            self._renderer(tree), self._shown, since=taken)
        one = Inspecting(name=self._inspection_name(tree), tree=tree,
                         lock=self._locks[tree], taken=taken, reader=reader,
                         shown_at=self._clock())
        self._inspecting[tree] = one
        last = self._join_inspection(one)
        began = f", which {beginning(reader.began)}" if reader.began else ""
        self._say_following(one, began)
        self._say_joined(one, last)

    def _say_following(self, one: Inspecting, began: str = "") -> None:
        self._say(one, Said(f"following the inspection of {one.tree}{began}",
                            set_in=False))

    def _join_inspection(self, one: Inspecting) -> list[Said]:
        """The last few lines of what an inspection already going has written,
        with its log to be read on from there. None where its log has a place
        to be read from already, or still cannot be read."""
        reader = one.reader
        if reader.log.joined:
            return []
        return _the_last_of(reader, self._guarded(reader.log, reader.join))

    def _say_joined(self, one: Inspecting, last: list[Said]) -> None:
        """Print lines that were in an inspection's log when it was joined.

        None of them can have been written after the log last was, so how long
        ago the inspection last said something is counted from then, and not
        from now. Where none is printed nothing is changed.
        """
        for said in last:
            self._say(one, said)
        written = one.reader.written() / 1e9
        if last and 0 < written < one.doing_since:
            one.doing_since, one.doing_or_before = written, True

    def _read_inspection(self, tree: Path, going: bool | None) -> None:
        """Print what an `l5-inspect` has written since the last look, and
        that it ended where it has.

        `going` is what the look found of its lock as it began, and None where
        the lock could not be read. It is then taken at what it has recorded,
        as a run is: it is going unless its log, read at this look, holds its
        ending. A lock that was free is looked at again before anything of it
        or of the log is read, because another may have taken it in the
        moments since.

        Where another has taken the lock since the last look, the one followed
        ended in between, whether or not this look finds the lock held. Its
        end is said, and from then on the other is the one followed. Where
        the time the one followed took the lock at could not be read, the
        first that can be is taken for it, and not for another's.

        Nothing is read of a tree made again since the look began, as
        `_read_run` has it.
        """
        if self._made_again(tree):
            return
        one = self._inspecting[tree]
        reader, beginnings = one.reader, one.reader.beginnings
        if going is False:
            going = self._inspection_goes(tree)
        taken = _written(one.lock)
        if not one.taken:
            one.taken = reader.since = taken
        another = taken not in (0, one.taken)
        if another:
            if not self._say_the_one_before_ended(one, taken):
                return
        else:
            if not reader.log.joined:
                last = self._join_inspection(one)
                if reader.began is not None:
                    last.insert(0, Said(beginning(reader.began), set_in=False,
                                        at=reader.log.when))
                self._say_joined(one, last)
            for said in self._read(reader, ending=going is False):
                self._say(one, said)
        if reader.beginnings > beginnings:
            # The one followed before any of these began may be long over, so
            # its time tells nothing any more. Whoever wrote a beginning that
            # has been read had the lock by then, so the time the lock carries
            # now is the one to go by, or the first that can be read. It may
            # also have begun since the lock was found free, in the moments
            # before the log was read, so that says nothing of it.
            one.taken = reader.since = _written(one.lock)
            going = going or None
        if going is None:
            going = reader.ended is None
        if going and another and not reader.begun:
            self._say_following(one)
        if going:
            one.waited = 0
            self._say_still_going(one)
            return
        # One that came and went between two looks and wrote nothing was never
        # said to be followed, so its end is not said either.
        if reader.begun or not another:
            if self._end_waits(one, reader.log.refused):
                return
            self._say(one, self._how_an_inspection_ended(one))
        del self._inspecting[tree]
        if tree in self._locks:
            # A run that has written to the log since may have begun after
            # this look found which were going, and what it wrote is then
            # still to be read for it.
            self._logged[tree] = (reader.log.place if reader.run_since is None
                                  else reader.run_since)

    @staticmethod
    def _how_an_inspection_ended(one: Inspecting) -> Said:
        """That the inspection followed has ended, with what it found where
        that has been read, once there is no more of its log to read.

        Where no ending of it has been read it did not finish, unless there is
        no knowing: its log could not be read, or has gone. One that is not
        there has gone where the inspection's beginning had been read from it
        or the tree has gone too, and otherwise was never written.
        """
        reader, log = one.reader, one.reader.log
        gone = log.missing and (reader.begun or not one.tree.is_dir())
        unknown = reader.ended is None and (log.refused or gone)
        said = reader.ending()
        return UNREAD_END if unknown else said

    def _say_the_one_before_ended(self, one: Inspecting, taken: int) -> bool:
        """Print the rest of what the inspection followed wrote and that it
        ended, where another took the tree's lock at `taken`, and follow that
        other in its place.

        What the other writes opens with its beginning, and the reader says
        the end of the one before it as it meets that. So the end is left to
        be said here only where the other has written nothing. False where the
        log could not be read and no beginning was met before that, which is
        tried again at the next look. Where one was, the reader has gone on
        from the one followed, and the rest is read for the other.
        """
        reader, log = one.reader, one.reader.log
        begun, beginnings = reader.begun, reader.beginnings
        rest = list(self._read(reader, ending=True))
        read = reader.beginnings - beginnings
        if not begun and read == 1 and log.stood >= taken and not log.refused:
            # The other has written, so the one beginning read is the other's,
            # and the one followed never wrote its own. Where the rest could
            # not be read it may be the one followed's after all.
            rest.insert(0, UNFINISHED)
        for said in rest:
            self._say(one, said)
        if log.refused and read:
            # The end of the one followed has been said, or is still to be
            # read and said as the next beginning is met.
            pass
        elif log.joined and self._end_waits(one, log.refused):
            return False
        elif log.refused or not log.joined:
            self._say(one, UNREAD_END)
            reader.begun, reader.ended, log.place = False, None, None
        elif not read or log.stood < taken:
            self._say(one, self._how_an_inspection_ended(one))
            # A log that has gone was taken away, and the one the other writes
            # is new from its beginning.
            log.begin_at(0 if log.missing else log.place)
        one.taken = reader.since = taken
        one.waited = 0
        return True

    # -- what is printed ----------------------------------------------------------

    def _read(self, reader: Reader, ending: bool) -> Iterator[Said]:
        yield from reader.read(self._guarded_lines(reader.log))
        yield from reader.pause(ending)

    def _guarded_lines(self, log: Log) -> Iterator[str]:
        """What has been added to a file, each line handed on as it is read,
        so a read that fails costs none of the lines before it. Nothing is
        read of a file still to be joined."""
        if not log.joined:
            return
        log.refused = False
        try:
            yield from log.new_lines()
        except OSError as error:
            self._refused(log, error)

    def _guarded(self, log: Log, join: Callable[[], list[str]]) -> list[str]:
        """What joining a file gives, or nothing where it could not be read."""
        log.refused = False
        try:
            return join()
        except OSError as error:
            self._refused(log, error)
            return []

    def _refused(self, log: Log, error: OSError) -> None:
        log.refused = True
        self._problem(f"{log.path} could not be read: {error}")

    def _say_until_something_opens(
        self, one: Followed, reading: Iterator[Said]
    ) -> Said | None:
        """Print what comes before something new opens, and give what opened
        it, which is printed after the events that say why."""
        for said in reading:
            if said.opens:
                return said
            self._say(one, said)
        return None

    def _say(self, one: Followed, said: Said, opening: str | None = None) -> None:
        """Print one line about something followed: its time, then its name,
        then what it says.

        The time is the moment `said` carries, or now for a line of the
        watch's own. `opening` is the line's opening where it comes with one,
        as an event's line does, and is printed as it is, though no words
        follow the name.
        """
        if not said.text and opening is None:
            return
        now = self._clock()
        if opening is None:
            opening = _opening(now if said.at is None else said.at)
        self._line(f"{one.name}{'    ' if said.set_in else '  '}{said.text}", opening)
        one.shown_at, one.quiet_at = now, None
        if isinstance(one, Inspecting):
            one.doing, one.doing_since = said.text, one.shown_at
            one.doing_or_before = False

    def _line(self, line: str, opening: str | None = None) -> None:
        """Print one line after `opening`, or after the time now where none is
        given, at the end of the look where one is being made and at once
        where none is."""
        if opening is None:
            opening = _opening(self._clock())
        line = printable(opening + line)
        if self._kept is None:
            self._print(line)
        else:
            self._kept.append(line)

    def _problem(self, problem: str) -> None:
        """Say once what could not be read."""
        if problem not in self._problems:
            self._problems.add(problem)
            self._line(f"{PROCESS}: {problem}")

    def _say_still_going(self, one: Followed) -> None:
        """Say that something is still going where it has shown nothing new for
        a while, with what it last said it was doing and how long ago, or at
        least how long ago where it may have been longer."""
        now = self._clock()
        if now - one.shown_at < QUIET_SECONDS:
            return
        if one.quiet_at is not None and now - one.quiet_at < QUIET_AGAIN_SECONDS:
            return
        one.quiet_at = now
        if not one.doing:
            silent = story_coordinator._figure(now - one.shown_at)
            self._line(f"{one.name}  still going, with nothing to show for {silent}",
                       _opening(now))
            return
        since = story_coordinator._figure(max(0.0, now - (one.doing_since or now)))
        if one.doing_or_before:
            since = f"at least {since}"
        doing = " ".join(one.doing.split())
        if len(doing) > DOING_CHARS:
            doing = f"{doing[:DOING_CHARS].rstrip()}…"
        self._line(f"{one.name}  still going, {since} since: {doing}", _opening(now))

    def _say_nothing_is_running(self) -> None:
        """Say that nothing is running when that has just become so."""
        idle = not self._following and not self._inspecting
        if idle and not self._idle and not self._only:
            self._line(NO_INSPECTION_RUNNING if self._inspections_only
                       else NOTHING_RUNNING)
        self._idle = idle


class WatchError(Exception):
    """Why nothing can be watched here."""


def _stamped(line: str) -> tuple[float | None, str, str]:
    """When the event `line` opens was recorded, its opening as written, and
    what it says; or None, no opening and the whole line where it opens with
    no time."""
    opened = _OPENING.match(line)
    when = local_time.read(opened["when"]) if opened else None
    if when is None:
        return None, "", line
    return when, opened[0], line[opened.end():]


def _the_last_events(lines: list[str]) -> list[str]:
    """The lines of the last few events among `lines`, each event whole."""
    opens = [at for at, line in enumerate(lines) if _stamped(line)[0] is not None]
    return lines[opens[-JOINED_EVENTS:][0]:] if opens else lines[-JOINED_EVENTS:]


def _the_last_of(reader: Reader, records: list[str]) -> list[Said]:
    """The last few lines to print of a log being joined.

    Only what follows the last thing that opened, where something did: whose
    the lines before it are cannot be told from here. A list of unread files
    standing at the end is said by the reading that follows in the same look,
    which finds whether any more of it has been written.
    """
    last: deque[Said] = deque(maxlen=JOINED_LINES)
    for said in chain(reader.read(records), reader.pause()):
        if said.opens:
            last.clear()
        if said.text:
            last.append(said)
    return list(last)


# --------------------------------------------------------------------------
# The command
# --------------------------------------------------------------------------


def follow(watching: Watch, wait: Callable[[float], None] = time.sleep) -> int:
    """Look, wait and look again until the one story named has ended."""
    while True:
        watching.look()
        if watching.finished:
            return 0
        wait(LOOK_SECONDS)


def _refuse_what_is_not_running(
    watching: Watch, target_root: Path, config: dict, story_id: str
) -> int:
    """Refuse a story that was named and is not running, saying what
    `l5-status` calls it and what is running now."""
    row = next((row for row in run_status.every_story(target_root, config)
                if row.story_id == story_id), None)
    running = watching.running()
    return story_coordinator.refuse(
        f"{PROCESS}: no run of {row.name if row else story_id} is going, so "
        f"there is nothing to follow:",
        [
            f"l5-status lists it as: {row.state}" if row
            else "no story this clone knows has that number",
            f"running now: {', '.join(running)}" if running
            else "nothing is running now",
        ],
        f"Name a story whose run is going, or give {PROCESS} no story to "
        f"follow everything that is running and what starts after.",
    )


def main(
    harness_root: Path,
    target_root: Path,
    key: str | None = None,
    story: str | None = None,
    *,
    inspections_only: bool = False,
    events_only: bool = False,
) -> int:
    """Watch until the run of the one story named ends, or until interrupted;
    the exit status.

    A story named is followed alone, and one that is not running is refused.
    An interrupt ends the watch with the harness's interrupted status, and an
    output nobody reads any more ends it quietly.
    """
    try:
        config = harness_config.load_config(target_root)
        named = story_lookup.named(
            PROCESS, key, story, harness_root, target_root, config)
        if named.refused is not None:
            return named.refused
        watching = Watch(target_root, config, only=named.story_id,
                         inspections_only=inspections_only, events_only=events_only)
        if named.story_id and not watching.is_going(named.story_id):
            return _refuse_what_is_not_running(
                watching, target_root, config, named.story_id)
        return follow(watching)
    except WatchError as error:
        print(f"{PROCESS}: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return plan_approval.INTERRUPTED_EXIT_CODE
    except NobodyReading:
        _print_no_more()
        return 0
