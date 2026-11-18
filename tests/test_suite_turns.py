"""Independent validation for story-241: runs of one repository run their
whole suites side by side.

Until story-241 a run took an exclusive turn at the machine before each of its
whole-suite runs, so two runs of one repository ran their suites one after the
other and the later one waited. The turn is gone: every whole-suite run starts
when its run reaches it, and suites of one repository share the machine's
cores. This module keeps the path the turn's validation had, because
`.harness/docs/ARCHITECTURE.md` names it, and holds the new subject:

  * **two runs of one repository, side by side.** Driven for real, in two
    processes, against two worktrees of one constructed repository whose
    configured test command records the interval it ran and holds until it has
    seen another run's command running beside it. What is asserted is what the
    command itself recorded, never the runs' events: the first run's declared
    suite run saw the second run's running, and the two intervals overlap.
    When suites take turns, the first command never sees another, holds for
    its whole ceiling — a limit that only stops a hang — and the test fails
    naming that limit. It is not reported inconclusive, because by then the
    second run has been seen finishing the stage its suite run follows.

  * **a lock an older harness left.** A run whose whole-suite runs come while
    the lock file an older version kept beside the worktrees is held by
    something else runs those suites without waiting, and leaves that file as
    it found it: the same inode, the same bytes, still held. A run of an older
    harness may be holding it, so nothing writes it, replaces it or deletes
    it. No entry in the run's history and no duration record it leaves
    carries a wait for the suite.

  * **the retired setting.** A configuration still setting the key that
    bounded the wait, or the minute bound that key replaced, is refused at
    pre-flight by the refusal of keys the harness does not read, naming the
    key, with no run directory, branch or worktree created and no agent
    invoked. Neither key is declared by the configuration schema or set by
    this repository's configuration or the template, and the run's event
    vocabulary declares neither the wait's kind nor its field.

  * **what the turn never touched.** The configured command runs exactly as
    configured and still reads the machine's core count, and no module under
    `orchestration/` names the worker-count option.

Every absence asserted here sits beside a demonstration that it can fail:

  * "the two declared suite runs overlap" is read by a reading shown reporting
    a constructed pair that does and nothing in a pair that does not;
  * "the old lock file is as it was" sits beside the same comparison over the
    same file once something has written to it, which it reports;
  * "no history entry or duration record carries a wait" sits beside an entry
    of the retired kind and a record carrying the wait's field, which the
    same reading reports;
  * "no lock file was made beside the worktrees" sits beside the same reading
    over a worktree root with one planted, which it reports;
  * "a configuration setting a retired key is refused" sits beside the same
    fixture with no such key, which runs, creates its branch and invokes its
    agents;
  * "neither key is declared or set" and "the vocabulary declares neither the
    kind nor the field" sit beside the same readings over the shipped texts
    with each planted back, which they report;
  * "no orchestration module names the option" sits beside a planted module
    that does, which the same scan reports.

The wall clock is read here for preconditions and for one ceiling. A process
has to have started its command, and the second run has to have finished the
stage its suite run follows, before anything can be asked about whether the
two ran side by side; a precondition the machine did not let the run reach is
reported through `machine_load.inconclusive`. The recording command's ceiling
is the floor under a hang and nothing else: reaching it fails, naming it.
"""
from __future__ import annotations

import ast
import contextlib
import fcntl
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

import conftest
import harness_config
import machine_load
import schema_validator
import story_coordinator
import worktrees
from test_an_operation_announces_what_it_has_taken_before import duration_records
from test_coordinator_runs_the_suite import (
    DECLARING, SUITE_ARTIFACT, WORKFLOW, build_suite_target, drive, history_of,
    materialize, record_of,
)
from test_self_routing_retry import build_target, write
from test_suite_parallelism import worker_count

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
ORCHESTRATION = REPO_ROOT / "orchestration"

RERUN_STARTED = "suite-rerun-started"

#: The kind of history entry the turn's wait was recorded under. Retired by
#: this story and declared nowhere since, so it is spelled here: what is
#: asserted is that no run writes it and the run's vocabulary declares it no
#: longer.
RETIRED_KIND = "suite-turn-waited"

