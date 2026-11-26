"""Independent validation for story-277 (#557): a finding whose recorded
decision could not be read is counted apart, the same way, on the completion
line and in every accounting event, whatever has since written over its
decisions record.

When a run finishes it writes a line counting the problems found in its own
work that go to the backlog, and how many of those a check chose to leave
unfixed; each check writes a line like it when it decides. What each check
decided is kept in a decisions file for every attempt. When that file, or one
entry of it, is damaged, nothing can tell what was decided about the problems
it covered, so they are filed saying their decision could not be read and the
lines count them apart from the ones a check chose to leave. That used to hold
only while the damage was still in the file: once a later check, the record of
the fixes a run started or the record of the repairs it undid wrote the file
over, the completion line counted the same problems as ones a check chose to
leave, while their briefs still said no decision about them could be read. And
the step that undoes a repair wrote no line at all, so on any run where a
repair was undone the completion line disagreed with the latest check's line.

This module drives each of those rewrites beside the same record or run
without the damage, and reads back the completion line and every accounting
event through the readers and drivers the sibling modules already use. It
holds the story's criteria:

  * **a damaged entry** — the routed finding it cost is counted in the
    completion line's clause for such findings and not among those the
    verdict left, whether the damage is still in the record or a later
    verdict, the record of started fixes or the record of undone repairs has
    written over it since;
  * **an unreadable record** — the routed findings left because it could not
    be read are counted in the completion line's clause for them, whether it
    still cannot be read or a later verdict kept it aside and recorded that
    ground itself;
  * **every accounting event** — the first verdict's and every amendment's
    count the findings left on either ground apart, each ground in a clause
    of its own said only where there is such a finding and in the completion
    line's words, and the first verdict's counts none of them among those
    declined with a reason;
  * **the record's own counts** — of the left findings declined with a
    reason and without one, count only those a verdict left, agreeing with
    the first verdict's breakdown of the same record;
  * **the record of undone repairs** — says the amendment it makes, naming
    each finding it moved with the coordinator's ground and the counts the
    record then holds, and a call moving nothing writes and says nothing;
  * **a later decline by name** — of a finding left on either ground is
    named in that verdict's amendment as now left by the verdict;
  * **the completion line agrees with the latest accounting event** — on a
    run whose damaged record a later verdict wrote over, on one whose
    unreadable record a later verdict kept aside, on one in which the
    coordinator undid a repair, and on the same runs with neither;
  * **a reason repeating a ground's words** — is a verdict's reason, counted
    among the findings the verdict left on the completion line and in the
    accounting event alike;
  * **what a brief, the report and the judgement log say** — of a finding
    left on either ground is the same once its record has been written over;
  * **a run meeting none of it** — writes its accounting events and its
    completion line word for word as before.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "the completion line counts nothing apart" for the readable record or
    run beside the damaged or unreadable one, whose line the same reading
    finds the clause in;
  * "no accounting event carries a ground's clause" for the readable twin of
    each case beside the case itself, whose latest event the same reading
    finds it in;
  * "a call that moves nothing writes nothing" beside the call before it,
    which the same count of events and the same bytes find writing;
  * "no amendment names the finding" for a decline by name of a finding a
    verdict left beside the same decline of one left on a ground, which the
    same filter finds named;
  * "a run undoing no repair says no amendment" beside the run that undid
    one, whose amendment the same pattern finds;
  * "a decline repeating a ground's words is counted on no ground" beside the
    same finding really left on that ground, which the same readings count
    apart.

Every ground, every value of the mark saying which ground a finding was left
on, and every clause word is read off `story_inspection`, which declares them;
every record name off the function that writes it; and every stage name off
the workflows the borrowed drivers build. Nothing here reaches a model and
nothing here sleeps.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable, NamedTuple

import pytest

import story_inspection

import test_a_damaged_decisions_entry_costs_only_the_finding_it_was_about as damaged
import test_a_decisions_record_is_never_half_written_and_an_unreadable_one_is_said as decisions
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost as costs
import test_inspection_findings_reach_the_story as inspected
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision import (  # noqa: F401 - fixtures used by name
    stood,
    undone,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)


# --------------------------------------------------------------------------
# The names, read off the module that declares them
# --------------------------------------------------------------------------


STORY_ID = inspected.STORY_ID
ARTIFACT = costs.ARTIFACT
FIRST = costs.FIRST
DECISIONS_RECORD = costs.DECISIONS_RECORD

ACCOUNTING_EVENT = story_inspection.ACCOUNTING_EVENT
FILED_EVENT = story_inspection.FILED_EVENT

#: The two values of the mark a left entry carries when its finding was left
#: because what the verifications decided about it could not be read: the
#: attempt's whole decisions record not reading, and an entry of it damaged.
RECORD_UNREADABLE = story_inspection.RECORD_UNREADABLE
ENTRY_DAMAGED = story_inspection.ENTRY_DAMAGED

#: Each value of the mark with the ground an entry so marked records as its
#: reason, and with the words each line counts that ground's findings in.
GROUNDS = story_inspection.UNREAD_DECISION_GROUNDS
CLAUSES = story_inspection.GROUND_CLAUSES
MARKS = tuple(GROUNDS)

#: What a line counting no finding on either ground says of each.
NONE_APART = {mark: 0 for mark in MARKS}

#: The words an amendment names a later decline by, read off the one table
#: the event is worded from, as the every-path module reads them.
DECLINED_CAUSE = every_path.DECLINED_CAUSE

#: The record's lists of routed slugs acted on and left, and of the checking
#: stage's own findings left and acted on, as the damaged-entry module names
#: them; and the record's own counts of the left findings declined with a
#: reason and without one, as the record's writer names them.
ACTED_LIST, LEFT_LIST = damaged.ACTED_LIST, damaged.LEFT_LIST
OWN_LEFT_LIST, OWN_ACTED_ON = damaged.OWN_LEFT_LIST, damaged.OWN_ACTED_ON
WITH_REASON, WITHOUT_REASON = "declined_with_reason", "declined_without_reason"


# --------------------------------------------------------------------------
# The findings and the verdicts — the sibling modules'
# --------------------------------------------------------------------------


verdict = fixed.verdict
correction_of = fixed.correction_of

FOUND, OTHER_FOUND = fixed.FOUND, fixed.OTHER_FOUND
SLUG, OTHER_SLUG = fixed.SLUG, fixed.OTHER_SLUG
ROUTED = [FOUND, OTHER_FOUND]
DECLINE_REASON = fixed.DECLINE_REASON
LATER_REASON = every_path.LATER_REASON
GROUND = fixed.GROUND

#: The first verdict of the single calls corrects `FOUND` and declines
#: `OTHER_FOUND` with a reason; a later one declines `FOUND` by name with a
#: reason, moving it to the findings left. Both are the cost module's.
SPLITTING = costs.SPLITTING
MOVING = costs.MOVING

#: A later verdict asking again for the correction of `FOUND`, which moves it
#: back from the findings left to those acted on.
CORRECTING = verdict(correct=[correction_of(FOUND)])

#: A later verdict declining `OTHER_FOUND` by name with words of its own, and
#: dropping nothing.
DECLINING_OTHER = verdict(decline=[{"slug": OTHER_SLUG, "reason": LATER_REASON}])

#: The writers the damaged-entry module's amendments name, by the names it
#: gives them, and the case in which nothing has written over the damage.
LATER_VERDICT = "a later verdict's accounting"
UNDONE_REPAIRS = "the record of undone repairs"
STILL_THERE = "nothing has written over it"
SINCE = [STILL_THERE, *damaged.AMENDMENTS]


# --------------------------------------------------------------------------
# The run directories the single calls build
# --------------------------------------------------------------------------


def split(tmp_path: Path, name: str) -> Path:
    """A run directory routing `ROUTED`, its first verdict `SPLITTING`
    accounted and the correction it asks for started: `FOUND` acted on and
    `OTHER_FOUND` left by the verdict with a reason."""
    run_dir = fixed.accounting_dir(tmp_path, name, *ROUTED)
    damaged.split_and_started(run_dir)
    return run_dir


def damage_other(run_dir: Path) -> None:
    """The left entry about `OTHER_FOUND` replaced by a value the record's
    list refuses, as the damaged-entry module damages one, so the reading
    leaves it out and records that finding as left on the damaged entry's
    ground."""
    damaged.rewritten(run_dir / DECISIONS_RECORD,
                      damaged.entry_replaced(damaged.DECLINED_LIST, OTHER_SLUG))
    assert damaged.read(run_dir).left_out


def make_unreadable(run_dir: Path) -> None:
    """The decisions record written over with text that does not parse."""
    (run_dir / DECISIONS_RECORD).write_text(
        decisions.UNREADABLE["text that does not parse"], encoding="utf-8")
    assert damaged.read(run_dir).unreadable


def through(tmp_path: Path, name: str, since: str, *, damage: bool) -> Path:
    """A run directory routing `ROUTED` and prepared for the writer `since`
    names as the damaged-entry module prepares it, the entry about
    `OTHER_FOUND` then damaged where `damage` says so, and that writer's call
    then made — or, for `STILL_THERE`, the split and its started correction
    alone, with nothing written after the damage."""
    run_dir = fixed.accounting_dir(tmp_path, name, *ROUTED)
    if since == STILL_THERE:
        damaged.split_and_started(run_dir)
    else:
        damaged.AMENDMENTS[since].prepare(run_dir)
    if damage:
        damage_other(run_dir)
    if since != STILL_THERE:
        damaged.AMENDMENTS[since].write(run_dir)
    return run_dir


def unread_then(tmp_path: Path, name: str, spoiled: bool, *later) -> Path:
    """The run directory `split` builds, its decisions record made unreadable
    where `spoiled` says so, then each verdict of `later` accounted and the
    correction it asks for started. A first such verdict over the unreadable
    record keeps it aside and is accounted as the attempt's first."""
    run_dir = split(tmp_path, name)
    if spoiled:
        make_unreadable(run_dir)
    for one in later:
        fixed.account(run_dir, one)
        if one.get("correctable_findings"):
            costs.started(run_dir, one)
    if spoiled and later:
        assert decisions.files_set_aside(run_dir) == [decisions.kept_aside(run_dir)]
    return run_dir


