"""story-225 validation: a plan left unapproved at planning is approved when its story is run.

A developer who did not approve at the end of planning used to lose the
approval for good: the plan sat uncommitted in its planning worktree, a run
of the story refused it for the mandate it did not carry, and the only way back
was planning it again. What is validated here is that `l5-run --story <id>`,
from a terminal, now finds that plan, shows it on the short screen planning
shows, offers the same numbered menu less approve and exit, and on approve and
run leaves exactly what an approval at planning leaves. Since story-262 every
reply is composed from the menu's declaration.

How it is driven. Every case runs the real `scripts/l5-plan` and
`scripts/l5-run` as subprocesses against a throwaway git target with a bare
remote, built by the planning fixtures `tests/test_plan_commit.py` owns, with
the stub `claude` writing the artifact. The terminal the developer answers at
is `tests/conftest.py`'s pty with the replies already in it, and every reply
sequence written to the approval menu ends in an answer that settles it —
an approval, a rejection, or the end of input a pty delivers for Ctrl-D — and
the fixture writes the end of input after it besides.

Where a case needs a run to stop once the approval is done, it names a stage
no shipped workflow defines. The run refuses that stage only after reading
the story and resolving its mandate, so the refusal is itself the evidence
that the run started on the plan the approval committed — and nothing beyond
it, no agent and no run directory, is reached.

The id a session writes is the id planning reserved for it, read off the same
derivation the reservation makes and confirmed against the reservation ref
the remote holds. That is the case this module is about: a plan carrying the
id its worktree was reserved for, which story-231 leaves exactly as it was.
Since story-231 the run-time approval finds a plan by the id it carries in
whichever planning worktree holds it, and a plan saved under another id is
`tests/test_a_waiting_plan_is_found_by_the_id_it_carries.py`'s subject.

The brief-driven sessions here also move their item to planning as they open,
a status-only question carrying no document; what is read below is the
publish, which is told apart from that move by the document it carries, and,
since story-307, the move to planned the approval asks in a question of its
own beside the publish, told apart from the planning move by the story it
names.

Every absence asserted here sits beside a case in the same fixture where the
same reading reports a presence: "changed nothing" beside an approval that
changes the same snapshot, "left no conferring record" beside the approval
that writes one at the same path, "refused before asking" beside the same
fixture with nothing wrong, where the question is asked, "started no refresh
of a declared base" beside the same plan's approval with the base undeclared,
where the refresh's fetch is started, and "a push that could not be read back
does not say it could not push" beside a push the remote refused, where that
is said. "The move to planned was asked though the publish failed" sits beside
the publish's own failure line and the document question the same command
recorded. "A push that landed says nothing of an item left as it was" sits
beside the push that did not, whose approval says it, and "a story recording
no brief, and a tracker carrying no item job, are told nothing" beside the
same call over a story recording one under a tracker that carries it.

Since story-308 an approval whose push did not land also says, for each story
whose item would have been told, that the item was left as it was and how it
catches up. What it says is compared with the one sentence the coordinator
composes (`board_hears_through_reconcile`), whose own content is
`tests/test_a_completed_run_pushes_its_branch.py`'s subject.
"""
from __future__ import annotations

import ast
import json
import os
import re
import signal
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest

import brief_key as brief_key_field
import gitlab_tracker
import harness_config
import item_update
import plan_approval
import plan_commit
import plan_mandate
import requester
import story_coordinator
import story_ids
import tracker_jobs
import worktrees

import conftest
from test_a_planned_story_is_published_onto_its_item import (
    REFUSES_A_DOCUMENT,
    REFUSES_A_DOCUMENT_SAYING,
    a_publishing_target,
    one_publish,
    status_moves_asked,
    the_document_question,
)
from test_a_run_says_which_story_it_is import run_command_as_the_script_types_it
from test_plan_from_a_brief import KEY
from test_workflow_proposal import (
    ADDING,
    CONFIRMS,
    plan_on_a_terminal,
    planning_harness,  # noqa: F401 - the fixture, used by name
    story_text,
)
from test_plan_commit import (
    L5_PLAN,
    PLANNED_WORKFLOW,
    Planning,
    artifact,
    bare_remote,
    committed_paths,
    conferring_paths,
    drain,
    interrupt_at_the_question,
    kept_worktree,
    kept_worktree_in,
    make_planning,
    refuse_updates_of,
    remote_refs,
    run_plan,
    start_on_a_pty,
    wait_for_the_pty_to_say,
    writes,
)
from test_plan_commit import AT_THE_FIRST_ANSWER, run_interrupted
from test_branch_base import (
    REFRESH_FAILED,
    REMOTES_UNLISTED,
    cannot_list_the_remotes,
    fetches_spawned,
    git_that,
    on_path,
)
from test_story_mandate import conferred_log_relative, planned_conferring_records

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_RUN = HARNESS_ROOT / "scripts" / "l5-run"
PLAN_APPROVAL = HARNESS_ROOT / "orchestration" / "plan_approval.py"
RECONCILE = HARNESS_ROOT / "orchestration" / "reconcile.py"

#: The process each approval names, read off the module that names them.
AT_PLANNING = plan_mandate.RECORDED_BY
AT_RUN_TIME = plan_mandate.RUN_RECORDED_BY

#: The question as each place asks it, composed by the module that composes it,
#: so "the question was asked" is a search for exactly what is printed.
RUN_QUESTION = plan_approval.question(AT_RUN_TIME, plan_approval.RUN_TIME_MENU)

#: A reply that rejects, composed from the menu's declaration, so a number that
#: quietly came to approve cannot turn a rejection case into an approval case
#: that still passes.
REJECTS = conftest.REJECTS
assert plan_approval.REJECT not in plan_approval.APPROVING

#: The one approving answer the run-time menu offers.
APPROVES = conftest.APPROVES_AND_RUNS

#: What a pty delivers to a reader when Ctrl-D is typed at the start of a line:
#: a read that returns nothing, which is the end of input.
END_OF_INPUT = "\x04"

#: A stage no workflow this repository ships defines; see the module docstring.
#: The runs that expect it in their refusal fail if a workflow ever defines it.
UNDEFINED_STAGE = "xyzzy-not-a-stage"


# --------------------------------------------------------------------------
# A plan planning left unapproved, and what is read of it
# --------------------------------------------------------------------------


class Replies:
    """A stream claiming to be a terminal, answering with a finite list of lines.

    The empty string stands for the end of input, as a real stream returns it.
    A read past the last line fails the test at once, so a reading that asked
    once more than it should is reported rather than left waiting on an answer
    nobody will give.
    """

    def __init__(self, *lines: str, terminal: bool = True):
        self.lines = list(lines)
        self.terminal = terminal
        self.reads = 0

    def isatty(self) -> bool:
        return self.terminal

    def readline(self) -> str:
        self.reads += 1
        if self.reads > len(self.lines):
            raise AssertionError(
                f"read {self.reads} times, past the replies {self.lines!r}")
        return self.lines[self.reads - 1]


class Unusable:
    """A stand-in for a stream that fails on any use at all, its terminal
    test included."""

    def __getattr__(self, name):
        raise AssertionError(f"a stream was consulted for {name!r}")


def next_reserved_id(planning: Planning) -> str:
    """The id planning will reserve next in this target.

    The reservation's own candidate — the highest id the clone knows of, plus
    one, in the form the reservation spells — and checked after the session
    against the reservation ref the remote holds, so a wrong prediction fails
    as itself.
    """
    config = harness_config.load_config(planning.root)
    return f"story-{story_ids.highest_known(planning.root, config) + 1:03d}"


@dataclass
class Unapproved:
    """A target whose planning session left its plan unapproved."""

    planning: Planning
    story_id: str
    worktree: Path
    relative: str
    text: str
    planned: subprocess.CompletedProcess

    @property
    def branch(self) -> str:
        return self.planning.planned_branch(self.story_id)

    @property
    def path(self) -> Path:
        return self.worktree / self.relative

    def config(self) -> dict:
        return harness_config.load_config(self.planning.root)

    def worktree_git(self, *args: str) -> subprocess.CompletedProcess:
        return self.planning.git("-C", str(self.worktree), *args)


def stories_relative(planning: Planning, story_id: str) -> str:
    return (planning.stories_dir.relative_to(planning.root)
            / f"{story_id}.yaml").as_posix()


def a_target(tmp_path: Path) -> Planning:
    planning = make_planning(tmp_path)
    planning.remote = bare_remote(tmp_path, planning, upstream=True)
    return planning


def leave_unapproved(tmp_path: Path, text_for=artifact, *,
                     reply: str = REJECTS,
                     planning: Planning | None = None,
                     carrying: str | None = None) -> Unapproved:
    """Plan a story on a terminal and answer the approval with `reply`.

    The default rejects. A caller passing an approval gets a plan approved and
    then refused by planning's own checks, which is the other way a plan is
    left uncommitted in its worktree. Either way planning exits non-zero and
    keeps the worktree, and the reservation ref is on the remote at the base.

    `carrying` is the id the session writes its plan under where that is not
    the id planning reserves. Since story-231 planning claims that id in the
    reserved one's place before anything is asked, so the ref on the remote at
    the base is that claim; where another session already holds the id, the
    claim is refused and planning exits non-zero keeping its worktree too.
    """
    planning = planning or a_target(tmp_path)
    story_id = carrying or next_reserved_id(planning)
    relative = stories_relative(planning, story_id)
    text = text_for(story_id)
    planned = conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
         "a story request"], reply=reply,
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes((relative, text))),
        capture_output=True, text=True)
    assert planned.returncode == 1, planned.stdout + planned.stderr
    unapproved = Unapproved(planning, story_id, kept_worktree(planned),
                            relative, text, planned)
    assert remote_refs(planning.remote).get(f"refs/heads/{unapproved.branch}") \
        == planning.head(), (story_id, remote_refs(planning.remote))
    assert unapproved.path.read_text(encoding="utf-8").startswith(text)
    return unapproved


