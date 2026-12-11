"""Validation for #691: a brief's card is found without reading the whole board.

Planning from a brief and the status read `l5-reconcile` makes both have to
find one issue's card on the GitHub project board. They ask the board's own
filter for the issue's number, and read the board's whole list only where the
filter's answer does not hold the card, so neither grows with the board. GitHub's
filter, given `#` and a number, also answers every card holding that number as
a field's value, so a card is taken for the issue's only where it stands for
that very issue.

Both jobs are driven against the suite's fake `gh`, which filters a board's
items as GitHub was measured to, and what each asked for is read from the
fake's own record:

  * **a card the filter answers** is found with one read of it and no read of
    the whole list, wherever on the board the card stands and however many
    cards there are, and though the filter answers other cards ahead of it;
  * **a card the filter does not answer**, one added moments ago or an archived
    one, is found by the whole list, though the filter answers another card,
    and that list is read from its end, where new cards stand;
  * **an issue the board holds no card for** is answered as having none, after
    both reads, though the filter answers another card;
  * **the board's fields** are asked for by neither.

Which card was found is read from the record as well: the one whose field
values the job then read. Every absence asserted sits beside its control, named
where it stands.
"""
from __future__ import annotations

import json

import pytest

import conftest
import github_tracker
import item_update
import tracker
import tracker_jobs
from test_a_filed_brief_is_held_once_where_its_tracker_keeps_it import (
    A_NODE_A_PAGE,
    A_REQUIRED_PART,
    FIELD_NAMES,
    KEY,
    NUMBER,
    OWNER,
    Held,
    a_tracker,
    marker,
)
from test_brief_fetch import harness  # noqa: F401 - the fixture harness root
from test_filed_query import PROJECT_VIEW_CALL, gh_column_key

BOARD = f"{OWNER}/{NUMBER}"

#: The two jobs that look for an issue's card, by what asks each.
READERS = {"a-fetch": tracker.QUERY, "the-status-read": tracker.STATUS}
EACH_READER = pytest.mark.parametrize("reader", sorted(READERS))

#: The body of an issue holding a brief, so a fetch looks for its card.
HOLDING_A_BRIEF = marker(tracker_jobs.KEY_MARKER_PREFIX, KEY)

ANOTHER_REPOSITORY = "https://elsewhere.invalid/xyzzy-owner/xyzzy-other"


@pytest.fixture
def board(tmp_path, harness) -> Held:
    """The GitHub board a field holds every part of a brief on, empty, and the
    adapter configured to it."""
    return a_tracker("github", tmp_path, harness, True)


def three_issues(board: Held) -> tuple[str, str, str]:
    """The addresses of three issues, each holding a brief. The first is the
    one every test here looks for, whose number is 1."""
    ours, another, a_third = (conftest.seed_tracker_issue(board.ledger, body=HOLDING_A_BRIEF)
                              for _ in range(3))
    assert ours.endswith("/issues/1"), ours
    return ours, another, a_third


def holding_our_number() -> dict:
    """A card's values, one field holding the number of the issue looked for."""
    return {gh_column_key(FIELD_NAMES[A_REQUIRED_PART]): "1"}


def put(board: Held, url: str, values: dict | None = None, **given) -> str:
    """The issue at `url` given a card at the board's end, answered by its id."""
    return conftest.put_on_the_board(board.ledger, BOARD, url, values, **given)


def look_for(board: Held, reader: str, key: str = "1") -> tuple[list[str], list[str]]:
    """One look for the card of the issue `key` names, required to succeed: the
    calls the job made, and the id of each card whose values it read."""
    before = len(conftest.tracker_attempts(board.ledger))
    answer = board.job(READERS[reader], {"key": key})
    assert answer.returncode == 0, answer.stderr
    made = conftest.tracker_ledger(board.ledger)["invocations"][before:]
    read = [word[len("item="):] for one in made if one["call"] == conftest.GRAPHQL_CALL
            for word in one["argv"] if word.startswith("item=")]
    return [one["call"] for one in made], read


