"""Every announced estimate says whether its time is part of a stage or on top.

A run announces a stage's start with an estimate, and announces the long
steps inside and between stages with estimates of their own. A reader adding
them up could not tell whether a step's minutes were already inside the
stage's figure or came on top of it. story-233 has every announced estimate
say which: one announced while a stage's clock is running names that stage,
says its time is part of it, and repeats the estimate that stage's start line
gave in the same entry; one announced while no stage's clock is running says
its time comes on top of the stages. A line carrying no estimate reads as it
did before, and a stage's own start line carries no such words, since a
stage's time is what the others are part of or on top of.

A stage's clock runs from its start line to the entry that completes it —
the entry carrying the stage's own name as its operation, which is what
makes it an observation of that stage. So the words each announcement must
carry are derived here from where it stands among the run's own events, and
the words themselves are read from where the coordinator declares them:

  * the composition, called directly — on top with no stage running, part of
    a running stage with and without a figure on its start line, and a line
    with no estimate unchanged either way;
  * a run driven through every timed operation, the fresh-clone run before
    the verifier's start line and the inspection after the completed story
    among them, every operation seeded so every announcement carries a
    figure;
  * a run whose judging stage declares the inspection, retried, so the
    inspection runs before its stage's start line twice;
  * a run whose authoring stage is retried, so the census inside it is
    announced in two entries whose start lines gave two different figures,
    and each repeats its own, while the fresh-clone run before each
    verification says it comes on top;
  * a run whose stage has no figure while the check inside it has one, and
    whose fresh-clone run has none;
  * the words composed in one place, and the record of the running stage
    read by nothing but that composition.

Nothing here reaches a model: the one inspection a completing run makes and
the pre-stage inspections reach fakes that find nothing they are asked to
judge. The workflows are the ones the per-operation, coordinator-suite and
pre-stage inspection modules build, and the histories are seeded through the
first of those modules' helpers under each run's own target.
"""
from __future__ import annotations

import pytest

import agent_runner
import conftest
import story_coordinator

import test_an_operation_announces_what_it_has_taken_before as estimates
import test_coordinator_runs_the_suite as suite
import test_cross_run_history as cross
import test_inspection_findings_reach_the_story as pre_stage
from test_a_run_announces_what_it_is_waiting_on import (
    ANNOUNCEMENT_KINDS,
    history_in,
)
from test_an_operation_announces_what_it_has_taken_before import (  # noqa: F401
    no_model,                                           # fixture used by name
)
from test_execution_history import COORDINATOR_SOURCE

#: The words, read from where the coordinator declares them.
PART_OF = story_coordinator.PART_OF_STAGE
GIVEN = story_coordinator.STAGE_ESTIMATE_GIVEN
ON_TOP = story_coordinator.ON_TOP_OF_STAGES

STORY_ID = estimates.STORY_ID
STAGE_STARTED = estimates.STAGE_STARTED

CENSUS = story_coordinator.SUITE_CENSUS_OPERATION
CLEAN_CLONE = story_coordinator.CLEAN_CLONE_OPERATION


@pytest.fixture(autouse=True)
def nothing_held_over():
    """The estimates and the record of which stage's clock is running are
    module state a run leaves behind; each test here starts and ends with
    none."""
    story_coordinator.set_history_dir(None)
    yield
    story_coordinator.set_history_dir(None)


def expected_words(running: tuple[str, str | None] | None) -> str:
    """The words an estimate announced now must carry: on top where no
    stage's clock is running, and otherwise part of the running stage,
    repeating the figure its start line gave where it gave one."""
    if running is None:
        return ON_TOP
    stage, figure = running
    words = PART_OF.format(stage=stage)
    if figure is not None:
        words += GIVEN.format(figure=figure)
    return words


