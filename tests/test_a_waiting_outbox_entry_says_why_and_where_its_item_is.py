"""Validation for #656, carrying #289: a waiting outbox entry says why it
waits, and keeps and shows the address of an item an attempt already made.

An entry the tracker could not finish filing stays pending, and a later sync
finishes it. Before this story the reason it waited was written only inside
its own file, and an entry whose issue had already been created recorded
nowhere that the issue existed. This module holds what changed:

  * **an item already made is recorded on the pending entry.** A filing
    command's answer that leaves the entry pending may name the item it
    already made on a stdout line beginning with the declared marker; the
    transport reads it from a transient exit, a zero exit naming no
    reference, and a run stopped at its bound, never takes it for the
    reference a landing names, and records nothing for a line naming nothing
    or a reference too long to write. The queue records it as the entry's
    reference, keeps it through later attempts that name none, and lands the
    entry with the reference its landing names; a re-enqueue clears it. An
    adapter's sync job names its item on every transient answer it makes
    once the item exists. `landed_reference` still answers only a landed
    entry, and its reason for a pending one names the item. The contract a
    target's own sync command is written from names the marker the transport
    reads.

  * **every report of a pending entry says why it waits.** `l5-sync` and the
    l5-status queue section say, for each pending entry, its recorded reason,
    or that it was never offered to the tracker, or that it was attempted and
    recorded none, and any item already made; l5-status names a failed
    entry's item too. A sweep's events.log line and the completion sweep's
    terminal lines say it for each entry that sweep offered and left pending,
    and an entry the transport failed to answer at all only through the note
    already counting that failure. Each reason is cut to its declared display
    bound with the cut marked, and an events.log line stays one line.

Every marker, bound, word and exit code is read from its declaration. Each
absence asserted here sits beside the control named where it stands.
"""
from __future__ import annotations

import dataclasses
import io
import json
from dataclasses import dataclass
from pathlib import Path

import pytest

import command_transport
import conftest
import harness_config
import outbox
import outbox_sweep
import run_status
import schema_validator
import tracker
import tracker_jobs
from test_outbox import (
    IDENTITY,
    OTHER_IDENTITY,
    FakeTransport,
    entry_of,
    seeded_pending,
)

REPO_ROOT = Path(outbox.__file__).resolve().parents[1]

#: What this module supplies: tokens no harness message carries.
ITEM = "https://tracker.invalid/xyzzy/issues/41"
SECOND_ITEM = "https://tracker.invalid/xyzzy/issues/42"
LANDED_REFERENCE = "https://tracker.invalid/xyzzy/issues/43"
REASON = "xyzzy: the board could not be written"
LATER_REASON = "xyzzy: the tracker could not be reached"
PRINTED_ON_THE_WAY = "xyzzy: searched the tracker for the key"

PREFIX = command_transport.ITEM_MADE_PREFIX


def marked(reference: str, *, spaced: bool = True) -> str:
    """The line a filing command names its item on, written as the contract
    states it to a command's author: the marker, then the reference."""
    return f"{PREFIX}{' ' if spaced else ''}{reference}"


@pytest.fixture
def target(tmp_path: Path) -> Path:
    return tmp_path / "a-target"


@pytest.fixture
def queue(target: Path) -> Path:
    return outbox.queue_dir(target)


def drained(queue: Path, transport, **given) -> outbox.Summary:
    return outbox.sync(queue, transport, harness_root=REPO_ROOT, **given)


def answering(*answers):
    """A transport answering each filing with the next of `answers`."""
    left = list(answers)
    return FakeTransport(answer=lambda _entry: left.pop(0))


# ===========================================================================
# An item already made is recorded on the pending entry
# ===========================================================================

def test_an_answer_that_does_not_land_records_the_item_it_names(queue):
    key = seeded_pending(queue)

    drained(queue, answering(outbox.deferred(REASON, ITEM)))

    entry = entry_of(queue, key)
    assert entry["state"] == outbox.PENDING
    assert entry["reference"] == ITEM
    assert entry["last_error"] == REASON