def run_l5_run(planning: Planning, story_id: str, reply: str | None, *args: str,
               cwd: Path | None = None,
               script: Path = L5_RUN) -> subprocess.CompletedProcess:
    """The real `l5-run`, stopped after any approval by the undefined stage.

    `reply` None gives it no terminal at all; otherwise stdin is a pty holding
    `reply`, and stdout and stderr are captured apart.
    """
    command = [sys.executable, str(script), "--story", story_id, "--stage", UNDEFINED_STAGE,
               *args]
    where = cwd or planning.root
    if reply is None:
        return subprocess.run(command, cwd=where, env=planning.env(),
                              stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8")
    return conftest.run_at_a_terminal(command, reply=reply, cwd=where,
                                      env=planning.env(), capture_output=True,
                                      text=True)


def run(unapproved: Unapproved, reply: str | None, *args: str,
        cwd: Path | None = None) -> subprocess.CompletedProcess:
    return run_l5_run(unapproved.planning, unapproved.story_id, reply, *args,
                      cwd=cwd)


def files_under(root: Path) -> dict:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def state_of(unapproved: Unapproved) -> dict:
    """Everything "changed nothing" is a claim about, read in one place.

    Every file in the developer's checkout and in the planning worktree, what
    git reports changed in each, where the worktree's HEAD is and whether it
    stands on a branch, the local branches and tags, and every ref the remote
    holds. Remote-tracking refs are left out: refreshing the base fetches, and
    a fetch is neither a commit nor a push.
    """
    planning = unapproved.planning
    return {
        "checkout files": files_under(planning.root),
        "checkout status": planning.status(),
        "checkout head": planning.head(),
        "worktree files": files_under(unapproved.worktree),
        "worktree status": unapproved.worktree_git(
            "status", "--porcelain", "-uall").stdout,
        "worktree head": unapproved.worktree_git("rev-parse", "HEAD").stdout,
        "worktree branch": unapproved.worktree_git(
            "symbolic-ref", "-q", "HEAD").stdout,
        "local refs": planning.git(
            "for-each-ref", "--format=%(refname) %(objectname)",
            "refs/heads", "refs/tags").stdout,
        "remote refs": remote_refs(planning.remote),
    }


def run_command(unapproved: Unapproved, cwd: Path | None = None) -> str:
    return run_command_as_the_script_types_it(
        unapproved.story_id, cwd or unapproved.planning.root)


def planning_record(worktree: Path) -> Path:
    """Where the planning record is, asked of git the way the story places it."""
    named = subprocess.run(
        ["git", "-C", str(worktree), "rev-parse", "--git-path",
         plan_approval.PLANNING_RECORD],
        capture_output=True, text=True, check=True).stdout.strip()
    path = Path(named)
    return path if path.is_absolute() else worktree / path


def remote_revision(planning: Planning, revision: str) -> str:
    return subprocess.run(
        ["git", "-C", str(planning.remote), "rev-parse", revision],
        capture_output=True, text=True).stdout.strip()


def commits_between(repository: Path, base: str, tip: str) -> list[tuple[str, list[str]]]:
    """Each commit `tip` carries that `base` does not, newest first, as its
    subject and the paths it touched."""
    listed = subprocess.run(
        ["git", "-C", str(repository), "log", "--format=%H %s", f"{base}..{tip}"],
        capture_output=True, text=True, check=True).stdout
    commits = []
    for line in listed.splitlines():
        sha, subject = line.split(" ", 1)
        commits.append((subject, committed_paths(repository, sha)))
    return commits


def move_the_base(planning: Planning, relative: str, body: str = "moved on\n") -> str:
    """Commit a file on the base in the developer's checkout and push it, so
    the base the plan was cut from is an ancestor of where it now is."""
    path = planning.root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    planning.git("add", relative)
    assert planning.git("commit", "-q", "-m", f"the base moves: {relative}").returncode == 0
    assert planning.git("push", "-q", "origin", "main").returncode == 0
    return planning.head()


def history_log(tree: Path, story_id: str) -> Path:
    return tree / conferred_log_relative(harness_config.DEFAULT_HISTORY_DIR, story_id)


def mandate_of(text: str) -> dict:
    return story_coordinator.read_story(text).parsed[plan_mandate.MANDATE_KEY]


def read_in(result: subprocess.CompletedProcess) -> str:
    """What reading the full plan printed: everything between the first
    prompt and the next, where a menu answered first with read is answered
    again."""
    printed = result.stdout
    first = printed.index(RUN_QUESTION) + len(RUN_QUESTION)
    return printed[first:printed.index(RUN_QUESTION, first)]


def line_holding(printed: str, text: str) -> str:
    """The one printed line carrying `text`."""
    lines = [line for line in printed.splitlines() if text in line]
    assert len(lines) == 1, (text, printed)
    return lines[0]


# --------------------------------------------------------------------------
# The screen, from either tree of the repository
# --------------------------------------------------------------------------


#: A description of several paragraphs, and gaps the plan leaves, so what the
#: short screen leaves out is as observable as what the full view shows.
PARAGRAPHS = (
    "The first paragraph says in plain English what the plan changes.",
    "The second paragraph says why a developer would want the change.",
    "The third paragraph says what the plan deliberately leaves alone.",
    "The fourth paragraph names paths and checks, past the plain opening.",
)
GAPS = (
    "a cache for parsed briefs (it lies in a different part of the system)",
    "a second tracker (it waits on a decision the developer chooses not to make now)",
)
SESSION_DESCRIPTION = "    A stand-in story written by the stub session.\n"


def screened(story_id: str) -> str:
    """The session's artifact with the longer description and the gaps written in.

    Refuses an artifact missing any paragraph or gap: their absence from the
    short screen would pass on an artifact that never had them.
    """
    text = artifact(story_id)
    assert SESSION_DESCRIPTION in text
    opening = "\n".join(f"    {paragraph}\n" for paragraph in PARAGRAPHS)
    gaps = "".join(f"  - {gap}\n" for gap in GAPS)
    written = text.replace(SESSION_DESCRIPTION, opening) \
        + f"\n{story_coordinator.GAPS_LEFT}:\n{gaps}"
    for paragraph in PARAGRAPHS + GAPS:
        assert paragraph in written, (
            f"the screened artifact lost {paragraph!r}, so its absence from the "
            "screen would say nothing about the screen")
    return written


TREES = ("the main checkout", "the planning worktree")


def tree_of(unapproved: Unapproved, where: str) -> Path:
    return unapproved.planning.root if where == TREES[0] else unapproved.worktree


@pytest.mark.parametrize("where", TREES)
def test_the_short_screen_names_the_plan_and_the_full_view_says_where_it_will_go(
        tmp_path: Path, where: str):
    """The short screen holds the name, the title and the gap count and no
    paragraph, gap text or path; reading prints the full view — every
    paragraph, every gap, the path, the branch and base, the workflow and the
    brief key — and then the same screen and menu again."""
    unapproved = leave_unapproved(tmp_path, screened)
    cwd = tree_of(unapproved, where)
    before = state_of(unapproved)

    result = run(unapproved, conftest.READS + REJECTS, cwd=cwd)
    printed = result.stdout
    assert printed.count(RUN_QUESTION) == 2, printed + result.stderr
    asked = printed.index(RUN_QUESTION)
    screen = printed[:asked]
    after_reading = printed[asked + len(RUN_QUESTION):printed.rindex(RUN_QUESTION)]

    prefix = f"{AT_RUN_TIME}:"
    assert f"{unapproved.story_id}: Stub planned story" in screen
    count = line_holding(screen, plan_approval.gaps_said(
        plan_approval.read_plans([unapproved.path])[0]))
    assert count.startswith(prefix)
    assert str(len(GAPS)) in count
    for choice in plan_approval.RUN_TIME_MENU:
        assert f"{choice.number}  {choice.words}" in screen
    assert f"{plan_approval.APPROVE_AND_EXIT.number}  " not in screen
    # Nothing the full view holds is on the short screen; the control is the
    # same text found in what reading printed.
    config = unapproved.config()
    base = story_coordinator.resolve_base(unapproved.planning.root, config, None)
    # The plan's path is printed for a person, so in the system's own form.
    printed_path = str(Path(unapproved.relative))
    for text in PARAGRAPHS + GAPS + (printed_path, unapproved.branch):
        assert text not in screen, (text, screen)
        assert text in after_reading, (text, after_reading)
    placement = line_holding(after_reading, f"{unapproved.branch} at the tip")
    assert base in placement, placement
    assert PLANNED_WORKFLOW in after_reading
    assert "brief key" in after_reading
    assert "brief key" not in screen
    # Reading shows the screen and the menu again.
    again = printed[asked + len(RUN_QUESTION):]
    assert f"{unapproved.story_id}: Stub planned story" in again

    assert result.returncode != 0
    assert run_command(unapproved, cwd) in printed[printed.rindex(RUN_QUESTION):]
    assert state_of(unapproved) == before


def test_planning_leaves_its_record_beside_the_worktree_and_out_of_every_tree(
        tmp_path: Path):
    """The record names the workflow the session was rendered against, sits in
    the worktree's own git directory, and is in no working tree."""
    unapproved = leave_unapproved(tmp_path)
    record = planning_record(unapproved.worktree)

    held = json.loads(record.read_text(encoding="utf-8"))
    # The session id l5-plan generates afresh for every session, since
    # story-268: read off the record and held to being a UUID, so every other
    # field is still compared whole.
    uuid.UUID(held.pop(plan_approval.SESSION_ID))
    # Who started the session, since story-291: no identity was given here, so
    # the target's git identity, read from git, with git as its source.
    assert held.pop(plan_approval.STARTED_BY) == \
        requester.git_identity(unapproved.worktree)
    assert held.pop(plan_approval.STARTED_BY_SOURCE) == requester.GIT
    assert held == {"workflow": PLANNED_WORKFLOW}
    assert plan_approval.PLANNING_RECORD not in json.dumps(
        sorted(files_under(unapproved.worktree)))
    assert plan_approval.PLANNING_RECORD not in unapproved.worktree_git(
        "status", "--porcelain", "-uall", "--ignored").stdout
    # The control: the same listing does name a file that is in the tree.
    assert unapproved.relative in files_under(unapproved.worktree)


# --------------------------------------------------------------------------
# Nothing changes without an approval
# --------------------------------------------------------------------------


def test_with_no_terminal_the_run_refuses_names_the_plan_and_changes_nothing(
        tmp_path: Path):
    """Refused before asking, naming where the plan is and the command that
    approves it; the control is the same fixture given a terminal and y."""
    unapproved = leave_unapproved(tmp_path)
    before = state_of(unapproved)

    result = run(unapproved, None)

    assert result.returncode != 0
    assert RUN_QUESTION not in result.stdout
    assert str(unapproved.path) in result.stderr
    assert run_command(unapproved) in result.stderr
    assert UNDEFINED_STAGE not in result.stderr
    assert state_of(unapproved) == before

    approved = run(unapproved, APPROVES)
    assert RUN_QUESTION in approved.stdout, approved.stdout + approved.stderr
    after = state_of(unapproved)
    assert after["worktree head"] != before["worktree head"]
    assert after["remote refs"] != before["remote refs"]


@pytest.mark.parametrize(
    "reply, asked",
    [(REJECTS, 1), ("later\n", 2), (conftest.APPROVES, 2), (END_OF_INPUT, 1)],
    ids=["reject", "another word", "approve and exit", "end of input"])
def test_any_other_answer_changes_nothing_and_says_how_to_approve_later(
        tmp_path: Path, reply: str, asked: int):
    """Reject and the end of input end it at once; an answer naming no choice
    on offer — the approve-and-exit number among them, which this menu does
    not offer — asks again and then meets the end of input."""
    unapproved = leave_unapproved(tmp_path)
    before = state_of(unapproved)

    result = run(unapproved, reply)

    assert result.stdout.count(RUN_QUESTION) == asked
    assert result.returncode != 0
    after_the_question = result.stdout[result.stdout.index(RUN_QUESTION):]
    assert run_command(unapproved) in after_the_question
    assert str(unapproved.worktree) in after_the_question
    assert UNDEFINED_STAGE not in result.stderr
    assert state_of(unapproved) == before


# --------------------------------------------------------------------------
# What refuses before the question
# --------------------------------------------------------------------------


UNRESOLVABLE_BASE = "xyzzy-no-such-base"
CARRIED_SUBJECT = "work the story branch carries of its own"


def a_commit_off_the_base(unapproved: Unapproved) -> str:
    planning = unapproved.planning
    made = planning.git("commit-tree", "HEAD^{tree}", "-p", "HEAD",
                        "-m", CARRIED_SUBJECT)
    assert made.returncode == 0, made.stderr
    return made.stdout.strip()


def nothing_wrong(unapproved, tmp_path):
    return [], None


def a_base_that_does_not_resolve(unapproved, tmp_path):
    return ["--base", UNRESOLVABLE_BASE], UNRESOLVABLE_BASE


def a_base_ahead_of_its_remote(unapproved, tmp_path):
    planning = unapproved.planning
    (planning.root / "unpushed.txt").write_text("not on origin\n", encoding="utf-8")
    planning.git("add", "unpushed.txt")
    assert planning.git("commit", "-q", "-m", "a commit origin lacks").returncode == 0
    return [], "ahead"


def an_unreachable_remote(unapproved, tmp_path):
    gone = tmp_path / "a-remote-that-is-not-there.git"
    assert unapproved.planning.git("remote", "set-url", "origin",
                                   str(gone)).returncode == 0
    return [], gone.name


def a_story_branch_carrying_a_commit_here(unapproved, tmp_path):
    sha = a_commit_off_the_base(unapproved)
    assert unapproved.planning.git("branch", unapproved.branch, sha).returncode == 0
    return [], CARRIED_SUBJECT


def a_story_branch_carrying_a_commit_on_the_remote(unapproved, tmp_path):
    sha = a_commit_off_the_base(unapproved)
    assert unapproved.planning.git(
        "push", "-q", "-f", "origin", f"{sha}:refs/heads/{unapproved.branch}"
    ).returncode == 0
    return [], CARRIED_SUBJECT


def another_change_in_the_planning_worktree(unapproved, tmp_path):
    (unapproved.worktree / "README.md").write_text(
        "changed beside the plan\n", encoding="utf-8")
    return [], "README.md"


def an_unreadable_planning_record(unapproved, tmp_path):
    planning_record(unapproved.worktree).write_text(
        "{ this is not json\n", encoding="utf-8")
    return [], plan_approval.PLANNING_RECORD


def an_invalid_planning_record(unapproved, tmp_path):
    planning_record(unapproved.worktree).write_text(
        json.dumps({brief_key_field.FIELD: "a key and no workflow"}),
        encoding="utf-8")
    return [], plan_approval.PLANNING_RECORD


BREAKAGES = {
    "nothing wrong": nothing_wrong,
    "a base that does not resolve": a_base_that_does_not_resolve,
    "a base ahead of its remote": a_base_ahead_of_its_remote,
    "an unreachable remote": an_unreachable_remote,
    "the story branch carrying a commit here": a_story_branch_carrying_a_commit_here,
    "the story branch carrying a commit on the remote":
        a_story_branch_carrying_a_commit_on_the_remote,
    "another change in the planning worktree": another_change_in_the_planning_worktree,
    "an unreadable planning record": an_unreadable_planning_record,
    "an invalid planning record": an_invalid_planning_record,
}


@pytest.mark.parametrize("breakage", sorted(BREAKAGES))
def test_the_run_refuses_before_asking_and_names_what_it_found(
        tmp_path: Path, breakage: str):
    """Each breakage is the only difference from the row with nothing wrong,
    where the question is asked; the reply rejects wherever it is read."""
    unapproved = leave_unapproved(tmp_path)
    args, found = BREAKAGES[breakage](unapproved, tmp_path)
    before = state_of(unapproved)

    result = run(unapproved, REJECTS, *args)

    assert result.returncode != 0
    assert UNDEFINED_STAGE not in result.stderr
    assert state_of(unapproved) == before
    if found is None:
        assert RUN_QUESTION in result.stdout, result.stdout + result.stderr
    else:
        assert RUN_QUESTION not in result.stdout, result.stdout
        assert found in result.stderr, result.stderr


def test_the_planning_lock_held_on_a_waiting_plan_holds_the_run_off(tmp_path: Path):
    """The counterpart on every system of the case below, which holds the
    lock through a live session on a pty: here the lock a planning session
    holds is taken by this process, through the same call planning takes it
    by, on the worktree a rejected session left its plan in. The run is
    refused naming the worktree and asks nothing; once the lock is released,
    the same run asks."""
    unapproved = leave_unapproved(tmp_path)
    lock = plan_approval.take_planning_lock(unapproved.worktree)
    assert lock.handle is not None, lock.problem
    try:
        held = run(unapproved, REJECTS)
        assert held.returncode != 0
        assert RUN_QUESTION not in held.stdout, held.stdout
        assert str(unapproved.worktree.resolve()) in held.stderr, held.stderr
    finally:
        lock.release()

    released = run(unapproved, REJECTS)
    assert RUN_QUESTION in released.stdout, released.stdout + released.stderr


# A live session is held open on a pty, which no test can hand a child on
# Windows. There the run refused by the lock a planning session takes, and the
# same run asking once it is let go, are checked through the same call
# planning takes it by; the lock l5-plan's own session holds is checked
# refusing a second taker until the session lets it go; and a live session
# held open at the stand-in terminal is checked refusing l5-run while it is
# open, and letting it go once the session is stopped there.
@conftest.skipped_on_windows(
    "tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py"
    "::test_the_planning_lock_held_on_a_waiting_plan_holds_the_run_off",
    "tests/test_the_planning_lock_is_released_before_its_worktree_is_removed.py"
    "::test_a_discarded_session_lets_go_of_its_lock_before_its_worktree_is_removed",
    "tests/test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to.py"
    "::test_while_a_session_runs_at_a_stand_in_terminal_a_run_or_a_resume_waits_for_its_end")
def test_a_planning_session_still_open_holds_the_run_off(tmp_path: Path):
    """The session's lock refuses the run; once the session is gone, the same
    run asks."""
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    relative = stories_relative(planning, story_id)
    master, slave = os.openpty()
    session = subprocess.Popen(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
         "a story request"],
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes((relative, artifact(story_id))),
                         L5_STUB_SLEEP=600),
        stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    try:
        wait_for_the_pty_to_say(master, "stub sleeping")
        worktree = planning_worktree(planning, story_id)
        assert (worktree / relative).is_file()

        held = run_l5_run(planning, story_id, REJECTS)
        assert held.returncode != 0
        assert RUN_QUESTION not in held.stdout, held.stdout
        assert str(worktree.resolve()) in held.stderr, held.stderr
    finally:
        os.killpg(os.getpgid(session.pid), signal.SIGKILL)
        drain(session, master)

    released = run_l5_run(planning, story_id, REJECTS)
    assert RUN_QUESTION in released.stdout, released.stdout + released.stderr


