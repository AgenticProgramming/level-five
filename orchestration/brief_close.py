"""Close the brief of every story a push to the default branch brought there.

`l5-tracker close --before <commit> --after <commit>` hands over to `close`,
which a repository's CI runs on every push to its default branch: GitHub's
adapter offers a workflow that does, and a GitLab project runs the same
command in a job of its own.

**A story is merged where its plan arrives.** The stories a push brought are
those whose artifact the configured stories directory holds at the later
commit and did not hold at the earlier one, each read at the later commit
through git, as `git_process` starts it. So a story merged into another
story's branch closes nothing until that branch reaches the default branch, a
merge carrying several stories closes each one's brief, and every merge style,
a push made without a pull request included, is read alike. Each artifact is
read through `story_coordinator.read_story`, the story parser steered by the
story schema, and its key through `brief_key.key_of`, never by a reading of
its text of this module's own.

**Each brief is closed by the tracker's close job.** The job is asked through
the tracker seam once per story recording a key, under
item_update_timeout_seconds or its default, and decides everything about the
key: whether closing is switched off, whether the key names an issue in the
repository, and whether that issue is open. One line per story is printed,
naming it through `brief_key.story_name`.

**What fails the command.** A story recording no key, closing switched off, an
earlier commit of all zeros (a branch's first push), a brief elsewhere and a
brief already closed are each ordinary, and the command exits zero. A refused
close, a state that could not be read, an artifact that cannot be read as a
story and a commit git cannot read each exit non-zero, after every other story
in the range was attempted, so a red job says a brief is still open.

Nothing writes a link from a pull request to a brief: a linked pull request
drives a board card's Status and fights the harness's own moves.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import brief_key
import git_process
import git_words
import item_update
import tracker
import tracker_jobs

#: An earlier commit git writes as all zeros: the push made the branch.
_NO_COMMIT = re.compile(r"^0+$")

#: What the bound of one close is called where it cannot be read.
WHAT_IS_BOUNDED = "closing a merged story's brief"

#: The block every story artifact carries, by the story schema; an artifact
#: the parser reads without one is not a story.
STORY_BLOCK = "story"


@dataclass(frozen=True)
class Arrived:
    """One story artifact a push brought: its path from the repository root
    and its story id, the artifact's name less its extension."""

    path: str
    story_id: str


class Unreadable(Exception):
    """A commit or an artifact git could not read, with the words to say."""


def _artifacts(target_root: Path, commit: str, stories_dir: PurePosixPath) -> set[str]:
    """The story artifacts `stories_dir` holds at `commit`, as paths from the
    repository root; raises Unreadable where git cannot read the commit."""
    if commit.startswith("-"):
        raise Unreadable(f"{commit!r} is not a commit git can read")
    listed = git_process.git(target_root, "ls-tree", "-r", "--name-only", "-z",
                             commit, "--", f"{stories_dir.as_posix()}/")
    if listed.returncode != 0:
        raise Unreadable(f"git could not read commit {commit}: "
                         f"{git_words.said(listed, 'it said nothing')}")
    return {path for path in listed.stdout.split("\0")
            if path and PurePosixPath(path).parent == stories_dir
            and PurePosixPath(path).suffix == ".yaml"}


def arrived(target_root: Path, config: dict, before: str, after: str) -> list[Arrived]:
    """The story artifacts the configured stories directory holds at `after`
    and not at `before`, in name order; raises Unreadable where git cannot
    read either commit."""
    stories_dir = PurePosixPath(
        str(config.get("stories_dir", ".harness/stories")).strip().strip("/"))
    new = _artifacts(target_root, after, stories_dir)
    new -= _artifacts(target_root, before, stories_dir)
    return [Arrived(path, PurePosixPath(path).stem) for path in sorted(new)]


