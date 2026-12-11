"""story-131 validation: a failed dedupe is visible as a failure.

An inspection whose filed query could not answer files what it found anyway —
a query that could not answer costs dedupe and costs nothing else — and until
this story the only sign of it was a trailing clause on the end of one long
summary line. That is how the tracker tier stayed broken from story-101 to
story-130 without anybody reading it as the standing failure it was. This story
gives it a line of its own in the run's events.log, a field on the durable
record, and a block of its own in what `l5-inspect` prints.

The subjects are kept apart deliberately:

  * **the run's events.log.** A run driven with a filed-query command that
    refuses, whose own words this module wrote, so the reason on the line is
    traceable to the command that produced it. The line names the scope and
    the reason, and the summary line beside it still carries its counts and its
    own trailing clause — this is an addition rather than a move.

  * **the durable record, from both modes.** The narrow mode's record is
    written by a whole run and the broad mode's by a whole `l5-inspect`
    inspection, and both are read back out of the log the cross-run history
    declaration routes this kind to, found by that declaration rather than by a
    filename written here.

  * **what the declaration says the field is.** `schemas/cross-run-history.
    schema.json` is a live harness artifact and is the subject of the
    assertions that name it: the field is declared and it says what it means,
    and the records the runs wrote validate against it.

  * **what a developer is shown.** Read through `scripts/l5-inspect` itself
    against reports this module constructs, so the wording is read where it
    lives. A failed dedupe is said outside the per-scope lines, and the command
    still exits zero, because the findings were filed.

Every absence asserted here carries a demonstration that it can fail:

  * "the run's events.log carries a line of its own for the failed dedupe" sits
    beside the same run against a command that answers, where that line is not
    there and the summary is;
  * "the record says dedupe did not run" sits beside the same mode against the
    answering command, where the same field on the same record says it did;
  * "the declaration accepts the record" sits beside the same record with a
    dedupe_ran that is not a boolean, which the same declaration reports;
  * "the report says dedupe failed outside the per-scope lines" sits beside the
    same report with the same scope answered, which prints no such block;
  * "a call leaving either boolean out writes no record" sits beside the same
    writer given both, which writes one carrying both;
  * "a record of an inspection that made no invocation carries no floor" sits
    beside the record of one that did, on the same path through the same
    writer, which carries the floor it resolved.

Since story-242 the record's other boolean, `inspection_made`, is held on the
same terms as `dedupe_ran`: both are on every record an inspection writes, in
either mode and on every path that writes one, the run-time writer cannot be
called without them, and neither answers true for an inspection that asked no
filed query or made no invocation.

Since story-311 a query can answer for some of a scope's paths and not for
others, and a dedupe made in part is said on the same terms: every route that
reports the check names each path it did not check and why, in one wording, or
says that none of them was checked, and says nothing of it where every path
was. `dedupe_ran` is true only where every path of every scope was checked. Each
of those is driven beside the same route whose query covered every path.

Nothing here reaches a model: the fake runner both modes are driven against is
`tests/test_an_inspection_records_what_it_cost.py`'s, whose autouse guard fails
any test in this module that reaches the real one. Nothing here reaches a
tracker either: the filed-query commands are files this module or
`tests/conftest.py` wrote.
"""
from __future__ import annotations

import contextlib
import io
from pathlib import Path

import pytest

import brief_filing
import conftest
import filed_query
import harness_config
import inspection
import story_coordinator
import story_inspection

import test_the_post_story_inspection_reports_its_other_outcomes as reports
from test_a_record_commit_that_fails_is_reported import events_log_lines
from test_an_inspection_records_what_it_cost import (  # noqa: F401 - shared
    CHANGED_SOURCE,                                   # idioms and fixtures
    ROOMY_CAP,
    SEVERITY_ENUM,
    SIBLING_SOURCE,
    STORY_ID,
    broad_inspection,
    build_target,
    finding,
    harness,
    messages,
    narrow_run,
    no_model,
    problems_with,
    records,
    routed_logs,
    run_dir_of,
)
from test_inspection import SOURCE_FILE, brief, harness_mirror, target_repository
from test_inspection_findings_reach_the_story import (
    BOTH_FINDING,
    CHANGED_FILE,
    SIBLING_FILE,
)
from test_the_assist_agent_files_a_brief import report_text as status_text
from test_the_post_story_inspection_reports_its_other_outcomes import (  # noqa: F401
    pre_stage_harness,
)

