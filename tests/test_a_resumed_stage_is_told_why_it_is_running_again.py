"""A resumed stage is told why it is running again.

When a stopped run is resumed, the stage it re-enters used to start with no
word of what had happened: the branch already held the earlier work and
perhaps the developer's own fixes, and nothing said so. A re-entry of an
escalated or crashed run now writes a record — an artifact at the run root,
keyed by the entry it opens — and reads it back into the prompt of the stage
the resume entered, on that stage's invocations before the run moves past it.
Until the resumed entry's first verdict, its stages are also shown the latest
verdict of the earlier entry as the most recent verifier finding, where they
used to be shown nothing.

This module drives whole runs under fake runners and reads back the record and
the prompts the stages were handed. The subjects:

  * **the entered stage is given the record as written**, and the record says
    that this is a resume, why the earlier entry stopped in its own recorded
    words, where that entry's retained artifacts and last verdict are, and
    which commits were made on the branch since the escalation commit — the
    developer's, and not the harness's own holding commit;
  * **each stretch of the run has one number** in the lines a resume writes:
    the archive note in events.log and the record both give the stretch that
    ended the resume_count it ran under, and the record names the stretch it
    opens by the count after the resume;
  * **where the run re-entered and why**, for each of the three places a
    resume can enter: the stage `--stage` named, the stage the verifier named,
    and the stage the run stopped at;
  * **why the earlier entry stopped**, read from the escalation's own record
    only for a run the state says escalated: a crashed run's record does not
    repeat the older summary still at the run root, and a missing summary is
    said to be unreadable;
  * **what is still outstanding** — a suite failure, named where its retained
    record now stands — and **which earlier pass carries on**, and **whether
    the story artifact changed**, or that it could not be compared where the
    state recorded no digest of it;
  * **no stage but the entered one is given a record**, not even the entered
    stage once the run has moved past it, and a fresh run, a paused resume and
    a re-run of a check that could not run write none and render none; a
    second resume writes its own record and leaves the first as it was;
  * **the most recent verifier finding across entries** — the earlier entry's
    last verdict before the resumed entry's first, and its own after;
  * **each shipped stage prompt carries the placeholder once**, read as the
    text it is.

Every absence asserted here sits beside what shows the same reading can see
the thing it says is absent:

  * "a later stage renders no record" beside the entered stage's prompt, where
    the same reading finds the record;
  * "the earlier verdict is not named" beside both verdict files kept in the
    entry directory, and the last one named;
  * "the holding commit is not listed" beside the git range the record reads,
    which holds it;
  * "the paragraphs locating the retained artifacts do not name the stretch
    the record opens" beside the record naming that stretch, through the same
    reading of the numbers it names;
  * "a crashed run's record does not carry the summary's reason" beside the
    summary at the run root, which does, and the escalated run's record, which
    carries it;
  * "no outstanding failure, no carried pass" beside the record of a run that
    has one, whose own clause is what is looked for;
  * "a fresh run, a paused resume and a re-run write no record" beside the
    reading's own showing that its pattern matches the name a re-entry
    writes, and the re-entry that writes it;
  * "the story artifact is not said to have changed" beside the amended run,
    whose record says it did, and "a state carrying no digest is not told the
    artifact is the one the run first read" beside the unamended run, whose
    record says exactly that.

Nothing here reaches a model: the inspection module's guard on
`agent_runner.run_agent` is installed for every test and each stage runs
through a fake. Stage names, artifact names and the record's file name are
read off the fixtures and the coordinator, never written here.
"""
from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path

import pytest

import conftest
import context_assembler
import harness_config
import schema_validator
import story_coordinator
import story_inspection
import story_parser

import test_a_check_that_could_not_run_is_run_again_on_resume as rerun
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_red_suite_reaches_the_verifier as red
import test_capacity_pause as capacity
import test_escalation_resume as resume
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
import test_what_became_of_a_finding_is_true_on_every_path as became
from test_a_check_that_could_not_run_is_run_again_on_resume import (  # noqa: F401 - fixtures used by name
    harness,
    make,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)

WRITING, VALIDATING, DOCUMENTING, VERIFYING = resume.STAGE_NAMES