def _key_of(target_root: Path, commit: str, path: str,
            harness_root: Path | None) -> tuple[str, str]:
    """`(key, label)` the artifact at `path` records at `commit`, read through
    the coordinator's one reading of a story artifact, the story parser
    steered by the story schema; raises Unreadable where it cannot be read as
    a story. Only the parse is asked of it: whether the artifact also holds to
    the schema of the harness reading it now decides nothing about which
    brief it records."""
    import story_coordinator

    shown = git_process.git(target_root, "show", f"{commit}:{path}", as_bytes=True)
    if shown.returncode != 0:
        raise Unreadable(f"git could not read {path} at {commit}: "
                         f"{git_words.said(shown, 'it said nothing')}")
    try:
        text = shown.stdout.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Unreadable(f"{path} at {commit} is not UTF-8 text: {error}") from error
    reading = story_coordinator.read_story(text, harness_root)
    parsed = reading.parsed
    if parsed is None:
        raise Unreadable(f"{path} at {commit} cannot be read as a story: "
                         f"{'; '.join(reading.problems)}")
    if not isinstance(parsed.get(STORY_BLOCK), dict):
        raise Unreadable(f"{path} at {commit} cannot be read as a story: it carries no "
                         f"{STORY_BLOCK} block")
    return brief_key.key_of(parsed), brief_key.label_of(parsed)


def _closed(carrier, key: str, timeout: float, target_root: Path) -> tuple[bool, str]:
    """`(ok, words)` for asking the close job about `key`."""
    answer = carrier.run(json.dumps({"key": key}).encode("utf-8"), timeout,
                         cwd=tracker.cwd_of(target_root), env=tracker.environment())
    told = answer.stderr.decode("utf-8", "replace").strip()
    if answer.launch_problem:
        return False, answer.launch_problem
    if answer.timed_out:
        return False, (f"closing {key} ran past its bound of {timeout:g} seconds and "
                       "was stopped, so it may still be open")
    if answer.returncode != 0:
        return False, tracker_jobs.tail(told) or (
            f"the close job exited {answer.returncode} and said nothing")
    document = tracker_jobs.parsed(answer.stdout.decode("utf-8", "replace"))
    words = document.get("said") if isinstance(document, dict) else None
    if not isinstance(words, str) or not words:
        return False, ("the close job answered no outcome, so whether the brief "
                       "is closed is not known")
    return True, words


def close(target_root: Path, config: dict, before: str, after: str, *,
          harness_root: Path | None = None, out=None, err=None) -> int:
    """Close the brief of every story the push from `before` to `after`
    brought; zero where nothing failed.

    The caller has already refused a configuration naming no adapter or
    carrying a tracker problem.
    """
    out = out or sys.stdout
    err = err or sys.stderr
    if _NO_COMMIT.match(before.strip()):
        print(f"the push's earlier commit, {before}, names nothing, which is a "
              "branch's first push, so no story is read as merged by it",
              file=out)
        return 0
    timeout, problem = item_update.bound_from(
        config.get(item_update.TIMEOUT_KEY), item_update.TIMEOUT_KEY,
        item_update.DEFAULT_TIMEOUT_SECONDS, WHAT_IS_BOUNDED)
    if problem:
        print(problem, file=err)
        return 1
    carrier, problem = tracker.carrier(config, tracker.CLOSE)
    if carrier is None:
        print(problem or "no adapter carries the close job", file=err)
        return 1
    try:
        stories = arrived(target_root, config, before.strip(), after.strip())
    except Unreadable as error:
        print(f"{error}, so no story could be read as merged and no brief was "
              "closed", file=err)
        return 1
    if not stories:
        print(f"the push from {before} to {after} brought no story's plan, so no "
              "brief was closed", file=out)
        return 0
    failed = False
    for story in stories:
        try:
            key, label = _key_of(target_root, after.strip(), story.path, harness_root)
        except Unreadable as error:
            print(f"{story.story_id}: {error}, so its brief was not closed", file=err)
            failed = True
            continue
        name = brief_key.story_name(story.story_id, key, label)
        if not key:
            print(f"{name}: records no brief, so nothing was closed", file=out)
            continue
        ok, words = _closed(carrier, key, timeout, target_root)
        if ok:
            print(f"{name}: {words}", file=out)
        else:
            print(f"{name}: {words}", file=err)
            failed = True
    return 1 if failed else 0
