"""Independent validation for story-313 (brief #522): `l5-watch` follows the
live output of everything running in a repository, or of one story's run.

Following a run meant finding its working folder, tailing its files by hand,
one run at a time, and reading the agent's output as raw JSON. Written from
the story's acceptance criteria rather than from the implementation, over real
working trees, with each run and each inspection held by a process of its own:

  * **what is followed** — every run whose process is alive and every
    inspection going, from whichever tree the watch is started in, what starts
    later in a tree made since included, and a story whose run starts again;
  * **what is printed** — each event whole, once and in order, and what its
    agents, its own inspection and its suite write, each line saying whose it
    is; nothing before it is complete in its file, and nothing lost as a run
    ends;
  * **joining** — the last few events and the last few lines of whichever log
    was written last, from near the end of each, at the first look that can
    read it; and never an earlier inspection's, whatever it left behind;
  * **whose an inspection's words are** — a run's and an `l5-inspect`'s in one
    tree stand in one log, and each is printed once, under the name of the one
    that wrote it, though one ended and the other began between two looks;
  * **an end** — said by the status the run recorded, or that its process has
    gone, or by what an inspection found, once, though another inspection
    began before anybody looked and though a log was shut as it ended; and
    where the log went with the inspection's tree, with what it found unknown;
  * **what starts during a look** — after something was found to have ended and
    before the last of what it wrote is read: it is followed on, and is not
    said to have ended too;
  * **output that is paused** — printing lasts as long as nobody reads it, and
    what starts, ends or is written meanwhile is met by the next look, as what
    happens between two looks is: each line is printed once, under the name of
    what wrote it, and nothing is said of an inspection that came and went;
  * **a tree made again where another stood** — what is written there is
    printed from its first line, however long the old tree's files had been;
  * **quiet** — something still going that has shown nothing for a while is
    said to be, with what it last said and how long ago, or at least how long
    where an inspection said it before the watch joined it;
  * **one story, and the options** — a story named is followed alone until
    its run ends, and refused where it is not running;
  * **harmless** — nothing is written, no file is held open, no more of a log
    is read at once than a bound, and no git command is started without
    something new to ask about;
  * **what cannot be read** — is said once and costs only itself: what was
    going goes on being followed, and what is written meanwhile is printed
    once it can be read; and the tree the watch was started in can be removed
    without costing the rest;
  * **what reaches the terminal** — comes through whatever renderer is handed
    in, carries no control character, and is handed on as it is printed.

How it is driven. `Watched` makes one look at a time, with a clock the test
moves, and keeps what was printed, each line read past the date and time it
opens with (`past_the_time`), which fails a line opening with none. A test has
something happen in the middle of
a look as a lock is looked at (`as_the_watch_looks_at`), or as a line is
printed (`Watched.held_up_at`), by when the look has read everything it will.
`l5-watch`'s own entry is driven with the wait between looks replaced by what a
test has happen then, in this process or in one of its own (`L5_WATCH`). The
processes holding the locks are
`tests/test_a_story_is_not_run_twice_at_once.py`'s holders and the runs the
status listing's builders'; a test writes a run's files as the run would.

Every "not printed" here is asked of a watch that prints something else from
the same place in the same test, or sits beside the arrangement where the line
is printed.

Nothing here invokes a model, sleeps or reads a clock.
"""
from __future__ import annotations

import builtins
import errno
import json
import os
import signal
import sys
import unicodedata
from pathlib import Path

import pytest

import agent_runner
import claude_log
import conftest
import exclusive_lock
import git_process
import harness_config
import inspection
import local_time
import plan_approval
import run_status
import story_coordinator
import story_inspection
import watch
import worktrees

import test_a_story_is_not_run_twice_at_once as twice
from test_a_run_whose_process_has_gone_is_told_from_one_still_going import lock_of
from test_a_story_is_found_by_its_brief import STORY_OPTION, a_story_with_a_run
from test_a_story_is_not_run_twice_at_once import holders, holding  # noqa: F401 - a fixture used by name
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401 - fixtures used by name
    NOW,
    OTHER,
    STORY,
    a_planning_tree,
    a_run,
    an_approved_branch,
    config_of,
    git,
    offenders,
    record_state,
    repository,
    runs_of,
    snapshot,
    spawned,
    the_tree_of,
)
from test_the_status_says_how_long_each_story_has_been_where_it_is import stamp

L5_WATCH_SCRIPT = conftest.HARNESS_ROOT / "scripts" / "l5-watch"

RUNNING = story_coordinator.RUNNING_STATUS
COMPLETED = story_coordinator.COMPLETED_EXECUTION_STATUS

#: The brief each story of this module's was planned from, as its label, and
#: the story's name worked out from it as a person is shown it.
BRIEFS = {STORY: ("464", "#464"), OTHER: ("465", "#465"), "story-004": ("466", "#466")}
THIRD = "story-004"


def name_of(story_id: str) -> str:
    return f"{BRIEFS[story_id][1]} ({story_id})"


# --------------------------------------------------------------------------
# What a run and an inspection write, as they write it
# --------------------------------------------------------------------------


def append(path: Path, text: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as written:
        written.write(text.encode("utf-8") if isinstance(text, str) else text)


def words(text: str, **fields) -> str:
    """A line of an agent's log in which the agent says `text`."""
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "text", "text": text}]}, **fields}, ensure_ascii=False) + "\n"


def turn(stage: str) -> str:
    """The lines an agent's turn opens its part of a log with."""
    return f"\n{agent_runner.TURN_OPENING.format(stage=stage)}\n"


def suite_opening(when: float = NOW) -> str:
    return story_coordinator.SUITE_BEGAN.format(when=stamp(when)) + "\n"


def mark(act: str, said: str, when: float = NOW) -> str:
    """The line an `l5-inspect` marks its tree's log with."""
    return "\n" + inspection.INSPECTION_MARK.format(
        act=act, when=stamp(when), said=said) + "\n"


class Run:
    """A run of a story going in a process of its own: its lock held, its
    folder in its own tree, and its files for a test to write as it would."""

    def __init__(self, holders, root: Path, story_id: str, status: str = RUNNING):
        self.root, self.story_id, self.name = root, story_id, name_of(story_id)
        self.run_dir = a_story_with_a_run(root, story_id, *BRIEFS[story_id],
                                          status=status)
        self.tree = the_tree_of(root, story_id)
        config = config_of(root)
        self.events = self.run_dir / run_status.EVENTS_LOG
        self.log = harness_config.run_log_path(self.tree, config, story_id)
        self.suite = self.run_dir / story_coordinator.SUITE_COPY
        self.inspected = inspection.findings_paths(self.tree, config)[1]
        self.starts(holders)

    def starts(self, holders) -> None:
        self.process = holding(holders, "run", self.root, self.story_id)

    def event(self, said: str, when: float = NOW) -> str:
        """Record an event, and answer what is printed after the time and the
        name it opens with."""
        append(self.events, f"[{stamp(when)}] {said}\n")
        return said

    def is_in(self, stage: str) -> None:
        """Have its history say whose turn it is, as a run's does, for a
        watch that joins it past the line that opened the turn."""
        started = dict(event="stage-started", stage=stage, timestamp=stamp(NOW - 900))
        (self.run_dir / "execution-history.json").write_text(
            json.dumps([started]), encoding="utf-8")

    def inspects(self) -> str:
        """The lines it opens a turn of an inspection of its own with, naming
        the change it made, as no `l5-inspect` opens one."""
        return turn("inspector:" + story_inspection.ORIGIN.format(story_id=self.story_id))

    def records(self, status: str) -> None:
        record_state(self.run_dir, self.root, self.story_id, status=status)

    def ends(self, status: str = COMPLETED) -> None:
        self.records(status)
        self.process.let_go()

    def said(self, lines: list[str]) -> list[str]:
        return about(self.name, lines)


def past_the_time(line: str) -> str:
    """`line` read past the date and time it opens with: one in brackets that
    the declared form reads, and a space; or, on a further line of an event,
    blank space as wide, with what follows standing where it would stand after
    a time. Fails on a line opening with neither."""
    opening, closed, rest = line.partition("] ")
    if closed and opening[:1] == "[" and local_time.read(opening[1:]) is not None:
        return rest
    wide = len(f"[{stamp(NOW)}] ")
    assert line[:wide].isspace() and line[wide:wide + 1].strip(), (
        f"no date and time opens {line!r}")
    return line[wide:]


def about(name: str, lines: list[str]) -> list[str]:
    """What the lines opening with `name`, past their time, go on to say, in
    order."""
    return [line[len(name):].strip() for line in lines if line.startswith(f"{name} ")]


def inspector_under(name: str, lines: list[str]) -> list[str]:
    """What is printed under `name` as an inspection's agent's, in order."""
    speaker = "inspector: "
    return [line[len(speaker):] for line in about(name, lines)
            if line.startswith(speaker)]


class Watched:
    """`l5-watch` over one repository, a look at a time, by the test's clock.
    What it prints is kept read past the time each line opens with."""

    def __init__(self, root: Path, **options):
        self.now = NOW
        self.printed: list[str] = []
        self._held_up: list[tuple] = []
        self.watch = watch.Watch(root, config_of(root), say=self._print,
                                 clock=lambda: self.now, **options)

    def _print(self, line: str) -> None:
        line = past_the_time(line)
        self.printed.append(line)
        for held in [held for held in self._held_up if held[0] in line]:
            self._held_up.remove(held)
            held[1]()

    def held_up_at(self, text: str, act) -> None:
        """Have `act` happen as the next line holding `text` is printed, the
        lines after it waiting until it has, as they do for as long as nobody
        reads what is printed. The look has read everything by then, so what
        `act` does is there for the next one to meet."""
        self._held_up.append((text, act))

    def look(self) -> list[str]:
        """Look once, and answer what that printed."""
        before = len(self.printed)
        self.watch.look()
        return self.printed[before:]


# --------------------------------------------------------------------------
# What is followed
# --------------------------------------------------------------------------


@pytest.mark.parametrize("started_in", ["the primary checkout", "a run's own tree"])
def test_every_run_and_inspection_going_is_followed_from_any_tree_and_nothing_else(
        repository, holders, started_in):
    """Two runs and an inspection, each in a tree of its own, beside a run
    whose process has gone. Each is said to be followed, by the name every
    command gives it or as an inspection of its tree, and no line opens with
    anything else. Once every process has been killed, a watch of the same
    repository follows none of them."""
    going = [Run(holders, repository, story_id) for story_id in (STORY, OTHER)]
    gone = Run(holders, repository, THIRD)
    gone.process.killed()
    elsewhere = twice.another_working_tree(repository)
    inspecting = holding(holders, "inspection", elsewhere)
    root = repository if started_in == "the primary checkout" else going[0].tree

    lines = Watched(root).look()

    for run in going:
        [line] = run.said(lines)
        assert "following" in line and run.tree.name in line
    [line] = about(f"inspection ({elsewhere.name})", lines)
    assert "following" in line
    assert len(lines) == len(going) + 1, lines

    for process in (*[run.process for run in going], inspecting):
        process.killed()
    assert Watched(root).look() == [watch.NOTHING_RUNNING]


def test_what_starts_while_it_watches_is_followed_from_its_start_in_a_tree_made_since(
        repository, holders):
    """Nothing is running and no tree but the primary exists when the watch
    begins. What each writes from its first line is printed, not the last few
    of it: there was nothing to join."""
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]

    run = Run(holders, repository, STORY)
    recorded = [run.event(f"event number {number}")
                for number in range(watch.JOINED_EVENTS * 3)]
    append(run.log, turn("implementer") + words("The first words."))

    said = run.said(watched.look())
    assert "following" in said[0] and run.tree.name in said[0]
    assert said[1:] == [*recorded, "implementer: The first words."]

    elsewhere = twice.another_working_tree(repository)
    holding(holders, "inspection", elsewhere)
    log = inspection.findings_paths(elsewhere, config_of(elsewhere))[1]
    append(log, mark(inspection.BEGAN, "src/") + turn("inspector:src/")
           + words("Reading src first."))

    said = about(f"inspection ({elsewhere.name})", watched.look())
    assert "following" in said[0]
    assert any(stamp(NOW) in line and "src/" in line for line in said[1:]), said
    assert said[-1] == "inspector: Reading src first."


@pytest.mark.parametrize("hidden", [False, True], ids=[
    "its folder is found at the next look",
    "its folder cannot be looked for at the next look"])
def test_a_run_is_followed_from_before_it_has_made_its_tree(
        repository, holders, monkeypatch, hidden):
    """A run takes its lock before it makes its working tree and its folder.
    It is followed at once, and once it has made them what it wrote from its
    start is printed, under its full name, which its artifact gives. What an
    inspection of its own had said by the look that finds them is printed
    too, after the event, and though a look before that one could not look for
    the folder."""
    watched = Watched(repository)
    process = holding(holders, "run", repository, STORY)

    [line] = watched.look()
    assert line.startswith(STORY) and "following" in line

    run_dir = a_story_with_a_run(repository, STORY, *BRIEFS[STORY], status=RUNNING)
    tree = the_tree_of(repository, STORY)
    append(run_dir / run_status.EVENTS_LOG, f"[{stamp(NOW)}] workflow started\n")
    append(inspection.findings_paths(tree, config_of(repository))[1],
           turn("inspector:" + story_inspection.ORIGIN.format(story_id=STORY))
           + words("The first its inspection says."))
    lines = []
    if hidden:
        with monkeypatch.context() as patched:
            its_folder_cannot_be_looked_for(patched)
            lines += watched.look()
        assert not [line for line in lines if "workflow started" in line]
    lines += watched.look()

    said = about(name_of(STORY), lines)
    assert tree.name in said[0]
    assert said[1:] == ["workflow started",
                        "inspector: The first its inspection says."]
    assert watched.look() == []
    assert process.process.poll() is None


