"""Validation for #691 and #692: a board field that cannot hold a value is named,
and every field a board holds is read.

A filing, a story's move and `l5-init`'s live check each have to know a GitHub
board's fields. Each reads all of them, however many there are, or says it
could not. And each says which of these keeps a field from holding a value: the
board has no such field, the field is not single-select, or it has no such
option.

The adapter is driven against the suite's fake `gh` on a board whose fields
fill more than one page, every field the adapter writes to standing after the
first, and what is held is:

  * **the whole board.** The filing lands with every part in its field, the
    move lands, and the live check lists nothing at all.

  * **each lack**, of the Status field and of a field holding part of a
    brief: the filing waits and the move fails, naming the field, the value
    and which lack it is; once the board is right the filing lands on the
    same issue and the move lands; and the live check lists the field in the
    same words. The whole board is the control for every lack, and the lacks
    are each other's for the words that tell them apart.

  * **everything the live check lists.** Every configured field, where the
    board has none of them or holds each as another type; and, for each part
    of a brief whose values the harness knows, every value its field has no
    option for, the area's having no list to be held to. The kinds are the
    repository's own where it names a list, and a list that cannot be read
    leaves those options not checked and the other parts' checked.

  * **a list of fields that cannot be read to its end.** The filing stays
    pending, the move fails and the live check reports the board as not
    checked, and none of them calls a field missing. The control for that
    absence is each lack above, reported in words the same reading finds.

The values a brief's parts may have are read from where each is declared.
"""
from __future__ import annotations

import json

import pytest

import command_transport
import conftest
import github_tracker
import harness_config
import item_update
import tracker
import tracker_jobs
from test_a_filed_brief_is_held_once_where_its_tracker_keeps_it import (
    AREAS,
    CLASSIFICATION,
    DECLARING_OWN_KIND,
    FIELD_NAMES,
    GITHUB_COLUMNS,
    KIND,
    NUMBER,
    OWN_KIND,
    OWNER,
    Held,
    a_brief,
    a_tracker,
)
from test_brief_fetch import harness  # noqa: F401 - the fixture harness root
from test_filed_query import declared_values, gh_column_key
from test_filed_query import setting as github_setting

BOARD = f"{OWNER}/{NUMBER}"
STATUS_FIELD = conftest.tracker_settings()["status_field"]
INBOX = "xyzzy Inbox"
#: Every column the settings below name, so every option the Status field needs.
MOMENT_COLUMN = {token: conftest.tracker_settings()[name]
                 for token, name in tracker_jobs.MOMENT_COLUMNS.items()}
A_MOVE = item_update.IN_PROGRESS

BLOCK = {**GITHUB_COLUMNS, github_setting("new_item_column"): INBOX}

#: Every value a part of a brief may have, as the board names its option: the
#: kinds and the scales the brief's schema declares, the workflows the harness
#: defines, and two areas, which nothing declares.
VALUES = {part: declared_values(part) for part in CLASSIFICATION
          if part not in ("workflow", "area")}
VALUES["workflow"] = tuple(harness_config.workflow_names(conftest.HARNESS_ROOT))
VALUES["area"] = AREAS

#: The parts whose possible values the harness knows.
KNOWN = [part for part in CLASSIFICATION if part != "area"]

#: The brief filed here: each part at a value the board offers.
BRIEF = a_brief(workflow=VALUES["workflow"][0])


def single_select(identity: str, name: str, options) -> dict:
    return {"id": f"PVTSSF_{identity}", "name": name, "type": "SINGLE_SELECT",
            "options": [{"id": f"opt-{identity}-{at}", "name": option}
                        for at, option in enumerate(options)]}


def every_field() -> list[dict]:
    """The whole board's fields: a first page of fields nothing here names,
    then the Status field offering every configured column and a field per part
    of a brief offering every value it may have."""
    first_page = [{"id": f"PVTF_xyzzy-{index}", "name": f"xyzzy filler {index}", "type": "TEXT"}
                  for index in range(github_tracker.PAGE_SIZE)]
    return [*first_page,
            single_select("status", STATUS_FIELD, [INBOX, *MOMENT_COLUMN.values()]),
            *(single_select(part, FIELD_NAMES[part], VALUES[part]) for part in CLASSIFICATION)]


def hold(board: Held, fields: list[dict]) -> None:
    conftest.rewrite_tracker_ledger(
        board.ledger, lambda state: state["projects"][BOARD].update({"fields": fields}))