#: The field a wait for the suite was carried in. Read from the coordinator,
#: which still declares it — and so does the duration log's schema — because
#: the stage records written while runs took turns carry it and the whole-run
#: total reads it there. What is asserted is that no run writes it now, and
#: that the run's own event vocabulary no longer declares it.
WAIT_FIELD = story_coordinator.SUITE_WAIT_FIELD

#: The key that bounded the wait, and the minute bound it replaced in
#: story-190. A configuration still carrying either is refused rather than
#: read.
RETIRED_KEYS = ("suite_turn_wait_suite_runs", "suite_turn_wait_minutes")

#: The lock file an older version of the harness kept beside a repository's
#: worktrees, named here because the constant that named it went with the turn.
#: A run of an older harness may still hold one, which is why this version
#: neither opens it nor deletes it.
OLDER_HARNESS_LOCK = "suite.lock"

#: How long a test waits for a precondition — a process to have started its
#: command, a run to have finished the stage before its suite run, two runs
#: to have finished. A precondition and not the question: a run that has not
#: got there is reported through `machine_load`, not failed.
PRECONDITION_SECONDS = 180

#: How long the recording command holds if it never sees another run's command
#: beside it and nothing releases it. The floor under a hang and nothing else:
#: a command that reaches it records that it ran alone, and the test reading
#: that record fails naming this limit. Well past the precondition above, so
#: a second run the machine let reach its suite run has had the time to start
#: its command.
HOLD_CEILING_SECONDS = 600


# --------------------------------------------------------------------------
# Reading events
# --------------------------------------------------------------------------


def entries_of(run_dir: Path) -> list[dict]:
    """The run's structured history; a run that has written no event yet has
    an empty one."""
    if not (run_dir / "execution-history.json").is_file():
        return []
    return history_of(run_dir)


def kinds_of(run_dir: Path) -> list[str]:
    return [entry["event"] for entry in entries_of(run_dir)]


def carrying_a_wait(entries: list[dict]) -> list[dict]:
    """Every history entry or duration record in `entries` that records a
    wait for the suite: one of the retired kind, or one carrying the wait's
    field."""
    return [entry for entry in entries
            if entry.get("event") == RETIRED_KIND or WAIT_FIELD in entry]


def config_of(target: Path) -> dict:
    return harness_config.load_config(target)


def configure_key(target: Path, key: str, value: str) -> None:
    """Set one key in a built target's configuration and commit it, so the
    run starts from a tree it can account for."""
    config = target / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + f"{key}: {value}\n",
                      encoding="utf-8")
    conftest.commit_setup(target, f"the configured {key}")


def files_beside_the_worktrees(target: Path) -> list[str]:
    """Every plain file directly in the directory a target's worktrees are cut
    under. The worktrees are directories, so a file here is something a run
    left beside them — which is where a lock taken per repository would sit."""
    root = worktrees.worktree_root(target, config_of(target))
    if not root.is_dir():
        return []
    return sorted(path.name for path in root.iterdir() if path.is_file())


# --------------------------------------------------------------------------
# The fixture target for in-process runs: the suite-run module's, unchanged
# --------------------------------------------------------------------------


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    return materialize(WORKFLOW, tmp_path / "suite-share-harness")


@pytest.fixture
def make_target(tmp_path: Path):
    def make(name: str, **kwargs) -> Path:
        return build_suite_target(tmp_path / name, **kwargs)
    return make


# --------------------------------------------------------------------------
# Two runs of one repository: the intervals the command itself recorded
# --------------------------------------------------------------------------

