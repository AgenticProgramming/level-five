"""Independent validation for story-211: a board read that failed on a dropped
connection is tried again before the update is given up.

When a story finishes, the harness asks the tracker to move that story's item
into its ready-to-merge column, and before it can do that it has to read the
board. A single failed read used to abandon the whole update, which is the
right answer when the board is genuinely misconfigured and the wrong one when
the connection simply dropped — the two look identical from outside. The
GitHub adapter asks a refused read again a small number of times before giving
up, and asks a refused write exactly once. How many times, and how long it
waits between, are settings the adapter declares.

What is asserted here is behaviour, driven in process at the adapter against
the fake `gh` the suite writes. A retry is observed by what the tracker was
asked for and what it answered, which the fake records in its ledger. The wait
between attempts is zero in every drive but one, and in that one the adapter's
sleep is replaced by a recorder, so nothing here measures how long anything
took.

The subjects are kept apart deliberately:

  * **a read refused once, on each job that reads.** The sync job's read
    of one item's field values, the query job's read of a brief, and the item
    job's read of the URL a board takes an item by. Each is refused once and
    answers on the attempt after, and each drive must then complete the work
    it was part of: the entry lands in its column, the brief comes back whole,
    the item moves to the column the status names.

  * **a read refused on every attempt.** The same three drives against a
    tracker that never answers, compared against the same drive given one
    attempt, which is what every read here was given before this story: the
    same exit code and the same words on stderr, so the failure a developer
    reads is the one the adapter gave before. What differs between them is how
    many times the tracker was asked, which is what makes the comparison a
    comparison.

  * **a read that answers with nothing.** A project naming no id, a read of
    the board's fields answering none of them and an item naming no URL are a
    misconfigured board rather than a dropped connection, and each still
    gives up on the first answer.

  * **the writes.** Creating an issue, creating a label, adding one, adding an
    item to a board and editing a board's field are each refused and each must
    be made exactly once.

  * **the wait between attempts.** It is the configured number of seconds,
    once before each further attempt, and a write is never waited for.

  * **the fetch's reads of the items a board holds**, which are how the query
    job finds a brief's item where a part of its classification is held in
    a board field: what the board's filter answers for the issue's number
    and, only where the item is not there, every item. Either refused once is
    asked again and the brief comes back whole; either refused throughout
    fails the fetch rather than taking the board for one holding nothing,
    which would answer a brief its markers hold.

  * **the settings.** The attempt count and the wait are declared by the
    adapter, read in one place and named nowhere else in it, and this
    repository's block sets neither.

Every absence asserted here carries a demonstration that it can fail:

  * "a refused read is answered on a later attempt" sits beside the same drive
    given one attempt, on each of the three jobs, where the same refusal ends
    the drive;
  * "the dedupe search needed no fallback" sits beside the same question given
    one attempt, where the fallback runs and every path is asked about one at
    a time;
  * "the read that answered with nothing was asked once" sits beside the same
    call refused rather than empty, in the same drive, where it is asked as
    many times as a read is given attempts;
  * "each write was asked for once" sits beside a read refused through the
    same spelling in the same ledger, which is counted at more than one, so a
    count of one is the adapter making one attempt rather than a ledger that
    cannot count past it;
  * "no write is waited for" sits beside a read refused throughout, which is
    waited for before each further attempt;
  * "the fetch answered no brief" sits beside the same fetch with nothing
    refused, which answers the brief whole, and beside the same single
    refusal given the declared attempts, where the brief comes back;
  * "neither setting is named outside the one place that reads it" sits beside
    a source whose sync job names one, which the same scan reports.

Nothing here reaches a network or a model.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

import conftest
import github_tracker
import gitlab_tracker
import item_update
import tracker_jobs

from test_filed_query import (
    ASKED,
    BOTH_SYNC_COPIES,
    DECLARED_SETTINGS,
    DEFAULTS,
    IN_PROGRESS_OPTION_SETTING,
    ITEM_JOB,
    PROJECT_SETTING,
    QUERY_JOB,
    READ_ATTEMPTS,
    READ_ATTEMPTS_SETTING,
    THIS_REPOSITORY,
    THIS_REPOSITORYS_BLOCK,
    THIS_REPOSITORYS_SETTINGS,
    THIS_TARGETS_STATUS_FIELD,
    TRANSIENT_EXIT,
    a_filed_brief,
    asked_the_adapter,
    attempts,
    board_field_value,
    board_items,
    file_through_the_adapter,
    ledger_state,
    rewrite_the_board,
    settings_of,
    setting,
    status_options,
    stub_tracker,
    sync_to_the_board,
    the_column_a_filing_lands_in,
)

GRAPHQL_CALL = conftest.GRAPHQL_CALL
BOARD_FIELDS_CALL = conftest.BOARD_FIELDS_CALL
BOARD_FILTER_CALL = conftest.BOARD_FILTER_CALL
BOARD_ITEMS_CALL = conftest.BOARD_ITEMS_CALL
ISSUE_CREATE_CALL = conftest.ISSUE_CREATE_CALL
ISSUE_LIST_CALL = conftest.ISSUE_LIST_CALL
ISSUE_VIEW_CALL = conftest.ISSUE_VIEW_CALL
LABEL_ADD_CALL = conftest.LABEL_ADD_CALL
LABEL_CREATE_CALL = conftest.LABEL_CREATE_CALL

#: The setting that holds the wait between attempts, resolved against the
#: adapter's declaration so a rename fails here, naming it.
READ_WAIT_SETTING = setting("read_retry_seconds")

#: The setting naming the board field a brief's kind is held in, resolved the
#: same way; empty, the kind is held in its label instead.
CATEGORY_FIELD_SETTING = setting("category_field")

#: The two settings the adapter's read reads.
THE_TWO_SETTINGS = (READ_ATTEMPTS_SETTING, READ_WAIT_SETTING)

#: The one method that reads them, and the class holding it, in the module
#: whose job frame every tracker adapter's jobs run in.
THE_READER = ("Job", "read")

#: The board calls that are writes, under the names the fake records them by.
#: Listed rather than derived, because what is asserted is that each of these
#: makes exactly one attempt: a list derived from the adapter would shrink
#: silently with the claim, and the whole point of naming them is that leaving
#: them alone is visible rather than implied.
THE_WRITES = (
    ISSUE_CREATE_CALL,
    LABEL_CREATE_CALL,
    LABEL_ADD_CALL,
    "item-add",
    "item-edit",
)

#: The three reads whose answer can be empty without the call having failed,
#: and the words the adapter gives up with when it is. Each is reached by the
#: item job moving an item, in the order it reads them.
THE_EMPTY_ANSWERS = (
    pytest.param(ISSUE_VIEW_CALL, "named no URL", id="the-items-url"),
    pytest.param("view", "named no id", id="the-projects-id"),
    pytest.param(BOARD_FIELDS_CALL, "the fields of project", id="the-projects-fields"),
)

#: A story the item job is asked about; only its being named matters.
A_STORY = "story-211"

#: An attempt count and a wait no declaration, default or block names.
A_COUNT_OF_FIVE = "5"
A_WAIT_OF_SEVEN = "7"


# --------------------------------------------------------------------------
# Telling the fake what to do
# --------------------------------------------------------------------------


def refused(call: str, times: int | None = None) -> dict:
    """The environment that makes the fake refuse `call`.

    With a count, it is refused that many times and answers afterwards, which
    is the connection that dropped at the moment of one call. Without one,
    every attempt is refused, which is the board that is genuinely
    misconfigured — and the two are indistinguishable from inside the adapter,
    which is the whole reason this story exists.
    """
    named = call if times is None else \
        f"{call}{conftest.TRACKER_REFUSAL_SEPARATOR}{times}"
    return {conftest.TRACKER_FAIL_VARIABLE: named}


def answering_nothing(call: str) -> dict:
    """The environment that makes the fake answer `call` with no output.

    A call that exited zero and said nothing: the board was reached and had
    nothing to say. That is not a refusal and the adapter must not ask it
    again, because a second attempt would answer identically.
    """
    return {conftest.TRACKER_EMPTY_VARIABLE: call}


def given_one_attempt() -> dict:
    """The setting that gives a read a single attempt, which is how every read
    here was made before this story."""
    return {READ_ATTEMPTS_SETTING: "1"}


class AStoppedClock:
    """What the adapter reads time from, standing still, and what it slept.

    The adapter's bound is measured from a reading that never moves, so no
    drive here runs out of time, and its sleep is recorded rather than done.
    """

    def __init__(self) -> None:
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return 0.0

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)


def watching_the_waits(monkeypatch) -> AStoppedClock:
    """The adapter given a clock that records its waits instead of making them."""
    clock = AStoppedClock()
    monkeypatch.setattr(github_tracker, "time", clock)
    return clock


# --------------------------------------------------------------------------
# One drive per job, each refusing the read that job gives up on
#
# Each takes a directory of its own to build a tracker under, what the fake is
# to be broken with, and the settings to set beside this repository's. They are
# used three ways below — refused once, refused throughout, and refused once
# with one attempt given — so the three jobs are asserted about in one place
# rather than in three parallel sets of tests.
# --------------------------------------------------------------------------


def a_sync_whose_item_read_is_refused(root: Path, breaking: dict,
                                      overrides: dict | None = None):
    """The sync job: one entry filed, its item's field values read."""
    environment, ledger = stub_tracker(root)
    result = sync_to_the_board(THIS_REPOSITORY, root, environment,
                               key="k-the-read-was-refused",
                               payload=a_filed_brief(), breaking=breaking,
                               overrides=overrides)
    return result, ledger


