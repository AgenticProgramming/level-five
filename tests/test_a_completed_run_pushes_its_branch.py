"""story-226 validation: a completed run pushes its story branch and confirms
the remote holds everything it committed.

When a story run finished, everything it had committed used to exist only in
the clone that ran it. Since planning reserves a story's number by pushing the
story's branch, the remote always holds a branch for the story carrying the
plan alone, so a pull request opened from it before anybody pushed looked
normal and merged nothing but the plan. This module holds the run's own push:
a completed run sends its branch to the remote that answers for it, reads back
where the remote's branch points, and counts the push as landed only when that
is the local tip. When the push does not land, or could not be attempted at
all, the run still completes, says so on the terminal, in events.log and in
the completion report, names what the remote does not hold and the command
that sends it, and withholds the tracker's ready-to-merge status.

What it leaves to other modules: which remote answers for a repository is
`tests/test_one_rule_resolves_the_remote.py`'s, which also shows this push
reaching the same remote as every other asker; and what the line about a moved
item-update command says, and when it is written, is
`tests/test_a_moved_tracker_command_is_named.py`'s — only its new place, inside
the completion commit, is held here.

Every run here is a real coordinator run driven by a fake agent runner against
a target built under a temporary directory, with a bare repository standing in
for the remote. Where the remote's branch points is always read from that bare
repository with git, never from anything the run printed or recorded. The
workflow, the target, the fake runner and the fake inspector are
`tests/test_an_inspection_records_what_it_cost.py`'s; the bare remote and the
git stand-ins are `tests/test_branch_base.py`'s; the moved-command stages are
`tests/test_a_moved_tracker_command_is_named.py`'s; and the process-table
helpers are `tests/test_filed_query.py`'s — each reused rather than copied. A
precondition the machine withheld is reported through `tests/machine_load.py`'s
`inconclusive`, the one route the suite has for it, either directly or through
the helpers borrowed from `tests/test_filed_query.py` that reach it.

Every absence asserted here is shown able to fail:

  * "the remote's branch is where it was" after an escalated run and a paused
    run sits beside the completed run on the same fixture, whose remote moves;
  * "a completed run leaves the remote at its tip" sits beside the same run
    with the push taken out, where the remote stays on the plan;
  * "a push that exited zero landed" is refuted by a stand-in push that exits
    zero and moves nothing, which the run reports as not landed;
  * "nothing is written after a push that landed" sits beside a push that did
    not land, after which the same snapshot differs;
  * "the branch section is not the body written before the completion
    commit", after a push that could not be attempted, sits beside the landed
    run's section, which is that body;
  * "nothing is left uncommitted in a target that tracks its run directory" is
    read by a status that is then shown reporting a line appended there, and
    where the post-story inspection writes there below the completion commit
    it sits beside a showing that the inspection's records differ from what
    the completion commit holds;
  * "no commit is made in a target that ignores its run directory" sits beside
    the target that tracks it, where the record commit is made;
  * "no push and no remote read is spawned without a remote" sits beside the
    same recorder over a run with one, which records both;
  * "a run whose remotes git could not list says nothing of the branch being
    only in this clone and withholds ready_to_merge" sits beside the same run
    with git answering that there is no remote, which says it and sends the
    status; and "the branch section written for such a run does not say the
    branch is only in this clone" sits beside the section written with no
    listing problem, which does;
  * "the account offers no command" for a diverged remote, and "the refusal
    offers none" for a remote that diverged or moved on past the tip, sit
    beside the account and the refusal for a remote that is merely behind,
    which offer one;
  * "the account claims nothing about what the remote holds" when it could not
    read the remote sits beside an account that read it and says what it holds;
  * "nothing the run says of a push it could not confirm says the branch did
    not reach the remote" — its account, its withheld-status line and its
    record commit's subject — sits beside the account of a push the remote
    refused, the withheld line of a push that moved nothing and the record
    commit of that push, each of which says it;
  * "ready_to_merge is not asked for" sits beside the landed run, where it is;
  * "a push is not described as a fetch" sits beside the same wording asked of
    a fetch, which names the fetch;
  * "a child of the killed push did not outlive it" sits beside the same child
    started by a push that is not killed, which writes its marker;
  * "a refusal attempts no push" sits beside the read the same recorder sees
    that refusal make;
  * "a refusal does not say the remote is not known to hold the work", after a
    push that landed and after the remote moved on past the tip, sits beside
    the refusal after a push that did not land, where the same reading finds
    that answer;
  * "a refusal in a remoteless target says nothing new" sits beside the same
    refusal in a target with a remote, which says more;
  * "the push writes no upstream" sits beside a push asked to write one, which
    the same reading of the configuration reports;
  * "no reader recognises the record commit" sits beside each reader
    recognising its own kind of commit;
  * "a report says nothing of how the board hears" for a target configuring
    no item job, and for a remote lacking the finished work, sits beside the
    same report on the same target once its tracker block names an adapter,
    which says it (story-307).

Nothing here reaches a network or invokes a model.
"""
from __future__ import annotations

import contextlib
import inspect
import io
import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import agent_runner
import command_words
import conftest
import filed_query
import harness_config
import launching
import item_update
import machine_load
import outbox_sweep
import story_coordinator
import story_inspection
from agent_runner import AgentResult, CapacityStop

from test_an_inspection_records_what_it_cost import (  # noqa: F401 - shared
    CHANGED_SOURCE,                                   # idioms and fixtures
    ROOMY_CAP,
    STORY_ID,
    WRITING,
    Inspector,
    Runner,
    build_target,
    harness,
    inspection_entries,
    messages,
    no_model,
    run,
    run_dir_of,
    state_of,
)
from test_a_moved_tracker_command_is_named import (
    ITEM_HELD,
    ITEM_NOW,
    STORY_FROM_A_BRIEF,
    Stages,
    command,
)
from test_a_moved_tracker_command_is_named import held as held_command
from test_branch_base import (
    STALL_BOUND_SECONDS,
    add_remote,
    answers_at_once,
    fails_saying,
    git_that,
    never_answers,
    on_path,
)
from conftest import (  # the shared kill bounds and helpers, from their one home
    CHILD_SLEEP_SECONDS,
    LONGER_THAN_ANY_BOUND,
    PATIENCE_SECONDS,
    SPAWN_BOUND_SECONDS,
    alive,
    spawned_child_pid,
    the_kill_landed_before_the_child_could_write,
    wait_until,
)
from test_filed_query import waited_for
from test_plan_commit import remote_refs

#: The kind events.log entries take when nothing names another, read off the
#: one writer of the history rather than spelled here: the criterion asks for
#: the account as that kind, and a kind that routes to no cross-run log is
#: exactly what this default is.
NOTE_KIND = inspect.signature(
    story_coordinator.append_event).parameters["kind"].default

#: The heading of the completion report's section about the branch, read off
#: the function that composes the section rather than spelled here.
BRANCH_HEADING = story_coordinator.branch_section("", "").splitlines()[0]

#: How the harness's record commits lead their subjects, read off the
#: post-story inspection's own record subject: the first two words of it are
#: the convention the push's record commit is required to follow.
RECORD_CONVENTION = " ".join(story_inspection.COMMIT_SUBJECT.split()[:2])

#: What the criterion requires the report and the terminal to say about a
#: branch with no remote. The criterion's own words, so it is the one fragment
#: of wording this module holds the run to.
ONLY_HERE = "only in this clone"

#: What the stand-in remote says when it refuses a push or a read, and what the
#: platform says when it will not start one. Written here and nowhere in the
#: harness, so an account carrying one carries the words of what failed.
PUSH_DECLINED = "fatal-the-remote-declined-this-push"
READ_DECLINED = "fatal-the-remote-would-not-be-read"
SPAWN_REFUSED = "no-such-executable-to-push-with"

#: What the coordinator's push raises with where it raises before spawning
#: anything. Written here and nowhere in the harness, so an account carrying
#: it carries the words of what raised.
PUSH_RAISED = "this-clone-could-not-be-read-before-the-push"

#: The subcommands the coordinator sends a remote after a completed run, as git
#: spells them: a push, and the read of the remote's tip back.
PUSH = "push"
READ_BACK = "ls-remote"


# ==========================================================================
# The targets: the inspection module's target, standing on the story branch,
# with a bare remote that already holds the branch carrying the plan alone —
# which is what planning's reservation leaves on every remote
# ==========================================================================


def git_out(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, check=True).stdout.strip()


def committed_bytes(root: Path, revision: str, path: Path) -> bytes | None:
    """`path` exactly as `revision` holds it, or None where it holds no such file.

    Read as bytes and never stripped, unlike `git_out`, because what is
    compared with it is a file as the run left it: a stripped read drops the
    file's final newline and reports a difference the run never made.
    """
    shown = subprocess.run(
        ["git", "-C", str(root), "show",
         f"{revision}:{path.relative_to(root).as_posix()}"],
        capture_output=True)
    return shown.stdout if shown.returncode == 0 else None


@dataclass
class Target:
    """A target a run executes in, and the remote that answers for it.

    `planned` is the commit the remote's branch held before the run — the
    plan, as planning's reservation left it — so "where it was" is a value a
    test holds rather than one it infers.
    """

    root: Path
    branch: str
    remote: str = ""
    bare: Path | None = None
    planned: str = ""

    def tip(self) -> str:
        return git_out(self.root, "rev-parse", f"refs/heads/{self.branch}")

    def remote_tip(self) -> str:
        """Where the bare remote's branch points, asked of the bare remote."""
        assert self.bare is not None, "this target has no remote to ask"
        return remote_refs(self.bare).get(f"refs/heads/{self.branch}", "")

    @property
    def run_dir(self) -> Path:
        return run_dir_of(self.root)

    def completion(self) -> str:
        """This story's completion commit on the branch, as `%h %s`."""
        found = story_coordinator.completion_commits(
            self.root, self.branch, STORY_ID)
        assert len(found) == 1, found
        return found[0]


@dataclass
class ItemCommand:
    """An item-update command recording every status it was asked to send,
    and where the remote's branch pointed at that moment.

    It lives outside the target, so nothing it writes is work the run has to
    account for, and it reads the remote with git directly: what it records is
    the remote's state when the tracker was told, not what the run said.
    """

    path: Path
    journal: Path

    def install(self, target: Target) -> None:
        tip = (f'tip=$(git --git-dir="{launching.posix_path(target.bare)}" rev-parse --verify '
               f'--quiet "refs/heads/{target.branch}")\n'
               if target.bare is not None else 'tip=""\n')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            "#!/bin/sh\n"
            "question=$(cat)\n"
            + tip +
            f'printf "%s\\t%s\\n" "$tip" "$question" >> "{launching.posix_path(self.journal)}"\n'
            "exit 0\n",
            encoding="utf-8")
        self.path.chmod(0o755)

    def sent(self) -> list[tuple[str, str]]:
        """Each status the command was asked to send, with the remote tip then."""
        if not self.journal.is_file():
            return []
        said = []
        for line in self.journal.read_text(encoding="utf-8").splitlines():
            tip, question = line.split("\t", 1)
            said.append((json.loads(question).get("status"), tip))
        return said

    def statuses(self) -> list[str]:
        return [status for status, _tip in self.sent()]


