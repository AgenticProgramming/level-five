"""A starting run says what the whole story is expected to take.

A run already says, as each long step begins, how long that step is expected
to take. It said nothing about the story as a whole, and adding the step
figures up gives the wrong answer: they cover one pass through the work, and
some runs are sent back for another. So a fresh run now says one line at its
start — how long a straight-through run takes, how long one that is sent back
takes, and how often that happens. Since story-241 it no longer adds that the
figures exclude waiting for the machine, because no run waits for another's
suite any longer, and a line that said so would describe a wait that is not
there.

story-233 corrects what the total counts and which stories it is taken
over. A step inside a stage — its revert check, its census, in records an
older harness made the working-tree suite run a stage declared until
story-286, and in records made before story-233 the inspection
inside a verifier record — was recorded once in its own record and again in
its stage's, so adding every record counted those minutes twice. A story's
total now adds a record only where its time lies within no stage record of
the same story. And a story run under a workflow with other stages took a
different path through different work, so the figures are taken only over
stories whose stage records name exactly the stages of the workflow the run
loaded.

This module holds that behaviour in the halves it actually has:

  * the derivation as a pure function over parsed records — one total per
    story counting each minute once, a stage record that carries a wait for
    the suite, as those written while runs took turns at it do, spanning
    that wait as well as its duration, the stories of the
    loaded workflow alone, the split on the first stage's record count, the
    stories the execution log counts, the window and the ordering by record
    timestamp, and the records that are not observations;
  * the execution log located through its declaration rather than by
    filename, and the stories it records as completed;
  * the renderer, its parts, its whole minutes and its rate to the nearest
    five percent, ending at the share with no clause about waiting after it,
    beside the per-operation clause it must not disturb;
  * the composition, which says nothing at all where either group is thinner
    than the minimum;
  * runs driven with the fake runner: a fresh run over a seeded history
    saying the line once at its start, the same run over a history that also
    holds another workflow's stories saying the same line, a run over no
    history and a run over a thin one saying nothing, a resumed run saying
    nothing, and two otherwise identical runs reaching the same stages,
    retries, exit code and status;
  * the declarations — the kind in the run's own event enum, named by no
    cross-run log, spelled at one site — the constants that are constants
    rather than configuration, the duration log's declaration, which no
    longer claims a single reader and still declares the wait the records
    written while runs took turns carry, and the operations the total reads
    as no stage, held to the operations the system times outside a stage
    and the one an older harness's records carry;
  * history an older harness wrote under the working-tree suite run's
    operation and kinds, still valid against the history schemas, still
    read as a check's, and still counting its story toward the line;
  * what may read the figures, which is the one announcement and nothing
    else.

Nothing here reaches a model: the coordinator makes no model call and the
runs below have the inspection's only invocation switched off. The workflow
is the one `tests/test_an_operation_announces_what_it_has_taken_before.py`
builds rather than the definition this repository ships, and the histories
are seeded under the target each run works in rather than read out of this
repository's own. Every absence asserted here sits beside a demonstration
that the same check reports the violation it exists to catch.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import agent_runner
import conftest
import schema_validator
import story_coordinator
import story_inspection
import usage_limit_question

import test_cross_run_history as cross
from test_a_run_announces_what_it_is_waiting_on import history_in, messages_in
from test_execution_history import COORDINATOR_SOURCE

from test_an_operation_announces_what_it_has_taken_before import (  # noqa: F401
    DURATION_LOG,                                    # fixtures used by name
    REQUIRED as DURATION_FIELDS,
    STAGE_NAMES,
    STORY_ID,
    WORKFLOW,
    clause_of,
    configured_workflow,
    harness_root,
    history_dir_of,
    no_model,
    observation,
    stamp,
    without_clause,
)

FIRST_STAGE, VERIFYING = STAGE_NAMES

#: The category a failing verdict names and the stage it routes to, read off
#: the loaded definition rather than written here.
RETRY_CATEGORY, _RETRY_STAGE = conftest.first_retry_route(WORKFLOW)

WINDOW = story_coordinator.WHOLE_STORY_ESTIMATE_WINDOW
MINIMUM = story_coordinator.WHOLE_STORY_ESTIMATE_MINIMUM
COMPLETED = story_coordinator.COMPLETED_EXECUTION_STATUS

#: The second declared log this module seeds: the one saying what point an
#: execution reached. Derived here from the declaration's own fields — the
#: only record shape carrying a status — so the coordinator's locator is
#: checked against this rather than standing in for it.
EXECUTION_LOG = next(name for name, shape in cross.DECLARATIONS.items()
                     if "status" in shape["properties"])
EXECUTION_FIELDS = set(cross.DECLARATIONS[EXECUTION_LOG]["required"])

#: The kind the line carries. The coordinator's own vocabulary, spelled here
#: as the modules reading the stream spell theirs, and pinned to behaviour
#: below: the seeded run's stream must gain exactly this kind and no other.
WHOLE_STORY_KIND = "whole-story-estimated"

#: The line, as the story states it and as a reader meets it. Written here
#: rather than derived from the renderer, because the claim is that the
#: renderer produces this form and a pattern read out of it would agree with
#: itself whatever it rendered. It ends at the share: since story-241 nothing
#: follows it, so a line still saying it excludes waiting for the machine
#: does not match.
LINE = re.compile(
    r"^Estimated: (\d+) minutes?, or (\d+) if it is sent back "
    r"\(about (\d+)% are\)\.$")


@pytest.fixture(autouse=True)
def no_estimates_held_over():
    """The per-operation estimates are module state, established once per run
    and left in place when the run ends. The runs below establish them, so
    each test here starts and ends with none, exactly as the module that owns
    that state does."""
    story_coordinator.set_duration_estimates({})
    yield
    story_coordinator.set_duration_estimates({})


# ==========================================================================
# Seeding: the records this module hands the derivation
# ==========================================================================

#: A check whose record lies on top of the stages — the fresh-clone run is
#: made before the verifier's start line, while no stage's clock is running —
#: and a check whose record lies inside the stage that declared it: the
#: working-tree suite run, which an older harness made inside its stage and
#: whose records a repository's history still holds, though no run writes
#: one now. Both are the coordinator's own names for its checks: an operation
#: it does not name is read as a stage's, so a name this module made up would
#: be a stage the workflow does not have.
ON_TOP = story_coordinator.CLEAN_CLONE_OPERATION
INSIDE = story_coordinator.SUITE_RUN_OPERATION
INSPECTION = story_coordinator.INSPECTION_OPERATION

#: The field a stage record written while runs took turns at the suite, from
#: story-233's merge until story-241's, carries the wait in — the seconds its
#: duration leaves out — read from where the coordinator declares it. No run
#: writes it now; the total still reads it where a record carries it.
SUITE_WAIT = story_coordinator.SUITE_WAIT_FIELD

#: A stage no workflow these runs load declares, which a story run under
#: another workflow holds records of.
ANOTHER_WORKFLOWS_STAGE = "a-stage-another-workflow-declares"

#: What each seeded story's judging stage took, in seconds, unless a case says
#: otherwise.
JUDGED = 60.0

#: The instant every timestamp this module writes is measured from.
EPOCH = datetime(2026, 1, 1)


def moment(seconds: float) -> str:
    """A timestamp in the history's own format, `seconds` after the epoch —
    to the second, where `stamp` gives whole hours."""
    return (EPOCH + timedelta(seconds=seconds)).strftime(
        story_coordinator.HISTORY_TIMESTAMP_FORMAT)


def duration(story_id: str, operation: str, seconds, when: str) -> dict:
    """One duration record of the declared shape, keyed by its own fields."""
    record = observation(operation, seconds, when, story_id)
    assert set(record) == DURATION_FIELDS, "the declared shape is not this"
    return record


def execution(story_id: str, status: str, when: str) -> dict:
    """One execution record of the declared shape."""
    record = {"story_id": story_id, "status": status, "timestamp": when}
    assert set(record) == EXECUTION_FIELDS, "the declared shape is not this"
    return record


def a_story(story_id: str, first_stage_values, *, index: int,
            judged=(JUDGED,), on_top=(), extra_stage: str | None = None,
            first: str = FIRST_STAGE, last: str = VERIFYING) -> list[dict]:
    """One story's duration records, one an hour: its passes at the first
    stage, its passes at the judging stage, one pass at `extra_stage` where
    one is named, and then the checks that came on top of its stages.

    An hour apart and each shorter than one, so no record lies within
    another: every record here adds its time to the story's total, and a
    record lying within a stage is built by `inside` below. `index` spaces
    the stories apart in time, so the story with the larger index is the
    more recent one.
    """
    passes = ([(first, seconds) for seconds in first_stage_values]
              + [(last, seconds) for seconds in judged]
              + ([(extra_stage, JUDGED)] if extra_stage else [])
              + [(ON_TOP, seconds) for seconds in on_top])
    return [duration(story_id, operation, seconds, stamp(index * 8 + position))
            for position, (operation, seconds) in enumerate(passes)]


def inside(record: dict, seconds: float, operation: str = INSIDE, *,
           before_end: float = 0.0) -> dict:
    """A record of `operation` lasting `seconds` and ending `before_end`
    seconds before `record` ends, so its time lies within `record`'s — the
    shape the working-tree suite run an older harness made left beside its
    stage's record. A
    stage record carrying a suite wait spans its duration and that wait."""
    assert seconds + before_end <= (record["duration_seconds"]
                                    + record.get(SUITE_WAIT, 0.0)), \
        "the record built would not lie within the one it is built inside"
    ended = datetime.strptime(record["timestamp"],
                              story_coordinator.HISTORY_TIMESTAMP_FORMAT)
    return duration(record["story_id"], operation, seconds,
                    (ended - timedelta(seconds=before_end)).strftime(
                        story_coordinator.HISTORY_TIMESTAMP_FORMAT))


def of(records: list[dict], operation: str) -> dict:
    """The one record of `operation` among `records`."""
    [found] = [record for record in records if record["operation"] == operation]
    return found


#: Six counted stories: three that hold one record of the first stage, whose
#: totals with their judging stage's are 300, 600 and 900 seconds, and three
#: that hold two, whose totals are 1200, 1800 and 2400. So the medians are 600
#: and 1800 seconds — ten minutes and thirty — and half the stories were sent
#: back. The values are the first stage's passes; each story's judging stage
#: adds `JUDGED` to them.
STRAIGHT_THROUGH = {"story-101": [240.0], "story-102": [540.0],
                    "story-103": [840.0]}
SENT_BACK = {"story-111": [570.0, 570.0], "story-112": [870.0, 870.0],
             "story-113": [1170.0, 1170.0]}
SEEDED_LINE = "Estimated: 10 minutes, or 30 if it is sent back (about 50% are)."

#: A seventh story, sent back, enormous, and never recorded as completed. Its
#: total would move both the sent-back median and the rate if it were counted,
#: so the line the seeded run says is the proof that it is not.
UNCOUNTED_STORY = "story-199"
UNCOUNTED_PASSES = [50_000.0, 50_000.0]


def seeded_durations() -> list[dict]:
    """The duration records of the six counted stories and the uncounted one,
    in story order — which is also timestamp order here."""
    records: list[dict] = []
    for index, (story, passes) in enumerate(
            {**STRAIGHT_THROUGH, **SENT_BACK,
             UNCOUNTED_STORY: UNCOUNTED_PASSES}.items()):
        records += a_story(story, passes, index=index)
    return records


def seeded_executions() -> list[dict]:
    """One execution record per seeded story: the six counted ones completed,
    the seventh escalated."""
    stories = list(STRAIGHT_THROUGH) + list(SENT_BACK)
    records = [execution(story, COMPLETED, stamp(index * 8 + 7))
               for index, story in enumerate(stories)]
    return records + [execution(UNCOUNTED_STORY, "escalated", stamp(60))]


COUNTED = set(STRAIGHT_THROUGH) | set(SENT_BACK)


def reading_over(durations: list, executions: list | None = None,
                 segment: str = "a-segment") -> story_coordinator.HistoryReading:
    """A startup read carrying exactly the records handed in.

    The reading is an input to the derivation rather than its subject, so it
    is constructed here rather than read off a repository: nothing about which
    files a history happens to hold is part of what this module asserts, and a
    constructed one moves under nothing.
    """
    files = {
        Path(segment) / DURATION_LOG: [(json.dumps(r), r) for r in durations],
        Path(segment) / EXECUTION_LOG: [(json.dumps(r), r)
                                        for r in (executions or [])],
    }
    return story_coordinator.HistoryReading([], {}, None, files)


# ==========================================================================
# The derivation as a pure function over records
# ==========================================================================


def totals_of(records: list[dict], counted: set[str],
              stage_names=STAGE_NAMES) -> story_coordinator.WholeStoryTotals:
    """The derivation over `records`, handed the stages of the workflow these
    runs load unless a case hands it others."""
    return story_coordinator.whole_story_totals(records, counted, stage_names)


def test_a_storys_total_adds_every_record_lying_within_no_stage_record():
    """One story, one pass at each stage and two checks on top of them: its
    total is the sum of all four, not of the stages alone — a check that runs
    outside every stage is time the story took on top of them."""
    records = a_story("story-201", [300.0], index=0, on_top=[120.0, 60.0])
    totals = totals_of(records, {"story-201"})
    assert totals.straight_through == [300.0 + JUDGED + 120.0 + 60.0]
    assert totals.sent_back == []


#: Long enough beside the stage it lies within that counting it twice would
#: move a total by more than half a stage.
NESTED_SECONDS = 1100.0


def test_a_record_lying_within_a_stage_record_adds_nothing_to_the_total():
    """A suite run recorded inside a stage, as an older harness recorded the
    working-tree run a stage declared, is part of that stage's time, so its
    own record adds nothing: the stage's record already holds those minutes.

    The control is the same record moved out of the stage — ending after the
    judging stage, where nothing holds its time — which is added, so the
    exclusion is the record lying within a stage rather than that operation
    being skipped wherever it appears.
    """
    story = a_story("story-201", [1200.0], index=0, on_top=[240.0])
    nested = inside(of(story, FIRST_STAGE), NESTED_SECONDS, before_end=60.0)
    stages_and_on_top = 1200.0 + JUDGED + 240.0
    assert totals_of(story + [nested], {"story-201"}).straight_through == \
        [stages_and_on_top]

    outside = duration("story-201", INSIDE, NESTED_SECONDS, stamp(7))
    assert totals_of(story + [outside], {"story-201"}).straight_through == \
        [stages_and_on_top + NESTED_SECONDS]


#: A stage, recorded while runs took turns at the suite, that ran a check and
#: then waited for its turn — the revert check, then the declared suite run
#: queued behind another run's. Its record's duration left the wait out and
#: the check ended before the wait began, so the check lies outside the span
#: the duration alone gives and inside the one the wait extends. The wait is
#: long beside the duration, so which of the two spans the total reads shows
#: in the total.
WORKED = 1440.0
WAITED = 1200.0
CHECKED = 420.0

#: How long after its stage's start line the check began.
CHECK_BEGAN_AFTER = 10.0


def waited(record: dict, seconds) -> dict:
    """`record` as the completion of a stage that waited `seconds` for its
    turn at the suite, written to the duration log while runs took turns."""
    return {**record, SUITE_WAIT: seconds}


@pytest.mark.parametrize("unread", [
    pytest.param(None, id="no wait carried, as before the field existed"),
    pytest.param(True, id="a boolean"),
    pytest.param(str(WAITED), id="not a number"),
    pytest.param(-WAITED, id="a negative wait"),
])
def test_a_check_that_ran_before_its_stage_waited_for_the_suite_is_counted_once(
        unread):
    """The stage's record carries the wait its duration left out, and the
    total adds the stage's duration alone and nothing for the check: the
    stage records plus the record on top of them, each minute once, and the
    wait in no total.

    The control is the same records with the stage record carrying no wait
    it can read — none at all, as every record made before the field existed,
    or one that is not a number of seconds. The stage then spans its duration
    alone, the check falls outside it and is added, so the wait the record
    carries is what moves the span rather than the check being dropped for
    some other reason.
    """
    story = a_story("story-201", [WORKED], index=0, on_top=[240.0])
    stage = of(story, FIRST_STAGE)
    others = [record for record in story if record is not stage]
    after_the_wait = waited(stage, WAITED)
    check = inside(after_the_wait, CHECKED,
                   story_coordinator.REVERT_CHECK_OPERATION,
                   before_end=WORKED + WAITED - CHECKED - CHECK_BEGAN_AFTER)
    stages_and_on_top = WORKED + JUDGED + 240.0

    assert totals_of(others + [after_the_wait, check],
                     {"story-201"}).straight_through == [stages_and_on_top]

    unreadable = stage if unread is None else waited(stage, unread)
    assert totals_of(others + [unreadable, check],
                     {"story-201"}).straight_through == \
        [stages_and_on_top + CHECKED]


def test_the_duration_log_still_declares_the_wait_those_records_carry(monkeypatch):
    """No run writes the field now, but the duration log keeps declaring it,
    because records already in committed history — the stage records written
    while runs took turns — carry it, and a record a repository has kept
    should carry only what the log it sits in names and conform to it. The
    declaration is not what the total above reads by: the history is parsed
    line by line as plain JSON and the total reads the field by its name,
    whatever the declaration says.

    The control is the same predicate over the declaration with the field
    taken out, which reports the record's wait as a field the log does not
    name, so the silence above is the declaration and not a predicate that
    cannot see the field."""
    stage = waited(of(a_story("story-201", [WORKED], index=0), FIRST_STAGE),
                   WAITED)
    assert cross.undeclared_fields(stage, DURATION_LOG) == set()
    assert schema_validator.validate(stage, cross.DECLARATIONS[DURATION_LOG]) == []

    stripped = json.loads(json.dumps(cross.DECLARATIONS[DURATION_LOG]))
    del stripped["properties"][SUITE_WAIT]
    monkeypatch.setitem(cross.DECLARATIONS, DURATION_LOG, stripped)
    assert cross.undeclared_fields(stage, DURATION_LOG) == {SUITE_WAIT}


def test_an_inspection_inside_a_verifier_record_made_before_story_233_adds_nothing():
    """Records made before the inspection was moved ahead of its stage hold it
    inside the verifier's record, and the rule that drops every step lying
    inside a stage drops that one at once.

    The control is the inspection as a run makes it now — ending before the
    verifier's record begins, because it runs before that stage's start line
    — which is time on top of the stages and is added.
    """
    story = a_story("story-201", [300.0], index=0, judged=[1500.0])
    verifier = of(story, VERIFYING)
    old = inside(verifier, 500.0, INSPECTION, before_end=60.0)
    assert totals_of(story + [old], {"story-201"}).straight_through == \
        [300.0 + 1500.0]

    ended_before_the_verifier = duration(
        "story-201", INSPECTION, 500.0,
        moment(1 * 3600 - 1500.0 - 120.0))
    assert totals_of(story + [ended_before_the_verifier],
                     {"story-201"}).straight_through == [300.0 + 1500.0 + 500.0]


def test_a_record_starting_in_the_same_second_as_its_stage_still_lies_within_it():
    """Record timestamps are whole seconds and durations are not, so a step
    that began in the second its stage began can appear to have begun a
    fraction before it. It still lies within the stage. The control is the
    same step begun half a minute before the stage, which does not."""
    story = a_story("story-201", [600.4], index=0)
    stage = of(story, FIRST_STAGE)
    same_second = duration("story-201", INSIDE, 600.9, stage["timestamp"])
    assert totals_of(story + [same_second], {"story-201"}).straight_through == \
        [600.4 + JUDGED]

    earlier = duration("story-201", INSIDE, 630.4, stage["timestamp"])
    assert totals_of(story + [earlier], {"story-201"}).straight_through == \
        [600.4 + JUDGED + 630.4]


def test_one_record_of_the_first_stage_is_straight_through_and_more_is_sent_back():
    """The split, with its two sides in one call so the classification is the
    record count and not something else about either story."""
    records = (a_story("story-201", [300.0], index=0)
               + a_story("story-202", [300.0, 300.0], index=1))
    totals = totals_of(records, {"story-201", "story-202"})
    assert totals.straight_through == [300.0 + JUDGED]
    assert totals.sent_back == [600.0 + JUDGED]


@pytest.mark.parametrize("shape", ["no first stage", "no judging stage",
                                   "a stage of another workflow"])
def test_a_story_whose_stages_are_not_the_loaded_workflows_is_in_neither_group(
        shape):
    """A story counts only where its stage records name exactly the stages of
    the workflow the run loaded: one missing a stage, and one holding a stage
    that workflow does not declare, ran something else. The checks a story
    holds are not stages and do not count against it. The control is the
    same story holding exactly the two stages, which lands in a group."""
    if shape == "no first stage":
        records = a_story("story-201", [], index=0, on_top=[300.0])
    elif shape == "no judging stage":
        records = a_story("story-201", [300.0], index=0, judged=(),
                          on_top=[300.0])
    else:
        records = a_story("story-201", [300.0], index=0, on_top=[300.0],
                          extra_stage=ANOTHER_WORKFLOWS_STAGE)
    totals = totals_of(records, {"story-201"})
    assert totals.straight_through == [] and totals.sent_back == []

    exactly = a_story("story-201", [300.0], index=0, on_top=[300.0])
    assert totals_of(exactly, {"story-201"}).straight_through == \
        [300.0 + JUDGED + 300.0]


def test_the_first_of_the_stage_names_it_is_handed_classifies_and_not_a_name_of_its_own():
    """The same records classified against the stage names in the two orders:
    the story holding two records of the first stage and one of the judging
    stage is sent back when the first stage is named first, and goes straight
    through when the judging stage is — because it holds one of those. A name
    written into the derivation could not do that."""
    records = a_story("story-201", [300.0, 300.0], index=0, on_top=[60.0])
    total = 600.0 + JUDGED + 60.0
    assert FIRST_STAGE != VERIFYING

    by_first = totals_of(records, {"story-201"}, [FIRST_STAGE, VERIFYING])
    assert by_first.sent_back == [total] and by_first.straight_through == []

    by_other = totals_of(records, {"story-201"}, [VERIFYING, FIRST_STAGE])
    assert by_other.straight_through == [total] and by_other.sent_back == []


def test_a_story_the_counted_set_does_not_name_contributes_to_neither_group():
    """The control is the same records with the story counted, where it does
    contribute: the exclusion is the counted set deciding rather than the
    records being unreadable."""
    records = (a_story("story-201", [300.0], index=0)
               + a_story("story-202", [900.0], index=1))
    without = totals_of(records, {"story-201"})
    assert without.straight_through == [300.0 + JUDGED]

    with_both = totals_of(records, {"story-201", "story-202"})
    assert with_both.straight_through == [300.0 + JUDGED, 900.0 + JUDGED]


#: One more story than the window holds, each straight through, each total
#: distinct: so which stories fell outside the window is visible in the
#: totals rather than only in their count.
def a_window_and_one_more(oldest_first: bool = True) -> list[dict]:
    records: list[dict] = []
    for index in range(WINDOW + 1):
        story = f"story-3{index:02d}"
        when = index if oldest_first else WINDOW - index
        records += a_story(story, [60.0 * (index + 1)], index=when)
    return records


def every_story(count: int) -> set[str]:
    return {f"story-3{index:02d}" for index in range(count)}


#: The total of the first story `a_window_and_one_more` builds, which no other
#: story there shares.
FIRST_BUILT_TOTAL = 60.0 + JUDGED


def test_only_the_most_recent_stories_within_the_window_are_counted():
    """One story more than the window, and the oldest is the one dropped.

    The control is the same stories with the oldest made the *newest*: it is
    then inside the window and its total is counted, so the bound is doing
    the excluding rather than that story being ignored for some other reason.
    """
    counted = every_story(WINDOW + 1)
    totals = totals_of(a_window_and_one_more(), counted)
    assert len(totals.straight_through) == WINDOW
    assert FIRST_BUILT_TOTAL not in totals.straight_through

    reversed_time = totals_of(a_window_and_one_more(oldest_first=False), counted)
    assert len(reversed_time.straight_through) == WINDOW
    assert FIRST_BUILT_TOTAL in reversed_time.straight_through


def test_the_window_is_taken_by_timestamp_and_not_by_the_order_records_arrive():
    """The same records handed over in time order, reversed and interleaved
    give one answer: what is recent is decided by the timestamp each record
    carries, which is what lets a log gathered from segments whose names do
    not sort in time order be read correctly."""
    counted = every_story(WINDOW + 1)
    in_time = a_window_and_one_more()
    arrangements = [in_time, list(reversed(in_time)),
                    in_time[1::2] + in_time[::2]]
    assert arrangements[1] != in_time and arrangements[2] != in_time
    answers = [totals_of(arrangement, counted) for arrangement in arrangements]
    assert answers[0] == answers[1] == answers[2]
    assert len(answers[0].straight_through) == WINDOW


def not_observations(story_id: str) -> list[dict]:
    """Records of the declared shape that are not observations: a duration
    that is not a number — a string, null, a bool — and a timestamp that
    cannot be read."""
    return [
        duration(story_id, FIRST_STAGE, "twelve", stamp(40)),
        duration(story_id, FIRST_STAGE, None, stamp(41)),
        duration(story_id, FIRST_STAGE, True, stamp(42)),
        duration(story_id, FIRST_STAGE, 480, "not a timestamp"),
        duration(story_id, FIRST_STAGE, 480, 1_700_000_000),
    ]


def test_a_record_that_is_not_an_observation_contributes_nothing_and_stops_nothing():
    """Skipped, and the totals are of the observations around them. The
    control is the same records on their own: enough lines to fill a group,
    and they yield none, so they are being skipped rather than counted. A
    line that is not an object at all is skipped the same way."""
    skipped = not_observations("story-201") + ["not even an object"]
    real = a_story("story-201", [300.0], index=0)
    totals = totals_of(skipped + real, {"story-201"})
    assert totals.straight_through == [300.0 + JUDGED] and totals.sent_back == []

    assert len(skipped) > 1, "one skipped line cannot show a group filling"
    alone = totals_of(skipped, {"story-201"})
    assert alone.straight_through == [] and alone.sent_back == []


def test_a_record_that_is_not_an_observation_lies_within_no_stage_and_moves_no_total():
    """The rule that drops a step lying inside a stage reads records the way
    the totals do: one that is not an observation is neither a stage whose
    span could hold another record nor a step to be dropped or added. The
    control is the same story with one real step inside its stage, which the
    rule does drop — so the totals below are the rule passing those records
    by rather than reading nothing at all."""
    story = a_story("story-201", [1200.0], index=0)
    stage = of(story, FIRST_STAGE)
    not_measured = [
        duration("story-201", FIRST_STAGE, "the whole day", stage["timestamp"]),
        duration("story-201", INSIDE, None, stage["timestamp"]),
        duration("story-201", INSIDE, 300.0, "not a timestamp"),
    ]
    assert totals_of(story + not_measured, {"story-201"}).straight_through == \
        [1200.0 + JUDGED]

    nested = inside(stage, 300.0)
    assert totals_of(story + not_measured + [nested],
                     {"story-201"}).straight_through == [1200.0 + JUDGED]
    assert totals_of(story + [duration("story-201", INSIDE, 300.0, stamp(7))],
                     {"story-201"}).straight_through == [1200.0 + JUDGED + 300.0]


def test_no_records_at_all_yields_no_totals():
    totals = totals_of([], set())
    assert totals.straight_through == [] and totals.sent_back == []


# ==========================================================================
# Stories that ran another workflow
# ==========================================================================


#: Counted stories run under a workflow with a stage this one does not
#: declare, enough to fill both groups, whose totals are far from the seeded
#: ones in both: counted, they would move both figures.
OTHER_WORKFLOWS_STORIES = {
    "story-501": [5000.0], "story-502": [5000.0], "story-503": [5000.0],
    "story-511": [9000.0, 9000.0], "story-512": [9000.0, 9000.0],
    "story-513": [9000.0, 9000.0],
}


def other_workflows_durations(first_index: int = 20) -> list[dict]:
    """The duration records of those stories, more recent than the seeded
    ones, so a window would keep them if the workflow did not exclude them."""
    records: list[dict] = []
    for offset, (story, passes) in enumerate(OTHER_WORKFLOWS_STORIES.items()):
        records += a_story(story, passes, index=first_index + offset,
                           extra_stage=ANOTHER_WORKFLOWS_STAGE)
    return records


def other_workflows_executions(first_index: int = 20) -> list[dict]:
    return [execution(story, COMPLETED, stamp((first_index + offset) * 8 + 7))
            for offset, story in enumerate(OTHER_WORKFLOWS_STORIES)]


def test_stories_run_under_another_workflow_count_in_neither_group():
    """Every story here is completed and counted, and the figures are taken
    over the loaded workflow's stories alone.

    The control is the same reading handed the other workflow's stages
    instead: its stories then make a line of their own, and a different one,
    so the line below is the workflow deciding rather than those stories
    being unreadable or too few.
    """
    reading = reading_over(seeded_durations() + other_workflows_durations(),
                           seeded_executions() + other_workflows_executions())
    assert story_coordinator.whole_story_estimate(reading, STAGE_NAMES) == \
        SEEDED_LINE

    theirs = [*STAGE_NAMES, ANOTHER_WORKFLOWS_STAGE]
    their_line = story_coordinator.whole_story_estimate(reading, theirs)
    assert their_line is not None and LINE.match(their_line)
    assert their_line != SEEDED_LINE


# ==========================================================================
# The execution log, and the stories it counts
# ==========================================================================


def test_the_execution_log_is_found_through_its_declaration_and_not_by_filename():
    """Located by the status a finished run is recorded under: the same
    declarations with that value gone from the enum locate nothing, and a
    declaration set naming the log under another filename still locates it."""
    assert story_coordinator.execution_log_name(cross.DECLARATIONS) == \
        EXECUTION_LOG

    stripped = json.loads(json.dumps(cross.DECLARATIONS))
    enum = stripped[EXECUTION_LOG]["properties"]["status"]["enum"]
    stripped[EXECUTION_LOG]["properties"]["status"]["enum"] = \
        [value for value in enum if value != COMPLETED]
    assert story_coordinator.execution_log_name(stripped) is None

    renamed = {("another-name.jsonl" if name == EXECUTION_LOG else name): shape
               for name, shape in cross.DECLARATIONS.items()}
    assert story_coordinator.execution_log_name(renamed) == "another-name.jsonl"


def test_the_completed_status_is_one_the_declaration_admits():
    """The constant the coordinator counts by is a value the log can carry,
    rather than a spelling only the coordinator knows."""
    assert COMPLETED in \
        cross.DECLARATIONS[EXECUTION_LOG]["properties"]["status"]["enum"]


def test_only_the_stories_recorded_as_completed_are_counted():
    """A run that escalated leaves records of the operations it did make, and
    summing those would report a story that did less work as a story that took
    less time. The control is the same reading with that story's status
    changed to the completed one, where it is counted."""
    reading = reading_over(seeded_durations(), seeded_executions())
    assert story_coordinator.completed_story_ids(reading) == COUNTED
    assert UNCOUNTED_STORY not in COUNTED

    completed_instead = [
        {**record, "status": COMPLETED}
        if record["story_id"] == UNCOUNTED_STORY else record
        for record in seeded_executions()]
    assert story_coordinator.completed_story_ids(
        reading_over(seeded_durations(), completed_instead)) == \
        COUNTED | {UNCOUNTED_STORY}


def test_a_line_that_is_not_a_record_counts_nothing_and_stops_nothing():
    """A line that is not an object, an object with no story, and one whose
    story is not a string: skipped. The control is the real records beside
    them, which are still counted."""
    noise = ["not an object", {"status": COMPLETED}, {},
             {"story_id": 12, "status": COMPLETED, "timestamp": stamp(1)}]
    reading = reading_over([], noise + seeded_executions())
    assert story_coordinator.completed_story_ids(reading) == COUNTED
    assert story_coordinator.completed_story_ids(reading_over([], noise)) == set()


# ==========================================================================
# The renderer
# ==========================================================================


@pytest.mark.parametrize("straight, sent, rate, rendered", [
    (600, 1800, 0.5,
     "Estimated: 10 minutes, or 30 if it is sent back (about 50% are)."),
    (4500, 12600, 0.4,
     "Estimated: 75 minutes, or 210 if it is sent back (about 40% are)."),
    (60, 120, 0.0,
     "Estimated: 1 minute, or 2 if it is sent back (about 0% are)."),
])
def test_the_line_carries_its_parts_in_the_stated_shape(
        straight, sent, rate, rendered):
    assert story_coordinator.whole_story_run_time(straight, sent, rate) == \
        rendered
    assert LINE.match(rendered)


@pytest.mark.parametrize("seconds, minutes", [
    (60, 1), (599, 10), (660, 11), (1, 1), (0, 1)])
def test_the_figures_are_whole_minutes(seconds, minutes):
    """Rounded to the minute, and never to nothing: a figure of zero minutes
    would say a story takes no time."""
    line = story_coordinator.whole_story_run_time(seconds, seconds, 0.5)
    found = LINE.match(line)
    assert found and (int(found.group(1)), int(found.group(2))) == \
        (minutes, minutes)


@pytest.mark.parametrize("rate, share", [
    (0.0, 0), (0.41, 40), (0.44, 45), (0.46, 45), (0.49, 50), (1.0, 100)])
def test_the_rate_is_rendered_to_the_nearest_five_percent(rate, share):
    found = LINE.match(story_coordinator.whole_story_run_time(600, 600, rate))
    assert found and int(found.group(3)) == share


def test_the_per_operation_clause_is_what_it_was():
    """The other renderer, untouched: this story adds a figure beside the
    per-stage estimate rather than changing the one spelling of that clause."""
    assert story_coordinator.estimated_run_time(720) == \
        "(Estimated run time: 12 minutes)"
    assert story_coordinator.estimated_run_time(40) == \
        "(Estimated run time: 40 seconds)"
    assert clause_of(SEEDED_LINE) is None, \
        "the whole-story line must not be read as a per-operation clause"


# ==========================================================================
# The composition, and the silence where history is thin
# ==========================================================================


def test_the_line_is_composed_from_the_two_medians_and_the_share():
    """The whole derivation driven end to end over constructed records,
    including the story the execution log does not count — whose totals would
    move both the sent-back figure and the rate if it were counted."""
    reading = reading_over(seeded_durations(), seeded_executions())
    assert story_coordinator.whole_story_estimate(reading, STAGE_NAMES) == \
        SEEDED_LINE

    counted_instead = [
        {**record, "status": COMPLETED}
        if record["story_id"] == UNCOUNTED_STORY else record
        for record in seeded_executions()]
    assert story_coordinator.whole_story_estimate(
        reading_over(seeded_durations(), counted_instead), STAGE_NAMES) != \
        SEEDED_LINE


def test_the_line_counts_a_step_inside_a_stage_once():
    """The same stories with a long suite run recorded inside each one's
    first stage, as an older harness recorded the working-tree run, say the
    same line: those minutes are already in the stage's
    record. The control is the same steps recorded after each story's
    judging stage instead, where nothing holds their time, which moves both
    figures — so the line above is the rule at work rather than steps the
    derivation never read."""
    stories = list(STRAIGHT_THROUGH.items()) + list(SENT_BACK.items())
    durations = seeded_durations()
    nested, outside = [], []
    for index, (story, _passes) in enumerate(stories):
        first_pass = next(record for record in durations
                          if record["story_id"] == story
                          and record["operation"] == FIRST_STAGE)
        seconds = first_pass["duration_seconds"] - 60.0
        nested.append(inside(first_pass, seconds, before_end=30.0))
        outside.append(duration(story, INSIDE, seconds, stamp(index * 8 + 6)))

    executions = seeded_executions()
    assert story_coordinator.whole_story_estimate(
        reading_over(durations + nested, executions), STAGE_NAMES) == SEEDED_LINE
    assert story_coordinator.whole_story_estimate(
        reading_over(durations + outside, executions), STAGE_NAMES) != SEEDED_LINE


def a_group(count: int, *, passes: int, index: int = 0) -> tuple[list, list]:
    """`count` counted stories, each holding `passes` records of the first
    stage and one of the judging stage, with the execution records that count
    them."""
    durations: list[dict] = []
    executions: list[dict] = []
    for position in range(count):
        story = f"story-4{index}{position:02d}"
        durations += a_story(story, [300.0] * passes, index=index * 30 + position)
        executions.append(execution(story, COMPLETED, stamp(1)))
    return durations, executions


@pytest.mark.parametrize("straight, sent", [
    (MINIMUM - 1, MINIMUM), (MINIMUM, MINIMUM - 1), (0, 0),
    (MINIMUM, MINIMUM)])
def test_a_group_thinner_than_the_minimum_says_nothing_at_all(straight, sent):
    """One below the minimum in either group and there is no line; the
    minimum in both and there is one — the pair, so the threshold is the
    constant and not some other number."""
    straight_durations, straight_executions = a_group(straight, passes=1, index=0)
    sent_durations, sent_executions = a_group(sent, passes=2, index=1)
    reading = reading_over(straight_durations + sent_durations,
                           straight_executions + sent_executions)

    line = story_coordinator.whole_story_estimate(reading, STAGE_NAMES)
    if straight >= MINIMUM and sent >= MINIMUM:
        assert line is not None and LINE.match(line)
    else:
        assert line is None


def test_an_empty_history_says_nothing():
    assert story_coordinator.whole_story_estimate(
        reading_over([], []), STAGE_NAMES) is None


# ==========================================================================
# Runs over a seeded history, over none, and resumed
# ==========================================================================

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}


def failing(marker: str) -> dict:
    """A failing verdict recommending no retry, which escalates the run."""
    return {
        "status": "failed",
        "blocking_issues": [{
            "severity": "high",
            "issue": f"the sample behaviour is missing ({marker})",
            "location": "src/app.py",
            "required_behavior": "the sample behaviour exists",
        }],
        "unverified": [],
        "retry_recommended": False,
        "retry_target": RETRY_CATEGORY,
    }


class Runner:
    """A fake agent runner writing each stage's declared artifacts, with the
    verdicts the caller asked for, in order."""

    def __init__(self, target_root: Path, verdicts: list | None = None):
        self.run_dir = conftest.run_dir_for(target_root, STORY_ID)
        self.calls: list[str] = []
        self.verdicts = list(verdicts or [PASS])

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, suite_command=None,
                 run_dir=None):
        self.calls.append(stage)
        if stage == FIRST_STAGE:
            cross.write_json(self.run_dir / conftest.CHANGED_FILES, {
                "modified": ["src/app.py"], "created": [], "deleted": []})
            (self.run_dir / conftest.IMPLEMENTATION_SUMMARY).write_text(
                "Implemented.\n", encoding="utf-8")
            (Path(cwd) / "src" / "app.py").write_text(
                "print('changed')\n", encoding="utf-8")
        elif stage == VERIFYING:
            seen = self.calls.count(stage) - 1
            cross.write_json(self.run_dir / conftest.VERIFICATION_RESULT,
                             self.verdicts[min(seen, len(self.verdicts) - 1)])
        return agent_runner.AgentResult(ok=True, result_text=f"{stage} done")


def seed(target_root: Path, durations: list[dict],
         executions: list[dict]) -> None:
    """Write a history the run did not produce, under one segment.

    The tree is created as the run would create it and the files are
    committed there, because a run refuses a dirty tree and the seeding may
    not be what refuses it.
    """
    tree = conftest.worktree_a_run_left(target_root, STORY_ID)
    history = history_dir_of(target_root, STORY_ID)
    for log, records in ((DURATION_LOG, durations),
                         (EXECUTION_LOG, executions)):
        path = history / "seeded" / log
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(record) + "\n" for record in records),
                        encoding="utf-8")
    conftest.commit_setup(tree, "a history this run did not produce")


def run(target_root: Path, harness: Path,
        verdicts: list | None = None) -> tuple[int, Runner, Path]:
    runner = Runner(target_root, verdicts)
    code = story_coordinator.run_story(STORY_ID, harness, target_root, runner)
    return code, runner, conftest.run_dir_for(target_root, STORY_ID)


def lines_of_the_kind(run_dir: Path) -> list[str]:
    return [entry["message"] for entry in history_in(run_dir)
            if entry["event"] == WHOLE_STORY_KIND]


def test_a_fresh_run_over_enough_history_says_the_line_once_at_its_start(
        target_root, harness_root, no_model):
    """The standing claim: one line, carrying its parts, before the run
    has entered a stage, in the run's structured history and in the events
    log a person watches."""
    seed(target_root, seeded_durations(), seeded_executions())
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert no_model.calls == 0

    assert lines_of_the_kind(run_dir) == [SEEDED_LINE]
    assert LINE.match(SEEDED_LINE)
    assert SEEDED_LINE in messages_in(run_dir)

    entries = history_in(run_dir)
    position = [entry["event"] for entry in entries].index(WHOLE_STORY_KIND)
    started = [entry["event"] for entry in entries].index("stage-started")
    assert position < started, "the line came after the run had begun working"


def test_a_run_takes_the_line_over_the_stories_of_the_workflow_it_loaded(
        target_root, harness_root, no_model):
    """The same history with six more completed stories, more recent and far
    longer, run under a workflow with a stage this run's does not declare:
    the run says the line its own workflow's stories give, because it hands
    the derivation the stages of the workflow it loaded. The test above, over
    the seeded stories alone, is the line this one must equal."""
    seed(target_root, seeded_durations() + other_workflows_durations(),
         seeded_executions() + other_workflows_executions())
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert no_model.calls == 0

    assert lines_of_the_kind(run_dir) == [SEEDED_LINE]


def test_a_fresh_run_over_enough_history_states_the_estimate_in_its_header(
        target_root, harness_root, no_model, capsys):
    """The figures the line states reach the run's terminal through the
    entry, not through its words: the entry carries the derivation's two
    figures and its share as fields, and the header the run opens with states
    both figures in the form every duration takes. The control is the same
    run over no history, whose header states neither."""
    expected = story_coordinator.whole_story_estimate(
        reading_over(seeded_durations(), seeded_executions()), STAGE_NAMES)
    assert expected is not None
    figures = (usage_limit_question.how_long(expected.straight_through),
               usage_limit_question.how_long(expected.sent_back))
    seed(target_root, seeded_durations(), seeded_executions())
    capsys.readouterr()

    code, _runner, run_dir = run(target_root, harness_root)

    assert code == 0
    header = "\n".join(conftest.printed_account(capsys.readouterr().out).header)
    [entry] = [entry for entry in history_in(run_dir)
               if entry["event"] == WHOLE_STORY_KIND]
    assert {name: entry.get(name) for name in expected.fields()} == \
        expected.fields()
    assert all(figure in header for figure in figures), header


def test_a_run_over_no_history_states_no_estimate_in_its_header(
        target_root, harness_root, no_model, capsys):
    """The control for the test above: the same derivation's figures, and a
    run over no history at all, whose header — printed all the same — states
    neither."""
    expected = story_coordinator.whole_story_estimate(
        reading_over(seeded_durations(), seeded_executions()), STAGE_NAMES)
    figures = (usage_limit_question.how_long(expected.straight_through),
               usage_limit_question.how_long(expected.sent_back))
    capsys.readouterr()

    code, _runner, _run_dir = run(target_root, harness_root)

    assert code == 0
    header = "\n".join(conftest.printed_account(capsys.readouterr().out).header)
    assert header
    assert not any(figure in header for figure in figures), header


def test_a_run_over_no_history_says_no_such_line(
        target_root, harness_root, no_model):
    """The fallback exercised rather than assumed: no history at all, and
    nothing of the kind anywhere in the stream."""
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert lines_of_the_kind(run_dir) == []
    assert [line for line in messages_in(run_dir) if LINE.match(line)] == []


@pytest.mark.parametrize("thin", ["straight", "sent"])
def test_a_run_whose_history_is_thin_in_either_group_says_no_such_line(
        target_root, harness_root, no_model, thin):
    """A history holding one fewer than the minimum in one group: the run
    says nothing invented. The control is the same run over the full history
    above, which does say it."""
    durations = seeded_durations()
    executions = seeded_executions()
    dropped = list(STRAIGHT_THROUGH if thin == "straight" else SENT_BACK)[0]
    seed(target_root,
         [r for r in durations if r["story_id"] != dropped],
         [r for r in executions if r["story_id"] != dropped])

    code, _, run_dir = run(target_root, harness_root)
    assert code == 0
    assert lines_of_the_kind(run_dir) == []
    assert [line for line in messages_in(run_dir) if LINE.match(line)] == []


def comparable(entries: list[dict]) -> list[tuple]:
    """An event stream with the whole-story line taken out and the
    per-operation clause stripped from what is left.

    Two differences are expected between a run over a seeded history and a
    run over none, and only one of them belongs to this story: the new line,
    and the per-stage estimate a seeded history also establishes, which this
    story leaves exactly as it was. Both are removed here so what remains is
    the routing, which must be identical.
    """
    return [(entry["event"], entry.get("stage"), without_clause(entry["message"]))
            for entry in entries if entry["event"] != WHOLE_STORY_KIND]


def test_a_seeded_history_changes_what_the_run_says_and_not_what_it_does(
        target_root, harness_root, tmp_path, no_model):
    """Two identical runs, one over a seeded history and one over none: the
    same stage sequence, retry count, exit code and recorded status, and an
    event stream that differs only in what is reported.

    The control is that the streams *do* differ before the reports are taken
    out, so the equality after is those reports being the whole difference
    rather than two runs that were identical anyway.
    """
    seeded = tmp_path / "seeded-target"
    shutil.copytree(target_root, seeded, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    seed(seeded, seeded_durations(), seeded_executions())

    plain_code, plain_runner, plain_dir = run(target_root, harness_root)
    seeded_code, seeded_runner, seeded_dir = run(seeded, harness_root)
    assert plain_code == seeded_code == 0
    assert plain_runner.calls == seeded_runner.calls == STAGE_NAMES
    assert no_model.calls == 0

    plain_state = cross.state_of(plain_dir)
    seeded_state = cross.state_of(seeded_dir)
    for key in ("status", "retry_count", "verification_iterations",
                "current_stage"):
        assert plain_state[key] == seeded_state[key], key

    plain = history_in(plain_dir)
    seeded_history = history_in(seeded_dir)
    assert [e["message"] for e in plain] != [e["message"] for e in seeded_history]
    assert comparable(plain) == comparable(seeded_history)
    assert lines_of_the_kind(plain_dir) == []
    assert lines_of_the_kind(seeded_dir) == [SEEDED_LINE]


def test_the_seeded_run_adds_exactly_one_kind_to_the_stream(
        target_root, harness_root, tmp_path, no_model):
    """What the seeded run says that the plain run does not is one kind, and
    it is the one this module names — so the literal above is pinned to the
    behaviour rather than merely agreeing with the schema."""
    seeded = tmp_path / "seeded-target"
    shutil.copytree(target_root, seeded, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    seed(seeded, seeded_durations(), seeded_executions())

    _, _, plain_dir = run(target_root, harness_root)
    _, _, seeded_dir = run(seeded, harness_root)
    plain = {entry["event"] for entry in history_in(plain_dir)}
    added = {entry["event"] for entry in history_in(seeded_dir)} - plain
    assert added == {WHOLE_STORY_KIND}


def test_a_resumed_run_says_no_such_line(target_root, harness_root, no_model):
    """The first entry escalates and says the line, because it is fresh. The
    resume, over the same history and the same workflow, says nothing: it
    would be telling a developer about work already done.

    The escalating entry is the control: the same target, the same seeded
    history, and the line said once — so the resume's silence is the resume
    deciding rather than the history having become too thin.
    """
    seed(target_root, seeded_durations(), seeded_executions())
    code, _, run_dir = run(target_root, harness_root, [failing("first entry")])
    assert code == 2, "the shape was meant to escalate"
    assert cross.state_of(run_dir)["status"] == "escalated"
    assert lines_of_the_kind(run_dir) == [SEEDED_LINE]

    tree = conftest.run_root_for(target_root, STORY_ID)
    (tree / "src" / "app.py").write_text(
        "print('what the developer decided')\n", encoding="utf-8")
    conftest.commit_setup(tree, "what the developer decided to do")

    resumed_code, resumed_runner, _ = run(target_root, harness_root, [PASS])
    assert resumed_code == 0, "the resume was meant to complete"
    assert resumed_runner.calls, "no stage ran, so nothing was resumed"
    assert "resumed" in [entry["event"] for entry in history_in(run_dir)]
    assert lines_of_the_kind(run_dir) == [SEEDED_LINE]


# ==========================================================================
# History an older harness wrote under the working-tree suite run
# ==========================================================================
#
# Until story-286 a stage could declare a suite run in the working tree, and
# its completion carried the suite-run operation and the suite-run-completed
# kind, announced under suite-rerun-started. No run writes any of them now,
# and a repository's committed history still holds them, so each is built
# here as this module's own fixture input, in the shape that history has.

#: The kinds an older harness's working-tree run was announced and completed
#: under. This module's own input, not a vocabulary any run here produces.
OLDER_ANNOUNCEMENT = "suite-rerun-started"
OLDER_COMPLETION = "suite-run-completed"

#: The record an older harness's working-tree run named. Made up here, since
#: nothing compares it with any declaration.
OLDER_RECORD = "an-older-harnesss-suite-record.json"


def an_older_harnesss_suite_run(seconds: float = NESTED_SECONDS) -> list[dict]:
    """The announcement and the completion an older harness's working-tree
    suite run wrote into a run's own history."""
    common = {"stage": FIRST_STAGE, "artifacts": [OLDER_RECORD]}
    return [
        {"sequence": 1, "timestamp": stamp(0), cross.EVENT: OLDER_ANNOUNCEMENT,
         "message": "re-running the suite the stage declares", **common},
        {"sequence": 2, "timestamp": stamp(1), cross.EVENT: OLDER_COMPLETION,
         "message": "the suite run the stage declares passed", **common,
         "operation": INSIDE, "duration_seconds": seconds},
    ]