# --------------------------------------------------------------------------
# Reading the lines back
# --------------------------------------------------------------------------


class Said(NamedTuple):
    """What one line says of an attempt's routed findings: the attempt, how
    many the verdict acted on — None on the completion line, which does not
    say — how many it left, how many it counts on each ground keyed by the
    mark, and the line itself."""

    attempt: int
    acted: int | None
    left: int
    apart: dict
    message: str


#: The amendment event's opening and its account of what the record then
#: holds, and the first verdict's breakdown of the findings it left — the
#: prose a developer reads, read back as written. `AMENDED`'s groups are the
#: attempt, then the counts acted on and left, as `every_path.SPLIT`'s are.
AMENDED = re.compile(r"amended after attempt (\d+) was accounted; .*; now "
                     r"(\d+) acted on by the verdict, (\d+) left by it")
DECLINED_SPLIT = re.compile(r"of which (\d+) declined with a reason and (\d+) "
                            r"declined without one")
OWN_NOW = re.compile(r"and of the checking stage's own (\d+) acted on and "
                     r"(\d+) left")


def ground_counts(message: str) -> dict:
    """How many findings `message` counts on each ground, keyed by the mark:
    the number opening the clause worded as `CLAUSES` words that ground, or 0
    where the line carries no such clause. A line saying one ground's clause
    twice says nothing a reader can count by."""
    counts: dict = {}
    for mark in MARKS:
        found = re.findall(rf"; (\d+) {re.escape(CLAUSES[mark])}", message)
        assert len(found) <= 1, message
        counts[mark] = int(found[0]) if found else 0
    return counts


