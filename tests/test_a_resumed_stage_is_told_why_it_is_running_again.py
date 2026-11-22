"""A resumed stage is told why it is running again.

When a stopped run is resumed, the stage it re-enters used to start with no
word of what had happened: the branch already held the earlier work and
perhaps the developer's own fixes, and nothing said so. A re-entry of an
escalated or crashed run now writes a record — an artifact at the run root,
keyed by the entry it opens — and reads it back into the prompt of the stage
the resume entered, on every invocation of that stage until another stage
runs, however a pause or a check that could not run is continued meanwhile.
Which stage the record is due to is kept on the run's state, so a process
continuing the run reads it there rather than in the memory of the process
that wrote the record. Until the resumed entry's first verdict, its stages are
also shown the latest verdict of the earlier entry as the most recent verifier
finding, where they used to be shown nothing.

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
  * **the record stays with the entered stage until another stage runs**:
    that stage is handed it on every invocation before then, whether the run
    waited out a pause in place, paused because capacity ran out or its agent
    could not log in and was continued by a later process, or stopped because
    a check after the stage could not run and was continued by running that
    check again; a record the state says is due and that cannot be read stops
    the run, naming it, before the stage is invoked; and a state file written
    before the state kept which stage the record is due to continues with no
    stage handed one;
  * **no stage but the entered one is given a record**, not even the entered
    stage once another stage has run, however the run is continued after that
    — in place, in a later process that `--stage` sends back to the entered
    stage, or by a re-run of a check; a fresh run, a paused resume and a re-run
    of a check that could not run write no record of their own, and in a run
    never re-entered they render none; a second resume writes its own record
    and leaves the first as it was;
  * **the most recent verifier finding across entries** — the earlier entry's
    last verdict before the resumed entry's first, and its own after;
  * **each shipped stage prompt carries the placeholder once**, read as the
    text it is.

Every absence asserted here sits beside what shows the same reading can see
the thing it says is absent:

  * "a later stage renders no record" beside the entered stage's prompt, where
    the same reading finds the record — and, for a run that moved past the
    entered stage before it paused, beside a mutant coordinator whose stage
    loop never empties the stage the record is due to, under which the stage
    `--stage` sends the continuation back to is handed it;
  * "the stage is not invoked over a record that cannot be read" beside the
    same pause continued with its record intact, where the same runner sees
    the stage invoked and handed the record;
  * "a state file without the due stage hands no stage the record" beside the
    re-entry's own invocation, handed the record while the state still carried
    it;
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

import agent_runner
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
import test_a_run_whose_agent_cannot_log_in_pauses as login
import test_capacity_pause as capacity
import test_escalation_resume as resume
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
import test_what_became_of_a_finding_is_true_on_every_path as became
from test_a_check_that_could_not_run_is_run_again_on_resume import (  # noqa: F401 - fixtures used by name
    harness,
    make,
    seam,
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


class KeepsPrompts:
    """Put ahead of another module's fake runner, keeps every prompt that
    runner is handed, in order, beside the stage it was handed to, and leaves
    what the runner does with it to the runner."""

    def __init__(self, *args, **keywords):
        super().__init__(*args, **keywords)
        self.prompts: list[tuple[str, str]] = []

    def __call__(self, prompt, *, stage, **keywords):
        self.prompts.append((stage, prompt))
        return super().__call__(prompt, stage=stage, **keywords)


class Recording(KeepsPrompts, resume.Runner):
    """The escalation-resume module's fake runner, keeping every prompt it was
    handed."""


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


class CapacityRecording(KeepsPrompts, login.LoggedOut):
    """The login module's extension of the capacity module's fake runner —
    whose chosen invocations return the result named for them, a capacity
    stop, a login stop or an ordinary failure, and whose others do their
    stage's work — keeping every prompt it was handed."""


#: The stages of the capacity module's workflow, in order.
PAUSE_STAGES = [stage["name"] for stage in capacity.WORKFLOW["stages"]]


@pytest.fixture
def pause_harness(tmp_path: Path) -> Path:
    """A harness root carrying the capacity module's workflow, with templates
    that render the resume record, committed as that module commits its
    own."""
    root = conftest.materialize_workflow(
        capacity.WORKFLOW, tmp_path / "pause-harness", rules=capacity.RULES,
        prompts=with_the_record(PAUSE_STAGES))
    capacity._init(root, "harness")
    return root


