"""A configured command that cannot be started is named in the reason the
harness gives, on every system, beside the system's own words.

Windows' error for a program it cannot find — "The system cannot find the
file specified" — names no program, so a reason built from the error's text
alone tells a developer that something could not start without saying what.
The suite census and the fresh clone's suite run each put the command before
the system's words, and keep those words.

Each is driven here with its start refused by an error that names no program,
as Windows' does, so the case is the Windows one on every system. The start
is refused only for the configured program; every other program, git building
the clone among them, starts as it always does.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import command_words
import story_coordinator

#: What Windows says of a program it cannot find: no program is named.
NAMES_NO_PROGRAM = "The system cannot find the file specified"


def refusing_to_start(program: str):
    """`subprocess.Popen`, refusing to start `program` as Windows refuses one
    it cannot find, and starting everything else.

    The suite is started through it directly and the census through
    `subprocess.run`, which starts its program through it too, so the one
    stand-in stands in front of both."""
    real = subprocess.Popen

    class Starts(real):
        def __init__(self, argv, *args, **kwargs):
            if [str(word) for word in argv][:1] == [program]:
                raise FileNotFoundError(2, NAMES_NO_PROGRAM)
            super().__init__(argv, *args, **kwargs)

    return Starts


def unstartable(tmp_path: Path, name: str) -> tuple[str, str]:
    """A program nothing was written at, and a configured command naming it."""
    program = str(tmp_path / "no-such-program" / name)
    return program, command_words.join([program, "tests/"])


def the_systems_words() -> str:
    """The system's own words for the refusal, which name no program."""
    return str(FileNotFoundError(2, NAMES_NO_PROGRAM))


def test_a_census_command_that_cannot_start_is_named_beside_the_systems_words(
        tmp_path, monkeypatch):
    program, command = unstartable(tmp_path, "census")
    monkeypatch.setattr(subprocess, "Popen", refusing_to_start(program))

    counted, reason = story_coordinator._take_census(
        command, tmp_path, "in the clone")

    assert counted is None
    # The case is the one where the system's words name nothing to look at.
    assert program not in the_systems_words()
    assert command in reason, reason
    assert the_systems_words() in reason, reason


def test_a_suite_command_that_cannot_start_in_the_clone_is_named_beside_the_systems_words(
        target_root, tmp_path, monkeypatch):
    program, command = unstartable(tmp_path, "suite")
    monkeypatch.setattr(subprocess, "Popen", refusing_to_start(program))

    result = story_coordinator.run_clean_clone(
        target_root, command, None, tmp_path / "scratch")

    assert result.ran is False
    assert program not in the_systems_words()
    # The command named is the command as it was configured and recorded.
    assert result.command == command
    assert command in result.reason, result.reason
    assert the_systems_words() in result.reason, result.reason
