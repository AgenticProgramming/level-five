"""The one approval of a plan, asked when planning ends and again when it is run.

A plan is approved by a person at a terminal answering a question, and until
this module that question was asked in one place: at the end of `l5-plan`,
once. A developer who pressed Enter there out of habit rejected the plan, and
nothing could approve it afterwards — running the story refused it for the
mandate it did not carry, and the only way back was a second planning session
rebuilding a plan the developer had already read and accepted.

So the approval has two places now, and everything they share lives here so
that it is written once: the screen that shows the plan, the question, and the
wrappers that say what stamping, recording the approval, recording the brief
key, validating, committing, pushing and publishing did. The acts beneath the
wrappers are the modules that already did them — `plan_mandate`, `brief_key`,
`plan_validation`, `plan_commit` and `item_update` — called as they are. The
order the acts run in is composed once per entry point, because only the
run-time approval stands a worktree on a branch first: `l5-plan`'s `report`
composes planning's order, and `approve_waiting_plan` below composes the run's.

**The planning record and the planning lock.** Right after creating its
worktree, `l5-plan` writes a record of the workflow the session is rendered
against and the brief key it was given, and takes an exclusive lock it holds
until it exits. Both live in that worktree's own git directory, which is never
part of a working tree and goes when the worktree is removed. The record is
what lets a later approval check the plan on the terms it was planned under;
the lock is what keeps a run from offering a plan whose session is still open,
and two runs from approving one plan at the same moment.

**Finding a plan waiting for approval** asks only local questions — whether the
planning worktree derived for the story's branch is registered, whether it
holds the story's artifact uncommitted, and whether a committed artifact for
the story exists anywhere a run would read one — so a story with no planning
worktree costs nothing extra, and in every other case a run takes the path it
always took.

**The question still needs a person.** A stream that is not a terminal is
never read, the end of input is never an approval, and no default, flag or
environment value approves. A run with no terminal refuses a waiting plan, as
it refused it before, and now says where the plan is and how to approve it.

Everything a developer reads is printed here, prefixed with the name of the
process asking, so the two places word each act identically. Refusals go
through the coordinator's shared refusal, as every other refusal does.
"""
from __future__ import annotations

import fcntl
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, TextIO

import brief_key as brief_key_field
import git_remote
import harness_config
import item_update
import plan_commit
import plan_mandate
import plan_run_offer
import plan_validation
import schema_validator
import story_coordinator
import story_ids
import worktrees

#: What an approval interrupted by the developer exits with, at either place.
#: A shell reports a process killed by SIGINT as 128 + the signal, so this is
#: the status a developer's own terminal shows either way; what naming it once
#: buys is that each script *exits* with it rather than dying by the signal, so
#: a caller reading the return code of the process — a test, a script, anything
#: that is not a shell — is told the same thing the shell is told. Defined here
#: and nowhere else, so `l5-plan` and `l5-run` cannot come to disagree.
INTERRUPTED_EXIT_CODE = 130

#: The planning record's file name inside the planning worktree's git
#: directory, and the schema it is read against.
PLANNING_RECORD = "l5-planning-record.json"
PLANNING_RECORD_SCHEMA = "planning-record"

#: The planning lock's file name, beside the record.
PLANNING_LOCK = "l5-planning.lock"


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True
    )


def _said(result: subprocess.CompletedProcess, fallback: str) -> str:
    """What git said on a failure, one line, never empty."""
    lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
    return "; ".join(lines) or fallback


# --------------------------------------------------------------------------
# The screen and the question
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    """One artifact as the approval reads it.

    Every field comes from one reading of the artifact through the
    coordinator's own reader, so the screen, the session-written-block check,
    the titles the run offer names stories by and the brief key a publish uses
    are all answers about the same text. An artifact that does not parse
    answers with empty fields and is named by its id alone; the fault it
    carries is the validation's to report.
    """

    path: Path
    title: str
    opening: tuple[str, ...]
    gaps: tuple[str, ...]
    carries_a_mandate: bool
    brief_key: str
    workflow: str

    @property
    def story_id(self) -> str:
        return self.path.stem


