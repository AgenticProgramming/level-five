"""Independent validation for story-256: a run that cannot write stops the way
every other stop does, with the reason, and a run so stopped resumes.

When a run could not write one of its files — most often because the disk had
filled — it did not stop, it died with a Python traceback. Nothing recorded
why: the state file still said the run was going, no summary was written and
nothing reached the event log, so the developer came back to a stack trace and
a story whose record said it was still in progress. A commit git refused while
a stop was being recorded was ignored, a completion whose commit was refused
still called itself complete, and an agent whose turn could not be logged was
left working in the tree while the run fell over.

This module holds these of the story's criteria:

  * **the stop** — a write that fails from the run's first write onward,
    whatever kind of write it is and at several points of a run, ends with
    `run_story` returning the escalation's status without raising, the state
    recording the run escalated, the escalated line in the event log, an
    escalation summary, and a reason naming the operation, the path it was
    made on and the operating system's error, opening with the words that say
    the run could not write; an OSError from anywhere else in the run ends it
    the same way, naming whatever the error carries, in words that do not say
    a write failed;
  * **the stop that cannot be recorded** — where every write fails from the
    failure on, `run_story` still returns the escalation's status; its stderr
    names the failure, each part of the stop it could not record with its
    cause, and what the state file now says; and the state file is byte for
    byte what it was;
  * **a defect met while a stop is recorded** — an error of another kind
    raised inside an escalation's recording is not raised: the run still ends
    escalated, and the error's traceback is on stderr;
  * **a commit git refuses** while an escalation or a pause is recorded is
    reported in git's own words on stderr and in the event log; one not made
    because nothing was uncommitted is not an error;
  * **a completion that cannot be recorded** — its commit refused, or its
    report or state not written — ends escalated at the stage it finished,
    recorded as a stop on a failed write, and running the story again
    re-enters that stage; one ended by a defect met in its record ends
    escalated the same way, with the defect's traceback, but is not recorded
    as a stop on a failed write, so a resume with nothing changed is refused;
    and on a disk that stays full, where the escalation cannot write its own
    state, the state file holds no completed status — it records the run
    escalated at that stage or holds byte for byte what it held before the
    completion began — stderr says what it holds, and running the story again
    re-enters that stage;
  * **the resume** of a run stopped on a write it could not make, with nothing
    changed, is not refused for nothing having changed and re-enters the
    recorded stage, read off a record on the state, while an ordinary
    escalation resumed with nothing changed is still refused;
  * **the summary** of a run stopped on a failed write names its kind of stop
    among the stops that resume with nothing changed, ahead of the sentence
    saying every other escalation is refused, and an ordinary escalation's
    summary does not;
  * **the agent's process** has exited before the run records anything about
    a stop made while it was working.

The faults are `tests/disk_faults.py`'s: each is named by the path a write is
made on and what kind of write it is, and is met at whichever primitive the
write reaches, so a write the coordinator routes through a helper of its own
and one it makes directly are refused alike. The runs execute a workflow this
module builds — a writing stage confined to the source tree, with a revert
check, and the judging stage with a clean-clone check — on the target
`tests/conftest.py`'s `target_root` copies, through a fake stage runner. The
one run that goes through the real agent runner substitutes its process.

Every absence asserted here sits beside a demonstration that the same reading
reports what it is there to catch:

  * "nothing raised" in each stop beside an error of another kind, which still
    raises out of the same run;
  * "the reason does not say a write failed" for an OSError a stage's turn
    raised beside the reasons of the writes that failed, where the same
    reading finds those words;
  * "the state file is as it was" beside the same reading of it after the
    stop that could be recorded, which differs;
  * "a commit with nothing to make is not reported" beside the same escalation
    with work uncommitted, where the same hook ran and its words are reported;
  * "the resume is not refused" beside the same stopped run with its record of
    the stop taken off the state, which is refused by the guard, the tree
    being clean, and beside an ordinary escalation, which is refused;
  * "a completion ended by a defect is not recorded as a stop on a failed
    write" beside the completions ended by a failed write or a refused commit,
    where the same reading finds the record, and its refused resume beside the
    same run with the record put on its state, which resumes;
  * "the state file does not record the run completed", after a completion
    on a disk that stays full, beside the moment in the same run when the
    same reading of the same file found it completed;
  * "an ordinary summary does not name a stop on a failed write" beside the
    summary of a run stopped on one, where the same reading finds it;
  * "the agent had exited at every write the stop made" beside the moment of
    the failure, when the same reading found it working.

Nothing here invokes a model, sleeps, reads a clock or starts a process of its
own beyond git.
"""
from __future__ import annotations

import dataclasses
import io
import json
import subprocess
import types
from pathlib import Path
from typing import Callable, NamedTuple

import pytest

import conftest
import disk_faults
import launching
import process_tree
import story_coordinator
import harness_config
import agent_runner
from agent_runner import AgentResult
from disk_faults import COPY, FULL_WORDS, MKDIR, MOVE, REPLACE, WRITE, Disk

import test_capacity_pause as capacity
import test_escalation_summary as summaries


# --------------------------------------------------------------------------
# The workflow, the target and the fake runner
# --------------------------------------------------------------------------


#: Enough retries that a run stops for the reason under test rather than at
#: the retry ceiling.
RULES = {
    "max_retries": 3,
    "blocked_paths": [".git/", ".harness/runs/", "rules/"],
}

#: The writing stage's revert-check declaration: where its record goes, where
#: its baseline is kept and where an undone edit is kept as evidence. The
#: names are this module's own.
REVERT_CHECK = {"result": "writing-revert-check-result.json",
                "baseline": "writing-stage-baseline",
                "discarded": "writing-discarded-edits"}

#: Where the writing stage is confined to, and a file of the target outside
#: it, which a writing stage asked to step outside its confinement edits.
CONFINED_TO = "src/"
GOVERNED = ".harness/docs/ARCHITECTURE.md"

WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        schemas={conftest.CHANGED_FILES: "changed-files"},
        may_only_change=[CONFINED_TO],
        revert_check=REVERT_CHECK),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        clean_clone={"result": conftest.CLEAN_CLONE_RESULT},
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="a-run-that-cannot-write-workflow",
)

