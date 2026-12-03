"""story-291 validation, the run half: every start and every resume of a run
records who asked for it, and where that identity came from.

A run used to record nothing about who asked for it. Since this story a fresh
run records who started it, on its state and in the committed execution log's
record of its start, and every resume records who resumed it, on the state as
the latest resumer and as a committed record of its own, leaving who started
the run as it was. The identity is the one given with l5-run's option, else
the target repository's git identity, else none, and each record says which.

What is validated here:

  * a run started with an identity records it as given, less its surrounding
    whitespace, on its state, on its start entry and in the committed record of
    its start, and no other entry or record carries it;
  * a run started without one records the repository's git identity in the
    Name <email> form, with git as the source; and where git names nobody, it
    records that none was given and runs exactly as a run whose git names
    somebody;
  * each way a run resumes — a paused run continued by a later process, the
    wait in place after a usage limit, the re-entry of an escalated or a
    crashed run, and the re-run of a check that could not run — records
    whoever asked for it, on the state and as a record of its own, and leaves
    the starter as it was however many resumes follow;
  * a refused resume records nothing;
  * a state file and history entries written before these fields existed
    still load, the resume of such a run records its resumer and leaves its
    starter not recorded, and a history record carrying no source is told
    apart from one saying none was given;
  * an identity given blank, or holding a line break, another control
    character or text that cannot be written as UTF-8, is refused, naming the
    option, before anything is looked up, fetched, approved, created or run —
    by l5-run and by the run itself — and leaving the option off is never
    refused.

How it is driven. The runs are the target, workflow and fake runner of
`tests/test_a_run_commits_the_history_it_writes.py`, whose history is
committed, so the committed log is read where a run leaves it. The re-run of a
check that could not run is driven on the subject, fixtures and stops of
`tests/test_a_check_that_could_not_run_is_run_again_on_resume.py`, whose
output schema check is made unable to run through that module's seam; that
module's inspection recorder and seam are autouse fixtures and so apply to
every test here, where they record an inspection nothing declares and pass
every schema check through while the seam is closed. l5-run is loaded as a
module, with everything it calls past its refusal replaced by recorders.

Every identity a run here is given differs from the fixture's git identity and
from every other identity here, so a swapped source, a missing record or a
starter a resume overwrote each fail. The field names a record carries are
taken from the coordinator's own composition of them, `requested_fields`,
rather than written here, and only the names: what an entry or record carries
under them is held to the person and source the test gave that run — the
identity with its source, or the source alone where none was given — so a
writer that wrote a wrong value, or kept an empty identity where none was
given, fails here. The case where git names nobody takes
`tests/conftest.py`'s `git_names_nobody`, which keeps git from answering out
of the configuration of the machine running the suite, and gives git its
author and committer through its own variables so the run can still commit.
Nothing invokes a model, nothing sleeps and no clock is read: the one wait is
injected and the clock it reads is supplied.

Every absence asserted here sits beside a presence the same reading reports:
"no other record carries the identity" beside the start and resume records
that do; "a refused resume recorded nothing" beside the resume before it,
which did; "an older record carries no source" beside a record saying none was
given, which carries one; and "a refusal reached nothing" beside the same
invocation with a value it accepts, where every recorder sees its call.
"""
from __future__ import annotations

import contextlib
import dataclasses
import json
import sys
import types
from collections import Counter
from pathlib import Path

import pytest

import brief_key
import conftest
import harness_config
import keep_awake
import launching
import plan_approval
import requester
import schema_validator
import story_coordinator
import story_lookup
from agent_runner import CapacityStop

import test_a_check_that_could_not_run_is_run_again_on_resume as unrun
from test_a_check_that_could_not_run_is_run_again_on_resume import (  # noqa: F401 - fixtures used by name; inspections and seam are autouse
    harness,
    inspections,
    make,
    seam,
)
from test_a_run_commits_the_history_it_writes import (  # noqa: F401 - environment is a fixture used by name
    DECLARATIONS,
    EVENT,
    FAIL,
    INSIDE_THE_BOUND,
    OUTCOME_LOG,
    STORY_ID,
    TERMINAL_PATHS,
    Runner,
    committed_records,
    declared_status,
    environment,
    git,
    kinds_routed_to,
    run_dir_of,
    run_root_of,
    start_kind,
)

#: The code a run that escalates exits with, read off the module whose terminal
#: paths name it, and the one a run that pauses exits with.
ESCALATED = TERMINAL_PATHS["escalation"][1]
PAUSED = story_coordinator.PAUSE_EXIT_CODE

