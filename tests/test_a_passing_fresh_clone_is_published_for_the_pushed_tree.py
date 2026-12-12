"""story-235 validation: a passing fresh-clone run is published for exactly the
tree a completed run pushed, and for nothing else.

Before a story's branch can be merged, the harness has already run the whole
suite on it in a fresh clone with the story committed. This module holds what
lets that one run count where CI looks: the clean-clone check now writes down
which files it tested, and a completed run whose push landed hands a configured
command the pushed commit — but only where the files that commit holds, outside
the harness's own record directories, are the files the check tested, and only
where the check ran the configured command unnarrowed and it passed.

What it holds, section by section:

  * the record: when the clean-clone check's suite ran, its record carries the
    tree the suite ran against in the clone, that tree's fingerprint and the
    runner's version line; a check whose suite did not run carries none of
    them; the revert check's record gains none of them; and a runner that
    never answers its version is killed at the bound with every process it
    started;
  * the fingerprint: git's tree hash with the history, run and log directories
    left out — equal for trees differing only inside them, different for trees
    differing anywhere else, leaving nothing out for a directory configured at
    the root or outside it, and computed without touching the working tree or
    its index;
  * the publish: the configured command is handed the pushed commit exactly
    once where every condition holds, which the summary l5-run prints last
    says rather than a line on stderr, and not at all — with one line on
    stderr saying why, and the summary saying no pass was published — where
    any one of them fails; a command that cannot be launched, fails or runs
    past its bound changes nothing but that line; no file is written either
    way; and the command runs through the invocation the item-update command
    runs through;
  * a completed run: the whole of it, from a real coordinator run whose
    clean-clone check passes to a push into a bare remote, and the command
    handed the commit that remote then holds.

The record's tree and fingerprint are compared with what a runner this module
installs computed inside the clone while the clone existed — the tree with
git's own `rev-parse`, the fingerprint with git's own index (`read-tree`,
`rm --cached`, `write-tree`) under a scratch index file — and the fingerprint
function is held to that same index route, so neither is checked against the
code that produced it. The publish's conditions are driven one at a time
through the coordinator's own publish, against a repository and a bare remote
this module builds, with a command that records what it was handed.

Every absence asserted here is shown able to fail: "a check whose suite did not
run records none of the three" sits beside the check that ran on the same
target, which records all three; "the revert check gains no field" sits
beside the clean-clone record the same key search finds them in;
"the command was not invoked" for each refusing condition sits beside the same
scenario before that one change, which invokes it; "nothing was said" with no
command configured sits beside the same scenario configured, which says one
line; "no file was written" sits beside the same reading reporting a file
written and an index changed; "a directory at the root leaves nothing out"
sits beside the same tree with the directories beneath the root, which leaves
them out; "the fingerprint left the index alone" sits beside git's own route,
which the same reading sees change it; "the child of a runner killed at its
version's bound is gone and wrote nothing" sits beside the same child under a
runner that answers, which outlives it and writes; and "a completed run whose
push did not land publishes nothing" sits beside the same run whose push
landed, which publishes.

The version question's kill case reports two preconditions through
`tests/machine_load.py` rather than failing on them, through the helpers it
borrows from `tests/test_filed_query.py`: a runner killed before it had
backgrounded its child, and a question that came back no sooner than the
child's sleep, after which the child's marker says nothing about the kill.

Nothing here reaches a network or invokes a model.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pytest

import conftest
import harness_config
import item_update
import launching
import run_display
import schema_validator
import story_coordinator
import suite_pass

from test_an_inspection_records_what_it_cost import (  # noqa: F401 - no_model
    FIXTURE_RULES,                                    # is an autouse guard
    STORY_ID,
    Runner as InspectionRunner,
    WORKFLOW as RUNS_WORKFLOW,
    no_model,
)
from test_coordinator_runs_the_suite import (
    FAILED as HUB_FAILED,
    GUIDANCE as HUB_GUIDANCE,
)
from test_a_completed_run_pushes_its_branch import (
    a_completed_run,
    a_stand_in_push,
    a_target,
    an_item_command,
    git_out,
    tree_bytes,
)
#: The process-group idiom the suite's other kill cases share, borrowed from
#: the dedupe query's module rather than written again: a command that
#: backgrounds a child which would outlive it, the pid that child recorded,
#: and the two preconditions a kill case reports through `machine_load`
#: rather than failing on.
from conftest import (  # the shared kill bounds and helpers, from their one home
    CHILD_SLEEP_SECONDS,
    LONGER_THAN_ANY_BOUND,
    PATIENCE_SECONDS as CHILD_PATIENCE_SECONDS,
    SPAWN_BOUND_SECONDS,
    alive,
    spawned_child_pid,
    the_kill_landed_before_the_child_could_write,
    wait_until,
)
from test_filed_query import spawns_a_child, waited_for

#: The record the clean-clone check writes, and the stage its announcement
#: names, as the suite's fixture declares them.
ARTIFACT = conftest.CLEAN_CLONE_RESULT
STAGE = conftest.VERIFYING_STAGE
SCHEMA = schema_validator.load_schema("clean-clone-result")

#: The record's three fields that say what the check tested, as the story and
#: the record's schema name them.
WHAT_WAS_TESTED = ("tree", "fingerprint", "runner_version")

COMMAND_KEY = suite_pass.COMMAND_KEY
TIMEOUT_KEY = suite_pass.TIMEOUT_KEY

#: The branch the repositories this module builds stand on.
BRANCH = conftest.BASE_BRANCH_FALLBACK


# --------------------------------------------------------------------------
# Repositories this module builds, and git's own answers about them
# --------------------------------------------------------------------------

#: Where these fixtures keep their record directories: beneath the root, under
#: names no harness would pick, so a fingerprint that left out the defaults
#: instead would leave out nothing here.
CONFIGURED = {"history_dir": "records/history", "runs_dir": "records/runs",
              "logs_dir": "records/logs"}
CONFIGURED_DIRECTORIES = tuple(CONFIGURED.values())

#: The directories a target that configures none of them has, each read from
#: where it is declared.
DEFAULT_DIRECTORIES = (harness_config.DEFAULT_HISTORY_DIR,
                       suite_pass.DEFAULT_RUNS_DIR,
                       harness_config.DEFAULT_LOGS_DIR)

#: What a target holds outside its record directories: a source file, a file
#: beside the record directories, and a file whose name begins as a record
#: directory's does without being inside it.
SOURCE = {
    "src/app.py": "print('hello')\n",
    "README.md": "a target\n",
    "records/notes.md": "beside the records\n",
    "records/history-of-the-project.md": "not a record\n",
}


def records_under(directories: tuple[str, ...]) -> dict[str, str]:
    history, runs, logs = directories
    return {
        f"{history}/story-001/story-history.jsonl": '{"event": "story-started"}\n',
        f"{runs}/story-001/state.json": "{}\n",
        f"{logs}/story-001.log": "what an agent said\n",
    }


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def an_executable(path: Path, text: str) -> Path:
    """The shell script `text` written at `path`, and the program that starts
    it as one word on this system, as a runner and a configured command are
    started."""
    write(path, text).chmod(0o755)
    return conftest.shell_program(path)


def a_repository(root: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        write(root / relative, text)
    conftest.init_repository(root)
    return root


def committed(repo: Path, files: dict[str, str | None], message: str) -> str:
    """Write `files` (deleting those mapped to None), commit, and return HEAD."""
    for relative, text in files.items():
        if text is None:
            (repo / relative).unlink()
        else:
            write(repo / relative, text)
    git_out(repo, "add", "-A")
    git_out(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git_out(repo, "rev-parse", "HEAD")


def tree_of(repo: Path, revision: str) -> str:
    return git_out(repo, "rev-parse", f"{revision}^{{tree}}")


def index_fingerprint(repo: Path, tree: str, directories: tuple[str, ...],
                      scratch: Path) -> str:
    """`tree` with `directories` left out, by git's own index.

    Read into a scratch index file, removed from it with `rm --cached` and
    written back with `write-tree`: the route a developer would take by hand,
    and not the function under test. The repository's own index is never
    opened, because the scratch file stands in for it.
    """
    environment = {**os.environ, "GIT_INDEX_FILE": str(scratch)}

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, text=True, check=True,
                              env=environment).stdout.strip()

    git("read-tree", tree)
    if directories:
        git("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", *directories)
    return git("write-tree")


def fingerprint(repo: Path, tree: str, config: dict | None = None) -> str | None:
    return suite_pass.fingerprint(
        repo, tree, target_root=repo,
        config=CONFIGURED if config is None else config)


def index_and_files(root: Path) -> tuple[bytes, dict[str, bytes]]:
    """The index as bytes, and every file of the working tree, ignored ones
    included — what a reader would find changed if anything wrote to either."""
    return (root / ".git" / "index").read_bytes(), tree_bytes(root)


# --------------------------------------------------------------------------
# The fingerprint
# --------------------------------------------------------------------------


@pytest.fixture
def repository(tmp_path) -> Path:
    return a_repository(tmp_path / "fingerprinted",
                        {**SOURCE, **records_under(CONFIGURED_DIRECTORIES)})


def test_trees_differing_only_inside_the_record_directories_share_a_fingerprint(
        repository):
    history, runs, logs = CONFIGURED_DIRECTORIES
    before = tree_of(repository, "HEAD")
    committed(repository, {
        f"{history}/story-002/story-history.jsonl": '{"event": "story-completed"}\n',
        f"{runs}/story-001/state.json": '{"status": "completed"}\n',
        f"{logs}/story-001.log": None,
    }, "the records moved and nothing else did")
    after = tree_of(repository, "HEAD")

    assert before != after
    assert fingerprint(repository, before) == fingerprint(repository, after)


#: Changes outside the record directories, each the smallest of its kind.
OUTSIDE = {
    "one-character-of-a-source-file": {"src/app.py": "print('hellp')\n"},
    "a-file-added": {"src/added.py": "added = True\n"},
    "a-file-removed": {"README.md": None},
    "a-file-beside-the-record-directories": {"records/notes.md": "moved\n"},
    "a-file-named-like-a-record-directory":
        {"records/history-of-the-project.md": "moved\n"},
}


@pytest.mark.parametrize("case", sorted(OUTSIDE))
def test_trees_differing_anywhere_else_have_different_fingerprints(
        repository, case):
    before = tree_of(repository, "HEAD")
    committed(repository, OUTSIDE[case], case)
    after = tree_of(repository, "HEAD")

    assert fingerprint(repository, before) != fingerprint(repository, after)


@pytest.mark.parametrize("config, directories", [
    pytest.param(CONFIGURED, CONFIGURED_DIRECTORIES, id="configured"),
    # Every default lies under one directory holding nothing else, so leaving
    # them out empties it — and git's own index drops an emptied directory.
    pytest.param({}, DEFAULT_DIRECTORIES, id="defaults"),
])
def test_the_fingerprint_is_the_tree_gits_own_index_writes_without_them(
        tmp_path, config, directories):
    repo = a_repository(tmp_path / "compared",
                        {**SOURCE, **records_under(directories)})
    tree = tree_of(repo, "HEAD")
    expected = index_fingerprint(repo, tree, directories,
                                 tmp_path / "scratch-index")

    assert expected != tree
    assert fingerprint(repo, tree, config) == expected


#: Places a record directory can be configured that are not strictly beneath
#: the target root.
NOT_BENEATH = {
    "the-root": ".",
    "the-roots-parent": "..",
    "beside-the-root": "../somewhere-else",
    "an-absolute-path-elsewhere": "/an/absolute/somewhere-else",
}


@pytest.mark.parametrize("case", sorted(NOT_BENEATH))
def test_a_record_directory_at_the_root_or_outside_it_leaves_nothing_out(
        repository, case):
    tree = tree_of(repository, "HEAD")
    nowhere_beneath = {key: NOT_BENEATH[case] for key in CONFIGURED}

    assert fingerprint(repository, tree, nowhere_beneath) == tree
    # The control: the same tree with the directories beneath the root.
    assert fingerprint(repository, tree) != tree


def test_one_directory_at_the_root_leaves_out_only_the_others(repository,
                                                              tmp_path):
    _history, runs, logs = CONFIGURED_DIRECTORIES
    tree = tree_of(repository, "HEAD")

    assert fingerprint(repository, tree, {**CONFIGURED, "history_dir": "."}) \
        == index_fingerprint(repository, tree, (runs, logs),
                             tmp_path / "scratch-index")


def test_computing_a_fingerprint_leaves_the_working_tree_and_its_index_alone(
        repository):
    """Asked of a tree holding a staged change, an unstaged one and an
    untracked file, so "as they were" is a state with something in it."""
    write(repository / "src" / "app.py", "print('staged')\n")
    git_out(repository, "add", "src/app.py")
    write(repository / "README.md", "unstaged\n")
    write(repository / "untracked.txt", "untracked\n")
    before = index_and_files(repository)

    assert fingerprint(repository, tree_of(repository, "HEAD")) is not None
    assert index_and_files(repository) == before

    # The control: git's own route to the same answer, taken on the real
    # index, is seen by the same reading.
    git_out(repository, "rm", "-r", "-q", "--cached", "--",
            CONFIGURED["history_dir"])
    assert index_and_files(repository) != before


def test_a_tree_git_cannot_read_has_no_fingerprint(repository):
    assert fingerprint(repository, "0" * 40) is None
    assert suite_pass.tree_of(repository, "no-such-revision") is None
    # And a readable one does, so the None above is about the tree.
    assert fingerprint(repository, tree_of(repository, "HEAD")) is not None


# --------------------------------------------------------------------------
# The record
# --------------------------------------------------------------------------

#: A runner this module installs, and the configured command naming it. The
#: suite is the runner asked with the command's own arguments; anything else
#: it is asked is a question about the runner itself.
#: The runner's script, and the program the suite command starts it by.
RUNNER_SCRIPT = "toolchain/run-suite"
RUNNER_REL = conftest.shell_program(Path(RUNNER_SCRIPT), write=False).as_posix()
SUITE_ARGUMENTS = ("--profile", "ci", "tests/")
TEST_COMMAND = " ".join((f"./{RUNNER_REL}", *SUITE_ARGUMENTS))
VERSION_LINE = "xyzzy-runner 9.8.7"

#: How long the record tests give a runner to answer its version: far longer
#: than the harness's own short bound, so what they assert is what the check
#: records rather than how fast this machine spawns a shell under a parallel
#: suite. The bound itself is held by the test of the version question below,
#: with a runner that never answers.
PATIENCE_SECONDS = 600.0


@pytest.fixture
def patient(monkeypatch):
    """The check's question about the runner's version, asked as it asks it
    but under `PATIENCE_SECONDS`."""
    real = suite_pass.runner_version

    def asked_patiently(directory, runner, timeout=None):
        return real(directory, runner, timeout=PATIENCE_SECONDS)

    monkeypatch.setattr(suite_pass, "runner_version", asked_patiently)


@dataclass
class Checked:
    """A target the clean-clone check can run in, and what its runner saw."""

    target: Path
    config: dict
    run_dir: Path
    tree_seen: Path
    fingerprint_seen: Path

    def check(self, config: dict | None = None) -> dict:
        story_coordinator.clean_clone_check(
            self.run_dir, self.target, config or self.config, ARTIFACT,
            stage_name=STAGE)
        return json.loads((self.run_dir / ARTIFACT).read_text(encoding="utf-8"))


def a_checked_target(target_root: Path, tmp_path: Path, *, suite_status: int = 0,
                     answers_its_version: bool = True) -> Checked:
    """The suite's sample target, with records committed under `CONFIGURED`,
    a runner that writes down what it was run against, and an uncommitted
    story for the check to commit into its clone.

    The runner, when it runs the suite, writes the tree of the clone's commit
    with `git rev-parse`, and that tree with the record directories left out
    by git's own index under a scratch index file, both outside the clone, so
    what the check recorded can be compared with what the clone held after the
    clone is gone.
    """
    seen = tmp_path / "seen-in-the-clone"
    seen.mkdir()
    tree_seen, fingerprint_seen = seen / "tree", seen / "fingerprint"
    scratch = seen / "scratch-index"
    # Written with forward slashes, as a POSIX shell reads a path on every
    # system.
    tree_at, fingerprint_at, scratch_at = (
        launching.posix_path(path) for path in (tree_seen, fingerprint_seen, scratch))
    answer = (f"echo '{VERSION_LINE}'\nexit 0\n" if answers_its_version
              else "exit 1\n")
    an_executable(target_root / RUNNER_SCRIPT, (
        "#!/bin/sh\n"
        f'if [ "$1" = "{SUITE_ARGUMENTS[0]}" ]; then\n'
        f"  git rev-parse 'HEAD^{{tree}}' > '{tree_at}'\n"
        f"  GIT_INDEX_FILE='{scratch_at}' git read-tree 'HEAD^{{tree}}'\n"
        f"  GIT_INDEX_FILE='{scratch_at}' git rm -r -q --cached --ignore-unmatch"
        f" -- {' '.join(CONFIGURED_DIRECTORIES)}\n"
        f"  GIT_INDEX_FILE='{scratch_at}' git write-tree > '{fingerprint_at}'\n"
        f"  exit {suite_status}\n"
        "fi\n" + answer))
    for relative, text in records_under(CONFIGURED_DIRECTORIES).items():
        write(target_root / relative, text)
    conftest.commit_setup(target_root, "records, and a runner that says what "
                                       "it ran against")
    write(target_root / "src" / "app.py", "print('the story')\n")
    run_dir = tmp_path / "checked-run"
    run_dir.mkdir()
    return Checked(target_root, {"test_command": TEST_COMMAND, **CONFIGURED},
                   run_dir, tree_seen, fingerprint_seen)


@pytest.mark.parametrize("suite_status", [0, 5])
def test_the_check_records_the_tree_it_tested_its_fingerprint_and_its_runner(
        target_root, tmp_path, patient, suite_status):
    """Recorded whenever the suite ran, whatever it exited: what the record
    says was tested is a fact about the run, and whether it may be published
    is decided later."""
    checked = a_checked_target(target_root, tmp_path, suite_status=suite_status)

    record = checked.check()

    assert record["ran"] is True
    assert record["exit_code"] == suite_status
    assert record["tree"] == checked.tree_seen.read_text(encoding="utf-8").strip()
    assert record["fingerprint"] == \
        checked.fingerprint_seen.read_text(encoding="utf-8").strip()
    # Something was left out: the target tracks files under its records.
    assert record["fingerprint"] != record["tree"]
    assert record["runner_version"] == VERSION_LINE
    assert schema_validator.validate(record, SCHEMA) == []


def test_a_runner_that_does_not_answer_its_version_is_recorded_without_one(
        target_root, tmp_path, patient):
    checked = a_checked_target(target_root, tmp_path, answers_its_version=False)

    record = checked.check()

    assert "runner_version" not in record
    assert record["tree"] == checked.tree_seen.read_text(encoding="utf-8").strip()
    assert record["fingerprint"] == \
        checked.fingerprint_seen.read_text(encoding="utf-8").strip()
    assert schema_validator.validate(record, SCHEMA) == []


#: A bound far shorter than the runner below takes to answer, which it never
#: does: a runner killed at it says nothing about how fast the machine is.
A_SHORT_BOUND = 0.5


def test_the_runners_version_is_the_first_line_it_prints_in_time_and_exiting_zero(
        tmp_path):
    answers = an_executable(tmp_path / "answers", (
        f"#!/bin/sh\necho '{VERSION_LINE}'\necho 'a second line'\n"))
    on_stderr = an_executable(tmp_path / "on-stderr", (
        f"#!/bin/sh\necho '{VERSION_LINE}' >&2\n"))
    fails = an_executable(tmp_path / "fails", (
        f"#!/bin/sh\necho '{VERSION_LINE}'\nexit 2\n"))
    never = an_executable(tmp_path / "never", "#!/bin/sh\nexec sleep 30\n")

    assert suite_pass.runner_version(tmp_path, str(answers),
                                     timeout=PATIENCE_SECONDS) == VERSION_LINE
    assert suite_pass.runner_version(tmp_path, str(on_stderr),
                                     timeout=PATIENCE_SECONDS) == VERSION_LINE
    assert suite_pass.runner_version(tmp_path, str(fails),
                                     timeout=PATIENCE_SECONDS) is None
    assert suite_pass.runner_version(tmp_path, str(never),
                                     timeout=A_SHORT_BOUND) is None
    assert suite_pass.runner_version(tmp_path,
                                     str(tmp_path / "not-there")) is None


def test_a_runner_that_never_answers_its_version_is_given_up_on_at_its_bound(
        tmp_path):
    """The version question's report of a runner that outlives its bound: no
    version, once the bound has been waited out, on every system.

    The runner is started as one word through `conftest.shell_program`, as the
    harness starts a verification runner, so this runs on Windows too, where
    the kill case below is kept off. What it asserts does not depend on the
    machine: no version comes back, the question waited out its bound rather
    than giving up sooner, and it came back before the runner's own sleep could
    end, which only a stop at the bound explains. The control is the same
    question put to a runner that answers, under the module's patience, which
    does come back with the version, so the None here is the bound's and not a
    runner the question could never read.
    """
    never = an_executable(tmp_path / "never-answers.sh",
                          f"#!/bin/sh\nsleep {LONGER_THAN_ANY_BOUND}\n")
    answers = an_executable(tmp_path / "answers.sh",
                            f"#!/bin/sh\necho '{VERSION_LINE}'\n")

    started = time.monotonic()
    version = suite_pass.runner_version(tmp_path, str(never),
                                        timeout=A_SHORT_BOUND)
    came_back_after = time.monotonic() - started

    assert version is None
    assert came_back_after >= A_SHORT_BOUND, (
        f"the question gave up after {came_back_after:.2f}s, before the "
        f"{A_SHORT_BOUND:g}s bound it was given")
    assert came_back_after < LONGER_THAN_ANY_BOUND, came_back_after
    # The control: the same question, put to a runner that answers.
    assert suite_pass.runner_version(tmp_path, str(answers),
                                     timeout=PATIENCE_SECONDS) == VERSION_LINE


# Kept off Windows: what reaches the runner's child is the process group the
# platform layer's process tree kills, which is its POSIX half. Its Windows
# half, a job object, has tests of its own in
# tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py, and
# the question's own report of a runner it stopped at its bound is checked on
# every system by the test above.
@conftest.posix_only(
    "process_tree",
    "the runner asked its version is killed as a process group, and its "
    "backgrounded child is asked after by its POSIX pid")
def test_the_version_questions_kill_reaches_what_the_runner_started(tmp_path):
    """A runner that never answers its version is killed with every process it
    started, not only itself.

    The runner is a command the target configured, and nothing says it reads
    its arguments: a wrapper that ignores them starts the suite again. This
    runner backgrounds a child that would outlive it and then never answers.
    The child's recorded pid is polled out of the process table, and the
    marker it would write after its sleep is read once with nothing waited
    for, since a child that finished its sleep leaves the table too and leaves
    the marker behind -- the idiom the dedupe query's kill case uses, with its
    fixture borrowed from its module and its helpers from conftest.

    What does not depend on the machine is asserted first: no version comes
    back, the question waited out its bound rather than giving up sooner, and
    it came back before the runner's own sleep could end, which only a kill
    explains. Two things the machine has to let happen are then reported
    through `machine_load` rather than failed on: the runner has to have
    backgrounded the child before the bound expired, and the question has to
    have come back inside the child's sleep, or the kill may have landed after
    the child had already written.

    The absence is controlled by the case below: the same child under a
    runner that answers, which nothing kills, is seen outliving it.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    runner = spawns_a_child(
        tmp_path / "killed", marker, name="never-answers",
        then=f"sleep {LONGER_THAN_ANY_BOUND}\n", child_pid=child_pid)

    started = time.monotonic()
    version = suite_pass.runner_version(tmp_path, str(runner),
                                        timeout=SPAWN_BOUND_SECONDS)
    came_back_after = time.monotonic() - started

    assert version is None
    assert came_back_after >= SPAWN_BOUND_SECONDS, (
        f"the question gave up after {came_back_after:.2f}s, before the "
        f"{SPAWN_BOUND_SECONDS:g}s bound it was given")
    # The runner sleeps this long before it would exit on its own, so a
    # question back sooner is one whose runner was killed.
    assert came_back_after < LONGER_THAN_ANY_BOUND, came_back_after

    pid = spawned_child_pid(child_pid)
    the_kill_landed_before_the_child_could_write(came_back_after)
    assert wait_until(lambda: not alive(pid)), (
        f"the child {pid} of the runner asked its version was still running "
        f"once the question had come back")
    # Gone from the table on its own does not say "killed": a child that
    # finished its sleep leaves too, writing its marker on the way out. The
    # marker is read once, now -- a child whose pid is gone writes nothing
    # later -- and the absence of both is what says it went with the group.
    assert not marker.exists(), (
        f"a child of the runner asked its version outlived it, though the "
        f"question came back inside the {CHILD_SLEEP_SECONDS:g}s it sleeps")


