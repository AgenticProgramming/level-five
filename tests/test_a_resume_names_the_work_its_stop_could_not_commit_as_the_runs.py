"""A resume refused over work its own stop could not commit names that work as
the run's, and nothing that describes that stop says the work was committed.

When a run stops — it escalates, or it pauses because capacity ran out — it
commits what it left in the working tree, so the work survives a checkout and a
wait. Sometimes git refuses that commit: a pre-commit hook rejects it, say. The
run reported the refusal and stopped, and nothing it kept said the work was
left uncommitted. The next run of the story then refused the uncommitted work
in the words written for changes a developer made by hand: it offered a stash,
which would set aside the run's own work and history, and listed the harness's
own record folders with everything else. The stop's other accounts were wrong
in the same case: the escalation summary said the work was committed and named
an undo that went one commit too far, the check that refuses a resume when
nothing has changed took the developer's commit of the leftover work for the
stop's own, and the note a resumed stage is given said no commit was made
since, or listed that commit as though it were a fix.

Now every stop writes down on its state whether it could commit what it left,
and everything that describes or decides about the stop reads that record. A
stop whose commits went through, and a state file written before the record
existed, are treated as they always were.

This module holds these of the story's criteria, each on runs whose commits a
pre-commit hook in the target actually refused — one refusing every commit,
and one refusing only a commit that stages the work, which lets the run's
commit of its own record of the stop through:

  * **the record** — an escalation or a pause whose commit of what the run
    left git refuses leaves a state recording that it could not commit; one
    whose commits are made, or that had nothing to commit, leaves one recording
    that it could; and, where the run directory is tracked, a pause whose
    commit of what it wrote after its pause commit is refused leaves the
    record set, while that commit being made leaves standing a record the
    pause's own commits set;
  * **the refusal** — running the story again after such a stop, over
    uncommitted changes outside the harness's record directories, is refused
    before any act, naming every such path and none inside them, saying they
    are the work the stop could not commit and anything changed since, saying
    that committing what the resumed run should start from clears it, and
    offering no stash; changes only inside the record directories do not
    refuse it, and once the named paths are committed the run resumes and
    completes; the same stop with the record taken off its state, and a later
    stop of the same run whose commits are made, are refused exactly as today;
  * **the summary** — the summary of such a stop claims no commit of the work
    and names no undo, and says the work is uncommitted and the resume refused
    until it is committed; where the stop also recorded a check that could not
    run, it does not say the stop had nothing to commit, and says the resume
    re-enters the stage; in both forms it names the stop inside the split it
    ends with, as one that could not commit what the run left, before the
    sentence saying every other escalation is refused, since the guard never
    refuses such a resume for nothing having changed — while the same stop's
    section composed with the record taken off carries no such sentence; and
    in every could-not-run form, what stays where it is is said only of a
    resume that runs the check again;
  * **the branch comparison** — after such a stop, the developer's commit of
    the leftover work is not taken for the stop's own: an ordinary escalation
    resumed over it is not refused for nothing having changed, and a stop that
    recorded a check that could not run is re-entered, its resumed line saying
    why, rather than having the check re-run;
  * **the note a re-entered stage is given** — it names the escalation commit
    its list of commits counts from, says so where the run has made none, and
    after such a stop says the work it left was committed or discarded before
    the resume.

Every absence asserted here sits beside a demonstration that the same reading
reports what it is there to catch:

  * "no stash offered", "no path inside the record directories named" and
    "the refusal does not say the stop could not commit" beside today's refusal
    of the same tree with the record taken off the state, which offers a
    stash, names those paths, and is the one the other refusal is not;
  * "the state records the stop could commit" beside the stops whose commits
    the hook refused, which record that they could not;
  * "the hook never ran" for an escalation with nothing to commit beside the
    escalations it refused;
  * "the commit of what the pause wrote after its pause commit is not on the
    branch" beside the same pause with commits allowed, where it is;
  * "no commit claimed, no undo named" beside the same stop's summary composed
    with the record taken off, which claims both, and beside the same stop
    with its commits made, whose summary carries both;
  * "no sentence saying the stop had nothing to commit, that its resume runs
    the check again or that its resume is not refused" beside the same
    could-not-run stop's summary composed with the record taken off, which
    says them;
  * "no sentence naming a stop that could not commit" in the section
    composed with the record taken off, in both forms, beside the stop's own
    summary, which names it inside the split;
  * "nothing said to stay where it is of every resume" beside the same reading
    of a summary with such a sentence planted in it;
  * "not refused for nothing having changed" and "re-entered rather than
    re-run" beside the same stop with the record taken off its state, which is
    refused, and re-run;
  * "the note does not say no commit was made since" beside the note after a
    stop whose escalation commit has nothing made since it, which says so; and
    "the note says nothing of leftover work" after a stop whose commits were
    made beside the note after a stop that could not commit, which does.

The runs execute the workflow `tests/test_a_run_that_cannot_write_stops_with_the_reason.py`
builds, through its fake runner and its hook, on the target `tests/conftest.py`'s
`target_root` copies, which tracks nothing under the record directories and
ignores none of them. The record directories and the snapshot a refusal must
leave untouched are
`tests/test_a_run_whose_process_died_resumes_only_over_a_committed_tree.py`'s.
A check that cannot run is the clean-clone check, given a verification runner
the machine does not have yet, as
`tests/test_a_check_that_could_not_run_is_run_again_on_resume.py` makes one.

Nothing here invokes a model, sleeps, reads a clock or starts a process of its
own beyond git.
"""
from __future__ import annotations

import dataclasses
import json
import re
import subprocess
from pathlib import Path