def test_nothing_is_lost_of_a_run_that_starts_while_the_runs_cannot_be_looked_for(
        repository, holders, monkeypatch):
    """It is resumed in the tree it had and goes straight to an inspection of
    its own, which has said something by a look that cannot look for the runs.
    The look after finds the run going, and prints that once."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]

    run.starts(holders)
    append(run.inspected, run.inspects() + words("The first its inspection says."))
    with monkeypatch.context() as patched:
        the_run_locks_cannot_be_listed(patched)
        assert run.said(watched.look()) == []
    said = run.said(watched.look())

    assert "following" in said[0]
    assert said[1:] == ["inspector: The first its inspection says."]
    assert watched.look() == []


def test_a_run_that_starts_again_is_followed_again_and_nothing_is_printed_twice(
        repository, holders):
    watched = Watched(repository)
    run = Run(holders, repository, STORY)
    first = run.event("the first run's event")
    append(run.log, turn("implementer") + words("The first run's words."))
    assert first in run.said(watched.look())
    run.process.killed()
    assert "ended" in run.said(watched.look())[-1]
    assert run.said(watched.look()) == []

    run.starts(holders)
    again = run.event("the second run's event")
    append(run.log, turn("tester") + words("The second run's words."))

    said = run.said(watched.look())
    assert "following" in said[0]
    assert said[1:] == [again, "tester: The second run's words."]


def test_a_run_that_had_stopped_and_is_resumed_is_read_from_where_its_files_stood(
        repository, holders):
    """It had stopped before the watch began, leaving more in each file than
    joining one prints, and is resumed while it is watched: what it writes
    from then on is printed, and nothing of what was there."""
    run = Run(holders, repository, STORY)
    for number in range(watch.JOINED_EVENTS * 3):
        run.event(f"earlier event {number}")
    append(run.log, turn("implementer") + words("Earlier words.") * watch.JOINED_LINES * 3)
    append(run.suite, suite_opening() + "earlier output\n" * watch.JOINED_LINES * 3)
    run.ends("escalated")
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]

    run.starts(holders)
    run.records(RUNNING)
    resumed = run.event("the run was resumed")
    append(run.log, turn("tester") + words("What it says since."))
    append(run.suite, suite_opening() + "what its suite prints since\n")

    said = run.said(watched.look())
    assert "following" in said[0]
    assert said[1:3] == [resumed, "tester: What it says since."]
    assert said[-1] == "suite: what its suite prints since"
    assert not [line for line in watched.printed if "arlier" in line]


def test_a_folder_an_earlier_run_left_in_another_tree_is_left_for_the_runs_own(
        repository, holders):
    """An earlier run of the story worked in the primary checkout, and left
    its folder there. The run now starting holds its lock before it has made
    a tree of its own, so that folder is the only one there is; once its tree
    is made, what it records there is printed from its first line."""
    earlier = record_state(runs_of(repository, config_of(repository)) / STORY,
                           repository, STORY, status="escalated")
    append(earlier / run_status.EVENTS_LOG, f"[{stamp(NOW - 900)}] an earlier event\n")
    story_coordinator.take_run_lock(repository, STORY).release()
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]

    holding(holders, "run", repository, STORY)
    [line] = watched.look()
    assert line.startswith(STORY) and line.endswith(repository.name)

    run_dir = a_story_with_a_run(repository, STORY, *BRIEFS[STORY], status=RUNNING)
    recorded = [f"event number {number}" for number in range(watch.JOINED_EVENTS * 3)]
    append(run_dir / run_status.EVENTS_LOG,
           "".join(f"[{stamp(NOW)}] {one}\n" for one in recorded))

    said = about(name_of(STORY), watched.look())
    assert the_tree_of(repository, STORY).name in said[0]
    assert said[1:] == recorded
    assert not [line for line in watched.printed if "an earlier event" in line]


def test_what_starts_once_the_tree_it_was_started_in_has_gone_is_followed(
        repository, holders):
    """The watch is started in a linked tree, which is then removed, as
    cleaning up after a merge does. A run that starts afterwards, in a tree
    made since, is followed by its name and in full."""
    started_in = twice.another_working_tree(repository)
    watched = Watched(started_in)
    assert watched.look() == [watch.NOTHING_RUNNING]
    git(repository, "worktree", "remove", "--force", str(started_in))
    assert not started_in.exists()
    assert watched.look() == []

    run = Run(holders, repository, STORY)
    recorded = [run.event("workflow started"), run.event("implementer stage started")]
    append(run.log, turn("implementer") + words("The first words."))

    said = run.said(watched.look())
    assert "following" in said[0] and run.tree.name in said[0]
    assert said[1:] == [*recorded, "implementer: The first words."]


def test_inspections_of_trees_of_one_name_are_told_apart_by_where_each_is(
        repository, holders):
    """Beside the cases above, where a tree no other shares its name with is
    named by that alone."""
    namesake = repository.parent / "another-place" / repository.name
    git(repository, "worktree", "add", "-q", "-b", "elsewhere", str(namesake))
    trees = (repository, namesake)
    for tree in trees:
        holding(holders, "inspection", tree)

    lines = Watched(repository).look()

    assert len(lines) == len(trees), lines
    assert all(line.startswith("inspection (") for line in lines), lines
    named = {Path(line.partition("(")[2].partition(")")[0]) for line in lines}
    assert {path.resolve() for path in named} == {tree.resolve() for tree in trees}
    assert all(path.is_absolute() for path in named), named


# --------------------------------------------------------------------------
# What is printed
# --------------------------------------------------------------------------


def test_everything_a_run_writes_is_printed_once_in_order_saying_whose_it_is(
        repository, holders):
    """Across looks: an event of more than one line; what one stage's agent
    says and does; the next stage, started while it is watched, followed with
    nothing asked; what the suite prints; and the run's own inspection. What
    one stage wrote before it ended stands before the event that ends it, and
    what the next wrote after the event that starts it."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)
    watched.look()

    started = run.event("implementer stage started\nwith a second line")
    append(run.log, turn("implementer") + words("I'll read the table first."))
    assert run.said(watched.look()) == [*started.split("\n"),
                                        "implementer: I'll read the table first."]

    append(run.log, words("Done with it.") + turn("tester") + words("My turn now."))
    handed_over = [run.event("implementer stage completed"),
                   run.event("tester stage started")]
    assert run.said(watched.look()) == [
        "implementer: Done with it.", *handed_over, "tester: My turn now."]

    running = run.event("running the suite")
    append(run.suite, suite_opening() + "....... [ 37%]\r\n")
    said = run.said(watched.look())
    assert said[0] == running
    assert said[-1] == "suite: ....... [ 37%]"
    assert all(line.startswith("suite: ") for line in said[1:])
    assert any(stamp(NOW) in line for line in said[1:-1])

    append(run.inspected, turn("inspector:src/") + words("One thing to report."))
    assert run.said(watched.look()) == ["inspector: One thing to report."]
    assert watched.look() == []
    assert [line for line in watched.printed if not line.startswith(run.name)] == []


def in_its_events(run: Run) -> tuple[Path, str, str]:
    return run.events, f"[{stamp(NOW)}] a café event\n", "a café event"


def in_its_agents_log(run: Run) -> tuple[Path, str, str]:
    append(run.log, turn("implementer"))
    return run.log, words("The agent's café words."), "implementer: The agent's café words."


def in_its_suites_copy(run: Run) -> tuple[Path, str, str]:
    return run.suite, "the suite's café line\n", "suite: the suite's café line"


@pytest.mark.parametrize("written", [in_its_events, in_its_agents_log, in_its_suites_copy])
@pytest.mark.parametrize("when", ["as it is joined", "once it is joined"])
def test_a_line_is_printed_once_whole_and_not_before_it_is_finished(
        repository, holders, written, when):
    """The line arrives in two writes with a look between them, the first
    ending inside a character. Nothing of it is printed until the rest has
    come, and then all of it, once."""
    run = Run(holders, repository, STORY)
    path, line, printed = written(run)
    encoded = line.encode("utf-8")
    inside = encoded.index("é".encode("utf-8")) + 1
    watched = Watched(repository)
    if when == "once it is joined":
        watched.look()

    append(path, encoded[:inside])
    assert not [one for one in watched.look() if "caf" in one]
    append(path, encoded[inside:])

    assert run.said(watched.look()) == [printed]
    assert watched.look() == []


def test_a_line_cut_off_again_before_it_was_finished_is_let_go_of(
        repository, holders):
    """Half a line reaches the file before the disk fills, and is cut off
    again, as the harness does with a write that failed partway. What is
    written in its place is printed whole, and the line itself once, when it
    is written whole."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)
    run.event("where it was joined")
    watched.look()
    finished = run.events.stat().st_size

    append(run.events, f"[{stamp(NOW)}] the line the disk had no")
    assert watched.look() == []
    os.truncate(run.events, finished)
    assert watched.look() == []

    in_its_place = run.event("what was written in its place, which is longer")
    again = run.event("the line the disk had no room for")
    assert run.said(watched.look()) == [in_its_place, again]
    assert watched.look() == []


def test_no_event_is_lost_where_reading_them_fails_partway(
        repository, holders, monkeypatch):
    """There are more new events than one piece holds, and a piece after the
    first is refused once. Each is printed once and in order, over that look
    and the next."""
    run = Run(holders, repository, STORY)
    run.event("where it was joined")
    watched = Watched(repository)
    watched.look()
    monkeypatch.setattr(run_status, "PIECE_BYTES", 256)
    recorded = [run.event(f"event number {number}") for number in range(40)]
    opened = Opened(monkeypatch)
    opened.refused_once[run.events] = 2

    before = run.said(watched.look())
    assert opened.refused_once == {}, "the read that was to be refused was never made"
    after = run.said(watched.look())

    assert before and after
    assert before + after == recorded


def test_a_list_of_the_files_an_inspection_did_not_read_is_one_line(
        repository, holders):
    """The list is written as a run's inspection writes it, one name to a
    line, by each inspection a run can make. Each is one line, saying how many
    and where they are named, and what the agent writes after it is printed as
    ever."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)
    watched.look()
    config = config_of(repository)
    unread = [f"a/file/nobody/read-{number}.py" for number in range(350)]

    for position in inspection.POSITIONS:
        story_inspection.write_detail(run.tree, config, STORY, unread[:150],
                                      unread[150:], position=position, attempt=1)
        said = run.said(watched.look()) + run.said(watched.look())
        assert len(said) == 1, said[:3]
        assert "350" in said[0] and run.log.name in said[0]

    story_inspection.write_detail(run.tree, config, STORY, unread[:1], [],
                                  position=inspection.POSITIONS[0], attempt=2)
    append(run.log, turn("verifier") + words("Reading the change."))
    said = run.said(watched.look())
    assert len(said) == 2 and said[-1] == "verifier: Reading the change."
    assert not [line for line in watched.printed if "nobody/read" in line]


# --------------------------------------------------------------------------
# Joining something already under way
# --------------------------------------------------------------------------


class Opened:
    """Every file opened by name while a test watches, and each read of one:
    the place it began at and the most it asked for. `refused` are the files
    the system will not let be read, as one another process has shut is, and
    `refused_once` the ones it will not let be read once, each with how many
    times it may be opened before then."""

    def __init__(self, monkeypatch):
        self.handles: list = []
        self.reads: list[tuple[Path, int, int]] = []
        self.refused: set[Path] = set()
        self.refused_once: dict[Path, int] = {}
        real, opened = builtins.open, self

        class Reading:
            def __init__(self, handle, path: Path):
                self._handle, self._path = handle, path

            def __enter__(self):
                return self

            def __exit__(self, *raised):
                return self._handle.__exit__(*raised)

            def __getattr__(self, name):
                return getattr(self._handle, name)

            def read(self, size=-1):
                opened.reads.append((self._path, self._handle.tell(), size))
                return self._handle.read(size)

        def opening(file, *arguments, **keywords):
            if isinstance(file, int):
                return real(file, *arguments, **keywords)
            path = Path(file)
            if self._refuses(path):
                raise PermissionError(13, "Permission denied", str(path))
            handle = real(file, *arguments, **keywords)
            self.handles.append(handle)
            return Reading(handle, path)

        monkeypatch.setattr(builtins, "open", opening)

    def _refuses(self, path: Path) -> bool:
        if not path.exists():
            return False
        for one, left in list(self.refused_once.items()):
            if os.path.samefile(path, one):
                if not left:
                    del self.refused_once[one]
                    return True
                self.refused_once[one] = left - 1
        return any(os.path.samefile(path, one) for one in self.refused)

    def of(self, path: Path) -> list[tuple[int, int]]:
        """Where each read of `path` began, and the most it asked for."""
        return [(at, size) for read, at, size in self.reads
                if os.path.samefile(read, path)]

    def still_open(self) -> list:
        return [handle for handle in self.handles if not handle.closed]


#: How much more of a log there is than joining it reads.
LONG = 3


@pytest.mark.parametrize("last", ["the agent's", "the suite's", "the inspection's"])
def test_joining_a_run_prints_its_last_events_and_the_end_of_the_log_written_last(
        repository, holders, monkeypatch, last):
    """Every file is far longer than what is shown of it. The last few events
    are printed and the last few lines of the log written last, and nothing of
    the others; then what is written from then on, and only that. No file is
    read from its beginning to get there. The agent's lines name its stage
    though the line that opened its turn is further back than was read."""
    run = Run(holders, repository, STORY)
    monkeypatch.setattr(run_status, "PIECE_BYTES", 1024)
    events = watch.JOIN_EVENT_LINES * LONG
    records = watch.JOIN_RECORDS * LONG
    append(run.events, "".join(
        f"[{stamp(NOW - 60)}] event number {number}\n" for number in range(events)))
    run.is_in("verifier")
    logs = {
        "the agent's": (run.log, turn("verifier"), words, "verifier"),
        "the suite's": (run.suite, suite_opening(), "{}\n".format, "suite"),
        "the inspection's": (run.inspected, turn("inspector:src/"), words, "inspector"),
    }
    for whose, (path, opening, line, speaker) in logs.items():
        append(path, opening + "".join(
            line(f"{speaker} line {number}") for number in range(records)))
        conftest.set_modification_time(path, NOW - (10 if whose == last else 600))
    # The run's process began before it wrote any of them, which the time its
    # lock was taken says.
    conftest.set_modification_time(lock_of(repository, STORY), NOW - 3600)
    opened = Opened(monkeypatch)
    watched = Watched(repository)

    said = run.said(watched.look())

    speaker = logs[last][3]
    assert said[1:] == [
        *[f"event number {number}"
          for number in range(events - watch.JOINED_EVENTS, events)],
        *[f"{speaker}: {speaker} line {number}"
          for number in range(records - watch.JOINED_LINES, records)]]
    for path in (run.events, *[log for log, *_ in logs.values()]):
        assert opened.of(path), path
        assert min(at for at, _ in opened.of(path)) > 0, path

    recorded = run.event("an event since")
    for path, _, line, speaker in logs.values():
        append(path, line("said since"))
    assert sorted(run.said(watched.look())) == sorted([
        recorded, *[f"{speaker}: said since" for *_, speaker in logs.values()]])


def test_a_log_that_could_not_be_read_as_it_was_joined_is_joined_near_its_end_later(
        repository, holders, monkeypatch):
    """The log is shut for the moment of the first look, as a program that is
    reading it on Windows can shut it. The next look joins it, and does not
    read the whole of it out: it may be hundreds of megabytes. What is written
    after that is printed as ever."""
    run = Run(holders, repository, STORY)
    run.is_in("tester")
    records = watch.JOIN_RECORDS * LONG
    append(run.log, turn("tester") + "".join(
        words(f"line {number}") for number in range(records)))
    opened = Opened(monkeypatch)
    opened.refused.add(run.log)
    watched = Watched(repository)
    watched.look()

    opened.refused.clear()
    said = run.said(watched.look())
    assert len(said) <= watch.JOINED_LINES, (len(said), said[:2])

    append(run.log, words("said since"))
    assert run.said(watched.look()) == ["tester: said since"]


#: The other files of a run, each with a line of it as it is written and as it
#: is printed, and how many of its last ones joining it prints.
OTHER_FILES = {
    "events": (f"[{stamp(NOW)}] {{}}\n".format, "{}".format, watch.JOINED_EVENTS),
    "suite": ("{}\n".format, "suite: {}".format, watch.JOINED_LINES),
    "inspected": (words, "inspector: {}".format, watch.JOINED_LINES),
}


@pytest.mark.parametrize("which", list(OTHER_FILES))
def test_every_other_file_of_a_run_that_could_not_be_read_at_first_is_joined_later(
        repository, holders, monkeypatch, which):
    """Its events, the copy of what its suite prints and its inspection's log,
    as the case above has the log of its stages' agents."""
    written, printed, shown = OTHER_FILES[which]
    run = Run(holders, repository, STORY)
    path: Path = getattr(run, which)
    lines = watch.JOIN_RECORDS * LONG
    append(path, "".join(written(f"line {number}") for number in range(lines)))
    opened = Opened(monkeypatch)
    opened.refused.add(path)
    watched = Watched(repository)
    assert [line for line in watched.look() if path.name in line]

    opened.refused.clear()
    assert run.said(watched.look()) == [
        printed(f"line {number}") for number in range(lines - shown, lines)]

    append(path, written("said since"))
    assert run.said(watched.look()) == [printed("said since")]


