"""story-291 validation, the planning half: a planning session records who
started it, every approval of its plan carries that into the committed record
of the approval, and approve and run hands the run the identity it was given.

A planning session used to record nothing about who started it, and the
record beside its worktree is deleted with the worktree, so nothing durable
said who planned an approved story. Since this story l5-plan resolves who
asked, by the rule a run does — the identity given with its option, else the
repository's git identity, else none — and writes it with its source into the
planning record; the record keeps it when it is rewritten to name a claimed
id, and going back to the session with --resume leaves it as it is. Wherever
the session's plan is approved, at the end of planning or later when l5-run
approves it, the conferring record names that starter, while the mandate
itself still names git's identity. Approve and run passes on an identity given
to l5-plan, and passes nothing where none was given, so the run reads git.

What is validated here:

  * the planning record names the identity given, less its surrounding
    whitespace, with the source saying it was given; where git names nobody it
    says none was given, and the session carries on (the git case is held by
    `tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py`'s
    test of the record l5-plan leaves);
  * the record keeps the starter when it is rewritten to name a claimed id,
    and going back with --resume, under another identity, leaves the record
    byte for byte as it was;
  * the conferring record carries the session's starter at the end of
    planning, after going back with --resume, and when l5-run approves a plan
    planning left unapproved, whatever identity l5-run was given; it carries
    "none given" for a session started where git named nobody, and nothing of
    the starter for a planning record written before the starter was recorded;
  * the planning record's reader tells a record naming no starter from one
    saying none was given;
  * approve and run hands the launched run the identity given to l5-plan, as
    one argument exactly as given, and hands it nothing where none was given;
  * l5-plan refuses an identity given blank, or holding a line break, another
    control character or text that cannot be written as UTF-8, naming the
    option, before it looks at the target or goes back to a session, wherever
    the option is written, --resume included; and leaving it off is never
    refused;
  * the command a fetch refusal offers for planning a line as text carries
    neither the option naming the identity nor the identity, and keeps every
    other option written ahead of the word.

How it is driven. The real `scripts/l5-plan` and `scripts/l5-run` run as
subprocesses against the throwaway targets, bare remotes and stub sessions the
planning modules already build: a target planning from text is
`tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py`'s, run
there with l5-run stopped after its approval by a stage no workflow defines;
a target planning from a brief, whose session ends with a draft and is gone
back to, is
`tests/test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to.py`'s;
and approve and run is driven through
`tests/test_plan_run_offer.py`'s harness root whose `scripts/l5-run` is a stub
recording the arguments it was started with. The refusals of an identity are
driven with l5-plan loaded as a module and the first thing past each refusal
replaced by a recorder; the fetch refusal is driven through
`tests/test_plan_from_a_brief.py`'s observation of a refused invocation, on
`tests/test_workflow_proposal.py`'s target configuring no command to fetch a
brief. Every identity given here differs from the targets' git identity and
from every other, so a swapped source or a starter replaced by a later
identity fails.

The fields a conferring record says the starter in are not written here: they
are the fields a record `plan_mandate.record` writes for a planning starter
has and one it writes for none lacks, read off records it writes to a scratch
directory, and an approval's record is compared, in those fields, with the one
`plan_mandate.record` writes for the starter the approval should have handed
it. The planning record's fields are read off `plan_approval`, which declares
them.

Every absence asserted here sits beside a presence the same reading reports:
"the older record's conferring record says nothing of the starter" beside the
record naming one, where the same reading finds it; "the launched run is handed
no identity" beside the run handed one; "a refusal reached nothing" beside
the same invocation with a value it accepts, which reaches the recorder; and
"the offered command carries no identity" beside the other option typed ahead
of the word, which the same command carries.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest

import conftest
import harness_config
import launching
import plan_approval
import plan_mandate
import plan_run_offer
import requester
import story_coordinator

from test_a_fetched_brief_names_its_canonical_key_and_label import CANONICAL
from test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to import (
    KEEPS,
    PLANNING_THE_BRIEF,
    REQUEST,
    RESUME_OPTION,
    WORKFLOW_OPTION,
    a_brief_target,
    plan as l5_plan,
    the_draft,
    the_story,
    the_way_back_command,
    the_worktree,
    typed_words,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    UNDEFINED_STAGE,
    a_target,
    mandate_of,
    next_reserved_id,
    planning_record,
    run_l5_run,
    stories_relative,
)
from test_every_planning_outcome_that_leaves_a_plan_names_the_run_that_offers_it import (
    CARRIED,
)
from test_a_run_records_who_started_and_resumed_it import (
    BRIEF_KEY,
    UNRECORDABLE,
    given,
)
from test_an_option_written_after_the_request_takes_effect import (
    BASE_OPTION,
    ELSEWHERE,
)
from test_plan_commit import PLANNED_WORKFLOW, artifact, kept_worktree, writes
from test_plan_from_a_brief import refusal_output
from test_plan_run_offer import RUNS, plan_on_a_terminal, stubbed_harness
from test_story_mandate import planned_conferring_records
from test_workflow_proposal import (  # noqa: F401 - planning_harness is a fixture used by name
    ADDING,
    build_planning,
    invocations,
    planning_harness,
)

#: The people sessions and runs here are asked for: unlike each other, and
#: unlike the git identity every target here configures.
PLANNER = "Ada Lovelace <ada@example.com>"
RESUMER = "Grace Hopper <grace@example.com>"
RUNNER = "Katherine Johnson <katherine@example.com>"

#: An identity carrying what a shell would read — quotes, a dollar sign, a
#: semicolon — and a character outside ASCII. Handed through a shell it would
#: arrive changed or split; handed as one argument it arrives exactly as given.
UNQUOTED = "Zoë O'Neil \"Zed\" <zoe@example.org>; echo $HOME"


def planning_text(planning, story_id: str) -> str:
    """What the stub session writes: the plan of `story_id`."""
    return writes((stories_relative(planning, story_id), artifact(story_id)))


def plan_text(planning, written: str, *options: str, reply: str,
              **environment):
    """The real l5-plan planning request text under the planned workflow, with
    `options` ahead of the request, at a terminal holding `reply`."""
    return l5_plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, *options, REQUEST,
                   reply=reply, L5_STUB_WRITE=written, **environment)


def recorded(worktree: Path) -> dict:
    """The planning record beside `worktree`, as l5-plan wrote it."""
    return json.loads(planning_record(worktree).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# What a conferring record says of the planning starter
# --------------------------------------------------------------------------


#: The story the stand-in conferrals below are recorded for.
STAND_IN = "story-777"


def conferred_for(scratch: Path, starter: requester.Requester | None) -> dict:
    """The conferring record `plan_mandate.record` writes for a stand-in
    conferral whose planning session `starter` started, read back from the log
    the declaration routes it to, under a directory of its own in `scratch`."""
    scratch.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(dir=scratch))
    mandate = plan_mandate.Mandate(
        path=target / "stand-in.yaml", story_id=STAND_IN, source_kind="human",
        conferred_by="A Developer <developer@example.com>",
        conferred_at="2026-12-02 09:00:00", stamped=True, detail="")
    directory = plan_mandate.record(target, {}, mandate, starter)
    event = story_coordinator.HISTORY_EVENT_PROPERTY
    (log,) = [harness_config.history_segment(directory, STAND_IN) / name
              for name, declaration
              in story_coordinator.history_log_declarations().items()
              if plan_mandate.CONFERRED_EVENT
              in declaration["properties"][event]["enum"]]
    (record,) = [json.loads(line)
                 for line in log.read_text(encoding="utf-8").splitlines() if line]
    return record


def planning_starter_in(record: dict, scratch: Path) -> dict:
    """The fields of a conferring record saying who started the planning
    session: those a record written with no planning starter lacks."""
    plain = conferred_for(scratch, None)
    return {key: value for key, value in record.items() if key not in plain}


def planning_starter_for(starter: requester.Requester, scratch: Path) -> dict:
    """Those fields as `plan_mandate.record` writes them for `starter`."""
    return planning_starter_in(conferred_for(scratch, starter), scratch)


def test_the_conferring_record_carries_a_planning_starter_with_its_source(tmp_path):
    """Given an identity, the record carries it and its source in fields of
    their own; given that none was given, it carries that source, in the same
    field, and no identity. The approvals below are compared with these, so
    this is what makes those comparisons say a starter reached the record
    rather than that two records both lack one."""
    named = planning_starter_for(given(PLANNER), tmp_path)
    none_given = planning_starter_for(
        requester.Requester("", requester.NONE), tmp_path)

    assert sorted(named.values()) == sorted([PLANNER, requester.SUPPLIED])
    assert list(none_given.values()) == [requester.NONE]
    assert set(none_given) < set(named)


# --------------------------------------------------------------------------
# The planning record names who started the session, and keeps it
# --------------------------------------------------------------------------


def test_the_planning_record_tells_a_starter_not_recorded_from_none_given(tmp_path):
    """Written and read back by the planning record's own writer and reader:
    a record naming no starter reads as naming nobody, which is not the "none
    given" a record saying so reads as, and a given identity reads back with
    its source."""
    for case, starter in {"not recorded": None,
                          "none given": requester.Requester("", requester.NONE),
                          "given": given(PLANNER)}.items():
        repository = tmp_path / case
        repository.mkdir()
        conftest.init_repository(repository)
        assert plan_approval.write_planning_record(
            repository, PLANNED_WORKFLOW, None, started_by=starter) == ""
        assert plan_approval.read_planning_record(repository).starter == starter, case


def test_the_record_keeps_its_starter_when_it_is_rewritten_to_name_a_claimed_id(
        tmp_path):
    """The session writes its plan under an id other than the one it reserved,
    so planning claims that id and rewrites the record whole to name it; the
    rewritten record still names who started the session."""
    planning = a_target(tmp_path)
    assert next_reserved_id(planning) != CARRIED

    rejected = plan_text(planning, planning_text(planning, CARRIED),
                         requester.OPTION, PLANNER, reply=conftest.REJECTS)

    assert rejected.returncode != 0, rejected.stdout + rejected.stderr
    record = plan_approval.read_planning_record(kept_worktree(rejected))
    assert record.claimed_id == CARRIED, record
    assert record.session_id, record
    assert record.starter == given(PLANNER)


def test_a_session_whose_git_names_nobody_records_that_none_was_given_and_its_approval_says_so(
        tmp_path):
    """Started where git names nobody, the session records the source none and
    no identity, and carries on: the stub session ran and wrote its plan. Once
    git names somebody again — a mandate needs it — l5-run approves the plan,
    and the conferring record says the session's starter was nobody."""
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    nobody = conftest.git_names_nobody(planning.root, tmp_path / "git-names-nobody")

    rejected = plan_text(planning, planning_text(planning, story_id),
                         reply=conftest.REJECTS, **nobody)

    assert rejected.returncode != 0, rejected.stdout + rejected.stderr
    worktree = kept_worktree(rejected)
    assert (worktree / stories_relative(planning, story_id)).is_file()
    none_given = requester.Requester("", requester.NONE)
    held = recorded(worktree)
    assert held[plan_approval.STARTED_BY_SOURCE] == requester.NONE
    assert plan_approval.STARTED_BY not in held
    assert plan_approval.read_planning_record(worktree).starter == none_given

    for key, value in zip(conftest.GIT_IDENTITY_KEYS, ("Test", "test@example.com")):
        assert planning.git("config", key, value).returncode == 0
    approved = run_l5_run(planning, story_id, conftest.APPROVES_AND_RUNS)
    assert UNDEFINED_STAGE in approved.stderr, approved.stdout + approved.stderr
    (record,) = planned_conferring_records(planning, story_id)
    assert planning_starter_in(record, tmp_path / "scratch") \
        == planning_starter_for(none_given, tmp_path / "scratch")


