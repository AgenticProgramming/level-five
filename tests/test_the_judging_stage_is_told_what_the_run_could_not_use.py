"""Independent validation for story-274 (#547): what the judging stage is
handed of the findings record says what the run did with it, so an empty list
of findings still means the Inspector found nothing.

Before the stage that judges a story's work is entered, the run hands it the
findings the Inspector made about the story's own change, and the stage's
instructions read an inspection that ran and lists no findings as one that
found nothing. Since story-267 the run first leaves out every finding lacking
the shape a brief must have, and it used to tell the stage nothing of that:
a record whose every finding was left out was handed as exactly the empty list
an inspection that found nothing is handed. Now the coordinator adds a
statement of its own, in a field the Inspector never writes: beside the
findings it keeps, naming each entry left out and what failed; and, in place
of a record it cannot read at all, saying that it could not be read and why.
A record leaving nothing out is handed as its text stands, as before. This
module holds the story's criteria:

  * **entries left out** — the record is handed without them, the findings
    beside them as the record's writer writes them, and beside those the
    coordinator's statement naming each entry left out, by its slug where it
    carries a usable one and by its position otherwise, with what failed, in
    the words the first verdict's events.log note names it in — however many
    entries were left out, every finding of the record included;
  * **nothing left out** — the record of an inspection that found nothing,
    and one holding findings, are each handed as their text stands with no
    statement beside them, while the record whose every finding was left out,
    read as the same record, is not;
  * **a failure inside the hand-off** — raises nothing, and is handed as a
    record that could not be read, naming what failed, never as the record's
    text;
  * **the field names** — the fields the coordinator writes its statements in
    are the ones it declares, and every shipped verifier prompt names each;
  * **a whole run** — whose findings record's every finding was left out
    renders the statement into the judging stage's prompt, is handed
    otherwise the record the run whose inspection found nothing is handed,
    and its completion report's account says the sentence for an account
    naming no finding.

A record that cannot be read, each way the reading gives and under a target's
list of kinds that cannot be loaded, is held where story-267 held what it
handed: in `tests/test_a_damaged_finding_costs_only_itself.py`, whose
hand-off tests and whole runs this story rewrote to the new rule, and in
`tests/test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost.py`,
whose whole run with a findings record that is not text it rewrote likewise.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "no statement" in what the record of an inspection that found nothing,
    or a record holding findings, is handed, beside the record whose every
    finding was left out, in whose hand-off the same parse finds one; and the
    same of the run whose inspection found nothing, beside the run whose
    every finding was left out;
  * "none of the record's text" in what a failing hand-off hands, beside the
    same record handed without the failure, in which the same search finds
    the findings' slugs.

Every record name and stage name is read off the workflows the borrowed
drivers build or produced by the function that writes the name; the fields
the coordinator writes its statements in are read off the module that
declares them, or off what it hands; and every damage to a finding is read
off the brief schema as its loader loads it. Nothing here reaches a model and
nothing here sleeps.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import conftest

import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_damaged_finding_costs_only_itself as damaged
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost as costs
import test_a_routed_finding_is_repaired_unless_the_verdict_says_why as parity
import test_inspection_findings_reach_the_story as inspected
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)


# --------------------------------------------------------------------------
# The names, read off the workflow, the functions that write them and the
# module that declares them
# --------------------------------------------------------------------------


ARTIFACT = costs.ARTIFACT
FIRST = costs.FIRST
FINDINGS_RECORD = costs.FINDINGS_RECORD
JUDGING = inspected.JUDGING
PASS = inspected.PASS

FINDINGS_KIND = damaged.FINDINGS_KIND
ROUTED_LIST = damaged.ROUTED_LIST

FOUND, OTHER_FOUND = fixed.FOUND, fixed.OTHER_FOUND
SLUG, OTHER_SLUG = fixed.SLUG, fixed.OTHER_SLUG

#: A finding about the change planted beside the readable ones to be damaged.
PLANTED = damaged.PLANTED_ROUTED

#: A way a finding fails the brief schema that leaves its slug as it was, so
#: the entry left out is named by its slug; and one failing it in its slug,
#: so the entry left out is named by its position. Each read off the brief
#: schema as its loader loads it.
KEEPING_THE_SLUG = costs.KEEPING_THE_SLUG
assert damaged.SLUG_DAMAGES, "the brief schema requires no slug to damage"
LOSING_THE_SLUG = damaged.SLUG_DAMAGES[0]

#: The fields the coordinator writes its own statements in: beside the
#: findings, naming each entry left out, and in place of a record it cannot
#: read.
LEFT_OUT_FIELD = story_inspection.HANDED_LEFT_OUT_FIELD
UNREADABLE_FIELD = story_inspection.HANDED_UNREADABLE_FIELD


# --------------------------------------------------------------------------
# Records, and what each is handed as
# --------------------------------------------------------------------------


def record_holding(tmp_path: Path, name: str, entries) -> Path:
    """The directory of a findings record for the first attempt of an
    inspection that ran, written by the record's own writer and then holding
    `entries` in its list of findings, in the form its writer writes."""
    path = damaged.written(tmp_path / name, FINDINGS_KIND, [])
    damaged.with_list(path, ROUTED_LIST, entries)
    return path.parent


def handed_over(directory: Path, **keywords) -> str | None:
    return story_inspection.findings_handed_over(directory, ARTIFACT, FIRST,
                                                 **keywords)


def handed_as(prompt: str) -> dict:
    """What a judging prompt renders under the findings field, parsed."""
    return json.loads(damaged.handed(prompt))


#: Records whose reading leaves entries out, each by what it holds: the
#: entries of its list of findings, and the findings the reading keeps of
#: them. An entry keeping its slug and an entry failing in it are left out
#: beside kept findings, and every finding of the last record is left out.
LEFT_OUT = {
    "one entry left out between two findings": (
        [FOUND, KEEPING_THE_SLUG.apply(PLANTED), OTHER_FOUND],
        [FOUND, OTHER_FOUND]),
    "an entry named by its slug and one by its position": (
        [FOUND, KEEPING_THE_SLUG.apply(PLANTED),
         LOSING_THE_SLUG.apply(PLANTED), OTHER_FOUND],
        [FOUND, OTHER_FOUND]),
    "every finding left out": (
        [KEEPING_THE_SLUG.apply(FOUND), LOSING_THE_SLUG.apply(OTHER_FOUND)],
        []),
}
EVERY_FINDING = "every finding left out"


# --------------------------------------------------------------------------
# Entries left out
# --------------------------------------------------------------------------


@pytest.mark.parametrize("case", list(LEFT_OUT))
def test_a_record_the_reading_left_entries_out_of_is_handed_with_the_coordinators_statement_naming_each(
        tmp_path, case):
    """A findings record holding entries the reading leaves out — one, two,
    and every finding the record holds.

    The judging stage is handed the record its writer writes holding the
    kept findings alone, findings exactly as there, and beside them the
    coordinator's statement: one entry for each entry left out, in the
    reading's order, naming it by its slug where it carries a usable one and
    otherwise by its position, which leads back to it counting from one,
    with what failed. Each is said in the words the first verdict's
    events.log note names the same entry in.
    """
    entries, kept = LEFT_OUT[case]
    directory = record_holding(tmp_path, "left-out", entries)
    reading = story_inspection.read_findings(directory, ARTIFACT, FIRST)
    assert not reading.unreadable, case
    assert len(reading.left_out) == len(entries) - len(kept), case
    alone = damaged.written(tmp_path / "alone", FINDINGS_KIND, kept)

    as_handed = json.loads(handed_over(directory))
    assert LEFT_OUT_FIELD in as_handed, case
    statement = as_handed.pop(LEFT_OUT_FIELD)
    assert as_handed == json.loads(alone.read_text(encoding="utf-8")), case
    assert as_handed[ROUTED_LIST] == kept, case

    fixed.account(directory, PASS)
    noted = costs.lines_naming(damaged.said_in(directory), FINDINGS_RECORD)
    assert noted, case
    assert len(statement) == len(reading.left_out), case
    for named, left in zip(statement, reading.left_out):
        assert any(named in line for line in noted), (case, named)
        assert left.problem in named, (case, named)
        if left.slug:
            assert left.slug in named, (case, named)
        else:
            assert re.search(rf"\b{left.position}\b", named), (case, named)


# --------------------------------------------------------------------------
# Nothing left out
# --------------------------------------------------------------------------


def test_a_record_the_reading_left_nothing_out_of_is_handed_as_its_text_stands_and_an_empty_list_alone_means_found_nothing(
        tmp_path):
    """The record of an inspection that found nothing, and a record holding
    findings, each leaving nothing out: each is handed byte for byte as its
    text stands, with no statement beside it.

    The control for "no statement" is the record whose every finding was
    left out. The reading makes of it exactly the record of the inspection
    that found nothing, and it was handed exactly that record's text before
    this story; now the same parse finds the statement in what it is handed,
    which is not that text.
    """
    found_nothing = damaged.written(tmp_path / "found-nothing", FINDINGS_KIND,
                                    [])
    holding = damaged.written(tmp_path / "holding", FINDINGS_KIND,
                              [FOUND, OTHER_FOUND])
    for path in (found_nothing, holding):
        reading = story_inspection.read_findings(path.parent, ARTIFACT, FIRST)
        assert reading.record is not None and reading.left_out == (), path
        as_it_stands = handed_over(path.parent)
        assert as_it_stands == path.read_text(encoding="utf-8"), path
        assert LEFT_OUT_FIELD not in json.loads(as_it_stands), path

    entries, _kept = LEFT_OUT[EVERY_FINDING]
    every = record_holding(tmp_path, "every-left-out", entries)
    assert story_inspection.read_findings(every, ARTIFACT, FIRST).record == \
        story_inspection.read_findings(found_nothing.parent, ARTIFACT,
                                       FIRST).record
    told = handed_over(every)
    assert told != found_nothing.read_text(encoding="utf-8")
    assert json.loads(told)[LEFT_OUT_FIELD]


# --------------------------------------------------------------------------
# A failure inside the hand-off
# --------------------------------------------------------------------------


#: What the planted failures say, so what is handed can be seen to name it.
FAILURE = "MARKER-FAILURE a failure planted inside the hand-off"


class PlantedFailure(Exception):
    """Raised where this module plants a failure."""


def failing(*args, **keywords):
    raise PlantedFailure(FAILURE)


def test_a_failure_inside_the_hand_off_is_handed_as_a_record_that_could_not_be_read_naming_it(
        tmp_path, monkeypatch):
    """A findings record holding two findings and an entry the reading
    leaves out, handed while the reading itself fails, and while naming an
    entry left out fails.

    The hand-off raises nothing. Each time, the judging stage is handed the
    coordinator's statement that the record could not be read, naming the
    failure, and none of the record's text: neither finding's slug.

    The control is the same record handed with nothing failing, in which the
    same search finds both slugs.
    """
    directory = record_holding(
        tmp_path, "failing",
        [FOUND, KEEPING_THE_SLUG.apply(PLANTED), OTHER_FOUND])
    assert story_inspection.read_findings(directory, ARTIFACT, FIRST).left_out
    unfailing = handed_over(directory)
    for slug in (SLUG, OTHER_SLUG):
        assert slug in unfailing, slug

    failures = {
        "the reading": (story_inspection, "read_findings", failing),
        "naming an entry left out": (story_inspection.LeftOut, "named",
                                     property(failing)),
    }
    for where, (owner, name, replacement) in failures.items():
        with monkeypatch.context() as patched:
            patched.setattr(owner, name, replacement)
            told = handed_over(directory)
        statement = json.loads(told)
        assert set(statement) == {UNREADABLE_FIELD}, where
        assert FAILURE in statement[UNREADABLE_FIELD], where
        for slug in (SLUG, OTHER_SLUG):
            assert slug not in told, (where, slug)


# --------------------------------------------------------------------------
# The field names, and the prompts that say what they mean
# --------------------------------------------------------------------------


def test_the_fields_the_coordinator_writes_its_statements_in_are_declared_and_every_shipped_verifier_prompt_names_them(
        tmp_path):
    """The fields the coordinator writes beside a record's findings, and in
    place of a record it cannot read, are read off what it hands: the keys
    its hand-off of a record holding an entry left out carries beyond the
    record its writer writes, and the keys of its hand-off of a record that
    cannot be read. They are the fields the coordinator declares, and the
    prompt of every stage declaring an inspection, in every workflow this
    repository ships, names each of them — so a field renamed where it is
    declared and not in a prompt is caught here.
    """
    whole = damaged.written(tmp_path / "whole", FINDINGS_KIND, [FOUND])
    as_written = json.loads(whole.read_text(encoding="utf-8"))
    left_out = record_holding(tmp_path, "left-out",
                              [FOUND, KEEPING_THE_SLUG.apply(PLANTED)])
    unreadable = damaged.written(tmp_path / "unreadable", FINDINGS_KIND,
                                 [FOUND])
    damage = next(iter(costs.DAMAGES))
    costs.leave(unreadable, costs.done_to(damage, costs.FINDINGS_LIST_FIELDS)(
        unreadable.read_bytes()))
    assert story_inspection.read_findings(unreadable.parent, ARTIFACT,
                                          FIRST).unreadable

    written_by_the_coordinator = (
        (set(json.loads(handed_over(left_out))) - set(as_written))
        | set(json.loads(handed_over(unreadable.parent))))
    assert written_by_the_coordinator
    assert written_by_the_coordinator == set(
        story_inspection.HANDED_STATEMENT_FIELDS)

    prompts = parity.verifier_prompts()
    assert prompts
    for prompt in prompts:
        text = parity.flowed(conftest.prompt_as_given(prompt))
        for field in sorted(written_by_the_coordinator):
            assert field in text, (prompt.name, field)


# --------------------------------------------------------------------------
# A whole run whose every finding was left out
# --------------------------------------------------------------------------


def test_across_a_whole_run_a_record_whose_every_finding_was_left_out_reaches_the_judging_stage_with_the_statement(
        tmp_path, monkeypatch, capsys):
    """A whole run whose inspection found nothing, beside the same run with
    entries the reading leaves out put into its findings record as the
    inspection writes it — one keeping its slug, one failing in it — so the
    reading makes of that record exactly the record of an inspection that
    found nothing.

    The judging stage's rendered prompt carries, on every entry, the
    coordinator's statement naming each entry left out, by its slug or its
    position, with what failed, each as the run's events.log names it; and
    but for that statement it is handed exactly the record the run whose
    inspection found nothing is handed. The completion report's account
    names the left-out finding that keeps its slug as one that could not be
    filed, no verdict having reached it, where the control's names no
    finding and says so in its sentence for such an account.

    The control is the run whose inspection found nothing, handed no
    statement on any entry — the absence the run whose every finding was
    left out shows the same parse finding.
    """
    control = fixed.run_of(tmp_path, "found-nothing", [damaged.copied(PASS)],
                           findings=[])
    plants = [(story_inspection.findings_artifact_file, ROUTED_LIST, entry)
              for entry in (KEEPING_THE_SLUG.apply(PLANTED),
                            LOSING_THE_SLUG.apply(PLANTED))]
    with damaged.planted_as_inspected(monkeypatch, *plants) as planted:
        run = fixed.run_of(tmp_path, "every-finding-left-out",
                           [damaged.copied(PASS)], findings=[])
    capsys.readouterr()
    assert planted

    reading = story_inspection.read_findings(run.run_dir, ARTIFACT, FIRST)
    assert reading.record is not None
    assert reading.record[ROUTED_LIST] == []
    assert len(reading.left_out) == len(plants)
    assert [bool(left.slug) for left in reading.left_out] == [True, False]

    found_nothing = [handed_as(prompt)
                     for prompt in control.runner.prompts[JUDGING]]
    assert found_nothing
    for one in found_nothing:
        assert LEFT_OUT_FIELD not in one

    told = [handed_as(prompt) for prompt in run.runner.prompts[JUDGING]]
    noted = costs.lines_naming(run.messages, FINDINGS_RECORD)
    assert len(told) == len(found_nothing)
    for one in told:
        assert LEFT_OUT_FIELD in one
        statement = one.pop(LEFT_OUT_FIELD)
        assert len(statement) == len(reading.left_out)
        for named, left in zip(statement, reading.left_out):
            assert left.named in named and left.problem in named, named
            assert any(named in line for line in noted), named
    assert told == found_nothing

    # Since #704 a routed finding no verdict reached is one the run would
    # send on, so the left-out entry that keeps its slug is named in the
    # account as one that could not be filed, on the ground that no
    # verification reached a verdict on it; the one whose slug failed cannot
    # be named. The control's account names no finding.
    assert reported.NOTHING_TO_ROUTE in reported.account_section(
        reported.report_of(control))
    account = reported.account_section(reported.report_of(run))
    [kept_slug] = [left.slug for left in reading.left_out if left.slug]
    assert kept_slug in account
    assert story_inspection.NO_VERDICT_GROUND in account
    assert reported.NOTHING_TO_ROUTE not in account
