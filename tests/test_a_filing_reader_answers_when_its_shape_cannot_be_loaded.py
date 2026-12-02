"""The readers filing depends on to learn what is already filed answer, rather
than raise, when one of the harness's own shapes cannot be loaded.

Filing asks two readers what is already filed: the filed query, which holds a
tracker's answer to the shape of what may be filed, and the queue's entry
read, which holds each local entry to the shape of an entry. Each loads that
shape from the harness's own schemas, and before this story a shape that
could not be loaded raised out of a path whose contract is to raise on
nothing. This module drives a broken copy of each shape — missing, not JSON,
and a directory where the file belongs — and holds what each reader says:

  * **the filed query** answers that nothing is known, naming the shape's
    file;
  * **the entry read** reports that it could not judge the entry, naming the
    file, in the words the outbox's own account of an unloadable shape uses
    and never as the entry being poisoned;
  * **the local index** reports that it was not read, naming the file, which
    costs the local tier and nothing else: an inspection over it still files;
  * **the l5-status listing** reports the queue and the receipt index each as
    not read, naming the file, and lists none of their entries as poisoned;
  * **the single-key read** says the entry could not be judged rather than
    that there is none, and **hand filing** then refuses with a status naming
    the file rather than filing over an entry that may really be pending,
    leaving that entry byte for byte as it was — in the queue, or, since
    story-251, held by a sweep that is filing it.

Each case is paired with the same reader over the same root with the shape
intact, which answers — so what changed the answer is the shape and nothing
else — and with the loud loader over the broken copy, which still raises: the
copy really is broken, and the loader every other path uses still stops on
it. The shapes broken are copies in a harness root this module builds, from
`tests/test_the_kinds_a_brief_is_filed_under_are_stated_once.py`'s builder;
no shipped file is touched.
"""
from __future__ import annotations

import pytest

import brief_filing
import filed_query
import outbox
import run_status
import schema_validator

import conftest
from test_filed_query import ASKED, answering
from test_inspection import (
    ALREADY_QUEUED,
    LANDED,
    MIRROR_WORKFLOW,
    PENDING,
    brief as a_finding,
    inspecting,
    planted,
    target_repository,
    writes,
)
from test_the_assist_agent_files_a_brief import (
    entries,
    filing,
    key_of,
    report_text as status_text,
)
from test_the_kinds_a_brief_is_filed_under_are_stated_once import (
    FIELD,
    INVENTED_NAMES,
    harness_declaring,
)

COMMAND_KEY = filed_query.COMMAND_KEY
ITEMS_SHAPE = filed_query.ITEMS_SCHEMA
ENTRY_SHAPE = outbox.ENTRY_SCHEMA

#: How the l5-status listing opens the line naming a file it judged poisoned.
POISONED_LINE = "  poisoned:"


def shape_file(root, name: str):
    """Where the loader reads shape `name` from under `root`."""
    return schema_validator.schemas_dir(root) / f"{name}.schema.json"


def broken(root, name: str, how: str):
    """Shape `name` in `root` broken the way `how` says. Returns its file."""
    path = shape_file(root, name)
    path.unlink()
    if how == "not JSON":
        path.write_text('{"title": "half written', encoding="utf-8")
    elif how == "a directory":
        path.mkdir()
    return path


#: Every way the harness's own shape can fail to load, each a copy broken in
#: a root this module built.
BROKEN_WAYS = pytest.mark.parametrize("how", ["missing", "not JSON",
                                              "a directory"])


def a_root(tmp_path):
    """A harness root carrying copies of the shipped shapes to break."""
    return harness_declaring(tmp_path, name="carries-shapes-to-break")


def a_brief(**overrides) -> dict:
    return a_finding(**{FIELD: INVENTED_NAMES[0], "workflow": MIRROR_WORKFLOW,
                        **overrides})


def still_raises(root, name: str) -> None:
    """The loud loader every other path uses still stops on the copy."""
    with pytest.raises((OSError, ValueError)):
        schema_validator.load_schema(name, root)


# ==========================================================================
# The filed query
# ==========================================================================


@BROKEN_WAYS
def test_the_filed_query_answers_nothing_known_naming_the_items_shape(
        how, tmp_path):
    root = a_root(tmp_path)
    command = conftest.fake_command(answering(tmp_path / "fake", {"key": "k", "title": "t"}))
    config = {COMMAND_KEY: command}

    intact = filed_query.query(ASKED, config, tmp_path, root)
    assert intact.answered is True, intact.reason
    assert [item.key for item in intact.items] == ["k"]

    path = broken(root, ITEMS_SHAPE, how)
    answer = filed_query.query(ASKED, config, tmp_path, root)
    assert answer.answered is False
    assert answer.items == ()
    assert str(path) in answer.reason, answer.reason
    still_raises(root, ITEMS_SHAPE)


# ==========================================================================
# The entry read, the local index and the single-key read
# ==========================================================================