def test_an_older_harnesss_suite_run_entries_and_record_still_validate():
    """The entries validate against the run's own history schema, and the
    completion still projects into the duration log, as a record of the
    suite-run operation that validates against that log's declaration.

    The control is the same completion under a kind neither schema names,
    which the run's schema refuses and the duration log takes nothing from —
    so the silence above is the kinds still being declared."""
    entries = an_older_harnesss_suite_run()
    run_schema = schema_validator.load_schema("execution-history")
    assert schema_validator.validate(entries, run_schema) == []

    completion = entries[-1]
    declaration = cross.DECLARATIONS[DURATION_LOG]
    record = story_coordinator.history_record(
        completion, [], STORY_ID, declaration)
    assert record is not None
    assert record["operation"] == INSIDE
    assert schema_validator.validate(record, declaration) == []

    unnamed = {**completion, cross.EVENT: "a-kind-this-module-made-up"}
    assert schema_validator.validate([unnamed], run_schema)
    assert story_coordinator.history_record(
        unnamed, [], STORY_ID, declaration) is None


def test_a_story_recorded_with_a_working_tree_suite_run_still_counts_in_its_group():
    """A story whose first stage holds the working-tree run's record is read
    as a story of the loaded workflow: counted straight through, its total
    its stages' alone, because the suite-run operation is read as a check's.

    The control is the same record under an operation the coordinator does
    not name, which is read as a stage the workflow does not have, and the
    story drops out of both groups — so what keeps the story counted is the
    operation being read as no stage."""
    assert INSIDE in story_coordinator.NON_STAGE_OPERATIONS
    story = a_story("story-201", [1200.0], index=0)
    nested = inside(of(story, FIRST_STAGE), NESTED_SECONDS, before_end=60.0)
    totals = totals_of(story + [nested], {"story-201"})
    assert totals.straight_through == [1200.0 + JUDGED]
    assert totals.sent_back == []

    assert ANOTHER_WORKFLOWS_STAGE not in story_coordinator.NON_STAGE_OPERATIONS
    as_a_stage = {**nested, "operation": ANOTHER_WORKFLOWS_STAGE}
    dropped = totals_of(story + [as_a_stage], {"story-201"})
    assert dropped.straight_through == [] and dropped.sent_back == []