def test_going_back_with_resume_leaves_the_starter_as_it_was_and_its_approval_names_it(
        tmp_path):
    """A session started for one person ends with a draft and is kept. Gone
    back to with --resume for another person, given the option after the
    request, it ends with the draft again, and the planning record is byte for
    byte as it was. Gone back to once more for that person, given the option
    ahead of the request, it writes its story and is approved, and the
    conferring record names the person the session was started for."""
    planning = a_brief_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)

    kept = l5_plan(planning, requester.OPTION, PLANNER, *PLANNING_THE_BRIEF,
                   reply=KEEPS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert kept.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE), \
        kept.stdout + kept.stderr
    assert plan_approval.read_planning_record(worktree).starter == given(PLANNER)
    as_started = planning_record(worktree).read_text(encoding="utf-8")
    typed = typed_words(the_way_back_command(planning, story_id, key=CANONICAL))
    script = Path(typed[0])

    again = l5_plan(planning, *typed[1:], requester.OPTION, RESUMER, reply=KEEPS,
                    script=script, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert again.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE), \
        again.stdout + again.stderr
    assert len(invocations(planning)) == 2, "the session was not gone back to"
    assert planning_record(worktree).read_text(encoding="utf-8") == as_started

    approved = l5_plan(planning, requester.OPTION, RESUMER, *typed[1:],
                       reply=conftest.APPROVES, script=script,
                       L5_STUB_WRITE=writes(the_draft(worktree),
                                            the_story(planning, story_id)))
    assert approved.returncode == 0, approved.stdout + approved.stderr
    assert len(invocations(planning)) == 3
    (record,) = planned_conferring_records(planning, story_id)
    assert planning_starter_in(record, tmp_path / "scratch") \
        == planning_starter_for(given(PLANNER), tmp_path / "scratch")
    assert RESUMER not in record.values()


