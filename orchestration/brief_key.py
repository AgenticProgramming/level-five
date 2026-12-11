"""The one place the names of a story artifact's brief key and label are spelled.

A story planned from a brief carries the key of the brief it was planned from,
and a story planned from typed request text carries the key of the brief the
harness filed for it from its own_brief block, so a run has something to name
when it says where the work has got to. Several things read or write that
field — `l5-plan`, which records it because it already holds the key, or
because it has just filed the story's own brief and resolved its key;
`l5-run`'s approval of a plan planning left unapproved, which records the key
planning left in its planning record or the key of the story's own brief;
`l5-run` again once a run it drove completes, where the story's own brief could
not reach the tracker at approval; the one publish all of those call, which
publishes each committed artifact under the key that artifact carries; and the
coordinator, which reads it off a parsed story at the moments a run reports on
itself — and separate spellings of one field name are spellings that can
disagree. So the name lives here, and none of them writes it. The name of the
block a story's own brief is classified by is spelled here too, beside it.

This module is small on purpose, for the reason `story_ids` and `plan_mandate`
are: it exists so that one name is spelled in one place, not because recording
a line of text is difficult.

**The key is opaque.** What is held is the canonical key the target's tracker
command answered the typed key with (the key as typed where it answered none),
and it is held and written exactly as that: nothing here resolves it,
normalizes it, strips it, joins it against a root, checks that it exists or
decides anything from its form. A URL, a repository-relative document path and
a digest are all keys, which is how `brief_fetch` and `item_update` already
treat one. Beside it sits the one-line display label the command answered
(`#464`, say), which is what a person is shown, and which is recorded with the
key or not at all.

**One composition names a story, and one gives `l5-run` its arguments.**
`story_name` is how every line `l5-plan`, `l5-run`, `l5-status`, `l5-watch` and
`l5-inspect` print names a story — the brief's recorded label, else its recorded key, then the story
number in parentheses, or the number alone for a story with no brief — and
`run_arguments` is what every printed `l5-run` command, and every printed
`l5-plan --resume` command, names a story by: the recorded key, or
`--story <id>` where there is none or the printing code knows of another story
carrying the same key. Both are composed from the recorded
fields wherever they are shown, and nothing stores either a second time.

**Recording refuses rather than rewrites.** An artifact that already carries a
key keeps the key it was committed with: a re-plan that overwrote it would
silently move a committed story from one item to another, and the reader of
that item would never learn it had happened. So a second recording changes the
artifact on no byte and comes back saying it did nothing.

Every function returns what happened rather than printing it, which is the
shape `plan_commit`, `plan_mandate` and `plan_validation` already have with the
script that calls them. Nothing here prints and nothing here raises except
where the artifact cannot be read at all.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: The field the key is written under, at the top level of a story artifact.
#: Top-level rather than nested inside the story object because it is written
#: by appending, the way the mandate block is: inserting a line into an
#: existing indented block would be text surgery on a session's artifact for no
#: gain.
FIELD = "brief_key"

#: The field the brief's one-line display label is written under, beside the
#: key and for the same reason.
LABEL_FIELD = "brief_label"

#: The top-level block a plan planned from typed request text carries, in which
#: the planner classifies the brief the harness files for the story itself. It
#: is read only where no key is recorded: a story carrying a brief_key is never
#: filed for, whatever the block says.
OWN_BRIEF_FIELD = "own_brief"

#: The option every command that is given a story takes its number or id under:
#: `l5-run`, `l5-status`, `l5-watch` and `l5-plan --resume`.
STORY_OPTION = "--story"


@dataclass(frozen=True)
class Recorded:
    """What recording a key on one artifact did.

    `recorded` is whether this call appended the field. When it is false the
    artifact on disk is untouched on every byte and `detail` says why nothing
    was written — which is what an artifact already carrying a key gets, and
    is a report rather than a failure.
    """

    path: Path
    key: str
    recorded: bool
    detail: str = ""


def carries_a_key(text: str) -> bool:
    """Whether an artifact already carries the field at the top level.

    Read as a top-level key, because that is where the declaration puts it and
    where the parse would find it — the same reading `plan_mandate` makes of
    the block it refuses to write twice.
    """
    return any(
        line.rstrip() == f"{FIELD}:" or line.startswith(f"{FIELD}: ")
        for line in text.splitlines()
    )


def record(path: Path, key: str, label: str = "") -> Recorded:
    """Record `key`, and `label` where one is given, or say why nothing was.

    The key is appended as one top-level line, and the label as a second where
    there is one, leaving every byte the session wrote where it is. The two are
    recorded together or not at all: an artifact already carrying a key is
    reported and left alone, gaining neither, because it keeps the key it was
    committed with — a re-plan that silently moved a story from one item to
    another would be a change nobody could see.

    An empty key writes nothing either. There is no item behind it, so a field
    recording one would name nothing and would still be enough to make a run
    invoke a command about it.
    """
    if not key:
        return Recorded(path, key, False, "no brief key was given to record")
    text = path.read_text(encoding="utf-8")
    if carries_a_key(text):
        return Recorded(
            path,
            key,
            False,
            f"the artifact already carries a {FIELD}, and it keeps the key it "
            f"was committed with rather than being moved to another item",
        )
    ending = "" if text.endswith("\n") else "\n"
    lines = f"{FIELD}: {key}\n"
    shown = " ".join(str(label).split())
    if shown:
        lines += f"{LABEL_FIELD}: {shown}\n"
    path.write_text(f"{text}{ending}\n{lines}", encoding="utf-8", newline="\n")
    return Recorded(path, key, True, "")



def key_of(story: dict | None) -> str:
    """The brief key a parsed story carries, or the empty string for none.

    Takes a story already parsed by `story_parser` rather than text, so this
    is not a second reader of a story artifact: the run's one reading is what
    it is handed. A story that carries no key, and one that could not be
    parsed at all, both answer the empty string, so a caller asks one question
    rather than two.
    """
    value = (story or {}).get(FIELD, "")
    return value if isinstance(value, str) else ""


def label_of(story: dict | None) -> str:
    """The display label a parsed story carries, or the empty string for none."""
    value = (story or {}).get(LABEL_FIELD, "")
    return value if isinstance(value, str) else ""


def story_name(story_id: str, key: str = "", label: str = "") -> str:
    """How a story is named to a person, composed from its recorded fields.

    The brief's label, else its key, then the story number in parentheses —
    `#464 (story-239)` — and the number alone for a story with no brief. Every
    line a command prints that names a story goes through this, so none of
    them can come to name a story another way.
    """
    shown = " ".join(str(label or key or "").split())
    return f"{shown} ({story_id})" if shown else story_id


def story_name_of(story_id: str, story: dict | None) -> str:
    """`story_name` for a story already parsed by `story_parser`."""
    return story_name(story_id, key_of(story), label_of(story))


def run_arguments(story_id: str, key: str = "", *, shared: bool = False) -> list[str]:
    """The arguments that name a story to `l5-run`, composed in one place.

    The recorded key where the story has one and the printing code knows of no
    other story carrying it; `--story <id>` otherwise — where it has no key,
    where `shared` says the key is carried by another story too, or where the
    printing code cannot know (the coordinator, which reads no other story).
    The same arguments name a story to `l5-plan --resume`, which goes back to a
    planning session kept with no story and finds the story the way `l5-run`
    does.
    """
    if key and not shared and not key.startswith("-"):
        return [key]
    return [STORY_OPTION, story_id]