def where_they_stand(entries: list[dict]) -> list[tuple[dict, str]]:
    """Each announcement carrying an estimate, with the words where it stands
    among `entries` says it must carry.

    A stage's clock is running from its start line until the entry carrying
    the stage's own name as its operation, and the figure repeated is the one
    on that start line in that entry — read back off the line itself."""
    running: tuple[str, str | None] | None = None
    found = []
    for entry in entries:
        if entry["event"] == STAGE_STARTED:
            running = (entry["stage"], estimates.figure_of(entry["message"]))
        elif (running is not None and entry.get("operation") == running[0]
                and "duration_seconds" in entry):
            running = None
        elif (entry["event"] in ANNOUNCEMENT_KINDS
                and estimates.clause_of(entry["message"])):
            found.append((entry, expected_words(running)))
    return found


def assert_each_says_where_it_stands(entries: list[dict]) -> list[str]:
    """Every announced estimate carries the words its place says, and every
    announcement without one carries none of them. Returns the words, in the
    order the announcements were made."""
    checked = where_they_stand(entries)
    for entry, words in checked:
        assert estimates.nesting_of(entry["message"]) == words, entry["message"]
    assert unestimated_carrying_words(entries) == []
    return [words for _, words in checked]


def unestimated_carrying_words(entries: list[dict]) -> list[str]:
    """Announcements with no estimate whose line carries the words anyway."""
    _, closing = PART_OF.split("{stage}")
    return [entry["message"] for entry in entries
            if entry["event"] in ANNOUNCEMENT_KINDS
            and not estimates.clause_of(entry["message"])
            and (ON_TOP in entry["message"] or closing in entry["message"])]


# ==========================================================================
# The composition, called directly
# ==========================================================================

MESSAGE, COST = "doing the long thing", "this takes a while"
A_STAGE = "a-stage-this-module-named"


def test_with_no_stage_running_an_estimate_says_its_time_comes_on_top():
    assert story_coordinator._announcement(MESSAGE, COST, estimate=240) == \
        f"{MESSAGE} (Estimated run time: 4 minutes; {ON_TOP})"


def test_while_a_stage_runs_an_estimate_names_it_and_repeats_its_start_lines_figure():
    """The start line itself carries the figure and no words; an estimate
    announced after it names the stage and repeats that figure; a line with
    no estimate reads as it always did; and once the stage's clock stops the
    same estimate says it comes on top — so the words follow the clock and
    not anything about the line."""
    assert story_coordinator._stage_started_line(A_STAGE, 1500.0) == \
        f"{A_STAGE} stage started (Estimated run time: 25 minutes)"

    words = PART_OF.format(stage=A_STAGE) + GIVEN.format(figure="25 minutes")
    assert story_coordinator._announcement(MESSAGE, COST, estimate=240) == \
        f"{MESSAGE} (Estimated run time: 4 minutes; {words})"
    assert story_coordinator._announcement(MESSAGE, COST) == f"{MESSAGE}; {COST}"

    story_coordinator._stage_clock_stopped()
    assert story_coordinator._announcement(MESSAGE, COST, estimate=240) == \
        f"{MESSAGE} (Estimated run time: 4 minutes; {ON_TOP})"


def test_a_stage_whose_start_line_gave_no_figure_is_named_without_one():
    assert story_coordinator._stage_started_line(A_STAGE, None) == \
        f"{A_STAGE} stage started"
    assert story_coordinator._announcement(MESSAGE, COST, estimate=30) == \
        f"{MESSAGE} (Estimated run time: 30 seconds; {PART_OF.format(stage=A_STAGE)})"


def test_the_derivation_below_reports_a_line_whose_words_disagree_with_its_place():
    """The control for every run below: the same derivation over a stream
    whose one announcement stands inside a stage and says it is on top
    reports it, and over the same announcement made outside every stage it
    reports nothing."""
    started = {"event": STAGE_STARTED, "stage": A_STAGE,
               "message": f"{A_STAGE} stage started"}
    completed = {"event": "stage-completed", "stage": A_STAGE,
                 "message": "done", "operation": A_STAGE,
                 "duration_seconds": 1.0}
    on_top = {"event": sorted(ANNOUNCEMENT_KINDS)[0],
              "message": f"{MESSAGE} (Estimated run time: 4 minutes; {ON_TOP})"}

    [(_, inside)] = where_they_stand([started, on_top, completed])
    assert inside == PART_OF.format(stage=A_STAGE) != ON_TOP
    [(_, outside)] = where_they_stand([started, completed, on_top])
    assert outside == ON_TOP


