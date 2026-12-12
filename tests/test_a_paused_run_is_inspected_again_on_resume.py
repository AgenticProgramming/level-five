"""Independent validation for story-232: a paused run is inspected again when
it resumes at the stage the inspection precedes, before the attempt's first
verdict.

Just before the verifier judges a story, the run makes a separate agent call to
inspect the change, once per attempt — and whether the attempt has been
inspected is decided by whether its record is there. A pause can land during
that call (a lapsed login loses it) or during the stage after it, and a paused
run, unlike an escalated one, used to move nothing when it resumed: the resumed
stage then judged the attempt on whatever record the interrupted inspection had
left, or on none. This story has the resume set that attempt's records aside,
so the inspection is made again before the stage runs.

Since story-244 that holds only until the attempt's first verdict. A verdict
writes a decisions record, and the inspection finished before that verdict, so
a pause after it cannot have cut the inspection off; the resume then keeps the
records, and the decisions with them. That side is held by
`tests/test_a_pause_after_a_verdict_loses_none_of_its_decisions.py`; this
module holds the side before it, and where the two meet:

  * **it is made again, and the stage reads the new reading** — after a login
    pause and after a capacity pause on the attempt's first look, resumed in a
    fresh process and waited out in place, and after a pause that cost the
    inspection its own call;
  * **what a record says does not decide it** — a record saying the
    inspection ran, one saying it could not be made, and one nothing can parse
    are each set aside alike;
  * **what is set aside is kept, and read as an inspection the run made** —
    not by the once-per-attempt rule and not as the record the stage is
    handed, but, since #704, by the one reading of where every finding of the
    run stands, so the filing at completion sends on once what only a reading
    set aside found, after a second pause and after a later escalated resume,
    which carries what was set aside with the entry it closes;
  * **only where the run stands, and whether a verdict of the attempt is on
    record, decides it** — a pause at a stage the inspection does not precede
    sets nothing aside, with a verdict on record or without one; a self-route
    re-entering the inspected stage inspects nothing again; and an earlier
    attempt's records stay where they are;
  * **a resume naming a stage of its own is decided by either stage** — a run
    paused at the inspected stage before a verdict and resumed earlier with
    `--stage` is inspected again when it next reaches that stage, and a run
    paused elsewhere and resumed at the inspected stage is inspected again
    there where no verdict of the attempt is on record, and keeps its records
    where one is;
  * **a set-aside that cannot be made stops the run** before the stage reads
    the interrupted record.

The runs are driven through `tests/test_inspection_findings_reach_the_story.py`'s
fixture — its built workflow, target builder, Inspector, stage runner and
template — which is the suite's idiom for a pre-stage inspection, and through
the Inspector that reads differently on each invocation that
`tests/test_one_defect_found_on_several_attempts_is_filed_once.py` already
built on it. The workflow is that fixture's own, with one declaration added: a
self-route budget on the inspected stage, so the self-route a pause is compared
against can happen. Every stage name, artifact name and ordinal below is read
off that definition; the bound on waiting and the stops come from
`tests/test_capacity_pause.py` and `tests/test_a_run_whose_agent_cannot_log_in_pauses.py`.

Each reading the Inspector makes is marked with when it was made, so where a
reading went — into the stage's prompt, into the queue, into a kept copy — is
read off its own words. Where a record was kept is found by its name anywhere
beneath the run directory rather than by a directory this module would have to
spell.

Every absence asserted here carries a demonstration that the same check reports
the violation it exists to catch:

  * "a self-route inspects nothing again and sets nothing aside" sits beside
    the identical story whose invocation lost its login instead;
  * "a pause at a stage the inspection does not precede sets nothing aside"
    sits beside the identical story pausing at the inspected stage; the
    control has the attempt's decisions record taken away between the
    processes, as a write that failed leaves it, and so does a second subject
    beside the first, so that where the run stood is all that differs;
  * "a run paused elsewhere after a verdict and resumed at the inspected stage
    keeps its records" sits beside the identical story with its decisions
    record taken away, which is inspected again there;
  * "an earlier attempt's records were not set aside" sits beside the current
    attempt's, which were;
  * "the stage did not run when the set-aside failed" sits beside the next
    process, which runs it.

Nothing here reaches a model and nothing here sleeps. Every run is handed the
capacity module's fixed clock, and every reset a stop carries is set against
it, so whether a capacity pause is waited out in place never depends on how
long a loaded machine took to reach the decision.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import agent_runner
import story_coordinator
import story_inspection

import test_capacity_pause as capacity
from test_a_run_whose_agent_cannot_log_in_pauses import (
    failed,
    logged_out,
    out_of_capacity,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    CHANGED_FILE,
    CORRECTABLE_FINDING,
    PASS,
    RETRY_CATEGORY,
    SIBLING_FILE,
    STORY_ID,
    WORKFLOW as INSPECTED_WORKFLOW,
    Run,
    Runner,
    build_target,
    failing_into,
    finding,
    materialize,
    no_model,
    passing_with,
    rendered_findings,
)
from test_one_defect_found_on_several_attempts_is_filed_once import Drifting


# --------------------------------------------------------------------------
# The workflow, and the names read off it
# --------------------------------------------------------------------------


#: How many times the inspected stage may re-run itself after a mechanical
#: failure. One, so the self-route this module compares a pause against can be
#: taken.
SELF_ROUTE_BUDGET = 1

WORKFLOW = copy.deepcopy(INSPECTED_WORKFLOW)
WORKFLOW["name"] = "paused-inspection-workflow"
INSPECTED_STAGE = next(stage for stage in WORKFLOW["stages"]
                       if stage.get("inspection"))
INSPECTED_STAGE[story_coordinator.SELF_ROUTE_BUDGET_KEY] = SELF_ROUTE_BUDGET

STAGES = [stage["name"] for stage in WORKFLOW["stages"]]
INSPECTED = INSPECTED_STAGE["name"]
ARTIFACT = INSPECTED_STAGE["inspection"]["result"]

#: Where the correction pass and a retry re-enter, read off the declarations.
CORRECTION_ENTRY = next(stage["correction_pass"]["stage"]
                        for stage in WORKFLOW["stages"]
                        if "correction_pass" in stage)
RETRY_ENTRY = INSPECTED_STAGE["on_failure"]["retry_routing"][RETRY_CATEGORY]["stage"]

#: The zero-based ordinal of each invocation the cases below stop, counted
#: from the definition: the inspected stage's first entry; the stage a
#: correction pass re-enters and the inspected stage after it, within the same
#: attempt; and the inspected stage's entry on the attempt a retry opens.
FIRST_ENTRY = STAGES.index(INSPECTED)
CORRECTION_REENTRY = FIRST_ENTRY + 1
JUDGED_AGAIN_IN_THE_PASS = (CORRECTION_REENTRY + STAGES.index(INSPECTED)
                            - STAGES.index(CORRECTION_ENTRY))
SECOND_ATTEMPTS_ENTRY = (FIRST_ENTRY + 1 + STAGES.index(INSPECTED)
                         - STAGES.index(RETRY_ENTRY))

#: Enough retries for the one case that reaches a second attempt, owned here.
RULES = {
    "max_retries": 2,
    "blocked_paths": [".git/", ".harness/runs/", "rules/"],
}


def findings_name(attempt: int = 1) -> str:
    return story_inspection.findings_artifact_file(ARTIFACT, attempt)


def held_name(attempt: int = 1) -> str:
    return story_inspection.held_artifact_file(ARTIFACT, attempt)


def decisions_name(attempt: int = 1) -> str:
    """The attempt's decisions record: the accounting a verdict writes, whose
    presence since story-244 tells a paused resume a verdict is on record."""
    return story_inspection.accounting_artifact_file(ARTIFACT, attempt)


def take_the_decisions_record_away(run: Run) -> None:
    """Remove the attempt's decisions record between two processes, as a write
    that failed would have left it, so nothing tells the resume a verdict of
    the attempt was made."""
    record = run.run_dir / decisions_name()
    assert record.is_file()
    record.unlink()


# --------------------------------------------------------------------------
# The readings, the Inspector and the stage runner
# --------------------------------------------------------------------------


def found_here(slug: str, paths: list[str], marker: str) -> dict:
    """The borrowed fixture's finding, naming this module's workflow rather
    than the one that fixture materializes: the inspection drops a finding
    naming a workflow the harness does not define, so a finding carrying the
    borrowed name would reach no stage."""
    return {**finding(slug, paths, marker), "workflow": WORKFLOW["name"]}


def reading(when: str) -> tuple[dict, dict]:
    """One look the Inspector takes: a finding about the change, routed to
    the inspected stage, and one about the file beside it, held for the run's
    completion — each marked with when it was made."""
    mark = when.upper()
    return (
        found_here(f"zzz-{when}-own", [CHANGED_FILE],
                   f"MARKER-{mark}-OWN the change, as read {when}"),
        found_here(f"zzz-{when}-beside", [SIBLING_FILE],
                   f"MARKER-{mark}-BESIDE the file beside it, as read {when}"),
    )


FIRST, SECOND, THIRD = (reading(when) for when in ("first", "second", "third"))


def bodies(*readings) -> list[str]:
    return sorted(found["body"] for one in readings for found in one)


class Lapsing(Drifting):
    """The Inspector that reads differently on each invocation, whose login can
    lapse: while `logged_in` is false, every invocation stops as a lapsed login
    does and writes nothing, and is counted in `lapsed` rather than among the
    invocations that answered."""

    def __init__(self, target: Path, journal: Path, readings):
        super().__init__(target, journal, [list(one) for one in readings])
        self.logged_in = True
        self.lapsed: list[str] = []

    def __call__(self, prompt, **keywords):
        if self.logged_in:
            return super().__call__(prompt, **keywords)
        self.lapsed.append(prompt)
        with self.journal.open("a", encoding="utf-8") as handle:
            handle.write("inspection could not log in\n")
        return logged_out()


class Stopping(Runner):
    """The fixture's stage runner, with chosen invocations stopped.

    `stops` maps a zero-based invocation ordinal to the result that invocation
    returns in place of doing its work. A stopped invocation still records the
    prompt it was handed, so what each entry to a stage was given is read for
    every entry, and still writes a journal line of its own.
    """

    def __init__(self, target: Path, journal: Path, verdicts, stops):
        super().__init__(target, journal, list(verdicts))
        self.stops = dict(stops)
        self.invoked = 0

    def __call__(self, prompt, *, stage, **keywords):
        ordinal = self.invoked
        self.invoked += 1
        if ordinal in self.stops:
            self.calls.append(stage)
            self.prompts.setdefault(stage, []).append(prompt)
            with self.journal.open("a", encoding="utf-8") as handle:
                handle.write(stopped(stage) + "\n")
            return self.stops[ordinal]
        return super().__call__(prompt, stage=stage, **keywords)


#: The journal lines the fixture writes: the Inspector's for an invocation that
#: answered, the stage runner's for an entry to a stage, and this module's for
#: an entry that was stopped.
INSPECTED_LINE = "inspected"


def entered(stage: str) -> str:
    return f"stage {stage}"


def stopped(stage: str) -> str:
    return f"stage {stage} stopped"


BEFORE_THE_INSPECTED_STAGE = [entered(stage) for stage in STAGES[:FIRST_ENTRY]]


class Story:
    """One story driven through as many processes as a case asks for.

    One Inspector and one stage runner serve every process, so what the
    Inspector was asked and what each entry to the inspected stage was handed
    are read across the whole story rather than per process.
    """

    def __init__(self, target: Path, harness: Path, journal: Path, *,
                 readings, verdicts=(PASS,), stops=None):
        self.target = target
        self.harness = harness
        self.journal = journal
        self.inspector = Lapsing(target, journal, readings)
        self.runner = Stopping(target, journal, verdicts, stops or {})
        self.slept: list[float] = []

    def run(self, start_stage: str | None = None) -> Run:
        """One process, entering at `start_stage` where one is named, as
        `l5-run --stage` does. The Inspector goes where the imported autouse
        guard put its own, which restores the original when the test ends.

        The run is handed `capacity.fixed_clock`, the moment the stops this
        story returns set their resets from, so a reset inside the bound is
        exactly its offset from the decision however many runs came before it
        and however loaded the machine is."""
        agent_runner.run_agent = self.inspector
        code = story_coordinator.run_story(
            STORY_ID, self.harness, self.target, self.runner,
            start_stage=start_stage, sleep=self.slept.append,
            clock=capacity.fixed_clock)
        return Run(code, self.target, self.journal, self.inspector,
                   self.runner)

    @property
    def given(self) -> list[dict]:
        """The inspection record each entry to the inspected stage was handed,
        in order."""
        return [json.loads(rendered_findings(prompt).strip())
                for prompt in self.runner.prompts.get(INSPECTED, [])]


@pytest.fixture
def harness(tmp_path) -> Path:
    return materialize(WORKFLOW, tmp_path / "paused-inspection-harness",
                       rules=RULES)


@pytest.fixture
def story(tmp_path, harness):
    """A builder, so one case can hold a story and its control side by side.
    Each story has a target of its own, configured with the capacity module's
    bound so a capacity stop inside it is waited out in place."""
    def make(name: str = "story", **keywords) -> Story:
        target = build_target(
            tmp_path / name, workflow=WORKFLOW["name"],
            max_pause_wait_seconds=capacity.PAUSE_BOUND)
        return Story(target, harness, tmp_path / f"{name}-journal.txt",
                     **keywords)
    return make


def kept_copies(run: Run, name: str) -> list[Path]:
    """Every file named `name` beneath the run directory other than the one at
    its root."""
    return sorted(path for path in run.run_dir.rglob(name)
                  if path.parent != run.run_dir)


def findings_in(path: Path) -> list:
    return json.loads(path.read_text(encoding="utf-8"))["findings"]


def kept_holding(run: Run, name: str, found: list) -> list[Path]:
    """The kept copies of `name` whose findings are exactly `found`."""
    return [path for path in kept_copies(run, name) if findings_in(path) == found]


def filed(run: Run, *findings: dict) -> list[str]:
    """The bodies of those of `findings` the run's queue holds, matched against
    each entry whole: a finding's own words say which finding was filed."""
    entries = [json.dumps(entry) for entry in run.queue]
    return sorted(found["body"] for found in findings
                  if any(found["body"] in entry for entry in entries))