def a_pending_entry(target) -> tuple:
    """One pending entry written through the queue's own writer: its key and
    its file."""
    queue = outbox.queue_dir(target)
    key = outbox.enqueue(queue, {"slug": "zzz-a-pending-brief"},
                         {"kind": "zzz-an-identity-this-module-wrote"})
    assert key, "the queue lost the entry this module meant to write"
    return key, outbox.entry_path(queue, key)


@BROKEN_WAYS
def test_the_entry_read_says_it_could_not_judge_the_entry_naming_the_shape(
        how, tmp_path):
    """One reason, naming the shape's file, which is exactly the outbox's
    own account of the shape — so a caller can tell it from a poisoned
    entry, whose reasons that account never gives."""
    root = a_root(tmp_path)
    key, path = a_pending_entry(tmp_path / "target")

    entry, problems = outbox.read_entry(path, root)
    assert problems == [], problems
    assert entry["key"] == key
    assert outbox.entry_shape_problem(root) == ""

    shape = broken(root, ENTRY_SHAPE, how)
    entry, problems = outbox.read_entry(path, root)
    assert entry is None
    assert len(problems) == 1, problems
    assert str(shape) in problems[0], problems
    assert problems == [outbox.entry_shape_problem(root)]
    still_raises(root, ENTRY_SHAPE)


@BROKEN_WAYS
def test_the_local_index_reports_that_it_was_not_read_naming_the_shape(
        how, tmp_path):
    root = a_root(tmp_path)
    target = tmp_path / "target"
    key, _ = a_pending_entry(target)

    intact = outbox.local_index(target, root)
    assert intact.read is True, intact.reason
    assert intact.queued == frozenset({key})

    shape = broken(root, ENTRY_SHAPE, how)
    index = outbox.local_index(target, root)
    assert index.read is False
    assert str(shape) in index.reason, index.reason
    assert index.queued == frozenset()


def the_line_above(listing: list[str], directory) -> str:
    """The line a listing prints above the `at` line naming `directory`."""
    at = f"  at {directory}"
    assert at in listing, listing
    return listing[listing.index(at) - 1]


@BROKEN_WAYS
def test_the_listing_reports_each_directory_unread_naming_the_shape(
        how, tmp_path):
    """The l5-status listing of the queue and the receipt index. With the
    shape intact the pending entry is counted pending and the landed one
    held; broken, each directory's line names the shape's file and no entry
    is listed as poisoned, since nothing about any of them was judged. The
    two are separate sections since story-229, so both are read, in the
    order the listing prints them."""
    root = a_root(tmp_path)
    target = target_repository(tmp_path, name="lists-its-outbox")
    planted(target, a_brief(slug="zzz-a-pending-brief"), PENDING)
    planted(target, a_brief(slug="zzz-a-landed-brief"), LANDED)
    queue, receipts = outbox.queue_dir(target), outbox.receipts_dir(target)
    assert outbox.entry_files(queue) and outbox.entry_files(receipts)

    intact = (run_status.format_queue(target, root)
              + run_status.format_receipts(target, root))
    assert "pending 1" in the_line_above(intact, queue), intact
    assert "1 held" in the_line_above(intact, receipts), intact
    assert not any(line.startswith(POISONED_LINE) for line in intact), intact

    shape = broken(root, ENTRY_SHAPE, how)
    listing = (run_status.format_queue(target, root)
               + run_status.format_receipts(target, root))
    assert str(shape) in the_line_above(listing, queue), listing
    assert str(shape) in the_line_above(listing, receipts), listing
    assert not any(line.startswith(POISONED_LINE) for line in listing), listing


def test_the_same_listing_names_a_file_it_judged_poisoned(tmp_path):
    """The control for the absence above: the same call, over the same root
    with the shape intact, lists a queue file that is not valid JSON under
    the poisoned line — so that line's absence is the listing declining to
    call an unjudged entry poisoned, not a listing that never prints it."""
    root = a_root(tmp_path)
    target = target_repository(tmp_path, name="holds-a-poisoned-file")
    planted(target, a_brief(slug="zzz-a-pending-brief"), PENDING)
    poisoned = outbox.queue_dir(target) / f"zzz-half-written{outbox.ENTRY_SUFFIX}"
    poisoned.write_text('{"key": "half a ', encoding="utf-8")

    listing = run_status.format_queue(target, root)
    assert f"{POISONED_LINE} {poisoned.name}" in listing, listing


@BROKEN_WAYS
def test_the_single_key_read_says_it_could_not_judge_an_entry_that_is_there(
        how, tmp_path):
    """Never that there is no entry, which would let a caller file over one
    that may really be pending. A key holding no entry is still answered as
    holding none: there is nothing there to judge."""
    root = a_root(tmp_path)
    target = tmp_path / "target"
    key, _ = a_pending_entry(target)
    absent = key_of(a_brief(slug="zzz-nothing-is-queued-under-this"))

    assert outbox.local_state(target, key, root) == PENDING
    assert outbox.local_state(target, absent, root) == ""

    broken(root, ENTRY_SHAPE, how)
    assert outbox.local_state(target, key, root) == outbox.UNJUDGED
    assert outbox.UNJUDGED not in (PENDING, outbox.LANDED, outbox.FAILED, "")
    assert outbox.local_state(target, absent, root) == ""


