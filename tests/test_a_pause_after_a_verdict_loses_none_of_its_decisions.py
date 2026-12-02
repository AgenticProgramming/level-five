"""Independent validation for story-244: a run paused after a verdict resumes
with the inspection and every decision already made, and only a pause before
the first verdict makes the inspection again.

Before the verifier judges a story, a separate inspection reviews the change,
and after each verdict the run writes a decisions record saying what became of
each finding: fixed by a pass, declined with a reason, dropped as not worth
filing, or — for a problem the verifier raised itself — left for the backlog. A
run that paused for a lapsed login or for spent capacity used to set both
records aside whenever it resumed at the verifier, and inspect again. That is
right on the verifier's first look, where the pause may have cut the
inspection off. On a later look — the one a repair or correction pass sends the
run back to — it lost every decision already made: the resumed verdict was
taken for the attempt's first, so a fixed finding was filed as a brief and a
decline's reason was lost. The resume now keeps the records once the attempt's
decisions record exists, and sets them aside as before where it does not.

This module holds that, with every stage name, artifact name and ordinal read
off the workflow it builds:

  * **a pause on a returning verification loses no decision** — the resumed
    run files the same briefs, and its completion report says the same of each
    finding, as the same run unpaused, through a repair pass and through a
    correction pass, under a lapsed login and spent capacity, resumed in a
    fresh process and waited out in place; the inspection is not made again,
    and the inspected stage is handed the record it would have been handed;
  * **a pause on the first look still makes the inspection again**, under
    every kind of pause, and loses nothing by it;
  * **a resume naming a stage of its own keeps the records too** — paused at
    the inspected stage and resumed earlier with `--stage`, or paused where a
    pass re-entered and resumed at the inspected stage;
  * **what the decisions record says does not decide it** — one saying nothing
    and one nothing can parse keep the records alike, and the one nothing can
    parse is met by the resumed verdict, which keeps it aside itself;
  * **events.log says which**, kept or set aside;
  * **a decisions record that cannot be written is reported** on stderr and in
    events.log as a note carrying the operating system's error, no line claims
    it was written, the cross-run inspection log gains no accounting record
    for it, and the run routes, ends and exits as it would have;
  * **an escalated resume after a kept pause carries every record** into the
    entry it archives.

The runs are driven through
`tests/test_a_paused_run_is_inspected_again_on_resume.py`'s story driver,
stopping runner and lapsing Inspector, on the workflow
`tests/test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it.py`
builds — the inspection fixture's, with a repair pass beside its correction
pass — and are read back through the readers the accounting's own tests use.
Where a case asks whether the inspection was made again, the Inspector's second
reading differs from its first, so a stage handed the second was handed a
reading no unpaused run makes; where a case shows a loss, the two readings are
alike, so the loss is the decisions' alone.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "the resumed run files and reports what the unpaused run does" beside the
    identical story whose decisions record is taken away between the
    processes — which leaves the resume where it stood before this story — and
    where the same comparison reports the loss;
  * "the inspection is not made again and nothing is set aside" beside the
    identical story paused on the first look, which is inspected again with its
    first reading kept beneath the run directory, and beside the identical
    story whose decisions record is taken away, which is too;
  * "the kept note names no set-aside" and "the set-aside note names no
    decisions record" beside each other's note, which names what the other
    does not;
  * "no line says the decisions were recorded" and "the inspection log gains
    no record" beside the same run with the write working, whose lines say so
    and whose log holds a record for each, and "no failure is reported" in
    that run beside the faulted run, which reports one.

Nothing here reaches a model and nothing here sleeps: the capacity wait is
handed the story driver's recorder in place of a sleep, and the capacity
module's fixed clock in place of the wall clock, with every reset set against
it, so a pause waited out in place is waited out however loaded the machine is.
"""
from __future__ import annotations

import errno
import inspect
import json
import os
from pathlib import Path

import pytest

import atomic_write
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_paused_run_is_inspected_again_on_resume as paused
import test_capacity_pause as capacity
import test_inspection_findings_reach_the_story as inspected
from test_a_run_whose_agent_cannot_log_in_pauses import (
    failed,
    logged_out,
    out_of_capacity,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)


