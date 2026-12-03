"""A passing whole-suite run, recorded once and counted wherever it happened.

Before a story's branch can be merged the harness has already run the whole
suite on it, in a fresh clone with the story committed. This module is what
lets that one run count: it says which files the run tested, decides whether
the commit the run's push landed is those files, and composes what the
tracker's pass job — the adapter the `tracker` block names, or a target's
configured command — is handed to record the pass where that target's CI can
find it.

**The fingerprint.** `fingerprint` is git's tree hash of a tree with the
target's record directories left out — the history, run and log directories
its configuration names, or their defaults — each only where it lies strictly
beneath the target root. The harness writes those after its suite has run and
no test reads them, so a tree differing from the tested one only inside them is
the tested files. A directory configured at the root or outside it leaves
nothing out, because leaving the root out would leave everything out. It is one
function, called in the clone at check time and on the pushed tip at publish
time, so the two fingerprints cannot be computed two ways. It leaves every
record directory out in one walk of the tree, so a tree two of them share is
listed and rebuilt once, and it rewrites trees
with `git ls-tree` and `git mktree` and nothing else: no index is read or
written and no working tree is touched, so a caller's tree and index are left
exactly as they were.

**The decision.** `decide` publishes only where the push landed on a remote,
because a status can only go on a commit the remote holds, and only where the
clean-clone record shows the configured test command ran unnarrowed and exited
zero with a fingerprint equal to the pushed tip's. That last comparison is a
statement about content, so a record left by an earlier check of the same run
can be published only where it tested exactly what was pushed. Anything else is
a reason, said once and nowhere written.

**The runner's version.** `runner_version` asks the runner the suite ran
under for its version, in the clone at check time, and is the one command of
the target's this module runs. It is launched in a session of its own with its
output going to files, and its whole process group is killed at a short bound,
because a runner that ignores its arguments may start the suite again. What it
printed is recorded verbatim and interpreted nowhere.

**What this module does not do.** It does not run the pass job, writes no
file and decides no status: the coordinator hands the question to the tracker
seam's carrier through the item-update seam's one invocation and reports the
outcome on stderr alone, because after the push the tree must stay as the push
left it.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import git_process
import git_remote
import git_words
import harness_config
import process_tree

#: The command a passing suite run is published by running, for a tracker no
#: adapter covers; the tracker seam reads it.
COMMAND_KEY = "suite_pass_command"

#: How long that command may run before it is killed.
TIMEOUT_KEY = "suite_pass_timeout_seconds"

#: The bound when the target declares none: 60 seconds, the item command's,
#: and a real duration for that command's reason — zero would be no bound.
DEFAULT_TIMEOUT_SECONDS = 60.0

#: How long the runner is given to say its version. Short, because the answer
#: is one line and nothing waits on it but the record.
RUNNER_VERSION_TIMEOUT_SECONDS = 10.0

#: The run directory's fallback, spelled as the coordinator spells it.
DEFAULT_RUNS_DIR = ".harness/runs"


def record_directories(target_root: Path, config: dict) -> tuple[str, ...]:
    """The record directories a fingerprint leaves out, relative to the root.

    The history, run and log directories the configuration names, or their
    defaults, each kept only where it lies strictly beneath `target_root`. A
    directory at the root or outside it is dropped from the list rather than
    left out of the tree, because leaving it out would leave out either
    everything or something the harness does not own.
    """
    named = (
        harness_config.history_dir(target_root, config),
        target_root / config.get("runs_dir", DEFAULT_RUNS_DIR),
        harness_config.run_log_path(target_root, config, "_").parent,
    )
    root = os.path.normpath(os.path.abspath(target_root))
    kept: list[str] = []
    for directory in named:
        candidate = os.path.normpath(os.path.abspath(directory))
        relative = os.path.relpath(candidate, root)
        if relative == "." or relative == ".." or relative.startswith(".." + os.sep):
            continue
        posix = Path(relative).as_posix()
        if posix not in kept:
            kept.append(posix)
    return tuple(kept)


class _Unanswered(Exception):
    """git could not answer a question the fingerprint asked of it."""


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    """What git wrote to its ordinary output, as bytes, through `git_process`.

    Raises `_Unanswered` naming git's words where git exits non-zero.
    """
    answered = git_process.git(repo, *args, input=stdin, as_bytes=True)
    if answered.returncode != 0:
        opening = f"git {' '.join(args)} exited {answered.returncode}"
        said = git_words.said(answered, "")
        raise _Unanswered(f"{opening}: {said}" if said else opening)
    return answered.stdout


def _rebuilt(repo: Path, entries: list[bytes]) -> str:
    """The tree whose entries are `entries`, in `git ls-tree -z` form."""
    made = _git(repo, "mktree", "-z", "--missing",
                stdin=b"".join(entry + b"\0" for entry in entries))
    return made.decode("ascii").strip()


#: A path to remove whole, in the trie `_removals` builds.
_REMOVED = True


def _removals(directories: tuple[str, ...]) -> dict:
    """Every record directory's path as one trie of name components.

    A name mapped to `_REMOVED` is left out whole; a name mapped to a dict is a
    tree the walk descends into. A directory nested inside another being left
    out is already left out with it, so it adds nothing.
    """
    trie: dict = {}
    for directory in directories:
        parts = tuple(os.fsencode(part) for part in Path(directory).parts)
        node = trie
        for part in parts[:-1]:
            below = node.get(part)
            if below is _REMOVED:
                break
            node = node.setdefault(part, {})
        else:
            node[parts[-1]] = _REMOVED
    return trie


def _without(repo: Path, tree: str, removals: dict) -> tuple[str, bool]:
    """`tree` with every path `removals` names left out, and whether it is now empty.

    One walk: each tree on the way to a record directory is listed once and,
    where anything beneath it was left out, rebuilt once, whichever record
    directories share it. An entry emptied by the removal is dropped too, which
    is what git's own index would write for a directory with nothing left in it.
    """
    listing = [entry for entry in _git(repo, "ls-tree", "-z", tree).split(b"\0")
               if entry]
    kept: list[bytes] = []
    changed = False
    for entry in listing:
        meta, _, name = entry.partition(b"\t")
        removal = removals.get(name)
        if removal is None:
            kept.append(entry)
            continue
        if removal is _REMOVED:
            changed = True
            continue
        mode, kind, obj = meta.split(b" ")
        if kind != b"tree":
            kept.append(entry)
            continue
        inner, emptied = _without(repo, obj.decode("ascii"), removal)
        if inner == obj.decode("ascii"):
            kept.append(entry)
            continue
        changed = True
        if not emptied:
            kept.append(mode + b" tree " + inner.encode("ascii") + b"\t" + name)
    if not changed:
        return tree, not listing
    return _rebuilt(repo, kept), not kept


def fingerprint(repo: Path, tree: str, *, target_root: Path,
                config: dict) -> str | None:
    """git's tree hash of `tree` with the target's record directories left out.

    `repo` is the repository the tree is read from — the clone at check time,
    the target at publish time — and `target_root` is the root the configured
    directories are resolved against. Every record directory is left out in
    one walk of the tree, so a tree two of them share — the harness's own
    directory holding the history, run and log directories — is listed and
    rebuilt once rather than once per directory; the hash is the one leaving
    them out one at a time would give. None where git could not answer, which
    a caller records as no fingerprint rather than as a fingerprint of
    something else.
    """
    try:
        removals = _removals(record_directories(target_root, config))
        if not removals:
            return tree
        current, _ = _without(repo, tree, removals)
        return current
    except (_Unanswered, OSError, ValueError):
        return None


def tree_of(repo: Path, revision: str) -> str | None:
    """The tree a revision names, or None where git could not say."""
    try:
        return _git(repo, "rev-parse", "--verify", "--quiet",
                    f"{revision}^{{tree}}").decode("ascii").strip() or None
    except (_Unanswered, OSError, ValueError):
        return None


def runner_version(directory: Path, runner: str,
                   timeout: float = RUNNER_VERSION_TIMEOUT_SECONDS) -> str | None:
    """The first line the runner prints when asked `--version`, verbatim.

    Asked in `directory` with stdin closed and under `timeout`, and recorded
    only where it answered in time and exited zero: anything else is None, and
    the pass is published without a version. The line is taken from stdout,
    or from stderr where stdout said nothing, and is never interpreted here.

    The runner is a command the target configured, and nothing says it reads
    its arguments: a wrapper script that ignores them starts the suite again.
    So it is run through `process_tree.run_bounded`, the one bounded run,
    shared with the commands the harness runs for a target and the git
    commands it sends to a remote: in a session of its own (a job on
    Windows), so the kill at the bound reaches every process it started and
    not only the runner, and with its output kept in anonymous temporary files
    rather than pipes, so what is waited on is the runner answering and not
    every descendant letting go of a pipe, and nothing is left to remove. On
    expiry everything it started is stopped and the runner reaped under the
    same bound, and nothing is recorded.
    """
    try:
        run = process_tree.run_bounded(
            [runner, "--version"],
            timeout,
            cwd=directory,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        return None
    if run.timed_out or run.returncode != 0:
        return None
    streams = (process_tree.decoded(run.stdout), process_tree.decoded(run.stderr))
    for stream in streams:
        for line in stream.splitlines():
            if line.strip():
                return line.rstrip()
    return None


def declared_bound(config: dict) -> object:
    """The pass job's declared bound, read and not judged.

    The bound is judged by the item-update seam's one reading of a bound, so a
    suite-pass bound and an item-update bound are refused for the same reasons
    in the same words. What carries the pass out — the adapter the `tracker`
    block names or a configured `suite_pass_command` — is the tracker seam's
    answer, asked by the caller after the bound is judged.
    """
    declared = config.get(TIMEOUT_KEY)
    return declared


@dataclass(frozen=True)
class Decision:
    """Whether to publish, and what to ask the command, or why not.

    `question` is the document handed to the command on stdin where the pass
    is published, and None otherwise, with `reason` saying why.
    """

    question: dict | None = None
    reason: str = ""


def _unnarrowed(scope: object) -> bool:
    """Whether a recorded scope is the configured command run as configured.

    Decided through the one rule that compares recorded scopes: a run counts as
    a whole-suite pass exactly where it shadows a run narrowed by nothing.
    """
    from story_coordinator import suite_run_shadows

    if not isinstance(scope, list) or not all(isinstance(s, str) for s in scope):
        return False
    return suite_run_shadows(scope, ())


def _recorded(record_path: Path | None) -> tuple[dict | None, str]:
    if record_path is None:
        return None, "no stage of the workflow declares a clean-clone check"
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, f"there is no clean-clone record at {record_path}"
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as problem:
        return None, f"the clean-clone record at {record_path} could not be read: {problem}"
    if not isinstance(record, dict):
        return None, f"the clean-clone record at {record_path} is not an object"
    return record, ""


def decide(record_path: Path | None, target_root: Path, config: dict, *,
           story_id: str, remote: str, commit: str) -> Decision:
    """Whether the pushed tip carries a pass the clean-clone check made.

    `remote` is empty where no remote resolved and `commit` is empty where the
    push did not land; either refuses, because a status can only go on a commit
    the remote holds. Otherwise the clean-clone record must show the configured
    command ran unnarrowed and exited zero, and carry a fingerprint equal to the
    pushed tip's.
    """
    if not remote:
        return Decision(reason="no remote resolved, so there is no commit a "
                               "status could go on")
    if not commit:
        return Decision(reason=f"the push to {remote} did not land, and a status "
                               f"can only go on a commit the remote holds")
    record, problem = _recorded(record_path)
    if record is None:
        return Decision(reason=problem)
    if record.get("ran") is not True:
        return Decision(reason="the clean-clone check's suite did not run")
    if record.get("exit_code") != 0:
        return Decision(reason=f"the clean-clone check's suite exited "
                               f"{record.get('exit_code')}, not zero")
    if not _unnarrowed(record.get("scope")):
        return Decision(reason="the clean-clone check's run was narrowed, so it "
                               "was not a whole-suite run")
    tested = record.get("fingerprint")
    if not isinstance(tested, str) or not tested:
        return Decision(reason="the clean-clone record carries no fingerprint")
    tree = tree_of(target_root, commit)
    if tree is None:
        return Decision(reason=f"the tree of the pushed tip {commit[:12]} could "
                               f"not be read")
    pushed = fingerprint(target_root, tree, target_root=target_root, config=config)
    if pushed is None:
        return Decision(reason=f"the fingerprint of the pushed tip {commit[:12]} "
                               f"could not be computed")
    if pushed != tested:
        return Decision(reason=f"the pushed tip {commit[:12]} is not the files the "
                               f"clean-clone check tested (fingerprint {pushed} "
                               f"against {tested})")
    question = {
        "commit": commit,
        "tree": tree,
        "tested_tree": record.get("tree") or "",
        "story_id": story_id,
        "remote": remote,
    }
    # Where the push landed, so a command can name the repository it landed
    # on without asking git itself: the one asker of that question, which the
    # push's read-back already asked in this run.
    url = git_remote.push_address(target_root, remote)
    if url:
        question["remote_url"] = url
    version = record.get("runner_version")
    if isinstance(version, str) and version:
        question["runner_version"] = version
    return Decision(question=question)
