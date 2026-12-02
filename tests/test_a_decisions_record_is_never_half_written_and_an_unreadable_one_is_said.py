"""Independent validation for story-252: a decisions record is never left
half-written, a run that meets one it cannot read says so and keeps it, and a
write that fails is reported with its cause.

After each check of a story's work the run writes a decisions record saying
what became of each problem the inspection found — fixed by a pass, declined
with a reason, or dropped as not worth filing — and the later checks of the
same attempt amend it. When the run finishes, the filing at completion reads it
to decide what is sent to the backlog, and the completion report reads it to
say what became of each finding. It used to be written by emptying the file and
then refilling it, so a crash or a full disk partway through left a file that
was there and could not be read, and the parts of the run that read it then
disagreed without saying so: the next check wrote a fresh record over it as
though it were the attempt's first, and the filing at completion filed nothing
that attempt had left. A write that failed outright was reported without the
operating system's reason, and the permanent inspection log recorded it as an
attempt that routed nothing and acted on nothing.

This module holds the story's criteria:

  * **the whole write** — the decisions record, the findings record, the held
    record and an outbox entry, each cut off while its bytes are written and
    each refused at the replace that would put it in place, leave the record
    that was there exactly as it was, or none where there was none, and no file
    a reader of that directory reads; and every one of them reaches its bytes
    through the one write;
  * **a verdict meeting a decisions record it cannot read** — text that does
    not parse, or a JSON value that is not a record — says so on stderr and in
    events.log, keeps the file unchanged in the next unused set-aside
    directory, and accounts as the attempt's first, leaving each routed
    finding it does not name on the ground that says why, while the same run
    with the record readable amends it as before; both end alike. A record
    that cannot be read a second time goes to the next number, never over an
    earlier one;
  * **an unreadable record that cannot be moved aside** is said, and nothing
    is written over it;
  * **the filing at completion meeting a decisions record it cannot read**
    files every routed finding of that attempt with a ground saying why,
    counts none of them as repaired, dropped, abandoned or left by a verdict,
    and says once which record it could not read — saying of each record only
    what the filing did with it, so that of an earlier attempt of a retried
    run, which it files nothing from, it says nothing is filed;
  * **a decisions record that cannot be written** is reported on stderr and in
    events.log with the operating system's error, naming the record, as a note
    and never as an accounting event, whichever of its four writes failed.

What the paused resume keeps, and the whole run whose verdict cannot write the
record, are held by `tests/test_a_pause_after_a_verdict_loses_none_of_its_decisions.py`.

The whole runs are driven through the inspection module's driver and fake stage
runner, on the workflow `tests/test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it.py`
builds — the inspection fixture's, with a repair pass beside its correction
pass — and read back through the readers the accounting's own tests use. The
single calls are made on the run directory that module's accounting cases
build. Every stage name and record name is read off that workflow or produced
by the function that writes the name.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "the record is as it was and nothing is left beside it" beside the moment
    of the fault, when the same listing held the temporary, and beside the
    same fault under a write that empties the file first, which leaves half a
    record the same reading reports;
  * "the readable run says nothing of an unreadable record and keeps nothing
    aside" beside the damaged run, which says it and keeps it;
  * "nothing was written over the record that could not be moved" beside the
    same call with the move working, which keeps a copy the same search finds
    and writes a new record;
  * "the readable completion files only what its verdicts left and says
    nothing of an unreadable record" beside the damaged completion;
  * "the clause saying findings are filed does not name the earlier attempt's
    record, and the clause saying nothing is filed does not name the last's"
    beside each other, each naming the record the other leaves out, and "the
    earlier attempt's finding is not filed" beside the last attempt's, which
    the same reading of the queue finds;
  * "a failed write is written as no accounting event and the working one
    prints no error" beside each other: the working verdict writes the
    accounting event the same reading finds, and the faulted call prints the
    error the same reading finds.

Nothing here reaches a model and nothing here sleeps.
"""
from __future__ import annotations

import contextlib
import errno
import fnmatch
import hashlib
import inspect
import io
import json
import os
from pathlib import Path
from typing import Callable, NamedTuple

import pytest

import atomic_write
import outbox
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_pause_after_a_verdict_loses_none_of_its_decisions as kept
import test_inspection_findings_reach_the_story as inspected
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)


# --------------------------------------------------------------------------
# The names, read off the workflow and the functions that write them
# --------------------------------------------------------------------------


STORY_ID = inspected.STORY_ID
ARTIFACT = inspected.FINDINGS_ARTIFACT
JUDGING = inspected.JUDGING

#: The three records an attempt's inspection and verdicts leave, each named by
#: the function that writes the name. Every case below stays on the first
#: attempt.
DECISIONS_RECORD = story_inspection.accounting_artifact_file(ARTIFACT, 1)
FINDINGS_RECORD = story_inspection.findings_artifact_file(ARTIFACT, 1)
HELD_RECORD = story_inspection.held_artifact_file(ARTIFACT, 1)

ACCOUNTING_EVENT = story_inspection.ACCOUNTING_EVENT
UNREADABLE_GROUND = story_inspection.UNREADABLE_DECISIONS_GROUND

#: The kind a note is written under: `append_event`'s own default, read off
#: its signature rather than written again here.
NOTE = inspect.signature(story_coordinator.append_event).parameters["kind"].default

