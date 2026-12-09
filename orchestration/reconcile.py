"""Comparing each story's board item with where its own record says it is.

A story's item on the tracker is moved at the story's moments — planning,
planned, a run begun, a run finished and pushed — and each move is
best-effort: one that fails is one printed line, and a run reads nothing back.
So an item can stand in the wrong column with nothing noticing: a move that
failed while nobody watched, a finished run whose push did not land and whose
branch the developer later pushed by hand, a resumed run that announced no
fresh start. `l5-reconcile` hands over to `main` here, which compares every
story in flight with its item, reports each that disagrees, and with
`--apply` moves the item forward to where the story's record puts it.

**What the record says.** The stories are the listing `l5-status` shows,
`run_status.in_flight`, read as it is, and each story's expected moment comes
from the stage of its life that listing names: being planned or waiting for
approval is planning; approved and not yet run is planned; a run begun,
stopped or paused (the status a run records while it runs, the statuses a
stopped or paused run records, and the listing's labels for a branch stopped
or paused with no run folder) is in progress; and a finished story is ready
to merge only where the board could have been told at its completion — no
remote resolves and git could list the remotes, which is the completion's own
rule (`story_coordinator.BranchPush.may_announce`), or the remote holds the
finished work at its tip or past it, read back through
`story_coordinator.read_remote_standing` where this clone has the branch, or
taken from the remote-tracking ref's own word where only that ref carries it.
Otherwise a finished story is expected in progress, and its line says ready to
merge waits on the branch reaching the remote. A story recording no brief key,
and one at a stage no moment stands for — no plan on its branch, unreadable,
its tree missing — is named as not compared. So is one at a stage l5-reconcile
does not know, such as a status an older harness recorded or one written by
hand: its line names the stage, and its item is neither read nor moved.

**What the item says.** Each item is read by the tracker's status job,
carried only by a built-in adapter and held to item_update_timeout_seconds,
which reads without writing and answers which moments the item's column
stands for, the column and whether the item is closed, in the shape
`tracker_jobs` declares. An answer that cannot be read makes the exit status
non-zero; an adapter configured with no board says the tracker moves no item,
and the story is not compared.

**What `--apply` moves.** A disagreeing item is moved through
`story_coordinator.announce_status_of`, the one status move every moment uses,
and only forward in `item_update.STATUSES`. An item ahead of its record, a
closed item, and one whose key another story in flight also carries are
reported and left where they are. An item in no moment's column is moved. A
second run finds agreement and moves nothing.

**What it never does.** It writes nothing to git and never fetches: its only
contact with a remote is that bounded, prompt-free read-back. It refuses
before anything where the configuration names no adapter or reaches its
tracker in a way the harness cannot use, or where the bound cannot be read,
and otherwise compares every story before it exits — zero where every read
and every move succeeded, and non-zero otherwise.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, fields
from pathlib import Path

import git_remote
import harness_config
import item_update
import launching
import run_status
import story_coordinator
import tracker
import tracker_jobs

PROCESS = "l5-reconcile"

#: What the bound of one status read is called where it cannot be read.
WHAT_IS_BOUNDED = "reading one item's column"

def _status_while_running() -> str:
    """The status a run records while it runs: the default of the coordinator's
    run state's status field, read from that declaration."""
    return next(field.default for field in fields(story_coordinator.RunState)
                if field.name == "status")


#: The stages of a story's life the listing names, by the moment each stands
#: for. The listing renders a run folder's row under the status that run
#: recorded, so the run-in-progress group names those statuses — the one a run
#: records while it runs, and the ones a stopped or paused run records — beside
#: the listing's own labels for a branch stopped or paused with no run folder.
#: A stage in none of these groups, such as a status recorded by an older
#: harness or written by hand, is one l5-reconcile does not know: that story
#: is named as not compared, and its item is neither read nor moved.
PLANNING_STAGES = (run_status.BEING_PLANNED, run_status.WAITING_FOR_APPROVAL)
PLANNED_STAGES = (run_status.APPROVED_NOT_RUN,)
IN_PROGRESS_STAGES = (_status_while_running(),
                      *story_coordinator.CONTINUED_RUN_STATUSES,
                      run_status.STOPPED_NO_RUN_FOLDER,
                      run_status.PAUSED_NO_RUN_FOLDER)
FINISHED_STAGES = (story_coordinator.COMPLETED_EXECUTION_STATUS,
                   run_status.FINISHED_NOT_MERGED)