#: The people the runs below are asked for: unlike each other, and unlike the
#: git identity the fixture configures, which the first test holds them to.
STARTER = "Ada Lovelace <ada@example.com>"
RESUMER = "Grace Hopper <grace@example.com>"
LATER = "Katherine Johnson <katherine@example.com>"

#: An identity with no email in it and a character outside ASCII: it need not
#: have the Name <email> shape, and is recorded exactly as given.
SHAPELESS = "Zoë, acting for a phone app's user"

#: What a run records where nobody asked, and what a state that predates the
#: record reads as: an identity and a source both empty.
NOT_RECORDED = requester.Requester("", "")

#: The state's fields story-291 added, as a state.json written before it lacks
#: them. Held to being fields the state declares, so a rename reddens here
#: rather than leaving the earlier harness's state file carrying them still.
STATE_FIELDS = ("started_by", "started_by_source",
                "last_resumed_by", "last_resumed_by_source")
assert set(STATE_FIELDS) <= {
    field.name for field in dataclasses.fields(story_coordinator.RunState)}

#: The clock the one wait in place reads, supplied so nothing here reads one.
AT = 1_796_000_000.0

#: Git's own variables for the author and committer of a commit, which a
#: commit reads where the configuration names nobody and `git config` does not.
COMMIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "A Committer",
    "GIT_AUTHOR_EMAIL": "committer@example.com",
    "GIT_COMMITTER_NAME": "A Committer",
    "GIT_COMMITTER_EMAIL": "committer@example.com",
}


# --------------------------------------------------------------------------
# What is read of a run
# --------------------------------------------------------------------------


def run(target: Path, harness: Path, runner, **options) -> int:
    return story_coordinator.run_story(STORY_ID, harness, target, runner, **options)


def given(identity: str) -> requester.Requester:
    """`identity` as a run records it once it was given with the option."""
    return requester.Requester(identity, requester.SUPPLIED)


def starter(run_dir: Path) -> requester.Requester:
    state = story_coordinator.load_state(run_dir)
    return requester.Requester(state.started_by, state.started_by_source)


def last_resumer(run_dir: Path) -> requester.Requester:
    state = story_coordinator.load_state(run_dir)
    return requester.Requester(state.last_resumed_by, state.last_resumed_by_source)


def asked_names() -> set[str]:
    """The names an entry or a record says who asked under: the keys of the
    coordinator's composition of those fields, and nothing of its values."""
    return set(story_coordinator.requested_fields(given(STARTER)))


def carried(record: dict) -> Counter:
    """The values `record` carries under those names, as a multiset."""
    return Counter(record[key] for key in asked_names() if key in record)


def expected(who: requester.Requester) -> Counter:
    """What an entry or record saying `who` asked carries under those names,
    built from the person and source the test gave the run rather than from
    the coordinator's writer: the identity with its source, or, where no
    identity was given, the source alone and no empty identity beside it."""
    assert who.source, who
    return Counter([who.identity, who.source] if who.identity else [who.source])


def says(record: dict, who: requester.Requester) -> bool:
    """Whether a history entry or a log record says `who` asked, and nothing
    else of who asked: under the names the coordinator writes, exactly the
    values `expected` builds for `who` — so a writer that wrote a wrong
    identity or source, or kept an empty identity where none was given, makes
    it false."""
    return carried(record) == expected(who)


def as_the_coordinator_writes(who: requester.Requester) -> dict:
    """The fields the coordinator adds to an entry saying `who` asked, less
    those `append_event` leaves off. An input only, for building an entry by
    hand: no assertion here expects what this returns."""
    return {key: value for key, value in
            story_coordinator.requested_fields(who).items() if value is not None}


def carriers(records: list[dict]) -> list[dict]:
    """The entries or records that say anything of who asked."""
    names = asked_names()
    return [record for record in records if names & set(record)]


def pausing(target: Path, **stop) -> Runner:
    """A runner whose first invocation stops for capacity. With no reset time
    the run exits paused; with one inside the bound it waits in place."""
    return Runner(target, capacity={0: CapacityStop(signal="a capacity stop", **stop)})


def no_wait(seconds: float) -> None:
    raise AssertionError(f"the run waited {seconds}s where it was meant to exit")


# --------------------------------------------------------------------------
# A fresh run records who started it
# --------------------------------------------------------------------------