#: What the two filed-query commands this module writes say and where they are
#: written. The refusing one's words are this module's own, so a reason quoted
#: back on an events.log line is traceable to the command that produced it
#: rather than to anything the harness might have supplied.
THE_TRACKER_REFUSED = "the tracker refused to answer"
QUERY_COMMAND = "queries/what-is-filed.sh"

REFUSES = f"#!/bin/sh\necho '{THE_TRACKER_REFUSED}' >&2\nexit 3\n"
ANSWERS = "#!/bin/sh\nprintf '%s\\n' '{\"items\":[]}'\n"

#: What a post-story inspection calls the scope it covers, built the way the
#: producer builds it rather than written out, so a scope renamed there is a
#: resolution that follows rather than an assertion left behind.
SCOPE_LABEL = story_inspection.ORIGIN.format(story_id=STORY_ID)

#: The field this story added to the durable record, named once here and
#: derived from nothing: the whole claim is that a record carries it, and a
#: name read out of the record being asserted about would be satisfied by
#: whatever the record happened to hold.
DEDUPE_RAN = "dedupe_ran"


def target_asking(tmp_path: Path, name: str, command: str,
                  **departures) -> Path:
    """A target whose inspections ask `command` what is already filed.

    The command is written before the target is built, so it is committed with
    everything else and is there when the run reaches it — the query an
    inspection actually makes rather than one installed underneath a run.
    `departures` is whatever else the target's configuration departs in.
    """
    root = tmp_path / name
    script = root / QUERY_COMMAND
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(command, encoding="utf-8")
    script.chmod(0o755)
    # Configured naming its shell, which is what the script's first line asks
    # for on macOS and Linux and what Windows, which reads no first line, needs.
    return build_target(root, **{story_inspection.MAX_FILES_KEY: ROOMY_CAP,
                                 filed_query.COMMAND_KEY:
                                     conftest.shell_command(Path(QUERY_COMMAND)),
                                 **departures})


def inspection_lines(target: Path) -> list[str]:
    """Every line this run's events.log carries about its inspection."""
    return [line for line in messages(target)
            if line.startswith(f"post-story inspection of {STORY_ID}")]


def summary_of(target: Path) -> str:
    """The one line the inspection's own record carries, which is the summary.

    Told apart from the notes beside it by the kind of the entry that carries
    it rather than by the words on it. A note is appended with no kind of its
    own, and the summary is the single entry of the inspection's kind, so this
    is the same line it always was — but since story-198 the summary of an
    inspection that could not be made reports no findings tally, because
    reporting one would say the Inspector looked and found nothing. Selecting
    on the tally would find no line at all in exactly the case the line has
    the most to say.
    """
    said = [one["message"]
            for one in story_coordinator.load_history(run_dir_of(target))
            if one.get("event") == inspection.INSPECTION_EVENT]
    assert len(said) == 1, messages(target)
    return said[0]


def notes_in(target: Path) -> list[str]:
    """Every inspection line that is not the summary."""
    summary = summary_of(target)
    return [line for line in inspection_lines(target) if line != summary]


def one_record(target: Path) -> dict:
    written = records(target)
    assert len(written) == 1, written
    return written[0]


# ==========================================================================
# The run's events.log
# ==========================================================================


def test_a_query_that_could_not_answer_gets_its_own_line_naming_the_scope(
        tmp_path, harness, monkeypatch):
    """The line this story exists to add, beside the summary rather than
    instead of it.

    The reason it quotes is the refusing command's own words, so what is on the
    line came from the query that failed. The summary is required to still
    carry its counts and its own trailing clause: a reader who was reading that
    clause is reading exactly what they read before.
    """
    target = target_asking(tmp_path, "with-a-refusing-query", REFUSES)
    code, inspector, _runner = narrow_run(target, harness, monkeypatch,
                                          findings=[finding()])

    assert code == 0
    assert inspector.invocations, "the inspection was never attempted"

    notes = notes_in(target)
    assert len(notes) == 1, inspection_lines(target)
    assert SCOPE_LABEL in notes[0], notes[0]
    assert THE_TRACKER_REFUSED in notes[0], notes[0]

    summary = summary_of(target)
    assert "dedupe did not run" in summary, summary
    assert "1 finding(s)" in summary, summary