WRITING, VERIFYING = [stage["name"] for stage in WORKFLOW["stages"]]
CLEAN_CLONE_RECORD = WORKFLOW["stages"][1]["clean_clone"]["result"]
STORY_ID = conftest.SAMPLE_STORY_ID

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}
FAIL_AT_ONCE = {
    "status": "failed",
    "blocking_issues": [{
        "severity": "high", "issue": "the sample behavior is missing",
        "location": "src/app.py",
        "required_behavior": "the sample behavior exists"}],
    "unverified": [],
    "retry_recommended": False,
}

#: The status `run_story` returns for an escalation, as every escalation test
#: in the suite reads it.
ESCALATED_STATUS = 2


@pytest.fixture
def configured_workflow() -> str:
    """The built workflow, so `target_root` configures its target to run it."""
    return WORKFLOW["name"]


@pytest.fixture
def harness(tmp_path) -> Path:
    root = conftest.materialize_workflow(WORKFLOW, tmp_path / "harness",
                                         rules=RULES)
    conftest.init_repository(root, "the harness")
    return root


def write(path: Path, text: str) -> None:
    """Write as a stage would, through `open`, so `disk_faults` sees the write
    on every interpreter: before Python 3.11 `Path.write_text` opens through
    an `io.open` pathlib bound when it was imported, which the patch never
    reaches, and a pick armed by a stage's output would never arm."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class Runner:
    """A fake stage runner: each stage writes what its declaration requires.

    `verdicts` are the judging stage's, in turn, the last repeating.
    `governed_edit` has the writing stage step outside its confinement too, so
    the check after it has an edit to undo. `edits` False has it change
    nothing in the tree, only its own records. `capacity` has its first turn
    stop for capacity after editing the tree, so the run pauses. `raises` has
    the writing stage's turn raise it.
    """

    def __init__(self, target: Path, *, verdicts=(PASS,), governed_edit=False,
                 edits=True, capacity=None, raises=None):
        self.target = target
        self.verdicts = list(verdicts)
        self.governed_edit = governed_edit
        self.edits = edits
        self.capacity = capacity
        self.raises = raises
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd=None, log_path=None, **extra):
        self.calls.append(stage)
        tree = Path(cwd)
        run_dir = conftest.run_dir_for(self.target, STORY_ID)
        if stage == WRITING:
            if self.raises is not None:
                raise self.raises
            turn = self.calls.count(WRITING)
            modified = []
            if self.edits:
                write(tree / "src" / "app.py", f"print('turn {turn}')\n")
                modified.append("src/app.py")
            if self.capacity is not None and turn == 1:
                return AgentResult(ok=False, result_text="stopped",
                                   capacity=self.capacity)
            if self.governed_edit:
                write(tree / GOVERNED, f"# edited outside on turn {turn}\n")
                modified.append(GOVERNED)
            write(run_dir / conftest.CHANGED_FILES, json.dumps(
                {"modified": modified, "created": [], "deleted": []}))
            write(run_dir / conftest.IMPLEMENTATION_SUMMARY, f"turn {turn}\n")
        else:
            index = min(self.calls.count(VERIFYING), len(self.verdicts)) - 1
            write(run_dir / conftest.VERIFICATION_RESULT,
                  json.dumps(self.verdicts[index]))
        return AgentResult(ok=True, result_text=f"{stage} done")


class Run(NamedTuple):
    """One `run_story` and what it left: its status, what it printed on
    stderr, and the runner it was handed."""

    code: int
    err: str
    runner: object


def run(target: Path, harness: Path, runner, capsys, monkeypatch=None,
        disk: Disk | None = None) -> Run:
    """One `run_story`, with `disk` installed for its length where given."""
    capsys.readouterr()
    if disk is None:
        code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    else:
        with disk.installed(monkeypatch):
            code = story_coordinator.run_story(STORY_ID, harness, target, runner)
    return Run(code, capsys.readouterr().err, runner)


def run_dir_of(target: Path) -> Path:
    return conftest.run_dir_for(target, STORY_ID)


def tree_of(target: Path) -> Path:
    return conftest.run_root_for(target, STORY_ID)


def state_of(target: Path) -> dict:
    return json.loads((run_dir_of(target) / "state.json").read_text("utf-8"))


def history_of(target: Path) -> list[dict]:
    return json.loads(
        (run_dir_of(target) / "execution-history.json").read_text("utf-8"))


def events_of(target: Path) -> str:
    return (run_dir_of(target) / "events.log").read_text("utf-8")


def escalation_reason(target: Path) -> str:
    """What the last escalated entry of the run's history says."""
    escalated = [entry for entry in history_of(target)
                 if entry["event"] == "escalated"]
    assert escalated, "the run recorded no escalation"
    return escalated[-1]["message"]


def escalated_ordinarily(target: Path, harness: Path, capsys) -> None:
    """An ordinary escalation: the judging stage fails the work and does not
    recommend a retry."""
    stopped = run(target, harness, Runner(target, verdicts=[FAIL_AT_ONCE]),
                  capsys)
    assert stopped.code == ESCALATED_STATUS
    assert state_of(target)["status"] == "escalated"


def the_developer_commits_a_fix(target: Path) -> None:
    """What a developer does before resuming an escalated run: commit a change
    in the tree the run works in, so the resume is not refused for nothing
    having changed."""
    tree = tree_of(target)
    write(tree / "src" / "fixed.py", "fixed = True\n")
    conftest.commit_setup(tree, "the developer's fix")


# --------------------------------------------------------------------------
# The stop
# --------------------------------------------------------------------------


class Point(NamedTuple):
    """One write a run makes at one point of it.

    `pick` names the write, given the target the run is invoked from.
    `operation` is the word the reason names that kind of write by. `runner`
    is what the fake runner is asked for, and `resumed` says whether the write
    is one a resume of an escalated run makes.
    """

    pick: Callable[[Path], disk_faults.Pick]
    operation: str
    runner: dict = {}
    resumed: bool = False


def _baseline(target: Path) -> Path:
    return story_coordinator.stage_baseline_dir(
        run_dir_of(target), REVERT_CHECK["baseline"], WRITING)


def _history(target: Path) -> Path:
    """The history directory in the tree the run works in, which a fresh run
    has not cut yet: read off the configuration of the tree it is cut from."""
    return harness_config.history_dir(tree_of(target),
                                      harness_config.load_config(target))


