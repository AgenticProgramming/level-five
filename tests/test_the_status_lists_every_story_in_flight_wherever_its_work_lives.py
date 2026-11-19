"""Independent validation for story-229: l5-status lists every story in flight,
wherever its work lives.

Planning sessions and runs work in trees of their own beside the repository, so
a listing that reads only the run folders of the tree it was started in sees
none of them. Every fixture here therefore puts the work where it really lives
— a run in its own worktree, a plan in a planning tree standing on no branch, a
story branch no tree stands on, locally or only as a remote-tracking ref, a
finished story merged, rebased or squashed onto the base — and lists from a
different tree, so the listing as it stood before this story fails each one
rather than passing because the work happened to sit where it looked.

Each repository is built through `conftest.init_repository`, each run's tree
through `conftest.worktree_a_run_left` and `conftest.run_directory_a_run_left`,
and each planning tree the way l5-plan makes one: `worktrees.add_detached` at
the path `worktrees.worktree_path` derives, with the record
`plan_approval.write_planning_record` leaves. No state label, column name or
configured value is written here. The labels are read off `run_status`; the
status, stage and retry count a run records are supplied by the fixture, and
are values no shipped workflow writes, so a row carrying them can only have
read them off the state; and the configured names are read off the target's
configuration.

Every absence asserted below sits beside the presence that shows the same check
can see what it is looking for:

  * a story the base has finished is left out beside an identical story the
    base has not finished, which is listed;
  * an old run folder is left out beside the same folder once its story has an
    unmerged branch, which is listed;
  * a story branch level with the base is left out beside one ahead of it;
  * no planning lock is created beside the lock `take_planning_lock` creates,
    which the same check finds;
  * nothing written, fetched or spawned beside a planted ref, a planted lock, a
    real refresh's fetch and a spawned program that is not git, each of which
    the same comparisons report.

The ages these rows carry are the subject of
`tests/test_the_status_says_how_long_each_story_has_been_where_it_is.py`; here
the clock is supplied only so that no row reads a real one.
"""
import ast
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import conftest

import brief_key
import harness_config
import plan_approval
import run_status
import story_coordinator
import story_ids
import worktrees

HARNESS_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
RUN_STATUS_PATH = HARNESS_ROOT / "orchestration" / "run_status.py"
STORY_IDS_PATH = HARNESS_ROOT / "orchestration" / "story_ids.py"
L5_STATUS = HARNESS_ROOT / "scripts" / "l5-status"

#: The clock every listing here is measured against: a fixed moment rather than
#: the machine's, mid-July so that no span measured back from it crosses a
#: daylight-saving change in either hemisphere.
NOW = time.mktime((2026, 7, 15, 12, 0, 0, 0, 0, -1))

#: What a fixture's run records. None is a value the coordinator writes, so a
#: row carrying them read them off the state rather than off a list of its own.
RECORDED_STATUS = "a status this fixture recorded"
RECORDED_STAGE = "a stage this fixture recorded"
RECORDED_RETRIES = 7

#: The title and reason a constructed completion or escalation commit carries.
#: Only their presence matters to the recognition.
TITLE = conftest.CONSTRUCTED_STORY_TITLE
REASON = "the constructed run stopped here"

#: The remote a fixture configures where one is needed. Not `origin`, so a
#: listing that assumed the conventional name would not find it by accident.
REMOTE = "the-fixtures-remote"

#: The merge methods every finished-story assertion is driven through, from the
#: shared table rather than named here.
METHODS = list(conftest.MERGE_METHODS.values())
METHOD_IDS = list(conftest.MERGE_METHODS)


# --------------------------------------------------------------------------
# Building the repository and putting work where it lives
# --------------------------------------------------------------------------


def git(root: Path, *args: str, env: dict | None = None) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, check=True, env=env).stdout


def build_repository(tmp_path: Path, workflow: str, *, name: str = "repository",
                     config_text: str | None = None) -> Path:
    """A target repository with its configuration committed on the base.

    The shared target configuration unless a test supplies its own, and the
    repository made by `conftest.init_repository`, so the base the harness
    resolves is a branch that exists whatever the machine's git defaults to.
    """
    root = Path(tmp_path) / name
    (root / ".harness").mkdir(parents=True)
    text = config_text if config_text is not None \
        else conftest.CONFIG.format(workflow=workflow)
    (root / ".harness" / "config.yaml").write_text(text, encoding="utf-8")
    conftest.init_repository(root)
    return root


@pytest.fixture
def repository(tmp_path: Path, configured_workflow: str) -> Path:
    return build_repository(tmp_path, configured_workflow)


def config_of(root: Path) -> dict:
    return harness_config.load_config(root)


def base_of(root: Path) -> str:
    return story_coordinator.resolve_base(root, config_of(root), None)


def branch_of(root: Path, story_id: str) -> str:
    return story_coordinator.story_branch(config_of(root), story_id)


def runs_of(tree: Path, config: dict) -> Path:
    return tree / config["runs_dir"]


def record_state(run_dir: Path, root: Path, story_id: str, *,
                 status: str = RECORDED_STATUS, stage: str = RECORDED_STAGE,
                 retries: int = RECORDED_RETRIES) -> Path:
    """A state.json in `run_dir`, recording what the fixture says it does."""
    run_dir.mkdir(parents=True, exist_ok=True)
    story_coordinator.save_state(run_dir, story_coordinator.RunState(
        story_id=story_id, branch=branch_of(root, story_id), status=status,
        current_stage=stage, retry_count=retries))
    return run_dir


def a_run(root: Path, story_id: str, **state) -> Path:
    """A run of `story_id` in the worktree a run of it works in, as a run that
    got that far leaves it; the run directory is returned."""
    return record_state(conftest.run_directory_a_run_left(root, story_id), root,
                        story_id, **state)


