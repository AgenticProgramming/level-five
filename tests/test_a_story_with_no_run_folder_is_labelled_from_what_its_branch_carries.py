"""Independent validation for story-236: l5-status labels a story whose run
folder it cannot find by one rule, read off what the story's branch carries,
whether or not some folder has the branch checked out.

The listing used to guess how far such a story got, and the guess changed with
where the branch was: a finished branch read "approved, not yet run" once a
reviewer checked it out, and a branch whose run stopped or paused read
"approved, not yet run" wherever it was. The cases below build each kind of
branch and ask the listing about it from every place a branch can be — a local
branch no tree stands on, a branch known only as a remote-tracking ref, the
tree a run works in, a reviewer's checkout and the developer's own checkout —
and hold every place to one answer: finished where the branch carries the
story's completion commit; otherwise stopped or paused, by whether the newest
of the story's escalation and pause commits on the branch is an escalation or
a pause; otherwise approved where the branch carries the story's plan
committed; otherwise no plan on its branch. Each such row is aged from the
branch's tip commit, and a run folder, wherever one is found, still comes
first.

Each commit a branch carries is composed by the coordinator's own composers —
`completion_commit_message`, `escalation_commit_message` and
`pause_commit_message` — so this module spells no subject pattern of its own,
and a committed plan sits in the configured stories directory. Repositories,
trees and runs are built with the status module's helpers, which build through
`conftest`; the labels are read off `run_status`, and every branch name and
directory off the target's configuration.

The listing as it stood before this story fails every case asked of a
finished, stopped, paused or plan-less branch with a tree on it, and every
case asked of a stopped, paused or plan-less branch with none. No absence is asserted here:
each case asserts the one label its branch carries, and the labels are shown
to be distinct, so a case cannot pass on a label that merely shares a string
with the one it names.
"""
from pathlib import Path

import pytest

import conftest

import run_status
import story_coordinator
import worktrees

from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    NOW, REASON, RECORDED_STATUS, a_plan_in, a_run, base_of, branch_of,
    config_of, dated, git, message_for, only_on_the_remote, record_state,
    repository, runs_of, the_tree_of)
from test_the_status_says_how_long_each_story_has_been_where_it_is import (
    DAY, HOUR, rows_of)

#: The story whose branch each case builds, another story whose commits it may
#: carry, and a story whose run's tree holds a run folder that is not its own.
STORY = "story-201"
ANOTHER = "story-202"
HOLDER = "story-203"

#: Where a reviewer's checkout is added: beside the repository, and not where
#: planning derives a tree for any branch.
ELSEWHERE = "elsewhere"


# --------------------------------------------------------------------------
# What a branch carries
# --------------------------------------------------------------------------


def commit_work(root: Path, message: str, when: float | None) -> None:
    """One commit on the branch `root` stands on, adding a file of its own."""
    count = git(root, "rev-list", "--count", "HEAD").strip()
    work = root / f"work-{count}.txt"
    work.write_text(f"the work of commit {count}\n", encoding="utf-8")
    git(root, "add", "--", work.name)
    git(root, "commit", "-q", "-m", message, env=dated(when))


def its_completion(root: Path, story_id: str, when: float | None) -> None:
    """The story's completion commit, as a finished run makes it."""
    commit_work(root, message_for(root, story_id, finished=True), when)


def its_escalation(root: Path, story_id: str, when: float | None) -> None:
    """The story's escalation commit, as a stopped run makes it."""
    commit_work(root, message_for(root, story_id, finished=False), when)


def its_pause(root: Path, story_id: str, when: float | None) -> None:
    """The story's pause commit, as a run paused for capacity makes it."""
    state = story_coordinator.RunState(story_id=story_id,
                                       branch=branch_of(root, story_id))
    commit_work(root, story_coordinator.pause_commit_message(state, REASON), when)


def its_plan(root: Path, story_id: str, when: float | None) -> None:
    """The story's plan committed in the configured stories directory, as an
    approval leaves it."""
    plan = a_plan_in(root, story_id)
    git(root, "add", "--", str(plan.relative_to(root)))
    git(root, "commit", "-q", "-m", f"Plan {story_id}", env=dated(when))


def an_ordinary_commit(root: Path, story_id: str, when: float | None) -> None:
    """A commit of no kind the branch rule reads."""
    commit_work(root, "an ordinary commit on the branch", when)


def another_story_s_escalation(root: Path, story_id: str, when: float | None) -> None:
    its_escalation(root, ANOTHER, when)


def another_story_s_pause(root: Path, story_id: str, when: float | None) -> None:
    its_pause(root, ANOTHER, when)


def a_branch_carrying(root: Path, story_id: str, commits, *,
                      when: list[float] | None = None) -> str:
    """The story's branch, cut from the base and carrying `commits` in order,
    oldest first, each dated by `when` where it is given. No tree is left on
    the branch: the primary checkout goes back to the base."""
    branch = branch_of(root, story_id)
    base = base_of(root)
    git(root, "checkout", "-q", "-b", branch, base)
    for index, commit in enumerate(commits):
        commit(root, story_id, None if when is None else when[index])
    git(root, "checkout", "-q", base)
    return branch


