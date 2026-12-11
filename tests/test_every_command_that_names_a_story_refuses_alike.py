"""Independent validation for story-313 (brief #522, folding in #484): every
command that is given a story refuses what does not name one in the same words.

`l5-run`, `l5-status`, `l5-plan --resume` and `l5-watch` each take a brief key,
or `--story` and a story number or id. Each had, or would have had, its own
copy of the steps from what was typed to a story, and the copies disagreed:
`l5-status` refused a malformed name with a usage message and status 2, where
`l5-run` said what was wrong and exited 1, and 2 from `l5-run` already means
that a run escalated. The steps are one function now. Written from the story's
acceptance criteria rather than from the implementation:

  * **malformed** — a key given together with `--story`, in either order, and
    a `--story` value that is neither a number nor an id, put to each command
    with no terminal, so each refuses before it could ask anything;
  * **well formed and naming no one story** — a key no story here recorded and
    a key two recorded, put to each command at a terminal, which going back to
    a planning session needs before it looks a key up.

Each command is started as a person starts it, in one repository, and what
the commands say is compared once each one's own name at its head is taken
off: so the comparison is of the words, and a command that had not said its
own name would fail it. Nothing in the repository changes.

What each command does with a name that does name a story is its own
module's subject; here one that does is put to `l5-status` as the control,
which answers it.

Nothing here invokes a model, sleeps or reads a clock. Each command is run to
its end under a limit whose only job is to fail one that did not refuse and
went on instead, as `l5-watch` would for good.
"""
from __future__ import annotations

import subprocess
import sys

import pytest

import conftest

from test_a_story_is_found_by_its_brief import (
    CANONICAL,
    LABEL,
    NEITHER,
    STORY_OPTION,
    a_story_with_a_run,
    on_a_local_story_branch,
)
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401
    OTHER,
    STORY,
    repository,
    snapshot,
)

SCRIPTS = conftest.HARNESS_ROOT / "scripts"

#: Every command that is given a story, with what it is started with ahead of
#: the story's name.
COMMANDS = {
    "l5-run": (),
    "l5-status": (),
    "l5-watch": (),
    "l5-plan": ("--resume",),
}

#: The limit on a command that should refuse and end. It only stops one that
#: went on instead from holding up the suite.
NEVER_ENDS = 120

#: A key no story in the repository recorded, and what each malformed name is.
UNRECORDED = "xyzzy-a-brief-no-story-recorded"
MALFORMED = {
    "a key and then --story": (CANONICAL, STORY_OPTION, STORY),
    "--story and then a key": (STORY_OPTION, STORY, CANONICAL),
    "--story and a word": (STORY_OPTION, NEITHER[0]),
    "--story and an id with more after it": (STORY_OPTION, NEITHER[-1]),
}


def started(repository, name: str, *typed: str,
            at_a_terminal: bool) -> subprocess.CompletedProcess:
    command = [sys.executable, str(SCRIPTS / name), *COMMANDS[name], *typed]
    if at_a_terminal:
        return conftest.run_at_a_terminal(
            command, reply="", cwd=repository, capture_output=True, text=True,
            timeout=NEVER_ENDS)
    return subprocess.run(
        command, cwd=repository, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", timeout=NEVER_ENDS)


def refusals(repository, *typed: str, at_a_terminal: bool) -> dict[str, str]:
    """What each command says in refusing `typed`, its own name taken off the
    head of it. Each exits 1, having printed nothing a person would read as
    an answer and changed nothing."""
    before = snapshot(repository)
    said = {}
    for name in COMMANDS:
        refused = started(repository, name, *typed, at_a_terminal=at_a_terminal)
        assert refused.returncode == 1, (name, refused.stdout, refused.stderr)
        assert refused.stdout == "", (name, refused.stdout)
        assert refused.stderr.startswith(f"{name}: "), (name, refused.stderr)
        said[name] = refused.stderr.removeprefix(f"{name}: ")
    assert snapshot(repository) == before
    return said


@pytest.mark.parametrize("malformed", list(MALFORMED))
def test_every_command_refuses_the_same_malformed_name_in_the_same_words(
        repository, malformed):
    """The story named is one each command could act on, so what is refused
    is how it was named. The refusal gives back what was typed."""
    a_story_with_a_run(repository, STORY, CANONICAL, LABEL)
    typed = MALFORMED[malformed]

    said = refusals(repository, *typed, at_a_terminal=False)

    assert len(set(said.values())) == 1, said
    [words] = set(said.values())
    for word in typed:
        assert word in words, (word, words)
    # The control: the same story named one way is answered.
    assert started(repository, "l5-status", STORY_OPTION, STORY,
                   at_a_terminal=False).returncode == 0


def test_l5_plan_refuses_both_names_wherever_resume_stands_on_the_line(repository):
    """`--resume` may follow the key as it may lead it, and the two names
    together are refused in the words the other commands refuse them in."""
    elsewhere = started(repository, "l5-run", CANONICAL, STORY_OPTION, STORY,
                        at_a_terminal=False)
    assert elsewhere.returncode == 1, elsewhere.stderr

    after_the_key = subprocess.run(
        [sys.executable, str(SCRIPTS / "l5-plan"), CANONICAL, "--resume",
         STORY_OPTION, STORY],
        cwd=repository, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", timeout=NEVER_ENDS)

    assert after_the_key.returncode == 1, after_the_key.stderr
    assert after_the_key.stderr.removeprefix("l5-plan: ") == \
        elsewhere.stderr.removeprefix("l5-run: ")


def test_every_command_refuses_a_key_naming_no_one_story_in_the_same_words(
        repository, tmp_path):
    """A key no story recorded, and one two stories recorded, which each
    command refuses naming both."""
    on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL, LABEL)
    on_a_local_story_branch(repository, tmp_path, OTHER, CANONICAL, LABEL)

    none = refusals(repository, UNRECORDED, at_a_terminal=True)
    several = refusals(repository, CANONICAL, at_a_terminal=True)

    for said in (none, several):
        assert len(set(said.values())) == 1, said
    assert UNRECORDED in none["l5-run"]
    for story_id in (STORY, OTHER):
        assert f"{STORY_OPTION} {story_id}" in several["l5-run"]
        assert story_id not in none["l5-run"]
