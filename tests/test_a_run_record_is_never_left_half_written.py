"""Independent validation for story-256: no record a run writes is ever left
half-written, and a failed append to a log a later run reads leaves the log as
it was.

The coordinator wrote its run files by emptying each and refilling it, so a
full disk or a killed process inside that window left a file that existed and
could not be read — and the next run of the story stopped on it. Its appends
to the cross-run history logs could likewise end in half a line, which the
next run's history read refuses. This module holds:

  * **the whole write** — each of the coordinator's records, and a copy it
    makes into the run directory, cut off while its bytes are written or
    refused at the replace that would put it in place, is at every moment of
    the failure what was there, or absent where there was nothing, and never
    part of either; nothing is left beside it; and the failure is raised
    naming the file and the operating system's words;
  * **every file written whole** — in whole runs that complete, escalate and
    resume, every file the coordinator writes whole into the run directory
    reaches its name by being put into place over it, and none is emptied
    under its own name to be refilled;
  * **a stage's baseline** — a capture of what the tree held before a stage
    ran, stopped partway by a copy the disk refused, is completed by the
    resume, so the re-entered stage is decided against every governed file
    the tree held before the stage first ran;
  * **the history append** — an append to a cross-run history log cut off
    partway leaves the log byte for byte as it was, or absent where it was,
    and the next history read accepts it.

The fault classes for the whole write are the ones
`tests/test_a_decisions_record_is_never_half_written_and_an_unreadable_one_is_said.py`
built for the inspection's records, reused rather than copied: a write cut off
while its bytes are written, and a replace refused. The faults for whole runs
and for the append are `tests/disk_faults.py`'s, which the module holding the
stop shares. The whole runs are that module's: its workflow, its target and
its runner.

Every absence asserted here sits beside a demonstration that the same reading
reports what it exists to catch:

  * "the record is as it was and nothing is left beside it" beside the moment
    of the fault, when the same listing held the temporary, and beside the
    same fault under a write that empties the file first, which leaves half a
    record the same reading finds — and, for the copy, beside the same cut
    under `shutil.copy2`, which leaves part of the file;
  * "no file in the run directory is emptied under its own name" beside the
    same runs with the one whole write replaced by a write that empties the
    file first, where the same census names the run's records;
  * "the resumed baseline is missing no governed file" beside the baseline the
    stop left, where the same reading finds files missing, and beside a run
    whose capture completed, which holds the same files;
  * "the log is as it was and the read accepts it" beside the same cut under a
    plain append, which leaves a line the same read refuses.

Nothing here invokes a model, sleeps or reads a clock.
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import atomic_write
import conftest
import disk_faults
import harness_config
import story_coordinator
from disk_faults import FULL_WORDS, OPENED_WHOLE, REPLACE, WRITE, Disk

import test_a_decisions_record_is_never_half_written_and_an_unreadable_one_is_said as decisions
import test_a_run_that_cannot_write_stops_with_the_reason as stops
from test_a_run_that_cannot_write_stops_with_the_reason import (  # noqa: F401 - fixtures used by name
    configured_workflow,
    harness,
)

STORY_ID = stops.STORY_ID
WRITING = stops.WRITING


# --------------------------------------------------------------------------
# The whole write, one record at a time
# --------------------------------------------------------------------------


def found_in_a_run_directory(directory: Path) -> list[str]:
    """The names a reader of a run directory finds there: every record and
    artifact a reader reads by name or by pattern is a `.json`, `.md`, `.txt`
    or `.log` name, and the temporary a whole write goes through ends in none
    of them."""
    return [name for name in decisions.listing(directory)
            if name.rsplit(".", 1)[-1] in {"json", "md", "txt", "log"}]


def record(path, write) -> decisions.Record:
    """One of the coordinator's records, in the shape the decisions record's
    faults take: a failed write is raised to its caller, naming the record."""
    return decisions.Record(path=path, write=write,
                            found=found_in_a_run_directory,
                            raises=True, names_itself=True)


WRITTEN = {
    "the run's state": record(
        lambda directory: story_coordinator._state_path(directory),
        lambda directory, n: story_coordinator.save_state(
            directory, story_coordinator.RunState(
                story_id=STORY_ID, branch=f"story/{STORY_ID}",
                status="running", current_stage=f"{WRITING}-{n}"))),
    "the run's structured history": record(
        lambda directory: story_coordinator._history_path(directory),
        lambda directory, n: story_coordinator.append_event(
            directory, f"the event of version {n}")),
    "the record of the retries taken": record(
        lambda directory: story_coordinator._retry_record_file(directory),
        lambda directory, n: story_coordinator.append_retry_record(
            directory, n, WRITING, {"blocking_issues": []}, [])),
    "the record of what the run spent": record(
        lambda directory: story_coordinator._cost_record_file(directory),
        lambda directory, n: story_coordinator.append_cost_record(
            directory, WRITING, 1, n, float(n))),
    "the stage's output baseline": record(
        lambda directory: story_coordinator.output_baseline_file(directory),
        lambda directory, n: story_coordinator.write_output_baseline(
            directory, WRITING, {f"artifact-{n}.json": (n, n)})),
}

#: The name a file is copied into the run directory under, as an archived
#: artifact, a stage's baseline or an edit a check undid is. This module's own.
COPIED_NAME = "a-copied-artifact.md"


def copied_from(directory: Path, n: int) -> Path:
    """Version `n` of the file copied into `directory`, kept beside the run
    directory rather than in it, so a listing of the run directory is the
    copy's alone."""
    return directory.parent / "copied-from" / f"version-{n}.md"


