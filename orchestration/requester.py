"""Who asked for a run or a planning session, and where that answer came from.

A run and a planning session each record the person they were started for, so
that a reader — `l5-status`, a phone app watching the harness, a developer
reading the committed history — can say whose work it is. On a machine shared
between people, or one a backend starts work on for somebody else, git's
configured identity is the machine owner's, so reading git alone would credit
the work to the wrong person. Whoever starts `l5-run` or `l5-plan` can therefore
name the person they act for with `OPTION`; without it the target repository's
git identity is read; and where git names nobody, that is recorded and the work
goes on. Every record says which of the three it was, so an identity someone
stated is told apart from one read off the machine.

The identity is attribution and nothing more. It is self-declared rather than
authenticated, nothing decides anything from it, and a given identity is held
to one rule only: that it be printable text on one line. Nothing here refuses a
run or a session for lacking one.

This module is imported by the coordinator and by `plan_mandate`, which is
why the reader of git's identity lives here: `plan_mandate` imports the
coordinator, so the coordinator could not import `plan_mandate` without a cycle.
The approval's own use of git's identity — naming who conferred a mandate, and
refusing to stamp a plan when git names nobody — is `plan_mandate.confer`'s, and
the reader here refuses nothing.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

import git_process

#: The option `l5-run` and `l5-plan` both take to name the person a run or a
#: planning session is asked for, spelled once here for both.
OPTION = "--requested-by"

#: Where a recorded identity came from: given with `OPTION`, read from the
#: target repository's git configuration, or neither, because nothing was
#: given and git names nobody. A record carrying no source at all predates the
#: record, and reads as not recorded — never as `NONE`.
SUPPLIED = "supplied"
GIT = "git"
NONE = "none"

#: The characters `str.splitlines` breaks a line at, which is what a line
#: break means for a given identity: each would split one record across lines.
LINE_BREAKS = frozenset("\n\r\v\f\x1c\x1d\x1e\x85  ")


@dataclass(frozen=True)
class Requester:
    """Who asked, and where that answer came from.

    `identity` is the empty string exactly where `source` is `NONE`. One is
    resolved once per process, and every record that process writes takes it
    from that one value, so two records of one process cannot disagree.
    """

    identity: str
    source: str


def git_identity(target_root: Path) -> str:
    """The target repository's own configured git identity.

    The person the harness records is the person git would record for a
    commit made there, in the "Name <email>" form where git gives both, and
    the one it gives where it gives only one. An identity git cannot answer
    for is the empty string, and this reader refuses nothing: what an empty
    answer means is its caller's to decide. The mandate stamp refuses on it,
    because a block resolving to a human nobody named is worse than no block;
    a run or a planning session records that no identity was given and goes on.
    """
    name = _configured(target_root, "user.name")
    email = _configured(target_root, "user.email")
    if name and email:
        return f"{name} <{email}>"
    return name or email


def _configured(target_root: Path, key: str) -> str:
    """The value git's configuration gives `key`, or "" where git gives none."""
    finished = git_process.git(target_root, "config", key)
    return finished.stdout.strip() if finished.returncode == 0 else ""


def given_problem(given: str) -> str:
    """Why an identity given with `OPTION` cannot be recorded, or "" where it can.

    It is judged as it will be recorded, with its surrounding whitespace gone.
    A blank one is refused rather than taken as absent, because falling back to
    git would credit whoever owns the machine. One holding a line break or
    another control character would break the one line it is recorded on, and
    one holding text that cannot be written as UTF-8 — a byte the command line
    carried that is not UTF-8 — cannot be written to a record at all. Nothing
    else about it is judged: it need not have the "Name <email>" form, and it
    is never checked against anything.
    """
    value = given.strip()
    if not value:
        return f"the identity given with {OPTION} is blank"
    shown = ascii(value)
    if any(character in LINE_BREAKS for character in value):
        return f"the identity given with {OPTION}, {shown}, holds a line break"
    if any(unicodedata.category(character) == "Cc" for character in value):
        return (
            f"the identity given with {OPTION}, {shown}, holds a control "
            f"character"
        )
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return (
            f"the identity given with {OPTION}, {shown}, holds text that "
            f"cannot be written as UTF-8"
        )
    return ""


def refusal(process: str, problem: str, nothing: str) -> tuple[str, list[str], str]:
    """The header, problems and guidance a refusal of a given identity prints.

    Composed once for both commands and handed to the coordinator's shared
    refusal; `nothing` is the caller's sentence saying what it did not do.
    """
    return (
        f"{process}: the person this is asked for cannot be recorded:",
        [problem],
        f"Give {OPTION} printable text on one line, such as \"Ada Lovelace "
        f"<ada@example.com>\", or leave it off to have the repository's git "
        f"identity recorded. {nothing}",
    )


def resolve(given: str | None, target_root: Path) -> Requester:
    """Who asked: the identity given, else git's, else none, with its source.

    `given` is the value `OPTION` carried, or None where it was not given; a
    value given is recorded as given, its surrounding whitespace gone, and is
    assumed to have passed `given_problem` already. Where none was given, the
    target repository's git identity is read, and where git names nobody the
    answer is that no identity was given. A git that cannot be started raises
    as every other git question the caller asks would.
    """
    if given is not None:
        return Requester(given.strip(), SUPPLIED)
    found = git_identity(target_root)
    if found:
        return Requester(found, GIT)
    return Requester("", NONE)
