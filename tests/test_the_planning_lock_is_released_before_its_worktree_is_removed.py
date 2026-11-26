"""l5-plan lets go of the planning lock before it removes the planning worktree.

The planning lock is a file in the planning worktree's own git directory, held
open by the l5-plan session that took it. Windows will not delete a file a
handle still holds open, so a worktree removed while its lock is held is left
behind there, with its branch, and the next plan of that story number collides
with it. macOS and Linux delete the file either way, so on them nothing shows
unless the order itself is watched.

Each path on which l5-plan removes the planning worktree — a session that left
nothing worth keeping is discarded, and a plan approved and exited — is driven
here with the lock really held. The removal is watched: at the moment it is
asked for, a second taker must get the lock, which it can only once l5-plan has
let go of it. That the same second taker is refused while the session holds
the lock is shown first, so the watch can see a lock still held. The removal
then runs for real and the worktree is gone.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import conftest
import plan_approval
import worktrees

L5_PLAN = conftest.load_script("l5-plan", name="l5_plan_releasing_its_lock")

#: The branch the planning worktree stands on, which approving and exiting
#: removes with it.
PLANNING_BRANCH = "planning-branch"


def planning_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """A repository and a worktree of it, as l5-plan's planning worktree is cut."""
    root = tmp_path / "repo"
    root.mkdir()
    (root / "README.md").write_text("a target\n", encoding="utf-8")
    conftest.init_repository(root)
    worktree = tmp_path / "planning"
    subprocess.run(["git", "worktree", "add", "-q", "-b", PLANNING_BRANCH,
                    str(worktree)], cwd=root, check=True)
    return root, worktree


def held_by_the_session(worktree: Path):
    """Take the lock as the session does, and show a second taker is refused."""
    lock = L5_PLAN.hold_planning_lock(worktree)
    assert lock.handle is not None, lock.problem
    refused = plan_approval.take_planning_lock(worktree)
    assert refused.handle is None, "a second taker got a lock the session holds"
    return lock


@pytest.fixture
def free_at_removal(monkeypatch) -> list[bool]:
    """For each removal asked for, whether a second taker got the lock just then."""
    seen: list[bool] = []
    real = worktrees.remove

    def remove(root, path, *rest, **options):
        probe = plan_approval.take_planning_lock(Path(path))
        seen.append(probe.handle is not None)
        probe.release()
        return real(root, path, *rest, **options)

    monkeypatch.setattr(worktrees, "remove", remove)
    return seen


def test_a_discarded_session_lets_go_of_its_lock_before_its_worktree_is_removed(
        tmp_path, free_at_removal, capsys):
    root, worktree = planning_worktree(tmp_path)
    held_by_the_session(worktree)

    L5_PLAN.discard_worktree(root, worktree, "the session wrote nothing")

    assert free_at_removal == [True]
    assert not worktree.exists(), capsys.readouterr().out


def test_an_approved_and_exited_plan_lets_go_of_its_lock_before_its_worktree_is_removed(
        tmp_path, free_at_removal, capsys):
    root, worktree = planning_worktree(tmp_path)
    held_by_the_session(worktree)
    artifact = worktree / "story-900.yaml"

    status = L5_PLAN.offer([artifact], worktree=worktree, invoked_root=root,
                           branch=PLANNING_BRANCH,
                           choice=plan_approval.APPROVE_AND_EXIT)

    out = capsys.readouterr().out
    assert status == 0, out
    assert free_at_removal == [True]
    assert not worktree.exists(), out


#: Each removal path with its release moved after the removal, as the lines
#: stand in l5-plan, so the watch above is shown seeing a lock still held.
RELEASED_AFTER_REMOVAL = {
    "discarded": (
        "    release_planning_lock(worktree)\n"
        "    removal = worktrees.remove(invoked_root, worktree)\n",
        "    removal = worktrees.remove(invoked_root, worktree)\n"
        "    release_planning_lock(worktree)\n"),
    "approved and exited": (
        "        release_planning_lock(worktree)\n"
        "        removal = worktrees.remove(invoked_root, worktree, branch)\n",
        "        removal = worktrees.remove(invoked_root, worktree, branch)\n"
        "        release_planning_lock(worktree)\n"),
}


@pytest.mark.parametrize("path", sorted(RELEASED_AFTER_REMOVAL))
def test_the_watch_sees_a_lock_released_only_after_the_removal(
        tmp_path, free_at_removal, capsys, path):
    # The control for both tests above: the same paths with the release moved
    # after the removal are seen holding the lock when the removal is asked for.
    mutant = conftest.load_mutant(
        conftest.HARNESS_ROOT / "scripts" / "l5-plan",
        [RELEASED_AFTER_REMOVAL[path]],
        name="l5_plan_releasing_after_removal", tmp_path=tmp_path)
    root, worktree = planning_worktree(tmp_path)
    lock = mutant.hold_planning_lock(worktree)
    assert lock.handle is not None, lock.problem
    try:
        if path == "discarded":
            mutant.discard_worktree(root, worktree, "the session wrote nothing")
        else:
            mutant.offer([worktree / "story-900.yaml"], worktree=worktree,
                         invoked_root=root, branch=PLANNING_BRANCH,
                         choice=plan_approval.APPROVE_AND_EXIT)
    finally:
        lock.release()
    assert free_at_removal == [False], capsys.readouterr().out


def test_letting_go_of_a_lock_already_released_does_nothing(tmp_path):
    # The resume path releases once more after the session ends; the second
    # release must neither raise nor touch a lock some other taker now holds.
    _, worktree = planning_worktree(tmp_path)
    held_by_the_session(worktree)
    L5_PLAN.release_planning_lock(worktree)
    other = plan_approval.take_planning_lock(worktree)
    try:
        assert other.handle is not None, other.problem
        L5_PLAN.release_planning_lock(worktree)
        assert plan_approval.take_planning_lock(worktree).handle is None
    finally:
        other.release()