@pytest.fixture
def board(tmp_path, harness) -> Held:
    """The whole board, its Item closed automation on, and the adapter
    configured to it."""
    made = a_tracker("github", tmp_path, harness, True).under(BLOCK)
    hold(made, every_field())
    conftest.rewrite_tracker_ledger(
        made.ledger, lambda state: state["projects"][BOARD].update(
            {"workflows": conftest.board_automations({github_tracker.ITEM_CLOSED: True})}))
    return made


def moved(board: Held, key: str) -> conftest.TrackerRun:
    return board.job(tracker.ITEM, {"key": key, "story_id": "story-xyzzy", "status": A_MOVE})


def status_of(board: Held, url: str) -> str:
    (item,) = [one for one in conftest.tracker_ledger(board.ledger)["projects"][BOARD]["items"]
               if one["url"] == url]
    return item.get(gh_column_key(STATUS_FIELD), "")


LIVE = {tracker_jobs.SETUP_LIVE: True, tracker_jobs.SETUP_BASE_BRANCH: ""}


def checked(answer: conftest.TrackerRun):
    """What a live check answered: what is needed, each saying what goes wrong
    and where to put it right, and what was not checked, each saying why."""
    assert answer.returncode == 0, answer.stderr
    needed, unchecked = tracker_jobs.read_setup_answer(answer.stdout)
    for one in needed:
        assert one.what and one.why and one.where, one
    for one in unchecked:
        assert one.what and one.why, one
    return needed, unchecked


# ===========================================================================
# The whole board
# ===========================================================================

def field_reads(board: Held, job) -> int:
    """How many pages of the board's fields `job` asked for."""
    before = len(conftest.tracker_attempts(board.ledger, conftest.BOARD_FIELDS_CALL))
    job()
    return len(conftest.tracker_attempts(board.ledger, conftest.BOARD_FIELDS_CALL)) - before


def test_a_filing_a_move_and_the_live_check_each_see_every_field_past_the_first_page(board):
    """Each job reads the two pages the fields fill, once, and finds the
    fields it needs on the second. The control is every lack below, where the
    same board with one of those fields missing is named for it."""
    assert field_reads(board, lambda: board.file(BRIEF)) == 2
    (issue,) = board.issues()
    for part in CLASSIFICATION:
        assert board.column(part) == str(BRIEF[part]), part
    assert status_of(board, issue["url"]) == INBOX

    assert field_reads(board, lambda: moved(board, issue["url"])) == 2
    assert status_of(board, issue["url"]) == MOMENT_COLUMN[A_MOVE]

    assert field_reads(board, lambda: checked(board.job(tracker.SETUP, LIVE))) == 2
    assert checked(board.job(tracker.SETUP, LIVE)) == ([], [])


# ===========================================================================
# Each lack
# ===========================================================================

def without_the_field(fields: list[dict], name: str, _value: str) -> list[dict]:
    return [one for one in fields if one["name"] != name]


def as_another_type(fields: list[dict], name: str, _value: str) -> list[dict]:
    return [{"id": one["id"], "name": name, "type": "TEXT"} if one["name"] == name else one
            for one in fields]


def without_the_option(fields: list[dict], name: str, value: str) -> list[dict]:
    return [{**one, "options": [option for option in one["options"] if option["name"] != value]}
            if one["name"] == name else one for one in fields]


#: Each way a field cannot hold a value, how the board is left holding it so,
#: and the words that say which way it is.
LACKS = {
    "the-board-has-no-such-field": (without_the_field, "has no field named"),
    "the-field-is-not-single-select": (as_another_type, "is not single-select"),
    "the-field-has-no-such-option": (without_the_option, "has no option named"),
}
EACH_LACK = pytest.mark.parametrize("lack", sorted(LACKS))


def lacks_said(text: str) -> list[str]:
    """Which of the ways in `LACKS` `text` says a field cannot hold a value."""
    return [lack for lack, (_, words) in sorted(LACKS.items()) if words in text]


def leave_lacking(board: Held, lack: str, name: str, value: str) -> None:
    change, _ = LACKS[lack]
    fields = change(every_field(), name, value)
    assert fields != every_field()
    hold(board, fields)


#: The field a filing writes a value to, by what the field holds: a part of
#: the brief, and the column a new item lands in.
WRITTEN = {"a-part-of-the-brief": (FIELD_NAMES[KIND], str(BRIEF[KIND])),
           "the-status": (STATUS_FIELD, INBOX)}