# --------------------------------------------------------------------------
# Each approval carries the starter into the conferring record
# --------------------------------------------------------------------------


def as_an_earlier_l5_plan_wrote_it(worktree: Path) -> None:
    """Take the starter off the planning record, as an l5-plan before story-291
    wrote it. Both fields were there to take."""
    held = recorded(worktree)
    assert plan_approval.STARTED_BY in held and plan_approval.STARTED_BY_SOURCE in held
    for field in (plan_approval.STARTED_BY, plan_approval.STARTED_BY_SOURCE):
        del held[field]
    planning_record(worktree).write_text(json.dumps(held, indent=2) + "\n",
                                         encoding="utf-8")


def test_l5_run_s_approval_names_the_session_s_starter_and_nothing_of_one_for_an_older_record(
        tmp_path):
    """Sessions planned alike for one person, each left unapproved; the
    planning record of one is then taken back to the shape an earlier l5-plan
    wrote. l5-run, given another person, approves each. The first session's
    record named its starter as given, less the whitespace it was given with,
    and its conferring record names that starter rather than l5-run's; the
    older record's conferring record says nothing of a starter. Both mandates
    name git's identity."""
    records = {}
    for case in ("named", "older"):
        planning = a_target(tmp_path / case)
        story_id = next_reserved_id(planning)
        git_identity = requester.git_identity(planning.root)
        assert git_identity not in ("", PLANNER, RUNNER)
        rejected = plan_text(planning, planning_text(planning, story_id),
                             requester.OPTION, f"  {PLANNER} ",
                             reply=conftest.REJECTS)
        assert rejected.returncode != 0, rejected.stdout + rejected.stderr
        worktree = kept_worktree(rejected)
        assert plan_approval.read_planning_record(worktree).starter == given(PLANNER)
        if case == "older":
            as_an_earlier_l5_plan_wrote_it(worktree)
            assert plan_approval.read_planning_record(worktree).starter is None

        approved = run_l5_run(planning, story_id, conftest.APPROVES_AND_RUNS,
                              requester.OPTION, RUNNER)

        assert UNDEFINED_STAGE in approved.stderr, approved.stdout + approved.stderr
        (records[case],) = planned_conferring_records(planning, story_id)
        assert git_identity in records[case].values()
        committed = planning.planned_file(stories_relative(planning, story_id),
                                          story_id)
        assert git_identity in mandate_of(committed).values()

    scratch = tmp_path / "scratch"
    named = planning_starter_in(records["named"], scratch)
    assert named == planning_starter_for(given(PLANNER), scratch)
    assert RUNNER not in records["named"].values()
    assert planning_starter_in(records["older"], scratch) == {}