#: The command the two-process fixture configures. It records when it started,
#: then holds until it has seen another command that has been running at some
#: moment since it started — still running, or ended after this one began —
#: or until the release file appears, or until its ceiling. It records the pid
#: it saw beside it, or None where it saw none, and prints its own pid so the
#: record the coordinator writes for it can be matched to what it recorded.
#: Each file is written under another name and renamed into place, so nothing
#: reading the directory meets one half written.
RECORDING_COMMAND = '''\
"""The target's whole suite: records its interval, and holds until it has
seen another run's suite command running beside it."""
import json
import os
import pathlib
import sys
import time

intervals = pathlib.Path(sys.argv[1])
release = pathlib.Path(sys.argv[2])
ceiling = float(sys.argv[3])
pid = os.getpid()


def write_in_place(path, text):
    staged = path.with_name(path.name + ".partial")
    staged.write_text(text, encoding="utf-8")
    staged.replace(path)


def ran_beside(started):
    for marker in intervals.glob("*.started"):
        other = int(marker.stem)
        if other == pid:
            continue
        ended = intervals / f"{other}.json"
        if not ended.exists():
            return other
        if json.loads(ended.read_text(encoding="utf-8"))["end"] > started:
            return other
    return None


started = time.time()
write_in_place(intervals / f"{pid}.started", str(started))
beside = ran_beside(started)
while beside is None and not release.exists() and time.time() - started < ceiling:
    time.sleep(0.05)
    beside = ran_beside(started)
ended = time.time()
write_in_place(intervals / f"{pid}.json", json.dumps({
    "pid": pid, "start": started, "end": ended, "beside": beside,
    "argv": sys.argv, "cwd": os.getcwd(),
}))
print(f"recorded by pid {pid}")
sys.exit(0)
'''

#: One coordinator run in a process of its own. The fake runner writes each
#: stage's required artifacts off the loaded workflow's own declarations, by
#: the schema each is declared under, so no artifact name is written here.
#: Once a stage's artifacts are written it leaves a marker naming the story and
#: the stage, which is how the test knows a run has finished the stage its
#: suite run follows without reading the run's events.
DRIVER = '''\
"""Drive one story through the coordinator with a fake runner, and exit as it did."""
import json
import sys
from pathlib import Path

orchestration, harness, target, story_id, markers = sys.argv[1:6]
sys.path.insert(0, orchestration)

import harness_config
import story_coordinator
from agent_runner import AgentResult

config = harness_config.load_config(Path(target))
workflow = json.loads((Path(harness) / "workflows" / f"{config['workflow']}.json")
                      .read_text(encoding="utf-8"))
PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}


def runner(prompt, *, stage, run_dir, **_ignored):
    declaration = next(s for s in workflow["stages"] if s["name"] == stage)
    schemas = declaration.get("schemas", {})
    for artifact in story_coordinator.required_artifacts(declaration):
        path = Path(run_dir) / artifact
        schema = schemas.get(artifact)
        if schema == "changed-files":
            payload = {"modified": [], "created": [], "deleted": []}
        elif schema == "verification-result":
            payload = PASS
        elif schema == "test-results":
            payload = {"tests_written": 1}
        else:
            path.write_text(f"{artifact} written by {stage}\\n", encoding="utf-8")
            continue
        path.write_text(json.dumps(payload, indent=2) + "\\n", encoding="utf-8")
    (Path(markers) / f"{story_id}.{stage}").write_text("done\\n", encoding="utf-8")
    return AgentResult(ok=True, result_text=f"{stage} done")


sys.exit(story_coordinator.run_story(story_id, Path(harness), Path(target), runner))
'''

FIRST_STORY = "story-001"
SECOND_STORY = "story-002"


def story_text(story_id: str) -> str:
    return conftest.STORY.replace(f"id: {FIRST_STORY}", f"id: {story_id}")


