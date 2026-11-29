"""Independent validation for story-250: a run stopped because a check could
not run resumes by running that check again.

Sometimes a run stops after a stage has finished its work, only because a
check the harness runs next could not run at all — a command the check needs
is missing from the machine, say. Nothing about the stage's work was judged.
Such a stop now records which check could not run and which stage's work it
was checking, and resuming it with the story and the branch exactly as the
stop left them runs that check, and the ones after it, against the work as it
stands, without invoking the stage's agent and without opening a new entry of
the run. Anything else re-enters the stage as before.

The fresh-clone run is the one check made before a stage's turn rather than
after it: since story-286 the whole suite runs once, in a fresh clone, before
the verifier's turn on each new verification. A stop because it could not run
comes before the verifier's agent is invoked, and its re-run runs the check
again and then takes the verifier's turn, invoking no stage before it. A stop
the earlier harness recorded — at the working-tree suite run a stage once
declared, or at a fresh-clone check made after a recorded verdict — resumes
too: the first re-enters the stage it stopped at, the second runs the check
and takes a fresh verifier turn.

Every run here is real: a target repository built under tmp_path, a harness
root materialized from a workflow this module builds with `tests/conftest.py`'s
builders, and a recording fake runner standing in for every stage's agent, so
a resume that invoked an agent shows that stage among its calls. Each stop is
forced the way a machine forces it — through configuration naming a command
the machine does not have yet, written outside every repository the run reads
— or, for the output schema check, through that check's own seam, the function
the stage loop calls to check a stage's artifacts. Fixing the environment is
then providing the command, or closing the seam: no story, code or harness
changes.

The workflow declares every check a stop can record. Its first stage declares
the revert check and the suite census, and may not create files under a
governed directory; the judging stage declares an inspection and the
clean-clone check. The pre-stage inspection is replaced by a recorder that
writes nothing, so whether a resume inspected is read off the recorder rather
than inferred, and the accounting of a verdict's findings is wrapped by one
that counts each call before making it.

A re-run keeps what a run that never stopped would keep (story-255). A re-run
of the fresh-clone check before the verification a repair pass returns to
takes that verification's turn once, so a rejection of a decision the pass
carried is recorded once and the accounting gives the rejected finding the
grounds a first-time run gives it; that case runs story-219's decided-repair
fixture, whose inspection routes a finding, with the real inspection restored
for it. And the stage the re-run's first iteration re-runs in place keeps its
self-route counts, so a self-route it takes is numbered after those before the
stop and spends what was left of its budget.

Each absence asserted here carries a control beside it:

  * a resume that invoked no agent for the stage sits beside the stopped run
    whose recorder did see that stage, and beside the re-entries, whose
    recorder sees it again;
  * "no record" after a check that ran and failed, or after a stop of another
    kind, sits beside the same check stopped because it could not run, which
    records one;
  * "nothing recorded twice" is equality with a control run whose check ran the
    first time, record for record, from the check on and before it;
  * "no inspection on the resume" sits beside the resumes past the first
    stage, whose recorder sees the judging stage's inspection;
  * the exemption from the nothing-has-changed guard sits beside the same run
    with its record taken off, which the guard refuses, and beside a mutant
    coordinator with the exemption removed, which refuses the same resume;
  * the corrected branch comparison sits beside a mutant restoring the
    parent-only comparison, which takes an amended holding commit for the
    tree the stop left;
  * "no record" on the state a later stage's agent opens on, after a re-run
    whose recorded check had nothing to decide, sits beside a mutant with the
    removals that answer for such a check taken out, under which that agent
    opens on the record;
  * "no record" after a re-run that stopped for another reason, and on the
    state the verifier's agent opens on, sits beside a mutant that keeps the
    record once the check has answered and whose `_escalate` keeps it, under
    which that agent opens on the record and the stop saves it;
  * "no rejection, decision record or roll-back written by the stop" before
    the verification a repair pass returns to is the zero counts beside the
    re-run's and a first-time control's, where each count is one; and the
    accounting the re-run writes, equal to that control's, sits beside a
    mutant that judges the verdict on disk instead of taking the verifier's
    turn, whose accounting differs from it;
  * the resumed line of a re-run of the fresh-clone check, which says
    nothing of the verifier's agent not being invoked, sits beside the
    resumed line of a re-run of the suite census, a check after its stage's
    turn, which says that stage's agent is not invoked;
  * a re-entry after a stop at the fresh-clone check whose line does not say
    the re-entry leaves the check un-run, and whose verifier turn follows a
    fresh-clone run, sits beside the re-entry under a workflow no longer
    declaring the check, whose line says so and whose turn follows none — and
    that re-entry's absences sit beside the others' in the same way;
  * a stop the earlier harness recorded at a working-tree suite run, not
    refused, sits beside the same state file with its record taken off,
    which the guard refuses; and a resume invoking no stage before the
    verifier sits beside the stopped run's recorder, which saw it;
  * "no self-route evidence overwritten" by a re-run that re-runs its stage
    in place is the bytes of the evidence the stop left, read again after the
    resume wrote evidence of its own, beside a first-time run that takes the
    same number of self-routes in the same attempt.

Nothing here invokes a model: every stage goes through the fake runner, and
the real agent runner is replaced by one that fails the test if it is reached.
"""
import dataclasses
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

import agent_runner
import command_words
import conftest
import harness_config
import schema_validator
import story_coordinator
import story_inspection
from agent_runner import AgentResult

import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision as own_code
import test_inspection_findings_reach_the_story as inspected

COORDINATOR_PATH = Path(story_coordinator.__file__).resolve()

#: The pre-stage inspection as the coordinator makes it, held before the
#: autouse recorder below replaces it, for the one case here whose verdict
#: has to name a finding an inspection routed.
REAL_INSPECTION = story_inspection.inspect_before_stage
STORY_ID = conftest.SAMPLE_STORY_ID

#: The directory the first stage may not create files under. A modification
#: of a file already there is put to the revert check.
GOVERNED = "tests/"
GOVERNED_FILE = f"{GOVERNED}test_app.py"
GOVERNED_AT_HEAD = "def test_app():\n    assert True\n"
GOVERNED_EDIT = "def test_app():\n    assert True  # the stage's own edit\n"
APP = "src/app.py"

REVERT_ARTIFACT = "revert-probe-result.json"
CENSUS_ARTIFACT = "census-probe-result.json"
FINDINGS_ARTIFACT = "inspection-probe-findings.json"
CORRECTION_ARTIFACT = "correction-probe-pass.json"
DISCARDED = "edits-the-revert-check-undid"
RETRY_CATEGORY = "the-work"


def writing_stage(*, governed: str = GOVERNED, records_its_changes: bool = True,
                  later_checks: bool = True) -> dict:
    """The first stage. Called with no arguments it is the stage every run
    here starts under; the arguments derive the two definitions under which a
    resumed revert check has nothing to decide — one governing a directory the
    stage's edit is not under, and one declaring no record of the stage's
    changes — and drop the checks declared after the revert check."""
    declarations: dict = {}
    if records_its_changes:
        declarations["changed_files"] = conftest.CHANGED_FILES
    if later_checks:
        declarations["suite_census"] = {"result": CENSUS_ARTIFACT,
                                        "baseline": "stage-baseline",
                                        "paths": [GOVERNED]}
    return conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        may_not_create=(governed,),
        revert_check={"result": REVERT_ARTIFACT, "baseline": "stage-baseline",
                      "discarded": DISCARDED},
        schemas={conftest.CHANGED_FILES: "changed-files"},
        **declarations)


def judging_stage(*, clean_clone: bool = True,
                  correction_pass: bool = False) -> dict:
    declarations = {}
    if clean_clone:
        declarations["clean_clone"] = {"result": conftest.CLEAN_CLONE_RESULT}
    if correction_pass:
        declarations["correction_pass"] = {"result": CORRECTION_ARTIFACT,
                                           "budget": 1,
                                           "stage": conftest.StageRef(0)}
    return conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        inspection={"result": FINDINGS_ARTIFACT},
        retry_routing={RETRY_CATEGORY: {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}},
        **declarations)


WORKFLOW = conftest.build_workflow(
    writing_stage(), judging_stage(),
    name="a-check-that-could-not-run-workflow")

#: The same definition under the same name with the judging stage no longer
#: declaring the clean-clone check — what a harness that has since stopped
#: declaring a recorded check loads.
WITHOUT_THE_CLEAN_CLONE = conftest.build_workflow(
    writing_stage(), judging_stage(clean_clone=False),
    name=WORKFLOW["name"])

STAGE_NAMES = [stage["name"] for stage in WORKFLOW["stages"]]
WRITING, VERIFYING = STAGE_NAMES

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}
FAILED = {
    "status": "failed",
    "blocking_issues": [{"severity": "high", "issue": "the work is not done",
                         "location": APP,
                         "required_behavior": "the sample behavior exists"}],
    "unverified": [], "retry_recommended": True, "retry_target": RETRY_CATEGORY,
}
DECLINED = {**FAILED, "retry_recommended": False}
del DECLINED["retry_target"]
GUIDANCE = {
    "current_focus": [{"focus": "make the sample behavior exist",
                       "satisfied_when": "the sample behavior exists"}],
    "preserve_behavior": ["the existing behavior"],
    "retry_scope": ["src/"],
}

#: What each stage invocation reports spending, so the live allowance moves
#: and whether a resume restored it can be read off the state.
COST = 0.25

#: The commands the run's checks need, which live on the machine rather than
#: in any repository the run reads. Each target names its own copy of each in
#: its configuration, outside the target, so providing one is a fix to the
#: environment alone. The verification runner is what the revert check and the
#: clean-clone check substitute for the suite command's first word, so the
#: suite command itself is configured but never started here.
RUNNER, SUITE, CENSUS = "verification-runner", "suite", "census"
MACHINE = {
    RUNNER: "exit 0",
    SUITE: "exit 0",
    CENSUS: "echo '{\"tests\": 1}'",
}

#: A verification runner that fails the first time it runs and passes after,
#: so a check that could not run, run again once it is provided, runs and
#: fails exactly as it would have the first time.
FAILS_ONCE = 'if [ -e "$0.ran" ]; then exit 0; fi\ntouch "$0.ran"\nexit 1'

#: The kinds of entry the execution history declares, read off its schema.
HISTORY_KINDS = schema_validator.load_schema(
    "execution-history")["items"]["properties"]["event"]["enum"]


def kind(name: str) -> str:
    """A kind of history entry this module looks for, held at import to being
    one the history declares — so an absence read by kind below is never the
    absence of a name nothing answers to since it was renamed."""
    assert name in HISTORY_KINDS, name
    return name


RESUMED = kind("resumed")
STAGE_STARTED = kind("stage-started")
STAGE_COMPLETED = kind("stage-completed")
SUITE_STARTED = kind("suite-rerun-started")


# --------------------------------------------------------------------------
# The target, the harness and the machine
# --------------------------------------------------------------------------


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, payload) -> None:
    write(path, json.dumps(payload, indent=2) + "\n")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, check=True).stdout


def materialize(workflow: dict, root: Path) -> Path:
    """A harness root carrying `workflow`, made a repository of its own so the
    revision a stop records of it can be compared on a resume — without one
    the guard can never establish sameness and so can never refuse."""
    built = conftest.materialize_workflow(workflow, root)
    conftest.init_repository(built, "the harness these runs are read from")
    return built


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    return materialize(WORKFLOW, tmp_path / "harness")


class Subject:
    """One target repository, the machine its checks run on, and the harness
    it is run under, with what an assertion reads off a run of it."""

    def __init__(self, root: Path, machine: Path, harness: Path):
        self.root = root
        self.machine = machine
        self.harness = harness

    def command(self, name: str) -> Path:
        """The program the target names for `name`, started as one word.

        Its absence is made by removing it, which must leave nothing that
        starts, so it is a program of its own on every system rather than a
        shell started on a script that is gone.
        """
        return conftest.shell_program(self.machine / name)

    def provide(self, name: str, body: str | None = None) -> None:
        path = self.machine / name
        write(path, f"#!/bin/sh\n{MACHINE[name] if body is None else body}\n")
        path.chmod(0o755)
        self.command(name)

    def withdraw(self, name: str) -> None:
        self.command(name).unlink()

    @property
    def run_dir(self) -> Path:
        return conftest.run_dir_for(self.root, STORY_ID)

    @property
    def tree(self) -> Path:
        return conftest.run_root_for(self.root, STORY_ID)

    def state(self) -> dict:
        return json.loads((self.run_dir / "state.json").read_text(encoding="utf-8"))

    def history(self) -> list[dict]:
        return story_coordinator.load_history(self.run_dir)

    def retry_records(self) -> list[dict]:
        path = self.run_dir / "retry-history.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []

    def verification_files(self) -> list[str]:
        directory = self.run_dir / "verification"
        return sorted(path.name for path in directory.iterdir()) \
            if directory.is_dir() else []

    def rewrite_state(self, update) -> None:
        """Rewrite state.json in place. The run directory is ignored, so this
        leaves the tree the run commits as clean as the stop left it."""
        path = self.run_dir / "state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        update(state)
        write_json(path, state)
        assert git(self.tree, "status", "--porcelain").strip() == ""


