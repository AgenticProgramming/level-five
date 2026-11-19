"""story-245 validation: each inspection record says which inspection wrote it.

A run inspects its story's code in one of two places: before the stage that
judges each attempt, where the workflow declares an inspection there, or once
after the story completes, where it declares none. Both write records of the
same kind, and until this story nothing in a record said which of the two had
written it — so a reader of the history could not tell them apart, and this
repository's own configuration once mistook one for the other. This module
holds the field that now says so, and the two places the inspection writes
beside its record: the block it appends to the run's own log, and the summary
line that points a reader at that block.

The subjects are kept apart deliberately:

  * **which inspection wrote a record.** Both inspections are driven, through
    a run and directly, on every path each can take — made, not made, an
    unusable file cap, nothing in scope, could not run — and every record each
    writes to the run's own history and to the cross-run inspection log is
    read back for the value it carries. The two are asserted to differ rather
    than merely to be present, because a field both inspections filled with
    one value would pass a presence check and say nothing.

  * **what carries none.** The accounting, the completion filing and the
    abandonment records one run writes, read back from the same history and
    the same log, and the broad inspection's record, read back from the same
    log beside a narrow one.

  * **the declaration.** Both history schemas, read as this repository ships
    them — they are the subject of the criterion — for the field, its values
    and what a record written before the field existed means.

  * **the detail log and the line that names it.** The block each inspection
    appends is read back for its heading, and the summary line is read beside
    a log made genuinely unwritable, on a run whose inspection precedes the
    judging stage and on the path where nothing the story changed was in
    scope. The run whose inspection follows a completed story is
    `tests/test_a_completed_story_is_inspected.py`'s, where its unwritable
    case lives.

  * **an unusable file cap.** What each inspection records about one, read
    for whether it is true of the inspection that recorded it.

Every absence asserted here carries a demonstration that it can fail:

  * "an accounting, filing or abandonment record carries no position" sits
    beside the inspection record the same reading finds in the same history
    and the same log, which carries one;
  * "a broad record carries no position" sits beside the narrow record read
    out of the same log by the same reader, which carries one;
  * "no inspection record is written without a position" sits beside the same
    call made with one, which writes it;
  * "the block after a completed story names no attempt" sits beside the
    blocks the inspection before the judging stage writes, whose headings the
    same reading finds a number in;
  * "the summary names no log when the write failed" sits beside the same run
    with the log writable, whose line names it and whose log holds the names;
  * "the unusable-cap text names no inspection" sits beside the wording this
    story replaced, which the same reading reports as naming one.

Nothing here reaches a model: every invocation goes through a fake this module
or a fixture it borrows installed, over an autouse guard that fails a test
reaching the real runner. Nothing here resolves this repository's own commit
graph: every repository read is one a fixture built under `tmp_path`, and every
stage name and artifact name comes off a definition a fixture built. The
spellings of the two positions are read from where orchestration declares them
and never written here.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import agent_runner
import conftest
import harness_config
import inspection
import schema_validator
import story_coordinator
import story_inspection
from agent_runner import AgentResult

import test_a_completed_story_is_inspected as poststory
import test_an_inspection_records_what_it_cost as costed
import test_inspection_findings_reach_the_story as prestage
from test_the_post_story_inspection_reports_its_other_outcomes import (
    history_established,
)

#: The two positions, read off the module that declares them. Every assertion
#: below derives from these, so this module carries no spelling of either.
BEFORE = inspection.POSITION_PRE_STAGE
AFTER = inspection.POSITION_POST_STORY

#: The run's own history and the cross-run inspection log, each read through
#: the declaration this repository ships: whether a record says which
#: inspection wrote it is a claim about the shape the harness declares, so the
#: shipped schemas are the subject here rather than an input.
HISTORY_SCHEMA = schema_validator.load_schema("execution-history")
LOG_SCHEMA = prestage.CROSS_RUN_SCHEMA["properties"][prestage.INSPECTION_LOG]

#: Every kind the cross-run declaration routes to the inspection log other than
#: the inspection's own — the accounting, the completion filing and the two an
#: abandonment is recorded under — read off the declaration rather than listed,
#: so a kind added to that log is held to carry no position the moment it is
#: routed there.
OTHER_KINDS = tuple(
    kind for kind in LOG_SCHEMA["items"]["properties"]["event"]["enum"]
    if kind != story_inspection.INSPECTION_EVENT)

#: A path outside every scope key the fixtures declare, which a stage records
#: as created or changed so an inspection has something to leave out and
#: therefore something to write to the run's log.
OUTSIDE = "docs/outside-every-inspected-scope.md"

#: A file cap that is not a positive integer.
UNUSABLE_CAP = "lots"

#: What the broken seam below raises, so the record of an inspection that
#: could not run is found by the failure this module constructed.
BROKEN = "the bound reader broke"


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    """Substituted for every test here, so a path that reaches for the real
    runner fails rather than talking to a provider. Every case wanting an
    invocation installs its own fake over this one, and the original is what is
    restored when the test ends."""
    guard = prestage.NoInvocationExpected()
    monkeypatch.setattr(agent_runner, "run_agent", guard)
    return guard


@pytest.fixture
def stage_harness(tmp_path) -> Path:
    """The harness of the fixture whose workflow declares an inspection on its
    judging stage, so its runs are inspected before that stage."""
    return prestage.materialize(prestage.WORKFLOW,
                                tmp_path / "which-inspection-stage-harness")


@pytest.fixture
def story_harness(tmp_path) -> Path:
    """The harness of the fixture whose workflow declares none, so its runs
    are inspected once their story completes."""
    root = conftest.materialize_workflow(
        poststory.WORKFLOW, tmp_path / "which-inspection-story-harness",
        rules=poststory.FIXTURE_RULES)
    (root / "prompts" / inspection.INSPECTOR_PROMPT).write_text(
        poststory.inspector_template(), encoding="utf-8")
    return root


# ==========================================================================
# Driving each inspection
# ==========================================================================


def before_the_stage(tmp_path: Path, harness: Path, name: str,
                     **drive_keywords) -> prestage.Run:
    """One run of the fixture that inspects before its judging stage, in a
    target of its own: a second run of one story in one target is refused as a
    re-run, so each run gets a repository of its own."""
    target = prestage.build_target(tmp_path / f"{name}-target")
    return prestage.drive(target, harness, tmp_path, name=f"{name}-journal",
                          **drive_keywords)


def after_the_story(tmp_path: Path, harness: Path, monkeypatch, name: str,
                    **run_keywords):
    """One completing run of the fixture that inspects after the story.

    Returns `(target, code)`.
    """
    target, _journal, code, _inspector, _runner = poststory.completing_run(
        tmp_path, harness, monkeypatch, name=name, **run_keywords)
    return target, code


class WritesNothing:
    """An invocation that answers and writes no findings file, every time it
    is asked: the inspection that is then not made."""

    def __init__(self):
        self.calls = 0

    def __call__(self, prompt, **keywords):
        self.calls += 1
        return AgentResult(ok=True, result_text="answered, and wrote nothing")


def breaks(config):
    """The first seam either inspection's body reaches, broken: what is left
    for the entry point to do is say the inspection could not run."""
    raise RuntimeError(BROKEN)


def hand_built_run(tmp_path: Path, name: str, changed, **config_keys):
    """A run directory under a target the pre-stage fixture built, holding a
    changed-files record for every stage that declares one — which is all an
    inspection driven directly reads of a run.

    Returns `(target, run_dir, config)`.
    """
    target = prestage.build_target(tmp_path / name, **config_keys)
    run_dir = conftest.run_dir_for(target, prestage.STORY_ID)
    run_dir.mkdir(parents=True)
    for stage in prestage.WORKFLOW["stages"]:
        record = stage.get("changed_files")
        if record:
            (run_dir / record).write_text(
                json.dumps({"modified": list(changed), "created": [],
                            "deleted": []}), encoding="utf-8")
    return target, run_dir, harness_config.load_config(target)


def inspect_directly(position: str, run_dir: Path, target: Path, config: dict,
                     harness: Path, runner) -> None:
    """Make the inspection at `position` through its own entry point, with the
    history directory established the way a run establishes it."""
    with history_established(target):
        if position == BEFORE:
            story_inspection.inspect_before_stage(
                run_dir, target, config, harness, prestage.STORY_ID,
                prestage.WORKFLOW["stages"],
                artifact=prestage.FINDINGS_ARTIFACT, attempt=1, runner=runner)
        else:
            story_inspection.inspect_after_story(
                run_dir, target, config, harness, prestage.STORY_ID,
                prestage.WORKFLOW["stages"], runner=runner)


# ==========================================================================
# Reading the records back
# ==========================================================================


def history_entries(run_dir: Path) -> list[dict]:
    """A run's own history as it stands, empty before its first entry."""
    if not (run_dir / "execution-history.json").is_file():
        return []
    return story_coordinator.load_history(run_dir)