class TwoRuns:
    """One constructed repository, two story artifacts, and the files the two
    processes and their command write."""

    def __init__(self, tmp_path: Path):
        self.intervals = tmp_path / "intervals"
        self.intervals.mkdir()
        self.markers = tmp_path / "markers"
        self.markers.mkdir()
        self.release = tmp_path / "release"
        self.driver = tmp_path / "drive_run.py"
        self.driver.write_text(DRIVER, encoding="utf-8")
        self.harness = materialize(WORKFLOW, tmp_path / "two-run-harness")
        command = shlex.join([sys.executable, "record.py", str(self.intervals),
                              str(self.release), str(HOLD_CEILING_SECONDS)])
        self.target = build_target(tmp_path / "two-run-target",
                                   workflow=WORKFLOW["name"],
                                   test_command=command)
        write(self.target / "record.py", RECORDING_COMMAND)
        write(self.target / ".harness" / "stories" / f"{SECOND_STORY}.yaml",
              story_text(SECOND_STORY))
        conftest.commit_setup(self.target, "the recording suite and a second story")
        self.logs = tmp_path / "logs"
        self.logs.mkdir()
        self.processes: dict[str, subprocess.Popen] = {}
        self.outputs: list = []

    def start(self, story_id: str) -> subprocess.Popen:
        out = open(self.logs / f"{story_id}.out", "w", encoding="utf-8")
        self.outputs.append(out)
        process = subprocess.Popen(
            [sys.executable, str(self.driver), str(ORCHESTRATION),
             str(self.harness), str(self.target), story_id, str(self.markers)],
            stdout=out, stderr=subprocess.STDOUT, cwd=self.target)
        self.processes[story_id] = process
        return process

    def output(self, story_id: str) -> str:
        return (self.logs / f"{story_id}.out").read_text(encoding="utf-8")

    def run_dir(self, story_id: str) -> Path:
        return conftest.run_dir_for(self.target, story_id)

    def finished_stage(self, story_id: str, stage: str) -> bool:
        return (self.markers / f"{story_id}.{stage}").exists()

    def started_pids(self) -> list[int]:
        return sorted(int(path.stem) for path in self.intervals.glob("*.started"))

    def intervals_recorded(self) -> dict[int, dict]:
        recorded = {}
        for path in self.intervals.glob("*.json"):
            entry = json.loads(path.read_text(encoding="utf-8"))
            recorded[entry["pid"]] = entry
        return recorded

    def kill_all(self) -> None:
        for process in self.processes.values():
            if process.poll() is None:
                process.kill()
                process.wait()
        for out in self.outputs:
            out.close()


def wait_for(condition, what: str, *, processes=()) -> None:
    """Poll for a precondition; report inconclusive if the machine did not let
    the run reach it, and fail if a process the precondition depends on exited
    before it was met."""
    deadline = time.monotonic() + PRECONDITION_SECONDS
    while time.monotonic() < deadline:
        if condition():
            return
        for story_id, process in processes:
            if process.poll() is not None and not condition():
                pytest.fail(f"the run of {story_id} exited {process.returncode} "
                            f"before {what}")
        time.sleep(0.1)
    machine_load.inconclusive(what)


def wait_out_a_hang(condition, what: str, limit: float) -> None:
    """Poll for something only a hang can keep from happening, and fail
    naming `limit` if it never does. Never inconclusive: what is waited on
    here is bounded by a ceiling of its own that is shorter than `limit`."""
    deadline = time.monotonic() + limit
    while not condition():
        if time.monotonic() >= deadline:
            pytest.fail(f"{what} had not happened after {limit:g}s, which only "
                        f"a hang explains")
        time.sleep(0.1)


def interval_of(record: dict, recorded: dict[int, dict]) -> dict:
    """The interval the command recorded for the run a record describes,
    matched by the pid the command printed into the record's tail."""
    for token in record["output_tail"].split():
        if token.isdigit() and int(token) in recorded:
            return recorded[int(token)]
    raise AssertionError(f"no recorded interval matches {record['output_tail']!r}")


def overlapping(intervals: list[dict]) -> list[tuple[dict, dict]]:
    """Every pair of intervals that were running at the same moment."""
    found = []
    ordered = sorted(intervals, key=lambda entry: entry["start"])
    for index, earlier in enumerate(ordered):
        for later in ordered[index + 1:]:
            if later["start"] < earlier["end"]:
                found.append((earlier, later))
    return found


@pytest.fixture
def two_runs(tmp_path: Path):
    runs = TwoRuns(tmp_path)
    try:
        yield runs
    finally:
        runs.release.touch()
        runs.kill_all()


