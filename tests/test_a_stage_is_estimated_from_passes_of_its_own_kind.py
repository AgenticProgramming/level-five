"""A stage's start line is estimated from earlier passes of the same kind.

A stage's first pass in a story does the whole of its work; a later pass — a
retry, a correction pass, a repair pass — redoes a fraction of it. The
estimate a start line announced was the median of a stage's last ten
completions of either kind, and most of those were short re-entries, so every
first pass ran long against it. story-233 estimates a stage twice: from its
first completions in a story, and from its later ones. A start line shows the
estimate of the kind its entry is, decided by one rule — a completion is its
stage's first in its story where nothing earlier in that story completed the
same stage — asked of the history the estimates are taken over and of the
run's own history for the entry starting. The checks and the inspection do
the same work every time and keep one estimate each, so the bound on waiting
for a turn at the suite, which reads the suite-run estimate, reads what it
read before.

This module holds:

  * the estimates as a pure function of the records: each kind from its own
    observations, with its own window and minimum, decided by timestamp and
    not by the order records arrive, and a pooled median shown to differ
    from both so a figure that pooled them could not pass;
  * the checks and the inspection pooled over every occurrence as before,
    and the suite-turn bound read off that same figure;
  * the one rule, as a function and as the one thing both of its readers
    call, and the live reader saying first, later, or that it cannot say;
  * runs driven with fake runners over seeded histories: a retry, a
    correction pass and a resume, each entry's start line carrying its own
    kind's figure; a kind with too little history carrying none, never the
    other kind's; and a seeded run and an unseeded one reaching the same
    stages, verdicts, retries, exit code and status, differing only in what
    they announce.

Nothing here reaches a model. The workflows are the ones
`tests/test_an_operation_announces_what_it_has_taken_before.py` and
`tests/test_inspection_findings_reach_the_story.py` build, the histories are
seeded under each run's own target through the first of those modules'
helpers, and each stage's figures are chosen so its first-pass median, its
later-pass median and the median of both together render as three different
lines.
"""
from __future__ import annotations

import ast
import json
import shutil
from pathlib import Path

import pytest

import conftest
import story_coordinator

import test_a_run_estimates_the_whole_story as whole
import test_an_operation_announces_what_it_has_taken_before as estimates
import test_coordinator_runs_the_suite as suite
import test_cross_run_history as cross
import test_inspection_findings_reach_the_story as pre_stage
from test_a_run_announces_what_it_is_waiting_on import (
    ANNOUNCEMENT_KINDS,
    history_in,
)
from test_an_operation_announces_what_it_has_taken_before import (  # noqa: F401
    configured_workflow,                                 # fixtures used by name
    harness_root,
    no_model,
)
from test_execution_history import COORDINATOR_SOURCE

STORY_ID = estimates.STORY_ID
STAGE_STARTED = estimates.STAGE_STARTED
WRITING, VERIFYING = estimates.STAGE_NAMES
WINDOW = estimates.WINDOW
MINIMUM = estimates.MINIMUM


@pytest.fixture(autouse=True)
def nothing_held_over():
    """The estimates, the running stage and the history directory are module
    state a run establishes and leaves behind. Each test here starts and ends
    with none, so a direct call reads only what the test established and a
    direct append writes into no earlier run's history."""
    story_coordinator.set_history_dir(None)
    yield
    story_coordinator.set_history_dir(None)


# ==========================================================================
# The estimates as a pure function of the records
# ==========================================================================

#: A stage name this module made up, so the records below are about the
#: estimates and not about any workflow.
STAGE = "a-stage-this-module-named"

#: First passes, and later passes spread over the same stories. The first
#: passes' median, the later passes' median and the median of all of them
#: together are different figures, so an estimate that pooled the two kinds
#: matches neither.
FIRSTS = [1500.0, 1800.0, 2100.0]
LATERS = [100.0, 200.0, 300.0, 400.0, 500.0]
FIRST_MEDIAN, LATER_MEDIAN, POOLED_MEDIAN = 1800.0, 300.0, 450.0


def established(records: list, stage_names=(STAGE,)) -> None:
    """Establish what a run would establish from `records`, handed
    `stage_names` as the loaded workflow's stages."""
    story_coordinator.set_duration_estimates(
        story_coordinator.duration_estimates(records, list(stage_names)))


def by_kind(stage: str = STAGE) -> tuple:
    """The estimate for `stage`'s first pass and for a later one."""
    return (story_coordinator.duration_estimate(stage, first_pass=True),
            story_coordinator.duration_estimate(stage, first_pass=False))


