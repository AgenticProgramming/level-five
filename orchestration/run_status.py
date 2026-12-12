"""Read-only status of every story in flight, wherever its work lives.

All logic for the l5-status command lives here; the script only parses
arguments and delegates. Nothing in this module writes anything — no file, ref
or lock in any tree or git directory — and it fetches nothing, contacts no
remote, asks the tracker nothing and builds no transport. Every question it
asks of git is a local read. That is true of both listings and of the detail
view: a brief key given to `l5-status` is resolved by `story_lookup` — the one
place that asks the target's tracker (its adapter or its query command), once — before anything here is
asked, and `l5-status` hands this module only a story number. The one function
here handed a brief key is `recorded_elsewhere`, which `l5-plan` asks: it
compares that key for equality with the keys stories recorded and asks no
tracker.

Every row and the detail view name a story the way every line the harness
prints does, through `brief_key.story_name`: the brief's recorded label, else
its recorded key, then the story number in parentheses, or the number alone.
The key and label are read off the story's artifact — committed on its branch,
in a tree standing on it, or uncommitted in a planning worktree — or, for a
plan not yet approved, off its planning record, and they ride on each row so
`story_lookup` and `story_picker` find and name stories from this one
enumeration rather than building another.

Planning sessions and runs work in trees of their own beside the repository,
so the listing is built from every working tree the repository has
(`worktrees.working_trees`) and every story branch this clone knows
(`story_ids.story_branch_refs`), not from the run folders of the tree it was
invoked from. The trees planning created (`plan_approval.planning_trees`) are
read once per listing, and every decision about a plan below is made over that
one reading:

  * a tree standing on a story branch holds that story's run folder, read
    through `story_coordinator.load_state` and rendered as the state records it
    — this module names no run status of its own — except that a run recorded
    as running whose run lock no process holds is one whose process has gone,
    and is shown as `PROCESS_GONE`. Where no tree holds the
    story's run folder, the story is put to `plan_approval.waiting_among`, the
    decision the run-time lookup makes: where it offers the story's plan
    unrefused, the story is waiting for approval in the tree it offers the
    plan from, which may be this tree — what a run-time approval that failed
    after placing the plan leaves — or another planning tree. Otherwise the
    story is labelled by the branch rule below. A plan sitting uncommitted in
    a tree planning did not create, the developer's own checkout among them,
    is one the lookup never offers, so it is never listed as waiting;
  * a tree planning created is a planning tree, standing on a branch or not.
    Each plan it holds is put to `waiting_among`, so a plan is listed as
    waiting for approval, under the id it carries, only where running that id
    would offer it; a plan the lookup would refuse is not listed as waiting,
    and the listing's notes say why, naming the plan, the tree, and either the
    id it must carry or, where the tree also holds that id's own plan, the id
    whose run offers it; or else each tree holding the id. A planning tree
    standing on no branch has the id it holds listed as being planned wherever
    no plan in the tree is offered under it. A planning tree standing on a
    branch is never listed as being planned: its story's row is the branch's;
  * a story branch no tree stands on that carries commits the base does not
    have is the story's work too, labelled by the branch rule.

The branch rule labels a story with no run folder from what its branch
carries, and is the same rule whether or not a tree stands on the branch:
finished and waiting to be merged where the branch carries the story's
completion commit (`story_coordinator.completion_commits`); otherwise stopped
or paused, by whether the newest of the story's escalation and pause commits on
the branch is an escalation (a subject `story_coordinator.escalated_story`
reads as naming the story) or a pause (`story_coordinator.paused_story`);
otherwise approved and not yet run where the branch carries the story's plan
committed (`story_coordinator.story_on_branch`); otherwise no plan on its
branch, which is what the developer's own checkout standing on a story branch
with nothing committed reads as, and what a tree a failed approval left with
its plan deleted reads as. These rows are aged from the branch's tip commit.

Waiting for approval means the run-time lookup, `find_waiting_plan`, would find
the plan and offer it. It does not mean the checks the approval makes once it
is asked would pass — a terminal to ask at, the planning lock, nothing else
changed in the planning worktree, a readable planning record, a loadable
workflow, a usable base and remote, a story branch carrying nothing the base
lacks. Those are the approval's and not this listing's: the planning lock is
never taken or looked at and the network is never reached.

Whether a run recorded as running is still going is asked of its run lock, by
the look the coordinator makes (`story_coordinator.look_at_run`), which keeps
nothing and writes nothing. A killed run goes on recording itself as running,
so its status alone cannot say. A run whose lock has no file, or cannot be
read, is shown as it recorded itself. The same answer is in the listing, in
the detail view, in the list `l5-run` shows and in what `l5-reconcile`
compares, because each of them takes it from here. A run recorded as anything
else is shown as that, whether or not its process is still going: one waiting
in place for a usage limit is paused, and says so. The list `l5-run` shows,
which offers no story whose run is going, asks that of the lock for itself.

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
the caller asks, which `main` does where the colour rule every command shares
allows it: standard output a terminal, NO_COLOR unset or empty, and on Windows
a console made to interpret colour.

The detail view of one story also says who started its run and, where a
resume is recorded, who last resumed it, each with the source the run recorded
it from, read off the run's state: plainly that no identity was given where
none was, and that the run predates the record where its state carries none.
The listing keeps its columns.
"""
from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