def an_item_command(tmp_path: Path, name: str) -> ItemCommand:
    where = tmp_path / f"{name}-tracker"
    return ItemCommand(where / "say-where-the-work-got-to.sh",
                       where / "asked.txt")


def a_target(tmp_path: Path, name: str, *, remote: str = "origin",
             tracks_run_dir: bool = False, inspected: bool = False,
             item: ItemCommand | None = None, held_item: str | None = None,
             tracks_upstream: bool = True,
             configured: dict | None = None) -> Target:
    """A target a run can complete in, with a remote holding the plan.

    `remote` names the bare remote the branch is pushed to before the run, or
    is empty for a target with none. `tracks_run_dir` drops the line that
    ignores the run directory, so the run's records are tracked files.
    `inspected` turns the post-story inspection on, whose record commit is the
    last commit a completed run makes before its push. `item` configures an
    item-update command outside the target and `held_item` one inside it at
    that path; either gives the story a brief key, so the run asks the tracker
    for a status at all. `tracks_upstream` False removes the tracking
    configuration the remote's first push wrote, so the remote answers for the
    branch as the repository's only remote rather than as its upstream.
    `configured` is further configuration the target carries as its own, for a
    module whose subject is something a completed run does after its push.
    """
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    keys: dict = dict(configured or {})
    if inspected:
        keys[story_inspection.MAX_FILES_KEY] = ROOMY_CAP
    if item is not None:
        # Named by its shell, which is what its first line asks for on macOS
        # and Linux and what Windows, which reads no first line, needs.
        keys[item_update.COMMAND_KEY] = conftest.fake_command(item.path)
    if held_item is not None:
        journal = tmp_path / f"{name}-launched.txt"
        command(root, ITEM_HELD, journal, "exit 0\n")
        command(root, ITEM_NOW, journal, "exit 0\n")
        keys[item_update.COMMAND_KEY] = held_command(held_item)
    build_target(root, **keys)
    config = harness_config.load_config(root)
    if item is not None or held_item is not None:
        (root / config["stories_dir"] / f"{STORY_ID}.yaml").write_text(
            STORY_FROM_A_BRIEF, encoding="utf-8")
    if tracks_run_dir:
        ignore = root / ".gitignore"
        lines = ignore.read_text(encoding="utf-8").splitlines()
        runs = f"{config['runs_dir']}/"
        assert runs in lines, lines
        ignore.write_text("".join(f"{line}\n" for line in lines
                                  if line != runs), encoding="utf-8")
    conftest.commit_setup(root, "the plan this story's run starts from")

    branch = story_coordinator.story_branch(config, STORY_ID)
    bare = None
    if remote:
        bare = add_remote(tmp_path, root, branch=branch, name=remote,
                          set_head=False)
        if not tracks_upstream:
            git_out(root, "config", "--unset", f"branch.{branch}.remote")
            git_out(root, "config", "--unset", f"branch.{branch}.merge")
    target = Target(root, branch, remote, bare, git_out(root, "rev-parse", "HEAD"))
    if bare is not None:
        assert target.remote_tip() == target.planned
    if item is not None:
        item.install(target)
    return target


class Stopping(Runner):
    """The inspection module's runner, whose writing stage leaves part of its
    work in the tree and then fails — a capacity stop where `capacity` is
    given, which pauses the run, and an agent process failure otherwise, which
    escalates it once the stage's budget for trying again is spent.

    The work it leaves is what gives an escalated or paused run something to
    commit, so a remote left where it was is a remote the run declined to
    move rather than one it had nothing to move to.
    """

    def __init__(self, target_root: Path, *, capacity=None):
        super().__init__(target_root)
        self.capacity = capacity

    def __call__(self, prompt, *, stage, cwd=None, **rest):
        if stage != WRITING:
            return super().__call__(prompt, stage=stage, cwd=cwd, **rest)
        self.calls.append(stage)
        (Path(cwd) / CHANGED_SOURCE).write_text(
            "def a():\n    return 'half done'\n", encoding="utf-8")
        return AgentResult(ok=False, result_text=f"{stage} stopped",
                           capacity=self.capacity)


# ==========================================================================
# Watching a run's push, and reading what the run left
# ==========================================================================


def history(target: Target) -> list[dict]:
    path = target.run_dir / "execution-history.json"
    return json.loads(path.read_text(encoding="utf-8"))


def tree_bytes(root: Path) -> dict[str, bytes]:
    """Every file under `root` but git's own, ignored files included."""
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob("*"))
            if path.is_file() and ".git" not in path.relative_to(root).parts}


@dataclass
class Watch:
    """What stood at the moment a run pushed, and what the push answered.

    Taken by wrapping the coordinator's push without changing it: the wrapper
    reads the run directory and the branch immediately before the push, lets
    the push happen, and snapshots every file in the run root immediately
    after. What a run wrote *after* its push is then what it left beyond those
    readings, which needs no wording of the run's to find.
    """

    history_before: int = -1
    events_before: int = -1
    tip_before: str = ""
    files_after: dict = field(default_factory=dict)
    push: object = None

    @property
    def pushed(self) -> bool:
        return self.history_before >= 0


def watching_the_push(patch, target: Target) -> Watch:
    watch = Watch()
    real = story_coordinator.push_story_branch

    def pushing(target_root, branch):
        watch.history_before = len(history(target))
        watch.events_before = len(messages(target.root))
        watch.tip_before = target.tip()
        watch.push = real(target_root, branch)
        watch.files_after = tree_bytes(target.root)
        return watch.push

    patch.setattr(story_coordinator, "push_story_branch", pushing)
    return watch


def written_after_the_push(target: Target, watch: Watch) -> list[dict]:
    assert watch.pushed, "the run never reached its push"
    return history(target)[watch.history_before:]


def the_account(target: Target, watch: Watch) -> str:
    """The one account a push that did not land left in the run's history.

    Required to be the only thing written after the push and to be a note;
    events.log is required to carry the same text as its only line since.
    """
    after = written_after_the_push(target, watch)
    assert [entry["event"] for entry in after] == [NOTE_KIND], after
    account = after[0]["message"]
    assert messages(target.root)[watch.events_before:] == [account]
    return account


def given_command(account: str) -> str:
    """The push command an account gives, cut out of the account itself.

    The last `git push` in it, up to where it says where to run it from: an
    account may also quote git's own words about a push before the command it
    offers.
    """
    start = account.rindex("git push ")
    end = account.index(" from ", start)
    return account[start:end]


def says_not_reached(text: str, target: Target) -> bool:
    """Whether `text` says `target`'s branch did not reach its remote, in the
    words the coordinator says it in, read off the coordinator rather than
    spelled here."""
    return story_coordinator.PUSH_NOT_REACHED.format(
        branch=target.branch, remote=target.remote) in text


def withheld_lines(err: str) -> list[str]:
    """The terminal lines saying the ready_to_merge status was withheld."""
    return [line for line in err.splitlines()
            if item_update.READY_TO_MERGE in line and "withheld" in line]


def sections(report: str) -> list[tuple[str, str]]:
    """The report's `## ` sections in order, as (heading, body)."""
    found = []
    for part in report.split("\n## ")[1:]:
        heading, _, body = part.partition("\n")
        found.append((f"## {heading}", body))
    return found


def report_of(target: Target) -> str:
    return (target.run_dir / "completion-report.md").read_text(encoding="utf-8")


def branch_body(report: str) -> str:
    bodies = [body for heading, body in sections(report)
              if heading == BRANCH_HEADING]
    assert len(bodies) == 1, report
    return bodies[0].strip()


def as_written(target: Target) -> str:
    """The branch section's body as a run writes it before its completion
    commit, for `target`'s remote and branch: read off the coordinator's
    composer of the section rather than spelled here. Where a remote resolves
    it says that, left as written, the remote holds the branch's tip."""
    return branch_body(
        "\n" + story_coordinator.branch_section(target.remote, target.branch))


class Spawned(list):
    """An argument list a process was started with, carrying the environment
    it was given, which is where a remote git command's prompt setting has
    been since story-279."""

    def __init__(self, words, env):
        super().__init__(words)
        self.env = env


def prompting_disabled(environment) -> bool:
    """Whether a spawn's environment turns git's terminal prompting off."""
    return all((environment or {}).get(key) == value
               for key, value in launching.NO_TERMINAL_PROMPT.items())


def spawned_commands(patch) -> list[list[str]]:
    """Every argument list a process was started with while `patch` holds."""
    seen: list[list[str]] = []
    real = subprocess.Popen

    class Recording(real):
        def __init__(self, argv, *rest, **kwargs):
            if isinstance(argv, (list, tuple)):
                seen.append(Spawned([str(word) for word in argv],
                                    kwargs.get("env")))
            super().__init__(argv, *rest, **kwargs)

    patch.setattr(story_coordinator.subprocess, "Popen", Recording)
    return seen


def remote_commands(seen: list[list[str]], act: str) -> list[list[str]]:
    return [argv for argv in seen if act in argv]


def a_stand_in_push(patch, tmp_path: Path, name: str) -> None:
    """A push that exits zero and moves nothing, for as long as `patch` holds.

    Every other git command is the real one, so the read-back that follows
    asks the real remote where its branch points.
    """
    on_path(patch, git_that(tmp_path / f"{name}-push-moves-nothing",
                            answers_at_once(), act=PUSH))


def a_push_that_raises(patch) -> None:
    """The coordinator's own push raising before it spawns anything, for as
    long as `patch` holds.

    What raises is the bounded spawn the push goes through, and only for the
    push, so `push_story_branch` is entered — `watching_the_push` sees it —
    and raises from inside, as its own reads of this clone can. Every other
    remote command and every read of this clone is the real one, so the
    commits the remote is not known to hold are read as a run reads them.
    """
    real = story_coordinator._bounded_remote

    def raising(argv, *, act, bound):
        if act == PUSH:
            raise OSError(PUSH_RAISED)
        return real(argv, act=act, bound=bound)

    patch.setattr(story_coordinator, "_bounded_remote", raising)


@dataclass
class Ran:
    target: Target
    code: int
    err: str
    watch: Watch
    item: ItemCommand | None = None
    inspector: Inspector | None = None

    @property
    def account(self) -> str:
        return the_account(self.target, self.watch)