def planning_worktree(planning: Planning, story_id: str) -> Path:
    """The planning worktree for `story_id`, by the one derivation of it."""
    config = harness_config.load_config(planning.root)
    return worktrees.worktree_path(
        planning.root, config, story_coordinator.story_branch(config, story_id))


# --------------------------------------------------------------------------
# An approval, and the run it starts
# --------------------------------------------------------------------------


@pytest.mark.parametrize("where", TREES)
def test_approval_places_the_plan_on_the_moved_base_pushes_it_and_starts_the_run(
        tmp_path: Path, where: str):
    """The base moved after the worktree was cut and the remote story branch
    still points at the old base; on y the plan lands on the new tip."""
    unapproved = leave_unapproved(tmp_path)
    planning = unapproved.planning
    old_base = planning.head()
    remote_branch = f"refs/heads/{unapproved.branch}"
    assert remote_refs(planning.remote)[remote_branch] == old_base
    new_base = move_the_base(planning, "moved.txt")
    cwd = tree_of(unapproved, where)

    result = run(unapproved, APPROVES, cwd=cwd)

    assert result.stdout.count(RUN_QUESTION) == 1, result.stdout + result.stderr
    tip = remote_refs(planning.remote)[remote_branch]
    assert remote_revision(planning, f"{tip}~2") == new_base
    commits = commits_between(planning.remote, new_base, tip)
    assert [paths for _, paths in commits] == [
        [unapproved.relative], conferring_paths(planning, unapproved.story_id)]
    assert commits[0][0].startswith(f"Plan {unapproved.story_id}:")

    # The worktree stands on the story branch at what was pushed, clean.
    assert unapproved.worktree_git("symbolic-ref", "-q", "HEAD").stdout.strip() \
        == remote_branch
    assert unapproved.worktree_git("rev-parse", "HEAD").stdout.strip() == tip
    assert unapproved.worktree_git("status", "--porcelain", "-uall").stdout == ""

    # The run started there: it read the committed plan and resolved its
    # mandate before refusing the stage, and the tree it resolves is the
    # worktree that stands on the branch.
    assert UNDEFINED_STAGE in result.stderr, result.stderr
    run_root = story_coordinator.resolve_run_root(
        cwd, unapproved.config(), unapproved.branch)
    assert run_root.path.resolve() == unapproved.worktree.resolve()
    assert not run_root.create

    # The developer's checkout is where it was.
    assert planning.head() == new_base
    assert planning.status() == ""

    committed = subprocess.run(
        ["git", "-C", str(planning.remote), "show", f"{tip}:{unapproved.relative}"],
        capture_output=True, text=True, check=True).stdout
    assert mandate_of(committed)["recorded_by"] == AT_RUN_TIME

    # A later run finds nothing waiting and goes straight to the run, with no
    # terminal to ask at, as a committed plan always did.
    later = run(unapproved, None, cwd=cwd)
    assert UNDEFINED_STAGE in later.stderr, later.stderr
    assert RUN_QUESTION not in later.stdout