#: The ways of breaking a shape that leave the Inspector's prompt renderable.
#: The rendering injects the text of every shape the harness carries, so a
#: shape file that cannot be read as text stops it loudly — a stop outside
#: the two readers this module is about, which is where it is meant to stay.
PROMPT_STILL_RENDERS = pytest.mark.parametrize("how", ["missing", "not JSON"])


@PROMPT_STILL_RENDERS
def test_an_inspection_over_an_unread_index_loses_that_tier_and_still_files(
        how, tmp_path):
    """What not reading the index costs: the pending entry suppresses nothing
    and the finding is filed, and the report says the index was not read,
    naming the file. With the shape intact the same entry suppresses the same
    finding, which is the control."""
    root = a_root(tmp_path)
    finding = a_brief()

    intact_target = target_repository(tmp_path, name="index-read")
    planted(intact_target, finding, PENDING)
    intact = inspecting(tmp_path, target=intact_target, act=writes(finding),
                        harness=root)
    assert intact.report.local_index.read is True
    assert finding["slug"] in intact.detail(ALREADY_QUEUED)

    shape = broken(root, ENTRY_SHAPE, how)
    unread_target = target_repository(tmp_path, name="index-not-read")
    planted(unread_target, finding, PENDING)
    unread = inspecting(tmp_path, target=unread_target, act=writes(finding),
                        harness=root)
    assert unread.report.local_index.read is False
    assert str(shape) in unread.report.local_index.reason
    assert unread.filed_slugs == [finding["slug"]], unread.report.dropped


# ==========================================================================
# Hand filing
# ==========================================================================


@BROKEN_WAYS
def test_hand_filing_refuses_rather_than_file_over_an_entry_it_cannot_judge(
        how, tmp_path):
    """A status naming the shape's file, nothing filed and the entry it could
    not judge left exactly as it was. With the shape intact the same second
    filing is reported as already queued, which is the control."""
    root = a_root(tmp_path)
    target = target_repository(tmp_path, name="holds-a-pending-brief")
    brief = a_brief()
    assert filing(brief, target, root).outcome == brief_filing.FILED
    assert filing(brief, target, root).outcome == brief_filing.ALREADY_QUEUED
    path = outbox.entry_path(outbox.queue_dir(target), key_of(brief))
    before = path.read_text(encoding="utf-8")

    shape = broken(root, ENTRY_SHAPE, how)
    outcome = filing(brief, target, root)

    assert outcome.outcome == brief_filing.QUEUE_UNJUDGED, outcome
    assert not outcome.filed
    assert str(shape) in outcome.detail, outcome.detail
    assert str(shape) in status_text(outcome)
    assert path.read_text(encoding="utf-8") == before
    assert [entry["key"] for entry in entries(target)] == [key_of(brief)]


@BROKEN_WAYS
def test_hand_filing_refuses_rather_than_file_over_an_entry_a_sweep_holds(
        how, tmp_path):
    """Since story-251 the single-key read looks where a sweep holds an entry
    it is filing too, so an entry there it cannot judge refuses the filing as
    one in the queue does, and is left as it was. With the shape intact the
    same second filing is reported as already queued, which is the control."""
    root = a_root(tmp_path)
    target = target_repository(tmp_path, name="a-sweep-holds-a-brief")
    brief = a_brief()
    assert filing(brief, target, root).outcome == brief_filing.FILED
    queue = outbox.queue_dir(target)
    assert outbox.claim_entry(queue, key_of(brief)).held
    path = outbox.entry_path(outbox.in_flight_beside(queue), key_of(brief))
    before = path.read_text(encoding="utf-8")
    assert filing(brief, target, root).outcome == brief_filing.ALREADY_QUEUED

    shape = broken(root, ENTRY_SHAPE, how)
    outcome = filing(brief, target, root)

    assert outcome.outcome == brief_filing.QUEUE_UNJUDGED, outcome
    assert not outcome.filed
    assert str(shape) in outcome.detail, outcome.detail
    assert path.read_text(encoding="utf-8") == before
    assert entries(target) == []


@BROKEN_WAYS
def test_hand_filing_files_a_brief_whose_key_holds_no_entry_to_judge(
        how, tmp_path):
    """The refusal above is about the entry it could not judge, not about
    the shape alone: a brief nothing is queued under has nothing to file
    over, and is filed."""
    root = a_root(tmp_path)
    target = target_repository(tmp_path, name="holds-nothing")
    broken(root, ENTRY_SHAPE, how)

    outcome = filing(a_brief(), target, root)
    assert outcome.outcome == brief_filing.FILED, outcome
    assert [entry["key"] for entry in entries(target)] == [key_of(a_brief())]