def a_completed_run(target: Target, harness: Path, monkeypatch, capsys, *,
                    item: ItemCommand | None = None, runner=None,
                    during=None) -> Ran:
    """One run of `target`, with its push watched and its stderr captured.

    `during` is given the patch context the run happens in, so a stand-in can
    be put in front of the run and taken away the moment it ends.
    """
    capsys.readouterr()
    with monkeypatch.context() as patch:
        watch = watching_the_push(patch, target)
        if during is not None:
            during(patch)
        code = run(target.root, harness, runner or Runner(target.root))
    return Ran(target, code, capsys.readouterr().err, watch, item)


# ==========================================================================
# A completed run leaves the remote holding everything it committed
# ==========================================================================


def test_a_completed_run_leaves_the_remote_holding_every_commit_it_made(
        tmp_path, harness, monkeypatch, capsys):
    """The story in one test, read off the bare remote.

    The target inspects what the story changed, so the last commit the run
    makes is the inspection's record commit, after the completion commit: the
    remote is required to hold that tip, and so both commits, and nothing is
    committed after the push.
    """
    target = a_target(tmp_path, "pushed", inspected=True)
    inspector = Inspector(target.root, harness_config.load_config(target.root))
    monkeypatch.setattr(agent_runner, "run_agent", inspector)

    ran = a_completed_run(target, harness, monkeypatch, capsys)

    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert inspector.invocations, "the inspection never ran"
    assert target.tip() != target.planned
    assert target.remote_tip() == target.tip()
    assert ran.watch.tip_before == target.tip(), \
        "something was committed after the push"

    # Both commits are on the remote, recognised there by what they say: the
    # record commit is its tip, and the harness's own reader finds the
    # completion commit on it. Compared by subject, because an abbreviated
    # sha is abbreviated against the repository it was read from.
    assert git_out(target.bare, "log", "-1", "--format=%s",
                   f"refs/heads/{target.branch}") \
        == story_inspection.COMMIT_SUBJECT.format(story_id=STORY_ID)
    on_the_remote = story_coordinator.completion_commits(
        target.bare, f"refs/heads/{target.branch}", STORY_ID)
    assert [line.split(" ", 1)[1] for line in on_the_remote] \
        == [target.completion().split(" ", 1)[1]]
    assert written_after_the_push(target, ran.watch) == []


def test_without_the_push_the_remote_stays_on_the_plan(
        tmp_path, harness, monkeypatch, capsys):
    """The control for the test above: the same target and the same run with
    the push taken out — answered as a branch no remote answers for — and the
    remote is still on the plan, which is not the local tip. So the remote
    holding the tip above is the push's doing."""
    target = a_target(tmp_path, "unpushed", inspected=True)
    monkeypatch.setattr(agent_runner, "run_agent", Inspector(
        target.root, harness_config.load_config(target.root)))

    def no_push(patch):
        patch.setattr(story_coordinator, "push_story_branch",
                      lambda _root, branch: story_coordinator.BranchPush(
                          branch=branch))

    ran = a_completed_run(target, harness, monkeypatch, capsys, during=no_push)

    assert ran.code == 0
    assert target.remote_tip() == target.planned
    assert target.remote_tip() != target.tip()


def test_a_clone_whose_only_remote_is_not_origin_pushes_to_that_remote(
        tmp_path, harness, monkeypatch, capsys):
    """The remote is the one `git_remote.resolve` answers, and in a clone whose
    only remote is called something else that is the remote pushed to. The
    tracking configuration is removed, so the answer comes from the clone
    having one remote rather than from the branch naming it."""
    target = a_target(tmp_path, "upstream-only", remote="upstream",
                      tracks_upstream=False)
    assert git_out(target.root, "remote") == "upstream"

    ran = a_completed_run(target, harness, monkeypatch, capsys)

    assert ran.code == 0
    assert ran.watch.push.remote == "upstream"
    assert target.remote_tip() == target.tip() != target.planned


def test_nothing_is_written_after_a_push_that_landed(
        tmp_path, harness, monkeypatch, capsys):
    """Every file in the run root, ignored files included, is what it was the
    moment the push returned, so the tip the remote holds is the tip the run
    leaves.

    The control is the push that did not land beside it, after which the same
    snapshot differs: the run wrote its account after that push, so the
    equality above is a run that wrote nothing rather than a snapshot taken
    too late to see anything.
    """
    landed = a_completed_run(a_target(tmp_path, "landed"), harness,
                             monkeypatch, capsys)
    assert landed.watch.push.landed is True
    assert tree_bytes(landed.target.root) == landed.watch.files_after

    did_not = a_completed_run(
        a_target(tmp_path, "did-not-land"), harness, monkeypatch, capsys,
        during=lambda patch: a_stand_in_push(patch, tmp_path, "did-not-land"))
    assert did_not.watch.push.landed is False
    assert tree_bytes(did_not.target.root) != did_not.watch.files_after


# ==========================================================================
# A push counts as landed only when the remote reads back at the tip
# ==========================================================================


@pytest.fixture
def not_landed(tmp_path, harness, monkeypatch, capsys) -> Ran:
    """A completed run whose push exited zero and moved nothing.

    The target ignores its run directory and configures an item-update
    command, so one run serves the account, the withheld status and the
    re-run refusals. The stand-in is in front of this run only: anything a
    test does afterwards meets the real git.
    """
    item = an_item_command(tmp_path, "not-landed")
    target = a_target(tmp_path, "not-landed", item=item)
    return a_completed_run(
        target, harness, monkeypatch, capsys, item=item,
        during=lambda patch: a_stand_in_push(patch, tmp_path, "not-landed"))


def test_a_push_that_exits_zero_without_moving_the_remote_is_not_landed(
        not_landed):
    """An exit status of zero is not the whole answer: the remote is read
    back, it is not at the tip, and the run says the push did not land —
    while completing, with exit status zero, exactly as a run whose push
    landed completes."""
    target = not_landed.target

    assert not_landed.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert target.remote_tip() == target.planned
    assert not_landed.watch.push.landed is False

    account = not_landed.account
    assert "\n" not in account
    # It names the commit the remote does not hold — the completion — and says
    # what the remote does hold, which it could read.
    assert target.completion() in account
    assert f"{target.remote} holds" in account
    assert target.planned[:12] in account


def test_the_account_is_one_text_in_three_places(not_landed):
    """Printed, appended as a note, and written into the report's branch
    section: the same text in each, so a reader who meets it in one place has
    read all three."""
    account = not_landed.account

    assert account in not_landed.err.splitlines()
    assert branch_body(report_of(not_landed.target)) == account


def test_running_the_command_the_account_gives_sends_the_branch(not_landed):
    """The command is taken out of the account and run, from the run root,
    with the real git: afterwards the remote's branch is the local tip. It
    is also required to be a push that cannot overwrite anything."""
    target = not_landed.target
    given = given_command(not_landed.account)
    # Joined with spaces from a remote's and a branch's names, which no system
    # quotes, so the running system's split reads back the words it was given.
    argv = command_words.split(given)

    assert "+" not in "".join(argv[2:])
    assert not {"-f", "--force", "--force-with-lease"} & set(argv)
    subprocess.run(argv, cwd=conftest.run_root_for(target.root, STORY_ID),
                   check=True, capture_output=True)

    assert target.remote_tip() == target.tip()


def test_a_push_that_did_not_land_withholds_ready_to_merge_and_says_why(
        not_landed):
    """The status that would invite the merge is not asked for, and the
    terminal says it was withheld and names the branch that did not reach its
    remote.

    The command was reached at the run's start, so the absence of the second
    status is the completion withholding it rather than a command nothing ever
    called; and the landed run in the next test is asked for it.

    The remote was read back and is not at the tip, so the withheld line says
    the branch did not reach its remote. That is also the control for the
    unconfirmed push's withheld line in
    `test_a_read_back_that_never_answers_is_killed_and_claims_nothing`, where
    the same reading is required to find nothing.
    """
    item = not_landed.item
    target = not_landed.target

    assert item_update.IN_PROGRESS in item.statuses()
    assert item_update.READY_TO_MERGE not in item.statuses()
    withheld = withheld_lines(not_landed.err)
    assert len(withheld) == 1, not_landed.err
    assert target.branch in withheld[0]
    assert says_not_reached(withheld[0], target)
    # Since story-307 the line also says how the board hears once the branch
    # is on the remote, in the one sentence the coordinator composes for
    # every line withholding ready_to_merge.
    hears = story_coordinator.board_hears_through_reconcile(
        harness_config.load_config(target.root), target.branch)
    assert hears in withheld[0], (hears, withheld[0])


def test_the_tracker_hears_ready_to_merge_only_once_the_remote_holds_the_tip(
        tmp_path, harness, monkeypatch, capsys):
    """When the item command runs, the remote's branch is already at the local
    tip — the command reads the remote itself — and that tip is the last
    commit the run made, so the push came after every commit and before the
    tracker was told."""
    item = an_item_command(tmp_path, "landed")
    target = a_target(tmp_path, "landed", item=item)

    ran = a_completed_run(target, harness, monkeypatch, capsys, item=item)

    assert ran.code == 0
    assert ran.watch.push.landed is True
    told = [(status, tip) for status, tip in item.sent()
            if status == item_update.READY_TO_MERGE]
    assert told == [(item_update.READY_TO_MERGE, target.tip())]
    assert item.statuses()[-1] == item_update.READY_TO_MERGE
    assert ran.watch.tip_before == target.tip() == target.remote_tip()


# ==========================================================================
# What prevented the push, in the words of whatever prevented it
# ==========================================================================


def test_a_push_the_remote_refused_is_reported_in_its_own_words(
        tmp_path, harness, monkeypatch, capsys):
    """git's own words reach the account, which is printed, noted and written
    into the report identically, and the run is still a completed run.

    git refused the push, so the account opens by saying the branch did not
    reach the remote. That is the control for the unconfirmed push's account
    in `test_a_read_back_that_never_answers_is_killed_and_claims_nothing`,
    where the same reading, over the account and over the whole terminal, is
    required to find nothing."""
    target = a_target(tmp_path, "refused")

    ran = a_completed_run(
        target, harness, monkeypatch, capsys,
        during=lambda patch: on_path(patch, git_that(
            tmp_path / "refusing-push", fails_saying(PUSH_DECLINED),
            act=PUSH)))

    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert target.remote_tip() == target.planned
    account = ran.account
    assert PUSH_DECLINED in account
    assert target.completion() in account
    assert account in ran.err.splitlines()
    assert branch_body(report_of(target)) == account
    assert account.startswith(story_coordinator.PUSH_NOT_REACHED.format(
        branch=target.branch, remote=target.remote))
    assert says_not_reached(account, target)
    assert says_not_reached(ran.err, target)