import brief_key
import git_process
import harness_config
import outbox
import outbox_sweep
import plan_approval
import plan_run_offer
import requester
import run_display
import story_coordinator
import story_ids
import worktrees

TAIL_LINES = 10

#: The stages of a story's life no run state records, worded once here and
#: read by the tests rather than spelled again. A run's own status is never
#: among them: it is rendered as the state records it. `PROCESS_GONE` is what
#: stands in place of that status where a run recorded as running has no
#: process left to run it, which is the one thing its state cannot record.
PROCESS_GONE = "stopped, its process has gone"
BEING_PLANNED = "being planned"
WAITING_FOR_APPROVAL = "waiting for approval"
APPROVED_NOT_RUN = "approved, not yet run"
FINISHED_NOT_MERGED = "finished, waiting to merge"
STOPPED_NO_RUN_FOLDER = "stopped, no run folder found"
PAUSED_NO_RUN_FOLDER = "paused, no run folder found"
NO_PLAN_ON_BRANCH = "no plan on its branch"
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
#: anything but the empty string: the one the shared colour rule reads.
NO_COLOR = run_display.NO_COLOR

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
    brief_key: str = ""
    brief_label: str = ""
    unreadable: str = ""

    @property
    def name(self) -> str:
        """The story as every line names it, composed from its recorded fields."""
        return brief_key.story_name(self.story_id, self.brief_key, self.brief_label)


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


#: The file a run records its events in, one to a line.
EVENTS_LOG = "events.log"

#: The most read from a log at once.
PIECE_BYTES = 256 * 1024


def last_lines(
    path: Path, count: int, *, enough: int | None = None
) -> tuple[list[bytes], int]:
    """The last `count` finished lines of the file at `path`, and the place in
    it they end at.

    Read backwards from the end a piece of `PIECE_BYTES` at a time, so however
    large the file is only its end is read. A line ends at a line feed and
    nowhere else, and is given without it; what stands after the last line
    feed is not a finished line, is not given, and begins at the place
    answered. Once `enough` bytes have been read, where it is given, the lines
    found by then are all that is given, and a line longer than that is still
    read back to its beginning to find where the last finished line ends. A
    file that cannot be read raises the `OSError` the system gave.
    """
    with open(path, "rb") as log:
        start = size = log.seek(0, os.SEEK_END)
        pieces: list[bytes] = []
        feeds = 0
        while start and feeds <= count and not (
                enough is not None and size - start >= enough and feeds):
            begin = max(0, start - PIECE_BYTES)
            log.seek(begin)
            piece = log.read(start - begin)
            pieces.append(piece)
            feeds += piece.count(b"\n")
            start = begin
    tail = b"".join(reversed(pieces))
    finished, feed, unfinished = tail.rpartition(b"\n")
    if not feed:
        return [], start
    lines = finished.split(b"\n")
    if start:
        # Where the reading stopped is the middle of a line, not its start.
        lines = lines[1:]
    return lines[-count:] if count else [], start + len(tail) - len(unfinished)


