"""story-231 validation: a waiting plan is found, offered and approved by the id
it carries.

A planning session reserves an id before it starts, and the planner is told to
write its plan under that id. When the plan is saved under another one and the
developer does not approve it at planning, the plan stays uncommitted in its
planning worktree, and running the story later is meant to show it again and
ask. Before this story that worked only when the two ids agreed: the run looked
in the one worktree derived from the id it was given, so neither id found the
plan, and the rejection named the reserved id, which was exactly the one that
could not find it.

What is validated here is the behaviour the story's acceptance criteria state:

  * running the id the plan carries, from a terminal, shows it and asks, and an
    approval places, stamps, checks, commits and pushes it on that id's story
    branch the way a plan carrying the reserved id is;
  * planning claims that id on the remote, records it in the planning record
    as the id the worktree holds, and only then gives back the reserved claim,
    all before anything is asked — so the approval later pushes onto a ref
    planning itself made;
  * the rejection names the command for the id the plan carries, and where a
    session wrote several plans, the command for the id they are offered under
    — the reserved id, where one of them carries it;
  * a plan is looked for only in worktrees planning created, never in the
    developer's checkout or any other tree;
  * a plan is offered only under the id its worktree holds, and one id waiting
    in more than one planning worktree is refused, each before anything is
    asked and with nothing changed;
  * where the claim cannot be made or recorded, the reserved claim and the
    worktree are kept, nothing is asked or stamped, and the developer is told
    the plan must carry the reserved id first;
  * with no remote, nothing is claimed or given back, and the plan is still
    offered under the id it carries.

How it is driven. The end-to-end cases run the real `scripts/l5-plan` and
`scripts/l5-run` against a throwaway target with a bare remote, through the
fixtures `tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py`
and `tests/test_plan_commit.py` own — `leave_unapproved`, `next_reserved_id`,
`run_l5_run`, `state_of` and the stub session — and stop each run at a stage
no shipped workflow defines, exactly as that module does. The cases about
which trees are looked in drive `plan_approval.find_waiting_plan` against
planning trees built the way l5-plan builds one, with the helper
`tests/test_the_status_lists_every_story_in_flight_wherever_its_work_lives.py`
owns.

Every absence asserted here sits beside the same reading reporting a presence:
"refused before asking" beside the same fixture put right, where the question
is asked; "the reserved id's command is not printed" beside the carried id's
command found by the same search; "nothing was claimed" beside the claim the
same search finds where there is a remote; "not found in the checkout" beside
the plan the same lookup finds in a planning worktree; "no rename advice" for
a plan beside its worktree's held-id plan beside the same declared advice
found for a plan in a worktree holding none.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import harness_config
import plan_approval
import plan_commit
import plan_mandate
import story_coordinator
import story_ids
import worktrees

from test_a_run_says_which_story_it_is import run_command_as_the_script_types_it
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    AT_PLANNING,
    AT_RUN_TIME,
    APPROVES,
    HARNESS_ROOT,
    REJECTS,
    RUN_QUESTION,
    UNDEFINED_STAGE,
    Unapproved,
    a_target,
    commits_between,
    leave_unapproved,
    mandate_of,
    next_reserved_id,
    planning_record,
    remote_revision,
    run,
    run_l5_run,
    state_of,
    stories_relative,
)
from test_plan_commit import (
    L5_PLAN,
    PLANNED_WORKFLOW,
    artifact,
    conferring_paths,
    kept_worktree,
    make_planning,
    remote_refs,
    writes,
)
from test_planning_declares_how_hard_it_thinks import session_id_of
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    a_planning_tree,
    plan_of,
)

#: The question planning asks, composed by the module that composes it.
PLANNING_QUESTION = plan_approval.question(AT_PLANNING)

#: The id a session writes its plan under in place of the one it reserved, and
#: a further id a plan is renamed to. Neither is an id a fresh target reserves
#: first, which `reserved_beside` below confirms rather than assumes.
CARRIED = "story-950"
OTHER = "story-960"


def reserved_beside(planning, carried: str = CARRIED) -> str:
    """The id the next session in `planning` will reserve, checked to differ
    from the one it is about to write, so a case about a disagreement cannot
    quietly become one about an agreement."""
    reserved = next_reserved_id(planning)
    assert reserved != carried, (reserved, carried)
    return reserved


def branch_ref(planning, story_id: str) -> str:
    return f"refs/heads/{planning.planned_branch(story_id)}"


def command_for(planning, story_id: str) -> str:
    """The command that runs `story_id`, typed as l5-plan types it from the
    directory it was run in."""
    return run_command_as_the_script_types_it(story_id, planning.root)


def sentence_for(planning, story_id: str, base: str | None = None) -> str:
    """The sentence naming the command that offers a plan, composed by the one
    function that composes it, from the directory l5-plan was run in."""
    import os

    previous = os.getcwd()
    os.chdir(planning.root)
    try:
        return plan_approval.offer_sentence(HARNESS_ROOT, story_id, base)
    finally:
        os.chdir(previous)


def renamed(unapproved: Unapproved, story_id: str) -> Unapproved:
    """The same waiting plan, moved in its worktree to carry `story_id`: the
    file named for it and the id inside it changed with it."""
    target = unapproved.worktree / stories_relative(unapproved.planning, story_id)
    text = unapproved.path.read_text(encoding="utf-8").replace(
        unapproved.story_id, story_id)
    unapproved.path.unlink()
    target.write_text(text, encoding="utf-8")
    return Unapproved(unapproved.planning, story_id, unapproved.worktree,
                      stories_relative(unapproved.planning, story_id), text,
                      unapproved.planned)


# --------------------------------------------------------------------------
# Found by the id it carries, and approved there
# --------------------------------------------------------------------------


def test_a_plan_carrying_another_id_is_asked_about_and_lands_on_that_id_s_branch(
        tmp_path: Path):
    """The plan carries an id other than the one its session reserved. Running
    the reserved id finds nothing to ask about; running the id the plan carries
    shows it, asks, and on approve and run places it on that id's branch at the base, stamped
    and checked, with the conferring record beneath it, pushed onto the claim
    planning made — and the run starts there."""
    planning = a_target(tmp_path)
    reserved = reserved_beside(planning)
    unapproved = leave_unapproved(tmp_path, carrying=CARRIED, planning=planning)
    base = planning.head()
    claim = branch_ref(planning, CARRIED)
    before = remote_refs(planning.remote)
    assert before[claim] == base
    assert branch_ref(planning, reserved) not in before

    # The reserved id has no plan carrying it, so it asks nothing and leaves
    # the plan where it is: what is absent here is present in the same reading
    # a few lines below.
    untouched = state_of(unapproved)
    by_reserved = run_l5_run(planning, reserved, REJECTS)
    assert RUN_QUESTION not in by_reserved.stdout, by_reserved.stdout
    assert state_of(unapproved) == untouched

    result = run(unapproved, APPROVES)

    assert result.stdout.count(RUN_QUESTION) == 1, result.stdout + result.stderr
    assert f"{AT_RUN_TIME}: {CARRIED}" in result.stdout[:result.stdout.index(RUN_QUESTION)]
    after = remote_refs(planning.remote)
    tip = after[claim]
    # Pushed onto the claim: the remote gained no ref, and the claim moved from
    # the base to the plan, which stands on the base with its record beneath.
    assert set(after) == set(before)
    assert tip != base
    assert remote_revision(planning, f"{tip}~2") == base
    commits = commits_between(planning.remote, base, tip)
    assert [paths for _, paths in commits] == [
        [unapproved.relative], conferring_paths(planning, CARRIED)]
    assert commits[0][0] == plan_commit.commit_subject([unapproved.path], HARNESS_ROOT)
    committed = subprocess.run(
        ["git", "-C", str(planning.remote), "show", f"{tip}:{unapproved.relative}"],
        capture_output=True, text=True, check=True).stdout
    assert committed.startswith(unapproved.text)
    assert mandate_of(committed)["recorded_by"] == AT_RUN_TIME
    # The worktree stands on the carried id's branch, clean, and the run
    # started there.
    assert unapproved.worktree_git("symbolic-ref", "-q", "HEAD").stdout.strip() == claim
    assert unapproved.worktree_git("status", "--porcelain", "-uall").stdout == ""
    assert UNDEFINED_STAGE in result.stderr, result.stderr


def test_planning_claims_the_carried_id_records_it_and_gives_back_the_reserved_before_asking(
        tmp_path: Path):
    """In that order, and all before the approval question. The control is a
    session in a target built the same way whose plan carries the id it
    reserved: it claims nothing, gives nothing back and records no claim, and
    its reservation is what stays on the remote."""
    planning = a_target(tmp_path / "carrying")
    reserved = reserved_beside(planning)
    unapproved = leave_unapproved(tmp_path, carrying=CARRIED, planning=planning)
    printed = unapproved.planned.stdout

    refs = remote_refs(planning.remote)
    assert refs[branch_ref(planning, CARRIED)] == planning.head()
    assert branch_ref(planning, reserved) not in refs
    record = json.loads(planning_record(unapproved.worktree).read_text(encoding="utf-8"))
    assert record[plan_approval.CLAIMED_ID] == CARRIED
    assert record["workflow"] == PLANNED_WORKFLOW
    assert plan_approval.read_planning_record(unapproved.worktree).claimed_id == CARRIED
    # The rewrite keeps the session the interview was started under, so the
    # session is still the one the record names.
    assert record[plan_approval.SESSION_ID] == session_id_of(planning.session())

    claimed = printed.index(f"claimed {CARRIED}")
    recorded = printed.index(f"names {CARRIED} as the id this worktree holds")
    released = printed.index(f"released the claim on {reserved}")
    asked = printed.index(PLANNING_QUESTION)
    assert claimed < recorded < released < asked, printed

    agreeing = leave_unapproved(tmp_path / "agreeing")
    said = agreeing.planned.stdout
    assert PLANNING_QUESTION in said
    assert "released the claim" not in said
    assert f"claimed {agreeing.story_id}" not in said
    assert plan_approval.read_planning_record(agreeing.worktree).claimed_id == ""
    assert remote_refs(agreeing.planning.remote)[
        branch_ref(agreeing.planning, agreeing.story_id)] == agreeing.planning.head()


def test_the_rejection_names_the_command_for_the_id_the_plan_carries_and_it_asks(
        tmp_path: Path):
    """The line is the shared sentence for the carried id; the reserved id's
    command is printed nowhere; and that command, run from a terminal, asks."""
    planning = a_target(tmp_path)
    reserved = reserved_beside(planning)
    unapproved = leave_unapproved(tmp_path, carrying=CARRIED, planning=planning)
    printed = unapproved.planned.stdout

    assert f"l5-plan: {sentence_for(planning, CARRIED)}" in printed.splitlines()
    assert command_for(planning, CARRIED) in printed
    assert command_for(planning, reserved) not in printed

    later = run(unapproved, REJECTS)
    assert later.stdout.count(RUN_QUESTION) == 1, later.stdout + later.stderr


def test_a_session_writing_several_plans_names_the_reserved_id_where_one_carries_it(
        tmp_path: Path):
    """A session writes two plans, one under the id it reserved and one under
    an id that sorts before it. The worktree holds the reserved id, so running
    that id is what offers the plans: the rejection names its command, and that
    command, run from a terminal, asks. The first plan's id — the one the
    session would branch as — is the control: its command is printed nowhere,
    and running it from a terminal refuses rather than asks.

    That refusal names the first plan, the worktree and the reserved id, and
    sends the developer to the reserved id's command. It does not advise
    renaming the plan to the reserved id: that id's plan is already in the
    worktree, so a rename would overwrite it, and running the reserved id
    offers both as they are."""
    planning = a_target(tmp_path)
    reserved = next_reserved_id(planning)
    first = f"story-{int(reserved.rsplit('-', 1)[1]) - 1:03d}"
    assert sorted([reserved, first]) == [first, reserved], (first, reserved)
    planned = conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
         "a story request"],
        reply=REJECTS,
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes(
            (stories_relative(planning, first), artifact(first)),
            (stories_relative(planning, reserved), artifact(reserved)))),
        capture_output=True, text=True, encoding="utf-8")
    assert planned.returncode == 1, planned.stdout + planned.stderr
    printed = planned.stdout
    worktree = kept_worktree(planned)
    # Nothing was claimed in the reserved id's place: one artifact carries it.
    assert "released the claim" not in printed, printed
    assert branch_ref(planning, first) not in remote_refs(planning.remote)

    assert f"l5-plan: {sentence_for(planning, reserved)}" in printed.splitlines()
    assert command_for(planning, reserved) in printed
    assert command_for(planning, first) not in printed

    later = run_l5_run(planning, reserved, REJECTS)
    assert later.stdout.count(RUN_QUESTION) == 1, later.stdout + later.stderr

    by_first = run_l5_run(planning, first, REJECTS)
    assert RUN_QUESTION not in by_first.stdout, by_first.stdout
    assert by_first.returncode != 0, by_first.stdout + by_first.stderr
    refusal = by_first.stderr
    assert str(worktree / stories_relative(planning, first)) in refusal, refusal
    assert str(worktree) in refusal, refusal
    # The reserved id is named in its own right, and not only inside the
    # worktree's path, the reserved plan's path or the command, each of which
    # carries it too.
    held_plan = worktree / stories_relative(planning, reserved)
    stripped = refusal
    for carrying_it in (str(held_plan), str(worktree), command_for(planning, reserved)):
        stripped = stripped.replace(carrying_it, "")
    assert reserved in stripped, refusal
    assert command_for(planning, reserved) in refusal, refusal
    # Not the rename advice. Its control is the refusal of a plan in a worktree
    # holding no plan under its held id, in
    # test_a_plan_carrying_an_id_its_worktree_does_not_hold_is_refused_before_asking,
    # where the same constant is found.
    assert plan_approval.RENAME_ADVICE not in refusal, refusal


# --------------------------------------------------------------------------
# Only planning's worktrees are looked in
# --------------------------------------------------------------------------


def test_a_plan_is_looked_for_only_in_worktrees_planning_created(tmp_path: Path):
    """An uncommitted artifact for the id in the developer's own checkout, and
    another in a worktree planning did not create, are not offered: the lookup
    finds nothing and a run from a terminal asks nothing, leaving both where
    they were. The control is the same target once a planning session has left
    a plan carrying that id, which the same lookup finds — in its planning
    worktree — and the same run asks about."""
    planning = a_target(tmp_path)
    config = harness_config.load_config(planning.root)
    relative = stories_relative(planning, CARRIED)
    text = artifact(CARRIED)
    in_checkout = planning.root / relative
    in_checkout.write_text(text, encoding="utf-8")
    elsewhere = planning.root.parent / f"not-planning-{CARRIED}"
    made = worktrees.add_detached(planning.root, elsewhere, planning.head())
    assert not made.problems, made.problems
    (elsewhere / relative).parent.mkdir(parents=True, exist_ok=True)
    (elsewhere / relative).write_text(text, encoding="utf-8")
    checkout_status = planning.status()
    assert relative in checkout_status

    assert plan_approval.find_waiting_plan(planning.root, config, CARRIED) is None
    refused = run_l5_run(planning, CARRIED, REJECTS)
    assert RUN_QUESTION not in refused.stdout, refused.stdout
    assert planning.status() == checkout_status
    assert in_checkout.read_text(encoding="utf-8") == text
    assert (elsewhere / relative).read_text(encoding="utf-8") == text

    unapproved = leave_unapproved(tmp_path, carrying=CARRIED, planning=planning)
    found = plan_approval.find_waiting_plan(planning.root, config, CARRIED)
    assert found is not None
    assert found.worktree.resolve() == unapproved.worktree.resolve()
    assert found.refused == ()
    # Since story-262 where the plan is is the full view's to say, so the plan
    # is read in full before it is rejected, and the menu is asked again after.
    asked = run(unapproved, conftest.READS + REJECTS)
    assert asked.stdout.count(RUN_QUESTION) == 2, asked.stdout + asked.stderr
    viewed = asked.stdout[asked.stdout.index(RUN_QUESTION):asked.stdout.rindex(RUN_QUESTION)]
    assert str(unapproved.path) in viewed or unapproved.relative in viewed


# --------------------------------------------------------------------------
# Offered only under the id its worktree holds
# --------------------------------------------------------------------------


HELD = {
    "the id planning claimed in the reserved one's place": CARRIED,
    "the id planning reserved for it": None,
}


@pytest.mark.parametrize("held_by", sorted(HELD))
def test_a_plan_carrying_an_id_its_worktree_does_not_hold_is_refused_before_asking(
        tmp_path: Path, held_by: str):
    """A plan moved in its worktree to carry a third id is refused when that id
    is run: before anything is asked, naming the plan, the worktree and the id
    the plan must carry, advising the rename, and changing nothing. Moved back,
    the same run of the held id asks."""
    unapproved = leave_unapproved(tmp_path, carrying=HELD[held_by])
    held = unapproved.story_id
    moved = renamed(unapproved, OTHER)
    before = state_of(moved)

    result = run(moved, REJECTS)

    assert result.returncode != 0
    assert RUN_QUESTION not in result.stdout, result.stdout
    assert UNDEFINED_STAGE not in result.stderr
    assert str(moved.path) in result.stderr, result.stderr
    assert str(moved.worktree) in result.stderr, result.stderr
    # The id the plan must carry is named in its own right, and not only as
    # the last part of the worktree's path, which can be the same id.
    assert held in result.stderr.replace(str(moved.worktree), ""), result.stderr
    # The advice is to rename the plan and run the held id, whose command is
    # the one that asks below — not the id run here, which can only refuse.
    # This worktree holds no plan under its held id, so the rename advice is
    # given: this is the control for its absence from the refusal of a plan
    # sitting beside its worktree's held-id plan, in
    # test_a_session_writing_several_plans_names_the_reserved_id_where_one_carries_it.
    planning = moved.planning
    assert plan_approval.RENAME_ADVICE in result.stderr, result.stderr
    assert command_for(planning, held) in result.stderr, result.stderr
    assert command_for(planning, OTHER) not in result.stderr, result.stderr
    assert state_of(moved) == before

    back = renamed(moved, held)
    asked = run(back, REJECTS)
    assert asked.stdout.count(RUN_QUESTION) == 1, asked.stdout + asked.stderr


def test_one_id_waiting_in_two_planning_worktrees_is_refused_naming_each(
        tmp_path: Path):
    """A second session writes the id the first one's plan already carries, so
    two planning worktrees hold a plan for it. Running that id refuses before
    asking, naming both worktrees, and changes nothing in either. With the
    second plan gone, the same run asks."""
    first = leave_unapproved(tmp_path, carrying=CARRIED)
    second = leave_unapproved(tmp_path, carrying=CARRIED, planning=first.planning)
    assert first.worktree != second.worktree
    before = (state_of(first), state_of(second))

    result = run(first, REJECTS)

    assert result.returncode != 0
    assert RUN_QUESTION not in result.stdout, result.stdout
    assert UNDEFINED_STAGE not in result.stderr
    assert str(first.worktree) in result.stderr, result.stderr
    assert str(second.worktree) in result.stderr, result.stderr
    # The advice for copies is to move or remove them and run this id again.
    assert command_for(first.planning, CARRIED) in result.stderr, result.stderr
    assert (state_of(first), state_of(second)) == before

    second.path.unlink()
    asked = run(first, REJECTS)
    assert asked.stdout.count(RUN_QUESTION) == 1, asked.stdout + asked.stderr


# --------------------------------------------------------------------------
# A claim that cannot be made or recorded
# --------------------------------------------------------------------------


def test_a_claim_another_session_holds_keeps_the_reservation_and_asks_nothing(
        tmp_path: Path):
    """The second session's plan carries an id the first session's worktree
    already holds, so its claim is refused. It keeps its own reservation and
    its worktree, asks nothing, stamps and commits nothing, and says the plan
    must carry the id it reserved, naming the command that offers it under
    that id. The control is the first session in the same target, whose claim
    was made and whose reservation was given back."""
    first = leave_unapproved(tmp_path, carrying=CARRIED)
    planning = first.planning
    holding = remote_refs(planning.remote)[branch_ref(planning, CARRIED)]
    reserved = reserved_beside(planning)
    second = leave_unapproved(tmp_path, carrying=CARRIED, planning=planning)
    printed = second.planned.stdout

    refs = remote_refs(planning.remote)
    assert refs[branch_ref(planning, reserved)] == planning.head()
    assert refs[branch_ref(planning, CARRIED)] == holding
    assert PLANNING_QUESTION not in printed
    assert not plan_mandate.carries_a_mandate(second.path.read_text(encoding="utf-8"))
    assert second.worktree_git("rev-parse", "HEAD").stdout.strip() == planning.head()
    assert f"?? {second.relative}" in second.worktree_git(
        "status", "--porcelain", "-uall").stdout
    assert plan_approval.read_planning_record(second.worktree).claimed_id == ""
    assert reserved in printed and command_for(planning, reserved) in printed
    assert command_for(planning, CARRIED) not in printed

    # The control: the first session's claim was made, its reservation given
    # back, and the question asked.
    assert PLANNING_QUESTION in first.planned.stdout
    assert plan_approval.read_planning_record(first.worktree).claimed_id == CARRIED


def a_planning_tree_reserved_on_a_remote(tmp_path: Path):
    """A target with a remote, a reservation claimed on it, and the planning
    tree that reservation's session works in, as l5-plan leaves them before
    the session ends."""
    planning = a_target(tmp_path)
    config = harness_config.load_config(planning.root)
    reserved = reserved_beside(planning)
    made, detail = story_ids.claim(planning.root, "origin",
                                   planning.planned_branch(reserved), "main")
    assert made, detail
    tree = a_planning_tree(planning.root, reserved)
    return planning, config, reserved, tree


def hold(planning, config, reserved: str, tree: Path) -> bool:
    return plan_approval.hold_carried_id(
        "l5-plan", planning.root, tree, config, "origin", reserved, CARRIED,
        PLANNED_WORKFLOW, None)


def test_a_claim_that_cannot_be_recorded_is_given_back_and_the_reservation_kept(
        tmp_path: Path, capsys):
    """The record's path is a directory, so the claim made on the carried id
    cannot be recorded: that claim is given back, the reservation stays, and
    the worktree is not said to hold the carried id. The control is the same
    tree with a record that can be written, where the carried id is claimed
    and recorded and the reservation is what is given back."""
    planning, config, reserved, tree = a_planning_tree_reserved_on_a_remote(
        tmp_path / "unrecordable")
    record = planning_record(tree)
    record.unlink()
    record.mkdir()

    assert hold(planning, config, reserved, tree) is False
    refs = remote_refs(planning.remote)
    assert branch_ref(planning, reserved) in refs
    assert branch_ref(planning, CARRIED) not in refs
    assert CARRIED in capsys.readouterr().out

    control, control_config, control_reserved, control_tree = \
        a_planning_tree_reserved_on_a_remote(tmp_path / "recordable")
    assert hold(control, control_config, control_reserved, control_tree) is True
    refs = remote_refs(control.remote)
    assert branch_ref(control, CARRIED) in refs
    assert branch_ref(control, control_reserved) not in refs
    assert plan_approval.read_planning_record(control_tree).claimed_id == CARRIED


# --------------------------------------------------------------------------
# No remote
# --------------------------------------------------------------------------


def test_with_no_remote_nothing_is_claimed_and_the_plan_is_offered_under_its_id(
        tmp_path: Path):
    """A target with no remote: planning claims and gives back nothing, still
    records the carried id as the one the worktree holds, and running that id
    from a terminal asks. The control for "nothing claimed or given back" is a
    session in a target with a remote, where the same search finds both."""
    planning = make_planning(tmp_path / "remoteless")
    assert planning.git("remote").stdout.strip() == ""
    reserved = reserved_beside(planning)
    relative = stories_relative(planning, CARRIED)
    planned = conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
         "a story request"],
        reply=REJECTS,
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes((relative, artifact(CARRIED)))),
        capture_output=True, text=True, encoding="utf-8")
    assert planned.returncode == 1, planned.stdout + planned.stderr
    worktree = kept_worktree(planned)

    assert f"claimed {CARRIED}" not in planned.stdout
    assert f"released the claim on {reserved}" not in planned.stdout
    assert plan_approval.read_planning_record(worktree).claimed_id == CARRIED
    assert PLANNING_QUESTION in planned.stdout

    asked = run_l5_run(planning, CARRIED, REJECTS)
    assert asked.stdout.count(RUN_QUESTION) == 1, asked.stdout + asked.stderr
    assert str(worktree) in asked.stdout[asked.stdout.index(RUN_QUESTION):]

    with_remote = a_target(tmp_path / "with-remote")
    control = leave_unapproved(tmp_path, carrying=CARRIED, planning=with_remote)
    assert f"claimed {CARRIED}" in control.planned.stdout
    assert "released the claim on " in control.planned.stdout


# --------------------------------------------------------------------------
# Only planning claims a carried id
# --------------------------------------------------------------------------


#: The ways an id is claimed: through ``story_ids._claim``, which a
#: reservation and planning's carried claim both make their claim through;
#: through the public ``story_ids.claim`` that wraps it; and through the
#: helper planning claims a carried id through.
CLAIMING_CALLS = ("story_ids.claim(", "story_ids._claim(", "hold_carried_id(")


def claims_made_in(source: str) -> list[str]:
    """Each way of claiming an id the run-time approval's own body calls."""
    run_time = conftest.function_source(source, "approve_waiting_plan")
    return [call for call in CLAIMING_CALLS if call in run_time]