def plan_of(path: Path, text: str, parsed: dict | None) -> Plan:
    """Everything the approval shows about one artifact, from one reading of it.

    `parsed` is the coordinator's reading of `text`, which the caller has
    already made — `l5-plan` reads each artifact once and serves every reader
    from that reading, and `read_plans` below makes the same reading for the
    run-time approval — so nothing here reads a story a second way.
    """
    inner = (parsed or {}).get("story")
    declared = inner.get("workflow") if isinstance(inner, dict) else None
    return Plan(
        path,
        story_coordinator.story_title(parsed),
        tuple(story_coordinator.opening_paragraphs(parsed)),
        tuple(story_coordinator.gaps_left(parsed)),
        plan_mandate.carries_a_mandate(text),
        brief_key_field.key_of(parsed),
        declared if isinstance(declared, str) else "",
    )


def read_plans(artifacts: Sequence[Path]) -> list[Plan]:
    """Read each artifact once, through the coordinator's own reader."""
    plans = []
    for path in artifacts:
        text = path.read_text(encoding="utf-8")
        plans.append(plan_of(path, text, story_coordinator.read_story(text).parsed))
    return plans


def show(
    process: str,
    plans: Sequence[Plan],
    details: dict[Path, Sequence[str]] | None = None,
    placement: Sequence[str] = (),
) -> None:
    """Print what the developer is about to approve, above the question.

    For each artifact: its id and title, its description's opening paragraphs,
    each gap it leaves on a line of its own, its path, whatever `details` adds
    for it, and — when it carries a mandate block nothing committed — a notice
    that approving discards that block. `placement` is said beneath all of
    them: where the plan will go and what it will be checked against, which
    only the run-time approval has to say, because at planning both are the
    session's own.
    """
    for plan in plans:
        print(f"{process}: {plan.story_id}" + (f": {plan.title}" if plan.title else ""))
        for paragraph in plan.opening:
            print(f"{process}:   {paragraph}")
        for gap in plan.gaps:
            print(f"{process}:   leaves a gap: {gap}")
        print(f"{process}:   is at {plan.path}")
        for line in (details or {}).get(plan.path, ()):
            print(f"{process}:   {line}")
        if plan.carries_a_mandate:
            print(
                f"{process}:   carries a {plan_mandate.MANDATE_KEY} block that was "
                f"never committed — one the session wrote, or one an earlier "
                f"approval stamped before something stopped the plan's commit — and "
                f"approving discards it and stamps the mandate this approval "
                f"records."
            )
    for line in placement:
        print(f"{process}: {line}")


def question(process: str) -> str:
    """The approval question, naming every way it can be answered."""
    return (
        f"{process}: approve this plan? y or yes approves it and stamps the "
        f"mandate; an empty answer asks again; any other answer, or the end of "
        f"input, rejects it: "
    )


def approve(
    process: str,
    plans: Sequence[Plan],
    *,
    details: dict[Path, Sequence[str]] | None = None,
    placement: Sequence[str] = (),
    stream: TextIO | None = None,
) -> bool:
    """Show the plan and ask whether the developer approves it.

    The decision is `plan_mandate.approval_given`'s, and it asks again on an
    empty answer; the screen and the wording are this module's. `stream` is
    the standard input unless a caller names another.
    """
    show(process, plans, details, placement)
    return plan_mandate.approval_given(
        sys.stdin if stream is None else stream, question(process)
    )


# --------------------------------------------------------------------------
# What each approval act did, said the same way at both places
# --------------------------------------------------------------------------


def stamp(
    process: str,
    target_root: Path,
    artifacts: Sequence[Path],
    conferred: list,
    *,
    discarding: bool = False,
    now: float | None = None,
) -> bool:
    """Confer a mandate on each artifact, naming `process` as what observed it.

    Reached only on an approval, so `now` is when that approval was read and is
    what `conferred_at` records. `discarding` is that same approval given over
    a never-committed block the developer was shown. What was conferred is
    appended to `conferred`; its records are written by `record_conferrals`
    once the stamped artifacts have passed the plan-time checks, so a plan
    those checks refuse leaves nothing in the history.

    Returns whether every artifact was stamped. A refusal is printed through
    the coordinator's story refusal, naming the artifact.
    """
    for path in artifacts:
        one = plan_mandate.confer(
            path, target_root, now, discarding=discarding, recorded_by=process
        )
        if not one.stamped:
            story_coordinator.refuse_bad_story(path, [one.detail])
            return False
        conferred.append(one)
        print(
            f"{process}: {one.story_id} runs on a mandate conferred by "
            f"{one.conferred_by} at {one.conferred_at}"
        )
    return True


