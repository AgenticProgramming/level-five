"""A configured command whose program is named by a relative path is started
from the working directory the harness gives it, on every system.

macOS and Linux find a program named by a relative path from the child's
working directory. Windows looks for it beside the harness instead, so a
runner such as `toolchain/run-suite.cmd` or `.venv/Scripts/python.exe` was not
found in the clone it was configured for. `launching.started_from` writes such
a first word beneath the working directory on Windows and leaves every word
unchanged on macOS and Linux, and every place the harness starts a configured
command with a working directory puts its words through it: `process_tree`'s
start, which the bounded runs share, and the fresh clone's suite run and the
census, which start their commands themselves. What is recorded is the command
as it was configured.

An agent's start is not a configured command. Its program was looked up by
`launching.claude_command()` before the run began, and what is started must be
what was looked up, so on Windows `process_tree.start_agent` starts the agent
in a job of its own with its words left as the lookup answered them, relative
first word included.

The decision is tested on every system by naming the system to `launching`.
The sites are watched putting their words through it, and the census and the
clone each start a relative program for real, which on Windows is the case
that failed.
"""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

import pytest

import command_words
import conftest
import launching
import process_tree
import story_coordinator
from operating_system import POSIX, WINDOWS

#: A Windows working directory a command is started from.
WORKING = r"C:\work\clone"

#: First words naming a program by a path relative to the working directory.
RELATIVE_PROGRAMS = {
    "a path written with forward slashes": "toolchain/run-suite.cmd",
    "a path written with backslashes": r".venv\Scripts\python.exe",
    "a path opening with the current directory": "./toolchain/run-suite.cmd",
    "a program in the current directory, named as there": "./run-suite.cmd",
}

#: First words Windows' own lookup already reads as the person meant them.
LEFT_TO_THE_SYSTEM = {
    "a bare name, found on PATH": "python",
    "a path with a drive and a root": r"C:\Python310\python.exe",
    "a rooted path with no drive": r"\Python310\python.exe",
    "a path relative to a drive's own directory": "C:python.exe",
    "a share": r"\\server\share\run-suite.cmd",
}


@pytest.mark.parametrize("name", sorted(RELATIVE_PROGRAMS))
def test_on_windows_a_relative_program_is_written_beneath_the_working_directory(name):
    program = RELATIVE_PROGRAMS[name]
    started = launching.started_from([program, "tests/", "-q"], WORKING,
                                     system=WINDOWS)
    assert started == [str(PureWindowsPath(WORKING) / PureWindowsPath(program)),
                       "tests/", "-q"]


@pytest.mark.parametrize("name", sorted(LEFT_TO_THE_SYSTEM))
def test_on_windows_a_program_the_system_finds_as_meant_is_left_as_written(name):
    words = [LEFT_TO_THE_SYSTEM[name], "tests/"]
    assert launching.started_from(words, WORKING, system=WINDOWS) == words


def test_on_windows_a_command_given_no_working_directory_is_left_as_written():
    words = [RELATIVE_PROGRAMS["a path written with forward slashes"], "tests/"]
    assert launching.started_from(words, None, system=WINDOWS) == words


@pytest.mark.parametrize("program", [*RELATIVE_PROGRAMS.values(),
                                     *LEFT_TO_THE_SYSTEM.values()])
def test_on_posix_every_word_is_left_as_written(program):
    words = [program, "tests/"]
    assert launching.started_from(words, "/work/clone", system=POSIX) == words


class Recorded:
    """A stand-in for a started process, keeping the words it was started with."""

    def __init__(self, argv, **options):
        self.argv, self.options = argv, options


def test_the_shared_start_writes_a_relative_program_beneath_its_working_directory(
        monkeypatch):
    # Every bounded run goes through this start: a target's configured
    # command, a remote git command and the runner's version question alike.
    monkeypatch.setattr(process_tree, "_assign_job", lambda process: None)
    program = RELATIVE_PROGRAMS["a path written with forward slashes"]
    on_windows = process_tree.start([program, "tests/"], system=WINDOWS,
                                    popen=Recorded, cwd=WORKING)
    assert on_windows.argv == [str(PureWindowsPath(WORKING) / program), "tests/"]
    on_posix = process_tree.start([program, "tests/"], system=POSIX,
                                  popen=Recorded, cwd="/work/clone")
    assert on_posix.argv == [program, "tests/"]


@pytest.mark.parametrize("name", sorted(RELATIVE_PROGRAMS))
def test_on_windows_an_agent_is_started_with_the_words_its_lookup_answered(
        name, monkeypatch):
    assigned = []
    monkeypatch.setattr(process_tree, "_assign_job", assigned.append)
    program = RELATIVE_PROGRAMS[name]

    agent = process_tree.start_agent([program, "-p"], system=WINDOWS,
                                     popen=Recorded, cwd=WORKING)

    # The words are the lookup's, and the directory is handed over as given.
    assert agent.argv == [program, "-p"]
    assert agent.options["cwd"] == WORKING
    # The agent is still started in a job of its own.
    assert assigned == [agent]
    # The control: the shared start, given the same words and directory, does
    # write the program beneath it, so the words above are ones the rewrite
    # would have changed had the agent's start gone through it.
    configured = process_tree.start([program, "-p"], system=WINDOWS,
                                    popen=Recorded, cwd=WORKING)
    assert configured.argv == [
        str(PureWindowsPath(WORKING) / PureWindowsPath(program)), "-p"]


def watching_the_words(monkeypatch) -> list[tuple[list[str], Path]]:
    """Every set of words handed to `launching.started_from`, with its directory.

    The words are answered exactly as before, for the running system.
    """
    seen: list[tuple[list[str], Path]] = []
    real = launching.started_from

    def started_from(argv, cwd, *, system=None):
        seen.append(([str(word) for word in argv], cwd))
        return real(argv, cwd, system=system)

    monkeypatch.setattr(launching, "started_from", started_from)
    return seen


def a_relative_program(root: Path, name: str, body: str) -> str:
    """A program written beneath `root`, as a path relative to it.

    A shell-script fake, started as one word: on Windows the command script
    `conftest.shell_program` writes beside it, which is the program a target
    configures there.
    """
    script = root / "toolchain" / name
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    script.chmod(0o755)
    return conftest.shell_program(script).relative_to(root).as_posix()


def test_the_census_starts_a_relative_program_from_the_directory_it_runs_in(
        tmp_path, monkeypatch):
    program = a_relative_program(tmp_path, "census", "echo '{\"tests\": 3}'\n")
    seen = watching_the_words(monkeypatch)

    counted, reason = story_coordinator._take_census(
        command_words.join([program]), tmp_path, "here")

    assert (counted, reason) == ({"tests": 3}, "")
    assert ([program], tmp_path) in seen, seen


def test_the_fresh_clone_starts_a_relative_runner_from_the_clone(
        target_root, tmp_path, monkeypatch):
    program = a_relative_program(target_root, "run-suite", "echo ran \"$@\"\n")
    conftest.commit_setup(target_root, "a runner the suite command names")
    command = command_words.join([program, "tests/"])
    seen = watching_the_words(monkeypatch)
    scratch = tmp_path / "scratch"

    result = story_coordinator.run_clean_clone(target_root, command, None, scratch)

    assert result.ran is True, result.reason
    assert result.exit_code == 0
    # The command recorded is the command as configured.
    assert (result.command, result.runner) == (command, program)
    assert ([program, "tests/"], scratch / "clone") in seen, seen