def with_older_suite_runs(durations: list[dict],
                          operation: str = INSIDE) -> list[dict]:
    """`durations`, with a working-tree suite run recorded inside the first
    stage of every counted story, as an older harness recorded it."""
    added = []
    for story in sorted(COUNTED):
        first_pass = next(record for record in durations
                          if record["story_id"] == story
                          and record["operation"] == FIRST_STAGE)
        added.append(inside(first_pass, first_pass["duration_seconds"] - 60.0,
                            operation, before_end=30.0))
    return durations + added


def test_a_run_over_history_holding_working_tree_suite_runs_says_the_line_it_said(
        target_root, harness_root, no_model):
    """A fresh run over the seeded history with an older harness's
    working-tree suite run inside every counted story's first stage says the
    line the same history says without them — the stories counted as they
    were, and each minute once.

    The control is the same records under an operation the coordinator does
    not name, read by the same derivation, which counts none of those
    stories and says nothing — so the line the run says is the suite-run
    operation being read as a check's."""
    durations = with_older_suite_runs(seeded_durations())
    seed(target_root, durations, seeded_executions())
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert no_model.calls == 0
    assert lines_of_the_kind(run_dir) == [SEEDED_LINE]

    renamed = with_older_suite_runs(seeded_durations(), ANOTHER_WORKFLOWS_STAGE)
    assert story_coordinator.whole_story_estimate(
        reading_over(renamed, seeded_executions()), STAGE_NAMES) != SEEDED_LINE