def the_tree_of(root: Path, story_id: str) -> Path:
    return conftest.run_root_for(root, story_id)


def plan_of(tree: Path, story_id: str) -> Path:
    return tree / config_of(tree)["stories_dir"] / f"{story_id}.yaml"


def a_planning_tree(root: Path, story_id: str, *, plan: bool = False,
                    brief_key: str | None = None, brief_label: str = "") -> Path:
    """A planning session's tree, standing on no branch, as l5-plan makes it.

    At the path `worktrees.worktree_path` derives for the story's branch, cut
    from the base, with the planning record a session leaves; and, where `plan`
    is asked for, the story's plan written there and not committed. The record
    names the brief key and label a session planned from a brief leaves in it,
    where a caller gives them, and none otherwise.
    """
    config = config_of(root)
    tree = worktrees.worktree_path(root, config, branch_of(root, story_id))
    made = worktrees.add_detached(root, tree, base_of(root))
    assert not made.problems, made.problems
    assert plan_approval.write_planning_record(
        tree, config.get("workflow", ""), brief_key,
        brief_label=brief_label) == ""
    if plan:
        path = plan_of(tree, story_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"story:\n  id: {story_id}\n", encoding="utf-8")
    return tree


def git_path(tree: Path, name: str) -> Path:
    """Where `name` sits in a tree's own git directory, as git says."""
    path = Path(git(tree, "rev-parse", "--git-path", name).strip())
    return path if path.is_absolute() else tree / path


def dated(when: float | None) -> dict | None:
    """An environment that makes the next commit at `when`, or None."""
    if when is None:
        return None
    stamp = f"{int(when)} +0000"
    return {**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}


def message_for(root: Path, story_id: str, *, finished: bool) -> str:
    """The message a run of `story_id` commits: its completion where it
    finished, its escalation where it stopped, composed by the coordinator."""
    state = story_coordinator.RunState(story_id=story_id,
                                       branch=branch_of(root, story_id))
    if finished:
        return story_coordinator.completion_commit_message(state, TITLE)
    return story_coordinator.escalation_commit_message(state, REASON)


def a_story_branch(root: Path, story_id: str, *, finished: bool,
                   when: float | None = None) -> str:
    """The story's branch, one commit ahead of the base, with no tree on it.

    The commit is the story's completion where `finished`, and its escalation
    otherwise. The primary checkout is left standing on the base.
    """
    branch = branch_of(root, story_id)
    base = base_of(root)
    git(root, "checkout", "-q", "-b", branch, base)
    work = root / f"{story_id}-work.txt"
    work.write_text(f"the work {story_id} committed\n", encoding="utf-8")
    git(root, "add", "--", work.name)
    git(root, "commit", "-q", "-m", message_for(root, story_id, finished=finished),
        env=dated(when))
    git(root, "checkout", "-q", base)
    return branch


def an_approved_branch(root: Path, story_id: str, *, when: float | None = None,
                       text: str | None = None) -> str:
    """The story's branch, one commit ahead of the base carrying the story's
    plan committed and nothing else, with no tree on it — what an approved
    plan leaves before its story is run.

    The plan sits in the configured stories directory, where
    `story_coordinator.story_on_branch` reads it. It is `text` where a caller
    gives one, and the bare story otherwise. The primary checkout is left
    standing on the base.
    """
    branch = branch_of(root, story_id)
    base = base_of(root)
    git(root, "checkout", "-q", "-b", branch, base)
    plan = plan_of(root, story_id)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(text if text is not None else f"story:\n  id: {story_id}\n",
                    encoding="utf-8")
    git(root, "add", "--", str(plan.relative_to(root)))
    git(root, "commit", "-q", "-m", f"Plan {story_id}", env=dated(when))
    git(root, "checkout", "-q", base)
    return branch


def the_base_moves_on(root: Path, story_id: str) -> None:
    moved = root / f"{story_id}-base-moved.txt"
    moved.write_text("the base took a commit meanwhile\n", encoding="utf-8")
    git(root, "add", "--", moved.name)
    git(root, "commit", "-q", "-m", "the base moved on")


def finished_and_landed(root: Path, story_id: str, method) -> str:
    """The story finished on its branch and taken onto the base by `method`."""
    branch = a_story_branch(root, story_id, finished=True)
    the_base_moves_on(root, story_id)
    method(root, branch, base_of(root))
    return branch


def with_a_remote(root: Path, tmp_path: Path) -> None:
    """A remote configured and never contacted: its URL names nothing."""
    if REMOTE not in git(root, "remote").split():
        git(root, "remote", "add", REMOTE, str(Path(tmp_path) / "nowhere.git"))


def tracking(root: Path) -> str:
    return f"refs/remotes/{REMOTE}/{base_of(root)}"


def landed_only_on_the_remote_base(root: Path, tmp_path: Path, before: str) -> None:
    """Move what the base took onto its remote-tracking counterpart, and put
    the local base back where it stood before."""
    with_a_remote(root, tmp_path)
    git(root, "update-ref", tracking(root), git(root, "rev-parse", base_of(root)).strip())
    git(root, "reset", "-q", "--hard", before)


def only_on_the_remote(root: Path, tmp_path: Path, branch: str) -> str:
    """The branch as a remote-tracking ref alone, its local branch deleted —
    what l5-plan leaves when a run offer is declined. The ref is returned."""
    with_a_remote(root, tmp_path)
    ref = f"refs/remotes/{REMOTE}/{branch}"
    git(root, "update-ref", ref, git(root, "rev-parse", branch).strip())
    git(root, "branch", "-q", "-D", branch)
    return ref


# --------------------------------------------------------------------------
# Reading the listing
# --------------------------------------------------------------------------