#: Identities given to a run, each with what the run records of it.
GIVEN_FORMS = {
    "Name <email>, with whitespace around it": (f"  {STARTER}\t ", STARTER),
    "of no particular shape": (SHAPELESS, SHAPELESS),
}


@pytest.mark.parametrize("form", sorted(GIVEN_FORMS))
def test_a_run_started_with_an_identity_records_it_as_given(environment, form):
    """On the state, on the start entry and in the committed record of the
    start, with the source saying it was given; never resumed, so no resumer.
    The start's record is the only one carrying anything of who asked, and the
    start entry the only entry: each absence beside the presence the same
    reading finds."""
    as_given, recorded = GIVEN_FORMS[form]
    target, harness = environment()
    assert requester.git_identity(target) not in ("", recorded)

    assert run(target, harness, Runner(target), requested_by=as_given) == 0

    run_dir = run_dir_of(target)
    assert starter(run_dir) == given(recorded)
    assert last_resumer(run_dir) == NOT_RECORDED
    entries = story_coordinator.load_history(run_dir)
    assert carriers(entries) == entries[:1]
    assert says(entries[0], given(recorded))
    records = committed_records(target)
    assert records[0]["status"] == declared_status(start_kind(run_dir))
    assert carriers(records) == records[:1]
    assert says(records[0], given(recorded))


def test_a_run_started_without_one_records_the_repository_s_git_identity(
        environment):
    """In the Name <email> form, built here from what git's configuration
    gives each half, which is the identity the plan approval records too; and
    with git as its source."""
    target, harness = environment()
    name = git(target, "config", "user.name").strip()
    email = git(target, "config", "user.email").strip()
    assert name and email

    assert run(target, harness, Runner(target)) == 0

    read = requester.Requester(f"{name} <{email}>", requester.GIT)
    assert read.identity == requester.git_identity(target)
    assert starter(run_dir_of(target)) == read
    assert says(committed_records(target)[0], read)


def test_a_run_whose_git_names_nobody_records_that_none_was_given_and_runs_as_any_other(
        environment, monkeypatch, tmp_path):
    """The source says none and no identity is written, which is not the
    "not recorded" of a state that predates the record; and the run reaches
    the same points, recorded in the same order, as one run first in a target
    whose git names somebody."""
    control, control_harness = environment("named")
    assert run(control, control_harness, Runner(control)) == 0
    target, harness = environment("nobody")
    nobody = conftest.git_names_nobody(target, tmp_path / "git-names-nobody")
    for name, value in {**nobody, **COMMIT_IDENTITY}.items():
        monkeypatch.setenv(name, value)

    assert run(target, harness, Runner(target)) == 0

    none_given = requester.Requester("", requester.NONE)
    assert none_given != NOT_RECORDED
    assert starter(run_dir_of(target)) == none_given
    records = committed_records(target)
    assert says(records[0], none_given)
    assert [record["status"] for record in records] \
        == [record["status"] for record in committed_records(control)]


# --------------------------------------------------------------------------
# Every resume records who asked for it, and none changes who started the run
# --------------------------------------------------------------------------


def test_a_paused_run_continued_by_later_processes_records_each_resumer_and_keeps_its_starter(
        environment):
    """Started and paused by one person, resumed and paused again by another,
    and resumed to completion by a third: after each resume the state names
    that resume's requester as the latest and the first as the starter, and
    the committed log holds a record for each resume saying who asked, beside
    the start's."""
    target, harness = environment()
    run_dir = run_dir_of(target)

    assert run(target, harness, pausing(target), requested_by=STARTER,
               sleep=no_wait) == PAUSED
    assert last_resumer(run_dir) == NOT_RECORDED
    paused = committed_records(target)

    assert run(target, harness, pausing(target), requested_by=RESUMER,
               sleep=no_wait) == PAUSED
    assert (starter(run_dir), last_resumer(run_dir)) \
        == (given(STARTER), given(RESUMER))
    paused_again = committed_records(target)
    first_resume = paused_again[len(paused)]
    assert says(first_resume, given(RESUMER))

    assert run(target, harness, Runner(target), requested_by=LATER) == 0
    assert (starter(run_dir), last_resumer(run_dir)) \
        == (given(STARTER), given(LATER))
    completed = committed_records(target)
    second_resume = completed[len(paused_again)]
    assert says(second_resume, given(LATER))
    assert says(completed[0], given(STARTER))
    assert carriers(completed) == [completed[0], first_resume, second_resume]