@pytest.fixture
def make(tmp_path: Path, harness: Path):
    """A factory, so one test can hold a subject and its control side by side.

    The target is the sample target with a file under the governed directory,
    an ignore rule for everything the coordinator writes, and configuration
    naming this subject's own copy of each command its checks need — all of
    them provided, so a subject starts on a machine where every check can run.
    """
    def build(name: str = "subject") -> Subject:
        root = tmp_path / name
        conftest.build_sample_target(root, WORKFLOW["name"])
        machine = tmp_path / f"{name}-machine"
        write(root / GOVERNED_FILE, GOVERNED_AT_HEAD)
        write(root / ".gitignore",
              ".harness/runs/\n.harness/history/\n.harness/logs/\n")
        config = root / ".harness" / "config.yaml"
        text = config.read_text(encoding="utf-8").replace(
            "test_command: echo tests-ok",
            f"test_command: {suite_command(machine)}")
        text += ("verification_runner: "
                 f"{conftest.yaml_command(conftest.shell_program(machine / RUNNER))}\n"
                 "census_command: "
                 f"{conftest.yaml_command(conftest.shell_program(machine / CENSUS))}\n")
        write(config, text)
        conftest.commit_setup(root, "the target these runs start from")
        subject = Subject(root, machine, harness)
        for entry in MACHINE:
            subject.provide(entry)
        return subject
    return build


# --------------------------------------------------------------------------
# The recording runner, the inspection recorder and the schema check's seam
# --------------------------------------------------------------------------


class Runner:
    """A fake agent runner that writes each stage's artifacts and records each
    call, with the state the invocation opened on.

    The first stage changes the source on every invocation and, when asked,
    edits the file under the governed directory too. The judging stage answers
    with the verdicts it was given in order, the last repeated, and writes the
    retry guidance with a failing one — or with every verdict, when asked, so a
    check that could not run after a passing verdict has guidance the stage's
    turn wrote.
    """

    def __init__(self, subject: Subject, verdicts=(PASS,), *,
                 edits_governed: bool = False, guidance_on_pass: bool = False):
        self.subject = subject
        self.verdicts = list(verdicts)
        self.edits_governed = edits_governed
        self.guidance_on_pass = guidance_on_pass
        self.calls: list[str] = []
        self.states: list[dict] = []

    def __call__(self, prompt, *, stage, cwd, **declared):
        run_dir = self.subject.run_dir
        self.calls.append(stage)
        self.states.append(self.subject.state())
        tree = Path(cwd)
        if stage == WRITING:
            attempt = self.calls.count(WRITING)
            write(tree / APP, f"print('attempt {attempt}')\n")
            modified = [APP]
            if self.edits_governed:
                write(tree / GOVERNED_FILE, GOVERNED_EDIT)
                modified.append(GOVERNED_FILE)
            write_json(run_dir / conftest.CHANGED_FILES,
                       {"modified": modified, "created": [], "deleted": []})
            write(run_dir / conftest.IMPLEMENTATION_SUMMARY,
                  f"Did the work, invocation {attempt}.\n")
        elif stage == VERIFYING:
            seen = self.calls.count(VERIFYING) - 1
            verdict = self.verdicts[min(seen, len(self.verdicts) - 1)]
            write_json(run_dir / conftest.VERIFICATION_RESULT,
                       conftest.answering_guidance(verdict, run_dir))
            if verdict["status"] == "failed" or self.guidance_on_pass:
                write_json(run_dir / conftest.RETRY_GUIDANCE, GUIDANCE)
        return AgentResult(ok=True, result_text=f"{stage} done", cost_usd=COST)


class Inspections:
    """What the judging stage's inspection and its accounting were asked to
    do, as (run directory, attempt) pairs, so two subjects of one test are
    told apart. Directories are compared resolved: a run's first invocation
    names its worktree as it was about to be cut, and a later one as git
    lists it, which can differ by a symbolic link in the temporary root."""

    def __init__(self):
        self.made: list[tuple[Path, int]] = []
        self.accounted: list[tuple[Path, int]] = []

    def made_for(self, subject: Subject) -> list[int]:
        return [attempt for run_dir, attempt in self.made
                if run_dir == subject.run_dir.resolve()]

    def accounted_for(self, subject: Subject) -> list[int]:
        return [attempt for run_dir, attempt in self.accounted
                if run_dir == subject.run_dir.resolve()]


def reaches_a_model(*args, **kwargs):
    raise AssertionError("the real agent runner was reached; nothing here may "
                         "invoke a model")


@pytest.fixture(autouse=True)
def inspections(monkeypatch) -> Inspections:
    """The pre-stage inspection replaced by a recorder that writes nothing —
    an inspection that produced no record, which is the case where whether a
    resume inspects again is decided by the loop rather than by a record on
    disk — and the accounting wrapped by one that counts each call before
    making it."""
    seen = Inspections()
    account = story_inspection.account_after_verdict

    def inspect(run_dir, *args, attempt, **kwargs):
        seen.made.append((Path(run_dir).resolve(), attempt))

    def accounting(run_dir, *args, attempt, **kwargs):
        seen.accounted.append((Path(run_dir).resolve(), attempt))
        return account(run_dir, *args, attempt=attempt, **kwargs)

    monkeypatch.setattr(story_inspection, "inspect_before_stage", inspect)
    monkeypatch.setattr(story_inspection, "account_after_verdict", accounting)
    monkeypatch.setattr(agent_runner, "run_agent", reaches_a_model)
    return seen


class Seam:
    """Whether the output schema check finds the list of brief kinds
    unloadable when it checks the judging stage's artifacts."""

    unloadable = False


@pytest.fixture(autouse=True)
def seam(monkeypatch) -> Seam:
    """The function the stage loop calls to check a stage's artifacts, made to
    raise the error an unloadable list of brief kinds raises while the seam is
    open, and to check exactly as it does while it is closed."""
    opened = Seam()
    check = story_coordinator._schema_violation

    def violation(run_dir, stage, kinds_file):
        if opened.unloadable and stage["name"] == VERIFYING:
            raise schema_validator.UnloadableVocabulary(
                kinds_file, f"{kinds_file} could not be loaded")
        return check(run_dir, stage, kinds_file)

    monkeypatch.setattr(story_coordinator, "_schema_violation", violation)
    return opened


# --------------------------------------------------------------------------
# The stops
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Stop:
    """One check that can fail to run, and how this module makes it.

    `withheld` is the command the machine lacks, or None for the output schema
    check, which is made through its seam. `artifact` is what the check's own
    entries in the history name: its record for the checks that run a suite,
    and the verdict for the schema check, whose first entry after it is the
    verdict's. `edits_governed` has the first stage edit the governed file, so
    the revert check runs — and, ahead of a later check, has already undone
    those edits by the time the later one stops. `before_the_turn` says the
    check runs ahead of its stage's turn rather than after it (the fresh-clone
    run, made before the verifier's turn), so the stop comes before that
    stage's agent is invoked, and a re-run takes the turn once the check has
    run.
    """

    check: str
    stage: str
    withheld: str | None
    artifact: str
    edits_governed: bool
    before_the_turn: bool = False


STOPS = [
    Stop(story_coordinator.UNRUN_OUTPUT_SCHEMA, VERIFYING, None,
         conftest.VERIFICATION_RESULT, False),
    Stop(story_coordinator.UNRUN_REVERT_CHECK, WRITING, RUNNER,
         REVERT_ARTIFACT, True),
    Stop(story_coordinator.UNRUN_SUITE_CENSUS, WRITING, CENSUS,
         CENSUS_ARTIFACT, True),
    Stop(story_coordinator.UNRUN_CLEAN_CLONE, VERIFYING, RUNNER,
         conftest.CLEAN_CLONE_RESULT, False, before_the_turn=True),
]
STOP_IDS = [stop.check for stop in STOPS]
CLEAN_CLONE_STOP = next(stop for stop in STOPS
                        if stop.check == story_coordinator.UNRUN_CLEAN_CLONE)
REVERT_STOP = next(stop for stop in STOPS
                   if stop.check == story_coordinator.UNRUN_REVERT_CHECK)
CENSUS_STOP = next(stop for stop in STOPS
                   if stop.check == story_coordinator.UNRUN_SUITE_CENSUS)
SCHEMA_STOP = next(stop for stop in STOPS
                   if stop.check == story_coordinator.UNRUN_OUTPUT_SCHEMA)

# Every check a stop can record is one this module stops at, so a check the
# coordinator adds to its list without a stop here reddens at import rather
# than going unexercised.
assert sorted(STOP_IDS) == sorted(story_coordinator.UNRUN_CHECKS), STOP_IDS


def turns_before_the_stop(stop: Stop) -> list[str]:
    """The stages whose agents the stopped run invoked: every stage up to the
    one the check belongs to, and that one too unless the check runs before
    its turn."""
    through = STAGE_NAMES.index(stop.stage) + (0 if stop.before_the_turn else 1)
    return STAGE_NAMES[:through]


def turns_after_the_rerun(stop: Stop) -> list[str]:
    """The stages a re-run of `stop`'s check invokes: those after the stage it
    belongs to, and that stage itself where the check runs before its turn."""
    return STAGE_NAMES[len(turns_before_the_stop(stop)):]


def break_the_environment(subject: Subject, stop: Stop, seam: Seam) -> None:
    if stop.withheld is None:
        seam.unloadable = True
    else:
        subject.withdraw(stop.withheld)


def fix_the_environment(subject: Subject, stop: Stop, seam: Seam,
                        body: str | None = None) -> None:
    if stop.withheld is None:
        seam.unloadable = False
    else:
        subject.provide(stop.withheld, body)


def drive(subject: Subject, runner: Runner, *, harness: Path | None = None,
          module=story_coordinator, **kwargs) -> int:
    return module.run_story(STORY_ID, harness or subject.harness, subject.root,
                            runner, **kwargs)


def runner_for(subject: Subject, stop: Stop, verdicts=(PASS,), **kwargs) -> Runner:
    return Runner(subject, verdicts, edits_governed=stop.edits_governed, **kwargs)


def stopped(make, stop: Stop, seam: Seam, name: str = "stopped",
            verdicts=(PASS,), **kwargs) -> tuple[Subject, Runner]:
    """A subject whose run stopped because `stop`'s check could not run."""
    subject = make(name)
    break_the_environment(subject, stop, seam)
    runner = runner_for(subject, stop, verdicts, **kwargs)
    assert drive(subject, runner) == 2, "the shape was meant to stop"
    assert subject.state()["status"] == "escalated"
    return subject, runner


def control(make, stop: Stop, seam: Seam, name: str = "control",
            verdicts=(PASS,), body: str | None = None,
            **kwargs) -> tuple[Subject, Runner, int]:
    """The same run on a machine where the check could run the first time."""
    subject = make(name)
    fix_the_environment(subject, stop, seam, body)
    runner = runner_for(subject, stop, verdicts, **kwargs)
    return subject, runner, drive(subject, runner)


def record_of(subject: Subject) -> dict:
    return subject.state()["unrun_check"]


def recorded(subject: Subject, key: str):
    return record_of(subject)[key]


def resumed_lines(subject: Subject) -> list[str]:
    return [entry["message"] for entry in subject.history()
            if entry["event"] == RESUMED]


def shape(entry: dict) -> tuple:
    """What two runs' histories are compared on: the kind of each entry, the
    stage it names and the artifacts it names — not its words or its timing,
    which no two runs share."""
    return (entry["event"], entry.get("stage"), tuple(entry.get("artifacts", [])))


def archived_into_the_entry(subject: Subject) -> Path:
    """Where a re-entry leaves the first attempt it archived: under the
    attempts directory, carried into the directory of the entry it closed,
    which is the first."""
    return story_coordinator.attempt_dir(
        story_coordinator.entry_dir(subject.run_dir, 1), 1)


