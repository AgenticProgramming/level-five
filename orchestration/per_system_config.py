"""Which of a configuration key's per-system lines applies here.

A team working on more than one system may need a key to differ by system —
a test command that names an interpreter by a Windows path on Windows and a
POSIX path elsewhere, say. A key written `key@windows` takes the place of
`key` on Windows, and `key@posix` does on macOS and Linux, list keys
included; the plain key is what every system reads where no line for it
names that system.

The choice is made once, when the configuration is read, so every reader of
the loaded configuration sees one value and none of them knows a suffix
exists. A suffix naming neither system, and a suffix on a key the harness
does not read, are left in the loaded configuration exactly as written, so
the refusal of an undeclared key refuses the run naming that key — on every
system, so a developer on one system also catches a mistyped line for the
other.
"""
from __future__ import annotations

from collections.abc import Iterable

from operating_system import POSIX, WINDOWS, resolve

#: The separator between a key and the system its line is for.
SEPARATOR = "@"

#: The suffix naming each system.
SUFFIXES = {WINDOWS: "windows", POSIX: "posix"}


def split_key(key: str) -> tuple[str, str | None]:
    """A configured key's base and the suffix after its `@`, or None for none."""
    if SEPARATOR not in key:
        return key, None
    base, _, suffix = key.rpartition(SEPARATOR)
    return base, suffix


def resolve_lines(
    config: dict,
    *,
    declared: Iterable[str] | None = None,
    system: str | None = None,
) -> dict:
    """`config` with each per-system line resolved for `system`.

    A line for this system takes the place of the plain key; a line for the
    other system is dropped. A key whose suffix names neither system, and —
    where `declared` names the keys the harness reads — a suffixed key whose
    base is not among them, is kept as written, so the caller's refusal of an
    undeclared key names it. The plain keys keep the order they were written
    in, and a line that replaces one keeps that place.
    """
    system = resolve(system)
    wanted = SUFFIXES[system]
    known = set(SUFFIXES.values())
    declared = None if declared is None else set(declared)
    resolved: dict = {}
    chosen: dict = {}
    for key, value in config.items():
        base, suffix = split_key(key)
        if suffix is None:
            resolved.setdefault(key, value)
            continue
        if suffix not in known or (declared is not None and base not in declared):
            resolved[key] = value
            continue
        if suffix == wanted:
            chosen[base] = value
    for base, value in chosen.items():
        resolved[base] = value
    return resolved


def malformed(config: dict, declared: Iterable[str]) -> list[str]:
    """The per-system keys in `config` that cannot apply on any system.

    A suffix naming neither system, and a suffix on a key not in `declared`.
    """
    declared = set(declared)
    known = set(SUFFIXES.values())
    problems = []
    for key in config:
        base, suffix = split_key(key)
        if suffix is None:
            continue
        if suffix not in known:
            problems.append(key)
        elif base not in declared:
            problems.append(key)
    return problems
