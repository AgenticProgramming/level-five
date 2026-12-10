"""story-247 validation: a run that removes tests records each one with the
criterion it meets, and its completion report lists them.

A story planned to remove tests that are not needed has to leave a reviewer
something to check each removal against. This story gives the record the
validating stage writes an optional list of removed tests — each naming the
test, the criterion it meets in the standards' own words, and why — and has
the coordinator print that list in the completion report, in a section present
only when the list has entries. The harness interprets neither the test nor
the criterion: the criteria are stated once, in the target's standards.

The subjects, in the order the criteria state them:

  * **the schema the record is held to** accepts a record with the list or
    without it, accepts any text as a criterion, and refuses an entry missing
    any of the three fields; the fields it requires of an entry are the ones
    the coordinator reads;
  * **the completion report of a run whose record lists removals** lists each
    one with its criterion and reason, in the record's order;
  * **the completion report of a run whose record lists none** is the other
    report with that section taken out and nothing else changed — and a
    record absent, or listing an empty list, gives no section either;
  * **the completion report of a run whose record cannot be read at
    completion** carries a sentence saying so in the section's place, and the
    report is still written and the run still completes; a fault raised while
    the list is read is reported the same way;
  * **the completion report of a run whose validating stage was entered
    twice** lists the removals of the record the run ended with.

Since story-309 a removal may also be one a verification of the run that
passed asked for. The record does not say which of the two asked, so the
section opens by naming both, and is true of either.

Every run here is driven through `story_coordinator.run_story` with
`tests/test_coordinator_runs_the_suite.py`'s fake runner, workflow and
target — reused rather than copied — against a harness root and targets built
under temporary directories. The runner is extended only to write the record
this module hands each entry of the validating stage, and, for one run, to
damage the record after the judging stage's turn, as a record that was
validated and then could not be read would be. The record's name, the list's
and its fields' are the coordinator's declarations; the schema is the one the
validating stage's own declaration names; the report's sections are found by
comparing two runs' reports rather than by a heading written here.

Every absence asserted here has its control beside it:

  * "a run listing none has no section" is the equality of its report with
    the listing run's report with the section taken out, which fails if any
    other byte differs and fails if the section is not there to take out;
  * "an absent record, one without the list and one listing an empty list
    give no section" sits beside the same renderer handed a record listing
    removals, which renders each;
  * "a record that cannot be read lists no removal" and "the earlier entry's
    removal is not listed" sit beside the same reading over the listing run's
    section, which finds every removal it carries.
"""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

import schema_validator
import story_coordinator
import test_coordinator_runs_the_suite as suite
from test_a_completed_run_says_what_became_of_its_findings import (
    COMPLETION_REPORT,
)

#: The record the completion report reads, the list of removed tests in it,
#: and the fields of each entry — the coordinator's declarations, read here so
#: this module and the coordinator cannot disagree about where a removal is.
RECORD = story_coordinator.TEST_RESULTS_RECORD
LIST = story_coordinator.REMOVED_TESTS
FIELDS = (story_coordinator.REMOVED_TEST, story_coordinator.REMOVED_CRITERION,
          story_coordinator.REMOVED_REASON)
TEST, CRITERION, REASON = FIELDS

#: Removals as a run records them: test names, criteria and reasons this
#: module wrote for itself. The criteria are none the standards state, so a
#: report listing them shows the coordinator checks the text against nothing.
FIRST = {TEST: "suite/a_module::the_first_removed_test",
         CRITERION: "MARKER-CRITERION-FIRST a criterion this module wrote",
         REASON: "MARKER-REASON-FIRST why the first removal meets it"}
SECOND = {TEST: "suite/another_module::the_second_removed_test",
          CRITERION: "MARKER-CRITERION-SECOND another criterion of its own",
          REASON: "MARKER-REASON-SECOND why the second removal meets it"}
REMOVALS = [FIRST, SECOND]

#: Text that is not a record, left where the record was after it had been
#: validated.
DAMAGED = "MARKER-DAMAGED this is not the record the stage wrote\n"