#: The keyword `context_assembler.build_context` takes the record under, and so
#: the key its context carries it under and the placeholder this module's
#: templates render it through. The shipped prompts are read for the key the
#: context actually carries, below, rather than for this name.
RESUME_FIELD = "resume_record"

#: The field the fixture templates render the most recent verdict under,
#: which `conftest.BUILT_PROMPT_FIELDS` already declares.
FINDING_FIELD = "latest_verifier_finding"
assert FINDING_FIELD in conftest.BUILT_PROMPT_FIELDS

#: Every label a template below writes, so a rendered span ends at the next.
LABELS = (*conftest.BUILT_PROMPT_FIELDS, RESUME_FIELD)

#: What a field the context carries as None renders as.
NONE = context_assembler.render("{{absent}}", {"absent": None})

#: The pattern every record a resume writes is named by.
RECORDS = story_coordinator.resume_record_file("*")


def with_the_record(stage_names) -> dict[str, str]:
    """The fixture's template for each stage, with the resume record labelled
    on its own line after every field the fixture already renders."""
    return {name: (conftest.built_stage_prompt(name)
                   + f"{RESUME_FIELD}:\n{{{{{RESUME_FIELD}}}}}\n")
            for name in stage_names}


def rendered(prompt: str, field: str) -> str:
    """The value a fixture template rendered under `field`'s label, up to the
    next label it writes."""
    head = f"\n{field}:\n"
    start = prompt.index(head) + len(head)
    ends = [found for other in LABELS if other != field
            if (found := prompt.find(f"\n{other}:\n", start)) >= 0]
    return prompt[start:min(ends, default=len(prompt))].strip()


def paragraphs(record: str) -> list[str]:
    return [one for one in record.split("\n\n") if one.strip()]


def carrying(record: str, text: str) -> list[str]:
    """The record's paragraphs carrying `text`."""
    return [one for one in paragraphs(record) if text in one]


def records_at(run_dir: Path) -> list[str]:
    """The resume records at a run root, by name.

    Every "writes no record" below rests on this reading, so it first shows
    that the pattern it searches with matches the names a re-entry writes —
    a one-digit entry and a two-digit one — before answering: an empty answer
    then says no record was written, not that the search could find none."""
    for entry in (1, 12):
        assert fnmatch.fnmatch(story_coordinator.resume_record_file(entry),
                               RECORDS), entry
    return sorted(path.name for path in Path(run_dir).glob(RECORDS))


# ==========================================================================
# Escalating a run and resuming it — the escalation-resume module's fixture
# ==========================================================================

#: The verifier's judgement that retrying cannot finish the work, which is
#: what the escalation records as its reason, in words of this module's own.
REASON = ("MARKER-UNFINISHABLE the sample behaviour needs a service this story "
          "may not stand up")
#: The subject of the commit a developer makes before resuming.
DEVELOPER_COMMIT = "MARKER-DEVELOPER-COMMIT the service stood up by hand"


def unfinishable(**extra) -> dict:
    """The second attempt's verdict, judging the work unfinishable by retry."""
    return {**resume.FAIL_FINAL, "unfinishable_by_retry": REASON, **extra}


class Recording(resume.Runner):
    """The escalation-resume module's fake runner, keeping every prompt it was
    handed, in order, beside the stage it was handed to."""

    def __init__(self, *args, **keywords):
        super().__init__(*args, **keywords)
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, prompt, *, stage, **keywords):
        self.prompts.append((stage, prompt))
        return super().__call__(prompt, stage=stage, **keywords)


@pytest.fixture
def told(tmp_path: Path) -> Path:
    """A harness root carrying the escalation-resume workflow, with templates
    that render the resume record, committed so a resume's guard can read its
    revision."""
    root = conftest.materialize_workflow(
        resume.WORKFLOW, tmp_path / "told-harness",
        prompts=with_the_record(resume.STAGE_NAMES))
    resume.init_repo(root)
    return root