def test_each_wait_in_place_records_a_resume_by_the_person_behind_the_process_that_waited(
        environment):
    """A run started and paused by one person is resumed by another, whose
    process meets a usage limit with its reset inside the bound and waits it
    out in place. That wait's resume is recorded as the resumer's, the person
    behind the waiting process, and not as the starter's."""
    target, harness = environment()
    run_dir = run_dir_of(target)
    assert run(target, harness, pausing(target), requested_by=STARTER,
               sleep=no_wait) == PAUSED
    paused = committed_records(target)

    slept: list[float] = []
    waits = pausing(target, reset_at=AT + INSIDE_THE_BOUND)
    assert run(target, harness, waits, requested_by=RESUMER,
               sleep=slept.append, clock=lambda: AT) == 0
    assert slept, "the run did not wait in place, so it never resumed there"

    completed = committed_records(target)
    resumes = carriers(completed)[1:]
    assert resumes[0] == completed[len(paused)]
    assert len(resumes) == 2, "the later process's resume and the wait's"
    for resume in resumes:
        assert says(resume, given(RESUMER)), resume
    assert says(completed[0], given(STARTER))
    assert (starter(run_dir), last_resumer(run_dir)) \
        == (given(STARTER), given(RESUMER))


def as_a_dead_process_leaves_it(run_dir: Path) -> None:
    """Leave the run recorded as running, the way a process that died does —
    written onto the state an escalation left, which reaches the same resume.
    The run directory is ignored, so the tree stays as the stop left it."""
    path = run_dir / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state["status"] = "running"
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


#: How each stopped run is left before it is re-entered.
RE_ENTRIES = {
    "escalated": lambda run_dir: None,
    "crashed": as_a_dead_process_leaves_it,
}


@pytest.mark.parametrize("stopped", sorted(RE_ENTRIES))
def test_the_re_entry_of_a_stopped_run_records_its_resumer_and_a_refused_resume_records_nothing(
        environment, stopped):
    """The re-entry records the resumer on the state and as a committed record
    of its own and leaves the starter. A further resume of the run, completed
    by then, is refused, and records nothing: the latest resumer and every
    history entry are as the accepted resume left them."""
    target, harness = environment()
    run_dir = run_dir_of(target)
    assert run(target, harness, Runner(target, verdict=FAIL),
               requested_by=STARTER) == ESCALATED
    RE_ENTRIES[stopped](run_dir)
    stopped_at = committed_records(target)

    assert run(target, harness, Runner(target), requested_by=RESUMER) == 0

    assert (starter(run_dir), last_resumer(run_dir)) \
        == (given(STARTER), given(RESUMER))
    completed = committed_records(target)
    assert says(completed[len(stopped_at)], given(RESUMER))
    assert carriers(completed) == [completed[0], completed[len(stopped_at)]]

    entries = story_coordinator.load_history(run_dir)
    refused = Runner(target)
    assert run(target, harness, refused, requested_by=LATER) != 0
    assert refused.calls == []
    assert last_resumer(run_dir) == given(RESUMER)
    assert story_coordinator.load_history(run_dir) == entries


def test_the_re_run_of_a_check_that_could_not_run_records_its_resumer(make, seam):
    """The output schema check cannot run, so the run stops; the check is made
    able to run and the run resumed. It is the re-run — no stage's agent is
    invoked and no entry of the run is opened — and it records its resumer on
    the state, on its resumed entry and in the log, leaving the starter. That
    subject ignores its history directory, so the log is read where the run
    wrote it rather than out of a commit."""
    stop = unrun.SCHEMA_STOP
    subject = make("unrun")
    unrun.break_the_environment(subject, stop, seam)
    assert unrun.drive(subject, unrun.runner_for(subject, stop),
                       requested_by=STARTER) == ESCALATED
    assert unrun.record_of(subject), "the stop recorded no check that could not run"
    unrun.fix_the_environment(subject, stop, seam)

    resumed = unrun.runner_for(subject, stop)
    assert unrun.drive(subject, resumed, requested_by=RESUMER) == 0

    assert resumed.calls == unrun.turns_after_the_rerun(stop) == []
    assert story_coordinator.load_state(subject.run_dir).resume_count == 0
    assert (starter(subject.run_dir), last_resumer(subject.run_dir)) \
        == (given(STARTER), given(RESUMER))
    started, resume = carriers(subject.history())
    assert says(started, given(STARTER)) and says(resume, given(RESUMER))
    tree = subject.tree
    log = harness_config.history_segment(
        harness_config.history_dir(tree, harness_config.load_config(tree)),
        STORY_ID) / OUTCOME_LOG
    records = [json.loads(line)
               for line in log.read_text(encoding="utf-8").splitlines() if line]
    started_record, resumed_record = carriers(records)
    assert says(started_record, given(STARTER))
    assert says(resumed_record, given(RESUMER))