def test_an_approval_at_run_time_leaves_what_an_approval_at_planning_leaves(
        tmp_path: Path):
    """The same plan approved once at each place, in two targets built alike:
    the same commits and subjects, the same artifact and the same conferring
    record apart from the mandate's time and the process that recorded it."""
    at_planning = a_target(tmp_path / "at-planning")
    story_id = next_reserved_id(at_planning)
    relative = stories_relative(at_planning, story_id)
    session = artifact(story_id)
    approved = run_plan(at_planning, L5_STUB_WRITE=writes((relative, session)))
    assert approved.returncode == 0, approved.stdout + approved.stderr

    unapproved = leave_unapproved(tmp_path / "at-run-time")
    assert unapproved.story_id == story_id and unapproved.text == session
    later = run(unapproved, APPROVES)
    assert later.stdout.count(RUN_QUESTION) == 1, later.stdout + later.stderr

    def landed(planning: Planning):
        tip = f"refs/heads/{planning.planned_branch(story_id)}"
        return (commits_between(planning.remote, "refs/heads/main", tip),
                planning.planned_file(relative, story_id),
                planned_conferring_records(planning, story_id))

    commits_a, text_a, (record_a,) = landed(at_planning)
    commits_b, text_b, (record_b,) = landed(unapproved.planning)

    assert commits_a == commits_b
    assert text_a == session + plan_mandate.block(
        record_a["conferred_by"], record_a["timestamp"], AT_PLANNING)
    assert text_b == session + plan_mandate.block(
        record_b["conferred_by"], record_b["timestamp"], AT_RUN_TIME)
    assert record_a["recorded_by"] == AT_PLANNING
    assert record_b["recorded_by"] == AT_RUN_TIME
    differing = {"timestamp", "recorded_by"}
    assert {k: v for k, v in record_a.items() if k not in differing} \
        == {k: v for k, v in record_b.items() if k not in differing}


# --------------------------------------------------------------------------
# The base the approval refreshes, the remote it asks, and the push it reports
#
# Driven in this process, through `approve_waiting_plan` with a stream standing
# in for the terminal, so a `git` written by `tests/test_branch_base.py` stands
# in for the remote's behaviour on every system and the fetches the approval
# starts are recorded as they are started.
# --------------------------------------------------------------------------


def with_a_gone_upstream(unapproved: Unapproved) -> None:
    """Point the base's upstream at a branch the remote does not carry, so a
    refresh of it fails and says so while everything else the approval does
    with the remote goes on working."""
    assert unapproved.planning.git(
        "config", "branch.main.merge", "refs/heads/gone-from-the-remote"
    ).returncode == 0


def approve_here(unapproved: Unapproved, reply: str,
                 base: str | None = None) -> plan_approval.Outcome:
    return plan_approval.approve_waiting_plan(
        unapproved.story_id, HARNESS_ROOT, unapproved.planning.root,
        base=base, stream=Replies(reply))


def test_the_approval_refreshes_no_base_the_developer_declared(
        tmp_path: Path, monkeypatch, capsys):
    """A base named with `--base` is not refreshed, so a refresh that would
    fail neither refuses the approval nor is mentioned: no fetch is started and
    the question is asked.

    The control is the same waiting plan approved without the flag, where the
    refresh's fetch is started and its failure refuses the approval before the
    question -- so the declared case's silence is the declaration's doing. The
    reply rejects, so the first approval leaves the plan waiting for the
    second.
    """
    unapproved = leave_unapproved(tmp_path)
    with_a_gone_upstream(unapproved)
    before = state_of(unapproved)

    capsys.readouterr()
    with monkeypatch.context() as watching:
        started = fetches_spawned(watching)
        declared = approve_here(unapproved, REJECTS, base="main")
    printed = capsys.readouterr()

    assert started == []
    assert RUN_QUESTION in printed.out, printed.out + printed.err
    assert REFRESH_FAILED not in printed.out + printed.err
    assert declared == plan_approval.Outcome(False, 1)
    assert state_of(unapproved) == before

    with monkeypatch.context() as watching:
        also_started = fetches_spawned(watching)
        undeclared = approve_here(unapproved, REJECTS)
    printed = capsys.readouterr()

    assert also_started != []
    assert undeclared.go_on is False
    assert RUN_QUESTION not in printed.out, printed.out
    assert REFRESH_FAILED in printed.out + printed.err, printed.err


#: What the remote says when the read-back of a push cannot be made. Unlike
#: anything the harness would compose, so finding it in what the approval
#: printed says git's words reached it.
READ_BACK_REFUSED = "fatal-the-remote-would-not-say-where-the-branch-now-is"


def fails_only_the_read_back(said: str) -> str:
    """What a `git ls-remote` stand-in does: the read-back a push makes of the
    remote fails, saying `said`, while the approval's own looks at the remote
    before the question, which each ask with `--heads`, answer as git does."""
    return (
        'case " $* " in\n'
        '  *" --heads "*) ;;\n'
        f'  *) echo "{said}" >&2; exit 7 ;;\n'
        "esac\n"
    )


def test_a_push_whose_remote_could_not_be_read_back_is_unconfirmed_and_starts_no_run(
        tmp_path: Path, monkeypatch, capsys):
    """git pushes the plan and exits zero, and the remote then cannot be read
    back: the push is reported as one that could not be confirmed, carrying
    what git said of the read-back, and is treated as not landed -- no run is
    started -- without claiming the branch did not reach the remote, which it
    did.

    Two controls, each the same waiting plan in a target built alike: a push
    that is read back, where the approval goes on and nothing is said of a
    confirmation; and a push the remote refuses, where the approval says it
    could not push -- the claim the unconfirmed report may not make.
    """
    unapproved = leave_unapproved(tmp_path / "unconfirmed")
    planning = unapproved.planning
    branch_ref = f"refs/heads/{unapproved.branch}"
    # Where the remote story branch stands before the approval: on the base.
    base = remote_refs(planning.remote)[branch_ref]

    capsys.readouterr()
    with monkeypatch.context() as unread:
        on_path(unread, git_that(tmp_path / "read-back-fails",
                                 fails_only_the_read_back(READ_BACK_REFUSED),
                                 act="ls-remote"))
        outcome = approve_here(unapproved, APPROVES)
    printed = capsys.readouterr().out

    assert outcome == plan_approval.Outcome(False, 1), printed
    tip = unapproved.worktree_git("rev-parse", "HEAD").stdout.strip()
    # The approval committed the plan, so the worktree's HEAD left the base,
    # and the remote holding that tip is the push landing rather than a
    # branch that never moved.
    assert tip != base, printed
    assert remote_refs(planning.remote)[branch_ref] == tip, \
        "the push itself was meant to land"
    assert READ_BACK_REFUSED in printed, printed
    assert "could not be confirmed" in printed, printed
    assert "started no run" in printed, printed

    landed = leave_unapproved(tmp_path / "landed")
    capsys.readouterr()
    assert approve_here(landed, APPROVES) == plan_approval.Outcome(True)
    landed_printed = capsys.readouterr().out
    assert "could not be confirmed" not in landed_printed, landed_printed
    assert remote_refs(landed.planning.remote)[f"refs/heads/{landed.branch}"] \
        == landed.worktree_git("rev-parse", "HEAD").stdout.strip()

    refused = leave_unapproved(tmp_path / "refused")
    refuse_updates_of(refused.planning.remote, refused.branch)
    capsys.readouterr()
    assert approve_here(refused, APPROVES) == plan_approval.Outcome(False, 1)
    refused_printed = capsys.readouterr().out
    assert "could not push" in refused_printed, refused_printed
    assert "could not be confirmed" not in refused_printed

    assert "could not push" not in printed, printed


def test_the_approval_refuses_a_remote_list_git_could_not_read_as_an_unreachable_remote(
        tmp_path: Path, monkeypatch, capsys):
    """Refused before the question as an unreachable remote is, carrying what
    git said, rather than approved as a plan with no remote to push to.

    The base tracks nothing, so which remote answers for it is asked of git's
    listing of the remotes, and it is declared so the approval reaches the
    reachability check: the refresh, which says the same failure its own way
    (`tests/test_branch_base.py` holds that), is not made for a declared base.

    The controls are the same waiting plan once git lists its remote, and once
    it lists none, where the question is asked each time -- so the refusal is
    the listing's failure, and a repository with no remote is still not
    refused for one.
    """
    planning = make_planning(tmp_path)
    planning.remote = bare_remote(tmp_path, planning)
    unapproved = leave_unapproved(tmp_path, planning=planning)
    before = state_of(unapproved)

    capsys.readouterr()
    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted-approval")
        outcome = approve_here(unapproved, REJECTS, base="main")
    printed = capsys.readouterr()

    assert outcome.go_on is False
    assert RUN_QUESTION not in printed.out, printed.out
    assert REMOTES_UNLISTED in printed.err, printed.err
    assert "could not reach" in printed.err, printed.err
    assert state_of(unapproved) == before

    assert approve_here(unapproved, REJECTS, base="main") \
        == plan_approval.Outcome(False, 1)
    assert RUN_QUESTION in capsys.readouterr().out

    assert planning.git("remote", "remove", "origin").returncode == 0
    assert approve_here(unapproved, REJECTS, base="main") \
        == plan_approval.Outcome(False, 1)
    listed_none = capsys.readouterr()
    assert RUN_QUESTION in listed_none.out, listed_none.out + listed_none.err
    assert "could not reach" not in listed_none.err


# --------------------------------------------------------------------------
# A plan staged in its worktree rather than left untracked
# --------------------------------------------------------------------------


def worktree_status(unapproved: Unapproved) -> str:
    return unapproved.worktree_git("status", "--porcelain", "-uall").stdout


def stage_the_plan(unapproved: Unapproved) -> None:
    """`git add` the session's artifact in the planning worktree and commit
    nothing, as a developer staging a repaired plan by hand leaves it."""
    assert f"?? {unapproved.relative}" in worktree_status(unapproved)
    assert unapproved.worktree_git("add", "--", unapproved.relative).returncode == 0
    assert f"A  {unapproved.relative}" in worktree_status(unapproved)