def test_a_paused_resume_writes_no_record_and_renders_none(tmp_path,
                                                          pause_harness):
    """A run never re-entered, paused because capacity ran out, continued by a
    later run: no entry is opened, so no record is written, and the stages the
    continuation invokes render the field as empty. The continuation's prompts
    carry the field's label, so the reading is looking where a record would
    be."""
    root = pause_harness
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


class RerunRecording(KeepsPrompts, rerun.Runner):
    """The unrun-check module's fake runner, keeping every prompt it was
    handed."""


def test_a_re_run_of_a_check_that_could_not_run_writes_no_record(
        tmp_path, make, monkeypatch):
    """A run never re-entered, stopped because the suite run after its first
    stage could not start, resumed once the machine is fixed: the check is run
    again in place, without that stage's turn and with no entry opened, so no
    record is written and the stages after it render the field as empty. The
    inspection is replaced as the unrun-check module replaces it, so nothing
    reaches a model."""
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
# The record across a pause and a re-run
# ==========================================================================

PAUSE_WRITING, PAUSE_VERIFYING = PAUSE_STAGES


def due_record(run_dir: Path) -> Path:
    """The record the run's current entry opened with, named by the entry the
    state records rather than by a number written here."""
    return Path(run_dir) / story_coordinator.resume_record_file(
        story_coordinator.load_state(run_dir).resume_count)


def capacity_ran_out(offset: float | None) -> agent_runner.AgentResult:
    """What `run_agent` returns for an invocation stopped because capacity ran
    out: its reset `offset` seconds after the moment the capacity module's
    fixed clock reads, which is the clock `run_once` hands every run here, or
    no reset time at all where `offset` is None."""
    return agent_runner.AgentResult(
        ok=False, result_text="capacity ran out",
        capacity=capacity.stop(offset, now=capacity.NOW))


def run_once(target: Path, harness_root: Path, runner, *,
             start_stage: str | None = None, slept: list | None = None,
             coordinator=story_coordinator) -> int:
    """One `run_story` of the capacity module's story, as a later `l5-run`
    makes it: handed the fixed clock every reset here is set against and a
    sleep that records a wait rather than waiting, and run by `coordinator`'s
    `run_story`."""
    return coordinator.run_story(
        capacity.STORY_ID, harness_root, target, runner,
        start_stage=start_stage,
        sleep=(slept if slept is not None else []).append,
        clock=capacity.fixed_clock)


def escalated_on_its_budget(tmp_path: Path, harness_root: Path,
                            name: str) -> Path:
    """The capacity module's target, run until its writing stage has failed
    once more than its self-route budget allows and the run escalated — a stop
    the resume guard admits with nothing changed, since the resume restores
    the budget whose exhaustion stopped it. The target ignores its run
    directory, as that module's `longer` fixture has its targets do, so a
    record or a state file changed below leaves the tree a resume's clean-tree
    pre-flight reads as the run left it."""
    target = capacity.build_target(tmp_path / name)
    runs_dir = harness_config.load_config(target)["runs_dir"]
    capacity.write(target / ".gitignore", f"{runs_dir}/\n")
    conftest.commit_setup(target, "ignore the run directory")
    budget = capacity.budget_of(PAUSE_WRITING, capacity.WORKFLOW)
    assert capacity.run(target, harness_root, capacity.Runner(
        target, capacity.failing(budget + 1))) == 2
    assert capacity.state_of(target)["status"] == "escalated"
    return target


def reentered(tmp_path: Path, harness_root: Path, name: str, results: dict, *,
              slept: list | None = None, coordinator=story_coordinator,
              ) -> tuple[Path, CapacityRecording, int]:
    """`escalated_on_its_budget`'s run resumed once, so the re-entry enters the
    writing stage it stopped at and writes its record for that stage, with the
    re-entry's invocations returning `results` where they name one. Answers
    the target, the re-entry's runner and its exit code."""
    target = escalated_on_its_budget(tmp_path, harness_root, name)
    runner = CapacityRecording(target, results)
    code = run_once(target, harness_root, runner, slept=slept,
                    coordinator=coordinator)
    assert story_coordinator.load_state(
        capacity.run_dir_of(target)).resume_count == 1
    return target, runner, code


