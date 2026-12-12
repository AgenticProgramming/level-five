"""An operation with enough history announces how long it is expected to take.

Every long step in a run announces itself before it starts and says what the
wait is worth, and what it said was self-referential: "as long as a suite
run", "about as long as a stage". story-173 keeps every measured duration in
a declared cross-run log and reads an estimate off that log at the moment a
step announces itself — per operation, the median of a bounded window of the
most recent observations — so the line says how long rather than only that
the step is long. Where too few observations exist the step says exactly what
it said before, so a fresh target announces nothing invented.

story-233 tells a stage's passes apart — its first completion in a story
from its later ones, each estimated from its own kind — and has every
announced figure say whether its time is part of the stage around it or comes
on top of the stages. Those two are held in
`tests/test_a_stage_is_estimated_from_passes_of_its_own_kind.py` and
`tests/test_an_estimate_says_whether_it_is_part_of_the_stage_around_it.py`;
what changes here is that the seeded stage observations below are each in a
story of their own, so each is the first completion the first entry to a
stage is estimated from, and that a check's clause carries the words saying
where its time falls.

This module holds the standing assertion in both halves and the properties
around it:

  * the estimate as a pure function of the log's records — the median, the
    window, the ordering by record timestamp, the minimum, and the records
    that are not observations;
  * the rendered clause, and the composer rendering it in place of the cost
    clause, with the words saying where its time falls, and rendering the
    unchanged line without one;
  * runs driven with the fake runner over a seeded duration log and over
    none: a figure derived from the history, today's wording where the
    history is absent or too thin, the window bounded by timestamp rather
    than by file order, and the same routing either way;
  * every timed operation leaving exactly one record per occurrence, a red
    fresh-clone run as well as a green one, the fresh-clone run announced
    in its own opening words before the verifier's start line while the
    revert check and the census announce as they did, the
    inspection in whichever position the workflow runs it, the untimed ones
    leaving none, and the nomination selector's permission reaching the log
    that records what happened and not the one that records how long it
    took;
  * the log found through its declaration, the estimate read by nothing that
    routes, and the constants that are constants rather than configuration.

Nothing here reaches a model: the coordinator makes no model call, and the
one inspection a completing run makes reaches a fake that finds nothing. The
workflows are built by `tests/conftest.py`'s builder rather than resolved out
of what this repository ships, and the histories are seeded under the target
the run works in rather than read out of this repository's own. Every absence
asserted here sits beside a demonstration that the same check reports the
violation it exists to catch.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import statistics
from pathlib import Path

import pytest

import agent_runner
import conftest
import harness_config
import inspection
import schema_validator
import story_coordinator

import test_coordinator_runs_the_suite as suite
import test_cross_run_history as cross
import test_inspection_findings_reach_the_story as pre_stage
from test_a_run_announces_what_it_is_waiting_on import (
    INSPECTION_KIND,
    SUITE_RERUN_KIND,
    SWEEP_KIND,
    history_in,
    messages_in,
)
from test_execution_history import COORDINATOR_SOURCE
from test_revert_check import (  # noqa: F401 - fixtures used by name
    NOMINATION_REPAIRED,
    enable_selection,
    forced_repair,
    harness_root as nominating_harness,
    target as nominating_target,
    with_nomination,
)
from test_revert_check import WRITING as NOMINATING_STAGE
from test_revert_check import run as nominating_run

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
STORY_ID = "story-001"

# --------------------------------------------------------------------------
# The declaration, read off the shipped schema: the subject of the assertions
# about what is declared, and the source of every field name below
# --------------------------------------------------------------------------

#: The fifth log, told apart by the pair of fields only a duration record
#: carries — the same derivation the coordinator makes, made here from the
#: schema directly so the coordinator's is checked against it below rather
#: than standing in for it.
DURATION_LOG = next(name for name, shape in cross.DECLARATIONS.items()
                    if "operation" in shape["properties"]
                    and "duration_seconds" in shape["properties"])
DECLARATION = cross.DECLARATIONS[DURATION_LOG]
REQUIRED = set(DECLARATION["required"])
TIMED_KINDS = set(cross.kinds_routed_to(DURATION_LOG))

#: The run's own history fields the projection derives rather than reads off
#: the entry. Named so `routed_entries` below can ask of an entry only what
#: the entry itself has to carry.
DERIVED = {"story_id", "status", "retry_count"}

#: The kind a stage's entry into the loop carries. The coordinator's own
#: vocabulary rather than a name a workflow declares, spelled here as the
#: modules reading the stream spell it.
STAGE_STARTED = "stage-started"

#: The clause, as the story states it and as a reader meets it. Written here
#: rather than derived from the renderer, because the claim below is that the
#: renderer produces this form and a pattern read out of it would agree with
#: itself whatever it rendered. Since story-233 a step's clause may carry,
#: after a semicolon inside the parentheses, the words saying whether its
#: time is part of a stage or on top of the stages; a stage's own start line
#: carries none. Those words are read from where the coordinator declares
#: them wherever they are asserted, so the pattern takes whatever they are.
CLAUSE = re.compile(
    r" \(Estimated run time: (\d+) (seconds?|minutes?)(?:; ([^()]*))?\)$")

WINDOW = story_coordinator.DURATION_ESTIMATE_WINDOW
MINIMUM = story_coordinator.DURATION_ESTIMATE_MINIMUM

#: The words an estimate carries when no stage's clock is running, read from
#: where the coordinator declares them.
ON_TOP = story_coordinator.ON_TOP_OF_STAGES


def without_clause(message: str) -> str:
    return CLAUSE.sub("", message)


def clause_of(message: str) -> str | None:
    """The whole clause as rendered, the words on where its time falls
    included."""
    found = CLAUSE.search(message)
    return found.group(0).strip() if found else None


def figure_of(message: str) -> str | None:
    """The figure the clause carries, in the words it is written in — "12
    minutes", "40 seconds"."""
    found = CLAUSE.search(message)
    return f"{found.group(1)} {found.group(2)}" if found else None


def figure_clause_of(message: str) -> str | None:
    """The clause with the words on where its time falls left out: the form
    a stage's start line carries, and the form every check carried before
    story-233."""
    figure = figure_of(message)
    return f"(Estimated run time: {figure})" if figure else None


def nesting_of(message: str) -> str | None:
    """The words a clause carries on whether its time is part of a stage or
    on top of the stages, or None where it carries none."""
    found = CLAUSE.search(message)
    return found.group(3) if found else None


@pytest.fixture(autouse=True)
def no_estimates_held_over():
    """The estimates are module state, established once per run and left in
    place when the run ends. A direct call below reads whatever the last run
    in this worker established, so each test starts and ends with none — and
    with no stage's clock recorded as running, since a run that escalated
    inside a stage leaves that record behind for the next direct call too."""
    story_coordinator.set_duration_estimates({})
    story_coordinator._stage_clock_stopped()
    yield
    story_coordinator.set_duration_estimates({})
    story_coordinator._stage_clock_stopped()


# ==========================================================================
# The estimate as a pure function of the records
# ==========================================================================

AN_OPERATION = "an-operation-this-module-named"
ANOTHER = "another-operation-this-module-named"


def stamp(index: int, year: int = 2026) -> str:
    """A timestamp in the history's own format, later for a larger index."""
    return f"{year}-01-{1 + index // 24:02d} {index % 24:02d}:00:00"


