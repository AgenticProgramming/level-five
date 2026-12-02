"""A red fresh-clone run is handed to the verifier rather than routed by the coordinator.

The coordinator runs the whole suite once per pass, in a fresh clone holding
the story committed, after every other stage of the pass has taken its turn
and before the verifier's. When that run comes back non-zero the coordinator
does not guess which stage broke the tree: a red suite says the tree is broken
and says nothing about who broke it. For the stage that authors validation a
guess would be backwards by construction, because that stage may only change
files under the test location and is the one stage forbidden to fix the usual
cause.

So the failure is recorded as the outstanding failure and the verifier's turn
is taken over it, with the run's record in its context. The verifier already
reads the workflow's retry_routing table and already writes back a category the
coordinator routes on, and its verdict decides where the work goes. The
coordinator gained no classification and no new category; the judgement sits
with the agent that was always making judgements of this kind. A verifier that
passes the work anyway is still stopped, by the refusal that will not let a run
complete carrying a suite failure nothing superseded.

Every case is driven through `story_coordinator.run_story` with a fake agent
runner, against a target repository built under `tmp_path`, so what is asserted
is what a real run wrote rather than what this module's process happens to have
imported. Nothing here invokes a model and nothing here runs this repository's
own suite.

The workflow is built by `tests/conftest.py`'s builder rather than read out of
`workflows/`: the routing is the subject and the stage list, the budgets and the
artifact names are inputs to it, so reading the shipped definition here would
turn a deployment fact into something this module enforces. It declares three
stages deliberately — the run is made after *every* stage before the judge, so
a stage between the authoring one and the judge is what tells a run made after
the pass apart from one made after the stage that authored the tests. The judge
declares the clean-clone check under a name this repository does not deploy, so
a record found under it got there from the declaration.

Every absence asserted here carries a demonstration that it can fail:

  * "the red suite records no self-route" — no artifact, no event, no moved
    counter, no re-run prompt — sits beside the same stage of the same workflow
    withholding a required output, which self-routes on the budget that stage
    declares, so the emptiness is about which failures route back rather than
    about a stage that had nowhere to go;
  * "no line saying a red run was handed on" is read off a run whose suite
    passed, and sits beside the run that met a red one, which writes it;
  * "a stage before the first verification is told no record" sits beside the
    same stages' prompts on the retry, which carry the red record;
  * "no run after the verdict" sits beside the one run the same reading finds
    before it;
  * "the suite-failed cause is gone from the coordinator's call sites, from
    its declared causes and from the shipped schema" sits beside the causes
    that remain, which the same readings find, and beside a source with a call
    site naming it planted in.
"""
import ast
import json
from pathlib import Path

import pytest

import conftest
import schema_validator
import story_coordinator
from agent_runner import AgentResult
from conftest import StageRef

# The target builder and the sentinel-driven suite are
# tests/test_coordinator_runs_the_suite.py's: a repository whose configured
# command exits zero exactly when a stage has repaired one file, which is what
# lets one command drive a red suite and a green one. Reused rather than
# copied, so a regression in that machinery reddens both files.
from test_coordinator_runs_the_suite import (
    BROKEN,
    REPAIR,
    SENTINEL,
    SUITE_FIELD,
    build_suite_target,
    handed_on_lines,
    order_of,
)
from test_self_routing_retry import write, write_json

COORDINATOR_SOURCE = Path(story_coordinator.__file__).read_text(encoding="utf-8")

STORY_ID = "story-001"

#: The record the coordinator writes for the fresh-clone run this workflow
#: declares. Deliberately not a name this repository deploys, so a record found
#: under it got there from the definition rather than from a name in the
#: harness.
SUITE_ARTIFACT = "handed-on-suite-result.json"
DOCUMENT = "the-document.md"

#: Above one, so that "no self-route was taken for the red suite" is a fact
#: about the routing rather than about a stage with no budget to spend. The
#: control below spends it on a cause that does route back.
BUDGET = 2

#: The retry category this workflow defines, and one it does not. Both are the
#: fixture's own words: what the coordinator does with a category is read off
#: the table, and this module holds that a red suite is routed by that same
#: lookup rather than by anything new.
DEFINED_CATEGORY = "the-implementation"
UNDEFINED_CATEGORY = "a-category-this-workflow-never-defined"