def test_a_stages_first_and_later_passes_are_each_estimated_from_their_own_kind():
    """The control is the same records handed over with no stage named, which
    is how they were read before: one figure, the pooled one, and it is
    neither of the two."""
    records = estimates.passes_of(STAGE, FIRSTS, LATERS)
    established(records)
    assert by_kind() == (FIRST_MEDIAN, LATER_MEDIAN)

    assert story_coordinator.duration_estimates(records) == {STAGE: POOLED_MEDIAN}
    assert POOLED_MEDIAN not in by_kind()


def test_which_pass_is_first_is_decided_by_timestamp_and_not_by_arrival():
    """The same records reversed and interleaved, so a later pass arrives
    before the first pass of its story: the figures do not move, because the
    first completion in a story is the one with no earlier timestamp."""
    records = estimates.passes_of(STAGE, FIRSTS, LATERS)
    for arrangement in (list(reversed(records)), records[1::2] + records[::2]):
        assert arrangement != records
        established(arrangement)
        assert by_kind() == (FIRST_MEDIAN, LATER_MEDIAN)


@pytest.mark.parametrize("thin", ["first", "later"])
def test_a_kind_below_the_minimum_has_no_estimate_whatever_the_other_kind_holds(
        thin):
    """One below the minimum in the thin kind and at or above it in the
    other: the thin kind has no figure — never the other kind's — and the
    other has its own, so the threshold is applied per kind."""
    if thin == "first":
        records = estimates.passes_of(STAGE, [1500.0] * (MINIMUM - 1),
                                      [300.0] * (MINIMUM + 1))
        expected = (None, 300.0)
    else:
        records = estimates.passes_of(STAGE, [1500.0] * MINIMUM,
                                      [300.0] * (MINIMUM - 1))
        expected = (1500.0, None)
    established(records)
    assert by_kind() == expected


def test_each_kind_keeps_a_window_of_its_own():
    """A window and one more first passes, the oldest far out, followed by
    more later passes than the window holds: the first-pass figure is the
    median of the most recent first passes alone. A window taken over both
    kinds together would hold later passes only."""
    firsts = [estimates.FAR_OUTLIER] + estimates.TEN
    laters = [60.0] * (WINDOW + 5)
    established(estimates.passes_of(STAGE, firsts, laters))
    assert by_kind() == (estimates.MIDPOINT, 60.0)


def test_a_stage_record_naming_no_story_is_counted_as_neither_kind():
    """Whether a completion is its stage's first in its story cannot be told
    without the story, so such a record is counted as neither kind rather
    than taken for either. The control is the same records with stories,
    which give each kind its figure."""
    unplaced = [{"operation": STAGE, "duration_seconds": 99_999.0,
                 "timestamp": estimates.stamp(200 + index)}
                for index in range(WINDOW)]
    established(unplaced)
    assert by_kind() == (None, None)

    established(estimates.passes_of(STAGE, FIRSTS, LATERS) + unplaced)
    assert by_kind() == (FIRST_MEDIAN, LATER_MEDIAN)


def test_an_entry_whose_kind_cannot_be_decided_carries_no_estimate():
    """Asked with no kind, the answer is no figure, though both kinds hold
    one."""
    established(estimates.passes_of(STAGE, FIRSTS, LATERS))
    assert None not in by_kind()
    assert story_coordinator.duration_estimate(STAGE, first_pass=None) is None


#: The checks and the inspection, each seeded with occurrences that would
#: split into a first-and-later pair if they were read as a stage's.
NOT_STAGES = (story_coordinator.SUITE_RUN_OPERATION,
              story_coordinator.CLEAN_CLONE_OPERATION,
              story_coordinator.INSPECTION_OPERATION)
EARLY, LATE = [60.0, 90.0, 120.0], [600.0, 900.0, 1200.0]
ALL_OF_THEM = 360.0


def test_a_check_and_the_inspection_each_keep_one_estimate_over_every_occurrence():
    """Each is asked by its operation alone and answers the median of all its
    occurrences, as before: split, the early ones would say 90 seconds and
    the late ones 900. The bound on waiting for a turn at the suite is the
    configured count of suite runs times that same suite-run figure — the
    count read from where the coordinator declares its default."""
    records = estimates.passes_of(STAGE, FIRSTS, LATERS, first=100)
    for offset, operation in enumerate(NOT_STAGES):
        records += estimates.passes_of(operation, EARLY, LATE, first=offset * 10)
    established(records)

    for operation in NOT_STAGES:
        assert story_coordinator.duration_estimate(operation) == ALL_OF_THEM
    count = float(story_coordinator.DEFAULT_SUITE_TURN_WAIT_SUITE_RUNS)
    assert story_coordinator.suite_turn_wait_seconds({}) == count * ALL_OF_THEM
    assert by_kind() == (FIRST_MEDIAN, LATER_MEDIAN)