def inspection_entries(run_dir: Path) -> list[dict]:
    """The entries of a run's own history that record an inspection, chosen by
    their kind."""
    return [entry for entry in history_entries(run_dir)
            if entry["event"] == story_inspection.INSPECTION_EVENT]


def log_records(tree: Path) -> list[dict]:
    """Every record the cross-run inspection log holds for this story in
    `tree`, found through the paths the record commit stages and the log the
    declaration routes the inspection's kind to — never by a filename written
    here."""
    found: list[dict] = []
    for relative in story_inspection.record_paths(tree, {}, prestage.STORY_ID):
        path = tree / relative
        if path.name == prestage.INSPECTION_LOG and path.is_file():
            found += [json.loads(line)
                      for line in path.read_text(encoding="utf-8").splitlines()
                      if line.strip()]
    return found


def is_an_inspection_record(record: dict) -> bool:
    """Told apart in the log the way its declaration says the kinds are: an
    inspection record carries an invocation count, and no other kind does."""
    return "invocations" in record


def positions_of(records) -> set:
    return {record.get("position") for record in records}


# ==========================================================================
# Which inspection wrote a record
# ==========================================================================


def test_the_two_inspections_write_different_positions_on_the_records_of_a_run(
        tmp_path, stage_harness, story_harness, monkeypatch):
    """The criterion as a reader of the history would exercise it: one run of
    each kind, each record read back from the run's own history and from the
    cross-run log, and the two inspections' values compared.

    Asserted to differ, and each to be the one orchestration declares for its
    inspection, rather than to be present: a field both inspections filled
    with one value would satisfy a presence check while telling a reader
    nothing.
    """
    before = before_the_stage(tmp_path, stage_harness, "made-before",
                              findings=[prestage.OWN_FINDING])
    after, code = after_the_story(tmp_path, story_harness, monkeypatch,
                                  "made-after", findings=[poststory.finding()])
    assert before.code == code == 0

    before_entries = inspection_entries(before.run_dir)
    after_entries = inspection_entries(poststory.run_dir_of(after))
    before_logged = [one for one in before.log_records
                     if is_an_inspection_record(one)]
    after_logged = poststory.history_records(after)
    for read in (before_entries, after_entries, before_logged, after_logged):
        assert read, "a reading found no inspection record at all"

    assert positions_of(before_entries) == positions_of(before_logged) == {BEFORE}
    assert positions_of(after_entries) == positions_of(after_logged) == {AFTER}
    assert positions_of(before_entries).isdisjoint(positions_of(after_entries))