def build_workflow() -> dict:
    """Three stages: one that authors validation, one between it and the
    judge, and the judge, which declares the fresh-clone run before its turn."""
    return conftest.build_workflow(
        conftest.workflow_stage(
            outputs=(conftest.TEST_RESULTS, conftest.TESTER_CHANGED_FILES),
            changed_files=conftest.TESTER_CHANGED_FILES,
            max_self_routes=BUDGET,
            schemas={conftest.TEST_RESULTS: "test-results",
                     conftest.TESTER_CHANGED_FILES: "changed-files"}),
        conftest.workflow_stage(outputs=(DOCUMENT,)),
        conftest.workflow_stage(
            name=conftest.VERIFYING_STAGE,
            outputs=(conftest.VERIFICATION_RESULT,),
            schemas={conftest.VERIFICATION_RESULT: "verification-result",
                     conftest.RETRY_GUIDANCE: "retry-guidance"},
            clean_clone={"result": SUITE_ARTIFACT},
            retry_routing={DEFINED_CATEGORY: {
                "stage": StageRef(0),
                "when": "the behaviour the story asked for is missing"}}),
        name="red-suite-handed-on-workflow")


WORKFLOW = build_workflow()
AUTHORING, BETWEEN, JUDGING = [s["name"] for s in WORKFLOW["stages"]]

#: The first stage's name under the name tests/test_a_resumed_stage_is_told_
#: why_it_is_running_again.py imports it by.
DECLARING = AUTHORING

# The premise the prompt assertions rest on: the built prompts render the field
# the coordinator injects the latest fresh-clone record under.
assert SUITE_FIELD in conftest.BUILT_PROMPT_FIELDS, SUITE_FIELD

PROMPTS = {name: conftest.built_stage_prompt(name)
           for name in (AUTHORING, BETWEEN, JUDGING)}

PASSES = {"status": "passed", "blocking_issues": [], "unverified": [],
          "retry_recommended": False}


def fails(category: str) -> dict:
    return {
        "status": "failed",
        "blocking_issues": [{"severity": "high",
                             "issue": "the whole suite is failing",
                             "location": "src/app.py",
                             "required_behavior": "the suite passes"}],
        "unverified": [],
        "retry_recommended": True,
        "retry_target": category,
    }


GUIDANCE = {
    "current_focus": [{"focus": "make the suite pass",
                       "satisfied_when": "the suite passes"}],
    "preserve_behavior": ["the existing behavior"],
    "retry_scope": ["src/"],
}


# --------------------------------------------------------------------------
# The target, and the fake runner that drives it
# --------------------------------------------------------------------------


def _nth(sequence, index, default):
    if not sequence or index >= len(sequence):
        return default
    return sequence[index]


