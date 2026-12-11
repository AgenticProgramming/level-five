"""Turning what a developer typed to name a story into the story it names.

A developer tracks work by its brief — the key their tracker files it under —
while the harness names a run by the story number it reserved at planning. This
module is the one place what was typed is turned into the story number the run
is named by, for every command that takes one: `l5-run`, `l5-status`,
`l5-watch` and `l5-plan --resume`. So `l5-run 464` and `l5-status 464` reach
the story planned from brief 464 exactly as `--story` would have.

**One function names a story.** `named` takes the brief key and the `--story`
value as they were typed and answers the story or the refusal, so the steps
between and the words of each refusal are written once. A key given together
with `--story`, and a `--story` value that is neither a story number nor a
story id, are refused in the same words under each command's own name, and
every refusal here exits 1: 2 is what `l5-run` exits with where a run
escalated. Those refusals need nothing but what was typed, so `malformed`
makes them alone for a command that has refusals of its own to make before it
looks a key up.

**One bounded ask, then a comparison.** The typed key is put to the target's
tracker's query job once (adapter or filed-query command), through
`brief_fetch.resolve`, which answers the
canonical key the tracker records for it (the key as typed where no command is
configured or the command could not answer, with the reason in the latter
case). The canonical key and the key as typed are then compared for equality,
and for nothing else, with the brief key each story recorded. The harness never
parses, normalizes or derives anything from a key's form: only the tracker can
say that `464` and the issue's web address name the same brief.

**The stories searched are the ones `run_status` enumerates**, and no second
enumeration is built: every story in flight wherever its work lives — on a
story branch, local or remote-tracking, in a tree standing on its branch,
waiting for approval or being planned in a planning worktree — and every other
story the repository knows, committed on the base among them. The link from a
brief to its story is the brief key the story recorded — on its committed
artifact, or on its planning record before approval — and the tracker is never
asked which story a brief belongs to. Only stories this clone knows are
searched; a story planned in another clone and never fetched here is reached
with `--story`, which fetches its branch.

**One match answers a story number; none or several refuse before anything
runs.** A refusal names each story found with its state and where it is, the
`--story` form that reaches it, every artifact or planning record that could
not be read, and, where none was found, that only stories this clone knows were
searched. A single readable match still runs when another artifact is
unreadable, because an unreadable artifact could not run either.

Nothing here writes anything, and the coordinator never reaches this module: a
key is resolved in each command's entry, before `run_story`, which behaves for a
story number exactly as it always did.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import brief_fetch
import brief_key
import harness_config
import run_status
import story_coordinator
import story_ids


@dataclass(frozen=True)
class Named:
    """What was typed to name a story, as the story it names or a refusal.

    `refused` is the exit status of a refusal already printed, and None where
    nothing was refused. `story_id` is the story named, and "" where nothing
    was typed to name one or what was typed was refused.
    """

    story_id: str = ""
    refused: int | None = None


def malformed(process: str, key: str | None, story: str | None) -> int | None:
    """Refuse what was typed where it cannot name a story, or None.

    `key` is the brief key and `story` the `--story` value, each None where it
    was not given. Asks nothing of the repository or its tracker.
    """
    option = brief_key.STORY_OPTION
    if key is not None and story is not None:
        return story_coordinator.refuse(
            f"{process}: a brief key and {option} were both given:",
            [f"brief key {key}", f"{option} {story}"],
            f"Name the story one way: by its brief, or by its number with "
            f"{option}. Nothing was run.",
        )
    if story is not None and story_ids.story_id_of(story) is None:
        return story_coordinator.refuse(
            f"{process}: {option} takes a story number or a story id:",
            [f"{story} is neither"],
            f"Give it as {option} 239 or {option} story-239. Nothing was run.",
        )
    return None


def named(
    process: str,
    key: str | None,
    story: str | None,
    harness_root: Path,
    target_root: Path,
    config: dict | None = None,
) -> Named:
    """The story a brief key or a `--story` value names, or the refusal of it.

    Every command that takes a story goes through here, under its own name,
    `process`. A `--story` value is read as a number or an id and asks
    nothing. A key is put to the target's tracker once and matched with what
    each story recorded, and a key the tracker could not resolve, matched as
    it was typed, is said on stderr. `config` is the target's configuration
    where the caller has read it; where not it is read here, for a key alone.
    """
    refused = malformed(process, key, story)
    if refused is not None:
        return Named(refused=refused)
    if story is not None:
        return Named(story_ids.story_id_of(story) or "")
    if key is None:
        return Named()
    if config is None:
        config = harness_config.load_config(target_root)
    found = look_up(key, harness_root, target_root, config)
    if not found.story_id:
        return Named(refused=refuse(process, found))
    if found.unresolved:
        print(f"{process}: {unresolved_note(found)}", file=sys.stderr)
    return Named(found.story_id)


@dataclass(frozen=True)
class Lookup:
    """What looking a brief key up found.

    `story_id` is set where exactly one story recorded the key. `found` holds
    every story that recorded it, so a refusal can name each; `unreadable` the
    artifacts and planning records that could not be read; `unresolved` why a
    configured tracker command could not resolve the key, empty where it did or
    where none is configured.
    """

    key: str
    canonical: str
    story_id: str = ""
    found: list[run_status.Row] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    unresolved: str = ""


def stories(target_root: Path, config: dict, now: float | None = None) -> list[run_status.Row]:
    """Every story this clone knows, as `run_status` enumerates them, once each.

    The stories in flight first, then every other story the repository knows,
    so a story `l5-status` lists is a story a key can find.
    """
    return run_status.every_story(target_root, config, now)


def look_up(
    key: str,
    harness_root: Path,
    target_root: Path,
    config: dict,
    now: float | None = None,
) -> Lookup:
    """The story planned from the brief `key` names, or why there is not one.

    Asks the target's command once to resolve `key`, then compares the
    canonical key it answered and the key as typed with each story's recorded
    key. Raises on nothing it can answer.
    """
    resolved = brief_fetch.resolve(key, config, target_root, harness_root)
    wanted = {key, resolved.key} - {""}
    rows = stories(target_root, config, now)
    found = [row for row in rows if row.brief_key and row.brief_key in wanted]
    unreadable = [row.unreadable for row in rows if row.unreadable]
    return Lookup(
        key=key,
        canonical=resolved.key,
        story_id=found[0].story_id if len(found) == 1 else "",
        found=found,
        unreadable=unreadable,
        unresolved=resolved.reason,
    )


def unresolved_note(lookup: Lookup) -> str:
    """The line saying the target could not resolve the key, or "" for none."""
    if not lookup.unresolved:
        return ""
    return (
        f"the target could not resolve {lookup.key} to the key its tracker "
        f"records, so it was matched exactly as typed: {lookup.unresolved}"
    )


def _where(row: run_status.Row) -> str:
    return row.where or "committed on the base"


def refuse(process: str, lookup: Lookup) -> int:
    """Refuse a lookup that found no story or more than one, naming each.

    Nothing has run and nothing has been written when this is printed.
    """
    problems = [
        f"{row.name}: {row.state}, {_where(row)}; reach it with "
        f"{' '.join(brief_key.run_arguments(row.story_id))}"
        for row in lookup.found
    ]
    problems += [f"could not be read: {one}" for one in lookup.unreadable]
    if lookup.unresolved:
        problems.append(unresolved_note(lookup))
    shown = lookup.key if lookup.canonical in ("", lookup.key) else (
        f"{lookup.key} ({lookup.canonical})"
    )
    if lookup.found:
        return story_coordinator.refuse(
            f"{process}: more than one story was planned from {shown}, so "
            f"nothing was run:",
            problems,
            f"Name the one you mean with {brief_key.STORY_OPTION} and its "
            f"number. Nothing was run and nothing was written.",
        )
    return story_coordinator.refuse(
        f"{process}: no story this clone knows was planned from {shown}, so "
        f"nothing was run:",
        problems or ["no story artifact or planning record here records that key"],
        f"Only stories this clone knows were searched: those on a story branch "
        f"here or on its remote-tracking ref, in a tree standing on its branch, "
        f"in a planning worktree, or committed on the base. A story planned in "
        f"another clone and never fetched here is reached with "
        f"{brief_key.STORY_OPTION} and its number, which fetches its branch. "
        f"Nothing was run and nothing was written.",
    )