def escalated(tmp_path: Path, harness_root: Path, name: str,
              **extra) -> tuple[Path, Recording]:
    """A run that retries once and escalates on its second verdict, judged
    unfinishable by retry — `extra` added to that verdict."""
    target = resume.build_target(tmp_path / name)
    runner = Recording(target, {WRITING: [resume.creates_a_module] * 2},
                       [resume.FAIL_RETRY, unfinishable(**extra)])
    code, _ = resume.run(target, harness_root, runner=runner)
    assert code == 2
    assert resume.state_of(target)["status"] == "escalated"
    return target, runner


def developer_commits(target: Path) -> None:
    """What a developer does before resuming: a change, committed on the
    story branch, so the resume's guard sees the branch moved."""
    resume.change_the_code(target)
    resume.ready_to_resume(target, DEVELOPER_COMMIT)


def resumed(target: Path, harness_root: Path, *, verdicts=(resume.PASS,),
            start_stage: str | None = None) -> tuple[int, Recording]:
    runner = Recording(target, {WRITING: [resume.edits_the_module]},
                       list(verdicts))
    code, _ = resume.run(target, harness_root, runner=runner,
                         start_stage=start_stage)
    return code, runner


def record_of(target: Path, entry: int = 1) -> str:
    return (resume.run_dir_of(target)
            / story_coordinator.resume_record_file(entry)).read_text(
        encoding="utf-8")


def since_the_escalation(target: Path) -> list[str]:
    """The subjects of the commits on the story branch after the escalation
    commit the state recorded — the range the record lists."""
    state = resume.state_of(target)
    return resume.git(resume.working_tree(target), "log", "--format=%s",
                      f"{state['escalation_commit']}..{state['branch']}"
                      ).stdout.splitlines()


# ==========================================================================
# The record the entered stage is given
# ==========================================================================


def test_the_stage_a_resume_entered_is_given_the_record_the_coordinator_wrote(
        tmp_path, told):
    """The run escalates on its second attempt with the verifier's judgement
    as its reason; the developer commits a change and resumes. The record is
    written at the run root under the name keyed by the entry the resume
    opened, and the stage the resume entered is handed it as written.

    It says why the earlier entry stopped in that entry's own recorded words,
    names the directory the earlier entry's artifacts were moved into and the
    last verdict there — not the first, which is kept beside it — and lists
    the developer's commit among those made since the escalation commit while
    leaving out the escalation's own holding commit, which the same range
    holds."""
    target, _ = escalated(tmp_path, told, "escalated")
    run_dir = resume.run_dir_of(target)
    stopped_at = resume.state_of(target)["current_stage"]
    developer_commits(target)
    since = since_the_escalation(target)
    holding = story_coordinator.escalation_commit_subject(
        resume.STORY_ID, stopped_at)
    assert holding in since and DEVELOPER_COMMIT in since            # control

    code, runner = resumed(target, told)
    assert code == 0
    assert records_at(run_dir) == [story_coordinator.resume_record_file(1)]
    record = record_of(target)
    entered, prompt = runner.prompts[0]
    assert entered == stopped_at
    assert rendered(prompt, RESUME_FIELD) == record.strip()

    assert carrying(record, REASON)
    earlier = story_coordinator.entry_dir(run_dir, 1)
    assert carrying(record, str(earlier.relative_to(run_dir)))
    first, last = (earlier / "verification" / f"iteration-{number}.json"
                   for number in (1, 2))
    assert first.is_file() and last.is_file()                        # control
    assert carrying(record, str(last.relative_to(run_dir)))
    assert not carrying(record, str(first.relative_to(run_dir)))
    assert carrying(record, DEVELOPER_COMMIT)
    assert not carrying(record, holding)


#: A stretch of the run named by number, as the lines a resume writes name
#: one: the word and the number written after it, at the head of a sentence or
#: inside one.
ENTRY_NAMED = re.compile(r"\bentry (\d+)\b", re.IGNORECASE)


def entries_named(text: str) -> set[int]:
    """The stretches of the run a text names by number."""
    return {int(number) for number in ENTRY_NAMED.findall(text)}