# ==========================================================================
# The one rule, and its two readers
# ==========================================================================


def test_one_rule_says_whether_a_completion_is_its_stages_first_in_its_story():
    """A completion of the stage before it makes it a later pass. Nothing
    else does: another stage's completion, an escalation — which carries a
    duration and no operation — a self-routed entry, which carries neither,
    a duration that is not a number, and a line that is not an entry."""
    rule = story_coordinator.is_first_completion
    completion = {"operation": STAGE, "duration_seconds": 12.0}
    assert rule(STAGE, []) is True
    assert rule(STAGE, [completion]) is False

    for earlier in ({"operation": "another-stage", "duration_seconds": 12.0},
                    {"stage": STAGE, "duration_seconds": 12.0},
                    {"stage": STAGE},
                    {"operation": STAGE, "duration_seconds": True},
                    {"operation": STAGE, "duration_seconds": "twelve"},
                    "not an entry"):
        assert rule(STAGE, [earlier]) is True, earlier


def functions_calling(name: str, source: str) -> set[str]:
    """The functions in `source` whose bodies call `name`."""
    callers = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == name for call in ast.walk(node)):
            callers.add(node.name)
    return callers


#: The two readers of the rule: the one classifying the history an estimate
#: is taken over, and the one deciding the kind of the entry starting.
READERS = {"duration_estimates", "first_completion_in_run"}


def test_the_history_and_the_start_line_ask_the_one_rule_and_nothing_else_does():
    """Both readers call the rule, and no other function does, so the two
    cannot come to disagree about what a first pass is. The control is a
    planted third caller, which the same reading reports."""
    assert functions_calling("is_first_completion", COORDINATOR_SOURCE) == READERS

    planted = ('\n\ndef _planted_reader(entries):\n'
               '    return is_first_completion("x", entries)\n')
    assert functions_calling("is_first_completion",
                             COORDINATOR_SOURCE + planted) == \
        READERS | {"_planted_reader"}


def test_the_live_reader_says_first_later_or_that_it_cannot_say(tmp_path):
    """Read off the run's own history: first before the stage completed in
    it, later once it has, and no answer at all from a history that cannot
    be read — where the start line carries no estimate and the run goes on."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    story_coordinator.append_event(run_dir, f"{STAGE} stage started",
                                   kind=STAGE_STARTED, stage=STAGE)
    assert story_coordinator.first_completion_in_run(run_dir, STAGE) is True

    story_coordinator.append_event(run_dir, f"{STAGE} stage completed",
                                   kind="stage-completed", stage=STAGE,
                                   duration_seconds=12.0, operation=STAGE)
    assert story_coordinator.first_completion_in_run(run_dir, STAGE) is False

    unreadable = tmp_path / "unreadable"
    unreadable.mkdir()
    (unreadable / "execution-history.json").write_text(
        "not a history", encoding="utf-8")
    assert story_coordinator.first_completion_in_run(unreadable, STAGE) is None


# ==========================================================================
# Runs: each entry's start line carries its own kind's figure
# ==========================================================================

#: Each stage's first passes and later passes, and what each kind's median
#: renders as on a start line. Pooled, each stage's passes would render as a
#: figure that is neither of its own two.
WRITING_FIRSTS, WRITING_LATERS = [1500.0] * 3, [180.0] * 3
VERIFYING_FIRSTS, VERIFYING_LATERS = [600.0] * 3, [60.0] * 3
WRITING_FIRST, WRITING_LATER = "25 minutes", "3 minutes"
VERIFYING_FIRST, VERIFYING_LATER = "10 minutes", "1 minute"


def seeded_by_kind(laters: bool = True) -> list[dict]:
    """Both stages' first passes, and their later passes unless told not to."""
    return (estimates.passes_of(WRITING, WRITING_FIRSTS,
                                WRITING_LATERS if laters else [], first=0)
            + estimates.passes_of(VERIFYING, VERIFYING_FIRSTS,
                                  VERIFYING_LATERS if laters else [], first=10))


def started(stage: str, figure: str | None = None) -> str:
    """A start line in the story's form: the stage's name, and the clause
    where its kind has a figure."""
    line = f"{stage} stage started"
    return f"{line} (Estimated run time: {figure})" if figure else line