def stages_of(prompts: list[tuple[str, str]]) -> list[str]:
    return [stage for stage, _ in prompts]


def test_a_pause_continued_by_a_later_process_gives_the_entered_stage_the_record_the_wait_gives_it(
        tmp_path, pause_harness):
    """The stage a resume entered is stopped on its first invocation because
    capacity ran out. Where the stop carried a reset inside the configured
    bound, the run waits it out in place; where it carried none, the process
    exits and a later run continues it with nothing carried in memory. Either
    way the stage then fails once at its work and runs again in place before
    it completes, so it is invoked twice more before the judging stage runs.

    In both, every invocation of the entered stage — the one the stop
    interrupted and each after it — is handed the record its re-entry wrote,
    as written, and the judging stage after it none, where the same reading
    finds the record in the entered stage's prompts. The in-place run is shown
    to have waited, in its own process, by the sleep it was handed. Neither run
    writes a record of its own, and the later process leaves the re-entry's
    record as it was."""
    slept: list[float] = []
    waited, in_place, code = reentered(
        tmp_path, pause_harness, "waits-in-place",
        {0: capacity_ran_out(capacity.INSIDE_THE_BOUND), 1: login.failed()},
        slept=slept)
    assert code == 0
    assert sum(slept) == float(capacity.INSIDE_THE_BOUND + capacity.MARGIN)

    exited, entered, code = reentered(tmp_path, pause_harness, "exits",
                                      {0: capacity_ran_out(None)})
    assert code == story_coordinator.PAUSE_EXIT_CODE
    written = due_record(capacity.run_dir_of(exited)).read_text(encoding="utf-8")
    continued = CapacityRecording(exited, {0: login.failed()})
    assert run_once(exited, pause_harness, continued) == 0
    assert due_record(capacity.run_dir_of(exited)).read_text(
        encoding="utf-8") == written

    for target, invoked in ((waited, in_place.prompts),
                            (exited, entered.prompts + continued.prompts)):
        run_dir = capacity.run_dir_of(target)
        record = due_record(run_dir)
        assert records_at(run_dir) == [record.name]
        assert stages_of(invoked) == [PAUSE_WRITING] * 3 + [PAUSE_VERIFYING]
        for stage, prompt in invoked:
            expected = (record.read_text(encoding="utf-8").strip()
                        if stage == PAUSE_WRITING else NONE)
            assert rendered(prompt, RESUME_FIELD) == expected, (target.name, stage)


def test_each_pause_that_ends_the_process_is_continued_with_the_record_until_another_stage_runs(
        tmp_path, pause_harness):
    """The stops that end the process whatever the bound, one after another
    in the stage a resume entered. Its agent could not log in, which never
    waits; continued, capacity then ran out with a reset beyond the configured
    bound, so the run did not wait either; continued once more, the stage
    completes and the judging stage runs. Every invocation of the entered
    stage across the three processes is handed the record the re-entry wrote,
    as written, and the judging stage after it none, where the same reading
    finds the record in the entered stage's prompts. The second pause did not
    wait, read off the sleep it was handed, and no continuation wrote a record
    of its own."""
    target, entered, code = reentered(tmp_path, pause_harness, "paused-twice",
                                      {0: login.logged_out()})
    assert code == story_coordinator.PAUSE_EXIT_CODE
    run_dir = capacity.run_dir_of(target)
    written = due_record(run_dir).read_text(encoding="utf-8")

    slept: list[float] = []
    again = CapacityRecording(
        target, {0: capacity_ran_out(capacity.BEYOND_THE_BOUND)})
    assert run_once(target, pause_harness, again, slept=slept) \
        == story_coordinator.PAUSE_EXIT_CODE
    assert slept == []
    finished = CapacityRecording(target)
    assert run_once(target, pause_harness, finished) == 0

    invoked = entered.prompts + again.prompts + finished.prompts
    assert stages_of(invoked) == [PAUSE_WRITING] * 3 + [PAUSE_VERIFYING]
    for stage, prompt in invoked:
        expected = written.strip() if stage == PAUSE_WRITING else NONE
        assert rendered(prompt, RESUME_FIELD) == expected, stage
    assert records_at(run_dir) == [due_record(run_dir).name]
    assert due_record(run_dir).read_text(encoding="utf-8") == written


