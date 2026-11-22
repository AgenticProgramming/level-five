"""A disk that refuses the writes a test names, whatever route they take.

Shared by the modules holding story-256's criteria about a run that cannot
write — `tests/test_a_run_that_cannot_write_stops_with_the_reason.py` and
`tests/test_a_run_record_is_never_left_half_written.py` — so a fault means the
same thing in both.

A fault is named by the path a write is made on and by what the write is, and
never by the function that makes it. Every route a write can take in this
process reaches one of the primitives `Disk` installs over:

  * bytes written to a file opened by name — through a handle `io.open` or the
    builtin `open` returned, or through a descriptor `os.open` returned;
  * a file put into place over another — `os.replace` and `os.rename`, which
    is where a write through a temporary file meets the name it is for;
  * a file copied — `shutil.copyfile`, which every copy reaches — or moved,
    `shutil.move`, each named by where it goes;
  * a directory made — `Path.mkdir` and `os.mkdir` — where it does not exist.

So a write the run makes through a helper of its own is refused exactly as one
made directly, and a write that goes around every helper is refused too. What
a refused write raises is what the operating system raises for it — the error
a full disk gives, carrying no file name, because a failed `write()` carries
none — and bytes refused partway are cut where a disk filling partway cuts
them: the first half of what was handed over is written and the rest is not.

Beside the writes, the disk notes how each file is opened by name to be
written — emptied to be written whole, or opened to be appended to — and
which file is put into place over which, so a census of a whole run can tell a
record emptied under its own name from one written beside it and replaced
into place. Those notes are never refused.

Nothing here sleeps, reads a clock or starts a process.
"""
from __future__ import annotations

import builtins
import contextlib
import errno
import io
import os
import pathlib
import shutil
from pathlib import Path
from typing import Callable, NamedTuple

#: The error every refused write answers with: a full disk, in the operating
#: system's own words.
FULL = errno.ENOSPC
FULL_WORDS = os.strerror(FULL)

#: The kinds of write a fault can name.
WRITE, REPLACE, COPY, MOVE, MKDIR = "write", "replace", "copy", "move", "mkdir"

#: How a file was opened by name for writing, noted beside the writes and
#: never refused: emptied to be written whole, or opened to be appended to.
#: A copy's or a move's own opening of its destination is the copy's or the
#: move's, and is not noted again.
OPENED_WHOLE, OPENED_TO_APPEND = "opened to be written whole", "opened to append"

#: The `os.open` flags that make a descriptor one a write is made through.
_WRITING_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND


class Write(NamedTuple):
    """One write: what it was and the path it was made on."""

    operation: str
    path: Path


def absolute(value) -> Path:
    return Path(os.path.abspath(os.fspath(value)))


def full_disk() -> OSError:
    """What the operating system raises for a write a full disk refuses."""
    return OSError(FULL, FULL_WORDS)


Pick = Callable[[str, Path], bool]


