"""story-242 validation: a dry run of l5-inspect says what would be filed.

`l5-inspect --dry-run` inspects exactly as an ordinary run does and enqueues
nothing, and the list of briefs it prints already says so: it "would file"
them. Three blocks printed around that list did not. The block naming briefs
that named no area, the block naming briefs whose workflow the harness
supplied, and the note beneath a brief whose key the local queue held failed
each said the filing had happened — on a run where nothing was filed and
nothing was overwritten. This module holds each of the three to the wording
the list beside it uses on a dry run, and to not using it on a run that files.

What it leaves alone is the wording itself: no sentence is spelled here. The
three lines are found by what makes each one appear — a suggestion opening the
area gate, a supplied workflow, a failed key — and the dry run's word for a
filing that did not happen is read off the filed list's own header, as the one
word the dry run's header carries that the ordinary header does not.

Every absence asserted here carries its control: "the line on a run that files
does not carry the dry run's word" sits beside the same line on a dry run,
which does, and the dry run's word is itself found only because the two
headers differ.

Nothing here invokes an inspection: every report is constructed, because what
is under test is the words the script prints for one.
"""
from __future__ import annotations

import contextlib
import dataclasses
import io

import pytest

import conftest
import inspection
import outbox

import test_inspection as producer
from test_a_refile_over_a_failure_is_reported import notes_beneath

SLUG = "zzz-a-brief-with-everything-to-say"
CONCERNS = "zzz how a dry run is worded, which no declared area covers"


def a_report(*, dry_run: bool) -> inspection.Report:
    """One filed brief that named no area beside a suggestion, had its
    workflow supplied, and was held failed — so all three blocks print.

    A dry run files under no key, so its brief carries none, as the module's
    own dry run reports one.
    """
    filed = inspection.Filed(
        key="" if dry_run else f"key-{SLUG}", slug=SLUG,
        title="zzz something to do", severity=producer.HIGHEST, scope="src/",
        workflow_supplied=True, refiled_over_failure=True)
    return inspection.Report(
        filed=(filed,), dry_run=dry_run,
        area_suggestions=(inspection.AreaSuggestion(slug=SLUG,
                                                    concerns=CONCERNS),))


def printed(report: inspection.Report) -> str:
    """What `l5-inspect` prints for a report, through the real script."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        conftest.load_script("l5-inspect").report(report, report.dry_run)
    return buffer.getvalue()


def headings_added(report: inspection.Report,
                   without: inspection.Report) -> list[str]:
    """The lines at the left margin that `report` prints and `without` does
    not: the heading of a block the difference between them opened."""
    before = printed(without).splitlines()
    return [line for line in printed(report).splitlines()
            if line.strip() and not line.startswith(" ")
            and line not in before]


def filed_header(report: inspection.Report) -> str:
    """The header of the list of what was filed, found by the count it says."""
    said = [line for line in printed(report).splitlines()
            if f"{len(report.filed)} brief(s)" in line
            and not line.startswith(" ")]
    assert len(said) == 1, printed(report)
    return said[0]


def dry_run_word() -> str:
    """The word the filed list's header carries on a dry run and not on a run
    that files: how the script says a filing that did not happen."""
    dry = filed_header(a_report(dry_run=True)).split()
    real = filed_header(a_report(dry_run=False)).split()
    only_dry = [word for word in dry if word not in real]
    assert only_dry, (dry, real)
    return only_dry[0]


def area_heading(dry_run: bool) -> str:
    report = a_report(dry_run=dry_run)
    (heading,) = headings_added(
        report, dataclasses.replace(report, area_suggestions=()))
    return heading


def supplied_heading(dry_run: bool) -> str:
    report = a_report(dry_run=dry_run)
    unsupplied = dataclasses.replace(
        report.filed[0], workflow_supplied=False)
    (heading,) = headings_added(
        report, dataclasses.replace(report, filed=(unsupplied,)))
    return heading


def refile_note(dry_run: bool) -> str:
    notes = [note for note in notes_beneath(printed(a_report(dry_run=dry_run)),
                                            SLUG)
             if outbox.FAILED in note]
    assert len(notes) == 1, notes
    return notes[0]


SURFACES = {
    "the-area-less-heading": area_heading,
    "the-supplied-workflow-heading": supplied_heading,
    "the-refile-note": refile_note,
}


@pytest.mark.parametrize("surface", sorted(SURFACES))
def test_under_a_dry_run_each_block_says_what_would_be_filed(surface):
    """On a dry run the line speaks as the filed list does, and on a run that
    files it does not — so the dry run's line is reworded rather than the same
    claim of a filing printed in both."""
    line_of = SURFACES[surface]
    word = dry_run_word()

    dry, real = line_of(True), line_of(False)

    assert word in dry.split(), dry
    assert word not in real.split(), real
    assert dry != real