def test_a_push_the_platform_would_not_start_is_reported_with_its_refusal(
        tmp_path, harness, monkeypatch, capsys):
    """A platform that refuses to start the push is a push that did not land,
    and the account carries what the platform said."""
    target = a_target(tmp_path, "unstartable")

    def refuse_the_push(patch):
        # Refused before anything is constructed, the way
        # `tests/test_branch_base.py` refuses a fetch, so every other process
        # the run starts is started by the real class.
        real = subprocess.Popen

        def refusing(argv, *rest, **kwargs):
            words = list(argv) if isinstance(argv, (list, tuple)) else []
            if prompting_disabled(kwargs.get("env")) and PUSH in words:
                raise OSError(SPAWN_REFUSED)
            return real(argv, *rest, **kwargs)

        patch.setattr(story_coordinator.subprocess, "Popen", refusing)

    ran = a_completed_run(target, harness, monkeypatch, capsys,
                          during=refuse_the_push)

    assert ran.code == 0
    assert target.remote_tip() == target.planned
    assert SPAWN_REFUSED in ran.account


def test_a_push_that_never_answers_is_killed_at_its_bound_and_reported(
        tmp_path, harness, monkeypatch, capsys):
    """A remote that never answers a push: the push is killed at the bound it
    was given, the run completes, and the account names that bound.

    Decided without a clock. The stand-in sits far longer than the bound, and
    the outcome carries `timed_out` only from the branch that killed it, so the
    two together are the kill; a push that had been waited out would have
    exited zero and been reported as one that moved nothing.

    The account is also required not to call the push a fetch. The control is
    the same wording asked of a fetch killed at the same bound, which names
    the fetch — so the absence is the act being named rather than a wording
    that names no act at all.
    """
    target = a_target(tmp_path, "stalled-push")

    def stall(patch):
        on_path(patch, git_that(tmp_path / "stalling-push", never_answers(),
                                act=PUSH))
        patch.setattr(story_coordinator, "PUSH_TIMEOUT_SECONDS",
                      STALL_BOUND_SECONDS)

    ran = a_completed_run(target, harness, monkeypatch, capsys, during=stall)

    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert target.remote_tip() == target.planned
    assert ran.watch.push.pushed.timed_out is True
    assert ran.watch.push.pushed.bound == STALL_BOUND_SECONDS
    account = ran.account
    assert str(STALL_BOUND_SECONDS) in account
    assert "fetch" not in account.lower()

    fetch_wording = story_coordinator._remote_detail(
        story_coordinator._RemoteOutcome(
            timed_out=True, act="fetch", bound=STALL_BOUND_SECONDS))
    assert "fetch" in fetch_wording
    assert str(STALL_BOUND_SECONDS) in fetch_wording


def test_a_read_back_that_never_answers_is_killed_and_claims_nothing(
        tmp_path, harness, monkeypatch, capsys):
    """The push itself lands, and the read of the remote's tip never answers.

    The read is killed at its bound, and the run counts the push as not landed
    because nothing confirmed it: the account says the push could not be
    confirmed and the remote could not be read, names the bound, names the
    commits not known to be there and gives the command, and the status is
    still withheld. The target tracks its run directory and configures an
    item-update command, so the one run says all three things a run says of
    such a push — its account, the line withholding ready_to_merge, and the
    subject of the commit recording what it wrote after the push — and none of
    them says what the remote holds or that the branch did not reach it:

      * the account does not say what the remote holds in the words the
        stand-in run's account says it in, the control being
        `test_the_could_not_read_wording_is_absent_where_the_remote_was_read`;
      * neither the account nor anything else on the terminal says the branch
        did not reach the remote in the coordinator's words for it, which the
        refused push's account opens with in
        `test_a_push_the_remote_refused_is_reported_in_its_own_words`;
      * the withheld line does not say it either, as the stand-in run's
        withheld line does in
        `test_a_push_that_did_not_land_withholds_ready_to_merge_and_says_why`;
      * the record commit leads with the harness's record convention, is
        recognised by no completion, escalation or pause reader, and its
        subject is not that of a push that did not reach the remote, which is
        the stand-in run's subject in
        `test_a_push_that_did_not_land_is_recorded_in_a_commit_no_reader_mistakes`
        — where each reader is also shown recognising its own kind.

    Where the remote's branch points is read from the bare remote with git.
    """
    item = an_item_command(tmp_path, "stalled-read")
    target = a_target(tmp_path, "stalled-read", tracks_run_dir=True, item=item)

    def stall(patch):
        on_path(patch, git_that(tmp_path / "stalling-read", never_answers(),
                                act=READ_BACK))
        patch.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                      STALL_BOUND_SECONDS)

    ran = a_completed_run(target, harness, monkeypatch, capsys, item=item,
                          during=stall)

    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    # The real push did land, which nothing the run could read confirmed: the
    # remote holds the tip the push was made from.
    assert target.remote_tip() == ran.watch.tip_before
    assert ran.watch.push.landed is False
    assert ran.watch.push.standing.read_problem != ""

    account = ran.account
    assert READ_BACK in account
    assert str(STALL_BOUND_SECONDS) in account
    assert target.completion() in account
    assert given_command(account).split()[:2] == ["git", PUSH]
    assert account.startswith(story_coordinator.PUSH_UNCONFIRMED.format(
        branch=target.branch, remote=target.remote))
    assert f"{target.remote} holds" not in account
    assert not says_not_reached(account, target)
    assert not says_not_reached(ran.err, target)

    assert item_update.IN_PROGRESS in item.statuses()
    assert item_update.READY_TO_MERGE not in item.statuses()
    withheld = withheld_lines(ran.err)
    assert len(withheld) == 1, ran.err
    assert target.branch in withheld[0]
    assert not says_not_reached(withheld[0], target)

    head = target.tip()
    subject = git_out(target.root, "log", "-1", "--format=%s", head)
    assert git_out(target.root, "rev-parse", f"{head}^") == ran.watch.tip_before
    assert subject.startswith(RECORD_CONVENTION), subject
    assert subject != story_coordinator.PUSH_RECORD_SUBJECT.format(
        story_id=STORY_ID, remote=target.remote)
    assert subject == story_coordinator.PUSH_UNCONFIRMED_RECORD_SUBJECT.format(
        story_id=STORY_ID, remote=target.remote)
    assert story_coordinator.escalated_story(subject) is None
    assert story_coordinator.paused_story(subject) is None
    # `Target.completion` requires exactly one completion commit on the
    # branch, so a record commit read as a completion would fail it.
    assert target.completion().split()[0] \
        != git_out(target.root, "rev-parse", "--short", head)
    assert account in git_out(target.root, "log", "-1", "--format=%b", head)
    assert head[:12] in ran.err
    assert git_out(target.root, "status", "--porcelain") == ""


def test_the_could_not_read_wording_is_absent_where_the_remote_was_read(
        not_landed):
    """The control for the claim-nothing absence above, on the run that could
    read its remote: the same fragment is there."""
    assert f"{not_landed.target.remote} holds" in not_landed.account
    assert not_landed.watch.push.standing.read_problem == ""


def test_a_read_back_the_remote_refused_names_its_words_and_the_commits(
        tmp_path, harness, monkeypatch, capsys):
    """A read that answers with an error rather than nothing: its words reach
    the account beside the commits not known to be on the remote."""
    target = a_target(tmp_path, "refused-read")

    ran = a_completed_run(
        target, harness, monkeypatch, capsys,
        during=lambda patch: on_path(patch, git_that(
            tmp_path / "refusing-read", fails_saying(READ_DECLINED),
            act=READ_BACK)))

    assert ran.code == 0
    account = ran.account
    assert READ_DECLINED in account
    assert target.completion() in account
    assert f"{target.remote} holds" not in account


# ==========================================================================
# A remote whose branch holds commits this one lacks
# ==========================================================================


@pytest.fixture
def diverged(tmp_path, harness, monkeypatch, capsys) -> Ran:
    """A completed run whose remote's branch somebody else moved on first.

    Another clone of the same remote commits on the story branch and pushes,
    so the remote holds a commit this clone has never seen.
    """
    target = a_target(tmp_path, "diverged")
    other = tmp_path / "somebody-elses-clone"
    subprocess.run(["git", "clone", "-q", str(target.bare), str(other)],
                   cwd=tmp_path, check=True, capture_output=True)
    git_out(other, "config", "user.email", "someone@example.com")
    git_out(other, "config", "user.name", "Someone Else")
    git_out(other, "commit", "-q", "--allow-empty", "-m",
            "somebody else's commit on the story branch")
    git_out(other, "push", "-q", "origin", f"HEAD:refs/heads/{target.branch}")
    foreign = git_out(other, "rev-parse", "HEAD")
    assert target.remote_tip() == foreign != target.planned

    ran = a_completed_run(target, harness, monkeypatch, capsys)
    ran.foreign = foreign
    return ran


def test_a_remote_that_diverged_keeps_its_commits_and_is_offered_no_command(
        diverged):
    """Nothing is forced: the other clone's commit is still the remote's tip
    after the run. The account says the remote's branch diverged, and neither
    it nor anything else the run printed offers a command — the only push that
    would make the remote hold this tip discards that commit."""
    target = diverged.target

    assert diverged.code == 0
    assert target.remote_tip() == diverged.foreign
    account = diverged.account
    assert "diverged" in account
    command_for_this_branch = story_coordinator.push_command(
        target.remote, target.branch)
    assert command_for_this_branch not in account
    assert command_for_this_branch not in diverged.err
    assert "--force" not in account
    assert f"+refs/heads/{target.branch}" not in account
    assert f"+{target.branch}" not in account


def test_an_account_for_a_remote_that_did_not_diverge_offers_the_command(
        not_landed):
    """The control for the two absences above: the same reader, over the run
    whose remote did not diverge, finds the command in the account and on the
    terminal."""
    target = not_landed.target
    command_for_this_branch = story_coordinator.push_command(
        target.remote, target.branch)
    assert command_for_this_branch in not_landed.account
    assert command_for_this_branch in not_landed.err


# ==========================================================================
# No remote
# ==========================================================================


def test_without_a_remote_nothing_is_spawned_and_the_status_is_still_sent(
        tmp_path, harness, monkeypatch, capsys):
    """No push and no read is started, nothing is written about one, the
    report and the terminal say the branch exists only in this clone, and the
    tracker is told the story is ready to merge as it always was.

    The control is the same recorder over a target with a remote, which sees
    one push and one read — so the empty lists are a run that started none
    rather than a recorder that sees nothing.
    """
    item = an_item_command(tmp_path, "remoteless")
    target = a_target(tmp_path, "remoteless", remote="", item=item)

    with monkeypatch.context() as watching:
        seen = spawned_commands(watching)
        ran = a_completed_run(target, harness, monkeypatch, capsys, item=item)

    assert ran.code == 0
    assert ran.watch.push.remote == ""
    assert remote_commands(seen, PUSH) == []
    assert remote_commands(seen, READ_BACK) == []
    assert written_after_the_push(target, ran.watch) == []
    assert ONLY_HERE in branch_body(report_of(target))
    assert [line for line in ran.err.splitlines() if ONLY_HERE in line]
    assert item.statuses()[-1] == item_update.READY_TO_MERGE

    with_one = a_target(tmp_path, "with-a-remote")
    with monkeypatch.context() as watching:
        also_seen = spawned_commands(watching)
        a_completed_run(with_one, harness, monkeypatch, capsys)
    assert len(remote_commands(also_seen, PUSH)) == 1
    assert len(remote_commands(also_seen, READ_BACK)) == 1