def test_the_same_run_against_a_query_that_answers_carries_no_such_line(
        tmp_path, harness, monkeypatch):
    """The control for the absence: the same fixture, the same inspection, a
    command that answers instead of refusing.

    Without it, "a line of its own" would be satisfied by a run that says
    nothing at all, and the assertion above could not tell a working query from
    a reader looking in the wrong file.
    """
    target = target_asking(tmp_path, "with-an-answering-query", ANSWERS)
    code, inspector, _runner = narrow_run(target, harness, monkeypatch,
                                          findings=[finding()])

    assert code == 0
    assert inspector.invocations, "the inspection was never attempted"
    assert notes_in(target) == []

    summary = summary_of(target)
    assert "dedupe did not run" not in summary, summary
    assert "1 finding(s)" in summary, summary


# ==========================================================================
# The durable record, from both modes
# ==========================================================================


def test_a_narrow_mode_record_says_whether_dedupe_ran(
        tmp_path, harness, monkeypatch):
    """One read of one tracked file answers it, for a run that has ended.

    The two runs differ in nothing but the command they ask, so the field is
    the query deciding rather than a constant written on every record.
    """
    refused = target_asking(tmp_path, "narrow-refused", REFUSES)
    answered = target_asking(tmp_path, "narrow-answered", ANSWERS)

    assert narrow_run(refused, harness, monkeypatch,
                      findings=[finding()])[0] == 0
    assert narrow_run(answered, harness, monkeypatch,
                      findings=[finding()])[0] == 0

    assert one_record(refused)[DEDUPE_RAN] is False
    assert one_record(answered)[DEDUPE_RAN] is True
    for record in (one_record(refused), one_record(answered)):
        assert record["mode"] == inspection.MODE_NARROW
        assert problems_with(record) == [], record


def test_a_broad_mode_record_says_whether_dedupe_ran(tmp_path, harness):
    """The same field on the same log from the other mode, so which mode wrote
    a line is not something a reader has to know before reading it."""
    refused = target_asking(tmp_path, "broad-refused", REFUSES)
    answered = target_asking(tmp_path, "broad-answered", ANSWERS)

    broad_inspection(refused, harness, findings=[finding()])
    broad_inspection(answered, harness, findings=[finding()])

    assert one_record(refused)[DEDUPE_RAN] is False
    assert one_record(answered)[DEDUPE_RAN] is True
    for record in (one_record(refused), one_record(answered)):
        assert record["mode"] == inspection.MODE_BROAD
        assert problems_with(record) == [], record


def test_an_inspection_that_made_no_invocation_records_that_dedupe_did_not_run(
        tmp_path, harness, monkeypatch):
    """No query answered for it, so false is what its record says.

    The cap is unusable, which the mechanism reports and refuses nothing over —
    so the run completes, nothing is invoked, and a line is still appended. A
    field left off that line would be indistinguishable from a line written
    before the field existed; the control for the false here is the true the
    answering runs above record on the same field.
    """
    target = build_target(tmp_path / "with-an-unusable-cap",
                          **{story_inspection.MAX_FILES_KEY: "lots"})
    code, inspector, _runner = narrow_run(target, harness, monkeypatch,
                                          findings=[finding()])

    assert code == 0
    assert inspector.invocations == []
    record = one_record(target)
    assert record["invocations"] == 0
    assert record[DEDUPE_RAN] is False
    assert problems_with(record) == [], record


def test_the_declaration_declares_the_field_a_boolean_and_says_what_it_means():
    """A shipped schema and the legitimate subject: the claim is about what
    this harness declares a record to be.

    The description is required to say the thing a reader needs and cannot get
    from the value — that a false is an inspection made without the only tier
    that sees what another checkout filed, so what it filed may already be
    filed. A boolean nobody can interpret is a column of true and false. That
    the declaration takes a boolean and refuses anything else is shown by
    validating records against it, those the runs above wrote and the one the
    control below alters, rather than by reading its type keyword.
    """
    declared = []
    for declaration in routed_logs().values():
        properties = declaration.get("properties", {})
        if DEDUPE_RAN in properties:
            declared.append(properties[DEDUPE_RAN])

    assert declared, "no log this record reaches declares the field"
    for field in declared:
        assert field.get("description", "").strip()