def a_fetch_whose_brief_read_is_refused(root: Path, breaking: dict,
                                        overrides: dict | None = None):
    """The query job: one brief filed, then fetched back by its key."""
    environment, ledger = stub_tracker(root)
    url = file_through_the_adapter(root, environment, key="k-a-brief",
                                   payload=a_filed_brief())
    result = conftest.run_tracker_job(
        QUERY_JOB, {"key": url}, settings_of(THIS_REPOSITORY, **(overrides or {})),
        {**environment, **breaking}, cwd=root)
    return result, ledger


def the_item_job(root: Path, environment: dict, url: str, breaking: dict,
                 overrides: dict | None = None, **question):
    """The item job asked about one filed item, this repository's settings
    with `overrides` beside them."""
    return conftest.run_tracker_job(
        ITEM_JOB, {"key": url, "story_id": A_STORY, **question},
        settings_of(THIS_REPOSITORY, **(overrides or {})),
        {**environment, **breaking}, cwd=root)


def an_item_already_filed(root: Path, environment: dict) -> str:
    """One brief filed against no board, which is an item a board can then be
    asked to take."""
    return file_through_the_adapter(root, environment, key="k-an-item",
                                    payload=a_filed_brief())


def a_move_whose_url_read_is_refused(root: Path, breaking: dict,
                                     overrides: dict | None = None):
    """The item job: one item filed, then moved to the column a status names,
    which is the update the failure this story exists against lost."""
    environment, ledger = stub_tracker(root)
    url = an_item_already_filed(root, environment)
    result = the_item_job(root, environment, url, breaking, overrides,
                          status=item_update.IN_PROGRESS)
    return result, ledger