import pytest

import conftest
import harness_config
import story_coordinator

import test_a_check_that_could_not_run_is_run_again_on_resume as rerun
import test_a_run_that_cannot_write_stops_with_the_reason as stops
import test_a_run_whose_process_died_resumes_only_over_a_committed_tree as died
import test_capacity_pause as capacity
import test_escalation_summary as summaries
from test_a_run_that_cannot_write_stops_with_the_reason import (  # noqa: F401 - fixtures used by name
    configured_workflow,
    harness,
)

STORY_ID = stops.STORY_ID
VERIFYING = stops.VERIFYING
ESCALATED_STATUS = stops.ESCALATED_STATUS


def field_of_the_state(name: str) -> str:
    """A field of the state file this module reads, held at import to being one
    `RunState` declares — so a reading of it is never of a key nothing writes
    since it was renamed."""
    declared = {field.name for field in dataclasses.fields(story_coordinator.RunState)}
    assert name in declared, name
    return name


#: The state's record that the run's latest stop could not commit what it left.
RECORD = field_of_the_state("stop_could_not_commit")

#: A shell condition that holds for a commit staging a path in the source tree
#: the writing stage edits: the commit of the work stages one, and the run's
#: commit of its own record of the stop stages only its run directory.
STAGING_THE_WORK = (
    f"git diff --cached --name-only | grep -q '^{stops.CONFINED_TO}'")

#: The hooks a stop's commits are refused by.
EVERY_COMMIT = None
ONLY_THE_WORK = STAGING_THE_WORK
HOOKS = {
    "git refusing every commit": EVERY_COMMIT,
    "git refusing only the commit of the work": ONLY_THE_WORK,
}

#: The subjects of the commits a developer makes in these tests, in words of
#: this module's own, so a note listing one is found by it.
DEVELOPER_COMMIT = "the developer's commit of the work the stop could not commit"
DEVELOPER_FIX = "the developer's fix to the escalated work"


# --------------------------------------------------------------------------
# Stopping, and what a stop left
# --------------------------------------------------------------------------


def git(tree: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(tree), *args], capture_output=True,
                          text=True, check=True).stdout


def refusing(target: Path, tmp_path: Path, when: str | None) -> Path:
    """Have the target's hook refuse the commits `when` names — every commit,
    where it is None — and answer the file the hook marks each refusal in."""
    ran = tmp_path / f"{target.name}-hook-ran"
    stops.refusing_commits(target, ran, when=when)
    return ran


def escalated(target: Path, harness: Path, capsys, **runner) -> stops.Run:
    """An ordinary escalation: the judging stage fails the work and recommends
    no retry."""
    stopped = stops.run(target, harness, stops.Runner(
        target, verdicts=[stops.FAIL_AT_ONCE], **runner), capsys)
    assert stopped.code == ESCALATED_STATUS
    assert stops.state_of(target)["status"] == "escalated"
    return stopped


def paused(target: Path, harness: Path, capsys, **runner) -> stops.Run:
    """A pause: the writing stage's turn edits the tree and stops for capacity
    with no reset time, so the run pauses and, with nobody to ask, stops."""
    stopped = stops.run(target, harness, stops.Runner(
        target, capacity=capacity.stop(None), **runner), capsys)
    assert stopped.code == story_coordinator.PAUSE_EXIT_CODE
    assert stops.state_of(target)["status"] == "paused"
    return stopped


STOPS = {"an escalation": escalated, "a pause": paused}


def stopped_refusing(stop, target: Path, harness: Path, capsys, tmp_path: Path,
                     when: str | None) -> None:
    """`stop`, with git refusing the commits `when` names. The hook is held to
    having refused one, and the state to recording that the stop could not
    commit what it left, which the first tests below establish."""
    ran = refusing(target, tmp_path, when)
    stop(target, harness, capsys)
    assert ran.is_file(), "the hook refused no commit"
    assert stops.state_of(target)[RECORD] is True


def the_developer_commits_what_the_stop_left(target: Path) -> None:
    """What the refusal asks of a developer: commits allowed again, and what
    the stop left committed in the tree the run works in."""
    stops.commits_allowed(target)
    conftest.commit_setup(stops.tree_of(target), DEVELOPER_COMMIT)


def without_the_record(recorded: dict) -> None:
    """A state file the stop wrote, as one written before the record existed
    carries it: without the record, and everything else as the stop left it."""
    assert recorded.pop(RECORD) is True


def taking_the_record_off(target: Path) -> None:
    """Rewrite the state file in place without the record, over a tree whose
    record directories are not ignored, so the tree is left as it was apart
    from the state file itself."""
    path = story_coordinator._state_path(stops.run_dir_of(target))
    recorded = json.loads(path.read_text(encoding="utf-8"))
    without_the_record(recorded)
    path.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")


def uncommitted(target: Path) -> list[str]:
    return story_coordinator.dirty_paths(stops.tree_of(target))


def inside_the_records(target: Path, path: str) -> bool:
    """Whether `path`, as git names it relative to the tree the run works in,
    is inside one of the harness's record directories — or is one, as git
    names an untracked directory rather than each file in it."""
    tree = stops.tree_of(target)
    records = [directory.relative_to(tree).as_posix()
               for directory in died.record_directories(target)]
    return any(path.rstrip("/") == record or path.startswith(f"{record}/")
               for record in records)


# --------------------------------------------------------------------------
# Reading a refusal
# --------------------------------------------------------------------------


def named(err: str) -> list[str]:
    """The paths a refusal lists."""
    return [line[len("  - "):] for line in err.splitlines()
            if line.startswith("  - ")]