#: A fault raised while the list is read.
FAULT = "MARKER-FAULT the list of removed tests cannot be read"


def validating_stage() -> dict:
    """The stage of the workflow these runs execute that writes the record."""
    (stage,) = [stage for stage in suite.WORKFLOW["stages"]
                if RECORD in story_coordinator.required_artifacts(stage)]
    return stage


def record_schema() -> dict:
    """The schema the record is held to, as the stage writing it declares."""
    return schema_validator.load_schema(validating_stage()["schemas"][RECORD])


#: A value of each type a schema may declare, for building the least record
#: the schema accepts.
A_VALUE_OF = {"integer": 0, "number": 0, "string": "", "boolean": False,
              "array": [], "object": {}}


def a_record(**extra) -> dict:
    """The least record the schema accepts — each field it requires, at a
    value of the type it declares — with `extra` beside them."""
    schema = record_schema()
    least = {field: A_VALUE_OF[schema["properties"][field]["type"]]
             for field in schema["required"]}
    return {**least, **extra}


# ==========================================================================
# The schema
# ==========================================================================


def test_the_schema_declares_the_list_the_coordinator_reads():
    """The eleventh criterion: the schema declares the list the coordinator
    reads, requires of each entry exactly the fields the coordinator reads,
    and says in its own description what the list is."""
    schema = record_schema()
    assert LIST in schema["properties"]
    assert set(schema["properties"][LIST]["items"]["required"]) == set(FIELDS)
    assert LIST in schema["description"]


def test_the_list_is_optional_and_a_criterion_is_any_text():
    """The eleventh criterion: a record without the list, with an empty one,
    and with entries whose criteria are text no standard states are each
    accepted — the list is optional, and the criterion is held as text rather
    than checked against a list of the criteria."""
    schema = record_schema()
    for record in (a_record(), a_record(**{LIST: []}),
                   a_record(**{LIST: REMOVALS})):
        assert schema_validator.validate(record, schema) == [], record


@pytest.mark.parametrize("field", FIELDS)
def test_an_entry_missing_any_of_the_three_is_refused(field):
    """The eleventh criterion: an entry missing the test, the criterion or the
    reason is refused, naming the field. The control is the test above, where
    the same entry whole is accepted."""
    entry = {key: value for key, value in FIRST.items() if key != field}
    errors = schema_validator.validate(a_record(**{LIST: [entry]}),
                                       record_schema())
    assert errors and any(field in error for error in errors), errors


# ==========================================================================
# The runs
# ==========================================================================


class RecordingRunner(suite.Runner):
    """The suite-run module's fake runner, writing as the record, on each
    entry of the validating stage, the record this module hands that entry —
    the last one handed for any entry past them — and, where `after_judging`
    is given, leaving that text in the record's place once the judging
    stage's turn is over."""

    def __init__(self, target_root: Path, records: list[dict], *,
                 plan: dict | None = None, verdicts: list | None = None,
                 after_judging: str | None = None):
        super().__init__(target_root, plan, verdicts)
        self.records = list(records)
        self.after_judging = after_judging

    def _write(self, artifact, stage, call, verdict, changed):
        if artifact != RECORD:
            super()._write(artifact, stage, call, verdict, changed)
            return
        suite.write_json(self.run_dir / artifact,
                         self.records[min(call, len(self.records)) - 1])

    def __call__(self, prompt, **kwargs):
        result = super().__call__(prompt, **kwargs)
        if kwargs["stage"] == suite.VERIFYING and self.after_judging is not None:
            suite.write(self.run_dir / RECORD, self.after_judging)
        return result


@dataclasses.dataclass(frozen=True)
class Completed:
    """What one run left: its exit code, the status its state ended in, and
    its completion report, or None where it wrote none."""

    code: int
    status: str
    report: str | None