#: The three jobs, each with the read this drive refuses. The argument that a
#: read may be asked again is the same wherever a read is made, so it is
#: asserted wherever one is made.
THE_THREE_JOBS = (
    pytest.param(a_sync_whose_item_read_is_refused, GRAPHQL_CALL, id="sync"),
    pytest.param(a_fetch_whose_brief_read_is_refused, ISSUE_VIEW_CALL,
                 id="query"),
    pytest.param(a_move_whose_url_read_is_refused, ISSUE_VIEW_CALL, id="item"),
)


# ==========================================================================
# 1. A read refused once answers on the attempt after, and the work completes
# ==========================================================================


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_an_entry_whose_item_read_was_refused_once_still_lands_in_its_column(
        copy, tmp_path):
    """The sync job, driven on both settings it is driven on.

    A read that failed used to leave the entry pending for a later sweep to
    file; refused once and answered on the attempt after, the same entry lands
    now, in the column those settings file into. Both are driven because the
    retry is meant to hold wherever the adapter is configured.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-the-read-was-refused",
                               payload=a_filed_brief(),
                               breaking=refused(GRAPHQL_CALL, times=1))

    assert result.returncode == 0, result.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)
    assert attempts(ledger, GRAPHQL_CALL) == [GRAPHQL_CALL] * 2


def test_a_brief_whose_read_was_refused_once_still_comes_back_whole(tmp_path):
    """The query job's fetch, which is how a brief reaches planning.

    Nothing retries behind it: a fetch that fails is a plan that does not
    happen, so the whole brief coming back is what the second attempt bought.
    """
    result, ledger = a_fetch_whose_brief_read_is_refused(
        tmp_path, refused(ISSUE_VIEW_CALL, times=1))

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["brief"] == a_filed_brief()
    assert attempts(ledger, ISSUE_VIEW_CALL) == [ISSUE_VIEW_CALL] * 2


def test_an_item_whose_url_read_was_refused_once_is_still_moved(tmp_path):
    """The item job, which is the update the failure this story exists
    against lost: a finished story left on the board as still in progress.

    The board is asserted to carry the column, not merely the job to have
    answered zero — an item that was not moved must not be read as one that
    was. The column is one this test points the move at, through the setting
    the adapter reads its in-progress column from, and one the board offers
    that is neither the adapter's default nor this repository's own, so the
    item lands where the test said rather than where a fallback happens to
    be.
    """
    taken = {DEFAULTS[IN_PROGRESS_OPTION_SETTING],
             THIS_REPOSITORYS_SETTINGS[IN_PROGRESS_OPTION_SETTING]}
    pointed_at = next(one["name"] for one in status_options()
                      if one["name"] not in taken)
    result, ledger = a_move_whose_url_read_is_refused(
        tmp_path, refused(ISSUE_VIEW_CALL, times=1),
        {IN_PROGRESS_OPTION_SETTING: pointed_at})

    assert result.returncode == 0, result.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == pointed_at
    assert attempts(ledger, ISSUE_VIEW_CALL) == [ISSUE_VIEW_CALL] * 2


@pytest.mark.parametrize("drive,call", THE_THREE_JOBS)
def test_that_same_refusal_ends_a_drive_given_one_attempt(drive, call, tmp_path):
    """The control for all three above, one job at a time.

    The same drive, the same tracker and the same single refusal, with the
    read given one attempt. Every one of them ends where the adapter now
    carries on, and the tracker was asked once — so the three passes above are
    the second attempt deciding rather than a fake that never refused
    anything.
    """
    result, ledger = drive(tmp_path, refused(call, times=1),
                           given_one_attempt())

    assert result.returncode != 0, result.stdout
    assert result.stderr.strip()
    assert attempts(ledger, call) == [call]


# ==========================================================================
# 2. A read refused on every attempt gives up in the words it gave before
# ==========================================================================


@pytest.mark.parametrize("drive,call", THE_THREE_JOBS)
def test_a_read_refused_throughout_gives_up_exactly_as_it_did_before(
        drive, call, tmp_path):
    """What a developer reads is unchanged, shown rather than argued.

    The same drive is made twice over two trackers seeded identically: once at
    the declared attempt count and once given a single attempt, which is what
    every read here was given before this story. The exit code and the whole
    of stderr must be the same text, and the two must differ in how many times
    the tracker was asked — which is what stops the comparison being satisfied
    by a retry that never happened.
    """
    shipped, shipped_ledger = drive(tmp_path / "shipped", refused(call))
    before, before_ledger = drive(tmp_path / "before", refused(call),
                                  given_one_attempt())

    assert shipped.returncode == before.returncode != 0
    assert shipped.stderr == before.stderr
    assert shipped.stderr.strip()
    assert attempts(shipped_ledger, call) == [call] * READ_ATTEMPTS
    assert attempts(before_ledger, call) == [call]


def test_a_target_that_asks_for_one_attempt_gets_one_attempt(tmp_path):
    """The count is a setting, driven rather than read.

    The same single refusal that the item job answers through above ends the
    drive here, because this run alone was given one attempt. Its control is
    that test: same adapter, same fake, same refusal, and the only difference
    is the setting this one gives.
    """
    result, ledger = a_move_whose_url_read_is_refused(
        tmp_path, refused(ISSUE_VIEW_CALL, times=1), given_one_attempt())

    assert result.returncode != 0, result.stdout
    assert attempts(ledger, ISSUE_VIEW_CALL) == [ISSUE_VIEW_CALL]
    assert board_items(ledger) == []


def test_a_target_that_asks_for_more_attempts_gets_them(tmp_path):
    """The count goes up as readily as it goes down.

    A read refused throughout is asked as many times as the setting says,
    which is not the declared count — so the count in play is the configured
    one rather than a number the adapter holds beside it. It sits beside the
    one-attempt drive above, where the same refusal is asked once.
    """
    assert A_COUNT_OF_FIVE != str(READ_ATTEMPTS)
    result, ledger = a_move_whose_url_read_is_refused(
        tmp_path, refused(ISSUE_VIEW_CALL),
        {READ_ATTEMPTS_SETTING: A_COUNT_OF_FIVE})

    assert result.returncode != 0, result.stdout
    assert attempts(ledger, ISSUE_VIEW_CALL) == \
        [ISSUE_VIEW_CALL] * int(A_COUNT_OF_FIVE)


# ==========================================================================
# 3. A read that answered with nothing is a misconfigured board
# ==========================================================================


@pytest.mark.parametrize("call,says", THE_EMPTY_ANSWERS)
def test_a_read_that_answers_with_nothing_is_not_asked_again(call, says,
                                                             tmp_path):
    """Only a non-zero exit is asked again.

    A project naming no id, a read of the board's fields answering none of
    them and an item naming no URL are all a board that answered and said
    nothing, which a second attempt would answer identically. Each gives up
    on the first answer, in words saying which of them it was.

    The control is the second half: the same call, in the same drive, refused
    rather than answering with nothing, is asked as many times as a read is
    given attempts. Without it "asked once" would be satisfied just as happily
    by a drive that never reached the call at all.
    """
    empty, empty_ledger = a_move_whose_url_read_is_refused(
        tmp_path / "answered-nothing", answering_nothing(call),
        {})

    assert empty.returncode != 0, empty.stdout
    assert says in empty.stderr, empty.stderr
    assert attempts(empty_ledger, call) == [call]

    gave_up, refused_ledger = a_move_whose_url_read_is_refused(
        tmp_path / "was-refused", refused(call), {})

    assert gave_up.returncode != 0, gave_up.stdout
    assert attempts(refused_ledger, call) == [call] * READ_ATTEMPTS


# ==========================================================================
# 4. Every write makes exactly one attempt
# ==========================================================================


@pytest.mark.parametrize("call", THE_WRITES)
def test_a_refused_write_is_not_repeated(call, tmp_path):
    """Whether a failed write should be tried again is a different question
    carrying a different risk, and the adapter does not ask it.

    Every write the sync job makes is refused in turn — the create, the label
    create, the label add, the board add and the board edit — and each must
    have been made once. The board add would be defensible, because it reports
    an item already there rather than adding a second one, and it is left
    alone too, so the writes are one rule rather than a rule with an
    exception.

    The drive holds the kind in its label rather than in a board field, its
    category field set empty: since story-304 the kind's label is applied
    only where no board field holds the kind, so that is the filing that
    makes every one of these writes, the label add among them.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(THIS_REPOSITORY, tmp_path, environment,
                               key="k-a-write-was-refused",
                               payload=a_filed_brief(), breaking=refused(call),
                               overrides={CATEGORY_FIELD_SETTING: ""})

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert attempts(ledger, call) == [call]