def test_records_both_inspections_write_conform_to_both_history_declarations(
        tmp_path, stage_harness, story_harness, monkeypatch):
    """What each inspection writes is a record the shipped declarations
    accept: the cross-run log's for every line, and the execution history's
    for the run's own history as a whole."""
    before = before_the_stage(tmp_path, stage_harness, "conforming-before",
                              findings=[prestage.OWN_FINDING])
    after, code = after_the_story(tmp_path, story_harness, monkeypatch,
                                  "conforming-after",
                                  findings=[poststory.finding()])
    assert before.code == code == 0

    logged = [*before.log_records, *poststory.history_records(after)]
    assert positions_of(logged) >= {BEFORE, AFTER}, logged
    for record in logged:
        assert costed.problems_with(record) == [], record
    for run_dir in (before.run_dir, poststory.run_dir_of(after)):
        assert schema_validator.validate(
            history_entries(run_dir), HISTORY_SCHEMA) == []


#: The ways an inspection can end other than by being made, each with the
#: reading that says the case reached the path it is named for — so a record
#: carrying the right position is shown to be the record of that path rather
#: than of some earlier one.
PATHS = {
    "not made": lambda entry: (entry["inspection_made"] is False
                               and entry["invocations"] > 0),
    "an unusable file cap": lambda entry: (
        story_inspection.MAX_FILES_KEY in entry["message"]
        and UNUSABLE_CAP in entry["message"]),
    "nothing in scope": lambda entry: (
        entry["scope_files"] == 0 and entry["invocations"] == 0
        and poststory.LEFT_OUT_LABEL in entry["message"]),
    "could not run": lambda entry: BROKEN in entry["message"],
}


