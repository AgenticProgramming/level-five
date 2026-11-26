"""Build state is linked into a worktree or a clone on every system, and
removing the tree never removes what the link points at.

A worktree and a fresh clone hold tracked files alone, so the build state a
target's configured commands name — a virtual environment — is linked into
them from the tree it lives in. That link is a symlink wherever one can be
made. On Windows a symlink needs Developer Mode or an elevated process, so
where one cannot be made the directory is linked by a junction instead, which
any user may make, and the result says which was used. A junction that cannot
be made either links nothing and is reported as a failed link always was.

The choice is tested on every machine by naming the system to
`directory_link`, with the symlink refused and a stand-in making the junction.
The links are made for real on whichever system runs the suite, and the trees
holding them removed the way the harness removes them; on Windows a real
junction is made and removed too.
"""
from __future__ import annotations

import errno
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import conftest
import directory_link
import operating_system
import story_coordinator
import worktrees
from operating_system import POSIX, WINDOWS

from test_a_worktree_carries_its_build_state import (  # noqa: F401 - fixtures used by name
    drive,
    harness_root,
    make_probe_target,
)

#: The build-state directory the tests link, named as a target might name it.
BUILD_STATE = "build-environment"
#: A file inside it, which a link must show and a removal must leave.
MARKER = "marker.txt"


def build_state_in(root: Path) -> Path:
    state = root / BUILD_STATE
    state.mkdir(parents=True)
    (state / MARKER).write_text("still here\n", encoding="utf-8")
    return state


@pytest.fixture
def symlinks_refused(monkeypatch):
    """Every symlink refused, as Windows refuses one without the privilege."""
    def refuse(self, target, target_is_directory=False):
        raise OSError(errno.EPERM, "A required privilege is not held by the client")
    monkeypatch.setattr(Path, "symlink_to", refuse)


class Junctions:
    """A stand-in for making a junction, recording what it was asked."""

    def __init__(self, refused: OSError | None = None):
        self.refused = refused
        self.made: list[tuple[Path, Path]] = []

    def __call__(self, target: Path, at: Path) -> None:
        if self.refused is not None:
            raise self.refused
        self.made.append((target, at))
        at.mkdir()


def test_on_windows_a_refused_symlink_is_replaced_by_a_junction(tmp_path, symlinks_refused):
    target = build_state_in(tmp_path / "source")
    (tmp_path / "tree").mkdir()
    junctions = Junctions()
    made = directory_link.link(target, tmp_path / "tree" / BUILD_STATE,
                               system=WINDOWS, junction=junctions)
    assert made == directory_link.Linked(directory_link.JUNCTION)
    assert junctions.made == [(target, tmp_path / "tree" / BUILD_STATE)]


def test_on_posix_a_refused_symlink_is_reported_and_no_junction_is_tried(
        tmp_path, symlinks_refused):
    target = build_state_in(tmp_path / "source")
    junctions = Junctions()
    made = directory_link.link(target, tmp_path / BUILD_STATE, system=POSIX,
                               junction=junctions)
    assert made.how == "" and "privilege" in made.problem
    assert junctions.made == []


def test_a_symlink_that_can_be_made_is_made_on_every_system(tmp_path, monkeypatch):
    made_links = []
    monkeypatch.setattr(Path, "symlink_to",
                        lambda self, target, target_is_directory=False:
                        made_links.append((self, target)))
    for system in operating_system.SYSTEMS:
        junctions = Junctions()
        made = directory_link.link(tmp_path / "source", tmp_path / system,
                                   system=system, junction=junctions)
        assert made == directory_link.Linked(directory_link.SYMLINK)
        assert junctions.made == []
    assert len(made_links) == len(operating_system.SYSTEMS)


def test_on_windows_a_junction_that_cannot_be_made_links_nothing_and_says_why(
        tmp_path, symlinks_refused):
    junctions = Junctions(refused=OSError("mklink exited 1"))
    made = directory_link.link(tmp_path / "source", tmp_path / BUILD_STATE,
                               system=WINDOWS, junction=junctions)
    assert made.how == ""
    assert "privilege" in made.problem and "mklink exited 1" in made.problem


def a_worktree_of(root: Path, name: str = "linked-tree") -> Path:
    tree = root.parent / name
    subprocess.run(["git", "-C", str(root), "worktree", "add", "-q", "-b", name,
                    str(tree)], check=True, capture_output=True)
    return tree