def tail_events(run_dir: Path, count: int = TAIL_LINES) -> list[str]:
    """The last lines of a run's events.log, its last one whether or not it is
    finished, or nothing where the run has none."""
    path = run_dir / EVENTS_LOG
    if not path.is_file():
        return []
    finished, end = last_lines(path, count)
    with open(path, "rb") as log:
        log.seek(end)
        unfinished = log.read()
    text = b"\n".join([*finished, unfinished]).decode("utf-8", "replace")
    return text.splitlines()[-count:]


def state_shown(
    folder: RunFolder, story_id: str
) -> tuple[story_coordinator.RunState | None, str]:
    """A run's state, and the state it is shown in: the status it recorded,
    `PROCESS_GONE` where it recorded itself as running and no process holds
    its run lock, or `UNREADABLE`.

    The one place that decides it. Only a run recorded as running is asked
    about, because that is the one status that says a process is going and so
    the one a process that has gone makes untrue. Any other is shown as it was
    recorded, and is no evidence that no process is going: a run waiting in
    place for a usage limit records itself as paused. A run writes how it
    ended before it lets its lock go, so where the lock is found free the
    state is read again: one that ended between the first reading and the look
    is shown as it ended.
    """
    state = _try_load_state(folder.path)
    if state is None or state.status != story_coordinator.RUNNING_STATUS:
        return state, state.status if state else UNREADABLE
    common, _ = worktrees.common_git_dir(folder.tree)
    if common is None or story_coordinator.run_is_going(
            story_coordinator.look_at_run(common, story_id), state.status):
        return state, state.status
    state = _try_load_state(folder.path)
    if state is not None and state.status == story_coordinator.RUNNING_STATUS:
        return state, PROCESS_GONE
    return state, state.status if state else UNREADABLE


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
    result = git_process.git(root, "log", "-1", "--format=%ct", ref)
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