def said_by(message: str) -> Said | None:
    """What an accounting event says, whether it is a first verdict's split
    or an amendment; None for a line that is neither."""
    found = every_path.SPLIT.search(message) or AMENDED.search(message)
    if found is None:
        return None
    return Said(int(found[1]), int(found[2]), int(found[3]),
                ground_counts(message), message)


def latest_by_attempt(events) -> dict[int, Said]:
    """What the latest accounting event of each attempt says, by attempt —
    read beside `every_path.left_by_each_verdict`, which reads the first."""
    latest: dict[int, Said] = {}
    for event in events:
        said = said_by(event["message"])
        if said is not None:
            latest[said.attempt] = said
    return latest


def completion_said(message: str) -> Said:
    found = every_path.COMPLETION.search(message)
    assert found, message
    return Said(int(found[3]), None, int(found[2]), ground_counts(message),
                message)


def accounting_events_in(run_dir: Path) -> list[dict]:
    """The accounting events of a run directory a single call wrote into,
    read off the same history `inspected.accounting_events` reads a run's."""
    return [one for one in decisions.history(run_dir)
            if one["event"] == ACCOUNTING_EVENT]


def completion_in(run_dir: Path) -> Said:
    [filing] = [one for one in decisions.history(run_dir)
                if one["event"] == FILED_EVENT]
    return completion_said(filing["message"])


def completion_of(run) -> Said:
    """What a whole run's completion line says, read by the every-path
    module's reader."""
    message, _attempt, _left = every_path.completion_line(run)
    return completion_said(message)


def completed(tmp_path: Path, run_dir: Path) -> Said:
    """The filing at completion made over `run_dir`, answering what its
    completion line says."""
    costs.file_at_completion(run_dir, costs.completion_place(
        tmp_path, f"{run_dir.name}-filing"))
    return completion_in(run_dir)


def naming_with_a_decline(events, key: str) -> list[str]:
    """Each event naming `key` together with the words an amendment names a
    later decline by — `every_path.moves_naming`, over events already read."""
    return [one["message"] for one in events
            if key in one["message"] and DECLINED_CAUSE in one["message"]]


# --------------------------------------------------------------------------
# At completion: each ground counted apart, whatever wrote the record over
# --------------------------------------------------------------------------


@pytest.mark.parametrize("since", SINCE)
def test_a_finding_a_damaged_entry_cost_is_counted_apart_at_completion_whatever_has_written_over_its_record(
        tmp_path, since):
    """The split run directory with the left entry about `OTHER_FOUND`
    damaged, and then — or not — written over by a later verdict, the record
    of started fixes or the record of undone repairs.

    Where a writer went over the damage the record then reads with nothing
    left out, and where none did the damage is still there. Either way the
    completion line counts that one finding in the clause for routed
    findings whose recorded decision could not be read, and counts one fewer
    left by the verdict than the same directory without the damage.

    The control for "counts nothing apart" is that same directory without the
    damage, which the same reading finds counting `OTHER_FOUND` among the
    findings the verdict left and no clause for either ground.
    """
    whole = completed(tmp_path, through(tmp_path, "whole", since, damage=False))
    run_dir = through(tmp_path, "damaged", since, damage=True)
    assert (damaged.read(run_dir).left_out == ()) == (since != STILL_THERE)

    said = completed(tmp_path, run_dir)
    assert said.apart == {**NONE_APART, ENTRY_DAMAGED: 1}
    assert said.left == whole.left - 1
    assert whole.apart == NONE_APART


#: What is done once the record of the first verdict's split cannot be read,
#: with the routed findings each case then leaves on that ground and those it
#: leaves by a verdict: nothing, so every routed finding is left on the
#: ground; or a later verdict declining `FOUND` by name, which keeps the
#: record aside and is accounted as the attempt's first, leaving
#: `OTHER_FOUND`, which it says nothing about, on the ground.
AFTER_UNREADABLE = {
    "the record still cannot be read": ((), ROUTED, []),
    "a later verdict kept it aside": ((MOVING,), [OTHER_FOUND], [FOUND]),
}