def listing_from(tree: Path, **options) -> str:
    return run_status.format_listing(tree, now=NOW, **options)


def table(listing: str) -> dict[str, list[list[str]]]:
    """Each story the listing has a row for, mapped to every row it has.

    A row is a line whose first cell is a story id, cells being separated by
    the runs of spaces the columns are padded with; a highlighted row is read
    with its highlight removed. A list per story rather than one row, so that
    "once each" can be counted.
    """
    found: dict[str, list[list[str]]] = {}
    for line in listing.splitlines():
        plain = line.replace(run_status.HIGHLIGHT, "").replace(
            run_status.HIGHLIGHT_END, "")
        cells = re.split(r"\s{2,}", plain.strip())
        if cells and story_ids.STORY_NUMBER.fullmatch(cells[0]):
            found.setdefault(cells[0], []).append(cells)
    return found


def row(listing: str, story_id: str) -> list[str]:
    """The one row a story has."""
    rows = table(listing).get(story_id, [])
    assert len(rows) == 1, (story_id, listing)
    return rows[0]


def names(cells: list[str], tree: Path) -> bool:
    """Whether a row says its work is in `tree`, in either spelling of it."""
    return any(cell.startswith(os.sep) and Path(cell).resolve() == Path(tree).resolve()
               for cell in cells)


def says_the_run_recorded(cells: list[str], *, status: str = RECORDED_STATUS,
                          stage: str = RECORDED_STAGE,
                          retries: int = RECORDED_RETRIES) -> bool:
    return status in cells and stage in cells and str(retries) in cells


# --------------------------------------------------------------------------
# A run in its own worktree
# --------------------------------------------------------------------------


STORY = "story-002"
OTHER = "story-003"


def test_a_run_in_its_own_worktree_is_listed_from_the_primary_checkout(repository):
    """The case the listing as it stood could never see: the run folder is in
    the run's worktree and the listing is asked from the primary checkout."""
    a_run(repository, STORY)
    tree = the_tree_of(repository, STORY)

    cells = row(listing_from(repository), STORY)

    assert says_the_run_recorded(cells), cells
    assert names(cells, tree), cells


def test_the_same_run_is_listed_from_any_other_worktree(repository):
    """From a tree that is neither the primary nor the run's own: another
    story's worktree, which holds no run folder of this story."""
    a_run(repository, STORY)
    a_run(repository, OTHER, status="another recorded status",
          stage="another recorded stage", retries=3)

    listing = listing_from(the_tree_of(repository, OTHER))

    assert says_the_run_recorded(row(listing, STORY))
    assert names(row(listing, STORY), the_tree_of(repository, STORY))
    assert says_the_run_recorded(row(listing, OTHER), status="another recorded status",
                                 stage="another recorded stage", retries=3)


# --------------------------------------------------------------------------
# Planning trees
# --------------------------------------------------------------------------


PLANNING = "story-004"
WAITING = "story-005"


def test_a_planning_tree_is_being_planned_until_it_holds_a_plan_and_then_waiting(
        repository):
    """Both stages of a planning session, by the answer `find_waiting_plan`
    gives for each: the listing's label and that answer agree for both trees,
    and they are not the same label, so the agreement is not one label
    printed twice."""
    planning = a_planning_tree(repository, PLANNING)
    waiting = a_planning_tree(repository, WAITING, plan=True)
    config = config_of(repository)

    listing = listing_from(repository)

    assert plan_approval.find_waiting_plan(repository, config, PLANNING) is None
    assert plan_approval.find_waiting_plan(repository, config, WAITING) is not None
    assert run_status.BEING_PLANNED in row(listing, PLANNING)
    assert run_status.WAITING_FOR_APPROVAL in row(listing, WAITING)
    assert names(row(listing, PLANNING), planning)
    assert names(row(listing, WAITING), waiting)


def test_a_planning_tree_is_listed_from_a_worktree_as_well(repository):
    a_planning_tree(repository, WAITING, plan=True)
    a_run(repository, STORY)

    listing = listing_from(the_tree_of(repository, STORY))

    assert run_status.WAITING_FOR_APPROVAL in row(listing, WAITING)


def test_no_planning_lock_is_taken_or_probed(repository):
    """The listing takes no lock, so it never stands in a session's way.

    Two observations. A tree whose lock was never taken has no lock file after
    the listing, and the control is the lock `take_planning_lock` takes, which
    leaves the file the same check then finds. And while this process holds the
    lock of a tree, the listing classifies that tree exactly as it does with no
    lock held: a held lock decides nothing here.
    """
    planning = a_planning_tree(repository, PLANNING)
    held = a_planning_tree(repository, WAITING, plan=True)
    lock = git_path(planning, plan_approval.PLANNING_LOCK)
    held_lock = git_path(held, plan_approval.PLANNING_LOCK)
    unheld = listing_from(repository)
    assert not held_lock.exists(), "the listing created a planning lock"

    taken = plan_approval.take_planning_lock(held)
    try:
        assert taken.handle is not None, taken.problem
        while_held = listing_from(repository)
    finally:
        taken.release()

    assert not lock.exists(), "the listing created a planning lock"
    assert held_lock.exists(), "the control: taking the lock leaves its file"
    assert row(while_held, WAITING) == row(unheld, WAITING)
    assert run_status.WAITING_FOR_APPROVAL in row(while_held, WAITING)


#: story-231: a planning tree reserved for one id whose plan carries another,
#: which planning claimed in the reserved one's place and named in the record.
GIVEN_BACK = "story-011"
CARRIED = "story-012"


