"""Writing a JSON record so that a reader finds the old record or the new one.

The one implementation of that write in the harness. A record written by
emptying its file and then refilling it is half a record for as long as the
refill takes, and a crash or a full disk inside that window leaves a file that
exists and cannot be read. Written here instead, the record goes to a
temporary file in the same directory, is flushed and synced to the disk, and
is then replaced into place in one step, so what a reader can find at the
record's name is either the record that was there before or the whole new
one, and never part of either.

The temporary sits beside the record because a replace is one step only
within one filesystem, and it is named so that no glob over that directory
matches it: it carries a suffix no reader of the directory reads, so even the
moment before the replace holds nothing a reader would meet. On any failure —
the directory cannot be made, the temporary cannot be created, a value cannot
be rendered, the disk is full, the replace is refused — the temporary is
removed and the error is raised as the operating system gave it, and the
record that was there before is left exactly as it was, or no record where
there was none. Whoever calls this decides what a failure costs.

`write_text` is the same write for text that is not JSON, and `write_json`
renders its value and hands it there; `copy_file` is the same write again with
its bytes read from another file. So there is one temporary, flush, sync and
replace in the harness rather than three. `append_text` is the other half: a
log a later run reads is appended to rather than rewritten, and an append that
fails partway — the disk fills after half a line — is cut back to the length
the log had before it, so a reader finds the log as it was or with the whole
new line, and never a half line it would refuse to parse.

On Windows a replace, a link or an unlink of a file another program has open
— a virus scanner, an indexer, an editor — is refused with a sharing
violation that clears a moment later. Every replace, link and unlink here is
therefore tried again on Windows, for at most `RETRY_SECONDS`, before the
failure is raised as it was met; on macOS and Linux each is made once, as it
always was. Every text file is written with Unix line endings on every
system, and the append opens its descriptor in binary mode on Windows, so no
line ending is translated on the way to the disk.

`keep_previous` and `put_back` are for a write that may have to be taken back
when nothing more can be written: the first gives a file a second name before
a whole-file write replaces it, and the second puts the kept file back. Both
work on names alone and need no space, so the previous version can be
restored on a disk that has just filled. The story coordinator keeps the run's
state this way while a completion records itself, so a completion that cannot
finish leaves no completed status behind.

Its callers are the durable queue's entries, the inspection's three records
in a run directory — the findings record, the held record and the decisions
record — and every file the story coordinator writes whole into a run
directory: the run's state, its structured history, its retry and cost
records, the checks' records and the suite output beside them, the reports
that end a run, and the rest. Every file the coordinator copies into a run
directory — an archived attempt, a stage's baseline, the edits a check
undid — goes through `copy_file`. The coordinator's appends to the cross-run
history logs go through `append_text`. The queue passes its own temporary
prefix, its own suffix and its sorted key order, so an entry is written byte
for byte as it was before the write moved here.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from operating_system import WINDOWS, resolve

#: The suffix a temporary carries until it is replaced into place. No reader
#: of a directory these records live in reads a name ending this way.
PARTIAL_SUFFIX = ".partial"

#: How long, in seconds, a replace, link or unlink Windows refuses because
#: another program holds the file open is tried again before the refusal is
#: raised. It bounds a wait for another program to let go of a file.
RETRY_SECONDS = 5.0

#: How long, in seconds, a refused attempt waits before the next.
RETRY_PAUSE_SECONDS = 0.1

#: The Windows error numbers a file held open by another program is refused
#: with: access denied, a sharing violation and a lock violation.
_HELD_OPEN = (5, 32, 33)


def retried(operation, *arguments, system: str | None = None,
            sleep=time.sleep, clock=time.monotonic):
    """`operation(*arguments)`, tried again on Windows while another program holds the file.

    On macOS and Linux the operation is made once and whatever it raises is
    raised. On Windows a refusal that says another program holds the file open
    is tried again until `RETRY_SECONDS` have passed, and then raised as it
    was met; any other failure is raised at once.
    """
    if resolve(system) != WINDOWS:
        return operation(*arguments)
    deadline = clock() + RETRY_SECONDS
    while True:
        try:
            return operation(*arguments)
        except PermissionError as error:
            # Only a refusal carrying one of the held-open numbers is waited
            # out. Every real refusal of a replace, a link or an unlink on
            # Windows carries a Windows error number, so one carrying none is
            # not another program holding the file and is raised at once.
            held = getattr(error, "winerror", None) in _HELD_OPEN
            if not held or clock() >= deadline:
                raise
            sleep(RETRY_PAUSE_SECONDS)


def write_json(path: Path, value, *, prefix: str | None = None,
               suffix: str = PARTIAL_SUFFIX, sort_keys: bool = False) -> Path:
    """Write `value` as JSON to `path` through a temporary replaced into place.

    The text is the value rendered with an indent of two, keys sorted where
    `sort_keys` asks for it, and a closing newline. `prefix` begins the
    temporary's name, defaulting to a dot and the record's own name, and
    `suffix` ends it. The parent directory is made where it is missing.

    Returns the path written. Raises whatever the write met, after removing
    the temporary, so the record already at `path` is untouched.
    """
    text = json.dumps(value, indent=2, sort_keys=sort_keys) + "\n"
    return write_text(path, text, prefix=prefix, suffix=suffix)


def write_text(path: Path, text: str, *, prefix: str | None = None,
               suffix: str = PARTIAL_SUFFIX) -> Path:
    """Write `text` to `path` through a temporary replaced into place.

    The same write `write_json` makes, for text already rendered. Returns the
    path written; raises whatever the write met, after removing the temporary,
    so the file already at `path` is untouched.
    """
    return _into_place(
        path, lambda open_file: open_file.write(text),
        binary=False, prefix=prefix, suffix=suffix,
    )


def copy_file(source: Path, destination: Path, *, prefix: str | None = None,
              suffix: str = PARTIAL_SUFFIX) -> Path:
    """Copy `source` to `destination` through a temporary replaced into place.

    The same write `write_text` makes, with the bytes read from `source`: a
    copy the disk cuts off partway, or whose replace is refused, leaves
    `destination` as it was, or absent where there was none, and no
    temporary beside it. The copy keeps the source's permission bits and
    times, as `shutil.copy2` does. Returns the path written; raises whatever
    the copy met, after removing the temporary.
    """
    def copied(open_file) -> None:
        with open(source, "rb") as original:
            shutil.copyfileobj(original, open_file)

    def stamped(temporary: str) -> None:
        shutil.copystat(source, temporary)

    return _into_place(destination, copied, binary=True, prefix=prefix,
                       suffix=suffix, finish=stamped)


def _into_place(path: Path, fill, *, binary: bool, prefix: str | None,
                suffix: str, finish=None) -> Path:
    """The one temporary, flush, sync and replace every whole write goes through.

    `fill` writes the new content to the open temporary; `finish`, where
    given, is handed the temporary's path once it is complete and synced and
    before it is replaced into place. On any failure the temporary is removed
    and the error raised as it was met.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}." if prefix is None else prefix,
        suffix=suffix,
    )
    try:
        mode = ({"mode": "wb"} if binary else
                {"mode": "w", "encoding": "utf-8", "newline": "\n"})
        with os.fdopen(handle, **mode) as open_file:
            fill(open_file)
            open_file.flush()
            os.fsync(open_file.fileno())
        if finish is not None:
            finish(temporary)
        retried(os.replace, temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def append_text(path: Path, text: str) -> Path:
    """Append `text` to the file at `path`, leaving it as it was on failure.

    The file is opened for appending and never for writing, so nothing already
    in it is rewritten. Its length is read before the append; where the write
    or the sync fails, the file is cut back to that length before the error is
    raised as the operating system gave it, so a reader finds the log as it
    was and never a line cut off partway. A file absent before the append is
    removed again on failure. The bytes go straight to the descriptor, with no
    buffer that closing the file could still try to write after the cut.
    Returns the path appended to.
    """
    path = Path(path)
    existed = path.exists()
    data = text.encode("utf-8")
    # Binary on Windows, where a descriptor opened without it would write a
    # carriage return before every line ending; the flag exists nowhere else.
    descriptor = os.open(
        path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0),
        0o644)
    created_and_failed = False
    try:
        before = os.lseek(descriptor, 0, os.SEEK_END)
        try:
            written = 0
            while written < len(data):
                written += os.write(descriptor, data[written:])
            os.fsync(descriptor)
        except BaseException:
            _cut_back(path, descriptor, before)
            created_and_failed = not existed and before == 0
            raise
    finally:
        os.close(descriptor)
        # A log the failed append created is removed only once its descriptor
        # is closed: Windows refuses to remove a file that is still open, and
        # the refusal would otherwise leave an empty log behind.
        if created_and_failed:
            try:
                retried(os.unlink, path)
            except OSError:
                pass
    return path