@pytest.mark.parametrize("case", list(AFTER_UNREADABLE))
def test_a_finding_left_because_its_record_could_not_be_read_is_counted_apart_at_completion_whether_or_not_a_later_verdict_kept_it_aside(
        tmp_path, case):
    """The split run directory whose decisions record is then made
    unreadable, and then — or not — met by a later verdict, which keeps it
    aside and records the unreadable record's ground itself.

    The record still cannot be read, or reads again and was kept aside. The
    completion line counts each routed finding left on that ground in the
    clause for findings routed to an attempt whose record could not be read,
    and counts among the findings the verdict left only those a verdict
    left.

    The control for "counts nothing apart" is the same directory with the
    record readable, which the same reading finds counting no clause for
    either ground and more findings left by the verdict.
    """
    later, on_ground, by_verdict = AFTER_UNREADABLE[case]
    run_dir = unread_then(tmp_path, "unreadable", True, *later)
    assert damaged.read(run_dir).unreadable == (not later)

    said = completed(tmp_path, run_dir)
    assert said.apart == {**NONE_APART, RECORD_UNREADABLE: len(on_ground)}
    assert said.left == len(by_verdict)

    whole = completed(tmp_path, unread_then(tmp_path, "readable", False, *later))
    assert whole.apart == NONE_APART
    assert whole.left > said.left


# --------------------------------------------------------------------------
# Every accounting event counts each ground apart, in the line's words
# --------------------------------------------------------------------------


class EventCase(NamedTuple):
    """A run directory whose latest accounting event has a finding left on a
    ground to count: how it is built — spoiled, or as its readable twin — and
    what that event then counts on each ground and among the findings the
    verdict left."""

    build: Callable[[Path, str, bool], Path]
    apart: dict
    left: int


EVENT_CASES = {
    "the first verdict after an unreadable record was kept aside": EventCase(
        lambda tmp_path, name, spoiled: unread_then(
            tmp_path, name, spoiled, MOVING),
        {RECORD_UNREADABLE: 1}, 1),
    "a later verdict's amendment after an unreadable record was kept aside":
        EventCase(lambda tmp_path, name, spoiled: unread_then(
            tmp_path, name, spoiled, MOVING, CORRECTING),
            {RECORD_UNREADABLE: 1}, 0),
    "a later verdict's amendment over a damaged record": EventCase(
        lambda tmp_path, name, spoiled: through(
            tmp_path, name, LATER_VERDICT, damage=spoiled),
        {ENTRY_DAMAGED: 1}, 1),
    "the undone repairs' amendment over a damaged record": EventCase(
        lambda tmp_path, name, spoiled: through(
            tmp_path, name, UNDONE_REPAIRS, damage=spoiled),
        {ENTRY_DAMAGED: 1}, 1),
}


@pytest.mark.parametrize("case", list(EVENT_CASES))
def test_every_accounting_event_counts_each_ground_apart_in_the_completion_lines_words_and_only_where_there_is_one(
        tmp_path, case):
    """Each run directory whose latest accounting event is written with a
    finding left on a ground in the record: the first verdict accounted after
    keeping an unreadable record aside, a later verdict's amendment after
    that, and a later verdict's amendment and the undone repairs' amendment
    over a record holding a damaged entry.

    The latest event counts the finding on its ground, in a clause worded as
    the completion line words it, and counts among the findings the verdict
    left only those a verdict left. Every first verdict's breakdown of what
    it left into those declined with a reason and without one adds up to what
    it says the verdict left, so it counts no finding on a ground among those
    declined with a reason. The completion line then made counts each ground
    as that event does, in the same words.

    The control for "a ground's clause is said only where there is such a
    finding" is the readable twin of each directory, every accounting event
    and the completion line of which carry no clause for either ground, read
    by the same reading that finds one in the case itself.
    """
    built = EVENT_CASES[case]
    run_dir = built.build(tmp_path, "spoiled", True)
    events = accounting_events_in(run_dir)
    latest = latest_by_attempt(events)[FIRST]
    assert latest.apart == {**NONE_APART, **built.apart}
    assert latest.left == built.left
    for event in events:
        first = every_path.SPLIT.search(event["message"])
        if first:
            breakdown = DECLINED_SPLIT.search(event["message"])
            assert int(breakdown[1]) + int(breakdown[2]) == int(first[3]), \
                event["message"]
    said = completed(tmp_path, run_dir)
    assert said.apart == latest.apart
    for mark, count in built.apart.items():
        clause = f"; {count} {CLAUSES[mark]}"
        assert clause in latest.message and clause in said.message

    twin = built.build(tmp_path, "whole", False)
    for event in accounting_events_in(twin):
        assert ground_counts(event["message"]) == NONE_APART, event["message"]
    assert completed(tmp_path, twin).apart == NONE_APART


# --------------------------------------------------------------------------
# The record's own counts of declined findings
# --------------------------------------------------------------------------