def _in_run(target: Path, name: str) -> Path:
    return run_dir_of(target) / name


#: A copy into the run directory is written through a temporary beside its
#: destination and replaced into place, so the write that names the
#: destination is the replace; a copy into the working tree is a plain copy.
POINTS = {
    # Setting up a stage's turn.
    "a text artifact, setting up a stage's turn": Point(
        lambda target: disk_faults.on(_in_run(
            target, story_coordinator.prompt_file(VERIFYING, 1))),
        "write"),
    "a directory, setting up a stage's turn": Point(
        lambda target: disk_faults.on(_baseline(target), MKDIR),
        "directory"),
    "a copy into the run directory, setting up a stage's turn": Point(
        lambda target: disk_faults.beneath(_baseline(target), REPLACE),
        "copy"),
    # A check after a stage.
    "a check's record, after a stage": Point(
        lambda target: disk_faults.on(_in_run(target, REVERT_CHECK["result"])),
        "write", {"governed_edit": True}),
    "a copy into the run directory, by a check after a stage": Point(
        lambda target: disk_faults.beneath(
            _in_run(target, REVERT_CHECK["discarded"]), REPLACE),
        "copy", {"governed_edit": True}),
    "a file restored in the tree, by a check after a stage": Point(
        lambda target: disk_faults.on(tree_of(target) / GOVERNED, COPY),
        "copy", {"governed_edit": True}),
    # The check before the judging stage's turn.
    "the clean-clone check's record, before the judging stage": Point(
        lambda target: disk_faults.on(_in_run(target, CLEAN_CLONE_RECORD)),
        "write"),
    # The bookkeeping between them.
    "the run's event log, as the run begins": Point(
        lambda target: disk_faults.on(_in_run(target, "events.log"), WRITE),
        "append"),
    "a log a later run reads, between stages": Point(
        lambda target: disk_faults.beneath(_history(target), WRITE),
        "append"),
    "the state, between stages": Point(
        lambda target: disk_faults.after(
            disk_faults.beneath(_history(target), WRITE),
            disk_faults.on(story_coordinator._state_path(run_dir_of(target)))),
        "write"),
    # A resume's own bookkeeping.
    "a directory, archiving the attempt a resume interrupts": Point(
        lambda target: disk_faults.on(
            story_coordinator.attempt_dir(run_dir_of(target), 1), MKDIR),
        "directory", resumed=True),
    "a copy into the run directory, archiving that attempt": Point(
        lambda target: disk_faults.beneath(
            story_coordinator.attempt_dir(run_dir_of(target), 1), REPLACE),
        "copy", resumed=True),
    "a move, opening the resume's entry": Point(
        lambda target: disk_faults.beneath(
            story_coordinator.entry_dir(run_dir_of(target), 1), MOVE),
        "move", resumed=True),
}


@pytest.mark.parametrize("name", list(POINTS))
def test_a_write_that_fails_stops_the_run_recorded_and_with_the_reason(
        target_root, harness, monkeypatch, capsys, name):
    """The write the point names fails with the error a full disk gives, and
    the run stops the way every other stop does: `run_story` returns the
    escalation's status rather than raising, the state records the run
    escalated, the escalated line is in the event log and the history, the
    summary is written, and the reason names the kind of write, the path it
    was made on and the operating system's words, and opens with the words
    that say the run could not write, read off the coordinator's constant.
    The disk is freed after that one write, so everything the stop records
    can be recorded.

    The points between them reach every kind of write the criterion names —
    a record written whole, a text artifact, an append to a log, a copy and a
    move into the run directory, a directory made and a file restored in the
    tree — while a stage's turn is being set up, in a check after a stage
    and in the one before the judging stage's turn, in the bookkeeping
    between stages and in a resume's own. A coordinator
    that guarded only some of them, or only the suite's output, fails here.

    The control for "nothing raised" is the case below, where an error of
    another kind raised out of the same run still raises.
    """
    point = POINTS[name]
    if point.resumed:
        escalated_ordinarily(target_root, harness, capsys)
        the_developer_commits_a_fix(target_root)
    run_dir = run_dir_of(target_root)
    disk = Disk(point.pick(target_root))

    stopped = run(target_root, harness, Runner(target_root, **point.runner),
                  capsys, monkeypatch, disk)

    [refused] = disk.refused
    assert stopped.code == ESCALATED_STATUS
    assert state_of(target_root)["status"] == "escalated"
    reason = escalation_reason(target_root)
    assert str(refused.path) in reason
    assert FULL_WORDS in reason
    assert point.operation in reason
    assert story_coordinator.WRITE_FAILURE_REASON in reason
    assert reason in events_of(target_root)
    summary = run_dir / "escalation-summary.md"
    assert str(refused.path) in summary.read_text(encoding="utf-8")


def test_an_oserror_from_anywhere_else_in_the_run_stops_it_the_same_way(
        target_root, harness, capsys):
    """An OSError the run did not raise from a write of its own — here the
    writing stage's turn raising one — ends the run the same way, the reason
    naming what the error carries: its words and the file it names. It is
    recorded as a stop on the state like any other OSError the run meets, but
    its reason opens with the words for an operation the operating system
    refused, and does not say the run could not write, since no write
    failed; both are read off the coordinator's constants.

    The control for "does not say the run could not write" is the case above,
    where the same reading of the reasons of writes that failed finds those
    words in every one."""
    error = OSError(5, "the agent's pipe broke", "/the/agent/pipe")
    stopped = run(target_root, harness, Runner(target_root, raises=error),
                  capsys)

    assert stopped.code == ESCALATED_STATUS
    state = state_of(target_root)
    assert state["status"] == "escalated"
    assert state["stopped_on_failed_write"] is True
    reason = escalation_reason(target_root)
    assert "the agent's pipe broke" in reason
    assert "/the/agent/pipe" in reason
    assert story_coordinator.OPERATION_FAILURE_REASON in reason
    assert story_coordinator.WRITE_FAILURE_REASON not in reason
    assert (run_dir_of(target_root) / "escalation-summary.md").is_file()


