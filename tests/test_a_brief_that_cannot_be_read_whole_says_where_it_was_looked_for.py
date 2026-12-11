"""Validation for #692: a brief that cannot be read whole says where each missing
part was looked for, and a filing that waited loses no part to a setting emptied
meanwhile.

A brief keeps each part where the settings held it when it was filed, so a
setting changed since leaves a part where nothing looks. Planning from such a
brief is refused, and the refusal now names every part a brief must carry that
was found nowhere, with where each was looked for, and says why that happens. A
filing still waiting when a setting is emptied is the exception: the next sync
gives the issue it already made the marker of each part no column holds any
longer, so the brief lands whole.

Both adapters are driven against their fakes, and what is held is:

  * **each setting changed after filing** - emptied, renamed, and on GitHub its
    project dropped or another named - and on GitHub each change to the board
    itself: the issue's card taken away, or a field become one of another type
    while the card goes on holding the value in it. The refusal names exactly
    the required parts that change lost, each with the setting, the field, the
    scope or the missing card, and not the area, which a brief may do without.
    The control in each case is the fetch before the change, which answers the
    brief whole.

  * **an issue whose text was edited** until it holds none of them: the slug
    and the kind are named as well, with the labels the kind was looked for in.

  * **a repository's own command** that names no part is refused in the schema's
    words alone, beside the same answer naming them.

  * **a waiting filing finished**, however its earlier attempt ended: it lands
    on the same issue, each lost part in its marker and nothing else in the
    text changed, and is fetched whole; another sync leaves the text as it is.
    A part the text already holds, in a marker or an older encoded copy, is
    given none, and a text whose encoded copy cannot be decoded is left as it
    is, beside the same text without that copy, which is finished.
    Where the text cannot be written the entry waits and the next sync lands.

  * **an issue an entry finds on its first offer** keeps its text exactly, and
    so does one found by an entry the queue had only held back. The control is
    the same issue and entry once the entry has been offered, which is written
    to.

  * **through the queue itself**, both a filing finished and one held back.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pytest

import brief_fetch
import command_transport
import conftest
import outbox
import outbox_sweep
import test_inspection as producer
import tracker
import tracker_jobs
from test_a_board_field_that_cannot_hold_a_value_is_named import as_another_type, hold
from test_a_filed_brief_is_held_once_where_its_tracker_keeps_it import (
    A_REQUIRED_PART,
    BRIEF_SHAPE,
    CLASSIFICATION,
    FIELD_NAMES,
    GITHUB_COLUMNS,
    KEY,
    KIND,
    MARKED,
    NUMBER,
    ON_EACH_TRACKER,
    OWNER,
    PATHS,
    Held,
    a_brief,
    a_tracker,
    as_fetched,
    corrected_value,
    filed_value,
    github_board,
    held,
    marker,
    marker_values,
)
from test_brief_fetch import (  # noqa: F401 - the fixture harness root and its idioms
    answering,
    encoded_copy_line,
    fetched,
    harness,
)
from test_brief_fetch import a_brief as a_commands_brief
from test_filed_query import ITEM_ADD_CALL
from test_filed_query import setting as github_setting

#: Every part of the classification a brief must carry but its kind, whose
#: marker is in every issue filed: what a brief loses with every column.
REQUIRED = [part for part in CLASSIFICATION
            if part in BRIEF_SHAPE["required"] and part != KIND]
assert A_REQUIRED_PART in REQUIRED and "area" not in REQUIRED, REQUIRED


def found_nowhere(one: Held, key: str) -> dict:
    """Each part the adapter's fetch answer names as found nowhere, with where
    it says it looked."""
    answer = one.ask(tracker.QUERY, {"key": key})
    assert answer.returncode == 0, answer.stderr
    return {each[tracker_jobs.NOWHERE_PART]: each[tracker_jobs.NOWHERE_LOOKED_FOR]
            for each in json.loads(answer.stdout).get(tracker_jobs.FOUND_NOWHERE, [])}


def names_the_part(text: str, part: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(part)}(?![\w-])", text) is not None


# ===========================================================================
# A setting changed after filing
# ===========================================================================

ANOTHER_NUMBER = "8"
assert ANOTHER_NUMBER != NUMBER
RENAMED = "xyzzy renamed"
#: What is said of an issue the board holds no card for, and of one whose card
#: holds nothing a fetch reads under the field's name, whether the card holds
#: nothing there, the board has no such field, or the field is of another type.
NO_CARD = "no card"
NO_SINGLE_SELECT_VALUE = "holds no single-select value"


def with_another_board(one: Held) -> Held:
    """The same owner holding another board as well, with the same fields and
    no card, and the adapter configured to it."""
    (project,) = github_board().values()
    conftest.rewrite_tracker_ledger(
        one.ledger, lambda state: state["projects"].update(
            {f"{OWNER}/{ANOTHER_NUMBER}": {**project, "id": "PVT_xyzzy-another"}}))
    return one.under({**GITHUB_COLUMNS, github_setting("project"): ANOTHER_NUMBER})


def with_its_card_taken_away(one: Held) -> Held:
    conftest.rewrite_tracker_ledger(
        one.ledger,
        lambda state: state["projects"][f"{OWNER}/{NUMBER}"].update({"items": []}))
    return one


def with_its_field_become_another_type(one: Held) -> Held:
    """The board's field holding `A_REQUIRED_PART` become one of another type,
    which offers no options, the issue's card still holding the value in it:
    so a part that is then found nowhere is one the card does hold."""
    board = conftest.tracker_ledger(one.ledger)["projects"][f"{OWNER}/{NUMBER}"]
    hold(one, as_another_type(board["fields"], FIELD_NAMES[A_REQUIRED_PART], ""))
    assert one.column(A_REQUIRED_PART) == str(filed_value(A_REQUIRED_PART))
    return one


def the_setting(value: str) -> Callable[[Held], Held]:
    """The setting holding `A_REQUIRED_PART`'s column given `value`."""
    return lambda one: one.under(
        {**one.block, one.column_setting(A_REQUIRED_PART): value})