PASS = inspected.PASS
FOUND = fixed.FOUND
OTHER_FOUND = fixed.OTHER_FOUND
SLUG = fixed.SLUG
DECLINE_REASON = fixed.DECLINE_REASON
DROP_WORDS = fixed.DROP_WORDS
verdict = fixed.verdict
repair_of = fixed.repair_of
correction_of = fixed.correction_of

#: What a decisions record may hold that a verdict cannot read, as this
#: story's criterion names it: text that does not parse, and a JSON value that
#: is not a record. That is not all of it: since story-254 a record whose text
#: cannot be read, and one of whose own fields read as a list holds something
#: that is not a list, cannot be read either, and those are held by
#: tests/test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost.py.
#: A record that reads as a whole and holds a damaged entry is not one of
#: these: since story-271 the entry alone is left out, which
#: tests/test_a_damaged_decisions_entry_costs_only_the_finding_it_was_about.py
#: holds.
UNREADABLE = {
    "text that does not parse": "{ this record was cut off mid-write",
    "a JSON value that is not a record": json.dumps(["not", "a", "record"]),
}

#: What the criteria say the run's lines say, in the criteria's own words: the
#: line a verdict writes says the attempt's earlier decisions are not carried
#: forward, and the line the filing at completion writes says what it recorded
#: of the checking stage's own findings could not be read either. Each is a
#: check of what a text states.
EARLIER_DECISIONS = "earlier decisions"
NOT_CARRIED = "not carried forward"
COULD_NOT_BE_READ = "could not be read"
OWN_FINDINGS = "checking stage's own findings"


def copied(one: dict) -> dict:
    """A verdict no other run shares, so nothing a run does to it reaches the
    next."""
    return json.loads(json.dumps(one))


def contents(path: Path) -> bytes | None:
    """The bytes at `path`, or None where there is no file."""
    return path.read_bytes() if path.is_file() else None


def listing(directory: Path) -> list[str]:
    """Every name the directory holds, hidden names included: "nothing is left
    beside it" is a claim about the directory, not only about what a reader
    globs."""
    return sorted(path.name for path in directory.iterdir()) if directory.is_dir() else []


def history(run_dir: Path) -> list[dict]:
    return inspected._history_of(run_dir)


def naming(lines, *words: str) -> list[str]:
    """The lines carrying every one of `words`."""
    return [line for line in lines if all(word in line for word in words)]


def slugs(*found: dict) -> list[str]:
    return sorted(one["slug"] for one in found)


def left_reason(recorded: dict, found: dict) -> str:
    """The reason a decisions record gives for leaving `found`."""
    return {one["slug"]: one for one in recorded["declined"]}[found["slug"]].get(
        "reason", "")


def closing(run, found: dict) -> str:
    """The last paragraph of the brief the run filed for `found`, which is
    where a brief says why its finding was left."""
    briefs = {entry["payload"]["slug"]: entry["payload"] for entry in run.queue}
    return briefs[found["slug"]]["body"].rsplit("\n\n", 1)[-1]


# --------------------------------------------------------------------------
# The whole write
# --------------------------------------------------------------------------


#: The two versions of each record a case writes, told apart by what they
#: hold, so a record left as it was is told from one written again.
FIRST, SECOND = 1, 2
ROUTED = [FOUND, OTHER_FOUND]

#: The key an outbox entry is written under: any digest, as the queue's keys
#: are.
KEY = hashlib.sha256(b"a decisions record is never half written").hexdigest()


def found_in_a_run_directory(directory: Path) -> list[str]:
    """The names a reader of a run directory finds there. Every record such a
    reader reads by a pattern is a `.json` name — the three inspection
    records among them, wildcarded by attempt — so a name matching none of
    these is one no reader of the directory meets."""
    patterns = ("*.json",
                story_inspection.findings_artifact_file(ARTIFACT, "*"),
                story_inspection.held_artifact_file(ARTIFACT, "*"),
                story_inspection.accounting_artifact_file(ARTIFACT, "*"))
    return [name for name in listing(directory)
            if any(fnmatch.fnmatch(name, pattern) for pattern in patterns)]


def found_in_a_queue(directory: Path) -> list[str]:
    """The entries the queue's own reader finds."""
    return [path.name for path in outbox.entry_files(directory)]


class Record(NamedTuple):
    """One record written through the one write: where it is in a directory,
    how version `n` of it is written there, what a reader of that directory
    finds, whether a failed write is raised to its caller, and whether what is
    raised names the record."""

    path: Callable[[Path], Path]
    write: Callable[[Path, int], object]
    found: Callable[[Path], list[str]]
    raises: bool
    names_itself: bool