#: The stages no moment stands for: such a story is named as not compared.
UNCOMPARED_STAGES = (run_status.NO_PLAN_ON_BRANCH, run_status.UNREADABLE,
                     run_status.TREE_MISSING, run_status.MERGED,
                     run_status.NO_RECORDED_RUN)


@dataclass(frozen=True)
class Expected:
    """The moment a story's record puts its item at, or why none.

    `moment` is one of `item_update.STATUSES`, or "" where the story is not
    compared, `why` then saying why. `waits` is the clause a finished story
    expected in progress carries, saying what ready to merge waits on.
    """

    moment: str
    why: str = ""
    waits: str = ""


def _finished(target_root: Path, config: dict, row: run_status.Row) -> Expected:
    """Where a finished story's item belongs: ready to merge only where the
    board could have been told at its completion, and otherwise in progress,
    saying what ready to merge waits on."""
    ready, behind = item_update.READY_TO_MERGE, item_update.IN_PROGRESS
    branch = story_coordinator.story_branch(config, row.story_id)
    remote = git_remote.resolve(target_root, branch)
    if not remote:
        problem = git_remote.listing_problem(target_root, branch)
        if story_coordinator.BranchPush(list_problem=problem).may_announce:
            return Expected(ready)
        return Expected(behind, waits=(
            f"{ready} waits on knowing whether a remote holds {branch}: "
            f"{problem.rstrip('.')}"))
    if not story_coordinator.branch_exists(target_root, f"refs/heads/{branch}"):
        if row.where.startswith("branch "):
            # Only a remote-tracking ref carries the finished work, so that
            # ref's own word is that its remote holds it.
            return Expected(ready)
        return Expected(behind, waits=(
            f"{ready} waits on {branch}, which this clone does not have, being "
            f"known to be on {remote}"))
    standing = story_coordinator.read_remote_standing(target_root, remote, branch)
    if standing.contains_tip:
        return Expected(ready)
    return Expected(behind, waits=(
        f"{ready} waits on {branch} reaching {remote}: "
        f"{story_coordinator.remote_standing_account(standing, target_root)}"))


def expected_moment(target_root: Path, config: dict, row: run_status.Row) -> Expected:
    """The moment `row`'s story is expected at, from the stage the listing
    names, or why it is not compared."""
    if not row.brief_key:
        if row.unreadable:
            return Expected("", why=row.unreadable)
        return Expected("", why="it records no brief, so it has no item")
    if row.state in UNCOMPARED_STAGES:
        return Expected("", why=f"l5-status lists it as {row.state}, a stage no moment "
                                "stands for")
    if row.state in PLANNING_STAGES:
        return Expected(item_update.PLANNING)
    if row.state in PLANNED_STAGES:
        return Expected(item_update.PLANNED)
    if row.state in IN_PROGRESS_STAGES:
        return Expected(item_update.IN_PROGRESS)
    if row.state in FINISHED_STAGES:
        return _finished(target_root, config, row)
    return Expected("", why=f"l5-status lists it as {row.state}, a stage l5-reconcile "
                            "does not know")


def read_status(carrier, key: str, timeout: float,
                target_root: Path) -> tuple[tracker_jobs.StatusAnswer | None, str]:
    """`(answer, problem)` for asking the status job about `key`: the answer
    where it was read, and otherwise why not."""
    outcome = carrier.run(json.dumps({"key": key}).encode("utf-8"), timeout,
                          cwd=tracker.cwd_of(target_root), env=tracker.environment())
    told = outcome.stderr.decode("utf-8", "replace").strip()
    if outcome.launch_problem:
        return None, outcome.launch_problem
    if outcome.timed_out:
        return None, f"the read ran past its bound of {timeout:g} seconds and was stopped"
    if outcome.returncode != 0:
        said = tracker.tail(told)
        return None, (f"the status job exited {outcome.returncode}"
                      + (f": {said}" if said else " and said nothing"))
    try:
        return tracker_jobs.read_status_answer(
            outcome.stdout.decode("utf-8", "replace")), ""
    except ValueError as error:
        return None, f"the status job's answer could not be read: {error}"


def _where(answer: tracker_jobs.StatusAnswer) -> str:
    """Where an item stands, as a disagreement names it."""
    if not answer.column:
        return "in no column"
    if not answer.moments:
        return f"in {answer.column}, which stands for no moment"
    return f"in {answer.column} ({', '.join(answer.moments)})"