#: The two kinds of pause, each as the stop an invocation returns.
PAUSES = {
    "login": logged_out,
    "capacity": lambda: out_of_capacity(None),
}


# --------------------------------------------------------------------------
# The inspection is made again, and the stage reads the new reading
# --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(PAUSES))
def test_a_paused_run_resumed_in_a_fresh_process_is_inspected_again(story,
                                                                    kind):
    """The pause lands on the inspected stage's invocation, after the
    inspection made its first reading. A fresh process resumes it: the
    inspection is made again before the stage runs, the stage is handed the
    new reading rather than the first, and the first is kept beneath the run
    directory, findings record and held record alike."""
    subject = story(readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: PAUSES[kind]()})

    first = subject.run()
    assert first.code == story_coordinator.PAUSE_EXIT_CODE
    assert first.state["status"] == "paused"
    assert first.state["current_stage"] == INSPECTED
    assert len(subject.inspector.invocations) == 1

    second = subject.run()
    assert second.code == 0
    assert len(subject.inspector.invocations) == 2
    assert second.lines == BEFORE_THE_INSPECTED_STAGE + [
        INSPECTED_LINE, stopped(INSPECTED), INSPECTED_LINE, entered(INSPECTED)]

    given = subject.given
    assert [one["findings"] for one in given] == [[FIRST[0]], [SECOND[0]]]
    assert given[1]["attempt"] == 1
    assert second.findings_record(1)["findings"] == [SECOND[0]]

    assert len(kept_holding(second, findings_name(), [FIRST[0]])) == 1
    assert len(kept_holding(second, held_name(), [FIRST[1]])) == 1