def record_conferrals(
    process: str, target_root: Path, config: dict, conferred: Sequence
) -> bool:
    """Write the conferring record of each stamp into the declared history.

    Returns whether every record was written. One that could not be is said,
    and nothing after it is committed.
    """
    for one in conferred:
        try:
            directory = plan_mandate.record(target_root, config, one)
        except OSError as error:
            print(
                f"{process}: could not record the mandate conferred on "
                f"{one.story_id}: {error}"
            )
            return False
        print(f"{process}: recorded the mandate on {one.story_id} under {directory}")
    return True


def record_keys(process: str, artifacts: Sequence[Path], brief_key: str | None) -> None:
    """Record the brief's key on each artifact, where there is a key to record.

    A plan planned from request text has no key, and its artifact carries the
    field not at all, which is the ordinary case rather than an omission. An
    artifact already carrying a key keeps it, which is reported rather than
    refused: the artifact still goes on to the validation and the commit,
    carrying whichever key it has. Every judgement is `brief_key`'s.
    """
    if brief_key is None:
        return
    for artifact in artifacts:
        recorded = brief_key_field.record(artifact, brief_key)
        if recorded.recorded:
            print(
                f"{process}: {artifact.stem} carries "
                f"{brief_key_field.FIELD}: {brief_key}, the brief it was "
                f"planned from."
            )
        else:
            print(
                f"{process}: did not record {brief_key_field.FIELD} on "
                f"{artifact.stem}: {recorded.detail}."
            )


def validate(
    artifacts: Sequence[Path],
    stages: list[dict],
    root: Path,
    harness_root: Path,
    selected: str,
) -> bool:
    """Hold the artifacts to every plan-time check, and say what refuses them.

    Each refusal is printed through the coordinator's own story refusal, so
    the text a developer reads is the text a run's pre-flight would print, at
    either place. Returns whether every artifact passed.
    """
    problems = plan_validation.artifact_problems(
        artifacts, stages, root, harness_root, selected
    )
    for path, found in problems.items():
        story_coordinator.refuse_bad_story(path, found)
    return not problems


def commit(
    process: str,
    target_root: Path,
    config: dict,
    artifacts: Sequence[Path],
    conferred: Sequence,
    harness_root: Path,
) -> bool:
    """Commit the conferring records and then the artifacts, saying each.

    The records go first, so the artifact commit is the branch tip and says
    what it always said. Only the paths each commit names are staged, so
    anything else in the tree stays uncommitted. Returns whether both landed.
    """
    if conferred:
        recorded = plan_mandate.commit_records(
            target_root, harness_config.history_dir(target_root, config), conferred
        )
        if not recorded.committed:
            print(
                f"{process}: could not commit {', '.join(recorded.paths)}: "
                f"{recorded.detail}"
            )
            return False
        print(f"{process}: committed {', '.join(recorded.paths)} as {recorded.subject}")
    committed = plan_commit.commit_artifacts(target_root, artifacts, harness_root)
    if not committed.committed:
        print(
            f"{process}: could not commit {', '.join(committed.paths)}: "
            f"{committed.detail}"
        )
        return False
    print(f"{process}: committed {', '.join(committed.paths)} as {committed.subject}")
    return True


def push(process: str, target_root: Path, remote: str) -> bool:
    """Push the story branch to `remote`, and say what happened.

    A push that fails removes nothing: the commits are only in `target_root`,
    so that worktree is named as where to push from.
    """
    pushed = plan_commit.push_commit(target_root, remote)
    if not pushed.pushed:
        print(
            f"{process}: could not push {pushed.branch} to "
            f"{pushed.remote or '<no remote>'}: {pushed.detail}\n"
            f"{process}: the commit is intact on {pushed.branch}; push it yourself."
        )
        print(
            f"{process}: kept the worktree {target_root}, which is where "
            f"{pushed.branch} is checked out and where the commit is."
        )
        return False
    print(f"{process}: pushed {pushed.branch} to {pushed.remote}")
    return True