# Kept off Windows exactly where the kill case it controls is: it drives the
# same backgrounded child, asked after by its POSIX pid.
@conftest.posix_test_machinery(
    "tests/test_filed_query.py::spawns_a_child",
    "a child a POSIX shell backgrounds, asked after by its pid with signal 0")
def test_the_same_child_outlives_a_runner_that_answers_its_version(tmp_path):
    """The control for the absences above.

    The runner answers and exits, so nothing kills it, and the child it
    backgrounded is then still in the process table or already finished with
    its marker written: the exact negation of what the kill case asserts,
    which is a child gone with nothing written. The marker is then waited for,
    which is what a poll is for: a presence. Asked under the module's patience
    rather than the spawn bound, because this case is about a runner that
    answers, and one the bound caught would be killed rather than control
    anything.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    runner = spawns_a_child(
        tmp_path / "answers", marker, name="answers",
        then=f"echo '{VERSION_LINE}'\n", child_pid=child_pid)

    assert suite_pass.runner_version(tmp_path, str(runner),
                                     timeout=PATIENCE_SECONDS) == VERSION_LINE
    # Read rather than reported through `spawned_child_pid`: the runner ran to
    # its answer, so a pid it did not record is a failure and not a
    # precondition the machine withheld.
    pid = int(child_pid.read_text(encoding="utf-8").strip())
    assert alive(pid) or marker.exists(), (
        f"the child {pid} was gone with nothing written once its runner had "
        f"answered, which is what a group kill leaves and what this control "
        f"exists to show an answer does not")
    assert waited_for(marker, CHILD_PATIENCE_SECONDS), \
        "the child never writes its marker, so its absence above proves nothing"


def test_a_check_whose_suite_did_not_run_records_none_of_them(target_root,
                                                              tmp_path,
                                                              patient):
    checked = a_checked_target(target_root, tmp_path)
    # The control: on this target, the check that runs records all three.
    assert set(WHAT_WAS_TESTED) <= set(checked.check())

    record = checked.check({**checked.config, "verification_runner":
                            f"./{RUNNER_REL}-that-is-not-there"})

    assert record["ran"] is False
    assert set(WHAT_WAS_TESTED).isdisjoint(record)


def keys_anywhere(value) -> set[str]:
    """Every key of every object inside a record, however deeply it is held:
    the revert check embeds the shared runner's record in its own."""
    if isinstance(value, dict):
        return set(value).union(*(keys_anywhere(inner) for inner in value.values()))
    if isinstance(value, list):
        return set().union(*(keys_anywhere(inner) for inner in value))
    return set()