def guidance(err: str) -> str:
    """The line a refusal ends with: the one just below the paths it lists."""
    lines = err.splitlines()
    last = max(index for index, line in enumerate(lines)
               if line.startswith("  - "))
    return lines[last + 1]


def todays_refusal(target: Path, capsys) -> str:
    """What the refusal written for changes made by hand prints over the tree
    the run works in, as that tree stands — the refusal a stopped run whose
    state carries no record meets — from the words after the tree's own path
    on, so a comparison with it does not turn on how that path is spelled."""
    tree = stops.tree_of(target)
    capsys.readouterr()
    story_coordinator._refuse_dirty_tree(tree, story_coordinator.dirty_paths(tree))
    printed = capsys.readouterr().err
    assert printed.startswith(str(tree))
    return printed[len(str(tree)):]


# --------------------------------------------------------------------------
# Reading a summary and a note
# --------------------------------------------------------------------------


def investigation_of(summary: str) -> str:
    return summaries.section(summary, "Recommended Investigation")


def composed_without_the_record(target: Path) -> str:
    """The Recommended Investigation section composed afresh for the stopped
    run's own directory, reason and state, with the record taken off the
    state: what a coordinator that never wrote the record writes for the same
    stop."""
    run_dir = stops.run_dir_of(target)
    state = story_coordinator.load_state(run_dir)
    assert getattr(state, RECORD) is True
    reason = story_coordinator.escalation_reason(run_dir)
    return investigation_of(story_coordinator.escalation_summary(
        run_dir, dataclasses.replace(state, **{RECORD: False}), reason))


def paragraphs_of(text: str) -> list[str]:
    """A text's paragraphs, each with its line breaks folded away."""
    return [" ".join(one.split()) for one in text.split("\n\n") if one.strip()]


def says_the_work_is_uncommitted_until_committed(investigation: str) -> list[str]:
    """The paragraphs saying the work the run left is uncommitted and that
    running the story again is refused until it is committed."""
    return [one for one in paragraphs_of(investigation)
            if "uncommitted" in one and "refused until" in one]


def could_not_commit_inside_the_split() -> str:
    """The sentence the summary of a stop that could not commit what the run
    left puts inside the split it ends with, naming that stop among the stops
    that resume with nothing changed — read off the coordinator, with its line
    breaks folded away as `stops.flat` folds a section's."""
    return stops.flat(story_coordinator.COULD_NOT_COMMIT_STOP_RESUMES_UNCHANGED)


def stands_inside_the_split(investigation: str, sentence: str) -> bool:
    """Whether `sentence` stands inside the split a Recommended Investigation
    section ends with: after the split's sentence naming the stops that resume
    because the resume restores what stopped them, and before the section's
    last sentence, the one saying every other escalation is refused.

    The split's two sentences are read off the coordinator's own composition
    of it, and the section is held to ending with the second, so the reading
    always has a place to look rather than answering False for a section it
    could not find its way into."""
    split = summaries.sentences_of(story_coordinator._which_stops_resume_unchanged())
    resumes, refused = split[0], split[-1]
    last = summaries.sentences_of(investigation)[-1]
    assert last == refused, last
    said = stops.flat(investigation)
    assert resumes in said, said
    return (sentence in said
            and said.rindex(resumes) < said.index(sentence) < said.rindex(refused))


#: What the could-not-run form tells a developer of a resume that runs the
#: check again, in the summary's words — a check of what the text states.
NOT_REFUSED = "not refused for nothing having changed"


def resume_record_of(target: Path) -> str:
    """The note the stage the first resume entered was given."""
    return (stops.run_dir_of(target)
            / story_coordinator.resume_record_file(1)).read_text(encoding="utf-8")


#: An abbreviated or whole commit name, as a note names one.
COMMIT_NAME = re.compile(r"\b[0-9a-f]{7,40}\b")


def names_a_prefix_of(text: str, commit: str) -> bool:
    """Whether `text` names `commit`, abbreviated or whole."""
    return any(commit.startswith(name) for name in COMMIT_NAME.findall(text))


def committed_or_discarded(record: str) -> list[str]:
    """The note's paragraphs saying what the stop left was committed or
    discarded before the resume."""
    return [one for one in paragraphs_of(record) if "committed or discarded" in one]


#: What a note says, in its own words, where it lists no commit made since an
#: escalation commit — and what it says where the run has made none.
NO_COMMIT_SINCE = "no commit was made"
NO_ESCALATION_COMMIT = "no escalation commit"


# --------------------------------------------------------------------------
# A check that cannot run
# --------------------------------------------------------------------------


def a_check_that_cannot_run(target: Path, tmp_path: Path) -> Path:
    """Configure the target with a verification runner its machine does not
    have yet, committed, so the clean-clone check cannot run; answer that
    command, which providing is a fix to the environment alone."""
    command = tmp_path / f"{target.name}-machine" / "verification-runner"
    config = target / ".harness" / "config.yaml"
    program = conftest.shell_program(command, write=False)
    config.write_text(config.read_text(encoding="utf-8")
                      + f"verification_runner: {conftest.yaml_command(program)}\n",
                      encoding="utf-8")
    conftest.commit_setup(target, "a verification runner this machine does not have yet")
    return command


def provided(command: Path) -> None:
    stops.write(command, "#!/bin/sh\nexit 0\n")
    command.chmod(0o755)
    conftest.shell_program(command)