def test_an_answer_naming_no_item_leaves_the_entry_as_it_was_before(queue):
    """The control for the case above: the same answer naming no item writes
    an entry carrying no reference at all."""
    key = seeded_pending(queue)

    drained(queue, answering(outbox.deferred(REASON)))

    entry = entry_of(queue, key)
    assert entry["state"] == outbox.PENDING
    assert "reference" not in entry
    assert entry["last_error"] == REASON


def test_the_item_is_kept_until_another_is_named_and_the_landing_replaces_it(queue):
    key = seeded_pending(queue)
    transport = answering(outbox.deferred(REASON, ITEM), outbox.deferred(LATER_REASON),
                          outbox.deferred(REASON, SECOND_ITEM),
                          outbox.filed(LANDED_REFERENCE))

    drained(queue, transport)
    assert entry_of(queue, key)["reference"] == ITEM
    drained(queue, transport)
    kept = entry_of(queue, key)
    assert (kept["reference"], kept["last_error"]) == (ITEM, LATER_REASON)
    drained(queue, transport)
    assert entry_of(queue, key)["reference"] == SECOND_ITEM
    drained(queue, transport)

    landed = entry_of(queue, key)
    assert landed["state"] == outbox.LANDED
    assert landed["reference"] == LANDED_REFERENCE
    assert transport.filed == [key] * 4


def test_a_failed_entry_keeps_the_item_an_earlier_attempt_made(queue):
    key = seeded_pending(queue)

    drained(queue, answering(outbox.deferred(REASON, ITEM)))
    drained(queue, answering(outbox.refused("xyzzy: the tracker refused it")))

    entry = entry_of(queue, key)
    assert entry["state"] == outbox.FAILED
    assert entry["reference"] == ITEM


def test_a_re_enqueue_writes_an_entry_carrying_no_item_and_no_error(queue):
    key = seeded_pending(queue)
    drained(queue, answering(outbox.deferred(REASON, ITEM)))
    # The premise: the entry carried both before it was enqueued again.
    before = entry_of(queue, key)
    assert "reference" in before and "last_error" in before

    assert seeded_pending(queue) == key

    after = entry_of(queue, key)
    assert "reference" not in after
    assert "last_error" not in after


def test_landed_reference_answers_no_item_for_a_pending_entry_and_names_it(target, queue):
    key = seeded_pending(queue)
    drained(queue, answering(outbox.deferred(REASON, ITEM)))

    reference, reason = outbox.landed_reference(target, key, REPO_ROOT)

    assert reference == ""
    assert ITEM in reason and REASON in reason
    # The control: once the entry lands, its landing's reference is answered.
    drained(queue, answering(outbox.filed(LANDED_REFERENCE)))
    assert outbox.landed_reference(target, key, REPO_ROOT)[0] == LANDED_REFERENCE


# ---------------------------------------------------------------------------
# What the filing command's answer names
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Answers:
    """A carrier answering every filing with one outcome, in a command's
    terms, as the configured command or an adapter's job would."""

    outcome: tracker.Outcome

    def describe(self) -> str:
        return "xyzzy: a carrier this module wrote"

    def run(self, question, timeout, *, cwd=None, env=None, stdout_limit=None,
            stderr_limit=None) -> tracker.Outcome:
        return self.outcome


def filing_of(returncode, stdout: str, *, timed_out: bool = False) -> outbox.Filing:
    outcome = tracker.Outcome(returncode, stdout.encode("utf-8"), REASON.encode("utf-8"),
                              timed_out=timed_out)
    transport = command_transport.CommandTransport(carrier=Answers(outcome))
    return transport.file({"key": "xyzzy-a-key", "payload": {}})


TRANSIENT = command_transport.TRANSIENT_EXIT_CODE
TOO_LONG = "x" * (command_transport.REFERENCE_MAX_LENGTH + 1)

#: Answers that leave the entry pending, each printing the marked line among
#: other output: a transient exit, a zero exit naming no reference, a zero
#: exit naming one too long to write, and a run stopped at its bound.
PENDING_ANSWERS = {
    "a-transient-exit": (TRANSIENT, f"{PRINTED_ON_THE_WAY}\n{marked(ITEM)}\n", False),
    "a-zero-exit-naming-nothing-else": (0, f"{marked(ITEM)}\n", False),
    "a-zero-exit-naming-too-long-a-reference": (0, f"{marked(ITEM)}\n{TOO_LONG}\n", False),
    "a-run-stopped-at-its-bound": (None, f"{PRINTED_ON_THE_WAY}\n{marked(ITEM)}\n", True),
    "the-marker-unspaced": (TRANSIENT, f"{marked(ITEM, spaced=False)}\n", False),
}


