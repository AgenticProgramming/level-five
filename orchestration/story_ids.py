"""Reserving the story id a planning session is about to write.

The planner used to choose an id by listing the stories directory, which is a
reading of one clone: two clones planning at once both see the same highest id
and both write it. The id is now reserved *before* the session starts, by
pushing the story branch's ref to the remote with a claim that succeeds only
when the ref does not already exist — so the remote decides, and two clones can
never plan the same id.

A claim is *consumed* by the plan commit that is pushed onto the ref it
reserved: a successful session releases nothing and leaves no ref behind beyond
the story branch itself. A claim nothing will consume — a session that wrote
neither a story nor a draft, or whose draft the developer chose to discard — is
released, and a release that could not be made is reported rather than passed
over. A session that ended with a draft kept keeps its claim, because going
back to that session can still write the story under that id. Where a
session's artifact carries an id other than the reserved one, planning first
claims the id the artifact carries, with the same `claim`, and only then gives
the reserved one back; where that claim cannot be made, the reserved claim is
kept.

Every function returns what happened rather than printing it, the shape
`plan_commit` and `worktrees` have. Nothing here raises and nothing here prints.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import story_coordinator

#: A story id is `story-` and a number, which is the shape `story_branch`
#: composes a branch name from and the shape a story artifact is named with.
STORY_NUMBER = re.compile(r"story-(\d+)$")


def format_story_id(number: int) -> str:
    """The story id for a story number, in the one format ids are written in.

    The reservation writes every id it claims through this, and `story_id_of`
    reads `--story`'s value back into it, so a number typed on the command line
    and an id the reservation claimed are spelled one way.
    """
    return f"story-{number:03d}"


def story_id_of(value: str) -> str | None:
    """The story id `value` names, or None where it names none.

    Both a story number (`239`) and a story id (`story-239`) name the same
    story; anything else is not a story id and is answered with None, so a
    caller refuses it rather than guessing.
    """
    text = str(value).strip()
    match = STORY_NUMBER.match(text)
    digits = match.group(1) if match else (text if text.isdigit() else "")
    return format_story_id(int(digits)) if digits else None

#: How many ids one invocation may try to claim before it gives up. A refused
#: claim means somebody else took that id, so the next one is tried; a bound
#: exists because a remote refusing every claim for some reason other than the
#: ref existing would otherwise be walked forever, and the bound is named when
#: it is reached so the refusal says what stopped rather than only that
#: something did.
MAX_CLAIM_ATTEMPTS = 10


@dataclass(frozen=True)
class Reservation:
    """What an attempt to reserve an id did.

    `story_id` is the id reserved, or the last one tried when nothing was.
    `remote` is empty where the repository configures none, and then `reserved`
    is true on a *local* claim: nothing was pushed, nothing has to be released,
    and `local` says so, because a caller telling a developer their id is
    reserved when no remote heard of it would be telling them something false.
    """

    story_id: str
    branch: str
    remote: str
    reserved: bool
    local: bool = False
    attempts: int = 0
    problems: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Release:
    """What an attempt to release an unconsumed claim did."""

    branch: str
    remote: str
    released: bool
    detail: str = ""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )


def _numbers(names) -> list[int]:
    return [
        int(match.group(1))
        for match in (STORY_NUMBER.search(name) for name in names)
        if match is not None
    ]


def story_branch_refs(target_root: Path, config: dict) -> list[str]:
    """Every story branch this clone knows, local and remote-tracking, as full
    ref names.

    Local branches under the configured prefix and remote-tracking refs under
    it, in the order git lists them. Full names rather than short ones, so a
    caller can tell a local branch (`refs/heads/...`) from a remote-tracking one
    (`refs/remotes/...`) without a second question. Which of these name a story
    is the caller's to decide by the id pattern; this is the enumeration alone,
    read by `highest_known` below and by the status listing, so the two cannot
    come to disagree about which branches this clone knows. A git that fails
    answers with no branches, which is the same as knowing none.

    Both patterns carry the prefix exactly as configured, trailing slash and
    all, because a `*` in a ref pattern does not cross a slash: a prefix ending
    in `/` names a directory of refs, and only `refs/remotes/*/story/*` reaches
    the branches beneath it, where `refs/remotes/*/story*` reaches none.
    """
    prefix = config.get("branch_prefix", "story/")
    listed = _git(
        target_root,
        "for-each-ref",
        "--format=%(refname)",
        f"refs/heads/{prefix}*",
        f"refs/remotes/*/{prefix}*",
    )
    if listed.returncode != 0:
        return []
    return listed.stdout.split()


def highest_known(target_root: Path, config: dict) -> int:
    """The highest story id this clone knows of, from three places at once.

    The stories directory, because an artifact planned and not yet pushed is
    still an id somebody used. Local branches under the configured prefix,
    because a branch cut and not yet pushed is the same. And remote-tracking
    refs under it, because a fetch is how this clone learns what other clones
    have claimed — both of those read through `story_branch_refs`, the one
    enumeration of story branches the status listing reads too. Zero when none
    of the three knows anything, so the first id a repository ever plans is
    one.

    It is a *candidate*, not an answer: the answer comes from the remote
    refusing or accepting the claim built on it.
    """
    stories_dir = target_root / config.get("stories_dir", ".harness/stories")
    known: list[int] = []
    if stories_dir.is_dir():
        known += _numbers(path.stem for path in stories_dir.glob("*.yaml"))
    known += _numbers(story_branch_refs(target_root, config))
    return max(known, default=0)


def remote_unreachable(target_root: Path, remote: str) -> str:
    """Why `remote` cannot be reached, or "" when it can.

    Asked before a worktree is created, before an agent is invoked and before
    anything is written, because a reservation that cannot be made means the
    whole invocation cannot do what it was asked to do — and discovering that
    after a session has run costs the session.
    """
    if not remote:
        return ""
    result = _git(target_root, "ls-remote", "--exit-code", "--heads", remote, "HEAD")
    # An exit code of 2 is "no matching refs", which is a remote that answered
    # about a repository with no branches. Only a failure to reach it counts.
    if result.returncode in (0, 2):
        return ""
    lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
    return "; ".join(lines) or f"git could not reach {remote}"


def claim(
    target_root: Path, remote: str, branch: str, start_point: str
) -> tuple[bool, str]:
    """Push `start_point` to `branch` on `remote`, expecting the ref to be absent.

    `--force-with-lease=<ref>:` with an empty expected value is git's way of
    saying the named ref must not already exist, so the remote is what decides
    whether this id is free. Returns whether the claim was made and, when it
    was not, what git said — which the caller reads as "somebody else has that
    id" and tries the next one.

    The lease alone does not answer the question, because a ref that already
    stands at the very commit being pushed makes the push a no-op: git reports
    "Everything up-to-date" and exits zero without consulting the lease, so an
    id somebody else already holds at this base would read as free. `--porcelain`
    is what distinguishes the two — it flags each ref with `*` when the push
    created it, `=` when there was nothing to do and `!` when it was rejected —
    so a claim is made only where the push *created* the ref.
    """
    result = _git(
        target_root,
        "push",
        "--porcelain",
        f"--force-with-lease=refs/heads/{branch}:",
        remote,
        f"{start_point}:refs/heads/{branch}",
    )
    created = any(
        line.startswith("*\t") and line.split("\t")[1].endswith(
            f":refs/heads/{branch}")
        for line in result.stdout.splitlines()
    )
    if result.returncode == 0 and created:
        return True, ""
    # git says why on stderr when it rejected the push, and says nothing there
    # when the push was the no-op above; the porcelain line is what carries the
    # reason in that case.
    said = result.stderr.splitlines() or result.stdout.splitlines()
    lines = [line.strip() for line in said if line.strip()]
    return False, "; ".join(lines) or "git refused the claim without saying why"


def reserve(
    target_root: Path,
    config: dict,
    start_point: str,
    remote: str,
    maximum: int = MAX_CLAIM_ATTEMPTS,
) -> Reservation:
    """Reserve the next free story id, or say why none could be reserved.

    The candidate is `highest_known` plus one; a refused claim means the remote
    already holds that ref, so the next id is tried, bounded by `maximum` and
    naming the bound when it is reached.

    A repository with no remote configured plans on a *local* claim: there is
    nothing to push to, so the candidate is taken as it stands and the
    reservation says outright that nothing was reserved. That is weaker than a
    claim and is reported as weaker rather than presented as one.
    """
    candidate = highest_known(target_root, config) + 1
    if not remote:
        story_id = format_story_id(candidate)
        return Reservation(
            story_id,
            story_coordinator.story_branch(config, story_id),
            "",
            True,
            local=True,
            attempts=1,
        )
    refusals: list[str] = []
    for attempt in range(1, maximum + 1):
        story_id = format_story_id(candidate)
        branch = story_coordinator.story_branch(config, story_id)
        made, detail = claim(target_root, remote, branch, start_point)
        if made:
            return Reservation(story_id, branch, remote, True, attempts=attempt)
        refusals.append(f"{story_id}: {detail}")
        candidate += 1
    story_id = format_story_id(candidate - 1)
    return Reservation(
        story_id,
        story_coordinator.story_branch(config, story_id),
        remote,
        False,
        attempts=maximum,
        problems=[
            f"{maximum} consecutive claims were refused, which is "
            f"{MAX_CLAIM_ATTEMPTS if maximum == MAX_CLAIM_ATTEMPTS else maximum} "
            f"— the bound on how many ids one invocation tries",
            *refusals,
        ],
    )


def release(target_root: Path, remote: str, branch: str) -> Release:
    """Delete a ref a claim created and no plan commit was pushed onto.

    A reservation nothing consumed is an id nobody can ever use again, so it is
    given back. A repository that made a local claim has nothing to give back
    and says so; a delete that failed is reported rather than passed over,
    because an unreleased claim is a silently burnt id.
    """
    if not remote:
        return Release(branch, "", True, "no remote, so the claim was local")
    result = _git(target_root, "push", remote, "--delete", branch)
    if result.returncode != 0:
        lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
        return Release(
            branch,
            remote,
            False,
            "; ".join(lines) or "git refused the delete without saying why",
        )
    return Release(branch, remote, True)