def observation(operation: str, seconds, when: str,
                story_id: str = "story-000") -> dict:
    """One record of the declared shape, keyed by the declaration's fields.

    Held to carrying every field the declared log requires and none it does
    not declare, whatever its required list holds. The values are the
    caller's: a caller building a line that is not an observation hands in
    one of the wrong type on purpose, so the shape and not the values is what
    is held here."""
    record = {"story_id": story_id, "operation": operation,
              "duration_seconds": seconds, "timestamp": when}
    assert REQUIRED <= set(record) <= set(DECLARATION["properties"]), (
        "the declared shape is not what this seeds")
    return record


def padded_around(median: float, values: list) -> list:
    """`values`, whose median is `median`, made up to at least the minimum an
    operation needs before it has a figure: one more at the median where the
    shortfall is odd, then pairs placed either side of it. Each addition
    leaves the median where it was, so the median of the list built is still
    `median`, worked out by hand."""
    assert statistics.median(values) == median, values
    built = list(values)
    shortfall = max(0, MINIMUM - len(built))
    if shortfall % 2:
        built.append(median)
    pairs = shortfall // 2
    for index in range(1, pairs + 1):
        offset = median * index / (pairs + 1)
        built += [median - offset, median + offset]
    assert len(built) >= MINIMUM, built
    return built


def story_of(index: int, year: int = 2026) -> str:
    """A story of the seeded history's own, one per index and year, and never
    the story a run below executes."""
    story = f"story-seeded-{year}-{index:03d}"
    assert story != STORY_ID
    return story


def observations(operation: str, values: list, first: int = 0,
                 year: int = 2026) -> list[dict]:
    """`values` observed in order, each one hour after the last and each in a
    story of its own.

    A story of its own makes a stage's observation that stage's first
    completion in its story, which is the kind a run's first entry to the
    stage is estimated from; a check's observations are one kind whatever
    story they are in, so for a check the stories change nothing.
    """
    return [observation(operation, seconds, stamp(first + index, year),
                        story_of(first + index, year))
            for index, seconds in enumerate(values)]


def passes_of(stage: str, firsts: list, laters: list, *, first: int = 0,
              year: int = 2026) -> list[dict]:
    """A stage's first completions and then its later ones, as a history
    records them.

    Each of `firsts` is the first completion of `stage` in a story of its
    own; each of `laters` comes after every one of them, in one of those
    stories in turn, so it is a later completion in a story that already
    holds one. Stamped an hour apart from `first` on, so the window and the
    ordering read them in the order given.
    """
    assert firsts or not laters, "a later pass needs a first before it"
    records = observations(stage, firsts, first, year)
    for index, seconds in enumerate(laters):
        story = story_of(first + index % len(firsts), year)
        records.append(observation(
            stage, seconds, stamp(first + len(firsts) + index, year), story))
    return records


def test_the_estimate_is_the_median_of_the_operations_observations():
    records = observations(AN_OPERATION, padded_around(720, [600, 900, 720]))
    assert story_coordinator.duration_estimates(records) == {AN_OPERATION: 720.0}


def test_each_operation_is_estimated_from_its_own_observations_alone():
    one = padded_around(100, [100, 100, 100])
    other = padded_around(700, [700, 700, 700])
    records = (observations(AN_OPERATION, one)
               + observations(ANOTHER, other, first=len(one)))
    assert story_coordinator.duration_estimates(records) == {
        AN_OPERATION: 100.0, ANOTHER: 700.0}


@pytest.mark.parametrize("count", [MINIMUM - 1, MINIMUM])
def test_an_operation_needs_the_minimum_before_it_has_a_figure(count: int):
    """One below the minimum has no entry; the minimum itself has one — the
    pair, so the threshold is the constant and not some other number."""
    records = observations(AN_OPERATION, [300] * count)
    estimates = story_coordinator.duration_estimates(records)
    assert (AN_OPERATION in estimates) == (count >= MINIMUM)