# ==========================================================================
# Where the line is declared, and what is a constant
# ==========================================================================


def test_the_kind_is_declared_in_the_runs_own_event_enum():
    run_schema = schema_validator.load_schema("execution-history")
    assert WHOLE_STORY_KIND in \
        run_schema["items"]["properties"][cross.EVENT]["enum"]


def test_the_kind_is_named_by_no_cross_run_logs_enum():
    """A report to a person outlives the run that made it in no durable log:
    what the whole story takes is derived from the records rather than being a
    second record beside them. The control is the same projection against the
    same declaration with the kind added to its enum, which does produce a
    record — so the None is the declaration deciding rather than the
    projection being unable to produce anything at all."""
    declarations = story_coordinator.history_log_declarations()
    assert declarations, "no cross-run log is declared at all"
    for log, declaration in declarations.items():
        assert WHOLE_STORY_KIND not in \
            declaration["properties"][cross.EVENT]["enum"], log
        entry = {"sequence": 1, "timestamp": stamp(0), cross.EVENT: WHOLE_STORY_KIND,
                 "message": SEEDED_LINE}
        for name in declaration.get("required", []):
            entry.setdefault(name, 1.5 if "seconds" in name else f"a {name}")
        assert story_coordinator.history_record(
            entry, [], STORY_ID, declaration) is None, log

        routed = json.loads(json.dumps(declaration))
        routed["properties"][cross.EVENT]["enum"] = [WHOLE_STORY_KIND]
        assert story_coordinator.history_record(
            entry, [], STORY_ID, routed) is not None, log