def start_lines(run_dir: Path) -> dict[str, list[str]]:
    """Every start line the run wrote, in order, by stage."""
    found: dict[str, list[str]] = {}
    for entry in history_in(run_dir):
        if entry["event"] == STAGE_STARTED:
            found.setdefault(entry["stage"], []).append(entry["message"])
    return found


class Runner(whole.Runner):
    """The whole-run module's fake runner, writing the verdicts asked for in
    order, with retry guidance beside a verdict recommending a retry."""

    def __call__(self, prompt, *, stage, **kwargs):
        result = super().__call__(prompt, stage=stage, **kwargs)
        if stage == VERIFYING:
            verdict = json.loads((self.run_dir / conftest.VERIFICATION_RESULT)
                                 .read_text(encoding="utf-8"))
            if verdict.get("retry_recommended"):
                cross.write_json(self.run_dir / conftest.RETRY_GUIDANCE,
                                 suite.GUIDANCE)
        return result


#: A failing verdict the workflow routes back to the writing stage.
RETRYING = {**whole.failing("this module's retry"), "retry_recommended": True}
#: A failing verdict recommending no retry, which escalates the run.
ESCALATING = whole.failing("this module's escalation")


def run(target: Path, harness: Path, verdicts: list,
        start_stage: str | None = None) -> tuple[int, Runner, Path]:
    runner = Runner(target, verdicts)
    code = story_coordinator.run_story(STORY_ID, harness, target, runner,
                                       start_stage)
    return code, runner, conftest.run_dir_for(target, STORY_ID)


def test_a_retry_estimates_each_stages_second_entry_from_its_later_passes(
        target_root, harness_root, no_model):
    """The first entry to each stage shows its first-pass figure and the
    entry the retry brings shows its later-pass figure. The premise that makes
    that a statement about kinds: the same history read without telling them
    apart gives each stage a figure that is neither of its own two."""
    pooled = story_coordinator.duration_estimates(seeded_by_kind())
    for stage, own in ((WRITING, (WRITING_FIRST, WRITING_LATER)),
                       (VERIFYING, (VERIFYING_FIRST, VERIFYING_LATER))):
        assert story_coordinator.estimated_run_time(pooled[stage]) not in \
            {f"(Estimated run time: {figure})" for figure in own}

    estimates.seed(target_root, {"story-000": seeded_by_kind()})
    code, runner, run_dir = run(target_root, harness_root,
                                [RETRYING, whole.PASS])
    assert code == 0 and runner.calls == [WRITING, VERIFYING] * 2
    assert no_model.calls == 0

    assert start_lines(run_dir) == {
        WRITING: [started(WRITING, WRITING_FIRST),
                  started(WRITING, WRITING_LATER)],
        VERIFYING: [started(VERIFYING, VERIFYING_FIRST),
                    started(VERIFYING, VERIFYING_LATER)],
    }


def test_a_kind_with_too_little_history_carries_no_figure_never_the_other_kinds(
        target_root, harness_root, no_model):
    """The same retry over a history holding first passes alone: the first
    entries show their figures, and the entries the retry brings show none —
    not the first-pass figure, which is the only one there is."""
    estimates.seed(target_root, {"story-000": seeded_by_kind(laters=False)})
    code, _, run_dir = run(target_root, harness_root, [RETRYING, whole.PASS])
    assert code == 0

    assert start_lines(run_dir) == {
        WRITING: [started(WRITING, WRITING_FIRST), started(WRITING)],
        VERIFYING: [started(VERIFYING, VERIFYING_FIRST), started(VERIFYING)],
    }


def test_after_a_resume_the_kind_is_read_off_every_entry_of_the_run(
        target_root, harness_root, no_model):
    """The first entry completes the writing stage and escalates at the
    judging one. Resumed at the writing stage, that stage has completed once
    in this story, so it shows its later-pass figure; the judging stage's
    only earlier entry ended in an escalation, which completes nothing, so it
    is still a first pass and shows that figure again."""
    estimates.seed(target_root, {"story-000": seeded_by_kind()})
    code, _, run_dir = run(target_root, harness_root, [ESCALATING])
    assert code == 2, "the first entry was meant to escalate"

    tree = conftest.run_root_for(target_root, STORY_ID)
    (tree / "src" / "app.py").write_text(
        "print('what the developer decided')\n", encoding="utf-8")
    conftest.commit_setup(tree, "what the developer decided to do")
    resumed_code, resumed_runner, _ = run(target_root, harness_root,
                                          [whole.PASS], start_stage=WRITING)
    assert resumed_code == 0 and resumed_runner.calls == [WRITING, VERIFYING]
    assert "resumed" in [entry["event"] for entry in history_in(run_dir)]

    assert start_lines(run_dir) == {
        WRITING: [started(WRITING, WRITING_FIRST),
                  started(WRITING, WRITING_LATER)],
        VERIFYING: [started(VERIFYING, VERIFYING_FIRST),
                    started(VERIFYING, VERIFYING_FIRST)],
    }