def test_the_declaration_reports_a_record_whose_field_is_not_a_boolean(
        tmp_path, harness, monkeypatch):
    """The control for the acceptance above: the same record, the same
    declaration, the field carrying a string.

    Built from a record a real run wrote rather than from a literal, so what is
    shown to be refused differs from what is accepted in this one field alone.
    """
    target = target_asking(tmp_path, "narrow-for-the-control", REFUSES)
    assert narrow_run(target, harness, monkeypatch,
                      findings=[finding()])[0] == 0

    record = one_record(target)
    assert problems_with(record) == [], record

    reported = problems_with({**record, DEDUPE_RAN: "no"})
    assert reported, "the declaration accepts a field of the wrong type"
    assert any(DEDUPE_RAN in problem for problem in reported), reported


# ==========================================================================
# Both booleans on every record an inspection writes, and neither a vacuous
# true
#
# Since story-242 a record cannot be written without `dedupe_ran` and
# `inspection_made`, on any path that writes one, and neither answers true for
# an inspection that asked no filed query or made no invocation. The two
# derivations are asserted on constructed reports, the broad record through
# `inspection.record` over one, the run-time writer through the call itself,
# and every path a run-time inspection writes its record on through a run.
# ==========================================================================


#: The other boolean an inspection record carries, and the floor it carries
#: where one was resolved — named once here for the reason `DEDUPE_RAN` is.
INSPECTION_MADE = "inspection_made"
FLOOR = "min_severity"

#: What the preparation this module breaks says, distinctive so the line it
#: produces is traceable to the break.
BROKEN = "zzz the preparation this test broke"


def test_a_report_holding_no_dedupe_entries_did_not_run_dedupe():
    """An inspection that asked no filed query did not run dedupe, and the
    vacuous true an empty list gives would say it had.

    The controls are the same report holding one answered query, which did
    run, and holding an answered one beside an unanswered one, which did not.
    """
    answered = inspection.Dedupe(scope=A_SCOPE, ran=True, known=0)
    unanswered = inspection.Dedupe(scope=A_SCOPE, ran=False, reason=A_REASON)

    assert inspection.Report().dedupe_ran is False
    assert inspection.Report(dedupe=(answered,)).dedupe_ran is True
    assert inspection.Report(dedupe=(answered, unanswered)).dedupe_ran is False


def test_a_report_of_an_inspection_that_invoked_nothing_was_not_made():
    """Nothing was invoked, so nothing produced a report, and the vacuous true
    "no invocation failed to deliver" gives would say an inspection nobody
    invoked was made.

    The controls are the same report of one invocation that delivered, which
    was made, and of one whose invocation produced no findings artifact, which
    was not.
    """
    no_artifact = inspection.Drop(inspection.NO_ARTIFACT, "both invocations")

    assert inspection.Report().inspection_made is False
    assert inspection.Report(invocations=1).inspection_made is True
    assert inspection.Report(invocations=2,
                             dropped=(no_artifact,)).inspection_made is False


def test_the_broad_record_of_an_inspection_that_invoked_nothing_says_neither(
        tmp_path):
    """The broad record states both on the line it writes, taken from the
    report: an inspection that invoked nothing and asked nothing records false
    for each, and no floor, because it resolved none.

    The control is the record of a report that invoked once, asked a query
    that answered and resolved a floor, written by the same call into a target
    built the same way, which records true for each and that floor.
    """
    nothing = build_target(tmp_path / "broad-invoked-nothing",
                           **{story_inspection.MAX_FILES_KEY: ROOMY_CAP})
    inspection.record(nothing, harness_config.load_config(nothing),
                      inspection.Report())
    record = one_record(nothing)
    assert record[DEDUPE_RAN] is False
    assert record[INSPECTION_MADE] is False
    assert record["invocations"] == 0
    assert FLOOR not in record
    assert problems_with(record) == [], record

    floor = min(SEVERITY_ENUM)
    once = build_target(tmp_path / "broad-invoked-once",
                        **{story_inspection.MAX_FILES_KEY: ROOMY_CAP})
    inspection.record(once, harness_config.load_config(once), inspection.Report(
        invocations=1, min_severity=floor,
        dedupe=(inspection.Dedupe(scope=A_SCOPE, ran=True, known=0),)))
    control = one_record(once)
    assert control[DEDUPE_RAN] is True
    assert control[INSPECTION_MADE] is True
    assert control[FLOOR] == floor
    assert problems_with(control) == [], control