def publish(
    process: str,
    brief_key: str | None,
    artifacts: Sequence[Path],
    config: dict,
    worktree: Path,
) -> None:
    """Publish each committed artifact onto the item `brief_key` names.

    Only where there is a key: a plan with no item behind it invokes the
    command on no path. What is published is the artifact as committed, read
    from disk after the stamp and the commit, so the projection carries what
    the run will read. The same invocation tells the tracker the story is
    planned.

    Returns nothing, deliberately: there is no value a caller could read as a
    reason to stop. A failure prints one line naming the story and the reason,
    and the commit and the push are untouched by it.
    """
    if brief_key is None:
        return
    for artifact in artifacts:
        story_id = artifact.stem
        try:
            committed = artifact.read_text(encoding="utf-8")
        except OSError as error:
            print(
                f"{process}: did not publish {story_id} onto {brief_key}: the "
                f"committed artifact could not be read: {error}"
            )
            continue
        # The first of the three moments rides on the invocation that already
        # publishes the projection rather than being a second one: one item
        # edit happens where one happened before. The cost that arrangement
        # turned out to have runs the other way from the one first recorded
        # here: it is not that a failed publish moves no status, it is that a
        # status half that cannot be honoured decides the whole invocation. So
        # the command publishes the document first and a status it cannot
        # honour leaves the projection on the item and then exits non-zero,
        # and the developer sees one line covering both halves rather than two.
        published = item_update.publish(
            brief_key,
            story_id,
            item_update.projection(story_id, committed),
            config,
            worktree,
            status=item_update.PLANNED,
        )
        if published.published:
            print(
                f"{process}: published {story_id} onto {brief_key} and told the "
                f"tracker it is {item_update.PLANNED}; the projection is a "
                f"copy, and the artifact in the repository is what runs."
            )
        else:
            print(
                f"{process}: publishing {story_id} onto {brief_key} as "
                f"{item_update.PLANNED} did not succeed: {published.reason}. "
                f"Whatever the command did before it stopped stands, so the "
                f"projection may already be on the item. The story is "
                f"committed and pushed; nothing about the plan depends on this."
            )


# --------------------------------------------------------------------------
# The planning record and the planning lock
# --------------------------------------------------------------------------


def _git_path(worktree: Path, name: str) -> tuple[Path | None, str]:
    """Where `name` lives in the worktree's own git directory, or why git
    could not say.

    Asked of git with `rev-parse --git-path`, which answers the per-worktree
    directory for a linked worktree, so the record and the lock belong to the
    one planning worktree and go when it is removed.
    """
    result = _git(worktree, "rev-parse", "--git-path", name)
    if result.returncode != 0 or not result.stdout.strip():
        return None, _said(result, "git could not name the worktree's git directory")
    path = Path(result.stdout.strip())
    if not path.is_absolute():
        path = worktree / path
    return path, ""


def write_planning_record(
    worktree: Path, workflow: str, brief_key: str | None
) -> str:
    """Leave the record of what a planning session was started for.

    Returns the empty string when it was written, and otherwise one sentence
    saying why not, for the caller to print: planning carries on without it,
    and a plan with no record is approved later on the workflow it names and
    the key it carries.
    """
    path, problem = _git_path(worktree, PLANNING_RECORD)
    if path is None:
        return f"the planning record could not be placed in {worktree}: {problem}"
    record: dict[str, str] = {"workflow": workflow}
    if brief_key is not None:
        record[brief_key_field.FIELD] = brief_key
    try:
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        return f"the planning record could not be written to {path}: {error}"
    return ""


@dataclass(frozen=True)
class PlanningRecord:
    """What reading the planning record found.

    `present` false is a session that left no record — one planned before the
    record existed, or one whose record could not be written. `problems` is
    non-empty for a record that is there and cannot be used: unreadable, not
    JSON, or not the declared shape. Only a present record with no problems
    carries a workflow and, where --brief gave one, a brief key.
    """

    present: bool
    workflow: str = ""
    brief_key: str | None = None
    problems: tuple[str, ...] = ()


