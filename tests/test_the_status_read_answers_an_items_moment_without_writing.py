"""story-307 validation: the status read answers which of a story's moments an
item's column stands for, and writes nothing.

`l5-reconcile` compares each story's card with where the story's own record
puts it, so it has to know where the card is. That is the tracker's new status
job: carried only by a built-in adapter, it reads one item and answers which
moments its column stands for, the column as the tracker shows it, whether the
item is closed, and whether a board is configured at all — in one shape,
`tracker_jobs` declaring its writer and its reader once. It never writes, and a
read it cannot make fails it rather than answering an empty column. Since
story-308 it also answers which stories' copies of their plans the item
carries, with a board and without one, from the one read of the item it
already made.

What is validated here is that job on both built-in adapters:

  * **GitHub**, against the suite's fake `gh` holding a board this module
    writes: the issue's state, the issue's item on the board — found among
    what the board's filter answers for the issue's number, or among every
    item the board holds where the filter does not answer it — and that
    item's Status value;
  * **GitLab**, against the suite's fake `glab`: the issue's state and its
    labels in the status scope;
  * **the copies, on both**: the stories whose copies the item job put on an
    item, answered with a board and without one, and a marker quoted as code
    counted for no story;
  * **the answer's shape**, written by `status_answer` and read by
    `read_status_answer`, and refused where a document is not one;
  * **who carries the job**: an adapter, and never a configured command.

Each column is read from the adapter's declared defaults through the moment
each stands for (`tracker_jobs.MOMENT_COLUMNS`), each token from
`item_update.STATUSES`, and every answer through `read_status_answer`, so this
module types no column, no token and no field of the answer.

Every absence asserted here sits beside a presence the same reading reports:

  * "no write reached the tracker" on every read beside an item-job status
    move on the same fake, which the same filter reports writing;
  * "a board-less GitHub read reaches no board" beside the same read with a
    board configured, which does reach it;
  * "an item the board's filter does not answer is still answered" beside the
    same read with the read of every item refused, which fails rather than
    answering no column;
  * "a failed read answers no column" beside the same item read unrefused,
    whose answer is read;
  * "an issue on no item of the board answers no column" beside an issue on
    the board, answered with its column;
  * "a configured command carries no status read" beside an adapter, which
    does, and beside the same commands carrying the jobs they are for;
  * "a malformed answer is refused" beside the unchanged answer, which is
    read;
  * "an item carrying no copy answers none" beside the same item once the
    item job has put one there;
  * "a marker quoted as code counts for no story" beside the same lines on
    lines of their own, which count for theirs.

Nothing here reaches a network: every `gh` and `glab` the adapters start is
the suite's fake, named in the environment they are handed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

import pytest

import conftest
import github_tracker
import gitlab_tracker
import item_update
import tracker
import tracker_jobs
from test_filed_query import gh_column_key, setting

STATUS_JOB = tracker.STATUS
ITEM_JOB = tracker.ITEM
TOKENS = item_update.STATUSES

#: Each moment's column, as each adapter declares it by default.
GITHUB_DEFAULTS = github_tracker.ADAPTER.defaults()
GITLAB_DEFAULTS = gitlab_tracker.ADAPTER.defaults()
GITHUB_COLUMN = {token: GITHUB_DEFAULTS[tracker_jobs.MOMENT_COLUMNS[token]]
                 for token in TOKENS}
GITLAB_COLUMN = {token: GITLAB_DEFAULTS[tracker_jobs.MOMENT_COLUMNS[token]]
                 for token in TOKENS}

STORY = "story-xyzzy"
ANOTHER_STORY = "story-xyzzy-beside"

# ---------------------------------------------------------------------------
# GitHub: a board this module writes
# ---------------------------------------------------------------------------

PROJECT = setting("project")
PROJECT_OWNER = setting("project_owner")
STATUS_FIELD = setting("status_field")

A_PROJECT = "11"
AN_OWNER = "xyzzy-owner"
A_STATUS_FIELD = "xyzzy Stage"
BOARD = f"{AN_OWNER}/{A_PROJECT}"
#: A column the board offers that no moment is configured to.
UNMAPPED = "xyzzy Elsewhere"

BOARD_BLOCK = {PROJECT: A_PROJECT, PROJECT_OWNER: AN_OWNER, STATUS_FIELD: A_STATUS_FIELD}
NO_BOARD = {PROJECT: ""}

#: gh's own names for the board writes; the fake records a project
#: subcommand under the subcommand's name.
ITEM_ADD_CALL = "item-add"
ITEM_EDIT_CALL = "item-edit"
#: Every call the fake `gh` records that writes something.
GH_WRITES = {conftest.LABEL_ADD_CALL, conftest.ISSUE_CREATE_CALL, conftest.ISSUE_CLOSE_CALL,
             conftest.LABEL_CREATE_CALL, conftest.DEPENDENCY_ADD_CALL,
             conftest.STATUS_CREATE_CALL, ITEM_ADD_CALL, ITEM_EDIT_CALL}
#: Every call the fake `gh` records that reads the board, its fields or its
#: items: the project subcommand under gh's own name, the rest under the
#: fake's.
BOARD_READS = {"view", conftest.BOARD_FIELDS_CALL, conftest.BOARD_FILTER_CALL,
               conftest.BOARD_ITEMS_CALL, conftest.GRAPHQL_CALL}


def a_board() -> dict:
    """The board: a title field and a Status field offering every moment's
    column, at the adapter's defaults, and one column no moment is configured
    to."""
    options = [*GITHUB_COLUMN.values(), UNMAPPED]
    return {BOARD: {"id": "PVT_xyzzy-status-board", "title": "a board this module wrote",
                    "items": [],
                    "fields": [{"id": "PVTF_title", "name": "Title", "type": "TITLE"},
                               {"id": "PVTSSF_xyzzy-stage", "name": A_STATUS_FIELD,
                                "type": "SINGLE_SELECT",
                                "options": [{"id": f"opt-{index}", "name": name}
                                            for index, name in enumerate(options)]}]}}


def on_the_board(ledger, url: str, column: str, **given) -> str:
    """The issue at `url` put on the board in `column`."""
    return conftest.put_on_the_board(ledger, BOARD, url, {gh_column_key(A_STATUS_FIELD): column},
                                     **given)


def read_on_github(environment: dict, key: str, *, block: dict | None = None,
                   extra: dict | None = None) -> conftest.TrackerRun:
    return conftest.run_tracker_job(STATUS_JOB, {"key": key},
                                    conftest.tracker_settings(**(BOARD_BLOCK if block is None
                                                                 else block)),
                                    {**environment, **(extra or {})})


def answered(run: conftest.TrackerRun) -> tracker_jobs.StatusAnswer:
    """The answer a read printed, through the declared reader, having
    required the read to succeed."""
    assert run.returncode == 0, run.stderr
    return tracker_jobs.read_status_answer(run.stdout)


def printed_no_answer(run: conftest.TrackerRun) -> bool:
    """Whether a read printed nothing the declared reader reads as an answer."""
    try:
        tracker_jobs.read_status_answer(run.stdout)
    except ValueError:
        return True
    return False


def gh_writes(ledger) -> list[str]:
    return [name for name in conftest.tracker_attempts(ledger) if name in GH_WRITES]


def gh_board_reads(ledger) -> list[str]:
    return [name for name in conftest.tracker_attempts(ledger) if name in BOARD_READS]


@pytest.mark.parametrize("token", TOKENS)
def test_on_github_an_items_column_answers_the_moment_it_stands_for(token, tmp_path):
    """Open, on the board, in the column the token's setting names: the answer
    is that moment, that column, open, and a board configured."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = conftest.seed_tracker_issue(ledger)
    on_the_board(ledger, url, GITHUB_COLUMN[token])

    answer = answered(read_on_github(environment, url))

    assert answer == tracker_jobs.StatusAnswer((token,), GITHUB_COLUMN[token], False, True)