# --------------------------------------------------------------------------
# The workflow, and the names and ordinals read off it
# --------------------------------------------------------------------------


WORKFLOW = fixed.checking_workflow()
STAGES = [stage["name"] for stage in WORKFLOW["stages"]]
JUDGE = next(stage for stage in WORKFLOW["stages"] if stage.get("inspection"))
INSPECTED = JUDGE["name"]
ARTIFACT = JUDGE["inspection"]["result"]

#: Where each pass re-enters: a repair pass at the stage its findings' category
#: routes to, a correction pass at the stage its declaration names.
REPAIR_ENTRY = JUDGE["on_failure"]["retry_routing"][fixed.CATEGORY]["stage"]
CORRECTION_ENTRY = JUDGE["correction_pass"]["stage"]


def back_at_the_inspected_stage(after: int, entry: str) -> int:
    """The ordinal of the inspected stage's next entry, once a pass routed by
    the invocation numbered `after` re-enters at `entry`."""
    return after + 1 + STAGES.index(INSPECTED) - STAGES.index(entry)


#: The zero-based ordinal of each invocation a case below stops, counted off
#: the definition: the inspected stage's first entry, which is its first look;
#: the stage the repair pass re-enters, and the inspected stage it returns to;
#: and the stage the correction pass that verification routes re-enters, and
#: the inspected stage that pass returns to.
FIRST_LOOK = STAGES.index(INSPECTED)
REPAIR_REENTRY = FIRST_LOOK + 1
REPAIR_RETURN = back_at_the_inspected_stage(FIRST_LOOK, REPAIR_ENTRY)
CORRECTION_REENTRY = REPAIR_RETURN + 1
CORRECTION_RETURN = back_at_the_inspected_stage(REPAIR_RETURN, CORRECTION_ENTRY)

#: Every entry to the inspected stage an unpaused run makes, in order.
LOOKS = [FIRST_LOOK, REPAIR_RETURN, CORRECTION_RETURN]

#: The records the attempt's inspection and verdicts leave, each named by the
#: function that writes the name. Every case below stays on the first attempt.
FINDINGS_RECORD = story_inspection.findings_artifact_file(ARTIFACT, 1)
DECISIONS_RECORD = story_inspection.accounting_artifact_file(ARTIFACT, 1)
HELD_RECORD = story_inspection.held_artifact_file(ARTIFACT, 1)


# --------------------------------------------------------------------------
# The readings and the verdicts
# --------------------------------------------------------------------------


def about_the_change(slug: str, marker: str) -> dict:
    """A finding the inspection routes to the story, naming the workflow these
    runs execute: an inspection drops a finding naming a workflow the harness
    does not define."""
    return {**inspected.finding(slug, [inspected.CHANGED_FILE], marker),
            "workflow": fixed.WORKFLOW_NAME}


REPAIRED = about_the_change(
    "zzz-kept-repaired", "MARKER-KEPT-REPAIRED the helper misses a case")
CORRECTED = about_the_change(
    "zzz-kept-corrected", "MARKER-KEPT-CORRECTED the docstring is stale")
DECLINED = about_the_change(
    "zzz-kept-declined",
    "MARKER-KEPT-DECLINED the fix needs a choice the plan leaves open")
DROPPED = about_the_change(
    "zzz-kept-dropped", "MARKER-KEPT-DROPPED a stray comma in a comment")
BESIDE = {**inspected.finding("zzz-kept-beside", [inspected.SIBLING_FILE],
                              "MARKER-KEPT-BESIDE the file beside the change"),
          "workflow": fixed.WORKFLOW_NAME}

#: The Inspector's reading of the change: the findings routed to the story, one
#: for each decision the verdicts below make, and one held for the run's
#: completion. The record the inspected stage is handed carries the routed ones.
ROUTED = [REPAIRED, CORRECTED, DECLINED, DROPPED]
READING = (*ROUTED, BESIDE)

#: A second reading no unpaused run makes, so a stage handed it was handed an
#: inspection made again.
AGAIN = (about_the_change(
    "zzz-read-again",
    "MARKER-READ-AGAIN a reading only an inspection made again makes"),)