def test_a_capacity_pause_waited_out_in_place_is_inspected_again(story):
    """The other resume path: the reset falls inside the bound, the wait is
    taken in the same process, and the inspected stage is re-entered — after
    the inspection is made again."""
    subject = story(readings=[FIRST, SECOND], stops={
        FIRST_ENTRY: out_of_capacity(capacity.INSIDE_THE_BOUND)})

    run = subject.run()

    assert run.code == 0
    # One wait, in pieces, to the reset and the margin the stage is restarted
    # after it: the reset is set against the clock the run is handed, so the
    # wait is exactly that long however loaded the machine is.
    assert subject.slept
    assert sum(subject.slept) == float(capacity.INSIDE_THE_BOUND
                                       + capacity.MARGIN)
    assert len(subject.inspector.invocations) == 2
    assert run.lines == BEFORE_THE_INSPECTED_STAGE + [
        INSPECTED_LINE, stopped(INSPECTED), INSPECTED_LINE, entered(INSPECTED)]
    assert [one["findings"] for one in subject.given] == \
        [[FIRST[0]], [SECOND[0]]]
    assert len(kept_holding(run, findings_name(), [FIRST[0]])) == 1


def test_an_inspection_whose_own_call_lost_its_login_is_made_again(story):
    """The case the story was written for. The login lapses while the
    inspection's own call is being made, so the inspection could not be made
    and its record says so; the stage's call then fails the same way and the
    run pauses. Once the developer has logged in, the resumed run makes the
    inspection again, and the stage is handed a reading rather than the
    statement that none could be made. The statement is kept."""
    subject = story(readings=[FIRST], stops={FIRST_ENTRY: logged_out()})
    subject.inspector.logged_in = False

    first = subject.run()
    assert first.code == story_coordinator.PAUSE_EXIT_CODE
    assert subject.inspector.lapsed
    assert subject.inspector.invocations == []
    assert subject.given[0]["ran"] is False

    subject.inspector.logged_in = True
    second = subject.run()

    assert second.code == 0
    assert len(subject.inspector.invocations) == 1
    resumed = subject.given[1]
    assert resumed["ran"] is True
    assert resumed["findings"] == [FIRST[0]]
    kept = [json.loads(path.read_text(encoding="utf-8"))
            for path in kept_copies(second, findings_name())]
    assert [record["ran"] for record in kept] == [False]