@pytest.mark.parametrize("answer", sorted(PENDING_ANSWERS))
def test_an_answer_leaving_the_entry_pending_carries_the_item_it_names(answer):
    returncode, stdout, timed_out = PENDING_ANSWERS[answer]

    filing = filing_of(returncode, stdout, timed_out=timed_out)

    assert filing.reference == "" and filing.error and not filing.terminal
    assert filing.item_reference == ITEM


@pytest.mark.parametrize("returncode", [TRANSIENT, 0])
def test_other_output_on_an_answer_leaving_the_entry_pending_is_not_recorded(returncode):
    """The control for the case above: the same answers with the marked line
    left out name no item, whatever else they printed."""
    filing = filing_of(returncode, f"{PRINTED_ON_THE_WAY}\n" if returncode else "")

    assert filing.reference == ""
    assert filing.item_reference == ""


def test_the_last_marked_line_decides():
    filing = filing_of(TRANSIENT, f"{marked(SECOND_ITEM)}\n{marked(ITEM)}\n")
    assert filing.item_reference == ITEM


@pytest.mark.parametrize("stdout", [f"{marked(ITEM)}\n{LANDED_REFERENCE}\n",
                                    f"{LANDED_REFERENCE}\n{marked(ITEM)}\n"],
                         ids=["marked-first", "marked-last"])
def test_a_marked_line_is_never_the_reference_a_landing_names(stdout):
    filing = filing_of(0, stdout)

    assert filing.reference == LANDED_REFERENCE
    assert filing.item_reference == ""


@pytest.mark.parametrize("named", ["", TOO_LONG], ids=["nothing", "too-long"])
def test_a_marked_line_naming_nothing_or_too_long_a_reference_records_nothing(named):
    filing = filing_of(TRANSIENT, f"{marked(named)}\n")

    assert filing.item_reference == ""
    assert filing.error and not filing.terminal
    # The control: the same line naming a reference within the bound is read.
    assert filing_of(TRANSIENT, f"{marked(ITEM)}\n").item_reference == ITEM


def test_the_sync_command_contract_names_the_marker_the_transport_reads():
    """A target's own sync command is written from the contract its
    configuration schema states, so the marker the contract names is the one
    the transport reads."""
    contract = schema_validator.load_schema(harness_config.CONFIG_SCHEMA_NAME, REPO_ROOT)[
        "properties"][tracker.COMMAND_KEYS[tracker.SYNC]]["description"]
    assert PREFIX in contract


def test_the_queue_records_what_the_command_named_and_nothing_else_it_printed(queue):
    key = seeded_pending(queue)
    outcome = tracker.Outcome(TRANSIENT, f"{PRINTED_ON_THE_WAY}\n{marked(ITEM)}\n".encode(),
                              REASON.encode())

    drained(queue, command_transport.CommandTransport(carrier=Answers(outcome)))

    entry = entry_of(queue, key)
    assert entry["state"] == outbox.PENDING
    assert entry["reference"] == ITEM
    assert REASON in entry["last_error"]
    assert PRINTED_ON_THE_WAY not in json.dumps(entry)


# ---------------------------------------------------------------------------
# An adapter's sync job names its item on every transient answer
# ---------------------------------------------------------------------------

def a_sync(*, made: str, then):
    """An adapter's jobs, as `tracker_jobs.run` is handed them: one sync job
    that records `made` as its item, where given, and then raises `then`."""
    def sync(job, _question):
        job.say(REASON)
        if made:
            job.made = made
        raise then
    return {tracker.SYNC: sync}


def make_job():
    return tracker_jobs.Job(conftest.tracker_settings(), 60.0, None, {})


#: The transient answers a sync can give: a failure with the transient code,
#: anything it raises, and its bound passing.
TRANSIENT_ANSWERS = {
    "a-transient-failure": lambda: tracker_jobs.Failure(tracker_jobs.TRANSIENT, REASON),
    "a-raise": lambda: RuntimeError(REASON),
    "its-bound-passing": tracker_jobs.Expired,
}