def take(path: str, position: str, tmp_path: Path, harness: Path,
         monkeypatch):
    """Drive the inspection at `position` down `path`, constructed rather than
    assumed: a changed path outside every scope, a cap that is no count, an
    invocation that writes nothing, or the first seam of the body broken.

    Returns `(target, run_dir)`.
    """
    changed = [OUTSIDE] if path == "nothing in scope" else [prestage.CHANGED_FILE]
    keys = ({story_inspection.MAX_FILES_KEY: UNUSABLE_CAP}
            if path == "an unusable file cap" else {})
    name = f"{position}-{re.sub(r'[^a-z]+', '-', path)}"
    target, run_dir, config = hand_built_run(tmp_path, name, changed, **keys)
    if path == "could not run":
        monkeypatch.setattr(story_inspection, "max_files", breaks)
    inspect_directly(position, run_dir, target, config, harness, WritesNothing())
    return target, run_dir


@pytest.mark.parametrize("position", [BEFORE, AFTER])
@pytest.mark.parametrize("path", sorted(PATHS))
def test_each_inspection_writes_its_position_on_every_other_path(
        path, position, tmp_path, stage_harness, monkeypatch):
    """One record per path, in the run's own history and in the cross-run
    log, carrying the position of the inspection that took it.

    Driven at each entry point directly, because the paths are the subject and
    a run is not: every one of them ends inside the entry point, and the
    position each passes is what is being read.
    """
    target, run_dir = take(path, position, tmp_path, stage_harness,
                           monkeypatch)

    (entry,) = inspection_entries(run_dir)
    assert PATHS[path](entry), entry
    assert entry["position"] == position

    (logged,) = [one for one in log_records(target)
                 if is_an_inspection_record(one)]
    assert logged["position"] == position
    assert costed.problems_with(logged) == [], logged


def test_the_paths_other_than_made_tell_the_two_inspections_apart_too(
        tmp_path, stage_harness, monkeypatch):
    """The comparison the case above cannot make one parameter at a time: on
    the same path, the two inspections write different values."""
    found = {}
    for position in (BEFORE, AFTER):
        _target, run_dir = take("an unusable file cap", position, tmp_path,
                                stage_harness, monkeypatch)
        found[position] = positions_of(inspection_entries(run_dir))
    assert found == {BEFORE: {BEFORE}, AFTER: {AFTER}}
    assert BEFORE != AFTER


# ==========================================================================
# What carries none
# ==========================================================================