def test_the_records_counts_of_declined_findings_agree_with_the_first_verdicts_breakdown_of_the_same_record(
        tmp_path):
    """The split run directory whose decisions record is made unreadable and
    then met by `MOVING`, accounted as the attempt's first: `FOUND`, which it
    declines with a reason, is left by the verdict, and `OTHER_FOUND`, which
    it says nothing about, is left on the unreadable record's ground.

    The record counts one left finding declined with a reason — `FOUND` —
    and none declined without one, though it holds a left entry carrying a
    reason for both; and the accounting event that verdict wrote breaks what
    it left down into the same two counts.
    """
    run_dir = unread_then(tmp_path, "kept-aside", True, MOVING)
    record = damaged.read(run_dir).record
    assert sorted(record[LEFT_LIST]) == damaged.slugs(*ROUTED)
    assert (record[WITH_REASON], record[WITHOUT_REASON]) == (1, 0)
    first = latest_by_attempt(accounting_events_in(run_dir))[FIRST]
    assert every_path.SPLIT.search(first.message)
    breakdown = DECLINED_SPLIT.search(first.message)
    assert (int(breakdown[1]), int(breakdown[2])) == \
        (record[WITH_REASON], record[WITHOUT_REASON])


@pytest.mark.parametrize("since", list(damaged.AMENDMENTS))
def test_the_records_counts_of_declined_findings_leave_out_a_finding_a_damaged_entry_cost_whatever_wrote_the_record(
        tmp_path, since):
    """The split run directory with the left entry about `OTHER_FOUND`
    damaged, then written over by a later verdict, the record of started
    fixes or the record of undone repairs — each of which leaves every other
    left finding with a reason.

    The record it writes counts every left finding but `OTHER_FOUND` as
    declined with a reason, and none as declined without one: `OTHER_FOUND`,
    left on the damaged entry's ground, is counted in neither.

    The control is the same directory without the damage, whose record counts
    every left finding, `OTHER_FOUND` among them, as declined with a reason.
    """
    record = damaged.read(through(tmp_path, "damaged", since, damage=True)).record
    assert OTHER_SLUG in record[LEFT_LIST]
    assert (record[WITH_REASON], record[WITHOUT_REASON]) == \
        (len(record[LEFT_LIST]) - 1, 0)

    whole = damaged.read(through(tmp_path, "whole", since, damage=False)).record
    assert OTHER_SLUG in whole[LEFT_LIST]
    assert (whole[WITH_REASON], whole[WITHOUT_REASON]) == \
        (len(whole[LEFT_LIST]), 0)


# --------------------------------------------------------------------------
# The record of undone repairs says its amendment
# --------------------------------------------------------------------------


#: The coordinator's ground for undoing the repair of the checking stage's
#: own finding: input this module supplies, told apart from the routed one's.
OWN_GROUND = "MARKER-UNDONE-OWN the repair of its own finding touched older code"


def test_the_record_of_undone_repairs_says_its_amendment_naming_each_finding_it_moved_and_says_nothing_where_nothing_moved(
        tmp_path):
    """The damaged-entry module's record — one routed finding acted on, three
    left, and of the checking stage's own one acted on and one left — and the
    record of undone repairs called for the routed finding and the checking
    stage's own finding acted on.

    It writes exactly one event, an accounting event of the amendment kind
    for that attempt, naming each finding it moved with the ground the
    coordinator gave for it, and saying what the record then holds: none
    acted on by the verdict and every routed finding left, and of the
    checking stage's own none acted on and both left — the counts the record
    itself holds — with the routed and acted-on counts as its fields say
    them. The same call made again, and a call naming a finding that is not
    acted on, write no event and leave the record byte for byte.

    The control for "writes nothing" is the first call, which the same count
    of events finds writing one and the same bytes find rewriting the record.
    """
    directory = tmp_path / "records"
    path = damaged.recorded(directory)
    before = path.read_bytes()
    logged = len(decisions.history(directory))
    moved = {damaged.ACTED["slug"]: GROUND, damaged.OWN_ACTED_KEY: OWN_GROUND}

    story_inspection.record_undone_repairs(directory, artifact=ARTIFACT,
                                           attempt=FIRST, undone=moved)
    [event] = decisions.history(directory)[logged:]
    assert path.read_bytes() != before
    assert event["event"] == ACCOUNTING_EVENT
    record = damaged.read(directory).record
    said = said_by(event["message"])
    assert AMENDED.search(event["message"])
    assert (said.attempt, said.acted, said.left) == (
        FIRST, len(record[ACTED_LIST]), len(record[LEFT_LIST]))
    assert (said.acted, said.left) == (0, len(damaged.ROUTED))
    own = OWN_NOW.search(event["message"])
    assert (int(own[1]), int(own[2])) == (
        len(record.get(OWN_ACTED_ON) or ()), len(record[OWN_LEFT_LIST]))
    assert (event["routed"], event["acted_on"]) == (len(damaged.ROUTED), 0)
    for key, ground in moved.items():
        assert f"{key}: {ground}" in event["message"], key

    for idle in (moved, {damaged.DECLINED["slug"]: GROUND}):
        written = path.read_bytes()
        logged = len(decisions.history(directory))
        story_inspection.record_undone_repairs(directory, artifact=ARTIFACT,
                                               attempt=FIRST, undone=idle)
        assert len(decisions.history(directory)) == logged
        assert path.read_bytes() == written


