"""Finding the story planned from a brief, for `l5-run` and `l5-status`.

A developer tracks work by its brief — the key their tracker files it under —
while the harness names a run by the story number it reserved at planning. This
module is the one place a brief key a developer typed is turned into the story
number the run is named by, so `l5-run 464` and `l5-status 464` reach the story
planned from brief 464 exactly as `--story` would have.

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
key is resolved in `l5-run`'s entry, before `run_story`, which behaves for a
story number exactly as it always did.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import brief_fetch
import brief_key
import run_status
import story_coordinator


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
