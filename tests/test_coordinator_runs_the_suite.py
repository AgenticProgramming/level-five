"""The coordinator runs the whole suite once per pass, in a fresh clone, before
the verifier judges.

A stage that authors validation used to run the target's whole suite inside its
own turn; story-073 moved that run to the coordinator, after the stage's turn,
in the target's own working tree, and the clean-clone check ran the suite again
in a fresh clone after a passing verdict. story-286 makes the two one: the
configured `test_command`, unnarrowed, in a fresh clone holding the working tree
committed, before the verifier's turn on every new verification. Nothing runs
it in the working tree, and nothing runs it after a verdict.

A red run is not routed by the coordinator. It is recorded as the outstanding
failure and handed to the verifier with its record; the verifier's verdict
routes by the category it reports, and a run that ends with the failure still
outstanding is refused at the end of its workflow.

Every case below is driven through `story_coordinator.run_story` with a fake
agent runner, against a target repository built under `tmp_path`. What is
asserted is what a real run wrote: the records in the run directory, the event
stream, `state.json`, the prompts the coordinator rendered, the exit code — and
a log the target's own suite appends to every time it runs, naming the
directory it ran in, which is how "exactly one run per verification, none in
the working tree" is counted rather than inferred. Nothing here invokes a
model.

The workflow those runs execute is built by `tests/conftest.py`'s builder and
materialized into a harness root this module owns. The mechanism is the
subject; the stage list, the budgets and the artifact names are inputs to it,
and every name is derived from the fixture's definition rather than from the
shipped one. The places the shipped artifacts *are* the subject — what the
shipped prompts say, and what the schemas declare — read what this repository
ships, deliberately.

The target's suite is a script this module writes into the target: it prints
far more than the retained tail can hold, announces a count in a framework's
own words, records where it ran, and exits zero exactly when a sentinel file
under the governed prefix has been repaired.

Every absence asserted here carries a demonstration that it can fail:

  * "the record carries no count of tests" sits beside the same scan over a
    record with a count planted in it;
  * "a red run records no self-route and spends no retry" sits beside a run
    through the same fixture whose authoring stage withholds a required
    output, which self-routes on the budget that stage declares, and beside
    the state the same run ends with, where the verifier's own retry has
    spent one;
  * "no suite run in the working tree" is read off the suite's own log, beside
    the same reading over a log carrying the working tree, which reports it;
  * "a workflow declaring no clean-clone check runs no suite" sits beside the
    identical run under the declaring workflow, which runs one;
  * "the early marker is absent from the retained tail" is what makes the
    file's copy of it evidence;
  * "no handed-on line in a green run" sits beside the red run that writes one;
  * "no orchestration module derives a count of tests" sits beside the same
    scan over that source with a count derivation planted in it.
"""
import inspect
import json
import subprocess
from pathlib import Path

import pytest

import command_words
import conftest
import context_assembler
import schema_validator
import story_coordinator
from agent_runner import AgentResult
from conftest import StageRef, workflow_stage

# The target builder is tests/test_self_routing_retry.py's: a repository with a
# configurable workflow and a configurable test command, which is exactly what
# these runs need. Reused rather than copied so a regression in it reddens both
# files.
from test_self_routing_retry import build_target, write, write_json

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
COORDINATION_DIR = REPO_ROOT / "orchestration"
COORDINATOR_SOURCE = Path(story_coordinator.__file__).read_text(encoding="utf-8")

STORY_ID = "story-001"

# --------------------------------------------------------------------------
# The target's suite
# --------------------------------------------------------------------------

#: The prefix the authoring stage is restricted from creating under, and the
#: file beneath it the suite's verdict depends on. Repairing that file is what
#: a stage does here instead of authoring tests, so a red suite and a green one
#: differ by something a stage did rather than by a flag this module set.
GOVERNED_PREFIX = "checks/"
SENTINEL = "checks/keep.txt"
REPAIRED = "repaired"

#: The first thing the suite prints. Longer output than the retained tail can
#: hold follows it, so this line is exactly the content a reader of the tail
#: alone has lost — which is what the full-output file is for.
EARLY_MARKER = "EARLY-MARKER the first line this run printed"

#: A framework's own summary line, in a framework's own words. Nothing in the
#: harness may turn these numbers into fields; they are here so "no count is
#: derived" is asserted against output that offers two.
ANNOUNCED_PASSED = 42
ANNOUNCED_FAILED = 7
SUMMARY_LINE = f"{ANNOUNCED_PASSED} passed, {ANNOUNCED_FAILED} failed in 3.21s"

CHECK_SCRIPT = '''\
"""The target's whole suite, as far as this module's runs are concerned."""
import os
import pathlib
import sys

with open({log!r}, "a", encoding="utf-8") as log:
    log.write(os.getcwd() + "\\n")
print("{early}")
for index in range(400):
    print(f"line {{index}}: " + "verbose output that a tail cannot all hold")
print("{summary}")
state = pathlib.Path("{sentinel}").read_text(encoding="utf-8").strip()
print("LATE-MARKER the run is about to exit")
sys.exit(0 if state == "{repaired}" else 1)
'''

#: The configured command, spelled as an interpreter invocation rather than a
#: shell builtin: the check runs the command directly, not through a shell.
TEST_COMMAND = conftest.interpreter_command("check.py")

#: A command whose executable does not exist, which is how the check reports
#: that it could not run at all.
UNRUNNABLE_COMMAND = command_words.join(
    [str(Path("no-such-runner-anywhere-on-this-machine")), "--all"])

TAIL = story_coordinator.CLEAN_CLONE_OUTPUT_TAIL

# --------------------------------------------------------------------------
# The workflow these runs execute
# --------------------------------------------------------------------------

#: The artifact the fixture's clean-clone declaration names. Deliberately not
#: the name this repository deploys: the record reaching the run directory
#: under this name is what says the coordinator reads the name off the
#: declaration rather than carrying one of its own.
SUITE_ARTIFACT = "suite-probe-result.json"

#: The declaration the revert check reads its baseline from, named here once so
#: the every-run fixture below and the assertions over it agree.
REVERT_ARTIFACT = "revert-probe-result.json"

BUDGET = 2


def authoring_stage(**extra) -> dict:
    """The stage that authors validation, before the one that judges it.

    It declares a self-route budget above one, which is what makes "no
    self-route was taken for the red run" worth asserting: this stage *can*
    self-route, and a run below shows it doing so for a required output it did
    not write.
    """
    return workflow_stage(
        outputs=(conftest.TEST_RESULTS, conftest.TESTER_CHANGED_FILES),
        changed_files=conftest.TESTER_CHANGED_FILES,
        max_self_routes=BUDGET,
        schemas={conftest.TEST_RESULTS: "test-results",
                 conftest.TESTER_CHANGED_FILES: "changed-files"},
        **extra)


def verifying_stage(**extra) -> dict:
    """The judging stage, declaring the fresh-clone run before its turn."""
    return workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        clean_clone={"result": SUITE_ARTIFACT},
        retry_routing={"the-work": {
            "stage": StageRef(0),
            "when": "the behaviour the story asked for is missing"}},
        **extra)


WORKFLOW = conftest.build_workflow(
    authoring_stage(), verifying_stage(),
    name="fresh-clone-workflow")