#: The coordinator with the stage loop's head no longer emptying the stage the
#: record is due to once another stage runs: a coordinator that sets the fact
#: and never empties it. `load_mutant` fails if the anchor has moved.
NEVER_EMPTIED = (
    "        if state.resume_record_stage and name != state.resume_record_stage:\n"
    "            state.resume_record_stage = \"\"\n",
    "",
)


def test_once_another_stage_has_run_no_continuation_of_a_pause_gives_the_record(
        tmp_path, pause_harness):
    """The stage a resume entered completes, and the judging stage after it
    is stopped because capacity ran out. Waited out in place, the judging
    stage runs again and is handed no record. Exited, and continued by a later
    run that `--stage` sends back to the entered stage, neither that stage nor
    the judging stage after it is handed one: the entry moved past the entered
    stage before it stopped, and the end of the record was saved with the
    state, so a later process does not hand it to a stage the run has already
    moved past.

    The controls: in each, the entered stage's own invocation before the stop
    is handed the record, read the same way; and a mutant coordinator whose
    stage loop never empties the stage the record is due to, continuing the
    same exit the same way, hands the stage sent back the record — so the
    later process's reading is one that would find a record wrongly kept."""
    slept: list[float] = []
    waited, in_place, code = reentered(
        tmp_path, pause_harness, "past-then-waits",
        {1: capacity_ran_out(capacity.INSIDE_THE_BOUND)}, slept=slept)
    assert code == 0
    assert sum(slept) == float(capacity.INSIDE_THE_BOUND + capacity.MARGIN)
    (first_stage, first), *after_it = in_place.prompts
    assert first_stage == PAUSE_WRITING
    assert rendered(first, RESUME_FIELD) == due_record(
        capacity.run_dir_of(waited)).read_text(encoding="utf-8").strip()  # control
    assert stages_of(after_it) == [PAUSE_VERIFYING] * 2
    for stage, prompt in after_it:
        assert rendered(prompt, RESUME_FIELD) == NONE, stage

    exited, entered, code = reentered(tmp_path, pause_harness,
                                      "past-then-sent-back",
                                      {1: capacity_ran_out(None)})
    assert code == story_coordinator.PAUSE_EXIT_CODE
    (first_stage, first), (second_stage, second) = entered.prompts
    assert first_stage == PAUSE_WRITING
    assert rendered(first, RESUME_FIELD) == due_record(
        capacity.run_dir_of(exited)).read_text(encoding="utf-8").strip()  # control
    assert second_stage == PAUSE_VERIFYING
    assert rendered(second, RESUME_FIELD) == NONE
    sent = CapacityRecording(exited)
    assert run_once(exited, pause_harness, sent,
                    start_stage=PAUSE_WRITING) == 0
    assert stages_of(sent.prompts) == PAUSE_STAGES
    for stage, prompt in sent.prompts:
        assert rendered(prompt, RESUME_FIELD) == NONE, stage

    keeping = conftest.load_mutant(
        rerun.COORDINATOR_PATH, [NEVER_EMPTIED],
        name="coordinator_never_emptying_the_due_stage", tmp_path=tmp_path)
    kept, _, code = reentered(tmp_path, pause_harness, "past-then-kept",
                              {1: capacity_ran_out(None)}, coordinator=keeping)
    assert code == story_coordinator.PAUSE_EXIT_CODE
    sent_back = CapacityRecording(kept)
    assert run_once(kept, pause_harness, sent_back, start_stage=PAUSE_WRITING,
                    coordinator=keeping) == 0
    (stage, prompt), *_ = sent_back.prompts
    assert stage == PAUSE_WRITING
    assert rendered(prompt, RESUME_FIELD) == due_record(
        capacity.run_dir_of(kept)).read_text(encoding="utf-8").strip()   # control


#: Ways a record can be past reading, each done to the record's own path.
UNREADABLE = {
    "absent": Path.unlink,
    "not UTF-8": lambda path: path.write_bytes("a record".encode("utf-16")),
}