def test_the_archive_note_and_the_record_give_each_stretch_one_number(
        tmp_path, told):
    """A stretch of the run is numbered by the resume_count it ran under. The
    first resume ends the stretch numbered by the count the state held before
    it, moves that stretch's records into the first entry directory, and
    opens the stretch numbered by the count the state holds after it.

    The archive note in events.log — the line naming that directory — gives
    the stretch that ended the count read before the resume, and so do the
    record's paragraphs locating that stretch's retained artifacts under the
    same directory. The record names the stretch it opens by the count read
    after the resume, and in none of those paragraphs. Every number is read
    off the states, none typed here, and the two counts differ, which is what
    tells a note giving the ended stretch the new stretch's number apart from
    one giving it its own. The opening's absence from the retained-artifact
    paragraphs is read beside the record naming it, through the same
    reading."""
    target, _ = escalated(tmp_path, told, "escalated")
    run_dir = resume.run_dir_of(target)
    before = story_coordinator.load_state(run_dir).resume_count
    developer_commits(target)

    code, _ = resumed(target, told)
    assert code == 0
    after = story_coordinator.load_state(run_dir).resume_count
    assert after != before                                           # control
    retained = str(story_coordinator.entry_dir(run_dir, 1).relative_to(run_dir))

    (note,) = [line for line in (run_dir / "events.log").read_text(
        encoding="utf-8").splitlines() if retained in line]
    assert entries_named(note) == {before}

    record = record_of(target)
    located = carrying(record, retained)
    assert located
    assert entries_named("\n\n".join(located)) == {before}
    assert entries_named(record) == {before, after}                  # control
    opening = [one for one in paragraphs(record) if after in entries_named(one)]
    assert opening
    assert not [one for one in opening if retained in one]


#: The three places a resume can enter, each with the run that sends it there:
#: the `--stage` given, the stage the verifier named beside its judgement,
#: and — given neither — the stage the run stopped at. The first two name a
#: stage other than the one the run stopped at, so the record's stage says
#: which of them it came from.
ENTRIES = {
    "the --stage given": ({}, WRITING, story_coordinator.ENTRY_FROM_FLAG),
    "the stage the verifier named": (
        {story_coordinator.RESUME_STAGE_FIELD: VALIDATING}, None,
        story_coordinator.ENTRY_FROM_VERIFIER),
    "the stage the run stopped at": ({}, None, story_coordinator.ENTRY_FROM_STOP),
}
SOURCES = [source for _, _, source in ENTRIES.values()]


@pytest.mark.parametrize("entry", sorted(ENTRIES))
def test_the_record_says_where_the_run_re_entered_and_why(tmp_path, told, entry):
    """Wherever the resume enters, the stage it entered is the first invoked
    and is handed the record, and the record names that stage in the clause
    saying where it came from — the --stage given, the stage the verifier
    named, or the stage the run stopped at — and neither of the other two."""
    extra, start_stage, source = ENTRIES[entry]
    target, _ = escalated(tmp_path, told, entry.replace(" ", "-"), **extra)
    stopped_at = resume.state_of(target)["current_stage"]
    expected = start_stage or extra.get(story_coordinator.RESUME_STAGE_FIELD) \
        or stopped_at
    developer_commits(target)

    code, runner = resumed(target, told, start_stage=start_stage)
    assert code == 0
    record = record_of(target)
    entered, prompt = runner.prompts[0]
    assert entered == expected
    assert rendered(prompt, RESUME_FIELD) == record.strip()
    (where,) = carrying(record, source)
    assert expected in where
    for other in SOURCES:
        if other != source:
            assert other not in record, other


def test_no_stage_but_the_entered_one_is_given_the_record(tmp_path, told):
    """Resumed with --stage at the first stage, the resumed entry's verdict
    fails and routes a retry back to that stage. The record is in the entered
    stage's first prompt and in none after it: not the stages after it, and
    not the entered stage itself once the run has moved past it. The entered
    stage's own prompt, read the same way, is the control."""
    target, _ = escalated(tmp_path, told, "moves-past")
    developer_commits(target)

    code, runner = resumed(target, told, start_stage=WRITING,
                           verdicts=[resume.failing(3, retry=True), resume.PASS])
    assert code == 0
    stages = [stage for stage, _ in runner.prompts]
    assert stages.count(WRITING) == 2, stages
    assert set(resume.STAGE_NAMES) <= set(stages)
    (first_stage, first), *later = runner.prompts
    assert first_stage == WRITING
    assert rendered(first, RESUME_FIELD) == record_of(target).strip()  # control
    for stage, prompt in later:
        assert rendered(prompt, RESUME_FIELD) == NONE, stage