def test_two_runs_of_one_repository_run_their_suites_at_the_same_moment(two_runs):
    """The central claim, from what the command recorded.

    The first run is started and its declared suite run's command is seen
    holding. The second is started and seen finishing the stage its own
    declared suite run follows. Then the first command's record is read: it
    must have seen a second command running beside it rather than holding for
    its whole ceiling, and when suites take turns that is exactly what it
    cannot see, because the second run's command is waiting for the first's
    to end. The release then lets every later command through without
    holding, both runs finish, and every interval the command recorded is
    matched to the record the coordinator wrote for it: the two runs'
    declared suite runs were running at the same moment.
    """
    first = two_runs.start(FIRST_STORY)
    wait_for(lambda: len(two_runs.started_pids()) >= 1,
             "the first run started its suite command",
             processes=[(FIRST_STORY, first)])
    [held] = two_runs.started_pids()

    second = two_runs.start(SECOND_STORY)
    wait_for(lambda: two_runs.finished_stage(SECOND_STORY, DECLARING),
             "the second run finished the stage its suite run follows",
             processes=[(FIRST_STORY, first), (SECOND_STORY, second)])

    # The moment that decides it. The held command ends as soon as it has
    # seen another beside it, or at its own ceiling having seen none; this
    # wait is longer than that ceiling, so only a hang outlasts it.
    wait_out_a_hang(lambda: held in two_runs.intervals_recorded(),
                    "the first run's suite command ending",
                    HOLD_CEILING_SECONDS + PRECONDITION_SECONDS)
    first_record = two_runs.intervals_recorded()[held]
    assert first_record["beside"] is not None, (
        f"the first run's suite command held for its whole "
        f"{HOLD_CEILING_SECONDS}s ceiling and no other run's suite command ran "
        f"beside it, though the second run had finished the stage its suite "
        f"run follows: the two runs' suites ran one after the other")

    two_runs.release.touch()
    wait_for(lambda: first.poll() is not None and second.poll() is not None,
             "both runs finished after the release")
    assert first.returncode == 0, two_runs.output(FIRST_STORY)
    assert second.returncode == 0, two_runs.output(SECOND_STORY)

    recorded = two_runs.intervals_recorded()
    by_run = {}
    for story_id in (FIRST_STORY, SECOND_STORY):
        run_dir = two_runs.run_dir(story_id)
        by_run[story_id] = {
            artifact: interval_of(record_of(run_dir, artifact), recorded)
            for artifact in (SUITE_ARTIFACT, conftest.CLEAN_CLONE_RESULT)}
        for artifact in (SUITE_ARTIFACT, conftest.CLEAN_CLONE_RESULT):
            record = record_of(run_dir, artifact)
            assert record["ran"] is True and record["exit_code"] == 0, record

    # Every whole-suite run either coordinator announced left one interval,
    # and every interval the command recorded belongs to one of them.
    every_interval = [interval for intervals in by_run.values()
                      for interval in intervals.values()]
    announced = sum(kinds_of(two_runs.run_dir(story)).count(RERUN_STARTED)
                    for story in (FIRST_STORY, SECOND_STORY))
    assert len(every_interval) == len(recorded) == announced

    # The held command is the first run's declared suite run, and what it saw
    # beside it is the second run's: the two were running at the same moment.
    declared = [by_run[story][SUITE_ARTIFACT] for story in (FIRST_STORY, SECOND_STORY)]
    assert declared[0]["pid"] == held
    assert first_record["beside"] == declared[1]["pid"]
    assert overlapping(declared) != []

    # Neither run recorded a wait for the suite, and neither left a lock
    # beside the repository's worktrees.
    for story_id in (FIRST_STORY, SECOND_STORY):
        assert carrying_a_wait(entries_of(two_runs.run_dir(story_id))) == []
    assert files_beside_the_worktrees(two_runs.target) == []


def test_the_overlap_reading_reports_a_constructed_pair_that_does_overlap():
    """The control for the reading above, constructed rather than argued: a
    pair that overlaps is reported and a pair that only touches is not."""
    apart = [{"start": 0.0, "end": 1.0}, {"start": 1.0, "end": 2.0}]
    together = [{"start": 0.0, "end": 2.0}, {"start": 1.0, "end": 3.0}]
    assert overlapping(apart) == []
    assert overlapping(together) == [(together[0], together[1])]