COPIED = {
    "a copy into the run directory": record(
        lambda directory: directory / COPIED_NAME,
        lambda directory, n: story_coordinator._copy_into_run(
            copied_from(directory, n), directory / COPIED_NAME)),
}

RECORDS = {**WRITTEN, **COPIED}


@pytest.fixture
def run_directory(tmp_path, monkeypatch) -> Path:
    """A run directory holding the event log a run's directory holds from its
    first entry, with no cross-run history to project into: the writes below
    are each the one record they are about. Both versions of the file a copy
    is made from are written beside it now, before any fault is installed."""
    monkeypatch.setattr(story_coordinator, "_history_dir", None)
    directory = tmp_path / "run"
    directory.mkdir()
    (directory / "events.log").write_text("", encoding="utf-8")
    for n in (decisions.FIRST, decisions.SECOND):
        source = copied_from(directory, n)
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f"# version {n} of a file a run copies\n"
                          + f"line {n} of it\n" * 64, encoding="utf-8")
    return directory


@pytest.mark.parametrize("before", list(decisions.BEFORE))
@pytest.mark.parametrize("fault_name", list(decisions.FAULTS))
@pytest.mark.parametrize("name", list(RECORDS))
def test_a_record_write_that_fails_leaves_what_was_there_and_names_the_record(
        run_directory, monkeypatch, capsys, name, fault_name, before):
    """The second version of each record — and of a file copied into the run
    directory — is written over the first, or where there was none, and the
    write fails: cut off by a full disk while its bytes are written, or
    refused at the replace that would put the complete file in place.

    At the moment of the fault a reader at the record's name found the record
    that was there, or nothing, and what a reader of the directory finds was
    what it found before: the new bytes were in a temporary beside it, which
    the same listing shows and no reader of the directory finds. After it, the
    record is byte for byte what was there, or still absent, and the directory
    holds exactly the names it held. The write prints nothing on stderr, and
    raises the operating system's error naming the record.

    The controls are the temporary in the listing at the moment of the fault,
    and the next two cases, where the same fault leaves half a record under a
    write that empties the file first, and part of the file under
    `shutil.copy2`.
    """
    subject = RECORDS[name]
    directory = run_directory
    if decisions.BEFORE[before]:
        subject.write(directory, decisions.FIRST)
    was = decisions.contents(subject.path(directory))
    assert (was is not None) == decisions.BEFORE[before]
    names = decisions.listing(directory)
    found = subject.found(directory)
    capsys.readouterr()

    fault = decisions.FAULTS[fault_name](subject, directory)
    with fault.installed(monkeypatch):
        raised = decisions.failure_of(subject, directory)

    [moment] = fault.met
    assert moment.record == was
    [temporary] = sorted(set(moment.listing) - set(names))
    assert temporary not in moment.found
    assert moment.found == found

    assert decisions.contents(subject.path(directory)) == was
    assert decisions.listing(directory) == names
    assert capsys.readouterr().err == ""
    assert raised is not None
    assert fault.refusal().strerror in str(raised)
    assert str(subject.path(directory)) in str(raised)