def denied(*arguments, **keywords):
    raise PermissionError(13, "Permission denied")


def its_folder_cannot_be_looked_for(patched) -> None:
    patched.setattr(run_status, "find_run_folder", denied)


def git_cannot_list_the_working_trees(patched) -> None:
    # What `working_trees` answers where git gives it no list.
    patched.setattr(worktrees, "working_trees", lambda root: [])


def the_run_locks_cannot_be_listed(patched) -> None:
    patched.setattr(story_coordinator, "look_at_runs", denied)


@pytest.mark.parametrize("meets", [
    its_folder_cannot_be_looked_for, git_cannot_list_the_working_trees,
    the_run_locks_cannot_be_listed])
def test_a_run_that_could_not_be_looked_for_at_first_is_joined_once_it_can_be(
        repository, holders, monkeypatch, meets):
    """The run was going all along, so what it had written by the time it is
    found is joined near its end, and not read out as a run's that has just
    started is. Why it could not be looked for is said once, though two looks
    met it."""
    run = Run(holders, repository, STORY)
    run.is_in("tester")
    events = [run.event(f"event number {number}")
              for number in range(watch.JOINED_EVENTS * LONG)]
    spoken = watch.JOIN_RECORDS * LONG
    append(run.log, turn("tester") + "".join(
        words(f"line {number}") for number in range(spoken)))
    watched = Watched(repository)

    with monkeypatch.context() as patched:
        meets(patched)
        lines = watched.look() + watched.look()
    problems = [line for line in lines if line.startswith(f"{watch.PROCESS}: ")]
    assert len(problems) == 1, lines
    assert not [line for line in lines if "event number" in line or "tester:" in line]

    said = run.said(watched.look())
    assert run.tree.name in said[0]
    assert said[1:] == [
        *events[-watch.JOINED_EVENTS:],
        *[f"tester: line {number}"
          for number in range(spoken - watch.JOINED_LINES, spoken)]]

    recorded = run.event("recorded since")
    append(run.log, words("said since"))
    assert sorted(run.said(watched.look())) == sorted([recorded, "tester: said since"])


@pytest.mark.parametrize("names", [50, watch.JOIN_RECORDS * 2],
                         ids=["from its heading", "from inside it"])
def test_no_name_in_a_list_of_unread_files_is_printed_wherever_joining_it_begins(
        repository, holders, names):
    """The list is the last thing in the run's log. Where joining the log
    reads back as far as the list's heading it is said as one line; where the
    list is longer than that, nothing says what its names are, and nothing is
    printed of it. What an agent writes after it is printed either way."""
    run = Run(holders, repository, STORY)
    run.is_in("verifier")
    append(run.log, turn("implementer"))
    # Names of both kinds the list holds stand within what joining it reads.
    unread = [f"a/file/nobody/read-{number}.py" for number in range(names)]
    story_inspection.write_detail(run.tree, config_of(repository), STORY,
                                  unread[:-20], unread[-20:],
                                  position=inspection.POSITIONS[0], attempt=1)
    watched = Watched(repository)

    said = run.said(watched.look()) + run.said(watched.look())
    assert "following" in said[0]
    assert len(said) == (2 if names < watch.JOIN_RECORDS else 1), said[:5]
    assert all(str(names) in line for line in said[1:])

    append(run.log, turn("verifier") + words("Reading the change."))
    assert run.said(watched.look()) == ["verifier: Reading the change."]
    assert not [line for line in watched.printed if "nobody/read" in line]


EARLIER = "what an earlier inspection said"


def test_an_inspections_log_that_could_not_be_read_as_it_was_joined_is_joined_later(
        repository, holders, monkeypatch):
    """It holds an earlier inspection, with its ending, and the beginning of
    the one now going with more after it than joining prints. Once it can be
    read, when that one began and over what are said and the last few of its
    lines, and nothing of the one before it."""
    holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    spoken = watch.JOINED_LINES * LONG
    append(log, mark(inspection.BEGAN, "src/", NOW - 600) + words(EARLIER)
           + mark(inspection.ENDED, "found 9, filed 9", NOW - 300)
           + mark(inspection.BEGAN, "tests/", NOW - 60) + turn("inspector:tests/")
           + "".join(words(f"line {number}") for number in range(spoken)))
    opened = Opened(monkeypatch)
    opened.refused.add(log)
    watched = Watched(repository)
    name = f"inspection ({repository.name})"
    [line] = about(name, watched.look())
    assert "following" in line

    opened.refused.clear()
    said = about(name, watched.look())
    assert stamp(NOW - 60) in said[0] and "tests/" in said[0]
    assert said[1:] == [f"inspector: line {number}"
                        for number in range(spoken - watch.JOINED_LINES, spoken)]

    append(log, words("said since"))
    assert about(name, watched.look()) == ["inspector: said since"]
    assert not [line for line in watched.printed
                if EARLIER in line or "found 9" in line or stamp(NOW - 600) in line]


def its_beginning_is_written(log: Path) -> list[str]:
    append(log, mark(inspection.BEGAN, "src/", NOW - 600) + words(EARLIER)
           + mark(inspection.ENDED, "found 9, filed 9", NOW - 300)
           + mark(inspection.BEGAN, "tests/", NOW - 60) + turn("inspector:tests/")
           + words("What this one says."))
    return ["inspector: What this one says."]


def it_has_written_nothing_since_one_that_finished(log: Path) -> list[str]:
    append(log, mark(inspection.BEGAN, "src/", NOW - 600) + words(EARLIER)
           + mark(inspection.ENDED, "found 9, filed 9", NOW - 300))
    return []


def it_has_written_nothing_since_one_that_died(log: Path) -> list[str]:
    append(log, mark(inspection.BEGAN, "src/", NOW - 600) + words(EARLIER))
    return []


@pytest.mark.parametrize("stands", [
    its_beginning_is_written, it_has_written_nothing_since_one_that_finished,
    it_has_written_nothing_since_one_that_died])
def test_an_earlier_inspections_output_is_never_shown_as_the_one_now_running(
        repository, holders, stands):
    """Every inspection of a tree appends to one log. One joined part-way is
    shown from its own beginning on; one that has written nothing yet shows
    nothing; and what it writes afterwards is printed either way."""
    log = inspection.findings_paths(repository, config_of(repository))[1]
    expected = stands(log)
    holding(holders, "inspection", repository)
    # An earlier one wrote what it did before this one took its lock, and this
    # one writes nothing until it has.
    taken = inspection.inspection_lock_path(repository)[0].stat().st_mtime
    conftest.set_modification_time(log, taken + (60 if expected else -60))
    watched = Watched(repository)
    name = f"inspection ({repository.name})"

    said = about(name, watched.look())
    assert "following" in said[0]
    assert [line for line in said if line.startswith("inspector: ")] == expected
    # When the one now going began is said where it has said so itself.
    assert (stamp(NOW - 60) in said[0] and "tests/" in said[0]) == bool(expected)

    append(log, mark(inspection.BEGAN, "docs/") + turn("inspector:docs/")
           + words("What it says next."))
    assert about(name, watched.look())[-1] == "inspector: What it says next."
    assert not [line for line in watched.printed
                if EARLIER in line or "found 9" in line or stamp(NOW - 600) in line]


def test_an_inspection_taking_a_lock_an_earlier_one_left_is_told_from_that_one(
        repository, holders):
    """The lock's file outlives the process that held it, so its time says
    when the one going now began only where taking the lock gives it that. The
    earlier one made the file, wrote its beginning and some words after that,
    and was killed; the one going now has written nothing."""
    lock, problem = inspection.inspection_lock_path(repository)
    assert lock is not None, problem
    holding(holders, "inspection", repository).killed()
    conftest.set_modification_time(lock, NOW - 1200)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, "src/", NOW - 600) + turn("inspector:src/")
           + words(EARLIER))
    conftest.set_modification_time(log, NOW - 600)
    name = f"inspection ({repository.name})"

    holding(holders, "inspection", repository)
    watched = Watched(repository)
    [line] = about(name, watched.look())
    assert "following" in line and stamp(NOW - 600) not in line

    append(log, mark(inspection.BEGAN, "docs/") + words("What it says."))
    assert about(name, watched.look())[-1] == "inspector: What it says."
    assert not [line for line in watched.printed if EARLIER in line]


@pytest.mark.parametrize("ending", [
    mark(inspection.ENDED, "found 9, filed 9", NOW - 300), ""],
    ids=["finished", "was killed"])
def test_an_l5_inspect_made_in_a_runs_tree_before_it_is_not_shown_as_the_runs(
        repository, holders, ending):
    """The run's own inspection writes to the log that inspection wrote to."""
    run = Run(holders, repository, STORY)
    append(run.inspected, mark(inspection.BEGAN, "src/", NOW - 600)
           + turn("inspector:src/") + words(EARLIER) + ending
           + turn("inspector:src/") + words("The run's own."))

    said = run.said(Watched(repository).look())

    assert said[1:] == ["inspector: The run's own."]


def test_a_resumed_run_is_shown_nothing_an_l5_inspect_killed_before_it_had_written(
        repository, holders):
    """An `l5-inspect` was killed in the stopped run's tree, having written
    more than joining a log reads, so its beginning is out of sight. The run
    has been resumed, its lock taken through the file an earlier process of it
    left, and has inspected nothing yet. What its own inspection writes
    afterwards is printed."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    conftest.set_modification_time(lock_of(repository, STORY), NOW - 1200)
    append(run.inspected, mark(inspection.BEGAN, "src/", NOW - 600)
           + turn("inspector:src/") + words(EARLIER) * watch.JOIN_RECORDS * LONG)
    conftest.set_modification_time(run.inspected, NOW - 600)

    run.starts(holders)
    watched = Watched(repository)
    [line] = run.said(watched.look())
    assert "following" in line

    append(run.inspected, turn("inspector:docs/") + words("The run's own."))
    assert run.said(watched.look()) == ["inspector: The run's own."]


@pytest.mark.parametrize("seen", [False, True],
                         ids=["between two looks", "once it was being followed"])
def test_what_an_l5_inspect_killed_while_it_watches_left_is_not_shown_as_the_runs(
        repository, holders, seen):
    """It is made in a stopped run's tree, and between one look and the next
    it writes its last words and is killed, and the run is resumed and begins
    an inspection of its own in the same log. Nothing the killed one wrote is
    shown as the run's, and what the run's inspection writes after that look
    is."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    watched = Watched(repository)
    if not seen:
        assert watched.look() == [watch.NOTHING_RUNNING]
    inspecting = holding(holders, "inspection", run.tree)
    append(run.inspected, mark(inspection.BEGAN, "src/") + turn("inspector:src/"))
    if seen:
        assert about(f"inspection ({run.tree.name})", watched.look())

    append(run.inspected, words(EARLIER))
    inspecting.killed()
    run.starts(holders)
    append(run.inspected, run.inspects() + words("The first of the run's own."))
    said = run.said(watched.look())
    assert "following" in said[0]
    assert not [line for line in said if EARLIER in line]

    append(run.inspected, words("The next of the run's own."))
    assert run.said(watched.look()) == ["inspector: The next of the run's own."]


@pytest.mark.parametrize("seen", [False, True],
                         ids=["between two looks", "once it was being followed"])
@pytest.mark.parametrize("shut", [False, True],
                         ids=["the log can be read", "the log is shut at that look"])
def test_a_run_that_starts_where_an_l5_inspect_was_just_killed_is_given_its_own_words(
        repository, holders, monkeypatch, seen, shut):
    """As the case above, over both names: the run's words stand under the
    run's, once, and the killed one's last words and its end under its own, or
    nowhere where it was never followed. The same is so where the log is shut
    at the look that finds the run going, and all of it is read at the next."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    watched = Watched(repository)
    name = f"inspection ({run.tree.name})"
    if not seen:
        assert watched.look() == [watch.NOTHING_RUNNING]
    inspecting = holding(holders, "inspection", run.tree)
    append(run.inspected, mark(inspection.BEGAN, "src/") + turn("inspector:src/"))
    if seen:
        assert about(name, watched.look())

    append(run.inspected, words(EARLIER))
    inspecting.killed()
    run.starts(holders)
    append(run.inspected, run.inspects() + words("The run's own."))
    lines = []
    if shut:
        opened = Opened(monkeypatch)
        opened.refused.add(run.inspected)
        lines += watched.look()
        assert [line for line in lines if run.inspected.name in line], "it was not shut"
        opened.refused.clear()
    lines += watched.look()

    said = run.said(lines)
    assert "following" in said[0]
    assert said[1:] == ["inspector: The run's own."]
    of_the_killed_one = about(name, lines)
    if seen:
        last, end = of_the_killed_one
        assert last == f"inspector: {EARLIER}" and "without finishing" in end
    else:
        assert of_the_killed_one == []


@pytest.mark.parametrize("inside", [False, True], ids=[
    "the look before fell between two records", "the look before fell inside one"])
@pytest.mark.parametrize("written", [True, False],
                         ids=["it has written", "it has written nothing yet"])
def test_an_l5_inspect_that_starts_where_a_run_just_ended_is_given_its_own_words_alone(
        repository, holders, inside, written):
    """Between one look and the next a run's inspection writes, the run ends
    and an `l5-inspect` starts in its tree. What the run's inspection wrote is
    printed once, under the run's name, and nothing of it under the other's,
    the rest of a record the look before had read half of included. What the
    `l5-inspect` writes is printed under its own."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)
    name = f"inspection ({run.tree.name})"
    by_the_run = run.inspects() + words("The run's own.")
    cut = by_the_run.index("own.") if inside else 0
    append(run.inspected, by_the_run[:cut])
    assert "following" in run.said(watched.look())[0]

    append(run.inspected, by_the_run[cut:])
    run.ends()
    holding(holders, "inspection", run.tree)
    by_the_other = (mark(inspection.BEGAN, "docs/") + turn("inspector:docs/")
                    + words("The l5-inspect's own."))
    if written:
        append(run.inspected, by_the_other)
    lines = watched.look()

    said = run.said(lines)
    assert said[0] == "inspector: The run's own." and "ended" in said[1]
    assert len(said) == 2
    assert inspector_under(name, lines) == (["The l5-inspect's own."] if written else [])

    if not written:
        append(run.inspected, by_the_other)
        lines += watched.look()
        assert inspector_under(name, lines) == ["The l5-inspect's own."]
    the_others = about(name, lines)
    assert "following" in the_others[0]
    assert [line for line in the_others if "docs/" in line]
    the_change = story_inspection.ORIGIN.format(story_id=STORY)
    assert not [line for line in the_others if the_change in line], the_others
    assert watched.look() == []


def test_an_l5_inspects_words_are_not_a_runs_whose_end_waits_for_a_file_that_is_shut(
        repository, holders, monkeypatch):
    """The run has ended, and its end is not said while its agent's log cannot
    be read. An `l5-inspect` starts in its tree meanwhile, and what it writes
    from one look to the next is its own."""
    run = Run(holders, repository, STORY)
    append(run.log, turn("verifier"))
    watched = Watched(repository)
    watched.look()

    append(run.log, words("The last words."))
    run.ends()
    opened = Opened(monkeypatch)
    opened.refused.add(run.log)
    holding(holders, "inspection", run.tree)
    append(run.inspected, mark(inspection.BEGAN, "docs/") + turn("inspector:docs/")
           + words("Its first words."))
    lines = watched.look()
    assert run.said(lines) == [], "the run's end was to wait"
    append(run.inspected, words("Its next words."))
    lines += watched.look()
    opened.refused.clear()
    lines += watched.look()

    said = run.said(lines)
    assert said[0] == "verifier: The last words." and "ended" in said[1]
    assert len(said) == 2, said
    assert inspector_under(f"inspection ({run.tree.name})", lines) == [
        "Its first words.", "Its next words."]


