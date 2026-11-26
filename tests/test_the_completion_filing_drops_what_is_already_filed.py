"""The filing a run makes at its completion drops what is already filed or
already waiting to be, as every other route that files a brief does.

When a run finishes it files what it found and did not fix as briefs for
later stories. Every other route that files a brief first asks whether the
same brief is already filed — on the tracker, or in this machine's own record
of what it has sent and is waiting to send — and skips it if so. Until
story-251 the filing at a run's completion asked both questions and ignored
both answers, so a brief already filed was queued again and the record of it
overwritten. This module holds the change: every brief that filing is handed
is put to the same check the inspections make, at the moment it files, and a
brief the check finds is reported under the reason an inspection would give.
What it leaves alone is held beside it: a brief whose earlier filing failed
for good is still filed, and marked as filed over that failure; a brief
nothing holds is filed as before; and the check takes no place the severity
floor or the brief cap would have given to another.

The subjects, in the order the criteria state them:

  * **every kind of brief, every source.** The final attempt's held findings,
    the remainder its verdict left, what an earlier entry of a resumed run
    left, and the findings the checking stage raised itself that the run
    left — each against a tracker that reports its key, against this
    harness's record holding it landed, holding it pending in the queue, and
    holding it pending while a sweep is sending it. Each is dropped under the
    reason the inspections use, counted on the completion line, and the
    entry that held it is left byte for byte as it was.
  * **what suppresses nothing.** The same four kinds against a record
    holding the key failed, where the brief is filed over that entry and
    marked so, and against a record holding nothing, where it is filed.
  * **before the floor and the cap.** A brief the check drops takes no place
    under a cap of one and is not reported beneath the floor.
  * **one decision.** The function the inspections decide it in is the one
    the completion filing decides it in: replaced, it is asked by both, and
    replaced by one that holds nothing filed, neither route drops anything.
  * **what is said.** Where a configured query could not answer, the one
    note the filing writes says the tracker's half of the check did not run
    and a brief it filed may already be filed; and the filing's records in
    both history logs carry the fields they carried.

The runs go through the drivers the sibling modules already build: the
pre-stage inspection module's run driver, given a stage runner that plants
the record's state as the run's last verdict is asked for — after every
inspection of the run has read the record and before the filing does; the
checking workflow of the module about a finding reported fixed when a check
fixed it, for a finding the checking stage raises itself; the completion
filing driven directly by the post-story module's driver, for an earlier
entry's findings and for the floor and the cap. Every state is planted
through the queue's own transitions by the helpers the producer, refile and
claim modules already provide. Every drop reason, state and configuration key
is read off the module that declares it.

Every absence asserted here carries a demonstration that it can fail:

  * "the filing wrote nothing into the queue" for a brief the check drops
    sits beside the same kind of brief against a record holding it failed, or
    holding nothing, which the same reading finds written;
  * "the planted entry was left as it was" sits beside the entry held failed,
    which the same filing overwrites;
  * "no drop past the cap" and "nothing beneath the floor" each sit beside
    the same filing over a record holding nothing, which reports one;
  * "neither route dropped it" with the decision replaced sits beside the
    same two routes with the decision in place, which each drop it.

Nothing here reaches a model: the pre-stage inspection module's guard on
`agent_runner.run_agent` is installed for every test.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import filed_query
import inspection
import launching
import outbox
import story_coordinator
import story_inspection

import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_refile_over_a_failure_is_reported as refile
import test_inspection as producer
import test_inspection_findings_reach_the_story as inspected
import test_the_post_story_inspection_reports_its_other_outcomes as reports
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_a_kind_missing_from_the_list_is_tried_as_an_old_name import (
    normalised_events,
)
from test_an_entry_one_sweep_is_filing_is_not_offered_to_another import (
    stranded,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - the guard
    no_model,                                       # that keeps every run here
)                                                   # off a model
from test_one_defect_found_on_several_attempts_is_filed_once import (
    filing_records,
)
from test_the_assist_agent_files_a_brief import entries
from test_the_post_story_inspection_reports_its_other_outcomes import (  # noqa: F401
    pre_stage_harness,
)

COMMAND_KEY = filed_query.COMMAND_KEY
SEVERITIES = sorted(inspected.SEVERITY_ENUM)


def key_of(as_filed: dict) -> str:
    """The key a brief is filed under, through the identity the queue files
    it under and the queue's own derivation."""
    return outbox.identity_key(inspection.identity(as_filed))