def test_the_revert_check_records_none_of_them(target_root, tmp_path, patient):
    """The revert check's run is not of the final tree — it reverts the
    stage's edits — so its record may not read as a pass of what a run
    pushes. The fresh-clone check is the only whole-suite run of the tree as
    it stands, so its record alone carries the three."""
    checked = a_checked_target(target_root, tmp_path)
    # The control: the key search finds the three in the clean-clone record.
    assert set(WHAT_WAS_TESTED) <= keys_anywhere(checked.check())

    baseline = story_coordinator.capture_stage_baseline(
        checked.run_dir, checked.target, "xyzzy-baseline", STAGE, ["src/"],
        accounted_for=set())
    write(checked.target / "src" / "app.py", "print('the stage's edit')\n")
    reverted = story_coordinator.revert_check(
        checked.run_dir, checked.target, checked.config,
        "xyzzy-revert-check.json", ("src/app.py",), baseline, stage_name=STAGE)

    assert reverted.result.ran is True
    record = json.loads((checked.run_dir / "xyzzy-revert-check.json").read_text(
        encoding="utf-8"))
    assert set(WHAT_WAS_TESTED).isdisjoint(keys_anywhere(record))


# --------------------------------------------------------------------------
# The publish, one condition at a time
# --------------------------------------------------------------------------