def first_entry_of(stop: Stop, entries: list[dict]) -> int:
    return next(index for index, entry in enumerate(entries)
                if stop.artifact in entry.get("artifacts", []))


# --------------------------------------------------------------------------
# The record
# --------------------------------------------------------------------------


@pytest.mark.parametrize("stop", STOPS, ids=STOP_IDS)
def test_a_stop_because_a_check_could_not_run_records_the_check_and_its_stage(
    stop, make, seam,
):
    """Each check a stop can record, stopped because it could not run, leaves
    the check and the stage it belongs to on the saved state — and which of
    that stage's conditional artifacts the stage's turn wrote, which for the
    judging stage that wrote its guidance is the guidance. The fresh-clone
    run is made before the verifier's turn, so its stop comes before that
    agent is invoked: the stages invoked are the ones before it, and no turn
    of the verifier wrote anything.

    The control is the same run on a machine where the check could run: it
    completes and its state carries no record, so the record is the stop's
    doing rather than something every run writes.
    """
    subject, runner = stopped(make, stop, seam, guidance_on_pass=True)

    assert recorded(subject, story_coordinator.UNRUN_CHECK) == stop.check
    assert recorded(subject, story_coordinator.UNRUN_STAGE) == stop.stage
    assert subject.state()["current_stage"] == stop.stage
    written = recorded(subject, story_coordinator.UNRUN_CONDITIONAL_WRITTEN)
    if stop.stage == VERIFYING and not stop.before_the_turn:
        assert written == [conftest.RETRY_GUIDANCE]
    else:
        assert written == []
    assert runner.calls == turns_before_the_stop(stop)

    ran, _, code = control(make, stop, seam, guidance_on_pass=True)
    assert code == 0                                                 # control
    assert record_of(ran) == {}


def test_a_check_that_ran_and_failed_records_nothing(make, seam):
    """The fresh-clone run before the verifier's turn runs and fails, the red
    run is handed to the verifier, whose verdict passes over it, and the run
    is refused at the end of its workflow with the failure outstanding — a
    check that ran and failed, which writes no record.

    The control is the same check stopped because it could not run, which
    does record itself.
    """
    subject = make("failing")
    subject.provide(RUNNER, "exit 1")
    runner = runner_for(subject, CLEAN_CLONE_STOP)

    assert drive(subject, runner) == 2
    assert subject.state()["status"] == "escalated"
    assert runner.calls == STAGE_NAMES
    assert subject.state()["unshadowed_suite_failure"], \
        "the check was meant to run and fail"
    assert record_of(subject) == {}

    could_not, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="could-not")
    assert recorded(could_not, story_coordinator.UNRUN_CHECK) \
        == CLEAN_CLONE_STOP.check                                    # control


def test_a_stop_of_another_kind_records_nothing(make, seam):
    """A failing verdict that recommends no retry stops the run at the judging
    stage, after the fresh-clone run before its turn has passed, and records
    nothing.

    The control is a stop at the same stage because its output schema check
    could not run, which records itself.
    """
    subject = make("declined")
    runner = runner_for(subject, CLEAN_CLONE_STOP, [DECLINED])

    assert drive(subject, runner) == 2
    assert subject.state()["current_stage"] == VERIFYING
    assert record_of(subject) == {}

    could_not, _ = stopped(make, SCHEMA_STOP, seam, name="could-not")
    assert recorded(could_not, story_coordinator.UNRUN_STAGE) \
        == VERIFYING                                                 # control


# --------------------------------------------------------------------------
# The resume runs the check again, and nothing before it
# --------------------------------------------------------------------------


@pytest.mark.parametrize("stop", STOPS, ids=STOP_IDS)
def test_resuming_after_a_fix_to_the_environment_alone_runs_the_check_without_the_stages_agent(
    stop, make, seam, inspections,
):
    """Resumed with no `--stage`, nothing but the machine changed, each stop
    runs its check again and the run completes, with no agent invoked for a
    stage whose turn was taken before the stop — and, for a judging stage
    whose turn was taken, no inspection made. Only the stages after that turn
    are invoked: for the fresh-clone run, made before the verifier's turn,
    that is the verifier's turn, with the inspection that precedes it. The
    record is gone once the check has answered.

    The controls: the stopped run's recorder did see every stage whose turn
    the resume leaves out, so their absence from the resume's calls is the
    resume's doing; and a resume reaching the judging stage's turn does make
    its inspection, so the recorder that sees none after a stop following
    that turn is one that can see one.
    """
    subject, stopped_runner = stopped(make, stop, seam)
    assert stopped_runner.calls == turns_before_the_stop(stop)       # control
    inspected = list(inspections.made_for(subject))
    fix_the_environment(subject, stop, seam)

    resumed = runner_for(subject, stop)
    assert drive(subject, resumed) == 0

    assert [stage for stage in turns_before_the_stop(stop)
            if stage in resumed.calls] == []
    assert resumed.calls == turns_after_the_rerun(stop)
    made_on_resume = inspections.made_for(subject)[len(inspected):]
    if VERIFYING in turns_before_the_stop(stop):
        assert made_on_resume == []
    else:
        assert made_on_resume == [1]                                 # control
    assert subject.state()["status"] == "completed"
    assert record_of(subject) == {}


@pytest.mark.parametrize("stop", STOPS, ids=STOP_IDS)
def test_the_resumed_run_records_what_a_run_whose_check_ran_the_first_time_records(
    stop, make, seam, inspections,
):
    """The resumed run beside the same run on a machine where the check could
    run the first time.

    Up to the check, the stopped run recorded exactly what the control did.
    From the check on, the resume records exactly what the control did — the
    stage's completion once among it, where the stop came before it. Between
    the resume's own announcement and the check it records nothing any check
    or verdict writes, so no check before the recorded one was asked again:
    no revert check undid anything a second time and no verdict was recorded
    twice. The verification count, the verification iteration files, the
    retry records, the inspections made and the accounting of the verdict's
    findings are the control's, and both runs end completed.

    The control is the control run itself, and the equality is shown to bite
    where it can: the stopped run's history up to its stop does contain the
    check's entries or the stage's, so the prefix compared is not empty.
    """
    subject, _ = stopped(make, stop, seam)
    at_the_stop = subject.history()
    fix_the_environment(subject, stop, seam)
    assert drive(subject, runner_for(subject, stop)) == 0
    resume = subject.history()[len(at_the_stop):]

    ran, _, code = control(make, stop, seam)
    assert code == 0
    whole = ran.history()
    check = first_entry_of(stop, whole)
    assert check > 0

    assert [shape(e) for e in at_the_stop[:check]] \
        == [shape(e) for e in whole[:check]]
    rerun_check = first_entry_of(stop, resume)
    assert [shape(e) for e in resume[rerun_check:]] \
        == [shape(e) for e in whole[check:]]
    assert [e for e in resume[:rerun_check] if e.get("artifacts")] == []
    completions = [e for e in subject.history()
                   if e["event"] == STAGE_COMPLETED and e.get("stage") == WRITING]
    assert len(completions) == 1

    mine, theirs = subject.state(), ran.state()
    for field in ("status", "retry_count", "verification_iterations",
                  "resume_count", "unrun_check"):
        assert mine[field] == theirs[field], field
    assert subject.verification_files() == ran.verification_files()
    assert subject.retry_records() == ran.retry_records()
    assert inspections.made_for(subject) == inspections.made_for(ran)
    assert inspections.accounted_for(subject) == inspections.accounted_for(ran)


def test_the_revert_checks_copies_of_the_edits_it_undid_are_left_as_they_were(
    make, seam,
):
    """The revert check undid the first stage's governed edit and kept the
    stage's own version of it; then the suite census declared after it could
    not be taken. Resumed, the census is taken again and the revert check is
    not asked again, so the copy it kept still holds the stage's edit, its
    record is byte for byte what the stop left, and the tree still holds the
    restored file.

    The control is the stop itself: the copy holds the stage's edit and the
    tree the restored text, so asking the revert check again — which would
    find the file already restored and keep that instead — would change what
    is asserted unchanged.
    """
    subject, _ = stopped(make, CENSUS_STOP, seam)
    kept = subject.run_dir / DISCARDED / GOVERNED_FILE
    record = (subject.run_dir / REVERT_ARTIFACT).read_text(encoding="utf-8")
    assert kept.read_text(encoding="utf-8") == GOVERNED_EDIT         # control
    assert (subject.tree / GOVERNED_FILE).read_text(
        encoding="utf-8") == GOVERNED_AT_HEAD
    fix_the_environment(subject, CENSUS_STOP, seam)

    assert drive(subject, runner_for(subject, CENSUS_STOP)) == 0

    assert kept.read_text(encoding="utf-8") == GOVERNED_EDIT
    assert (subject.run_dir / REVERT_ARTIFACT).read_text(
        encoding="utf-8") == record


def test_a_check_run_again_that_fails_routes_the_retry_that_run_would_with_the_guidance_the_turn_wrote(
    make, seam,
):
    """Run again on the resume, the schema check runs and passes a verdict
    that failed. The run routes the retry the control routes: the same retry
    record, carrying the guidance the judging stage's turn wrote before the
    stop, the same guidance in force when the first stage is entered again,
    the same stages invoked after it, and the same end.

    The guidance is the stop's record of what the turn wrote rather than a
    snapshot the resume takes, which could only find that nothing was written
    since — so the guidance the retry carries is asserted present, not only
    equal.
    """
    stop, verdicts = SCHEMA_STOP, [FAILED, PASS]
    subject, _ = stopped(make, stop, seam, verdicts=verdicts)
    fix_the_environment(subject, stop, seam)
    resumed = runner_for(subject, stop, [PASS])
    assert drive(subject, resumed) == 0

    ran, theirs, code = control(make, stop, seam, verdicts=verdicts)
    assert code == 0

    records = subject.retry_records()
    assert records == ran.retry_records()
    assert len(records) == 1 and records[0]["guidance"] == GUIDANCE
    assert resumed.calls == theirs.calls[theirs.calls.index(VERIFYING) + 1:]
    assert resumed.states[0]["guidance_in_force"] \
        == theirs.states[len(theirs.calls) - len(resumed.calls)]["guidance_in_force"]
    assert resumed.states[0]["guidance_in_force"]
    assert subject.state()["status"] == ran.state()["status"] == "completed"
    assert subject.state()["retry_count"] == ran.state()["retry_count"]


def test_a_fresh_clone_run_made_again_that_fails_is_handed_to_the_verifier_whose_verdict_routes_the_retry(
    make, seam,
):
    """The fresh-clone run could not run before the verifier's first turn.
    Resumed once the verification runner is provided, the run is made and
    fails, and the red run is handed to the verifier: the re-run takes the
    verifier's turn on a state carrying the failure as outstanding and no
    retry spent, and what comes next is the stage that verifier's failing
    verdict routes to. The retry record, the stages invoked after the stop and
    the end are the control's — the same run on a machine whose fresh-clone
    run failed the first time.

    The retry the verifier's verdict routes is the control for the retry the
    coordinator does not route on the red run: the count that is zero on the
    state the verifier opens on is one at the end.
    """
    stop, verdicts = CLEAN_CLONE_STOP, [FAILED, PASS]
    subject, stopped_runner = stopped(make, stop, seam, verdicts=verdicts)
    fix_the_environment(subject, stop, seam, FAILS_ONCE)
    resumed = runner_for(subject, stop, verdicts)
    assert drive(subject, resumed) == 0

    ran, theirs, code = control(make, stop, seam, verdicts=verdicts,
                                body=FAILS_ONCE)
    assert code == 0

    opened_on = resumed.states[0]
    assert resumed.calls[0] == VERIFYING
    assert opened_on["unshadowed_suite_failure"]["exit_code"] != 0
    assert opened_on["retry_count"] == 0
    assert resumed.calls == theirs.calls[len(stopped_runner.calls):]
    assert resumed.calls[1] == WRITING
    records = subject.retry_records()
    assert records == ran.retry_records()
    assert len(records) == 1 and records[0]["guidance"] == GUIDANCE
    assert subject.state()["status"] == ran.state()["status"] == "completed"
    assert subject.state()["retry_count"] == ran.state()["retry_count"] == 1