# ==========================================================================
# Remotes git could not list
# ==========================================================================


#: What the stand-in git says when it refuses to list the remotes. Written
#: here and nowhere in the harness, so an account carrying it carries git's
#: own words.
LIST_DECLINED = "fatal-the-remotes-would-not-be-listed"

#: The subcommand that lists a repository's remotes, as git spells it.
LIST_REMOTES = "remote"


def remotes_git_cannot_list(patch, tmp_path: Path, name: str) -> None:
    """git refusing to list the remotes, for as long as `patch` holds.

    Every other git command is the real one. In a target with no remote, whose
    branch tracks nothing, the listing is the only way left for git to say
    which remote answers, so with it refused git has said neither that there
    is a remote nor that there is none.
    """
    on_path(patch, git_that(tmp_path / f"{name}-remotes-unlisted",
                            fails_saying(LIST_DECLINED), act=LIST_REMOTES))


def test_a_remote_list_git_could_not_read_is_a_push_that_did_not_land(
        tmp_path, harness, monkeypatch, capsys):
    """git could not list the remotes, which is not a repository with no
    remote. Nothing is pushed, and the push counts as not landed: its one
    account, opening by saying the branch was not pushed because no remote
    could be named for it and carrying what git said, is printed, noted and
    written into the report as any account of a push that did not land is,
    and the ready_to_merge status is withheld, saying why. The run still
    completes.

    The control is a target built alike whose git answers that it has no
    remote: its report and its terminal say the branch exists only in this
    clone, and the tracker hears ready_to_merge, so the absence of both above
    is the listing's doing rather than readers that find nothing.
    """
    item = an_item_command(tmp_path, "unlisted")
    target = a_target(tmp_path, "unlisted", remote="", item=item)

    ran = a_completed_run(
        target, harness, monkeypatch, capsys, item=item,
        during=lambda patch: remotes_git_cannot_list(patch, tmp_path, "unlisted"))

    push = ran.watch.push
    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert push.remote == ""
    assert LIST_DECLINED in push.list_problem
    assert push.landed is False
    assert push.may_announce is False

    opening = story_coordinator.push_opening(push)
    assert opening == story_coordinator.PUSH_REMOTES_UNLISTED.format(
        branch=target.branch)
    account = ran.account
    assert account == story_coordinator.push_account(push, target.root)
    assert account.startswith(opening)
    assert LIST_DECLINED in account
    assert account in ran.err.splitlines()
    assert branch_body(report_of(target)) == account
    assert ONLY_HERE not in account
    assert [line for line in ran.err.splitlines() if ONLY_HERE in line] == []

    assert item_update.IN_PROGRESS in item.statuses()
    assert item_update.READY_TO_MERGE not in item.statuses()
    withheld = withheld_lines(ran.err)
    assert len(withheld) == 1, ran.err
    assert opening in withheld[0]

    answered_item = an_item_command(tmp_path, "answered")
    answered = a_completed_run(
        a_target(tmp_path, "answered", remote="", item=answered_item), harness,
        monkeypatch, capsys, item=answered_item)
    assert answered.code == 0
    assert answered.watch.push.list_problem == ""
    assert answered.watch.push.may_announce is True
    assert ONLY_HERE in branch_body(report_of(answered.target))
    assert [line for line in answered.err.splitlines() if ONLY_HERE in line]
    assert answered_item.statuses()[-1] == item_update.READY_TO_MERGE
    assert withheld_lines(answered.err) == []


def test_the_branch_section_says_the_remotes_could_not_be_listed_rather_than_there_is_none():
    """The section the completion report carries before the push, for a branch
    no remote resolved for because git could not list the remotes: it carries
    what git said and does not say the branch exists only in this clone.

    The section for the same branch with no listing problem is the control,
    which does say it, so the absence is the listing's words replacing that
    sentence rather than a section that never says it. And an account of a
    push that did not land still replaces the body whatever the listing said.
    """
    branch = "a-branch-no-remote-answers-for"
    unlisted = branch_body(
        "\n" + story_coordinator.branch_section("", branch, list_problem=LIST_DECLINED))
    assert LIST_DECLINED in unlisted
    assert branch in unlisted
    assert ONLY_HERE not in unlisted

    remoteless = branch_body("\n" + story_coordinator.branch_section("", branch))
    assert ONLY_HERE in remoteless
    assert LIST_DECLINED not in remoteless

    account = "an account of a push that did not land"
    assert branch_body("\n" + story_coordinator.branch_section(
        "", branch, account, list_problem=LIST_DECLINED)) == account


# ==========================================================================
# Runs that stop push nothing
# ==========================================================================


def test_an_escalated_run_and_a_paused_run_leave_the_remote_where_it_was(
        tmp_path, harness, monkeypatch, capsys):
    """Each stops with work committed on its branch that the remote does not
    hold, and the remote is left on the plan. The completed run on the same
    fixture beside them is the control: its remote moves."""
    escalated = a_target(tmp_path, "escalated")
    ran = a_completed_run(escalated, harness, monkeypatch, capsys,
                          runner=Stopping(escalated.root))
    assert ran.code != 0
    assert state_of(escalated.root)["status"] == "escalated"
    assert not ran.watch.pushed
    assert escalated.tip() != escalated.planned
    assert escalated.remote_tip() == escalated.planned

    paused = a_target(tmp_path, "paused")
    ran = a_completed_run(paused, harness, monkeypatch, capsys,
                          runner=Stopping(paused.root, capacity=CapacityStop(
                              signal="a capacity stop")))
    assert ran.code != 0
    assert state_of(paused.root)["status"] == "paused"
    assert not ran.watch.pushed
    assert paused.tip() != paused.planned
    assert paused.remote_tip() == paused.planned

    completed = a_target(tmp_path, "completed")
    ran = a_completed_run(completed, harness, monkeypatch, capsys)
    assert ran.code == 0
    assert completed.remote_tip() == completed.tip() != completed.planned


# ==========================================================================
# The completion report's branch section
# ==========================================================================


def test_the_report_says_what_became_of_the_branch_ahead_of_next_step(
        tmp_path, harness, monkeypatch, capsys, not_landed):
    """In every case the branch section is the one before the last, the last
    is the same Next Step for every run, and what the section says is true of
    the run that left it: where the push landed it names the remote that now
    holds the tip, where it did not it is the account, and with no remote it
    says the branch exists only in this clone."""
    landed = a_completed_run(a_target(tmp_path, "report-landed"), harness,
                             monkeypatch, capsys)
    remoteless = a_completed_run(
        a_target(tmp_path, "report-remoteless", remote=""), harness,
        monkeypatch, capsys)

    lasts = []
    for ran in (landed, not_landed, remoteless):
        found = sections(report_of(ran.target))
        headings = [heading for heading, _body in found]
        assert headings.count(BRANCH_HEADING) == 1, headings
        assert headings.index(BRANCH_HEADING) == len(headings) - 2, headings
        lasts.append(found[-1])
    assert lasts[0] == lasts[1] == lasts[2]

    said = branch_body(report_of(landed.target))
    assert landed.target.remote in said and landed.target.branch in said
    # Left as written: the body composed before the completion commit, which
    # says that left so it means the remote holds the tip. This is also the
    # control for the section a push that could not be attempted leaves, in
    # `test_a_push_never_attempted_is_accounted_for_as_one_that_did_not_land`,
    # which the same reading requires not to be this body.
    assert said == as_written(landed.target)
    assert landed.target.remote_tip() == landed.target.tip()
    assert branch_body(report_of(not_landed.target)) == not_landed.account
    assert ONLY_HERE in branch_body(report_of(remoteless.target))


# ==========================================================================
# A target that tracks its run directory
# ==========================================================================


def tracked_runs(tmp_path, name, harness, monkeypatch, capsys, how, *,
                 inspected: bool = False) -> Ran:
    """One run in a target tracking its run directory, ending as `how` says.

    `inspected` turns the post-story inspection on and stands the fake
    Inspector in for the agent runner, so the run writes into its run
    directory below the completion commit. The Inspector is left on the run
    returned, for a test to ask whether it was invoked.
    """
    target = a_target(tmp_path, name,
                      remote="" if how == "no remote" else "origin",
                      tracks_run_dir=True, inspected=inspected)
    inspector = None
    if inspected:
        inspector = Inspector(target.root,
                              harness_config.load_config(target.root))
        monkeypatch.setattr(agent_runner, "run_agent", inspector)
    ran = a_completed_run(
        target, harness, monkeypatch, capsys,
        during=(lambda patch: a_stand_in_push(patch, tmp_path, name))
        if how == "did not land" else None)
    ran.inspector = inspector
    return ran


@pytest.mark.parametrize("how", ["landed", "did not land", "no remote"])
def test_a_target_tracking_its_run_directory_is_left_with_nothing_uncommitted(
        tmp_path, harness, monkeypatch, capsys, how):
    """Whatever became of the push, the run root has nothing uncommitted.

    The control is the same status read once a line is appended to the run's
    events.log, which it reports: the run directory is tracked, so a clean
    status is records that were committed rather than records git cannot see.
    """
    ran = tracked_runs(tmp_path, "tracking", harness, monkeypatch, capsys, how)
    assert ran.code == 0
    assert git_out(ran.target.root, "status", "--porcelain") == ""

    with (ran.target.run_dir / "events.log").open("a", encoding="utf-8") as log:
        log.write("a line nobody committed\n")
    assert git_out(ran.target.root, "status", "--porcelain") != ""


