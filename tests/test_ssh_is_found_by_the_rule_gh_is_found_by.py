"""The OpenSSH client is found by the one rule the GitHub and GitLab CLIs are found by.

Both tracker adapters ask ssh which server a push address's host stands for,
so ssh is a program the harness starts on a target's behalf, and it is found
the way gh and glab are. Its own variable names the command on every system,
split by that system's own rules, and no other program's variable names it.
Without it, on macOS and Linux it is the bare program name, looked up on PATH
when it is started; on Windows it is a program found on PATH alone, never in
the current directory, and a batch file found there is refused naming it, with
the guidance for installing an OpenSSH client. ssh is found through the one
lookup gh and glab are found through.

What only Windows does is driven on every system by naming the system to the
lookup, with empty files standing in for programs.
"""
from __future__ import annotations

import pytest

import command_words
import launching
from conftest import a_program
from operating_system import POSIX, WINDOWS

EXE = launching.PROGRAM_SUFFIXES[0]


@pytest.mark.parametrize("system", [POSIX, WINDOWS])
def test_the_override_names_ssh_on_each_system_split_by_that_systems_rules(
        system, tmp_path):
    program = a_program(tmp_path / "xyzzy tools", f"xyzzy-ssh{EXE}")
    words = [str(program), r"C:\xyzzy\fake ssh.py", "--flag"]
    named = command_words.join(words, system=system)
    assert launching.ssh_command(system=system, environ={
        launching.SSH_COMMAND_VARIABLE: named, "PATH": ""}) == words


@pytest.mark.parametrize("variable", [launching.GH_COMMAND_VARIABLE,
                                      launching.GLAB_COMMAND_VARIABLE])
def test_neither_the_gh_nor_the_glab_override_names_ssh(variable, tmp_path):
    """Each program answers to its own variable. The control is the same
    program named in ssh's own variable, which ssh is then started as. The
    program is named by the rules of the system the lookup is told it is on,
    so a path with backslashes, as every path on Windows has, survives the
    split."""
    program = a_program(tmp_path / "bin", f"xyzzy-tool{EXE}")
    named = command_words.join([str(program)], system=POSIX)
    assert launching.ssh_command(system=POSIX, environ={
        variable: named, "PATH": ""}) == [launching.SSH]
    assert launching.ssh_command(system=POSIX, environ={
        launching.SSH_COMMAND_VARIABLE: named, "PATH": ""}) == [str(program)]


def test_the_ssh_override_names_neither_gh_nor_glab(tmp_path):
    """The same separation from the other side: ssh's variable starts neither
    of the tools the adapters reach their trackers with. The control is ssh,
    which the same environment does start as that program."""
    program = a_program(tmp_path / "bin", f"xyzzy-ssh{EXE}")
    environ = {launching.SSH_COMMAND_VARIABLE: command_words.join(
        [str(program)], system=POSIX), "PATH": ""}
    assert launching.gh_command(system=POSIX, environ=environ) == [launching.GH]
    assert launching.glab_command(system=POSIX, environ=environ) == [launching.GLAB]
    assert launching.ssh_command(system=POSIX, environ=environ) == [str(program)]


def test_on_posix_without_the_override_ssh_is_the_bare_program_name(tmp_path):
    assert launching.ssh_command(system=POSIX, environ={"PATH": str(tmp_path)}) == [
        launching.SSH]


def test_on_windows_ssh_is_the_program_found_on_path(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    program = a_program(tmp_path / "OpenSSH", f"{launching.SSH}{EXE}")
    environ = {"PATH": f"{empty};{program.parent}"}
    assert launching.ssh_command(system=WINDOWS, environ=environ) == [str(program)]


def test_on_windows_an_ssh_in_the_current_directory_is_never_started(
        tmp_path, monkeypatch):
    here = tmp_path / "repository"
    a_program(here, f"{launching.SSH}{EXE}")
    monkeypatch.chdir(here)
    elsewhere = tmp_path / "bin"
    elsewhere.mkdir()
    for path in (f"{elsewhere}", f".;{elsewhere}", ""):
        with pytest.raises(launching.ProgramUnavailable) as refused:
            launching.ssh_command(system=WINDOWS, environ={"PATH": path})
        assert launching.SSH_GUIDANCE in str(refused.value)
    # The control: the same program, on PATH, is found, so the refusals above
    # are the current directory being left out rather than a program the
    # lookup cannot recognise.
    assert launching.ssh_command(system=WINDOWS, environ={"PATH": str(here)}) == [
        str(here / f"{launching.SSH}{EXE}")]


@pytest.mark.parametrize("suffix", launching.BATCH_SUFFIXES)
def test_on_windows_a_batch_file_found_for_ssh_is_refused_naming_it(suffix, tmp_path):
    launcher = a_program(tmp_path / "launchers", f"{launching.SSH}{suffix}")
    for environ in ({"PATH": str(launcher.parent)},
                    {launching.SSH_COMMAND_VARIABLE: str(launcher), "PATH": ""}):
        with pytest.raises(launching.ProgramUnavailable) as refused:
            launching.ssh_command(system=WINDOWS, environ=environ)
        assert str(launcher) in str(refused.value)
        assert launching.SSH_GUIDANCE in str(refused.value)
    # The control: a program beside the batch file is found, so the refusal
    # is the batch file's and not a directory the lookup does not read.
    program = a_program(launcher.parent, f"{launching.SSH}{EXE}")
    assert launching.ssh_command(system=WINDOWS, environ={
        "PATH": str(launcher.parent)}) == [str(program)]


def test_ssh_glab_and_gh_are_found_through_one_lookup(monkeypatch):
    asked = []

    def lookup(program, variable, **rest):
        asked.append((program, variable, rest["system"], rest["environ"]))
        return [f"found-{program}"]

    monkeypatch.setattr(launching, "program_command", lookup)
    environ = {"PATH": "xyzzy-path"}
    assert launching.ssh_command(system=WINDOWS, environ=environ) == [
        f"found-{launching.SSH}"]
    assert launching.glab_command(system=WINDOWS, environ=environ) == [
        f"found-{launching.GLAB}"]
    assert launching.gh_command(system=WINDOWS, environ=environ) == [
        f"found-{launching.GH}"]
    assert asked == [
        (launching.SSH, launching.SSH_COMMAND_VARIABLE, WINDOWS, environ),
        (launching.GLAB, launching.GLAB_COMMAND_VARIABLE, WINDOWS, environ),
        (launching.GH, launching.GH_COMMAND_VARIABLE, WINDOWS, environ)]