#: The verifier's own finding, carrying a slug and the classification a brief
#: is filed from — the fixed-finding module's.
OWN_SLUG = fixed.OWN_SLUG

DECLINE_REASON = fixed.DECLINE_REASON
DROP_WORDS = fixed.DROP_WORDS
DROP_REASON = "MARKER-KEPT-DROP-REASON nothing a reader of the code would notice"
OWN_REASON = ("MARKER-KEPT-OWN-REASON the other helper's case needs a choice "
              "the plan leaves open")

#: The first verdict repairs one routed finding and one of the verifier's own,
#: declines one with a reason, judges one not worth filing and says nothing of
#: the fourth — and routes a repair pass.
REPAIRING = fixed.verdict(
    repair=[fixed.repair_of(REPAIRED), fixed.OWN],
    decline=[{"slug": DECLINED["slug"], "reason": DECLINE_REASON},
             {"slug": DROPPED["slug"], "reason": DROP_REASON,
              "not_worth_filing": DROP_WORDS}])

#: The verification the repair pass returns to corrects the finding the first
#: verdict said nothing of, and declines the verifier's own by its slug, leaving
#: it for the backlog — and routes a correction pass.
CORRECTING = fixed.verdict(
    correct=[fixed.correction_of(CORRECTED)],
    decline=[{"slug": OWN_SLUG, "reason": OWN_REASON}])

#: The verification the correction pass returns to names nothing, so every
#: earlier decision stands only if it is still on record when that verdict is
#: accounted.
VERDICTS = (REPAIRING, CORRECTING, inspected.PASS)


def copied(one: dict) -> dict:
    """A verdict no other run shares, so nothing a run does to it reaches the
    next."""
    return json.loads(json.dumps(one))


# --------------------------------------------------------------------------
# The pauses, the stories and the readers
# --------------------------------------------------------------------------


#: Each kind of pause, as the stop the stopped invocation returns and whether
#: the process then ends — so a second process resumes the run — rather than
#: waiting the stop out in place. A lapsed login always ends it; spent capacity
#: ends it where no reset is known, and is waited out where the reset falls
#: inside the bound the target is configured with.
PAUSES = {
    "a lapsed login, resumed in a fresh process": (logged_out, True),
    "spent capacity, resumed in a fresh process":
        (lambda: out_of_capacity(None), True),
    "spent capacity, waited out in place":
        (lambda: out_of_capacity(capacity.INSIDE_THE_BOUND), False),
}

#: The two returning verifications a pause can land on.
RETURNS = {
    "the verification a repair pass returned to": REPAIR_RETURN,
    "the verification a correction pass returned to": CORRECTION_RETURN,
}


@pytest.fixture
def harness(tmp_path) -> Path:
    """The workflow written where a run finds it, with the templates that
    render the repair pass record, as the fixed-finding module's runs have it.
    """
    built = inspected.materialize(WORKFLOW, tmp_path / "kept-decisions-harness",
                                  rules=decided.RULES)
    for stage in WORKFLOW["stages"]:
        (built / "prompts" / stage["prompt"]).write_text(
            decided.PROMPTS[stage["name"]], encoding="utf-8")
    return built


@pytest.fixture
def story(tmp_path, harness):
    """A builder, so one case can hold a story and its control side by side.
    Each story has a target of its own, configured with the capacity module's
    bound so a capacity stop with a reset inside it is waited out in place."""
    def make(name: str, *, stops=None, readings=(READING, READING)) -> paused.Story:
        target = inspected.build_target(
            tmp_path / name, workflow=fixed.WORKFLOW_NAME,
            max_pause_wait_seconds=capacity.PAUSE_BOUND)
        return paused.Story(target, harness, tmp_path / f"{name}-journal.txt",
                            readings=list(readings),
                            verdicts=[copied(one) for one in VERDICTS],
                            stops=stops)
    return make


def completed(subject: paused.Story) -> inspected.Run:
    """The story's one process, which ran to completion."""
    run = subject.run()
    assert run.code == 0, run.messages
    return run