def test_the_run_time_approval_claims_no_id():
    """It pushes onto the claim planning made; claiming is planning's alone."""
    source = (HARNESS_ROOT / "orchestration" / "plan_approval.py").read_text(
        encoding="utf-8")
    assert claims_made_in(source) == []


def test_the_claim_scan_reports_a_run_time_approval_that_claims():
    """The control: the same body with a claim planted at its top is reported."""
    source = (HARNESS_ROOT / "orchestration" / "plan_approval.py").read_text(
        encoding="utf-8")
    body = conftest.function_source(source, "approve_waiting_plan")
    opening = body.index('    """', body.index("def approve_waiting_plan"))
    planted = source.replace(
        body, body[:opening]
        + "    story_ids.claim(invoked_root, '', '', '')\n" + body[opening:])
    assert planted != source
    assert claims_made_in(planted) == ["story_ids.claim("]


def test_the_claim_scan_reports_a_run_time_approval_that_claims_through_the_private_claim():
    """The control for the spelling plan_approval itself claims a carried id
    with: the same body with ``story_ids._claim`` planted at its top is
    reported, so the scan cannot go blind to the claim this module makes."""
    source = (HARNESS_ROOT / "orchestration" / "plan_approval.py").read_text(
        encoding="utf-8")
    body = conftest.function_source(source, "approve_waiting_plan")
    opening = body.index('    """', body.index("def approve_waiting_plan"))
    planted = source.replace(
        body, body[:opening]
        + "    story_ids._claim(invoked_root, '', '', '')\n" + body[opening:])
    assert planted != source
    assert claims_made_in(planted) == ["story_ids._claim("]