# --------------------------------------------------------------------------
# Where the branch is
# --------------------------------------------------------------------------
#
# Each place takes the branch as `a_branch_carrying` left it and returns the
# tree standing on it, or None where none does, and the name the branch is
# known by.


def a_local_branch_no_tree_stands_on(root: Path, tmp_path: Path, story_id: str,
                                     branch: str) -> tuple[Path | None, str]:
    return None, branch


def only_a_remote_tracking_ref(root: Path, tmp_path: Path, story_id: str,
                               branch: str) -> tuple[Path | None, str]:
    """The branch as a remote-tracking ref alone, its local branch deleted."""
    return None, only_on_the_remote(root, tmp_path, branch).removeprefix("refs/remotes/")


def the_tree_a_run_works_in(root: Path, tmp_path: Path, story_id: str,
                            branch: str) -> tuple[Path | None, str]:
    """The tree a run of the story works in, standing on the branch with no
    run folder in it."""
    return conftest.worktree_a_run_left(root, story_id), branch


def a_reviewer_s_checkout(root: Path, tmp_path: Path, story_id: str,
                          branch: str) -> tuple[Path | None, str]:
    """A worktree on the branch somewhere planning never makes one."""
    path = Path(tmp_path) / ELSEWHERE / "checkout"
    made = worktrees.add(root, path, branch)
    assert not made.problems, made.problems
    return path, branch


def the_developer_s_own_checkout(root: Path, tmp_path: Path, story_id: str,
                                 branch: str) -> tuple[Path | None, str]:
    git(root, "checkout", "-q", branch)
    return root, branch


EVERY_PLACE = [
    pytest.param(a_local_branch_no_tree_stands_on, id="a-local-branch-no-tree-stands-on"),
    pytest.param(only_a_remote_tracking_ref, id="only-a-remote-tracking-ref"),
    pytest.param(the_tree_a_run_works_in, id="the-tree-a-run-works-in"),
    pytest.param(a_reviewer_s_checkout, id="a-reviewer-s-checkout"),
    pytest.param(the_developer_s_own_checkout, id="the-developer-s-own-checkout"),
]


def says_where(found: run_status.Row, tree: Path | None, known_as: str) -> bool:
    """Whether a row names the tree standing on the branch, or, where none
    does, the branch."""
    if tree is None:
        return known_as in found.where
    return Path(found.where).resolve() == Path(tree).resolve()


# --------------------------------------------------------------------------
# One label, wherever the branch is
# --------------------------------------------------------------------------


EVERY_LABEL = [
    pytest.param(its_completion, run_status.FINISHED_NOT_MERGED, id="finished"),
    pytest.param(its_escalation, run_status.STOPPED_NO_RUN_FOLDER, id="stopped"),
    pytest.param(its_pause, run_status.PAUSED_NO_RUN_FOLDER, id="paused"),
    pytest.param(its_plan, run_status.APPROVED_NOT_RUN, id="approved"),
    pytest.param(an_ordinary_commit, run_status.NO_PLAN_ON_BRANCH, id="no-plan"),
]


@pytest.mark.parametrize("place", EVERY_PLACE)
@pytest.mark.parametrize("deciding, label", EVERY_LABEL)
def test_a_story_with_no_run_folder_gets_its_branch_s_label_and_age_wherever_the_branch_is(
        repository, tmp_path, deciding, label, place):
    """The branch carries the commit that decides its label three days ago,
    and an ordinary commit on top of it five hours ago. Wherever the branch is,
    the story has the one label that commit decides, names the tree on the
    branch or the branch itself, and has been there five hours — since the
    branch's tip, not since the commit that decided the label."""
    branch = a_branch_carrying(repository, STORY, [deciding, an_ordinary_commit],
                               when=[NOW - 3 * DAY, NOW - 5 * HOUR])
    tree, known_as = place(repository, tmp_path, STORY, branch)

    found = rows_of(repository)[STORY]

    assert found.state == label, found
    assert says_where(found, tree, known_as), (found, tree, known_as)
    assert found.age == 5 * HOUR, found


# --------------------------------------------------------------------------
# The newest of the story's escalation and pause commits decides
# --------------------------------------------------------------------------