def test_approve_and_run_hands_the_run_the_identity_given_to_l5_plan_and_none_where_none_was(
        tmp_path):
    """Targets planned alike, approved and run at the end of planning, one
    given an identity a shell would mangle and one given none. The run
    launched for the first is started with the option and the identity as two
    arguments of their own after everything the second's is started with,
    which names no identity; the second's run therefore reads git for itself.
    Each conferring record, written at the end of planning, names the
    session's starter: the identity given, and git's where none was."""
    launched, records, identities, story_ids = {}, {}, {}, {}
    for case, options in (("given", (requester.OPTION, UNQUOTED)),
                          ("none-given", ())):
        harness = stubbed_harness(tmp_path / case / "harness")
        planning = a_target(tmp_path / case)
        story_ids[case] = story_id = next_reserved_id(planning)
        identities[case] = requester.git_identity(planning.root)

        status, printed = plan_on_a_terminal(
            harness, planning, *options, REQUEST, reply=RUNS,
            L5_STUB_WRITE=planning_text(planning, story_id))

        assert status == 0, printed
        script, *arguments = harness.launched()["argv"]
        assert Path(script) == harness.run_script
        launched[case] = arguments
        (records[case],) = planned_conferring_records(planning, story_id)

    assert story_ids["given"] == story_ids["none-given"]
    assert launched["given"] == [*launched["none-given"], requester.OPTION, UNQUOTED]
    assert requester.OPTION not in launched["none-given"]
    scratch = tmp_path / "scratch"
    assert planning_starter_in(records["given"], scratch) \
        == planning_starter_for(given(UNQUOTED), scratch)
    assert planning_starter_in(records["none-given"], scratch) == planning_starter_for(
        requester.Requester(identities["none-given"], requester.GIT), scratch)