#: What every inspection record also states, so the writer can be called the
#: way a caller that made no invocation calls it.
ZERO_COUNTS = {"findings": 0, "filed": 0, "dropped": 0, "scope_files": 0,
               "invocations": 0, "position": inspection.POSITION_POST_STORY}


@pytest.mark.parametrize("left_out", (DEDUPE_RAN, INSPECTION_MADE))
def test_the_inspection_record_writer_cannot_leave_either_boolean_out(
        tmp_path, left_out):
    """The writer of a run-time inspection record refuses a call that leaves
    either boolean out, or states it as anything but a boolean, and the writer
    of the run-time module's other records refuses to write an inspection
    record at all — so no call writes one lacking either.

    The absence of any record from those calls has its control in the same
    test: the same writer, given both, writes a record carrying both.
    """
    writer = story_inspection._say_inspection
    given = {DEDUPE_RAN: False, INSPECTION_MADE: False}
    del given[left_out]

    with pytest.raises(TypeError):
        writer(tmp_path, "left out", **ZERO_COUNTS, **given)
    with pytest.raises(TypeError):
        writer(tmp_path, "stated as absent", **ZERO_COUNTS, **given,
               **{left_out: None})
    with pytest.raises(TypeError):
        story_inspection._say(tmp_path, "through the other writer",
                              kind=inspection.INSPECTION_EVENT)
    assert story_coordinator.load_history(tmp_path) == []

    writer(tmp_path, "both stated", **ZERO_COUNTS,
           **{DEDUPE_RAN: False, INSPECTION_MADE: False})
    (entry,) = story_coordinator.load_history(tmp_path)
    assert entry[DEDUPE_RAN] is False
    assert entry[INSPECTION_MADE] is False


def breaks_the_preparation(monkeypatch) -> None:
    """The preparation both run-time inspections reach an invocation through
    made to raise, so the inspection takes the path that records it could not
    run."""
    def raises(*_arguments, **_keywords):
        raise RuntimeError(BROKEN)
    monkeypatch.setattr(story_inspection, "_prepare", raises)


def inspection_entries(run_dir: Path) -> list[dict]:
    """The run's structured history entries of the inspection's own kind."""
    return [entry for entry in story_coordinator.load_history(run_dir)
            if entry["event"] == inspection.INSPECTION_EVENT]


def resolved_floor(target: Path) -> int:
    bound, problem = inspection.bounds(harness_config.load_config(target))
    assert bound is not None, problem
    return bound.min_severity


def states_both_and_a_floor_only_where_resolved(entries: list[dict],
                                                made: bool,
                                                floor: int | None) -> None:
    """One inspection record, carrying both booleans as booleans; true for an
    inspection that was made and false for each on every path that made no
    invocation; and the floor exactly where one was resolved."""
    assert len(entries) == 1, entries
    (entry,) = entries
    for name in (DEDUPE_RAN, INSPECTION_MADE):
        assert isinstance(entry.get(name), bool), (name, entry)
    assert entry[INSPECTION_MADE] is made, entry
    if made:
        assert entry[FLOOR] == floor, entry
    else:
        assert entry[DEDUPE_RAN] is False, entry
        assert FLOOR not in entry, entry


#: Every path a post-story inspection writes its record on, as what the
#: target's configuration departs in, what is broken before the run, and
#: whether the inspection was made. The made path is the control for the
#: others' false booleans and absent floor.
POST_STORY_PATHS = {
    "made": ({}, None, True),
    "an-unusable-file-cap": ({story_inspection.MAX_FILES_KEY: "lots"}, None,
                             False),
    "refused-bounds": ({inspection.MIN_SEVERITY_KEY: "zzz-not-a-severity"},
                       None, False),
    "could-not-run": ({}, breaks_the_preparation, False),
}