def test_a_record_the_state_says_is_due_and_that_cannot_be_read_stops_the_run_naming_it(
        tmp_path, pause_harness):
    """The stage a resume entered pauses because capacity ran out, and the
    process exits. Continued by a later run with the record intact, the stage
    is invoked and handed it. Continued with the record gone, or with bytes
    that are not text in its place, the stage is not invoked: the run fails
    loudly with a message naming the record, where it used to tell the stage
    it was not resuming at all and tell nobody else.

    The intact continuation is the control for the absence of an invocation:
    the same reading of the same kind of runner finds the stage invoked
    there. Each damaged record is shown to be one the re-entry wrote before
    the damage is done to it."""
    intact, _, code = reentered(tmp_path, pause_harness, "record-intact",
                                {0: capacity_ran_out(None)})
    assert code == story_coordinator.PAUSE_EXIT_CODE
    read = CapacityRecording(intact)
    assert run_once(intact, pause_harness, read) == 0
    (stage, prompt), *_ = read.prompts
    assert stage == PAUSE_WRITING                                    # control
    assert rendered(prompt, RESUME_FIELD) == due_record(
        capacity.run_dir_of(intact)).read_text(encoding="utf-8").strip()

    for damage in sorted(UNREADABLE):
        target, _, code = reentered(
            tmp_path, pause_harness, f"record-{damage.replace(' ', '-')}",
            {0: capacity_ran_out(None)})
        assert code == story_coordinator.PAUSE_EXIT_CODE
        record = due_record(capacity.run_dir_of(target))
        assert records_at(capacity.run_dir_of(target)) == [record.name], damage
        UNREADABLE[damage](record)
        continued = CapacityRecording(target)
        with pytest.raises(RuntimeError) as raised:
            run_once(target, pause_harness, continued)
        assert record.name in str(raised.value), damage
        assert continued.calls == [], damage


def test_a_state_file_written_before_the_due_stage_was_kept_continues_with_no_record(
        tmp_path, pause_harness):
    """The stage a resume entered pauses because capacity ran out, and the
    process exits. The field the re-entry set to that stage is found by what
    it holds — the one field the paused state names the entered stage in that
    the escalated state did not — and taken out of state.json, which is the
    state file a coordinator wrote before that field existed. Continued by a
    later run, that file loads, no stage is handed the record, and the run
    completes, as such a run continued before.

    The control is the re-entry's own invocation, handed the record off the
    same state while it still carried the field."""
    target = escalated_on_its_budget(tmp_path, pause_harness, "older-state")
    before = capacity.state_of(target)
    entered = CapacityRecording(target, {0: capacity_ran_out(None)})
    assert run_once(target, pause_harness, entered) \
        == story_coordinator.PAUSE_EXIT_CODE
    run_dir = capacity.run_dir_of(target)
    ((stage, prompt),) = entered.prompts
    assert stage == PAUSE_WRITING
    assert rendered(prompt, RESUME_FIELD) == due_record(run_dir).read_text(
        encoding="utf-8").strip()                                    # control

    after = capacity.state_of(target)
    (due,) = [key for key, value in after.items()
              if value == PAUSE_WRITING and before.get(key) != value]
    del after[due]
    capacity.write_json(story_coordinator._state_path(run_dir), after)

    continued = CapacityRecording(target)
    assert run_once(target, pause_harness, continued) == 0
    assert stages_of(continued.prompts) == PAUSE_STAGES
    for stage, prompt in continued.prompts:
        assert rendered(prompt, RESUME_FIELD) == NONE, stage
    assert capacity.state_of(target)["status"] == "completed"


class GuidanceRecording(KeepsPrompts, rerun.MeetingItsGuidance):
    """The unrun-check module's runner whose judging stage fails the work
    against guidance it reports met in full, so that stage runs again in
    place, keeping every prompt it was handed."""


@pytest.fixture
def self_routing(tmp_path: Path) -> Path:
    """A harness root carrying the unrun-check module's definition whose
    judging stage may run again in place more than once, with templates that
    render the resume record, committed so a stop can record its revision."""
    root = conftest.materialize_workflow(
        rerun.SELF_ROUTING_WORKFLOW, tmp_path / "self-routing-harness",
        prompts=with_the_record(rerun.STAGE_NAMES))
    conftest.init_repository(root, "the harness these runs read")
    return root