# ==========================================================================
# What this harness's record, and the tracker, can hold a brief's key in
# ==========================================================================


class Tracker:
    """A filed-query command this module wrote, whose answer holds nothing
    until it is told what it holds.

    So the inspection a run makes before its verdict, which asks the tracker
    first, hears nothing and routes or holds the finding; and the filing at
    the run's completion, which asks last, hears what the tracker was told in
    between — a brief somebody filed while the run was going.
    """

    def __init__(self, tmp_path: Path, name: str):
        self.document = Path(tmp_path) / "fake-commands" / f"{name}.document"
        self.document.parent.mkdir(parents=True, exist_ok=True)
        self.holds()
        self.command = conftest.shell_command(producer.fixture_command(
            tmp_path, f"{name}.sh",
            f'cat "{launching.posix_path(self.document)}"\n'))

    def holds(self, *keys: str) -> None:
        self.document.write_text(json.dumps({"items": [
            {"key": key, "title": "what the tracker already carries"}
            for key in keys]}), encoding="utf-8")


REPORTED = "reported by the tracker"
HELD_LANDED = "held landed"
HELD_PENDING = "held pending in the queue"
HELD_BY_A_SWEEP = "held pending by a sweep sending it"

#: Each state the check finds a brief in, and the reason the inspections drop
#: a finding under in that state, read off the module that declares it.
STATES = {
    REPORTED: inspection.ALREADY_FILED,
    HELD_LANDED: inspection.ALREADY_FILED_LOCALLY,
    HELD_PENDING: inspection.ALREADY_QUEUED,
    HELD_BY_A_SWEEP: inspection.ALREADY_QUEUED,
}


def holding(state: str, tree: Path, as_filed: dict,
            tracker: Tracker) -> dict[Path, bytes]:
    """Put the brief's key in `state`, through the queue's own transitions
    or the tracker's answer, and return each entry file that now holds it
    with its bytes, so a caller can show the filing left it as it was."""
    queue = outbox.queue_dir(tree)
    if state == REPORTED:
        tracker.holds(key_of(as_filed))
        return {}
    if state == HELD_BY_A_SWEEP:
        key = stranded(queue, inspection.identity(as_filed))
        path = outbox.entry_path(outbox.in_flight_beside(queue), key)
    else:
        planted_as = outbox.LANDED if state == HELD_LANDED else outbox.PENDING
        key = producer.planted(tree, as_filed, planted_as)
        path = outbox.entry_path(producer.directory_for(tree, planted_as), key)
    assert key == key_of(as_filed), (key, as_filed)
    return {path: path.read_bytes()}


# ==========================================================================
# The four kinds of brief the filing is handed
# ==========================================================================


def planting_at_the_last_verdict(plant):
    """The pre-stage inspection module's stage runner, calling `plant` with
    the target as the run's last verdict is asked for: after every inspection
    of the run has read the record, and before the filing at completion
    does."""
    class Planting(inspected.Runner):
        def __call__(self, prompt, *, stage, **keywords):
            if stage == inspected.JUDGING and len(self.verdicts) == 1:
                plant(self.target_root)
            return super().__call__(prompt, stage=stage, **keywords)
    return Planting


def a_run(tmp_path: Path, name: str, plant, config: dict, *,
          findings) -> inspected.Run:
    """One completed run of the pre-stage inspection module's workflow,
    whose one verdict passes and leaves every finding routed to it."""
    target = inspected.build_target(tmp_path / name, **config)
    harness = inspected.materialize(inspected.WORKFLOW,
                                    tmp_path / f"{name}-harness")
    run = inspected.drive(target, harness, tmp_path, findings=findings,
                          verdicts=[inspected.PASS],
                          runner_type=planting_at_the_last_verdict(plant),
                          name=name)
    assert run.code == 0, run.messages
    return run