def stopped_because_a_check_could_not_run(target: Path, harness: Path, capsys,
                                          tmp_path: Path, when: str | None) -> Path:
    """A run whose clean-clone check could not run, with git refusing the
    commits `when` names, so the stop records both; answer the command whose
    absence stopped it."""
    command = a_check_that_cannot_run(target, tmp_path)
    ran = refusing(target, tmp_path, when)
    stopped = stops.run(target, harness, stops.Runner(target), capsys)
    assert stopped.code == ESCALATED_STATUS
    state = stops.state_of(target)
    assert state["unrun_check"], "the clean-clone check was meant not to run"
    assert ran.is_file(), "the hook refused no commit"
    assert state[RECORD] is True
    return command


# ==========================================================================
# The record
# ==========================================================================


@pytest.mark.parametrize("when", list(HOOKS.values()), ids=list(HOOKS))
def test_an_escalation_whose_commit_git_refuses_records_that_it_could_not_commit(
        target_root, harness, capsys, tmp_path, when):
    """An ordinary escalation, with the work it left uncommitted, in a target
    whose hook refuses every commit — so the commit of the run's record of the
    stop is refused — or only a commit staging the work, so the record commit
    is made and the commit of the work on top of it is not. Either way the
    state the stop leaves records that it could not commit what the run left,
    the refusal is in the event log, and the work is still uncommitted.

    Which commit was refused is read off the branch: where the record commit
    was made it is the branch tip and the state names it, and where it was
    refused the state names none. The control for the record's being decided
    by the refusal is the case below, whose commits are made."""
    ran = refusing(target_root, tmp_path, when)
    escalated(target_root, harness, capsys)

    state = stops.state_of(target_root)
    tree = stops.tree_of(target_root)
    assert ran.is_file()
    assert stops.HOOK_WORDS in stops.events_of(target_root)
    assert state[RECORD] is True
    assert git(tree, "status", "--porcelain", "--", stops.CONFINED_TO).strip()
    if when is ONLY_THE_WORK:
        assert state["escalation_commit"]
        assert git(tree, "rev-parse", "HEAD").strip() == state["escalation_commit"]
    else:
        assert state["escalation_commit"] == ""


@pytest.mark.parametrize("case", ["its commits made", "nothing to commit"])
def test_an_escalation_whose_commits_are_made_or_that_had_nothing_to_commit_records_that_it_could(
        target_root, harness, capsys, tmp_path, case):
    """The same escalation with commits allowed, which makes both its commits;
    and the same escalation in a target whose hook refuses every commit but
    with nothing to commit — the target ignores the record directories and
    the writing stage changes nothing — so no commit is attempted and the hook
    never runs. Each state carries the record, written as recording that the
    stop could commit what the run left.

    The control is the case above, where the same reading of the state finds
    the record set by a refused commit."""
    if case == "nothing to commit":
        stops.ignoring_the_records(target_root)
        ran = refusing(target_root, tmp_path, EVERY_COMMIT)
        escalated(target_root, harness, capsys, edits=False)
        assert not ran.exists()
        assert stops.state_of(target_root)["escalation_commit"] == ""
    else:
        escalated(target_root, harness, capsys)
        assert stops.state_of(target_root)["escalation_commit"]

    state = stops.state_of(target_root)
    assert RECORD in state
    assert state[RECORD] is False


@pytest.mark.parametrize("when", list(HOOKS.values()), ids=list(HOOKS))
def test_a_pause_whose_commit_git_refuses_records_that_it_could_not_commit(
        target_root, harness, capsys, tmp_path, when):
    """The writing stage's turn edits the tree and stops for capacity, so the
    run pauses and commits what it left — and the hook refuses every commit,
    or only the commit of the work. The paused state records that the pause
    could not commit what the run left. The control is the pause below, whose
    commits are made."""
    ran = refusing(target_root, tmp_path, when)
    paused(target_root, harness, capsys)

    assert ran.is_file()
    assert stops.state_of(target_root)[RECORD] is True


def test_a_pause_whose_commits_are_made_records_that_it_could(
        target_root, harness, capsys):
    """The same pause with commits allowed: its state carries the record,
    written as recording that the pause could commit what the run left. The
    control is the pause above, whose state the same reading finds set."""
    paused(target_root, harness, capsys)

    state = stops.state_of(target_root)
    assert RECORD in state
    assert state[RECORD] is False


def the_pause_marks_its_choice(monkeypatch, marker: Path) -> None:
    """Have `marker` made once the pause has recorded what it chose to do — after
    its own two commits, and before its commit of what it wrote after them —
    so a hook can tell that commit from the two before it."""
    choose = story_coordinator._capacity_choice

    def choosing(*args, **keywords):
        made = choose(*args, **keywords)
        marker.touch()
        return made
    monkeypatch.setattr(story_coordinator, "_capacity_choice", choosing)


def latest_subjects(target: Path, count: int) -> list[str]:
    return git(stops.tree_of(target), "log", f"-{count}", "--format=%s").splitlines()


PAUSE_RECORDS_SUBJECT = story_coordinator.PAUSE_RECORD_SUBJECT.format(story_id=STORY_ID)


@pytest.mark.parametrize("refused", [True, False],
                         ids=["that commit refused", "that commit made"])