def completed(root: Path, harness: Path, records: list[dict],
              **runner) -> Completed:
    """One run of the suite-run module's story against a target built at
    `root`, its validating stage writing `records`."""
    target = suite.build_suite_target(root)
    code = story_coordinator.run_story(
        suite.STORY_ID, harness, target,
        RecordingRunner(target, records, **runner))
    run_dir = suite.run_dir_of(target)
    report = run_dir / COMPLETION_REPORT
    return Completed(code, suite.state_of(run_dir)["status"],
                     report.read_text(encoding="utf-8")
                     if report.is_file() else None)


@pytest.fixture(scope="module")
def harness(tmp_path_factory) -> Path:
    """A harness root carrying the suite-run module's built workflow."""
    return suite.materialize(suite.WORKFLOW,
                             tmp_path_factory.mktemp("removal-harness"))


@pytest.fixture(scope="module")
def removing(tmp_path_factory, harness) -> Completed:
    """The central run: its record lists two removals."""
    return completed(tmp_path_factory.mktemp("removing"), harness,
                     [a_record(**{LIST: REMOVALS})])


@pytest.fixture(scope="module")
def removing_none(tmp_path_factory, harness) -> Completed:
    """The same run, its record carrying no list."""
    return completed(tmp_path_factory.mktemp("removing-none"), harness,
                     [a_record()])


def sections(report: str) -> list[str]:
    """The report's sections, each whole from its heading to the next."""
    return re.split(r"(?m)^(?=## )", report)


def section_beside(report: str, without: str) -> str:
    """The one section `report` carries that the report `without` does not."""
    (added,) = [one for one in sections(report)
                if one not in sections(without)]
    return added


def listing(section: str, entries: list[dict]) -> list[tuple[str, str]]:
    """The tests among `entries` that `section` names, in the order it names
    them, each with its item: the text from where it is named to where the
    next one is."""
    named = sorted((section.index(entry[TEST]), entry[TEST])
                   for entry in entries if entry[TEST] in section)
    ends = [at for at, _ in named[1:]] + [len(section)]
    return [(test, section[at:end]) for (at, test), end in zip(named, ends)]


def test_a_run_listing_removals_reports_each_with_its_criterion_and_reason(
        removing, removing_none):
    """The twelfth criterion's first sentence: a completed run whose record
    lists removed tests has a completion report listing each one, in the
    record's order, with its own criterion and its own reason — the criterion
    as the record states it, though no standard states it."""
    assert (removing.code, removing.status) == (0, "completed")
    section = section_beside(removing.report, removing_none.report)
    found = listing(section, REMOVALS)
    assert [test for test, _ in found] == [entry[TEST] for entry in REMOVALS]
    for entry, (_, item) in zip(REMOVALS, found):
        assert entry[CRITERION] in item, item
        assert entry[REASON] in item, item


#: What may have asked for a removal, in the words the section opens on.
WHAT_MAY_ASK = ("its story called for removing them",
                "a verification of the run that passed asked for it")


def test_the_section_opens_on_what_may_have_asked_for_a_removal(
        removing, removing_none):
    """story-309: before it lists any test, the section says the run removed
    them because its story called for it or because a verification of the run
    that passed asked for it, so it is true of a removal either asked for."""
    section = section_beside(removing.report, removing_none.report)
    opening = " ".join(section[:section.index(FIRST[TEST])].split())
    for asker in WHAT_MAY_ASK:
        assert asker in opening, opening


def test_a_run_listing_none_has_the_report_it_had_without_the_section(
        removing, removing_none):
    """The twelfth criterion's second sentence: the report of a run whose
    record lists no removal is byte for byte the listing run's report with
    the section taken out — so the section is the whole of the difference the
    list makes to a report, and nothing else in it moved."""
    assert (removing_none.code, removing_none.status) == (0, "completed")
    section = section_beside(removing.report, removing_none.report)
    assert removing_none.report == removing.report.replace(section, "", 1)