class Runner:
    """A fake agent runner writing each stage's declared artifacts.

    Its plan says, per stage and per invocation, whether that invocation
    repairs the sentinel the target's suite reads; `withhold` names an artifact
    one invocation of a stage does not write, which is the control for the
    self-route absence. Every artifact comes off the stage's declaration in the
    *loaded* workflow rather than off a list written here.

    Every stage is planned rather than defaulted, deliberately. A default that
    repaired the sentinel would have the stages the failure is handed *to*
    quietly fix it, which is precisely the thing this module is watching the
    coordinator not arrange.
    """

    def __init__(self, target_root: Path, plan: dict, verdicts: list,
                 withhold: dict | None = None):
        self.target_root = Path(target_root)
        self.tree = conftest.run_root_for(target_root)
        self.run_dir = run_dir_of(target_root)
        self.plan = dict(plan)
        self.verdicts = list(verdicts)
        self.withhold = dict(withhold or {})
        self.stages = WORKFLOW["stages"]
        self.calls: list[str] = []
        self.prompts: dict[str, list[str]] = {}
        self.states: list[dict] = []

    def __call__(self, prompt, *, stage, cwd=None, log_path=None,
                 permission_mode=None, model=None, allowed_tools=None,
                 max_budget_usd=None, run_dir=None):
        self.calls.append(stage)
        self.prompts.setdefault(stage, []).append(prompt)
        self.states.append(state_of(self.run_dir))
        call = self.calls.count(stage)

        changed: list[str] = []
        if _nth(self.plan.get(stage, []), call - 1, BROKEN) == REPAIR:
            write(self.tree / SENTINEL, "repaired\n")
            changed = [SENTINEL]

        verdict = conftest.answering_guidance(
            self.verdicts[min(self.calls.count(JUDGING) - 1,
                              len(self.verdicts) - 1)],
            self.run_dir)
        declaration = next(s for s in self.stages if s["name"] == stage)
        for artifact in story_coordinator.required_artifacts(declaration):
            if self.withhold.get((stage, call)) == artifact:
                continue
            self._write(artifact, declaration, call, verdict, changed)
        if stage == JUDGING and verdict.get("retry_recommended"):
            write_json(self.run_dir / conftest.RETRY_GUIDANCE, GUIDANCE)
        return AgentResult(ok=True, result_text=f"{stage} done")

    def _write(self, artifact, declaration, call, verdict, changed):
        """One artifact of the stage `declaration` declares; its changed-files
        record is the one that declaration names as such."""
        path = self.run_dir / artifact
        stage = declaration["name"]
        if artifact == conftest.VERIFICATION_RESULT:
            write_json(path, verdict)
        elif artifact == declaration.get("changed_files"):
            write_json(path, {"modified": list(changed), "created": [],
                              "deleted": []})
        elif artifact == conftest.TEST_RESULTS:
            write_json(path, {"tests_written": 1})
        else:
            write(path, f"{artifact} written by {stage} call {call}.\n")


def run_dir_of(target_root: Path) -> Path:
    return conftest.run_dir_for(Path(target_root), STORY_ID)


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    return conftest.materialize_workflow(
        WORKFLOW, tmp_path / "handed-on-harness", prompts=PROMPTS)


@pytest.fixture
def make_target(tmp_path: Path):
    """A factory, so one test can hold a subject and its control side by side."""
    def make(name: str) -> Path:
        return build_suite_target(tmp_path / name, workflow=WORKFLOW["name"])
    return make


@pytest.fixture
def target_root(make_target) -> Path:
    return make_target("handed-on-target")


def drive(target_root: Path, harness: Path, plan: dict, verdicts: list,
          withhold: dict | None = None):
    runner = Runner(target_root, plan, verdicts, withhold)
    code = story_coordinator.run_story(
        STORY_ID, harness, target_root, runner)
    return code, runner, run_dir_of(target_root)


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def state_of(run_dir: Path) -> dict:
    path = Path(run_dir) / "state.json"
    return read_json(path) if path.is_file() else {}


def history_of(run_dir: Path) -> list[dict]:
    return read_json(Path(run_dir) / "execution-history.json")


def self_route_records(run_dir: Path) -> list[dict]:
    return [read_json(path)
            for path in sorted(Path(run_dir).glob("self-route-*.json"))]


def retained_pair(run_dir: Path, attempt: int = 1, verification: int = 1):
    """The retained record and output of the fresh-clone run one verification
    was given, named by the coordinator's own helpers."""
    result = story_coordinator.retained_suite_result_file(
        SUITE_ARTIFACT, JUDGING, attempt, verification)
    return result, str(Path(run_dir) / story_coordinator.suite_output_file(
        result))


@pytest.fixture
def red_run(target_root, harness_root):
    """The central run: no stage repairs what the suite reads, so the run
    before the verifier's turn is red, and the verdict over it passes anyway —
    so nothing supersedes the failure and the run reaches the refusal at the
    end.

    Passing rather than failing, because what this fixture is for is the
    *hand-off*: a failed verdict would route a retry and the run's shape would
    then be about the retry rather than about where the failure went.
    """
    return drive(target_root, harness_root,
                 {AUTHORING: [BROKEN], BETWEEN: [BROKEN], JUDGING: [BROKEN]},
                 [PASSES])


@pytest.fixture
def green_run(target_root, harness_root):
    """The control run beside it: the same three stages, and the authoring
    stage repairs the suite, so no failure is ever recorded."""
    return drive(target_root, harness_root,
                 {AUTHORING: [REPAIR], BETWEEN: [BROKEN], JUDGING: [BROKEN]},
                 [PASSES])