@pytest.mark.parametrize("stop", STOPS, ids=STOP_IDS)
def test_a_check_that_still_cannot_run_stops_again_without_invoking_an_agent(
    stop, make, seam, inspections,
):
    """Resumed with the machine still lacking what the check needs, the run
    stops again at the same check after the same stage, with the record written
    again — and that resume invoked no agent and made no inspection.

    The controls are the stopped run's own recorders: the runner saw every
    turn taken before the stop, and where that includes the judging stage's
    the inspection recorder saw the inspection made before it. The
    fresh-clone run comes before the verifier's turn and its inspection, so
    its stop leaves the inspection recorder empty, as the resume does.
    """
    subject, stopped_runner = stopped(make, stop, seam)
    inspected = len(inspections.made_for(subject))
    assert stopped_runner.calls == turns_before_the_stop(stop)       # control
    assert inspected == (1 if VERIFYING in turns_before_the_stop(stop)
                         else 0)                                     # control

    resumed = runner_for(subject, stop)
    assert drive(subject, resumed) == 2

    assert resumed.calls == []
    assert len(inspections.made_for(subject)) == inspected
    state = subject.state()
    assert state["status"] == "escalated"
    assert state["current_stage"] == stop.stage
    assert recorded(subject, story_coordinator.UNRUN_CHECK) == stop.check
    assert recorded(subject, story_coordinator.UNRUN_STAGE) == stop.stage


@pytest.mark.parametrize("stop", [CENSUS_STOP, CLEAN_CLONE_STOP],
                         ids=[CENSUS_STOP.check, CLEAN_CLONE_STOP.check])
def test_a_run_stopped_twice_at_the_same_check_runs_it_again_once_the_environment_is_fixed(
    stop, make, seam,
):
    """The path a developer is most likely to take: resume before the machine
    is fixed, so the run stops a second time at the same check, then fix it
    and resume again with the story, the branch and the harness as they were.
    That resume runs the check again without any turn taken before the stop —
    only the stages after it are invoked, which after the fresh-clone run
    begins with the verifier's turn the check comes before — archives no
    attempt, opens no entry, leaves the retry count and the entry index where
    the stops left them, says it re-runs rather than re-enters, and completes
    carrying no record.

    The controls: the first stop's own recorder saw every turn taken before
    it, so their absence from the last resume's calls is that resume's doing;
    and the same run, stopped twice and resumed after the fix naming its
    stage — a re-entry — has that stage's agent invoked, its attempt archived
    into the entry it closed and its entry index moved, read by the same paths
    that find nothing for the re-run.
    """
    def stopped_twice(name: str) -> Subject:
        subject, first = stopped(make, stop, seam, name=name)
        assert first.calls == turns_before_the_stop(stop)            # control
        again = runner_for(subject, stop)
        assert drive(subject, again) == 2
        assert again.calls == []
        assert subject.state()["current_stage"] == stop.stage
        assert recorded(subject, story_coordinator.UNRUN_CHECK) == stop.check
        fix_the_environment(subject, stop, seam)
        return subject

    subject = stopped_twice("twice")
    before = subject.state()
    resumed = runner_for(subject, stop)
    assert drive(subject, resumed) == 0

    assert resumed.calls == turns_after_the_rerun(stop)
    after = subject.state()
    for field in ("retry_count", "resume_count"):
        assert after[field] == before[field], field
    assert not story_coordinator.attempt_dir(subject.run_dir, 1).exists()
    assert not story_coordinator.entry_dir(subject.run_dir, 1).exists()
    assert after["status"] == "completed"
    assert record_of(subject) == {}
    line = resumed_lines(subject)[-1]
    assert story_coordinator.unrun_check_words(stop.check) in line
    assert f"re-entering {stop.stage}" not in line

    reentered = stopped_twice("reentered")
    named = runner_for(reentered, stop)
    assert drive(reentered, named, start_stage=stop.stage) == 0
    assert named.calls[0] == stop.stage                              # control
    assert archived_into_the_entry(reentered).is_dir()
    assert reentered.state()["resume_count"] == before["resume_count"] + 1


def test_the_rerun_continues_the_entry_it_stopped_in(make, seam):
    """The re-run is the same attempt of the same entry. When the census after
    the first stage is taken again and the judging stage is entered, the
    state it opens on carries the retry count, verification count, entry index
    and spending allowance the stop left; so does the state the verifier's
    turn opens on after a re-run of the fresh-clone check before it, and the
    run ends on the retry count and entry index the stop left. No attempt is
    archived and no entry is opened. The first stage's completion is recorded
    once, with no duration and no operation — no observation of the stage's
    time — and the resume writes no start line for it.

    The controls: the stopped run's own start line for the stage, which the
    same reading finds before the stop; the same run whose check ran the first
    time, whose first stage's completion does carry a duration and an
    operation; and the same clean-clone stop resumed naming its stage, a
    re-entry, whose archived attempt and opened entry the same two paths find.
    """
    subject, _ = stopped(make, CENSUS_STOP, seam)
    at_the_stop = subject.state()
    stop_length = len(subject.history())
    fix_the_environment(subject, CENSUS_STOP, seam)
    resumed = runner_for(subject, CENSUS_STOP)
    assert drive(subject, resumed) == 0

    opened_on = resumed.states[0]
    for field in ("retry_count", "verification_iterations", "resume_count",
                  "entry_cost_usd"):
        assert opened_on[field] == at_the_stop[field], field
    assert at_the_stop["entry_cost_usd"] == COST
    assert not story_coordinator.attempt_dir(subject.run_dir, 1).exists()
    assert not story_coordinator.entry_dir(subject.run_dir, 1).exists()
    def starts_of_the_stage(entries: list[dict]) -> list[dict]:
        return [e for e in entries
                if e["event"] == STAGE_STARTED and e.get("stage") == WRITING]

    history = subject.history()
    assert starts_of_the_stage(history[stop_length:]) == []
    assert len(starts_of_the_stage(history[:stop_length])) == 1      # control
    completion = next(e for e in subject.history()
                      if e["event"] == STAGE_COMPLETED and e.get("stage") == WRITING)
    assert "duration_seconds" not in completion
    assert "operation" not in completion

    ran, _, _ = control(make, CENSUS_STOP, seam)
    timed = next(e for e in ran.history()
                 if e["event"] == STAGE_COMPLETED and e.get("stage") == WRITING)
    assert "duration_seconds" in timed and timed["operation"] == WRITING  # control

    judged, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="judged")
    before = judged.state()
    fix_the_environment(judged, CLEAN_CLONE_STOP, seam)
    judging = runner_for(judged, CLEAN_CLONE_STOP)
    assert drive(judged, judging) == 0
    assert judging.calls == [VERIFYING]
    for field in ("retry_count", "verification_iterations", "resume_count",
                  "entry_cost_usd"):
        assert judging.states[0][field] == before[field], field
    after = judged.state()
    for field in ("retry_count", "resume_count"):
        assert after[field] == before[field], field
    assert not story_coordinator.attempt_dir(judged.run_dir, 1).exists()
    assert not story_coordinator.entry_dir(judged.run_dir, 1).exists()

    reentered, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="reentered")
    fix_the_environment(reentered, CLEAN_CLONE_STOP, seam)
    assert drive(reentered, runner_for(reentered, CLEAN_CLONE_STOP),
                 start_stage=VERIFYING) == 0
    assert story_coordinator.entry_dir(reentered.run_dir, 1).is_dir()  # control
    assert story_coordinator.attempt_dir(
        story_coordinator.entry_dir(reentered.run_dir, 1), 1).is_dir()


# --------------------------------------------------------------------------
# A target configuring no test command leaves the record a resume re-runs
# --------------------------------------------------------------------------


def without_a_test_command(subject: Subject) -> None:
    """The subject's configuration with its test command taken out,
    committed where the run reads it."""
    config = subject.root / ".harness" / "config.yaml"
    kept = [line for line in config.read_text(encoding="utf-8").splitlines()
            if not line.startswith("test_command:")]
    write(config, "\n".join(kept) + "\n")
    conftest.commit_setup(subject.root, "a target configuring no test command")
    assert not harness_config.load_config(subject.root).get("test_command")


def suite_command(machine: Path) -> str:
    """The suite command a target here is configured with, as its YAML line
    writes it: the fake suite on `machine`, asked for every test, joined by the
    running system's rules, which the harness splits it back by."""
    return conftest.yaml_command(command_words.join(
        [str(conftest.shell_program(machine / SUITE)), "--all"]))


def with_the_test_command(subject: Subject) -> None:
    """The test command configured again, committed, as a developer fixes the
    setting the stop named."""
    config = subject.root / ".harness" / "config.yaml"
    write(config, config.read_text(encoding="utf-8")
          + f"test_command: {suite_command(subject.machine)}\n")
    conftest.commit_setup(subject.root, "configure the test command")


def test_a_target_configuring_no_test_command_stops_before_the_verifier_leaving_the_record_a_resume_re_runs(
    make,
):
    """A target whose configuration names no test command reaches the
    fresh-clone run before the verifier's turn and is stopped there as a check
    that could not run: the reason names the missing setting, the verifier is
    never invoked, and the state records the clean-clone check on the
    verifier. Once the setting is configured, a resume with no `--stage`
    re-runs from that record — the check runs, then the verifier's turn is
    taken, and the run completes with no stage before it invoked again.

    The control for the verifier never being invoked is the resume, whose
    recorder sees it.
    """
    subject = make("no-test-command")
    without_a_test_command(subject)
    stopped_runner = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, stopped_runner) == 2

    _, missing = story_coordinator.configured_test_command({})
    assert missing
    assert missing in story_coordinator.escalation_reason(subject.run_dir)
    assert stopped_runner.calls == turns_before_the_stop(CLEAN_CLONE_STOP)
    assert recorded(subject, story_coordinator.UNRUN_CHECK) \
        == story_coordinator.UNRUN_CLEAN_CLONE
    assert recorded(subject, story_coordinator.UNRUN_STAGE) \
        == story_coordinator.VERIFYING_STAGE

    with_the_test_command(subject)
    resumed = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, resumed) == 0
    assert resumed.calls == turns_after_the_rerun(CLEAN_CLONE_STOP)  # control
    assert subject.state()["resume_count"] == 0
    assert record_of(subject) == {}


# --------------------------------------------------------------------------
# A stop the earlier ordering recorded resumes without refusal or error
# --------------------------------------------------------------------------


#: The fields of the state file a harness before story-286 never wrote.
WRITTEN_SINCE = ("verification_run", "passing_runs", "routed_category",
                 "routed_stage")
assert set(WRITTEN_SINCE) <= {
    field.name for field in dataclasses.fields(story_coordinator.RunState)}

#: What the earlier harness recorded for a stop at the suite run a stage
#: declared in the working tree: the operation's own name, which the history
#: still reads and the checks a resume re-runs no longer carry.
RETIRED_CHECK = story_coordinator.SUITE_RUN_OPERATION
assert RETIRED_CHECK not in story_coordinator.UNRUN_CHECKS


def as_the_earlier_harness_wrote_it(state: dict, **fields) -> None:
    """`state` without the fields the earlier harness never wrote, with
    `fields` set to what it recorded instead."""
    for name in WRITTEN_SINCE:
        state.pop(name, None)
    state.update(fields)


def test_a_stop_the_earlier_harness_recorded_at_a_working_tree_suite_run_re_enters_the_stage_it_stopped_at(
    make, seam,
):
    """A state file the earlier harness wrote when the suite run declared on
    the first stage could not run: the record names that run's check and the
    first stage, and the fields written since are absent. Resumed with no
    `--stage` and nothing else changed, it is neither refused nor an error:
    it re-enters the stage it stopped at — its agent invoked, the attempt
    archived, an entry opened — the resumed line saying the harness no longer
    runs that check, and completes carrying no record.

    The control is the same state file with the record taken off, which the
    nothing-has-changed guard refuses, invoking nothing: the record is what
    keeps the resume from the guard.
    """
    def stopped_at_the_retired_check(name: str) -> Subject:
        subject, _ = stopped(make, CENSUS_STOP, seam, name=name)
        fix_the_environment(subject, CENSUS_STOP, seam)
        subject.rewrite_state(lambda state: as_the_earlier_harness_wrote_it(
            state, unrun_check={
                story_coordinator.UNRUN_CHECK: RETIRED_CHECK,
                story_coordinator.UNRUN_STAGE: WRITING,
                story_coordinator.UNRUN_CONDITIONAL_WRITTEN: []}))
        return subject

    subject = stopped_at_the_retired_check("retired")
    decided = decision_of(subject)
    assert decided.rerun is False
    words = story_coordinator.unrun_check_words(RETIRED_CHECK)
    assert f"the harness no longer runs {words}" in decided.note

    resumed = runner_for(subject, CENSUS_STOP)
    assert drive(subject, resumed) == 0
    assert resumed.calls == STAGE_NAMES
    assert archived_into_the_entry(subject).is_dir()
    assert subject.state()["resume_count"] == 1
    assert subject.state()["status"] == "completed"
    assert record_of(subject) == {}
    line = resumed_lines(subject)[-1]
    assert f"re-entering {WRITING}" in line
    assert f"the harness no longer runs {words}" in line

    refused = stopped_at_the_retired_check("refused")
    refused.rewrite_state(lambda state: state.pop("unrun_check"))
    guarded = runner_for(refused, CENSUS_STOP)
    assert drive(refused, guarded) == 1                              # control
    assert guarded.calls == []