def held_at_completion(tmp_path, name, plant, config) -> tuple[Path, Path]:
    run = a_run(tmp_path, name, plant, config,
                findings=[inspected.SIBLING_FINDING])
    return run.target, run.run_dir


def left_by_the_verdict(tmp_path, name, plant, config) -> tuple[Path, Path]:
    run = a_run(tmp_path, name, plant, config,
                findings=[inspected.OWN_FINDING])
    return run.target, run.run_dir


def left_by_an_earlier_entry(tmp_path, name, plant,
                             config) -> tuple[Path, Path]:
    """The completion filing driven directly over a run whose current entry
    holds nothing and whose earlier entry held the finding."""
    harness = inspected.materialize(inspected.WORKFLOW,
                                    tmp_path / f"{name}-harness")
    return reports.filing_driven(tmp_path, harness, name, findings=(),
                                 earlier=(inspected.SIBLING_FINDING,),
                                 before_filing=plant, **config)


def raised_by_the_checking_stage(tmp_path, name, plant,
                                 config) -> tuple[Path, Path]:
    """A run whose first verdict repairs the routed finding and one of the
    checking stage's own, and whose returning verification declines that one
    by its key, so the run leaves it to be filed from its classification."""
    target, harness = fixed.fresh(tmp_path, name, config=config)
    run = inspected.drive(
        target, harness, tmp_path, findings=[fixed.FOUND], verdicts=[
            fixed.verdict(repair=[fixed.repair_of(fixed.FOUND), fixed.OWN]),
            every_path.declining(reason=fixed.DECLINE_REASON,
                                 slug=fixed.OWN_SLUG)],
        runner_type=planting_at_the_last_verdict(plant), name=name)
    assert run.code == 0, run.messages
    return run.target, run.run_dir


#: The brief the checking stage's own finding is filed as, worked out by hand
#: from what the checking stage wrote: the classification's slug and
#: category, and the finding's path. The control below files it and reads
#: the key it was filed under, which is what this rests on.
OWN_AS_FILED = {"slug": fixed.OWN_CLASSIFICATION["slug"],
                "category": fixed.OWN_CLASSIFICATION["category"],
                "paths": [fixed.OWN["path"]]}

#: Each kind of brief the filing is handed: how one is made to reach the
#: filing, and what it is filed under.
KINDS = {
    "held for the run's completion": (held_at_completion,
                                      inspected.SIBLING_FINDING),
    "left by the final verdict": (left_by_the_verdict, inspected.OWN_FINDING),
    "left by an earlier entry of a resumed run": (left_by_an_earlier_entry,
                                                  inspected.SIBLING_FINDING),
    "raised by the checking stage itself": (raised_by_the_checking_stage,
                                            OWN_AS_FILED),
}


# ==========================================================================
# Reading a filing back
# ==========================================================================


def filing_entry(run_dir: Path) -> dict:
    """The completion filing's one entry in the run's own history."""
    (entry,) = [one for one in story_coordinator.load_history(run_dir)
                if one["event"] == story_inspection.FILED_EVENT]
    return entry


def clauses(message: str) -> list[str]:
    """The clauses of a line, parted where the line parts them."""
    return message.split("; ")


def counted(message: str, reason: str) -> int:
    """How many the line counts under `reason`, or zero where no clause
    counts any."""
    found = [one for one in clauses(message) if one.startswith(f"{reason}: ")]
    assert len(found) <= 1, message
    return int(found[0].rsplit(": ", 1)[1]) if found else 0


def written_by_the_filing(target: Path) -> list[dict]:
    """The queue entries carrying a whole brief — every field the brief's
    shape requires, which is what a filing writes — as against the bare
    entries the planting helpers leave."""
    return [entry for entry in entries(target)
            if set(producer.BRIEF_REQUIRED) <= set(entry.get("payload", {}))]


