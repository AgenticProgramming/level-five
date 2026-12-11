"""Independent validation for story-313 (brief #522, folding in #502): a run
whose process has died is told from one still going.

A run records itself as running when it starts, and a run that is killed, or
lost with its machine, goes on saying so. `l5-status` listed it as running and
the list `l5-run` shows left it out, so a story that had stopped looked like
one that was working. What says a run is going is its story's run lock, which
its process holds for as long as it lives. Written from the story's acceptance
criteria rather than from the implementation:

  * **a run recorded as running** is asked about by its lock, in each way the
    lock can stand: held by a process, held by one since killed, with no file
    at all, and unreadable. Only the one whose process has gone is shown as
    that, in the listing and in the view of one story, and offered in the list
    `l5-run` shows; the rest are shown as recorded and not offered. Asking
    makes no lock file;
  * **a run that stopped, paused or completed** is shown as it recorded itself
    though nothing holds its lock, as it always was;
  * **a run that is alive and not recorded as running** is listed as what is
    recorded of it and not offered, since `l5-run` would refuse it as still
    going: one paused and waiting in place for its usage limit to reset, and
    one just started or just resumed that has not recorded itself as running
    yet. Each is offered once its process has gone, and so is a stopped one
    whose lock cannot be read;
  * **a run that ends while it is being asked about** is shown as it ended,
    not as one that died;
  * **the highlight** of a row a day old falls on a dead run's row as on any
    other;
  * **`l5-reconcile`** expects a dead run's card in progress, as it expects a
    live one's.

The process holding a lock is `tests/test_a_story_is_not_run_twice_at_once.py`'s
holder, killed where a run has died, and the runs are the status listing's
builders'. The states are read off the modules that declare them.

Nothing here invokes a model, sleeps or reads a clock: every listing is
measured against the listing module's own moment.
"""
from __future__ import annotations

import functools
from pathlib import Path

import pytest

import run_status
import story_coordinator
import story_picker
import worktrees

from item_update import IN_PROGRESS, PLANNED
from test_a_story_is_not_run_twice_at_once import holders, holding  # noqa: F401 - a fixture used by name
from test_l5_reconcile_puts_each_card_where_its_story_is import (  # noqa: F401 - a fixture used by name
    COLUMN,
    an_item,
    columns_of,
    reconciled,
    run_folder_of_its_own,
    says_disagreement,
    target,
)
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401
    NOW,
    OTHER,
    STORY,
    a_planning_tree,
    a_run,
    a_story_branch,
    an_approved_branch,
    config_of,
    listing_from,
    record_state,
    repository,
    row,
)
from test_the_status_says_how_long_each_story_has_been_where_it_is import (
    DAY,
    HOUR,
    STOPPED,
    highlighted,
    with_history,
)

RUNNING = story_coordinator.RUNNING_STATUS
GONE = run_status.PROCESS_GONE

#: What a run waiting for its usage limit to reset records itself as.
PAUSED = "paused"
assert PAUSED in story_coordinator.CONTINUED_RUN_STATUSES


def lock_of(root: Path, story_id: str) -> Path:
    common, problems = worktrees.common_git_dir(root)
    assert common is not None, problems
    return common / story_coordinator.RUN_LOCK_TEMPLATE.format(story_id=story_id)


def a_process_holds_it(root: Path, story_id: str, holders) -> None:
    holding(holders, "run", root, story_id)


def the_process_holding_it_was_killed(root: Path, story_id: str, holders) -> None:
    holding(holders, "run", root, story_id).killed()
    assert lock_of(root, story_id).is_file()


def it_has_no_file(root: Path, story_id: str, holders) -> None:
    assert not lock_of(root, story_id).exists()


def it_cannot_be_read(root: Path, story_id: str, holders) -> None:
    lock_of(root, story_id).mkdir()


#: Each way a story's run lock can stand, beside what a run recorded as
#: running is shown as then.
LOCKS = {
    "a process holds it": (a_process_holds_it, RUNNING),
    "the process holding it was killed": (the_process_holding_it_was_killed, GONE),
    "it has no file": (it_has_no_file, RUNNING),
    "it cannot be read": (it_cannot_be_read, RUNNING),
}


def shown_alone(root: Path, story_id: str) -> str:
    """What the view of one story says its status is."""
    detail = run_status.format_detail(root, story_id, now=NOW)
    [status] = [line for line in detail.split("\n") if line.startswith("status ")]
    return status.partition(" ")[2].strip()


def offered_in(root: Path) -> list[str]:
    return [one.story_id for one in story_picker.offered(root, config_of(root), NOW)]


@pytest.mark.parametrize("lock", list(LOCKS))
def test_a_run_recorded_as_running_is_shown_and_offered_by_what_its_lock_says(
        repository, holders, lock):
    """Over the same recorded run each time, so what differs is the lock
    alone. A stopped run beside it is offered every time, so a list offering
    nothing is not what "not offered" rests on."""
    a_run(repository, STORY, status=RUNNING)
    a_run(repository, OTHER, status=story_coordinator.CONTINUED_RUN_STATUSES[0])
    stands, expected = LOCKS[lock]
    stands(repository, STORY, holders)
    was_there = lock_of(repository, STORY).exists()

    cells = row(listing_from(repository), STORY)
    assert [cell for cell in cells if cell in (RUNNING, GONE)] == [expected], cells
    assert shown_alone(repository, STORY) == expected
    assert offered_in(repository) == (
        [STORY, OTHER] if expected == GONE else [OTHER])
    # Asking makes no file of a lock nothing has taken yet.
    assert lock_of(repository, STORY).exists() == was_there