#: A window's worth of values whose median moves the moment a newer one joins
#: them and the oldest leaves: the older half at one figure and the newer at
#: another, the older half holding the odd one where the window is odd, so
#: dropping the oldest and adding a far outlier always moves the median.
#: Named for the window it was first written against; other modules import it
#: by this name.
TEN = [300] * (WINDOW - WINDOW // 2) + [900] * (WINDOW // 2)
MIDPOINT = statistics.median(TEN)
FAR_OUTLIER = 100_000


def test_the_window_is_bounded_and_an_older_observation_beyond_it_moves_nothing():
    """An observation older than a full window of others falls outside the
    window, and the figure is the median of the window.

    The control is the same observations with the outlier the *newest*
    instead: it is then inside the window and the figure moves, so the bound
    is doing the excluding rather than the outlier being ignored for some
    other reason.
    """
    assert len(TEN) == WINDOW
    older = observations(AN_OPERATION, [FAR_OUTLIER], first=0)
    recent = observations(AN_OPERATION, TEN, first=1)
    assert story_coordinator.duration_estimates(older + recent) == {
        AN_OPERATION: MIDPOINT}

    newest = observations(AN_OPERATION, [FAR_OUTLIER], first=1 + WINDOW)
    moved = story_coordinator.duration_estimates(recent + newest)
    assert moved[AN_OPERATION] != MIDPOINT


def test_the_window_is_taken_by_timestamp_and_not_by_the_order_records_arrive():
    """The same records handed over newest-first, oldest-first and shuffled
    give one figure: what is recent is decided by the timestamp each record
    carries, which is what lets a log gathered from segments whose names do
    not sort in time order be read correctly."""
    older = observations(AN_OPERATION, [FAR_OUTLIER], first=0)
    recent = observations(AN_OPERATION, TEN, first=1)
    in_time = older + recent
    reversed_order = list(reversed(in_time))
    interleaved = in_time[1::2] + in_time[::2]
    assert reversed_order != in_time and interleaved != in_time
    for arrangement in (in_time, reversed_order, interleaved):
        assert story_coordinator.duration_estimates(arrangement) == {
            AN_OPERATION: MIDPOINT}


def non_observations(operation: str) -> list[dict]:
    """Records of the declared shape that are not observations: a duration
    that is not a number — a string, null, a bool — and a timestamp that
    cannot be read."""
    return [
        observation(operation, "twelve", stamp(20)),
        observation(operation, None, stamp(21)),
        observation(operation, True, stamp(22)),
        observation(operation, 480, "not a timestamp"),
        observation(operation, 480, 1_700_000_000),
    ]


def test_a_record_that_is_not_an_observation_contributes_nothing_and_stops_nothing():
    """Skipped, and the figure is the median of the observations around it.
    The control is the same skipped records on their own: they are enough
    lines to clear the minimum, and yield no figure, so they are being skipped
    rather than counted. A line that is not an object at all is skipped the
    same way."""
    kinds = non_observations(AN_OPERATION) + ["not even an object"]
    skipped = [kinds[index % len(kinds)]
               for index in range(max(MINIMUM, len(kinds)))]
    valid = observations(AN_OPERATION, padded_around(720, [600, 900, 720]))
    assert story_coordinator.duration_estimates(
        skipped + valid) == {AN_OPERATION: 720.0}
    assert len(skipped) >= MINIMUM
    assert story_coordinator.duration_estimates(skipped) == {}


def test_no_records_at_all_yields_no_estimate():
    assert story_coordinator.duration_estimates([]) == {}


# ==========================================================================
# The rendered clause, and the composer
# ==========================================================================


@pytest.mark.parametrize("seconds, rendered", [
    (1, "(Estimated run time: 1 second)"),
    (12.4, "(Estimated run time: 12 seconds)"),
    (59, "(Estimated run time: 59 seconds)"),
    (60, "(Estimated run time: 1 minute)"),
    (80, "(Estimated run time: 1 minute)"),
    (180, "(Estimated run time: 3 minutes)"),
    (200, "(Estimated run time: 3 minutes)"),
    (720, "(Estimated run time: 12 minutes)"),
])
def test_the_clause_says_whole_minutes_or_whole_seconds_under_a_minute(
        seconds, rendered):
    assert story_coordinator.estimated_run_time(seconds) == rendered


def test_a_composed_line_with_an_estimate_carries_the_clause_in_place_of_the_cost():
    """The figure in the story's form, and inside its parentheses the words
    saying where its time falls — here on top of the stages, since no stage's
    clock is running for a direct call. Whether those words are right where a
    run stands is `tests/test_an_estimate_says_whether_it_is_part_of_the_
    stage_around_it.py`'s question; here it is the form of the line."""
    assert story_coordinator._announcement(
        "doing the long thing", "this takes a while", estimate=240) == \
        f"doing the long thing (Estimated run time: 4 minutes; {ON_TOP})"


def test_a_composed_line_without_an_estimate_is_what_it_was():
    """The two halves and the one separator, unchanged: the control for the
    line above, differing in the estimate alone."""
    assert story_coordinator._announcement(
        "doing the long thing", "this takes a while") == \
        "doing the long thing; this takes a while"
    assert story_coordinator._announcement(
        "doing the long thing", "this takes a while", estimate=None) == \
        "doing the long thing; this takes a while"


@pytest.mark.parametrize("cost", ["", " ", "\n\t "])
def test_an_estimate_does_not_excuse_an_empty_cost_clause(cost: str):
    """Refused with an estimate exactly as without one: the figure is present
    only where the history happens to hold enough, so a call that leaned on
    it would say nothing about the wait on a fresh target."""
    with pytest.raises(ValueError):
        story_coordinator._announcement("doing the long thing", cost,
                                        estimate=240)


def test_the_suite_rerun_announcer_reads_the_estimate_under_its_operation(
        tmp_path):
    """The announcer with an estimate held for the operation it names renders
    the figure; the same call naming no operation, and the same call naming
    one nothing is held for, render the clause they rendered before."""
    story_coordinator.set_duration_estimates({AN_OPERATION: 240.0})
    phrase = "for a reason this module made up"
    lines = {}
    for label, operation in (("named", AN_OPERATION), ("other", ANOTHER),
                             ("none", None)):
        run_dir = tmp_path / label
        run_dir.mkdir()
        story_coordinator._suite_rerun_started(
            run_dir, "a-stage", "an-artifact.json", phrase,
            operation=operation)
        [lines[label]] = messages_in(run_dir)

    assert lines["named"] == \
        f"re-running the suite {phrase} (Estimated run time: 4 minutes; {ON_TOP})"
    assert lines["other"] == lines["none"]
    assert clause_of(lines["none"]) is None
    assert lines["none"].startswith(f"re-running the suite {phrase}; ")


# ==========================================================================
# Runs over a seeded duration log, and over none
# ==========================================================================

WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        schemas={conftest.CHANGED_FILES: "changed-files"}),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="estimated-run-time-workflow",
)

STAGE_NAMES = [stage["name"] for stage in WORKFLOW["stages"]]
WRITING, VERIFYING = STAGE_NAMES

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}


@pytest.fixture
def configured_workflow() -> str:
    return WORKFLOW["name"]


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    return conftest.materialize_workflow(
        WORKFLOW, tmp_path / "estimated-run-time-harness")


class NoModel:
    """Stands in for `agent_runner.run_agent`, which the coordinator must
    never reach: only a completing run's inspection does, and the runs below
    have it switched off."""

    def __init__(self):
        self.calls = 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("the coordinator reached a model")


@pytest.fixture
def no_model(monkeypatch) -> NoModel:
    stand_in = NoModel()
    monkeypatch.setattr(agent_runner, "run_agent", stand_in)
    return stand_in


class Runner:
    """A fake agent runner that writes each stage's declared artifacts."""

    def __init__(self, target_root: Path):
        self.run_dir = conftest.run_dir_for(target_root, STORY_ID)
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, suite_command=None,
                 run_dir=None):
        self.calls.append(stage)
        if stage == WRITING:
            cross.write_json(self.run_dir / conftest.CHANGED_FILES, {
                "modified": ["src/app.py"], "created": [], "deleted": []})
            (self.run_dir / conftest.IMPLEMENTATION_SUMMARY).write_text(
                "Implemented.\n", encoding="utf-8")
            (Path(cwd) / "src" / "app.py").write_text(
                "print('changed')\n", encoding="utf-8")
        elif stage == VERIFYING:
            cross.write_json(self.run_dir / conftest.VERIFICATION_RESULT, PASS)
        return agent_runner.AgentResult(ok=True, result_text=f"{stage} done")


def history_dir_of(target_root: Path, story_id: str = STORY_ID) -> Path:
    """Where the run reads and writes the cross-run history: in the tree the
    run works in, resolved through the harness's own resolver."""
    return harness_config.history_dir(
        conftest.run_root_for(Path(target_root), story_id),
        harness_config.load_config(target_root))


def seed(target_root: Path, segments: dict[str, list[dict]],
         story_id: str = STORY_ID) -> None:
    """Write a duration log the run did not produce, one file per segment.

    The tree is created as the run would create it and the files are
    committed there, because a run refuses a dirty tree and the seeding may
    not be what refuses it.
    """
    tree = conftest.worktree_a_run_left(target_root, story_id)
    history = history_dir_of(target_root, story_id)
    for segment, records in segments.items():
        path = history / segment / DURATION_LOG
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(record) + "\n" for record in records),
                        encoding="utf-8")
    conftest.commit_setup(tree, "a duration history this run did not produce")


def duration_records(target_root: Path, story_id: str = STORY_ID) -> list[dict]:
    """Every record of the duration log, gathered as the run gathers it."""
    return [json.loads(line)
            for path in story_coordinator.history_log_files(
                history_dir_of(target_root, story_id), DURATION_LOG)
            for line in path.read_text(encoding="utf-8").splitlines() if line]


def run(target_root: Path, harness: Path) -> tuple[int, Runner, Path]:
    runner = Runner(target_root)
    code = story_coordinator.run_story(STORY_ID, harness, target_root, runner)
    return code, runner, conftest.run_dir_for(target_root, STORY_ID)


def stage_started_lines(run_dir: Path) -> dict[str, str]:
    """Each stage's entry line, from the run's own history, keyed by stage."""
    found = {}
    for entry in history_in(run_dir):
        if entry["event"] == STAGE_STARTED:
            found[entry["stage"]] = entry["message"]
    return found


def test_a_run_over_no_history_announces_every_stage_bare(
        target_root, harness_root, no_model):
    """The fallback, exercised rather than assumed: no history, and every
    stage-started line is the stage's name and nothing more."""
    assert duration_records(target_root) == []
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert no_model.calls == 0

    assert stage_started_lines(run_dir) == {
        name: f"{name} stage started" for name in STAGE_NAMES}
    assert [line for line in messages_in(run_dir) if clause_of(line)] == []