# ==========================================================================
# Runs: each announcement says where it stands
# ==========================================================================


#: What each check's and the inspection's history holds, each a different
#: figure. Seeded at the minimum, beside a first pass of every stage, so every
#: announcement in the every-timed run carries a figure.
CHECKS_AND_THE_INSPECTION = {
    story_coordinator.REVERT_CHECK_OPERATION: 300.0,
    CENSUS: 30.0, CLEAN_CLONE: 360.0,
    story_coordinator.INSPECTION_OPERATION: 45.0,
}

#: A writing stage's first passes and the figure they render as on its start
#: line, and a judging stage's first passes.
WRITING_FIRST_PASS, WRITING_FIGURE = 1500.0, "25 minutes"
JUDGING_FIRST_PASS = 600.0


def seeded(operations: dict[str, float]) -> list[dict]:
    """Enough observations of each operation, each stage's its first
    completions in stories of their own."""
    records: list[dict] = []
    for offset, (operation, seconds) in enumerate(operations.items()):
        records += estimates.observations(operation, [seconds] * estimates.MINIMUM,
                                          first=offset * 10)
    return records


def test_in_a_run_through_every_timed_operation_each_estimate_says_where_it_stands(
        tmp_path, monkeypatch):
    """The revert check and the census inside the writing stage; the
    fresh-clone run after the writing stage completed and before the
    verifier's start line; the inspection after the completed story. Each
    says part of the stage it stands in, repeating that stage's start-line
    figure, or on top where it stands in none — and the fresh-clone run
    stands in none."""
    monkeypatch.setattr(agent_runner, "run_agent", cross.NoFindings())
    target = estimates.every_timed_target(tmp_path)
    writing, verifying = estimates.TIMED_STAGES
    estimates.seed(target, {"story-000": seeded({
        writing: WRITING_FIRST_PASS, verifying: JUDGING_FIRST_PASS,
        **CHECKS_AND_THE_INSPECTION})})
    harness = estimates.every_timed_harness(tmp_path)
    runner = suite.Runner(target, workflow=estimates.EVERY_TIMED)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    assert code == 0 and runner.calls == estimates.TIMED_STAGES

    entries = history_in(suite.run_dir_of(target))
    told = assert_each_says_where_it_stands(entries)
    announced = [entry for entry in entries
                 if entry["event"] in ANNOUNCEMENT_KINDS]
    assert len(told) == len(announced), "an announcement carried no figure"
    assert ON_TOP in told
    assert expected_words((writing, WRITING_FIGURE)) in told
    [fresh_clone] = [entry for entry in announced
                     if entry.get("artifacts") == [estimates.CLEAN_CLONE_ARTIFACT]]
    assert estimates.nesting_of(fresh_clone["message"]) == ON_TOP


def test_the_inspection_before_its_stage_says_its_time_comes_on_top_on_every_entry(
        tmp_path, no_model):
    """The judging stage declares the inspection and a retry brings it back,
    so the inspection runs twice, each time after the stage before it
    completed and before the judging stage's start line: no stage's clock is
    running, and both say so."""
    target = pre_stage.build_target(tmp_path / "pre-stage-target")
    harness = pre_stage.materialize(pre_stage.WORKFLOW,
                                    tmp_path / "pre-stage-harness")
    inspection = story_coordinator.INSPECTION_OPERATION
    estimates.seed(target, {"story-000": seeded({
        inspection: CHECKS_AND_THE_INSPECTION[inspection],
        pre_stage.JUDGING: JUDGING_FIRST_PASS})})
    run = pre_stage.drive(
        target, harness, tmp_path, findings=[pre_stage.OWN_FINDING],
        verdicts=[pre_stage.failing_into(pre_stage.RETRY_CATEGORY),
                  pre_stage.PASS])
    assert run.code == 0 and len(run.inspector.invocations) == 2

    assert assert_each_says_where_it_stands(history_in(run.run_dir)) == \
        [ON_TOP, ON_TOP]