def stage_at(run_dir: Path, when: float) -> str:
    """The stage whose agent a run had started last at `when`, or "" where its
    history records none.

    Read off the same execution-history.json `run_figures` reads, whose
    entries name the stage each start is of. A history that cannot be read
    raises, so `l5-watch`, which asks, can say it once.
    """
    history = story_coordinator.load_history(run_dir)
    started = [
        entry for entry in history
        if isinstance(entry, dict) and entry.get("event") == "stage-started"
        and isinstance(entry.get("stage"), str)
    ] if isinstance(history, list) else []
    by_then = [entry for entry in started
               if (_stamp(entry.get("timestamp")) or 0.0) <= when]
    last = (by_then or started)[-1:]
    return last[0]["stage"] if last else ""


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
    if git_process.git(target_root, "rev-parse", "--verify", "--quiet", name).returncode == 0:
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
    result = git_process.git(root, "rev-list", "--count", ref, "--not", *base.refs)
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
    state, shown = state_shown(folder, story_id)
    if state is None:
        return Row(story_id, shown, age=age, quiet=quiet,
                   where=str(folder.tree))
    return Row(
        story_id,
        shown,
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

    Asked of every tree planning created, standing on a branch or not. Each
    plan the tree holds is put to `plan_approval.waiting_among`, the decision
    the run-time lookup makes, over every tree planning created: a plan the
    lookup would offer from this tree is listed as waiting for approval under
    the id it carries, and a plan it would refuse is not listed as waiting —
    the refusal, naming the plan, the tree, and either the id it must carry or,
    where the tree also holds that id's own plan, the id whose run offers it;
    or else each tree holding the id, is returned as a note keyed by the id it
    is about. The text is the lookup's own, read from `waiting.refused`.

    A tree standing on no branch has the id it holds listed as being planned
    wherever no plan in the tree is offered under it, and is listed as gone
    where it is missing from disk. A tree standing on a branch gets neither
    row: the story of a story branch is the branch's row, which says where the
    tree is gone too. No planning lock is taken or probed.
    """
    tree = planning.worktree
    if not tree.exists():
        if planning.branch:
            return [], {}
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
    if not planning.branch and planning.held_id not in {row.story_id for row in rows}:
        record, _ = worktrees.git_path(tree, plan_approval.PLANNING_RECORD)
        rows.append(Row(planning.held_id, BEING_PLANNED,
                        age=_since(_mtime(record), now), where=str(tree)))
    return rows, notes


def branch_label(root: Path, ref: str, story_id: str, config: dict) -> str:
    """The branch rule: what a story with no run folder is, read off what its
    branch carries.

    The one rule for both paths that label such a story — a tree standing on
    the branch and a branch no tree stands on — so the label does not change
    with whether some folder has the branch checked out. In order: finished
    and waiting to be merged where the branch carries the story's completion
    commit; otherwise stopped or paused, by whether the newest of the story's
    escalation and pause commits on the branch is an escalation or a pause;
    otherwise approved and not yet run where the branch carries the story's
    plan committed; otherwise no plan on its branch.

    Each kind of commit is recognised through the coordinator's own reader —
    `completion_commits`, `escalated_story`, `paused_story` and
    `story_on_branch` — and the subjects put to the two subject readers come
    from `_commit_records`, the read of a ref's history `completion_commits`
    itself makes, newest first, so no second pattern for any of them is
    written here. A commit of neither kind after an escalation
    or a pause changes nothing: the newest of the two kinds decides.
    """
    if story_coordinator.completion_commits(root, ref, story_id):
        return FINISHED_NOT_MERGED
    for _, subject, _ in story_coordinator._commit_records(root, ref):
        if story_coordinator.escalated_story(subject) == story_id:
            return STOPPED_NO_RUN_FOLDER
        if story_coordinator.paused_story(subject) == story_id:
            return PAUSED_NO_RUN_FOLDER
    stories = harness_config.stories_dir(config)
    plan = story_coordinator.story_on_branch(root, ref, f"{stories}/{story_id}.yaml")
    return APPROVED_NOT_RUN if plan is not None else NO_PLAN_ON_BRANCH


def _offered_plan(
    waiting: plan_approval.Waiting,
    planning_trees: list[plan_approval.PlanningTree],
) -> Path | None:
    """The file of the plan `waiting` offers, read from the planning tree it
    offers it from."""
    for planning in planning_trees:
        if _same(planning.worktree, waiting.worktree):
            return planning.plans.get(waiting.story_id)
    return None


def _branch_tree_row(
    story_id: str,
    tree: Path,
    branch: str,
    target_root: Path,
    config: dict,
    trees: list[tuple[Path, str]],
    planning_trees: list[plan_approval.PlanningTree],
    now: float,
    kinds: frozenset[str],
) -> Row:
    """The row of a story whose branch a tree stands on.

    The run folder comes first. Where there is none, the story is put to
    `plan_approval.waiting_among` over the planning trees the listing read
    once, and is waiting for approval exactly where that decision offers its
    plan unrefused, in the tree it offers the plan from — this tree, which is
    what a run-time approval that failed after placing the plan leaves, or
    another planning tree — aged from when that plan file was last written. A
    plan the lookup refuses is noted by the planning pass, which reads this
    tree too where planning created it. Otherwise the story is labelled by the
    branch rule, `branch_label`, aged from the branch's tip commit.
    """
    if not tree.exists():
        return Row(story_id, TREE_MISSING, where=str(tree))
    folder, _ = find_run_folder(story_id, config, trees, home=tree)
    if folder is not None:
        return _run_row(story_id, folder, now, kinds)
    waiting = plan_approval.waiting_among(planning_trees, target_root, config, story_id)
    if waiting is not None and not waiting.refused:
        return Row(story_id, WAITING_FOR_APPROVAL,
                   age=_since(_mtime(_offered_plan(waiting, planning_trees)), now),
                   where=str(waiting.worktree))
    return Row(story_id, branch_label(tree, branch, story_id, config),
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
    """The row of a story whose unmerged branch no tree stands on: its run
    folder's where some tree holds one, and otherwise the branch rule,
    `branch_label`, the rule a tree standing on the branch is labelled by
    too, aged from the branch's tip commit."""
    folder, _ = find_run_folder(story_id, config, trees)
    if folder is not None:
        return _run_row(story_id, folder, now, kinds)
    return Row(
        story_id,
        branch_label(target_root, ref, story_id, config),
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

    A tree standing on a story branch is read first, then every planning tree,
    then a story branch no tree stands on, so each story appears once. The
    planning trees are read once, before anything else is decided, and that
    one reading is handed to every decision about a plan: the row of a tree
    on a story branch and the planning pass alike ask
    `plan_approval.waiting_among` over it, so every row of one listing is
    decided over the same trees, and a plan is listed as waiting for approval
    exactly where running its story would offer it. A story with no run
    folder and no plan offered is labelled by `branch_label` on both paths. A
    story whose finishing commit the base carries is left out, wherever its
    work is. A run recorded as running whose process has gone is shown as
    that, by `state_shown`.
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

    # The trees planning created are read once, and every decision about a
    # plan below — the row of a tree on a story branch and the planning pass
    # alike — is put to the run-time lookup's own decision over that reading.
    planning_trees = plan_approval.planning_trees(target_root, config)

    for story_id, (tree, branch) in on_branch.items():
        if story_id not in base.merged:
            rows[story_id] = _branch_tree_row(
                story_id, tree, branch, target_root, config, trees,
                planning_trees, now, kinds)

    refusals: dict[str, str] = {}
    for planning in planning_trees:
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

    return Listing(
        [with_recorded_brief(rows[key], target_root, config, planning_trees)
         for key in sorted(rows)],
        notes,
        base,
    )


def _stories_relative(config: dict, story_id: str) -> str:
    return f"{harness_config.stories_dir(config)}/{story_id}.yaml"


def _brief_from_text(text: str) -> tuple[str, str] | None:
    """The key and label an artifact records, or None where it cannot be read."""
    parsed = story_coordinator.read_story(text).parsed
    if parsed is None:
        return None
    return brief_key.key_of(parsed), brief_key.label_of(parsed)


def _artifact_on_story_branch(
    target_root: Path, config: dict, story_id: str, relative: str
) -> tuple[str | None, str]:
    """The story's artifact as its branch carries it, and where it was read.

    The local story branch first, then each remote-tracking ref that is the
    story's branch; (None, "") where none carries the artifact. Reads only.
    """
    branch = story_coordinator.story_branch(config, story_id)
    text = story_coordinator.story_on_branch(target_root, branch, relative)
    if text is not None:
        return text, f"{relative} on {branch}"
    for ref in story_ids.story_branch_refs(target_root, config):
        owner, short = _story_of_ref(config, ref)
        if owner != story_id or short == branch:
            continue
        text = story_coordinator.story_on_branch(target_root, short, relative)
        if text is not None:
            return text, f"{relative} on {short}"
    return None, ""


def _recorded_brief(
    target_root: Path, config: dict, story_id: str, tree: Path | None = None
) -> tuple[str, str]:
    """The brief key and label the story's artifact records, ("", "") for none.

    Read from `tree` where it holds the artifact, and otherwise from the
    story's branch — which is where an unmerged story's artifact is when its
    run folder sits in a tree standing elsewhere, such as the primary checkout
    moved back to the base.
    """
    relative = _stories_relative(config, story_id)
    text = None
    if tree is not None:
        artifact = tree / relative
        if artifact.is_file():
            try:
                text = artifact.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                text = None
    if text is None:
        text, _ = _artifact_on_story_branch(target_root, config, story_id, relative)
    found = _brief_from_text(text) if text is not None else None
    return found or ("", "")


def name_of(
    target_root: Path, config: dict, story_id: str, tree: Path | None = None
) -> str:
    """The story as every line names it, from the brief its artifact records in
    `tree` or on its branch, or its number alone where neither can be read."""
    return brief_key.story_name(
        story_id, *_recorded_brief(target_root, config, story_id, tree))


def with_recorded_brief(
    row: Row,
    target_root: Path,
    config: dict,
    planning: list | None = None,
) -> Row:
    """`row` carrying the brief key and label its story recorded.

    Read off the story's artifact where the row's work is — a tree it names,
    or the branch it names — falling back to the story's own branch where the
    tree the row names holds no artifact for it (a run folder in a tree that
    does not stand on the story's branch, such as the primary checkout moved
    back to the base), and, where no artifact there records a key, off the
    planning record of the planning worktree holding the story's id, which is
    where a plan not yet approved keeps the key it was planned from. Where the
    row's work is, as its WHERE column shows it, is left as it is. An
    artifact or planning record that could not be read is said in
    `unreadable`, so a refusal can name it. Reads only; asks no tracker.
    """
    relative = _stories_relative(config, row.story_id)
    text: str | None = None
    source = ""
    if row.where.startswith("branch "):
        ref = row.where[len("branch "):]
        text = story_coordinator.story_on_branch(target_root, ref, relative)
        source = f"{relative} on {ref}"
    elif row.where:
        candidate = Path(row.where) / relative
        if candidate.is_file():
            source = str(candidate)
            try:
                text = candidate.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as error:
                return replace(row, unreadable=f"{source} could not be read: {error}")
        else:
            text, source = _artifact_on_story_branch(
                target_root, config, row.story_id, relative)
    key, label, unreadable = "", "", ""
    if text is not None:
        found = _brief_from_text(text)
        if found is None:
            unreadable = f"{source} could not be read as a story artifact"
        else:
            key, label = found
    if not key:
        for tree in planning or ():
            if tree.held_id != row.story_id:
                continue
            if tree.record.problems:
                unreadable = unreadable or (
                    f"the planning record in {tree.worktree} could not be read: "
                    + "; ".join(tree.record.problems)
                )
            elif tree.record.present and tree.record.brief_key:
                key = tree.record.brief_key
                label = tree.record.brief_label
            break
    if not (key or label or unreadable):
        return row
    return replace(row, brief_key=key, brief_label=label, unreadable=unreadable)


# --------------------------------------------------------------------------
# Every story the repository knows
# --------------------------------------------------------------------------


def _committed_plans(primary: Path, config: dict) -> set[str]:
    """The story ids of the plans committed in the primary tree's stories
    directory."""
    stories = harness_config.stories_dir(config)
    listed = git_process.git(primary, "ls-tree", "-r", "--name-only", "HEAD", "--", stories)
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


def every_story(target_root: Path, config: dict, now: float | None = None) -> list[Row]:
    """Every story this clone knows, as this module enumerates them, once each.

    The stories in flight first, then every other story the repository knows,
    so a story `l5-status` lists is a story a brief key can find. This is the
    one enumeration the lookup, the list and `l5-plan`'s choice of how to name
    a story in a printed command all read.
    """
    listing = in_flight(target_root, config, time.time() if now is None else now)
    others, _ = every_known(target_root, config, listing)
    return list(listing.rows) + list(others)


def recorded_elsewhere(
    key: str, story_id: str, target_root: Path, config: dict, now: float | None = None
) -> bool:
    """Whether a story other than `story_id` this clone knows records `key`.

    Compared for equality with each story's recorded brief key and for nothing
    else, over the enumeration a lookup searches — merged stories included —
    so a printed `l5-run <key>` is one the lookup would not refuse as naming
    more than one story. Asks no tracker.
    """
    return bool(key) and any(
        row.brief_key == key and row.story_id != story_id
        for row in every_story(target_root, config, now)
    )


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
    texts = _committed_texts(
        primary, [_stories_relative(config, row.story_id) for row in rows])
    for index, row in enumerate(rows):
        relative = _stories_relative(config, row.story_id)
        text = texts.get(relative)
        if text is None:
            continue
        found = _brief_from_text(text)
        if found is None:
            # Said on the row in the form `with_recorded_brief` says it, so a
            # refusal names an artifact on the base that might be the story a
            # key was planned from, rather than dropping it without a word.
            rows[index] = replace(
                row,
                unreadable=f"{relative} committed on the base could not be read "
                f"as a story artifact",
            )
        else:
            rows[index] = replace(row, brief_key=found[0], brief_label=found[1])
    return rows, notes


def _committed_texts(root: Path, relatives: list[str]) -> dict[str, str]:
    """The text HEAD holds at each path, read in one `git cat-file --batch`.

    One process rather than one per story, because the repository may know
    hundreds of stories; a path HEAD does not hold is simply absent from the
    answer, and a git that cannot be run answers nothing.
    """
    if not relatives:
        return {}
    try:
        result = git_process.git(
            root, "cat-file", "--batch",
            input="".join(f"HEAD:{relative}\n" for relative in relatives).encode(),
            as_bytes=True,
        )
    except OSError:
        return {}
    if result.returncode != 0:
        return {}
    out, texts, position = result.stdout, {}, 0
    for relative in relatives:
        end = out.find(b"\n", position)
        if end < 0:
            break
        header = out[position:end].split()
        position = end + 1
        if len(header) != 3 or header[1] != b"blob":
            continue
        size = int(header[2])
        texts[relative] = out[position:position + size].decode("utf-8", "replace")
        position += size + 1
    return texts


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
        (row.name, row.state, row.stage, row.retries,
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

    Each pending entry is named beneath it with why it waits — the reason
    its last attempt recorded, or that it has not yet been offered to the
    tracker — and the item an earlier attempt already made, in the words
    `outbox_sweep.waiting_reason` composes for every report of a pending
    entry. A failed entry is named with its last error, and with that item
    too where its record carries one.

    The entries a sweep holds are read too, from the in-flight directory
    beneath the queue, on the queue's terms: a claimed entry is the pending
    entry it was, so it is counted among the pending in the headline, and a
    line beneath says how many of the pending a sweep holds — being filed now,
    or left by a sweep that stopped, which a later sync returns to the queue.
    A file there that cannot be read as an entry is named as a poisoned queue
    file is, and counted with them. Without this an entry being filed would
    read, for the length of the filing, as never written down, and the queue
    as empty.

    A queue directory that does not exist is an empty queue rather than an
    error, which `entry_files` already answers, and the same holds of an
    in-flight directory, which exists only while a sweep holds something. One
    that cannot be listed is reported as such, naming which it was, and the
    sections beside it are still printed. A queue whose entries cannot be
    judged, because the harness's own entry shape cannot be loaded, is
    reported the same way, as not read, naming the shape's file — its entries
    are not called poisoned, since nothing about them was judged.
    """
    queue = outbox.queue_dir(target_root)
    in_flight = outbox.in_flight_beside(queue)
    try:
        files = outbox.entry_files(queue)
    except OSError as error:
        return [f"outbox: the queue could not be read: {error}", f"  at {queue}"]
    try:
        held_files = outbox.entry_files(in_flight)
    except OSError as error:
        return [f"outbox: the entries a sweep holds could not be read: {error}",
                f"  at {in_flight}"]

    if files or held_files:
        reason = outbox.entry_shape_problem(harness_root)
        if reason:
            return [f"outbox: the queue was not read: {reason}", f"  at {queue}"]

    pending: list[outbox.Waiting] = []
    landed: list[str] = []
    failed: list[tuple[str, str, str]] = []
    poisoned: list[outbox.Poisoned] = []
    held = 0
    for path, named in ([(one, one.name) for one in files]
                        + [(one, f"{outbox.IN_FLIGHT_DIR}/{one.name}")
                           for one in held_files]):
        entry, problems = outbox.read_entry(path, harness_root)
        if entry is None:
            poisoned.append(outbox.Poisoned(named, tuple(problems)))
            continue
        state = entry["state"]
        if state == outbox.LANDED:
            landed.append(entry["key"])
        elif state == outbox.FAILED:
            reference = entry.get("reference")
            failed.append((entry["key"], entry.get("last_error", ""),
                           reference if isinstance(reference, str) else ""))
        else:
            pending.append(outbox.waiting(entry))
            if path.parent == in_flight:
                held += 1

    summary = outbox.Summary(
        landed=len(landed),
        pending=len(pending),
        failed=len(failed),
        poisoned=len(poisoned),
        landed_keys=tuple(landed),
        pending_keys=tuple(record.key for record in pending),
        failed_keys=tuple(key for key, _, _ in failed),
        poisoned_files=tuple(poisoned),
        transport=False,
    )
    lines = [outbox_sweep.counts(summary), f"  at {queue}"]
    if held:
        lines.append(
            f"  held by a sweep: {held} of the pending, being filed now or "
            f"left by a sweep that stopped, which a later sync returns to the "
            f"queue")
    for record in pending:
        lines.append(f"  pending: {record.key}")
        lines.append(f"      {outbox_sweep.waiting_reason(record)}")
    for key, last_error, reference in failed:
        lines.append(f"  failed: {key}")
        lines.append(f"      {last_error or 'no error was recorded'}")
        if reference:
            lines.append(f"      {outbox_sweep.item_already_made(reference)}")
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


#: What the one-story view says in place of an identity where the run's state
#: carries no source: the run predates the record of who asked for it.
NOT_RECORDED = "not recorded (the run predates the record)"

#: What it says where the source says no identity was given.
NONE_GIVEN = "no identity given"

#: How the view names each source a recorded identity came from.
SOURCE_WORDS = {
    requester.SUPPLIED: f"given with {requester.OPTION}",
    requester.GIT: "read from git",
}


def requester_said(identity: str, source: str) -> str:
    """Who asked, and from which source, as the one-story view prints it.

    An empty source is a run that predates the record and says so plainly; a
    source of none says no identity was given; any other names the identity
    and where it came from. A source this module does not name is printed as
    recorded, beside the identity, rather than dropped.
    """
    if not source:
        return NOT_RECORDED
    if source == requester.NONE:
        return NONE_GIVEN
    return f"{identity} ({SOURCE_WORDS.get(source, source)})"


def format_detail(
    target_root: Path, story_id: str, *, now: float | None = None
) -> str:
    """One story's run: its state, where its folder is, both figures, who
    started it and who last resumed it, and its most recent events.

    The run folder is found the way the listing finds one, so a run working in
    its own worktree is found from any tree. A story with no run folder in any
    tree fails, naming every runs directory looked in.

    Who started the run is said on every view, with its source, and plainly
    where no identity was given or the run predates the record; who last
    resumed it is said only where a resume is recorded. Both lines come after
    every line the view printed before they existed, which print as they did.
    A run recorded as running whose process has gone is shown as that in place
    of its status, as the listing shows it.
    """
    config = harness_config.load_config(target_root)
    now = time.time() if now is None else now
    trees = worktrees.working_trees(target_root)
    named = name_of(target_root, config, story_id)
    if trees:
        home = worktrees.find(
            target_root, story_coordinator.story_branch(config, story_id))
        folder, looked = find_run_folder(story_id, config, trees, home)
    else:
        folder, looked = find_run_folder(story_id, config, [(target_root, "")])
    if folder is None:
        raise RunStatusError(
            f"no run folder for {named} in any working tree; looked in: "
            + ", ".join(str(path) for path in looked)
        )
    run_dir = folder.path
    recorded = _recorded_brief(target_root, config, story_id, folder.tree)
    named = brief_key.story_name(story_id, *recorded)
    state, shown = state_shown(folder, story_id)
    if state is None:
        raise RunStatusError(
            f"state.json for {named} at {run_dir} is missing or unreadable")
    age, quiet = run_figures(run_dir, now, state_changing_kinds())

    fields = [
        ("story", brief_key.story_name(state.story_id, *recorded)),
        ("story id", state.story_id),
        ("status", shown),
        ("current stage", state.current_stage or "-"),
        ("retry count", str(state.retry_count)),
        ("branch", state.branch),
        ("verification iterations", str(state.verification_iterations)),
        # The two counters above are scoped to the entry now running: a resume
        # that re-enters the run restores its attempt allowance by zeroing
        # them, while a paused run's resume and a re-run of a check that could
        # not run continue the entry and leave them as they were. Read alone they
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
    # The width is taken from the lines above alone, so the lines below never
    # move the alignment of a line the view printed before they existed.
    width = max(len(label) for label, _ in fields)
    fields.append(
        ("started by", requester_said(state.started_by, state.started_by_source))
    )
    if state.last_resumed_by_source:
        fields.append((
            "last resumed by",
            requester_said(state.last_resumed_by, state.last_resumed_by_source),
        ))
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

    The highlight is asked for only where the one colour rule every command
    shares, `run_display.coloured`, allows colour on standard output: a
    terminal, as `plan_run_offer.can_prompt` answers that, NO_COLOR unset or
    empty, and on Windows a console made to interpret it, whose mode is put
    back once the view is printed. Anywhere else the output is plain text.
    """
    with run_display.coloured(sys.stdout) as highlight:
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
