"""Independent validation for story-319 (brief #710): every line `l5-watch`
prints opens with when it happened.

Someone following a run could not tell when most of what they read happened:
the run's events carried a date and time, and what its agents said and did,
what its suite printed and what the watch said itself carried none. Every line
the watch prints while it watches now opens with a date and time in brackets,
in the form the harness declares for its events and in local time, and then
the line as it read before. Written from the story's acceptance criteria rather
than from the implementation, over real working trees, with each run and each
inspection held by a process of its own:

  * **an agent's line** opens with the moment its record carries, every line
    of one record with the same, as it is read and on joining;
  * **any other line made from what a followed file holds** — what a suite
    prints, its opening line among it; an agent's record with no time, one
    that cannot be read, or one whose time local time cannot show; a line
    that is not a record; the lines the harness writes there itself — opens
    with when the file had last been written as of the read that gave it, or with the time of that read where that is
    earlier, as it is read and on joining. So what piled up while nobody read
    what was printed, or while the file could not be read, is not dated as
    new;
  * **an event's line** opens with the time its line in events.log carries,
    exactly as written there, with no second time after its name; each further
    line of an event of several carries none, its name standing where the
    names around it stand;
  * **the watch's own lines** open with the time they are said, by the clock
    the watch is given;
  * **what it prints before it starts watching** carries no time.

Every expected time is worked out from this module's own input — a record's
moment, a file's last-write time set into the past or past the watch's clock,
the clock handed to the watch — through the declared form, and in each test
those are kept apart, so a line given the time of the wrong one fails. How a
line opens around its time is the watch's own `OPENING`, and the opening a run's
events carry is shown to be the same.

Lines are kept as they are printed by `Seen`, which is `Watched` keeping each
whole as well as read past its time. Nothing here invokes a model, sleeps or
reads a clock.
"""
from __future__ import annotations

import errno
import sys
from datetime import datetime, timedelta, timezone

import pytest

import claude_log
import conftest
import inspection
import local_time
import run_status
import story_inspection
import watch
import worktrees

from test_a_story_is_not_run_twice_at_once import holders, holding  # noqa: F401 - a fixture used by name
from test_an_agents_log_reads_as_lines_a_person_reads import written_at
from test_l5_watch_follows_everything_running import (
    BRIEFS,
    L5_WATCH_SCRIPT,
    Entered,
    Opened,
    Run,
    Watched,
    append,
    its_tree_is_made,
    mark,
    name_of,
    past_the_time,
    suite_opening,
    turn,
    words,
)
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401 - a fixture used by name
    NOW,
    STORY,
    config_of,
    repository,
    the_tree_of,
)
from test_the_status_says_how_long_each_story_has_been_where_it_is import stamp


class Seen(Watched):
    """`Watched`, keeping each line as well as it was printed, its time and
    all, in `whole`."""

    def __init__(self, root, **options):
        self.whole: list[str] = []
        super().__init__(root, **options)

    def _print(self, line: str) -> None:
        self.whole.append(line)
        super()._print(line)

    def look_whole(self) -> list[str]:
        """Look once, and answer what that printed, each line whole."""
        before = len(self.whole)
        self.look()
        return self.whole[before:]


def opening(moment: float) -> str:
    """How a line given `moment` opens: the moment written in the declared
    form, in local time, by the standard library rather than by the module
    under test, where the watch's opening puts a time."""
    return watch.OPENING.format(when=stamp(moment))


def under(name: str, whole: list[str]) -> list[tuple[str, str]]:
    """Each line printed about `name`, as what opens it before the name and
    what it says after the name."""
    found = []
    for line in whole:
        said = past_the_time(line)
        if said.startswith(f"{name} "):
            found.append((line[:len(line) - len(said)], said[len(name):].strip()))
    return found


def opens_with_a_time(line: str) -> bool:
    """Whether `line` opens with a time where the watch's opening puts one: a
    text the declared form reads."""
    before, _, after = watch.OPENING.partition("{when}")
    if not line.startswith(before):
        return False
    rest = line[len(before):]
    return after in rest and local_time.read(rest[:rest.index(after)]) is not None