def emit_sites(source: str, kind: str) -> list[str]:
    """Every `append_event` call in `source` naming `kind` as a literal,
    unparsed. A kind assembled at runtime is refused rather than silently
    dropped, because the scan could not see it."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "append_event"):
            continue
        named = next((kw.value for kw in node.keywords if kw.arg == "kind"), None)
        if named is None:
            continue
        assert isinstance(named, ast.Constant), (
            f"a kind assembled at runtime cannot be checked: {ast.unparse(node)}")
        if named.value == kind:
            found.append(ast.unparse(node))
    return found


def test_the_kind_is_spelled_at_exactly_one_site():
    """One emitter, so the line is said once wherever a run reaches it. The
    control is a planted second emitter, which the same scan reports."""
    assert len(emit_sites(COORDINATOR_SOURCE, WHOLE_STORY_KIND)) == 1

    planted = ('\n\ndef _planted_emitter(run_dir):\n'
               f'    append_event(run_dir, "again", kind="{WHOLE_STORY_KIND}")\n')
    assert len(emit_sites(COORDINATOR_SOURCE + planted, WHOLE_STORY_KIND)) == 2


def guards_around(source: str, kind: str) -> list[list[str]]:
    """For each emitter of `kind`, the tests of the `if` statements enclosing
    it, unparsed, outermost first."""
    tree = ast.parse(source)
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node

    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "append_event"):
            continue
        named = next((kw.value for kw in node.keywords if kw.arg == "kind"), None)
        if not (isinstance(named, ast.Constant) and named.value == kind):
            continue
        tests, walk = [], parents.get(id(node))
        while walk is not None:
            if isinstance(walk, ast.If):
                tests.append(ast.unparse(walk.test))
            walk = parents.get(id(walk))
        found.append(list(reversed(tests)))
    return found


FRESH_RUN_FLAG = "fresh_run"


def test_the_line_is_said_on_a_fresh_run_and_on_no_other():
    """The emitter sits under the flag that says this entry is a fresh run
    rather than a resume, and that flag is the loaded state being absent — so
    the silence holds whichever status a resume resumed from, rather than for
    the one status a run can be driven into here.

    The control is a planted emitter under no such guard, which the same scan
    reports as guarded by nothing.
    """
    [guards] = guards_around(COORDINATOR_SOURCE, WHOLE_STORY_KIND)
    assert FRESH_RUN_FLAG in guards, guards
    assert f"{FRESH_RUN_FLAG} = state is None" in COORDINATOR_SOURCE

    planted = ('\n\ndef _planted_emitter(run_dir):\n'
               f'    append_event(run_dir, "always", kind="{WHOLE_STORY_KIND}")\n')
    assert [] in guards_around(COORDINATOR_SOURCE + planted, WHOLE_STORY_KIND)


def estimate_keys_in(schema: dict) -> list[str]:
    return sorted(key for key in schema.get("properties", {})
                  if "estimate" in key)


def test_the_window_and_the_minimum_are_constants_and_not_configuration():
    """The absence of a key for either figure in the target's own
    configuration schema — with a copy of that schema carrying such a key as
    the control for the absence. What each figure governs is held by the
    window and threshold tests above, which read it off its constant."""
    schema = schema_validator.load_schema("harness-config")
    assert estimate_keys_in(schema) == []
    planted = json.loads(json.dumps(schema))
    planted["properties"]["whole_story_estimate_window"] = {"type": "integer"}
    assert estimate_keys_in(planted) == ["whole_story_estimate_window"]


#: The sentence the duration log's declaration carried before this story, and
#: which the second reader makes untrue.
A_SINGLE_READER = "read by exactly one thing"


def test_the_duration_logs_declaration_no_longer_claims_a_single_reader():
    """It says there are two readers and what the second derives. The control
    is the same check over the declaration with the old sentence put back,
    which reports it — so the absence is the text having changed rather than
    the check looking in the wrong place."""
    declared = schema_validator.load_schema(
        story_coordinator.CROSS_RUN_HISTORY_SCHEMA)
    description = declared["properties"][DURATION_LOG]["description"]

    assert A_SINGLE_READER not in description
    assert "two things" in description
    assert "whole story" in description

    as_it_was = description.replace("read by two things", A_SINGLE_READER)
    assert A_SINGLE_READER in as_it_was, \
        "the control did not reproduce the claim, so the absence proves nothing"


#: The one module outside the coordinator that completes a timed operation:
#: the inspection, whose completion carries an operation of its own.
INSPECTION_SOURCE = Path(story_inspection.__file__).read_text(encoding="utf-8")


def string_constants(source: str) -> dict[str, str]:
    """Every module-level name `source` binds to a string literal."""
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        targets = (node.targets if isinstance(node, ast.Assign)
                   else [node.target] if isinstance(node, ast.AnnAssign)
                   else [])
        value = getattr(node, "value", None)
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                found[target.id] = value.value
    return found


def operation_named(node: ast.expr, constants: dict[str, str], where: str) -> str:
    """The operation `node` names: a literal, or a module constant. One
    assembled at runtime is refused rather than silently dropped, because the
    scan could not see it."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    assert isinstance(node, ast.Name) and node.id in constants, (
        f"an operation assembled at runtime cannot be checked: {where}")
    return constants[node.id]