#: What a record at the resumed attempt's name might say when the run resumes.
RECORDS_SAYING = {
    "that the inspection ran and found nothing":
        json.dumps({"ran": True, "findings": []}),
    "that the inspection could not be made":
        json.dumps({"ran": False, "reason": "no invocation answered",
                    "findings": []}),
    "nothing anything can parse": "{ this record was cut off mid-write",
}


@pytest.mark.parametrize("says", list(RECORDS_SAYING.values()),
                         ids=list(RECORDS_SAYING))
def test_what_a_record_says_does_not_decide_whether_it_is_set_aside(story,
                                                                    says):
    """The record at the attempt's name is replaced between the two processes
    by one saying something else. Whatever it says, it is set aside, kept
    exactly as it was, and the inspection is made again — so the set-aside is
    decided by where the run stands and by the record's name, and nothing read
    the record on the way: one that cannot be parsed would have stopped any
    reader of it."""
    subject = story(readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: logged_out()})
    first = subject.run()
    assert first.code == story_coordinator.PAUSE_EXIT_CODE
    (first.run_dir / findings_name()).write_text(says, encoding="utf-8")

    second = subject.run()

    assert second.code == 0
    assert len(subject.inspector.invocations) == 2
    assert subject.given[1]["findings"] == [SECOND[0]]
    kept = [path.read_text(encoding="utf-8")
            for path in kept_copies(second, findings_name())]
    assert kept == [says]