# ==========================================================================
# Why the earlier entry stopped
# ==========================================================================


def summary_at(run_dir: Path) -> Path:
    """The escalation summary at the run root, found as the one record there
    carrying the reason this module's verdict gave, rather than by a name."""
    (found,) = [path for path in Path(run_dir).iterdir()
                if path.is_file() and path.suffix == ".md"
                and REASON in path.read_text(encoding="utf-8")
                and not fnmatch.fnmatch(path.name, RECORDS)]
    return found


def test_the_record_says_why_the_earlier_entry_stopped_from_its_own_stop(
        tmp_path, told):
    """Three runs escalated the same way. Resumed as escalated, the record
    gives the escalation's recorded reason. Recorded as crashed — the state
    says running — it does not: the summary at the run root is an older stop's
    and still carries that reason, but nothing recorded why this entry ended,
    and the record says something else in that place. With the summary gone,
    the escalated resume's record says the reason could not be read."""
    escalated_target, _ = escalated(tmp_path, told, "said-escalated")
    developer_commits(escalated_target)
    assert resumed(escalated_target, told)[0] == 0
    said = paragraphs(record_of(escalated_target))
    (why,) = [index for index, one in enumerate(said) if REASON in one]

    crashed_target, _ = escalated(tmp_path, told, "said-crashed")
    crashed_dir = resume.run_dir_of(crashed_target)
    assert REASON in story_coordinator.escalation_reason(crashed_dir)  # control
    resume.crashed(crashed_target)
    assert resumed(crashed_target, told)[0] == 0
    crashed = record_of(crashed_target)
    assert REASON not in crashed

    gone_target, _ = escalated(tmp_path, told, "summary-gone")
    gone_dir = resume.run_dir_of(gone_target)
    summary_at(gone_dir).unlink()
    assert story_coordinator.escalation_reason(gone_dir) is None
    developer_commits(gone_target)
    assert resumed(gone_target, told)[0] == 0
    gone = record_of(gone_target)
    assert REASON not in gone

    crashed_why, gone_why = paragraphs(crashed)[why], paragraphs(gone)[why]
    assert "could not be read" in gone_why
    assert "could not be read" not in crashed_why
    assert len({said[why], crashed_why, gone_why}) == 3


# ==========================================================================
# What is outstanding, what carries, what changed
# ==========================================================================


def test_the_record_names_an_outstanding_suite_failure_where_its_record_now_is(
        tmp_path, told):
    """The red-suite module's run: the declaring stage leaves the suite red,
    the verdict over it passes, and the run escalates at the end with the
    failure outstanding. Resumed, the record names the failure in a clause of
    its own, by the stage that left it, at the path the resume moved its
    retained record to — where that record now is. A run escalated with no
    failure outstanding, resumed the same way, carries no such clause."""
    harness_root = conftest.materialize_workflow(
        red.WORKFLOW, tmp_path / "red-harness", prompts=red.PROMPTS)
    target = red.build_suite_target(tmp_path / "red-target",
                                    workflow=red.WORKFLOW["name"])
    plan = {red.DECLARING: [red.BROKEN], red.BETWEEN: [red.BROKEN],
            red.JUDGING: [red.BROKEN]}
    code, _, run_dir = red.drive(target, harness_root, plan, [red.PASSES])
    assert code == 2
    outstanding = red.state_of(run_dir)["unshadowed_suite_failure"]
    assert outstanding

    red.drive(target, harness_root, plan, [red.PASSES])
    record = (run_dir / story_coordinator.resume_record_file(1)).read_text(
        encoding="utf-8")
    moved_to = str(story_coordinator.entry_dir(run_dir, 1).relative_to(run_dir)
                   / outstanding["result_path"])
    assert (run_dir / moved_to).is_file()
    (clause,) = carrying(record, moved_to)
    assert outstanding["stage"] in clause
    lead = clause.split(":")[0]

    plain, _ = escalated(tmp_path, told, "nothing-outstanding")
    developer_commits(plain)
    assert resumed(plain, told)[0] == 0
    assert lead not in record_of(plain)


