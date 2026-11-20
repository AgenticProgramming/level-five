"""Independent validation for story-229: the status prints the outbox queue and
the receipt index as two sections of its own, and its queue line says what the
queue holds and nothing about filing.

Before this story the queue section returned early when its directory could not
be listed, and took the receipt section with it; and the queue line was the
sweep's line, which ends by saying nothing was filed because no transport was
used — true of a sweep, and read as a failure at the bottom of every listing.
So:

  * each directory is made unlistable in turn, by an `entry_files` that refuses
    for that directory alone, and the other section is still printed exactly
    as it prints when nothing is wrong; the control is that the refused
    section does change, so the refusal reached it;
  * the clause a sweep adds when no transport was used is derived from the
    sweep's own rendering — it is what `render` adds past `counts` — and is
    shown to be non-empty before it is shown absent from the listing;
  * one composition is shown to be read by both, by replacing it and seeing
    both change;
  * the sweep's rendering is held to the function as it stood when this story
    started, carried as a committed fixture and loaded into a copy of today's
    module, over summaries that reach every branch of it. The coordinator's
    sweeps write their line through that one function, so its lines are their
    lines.

Since story-251 the queue section reads the entries a sweep holds as well,
from the in-flight directory beneath the queue, on the queue's terms: such an
entry is counted among the pending, which the module about a sweep's claim
holds beside the claim itself; a file there that cannot be read is named as a
poisoned queue file is; and a
directory there that cannot be listed is reported in the section while the
receipt section beside it is still printed — the control being, as above,
that the refused section does change.
"""
from pathlib import Path

import conftest

import outbox
import outbox_sweep
import run_status

from test_outbox import OTHER_IDENTITY, seeded_pending
from test_an_entry_one_sweep_is_filing_is_not_offered_to_another import stranded
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    STORY, a_run, listing_from, repository, says_the_run_recorded, row)

#: How the listing opens the line naming a file it judged poisoned, read off
#: the module that already reads the listing by it.
from test_a_filing_reader_answers_when_its_shape_cannot_be_loaded import (
    POISONED_LINE)

OUTBOX_SWEEP_PATH = Path(outbox_sweep.__file__).resolve()


def refusing_to_list(monkeypatch, directory: Path) -> None:
    """Make `directory` one that cannot be listed, and every other one as it
    is."""
    listable = outbox.entry_files

    def entry_files(path: Path):
        if Path(path).resolve() == Path(directory).resolve():
            raise PermissionError(f"{path} cannot be listed")
        return listable(path)

    monkeypatch.setattr(outbox, "entry_files", entry_files)


def test_a_queue_that_cannot_be_listed_leaves_the_receipt_section_printed(
        repository, monkeypatch):
    a_run(repository, STORY)
    receipts = run_status.format_receipts(repository)
    queue = run_status.format_queue(repository)

    refusing_to_list(monkeypatch, outbox.queue_dir(repository))
    listing = listing_from(repository)

    assert run_status.format_queue(repository) != queue, \
        "the control: the refusal reached the queue section"
    for line in run_status.format_queue(repository):
        assert line in listing.splitlines(), listing
    for line in receipts:
        assert line in listing.splitlines(), listing
    assert says_the_run_recorded(row(listing, STORY))


def test_a_receipt_index_that_cannot_be_listed_leaves_the_queue_section_printed(
        repository, monkeypatch):
    a_run(repository, STORY)
    receipts = run_status.format_receipts(repository)
    queue = run_status.format_queue(repository)

    refusing_to_list(monkeypatch, outbox.receipts_dir(repository))
    listing = listing_from(repository)

    assert run_status.format_receipts(repository) != receipts, \
        "the control: the refusal reached the receipt section"
    for line in run_status.format_receipts(repository):
        assert line in listing.splitlines(), listing
    for line in queue:
        assert line in listing.splitlines(), listing
    assert says_the_run_recorded(row(listing, STORY))