def test_a_pause_whose_commit_of_what_it_wrote_after_its_pause_commit_is_refused_records_it(
        target_root, harness, monkeypatch, capsys, tmp_path, refused):
    """The target tracks its run directory, so a pause commits what it wrote
    after its pause commit once it has chosen to stop. Here the hook lets the
    pause's own two commits through and refuses that later one alone: the two
    are the branch's latest commits, the later one is not on the branch, and
    the state records that the pause could not commit what the run left.

    The control is the same pause with commits allowed, where the later commit
    is on the branch above the pause's two — so it is a commit the pause
    attempts, the reading finds it where it is made, and the record of a pause
    that could commit everything says it could."""
    marker = tmp_path / "the-pause-has-chosen"
    the_pause_marks_its_choice(monkeypatch, marker)
    ran = refusing(target_root, tmp_path, f"[ -e '{marker}' ]") if refused else None

    paused(target_root, harness, capsys)

    assert marker.exists()
    state = stops.state_of(target_root)
    subjects = latest_subjects(target_root, 3)
    if refused:
        assert ran.is_file()
        assert [story_coordinator.paused_story(subject)
                for subject in subjects[:2]] == [STORY_ID, STORY_ID]
        assert PAUSE_RECORDS_SUBJECT not in subjects
        assert state[RECORD] is True
    else:
        assert subjects[0] == PAUSE_RECORDS_SUBJECT
        assert [story_coordinator.paused_story(subject)
                for subject in subjects[1:]] == [STORY_ID, STORY_ID]
        assert state[RECORD] is False


def test_a_pause_records_commit_that_is_made_leaves_standing_the_record_its_own_commit_set(
        target_root, harness, monkeypatch, capsys, tmp_path):
    """The hook refuses every commit until the pause has chosen to stop, so the
    pause's own commit of its record is refused and the commit of what it
    wrote after that is made. That later commit is the branch tip with no pause
    commit beneath it, and the state still records that the pause could not
    commit what the run left: the later commit's success says nothing about
    the work outside the run directory.

    The control for the record's being left standing, rather than always set,
    is the pause above whose commits are all made, which records that it
    could."""
    marker = tmp_path / "the-pause-has-chosen"
    the_pause_marks_its_choice(monkeypatch, marker)
    ran = refusing(target_root, tmp_path, f"[ ! -e '{marker}' ]")

    paused(target_root, harness, capsys)

    assert ran.is_file()
    tip, below = latest_subjects(target_root, 2)
    assert tip == PAUSE_RECORDS_SUBJECT
    assert story_coordinator.paused_story(below) is None
    assert stops.state_of(target_root)[RECORD] is True


# ==========================================================================
# The refusal
# ==========================================================================


@pytest.mark.parametrize("when", list(HOOKS.values()), ids=list(HOOKS))
@pytest.mark.parametrize("stop", list(STOPS.values()), ids=list(STOPS))
def test_a_resume_over_what_such_a_stop_left_is_refused_naming_it_as_the_stops_work(
        target_root, harness, capsys, tmp_path, stop, when):
    """An escalation or a pause whose commit git refused, and then a file no
    stage wrote, a tracked file modified and one deleted outside the record
    directories, and a file left in each of them. Running the story again is
    refused before any act: no agent invoked, and the run directory, the
    branch, the worktrees and the tree as they were. The refusal names every
    changed path outside the record directories and none inside them; its
    heading names the run's status and says the changes are the work the stop
    could not commit and anything changed since; it ends saying that
    committing what the resumed run should start from clears it; and it
    offers no stash.

    The control is the same tree refused again with the record taken off the
    state, as a state file written before the record carries none. That
    refusal is today's, word for word: it names the paths inside the record
    directories, offers a stash, and its heading does not say the stop could
    not commit."""
    stopped_refusing(stop, target_root, harness, capsys, tmp_path, when)
    status = stops.state_of(target_root)["status"]
    outside = died.changed_outside_the_records(target_root)
    died.changed_inside_the_records(target_root)
    inside = [path for path in uncommitted(target_root)
              if inside_the_records(target_root, path)]
    assert inside, "nothing inside the record directories was left uncommitted"
    before = died.snapshot(target_root)

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    assert died.snapshot(target_root) == before
    assert sorted(named(refused.err)) == sorted(outside)
    heading = died.refusal_heading(refused.err)
    assert status in heading
    assert "could not commit" in heading
    assert "since" in heading
    clears = guidance(refused.err).lower()
    assert "commit" in clears and "start from" in clears
    assert "stash" not in refused.err.lower()

    taking_the_record_off(target_root)
    today = todays_refusal(target_root, capsys)
    as_today = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert as_today.code == 1
    assert as_today.runner.calls == []
    assert today in as_today.err
    assert set(inside) <= set(named(as_today.err))
    assert "stash" in as_today.err.lower()
    assert "could not commit" not in died.refusal_heading(as_today.err)


@pytest.mark.parametrize("stop", list(STOPS.values()), ids=list(STOPS))
def test_once_what_the_refusal_named_is_committed_the_run_resumes_over_changes_inside_the_records(
        target_root, harness, capsys, tmp_path, stop):
    """The stop is refused over the work it left, the record directories
    holding changes of their own. The developer commits exactly the paths the
    refusal named, so all that is left uncommitted is inside the record
    directories — and running the story again is not refused for it: an
    escalated run re-enters the stage it stopped at, a paused one continues
    it, and the run completes."""
    stopped_refusing(stop, target_root, harness, capsys, tmp_path, EVERY_COMMIT)
    stopped_at = stops.state_of(target_root)["current_stage"]
    died.changed_inside_the_records(target_root)
    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert refused.code == 1
    paths = named(refused.err)
    assert paths

    stops.commits_allowed(target_root)
    tree = stops.tree_of(target_root)
    git(tree, "add", "-A", "--", *paths)
    git(tree, "commit", "-q", "-m", DEVELOPER_COMMIT)
    left = uncommitted(target_root)
    assert left
    assert all(inside_the_records(target_root, path) for path in left), left

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == stopped_at
    assert stops.state_of(target_root)["status"] == "completed"