# --------------------------------------------------------------------------
# A later decline by name of a finding left on either ground is named
# --------------------------------------------------------------------------


#: How `OTHER_FOUND` comes to be left on each ground before a later verdict
#: declines it by name: its entry damaged after the split, or the record
#: made unreadable and kept aside by `MOVING`, which says nothing about it —
#: each built spoiled, or as its readable twin, in which a verdict left it.
LEFT_ON = {
    ENTRY_DAMAGED: lambda tmp_path, name, spoiled: through(
        tmp_path, name, STILL_THERE, damage=spoiled),
    RECORD_UNREADABLE: lambda tmp_path, name, spoiled: unread_then(
        tmp_path, name, spoiled, MOVING),
}


@pytest.mark.parametrize("mark", MARKS)
def test_a_later_verdict_declining_by_name_a_finding_left_on_either_ground_names_it_in_its_amendment(
        tmp_path, mark):
    """`OTHER_FOUND` left on each ground, and a later verdict declining it by
    name with words of its own, dropping nothing.

    That verdict writes one accounting event, an amendment naming the finding
    with the decline's cause and words, and saying what the record then
    holds: every routed finding left now left by the verdict, and no clause
    for either ground. The completion line then made counts what that event
    counts.

    The control for "no amendment names the finding" is the readable twin, in
    which a verdict left `OTHER_FOUND` with a reason: the same decline names
    it in no event the same filter reads.
    """
    run_dir = LEFT_ON[mark](tmp_path, "unread", True)
    logged = len(accounting_events_in(run_dir))
    fixed.account(run_dir, DECLINING_OTHER)
    new = accounting_events_in(run_dir)[logged:]
    [amendment] = naming_with_a_decline(new, OTHER_SLUG)
    assert [one["message"] for one in new] == [amendment]
    assert LATER_REASON in amendment
    record = damaged.read(run_dir).record
    said = said_by(amendment)
    assert AMENDED.search(amendment)
    assert (said.acted, said.left, said.apart) == (
        len(record[ACTED_LIST]), len(record[LEFT_LIST]), NONE_APART)
    line = completed(tmp_path, run_dir)
    assert (line.left, line.apart) == (said.left, said.apart)

    twin = LEFT_ON[mark](tmp_path, "whole", False)
    logged = len(accounting_events_in(twin))
    fixed.account(twin, DECLINING_OTHER)
    assert naming_with_a_decline(accounting_events_in(twin)[logged:],
                                 OTHER_SLUG) == []


# --------------------------------------------------------------------------
# The completion line agrees with the attempt's latest accounting event
# --------------------------------------------------------------------------


#: The whole run whose decisions record is damaged between its verdicts: the
#: first corrects one routed finding and declines the other with a reason,
#: routing a correction pass; the verification that pass returns to declines
#: by name the finding the first corrected, moving it to the findings left.
#: Damaged after the first verdict is accounted, the record is written over
#: by the record of started fixes and then by that later verdict.
BETWEEN = [decisions.CORRECTED, decisions.DECLINED]
BETWEEN_VERDICTS = [
    verdict(correct=[correction_of(decisions.CORRECTED)],
            decline=[{"slug": decisions.DECLINED["slug"],
                      "reason": DECLINE_REASON}]),
    verdict(decline=[{"slug": decisions.CORRECTED["slug"],
                      "reason": LATER_REASON}]),
]


def entry_damaged(slug: str) -> Callable[[bytes], bytes]:
    """What is done to a decisions record's bytes: its left entry about
    `slug` replaced as `damage_other` replaces one."""
    change = damaged.entry_replaced(damaged.DECLINED_LIST, slug)

    def transform(written: bytes) -> bytes:
        record = json.loads(written)
        change(record)
        return (json.dumps(record, indent=2) + "\n").encode("utf-8")
    return transform


def damaged_between_verdicts(tmp_path: Path, monkeypatch, spoiled: bool):
    """The whole run above, its record damaged after the first verdict where
    `spoiled` says so — the written-over note then said and the record
    reading at the end with nothing left out — and readable otherwise."""
    if not spoiled:
        return decisions.whole_run(tmp_path, "readable-between", BETWEEN,
                                   BETWEEN_VERDICTS)
    with costs.damaged_after_the_last_verdict(
            monkeypatch, 1, (costs.at(DECISIONS_RECORD),
                             entry_damaged(decisions.DECLINED["slug"]))) as made:
        run = decisions.whole_run(tmp_path, "damaged-between", BETWEEN,
                                  BETWEEN_VERDICTS)
    assert len(made) == len(BETWEEN_VERDICTS)
    assert costs.lines_naming(run.messages, DECISIONS_RECORD,
                              decisions.DECLINED["slug"])
    assert damaged.read(run.run_dir).left_out == ()
    return run


def kept_aside_in_a_run(tmp_path: Path, monkeypatch, spoiled: bool):
    """The decisions module's run whose later verdict declines one routed
    finding by name and says nothing of the other, its record made unreadable
    before that verdict is accounted where `spoiled` says so — so that
    verdict keeps it aside and is accounted as the attempt's first — and
    readable otherwise."""
    if not spoiled:
        return decisions.whole_run(tmp_path, "readable-aside", BETWEEN,
                                   decisions.AMENDING)
    run = decisions.whole_run(
        tmp_path, "kept-aside", BETWEEN, decisions.AMENDING,
        runner_type=decisions.damaging_at(
            len(decisions.AMENDING),
            decisions.UNREADABLE["text that does not parse"]))
    assert decisions.files_set_aside(run.run_dir) == [
        decisions.kept_aside(run.run_dir)]
    return run