def timed_outside_a_stage(coordinator: str, inspection: str) -> set[str]:
    """The operations the system times outside a stage, read off the source.

    The operation handed to every `_timing` call in the coordinator, and the
    operation the inspection's completion carries in its own module, which
    takes its constant from the coordinator. A stage's completion names its
    operation through the running stage's name rather than through either,
    so no stage is among them.
    """
    constants = {**string_constants(inspection), **string_constants(coordinator)}
    found: set[str] = set()
    for node in ast.walk(ast.parse(coordinator)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "_timing"):
            continue
        named = (node.args[0] if node.args else
                 next(kw.value for kw in node.keywords if kw.arg == "operation"))
        found.add(operation_named(named, constants, ast.unparse(node)))
    for node in ast.walk(ast.parse(inspection)):
        if isinstance(node, ast.Dict):
            carried = [value for key, value in zip(node.keys, node.values)
                       if isinstance(key, ast.Constant) and key.value == "operation"]
        elif isinstance(node, ast.Call):
            carried = [kw.value for kw in node.keywords if kw.arg == "operation"]
        else:
            continue
        found |= {operation_named(value, constants, ast.unparse(node))
                  for value in carried}
    return found


def test_the_operations_read_as_no_stage_are_the_ones_timed_outside_a_stage():
    """The whole-run total reads every operation outside
    `NON_STAGE_OPERATIONS` as a stage's — it has to, to recognise the stages
    of another workflow and leave that workflow's stories out — and the list
    is written by hand beside the constants it names. A timed check left off
    it would make every story that ran the check look like another
    workflow's, and the line would quietly stop counting newer stories while
    the per-stage estimates carried on. So the list is held to the
    operations the system times outside a stage, read off the source — and
    to one more, which the system no longer times: the suite-run operation,
    whose records an older harness wrote for the working-tree suite run and
    which a repository's history still holds, so the stories they belong to
    stay counted.

    The controls are copies of the coordinator's source: one with a check
    timed under an operation the list does not hold, which the same scan
    reports, and one timing the suite-run operation again, which the same
    scan finds — so its absence from what is timed is the source, not a
    scan that cannot see it.
    """
    listed = story_coordinator.NON_STAGE_OPERATIONS
    timed = timed_outside_a_stage(COORDINATOR_SOURCE, INSPECTION_SOURCE)
    assert timed <= listed
    assert listed - timed == {story_coordinator.SUITE_RUN_OPERATION}

    timed_again = ('\n\ndef _planted_suite_run(run_dir, seconds):\n'
                   '    append_event(run_dir, "ran", kind="note",\n'
                   '                 **_timing(SUITE_RUN_OPERATION, seconds))\n')
    assert listed - timed_outside_a_stage(
        COORDINATOR_SOURCE + timed_again, INSPECTION_SOURCE) == set()

    planted_operation = "a-check-this-module-planted"
    assert planted_operation not in listed
    planted = (f'\n\nPLANTED_OPERATION = "{planted_operation}"\n'
               '\n\ndef _planted_check(run_dir, seconds):\n'
               '    append_event(run_dir, "checked", kind="note",\n'
               '                 **_timing(PLANTED_OPERATION, seconds))\n')
    assert timed_outside_a_stage(COORDINATOR_SOURCE + planted,
                                 INSPECTION_SOURCE) - listed == {planted_operation}