@pytest.mark.parametrize("how", ["landed", "did not land", "no remote"])
def test_what_the_inspection_writes_below_the_completion_commit_is_committed(
        tmp_path, harness, monkeypatch, capsys, how):
    """The same question where the run writes into its run directory after
    the completion commit: the post-story inspection runs below that commit
    and records its cost in cost.json and its outcome in events.log there.
    Whatever became of the push, the run root is left with nothing
    uncommitted.

    That the inspection did write there is shown first: cost.json and
    events.log as the run left them are not what the completion commit holds,
    and cost.json carries the inspection's entry. So the clean status is
    records that were committed after the completion commit rather than
    records nobody wrote. The control for the status itself is the test
    above, whose appended line it reports.

    Every commit the run made after its completion commit follows the
    harness's record convention and is recognised by no completion,
    escalation or pause reader: `Target.completion` still finds exactly one
    completion commit on the branch, and the control for each reader's silence
    is the record-commit test below, where each recognises its own kind. Where
    the push landed, the remote holds the tip those commits end at and nothing
    was written after it.
    """
    ran = tracked_runs(tmp_path, "inspected-tracking", harness, monkeypatch,
                       capsys, how, inspected=True)
    target = ran.target
    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert ran.inspector.invocations, "the inspection never ran"

    completion = target.completion().split()[0]
    assert inspection_entries(target.root), \
        "the inspection recorded no cost in the run directory"
    for written in ("cost.json", "events.log"):
        path = target.run_dir / written
        assert committed_bytes(target.root, completion, path) \
            != path.read_bytes(), \
            f"the completion commit already holds the run's {written}"

    assert git_out(target.root, "status", "--porcelain") == ""

    after = git_out(target.root, "log", "--format=%s",
                    f"{completion}..{target.tip()}").splitlines()
    assert after, "nothing the inspection wrote was committed on the branch"
    for subject in after:
        assert subject.startswith(RECORD_CONVENTION), subject
        assert story_coordinator.escalated_story(subject) is None
        assert story_coordinator.paused_story(subject) is None

    if how == "landed":
        assert ran.watch.push.landed is True
        assert target.remote_tip() == target.tip()
        assert ran.watch.tip_before == target.tip()
        assert tree_bytes(target.root) == ran.watch.files_after


def test_a_push_that_did_not_land_is_recorded_in_a_commit_no_reader_mistakes(
        tmp_path, harness, monkeypatch, capsys):
    """What the run wrote after its push is committed on the branch, in a
    commit following the harness's record convention that no completion,
    escalation or pause reader recognises, holding nothing outside the run
    directory; the terminal names it as one more commit the remote lacks.

    Each reader's silence about it sits beside that reader recognising its own
    kind, so the silence is about this commit rather than a reader that
    recognises nothing.

    The remote was read back and is not at the tip, so the subject is the one
    for a push that did not reach the remote. That is the control for the
    unconfirmed push's record commit in
    `test_a_read_back_that_never_answers_is_killed_and_claims_nothing`, whose
    subject is required not to be this one.
    """
    ran = tracked_runs(tmp_path, "recorded", harness, monkeypatch, capsys,
                       "did not land")
    target = ran.target
    account = ran.account
    head = target.tip()
    subject = git_out(target.root, "log", "-1", "--format=%s", head)

    assert head != ran.watch.tip_before
    assert git_out(target.root, "rev-parse", f"{head}^") == ran.watch.tip_before
    assert subject.startswith(RECORD_CONVENTION)
    assert subject == story_coordinator.PUSH_RECORD_SUBJECT.format(
        story_id=STORY_ID, remote=target.remote)
    assert account in git_out(target.root, "log", "-1", "--format=%b", head)

    assert story_coordinator.escalated_story(subject) is None
    assert story_coordinator.paused_story(subject) is None
    completions = story_coordinator.completion_commits(
        target.root, target.branch, STORY_ID)
    assert [line.split()[0] for line in completions] \
        == [git_out(target.root, "rev-parse", "--short", ran.watch.tip_before)]
    assert story_coordinator.escalated_story(
        story_coordinator.escalation_commit_subject(STORY_ID, WRITING)) \
        == STORY_ID
    assert story_coordinator.paused_story(
        story_coordinator.pause_commit_subject(STORY_ID, WRITING)) == STORY_ID

    run_dir = target.run_dir.relative_to(target.root).as_posix()
    committed = git_out(target.root, "show", "--name-only", "--format=",
                        head).splitlines()
    assert {f"{run_dir}/events.log", f"{run_dir}/completion-report.md"} \
        <= set(committed)
    assert all(path.startswith(f"{run_dir}/") for path in committed), committed

    assert head[:12] in ran.err
    assert target.remote_tip() == target.planned


def test_a_push_never_attempted_is_accounted_for_as_one_that_did_not_land(
        tmp_path, harness, monkeypatch, capsys):
    """The coordinator's push raises before it spawns anything, in a target
    that tracks its run directory and configures an item-update command.

    The run still completes with exit status zero and the remote is where it
    was. The push it never made is accounted for as a push that did not land
    is: one account, carrying the exception's words, the commits the remote is
    not known to hold and the command that sends them, is the only note
    events.log gained after the push, a line on the terminal and the report's
    branch section. That account is committed on the branch in a record commit
    the terminal names. ready_to_merge is withheld with one line saying so,
    and the run root is left with nothing uncommitted.

    The branch section is required not to be the body written before the
    completion commit. That body says that, left as written, the remote holds
    the tip, which is exactly the claim that would be false here. The control
    is the landed run in
    `test_the_report_says_what_became_of_the_branch_ahead_of_next_step`, whose
    section is that body. The other absences have their controls too:

      * the remote left where it was is read off the bare remote, as the
        completed runs above read it, and their remotes move;
      * the status not sent sits beside the status the run's start did send,
        and beside the landed run in
        `test_the_tracker_hears_ready_to_merge_only_once_the_remote_holds_the_tip`,
        which is told it;
      * no escalation or pause reader recognising the record commit sits
        beside each recognising its own kind in
        `test_a_push_that_did_not_land_is_recorded_in_a_commit_no_reader_mistakes`,
        and `Target.completion` still finds exactly one completion commit;
      * the clean status is shown reporting a line appended to the run's
        events.log.
    """
    item = an_item_command(tmp_path, "unattempted")
    target = a_target(tmp_path, "unattempted", tracks_run_dir=True, item=item)

    ran = a_completed_run(target, harness, monkeypatch, capsys, item=item,
                          during=a_push_that_raises)

    assert ran.code == 0
    assert state_of(target.root)["status"] == "completed"
    assert ran.watch.pushed, "the coordinator's push was never entered"
    assert ran.watch.push is None, "the push returned rather than raising"
    assert target.remote_tip() == target.planned

    account = ran.account
    assert "\n" not in account
    assert PUSH_RAISED in account
    assert target.completion() in account
    assert given_command(account) == story_coordinator.push_command(
        target.remote, target.branch)
    assert account in ran.err.splitlines()
    section = branch_body(report_of(target))
    assert section == account
    assert section != as_written(target)

    assert item_update.IN_PROGRESS in item.statuses()
    assert item_update.READY_TO_MERGE not in item.statuses()
    withheld = withheld_lines(ran.err)
    assert len(withheld) == 1, ran.err
    assert target.branch in withheld[0]

    head = target.tip()
    subject = git_out(target.root, "log", "-1", "--format=%s", head)
    assert git_out(target.root, "rev-parse", f"{head}^") == ran.watch.tip_before
    assert subject.startswith(RECORD_CONVENTION), subject
    assert story_coordinator.escalated_story(subject) is None
    assert story_coordinator.paused_story(subject) is None
    assert account in git_out(target.root, "log", "-1", "--format=%b", head)
    assert head[:12] in ran.err

    assert git_out(target.root, "status", "--porcelain") == ""
    with (target.run_dir / "events.log").open("a", encoding="utf-8") as log:
        log.write("a line nobody committed\n")
    assert git_out(target.root, "status", "--porcelain") != ""


def test_a_target_ignoring_its_run_directory_gets_no_commit_after_the_push(
        not_landed):
    """The same push that did not land, in a target that ignores its run
    directory: the branch tip after the run is the tip the push was made from,
    which is the completion commit. The control is the tracking target above,
    where the record commit is made."""
    target = not_landed.target
    assert target.tip() == not_landed.watch.tip_before
    assert target.completion().split()[0] \
        == git_out(target.root, "rev-parse", "--short", target.tip())


def test_the_report_rewrite_changes_the_branch_section_and_nothing_else(
        tmp_path, harness, monkeypatch, capsys):
    """In a target that tracks its run directory the completion commit holds
    the report as it was first written, so the rewrite can be compared with
    it: every section is byte for byte what it was except the branch section,
    whose body is now the account.

    The report the completion commit holds is read with its final newline
    intact, so each section is compared as the run wrote it and the last one,
    Next Step, is compared to its last byte."""
    ran = tracked_runs(tmp_path, "rewritten", harness, monkeypatch, capsys,
                       "did not land")
    target = ran.target
    held = committed_bytes(target.root, target.completion().split()[0],
                           target.run_dir / "completion-report.md")
    assert held is not None, "the completion commit holds no report"
    first = held.decode("utf-8")

    before, after = sections(first), sections(report_of(target))
    assert [heading for heading, _ in before] == [heading for heading, _ in after]
    for (heading, was), (_, now) in zip(before, after):
        if heading == BRANCH_HEADING:
            assert now.strip() == ran.account
            assert was != now
        else:
            assert now == was, heading
    assert report_of(target).split("\n## ")[0] == first.split("\n## ")[0]


def test_the_moved_item_command_line_is_inside_the_completion_commit(
        tmp_path, harness, monkeypatch, capsys):
    """A story whose own work moves the item-update command, in a target that
    tracks its run directory: the line naming both commands is in events.log
    once, it is in the events.log the completion commit holds, and the run
    root is left with nothing uncommitted."""
    key = item_update.COMMAND_KEY
    target = a_target(tmp_path, "moved-under-it", tracks_run_dir=True,
                      held_item=ITEM_HELD)

    ran = a_completed_run(target, harness, monkeypatch, capsys,
                          runner=Stages(target.root, {key: (
                              held_command(ITEM_HELD), held_command(ITEM_NOW))}))

    assert ran.code == 0
    moved = [line for line in messages(target.root)
             if ITEM_HELD in line and ITEM_NOW in line]
    assert len(moved) == 1, messages(target.root)
    assert key in moved[0]

    relative = (target.run_dir / "events.log").relative_to(target.root).as_posix()
    completion = target.completion().split()[0]
    assert moved[0] in git_out(target.root, "show", f"{completion}:{relative}")
    assert git_out(target.root, "status", "--porcelain") == ""


# ==========================================================================
# The push itself: bounded, prompt-free, never forcing, writing no upstream
# ==========================================================================


def a_repository_ahead_of_its_remote(tmp_path: Path, name: str = "ahead"):
    """A repository whose branch holds a commit its bare remote does not."""
    root = tmp_path / name
    root.mkdir(parents=True)
    conftest.init_repository(root)
    branch = conftest.BASE_BRANCH_FALLBACK
    bare = add_remote(tmp_path, root, branch=branch)
    git_out(root, "commit", "-q", "--allow-empty", "-m", "work only a push carries")
    return root, branch, bare


def local_configuration(root: Path) -> list[str]:
    return sorted(git_out(root, "config", "--local", "--list").splitlines())