@dataclass(frozen=True)
class Changed:
    """One change made after a brief was filed: the tracker, the change, the
    required parts it leaves where nothing looks, and what saying where each
    was looked for must name, worked out by hand for each part."""

    name: str
    change: Callable[[Held], Held]
    lost: list
    looked: Callable[[Held, str], list]


CHANGES = {
    "a-field-setting-emptied": Changed(
        "github", the_setting(""), [A_REQUIRED_PART],
        lambda one, part: [one.column_setting(part), "empty"]),
    "the-project-dropped": Changed(
        "github", lambda one: one.without(github_setting("project")), REQUIRED,
        lambda one, part: [github_setting("project"), "empty"]),
    "another-project-named": Changed(
        "github", with_another_board, REQUIRED,
        lambda one, part: [FIELD_NAMES[part], f"project {ANOTHER_NUMBER}", NO_CARD]),
    "a-field-renamed": Changed(
        "github", the_setting(RENAMED), [A_REQUIRED_PART],
        lambda one, part: [RENAMED, f"project {NUMBER}", NO_SINGLE_SELECT_VALUE]),
    "a-field-become-another-type": Changed(
        "github", with_its_field_become_another_type, [A_REQUIRED_PART],
        lambda one, part: [FIELD_NAMES[part], f"project {NUMBER}", NO_SINGLE_SELECT_VALUE]),
    "the-issues-card-taken-away": Changed(
        "github", with_its_card_taken_away, REQUIRED,
        lambda one, part: [FIELD_NAMES[part], f"project {NUMBER}", NO_CARD]),
    "a-scope-setting-emptied": Changed(
        "gitlab", the_setting(""), [A_REQUIRED_PART],
        lambda one, part: [one.column_setting(part), "empty"]),
    "a-scope-renamed": Changed(
        "gitlab", the_setting(RENAMED), [A_REQUIRED_PART],
        lambda one, part: [RENAMED, "no label"]),
    "every-scope-setting-emptied": Changed(
        "gitlab", lambda one: one.configured(False), REQUIRED,
        lambda one, part: [one.column_setting(part), "empty"]),
}