#: The coordinator-suite module's workflow with a suite census declared on
#: its authoring stage. The census runs inside that stage's clock on every
#: entry to it, which makes it the step inside a stage below; the fresh-clone
#: run is made before the verifier's start line, while no stage's clock is
#: running.
CENSUS_INSIDE = conftest.build_workflow(
    suite.authoring_stage(suite_census={
        "result": estimates.CENSUS_ARTIFACT, "baseline": "stage-baseline",
        "paths": [suite.GOVERNED_PREFIX]}),
    suite.verifying_stage(),
    name="census-inside-a-stage-workflow")

AUTHORING, JUDGING = [stage["name"] for stage in CENSUS_INSIDE["stages"]]

# The premise the plans below rest on: the suite module's runner and plans
# are keyed by its stage names, which are this workflow's too.
assert [AUTHORING, JUDGING] == suite.STAGE_NAMES, CENSUS_INSIDE["stages"]


def suite_target(tmp_path, name: str, operations: dict[str, list]):
    """The coordinator-suite module's target, configured with the census its
    authoring stage declares, and its harness, with a history holding
    `operations` — each a stage's first and later passes, or a check's
    occurrences."""
    target = suite.build_suite_target(tmp_path / name,
                                      workflow=CENSUS_INSIDE["name"])
    suite.write(target / estimates.CENSUS_SCRIPT_REL, estimates.CENSUS_SCRIPT)
    config = target / ".harness" / "config.yaml"
    census = conftest.interpreter_command(target / estimates.CENSUS_SCRIPT_REL)
    config.write_text(config.read_text(encoding="utf-8")
                      + f"census_command: {conftest.yaml_command(census)}\n",
                      encoding="utf-8")
    conftest.commit_setup(target, "the census this target takes")
    harness = suite.materialize(CENSUS_INSIDE, tmp_path / f"{name}-harness")
    records: list[dict] = []
    for offset, (operation, (firsts, laters)) in enumerate(operations.items()):
        records += estimates.passes_of(operation, firsts, laters,
                                       first=offset * 10)
    estimates.seed(target, {"story-000": records})
    return target, harness


def fresh_clone_announcements(entries: list[dict]) -> list[dict]:
    """The announcements of the fresh-clone run, told apart by the record
    they carry, which the fixture's declaration names."""
    return [entry for entry in entries
            if entry["event"] in ANNOUNCEMENT_KINDS
            and entry.get("artifacts") == [suite.SUITE_ARTIFACT]]


def test_a_step_inside_a_stage_repeats_the_figure_its_own_entrys_start_line_gave(
        tmp_path, no_model):
    """The authoring stage is entered twice — the retry's entry a later
    pass, estimated from its own kind — and the census inside each entry
    repeats that entry's figure, so the two say different things. Between
    them, and after the second, the fresh-clone run before each verification
    says it comes on top: no stage's clock is running while it does."""
    minimum = estimates.MINIMUM
    target, harness = suite_target(tmp_path, "retried", {
        AUTHORING: ([WRITING_FIRST_PASS] * minimum, [180.0] * minimum),
        JUDGING: ([JUDGING_FIRST_PASS] * minimum, [60.0] * minimum),
        CENSUS: ([CHECKS_AND_THE_INSPECTION[CENSUS]] * minimum, []),
        CLEAN_CLONE: ([CHECKS_AND_THE_INSPECTION[CLEAN_CLONE]] * minimum, []),
    })
    code, runner, run_dir = suite.drive(
        target, harness,
        suite.plan_touching_nothing_after([suite.BROKEN, suite.REPAIR]),
        verdicts=[suite.FAILED, suite.PASS], workflow=CENSUS_INSIDE)
    assert code == 0 and runner.calls.count(AUTHORING) == 2

    entries = history_in(run_dir)
    told = assert_each_says_where_it_stands(entries)
    assert told == [expected_words((AUTHORING, WRITING_FIGURE)), ON_TOP,
                    expected_words((AUTHORING, "3 minutes")), ON_TOP]
    fresh = fresh_clone_announcements(entries)
    assert len(fresh) == runner.calls.count(JUDGING)
    for entry in fresh:
        assert estimates.nesting_of(entry["message"]) == ON_TOP