def test_a_plan_staged_in_its_worktree_is_offered_as_an_untracked_one_is(
        tmp_path: Path):
    """Staged and uncommitted, after the base moved: with no terminal the run
    refuses naming the plan and the command that approves it, and from a
    terminal it asks and on y places the plan on the new tip and pushes it."""
    unapproved = leave_unapproved(tmp_path)
    planning = unapproved.planning
    stage_the_plan(unapproved)
    remote_branch = f"refs/heads/{unapproved.branch}"
    new_base = move_the_base(planning, "moved.txt")
    before = state_of(unapproved)

    refused = run(unapproved, None)

    assert refused.returncode != 0
    assert RUN_QUESTION not in refused.stdout
    assert str(unapproved.path) in refused.stderr, refused.stderr
    assert run_command(unapproved) in refused.stderr
    assert UNDEFINED_STAGE not in refused.stderr
    assert state_of(unapproved) == before

    # The control for each absence above: the same fixture, given a terminal
    # and y, is asked, changes what was read, and starts the run.
    approved = run(unapproved, APPROVES)

    assert approved.stdout.count(RUN_QUESTION) == 1, approved.stdout + approved.stderr
    after = state_of(unapproved)
    assert after["worktree head"] != before["worktree head"]
    assert after["remote refs"] != before["remote refs"]
    tip = remote_refs(planning.remote)[remote_branch]
    assert remote_revision(planning, f"{tip}~2") == new_base
    commits = commits_between(planning.remote, new_base, tip)
    assert [paths for _, paths in commits] == [
        [unapproved.relative], conferring_paths(planning, unapproved.story_id)]
    assert commits[0][0] == plan_commit.commit_subject([unapproved.path], HARNESS_ROOT)
    assert unapproved.worktree_git("symbolic-ref", "-q", "HEAD").stdout.strip() \
        == remote_branch
    assert unapproved.worktree_git("rev-parse", "HEAD").stdout.strip() == tip
    # Empty, where stage_the_plan read the staged artifact in the same listing.
    assert worktree_status(unapproved) == ""
    assert UNDEFINED_STAGE in approved.stderr, approved.stderr


#: What the hook below says when it refuses, so its refusal is told apart from
#: any other reason a commit could fail.
HOOK_REFUSAL = "the pre-commit hook refuses a staged story artifact"


def refuse_commits_of_story_artifacts(planning: Planning, hooks: Path) -> Path:
    """Install a pre-commit hook refusing any commit that stages a path under
    the stories directory, and return it.

    The hooks directory is named in the target's own configuration, so a hooks
    path in the developer's global configuration neither hides this hook nor
    adds one of its own. It is outside the target, so no tree holds it.
    """
    prefix = planning.stories_dir.relative_to(planning.root).as_posix() + "/"
    hooks.mkdir(parents=True)
    hook = hooks / "pre-commit"
    hook.write_text(
        "#!/bin/sh\n"
        "for path in $(git diff --cached --name-only); do\n"
        "  case \"$path\" in\n"
        f"    {prefix}*) echo \"{HOOK_REFUSAL}: $path\" >&2; exit 1 ;;\n"
        "  esac\n"
        "done\n"
        "exit 0\n",
        encoding="utf-8")
    hook.chmod(0o755)
    assert planning.git("config", "core.hooksPath", str(hooks)).returncode == 0
    return hook


def test_an_artifact_commit_refused_after_the_record_s_leaves_a_branch_the_next_run_names(
        tmp_path: Path):
    """A hook refuses the artifact commit once the conferring record's commit
    has landed, which leaves the artifact staged and the story branch carrying
    a commit of its own. With the hook gone, the next run from a terminal
    refuses before asking and names that commit, which is the state planning
    leaves after the same failure."""
    unapproved = leave_unapproved(tmp_path)
    planning = unapproved.planning
    base = planning.head()
    remote_branch = f"refs/heads/{unapproved.branch}"
    hook = refuse_commits_of_story_artifacts(planning, tmp_path / "hooks")
    initial = state_of(unapproved)

    hooked = run(unapproved, APPROVES)

    assert hooked.stdout.count(RUN_QUESTION) == 1, hooked.stdout + hooked.stderr
    assert hooked.returncode != 0
    assert f"{HOOK_REFUSAL}: {unapproved.relative}" in hooked.stdout, hooked.stdout
    # The conferring record's commit landed on the local story branch, directly
    # on the base; the artifact is staged beside it; and the remote branch is
    # still the reservation at the base.
    assert planning.git("rev-parse", f"{unapproved.branch}~1").stdout.strip() == base
    assert committed_paths(planning.root, unapproved.branch) == conferring_paths(
        planning, unapproved.story_id)
    assert f"A  {unapproved.relative}" in worktree_status(unapproved)
    assert remote_refs(planning.remote)[remote_branch] == base
    carried = planning.subject(unapproved.branch)

    hook.unlink()
    before = state_of(unapproved)
    # The control for "changed nothing" below: the same reading saw the
    # approval above move the worktree and stage the artifact.
    assert before["worktree head"] != initial["worktree head"]
    assert before["worktree status"] != initial["worktree status"]

    later = run(unapproved, REJECTS)

    assert later.returncode != 0
    # Not asked, where the approval above was asked in the same fixture.
    assert RUN_QUESTION not in later.stdout, later.stdout
    assert carried in later.stderr, later.stdout + later.stderr
    assert state_of(unapproved) == before


# --------------------------------------------------------------------------
# Planning's checks, against the base the plan is placed on
# --------------------------------------------------------------------------


#: A creation restriction the shipped workflow declares, read off the
#: workflow, and a file beneath it the plan says reverting would break the
#: suite. Plan time accepts that entry only where the tree holds the file, so
#: whether the plan passes turns on the tree it is checked against.
RESTRICTION = next(
    restriction for restriction in story_coordinator.stage_restrictions(
        conftest.shipped_workflow(HARNESS_ROOT, PLANNED_WORKFLOW)["stages"])
    if restriction.sense == story_coordinator.CREATE_RESTRICTION)
#: A create restriction carries the one path its declaration named for it.
(RESTRICTED_PATH,) = RESTRICTION.paths
FORCED_FILE = f"{RESTRICTED_PATH}test_the_plan_forces.py"


def forcing(story_id: str) -> str:
    return artifact(story_id) + (
        "\ntechnical_plan:\n"
        "  likely_file_changes:\n"
        f"    - file: {FORCED_FILE}\n"
        f"      stage: {RESTRICTION.stage}\n"
        "      reason: the plan expects this\n"
        "      reverting_breaks_the_suite: the change elsewhere forces it\n"
    )


def refusal_naming(stderr: str, path: Path) -> list[str]:
    """The refusal of `path`: the line naming it, each problem beneath it, and
    the line that closes it."""
    lines = stderr.splitlines()
    start = next(index for index, line in enumerate(lines)
                 if line.startswith(str(path)))
    end = start + 1
    while end < len(lines) and lines[end].startswith("  - "):
        end += 1
    assert end > start + 1, stderr
    return lines[start:end + 1]


def the_plan_and_its_one_block(committed: str, text: str, block: str) -> bool:
    """Whether `committed` is the plan's own `text` and then `block`, with
    nothing between them but blank lines.

    Blank lines rather than exactly one, because every discard keeps the
    separator that stood ahead of the block it removed, which is what
    `tests/test_the_approval_is_observed.py` holds the strip to, and a plan
    refused at planning and again at run time has had a block discarded twice
    by the time it is committed.
    """
    if len(committed) < len(text) + len(block):
        return False
    if not (committed.startswith(text) and committed.endswith(block)):
        return False
    return set(committed[len(text):len(committed) - len(block)]) <= {"\n"}


def test_a_plan_planning_approved_and_refused_is_refused_alike_and_approved_once_repaired(
        tmp_path: Path):
    """Approved at planning and refused by its checks, so stamped and never
    committed. The run shows the block, refuses it in planning's words while
    nothing is repaired, and approves it once the base it is placed on holds
    what the plan needs, replacing the block with its own."""
    unapproved = leave_unapproved(tmp_path, forcing, reply=conftest.APPROVES)
    planning = unapproved.planning
    assert plan_mandate.carries_a_mandate(unapproved.path.read_text(encoding="utf-8"))
    assert not history_log(unapproved.worktree, unapproved.story_id).exists()
    at_planning = refusal_naming(unapproved.planned.stderr, unapproved.path)
    assert FORCED_FILE in "\n".join(at_planning)
    refs = remote_refs(planning.remote)

    refused = run(unapproved, APPROVES)

    printed = refused.stdout
    asked = printed.index(RUN_QUESTION)
    notice = line_holding(printed[:asked], f"carries a {plan_mandate.MANDATE_KEY} block")
    assert "discards" in notice
    assert refusal_naming(refused.stderr, unapproved.path) == at_planning
    assert refused.returncode != 0
    assert UNDEFINED_STAGE not in refused.stderr
    assert remote_refs(planning.remote) == refs
    assert not history_log(unapproved.worktree, unapproved.story_id).exists()
    assert unapproved.worktree_git("symbolic-ref", "-q", "HEAD").stdout.strip() \
        == f"refs/heads/{unapproved.branch}"
    assert f"?? {unapproved.relative}" in unapproved.worktree_git(
        "status", "--porcelain", "-uall").stdout
    # What the repaired approval is handed, block and all, and so what the
    # controls below build "kept the earlier block" from.
    earlier = unapproved.path.read_text(encoding="utf-8")
    assert plan_mandate.carries_a_mandate(earlier)

    new_base = move_the_base(planning, FORCED_FILE, "# the file the plan forces\n")
    repaired = run(unapproved, APPROVES)

    assert repaired.stdout.count(RUN_QUESTION) == 1, repaired.stdout + repaired.stderr
    assert UNDEFINED_STAGE in repaired.stderr, repaired.stderr
    tip = remote_refs(planning.remote)[f"refs/heads/{unapproved.branch}"]
    assert remote_revision(planning, f"{tip}~2") == new_base
    (record,) = planned_conferring_records(planning, unapproved.story_id)
    assert record["recorded_by"] == AT_RUN_TIME
    assert record["discarded_session_block"] is True
    composed = plan_mandate.block(
        record["conferred_by"], record["timestamp"], AT_RUN_TIME)
    committed = planning.planned_file(unapproved.relative, unapproved.story_id)
    assert the_plan_and_its_one_block(committed, unapproved.text, composed), \
        committed
    # The control for "nothing between but blank lines", which is an absence:
    # the same check, over the committed text with each thing it must not hold
    # put back into it, reports every one.
    assert not the_plan_and_its_one_block(
        earlier + composed, unapproved.text, composed), "kept the earlier block"
    assert not the_plan_and_its_one_block(
        committed + composed, unapproved.text, composed), "a second block"
    assert not the_plan_and_its_one_block(
        unapproved.text + "\nnotes: a line nothing wrote\n" + composed,
        unapproved.text, composed), "other text between the plan and its block"
    assert not the_plan_and_its_one_block(
        committed.replace(unapproved.story_id, f"{unapproved.story_id}0", 1),
        unapproved.text, composed), "the plan's own text changed"
    assert not the_plan_and_its_one_block(
        committed, unapproved.text, plan_mandate.block(
            record["conferred_by"], record["timestamp"], AT_PLANNING)), \
        "a block this approval did not compose"
    assert history_log(unapproved.worktree, unapproved.story_id).exists()