def test_a_stop_the_earlier_harness_recorded_at_a_fresh_clone_check_after_a_verdict_runs_the_check_then_takes_a_verifier_turn(
    make, seam,
):
    """A state file the earlier harness wrote when the fresh-clone check after
    a passing verdict could not run: the verifier's turn taken, its verdict
    archived and counted, the record naming the clean-clone check on the
    verifier, and the fields written since absent. Resumed with no `--stage`
    and nothing else changed, it is neither refused nor an error: it re-runs,
    making the fresh-clone run and then taking a fresh verifier turn — the
    order events.log records after the resumed line — with no stage before it
    invoked, no attempt archived and no entry opened, and the new verdict
    counted as a verification of its own.

    The control for no earlier stage invoked is the stopped run's recorder,
    which saw it.
    """
    subject, stopped_runner = stopped(make, CLEAN_CLONE_STOP, seam)
    assert WRITING in stopped_runner.calls                           # control
    verdict = conftest.answering_guidance(PASS, subject.run_dir)
    write_json(subject.run_dir / conftest.VERIFICATION_RESULT, verdict)
    write_json(subject.run_dir / "verification" / "iteration-1.json", verdict)
    subject.rewrite_state(lambda state: as_the_earlier_harness_wrote_it(
        state, verification_iterations=1))
    at_the_stop = len(subject.history())
    fix_the_environment(subject, CLEAN_CLONE_STOP, seam)

    resumed = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, resumed) == 0
    assert resumed.calls == [VERIFYING]
    order = [(entry["event"], entry.get("stage"))
             for entry in subject.history()[at_the_stop:]
             if entry["event"] in (RESUMED, STAGE_STARTED, "suite-rerun-started",
                                   "clean-clone-passed", "verification-passed")]
    assert order == [
        (RESUMED, VERIFYING),
        ("suite-rerun-started", VERIFYING), ("clean-clone-passed", VERIFYING),
        (STAGE_STARTED, VERIFYING), ("verification-passed", VERIFYING),
    ]
    assert not story_coordinator.attempt_dir(subject.run_dir, 1).exists()
    assert not story_coordinator.entry_dir(subject.run_dir, 1).exists()
    state = subject.state()
    assert state["status"] == "completed"
    assert state["verification_iterations"] == 2
    assert state["resume_count"] == 0
    assert record_of(subject) == {}


# --------------------------------------------------------------------------
# Anything else re-enters the stage, as a resume always has
# --------------------------------------------------------------------------


def amend_the_story(subject: Subject, _harness: Path) -> Path:
    write(subject.root / ".harness" / "stories" / f"{STORY_ID}.yaml",
          conftest.with_one_more_constraint(
              conftest.STORY, "  - and keep the sample behavior working\n"))
    conftest.commit_setup(subject.root, "the developer amended the story")
    return subject.harness


def commit_on_the_branch(subject: Subject, _harness: Path) -> Path:
    write(subject.tree / APP, "print('a fix by hand')\n")
    git(subject.tree, "add", "-A")
    git(subject.tree, "commit", "-q", "-m", "a developer's fix")
    return subject.harness


def amend_the_holding_commit(subject: Subject, _harness: Path) -> Path:
    write(subject.tree / APP, "print('a fix amended in')\n")
    git(subject.tree, "add", "-A")
    git(subject.tree, "commit", "-q", "--amend", "--no-edit")
    return subject.harness


def reset_and_commit_again(subject: Subject, _harness: Path) -> Path:
    message = git(subject.tree, "log", "-1", "--format=%B")
    git(subject.tree, "reset", "-q", "--soft", "HEAD~1")
    write(subject.tree / APP, "print('a fix recommitted')\n")
    git(subject.tree, "add", "-A")
    git(subject.tree, "commit", "-q", "--allow-empty", "-m", message)
    return subject.harness


def lose_the_history_of_moves(subject: Subject, _harness: Path) -> Path:
    """Delete the branch's history of moves, where the repository keeps it, so
    whether the branch moved cannot be established."""
    branch = subject.state()["branch"]
    common = Path(git(subject.tree, "rev-parse", "--git-common-dir").strip())
    if not common.is_absolute():
        common = subject.tree / common
    (common / "logs" / "refs" / "heads" / branch).unlink()
    return subject.harness


def stop_declaring_the_check(subject: Subject, harness: Path) -> Path:
    return materialize(WITHOUT_THE_CLEAN_CLONE,
                       harness.parent / "harness-without-the-check")


NAME_A_STAGE = "name a stage"

REENTRIES = {
    "the story amended": (amend_the_story, "story artifact"),
    "a commit on the branch": (commit_on_the_branch, None),
    "the holding commit amended": (amend_the_holding_commit, None),
    "the holding commit reset and committed again": (reset_and_commit_again, None),
    "the history of moves unreadable": (lose_the_history_of_moves, None),
    "the check no longer declared": (stop_declaring_the_check, None),
    NAME_A_STAGE: (None, None),
}


def fresh_clone_runs_before_the_reentered_turn(subject: Subject) -> list[dict]:
    """The fresh-clone runs announced under the judging stage between the
    latest resumed line and the next start line of the judging stage — the
    turn the re-entry takes.

    Both ends of that window are asserted present, so an empty list is a
    window that was read and held no announcement, never a window that was
    not found.
    """
    history = subject.history()
    resumes = [index for index, entry in enumerate(history)
               if entry["event"] == RESUMED]
    assert resumes, "the run wrote no resumed line"
    after = resumes[-1] + 1
    starts = [index for index, entry in enumerate(history[after:], after)
              if entry["event"] == STAGE_STARTED
              and entry.get("stage") == VERIFYING]
    assert starts, f"{VERIFYING} took no turn after the resume"
    return [entry for entry in history[after:starts[0]]
            if entry["event"] == SUITE_STARTED
            and entry.get("stage") == VERIFYING
            and CLEAN_CLONE_STOP.artifact in entry.get("artifacts", [])]


@pytest.mark.parametrize("change", list(REENTRIES))
def test_a_resume_whose_story_or_branch_changed_or_that_names_a_stage_reenters(
    change, make, seam, harness,
):
    """A stop whose clean-clone check could not run, resumed after the machine
    is fixed and one more thing: the story changed, the branch moved — a new
    commit, the holding commit amended, the holding commit reset and committed
    again — the branch's history of moves made unreadable, the loaded workflow
    no longer declaring the check, or `--stage` named with nothing else
    changed. Each re-enters the stage as a resume does today: its agent is
    invoked, the attempt is archived, a new entry is opened, the retry count
    and the spending allowance are restored, and the run carries no record
    afterwards — it is gone before the agent is invoked. The resumed line says
    it re-enters and names what sent it there.

    The stop came before the verifier's turn, so the resumed line is also held
    to what the re-entry then does, read off events.log. Where the loaded
    workflow still declares the check, the line says the re-entry runs the
    check before the verifier's turn and not that it does not re-run it, and
    exactly one fresh-clone run is announced between the resumed line and the
    re-entered verifier's start. Where the workflow no longer declares it, the
    line says the re-entry does not re-run the check and not that it runs it,
    and no fresh-clone run is announced in that window.

    The control for every absence of that pair is the other group: the same
    reading of the line and of the same window finds, in the other group's
    cases, the phrase or the announcement this one finds absent. The control
    for the re-entry as a whole is the re-run, asserted above, which invokes
    no agent, archives nothing and opens no entry.
    """
    subject, _ = stopped(make, CLEAN_CLONE_STOP, seam)
    fix_the_environment(subject, CLEAN_CLONE_STOP, seam)
    change_it, named = REENTRIES[change]
    kwargs = {"start_stage": VERIFYING} if change == NAME_A_STAGE else {}
    used = change_it(subject, harness) if change_it else harness

    resumed = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, resumed, harness=used, **kwargs) == 0

    assert resumed.calls[0] == VERIFYING
    assert archived_into_the_entry(subject).is_dir()
    opened_on = resumed.states[0]
    assert opened_on["resume_count"] == 1
    assert opened_on["retry_count"] == 0
    assert opened_on["entry_cost_usd"] == 0
    assert opened_on["unrun_check"] == {}
    assert record_of(subject) == {}

    line = resumed_lines(subject)[-1]
    words = story_coordinator.unrun_check_words(CLEAN_CLONE_STOP.check)
    base = f"resumed at stage {VERIFYING} under workflow {WORKFLOW['name']}"
    assert line.startswith(base) and line != base
    assert f"re-entering {VERIFYING}" in line
    assert words in line
    if change == NAME_A_STAGE:
        assert f"--stage {VERIFYING}" in line
    elif named:
        assert named in line
    elif change_it is not stop_declaring_the_check:
        assert subject.state()["branch"] in line

    runs_the_check = f"and that re-entry runs {words} before {VERIFYING}'s turn"
    does_not_rerun = f"rather than re-running {words}"
    announced = fresh_clone_runs_before_the_reentered_turn(subject)
    if change_it is stop_declaring_the_check:
        assert does_not_rerun in line            # control for the other group
        assert f"runs {words} before" not in line
        assert announced == []
    else:
        assert runs_the_check in line            # control for the check undeclared
        assert does_not_rerun not in line
        assert len(announced) == 1


# --------------------------------------------------------------------------
# What the resume says
# --------------------------------------------------------------------------


#: How a re-run's resumed line says the stage's agent is not invoked: true of
#: a check run after its stage's turn, and false of the fresh-clone run, which
#: comes before the verifier's turn and whose re-run takes that turn.
NOT_INVOKED = "without invoking"


def test_the_resumed_line_says_which_resume_it_is_and_a_run_without_the_record_says_what_it_always_said(
    make, seam,
):
    """A re-run's line names the check it runs again, says it does not
    re-enter the stage, and gives as its reason that the story and the branch
    are as the run left them; a re-entry's line, asserted with each re-entry,
    says it re-enters and names what sent it there. A run carrying no record
    resumes with exactly the line a resume wrote before: the stage and the
    workflow and nothing after them.

    The fresh-clone run comes before the verifier's turn, so its re-run's line
    says the check runs again and the verifier's turn is then taken, and has
    no phrase saying the verifier's agent is not invoked. That absence is read
    beside a re-run of the suite census, a check after the writing stage's
    turn, whose line does say its stage's agent is not invoked and names that
    stage's work — so the phrase looked for is one a resumed line carries.

    The re-run's line and the plain resume's are each other's control: the
    same base, one with the note and one without.
    """
    subject, _ = stopped(make, CLEAN_CLONE_STOP, seam)
    fix_the_environment(subject, CLEAN_CLONE_STOP, seam)
    assert drive(subject, runner_for(subject, CLEAN_CLONE_STOP)) == 0
    base = f"resumed at stage {VERIFYING} under workflow {WORKFLOW['name']}"
    [rerun] = resumed_lines(subject)
    assert rerun.startswith(base) and rerun != base
    assert story_coordinator.unrun_check_words(CLEAN_CLONE_STOP.check) in rerun
    assert f"then taking {VERIFYING}'s turn" in rerun
    assert NOT_INVOKED not in rerun
    assert f"{VERIFYING}'s work" not in rerun
    assert f"re-entering {VERIFYING}" not in rerun
    assert "as the run left them" in rerun

    after, _ = stopped(make, CENSUS_STOP, seam, name="after-a-turn")
    fix_the_environment(after, CENSUS_STOP, seam)
    assert drive(after, runner_for(after, CENSUS_STOP)) == 0
    [census] = resumed_lines(after)
    assert story_coordinator.unrun_check_words(CENSUS_STOP.check) in census
    assert NOT_INVOKED in census                                     # control
    assert f"{CENSUS_STOP.stage}'s work" in census                   # control
    assert f"then taking {CENSUS_STOP.stage}'s turn" not in census
    assert "as the run left them" in census

    plain = make("plain")
    assert drive(plain, runner_for(plain, CLEAN_CLONE_STOP, [DECLINED])) == 2
    assert record_of(plain) == {}
    commit_on_the_branch(plain, plain.harness)
    assert drive(plain, runner_for(plain, CLEAN_CLONE_STOP)) == 0
    assert resumed_lines(plain) == [base]