def paused_then_resumed(subject: paused.Story, *, fresh: bool = True,
                        start_stage: str | None = None,
                        between=None) -> inspected.Run:
    """The story driven to its end through one pause.

    Where the pause ends the process: a first process that pauses, `between`
    applied to what it left, and a second that resumes — at `start_stage` where
    one is named, as `l5-run --stage` does. Where the pause is waited out: the
    one process, which waited once, in pieces, for the whole wait — exactly the
    offset to the reset and the margin after it, since the stop's reset and the
    run's clock are the capacity module's fixed `NOW` rather than a real clock
    a loaded machine can carry past the reset before the run decides.
    """
    first = subject.run()
    if not fresh:
        assert subject.slept
        assert sum(subject.slept) == float(capacity.INSIDE_THE_BOUND
                                           + capacity.MARGIN)
        assert first.code == 0, first.messages
        return first
    assert first.code == story_coordinator.PAUSE_EXIT_CODE, first.messages
    if between is not None:
        between(first)
    resumed = subject.run(start_stage)
    assert resumed.code == 0, resumed.messages
    return resumed


def take_the_decisions_record_away(run: inspected.Run) -> None:
    """Remove the attempt's decisions record between the processes, as a write
    that failed would have left it. Nothing at that name then tells the resume
    a verdict was made, which is where every resume stood before this story."""
    record = run.run_dir / DECISIONS_RECORD
    assert record.is_file()
    record.unlink()


def handed(subject: paused.Story) -> list[dict]:
    """The inspection record each entry to the inspected stage was handed, in
    order, a stopped entry included. Decoded as the first value under the
    findings label, because these templates render the repair pass record after
    it."""
    decoder = json.JSONDecoder()
    return [decoder.raw_decode(inspected.rendered_findings(prompt).strip())[0]
            for prompt in subject.runner.prompts.get(INSPECTED, [])]


def what_became(run: inspected.Run) -> dict:
    """What the run filed and what its completion report says became of each
    finding: every brief its queue holds, whole, and each clause of the
    report's account, as slug to the ground the clause states for it."""
    report = reported.report_of(run)
    return {
        "filed": sorted(json.dumps(entry["payload"], sort_keys=True)
                        for entry in run.queue),
        "account": {clause: reported.named_in(report, clause)
                    for clause in reported.CLAUSES},
    }


def filed(run: inspected.Run) -> list[str]:
    """The slug of every brief the run's queue holds."""
    return sorted(entry["payload"]["slug"] for entry in run.queue)


def set_aside_dir(run: inspected.Run) -> Path:
    """Where a paused resume's first set-aside goes, named by the coordinator's
    own function."""
    return story_coordinator.set_aside_dir(run.run_dir, 1)


def nothing_set_aside(run: inspected.Run) -> bool:
    """No copy of any of the attempt's records beneath the run directory, and
    no set-aside directory."""
    return (not set_aside_dir(run).exists()
            and all(paused.kept_copies(run, name) == []
                    for name in (FINDINGS_RECORD, DECISIONS_RECORD, HELD_RECORD)))


# --------------------------------------------------------------------------
# A pause on a returning verification loses no decision
# --------------------------------------------------------------------------