#: The same workflow with the revert check declared too, so one run makes both
#: of the coordinator's whole-suite runs and each one's full output can be
#: looked for.
ALL_RUNS = conftest.build_workflow(
    authoring_stage(may_not_create=(GOVERNED_PREFIX,),
                    revert_check={"result": REVERT_ARTIFACT,
                                  "baseline": "stage-baseline"}),
    verifying_stage(),
    name="every-suite-run-workflow")

STAGE_NAMES = [stage["name"] for stage in WORKFLOW["stages"]]
AUTHORING, VERIFYING = STAGE_NAMES

RETRY_CATEGORY = next(iter(
    WORKFLOW["stages"][1]["on_failure"]["retry_routing"]))

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}

FAILED = {
    "status": "failed",
    "blocking_issues": [{"severity": "high", "issue": "the work is not done",
                         "location": "src/app.py",
                         "required_behavior": "the sample behavior exists"}],
    "unverified": [], "retry_recommended": True, "retry_target": RETRY_CATEGORY,
}

GUIDANCE = {
    "current_focus": [{"focus": "make the sample behavior exist",
                       "satisfied_when": "the sample behavior exists"}],
    "preserve_behavior": ["the existing behavior"],
    "retry_scope": ["src/"],
}


# --------------------------------------------------------------------------
# The target, and the fake runner that drives it
# --------------------------------------------------------------------------


def suite_log_of(target_root: Path) -> Path:
    """Where the target's suite records each directory it ran in.

    Outside the target, so neither a clone nor the working tree carries it and
    every run of the suite, wherever it was made, appends to the one file.
    """
    target_root = Path(target_root)
    return target_root.parent / f"{target_root.name}.suite-runs.log"