#: Enough observations of the writing stage for a figure, whose median is
#: twelve minutes, each the first completion in a story of its own — the kind
#: the run's first entry to the stage is estimated from. Seeded under a
#: segment of the history named for an earlier story.
SEEDED = padded_around(720, [600, 900, 720])
SEEDED_CLAUSE = story_coordinator.estimated_run_time(statistics.median(SEEDED))


def test_a_run_over_enough_history_announces_the_median_on_that_stage_alone(
        target_root, harness_root, no_model):
    """The standing claim's first half, and its control in the same run: the
    stage with enough observations announces the figure, in exactly the
    story's form, and the stage with none announces what it announced before."""
    seed(target_root, {"story-000": observations(WRITING, SEEDED)})
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert no_model.calls == 0

    lines = stage_started_lines(run_dir)
    assert lines[WRITING] == f"{WRITING} stage started {SEEDED_CLAUSE}"
    assert lines[VERIFYING] == f"{VERIFYING} stage started"
    # The same line, in the events log a person watches.
    assert f"{WRITING} stage started {SEEDED_CLAUSE}" in messages_in(run_dir)


@pytest.mark.parametrize("count", [MINIMUM - 1, MINIMUM])
def test_a_run_announces_a_figure_at_the_minimum_and_not_one_below_it(
        target_root, harness_root, no_model, count):
    seed(target_root, {"story-000": observations(WRITING, [720] * count)})
    code, _, run_dir = run(target_root, harness_root)
    assert code == 0

    line = stage_started_lines(run_dir)[WRITING]
    if count >= MINIMUM:
        assert line == f"{WRITING} stage started {SEEDED_CLAUSE}"
    else:
        assert line == f"{WRITING} stage started"


def test_an_observation_older_than_the_window_does_not_move_the_figure_a_run_announces(
        target_root, harness_root, no_model):
    """The window at run level: a window of recent observations and one far
    outlier older than all of them, and the run announces the median of the
    window."""
    seed(target_root, {"story-000": (
        observations(WRITING, [FAR_OUTLIER], first=0)
        + observations(WRITING, TEN, first=1))})
    code, _, run_dir = run(target_root, harness_root)
    assert code == 0
    assert stage_started_lines(run_dir)[WRITING] == (
        f"{WRITING} stage started "
        f"{story_coordinator.estimated_run_time(MIDPOINT)}")


#: Two segments whose names sort the other way round from their records'
#: timestamps: the segment sorting first holds the newer observations. So the
#: last window's worth in file order and the most recent window by timestamp
#: are different sets, and the figure says which one the run took.
NEWER_SEGMENT = "story-000-a"
OLDER_SEGMENT = "story-000-z"
NEWER_VALUES = [600] * WINDOW
OLDER_VALUES = [60] * WINDOW


def test_the_window_is_the_most_recent_by_timestamp_across_out_of_order_segments(
        target_root, harness_root, no_model):
    seed(target_root, {
        NEWER_SEGMENT: observations(WRITING, NEWER_VALUES, year=2026),
        OLDER_SEGMENT: observations(WRITING, OLDER_VALUES, year=2025),
    })
    # The premise: in file order the older records really do come last.
    files = story_coordinator.history_log_files(
        history_dir_of(target_root), DURATION_LOG)
    assert [path.parent.name for path in files] == [NEWER_SEGMENT, OLDER_SEGMENT]

    code, _, run_dir = run(target_root, harness_root)
    assert code == 0
    assert stage_started_lines(run_dir)[WRITING] == \
        f"{WRITING} stage started (Estimated run time: 10 minutes)"


def test_a_seeded_record_that_is_not_an_observation_neither_counts_nor_stops_the_run(
        target_root, harness_root, no_model):
    """Lines that are not observations of the stage, beside one fewer real
    observation than the minimum: the run completes, and the stage announces
    bare, because the lines that are not observations did not make up the
    shortfall. The control is the same lines beside enough observations, in
    the test below, where the run announces the median of the real ones."""
    seed(target_root, {"story-000": (
        non_observations(WRITING)
        + observations(WRITING, SEEDED[:MINIMUM - 1]))})
    code, runner, run_dir = run(target_root, harness_root)
    assert code == 0 and runner.calls == STAGE_NAMES
    assert stage_started_lines(run_dir)[WRITING] == f"{WRITING} stage started"


def test_the_same_non_observations_beside_enough_observations_still_yield_the_figure(
        target_root, harness_root, no_model):
    seed(target_root, {"story-000": (
        non_observations(WRITING) + observations(WRITING, SEEDED))})
    code, _, run_dir = run(target_root, harness_root)
    assert code == 0
    assert stage_started_lines(run_dir)[WRITING] == \
        f"{WRITING} stage started {SEEDED_CLAUSE}"


def test_a_seeded_log_changes_the_announcement_text_and_nothing_else(
        target_root, harness_root, tmp_path, no_model):
    """Two identical runs, one over a seeded duration log and one over none:
    the same stage sequence, retry count, exit code, recorded status and
    model calls, and an event stream that differs only in the clause.

    The control is that the streams *do* differ before the clause is taken
    out, so the equality after is the clause being the whole difference
    rather than two runs that were identical anyway.
    """
    seeded = tmp_path / "seeded-target"
    shutil.copytree(target_root, seeded, symlinks=True,
                    copy_function=story_coordinator.copy_with_current_access_time)
    seed(seeded, {"story-000": observations(WRITING, SEEDED)
                  + observations(VERIFYING, SEEDED, first=len(SEEDED))})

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
    assert [e["event"] for e in plain] == [e["event"] for e in seeded_history]
    assert [e.get("stage") for e in plain] == \
        [e.get("stage") for e in seeded_history]
    plain_messages = [e["message"] for e in plain]
    seeded_messages = [e["message"] for e in seeded_history]
    assert plain_messages != seeded_messages
    assert plain_messages == [without_clause(m) for m in seeded_messages]
    assert [m for m in plain_messages if clause_of(m)] == []
    assert [m for m in seeded_messages if clause_of(m)] == [
        f"{WRITING} stage started {SEEDED_CLAUSE}",
        f"{VERIFYING} stage started {SEEDED_CLAUSE}",
    ]


# ==========================================================================
# Every timed operation leaves one record per occurrence
# ==========================================================================

#: The workflow of `tests/test_coordinator_runs_the_suite.py`'s every-run
#: fixture with the suite census declared on the same stage, so one run makes
#: every timed check: the revert check's whole-suite fallthrough and the
#: census inside the writing stage, and the fresh-clone run before the
#: verifier's turn. The post-story inspection is turned on in the target.
CENSUS_ARTIFACT = "census-probe-result.json"

EVERY_TIMED = conftest.build_workflow(
    suite.authoring_stage(
        may_not_create=(suite.GOVERNED_PREFIX,),
        revert_check={"result": suite.REVERT_ARTIFACT,
                      "baseline": "stage-baseline"},
        suite_census={"result": CENSUS_ARTIFACT,
                      "baseline": "stage-baseline",
                      "paths": [suite.GOVERNED_PREFIX]}),
    suite.verifying_stage(),
    name="every-timed-operation-workflow")