# --------------------------------------------------------------------------
# What is set aside is kept, and read by the run as any inspection is
# --------------------------------------------------------------------------


def test_the_filing_at_completion_files_what_a_resume_set_aside(story):
    """The run completes on the second reading, and its queue holds that
    reading's findings and the first's as well: since #704 the inspection a
    pause set aside is one the run made, and a finding only it found, which
    no verdict settled, is sent on once like any other. The stage is still
    handed the new reading, which the cases above hold.

    An uninterrupted story whose only reading is the first files exactly that
    reading's findings, which the same reading of the queue finds.
    """
    subject = story(readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: logged_out()})
    subject.run()
    completed = subject.run()
    assert completed.code == 0

    assert filed(completed, *FIRST, *SECOND) == bodies(FIRST, SECOND)

    control = story(name="uninterrupted", readings=[FIRST]).run()
    assert control.code == 0
    assert filed(control, *FIRST, *SECOND) == bodies(FIRST)


def test_a_second_pause_sets_aside_the_reading_the_first_resume_made(story):
    """A pause at the inspected stage, a resume that pauses there again, and a
    resume that completes. Each resume sets the current reading aside without
    overwriting the one kept before it, costs one more inspection, and the
    stage is handed the newest. Each reading set aside is still one the run
    made, so the queue holds every reading's findings, which no verdict
    settled, each once."""
    subject = story(readings=[FIRST, SECOND, THIRD], stops={
        FIRST_ENTRY: logged_out(), FIRST_ENTRY + 1: logged_out()})

    assert subject.run().code == story_coordinator.PAUSE_EXIT_CODE
    assert subject.run().code == story_coordinator.PAUSE_EXIT_CODE
    completed = subject.run()

    assert completed.code == 0
    assert len(subject.inspector.invocations) == 3
    assert [one["findings"] for one in subject.given] == \
        [[FIRST[0]], [SECOND[0]], [THIRD[0]]]
    kept = sorted(findings_in(path)[0]["body"]
                  for path in kept_copies(completed, findings_name()))
    assert kept == sorted([FIRST[0]["body"], SECOND[0]["body"]])
    assert filed(completed, *FIRST, *SECOND, *THIRD) == bodies(
        FIRST, SECOND, THIRD)


