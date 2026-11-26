"""Validation for #498: a file the coordinator copies into a clone, or puts
back from a stage baseline, keeps what its source holds and is given the moment
of copying as its access time.

The clean-clone and revert checks build their clones in the temporary folder,
and macOS empties that folder once a day of every file whose creation time and
last access time are both more than three days old. A copy that kept its
source's access time as well as its modification time would look abandoned the
moment it was written whenever its source was old -- a file in a checkout
planned days ago, a resumed run, a baseline captured on an earlier entry -- and
could be deleted from the clone before the suite read it. So the coordinator's
copy keeps a file's content, permission bits and modification time, which an
output's freshness signature and any age read from the copy are taken from,
and gives the copy a current access time. The cases below hold the three places
it is used: the untracked files the clone builder carries into a clone, and a
baseline restored into a clone and into the working tree.

What each case arranges is a source whose access time a time-keeping copy
would carry, and each case shows that it is one: `shutil.copy2` of the same
source, after the coordinator's copy has read it, carries that access time
exactly, which the assertion on the coordinator's copy refuses. The access time
arranged is later than any moment the copy could be made rather than days old.
A days-old access time is the one the cleaner acts on, but on a filesystem
mounted with Linux's default `relatime`, where CI runs, reading a file whose
access time is older than its change time refreshes it, so the copy's own read
would hand a time-keeping copy a current access time and the case could not
tell the two copies apart. A later access time is refreshed by no read under
that policy or under macOS's, so a time-keeping copy carries it on both. The
modification time arranged is days old, so a copy that took new times would
fail the case as well.

Nothing here reads a clock. The floor under the copy's access time is the
source's change time once its times are set, which the filesystem stamps
before any copy begins.
"""
import os
import shutil
import stat
from pathlib import Path

import pytest

import conftest
import story_coordinator

#: What every source carries, bytes no text encoding would round-trip, so a
#: copy that read and wrote text rather than bytes is caught as well.
CONTENT = b"\x00\xffwhat the copy must carry\r\n"

#: Permission bits no file is created with by default, so a copy that let the
#: destination take the umask's bits is caught. Windows keeps only whether a
#: file is read-only, so there the bits are the read-only ones, the only
#: setting a file is not created with that it can hold.
MODE = 0o444 if conftest.ON_WINDOWS else 0o640

DAY_NS = 86_400 * 1_000_000_000

#: How far before its writing a source's modification time is set.
MODIFIED_BEFORE = 30 * DAY_NS

#: How far after its writing a source's access time is set: later than any
#: moment a copy made in this test could take.
ACCESSED_AFTER = 3650 * DAY_NS

#: Where each source sits, relative to the tree it is copied from or restored
#: into, below a directory the tree does not hold, so the copy makes it.
RELATIVE = "carried/a-file.bin"


def arranged(path: Path) -> os.stat_result:
    """Write a source at `path` and set its times as the module docstring
    says, returning what it holds once they are set.

    The access time is set on purpose, which is why this module is classified
    in `tests/test_no_test_makes_a_file_look_unused.py`: it is set later, not
    earlier, so this source does not look unused either.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(CONTENT)
    path.chmod(MODE)
    written = path.stat().st_mtime_ns
    os.utime(path, ns=(written + ACCESSED_AFTER, written - MODIFIED_BEFORE))
    return path.stat()


def assert_copied_with_a_current_access_time(copy: Path, source: Path,
                                             before: os.stat_result,
                                             tmp_path: Path) -> None:
    """`copy` holds what `source` held in `before`, and its access time is no
    earlier than the moment the source's times were set and is not the access
    time the source carries.

    The control comes after, and shows the arrangement is one a time-keeping
    copy would fail: the source still carries the access time it was given
    after the coordinator's copy read it, and `shutil.copy2` of it now carries
    that access time to its copy.
    """
    copied = copy.stat()
    assert copy.read_bytes() == CONTENT, copy
    assert stat.S_IMODE(copied.st_mode) == stat.S_IMODE(before.st_mode) == MODE
    assert copied.st_mtime_ns == before.st_mtime_ns
    assert before.st_ctime_ns <= copied.st_atime_ns < before.st_atime_ns, (
        f"the copy's access time is {copied.st_atime_ns}; the source's times "
        f"were set at {before.st_ctime_ns} and its access time is "
        f"{before.st_atime_ns}")

    assert source.stat().st_atime_ns == before.st_atime_ns
    kept = Path(shutil.copy2(source, tmp_path / "kept-by-a-time-keeping-copy"))
    assert kept.stat().st_atime_ns == before.st_atime_ns


def test_an_untracked_file_the_clone_builder_carries_takes_a_current_access_time(
        target_root, tmp_path):
    source = target_root / RELATIVE
    before = arranged(source)
    clone = tmp_path / "clone"

    story_coordinator._build_clone(target_root, clone)

    assert_copied_with_a_current_access_time(clone / RELATIVE, source, before,
                                              tmp_path)


def test_a_file_restored_into_a_clone_takes_a_current_access_time(
        target_root, tmp_path):
    """The revert check's clone: the path is absent from the working tree and
    held by the baseline, so the only copy of it the clone receives is the
    restore's."""
    baseline = tmp_path / "baseline"
    source = baseline / RELATIVE
    before = arranged(source)
    clone = tmp_path / "clone"
    assert not (target_root / RELATIVE).exists()

    story_coordinator._build_clone(target_root, clone, revert=[RELATIVE],
                                   baseline=baseline)

    assert_copied_with_a_current_access_time(clone / RELATIVE, source, before,
                                             tmp_path)


def test_a_file_restored_into_the_working_tree_takes_a_current_access_time(
        target_root, tmp_path):
    """The working tree the revert check's proof licenses reverting, which
    takes the same copy the clone did."""
    baseline = tmp_path / "baseline"
    source = baseline / RELATIVE
    before = arranged(source)

    restoration = story_coordinator.restore_from_baseline(
        baseline, target_root, [RELATIVE])

    assert restoration.restored == (RELATIVE,)
    assert_copied_with_a_current_access_time(target_root / RELATIVE, source,
                                             before, tmp_path)


def test_a_copy_that_cannot_be_made_raises_naming_both_paths(tmp_path):
    """A source that is not there is a copy that cannot be made, and what it
    raises says which copy it was rather than leaving a file behind."""
    source = tmp_path / "not-there"
    destination = tmp_path / "copy"

    with pytest.raises(OSError) as raised:
        story_coordinator.copy_with_current_access_time(source, destination)

    assert str(source) in str(raised.value)
    assert str(destination) in str(raised.value)
    assert not destination.exists()