def test_a_plan_waiting_under_another_id_is_listed_under_the_id_it_carries(
        repository):
    """The tree was reserved for one id and its plan carries another, which
    the planning record names as claimed. The listing has a row for the id the
    plan carries, waiting for approval and naming the tree, and none for the
    id planning gave back. The control for that absence is a second planning
    tree in the same repository whose plan carries the id it was reserved for,
    which the same reading does list under that id — and the lookup a run
    makes finds the plan under the id the listing gives it."""
    config = config_of(repository)
    tree = a_planning_tree(repository, GIVEN_BACK)
    assert plan_approval.write_planning_record(
        tree, config.get("workflow", ""), None, claimed_id=CARRIED) == ""
    plan = plan_of(tree, CARRIED)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(f"story:\n  id: {CARRIED}\n", encoding="utf-8")
    beside = a_planning_tree(repository, WAITING, plan=True)

    listing = listing_from(repository)

    cells = row(listing, CARRIED)
    assert run_status.WAITING_FOR_APPROVAL in cells
    assert names(cells, tree)
    assert GIVEN_BACK not in table(listing), listing
    assert run_status.WAITING_FOR_APPROVAL in row(listing, WAITING)
    assert names(row(listing, WAITING), beside)
    found = plan_approval.find_waiting_plan(repository, config, CARRIED)
    assert found is not None and found.worktree.resolve() == tree.resolve()
    assert found.refused == ()


def notes_about(listing: str, story_id: str) -> list[str]:
    """The listing's lines saying `story_id`'s plan is not listed as waiting,
    found by the wording the module states once."""
    return [line for line in listing.splitlines()
            if line.startswith(f"{story_id} {run_status.NOT_OFFERED}")]


def names_in(line: str, path: Path) -> bool:
    """Whether a note names `path`, in either spelling of it."""
    return str(path) in line or str(path.resolve()) in line


def a_plan_in(tree: Path, story_id: str) -> Path:
    """A plan carrying `story_id` written in `tree` and not committed."""
    plan = plan_of(tree, story_id)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(f"story:\n  id: {story_id}\n", encoding="utf-8")
    return plan


def test_a_plan_the_lookup_refuses_for_the_id_it_carries_is_not_listed_as_waiting(
        repository):
    """A planning tree reserved for one id holds a plan carrying another, and
    its record names no claim — which is what a refused claim leaves. Running
    the carried id refuses the plan, so the listing has no waiting row for it:
    a note names the plan, the tree and the id the plan must carry, and the
    tree's own id is listed as being planned there. The control is the same
    tree with the claim recorded, which the same reading lists as waiting."""
    config = config_of(repository)
    tree = a_planning_tree(repository, GIVEN_BACK)
    plan = a_plan_in(tree, CARRIED)

    refused = plan_approval.find_waiting_plan(repository, config, CARRIED)
    assert refused is not None and refused.refused != ()
    listing = listing_from(repository)

    assert CARRIED not in table(listing), listing
    (note,) = notes_about(listing, CARRIED)
    assert names_in(note, plan) and names_in(note, tree), note
    assert GIVEN_BACK in note.split(run_status.NOT_OFFERED, 1)[1], note
    cells = row(listing, GIVEN_BACK)
    assert run_status.BEING_PLANNED in cells
    assert names(cells, tree)

    assert plan_approval.write_planning_record(
        tree, config.get("workflow", ""), None, claimed_id=CARRIED) == ""
    claimed = listing_from(repository)
    assert run_status.WAITING_FOR_APPROVAL in row(claimed, CARRIED)
    assert notes_about(claimed, CARRIED) == []
    assert GIVEN_BACK not in table(claimed), claimed


def test_one_id_waiting_in_two_planning_trees_is_not_listed_as_waiting(repository):
    """Two planning trees each hold a plan for one id. Running that id
    refuses, so the listing has no waiting row for it, and one note names both
    trees. The control is the same repository with the second copy removed,
    where the same reading lists the plan as waiting."""
    config = config_of(repository)
    first = a_planning_tree(repository, WAITING, plan=True)
    second = a_planning_tree(repository, GIVEN_BACK)
    copy = a_plan_in(second, WAITING)

    refused = plan_approval.find_waiting_plan(repository, config, WAITING)
    assert refused is not None and len(refused.refused) == 2
    listing = listing_from(repository)

    assert all(run_status.WAITING_FOR_APPROVAL not in cells
               for cells in table(listing).get(WAITING, [])), listing
    (note,) = notes_about(listing, WAITING)
    assert names_in(note, first) and names_in(note, second), note

    copy.unlink()
    alone = listing_from(repository)
    assert run_status.WAITING_FOR_APPROVAL in row(alone, WAITING)
    assert names(row(alone, WAITING), first)
    assert notes_about(alone, WAITING) == []


# --------------------------------------------------------------------------
# Approved, not yet run; finished, waiting to be merged
# --------------------------------------------------------------------------


APPROVED = "story-006"
FINISHED = "story-007"
LEVEL = "story-008"


def test_a_tree_on_a_story_branch_with_no_run_folder_anywhere_is_approved_not_yet_run(
        repository):
    """story-236: approved is read off the branch, so the branch the tree
    stands on carries the story's plan committed, as an approved plan's branch
    does."""
    an_approved_branch(repository, APPROVED)
    tree = conftest.worktree_a_run_left(repository, APPROVED)

    cells = row(listing_from(repository), APPROVED)

    assert run_status.APPROVED_NOT_RUN in cells
    assert names(cells, tree)


PLACED = "story-013"