@pytest.mark.parametrize("stop", list(STOPS.values()), ids=list(STOPS))
def test_a_later_stop_whose_commits_are_made_is_refused_as_today_over_a_change_made_by_hand(
        target_root, harness, capsys, tmp_path, stop):
    """An escalation or a pause whose commits git refused, resumed once commits
    are allowed and what it left is committed — an escalated run re-entering
    the stage it stopped at, a paused one continuing it — that stops again the
    same way with its commits made. Its state records that this stop could
    commit what the run left, so a change then made by hand, outside the
    record directories and inside them, is refused exactly as today, word for
    word, stash offered: the record is the latest stop's, written afresh by an
    escalation and by a pause alike, and not a mark the run carries once any
    stop of it has set one. A resumed pause leaves the record on the state
    until its next stop, so this holds only where that stop clears it.

    The control is the first stop of the same run, whose state the same
    reading finds recording that it could not commit."""
    stopped_refusing(stop, target_root, harness, capsys, tmp_path, EVERY_COMMIT)
    the_developer_commits_what_the_stop_left(target_root)
    again = stop(target_root, harness, capsys)
    assert again.runner.calls
    assert stops.state_of(target_root)[RECORD] is False
    stops.write(stops.tree_of(target_root) / died.STRAY, "a change made by hand\n")
    died.changed_inside_the_records(target_root)
    today = todays_refusal(target_root, capsys)

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    assert today in refused.err
    assert "stash" in refused.err.lower()


# ==========================================================================
# The summary
# ==========================================================================


@pytest.mark.parametrize("when", list(HOOKS.values()), ids=list(HOOKS))
def test_the_summary_of_a_stop_that_could_not_commit_claims_no_commit_and_names_no_undo(
        target_root, harness, capsys, tmp_path, when):
    """An ordinary escalation whose commit git refused: the commit of its
    record, or only the commit of the work on top of it, after the summary was
    first written. The summary the stop leaves names no undo command and,
    where the record commit was made, does not name it as the commit holding
    the work; it says the work the run left is uncommitted and that running
    the story again is refused until it is committed; and, since the guard
    never refuses such a resume for nothing having changed, it names the stop
    inside the split it ends with, as one that could not commit what the run
    left, before the sentence saying every other escalation is refused.

    The controls: the same stop's section composed afresh with the record
    taken off its state, which carries no sentence naming a stop that could
    not commit and — where the record commit was made — claims the work
    committed at it and names the undo, as the summary used to; and the same
    stop with its commits made, below, whose summary carries both."""
    stopped_refusing(escalated, target_root, harness, capsys, tmp_path, when)
    commit = stops.state_of(target_root)["escalation_commit"]
    investigation = investigation_of(stops.written_summary(target_root))

    assert story_coordinator.ESCALATION_UNDO_COMMAND not in investigation
    if commit:
        assert commit not in investigation
    assert says_the_work_is_uncommitted_until_committed(investigation)
    assert stands_inside_the_split(investigation, could_not_commit_inside_the_split())

    without = composed_without_the_record(target_root)
    assert could_not_commit_inside_the_split() not in stops.flat(without)
    if commit:
        assert story_coordinator.ESCALATION_UNDO_COMMAND in without
        assert commit in without


def test_the_summary_of_the_same_stop_with_its_commits_made_claims_the_commit_and_names_the_undo(
        target_root, harness, capsys):
    """The control for the summary above: the same escalation with commits
    allowed. Its summary names the escalation commit and the undo command, and
    does not say the work is uncommitted — which the summary above, by the
    same reading, does."""
    escalated(target_root, harness, capsys)
    state = stops.state_of(target_root)
    investigation = investigation_of(stops.written_summary(target_root))

    assert state[RECORD] is False
    assert state["escalation_commit"]
    assert state["escalation_commit"] in investigation
    assert story_coordinator.ESCALATION_UNDO_COMMAND in investigation
    assert not says_the_work_is_uncommitted_until_committed(investigation)


@pytest.mark.parametrize("when", list(HOOKS.values()), ids=list(HOOKS))
def test_the_summary_of_such_a_stop_that_recorded_a_check_that_could_not_run_says_its_resume_re_enters(
        target_root, harness, capsys, tmp_path, when):
    """The clean-clone check could not run, and git refused the stop's commit
    of what the run left. The summary names no undo; it does not say the stop
    had nothing to commit, does not name this stop as one whose resume runs
    the check again, and does not say its resume is not refused for nothing
    having changed; it names the stop instead, inside the split it ends with,
    as one that could not commit what the run left, before the sentence
    saying every other escalation is refused; it says the work is uncommitted
    and the resume refused until it is committed; and every sentence naming
    the command that resumes the run says that resume re-enters the stage the
    check was checking.

    The control is the same stop's section composed afresh with the record
    taken off its state: it names this stop as one whose resume runs the
    check again, carries no sentence naming a stop that could not commit, and
    says its resume is not refused; its sentence naming the resume command
    does not say it re-enters; and, where git refused the record commit, it
    says the stop had nothing to commit, while where git refused only the
    commit of the work it names the undo."""
    stopped_because_a_check_could_not_run(target_root, harness, capsys, tmp_path, when)
    state = stops.state_of(target_root)
    investigation = investigation_of(stops.written_summary(target_root))
    said = stops.flat(investigation)
    resume = story_coordinator.resume_command(STORY_ID)

    assert story_coordinator.ESCALATION_UNDO_COMMAND not in investigation
    assert story_coordinator.UNRUN_STOP_COMMITTED_NOTHING not in said
    assert story_coordinator.UNRUN_STOP_RESUMES_UNCHANGED not in said
    assert NOT_REFUSED not in said
    assert stands_inside_the_split(investigation, could_not_commit_inside_the_split())
    assert says_the_work_is_uncommitted_until_committed(investigation)
    entering = [sentence for sentence in summaries.sentences_of(investigation)
                if resume in sentence]
    assert entering
    for sentence in entering:
        assert "re-enters" in sentence and state["current_stage"] in sentence

    without = composed_without_the_record(target_root)
    said_without = stops.flat(without)
    assert story_coordinator.UNRUN_STOP_RESUMES_UNCHANGED in said_without
    assert could_not_commit_inside_the_split() not in said_without
    assert NOT_REFUSED in said_without
    running_again = [sentence for sentence in summaries.sentences_of(without)
                     if resume in sentence]
    assert running_again
    assert not [sentence for sentence in running_again if "re-enters" in sentence]
    if state["escalation_commit"]:
        assert story_coordinator.ESCALATION_UNDO_COMMAND in without
    else:
        assert story_coordinator.UNRUN_STOP_COMMITTED_NOTHING in said_without