def refile_lines(run_dir: Path, slug: str) -> list[str]:
    """The completion filing's lines naming one brief, beside its own."""
    label = refile.label_of(filing_entry(run_dir)["message"])
    return [line for line in refile.lines_naming(
        reports.events_log_lines(run_dir), label, slug)
            if line != filing_entry(run_dir)["message"]]


# ==========================================================================
# Every brief the filing is handed is put to the check
# ==========================================================================


@pytest.mark.parametrize("state", sorted(STATES))
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_brief_already_filed_or_waiting_is_dropped_under_the_inspections_reason(
        tmp_path, kind, state):
    """The tracker reports the brief's key, or this harness's record holds it
    landed, pending in the queue, or pending while a sweep sends it: the
    filing files nothing, counts the brief as one drop under the reason an
    inspection gives for that case, writes nothing into the queue and leaves
    the entry that held it byte for byte as it was. The controls are the
    case below, where the same kind of brief is filed."""
    file_one, as_filed = KINDS[kind]
    tracker = Tracker(tmp_path, "tracker")
    planted: dict = {}
    target, run_dir = file_one(
        tmp_path, "files-one",
        lambda tree: planted.update(holding(state, tree, as_filed, tracker)),
        {COMMAND_KEY: tracker.command})

    said = filing_entry(run_dir)
    assert (said["filed"], said["dropped"]) == (0, 1), said["message"]
    assert counted(said["message"], STATES[state]) == 1, said["message"]
    assert written_by_the_filing(target) == []
    assert (state == REPORTED) == (planted == {}), planted
    for path, before in planted.items():
        assert path.read_bytes() == before, path


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_the_same_brief_held_failed_is_filed_and_marked_and_one_held_nowhere_is_filed(
        tmp_path, kind):
    """A key held failed suppresses nothing: the brief is filed over the
    failed entry, under its key, and the filing names it as filed over a
    terminal failure. A key held nowhere is filed as before, with no such
    line. Both are the controls for the absences above: the same reading of
    the same kind of filing finds a brief written into the queue."""
    file_one, as_filed = KINDS[kind]
    key = key_of(as_filed)
    planted: dict = {}
    target, run_dir = file_one(
        tmp_path, "held-failed",
        lambda tree: planted.update(key=refile.refused_for(tree, as_filed)), {})

    assert planted["key"] == key
    said = filing_entry(run_dir)
    assert (said["filed"], said["dropped"]) == (1, 0), said["message"]
    (entry,) = written_by_the_filing(target)
    assert entry["key"] == key
    assert entry["state"] == outbox.PENDING
    (marked,) = refile_lines(run_dir, as_filed["slug"])
    assert key in marked and outbox.FAILED in marked, marked

    nowhere, nowhere_dir = file_one(tmp_path, "held-nowhere",
                                    lambda tree: None, {})
    said = filing_entry(nowhere_dir)
    assert (said["filed"], said["dropped"]) == (1, 0), said["message"]
    (entry,) = written_by_the_filing(nowhere)
    assert entry["key"] == key
    assert refile_lines(nowhere_dir, as_filed["slug"]) == []


# ==========================================================================
# Before the floor and the cap
# ==========================================================================


#: A second brief beside the change, under a slug of its own, filed beside
#: the first where a case needs two.
ANOTHER = refile.ANOTHER_BESIDE