@pytest.mark.parametrize("answer", sorted(TRANSIENT_ANSWERS))
def test_a_sync_that_made_its_item_names_it_on_every_transient_answer(answer):
    outcome = tracker_jobs.run(tracker.SYNC, b"", make_job,
                               a_sync(made=ITEM, then=TRANSIENT_ANSWERS[answer]()))

    assert outcome.returncode in (TRANSIENT, None)
    assert command_transport.item_made(outcome.stdout.decode("utf-8")) == ITEM
    # Read through the transport, the answer leaves the entry pending
    # carrying the item.
    filing = command_transport.CommandTransport(carrier=Answers(outcome)).file(
        {"key": "xyzzy-a-key", "payload": {}})
    assert filing.item_reference == ITEM and filing.reference == ""


@pytest.mark.parametrize("answer", sorted(TRANSIENT_ANSWERS))
def test_a_sync_that_made_no_item_names_none(answer):
    """The control for the case above: the same answers before an item
    exists print no marked line."""
    outcome = tracker_jobs.run(tracker.SYNC, b"", make_job,
                               a_sync(made="", then=TRANSIENT_ANSWERS[answer]()))

    assert outcome.returncode in (TRANSIENT, None)
    assert PREFIX.encode("utf-8") not in outcome.stdout
    assert command_transport.item_made(outcome.stdout.decode("utf-8")) == ""


# ===========================================================================
# Every report of a pending entry says why it waits
# ===========================================================================

def beneath(lines: list[str], key: str) -> str:
    """The line beneath the first line naming `key`."""
    at = next(index for index, line in enumerate(lines) if line.rstrip().endswith(key))
    return lines[at + 1]


def two_waiting(queue: Path) -> tuple[str, str]:
    """Two pending entries: one offered and left pending with a reason and
    an item already made, and one never offered at all."""
    offered = seeded_pending(queue, IDENTITY)
    never = seeded_pending(queue, OTHER_IDENTITY)
    drained(queue, answering(outbox.deferred(REASON, ITEM)), key=offered)
    # The premise: one was offered and the other never was.
    assert entry_of(queue, offered)["attempts"] == 1
    assert entry_of(queue, never)["attempts"] == 0
    return offered, never


def l5_sync_report(summary: outbox.Summary, queue: Path, capsys) -> list[str]:
    conftest.load_script("l5-sync").report(summary, queue)
    return capsys.readouterr().out.splitlines()


def test_l5_sync_says_why_each_pending_entry_waits(queue, capsys):
    offered, never = two_waiting(queue)

    lines = l5_sync_report(drained(queue, None), queue, capsys)

    said_of_offered, said_of_never = beneath(lines, offered), beneath(lines, never)
    assert REASON in said_of_offered
    assert ITEM in said_of_offered and outbox.ITEM_ALREADY_MADE in said_of_offered
    assert outbox_sweep.NOT_YET_OFFERED in said_of_never
    # Each says its own: the entry never offered names no reason or item, and
    # the one offered is not said to be unoffered.
    assert REASON not in said_of_never and ITEM not in said_of_never
    assert outbox_sweep.NOT_YET_OFFERED not in said_of_offered


def test_an_entry_attempted_with_no_recorded_reason_says_none_was_recorded(queue, capsys):
    key = seeded_pending(queue)
    entry = entry_of(queue, key)
    outbox.write_entry(queue, {**entry, "attempts": 1})

    lines = l5_sync_report(drained(queue, None), queue, capsys)

    assert outbox_sweep.NO_REASON_RECORDED in beneath(lines, key)
    assert outbox_sweep.NOT_YET_OFFERED not in beneath(lines, key)


def test_an_entry_another_sweep_holds_says_so(queue, capsys):
    key = seeded_pending(queue)
    claim = outbox.claim_entry(queue, key)
    assert claim.held

    summary = drained(queue, None, reclaim_after=3600.0)
    lines = l5_sync_report(summary, queue, capsys)

    assert key in summary.pending_keys
    assert outbox.CLAIMED_ELSEWHERE in beneath(lines, key)