def test_an_l5_inspect_whose_lock_could_not_be_dated_is_shown_nothing_a_run_wrote(
        repository, holders):
    """A lock's file the system will not let its holder date keeps an older
    time, so a run that inspected the tree since seems to have written after
    the `l5-inspect` began. The `l5-inspect` has written nothing as the watch
    joins it, and what it writes afterwards is printed."""
    run = Run(holders, repository, STORY)
    append(run.inspected, run.inspects() + words("The run's own."))
    run.ends()
    holding(holders, "inspection", run.tree)
    lock, problem = inspection.inspection_lock_path(run.tree)
    assert lock is not None, problem
    conftest.set_modification_time(lock, NOW - 1200)
    conftest.set_modification_time(run.inspected, NOW - 600)
    watched = Watched(repository)
    name = f"inspection ({run.tree.name})"

    [line] = about(name, watched.look())
    assert "following" in line

    append(run.inspected, mark(inspection.BEGAN, "docs/") + turn("inspector:docs/")
           + words("The l5-inspect's own."))
    assert about(name, watched.look())[-1] == "inspector: The l5-inspect's own."
    assert not [line for line in watched.printed if "The run's own." in line]


def test_an_inspection_joined_past_a_record_longer_than_joining_reads_is_followed_on(
        repository, holders, monkeypatch):
    """Joining reads back over no more than a bound, and the last record is
    longer than that, so no line of the inspection's is in sight and whether
    it has begun cannot be read from one. Nothing is printed of what was
    there, and what it writes from then on is."""
    monkeypatch.setattr(watch, "JOIN_BYTES", 1024)
    monkeypatch.setattr(run_status, "PIECE_BYTES", 256)
    holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, "src/") + turn("inspector:src/")
           + words("a long record " * watch.JOIN_BYTES))
    watched = Watched(repository)
    name = f"inspection ({repository.name})"

    [line] = about(name, watched.look())
    assert "following" in line

    append(log, words("What it says next."))
    assert about(name, watched.look()) == ["inspector: What it says next."]


# --------------------------------------------------------------------------
# An end
# --------------------------------------------------------------------------


def recording(status: str):
    def ends(run: Run) -> str:
        run.ends(status)
        return status
    return ends


def killed(run: Run) -> str:
    run.process.killed()
    return "process has gone"


def with_its_state_unreadable(run: Run) -> str:
    (run.run_dir / "state.json").write_text("{{{", encoding="utf-8")
    run.process.let_go()
    return "cannot be said"


#: Each way a run can end, beside what is said of how it did.
ENDINGS = {
    **dict((f"recording itself {status}", recording(status)) for status in (
        COMPLETED, *story_coordinator.CONTINUED_RUN_STATUSES)),
    "killed, recording nothing": killed,
    "with its state unreadable": with_its_state_unreadable,
}


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_a_run_that_ends_is_said_to_have_with_how_and_is_followed_no_more(
        repository, holders, ending):
    """What it wrote last is printed first. Another run going beside it is
    followed on, and only once that has ended too is nothing said to be
    running, once, while the watch goes on."""
    run, beside = (Run(holders, repository, story_id) for story_id in (STORY, OTHER))
    watched = Watched(repository)
    watched.look()

    last = run.event("the last thing it recorded")
    how = ENDINGS[ending](run)
    lines = watched.look()

    said = run.said(lines)
    assert said[0] == last and len(said) == 2
    assert "ended" in said[1] and how in said[1]
    others = {COMPLETED, "process has gone", "cannot be said"} - {how}
    assert not [one for one in others if one in said[1]], said[1]
    assert watch.NOTHING_RUNNING not in lines

    run.event("written by nothing that is followed")
    went_on = beside.event("the one beside it goes on")
    lines = watched.look()
    assert beside.said(lines) == [went_on] and len(lines) == 1

    beside.ends()
    assert watched.look()[-1] == watch.NOTHING_RUNNING
    assert watched.look() == []


@pytest.mark.parametrize("finishes", [True, False], ids=["finished", "died"])
def test_an_inspection_that_ends_is_said_with_what_it_found_or_as_not_finishing(
        repository, holders, finishes):
    inspecting = holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, "src/"))
    watched = Watched(repository)
    watched.look()

    append(log, words("The last of it.")
           + (mark(inspection.ENDED, "found 3, filed 2") if finishes else ""))
    inspecting.let_go() if finishes else inspecting.killed()
    lines = watched.look()

    said = about(f"inspection ({repository.name})", lines)
    assert said[0] == "inspector: The last of it." and len(said) == 2
    assert ("found 3, filed 2" in said[1]) == finishes
    assert ("without finishing" in said[1]) == (not finishes)
    assert lines[-1] == watch.NOTHING_RUNNING


ITS_BEGINNING = mark(inspection.BEGAN, "src/")
ITS_ENDING = words("The last of it.") + mark(inspection.ENDED, "found 3, filed 2")


@pytest.mark.parametrize("read, unread", [
    (ITS_BEGINNING, ITS_ENDING), ("", ITS_BEGINNING + ITS_ENDING)],
    ids=["its beginning had been read", "nothing of it had been read"])
def test_what_an_inspection_found_is_said_to_be_unknown_where_its_log_went_with_its_tree(
        repository, holders, read, unread):
    """A script makes a tree, inspects it and removes it, all but the first of
    it between two looks. The inspection finished and wrote what it found, and
    its log has gone with its tree by the look that finds it over, so what it
    found is said to be unknown, and it is not said not to have finished. In
    the case above its tree stays, and which of those happened is said."""
    tree = twice.another_working_tree(repository)
    inspecting = holding(holders, "inspection", tree)
    log = inspection.findings_paths(tree, config_of(tree))[1]
    if read:
        append(log, read)
    watched = Watched(repository)
    name = f"inspection ({tree.name})"
    assert "following" in about(name, watched.look())[0]

    append(log, unread)
    inspecting.let_go()
    git(repository, "worktree", "remove", "--force", str(tree))
    assert not log.exists()
    said = about(name, watched.look())

    assert len(said) == 1, said
    assert "ended" in said[0] and "cannot be said" in said[0]
    assert "without finishing" not in said[0]
    assert watched.look() == []


def test_what_an_inspection_found_is_still_said_where_it_was_read_before_its_log_went(
        repository, holders):
    """Beside the case above: its ending was read while its process lived, so
    the log that went with its tree held nothing more to know."""
    tree = twice.another_working_tree(repository)
    inspecting = holding(holders, "inspection", tree)
    log = inspection.findings_paths(tree, config_of(tree))[1]
    append(log, ITS_BEGINNING + ITS_ENDING)
    watched = Watched(repository)
    name = f"inspection ({tree.name})"
    assert not [line for line in about(name, watched.look()) if "ended" in line]

    inspecting.let_go()
    git(repository, "worktree", "remove", "--force", str(tree))
    [said] = about(name, watched.look())

    assert "ended" in said and "found 3, filed 2" in said


def test_an_inspection_killed_before_it_wrote_anything_is_said_not_to_have_finished(
        repository, holders):
    """Its tree still stands and holds no log, which is one it never wrote and
    not one that has gone."""
    inspecting = holding(holders, "inspection", repository)
    watched = Watched(repository)
    name = f"inspection ({repository.name})"
    assert "following" in about(name, watched.look())[0]
    assert not inspection.findings_paths(repository, config_of(repository))[1].exists()

    inspecting.killed()
    [said] = about(name, watched.look())

    assert "ended without finishing" in said


def test_an_inspection_of_a_tree_made_again_where_one_stood_is_shown_from_its_beginning(
        repository, holders):
    """An inspected tree is removed, made again at the same path and inspected
    again between two looks. The first inspection's log went with the tree, so
    what it found is said to be unknown. The log the second writes is a new
    one, and longer than the first's was by the look that reads it, and it is
    read from its first line."""
    tree = twice.another_working_tree(repository)
    first = holding(holders, "inspection", tree)
    log = inspection.findings_paths(tree, config_of(tree))[1]
    append(log, ITS_BEGINNING + words("What the first says."))
    watched = Watched(repository)
    name = f"inspection ({tree.name})"
    assert about(name, watched.look())[-1] == "inspector: What the first says."
    was = log.stat().st_size

    first.let_go()
    git(repository, "worktree", "remove", "--force", str(tree))
    git(repository, "worktree", "add", "-q", str(tree), "elsewhere")
    holding(holders, "inspection", tree)
    said = about(name, watched.look())
    assert "ended" in said[0] and "cannot be said" in said[0]
    assert not [line for line in said[1:] if "ended" in line]

    spoken = [f"line {number} of the second's" for number in range(10)]
    append(log, mark(inspection.BEGAN, "docs/") + "".join(map(words, spoken)))
    assert log.stat().st_size > was, "the new log does not reach past the old one's end"
    said = about(name, watched.look())
    assert "docs/" in said[0]
    assert said[1:] == [f"inspector: {one}" for one in spoken]


#: When a tree is removed and made again, and what is in the new one written,
#: beside the looks of a watch that had been following what was in the old.
REMADE = ["between two looks", "after a look at what had ended",
          "while a look is being made"]


def made_again(monkeypatch, when: str, act) -> None:
    """Have `act` happen now, or in the middle of the next look, once that
    look has found which trees there are."""
    if when == "while a look is being made":
        as_the_watch_looks_at(monkeypatch, Path(inspection.INSPECTION_LOCK), act)
    else:
        act()


@pytest.mark.parametrize("when", REMADE)
def test_an_inspection_is_shown_whole_though_its_log_is_as_long_as_the_old_trees_was(
        repository, holders, monkeypatch, when):
    """As the case above, with no look between the second taking its lock and
    its log being longer than the first's had been read to. What the first
    found is said where its end had been said before its tree was removed, and
    is said to be unknown where it had not, and the first is not said not to
    have finished. The second's beginning, each of its words and its end are
    printed once, and nothing of a record cut in two is."""
    tree = twice.another_working_tree(repository)
    first = holding(holders, "inspection", tree)
    log = inspection.findings_paths(tree, config_of(tree))[1]
    append(log, ITS_BEGINNING + words("What the first says."))
    watched = Watched(repository)
    name = f"inspection ({tree.name})"
    assert about(name, watched.look())[-1] == "inspector: What the first says."
    read_to = log.stat().st_size

    append(log, ITS_ENDING)
    first.let_go()
    lines = []
    if when == "after a look at what had ended":
        lines += watched.look()
        read_to = log.stat().st_size
    spoken = [f"line {number} of the second's" for number in range(10)]

    def the_second_begins() -> None:
        git(repository, "worktree", "remove", "--force", str(tree))
        git(repository, "worktree", "add", "-q", str(tree), "elsewhere")
        holding(holders, "inspection", tree)
        append(log, mark(inspection.BEGAN, "docs/") + "".join(map(words, spoken)))
        assert log.stat().st_size > read_to, "the new log is shorter than was read"

    made_again(monkeypatch, when, the_second_begins)
    lines += watched.look() + watched.look()
    append(log, mark(inspection.ENDED, "found 0, filed 0"))
    holders[-1].let_go()
    lines += watched.look()

    said = about(name, lines)
    ended = [at for at, line in enumerate(said) if "ended" in line]
    assert len(ended) == 2, said
    of_the_first, of_the_second = (said[at] for at in ended)
    assert "without finishing" not in of_the_first
    known = when == "after a look at what had ended"
    assert ("found 3, filed 2" in of_the_first) == known
    assert ("cannot be said" in of_the_first) == (not known)
    assert "found 0, filed 0" in of_the_second and ended[1] == len(said) - 1
    following, began, *rest = said[ended[0] + 1:-1]
    assert "following" in following and "docs/" in began
    assert rest == [f"inspector: {one}" for one in spoken]


@pytest.mark.parametrize("when", REMADE)
def test_a_fresh_run_in_a_tree_made_again_where_one_stood_is_shown_from_its_first_event(
        repository, holders, monkeypatch, when):
    """A run being followed is killed and its tree removed, and a fresh run of
    the story works in a tree made at the same path. By the look that meets
    them its files are longer than the old ones had been read to. Each event
    it records and each thing its agent says is printed once, from the
    first."""
    run = Run(holders, repository, STORY)
    run.event("the old run's event")
    append(run.log, turn("implementer") + words("The old run's words."))
    watched = Watched(repository)
    watched.look()
    read_to = {path: path.stat().st_size for path in (run.events, run.log)}

    run.process.killed()
    recorded = [f"event number {number}" for number in range(5)]
    spoken = [f"line {number} of the fresh run's" for number in range(5)]

    def the_fresh_run_begins() -> None:
        fresh = Run(holders, repository, STORY)
        append(fresh.events, "".join(f"[{stamp(NOW)}] {one}\n" for one in recorded))
        append(fresh.log, turn("implementer") + "".join(map(words, spoken)))
        for path, size in read_to.items():
            assert path.stat().st_size > size, f"the new {path.name} is shorter"

    def its_tree_is_removed() -> None:
        git(repository, "worktree", "remove", "--force", str(run.tree))

    lines = []
    if when == "after a look at what had ended":
        its_tree_is_removed()
        lines += watched.look()
        the_fresh_run_begins()
    else:
        made_again(monkeypatch, when,
                   lambda: (its_tree_is_removed(), the_fresh_run_begins()))
    lines += watched.look() + watched.look()

    said = run.said(lines)
    if when == "after a look at what had ended":
        ended, following, *said = said
        assert "ended" in ended and "following" in following
    assert said == [*recorded, *[f"implementer: {one}" for one in spoken]]


def test_an_inspection_begun_in_a_tree_made_again_during_a_look_is_followed_on(
        repository, holders, monkeypatch):
    """Nothing is followed in the tree, unlike the cases above. It is removed
    and made again once the look has found which trees there are and before it
    looks at their locks, and an inspection has begun there by then. Nothing
    says that it ended until it does, and each thing it says is printed
    once."""
    tree = twice.another_working_tree(repository)
    log = inspection.findings_paths(tree, config_of(tree))[1]
    name = f"inspection ({tree.name})"
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]

    def it_begins_in_the_new_tree() -> None:
        git(repository, "worktree", "remove", "--force", str(tree))
        git(repository, "worktree", "add", "-q", str(tree), "elsewhere")
        holding(holders, "inspection", tree)
        append(log, ITS_BEGINNING + words("The first it says."))

    made_again(monkeypatch, "while a look is being made", it_begins_in_the_new_tree)
    lines = watched.look()
    append(log, words("The next it says."))
    lines += watched.look() + watched.look()

    assert inspector_under(name, lines) == ["The first it says.", "The next it says."]
    assert not [line for line in about(name, lines) if "ended" in line], lines

    append(log, ITS_ENDING)
    holders[-1].let_go()
    last, ended = about(name, watched.look())
    assert last == "inspector: The last of it."
    assert "ended" in ended and "found 3, filed 2" in ended


@pytest.mark.parametrize("finishes", [True, False], ids=["finished", "killed"])
@pytest.mark.parametrize("by_then", [
    "has begun", "has written nothing yet", "has ended as well"])
