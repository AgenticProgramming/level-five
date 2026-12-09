"""A published plan's push address is the address of the remote its push went to.

Since story-307 a plan too long for its item is published shortened, linking
to the committed plan at the revision its push landed at, in the repository
the document question's push address names. So that address has to be where
the approval's push went. Both approval places push to the remote they
resolved in the developer's own checkout: `l5-plan` before its planning
worktree exists, and `l5-run`'s run-time approval in the checkout it was
invoked in. The publish, though, runs in the planning worktree, where the story
branch tracks nothing, so resolving the remote again there falls back to the
repository's list of remotes and the name that list prefers. In a checkout
whose base tracks some other remote — a fork whose main tracks its upstream,
with an `origin` beside it — that second answer names a repository the push
never reached, at a revision it does not hold.

Each case here builds that checkout. The base tracks the remote the planning
fixtures made, which is where the push goes, and a second remote named
`origin` stands beside it holding the base. Each case first shows that a
resolution for the story branch, which tracks nothing, answers another remote
than the one pushed to, at a different address, so the case is one where the
two answers differ rather than one where any answer would do. It then shows
that the push reached the tracked remote, and holds the document question's
push address to that remote's address as git itself names it. An address
resolved again in the publishing tree would be the other remote's, and fails
that assertion.

`own_brief.complete` is not a case here. It publishes from the tree its push
was made from, standing on the branch that push sent, so a resolution there
answers the remote the push used and the two cannot be made to differ.
"""

from __future__ import annotations

from pathlib import Path

import conftest
import git_remote
from test_a_planned_story_is_published_onto_its_item import (
    a_publishing_target,
    one_publish,
    plan_session,
    publishes_asked,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    brief_planned_and_unapproved,
    run_l5_run,
)
from test_plan_commit import Planning
from test_plan_from_a_brief import KEY
from test_workflow_proposal import (
    PLANNED_ID,
    planning_harness,  # noqa: F401 - the fixture, used by name
)

#: The name the second remote is given: the conventional name a fork's own
#: repository carries beside the upstream its base tracks. Nothing here
#: assumes which remote a resolution prefers: each case asserts that a
#: resolution for a branch tracking nothing answers another remote than the
#: one pushed to, at another address, so a case where the two agree fails
#: there, saying it no longer differs, rather than passing either way.
BESIDE = "origin"


def the_base(planning: Planning) -> str:
    read = planning.git("rev-parse", "--abbrev-ref", "HEAD")
    assert read.returncode == 0 and read.stdout.strip(), read.stderr
    return read.stdout.strip()


def tracked_by_the_base(planning: Planning) -> str:
    """The remote the developer's checkout tracks, read from git's own record
    of the base branch: the remote both approval places push to."""
    read = planning.git("config", f"branch.{the_base(planning)}.remote")
    assert read.returncode == 0 and read.stdout.strip(), read
    return read.stdout.strip()


def push_address_of(planning: Planning, remote: str) -> str:
    """Where a push to `remote` lands, as git names it."""
    read = planning.git("remote", "get-url", "--push", remote)
    assert read.returncode == 0, read.stderr
    return read.stdout.strip()


def a_remote_beside(planning: Planning, tmp_path: Path) -> None:
    """A second remote under the preferred name, holding the base, which the
    base does not track: what a fork's `origin` is beside the upstream its
    main tracks."""
    bare = tmp_path / "beside.git"
    made = planning.git("init", "-q", "--bare", str(bare))
    assert made.returncode == 0, made.stderr
    added = planning.git("remote", "add", BESIDE, str(bare))
    assert added.returncode == 0, added.stderr
    # Pushed without setting an upstream, so the base goes on tracking the
    # remote it tracked.
    pushed = planning.git("push", "-q", BESIDE, the_base(planning))
    assert pushed.returncode == 0, pushed.stderr


def where_the_push_landed(asked: dict, branch: str) -> str:
    """The revision the tracked remote held for `branch` when the publish was
    asked, as the recording command listed that remote."""
    landed = [line.split("\t")[0] for line in asked["refs"].splitlines()
              if line.endswith(f"\trefs/heads/{branch}")]
    assert landed, asked["refs"]
    return landed[0]


def differs_from_the_push(planning: Planning, resolved_again: str,
                          pushed_to: str) -> None:
    """The precondition each case rests on: resolving again names another
    remote than the one pushed to, at another address, each read from git."""
    assert resolved_again and resolved_again != pushed_to, (resolved_again, pushed_to)
    assert push_address_of(planning, resolved_again) \
        != push_address_of(planning, pushed_to)


def test_a_plan_approved_at_planning_names_the_remote_l5_plan_pushed_to(
        tmp_path, planning_harness):
    session = a_publishing_target(tmp_path, "tracked")
    planning = session.planning
    a_remote_beside(planning, tmp_path)
    pushed_to = tracked_by_the_base(planning)

    status, output = plan_session(session, planning_harness, "--brief", KEY)
    assert status == 0, output

    branch = planning.planned_branch(PLANNED_ID)
    # The story branch the publish stood on tracked nothing — l5-plan cuts it
    # in a detached worktree — so a resolution for that branch is the one a
    # second resolution in the publishing tree made.
    differs_from_the_push(planning, git_remote.resolve(planning.root, branch),
                          pushed_to)
    asked = one_publish(session.questions)
    question = asked["document"]
    assert question["revision"] == where_the_push_landed(asked, branch)
    assert question["push_address"] == push_address_of(planning, pushed_to)


def test_a_plan_approved_at_run_time_names_the_remote_l5_run_pushed_to(
        tmp_path, planning_harness):
    session, story_id, worktree = brief_planned_and_unapproved(
        tmp_path, planning_harness)
    planning = session.planning
    a_remote_beside(planning, tmp_path)
    pushed_to = tracked_by_the_base(planning)

    result = run_l5_run(planning, story_id,
                        conftest.READS + conftest.APPROVES_AND_RUNS,
                        script=planning_harness / "scripts" / "l5-run")

    said = result.stdout + result.stderr
    published = publishes_asked(session.questions)
    assert len(published) == 1, said
    # The publishing tree is still standing, on the story branch the approval
    # placed the plan on, so the second resolution is asked of it as it was.
    differs_from_the_push(planning, git_remote.resolve(worktree), pushed_to)
    (asked,) = published
    question = asked["document"]
    branch = planning.planned_branch(story_id)
    assert question["revision"] == where_the_push_landed(asked, branch), said
    assert question["push_address"] == push_address_of(planning, pushed_to), said