def test_the_wait_reading_reports_an_entry_or_a_record_that_carries_one():
    """The control for "no entry or record carries a wait": an entry of the
    retired kind and a duration record carrying the wait's field are each
    reported, and the ordinary suite-run entry and duration record beside
    them are not."""
    plain_entry = {"event": RERUN_STARTED, "message": "re-running the suite"}
    plain_record = {"story_id": FIRST_STORY, "operation": DECLARING,
                    "duration_seconds": 12.5, "timestamp": "2026-11-17 04:32:00"}
    assert carrying_a_wait([plain_entry, plain_record]) == []

    waited = {"event": RETIRED_KIND, "message": "waiting for the suite"}
    recorded = {**plain_record, WAIT_FIELD: 30.0}
    assert carrying_a_wait([plain_entry, waited, plain_record, recorded]) == [
        waited, recorded]


def test_the_reading_beside_the_worktrees_reports_a_file_left_there(make_target):
    """The control for "no lock file was made beside the worktrees": a file
    planted where a per-repository lock would sit is reported, and a worktree
    directory beside it is not."""
    target = make_target("planted-beside")
    root = worktrees.worktree_root(target, config_of(target))
    (root / "a-worktree").mkdir(parents=True)
    assert files_beside_the_worktrees(target) == []
    (root / OLDER_HARNESS_LOCK).write_text("", encoding="utf-8")
    assert files_beside_the_worktrees(target) == [OLDER_HARNESS_LOCK]


# --------------------------------------------------------------------------
# A lock an older harness left beside the worktrees is neither waited on,
# opened nor deleted
# --------------------------------------------------------------------------