# ==========================================================================
# What may read the figures
# ==========================================================================


def functions_naming(name: str, source: str) -> set[str | None]:
    """The functions whose bodies mention `name`, with None standing for the
    module level."""
    found: set[str | None] = set()

    def visit(node, enclosing):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Name) and child.id == name:
                found.add(enclosing)
            inner = (child.name
                     if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                     else enclosing)
            visit(child, inner)

    visit(ast.parse(source), None)
    return found


#: Each new name, and every function in the coordinator that may mention it.
#: The composition is named by the one announcement site and the pieces by the
#: composition, so no verdict, check, timeout, bound, retry or routing
#: decision can be reading a whole-story figure.
MAY_NAME = {
    "whole_story_estimate": {"run_story"},
    "whole_story_totals": {"whole_story_estimate"},
    "whole_story_run_time": {"whole_story_estimate"},
    "completed_story_ids": {"whole_story_estimate"},
    "execution_log_name": {"completed_story_ids"},
}


@pytest.mark.parametrize("name", sorted(MAY_NAME))
def test_each_whole_story_figure_is_named_only_where_it_may_be(name):
    assert functions_naming(name, COORDINATOR_SOURCE) == MAY_NAME[name]


@pytest.mark.parametrize("name", sorted(MAY_NAME))
def test_the_scan_reports_a_second_reader(name):
    """The control for each absence above: a planted function that routes on
    the figure, which the same scan reports."""
    planted = ('\n\ndef _planted_route(run_dir):\n'
               f'    if {name}(run_dir, "x"):\n'
               '        return "escalate"\n')
    assert functions_naming(name, COORDINATOR_SOURCE + planted) == \
        MAY_NAME[name] | {"_planted_route"}


#: What a second read of the history directory would look like: the reader
#: itself, and the resolver that names a log's files.
A_SECOND_READ = ("read_history", "history_log_files")


def calls_in(source: str, function: str) -> set[str]:
    """The names called inside a named function of `source`."""
    tree = ast.parse(source)
    node = next(found for found in ast.walk(tree)
                if isinstance(found, ast.FunctionDef) and found.name == function)
    return {call.func.id for call in ast.walk(node)
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)}


@pytest.mark.parametrize("function", sorted(MAY_NAME))
@pytest.mark.parametrize("reader", A_SECOND_READ)
def test_the_derivation_makes_no_second_read_of_the_history(function, reader):
    """It is composed from the startup read the run already makes. The
    control is the same scan over a copy of that function with the read
    planted into it, which reports it."""
    assert reader not in calls_in(COORDINATOR_SOURCE, function)

    planted = (f'\n\ndef {function}_probe(directory, config):\n'
               f'    return {reader}(directory, config)\n')
    assert reader in calls_in(COORDINATOR_SOURCE + planted, f"{function}_probe")