def the_filter_answered(board: Held) -> list[str]:
    """The ids of the cards the filter answered the last time it was asked."""
    return conftest.tracker_ledger(board.ledger)["filter_answers"][-1]["answered"]


# ===========================================================================
# A card the filter answers
# ===========================================================================

def more_cards_than_a_page(board: Held) -> None:
    """Cards standing for no issue, more than one page of the whole list holds."""
    def give(state):
        state["projects"][BOARD]["items"] += [
            {"id": f"PVTI_xyzzy-{index}", "url": ""}
            for index in range(github_tracker.PAGE_SIZE + 1)]
    conftest.rewrite_tracker_ledger(board.ledger, give)


@pytest.mark.parametrize("stands", ["first", "between", "last", "among-more-than-a-page"])
@EACH_READER
def test_a_card_the_filter_answers_is_found_with_no_other_read_of_the_boards_items(
        reader, stands, board):
    """The calls are the whole record of the look, so a read of the whole list
    would show in it, as it does below where the filter misses the card; and
    they are the same wherever the card stands."""
    ours, another, a_third = three_issues(board)
    cards = {}
    if stands != "first":
        cards[another] = put(board, another)
    if stands == "among-more-than-a-page":
        more_cards_than_a_page(board)
    cards[ours] = put(board, ours)
    if stands != "last":
        cards[a_third] = put(board, a_third)
    if stands == "among-more-than-a-page":
        more_cards_than_a_page(board)

    calls, read = look_for(board, reader)

    assert calls == [conftest.ISSUE_VIEW_CALL, PROJECT_VIEW_CALL,
                     conftest.BOARD_FILTER_CALL, conftest.GRAPHQL_CALL]
    assert read == [cards[ours]]


def a_card_holding_our_number(board: Held, another: str) -> str:
    return put(board, another, holding_our_number())


def a_card_for_an_issue_of_our_number_elsewhere(board: Held, _another: str) -> str:
    return put(board, conftest.seed_tracker_issue_elsewhere(
        board.ledger, ANOTHER_REPOSITORY, 1, body=HOLDING_A_BRIEF))


#: What else the filter answers for `#` and the number of the issue looked for.
ALSO_ANSWERED = {"a-field-holding-the-number": a_card_holding_our_number,
                 "an-issue-of-that-number-elsewhere": a_card_for_an_issue_of_our_number_elsewhere}


@pytest.mark.parametrize("also", sorted(ALSO_ANSWERED))
@EACH_READER
def test_a_card_the_filter_answers_ahead_of_the_issues_own_is_not_taken_for_it(
        reader, also, board):
    """The other card comes first in the filter's answer, and the fake answers
    one card a page, so the issue's own is on the answer's second page: a look
    taking the first card answered, or reading only the first page, would miss
    it."""
    ours, another, _ = three_issues(board)
    theirs = ALSO_ANSWERED[also](board, another)
    card = put(board, ours)
    board.environment.update(A_NODE_A_PAGE)

    calls, read = look_for(board, reader)

    assert the_filter_answered(board) == [theirs, card]
    assert read == [card]
    assert calls.count(conftest.BOARD_FILTER_CALL) == 2
    assert conftest.BOARD_ITEMS_CALL not in calls


# ===========================================================================
# A card the filter does not answer
# ===========================================================================

def added_moments_ago(board: Held, ours: str) -> str:
    return put(board, ours, seen_by_the_filter=False)


def archived(board: Held, ours: str) -> str:
    return put(board, ours, {conftest.BOARD_ITEM_ARCHIVED_KEY: True})


NOT_ANSWERED = {"added-moments-ago": added_moments_ago, "archived": archived}


@pytest.mark.parametrize("why", sorted(NOT_ANSWERED))
@EACH_READER
def test_a_card_the_filter_does_not_answer_is_still_found(reader, why, board):
    """The filter answers another card, one holding the issue's number as a
    field's value, so what it answers is not empty and is still not the
    issue's. Both cards are on the board, so the whole list names each."""
    ours, another, _ = three_issues(board)
    theirs = put(board, another, holding_our_number())
    card = NOT_ANSWERED[why](board, ours)

    calls, read = look_for(board, reader)

    assert the_filter_answered(board) == [theirs]
    assert read == [card]
    assert calls == [conftest.ISSUE_VIEW_CALL, PROJECT_VIEW_CALL, conftest.BOARD_FILTER_CALL,
                     conftest.BOARD_ITEMS_CALL, conftest.GRAPHQL_CALL]