def _ahead(answer: tracker_jobs.StatusAnswer, moment: str) -> bool:
    """Whether the item's column stands for a moment later than `moment`."""
    order = item_update.STATUSES
    reached = [order.index(one) for one in answer.moments if one in order]
    return bool(reached) and max(reached) > order.index(moment)


def _left_because(answer: tracker_jobs.StatusAnswer, moment: str, shared: bool) -> str:
    """Why `--apply` leaves a disagreeing item where it is, or ""."""
    if answer.closed:
        return "the item is closed"
    if shared:
        return "another story in flight carries the same brief key"
    if _ahead(answer, moment):
        return "the item is ahead of its story's record, and an item is only moved forward"
    return ""


def reconcile(target_root: Path, config: dict, *, apply: bool, out=None, err=None,
              now: float | None = None) -> int:
    """Compare every story in flight with its item, moving each behind its
    record forward where `apply` asks; zero where every read and every move
    succeeded.

    The caller has already refused a configuration naming no adapter or
    carrying a tracker problem.
    """
    out = out or sys.stdout
    err = err or sys.stderr
    timeout, problem = item_update.bound_from(
        config.get(item_update.TIMEOUT_KEY), item_update.TIMEOUT_KEY,
        item_update.DEFAULT_TIMEOUT_SECONDS, WHAT_IS_BOUNDED)
    if problem:
        print(f"{PROCESS}: {problem}; nothing was compared", file=err)
        return 1
    carrier, problem = tracker.carrier(config, tracker.STATUS)
    if carrier is None:
        print(f"{PROCESS}: {problem or 'no adapter carries the status read'}; nothing "
              "was compared", file=err)
        return 1
    listing = run_status.in_flight(target_root, config,
                                   time.time() if now is None else now)
    if not listing.rows:
        print("no story is in flight, so there is nothing to compare", file=out)
        return 0
    carried = Counter(row.brief_key for row in listing.rows if row.brief_key)
    failed = False
    movable = False
    for row in listing.rows:
        named = row.name
        expected = expected_moment(target_root, config, row)
        if not expected.moment:
            print(f"{named}: not compared: {expected.why}", file=out)
            continue
        key, moment = row.brief_key, expected.moment
        answer, problem = read_status(carrier, key, timeout, target_root)
        if answer is None:
            print(f"{named}: the column of {key} could not be read, so it was not "
                  f"compared: {problem}", file=err)
            failed = True
            continue
        if not answer.board:
            print(f"{named}: not compared: the tracker moves no item, because its "
                  "adapter is configured with no board", file=out)
            continue
        waits = f" ({expected.waits})" if expected.waits else ""
        if moment in answer.moments:
            print(f"{named}: {key} is {_where(answer)}, where its record puts it"
                  f"{waits}", file=out)
            continue
        left = _left_because(answer, moment, carried[key] > 1)
        said = f"{named}: expected {moment}{waits}, but {key} is {_where(answer)}"
        if left:
            print(f"{said}; it is not moved, because {left}", file=out)
            continue
        if not apply:
            print(said, file=out)
            movable = True
            continue
        moved = story_coordinator.announce_status_of(
            key, row.story_id, config, target_root, moment)
        if moved is not None and moved.published:
            print(f"{said}; moved it to {moment}", file=out)
        else:
            reason = moved.reason if moved is not None else "nothing was invoked"
            print(f"{said}; moving it to {moment} did not succeed: {reason}", file=err)
            failed = True
    for note in listing.notes:
        print(f"note: {note}", file=out)
    if movable:
        print(f"Run {story_coordinator.reconcile_command()}"
              f"{launching.where_printed_commands_run()} to move each item that is "
              "behind its story's record.", file=out)
    return 1 if failed else 0


def main(target_root: Path, config: dict, *, apply: bool, out=None, err=None) -> int:
    """Refuse a configuration `l5-reconcile` cannot use, before anything, and
    otherwise compare every story in flight with its item."""
    err = err or sys.stderr
    problems = tracker.problems(config)
    if problems:
        print(tracker.refusal_text(target_root, problems), file=err)
        return 1
    if not tracker.adapter_named(config):
        shipped = " or ".join(f"adapter: {name}" for name in sorted(tracker.shipped()))
        print(f"{PROCESS}: {target_root / harness_config.CONFIG_PATH} names no tracker "
              "adapter, so no item's column can be read; l5-reconcile reads it through "
              f"a built-in adapter alone. Name one in its tracker block ({shipped})",
              file=err)
        return 1
    return reconcile(target_root, config, apply=apply, out=out, err=err)