def test_an_escalated_resume_after_a_paused_one_carries_what_was_set_aside(
        story):
    """A pause, a paused resume that inspects again and then escalates, and an
    escalated resume that opens a new entry and inspects a third time. The
    escalated resume carries the run root's records into the entry's
    directory, and since #704 the record kept from before the pause goes with
    them, so the inspection a pause set aside is read with the entry it
    belongs to and the next pause numbers its own from the start again. No
    verdict of the closed entry was reached, so what both of its readings
    found is sent on once, beside the reading the run completed on.
    """
    subject = story(readings=[FIRST, SECOND, THIRD], stops={
        FIRST_ENTRY: logged_out(),
        FIRST_ENTRY + 1: failed(), FIRST_ENTRY + 2: failed()})

    assert subject.run().code == story_coordinator.PAUSE_EXIT_CODE
    assert subject.run().code == 2
    completed = subject.run()

    assert completed.code == 0
    assert len(subject.inspector.invocations) == 3
    assert subject.given[-1]["findings"] == [THIRD[0]]

    entry = story_coordinator.entry_dir(completed.run_dir, 1)
    [before_the_pause] = kept_holding(completed, findings_name(), [FIRST[0]])
    [carried] = kept_holding(completed, findings_name(), [SECOND[0]])
    assert before_the_pause.is_relative_to(entry)
    assert carried.is_relative_to(entry)
    assert story_coordinator.set_aside_dir(completed.run_dir, 1).exists() is False

    assert filed(completed, *FIRST, *SECOND, *THIRD) == bodies(
        FIRST, SECOND, THIRD)


# --------------------------------------------------------------------------
# Only where the run stands decides it
# --------------------------------------------------------------------------


def test_a_self_route_reenters_the_inspected_stage_without_inspecting_again(
        story):
    """The inspected stage's invocation fails at its work, carrying no stop,
    and re-runs itself in place within the attempt: it is handed the record
    already there, and nothing is set aside.

    The control is the identical story whose invocation lost its login
    instead: the same counts read a second inspection and a kept copy — so the
    single inspection and the empty search here are the self-route deciding.
    """
    subject = story(readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: failed()})
    run = subject.run()

    assert run.code == 0
    assert len(subject.inspector.invocations) == 1
    assert run.lines == BEFORE_THE_INSPECTED_STAGE + [
        INSPECTED_LINE, stopped(INSPECTED), entered(INSPECTED)]
    assert [one["findings"] for one in subject.given] == \
        [[FIRST[0]], [FIRST[0]]]
    assert kept_copies(run, findings_name()) == []

    control = story(name="paused-instead", readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: logged_out()})
    control.run()
    resumed = control.run()
    assert resumed.code == 0
    assert len(control.inspector.invocations) == 2
    assert len(kept_copies(resumed, findings_name())) == 1


def test_a_pause_at_a_stage_the_inspection_does_not_precede_sets_nothing_aside(
        story):
    """A passing verdict carrying a correctable finding sends a correction
    pass back through the attempt, and the login lapses at the stage the pass
    re-enters — after the inspection has been made for the attempt, and after
    the verdict that routed the pass wrote the attempt's decisions record. The
    resumed stage is not one the inspection precedes, so nothing is set aside,
    and the inspected stage, re-entered within the attempt, is handed the
    record already there.

    The same holds for the identical story whose decisions record is taken
    away between the processes, as a write that failed leaves it: with no
    verdict on record, the stage the run stood at is all that decides, and it
    is still not one the inspection precedes.

    The control is that story's twin whose login lapses one stage later, at
    the inspected stage itself, with its decisions record taken away too: the
    same counts read a second inspection and a kept copy — so the absences
    here are where the run stood deciding. Since story-244 the twin's
    decisions record has to be taken away for a set-aside to be due there: a
    pause at the inspected stage after a verdict keeps the records, which
    `tests/test_a_pause_after_a_verdict_loses_none_of_its_decisions.py` holds.
    """
    verdicts = [passing_with(CORRECTABLE_FINDING), PASS]
    subject = story(readings=[FIRST, SECOND], verdicts=verdicts,
                    stops={CORRECTION_REENTRY: logged_out()})
    paused = subject.run()
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused.state["current_stage"] == CORRECTION_ENTRY != INSPECTED
    assert (paused.run_dir / decisions_name()).is_file()
    run = subject.run()

    assert run.code == 0
    assert len(subject.inspector.invocations) == 1
    assert [one["findings"] for one in subject.given] == \
        [[FIRST[0]], [FIRST[0]]]
    assert kept_copies(run, findings_name()) == []

    elsewhere = story(name="paused-elsewhere-with-no-verdict-on-record",
                      readings=[FIRST, SECOND], verdicts=verdicts,
                      stops={CORRECTION_REENTRY: logged_out()})
    paused_elsewhere = elsewhere.run()
    assert paused_elsewhere.code == story_coordinator.PAUSE_EXIT_CODE
    take_the_decisions_record_away(paused_elsewhere)
    run_elsewhere = elsewhere.run()
    assert run_elsewhere.code == 0
    assert len(elsewhere.inspector.invocations) == 1
    assert [one["findings"] for one in elsewhere.given] == \
        [[FIRST[0]], [FIRST[0]]]
    assert kept_copies(run_elsewhere, findings_name()) == []

    control = story(name="paused-at-the-inspected-stage", readings=[FIRST, SECOND],
                    verdicts=verdicts,
                    stops={JUDGED_AGAIN_IN_THE_PASS: logged_out()})
    paused_there = control.run()
    assert paused_there.state["current_stage"] == INSPECTED
    take_the_decisions_record_away(paused_there)
    resumed = control.run()
    assert resumed.code == 0
    assert len(control.inspector.invocations) == 2
    assert control.given[-1]["findings"] == [SECOND[0]]
    assert len(kept_holding(resumed, findings_name(), [FIRST[0]])) == 1