#: Where the card stands among three, the fake answering one a page, and how
#: many pages of the whole list are read to find it from the list's end.
FROM_THE_END = {"last": 1, "first": 3}


@pytest.mark.parametrize("stands", sorted(FROM_THE_END))
@EACH_READER
def test_the_whole_list_is_read_from_its_end_and_no_further_than_the_card(
        reader, stands, board):
    ours, another, a_third = three_issues(board)
    if stands == "first":
        card = added_moments_ago(board, ours)
    put(board, another)
    put(board, a_third)
    if stands == "last":
        card = added_moments_ago(board, ours)
    board.environment.update(A_NODE_A_PAGE)

    calls, read = look_for(board, reader)

    assert read == [card]
    assert calls.count(conftest.BOARD_ITEMS_CALL) == FROM_THE_END[stands]


# ===========================================================================
# An issue the board holds no card for
# ===========================================================================

@pytest.mark.parametrize("also", sorted(ALSO_ANSWERED))
@EACH_READER
def test_an_issue_the_board_holds_no_card_for_is_answered_as_having_none(reader, also, board):
    """The filter answers a card that is not the issue's, and that card is in
    the whole list as well. Neither is read for the issue, and what is answered
    is an issue with no column, or a brief with nothing from the board. The
    control is the same look once the issue has a card, which reads it."""
    ours, another, _ = three_issues(board)
    theirs = ALSO_ANSWERED[also](board, another)

    calls, read = look_for(board, reader)

    assert the_filter_answered(board) == [theirs]
    assert read == []
    assert [one for one in calls if one in (conftest.BOARD_FILTER_CALL,
                                            conftest.BOARD_ITEMS_CALL)] == \
        [conftest.BOARD_FILTER_CALL, conftest.BOARD_ITEMS_CALL]
    answer = board.job(READERS[reader], {"key": "1"}).stdout
    if reader == "the-status-read":
        assert tracker_jobs.read_status_answer(answer) == \
            tracker_jobs.StatusAnswer((), "", False, True)
    else:
        assert A_REQUIRED_PART not in json.loads(answer)["brief"]

    card = put(board, ours)
    assert look_for(board, reader)[1] == [card]


# ===========================================================================
# The board's fields
# ===========================================================================

#: A Status field offering the column a story in progress moves its card to.
STATUS_FIELD = conftest.tracker_settings()["status_field"]
IN_PROGRESS = conftest.tracker_settings()[
    tracker_jobs.MOMENT_COLUMNS[item_update.IN_PROGRESS]]


@EACH_READER
def test_a_look_for_a_card_never_asks_for_the_boards_fields(reader, board):
    """Asked of a card the filter answers and of one only the whole list
    holds. The control is a story's move of the same card, which has to know
    the field it writes to, and which the same record shows asking."""
    conftest.rewrite_tracker_ledger(
        board.ledger, lambda state: state["projects"][BOARD]["fields"].append(
            {"id": "PVTSSF_xyzzy-status", "name": STATUS_FIELD, "type": "SINGLE_SELECT",
             "options": [{"id": "opt-xyzzy-in-progress", "name": IN_PROGRESS}]}))
    ours, another, _ = three_issues(board)
    put(board, ours)
    put(board, another, seen_by_the_filter=False)

    for key in ("1", "2"):
        calls, read = look_for(board, reader, key)
        assert len(read) == 1, (key, read)
        assert conftest.BOARD_FIELDS_CALL not in calls, key

    moved = board.job(tracker.ITEM, {"key": "1", "story_id": "story-xyzzy",
                                     "status": item_update.IN_PROGRESS})
    assert moved.returncode == 0, moved.stderr
    assert conftest.BOARD_FIELDS_CALL in conftest.tracker_attempts(board.ledger)