def test_the_push_and_its_read_back_cannot_prompt_and_cannot_force(
        tmp_path, monkeypatch):
    """Both are started under the prefix that turns git's terminal prompting
    off, the push carries no forcing flag and no overwriting refspec, and it
    writes no upstream or other configuration into the repository.

    The control for the configuration is the same reading after a push that
    is asked to write an upstream, which reports the keys it wrote.
    """
    root, _branch, bare = a_repository_ahead_of_its_remote(tmp_path)
    git_out(root, "branch", "unshared")
    configured = local_configuration(root)

    with monkeypatch.context() as watching:
        seen = spawned_commands(watching)
        pushed = story_coordinator.push_story_branch(root, "unshared")

    assert pushed.landed is True
    assert remote_refs(bare)["refs/heads/unshared"] \
        == git_out(root, "rev-parse", "unshared")
    pushes = remote_commands(seen, PUSH)
    reads = remote_commands(seen, READ_BACK)
    assert len(pushes) == 1 and len(reads) == 1, seen
    for argv in pushes + reads:
        assert prompting_disabled(argv.env), argv
    push = pushes[0]
    assert not {"-f", "--force", "--force-with-lease", "-u",
                "--set-upstream"} & set(push), push
    assert not [word for word in push[push.index(PUSH) + 1:]
                if word.startswith("+") or word.startswith("--force")], push
    assert local_configuration(root) == configured

    git_out(root, "branch", "shared-with-an-upstream")
    git_out(root, "push", "-q", "-u", "origin", "shared-with-an-upstream")
    assert local_configuration(root) != configured


def test_the_push_bound_is_a_positive_constant_no_key_configures():
    """A real duration in harness source and nowhere else: zero would be no
    bound at all, and no configuration key reaches it. The absence of a key is
    controlled by the same reader over the same surface, which finds the
    bounds that are configured, under the keys their readers name."""
    assert isinstance(story_coordinator.PUSH_TIMEOUT_SECONDS, (int, float))
    assert story_coordinator.PUSH_TIMEOUT_SECONDS > 0

    keys = list(harness_config.declared_config_keys())
    assert [key for key in keys if PUSH in key] == []
    assert {outbox_sweep.TIMEOUT_KEY, filed_query.TIMEOUT_KEY} <= set(keys)


def a_pre_push_hook(root: Path, marker: Path, child_pid: Path, then: str) -> None:
    """The repository's own pre-push hook, backgrounding a child that would
    outlive it and recording the child's pid, then doing `then`.

    A hook is what a push runs inside its bound, and the child stands for the
    work such a hook starts — so the process tree killed below is git's own:
    the push, the hook it ran, and what the hook started.

    The pid is recorded only once the child is running its own commands, for
    the reason `spawns_a_child` in `tests/test_filed_query.py` gives, so a
    recorded pid means what conftest's `spawned_child_pid` takes it to mean.
    """
    running = child_pid.with_name(child_pid.name + ".running")
    hook = root / ".git" / "hooks" / "pre-push"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(
        "#!/bin/sh\n"
        f'sh -c \'echo $$ > "{running}"; sleep {CHILD_SLEEP_SECONDS}; '
        f'echo survived > "{marker}"\' &\n'
        f'until [ -s "{running}" ]; do sleep 0.05; done\n'
        f'echo $! > "{child_pid}"\n'
        + then,
        encoding="utf-8")
    hook.chmod(0o755)


# Kept off Windows: what reaches the hook and its child is the process group
# the platform layer's process tree kills, which is its POSIX half. Its Windows
# half, a job object, has tests of its own in
# tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py.
@conftest.posix_only(
    "process_tree",
    "the push is killed as a process group with its hook, and the hook's "
    "backgrounded child is asked after by its POSIX pid")
def test_the_kill_reaches_every_process_the_push_started(tmp_path, monkeypatch):
    """A pre-push hook that never finishes: the push is killed at its bound
    together with the hook and the child the hook started, and the push is
    reported as not landed with the remote where it was.

    Decided by the process table and by an artifact rather than by a clock:
    the child's pid leaving the table says the kill reached it, and its marker
    never being written says it was killed rather than finishing. That the
    hook had started the child before the bound expired is a precondition of
    the question, and a machine that did not let it is reported through the
    one route the suite has for that. So is a push the machine held past the
    child's sleep: the marker is read only where the push came back inside
    that sleep, so the kill provably landed before the child could write.
    """
    root, branch, bare = a_repository_ahead_of_its_remote(tmp_path)
    before = remote_refs(bare)[f"refs/heads/{branch}"]
    marker = tmp_path / "the-hooks-child-survived"
    child_pid = tmp_path / "hook-child.pid"
    a_pre_push_hook(root, marker, child_pid,
                    f"sleep {LONGER_THAN_ANY_BOUND}\nexit 0\n")
    monkeypatch.setattr(story_coordinator, "PUSH_TIMEOUT_SECONDS",
                        SPAWN_BOUND_SECONDS)

    started = time.monotonic()
    pushed = story_coordinator.push_story_branch(root, branch)
    came_back_after = time.monotonic() - started

    assert pushed.pushed.timed_out is True
    assert pushed.landed is False
    assert remote_refs(bare)[f"refs/heads/{branch}"] == before
    pid = spawned_child_pid(child_pid)
    the_kill_landed_before_the_child_could_write(came_back_after)
    assert wait_until(lambda: not alive(pid)), (
        f"the hook's child {pid} was still running once the push had been "
        f"killed")
    assert not marker.exists(), "a child of the killed push outlived it"


# Kept off Windows exactly where the kill case it controls is: it drives the
# same backgrounded child, asked after by its POSIX pid.
@conftest.posix_test_machinery(
    "tests/test_a_completed_run_pushes_its_branch.py::a_pre_push_hook",
    "a child a POSIX shell backgrounds, asked after by its pid with signal 0")
def test_that_same_child_survives_a_push_that_is_not_killed(
        tmp_path, monkeypatch):
    """The control for the absences above: the same hook starting the same
    child and then letting the push go on, which lands; the child is still
    there or has finished with its marker written, and the marker appears.

    The push runs under the same shortened bound as the kill case, and it has
    to finish inside it before anything can be asked about the child: whether
    it did is this control's precondition rather than its question. A push
    killed at that bound is a machine too loaded to let it finish, and is
    reported through the one route the suite has for an unmet precondition
    rather than as a failure; the bound is not widened for it.
    """
    root, branch, bare = a_repository_ahead_of_its_remote(tmp_path)
    marker = tmp_path / "the-hooks-child-survived"
    child_pid = tmp_path / "hook-child.pid"
    a_pre_push_hook(root, marker, child_pid, "exit 0\n")
    monkeypatch.setattr(story_coordinator, "PUSH_TIMEOUT_SECONDS",
                        SPAWN_BOUND_SECONDS)

    pushed = story_coordinator.push_story_branch(root, branch)

    if pushed.pushed.timed_out:
        machine_load.inconclusive(
            f"the push was killed at the {SPAWN_BOUND_SECONDS:g}s bound it was "
            f"given, and it had to finish inside that bound before anything "
            f"could be asked about whether the child its hook started "
            f"survives a push that is not killed")
    assert pushed.landed is True
    assert remote_refs(bare)[f"refs/heads/{branch}"] \
        == git_out(root, "rev-parse", branch)
    pid = int(child_pid.read_text(encoding="utf-8").strip())
    assert alive(pid) or marker.exists()
    assert waited_for(marker, PATIENCE_SECONDS), \
        "the child never writes its marker, so its absence above proves nothing"


# ==========================================================================
# A re-run of a story that already finished says where its branch stands
# ==========================================================================


def a_rerun(ran: Ran, harness: Path, monkeypatch, capsys, *, during=None):
    """The story run again on the target `ran` left, recording every spawn."""
    capsys.readouterr()
    with monkeypatch.context() as patch:
        seen = spawned_commands(patch)
        if during is not None:
            during(patch)
        code = run(ran.target.root, harness, Runner(ran.target.root))
    return code, capsys.readouterr().err, seen


def finished_branch(ran: Ran) -> Ran:
    """Leave only the branch saying the story finished, as a developer who
    deleted the run directory does — which routes a re-run to the refusal that
    reads the branch rather than the state."""
    shutil.rmtree(ran.target.run_dir)
    return ran


REFUSALS = {"completed state": lambda ran: ran, "finished branch": finished_branch}


def a_standing(target: Target, remote_tip: str, **rest):
    """A standing of `target`'s branch against its remote, as the coordinator
    represents one, with the local tip this clone has."""
    return story_coordinator.RemoteStanding(
        remote=target.remote, branch=target.branch, local_tip=target.tip(),
        remote_tip=remote_tip, **rest)


def refusal_says(target: Target, standing) -> str:
    """What a refusal prints beneath itself about the remote, for `standing`.

    Read off the coordinator's own report by handing it `standing` in place of
    the one it would read from the remote, so no wording of the refusal's is
    spelled here: a test compares what a real re-run printed with what the
    report prints for a standing of a known kind.
    """
    said = io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(story_coordinator, "read_remote_standing",
                      lambda *_args, **_kwargs: standing)
        with contextlib.redirect_stderr(said):
            story_coordinator._report_branch_on_remote(target.root,
                                                       target.branch)
    return said.getvalue().strip()


def lacks_answer(target: Target) -> str:
    """How a refusal opens its answer that the remote is not known to hold the
    finished branch: what it prints for a remote holding the plan alone, with
    the account of that standing, which follows the opening, cut away."""
    standing = a_standing(target, target.planned)
    said = refusal_says(target, standing)
    account = story_coordinator.remote_standing_account(standing, target.root)
    assert said.endswith(account), said
    opening = said[:-len(account)]
    assert opening.strip(), said
    return opening


def test_a_report_that_the_remote_holds_the_work_says_how_the_board_hears(tmp_path):
    """Since story-307, where the remote holds the finished work and the
    target's tracker carries the item job, the refusal's report of it also
    says how the board hears — through the one sentence the coordinator
    composes, which for a target naming a built-in adapter names the
    `l5-reconcile --apply` command as typed on the running system — since a
    branch sent by hand is told to the board by nothing else.

    The controls: the same report on the same target before its tracker block
    names an adapter, configuring no item job, does not say it; and a remote
    that lacks the finished work is not reported as holding it, so its report
    does not say it either."""
    target = a_target(tmp_path, "holds-and-tells")
    held = a_standing(target, target.tip())
    unconfigured = refusal_says(target, held)

    config_file = target.root / ".harness" / "config.yaml"
    config_file.write_text(config_file.read_text(encoding="utf-8").rstrip("\n")
                           + "\n" + conftest.tracker_block_text(), encoding="utf-8")
    hears = story_coordinator.board_hears_through_reconcile(
        harness_config.load_config(target.root))
    assert story_coordinator.reconcile_command() in hears, hears

    said = refusal_says(target, held)
    assert said.endswith(hears), (hears, said)
    assert hears not in unconfigured, unconfigured
    # A remote holding no branch at all: this target never ran, so its tip
    # is the plan and a standing at the plan would be one at the tip.
    lacking = refusal_says(target, a_standing(target, ""))
    # The premise: it is reported as a remote lacking the work, not as the
    # remote holding it.
    assert lacking and not lacking.startswith(unconfigured), lacking
    assert hears not in lacking, lacking