# --------------------------------------------------------------------------
# The nothing-has-changed guard
# --------------------------------------------------------------------------


def rewrite_the_reason(subject: Subject, reason: str) -> None:
    """Replace the sentence the escalation summary recorded under its Reason
    with `reason`, and show the coordinator's own reader returns it."""
    run_dir = subject.run_dir
    path = run_dir / "escalation-summary.md"
    before = story_coordinator.escalation_reason(run_dir)
    assert before and before != reason
    path.write_text(path.read_text(encoding="utf-8").replace(
        f"## Reason\n{before}", f"## Reason\n{reason}", 1), encoding="utf-8")
    assert story_coordinator.escalation_reason(run_dir) == reason


def test_the_exemption_is_the_record_and_a_state_file_without_one_resumes_as_before(
    make, seam,
):
    """Nothing the guard can see has changed — only the machine. A run
    carrying the record is not refused, though its Reason is rewritten to a
    sentence another stop writes, so the exemption is not read off the reason:
    it runs the check again and completes, invoking only the verifier whose
    turn the check comes before.

    The control is the same stop with the record taken off its state file and
    its reason left as the stop wrote it — a state file written before the
    record existed. It loads, carrying no record, and resumes exactly as such a
    run always did: refused as unchanged, invoking nothing; and once a commit
    lands on the branch, re-entered at the stage.
    """
    exempt, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="exempt")
    rewrite_the_reason(exempt, "verification failed and the verifier did not "
                               "recommend a retry")
    fix_the_environment(exempt, CLEAN_CLONE_STOP, seam)
    rerun = runner_for(exempt, CLEAN_CLONE_STOP)
    assert drive(exempt, rerun) == 0
    assert rerun.calls == turns_after_the_rerun(CLEAN_CLONE_STOP)

    old, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="old")
    old.rewrite_state(lambda state: state.pop("unrun_check"))
    assert story_coordinator.load_state(old.run_dir).unrun_check == {}
    fix_the_environment(old, CLEAN_CLONE_STOP, seam)
    refused = runner_for(old, CLEAN_CLONE_STOP)
    assert drive(old, refused) == 1                                  # control
    assert refused.calls == []
    assert old.state()["status"] == "escalated"

    commit_on_the_branch(old, old.harness)
    reentered = runner_for(old, CLEAN_CLONE_STOP)
    assert drive(old, reentered) == 0
    assert reentered.calls[0] == VERIFYING
    assert old.state()["resume_count"] == 1


#: The two clauses that keep a run carrying the record from the guard, as they
#: stand in today's source: the first pass skips its decisions for a re-run,
#: and the guard's call site exempts any run carrying the record. Deleting
#: both puts every resume of such a run to the guard again.
RERUN_SKIPS_THE_FIRST_PASS = (
    '    if state and state.status != "paused" and not rerunning_checks:\n',
    '    if state and state.status != "paused":\n',
)
CALL_SITE_EXEMPTION = ("            and not state.unrun_check\n", "")


def test_restoring_the_guards_refusal_refuses_the_resume_after_an_environment_only_fix(
    make, seam, tmp_path,
):
    """The exemption carries the behaviour: with both clauses removed, the
    resume after a fix to the machine alone is refused as unchanged and invokes
    nothing. Today's coordinator, resuming the same stopped run, runs the check
    again and completes — which is the control.
    """
    subject, _ = stopped(make, CLEAN_CLONE_STOP, seam)
    fix_the_environment(subject, CLEAN_CLONE_STOP, seam)
    guarded = conftest.load_mutant(
        COORDINATOR_PATH, [RERUN_SKIPS_THE_FIRST_PASS, CALL_SITE_EXEMPTION],
        name="coordinator_guarding_a_rerun", tmp_path=tmp_path)

    refused = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, refused, module=guarded) == 1
    assert refused.calls == []
    assert subject.state()["status"] == "escalated"

    rerun = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, rerun) == 0                                # control
    assert rerun.calls == turns_after_the_rerun(CLEAN_CLONE_STOP)


# --------------------------------------------------------------------------
# The branch comparison sees an amended or recommitted holding commit
# --------------------------------------------------------------------------


#: The leg of the shared branch comparison that reads the branch's history of
#: moves, switched off: what is left asks only whether the tip's parent is the
#: escalation commit and the tree is clean, which is the comparison the guard
#: made before story-250.
PARENT_ONLY = ("    if not (\n        newest == tip\n",
               "    if False and not (\n        newest == tip\n")


def guard_of(subject: Subject, module=story_coordinator) -> list[str]:
    config = harness_config.load_config(subject.root)
    story_text = (subject.root / ".harness" / "stories"
                  / f"{STORY_ID}.yaml").read_text(encoding="utf-8")
    return module.unchanged_since_escalation(
        module.load_state(subject.run_dir), story_text, subject.tree,
        subject.harness, config)


def decision_of(subject: Subject, module=story_coordinator):
    config = harness_config.load_config(subject.root)
    story_text = (subject.root / ".harness" / "stories"
                  / f"{STORY_ID}.yaml").read_text(encoding="utf-8")
    return module.decide_unrun_check_resume(
        module.load_state(subject.run_dir), story_text, subject.tree,
        WORKFLOW["stages"], None, config)


@pytest.mark.parametrize("change", [amend_the_holding_commit,
                                    reset_and_commit_again],
                         ids=["amended", "reset and committed again"])
def test_a_run_without_the_record_counts_an_amended_or_recommitted_holding_commit_as_a_change(
    change, make, tmp_path,
):
    """A stop of another kind carries no record, so its resume is put to the
    guard exactly as before: with nothing changed, the guard finds its three
    pieces of evidence and refuses. A holding commit amended, or reset and
    committed again, keeps the tip's parent — and now counts as a change, so
    the guard finds nothing to refuse on and the resume re-enters the stage.

    The control is the parent-only comparison restored in a mutant, which takes
    the same branch for the one the stop left and refuses.
    """
    subject = make("declined")
    assert drive(subject, runner_for(subject, CLEAN_CLONE_STOP, [DECLINED])) == 2
    assert record_of(subject) == {}
    assert len(guard_of(subject)) == 3

    change(subject, subject.harness)
    parent_only = conftest.load_mutant(COORDINATOR_PATH, [PARENT_ONLY],
                                       name="coordinator_parent_only",
                                       tmp_path=tmp_path)
    assert guard_of(subject) == []
    assert len(guard_of(subject, parent_only)) == 3                  # control

    resumed = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, resumed) == 0
    assert resumed.calls[0] == VERIFYING


def test_restoring_the_parent_only_comparison_would_rerun_on_an_amended_holding_commit(
    make, seam, tmp_path,
):
    """The decision to re-run reads the same comparison as the guard. With the
    stop left as it was it re-runs; with the holding commit amended it does not,
    and says why. A mutant restoring the parent-only comparison would re-run
    the check on code no check had seen — the control that shows the amended
    tip is what the comparison now sees.
    """
    subject, _ = stopped(make, CLEAN_CLONE_STOP, seam)
    assert decision_of(subject).rerun is True
    amend_the_holding_commit(subject, subject.harness)

    decided = decision_of(subject)
    assert decided.rerun is False
    assert subject.state()["branch"] in decided.note
    parent_only = conftest.load_mutant(COORDINATOR_PATH, [PARENT_ONLY],
                                       name="coordinator_parent_only_decision",
                                       tmp_path=tmp_path)
    assert decision_of(subject, parent_only).rerun is True           # control


# --------------------------------------------------------------------------
# A crash during the re-run
# --------------------------------------------------------------------------


class ProcessDied(RuntimeError):
    """Stands in for the coordinator's process ending mid-run."""


def dies(*args, **kwargs):
    raise ProcessDied("the process ended here")


def crash_during_the_rerun(subject: Subject, seam: Seam, monkeypatch,
                           where: str) -> Runner:
    """Fix the machine and resume `subject` with the coordinator's process
    ending at `where`, the name of a function the re-run calls; then put the
    function back."""
    fix_the_environment(subject, CLEAN_CLONE_STOP, seam)
    function = getattr(story_coordinator, where)
    monkeypatch.setattr(story_coordinator, where, dies)
    crashed = runner_for(subject, CLEAN_CLONE_STOP)
    with pytest.raises(ProcessDied):
        drive(subject, crashed)
    monkeypatch.setattr(story_coordinator, where, function)
    return crashed


def test_a_crash_during_the_rerun_resumes_as_a_rerun_until_the_check_has_answered(
    make, seam, monkeypatch,
):
    """The process ends while the clean-clone check is being run again, before
    the verifier's turn it comes before. The saved state is running and still
    carries the record, so the next resume runs the check again, invoking no
    agent before the verifier's, archiving nothing and opening no entry, and
    the run completes.

    The process ends instead just after the check, run again, has answered —
    in the coordinator's report that it passed. The saved state carries no
    record by then, so the next resume is a crashed run's resume as it always
    was: the stage is re-entered, its agent invoked, the attempt archived and a
    new entry opened. Each half is the other's control: the same crash, either
    side of the check's answer, saved with and without the record.
    """
    early, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="early")
    crashed = crash_during_the_rerun(early, seam, monkeypatch,
                                     "clean_clone_check")
    assert crashed.calls == []
    assert early.state()["status"] == "running"
    assert recorded(early, story_coordinator.UNRUN_CHECK) \
        == CLEAN_CLONE_STOP.check

    again = runner_for(early, CLEAN_CLONE_STOP)
    assert drive(early, again) == 0
    assert again.calls == turns_after_the_rerun(CLEAN_CLONE_STOP)
    assert not story_coordinator.attempt_dir(early.run_dir, 1).exists()
    assert not story_coordinator.entry_dir(early.run_dir, 1).exists()
    assert early.state()["resume_count"] == 0

    late, _ = stopped(make, CLEAN_CLONE_STOP, seam, name="late")
    crash_during_the_rerun(late, seam, monkeypatch, "_clean_clone_passed")
    assert late.state()["status"] == "running"
    assert record_of(late) == {}

    resumed = runner_for(late, CLEAN_CLONE_STOP)
    assert drive(late, resumed) == 0
    assert resumed.calls[0] == VERIFYING
    assert archived_into_the_entry(late).is_dir()
    assert late.state()["resume_count"] == 1


# --------------------------------------------------------------------------
# A recorded check with nothing to decide leaves no record behind it
# --------------------------------------------------------------------------


def nothing_to_decide(**first_stage) -> dict:
    """The run's definition under its own name, its first stage still
    declaring the revert check, derived from it by the one change named."""
    return conftest.build_workflow(
        writing_stage(**first_stage), judging_stage(),
        name=WORKFLOW["name"])


#: The two definitions under which a resumed revert check has nothing to
#: decide, though the loaded workflow still declares it on the stage the stop
#: recorded, so the resume re-runs. Under the first, the stage's edit is not
#: under the directory the stage is governed in, so no edit is put to the
#: check, and the stage declares nothing after it; under the second, the stage
#: declares no record of its changes, so the check is never reached, and the
#: census after it is still declared.
NOTHING_TO_DECIDE = {
    "its edit no longer governed": nothing_to_decide(
        governed="elsewhere/", later_checks=False),
    "no record of its changes": nothing_to_decide(records_its_changes=False),
}


def checks_after_the_revert_check(workflow: dict) -> list[str]:
    """What the first stage declares after its revert check, by the artifact
    each check's own history entry names."""
    first = workflow["stages"][0]
    return [first[key]["result"] for key in ("suite_census",) if key in first]


#: The removals a re-run makes where its recorded check gives no answer of its
#: own, taken out together: at the revert check's position when no edit is
#: governed, after that position for a stage declaring no record of its
#: changes — whose skip, with it gone, is never released, as before
#: story-250's retry — and at the head of the loop, when the re-run's first
#: iteration ends without the check answering. `load_mutant` fails if an
#: anchor has moved, so the control cannot quietly become one that changes
#: nothing.
WITHOUT_THE_REMOVALS = [
    ("            if rerun is not None:\n"
     "                clear_unrun_check(run_dir, state)\n"
     "            rerun, skip_to, rerun_conditional = None, None, None\n",
     "            rerun, skip_to, rerun_conditional = None, None, None\n"),
    ("            if rerun is not None and skip_to is None and not edits.paths:\n"
     "                rerun = clear_unrun_check(run_dir, state)\n",
     ""),
    ("        if skip_to == UNRUN_REVERT_CHECK:\n"
     "            skip_to = None\n"
     "            if rerun is not None:\n"
     "                rerun = clear_unrun_check(run_dir, state)\n",
     ""),
]