def test_a_tree_on_its_story_s_branch_holding_that_story_s_plan_uncommitted_is_waiting(
        repository):
    """story-231: what a run-time approval that failed after placing the plan
    leaves — the tree on the story's branch, no run folder, and the story's
    plan uncommitted in it — is waiting for approval, because the next run
    offers it again. The controls are the same tree with the plan gone, which
    the same reading lists as carrying no plan on its branch, and with the plan
    committed on the branch, which it lists as approved and not yet run
    (story-236: both read off what the branch carries)."""
    tree = conftest.worktree_a_run_left(repository, PLACED)
    plan = plan_of(tree, PLACED)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(f"story:\n  id: {PLACED}\n", encoding="utf-8")

    cells = row(listing_from(repository), PLACED)

    assert run_status.WAITING_FOR_APPROVAL in cells
    assert run_status.APPROVED_NOT_RUN not in cells
    assert names(cells, tree)

    plan.unlink()
    assert run_status.NO_PLAN_ON_BRANCH in row(listing_from(repository), PLACED)

    plan.write_text(f"story:\n  id: {PLACED}\n", encoding="utf-8")
    git(tree, "add", "--", str(plan.relative_to(tree)))
    git(tree, "commit", "-q", "-m", f"Plan {PLACED}")
    assert run_status.APPROVED_NOT_RUN in row(listing_from(repository), PLACED)


#: A prefix with no slash in it, beside the shared configuration's own. A
#: remote-tracking story branch under each is a ref one level deeper than the
#: other, which is the difference a pattern over refs can trip on.
FLAT_PREFIX = "l5-"


def with_prefix(root: Path, prefix: str | None) -> None:
    """Configure `prefix` as the branch prefix, or leave the shared one."""
    if prefix is None:
        return
    config = root / ".harness" / "config.yaml"
    text = config.read_text(encoding="utf-8")
    shared = f"branch_prefix: {config_of(root)['branch_prefix']}\n"
    assert shared in text
    config.write_text(text.replace(shared, f"branch_prefix: {prefix}\n"),
                      encoding="utf-8")
    conftest.commit_setup(root, "configure the branch prefix")


@pytest.mark.parametrize("prefix", [None, FLAT_PREFIX],
                         ids=["the-shared-prefix", "a-flat-prefix"])
@pytest.mark.parametrize("remote", [False, True],
                         ids=["local-branch", "remote-tracking-only"])
def test_a_story_branch_no_tree_stands_on_is_finished_or_approved_by_its_commits(
        repository, tmp_path, remote, prefix):
    """A story branch ahead of the base with no tree on it is a story's work.

    Where it carries the story's completion commit the story is finished and
    waiting to be merged; where it carries the story's plan committed it is
    approved and not yet run. Asked of a local branch, and of a branch that
    exists only as a remote-tracking ref, which is where an approved plan
    whose run offer was declined lives. A branch level with the base is no
    story's work in flight, and is left out beside the two that are ahead of
    it.
    """
    with_prefix(repository, prefix)
    finished = a_story_branch(repository, FINISHED, finished=True)
    approved = an_approved_branch(repository, APPROVED)
    git(repository, "branch", branch_of(repository, LEVEL), base_of(repository))
    if remote:
        finished = only_on_the_remote(repository, tmp_path, finished)
        approved = only_on_the_remote(repository, tmp_path, approved)
        only_on_the_remote(repository, tmp_path, branch_of(repository, LEVEL))
    a_run(repository, STORY)

    listing = listing_from(the_tree_of(repository, STORY))
    rows = table(listing)

    assert FINISHED in rows and APPROVED in rows, listing
    assert run_status.FINISHED_NOT_MERGED in row(listing, FINISHED)
    assert run_status.APPROVED_NOT_RUN in row(listing, APPROVED)
    short = finished.removeprefix("refs/remotes/")
    assert any(short in cell for cell in row(listing, FINISHED)), listing
    assert LEVEL not in rows, listing


# --------------------------------------------------------------------------
# A run folder in some other tree's runs directory
# --------------------------------------------------------------------------


def test_a_tree_on_its_branch_finds_its_run_folder_in_the_primary_checkout(repository):
    """A run started in the primary checkout on the story's branch, after the
    checkout moved back to the base: the folder is the primary's, the tree on
    the branch holds none, and the row is the folder's."""
    conftest.worktree_a_run_left(repository, APPROVED)
    record_state(runs_of(repository, config_of(repository)) / APPROVED,
                 repository, APPROVED)

    cells = row(listing_from(the_tree_of(repository, APPROVED)), APPROVED)

    assert says_the_run_recorded(cells), cells
    assert run_status.APPROVED_NOT_RUN not in cells
    assert names(cells, repository), cells


def test_an_unmerged_branch_finds_its_run_folder_in_another_worktree(repository):
    a_story_branch(repository, APPROVED, finished=False)
    a_run(repository, STORY, status="the holder's status")
    holder = the_tree_of(repository, STORY)
    record_state(runs_of(holder, config_of(holder)) / APPROVED, repository,
                 APPROVED)

    cells = row(listing_from(repository), APPROVED)

    assert says_the_run_recorded(cells), cells
    assert names(cells, holder), cells


OLD = "story-001"


def test_an_old_run_folder_with_no_tree_on_its_branch_and_no_unmerged_branch_is_left_out(
        repository):
    """The folders a primary checkout carries from before runs had trees of
    their own stop appearing, wherever they sit — the primary's runs directory
    or a worktree's. The control is the same folder once its story has an
    unmerged branch, which the same listing does list, with the folder's
    state."""
    config = config_of(repository)
    record_state(runs_of(repository, config) / OLD, repository, OLD)
    a_run(repository, STORY)
    holder = the_tree_of(repository, STORY)
    record_state(runs_of(holder, config) / LEVEL, repository, LEVEL)

    listing = listing_from(repository)

    assert OLD not in table(listing), listing
    assert LEVEL not in table(listing), listing

    a_story_branch(repository, OLD, finished=False)
    cells = row(listing_from(repository), OLD)
    assert says_the_run_recorded(cells), cells
    assert names(cells, repository), cells


# --------------------------------------------------------------------------
# A story the base has finished
# --------------------------------------------------------------------------