# --------------------------------------------------------------------------
# An identity that cannot be recorded is refused before anything happens
# --------------------------------------------------------------------------


#: Where the option is written: ahead of request text, after a brief's key,
#: and on each side of --resume and the key it goes back to.
PLACES = {
    "ahead of request text": lambda option: (*option, REQUEST),
    "after a brief's key": lambda option: (BRIEF_KEY, *option),
    "ahead of --resume": lambda option: (*option, RESUME_OPTION, BRIEF_KEY),
    "after --resume and its key": lambda option: (RESUME_OPTION, BRIEF_KEY, *option),
}


class LookedAtTheTarget(Exception):
    """Raised where l5-plan first looks for the target: past every refusal of
    its arguments, and ahead of any fetch, reservation, worktree or session."""


@pytest.fixture
def l5_plan_script(monkeypatch):
    """l5-plan as a module, and what it reached past its reading of the
    arguments: the lookup of the target, which a fresh session makes before
    anything is fetched, reserved, created or invoked, and the return to a
    kept session, with the identity it was handed."""
    script = conftest.load_script("l5-plan", name="l5_plan_records_who_asked")
    reached: list[tuple[str, object]] = []

    def looked(*args, **kwargs):
        reached.append(("target", None))
        raise LookedAtTheTarget

    def went_back(argv, base, selected, brief_key, requested_by=None):
        reached.append(("resume", requested_by))
        return 0

    monkeypatch.setattr(harness_config, "find_target_root", looked)
    monkeypatch.setattr(script, "resume_session", went_back)

    def invoke(*arguments: str) -> BaseException:
        monkeypatch.setattr(sys, "argv", ["l5-plan", *arguments])
        with pytest.raises((SystemExit, LookedAtTheTarget)) as ended:
            script.main()
        return ended.value
    return invoke, reached