@pytest.mark.parametrize("case", sorted(CHANGES))
def test_a_plan_is_refused_naming_every_required_part_and_where_each_was_looked_for(
        case, tmp_path, harness):
    changed = CHANGES[case]
    filed_on = a_tracker(changed.name, tmp_path, harness, True)
    address = filed_on.file(a_brief())
    # The control: under the settings it was filed with, it is answered whole.
    whole = filed_on.fetch(address)
    assert whole.fetched, whole.reason
    assert found_nowhere(filed_on, address) == {}

    one = changed.change(filed_on)
    refused = one.fetch(address)

    assert not refused.fetched
    looked = found_nowhere(one, address)
    assert [part for part in looked if part in BRIEF_SHAPE["required"]] == changed.lost
    for part in changed.lost:
        assert names_the_part(refused.reason, part), (part, refused.reason)
        assert looked[part] in refused.reason, (part, refused.reason)
        for words in ["the issue's text", *changed.looked(one, part)]:
            assert words in looked[part], (words, looked[part])
    assert brief_fetch.KEPT_WHERE_IT_WAS_FILED in refused.reason, refused.reason
    # The area is found nowhere too where every column is gone, and a brief
    # may do without one, so the refusal says nothing of it. That the same
    # reading finds a part the refusal does name is asserted above.
    assert ("area" in looked) is (changed.lost == REQUIRED)
    assert not names_the_part(refused.reason, "area"), refused.reason


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_an_issue_holding_only_its_key_names_the_slug_and_the_kind_as_well(
        name, columns, held):
    """The issue's text was edited until only the key's marker is left, and
    its kind's label taken off. The slug is looked for in the text alone, the
    kind in the issue's labels as well."""
    address = held.file(a_brief())
    held.set_body(marker(tracker_jobs.KEY_MARKER_PREFIX, KEY))
    held.set_labels(held.own_labels()[:1])

    refused = held.fetch(address)

    assert not refused.fetched
    looked = found_nowhere(held, address)
    for part in ("slug", KIND, *REQUIRED):
        assert names_the_part(refused.reason, part), (part, refused.reason)
        assert looked[part] in refused.reason, (part, refused.reason)
    assert "its labels" in looked[KIND]
    assert "its labels" not in looked["slug"]
    assert held.column_setting(KIND) in looked[KIND]
    assert held.column_setting(KIND) not in looked["slug"]


# ===========================================================================
# A repository's own command
# ===========================================================================

def test_a_commands_answer_naming_no_part_is_refused_in_the_schemas_words_alone(
        tmp_path, harness):
    """The same brief, lacking one required part, answered with and without an
    account of where it was looked for. Without one, the refusal is what the
    two have in common. The account also names a part the brief carries and one
    it may do without, and neither is said."""
    present = next(part for part in REQUIRED if part != A_REQUIRED_PART)
    brief = {part: value for part, value in a_commands_brief().items()
             if part != A_REQUIRED_PART}
    nowhere = [{tracker_jobs.NOWHERE_PART: part,
                tracker_jobs.NOWHERE_LOOKED_FOR: f"xyzzy: a place for the {part}"}
               for part in (A_REQUIRED_PART, present, "area")]

    silent = fetched(answering(tmp_path / "silent", {"brief": brief}), tmp_path, harness)
    saying = fetched(answering(tmp_path / "saying", {
        "brief": brief, tracker_jobs.FOUND_NOWHERE: nowhere}), tmp_path, harness)

    assert not silent.fetched and not saying.fetched
    assert A_REQUIRED_PART in silent.reason, silent.reason
    assert saying.reason.startswith(silent.reason), (silent.reason, saying.reason)
    added = saying.reason[len(silent.reason):]
    assert f"xyzzy: a place for the {A_REQUIRED_PART}" in added
    assert brief_fetch.KEPT_WHERE_IT_WAS_FILED in added
    for part in (present, "area"):
        assert f"xyzzy: a place for the {part}" not in added, added
    assert brief_fetch.KEPT_WHERE_IT_WAS_FILED not in silent.reason


# ===========================================================================
# A waiting filing finished
# ===========================================================================

def lacking_the_field(one: Held) -> None:
    """The board has no field for `A_REQUIRED_PART`."""
    conftest.rewrite_tracker_ledger(
        one.ledger, lambda state: state["projects"][f"{OWNER}/{NUMBER}"].update(
            {"fields": [each for each in state["projects"][f"{OWNER}/{NUMBER}"]["fields"]
                        if each["name"] != FIELD_NAMES[A_REQUIRED_PART]]}))