def declaring(workflow: str, key: str | None = None):
    def text_for(story_id: str) -> str:
        text = artifact(story_id).replace(
            "  description: |", f"  workflow: {workflow}\n  description: |", 1)
        if key is not None:
            text += f"\n{brief_key_field.FIELD}: {key}\n"
        return text
    return text_for


ANOTHER_WORKFLOW = next(name for name in harness_config.workflow_names(HARNESS_ROOT)
                        if name != PLANNED_WORKFLOW)


def test_the_plan_is_checked_against_the_workflow_the_planning_record_names(
        tmp_path: Path):
    """A record naming another workflow than the plan declares refuses it, and
    the screen said which workflow and why; a record naming the plan's own
    lets the same plan through on the next run."""
    unapproved = leave_unapproved(tmp_path, declaring(PLANNED_WORKFLOW))
    record = planning_record(unapproved.worktree)
    record.write_text(json.dumps({"workflow": ANOTHER_WORKFLOW}), encoding="utf-8")
    refs = remote_refs(unapproved.planning.remote)

    refused = run(unapproved, conftest.READS + APPROVES)

    assert ANOTHER_WORKFLOW in read_in(refused)
    assert ANOTHER_WORKFLOW in "\n".join(refusal_naming(refused.stderr, unapproved.path))
    assert refused.returncode != 0
    assert UNDEFINED_STAGE not in refused.stderr
    assert remote_refs(unapproved.planning.remote) == refs

    record.write_text(json.dumps({"workflow": PLANNED_WORKFLOW}), encoding="utf-8")
    passed = run(unapproved, APPROVES)
    assert UNDEFINED_STAGE in passed.stderr, passed.stdout + passed.stderr
    assert remote_refs(unapproved.planning.remote) != refs


CARRIED_KEY = "xyzzy-the-key-the-plan-carries"


def test_with_no_planning_record_the_plan_s_own_workflow_and_key_are_used(
        tmp_path: Path):
    """The full view says so, and the approval proceeds on that basis,
    keeping the key the artifact carries."""
    unapproved = leave_unapproved(tmp_path, declaring(PLANNED_WORKFLOW, CARRIED_KEY))
    planning_record(unapproved.worktree).unlink()

    result = run(unapproved, conftest.READS + APPROVES)

    screen = read_in(result)
    assert "no planning record" in line_holding(screen, f"workflow {PLANNED_WORKFLOW}")
    assert CARRIED_KEY in screen
    assert UNDEFINED_STAGE in result.stderr, result.stdout + result.stderr
    committed = unapproved.planning.planned_file(unapproved.relative,
                                                 unapproved.story_id)
    assert committed.count(f"{brief_key_field.FIELD}: {CARRIED_KEY}\n") == 1
    assert mandate_of(committed)["recorded_by"] == AT_RUN_TIME


# --------------------------------------------------------------------------
# The brief key the planning record names, and the item it is published onto
# --------------------------------------------------------------------------


#: A key the artifact carries of its own, which is not the one the brief was
#: fetched under.
OWN_KEY = "https://tracker.invalid/issues/23"


def brief_planned_and_unapproved(tmp_path: Path, harness: Path,
                                 carrying: str | None = None, then: str = ""):
    """A brief-driven session whose approval was rejected, and its story id.

    `then` is what the target's recording item command runs once it has
    recorded a question, as `a_publishing_target` takes it."""
    session = a_publishing_target(tmp_path, "publishes", then=then)
    planning = session.planning
    story_id = next_reserved_id(planning)
    text = story_text(ADDING["name"], story_id=story_id, mandate=False)
    if carrying is not None:
        text += f"\n{brief_key_field.FIELD}: {carrying}\n"
    status, output = plan_on_a_terminal(
        planning, harness, "--brief", KEY,
        reply=CONFIRMS + REJECTS.encode(),
        L5_STUB_WRITE=writes((stories_relative(planning, story_id), text)))
    assert status == 1, output
    return session, story_id, kept_worktree_in(output)


def test_the_key_the_planning_record_names_is_carried_and_published(
        tmp_path: Path, planning_harness: Path):
    session, story_id, worktree = brief_planned_and_unapproved(
        tmp_path, planning_harness)
    planning = session.planning
    held = json.loads(planning_record(worktree).read_text(encoding="utf-8"))
    uuid.UUID(held.pop(plan_approval.SESSION_ID))
    # Who started the session, since story-291: the target's git identity,
    # with git as its source, because no identity was given.
    assert held.pop(plan_approval.STARTED_BY) == requester.git_identity(worktree)
    assert held.pop(plan_approval.STARTED_BY_SOURCE) == requester.GIT
    assert held == {"workflow": ADDING["name"], brief_key_field.FIELD: KEY}

    result = run_l5_run(planning, story_id, conftest.READS + APPROVES,
                        script=planning_harness / "scripts" / "l5-run")

    screen = read_in(result)
    assert KEY in screen, result.stdout + result.stderr
    committed = planning.planned_file(stories_relative(planning, story_id), story_id)
    assert f"{brief_key_field.FIELD}: {KEY}\n" in committed
    question = one_publish(session.questions)
    assert question["environment_key"] == KEY
    assert the_document_question(question["document"]) == {
        "key": KEY,
        "story_id": story_id,
        "document": item_update.projection(story_id, committed),
    }
    # Since story-307 the move to planned is a question of its own. The
    # session wrote the id it reserved, so the move to planning it sent as it
    # opened names the same story.
    assert moves_of(session.questions, story_id) == sorted(
        [item_update.PLANNING, item_update.PLANNED])


def moves_of(questions: Path, story_id: str) -> list[str]:
    """The statuses `story_id`'s item was moved to, sorted — the order the
    recording command's files are read in is not the order they were asked —
    each move having named the brief's key."""
    moves = status_moves_asked(questions, story_id)
    assert all(one["key"] == KEY and set(one) == {"key", "story_id", "status"}
               for one in moves), moves
    return sorted(one["status"] for one in moves)


def test_a_document_the_command_refuses_at_a_run_still_leaves_the_move_to_planned_asked(
        tmp_path: Path, planning_harness: Path):
    """The run-time approval asks the move to planned whatever the publish
    answered: a command refusing every document question and answering every
    status one leaves the item moved to planned, and the run-time approval
    says both outcomes. The document question the same command recorded, and
    the refusal's own line, are the control that the publish did fail."""
    session, story_id, _ = brief_planned_and_unapproved(
        tmp_path, planning_harness, then=REFUSES_A_DOCUMENT)
    planning = session.planning

    result = run_l5_run(planning, story_id, conftest.READS + APPROVES,
                        script=planning_harness / "scripts" / "l5-run")

    said = result.stdout + result.stderr
    the_document_question(one_publish(session.questions)["document"])
    assert moves_of(session.questions, story_id) == sorted(
        [item_update.PLANNING, item_update.PLANNED])
    # Each line names the story brief-first, its number in parentheses, which
    # the plan's own text, shown on the screen, never does.
    naming = [line for line in said.splitlines() if f"({story_id})" in line]
    refused = [line for line in naming if REFUSES_A_DOCUMENT_SAYING in line]
    assert len(refused) == 1, said
    told = [line for line in naming if REFUSES_A_DOCUMENT_SAYING not in line
            and re.search(rf"\b{re.escape(item_update.PLANNED)}\b", line)]
    assert len(told) == 1, said


def test_a_key_the_artifact_already_carries_is_kept_and_published_instead(
        tmp_path: Path, planning_harness: Path):
    session, story_id, _ = brief_planned_and_unapproved(
        tmp_path, planning_harness, carrying=OWN_KEY)
    planning = session.planning

    result = run_l5_run(planning, story_id, conftest.READS + APPROVES,
                        script=planning_harness / "scripts" / "l5-run")

    screen = read_in(result)
    # The full view names the story by OWN_KEY too, so the key line is found by
    # what it says about the key.
    key_line = line_holding(screen, f"brief key {OWN_KEY}")
    assert KEY in key_line, key_line
    committed = planning.planned_file(stories_relative(planning, story_id), story_id)
    assert f"{brief_key_field.FIELD}: {OWN_KEY}\n" in committed
    assert f"{brief_key_field.FIELD}: {KEY}\n" not in committed
    question = one_publish(session.questions)
    assert question["document"]["key"] == OWN_KEY
    assert question["environment_key"] == OWN_KEY


# --------------------------------------------------------------------------
# What a push that did not land leaves untold, and how it catches up
# --------------------------------------------------------------------------


#: The status scope the target below names: its own value.
ITEMS_SCOPE = "xyzzy-approval-status"


@dataclass
class OnATracker:
    """A plan left unapproved whose key names an item on the fake `glab`, by
    its address, and the environment a process asking that tracker is given."""

    unapproved: Unapproved
    environment: dict
    ledger: Path
    key: str
    number: int

    def item(self) -> dict:
        """The item as the fake holds it now."""
        return conftest.glab_issue(self.ledger, self.number)

    def hears(self) -> str:
        """How the board catches up with this story once its branch is on the
        remote, in the sentence the coordinator composes for a plan."""
        return story_coordinator.board_hears_through_reconcile(
            self.unapproved.config(), self.unapproved.branch,
            status=item_update.PLANNED, copy=True)


def with_its_item_on_a_tracker(tmp_path: Path) -> OnATracker:
    """A plan waiting for a run-time approval in a target naming the GitLab
    adapter, its item in the planning column, where the session that planned
    it left it."""
    environment, ledger = conftest.fake_glab(tmp_path)
    planning_column = gitlab_tracker.ADAPTER.defaults()[
        tracker_jobs.MOMENT_COLUMNS[item_update.PLANNING]]
    number = conftest.seed_glab_issue(
        ledger, description="xyzzy: what the brief says",
        labels=[conftest.gitlab_scoped(ITEMS_SCOPE, planning_column)])
    key = conftest.glab_issue_address(number)
    unapproved = leave_unapproved(tmp_path, declaring(PLANNED_WORKFLOW, key))
    config_file = unapproved.planning.root / ".harness" / "config.yaml"
    move_the_base(
        unapproved.planning, ".harness/config.yaml",
        config_file.read_text(encoding="utf-8").rstrip("\n") + "\n"
        + conftest.gitlab_block_text(**{
            conftest.gitlab_setting("project"): conftest.GLAB_REMOTE_PROJECT,
            conftest.gitlab_setting("status_scope"): ITEMS_SCOPE}))
    return OnATracker(unapproved, environment, ledger, key, number)


