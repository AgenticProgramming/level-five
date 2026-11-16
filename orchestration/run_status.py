"""Read-only status of every story in flight, wherever its work lives.

All logic for the l5-status command lives here; the script only parses
arguments and delegates. Nothing in this module writes anything — no file, ref
or lock in any tree or git directory — and it fetches nothing, contacts no
remote, invokes no tracker command and builds no transport. Every question it
asks of git is a local read.

Planning sessions and runs work in trees of their own beside the repository,
so the listing is built from every working tree the repository has
(`worktrees.working_trees`) and every story branch this clone knows
(`story_ids.story_branch_refs`), not from the run folders of the tree it was
invoked from:

  * a tree standing on a story branch holds that story's run folder, read
    through `story_coordinator.load_state` and rendered as the state records it
    — this module names no run status of its own — or, where no tree holds the
    story's run folder, the story is waiting for approval where the tree holds
    that story's plan uncommitted — which is what a run-time approval that
    failed after placing the plan leaves — and approved and not yet run
    otherwise;
  * a tree standing on no branch that planning created
    (`plan_approval.planning_trees`) is a planning tree. Each plan it holds is
    put to `plan_approval.waiting_among`, the decision the run-time lookup
    makes, so a plan is listed as waiting for approval, under the id it
    carries, only where running that id would offer it; a plan the lookup
    would refuse is not listed as waiting, and the listing's notes say why,
    naming the plan, the tree, and either the id it must carry or, where the
    tree also holds that id's own plan, the id whose run offers it; or else
    each tree holding the id. The id the tree holds is listed as being planned
    wherever no plan in the tree is offered under it;
  * a story branch no tree stands on that carries commits the base does not
    have is the story's work too: finished and waiting to be merged where it
    carries the story's completion commit, approved and not yet run otherwise.

A story's run folder is the one in the tree standing on its branch, and
otherwise the one in any tree's runs directory, the primary checkout's
included (`find_run_folder`, which the detail view uses too). A story whose
finishing commit the base carries — locally or at its remote-tracking
counterpart, through `story_coordinator.finished_stories` — is left out, and a
run folder whose story has neither a tree on its branch nor an unmerged branch
is never read. With details, every other story the repository knows follows:
every committed plan, every story the committed execution log records, and
every story the base has finished.

Each row says how long the story has been in the state shown and, for a run,
how long since the run last recorded anything, measured against a current time
the caller supplies. A row a day or more in its state is highlighted only when
the caller asks, which `main` does where standard output is a terminal and
NO_COLOR is unset or empty.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import harness_config
import outbox
import outbox_sweep
import plan_approval
import plan_run_offer
import story_coordinator
import story_ids
import worktrees

TAIL_LINES = 10

#: The stages of a story's life no run state records, worded once here and
#: read by the tests rather than spelled again. A run's own status is never
#: among them: it is rendered as the state records it.
BEING_PLANNED = "being planned"
WAITING_FOR_APPROVAL = "waiting for approval"
APPROVED_NOT_RUN = "approved, not yet run"
FINISHED_NOT_MERGED = "finished, waiting to merge"
MERGED = "merged"
NO_RECORDED_RUN = "no recorded run"
UNREADABLE = "unreadable"
TREE_MISSING = "tree missing from disk"

#: What a note says of a plan in a planning tree that running its id would
#: refuse, between the id and the refusal; worded once here and read by the
#: tests rather than spelled again.
NOT_OFFERED = "is not listed as waiting for approval, because running it refuses the plan"

#: The listing's columns, in order.
COLUMNS = ("STORY", "STATE", "STAGE", "RETRIES", "AGE", "QUIET FOR", "WHERE")

#: What a cell with no value shows.
NO_FIGURE = "-"

#: What a highlighted row is wrapped in on a terminal: red, then a reset.
HIGHLIGHT = "\033[31m"
HIGHLIGHT_END = "\033[0m"

#: The environment variable that turns the highlight off where it is set to
#: anything but the empty string.
NO_COLOR = "NO_COLOR"

#: An age at or past this many seconds carries a day count above zero, which is
#: what a highlighted row is.
A_DAY = 24 * 60 * 60


class RunStatusError(Exception):
    """A status request that cannot be answered (unknown run, bad state)."""


@dataclass(frozen=True)
class Row:
    """One story as the listing shows it."""

    story_id: str
    state: str
    stage: str = NO_FIGURE
    retries: str = NO_FIGURE
    age: float | None = None
    quiet: float | None = None
    where: str = ""


@dataclass(frozen=True)
class RunFolder:
    """A story's run folder and the working tree it sits in."""

    tree: Path
    path: Path