@pytest.mark.parametrize("path", sorted(POST_STORY_PATHS))
def test_every_post_story_record_states_both_booleans(
        path, tmp_path, harness, monkeypatch):
    """On every path, in the run's own history and on the committed record
    alike."""
    departures, breaking, made = POST_STORY_PATHS[path]
    target = target_asking(tmp_path, f"post-story-{path}", ANSWERS,
                           **departures)
    if breaking is not None:
        breaking(monkeypatch)

    code, inspector, _runner = narrow_run(target, harness, monkeypatch,
                                          findings=[finding()])

    assert code == 0
    assert bool(inspector.invocations) is made
    floor = resolved_floor(target) if made else None
    states_both_and_a_floor_only_where_resolved(
        inspection_entries(run_dir_of(target)), made, floor)
    record = one_record(target)
    states_both_and_a_floor_only_where_resolved([record], made, floor)
    if made:
        assert record[DEDUPE_RAN] is True
    assert problems_with(record) == [], record


#: The same, for the inspection made before the judging stage.
PRE_STAGE_PATHS = {
    "made": ({}, None, True),
    "an-unusable-file-cap": ({story_inspection.MAX_FILES_KEY: "lots"}, None,
                             False),
    "refused-bounds": ({inspection.MIN_SEVERITY_KEY: "zzz-not-a-severity"},
                       None, False),
    "could-not-run": ({}, breaks_the_preparation, False),
}


@pytest.mark.parametrize("path", sorted(PRE_STAGE_PATHS))
def test_every_pre_stage_record_states_both_booleans(
        path, tmp_path, pre_stage_harness, monkeypatch):
    """The other run-time inspection, on every path it writes a record on."""
    departures, breaking, made = PRE_STAGE_PATHS[path]
    if breaking is not None:
        breaking(monkeypatch)

    run = reports.pre_stage_run(tmp_path, pre_stage_harness,
                                f"pre-stage-{path}",
                                findings=[reports.SIBLING_FINDING],
                                **departures)

    assert run.code == 0
    assert bool(run.inspector.invocations) is made
    states_both_and_a_floor_only_where_resolved(
        inspection_entries(run.run_dir), made,
        resolved_floor(run.target) if made else None)


# ==========================================================================
# What a developer is shown, through scripts/l5-inspect itself
# ==========================================================================


A_SCOPE = "src/"
A_REASON = "the command exited 3"


def report_of(*dedupe: inspection.Dedupe) -> tuple[str, int]:
    """What `l5-inspect` prints for an inspection carrying `dedupe`, and what
    it returns.

    The report is constructed here rather than inspected out of a target: what
    is under test is the words the script prints for a dedupe that did or did
    not answer, and the report is the input it prints them from.
    """
    found = inspection.Report(dedupe=tuple(dedupe))
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = conftest.load_script("l5-inspect").report(found, found.dry_run)
    return buffer.getvalue(), code


def top_level(printed: str) -> list[str]:
    """The lines a report says at the left margin, which is where it says
    things about the inspection rather than about one of its scopes."""
    return [line for line in printed.splitlines()
            if line.strip() and not line.startswith(" ")]


def test_a_failed_dedupe_is_reported_outside_the_per_scope_lines(tmp_path):
    """The failure said as a failure, and the command still exiting zero.

    The two reports differ in one field — whether the scope's query answered —
    so the block is that field deciding. It is required to be at the left
    margin and to be a line the answering report does not have: one line
    indented among a dozen scope lines is exactly the visibility this story
    exists to fix.
    """
    failed, failed_code = report_of(
        inspection.Dedupe(scope=A_SCOPE, ran=False, reason=A_REASON))
    ran, ran_code = report_of(
        inspection.Dedupe(scope=A_SCOPE, ran=True, known=0))

    # A failed dedupe costs dedupe and costs nothing else: an inspection that
    # ran is reported as having run.
    assert failed_code == ran_code == 0

    added = [line for line in top_level(failed) if line not in top_level(ran)]
    assert added, printed_for_comparison(failed, ran)
    assert len(added) == 1, added
    assert "dedupe" in added[0].lower()

    # The scope and its reason are still said per scope, and are said again
    # under the block, so a reader who reached the failure knows which scope it
    # was without going back up.
    assert failed.count(A_SCOPE) >= 2, failed
    assert A_REASON in failed
    assert f"  {A_SCOPE}: {A_REASON}" in failed.splitlines()