def read_planning_record(worktree: Path) -> PlanningRecord:
    """Read the planning record, telling absent from usable from unusable."""
    path, problem = _git_path(worktree, PLANNING_RECORD)
    if path is None:
        return PlanningRecord(
            True, problems=(f"the planning record in {worktree} could not be located: {problem}",)
        )
    if not path.exists():
        return PlanningRecord(False)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return PlanningRecord(True, problems=(f"{path} could not be read: {error}",))
    schema, reason = schema_validator.load_schema_or_reason(PLANNING_RECORD_SCHEMA)
    if schema is None:
        return PlanningRecord(True, problems=(reason,))
    found = schema_validator.validate(data, schema)
    if found:
        return PlanningRecord(True, problems=tuple(f"{path}: {one}" for one in found))
    return PlanningRecord(True, data["workflow"], data.get(brief_key_field.FIELD))


@dataclass
class PlanningLock:
    """An attempt at the planning lock, and the handle that holds it.

    `held_elsewhere` is the one failure that means something: another process —
    a planning session still open, or a second run approving the same plan —
    already holds it. Any other failure is in `problem`. The lock is released
    when the handle is closed, which `release` does and which the process
    exiting does too.
    """

    handle: TextIO | None
    held_elsewhere: bool = False
    problem: str = ""

    def release(self) -> None:
        if self.handle is not None:
            self.handle.close()
            self.handle = None


def take_planning_lock(worktree: Path) -> PlanningLock:
    """Take the planning worktree's lock without waiting for it."""
    path, problem = _git_path(worktree, PLANNING_LOCK)
    if path is None:
        return PlanningLock(
            None, problem=f"the planning lock in {worktree} could not be located: {problem}"
        )
    try:
        handle = open(path, "a", encoding="utf-8")
    except OSError as error:
        return PlanningLock(
            None, problem=f"the planning lock at {path} could not be opened: {error}"
        )
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return PlanningLock(
            None, True, f"the planning lock at {path} is held by another process"
        )
    except OSError as error:
        handle.close()
        return PlanningLock(
            None, problem=f"the planning lock at {path} could not be taken: {error}"
        )
    return PlanningLock(handle)


# --------------------------------------------------------------------------
# Finding a plan waiting for approval
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Waiting:
    """A plan sitting uncommitted in its planning worktree.

    `artifacts` is every file under the stories directory the worktree holds
    uncommitted — untracked, or staged as added — the story's own among them:
    a session that wrote several has them approved together, as planning
    approves them.
    """

    story_id: str
    branch: str
    worktree: Path
    artifacts: tuple[Path, ...]


def _registered(invoked_root: Path, worktree: Path) -> bool:
    wanted = worktree.resolve()
    return any(path.resolve() == wanted for path, _ in worktrees.working_trees(invoked_root))


def _committed_at_head(root: Path, relative: str) -> bool:
    return _git(root, "cat-file", "-e", f"HEAD:{relative}").returncode == 0


def _untracked(root: Path, relative: str) -> list[str]:
    result = _git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", relative)
    if result.returncode != 0:
        return []
    return sorted(entry for entry in result.stdout.split("\0") if entry)


def _staged_as_added(root: Path, relative: str) -> list[str]:
    result = _git(
        root, "diff", "--cached", "--name-only", "--diff-filter=A", "-z", "--", relative
    )
    if result.returncode != 0:
        return []
    return sorted(entry for entry in result.stdout.split("\0") if entry)


def _uncommitted(root: Path, relative: str) -> list[str]:
    """Every file under `relative` that HEAD does not hold, whether git reports
    it untracked or staged as added.
    """
    return sorted(set(_untracked(root, relative)) | set(_staged_as_added(root, relative)))