def test_an_absent_record_or_an_empty_list_gives_no_section_either(tmp_path):
    """A run whose workflow writes no such record, and one whose record lists
    an empty list, get no section, as a record without the list does: the
    renderer the report is built from answers nothing for each. Its control
    is the same renderer handed a record listing removals, which renders
    each one."""
    render = story_coordinator.removed_tests_section
    assert render(tmp_path) == ""
    for record in (a_record(), a_record(**{LIST: []})):
        suite.write_json(tmp_path / RECORD, record)
        assert render(tmp_path) == "", record

    suite.write_json(tmp_path / RECORD, a_record(**{LIST: REMOVALS}))
    rendered = render(tmp_path)
    assert [test for test, _ in listing(rendered, REMOVALS)] == \
        [entry[TEST] for entry in REMOVALS]


def test_a_record_that_cannot_be_read_is_reported_and_the_report_written(
        tmp_path, harness, removing, removing_none):
    """The twelfth criterion's last sentence: a record that was validated and
    then could not be read at completion is reported in a sentence in the
    section's place, naming the record — and the run still completes and the
    report is still written, the rest of it byte for byte what a run listing
    no removal writes. It lists no removal, where the same reading over the
    listing run's section finds every one."""
    damaged = completed(tmp_path / "damaged", harness,
                        [a_record(**{LIST: REMOVALS})],
                        after_judging=DAMAGED)
    assert (damaged.code, damaged.status) == (0, "completed")
    assert damaged.report is not None
    section = section_beside(damaged.report, removing_none.report)
    assert RECORD in section and "could not be read" in section, section
    assert listing(section, REMOVALS) == []
    assert damaged.report.replace(section, "", 1) == removing_none.report

    listed = listing(section_beside(removing.report, removing_none.report),
                     REMOVALS)
    assert [test for test, _ in listed] == [entry[TEST] for entry in REMOVALS]


def test_a_fault_while_the_list_is_read_does_not_stop_the_report(
        tmp_path, harness, removing_none, monkeypatch):
    """Nothing added to the completion report may stop it being written: a
    fault raised while the list is read is reported, with what it said, in
    the section's place, and the run completes with the rest of its report
    byte for byte what a run listing no removal writes."""
    def cannot_be_read(run_dir):
        raise RuntimeError(FAULT)

    monkeypatch.setattr(story_coordinator, "removed_tests_recorded",
                        cannot_be_read)
    faulted = completed(tmp_path / "faulted", harness,
                        [a_record(**{LIST: REMOVALS})])
    assert (faulted.code, faulted.status) == (0, "completed")
    assert faulted.report is not None
    section = section_beside(faulted.report, removing_none.report)
    assert FAULT in section and RECORD in section, section
    assert faulted.report.replace(section, "", 1) == removing_none.report


def test_the_report_lists_the_removals_of_the_record_the_run_ended_with(
        tmp_path, harness, removing, removing_none):
    """The completion report reads the record the run ended with, which is
    why the validating stage is told to list every removal so far on every
    entry: a run whose validating stage was entered twice — its first entry
    left the suite red, the verdict sent the work back to it, and its second
    entry recorded a different list — lists the second entry's removals and
    not the first's. The control is the same reading over the listing run's
    section, which finds the first entry's removal where a record lists it."""
    retried = completed(
        tmp_path / "retried", harness,
        [a_record(**{LIST: [FIRST]}), a_record(**{LIST: [SECOND]})],
        plan=suite.plan_touching_nothing_after([suite.BROKEN, suite.REPAIR]),
        verdicts=[suite.FAILED, suite.PASS])
    assert (retried.code, retried.status) == (0, "completed")
    heading = section_beside(removing.report,
                             removing_none.report).split("\n", 1)[0]
    (section,) = [one for one in sections(retried.report)
                  if one.split("\n", 1)[0] == heading]
    assert [test for test, _ in listing(section, REMOVALS)] == [SECOND[TEST]]

    listed = listing(section_beside(removing.report, removing_none.report),
                     REMOVALS)
    assert FIRST[TEST] in [test for test, _ in listed]