def test_an_inspection_another_follows_before_the_next_look_is_still_said_to_have_ended(
        repository, holders, finishes, by_then):
    """One ends and the next begins in the same tree between two looks, so no
    look finds the lock free between them. The end of the first is said, with
    what it found or as not having finished, before anything of the second;
    and each is said to have ended once."""
    log = inspection.findings_paths(repository, config_of(repository))[1]
    name = f"inspection ({repository.name})"
    first = holding(holders, "inspection", repository)
    append(log, mark(inspection.BEGAN, "src/"))
    watched = Watched(repository)
    watched.look()

    append(log, words("The last of the first.")
           + (mark(inspection.ENDED, "found 3, filed 2") if finishes else ""))
    first.let_go() if finishes else first.killed()
    second = holding(holders, "inspection", repository)
    by_the_second = mark(inspection.BEGAN, "docs/") + words("The first of the second.")

    def the_second_ends() -> None:
        append(log, mark(inspection.ENDED, "found 0, filed 0"))
        second.let_go()

    if by_then != "has written nothing yet":
        append(log, by_the_second)
    if by_then == "has ended as well":
        the_second_ends()
    said = about(name, watched.look())

    assert said[0] == "inspector: The last of the first."
    assert "ended" in said[1]
    assert ("found 3, filed 2" in said[1]) == finishes
    assert ("without finishing" in said[1]) == (not finishes)

    if by_then == "has written nothing yet":
        append(log, by_the_second)
        said += about(name, watched.look())
    if by_then != "has ended as well":
        the_second_ends()
        said += about(name, watched.look())
    assert watched.look() == []

    assert said.count("inspector: The first of the second.") == 1
    assert [line for line in said[2:] if "docs/" in line]
    ended = [line for line in said if "ended" in line]
    assert len(ended) == 2, said
    assert ended[1] == said[-1] and "found 0, filed 0" in ended[1]


@pytest.mark.parametrize("opens_again", [True, False],
                         ids=["and can be read again", "and stays shut"])
def test_a_run_that_ends_while_its_log_is_shut_is_said_to_have_once_the_rest_is_printed(
        repository, holders, monkeypatch, opens_again):
    """Its agent's last words are in the log as it ends, and the log cannot be
    read. The end waits for them, and where the log stays shut it is said
    without them, after a bounded number of looks."""
    run = Run(holders, repository, STORY)
    append(run.log, turn("verifier"))
    watched = Watched(repository)
    watched.look()

    append(run.log, words("The last words."))
    run.ends()
    opened = Opened(monkeypatch)
    opened.refused.add(run.log)
    assert run.said(watched.look()) == []

    if opens_again:
        opened.refused.clear()
        said = run.said(watched.look())
        assert said[:-1] == ["verifier: The last words."]
    else:
        said = [line for _ in range(watch.UNREAD_LOOKS)
                for line in run.said(watched.look())]
        assert len(said) == 1, said
    assert "ended" in said[-1] and COMPLETED in said[-1]
    assert watched.look() == []


@pytest.mark.parametrize("opens_again", [True, False],
                         ids=["and can be read again", "and stays shut"])
def test_an_inspection_that_ends_while_its_log_is_shut_is_said_to_have_once_it_is_read(
        repository, holders, monkeypatch, opens_again):
    """What it found is in the log, so where the log stays shut it is said to
    have ended with what it found unknown, and not to have ended without
    finishing."""
    inspecting = holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, "src/"))
    watched = Watched(repository)
    watched.look()
    name = f"inspection ({repository.name})"

    append(log, words("The last of it.") + mark(inspection.ENDED, "found 3, filed 2"))
    inspecting.let_go()
    opened = Opened(monkeypatch)
    opened.refused.add(log)
    assert about(name, watched.look()) == []

    if opens_again:
        opened.refused.clear()
        said = about(name, watched.look())
        assert said[0] == "inspector: The last of it." and len(said) == 2
        assert "found 3, filed 2" in said[1]
    else:
        said = [line for _ in range(watch.UNREAD_LOOKS)
                for line in about(name, watched.look())]
        assert len(said) == 1 and "cannot be said" in said[0], said
    assert "ended" in said[-1] and "without finishing" not in said[-1]
    assert watched.look() == []


def its_lock_cannot_be_looked_at(patched, lock: Path) -> list[Path]:
    """Have a look at `lock`, and at no other, find it shut, as a program that
    is reading it on Windows can shut it. Answers the looks refused."""
    look, meant, refused = exclusive_lock.look, os.path.realpath(lock), []

    def looked(path: Path, name: str, **keywords):
        if os.path.realpath(path) != meant:
            return look(path, name, **keywords)
        refused.append(path)
        return exclusive_lock.Look(
            exclusive_lock.CANNOT_SAY,
            f"{name} at {path} could not be opened: Permission denied")

    patched.setattr(exclusive_lock, "look", looked)
    return refused


def its_locks_time_cannot_be_read(patched, lock: Path) -> list[Path]:
    """Have the time of `lock`'s file, and of no other, refused, though the
    lock can be looked at. Answers the times it was asked for."""
    stat, meant, refused = Path.stat, os.path.realpath(lock), []

    def asked(path: Path, **keywords):
        if path.name != lock.name or os.path.realpath(path) != meant:
            return stat(path, **keywords)
        refused.append(path)
        raise PermissionError(errno.EACCES, "Permission denied", str(path))

    patched.setattr(Path, "stat", asked)
    return refused


@pytest.mark.parametrize("refuse, met", [
    (its_lock_cannot_be_looked_at, "before"),
    (its_lock_cannot_be_looked_at, "then"),
    (its_lock_cannot_be_looked_at, "then, by the watch's first look"),
    (its_locks_time_cannot_be_read, "then"),
    (its_locks_time_cannot_be_read, "then, by the watch's first look"),
], ids=lambda value: value if isinstance(value, str) else value.__name__)
def test_an_inspection_goes_on_being_shown_past_looks_that_could_not_read_its_lock(
        repository, holders, monkeypatch, refuse, met):
    """Two looks cannot find out whether its lock is held, or when the lock
    was taken. It was being followed before them, or they are the looks that
    first meet it. It goes on all the while: nothing says that it ended, and
    each thing it says is printed once. Its end is said once, when it ends,
    with what it found. A lock that could not be looked at is named once."""
    log = inspection.findings_paths(repository, config_of(repository))[1]
    name = f"inspection ({repository.name})"
    watched = Watched(repository)
    if met == "then":
        assert watched.look() == [watch.NOTHING_RUNNING]
    inspecting = holding(holders, "inspection", repository)
    lock, problem = inspection.inspection_lock_path(repository)
    assert lock is not None, problem
    append(log, ITS_BEGINNING + words("The first."))
    lines = watched.look() if met == "before" else []

    append(log, words("The second."))
    with monkeypatch.context() as patched:
        refused = refuse(patched, lock)
        lines += watched.look() + watched.look()
    assert refused, "nothing was refused"
    append(log, words("The third."))
    lines += watched.look()

    assert inspector_under(name, lines) == ["The first.", "The second.", "The third."]
    assert not [line for line in about(name, lines) if "ended" in line], lines
    named = [line for line in lines if lock.name in line]
    assert len(named) == (1 if refuse is its_lock_cannot_be_looked_at else 0), named

    append(log, ITS_ENDING)
    inspecting.let_go()
    said = about(name, watched.look())
    assert said[0] == "inspector: The last of it." and len(said) == 2
    assert "ended" in said[1] and "found 3, filed 2" in said[1]
    assert watched.look() == []


@pytest.mark.parametrize("unread", ["the rest of its log", "when it took its lock"])
def test_an_inspection_found_as_another_ends_is_shown_past_a_look_that_could_not_read_all(
        repository, holders, monkeypatch, unread):
    """One finishes and the next begins in the same tree between two looks.
    The look that finds that reads as far as the beginning of the second, and
    then the log is shut; or it reads the whole log, and cannot read when the
    second took the lock. The end of the first is said once, and the second
    goes on: nothing says that it ended until it does, and each thing it says
    is printed once."""
    log = inspection.findings_paths(repository, config_of(repository))[1]
    name = f"inspection ({repository.name})"
    lock, problem = inspection.inspection_lock_path(repository)
    assert lock is not None, problem
    first = holding(holders, "inspection", repository)
    append(log, ITS_BEGINNING)
    watched = Watched(repository)
    watched.look()
    read_to = log.stat().st_size

    append(log, ITS_ENDING)
    first.let_go()
    second = holding(holders, "inspection", repository)
    append(log, mark(inspection.BEGAN, "docs/"))
    had_begun_by = log.stat().st_size
    spoken = [f"line {number} of the second's" for number in range(10)]
    append(log, "".join(map(words, spoken)))
    with monkeypatch.context() as patched:
        if unread == "when it took its lock":
            refused = its_locks_time_cannot_be_read(patched, lock)
            lines = watched.look()
            assert refused, "nothing was refused"
        else:
            patched.setattr(run_status, "PIECE_BYTES", 64)
            opened = Opened(patched)
            # As many pieces as it takes to reach the second's beginning.
            opened.refused_once[log] = -(
                (read_to - had_begun_by) // run_status.PIECE_BYTES)
            lines = watched.look()
            assert opened.refused_once == {}, "the read to be refused was never made"
            assert "line 9" not in "".join(lines), "the whole log had been read"
    lines += watched.look()
    append(log, words("Said since."))
    lines += watched.look()

    assert inspector_under(name, lines) == ["The last of it.", *spoken, "Said since."]
    [ended] = [line for line in about(name, lines) if "ended" in line]
    assert "found 3, filed 2" in ended

    append(log, mark(inspection.ENDED, "found 0, filed 0"))
    second.let_go()
    [ended] = about(name, watched.look())
    assert "ended" in ended and "found 0, filed 0" in ended
    assert watched.look() == []


def test_an_l5_inspects_words_are_its_own_where_a_look_could_not_find_that_a_run_ended(
        repository, holders, monkeypatch):
    """A run ends and an `l5-inspect` starts in its tree. The look after that
    cannot look for the runs, so the run is followed through it. What the
    `l5-inspect` has written by then, and by the next look, is printed once,
    under its own name and not under the run's."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)
    watched.look()
    run.ends()
    holding(holders, "inspection", run.tree)
    append(run.inspected, mark(inspection.BEGAN, "docs/") + turn("inspector:docs/")
           + words("Its first words."))
    with monkeypatch.context() as patched:
        the_run_locks_cannot_be_listed(patched)
        lines = watched.look()
    assert run.said(lines) == [], "that look was not to find that the run had ended"
    append(run.inspected, words("Its next words."))
    lines += watched.look()

    [ended] = run.said(lines)
    assert "ended" in ended and COMPLETED in ended
    assert inspector_under(f"inspection ({run.tree.name})", lines) == [
        "Its first words.", "Its next words."]
    assert watched.look() == []


def as_the_watch_looks_at(monkeypatch, lock: Path, act, *, once_looked: bool = False) -> None:
    """Have `act` happen at the watch's first look at `lock`: the instant
    before the look is made, or the instant after it."""
    look, waiting = exclusive_lock.look, [act]

    def looked(path: Path, *arguments, **keywords):
        meant = waiting and path.name == lock.name
        if meant and not once_looked:
            waiting.pop()()
        answer = look(path, *arguments, **keywords)
        if meant and once_looked:
            waiting.pop()()
        return answer

    monkeypatch.setattr(exclusive_lock, "look", looked)


def test_nothing_a_run_writes_as_it_ends_is_lost(repository, holders, monkeypatch):
    """The run writes its last event and its agent's last words, and ends, in
    the instant before its lock is looked at: whatever was read before that
    look missed them, so they are printed only where the locks are looked at
    first and the files after."""
    run = Run(holders, repository, STORY)
    append(run.log, turn("verifier"))
    watched = Watched(repository)
    watched.look()

    def its_last_moments() -> None:
        run.event("story completed")
        append(run.log, words("The last words."))
        run.ends()

    as_the_watch_looks_at(monkeypatch, lock_of(repository, STORY), its_last_moments)
    said = run.said(watched.look())

    assert len(said) == 3 and COMPLETED in said[-1]
    assert {"story completed", "verifier: The last words."} == set(said[:2])


def test_nothing_is_lost_of_a_run_that_starts_the_instant_after_it_was_looked_at(
        repository, holders, monkeypatch):
    """A run that is not going when the watch begins is not joined, and where
    its files stand is noted. One that starts in between, and records
    something before that is noted, is not passed over as having been there."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    started: list[str] = []

    def it_starts_again() -> None:
        run.starts(holders)
        started.append(run.event("the run was resumed"))

    as_the_watch_looks_at(monkeypatch, lock_of(repository, STORY), it_starts_again,
                          once_looked=True)
    watched = Watched(repository)
    lines = watched.look() + watched.look()

    assert started and run.said(lines).count(started[0]) == 1


@pytest.mark.parametrize("finishes", [True, False], ids=["finished", "killed"])
def test_an_inspection_that_begins_once_the_look_found_the_one_before_it_over_goes_on(
        repository, holders, monkeypatch, finishes):
    """The look has found the lock free, so the one being followed is over,
    and another takes the lock and says something before the log is read. The
    end of the first is said once, with what it found or as not having
    finished. The second is going: each thing it says, at that look and at the
    ones after, is printed once, and its end is said once, when it ends."""
    log = inspection.findings_paths(repository, config_of(repository))[1]
    name = f"inspection ({repository.name})"
    first = holding(holders, "inspection", repository)
    append(log, ITS_BEGINNING)
    watched = Watched(repository)
    watched.look()

    append(log, ITS_ENDING if finishes else words("The last of it."))
    first.let_go() if finishes else first.killed()

    def another_begins() -> None:
        holding(holders, "inspection", repository)
        append(log, mark(inspection.BEGAN, "docs/") + words("The first of the second."))

    as_the_watch_looks_at(monkeypatch, Path(inspection.INSPECTION_LOCK), another_begins,
                          once_looked=True)
    lines = watched.look()
    for spoken in ("The next of the second.", "The last of the second."):
        append(log, words(spoken))
        lines += watched.look()
    append(log, mark(inspection.ENDED, "found 0, filed 0"))
    holders[-1].let_go()
    lines += watched.look()
    assert watched.look() == []

    said = about(name, lines)
    ended = [at for at, line in enumerate(said) if "ended" in line]
    assert len(ended) == 2, said
    of_the_first, of_the_second = (said[at] for at in ended)
    assert ended == [1, len(said) - 1], said
    assert ("found 3, filed 2" in of_the_first) == finishes
    assert ("without finishing" in of_the_first) == (not finishes)
    assert "found 0, filed 0" in of_the_second
    assert inspector_under(name, lines) == [
        "The last of it.", "The first of the second.", "The next of the second.",
        "The last of the second."]


@pytest.mark.parametrize("by_then", ["is going", "has ended as well"])
def test_an_inspection_that_begins_as_the_last_words_of_another_are_printed_goes_on(
        repository, holders, monkeypatch, by_then):
    """The first one's log was shut at the look that met it, so what it said is
    printed at the next, which has found it over by then. While that is
    printed another takes the lock and says something, and in one case ends.
    The first is said once not to have finished. The second is for the look
    after to find: where it is still going it is followed, each thing it says
    is printed once, and it is said once to have ended, with what it found,
    when it does. Where it has ended as well no look finds it going, and
    nothing is said of it."""
    log = inspection.findings_paths(repository, config_of(repository))[1]
    name = f"inspection ({repository.name})"
    first = holding(holders, "inspection", repository)
    append(log, ITS_BEGINNING + words("The last of the first."))
    opened = Opened(monkeypatch)
    opened.refused.add(log)
    watched = Watched(repository)
    assert len(about(name, watched.look())) == 1
    opened.refused.clear()
    first.killed()

    def the_second_ends() -> None:
        append(log, mark(inspection.ENDED, "found 0, filed 0"))
        holders[-1].let_go()

    def another_begins() -> None:
        holding(holders, "inspection", repository)
        append(log, mark(inspection.BEGAN, "docs/") + words("The first of the second."))
        if by_then == "has ended as well":
            the_second_ends()

    watched.held_up_at("The last of the first.", another_begins)
    lines = watched.look() + watched.look()
    spoken = ["The last of the first."]
    if by_then == "is going":
        spoken += ["The first of the second.", "The next of the second."]
        append(log, words(spoken[-1]))
        lines += watched.look()
        the_second_ends()
        lines += watched.look()
    assert watched.look() == []

    said = about(name, lines)
    of_the_first, *of_the_second = [line for line in said if "ended" in line]
    assert "without finishing" in of_the_first
    assert said.index(of_the_first) == said.index("inspector: The last of the first.") + 1
    if by_then == "is going":
        [ended] = of_the_second
        assert "found 0, filed 0" in ended and ended == said[-1]
    else:
        assert of_the_second == [] and of_the_first == said[-1], said
    assert inspector_under(name, lines) == spoken


@pytest.mark.parametrize("alone", [False, True],
                         ids=["watching everything", "watching that story alone"])
def test_a_story_run_again_once_the_look_found_its_run_over_is_followed_on(
        repository, holders, monkeypatch, alone):
    """The run escalates and ends, the look finds its lock free, and the story
    is run again and records so before its files are read. Each event is
    printed once and in order and nothing is said of an end, neither that the
    first one's process has gone nor any other, until the second ends. Watched
    alone, the story is not finished with until then."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository, only=STORY if alone else "")
    watched.look()
    recorded = [run.event("the run escalated")]
    run.ends("escalated")

    def it_is_run_again() -> None:
        run.starts(holders)
        run.records(RUNNING)
        recorded.append(run.event("the run was resumed"))

    as_the_watch_looks_at(monkeypatch, lock_of(repository, STORY), it_is_run_again,
                          once_looked=True)
    said = run.said(watched.look())
    assert not watched.watch.finished
    recorded.append(run.event("recorded since"))
    said += run.said(watched.look())

    assert len(recorded) == 3 and said == recorded

    run.ends()
    [ended] = run.said(watched.look())
    assert "ended" in ended and COMPLETED in ended
    assert watched.watch.finished == alone


def test_what_a_runs_inspection_says_before_an_l5_inspects_end_is_read_is_printed(
        repository, holders, monkeypatch):
    """An `l5-inspect` made in a stopped run's tree has ended. The run is
    resumed once the look has found which runs are going and before it reads
    the `l5-inspect`'s log, where the run's own inspection has said something
    by then. That is not shown as the `l5-inspect`'s, and it is printed as the
    run's once the run is followed."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    inspecting = holding(holders, "inspection", run.tree)
    append(run.inspected, ITS_BEGINNING)
    watched = Watched(repository)
    watched.look()

    append(run.inspected, ITS_ENDING)
    inspecting.let_go()

    def the_run_is_resumed() -> None:
        run.starts(holders)
        append(run.inspected, run.inspects() + words("The first its inspection says."))

    as_the_watch_looks_at(monkeypatch, Path(inspection.INSPECTION_LOCK),
                          the_run_is_resumed, once_looked=True)
    lines = watched.look() + watched.look()

    last, ended = about(f"inspection ({run.tree.name})", lines)
    assert last == "inspector: The last of it."
    assert "ended" in ended and "found 3, filed 2" in ended
    following, *said = run.said(lines)
    assert "following" in following
    assert said == ["inspector: The first its inspection says."]


def test_what_a_run_said_is_printed_though_it_is_run_again_as_it_is_said_to_be_followed(
        repository, holders):
    """Its own inspection had said something by the look that found it going.
    It ends and is run again while the line saying that it is followed is
    printed, so its lock's file is dated later than anything in the log of
    that inspection. What is there is printed once all the same, and so is
    what the second run's inspection says afterwards."""
    run = Run(holders, repository, STORY)
    run.process.killed()
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]
    run.starts(holders)
    append(run.inspected, run.inspects() + words("The first run's own."))

    def it_is_run_again() -> None:
        run.ends("escalated")
        run.starts(holders)
        run.records(RUNNING)
        assert (lock_of(repository, STORY).stat().st_mtime_ns
                > run.inspected.stat().st_mtime_ns), "its lock is not dated later"

    watched.held_up_at("following its run", it_is_run_again)
    following, *said = run.said(watched.look())
    assert "following" in following
    assert said == ["inspector: The first run's own."]

    append(run.inspected, run.inspects() + words("The second run's own."))
    assert run.said(watched.look()) == ["inspector: The second run's own."]