@pytest.mark.parametrize("variant", list(NOTHING_TO_DECIDE))
def test_a_rerun_whose_check_has_nothing_to_decide_leaves_no_record_for_the_stages_after_it(
    variant, make, seam, harness, tmp_path,
):
    """A stop whose revert check could not run, resumed after the machine is
    fixed under a definition that still declares the check on that stage but
    leaves it nothing to decide. The resume re-runs — the stage's agent is not
    invoked, only the judging stage's is — and the check's having nothing to
    decide is its answer: the state the judging stage's agent opens on carries
    no record, the checks the stage declares after the revert check still run,
    and the run completes carrying no record.

    The control is a coordinator with the removals that answer for such a
    check taken out. Resuming the same stop under it, the judging stage's agent
    opens on the record — a later agent invoked while the record of a check
    the run has gone past is still on the state — the checks after the revert
    check do not run, and the run ends still carrying it.
    """
    workflow = NOTHING_TO_DECIDE[variant]
    loaded = materialize(workflow, harness.parent / "harness-with-nothing-to-decide")
    later = checks_after_the_revert_check(workflow)

    def resumed_after_the_fix(name: str, module=story_coordinator):
        subject, _ = stopped(make, REVERT_STOP, seam, name=name)
        fix_the_environment(subject, REVERT_STOP, seam)
        at_the_stop = len(subject.history())
        resumed = runner_for(subject, REVERT_STOP)
        assert drive(subject, resumed, harness=loaded, module=module) == 0
        ran = {artifact for entry in subject.history()[at_the_stop:]
               for artifact in entry.get("artifacts", [])}
        return subject, resumed, ran

    subject, resumed, ran = resumed_after_the_fix("rerun")
    assert resumed.calls == [VERIFYING]
    assert resumed.states[0]["unrun_check"] == {}
    assert [artifact for artifact in later if artifact not in ran] == []
    assert subject.state()["status"] == "completed"
    assert record_of(subject) == {}

    kept = conftest.load_mutant(COORDINATOR_PATH, WITHOUT_THE_REMOVALS,
                                name="coordinator_keeping_the_record",
                                tmp_path=tmp_path)
    stale, stale_runner, stale_ran = resumed_after_the_fix("stale", module=kept)
    assert stale_runner.calls == [VERIFYING]
    assert stale_runner.states[0]["unrun_check"][
        story_coordinator.UNRUN_CHECK] == REVERT_STOP.check         # control
    assert [artifact for artifact in later if artifact in stale_ran] == []
    assert record_of(stale) != {}


# --------------------------------------------------------------------------
# A re-run that stops for another reason saves no record
# --------------------------------------------------------------------------


#: A category the judging stage's routing table does not declare — asserted
#: below rather than assumed, so a fixture that grew the route fails there.
UNDECLARED = "a-category-the-routing-table-does-not-declare"

#: A passing verdict carrying a correctable finding in that category. Under
#: the definition every run here starts under, which declares no correction
#: pass, no such finding is asked about; under one declaring a correction
#: pass it is a malformed verdict, which stops the run.
PASS_WITH_A_CORRECTION = {**PASS, "correctable_findings": [{
    "path": APP, "location": f"{APP} - its only line",
    "finding": "the line prints the attempt and says nothing else",
    "correction": "say what the sample behavior is",
    "category": UNDECLARED,
}]}

#: The run's definition under its own name with its judging stage declaring a
#: correction pass, and still declaring the clean-clone check.
WITH_A_CORRECTION_PASS = conftest.build_workflow(
    writing_stage(), judging_stage(correction_pass=True),
    name=WORKFLOW["name"])

#: The removal `_escalate` makes for every stop that is not a check failing to
#: run, taken out: with it gone, a stop of another kind saves whatever record
#: the state carried.
ESCALATION_KEEPS_THE_RECORD = (
    "    if not keeps_unrun_check:\n        state.unrun_check = {}\n", "")

#: The removal a re-run of the fresh-clone check makes once the check has
#: answered, taken out: with it gone, the run goes on past the check — the
#: verifier's turn is taken — with the record still on the state.
ANSWERED_KEEPS_THE_RECORD = (
    "                rerun = clear_unrun_check(run_dir, state)\n"
    "                skip_to, rerun_conditional = None, None\n",
    "                rerun, skip_to, rerun_conditional = None, None, None\n")


def test_a_rerun_that_stops_for_another_reason_saves_no_record(
    make, seam, harness, tmp_path,
):
    """A stop because the fresh-clone run before the verifier's turn could not
    run, resumed after the machine is fixed under a definition that now
    declares a correction pass. The resume re-runs: the check runs and
    answers, and the verifier's turn is then taken on a state carrying no
    record. Its verdict is malformed under that definition — it carries a
    finding in a category the routing table does not declare — which stops
    the run. That stop is not the check failing to run again, so the state it
    saves carries no record, and the next resume, with nothing else changed,
    is put to the nothing-has-changed guard and refused, rather than being
    taken for a re-run past the check that actually stopped it.

    The control is a coordinator that keeps the record once the check has
    answered and whose `_escalate` no longer removes it: resuming the same
    stop under it, the verifier's agent opens on the record, and the stop its
    verdict makes saves the record of a check that ran.
    """
    routes = WITH_A_CORRECTION_PASS["stages"][1]["on_failure"]["retry_routing"]
    assert UNDECLARED not in routes
    loaded = materialize(WITH_A_CORRECTION_PASS,
                         harness.parent / "harness-with-a-correction-pass")

    def stopped_for_another_reason(name: str, module=story_coordinator):
        subject, _ = stopped(make, CLEAN_CLONE_STOP, seam, name=name)
        assert recorded(subject, story_coordinator.UNRUN_CHECK) \
            == CLEAN_CLONE_STOP.check
        fix_the_environment(subject, CLEAN_CLONE_STOP, seam)
        resumed = runner_for(subject, CLEAN_CLONE_STOP,
                             [PASS_WITH_A_CORRECTION])
        assert drive(subject, resumed, harness=loaded, module=module) == 2
        assert resumed.calls == turns_after_the_rerun(CLEAN_CLONE_STOP)
        assert subject.state()["status"] == "escalated"
        assert UNDECLARED in story_coordinator.escalation_reason(subject.run_dir)
        return subject, resumed

    subject, resumed = stopped_for_another_reason("rerun")
    assert resumed.states[0]["unrun_check"] == {}
    assert record_of(subject) == {}
    refused = runner_for(subject, CLEAN_CLONE_STOP)
    assert drive(subject, refused, harness=loaded) == 1
    assert refused.calls == []
    assert subject.state()["status"] == "escalated"

    kept = conftest.load_mutant(
        COORDINATOR_PATH,
        [ANSWERED_KEEPS_THE_RECORD, ESCALATION_KEEPS_THE_RECORD],
        name="coordinator_keeping_an_answered_record", tmp_path=tmp_path)
    stale, stale_runner = stopped_for_another_reason("stale", module=kept)
    assert stale_runner.states[0]["unrun_check"][
        story_coordinator.UNRUN_CHECK] == CLEAN_CLONE_STOP.check     # control
    assert recorded(stale, story_coordinator.UNRUN_CHECK) \
        == CLEAN_CLONE_STOP.check                                    # control


# --------------------------------------------------------------------------
# A re-run before a pass's verification takes that verification once
# --------------------------------------------------------------------------


#: The repair allowance the decided-repair runs below are given: one pass, so
#: the verification the first pass returns to meets it spent.
REPAIR_ALLOWANCE = 1


def materialize_decided(root: Path) -> Path:
    """story-219's decided-repair workflow with `REPAIR_ALLOWANCE` passes and
    a clean-clone check declared on the stage carrying its inspection, written
    where a run finds it with the templates that render the repair pass
    record — the story-code module's checking harness, with the allowance
    this case spends."""
    workflow = decided.deciding_workflow(REPAIR_ALLOWANCE)
    for stage in workflow["stages"]:
        if stage.get("inspection"):
            stage["clean_clone"] = {"result": conftest.CLEAN_CLONE_RESULT}
    built = inspected.materialize(workflow, root, rules=decided.RULES)
    for stage in workflow["stages"]:
        (built / "prompts" / stage["prompt"]).write_text(
            decided.PROMPTS[stage["name"]], encoding="utf-8")
    return built


#: The verdict the pass returns to: it rejects the decision the pass carried,
#: which rests on the story's own code and so is rolled back, and repairs the
#: finding again under a corrected decision citing a source. That answers the
#: rejection on this verdict, so the finding is acted on when the verdict is
#: first accounted; but the spent allowance abandons the repair, so where the
#: allowance is met the accounting leaves the finding — and only the
#: rejections it is handed say its decision stands rejected, since the pass
#: that would have made the corrected change never runs.
REJECTING_AT_THE_SPENT_ALLOWANCE = decided.rejecting(
    decided.SLUG,
    base=inspected.repairing(own_code.deciding(fixed.CORRECTED)))


class DecidedRun:
    """One target and harness of story-219's fixture, driven more than once:
    the first drive to a stop or a completion, the next a resume."""

    def __init__(self, tmp_path: Path, name: str):
        self.name = name
        self.tmp_path = tmp_path
        self.target = inspected.build_target(
            tmp_path / f"{name}-target", workflow=decided.WORKFLOW_NAME)
        own_code.write(self.target, own_code.CHANGED, own_code.OLDER_TEXT)
        conftest.commit_setup(self.target, own_code.OLDER_CODE_SUBJECT)
        self.harness = materialize_decided(tmp_path / f"{name}-harness")
        self.drives = 0

    @property
    def run_dir(self) -> Path:
        return conftest.run_dir_for(self.target, STORY_ID)

    def drive(self, verdicts, *, repairs=(), module=story_coordinator) -> inspected.Run:
        self.drives += 1
        journal = self.tmp_path / f"{self.name}-{self.drives}.txt"
        inspector = inspected.Inspector(self.target, journal,
                                        findings=[decided.ROUTED_FINDING])
        agent_runner.run_agent = inspector
        runner = own_code.StoryRunner(self.target, journal, list(verdicts),
                                      repairs=list(repairs))
        code = module.run_story(STORY_ID, self.harness, self.target, runner,
                                sleep=lambda _seconds: None)
        return inspected.Run(code, self.target, journal, inspector, runner)


class Unrunnable:
    """Which runs' clean-clone checks find no verification runner, and on
    which of their calls: run directory, resolved, to the call number."""

    def __init__(self):
        self.on: dict[Path, int] = {}
        self.asked: list[Path] = []

    def calls_for(self, run: DecidedRun) -> int:
        return self.asked.count(run.run_dir.resolve())


@pytest.fixture
def unrunnable(monkeypatch, tmp_path) -> Unrunnable:
    """The clean-clone check made unable to run the way a machine missing its
    verification runner makes it: the real check runs on every call, and on
    the call a test names for a run it is handed a configuration naming a
    runner that does not exist. Every other call, and every call of a run
    not named, is the real check as configured."""
    real = story_coordinator.clean_clone_check
    missing = tmp_path / "a-verification-runner-this-machine-lacks"
    seen = Unrunnable()

    def substituting(run_dir, target_root, config, *args, **keywords):
        key = Path(run_dir).resolve()
        seen.asked.append(key)
        if seen.on.get(key) == seen.asked.count(key):
            config = {**config, "verification_runner": str(missing)}
        return real(run_dir, target_root, config, *args, **keywords)

    monkeypatch.setattr(story_coordinator, "clean_clone_check", substituting)
    return seen


def rejections_written(run) -> tuple[int, int, int]:
    """How many rejection events, rejection records in the decision log and
    roll-back events a run wrote, each read the way its own module reads it."""
    return (
        len(inspected.events_of_kind(run, decided.DECISION_REJECTED)),
        len([one for one in decided.decision_records(run)
             if decided.REJECTION in one]),
        len(inspected.events_of_kind(run, own_code.ROLLED_BACK)),
    )


#: The re-run of the fresh-clone check made to replay the verdict on disk, as
#: the coordinator did before story-286 when the check came after a verdict:
#: once the check has answered the re-run is kept, so the verifier's turn is
#: not taken and the verdict already in the run directory — the one that
#: routed the pass — is judged again in place of the one the verification the
#: pass returned to gives. `load_mutant` fails if the anchor has moved.
REPLAYING_THE_VERDICT_ON_DISK = (
    "                rerun = clear_unrun_check(run_dir, state)\n"
    "                skip_to, rerun_conditional = None, None\n",
    "                clear_unrun_check(run_dir, state)\n"
    "                skip_to = None\n",
)


