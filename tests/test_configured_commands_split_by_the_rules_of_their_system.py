"""A configured command splits into the words its own system would hand the
program, and a recorded or printed command joins back by the same rules.

A target writes its test command, its census command and its tracker
commands as single strings, and the harness runs each as a list of words with
no shell between. On macOS and Linux those words are the ones a POSIX shell
would make, which is `shlex` and was always the harness's split. On Windows
they are the ones a Windows program makes of its own command line, under
which a backslash is an ordinary character except before a double quote — so
a Windows path survives, where the POSIX split eats its backslashes.

Every case here names the system to `command_words`, so the Windows rules run
on every machine. Each expected list is worked out by hand from the rules for
that input: the program name takes no escapes; 2n backslashes before a quote
give n and the quote opens or closes a run; 2n+1 give n and a literal quote;
backslashes before anything else are literal; a doubled quote inside a run is
one quote.
"""
from __future__ import annotations

import shlex
import subprocess

import pytest

import command_words
import operating_system
from operating_system import POSIX, WINDOWS

WINDOWS_SPLITS = [
    (r"C:\tools\python.exe -m pytest tests\ -q",
     [r"C:\tools\python.exe", "-m", "pytest", "tests\\", "-q"]),
    (r'"C:\Program Files\Git\bin\bash.exe" .harness\scripts\github.sh sync',
     [r"C:\Program Files\Git\bin\bash.exe", r".harness\scripts\github.sh", "sync"]),
    (r'run "a b" c', ["run", "a b", "c"]),
    (r'run a\\\"b', ["run", 'a\\"b']),
    (r'run "a\\" b', ["run", "a\\", "b"]),
    (r'run a\\b', ["run", r"a\\b"]),
    (r'run "say ""hi"""', ["run", 'say "hi"']),
    ("  run\t\tx  ", ["run", "x"]),
    ('run "unterminated quote', ["run", "unterminated quote"]),
    ("", []),
]


@pytest.mark.parametrize("command,words", WINDOWS_SPLITS)
def test_a_command_splits_by_the_windows_rules_when_windows_is_named(command, words):
    assert command_words.split(command, system=WINDOWS) == words


def test_a_windows_path_keeps_its_backslashes_only_under_the_windows_rules():
    command = r"C:\venv\Scripts\python.exe -m pytest tests\unit"
    assert command_words.split(command, system=WINDOWS)[0] == r"C:\venv\Scripts\python.exe"
    # The control: the same line split by POSIX rules loses them, which is
    # what the Windows half exists to prevent.
    assert command_words.split(command, system=POSIX)[0] == r"C:venvScriptspython.exe"


POSIX_COMMANDS = [
    ".venv/bin/python -m pytest tests/ -q -n auto",
    "bash .harness/scripts/github.sh 'sync' \"two words\"",
    r"printf a\ b",
    "",
]


@pytest.mark.parametrize("command", POSIX_COMMANDS)
def test_a_command_splits_on_posix_exactly_as_shlex_always_split_it(command):
    assert command_words.split(command, system=POSIX) == shlex.split(command)


def test_an_unterminated_quote_still_raises_on_posix():
    # Every caller treats this as a command that cannot be split, as it always
    # did; Windows reads the quote as running to the end of the line instead.
    with pytest.raises(ValueError):
        command_words.split("run 'unterminated", system=POSIX)
    assert command_words.split("run 'unterminated", system=WINDOWS) == ["run", "'unterminated"]


ROUND_TRIPS = [
    [r"C:\Program Files\Python310\python.exe", "-m", "pytest", r"tests\a b", "-q"],
    [r"C:\tools\run.exe", 'say "hi"', "trailing\\", "\\\\server\\share", ""],
    ["prog", "a\\\\\"b", "tab\there", "plain"],
]


@pytest.mark.parametrize("words", ROUND_TRIPS)
def test_a_command_joined_on_windows_splits_back_into_its_words(words):
    joined = command_words.join(words, system=WINDOWS)
    assert joined == subprocess.list2cmdline(words)
    assert command_words.split(joined, system=WINDOWS) == words


@pytest.mark.parametrize("words", [
    [".venv/bin/python", "-m", "pytest", "tests/a b", "-q"],
    ["bash", "it's", "$HOME", ""],
])
def test_a_command_joined_on_posix_is_shlex_join_and_splits_back(words):
    joined = command_words.join(words, system=POSIX)
    assert joined == shlex.join(words)
    assert command_words.split(joined, system=POSIX) == words


def test_the_running_system_is_the_default(monkeypatch):
    # The decision of which half runs is the layer's, read from the system the
    # layer reports: told it is on Windows, the module splits by Windows rules
    # with no system named, and told it is on POSIX, by POSIX rules.
    command = r"C:\a\b.exe c\d"
    monkeypatch.setattr(operating_system, "running", lambda: WINDOWS)
    assert command_words.split(command) == [r"C:\a\b.exe", r"c\d"]
    monkeypatch.setattr(operating_system, "running", lambda: POSIX)
    assert command_words.split(command) == shlex.split(command)


def test_a_system_the_layer_does_not_know_is_refused():
    with pytest.raises(ValueError):
        command_words.split("run", system="beos")