class Disk:
    """The filesystem as this process meets it, with chosen writes refused.

    `picks(operation, path)` is asked of each write in turn until it picks
    one, and that write fails. What fails after it is `then_beneath`'s to say:
    None, and the disk is freed — every later write succeeds, so the run can
    record the stop it makes; a directory, and every later write beneath it
    fails too, so nothing the stop tries to record there can be.

    `seen` holds every write made while the disk is installed, in order, and
    every opening by name for writing beside them; `refused` the writes it
    refused; `replaced` each file put into place, as the path it came from
    and the path it went to. `watch` is called with each write and each
    opening before it is decided, so a test can look at the world at the
    moment of any of them.
    """

    def __init__(self, picks: Pick = lambda *_: False, *,
                 then_beneath: Path | None = None,
                 watch: Callable[[Write], None] | None = None):
        self.picks = picks
        self.then_beneath = None if then_beneath is None else absolute(then_beneath)
        self.watch = watch
        self.seen: list[Write] = []
        self.refused: list[Write] = []
        self.replaced: list[tuple[Path, Path]] = []
        self._descriptors: dict[int, Path] = {}
        self._copying = 0

    def opens(self, how: str, path: Path) -> None:
        """Note an opening by name for writing, unless a copy is making it."""
        if self._copying:
            return
        made = Write(how, absolute(path))
        if self.watch is not None:
            self.watch(made)
        self.seen.append(made)

    def refuses(self, operation: str, path: Path) -> bool:
        """Whether `operation` on `path` fails, recording the write."""
        made = Write(operation, absolute(path))
        if self.watch is not None:
            self.watch(made)
        self.seen.append(made)
        if self.refused:
            refuse = self.then_beneath is not None and (
                made.path == self.then_beneath
                or self.then_beneath in made.path.parents)
        else:
            refuse = bool(self.picks(made.operation, made.path))
        if refuse:
            self.refused.append(made)
        return refuse

    @contextlib.contextmanager
    def installed(self, monkeypatch):
        """Install the disk for the length of the block."""
        real_open = io.open
        real_os_open = os.open
        real_os_write = os.write
        real_os_close = os.close
        real_replace = os.replace
        real_rename = os.rename
        real_copyfile = shutil.copyfile
        real_move = shutil.move
        real_path_mkdir = pathlib.Path.mkdir
        real_os_mkdir = os.mkdir
        disk = self

        class Handle:
            """A handle on a file opened by name, each write to it decided."""

            def __init__(self, handle, path: Path):
                self._handle = handle
                self._path = path

            def __enter__(self):
                return self

            def __exit__(self, *raised):
                return self._handle.__exit__(*raised)

            def __iter__(self):
                return iter(self._handle)

            def __getattr__(self, name):
                return getattr(self._handle, name)

            def write(self, data):
                if disk.refuses(WRITE, self._path):
                    self._handle.write(data[: len(data) // 2])
                    with contextlib.suppress(OSError):
                        self._handle.flush()
                    raise full_disk()
                return self._handle.write(data)

            def writelines(self, lines):
                for line in lines:
                    self.write(line)

        def opening(file, mode="r", *args, **keywords):
            if isinstance(file, int) or not any(flag in mode for flag in "wax+"):
                return real_open(file, mode, *args, **keywords)
            disk.opens(OPENED_TO_APPEND if "a" in mode else OPENED_WHOLE, file)
            return Handle(real_open(file, mode, *args, **keywords), absolute(file))

        def os_opening(path, flags, *args, **keywords):
            writing = bool(flags & _WRITING_FLAGS)
            if writing:
                disk.opens(OPENED_TO_APPEND if flags & os.O_APPEND
                           else OPENED_WHOLE, path)
            descriptor = real_os_open(path, flags, *args, **keywords)
            if writing:
                disk._descriptors[descriptor] = absolute(path)
            return descriptor

        def os_writing(descriptor, data):
            path = disk._descriptors.get(descriptor)
            if path is not None and disk.refuses(WRITE, path):
                real_os_write(descriptor, bytes(data[: len(data) // 2]))
                raise full_disk()
            return real_os_write(descriptor, data)

        def os_closing(descriptor):
            disk._descriptors.pop(descriptor, None)
            return real_os_close(descriptor)

        def replacing(source, destination, *args, **keywords):
            if disk.refuses(REPLACE, destination):
                raise full_disk()
            done = real_replace(source, destination, *args, **keywords)
            disk.replaced.append((absolute(source), absolute(destination)))
            return done

        def renaming(source, destination, *args, **keywords):
            if disk.refuses(REPLACE, destination):
                raise full_disk()
            done = real_rename(source, destination, *args, **keywords)
            disk.replaced.append((absolute(source), absolute(destination)))
            return done

        @contextlib.contextmanager
        def a_copy():
            disk._copying += 1
            try:
                yield
            finally:
                disk._copying -= 1

        def copying(source, destination, *args, **keywords):
            if disk.refuses(COPY, destination):
                raise full_disk()
            with a_copy():
                return real_copyfile(source, destination, *args, **keywords)

        def moving(source, destination, *args, **keywords):
            target = absolute(destination)
            if target.is_dir():
                target = target / Path(os.fspath(source)).name
            if disk.refuses(MOVE, target):
                raise full_disk()
            with a_copy():
                return real_move(source, destination, *args, **keywords)

        def making(self_path, mode=0o777, parents=False, exist_ok=False):
            if not Path(self_path).exists() and disk.refuses(MKDIR, self_path):
                raise full_disk()
            return real_path_mkdir(self_path, mode, parents, exist_ok)

        def os_making(path, mode=0o777, *args, **keywords):
            if not isinstance(path, int) and not os.path.exists(path) \
                    and disk.refuses(MKDIR, path):
                raise full_disk()
            return real_os_mkdir(path, mode, *args, **keywords)

        with monkeypatch.context() as patched:
            patched.setattr(io, "open", opening)
            patched.setattr(builtins, "open", opening)
            patched.setattr(os, "open", os_opening)
            patched.setattr(os, "write", os_writing)
            patched.setattr(os, "close", os_closing)
            patched.setattr(os, "replace", replacing)
            patched.setattr(os, "rename", renaming)
            patched.setattr(shutil, "copyfile", copying)
            patched.setattr(shutil, "move", moving)
            patched.setattr(pathlib.Path, "mkdir", making)
            patched.setattr(os, "mkdir", os_making)
            yield self


# --------------------------------------------------------------------------
# Picks: which write a test means to refuse
# --------------------------------------------------------------------------


def on(path: Path, *operations: str) -> Pick:
    """Every write made on exactly `path`, of one of `operations` if named."""
    wanted = absolute(path)
    return lambda operation, at: (
        at == wanted and (not operations or operation in operations))


def beneath(directory: Path, *operations: str) -> Pick:
    """Every write made beneath `directory`, of one of `operations` if named."""
    wanted = absolute(directory)
    return lambda operation, at: (
        wanted in at.parents and (not operations or operation in operations))


def nth(count: int, pick: Pick) -> Pick:
    """The `count`th write `pick` picks, counting from one."""
    met = [0]

    def picks(operation: str, at: Path) -> bool:
        if not pick(operation, at):
            return False
        met[0] += 1
        return met[0] == count
    return picks


def after(first: Pick, then: Pick) -> Pick:
    """The first write `then` picks once a write `first` picks has been made."""
    armed = [False]

    def picks(operation: str, at: Path) -> bool:
        if armed[0] and then(operation, at):
            return True
        if first(operation, at):
            armed[0] = True
        return False
    return picks