@EACH_LACK
@pytest.mark.parametrize("what", sorted(WRITTEN))
def test_a_filing_the_board_holds_back_names_the_field_the_value_and_what_is_wrong(
        what, lack, board):
    """It waits, its issue made and named, and once the board is right the
    next sync writes the value to that same issue."""
    name, value = WRITTEN[what]
    leave_lacking(board, lack, name, value)

    waiting = board.sync(BRIEF)

    assert waiting.returncode == command_transport.TRANSIENT_EXIT_CODE, waiting
    assert lacks_said(waiting.stderr) == [lack], waiting.stderr
    assert name in waiting.stderr and value in waiting.stderr, waiting.stderr
    (issue,) = board.issues()
    assert command_transport.item_made(waiting.stdout) == issue["url"], waiting.stdout

    hold(board, every_field())
    assert board.file(BRIEF) == issue["url"]
    assert len(board.issues()) == 1
    assert status_of(board, issue["url"]) == INBOX
    assert {part: board.column(part) for part in CLASSIFICATION} == \
        {part: str(BRIEF[part]) for part in CLASSIFICATION}


@EACH_LACK
def test_a_move_the_board_refuses_names_the_field_the_column_and_what_is_wrong(lack, board):
    """The card is left where it was, and moves once the board is right."""
    url = conftest.seed_tracker_issue(board.ledger)
    column = MOMENT_COLUMN[A_MOVE]
    leave_lacking(board, lack, STATUS_FIELD, column)

    refused = moved(board, url)

    assert refused.returncode not in (0, None), refused
    assert lacks_said(refused.stderr) == [lack], refused.stderr
    assert STATUS_FIELD in refused.stderr and column in refused.stderr, refused.stderr
    assert status_of(board, url) == ""

    hold(board, every_field())
    again = moved(board, url)
    assert again.returncode == 0, again.stderr
    assert status_of(board, url) == column


@EACH_LACK
@pytest.mark.parametrize("what", sorted(WRITTEN))
def test_the_live_check_lists_a_field_for_the_one_thing_wrong_with_it(what, lack, board):
    """One item, naming the field and which lack it is. The whole board, for
    which the same check lists nothing, is the control, asserted above."""
    name, value = WRITTEN[what]
    leave_lacking(board, lack, name, value)

    needed, unchecked = checked(board.job(tracker.SETUP, LIVE))

    (item,) = needed
    assert name in item.what, item
    assert lacks_said(item.what) == [lack], item
    if lack == "the-field-has-no-such-option":
        assert value in item.what, item
    assert unchecked == []


# ===========================================================================
# Everything the live check lists
# ===========================================================================

#: Every configured field: the Status field, and one per part of a brief.
CONFIGURED = [STATUS_FIELD, *FIELD_NAMES.values()]


@pytest.mark.parametrize("lack", ["the-board-has-no-such-field",
                                  "the-field-is-not-single-select"])
def test_the_live_check_lists_every_configured_field_that_cannot_hold_any_value(lack, board):
    """Each once, the Status field among them, and nothing about the options
    of a field that has none to check."""
    change, _ = LACKS[lack]
    fields = every_field()
    for name in CONFIGURED:
        fields = change(fields, name, "")
    hold(board, fields)

    needed, unchecked = checked(board.job(tracker.SETUP, LIVE))

    assert len(needed) == len(CONFIGURED), needed
    for name in CONFIGURED:
        (item,) = [one for one in needed if name in one.what]
        assert lacks_said(item.what) == [lack], item
    assert unchecked == []


def option_lacked(needed, part: str, value: str) -> list:
    """The items naming `value` as an option `part`'s field has none of."""
    return [one for one in needed
            if FIELD_NAMES[part] in one.what and one.what.endswith(f" {value}")]


def test_the_live_check_lists_every_value_a_parts_field_has_no_option_for(board):
    """Every field of a brief's parts is single-select and offers nothing, so
    each value the harness knows the part may have is listed, once, and the
    area, which it holds no list of, is not listed at all. That the area's
    field is checked is shown above, where it is listed for being missing."""
    hold(board, [{**one, "options": []} if one["name"] in FIELD_NAMES.values() else one
                 for one in every_field()])

    needed, unchecked = checked(board.job(tracker.SETUP, LIVE))

    for part in KNOWN:
        for value in VALUES[part]:
            (item,) = option_lacked(needed, part, value)
            assert lacks_said(item.what) == ["the-field-has-no-such-option"], item
    assert len(needed) == sum(len(VALUES[part]) for part in KNOWN), needed
    assert not [one for one in needed if FIELD_NAMES["area"] in one.what]
    assert unchecked == []