def find_waiting_plan(
    invoked_root: Path, config: dict, story_id: str
) -> Waiting | None:
    """The plan waiting for approval for `story_id`, or None when there is none.

    Every question here is local. The planning worktree is the one
    `worktrees.worktree_path` derives for the story's branch, which is the
    derivation planning used to create it, so the answer is the same from any
    tree of the repository. A plan is waiting when that worktree is registered,
    holds the story's artifact uncommitted, and no committed artifact
    for the story exists at that worktree's HEAD, at the HEAD of the tree the
    run was invoked from, or on the local story branch — which are the places a
    run reads a committed artifact from before it asks the remote.
    """
    branch = story_coordinator.story_branch(config, story_id)
    worktree = worktrees.worktree_path(invoked_root, config, branch)
    if not _registered(invoked_root, worktree):
        return None
    stories = config.get("stories_dir", ".harness/stories")
    relative = f"{stories}/{story_id}.yaml"
    if not (worktree / relative).is_file():
        return None
    if relative not in _uncommitted(worktree, relative):
        return None
    if _committed_at_head(worktree, relative) or _committed_at_head(invoked_root, relative):
        return None
    if story_coordinator.story_on_branch(invoked_root, branch, relative) is not None:
        return None
    artifacts = tuple(worktree / entry for entry in _uncommitted(worktree, stories))
    return Waiting(story_id, branch, worktree, artifacts)


def _changed_paths(root: Path) -> list[str]:
    """Every path the worktree reports changed, untracked files one by one."""
    result = _git(root, "status", "--porcelain", "--untracked-files=all")
    if result.returncode != 0:
        return []
    paths = []
    for line in result.stdout.splitlines():
        entry = line[3:]
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1]
        entry = entry.strip().strip('"')
        if entry:
            paths.append(entry)
    return sorted(set(paths))


def _commits_not_on(root: Path, base: str, tip: str) -> list[str]:
    """The commits `tip` carries that `base` does not, one line each."""
    result = _git(root, "log", "--format=%h %s", f"{base}..{tip}")
    if result.returncode != 0:
        return [f"{tip}: {_said(result, 'git could not compare it with ' + base)}"]
    return [line for line in result.stdout.splitlines() if line.strip()]


def _branch_problems(
    invoked_root: Path, remote: str, branch: str, base: str
) -> list[str]:
    """What the story branch carries that the base does not, locally and on
    the remote.

    A branch carrying nothing of its own is safe to reset to the base, which
    is what consumes the reservation planning pushed: the remote branch is at
    the old base, an ancestor of the new one, so the push fast-forwards it. A
    remote tip this clone does not have is not on the base, because the base is
    here and everything reachable from it is too.
    """
    problems = []
    if story_coordinator.branch_exists(invoked_root, branch):
        for line in _commits_not_on(invoked_root, base, branch):
            problems.append(f"{branch} carries {line}, which is not on {base}")
    if not remote:
        return problems
    listed = _git(invoked_root, "ls-remote", "--heads", remote, f"refs/heads/{branch}")
    if listed.returncode != 0:
        problems.append(
            f"{remote} could not say where {branch} is: "
            f"{_said(listed, 'git ls-remote failed')}"
        )
        return problems
    tip = listed.stdout.split()[0] if listed.stdout.split() else ""
    if not tip:
        return problems
    if _git(invoked_root, "cat-file", "-e", f"{tip}^{{commit}}").returncode != 0:
        problems.append(
            f"{branch} on {remote} is at {tip[:12]}, a commit this clone does "
            f"not have, so it is not on {base}"
        )
        return problems
    for line in _commits_not_on(invoked_root, base, tip):
        problems.append(f"{branch} on {remote} carries {line}, which is not on {base}")
    return problems


# --------------------------------------------------------------------------
# The run-time approval
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    """What the run-time approval decided: whether the run goes on, and the
    status to exit with when it does not."""

    go_on: bool
    status: int = 0


