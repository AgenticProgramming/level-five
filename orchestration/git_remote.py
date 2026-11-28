"""Which remote answers for this repository, wherever the question is asked.

Several places here each need to know which remote a repository uses, and until
story-200 they each worked it out their own way and did not agree. The
plan-time code looked for a remote named `origin` and gave up when it found
none; the run-time code fell back to whatever remote the repository did have.
In a clone whose only remote is named something else that disagreement decided
something real: planning concluded there was no remote to reserve a story id
on, claimed the id purely locally and pushed nothing, so two clones could plan
the same id — the exact collision the reservation mechanism exists to remove —
while the same repository's run path fetched story branches from that remote
quite happily.

So the question has one answer here and every asker calls it: the remote the
branch is configured to track, else `origin` where a remote of that name
exists, else the first remote git lists, else nothing at all. Deleting the
plan-time function rather than keeping it as a second name for the same idea is
what makes that a property of the code rather than of today's agreement between
two copies.

Where a push to a remote lands is the other question of this kind, and it has
one asker here too, `push_address`, read by the run's read-back of its push and
by the published pass. Both were asked inline in two places before story-246.

Within a run both answers are held from git's first answer (see
`held_answers`), so a run asks git each once for each branch or remote it is
asked about, except that which remote answers for a branch is forgotten at the
acts of a run that can change it and asked again after them; outside a run
they are asked afresh every time. Why nothing can change each answer while it
is held, and where the run forgets one, is written beside each.

Every function returns what happened rather than printing it, the shape
`plan_commit`, `story_ids` and `worktrees` already have. Nothing here raises and
nothing here prints: a git that failed, a path that is not a repository and a
repository with no remote are each answered with the empty string, which is the
one-directional bias every other reader of a target repository here takes —
nothing establishable is reported as nothing rather than as something false. A
caller that acts on there being no remote asks `listing_problem` as well, which
tells a repository with no remote from one whose remotes git could not list and
carries what git said of the second.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import git_words
import held_answers

#: The kinds of answer this module holds within a run; see `held_answers`.
REMOTE_FOR_A_BRANCH = "remote for a branch"
PUSH_ADDRESS = "push address"


def _git(target_root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(target_root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def current_branch(target_root: Path) -> str:
    """The abbreviated HEAD at `target_root`, or "" when git cannot say.

    A detached HEAD abbreviates to the literal `HEAD`, which is returned as it
    is rather than translated: what a caller does about a tree standing on no
    branch is the caller's, and `resolve` below reads that value as a branch
    that tracks nothing.
    """
    result = _git(target_root, "rev-parse", "--abbrev-ref", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else ""


def resolve(target_root: Path, branch: str | None = None) -> str:
    """The remote that answers for `target_root`, or "" when none does.

    Git's own record of the branch first — `branch.<name>.remote`, which a
    branch that tracks something has stated — so a branch that tracks a remote
    it has never been pushed to still resolves to it. The repository's remotes
    otherwise, preferring `origin` and taking the first git lists when there is
    no `origin`, because a clone whose one remote is named something else has
    named it and there is nothing else it could mean.

    `branch` is the branch asked about; omitted, it is the one checked out. A
    detached HEAD is a branch that tracks nothing rather than a failure, so it
    falls through to the listing and resolves to the remote the repository has.

    Empty means there is no remote to reach, which a caller reports rather than
    attempts.

    Within a run the answer is held from git's first answer until the run
    ends, keyed by the tree and the branch asked about — never by "the branch
    checked out", which is asked afresh every time, because a run creates and
    checks out branches — except that it is never held across an act that can
    write a branch's tracking setting. The harness's own code writes no remote
    setting: its push never sets an upstream and nothing adds or removes a
    remote. An agent is denied `git config` and `git remote`, but it may run
    `git branch` — the Bash guard denies no form of it and both shipped
    configurations grant it — and `git branch --set-upstream-to`, `--track`
    and `--unset-upstream` write `branch.<name>.remote`, the setting read here
    first. The run's cut of its worktree can write it too, because git may
    record a tracking setting for the new branch depending on the developer's
    `branch.autoSetupMerge`. So the run forgets this kind of answer at two
    points: at the cut, which comes after every pre-flight reader and before
    any agent's turn, so a lookup asked before it is asked again after it; and
    in `_complete` after the post-story inspection, the one agent turn that can
    come between the completion report's branch section and the push, so the
    push then asks git again. An answer git did not give is not held.
    """
    if branch is None:
        branch = current_branch(target_root)
    return held_answers.held(
        REMOTE_FOR_A_BRANCH,
        (str(target_root), branch),
        lambda: _ask_remote(target_root, branch),
    )


def answered(target_root: Path, branch: str) -> bool:
    """Whether the open run holds git's answer to which remote answers for `branch`.

    True only inside a run, and only where git gave the answer `resolve`
    returned — so a caller can tell "this repository has no remote" from "git
    could not say" without asking git again.
    """
    return held_answers.holds(REMOTE_FOR_A_BRANCH, (str(target_root), branch))


def listing_problem(target_root: Path, branch: str | None = None) -> str:
    """Why git could not say which remote answers for `branch`, or "".

    `resolve` answers both "this repository has no remote" and "git could not
    list its remotes" with the empty string, and a caller that acts on there
    being no remote must not treat the second as the first. This tells them
    apart, inside a run and outside one alike: "" where a remote resolves or
    git answered that there is none, and otherwise one clause saying git could
    not name the remote, carrying what git said, read through `git_words`, for
    a caller to build its sentence on. Inside a run git's answer that there is none is held, so it is
    not asked again; outside a run, or where git gave no answer, git is asked
    once more for its words.
    """
    if branch is None:
        branch = current_branch(target_root)
    if resolve(target_root, branch) or answered(target_root, branch):
        return ""
    remote, given, problem = _asked(target_root, branch)
    if remote or given:
        return ""
    return problem


def _ask_remote(target_root: Path, branch: str) -> tuple[str, bool]:
    remote, given, _problem = _asked(target_root, branch)
    return remote, given


def _asked(target_root: Path, branch: str) -> tuple[str, bool, str]:
    """The remote, whether git gave the answer, and what git said where not."""
    if branch and branch != "HEAD":
        configured = _git(target_root, "config", f"branch.{branch}.remote")
        # `git config` exits 1 for a key that is not set, which is an answer;
        # anything else it exits with is git failing to give one.
        if configured.returncode not in (0, 1):
            said = git_words.said(
                configured, f"git config exited {configured.returncode}")
            return "", False, (
                f"git could not read which remote {branch} tracks: "
                f"{said.rstrip('.')}"
            )
        remote = configured.stdout.strip() if configured.returncode == 0 else ""
        if remote:
            return remote, True, ""
    remotes = _git(target_root, "remote")
    if remotes.returncode != 0:
        said = git_words.said(remotes, f"git remote exited {remotes.returncode}")
        return "", False, f"git could not list the remotes: {said.rstrip('.')}"
    names = remotes.stdout.split()
    if not names:
        return "", True, ""
    return ("origin" if "origin" in names else names[0]), True, ""


def push_address(target_root: Path, remote: str) -> str:
    """Where a push to `remote` lands, as git names it, or "" where it cannot say.

    `git remote get-url --push`, which git answers with the plain URL where no
    separate push URL is set. This is the one asker of the question: the run's
    read-back of its push asks the remote at this address, because the question
    there is where a push of the branch lands, and the published pass hands it
    to the publishing command beside the remote's name. Opaque here — nothing
    parses or interprets it.

    Within a run the answer is held from the first time it is asked — the
    push's read-back — until the run ends, keyed by the tree and the remote,
    and read again by the published pass. It is remote configuration, which
    nothing in a run writes and a stage's agent is denied writing. An answer git
    did not give is not held.
    """
    return held_answers.held(
        PUSH_ADDRESS, (str(target_root), remote),
        lambda: _ask_push_address(target_root, remote),
    )


def _ask_push_address(target_root: Path, remote: str) -> tuple[str, bool]:
    result = _git(target_root, "remote", "get-url", "--push", remote)
    if result.returncode != 0:
        return "", False
    return result.stdout.strip(), True