MERGED = "story-009"
UNMERGED = "story-010"


@pytest.mark.parametrize("onto", ["the-base", "its-remote-tracking-counterpart"])
@pytest.mark.parametrize("method", METHODS, ids=METHOD_IDS)
def test_a_story_the_base_has_finished_is_left_out_of_the_default_listing(
        repository, tmp_path, method, onto):
    """However the base took it, and whether the local base or its
    remote-tracking counterpart carries it.

    The finished story still has a tree on its branch holding a run folder, so
    nothing but the base decides that it is left out. The control is a second
    story of the same shape — finished on its branch, a tree on it, a run
    folder in that — which the base has not taken, and which is listed.
    """
    before = git(repository, "rev-parse", base_of(repository)).strip()
    finished_and_landed(repository, MERGED, method)
    if onto == "its-remote-tracking-counterpart":
        landed_only_on_the_remote_base(repository, tmp_path, before)
        assert not story_coordinator.completion_commits(
            repository, base_of(repository), MERGED), \
            "the local base must not carry it for this case to be about the other"
        assert story_coordinator.completion_commits(
            repository, tracking(repository), MERGED)
    a_run(repository, MERGED)
    a_story_branch(repository, UNMERGED, finished=True)
    a_run(repository, UNMERGED)

    listing = listing_from(the_tree_of(repository, UNMERGED))

    assert MERGED not in table(listing), listing
    assert says_the_run_recorded(row(listing, UNMERGED))


UNRESOLVABLE_BASE = "a-base-this-repository-does-not-have"


def test_where_the_base_resolves_to_nothing_nothing_is_left_out_and_the_listing_says_so(
        repository):
    """The control comes first: with a base that resolves, the finished story
    is left out and the listing has nothing to say about the base. Then the
    configured base is one no ref carries, and the same story is listed, with
    a note naming that base among the lines of the listing."""
    finished_and_landed(repository, MERGED, conftest.merge_commit)
    a_run(repository, MERGED)
    assert MERGED not in table(listing_from(repository))
    assert run_status.in_flight(repository, config_of(repository), NOW).notes == []

    config = repository / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8")
                      + f"base_branch: {UNRESOLVABLE_BASE}\n", encoding="utf-8")
    assert base_of(repository) == UNRESOLVABLE_BASE

    listing = listing_from(repository)
    notes = run_status.in_flight(repository, config_of(repository), NOW).notes

    assert says_the_run_recorded(row(listing, MERGED))
    assert notes, "the listing must say the base resolves to nothing"
    assert any(UNRESOLVABLE_BASE in note for note in notes), notes
    assert all(note in listing for note in notes), listing


# --------------------------------------------------------------------------
# What cannot be read
# --------------------------------------------------------------------------


def test_a_registered_tree_gone_from_disk_is_listed_as_gone(repository):
    """A run's tree and a planning tree, each still registered with git and no
    longer on disk."""
    run_tree = conftest.worktree_a_run_left(repository, APPROVED)
    planning = a_planning_tree(repository, PLANNING)
    shutil.rmtree(run_tree)
    shutil.rmtree(planning)
    registered = {path.resolve() for path, _ in worktrees.working_trees(repository)}
    assert run_tree.resolve() in registered and planning.resolve() in registered

    listing = listing_from(repository)

    assert run_status.TREE_MISSING in row(listing, APPROVED)
    assert run_status.TREE_MISSING in row(listing, PLANNING)


def test_where_git_cannot_list_the_trees_the_listing_says_so_and_reads_the_invoked_tree(
        tmp_path, configured_workflow, monkeypatch):
    """A tree git cannot list the trees of — not a repository at all — still
    gets the run folders it holds, as they stand, and a note saying why that
    is all it gets. The control is a repository git can list, where the
    listing has nothing to say.

    Git is told to look no further up than the test's own directory, so the
    directory cannot turn out to sit inside some repository above it.
    """
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = tmp_path / "not-a-repository"
    (root / ".harness").mkdir(parents=True)
    (root / ".harness" / "config.yaml").write_text(
        conftest.CONFIG.format(workflow=configured_workflow), encoding="utf-8")
    config = config_of(root)
    record_state(runs_of(root, config) / STORY, root, STORY)
    assert worktrees.working_trees(root) == []

    listing = listing_from(root)
    notes = run_status.in_flight(root, config, NOW).notes

    assert says_the_run_recorded(row(listing, STORY)), listing
    assert notes, "the listing must say git could not list the trees"
    assert all(note in listing for note in notes), listing

    listable = build_repository(tmp_path, configured_workflow, name="listable")
    assert run_status.in_flight(listable, config_of(listable), NOW).notes == []


# --------------------------------------------------------------------------
# Read-only and offline
# --------------------------------------------------------------------------