def printed_for_comparison(failed: str, ran: str) -> str:
    """Both reports, for the message of a comparison that came back empty."""
    return f"failed:\n{failed}\nran:\n{ran}"


# ==========================================================================
# A dedupe made in part
#
# One path of the scope is never covered, so the query answers for the others
# and names that one. Each route is driven a second time with a query covering
# every path, which is the control for what the first one says.
# ==========================================================================


def query_leaving(directory: Path, *never: str) -> dict:
    """What a target's configuration departs in for a filed-query command that
    answers for every path but `never`, written as its file's line carries it."""
    command, _ = conftest.fake_filed_query(directory, [], never_covers=never)
    return {filed_query.COMMAND_KEY: conftest.yaml_command(command)}


def names_unchecked(text: str, path: str) -> bool:
    """Whether `text` names `path` as left and gives the query's reason."""
    return path in text and conftest.FILED_QUERY_LEFT in text


def test_what_went_unchecked_is_worded_once_and_names_each_path_with_its_reason():
    """The one wording every report below carries. Paths left for one reason
    are named together, a scope none of whose paths was checked says so rather
    than listing them all, and a whole answer says nothing."""
    def answer(*unchecked, answered=True, reason=""):
        return filed_query.Answer(
            answered=answered, reason=reason, asked=("zzz-a", "zzz-b", "zzz-c"),
            unchecked=tuple(filed_query.Unchecked(*one) for one in unchecked))

    assert filed_query.unchecked_said(answer()) == ""

    some = filed_query.unchecked_said(answer(("zzz-a", "too long"), ("zzz-c", "too long")))
    assert "zzz-a" in some and "zzz-c" in some and some.count("too long") == 1
    assert "zzz-b" not in some

    apart = filed_query.unchecked_said(answer(("zzz-a", "too long"), ("zzz-c", "too late")))
    assert apart.index("zzz-a") < apart.index("too long") < apart.index("zzz-c") \
        < apart.index("too late")

    every = filed_query.unchecked_said(
        answer(*((path, "too late") for path in ("zzz-a", "zzz-b", "zzz-c"))))
    silent = filed_query.unchecked_said(answer(
        *((path, "refused") for path in ("zzz-a", "zzz-b", "zzz-c")),
        answered=False, reason="refused"))
    for said, why in ((every, "too late"), (silent, "refused")):
        assert "none of the paths asked about was checked" in said and why in said, said
        assert "zzz-a" not in said, said


def test_a_runs_inspection_names_each_path_it_did_not_check_and_counts_them(
        tmp_path, harness, monkeypatch):
    """A line of its own in events.log, the count in the summary beside it, and
    the record saying dedupe did not run."""
    def driven(name: str, *never: str) -> Path:
        target = build_target(tmp_path / name, **{
            story_inspection.MAX_FILES_KEY: ROOMY_CAP,
            **query_leaving(tmp_path / f"{name}-query", *never)})
        code, inspector, _runner = narrow_run(target, harness, monkeypatch,
                                              findings=[finding()])
        assert code == 0 and inspector.invocations
        return target

    in_part = driven("in-part", SIBLING_SOURCE)
    (note,) = notes_in(in_part)
    assert SCOPE_LABEL in note and names_unchecked(note, SIBLING_SOURCE), note
    assert CHANGED_SOURCE not in note, note
    assert "dedupe ran in part: 1 path(s) not checked" in summary_of(in_part)
    assert one_record(in_part)[DEDUPE_RAN] is False

    whole = driven("whole")
    assert notes_in(whole) == []
    assert "dedupe" not in summary_of(whole)
    assert one_record(whole)[DEDUPE_RAN] is True


def test_a_run_whose_query_could_not_answer_says_none_of_its_paths_was_checked(
        tmp_path, harness, monkeypatch):
    target = target_asking(tmp_path, "refused", REFUSES)
    assert narrow_run(target, harness, monkeypatch, findings=[finding()])[0] == 0

    (note,) = notes_in(target)
    assert "none of the paths asked about was checked" in note, note