def test_the_item_jobs_body_write_is_not_repeated_either(tmp_path):
    """The one write the item job makes to a body, on the job where giving up
    is most expensive — which is not a reason to write twice.

    The read above it is asserted beside it: that one answered on its first
    attempt, so the single write is the rule rather than a drive that stopped
    early.

    Only the issue edits the item job made are counted: the filing that sets
    the item up adds its category label with an issue edit of its own, under
    the same name in the ledger.
    """
    environment, ledger = stub_tracker(tmp_path)
    url = an_item_already_filed(tmp_path, environment)
    edits_by_the_filing = len(attempts(ledger, LABEL_ADD_CALL))

    result = the_item_job(tmp_path, environment, url, refused(LABEL_ADD_CALL),
                          document="what the story says")

    assert result.returncode != 0, result.stdout
    assert attempts(ledger, LABEL_ADD_CALL)[edits_by_the_filing:] == \
        [LABEL_ADD_CALL]
    assert attempts(ledger, ISSUE_VIEW_CALL) == [ISSUE_VIEW_CALL]


def test_the_same_ledger_counts_a_refused_read_at_more_than_one(tmp_path):
    """The control for every "exactly one attempt" above.

    The same fake, the same spelling of a refusal and the same reading of the
    ledger, pointed at a read instead of a write, counts more than one. So a
    write counted at one is the adapter making one attempt rather than a
    ledger that cannot count past it.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(THIS_REPOSITORY, tmp_path, environment,
                               key="k-a-read-was-refused",
                               payload=a_filed_brief(),
                               breaking=refused(GRAPHQL_CALL))

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert attempts(ledger, GRAPHQL_CALL) == [GRAPHQL_CALL] * READ_ATTEMPTS
    assert READ_ATTEMPTS > 1


# ==========================================================================
# 5. The wait between attempts
# ==========================================================================


def test_a_refused_read_waits_the_configured_seconds_before_each_further_attempt(
        tmp_path, monkeypatch):
    """The wait is the setting's, once between each pair of attempts.

    The adapter's sleep is replaced by a recorder, so the drive neither waits
    nor measures anything: what is asserted is what it was told to wait. The
    value is one no default or block names, so a wait read from anywhere but
    the setting would differ from it.
    """
    assert float(A_WAIT_OF_SEVEN) != DEFAULTS[READ_WAIT_SETTING]
    clock = watching_the_waits(monkeypatch)

    result, ledger = a_sync_whose_item_read_is_refused(
        tmp_path, refused(GRAPHQL_CALL), {READ_WAIT_SETTING: A_WAIT_OF_SEVEN})

    assert result.returncode == TRANSIENT_EXIT, (result.returncode, result.stderr)
    assert attempts(ledger, GRAPHQL_CALL) == [GRAPHQL_CALL] * READ_ATTEMPTS
    assert clock.slept == [float(A_WAIT_OF_SEVEN)] * (READ_ATTEMPTS - 1)


def test_a_refused_write_is_not_waited_for(tmp_path, monkeypatch):
    """Nothing sleeps where nothing is asked again.

    The control for the wait above: the same configured wait, the same
    recorder, and a write refused instead of a read, where the adapter makes
    its one attempt and gives up without waiting. The wait above was therefore
    the retry's rather than something the adapter does around every refusal.
    """
    clock = watching_the_waits(monkeypatch)

    result, ledger = a_sync_whose_item_read_is_refused(
        tmp_path, refused(ISSUE_CREATE_CALL), {READ_WAIT_SETTING: A_WAIT_OF_SEVEN})

    assert result.returncode == TRANSIENT_EXIT, (result.returncode, result.stderr)
    assert attempts(ledger, ISSUE_CREATE_CALL) == [ISSUE_CREATE_CALL]
    assert clock.slept == []


# ==========================================================================
# 6. The dedupe search, where a failure costs a duplicate brief
# ==========================================================================


def path_markers_searched(ledger: Path, since: int) -> list[int]:
    """How many path markers each search made after the first `since` carried."""
    return [one.count(github_tracker.PATH_MARKER_PREFIX)
            for one in ledger_state(ledger)["searches"][since:]]


def a_dedupe_question_with_the_batch_refused_once(tmp_path, monkeypatch,
                                                  **block):
    """One brief filed under the second of two asked paths, then the two paths
    asked about with the first batched search refused once.

    Returns the answer, the url the brief was filed under, how many times the
    search was asked after the filing and what each search carried.
    """
    environment, ledger = stub_tracker(tmp_path)
    filed = file_through_the_adapter(
        tmp_path, environment, key="k-searched-twice",
        payload={"title": "something to file", "body": "what it says",
                 "paths": [ASKED[1]]})
    already = len(attempts(ledger, ISSUE_LIST_CALL))
    searched_before = len(ledger_state(ledger)["searches"])
    for name, value in refused(ISSUE_LIST_CALL, times=1).items():
        monkeypatch.setenv(name, value)

    answer = asked_the_adapter(tmp_path, environment, paths=ASKED, **block)

    return (answer, filed,
            len(attempts(ledger, ISSUE_LIST_CALL)) - already,
            path_markers_searched(ledger, searched_before))


def test_a_dedupe_search_refused_once_answers_without_falling_back(
        tmp_path, monkeypatch):
    """A failed dedupe search leaves the paths it was for unchecked, so what
    the harness files about them may duplicate a brief the board already holds.

    The question is put through the harness's own path, and the batch is
    refused once. It is asked again, answers, and the per-path fallback behind
    it is not needed at all — which is the retry doing what the fallback would
    otherwise have had to.
    """
    answer, filed, asked_times, carried = \
        a_dedupe_question_with_the_batch_refused_once(tmp_path, monkeypatch)

    assert answer.answered is True, answer.reason
    assert [one.key for one in answer.items] == [filed]
    assert asked_times == 2
    assert carried == [len(ASKED)] * 2


def test_given_one_attempt_that_same_search_costs_the_fallback(
        tmp_path, monkeypatch):
    """The control: the same question and the same single refusal, with the
    read given one attempt.

    The batch is refused and not asked again, so every path is asked about one
    at a time instead. The answer survives here because the fallback exists —
    which is exactly why the assertion above is about the fallback not having
    run rather than about the answer.
    """
    answer, filed, asked_times, carried = \
        a_dedupe_question_with_the_batch_refused_once(
            tmp_path, monkeypatch, **given_one_attempt())

    assert answer.answered is True, answer.reason
    assert [one.key for one in answer.items] == [filed]
    assert carried == [len(ASKED)] + [1] * len(ASKED)


# ==========================================================================
# 7. The fetch's reads of the items a board holds
# ==========================================================================

#: The reads a brief's item is found by: what the board's filter answers for
#: the issue's number, and every item the board holds.
THE_ITEM_READS = (BOARD_FILTER_CALL, BOARD_ITEMS_CALL)


def a_fetch_whose_board_items_read_is_refused(root: Path, breaking: dict,
                                              overrides: dict | None = None, *,
                                              on_the_board: bool,
                                              seen_by_the_filter: bool = True):
    """The query job asked for one brief under this repository's block, which
    holds every part of a brief's classification in a board field, so the
    fetch reads the items the board holds to find the brief's own.

    `on_the_board`, the brief is filed through that block: its item is on
    the board, and only its item holds those parts. Where the item is then
    not `seen_by_the_filter`, only the read of every item finds it.
    Otherwise the brief is filed
    under the adapter's defaults, which name no board: the board holds no
    item for it, and the brief's markers hold every part, so a fetch reading
    a refused read as an empty board would answer the brief whole.

    `breaking` and `overrides` reach the fetch alone. Answers the fetch's
    result and the reads of the board's items the fetch made, in order."""
    environment, ledger = stub_tracker(root)
    if on_the_board:
        url = file_through_the_adapter(root, environment, key="k-a-brief-on-the-board",
                                       payload=a_filed_brief(), copy=THIS_REPOSITORY)
        assert board_items(ledger), "the filing put no item on the board"
        if not seen_by_the_filter:
            rewrite_the_board(ledger, lambda project: project["items"][0].update(
                {conftest.TRACKER_UNSEEN_BY_THE_FILTER: True}))
    else:
        url = file_through_the_adapter(root, environment, key="k-a-brief-off-the-board",
                                       payload=a_filed_brief())
        # The control for this absence is the branch above, where the same
        # reading finds the item the filing put there.
        assert board_items(ledger) == [], "the filing put an item on the board"
    before = len(attempts(ledger))
    result = conftest.run_tracker_job(
        QUERY_JOB, {"key": url}, settings_of(THIS_REPOSITORY, **(overrides or {})),
        {**environment, **breaking}, cwd=root)
    return result, [one for one in attempts(ledger)[before:] if one in THE_ITEM_READS]