# --------------------------------------------------------------------------
# An agent's line
# --------------------------------------------------------------------------


@pytest.mark.parametrize("when", ["as it is read", "on joining"])
def test_an_agents_line_opens_with_the_moment_its_record_carries_each_line_of_one_alike(
        repository, holders, when):
    """Two records, one of two lines written with an offset west of UTC and
    one in UTC ending in Z, each at a moment apart from the watch's clock and
    from when the log was last written. Each line opens with its record's
    moment in local time, and both lines of the first with the same."""
    run = Run(holders, repository, STORY)
    first, second = NOW - 5000.25, NOW - 4000
    seen = Seen(repository)
    if when == "as it is read":
        seen.look()
    append(run.log, turn("implementer")
           + words("The first line.\nThe second line.",
                   timestamp=written_at(first, timedelta(hours=-7)))
           + words("A later word.", timestamp=written_at(second)))
    conftest.set_modification_time(run.log, NOW - 600)

    said = under(run.name, seen.look_whole())

    assert said[-3:] == [(opening(first), "implementer: The first line."),
                         (opening(first), "implementer: The second line."),
                         (opening(second), "implementer: A later word.")]


def test_a_record_whose_time_local_time_cannot_show_opens_with_when_its_file_was_last_written(
        repository, holders, monkeypatch):
    """A record whose time is a second before 1970, which Windows' local time
    cannot show, is printed rather than dropped, and its line opens as a line
    whose record carries no time does: with when the log was last written,
    half an hour before the watch's clock. Local time is made to refuse a
    moment before 1970 here as Windows' does, so the case is met on every
    system, and writes every other moment as the module does. The record's
    time is composed by arithmetic from 1970 rather than by `written_at`,
    whose conversion Windows refuses for that moment too."""
    writes = local_time.written

    def as_windows_writes(moment=None):
        if moment is not None and moment < 0:
            raise OSError(errno.EINVAL, "Invalid argument")
        return writes(moment)

    monkeypatch.setattr(local_time, "written", as_windows_writes)
    before_1970 = datetime(1970, 1, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
    with pytest.raises(OSError):
        local_time.written(before_1970.timestamp())
    run = Run(holders, repository, STORY)
    seen = Seen(repository)
    seen.look()
    append(run.log, turn("implementer") + words(
        "Said before 1970.",
        timestamp=before_1970.isoformat(timespec="milliseconds").replace("+00:00", "Z")))
    last_written = seen.now - 1800
    conftest.set_modification_time(run.log, last_written)

    said = under(run.name, seen.look_whole())

    assert said[-1] == (opening(last_written), "implementer: Said before 1970."), said


# --------------------------------------------------------------------------
# A line with no time of its own
# --------------------------------------------------------------------------


def the_suites_output(run: Run):
    """What a suite prints, the line the harness opens its run with first."""
    return (run.suite, suite_opening(NOW - 9000) + "....... [ 37%]\n", 2,
            "suite: ....... [ 37%]")


def a_record_with_no_time(run: Run):
    return (run.log, turn("implementer") + words("Said with no time."), 1,
            "implementer: Said with no time.")


def a_record_whose_time_cannot_be_read(run: Run):
    return (run.log, turn("implementer") + words("Said at no time.", timestamp="yesterday"),
            1, "implementer: Said at no time.")


def a_line_that_is_not_a_record(run: Run):
    return (run.log, turn("implementer") + "warning: a program wrote this\n", 1,
            "implementer: warning: a program wrote this")


def a_record_cut_short(run: Run):
    return (run.log, turn("implementer") + words("Cut short.")[:-6] + "\n", 1,
            f"implementer: {claude_log.UNREADABLE}")


#: What a followed file may hold that carries no time of its own: each as the
#: file it is written to, what is written, how many lines are printed of it
#: and what the last of them says after the name.
WITHOUT_A_TIME = {
    "the suite's output": the_suites_output,
    "a record with no time": a_record_with_no_time,
    "a record whose time cannot be read": a_record_whose_time_cannot_be_read,
    "a line that is not a record": a_line_that_is_not_a_record,
    "a record cut short": a_record_cut_short,
}


@pytest.mark.parametrize("earlier", ["the file's last write", "the read"])
@pytest.mark.parametrize("when", ["as it is read", "on joining"])
@pytest.mark.parametrize("held", WITHOUT_A_TIME)
def test_a_line_with_no_time_of_its_own_opens_with_when_its_file_was_last_written(
        repository, holders, held, when, earlier):
    """The file is last written half an hour before the watch's clock, or half
    an hour after it; and where it is read on from, the clock has moved on ten
    minutes since the look before, as it does while nobody reads what is
    printed. Every line opens with the file's last write where that is the
    earlier, and with the time of the read where that is."""
    run = Run(holders, repository, STORY)
    seen = Seen(repository)
    if when == "as it is read":
        seen.look()
        seen.now += 600
    path, written, count, last = WITHOUT_A_TIME[held](run)
    append(path, written)
    last_written = seen.now - 1800 if earlier == "the file's last write" else seen.now + 1800
    conftest.set_modification_time(path, last_written)
    expected = opening(last_written if earlier == "the file's last write" else seen.now)

    said = under(run.name, seen.look_whole())[-count:]

    assert said[-1][1] == last
    assert [opened for opened, _ in said] == [expected] * count


def test_the_list_of_files_an_inspection_did_not_read_opens_with_when_the_log_was_last_written(
        repository, holders):
    """A line the harness writes in an agent's log, said once a whole look has
    added nothing to the list, at a look later than the one that read it. The
    log was last written half an hour before the watch's clock."""
    run = Run(holders, repository, STORY)
    seen = Seen(repository)
    seen.look()
    story_inspection.write_detail(run.tree, config_of(repository), STORY,
                                  ["one/unread.py", "two/unread.py"], [],
                                  position=inspection.POSITIONS[0], attempt=1)
    last_written = NOW - 1800
    conftest.set_modification_time(run.log, last_written)

    said = under(run.name, seen.look_whole() + seen.look_whole())

    [(opened, text)] = said
    assert run.log.name in text
    assert opened == opening(last_written)


def test_what_was_written_while_its_file_could_not_be_read_is_not_dated_as_new(
        repository, holders, monkeypatch):
    """The suite's copy is shut for a look, in which the suite prints a line
    and the file is last written. Once it can be read, at a look with the
    watch's clock an hour past where it began, the line opens with when the
    file was last written, not with the read that finally gave it."""
    run = Run(holders, repository, STORY)
    append(run.suite, suite_opening())
    seen = Seen(repository)
    seen.look()
    opened = Opened(monkeypatch)
    opened.refused.add(run.suite)
    append(run.suite, "printed while it could not be read\n")
    last_written = NOW + 300
    conftest.set_modification_time(run.suite, last_written)
    seen.now = NOW + 600
    assert not [line for line in seen.look_whole() if "printed while" in line]

    opened.refused.clear()
    seen.now = NOW + 3600
    said = under(run.name, seen.look_whole())

    assert said == [(opening(last_written), "suite: printed while it could not be read")]


def test_an_inspections_lines_open_with_when_its_log_was_last_written_and_its_end_when_it_is_said(
        repository, holders):
    """An `l5-inspect` begins, says what it is over and what its agent says,
    all of it in a log last written before the watch's clock; then says more
    and ends. Its beginning, its scope and its agent's words open with when the
    log was last written as each was read, and that it ended, which the watch
    says, with the time it says it."""
    inspecting = holding(holders, "inspection", repository)
    log = inspection.findings_paths(repository, config_of(repository))[1]
    name = f"inspection ({repository.name})"
    seen = Seen(repository)
    [(opened, following)] = under(name, seen.look_whole())
    assert opened == opening(NOW) and "following" in following

    append(log, mark(inspection.BEGAN, "src/", NOW - 9000) + turn("inspector:src/")
           + words("Reading src first."))
    begun = NOW - 1200
    conftest.set_modification_time(log, begun)
    seen.now = NOW + 600
    said = under(name, seen.look_whole())
    assert said[-1] == (opening(begun), "inspector: Reading src first.")
    assert len(said) == 3 and {opened for opened, _ in said} == {opening(begun)}, said

    append(log, words("Done.") + mark(inspection.ENDED, "found 1, filed 1"))
    done = NOW + 650
    conftest.set_modification_time(log, done)
    inspecting.let_go()
    seen.now = NOW + 700
    said = under(name, seen.look_whole())

    assert said[0] == (opening(done), "inspector: Done.")
    assert said[-1][0] == opening(NOW + 700) and "ended" in said[-1][1]


# --------------------------------------------------------------------------
# An event's line
# --------------------------------------------------------------------------


@pytest.mark.parametrize("when", ["as it is read", "on joining"])
def test_an_events_line_opens_with_the_time_its_line_in_events_log_carries_and_no_other(
        repository, holders, when):
    """The event is recorded at a moment apart from the watch's clock and from
    when events.log was last written. Its line opens with what opens its line
    in events.log, exactly, which is how the watch opens a line given that
    moment; the name and the event's words follow, and the time is not said
    again."""
    run = Run(holders, repository, STORY)
    seen = Seen(repository)
    seen.now = NOW + 600
    if when == "as it is read":
        seen.look()
    recorded = run.event("implementer stage started", NOW - 777)
    conftest.set_modification_time(run.events, NOW - 1500)
    in_the_log = run.events.read_text(encoding="utf-8").splitlines()[-1]
    its_opening = in_the_log[:len(in_the_log) - len(recorded)]

    lines = seen.look_whole()

    assert (its_opening, recorded) in under(run.name, lines)
    assert its_opening == opening(NOW - 777)
    [printed] = [line for line in lines if line.endswith(recorded)]
    assert printed.count(stamp(NOW - 777)) == 1, printed


def test_each_further_line_of_an_event_of_several_carries_no_time_and_its_name_stands_with_the_others(
        repository, holders):
    """An event of three lines, and then what an agent says. The event's first
    line opens with its time and the agent's with its record's; the event's
    further lines open with blank space alone, and the name on every one of
    these lines stands in one column."""
    run = Run(holders, repository, STORY)
    seen = Seen(repository)
    seen.look()
    run.event("implementer stage started\nwith a second line\nand a third", NOW - 60)
    append(run.log, turn("implementer")
           + words("The agent's words.", timestamp=written_at(NOW - 30)))

    printed = [line for line in seen.look_whole() if run.name in line]

    first, second, third, agent = printed
    column = first.index(run.name)
    assert first[:column] == opening(NOW - 60)
    assert agent.index(run.name) == column and agent[:column] == opening(NOW - 30)
    for further in (second, third):
        assert further.index(run.name) == column, printed
        assert further[:column].strip() == "", further
        assert not opens_with_a_time(further)
    # The control for the two lines above that carry none: the same check sees
    # the time the event's first line carries.
    assert opens_with_a_time(first)


# --------------------------------------------------------------------------
# The watch's own lines
# --------------------------------------------------------------------------


def test_that_nothing_is_running_is_said_with_the_time_it_is_said(repository):
    seen = Seen(repository)
    seen.now = NOW + 100

    assert seen.look_whole() == [opening(NOW + 100) + watch.NOTHING_RUNNING]


def test_the_watchs_own_lines_about_a_run_open_with_the_time_they_are_said(
        repository, holders, monkeypatch):
    """A run is followed before it has made its tree, is found working in it,
    goes quiet, has its events shut for a look, and ends. Each thing the watch
    says of it opens with the watch's clock at that look. From the look that
    finds its folder, its events.log was last written long before, so a line
    given the time its file was last written would open with another."""
    seen = Seen(repository)
    seen.look()
    process = holding(holders, "run", repository, STORY)
    seen.now = NOW + 100
    [(opened, following)] = under(STORY, seen.look_whole())
    assert opened == opening(NOW + 100) and "following" in following

    run_dir, _ = its_tree_is_made(repository, STORY)
    events = run_dir / run_status.EVENTS_LOG
    conftest.set_modification_time(events, NOW - 5000)
    tree = the_tree_of(repository, STORY)
    seen.now = NOW + 200
    [working] = [said for said in under(name_of(STORY), seen.look_whole())
                 if tree.name in said[1]]
    assert working[0] == opening(NOW + 200)

    seen.now = NOW + 200 + watch.QUIET_SECONDS
    [(opened, going)] = under(name_of(STORY), seen.look_whole())
    assert opened == opening(seen.now) and "still going" in going

    append(events, f"[{stamp(NOW + 250)}] recorded while it could not be read\n")
    conftest.set_modification_time(events, NOW - 5000)
    shut = Opened(monkeypatch)
    shut.refused.add(events)
    seen.now += 1
    problems = [line for line in seen.look_whole()
                if past_the_time(line).startswith(f"{watch.PROCESS}: ")]
    assert problems and any(events.name in line for line in problems), problems
    assert all(line.startswith(opening(seen.now)) for line in problems), problems

    shut.refused.clear()
    conftest.set_modification_time(events, NOW - 5000)
    process.killed()
    seen.now += 1
    lines = seen.look_whole()
    said = under(name_of(STORY), lines)
    assert said[-1][0] == opening(seen.now) and "ended" in said[-1][1], said
    assert lines[-1] == opening(seen.now) + watch.NOTHING_RUNNING


# --------------------------------------------------------------------------
# Before it starts watching
# --------------------------------------------------------------------------


def a_story_that_is_not_running(repository, holders, monkeypatch, capsys) -> Entered:
    Run(holders, repository, STORY).ends("escalated")
    return Entered(monkeypatch, capsys, repository, None, STORY)


def a_story_nobody_here_knows(repository, holders, monkeypatch, capsys) -> Entered:
    return Entered(monkeypatch, capsys, repository, None, "story-404")


def a_repository_whose_runs_cannot_be_found(repository, holders, monkeypatch,
                                            capsys) -> Entered:
    monkeypatch.setattr(worktrees, "common_git_dir",
                        lambda root: (None, ["its git directory is not there"]))
    return Entered(monkeypatch, capsys, repository)


@pytest.mark.parametrize("refused", [
    a_story_that_is_not_running, a_story_nobody_here_knows,
    a_repository_whose_runs_cannot_be_found])
def test_what_l5_watch_says_when_there_is_nothing_it_will_watch_carries_no_time(
        repository, holders, monkeypatch, capsys, refused):
    """A refusal, as no command's carries a time, and why nothing can be
    watched: each line of it as the command has always given it."""
    entered = refused(repository, holders, monkeypatch, capsys)

    assert entered.status == 1 and entered.out == []
    said = entered.err.splitlines()
    assert said, "nothing was said"
    assert not [line for line in said if opens_with_a_time(line)], said
    assert said[0].startswith(f"{watch.PROCESS}: "), said
    # The control: the same check sees a time put where the watch puts one.
    assert opens_with_a_time(opening(NOW) + said[0])


def test_a_misuse_of_its_arguments_carries_no_time(repository, monkeypatch, capsys):
    script = conftest.load_script("l5-watch", name="l5_watch_misused_without_a_time")

    def watches(*arguments, **options) -> int:
        raise AssertionError("a misuse of its arguments was watched")

    monkeypatch.setattr(script.watch, "main", watches)
    monkeypatch.chdir(repository)
    monkeypatch.setattr(sys, "argv", [L5_WATCH_SCRIPT.name, BRIEFS[STORY][0],
                                      "--inspections"])
    capsys.readouterr()
    with pytest.raises(SystemExit) as ended:
        script.main()
    said = capsys.readouterr()

    lines = said.err.splitlines()
    assert ended.value.code != 0
    assert said.out == "" and lines
    assert not [line for line in lines if opens_with_a_time(line)], lines
    # The control: the same check sees a time put where the watch puts one.
    assert opens_with_a_time(opening(NOW) + lines[-1])