#: How the could-not-run form says the allowance or the entry's spend is left
#: as it is, and the resume it must be saying it of — checks of what the text
#: states.
STAYS = ("where they are", "where it is")
RUNS_THE_CHECK_AGAIN = "runs the check again"

#: What the could-not-run form used to say of every resume of its stop,
#: planted to show the reading below reports such a sentence.
SAID_OF_EVERY_RESUME = (
    "Resuming this stop does not restore the run's attempt allowance: the "
    "retry count and the spending allowance stay where they are.")


def said_to_stay(investigation: str) -> list[str]:
    """The sentences of a Recommended Investigation section saying the
    allowance or the entry's spend stays where it is."""
    return [sentence for sentence in summaries.sentences_of(investigation)
            if any(words in sentence for words in STAYS)]


def said_to_stay_of_every_resume(investigation: str) -> list[str]:
    """Those of them that do not say it of a resume that runs the check
    again."""
    return [sentence for sentence in said_to_stay(investigation)
            if RUNS_THE_CHECK_AGAIN not in sentence]


def test_in_every_could_not_run_form_what_stays_where_it_is_is_said_only_of_a_resume_that_runs_the_check_again(
        target_root, harness, capsys, tmp_path):
    """The could-not-run summary of a stop that could not commit, and the same
    stop's section composed with the record taken off its state, which is the
    form a stop that could commit gets. Each says what stays where it is, and
    says it in every such sentence of a resume that runs the check again,
    never of every resume of the stop.

    The control is the same reading of the second form with the sentence the
    form used to carry planted in it, which the reading reports."""
    stopped_because_a_check_could_not_run(target_root, harness, capsys, tmp_path,
                                          EVERY_COMMIT)
    forms = {
        "could not commit": investigation_of(stops.written_summary(target_root)),
        "the record taken off": composed_without_the_record(target_root),
    }
    for name, investigation in forms.items():
        assert said_to_stay(investigation), name
        assert said_to_stay_of_every_resume(investigation) == [], name

    planted = forms["the record taken off"] + "\n\n" + SAID_OF_EVERY_RESUME
    assert SAID_OF_EVERY_RESUME in said_to_stay_of_every_resume(planted)


# ==========================================================================
# The branch comparison
# ==========================================================================


def test_an_ordinary_escalation_resumed_over_the_developers_commit_of_what_it_left_is_not_refused(
        target_root, harness, capsys, tmp_path):
    """The hook lets the escalation's record commit through and refuses the
    commit of the work on top of it, and the developer then commits that work
    — which puts their commit exactly where the stop's own would have been.
    The target ignores the record directories, so the tree is clean and only
    the nothing-has-changed guard can refuse. Running the story again is not
    refused: it re-enters the stage it stopped at and completes.

    The control is the same state with the record taken off first, which the
    guard refuses with no agent invoked: today's comparison takes the
    developer's commit for the stop's own. The state is then put back byte for
    byte as the stop wrote it before the resume above."""
    stops.ignoring_the_records(target_root)
    stopped_refusing(escalated, target_root, harness, capsys, tmp_path, ONLY_THE_WORK)
    stopped_at = stops.state_of(target_root)["current_stage"]
    assert stops.state_of(target_root)["escalation_commit"]
    the_developer_commits_what_the_stop_left(target_root)
    state_path = story_coordinator._state_path(stops.run_dir_of(target_root))
    as_the_stop_wrote_it = state_path.read_bytes()

    stops.rewrite_state(target_root, without_the_record)
    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert refused.code == 1
    assert refused.runner.calls == []

    state_path.write_bytes(as_the_stop_wrote_it)
    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == stopped_at
    assert stops.state_of(target_root)["status"] == "completed"


def stopped_unrun_over_the_developers_commit(target: Path, harness: Path, capsys,
                                             tmp_path: Path) -> None:
    """A stop because the clean-clone check could not run, whose record commit
    git let through and whose commit of the work it refused, in a target that
    ignores the record directories; then the environment fixed, commits
    allowed, and the developer's commit of the work the stop left."""
    stops.ignoring_the_records(target)
    command = stopped_because_a_check_could_not_run(target, harness, capsys,
                                                    tmp_path, ONLY_THE_WORK)
    assert stops.state_of(target)["escalation_commit"]
    provided(command)
    the_developer_commits_what_the_stop_left(target)


def comparison_of(target: Path) -> str:
    """What the branch comparison answers for the run's state as it stands."""
    tree = stops.tree_of(target)
    return story_coordinator.branch_moved_since_escalation(
        story_coordinator.load_state(stops.run_dir_of(target)), tree,
        harness_config.load_config(tree))