def reads_up_to(call: str, times: int) -> list[str]:
    """The reads of the board's items a fetch makes as far as `call`, that one
    made `times` over: the filter's once ahead of the read of every item."""
    return [*THE_ITEM_READS[:THE_ITEM_READS.index(call)], *[call] * times]


@pytest.mark.parametrize("call", THE_ITEM_READS)
def test_a_brief_whose_board_items_read_was_refused_once_still_comes_back_whole(
        call, tmp_path):
    """Each read that finds the brief's item on the board is a read like
    every other, asked again when it is refused: the filter's, which answers
    the item, and the read of every item, made where the filter does not.

    The brief's classification is held only in its item's fields, so the
    whole brief coming back is the second attempt finding the item."""
    result, asked = a_fetch_whose_board_items_read_is_refused(
        tmp_path, refused(call, times=1), on_the_board=True,
        seen_by_the_filter=call == BOARD_FILTER_CALL)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["brief"] == a_filed_brief()
    assert asked == reads_up_to(call, 2)


@pytest.mark.parametrize("call", THE_ITEM_READS)
def test_that_same_refusal_ends_the_fetch_given_one_attempt(call, tmp_path):
    """The control for the test above: the same fetch and the same single
    refusal, with the read given one attempt, ends without a brief, the
    read refused asked for once and none made after it."""
    result, asked = a_fetch_whose_board_items_read_is_refused(
        tmp_path, refused(call, times=1), given_one_attempt(),
        on_the_board=True, seen_by_the_filter=call == BOARD_FILTER_CALL)

    assert result.returncode != 0, result.stdout
    assert result.stdout.strip() == ""
    assert result.stderr.strip()
    assert asked == reads_up_to(call, 1)