def test_on_github_a_closed_issue_is_answered_closed_beside_an_open_one(tmp_path):
    """The same column, one issue closed and one open: only the state differs."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    column = GITHUB_COLUMN[item_update.IN_PROGRESS]
    closed = conftest.seed_tracker_issue(ledger, state="CLOSED")
    opened = conftest.seed_tracker_issue(ledger)
    on_the_board(ledger, closed, column)
    on_the_board(ledger, opened, column)

    assert answered(read_on_github(environment, closed)).closed is True
    assert answered(read_on_github(environment, opened)).closed is False
    assert answered(read_on_github(environment, closed)).moments == (item_update.IN_PROGRESS,)


def test_on_github_an_issue_on_no_item_of_the_board_answers_no_column(tmp_path):
    """The board holds another issue and not this one: no moments, no column,
    a board configured, and the story whose copy the issue carries all the
    same, since being on no board takes nothing off its body. The control for
    the column is the issue the board does hold, read by the same job on the
    same fake."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    held = conftest.seed_tracker_issue(ledger)
    not_held = conftest.seed_tracker_issue(ledger, body=a_region(STORY))
    on_the_board(ledger, held, GITHUB_COLUMN[item_update.PLANNED])

    assert answered(read_on_github(environment, not_held)) == \
        tracker_jobs.StatusAnswer((), "", False, True, (STORY,))
    assert answered(read_on_github(environment, held)).moments == (item_update.PLANNED,)