TIMED_STAGES = [stage["name"] for stage in EVERY_TIMED["stages"]]
TIMED_WRITING, TIMED_VERIFYING = TIMED_STAGES
CLEAN_CLONE_ARTIFACT = next(s["clean_clone"]["result"]
                            for s in EVERY_TIMED["stages"] if "clean_clone" in s)

#: A census that prints one constant counter, so the check runs and permits
#: and the two censuses it takes are the only thing this module needs of it.
CENSUS_SCRIPT = 'import json\nprint(json.dumps({"constant": 1}))\n'
CENSUS_SCRIPT_REL = "census.py"

#: What the run's every timed operation is recorded under, derived from the
#: fixture's stage names and the coordinator's fixed names for the rest. The
#: suite-run operation is not among them: it names the working-tree suite run
#: an older harness made, and records under it are history a run reads rather
#: than writes.
EVERY_OPERATION = sorted([
    TIMED_WRITING, TIMED_VERIFYING,
    story_coordinator.REVERT_CHECK_OPERATION,
    story_coordinator.SUITE_CENSUS_OPERATION,
    story_coordinator.CLEAN_CLONE_OPERATION,
    story_coordinator.INSPECTION_OPERATION,
])


def every_timed_target(tmp_path: Path) -> Path:
    root = suite.build_suite_target(tmp_path / "every-timed",
                                    workflow=EVERY_TIMED["name"])
    suite.write(root / CENSUS_SCRIPT_REL, CENSUS_SCRIPT)
    config = root / ".harness" / "config.yaml"
    config.write_text(
        conftest.with_file_cap(config.read_text(encoding="utf-8"),
                               cross.INSPECTION_FILE_CAP)
        + "census_command: " + conftest.yaml_command(
            conftest.interpreter_command(root / CENSUS_SCRIPT_REL)) + "\n"
        + f"{inspection.SOURCE_DIRS_KEY}:\n  - {suite.GOVERNED_PREFIX}\n",
        encoding="utf-8")
    conftest.commit_setup(root, "the census and the inspection this run makes")
    return root


def every_timed_harness(tmp_path: Path) -> Path:
    root = suite.materialize(EVERY_TIMED, tmp_path / "every-timed-harness")
    (root / "prompts" / inspection.INSPECTOR_PROMPT).write_text(
        "# the template this fixture renders\n{{scope_paths}}\n",
        encoding="utf-8")
    return root


#: The two operations the every-timed run is seeded with enough history for,
#: so the same run shows a check's announcement carrying a figure beside the
#: checks announcing what they announced before.
SEEDED_CHECK = story_coordinator.CLEAN_CLONE_OPERATION
SEEDED_INSPECTION = story_coordinator.INSPECTION_OPERATION

#: What each is seeded with: enough observations for a figure, whose medians
#: are four minutes and forty seconds.
CHECK_OBSERVATIONS = padded_around(240, [240, 240, 240])
INSPECTION_OBSERVATIONS = padded_around(40, [30, 45, 40])


@pytest.fixture
def every_timed(tmp_path, monkeypatch):
    """One completing run making every timed operation, over a history that
    holds enough observations of the clean-clone check and the inspection and
    none of anything else."""
    inspector = cross.NoFindings()
    monkeypatch.setattr(agent_runner, "run_agent", inspector)
    target = every_timed_target(tmp_path)
    seed(target, {"story-000": (
        observations(SEEDED_CHECK, CHECK_OBSERVATIONS)
        + observations(SEEDED_INSPECTION, INSPECTION_OBSERVATIONS,
                       first=len(CHECK_OBSERVATIONS)))})
    harness = every_timed_harness(tmp_path)
    runner = suite.Runner(target, workflow=EVERY_TIMED)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    assert code == 0, conftest.run_dir_for(target, STORY_ID)
    assert runner.calls == TIMED_STAGES
    assert inspector.calls == 1, "the inspection made no invocation"
    return target, conftest.run_dir_for(target, STORY_ID)


def this_runs_records(target: Path) -> list[dict]:
    return [record for record in duration_records(target)
            if record.get("story_id") == STORY_ID]


def routed_entries(run_dir: Path) -> list[dict]:
    """The run's own entries the duration log's declaration selects: a kind
    its enum names, carrying every field it requires that the projection does
    not derive."""
    asked = REQUIRED - DERIVED
    return [entry for entry in story_coordinator.load_history(run_dir)
            if entry.get("event") in TIMED_KINDS
            and asked <= set(entry)]


def test_every_timed_operation_leaves_exactly_one_record(every_timed):
    """Each stage — the one that judges included, since its stage-started
    line reads an estimate under its own name like any other — each timed
    check, and the inspection: one record each, and no other."""
    target, run_dir = every_timed
    records = this_runs_records(target)
    left = sorted(record["operation"] for record in records)
    assert left == EVERY_OPERATION, (
        f"operations with no record: {sorted(set(EVERY_OPERATION) - set(left))}; "
        f"recorded more than once or unexpected: "
        f"{sorted(set(left) - set(EVERY_OPERATION)) or [o for o in set(left) if left.count(o) > 1]}")
    assert len(records) == len(routed_entries(run_dir))


def test_each_record_carries_exactly_the_declared_fields_and_a_numeric_duration(
        every_timed):
    target, _ = every_timed
    records = this_runs_records(target)
    assert records
    for record in records:
        assert set(record) == REQUIRED, record
        seconds = record["duration_seconds"]
        assert isinstance(seconds, (int, float)) and not isinstance(seconds, bool)
        assert seconds >= 0
        assert cross.EVENT not in record


def test_no_entry_of_any_other_kind_reaches_the_log(every_timed):
    """The run emitted kinds the log does not name and entries of named kinds
    that carry no duration — the announcements, the stage starts — and none
    of them is a record. The control is the projection itself: an entry of an
    unrouted kind carrying the duration fields still writes nothing, and an
    entry of a routed kind missing them writes nothing, while the same entry
    carrying both writes a record.

    That record is the entry's own values and the story the projection
    derives, taken for the fields the log declares, the event that selected
    it aside, so a field the entry carries and the log does not declare is
    left out of it."""
    target, run_dir = every_timed
    entries = story_coordinator.load_history(run_dir)
    assert {e["event"] for e in entries} - TIMED_KINDS, \
        "the run emitted only timed kinds, so there is nothing to keep out"
    assert len(this_runs_records(target)) == len(routed_entries(run_dir))

    fields = {"operation": AN_OPERATION, "duration_seconds": 12.5}
    unrouted = sorted(set(cross.RUN_KINDS) - TIMED_KINDS)[0]
    routed = sorted(TIMED_KINDS)[0]
    base = {"sequence": 1, "timestamp": stamp(0), "message": "an entry"}
    assert story_coordinator.history_record(
        {**base, cross.EVENT: unrouted, **fields}, [], STORY_ID, DECLARATION
    ) is None
    assert story_coordinator.history_record(
        {**base, cross.EVENT: routed}, [], STORY_ID, DECLARATION) is None
    entry = {**base, cross.EVENT: routed, **fields}
    record = story_coordinator.history_record(entry, [], STORY_ID, DECLARATION)
    declared = set(DECLARATION["properties"])
    assert set(fields) <= declared, declared
    assert record == {
        **{key: value for key, value in entry.items()
           if key in declared and key != cross.EVENT},
        "story_id": STORY_ID}
    # The entry's undeclared fields are not carried into the record. The
    # control: the entry itself carries them, so the same reading reports
    # them where they are present.
    undeclared = set(entry) - declared
    assert not undeclared.isdisjoint(entry), entry
    assert undeclared.isdisjoint(record), record