def test_the_record_names_the_earlier_pass_that_carries_on(tmp_path, filings):
    """The finding-paths module's run whose repair pass the run ceiling
    stopped before its stage: no verification judged that pass, so the resume
    carries it, and the record names the pass's own record and its stage.
    The control is the same run whose verdict routed a retry instead of a
    pass, which the ceiling stopped the same way: its record names no pass."""
    def stopped_and_resumed(name: str, verdict: dict):
        target, harness_root = became.fresh(
            tmp_path, name, ceiling=became.CEILINGS["stopped by the ceiling"])
        run = became.drive(target, harness_root, tmp_path,
                           per_attempt=[[became.FOUND]],
                           verdicts=[verdict, became.PASS],
                           costs=became.PASS_COSTS, name=name)
        assert run.code == 2
        assert run.state["stopped_on_cost"] is True
        stopped = run.state
        filed_once.ready_to_resume(run, f"MARKER-RESUMED {name}")
        again = became.drive(target, harness_root, tmp_path, per_attempt=[[]],
                             verdicts=[became.PASS], name=f"{name}-resumed")
        return stopped, (again.run_dir / story_coordinator.resume_record_file(
            1)).read_text(encoding="utf-8")

    stopped, record = stopped_and_resumed(
        "carried", became.verdict(repair=[became.repair_of(became.FOUND)]))
    assert stopped["repair_pass_count"] == 1
    pass_record = story_coordinator.repair_pass_result_file(
        decided.REPAIR_ARTIFACT, stopped["repair_pass_count"])
    (clause,) = carrying(record, pass_record)
    assert stopped["current_stage"] in clause

    stopped, control = stopped_and_resumed(
        "retried", inspected.failing_into(inspected.RETRY_CATEGORY))
    assert stopped["repair_pass_count"] == 0
    assert stopped["retry_count"] == 1
    assert pass_record not in control
    assert clause.split(":")[0] not in control


def test_the_record_says_whether_the_story_artifact_changed(tmp_path, told):
    """Three runs escalated the same way. Before one resume the developer
    amends the story, before another not, and the third's state is left
    carrying no digest of the artifact, as a state the run recorded none in
    does. Each record has one clause about the story artifact, and the three
    say different things: the amended one that it changed, the unamended one
    that it did not, and the third that it could not be compared — neither
    that it changed nor what the unamended record says, since nothing was
    recorded to compare the artifact against."""
    amended, _ = escalated(tmp_path, told, "amended")
    resume.amend_the_story(amended)
    developer_commits(amended)
    assert resumed(amended, told)[0] == 0

    kept, _ = escalated(tmp_path, told, "kept")
    developer_commits(kept)
    assert resumed(kept, told)[0] == 0

    unrecorded, _ = escalated(tmp_path, told, "unrecorded")
    assert resume.state_of(unrecorded)["story_digest"]               # control
    resume.write_state(unrecorded, story_digest="")
    developer_commits(unrecorded)
    assert resumed(unrecorded, told)[0] == 0

    (changed,) = carrying(record_of(amended), "story artifact")
    (unchanged,) = carrying(record_of(kept), "story artifact")
    (uncompared,) = carrying(record_of(unrecorded), "story artifact")
    assert len({changed, unchanged, uncompared}) == 3
    assert "changed" in changed
    assert "changed" not in unchanged
    assert "changed" not in uncompared
    assert unchanged not in uncompared
    assert "could not be compared" in uncompared
    assert "could not be compared" not in unchanged


# ==========================================================================
# Runs that write no record, and a second resume
# ==========================================================================