# --------------------------------------------------------------------------
# What was written before the record existed
# --------------------------------------------------------------------------


def as_an_earlier_harness_wrote_it(run_dir: Path) -> None:
    """Take the fields story-291 added off the run's state and its history
    entries, as a harness before it wrote them. Each was there to take, so the
    files are shown to have changed."""
    path = run_dir / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    assert set(STATE_FIELDS) <= set(state), state
    path.write_text(json.dumps({key: value for key, value in state.items()
                                if key not in STATE_FIELDS}, indent=2) + "\n",
                    encoding="utf-8")
    history = run_dir / "execution-history.json"
    entries = json.loads(history.read_text(encoding="utf-8"))
    assert carriers(entries), "no entry carried anything of who asked"
    names = asked_names()
    history.write_text(json.dumps([{key: value for key, value in entry.items()
                                    if key not in names} for entry in entries],
                                  indent=2) + "\n", encoding="utf-8")


def test_a_run_started_before_the_record_existed_records_its_resumer_and_leaves_its_starter_not_recorded(
        environment):
    """The earlier harness's state and history load; the starter reads as not
    recorded, before the resume and after it, rather than being credited to
    whoever resumed; and the resumer is recorded."""
    target, harness = environment()
    run_dir = run_dir_of(target)
    assert run(target, harness, Runner(target, verdict=FAIL),
               requested_by=STARTER) == ESCALATED
    as_an_earlier_harness_wrote_it(run_dir)
    assert starter(run_dir) == NOT_RECORDED

    assert run(target, harness, Runner(target), requested_by=RESUMER) == 0

    assert starter(run_dir) == NOT_RECORDED
    assert last_resumer(run_dir) == given(RESUMER)
    (resume,) = carriers(story_coordinator.load_history(run_dir))
    assert says(resume, given(RESUMER))


def test_a_record_carrying_no_source_is_told_apart_from_one_saying_none_was_given():
    """An entry written before the fields existed projects, for every kind the
    execution log routes, a record carrying nothing of who asked, which the
    log's declaration accepts; an entry saying none was given projects one
    carrying that source, which the same reading finds."""
    declaration = DECLARATIONS[OUTCOME_LOG]
    none_given = requester.Requester("", requester.NONE)
    for kind in kinds_routed_to(OUTCOME_LOG):
        entry = {"sequence": 1, "timestamp": "2026-12-02 12:00:00",
                 EVENT: kind, "message": "a routed entry"}
        older = story_coordinator.history_record(entry, [], STORY_ID, declaration)
        saying_none = story_coordinator.history_record(
            {**entry, **as_the_coordinator_writes(none_given)}, [], STORY_ID,
            declaration)
        assert schema_validator.validate(older, declaration) == [], kind
        assert schema_validator.validate(saying_none, declaration) == [], kind
        assert carriers([older]) == [], kind
        assert carried(saying_none) == Counter([requester.NONE]), kind


# --------------------------------------------------------------------------
# An identity that cannot be recorded is refused before anything happens
# --------------------------------------------------------------------------


#: Values given to the option that cannot be recorded: blank once its
#: surrounding whitespace is gone, holding what would break the one line it is
#: recorded on, or holding what cannot be written at all — a lone surrogate,
#: which is what Python makes of a byte on the command line that is not UTF-8.
UNRECORDABLE = {
    "blank": "",
    "whitespace alone": " \t ",
    "a line break": "Ada Lovelace\n<ada@example.com>",
    "a line separator": "Ada Lovelace <ada@example.com>",
    "a control character": "Ada \x1b[31mLovelace",
    "text that is not UTF-8": "Ada Lovelace \udcff",
}

#: A brief's key, as l5-run is given one: what it would look up and fetch.
BRIEF_KEY = "a-brief-key"