def the_remote_refuses_the_push(patch, waiting: OnATracker, directory: Path) -> None:
    refuse_updates_of(waiting.unapproved.planning.remote, waiting.unapproved.branch)


def the_push_cannot_be_read_back(patch, waiting: OnATracker, directory: Path) -> None:
    on_path(patch, git_that(directory, fails_only_the_read_back(READ_BACK_REFUSED),
                            act="ls-remote"))


DID_NOT_LAND = {"refused": the_remote_refuses_the_push,
                "not confirmed": the_push_cannot_be_read_back}


@pytest.mark.parametrize("why", list(DID_NOT_LAND))
def test_an_approval_whose_push_did_not_land_says_the_item_was_left_and_how_it_catches_up(
        why, tmp_path: Path, monkeypatch, capsys):
    """One line names the item and the story, says nothing was copied onto it
    and it was not moved to planned, and ends with how it catches up once the
    branch is on the remote; and the tracker was asked nothing.

    The control is the same approval whose push lands, in a target built
    alike: its item is told, and nothing of this is said."""
    waiting = with_its_item_on_a_tracker(tmp_path / "held-back")
    story_id = waiting.unapproved.story_id
    capsys.readouterr()
    with monkeypatch.context() as patch, conftest.glab_environment(waiting.environment):
        DID_NOT_LAND[why](patch, waiting, tmp_path / "a-git-that-does-not-land-it")
        outcome = approve_here(waiting.unapproved, APPROVES)
    printed = capsys.readouterr().out

    assert outcome == plan_approval.Outcome(False, 1), printed
    said = line_holding(printed, waiting.hears())
    left = said[:said.index(waiting.hears())]
    assert waiting.key in left and story_id in left, said
    assert re.search(r"\bcopied\b", left), said
    assert re.search(rf"\bnot\b.*\b{re.escape(item_update.PLANNED)}\b", left), said
    assert conftest.glab_requests(waiting.ledger) == []

    landed = with_its_item_on_a_tracker(tmp_path / "landed")
    with conftest.glab_environment(landed.environment):
        assert approve_here(landed.unapproved, APPROVES) == plan_approval.Outcome(True)
    printed = capsys.readouterr().out
    assert story_coordinator.reconcile_command() not in printed, printed
    assert conftest.glab_requests(landed.ledger, conftest.GLAB_ISSUE_EDIT) != []


def test_an_approval_in_a_repository_with_no_remote_says_the_item_waits_on_nothing(
        tmp_path: Path, capsys):
    """There is no remote for the branch to reach, so the sentence names the
    command and no branch to wait for, as `l5-reconcile --apply` is how a card
    there reaches planned at all."""
    waiting = with_its_item_on_a_tracker(tmp_path)
    planning = waiting.unapproved.planning
    assert planning.git("remote", "remove", "origin").returncode == 0
    capsys.readouterr()

    with conftest.glab_environment(waiting.environment):
        outcome = approve_here(waiting.unapproved, APPROVES, base="main")
    printed = capsys.readouterr().out

    assert outcome == plan_approval.Outcome(False, 1), printed
    at_once = story_coordinator.board_hears_through_reconcile(
        waiting.unapproved.config(), status=item_update.PLANNED, copy=True)
    assert at_once != waiting.hears()
    assert waiting.key in line_holding(printed, at_once)
    assert waiting.hears() not in printed
    assert conftest.glab_requests(waiting.ledger) == []


#: What a tracker that carries the item job is configured with, each a way
#: the harness can reach one.
CARRIES_THE_ITEM_JOB = {
    "a built-in adapter": conftest.gitlab_block(),
    "a configured command": {item_update.COMMAND_KEY: "xyzzy-tells-the-item"},
}


def approved_on_its_branch(tmp_path: Path, key: str | None) -> tuple[Path, Path]:
    """A tree standing on a story's branch with that story's plan in it,
    recording `key` or none: the tree, and the plan."""
    tree = tmp_path / ("recording-a-brief" if key else "recording-none")
    plan = tree / harness_config.stories_dir({}) / "story-417.yaml"
    plan.parent.mkdir(parents=True)
    recorded = f"{brief_key_field.FIELD}: {key}\n" if key else ""
    plan.write_text(f"story:\n  id: story-417\n{recorded}", encoding="utf-8")
    conftest.init_repository(tree)
    subprocess.run(["git", "-C", str(tree), "checkout", "-q", "-b",
                    story_coordinator.story_branch({}, "story-417")], check=True)
    return tree, plan


@pytest.mark.parametrize("carries", list(CARRIES_THE_ITEM_JOB))
def test_only_a_story_whose_item_would_have_been_told_is_spoken_of(
        carries, tmp_path: Path, capsys):
    """Nothing is said of a story recording no brief, nor of any story where
    the tracker carries no item job: an approval would have told neither
    anything. The control is the story recording one under a tracker that
    does."""
    tree, plan = approved_on_its_branch(tmp_path, OWN_KEY)
    untold_tree, untold = approved_on_its_branch(tmp_path, None)
    config = CARRIES_THE_ITEM_JOB[carries]
    capsys.readouterr()

    plan_approval.say_held_back(AT_RUN_TIME, [untold], config, untold_tree)
    assert capsys.readouterr().out == ""
    plan_approval.say_held_back(AT_RUN_TIME, [plan], {}, tree)
    assert capsys.readouterr().out == ""

    plan_approval.say_held_back(AT_RUN_TIME, [plan], config, tree)
    assert OWN_KEY in capsys.readouterr().out


def test_where_the_remotes_could_not_be_listed_the_item_still_waits_on_the_branch(
        tmp_path: Path, monkeypatch, capsys):
    """Git failing to list the remotes is not git answering that there are
    none, so the sentence goes on naming the branch. The control is the same
    tree once git answers that there are none."""
    tree, plan = approved_on_its_branch(tmp_path, OWN_KEY)
    config = CARRIES_THE_ITEM_JOB["a built-in adapter"]
    branch = story_coordinator.story_branch({}, "story-417")
    waits, at_once = (story_coordinator.board_hears_through_reconcile(
        config, named, status=item_update.PLANNED, copy=True) for named in (branch, ""))
    capsys.readouterr()

    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted")
        plan_approval.say_held_back(AT_RUN_TIME, [plan], config, tree)
    assert line_holding(capsys.readouterr().out, waits)

    plan_approval.say_held_back(AT_RUN_TIME, [plan], config, tree)
    printed = capsys.readouterr().out
    assert waits not in printed
    assert line_holding(printed, at_once)


# --------------------------------------------------------------------------
# Interrupts
# --------------------------------------------------------------------------


class Interrupted(Replies):
    """A terminal on which the developer presses Ctrl-C at the first read."""

    def readline(self) -> str:
        self.reads += 1
        raise KeyboardInterrupt


def test_an_interrupt_read_at_the_question_exits_with_the_interrupted_status_and_changes_nothing(
        tmp_path: Path, capsys):
    """The counterpart on every system of the pty case below, which Windows
    cannot drive: the approval at run time is asked on a terminal whose read
    raises the interrupt, as Python raises the one a developer presses there.
    The question was asked; the outcome is the interrupted status; nothing
    changed."""
    unapproved = leave_unapproved(tmp_path)
    before = state_of(unapproved)
    terminal = Interrupted()

    outcome = plan_approval.approve_waiting_plan(
        unapproved.story_id, HARNESS_ROOT, unapproved.planning.root,
        stream=terminal)

    assert outcome == plan_approval.Outcome(False, plan_approval.INTERRUPTED_EXIT_CODE)
    assert terminal.reads == 1
    assert RUN_QUESTION in capsys.readouterr().out
    assert state_of(unapproved) == before

    # Control: the same question answered with an approval does change what
    # the reading above compares, so "nothing changed" is the interrupt's doing.
    plan_approval.approve_waiting_plan(
        unapproved.story_id, HARNESS_ROOT, unapproved.planning.root,
        stream=Replies(APPROVES))
    assert state_of(unapproved) != before


def test_l5_run_interrupted_at_its_first_answer_exits_with_the_interrupted_status_and_changes_nothing(
        tmp_path: Path):
    """The counterpart on every system of the pty case below, through the real
    `l5-run`: started at `conftest.run_at_a_terminal`'s terminal, with the
    interrupt raised from the read of its first answer, as Python raises the
    one a developer presses there. The question was asked; the run exits with
    the interrupted status; nothing changed. The control is the same run at
    the same terminal answered with an approval, which does change what the
    reading compares, so "nothing changed" is the interrupt's doing."""
    unapproved = leave_unapproved(tmp_path / "interrupted")
    before = state_of(unapproved)

    result = run_interrupted(
        [sys.executable, str(L5_RUN), "--story", unapproved.story_id,
         "--stage", UNDEFINED_STAGE],
        AT_THE_FIRST_ANSWER, directory=tmp_path, cwd=unapproved.planning.root,
        env=unapproved.planning.env(), capture_output=True, text=True)

    said = result.stdout + result.stderr
    assert result.returncode == plan_approval.INTERRUPTED_EXIT_CODE, said
    assert RUN_QUESTION in result.stdout, said
    assert state_of(unapproved) == before

    approved = run(unapproved, APPROVES)
    assert RUN_QUESTION in approved.stdout, approved.stdout + approved.stderr
    assert state_of(unapproved) != before


@conftest.skipped_on_windows(
    "tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py"
    "::test_l5_run_interrupted_at_its_first_answer_exits_with_the_interrupted_status_and_changes_nothing")
def test_an_interrupt_at_the_question_exits_with_the_interrupted_status_and_changes_nothing(
        tmp_path: Path):
    """Nothing is in the terminal before the signal, so the run waits at the
    question; the question being printed is the run saying it is there.

    Started through the same helper the planning script's interrupt cases use,
    so the run has SIGINT at its default however this suite was launched, and
    interrupted through the helper they use too, whose empty answer behind the
    signal is what lets a signal landing just before the run starts reading
    be acted on. That answer asks again and chooses nothing."""
    unapproved = leave_unapproved(tmp_path)
    before = state_of(unapproved)
    process, master = start_on_a_pty(
        [sys.executable, str(L5_RUN), "--story", unapproved.story_id,
         "--stage", UNDEFINED_STAGE],
        cwd=unapproved.planning.root, env=unapproved.planning.env())

    heard = wait_for_the_pty_to_say(master, RUN_QUESTION)
    interrupt_at_the_question(process, master)
    status, output = drain(process, master)

    assert status == plan_approval.INTERRUPTED_EXIT_CODE, heard + output
    assert state_of(unapproved) == before