@pytest.mark.parametrize("call", THE_ITEM_READS)
def test_a_board_items_read_refused_throughout_fails_the_fetch(call, tmp_path):
    """A board that cannot be read is a failure to know where the brief is
    held, not a board holding nothing for it.

    The brief is filed where its markers hold every part and the board holds
    no item for it, so a fetch that took the refused read for an empty board
    would answer it whole. The control is the same fetch with nothing
    refused, which does answer it whole after both reads found no item, so
    the failure is the refusal's."""
    answered, asked_once = a_fetch_whose_board_items_read_is_refused(
        tmp_path / "answered", {}, on_the_board=False)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["brief"] == a_filed_brief()
    assert asked_once == list(THE_ITEM_READS)

    result, asked = a_fetch_whose_board_items_read_is_refused(
        tmp_path / "refused", refused(call), on_the_board=False)

    assert result.returncode != 0, result.stdout
    assert result.stdout.strip() == ""
    assert result.stderr.strip()
    assert asked == reads_up_to(call, READ_ATTEMPTS)


# ==========================================================================
# 8. The two settings, as the adapter declares and reads them
# ==========================================================================


def names_outside_the_reader(source: str, name: str) -> list[int]:
    """The lines of `source` holding the string `name` anywhere but in a
    declaration of settings and the one method that reads them.

    What the story asks is that neither setting is written into a call site:
    one declaration, one reading of it in one place, and nothing anywhere else
    that a second reading could disagree with.
    """
    class_name, method_name = THE_READER
    tree = ast.parse(source)
    found: list[int] = []

    def holds_the_name(node: ast.AST) -> list[int]:
        return [one.lineno for one in ast.walk(node)
                if isinstance(one, ast.Constant) and one.value == name]

    def declares_settings(node: ast.stmt) -> bool:
        targets = node.targets if isinstance(node, ast.Assign) else \
            [node.target] if isinstance(node, ast.AnnAssign) else []
        return any(isinstance(one, ast.Name) and one.id.endswith("SETTINGS")
                   for one in targets)

    for node in tree.body:
        if declares_settings(node):
            continue
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for member in node.body:
                if not (isinstance(member, ast.FunctionDef)
                        and member.name == method_name):
                    found += holds_the_name(member)
            continue
        found += holds_the_name(node)
    return found


