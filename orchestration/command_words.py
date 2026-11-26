"""Splitting a configured command into words, and joining words back.

A target configures commands as single strings — its test command, its
census command, its tracker commands — and the harness runs each as a list of
words, with no shell between it and the program. Which words a string stands
for is the system's question: on macOS and Linux a shell would split it by
POSIX rules, which `shlex` implements; on Windows a program splits its own
command line by the rules the Microsoft C runtime and `CommandLineToArgvW`
share, under which a backslash is an ordinary character except before a
double quote. Splitting a Windows path by POSIX rules eats its backslashes,
which is why the choice is made here rather than at each call site.

Joining is the inverse, used where a command is recorded or printed: by
`shlex.join` on POSIX, and by `subprocess.list2cmdline` — the joining the
Windows half of `subprocess` itself uses — on Windows, so a recorded command
splits back into the words it was joined from on the system it was recorded
on.

The Windows rules are written out here rather than asked of the operating
system, so they can be exercised on any system by naming Windows.
"""
from __future__ import annotations

import shlex
import subprocess
from collections.abc import Iterable

from operating_system import WINDOWS, resolve

_WHITESPACE = " \t"


def split(command: str, *, system: str | None = None) -> list[str]:
    """The words `command` stands for on `system`.

    On POSIX an unterminated quote raises `ValueError`, as `shlex.split`
    always has, and every caller already treats that as a command that cannot
    be split. On Windows nothing raises: an unterminated quote runs to the end
    of the line, which is what a Windows program reading the same line does.
    """
    if resolve(system) == WINDOWS:
        return _split_windows(command)
    return shlex.split(command)


def join(words: Iterable[str], *, system: str | None = None) -> str:
    """`words` joined into one command string that splits back into them."""
    words = list(words)
    if resolve(system) == WINDOWS:
        return subprocess.list2cmdline(words)
    return shlex.join(words)


def _split_windows(command: str) -> list[str]:
    """Split a command line by the Windows C runtime's rules.

    The first word is the program name and takes no escapes: it runs to the
    next whitespace, or, where it opens with a double quote, to the next
    double quote. Every later word follows the argument rules: whitespace
    separates words outside quotes; 2n backslashes followed by a double quote
    give n backslashes and the quote opens or closes a quoted run; 2n+1
    backslashes followed by a double quote give n backslashes and a literal
    quote; backslashes not followed by a quote are literal; and inside a
    quoted run a doubled quote gives one literal quote.
    """
    words: list[str] = []
    index = 0
    length = len(command)
    while index < length and command[index] in _WHITESPACE:
        index += 1
    if index >= length:
        return words
    # The program name.
    if command[index] == '"':
        end = command.find('"', index + 1)
        if end == -1:
            words.append(command[index + 1:])
            return words
        words.append(command[index + 1:end])
        index = end + 1
        # Anything glued to the closing quote belongs to the same word.
        start = index
        while index < length and command[index] not in _WHITESPACE:
            index += 1
        if index > start:
            words[-1] += command[start:index]
    else:
        start = index
        while index < length and command[index] not in _WHITESPACE:
            index += 1
        words.append(command[start:index])
    # The arguments.
    while True:
        while index < length and command[index] in _WHITESPACE:
            index += 1
        if index >= length:
            return words
        word: list[str] = []
        quoted = False
        while index < length:
            character = command[index]
            if character == "\\":
                run = index
                while index < length and command[index] == "\\":
                    index += 1
                count = index - run
                if index < length and command[index] == '"':
                    word.append("\\" * (count // 2))
                    if count % 2:
                        word.append('"')
                        index += 1
                    # An even run leaves the quote for the branch below.
                else:
                    word.append("\\" * count)
                continue
            if character == '"':
                if quoted and index + 1 < length and command[index + 1] == '"':
                    word.append('"')
                    index += 2
                    continue
                quoted = not quoted
                index += 1
                continue
            if character in _WHITESPACE and not quoted:
                break
            word.append(character)
            index += 1
        words.append("".join(word))