def test_a_brief_already_queued_takes_no_place_under_the_cap(
        tmp_path, pre_stage_harness):
    """Under a cap of one, the brief already queued is dropped as that and the
    other is filed, and nothing is dropped past the cap. The first carries
    the higher severity, so a cap applied before the check would keep it and
    drop the other. The control is the same filing over a record holding
    nothing, which files the first and drops the other past the cap."""
    first = {**inspected.SIBLING_FINDING, "severity": SEVERITIES[-1]}
    second = {**ANOTHER, "severity": SEVERITIES[0]}
    capped = {inspection.MAX_FINDINGS_KEY: 1}

    target, run_dir = reports.filing_driven(
        tmp_path, pre_stage_harness, "already-queued-under-a-cap",
        findings=(first, second),
        before_filing=lambda tree: producer.planted(tree, first,
                                                    outbox.PENDING),
        **capped)
    said = filing_entry(run_dir)["message"]
    assert counted(said, inspection.ALREADY_QUEUED) == 1, said
    assert counted(said, inspection.PAST_THE_CAP) == 0, said
    assert [one["payload"]["slug"] for one in written_by_the_filing(target)] \
        == [second["slug"]]

    control_target, control_dir = reports.filing_driven(
        tmp_path, pre_stage_harness, "nothing-queued-under-a-cap",
        findings=(first, second), **capped)
    said = filing_entry(control_dir)["message"]
    assert counted(said, inspection.PAST_THE_CAP) == 1, said
    assert counted(said, inspection.ALREADY_QUEUED) == 0, said
    assert [one["payload"]["slug"]
            for one in written_by_the_filing(control_target)] == [first["slug"]]


def test_a_brief_already_queued_is_not_reported_beneath_the_floor(
        tmp_path, pre_stage_harness):
    """Beneath a floor above its severity, the brief already queued is
    reported as already queued and not as beneath the floor. The control is
    the same filing over a record holding nothing, which reports it beneath
    the floor."""
    finding = inspected.SIBLING_FINDING
    assert finding["severity"] < SEVERITIES[-1]
    floored = {inspection.MIN_SEVERITY_KEY: str(SEVERITIES[-1])}

    _target, run_dir = reports.filing_driven(
        tmp_path, pre_stage_harness, "already-queued-beneath-a-floor",
        findings=(finding,),
        before_filing=lambda tree: producer.planted(tree, finding,
                                                    outbox.PENDING),
        **floored)
    said = filing_entry(run_dir)["message"]
    assert counted(said, inspection.ALREADY_QUEUED) == 1, said
    assert counted(said, inspection.BENEATH_THE_FLOOR) == 0, said

    _control, control_dir = reports.filing_driven(
        tmp_path, pre_stage_harness, "nothing-queued-beneath-a-floor",
        findings=(finding,), **floored)
    said = filing_entry(control_dir)["message"]
    assert counted(said, inspection.BENEATH_THE_FLOOR) == 1, said
    assert counted(said, inspection.ALREADY_QUEUED) == 0, said


# ==========================================================================
# One decision, for the inspections and the completion filing
# ==========================================================================


def an_inspection_over(tmp_path: Path, name: str, finding: dict):
    """One broad inspection of `finding` over a record holding it pending."""
    target = producer.target_repository(tmp_path, name=name)
    producer.planted(target, finding, outbox.PENDING)
    return producer.inspecting(tmp_path, target=target,
                               act=producer.writes(finding))


def a_completion_filing_over(tmp_path: Path, harness: Path, name: str) -> Path:
    """One completion filing of the held finding over a record holding it
    pending; its run directory."""
    _target, run_dir = reports.filing_driven(
        tmp_path, harness, name,
        before_filing=lambda tree: producer.planted(
            tree, inspected.SIBLING_FINDING, outbox.PENDING))
    return run_dir