def the_reader_names(source: str, name: str) -> bool:
    """Whether the one method that reads the settings names `name`."""
    class_name, method_name = THE_READER
    for node in ast.parse(source).body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for member in node.body:
                if isinstance(member, ast.FunctionDef) and member.name == method_name:
                    return any(isinstance(one, ast.Constant) and one.value == name
                               for one in ast.walk(member))
    return False


def the_adapters_source() -> str:
    return Path(github_tracker.__file__).read_text(encoding="utf-8")


#: Every built-in tracker adapter, each of whose reads is asked through the
#: one job frame: GitHub's, and since story-293 GitLab's.
TRACKER_ADAPTERS = (github_tracker, gitlab_tracker)


def the_readers_source() -> str:
    """The module holding the job frame the adapter's reads are asked through."""
    return Path(tracker_jobs.__file__).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", THE_TWO_SETTINGS)
def test_the_adapter_declares_each_setting_and_reads_it_in_one_place(name):
    """Each is declared with a default and read by the one method that asks a
    refused read again, and by nothing else — in the module holding that
    method, and in each adapter, which names neither.

    That the reader does name it is asserted beside the absence, so "named
    nowhere else" is a scan that can see it rather than one that has stopped
    looking.
    """
    assert name in DECLARED_SETTINGS
    assert DEFAULTS[name] not in (None, "")
    source = the_readers_source()
    assert the_reader_names(source, name), name
    assert names_outside_the_reader(source, name) == [], name
    for adapter in TRACKER_ADAPTERS:
        adapters_source = Path(adapter.__file__).read_text(encoding="utf-8")
        assert names_outside_the_reader(adapters_source, name) == [], (adapter.NAME, name)