def test_the_status_queue_section_says_why_each_pending_entry_waits(target, queue):
    offered, never = two_waiting(queue)

    lines = run_status.format_queue(target, REPO_ROOT)

    said_of_offered, said_of_never = beneath(lines, offered), beneath(lines, never)
    assert REASON in said_of_offered and ITEM in said_of_offered
    assert outbox_sweep.NOT_YET_OFFERED in said_of_never
    assert REASON not in said_of_never and ITEM not in said_of_never


def test_the_status_queue_section_names_a_failed_entrys_item(target, queue):
    key = seeded_pending(queue)
    refusal = "xyzzy: the tracker refused it"
    drained(queue, answering(outbox.deferred(REASON, ITEM)))
    drained(queue, answering(outbox.refused(refusal)))

    lines = run_status.format_queue(target, REPO_ROOT)

    at = next(index for index, line in enumerate(lines) if line.rstrip().endswith(key))
    beneath_it = lines[at + 1:at + 3]
    assert any(refusal in line for line in beneath_it), beneath_it
    assert any(ITEM in line for line in beneath_it), beneath_it


def test_a_failed_entry_with_no_item_is_named_as_before(target, queue):
    """The control for the case above: a failed entry no attempt made an item
    for is named with its error and nothing beneath it names an item."""
    key = seeded_pending(queue)
    drained(queue, answering(outbox.refused("xyzzy: the tracker refused it")))

    lines = run_status.format_queue(target, REPO_ROOT)

    assert not any(outbox.ITEM_ALREADY_MADE in line for line in lines)
    assert any(line.rstrip().endswith(key) for line in lines)


# ---------------------------------------------------------------------------
# A sweep's line
# ---------------------------------------------------------------------------

def test_a_sweeps_line_says_why_each_entry_it_offered_waits_and_no_other(queue):
    offered = seeded_pending(queue, IDENTITY)
    unoffered = seeded_pending(queue, OTHER_IDENTITY)

    summary = drained(queue, answering(outbox.deferred(REASON, ITEM)), limit=1)
    line = outbox_sweep.render(summary)

    attempted = offered if entry_of(queue, offered)["attempts"] else unoffered
    left = unoffered if attempted == offered else offered
    # The premise: the bound let the sweep offer one entry and not the other.
    assert entry_of(queue, attempted)["attempts"] == 1
    assert entry_of(queue, left)["attempts"] == 0
    assert attempted in line and REASON in line and ITEM in line
    assert left not in line


def test_an_entry_the_transport_failed_to_answer_is_said_once_by_the_counting_note(queue):
    keys = [seeded_pending(queue, IDENTITY), seeded_pending(queue, OTHER_IDENTITY)]
    cause = "xyzzy: the provider could not be reached at all"

    line = outbox_sweep.render(drained(queue, FakeTransport(raises=RuntimeError(cause))))

    assert line.count(cause) == 1
    assert [key for key in keys if key in line] == []
    # The control: the same cause, answered by the tracker for each entry,
    # is said for each entry the sweep offered.
    for key in keys:
        outbox.write_entry(queue, {**entry_of(queue, key), "attempts": 0})
    answered = outbox_sweep.render(drained(queue, FakeTransport(answer=outbox.deferred(cause))))
    assert answered.count(cause) == len(keys)
    assert all(key in answered for key in keys)


def test_a_summary_carrying_no_record_of_why_renders_as_before(queue):
    """A summary built without the records, as every summary was before them,
    renders exactly as the same summary carrying records of entries the sweep
    did not offer: the records add only what an offered entry says."""
    seeded_pending(queue)
    summary = drained(queue, None)
    # The premise: the summary carries a record, of an entry not offered.
    assert summary.waiting
    assert not any(record.offered for record in summary.waiting)

    stripped = dataclasses.replace(summary, waiting=())

    assert outbox_sweep.render(stripped) == outbox_sweep.render(summary)
    # Replacing a summary's notes, as a sweep does, carries the records across.
    assert outbox_sweep.replace_notes(summary, summary.notes).waiting == summary.waiting