def test_a_check_with_enough_history_announces_the_figure_and_the_others_do_not(
        every_timed):
    """The standing claim at the checks: the fresh-clone run, seeded with
    enough observations, announces the figure in place of its clause; the
    revert check and the census, with none, announce with the clause they
    had and in the words they had; the inspection, seeded under a minute,
    says seconds.

    The fresh-clone run is announced after the writing stage completed and
    before the verifier's start line, and the inspection after the completed
    story, so each says its time comes on top of the stages — the words read
    from where the coordinator declares them. The fresh-clone line opens with
    the words the coordinator declares for it and carries nothing else but
    the figure."""
    _, run_dir = every_timed
    entries = history_in(run_dir)
    reruns = [e for e in entries if e["event"] == SUITE_RERUN_KIND]
    clean = [e for e in reruns if e["artifacts"] == [CLEAN_CLONE_ARTIFACT]]
    others = [e for e in reruns if e["artifacts"] != [CLEAN_CLONE_ARTIFACT]]
    assert len(clean) == 1, [e["message"] for e in reruns]
    assert sorted(artifact for e in others for artifact in e["artifacts"]) == \
        sorted([suite.REVERT_ARTIFACT, CENSUS_ARTIFACT]), \
        [e["message"] for e in reruns]

    [announced] = clean
    assert figure_clause_of(announced["message"]) == \
        "(Estimated run time: 4 minutes)"
    assert nesting_of(announced["message"]) == ON_TOP
    assert without_clause(announced["message"]) == \
        story_coordinator.FRESH_CLONE_OPENING
    assert "; this takes " not in announced["message"]
    position = entries.index(announced)
    verifier_started = next(
        index for index, entry in enumerate(entries)
        if entry["event"] == STAGE_STARTED
        and entry.get("stage") == TIMED_VERIFYING)
    writing_completed = max(
        index for index, entry in enumerate(entries)
        if entry.get("operation") == TIMED_WRITING)
    assert writing_completed < position < verifier_started
    for entry in others:
        assert clause_of(entry["message"]) is None, entry["message"]
        assert "; this takes " in entry["message"], entry["message"]
        assert entry["message"].startswith("re-running the suite "), \
            entry["message"]

    [inspecting] = [e for e in history_in(run_dir)
                    if e["event"] == INSPECTION_KIND]
    assert figure_clause_of(inspecting["message"]) == \
        "(Estimated run time: 40 seconds)"
    assert nesting_of(inspecting["message"]) == ON_TOP
    assert story_coordinator.INSPECTION_COST not in inspecting["message"]


def test_the_run_wrote_its_own_records_beneath_the_seeded_ones(every_timed):
    """The seeded records are untouched and still lead: the log was appended
    to and never rewritten, and nothing read them back into a decision."""
    target, _ = every_timed
    records = duration_records(target)
    seeded = [r for r in records if r["story_id"] != STORY_ID]
    assert len(seeded) == len(CHECK_OBSERVATIONS) + len(INSPECTION_OBSERVATIONS)
    assert records[:len(seeded)] == seeded


# ==========================================================================
# A red fresh-clone run is recorded as a green one is
# ==========================================================================

#: The two outcomes of a fresh-clone run, as the run's own input produces
#: them: the first verification below is given a red run and the second a
#: green one.
CLEAN_CLONE_OUTCOMES = ("clean-clone-failed", "clean-clone-passed")


def test_a_red_fresh_clone_run_leaves_a_duration_record_as_a_green_one_does(
        tmp_path, no_model):
    """The suite module's run whose first verification is given a red run
    and whose second a green one: both leave a record under the clean-clone
    operation, each carrying the duration its own event carried, so the log
    the next fresh-clone run is estimated from holds red runs as well as
    green.

    The control is the projection itself: the red run's event with its
    timing fields taken off writes no record, so the record above is there
    because the red run's event carries the duration, and not because the
    log takes every event of the kind."""
    target = suite.build_suite_target(tmp_path / "red-then-green")
    harness = suite.materialize(suite.WORKFLOW,
                                tmp_path / "red-then-green-harness")
    code, runner, run_dir = suite.drive(
        target, harness,
        suite.plan_touching_nothing_after([suite.BROKEN, suite.REPAIR]),
        verdicts=[suite.FAILED, suite.PASS])
    assert code == 0 and runner.calls.count(suite.VERIFYING) == 2
    assert no_model.calls == 0

    outcomes = [entry for entry in history_in(run_dir)
                if entry["event"] in CLEAN_CLONE_OUTCOMES]
    assert tuple(entry["event"] for entry in outcomes) == CLEAN_CLONE_OUTCOMES
    for entry in outcomes:
        assert entry["operation"] == story_coordinator.CLEAN_CLONE_OPERATION
        assert isinstance(entry["duration_seconds"], (int, float))

    recorded = [record["duration_seconds"]
                for record in this_runs_records(target)
                if record["operation"] == story_coordinator.CLEAN_CLONE_OPERATION]
    assert recorded == [entry["duration_seconds"] for entry in outcomes]

    red = outcomes[0]
    untimed = {key: value for key, value in red.items()
               if key not in ("operation", "duration_seconds")}
    assert story_coordinator.history_record(
        red, [], STORY_ID, DECLARATION) is not None
    assert story_coordinator.history_record(
        untimed, [], STORY_ID, DECLARATION) is None


# ==========================================================================
# The inspection is timed in whichever position the workflow runs it
# ==========================================================================

#: The pre-stage fixture of `tests/test_inspection_findings_reach_the_story.py`:
#: a workflow whose judging stage declares the inspection, so it runs before
#: that stage on every attempt rather than once after the run. Both positions
#: share one invocation, so the record is under the one name either way.
PRE_STAGE_STORY_ID = pre_stage.STORY_ID
assert PRE_STAGE_STORY_ID == STORY_ID, "the seeded history is keyed by story"


@pytest.fixture
def pre_stage_target(tmp_path) -> Path:
    return pre_stage.build_target(tmp_path / "pre-stage-target")


#: The retry ceiling the pre-stage harness declares: the one backward retry
#: the per-attempt test below drives, set here rather than read from the
#: shipped allowance.
PRE_STAGE_MAX_RETRIES = 1


@pytest.fixture
def pre_stage_harness(tmp_path) -> Path:
    return pre_stage.materialize(
        pre_stage.WORKFLOW, tmp_path / "pre-stage-harness",
        rules={**harness_config.load_rules(conftest.HARNESS_ROOT),
               "max_retries": PRE_STAGE_MAX_RETRIES})


def inspection_records(target: Path) -> list[dict]:
    return [record for record in this_runs_records(target)
            if record["operation"] == story_coordinator.INSPECTION_OPERATION]