@pytest.fixture
def retried_run(target_root, harness_root):
    """A red run handed to the verifier, whose failed verdict names the
    category the table routes back to the authoring stage; the retry repairs
    the suite, so the second verification is given a green run."""
    return drive(
        target_root, harness_root,
        {AUTHORING: [BROKEN, REPAIR], BETWEEN: [BROKEN, BROKEN],
         JUDGING: [BROKEN, BROKEN]},
        [fails(DEFINED_CATEGORY), PASSES])


# --------------------------------------------------------------------------
# The hand-off
# --------------------------------------------------------------------------


def test_a_red_run_is_made_after_every_other_stage_and_handed_to_the_verifier(
    red_run,
):
    """Every stage before the judge takes its turn, the one run is announced
    and comes back red, and the verifier's turn is taken next — no stage is
    run again and none skipped. The stage between the authoring one and the
    judge ran before the suite did."""
    _, runner, run_dir = red_run
    assert runner.calls == [AUTHORING, BETWEEN, JUDGING]
    assert order_of(run_dir) == [
        ("stage-started", AUTHORING), ("stage-completed", AUTHORING),
        ("stage-started", BETWEEN), ("stage-completed", BETWEEN),
        ("suite-rerun-started", JUDGING), ("clean-clone-failed", JUDGING),
        ("stage-started", JUDGING), ("verification-passed", JUDGING),
    ]


def test_that_run_records_no_self_route_for_the_red_suite(red_run):
    """The absence, in every place a self-route is visible: the record
    artifact, the event, the counter, and the try-suffixed prompt a re-entered
    stage is handed.

    The counter is read off the state the verifier opened on, because the
    count is live — it is zeroed when a stage completes, so a run that had
    spent it would read as zero at the end either way.
    """
    _, runner, run_dir = red_run

    assert self_route_records(run_dir) == []
    assert [e for e in history_of(run_dir) if e["event"] == "self-routed"] == []
    assert runner.states[2]["self_route_count"] == 0
    for stage in (AUTHORING, BETWEEN, JUDGING):
        assert not (run_dir / story_coordinator.prompt_file(stage, 1, 1)).exists()


def test_the_same_stage_does_self_route_when_it_withholds_a_required_output(
    make_target, harness_root,
):
    """The control for that absence.

    The same stage of the same workflow, with the same declared budget, meeting
    a cause the coordinator does route back in place: a required output it did
    not write. It re-runs, writes a record, appends the event and lands a
    try-suffixed prompt — so the emptiness above is a fact about which failures
    route back rather than about a stage that could not have self-routed
    whatever happened to it.
    """
    target_root = make_target("withholds-an-output")
    code, runner, run_dir = drive(
        target_root, harness_root,
        {AUTHORING: [REPAIR, REPAIR], BETWEEN: [BROKEN], JUDGING: [BROKEN]},
        [PASSES],
        withhold={(AUTHORING, 1): conftest.TEST_RESULTS})

    assert code == 0
    assert runner.calls == [AUTHORING, AUTHORING, BETWEEN, JUDGING]
    assert [record["failure"] for record in self_route_records(run_dir)] == [
        story_coordinator.MISSING_REQUIRED_ARTIFACTS]
    assert [e["stage"] for e in history_of(run_dir)
            if e["event"] == "self-routed"] == [AUTHORING]
    assert (run_dir / story_coordinator.prompt_file(AUTHORING, 1, 1)).is_file()


def test_the_outstanding_failure_is_recorded_before_the_verifiers_turn(red_run):
    """Field for field: the judging stage, the attempt, the verification the
    run was made for, the recorded scope, the exit code, and the retained
    result and output paths — both of them files that exist and hold the run
    that failed.

    Read off the state the verifier opened on, so it is the record as the
    hand-off left it rather than whatever the end of the run held. The state
    the stage between opened on is the control: no run had been made yet, so
    nothing is outstanding there.
    """
    _, runner, run_dir = red_run
    result, output = retained_pair(run_dir)

    assert runner.states[1]["unshadowed_suite_failure"] == {}
    assert runner.states[2]["unshadowed_suite_failure"] == {
        "stage": JUDGING,
        "attempt": 1,
        "try": 1,
        "scope": [],
        "exit_code": 1,
        "result_path": result,
        "output_path": output,
    }
    assert read_json(run_dir / result)["exit_code"] == 1
    assert Path(output).is_file()