@pytest.mark.parametrize("pause", list(PAUSES))
@pytest.mark.parametrize("returning", list(RETURNS))
def test_a_pause_on_a_returning_verification_files_and_reports_what_the_unpaused_run_does(
        story, returning, pause):
    """The first verdict repairs a finding and one of the verifier's own,
    declines one with a reason and drops one; the verification its repair pass
    returns to corrects another and leaves the verifier's own for the backlog;
    the verification the correction pass returns to names nothing. The pause
    lands on one of the two returning verifications.

    The resumed run files exactly the briefs the unpaused run files, and its
    completion report says exactly what the unpaused run's says of each
    finding: the repaired and the corrected finding are named as repaired and
    are not filed, the declined one is filed and named with its reason, the
    dropped one is named among the discarded and is not filed, and the
    verifier's own is filed and named with the reason it was left for. The
    repaired finding and the dropped one are left unnamed by every
    verification after the first, which is where a lost decision showed: a
    resumed verdict taken for the first files both. The inspection is not
    made again, nothing is set aside, and every entry to the inspected stage
    is handed the record the unpaused run's entries are — the stopped entry
    and the one resuming it alike.

    The controls are the next two cases: the same comparison reports the loss
    when the decisions record is taken away, and the same counts report a
    second inspection and a kept copy on a pause at the first look.
    """
    stop, fresh = PAUSES[pause]
    stopped = RETURNS[returning]
    unpaused = story("unpaused")
    unpaused_run = completed(unpaused)
    subject = story("paused", stops={stopped: stop()}, readings=(READING, AGAIN))
    resumed = paused_then_resumed(subject, fresh=fresh)

    assert what_became(resumed) == what_became(unpaused_run)

    account = what_became(resumed)["account"]
    assert set(account["repaired"]) == {REPAIRED["slug"], CORRECTED["slug"]}
    assert account["backlog"][DECLINED["slug"]] == DECLINE_REASON
    assert account["backlog"][OWN_SLUG] == OWN_REASON
    assert account["discarded"] == {DROPPED["slug"]: DROP_WORDS}
    assert filed(resumed) == sorted([DECLINED["slug"], OWN_SLUG, BESIDE["slug"]])

    assert len(subject.inspector.invocations) == 1
    assert len(unpaused.inspector.invocations) == 1
    assert nothing_set_aside(resumed)

    looks = handed(subject)
    at = LOOKS.index(stopped)
    assert looks[at + 1] == looks[at]
    assert looks[:at] + looks[at + 1:] == handed(unpaused)
    assert looks[-1]["findings"] == ROUTED


@pytest.mark.parametrize("returning", list(RETURNS))
def test_the_comparison_reports_a_resume_that_lost_the_earlier_decisions(
        story, returning):
    """The control for the comparison above: the identical story, paused by a
    lapsed login on the same returning verification, whose decisions record is
    taken away between the processes — which leaves the resume where it stood
    before this story. Its Inspector reads the same findings both times, so
    what changes is the decisions alone.

    The resume sets the records aside and inspects again, the resumed verdict
    is taken for the attempt's first, and the same comparison reports the
    difference: the finding the first verdict repaired and the one it dropped
    are both filed, and the report no longer names the repair.
    """
    unpaused_run = completed(story("unpaused"))
    subject = story("lost", stops={RETURNS[returning]: logged_out()})
    lost = paused_then_resumed(subject, between=take_the_decisions_record_away)

    assert what_became(lost) != what_became(unpaused_run)
    assert {REPAIRED["slug"], DROPPED["slug"]} <= set(filed(lost))
    assert REPAIRED["slug"] not in what_became(lost)["account"]["repaired"]
    assert len(subject.inspector.invocations) == 2
    assert len(paused.kept_copies(lost, FINDINGS_RECORD)) == 1


@pytest.mark.parametrize("pause", list(PAUSES))
def test_a_pause_on_the_first_look_makes_the_inspection_again_and_loses_nothing(
        story, pause):
    """The pause lands on the inspected stage's first entry, before any verdict
    of the attempt, where it may have cut the inspection off. The resume sets
    the attempt's records aside beneath the run directory and the inspection is
    made again before the stage runs — in a fresh process and waited out in
    place alike — and, since nothing had been decided, the run files and
    reports exactly what the unpaused run does.

    This is also the control for the absences the case above asserts: the same
    counts read a second inspection and a kept copy here.
    """
    stop, fresh = PAUSES[pause]
    unpaused_run = completed(story("unpaused"))
    subject = story("first-look", stops={FIRST_LOOK: stop()})
    resumed = paused_then_resumed(subject, fresh=fresh)

    assert len(subject.inspector.invocations) == 2
    [kept] = paused.kept_copies(resumed, FINDINGS_RECORD)
    assert kept.is_relative_to(set_aside_dir(resumed))
    assert not nothing_set_aside(resumed)
    assert what_became(resumed) == what_became(unpaused_run)


# --------------------------------------------------------------------------
# A resume naming a stage of its own
# --------------------------------------------------------------------------


#: The two resumes naming a stage of their own, each as the invocation a lapsed
#: login stops and the stage `--stage` names: a run paused at the inspected
#: stage after a verdict and resumed at the workflow's first stage, which runs
#: forward within the attempt to the inspected stage; and a run paused at the
#: stage a correction pass re-entered and resumed at the inspected stage.
NAMED_STAGES = {
    "paused at the inspected stage and resumed earlier":
        (REPAIR_RETURN, STAGES[0]),
    "paused where a pass re-entered and resumed at the inspected stage":
        (CORRECTION_REENTRY, INSPECTED),
}