def suite_runs_of(target_root: Path) -> list[Path]:
    """Every directory the target's suite ran in, in the order it ran."""
    log = suite_log_of(target_root)
    if not log.is_file():
        return []
    return [Path(line) for line in log.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def build_suite_target(root: Path, *, workflow: str = WORKFLOW["name"],
                       test_command: str = TEST_COMMAND) -> Path:
    """A target repository whose configured suite is the script above."""
    build_target(root, workflow=workflow, test_command=test_command)
    write(root / "check.py", CHECK_SCRIPT.format(
        log=str(suite_log_of(root)), early=EARLY_MARKER,
        summary=SUMMARY_LINE, sentinel=SENTINEL, repaired=REPAIRED))
    write(root / SENTINEL, "the state the stage found\n")
    conftest.commit_setup(root, "the suite this target runs")
    return root


@pytest.fixture
def make_target(tmp_path: Path):
    """A factory, so one test can hold a subject and its control side by side."""
    def make(name: str, **kwargs) -> Path:
        return build_suite_target(tmp_path / name, **kwargs)
    return make


@pytest.fixture
def target_root(make_target) -> Path:
    return make_target("fresh-clone-target")


#: The context field the coordinator injects the latest fresh-clone record
#: under. The fixture's built prompts render it, so no module has to compose a
#: template of its own to read it.
SUITE_FIELD = "clean_clone_result"

# The premise every prompt assertion below rests on: the field is one the
# assembler is handed and one the built prompts render.
assert SUITE_FIELD in conftest.BUILT_PROMPT_FIELDS, SUITE_FIELD
assert SUITE_FIELD in inspect.signature(
    context_assembler.build_context).parameters, SUITE_FIELD

PROMPTS = {name: conftest.built_stage_prompt(name) for name in STAGE_NAMES}


def materialize(workflow: dict, root: Path, prompts: dict | None = None) -> Path:
    return conftest.materialize_workflow(workflow, root,
                                         prompts=prompts or PROMPTS)


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    """A harness root carrying the built definition, so every case below drives
    a real coordinator loading a real file."""
    return materialize(WORKFLOW, tmp_path / "fresh-clone-harness")


BROKEN = "broken"     #: the stage leaves the sentinel as it found it
REPAIR = "repair"     #: the stage repairs it, so the suite exits zero


def plan_touching_nothing_after(authoring: list[str]) -> dict:
    """`authoring`'s plan, with the judging stage told to touch nothing.

    The runner's default action is REPAIR, and a judging stage that repaired
    the sentinel would change what the next run is given — so every run below
    says what the judging stage does with the sentinel rather than letting the
    default say it. One more invocation than the authoring stage's plan allows
    for, so the default is never reached on either stage.
    """
    return {AUTHORING: list(authoring),
            VERIFYING: [BROKEN] * (len(authoring) + 1)}


def _nth(sequence: list, index: int, default):
    if not sequence or index >= len(sequence):
        return default
    return sequence[index]


class Runner:
    """A fake agent runner that writes each stage's declared artifacts.

    Its plan says, per stage and per invocation, whether that invocation
    repairs the sentinel the target's suite reads. Every artifact it writes
    comes off the stage's declaration in the *loaded* workflow rather than off
    a list written here.
    """

    def __init__(self, target_root: Path, plan: dict | None = None,
                 verdicts: list | None = None, workflow: dict | None = None):
        self.target_root = Path(target_root)
        # The tree the run works in, which since story-117 is a worktree of its
        # own rather than the tree the run was invoked from. The sentinel the
        # target's suite reads has to be repaired there, because that is the
        # tree the coordinator commits into the clone it runs the suite in.
        self.tree = conftest.run_root_for(target_root)
        self.run_dir = run_dir_of(target_root)
        self.plan = plan or {}
        self.verdicts = list(verdicts or [PASS])
        self.stages = (workflow or WORKFLOW)["stages"]
        self.calls: list[str] = []
        self.prompts: dict[str, list[str]] = {}

    def _declaration(self, stage: str) -> dict:
        return next(s for s in self.stages if s["name"] == stage)

    def __call__(self, prompt, *, stage, cwd=None, log_path=None,
                 permission_mode=None, model=None, allowed_tools=None,
                 max_budget_usd=None, run_dir=None):
        self.calls.append(stage)
        self.prompts.setdefault(stage, []).append(prompt)
        call = self.calls.count(stage)

        action = _nth(self.plan.get(stage, []), call - 1, REPAIR)
        changed: list[str] = []
        if action == REPAIR:
            if not self._repaired():
                write(self.tree / SENTINEL, f"{REPAIRED}\n")
            # Named whether or not this invocation had to write it: the
            # coordinator compares the tree the attempt began on against the
            # tree the turn ended on, so an invocation that found the content
            # it wanted already there is still the one whose record has to
            # account for it.
            changed = [SENTINEL]

        verdict = conftest.answering_guidance(
            self.verdicts[min(self.calls.count(VERIFYING) - 1,
                              len(self.verdicts) - 1)],
            self.run_dir)
        for artifact in story_coordinator.required_artifacts(
                self._declaration(stage)):
            self._write(artifact, stage, call, verdict, changed)
        if stage == VERIFYING and verdict.get("retry_recommended"):
            write_json(self.run_dir / conftest.RETRY_GUIDANCE, GUIDANCE)
        return AgentResult(ok=True, result_text=f"{stage} done")

    def _repaired(self) -> bool:
        return (self.tree / SENTINEL).read_text(
            encoding="utf-8").strip() == REPAIRED

    def _write(self, artifact: str, stage: str, call: int, verdict: dict,
               changed: list[str]) -> None:
        path = self.run_dir / artifact
        if artifact == conftest.VERIFICATION_RESULT:
            write_json(path, verdict)
        elif artifact == self._declaration(stage).get("changed_files"):
            write_json(path, {"modified": list(changed), "created": [],
                              "deleted": []})
        elif artifact == conftest.TEST_RESULTS:
            # What the narrowed schema asks of the author: what it wrote, and
            # nothing about what running it produced.
            write_json(path, {"tests_written": 1})
        else:
            write(path, f"{artifact} written by {stage} call {call}.\n")


class WithholdingRunner(Runner):
    """The same fake runner, with one invocation's required output withheld.

    `withhold` maps an invocation number of a stage to the artifact that
    invocation does not write, which is the mechanical failure the coordinator
    *does* route back in place. It exists so the absence a red run leaves can
    be shown beside a self-route the same stage of the same workflow takes.
    """

    def __init__(self, target_root: Path, plan: dict | None = None,
                 verdicts: list | None = None, workflow: dict | None = None,
                 *, withhold: dict | None = None):
        super().__init__(target_root, plan, verdicts, workflow)
        self.withhold = dict(withhold or {})

    def _write(self, artifact, stage, call, verdict, changed):
        if self.withhold.get(call) == artifact:
            return
        super()._write(artifact, stage, call, verdict, changed)


class SnapshotRunner(Runner):
    """The same fake runner, recording what the run directory held at the top
    of every invocation.

    The coordinator saves the state before each stage iteration, so the file an
    invocation opens on holds what the iteration before it decided — which is
    where the cost of handing a red run on is observable at the moment it
    happens, rather than only in whatever the run ended with.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.snapshots: list[dict] = []
        self.attempts_dir_at: list[bool] = []
        self.retry_history_at: list[bool] = []

    def __call__(self, prompt, **kwargs):
        self.snapshots.append(state_of(self.run_dir))
        self.attempts_dir_at.append((self.run_dir / "attempts").exists())
        self.retry_history_at.append(
            (self.run_dir / "retry-history.json").exists())
        return super().__call__(prompt, **kwargs)


def run_dir_of(target_root: Path) -> Path:
    return conftest.run_dir_for(Path(target_root), STORY_ID)


def drive(target_root: Path, harness: Path, plan: dict | None = None,
          verdicts: list | None = None, workflow: dict | None = None):
    """One run, returning its exit code, its runner and its run directory."""
    runner = Runner(target_root, plan, verdicts, workflow)
    code = story_coordinator.run_story(STORY_ID, harness, target_root, runner)
    return code, runner, run_dir_of(target_root)


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def record_of(run_dir: Path, artifact: str = SUITE_ARTIFACT) -> dict:
    return read_json(run_dir / artifact)


def state_of(run_dir: Path) -> dict:
    return read_json(run_dir / "state.json")


def history_of(run_dir: Path) -> list[dict]:
    return read_json(run_dir / "execution-history.json")


def events_of(run_dir: Path) -> list[str]:
    return [entry["event"] for entry in history_of(run_dir)]


def self_route_records(run_dir: Path) -> list[tuple[str, dict]]:
    return [(path.name, read_json(path))
            for path in sorted(Path(run_dir).glob("self-route-*.json"))]


def rendered_prompt(run_dir: Path, stage: str, attempt: int = 1,
                    try_number: int = 0) -> str:
    """The prompt one invocation was given, read back off the run directory,
    through the coordinator's own name-shaping function rather than a second
    spelling of it here."""
    return (Path(run_dir) / story_coordinator.prompt_file(
        stage, attempt, try_number)).read_text(encoding="utf-8")


def retained_of(attempt: int, verification: int,
                artifact: str = SUITE_ARTIFACT) -> str:
    """The retained record of the run one verification was given, named by the
    coordinator's own function."""
    return story_coordinator.retained_suite_result_file(
        artifact, VERIFYING, attempt, verification)


def retained_output_of(run_dir: Path, attempt: int, verification: int,
                       artifact: str = SUITE_ARTIFACT) -> Path:
    return Path(run_dir) / story_coordinator.suite_output_file(
        retained_of(attempt, verification, artifact))


@pytest.fixture
def green_run(target_root, harness_root):
    """The central passing run: the authoring stage repairs the sentinel, so
    the suite the coordinator runs before the verifier's turn exits zero."""
    return drive(target_root, harness_root)


@pytest.fixture
def handed_on_run(target_root, harness_root):
    """The central failing run: the authoring stage's first invocation leaves
    the suite red, the red run is handed to the verifier, the verifier fails
    the verdict and names the category the table routes back to the authoring
    stage, and the invocation that retry brings repairs it — so the run makes
    two verifications, each given a run of its own."""
    return drive(target_root, harness_root,
                 plan_touching_nothing_after([BROKEN, REPAIR]),
                 verdicts=[FAILED, PASS])


# --------------------------------------------------------------------------
# The run is made once per verification, before it, and nowhere else
# --------------------------------------------------------------------------

#: The event kinds the order below is read from: each stage's start and end,
#: each verdict, and each fresh-clone run's announcement and outcome.
ORDER_KINDS = ("stage-started", "stage-completed", "verification-passed",
               "verification-failed", "suite-rerun-started",
               "clean-clone-passed", "clean-clone-failed")


def order_of(run_dir: Path) -> list[tuple[str, str]]:
    return [(entry["event"], entry.get("stage"))
            for entry in history_of(run_dir) if entry["event"] in ORDER_KINDS]


def runs_before_each_verification(history: list[dict]) -> list[int]:
    """How many whole-suite runs were announced before each verifier start,
    counted since the verifier start before it.

    A list with one entry per verification, so a verification given none and
    one given two are told apart — a run made after one verdict is counted
    against the next verification, where it would make that one two — and a
    run announced after the last verdict is reported by
    `runs_after_the_last_verdict` rather than lost.
    """
    counts: list[int] = []
    since = 0
    for entry in history:
        if entry["event"] == "suite-rerun-started":
            since += 1
        elif entry["event"] == "stage-started" and entry.get("stage") == VERIFYING:
            counts.append(since)
            since = 0
    return counts


def runs_after_the_last_verdict(history: list[dict]) -> int:
    verdicts = [index for index, entry in enumerate(history)
                if entry["event"] in ("verification-passed",
                                      "verification-failed")]
    assert verdicts, "the run reached no verdict to read after"
    return sum(1 for entry in history[verdicts[-1] + 1:]
               if entry["event"] == "suite-rerun-started")


def runs_in(directories: list[Path], *trees: Path) -> list[Path]:
    """Every suite run made in one of `trees`, resolved so a symlinked
    temporary directory and its real path are one place."""
    named = {Path(tree).resolve() for tree in trees}
    return [each for each in directories if each.resolve() in named]


def test_a_passing_pass_makes_one_run_after_the_other_stages_and_before_the_verdict(
    green_run,
):
    """The ordering criterion over a single pass, read off events.log: the
    authoring stage starts and ends, the fresh-clone run is announced and
    passes, and only then does the verifier start and give its verdict."""
    code, _, run_dir = green_run
    assert code == 0
    assert order_of(run_dir) == [
        ("stage-started", AUTHORING), ("stage-completed", AUTHORING),
        ("suite-rerun-started", VERIFYING), ("clean-clone-passed", VERIFYING),
        ("stage-started", VERIFYING), ("verification-passed", VERIFYING),
    ]


def test_every_verification_of_a_retried_run_is_given_exactly_one_run(
    handed_on_run, target_root,
):
    """Two verifications, two runs, each before its verification and none after
    the last verdict — and the suite's own log agrees: it ran twice, never in
    the working tree the stages edit nor in the tree the run was invoked from."""
    code, runner, run_dir = handed_on_run
    history = history_of(run_dir)
    verifications = runner.calls.count(VERIFYING)

    assert code == 0
    assert verifications == 2
    assert order_of(run_dir) == [
        ("stage-started", AUTHORING), ("stage-completed", AUTHORING),
        ("suite-rerun-started", VERIFYING), ("clean-clone-failed", VERIFYING),
        ("stage-started", VERIFYING), ("verification-failed", VERIFYING),
        ("stage-started", AUTHORING), ("stage-completed", AUTHORING),
        ("suite-rerun-started", VERIFYING), ("clean-clone-passed", VERIFYING),
        ("stage-started", VERIFYING), ("verification-passed", VERIFYING),
    ]
    assert runs_before_each_verification(history) == [1] * verifications
    assert runs_after_the_last_verdict(history) == 0
    ran = suite_runs_of(target_root)
    assert len(ran) == verifications
    assert runs_in(ran, conftest.run_root_for(target_root), target_root) == []


def test_the_same_reading_reports_a_run_made_in_the_working_tree(
    green_run, target_root,
):
    """Control for the absence above: the suite run once more by hand, in the
    working tree, is a run the same reading finds — so an empty answer is a
    fact about where the coordinator ran it."""
    tree = conftest.run_root_for(target_root)
    subprocess.run(command_words.split(TEST_COMMAND), cwd=tree,
                   capture_output=True, check=False)
    assert len(runs_in(suite_runs_of(target_root), tree)) == 1


def test_the_same_counts_report_a_verification_given_two_runs_or_a_run_after_it():
    """Control for the counts above: a constructed history carrying two runs
    before a verification and one after its verdict is read as exactly that."""
    history = [
        {"event": "stage-completed", "stage": AUTHORING},
        {"event": "suite-rerun-started", "stage": VERIFYING},
        {"event": "suite-rerun-started", "stage": VERIFYING},
        {"event": "stage-started", "stage": VERIFYING},
        {"event": "verification-passed", "stage": VERIFYING},
        {"event": "suite-rerun-started", "stage": VERIFYING},
    ]
    assert runs_before_each_verification(history) == [2]
    assert runs_after_the_last_verdict(history) == 1


def test_a_passing_run_advances_with_one_invocation_of_each_stage(green_run):
    """The cost of the passing case: each stage is invoked once, the run
    completes, and nothing is run again in place."""
    code, runner, run_dir = green_run
    assert code == 0
    assert runner.calls == STAGE_NAMES
    assert runner.calls.count(AUTHORING) == 1
    assert state_of(run_dir)["status"] == "completed"
    assert not self_route_records(run_dir)


def test_the_run_executes_the_configured_command_unnarrowed(green_run):
    """The record is in the run directory under the name the declaration gave,
    and it ran the target's configured command as configured."""
    # The probe name appears nowhere in the coordinator, so a record found under
    # it in the run directory got there from the workflow's declaration.
    assert SUITE_ARTIFACT not in COORDINATOR_SOURCE
    code, _, run_dir = green_run
    record = record_of(run_dir)

    assert code == 0
    assert record["ran"] is True
    assert record["command"] == TEST_COMMAND
    assert record["runner"] == command_words.split(TEST_COMMAND)[0]
    assert record["scope"] == []
    assert record["exit_code"] == 0
    assert SUMMARY_LINE in record["output_tail"]


def test_the_run_is_announced_as_running_the_suite_before_the_verifier_starts(
    green_run,
):
    """One announcement, under the verifier and the declared artifact, opening
    with the words the coordinator declares for it, and the whole stream still
    validates."""
    _, _, run_dir = green_run
    announcements = [e for e in history_of(run_dir)
                     if e["event"] == "suite-rerun-started"]
    assert [e["stage"] for e in announcements] == [VERIFYING]
    assert announcements[0]["artifacts"] == [SUITE_ARTIFACT]
    assert announcements[0]["message"].startswith(
        story_coordinator.FRESH_CLONE_OPENING)
    assert schema_validator.validate(
        history_of(run_dir),
        schema_validator.load_schema("execution-history")) == []


def test_the_record_validates_against_the_clean_clone_schema(green_run):
    _, _, run_dir = green_run
    schema = schema_validator.load_schema("clean-clone-result")

    assert schema_validator.unsupported_keywords(schema) == []
    assert schema_validator.validate(record_of(run_dir), schema) == []


def test_a_record_missing_a_required_field_is_reported_by_that_schema(green_run):
    """Control: the validation above must be able to fail."""
    _, _, run_dir = green_run
    schema = schema_validator.load_schema("clean-clone-result")
    record = record_of(run_dir)
    assert schema["required"], "the schema requires nothing to strip"
    for field in schema["required"]:
        stripped = {k: v for k, v in record.items() if k != field}
        assert schema_validator.validate(stripped, schema), field


def test_that_schema_appears_in_no_stages_schemas_map():
    """The coordinator writes this record, not an agent, so no stage is asked
    to satisfy it — as with revert-check-result."""
    shipped = conftest.shipped_workflow()
    for stage in shipped["stages"]:
        assert "clean-clone-result" not in stage.get("schemas", {}).values()
    assert SUITE_ARTIFACT not in json.dumps(shipped)


# --------------------------------------------------------------------------
# The record carries an exit status and no count of tests
# --------------------------------------------------------------------------


#: Every field name the record may carry, off the schema this repository ships
#: rather than written here.
RECORD_FIELDS = set(
    schema_validator.load_schema("clean-clone-result")["properties"])

#: What a count of tests would be called if one had been derived. The names the
#: narrowed test-results schema removed, plus the shapes a framework's summary
#: line would most plausibly arrive as.
COUNT_FIELDS = ("tests_run", "tests_passed", "tests_failed", "failures",
                "passed", "failed", "total")


def counts_in(record: dict) -> list[str]:
    """Every field of a record that looks like a count of tests.

    A list rather than an assertion so the same statement can be made of a
    record that does carry one, which is the control.
    """
    found = [field for field in record if field in COUNT_FIELDS]
    found += [f"{field} is a number" for field, value in record.items()
              if isinstance(value, int) and not isinstance(value, bool)
              and field != "exit_code"]
    return sorted(found)


def test_the_record_carries_an_exit_code_and_no_count_of_tests(green_run):
    """The suite announced a count in its own words. The record carries the
    exit status, the command, the tail and the path — and no number derived
    from that line."""
    _, _, run_dir = green_run
    record = record_of(run_dir)

    assert set(record) <= RECORD_FIELDS
    assert counts_in(record) == []
    assert record["exit_code"] == 0


def test_the_announced_counts_survive_only_as_the_text_of_the_output(green_run):
    _, _, run_dir = green_run
    record = record_of(run_dir)
    assert SUMMARY_LINE in record["output_tail"]
    assert SUMMARY_LINE in Path(record["output_path"]).read_text(
        encoding="utf-8")


def test_the_same_scan_reports_a_record_that_does_carry_a_count(green_run):
    """Control for the absence above."""
    _, _, run_dir = green_run
    planted = {**record_of(run_dir), "tests_passed": ANNOUNCED_PASSED}
    assert counts_in(planted) == sorted(
        ["tests_passed", "tests_passed is a number"])


# --------------------------------------------------------------------------
# A red run is handed to the verifier
# --------------------------------------------------------------------------


def handed_on_lines(run_dir: Path) -> list[dict]:
    """Every event recording a red fresh-clone run, read by its kind.

    A list rather than an assertion, so the same reading can be made of a run
    whose suite never failed, which is the control.
    """
    return [entry for entry in history_of(run_dir)
            if entry["event"] == "clean-clone-failed"]


def test_a_red_run_is_handed_to_the_verifier_whose_verdict_routes_the_retry(
    handed_on_run,
):
    """The verifier's turn is taken over the red run, and what comes next is
    the stage its verdict's category routes to — the authoring stage, by the
    fixture's table — after which the run reaches its end green."""
    code, runner, run_dir = handed_on_run

    assert code == 0
    assert runner.calls == [AUTHORING, VERIFYING, AUTHORING, VERIFYING]
    assert state_of(run_dir)["status"] == "completed"
    assert record_of(run_dir)["exit_code"] == 0


def test_the_verifier_is_given_the_red_runs_record(handed_on_run):
    """What the hand-off is *for*, read off the prompts the coordinator
    rendered: the verifier's first turn carries the red run's record and the
    path to the whole of its output; the authoring stage's first turn, before
    any run, carries none."""
    _, runner, run_dir = handed_on_run
    first_verification = runner.prompts[VERIFYING][0]

    assert '"exit_code": 1' in first_verification
    # The record is handed over as the JSON it is written in, so its path is
    # looked for as JSON encodes it, which doubles a Windows backslash.
    assert json.dumps(str(retained_output_of(run_dir, 1, 1)))[1:-1] in \
        first_verification
    assert '"exit_code"' not in runner.prompts[AUTHORING][0]
    assert '"exit_code": 1' in rendered_prompt(run_dir, VERIFYING, 1)


def test_the_red_runs_event_says_it_is_handed_to_the_verifier(handed_on_run):
    """Without this line a reader of events.log meets a verifier turn and has
    no way to tell it from one over a passing suite. It names the retained
    record and output, which exist and hold that red run; it records no retry
    decision; and it carries the run's duration under the clean-clone
    operation, so the duration log records red runs as it records green
    ones."""
    _, _, run_dir = handed_on_run
    (line,) = handed_on_lines(run_dir)
    failed_result = retained_of(1, 1)
    failed_output = retained_output_of(run_dir, 1, 1)

    assert line["stage"] == VERIFYING
    assert VERIFYING in line["message"]
    assert failed_result in line["message"]
    assert str(failed_output) in line["message"]
    assert "retry_decision" not in line
    assert "retry_stage" not in line
    assert line["operation"] == story_coordinator.CLEAN_CLONE_OPERATION
    assert isinstance(line["duration_seconds"], (int, float))
    assert read_json(run_dir / failed_result)["exit_code"] == 1
    assert failed_output.is_file()
    assert schema_validator.validate(
        history_of(run_dir),
        schema_validator.load_schema("execution-history")) == []


def test_a_passing_runs_event_carries_its_duration_the_same_way(green_run):
    """The other half of the duration log's reading: a green run's event
    carries its duration under the same operation."""
    _, _, run_dir = green_run
    (passed,) = [entry for entry in history_of(run_dir)
                 if entry["event"] == "clean-clone-passed"]
    assert passed["operation"] == story_coordinator.CLEAN_CLONE_OPERATION
    assert isinstance(passed["duration_seconds"], (int, float))


def test_a_run_whose_suite_never_failed_carries_no_such_line(green_run):
    """Control for the reading above: the same scan over a run that passed
    finds nothing, so the line is written where a red run was met."""
    _, _, run_dir = green_run
    assert handed_on_lines(run_dir) == []
    assert record_of(run_dir)["exit_code"] == 0


def test_the_red_run_records_no_self_route_of_any_kind(handed_on_run):
    """No self-route artifact, no self-routed event, no counter moved, no
    try-numbered prompt: a red suite says nothing about which stage broke the
    tree, so no stage is run again in place for it."""
    _, _, run_dir = handed_on_run

    assert self_route_records(run_dir) == []
    assert [e for e in history_of(run_dir) if e["event"] == "self-routed"] == []
    assert state_of(run_dir)["self_route_count"] == 0
    assert not (run_dir / story_coordinator.prompt_file(VERIFYING, 1, 1)).exists()
    assert not (run_dir / story_coordinator.prompt_file(AUTHORING, 1, 1)).exists()


def test_the_same_stage_does_self_route_when_it_withholds_an_output(
    make_target, harness_root,
):
    """The control for the absence above: the same stage of the same workflow,
    meeting a cause that *is* routed back in place — a required output it did
    not write — re-runs, writes a self-route record and appends a self-routed
    event."""
    target_root = make_target("withholds-an-output")
    runner = WithholdingRunner(target_root, {AUTHORING: [REPAIR]},
                               withhold={1: conftest.TEST_RESULTS})
    code = story_coordinator.run_story(
        STORY_ID, harness_root, target_root, runner)
    run_dir = run_dir_of(target_root)

    assert code == 0
    assert runner.calls == [AUTHORING, AUTHORING, VERIFYING]
    assert [record["failure"] for _, record in self_route_records(run_dir)] == [
        story_coordinator.MISSING_REQUIRED_ARTIFACTS]
    assert [e["stage"] for e in history_of(run_dir)
            if e["event"] == "self-routed"] == [AUTHORING]
    assert (run_dir / story_coordinator.prompt_file(AUTHORING, 1, 1)).is_file()


def test_the_coordinator_takes_no_retry_of_its_own_on_a_red_run(
    target_root, harness_root,
):
    """Nothing a retry spends is spent by the hand-off itself.

    Observed at the verifier's first invocation — the turn the red run was
    handed to — rather than at the end of the run, because the verdict that
    verification returns does route a retry. Its control is the state that
    same run ends with, where the retry the *verifier* asked for has spent
    one, archived the attempt and written its history.
    """
    runner = SnapshotRunner(target_root,
                            plan_touching_nothing_after([BROKEN, REPAIR]),
                            verdicts=[FAILED, PASS])
    code = story_coordinator.run_story(
        STORY_ID, harness_root, target_root, runner)
    run_dir = run_dir_of(target_root)
    at_the_verifier = runner.snapshots[1]

    assert code == 0
    assert runner.calls[1] == VERIFYING
    assert at_the_verifier["retry_count"] == 0
    assert at_the_verifier["unshadowed_suite_failure"]["exit_code"] == 1
    assert runner.attempts_dir_at[1] is False
    assert runner.retry_history_at[1] is False

    ended = state_of(run_dir)
    assert ended["retry_count"] == 1
    assert (run_dir / "attempts" / "attempt-1").is_dir()
    assert (run_dir / "retry-history.json").is_file()


def test_a_later_passing_run_clears_the_outstanding_failure_with_a_note(
    handed_on_run,
):
    """The red run of the first verification is superseded by the green one the
    second verification is given: the state carries no outstanding failure and
    events.log says which failure was cleared, naming its retained record."""
    _, _, run_dir = handed_on_run
    line = story_coordinator.suite_failure_shadowed_by_clean_clone_note({
        "stage": VERIFYING, "exit_code": 1, "result_path": retained_of(1, 1),
        "output_path": str(retained_output_of(run_dir, 1, 1))})
    cleared = [entry for entry in history_of(run_dir)
               if entry["event"] == "note" and entry["message"] == line]
    assert state_of(run_dir)["unshadowed_suite_failure"] == {}
    assert len(cleared) == 1
    assert cleared[0]["stage"] == VERIFYING


# --------------------------------------------------------------------------
# A suite that stays red still stops the run, through the verifier's retries
# --------------------------------------------------------------------------


#: More invocations than any run of this fixture can take. The plan is made
#: longer than the run so that the run ending is the ceiling being reached
#: rather than the plan running out and the default repairing the suite.
MORE_THAN_ANY_RUN_TAKES = 10


@pytest.fixture
def never_repaired_run(target_root, harness_root):
    """Every invocation leaves the suite red and every verdict fails it, so
    what ends this run is the retry ceiling the verifier's own
    recommendations spend."""
    return drive(target_root, harness_root,
                 plan_touching_nothing_after(
                     [BROKEN] * MORE_THAN_ANY_RUN_TAKES),
                 verdicts=[FAILED])


def test_a_suite_that_stays_red_stops_the_run_at_the_retry_ceiling(
    never_repaired_run, target_root,
):
    code, runner, run_dir = never_repaired_run
    reason = story_coordinator.escalation_reason(run_dir)

    assert code == 2
    assert state_of(run_dir)["status"] == "escalated"
    assert "retries are exhausted" in reason
    assert runner.calls.count(AUTHORING) == runner.calls.count(VERIFYING)
    assert 1 < runner.calls.count(AUTHORING) < MORE_THAN_ANY_RUN_TAKES
    assert state_of(run_dir)["retry_count"] == runner.calls.count(VERIFYING) - 1
    # One run per verification, every one of them red and handed on.
    assert len(suite_runs_of(target_root)) == runner.calls.count(VERIFYING)
    assert len(handed_on_lines(run_dir)) == runner.calls.count(VERIFYING)


def test_that_run_took_no_self_route_for_any_of_its_red_runs(
    never_repaired_run,
):
    """The absence over a whole run rather than over one hand-off, with the
    handed-on lines beside it: one per red run the run met, so the empty
    self-route list is a run that recorded its failures somewhere rather than
    a run that met none."""
    _, runner, run_dir = never_repaired_run

    assert self_route_records(run_dir) == []
    assert [e for e in history_of(run_dir) if e["event"] == "self-routed"] == []
    assert len(handed_on_lines(run_dir)) == runner.calls.count(VERIFYING) > 1


def test_the_failure_still_standing_is_the_last_one_and_state_names_it(
    never_repaired_run,
):
    """What a reader of state.json is left with: the most recent red run,
    whose retained record and output are both files that exist and describe a
    run that exited non-zero — and every earlier red run's pair is still where
    its own line said it was."""
    _, runner, run_dir = never_repaired_run
    outstanding = state_of(run_dir)["unshadowed_suite_failure"]
    verifications = runner.calls.count(VERIFYING)

    assert outstanding["stage"] == VERIFYING
    assert outstanding["attempt"] == verifications
    assert outstanding["exit_code"] == 1
    assert outstanding["result_path"] == retained_of(verifications,
                                                     verifications)
    assert read_json(run_dir / outstanding["result_path"])["exit_code"] == 1
    assert Path(outstanding["output_path"]).is_file()
    for each in range(1, verifications + 1):
        assert read_json(run_dir / retained_of(each, each))["exit_code"] == 1
        assert retained_output_of(run_dir, each, each).is_file()


def test_a_passing_verdict_over_a_red_run_is_refused_at_the_end(
    make_target, harness_root,
):
    """The end-of-run refusal stays: a verifier that passes the story over a
    red run leaves the failure outstanding, and the run is stopped naming the
    red run's record and output rather than completed."""
    target_root = make_target("passed-over-red")
    code, runner, run_dir = drive(target_root, harness_root,
                                  plan_touching_nothing_after([BROKEN]))
    reason = story_coordinator.escalation_reason(run_dir)

    assert code == 2
    assert runner.calls == STAGE_NAMES
    assert state_of(run_dir)["status"] == "escalated"
    assert retained_of(1, 1) in reason
    assert str(retained_output_of(run_dir, 1, 1)) in reason
    assert "story-completed" not in events_of(run_dir)


# --------------------------------------------------------------------------
# A check that could not run permits nothing
# --------------------------------------------------------------------------


def test_a_command_that_cannot_be_started_stops_before_the_verifier(
    make_target, harness_root,
):
    """Not a pass and not a hand-off: a run that could not be made decides
    nothing, and the verifier's turn is never taken over it."""
    target_root = make_target("unrunnable", test_command=UNRUNNABLE_COMMAND)
    code, runner, run_dir = drive(target_root, harness_root)

    record = record_of(run_dir)
    assert code == 2
    assert record["ran"] is False
    assert "exit_code" not in record
    assert record["reason"]
    assert record["reason"] in story_coordinator.escalation_reason(run_dir)
    assert state_of(run_dir)["status"] == "escalated"
    assert state_of(run_dir)["unrun_check"]["check"] == (
        story_coordinator.UNRUN_CLEAN_CLONE)
    assert not self_route_records(run_dir)
    assert runner.calls == [AUTHORING]


def test_the_same_run_with_a_runnable_command_does_not_escalate(green_run):
    """The control beside it: the two runs differ in whether the configured
    command exists and in nothing else."""
    code, runner, run_dir = green_run
    assert code == 0
    assert record_of(run_dir)["ran"] is True
    assert runner.calls == STAGE_NAMES


# --------------------------------------------------------------------------
# A workflow that declares no clean-clone check runs no suite
# --------------------------------------------------------------------------


def without_the_declaration(tmp_path: Path,
                            name: str = "no-clean-clone") -> tuple[Path, dict]:
    """The same workflow with the clean-clone declaration removed, which is
    this mechanism disabled: the key is the switch."""
    workflow = json.loads(json.dumps(WORKFLOW))
    for stage in workflow["stages"]:
        stage.pop("clean_clone", None)
    workflow["name"] = name
    root = materialize(workflow, tmp_path / name)
    return root, workflow


def test_a_workflow_declaring_no_clean_clone_check_runs_no_suite(
    make_target, tmp_path,
):
    """The authoring stage leaves the suite red and the run completes anyway,
    because no suite was run, no record was written and no failure was
    recorded as outstanding."""
    harness, workflow = without_the_declaration(tmp_path)
    target_root = make_target("undeclared", workflow=workflow["name"])
    code, runner, run_dir = drive(target_root, harness,
                                  plan_touching_nothing_after([BROKEN]),
                                  workflow=workflow)

    assert code == 0
    assert runner.calls == STAGE_NAMES
    assert state_of(run_dir)["status"] == "completed"
    assert not (run_dir / SUITE_ARTIFACT).exists()
    assert not state_of(run_dir)["unshadowed_suite_failure"]
    assert suite_runs_of(target_root) == []
    assert "suite-rerun-started" not in events_of(run_dir)


def test_the_identical_run_under_the_declaring_workflow_runs_the_suite(
    make_target, harness_root,
):
    """The control beside it. Same fake runner, same plan, same target — and
    the declaration is the only difference."""
    target_root = make_target("declared-control")
    _, _, run_dir = drive(target_root, harness_root,
                          plan_touching_nothing_after([BROKEN]))

    assert (run_dir / SUITE_ARTIFACT).is_file()
    assert handed_on_lines(run_dir)
    assert len(suite_runs_of(target_root)) == 1
    assert "suite-rerun-started" in events_of(run_dir)


# --------------------------------------------------------------------------
# Every coordinator suite run keeps its whole output
# --------------------------------------------------------------------------


@pytest.fixture
def every_run(make_target, tmp_path):
    """One run making both of the coordinator's whole-suite runs: the revert
    check on the authoring stage's governed edits, and the fresh-clone run
    before the verifier's turn."""
    target_root = make_target("every-run", workflow=ALL_RUNS["name"])
    harness = materialize(ALL_RUNS, tmp_path / "every-run-harness")
    return drive(target_root, harness, workflow=ALL_RUNS)


#: The records, named off the declarations that write them rather than
#: written here.
CLEAN_CLONE_ARTIFACT = story_coordinator.clean_clone_artifact(ALL_RUNS["stages"])
EVERY_RUN_ARTIFACTS = [
    next(s["revert_check"]["result"] for s in ALL_RUNS["stages"]
         if "revert_check" in s),
    CLEAN_CLONE_ARTIFACT,
]


def output_file_named_by(run_dir: Path, artifact: str) -> Path:
    """The output file the record under `artifact` should name.

    The revert check names the file beside its own record. The fresh-clone
    run's canonical record names the output beside its retained record, the
    pair no later run writes over, so both copies of the record cite what
    survives.
    """
    named = retained_of(1, 1, artifact) if artifact == CLEAN_CLONE_ARTIFACT \
        else artifact
    return run_dir / story_coordinator.suite_output_file(named)


@pytest.mark.parametrize("artifact", EVERY_RUN_ARTIFACTS)
def test_each_coordinator_suite_run_names_the_file_holding_its_whole_output(
    every_run, artifact,
):
    """The path is in the record, the file is where the record says, and the
    filename is the one the shared helper derives — so no call site spells an
    output filename."""
    _, _, run_dir = every_run
    record = record_of(run_dir, artifact)
    written = Path(record["output_path"])

    assert written.is_file()
    assert written == output_file_named_by(run_dir, artifact)
    assert written.parent == run_dir


@pytest.mark.parametrize("artifact", EVERY_RUN_ARTIFACTS)
def test_content_the_tail_lost_is_in_the_file_that_run_names(
    every_run, artifact,
):
    """The suite prints far more than the retained tail can hold, so its first
    line is *absent* from the tail — which is what makes its presence in the
    file evidence — and the tail is the end of what the file holds."""
    _, _, run_dir = every_run
    record = record_of(run_dir, artifact)
    output = Path(record["output_path"]).read_text(encoding="utf-8")

    assert len(output) > TAIL
    assert EARLY_MARKER not in record["output_tail"]
    assert EARLY_MARKER in output
    assert output.endswith(record["output_tail"])


def test_the_retained_record_is_the_canonical_records_copy(every_run):
    """The fresh-clone run is kept twice: the canonical record a publication
    reads, and the retained one keyed by the verification. They are one
    record."""
    _, _, run_dir = every_run
    assert record_of(run_dir, retained_of(1, 1, CLEAN_CLONE_ARTIFACT)) == (
        record_of(run_dir, CLEAN_CLONE_ARTIFACT))


def test_the_revert_check_still_decides_what_it_decided_before(every_run):
    """The revert check keeps its behaviour: it ran the suite with the governed
    edits reverted and permitted them, because that run failed."""
    _, _, run_dir = every_run
    record = record_of(run_dir, EVERY_RUN_ARTIFACTS[0])
    assert record["permitted"] is True
    assert record["paths"] == [SENTINEL]
    assert record["exit_code"] != 0


def test_the_fresh_clone_run_passed_over_the_committed_story(every_run):
    _, _, run_dir = every_run
    record = record_of(run_dir, CLEAN_CLONE_ARTIFACT)
    assert record["ran"] is True
    assert record["exit_code"] == 0
    assert "clean-clone-passed" in events_of(run_dir)


# --------------------------------------------------------------------------
# What the shipped schemas say
# --------------------------------------------------------------------------


TEST_RESULTS_SCHEMA = read_json(
    REPO_ROOT / "schemas" / "test-results.schema.json")

#: The fields the narrowed schema removed, named here so their absence is
#: asserted rather than assumed.
REMOVED_FIELDS = ("status", "tests_run", "tests_passed", "tests_failed",
                  "failures")


def test_the_test_results_schema_asks_only_what_the_author_knows():
    declared = set(TEST_RESULTS_SCHEMA["properties"])
    assert set(TEST_RESULTS_SCHEMA["required"]) <= declared
    for field in REMOVED_FIELDS:
        assert field not in declared, field


#: A value of each JSON type a schema field may declare, so an instance
#: satisfying whatever a schema requires is built from the schema's own
#: required list rather than from field names typed here.
VALUE_OF_TYPE = {"integer": 0, "number": 0, "string": "", "boolean": False,
                 "array": [], "object": {}, "null": None}


def instance_of_the_required_fields(schema: dict) -> dict:
    """An instance giving each field `schema` requires a value of its type."""
    required = schema["required"]
    assert required, "the schema requires no field to build an instance from"
    instance = {}
    for field in required:
        declared_type = schema["properties"].get(field, {}).get("type")
        assert declared_type in VALUE_OF_TYPE, (
            f"required field {field!r} declares no type an instance can be "
            f"built for: {declared_type!r}")
        instance[field] = VALUE_OF_TYPE[declared_type]
    return instance


def test_that_schema_accepts_what_the_author_writes_and_refuses_silence():
    schema = schema_validator.load_schema("test-results")
    assert schema_validator.validate(
        instance_of_the_required_fields(schema), schema) == []
    assert schema_validator.validate({}, schema)


def test_the_schema_says_why_the_counts_are_not_replaced():
    """The reasoning is recorded where the agent writing the artifact meets
    it: what is lost, why it cannot be asked of a target, and that the
    verdict now comes from the coordinator's own run."""
    description = TEST_RESULTS_SCHEMA["description"]
    for phrase in ("test framework", "exit code", "fresh clone"):
        assert phrase in description, phrase
    for field in REMOVED_FIELDS:
        assert field in description, field


def suite_declarations_in(stages: list[dict]) -> dict[str, str]:
    """Every coordinator suite run a workflow declares, as key to artifact.

    A stage key whose value names a result artifact is a check the coordinator
    runs and records; that shape is what they share, so the collection is read
    off a definition rather than written out here.
    """
    return {key: value["result"] for stage in stages
            for key, value in stage.items()
            if isinstance(value, dict) and isinstance(value.get("result"), str)}


#: Which checks make a coordinator suite run: taken off the fixture that
#: declares every one of them, because that is the mechanism, not the
#: deployment.
SUITE_DECLARATION_KEYS = sorted(suite_declarations_in(ALL_RUNS["stages"]))

SHIPPED_SCHEMA_NAMES = schema_validator.shipped_schemas(REPO_ROOT)


def describing_schema(stage: dict, artifact: str) -> str:
    """The name of the schema describing an artifact a stage declares.

    A stem the manifest does not carry is resolved by removing the stage's
    name from its front — `tester-changed-files.json` beside `changed-files`,
    the convention this repository ships. A name that resolves to no shipped
    schema is returned as it is, so the caller's assertion against the
    manifest reddens rather than this quietly inventing an answer.
    """
    stem = Path(artifact).stem
    prefix = f"{stage['name']}-"
    if stem not in SHIPPED_SCHEMA_NAMES and stem.startswith(prefix):
        return stem[len(prefix):]
    return stem


def shipped_schemas_for(key: str) -> list[str]:
    """The distinct schemas describing the records the shipped stages declare
    under one check."""
    return list(dict.fromkeys(
        describing_schema(stage, stage[key]["result"])
        for stage in conftest.shipped_workflow()["stages"]
        if isinstance(stage.get(key), dict)
        and isinstance(stage[key].get("result"), str)))


#: The schemas describing those records in this repository's own deployment.
COORDINATOR_RECORD_SCHEMAS = [
    stem for key in SUITE_DECLARATION_KEYS for stem in shipped_schemas_for(key)
]

# The premise the parametrization below rests on: one distinct shipped schema
# per declaration key, so a derivation collecting nothing, or a key resolving
# to two schemas, reddens here rather than emptying or mispairing the cases.
assert COORDINATOR_RECORD_SCHEMAS, "no coordinator suite record was collected"
assert len(set(COORDINATOR_RECORD_SCHEMAS)) == len(
    COORDINATOR_RECORD_SCHEMAS) == len(SUITE_DECLARATION_KEYS), (
    COORDINATOR_RECORD_SCHEMAS, SUITE_DECLARATION_KEYS)
assert set(COORDINATOR_RECORD_SCHEMAS) <= set(SHIPPED_SCHEMA_NAMES), (
    COORDINATOR_RECORD_SCHEMAS)


@pytest.mark.parametrize("stem", COORDINATOR_RECORD_SCHEMAS)
def test_every_coordinator_suite_record_declares_the_output_path(stem):
    schema = schema_validator.load_schema(stem)
    assert "output_path" in schema["properties"]
    assert "output_tail" in schema["properties"]
    assert "output_path" not in schema.get("required", [])


# --------------------------------------------------------------------------
# What the shipped prompts say
#
# These read what this repository ships, deliberately: an assertion about what
# a stage is told has to read the words the stage is given.
# --------------------------------------------------------------------------


VERIFIER_PROMPT = (REPO_ROOT / "prompts" / "story-verifier.md").read_text(
    encoding="utf-8")
TESTER_PROMPT = (REPO_ROOT / "prompts" / "story-tester.md").read_text(
    encoding="utf-8")

PLACEHOLDER = f"{{{{{SUITE_FIELD}}}}}"


def test_the_shipped_verifier_prompt_injects_the_coordinators_record():
    assert PLACEHOLDER in VERIFIER_PROMPT


def test_the_verifier_is_told_to_take_the_whole_suite_verdict_from_it():
    """The paragraph that tells the verifier where the whole-suite verdict
    comes from points at the coordinator's record: its exit code, and the file
    its output_path names for more than the tail."""
    paragraphs = [paragraph for paragraph in VERIFIER_PROMPT.split("\n\n")
                  if "whole-suite verdict" in paragraph
                  and "modules the story touched" in paragraph]
    assert len(paragraphs) == 1, paragraphs
    (passage,) = paragraphs
    assert "coordinator" in passage
    assert "exit code" in passage
    assert "output_path" in passage


def test_the_record_reaches_a_rendered_shipped_verifier_prompt(
    make_target, tmp_path,
):
    """Driven as a run rather than argued from the template: a harness root
    whose verifying stage carries the shipped verifier prompt, and the record
    the coordinator wrote is in the prompt that stage was handed."""
    target_root = make_target("shipped-verifier-prompt")
    harness = materialize(WORKFLOW, tmp_path / "shipped-verifier-harness",
                          {**PROMPTS, VERIFYING: VERIFIER_PROMPT})
    code, _, run_dir = drive(target_root, harness)
    prompt = rendered_prompt(run_dir, VERIFYING)

    assert code == 0
    assert PLACEHOLDER not in prompt
    assert '"exit_code": 0' in prompt
    # Looked for as the record's JSON encodes it, as above.
    assert json.dumps(str(retained_output_of(run_dir, 1, 1)))[1:-1] in prompt


def test_a_context_built_without_the_record_renders_nothing_there():
    """The control: the field is injected because the coordinator found a
    record, not because the assembler always fills it."""
    assert context_assembler.render(
        PLACEHOLDER, {SUITE_FIELD: None}) == "None"
    assert context_assembler.render(
        PLACEHOLDER, {SUITE_FIELD: '{"exit_code": 0}'}) == '{"exit_code": 0}'


def test_the_shipped_tester_prompt_says_what_the_stage_does_instead():
    """The stage is told it authors and records, that the coordinator runs the
    suite in a fresh clone before the verifier's turn, and it is handed the
    latest record of that run."""
    for phrase in ("executes no test command", "coordinator", "fresh clone",
                   PLACEHOLDER):
        assert phrase in TESTER_PROMPT, phrase


# --------------------------------------------------------------------------
# Nothing under orchestration/ turns a suite's output into a count
# --------------------------------------------------------------------------


ORCHESTRATION_MODULES = sorted(COORDINATION_DIR.glob("*.py"))

# Otherwise the parametrization below could quietly collect nothing.
assert any(path.name == "story_coordinator.py"
           for path in ORCHESTRATION_MODULES), (
    "the scan found no story_coordinator.py under orchestration/")


def counts_derived_in(source: str) -> list[str]:
    """Every place a module names a count of tests."""
    return sorted(field for field in
                  ("tests_run", "tests_passed", "tests_failed", "tests_written")
                  if field in source)


@pytest.mark.parametrize("module", ORCHESTRATION_MODULES,
                         ids=[p.name for p in ORCHESTRATION_MODULES])
def test_no_orchestration_module_derives_a_count_from_a_suites_output(module):
    assert counts_derived_in(module.read_text(encoding="utf-8")) == []


def test_the_same_scan_reports_a_derivation_planted_in_that_source():
    """The control: the same scan over the same source with a count derived
    from the run's output reports it."""
    planted = COORDINATOR_SOURCE.replace(
        "output_tail=output[-CLEAN_CLONE_OUTPUT_TAIL:],",
        "output_tail=output[-CLEAN_CLONE_OUTPUT_TAIL:],\n"
        "        tests_passed=output.count(' passed'),",
        1)
    assert planted != COORDINATOR_SOURCE
    assert counts_derived_in(planted) == ["tests_passed"]