# --------------------------------------------------------------------------
# What the lookup reads, against trees built here
# --------------------------------------------------------------------------


def test_the_lookup_offers_a_plan_under_the_id_its_record_claims_and_refuses_others(
        tmp_path: Path):
    """Against planning trees built the way l5-plan builds one. A tree whose
    record claims the carried id offers a plan carrying it; the same tree's
    plan renamed to the reserved id is refused, naming the claimed id; and a
    tree whose record claims nothing offers only a plan carrying the id its
    path names."""
    planning = a_target(tmp_path)
    config = harness_config.load_config(planning.root)
    reserved = reserved_beside(planning)
    tree = a_planning_tree(planning.root, reserved)
    assert plan_approval.write_planning_record(
        tree, PLANNED_WORKFLOW, None, claimed_id=CARRIED) == ""
    plan = plan_of(tree, CARRIED)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(artifact(CARRIED), encoding="utf-8")

    offered = plan_approval.find_waiting_plan(planning.root, config, CARRIED)
    assert offered is not None and offered.refused == ()
    assert offered.worktree.resolve() == tree.resolve()

    plan.rename(plan_of(tree, reserved))
    refused = plan_approval.find_waiting_plan(planning.root, config, reserved)
    assert refused is not None and refused.refused
    assert any(CARRIED in entry for entry in refused.refused), refused.refused

    assert plan_approval.write_planning_record(tree, PLANNED_WORKFLOW, None) == ""
    by_path = plan_approval.find_waiting_plan(planning.root, config, reserved)
    assert by_path is not None and by_path.refused == ()