@pytest.mark.parametrize("recorded", [
    *story_coordinator.CONTINUED_RUN_STATUSES,
    story_coordinator.COMPLETED_EXECUTION_STATUS])
def test_a_run_that_recorded_how_it_stopped_is_shown_as_it_did(
        repository, holders, recorded):
    """Nothing holds its lock and that is as it should be: it has ended. The
    control is the killed holder above, under a run recorded as running."""
    a_run(repository, STORY, status=recorded)
    the_process_holding_it_was_killed(repository, STORY, holders)

    assert recorded in row(listing_from(repository), STORY)
    assert shown_alone(repository, STORY) == recorded


def test_a_paused_run_still_waiting_in_its_process_is_shown_paused_and_not_offered(
        repository, holders):
    """A run waiting in place for a usage limit to reset records itself as
    paused and goes on when the limit does, its process alive throughout. A
    run whose process is alive is not offered: `l5-run` refuses a story whose
    run is still going. The control is the same paused run once its process
    has gone, which is offered, as a paused run always was."""
    a_run(repository, STORY, status=PAUSED)
    waiting = holding(holders, "run", repository, STORY)

    assert PAUSED in row(listing_from(repository), STORY)
    assert shown_alone(repository, STORY) == PAUSED
    assert offered_in(repository) == []

    waiting.killed()
    assert PAUSED in row(listing_from(repository), STORY)
    assert offered_in(repository) == [STORY]


#: Ways a story the list offers can stand when a run of it starts, with a run
#: folder and with none: what puts the story there, and what it is listed as.
#: One whose run had paused is the case above.
LISTED_AS = {
    **{status: (functools.partial(a_run, status=status), status)
       for status in story_coordinator.CONTINUED_RUN_STATUSES if status != PAUSED},
    "an approved plan with no run folder": (
        an_approved_branch, run_status.APPROVED_NOT_RUN),
    "a plan waiting for approval": (
        functools.partial(a_planning_tree, plan=True), run_status.WAITING_FOR_APPROVAL),
    "a stopped run with no run folder": (
        functools.partial(a_story_branch, finished=False),
        run_status.STOPPED_NO_RUN_FOLDER),
}


@pytest.mark.parametrize("stood", list(LISTED_AS))
def test_a_story_whose_run_has_only_just_started_is_listed_as_it_stood_and_not_offered(
        repository, holders, stood):
    """The run holds its story's lock from its start and records itself as
    running a little later. Until it has, the story is listed as it stood
    before, and choosing it would be refused, so it is not offered, beside a
    stopped run that is. The control is the same story once the process has
    gone, listed the same and offered."""
    put_there, listed = LISTED_AS[stood]
    put_there(repository, STORY)
    a_run(repository, OTHER, status=story_coordinator.CONTINUED_RUN_STATUSES[0])
    started = holding(holders, "run", repository, STORY)

    assert listed in row(listing_from(repository), STORY)
    assert offered_in(repository) == [OTHER]

    started.killed()
    assert listed in row(listing_from(repository), STORY)
    assert offered_in(repository) == [STORY, OTHER]


def test_a_stopped_run_whose_lock_cannot_be_read_is_offered(repository, holders):
    """Nothing says a run of it is going. A stopped run whose lock has no file
    is the one the first case here always finds offered."""
    a_run(repository, STORY, status=story_coordinator.CONTINUED_RUN_STATUSES[0])
    it_cannot_be_read(repository, STORY, holders)

    assert offered_in(repository) == [STORY]


def test_a_run_that_ends_while_it_is_asked_about_is_shown_as_it_ended(
        repository, monkeypatch):
    """The run records how it ended and then lets its lock go, both between
    the listing reading its state and looking at its lock. The lock is then
    free and the state read first still says running, which is a run that died
    to anything not reading it again. The control is the same moment with
    nothing recorded, which is one."""
    run_dir = a_run(repository, STORY, status=RUNNING)
    ended = story_coordinator.COMPLETED_EXECUTION_STATUS
    look = story_coordinator.look_at_run
    records = [ended, RUNNING]

    def as_it_ends(common: Path, story_id: str):
        held = story_coordinator.take_run_lock(repository, story_id)
        record_state(run_dir, repository, story_id, status=records.pop(0))
        held.release()
        return look(common, story_id)

    monkeypatch.setattr(story_coordinator, "look_at_run", as_it_ends)

    assert shown_alone(repository, STORY) == ended
    record_state(run_dir, repository, STORY, status=RUNNING)
    assert shown_alone(repository, STORY) == GONE


def test_a_dead_runs_row_is_highlighted_once_it_is_a_day_old_and_not_before(
        repository, holders):
    for story_id, ago in ((STORY, 3 * DAY), (OTHER, HOUR)):
        with_history(a_run(repository, story_id, status=RUNNING), [(STOPPED, ago)])
        the_process_holding_it_was_killed(repository, story_id, holders)

    listing = listing_from(repository, highlight=True)

    assert GONE in row(listing, STORY) and GONE in row(listing, OTHER)
    assert highlighted(listing) == {STORY}


@pytest.mark.parametrize("lock", ["a process holds it",
                                  "the process holding it was killed"])
def test_l5_reconcile_expects_a_dead_runs_card_in_progress_as_it_does_a_live_ones(
        target, holders, lock):
    key = an_item(target, COLUMN[PLANNED])
    run_folder_of_its_own(target, STORY, key, RUNNING)
    stands, expected = LOCKS[lock]
    stands(target.root, STORY, holders)
    # The case is the stage the listing now gives a run that died.
    listed = {one.story_id: one.state for one in run_status.in_flight(
        target.root, target.config(), NOW).rows}
    assert listed[STORY] == expected

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line(STORY), IN_PROGRESS, PLANNED), applied.out
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]