def test_a_resume_sets_aside_the_current_attempts_records_and_no_earlier_ones(
        story):
    """A failed verdict opens a second attempt, and the login lapses at the
    inspected stage's entry on it. The resume sets aside the second attempt's
    reading and inspects it again; the first attempt's record stays at the run
    root, holding the first reading.

    The control for "no earlier attempt's record was set aside" is the same
    search under the current attempt's name, which finds the copy it kept.
    """
    subject = story(readings=[FIRST, SECOND, THIRD],
                    verdicts=[failing_into(RETRY_CATEGORY), PASS],
                    stops={SECOND_ATTEMPTS_ENTRY: logged_out()})
    paused = subject.run()
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused.state["retry_count"] == 1
    run = subject.run()

    assert run.code == 0
    assert len(subject.inspector.invocations) == 3
    assert run.findings_record(1)["findings"] == [FIRST[0]]
    assert run.findings_record(2)["findings"] == [THIRD[0]]
    assert kept_copies(run, findings_name(1)) == []
    assert len(kept_holding(run, findings_name(2), [SECOND[0]])) == 1


def test_a_run_paused_at_the_inspected_stage_and_resumed_earlier_is_inspected_again_there(
        story):
    """The inspected stage's invocation loses its login after the inspection
    made its first reading, and the developer resumes the run with `--stage`
    naming the workflow's first stage. The run goes forward within the same
    attempt and reaches the inspected stage again: the inspection is made a
    second time, the stage is handed the second reading rather than the
    interrupted first, and the first is kept beneath the run directory.

    The stage the resume names is not one the inspection precedes, so what
    sets the records aside here is the stage the run paused at — the one
    where the pause may have cost the inspection its own call.
    """
    resumed_at = STAGES[0]
    assert not WORKFLOW["stages"][0].get("inspection")
    subject = story(readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: logged_out()})

    paused = subject.run()
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused.state["current_stage"] == INSPECTED
    assert len(subject.inspector.invocations) == 1

    resumed = subject.run(start_stage=resumed_at)

    assert resumed.code == 0
    assert len(subject.inspector.invocations) == 2
    assert resumed.lines == (
        BEFORE_THE_INSPECTED_STAGE + [INSPECTED_LINE, stopped(INSPECTED)]
        + BEFORE_THE_INSPECTED_STAGE + [INSPECTED_LINE, entered(INSPECTED)])

    given = subject.given
    assert [one["findings"] for one in given] == [[FIRST[0]], [SECOND[0]]]
    assert given[1]["attempt"] == given[0]["attempt"]
    assert resumed.findings_record()["findings"] == [SECOND[0]]

    assert len(kept_holding(resumed, findings_name(), [FIRST[0]])) == 1
    assert len(kept_holding(resumed, held_name(), [FIRST[1]])) == 1