def test_the_events_log_says_the_red_run_is_handed_to_the_verifier(red_run):
    """Without this line a reader of events.log meets a verifier turn and
    cannot tell it from one over a passing suite. So the line names the judging
    stage, the exit code and the retained pair, records no retry decision, and
    the whole stream still validates against the schema it is written under."""
    _, _, run_dir = red_run
    (line,) = handed_on_lines(run_dir)
    result, output = retained_pair(run_dir)

    assert line["stage"] == JUDGING
    assert f"exit code {read_json(run_dir / result)['exit_code']}" in (
        line["message"])
    assert result in line["message"]
    assert output in line["message"]
    assert not {"retry_decision", "retry_stage", "retry_reason"} & set(line)
    assert schema_validator.validate(
        history_of(run_dir),
        schema_validator.load_schema("execution-history")) == []


def test_a_run_whose_suite_passed_records_neither_the_failure_nor_the_line(
    green_run,
):
    """The control for both readings above: the same workflow, the same three
    stages and the same declared run, differing in whether the authoring
    stage repaired what the suite reads. No failure in state, no line in the
    log, and the run completes."""
    code, _, run_dir = green_run

    assert code == 0
    assert state_of(run_dir)["status"] == "completed"
    assert state_of(run_dir)["unshadowed_suite_failure"] == {}
    assert handed_on_lines(run_dir) == []
    assert read_json(run_dir / SUITE_ARTIFACT)["exit_code"] == 0


# --------------------------------------------------------------------------
# What the stages are given, and what the verifier decides
# --------------------------------------------------------------------------


def test_the_verifier_is_invoked_with_the_failing_suite_record_in_its_context(
    red_run,
):
    """The point of handing the failure on: the stage that judges the run is
    handed the coordinator's record of the run that failed, and the path to
    the whole of its output, which is the retained output that record names.

    The stages before it are the control — written before any suite had run,
    their prompts carry no exit code at all.
    """
    _, runner, run_dir = red_run
    judged = runner.prompts[JUDGING][0]
    _, output = retained_pair(run_dir)
    # The record is handed over as the JSON it is written in, so its path is
    # looked for as JSON encodes it, which doubles a Windows backslash.
    encoded = json.dumps(output)[1:-1]

    assert '"exit_code": 1' in judged
    assert encoded in judged
    assert '"exit_code"' not in runner.prompts[AUTHORING][0]
    assert '"exit_code"' not in runner.prompts[BETWEEN][0]
    # And the same thing is on disk under that invocation's prompt filename.
    assert '"exit_code": 1' in (run_dir / story_coordinator.prompt_file(
        JUDGING, 1)).read_text(encoding="utf-8")


def test_every_stage_of_a_retry_is_told_the_record_of_the_verification_that_routed_it(
    retried_run,
):
    """The record the stages are told is the latest fresh-clone run's, read
    off the judging stage's declaration — the name it is written under is this
    module's own, so no name in the harness put it there — and every stage
    told the suite's result is told the same one: the authoring stage and the
    stage between, on the retry, are told the red run of the verification
    that routed them, by its exit code and its retained output; the second
    verification is told its own green run and not the red one.

    Their first-attempt prompts are the control: before the first
    verification no run had been made, and they carry none.
    """
    code, runner, run_dir = retried_run
    # Each record is handed over as the JSON it is written in, so its path is
    # looked for as JSON encodes it, which doubles a Windows backslash.
    red_output = json.dumps(retained_pair(run_dir, 1, 1)[1])[1:-1]
    green_output = json.dumps(retained_pair(run_dir, 2, 2)[1])[1:-1]

    assert SUITE_ARTIFACT not in COORDINATOR_SOURCE
    assert code == 0
    assert runner.calls == [AUTHORING, BETWEEN, JUDGING] * 2
    for stage in (AUTHORING, BETWEEN):
        first, retried = runner.prompts[stage]
        assert '"exit_code"' not in first, stage
        assert '"exit_code": 1' in retried, stage
        assert red_output in retried, stage
    second_verification = runner.prompts[JUDGING][1]
    assert '"exit_code": 0' in second_verification
    assert green_output in second_verification
    assert red_output not in second_verification