def snapshot(*directories: Path) -> dict[str, str]:
    """Every file under each directory, its content's digest by its path —
    git directories included, so a ref, a lock or an index written anywhere
    is a difference."""
    found = {}
    for directory in directories:
        for path in Path(directory).rglob("*"):
            if path.is_file():
                found[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


#: The git subcommands that reach a remote.
NETWORK_SUBCOMMANDS = ("fetch", "pull", "push", "ls-remote", "clone")


def program_and_subcommand(argv: list[str]) -> tuple[str, str]:
    """The program a spawned command runs, and for git its subcommand.

    An `env NAME=value` prefix is looked through, as are git's own options
    before the subcommand.
    """
    words = list(argv)
    if words and Path(words[0]).name == "env":
        words = words[1:]
        while words and "=" in words[0]:
            words = words[1:]
    if not words:
        return "", ""
    program = Path(words[0]).name
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in ("-C", "-c") else rest[1:]
    return program, (rest[0] if rest else "")


@pytest.fixture
def spawned(monkeypatch) -> list[list[str]]:
    """Every command any process-spawning call makes while the test runs."""
    seen: list[list[str]] = []
    original = subprocess.Popen

    class Recorder(original):
        def __init__(self, args, *rest, **options):
            seen.append([str(word) for word in args]
                        if not isinstance(args, (str, bytes)) else [str(args)])
            super().__init__(args, *rest, **options)

    monkeypatch.setattr(subprocess, "Popen", Recorder)
    return seen


def offenders(seen: list[list[str]]) -> list[list[str]]:
    """Every command that was not git, or was git reaching a remote."""
    found = []
    for argv in seen:
        program, subcommand = program_and_subcommand(argv)
        if program != "git" or subcommand in NETWORK_SUBCOMMANDS:
            found.append(argv)
    return found


def a_repository_with_every_kind_of_story(root: Path, tmp_path: Path) -> Path:
    """Work in every place the listing reads, and a remote that holds a ref
    this clone has never fetched. The remote is returned."""
    a_run(root, STORY)
    run_dir = conftest.run_dir_for(root, STORY)
    (run_dir / "events.log").write_text("[stamp] an event\n", encoding="utf-8")
    a_planning_tree(root, PLANNING)
    a_planning_tree(root, WAITING, plan=True)
    a_story_branch(root, FINISHED, finished=True)
    finished_and_landed(root, MERGED, conftest.squash_merge)
    remote = Path(tmp_path) / "remote.git"
    git(root, "clone", "--bare", "-q", str(root), str(remote))
    git(remote, "branch", "unfetched-by-the-listing", base_of(root))
    git(root, "remote", "add", REMOTE, str(remote))
    return remote


def test_the_status_writes_nothing_fetches_nothing_and_spawns_nothing_but_git(
        repository, tmp_path, spawned):
    """The listing, the listing with details, and one story's detail, asked
    from the primary checkout and from a worktree. Afterwards every file in
    every tree, in the git directory and in the remote is as it was; every
    command spawned was a local git command; and the ref the remote holds that
    this clone never fetched is still not here."""
    remote = a_repository_with_every_kind_of_story(repository, tmp_path)
    trees = worktrees.worktree_root(repository, config_of(repository))
    before = snapshot(repository, trees, remote)
    spawned.clear()

    listing_from(repository)
    listing_from(repository, details=True)
    listing_from(the_tree_of(repository, STORY), details=True)
    run_status.format_detail(repository, STORY, now=NOW)

    assert spawned, "the recorder saw nothing, so it proves nothing"
    assert offenders(spawned) == []
    assert snapshot(repository, trees, remote) == before
    assert "unfetched-by-the-listing" not in git(repository, "for-each-ref")


def test_the_shipped_command_writes_nothing(repository, tmp_path):
    """The entry point rather than the module, in a process of its own, for
    each way it is invoked."""
    remote = a_repository_with_every_kind_of_story(repository, tmp_path)
    trees = worktrees.worktree_root(repository, config_of(repository))
    before = snapshot(repository, trees, remote)

    for arguments in ([], ["-d"], [brief_key.STORY_OPTION, STORY]):
        result = subprocess.run([sys.executable, str(L5_STATUS), *arguments],
                                cwd=the_tree_of(repository, STORY),
                                capture_output=True, text=True)
        assert result.returncode == 0, (arguments, result.stderr)

    assert snapshot(repository, trees, remote) == before


def test_the_same_snapshot_reports_a_written_ref_and_a_taken_lock(repository, tmp_path):
    """The control for "as it was": a ref written and a planning lock taken in
    the same repository are each a difference the comparison reports."""
    remote = a_repository_with_every_kind_of_story(repository, tmp_path)
    trees = worktrees.worktree_root(repository, config_of(repository))
    before = snapshot(repository, trees, remote)

    git(repository, "update-ref", "refs/heads/written-by-the-control", "HEAD")
    assert snapshot(repository, trees, remote) != before

    planning = worktrees.worktree_path(repository, config_of(repository),
                                       branch_of(repository, PLANNING))
    assert not git_path(planning, plan_approval.PLANNING_LOCK).exists()
    written = snapshot(repository, trees, remote)
    lock = plan_approval.take_planning_lock(planning)
    lock.release()
    assert snapshot(repository, trees, remote) != written


def test_the_same_recorder_reports_a_fetch_and_a_program_that_is_not_git(
        repository, tmp_path, spawned):
    """The control for "only local git": the refresh a run makes before it cuts
    a branch fetches through an `env` prefix, and the recorder reports it; and
    a program that is not git, spawned the ordinary way, is reported too."""
    a_repository_with_every_kind_of_story(repository, tmp_path)
    # A remote-tracking counterpart of the base, which is what a refresh
    # brings up to date; with none there is nothing for it to fetch.
    git(repository, "fetch", "-q", REMOTE)
    spawned.clear()

    story_coordinator.refresh_base(repository, base_of(repository))
    subprocess.run([sys.executable, "-c", "pass"], check=True)

    reported = offenders(spawned)
    assert any(program_and_subcommand(argv) == ("git", "fetch") for argv in reported), \
        spawned
    assert any(program_and_subcommand(argv)[0] != "git" for argv in reported), spawned


# --------------------------------------------------------------------------
# Every value from the configuration, git, or the shipped declarations
# --------------------------------------------------------------------------


#: A configuration that moves every value the listing reads off its default:
#: the branch prefix, where runs and plans and history live, where worktrees
#: are made, and the base.
MOVED_CONFIG = """\
workflow: {workflow}
branch_prefix: work/
stories_dir: .plans
runs_dir: .records/runs
history_dir: .records/history
worktree_dir: ../trees-elsewhere
base_branch: trunk
"""


def test_every_value_the_listing_reads_comes_from_the_targets_configuration(
        tmp_path, configured_workflow):
    """Each kind of story in flight is found under a configuration in which no
    value is the default, and the one the base has finished is left out."""
    root = build_repository(tmp_path, configured_workflow, name="moved",
                            config_text=MOVED_CONFIG.format(
                                workflow=configured_workflow))
    config = config_of(root)
    git(root, "branch", "-M", config["base_branch"])
    assert base_of(root) == config["base_branch"]

    a_run(root, STORY)
    a_planning_tree(root, PLANNING)
    a_planning_tree(root, WAITING, plan=True)
    approved = an_approved_branch(root, APPROVED)
    finished_and_landed(root, MERGED, conftest.squash_merge)
    a_run(root, MERGED)

    listing = listing_from(root)
    trees = Path(os.path.normpath(root / config["worktree_dir"]))

    assert says_the_run_recorded(row(listing, STORY))
    assert the_tree_of(root, STORY).resolve().parent == trees.resolve()
    assert names(row(listing, STORY), the_tree_of(root, STORY))
    assert (the_tree_of(root, STORY) / config["runs_dir"] / STORY).is_dir()
    assert run_status.BEING_PLANNED in row(listing, PLANNING)
    assert run_status.WAITING_FOR_APPROVAL in row(listing, WAITING)
    assert run_status.APPROVED_NOT_RUN in row(listing, APPROVED)
    assert any(approved in cell for cell in row(listing, APPROVED))
    assert MERGED not in table(listing), listing


def story_ids_named_in(source: str) -> list[str]:
    """Every string literal in `source` that names a story by id.

    Docstrings are prose about the code rather than values it reads, so they
    are left out.
    """
    tree = ast.parse(source)
    prose = {id(node.value) for node in ast.walk(tree)
             if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)}
    return sorted({node.value for node in ast.walk(tree)
                   if isinstance(node, ast.Constant) and id(node) not in prose
                   and isinstance(node.value, str)
                   and re.search(r"story-\d+", node.value)})


