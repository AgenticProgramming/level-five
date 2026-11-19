"""story-245 validation: an inspection is declared only on the stage that judges.

A workflow may ask for the story's code to be inspected before one of its
stages. That works on the stage that judges the work and nowhere else: no other
stage is shown what the inspection found, nothing after the verdict accounts
for what such a stage was handed, and every part of the harness that reads the
declaration from outside the stage loop takes the first stage carrying one as
the workflow's answer, so a second declaration would be inspected before its
stage and then ignored. A declaration naming no findings file cannot be
honoured either: the inspection before the stage has no file to write what it
finds for the stage to read, and a non-empty declaration whose name is missing
or empty is worse still, switching off both of a run's inspections at once
without saying so. This story refuses all three before a run creates anything, and lifts the judging
stage's name into one constant that both the refusal and the verdict handling
read.

The subjects are kept apart deliberately:

  * **the check.** `inspection_declaration_problems` is a pure function over a
    definition, so each defect is driven at it against a definition this
    module built: a declaration moved off the judging stage, a second one
    added, two stages named alike that both carry one, and a declaration that
    names no findings artifact in each way one can fail to.

  * **the refusal.** Each defect a run can be handed is driven through
    `run_story`, and the absence of everything a run creates is asserted
    beside the same harness and target running the same definition once its
    one declaration is on the judging stage.

  * **the one name.** The name the coordinator declares is replaced for the
    length of one case, and the refusal and the verdict handling are both
    shown to follow it — which a literal of their own in either would not.

Every absence asserted here carries a demonstration that it can fail:

  * "the accepted definition has no problems" sits beside the same definition
    with its declaration moved, added to or emptied, each of which the same
    check reports;
  * "a definition declaring none is not checked" sits beside the moved
    declaration, which the same check reports;
  * "the refused run created nothing and invoked nothing" sits beside the same
    target running the same definition with its declaration on the judging
    stage, which creates each of those and invokes every stage;
  * "two stages named alike report one problem" sits beside the same pair with
    one declaration removed, which reports none.

Nothing here reaches a model: every stage runs through a fake runner and every
inspection through a recorder this module installs. Every stage name, the
artifact name and the key the artifact is named under come off a definition a
fixture built or off the module that declares them; nothing this repository
ships is read. That every shipped definition passes the check is
`tests/test_shipped_workflow_is_valid.py`'s subject.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import agent_runner
import conftest
import story_coordinator
from conftest import build_workflow

import test_a_stage_declares_how_hard_its_agent_thinks as effort

#: The stage that judges and the key a declaration names its findings artifact
#: under, read off the module that declares both.
JUDGING = story_coordinator.VERIFYING_STAGE
RESULT_KEY = story_coordinator.INSPECTION_RESULT_KEY

#: The key a stage declares an inspection under, as the fixture this module
#: borrows its definitions from spells it once.
INSPECTION_KEY = effort.INSPECTION_KEY

STAGE_NAMES = effort.STAGE_NAMES
JUDGING_INDEX = STAGE_NAMES.index(JUDGING)
OTHER_INDICES = [index for index, name in enumerate(STAGE_NAMES)
                 if name != JUDGING]


def copy_of(definition: dict, name: str) -> dict:
    """`definition` under another name, as a copy a case may change freely."""
    built = json.loads(json.dumps(definition))
    built["name"] = name
    return built


#: The borrowed fixture's definition, whose one inspection declaration sits on
#: the judging stage and names an artifact. Every defect below is this with
#: one thing changed, so a difference the check reports is that one thing.
ACCEPTED = copy_of(effort.UNDECLARED, "an-inspection-on-the-judge-workflow")


def declaring(definition: dict) -> list[str]:
    return [stage["name"] for stage in definition["stages"]
            if stage.get(INSPECTION_KEY) is not None]


def moved_to(index: int, name: str = "a-moved-inspection-workflow") -> dict:
    """The accepted definition with its declaration moved to another stage."""
    built = copy_of(ACCEPTED, name)
    built["stages"][index][INSPECTION_KEY] = \
        built["stages"][JUDGING_INDEX].pop(INSPECTION_KEY)
    return built


def declared_twice(index: int,
                   name: str = "a-second-inspection-workflow") -> dict:
    """The accepted definition with the same declaration added to another
    stage, so two stages carry one."""
    built = copy_of(ACCEPTED, name)
    built["stages"][index][INSPECTION_KEY] = dict(
        built["stages"][JUDGING_INDEX][INSPECTION_KEY])
    return built


def naming_no_artifact(declaration,
                       name: str = "an-unnamed-artifact-workflow") -> dict:
    """The accepted definition with its declaration replaced by one naming no
    findings artifact."""
    built = copy_of(ACCEPTED, name)
    built["stages"][JUDGING_INDEX][INSPECTION_KEY] = declaration
    return built


def problems(definition: dict) -> list[str]:
    return story_coordinator.inspection_declaration_problems(definition)


# ==========================================================================
# The check
# ==========================================================================


def test_the_accepted_definition_declares_one_inspection_on_the_judge():
    """The premise every case below rests on, and the control for each of
    them: the definition they change has one declaration, on the judging
    stage, naming an artifact, and the check reports nothing about it."""
    assert declaring(ACCEPTED) == [JUDGING]
    assert str(ACCEPTED["stages"][JUDGING_INDEX][INSPECTION_KEY]
               .get(RESULT_KEY, "")).strip()
    assert problems(ACCEPTED) == []


@pytest.mark.parametrize("index", OTHER_INDICES)
def test_a_declaration_on_any_other_stage_is_reported_by_that_stage(index):
    """One problem, naming the stage carrying the declaration and the stage
    that may carry it, so the message says which declaration to move and
    where to."""
    found = problems(moved_to(index))

    assert len(found) == 1, found
    assert STAGE_NAMES[index] in found[0]
    assert JUDGING in found[0]


@pytest.mark.parametrize("index", OTHER_INDICES)
def test_a_second_declaration_is_reported_naming_every_stage_that_declares(
        index):
    """The judging stage keeps its declaration and another gains one. Beside
    the problem the stray declaration has on its own — the one the same check
    reports when that declaration is the only one — one more problem names
    both stages, because neither alone is wrong about the count."""
    found = problems(declared_twice(index))
    alone = problems(moved_to(index))
    assert alone and all(one in found for one in alone), (alone, found)

    (counted,) = [one for one in found if one not in alone]
    assert STAGE_NAMES[index] in counted
    assert JUDGING in counted


def test_two_stages_named_alike_cannot_both_declare_one():
    """The case a check on the stage's name alone would let through: two
    stages both carrying the judging stage's name, both declaring. The count
    is what refuses it, whatever the stages are called.

    The control is the same pair with the first stage's declaration removed,
    which leaves one declaration and nothing to report.
    """
    twins = copy_of(ACCEPTED, "a-twin-judge-workflow")
    twins["stages"][0]["name"] = JUDGING
    twins["stages"][0][INSPECTION_KEY] = dict(
        twins["stages"][JUDGING_INDEX][INSPECTION_KEY])
    assert declaring(twins) == [JUDGING, JUDGING]

    found = problems(twins)
    assert len(found) == 1, found
    assert JUDGING in found[0]

    single = json.loads(json.dumps(twins))
    single["stages"][0].pop(INSPECTION_KEY)
    assert problems(single) == []


#: Declarations that name no findings artifact, each in a way one can: no key
#: at all, a key holding nothing a file could be named by, a declaration
#: carrying only how hard its inspection thinks, and a declaration that is not
#: a block at all.
NO_ARTIFACT = [
    {},
    {RESULT_KEY: ""},
    {RESULT_KEY: "   "},
    {RESULT_KEY: None},
    {RESULT_KEY: 7},
    {effort.EFFORT_KEY: effort.LEVELS[0]},
    "a-bare-name.json",
]


@pytest.mark.parametrize("declaration", NO_ARTIFACT, ids=repr)
def test_a_declaration_naming_no_findings_artifact_is_reported(declaration):
    """One problem, naming the stage and the key the artifact belongs under,
    so the message says what to add and where."""
    found = problems(naming_no_artifact(declaration))

    assert len(found) == 1, found
    assert JUDGING in found[0]
    assert RESULT_KEY in found[0]


def test_a_definition_declaring_no_inspection_is_not_checked_at_all():
    """Declaring none is how a workflow asks for the inspection after the
    story completes, so there is nothing to report. The control is the moved
    declaration, which the same check reports — so the silence is the absence
    deciding rather than a check that has stopped looking."""
    none = copy_of(ACCEPTED, "no-inspection-workflow")
    none["stages"][JUDGING_INDEX].pop(INSPECTION_KEY)
    assert declaring(none) == []
    assert problems(none) == []

    assert problems(moved_to(OTHER_INDICES[0])) != []


# ==========================================================================
# The refusal
# ==========================================================================


@pytest.fixture(autouse=True)
def inspector(monkeypatch) -> effort.InspectionRecorder:
    """Installed for every test here, so an inspection any run reaches records
    what it was handed instead of talking to a provider."""
    recorder = effort.InspectionRecorder()
    monkeypatch.setattr(agent_runner, "run_agent", recorder)
    return recorder


@pytest.fixture
def environment(tmp_path):
    """A builder for (target, harness) pairs running a definition given here,
    each in a repository of its own."""
    def make(workflow: dict) -> tuple[Path, Path]:
        harness = effort.materialize(
            workflow, tmp_path / f"harness-{workflow['name']}")
        target = effort.build_target(
            tmp_path / f"target-{workflow['name']}", workflow["name"])
        return target, harness
    return make


def problem_lines(message: str) -> list[str]:
    """The problems a refusal enumerated, one per line, by the shape the one
    refusal path prints them in."""
    return [line for line in message.splitlines() if line.startswith("  - ")]


#: Each defect a run can be handed, and the stages its refusal must name.
REFUSED = {
    "on a stage that does not judge": (
        lambda: moved_to(OTHER_INDICES[0], "refused-moved-workflow"),
        [STAGE_NAMES[OTHER_INDICES[0]]]),
    "on two stages": (
        lambda: declared_twice(OTHER_INDICES[0], "refused-twice-workflow"),
        [STAGE_NAMES[OTHER_INDICES[0]], JUDGING]),
    "naming no findings artifact": (
        lambda: naming_no_artifact({}, "refused-unnamed-workflow"),
        [JUDGING]),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_a_declaration_the_run_cannot_honour_is_refused_before_anything_is_created(
        case, environment, inspector, capsys):
    """The refusal in full: exit 1, no stage invoked, no inspection invoked, no
    run directory and so no state inside it, and no branch cut — and the
    message names each stage concerned.

    The control is the same harness and target running the same definition,
    under the same name, with its one declaration on the judging stage: it
    creates each of those and invokes every stage, so the absences are a
    refusal having happened rather than a run that failed to start for some
    other reason.
    """
    build, concerned = REFUSED[case]
    refused = build()
    assert problems(refused), "the definition was meant to be refused"
    target, harness = environment(refused)
    before = effort.branches(target)
    runner = effort.Runner(target)

    assert effort.run(target, harness, runner) == 1

    assert runner.calls == []
    assert inspector.invocations == []
    assert not effort.run_dir_of(target).exists()
    assert effort.branches(target) == before
    lines = problem_lines(capsys.readouterr().err)
    assert lines, "the refusal enumerated no problem"
    for stage in concerned:
        assert any(stage in line for line in lines), (stage, lines)

    effort.materialize(copy_of(ACCEPTED, refused["name"]), harness)
    proceeding = effort.Runner(target)
    assert effort.run(target, harness, proceeding) == 0
    assert proceeding.calls == STAGE_NAMES
    assert len(inspector.invocations) == 1
    assert (effort.run_dir_of(target) / "state.json").is_file()
    assert effort.branches(target) != before


# ==========================================================================
# The one name both the refusal and the verdict read
# ==========================================================================


#: A name for the judging stage that orchestration does not declare.
ANOTHER_NAME = "a-judge-this-module-named"


def judged_under(name: str) -> dict:
    """The borrowed fixture's stages with the judging stage called `name`, its
    inspection declaration and its retry routes kept."""
    stages = list(effort.stages(levels=False, inspection_level=None))
    stages[JUDGING_INDEX] = {**stages[JUDGING_INDEX], "name": name}
    return build_workflow(
        *stages, escalation_rules={"max_retries_exceeded": {"action": "escalate"}},
        name="a-judge-under-another-name-workflow")


class JudgesUnderAnotherName(effort.Runner):
    """The borrowed runner, writing the verdict when the stage under the other
    name is invoked."""

    def __call__(self, prompt, *, stage, **keywords):
        answered = super().__call__(prompt, stage=stage, **keywords)
        if stage == ANOTHER_NAME:
            effort.write_json(self.run_dir / conftest.VERIFICATION_RESULT,
                              effort.PASS)
        return answered


def test_the_refusal_and_the_verdict_both_follow_the_name_orchestration_declares(
        environment, inspector, monkeypatch):
    """Under the name orchestration declares, a definition whose judging stage
    is called something else carries its declaration on a stage that does not
    judge, and is refused. With the declared name replaced by that stage's
    name, the same definition is accepted and its run reaches a verdict on
    that stage and completes.

    A literal of its own in the check would keep refusing it; a literal of its
    own in the verdict handling would never read the verdict, so the run could
    not record a verification. Both follow the one constant.
    """
    definition = judged_under(ANOTHER_NAME)
    names = [stage["name"] for stage in definition["stages"]]
    assert ANOTHER_NAME in names and JUDGING not in names
    assert problems(definition) != []

    target, harness = environment(definition)
    refused = JudgesUnderAnotherName(target)
    assert effort.run(target, harness, refused) == 1
    assert refused.calls == []

    monkeypatch.setattr(story_coordinator, "VERIFYING_STAGE", ANOTHER_NAME)
    assert problems(definition) == []
    runner = JudgesUnderAnotherName(target)
    assert effort.run(target, harness, runner) == 0

    assert runner.calls == names
    assert len(inspector.invocations) == 1
    state = json.loads((effort.run_dir_of(target) / "state.json").read_text(
        encoding="utf-8"))
    assert state["status"] == "completed"
    assert state["verification_iterations"] == 1