def emptying_first(path, text, **_ignored) -> Path:
    """A write that empties the file and then refills it — the write these
    records went through before, and the write `Path.write_text` makes. It
    opens the file by name through `io.open`, where the cutting fault is
    installed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


@pytest.mark.parametrize("name", list(WRITTEN))
def test_the_same_fault_leaves_half_a_record_under_a_write_that_empties_the_file_first(
        run_directory, monkeypatch, name):
    """The control for the case above, and the evidence that its fault sits
    where a record's bytes are written. The one whole write is replaced by a
    write that empties the file and then refills it, and the same fault, met
    at the same point, leaves half of the new record at the record's name —
    not the record that was there, and nothing a reader can parse.

    That replacing that one write changes what each of these writers leaves
    is what shows each reaches its bytes through it."""
    subject = RECORDS[name]
    directory = run_directory
    subject.write(directory, decisions.FIRST)
    was = decisions.contents(subject.path(directory))

    monkeypatch.setattr(atomic_write, "write_text", emptying_first)
    fault = decisions.HalfWritten(subject, directory)
    with fault.installed(monkeypatch):
        decisions.failure_of(subject, directory)

    [moment] = fault.met
    now = decisions.contents(subject.path(directory))
    assert moment.record == now
    assert now
    assert now != was
    with pytest.raises(ValueError):
        json.loads(now)


@contextlib.contextmanager
def copying_with_shutil_copy2(monkeypatch):
    """The one whole copy replaced by `shutil.copy2`, the copy these files
    went through before, for the length of the block.

    `shutil.copy2` hands the bytes to the kernel where the platform lets it —
    `fcopyfile` on macOS, `copy_file_range` or `sendfile` on Linux — and no
    fault in this process reaches a copy made there, though a disk filling
    partway cuts it just the same. So those fast paths are turned off, and
    its open of the destination is routed through `io.open`, where the
    cutting fault is installed. What runs is `shutil.copy2`'s own code: the
    destination opened by name, emptied, and the bytes copied into it."""
    with monkeypatch.context() as patched:
        patched.setattr(atomic_write, "copy_file",
                        lambda source, destination, **_ignored:
                        shutil.copy2(source, destination))
        for fast_path in ("_HAS_FCOPYFILE", "_USE_CP_SENDFILE",
                          "_USE_CP_COPY_FILE_RANGE"):
            patched.setattr(shutil, fast_path, False, raising=False)
        patched.setattr(shutil, "open",
                        lambda *args, **keywords: io.open(*args, **keywords),
                        raising=False)
        yield


@pytest.mark.parametrize("name", list(COPIED))
def test_the_same_fault_leaves_part_of_the_file_under_shutil_copy2(
        run_directory, monkeypatch, name):
    """The control for the copy in the first case above, and the evidence
    that its fault sits where a copy's bytes are written. The one whole copy
    is replaced by `shutil.copy2`, and the same fault, met at the same point,
    leaves part of the new version at the destination: not the file that was
    there, and not the whole new one, but the start of it.

    That replacing that one copy changes what the copy leaves is what shows
    the copy into the run directory reaches its bytes through it."""
    subject = RECORDS[name]
    directory = run_directory
    subject.write(directory, decisions.FIRST)
    was = decisions.contents(subject.path(directory))
    new = copied_from(directory, decisions.SECOND).read_bytes()

    with copying_with_shutil_copy2(monkeypatch):
        fault = decisions.HalfWritten(subject, directory)
        with fault.installed(monkeypatch):
            decisions.failure_of(subject, directory)

    [moment] = fault.met
    now = decisions.contents(subject.path(directory))
    assert moment.record == now
    assert now
    assert now != was
    assert now != new
    assert new.startswith(now)


# --------------------------------------------------------------------------
# Every file a run writes whole
# --------------------------------------------------------------------------


class Turns:
    """A runner that says whether a stage's turn is under way, so what the
    stage itself writes is told from what the coordinator writes."""

    def __init__(self, runner):
        self.runner = runner
        self.during = False

    def __call__(self, *args, **keywords):
        self.during = True
        try:
            return self.runner(*args, **keywords)
        finally:
            self.during = False


SHAPES = {
    "a run that completes, its check undoing an edit": {
        "runner": {"governed_edit": True}},
    "a run that escalates": {"runner": {"verdicts": [stops.FAIL_AT_ONCE]}},
    "a resume of an escalated run": {"runner": {}, "resumed": True},
}


def written_whole_in_place(target: Path, harness_root: Path, monkeypatch,
                           capsys, shape: dict) -> tuple[list[Path], list[Path]]:
    """Run the shape, and answer every file beneath the run directory the
    coordinator opened by name to write whole and never put into place over
    another — a file emptied under its own name to be refilled — and every
    file it did put into place there."""
    if shape.get("resumed"):
        stops.escalated_ordinarily(target, harness_root, capsys)
        stops.the_developer_commits_a_fix(target)
    run_dir = disk_faults.absolute(stops.run_dir_of(target))
    turns = Turns(stops.Runner(target, **shape["runner"]))
    opened: list[Path] = []

    def watch(made):
        if (made.operation == OPENED_WHOLE and not turns.during
                and run_dir in made.path.parents):
            opened.append(made.path)

    disk = Disk(watch=watch)
    stops.run(target, harness_root, turns, capsys, monkeypatch, disk)
    sources = {source for source, _ in disk.replaced}
    in_place = [path for path in opened if path not in sources]
    put = [destination for _, destination in disk.replaced
           if run_dir in destination.parents]
    return in_place, put


@pytest.mark.parametrize("shape", list(SHAPES))
def test_every_file_a_run_writes_whole_into_its_directory_is_put_into_place(
        target_root, harness, monkeypatch, capsys, shape):
    """A whole run — one that completes with a check undoing an edit, one that
    escalates, and a resume of an escalated run, which archives the attempt
    and opens an entry — with every opening of a file and every replace
    noted. What the stages themselves write during their turns is theirs and
    is set aside, as are the copies and moves the run makes.

    No file beneath the run directory is opened by the coordinator to be
    written whole without being put into place over its name afterwards: each
    is a temporary replaced into place, so a reader finds the previous
    version or the new one. And the run did write whole files there — its
    state among them — so the census had something to see.

    The control is the next case, where the same census over the same run
    with the one whole write replaced names the run's records."""
    in_place, put = written_whole_in_place(target_root, harness, monkeypatch,
                                           capsys, SHAPES[shape])
    assert in_place == []
    state = disk_faults.absolute(
        story_coordinator._state_path(stops.run_dir_of(target_root)))
    assert state in put