@pytest.mark.parametrize("resume", list(NAMED_STAGES))
def test_a_resume_naming_a_stage_keeps_the_records_once_a_verdict_is_on_record(
        story, resume):
    """Either stage — the one the run paused at, or the one `--stage` names —
    is enough to have the records set aside on the attempt's first look; once
    a verdict of the attempt is on record, neither is. The run reaches the
    inspected stage with the record from before the pause, which is what an
    unpaused later look has: no inspection is made again, nothing is set
    aside, and every entry to the inspected stage is handed the first reading.

    The control is the identical story whose decisions record is taken away
    between the processes: the same resume sets the records aside, inspects
    again, and hands the inspected stage the second reading.
    """
    stopped, start = NAMED_STAGES[resume]
    subject = story("named", stops={stopped: logged_out()},
                    readings=(READING, AGAIN))
    resumed = paused_then_resumed(subject, start_stage=start)

    assert len(subject.inspector.invocations) == 1
    assert nothing_set_aside(resumed)
    looks = handed(subject)
    assert all(one == looks[0] for one in looks)
    assert looks[-1]["findings"] == ROUTED

    control = story("named-with-no-verdict-on-record",
                    stops={stopped: logged_out()}, readings=(READING, AGAIN))
    resumed_there = paused_then_resumed(control, start_stage=start,
                                        between=take_the_decisions_record_away)
    assert len(control.inspector.invocations) == 2
    assert len(paused.kept_copies(resumed_there, FINDINGS_RECORD)) == 1
    assert handed(control)[-1]["findings"] == list(AGAIN)


# --------------------------------------------------------------------------
# What the decisions record says does not decide it
# --------------------------------------------------------------------------


#: What the decisions record might say when the run resumes.
DECISIONS_SAYING = {
    "nothing was decided": json.dumps({}),
    "nothing anything can parse": "{ this record was cut off mid-write",
}


def reads_as_a_record(text: str) -> bool:
    """Whether `text` parses to a JSON object — a record a verdict reads,
    rather than a file it cannot."""
    try:
        return isinstance(json.loads(text), dict)
    except ValueError:
        return False


@pytest.mark.parametrize("says", list(DECISIONS_SAYING.values()),
                         ids=list(DECISIONS_SAYING))
def test_what_the_decisions_record_says_does_not_decide_whether_the_records_are_kept(
        story, says):
    """The decisions record is replaced between the two processes by one saying
    something else. Whatever it says, the resume keeps the attempt's findings
    record and held findings where they are and the inspection is not made
    again — so the resume asks only whether the record is there, and opened
    nothing to decide: a resume that read the record would have found no
    verdict in either, since one records nothing decided and the other cannot
    be read at all.

    What the record says is met by the resumed verdict instead, which reads it
    as every verdict does. The one recording nothing is a record, which that
    verdict amends where it stands, so nothing at all is set aside. The one
    nothing can parse is kept aside by that verdict, unchanged and alone, in
    the first set-aside directory — the first, because the resume set nothing
    aside before it.

    The control is the identical story whose decisions record is taken away
    instead: the same counts read a second inspection and a kept copy.
    """
    def replace(run: inspected.Run) -> None:
        record = run.run_dir / DECISIONS_RECORD
        assert record.is_file()
        record.write_text(says, encoding="utf-8")

    subject = story("replaced", stops={REPAIR_RETURN: logged_out()},
                    readings=(READING, AGAIN))
    resumed = paused_then_resumed(subject, between=replace)

    assert len(subject.inspector.invocations) == 1
    assert paused.kept_copies(resumed, FINDINGS_RECORD) == []
    assert paused.kept_copies(resumed, HELD_RECORD) == []
    looks = handed(subject)
    assert all(one == looks[0] for one in looks)
    assert looks[-1]["findings"] == ROUTED
    if reads_as_a_record(says):
        assert nothing_set_aside(resumed)
    else:
        kept = set_aside_dir(resumed) / DECISIONS_RECORD
        assert paused.kept_copies(resumed, DECISIONS_RECORD) == [kept]
        assert kept.read_text(encoding="utf-8") == says

    control = story("absent", stops={REPAIR_RETURN: logged_out()},
                    readings=(READING, AGAIN))
    resumed_without = paused_then_resumed(
        control, between=take_the_decisions_record_away)
    assert len(control.inspector.invocations) == 2
    assert len(paused.kept_copies(resumed_without, FINDINGS_RECORD)) == 1