def test_what_a_run_said_in_a_tree_made_as_it_is_said_to_be_followed_is_printed_once(
        repository, holders):
    """It has only taken its lock as the watch finds it going. While the line
    saying that it is followed is printed it makes its tree, records an event
    and has its own inspection say something, and it is killed and the story
    run again. So the tree is found with the lock dated later than anything
    that inspection wrote, and what is there is printed all the same."""
    first = holding(holders, "run", repository, STORY)
    watched = Watched(repository)
    printed: list[str] = []

    def it_makes_its_tree_and_is_run_again() -> None:
        printed.extend(its_tree_is_made(repository, STORY)[1])
        log = inspection.findings_paths(
            the_tree_of(repository, STORY), config_of(repository))[1]
        first.killed()
        holding(holders, "run", repository, STORY)
        assert (lock_of(repository, STORY).stat().st_mtime_ns
                > log.stat().st_mtime_ns), "its lock is not dated later"

    watched.held_up_at("following its run", it_makes_its_tree_and_is_run_again)
    lines = watched.look() + watched.look()

    found, *said = about(name_of(STORY), lines)
    assert the_tree_of(repository, STORY).name in found
    assert printed and said == printed


@pytest.mark.parametrize("spoken", [["The run's own."], []], ids=[
    "its own inspection had spoken", "it had inspected nothing"])
def test_what_an_l5_inspect_says_while_joining_a_run_is_being_printed_is_its_own(
        repository, holders, spoken):
    """The run escalates and ends while the line saying that it is followed is
    printed, and an `l5-inspect` starts in its tree and says something, in the
    log the run's own inspection writes to. That is printed once and under the
    `l5-inspect`'s name, and under the run's stands only what the run's own
    had said. The run is said once to have ended, with how."""
    run = Run(holders, repository, STORY)
    if spoken:
        append(run.inspected, run.inspects() + "".join(map(words, spoken)))
    watched = Watched(repository)

    def an_l5_inspect_starts_in_its_tree() -> None:
        run.ends("escalated")
        holding(holders, "inspection", run.tree)
        append(run.inspected, mark(inspection.BEGAN, "src/") + turn("inspector:src/")
               + words("The l5-inspect's own."))

    watched.held_up_at("following its run", an_l5_inspect_starts_in_its_tree)
    lines = watched.look() + watched.look()

    assert inspector_under(run.name, lines) == spoken
    assert inspector_under(f"inspection ({run.tree.name})", lines) == [
        "The l5-inspect's own."]
    [ended] = [line for line in run.said(lines) if "ended" in line]
    assert "escalated" in ended


def test_a_fresh_run_whose_tree_is_made_again_as_a_line_is_printed_is_shown_once(
        repository, holders):
    """The run being followed is killed while its agent's words are printed,
    its tree is removed, and a fresh run of the story records events in a tree
    made at the same path. Those words are printed and then each event, once
    and in order."""
    run = Run(holders, repository, STORY)
    append(run.log, turn("implementer"))
    watched = Watched(repository)
    watched.look()
    append(run.log, words("The last it says."))
    recorded = [f"event number {number}" for number in range(5)]

    def a_fresh_run_begins() -> None:
        run.process.killed()
        git(repository, "worktree", "remove", "--force", str(run.tree))
        fresh = Run(holders, repository, STORY)
        append(fresh.events, "".join(f"[{stamp(NOW)}] {one}\n" for one in recorded))

    watched.held_up_at("The last it says.", a_fresh_run_begins)
    lines = watched.look() + watched.look() + watched.look()

    assert run.said(lines) == ["implementer: The last it says.", *recorded]


def test_how_a_run_finished_is_said_though_it_is_run_again_as_its_last_event_is_printed(
        repository, holders):
    """It has escalated and ended by the look that prints the last event it
    recorded, and while that is printed the story is run again and records
    itself as running. That look says how the first run ended, and the next
    that the second is followed."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)
    watched.look()
    recorded = run.event("the last thing it recorded")
    run.ends("escalated")

    def it_is_run_again() -> None:
        run.starts(holders)
        run.records(RUNNING)

    watched.held_up_at(recorded, it_is_run_again)
    last, ended = run.said(watched.look())
    assert last == recorded
    assert "ended" in ended and "escalated" in ended
    [line] = run.said(watched.look())
    assert "following" in line


# --------------------------------------------------------------------------
# Quiet
# --------------------------------------------------------------------------


@pytest.mark.parametrize("status, doing", [
    (RUNNING, "verifier stage started"),
    (RUNNING, "running the suite (Estimated run time: 82 minutes)"),
    ("paused", "paused: a usage limit was reached; waiting in place for the reset"),
], ids=["a stage", "a suite that prints nothing", "a run waiting for its limit"])
def test_a_run_that_has_shown_nothing_for_a_while_is_said_to_be_still_going(
        repository, holders, status, doing):
    """Not a moment before the stated time, and again at the stated interval
    while the silence lasts, with what it last said it was doing and how long
    ago that was. Something new starts the waiting over."""
    run = Run(holders, repository, STORY, status=status)
    since = 10 * 60
    run.event(doing, NOW - since)
    watched = Watched(repository)
    watched.look()

    def minutes(seconds: float) -> str:
        return f"{round((since + seconds) / 60)} minutes"

    watched.now = NOW + watch.QUIET_SECONDS - 1
    assert watched.look() == []
    watched.now = NOW + watch.QUIET_SECONDS
    [line] = run.said(watched.look())
    assert "still going" in line and doing in line
    assert minutes(watch.QUIET_SECONDS) in line

    again = watch.QUIET_SECONDS + watch.QUIET_AGAIN_SECONDS
    watched.now = NOW + again - 1
    assert watched.look() == []
    watched.now = NOW + again
    [line] = run.said(watched.look())
    assert "still going" in line and minutes(again) in line

    append(run.suite, suite_opening() + "..\n")
    assert run.said(watched.look())[-1] == "suite: .."
    watched.now += watch.QUIET_SECONDS - 1
    assert watched.look() == []


def test_an_inspection_that_has_shown_nothing_for_a_while_is_said_to_be_still_going(
        repository, holders):
    """An inspection records no events, so what it last said is what it was
    doing."""
    holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, "src/") + words("Reading the outbox."))
    watched = Watched(repository)
    watched.look()

    silent = watch.QUIET_SECONDS + 10 * 60
    watched.now += silent
    [line] = about(f"inspection ({repository.name})", watched.look())

    assert "still going" in line and "Reading the outbox." in line
    assert f"{round(silent / 60)} minutes" in line


@pytest.mark.parametrize("shut_at_first", [False, True],
                         ids=["at the first look", "at a later one"])
def test_how_long_an_inspection_joined_part_way_was_silent_already_is_counted(
        repository, holders, monkeypatch, shut_at_first):
    """Its agent had said nothing for some minutes when the watch joined it.
    What it said last was written no later than its log was, so the silence is
    counted from then and said to be at least that long: counted from the join
    it would be shorter by all of those minutes. What it says while it is
    watched is counted from when it is printed, which is known, so the next
    such line does not say at least."""
    holding(holders, "inspection", repository)
    lock, problem = inspection.inspection_lock_path(repository)
    assert lock is not None, problem
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, "src/", NOW - 1200) + words("Reading the outbox."))
    already = 15 * 60
    conftest.set_modification_time(log, NOW - already)
    # It had taken its lock before it wrote there, so the log is this one's.
    conftest.set_modification_time(lock, NOW - 1200)
    name = f"inspection ({repository.name})"
    watched = Watched(repository)
    if shut_at_first:
        opened = Opened(monkeypatch)
        opened.refused.add(log)
        assert len(about(name, watched.look())) == 1
        opened.refused.clear()
    assert about(name, watched.look())[-1] == "inspector: Reading the outbox."

    watched.now = NOW + watch.QUIET_SECONDS
    [line] = about(name, watched.look())
    assert "still going" in line and "Reading the outbox." in line
    assert f"at least {round((already + watch.QUIET_SECONDS) / 60)} minutes" in line

    append(log, words("Reading the queue."))
    assert about(name, watched.look()) == ["inspector: Reading the queue."]
    since = watch.QUIET_SECONDS + 10 * 60
    watched.now += since
    [line] = about(name, watched.look())
    assert "still going" in line and "Reading the queue." in line
    assert f"{round(since / 60)} minutes" in line and "at least" not in line


# --------------------------------------------------------------------------
# One story, and the options
# --------------------------------------------------------------------------


class Entered:
    """`l5-watch` entered as its script enters it, with each wait between one
    look and the next replaced by the next of `steps`. One that goes on
    watching with no step left fails, rather than watching for good. What it
    prints is kept read past the time each line opens with."""

    def __init__(self, monkeypatch, capsys, root: Path, *named, steps=(), **options):
        follow, left = watch.follow, list(steps)

        def wait(seconds: float) -> None:
            assert left, "it went on watching with nothing left to happen"
            left.pop(0)()

        with monkeypatch.context() as patched:
            patched.setattr(watch, "follow", lambda watching: follow(watching, wait))
            capsys.readouterr()
            self.status = watch.main(conftest.HARNESS_ROOT, root, *named, **options)
        self.unused = len(left)
        said = capsys.readouterr()
        self.out = [past_the_time(line) for line in said.out.split("\n")[:-1]]
        self.err = said.err


def interrupt() -> None:
    raise KeyboardInterrupt


@pytest.mark.parametrize("named", [
    (BRIEFS[STORY][0],), (None, STORY), (None, str(int(STORY.partition("-")[2])))],
    ids=["by its brief", "by its id", "by its number"])
@pytest.mark.parametrize("ending", [COMPLETED, "escalated", "killed"])
def test_a_story_named_is_followed_alone_until_its_run_ends_however_it_ends(
        repository, holders, monkeypatch, capsys, named, ending):
    """Another run and an inspection go on beside it throughout, and neither
    is mentioned. The watch ends successfully whatever became of the run."""
    run, beside = (Run(holders, repository, story_id) for story_id in (STORY, OTHER))
    holding(holders, "inspection", repository)

    def it_goes_on() -> None:
        run.event("said while it was watched")
        beside.event("said by another run")

    def it_ends() -> None:
        run.process.killed() if ending == "killed" else run.ends(ending)

    watched = Entered(monkeypatch, capsys, repository, *named,
                      steps=[it_goes_on, it_ends])

    assert watched.status == 0 and watched.unused == 0
    assert watched.err == ""
    assert all(line.startswith(f"{run.name} ") for line in watched.out), watched.out
    said = run.said(watched.out)
    assert "said while it was watched" in said
    assert "ended" in said[-1]


def a_run_that_stopped(root: Path, holders) -> str:
    Run(holders, root, STORY).ends("escalated")
    return "escalated"


def a_run_whose_process_has_gone(root: Path, holders) -> str:
    Run(holders, root, STORY).process.killed()
    return run_status.PROCESS_GONE


def a_plan_approved_and_not_run(root: Path, holders) -> str:
    key, label = BRIEFS[STORY]
    an_approved_branch(root, STORY, text=(
        f"story:\n  id: {STORY}\nbrief_key: {key}\nbrief_label: {label}\n"))
    return run_status.APPROVED_NOT_RUN


@pytest.mark.parametrize("stands", [a_run_that_stopped, a_run_whose_process_has_gone,
                                    a_plan_approved_and_not_run])
@pytest.mark.parametrize("beside", [True, False],
                         ids=["another run going", "nothing going"])
def test_a_story_named_that_is_not_running_is_refused_with_its_state_and_what_is_running(
        repository, holders, monkeypatch, capsys, stands, beside):
    """It follows nothing and never waits. What `l5-status` calls the story is
    read off the listing it prints."""
    expected = stands(repository, holders)
    going = Run(holders, repository, OTHER) if beside else None
    listed = {row.story_id: row.state for row in run_status.in_flight(
        repository, config_of(repository), NOW).rows}
    assert listed[STORY] == expected

    refused = Entered(monkeypatch, capsys, repository, None, STORY)

    assert refused.status == 1 and refused.out == []
    assert name_of(STORY) in refused.err and expected in refused.err, refused.err
    assert (name_of(OTHER) in refused.err) == beside, refused.err
    if going is not None:
        # The control: the one it names instead is one it follows.
        followed = Entered(monkeypatch, capsys, repository, None, OTHER,
                           steps=[going.ends])
        assert followed.status == 0 and going.said(followed.out)


def test_a_story_nobody_here_knows_is_refused(repository, monkeypatch, capsys):
    refused = Entered(monkeypatch, capsys, repository, None, "story-404")

    assert refused.status == 1 and refused.out == []
    assert "story-404" in refused.err


def test_inspections_alone_are_followed_where_that_is_asked(repository, holders):
    """With a run and an inspection going, the inspection alone is followed
    and what the run does is not mentioned; nothing is said to be running once
    the inspection has ended, though the run goes on."""
    run = Run(holders, repository, STORY)
    inspecting = holding(holders, "inspection", repository)
    watched = Watched(repository, inspections_only=True)
    run.event("what the run does")

    assert about(f"inspection ({repository.name})", watched.look())
    inspecting.let_go()
    assert watched.look()[-1] == watch.NO_INSPECTION_RUNNING
    assert watched.look() == []
    assert not [line for line in watched.printed if run.name in line]


def test_events_alone_leave_out_what_agents_and_suites_print_and_nothing_else(
        repository, holders):
    """Beside a watch of the same run at the same moments without it."""
    run = Run(holders, repository, STORY)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    inspecting = holding(holders, "inspection", repository)
    append(log, mark(inspection.BEGAN, "src/"))
    events, everything = Watched(repository, events_only=True), Watched(repository)
    for watched in (events, everything):
        watched.look()

    run.event("tester stage started")
    append(run.log, turn("tester") + words("What an agent says."))
    append(run.suite, suite_opening() + "what a suite prints\n")
    append(run.inspected, turn("inspector:src/") + words("What its inspection says."))
    append(log, words("What an inspection says.")
           + mark(inspection.ENDED, "found 1, filed 1"))
    story_inspection.write_detail(run.tree, config_of(repository), STORY,
                                  ["one/unread.py"], [],
                                  position=inspection.POSITIONS[0], attempt=1)
    inspecting.let_go()
    for watched in (events, everything, events, everything):
        watched.look()
    run.ends()
    for watched in (events, everything):
        watched.look()

    by_agents_and_suites = [line for line in everything.printed
                            if any(f" {whose}: " in line
                                   for whose in ("tester", "inspector", "suite"))]
    assert len(by_agents_and_suites) >= 4
    assert [line for line in everything.printed
            if line not in by_agents_and_suites] == events.printed


def test_the_scripts_options_reach_the_watch_and_inspections_take_no_story(
        repository, monkeypatch, capsys):
    """`--inspections` beside either way of naming a story is a misuse of the
    command's arguments, with the status every command gives one, and nothing
    is watched."""
    script = conftest.load_script("l5-watch", name="l5_watch_options")
    watched: list[dict] = []

    def watches(harness_root, target_root, *named, **options) -> int:
        watched.append(dict(options, named=named))
        return 0

    monkeypatch.setattr(script.watch, "main", watches)
    monkeypatch.chdir(repository)

    def typed(*arguments: str) -> int:
        monkeypatch.setattr(sys, "argv", [L5_WATCH_SCRIPT.name, *arguments])
        try:
            return script.main()
        except SystemExit as ended:
            return ended.code

    assert [typed(), typed("--inspections"), typed("--events"), typed("464")] == [0] * 4
    assert watched == [
        {"named": (None, None), "inspections_only": False, "events_only": False},
        {"named": (None, None), "inspections_only": True, "events_only": False},
        {"named": (None, None), "inspections_only": False, "events_only": True},
        {"named": ("464", None), "inspections_only": False, "events_only": False}]
    watched.clear()
    for misused in (("464", "--inspections"), ("--inspections", STORY_OPTION, STORY)):
        assert typed(*misused) == 2
        assert "--inspections" in capsys.readouterr().err
    assert watched == []


# --------------------------------------------------------------------------
# How it ends, and how each line is handed on
# --------------------------------------------------------------------------


class RefusesToPrint:
    """A terminal at which what `raised` is happens as something is printed."""

    def __init__(self, raised: BaseException):
        self.raised = raised

    def write(self, text: str) -> int:
        raise self.raised

    def flush(self) -> None:
        pass


@pytest.mark.parametrize("where", ["while it waits", "while it prints"])
def test_an_interrupt_ends_it_with_the_interrupted_status_and_no_traceback(
        repository, holders, monkeypatch, capsys, where):
    Run(holders, repository, STORY)
    if where == "while it waits":
        ended = Entered(monkeypatch, capsys, repository, steps=[interrupt])
        assert ended.out, "it was watching when the interrupt came"
        assert ended.err == ""
        status = ended.status
    else:
        with monkeypatch.context() as patched:
            patched.setattr(sys, "stdout", RefusesToPrint(KeyboardInterrupt()))
            status = watch.main(conftest.HARNESS_ROOT, repository)
        assert capsys.readouterr().err == ""

    assert status == plan_approval.INTERRUPTED_EXIT_CODE


#: `l5-watch` itself, in a process of its own, with the wait between one look
#: and the next replaced by waiting to be told, on its input, to look again:
#: it says it has looked and then waits for a line. Arguments: the
#: orchestration directory, the script, the tree it is started in and
#: `l5-watch`'s own arguments.
L5_WATCH = """\
import os, runpy, sys
sys.path.insert(0, sys.argv[1])
import watch
follow = watch.follow
def until_told(seconds):
    print("looked", flush=True)
    sys.stdin.readline()