def test_the_same_census_names_the_records_a_write_in_place_would_empty(
        target_root, harness, monkeypatch, capsys):
    """The control for the census above: the same run that completes, with
    the one whole write replaced by a write that empties the file and then
    refills it. The same census names the run's state and its structured
    history among the files emptied under their own names."""
    monkeypatch.setattr(atomic_write, "write_text", emptying_first)
    in_place, _ = written_whole_in_place(
        target_root, harness, monkeypatch, capsys,
        SHAPES["a run that completes, its check undoing an edit"])
    run_dir = stops.run_dir_of(target_root)
    for path in (story_coordinator._state_path(run_dir),
                 story_coordinator._history_path(run_dir)):
        assert disk_faults.absolute(path) in in_place, path


# --------------------------------------------------------------------------
# A stage's baseline
# --------------------------------------------------------------------------


def governed_before(target: Path) -> dict[str, bytes]:
    """Every file the target's commit holds outside the writing stage's
    confinement, with its bytes: what the tree a run cuts from it holds under
    that stage's governed paths before the stage first runs, the run's own
    records aside. Read before any run, from the tree the run is invoked in,
    which no run changes."""
    listed = subprocess.run(["git", "-C", str(target), "ls-files", "-z"],
                            capture_output=True, text=True, check=True).stdout
    return {rel: (target / rel).read_bytes()
            for rel in filter(None, listed.split("\0"))
            if not rel.startswith(stops.CONFINED_TO)}


def baseline_holds(target: Path) -> dict[str, bytes]:
    """Every file the writing stage's baseline holds, by its path in the tree."""
    directory = stops._baseline(target)
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in directory.rglob("*") if path.is_file()}


def test_a_baseline_a_full_disk_cut_short_is_completed_by_the_resume(
        target_root, harness, monkeypatch, capsys):
    """The writing stage's baseline is being captured, before its first turn,
    and the second copy into it is refused at the replace that would put it
    in place: the disk has filled. The run stops, recorded, with no stage
    invoked, and the baseline it leaves is missing governed files the tree
    held — so the capture really was cut short.

    The disk is freed and the story run again with nothing changed. The
    resume re-enters the writing stage, and the baseline that stage is then
    decided against holds every governed file the tree held before the stage
    first ran, byte for byte: the capture cut short was completed as the
    first capture it was, rather than taken for the baseline the stage first
    found and narrowed as a capture taken again would be.

    The controls are the baseline the stop left, where the same reading finds
    files missing, and the next case, a run whose capture completed, whose
    baseline the same reading finds holding the same files."""
    governed = governed_before(target_root)
    assert len(governed) > 1
    disk = Disk(disk_faults.nth(
        2, disk_faults.beneath(stops._baseline(target_root), REPLACE)))

    stopped = stops.run(target_root, harness, stops.Runner(target_root), capsys,
                        monkeypatch, disk)

    assert disk.refused
    assert stopped.code == stops.ESCALATED_STATUS
    assert stopped.runner.calls == []
    cut_short = baseline_holds(target_root)
    assert set(governed) - set(cut_short)

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == WRITING
    held = baseline_holds(target_root)
    assert {rel: held.get(rel) for rel in governed} == governed