def test_the_sentence_naming_how_the_board_hears_names_l5_reconcile_where_an_adapter_is_named():
    """For a configuration naming a built-in adapter, the sentence every line
    withholding ready_to_merge carries names `l5-reconcile --apply` as typed on
    the running system (`reconcile_command`, whose form on each system
    `tests/test_l5_reconcile_puts_each_card_where_its_story_is.py` holds),
    with where printed commands run, and the branch not yet known to be on the
    remote where one is given; given none, it names no branch."""
    config = conftest.tracker_block()
    command = story_coordinator.reconcile_command()

    waiting = story_coordinator.board_hears_through_reconcile(config, "story/a-branch")
    assert f"{command}{launching.where_printed_commands_run()}" in waiting
    assert "story/a-branch" in waiting
    assert item_update.READY_TO_MERGE in waiting
    held = story_coordinator.board_hears_through_reconcile(config)
    assert f"{command}{launching.where_printed_commands_run()}" in held
    assert "story/a-branch" not in held


def names_the_moment(sentence: str, moment: str) -> bool:
    """Whether `sentence` names `moment` as a word of its own."""
    return re.search(rf"(?<!\w){re.escape(moment)}(?!\w)", sentence) is not None


def speaks_of_the_copy(sentence: str) -> bool:
    """Whether `sentence` says the plan is copied onto the item."""
    return re.search(r"\bcop(?:y|ies)\b", sentence) is not None


@pytest.mark.parametrize("copy", [True, False], ids=["a-copy-waits-too", "the-move-alone"])
@pytest.mark.parametrize("moment", [item_update.PLANNED, item_update.READY_TO_MERGE])
def test_the_sentence_names_the_moment_it_speaks_of_and_the_copy_where_one_waits(moment, copy):
    """Since story-308 the one sentence also serves an approval whose push
    did not land, where the moment is planned and the story's copy of the plan
    waits beside the move. It names the moment it is given and no other, and
    speaks of the copy exactly where one waits; naming the command and the
    branch is as it was."""
    config = conftest.tracker_block()

    said = story_coordinator.board_hears_through_reconcile(
        config, "story/a-branch", status=moment, copy=copy)

    command = story_coordinator.reconcile_command()
    assert command in said
    assert "story/a-branch" in said
    # Read without the command, whose path is wherever this harness is.
    words = said.replace(command, "")
    assert [one for one in item_update.STATUSES if names_the_moment(words, one)] == [moment]
    assert speaks_of_the_copy(words) is copy, said


def test_under_a_configured_command_the_sentence_names_the_moment_and_no_command_to_run():
    """`l5-reconcile` reads a tracker through a built-in adapter alone, so a
    target reaching its tracker through a command is told which moment the
    board will not hear of on its own, and is given no command that would
    refuse it. The sentence for a target naming an adapter, which gives one,
    is the control."""
    by_command = {item_update.COMMAND_KEY: "xyzzy-tells-the-item"}

    said, control = (story_coordinator.board_hears_through_reconcile(
        config, "story/a-branch", status=item_update.PLANNED, copy=True)
        for config in (by_command, conftest.tracker_block()))

    assert [one for one in item_update.STATUSES if names_the_moment(said, one)] \
        == [item_update.PLANNED]
    assert story_coordinator.reconcile_command() not in said
    assert story_coordinator.reconcile_command() in control


def test_a_rerun_after_a_push_that_landed_says_the_remote_holds_the_tip(
        tmp_path, harness, monkeypatch, capsys):
    """The refusal is what it was, and beneath it the remote is said to hold
    the branch tip, which it does.

    What it says is what the report says for a remote at the tip, and the
    answer that the remote is not known to hold the finished work is absent.
    The control for that absence is the refusal after a push that did not
    land, where the same reading finds that answer."""
    ran = a_completed_run(a_target(tmp_path, "rerun-landed"), harness,
                          monkeypatch, capsys)
    target = ran.target

    code, err, seen = a_rerun(ran, harness, monkeypatch, capsys)

    assert code == 1
    assert target.tip()[:12] in err
    assert target.remote in err
    assert remote_commands(seen, PUSH) == []
    assert target.remote_tip() == target.tip()
    assert refusal_says(target, a_standing(target, target.tip())) \
        in err.splitlines()
    assert lacks_answer(target) not in err


@pytest.mark.parametrize("refusal", sorted(REFUSALS))
def test_a_rerun_after_the_remote_moved_on_past_the_tip_says_it_holds_the_work(
        tmp_path, harness, monkeypatch, capsys, refusal):
    """After a push that landed, somebody commits on top of the story branch
    in another clone and pushes, and this clone fetches: the remote's branch
    is a descendant of the finished tip and holds all of it.

    Each refusal says what the report says for a remote that has moved on
    past the tip, pushes nothing, keeps its exit status, and neither says the
    remote is not known to hold the finished work nor gives the command that
    sends the branch. The control for both absences is the refusal after a
    push that did not land, where the same readings find each. The other
    clone's commit is still the remote's tip afterwards, read off the bare
    remote.
    """
    ran = a_completed_run(a_target(tmp_path, "moved-past"), harness,
                          monkeypatch, capsys)
    target = ran.target
    assert ran.watch.push.landed is True
    finished = target.tip()

    other = tmp_path / "a-clone-that-moved-it-on"
    subprocess.run(["git", "clone", "-q", "-b", target.branch,
                    str(target.bare), str(other)],
                   cwd=tmp_path, check=True, capture_output=True)
    git_out(other, "config", "user.email", "someone@example.com")
    git_out(other, "config", "user.name", "Someone Else")
    git_out(other, "commit", "-q", "--allow-empty", "-m",
            "a follow-up on top of the finished work")
    git_out(other, "push", "-q", "origin", f"HEAD:refs/heads/{target.branch}")
    git_out(target.root, "fetch", "-q", target.remote)
    ahead = target.remote_tip()
    assert ahead != finished
    assert subprocess.run(
        ["git", "-C", str(target.root), "merge-base", "--is-ancestor",
         finished, ahead], capture_output=True).returncode == 0

    REFUSALS[refusal](ran)
    code, err, seen = a_rerun(ran, harness, monkeypatch, capsys)

    assert code == 1
    assert remote_commands(seen, PUSH) == []
    assert target.tip() == finished
    assert target.remote_tip() == ahead
    moved_on = a_standing(target, ahead, diverged=True, moved_past=True)
    assert refusal_says(target, moved_on) in err.splitlines()
    assert lacks_answer(target) not in err
    assert story_coordinator.push_command(target.remote, target.branch) \
        not in err


@pytest.mark.parametrize("refusal", sorted(REFUSALS))
def test_both_refusals_name_what_the_remote_lacks_and_the_command(
        not_landed, harness, monkeypatch, capsys, refusal):
    """After a push that did not land, each refusal of a re-run names the
    commits the remote lacks and the command that sends them, keeps its exit
    status, and pushes nothing: the remote is still on the plan.

    The control for "no push was started" is the read the same recorder sees
    the refusal make — so the empty list is a refusal that started no push
    rather than a recorder that saw nothing. This refusal is also the control
    for the refusals after a push that landed and after the remote moved on
    past the tip: the answer that the remote is not known to hold the work,
    which those are required not to give, is found here by the same reading.
    """
    target = REFUSALS[refusal](not_landed).target

    code, err, seen = a_rerun(not_landed, harness, monkeypatch, capsys)

    assert code == 1
    assert target.completion() in err
    assert story_coordinator.push_command(target.remote, target.branch) in err
    assert lacks_answer(target) in err
    assert remote_commands(seen, PUSH) == []
    assert len(remote_commands(seen, READ_BACK)) == 1
    assert target.remote_tip() == target.planned


def test_a_refusal_that_could_not_read_the_remote_says_so(
        not_landed, harness, monkeypatch, capsys, tmp_path):
    """A re-run whose read of the remote fails is told it failed, in the
    remote's words, and still refuses with its own exit status."""
    code, err, _seen = a_rerun(
        not_landed, harness, monkeypatch, capsys,
        during=lambda patch: on_path(patch, git_that(
            tmp_path / "refusal-read-refused", fails_saying(READ_DECLINED),
            act=READ_BACK)))

    assert code == 1
    assert READ_DECLINED in err
    assert not_landed.target.completion() in err


def test_a_refusal_after_the_remote_diverged_says_so_and_offers_no_command(
        diverged, harness, monkeypatch, capsys):
    """The re-run is told the remote's branch diverged and is offered nothing
    that would discard the other clone's commit, which is still the remote's
    tip. The control is the refusal after a push that did not land, which
    does offer the command."""
    target = diverged.target

    code, err, seen = a_rerun(diverged, harness, monkeypatch, capsys)

    assert code == 1
    assert "diverged" in err
    assert story_coordinator.push_command(target.remote, target.branch) \
        not in err
    assert remote_commands(seen, PUSH) == []
    assert target.remote_tip() == diverged.foreign


def refusal_with_and_without_the_remote_line(ran: Ran, harness, monkeypatch,
                                             capsys, refusal: str):
    """What a refusal prints with the remote's state, and what it prints with
    the report of that state taken out — which is what it printed before."""
    REFUSALS[refusal](ran)
    code, err, _seen = a_rerun(ran, harness, monkeypatch, capsys)
    old_code, old_err, _seen = a_rerun(
        ran, harness, monkeypatch, capsys,
        during=lambda patch: patch.setattr(
            story_coordinator, "_report_branch_on_remote",
            lambda *_args: None))
    return (code, err), (old_code, old_err)


@pytest.mark.parametrize("refusal", sorted(REFUSALS))
def test_a_refusal_in_a_target_with_no_remote_says_nothing_new(
        tmp_path, harness, monkeypatch, capsys, refusal):
    """Without a remote each refusal says exactly what it says with the report
    of the remote's state taken out, and exits as it does. The control is the
    same comparison in a target with a remote, where the two differ."""
    remoteless = a_completed_run(
        a_target(tmp_path, "refused-remoteless", remote=""), harness,
        monkeypatch, capsys)
    now, before = refusal_with_and_without_the_remote_line(
        remoteless, harness, monkeypatch, capsys, refusal)
    assert now[0] == before[0] == 1
    assert now[1] == before[1]

    with_one = a_completed_run(a_target(tmp_path, "refused-with-a-remote"),
                               harness, monkeypatch, capsys)
    now, before = refusal_with_and_without_the_remote_line(
        with_one, harness, monkeypatch, capsys, refusal)
    assert now[0] == before[0] == 1
    assert now[1] != before[1]