def test_the_inspections_and_the_completion_filing_decide_it_in_one_function(
        tmp_path, pre_stage_harness, monkeypatch):
    """`inspection.already_filed`, wrapped so each question put to it is
    recorded: an inspection asks it and drops the finding it holds pending,
    and the completion filing then asks it and drops its brief. Replaced by
    one that holds nothing filed, neither route drops what it holds pending —
    so neither decides it anywhere else."""
    finding = producer.brief(slug="the-one-both-routes-meet")
    asked: list = []
    deciding = inspection.already_filed

    def recording(*arguments, **keywords):
        asked.append(arguments)
        return deciding(*arguments, **keywords)

    monkeypatch.setattr(inspection, "already_filed", recording)
    found = an_inspection_over(tmp_path, "the-inspection-meets-it", finding)
    assert finding["slug"] in found.detail(inspection.ALREADY_QUEUED)
    by_the_inspection = len(asked)
    assert by_the_inspection, "the inspection never asked"
    run_dir = a_completion_filing_over(tmp_path, pre_stage_harness,
                                       "the-filing-meets-it")
    assert counted(filing_entry(run_dir)["message"],
                   inspection.ALREADY_QUEUED) == 1
    assert len(asked) > by_the_inspection, "the filing never asked"

    monkeypatch.setattr(inspection, "already_filed",
                        lambda *arguments, **keywords: None)
    unfound = an_inspection_over(tmp_path, "the-inspection-is-told-nothing",
                                 finding)
    assert unfound.filed_slugs == [finding["slug"]], unfound.report.dropped
    told_nothing = a_completion_filing_over(tmp_path, pre_stage_harness,
                                            "the-filing-is-told-nothing")
    said = filing_entry(told_nothing)
    assert (said["filed"], said["dropped"]) == (1, 0), said["message"]


# ==========================================================================
# What the filing says, and what it records
# ==========================================================================


def test_a_tracker_that_could_not_answer_is_said_to_leave_its_half_undone(
        tmp_path, pre_stage_harness):
    """One line more than a filing whose query answered, and that one line
    says the tracker's half of the check did not run, so a brief the filing
    filed may already be filed; the brief is still filed. The answered
    filing is the control, whose lines say neither."""
    failing = tmp_path / "failing"
    failing.mkdir()
    target, run_dir = reports.filing_driven(
        tmp_path, pre_stage_harness, "cannot-ask",
        **{COMMAND_KEY: producer.failing_query(failing)})
    answering, answering_dir = reports.filing_driven(
        tmp_path, pre_stage_harness, "can-ask",
        **{COMMAND_KEY: producer.answering_query(tmp_path, name="answers.sh")})

    said = normalised_events(run_dir, target)
    heard = normalised_events(answering_dir, answering)
    extra = [line for line in said if line not in heard]
    assert len(said) == len(heard) + 1, (said, heard)
    assert len(extra) == 1, extra
    for statement in ("did not run", "may already be filed"):
        assert statement in extra[0], extra
        assert not any(statement in line for line in heard), heard
    assert len(written_by_the_filing(target)) == 1


def history_entry(run: inspected.Run, kind: str) -> dict:
    (entry,) = [one for one in story_coordinator.load_history(run.run_dir)
                if one["event"] == kind]
    return entry


def test_the_filing_records_carry_the_fields_they_carried_after_the_check_drops(
        tmp_path):
    """A filing whose check dropped the brief the tracker reported, and one
    whose check dropped nothing: in both logs — the filing's entry in the
    run's own history and its record in the cross-run log — the records of
    the first carry exactly the fields of the second. That a filing's own
    history entry carries none of the inspection's fields is held by
    test_the_filing_event_is_neither_an_inspection_nor_an_accounting in
    tests/test_one_defect_found_on_several_attempts_is_filed_once.py."""
    tracker = Tracker(tmp_path, "tracker")
    dropped = a_run(tmp_path, "the-check-drops-it",
                    lambda tree: tracker.holds(
                        key_of(inspected.SIBLING_FINDING)),
                    {COMMAND_KEY: tracker.command},
                    findings=[inspected.SIBLING_FINDING])
    other = Tracker(tmp_path, "another-tracker")
    filed = a_run(tmp_path, "the-check-finds-nothing", lambda tree: None,
                  {COMMAND_KEY: other.command},
                  findings=[inspected.SIBLING_FINDING])

    dropped_entry = history_entry(dropped, story_inspection.FILED_EVENT)
    filed_entry = history_entry(filed, story_inspection.FILED_EVENT)
    assert counted(dropped_entry["message"], inspection.ALREADY_FILED) == 1
    assert filed_entry["filed"] == 1
    assert set(dropped_entry) == set(filed_entry)

    (dropped_record,) = filing_records(dropped)
    (filed_record,) = filing_records(filed)
    assert set(dropped_record) == set(filed_record)