def test_a_failed_verdict_over_a_red_suite_routes_through_the_tables_lookup(
    retried_run,
):
    """The judgement the coordinator does not make, made where it belongs: the
    verifier fails the work, names a category the table defines, and the retry
    goes to the stage that table names — spending a retry and archiving the
    attempt, as any failed verification does.

    Nothing about that route is new, which is the property: the destination is
    read off the workflow rather than out of anything this story added.
    """
    code, runner, run_dir = retried_run
    routed = [e for e in history_of(run_dir)
              if e["event"] == "verification-failed"]

    assert code == 0
    assert runner.calls == [AUTHORING, BETWEEN, JUDGING] * 2
    assert [e["retry_category"] for e in routed] == [DEFINED_CATEGORY]
    assert [e["retry_stage"] for e in routed] == [
        WORKFLOW["stages"][2]["on_failure"]["retry_routing"][
            DEFINED_CATEGORY]["stage"]]
    assert state_of(run_dir)["retry_count"] == 1
    assert (run_dir / "attempts" / "attempt-1").is_dir()
    assert (run_dir / "retry-history.json").is_file()
    # And the second verification's green run superseded the failure, so the
    # run completed.
    assert state_of(run_dir)["unshadowed_suite_failure"] == {}
    assert state_of(run_dir)["status"] == "completed"


def test_a_failed_verdict_naming_a_category_the_workflow_lacks_still_escalates(
    target_root, harness_root,
):
    """The other half of the lookup, unchanged by this story: a red suite gives
    the verifier no licence to name a category the workflow does not define.
    The run escalates naming the category and what the workflow does define,
    and no retry is spent on it."""
    code, _, run_dir = drive(
        target_root, harness_root,
        {AUTHORING: [BROKEN], BETWEEN: [BROKEN], JUDGING: [BROKEN]},
        [fails(UNDEFINED_CATEGORY)])
    reason = story_coordinator.escalation_reason(run_dir)

    assert code == 2
    assert UNDEFINED_CATEGORY in reason
    assert DEFINED_CATEGORY in reason
    assert state_of(run_dir)["retry_count"] == 0
    assert not (run_dir / "attempts").exists()


def test_a_passing_verdict_over_a_standing_failure_escalates_at_the_end(red_run):
    """The refusal this story relies on and does not change: a verifier that
    read a red suite and passed the work anyway does not get a completed run.

    The reason names the failure that still stands — the stage, the exit code
    and both retained paths — and the run writes no completion report and
    records no story-completed event.
    """
    code, runner, run_dir = red_run
    reason = story_coordinator.escalation_reason(run_dir)
    result, output = retained_pair(run_dir)

    assert code == 2
    assert state_of(run_dir)["status"] == "escalated"
    assert runner.prompts[JUDGING]  # the verdict really was reached
    assert JUDGING in reason
    assert "exited 1" in reason
    assert result in reason
    assert output in reason
    assert not (run_dir / "completion-report.md").exists()
    assert "story-completed" not in [e["event"] for e in history_of(run_dir)]


def runs_after_the_verdict(history: list[dict]) -> int:
    """How many whole-suite runs were announced after the last verdict."""
    verdicts = [index for index, entry in enumerate(history)
                if entry["event"] in ("verification-passed",
                                      "verification-failed")]
    assert verdicts, "the run reached no verdict to read after"
    return sum(1 for entry in history[verdicts[-1] + 1:]
               if entry["event"] == "suite-rerun-started")


def test_the_refusal_costs_no_further_suite_run(red_run):
    """It is decided off the state rather than by asking the suite again: the
    run announced exactly one run of the declared artifact, the one the
    verification was given, and none after the verdict."""
    _, _, run_dir = red_run
    history = history_of(run_dir)
    announced = [e for e in history
                 if e["event"] == "suite-rerun-started"
                 and e.get("artifacts") == [SUITE_ARTIFACT]]
    assert len(announced) == 1
    assert announced[0]["stage"] == JUDGING
    assert runs_after_the_verdict(history) == 0