def test_no_accounting_filing_or_abandonment_record_carries_a_position(
        tmp_path, stage_harness):
    """One run that writes every other kind of record the inspection log
    holds: a finding routed to the story, so the verdict is accounted for; one
    held beside it, so the completion filing files it; and a correction pass
    spent and asked for again, so a finding is abandoned.

    The absence is read where the presence is read, in the same history and
    the same log, and the inspection record found there carries a position —
    which is the control: the readings see the field where it is written.
    """
    run = before_the_stage(
        tmp_path, stage_harness, "every-other-kind",
        findings=[prestage.OWN_FINDING, prestage.SIBLING_FINDING],
        verdicts=[prestage.passing_with(prestage.CORRECTABLE_FINDING),
                  prestage.passing_with(prestage.CORRECTABLE_FINDING)])
    assert run.code == 0

    entries = history_entries(run.run_dir)
    others = [entry for entry in entries if entry["event"] in OTHER_KINDS]
    kinds = {entry["event"] for entry in others}
    assert {story_inspection.ACCOUNTING_EVENT,
            story_inspection.FILED_EVENT} < kinds, kinds
    assert [entry for entry in others if "position" in entry] == []
    assert positions_of(inspection_entries(run.run_dir)) == {BEFORE}

    logged = run.log_records
    inspections = [one for one in logged if is_an_inspection_record(one)]
    rest = [one for one in logged if not is_an_inspection_record(one)]
    # One of each other kind, by the fields the declaration says tell them
    # apart: the accounting carries `routed`, an abandonment `abandoned`, and
    # the filing neither.
    assert any("routed" in one for one in rest), rest
    assert any("abandoned" in one for one in rest), rest
    assert any("routed" not in one and "abandoned" not in one
               for one in rest), rest
    assert [one for one in rest if "position" in one] == []
    assert positions_of(inspections) == {BEFORE}


def test_a_broad_record_carries_no_position_beside_a_narrow_record_that_does(
        tmp_path, monkeypatch):
    """The broad inspection is made by no run, so there is nothing for it to
    tell apart. Read out of the same log, by the same reader, as a narrow
    record that carries one — so the absence is the mode deciding rather than
    a reader that has stopped seeing the field.
    """
    target = costed.build_target(
        tmp_path / "broad-beside-narrow",
        **{story_inspection.MAX_FILES_KEY: costed.ROOMY_CAP})
    harness = conftest.materialize_workflow(
        costed.WORKFLOW, tmp_path / "broad-beside-narrow-harness",
        rules=costed.FIXTURE_RULES)
    (harness / "prompts" / inspection.INSPECTOR_PROMPT).write_text(
        "# a template this module wrote\n\nscope_paths:\n{{scope_paths}}\n\n"
        "findings_path:\n{{findings_path}}\n", encoding="utf-8")

    code, _inspector, _runner = costed.narrow_run(
        target, harness, monkeypatch, findings=[costed.finding()])
    assert code == 0
    costed.broad_inspection(target, harness, findings=[])

    by_mode = {one["mode"]: one for one in costed.records(target)}
    assert set(by_mode) == {inspection.MODE_NARROW, inspection.MODE_BROAD}
    assert by_mode[inspection.MODE_NARROW]["position"] == AFTER
    assert "position" not in by_mode[inspection.MODE_BROAD]
    assert costed.problems_with(by_mode[inspection.MODE_BROAD]) == []


def test_no_inspection_record_is_written_without_saying_which_wrote_it(
        tmp_path):
    """Required of the writer, so no path can leave it off: the writer of an
    inspection record refuses a call handed no position, or a position that
    is not one of the two, and writes nothing anywhere; and the writer of the
    other records takes no position at all, so neither of them can carry one.

    The control is the same call handed one, which writes the record with it,
    and an accounting record written through the other writer, which carries
    none.
    """
    target, run_dir, _config = hand_built_run(
        tmp_path, "required", [prestage.CHANGED_FILE])
    counts = dict(findings=0, filed=0, dropped=0, scope_files=0,
                  invocations=0, dedupe_ran=False, inspection_made=False)

    with history_established(target):
        with pytest.raises(TypeError):
            story_inspection._say_inspection(
                run_dir, "a record handed no position", **counts)
        with pytest.raises(TypeError):
            story_inspection._say_inspection(
                run_dir, "a record handed no known position",
                position="neither", **counts)
        assert inspection_entries(run_dir) == []
        assert [one for one in log_records(target)
                if is_an_inspection_record(one)] == []

        assert story_inspection._say_inspection(
            run_dir, "a record handed one", position=BEFORE, **counts) == ""
        assert positions_of(inspection_entries(run_dir)) == {BEFORE}
        assert positions_of(
            one for one in log_records(target)
            if is_an_inspection_record(one)) == {BEFORE}

        with pytest.raises(TypeError):
            story_inspection._say(run_dir, "an accounting handed one",
                                  kind=story_inspection.ACCOUNTING_EVENT,
                                  position=BEFORE, routed=0, acted_on=0)
        story_inspection._say(run_dir, "an accounting",
                              kind=story_inspection.ACCOUNTING_EVENT,
                              routed=0, acted_on=0)
    accounted = [entry for entry in history_entries(run_dir)
                 if entry["event"] == story_inspection.ACCOUNTING_EVENT]
    assert len(accounted) == 1, accounted
    assert "position" not in accounted[0]


