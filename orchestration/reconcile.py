"""Comparing each story's board item with where its own record says it is.

A story's item on the tracker is told of the story's moments — planning,
planned, a run begun, a run finished and pushed — and is given a copy of the
story's plan when the plan is approved. Each is best-effort: one that fails is
one printed line, and a run reads nothing back. So an item can stand in the
wrong column, or lack its story's copy, with nothing noticing: a move or a
copy that failed while nobody watched, an approval or a finished run whose push
did not land and whose branch the developer later pushed by hand, a resumed
run that announced no fresh start. `l5-reconcile` hands over to `main` here,
which compares every story in flight with its item, reports each that
disagrees or lacks its copy, and with `--apply` moves the item forward to
where the story's record puts it and puts the copy there.

**What the record says.** The stories are the listing `l5-status` shows,
`run_status.in_flight`, read as it is, and each story's expected moment comes
from the stage of its life that listing names:

- being planned or waiting for approval is planning;
- approved and not yet run is planned only where the remote holds the plan, as
  an approval tells the board only of a plan whose push landed, or where git
  answered that the repository has no remote. Otherwise it is planning, and
  its line says what planned waits on;
- a run begun, stopped or paused (the status a run records while it runs, the
  statuses a stopped or paused run records, and the listing's labels for a
  branch stopped or paused with no run folder) is in progress;
- a finished story is ready to merge only where the board could have been
  told at its completion: git answered that there is no remote, or the remote
  holds the finished work at its tip or past it. Otherwise it is expected in
  progress, and its line says what ready to merge waits on.

A story recording no brief key, and one at a stage no moment stands for — no
plan on its branch, unreadable, its tree missing — is named as not compared.
So is one at a stage l5-reconcile does not know, such as a status an older
harness recorded or one written by hand: its line names the stage, and its
item is neither read nor written.

**What the remote holds** is one reading, `remote_word`, shared by approved
stories, finished ones and a missing copy. Where no remote resolves, the
completion's own rule (`story_coordinator.BranchPush.may_announce`) tells a
repository with none from one whose remotes git could not list. Where only a
remote-tracking ref carries the branch, that ref's own word is taken.
Otherwise the remote is read through `story_coordinator.read_remote_standing`.
The two questions differ in which remote is asked and in what it must hold.
A finished story asks the remote that answers for its branch about the
branch's tip, because a merge from the remote would miss a commit the remote
lacks. A plan asks the remote that answers for the developer's checkout as it
stands when l5-reconcile runs, which is where an approval pushes, or the story
branch's own where it tracks one, and whether that remote's copy of the branch
carries the plan committed: the branch alone proves nothing, because reserving
a story's number pushes it there without the plan, and a plan that landed is
there whatever either clone has committed since.

**What the item says.** Each item is read by the tracker's status job,
carried only by a built-in adapter and held to item_update_timeout_seconds,
which reads without writing and answers which moments the item's column
stands for, the column, whether the item is closed, whether a board is
configured and which stories' copies the item carries, in the shape
`tracker_jobs` declares. An answer that cannot be read makes the exit status
non-zero. An adapter configured with no board says the tracker moves no item,
so the story's column is not compared, and its copy still is.

**What an item should carry.** The copy of its story's plan, under the
condition planned has, for a story approved, running, stopped, paused or
finished. An item lacking it is reported whatever its column. The remote is
asked about a running or finished story's plan only where its item lacks the
copy.

**What `--apply` does.** It puts a missing copy on its item through
`plan_approval.publish_copy`, the document question an approval asks, with the
plan as the remote holds it, at the commit there that carries it. Then,
whatever that answered, it moves a disagreeing item through
`story_coordinator.announce_status_of`, the one status move every moment uses,
and only forward in `item_update.STATUSES`. A closed item is reported and
left. An item ahead of its record, and one whose key another story in flight
also carries, are given their own story's copy and are not moved, because
copies are kept apart by story and a column is not. An item in no moment's
column is moved. A plan the remote does not hold is published nowhere, and the
story's line says what it waits on. A second run finds agreement and writes
nothing.

**What it never does.** It writes nothing to git and never fetches: its only
contact with a remote is that bounded, prompt-free read-back. It refuses
before anything where the configuration names no adapter or reaches its
tracker in a way the harness cannot use, or where the bound cannot be read,
and otherwise compares every story before it exits — zero where every read,
every copy and every move succeeded, and non-zero otherwise. What became of
each story is one line.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, fields
from pathlib import Path

import git_process
import git_remote
import harness_config
import item_update
import launching
import plan_approval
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


#: The stages of a story's life the listing names, grouped by how the moment
#: each is expected at is decided: the planning and in-progress groups each
#: stand for one moment, and the approved and finished groups for a later one
#: or an earlier one by what the remote holds. The listing renders a run
#: folder's row under the status that run recorded, so the run-in-progress
#: group names those statuses — the one a run records while it runs, and the
#: ones a stopped or paused run records — beside the listing's own labels for
#: a branch stopped or paused with no run folder. A stage in none of these
#: groups, such as a status recorded by an older harness or written by hand,
#: is one l5-reconcile does not know: that story is named as not compared, and
#: its item is neither read nor written.
PLANNING_STAGES = (run_status.BEING_PLANNED, run_status.WAITING_FOR_APPROVAL)
APPROVED_STAGES = (run_status.APPROVED_NOT_RUN,)
IN_PROGRESS_STAGES = (_status_while_running(),
                      *story_coordinator.CONTINUED_RUN_STATUSES,
                      run_status.STOPPED_NO_RUN_FOLDER,
                      run_status.PAUSED_NO_RUN_FOLDER)
FINISHED_STAGES = (story_coordinator.COMPLETED_EXECUTION_STATUS,
                   run_status.FINISHED_NOT_MERGED)
#: The stages whose story's plan was approved, so whose item should carry the
#: story's copy of it once the remote holds the plan or where there is none.
COPIED_STAGES = (*APPROVED_STAGES, *IN_PROGRESS_STAGES, *FINISHED_STAGES)
#: The stages no moment stands for: such a story is named as not compared.
UNCOMPARED_STAGES = (run_status.NO_PLAN_ON_BRANCH, run_status.UNREADABLE,
                     run_status.TREE_MISSING, run_status.MERGED,
                     run_status.NO_RECORDED_RUN)

#: How the listing says a story's work is on a branch no tree stands on, with
#: the branch's short name after.
ON_A_BRANCH = "branch "


# --------------------------------------------------------------------------
# What the remote holds
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RemoteWord:
    """What this clone can say a remote holds of one story's branch.

    `remote` is the remote asked, "" where none resolves. `holds_tip` says the
    board could have been told of the branch as this clone has it: there is no
    remote, a remote-tracking ref alone carries the branch, or the remote
    holds it at its tip or past it. `ref` is the revision the remote's copy of
    the branch is read at here — this clone's own branch where there is no
    remote — and "" where this clone can read none of it. `waits` is what has
    to happen before the remote is known to hold the branch, as a clause, and
    "" where `holds_tip`.
    """

    remote: str = ""
    holds_tip: bool = False
    ref: str = ""
    waits: str = ""


def remote_word(target_root: Path, config: dict, row: run_status.Row,
                asked_root: Path, asked_branch: str | None) -> RemoteWord:
    """What the remote `git_remote` names for `asked_branch` in `asked_root`
    holds of the branch of `row`'s story.

    The one rule for every way there is no simple answer: no remote, remotes
    git could not list, a branch only a remote-tracking ref carries, a branch
    this clone does not have and a remote that could not be read. A tip this
    clone has never fetched is read at the remote-tracking ref this clone
    keeps for the branch, which says what had arrived on the remote before.
    """
    branch = story_coordinator.story_branch(config, row.story_id)
    local = f"refs/heads/{branch}"
    here = story_coordinator.branch_exists(target_root, local)
    tracking = ("" if here or not row.where.startswith(ON_A_BRANCH)
                else row.where[len(ON_A_BRANCH):])
    remote = git_remote.resolve(asked_root, asked_branch)
    if not remote:
        problem = git_remote.listing_problem(asked_root, asked_branch)
        if story_coordinator.BranchPush(list_problem=problem).may_announce:
            return RemoteWord(holds_tip=True,
                              ref=f"refs/remotes/{tracking}" if tracking else local)
        return RemoteWord(waits=(
            f"knowing whether a remote holds {branch}: {problem.rstrip('.')}"))
    if tracking:
        # The ref's own name says which remote it is this clone's record of.
        return RemoteWord(tracking[:-len(f"/{branch}")], True, f"refs/remotes/{tracking}")
    if not here:
        return RemoteWord(remote, waits=(
            f"{branch}, which this clone does not have, being known to be on {remote}"))
    standing = story_coordinator.read_remote_standing(target_root, remote, branch)
    ref = ""
    if standing.remote_tip:
        fetched = story_coordinator.branch_exists(
            target_root, f"{standing.remote_tip}^{{commit}}")
        ref = standing.remote_tip if fetched else f"refs/remotes/{remote}/{branch}"
    if standing.contains_tip:
        return RemoteWord(remote, True, ref)
    return RemoteWord(remote, ref=ref, waits=(
        f"{branch} reaching {remote}: "
        f"{story_coordinator.remote_standing_account(standing, target_root)}"))


@dataclass(frozen=True)
class RemotePlan:
    """One story's plan as the remote holds it, or what it waits on.

    `text` is the plan's artifact, `revision` the commit on the remote that
    carries it, `path` its path in the repository and `remote` the remote
    holding it, "" where there is none and the plan is this clone's own.
    `waits` is what has to happen before the remote is known to hold the plan,
    as a clause, and "" where it holds it.
    """

    waits: str = ""
    text: str = ""
    revision: str = ""
    path: str = ""
    remote: str = ""


def remote_plan(target_root: Path, config: dict, row: run_status.Row) -> RemotePlan:
    """The plan of `row`'s story as the remote asked about it holds it.

    Held where the remote's copy of the story's branch carries it committed,
    by the reading `l5-status` calls a branch approved by
    (`story_coordinator.story_on_branch`), and, where there is no remote,
    where this clone's branch does. The remote asked is the one that answers
    for the developer's checkout as it stands now, which is where an approval
    pushes, or the story branch's own where it tracks a remote
    (`plan_approval.asked_for_the_plans_remote`).
    """
    branch = story_coordinator.story_branch(config, row.story_id)
    word = remote_word(target_root, config, row,
                       *plan_approval.asked_for_the_plans_remote(target_root, branch))
    path = Path(harness_config.stories_dir(config), f"{row.story_id}.yaml").as_posix()
    text = (story_coordinator.story_on_branch(target_root, word.ref, path)
            if word.ref else None)
    if text is None:
        return RemotePlan(word.waits or f"its plan being committed on {branch}")
    # The commit that brought the plan to what it is there, which is the one an
    # approval publishes it at, rather than whatever was committed after it.
    last = git_process.git(target_root, "rev-list", "-1", word.ref, "--", path)
    return RemotePlan(
        # An approval reads the artifact from its tree as text, which reads a
        # line ending written as Windows writes one as a line feed.
        text=text.replace("\r\n", "\n"),
        revision=last.stdout.strip() if last.returncode == 0 else "",
        path=path, remote=word.remote)


# --------------------------------------------------------------------------
# Where a story's record puts its item
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Expected:
    """The moment a story's record puts its item at, or why none.

    `moment` is one of `item_update.STATUSES`, or "" where the story is not
    compared, `why` then saying why. `waits` is the clause an approved story
    expected at planning and a finished one expected in progress carry, saying
    what planned and ready to merge wait on. `plan` is the plan as the remote
    holds it where the moment was decided from that, which is an approved
    story's, and None where the remote was not asked about it.
    """

    moment: str
    why: str = ""
    waits: str = ""
    plan: RemotePlan | None = None


def _approved(target_root: Path, config: dict, row: run_status.Row) -> Expected:
    """Where the item of an approved story not yet run belongs: planned only
    where the remote holds its plan or there is no remote, since an approval
    tells the board nothing of a plan that exists only in one clone, and
    otherwise planning, saying what planned waits on."""
    plan = remote_plan(target_root, config, row)
    if plan.waits:
        return Expected(item_update.PLANNING, plan=plan,
                        waits=f"{item_update.PLANNED} waits on {plan.waits}")
    return Expected(item_update.PLANNED, plan=plan)


def _finished(target_root: Path, config: dict, row: run_status.Row) -> Expected:
    """Where a finished story's item belongs: ready to merge only where the
    board could have been told at its completion, and otherwise in progress,
    saying what ready to merge waits on."""
    word = remote_word(target_root, config, row, target_root,
                       story_coordinator.story_branch(config, row.story_id))
    if word.holds_tip:
        return Expected(item_update.READY_TO_MERGE)
    return Expected(item_update.IN_PROGRESS,
                    waits=f"{item_update.READY_TO_MERGE} waits on {word.waits}")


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
    if row.state in APPROVED_STAGES:
        return _approved(target_root, config, row)
    if row.state in IN_PROGRESS_STAGES:
        return Expected(item_update.IN_PROGRESS)
    if row.state in FINISHED_STAGES:
        return _finished(target_root, config, row)
    return Expected("", why=f"l5-status lists it as {row.state}, a stage l5-reconcile "
                            "does not know")


# --------------------------------------------------------------------------
# What the item says, and what becomes of it
# --------------------------------------------------------------------------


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


def _one_line(words: str) -> str:
    """What a job said, on one line, as each story's account is one."""
    return " ".join(words.split())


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