def telling(variable: str, call: str) -> Callable[[Held], None]:
    return lambda one: one.environment.__setitem__(variable, call)


@dataclass(frozen=True)
class Waiting:
    """One way a filing is left waiting with its issue made, the settings it
    is then finished under, and the parts those settings hold in no column,
    whose markers the issue does not carry."""

    name: str
    hold_back: Callable[[Held], None]
    then: Callable[[Held], Held]
    lost: list


#: Every part of the classification but the kind, whose marker every issue
#: carries from its filing.
BUT_THE_KIND = [part for part in CLASSIFICATION if part != KIND]

WAITING = {
    "a-field-the-board-lacks-then-its-setting-emptied": Waiting(
        "github", lacking_the_field, the_setting(""), [A_REQUIRED_PART]),
    "a-board-that-cannot-be-written-then-its-project-dropped": Waiting(
        "github", telling(conftest.TRACKER_FAIL_VARIABLE, ITEM_ADD_CALL),
        lambda one: one.without(github_setting("project")), BUT_THE_KIND),
    "a-created-issue-gitlab-never-answered-then-a-scope-emptied": Waiting(
        "gitlab", telling(conftest.GLAB_SILENT_VARIABLE, conftest.GLAB_ISSUE_CREATE),
        the_setting(""), [A_REQUIRED_PART]),
}


def left_waiting(case: str, tmp_path: Path, harness) -> tuple[Held, conftest.TrackerRun]:
    """The tracker under the settings the filing is finished under, once its
    first attempt left one issue made and the entry waiting, and that
    attempt's answer."""
    waiting = WAITING[case]
    one = a_tracker(waiting.name, tmp_path, harness, True)
    before = dict(one.environment)
    waiting.hold_back(one)
    answer = one.sync(a_brief(), attempts=0)
    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert len(one.issues()) == 1
    one.environment.clear()
    one.environment.update(before)
    return waiting.then(one), answer


def lines_added(before: str, after: str) -> list[str]:
    """The lines `after` holds beyond `before`'s, which it must hold in
    order and unchanged."""
    added, kept = [], before.split("\n")
    for line in after.split("\n"):
        if kept and line == kept[0]:
            kept.pop(0)
        else:
            added.append(line)
    assert kept == [], (before, after)
    return added


#: How the earlier attempt ended, as the entry then says it: with what the
#: tracker answered, or with the sweep making it gone before it heard.
ENDED = {"answered": lambda answer: answer.stderr.strip(),
         "crashed": lambda answer: outbox.UNSETTLED_ERROR}