#: What the summary l5-run prints last says of a suite pass that was
#: published, and of one that was not: the clause that took the place of the
#: line the publish once printed on stderr.
PUBLISHED = "suite pass published"
NOT_PUBLISHED = "suite pass not published"


def told_of_the_suite_pass() -> bool | None:
    """What the run's summary, as it stands, says of the suite pass."""
    said = "\n".join(run_display.summary_lines(io.StringIO()))
    if NOT_PUBLISHED in said:
        return False
    if PUBLISHED in said:
        return True
    return None


@dataclass
class Scenario:
    """A repository whose push landed, a clean-clone record of exactly the
    files it pushed, and a command that records each question it is handed.

    Everything the publish is given is a field here, so a test changes one of
    them and publishes again; `reset` puts every one back.
    """

    root: Path
    bare: Path
    run_dir: Path
    command: Path
    journal: Path
    tested: str
    record: dict
    config: dict
    stages: list
    pushed: str = ""
    remote: str = "origin"
    landed: bool = True
    original: dict = field(default_factory=dict)
    #: What the last publish told the summary l5-run prints last: True where
    #: it says the pass was published, False where it says none was, None
    #: where it says nothing of one.
    told: bool | None = None

    def write_record(self, text: str | None = None) -> None:
        write(self.run_dir / ARTIFACT,
              json.dumps(self.record) if text is None else text)

    def change_record(self, change: Callable[[dict], None]) -> None:
        record = copy.deepcopy(self.record)
        change(record)
        self.write_record(json.dumps(record))

    def reset(self) -> None:
        for name, value in self.original.items():
            setattr(self, name, copy.deepcopy(value))
        self.write_record()

    def the_push(self) -> story_coordinator.BranchPush:
        if not self.remote:
            return story_coordinator.BranchPush(branch=BRANCH)
        return story_coordinator.BranchPush(
            remote=self.remote, branch=BRANCH,
            standing=story_coordinator.RemoteStanding(
                remote=self.remote, branch=BRANCH, local_tip=self.pushed,
                remote_tip=self.pushed if self.landed else ""))

    def asked(self) -> list[dict]:
        """Every question the command has been handed so far."""
        if not self.journal.is_file():
            return []
        return [json.loads(line) for line in
                self.journal.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    def publish(self) -> list[str]:
        """One publish through the coordinator, and the lines it said on
        stderr. What it told the summary l5-run prints last is left in
        `told`, read afresh for each publish."""
        run_display.forget()
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            returned = story_coordinator._publish_suite_pass(
                story_coordinator.RunState(story_id=STORY_ID, branch=BRANCH),
                self.root, self.config, self.stages, self.the_push(),
                self.remote, self.run_dir)
        assert returned is None
        self.told = told_of_the_suite_pass()
        return [line for line in said.getvalue().splitlines() if line.strip()]

    def push_files(self, files: dict[str, str | None], message: str) -> None:
        """Commit `files`, push the commit, and make it the push published."""
        self.pushed = committed(self.root, files, message)
        git_out(self.root, "push", "-q", "origin", BRANCH)


def a_scenario(tmp_path: Path, *, prelude: str = "",
               ending: str = "exit 0\n") -> Scenario:
    """The scenario, its command running `prelude` before it records the
    question and `ending` after."""
    root = a_repository(tmp_path / "published",
                        {**SOURCE, **records_under(CONFIGURED_DIRECTORIES)})
    bare = tmp_path / "published-remote.git"
    git_out(tmp_path, "init", "-q", "--bare", str(bare))
    git_out(root, "remote", "add", "origin", str(bare))
    git_out(root, "push", "-q", "origin", BRANCH)
    tested = git_out(root, "rev-parse", "HEAD")
    tree = tree_of(root, tested)

    journal = tmp_path / "pass-command" / "asked.jsonl"
    command = an_executable(
        tmp_path / "pass-command" / "record-the-pass.sh",
        "#!/bin/sh\n" + prelude
        + f'{{ cat; echo; }} >> "{launching.posix_path(journal)}"\n' + ending)
    scenario = Scenario(
        root=root, bare=bare, run_dir=root / CONFIGURED["runs_dir"] / STORY_ID,
        command=command, journal=journal, tested=tested,
        record={"ran": True, "command": TEST_COMMAND,
                "runner": f"./{RUNNER_REL}", "scope": [], "exit_code": 0,
                "tree": tree,
                "fingerprint": index_fingerprint(
                    root, tree, CONFIGURED_DIRECTORIES,
                    tmp_path / "scratch-index"),
                "runner_version": VERSION_LINE},
        config={**CONFIGURED, COMMAND_KEY: str(command)},
        stages=[{"name": STAGE, "clean_clone": {"result": ARTIFACT}}],
        pushed=tested)
    scenario.original = {name: copy.deepcopy(getattr(scenario, name))
                         for name in ("record", "config", "stages", "pushed",
                                      "remote", "landed")}
    scenario.write_record()
    return scenario


def test_a_landed_push_of_exactly_the_tested_files_hands_the_command_that_commit(
        tmp_path):
    scenario = a_scenario(tmp_path)

    said = scenario.publish()

    assert said == []
    assert scenario.told is True
    [question] = scenario.asked()
    assert question["commit"] == scenario.pushed
    assert question["commit"] == git_out(scenario.bare, "rev-parse",
                                         f"refs/heads/{BRANCH}")
    assert question["tree"] == tree_of(scenario.root, scenario.pushed)
    assert question["tested_tree"] == scenario.record["tree"]
    assert question["runner_version"] == VERSION_LINE
    assert question["story_id"] == STORY_ID
    assert question["remote"] == scenario.remote
    assert question["remote_url"] == git_out(scenario.root, "remote", "get-url",
                                             "--push", scenario.remote)


def test_a_push_differing_from_the_tested_files_only_in_records_is_published(
        tmp_path):
    """What the record directories are left out for: the harness writes them
    after its suite has run, so the tree it pushes is never the tree it tested,
    and the pass is still of exactly the files it pushed."""
    scenario = a_scenario(tmp_path)
    history, _runs, _logs = CONFIGURED_DIRECTORIES
    scenario.push_files(
        {f"{history}/story-001/story-history.jsonl": '{"event": "completed"}\n'},
        "the run's records, written after its suite ran")

    scenario.publish()

    [question] = scenario.asked()
    assert question["commit"] == scenario.pushed != scenario.tested
    assert question["tree"] != question["tested_tree"]
    assert question["tested_tree"] == scenario.record["tree"]


def test_runner_version_is_left_out_of_the_question_where_none_was_recorded(
        tmp_path):
    scenario = a_scenario(tmp_path)
    scenario.change_record(lambda record: record.pop("runner_version"))

    scenario.publish()

    [question] = scenario.asked()
    assert "runner_version" not in question


def test_no_command_configured_invokes_nothing_and_says_nothing(tmp_path):
    scenario = a_scenario(tmp_path)
    configured = scenario.config
    scenario.config = {key: value for key, value in configured.items()
                       if key != COMMAND_KEY}

    assert scenario.publish() == []
    assert scenario.told is None
    assert scenario.asked() == []

    # The control: the same scenario with the command configured, which says
    # in the summary that it published.
    scenario.config = configured
    assert scenario.publish() == []
    assert scenario.told is True
    assert len(scenario.asked()) == 1


def _no_remote(scenario: Scenario) -> None:
    scenario.remote = ""


def _push_did_not_land(scenario: Scenario) -> None:
    scenario.landed = False


def _no_declaration(scenario: Scenario) -> None:
    scenario.stages = [{"name": STAGE}]


def _record_missing(scenario: Scenario) -> None:
    (scenario.run_dir / ARTIFACT).unlink()


def _record_unreadable(scenario: Scenario) -> None:
    scenario.write_record("{ this is not a record")


def _record_not_an_object(scenario: Scenario) -> None:
    scenario.write_record("[]")


def _record(change: Callable[[dict], None]) -> Callable[[Scenario], None]:
    return lambda scenario: scenario.change_record(change)


def _other_files_pushed(scenario: Scenario) -> None:
    scenario.push_files({"src/app.py": "print('hellp')\n"},
                        "one character the check never tested")


def _bound(value: str) -> Callable[[Scenario], None]:
    def apply(scenario: Scenario) -> None:
        scenario.config = {**scenario.config, TIMEOUT_KEY: value}
    return apply


#: Each condition that refuses the publish, applied on its own to a scenario
#: that publishes without it.
REFUSING: dict[str, Callable[[Scenario], None]] = {
    "no-remote-resolved": _no_remote,
    "the-push-did-not-land": _push_did_not_land,
    "no-stage-declares-the-check": _no_declaration,
    "the-record-is-missing": _record_missing,
    "the-record-is-unreadable": _record_unreadable,
    "the-record-is-not-an-object": _record_not_an_object,
    "the-check-did-not-run": _record(lambda record: record.update(ran=False)),
    "the-suite-failed": _record(lambda record: record.update(exit_code=1)),
    "the-run-was-narrowed":
        _record(lambda record: record.update(scope=["tests/test_one_module.py"])),
    "the-record-carries-no-fingerprint":
        _record(lambda record: record.pop("fingerprint")),
    "the-pushed-tip-holds-other-files": _other_files_pushed,
    "the-bound-is-not-a-number": _bound("soon"),
    "the-bound-is-not-positive": _bound("0"),
}


@pytest.mark.parametrize("case", sorted(REFUSING))
def test_each_condition_on_its_own_publishes_nothing_and_says_so_once(
        tmp_path, case):
    scenario = a_scenario(tmp_path)
    # The control, on this same scenario: before the one change, it publishes,
    # which the summary says and stderr does not.
    assert scenario.publish() == []
    assert scenario.told is True
    assert len(scenario.asked()) == 1

    REFUSING[case](scenario)
    said = scenario.publish()

    assert len(said) == 1, said
    assert scenario.told is False
    assert len(scenario.asked()) == 1, "the command was invoked again"


def test_each_condition_says_a_reason_of_its_own(tmp_path):
    """One scenario, so every path and commit a reason could name is the same
    for each of them: reasons that differ differ because of the condition."""
    scenario = a_scenario(tmp_path)
    reasons = {}
    for case in sorted(REFUSING):
        scenario.reset()
        REFUSING[case](scenario)
        [reasons[case]] = scenario.publish()

    assert len(set(reasons.values())) == len(reasons), reasons
    assert scenario.asked() == []


def test_a_reused_record_is_published_wherever_the_record_it_copies_would_be(
        tmp_path):
    """A verification given an earlier passing run's record, rather than a run
    of its own, leaves the canonical record a copy of that run's with the
    place it was reused from added. The publication decides on it as it does
    on the record it copies: published where that one is, and refused by each
    condition that refuses that one."""
    scenario = a_scenario(tmp_path)
    reused_from = story_coordinator.retained_suite_result_file(ARTIFACT, STAGE, 1, 1)
    published: dict[tuple[str, bool], tuple[int, int, bool | None]] = {}
    for case in ["", *sorted(REFUSING)]:
        for reused in (False, True):
            scenario.reset()
            if reused:
                scenario.record = {**scenario.record, "reused_from": reused_from}
                scenario.write_record()
            if case:
                REFUSING[case](scenario)
            before = len(scenario.asked())
            said = scenario.publish()
            published[(case, reused)] = (len(scenario.asked()) - before,
                                         len(said), scenario.told)

    assert published[("", True)] == published[("", False)] == (1, 0, True)
    for case in sorted(REFUSING):
        assert published[(case, True)] == published[(case, False)] == \
            (0, 1, False), case


#: What the failing command says on stderr. This module's words, so a line
#: carrying them carries the command's own account of why.
COMMAND_WORDS = "xyzzy: the tracker refused this status"

#: The bound the slow command below is held to, and how long it would
#: otherwise sleep: far longer, so its kill says nothing about the machine.
PASS_BOUND = 1.5
SLEEPS_FOR = 30


def test_a_command_that_cannot_be_launched_is_one_line_and_nothing_else(
        tmp_path):
    scenario = a_scenario(tmp_path)
    missing = scenario.command.parent / "no-such-command"
    scenario.config = {**scenario.config, COMMAND_KEY: str(missing)}

    said = scenario.publish()

    assert len(said) == 1
    assert str(missing) in said[0]
    assert scenario.asked() == []


def test_a_command_that_exits_non_zero_is_reported_in_its_own_words_once(
        tmp_path):
    scenario = a_scenario(tmp_path,
                          ending=f"echo '{COMMAND_WORDS}' >&2\nexit 3\n")

    said = scenario.publish()

    assert len(said) == 1
    assert COMMAND_WORDS in said[0]
    # It was handed the question once, and nothing asked it again.
    assert len(scenario.asked()) == 1


def test_a_command_that_runs_past_its_bound_is_killed_and_reported(tmp_path):
    scenario = a_scenario(tmp_path, prelude=f"sleep {SLEEPS_FOR}\n")
    scenario.config = {**scenario.config, TIMEOUT_KEY: str(PASS_BOUND)}

    said = scenario.publish()

    assert len(said) == 1
    assert str(PASS_BOUND) in said[0]
    assert scenario.asked() == []


@pytest.mark.parametrize("outcome", ["published", "declined", "failed"])
def test_publishing_or_declining_to_writes_no_file(tmp_path, outcome):
    scenario = a_scenario(tmp_path, ending=("exit 3\n" if outcome == "failed"
                                            else "exit 0\n"))
    if outcome == "declined":
        REFUSING["the-suite-failed"](scenario)
    before = index_and_files(scenario.root)

    scenario.publish()

    assert index_and_files(scenario.root) == before


def test_that_reading_reports_a_file_written_and_an_index_changed(tmp_path):
    """The control for the test above: the same reading of the same scenario
    sees a file appear in the run directory, and sees the index change."""
    scenario = a_scenario(tmp_path)
    before = index_and_files(scenario.root)

    write(scenario.run_dir / "written-after-the-push.txt", "written\n")
    written = index_and_files(scenario.root)
    assert written != before

    git_out(scenario.root, "rm", "-r", "-q", "--cached", "--",
            CONFIGURED["history_dir"])
    assert index_and_files(scenario.root) != written


def test_the_pass_command_runs_through_the_item_commands_invocation(
        tmp_path, monkeypatch):
    """One invocation for both commands: the launch, the bound, the kill and
    the reading of the exit code are written once, and the item-update
    command still goes through them too."""
    scenario = a_scenario(tmp_path)
    seen: list[tuple[str, float, dict]] = []
    real = item_update.invoke

    def watching(command, timeout, question, target_root=None, **rest):
        seen.append((command, timeout, question))
        return real(command, timeout, question, target_root, **rest)

    monkeypatch.setattr(item_update, "invoke", watching)

    scenario.publish()
    [(command, timeout, question)] = seen
    assert command == str(scenario.command)
    assert timeout == suite_pass.DEFAULT_TIMEOUT_SECONDS
    assert question == scenario.asked()[0]

    answer = item_update.publish(
        "xyzzy-planned-from-item", STORY_ID, "a planned story",
        {item_update.COMMAND_KEY: str(scenario.command)}, scenario.root)
    assert answer.published is True, answer.reason
    assert [entry[0] for entry in seen] == [str(scenario.command)] * 2


# --------------------------------------------------------------------------
# A completed run
# --------------------------------------------------------------------------


#: The category the derived workflow's verifying stage routes a failed verdict
#: on. This module's own input, so the verdict below can name it.
ROUTE = "xyzzy-the-work"


def with_the_clean_clone_check(workflow: dict) -> dict:
    """The push module's workflow, its verifying stage declaring the check.

    The one declaration this module is about, added to a definition it did not
    write, so the fresh-clone run is made before each verification. A failed
    verdict routes back to the first stage, so a run can reach a second
    verification of the tree the first one judged.
    """
    derived = copy.deepcopy(workflow)
    verifying = next(stage for stage in derived["stages"]
                     if stage["name"] == STAGE)
    verifying["clean_clone"] = {"result": ARTIFACT}
    verifying.setdefault("schemas", {})[conftest.RETRY_GUIDANCE] = "retry-guidance"
    verifying.setdefault("on_failure", {})["retry_routing"] = {ROUTE: {
        "stage": derived["stages"][0]["name"],
        "when": "the behaviour the story asked for is missing"}}
    return derived


PUBLISHING_WORKFLOW = with_the_clean_clone_check(RUNS_WORKFLOW)


@pytest.fixture
def publishing_harness(tmp_path) -> Path:
    return conftest.materialize_workflow(
        PUBLISHING_WORKFLOW, tmp_path / "publishing-harness", rules=FIXTURE_RULES)


def questions(recorder) -> list[tuple[str, dict]]:
    """Each question the command was handed, with where the remote's branch
    pointed at that moment."""
    if not recorder.journal.is_file():
        return []
    return [(tip, json.loads(question)) for tip, question in
            (line.split("\t", 1) for line in
             recorder.journal.read_text(encoding="utf-8").splitlines())]


def a_publishing_run(tmp_path, harness, monkeypatch, capsys, name, *,
                     during=None, refusing: bool = False, runner_for=None):
    """One completed run of a target configuring a pass command that records
    what it is handed — and, where `refusing`, then exits saying it refused.
    `runner_for` builds the stage runner from the target's root, where the
    run's stages are to do something other than pass once."""
    recorder = an_item_command(tmp_path, name)
    # Configured as `a_target` configures its item command, started by naming
    # its shell, which Windows needs since it reads no script's first line.
    target = a_target(tmp_path, name,
                      configured={COMMAND_KEY: conftest.fake_command(recorder.path)})
    recorder.install(target)
    if refusing:
        script = recorder.path.read_text(encoding="utf-8")
        assert script.endswith("exit 0\n")
        recorder.path.write_text(
            script[:-len("exit 0\n")] + f"echo '{COMMAND_WORDS}' >&2\nexit 3\n",
            encoding="utf-8")
    ran = a_completed_run(target, harness, monkeypatch, capsys, during=during,
                          runner=runner_for(target.root) if runner_for else None)
    return ran, recorder


def test_a_completed_run_hands_the_command_the_commit_its_remote_now_holds(
        tmp_path, publishing_harness, monkeypatch, capsys):
    ran, recorder = a_publishing_run(tmp_path, publishing_harness, monkeypatch,
                                     capsys, "published")
    run_display.finish(ran.code)
    summary = "\n".join(conftest.printed_summary(capsys.readouterr().out))
    root = ran.target.root

    assert ran.code == 0
    record = json.loads((ran.target.run_dir / ARTIFACT).read_text(encoding="utf-8"))
    assert record["ran"] is True and record["exit_code"] == 0
    [(remote_tip, question)] = questions(recorder)
    assert question["commit"] == ran.target.tip() == ran.target.remote_tip()
    assert remote_tip == question["commit"], \
        "the remote did not hold the commit when the command was handed it"
    assert question["tree"] == tree_of(root, question["commit"])
    assert question["tested_tree"] == record["tree"]
    assert question.get("runner_version") == record.get("runner_version")
    assert question["story_id"] == STORY_ID
    assert question["remote"] == ran.target.remote
    assert suite_pass.fingerprint(
        root, question["tree"], target_root=root,
        config=harness_config.load_config(root)) == record["fingerprint"]
    # Said in the summary l5-run prints last — published, beside the commit
    # the remote holds and the remote — not on stderr, and written nowhere.
    assert PUBLISHED in summary and NOT_PUBLISHED not in summary
    assert question["commit"][:12] in summary and question["remote"] in summary
    assert [line for line in ran.err.splitlines()
            if question["tree"] in line] == []
    assert tree_bytes(root) == ran.watch.files_after


#: A verdict failing the work on the route the derived workflow declares, and
#: the guidance it is written with — the suite's own shapes, retargeted.
FAILED_ONCE = {**HUB_FAILED, "retry_target": ROUTE}


class FailsItsFirstVerdict(InspectionRunner):
    """The inspection module's runner, whose first verdict fails the work and
    routes it back to the writing stage.

    The writing stage writes the same source on both of its turns, so the
    second verification judges a tree with the fingerprint of the tree the
    first one's passing run tested — the tree a reuse is for.
    """

    def __call__(self, prompt, *, stage, cwd=None, **rest):
        first_verdict = stage == STAGE and STAGE not in self.calls
        result = super().__call__(prompt, stage=stage, cwd=cwd, **rest)
        if first_verdict:
            write(self.run_dir / conftest.VERIFICATION_RESULT,
                  json.dumps(FAILED_ONCE))
            write(self.run_dir / conftest.RETRY_GUIDANCE, json.dumps(HUB_GUIDANCE))
        return result


def test_a_completed_run_whose_final_verification_reused_a_pass_publishes_it(
        tmp_path, publishing_harness, monkeypatch, capsys):
    """The pass the final verification was given is the earlier run's, reused
    for the same tree, and it is published for the pushed commit exactly as a
    run made for that verification would have been. The control is the
    completed run above, whose one verification was given a run of its own."""
    ran, recorder = a_publishing_run(tmp_path, publishing_harness, monkeypatch,
                                     capsys, "reused",
                                     runner_for=FailsItsFirstVerdict)
    root = ran.target.root
    run_dir = ran.target.run_dir
    history = json.loads((run_dir / "execution-history.json").read_text(
        encoding="utf-8"))

    assert ran.code == 0, ran.err
    assert [entry["stage"] for entry in history
            if entry["event"] == "stage-started"].count(STAGE) == 2
    # One run made, before the first verification; the second reused it.
    assert [entry["stage"] for entry in history
            if entry["event"] == "suite-rerun-started"] == [STAGE]
    record = json.loads((run_dir / ARTIFACT).read_text(encoding="utf-8"))
    assert record["reused_from"] == story_coordinator.retained_suite_result_file(
        ARTIFACT, STAGE, 1, 1)
    assert record["ran"] is True and record["exit_code"] == 0
    [(remote_tip, question)] = questions(recorder)
    assert question["commit"] == ran.target.tip() == ran.target.remote_tip()
    assert remote_tip == question["commit"]
    assert question["tree"] == tree_of(root, question["commit"])
    assert question["tested_tree"] == record["tree"]
    assert question.get("runner_version") == record.get("runner_version")
    assert suite_pass.fingerprint(
        root, question["tree"], target_root=root,
        config=harness_config.load_config(root)) == record["fingerprint"]


def test_a_completed_run_whose_push_did_not_land_publishes_nothing(
        tmp_path, publishing_harness, monkeypatch, capsys):
    """The control is the test above: the same run whose push landed."""
    ran, recorder = a_publishing_run(
        tmp_path, publishing_harness, monkeypatch, capsys, "not-landed",
        during=lambda patch: a_stand_in_push(patch, tmp_path, "not-landed"))

    assert ran.code == 0
    assert ran.watch.push.landed is False
    assert questions(recorder) == []


def test_a_command_that_refuses_changes_neither_the_exit_status_nor_the_tree(
        tmp_path, publishing_harness, monkeypatch, capsys):
    ran, recorder = a_publishing_run(tmp_path, publishing_harness, monkeypatch,
                                     capsys, "refused", refusing=True)

    assert ran.code == 0
    assert json.loads((ran.target.run_dir / "state.json").read_text(
        encoding="utf-8"))["status"] == "completed"
    assert len(questions(recorder)) == 1
    assert len([line for line in ran.err.splitlines()
                if COMMAND_WORDS in line]) == 1
    assert tree_bytes(ran.target.root) == ran.watch.files_after