def test_a_rerun_of_the_fresh_clone_check_takes_the_verification_once_and_gives_the_accounting_a_first_time_run_gives_it(
    tmp_path, monkeypatch, unrunnable,
):
    """The first verdict repairs the routed finding under a decision resting
    on the story's own code, and the pass spends the repair allowance. The
    fresh-clone run before the verification the pass returns to could not
    run, so the run stops before that verification's turn, recording the
    check. Resumed once the machine is fixed, with nothing else changed, the
    check runs again and passes and the verifier's turn is then taken: its
    verdict rejects the decision the pass carried, which is rolled back, and
    repairs the finding again under a corrected decision.

    The accounting the re-run writes is the one a run whose check ran the
    first time writes, and the rejection is written once: the stop wrote no
    rejection event, no rejection record and no roll-back, since the verdict
    that makes them had not been given, and after the re-run each count is
    the control's, which is one of each.

    The equality bites: a mutant that, once the check has answered, judges
    the verdict already on disk instead of taking the verifier's turn — the
    replay the harness made when the check came after the verdict — resumes
    the same stop to an accounting that is not the control's.
    """
    monkeypatch.setattr(story_inspection, "inspect_before_stage",
                        REAL_INSPECTION)
    first = own_code.standing_verdict()
    # The verdict the pass returns to, and the one the verification after its
    # roll-back gives: the same repair under the corrected decision, rejecting
    # nothing further.
    returning = [REJECTING_AT_THE_SPENT_ALLOWANCE,
                 inspected.repairing(own_code.deciding(fixed.CORRECTED))]
    # The fresh-clone run before the verification the pass returns to: the
    # second the run asks for, the first being the one before the verdict
    # that routed the pass.
    returning_check = 2

    def stopped_at_the_check(name: str) -> tuple[DecidedRun, inspected.Run]:
        run = DecidedRun(tmp_path, name)
        unrunnable.on[run.run_dir.resolve()] = returning_check
        stop = run.drive([first], repairs=[own_code.ON_A_STORY_LINE])
        assert stop.code == 2, stop.messages
        assert stop.state["unrun_check"][story_coordinator.UNRUN_CHECK] \
            == CLEAN_CLONE_STOP.check
        assert stop.state["repair_pass_count"] == REPAIR_ALLOWANCE
        assert stop.state["verification_iterations"] == 1
        assert unrunnable.calls_for(run) == returning_check
        return run, stop

    subject, stop = stopped_at_the_check("rerun")
    at_the_stop = rejections_written(stop)
    rerun = subject.drive(returning)
    assert rerun.code == 0, rerun.messages
    assert rerun.state["status"] == "completed"
    assert rerun.runner.calls[0] == inspected.JUDGING
    assert rerun.state["resume_count"] == 0

    control = DecidedRun(tmp_path, "first-time")
    ran = control.drive([first, *returning],
                        repairs=[own_code.ON_A_STORY_LINE])
    assert ran.code == 0, ran.messages
    assert ran.state["status"] == "completed"
    assert rerun.runner.calls == ran.runner.calls[len(stop.runner.calls):]
    assert unrunnable.calls_for(subject) == unrunnable.calls_for(control) + 1

    assert at_the_stop == (0, 0, 0)
    assert rejections_written(ran) == (1, 1, 1)                      # control
    assert rejections_written(rerun) == rejections_written(ran)

    theirs = decided.declined_entry(inspected.accounting(ran), decided.SLUG)
    assert decided.declined_entry(inspected.accounting(rerun),
                                  decided.SLUG) == theirs
    assert inspected.accounting(rerun) == inspected.accounting(ran)

    replaying = conftest.load_mutant(
        COORDINATOR_PATH, [REPLAYING_THE_VERDICT_ON_DISK],
        name="coordinator_replaying_the_verdict_on_disk", tmp_path=tmp_path)
    mutant, _ = stopped_at_the_check("replaying")
    replayed = mutant.drive(returning, module=replaying)
    assert inspected.accounting(replayed) != inspected.accounting(ran)  # control


# --------------------------------------------------------------------------
# A re-run keeps the self-route counts of the stage it re-runs in place
# --------------------------------------------------------------------------


#: The self-route budget the judging stage is given for the case below,
#: supplied here rather than read off anything this repository ships. It
#: must be at least two, so a stage that took one self-route before the stop
#: has one left to take after it.
SELF_ROUTES = 2


def with_a_self_route_budget(workflow: dict) -> dict:
    """`workflow` under its own name with the judging stage given
    `SELF_ROUTES` self-routes and nothing else changed."""
    built = json.loads(json.dumps(workflow))
    for stage in built["stages"]:
        if stage["name"] == VERIFYING:
            stage[story_coordinator.SELF_ROUTE_BUDGET_KEY] = SELF_ROUTES
    return built


SELF_ROUTING_WORKFLOW = with_a_self_route_budget(WORKFLOW)

#: The budget as the definition the runs load declares it.
BUDGET = next(stage for stage in SELF_ROUTING_WORKFLOW["stages"]
              if stage["name"] == VERIFYING)[story_coordinator.SELF_ROUTE_BUDGET_KEY]

#: How many self-routes the judging stage takes before the stop: fewer than
#: the budget, so it has some left when the run is resumed.
TAKEN_BEFORE_THE_STOP = 1
assert 0 < TAKEN_BEFORE_THE_STOP < BUDGET, (TAKEN_BEFORE_THE_STOP, BUDGET)

#: The attempt the judging stage self-routes in: the second, the first being
#: the one whose failing verdict put guidance in force.
SELF_ROUTING_ATTEMPT = 2


class MeetingItsGuidance(Runner):
    """The recording runner, its judging stage failing the work on every
    invocation and, wherever guidance is in force, reporting every entry of
    it met with its blocking issue placed under an entry of it — the
    contradiction the judging stage runs again in place for. On its
    `opens_on`-th invocation it opens the schema check's seam, so the check
    after that turn could not run."""

    def __init__(self, subject: Subject, seam: Seam, *, opens_on=None):
        super().__init__(subject, [FAILED])
        self.seam = seam
        self.opens_on = opens_on

    def __call__(self, prompt, *, stage, cwd, **declared):
        result = super().__call__(prompt, stage=stage, cwd=cwd, **declared)
        if stage == VERIFYING:
            run_dir = self.subject.run_dir
            write_json(run_dir / conftest.VERIFICATION_RESULT,
                       conftest.placing_issues_under(
                           conftest.answering_guidance(
                               FAILED, run_dir, unmet=None),
                           conftest.guidance_in_force(run_dir)))
            if self.calls.count(VERIFYING) == self.opens_on:
                self.seam.unloadable = True
        return result


def self_route_evidence(subject: Subject) -> dict[str, bytes]:
    """Each self-route record the judging stage left for its self-routing
    attempt, by name, with its bytes — named by the coordinator's own
    function."""
    pattern = story_coordinator.self_route_result_file(
        VERIFYING, SELF_ROUTING_ATTEMPT, "*")
    return {path.name: path.read_bytes()
            for path in sorted(subject.run_dir.glob(pattern))}


def self_routed_entries(subject: Subject) -> list[dict]:
    return [entry for entry in subject.history()
            if entry["event"] == kind("self-routed")]


#: The coordinator zeroing the self-route counts on a re-run's first
#: iteration, as it did before story-255. `load_mutant` fails if the anchor
#: has moved.
ZEROED_ON_THE_RERUN = ("    self_routed = continuing_in_place\n",
                       "    self_routed = False\n")


def stopped_after_a_self_route(make, seam, harness: Path, name: str) -> tuple[Subject, dict]:
    """A run whose judging stage took `TAKEN_BEFORE_THE_STOP` self-routes and
    then stopped because the schema check after its next turn could not run,
    with the machine fixed again. Each record those self-routes left has a
    marker added to its reason, so a record written again under the same
    name — which would otherwise read exactly as the first did — shows.
    Answers the subject and the marked records, by name."""
    # The first attempt's turn, the second attempt's first turn, and one turn
    # for each self-route taken before the stop; the next is the one the check
    # after could not run on.
    opens_on = 1 + 1 + TAKEN_BEFORE_THE_STOP
    subject = make(name)
    runner = MeetingItsGuidance(subject, seam, opens_on=opens_on)
    assert drive(subject, runner, harness=harness) == 2
    assert recorded(subject, story_coordinator.UNRUN_CHECK) == SCHEMA_STOP.check
    at_the_stop = subject.state()
    assert at_the_stop["self_route_count"] == TAKEN_BEFORE_THE_STOP
    assert at_the_stop["retry_count"] == SELF_ROUTING_ATTEMPT - 1
    left = self_route_evidence(subject)
    assert list(left) == [
        story_coordinator.self_route_result_file(
            VERIFYING, SELF_ROUTING_ATTEMPT, number)
        for number in range(1, TAKEN_BEFORE_THE_STOP + 1)]
    for record_name in left:
        path = subject.run_dir / record_name
        record = json.loads(path.read_text(encoding="utf-8"))
        record["reason"] += f" MARKER-LEFT-BY-THE-STOP {record_name}"
        write_json(path, record)
    seam.unloadable = False
    return subject, self_route_evidence(subject)


def test_a_rerun_whose_stage_runs_again_in_place_keeps_its_self_route_counts(
    make, seam, tmp_path,
):
    """The judging stage fails the work against guidance it reports met in
    full, so it runs again in place, and takes a self-route; on the turn
    after it the schema check could not run, and the run stops recording it.
    Resumed once the machine is fixed, the re-run's first iteration re-runs
    that stage in place: the check runs, the same contradiction sends the
    stage again, and that self-route is numbered after the ones before the
    stop. The records those left are byte for byte what the stop left, and
    the stage spends what was left of its budget — it escalates having taken
    exactly the budget in that attempt, the resume invoking its agent once
    for each self-route left, where a stage entered afresh would have taken
    the whole budget again.

    The controls: the same run whose check ran the first time takes the same
    self-routes in the same attempt, leaves records under the same names,
    ends with the same count and escalates with the same reason; and a mutant
    zeroing the counts on the re-run's first iteration, resuming the same
    stop, writes over a record the stop left — the reading that finds every
    such record unchanged under today's coordinator finds the marked one gone
    there — and invokes the agent for the whole budget again.
    """
    harness = materialize(SELF_ROUTING_WORKFLOW,
                          tmp_path / "self-routing-harness")
    subject, left_by_the_stop = stopped_after_a_self_route(
        make, seam, harness, "self-routing-rerun")
    resumed = MeetingItsGuidance(subject, seam)
    assert drive(subject, resumed, harness=harness) == 2
    assert resumed.calls == [VERIFYING] * (BUDGET - TAKEN_BEFORE_THE_STOP)
    assert subject.state()["resume_count"] == 0
    after = self_route_evidence(subject)
    assert list(after) == [
        story_coordinator.self_route_result_file(
            VERIFYING, SELF_ROUTING_ATTEMPT, number)
        for number in range(1, BUDGET + 1)]
    for name, text in left_by_the_stop.items():
        assert after[name] == text, name
    assert subject.state()["self_route_count"] == BUDGET
    assert len(self_routed_entries(subject)) == BUDGET

    ran = make("self-routing-first-time")
    first_time = MeetingItsGuidance(ran, seam)
    assert drive(ran, first_time, harness=harness) == 2
    assert first_time.calls.count(VERIFYING) == 1 + 1 + BUDGET      # control
    assert list(self_route_evidence(ran)) == list(after)
    assert ran.state()["self_route_count"] == subject.state()["self_route_count"]
    assert len(self_routed_entries(ran)) == len(self_routed_entries(subject))
    assert story_coordinator.escalation_reason(subject.run_dir) \
        == story_coordinator.escalation_reason(ran.run_dir)

    zeroing = conftest.load_mutant(COORDINATOR_PATH, [ZEROED_ON_THE_RERUN],
                                   name="coordinator_zeroing_on_the_rerun",
                                   tmp_path=tmp_path)
    zeroed, marked = stopped_after_a_self_route(make, seam, harness,
                                                "self-routing-zeroed")
    again = MeetingItsGuidance(zeroed, seam)
    assert drive(zeroed, again, harness=harness, module=zeroing) == 2
    overwritten = self_route_evidence(zeroed)
    assert [name for name, text in marked.items()
            if overwritten.get(name) != text] != []                  # control
    assert again.calls == [VERIFYING] * BUDGET                       # control