#: Why a closed item is left as it is, its column and its copy alike.
CLOSED = "the item is closed"


def _left_because(answer: tracker_jobs.StatusAnswer, moment: str, shared: bool) -> str:
    """Why `--apply` leaves a disagreeing item where it is, or ""."""
    if answer.closed:
        return CLOSED
    if shared:
        return "another story in flight carries the same brief key"
    if _ahead(answer, moment):
        return "the item is ahead of its story's record, and an item is only moved forward"
    return ""


@dataclass(frozen=True)
class Became:
    """What became of an item's column, or of its copy of the plan.

    `said` is the clause its story's line carries, "" where there is nothing
    to say; `failed` a write that did not succeed; and `waiting` a write
    `--apply` would make and this run, without it, did not.
    """

    said: str = ""
    failed: bool = False
    waiting: bool = False


def _copy(target_root: Path, config: dict, row: run_status.Row, expected: Expected,
          answer: tracker_jobs.StatusAnswer, apply: bool) -> Became:
    """Whether the item lacks its story's copy of the plan, and what became of
    it: put there where `apply` asks, the remote holds the plan and the item
    is open."""
    if row.state not in COPIED_STAGES or row.story_id in answer.copies:
        return Became()
    lacks = "it lacks its story's copy of the plan"
    if answer.closed:
        return Became(f"{lacks}, which is not put back, because {CLOSED}")
    plan = expected.plan or remote_plan(target_root, config, row)
    if plan.waits:
        # The clause is said once where the column's half already says it.
        told = answer.board and expected.waits.endswith(plan.waits)
        return Became(f"{lacks}, which waits on {'the same' if told else plan.waits}")
    if not apply:
        return Became(lacks, waiting=True)
    address = git_remote.push_address(target_root, plan.remote) if plan.remote else ""
    published = plan_approval.publish_copy(
        row.brief_key, row.story_id, plan.text,
        story_coordinator.read_story(plan.text).parsed, config, target_root,
        revision=plan.revision, path=plan.path, push_address=address)
    if published.published:
        return Became("put back its story's copy of the plan, which it lacked")
    return Became(f"{lacks}, and putting it back did not succeed: "
                  f"{_one_line(published.reason)}", failed=True)