# --------------------------------------------------------------------------
# events.log says which
# --------------------------------------------------------------------------


def resume_notes(run: inspected.Run) -> list[str]:
    """The lines a paused resume wrote about the attempt's inspection records:
    every events.log line naming the held findings, which the resume's note
    lists whether it kept the records or set them aside, and which no other
    line of these runs names."""
    return [line for line in run.messages if HELD_RECORD in line]


def test_events_log_says_whether_a_paused_resume_kept_the_records_or_set_them_aside(
        story):
    """A pause on a returning verification writes one note, which names the
    decisions record as what kept the records, names the stage the inspection
    precedes, and names no set-aside directory. A pause on the first look
    writes one note, which names the directory its records went to and the
    same stage, and names no decisions record, there being none.

    Each note is the other's control: the reading that finds no set-aside
    directory in the first finds it in the second, and the reading that finds
    no decisions record in the second finds it in the first.
    """
    kept_run = paused_then_resumed(
        story("after-a-verdict", stops={REPAIR_RETURN: logged_out()}))
    first_look_run = paused_then_resumed(
        story("first-look", stops={FIRST_LOOK: logged_out()}))

    [kept] = resume_notes(kept_run)
    [moved] = resume_notes(first_look_run)
    [copy] = paused.kept_copies(first_look_run, FINDINGS_RECORD)
    went_to = copy.parent.relative_to(first_look_run.run_dir).as_posix()

    assert went_to in moved
    assert went_to not in kept
    assert not set_aside_dir(kept_run).exists()

    assert DECISIONS_RECORD in kept
    assert DECISIONS_RECORD not in moved

    assert INSPECTED in kept
    assert INSPECTED in moved


# --------------------------------------------------------------------------
# A decisions record that cannot be written
# --------------------------------------------------------------------------


#: Which verdict's write of the decisions record fails, counted among the
#: inspected stage's entries from one: the first, whose write is the split, or
#: the one the repair pass returns to, whose write amends it. From that verdict
#: on the record cannot be written at all.
UNWRITABLE_FROM = {
    "the first verdict's split": 1,
    "a later verdict's amendment": 2,
}


def accounting_said(run: inspected.Run, *, entry: int) -> tuple[list, list]:
    """The run's accounting lines, split at the inspected stage's `entry`-th
    start: those written before it, and those written from it on — which is
    where that entry's verdict and every later one are accounted."""
    history = story_coordinator.load_history(run.run_dir)
    start = inspected.positions(history, inspected.STAGE_STARTED,
                                INSPECTED)[entry - 1]

    def said(entries: list[dict]) -> list[str]:
        return [one["message"] for one in entries
                if one["event"] == story_inspection.ACCOUNTING_EVENT]

    return said(history[:start]), said(history[start:])


#: The kind a note is written under: `append_event`'s own default, read off
#: its signature rather than written again here.
NOTE = inspect.signature(story_coordinator.append_event).parameters["kind"].default

#: The operating system's words for a full disk, which the fault below raises
#: and which a report of it must carry.
FULL = os.strerror(errno.ENOSPC)


def notes_naming_the_record(run: inspected.Run, *, entry: int) -> list[str]:
    """The notes the run wrote from the inspected stage's `entry`-th start on
    that name the decisions record."""
    history = story_coordinator.load_history(run.run_dir)
    start = inspected.positions(history, inspected.STAGE_STARTED,
                                INSPECTED)[entry - 1]
    return [one["message"] for one in history[start:]
            if one["event"] == NOTE and DECISIONS_RECORD in one["message"]]


