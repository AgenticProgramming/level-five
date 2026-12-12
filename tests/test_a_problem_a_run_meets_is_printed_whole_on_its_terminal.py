"""story-318 (#697) validation: a problem a run meets is printed whole on its
terminal, and is still in its events.log.

Before this story the terminal was a copy of events.log, so a problem a run
wrote only as a note reached the person running the story because every note
was echoed. The run's short account shows no note, so each problem the run
writes as a note is now also printed whole, in the note's own words, on
standard output: an inspection record not written or not committed, a dedupe
that did not run or ran in part, a dedupe query or an item command the tree no
longer names, a kind the tracker reported that the list does not account for,
a brief filed over a terminal failure, a local queue that could not be read, a
findings record that could not be read or left an entry out, a tracker that
could not be asked or was asked in part, the reminder that the cross-run
history holds records past its bound, a repair's own version that could not be
kept, and the In-progress status not sent as a run starts.

Each case here makes the problem happen through the code that meets it —
a whole run, the inspection or the filing that meets it, or the function that
writes it — and reads the note's message twice: in the run's events.log, word
for word, and as a whole line of what was printed on standard output. A site
that went back to writing the note alone leaves the second reading empty, and
the case fails. The outbox sweep's notes, once said only as notes too, are
`tests/test_l5_run_prints_a_short_account_of_a_run.py`'s.

Where the module that owns a problem already builds a driver for it, the case
reuses that driver rather than writing a second. Every word a case selects a
note by is its own input, its driver's — a command's own refusal, a path it
left unchecked, a key it planted — or a name read off the module that declares
it, and the kind a note is written under is read off the coordinator's one
writer of events, never typed.

No model is invoked: every run and inspection goes through a stand-in runner.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pytest

import conftest
import filed_query
import harness_config
import item_update
import story_coordinator
import story_inspection

import test_a_brief_follows_its_story as board
import test_a_damaged_finding_costs_only_itself as damaged
import test_a_failed_dedupe_is_visible as dedupe
import test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision as gap
import test_a_kind_missing_from_the_list_is_tried_as_an_old_name as kinds
import test_a_moved_tracker_command_is_named as moved
import test_a_record_commit_that_fails_is_reported as commits
import test_a_refile_over_a_failure_is_reported as refiles
import test_an_inspection_records_what_it_cost as costed
import test_inspection as inspecting
import test_inspection_findings_reach_the_story as inspected
import test_the_post_story_inspection_reports_its_other_outcomes as reports
from test_a_brief_follows_its_story import harness_root  # noqa: F401 - fixture used by name
from test_an_inspection_records_what_it_cost import (  # noqa: F401 - fixtures used by name
    harness,
    no_model,
)
from test_the_post_story_inspection_reports_its_other_outcomes import (  # noqa: F401
    pre_stage_harness,                                                 # - fixture
)

#: The kind a note is written under: the coordinator's one writer of events
#: writes it where its caller names no kind, read off that writer's signature.
NOTE = inspect.signature(story_coordinator.append_event).parameters["kind"].default

#: What this module's refusing commands say. Its own words, so a note quoting
#: them back is traceable to the command that refused.
QUERY_REFUSED = "xyzzy the tracker would not say what is filed"
BOARD_REFUSED = "xyzzy the board would not take the status"

#: A log of the cross-run history, and how many of its records lie past the
#: bound: this module's own input to the run's end-of-run reminder.
A_LOG = "xyzzy-a-history-log.jsonl"
PAST_THE_BOUND = 3
A_BOUND = 30


# --------------------------------------------------------------------------
# Reading a note twice
# --------------------------------------------------------------------------


@dataclass
class Met:
    """Where a case's run wrote, and the notes it wrote there about the
    problem the case made happen."""

    run_dir: Path
    notes: list[str]


def notes_naming(run_dir: Path, *words: str) -> list[str]:
    """The message of every note the run's history holds that carries each of
    `words`, in the order the run wrote them."""
    return [entry["message"]
            for entry in story_coordinator.load_history(run_dir)
            if entry.get("event") == NOTE
            and all(word in entry.get("message", "") for word in words)]


def said_whole(printed: str, met: Met) -> None:
    """Each of the case's notes is in its run's events.log word for word and
    is a whole line of what was printed on standard output.

    Fails where the case found no note, so a case whose problem never happened
    cannot pass by having nothing to read."""
    assert met.notes, "the case met no problem, so there is nothing to read"
    logged = commits.events_log_lines(met.run_dir)
    lines = printed.splitlines()
    for note in met.notes:
        assert note in logged, (note, logged)
        assert note in lines, (note, printed)


# --------------------------------------------------------------------------
# The cases: each makes one problem happen, through the code that meets it
# --------------------------------------------------------------------------

CASES: dict[str, Callable[..., Met]] = {}


def case(name: str):
    def register(function: Callable[..., Met]) -> Callable[..., Met]:
        CASES[name] = function
        return function
    return register


# The inspection's own record


@case("an inspection record not committed, because it was not written")
def _record_not_written(tmp_path, monkeypatch, request) -> Met:
    """Committed for a story nothing wrote a record for."""
    target = costed.build_target(
        tmp_path / "unrecorded",
        **{story_inspection.MAX_FILES_KEY: costed.ROOMY_CAP})
    run_dir = tmp_path / costed.STORY_ID
    run_dir.mkdir()
    recorded = story_inspection.commit_record(
        run_dir, target, harness_config.load_config(target), costed.STORY_ID)
    assert not recorded.written and recorded.detail, recorded
    return Met(run_dir, notes_naming(run_dir, recorded.detail))


@case("an inspection record written but not committed")
def _record_not_committed(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose record commit a hook refuses, armed by the inspector
    as it is invoked."""
    target = costed.build_target(
        tmp_path / "refused",
        **{story_inspection.MAX_FILES_KEY: costed.ROOMY_CAP})
    arm = tmp_path / "arm-the-hook"
    commits.rejecting_hook(target, arm)
    code, inspector, _runner = costed.narrow_run(
        target, request.getfixturevalue("harness"), monkeypatch,
        act=commits.arming(arm))
    assert code == 0 and inspector.invocations
    run_dir = costed.run_dir_of(target)
    return Met(run_dir, notes_naming(run_dir, commits.HOOK_SAID))


