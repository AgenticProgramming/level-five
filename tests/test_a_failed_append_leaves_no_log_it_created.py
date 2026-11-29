"""An append that fails on a log that did not exist leaves no log behind, on
every system.

The append cuts a log back to the length it had when its write fails, and a
log it created is removed again. That removal used to be made while the log's
descriptor was still open, which Windows refuses; the refusal was swallowed
and an empty log was left behind. The log is now removed once its descriptor
is closed. The refusal Windows makes is stood in for here: removing the log
while it is open is refused, as Windows refuses it.
"""
from __future__ import annotations

import errno
import os
from pathlib import Path

import pytest

import atomic_write

#: What the disk says partway through the append.
NO_SPACE = "No space left on device"


def failing_appends(monkeypatch, log: Path) -> list[str]:
    """The append's write failing as a full disk fails it, and removing `log`
    refused while it is open, as Windows refuses it; what was done, in order."""
    real_open, real_write = os.open, os.write
    real_close, real_unlink = os.close, os.unlink
    opened: set[int] = set()
    done: list[str] = []

    def open_(path, *args, **kwargs):
        descriptor = real_open(path, *args, **kwargs)
        if Path(path) == log:
            opened.add(descriptor)
        return descriptor

    def write(descriptor, data):
        if descriptor in opened:
            raise OSError(errno.ENOSPC, NO_SPACE)
        return real_write(descriptor, data)

    def close(descriptor):
        if descriptor in opened:
            opened.discard(descriptor)
            done.append("close")
        return real_close(descriptor)

    def unlink(path, *args, **kwargs):
        if Path(path) == log:
            if opened:
                done.append("refused removal")
                raise PermissionError(13, "The process cannot access the file",
                                      str(path))
            done.append("removal")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_)
    monkeypatch.setattr(os, "write", write)
    monkeypatch.setattr(os, "close", close)
    monkeypatch.setattr(os, "unlink", unlink)
    return done


def test_a_failed_append_removes_the_log_it_created_once_the_log_is_closed(
        tmp_path, monkeypatch):
    log = tmp_path / "events.log"
    done = failing_appends(monkeypatch, log)

    with pytest.raises(OSError, match=NO_SPACE):
        atomic_write.append_text(log, "a line\n")

    assert done == ["close", "removal"]
    assert not log.exists()


def test_a_failed_append_to_a_log_that_existed_leaves_it_as_it_was(tmp_path, monkeypatch):
    # The control for that absence: the same failure on a log that was there
    # before leaves it, where the check above looks.
    log = tmp_path / "events.log"
    log.write_text("an earlier line\n", encoding="utf-8")
    done = failing_appends(monkeypatch, log)

    with pytest.raises(OSError, match=NO_SPACE):
        atomic_write.append_text(log, "a line\n")

    assert done == ["close"]
    assert log.read_text(encoding="utf-8") == "an earlier line\n"