def approve_waiting_plan(
    story_id: str,
    harness_root: Path,
    invoked_root: Path,
    base: str | None = None,
    stream: TextIO | None = None,
) -> Outcome:
    """Offer a plan planning left unapproved for approval, and place it on y.

    Called by `l5-run` before the run. A story with no plan waiting goes on to
    the run exactly as it always did. Otherwise the run refuses before asking,
    asks nothing and starts nothing when there is no terminal, when a planning
    session for the story is still open, when the planning worktree holds
    anything but the session's artifacts, when the planning record cannot be
    used, when the workflow cannot be loaded, when the base or the remote
    cannot be used, or when the story branch carries a commit the base does
    not. Then it shows the plan and asks.

    On y the acts run in a fixed order: the planning worktree is stood on the
    story branch at the tip of the base, the mandate is stamped naming
    `l5-run`, the brief key is recorded, the plan is held to every plan-time
    check against that tree, the conferring record is written, the records
    and then the artifacts are committed, the branch is pushed and the plan is
    published. The lock is released and the run goes on, finding the planning
    worktree on the story branch.

    A failure stops and starts no run. Before the commits the plan is left
    uncommitted on the story branch, where the next run offers it again; after
    a failed push the commits stay on the local branch, as planning leaves
    them. Any answer but an approval changes nothing. An interrupt exits with
    `INTERRUPTED_EXIT_CODE` and undoes nothing.
    """
    process = plan_mandate.RUN_RECORDED_BY
    stream = sys.stdin if stream is None else stream
    lock: PlanningLock | None = None
    try:
        config = harness_config.load_config(invoked_root)
        waiting = find_waiting_plan(invoked_root, config, story_id)
        if waiting is None:
            return Outcome(True)
        command = plan_run_offer.run_command(harness_root, story_id, base)
        refusing = f"l5-run will not offer the plan for {story_id} for approval:"
        nothing = "Nothing was written, committed or pushed, and no run was started."
        if not plan_run_offer.can_prompt(stream):
            return Outcome(False, story_coordinator.refuse(
                f"l5-run found the plan for {story_id} waiting for approval, and "
                f"there is no terminal here to ask at:",
                [
                    f"{path} is in the planning worktree {waiting.worktree}, "
                    f"uncommitted"
                    for path in waiting.artifacts
                ],
                f"Only a person at a terminal can approve a plan. Run {command} "
                f"from a terminal to read it and approve it. {nothing}",
            ))
        lock = take_planning_lock(waiting.worktree)
        if lock.handle is None:
            found = (
                [f"a planning session for {story_id} is still open in {waiting.worktree}"]
                if lock.held_elsewhere
                else [lock.problem]
            )
            return Outcome(False, story_coordinator.refuse(
                refusing, found,
                f"Let the planning session finish, or the other approval end, "
                f"and run {command} again. {nothing}",
            ))
        session = {str(path.relative_to(waiting.worktree)) for path in waiting.artifacts}
        others = [path for path in _changed_paths(waiting.worktree) if path not in session]
        if others:
            return Outcome(False, story_coordinator.refuse(
                refusing,
                [f"{path} is changed in {waiting.worktree}" for path in others],
                f"An approval commits the session's artifacts and nothing else, "
                f"so the planning worktree has to hold nothing else. Commit, move "
                f"or remove what is listed and run {command} again. {nothing}",
            ))
        record = read_planning_record(waiting.worktree)
        if record.problems:
            return Outcome(False, story_coordinator.refuse(
                refusing, list(record.problems),
                f"The planning record says which workflow the plan is checked "
                f"against, and one that cannot be read is not guessed past. "
                f"Repair or remove it and run {command} again. {nothing}",
            ))
        plans = read_plans(waiting.artifacts)
        own = next(plan for plan in plans if plan.story_id == story_id)
        if record.present:
            selected = record.workflow
            source = "which the planning record names"
        elif own.workflow:
            selected = own.workflow
            source = "which the plan names, because there is no planning record"
        else:
            selected = harness_config.configured_workflow(config)
            source = (
                "the workflow the target configures, because there is no "
                "planning record and the plan names none"
            )
        try:
            workflow = harness_config.load_workflow(harness_root, selected, config)
        except harness_config.UnknownWorkflow as unknown:
            return Outcome(False, story_coordinator.refuse_unknown_workflow(unknown))
        except harness_config.UnresolvedWorkflowToken as unresolved:
            return Outcome(
                False, story_coordinator._refuse_unresolved_workflow_token(unresolved)
            )
        resolved_base = story_coordinator.resolve_base(invoked_root, config, base)
        if _git(invoked_root, "rev-parse", "--verify", f"{resolved_base}^{{commit}}").returncode != 0:
            return Outcome(False, story_coordinator._refuse_base(
                resolved_base,
                [f"the base {resolved_base} does not resolve to a commit in {invoked_root}"],
            ))
        refresh = story_coordinator.refresh_base(invoked_root, resolved_base)
        if refresh:
            return Outcome(False, story_coordinator._refuse_base(resolved_base, [refresh]))
        base_found = story_coordinator.base_problems(
            invoked_root, resolved_base, base is not None, from_head=False
        )
        if base_found:
            return Outcome(False, story_coordinator._refuse_base(resolved_base, base_found))
        remote = git_remote.resolve(invoked_root)
        unreachable = story_ids.remote_unreachable(invoked_root, remote)
        if unreachable:
            return Outcome(False, story_coordinator.refuse(
                f"l5-run could not reach {remote}, where the plan for {story_id} "
                f"would be pushed:",
                [unreachable],
                f"An approved plan is pushed before its run starts, so an "
                f"unreachable remote refuses the approval. {nothing}",
            ))
        carried = _branch_problems(invoked_root, remote, waiting.branch, resolved_base)
        if carried:
            return Outcome(False, story_coordinator.refuse(
                refusing, carried,
                f"The plan is placed on {waiting.branch} at the tip of "
                f"{resolved_base}, which would lose what is listed, so nothing "
                f"is moved. {nothing}",
            ))

        details = {
            plan.path: [_key_line(plan, record)] for plan in plans
        }
        placement = [
            f"approving commits the plan on {waiting.branch} at the tip of "
            f"{resolved_base}, pushes it to {remote or 'no remote'} and starts "
            f"the run.",
            f"it is checked against the workflow {selected}, {source}.",
        ]
        if not approve(process, plans, details=details, placement=placement, stream=stream):
            print(
                f"{process}: rejected; stamped nothing, committed nothing, "
                f"pushed nothing and started no run."
            )
            print(
                f"{process}: the plan is still in {waiting.worktree}; to approve "
                f"it later, run: {command}"
            )
            return Outcome(False, 1)
        approved_at = time.time()
        artifacts = list(waiting.artifacts)
        left = (
            f"{process}: committed nothing, pushed nothing and started no run; "
            f"the plan is in {waiting.worktree}, and {command} offers it again."
        )
        moved = worktrees.stand_on_branch(waiting.worktree, waiting.branch, resolved_base)
        if moved:
            return Outcome(False, story_coordinator.refuse(
                f"l5-run could not place the plan for {story_id} on "
                f"{waiting.branch} at {resolved_base}:",
                moved,
                f"The plan is still in {waiting.worktree}, and {command} offers "
                f"it again. {nothing}",
            ))
        conferred: list = []
        if not stamp(
            process,
            waiting.worktree,
            artifacts,
            conferred,
            discarding=any(plan.carries_a_mandate for plan in plans),
            now=approved_at,
        ):
            print(left)
            return Outcome(False, 1)
        if record.present:
            record_keys(process, artifacts, record.brief_key)
        if not validate(
            artifacts, workflow["stages"], waiting.worktree, harness_root, selected
        ):
            print(left)
            return Outcome(False, 1)
        if not record_conferrals(process, waiting.worktree, config, conferred):
            print(left)
            return Outcome(False, 1)
        if not commit(process, waiting.worktree, config, artifacts, conferred, harness_root):
            print(
                f"{process}: started no run; what was committed is on "
                f"{waiting.branch} in {waiting.worktree}."
            )
            return Outcome(False, 1)
        if not push(process, waiting.worktree, remote):
            print(f"{process}: started no run.")
            return Outcome(False, 1)
        for plan in read_plans(artifacts):
            publish(process, plan.brief_key or None, [plan.path], config, waiting.worktree)
        return Outcome(True)
    except KeyboardInterrupt:
        print(
            f"{process}: interrupted. Whatever had already been committed and "
            f"pushed stands; nothing after the interrupt was done, and no run "
            f"was started."
        )
        return Outcome(False, INTERRUPTED_EXIT_CODE)
    finally:
        if lock is not None:
            lock.release()


def _key_line(plan: Plan, record: PlanningRecord) -> str:
    """The brief key an artifact will carry once approved, and why that one."""
    named = record.brief_key if record.present else None
    if plan.brief_key and named and named != plan.brief_key:
        return (
            f"keeps the brief key {plan.brief_key} it already carries; the "
            f"planning record names {named}."
        )
    if plan.brief_key:
        return f"carries the brief key {plan.brief_key}."
    if named:
        return f"will carry the brief key {named}, which the planning record names."
    if record.present:
        return "carries no brief key, and the planning record names none."
    return "carries no brief key, and there is no planning record to name one."