def test_a_fresh_run_writes_no_record_and_a_second_resume_writes_its_own(
        tmp_path, told):
    """A fresh run renders no record in any prompt and writes none. Its first
    resume writes the first entry's record; resumed a second time after
    escalating again, the run writes the second entry's record beside it,
    naming the directory the second resume moved the first resumed entry
    into, and leaves the first record's bytes as they were."""
    target, fresh = escalated(tmp_path, told, "twice")
    run_dir = resume.run_dir_of(target)
    assert records_at(run_dir) == []
    assert fresh.prompts
    for stage, prompt in fresh.prompts:
        assert rendered(prompt, RESUME_FIELD) == NONE, stage

    developer_commits(target)
    code, _ = resumed(target, told, verdicts=[unfinishable()])
    assert code == 2
    first = record_of(target, 1)
    assert records_at(run_dir) == [story_coordinator.resume_record_file(1)]

    developer_commits(target)
    assert resumed(target, told)[0] == 0
    assert records_at(run_dir) == sorted(
        story_coordinator.resume_record_file(entry) for entry in (1, 2))
    assert record_of(target, 1) == first
    second = record_of(target, 2)
    assert second != first
    assert carrying(second, str(
        story_coordinator.entry_dir(run_dir, 2).relative_to(run_dir)))


class CapacityRecording(capacity.Runner):
    """The capacity module's fake runner, keeping every prompt it was handed."""

    def __init__(self, *args, **keywords):
        super().__init__(*args, **keywords)
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, prompt, *, stage, **keywords):
        self.prompts.append((stage, prompt))
        return super().__call__(prompt, stage=stage, **keywords)


def test_a_paused_resume_writes_no_record_and_renders_none(tmp_path):
    """A run paused because capacity ran out, continued by a later run: no
    entry is opened, so no record is written, and the stages the continuation
    invokes render the field as empty. The continuation's prompts carry the
    field's label, so the reading is looking where a record would be."""
    root = conftest.materialize_workflow(
        capacity.WORKFLOW, tmp_path / "pause-harness", rules=capacity.RULES,
        prompts=with_the_record(
            [stage["name"] for stage in capacity.WORKFLOW["stages"]]))
    capacity._init(root, "harness")
    target = capacity.build_target(tmp_path / "paused")
    capacity.run(target, root, capacity.Runner(target, {0: capacity.stop(None)}))
    assert capacity.state_of(target)["status"] == "paused"

    continued = CapacityRecording(target)
    assert capacity.run(target, root, continued) == 0
    assert records_at(capacity.run_dir_of(target)) == []
    assert continued.prompts
    for stage, prompt in continued.prompts:
        assert f"\n{RESUME_FIELD}:\n" in prompt                       # control
        assert rendered(prompt, RESUME_FIELD) == NONE, stage


class RerunRecording(rerun.Runner):
    """The unrun-check module's fake runner, keeping every prompt it was
    handed."""

    def __init__(self, *args, **keywords):
        super().__init__(*args, **keywords)
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, prompt, *, stage, **keywords):
        self.prompts.append((stage, prompt))
        return super().__call__(prompt, stage=stage, **keywords)


def test_a_re_run_of_a_check_that_could_not_run_writes_no_record(
        tmp_path, make, monkeypatch):
    """A run stopped because the suite run after its first stage could not
    start, resumed once the machine is fixed: the check is run again in place,
    without that stage's turn and with no entry opened, so no record is
    written and the stages after it render the field as empty. The inspection
    is replaced as the unrun-check module replaces it, so nothing reaches a
    model."""
    monkeypatch.setattr(story_inspection, "inspect_before_stage",
                        lambda *args, **keywords: None)
    stop = rerun.SUITE_RUN_STOP
    subject = make("rerun")
    subject.harness = conftest.materialize_workflow(
        rerun.WORKFLOW, tmp_path / "rerun-harness",
        prompts=with_the_record(rerun.STAGE_NAMES))
    conftest.init_repository(subject.harness, "the harness these runs read")
    seam = rerun.Seam()
    rerun.break_the_environment(subject, stop, seam)
    first = RerunRecording(subject, edits_governed=stop.edits_governed)
    assert rerun.drive(subject, first) == 2
    assert rerun.recorded(subject, story_coordinator.UNRUN_CHECK) == stop.check

    rerun.fix_the_environment(subject, stop, seam)
    again = RerunRecording(subject, edits_governed=stop.edits_governed)
    assert rerun.drive(subject, again) == 0
    assert stop.stage not in [stage for stage, _ in again.prompts]
    assert records_at(subject.run_dir) == []
    assert again.prompts
    for stage, prompt in again.prompts:
        assert f"\n{RESUME_FIELD}:\n" in prompt                       # control
        assert rendered(prompt, RESUME_FIELD) == NONE, stage