@pytest.mark.parametrize("ended", sorted(ENDED))
@pytest.mark.parametrize("case", sorted(WAITING))
def test_a_waiting_filing_lands_whole_once_the_setting_holding_a_part_is_emptied(
        case, ended, tmp_path, harness):
    one, answer = left_waiting(case, tmp_path, harness)
    before = one.body()
    brief = a_brief()

    address = one.file(brief, attempts=1, last_error=ENDED[ended](answer))

    assert len(one.issues()) == 1
    lost = WAITING[case].lost
    assert sorted(lines_added(before, one.body())) == \
        sorted(marker(MARKED[part], brief[part]) for part in lost)
    landed = one.fetch(address)
    assert landed.fetched, landed.reason
    assert landed.brief == as_fetched(brief)

    # A third try finds every part held and changes nothing in the text.
    after = one.body()
    assert one.file(brief, attempts=2, last_error=ENDED[ended](answer)) == address
    assert one.body() == after


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_a_part_the_issue_already_holds_is_given_no_second_marker(name, columns, held):
    """The issue carries an older encoded copy holding one part and a marker
    of another, each at a value other than the entry's. Neither is written
    again, whatever the entry carries, and every part it holds nowhere is:
    each half is the other's control."""
    in_a_marker = next(part for part in REQUIRED if part != A_REQUIRED_PART)
    brief = a_brief()
    held.seed_older(title=brief["title"], labels=held.own_labels()[:1], columns={},
                    body="\n".join([
                        "xyzzy: the text of an older issue", "",
                        marker(tracker_jobs.KEY_MARKER_PREFIX, KEY),
                        marker(MARKED[in_a_marker], corrected_value(in_a_marker)),
                        encoded_copy_line({A_REQUIRED_PART: corrected_value(A_REQUIRED_PART)})]))
    before = held.body()

    held.file(brief, attempts=1, last_error="xyzzy: what the tracker said")

    assert sorted(lines_added(before, held.body())) == sorted([
        *(marker(tracker_jobs.PATH_MARKER_PREFIX, path) for path in PATHS),
        marker(tracker_jobs.SLUG_MARKER_PREFIX, brief["slug"]),
        *(marker(MARKED[part], brief[part]) for part in CLASSIFICATION
          if part not in (A_REQUIRED_PART, in_a_marker))])
    assert marker_values(held.body(), MARKED[in_a_marker]) == [str(corrected_value(in_a_marker))]


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_an_issue_whose_encoded_copy_cannot_be_decoded_is_left_as_it_is_by_a_filing_tried_again(
        name, columns, held):
    """What such a copy holds is not known, so neither is which parts the
    issue lacks, and its text is not written to. The control is the same entry
    and the same issue with the copy taken out, which is given the marker of
    every part its text then lacks: all the entry carries but its key."""
    brief = a_brief()
    address = held.file(brief)
    only_its_key = marker(tracker_jobs.KEY_MARKER_PREFIX, KEY)
    undecodable = "\n".join([only_its_key, marker(tracker_jobs.PAYLOAD_MARKER_PREFIX,
                                                  "xyzzy: no encoded copy")])
    offered = {"attempts": 1, "last_error": "xyzzy: what the tracker said"}

    held.set_body(undecodable)
    assert held.file(brief, **offered) == address
    assert held.body() == undecodable

    held.set_body(only_its_key)
    assert held.file(brief, **offered) == address
    assert sorted(lines_added(only_its_key, held.body())) == sorted([
        *(marker(tracker_jobs.PATH_MARKER_PREFIX, path) for path in PATHS),
        marker(tracker_jobs.SLUG_MARKER_PREFIX, brief["slug"]),
        *(marker(MARKED[part], brief[part]) for part in CLASSIFICATION)])


#: The write of an issue's text each tracker refuses, and what the fake says.
TEXT_WRITES = {
    "github": (conftest.TRACKER_FAIL_VARIABLE, conftest.LABEL_ADD_CALL,
               "the stub was told to fail at issue edit"),
    "gitlab": (conftest.GLAB_FAIL_VARIABLE, conftest.GLAB_ISSUE_EDIT,
               conftest.GLAB_TOLD_TO_REFUSE)}


@pytest.mark.parametrize("case", ["a-field-the-board-lacks-then-its-setting-emptied",
                                  "a-created-issue-gitlab-never-answered-then-a-scope-emptied"])
def test_a_filing_whose_text_cannot_be_finished_waits_naming_its_issue(case, tmp_path, harness):
    one, answer = left_waiting(case, tmp_path, harness)
    variable, call, said = TEXT_WRITES[WAITING[case].name]
    before = one.body()
    offered = {"attempts": 1, "last_error": answer.stderr.strip()}
    one.environment[variable] = call

    refused = one.sync(a_brief(), **offered)

    assert refused.returncode == command_transport.TRANSIENT_EXIT_CODE, refused
    assert said in refused.stderr, refused.stderr
    assert one.body() == before
    del one.environment[variable]
    assert one.file(a_brief(), **offered) == command_transport.item_made(refused.stdout)
    assert one.body() != before


# ===========================================================================
# An issue found on a first offer
# ===========================================================================

def held_back_words() -> str:
    """What the queue leaves on an entry it counted an attempt for and never
    offered, since something it waits on had not landed, in its own words."""
    nowhere = Path("xyzzy-no-such-directory")
    _, waits = outbox.blocker_references(
        nowhere, nowhere, nowhere,
        {outbox.WAITS_ON: [{"slug": "xyzzy-a-blocker", "entry": "xyzzy-its-key"}]})
    assert waits
    return waits


#: What an entry never offered to the tracker carries: as it was queued, and
#: once the queue has held it back.
NEVER_OFFERED = {"as-it-was-queued": lambda: {"attempts": 0},
                 "held-back-by-the-queue": lambda: {"attempts": 1,
                                                    "last_error": held_back_words()}}