RECORDS = {
    "the decisions record": Record(
        path=lambda directory: directory / DECISIONS_RECORD,
        write=lambda directory, n: story_inspection.write_accounting(
            directory, ARTIFACT, 1, STORY_ID, routed=ROUTED,
            acted_on=ROUTED[:n], remainder=ROUTED[n:]),
        found=found_in_a_run_directory, raises=True, names_itself=True),
    "the findings record": Record(
        path=lambda directory: directory / FINDINGS_RECORD,
        write=lambda directory, n: story_inspection.write_findings(
            directory, ARTIFACT, 1, STORY_ID, ran=True, findings=ROUTED[:n]),
        found=found_in_a_run_directory, raises=False, names_itself=False),
    "the held record": Record(
        path=lambda directory: directory / HELD_RECORD,
        write=lambda directory, n: story_inspection.write_held(
            directory, ARTIFACT, 1, STORY_ID, findings=ROUTED[:n]),
        found=found_in_a_run_directory, raises=False, names_itself=False),
    "an outbox entry": Record(
        path=lambda directory: outbox.entry_path(directory, KEY),
        write=lambda directory, n: outbox.write_entry(
            directory, {"key": KEY, "payload": {"version": n}}),
        found=found_in_a_queue, raises=True, names_itself=False),
}


class Moment(NamedTuple):
    """What a reader could see in the directory at the instant the fault met
    the write: every name it held, the bytes at the record's own name, and
    the names a reader of the directory finds."""

    listing: list[str]
    record: bytes | None
    found: list[str]


class Fault:
    """A fault a write meets, recording the moment it was met."""

    #: The operating system's error the fault answers with.
    error: int = 0

    def __init__(self, record: Record, directory: Path):
        self.record = record
        self.directory = directory
        self.met: list[Moment] = []

    def moment(self) -> None:
        self.met.append(Moment(listing(self.directory),
                               contents(self.record.path(self.directory)),
                               self.record.found(self.directory)))

    def refusal(self) -> OSError:
        return OSError(self.error, os.strerror(self.error))


