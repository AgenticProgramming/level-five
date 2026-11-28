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
claims the id the artifact carries, through `_claim`, the same claim a
reservation makes, and only then gives the reserved one back; where that claim
cannot be made, the reserved claim is kept.

Every function returns what happened rather than printing it, the shape
`plan_commit` and `worktrees` have. Nothing here raises and nothing here prints.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import git_remote
import git_words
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

    `claim_may_stand` is true where the reservation ended on a claim killed at
    its bound: a push killed there may have landed before it was killed, so
    `branch` may now stand on `remote` with nothing to consume it. A caller
    refusing such a reservation says so, rather than that nothing was created.
    """

    story_id: str
    branch: str
    remote: str
    reserved: bool
    local: bool = False
    attempts: int = 0
    problems: list[str] = field(default_factory=list)
    claim_may_stand: bool = False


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


def _remote_git(target_root: Path, *args: str, bound: float):
    """One git command against a remote, through the one bounded remote run.

    Every command this module sends a remote — the reachability check, the
    claim and the release — goes through `story_coordinator._bounded_remote`,
    prompting off and bounded, so a remote that never answers costs planning
    the bound and a sentence rather than a hung invocation. `bound` is read by
    the caller at call time, so a bound substituted for the constant is the
    bound the command gets.
    """
    return story_coordinator._bounded_remote(
        ["git", "-C", str(target_root), *args], act=args[0], bound=bound)


def _not_answered(outcome) -> bool:
    """Whether a remote command was killed at its bound or never started."""
    return bool(outcome.timed_out or outcome.spawn_problem)


def remote_unreachable(target_root: Path, remote: str) -> str:
    """Why `remote` cannot be reached, or "" when it can.

    Asked before a worktree is created, before an agent is invoked and before
    anything is written, because a reservation that cannot be made means the
    whole invocation cannot do what it was asked to do — and discovering that
    after a session has run costs the session. With no remote it answers ""
    where git answered that there is none, and what git said where it could
    not list the remotes, which is refused as an unreachable remote is. It is
    a read, bounded at
    `FETCH_TIMEOUT_SECONDS`; one killed at that bound or never started is
    worded as `_remote_detail` words it.
    """
    if not remote:
        # A repository whose remotes git could not list is not one with no
        # remote, so it is answered as a remote that cannot be reached.
        return git_remote.listing_problem(target_root)
    result = _remote_git(
        target_root, "ls-remote", "--exit-code", "--heads", remote, "HEAD",
        bound=story_coordinator.FETCH_TIMEOUT_SECONDS)
    if _not_answered(result):
        return story_coordinator._remote_detail(result)
    # An exit code of 2 is "no matching refs", which is a remote that answered
    # about a repository with no branches. Only a failure to reach it counts.
    if result.returncode in (0, 2):
        return ""
    return git_words.said(result, f"git could not reach {remote}")


@dataclass(frozen=True)
class _Claim:
    """What one claim did: made, refused by the remote, or not answered.

    `ended` is a claim killed at its bound or one the platform would not
    start: nothing was learned about whether the id is free, so the
    reservation ends there rather than walking on to the next id. `detail`
    then says whether the claim's ref is known to stand on the remote, and
    `may_stand` is true for a claim killed at its bound, whose push may have
    landed before it was killed.
    """

    made: bool
    detail: str = ""
    ended: bool = False
    may_stand: bool = False


def _claim(
    target_root: Path, remote: str, branch: str, start_point: str
) -> _Claim:
    result = _remote_git(
        target_root,
        "push",
        "--porcelain",
        f"--force-with-lease=refs/heads/{branch}:",
        remote,
        f"{start_point}:refs/heads/{branch}",
        bound=story_coordinator.PUSH_TIMEOUT_SECONDS,
    )
    if result.spawn_problem:
        return _Claim(False, (
            f"{story_coordinator._remote_detail(result)}; no push was sent, "
            f"so this claim did not put {branch} on {remote}"
        ), ended=True)
    if result.timed_out:
        return _Claim(False, (
            f"{story_coordinator._remote_detail(result)}; whether {branch} "
            f"now stands on {remote} is not known, because a push killed at "
            "its bound may have landed before it was killed"
        ), ended=True, may_stand=True)
    created = any(
        line.startswith("*\t") and line.split("\t")[1].endswith(
            f":refs/heads/{branch}")
        for line in result.stdout.splitlines()
    )
    if result.returncode == 0 and created:
        return _Claim(True)
    # git says why on its error output when it rejected the push, and says
    # nothing there when the push was the no-op above; the porcelain line on
    # its ordinary output is what carries the reason in that case, which is
    # the case `git_words` reads the ordinary output for.
    return _Claim(False, git_words.said(
        result, "git refused the claim without saying why"))


def claim(
    target_root: Path, remote: str, branch: str, start_point: str
) -> tuple[bool, str]:
    """Push `start_point` to `branch` on `remote`, expecting the ref to be absent.

    `--force-with-lease=<ref>:` with an empty expected value is git's way of
    saying the named ref must not already exist, so the remote is what decides
    whether this id is free. Returns whether the claim was made and, when it
    was not, why. A claim the remote refused carries what git said, which the
    reservation reads as "somebody else has that id" and tries the next one.
    A claim killed at `PUSH_TIMEOUT_SECONDS` or one the platform would not
    start is not a refusal: it is worded as `_remote_detail` words it, says
    whether the claim's ref is known to stand on the remote, and ends the
    reservation rather than moving on.

    The lease alone does not answer the question, because a ref that already
    stands at the very commit being pushed makes the push a no-op: git reports
    "Everything up-to-date" and exits zero without consulting the lease, so an
    id somebody else already holds at this base would read as free. `--porcelain`
    is what distinguishes the two — it flags each ref with `*` when the push
    created it, `=` when there was nothing to do and `!` when it was rejected —
    so a claim is made only where the push *created* the ref.
    """
    made = _claim(target_root, remote, branch, start_point)
    return made.made, made.detail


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
    naming the bound when it is reached. A claim killed at its bound or never
    started ends the reservation there, saying whether its ref is known to
    stand on the remote.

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
        made = _claim(target_root, remote, branch, start_point)
        if made.made:
            return Reservation(story_id, branch, remote, True, attempts=attempt)
        if made.ended:
            # Nothing was learned about whether this id is free, so the next
            # id is not tried: a remote that never answers would be asked the
            # bound's worth of time once per id.
            return Reservation(
                story_id, branch, remote, False, attempts=attempt,
                problems=[
                    f"the claim on {story_id} was not answered, so no further "
                    "id was tried",
                    *refusals,
                    f"{story_id}: {made.detail}",
                ],
                claim_may_stand=made.may_stand,
            )
        refusals.append(f"{story_id}: {made.detail}")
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
    result = _remote_git(target_root, "push", remote, "--delete", branch,
                         bound=story_coordinator.PUSH_TIMEOUT_SECONDS)
    if _not_answered(result):
        return Release(branch, remote, False,
                       story_coordinator._remote_detail(result))
    if result.returncode != 0:
        return Release(
            branch,
            remote,
            False,
            git_words.said(result, "git refused the delete without saying why"),
        )
    return Release(branch, remote, True)