@contextlib.contextmanager
def holding(lock_path: Path):
    """Hold the exclusive lock at `lock_path` for the block, in this process,
    as a run of an older harness holding its turn would."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield handle


def is_held(lock_path: Path) -> bool:
    """Whether some open file description holds the exclusive lock at the
    path — probed with a handle of its own, released on the way out."""
    with open(lock_path, "a", encoding="utf-8") as probe:
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        return False


def as_found(path: Path) -> tuple[int, bytes]:
    """What identifies a file as the one that was there: the inode the path
    names and the bytes it holds."""
    return path.stat().st_ino, path.read_bytes()


#: What an older harness's turn wrote into its lock file: the holder's pid and
#: the moment. Written here so the comparison below compares a file that holds
#: something rather than an empty one.
OLDER_STAMP = "4242 1763300000.0\n"


def test_a_run_ignores_a_lock_an_older_harness_holds_beside_the_worktrees(
        make_target, harness_root):
    """The run's whole-suite runs start while the file is held by something
    else, so no wait was taken on it; and afterwards the path names the same
    inode with the same bytes and is still held, so nothing opened it to
    write, replaced it, or deleted it."""
    target = make_target("older-lock")
    lock = worktrees.worktree_root(target, config_of(target)) / OLDER_HARNESS_LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(OLDER_STAMP, encoding="utf-8")

    with holding(lock):
        before = as_found(lock)
        code, runner, run_dir = drive(target, harness_root)
        assert is_held(lock) is True
        after = as_found(lock)

    assert code == 0, runner.calls
    for artifact in (SUITE_ARTIFACT, conftest.CLEAN_CLONE_RESULT):
        record = record_of(run_dir, artifact)
        assert record["ran"] is True and record["exit_code"] == 0, record
    assert kinds_of(run_dir).count(RERUN_STARTED) == 2
    assert after == before

    # No wait was recorded either, in the run's history or in the duration
    # records it left for later runs to estimate from — which it did leave,
    # so the reading has something to read.
    assert carrying_a_wait(entries_of(run_dir)) == []
    records = duration_records(target)
    assert records, "the run left no duration record to read"
    assert carrying_a_wait(records) == []


def test_the_comparison_reports_a_lock_file_something_wrote_to(make_target):
    """The control for "the same inode with the same bytes": the same reading,
    over the same file once something has appended to it and once something
    has replaced it, reports each."""
    target = make_target("older-lock-control")
    lock = worktrees.worktree_root(target, config_of(target)) / OLDER_HARNESS_LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(OLDER_STAMP, encoding="utf-8")
    before = as_found(lock)

    with open(lock, "a", encoding="utf-8") as handle:
        handle.write("a newer stamp\n")
    assert as_found(lock) != before

    replacement = lock.with_name(lock.name + ".new")
    replacement.write_text(OLDER_STAMP, encoding="utf-8")
    replacement.replace(lock)
    assert as_found(lock)[1] == before[1]
    assert as_found(lock) != before


def test_the_held_probe_reports_a_lock_the_test_holds(tmp_path):
    """The control for `is_held` reporting the old lock still held: the same
    probe on a file this test holds reports it held, and released once let
    go."""
    probe = tmp_path / "probe.lock"
    with holding(probe):
        assert is_held(probe) is True
    assert is_held(probe) is False


# --------------------------------------------------------------------------
# The retired setting: refused at pre-flight, declared nowhere
# --------------------------------------------------------------------------


def branches(root: Path) -> set[str]:
    listed = subprocess.run(
        ["git", "-C", str(root), "branch", "--format=%(refname:short)"],
        capture_output=True, text=True, check=True).stdout
    return set(listed.split())


@pytest.mark.parametrize("key", RETIRED_KEYS)
def test_a_configuration_still_setting_a_retired_key_is_refused_at_pre_flight(
        key, make_target, harness_root, capsys):
    """Refused by the refusal of keys the harness does not read, which names
    the key and says to remove it, before anything is created: no run
    directory, no branch, no worktree, no agent. The value is one the retired
    bound would have accepted, so the refusal is of the key and not of what
    it holds."""
    target = make_target(f"still-setting-{key}")
    configure_key(target, key, "5")
    assert any(key in problem for problem in
               harness_config.undeclared_config_problems(config_of(target)))
    tree = conftest.run_root_for(target)
    before = branches(target)

    code, runner, run_dir = drive(target, harness_root)

    assert code == 1
    refusal = capsys.readouterr().err
    assert key in refusal
    assert "remove" in refusal.lower()
    assert runner.calls == []
    assert not run_dir.exists()
    assert branches(target) == before
    assert not tree.exists()


def test_the_same_fixture_with_no_retired_key_runs_and_creates_what_the_refusal_did_not(
        make_target, harness_root):
    """The control for every absence above: the same fixture, carrying
    neither retired key, invokes its agents, creates its branch and the
    worktree it works in, and writes its run directory."""
    target = make_target("setting-neither")
    config = config_of(target)
    assert not set(RETIRED_KEYS) & set(config)
    branch = story_coordinator.story_branch(config, conftest.SAMPLE_STORY_ID)
    tree = conftest.run_root_for(target)
    before = branches(target)
    assert not tree.exists()

    code, runner, run_dir = drive(target, harness_root)

    assert code == 0
    assert runner.calls
    assert run_dir.is_dir()
    assert branches(target) - before == {branch}
    assert tree.is_dir()


def mentioning(text: str) -> list[str]:
    """Every retired key `text` names, anywhere in it."""
    return [key for key in RETIRED_KEYS if key in text]


#: The shipped configurations: this repository's own and the template l5-init
#: installs. Their text is the subject of the assertion below — what a person
#: reading either is told — and not an input to it.
SHIPPED_CONFIGURATIONS = (
    REPO_ROOT / ".harness" / "config.yaml",
    REPO_ROOT / "templates" / "config.yaml",
)


def test_neither_retired_key_is_declared_or_set_by_anything_this_repository_ships():
    """The configuration schema declares neither key and names neither in any
    description, and neither this repository's configuration nor the template
    sets one or mentions one in a comment. The control is the same reading
    over each text with a key planted back, which reports it."""
    schema = schema_validator.load_schema("harness-config")
    for key in RETIRED_KEYS:
        assert key not in harness_config.declared_config_keys()
        assert key not in schema["properties"]
        assert key not in conftest.repository_config()
    assert mentioning(json.dumps(schema)) == []
    for path in SHIPPED_CONFIGURATIONS:
        assert mentioning(path.read_text(encoding="utf-8")) == [], path

    planted = json.loads(json.dumps(schema))
    planted["properties"][RETIRED_KEYS[0]] = {"type": "string"}
    assert mentioning(json.dumps(planted)) == [RETIRED_KEYS[0]]
    for path in SHIPPED_CONFIGURATIONS:
        text = path.read_text(encoding="utf-8")
        assert mentioning(text + f"{RETIRED_KEYS[-1]}: 60\n") == [RETIRED_KEYS[-1]]


def declared_for_a_wait(schema: dict) -> list[str]:
    """The retired kind and the wait's field, wherever the run's history
    schema still declares either: the event enum, or the entry's
    properties."""
    item = schema["items"]
    found = [kind for kind in item["properties"]["event"]["enum"]
             if kind == RETIRED_KIND]
    found += [name for name in item["properties"] if name == WAIT_FIELD]
    return found


def test_the_runs_event_vocabulary_declares_no_kind_and_no_field_for_a_wait():
    """Read off the shipped execution-history schema, because what a run's
    history may carry is a fact about what this repository ships. The
    control is the same reading over a copy with the kind and the field put
    back, which reports both."""
    history = schema_validator.load_schema("execution-history")
    assert declared_for_a_wait(history) == []
    assert RERUN_STARTED in history["items"]["properties"]["event"]["enum"]

    planted = json.loads(json.dumps(history))
    planted["items"]["properties"]["event"]["enum"].append(RETIRED_KIND)
    planted["items"]["properties"][WAIT_FIELD] = {"type": "number"}
    assert declared_for_a_wait(planted) == [RETIRED_KIND, WAIT_FIELD]


# --------------------------------------------------------------------------
# The command is untouched, and the option is unknown to orchestration
# --------------------------------------------------------------------------


def test_the_configured_command_still_reads_the_core_count_of_the_machine():
    assert worker_count(conftest.repository_config()["test_command"]) == "auto"


def string_constants(source: str) -> list[str]:
    return [node.value for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)]


def modules_naming_the_worker_option(directory: Path) -> list[str]:
    """Every module under `directory` whose string constants name a worker
    count in any spelling `test_suite_parallelism.worker_count` reads."""
    found = []
    for path in sorted(directory.glob("*.py")):
        for text in string_constants(path.read_text(encoding="utf-8")):
            try:
                count = worker_count(text)
            except ValueError:
                continue
            if count is not None:
                found.append(path.name)
                break
    return found


def test_no_orchestration_module_names_the_worker_count_option():
    assert modules_naming_the_worker_option(ORCHESTRATION) == []
    assert len(list(ORCHESTRATION.glob("*.py"))) > 5


def test_the_same_scan_reports_a_planted_module_that_rewrites_the_option(tmp_path):
    planted = tmp_path / "orchestration"
    planted.mkdir()
    (planted / "rewrites.py").write_text(
        'def narrow(argv):\n    return [a for a in argv if a != "-n auto"]\n',
        encoding="utf-8")
    (planted / "innocent.py").write_text('COST = "a suite run"\n', encoding="utf-8")
    assert modules_naming_the_worker_option(planted) == ["rewrites.py"]


def test_the_command_sees_exactly_the_configured_arguments(two_runs):
    """From the command's own side: the argv each of a run's whole-suite
    commands was started with is the configured command's, unnarrowed and
    unrewritten. Released before the run starts, so no command holds."""
    configured = shlex.split(config_of(two_runs.target)["test_command"])
    two_runs.release.touch()
    first = two_runs.start(FIRST_STORY)
    wait_for(lambda: first.poll() is not None, "the run finished")
    assert first.returncode == 0, two_runs.output(FIRST_STORY)
    recorded = two_runs.intervals_recorded()
    assert len(recorded) == 2
    for entry in recorded.values():
        # What the script saw is everything after the interpreter, as written.
        assert entry["argv"] == configured[1:]