def stopped_after_a_re_entry(make, seam, harness_root: Path, name: str, *,
                             start_stage: str | None = None):
    """An unrun-check run whose judging stage runs again in place until its
    budget is spent and the run escalates — a stop the resume guard admits
    with nothing changed — resumed once. The re-entry enters `start_stage`
    where one is given, and otherwise the judging stage it stopped at; on the
    judging stage's first turn of that entry the schema check after the turn
    could not run, so the run stops recording that check. The machine is then
    fixed. Answers the subject and the re-entry's runner."""
    subject = make(name)
    subject.harness = harness_root
    assert rerun.drive(subject, GuidanceRecording(subject, seam)) == 2
    entered = GuidanceRecording(subject, seam, opens_on=1)
    assert rerun.drive(subject, entered, start_stage=start_stage) == 2
    assert story_coordinator.load_state(subject.run_dir).resume_count == 1
    assert rerun.recorded(subject, story_coordinator.UNRUN_CHECK) \
        == rerun.SCHEMA_STOP.check
    rerun.fix_the_environment(subject, rerun.SCHEMA_STOP, seam)
    return subject, entered


def test_a_re_run_that_invokes_the_stage_a_resume_entered_gives_it_the_record(
        make, seam, self_routing, monkeypatch):
    """A resume re-enters the judging stage, and on that stage's turn the
    schema check after it could not run. Resumed once the machine is fixed,
    the check is run again without the stage's turn, the verdict it checks
    fails the work against guidance reported met in full, and so the stage
    runs again in place until its budget is spent. Every one of those
    invocations — the first after the stop is the re-run's own — is handed the
    record the re-entry wrote, as written, and the re-run writes no record of
    its own.

    The control is the re-entry's own invocation of the stage, handed the
    record read the same way. The inspection is replaced as the unrun-check
    module replaces it, so nothing reaches a model."""
    monkeypatch.setattr(story_inspection, "inspect_before_stage",
                        lambda *args, **keywords: None)
    subject, entered = stopped_after_a_re_entry(make, seam, self_routing,
                                                "rerun-in-the-entered-stage")
    written = due_record(subject.run_dir).read_text(encoding="utf-8")
    ((stage, prompt),) = entered.prompts
    assert stage == rerun.VERIFYING
    assert rendered(prompt, RESUME_FIELD) == written.strip()         # control

    again = GuidanceRecording(subject, seam)
    assert rerun.drive(subject, again) == 2
    assert stages_of(again.prompts) == [rerun.VERIFYING] * rerun.BUDGET
    for stage, prompt in again.prompts:
        assert rendered(prompt, RESUME_FIELD) == written.strip(), stage
    assert records_at(subject.run_dir) == [due_record(subject.run_dir).name]
    assert due_record(subject.run_dir).read_text(encoding="utf-8") == written


def test_a_re_run_after_the_entry_moved_past_the_stage_it_entered_gives_no_stage_the_record(
        make, seam, self_routing, monkeypatch):
    """The same stop, but the resume was sent by `--stage` to the first
    stage, which completed before the judging stage's turn and the check that
    could not run. Resumed once the machine is fixed, the re-run invokes the
    judging stage again in place exactly as above, and none of those
    invocations is handed the record: the entry had moved past the stage it
    entered before it stopped.

    The control is the entered stage's own invocation in the re-entry, handed
    the record read the same way."""
    monkeypatch.setattr(story_inspection, "inspect_before_stage",
                        lambda *args, **keywords: None)
    subject, entered = stopped_after_a_re_entry(
        make, seam, self_routing, "rerun-past-the-entered-stage",
        start_stage=rerun.WRITING)
    written = due_record(subject.run_dir).read_text(encoding="utf-8")
    (first_stage, first), (second_stage, second) = entered.prompts
    assert first_stage == rerun.WRITING
    assert rendered(first, RESUME_FIELD) == written.strip()          # control
    assert second_stage == rerun.VERIFYING
    assert rendered(second, RESUME_FIELD) == NONE

    again = GuidanceRecording(subject, seam)
    assert rerun.drive(subject, again) == 2
    assert stages_of(again.prompts) == [rerun.VERIFYING] * rerun.BUDGET
    for stage, prompt in again.prompts:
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