watch.follow = lambda watching: follow(watching, until_told)
script, tree = sys.argv[2:4]
os.chdir(tree)
sys.argv = [script, *sys.argv[4:]]
runpy.run_path(script, run_name="__main__")
"""


def l5_watch(holders, root: Path, *arguments: str) -> twice.Holder:
    """`l5-watch` started in `root`, once it has looked for the first time."""
    started = twice.Holder(L5_WATCH, L5_WATCH_SCRIPT, root, *arguments, ready="looked")
    holders.append(started)
    return started


def look_again(started: twice.Holder) -> None:
    started.process.stdin.write("\n")
    started.process.stdin.flush()


def test_each_line_reaches_a_pipe_as_it_is_printed(repository, holders):
    """The script itself, its output a pipe this test reads: what one look
    prints has arrived while it waits for the next, its process still going."""
    run = Run(holders, repository, STORY)
    started = l5_watch(holders, repository)
    recorded = run.event("said while it was watched")

    look_again(started)
    arrived = []
    while (line := started.process.stdout.readline().strip()) not in ("looked", ""):
        arrived.append(past_the_time(line))

    assert run.said(arrived) == [recorded]
    assert started.process.poll() is None


def test_each_line_reaches_a_file_as_it_is_printed(tmp_path, monkeypatch):
    """A file's output is held back until a buffer fills unless it is handed
    on, which the second half shows of the same file."""
    path = tmp_path / "watched.txt"
    with open(path, "w", encoding="utf-8") as printed, \
            monkeypatch.context() as patched:
        patched.setattr(sys, "stdout", printed)
        watch.print_line("a line of the watch's")
        assert path.read_text(encoding="utf-8") == "a line of the watch's\n"
        print("a line handed on by nobody")
        assert path.read_text(encoding="utf-8") == "a line of the watch's\n"


def test_an_output_nobody_reads_any_more_ends_it_quietly(repository, holders):
    """The reader of its pipe goes away, as `head` does, and the next line has
    nowhere to go: the script ends successfully and says nothing about it."""
    run = Run(holders, repository, STORY)
    started = l5_watch(holders, repository)
    started.process.stdout.close()
    run.event("said once nobody was reading")

    look_again(started)

    assert started.ended() == 0
    assert started.process.stderr.read() == ""


@conftest.skipped_on_windows(
    "tests/test_l5_watch_follows_everything_running.py"
    "::test_an_interrupt_ends_it_with_the_interrupted_status_and_no_traceback")
def test_a_real_interrupt_ends_the_script_with_the_interrupted_status(
        repository, holders):
    """The signal Ctrl-C sends, to the script waiting between two looks. The
    run it was following goes on."""
    run = Run(holders, repository, STORY)
    started = l5_watch(holders, repository)

    started.process.send_signal(signal.SIGINT)

    assert started.ended() == plan_approval.INTERRUPTED_EXIT_CODE
    assert started.process.stderr.read() == ""
    assert run.process.process.poll() is None


# --------------------------------------------------------------------------
# Harmless
# --------------------------------------------------------------------------


def test_watching_writes_nothing_and_refuses_nobody_anything(
        repository, holders, monkeypatch, capsys):
    """Every file of every tree and git directory is as it was after looks at
    runs going and gone, an inspection, and a story refused, the files a lock
    has and the ones it has not yet included. What a look met it has let go
    of: each lock nobody holds is taken at the first try afterwards."""
    going = Run(holders, repository, STORY)
    gone = Run(holders, repository, OTHER)
    gone.process.killed()
    append(going.log, turn("tester") + words("Something said."))
    elsewhere = twice.another_working_tree(repository)
    holding(holders, "inspection", elsewhere)
    trees = worktrees.worktree_root(repository, config_of(repository))
    everywhere = (repository, trees, elsewhere)
    before = snapshot(*everywhere)

    watched = Watched(repository)
    for _ in range(3):
        watched.look()
        watched.now += watch.QUIET_SECONDS
    assert Entered(monkeypatch, capsys, repository, None, OTHER).status == 1

    assert snapshot(*everywhere) == before
    assert going.said(watched.printed)
    pauses: list[float] = []
    monkeypatch.setattr(exclusive_lock.time, "sleep", pauses.append)
    for lock in (story_coordinator.take_run_lock(repository, OTHER),
                 inspection.take_inspection_lock(repository)):
        assert lock.handle is not None, lock.problem
        lock.release()
    assert pauses == []
    # The control: taking a lock is what leaves the file looking did not.
    assert snapshot(*everywhere) != before


def test_no_file_is_held_open_between_looks_and_no_more_is_read_at_once_than_a_bound(
        repository, holders, monkeypatch):
    """Over a log holding one record many times longer than a piece, arriving
    once the run has been joined: it is printed whole, having been read a
    piece at a time and no part of it twice."""
    run = Run(holders, repository, STORY)
    append(run.log, turn("tester") + words("Joined here."))
    monkeypatch.setattr(run_status, "PIECE_BYTES", 256)
    opened = Opened(monkeypatch)
    watched = Watched(repository)
    watched.look()
    assert opened.handles and opened.still_open() == []
    opened.reads.clear()
    joined_at = run.log.stat().st_size

    long = "a record far longer than a piece " * 400
    append(run.log, words(long) + words("And a short one."))
    said = run.said(watched.look())

    assert said == [f"tester: {long.strip()}", "tester: And a short one."]
    assert opened.still_open() == []
    read = opened.of(run.log)
    assert len(read) > 10
    assert all(0 < size <= run_status.PIECE_BYTES for _, size in read)
    places = [at for at, _ in read]
    assert places[0] == joined_at and places == sorted(set(places))
    # The control: a file left open is one the same reading reports.
    left = builtins.open(run.log, "rb")
    assert opened.still_open() == [left._handle]
    left.close()


def test_a_look_starts_no_git_command_until_something_has_appeared(
        repository, holders, spawned):
    """With more stories run here than are running. The first look asks git
    where things are, and only git, and no remote; the looks after it ask
    nothing, whatever is written and whoever ends. A working tree made since
    is asked about once."""
    runs = [Run(holders, repository, story_id) for story_id in BRIEFS]
    for number in range(20, 26):
        lock = story_coordinator.take_run_lock(repository, f"story-{number:03d}")
        lock.release()
    runs[-1].process.killed()
    holding(holders, "inspection", repository)
    watched = Watched(repository)

    spawned.clear()
    watched.look()
    assert spawned and offenders(spawned) == []

    spawned.clear()
    for run in runs[:-1]:
        run.event("something recorded")
        append(run.log, turn("tester") + words("Something said."))
        assert run.said(watched.look())
    runs[0].ends()
    assert "ended" in runs[0].said(watched.look())[-1]
    watched.look()
    assert spawned == []

    twice.another_working_tree(repository)
    spawned.clear()
    watched.look()
    assert spawned and offenders(spawned) == []
    spawned.clear()
    watched.look()
    assert spawned == []


def test_a_working_tree_made_again_where_one_stood_is_asked_about_once(
        repository, spawned):
    """A plan approved and left has its planning tree removed, and its run's
    tree is made later at the same path. Git is asked about that one at the
    look that first finds it, and not again for what git commands run in it
    change."""
    planning = a_planning_tree(repository, STORY)
    watched = Watched(repository)
    watched.look()
    git(repository, "worktree", "remove", "--force", str(planning))
    watched.look()
    a_run(repository, STORY, status="escalated")
    made_again = the_tree_of(repository, STORY)
    assert made_again.resolve() == planning.resolve()

    spawned.clear()
    watched.look()
    assert spawned and offenders(spawned) == []

    for name in ("one.txt", "another.txt"):
        append(made_again / name, "a line\n")
        git(made_again, "add", "--", name)
        spawned.clear()
        watched.look()
        assert spawned == []


# --------------------------------------------------------------------------
# What cannot be read
# --------------------------------------------------------------------------


@pytest.mark.parametrize("which", ["events", "log", "suite"])
def test_a_file_that_cannot_be_read_is_said_once_and_costs_only_itself(
        repository, holders, monkeypatch, which):
    """The run has been joined when one of its files is shut. It is named
    once, however many looks meet it, while the run's other files and the run
    beside it are read as ever; and once it can be read again what was written
    meanwhile is printed."""
    run, beside = (Run(holders, repository, story_id) for story_id in (STORY, OTHER))
    run.is_in("tester")
    append(run.log, turn("tester"))
    append(run.suite, suite_opening())
    run.event("where it was joined")
    opened = Opened(monkeypatch)
    watched = Watched(repository)
    watched.look()
    path: Path = getattr(run, which)

    opened.refused.add(path)
    written = {
        "events": run.event("recorded meanwhile"),
        "log": "tester: Said meanwhile.",
        "suite": "suite: printed meanwhile",
    }
    append(run.log, words("Said meanwhile."))
    append(run.suite, "printed meanwhile\n")
    recorded = beside.event("the run beside it")
    lines = watched.look() + watched.look() + watched.look()

    named = [line for line in lines if path.name in line]
    assert len(named) == 1 and "could not be read" in named[0], lines
    readable = [line for name, line in written.items() if name != which]
    assert sorted(run.said(lines)) == sorted(readable)
    assert beside.said(lines) == [recorded]

    opened.refused.clear()
    assert run.said(watched.look()) == [written[which]]


def problems_in(lines: list[str]) -> list[str]:
    """What the watch said of something it could not do."""
    return [line for line in lines if line.startswith(f"{watch.PROCESS}: ")]


def git_cannot_be_started(patched, *asking: str) -> None:
    """Have the system refuse to start git for any command opening with one of
    `asking`, as a machine out of processes does, or for every one where none
    is named."""
    start = git_process.git

    def started(root, *arguments, **options):
        if not asking or arguments[0] in asking:
            raise BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable")
        return start(root, *arguments, **options)

    patched.setattr(git_process, "git", started)


def test_git_that_cannot_be_started_to_find_an_inspections_lock_is_asked_again(
        repository, holders, monkeypatch, spawned):
    """An inspection is being followed when another begins in a tree made
    since, and the system will not start git to say where that tree's lock
    lives. That is said once over two looks, and what the first inspection
    writes is printed as ever. Once git can be started the other is followed,
    from its beginning, and git is asked nothing after that."""
    holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, ITS_BEGINNING)
    watched = Watched(repository)
    watched.look()

    elsewhere = twice.another_working_tree(repository)
    holding(holders, "inspection", elsewhere)
    append(inspection.findings_paths(elsewhere, config_of(elsewhere))[1],
           mark(inspection.BEGAN, "docs/") + words("The other's first words."))
    append(log, words("Said meanwhile."))
    with monkeypatch.context() as patched:
        git_cannot_be_started(patched, "rev-parse")
        lines = watched.look() + watched.look()

    assert about(f"inspection ({repository.name})", lines) == [
        "inspector: Said meanwhile."]
    [problem] = problems_in(lines)
    assert elsewhere.name in problem

    following, began, *said = about(f"inspection ({elsewhere.name})", watched.look())
    assert "following" in following and "docs/" in began
    assert said == ["inspector: The other's first words."]
    spawned.clear()
    assert watched.look() == []
    assert spawned == []


def test_a_run_that_starts_while_git_cannot_be_started_is_followed_by_its_number(
        repository, holders, monkeypatch):
    """It has not made its tree, so its brief is looked up on its branch,
    which git reads. It is said to be followed, under its number alone, and
    not that it could not be. Once its tree is found it has its full name."""
    watched = Watched(repository)
    watched.look()
    holding(holders, "run", repository, STORY)
    with monkeypatch.context() as patched:
        git_cannot_be_started(patched)
        lines = watched.look()

    [line] = about(STORY, lines)
    assert "following" in line
    assert not [problem for problem in problems_in(lines)
                if "could not be followed" in problem], lines

    run_dir = a_story_with_a_run(repository, STORY, *BRIEFS[STORY], status=RUNNING)
    append(run_dir / run_status.EVENTS_LOG, f"[{stamp(NOW)}] workflow started\n")
    said = about(name_of(STORY), watched.look())
    assert said[-1] == "workflow started"


def test_a_disk_that_drops_out_for_two_looks_has_nothing_printed_over_again(
        repository, holders, monkeypatch):
    """The common git directory and its listing of the working trees are not
    there for those looks, as on a disk reached over a network. No tree has
    gone, so nothing read of one is read again, and nothing is said to have
    ended. That they could not be looked for is said once."""
    run = Run(holders, repository, STORY)
    elsewhere = twice.another_working_tree(repository)
    holding(holders, "inspection", elsewhere)
    log = inspection.findings_paths(elsewhere, config_of(elsewhere))[1]
    name = f"inspection ({elsewhere.name})"
    watched = Watched(repository)
    watched.look()
    first = run.event("the first event")
    append(run.log, turn("tester") + words("The first words."))
    append(log, ITS_BEGINNING + words("The inspection's first words."))
    lines = watched.look()
    assert run.said(lines) == [first, "tester: The first words."]
    assert inspector_under(name, lines) == ["The inspection's first words."]

    common, refused = worktrees.common_git_dir(repository)
    assert common is not None, refused
    listed, stands = os.listdir, os.path.isdir

    def listing(path="."):
        if str(path) == str(common / "worktrees"):
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", str(path))
        return listed(path)

    with monkeypatch.context() as patched:
        patched.setattr(os, "listdir", listing)
        patched.setattr(os.path, "isdir",
                        lambda path: str(path) != str(common) and stands(path))
        lines = watched.look() + watched.look()
    assert len(lines) == 1 and problems_in(lines) == lines, lines

    recorded = run.event("recorded since")
    append(run.log, words("Said since."))
    append(log, words("The inspection says more."))
    lines = watched.look()
    assert sorted(run.said(lines)) == sorted([recorded, "tester: Said since."])
    assert about(name, lines) == ["inspector: The inspection says more."]


def test_a_file_that_has_not_been_written_yet_is_not_one_that_cannot_be_read(
        repository, holders):
    """A run that has just started has written none of its logs. One that
    appears later is read from its first line, and not joined near its end as
    one that was there and could not be read is."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository)

    assert len(watched.look()) == 1
    assert watched.look() == []
    printed = [f"line {number}" for number in range(watch.JOINED_LINES * LONG)]
    append(run.suite, suite_opening() + "".join(f"{one}\n" for one in printed))
    said = run.said(watched.look())
    assert said[-len(printed):] == [f"suite: {one}" for one in printed]


