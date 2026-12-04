"""The GitLab CLI is found by the one rule the GitHub CLI is found by.

The override variable names the command on every system, split by that
system's own rules. Without it, on macOS and Linux it is the bare program
name, looked up on PATH when it is started; on Windows it is a program found
on PATH alone, never in the current directory, and a batch file found there
is refused naming it, with the guidance for installing glab. glab is found
through the one lookup gh is found through.

What only Windows does is driven on every system by naming the system to the
lookup, with empty files standing in for programs.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import command_words
import launching
from operating_system import POSIX, WINDOWS

EXE = launching.PROGRAM_SUFFIXES[0]


def a_program(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / name
    program.write_bytes(b"")
    return program


@pytest.mark.parametrize("system", [POSIX, WINDOWS])
def test_the_override_names_glab_on_each_system_split_by_that_systems_rules(
        system, tmp_path):
    program = a_program(tmp_path / "xyzzy tools", f"xyzzy-glab{EXE}")
    words = [str(program), r"C:\xyzzy\fake glab.py", "--flag"]
    named = command_words.join(words, system=system)
    assert launching.glab_command(system=system, environ={
        launching.GLAB_COMMAND_VARIABLE: named, "PATH": ""}) == words


def test_the_gh_override_does_not_name_glab(tmp_path):
    """Each program answers to its own variable: the control is the override
    above, which does."""
    program = a_program(tmp_path / "bin", f"xyzzy-gh{EXE}")
    assert launching.glab_command(system=POSIX, environ={
        launching.GH_COMMAND_VARIABLE: str(program), "PATH": ""}) == [launching.GLAB]


def test_on_posix_without_the_override_glab_is_the_bare_program_name(tmp_path):
    assert launching.glab_command(system=POSIX, environ={"PATH": str(tmp_path)}) == [
        launching.GLAB]


def test_on_windows_glab_is_the_program_found_on_path(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    program = a_program(tmp_path / "bin", f"{launching.GLAB}{EXE}")
    environ = {"PATH": f"{empty};{program.parent}"}
    assert launching.glab_command(system=WINDOWS, environ=environ) == [str(program)]


def test_on_windows_a_glab_in_the_current_directory_is_never_started(
        tmp_path, monkeypatch):
    here = tmp_path / "repository"
    a_program(here, f"{launching.GLAB}{EXE}")
    monkeypatch.chdir(here)
    elsewhere = tmp_path / "bin"
    elsewhere.mkdir()
    for path in (f"{elsewhere}", f".;{elsewhere}", ""):
        with pytest.raises(launching.ProgramUnavailable) as refused:
            launching.glab_command(system=WINDOWS, environ={"PATH": path})
        assert launching.GLAB_GUIDANCE in str(refused.value)
    # The control: the same program, on PATH, is found, so the refusals above
    # are the current directory being left out rather than a program the
    # lookup cannot recognise.
    assert launching.glab_command(system=WINDOWS, environ={"PATH": str(here)}) == [
        str(here / f"{launching.GLAB}{EXE}")]


@pytest.mark.parametrize("suffix", launching.BATCH_SUFFIXES)
def test_on_windows_a_batch_file_found_for_glab_is_refused_naming_it(suffix, tmp_path):
    launcher = a_program(tmp_path / "launchers", f"{launching.GLAB}{suffix}")
    for environ in ({"PATH": str(launcher.parent)},
                    {launching.GLAB_COMMAND_VARIABLE: str(launcher), "PATH": ""}):
        with pytest.raises(launching.ProgramUnavailable) as refused:
            launching.glab_command(system=WINDOWS, environ=environ)
        assert str(launcher) in str(refused.value)
        assert launching.GLAB_GUIDANCE in str(refused.value)
    # The control: a program beside the batch file is found, so the refusal
    # is the batch file's and not a directory the lookup does not read.
    program = a_program(launcher.parent, f"{launching.GLAB}{EXE}")
    assert launching.glab_command(system=WINDOWS, environ={
        "PATH": str(launcher.parent)}) == [str(program)]


def test_glab_gh_and_claude_code_are_found_through_one_lookup(monkeypatch):
    asked = []

    def lookup(program, variable, **rest):
        asked.append((program, variable, rest["system"], rest["environ"]))
        return [f"found-{program}"]

    monkeypatch.setattr(launching, "program_command", lookup)
    environ = {"PATH": "xyzzy-path"}
    assert launching.glab_command(system=WINDOWS, environ=environ) == [
        f"found-{launching.GLAB}"]
    assert launching.gh_command(system=WINDOWS, environ=environ) == [
        f"found-{launching.GH}"]
    assert asked == [
        (launching.GLAB, launching.GLAB_COMMAND_VARIABLE, WINDOWS, environ),
        (launching.GH, launching.GH_COMMAND_VARIABLE, WINDOWS, environ)]