@pytest.mark.parametrize("place", sorted(PLACES))
@pytest.mark.parametrize("value", sorted(UNRECORDABLE))
def test_l5_plan_refuses_an_identity_it_cannot_record_before_it_looks_at_the_target_or_goes_back(
        l5_plan_script, capsys, value, place):
    """Refused with the problem the shared rule names, which names the option,
    and so not by the usage, which names every option too."""
    invoke, reached = l5_plan_script
    problem = requester.given_problem(UNRECORDABLE[value])
    assert requester.OPTION in problem

    ended = invoke(*PLACES[place]((requester.OPTION, UNRECORDABLE[value])))

    assert isinstance(ended, SystemExit) and ended.code not in (0, None), ended
    assert reached == []
    assert problem in capsys.readouterr().err


def test_l5_plan_goes_on_with_an_identity_it_can_record_wherever_it_is_written_and_never_refuses_leaving_it_off(
        l5_plan_script):
    """The control for the refusals: the same invocations with a value that
    can be recorded, and with none, go on — a fresh session to the lookup of
    the target, and --resume back to the session, handed what was given, or
    nothing where nothing was."""
    invoke, reached = l5_plan_script
    for place, written in PLACES.items():
        resuming = RESUME_OPTION in written(())
        for value in (f" {PLANNER} ", UNQUOTED, None):
            reached.clear()
            option = () if value is None else (requester.OPTION, value)
            invoke(*written(option))
            handed = [(name, None if got is None else got.strip())
                      for name, got in reached]
            if resuming:
                expected = None if value is None else value.strip()
                assert handed == [("resume", expected)], (place, reached)
            else:
                assert handed == [("target", None)], (place, reached)


# --------------------------------------------------------------------------
# No command printed for a person to type carries the identity
# --------------------------------------------------------------------------


def test_the_command_a_fetch_refusal_offers_for_planning_the_line_as_text_carries_no_identity(
        tmp_path, planning_harness):
    """A one-word request followed by an option, on a target whose brief
    cannot be fetched because it configures no command to fetch one, with
    --requested-by and another option written ahead of the word. The refusal
    offers the command that plans the whole line as text: it keeps the other
    option ahead of the quoted line, as typed, and carries neither the option
    naming the identity nor the identity, since whoever types it is the one
    asking. The presence of the kept option, in the command composed by the
    harness's own printed form, is the control: it shows the reading sees the
    options kept ahead of the word, so the absence of the identity is the
    refusal's doing rather than a command that kept nothing."""
    planning = build_planning(tmp_path, name="unconfigured")
    kept = (BASE_OPTION, ELSEWHERE)
    identity = (requester.OPTION, PLANNER)
    after = (WORKFLOW_OPTION, ADDING["name"])

    said = refusal_output(planning, planning_harness,
                          *identity, *kept, BRIEF_KEY, *after)

    script = plan_run_offer.plan_script(planning_harness)
    as_text = " ".join((BRIEF_KEY, *after))
    assert launching.printed_by_name(script.name, script, [*kept, as_text]) in said, said
    assert launching.printed_by_name(
        script.name, script, [*identity, *kept, as_text]) not in said, said
    assert requester.OPTION not in said, said
    assert PLANNER not in said, said