#: Each whole run, with what its completion line counts on each ground when
#: it is spoiled.
WHOLE_RUNS = {
    "a later verdict wrote over its damaged record": (
        damaged_between_verdicts, {ENTRY_DAMAGED: 1}),
    "a later verdict kept its unreadable record aside": (
        kept_aside_in_a_run, {RECORD_UNREADABLE: 1}),
}


@pytest.mark.parametrize("case", list(WHOLE_RUNS))
def test_the_completion_line_counts_what_the_final_attempts_latest_accounting_event_counts(
        tmp_path, monkeypatch, case):
    """A whole run whose decisions record was damaged, or made unreadable,
    before its final attempt's latest accounting event was written, and a
    later verdict then wrote over it or kept it aside — beside the same run
    with neither.

    In both runs the completion line's number left by the verdict and its
    count on each ground are the latest accounting event's; in the spoiled
    run the finding the damage or the unreadable record cost is counted on
    its ground on both.

    The control for "the readable run counts nothing apart" is the spoiled
    run, whose line and event the same reading finds counting the ground.
    """
    build, apart = WHOLE_RUNS[case]
    for spoiled in (True, False):
        run = build(tmp_path, monkeypatch, spoiled)
        line = completion_of(run)
        latest = latest_by_attempt(inspected.accounting_events(run))[line.attempt]
        assert (line.left, line.apart) == (latest.left, latest.apart), spoiled
        expected = {**NONE_APART, **(apart if spoiled else {})}
        assert line.apart == expected, spoiled


def test_where_the_coordinator_undid_a_repair_the_completion_line_counts_what_the_amendment_it_says_counts(
        undone, stood):
    """The run whose decided repair landed on an older line, so the
    coordinator put it back and refused its decision, and a clean verdict
    followed.

    The record of undone repairs said an amendment for the attempt: it names
    the routed finding with the coordinator's refusal as its ground, and says
    that finding is now left by the verdict, as the record holds. The
    completion line's number left by the verdict and its counts on the two
    grounds are that amendment's — and not the first event's, which said the
    verdict acted on the finding.

    The control for "a run undoing no repair says no amendment" is `stood`,
    whose repair stood: none of its accounting events is one the same pattern
    finds in `undone`.
    """
    line = completion_of(undone)
    latest = latest_by_attempt(inspected.accounting_events(undone))[line.attempt]
    assert (line.left, line.apart) == (latest.left, latest.apart)
    assert every_path.left_by_each_verdict(undone)[line.attempt] != line.left
    assert AMENDED.search(latest.message)
    (refusal,) = inspected.events_of_kind(undone, decided.DECISION_REFUSED)
    assert f"{decided.SLUG}: {refusal['message']}" in latest.message
    assert latest.left == len(inspected.accounting(undone, line.attempt)[LEFT_LIST])

    assert [one for one in inspected.accounting_events(stood)
            if AMENDED.search(one["message"])] == []


# --------------------------------------------------------------------------
# A verdict's reason repeating a ground's words is a verdict's reason
# --------------------------------------------------------------------------


#: How `OTHER_FOUND` comes to be really left on each ground, with a line
#: written after: a later verdict's amendment over its damaged entry, or the
#: first verdict accounted after keeping its unreadable record aside.
REALLY_ON = {
    ENTRY_DAMAGED: lambda tmp_path, name: through(
        tmp_path, name, LATER_VERDICT, damage=True),
    RECORD_UNREADABLE: lambda tmp_path, name: unread_then(
        tmp_path, name, True, MOVING),
}


@pytest.mark.parametrize("mark", MARKS)
def test_a_verdicts_decline_whose_reason_repeats_a_grounds_words_is_counted_among_the_findings_the_verdict_left(
        tmp_path, mark):
    """A first verdict correcting `FOUND` and declining `OTHER_FOUND` with,
    as its reason, exactly the words of one of the two grounds; the
    correction is started.

    Its accounting event counts `OTHER_FOUND` among the findings the verdict
    left and among those declined with a reason, and on neither ground; the
    record counts it declined with a reason; and the completion line counts
    it among the findings the verdict left and on neither ground.

    The control for "counted on no ground" is `OTHER_FOUND` really left on
    that ground, whose latest event and completion line the same readings
    find counting it there.
    """
    repeating = verdict(correct=[correction_of(FOUND)],
                        decline=[{"slug": OTHER_SLUG, "reason": GROUNDS[mark]}])
    run_dir = fixed.accounting_dir(tmp_path, "repeating", *ROUTED)
    fixed.account(run_dir, repeating)
    costs.started(run_dir, repeating)
    [event] = accounting_events_in(run_dir)
    said = said_by(event["message"])
    assert (said.left, said.apart) == (1, NONE_APART)
    breakdown = DECLINED_SPLIT.search(event["message"])
    assert (int(breakdown[1]), int(breakdown[2])) == (1, 0)
    assert damaged.read(run_dir).record[WITH_REASON] == 1
    line = completed(tmp_path, run_dir)
    assert (line.left, line.apart) == (1, NONE_APART)

    really = REALLY_ON[mark](tmp_path, "really")
    assert latest_by_attempt(accounting_events_in(really))[FIRST].apart[mark] == 1
    assert completed(tmp_path, really).apart[mark] == 1