class HalfWritten(Fault):
    """The disk filling while a record's bytes are written.

    While it is installed, every text file opened for writing takes the first
    half of what it is handed and then refuses the rest with the error a full
    disk gives. It is installed on `io.open`, which is the open `os.fdopen`
    makes for a temporary file handed to it by descriptor and the open the
    write by name below makes, so it cuts a write through a temporary file
    and a write that empties the file first at the same point: while the new
    record's bytes are being written.
    """

    error = errno.ENOSPC

    @contextlib.contextmanager
    def installed(self, monkeypatch):
        real = io.open
        fault = self

        class Cut:
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *raised):
                return self.handle.__exit__(*raised)

            def __getattr__(self, name):
                return getattr(self.handle, name)

            def write(self, text):
                self.handle.write(text[: len(text) // 2])
                self.handle.flush()
                fault.moment()
                raise fault.refusal()

        def opening(file, mode="r", *args, **keywords):
            handle = real(file, mode, *args, **keywords)
            return Cut(handle) if "w" in mode else handle

        with monkeypatch.context() as patched:
            patched.setattr(io, "open", opening)
            yield self


class ReplaceRefused(Fault):
    """The last step refused: the new record complete in its temporary file,
    and the replace that would put it in place refused with the error a
    permission gives."""

    error = errno.EACCES

    @contextlib.contextmanager
    def installed(self, monkeypatch):
        def refusing(source, destination, *args, **keywords):
            self.moment()
            raise self.refusal()

        with monkeypatch.context() as patched:
            patched.setattr(os, "replace", refusing)
            yield self


FAULTS = {
    "cut off while its bytes are written": HalfWritten,
    "refused at the replace": ReplaceRefused,
}

#: Whether a record of the version before was there when the write failed.
BEFORE = {"a record was there": True, "none was there": False}


def failure_of(record: Record, directory: Path) -> OSError | None:
    """Write the second version, answering what the write raised, or None."""
    try:
        record.write(directory, SECOND)
    except OSError as error:
        return error
    return None


def emptying_first(path, value, *, sort_keys: bool = False, **_ignored) -> Path:
    """A write that empties the record's file and then refills it — the write
    these records went through before they shared one, and the write
    `Path.write_text` makes — rendering what the one write renders. It opens
    the file by name through `io.open`, where the fault above is installed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=sort_keys) + "\n")
    return path


@pytest.mark.parametrize("before", list(BEFORE))
@pytest.mark.parametrize("fault_name", list(FAULTS))
@pytest.mark.parametrize("name", list(RECORDS))
def test_a_write_that_fails_before_the_record_is_complete_leaves_what_was_there(
        tmp_path, monkeypatch, capsys, name, fault_name, before):
    """The second version of each record is written over the first, or where
    there was none, and the write fails: cut off by a full disk while its
    bytes are written, or refused at the replace that would put the complete
    record in place.

    At the moment of the fault a reader at the record's name found the record
    that was there, or nothing, and what a reader of the directory finds was
    what it found before: the new bytes were in a temporary file beside it,
    which the same listing shows and no reader of the directory finds. After
    it, the record is byte for byte what was there, or still absent, and the
    directory holds exactly the names it held — the temporary is gone. The
    write prints nothing. The decisions record and an outbox entry raise the
    operating system's error to their caller, the decisions record naming
    itself; the findings and held records cost only themselves and raise
    nothing.

    The controls are the temporary in the listing at the moment of the fault,
    which shows the listing sees a file beside the record when one is there,
    and the next case, where the same fault leaves half a record under a write
    that empties the file first.
    """
    record = RECORDS[name]
    directory = tmp_path / "records"
    directory.mkdir()
    if BEFORE[before]:
        record.write(directory, FIRST)
    was = contents(record.path(directory))
    assert (was is not None) == BEFORE[before]
    names = listing(directory)
    found = record.found(directory)
    capsys.readouterr()

    fault = FAULTS[fault_name](record, directory)
    with fault.installed(monkeypatch):
        raised = failure_of(record, directory)

    [moment] = fault.met
    assert moment.record == was
    [temporary] = sorted(set(moment.listing) - set(names))
    assert temporary not in moment.found
    assert moment.found == found

    assert contents(record.path(directory)) == was
    assert listing(directory) == names
    assert capsys.readouterr().err == ""
    if record.raises:
        assert raised is not None
        assert os.strerror(fault.error) in str(raised)
    else:
        assert raised is None
    if record.names_itself:
        assert record.path(directory).name in str(raised)


@pytest.mark.parametrize("name", list(RECORDS))
def test_the_same_fault_leaves_half_a_record_under_a_write_that_empties_the_file_first(
        tmp_path, monkeypatch, name):
    """The control for the case above, and the evidence that its fault sits
    where a record's bytes are written. The one write every one of these
    records goes through is replaced by a write that empties the file and then
    refills it, as these records were written before, and the same fault,
    met at the same point, leaves half of the new record at the record's name
    — not the record that was there, and nothing a reader can parse — which is
    exactly what the case above finds absent.

    That replacing that one write changes what each of the four writers leaves
    is what shows each reaches its bytes through it.
    """
    record = RECORDS[name]
    directory = tmp_path / "records"
    directory.mkdir()
    record.write(directory, FIRST)
    was = contents(record.path(directory))

    monkeypatch.setattr(atomic_write, "write_json", emptying_first)
    fault = HalfWritten(record, directory)
    with fault.installed(monkeypatch):
        failure_of(record, directory)

    [moment] = fault.met
    now = contents(record.path(directory))
    assert moment.record == now
    assert now
    assert now != was
    with pytest.raises(ValueError):
        json.loads(now)


# --------------------------------------------------------------------------
# A verdict meeting a decisions record it cannot read
# --------------------------------------------------------------------------


#: The findings the whole runs route to the story, one for each thing a verdict
#: below decides, and one about a file beside the change, held for completion.
CORRECTED = kept.about_the_change(
    "zzz-unreadable-corrected", "MARKER-UNREADABLE-CORRECTED the helper misses a case")
DECLINED = kept.about_the_change(
    "zzz-unreadable-declined",
    "MARKER-UNREADABLE-DECLINED the fix needs a choice the plan leaves open")
DROPPED = kept.about_the_change(
    "zzz-unreadable-dropped", "MARKER-UNREADABLE-DROPPED a stray comma in a comment")
HELD = {**inspected.finding("zzz-unreadable-beside", [inspected.SIBLING_FILE],
                            "MARKER-UNREADABLE-BESIDE the file beside the change"),
        "workflow": fixed.WORKFLOW_NAME}
DROP_REASON = "MARKER-UNREADABLE-DROP-REASON nothing a reader of the code would notice"

#: The first verdict corrects one finding and says nothing of the other,
#: routing a correction pass; the verification that pass returns to declines
#: the other with a reason. Read against a readable record, the second verdict
#: amends it; read against an unreadable one, it is the attempt's first.
AMENDING = [verdict(correct=[correction_of(CORRECTED)]),
            verdict(decline=[{"slug": DECLINED["slug"], "reason": DECLINE_REASON}])]


def whole_run(tmp_path: Path, name: str, findings, verdicts, *,
              runner_type=inspected.Runner) -> inspected.Run:
    """One run under a target and harness of its own, which completed."""
    target, harness = fixed.fresh(tmp_path, name)
    run = inspected.drive(target, harness, tmp_path, findings=list(findings),
                          verdicts=[copied(one) for one in verdicts],
                          name=name, runner_type=runner_type)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


def damaging_at(entry: int, text: str):
    """The fixture's stage runner, writing `text` over the attempt's decisions
    record as the judging stage's `entry`-th entry returns — so the verdict
    that entry wrote is accounted against a record that is there and cannot
    be read, as a write cut off partway used to leave one."""
    class Damaging(inspected.Runner):
        def __call__(self, prompt, *, stage, **keywords):
            result = super().__call__(prompt, stage=stage, **keywords)
            if stage == JUDGING and self.calls.count(JUDGING) == entry:
                (self.run_dir / DECISIONS_RECORD).write_text(text, encoding="utf-8")
            return result
    return Damaging


def kept_aside(run_dir: Path, number: int = 1) -> Path:
    """Where a verdict keeps a decisions record it cannot read, in the
    set-aside directory of that number, named by the coordinator's own
    function."""
    return story_coordinator.set_aside_dir(run_dir, number) / DECISIONS_RECORD


def files_set_aside(run_dir: Path) -> list[Path]:
    """Every file beneath the directory every set-aside directory sits in."""
    root = story_coordinator.set_aside_dir(run_dir, 1).parent
    return sorted(path for path in root.rglob("*") if path.is_file()) \
        if root.is_dir() else []


@pytest.mark.parametrize("planted", list(UNREADABLE.values()), ids=list(UNREADABLE))
def test_a_verdict_meeting_a_decisions_record_it_cannot_read_says_so_keeps_it_and_accounts_as_the_first(
        tmp_path, capsys, planted):
    """The first verdict's record is written over before the second verdict is
    accounted, with text that does not parse or a JSON value that is not a
    record.

    The run says so once on stderr and once in events.log, in a line naming
    the record, saying the attempt's earlier decisions are not carried
    forward, and naming where the file was kept. The file is kept, unchanged,
    as the only thing in the first set-aside directory, and the second verdict
    is accounted as the attempt's first: both findings routed, neither acted
    on, the declined one left with the reason that verdict gave. So the finding
    the first verdict corrected is filed where the readable run files only the
    declined one — an extra brief to close, and nothing lost. That verdict
    leaves it without naming it, so the record leaves it on the ground that
    says the record of what the verifications decided could not be read, and
    its brief closes with that ground rather than saying the verification
    recorded no reason.

    The control is the same run with the record readable: it says nothing of
    the kind, keeps nothing aside, and amends the record as before — the
    corrected finding acted on, the declined one left with its reason. Both
    runs make the same calls and end in the same status, retry count and exit
    code.
    """
    readable = whole_run(tmp_path, "readable", [CORRECTED, DECLINED], AMENDING)
    readable_printed = capsys.readouterr().err.splitlines()
    damaged = whole_run(tmp_path, "damaged", [CORRECTED, DECLINED], AMENDING,
                        runner_type=damaging_at(2, planted))
    damaged_printed = capsys.readouterr().err.splitlines()

    assert damaged.code == readable.code
    assert damaged.state["status"] == readable.state["status"]
    assert damaged.state["retry_count"] == readable.state["retry_count"]
    assert damaged.runner.calls == readable.runner.calls

    kept_file = kept_aside(damaged.run_dir)
    where = kept_file.relative_to(damaged.run_dir).as_posix()
    assert kept_file.read_text(encoding="utf-8") == planted
    assert files_set_aside(damaged.run_dir) == [kept_file]
    [said] = naming(damaged.messages, where)
    [printed] = naming(damaged_printed, where)
    for line in (said, printed):
        assert DECISIONS_RECORD in line
        assert EARLIER_DECISIONS in line
        assert NOT_CARRIED in line

    recorded = inspected.accounting(damaged)
    assert sorted(recorded["routed_slugs"]) == slugs(CORRECTED, DECLINED)
    assert recorded["acted_on_slugs"] == []
    assert sorted(recorded["remainder_slugs"]) == slugs(CORRECTED, DECLINED)
    assert left_reason(recorded, DECLINED) == DECLINE_REASON
    assert left_reason(recorded, CORRECTED) == UNREADABLE_GROUND
    assert set(kept.filed(readable)) < set(kept.filed(damaged))
    assert UNREADABLE_GROUND in closing(damaged, CORRECTED)

    assert files_set_aside(readable.run_dir) == []
    for lines in (readable.messages, readable_printed):
        assert naming(lines, where) == []
        assert naming(lines, NOT_CARRIED) == []
    recorded = inspected.accounting(readable)
    assert recorded["acted_on_slugs"] == [CORRECTED["slug"]]
    assert recorded["remainder_slugs"] == [DECLINED["slug"]]
    assert left_reason(recorded, DECLINED) == DECLINE_REASON
    assert kept.filed(readable) == [DECLINED["slug"]]


def test_a_record_that_cannot_be_read_again_is_kept_in_the_next_unused_set_aside_directory(
        tmp_path):
    """The first set-aside directory already holds a record, as a paused
    resume leaves one. The attempt's decisions record is then written over
    twice, each time before a verdict is accounted, with a different text each
    time.

    The first verdict to meet it keeps it in the second directory and the
    next in the third — each the first unused number — so neither is written
    over and the earlier directory holds exactly what it held. The last
    verdict is accounted as the attempt's first, acting on the finding it
    names alone.
    """
    run_dir = fixed.accounting_dir(tmp_path, "unreadable-twice", FOUND, OTHER_FOUND)
    earlier = story_coordinator.set_aside_dir(run_dir, 1)
    earlier.mkdir(parents=True)
    held_before = json.dumps({"findings": []})
    (earlier / FINDINGS_RECORD).write_text(held_before, encoding="utf-8")
    record = run_dir / DECISIONS_RECORD
    first, second = UNREADABLE.values()

    fixed.account(run_dir, PASS)
    record.write_text(first, encoding="utf-8")
    fixed.account(run_dir, verdict(correct=[correction_of(FOUND)]))
    record.write_text(second, encoding="utf-8")
    fixed.account(run_dir, verdict(correct=[correction_of(OTHER_FOUND)]))

    assert listing(earlier) == [FINDINGS_RECORD]
    assert (earlier / FINDINGS_RECORD).read_text(encoding="utf-8") == held_before
    assert kept_aside(run_dir, 2).read_text(encoding="utf-8") == first
    assert kept_aside(run_dir, 3).read_text(encoding="utf-8") == second
    assert not story_coordinator.set_aside_dir(run_dir, 4).exists()
    assert fixed.artifact_of(run_dir)["acted_on_slugs"] == [OTHER_FOUND["slug"]]


# --------------------------------------------------------------------------
# An unreadable record that cannot be moved aside
# --------------------------------------------------------------------------


def unreadable_after_a_split(tmp_path: Path, name: str, planted: str) -> Path:
    """A run directory whose first verdict was accounted, and whose decisions
    record was then written over with `planted`."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND)
    fixed.account(run_dir, PASS)
    (run_dir / DECISIONS_RECORD).write_text(planted, encoding="utf-8")
    return run_dir


def copies_of_the_record(run_dir: Path) -> list[Path]:
    """Every file named as the decisions record beneath the run directory
    other than the one at its root."""
    return sorted(path for path in run_dir.rglob(DECISIONS_RECORD)
                  if path.parent != run_dir)


def test_an_unreadable_record_that_cannot_be_moved_aside_is_said_and_nothing_is_written_over_it(
        tmp_path, monkeypatch, capsys):
    """A verdict meets a decisions record that does not parse, and moving it
    aside is refused. The call raises nothing, the record is byte for byte the
    text that was there, no copy of it is anywhere beneath the run directory,
    and no accounting event is written; stderr and events.log each carry a
    line naming the record and the error the refused move met, and the
    events.log line is a note.

    The control is the same call with the move working: the same search finds
    the kept copy, the record at the root is written again with the verdict's
    decision, and the verdict's accounting event is written.
    """
    planted = UNREADABLE["text that does not parse"]
    refusal = os.strerror(errno.EACCES)

    moved = unreadable_after_a_split(tmp_path, "moved", planted)
    since = len(history(moved))
    fixed.account(moved, verdict(correct=[correction_of(FOUND)]))
    assert copies_of_the_record(moved) == [kept_aside(moved)]
    assert fixed.artifact_of(moved)["acted_on_slugs"] == [SLUG]
    assert [one for one in history(moved)[since:]
            if one["event"] == ACCOUNTING_EVENT]

    refused = unreadable_after_a_split(tmp_path, "refused", planted)
    since = len(history(refused))
    logged = len(every_path.events_log(refused))
    capsys.readouterr()

    def refusing(source, destination, *args, **keywords):
        raise OSError(errno.EACCES, refusal)

    with monkeypatch.context() as patched:
        patched.setattr(story_coordinator.shutil, "move", refusing)
        assert fixed.account(refused, verdict(correct=[correction_of(FOUND)])) is None
    printed = capsys.readouterr().err.splitlines()

    assert (refused / DECISIONS_RECORD).read_text(encoding="utf-8") == planted
    assert copies_of_the_record(refused) == []
    assert naming(printed, DECISIONS_RECORD, refusal)
    assert naming(every_path.events_log(refused)[logged:], DECISIONS_RECORD, refusal)
    written = history(refused)[since:]
    said = [one for one in written
            if DECISIONS_RECORD in one["message"] and refusal in one["message"]]
    assert said
    assert all(one["event"] == NOTE for one in said)
    assert [one for one in written if one["event"] == ACCOUNTING_EVENT] == []


# --------------------------------------------------------------------------
# The filing at completion meeting a decisions record it cannot read
# --------------------------------------------------------------------------


#: The routed findings of the completion cases, and their verdicts: the first
#: corrects one, declines a second with a reason and judges a third not worth
#: filing, routing a correction pass; the verification it returns to names
#: nothing.
SETTLED = [CORRECTED, DECLINED, DROPPED]
SETTLING = [
    verdict(correct=[correction_of(CORRECTED)],
            decline=[{"slug": DECLINED["slug"], "reason": DECLINE_REASON},
                     {"slug": DROPPED["slug"], "reason": DROP_REASON,
                      "not_worth_filing": DROP_WORDS}]),
    PASS,
]


@contextlib.contextmanager
def damaged_after_the_last_verdict(monkeypatch, text, verdicts: int):
    """The attempt's decisions record written over with `text` once the
    accounting of the run's last verdict has been made — after every verdict
    has read it, and before the completion report, the filing at completion
    and the judgement log read it. Answers the accountings made, so a case can
    tell the damage came after the last.

    `text` may instead map each decisions record to write over to the text it
    is written over with, for a run with more than one attempt."""
    real = story_inspection.account_after_verdict
    made: list = []
    damage = text if isinstance(text, dict) else {DECISIONS_RECORD: text}

    def then_damaged(run_dir, *args, **keywords):
        real(run_dir, *args, **keywords)
        made.append(keywords.get("attempt"))
        if len(made) >= verdicts:
            for name, written in damage.items():
                (Path(run_dir) / name).write_text(written, encoding="utf-8")

    with monkeypatch.context() as patched:
        patched.setattr(story_inspection, "account_after_verdict", then_damaged)
        yield made


def account_of(run) -> dict:
    """Each clause of the completion report's account, as slug to the ground
    the clause states for it."""
    report = reported.report_of(run)
    return {clause: reported.named_in(report, clause) for clause in reported.CLAUSES}


def unreadable_said(lines) -> list[str]:
    """The lines saying the decisions record could not be read."""
    return naming(lines, DECISIONS_RECORD, COULD_NOT_BE_READ)


@pytest.mark.parametrize("planted", list(UNREADABLE.values()), ids=list(UNREADABLE))
def test_the_filing_at_completion_meeting_a_decisions_record_it_cannot_read_files_every_routed_finding_and_says_so(
        tmp_path, monkeypatch, capsys, planted):
    """The first verdict corrects one routed finding, declines a second with a
    reason and drops a third as not worth filing; the decisions record is
    written over once the last verdict is accounted.

    The filing at completion files every routed finding of the attempt, each
    brief closing with the ground that says the record of what the
    verifications decided could not be read, beside the finding about a file
    beside the change. The completion report names each routed finding among
    the findings sent to the backlog with that ground, and none among the
    repaired, the discarded or the abandoned. The line the run writes at
    completion counts none of them as left by the verdict, and the filing
    drops nothing. The run says once on stderr and once in events.log which
    record it could not read, and that what it recorded of the checking
    stage's own findings could not be read either. The record is still the
    text that was there: nothing at completion writes over it.

    The control is the same run with the record readable: it files the
    declined finding and the one beside the change alone, its report names
    the corrected finding repaired and the dropped one discarded, its line
    counts what its verdict left as that verdict's accounting said, its filing
    drops the dropped one, and it says nothing of an unreadable record.
    """
    readable = whole_run(tmp_path, "settled", [*SETTLED, HELD], SETTLING)
    readable_printed = capsys.readouterr().err.splitlines()
    with damaged_after_the_last_verdict(monkeypatch, planted, len(SETTLING)) as made:
        damaged = whole_run(tmp_path, "unsettled", [*SETTLED, HELD], SETTLING)
    damaged_printed = capsys.readouterr().err.splitlines()
    assert len(made) == len(SETTLING)
    assert (damaged.run_dir / DECISIONS_RECORD).read_text(encoding="utf-8") == planted

    assert kept.filed(damaged) == slugs(*SETTLED, HELD)
    for one in SETTLED:
        assert UNREADABLE_GROUND in closing(damaged, one)
    assert kept.filed(readable) == slugs(DECLINED, HELD)

    account = account_of(damaged)
    for one in SETTLED:
        assert account["backlog"][one["slug"]] == UNREADABLE_GROUND
        for clause in ("repaired", "discarded", "abandoned"):
            assert one["slug"] not in account[clause], clause
    account = account_of(readable)
    assert CORRECTED["slug"] in account["repaired"]
    assert account["discarded"] == {DROPPED["slug"]: DROP_WORDS}
    assert account["backlog"][DECLINED["slug"]] == DECLINE_REASON

    _, _, left = every_path.completion_line(damaged)
    assert left == 0
    [filing] = inspected.filed_events(damaged)
    assert filing["dropped"] == 0
    _, attempt, left = every_path.completion_line(readable)
    assert left == every_path.left_by_each_verdict(readable)[attempt]
    assert left > 0
    [filing] = inspected.filed_events(readable)
    assert filing["dropped"] == len([DROPPED])

    [said] = unreadable_said(damaged.messages)
    [printed] = unreadable_said(damaged_printed)
    for line in (said, printed):
        assert OWN_FINDINGS in line
    assert unreadable_said(readable.messages) == []
    assert unreadable_said(readable_printed) == []


#: The retried run's two attempts: the first routes one finding and fails,
#: naming nothing, so the run is retried; the second routes another and
#: passes. The filing at completion files routed findings from the entry's
#: last attempt alone, so the first attempt's is never filed.
FIRST_ATTEMPT_ROUTES, LAST_ATTEMPT_ROUTES = CORRECTED, DECLINED
RETRIED = [inspected.failing_into(inspected.RETRY_CATEGORY), PASS]
EARLIER_RECORD = story_inspection.accounting_artifact_file(ARTIFACT, 1)
LAST_RECORD = story_inspection.accounting_artifact_file(ARTIFACT, len(RETRIED))

#: What the note says of a record the filing files from, and of one it does
#: not, in the words the verification that asked for them used. Each is a
#: check of what a text states.
FILED_WITH_A_NOTE = "filed with a note"
NOTHING_FILED = "nothing is filed"


def clauses_saying(line: str, words: str) -> list[str]:
    """The clauses of the note's one line, which it joins with semicolons,
    that carry `words`."""
    return [clause for clause in line.split(";") if words in clause]


def test_the_note_at_completion_says_of_each_unreadable_record_only_what_the_filing_did_with_it(
        tmp_path, monkeypatch, capsys):
    """A run retried into a second attempt, whose two attempts' decisions
    records are both written over once the last verdict is accounted — the
    first with text that does not parse, the last with a JSON value that is
    not a record.

    The filing at completion files the last attempt's routed finding, its
    brief closing with the ground that says the record of what the
    verifications decided could not be read, and files nothing from the first
    attempt, whose routed finding is never filed. The note it says once on
    stderr and once in events.log names both records, says the routed
    findings are filed with a note of the last record alone, and says of the
    first alone that nothing is filed from it.

    Each absence has its control in the same line: the clause saying findings
    are filed names the last record, which the same check finds, and the
    clause saying nothing is filed names the first; the first attempt's
    finding goes unfiled beside the last attempt's, which the same reading of
    the queue finds.
    """
    assert EARLIER_RECORD not in LAST_RECORD and LAST_RECORD not in EARLIER_RECORD
    damage = {EARLIER_RECORD: UNREADABLE["text that does not parse"],
              LAST_RECORD: UNREADABLE["a JSON value that is not a record"]}
    target, harness = every_path.fresh(tmp_path, "retried")
    with damaged_after_the_last_verdict(monkeypatch, damage, len(RETRIED)) as made:
        run = every_path.drive(
            target, harness, tmp_path, name="retried",
            per_attempt=[[FIRST_ATTEMPT_ROUTES], [LAST_ATTEMPT_ROUTES]],
            verdicts=RETRIED)
    printed = capsys.readouterr().err.splitlines()
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["retry_count"] == len(RETRIED) - 1
    assert len(made) == len(RETRIED)
    for name, written in damage.items():
        assert (run.run_dir / name).read_text(encoding="utf-8") == written

    assert kept.filed(run) == slugs(LAST_ATTEMPT_ROUTES)
    assert UNREADABLE_GROUND in closing(run, LAST_ATTEMPT_ROUTES)

    [said] = naming(run.messages, EARLIER_RECORD, LAST_RECORD, COULD_NOT_BE_READ)
    [shown] = naming(printed, EARLIER_RECORD, LAST_RECORD, COULD_NOT_BE_READ)
    for line in (said, shown):
        assert OWN_FINDINGS in line
        filing = clauses_saying(line, FILED_WITH_A_NOTE)
        assert filing
        for clause in filing:
            assert LAST_RECORD in clause
            assert EARLIER_RECORD not in clause
        unfiled = clauses_saying(line, NOTHING_FILED)
        assert unfiled
        for clause in unfiled:
            assert EARLIER_RECORD in clause
            assert LAST_RECORD not in clause


# --------------------------------------------------------------------------
# A decisions record that cannot be written
# --------------------------------------------------------------------------


#: The operating system's words for a full disk, which a report of the failed
#: write must carry.
FULL = os.strerror(errno.ENOSPC)


def full_disk_for(name: str):
    """The one write, refusing every record named `name` with the error a full
    disk gives, and writing every other record as it does."""
    real = atomic_write.write_json

    def writing(path, *args, **keywords):
        if Path(path).name == name:
            raise OSError(errno.ENOSPC, FULL)
        return real(path, *args, **keywords)

    return writing


#: Each write of the decisions record: what puts the run directory where that
#: write is made, the call that makes it, and whether it is a verdict's write,
#: which writes an accounting event when it works.
WRITES = {
    "a verdict's split": (
        lambda run_dir: None,
        lambda run_dir: fixed.account(run_dir, PASS),
        True),
    "a later verdict's amendment": (
        lambda run_dir: fixed.account(run_dir, PASS),
        lambda run_dir: fixed.account(run_dir, verdict(repair=[repair_of(FOUND)])),
        True),
    "the record of started fixes": (
        lambda run_dir: fixed.account(run_dir, verdict(repair=[repair_of(FOUND)])),
        lambda run_dir: story_inspection.record_started_fixes(
            run_dir, artifact=ARTIFACT, attempt=1, findings=[repair_of(FOUND)]),
        False),
    "the record of undone repairs": (
        lambda run_dir: fixed.account(run_dir, verdict(correct=[correction_of(FOUND)])),
        lambda run_dir: story_inspection.record_undone_repairs(
            run_dir, artifact=ARTIFACT, attempt=1, undone={SLUG: fixed.GROUND}),
        False),
}


@pytest.mark.parametrize("which", list(WRITES))
def test_a_decisions_record_that_cannot_be_written_is_reported_with_its_cause_as_a_note(
        tmp_path, monkeypatch, capsys, which):
    """The write of the decisions record meets a full disk. The call raises
    nothing and the record is what it was, or still absent; stderr and
    events.log each carry a line naming the record and the operating system's
    words for the error; that line is a note in the run's history, and no
    accounting event is written — so nothing reaches the cross-run inspection
    log saying the attempt routed nothing and acted on nothing.

    The control is the same call with the write working: it changes the
    record, prints no such error, and — where it is a verdict's write — writes
    the accounting event the same reading finds.
    """
    prepare, write, by_a_verdict = WRITES[which]

    working = fixed.accounting_dir(tmp_path, "written", FOUND)
    prepare(working)
    before = contents(working / DECISIONS_RECORD)
    since = len(history(working))
    capsys.readouterr()
    assert write(working) is None
    assert contents(working / DECISIONS_RECORD) != before
    assert naming(capsys.readouterr().err.splitlines(), FULL) == []
    if by_a_verdict:
        assert [one for one in history(working)[since:]
                if one["event"] == ACCOUNTING_EVENT]

    faulted = fixed.accounting_dir(tmp_path, "unwritable", FOUND)
    prepare(faulted)
    was = contents(faulted / DECISIONS_RECORD)
    since = len(history(faulted))
    logged = len(every_path.events_log(faulted))
    capsys.readouterr()
    with monkeypatch.context() as patched:
        patched.setattr(atomic_write, "write_json", full_disk_for(DECISIONS_RECORD))
        assert write(faulted) is None
    printed = capsys.readouterr().err.splitlines()

    assert contents(faulted / DECISIONS_RECORD) == was
    assert naming(printed, DECISIONS_RECORD, FULL)
    assert naming(every_path.events_log(faulted)[logged:], DECISIONS_RECORD, FULL)
    written = history(faulted)[since:]
    said = [one for one in written
            if DECISIONS_RECORD in one["message"] and FULL in one["message"]]
    assert said
    assert all(one["event"] == NOTE for one in said)
    assert [one for one in written if one["event"] == ACCOUNTING_EVENT] == []