def test_an_interrupt_during_the_acts_exits_with_the_interrupted_status_and_undoes_nothing(
        tmp_path: Path, monkeypatch, capsys):
    """Interrupted at the push, after both commits: they stay on the local
    branch, nothing reaches the remote, and no run is started."""
    unapproved = leave_unapproved(tmp_path)
    planning = unapproved.planning
    refs = remote_refs(planning.remote)

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(plan_approval, "push", interrupted)
    outcome = plan_approval.approve_waiting_plan(
        unapproved.story_id, HARNESS_ROOT, planning.root,
        stream=Replies(APPROVES))

    assert outcome == plan_approval.Outcome(False, plan_approval.INTERRUPTED_EXIT_CODE)
    assert remote_refs(planning.remote) == refs
    tip = planning.git("rev-parse", unapproved.branch).stdout.strip()
    assert commits_between(planning.root, planning.head(), tip) == [
        (planning.subject(tip), [unapproved.relative]),
        (planning.subject(f"{tip}~1"), conferring_paths(planning, unapproved.story_id)),
    ]
    assert RUN_QUESTION in capsys.readouterr().out


def interrupted_status_definitions(sources: dict[str, str]) -> list[str]:
    return [name for name, text in sources.items()
            if re.search(r"(?m)^INTERRUPTED_EXIT_CODE\s*=", text)]


def shipped_sources() -> dict[str, str]:
    paths = sorted((HARNESS_ROOT / "orchestration").glob("*.py")) \
        + sorted(path for path in (HARNESS_ROOT / "scripts").iterdir() if path.is_file())
    return {path.relative_to(HARNESS_ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in paths}


def test_the_interrupted_status_is_defined_once_and_both_scripts_use_it():
    """l5-plan names it; l5-run exits with the status the run-time approval
    returns, which is how the interrupt above reached the caller as it."""
    sources = shipped_sources()
    assert interrupted_status_definitions(sources) == ["orchestration/plan_approval.py"]
    assert "plan_approval.INTERRUPTED_EXIT_CODE" in sources["scripts/l5-plan"]


def test_the_definition_scan_reports_a_second_definition():
    planted = dict(shipped_sources())
    planted["scripts/l5-run"] += "\nINTERRUPTED_EXIT_CODE = 130\n"
    assert interrupted_status_definitions(planted) == [
        "orchestration/plan_approval.py", "scripts/l5-run"]


# --------------------------------------------------------------------------
# What runs as it always did
# --------------------------------------------------------------------------


def test_a_story_with_no_planning_worktree_is_asked_nothing_and_runs_as_before(
        tmp_path: Path, capsys):
    """Approved at planning and its offer declined, so its worktree is gone
    and its plan is committed: the run-time approval reads no stream and says
    nothing, and the run goes straight to the run."""
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    relative = stories_relative(planning, story_id)
    planned = run_plan(planning, L5_STUB_WRITE=writes((relative, artifact(story_id))))
    assert planned.returncode == 0, planned.stdout + planned.stderr
    assert not planning_worktree(planning, story_id).exists()

    outcome = plan_approval.approve_waiting_plan(
        story_id, HARNESS_ROOT, planning.root, stream=Unusable())
    assert outcome == plan_approval.Outcome(True)
    assert capsys.readouterr().out == ""

    result = run_l5_run(planning, story_id, None)
    assert UNDEFINED_STAGE in result.stderr, result.stdout + result.stderr
    assert RUN_QUESTION not in result.stdout


# --------------------------------------------------------------------------
# One implementation of each act, called from both places
# --------------------------------------------------------------------------


#: Each wrapper the approval is composed of, and the act beneath it that
#: already existed, named as (module, function).
ACTS = {
    "approve": ("plan_mandate", "menu_choice"),
    "stamp": ("plan_mandate", "confer"),
    "record_conferrals": ("plan_mandate", "record"),
    "record_keys": ("brief_key", "record"),
    "validate": ("plan_validation", "artifact_problems"),
    "commit": ("plan_commit", "commit_artifacts"),
    "push": ("plan_commit", "push_commit"),
    "publish": ("item_update", "publish"),
}

#: The function that asks a wrapper's act for it, where the wrapper does not
#: ask it itself. Since story-308 the document question an approval's publish
#: asks is composed in `publish_copy`, because `l5-reconcile --apply` asks the
#: same question for an item that lacks its story's copy, so l5-reconcile is
#: held to that one composition too.
ASKED_IN = {
    "publish": "publish_copy",
}


#: The functions beside a wrapper that may reach its act for something other
#: than the approval, each named, so the scan below still reports every other
#: caller. Since story-268 the question asked when a planning session ends with
#: a draft and no story is read through the approval menu's reader, as its
#: choices are declared beside the menu's; it approves nothing.
OTHER_READERS = {
    "approve": ("ask_about_draft",),
}


def imported_as(source: str) -> dict[str, str]:
    names = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names[alias.name] = alias.asname or alias.name
    return names


def calls(source: str, name: str) -> bool:
    return re.search(rf"(?<![\w.]){re.escape(name)}\(", source) is not None


def act_problems(approval: str, planning_script: str, reconciling: str) -> list[str]:
    """Where an act is reached other than through its one wrapper, or through
    the one function a wrapper asks it in."""
    problems = []
    aliases = imported_as(approval)
    script_aliases = imported_as(planning_script)
    reconcile_aliases = imported_as(reconciling)
    run_time = conftest.function_source(approval, "approve_waiting_plan")
    defined = {node.name for node in ast.parse(planning_script).body
               if isinstance(node, ast.FunctionDef)}
    for wrapper, (module, function) in ACTS.items():
        asked_in = ASKED_IN.get(wrapper, wrapper)
        body = conftest.function_source(approval, asked_in)
        act = f"{aliases.get(module, module)}.{function}"
        if not calls(body, act):
            problems.append(f"{asked_in} does not call {act}")
        if asked_in != wrapper and not calls(
                conftest.function_source(approval, wrapper), asked_in):
            problems.append(f"{wrapper} does not call {asked_in}")
        elsewhere = approval.replace(body, "")
        for reader in OTHER_READERS.get(wrapper, ()):
            elsewhere = elsewhere.replace(conftest.function_source(approval, reader), "")
        if calls(elsewhere, act):
            problems.append(f"{act} is called outside {asked_in}")
        if calls(planning_script, f"{script_aliases.get(module, module)}.{function}"):
            problems.append(f"l5-plan calls {module}.{function} itself")
        for name in dict.fromkeys((wrapper, asked_in)):
            if name in defined:
                problems.append(f"l5-plan defines its own {name}")
        if not calls(planning_script, f"plan_approval.{wrapper}"):
            problems.append(f"l5-plan does not call plan_approval.{wrapper}")
        if not calls(run_time, wrapper):
            problems.append(f"the run-time approval does not call {wrapper}")
        if asked_in == wrapper:
            continue
        if calls(reconciling, f"{reconcile_aliases.get(module, module)}.{function}"):
            problems.append(f"l5-reconcile calls {module}.{function} itself")
        if not calls(reconciling, f"plan_approval.{asked_in}"):
            problems.append(f"l5-reconcile does not call plan_approval.{asked_in}")
    return problems


def the_sources() -> dict[str, str]:
    """What the scan reads, by the argument each is given as."""
    return {"approval": PLAN_APPROVAL.read_text(encoding="utf-8"),
            "planning_script": L5_PLAN.read_text(encoding="utf-8"),
            "reconciling": RECONCILE.read_text(encoding="utf-8")}


def test_each_approval_act_has_one_implementation_both_places_call():
    assert act_problems(**the_sources()) == []


def test_the_act_scan_reports_a_second_implementation_in_the_planning_script():
    planted = the_sources()
    planted["planning_script"] += (
        "\n\ndef stamp(path, root):\n"
        "    return plan_mandate.confer(path, root)\n")
    assert act_problems(**planted) == [
        "l5-plan calls plan_mandate.confer itself",
        "l5-plan defines its own stamp",
    ]


#: A second composition of the document question, as source.
A_SECOND_COMPOSITION = (
    "\n\ndef {name}(key, story_id, text, config, root):\n"
    "    return item_update.publish(key, story_id, text, config, root)\n")


def composed_again_in_the_approval(sources: dict[str, str]) -> None:
    sources["approval"] += A_SECOND_COMPOSITION.format(name="copy_again")


def composed_in_publish_itself(sources: dict[str, str]) -> None:
    publish = conftest.function_source(sources["approval"], "publish")
    assert calls(publish, "publish_copy")
    sources["approval"] = sources["approval"].replace(
        publish, re.sub(r"(?<![\w.])publish_copy\(", "item_update.publish(", publish))


def composed_again_in_the_planning_script(sources: dict[str, str]) -> None:
    sources["planning_script"] += A_SECOND_COMPOSITION.format(name="publish_copy")


def composed_again_in_l5_reconcile(sources: dict[str, str]) -> None:
    assert calls(sources["reconciling"], "plan_approval.publish_copy")
    sources["reconciling"] = sources["reconciling"].replace(
        "plan_approval.publish_copy(", "item_update.publish(")


#: Each place a second composition can be written, as what plants it there and
#: what the scan reports of it.
SECOND_COMPOSITIONS = {
    "elsewhere in the approval module": (
        composed_again_in_the_approval,
        ["item_update.publish is called outside publish_copy"]),
    "in the approval's publish itself": (
        composed_in_publish_itself,
        ["publish does not call publish_copy",
         "item_update.publish is called outside publish_copy"]),
    "in the planning script": (
        composed_again_in_the_planning_script,
        ["l5-plan calls item_update.publish itself",
         "l5-plan defines its own publish_copy"]),
    "in l5-reconcile": (
        composed_again_in_l5_reconcile,
        ["l5-reconcile calls item_update.publish itself",
         "l5-reconcile does not call plan_approval.publish_copy"]),
}


@pytest.mark.parametrize("where", list(SECOND_COMPOSITIONS))
def test_the_act_scan_reports_a_second_composition_of_the_document_question(where):
    plant, reported = SECOND_COMPOSITIONS[where]
    planted = the_sources()
    plant(planted)
    assert act_problems(**planted) == reported