@pytest.mark.parametrize("entry", sorted(NEVER_OFFERED))
@ON_EACH_TRACKER
def test_the_text_of_an_issue_found_on_a_first_offer_is_left_exactly_as_it_was(
        name, entry, tmp_path, harness):
    """The issue was filed while every part had a column, so its text holds
    none of them, and the entry is offered with none having one."""
    filed_on = a_tracker(name, tmp_path, harness, True)
    address = filed_on.file(a_brief())
    one = filed_on.configured(False)
    before = one.body()

    assert one.file(a_brief(), **NEVER_OFFERED[entry]()) == address
    assert one.body() == before

    # The control: the same entry once it has been offered finishes the text.
    assert one.file(a_brief(), attempts=1, last_error="xyzzy: what the tracker said") == address
    assert sorted(lines_added(before, one.body())) == \
        sorted(marker(MARKED[part], a_brief()[part]) for part in BUT_THE_KIND)


# ===========================================================================
# Through the queue itself
# ===========================================================================

@dataclass
class Queued:
    """A repository's queue, drained through the adapter `one` is configured
    to, against its fake."""

    target: Path
    queue: Path = field(init=False)

    def __post_init__(self):
        self.queue = outbox.queue_dir(self.target)

    def put(self, subject: str, **more) -> str:
        return outbox.enqueue(self.queue, a_brief(slug=subject),
                              {"kind": "xyzzy", "subject": subject}, **more)

    def sweep(self, one: Held) -> outbox.Summary:
        with one.environment_set():
            return outbox_sweep.sweep(self.target, one.config(), conftest.HARNESS_ROOT)

    def entry(self, key: str) -> dict:
        return json.loads(outbox.entry_path(self.queue, key).read_text(encoding="utf-8"))

    def landed_as(self, key: str) -> str:
        receipts = outbox.receipts_dir(self.target)
        return json.loads(outbox.entry_path(receipts, key).read_text(
            encoding="utf-8"))["reference"]


def test_a_waiting_entry_swept_again_once_its_setting_is_emptied_lands_whole(tmp_path, harness):
    """The queue hands the adapter the entry's own count of attempts, so the
    entry its first sweep left waiting is finished by its second."""
    one = a_tracker("github", tmp_path, harness, True)
    lacking_the_field(one)
    queued = Queued(producer.target_repository(tmp_path))
    key = queued.put("xyzzy-waits-on-the-board")

    queued.sweep(one)
    assert queued.entry(key)["attempts"] == 1
    assert marker_values(one.body(), MARKED[A_REQUIRED_PART]) == []

    emptied = the_setting("")(one)
    assert key in queued.sweep(emptied).landed_keys

    assert marker_values(one.body(), MARKED[A_REQUIRED_PART]) == \
        [str(filed_value(A_REQUIRED_PART))]
    landed = emptied.fetch(queued.landed_as(key))
    assert landed.fetched, landed.reason
    assert landed.brief == as_fetched(a_brief(slug="xyzzy-waits-on-the-board"))


def test_an_entry_the_queue_only_held_back_leaves_the_issue_it_finds_as_it_is(tmp_path, harness):
    """Its first sweep counts an attempt and asks the tracker nothing of it,
    because the brief it waits on has not landed; an issue carrying its key is
    then one filed already. That the queue's count was not read as an offer is
    what leaves the text alone: the control is the sweep above, where the same
    count follows an offer and the text is finished."""
    one = a_tracker("github", tmp_path, harness, False)
    queued = Queued(producer.target_repository(tmp_path))
    blocker = queued.put("xyzzy-the-blocker")
    key = queued.put("xyzzy-the-entry-waiting", waits_on=[
        {"slug": "xyzzy-the-blocker", "entry": blocker}])

    one.environment[conftest.TRACKER_FAIL_VARIABLE] = conftest.ISSUE_CREATE_CALL
    queued.sweep(one)
    del one.environment[conftest.TRACKER_FAIL_VARIABLE]
    assert queued.entry(key)["attempts"] == 1
    assert one.issues() == []
    text = f"xyzzy: filed already, and edited since\n\n{marker(tracker_jobs.KEY_MARKER_PREFIX, key)}"
    url = conftest.seed_tracker_issue(one.ledger, body=text)

    queued.sweep(one)

    assert queued.landed_as(key) == url
    assert one.body(0) == text
    assert queued.landed_as(blocker) != url