def test_the_live_check_holds_the_kinds_field_to_the_repositorys_own_list(board):
    """The board offers every kind the harness ships and not the one kind the
    repository declares, so that one is listed, and the name it replaced is
    not, since no new brief is filed under it. The control is the same board
    under no list of its own, for which nothing is listed."""
    own = board.naming_its_own_kinds([DECLARING_OWN_KIND])

    needed, unchecked = checked(own.ask(tracker.SETUP, LIVE))

    (item,) = needed
    assert option_lacked(needed, KIND, OWN_KIND) == [item]
    assert unchecked == []
    assert checked(board.ask(tracker.SETUP, LIVE)) == ([], [])


def test_a_list_of_kinds_that_cannot_be_read_leaves_those_options_not_checked(board):
    """The repository names a list that is not there. What its kinds are is
    then not known, so the kind's options are reported as not checked, and
    none is listed though the field offers nothing. The other parts need no
    such list, so an option one of them lacks is still listed, which is the
    control for the check having run."""
    other = next(part for part in KNOWN if part != KIND)
    lacked = VALUES[other][0]
    hold(board, without_the_option(
        [{**one, "options": []} if one["name"] == FIELD_NAMES[KIND] else one
         for one in every_field()], FIELD_NAMES[other], lacked))
    own = board.naming_its_own_kinds(None)

    needed, unchecked = checked(own.ask(tracker.SETUP, LIVE))

    (item,) = needed
    assert option_lacked(needed, other, lacked) == [item]
    (not_checked,) = unchecked
    assert FIELD_NAMES[KIND] in not_checked.what, not_checked


# ===========================================================================
# A list of fields that cannot be read to its end
# ===========================================================================

SAID = "xyzzy: the second page of fields was refused"


def answering_fields(page_info) -> github_tracker.GhResult:
    return github_tracker.GhResult(0, json.dumps({"data": {"node": {"fields": {
        "nodes": [], "pageInfo": page_info}}}}), "")


#: Each way the second page of the fields leaves the list unread, as `gh`
#: answers it: refused, carrying nothing about what follows, carrying that
#: account without its answer whether another page follows, and saying another
#: page follows without naming where it starts.
CUT_SHORT = {
    "refused": github_tracker.GhResult(1, "", SAID),
    "saying-nothing-of-what-follows": answering_fields(None),
    "leaving-out-whether-another-page-follows": answering_fields({}),
    "naming-no-place-to-go-on-from": answering_fields({"hasNextPage": True, "endCursor": ""}),
}


@pytest.fixture(params=sorted(CUT_SHORT))
def cut_short(request, monkeypatch) -> str:
    """`gh` answering the first page of a board's fields and cutting the
    second short, every other call answered as the fake answers it."""
    answered = github_tracker.run_gh

    def cutting(args, **given):
        if (any(word.startswith("after=") for word in args)
                and any("fields(" in word for word in args)):
            return CUT_SHORT[request.param]
        return answered(args, **given)

    monkeypatch.setattr(github_tracker, "run_gh", cutting)
    return request.param


def test_a_filing_waits_where_the_fields_cannot_be_read_and_calls_none_missing(
        cut_short, board):
    waiting = board.sync(BRIEF)

    assert waiting.returncode == command_transport.TRANSIENT_EXIT_CODE, waiting
    assert "could not be read" in waiting.stderr, waiting.stderr
    assert lacks_said(waiting.stderr) == [], waiting.stderr
    assert (SAID in waiting.stderr) is (cut_short == "refused"), waiting.stderr
    (issue,) = board.issues()
    assert command_transport.item_made(waiting.stdout) == issue["url"], waiting.stdout


def test_a_move_fails_where_the_fields_cannot_be_read_and_calls_none_missing(
        cut_short, board):
    url = conftest.seed_tracker_issue(board.ledger)

    refused = moved(board, url)

    assert refused.returncode not in (0, None), refused
    assert "could not be read" in refused.stderr, refused.stderr
    assert lacks_said(refused.stderr) == [], refused.stderr
    assert (SAID in refused.stderr) is (cut_short == "refused"), refused.stderr
    assert status_of(board, url) == ""


def test_the_live_check_reports_a_board_whose_fields_cannot_be_read_as_not_checked(
        cut_short, board):
    """Read as holding only the fields of its first page, the board would
    have every configured field listed as missing."""
    needed, unchecked = checked(board.job(tracker.SETUP, LIVE))

    assert needed == []
    (not_checked,) = unchecked
    assert NUMBER in not_checked.what, not_checked
    assert (SAID in not_checked.why) is (cut_short == "refused"), not_checked