@dataclass(frozen=True)
class Base:
    """The base as the listing reads it: its name, the refs of it that resolve
    (the branch and its remote-tracking counterpart), and the stories whose
    finishing commit any of those refs carries, each with its commits.
    """

    name: str
    refs: tuple[str, ...]
    merged: dict[str, list[str]]


@dataclass(frozen=True)
class Listing:
    """What the default listing found: its rows, what it has to say about how
    it found them, and the base it read."""

    rows: list[Row]
    notes: list[str]
    base: Base | None


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True
    )


def _runs_dir(target_root: Path, config: dict | None = None) -> Path:
    if config is None:
        config = harness_config.load_config(target_root)
    return target_root / config.get("runs_dir", ".harness/runs")


def _try_load_state(run_dir: Path) -> story_coordinator.RunState | None:
    """Load a run's state, returning None when it is missing or unparseable."""
    try:
        return story_coordinator.load_state(run_dir)
    except Exception:
        return None


def tail_events(run_dir: Path, count: int = TAIL_LINES) -> list[str]:
    path = run_dir / "events.log"
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8").splitlines()[-count:]


# --------------------------------------------------------------------------
# How long
# --------------------------------------------------------------------------


def duration(seconds: float | None) -> str:
    """A span as a day count always present, then zero-padded hours and
    minutes — `0d 04h45m` — or `NO_FIGURE` where there is no figure."""
    if seconds is None:
        return NO_FIGURE
    minutes_total = int(seconds // 60)
    days, minutes_left = divmod(minutes_total, 24 * 60)
    hours, minutes = divmod(minutes_left, 60)
    return f"{days}d {hours:02d}h{minutes:02d}m"


def _since(then: float | None, now: float) -> float | None:
    """How long ago `then` was, or None where it is missing or in the future:
    a source that cannot give a true figure gives none rather than a wrong
    one."""
    if then is None or then > now:
        return None
    return now - then


def _stamp(text: object) -> float | None:
    """A history timestamp as seconds since the epoch, or None where it
    cannot be read."""
    if not isinstance(text, str):
        return None
    try:
        return time.mktime(
            time.strptime(text, story_coordinator.HISTORY_TIMESTAMP_FORMAT))
    except (TypeError, ValueError, OverflowError):
        return None


def _mtime(path: Path | None) -> float | None:
    if path is None:
        return None
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _tip_time(root: Path, ref: str) -> float | None:
    """When `ref`'s tip commit was made, or None where git cannot say."""
    result = _git(root, "log", "-1", "--format=%ct", ref)
    if result.returncode != 0:
        return None
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def state_changing_kinds() -> frozenset[str]:
    """The event kinds that mark a change of a run's state.

    Read off the execution log's own declaration, located through
    `execution_log_name` rather than by filename, so this module spells none
    of them.
    """
    declarations = story_coordinator.history_log_declarations()
    log = story_coordinator.execution_log_name(declarations)
    if log is None:
        return frozenset()
    event = declarations[log].get("properties", {}).get("event", {})
    return frozenset(event.get("enum", []))


def run_figures(
    run_dir: Path, now: float, kinds: frozenset[str]
) -> tuple[float | None, float | None]:
    """How long a run has been in its state, and how long since it last
    recorded anything.

    The first is measured from the latest entry of the run's own
    execution-history.json whose kind is one `kinds` names, or from its first
    entry where there is none, so a run resumed an hour ago after days
    escalated reads one hour. The second is measured from the history's latest
    entry of any kind. A history that is missing or cannot be read gives
    neither figure.
    """
    try:
        history = story_coordinator.load_history(run_dir)
    except (OSError, ValueError):
        return None, None
    if not isinstance(history, list):
        return None, None
    entries = [entry for entry in history if isinstance(entry, dict)]
    if not entries:
        return None, None
    changed = [entry for entry in entries if entry.get("event") in kinds]
    anchor = changed[-1] if changed else entries[0]
    return (_since(_stamp(anchor.get("timestamp")), now),
            _since(_stamp(entries[-1].get("timestamp")), now))


# --------------------------------------------------------------------------
# Where the work lives
# --------------------------------------------------------------------------


def _is_story_id(name: str) -> bool:
    """Whether `name` is a story id, by the pattern story ids are read with."""
    return story_ids.STORY_NUMBER.fullmatch(name) is not None


def _story_of_branch(config: dict, branch: str) -> str | None:
    """The story `branch` is the story branch of, or None.

    A story branch is one whose name, with the configured prefix removed, is a
    story id, and which `story_coordinator.story_branch` builds for that id.
    """
    match = story_ids.STORY_NUMBER.search(branch)
    if match is None:
        return None
    story_id = match.group(0)
    if story_coordinator.story_branch(config, story_id) != branch:
        return None
    return story_id


def _story_of_ref(config: dict, ref: str) -> tuple[str | None, str]:
    """The story a full ref name is a story branch of, and the ref's short
    name; (None, short) where it is no story's branch."""
    for prefix in ("refs/heads/", "refs/remotes/"):
        if not ref.startswith(prefix):
            continue
        short = ref[len(prefix):]
        match = story_ids.STORY_NUMBER.search(short)
        if match is None:
            return None, short
        story_id = match.group(0)
        branch = story_coordinator.story_branch(config, story_id)
        if prefix == "refs/heads/" and short == branch:
            return story_id, short
        if prefix == "refs/remotes/" and short.endswith("/" + branch):
            return story_id, short
        return None, short
    return None, ref


def _same(left: Path, right: Path) -> bool:
    return left.resolve() == right.resolve()


def find_run_folder(
    story_id: str,
    config: dict,
    trees: list[tuple[Path, str]],
    home: Path | None = None,
) -> tuple[RunFolder | None, list[Path]]:
    """Where a story's run folder is, and every runs directory looked in.

    The tree standing on the story's branch (`home`) first, and then every
    tree's runs directory in the order git lists the trees, the primary
    checkout's included — which still finds a run started in the primary
    checkout on the story's branch after the checkout moved back to the base.
    The listing and the detail view both find a run this way, so they cannot
    disagree about where one is.
    """
    order: list[Path] = [home] if home is not None else []
    for tree, _ in trees:
        if not any(_same(tree, seen) for seen in order):
            order.append(tree)
    looked: list[Path] = []
    for tree in order:
        runs = _runs_dir(tree, config)
        looked.append(runs)
        if (runs / story_id).is_dir():
            return RunFolder(tree, runs / story_id), looked
    return None, looked


def read_base(target_root: Path, config: dict) -> Base:
    """The base `story_coordinator.resolve_base` answers, the refs of it that
    resolve, and which stories it has finished.

    The stories are asked of each ref once, through `finished_stories`, which
    names story ids and nothing else. A base none of whose refs resolve has
    finished nothing this listing can establish, so nothing is hidden for it.
    """
    name = story_coordinator.resolve_base(target_root, config, None)
    refs: list[str] = []
    if _git(target_root, "rev-parse", "--verify", "--quiet", name).returncode == 0:
        refs.append(name)
    tracking = story_coordinator._base_tracking_ref(target_root, name)
    if tracking:
        refs.append(tracking)
    merged: dict[str, list[str]] = {}
    for ref in refs:
        for story, commits in story_coordinator.finished_stories(target_root, ref).items():
            held = merged.setdefault(story, [])
            held.extend(line for line in commits if line not in held)
    return Base(name, tuple(refs), merged)


def _ahead_of_base(root: Path, ref: str, base: Base) -> bool:
    """Whether `ref` carries commits none of the base's refs has."""
    result = _git(root, "rev-list", "--count", ref, "--not", *base.refs)
    if result.returncode != 0:
        return False
    try:
        return int(result.stdout.strip()) > 0
    except ValueError:
        return False


def _run_row(
    story_id: str, folder: RunFolder, now: float, kinds: frozenset[str]
) -> Row:
    age, quiet = run_figures(folder.path, now, kinds)
    state = _try_load_state(folder.path)
    if state is None:
        return Row(story_id, UNREADABLE, age=age, quiet=quiet,
                   where=str(folder.tree))
    return Row(
        story_id,
        state.status,
        state.current_stage or NO_FIGURE,
        str(state.retry_count),
        age,
        quiet,
        str(folder.tree),
    )


def _planning_rows(
    planning: plan_approval.PlanningTree,
    every_planning_tree: list[plan_approval.PlanningTree],
    target_root: Path,
    config: dict,
    now: float,
) -> tuple[list[Row], dict[str, str]]:
    """A planning tree's rows, and the notes saying why a plan in it is not
    listed as waiting.

    Each plan the tree holds is put to `plan_approval.waiting_among`, the
    decision the run-time lookup makes, over every tree planning created: a
    plan the lookup would offer from this tree is listed as waiting for
    approval under the id it carries, and a plan it would refuse is not listed
    as waiting — the refusal, naming the plan, the tree, and either the id it
    must carry or, where the tree also holds that id's own plan, the id whose
    run offers it; or else each tree holding the id, is returned as a note
    keyed by the id it is about. The text is the lookup's own, read from
    `waiting.refused`. The id the tree holds is listed as being planned
    wherever no plan in the tree is offered under it. No planning lock is
    taken or probed.
    """
    tree = planning.worktree
    if not tree.exists():
        return [Row(planning.held_id, TREE_MISSING, where=str(tree))], {}
    rows: list[Row] = []
    notes: dict[str, str] = {}
    for carried, path in sorted(planning.plans.items()):
        waiting = plan_approval.waiting_among(
            every_planning_tree, target_root, config, carried)
        if waiting is None:
            continue
        if waiting.refused:
            notes[carried] = (
                f"{carried} {NOT_OFFERED}: {'; '.join(waiting.refused)}"
            )
            continue
        if _same(waiting.worktree, tree):
            rows.append(Row(carried, WAITING_FOR_APPROVAL,
                            age=_since(_mtime(path), now), where=str(tree)))
    if planning.held_id not in {row.story_id for row in rows}:
        record, _ = plan_approval._git_path(tree, plan_approval.PLANNING_RECORD)
        rows.append(Row(planning.held_id, BEING_PLANNED,
                        age=_since(_mtime(record), now), where=str(tree)))
    return rows, notes


def _branch_tree_row(
    story_id: str,
    tree: Path,
    branch: str,
    config: dict,
    trees: list[tuple[Path, str]],
    now: float,
    kinds: frozenset[str],
) -> Row:
    """The row of a story whose branch a tree stands on."""
    if not tree.exists():
        return Row(story_id, TREE_MISSING, where=str(tree))
    folder, _ = find_run_folder(story_id, config, trees, home=tree)
    if folder is not None:
        return _run_row(story_id, folder, now, kinds)
    # The story's plan uncommitted in a tree on its branch is what a run-time
    # approval that failed after placing the plan leaves; the next run offers
    # it again, so it is waiting rather than approved.
    plan = plan_approval.plans_in(tree, config).get(story_id)
    if plan is not None:
        return Row(story_id, WAITING_FOR_APPROVAL,
                   age=_since(_mtime(plan), now), where=str(tree))
    return Row(story_id, APPROVED_NOT_RUN,
               age=_since(_tip_time(tree, branch), now), where=str(tree))


def _branch_row(
    target_root: Path,
    story_id: str,
    ref: str,
    short: str,
    config: dict,
    trees: list[tuple[Path, str]],
    now: float,
    kinds: frozenset[str],
) -> Row:
    """The row of a story whose unmerged branch no tree stands on."""
    folder, _ = find_run_folder(story_id, config, trees)
    if folder is not None:
        return _run_row(story_id, folder, now, kinds)
    finished = story_coordinator.completion_commits(target_root, ref, story_id)
    return Row(
        story_id,
        FINISHED_NOT_MERGED if finished else APPROVED_NOT_RUN,
        age=_since(_tip_time(target_root, ref), now),
        where=f"branch {short}",
    )


def _invoked_tree_rows(
    target_root: Path, config: dict, now: float, kinds: frozenset[str]
) -> list[Row]:
    """Every run folder in the tree the listing was invoked from, as it
    stands — what is left to read where git cannot list the trees."""
    runs = _runs_dir(target_root, config)
    if not runs.is_dir():
        return []
    return [
        _run_row(path.name, RunFolder(target_root, path), now, kinds)
        for path in sorted(runs.iterdir(), key=lambda p: p.name)
        if path.is_dir()
    ]


def in_flight(target_root: Path, config: dict, now: float) -> Listing:
    """Every story still in flight, wherever its work lives, one row each.

    A tree standing on a story branch is read first, then a planning tree, then
    a story branch no tree stands on, so each story appears once. A story whose
    finishing commit the base carries is left out, wherever its work is.
    """
    kinds = state_changing_kinds()
    trees = worktrees.working_trees(target_root)
    if not trees:
        return Listing(
            _invoked_tree_rows(target_root, config, now, kinds),
            [
                "git could not list this repository's working trees, so the "
                "run folders of the tree this was invoked from are listed as "
                f"they stand: {target_root}"
            ],
            None,
        )

    base = read_base(target_root, config)
    notes: list[str] = []
    if not base.refs:
        notes.append(
            f"the base {base.name} resolves to nothing here, so no story is "
            f"left out as merged"
        )
    rows: dict[str, Row] = {}
    on_branch: dict[str, tuple[Path, str]] = {}
    for tree, branch in trees:
        story_id = _story_of_branch(config, branch) if branch else None
        if story_id is not None and story_id not in on_branch:
            on_branch[story_id] = (tree, branch)

    for story_id, (tree, branch) in on_branch.items():
        if story_id not in base.merged:
            rows[story_id] = _branch_tree_row(
                story_id, tree, branch, config, trees, now, kinds)

    # The trees planning created are read once, and every plan in them is put
    # to the run-time lookup's own decision over that same reading.
    planning_trees = plan_approval.planning_trees(target_root, config)
    refusals: dict[str, str] = {}
    for planning in planning_trees:
        if planning.branch:
            continue
        found, refused = _planning_rows(
            planning, planning_trees, target_root, config, now)
        for row in found:
            if row.story_id in rows or row.story_id in base.merged:
                continue
            rows[row.story_id] = row
        for story_id, note in refused.items():
            if story_id not in base.merged:
                refusals.setdefault(story_id, note)
    notes += [refusals[story_id] for story_id in sorted(refusals)]

    for ref in story_ids.story_branch_refs(target_root, config):
        story_id, short = _story_of_ref(config, ref)
        if (story_id is None or story_id in rows or story_id in on_branch
                or story_id in base.merged):
            continue
        if not _ahead_of_base(target_root, ref, base):
            continue
        rows[story_id] = _branch_row(
            target_root, story_id, ref, short, config, trees, now, kinds)

    return Listing([rows[key] for key in sorted(rows)], notes, base)


# --------------------------------------------------------------------------
# Every story the repository knows
# --------------------------------------------------------------------------


def _committed_plans(primary: Path, config: dict) -> set[str]:
    """The story ids of the plans committed in the primary tree's stories
    directory."""
    stories = config.get("stories_dir", ".harness/stories")
    listed = _git(primary, "ls-tree", "-r", "--name-only", "HEAD", "--", stories)
    if listed.returncode != 0:
        return set()
    found = set()
    for line in listed.stdout.splitlines():
        plan = Path(line)
        if plan.suffix == ".yaml" and _is_story_id(plan.stem):
            found.add(plan.stem)
    return found


def _recorded(primary: Path, config: dict) -> tuple[dict[str, dict], str]:
    """Each story the committed execution log records, mapped to its most
    recent record by timestamp, and why the history could not be read ("" when
    it could).

    Read with `read_history` over the primary tree's history directory, the
    log located by `execution_log_name`.
    """
    history = harness_config.history_dir(primary, config)
    log = story_coordinator.execution_log_name(
        story_coordinator.history_log_declarations())
    try:
        reading = story_coordinator.read_history(history, config)
    except (OSError, ValueError) as error:
        return {}, f"the history at {history} could not be read: {error}"
    if reading.problems:
        return {}, (f"the history at {history} could not be read: "
                    + "; ".join(reading.problems))
    latest: dict[str, tuple[float, dict]] = {}
    for path, lines in reading.files.items():
        if path.name != log:
            continue
        for _, record in lines:
            if not isinstance(record, dict):
                continue
            story = record.get("story_id")
            if not isinstance(story, str) or not story:
                continue
            when = _stamp(record.get("timestamp"))
            order = when if when is not None else float("-inf")
            if story not in latest or order >= latest[story][0]:
                latest[story] = (order, record)
    return {story: record for story, (_, record) in latest.items()}, ""


def every_known(
    target_root: Path, config: dict, listing: Listing
) -> tuple[list[Row], list[str]]:
    """Every story the repository knows that is not in flight, once each, and
    what could not be read on the way.

    Merged where the base carries its finishing commit; otherwise the status
    of its most recent record; otherwise no recorded run — "no recorded run"
    rather than "never run", because a target that prunes its history loses
    the records of stories that did run. Its retry count is its most recent
    record's, where it has one.
    """
    primary = worktrees.primary_root(target_root)
    base = listing.base if listing.base is not None else read_base(target_root, config)
    records, problem = _recorded(primary, config)
    notes = [problem] if problem else []
    in_flight_ids = {row.story_id for row in listing.rows}
    known = _committed_plans(primary, config) | set(records) | set(base.merged)
    rows = []
    for story_id in sorted(known - in_flight_ids):
        record = records.get(story_id)
        retries = NO_FIGURE
        if record is not None and isinstance(record.get("retry_count"), int):
            retries = str(record["retry_count"])
        if story_id in base.merged:
            state = MERGED
        elif record is not None and record.get("status"):
            state = str(record["status"])
        else:
            state = NO_RECORDED_RUN
        rows.append(Row(story_id, state, retries=retries))
    return rows, notes


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def a_day_or_more(row: Row) -> bool:
    """Whether a row's age carries a day count above zero."""
    return row.age is not None and row.age >= A_DAY


def render_rows(rows: list[Row], highlight: bool) -> list[str]:
    """The rows under the columns, each row a day or more in its state wrapped
    in the highlight where `highlight` is asked for."""
    table = [COLUMNS] + [
        (row.story_id, row.state, row.stage, row.retries,
         duration(row.age), duration(row.quiet), row.where)
        for row in rows
    ]
    widths = [max(len(cells[i]) for cells in table) for i in range(len(COLUMNS))]
    lines = []
    for index, cells in enumerate(table):
        line = "  ".join(
            cell.ljust(width) for cell, width in zip(cells, widths)).rstrip()
        if index and highlight and a_day_or_more(rows[index - 1]):
            line = f"{HIGHLIGHT}{line}{HIGHLIGHT_END}"
        lines.append(line)
    return lines


def format_queue(target_root: Path,
                 harness_root: Path | None = None) -> list[str]:
    """The outbox queue as it stands, read as data and nothing else.

    Its own section: the caller composes it beside the receipt index's, so a
    directory that cannot be listed costs only its own section.

    l5-status stays instant and works offline, so this builds no transport,
    spawns no subprocess for the outbox and files nothing: it reads the queue
    through `outbox.entry_files` and `outbox.read_entry`, and asks
    `outbox.entry_shape_problem` whether the entries can be judged at all,
    which is why a queue holding pending and failed entries reports
    identically whether or not sync_command is configured — nothing here looks
    at that key. The headline is composed by `outbox_sweep.counts`, the same composition a
    sweep's line is built on, and says what the queue holds and nothing about
    filing or a transport.

    A queue directory that does not exist is an empty queue rather than an
    error, which `entry_files` already answers. One that cannot be listed is
    reported as such, and the sections beside it are still printed. A queue
    whose entries cannot be judged, because the harness's own entry shape
    cannot be loaded, is reported the same way, as not read, naming the
    shape's file — its entries are not called poisoned, since nothing about
    them was judged.
    """
    queue = outbox.queue_dir(target_root)
    try:
        files = outbox.entry_files(queue)
    except OSError as error:
        return [f"outbox: the queue could not be read: {error}", f"  at {queue}"]

    if files:
        reason = outbox.entry_shape_problem(harness_root)
        if reason:
            return [f"outbox: the queue was not read: {reason}", f"  at {queue}"]

    pending: list[str] = []
    landed: list[str] = []
    failed: list[tuple[str, str]] = []
    poisoned: list[outbox.Poisoned] = []
    for path in files:
        entry, problems = outbox.read_entry(path, harness_root)
        if entry is None:
            poisoned.append(outbox.Poisoned(path.name, tuple(problems)))
            continue
        state = entry["state"]
        if state == outbox.LANDED:
            landed.append(entry["key"])
        elif state == outbox.FAILED:
            failed.append((entry["key"], entry.get("last_error", "")))
        else:
            pending.append(entry["key"])

    summary = outbox.Summary(
        landed=len(landed),
        pending=len(pending),
        failed=len(failed),
        poisoned=len(poisoned),
        landed_keys=tuple(landed),
        pending_keys=tuple(pending),
        failed_keys=tuple(key for key, _ in failed),
        poisoned_files=tuple(poisoned),
        transport=False,
    )
    lines = [outbox_sweep.counts(summary), f"  at {queue}"]
    for key, last_error in failed:
        lines.append(f"  failed: {key}")
        lines.append(f"      {last_error or 'no error was recorded'}")
    for entry in poisoned:
        lines.append(f"  poisoned: {entry.path}")
        for problem in entry.problems:
            lines.append(f"      {problem}")
    return lines


def format_receipts(target_root: Path,
                    harness_root: Path | None = None) -> list[str]:
    """The receipt index as it stands, beside the queue and read the same way.

    The index is the other half of the outbox: the permanent record of what
    this harness has already filed, which is what makes local dedupe work with
    no network. It is read exactly as the queue is — through
    `outbox.entry_files` and `outbox.read_entry`, asking
    `outbox.entry_shape_problem` whether its entries can be judged at all,
    with no transport, no subprocess and no configuration key — and is its own
    section, so an index
    that cannot be listed costs the queue section nothing.

    A poisoned file is named and counted here for the reason it is in the queue
    section: it is left byte-for-byte as it is, and a reader is told it is
    there rather than left to infer it from a count that does not add up. An
    index whose entries cannot be judged, because the harness's own entry
    shape cannot be loaded, is reported as not read, naming the shape's file,
    rather than its entries being called poisoned.
    """
    receipts = outbox.receipts_dir(target_root)
    try:
        files = outbox.entry_files(receipts)
    except OSError as error:
        return [f"receipts: the index could not be read: {error}",
                f"  at {receipts}"]

    if files:
        reason = outbox.entry_shape_problem(harness_root)
        if reason:
            return [f"receipts: the index was not read: {reason}",
                    f"  at {receipts}"]

    held = 0
    poisoned: list[outbox.Poisoned] = []
    for path in files:
        entry, problems = outbox.read_entry(path, harness_root)
        if entry is None:
            poisoned.append(outbox.Poisoned(path.name, tuple(problems)))
            continue
        held += 1

    lines = [f"receipts: {held} held, poisoned {len(poisoned)}",
             f"  at {receipts}"]
    for entry in poisoned:
        lines.append(f"  poisoned: {entry.path}")
        for problem in entry.problems:
            lines.append(f"      {problem}")
    return lines


def format_listing(
    target_root: Path,
    *,
    now: float | None = None,
    highlight: bool = False,
    details: bool = False,
) -> str:
    """Every story in flight wherever its work lives, then — with details —
    every other story the repository knows, then the outbox's two sections.

    `now` is the current time the ages are measured against, the real one
    where the caller supplies none; `highlight` wraps each row a day or more in
    its state, and is never on unless asked for. What the listing could not
    read is said beneath the rows, and the listing is still printed.
    """
    config = harness_config.load_config(target_root)
    now = time.time() if now is None else now
    listing = in_flight(target_root, config, now)
    rows = list(listing.rows)
    notes = list(listing.notes)
    if details:
        others, more = every_known(target_root, config, listing)
        rows += others
        notes += more
    lines = render_rows(rows, highlight) if rows else ["no story in flight"]
    lines += notes
    # The queue and the receipts below the stories, each its own section: the
    # stories are what the developer asked for and the outbox is the aside,
    # and a directory that cannot be read costs only its own section.
    return "\n".join(lines + [""] + format_queue(target_root)
                     + format_receipts(target_root))


def format_detail(
    target_root: Path, story_id: str, *, now: float | None = None
) -> str:
    """One story's run: its state, where its folder is, both figures, and its
    most recent events.

    The run folder is found the way the listing finds one, so a run working in
    its own worktree is found from any tree. A story with no run folder in any
    tree fails, naming every runs directory looked in.
    """
    config = harness_config.load_config(target_root)
    now = time.time() if now is None else now
    trees = worktrees.working_trees(target_root)
    if trees:
        home = worktrees.find(
            target_root, story_coordinator.story_branch(config, story_id))
        folder, looked = find_run_folder(story_id, config, trees, home)
    else:
        folder, looked = find_run_folder(story_id, config, [(target_root, "")])
    if folder is None:
        raise RunStatusError(
            f"no run folder for '{story_id}' in any working tree; looked in: "
            + ", ".join(str(path) for path in looked)
        )
    run_dir = folder.path
    state = _try_load_state(run_dir)
    if state is None:
        raise RunStatusError(
            f"state.json for '{story_id}' at {run_dir} is missing or unreadable")
    age, quiet = run_figures(run_dir, now, state_changing_kinds())

    fields = [
        ("story id", state.story_id),
        ("status", state.status),
        ("current stage", state.current_stage or "-"),
        ("retry count", str(state.retry_count)),
        ("branch", state.branch),
        ("verification iterations", str(state.verification_iterations)),
        # The two counters above are scoped to the entry now running: a resume
        # restores the run's attempt allowance by zeroing them. Read alone they
        # would understate a resumed run, so the entry index and the total the
        # records actually hold sit beside them rather than in place of them.
        ("entry index", str(state.resume_count)),
        (
            "attempts this run",
            str(story_coordinator.accumulated_attempts(run_dir, state)),
        ),
        ("run folder", str(run_dir)),
        ("in this state for", duration(age)),
        ("quiet for", duration(quiet)),
    ]
    width = max(len(label) for label, _ in fields)
    lines = [f"{label.ljust(width)}  {value}" for label, value in fields]

    events = tail_events(run_dir)
    lines.append("")
    lines.append(f"last {TAIL_LINES} events:")
    lines.extend(events if events else ["(no events recorded)"])
    return "\n".join(lines)


def main(
    target_root: Path, story_id: str | None = None, *, details: bool = False
) -> int:
    """Print the requested status view; return a process exit code.

    The highlight is asked for only where standard output is a terminal, as
    `plan_run_offer.can_prompt` answers that, and NO_COLOR is unset or empty;
    anywhere else the output is plain text.
    """
    highlight = (plan_run_offer.can_prompt(sys.stdout)
                 and not os.environ.get(NO_COLOR))
    try:
        if story_id is None:
            print(format_listing(target_root, highlight=highlight,
                                 details=details))
        else:
            print(format_detail(target_root, story_id))
    except RunStatusError as error:
        print(f"l5-status: {error}", file=sys.stderr)
        return 1
    return 0