# ==========================================================================
# The declaration
# ==========================================================================


def declared_position(declaration: dict) -> dict:
    return declaration["properties"]["position"]


DECLARATIONS = {
    "the run's own history": HISTORY_SCHEMA["items"],
    "the cross-run inspection log": LOG_SCHEMA["items"],
}


@pytest.mark.parametrize("name", sorted(DECLARATIONS))
def test_each_history_schema_declares_the_positions_orchestration_declares(
        name):
    """The values the schema admits are the values the code writes, compared
    in both directions, and the description says what each of them means by
    naming it — a reader of the schema meets each value where it is
    explained."""
    declared = declared_position(DECLARATIONS[name])
    assert set(declared["enum"]) == set(inspection.POSITIONS), name
    for position in inspection.POSITIONS:
        assert position in declared["description"], (name, position)
    assert "position" not in DECLARATIONS[name]["required"], name


def a_narrow_record() -> dict:
    """A narrow inspection record of the cross-run log's shape, carrying the
    position the inspection before the judging stage writes."""
    return {"story_id": prestage.STORY_ID, "mode": inspection.MODE_NARROW,
            "position": BEFORE, "scope_files": 1, "invocations": 1,
            "timestamp": "2026-11-19 00:00:00", "findings": 0, "filed": 0,
            "dropped": 0, "dedupe_ran": False, "inspection_made": True}


def test_a_record_written_before_the_field_existed_still_conforms():
    """History already written is never rewritten, so a narrow record without
    the field must still be one the declaration accepts — and the declaration
    still refuses a position outside the vocabulary, so the acceptance is the
    field being optional rather than the field going unchecked."""
    older = {key: value for key, value in a_narrow_record().items()
             if key != "position"}
    assert costed.problems_with(older) == []
    assert costed.problems_with(a_narrow_record()) == []

    stray = {**a_narrow_record(),
             "position": "-".join(inspection.POSITIONS)}
    assert stray["position"] not in inspection.POSITIONS
    assert costed.problems_with(stray), stray


# ==========================================================================
# The block an inspection appends to the run's log
# ==========================================================================


LABELS = (poststory.TRIMMED_LABEL, poststory.LEFT_OUT_LABEL)


def headings(log: Path) -> list[str]:
    """The line heading each block an inspection appended to `log`: the line
    each run of labelled names follows."""
    if not log.is_file():
        return []
    lines = log.read_text(encoding="utf-8").splitlines()

    def labelled(line: str) -> bool:
        return line.startswith(LABELS)

    return [lines[index - 1] for index in range(1, len(lines))
            if labelled(lines[index]) and not labelled(lines[index - 1])]


def numbers_in(heading: str, story_id: str) -> list[str]:
    """Every number a heading carries other than the ones in the story's id."""
    return re.findall(r"\d+", heading.replace(story_id, ""))