def test_a_run_whose_lock_cannot_be_read_is_taken_at_the_status_it_recorded(
        repository, holders):
    """Two runs whose locks are unreadable, one recorded as running and one as
    completed: the first is followed, until it records that it has stopped,
    and the second is not. Each lock is said once to be unreadable."""
    runs = {}
    for story_id, status in ((STORY, RUNNING), (OTHER, COMPLETED)):
        runs[story_id] = Run(holders, repository, story_id, status=status)
        runs[story_id].process.killed()
        lock_of(repository, story_id).unlink()
        lock_of(repository, story_id).mkdir()
    watched = Watched(repository)

    lines = watched.look() + watched.look()

    assert "following" in runs[STORY].said(lines)[0]
    assert runs[OTHER].said(lines) == []
    for story_id in runs:
        assert len([line for line in lines
                    if lock_of(repository, story_id).name in line]) == 1, lines

    runs[STORY].records("escalated")
    assert "escalated" in runs[STORY].said(watched.look())[-1]


def its_tree_is_made(root: Path, story_id: str) -> tuple[Path, list[str]]:
    """Have a run that has only taken its lock make its tree and its folder,
    record an event and open an inspection of its own, which says something.
    Answers the folder, and what is printed of it."""
    run_dir = a_story_with_a_run(root, story_id, *BRIEFS[story_id], status=RUNNING)
    append(run_dir / run_status.EVENTS_LOG, f"[{stamp(NOW)}] workflow started\n")
    append(inspection.findings_paths(the_tree_of(root, story_id), config_of(root))[1],
           turn("inspector:" + story_inspection.ORIGIN.format(story_id=story_id))
           + words("The first its inspection says."))
    return run_dir, ["workflow started", "inspector: The first its inspection says."]


@pytest.mark.parametrize("meets_it", [
    "having made its tree since the look before", "before it has made its tree",
    "as the first look at it"])
def test_a_run_goes_on_being_shown_past_a_look_that_could_not_read_its_lock(
        repository, holders, monkeypatch, meets_it):
    """The run is going throughout, and one look cannot find out whether its
    lock is held. The tree that holds the status it recorded had not been seen
    by the look before, or is not made until after, when no status can be read
    either. Nothing says that the run ended until it does, and what it
    recorded and what its own inspection said are printed once, at that look
    or at the next."""
    watched = Watched(repository)
    assert watched.look() == [watch.NOTHING_RUNNING]
    process = holding(holders, "run", repository, STORY)
    lines, made_after = [], meets_it == "before it has made its tree"
    if meets_it != "as the first look at it":
        lines += watched.look()
        assert "following" in about(STORY, lines)[0]

    if not made_after:
        run_dir, printed = its_tree_is_made(repository, STORY)
    with monkeypatch.context() as patched:
        refused = its_lock_cannot_be_looked_at(patched, lock_of(repository, STORY))
        lines += watched.look()
    assert refused, "nothing was refused"
    if made_after:
        run_dir, printed = its_tree_is_made(repository, STORY)
    lines += watched.look()

    found, *said = about(name_of(STORY), lines)
    assert the_tree_of(repository, STORY).name in found
    assert said == printed
    assert not [line for line in about(STORY, lines) if "ended" in line], lines
    [problem] = problems_in(lines)
    assert lock_of(repository, STORY).name in problem

    record_state(run_dir, repository, STORY, status=COMPLETED)
    process.let_go()
    [ended] = about(name_of(STORY), watched.look())
    assert "ended" in ended and COMPLETED in ended


def test_a_story_watched_alone_is_followed_past_looks_its_disk_dropped_out_for(
        repository, holders, monkeypatch):
    """For two looks the run's lock, its folder and its state are all out of
    reach, as on a disk reached over a network, and a lock's file that is not
    there says nothing of why. The run goes on, so the watch prints nothing
    and is not finished, and what the run records afterwards is printed once.
    It is finished once the run has ended."""
    run = Run(holders, repository, STORY)
    watched = Watched(repository, only=STORY)
    watched.look()
    asked: list[Path] = []

    def no_file_there(path: Path, name: str, **keywords) -> exclusive_lock.Look:
        asked.append(path)
        return exclusive_lock.Look(exclusive_lock.CANNOT_SAY)

    with monkeypatch.context() as patched:
        patched.setattr(exclusive_lock, "look", no_file_there)
        patched.setattr(run_status, "find_run_folder", lambda *given: (None, []))
        patched.setattr(run_status, "_try_load_state", lambda run_dir: None)
        assert watched.look() + watched.look() == []
    assert asked, "the run's lock was never looked at"
    assert not watched.watch.finished

    recorded = run.event("recorded since")
    assert run.said(watched.look()) == [recorded]
    assert watched.look() == []

    run.ends()
    [ended] = run.said(watched.look())
    assert "ended" in ended and COMPLETED in ended
    assert watched.watch.finished


def test_a_stage_that_cannot_be_named_does_not_stop_what_its_agent_says(
        repository, holders):
    """The run is joined past the line that opened its agent's turn, and its
    history, which says whose turn it is, is damaged. Its agent's lines are
    printed as an agent's, and as a stage's from the next turn on."""
    run = Run(holders, repository, STORY)
    append(run.run_dir / "execution-history.json", "{{{ not a history")
    append(run.log, words("Said by somebody."))
    watched = Watched(repository)

    said = run.said(watched.look())
    assert said[-1].endswith(": Said by somebody.")

    append(run.log, turn("documenter") + words("My turn."))
    assert run.said(watched.look()) == ["documenter: My turn."]


# --------------------------------------------------------------------------
# What reaches the terminal
# --------------------------------------------------------------------------


def test_a_log_in_another_format_is_followed_by_handing_in_another_renderer(
        repository, holders, monkeypatch):
    """Claude Code's renderer is made to fail wherever it is reached, so what
    is printed of either log came through the one handed in, one made for each
    log with the tree its agent works in."""
    def reached(*arguments):
        raise AssertionError("Claude Code's renderer was reached")

    for reading in ("lines", "timed_lines"):
        monkeypatch.setattr(claude_log.Renderer, reading, reached)
    made_for: list[Path] = []

    class Other:
        """Renders a log whose agent writes `say|words` for what it says."""

        def __init__(self, tree: Path):
            made_for.append(tree)

        def timed_lines(self, written: str) -> tuple[list[str], float | None]:
            kind, _, said = written.partition("|")
            return ([said.upper()] if kind == "say" else []), None

    run = Run(holders, repository, STORY)
    elsewhere = twice.another_working_tree(repository)
    holding(holders, "inspection", elsewhere)
    log = inspection.findings_paths(elsewhere, config_of(elsewhere))[1]
    append(log, mark(inspection.BEGAN, "src/"))
    watched = Watched(repository, renderer=Other)
    watched.look()

    recorded = run.event("tester stage started")
    append(run.log, turn("tester") + "say|hello\nusage|123\n")
    append(log, turn("inspector:src/") + "say|found one\n")
    lines = watched.look()

    assert run.said(lines) == [recorded, "tester: HELLO"]
    assert about(f"inspection ({elsewhere.name})", lines)[-1] == "inspector: FOUND ONE"
    assert {tree.resolve() for tree in made_for} == {run.tree.resolve(),
                                                     elsewhere.resolve()}


#: What a program can write that a terminal acts on or cannot show: clearing
#: it, retitling it, colour by either spelling, the controls of one byte, a
#: line ended by a character other than a line feed, and text told to run
#: backwards.
NASTY = ("\x1b[2J\x1b]0;a title\x07\x9b31m\x1b[38;5;196mred\x1b[0m\x00\x07\x08\x0b\x7f"
         "\x85\u2028\u202egnp.exe\u2066\x1bM")

#: What is left of the escape sequences above where the character that opens
#: each is taken out alone.
LEFT_BEHIND = ("[2J", "a title", "31m", "38;5;196m", "[0m", "gnp.exeM")


def unprintable(text: str) -> list[str]:
    """Every character of `text` a terminal would act on, or could not take."""
    reorders = "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
    return [character for character in text
            if unicodedata.category(character) in ("Cc", "Cs", "Zl", "Zp")
            or character in reorders]


def test_no_control_character_anything_wrote_reaches_the_terminal(
        repository, holders):
    """Written by an event, an agent, a program in an agent's log, a suite,
    and an inspection's account of itself. Each line is still printed, with
    the words on either side of what was taken out, and an escape sequence is
    taken out whole, leaving none of its letters among them."""
    assert unprintable(NASTY), "the same check sees what it is looking for"
    bare = "".join(one for one in NASTY if not unprintable(one))
    assert all(left in bare for left in LEFT_BEHIND), "so does the one for what is left"
    run = Run(holders, repository, STORY)
    inspecting = holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    append(log, mark(inspection.BEGAN, f"opens{NASTY}closes"))
    watched = Watched(repository)
    watched.look()

    def said_by(who: str) -> str:
        return f"{who} opens{NASTY}{who} closes"

    run.event(said_by("event"))
    append(run.log, turn("tester") + json.dumps({"type": "assistant", "message": {
        "content": [{"type": "text", "text": said_by("agent") + "\ud83d"}]}}) + "\n")
    append(run.log, said_by("program") + "\n")
    append(run.suite, suite_opening() + said_by("suite") + "\r\n")
    append(log, mark(inspection.ENDED, said_by("inspection")))
    inspecting.let_go()
    watched.look()

    assert [line for line in watched.printed if unprintable(line)] == []
    whole = "\n".join(watched.printed)
    for who in ("event", "agent", "program", "suite", "inspection"):
        assert f"{who} opens" in whole and f"{who} closes" in whole, who
    assert "red" in whole and "gnp.exe" in whole
    assert [left for left in LEFT_BEHIND if left in whole] == []