def test_the_status_module_names_no_story_of_its_own():
    """No story id is written into the listing; the control is the same scan
    over a copy with one planted, which reports it."""
    source = RUN_STATUS_PATH.read_text(encoding="utf-8")
    assert story_ids_named_in(source) == []

    planted = source.replace("TAIL_LINES = 10",
                             'TAIL_LINES = 10\nPINNED = "story-061"', 1)
    assert planted != source
    assert story_ids_named_in(planted) == ["story-061"]


# --------------------------------------------------------------------------
# One enumeration of story branches
# --------------------------------------------------------------------------


AHEAD = "story-042"


def test_the_listing_and_highest_known_read_the_story_branches_through_one_function(
        repository, monkeypatch):
    """With the enumeration answering nothing, neither the listing nor
    `highest_known` knows the branch; with it answering, both do. Nothing else
    in the repository names the story, so each answer can only have come from
    that one function."""
    a_story_branch(repository, AHEAD, finished=False)
    config = config_of(repository)
    number = int(story_ids.STORY_NUMBER.search(AHEAD).group(1))

    assert story_ids.highest_known(repository, config) == number
    assert AHEAD in table(listing_from(repository))

    monkeypatch.setattr(story_ids, "story_branch_refs", lambda *args, **kwargs: [])

    assert story_ids.highest_known(repository, config) == 0
    assert AHEAD not in table(listing_from(repository))


#: `highest_known` as it stood when this story started, carried as a committed
#: fixture rather than read out of the commit graph.
HIGHEST_KNOWN_AT_BASELINE = "story_ids.highest_known.at-story-229-baseline.py.txt"


def highest_known_as_it_was(tmp_path: Path):
    """`story_ids` with `highest_known` put back as it stood, everything else
    as it stands."""
    source = STORY_IDS_PATH.read_text(encoding="utf-8")
    today = conftest.function_source(source, "highest_known")
    return conftest.load_mutant(
        STORY_IDS_PATH,
        [(today, conftest.history_fixture(HIGHEST_KNOWN_AT_BASELINE))],
        name="story_ids_as_it_was", tmp_path=tmp_path)


def test_highest_known_answers_what_it_answered_before_the_extraction(
        tmp_path, configured_workflow):
    """Asked of repositories that know story ids in every place it reads — the
    stories directory, local branches, remote-tracking refs — and of one that
    knows none and one that is no repository, the extracted function answers
    as the function did before. The control is that the two texts differ, so
    the agreement is between two implementations rather than one read twice.

    Remote-tracking refs are asked under a prefix with no slash in it, the
    case the function's pattern over refs has always matched.
    """
    before = highest_known_as_it_was(tmp_path)
    assert conftest.function_source(STORY_IDS_PATH.read_text(encoding="utf-8"),
                                    "highest_known") \
        != conftest.history_fixture(HIGHEST_KNOWN_AT_BASELINE)

    empty = build_repository(tmp_path, configured_workflow, name="knows-nothing")
    known = build_repository(tmp_path, configured_workflow, name="knows-ids")
    with_prefix(known, FLAT_PREFIX)
    plans = known / config_of(known)["stories_dir"]
    plans.mkdir(parents=True, exist_ok=True)
    (plans / "story-013.yaml").write_text("story: {}\n", encoding="utf-8")
    a_story_branch(known, "story-021", finished=False)
    a_story_branch(known, "story-034", finished=True)
    only_on_the_remote(known, tmp_path, a_story_branch(known, "story-055",
                                                       finished=False))
    nowhere = tmp_path / "no-repository"
    nowhere.mkdir()

    for root in (empty, known, nowhere):
        config = config_of(root) if (root / ".harness").is_dir() else {}
        assert story_ids.highest_known(root, config) \
            == before.highest_known(root, config), root
    assert story_ids.highest_known(known, config_of(known)) == 55