@pytest.mark.parametrize("name", THE_TWO_SETTINGS)
def test_this_repositorys_block_sets_neither_setting(name):
    """Neither is a statement about a particular board, so neither is among
    the values this repository's block carries.

    The control is the same block read for a setting it does carry, which a
    board is named by: so an absent key is the block leaving it out rather
    than a block that cannot be read.
    """
    assert PROJECT_SETTING in THIS_REPOSITORYS_BLOCK
    assert name not in THIS_REPOSITORYS_BLOCK


@pytest.mark.parametrize("name", THE_TWO_SETTINGS)
def test_that_scan_reports_a_source_naming_a_setting_at_a_call_site(name):
    """The control: the adapter's own source with its sync job reading the
    setting, which the same scan must report.

    Planted in the source text here rather than written to the tree, so the
    control is about the scan and not about this repository.
    """
    source = the_adapters_source()
    marker = "def _sync(job: _Job, question: bytes) -> str:\n"
    assert source.count(marker) == 1
    planted = source.replace(
        marker, marker + f'    job.settings["{name}"]\n', 1)

    assert names_outside_the_reader(planted, name), \
        "the scan sees no call site it should report"


@pytest.mark.parametrize("name", THE_TWO_SETTINGS)
def test_that_scan_reports_the_gitlab_adapter_naming_a_setting_at_a_call_site(name):
    """story-293: the same control over the GitLab adapter's own source, so
    its silence above is the adapter naming neither setting rather than a scan
    that does not read it."""
    source = Path(gitlab_tracker.__file__).read_text(encoding="utf-8")
    marker = "def _sync(job: _Job, question: bytes) -> str:\n"
    assert source.count(marker) == 1
    planted = source.replace(marker, marker + f'    job.settings["{name}"]\n', 1)

    assert names_outside_the_reader(planted, name), \
        "the scan sees no call site it should report"