def test_each_block_names_the_inspection_that_wrote_it_and_before_the_stage_the_attempt(
        tmp_path, stage_harness, story_harness, monkeypatch):
    """A retried run inspects before its judging stage once per attempt, so
    its log holds one block per attempt, and the heading is what matches a
    block to the summary of the same attempt.

    Each heading names its own inspection and not the other; the two blocks of
    the retried run carry their two attempts' numbers, and the block after a
    completed story carries no number at all — the control for which is the
    first two, whose headings the same reading finds a number in.
    """
    before = before_the_stage(
        tmp_path, stage_harness, "blocks-before", creates=(OUTSIDE,),
        verdicts=[prestage.failing_into(prestage.RETRY_CATEGORY),
                  prestage.PASS])
    assert before.code == 0
    assert before.state["retry_count"] == 1
    after, code = after_the_story(tmp_path, story_harness, monkeypatch,
                                  "blocks-after", findings=[],
                                  extra_changed=(poststory.OUT_OF_SCOPE_FILE,))
    assert code == 0

    attempts = [before.findings_record(attempt)["attempt"]
                for attempt in (1, 2)]
    written_before = headings(poststory.detail_log_of(before.tree))
    assert len(written_before) == len(attempts), written_before
    for heading, attempt in zip(written_before, attempts):
        assert BEFORE in heading and AFTER not in heading, heading
        assert numbers_in(heading, prestage.STORY_ID) == [str(attempt)], heading

    (written_after,) = headings(poststory.detail_log_of(
        poststory.in_the_runs_tree(after)))
    assert AFTER in written_after and BEFORE not in written_after
    assert numbers_in(written_after, poststory.STORY_ID) == []


# ==========================================================================
# The line that names the log, and a log that cannot be written
# ==========================================================================


def the_log_as_a_line_names_it(tree: Path) -> str:
    """The run's log, repository-relative, as the summary names it."""
    return str(poststory.detail_log_of(tree).relative_to(tree))


def occupied(tree: Path) -> Path:
    """The run's own log in `tree` made unwritable, constructed rather than
    described: a directory stands where the file goes, so the append the
    inspection makes raises rather than writing."""
    path = poststory.detail_log_of(tree)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.mkdir(exist_ok=True)
    return path


#: What the append the inspection makes into an occupied log raises, asked of
#: the same operation by the borrowed module that holds the other unwritable
#: case, so the two cases read the reason one way.
why_it_cannot_be_written = poststory.why_the_log_cannot_be_written


def names_the_log(line: str, tree: Path, reason: str = "") -> bool:
    """Whether `line` names the run's log anywhere but inside `reason` — the
    text of the failure, which may carry the file's own path because that is
    what the operating system reports a failure against."""
    if reason:
        line = line.replace(reason, "")
    return the_log_as_a_line_names_it(tree) in line


def count_under(line: str, label: str) -> str:
    return poststory.segment(line, label).split(";")[0]


class OccupiesTheLog(prestage.Runner):
    """The pre-stage fixture's runner, occupying the run's log as the stage
    before the judging stage finishes — the last moment before the inspection,
    and after the coordinator created the directory holding it. No part of the
    run but the inspection writes that file here: the stage stream the agent
    runner appends to it is a fake's, which writes none."""

    def __call__(self, prompt, *, stage, cwd=None, **keywords):
        answered = super().__call__(prompt, stage=stage, cwd=cwd, **keywords)
        if stage == prestage.VALIDATING:
            occupied(Path(cwd) if cwd else self.target_root)
        return answered


def test_the_summary_names_the_log_only_where_the_names_were_written_there(
        tmp_path, stage_harness):
    """The inspection before the judging stage, on a run whose log cannot be
    written, beside the same run whose log can.

    The writable run's line names the log and its log holds the names. The
    occupied run's line names it nowhere outside the reason it gives, gives
    that reason — the failure the same append raises, asked of the same file —
    keeps the counts the writable run's line carries, and the run completes
    exactly as the writable one does.
    """
    writable = before_the_stage(tmp_path, stage_harness, "log-writable",
                                creates=(OUTSIDE,))
    blocked = before_the_stage(tmp_path, stage_harness, "log-occupied",
                               creates=(OUTSIDE,), runner_type=OccupiesTheLog)

    (writable_entry,) = inspection_entries(writable.run_dir)
    writable_line = writable_entry["message"]
    assert names_the_log(writable_line, writable.tree), writable_line
    assert OUTSIDE in "\n".join(
        poststory.detail_under(writable.tree, poststory.LEFT_OUT_LABEL))

    log = poststory.detail_log_of(blocked.tree)
    assert log.is_dir(), "the run's log was not occupied"
    reason = why_it_cannot_be_written(log)
    (blocked_entry,) = inspection_entries(blocked.run_dir)
    line = blocked_entry["message"]
    assert reason in line, line
    assert not names_the_log(line, blocked.tree, reason), line
    for label in LABELS:
        assert count_under(line, label) == count_under(writable_line, label)

    assert blocked.code == writable.code == 0
    assert blocked.state["status"] == writable.state["status"] == "completed"