# ==========================================================================
# The most recent verifier finding across entries
# ==========================================================================


def test_a_resumed_entry_sees_the_earlier_entrys_last_verdict_until_its_own(
        tmp_path, told):
    """Resumed at the first stage, the entered stage's prompt shows the last
    verdict of the earlier entry — the second attempt's, not the first's — as
    the most recent verifier finding. Once the resumed entry's own verdict
    has routed a retry back to that stage, its prompt shows that verdict
    instead. The fresh run's first prompt, which had no verdict to show,
    shows nothing: the control that the field is read where it is rendered."""
    target, fresh = escalated(tmp_path, told, "findings")
    run_dir = resume.run_dir_of(target)
    assert rendered(fresh.prompts[0][1], FINDING_FIELD) == NONE    # control
    earlier = story_coordinator.entry_dir(run_dir, 1) / "verification"
    developer_commits(target)

    resumed_verdict = resume.failing(3, retry=True)
    code, runner = resumed(target, told, start_stage=WRITING,
                           verdicts=[resumed_verdict, resume.PASS])
    assert code == 0
    first_seen, *_, second_seen = [prompt for stage, prompt in runner.prompts
                                   if stage == WRITING]
    assert json.loads(rendered(first_seen, FINDING_FIELD)) == json.loads(
        (earlier / "iteration-2.json").read_text(encoding="utf-8"))
    assert json.loads((earlier / "iteration-1.json").read_text(
        encoding="utf-8")) != json.loads(rendered(first_seen, FINDING_FIELD))
    assert json.loads(rendered(second_seen, FINDING_FIELD)) == resumed_verdict


# ==========================================================================
# The shipped stage prompts
# ==========================================================================


#: This repository's root. The shipped stage prompts are the subject of the
#: test below, so they are read from here, under the name the scan in
#: tests/test_baseline_honesty.py recognises, which holds the read to the
#: reason declared there.
REPO_ROOT = conftest.HARNESS_ROOT


def shipped_stage_prompts() -> list[str]:
    """Every prompt a shipped workflow names for one of its stages."""
    names: set[str] = set()
    for path in (REPO_ROOT / "workflows").glob("*.json"):
        for stage in json.loads(path.read_text(encoding="utf-8"))["stages"]:
            names.add(stage["prompt"])
    return sorted(names)


def test_each_shipped_stage_prompt_carries_the_record_placeholder_once(
        tmp_path, target_root):
    """The key the assembled context carries a record under is found by the
    value handed in, under a workflow and a harness root this test builds,
    and each prompt a shipped workflow names for a stage carries its
    placeholder exactly once."""
    workflow = conftest.build_workflow(conftest.workflow_stage())
    harness = conftest.materialize_workflow(workflow, tmp_path / "keyed-harness")
    config = harness_config.load_config(target_root)
    story_text = (target_root / ".harness" / "stories"
                  / f"{conftest.SAMPLE_STORY_ID}.yaml").read_text()
    run_dir = conftest.run_dir_for(target_root)
    run_dir.mkdir(parents=True, exist_ok=True)
    sentinel = "MARKER-RESUME-RECORD the record handed in"
    context = context_assembler.build_context(
        story_text=story_text,
        story=story_parser.parse(story_text, schema_validator.load_schema("story")),
        run_dir=run_dir, target_root=target_root, harness_root=harness,
        config=config, rules=harness_config.load_rules(harness),
        workflow=workflow, retry_count=0,
        **{RESUME_FIELD: sentinel})
    (key,) = [name for name, value in context.items() if value == sentinel]
    names = shipped_stage_prompts()
    assert names
    for name in names:
        text = (REPO_ROOT / "prompts" / name).read_text(encoding="utf-8")
        assert text.count(f"{{{{{key}}}}}") == 1, name