def test_the_pre_stage_inspection_leaves_one_record_per_attempt(
        pre_stage_target, pre_stage_harness, tmp_path, no_model):
    """A failed verdict routes a retry, so the run reaches attempt 2 and the
    judging stage is inspected twice: two invocations, and two `inspection`
    records for this story — one per occurrence, in the pre-stage position,
    under the same name the post-story position records under.

    The control is the run's own count of invocations, which the records must
    equal rather than merely be non-empty; and the every-timed run above,
    whose one post-story inspection left one.
    """
    run = pre_stage.drive(
        pre_stage_target, pre_stage_harness, tmp_path,
        verdicts=[pre_stage.failing_into(pre_stage.RETRY_CATEGORY),
                  pre_stage.PASS])
    assert run.code == 0, run.messages
    assert run.state["retry_count"] == 1
    assert len(run.inspector.invocations) == 2
    assert no_model.calls == 0

    records = inspection_records(pre_stage_target)
    assert len(records) == len(run.inspector.invocations)
    for record in records:
        assert set(record) == REQUIRED, record
        seconds = record["duration_seconds"]
        assert isinstance(seconds, (int, float)) and not isinstance(seconds, bool)
    # The records are of the pre-stage position: read off the shared journal,
    # each invocation immediately precedes an entry to the judging stage, and
    # the run's last line is a stage rather than an inspection after it.
    lines = run.lines
    assert lines.count("inspected") == 2
    for index, line in enumerate(lines):
        if line == "inspected":
            assert lines[index + 1] == f"stage {pre_stage.JUDGING}", lines
    assert lines[-1] != "inspected"


def test_the_pre_stage_inspection_announces_with_the_figure_its_history_holds(
        pre_stage_target, pre_stage_harness, tmp_path, no_model):
    """The same announcer in the other position: seeded with enough
    observations of the inspection, the pre-stage announcement carries the
    figure in place of its cost clause, and the same run over no history — the
    test above — announces it with the clause it had. Since story-233 the
    inspection runs before its stage's start line, so the figure says its
    time comes on top of the stages."""
    seed(pre_stage_target, {"story-000": observations(
        story_coordinator.INSPECTION_OPERATION,
        padded_around(40, [30, 45, 40]))})
    run = pre_stage.drive(pre_stage_target, pre_stage_harness, tmp_path)
    assert run.code == 0, run.messages

    inspecting = [e for e in history_in(run.run_dir)
                  if e["event"] == INSPECTION_KIND]
    assert len(inspecting) == 1
    assert figure_clause_of(inspecting[0]["message"]) == \
        "(Estimated run time: 40 seconds)"
    assert nesting_of(inspecting[0]["message"]) == ON_TOP
    assert story_coordinator.INSPECTION_COST not in inspecting[0]["message"]
    assert len(inspection_records(pre_stage_target)) == 1


# ==========================================================================
# The untimed steps leave no record
# ==========================================================================


def test_a_nomination_the_selector_decided_leaves_no_duration_record(
        nominating_target, nominating_harness):
    """The revert check's nomination selector permits the edits without the
    whole suite, and that permission is recorded where a permission is
    recorded and not as an observation of the revert check.

    The control is the every-timed run above, whose revert check fell through
    to the whole suite and did leave one; and within this run, the stages and
    the clean-clone check, which leave theirs.
    """
    enable_selection(nominating_target)
    code, _ = nominating_run(
        nominating_target, nominating_harness,
        {NOMINATING_STAGE: with_nomination(forced_repair, NOMINATION_REPAIRED)})
    assert code == 0

    run_dir = conftest.run_dir_for(nominating_target, STORY_ID)
    [permitted] = [e for e in history_in(run_dir)
                   if e["event"] == "revert-check-permitted"]
    assert "operation" not in permitted and "duration_seconds" not in permitted

    operations = [r["operation"] for r in duration_records(nominating_target)]
    assert story_coordinator.REVERT_CHECK_OPERATION not in operations
    assert story_coordinator.CLEAN_CLONE_OPERATION in operations
    assert NOMINATING_STAGE in operations


def test_the_sweep_is_named_by_no_duration_log(tmp_path):
    """Its kind is outside the log's enum, so an entry of that kind writes no
    record even when it carries the duration fields; the control is the same
    entry under a kind the enum names, which does."""
    fields = {"operation": AN_OPERATION, "duration_seconds": 12.5}
    base = {"sequence": 1, "timestamp": stamp(0), "message": "a wait"}
    assert SWEEP_KIND not in TIMED_KINDS
    assert story_coordinator.history_record(
        {**base, cross.EVENT: SWEEP_KIND, **fields}, [], STORY_ID, DECLARATION
    ) is None
    assert story_coordinator.history_record(
        {**base, cross.EVENT: sorted(TIMED_KINDS)[0], **fields},
        [], STORY_ID, DECLARATION) is not None


# ==========================================================================
# Where the log is found, what reads the estimate, and what is a constant
# ==========================================================================


def test_the_coordinator_finds_the_log_through_its_declared_fields():
    """Located by the pair of fields only a duration record carries, never by
    filename: the same declarations with that pair removed from the log
    locate nothing, and a declaration set naming the log under another
    filename still locates it."""
    assert story_coordinator.duration_log_name(cross.DECLARATIONS) == DURATION_LOG

    stripped = json.loads(json.dumps(cross.DECLARATIONS))
    del stripped[DURATION_LOG]["properties"]["operation"]
    assert story_coordinator.duration_log_name(stripped) is None

    renamed = {("another-name.jsonl" if name == DURATION_LOG else name): shape
               for name, shape in cross.DECLARATIONS.items()}
    assert story_coordinator.duration_log_name(renamed) == "another-name.jsonl"


def test_the_estimate_is_read_only_by_the_announcers():
    """Every read of an estimate in the coordinator is handed straight to the
    composer or to the stage-started line's renderer — or, since story-318, to
    the entry the announcement writes, in the one field that carries it for
    the run's short account — with no function exempted, so no verdict,
    check, retry, routing decision or bound can be reading it. The control is
    a planted function that routes on one, which the same reader reports — and
    the same read planted into a function that computes a bound rather than
    routing, which it reports too, so a read is reported for where it goes and
    not for what its function does with it; and a read handed to the entry
    under another field, which it reports as well."""
    assert estimate_reads_outside_announcements(COORDINATOR_SOURCE) == []
    assert estimate_reads_in(COORDINATOR_SOURCE), \
        "the scan found no read at all, so it is looking nowhere"
    handed = fields_an_estimate_is_handed_to(COORDINATOR_SOURCE)
    assert len(handed) == 1 and handed <= ENTRY_FIELDS, handed

    planted_field = ('\n\ndef _planted_entry(run_dir):\n'
                     f'    {APPEND}(run_dir, "m", {min(handed)}=duration_estimate("z"))\n')
    assert estimate_reads_outside_announcements(
        COORDINATOR_SOURCE + planted_field) == []
    planted_other = ('\n\ndef _planted_other(run_dir):\n'
                     f'    {APPEND}(run_dir, "m", duration_seconds=duration_estimate("w"))\n')
    assert estimate_reads_outside_announcements(
        COORDINATOR_SOURCE + planted_other) == ["duration_estimate('w')"]

    planted = ('\n\ndef _planted_route(run_dir):\n'
               '    if duration_estimate("x") > 5:\n'
               '        return "escalate"\n')
    assert estimate_reads_outside_announcements(COORDINATOR_SOURCE + planted) == [
        "duration_estimate('x')"]

    # A read that is not routed on and not handed to a renderer is reported
    # too: a bound reading the estimate is a reader like any other, whatever
    # its function is called.
    planted_bound = ('\n\ndef _planted_bound(config):\n'
                     '    return 2 * duration_estimate("y")\n')
    assert estimate_reads_outside_announcements(
        COORDINATOR_SOURCE + planted_bound) == ["duration_estimate('y')"]

    inspecting = (REPO_ROOT / "orchestration" / "story_inspection.py").read_text(
        encoding="utf-8")
    assert estimate_reads_in(inspecting) == []
    assert "_duration_estimates" not in inspecting


