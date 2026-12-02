"""A scratch clone or a run's tree is removed with the files git made
read-only, on every system, and never through a link out of the tree.

Git writes its objects read-only, and Windows refuses to remove a read-only
file, so a clone the harness made was left in the temporary directory and a
run's tree could not be removed. `story_coordinator.remove_tree` makes a
refused regular file writable and removes it again. It reads what it was
refused with `lstat` and acts on nothing but a regular file, so a link or a
junction inside the tree is never followed to what it names. A removal that
still fails raises what it met, and `_remove_directory` names the tree.

macOS and Linux remove a read-only file from a writable directory, so the
refusal Windows makes is stood in for here: the removal of a file whose write
bit is clear is refused once, as Windows refuses it, and made as asked once
the bit is set.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

import story_coordinator

#: What Windows says when it refuses to remove a read-only file.
ACCESS_DENIED = "Access is denied"


def refusing_read_only_files(monkeypatch, *, always=()) -> list[str]:
    """`os.unlink` refusing a read-only regular file, as Windows refuses one.

    A file named in `always` is refused whatever its mode. Every removal asked
    for is recorded by the name it was asked for.
    """
    real = os.unlink
    asked: list[str] = []

    def unlink(path, *args, dir_fd=None, **kwargs):
        name = os.path.basename(os.fsdecode(path))
        asked.append(name)
        status = os.lstat(path, dir_fd=dir_fd)
        read_only = (stat.S_ISREG(status.st_mode)
                     and not status.st_mode & stat.S_IWRITE)
        if name in always or read_only:
            raise PermissionError(13, ACCESS_DENIED, os.fsdecode(path))
        return real(path, *args, dir_fd=dir_fd, **kwargs)

    monkeypatch.setattr(os, "unlink", unlink)
    return asked


def read_only_file(path: Path, text: str = "an object git wrote") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o444)
    return path


def test_a_tree_whose_read_only_file_is_refused_is_removed_whole(tmp_path, monkeypatch):
    tree = tmp_path / "clone"
    read_only_file(tree / ".git" / "objects" / "ab" / "cdef01")
    (tree / "work.py").write_text("print('a tracked file')\n", encoding="utf-8")
    asked = refusing_read_only_files(monkeypatch)

    story_coordinator.remove_tree(tree)

    assert not tree.exists()
    # Refused once, as Windows refuses it, and removed when asked again.
    assert asked.count("cdef01") == 2


def test_a_link_inside_the_tree_is_never_followed_to_what_it_names(tmp_path, monkeypatch):
    outside = tmp_path / "build-state"
    kept = read_only_file(outside / "kept", "what a build left")
    before = kept.stat().st_mode
    tree = tmp_path / "clone"
    tree.mkdir()
    link = tree / "linked"
    link.symlink_to(kept)
    # The link's own removal is refused, so the retry is handed the link.
    refusing_read_only_files(monkeypatch, always={link.name})

    story_coordinator.remove_tree(tree, ignore_errors=True)

    assert link.is_symlink()
    assert kept.read_text(encoding="utf-8") == "what a build left"
    assert kept.stat().st_mode == before
    # The control for that absence: a change made to the file the link names
    # is one the comparison above sees. The change is made at the path the
    # link resolves to rather than through the link, because on Windows
    # `os.chmod` of a link has set the link's own read-only attribute, in the
    # releases the suite runs under there, and left the file it names as it was.
    os.chmod(os.path.realpath(link), 0o644)
    assert kept.stat().st_mode != before


def test_a_removal_that_still_fails_raises_and_leaves_the_file_as_it_was(
        tmp_path, monkeypatch):
    tree = tmp_path / "clone"
    stuck = read_only_file(tree / "stuck")
    before = stuck.stat().st_mode
    refusing_read_only_files(monkeypatch, always={stuck.name})

    with pytest.raises(PermissionError):
        story_coordinator.remove_tree(tree)
    assert stuck.stat().st_mode == before

    # A scratch removal ignores what still fails, as it always did.
    story_coordinator.remove_tree(tree, ignore_errors=True)
    assert stuck.exists()


def files_left(tree: Path) -> set[str]:
    """Every file still under `tree`, as a path relative to it."""
    return {path.relative_to(tree).as_posix()
            for path in tree.rglob("*") if not path.is_dir()}


def test_a_removal_ignoring_errors_goes_on_past_each_entry_it_cannot_remove(
        tmp_path, monkeypatch):
    tree = tmp_path / "clone"
    # Two entries refused whatever their mode, in different directories: one
    # read-only, so its retry is made and refused again, and one writable, so
    # it is refused at once. Whichever the walk meets first, a walk ended
    # there never asks for the other.
    first = read_only_file(tree / "one" / "stuck-read-only")
    second = tree / "two" / "stuck-writable"
    second.parent.mkdir()
    second.write_text("held by another program", encoding="utf-8")
    read_only_file(tree / "one" / "beside-the-first")
    (tree / "two" / "beside-the-second.py").write_text("x = 1\n", encoding="utf-8")
    read_only_file(tree / ".git" / "objects" / "ab" / "cdef01")
    (tree / "top.txt").write_text("a tracked file\n", encoding="utf-8")
    asked = refusing_read_only_files(monkeypatch, always={first.name, second.name})

    story_coordinator.remove_tree(tree, ignore_errors=True)

    assert first.name in asked and second.name in asked, asked
    assert files_left(tree) == {"one/stuck-read-only", "two/stuck-writable"}


def test_a_runs_tree_that_cannot_be_removed_raises_naming_the_tree(tmp_path, monkeypatch):
    tree = tmp_path / "run-tree"
    stuck = read_only_file(tree / "stuck")
    refusing_read_only_files(monkeypatch, always={stuck.name})

    with pytest.raises(OSError) as raised:
        story_coordinator._remove_directory(tree)

    assert str(tree) in str(raised.value)
    assert ACCESS_DENIED in str(raised.value)


def test_a_runs_tree_holding_a_read_only_file_is_removed(tmp_path, monkeypatch):
    tree = tmp_path / "run-tree"
    read_only_file(tree / ".git" / "objects" / "pack" / "pack-1.idx")
    refusing_read_only_files(monkeypatch)

    story_coordinator._remove_directory(tree)

    assert not tree.exists()