def keep_previous(path: Path, keep: Path) -> Path:
    """Give the file at `path` a second name, `keep`, taking no space for it.

    A hard link, so the file is not copied: a later whole-file write at `path`
    puts a new file into place rather than changing the one it replaces, and
    the one it replaced stays readable under `keep`, byte for byte. A file
    already at `keep` — one a run that stopped left behind — is removed
    first. Both names must be on one filesystem. Raises what the operating
    system raised. Returns `keep`.
    """
    keep = Path(keep)
    try:
        retried(os.unlink, keep)
    except FileNotFoundError:
        pass
    retried(os.link, path, keep)
    return keep


def put_back(kept: Path, path: Path) -> None:
    """Put the file kept under `kept` back at `path`, needing no space for it.

    A replace first, which is one step. Where the replace is refused, the name
    at `path` is removed and `kept` is linked there instead: a disk that will
    not put one file into place over another still lets a name be removed and
    a file it already holds be given another, though between the two there is
    no file at `path`. `kept` is gone afterwards either way. Raises what the
    operating system raised where neither way succeeds.
    """
    kept, path = Path(kept), Path(path)
    try:
        retried(os.replace, kept, path)
    except OSError:
        try:
            retried(os.unlink, path)
        except FileNotFoundError:
            pass
        retried(os.link, kept, path)
    # A replace between two names for one file does nothing and leaves both.
    try:
        retried(os.unlink, kept)
    except FileNotFoundError:
        pass


def _cut_back(path: Path, descriptor: int, length: int) -> None:
    """Return a file a failed append touched to the length it had before.

    A file the append created is removed by the caller, once the descriptor
    is closed.
    """
    try:
        os.ftruncate(descriptor, length)
    except OSError:
        try:
            os.truncate(path, length)
        except OSError:
            pass