def test_a_step_inside_a_stage_with_no_figure_names_the_stage_and_a_step_without_one_reads_as_before(
        tmp_path, no_model):
    """Only the census has history: the authoring stage's start line is
    bare, so the census inside it names the stage without repeating a
    figure; the fresh-clone run has none, so its line is its opening and its
    cost clause, carrying none of the words."""
    target, harness = suite_target(tmp_path, "unestimated", {
        CENSUS: ([CHECKS_AND_THE_INSPECTION[CENSUS]] * estimates.MINIMUM, []),
    })
    code, _, run_dir = suite.drive(target, harness, workflow=CENSUS_INSIDE)
    assert code == 0

    entries = history_in(run_dir)
    assert assert_each_says_where_it_stands(entries) == \
        [PART_OF.format(stage=AUTHORING)]
    bare = [entry["message"] for entry in entries
            if entry["event"] in ANNOUNCEMENT_KINDS
            and not estimates.clause_of(entry["message"])]
    assert bare, "every announcement carried a figure, so none was read bare"
    for line in bare:
        assert line == story_coordinator._announcement(*line.split("; ", 1))
    [fresh] = fresh_clone_announcements(entries)
    assert fresh["message"] in bare
    assert fresh["message"].split("; ", 1)[0] == \
        story_coordinator.FRESH_CLONE_OPENING


# ==========================================================================
# One place composes the words, and nothing routes on the running stage
# ==========================================================================

#: The one function that composes the words.
COMPOSER = "estimate_nesting"


@pytest.mark.parametrize("words", ["PART_OF_STAGE", "STAGE_ESTIMATE_GIVEN",
                                   "ON_TOP_OF_STAGES"])
def test_the_words_are_composed_in_one_place_and_spelled_at_no_announcing_site(
        words):
    """Each piece of the words is named by its declaration and the composer
    alone, and the composer by the one composer of announcements, so no
    announcing site spells them. The control is a planted announcer spelling
    the piece itself, which the same reading reports."""
    assert estimates.functions_naming(words, COORDINATOR_SOURCE) == \
        {None, COMPOSER}
    assert estimates.functions_naming(COMPOSER, COORDINATOR_SOURCE) == \
        {"_announcement"}

    planted = ('\n\ndef _planted_announcer(run_dir):\n'
               f'    append_event(run_dir, "a step; " + {words}, kind="note")\n')
    assert estimates.functions_naming(words, COORDINATOR_SOURCE + planted) == \
        {None, COMPOSER, "_planted_announcer"}


#: The functions that may name the record of which stage's clock is running:
#: the start line that sets it, the stop that clears it, and the composer
#: that reads it.
RUNNING_STAGE = "_running_stage"
MAY_NAME_THE_RUNNING_STAGE = {None, "_stage_started_line",
                              "_stage_clock_stopped", COMPOSER}


def test_the_running_stage_is_read_only_to_compose_the_words():
    """Nothing routes, waits, stops or compares on which stage's clock is
    running. The control is a planted route reading it, which the same
    reading reports."""
    assert estimates.functions_naming(RUNNING_STAGE, COORDINATOR_SOURCE) == \
        MAY_NAME_THE_RUNNING_STAGE

    planted = ('\n\ndef _planted_route(run_dir):\n'
               f'    if {RUNNING_STAGE} is not None:\n'
               '        return "escalate"\n')
    assert estimates.functions_naming(RUNNING_STAGE,
                                      COORDINATOR_SOURCE + planted) == \
        MAY_NAME_THE_RUNNING_STAGE | {"_planted_route"}