SEQUENCES = [
    pytest.param((its_completion,), run_status.FINISHED_NOT_MERGED,
                 id="a-completion"),
    pytest.param((its_escalation,), run_status.STOPPED_NO_RUN_FOLDER,
                 id="an-escalation"),
    pytest.param((its_pause,), run_status.PAUSED_NO_RUN_FOLDER,
                 id="a-pause"),
    pytest.param((its_plan,), run_status.APPROVED_NOT_RUN,
                 id="a-plan"),
    pytest.param((an_ordinary_commit,), run_status.NO_PLAN_ON_BRANCH,
                 id="an-ordinary-commit"),
    pytest.param((its_escalation, its_pause), run_status.PAUSED_NO_RUN_FOLDER,
                 id="an-escalation-then-a-pause"),
    pytest.param((its_pause, its_escalation), run_status.STOPPED_NO_RUN_FOLDER,
                 id="a-pause-then-an-escalation"),
    pytest.param((its_escalation, an_ordinary_commit), run_status.STOPPED_NO_RUN_FOLDER,
                 id="an-escalation-then-an-ordinary-commit"),
    pytest.param((its_pause, an_ordinary_commit), run_status.PAUSED_NO_RUN_FOLDER,
                 id="a-pause-then-an-ordinary-commit"),
    pytest.param((its_escalation, its_pause, its_escalation),
                 run_status.STOPPED_NO_RUN_FOLDER,
                 id="an-escalation-a-pause-then-an-escalation"),
    pytest.param((its_plan, its_escalation), run_status.STOPPED_NO_RUN_FOLDER,
                 id="a-plan-then-an-escalation"),
    pytest.param((its_plan, its_pause), run_status.PAUSED_NO_RUN_FOLDER,
                 id="a-plan-then-a-pause"),
    pytest.param((its_escalation, its_completion), run_status.FINISHED_NOT_MERGED,
                 id="an-escalation-then-a-completion"),
    pytest.param((its_escalation, another_story_s_pause), run_status.STOPPED_NO_RUN_FOLDER,
                 id="an-escalation-then-another-story-s-pause"),
    pytest.param((its_plan, another_story_s_escalation), run_status.APPROVED_NOT_RUN,
                 id="a-plan-then-another-story-s-escalation"),
    pytest.param((an_ordinary_commit, another_story_s_pause), run_status.NO_PLAN_ON_BRANCH,
                 id="an-ordinary-commit-then-another-story-s-pause"),
]


@pytest.mark.parametrize("place", [
    pytest.param(a_local_branch_no_tree_stands_on, id="a-local-branch-no-tree-stands-on"),
    pytest.param(the_tree_a_run_works_in, id="the-tree-a-run-works-in"),
])
@pytest.mark.parametrize("commits, label", SEQUENCES)
def test_the_newest_of_the_story_s_escalation_and_pause_commits_decides_stopped_or_paused(
        repository, tmp_path, commits, label, place):
    """An escalation followed by a pause reads paused, a pause followed by an
    escalation reads stopped, and a commit of neither kind after either changes
    nothing. A completion anywhere on the branch outranks them both, and both
    outrank a committed plan. Another story's escalation or pause is not this
    story's and decides nothing. Asked of a branch no tree stands on and of the
    tree a run works in, which answer alike."""
    branch = a_branch_carrying(repository, STORY, list(commits))
    place(repository, tmp_path, STORY, branch)

    assert rows_of(repository)[STORY].state == label


# --------------------------------------------------------------------------
# A run folder still comes first
# --------------------------------------------------------------------------


def test_a_run_folder_still_comes_first_wherever_the_branch_is(repository):
    """A tree on a stopped branch is labelled stopped until the story's run
    folder is written in it, and then has the run's own row. A paused branch
    no tree stands on is labelled paused until another tree's runs directory
    holds the story's run folder, and then has the run's own row too."""
    a_branch_carrying(repository, STORY, [its_escalation])
    conftest.worktree_a_run_left(repository, STORY)
    assert rows_of(repository)[STORY].state == run_status.STOPPED_NO_RUN_FOLDER

    a_run(repository, STORY)
    assert rows_of(repository)[STORY].state == RECORDED_STATUS

    a_branch_carrying(repository, ANOTHER, [its_pause])
    assert rows_of(repository)[ANOTHER].state == run_status.PAUSED_NO_RUN_FOLDER

    a_run(repository, HOLDER)
    holder = the_tree_of(repository, HOLDER)
    record_state(runs_of(holder, config_of(holder)) / ANOTHER, repository, ANOTHER)
    assert rows_of(repository)[ANOTHER].state == RECORDED_STATUS


# --------------------------------------------------------------------------
# The labels tell each stage apart
# --------------------------------------------------------------------------


def test_every_label_the_listing_gives_a_story_with_no_run_folder_is_distinct():
    """Each label the branch rule gives, and each other label the listing
    gives a story with no run folder, is its own text, so a reader tells
    stopped from paused from approved, and each case above asserts the one
    label its branch carries rather than one it shares a string with."""
    labels = [
        run_status.FINISHED_NOT_MERGED, run_status.STOPPED_NO_RUN_FOLDER,
        run_status.PAUSED_NO_RUN_FOLDER, run_status.APPROVED_NOT_RUN,
        run_status.NO_PLAN_ON_BRANCH, run_status.WAITING_FOR_APPROVAL,
        run_status.BEING_PLANNED, run_status.TREE_MISSING,
    ]
    assert len(set(labels)) == len(labels), labels