def test_an_error_of_another_kind_still_raises_out_of_the_run(
        target_root, harness, capsys):
    """The control for every "nothing raised" above: a defect in the harness's
    own code raising some other kind of error stops with its traceback, out
    of the same run at the same point, and is not recorded as an escalation.
    So the stops above are the boundary telling a failed write from a defect,
    not a run that raises nothing at all."""
    with pytest.raises(LookupError):
        run(target_root, harness,
            Runner(target_root, raises=LookupError("a defect in the harness")),
            capsys)
    assert state_of(target_root)["status"] == "running"


# --------------------------------------------------------------------------
# The stop that cannot be recorded
# --------------------------------------------------------------------------


def _lines_naming(err: str, *words: str) -> list[str]:
    return [line for line in err.splitlines() if all(w in line for w in words)]


def test_where_every_write_fails_from_the_failure_on_the_stop_is_said_on_stderr(
        target_root, harness, monkeypatch, capsys):
    """The judging stage's prompt cannot be written, and from that write on
    nothing beneath the tree the run works in can be: the disk the stop's
    record goes on is the full one.

    `run_story` still returns the escalation's status rather than raising.
    Its stderr names the failure that stopped the run; names, each with the
    operating system's words, the parts of the stop it could not record — the
    state, the event log and the summary; and says what the state file now
    records, read rather than assumed. The state file is byte for byte what it
    was the moment the write failed.

    The control for "as it was" is the stop that could be recorded, in the
    first point above, where the same reading of the same file finds it
    rewritten as escalated.
    """
    tree, run_dir = tree_of(target_root), run_dir_of(target_root)
    state_path = story_coordinator._state_path(run_dir)
    prompt = run_dir / story_coordinator.prompt_file(VERIFYING, 1)
    at_the_failure: list[bytes] = []

    def watch(made):
        if made.path == prompt and not at_the_failure:
            at_the_failure.append(state_path.read_bytes())

    disk = Disk(disk_faults.on(prompt), then_beneath=tree, watch=watch)
    stopped = run(target_root, harness, Runner(target_root), capsys,
                  monkeypatch, disk)

    assert stopped.code == ESCALATED_STATUS
    assert len(disk.refused) > 1
    [was] = at_the_failure
    assert state_path.read_bytes() == was

    assert _lines_naming(stopped.err, str(prompt), FULL_WORDS)
    for part in (state_path, run_dir / "events.log",
                 run_dir / "escalation-summary.md"):
        assert _lines_naming(stopped.err, str(part), FULL_WORDS), part
    recorded = json.loads(was)
    assert _lines_naming(stopped.err, str(state_path), recorded["status"],
                         recorded["current_stage"])
    assert not (run_dir / "escalation-summary.md").exists()


def test_a_run_with_no_state_yet_says_so_on_the_terminal_and_does_not_raise(
        target_root, harness, monkeypatch, capsys):
    """The first thing a fresh run makes is its run directory, before there is
    any state to record a stop on. That directory cannot be made: the run
    returns the escalation's status rather than raising, and its stderr names
    the directory with the operating system's words and says what the state
    file holds, which is nothing."""
    run_dir = run_dir_of(target_root)
    disk = Disk(disk_faults.on(run_dir, MKDIR))
    stopped = run(target_root, harness, Runner(target_root), capsys,
                  monkeypatch, disk)

    assert stopped.code == ESCALATED_STATUS
    assert stopped.runner.calls == []
    assert _lines_naming(stopped.err, str(run_dir), FULL_WORDS)
    assert _lines_naming(stopped.err,
                         str(story_coordinator._state_path(run_dir)))
    assert not story_coordinator._state_path(run_dir).exists()


# --------------------------------------------------------------------------
# A defect met while a stop is recorded
# --------------------------------------------------------------------------


#: What the defect says, in words of this module's own, so its traceback is
#: told from anything the harness says of its own accord.
DEFECT_WORDS = "a defect in the harness met while a stop was being recorded"


def a_defect(*args, **keywords):
    """Stands in for a part of a stop's recording whose code is wrong: it
    raises an error of a kind no write raises."""
    raise LookupError(DEFECT_WORDS)


def the_defects_traceback(err: str) -> bool:
    """Whether `err` carries the defect's whole traceback — its heading, the
    frame that raised it and its last line — and not only its words."""
    return ("Traceback (most recent call last)" in err
            and f"in {a_defect.__name__}" in err
            and f"{LookupError.__name__}: {DEFECT_WORDS}" in err)


def test_a_defect_met_while_an_escalation_is_recorded_is_said_with_its_traceback(
        target_root, harness, monkeypatch, capsys):
    """An ordinary escalation, whose summary cannot be composed because the
    code composing it raises an error of another kind. That error is not
    raised out of the run as an error from a stage's turn would be:
    `run_story` returns the escalation's status, the state records the run
    escalated with the escalated line in its history, and the error's whole
    traceback is on stderr, which is the account a defect needs."""
    monkeypatch.setattr(story_coordinator, "escalation_summary", a_defect)

    stopped = run(target_root, harness,
                  Runner(target_root, verdicts=[FAIL_AT_ONCE]), capsys)

    assert stopped.code == ESCALATED_STATUS
    assert state_of(target_root)["status"] == "escalated"
    assert escalation_reason(target_root) in events_of(target_root)
    assert the_defects_traceback(stopped.err)


# --------------------------------------------------------------------------
# A commit git refuses
# --------------------------------------------------------------------------


#: What the refusing hook says, in words of this module's own, so a report
#: carrying them is a report in git's words rather than in the harness's.
HOOK_WORDS = "the pre-commit hook of this repository refuses every commit"