def test_the_build_state_says_a_name_was_linked_by_a_junction(
        target_root, monkeypatch, symlinks_refused):
    build_state_in(target_root)
    tree = a_worktree_of(target_root)
    monkeypatch.setattr(operating_system, "running", lambda: WINDOWS)
    junctions = Junctions()
    monkeypatch.setattr(directory_link, "_make_junction", junctions)
    linked = worktrees.link_build_state(target_root, tree, [BUILD_STATE])
    assert linked.problems == []
    assert linked.linked == [BUILD_STATE]
    assert linked.how == {BUILD_STATE: directory_link.JUNCTION}
    # A second call over the same tree finds the junction and does nothing.
    again = worktrees.link_build_state(target_root, tree, [BUILD_STATE])
    assert (again.linked, again.excluded, again.how) == ([], [], {})
    assert len(junctions.made) == 1


def test_the_build_state_links_each_name_on_the_system_running_the_suite(target_root):
    build_state_in(target_root)
    tree = a_worktree_of(target_root)
    linked = worktrees.link_build_state(target_root, tree, [BUILD_STATE])
    assert linked.problems == [], linked.problems
    assert linked.how[BUILD_STATE] in (directory_link.SYMLINK, directory_link.JUNCTION)
    assert (tree / BUILD_STATE / MARKER).read_text(encoding="utf-8") == "still here\n"
    # The link is invisible to git, as the exclusion beside it makes it.
    status = subprocess.run(["git", "-C", str(tree), "status", "--porcelain"],
                            capture_output=True, text=True, check=True).stdout
    assert BUILD_STATE not in status


def test_a_run_whose_build_state_was_linked_by_a_junction_says_so(
        make_probe_target, harness_root, monkeypatch, capsys):
    # The run's own worktree, linked the way Windows links it where no symlink
    # can be made: the link is made, and reported as a junction.
    real = directory_link.link
    linked = []

    def as_windows_would(target, at, **options):
        made = real(target, at, **options)
        linked.append(made)
        return directory_link.Linked(directory_link.JUNCTION) if made.how else made

    monkeypatch.setattr(directory_link, "link", as_windows_would)
    drive(make_probe_target("junction-target"), harness_root)
    said = capsys.readouterr()
    # The run did link its tree's build state, by what it took for a junction.
    assert any(made.how for made in linked)
    assert directory_link.JUNCTION in (said.out + said.err).lower()


# --------------------------------------------------------------------------
# Removing a tree that holds a link removes the link and never its target.
# --------------------------------------------------------------------------


def test_removing_a_worktree_holding_the_link_leaves_what_it_points_at(target_root):
    state = build_state_in(target_root)
    tree = a_worktree_of(target_root)
    assert not worktrees.link_build_state(target_root, tree, [BUILD_STATE]).problems
    removal = worktrees.remove(target_root, tree)
    assert removal.removed, removal.problems
    assert not tree.exists()
    assert (state / MARKER).read_text(encoding="utf-8") == "still here\n"


def test_removing_a_clone_holding_the_link_leaves_what_it_points_at(target_root, tmp_path):
    state = build_state_in(target_root)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(target_root), str(clone)], check=True,
                   capture_output=True, cwd=tmp_path)
    assert not worktrees.link_build_state(target_root, clone, [BUILD_STATE]).problems
    story_coordinator._remove_directory(clone)
    assert not clone.exists()
    assert (state / MARKER).read_text(encoding="utf-8") == "still here\n"


def removed_through_its_links(root: Path) -> None:
    """A removal that follows links, which is what the harness must never be."""
    for directory, _, files in os.walk(root, followlinks=True):
        for name in files:
            os.unlink(os.path.join(directory, name))


def test_a_removal_that_followed_the_link_would_be_seen_to_take_its_target(target_root):
    # The control for the two absences above: the same check, after a removal
    # that walks through the link, reports the target's file gone.
    state = build_state_in(target_root)
    tree = a_worktree_of(target_root)
    assert not worktrees.link_build_state(target_root, tree, [BUILD_STATE]).problems
    removed_through_its_links(tree)
    assert not (state / MARKER).exists()


@conftest.windows_only("a directory junction made by Windows")
def test_on_windows_a_real_junction_shows_its_target_and_its_removal_leaves_it(tmp_path):
    state = build_state_in(tmp_path / "source")
    holder = tmp_path / "clone"
    holder.mkdir()
    directory_link._make_junction(state, holder / BUILD_STATE)
    assert (holder / BUILD_STATE / MARKER).read_text(encoding="utf-8") == "still here\n"
    shutil.rmtree(holder)
    assert (state / MARKER).read_text(encoding="utf-8") == "still here\n"