def test_an_in_flight_directory_that_cannot_be_listed_leaves_the_receipt_section_printed(
        repository, monkeypatch):
    """The entries a sweep holds are read on the queue's terms, so a
    directory of them that cannot be listed is reported in the queue's
    section, naming it, and the receipt section is still printed."""
    a_run(repository, STORY)
    receipts = run_status.format_receipts(repository)
    queue = run_status.format_queue(repository)
    in_flight = outbox.in_flight_beside(outbox.queue_dir(repository))

    refusing_to_list(monkeypatch, in_flight)
    listing = listing_from(repository)
    refused = run_status.format_queue(repository)

    assert refused != queue, \
        "the control: the refusal reached the queue section"
    assert str(in_flight) in "\n".join(refused), refused
    for line in refused:
        assert line in listing.splitlines(), listing
    for line in receipts:
        assert line in listing.splitlines(), listing
    assert says_the_run_recorded(row(listing, STORY))


def test_an_in_flight_file_that_cannot_be_read_is_named_as_a_poisoned_one_is(
        tmp_path):
    """Named on the poisoned line and counted with the poisoned, while the
    entry a sweep holds beside it and the one waiting in the queue are both
    counted pending."""
    target = tmp_path / "a-sweep-holds-a-poisoned-file"
    target.mkdir()
    queue = outbox.queue_dir(target)
    stranded(queue)
    seeded_pending(queue, OTHER_IDENTITY)
    garbage = outbox.in_flight_beside(queue) / f"garbage{outbox.ENTRY_SUFFIX}"
    garbage.write_bytes(b"{not an entry")

    listing = run_status.format_queue(target)

    poisoned = [line for line in listing if line.startswith(POISONED_LINE)]
    assert len(poisoned) == 1, listing
    assert garbage.name in poisoned[0], poisoned
    assert listing[0] == outbox_sweep.counts(outbox.Summary(
        pending=2, poisoned=1, transport=False)), listing


def test_the_status_queue_line_says_what_the_queue_holds_and_nothing_about_filing(
        repository):
    """The listing's queue line is the composition of the counts, whole; and
    the clause a sweep that used no transport adds to it — which is there, so
    looking for it is looking for something — is nowhere in the listing."""
    empty = outbox.Summary(transport=False)
    counts = outbox_sweep.counts(empty)
    swept = outbox_sweep.render(empty)
    clause = swept[len(counts):]
    assert swept.startswith(counts) and clause.strip(), swept

    listing = listing_from(repository)

    assert counts in listing.splitlines(), listing
    assert clause not in listing
    assert clause.strip() not in listing


def test_the_status_and_the_sweeps_read_one_composition_of_the_counts(
        repository, monkeypatch):
    """Replaced, the composition changes the sweep's line and the listing's
    queue line both, so neither composes its own."""
    composed = "the counts as the one composition says them"
    monkeypatch.setattr(outbox_sweep, "counts", lambda summary: composed)

    assert outbox_sweep.render(outbox.Summary()).startswith(composed)
    assert composed in listing_from(repository).splitlines()


#: `render` as it stood when this story started.
RENDER_AT_BASELINE = "outbox_sweep.render.at-story-229-baseline.py.txt"

#: Summaries that reach every branch of the rendering: with and without a
#: transport, with and without notes, with counts in every place.
SUMMARIES = [
    outbox.Summary(),
    outbox.Summary(transport=False),
    outbox.Summary(landed=3, pending=2, failed=1, poisoned=4),
    outbox.Summary(landed=1, pending=0, failed=2, poisoned=0, transport=False,
                   notes=("one note a drain left", "and a second")),
    outbox.Summary(pending=5, notes=("a note with a transport",)),
]


def test_the_line_a_sweep_writes_is_the_line_it_wrote_when_this_story_started(
        tmp_path):
    """The control is that the two texts of `render` differ, so this compares
    two implementations rather than one read twice."""
    today = conftest.function_source(OUTBOX_SWEEP_PATH.read_text(encoding="utf-8"),
                                     "render")
    before = conftest.load_mutant(
        OUTBOX_SWEEP_PATH, [(today, conftest.history_fixture(RENDER_AT_BASELINE))],
        name="outbox_sweep_as_it_was", tmp_path=tmp_path)
    assert today != conftest.history_fixture(RENDER_AT_BASELINE)

    for summary in SUMMARIES:
        assert outbox_sweep.render(summary) == before.render(summary), summary