def refusing_commits(repository: Path, ran: Path, *,
                     when: str | None = None) -> None:
    """Have git refuse commits in `repository` and every tree of it: every
    commit, or, where `when` is given, only those it names.

    A pre-commit hook in the common git directory, which every worktree of
    the repository runs, says `HOOK_WORDS` and exits non-zero. Each time it
    refuses a commit it adds a line to `ran`, so a test can tell a commit that
    was refused from one that was never attempted.

    `when` is a shell condition the hook refuses only where it holds, letting
    every other commit through — as a hook that checks staged code refuses a
    stop's commit of the work and lets its commit of the run's own record
    through. With none, the hook refuses every commit, and so adds its line
    every time it runs.
    """
    common = subprocess.run(
        ["git", "-C", str(repository), "rev-parse", "--git-common-dir"],
        capture_output=True, text=True, check=True).stdout.strip()
    hooks = (repository / common).resolve() / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "pre-commit"
    letting_through = (f"if ! {{ {when}; }}; then exit 0; fi\n"
                       if when is not None else "")
    # Git starts a hook through its own shell on every system, Windows
    # included, so the hook stays a shell script, the path it appends to
    # written with forward slashes, which that shell reads everywhere.
    hook.write_text(f"#!/bin/sh\n{letting_through}echo ran >> "
                    f"'{launching.posix_path(ran)}'\n"
                    f"echo '{HOOK_WORDS}' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)


def commits_allowed(repository: Path) -> None:
    common = subprocess.run(
        ["git", "-C", str(repository), "rev-parse", "--git-common-dir"],
        capture_output=True, text=True, check=True).stdout.strip()
    ((repository / common).resolve() / "hooks" / "pre-commit").unlink()


def ignoring_the_records(target: Path) -> None:
    """Have the target ignore the harness's record directories, committed, so
    a run that changes nothing in the tree leaves nothing uncommitted."""
    write(target / ".gitignore",
          ".harness/runs/\n.harness/logs/\n.harness/history/\n")
    conftest.commit_setup(target, "ignore the harness's records")


def test_a_commit_refused_while_an_escalation_is_recorded_is_reported_in_gits_words(
        target_root, harness, capsys, tmp_path):
    """An ordinary escalation, with work uncommitted, in a repository whose
    hook refuses every commit. The refusal is reported on stderr and in the
    event log in the hook's own words, the hook having run, and the run still
    ends escalated."""
    ran = tmp_path / "hook-ran"
    refusing_commits(target_root, ran)
    stopped = run(target_root, harness,
                  Runner(target_root, verdicts=[FAIL_AT_ONCE]), capsys)

    assert stopped.code == ESCALATED_STATUS
    assert state_of(target_root)["status"] == "escalated"
    assert ran.is_file()
    assert HOOK_WORDS in stopped.err
    assert HOOK_WORDS in events_of(target_root)


def test_an_escalation_with_nothing_to_commit_reports_no_refusal(
        target_root, harness, capsys, tmp_path):
    """The same escalation in the same refusing repository, with nothing
    uncommitted: the target ignores the harness's records and the writing
    stage changes nothing in the tree. No commit is attempted, so the hook
    never runs, nothing of it is reported, and nothing is recorded after the
    escalation's own entry.

    The control is the case above, where the same hook ran and the same
    readings of stderr and the event log found its words."""
    ignoring_the_records(target_root)
    ran = tmp_path / "hook-ran"
    refusing_commits(target_root, ran)
    stopped = run(target_root, harness,
                  Runner(target_root, verdicts=[FAIL_AT_ONCE], edits=False),
                  capsys)

    assert stopped.code == ESCALATED_STATUS
    assert state_of(target_root)["status"] == "escalated"
    assert state_of(target_root)["escalation_commit"] == ""
    assert not ran.exists()
    assert HOOK_WORDS not in stopped.err
    assert HOOK_WORDS not in events_of(target_root)
    assert history_of(target_root)[-1]["event"] == "escalated"


def test_a_commit_refused_while_a_pause_is_recorded_is_reported_in_gits_words(
        target_root, harness, capsys, tmp_path):
    """The writing stage's turn edits the tree and stops for capacity with no
    reset time, so the run pauses and commits what it left — and the hook
    refuses. The refusal is reported on stderr and in the event log in the
    hook's words, and the run is still paused."""
    ran = tmp_path / "hook-ran"
    refusing_commits(target_root, ran)
    stopped = run(target_root, harness,
                  Runner(target_root, capacity=capacity.stop(None)), capsys)

    assert stopped.code == story_coordinator.PAUSE_EXIT_CODE
    assert state_of(target_root)["status"] == "paused"
    assert ran.is_file()
    assert HOOK_WORDS in stopped.err
    assert HOOK_WORDS in events_of(target_root)


# --------------------------------------------------------------------------
# A completion that cannot be recorded
# --------------------------------------------------------------------------


def test_a_completion_whose_commit_git_refuses_ends_escalated_and_resumes(
        target_root, harness, capsys, tmp_path):
    """Every stage and check passes and the completion's commit is refused.
    The run does not end completed: it ends escalated, at the stage it
    finished, recorded as a stop on a failed write, with a reason saying the
    completion's commit was not made and carrying git's words for why, and
    git's words on stderr too, the escalation's own commits being refused as
    well. Once commits are allowed
    again and the developer has committed what the refused commits left,
    running the story again re-enters that stage — it is not told the story
    is finished — and completes."""
    ran = tmp_path / "hook-ran"
    refusing_commits(target_root, ran)
    stopped = run(target_root, harness, Runner(target_root), capsys)

    assert stopped.code == ESCALATED_STATUS
    state = state_of(target_root)
    assert state["status"] == "escalated"
    assert state["current_stage"] == VERIFYING
    assert state["stopped_on_failed_write"] is True
    assert "commit" in escalation_reason(target_root)
    assert HOOK_WORDS in escalation_reason(target_root)
    assert ran.is_file()
    assert HOOK_WORDS in stopped.err

    commits_allowed(target_root)
    conftest.commit_setup(tree_of(target_root), "what the refused commits left")
    resumed = run(target_root, harness, Runner(target_root), capsys)
    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING
    assert state_of(target_root)["status"] == "completed"


@pytest.mark.parametrize("which", ["its report", "its state"])
def test_a_completion_whose_record_cannot_be_written_ends_escalated_and_resumes(
        target_root, harness, monkeypatch, capsys, which):
    """Every stage and check passes and, before the completion's commit, its
    report or its state cannot be written. The run ends escalated at the
    stage it finished, recorded as a stop on a failed write, the reason
    naming the file and the operating system's words, and running the story
    again re-enters that stage and completes.

    The state the completion writes is the first write of the state after
    the judging stage's verdict, which is the last stage's output before the
    completion: since story-286 the clean-clone check's record is written
    before the judging stage's turn, so the first state write after it is the
    one before that turn, not the completion's."""
    run_dir = run_dir_of(target_root)
    state_path = story_coordinator._state_path(run_dir)
    picks = {
        "its report": disk_faults.on(run_dir / "completion-report.md"),
        "its state": disk_faults.after(
            disk_faults.on(run_dir / conftest.VERIFICATION_RESULT),
            disk_faults.on(state_path)),
    }
    disk = Disk(picks[which])
    stopped = run(target_root, harness, Runner(target_root), capsys,
                  monkeypatch, disk)

    [refused] = disk.refused
    assert stopped.code == ESCALATED_STATUS
    state = state_of(target_root)
    assert state["status"] == "escalated"
    assert state["current_stage"] == VERIFYING
    assert state["stopped_on_failed_write"] is True
    reason = escalation_reason(target_root)
    assert str(refused.path) in reason
    assert FULL_WORDS in reason

    resumed = run(target_root, harness, Runner(target_root), capsys)
    assert resumed.code == 0
    assert resumed.runner.calls[0] == VERIFYING
    assert state_of(target_root)["status"] == "completed"


def watching(path: Path):
    """A watch for `Disk`, and what `path` held the moment before each write
    made on it, in order — None where there was no file yet."""
    held: list[bytes | None] = []

    def watch(made: disk_faults.Write) -> None:
        if made.path == path:
            held.append(path.read_bytes() if path.is_file() else None)
    return held, watch


def held_before_it_was_recorded_completed(held: list, now: bytes) -> bytes:
    """What the state file held the moment before the write that first put a
    completed status in place — what it held before the completion began.

    Asserted to exist: a completion that never wrote a completed status had
    none to leave behind, and is not taken for one that left none."""
    contents = [*held, now]
    statuses = [None if content is None else json.loads(content)["status"]
                for content in contents]
    assert "completed" in statuses, "the completion never recorded the run completed"
    first = statuses.index("completed")
    assert first > 0
    return contents[first - 1]


def once_the_commit_is_refused(ran: Path, pick: disk_faults.Pick) -> disk_faults.Pick:
    """`pick`, asked only of writes made after the refusing hook first ran —
    after git refused the completion's commit, which is the first commit a run
    of this module's workflow attempts."""
    return lambda operation, at: ran.exists() and pick(operation, at)


class CompletionOnAFullDisk(NamedTuple):
    """How a completion fails on a disk that then stays full.

    `refuses_commits` has git refuse every commit. `fills` names the write the
    disk fills at, given the run directory and the file the refusing hook
    marks each of its runs in; every write beneath the tree the run works in
    fails from that one on.
    """

    refuses_commits: bool
    fills: Callable[[Path, Path], disk_faults.Pick]


#: After the refused commit, the first write of the state puts back what it
#: held before the completion, and the second is the escalation's own.
FULL_DISK_COMPLETIONS = {
    "its report refused, the disk full from then on": CompletionOnAFullDisk(
        False,
        lambda run_dir, ran: disk_faults.on(run_dir / "completion-report.md")),
    "its commit refused, the disk full from the escalation's own state write on":
        CompletionOnAFullDisk(
            True,
            lambda run_dir, ran: once_the_commit_is_refused(ran, disk_faults.nth(
                2, disk_faults.on(story_coordinator._state_path(run_dir))))),
}


@pytest.mark.parametrize("name", list(FULL_DISK_COMPLETIONS))
def test_a_completion_on_a_disk_that_stays_full_leaves_no_completed_status_and_resumes(
        target_root, harness, monkeypatch, capsys, tmp_path, name):
    """Every stage and check passes, the completion records the run completed
    as the first part of its record, and then cannot finish: its report is
    refused with the error a full disk gives, or git refuses its commit. And
    the disk stays full — every write beneath the tree the run works in fails
    from the report on, or from the escalation's own write of the state on —
    so the escalation cannot write its own state over the completed one.

    `run_story` returns the escalation's status. The state file does not
    record the run completed: it records the run escalated at the stage it
    finished, as a stop on a failed write, or holds byte for byte what it held
    before the completion began, read the moment before the write that first
    recorded it completed. stderr names what the state file now records, read
    from the file rather than assumed. With writes allowed, commits allowed
    and what the run left committed — which the clean-tree check asks of a run
    recorded as running — running the story again re-enters the stage the run
    finished and completes, rather than being refused as finished.

    The control for "does not record the run completed" is the moment in the
    same run when the same reading of the same file found it completed: so a
    completed status was there to be left behind, and the reading sees one.
    """
    case = FULL_DISK_COMPLETIONS[name]
    tree, run_dir = tree_of(target_root), run_dir_of(target_root)
    state_path = story_coordinator._state_path(run_dir)
    ran = tmp_path / "hook-ran"
    if case.refuses_commits:
        refusing_commits(target_root, ran)
    held, watch = watching(state_path)
    disk = Disk(case.fills(run_dir, ran), then_beneath=tree, watch=watch)

    stopped = run(target_root, harness, Runner(target_root), capsys,
                  monkeypatch, disk)

    assert stopped.code == ESCALATED_STATUS
    assert len(disk.refused) > 1
    now = state_path.read_bytes()
    before = held_before_it_was_recorded_completed(held, now)
    recorded = json.loads(now)
    assert recorded["status"] != "completed"
    assert now == before or (
        recorded["status"] == "escalated"
        and recorded["current_stage"] == VERIFYING
        and recorded["stopped_on_failed_write"] is True)
    assert _lines_naming(stopped.err, str(state_path), recorded["status"],
                         recorded["current_stage"])

    if case.refuses_commits:
        commits_allowed(target_root)
    conftest.commit_setup(tree, "what the stopped run left")
    resumed = run(target_root, harness, Runner(target_root), capsys)
    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING
    assert state_of(target_root)["status"] == "completed"


def rewrite_state(target: Path, update) -> None:
    """Rewrite the run's state file in place, as an older coordinator or a
    developer would leave it. The target ignores the harness's records, so
    the tree the run commits stays as clean as the stop left it — asserted,
    so a refusal that follows is the unchanged-since-escalation guard's and
    not the clean-tree check's."""
    path = story_coordinator._state_path(run_dir_of(target))
    recorded = json.loads(path.read_text(encoding="utf-8"))
    update(recorded)
    path.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")
    status = subprocess.run(
        ["git", "-C", str(tree_of(target)), "status", "--porcelain"],
        capture_output=True, text=True, check=True).stdout
    assert status.strip() == ""


def test_a_defect_met_while_a_completion_is_recorded_ends_it_escalated_and_not_exempt(
        target_root, harness, monkeypatch, capsys):
    """Every stage and check passes and, before the completion's commit, a
    part of its record meets an error of another kind — a defect in the
    harness's own code. The run does not end completed and nothing is raised:
    it ends escalated at the stage it finished, and the error's whole
    traceback is on stderr. It is not recorded as a stop on a failed write,
    because nothing outside the harness clears a defect, so running the story
    again with nothing changed is refused by the unchanged-since-escalation
    guard and invokes no stage.

    The target ignores the harness's records, so the refusal is the guard's:
    the tree is clean. The controls are the completions above, ended by a
    failed write or a refused commit, where the same reading of the state
    finds the record; and the same stopped run with the record put on its
    state, which resumes at the stage it finished and completes — so what
    refused it was the record's absence and nothing else the defect left."""
    ignoring_the_records(target_root)
    with monkeypatch.context() as patched:
        patched.setattr(story_coordinator, "_report_moved_item_command",
                        a_defect)
        stopped = run(target_root, harness, Runner(target_root), capsys)

    assert stopped.code == ESCALATED_STATUS
    state = state_of(target_root)
    assert state["status"] == "escalated"
    assert state["current_stage"] == VERIFYING
    assert state["stopped_on_failed_write"] is False
    assert the_defects_traceback(stopped.err)

    refused = run(target_root, harness, Runner(target_root), capsys)
    assert refused.code == 1
    assert refused.runner.calls == []
    assert state_of(target_root)["status"] == "escalated"

    rewrite_state(target_root,
                  lambda recorded: recorded.update(stopped_on_failed_write=True))
    resumed = run(target_root, harness, Runner(target_root), capsys)
    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING
    assert state_of(target_root)["status"] == "completed"


# --------------------------------------------------------------------------
# The resume
# --------------------------------------------------------------------------


def stopped_on_a_write(target: Path, harness: Path, monkeypatch, capsys) -> None:
    """A run stopped because the judging stage's prompt could not be written."""
    prompt = run_dir_of(target) / story_coordinator.prompt_file(VERIFYING, 1)
    stopped = run(target, harness, Runner(target), capsys, monkeypatch,
                  Disk(disk_faults.on(prompt)))
    assert stopped.code == ESCALATED_STATUS
    assert state_of(target)["current_stage"] == VERIFYING


def test_a_run_stopped_on_a_write_resumes_with_nothing_changed(
        target_root, harness, monkeypatch, capsys):
    """The disk is freed and the story run again with the story, the tree and
    the harness exactly as the stop left them. The unchanged-since-escalation
    guard does not refuse it: the resume re-enters the stage the stop was
    recorded at, and completes."""
    stopped_on_a_write(target_root, harness, monkeypatch, capsys)

    resumed = run(target_root, harness, Runner(target_root), capsys)
    assert resumed.code == 0
    assert resumed.runner.calls[0] == VERIFYING
    assert state_of(target_root)["status"] == "completed"


def test_the_exemption_is_read_off_the_state_and_never_off_the_reason(
        target_root, harness, monkeypatch, capsys):
    """The control for the resume above. The same stopped run, with the
    record of its stop taken off the state — as a state file written before
    the record existed carries none — and everything else as the stop left
    it, its reason saying in the event log, the history and the summary that
    it could not write. The resume is refused for nothing having changed, and
    no stage is invoked: what exempted the resume above is the record, and
    the reason's text exempts nothing.

    The target ignores the harness's records, so taking the record off the
    state leaves the tree clean and the refusal is the guard's rather than
    the clean-tree check's."""
    ignoring_the_records(target_root)
    stopped_on_a_write(target_root, harness, monkeypatch, capsys)
    state_path = story_coordinator._state_path(run_dir_of(target_root))
    recorded = json.loads(state_path.read_text(encoding="utf-8"))
    added = set(recorded) - {
        name for name in story_coordinator.RunState.__dataclass_fields__
        if name != "stopped_on_failed_write"}
    assert added == {"stopped_on_failed_write"}
    rewrite_state(target_root,
                  lambda recorded: recorded.pop("stopped_on_failed_write"))
    assert FULL_WORDS in escalation_reason(target_root)

    refused = run(target_root, harness, Runner(target_root), capsys)
    assert refused.code == 1
    assert refused.runner.calls == []
    assert state_of(target_root)["status"] == "escalated"


def test_an_ordinary_escalation_resumed_with_nothing_changed_is_still_refused(
        target_root, harness, capsys):
    """The guard is where it was for every other stop: an escalation for the
    work, resumed with nothing changed, is refused and invokes nothing."""
    escalated_ordinarily(target_root, harness, capsys)

    refused = run(target_root, harness, Runner(target_root), capsys)
    assert refused.code == 1
    assert refused.runner.calls == []


# --------------------------------------------------------------------------
# The summary
# --------------------------------------------------------------------------


def flat(text: str) -> str:
    """`text` with its line breaks and runs of spaces folded to one space."""
    return " ".join(text.split())


def written_summary(target: Path) -> str:
    return (run_dir_of(target) / "escalation-summary.md").read_text(
        encoding="utf-8")


def test_the_summary_of_a_stop_on_a_failed_write_says_it_resumes_with_nothing_changed(
        target_root, harness, monkeypatch, capsys):
    """A run stopped because the judging stage's prompt could not be written.
    The summary it wrote carries the sentence naming this kind of stop among
    those that resume with nothing changed, read off the coordinator's
    constant, so the developer is not told the resume will be refused.

    Composed again for the same run directory, the same reason and the same
    state with the record of the stop taken off it — the form an ordinary
    escalation gets — the summary is exactly that one less this sentence: so
    it stands where it was put, ahead of the sentence that ends every summary
    saying every other escalation is refused, and nothing else in the summary
    turns on the record. The ordinary form not carrying it is controlled by
    the form with the record, beside it, which does."""
    stopped_on_a_write(target_root, harness, monkeypatch, capsys)
    sentence = story_coordinator.FAILED_WRITE_STOP_RESUMES_UNCHANGED
    assert sentence in flat(written_summary(target_root))

    run_dir = run_dir_of(target_root)
    state = story_coordinator.RunState(**state_of(target_root))
    assert state.stopped_on_failed_write
    reason = story_coordinator.escalation_reason(run_dir)
    recorded = flat(story_coordinator.escalation_summary(run_dir, state, reason))
    ordinary_form = story_coordinator.escalation_summary(
        run_dir, dataclasses.replace(state, stopped_on_failed_write=False),
        reason)
    ordinary = flat(ordinary_form)

    assert sentence in recorded
    assert sentence not in ordinary
    assert recorded.replace(sentence + " ", "", 1) == ordinary
    refused = summaries.sentences_of(ordinary_form)[-1]
    assert "refused" in refused
    assert recorded.index(sentence) < recorded.index(refused)


def test_an_ordinary_escalations_summary_names_no_stop_on_a_failed_write(
        target_root, harness, capsys):
    """An escalation for the work: the summary it wrote does not carry the
    sentence naming a stop on a failed write among the stops that resume with
    nothing changed, and still ends saying every other escalation is refused
    — so the reading had a summary to look in.

    The control is the case above, where the same reading of the summary a
    stop on a failed write wrote finds the sentence."""
    escalated_ordinarily(target_root, harness, capsys)
    written = written_summary(target_root)

    assert story_coordinator.FAILED_WRITE_STOP_RESUMES_UNCHANGED not in flat(written)
    assert "refused" in summaries.sentences_of(written)[-1]


# --------------------------------------------------------------------------
# The agent's process
# --------------------------------------------------------------------------


#: The most lines the agent below prints. Each is some fifty bytes, so together
#: they are more than any buffer between the harness and its log holds, and a
#: turn nothing stops still ends having written half a megabyte or so.
MOST_PRINTED = 10_000


def agent_still_working(*, obeys: bool):
    """A stand-in for the agent's process, for `run_agent` to start.

    It has begun its turn and is still working: it prints a line at a time for
    as long as it lives, and it lives until it is stopped and waited for.
    Where nothing stops it, its output ends at `MOST_PRINTED` lines and it goes
    on living, so a turn that should have been stopped and was not comes to
    wait for it, which fails as below, rather than writing until the disk is
    full. `obeys` says whether being asked to stop is enough, or whether
    it must be killed. Waiting with no limit for one never told to stop is
    what a real one never returns from, so it is a failure here rather than a
    hang. Nothing here waits: a wait with a limit on one that will not stop
    answers at once that the limit passed.

    Asking it to stop is what the platform layer's stop of an agent does
    first, on each system: on macOS and Linux it is terminated, and on
    Windows its tree is stopped, through `process_tree.stop`, which only the
    Windows half calls. So the stand-in stands in for that stop too, as
    `stop_tree`, which the test puts in its place: it ends the stand-in it is
    handed when its tree is stopped, exactly where terminating it would, and
    hands any other process to the stop it replaced.
    """
    real_stop = process_tree.stop

    class StillWorking:
        started: list["StillWorking"] = []

        def __init__(self, command, **keywords):
            self.command = command
            self.stdin = io.StringIO()
            self.signals: list[str] = []
            self.returncode = None
            self.stdout = self._working()
            StillWorking.started.append(self)

        @staticmethod
        def stop_tree(process, *, system=None):
            if not isinstance(process, StillWorking):
                return real_stop(process, system=system)
            process.signals.append("stop")
            return None

        @property
        def alive(self) -> bool:
            return self.returncode is None

        def _working(self):
            for _ in range(MOST_PRINTED):
                if not self.alive:
                    return
                yield json.dumps({"type": "assistant",
                                  "message": {"content": []}}) + "\n"

        def poll(self):
            return self.returncode

        def terminate(self):
            self.signals.append("terminate")

        def kill(self):
            self.signals.append("kill")

        def wait(self, timeout=None):
            asked = "terminate" in self.signals or "stop" in self.signals
            if "kill" in self.signals or (obeys and asked):
                self.returncode = -1
                return self.returncode
            if timeout is None:
                raise AssertionError(
                    "waited with no limit for an agent never told to stop")
            raise subprocess.TimeoutExpired(self.command, timeout)

    return StillWorking


@pytest.mark.parametrize("obeys", [True, False],
                         ids=["stops when asked", "has to be killed"])
def test_the_agents_process_has_exited_before_the_run_records_the_stop(
        target_root, harness, monkeypatch, capsys, obeys):
    """The writing stage's agent has started and is streaming its turn when
    the run log cannot take its first line. Before the run records anything
    about the stop — any write into the run directory after the failure — the
    agent's process has been stopped and waited for, killed where asking was
    not enough. The stop is then recorded as any other, the reason naming the
    run log and the operating system's words, and opening with the words that
    say the run could not write.

    The control is the moment of the failure itself, when the same reading
    found the agent working: so "exited at every write after" is the agent
    stopped, not a reading that cannot see one alive.
    """
    agent = agent_still_working(obeys=obeys)
    # Substituted for the agent runner alone, so every git command the run
    # makes still starts git.
    monkeypatch.setattr(agent_runner, "subprocess", types.SimpleNamespace(
        **{**vars(subprocess), "Popen": agent}))
    monkeypatch.setattr(process_tree, "stop", agent.stop_tree)
    log = conftest.log_path_for(target_root, STORY_ID)
    run_dir = run_dir_of(target_root)
    working_at: list[tuple[disk_faults.Write, bool]] = []

    def watch(made):
        if agent.started and (made.path == log or run_dir in made.path.parents):
            working_at.append((made, agent.started[-1].alive))

    # The log's first write is the stage's heading, made before the agent
    # starts; its second is the agent's first line.
    disk = Disk(disk_faults.nth(2, disk_faults.on(log, WRITE)), watch=watch)
    stopped = run(target_root, harness, agent_runner.run_agent, capsys,
                  monkeypatch, disk)

    [refused] = disk.refused
    assert stopped.code == ESCALATED_STATUS
    [started] = agent.started
    assert not started.alive
    assert ("kill" in started.signals) == (not obeys)

    failure = [index for index, (made, _) in enumerate(working_at)
               if made == refused]
    [at] = failure
    assert working_at[at][1] is True
    after = [alive for made, alive in working_at[at + 1:]
             if run_dir in made.path.parents]
    assert after
    assert not any(after)

    reason = escalation_reason(target_root)
    assert str(log) in reason
    assert FULL_WORDS in reason
    assert story_coordinator.WRITE_FAILURE_REASON in reason