def test_a_correction_pass_estimates_the_stages_it_re_enters_from_their_later_passes(
        tmp_path, no_model):
    """A passing verdict carrying a correctable finding sends the run back to
    the validating stage and on to the judging one again inside the same
    attempt: both re-entries show their later-pass figures, and the writing
    stage, entered once, its first."""
    target = pre_stage.build_target(tmp_path / "correction-target")
    harness = pre_stage.materialize(pre_stage.WORKFLOW,
                                    tmp_path / "correction-harness")
    estimates.seed(target, {"story-000": (
        estimates.passes_of(pre_stage.WRITING, WRITING_FIRSTS, [], first=0)
        + estimates.passes_of(pre_stage.VALIDATING, WRITING_FIRSTS,
                              WRITING_LATERS, first=10)
        + estimates.passes_of(pre_stage.JUDGING, VERIFYING_FIRSTS,
                              VERIFYING_LATERS, first=20))})
    driven = pre_stage.drive(
        target, harness, tmp_path, findings=[pre_stage.OWN_FINDING],
        verdicts=[pre_stage.passing_with(pre_stage.CORRECTABLE_FINDING),
                  pre_stage.PASS])
    assert driven.code == 0
    assert driven.state["retry_count"] == 0

    assert start_lines(driven.run_dir) == {
        pre_stage.WRITING: [started(pre_stage.WRITING, WRITING_FIRST)],
        pre_stage.VALIDATING: [started(pre_stage.VALIDATING, WRITING_FIRST),
                               started(pre_stage.VALIDATING, WRITING_LATER)],
        pre_stage.JUDGING: [started(pre_stage.JUDGING, VERIFYING_FIRST),
                            started(pre_stage.JUDGING, VERIFYING_LATER)],
    }


#: Every kind whose line is what a run says rather than what it did: the
#: announcements, and a stage's start line.
SAID = ANNOUNCEMENT_KINDS | {STAGE_STARTED}


def what_it_did(entries: list[dict], target: Path) -> list[tuple]:
    """The stream with the text of every line in `SAID` set aside, and the
    two runs' own paths written alike, so what is left is the route."""
    tree = str(conftest.run_root_for(target, STORY_ID))

    def alike(message: str) -> str:
        return message.replace(tree, "<tree>").replace(str(target), "<target>")

    return [(entry["event"], entry.get("stage"),
             None if entry["event"] in SAID else alike(entry["message"]))
            for entry in entries]


def test_a_history_seeded_by_kind_changes_what_a_run_says_and_nothing_it_does(
        target_root, harness_root, tmp_path, no_model):
    """Two runs through a retry, one over a history seeded with both kinds
    and one over none: the same stages, verdicts, retries, exit code and
    recorded status, the same calls to the stages' runner and none to a
    model, and a stream that differs only in what it says.

    The control is that the lines it says do differ — the seeded run's start
    lines carry figures — so the equality of the rest is the figures being
    the whole difference rather than two runs that said the same thing.
    """
    seeded = tmp_path / "seeded-target"
    shutil.copytree(target_root, seeded, symlinks=True)
    estimates.seed(seeded, {"story-000": seeded_by_kind()})

    plain_code, plain_runner, plain_dir = run(target_root, harness_root,
                                              [RETRYING, whole.PASS])
    seeded_code, seeded_runner, seeded_dir = run(seeded, harness_root,
                                                 [RETRYING, whole.PASS])
    assert plain_code == seeded_code == 0
    assert plain_runner.calls == seeded_runner.calls == [WRITING, VERIFYING] * 2
    assert no_model.calls == 0

    plain_state, seeded_state = cross.state_of(plain_dir), cross.state_of(seeded_dir)
    for key in ("status", "retry_count", "verification_iterations",
                "current_stage"):
        assert plain_state[key] == seeded_state[key], key

    plain, seeded_history = history_in(plain_dir), history_in(seeded_dir)
    assert what_it_did(plain, target_root) == what_it_did(seeded_history, seeded)
    said = [(p["message"], s["message"]) for p, s in zip(plain, seeded_history)
            if p["event"] in SAID]
    assert any(p != s for p, s in said)