@pytest.mark.parametrize("position", [BEFORE, AFTER])
def test_nothing_in_scope_says_how_many_were_left_out_and_where_they_are(
        position, tmp_path, stage_harness):
    """The line either inspection records when nothing the story changed is in
    an inspected scope: how many paths were left out, and the log holding
    them, which holds exactly that many — and, with the log unwritable, the
    same count, the reason, and no log named outside it.

    The names themselves are on neither line, which the log beside the
    writable one is the control for: they moved there rather than being
    absent.
    """
    target, run_dir, config = hand_built_run(
        tmp_path, f"{position}-scope-writable", [OUTSIDE])
    inspect_directly(position, run_dir, target, config, stage_harness,
                     prestage.NoInvocationExpected())
    (entry,) = inspection_entries(run_dir)
    line = entry["message"]
    left_out = poststory.detail_under(target, poststory.LEFT_OUT_LABEL)
    assert any(OUTSIDE in one for one in left_out), left_out
    assert count_under(line, poststory.LEFT_OUT_LABEL) == str(len(left_out))
    assert names_the_log(line, target), line
    assert OUTSIDE not in line, line

    target, run_dir, config = hand_built_run(
        tmp_path, f"{position}-scope-occupied", [OUTSIDE])
    reason = why_it_cannot_be_written(occupied(target))
    inspect_directly(position, run_dir, target, config, stage_harness,
                     prestage.NoInvocationExpected())
    (entry,) = inspection_entries(run_dir)
    blocked = entry["message"]
    assert count_under(blocked, poststory.LEFT_OUT_LABEL) == str(len(left_out))
    assert reason in blocked, blocked
    assert not names_the_log(blocked, target, reason), blocked
    assert entry["position"] == position


# ==========================================================================
# An unusable file cap
# ==========================================================================


#: The wording this story replaced, carried as a literal so the reading below
#: is shown to report a text that names one inspection: it was recorded by
#: both, and was true of one.
SUPERSEDED_CAP_PROBLEM = (
    f"{story_inspection.MAX_FILES_KEY}: {UNUSABLE_CAP!r} is not a positive "
    "integer, so the post-story inspection was not made")


def inspections_named(text: str) -> list[str]:
    """The positions whose spelling `text` carries."""
    return [position for position in inspection.POSITIONS if position in text]


def test_what_a_run_records_about_an_unusable_cap_is_true_of_either_inspection(
        tmp_path, stage_harness, monkeypatch):
    """One account of an unusable cap serves both inspections, so it names
    neither: each inspection's record carries it, and no record names an
    inspection other than the one that wrote it.

    The control is the wording this story replaced, which the same reading
    reports as naming one — it said the inspection after a completed story was
    not made, on the record the inspection before the judging stage wrote too.
    """
    problem = story_inspection.max_files(
        {story_inspection.MAX_FILES_KEY: UNUSABLE_CAP})[1]
    assert problem, "the cap was not found unusable"
    assert inspections_named(problem) == []
    assert inspections_named(SUPERSEDED_CAP_PROBLEM) == [AFTER]

    for position in (BEFORE, AFTER):
        _target, run_dir = take("an unusable file cap", position, tmp_path,
                                stage_harness, monkeypatch)
        (entry,) = inspection_entries(run_dir)
        assert problem in entry["message"], entry
        assert set(inspections_named(entry["message"])) <= {position}, entry