def test_a_broad_inspection_checked_in_part_names_the_path_and_records_it_did_not_run(
        tmp_path, harness):
    """Through `scripts/l5-inspect`'s own report of a real inspection: said on
    the scope's line, and again outside the per-scope lines, naming the path."""
    def driven(name: str, *never: str) -> tuple[Path, str]:
        target = build_target(tmp_path / name, **query_leaving(
            tmp_path / f"{name}-query", *never))
        found, _inspector = broad_inspection(target, harness, findings=[finding()])
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            assert conftest.load_script("l5-inspect").report(found, found.dry_run) == 0
        return target, buffer.getvalue()

    in_part, printed = driven("broad-in-part", SIBLING_SOURCE)
    whole, printed_whole = driven("broad-whole")

    (added,) = [line for line in top_level(printed) if "dedupe" in line.lower()]
    _, _, beneath = printed.partition(added)
    assert names_unchecked(beneath, SIBLING_SOURCE), printed
    assert "in part (1 path(s) not checked)" in printed, printed
    assert one_record(in_part)[DEDUPE_RAN] is False

    assert [line for line in top_level(printed_whole) if "dedupe" in line.lower()] == []
    assert "in part" not in printed_whole, printed_whole
    assert one_record(whole)[DEDUPE_RAN] is True


def test_the_completion_filing_names_each_path_the_tracker_did_not_check(
        tmp_path, pre_stage_harness):
    """Its note says the check ran in part and which of the filed briefs' paths
    it did not cover; the brief is filed all the same."""
    def said(name: str, *never: str) -> list[str]:
        target, run_dir = reports.filing_driven(
            tmp_path, pre_stage_harness, name, findings=(BOTH_FINDING,),
            **query_leaving(tmp_path / f"{name}-query", *never))
        assert BOTH_FINDING["slug"] in reports.queued_text(target)
        return [line for line in events_log_lines(run_dir) if "already-filed check" in line]

    (note,) = said("filing-in-part", SIBLING_FILE)
    assert "ran in part" in note and names_unchecked(note, SIBLING_FILE), note
    assert CHANGED_FILE not in note, note

    (none_checked,) = said("filing-none", SIBLING_FILE, CHANGED_FILE)
    assert "none of the paths asked about was checked in full" in none_checked, none_checked

    assert said("filing-whole") == []


def test_filing_by_hand_says_which_of_the_briefs_paths_was_not_checked(tmp_path):
    """The brief is filed anyway, and the developer is told what one like it
    may already be filed against."""
    root = harness_mirror(tmp_path)
    beside = "zzz-src/beside.py"
    filed = brief(paths=[SOURCE_FILE, beside])

    def outcome_of(name: str, *never: str) -> brief_filing.Outcome:
        command, _ = conftest.fake_filed_query(tmp_path / f"{name}-query", [],
                                               never_covers=never)
        return brief_filing.file_brief(
            filed, {filed_query.COMMAND_KEY: command},
            target_repository(tmp_path, name=name), root)

    in_part = outcome_of("by-hand-in-part", beside)
    assert in_part.outcome == brief_filing.FILED
    assert in_part.dedupe_answered and not in_part.dedupe_ran
    (line,) = [one for one in status_text(in_part).splitlines() if "ran in part" in one]
    assert names_unchecked(line, beside) and SOURCE_FILE not in line, line

    whole = outcome_of("by-hand-whole")
    assert whole.dedupe_ran
    assert "in part" not in status_text(whole), status_text(whole)


def test_a_report_is_of_a_dedupe_that_ran_only_where_every_path_was_checked():
    """One scope of two with one path unchecked, and neither. A scope's own
    `ran` says its query answered, which is true of both."""
    whole = inspection.Dedupe(scope=A_SCOPE, ran=True, known=0)
    in_part = inspection.Dedupe(scope=A_SCOPE, ran=True, known=2, unchecked=1,
                                unchecked_said="not checked in full: zzz (why)")

    assert inspection.Report(dedupe=(whole, whole)).dedupe_ran is True
    assert inspection.Report(dedupe=(whole, in_part)).dedupe_ran is False