#: The renderers an estimate may be handed to. The composer; the clause the
#: composer and the start line share; and, since story-233, the stage's start
#: line itself, which carries no cost clause and records the estimate it
#: rendered so an announcement inside the stage can repeat exactly that one.
#: Each of them other than the shared clause is held below to render through
#: that clause, so a name on this list cannot be a reader under another name.
RENDERERS = {"_announcement", "_with_estimate", "_stage_started_line"}

#: The one clause every renderer renders an estimate through.
SHARED_CLAUSE = "_with_estimate"

#: The coordinator's one write path, and the entry fields an estimate read for
#: an announcement may be handed to there, since story-318: the fields the
#: whole-story estimate's entry carries its figures in, read off the
#: coordinator's own composition of them, of which every step's start entry
#: carries its own estimate in one, for the run's short account to show. One
#: more place an estimate is handed, and nothing else: a read handed to the
#: append under any other field is a reader like any other.
APPEND = "append_event"
ENTRY_FIELDS = frozenset(story_coordinator.WholeStoryLine("", 0.0, 0.0, 0.0).fields())


def reads_in(tree: ast.AST) -> list[ast.Call]:
    return [node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "duration_estimate"]


def estimate_reads_in(source: str) -> list[ast.Call]:
    return reads_in(ast.parse(source))


def estimate_reads_outside_announcements(source: str) -> list[str]:
    tree = ast.parse(source)
    parents = _parents(tree)
    loose = []
    for read in reads_in(tree):
        if not handed_to_a_renderer(read, parents) \
                and handed_to_the_entry(read, parents) is None:
            loose.append(ast.unparse(read))
    return loose


def _parents(tree: ast.AST) -> dict[int, ast.AST]:
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    return parents


def handed_to_a_renderer(read: ast.Call, parents: dict[int, ast.AST]) -> bool:
    parent = parents.get(id(read))
    if isinstance(parent, ast.keyword):
        parent = parents.get(id(parent))
    return (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name)
            and parent.func.id in RENDERERS)


def handed_to_the_entry(read: ast.Call, parents: dict[int, ast.AST]) -> str | None:
    """The entry field `read` is handed to the append under, where it is one of
    `ENTRY_FIELDS`; None for a read handed anywhere else."""
    keyword = parents.get(id(read))
    if not isinstance(keyword, ast.keyword) or keyword.arg not in ENTRY_FIELDS:
        return None
    call = parents.get(id(keyword))
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) \
            and call.func.id == APPEND:
        return keyword.arg
    return None


def fields_an_estimate_is_handed_to(source: str) -> set[str]:
    """Every entry field the coordinator hands an estimate read to."""
    tree = ast.parse(source)
    parents = _parents(tree)
    return {field for read in reads_in(tree)
            if (field := handed_to_the_entry(read, parents)) is not None}


def renderers_not_rendering_through_the_clause(source: str) -> list[str]:
    """Each renderer other than the shared clause whose body hands the
    clause none of its parameters — which is what a function admitted as a
    renderer while reading the estimate for something else would look like."""
    functions = {node.name: node for node in ast.walk(ast.parse(source))
                 if isinstance(node, ast.FunctionDef)}
    loose = []
    for name in sorted(RENDERERS - {SHARED_CLAUSE}):
        function = functions[name]
        parameters = {argument.arg for argument in
                      function.args.args + function.args.kwonlyargs}
        handed = any(
            isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
            and call.func.id == SHARED_CLAUSE
            and parameters & {node.id for argument in call.args
                              for node in ast.walk(argument)
                              if isinstance(node, ast.Name)}
            for call in ast.walk(function))
        if not handed:
            loose.append(name)
    return loose


def test_every_renderer_an_estimate_may_be_handed_to_renders_it_through_the_one_clause():
    """The list of renderers is what the scan above trusts, so a name on it is
    held to being one: its body hands the estimate it was given to the shared
    clause. The control is a renderer planted under the same name that does
    something else with its argument, which the same reading reports."""
    assert renderers_not_rendering_through_the_clause(COORDINATOR_SOURCE) == []

    planted = ('\n\ndef _stage_started_line(name, estimate):\n'
               '    return "escalate" if estimate else name\n')
    assert renderers_not_rendering_through_the_clause(
        COORDINATOR_SOURCE + planted) == ["_stage_started_line"]


def test_the_estimates_table_is_touched_only_by_its_own_two_functions():
    """The module state is written by one function and read by one, so the
    figure a run announces with was established once from the startup read
    and nowhere else."""
    touching = functions_naming("_duration_estimates", COORDINATOR_SOURCE)
    # The module-level definition is the one mention outside a function.
    assert None in touching
    assert sorted(touching - {None}) == \
        ["duration_estimate", "set_duration_estimates"]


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


def test_the_window_and_the_minimum_are_the_storys_constants_and_not_configuration():
    """The window and the minimum are the coordinator's own: the target's
    configuration schema declares no key for either — with a copy of that
    schema carrying such a key as the control for the absence."""
    schema = schema_validator.load_schema("harness-config")
    assert estimate_keys_in(schema) == []
    planted = json.loads(json.dumps(schema))
    planted["properties"]["duration_estimate_window"] = {"type": "integer"}
    assert estimate_keys_in(planted) == ["duration_estimate_window"]


def estimate_keys_in(schema: dict) -> list[str]:
    return sorted(key for key in schema.get("properties", {})
                  if "estimate" in key)


def test_the_operation_field_and_the_new_kinds_are_declared_for_the_runs_own_history(
        target_root, harness_root, no_model):
    """What the run's own history declares: the field a completion entry
    carries beside its duration, and the enum naming every kind the duration
    log routes — so a kind the duration log names is one the run can emit.

    Held on a history the coordinator wrote: a timed completion carrying the
    field and a stage's entry into the loop without it both validate, so the
    field is declared and not required, and the completion with the field
    carrying a value of another type than the coordinator wrote is refused
    naming it, so the declaration types it."""
    code, _, run_dir = run(target_root, harness_root)
    assert code == 0
    entries = story_coordinator.load_history(run_dir)
    timed = next((entry for entry in entries
                  if entry.get(cross.EVENT) in TIMED_KINDS
                  and "operation" in entry), None)
    started = next((entry for entry in entries
                    if entry.get(cross.EVENT) == STAGE_STARTED
                    and "operation" not in entry), None)
    assert timed is not None, "the run wrote no timed completion carrying it"
    assert started is not None, "the run wrote no stage entry without it"

    run_schema = schema_validator.load_schema("execution-history")
    assert schema_validator.validate([timed, started], run_schema) == []
    retyped = {**timed, "operation": [timed["operation"]]}
    refused = schema_validator.validate([retyped], run_schema)
    assert any("operation" in problem for problem in refused), refused

    properties = run_schema["items"]["properties"]
    assert TIMED_KINDS <= set(properties[cross.EVENT]["enum"])