def test_a_baseline_whose_capture_completed_holds_every_governed_file(
        target_root, harness, capsys):
    """The control for the case above: the same run with nothing refused.
    Its baseline holds every governed file the tree held before the stage
    first ran, byte for byte — what the resumed baseline above is held to."""
    governed = governed_before(target_root)

    completed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert completed.code == 0, completed.err
    held = baseline_holds(target_root)
    assert {rel: held.get(rel) for rel in governed} == governed


# --------------------------------------------------------------------------
# The history append
# --------------------------------------------------------------------------


#: A log the cross-run history declares whose records need nothing an entry
#: of the run's own history does not carry, and a kind it records, both read
#: off the declaration.
LOG, DECLARATION = next(
    (name, declaration) for name, declaration
    in story_coordinator.history_log_declarations().items()
    if set(declaration.get("required", [])) <= {"story_id", "status", "timestamp"})
KIND = DECLARATION["properties"][story_coordinator.HISTORY_EVENT_PROPERTY]["enum"][0]


def entry(n: int) -> dict:
    """An entry of a run's own history the declared log records."""
    return {"sequence": n, "timestamp": f"2026-11-20 12:00:0{n}",
            story_coordinator.HISTORY_EVENT_PROPERTY: KIND,
            "message": f"entry {n}"}


def the_log(directory: Path) -> Path:
    return harness_config.history_segment(directory, STORY_ID) / LOG


def appended_with_a_cut(directory: Path, monkeypatch) -> tuple[Disk, OSError]:
    """Append the second entry with the disk filling partway through it."""
    disk = Disk(disk_faults.on(the_log(directory), WRITE))
    with disk.installed(monkeypatch):
        with pytest.raises(OSError) as raised:
            story_coordinator.append_history_records(
                directory, entry(2), STORY_ID, [])
    assert disk.refused
    return disk, raised.value


@pytest.mark.parametrize("before", ["the log held a line", "there was no log"])
def test_an_append_cut_off_partway_leaves_the_log_as_it_was(
        tmp_path, monkeypatch, before):
    """The append of a record to a declared log is cut off partway — half its
    bytes written, then the error a full disk gives. The log is byte for byte
    what it was, or still absent where there was none; the next run's history
    read accepts the history; and the failure is raised naming the log and
    the operating system's words.

    The control is the next case, where the same cut under a plain append
    leaves a line the same read refuses."""
    directory = tmp_path / "history"
    assert story_coordinator.history_record(entry(1), [], STORY_ID, DECLARATION)
    if before == "the log held a line":
        story_coordinator.append_history_records(directory, entry(1), STORY_ID, [])
    was = decisions.contents(the_log(directory))
    assert (was is not None) == (before == "the log held a line")

    _, raised = appended_with_a_cut(directory, monkeypatch)

    assert decisions.contents(the_log(directory)) == was
    assert story_coordinator.read_history(directory, {}).problems == []
    assert str(the_log(directory)) in str(raised)
    assert FULL_WORDS in str(raised)


def plain_append(path, text) -> Path:
    """An append that writes through a buffered handle and leaves whatever it
    wrote — the append these logs went through before."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(text)
    return Path(path)


def test_the_same_cut_under_a_plain_append_leaves_a_line_the_read_refuses(
        tmp_path, monkeypatch):
    """The control for the case above: the append that leaves a log as it was
    is replaced by a plain one, and the same cut, met at the same point,
    leaves half a line, which the next run's history read refuses naming the
    log."""
    directory = tmp_path / "history"
    story_coordinator.append_history_records(directory, entry(1), STORY_ID, [])
    was = decisions.contents(the_log(directory))
    monkeypatch.setattr(atomic_write, "append_text", plain_append)

    appended_with_a_cut(directory, monkeypatch)

    assert decisions.contents(the_log(directory)) != was
    [problem] = story_coordinator.read_history(directory, {}).problems
    assert str(the_log(directory)) in problem
