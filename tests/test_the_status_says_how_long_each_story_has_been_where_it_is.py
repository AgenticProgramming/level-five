"""Independent validation for story-229: each row says how long its story has
been in the state shown, and a row a day or more in its state stands out on a
terminal.

Every age here is measured against a clock the test supplies — the listing
takes the current time as a parameter — and every source an age is read from
is set to a known moment before it: a run's execution history written with its
own timestamps, a planning record's and a plan's modification time set --
that time alone, through the suite's helper for it, so neither file looks
unused to the cleaner that helper describes -- and a branch's tip committed
at a stated date. So each assertion is an exact figure,
and none depends on how long anything took. The one path that reads the
machine's clock is `main`, which is asked only whether it highlights a row
whose source is years old; no wall-clock bound appears anywhere.

The kinds that mark a change of a run's state are read off the execution log's
declaration, exactly as the listing reads them, so this module names none of
them; the entry that changes nothing is a kind this module makes up and shows
is not declared. A span's spelling is checked by its digits alone — day count,
then zero-padded hours, then zero-padded minutes — so the letters between them
stay the implementer's to choose, and a cell with no figure is compared against
the module's own declaration of what such a cell shows.

Trees and runs are built with the helpers of
`tests/test_the_status_lists_every_story_in_flight_wherever_its_work_lives.py`,
which build through `conftest`.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

import conftest

import plan_approval
import plan_run_offer
import run_status
import story_coordinator
import terminal_input

from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    APPROVED, FINISHED, L5_STATUS, NOW, PLANNING, STORY, WAITING, a_planning_tree,
    a_run, a_story_branch, an_approved_branch, config_of, git_path, listing_from,
    plan_of, repository, row)

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR

#: A moment far enough before any machine's clock that a row aged from it is
#: a day or more in its state wherever and whenever the suite runs.
LONG_AGO = time.mktime((2020, 1, 15, 12, 0, 0, 0, 0, -1))


def declared_changes() -> list[str]:
    """The kinds the execution log's declaration routes there: the kinds that
    mark a change of a run's state, located by `execution_log_name` rather
    than by filename."""
    declarations = story_coordinator.history_log_declarations()
    log = story_coordinator.execution_log_name(declarations)
    assert log is not None
    event = declarations[log]["properties"][story_coordinator.HISTORY_EVENT_PROPERTY]
    return sorted(event["enum"])


CHANGES = declared_changes()

#: Two kinds that change a run's state, standing for one it stopped with and a
#: later one it continued with: the first and the last of the declared kinds
#: once `declared_changes` has sorted them by name, so which two they are
#: follows from what the declaration holds and not from the order it lists them
#: in.
STOPPED, CONTINUED = CHANGES[0], CHANGES[-1]

#: An entry that changes no state: a kind made up here, and shown to be one
#: the declaration does not route.
CHANGES_NOTHING = "an-entry-this-test-made-up"
assert CHANGES_NOTHING not in CHANGES


def stamp(when: float) -> str:
    """A history timestamp for `when`, in the form the history is written in."""
    return time.strftime(story_coordinator.HISTORY_TIMESTAMP_FORMAT,
                         time.localtime(when))


def with_history(run_dir: Path, entries: list[tuple[str, float]]) -> Path:
    """The run's execution history: each entry a kind and how long before
    `NOW` it was recorded, oldest first."""
    (run_dir / "execution-history.json").write_text(json.dumps([
        {story_coordinator.HISTORY_EVENT_PROPERTY: kind, "timestamp": stamp(NOW - ago)}
        for kind, ago in entries]) + "\n", encoding="utf-8")
    return run_dir


def rows_of(root: Path) -> dict:
    return {each.story_id: each
            for each in run_status.in_flight(root, config_of(root), NOW).rows}


# --------------------------------------------------------------------------
# How a span reads
# --------------------------------------------------------------------------


@pytest.mark.parametrize("days, hours, minutes, seconds", [
    (0, 0, 0, 0),
    (0, 0, 0, 59),
    (0, 0, 7, 0),
    (0, 4, 45, 0),
    (0, 23, 59, 59),
    (1, 0, 0, 0),
    (3, 2, 5, 30),
    (12, 10, 0, 0),
    (400, 0, 1, 0),
])
def test_a_span_reads_as_a_day_count_always_present_then_padded_hours_and_minutes(
        days, hours, minutes, seconds):
    """The day count is there even at zero, and hours and minutes are two
    digits each; seconds are not shown, so a span is read down to its
    minute."""
    text = run_status.duration(days * DAY + hours * HOUR + minutes * MINUTE + seconds)

    assert re.findall(r"\d+", text) == [str(days), f"{hours:02d}", f"{minutes:02d}"]


def test_a_span_with_no_figure_reads_as_the_cell_with_no_value():
    assert run_status.duration(None) == run_status.NO_FIGURE
    assert not re.search(r"\d", run_status.NO_FIGURE)


# --------------------------------------------------------------------------
# A run: since its latest change of state, and since it last recorded anything
# --------------------------------------------------------------------------


def test_a_runs_age_is_since_its_latest_change_and_its_quiet_since_its_latest_entry(
        repository):
    """A run started three days ago, stopped two days ago, continued an hour
    ago and last recorded something ten minutes ago: in its state for an hour,
    quiet for ten minutes. Both figures are in its row as the listing prints
    it, and in its detail."""
    with_history(a_run(repository, STORY), [
        (CHANGES_NOTHING, 3 * DAY),
        (STOPPED, 2 * DAY),
        (CONTINUED, HOUR),
        (CHANGES_NOTHING, 10 * MINUTE),
    ])

    found = rows_of(repository)[STORY]

    assert found.age == HOUR
    assert found.quiet == 10 * MINUTE
    cells = row(listing_from(repository), STORY)
    assert run_status.duration(HOUR) in cells
    assert run_status.duration(10 * MINUTE) in cells
    detail = run_status.format_detail(repository, STORY, now=NOW)
    assert run_status.duration(HOUR) in detail
    assert run_status.duration(10 * MINUTE) in detail


def test_a_resumed_run_reads_the_time_since_it_resumed_not_since_it_first_started(
        repository):
    """The case the criterion names: days stopped, then resumed an hour ago,
    reads one hour. The control is the same run before it resumed, which
    reads the two days since it stopped — so the hour is the resume being
    read, not a figure the run would have had anyway."""
    run_dir = a_run(repository, STORY)
    with_history(run_dir, [(CHANGES_NOTHING, 3 * DAY), (STOPPED, 2 * DAY)])
    assert rows_of(repository)[STORY].age == 2 * DAY

    with_history(run_dir, [(CHANGES_NOTHING, 3 * DAY), (STOPPED, 2 * DAY),
                           (CONTINUED, HOUR)])

    assert rows_of(repository)[STORY].age == HOUR


def test_a_run_that_recorded_no_change_of_state_is_aged_from_its_first_entry(repository):
    with_history(a_run(repository, STORY), [
        (CHANGES_NOTHING, 5 * HOUR),
        (CHANGES_NOTHING, 20 * MINUTE),
    ])

    found = rows_of(repository)[STORY]

    assert found.age == 5 * HOUR
    assert found.quiet == 20 * MINUTE


def missing(run_dir: Path) -> None:
    (run_dir / "execution-history.json").unlink(missing_ok=True)


def not_json(run_dir: Path) -> None:
    (run_dir / "execution-history.json").write_text("{not json", encoding="utf-8")


def unreadable_timestamps(run_dir: Path) -> None:
    (run_dir / "execution-history.json").write_text(json.dumps([
        {story_coordinator.HISTORY_EVENT_PROPERTY: STOPPED, "timestamp": "not a time"},
        {story_coordinator.HISTORY_EVENT_PROPERTY: CHANGES_NOTHING, "timestamp": 12},
    ]), encoding="utf-8")


def in_the_future(run_dir: Path) -> None:
    with_history(run_dir, [(STOPPED, -HOUR), (CHANGES_NOTHING, -2 * HOUR)])


@pytest.mark.parametrize("spoil", [missing, not_json, unreadable_timestamps,
                                   in_the_future])
def test_a_run_whose_history_cannot_give_a_true_figure_gives_none(repository, spoil):
    """No figure rather than a wrong one: the row is still there, with the
    state it records, and both its figures are the cell with no value."""
    run_dir = a_run(repository, STORY)
    spoil(run_dir)

    found = rows_of(repository)[STORY]
    cells = row(listing_from(repository), STORY)

    assert found.age is None and found.quiet is None
    assert cells.count(run_status.NO_FIGURE) == 2, cells


# --------------------------------------------------------------------------
# Trees and branches with no run
# --------------------------------------------------------------------------


def test_a_tree_being_planned_is_aged_from_its_planning_record(repository):
    tree = a_planning_tree(repository, PLANNING)
    conftest.set_modification_time(git_path(tree, plan_approval.PLANNING_RECORD),
                                   NOW - 2 * HOUR - 5 * MINUTE)

    assert rows_of(repository)[PLANNING].age == 2 * HOUR + 5 * MINUTE


def test_a_plan_waiting_for_approval_is_aged_from_when_it_was_last_written(repository):
    tree = a_planning_tree(repository, WAITING, plan=True)
    conftest.set_modification_time(git_path(tree, plan_approval.PLANNING_RECORD),
                                   NOW - 9 * DAY)
    conftest.set_modification_time(plan_of(tree, WAITING), NOW - 3 * DAY - 5 * MINUTE)

    assert rows_of(repository)[WAITING].age == 3 * DAY + 5 * MINUTE


ON_A_TREE = "story-015"


def test_a_branch_with_no_run_is_aged_from_its_tip_commit(repository):
    """Approved or finished on a branch no tree stands on, and approved with a
    tree on its branch: each since the branch's tip was committed. An approved
    branch carries the story's plan committed, which is what the branch rule
    reads approved off (story-236)."""
    a_story_branch(repository, FINISHED, finished=True, when=NOW - 26 * HOUR)
    an_approved_branch(repository, APPROVED, when=NOW - 50 * MINUTE)
    an_approved_branch(repository, ON_A_TREE, when=NOW - 4 * DAY)
    conftest.worktree_a_run_left(repository, ON_A_TREE)

    found = rows_of(repository)

    assert found[FINISHED].age == 26 * HOUR
    assert found[APPROVED].age == 50 * MINUTE
    assert found[ON_A_TREE].age == 4 * DAY
    assert found[ON_A_TREE].state == run_status.APPROVED_NOT_RUN


def record_gone(tree: Path) -> None:
    git_path(tree, plan_approval.PLANNING_RECORD).unlink()


def record_in_the_future(tree: Path) -> None:
    conftest.set_modification_time(git_path(tree, plan_approval.PLANNING_RECORD),
                                   NOW + HOUR)


@pytest.mark.parametrize("spoil", [record_gone, record_in_the_future])
def test_a_planning_tree_whose_record_cannot_give_a_true_figure_gives_none(
        repository, spoil):
    spoil(a_planning_tree(repository, PLANNING))

    found = rows_of(repository)[PLANNING]

    assert found.state == run_status.BEING_PLANNED
    assert found.age is None


def test_a_plan_written_in_the_future_and_a_branch_committed_there_give_no_figure(
        repository):
    tree = a_planning_tree(repository, WAITING, plan=True)
    conftest.set_modification_time(plan_of(tree, WAITING), NOW + DAY)
    a_story_branch(repository, APPROVED, finished=False, when=NOW + DAY)

    found = rows_of(repository)

    assert found[WAITING].age is None
    assert found[APPROVED].age is None


# --------------------------------------------------------------------------
# The highlight
# --------------------------------------------------------------------------


def highlighted(listing: str) -> set[str]:
    """The stories whose rows are wrapped in the highlight."""
    found = set()
    for line in listing.splitlines():
        if line.startswith(run_status.HIGHLIGHT) and line.endswith(run_status.HIGHLIGHT_END):
            found.add(line[len(run_status.HIGHLIGHT):].split()[0])
    return found


UNDER_A_DAY = "story-012"
AT_A_DAY = "story-013"
DAYS = "story-014"


def a_repository_with_rows_of_every_age(repository: Path) -> Path:
    """A minute short of the threshold the listing highlights from, exactly
    at it, several times it, and a run with no figure at all. The threshold
    is the one the module declares, so the rows sit around it whatever it
    is."""
    threshold = run_status.A_DAY
    for story_id, age in ((UNDER_A_DAY, threshold - MINUTE),
                          (AT_A_DAY, threshold), (DAYS, 3 * threshold)):
        conftest.set_modification_time(
            git_path(a_planning_tree(repository, story_id),
                     plan_approval.PLANNING_RECORD), NOW - age)
    a_run(repository, STORY)
    return repository


def test_only_rows_a_day_or_more_in_their_state_are_highlighted_and_only_when_asked(
        repository):
    """A row as old as the declared threshold or older is wrapped: the row a
    minute short of it is plain, the row exactly at it and the row several
    times past it are wrapped, and
    neither the header nor a row with no figure is. Not asked for, nothing is
    wrapped at all."""
    a_repository_with_rows_of_every_age(repository)

    asked = listing_from(repository, highlight=True)
    plain = listing_from(repository, highlight=False)

    assert highlighted(asked) == {AT_A_DAY, DAYS}, asked
    assert run_status.HIGHLIGHT not in plain
    assert [line.replace(run_status.HIGHLIGHT, "").replace(run_status.HIGHLIGHT_END, "")
            for line in asked.splitlines()] == plain.splitlines()


@pytest.mark.parametrize("terminal, no_color, expected", [
    (True, None, True),
    (True, "", True),
    (True, "1", False),
    (False, None, False),
    (False, "", False),
])
def test_main_highlights_only_on_a_terminal_with_no_color_unset_or_empty(
        repository, monkeypatch, capsys, terminal, no_color, expected):
    """Whether standard output is a terminal is asked of `can_prompt`, with the
    stream the listing is printed to, and is supplied here; so is NO_COLOR.
    The row is years old, so it is a day or more in its state whatever the
    machine's clock says."""
    conftest.set_modification_time(
        git_path(a_planning_tree(repository, PLANNING),
                 plan_approval.PLANNING_RECORD), LONG_AGO)
    asked: list[bool] = []

    def can_prompt(stream) -> bool:
        asked.append(stream is sys.stdout)
        return terminal

    monkeypatch.setattr(plan_run_offer, "can_prompt", can_prompt)
    # A terminal supplied here is one whose console interprets colour, as a
    # macOS or Linux terminal always does: on Windows the shared colour rule
    # also asks the console, and a test runner's has none.
    monkeypatch.setattr(terminal_input, "enable_vt_output", lambda **_: True)
    if no_color is None:
        monkeypatch.delenv(run_status.NO_COLOR, raising=False)
    else:
        monkeypatch.setenv(run_status.NO_COLOR, no_color)

    assert run_status.main(repository) == 0
    out = capsys.readouterr().out

    assert asked == [True], "the terminal question is asked of standard output"
    assert (PLANNING in highlighted(out)) is expected, out
    if not expected:
        assert run_status.HIGHLIGHT not in out


def test_the_shipped_command_prints_plain_text_into_a_pipe(repository, monkeypatch,
                                                           capsys):
    """The entry point with its output piped and NO_COLOR unset prints no
    highlight for a row years in its state. The control is the same
    repository asked through `main` with a terminal supplied, which does."""
    conftest.set_modification_time(
        git_path(a_planning_tree(repository, PLANNING),
                 plan_approval.PLANNING_RECORD), LONG_AGO)
    environment = {name: value for name, value in os.environ.items()
                   if name != run_status.NO_COLOR}

    piped = subprocess.run([sys.executable, str(L5_STATUS)], cwd=repository,
                           capture_output=True, text=True, env=environment)

    assert piped.returncode == 0, piped.stderr
    assert PLANNING in piped.stdout
    assert run_status.HIGHLIGHT not in piped.stdout

    monkeypatch.setattr(plan_run_offer, "can_prompt", lambda stream: True)
    monkeypatch.setattr(terminal_input, "enable_vt_output", lambda **_: True)
    monkeypatch.delenv(run_status.NO_COLOR, raising=False)
    assert run_status.main(repository) == 0
    assert PLANNING in highlighted(capsys.readouterr().out)