@case("a pre-stage inspection record not written")
def _pre_stage_record_not_written(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose history directory the pre-stage inspection's
    invocation leaves a file, put back before the judging stage."""
    run = reports.pre_stage_run(
        tmp_path, request.getfixturevalue("pre_stage_harness"), "unwritable",
        findings=[inspected.SIBLING_FINDING],
        inspector=reports.BreakingTheHistory,
        runner=reports.RestoringTheHistory)
    assert run.code == 0 and run.inspector.broken is not None
    return Met(run.run_dir, reports.not_written_notes(run))


# Dedupe, in a post-story inspection


@case("a dedupe that did not run")
def _dedupe_did_not_run(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose dedupe query refuses to answer."""
    target = dedupe.target_asking(tmp_path, "with-a-refusing-query",
                                  dedupe.REFUSES)
    code, inspector, _runner = costed.narrow_run(
        target, request.getfixturevalue("harness"), monkeypatch,
        findings=[costed.finding()])
    assert code == 0 and inspector.invocations
    run_dir = costed.run_dir_of(target)
    return Met(run_dir, notes_naming(run_dir, dedupe.THE_TRACKER_REFUSED))


@case("a dedupe that ran in part")
def _dedupe_ran_in_part(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose dedupe query answers for every path but one."""
    target = costed.build_target(tmp_path / "in-part", **{
        story_inspection.MAX_FILES_KEY: costed.ROOMY_CAP,
        **dedupe.query_leaving(tmp_path / "in-part-query",
                               costed.SIBLING_SOURCE)})
    code, inspector, _runner = costed.narrow_run(
        target, request.getfixturevalue("harness"), monkeypatch,
        findings=[costed.finding()])
    assert code == 0 and inspector.invocations
    run_dir = costed.run_dir_of(target)
    return Met(run_dir, notes_naming(run_dir, costed.SIBLING_SOURCE,
                                     conftest.FILED_QUERY_LEFT))


@case("a dedupe query and an item command the tree no longer names")
def _commands_moved(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose own work repoints both commands the run holds."""
    target = moved.moving_target(tmp_path, "whose-commands-moved",
                                 tmp_path / "launched.txt")
    code, inspector, _stages = moved.a_run(
        target, request.getfixturevalue("harness"), monkeypatch,
        moves=moved.THE_STORY_S_OWN_WORK)
    assert code == 0 and inspector.invocations
    run_dir = costed.run_dir_of(target)
    query = notes_naming(run_dir, moved.QUERY_HELD, moved.QUERY_NOW)
    item = notes_naming(run_dir, moved.ITEM_HELD, moved.ITEM_NOW)
    assert query and item, story_coordinator.load_history(run_dir)
    return Met(run_dir, query + item)


@case("a kind the list does not account for, met by an inspection")
def _unaccounted_kind_inspected(tmp_path, monkeypatch, request) -> Met:
    """A post-story inspection whose query reports a finding's twin filed
    under a kind no list names."""
    same = kinds.a_post_story_finding(1)
    other = kinds.a_post_story_finding(2)
    _target, run_dir = kinds.post_story_inspection(
        tmp_path, request.getfixturevalue("harness"), "reports-it", same,
        other, items=[kinds.reported_item(same)])
    return Met(run_dir, notes_naming(run_dir, kinds.GONE, kinds.REPLACES))


# The filing at completion


@case("a brief filed over a terminal failure")
def _refiled_over_a_failure(tmp_path, monkeypatch, request) -> Met:
    """The completion filing, the brief's key driven to failed in the queue
    just before it files."""
    planted: dict = {}
    _target, run_dir = reports.filing_driven(
        tmp_path, request.getfixturevalue("pre_stage_harness"),
        "completion-refile",
        before_filing=refiles.planting(inspected.SIBLING_FINDING, planted))
    assert planted.get("key")
    return Met(run_dir, notes_naming(run_dir, inspected.SIBLING_FINDING["slug"],
                                     planted["key"]))


@case("a local queue that could not be read")
def _queue_unreadable(tmp_path, monkeypatch, request) -> Met:
    """The completion filing, every read of the queue answering that it could
    not be read."""
    refiles.an_unreadable_queue(monkeypatch)
    _target, run_dir = reports.filing_driven(
        tmp_path, request.getfixturevalue("pre_stage_harness"),
        "completion-unreadable")
    return Met(run_dir, notes_naming(run_dir, refiles.UNREADABLE))


@case("a tracker that could not be asked what is filed")
def _tracker_not_asked(tmp_path, monkeypatch, request) -> Met:
    """The completion filing, its query refusing in this module's words."""
    refusing = conftest.shell_command(inspecting.fixture_command(
        tmp_path / "refusing", "cannot-answer.sh",
        f'echo "{QUERY_REFUSED}" >&2\nexit 3\n'))
    _target, run_dir = reports.filing_driven(
        tmp_path, request.getfixturevalue("pre_stage_harness"), "cannot-ask",
        **{filed_query.COMMAND_KEY: refusing})
    return Met(run_dir, notes_naming(run_dir, QUERY_REFUSED))


@case("a tracker asked what is filed in part")
def _tracker_asked_in_part(tmp_path, monkeypatch, request) -> Met:
    """The completion filing, its query answering for every path of the brief
    but one."""
    _target, run_dir = reports.filing_driven(
        tmp_path, request.getfixturevalue("pre_stage_harness"),
        "filing-in-part", findings=(inspected.BOTH_FINDING,),
        **dedupe.query_leaving(tmp_path / "filing-in-part-query",
                               inspected.SIBLING_FILE))
    return Met(run_dir, notes_naming(run_dir, inspected.SIBLING_FILE,
                                     conftest.FILED_QUERY_LEFT))


@case("a kind the list does not account for, met by the filing")
def _unaccounted_kind_filed(tmp_path, monkeypatch, request) -> Met:
    """The completion filing, its query reporting the held brief's twin filed
    under a kind no list names."""
    item = kinds.reported_item(inspected.SIBLING_FINDING, key=kinds.A_TRACKERS_KEY)
    _target, run_dir = reports.filing_driven(
        tmp_path, request.getfixturevalue("pre_stage_harness"), "reports-it",
        **{kinds.COMMAND_KEY: kinds.answering_query(tmp_path, item,
                                                    name="reports-it.sh")})
    return Met(run_dir, notes_naming(run_dir, kinds.GONE, kinds.REPLACES))


# The accounting after a verdict


def _accounted(tmp_path: Path, name: str, damage: Callable[[Path], None]) -> Met:
    """The first verdict's accounting over a findings record `damage` was done
    to once its writer wrote it."""
    run_dir = damaged.fixed.accounting_dir(tmp_path, name, damaged.FOUND,
                                           damaged.OTHER_FOUND)
    damage(run_dir / damaged.FINDINGS_RECORD)
    damaged.fixed.account(run_dir, damaged.SPLITTING)
    return Met(run_dir, notes_naming(run_dir, damaged.FINDINGS_RECORD))


@case("a findings record that left an entry out")
def _findings_left_out(tmp_path, monkeypatch, request) -> Met:
    """An entry beside the two findings that the reading cannot use."""
    return _accounted(tmp_path, "left-out", lambda record: damaged.with_list(
        record, damaged.ROUTED_LIST,
        [damaged.FOUND, damaged.KEEPING_THE_SLUG.apply(damaged.PLANTED_ROUTED),
         damaged.OTHER_FOUND]))


@case("a findings record that could not be read")
def _findings_unreadable(tmp_path, monkeypatch, request) -> Met:
    """The record damaged the first way the filing's own module damages one."""
    how = next(iter(damaged.costs.DAMAGES))

    def damage(record: Path) -> None:
        damaged.costs.leave(record, damaged.costs.done_to(
            how, damaged.costs.FINDINGS_LIST_FIELDS)(record.read_bytes()))
    return _accounted(tmp_path, "unreadable", damage)


# The coordinator's own


@case("a cross-run history holding records past its bound")
def _history_past_its_bound(tmp_path, monkeypatch, request) -> Met:
    """The run's end, after its start counted records past the bound."""
    run_dir = tmp_path / "a-run"
    run_dir.mkdir()
    story_coordinator.set_history_past_bound({A_LOG: PAST_THE_BOUND}, A_BOUND)
    try:
        story_coordinator._report_history_past_bound(run_dir)
    finally:
        story_coordinator.set_history_past_bound({})
    return Met(run_dir, notes_naming(run_dir, A_LOG))


@case("a repair's own version that could not be kept")
def _repair_version_not_kept(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose repair lands on an older line, with a file put where
    the run directory keeps the versions of a repair it undid."""
    def nowhere_to_keep_it(target: Path) -> None:
        (conftest.run_dir_for(target, gap.STORY_ID)
         / story_coordinator.STORY_CODE_UNDONE_DIR).write_text(
            "xyzzy not a directory\n", encoding="utf-8")

    run = gap.drive(tmp_path, "nowhere-to-keep",
                    [gap.standing_verdict(), gap.PASS],
                    repairs=[gap.ON_AN_OLDER_LINE],
                    on_first_entry=nowhere_to_keep_it)
    assert run.code == 0
    return Met(run.run_dir, notes_naming(
        run.run_dir, story_coordinator.STORY_CODE_UNDONE_DIR, gap.CHANGED))


@case("the In-progress status not sent as a run starts")
def _in_progress_not_sent(tmp_path, monkeypatch, request) -> Met:
    """A whole run whose item command refuses every status."""
    target = board.a_target(
        tmp_path, "refusing",
        command=board.exits(tmp_path / "refuses", 3, BOARD_REFUSED))
    assert board.run(target, request.getfixturevalue("harness_root")) == 0
    run_dir = board.run_dir(target)
    return Met(run_dir, notes_naming(run_dir, item_update.IN_PROGRESS))


# --------------------------------------------------------------------------
# The one assertion every case is read by
# --------------------------------------------------------------------------


@pytest.mark.parametrize("problem", list(CASES))
def test_a_problem_a_run_meets_is_a_whole_line_of_standard_output_and_in_events_log(
        problem, tmp_path, monkeypatch, request, capsys):
    """The note the case's problem wrote is in events.log as it always was,
    and is printed on standard output as a line of its own, in exactly the
    words events.log holds: not cut, not indented, not opened with a symbol."""
    capsys.readouterr()
    met = CASES[problem](tmp_path, monkeypatch, request)

    said_whole(capsys.readouterr().out, met)