def _column(target_root: Path, config: dict, row: run_status.Row, expected: Expected,
            answer: tracker_jobs.StatusAnswer, shared: bool, apply: bool) -> Became:
    """Whether the item is where its story's record puts it, and what became
    of it: moved forward there where `apply` asks and nothing leaves it."""
    key, moment = row.brief_key, expected.moment
    if not answer.board:
        return Became("its column is not compared: the tracker moves no item, because "
                      "its adapter is configured with no board")
    waits = f" ({expected.waits})" if expected.waits else ""
    if moment in answer.moments:
        return Became(f"{key} is {_where(answer)}, where its record puts it{waits}")
    said = f"expected {moment}{waits}, but {key} is {_where(answer)}"
    left = _left_because(answer, moment, shared)
    if left:
        return Became(f"{said}; it is not moved, because {left}")
    if not apply:
        return Became(said, waiting=True)
    moved = story_coordinator.announce_status_of(
        key, row.story_id, config, target_root, moment)
    if moved is not None and moved.published:
        return Became(f"{said}; moved it to {moment}")
    reason = moved.reason if moved is not None else "nothing was invoked"
    return Became(f"{said}; moving it to {moment} did not succeed: {_one_line(reason)}",
                  failed=True)


def reconcile(target_root: Path, config: dict, *, apply: bool, out=None, err=None,
              now: float | None = None) -> int:
    """Compare every story in flight with its item and, where `apply` asks, put
    back each copy an item lacks and move each item behind its record forward;
    zero where every read, every copy and every move succeeded.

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
    waiting = False
    for row in listing.rows:
        expected = expected_moment(target_root, config, row)
        if not expected.moment:
            print(f"{row.name}: not compared: {expected.why}", file=out)
            continue
        answer, problem = read_status(carrier, row.brief_key, timeout, target_root)
        if answer is None:
            print(f"{row.name}: the item {row.brief_key} could not be read, so it was "
                  f"not compared: {_one_line(problem)}", file=err)
            failed = True
            continue
        # The copy is asked first and the move whatever it answered, as an
        # approval orders them, so a copy that can never be published never
        # takes the move down with it.
        copy = _copy(target_root, config, row, expected, answer, apply)
        column = _column(target_root, config, row, expected, answer,
                         carried[row.brief_key] > 1, apply)
        said = "; ".join(one.said for one in (column, copy) if one.said)
        print(f"{row.name}: {said}", file=err if copy.failed or column.failed else out)
        failed = failed or copy.failed or column.failed
        waiting = waiting or copy.waiting or column.waiting
    for note in listing.notes:
        print(f"note: {note}", file=out)
    if waiting:
        print(f"Run {story_coordinator.reconcile_command()}"
              f"{launching.where_printed_commands_run()} to move each item that is "
              "behind its story's record and put back each copy of a plan an item "
              "lacks.", file=out)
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