@pytest.mark.parametrize("which", list(UNWRITABLE_FROM))
def test_a_decisions_record_that_cannot_be_written_is_reported_and_changes_no_routing(
        story, monkeypatch, capsys, which):
    """The write of the decisions record meets the error the operating system
    gives for a full disk, from the chosen verdict on, and raises it as the
    write does. The failure is printed on stderr and written to events.log as
    a note, each naming the record and carrying the operating system's words
    for the error. It is never written as an accounting line, so the run
    writes no accounting line at all from that verdict on and none says the
    decisions were recorded, and the cross-run inspection log holds a record
    for each accounting line the run did write and for nothing else — none for
    a failure, saying the attempt routed and acted on nothing. The lines
    before that verdict are what the working run wrote; and the run makes the
    same calls, ends in the same status and retry count, and exits with the
    same code as the same run with the write working.

    The working run is the control: from the same verdict on it writes
    accounting lines, its inspection log holds a record for each of them, and
    nothing it prints or notes names the record with that error. It runs
    first, so the fault is installed once and undone by the fixture's own
    teardown.
    """
    entry = UNWRITABLE_FROM[which]
    working = completed(story("written"))
    working_printed = capsys.readouterr().err

    subject = story("unwritable")
    real = atomic_write.write_json

    def unwritable(path, *args, **keywords):
        if (Path(path).name == DECISIONS_RECORD
                and subject.runner.calls.count(INSPECTED) >= entry):
            raise OSError(errno.ENOSPC, FULL)
        return real(path, *args, **keywords)

    monkeypatch.setattr(atomic_write, "write_json", unwritable)
    faulted = subject.run()
    faulted_printed = capsys.readouterr().err

    assert faulted.code == working.code
    assert faulted.state["status"] == working.state["status"]
    assert faulted.state["retry_count"] == working.state["retry_count"]
    assert faulted.runner.calls == working.runner.calls

    printed = [line for line in faulted_printed.splitlines()
               if DECISIONS_RECORD in line]
    assert printed
    assert all(FULL in line for line in printed)
    assert [line for line in working_printed.splitlines()
            if DECISIONS_RECORD in line] == []

    assert [line for line in notes_naming_the_record(faulted, entry=entry)
            if FULL in line]
    assert [line for line in notes_naming_the_record(working, entry=entry)
            if FULL in line] == []

    before, after = accounting_said(faulted, entry=entry)
    working_before, working_after = accounting_said(working, entry=entry)
    assert before == working_before
    assert after == []
    assert working_after

    logged = inspected.accounting_records(faulted)
    assert len(logged) == len(before)
    assert all(one["routed"] for one in logged)
    assert len(inspected.accounting_records(working)) == \
        len(working_before) + len(working_after)


# --------------------------------------------------------------------------
# An escalated resume after a kept pause
# --------------------------------------------------------------------------


def test_an_escalated_resume_after_a_kept_pause_carries_every_record_into_its_entry(
        story):
    """A pause on the verification the repair pass returned to; a paused resume
    that keeps the records, makes no inspection, and escalates once the stage
    has failed at its work on its resumed entry and on every re-run its
    self-route budget allows; and an escalated resume. The escalated resume
    carries the attempt's findings record, decisions record and held findings
    into the entry it archives, each exactly as the verdict before the pause
    left it, where the filing at completion reads them.
    """
    resumed = REPAIR_RETURN + 1
    budget = JUDGE[story_coordinator.SELF_ROUTE_BUDGET_KEY]
    subject = story("escalated", stops={
        REPAIR_RETURN: logged_out(),
        **{resumed + rerun: failed() for rerun in range(budget + 1)}})
    first = subject.run()
    assert first.code == story_coordinator.PAUSE_EXIT_CODE
    names = story_coordinator.inspection_artifacts(
        first.run_dir, WORKFLOW["stages"], 1)
    assert sorted(names) == sorted([FINDINGS_RECORD, DECISIONS_RECORD,
                                    HELD_RECORD])
    recorded = {name: (first.run_dir / name).read_bytes() for name in names}

    escalated = subject.run()
    assert escalated.code not in (0, story_coordinator.PAUSE_EXIT_CODE)
    assert len(subject.inspector.invocations) == 1

    finished = completed(subject)
    entry = story_coordinator.entry_dir(finished.run_dir, 1)
    assert {name: (entry / name).read_bytes() for name in names} == recorded