def resumed_line(target: Path) -> str:
    """The message of the last resume the run's history records."""
    lines = [entry["message"] for entry in stops.history_of(target)
             if entry["event"] == rerun.RESUMED]
    assert lines, "the run recorded no resume"
    return lines[-1]


def test_a_stop_that_recorded_a_check_that_could_not_run_is_re_entered_over_that_commit_saying_why(
        target_root, harness, capsys, tmp_path):
    """The check is provided again and the developer's commit of the leftover
    work sits where the stop's commit of it would have. The branch comparison
    answers a reason rather than sameness, and running the story again
    re-enters the stage — its agent invoked — with the resumed line saying so
    and carrying that reason, and completes.

    The control is the same stop in a second target, with the record taken off
    its state: the comparison answers sameness, and the resume runs the check
    again and then takes only the verifier's turn the check comes before, its
    resumed line saying so and not carrying the reason."""
    stopped_unrun_over_the_developers_commit(target_root, harness, capsys, tmp_path)
    why = comparison_of(target_root)
    assert why

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING
    line = resumed_line(target_root)
    assert "re-entering" in line
    assert why in line

    other = tmp_path / "the-same-stop-without-the-record"
    conftest.build_sample_target(other, stops.WORKFLOW["name"])
    stopped_unrun_over_the_developers_commit(other, harness, capsys, tmp_path)
    stops.rewrite_state(other, without_the_record)
    assert comparison_of(other) == ""

    rerun_resume = stops.run(other, harness, stops.Runner(other), capsys)

    assert rerun_resume.code == 0, rerun_resume.err
    assert rerun_resume.runner.calls == [VERIFYING]
    line = resumed_line(other)
    assert "re-running" in line
    assert why not in line


# ==========================================================================
# The note a re-entered stage is given
# ==========================================================================


def test_the_note_after_such_a_stop_names_the_commit_it_counts_from_and_says_the_leftover_work_was_committed(
        target_root, harness, capsys, tmp_path):
    """The hook lets the escalation's record commit through and refuses the
    commit of the work; the developer commits the work and the story is run
    again. The note the re-entered stage is given lists the developer's commit
    in a paragraph naming the escalation commit it counts from, and says what
    the stop left was committed or discarded before this resume.

    The control for the last is the note after a stop whose commits were made,
    below, which says nothing of it."""
    stopped_refusing(escalated, target_root, harness, capsys, tmp_path, ONLY_THE_WORK)
    commit = stops.state_of(target_root)["escalation_commit"]
    assert commit
    the_developer_commits_what_the_stop_left(target_root)

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    record = resume_record_of(target_root)
    [listing] = [one for one in paragraphs_of(record) if DEVELOPER_COMMIT in one]
    assert names_a_prefix_of(listing, commit)
    assert committed_or_discarded(record)


def test_the_note_after_a_stop_whose_commits_were_made_lists_the_fix_and_says_nothing_of_leftover_work(
        target_root, harness, capsys):
    """An ordinary escalation whose commits are made, and a fix the developer
    commits before running the story again. The note lists that commit in a
    paragraph naming the escalation commit it counts from, and says nothing of
    work the stop left being committed or discarded — which the note above, by
    the same reading, says."""
    escalated(target_root, harness, capsys)
    commit = stops.state_of(target_root)["escalation_commit"]
    assert commit
    tree = stops.tree_of(target_root)
    stops.write(tree / "src" / "fixed.py", "fixed = True\n")
    conftest.commit_setup(tree, DEVELOPER_FIX)

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    record = resume_record_of(target_root)
    [listing] = [one for one in paragraphs_of(record) if DEVELOPER_FIX in one]
    assert names_a_prefix_of(listing, commit)
    assert not committed_or_discarded(record)


def test_where_the_run_has_made_no_escalation_commit_the_note_says_so(
        target_root, harness, capsys, tmp_path):
    """The hook refuses every commit, so the run has made no escalation
    commit; the developer commits what the stop left and the story is run
    again. The note says the run has made no escalation commit, does not say
    no commit was made since one, and says what the stop left was committed or
    discarded before this resume.

    The control for "does not say no commit was made since" is the note below,
    after a stop whose escalation commit has nothing made since it, which the
    same reading finds saying so."""
    stopped_refusing(escalated, target_root, harness, capsys, tmp_path, EVERY_COMMIT)
    assert stops.state_of(target_root)["escalation_commit"] == ""
    the_developer_commits_what_the_stop_left(target_root)

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    paragraphs = [one.lower() for one in paragraphs_of(resume_record_of(target_root))]
    assert [one for one in paragraphs if NO_ESCALATION_COMMIT in one]
    assert not [one for one in paragraphs if NO_COMMIT_SINCE in one]
    assert committed_or_discarded(resume_record_of(target_root))


def test_the_note_after_a_stop_with_nothing_made_since_its_escalation_commit_says_so(
        target_root, harness, monkeypatch, capsys):
    """The control for the note above: a run stopped because a write failed,
    whose commits were made and which resumes with nothing changed, so nothing
    was committed since its escalation commit. Its note says no commit was
    made since, and does not say the run has made no escalation commit."""
    stops.stopped_on_a_write(target_root, harness, monkeypatch, capsys)
    assert stops.state_of(target_root)["escalation_commit"]

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    paragraphs = [one.lower() for one in paragraphs_of(resume_record_of(target_root))]
    assert [one for one in paragraphs if NO_COMMIT_SINCE in one]
    assert not [one for one in paragraphs if NO_ESCALATION_COMMIT in one]