def test_on_github_a_column_no_moment_is_configured_to_names_the_column_and_no_moment(
        tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = conftest.seed_tracker_issue(ledger)
    on_the_board(ledger, url, UNMAPPED)

    answer = answered(read_on_github(environment, url))

    assert answer.column == UNMAPPED
    assert answer.moments == ()
    assert answer.board is True


def test_on_github_with_no_board_configured_the_answer_says_so_and_no_board_is_read(
        tmp_path):
    """Where the copy names no project, no item is moved, so no moment is
    answered — and the board is never asked. The control is the same issue
    read with the board configured, which does ask it."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = conftest.seed_tracker_issue(ledger)
    on_the_board(ledger, url, GITHUB_COLUMN[item_update.PLANNED])

    answer = answered(read_on_github(environment, url, block=NO_BOARD))

    assert answer == tracker_jobs.StatusAnswer((), "", False, False)
    assert gh_board_reads(ledger) == []

    assert answered(read_on_github(environment, url)).board is True
    assert gh_board_reads(ledger) != []


def test_on_github_an_item_the_boards_filter_does_not_answer_is_found_on_the_board(
        tmp_path):
    """An item added moments ago is not yet among what the board's filter
    answers, while the read of every item names it: the item is still answered
    with its column, over as many pages of the board's items as it takes. The
    control is the same read with that read refused, which fails rather than
    answering no column."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = conftest.seed_tracker_issue(ledger)
    column = GITHUB_COLUMN[item_update.READY_TO_MERGE]
    on_the_board(ledger, url, column, seen_by_the_filter=False)
    for _ in range(2):
        on_the_board(ledger, conftest.seed_tracker_issue(ledger),
                     GITHUB_COLUMN[item_update.PLANNING])
    paged = {conftest.TRACKER_PAGE_SIZE_VARIABLE: "1"}

    answer = answered(read_on_github(environment, url, extra=paged))

    assert answer.moments == (item_update.READY_TO_MERGE,)
    assert answer.column == column
    # The premise: the filter was asked and answered nothing, and the board's
    # items were read over more than one page before the issue's was found.
    (filtered,) = conftest.tracker_ledger(ledger)["filter_answers"]
    assert filtered["answered"] == []
    assert len(conftest.tracker_attempts(ledger, conftest.BOARD_ITEMS_CALL)) > 1

    refused = read_on_github(environment, url, extra={
        **paged, conftest.TRACKER_FAIL_VARIABLE: conftest.BOARD_ITEMS_CALL})
    assert refused.returncode not in (0, None), refused
    assert refused.stderr.strip()
    assert printed_no_answer(refused)


#: Each read the GitHub status job makes of an item its board's filter
#: answers, as the fake names the call — the board's own read under gh's own
#: subcommand name. The read of every item, made only where the filter does
#: not answer the item, is refused in the test above.
GITHUB_REFUSED_CALLS = {
    "the-issue": conftest.ISSUE_VIEW_CALL,
    "the-board": "view",
    "what-the-boards-filter-answers": conftest.BOARD_FILTER_CALL,
    "the-items-field-values": conftest.GRAPHQL_CALL,
}


@pytest.mark.parametrize("call", list(GITHUB_REFUSED_CALLS.values()),
                         ids=list(GITHUB_REFUSED_CALLS))
def test_on_github_a_read_that_cannot_be_made_fails_and_answers_no_column(call, tmp_path):
    """A column that cannot be read is not an empty one: the job exits
    non-zero, says why, and prints no answer. The control is the same item
    read with nothing refused, whose answer is read."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = conftest.seed_tracker_issue(ledger)
    on_the_board(ledger, url, GITHUB_COLUMN[item_update.PLANNED])

    refused = read_on_github(environment, url, extra={conftest.TRACKER_FAIL_VARIABLE: call})

    assert refused.returncode not in (0, None), refused
    assert refused.stderr.strip()
    assert printed_no_answer(refused)
    assert call in conftest.tracker_attempts(ledger)
    assert answered(read_on_github(environment, url)).moments == (item_update.PLANNED,)


def test_on_github_no_read_writes_anything_where_a_status_move_does(tmp_path):
    """Every way the read was driven above — on the board, closed, on no
    item, unseen by the board's filter, with no board, refused — reaches no
    write.
    The control is the item job moving the same issue, whose writes the same
    filter reports."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = conftest.seed_tracker_issue(ledger)
    on_the_board(ledger, url, GITHUB_COLUMN[item_update.PLANNING])
    closed = conftest.seed_tracker_issue(ledger, state="CLOSED")
    on_the_board(ledger, closed, UNMAPPED, seen_by_the_filter=False)
    nowhere = conftest.seed_tracker_issue(ledger)

    for key in (url, closed, nowhere):
        assert read_on_github(environment, key).returncode == 0
    assert read_on_github(environment, url, block=NO_BOARD).returncode == 0
    for call in GITHUB_REFUSED_CALLS.values():
        refused = read_on_github(environment, url,
                                 extra={conftest.TRACKER_FAIL_VARIABLE: call})
        assert refused.returncode not in (0, None), (call, refused)

    assert conftest.tracker_attempts(ledger)
    assert gh_writes(ledger) == []

    moved = conftest.run_tracker_job(ITEM_JOB, {"key": url, "story_id": STORY,
                                                "status": item_update.PLANNED},
                                     conftest.tracker_settings(**BOARD_BLOCK), environment)
    assert moved.returncode == 0, moved.stderr
    assert gh_writes(ledger) != []
    assert answered(read_on_github(environment, url)).moments == (item_update.PLANNED,)


# ---------------------------------------------------------------------------
# GitLab: an issue's labels in the status scope
# ---------------------------------------------------------------------------

GITLAB_PROJECT = conftest.gitlab_setting("project")
STATUS_SCOPE = conftest.gitlab_setting("status_scope")
A_SCOPE = "xyzzy-status"
GITLAB_BLOCK = {GITLAB_PROJECT: conftest.GLAB_REMOTE_PROJECT, STATUS_SCOPE: A_SCOPE}


def in_scope(value: str) -> str:
    return conftest.gitlab_scoped(A_SCOPE, value)


def an_issue_labelled(ledger, *labels: str, state: str = "opened") -> str:
    """An issue carrying `labels` and a label outside the scope, by number."""
    return str(conftest.seed_glab_issue(
        ledger, labels=[conftest.gitlab_scoped("xyzzy-other", "kept"), *labels], state=state))


def read_on_gitlab(environment: dict, key: str, *, block: dict | None = None,
                   extra: dict | None = None) -> conftest.TrackerRun:
    return conftest.run_gitlab_job(STATUS_JOB, {"key": key},
                                   conftest.gitlab_settings(**(GITLAB_BLOCK if block is None
                                                               else block)),
                                   {**environment, **(extra or {})})


def glab_writes(ledger) -> list[dict]:
    return [one for one in conftest.glab_requests(ledger) if one["method"] != "GET"]


@pytest.mark.parametrize("token", TOKENS)
def test_on_gitlab_an_issues_status_label_answers_the_moment_it_stands_for(token, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    key = an_issue_labelled(ledger, in_scope(GITLAB_COLUMN[token]))

    answer = answered(read_on_gitlab(environment, key))

    assert answer == tracker_jobs.StatusAnswer((token,), GITLAB_COLUMN[token], False, True)


def test_on_gitlab_a_closed_issue_is_answered_closed_beside_an_open_one(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    label = in_scope(GITLAB_COLUMN[item_update.IN_PROGRESS])
    closed = an_issue_labelled(ledger, label, state="closed")
    opened = an_issue_labelled(ledger, label)

    assert answered(read_on_gitlab(environment, closed)).closed is True
    assert answered(read_on_gitlab(environment, opened)).closed is False
    assert answered(read_on_gitlab(environment, closed)).moments == (item_update.IN_PROGRESS,)


def test_on_gitlab_an_issue_carrying_no_status_label_answers_no_column(tmp_path):
    """The control is an issue carrying one, read by the same job."""
    environment, ledger = conftest.fake_glab(tmp_path)
    bare = an_issue_labelled(ledger)
    labelled = an_issue_labelled(ledger, in_scope(GITLAB_COLUMN[item_update.PLANNED]))

    assert answered(read_on_gitlab(environment, bare)) == \
        tracker_jobs.StatusAnswer((), "", False, True)
    assert answered(read_on_gitlab(environment, labelled)).moments == (item_update.PLANNED,)


def test_on_gitlab_a_label_no_moment_is_configured_to_names_the_column_and_no_moment(
        tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    key = an_issue_labelled(ledger, in_scope(UNMAPPED))

    answer = answered(read_on_gitlab(environment, key))

    assert (answer.column, answer.moments, answer.board) == (UNMAPPED, (), True)


def test_on_gitlab_two_status_labels_answer_no_single_moment(tmp_path):
    """The fake's Free tier keeps every label of a scope, as GitLab's does, so
    an issue can carry two: the column names both and stands for neither."""
    environment, ledger = conftest.fake_glab(tmp_path)
    first = GITLAB_COLUMN[item_update.PLANNED]
    second = GITLAB_COLUMN[item_update.IN_PROGRESS]
    key = an_issue_labelled(ledger, in_scope(first), in_scope(second))

    answer = answered(read_on_gitlab(environment, key))

    assert answer.moments == ()
    assert first in answer.column and second in answer.column


def test_on_gitlab_with_no_status_scope_the_answer_says_no_board_is_configured(tmp_path):
    """The control is the same issue read under a scope, answered with its
    moment."""
    environment, ledger = conftest.fake_glab(tmp_path)
    key = an_issue_labelled(ledger, in_scope(GITLAB_COLUMN[item_update.PLANNED]))

    assert answered(read_on_gitlab(environment, key,
                                   block={**GITLAB_BLOCK, STATUS_SCOPE: ""})) == \
        tracker_jobs.StatusAnswer((), "", False, False)
    assert answered(read_on_gitlab(environment, key)).moments == (item_update.PLANNED,)


def test_on_gitlab_an_issue_that_cannot_be_read_fails_and_answers_no_column(tmp_path):
    """The control is the same issue read with nothing refused."""
    environment, ledger = conftest.fake_glab(tmp_path)
    key = an_issue_labelled(ledger, in_scope(GITLAB_COLUMN[item_update.PLANNED]))

    refused = read_on_gitlab(environment, key,
                             extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_READ})

    assert refused.returncode not in (0, None), refused
    assert refused.stderr.strip()
    assert printed_no_answer(refused)
    assert answered(read_on_gitlab(environment, key)).moments == (item_update.PLANNED,)


def test_on_gitlab_no_read_writes_anything_where_a_status_move_does(tmp_path):
    """Every request the reads above make is a GET. The control is the item
    job moving the same issue, whose write the same filter reports."""
    environment, ledger = conftest.fake_glab(tmp_path)
    key = an_issue_labelled(ledger, in_scope(GITLAB_COLUMN[item_update.PLANNING]))
    two = an_issue_labelled(ledger, in_scope(GITLAB_COLUMN[item_update.PLANNED]),
                            in_scope(UNMAPPED), state="closed")

    for one in (key, two):
        assert read_on_gitlab(environment, one).returncode == 0
    assert read_on_gitlab(environment, key, block={**GITLAB_BLOCK, STATUS_SCOPE: ""}) \
        .returncode == 0
    read_on_gitlab(environment, key,
                   extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_READ})

    assert conftest.glab_requests(ledger)
    assert glab_writes(ledger) == []

    moved = conftest.run_gitlab_job(ITEM_JOB, {"key": key, "story_id": STORY,
                                               "status": item_update.PLANNED},
                                    conftest.gitlab_settings(**GITLAB_BLOCK), environment)
    assert moved.returncode == 0, moved.stderr
    assert glab_writes(ledger) != []
    assert answered(read_on_gitlab(environment, key)).moments == (item_update.PLANNED,)


# ---------------------------------------------------------------------------
# Both adapters: the question
# ---------------------------------------------------------------------------

def test_a_status_question_naming_no_item_is_refused_by_both_adapters(tmp_path):
    """No key, or a blank one, is refused with a reason; the control is the
    same job on the same fake asked about an issue it holds."""
    gh_environment, gh_ledger = conftest.fake_tracker(tmp_path / "gh", projects=a_board())
    glab_environment, glab_ledger = conftest.fake_glab(tmp_path / "glab")
    url = conftest.seed_tracker_issue(gh_ledger)
    iid = an_issue_labelled(glab_ledger)

    for question in ({}, {"key": "  "}):
        for run in (conftest.run_tracker_job(STATUS_JOB, question,
                                             conftest.tracker_settings(**BOARD_BLOCK),
                                             gh_environment),
                    conftest.run_gitlab_job(STATUS_JOB, question,
                                            conftest.gitlab_settings(**GITLAB_BLOCK),
                                            glab_environment)):
            assert run.returncode not in (0, None), (question, run)
            assert run.stderr.strip(), question

    assert read_on_github(gh_environment, url).returncode == 0
    assert read_on_gitlab(glab_environment, iid).returncode == 0


# ---------------------------------------------------------------------------
# Both adapters: the stories whose copies the item carries
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OnAFake:
    """One adapter over its fake: how to file an item with a body, read it
    with a board configured or without one, put a story's copy on it through
    the item job, and what the fake was asked — its writes, and its reads of
    one item by itself."""

    file: Callable[[str], str]
    read: Callable[..., tracker_jobs.StatusAnswer]
    publish: Callable[[str, str], conftest.TrackerRun]
    writes: Callable[[], list]
    item_reads: Callable[[], list]


def a_copy_question(key: str, story_id: str) -> dict:
    return {"key": key, "story_id": story_id,
            "document": item_update.projection(story_id, "xyzzy: a plan")}


def on_github(tmp_path) -> OnAFake:
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())

    def file(body: str) -> str:
        url = conftest.seed_tracker_issue(ledger, body=body)
        on_the_board(ledger, url, GITHUB_COLUMN[item_update.PLANNED])
        return url

    return OnAFake(
        file,
        lambda key, board=True: answered(
            read_on_github(environment, key, block=None if board else NO_BOARD)),
        lambda key, story_id: conftest.run_tracker_job(
            ITEM_JOB, a_copy_question(key, story_id),
            conftest.tracker_settings(**BOARD_BLOCK), environment),
        lambda: gh_writes(ledger),
        lambda: conftest.tracker_attempts(ledger, conftest.ISSUE_VIEW_CALL))


def on_gitlab(tmp_path) -> OnAFake:
    environment, ledger = conftest.fake_glab(tmp_path)
    no_board = {**GITLAB_BLOCK, STATUS_SCOPE: ""}

    def file(body: str) -> str:
        return str(conftest.seed_glab_issue(
            ledger, description=body,
            labels=[in_scope(GITLAB_COLUMN[item_update.PLANNED])]))

    return OnAFake(
        file,
        lambda key, board=True: answered(
            read_on_gitlab(environment, key, block=None if board else no_board)),
        lambda key, story_id: conftest.run_gitlab_job(
            ITEM_JOB, a_copy_question(key, story_id),
            conftest.gitlab_settings(**GITLAB_BLOCK), environment),
        lambda: glab_writes(ledger),
        lambda: conftest.glab_requests(ledger, conftest.GLAB_ISSUE_READ))


ON_A_FAKE = {"github": on_github, "gitlab": on_gitlab}


@pytest.mark.parametrize("board", [True, False], ids=["a-board", "no-board"])
@pytest.mark.parametrize("adapter", list(ON_A_FAKE))
def test_the_answer_names_each_story_whose_copy_the_item_job_put_on_the_item(
        adapter, board, tmp_path):
    """None at first; then each story's, as the item job puts it there. The
    copies are answered from the one read of the item the job already made,
    and reading writes nothing, where the publishes between do."""
    fake = ON_A_FAKE[adapter](tmp_path)
    key = fake.file("What the brief says.")

    answer = fake.read(key, board=board)
    assert answer.copies == ()
    assert answer.board is board
    assert len(fake.item_reads()) == 1
    assert fake.writes() == []

    for story_id, copies in ((STORY, (STORY,)), (ANOTHER_STORY, (STORY, ANOTHER_STORY))):
        published = fake.publish(key, story_id)
        assert published.returncode == 0, published.stderr
        written, reads = len(fake.writes()), len(fake.item_reads())
        assert written
        assert fake.read(key, board=board).copies == copies
        assert len(fake.item_reads()) == reads + 1
        assert len(fake.writes()) == written


def a_region(story_id: str) -> str:
    """A story's copy as it stands on an item."""
    begin, end = (tracker_jobs.marker_line(f"{prefix}{story_id}")
                  for prefix in (tracker_jobs.STORY_BEGIN_PREFIX,
                                 tracker_jobs.STORY_END_PREFIX))
    return f"{begin}\nxyzzy: a copy of a plan\n{end}"


#: Each way a body shows a copy's lines as code rather than carrying the copy.
QUOTED_AS_CODE = {
    "in a fenced block": lambda lines: f"```\n{lines}\n```",
    "in a block left open": lambda lines: f"~~~\n{lines}",
    "in an indented block":
        lambda lines: "\n".join(f"    {line}" for line in lines.split("\n")),
    "in a code span": lambda lines: f"Its copy starts at `{lines.split(chr(10))[0]}`.",
}


@pytest.mark.parametrize("quoted", list(QUOTED_AS_CODE))
@pytest.mark.parametrize("adapter", list(ON_A_FAKE))
def test_a_storys_marker_quoted_as_code_counts_for_no_story(adapter, quoted, tmp_path):
    """The story whose copy stands on lines of its own above the quotation is
    answered, and the quoted one is not; the control is the same lines
    unquoted, which are the other story's copy."""
    fake = ON_A_FAKE[adapter](tmp_path)
    opening = f"What the brief says.\n\n{a_region(STORY)}\n\n"

    quoting = fake.file(opening + QUOTED_AS_CODE[quoted](a_region(ANOTHER_STORY)))
    carrying = fake.file(opening + a_region(ANOTHER_STORY))

    assert fake.read(quoting).copies == (STORY,)
    assert fake.read(carrying).copies == (STORY, ANOTHER_STORY)


# ---------------------------------------------------------------------------
# Who carries the status read
# ---------------------------------------------------------------------------

def test_the_status_read_is_carried_by_an_adapter_and_by_no_configured_command():
    """Every command key configured carries its own job and still leaves the
    status read to nothing; a configuration naming an adapter carries it."""
    commands = {key: f"xyzzy-{job}-command" for job, key in tracker.COMMAND_KEYS.items()}

    carrier, problem = tracker.carrier(commands, STATUS_JOB)
    assert (carrier, problem) == (None, "")
    # The control for the commands: each carries the job it is configured for.
    for job in tracker.COMMAND_KEYS:
        assert tracker.carrier(commands, job)[0] is not None, job

    assert tracker.carrier({}, STATUS_JOB) == (None, "")
    for config in (conftest.tracker_block(), conftest.gitlab_block()):
        carrier, problem = tracker.carrier(config, STATUS_JOB)
        assert carrier is not None and problem == "", config


# ---------------------------------------------------------------------------
# The answer's one shape
# ---------------------------------------------------------------------------

def a_job(settings: dict) -> tracker_jobs.Job:
    return tracker_jobs.Job(settings, 60.0, None, {})


@pytest.mark.parametrize("token", TOKENS)
def test_what_the_answer_is_written_as_is_what_it_is_read_as(token):
    """The writer reads the moments off the job's settings and the copies off
    the item's body, and the reader reads back exactly what it wrote."""
    settings = conftest.tracker_settings()
    column = settings[tracker_jobs.MOMENT_COLUMNS[token]]

    written = tracker_jobs.status_answer(a_job(settings), column, closed=True, board=True,
                                         body=a_region(STORY))

    assert tracker_jobs.read_status_answer(written) == \
        tracker_jobs.StatusAnswer((token,), column, True, True, (STORY,))


def test_an_answer_where_no_board_is_configured_carries_no_moment_and_no_column():
    """The copies are answered all the same: they are read off the item's
    body, which no board decides."""
    settings = conftest.tracker_settings()
    column = settings[tracker_jobs.MOMENT_COLUMNS[item_update.PLANNED]]

    written = tracker_jobs.status_answer(a_job(settings), column, closed=False, board=False,
                                         body=a_region(STORY))

    assert tracker_jobs.read_status_answer(written) == \
        tracker_jobs.StatusAnswer((), "", False, False, (STORY,))


#: An answer this module writes, every field well formed.
WELL_FORMED = {tracker_jobs.STATUS_MOMENTS: [item_update.PLANNED],
               tracker_jobs.STATUS_COLUMN: "xyzzy column",
               tracker_jobs.STATUS_CLOSED: False,
               tracker_jobs.STATUS_BOARD: True,
               tracker_jobs.STATUS_COPIES: [STORY, ANOTHER_STORY]}

#: Each way an answer is not one: a field missing, or holding the wrong kind.
MALFORMED = [
    pytest.param(None, id="not-a-document"),
    *[pytest.param({name: value for name, value in WELL_FORMED.items() if name != left},
                   id=f"no-{left}") for left in WELL_FORMED],
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_MOMENTS: item_update.PLANNED},
                 id="moments-not-a-list"),
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_MOMENTS: [1]},
                 id="a-moment-not-text"),
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_COLUMN: None}, id="column-not-text"),
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_CLOSED: "no"}, id="closed-not-boolean"),
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_BOARD: 1}, id="board-not-boolean"),
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_COPIES: STORY}, id="copies-not-a-list"),
    pytest.param({**WELL_FORMED, tracker_jobs.STATUS_COPIES: [None]}, id="a-story-not-text"),
]


@pytest.mark.parametrize("document", MALFORMED)
def test_a_document_that_is_not_an_answer_is_refused_by_the_reader(document):
    """The control is the well-formed answer, read whole."""
    words = "[]" if document is None else json.dumps(document)

    with pytest.raises(ValueError):
        tracker_jobs.read_status_answer(words)

    assert tracker_jobs.read_status_answer(json.dumps(WELL_FORMED)) == \
        tracker_jobs.StatusAnswer((item_update.PLANNED,), "xyzzy column", False, True,
                                  (STORY, ANOTHER_STORY))