@pytest.fixture
def l5_run(monkeypatch, environment):
    """l5-run as a module, and the calls it made past its own reading of the
    arguments: the check that Claude Code can start, the lookup of the target,
    the lookup of the brief, the run-time approval and the run. Each is a
    recorder, so a refusal is told from an acceptance by what was called."""
    target, _ = environment()
    script = conftest.load_script("l5-run", name="l5_run_records_who_asked")
    calls: list[tuple[str, object]] = []

    def recorder(name: str, result):
        def record(*args, **kwargs):
            calls.append((name, kwargs.get("requested_by")))
            return result
        return record

    monkeypatch.setattr(launching, "claude_command", recorder("claude", ["claude"]))
    monkeypatch.setattr(harness_config, "find_target_root",
                        recorder("target", target))
    monkeypatch.setattr(story_lookup, "look_up", recorder(
        "lookup", types.SimpleNamespace(story_id=STORY_ID, unresolved=False)))
    monkeypatch.setattr(plan_approval, "approve_waiting_plan", recorder(
        "approval", types.SimpleNamespace(go_on=True, status=0)))
    # Nothing to hold the machine awake for, since the run is a recorder.
    monkeypatch.setattr(keep_awake, "held_awake",
                        lambda what: contextlib.nullcontext())
    # A status other than completed, so nothing runs after the run.
    monkeypatch.setattr(story_coordinator, "run_story", recorder("run", 1))

    def invoke(*arguments: str) -> int:
        monkeypatch.setattr(sys, "argv", ["l5-run", *arguments])
        return script.main()
    return invoke, calls


#: Where the option is written: ahead of a brief's key, after it, and beside
#: the option naming a story by its number.
PLACES = {
    "ahead of the brief": lambda option: (*option, BRIEF_KEY),
    "after the brief": lambda option: (BRIEF_KEY, *option),
    "beside --story": lambda option: (brief_key.STORY_OPTION, STORY_ID, *option),
}


@pytest.mark.parametrize("place", sorted(PLACES))
@pytest.mark.parametrize("value", sorted(UNRECORDABLE))
def test_l5_run_refuses_an_identity_it_cannot_record_before_anything_is_looked_up_or_run(
        l5_run, capsys, value, place):
    """Refused with the problem the shared rule names, which names the option,
    and so not by the usage, which names every option too."""
    invoke, calls = l5_run
    problem = requester.given_problem(UNRECORDABLE[value])
    assert requester.OPTION in problem

    assert invoke(*PLACES[place]((requester.OPTION, UNRECORDABLE[value]))) != 0

    assert calls == []
    assert problem in capsys.readouterr().err


def test_l5_run_hands_on_an_identity_it_can_record_wherever_it_is_written_and_never_refuses_leaving_it_off(
        l5_run):
    """The control for the refusals: the same invocations with a value that
    can be recorded, and with none, reach every call the refusals did not —
    the lookup of the brief wherever one was named — and hand the run what was
    given, or nothing where nothing was."""
    invoke, calls = l5_run
    for place, written in PLACES.items():
        for value, handed in ((f" {STARTER} ", STARTER), (SHAPELESS, SHAPELESS)):
            calls.clear()
            invoke(*written((requester.OPTION, value)))
            reached = [name for name, _ in calls]
            assert {"claude", "target", "approval", "run"} <= set(reached), place
            assert ("lookup" in reached) == (BRIEF_KEY in written(()))
            assert dict(calls)["run"].strip() == handed, place
        calls.clear()
        invoke(*written(()))
        assert dict(calls)["run"] is None, place


@pytest.mark.parametrize("value", sorted(UNRECORDABLE))
def test_the_run_refuses_an_identity_it_cannot_record_before_it_creates_anything(
        environment, capsys, value):
    """The run holds the same rule as l5-run, for a caller handing it a value
    directly: refused, naming the option, with no stage invoked, no run
    directory and no worktree. The control is the same target run with a value
    that can be recorded, which invokes its stages and makes both."""
    target, harness = environment()
    refused = Runner(target)

    assert run(target, harness, refused,
               requested_by=UNRECORDABLE[value]) != 0

    problem = requester.given_problem(UNRECORDABLE[value])
    assert requester.OPTION in problem
    assert problem in capsys.readouterr().err
    assert refused.calls == []
    assert not run_dir_of(target).exists()
    assert not run_root_of(target).exists()
    accepted = Runner(target)
    assert run(target, harness, accepted, requested_by=STARTER) == 0
    assert accepted.calls
    assert run_dir_of(target).is_dir() and run_root_of(target).is_dir()