# --------------------------------------------------------------------------
# What a brief, the report and the judgement log say is unchanged
# --------------------------------------------------------------------------


def what_is_said_of(tmp_path: Path, run_dir: Path, slug: str) -> tuple:
    """Once the filing at completion is made over `run_dir`: the closing
    paragraph of the brief filed for `slug`, the ground the completion
    report's account gives it among the findings sent to the backlog, and
    the judgement and words the judgement log keeps for it."""
    place = costs.completion_place(tmp_path, f"{run_dir.name}-filing")
    costs.file_at_completion(run_dir, place)
    judged = damaged.judged(run_dir)[slug]
    backlog = {one.slug: one.ground
               for one in damaged.account_of(run_dir).to_the_backlog}
    return (damaged.closings(place.target)[slug], backlog[slug],
            judged[damaged.JUDGEMENT], judged[damaged.JUDGEMENT_WORDS])


@pytest.mark.parametrize("since", list(damaged.AMENDMENTS))
def test_what_a_brief_the_report_and_the_judgement_log_say_of_a_finding_a_damaged_entry_cost_is_the_same_once_its_record_is_written_over(
        tmp_path, since):
    """The split run directory with the entry about `OTHER_FOUND` damaged,
    once with the damage still there and once written over by a later
    verdict, the record of started fixes or the record of undone repairs.

    What the brief filed for it closes with, the ground the completion report
    sends it to the backlog on, and the judgement and words the judgement log
    keeps for it are the same in both: the damaged entry's ground, and left
    to be filed.
    """
    there = what_is_said_of(tmp_path, through(
        tmp_path, "still-there", STILL_THERE, damage=True), OTHER_SLUG)
    over = what_is_said_of(tmp_path, through(
        tmp_path, "written-over", since, damage=True), OTHER_SLUG)
    assert over == there
    closing, backlog, judgement, words = there
    assert GROUNDS[ENTRY_DAMAGED] in closing
    assert backlog == words == GROUNDS[ENTRY_DAMAGED]
    assert judgement == damaged.LEFT_TO_BE_FILED


def test_what_a_brief_the_report_and_the_judgement_log_say_of_a_finding_left_on_an_unreadable_record_is_the_same_once_it_is_kept_aside(
        tmp_path):
    """The split run directory whose decisions record is made unreadable,
    once left so and once kept aside by a later verdict that says nothing
    about `OTHER_FOUND`.

    What the brief filed for `OTHER_FOUND` closes with, the ground the
    completion report sends it to the backlog on, and the judgement and words
    the judgement log keeps for it are the same in both: the unreadable
    record's ground, and left to be filed.
    """
    still = what_is_said_of(tmp_path, unread_then(
        tmp_path, "still-unreadable", True), OTHER_SLUG)
    aside = what_is_said_of(tmp_path, unread_then(
        tmp_path, "kept-aside", True, MOVING), OTHER_SLUG)
    assert aside == still
    closing, backlog, judgement, words = still
    assert GROUNDS[RECORD_UNREADABLE] in closing
    assert backlog == words == GROUNDS[RECORD_UNREADABLE]
    assert judgement == damaged.LEFT_TO_BE_FILED


# --------------------------------------------------------------------------
# A run meeting none of it writes its lines as before
# --------------------------------------------------------------------------


def test_a_run_meeting_no_unread_decision_and_undoing_no_repair_writes_its_lines_word_for_word_as_before(
        tmp_path):
    """The split run directory — `SPLITTING` accounted and its correction
    started — then `MOVING` accounted, every record readable and no repair
    undone.

    Its accounting events are, word for word, the first verdict's split and
    the later verdict's amendment as they were written before this story,
    and nothing else: the record of started fixes wrote none. Its completion
    line opens, word for word, with what the verdict left on the attempt, and
    goes straight on to what was filed.
    """
    run_dir = split(tmp_path, "plain")
    fixed.account(run_dir, MOVING)
    label = f"accounting for the findings routed to {STORY_ID}"
    assert [one["message"] for one in accounting_events_in(run_dir)] == [
        f"{label}: {len(ROUTED)} routed on attempt {FIRST}; 1 acted on by the "
        f"verdict, 1 left by it for the run's completion, of which 1 declined "
        f"with a reason and 0 declined without one; 0 filed, 0 dropped",
        f"{label}: amended after attempt {FIRST} was accounted; 1 moved from "
        f"acted on to left for the run's completion because {DECLINED_CAUSE} "
        f"— {SLUG}: {DECLINE_REASON}; now 0 acted on by the verdict, "
        f"{len(ROUTED)} left by it; 0 filed, 0 dropped",
    ]
    head, rest = completed(tmp_path, run_dir).message.split("; ", 1)
    assert head == (f"filing at the completion of {STORY_ID}: 0 held and "
                    f"{len(ROUTED)} left by the verdict on attempt {FIRST}")
    assert re.match(r"\d+ filed as briefs, \d+ dropped", rest), rest