def test_a_run_paused_elsewhere_and_resumed_at_the_inspected_stage_is_inspected_again_only_with_no_verdict_on_record(
        story):
    """A passing verdict carrying a correctable finding sends a correction
    pass back through the attempt, and the login lapses at the stage the pass
    re-enters, after the inspection has been made for the attempt and after
    that verdict wrote the attempt's decisions record. The developer resumes
    the run with `--stage` naming the inspected stage. Since story-244 the
    decisions record keeps the attempt's records where they are: the
    inspection is not made again, the stage is handed the reading made before
    the pause, as an unpaused later look is, and nothing is set aside.

    The control is the identical story whose decisions record is taken away
    between the processes, as a write that failed leaves it, so no verdict of
    the attempt is on record: there the inspection is made again before the
    inspected stage runs, the stage is handed the new reading rather than the
    one made before the pause, and that one is kept. The stage the run paused
    at is not one the inspection precedes, so what sets the records aside
    there is the stage the resume names — the one execution re-enters at.
    """
    verdicts = [passing_with(CORRECTABLE_FINDING), PASS]
    subject = story(readings=[FIRST, SECOND], verdicts=verdicts,
                    stops={CORRECTION_REENTRY: logged_out()})

    paused = subject.run()
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused.state["current_stage"] == CORRECTION_ENTRY != INSPECTED
    assert len(subject.inspector.invocations) == 1
    assert (paused.run_dir / decisions_name()).is_file()

    kept = subject.run(start_stage=INSPECTED)

    assert kept.code == 0
    assert len(subject.inspector.invocations) == 1
    assert kept.lines == BEFORE_THE_INSPECTED_STAGE + [
        INSPECTED_LINE, entered(INSPECTED), stopped(CORRECTION_ENTRY),
        entered(INSPECTED)]

    given = subject.given
    assert [one["findings"] for one in given] == [[FIRST[0]], [FIRST[0]]]
    assert given[1]["attempt"] == given[0]["attempt"]

    assert kept_copies(kept, findings_name()) == []

    control = story(name="paused-elsewhere-with-no-verdict-on-record",
                    readings=[FIRST, SECOND], verdicts=verdicts,
                    stops={CORRECTION_REENTRY: logged_out()})

    paused_there = control.run()
    assert paused_there.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused_there.state["current_stage"] == CORRECTION_ENTRY != INSPECTED
    assert len(control.inspector.invocations) == 1
    take_the_decisions_record_away(paused_there)

    resumed = control.run(start_stage=INSPECTED)

    assert resumed.code == 0
    assert len(control.inspector.invocations) == 2
    assert resumed.lines == BEFORE_THE_INSPECTED_STAGE + [
        INSPECTED_LINE, entered(INSPECTED), stopped(CORRECTION_ENTRY),
        INSPECTED_LINE, entered(INSPECTED)]

    given = control.given
    assert [one["findings"] for one in given] == [[FIRST[0]], [SECOND[0]]]
    assert given[1]["attempt"] == given[0]["attempt"]

    assert len(kept_holding(resumed, findings_name(), [FIRST[0]])) == 1


# --------------------------------------------------------------------------
# A set-aside that cannot be made
# --------------------------------------------------------------------------


def test_a_set_aside_that_cannot_be_made_stops_the_run_before_the_stage(
        story, monkeypatch):
    """Moving the records fails, and the resume stops rather than letting the
    stage read the interrupted record: no stage is invoked, no inspection is
    made and the record is where it was. Until story-256 the resume raised;
    since then a write the run cannot make stops it the way every other stop
    does, so it returns the escalation's status, recorded as escalated, with a
    reason naming the move that failed.

    The control is the next process, with the move working again: it sets the
    record aside, inspects again and invokes the stage — so "no stage was
    invoked" is the failed move deciding rather than a run that could not have
    gone on.
    """
    subject = story(readings=[FIRST, SECOND],
                    stops={FIRST_ENTRY: logged_out()})
    paused = subject.run()
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    invoked = subject.runner.invoked
    asked: list[str] = []

    def refusing(source, destination, *args, **keywords):
        asked.append(Path(source).name)
        raise PermissionError(f"refusing to move {source}")

    with monkeypatch.context() as patched:
        patched.setattr(story_coordinator.shutil, "move", refusing)
        stopped = subject.run()

    # What failed was a move of the interrupted attempt's own records, so the
    # stop is the set-aside's rather than some other move's.
    assert asked
    assert set(asked) <= {findings_name(), held_name()}
    assert stopped.code == 2
    assert subject.runner.invoked == invoked
    assert len(subject.inspector.invocations) == 1
    assert paused.findings_record(1)["findings"] == [FIRST[0]]
    assert stopped.state["status"] == "escalated"
    escalated = [line for line in stopped.messages
                 if line.startswith("escalated:")]
    assert escalated and "move" in escalated[-1]

    resumed = subject.run()
    assert resumed.code == 0
    assert subject.runner.invoked > invoked
    assert len(subject.inspector.invocations) == 2
    assert subject.given[-1]["findings"] == [SECOND[0]]