#: A reason longer than the display bound, from its declaration, its first
#: and last words distinct.
FIRST_WORDS = "xyzzy-the-reason-begins-here"
LAST_WORDS = "xyzzy-the-reason-ends-here"
LONG_REASON = f"{FIRST_WORDS} {'x' * (outbox_sweep.REASON_DISPLAY_LENGTH * 2)} {LAST_WORDS}"


def test_a_long_reason_is_cut_to_its_last_words_and_the_cut_is_marked(target, queue, capsys):
    key = seeded_pending(queue)
    summary = drained(queue, answering(outbox.deferred(LONG_REASON)))

    shown = {"a-sweeps-line": outbox_sweep.render(summary),
             "l5-sync": beneath(l5_sync_report(summary, queue, capsys), key),
             "l5-status": beneath(run_status.format_queue(target, REPO_ROOT), key)}

    for where, said in shown.items():
        assert LAST_WORDS in said, where
        assert FIRST_WORDS not in said, where
        assert tracker.CUT_MARK in said, where
    # The control: the entry's own record keeps the whole reason, so what was
    # cut is the display.
    assert entry_of(queue, key)["last_error"] == LONG_REASON


def test_a_short_reason_is_shown_whole_and_unmarked(queue):
    """The control for the cut above."""
    seeded_pending(queue)
    line = outbox_sweep.render(drained(queue, answering(outbox.deferred(REASON))))
    assert REASON in line
    assert tracker.CUT_MARK not in line


def test_a_reason_holding_several_lines_stays_one_line(queue):
    seeded_pending(queue)
    first, second = "xyzzy: the first line it said", "xyzzy: the second line it said"

    line = outbox_sweep.render(drained(queue, answering(outbox.deferred(f"{first}\n{second}\n"))))

    assert "\n" not in line and "\r" not in line
    assert first in line and second in line


# ---------------------------------------------------------------------------
# The sweeps inside a run, with a configured command
# ---------------------------------------------------------------------------

def a_command_that_made_its_item(directory: Path) -> str:
    """A configured sync command this module writes: it prints a line on the
    way, names the item it made on the marked line, says why on stderr and
    exits with the transient code."""
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / "made-its-item.py"
    script.write_text(
        "import sys\n"
        "sys.stdin.read()\n"
        f"print({PRINTED_ON_THE_WAY!r})\n"
        f"print({marked(ITEM)!r})\n"
        f"sys.stderr.write({REASON!r} + '\\n')\n"
        f"sys.exit({TRANSIENT})\n", encoding="utf-8")
    return conftest.interpreter_command(script)


def test_the_preflight_sweep_logs_why_its_entry_waits_and_where_its_item_is(
        tmp_path, target, queue):
    key = seeded_pending(queue)
    config = {"sync_command": a_command_that_made_its_item(tmp_path / "commands")}
    run_dir = tmp_path / "a-run"
    run_dir.mkdir()

    outbox_sweep.sweep(target, config, REPO_ROOT, run_dir=run_dir)

    assert entry_of(queue, key)["reference"] == ITEM
    events = (run_dir / "events.log").read_text(encoding="utf-8").splitlines()
    said = [line for line in events if key in line]
    assert len(said) == 1, events
    assert REASON in said[0] and ITEM in said[0]
    assert PRINTED_ON_THE_WAY not in "\n".join(events)


def test_the_completion_sweep_says_on_the_terminal_why_its_entry_waits(tmp_path, target, queue):
    key = seeded_pending(queue)
    config = {"sync_command": a_command_that_made_its_item(tmp_path / "commands")}
    terminal = io.StringIO()

    outbox_sweep.sweep(target, config, REPO_ROOT, notes_to=terminal)

    said = [line for line in terminal.getvalue().splitlines() if key in line]
    assert len(said) == 1, terminal.getvalue()
    assert REASON in said[0] and ITEM in said[0]


def test_the_same_sweep_with_nothing_offered_says_nothing_of_the_entry(tmp_path, target, queue):
    """The control for the two cases above: with no command configured the
    entry is not offered, and the terminal names no reason for it."""
    key = seeded_pending(queue)
    terminal = io.StringIO()

    outbox_sweep.sweep(target, {}, REPO_ROOT, notes_to=terminal)

    assert key not in terminal.getvalue()
    assert entry_of(queue, key)["attempts"] == 0