def test_the_same_reading_reports_a_run_announced_after_the_verdict(red_run):
    """The control for the absence above: the same history with one more run
    announced after the verdict is read as exactly that."""
    _, _, run_dir = red_run
    history = history_of(run_dir)
    (announced,) = [e for e in history if e["event"] == "suite-rerun-started"]
    assert runs_after_the_verdict(history + [announced]) == 1


# --------------------------------------------------------------------------
# The cause no call site can produce any more
# --------------------------------------------------------------------------


#: The value the removed cause was spelled as, and the constant that held it.
#: Written out because they are what is being asserted absent; every other name
#: in this module comes off the definition or off the coordinator's own
#: constants.
REMOVED_VALUE = "suite-failed"
REMOVED_CONSTANT = "SUITE_FAILED"


def self_route_causes_in(source: str) -> list[str]:
    """The name each `self_route` call site in `source` passes as `failure`.

    Read out of the source rather than driven, because what is asserted is that
    *no* site can produce the cause, which no run can demonstrate. A list rather
    than an assertion, so the same reading can be made of a source that does
    name it.
    """
    names = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        called = node.func.id if isinstance(node.func, ast.Name) \
            else getattr(node.func, "attr", "")
        if called != "self_route":
            continue
        for keyword in node.keywords:
            if keyword.arg == "failure":
                names.append(getattr(keyword.value, "id", None)
                             or ast.dump(keyword.value))
    return names


def test_no_site_under_orchestration_passes_a_suite_failure_to_self_route():
    """The cause is gone from every call site and from the declared set, so a
    later reader cannot believe it reachable.

    The causes that remain are asserted beside it: the scan does find call
    sites, and every one of them names a cause the declared set holds.
    """
    named = self_route_causes_in(COORDINATOR_SOURCE)

    assert named, "no self_route call site names a failure, so nothing was read"
    assert REMOVED_CONSTANT not in named
    declared = set(story_coordinator.SELF_ROUTE_FAILURES)
    assert all(getattr(story_coordinator, name, None) in declared
               for name in named)
    assert REMOVED_VALUE not in declared
    assert not hasattr(story_coordinator, REMOVED_CONSTANT)


def test_the_same_readings_report_that_cause_planted_back_in(red_run):
    """The control for the call-site absence above.

    A source with a call site naming the removed constant is reported by the
    same scan, and a plain string search finds the value written back into a
    copy of the coordinator's own source — so the empty results are facts about
    what this repository ships rather than about readings that find nothing
    anywhere.
    """
    planted = (
        f"decision = self_route(run_dir, state, stage, "
        f"failure={REMOVED_CONSTANT}, reason='', artifacts=[], attempt=1)\n")
    assert self_route_causes_in(planted) == [REMOVED_CONSTANT]
    assert REMOVED_VALUE in COORDINATOR_SOURCE + f'\nX = "{REMOVED_VALUE}"\n'


def test_the_shipped_schema_no_longer_permits_that_failure_value():
    """The artifact half: the enum the self-route record is validated against
    does not carry the value, and a record claiming it is reported.

    Beside it, a record carrying a cause the coordinator does still route on,
    which the same validator accepts — so the refusal is about the value rather
    than about a validator refusing everything.
    """
    schema = schema_validator.load_schema("self-route-result")
    enum = schema["properties"]["failure"]["enum"]
    surviving = story_coordinator.SELF_ROUTE_FAILURES[0]

    assert REMOVED_VALUE not in enum
    assert set(enum) == set(story_coordinator.SELF_ROUTE_FAILURES)
    assert REMOVED_VALUE not in json.dumps(schema)

    record = {"stage": AUTHORING, "attempt": 1, "try": 1,
              "failure": surviving, "reason": "it failed",
              "statement": "run again"}
    assert schema_validator.validate(record, schema) == []
    assert schema_validator.validate(
        {**record, "failure": REMOVED_VALUE}, schema)
