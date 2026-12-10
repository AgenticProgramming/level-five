"""story-307 validation: l5-reconcile puts each card where its story is.

A story's item on the board is moved at the story's moments, and every move is
best-effort: one that fails is a printed line, and a run reads nothing back.
`l5-reconcile` compares every story in flight with its item, reports each item
that disagrees with where the story's own record puts it, and with `--apply`
moves it forward to there. This module checks that behaviour as a developer
meets it: what is expected of each kind of story, what is reported, what is
moved and what is left alone, what a finished story whose branch the remote
does not hold waits on, what the exit status says, what is refused before
anything, and that the script starts and names its command on every system.

Since story-308 an approved story is expected at planned only where the remote
holds its plan, or where there is no remote, and at planning otherwise, its
line saying what planned waits on. Which remote is asked and what it has to
hold is checked here over real repositories, each arrangement beside the same
one with the plan not on the remote asked. Every unpushed case starts from
what reserving the story's number leaves on the remote, the story's branch
there at the base, so a check that the branch exists would pass it.

Since story-308 too, an item lacking its story's copy of the plan is given
one. That is `tests/test_l5_reconcile_puts_back_a_plans_copy_its_card_is_missing.py`'s
subject. Where `--apply` could put an item's copy back, a case here asserting
that it wrote nothing onto the item, or that the move was refused, has the item
carry the copy already, so every write it could see is the move's. Where it
could not, because the plan is not on the remote asked, the arrangements start
their items without the copy, so one wrongly put there would show.

How it is driven. The stories in flight are real: a repository built under a
temporary directory, with story branches carrying a plan that records a brief
key, branches that also carry a completion, escalation or pause commit, run
folders in the tree a run works in, a planning tree, and a bare remote pushed
to by hand — each built with the builders
`tests/test_the_status_lists_every_story_in_flight_wherever_its_work_lives.py`
holds, so `run_status.in_flight` lists them exactly as `l5-status` would.
The tracker is the suite's fake `glab` (and, once, its fake `gh`), named in
this process's environment for the length of each call, so the GitLab
adapter's own status read and its own status move are what run; nothing
reaches a network. Every column is read off the adapter's declared defaults,
every moment off `item_update`, and every setting through the conftest helper
that resolves it against the adapter's declaration.

What a line is checked for is the moments it names and the columns it names,
never its phrasing: a line about a disagreement names the moment the record
expects and the column the item is in, and a line about an item where its
record puts it names that one moment alone.

Every absence asserted here sits beside a presence the same observation
reports:

  * "nothing was written without --apply" beside the same stories applied,
    which writes, and "a second --apply wrote nothing" beside the first,
    which did;
  * "the ahead, closed and shared-key items were not moved" beside an item
    behind its record in the same run, which was;
  * "the finished story whose branch the remote lacks was not moved" beside
    the same story once its branch is pushed by hand, which is, and so for an
    approved story whose plan the remote lacks;
  * "the story whose plan is not on the remote asked was not moved" beside
    the story whose plan is, in the same repository and the same run;
  * "the dry run named no command while the plan waits" beside the same dry run
    once its branch is pushed, which names it;
  * "no ref was written" beside a ref this module then writes, which the same
    reading reports;
  * "nothing was read for a story not compared", and for one at a stage
    l5-reconcile does not know, beside the compared story in the same run,
    whose item was read and moved;
  * "the item whose read or move failed was not moved" beside the later story
    in the same run, which was;
  * "a refused configuration asked glab nothing and invoked no command"
    beside the same target under a usable adapter block, which reads and
    moves, and beside the same recording command answering the seam directly;
  * "an adapter with no board moves no item" beside the same item under a
    status scope, which is moved;
  * "the hint naming the command is not printed once nothing is behind"
    beside the dry run before, which printed it.
"""
from __future__ import annotations

import dataclasses
import io
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import conftest

import brief_key
import command_words
import git_remote
import github_tracker
import gitlab_tracker
import item_update
import launching
import operating_system
import reconcile
import story_coordinator
import tracker_jobs
from operating_system import POSIX, WINDOWS

from test_a_planned_story_is_published_onto_its_item import (
    questions_asked,
    recording,
)
from test_branch_base import (
    REMOTES_UNLISTED,
    cannot_list_the_remotes,
    fails_saying,
    git_that,
    on_path,
)
from test_filed_query import gh_column_key, setting as github_setting
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    NOW,
    REASON,
    RECORDED_STATUS,
    REMOTE as UNREACHABLE_REMOTE,
    a_planning_tree,
    a_run,
    an_approved_branch,
    base_of,
    branch_of,
    build_repository,
    config_of,
    git,
    message_for,
    only_on_the_remote,
    with_a_remote,
)

HARNESS_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
L5_RECONCILE = HARNESS_ROOT / "scripts" / "l5-reconcile"

COMMAND_KEY = item_update.COMMAND_KEY
TIMEOUT_KEY = item_update.TIMEOUT_KEY
PLANNING = item_update.PLANNING
PLANNED = item_update.PLANNED
IN_PROGRESS = item_update.IN_PROGRESS
READY_TO_MERGE = item_update.READY_TO_MERGE

PROJECT = conftest.gitlab_setting("project")
STATUS_SCOPE = conftest.gitlab_setting("status_scope")
READ_ATTEMPTS = conftest.gitlab_setting("read_attempts")

#: The status scope this module's tracker block names: its own value.
SCOPE = "xyzzy-reconcile-status"

#: The column each moment is moved to, as the GitLab adapter declares it.
GITLAB_DEFAULTS = gitlab_tracker.ADAPTER.defaults()
COLUMN = {moment: GITLAB_DEFAULTS[tracker_jobs.MOMENT_COLUMNS[moment]]
          for moment in item_update.STATUSES}

#: A column no moment is configured to: what a person moved an item to by hand.
ELSEWHERE = "xyzzy Elsewhere"
assert ELSEWHERE not in COLUMN.values()

#: A remote this module creates, never named origin, so nothing finds it by
#: the conventional name alone.
REMOTE = "xyzzy-remote"


# --------------------------------------------------------------------------
# The target, its stories, and the tracker
# --------------------------------------------------------------------------


@dataclass
class Target:
    """A repository with stories in flight, and the fake `glab` its items are on."""

    root: Path
    environment: dict
    ledger: Path
    tmp: Path

    def config(self, **block) -> dict:
        """The repository's configuration with a GitLab tracker block beside
        it: this module's project and status scope, and `block` over them."""
        settings = {PROJECT: conftest.GLAB_REMOTE_PROJECT, STATUS_SCOPE: SCOPE, **block}
        return {**config_of(self.root), **conftest.gitlab_block(**settings)}


@pytest.fixture
def target(tmp_path: Path, configured_workflow: str) -> Target:
    root = build_repository(tmp_path, configured_workflow)
    environment, ledger = conftest.fake_glab(tmp_path)
    return Target(root, environment, ledger, tmp_path)


def plan_recording(story_id: str, key: str | None) -> str:
    """A plan carrying `key` as its brief key, or none where `key` is None."""
    text = f"story:\n  id: {story_id}\n"
    return text + (f"{brief_key.FIELD}: {key}\n" if key is not None else "")


def approved(target: Target, story_id: str, key: str | None) -> str:
    """The story approved and not yet run: its branch carries its plan."""
    return an_approved_branch(target.root, story_id, text=plan_recording(story_id, key))


def pause_message(root: Path, story_id: str) -> str:
    return story_coordinator.pause_commit_message(
        story_coordinator.RunState(story_id=story_id, branch=branch_of(root, story_id)),
        REASON)


#: How a run of a story can end on its branch, each the coordinator's own
#: commit message for it.
ENDINGS = {
    "finished": lambda root, story_id: message_for(root, story_id, finished=True),
    "stopped": lambda root, story_id: message_for(root, story_id, finished=False),
    "paused": pause_message,
}


def ran(target: Target, story_id: str, key: str, ending: str) -> str:
    """The story's branch carrying its plan and then the commit a run that
    ended `ending` leaves, with no tree on it; the branch is returned."""
    branch = approved(target, story_id, key)
    committed_on(target, story_id, ENDINGS[ending](target.root, story_id))
    return branch


def committed_on(target: Target, story_id: str, message: str) -> None:
    """One more commit on the story's branch, under `message`, the checkout
    left standing on the base."""
    root = target.root
    git(root, "checkout", "-q", branch_of(root, story_id))
    work = root / f"{story_id}-work.txt"
    work.write_text(f"the work {story_id} did, committed as: {message}\n", encoding="utf-8")
    git(root, "add", "--", work.name)
    git(root, "commit", "-q", "-m", message)
    git(root, "checkout", "-q", base_of(root))


#: What an item says besides what the harness copies onto it.
AN_ITEMS_OWN_WORDS = "xyzzy: what the brief says, as it was filed."


def an_item(target: Target, column: str | None, *, closed: bool = False,
            copies: tuple[str, ...] = ()) -> str:
    """An issue the fake holds in `column` of this module's status scope, or
    in none, and the key a story records for it. It carries a copy of the plan
    of each story `copies` names, put there as the item job puts one."""
    labels = [conftest.gitlab_scoped(SCOPE, column)] if column else []
    body = AN_ITEMS_OWN_WORDS
    for story_id in copies:
        body = tracker_jobs.with_projection(
            body, story_id, f"xyzzy: the copy of the plan of {story_id}")
    return str(conftest.seed_glab_issue(target.ledger, description=body, labels=labels,
                                        state="closed" if closed else "opened"))


def columns_of(target: Target, key: str) -> list[str]:
    """The columns of this module's status scope the issue at `key` is in."""
    prefix = conftest.gitlab_scoped(SCOPE, "")
    return [label[len(prefix):] for label in conftest.glab_issue(target.ledger, int(key))["labels"]
            if label.startswith(prefix)]


def writes(target: Target) -> list[dict]:
    """Every request the fake was made that would change something."""
    return [one for one in conftest.glab_requests(target.ledger)
            if one["method"] in ("PUT", "POST")]


def requests_about(target: Target, key: str) -> list[dict]:
    """Every request the fake was made about the issue at `key`."""
    return [one for one in conftest.glab_requests(target.ledger)
            if (one["endpoint"] or "").split("?")[0].endswith(f"/issues/{key}")]


@dataclass
class Reconciled:
    code: int
    out: str
    err: str

    def line(self, story_id: str) -> str:
        """The one line either stream carries about `story_id`."""
        found = [line for line in (self.out + self.err).splitlines()
                 if re.search(rf"(?<![\w-]){re.escape(story_id)}(?![\w-])", line)]
        assert len(found) == 1, (story_id, self.out, self.err)
        return found[0]


def reconciled(target: Target, config: dict, *, apply: bool, through_main: bool = False,
               run_from: Path | None = None,
               in_environment=conftest.glab_environment) -> Reconciled:
    """One comparison, the fake `glab` named in this process's environment for
    its length: `reconcile.reconcile` measured against the listing clock, or
    `reconcile.main`, which refuses a configuration first. It is run from the
    target's own checkout, or from `run_from`, another of its working trees;
    `in_environment` names another fake's environment in place of `glab`'s."""
    out, err = io.StringIO(), io.StringIO()
    root = run_from or target.root
    with in_environment(target.environment):
        if through_main:
            code = reconcile.main(root, config, apply=apply, out=out, err=err)
        else:
            code = reconcile.reconcile(root, config, apply=apply, out=out, err=err,
                                       now=NOW)
    return Reconciled(code, out.getvalue(), err.getvalue())


def moments_named(line: str) -> set[str]:
    """The moments `line` names, each as a word of its own."""
    return {moment for moment in item_update.STATUSES
            if re.search(rf"(?<!\w){re.escape(moment)}(?!\w)", line)}


def says_disagreement(line: str, expected: str, actual: str) -> bool:
    """Whether `line` names the moment expected and the column the item is in
    for the moment it is actually at."""
    return expected in moments_named(line) and COLUMN[actual] in line \
        and actual in moments_named(line)


def hint(text: str) -> bool:
    """Whether `text` names the command that moves each item behind its record,
    as a person types it on this system."""
    return (f"{story_coordinator.reconcile_command()}"
            f"{launching.where_printed_commands_run()}") in text


# --------------------------------------------------------------------------
# What is reported, and what --apply moves
# --------------------------------------------------------------------------


def stories_some_behind(target: Target) -> dict[str, str]:
    """Stories some of whose items are behind their records and the rest
    where their records put them; each story's key, by story id. The
    repository has no remote, so an approved story belongs at planned."""
    assert git(target.root, "remote").strip() == ""
    keys = {
        "story-002": an_item(target, COLUMN[PLANNING]),   # approved: behind
        "story-003": an_item(target, COLUMN[PLANNED]),    # approved: agrees
        "story-004": an_item(target, COLUMN[PLANNING]),   # being planned: agrees
        "story-005": an_item(target, COLUMN[PLANNED]),    # stopped: behind
    }
    approved(target, "story-002", keys["story-002"])
    approved(target, "story-003", keys["story-003"])
    a_planning_tree(target.root, "story-004", brief_key=keys["story-004"])
    ran(target, "story-005", keys["story-005"], "stopped")
    return keys


def test_each_item_that_disagrees_is_reported_expected_against_actual_and_only_apply_moves_it(
        target, monkeypatch):
    keys = stories_some_behind(target)
    config = target.config()
    before = {story: columns_of(target, key) for story, key in keys.items()}

    dry = reconciled(target, config, apply=False)

    assert dry.code == 0, dry.err
    assert says_disagreement(dry.line("story-002"), PLANNED, PLANNING), dry.out
    assert says_disagreement(dry.line("story-005"), IN_PROGRESS, PLANNED), dry.out
    assert moments_named(dry.line("story-003")) == {PLANNED}, dry.out
    assert moments_named(dry.line("story-004")) == {PLANNING}, dry.out
    assert hint(dry.out), dry.out
    # The absence: a dry run wrote nothing and moved nothing.
    assert writes(target) == []
    assert {story: columns_of(target, key) for story, key in keys.items()} == before

    # The control: the same stories applied are moved, each through the one
    # status move every moment uses, and only those behind their records.
    moves = []
    real = story_coordinator.announce_status_of

    def through_the_one_status_move(key, story_id, given, root, status):
        moves.append((key, story_id, status))
        return real(key, story_id, given, root, status)

    monkeypatch.setattr(story_coordinator, "announce_status_of", through_the_one_status_move)
    applied = reconciled(target, config, apply=True)

    assert applied.code == 0, applied.err
    assert writes(target)
    assert sorted(moves) == [(keys["story-002"], "story-002", PLANNED),
                             (keys["story-005"], "story-005", IN_PROGRESS)]
    assert columns_of(target, keys["story-002"]) == [COLUMN[PLANNED]]
    assert columns_of(target, keys["story-005"]) == [COLUMN[IN_PROGRESS]]
    assert columns_of(target, keys["story-003"]) == before["story-003"]
    assert columns_of(target, keys["story-004"]) == before["story-004"]


def test_a_second_apply_finds_agreement_and_moves_nothing(target):
    keys = stories_some_behind(target)
    config = target.config()

    dry = reconciled(target, config, apply=False)
    first = reconciled(target, config, apply=True)
    assert first.code == 0, first.err
    written = len(writes(target))
    assert written, "the first apply moved nothing"
    assert hint(dry.out), dry.out

    second = reconciled(target, config, apply=True)

    assert second.code == 0, second.err
    assert len(writes(target)) == written
    for story in keys:
        assert len(moments_named(second.line(story))) == 1, second.out
    assert not hint(second.out), second.out


def ahead(target: Target) -> list[tuple[str, str]]:
    key = an_item(target, COLUMN[IN_PROGRESS], copies=("story-002",))
    approved(target, "story-002", key)
    return [("story-002", key)]


def closed(target: Target) -> list[tuple[str, str]]:
    key = an_item(target, COLUMN[PLANNING], closed=True)
    approved(target, "story-002", key)
    return [("story-002", key)]


def shared(target: Target) -> list[tuple[str, str]]:
    key = an_item(target, COLUMN[PLANNING], copies=("story-002", "story-003"))
    approved(target, "story-002", key)
    approved(target, "story-003", key)
    return [("story-002", key), ("story-003", key)]


#: The items `--apply` leaves where they are, each as how to make one: the
#: stories it is recorded on, each approved and not yet run in a repository
#: with no remote, so its record puts its item at planned, and the item's key.
#: An item that could be written onto carries its stories' copies already, so
#: "nothing was written onto it" is about the move.
LEFT_ALONE = {"ahead of its record": ahead, "closed": closed,
              "carried by another story in flight too": shared}


@pytest.mark.parametrize("way", list(LEFT_ALONE))
def test_an_item_ahead_closed_or_sharing_its_key_is_reported_and_left_while_one_behind_is_moved(
        way, target):
    left = LEFT_ALONE[way](target)
    behind = an_item(target, COLUMN[PLANNING])
    approved(target, "story-009", behind)
    before = {key: columns_of(target, key) for _, key in left}

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    for story, key in left:
        line = applied.line(story)
        assert PLANNED in moments_named(line), line
        assert columns_of(target, key) == before[key], line
        assert requests_about(target, key) and not [
            one for one in requests_about(target, key) if one["method"] in ("PUT", "POST")]
    # The control: the item behind its record, in the same run, was moved.
    assert columns_of(target, behind) == [COLUMN[PLANNED]]


@pytest.mark.parametrize("column", [ELSEWHERE, None], ids=["a-column-no-moment-stands-for",
                                                           "no-column"])
def test_an_item_in_no_moments_column_is_moved_to_where_its_record_puts_it(column, target):
    key = an_item(target, column)
    approved(target, "story-002", key)

    dry = reconciled(target, target.config(), apply=False)
    line = dry.line("story-002")
    assert PLANNED in moments_named(line), line
    if column:
        assert column in line, line

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert columns_of(target, key) == [COLUMN[PLANNED]]


def run_folder_of_its_own(target: Target, story_id: str, key: str, status: str) -> None:
    """A run of the story in the tree a run works in, recording `status`, over
    its approved branch."""
    approved(target, story_id, key)
    a_run(target.root, story_id, status=status)


def status_while_running() -> str:
    """The status a run records while it runs: the default the coordinator's
    run state declares for its status field, read from that declaration."""
    (status,) = [field.default for field in dataclasses.fields(story_coordinator.RunState)
                 if field.name == "status"]
    return status


#: The statuses a run folder records for a run begun, stopped or paused, each
#: read from the coordinator's declaration of it.
RUN_FOLDER_STATUSES = (status_while_running(), *story_coordinator.CONTINUED_RUN_STATUSES)

#: Each way a run of a story is begun, stopped or paused, as how to make one:
#: a run folder recording each status a run writes, and a branch carrying the
#: commit a stopped or paused run leaves.
BEGUN = {
    **{f"a run folder recording {status}":
       lambda target, story_id, key, status=status: run_folder_of_its_own(
           target, story_id, key, status)
       for status in RUN_FOLDER_STATUSES},
    **{ending: lambda target, story_id, key, ending=ending: ran(
        target, story_id, key, ending)
       for ending in ("stopped", "paused")},
}


@pytest.mark.parametrize("begun", list(BEGUN))
def test_a_run_begun_stopped_or_paused_is_expected_in_progress(begun, target):
    key = an_item(target, COLUMN[PLANNED])
    BEGUN[begun](target, "story-002", key)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), IN_PROGRESS, PLANNED), applied.out
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]


def test_a_story_at_a_stage_l5_reconcile_does_not_know_is_not_compared_while_one_behind_is_moved(
        target):
    """A run folder recording a status neither the coordinator nor the listing
    declares — what an older harness or a hand edit can leave. Its story is
    named as not compared, under the stage the listing gives it, and nothing is
    read or moved for it; the exit status is the other stories' to decide."""
    unknown = an_item(target, COLUMN[PLANNED])
    behind = an_item(target, COLUMN[PLANNING])
    run_folder_of_its_own(target, "story-002", unknown, RECORDED_STATUS)
    approved(target, "story-003", behind)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    line = applied.line("story-002")
    assert RECORDED_STATUS in line, line
    assert moments_named(line) == set(), line
    # The absence: nothing was read for the story at a stage l5-reconcile does
    # not know, and its item is in the column it was found in.
    assert requests_about(target, unknown) == []
    assert columns_of(target, unknown) == [COLUMN[PLANNED]]
    # The control: the story at a known stage, its item behind its record, was
    # read and moved in the same run, so the run compared something.
    assert requests_about(target, behind)
    assert says_disagreement(applied.line("story-003"), PLANNED, PLANNING), applied.out
    assert columns_of(target, behind) == [COLUMN[PLANNED]]


# --------------------------------------------------------------------------
# A finished story, and the remote its branch is on or not
# --------------------------------------------------------------------------


def completed_run_folder(target: Target, story_id: str, key: str) -> None:
    approved(target, story_id, key)
    a_run(target.root, story_id, status=story_coordinator.COMPLETED_EXECUTION_STATUS)


@pytest.mark.parametrize("finished", ["a completion commit on its branch",
                                      "a run folder recording it completed"])
def test_a_finished_story_is_expected_ready_to_merge_where_no_remote_resolves(finished, target):
    assert git(target.root, "remote").strip() == ""
    key = an_item(target, COLUMN[IN_PROGRESS])
    if finished == "a run folder recording it completed":
        completed_run_folder(target, "story-002", key)
    else:
        ran(target, "story-002", key, "finished")

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), READY_TO_MERGE, IN_PROGRESS), \
        applied.out
    assert columns_of(target, key) == [COLUMN[READY_TO_MERGE]]


def a_bare_remote(target: Target, name: str = REMOTE) -> Path:
    """The bare repository the target names `name`, made the first time it is
    asked for."""
    bare = target.tmp / f"{name}.git"
    if name not in git(target.root, "remote").split():
        git(target.tmp, "init", "-q", "--bare", str(bare))
        git(target.root, "remote", "add", name, str(bare))
    return bare


def another_clone_adds_to(target: Target, story_id: str, bare: Path) -> str:
    """One more commit pushed onto the story's branch in `bare` by a clone
    that is not this one, which has not fetched it; the commit is returned."""
    branch = branch_of(target.root, story_id)
    clone = target.tmp / f"{story_id}-another-clone"
    git(target.tmp, "clone", "-q", "-b", branch, str(bare), str(clone))
    git(clone, "config", "user.email", "another@example.com")
    git(clone, "config", "user.name", "Another")
    git(clone, "commit", "-q", "--allow-empty", "-m", "a commit another clone made")
    git(clone, "push", "-q", "origin", branch)
    tip = git(clone, "rev-parse", "HEAD").strip()
    assert subprocess.run(["git", "-C", str(target.root), "cat-file", "-e", tip],
                          capture_output=True).returncode != 0, "this clone has that commit"
    return tip


def test_a_finished_branch_the_remote_lacks_waits_until_it_is_pushed_by_hand_then_apply_moves_it(
        target):
    """The completed run whose push did not land: its item stays at in
    progress, where the record puts it while ready to merge waits on the
    branch reaching the remote. The developer pushes the branch by hand, and
    the next --apply is how the item reaches ready to merge."""
    key = an_item(target, COLUMN[IN_PROGRESS])
    branch = ran(target, "story-002", key, "finished")
    a_bare_remote(target)

    waiting = reconciled(target, target.config(), apply=True)

    assert waiting.code == 0, waiting.err
    line = waiting.line("story-002")
    assert moments_named(line) == {IN_PROGRESS, READY_TO_MERGE}, line
    assert branch in line and REMOTE in line, line
    # The absence: nothing was moved while the remote lacks the branch.
    assert writes(target) == []
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]

    git(target.root, "push", "-q", REMOTE, branch)
    pushed = reconciled(target, target.config(), apply=True)

    # The control: the same story, its branch now on the remote, is moved.
    assert pushed.code == 0, pushed.err
    assert says_disagreement(pushed.line("story-002"), READY_TO_MERGE, IN_PROGRESS), pushed.out
    assert columns_of(target, key) == [COLUMN[READY_TO_MERGE]]


def test_a_finished_branch_only_a_remote_tracking_ref_carries_is_expected_ready_to_merge(
        target):
    """What l5-plan leaves when a run offer is declined, finished elsewhere and
    fetched: the remote-tracking ref's own word is that its remote holds the
    finished work, so the remote — whose address names nothing — is never
    asked."""
    key = an_item(target, COLUMN[IN_PROGRESS])
    branch = ran(target, "story-002", key, "finished")
    only_on_the_remote(target.root, target.tmp, branch)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), READY_TO_MERGE, IN_PROGRESS), \
        applied.out
    assert columns_of(target, key) == [COLUMN[READY_TO_MERGE]]


def test_a_finished_branch_the_remote_holds_and_has_added_to_is_expected_ready_to_merge(
        target):
    """A commit added on the remote after the finished work landed there, as
    GitHub's Update branch button adds one, and fetched here. The remote is no
    longer at this clone's tip and holds every commit of it, so the item goes
    where it would have gone had nobody added anything."""
    key = an_item(target, COLUMN[IN_PROGRESS])
    bare = a_bare_remote(target)
    branch = ran(target, "story-002", key, "finished")
    git(target.root, "push", "-q", REMOTE, branch)
    added = another_clone_adds_to(target, "story-002", bare)
    git(target.root, "fetch", "-q", REMOTE)
    # The premise: the remote's tip is a commit this clone has and its own
    # branch stands before.
    assert git(target.root, "ls-remote", REMOTE, f"refs/heads/{branch}").split()[0] == added
    assert git(target.root, "rev-parse", f"{added}~1").strip() == \
        git(target.root, "rev-parse", f"refs/heads/{branch}").strip()

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), READY_TO_MERGE, IN_PROGRESS), \
        applied.out
    assert columns_of(target, key) == [COLUMN[READY_TO_MERGE]]


# --------------------------------------------------------------------------
# An approved story, and the remote its plan is on or not
# --------------------------------------------------------------------------


#: The remote git prefers where a branch tracks none, so a clone holding it
#: beside `REMOTE` is one where which remote is asked can be got wrong.
PREFERRED_REMOTE = "origin"


def reserved(target: Target, story_id: str, remote: str = REMOTE) -> str:
    """What reserving the story's number leaves on `remote`: the story's
    branch there, standing at the base and so carrying no plan."""
    branch = branch_of(target.root, story_id)
    git(target.root, "push", "-q", remote, f"{base_of(target.root)}:refs/heads/{branch}")
    return branch


def pushed(target: Target, story_id: str, remote: str = REMOTE) -> None:
    """The story's branch pushed by hand, as an approval's push or a
    developer leaves it on `remote`."""
    git(target.root, "push", "-q", remote, branch_of(target.root, story_id))


def waits_on_the_remote(line: str, branch: str, remote: str) -> bool:
    """Whether `line` expects an approved story at planning, saying planned
    waits on `branch` and `remote`."""
    return moments_named(line) == {PLANNING, PLANNED} and branch in line and remote in line


def test_an_approved_plan_the_remote_lacks_is_expected_at_planning_until_its_branch_is_pushed(
        target):
    """The approval whose push failed. The remote has the story's branch, left
    there when its number was reserved, and no plan on it; the card stays at
    planning, its line says what planned waits on, and there is nothing
    `--apply` would do, so no command is named. Once the developer pushes the
    branch, the next --apply is how the card reaches planned."""
    key = an_item(target, COLUMN[PLANNING], copies=("story-002",))
    a_bare_remote(target)
    branch = reserved(target, "story-002")
    approved(target, "story-002", key)
    # The premise: the branch is on the remote, at the base.
    assert git(target.root, "ls-remote", REMOTE, f"refs/heads/{branch}").split()[0] == \
        git(target.root, "rev-parse", base_of(target.root)).strip()

    dry = reconciled(target, target.config(), apply=False)
    waiting = reconciled(target, target.config(), apply=True)

    assert (dry.code, waiting.code) == (0, 0), dry.err + waiting.err
    for said in (dry, waiting):
        assert waits_on_the_remote(said.line("story-002"), branch, REMOTE), said.out
    # The absences: nothing was written, and no command is named.
    assert writes(target) == []
    assert columns_of(target, key) == [COLUMN[PLANNING]]
    assert not hint(dry.out), dry.out

    pushed(target, "story-002")
    dry = reconciled(target, target.config(), apply=False)
    applied = reconciled(target, target.config(), apply=True)

    # The controls: the same story, its plan now on the remote, is named as
    # behind, with the command, and is moved.
    assert hint(dry.out), dry.out
    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), PLANNED, PLANNING), applied.out
    assert columns_of(target, key) == [COLUMN[PLANNED]]
    written = len(writes(target))
    assert written
    again = reconciled(target, target.config(), apply=True)
    assert moments_named(again.line("story-002")) == {PLANNED}, again.out
    assert len(writes(target)) == written


def test_a_card_at_planned_while_its_plan_is_not_on_the_remote_is_reported_ahead_and_left(
        target):
    """A card moved to planned before its plan was pushed, as the rule before
    story-308 moved one: ahead of its record until its branch is pushed, and
    then where its record puts it."""
    key = an_item(target, COLUMN[PLANNED], copies=("story-002",))
    a_bare_remote(target)
    reserved(target, "story-002")
    approved(target, "story-002", key)

    early = reconciled(target, target.config(), apply=True)

    assert early.code == 0, early.err
    assert says_disagreement(early.line("story-002"), PLANNING, PLANNED), early.out
    assert writes(target) == []
    assert columns_of(target, key) == [COLUMN[PLANNED]]

    pushed(target, "story-002")
    settled = reconciled(target, target.config(), apply=True)

    assert moments_named(settled.line("story-002")) == {PLANNED}, settled.out
    assert writes(target) == []


def this_clones_branch_has_gained_a_commit_since(target, story_id, key, held) -> str:
    a_bare_remote(target)
    reserved(target, story_id)
    approved(target, story_id, key)
    if held:
        pushed(target, story_id)
    committed_on(target, story_id, "a commit this clone alone has")
    return REMOTE


def another_clone_has_pushed_onto_the_branch(target, story_id, key, held) -> str:
    """The remote's tip is a commit this clone has never had, so only the
    remote-tracking ref it keeps can say whether the plan had arrived."""
    bare = a_bare_remote(target)
    reserved(target, story_id)
    approved(target, story_id, key)
    if held:
        pushed(target, story_id)
    another_clone_adds_to(target, story_id, bare)
    return REMOTE


def this_clones_record_of_the_branch_says_otherwise(target, story_id, key, held) -> str:
    """The remote-tracking ref this clone keeps for the branch disagrees with
    the remote about the plan. Where the plan is held there is no such ref, as
    a clone made with --single-branch keeps none. Where it is not, the remote's
    branch was put back to where the reservation left it after the plan was
    pushed, so only the ref still carries the plan."""
    bare = a_bare_remote(target)
    branch = reserved(target, story_id)
    approved(target, story_id, key)
    pushed(target, story_id)
    record = f"refs/remotes/{REMOTE}/{branch}"
    plan = git(target.root, "rev-parse", branch).strip()
    # The premise: the push brought this clone's record to the plan.
    assert git(target.root, "rev-parse", record).strip() == plan
    if held:
        git(target.root, "update-ref", "-d", record)
        assert git(target.root, "for-each-ref", record).strip() == ""
        assert git(bare, "rev-parse", f"refs/heads/{branch}").strip() == plan
    else:
        base = git(target.root, "rev-parse", base_of(target.root)).strip()
        git(bare, "update-ref", f"refs/heads/{branch}", base)
        assert git(target.root, "rev-parse", record).strip() == plan != base
    return REMOTE


def only_a_remote_tracking_ref_carries_the_plan(target, story_id, key, held) -> str:
    """Its remote's address names nothing, so the ref's own word is all there
    is. Where the plan is not held, this clone's branch carries it and the
    remote-tracking ref stands where the reservation left it."""
    branch = approved(target, story_id, key)
    if held:
        only_on_the_remote(target.root, target.tmp, branch)
    else:
        with_a_remote(target.root, target.tmp)
        git(target.root, "update-ref", f"refs/remotes/{UNREACHABLE_REMOTE}/{branch}",
            git(target.root, "rev-parse", base_of(target.root)).strip())
    return UNREACHABLE_REMOTE


def two_remotes_the_checkout_tracking_one(target: Target) -> None:
    """`REMOTE` and the remote git would prefer, the developer's checkout
    tracking the first: what an approval pushes to, the story branch it cuts
    tracking nothing."""
    for name in (PREFERRED_REMOTE, REMOTE):
        a_bare_remote(target, name)
    git(target.root, "config", f"branch.{base_of(target.root)}.remote", REMOTE)


def the_checkout_resolves_to_one_of_several_remotes(target, story_id, key, held) -> str:
    """Held by the remote the checkout resolves to, or by the other alone,
    which is the one the story's own branch resolves to."""
    two_remotes_the_checkout_tracking_one(target)
    branch = approved(target, story_id, key)
    assert git_remote.resolve(target.root, branch) == PREFERRED_REMOTE
    reserved(target, story_id)
    pushed(target, story_id, REMOTE if held else PREFERRED_REMOTE)
    return REMOTE


def the_branch_tracks_a_remote_of_its_own(target, story_id, key, held) -> str:
    """The branch's own remote is asked, and not the one the checkout
    resolves to."""
    two_remotes_the_checkout_tracking_one(target)
    branch = approved(target, story_id, key)
    git(target.root, "config", f"branch.{branch}.remote", PREFERRED_REMOTE)
    reserved(target, story_id, PREFERRED_REMOTE)
    pushed(target, story_id, PREFERRED_REMOTE if held else REMOTE)
    return PREFERRED_REMOTE


def the_branch_tracks_another_branch_of_this_repository(target, story_id, key, held) -> str:
    """`.`, which git records for a branch cut from a local one where
    branch.autoSetupMerge is always, names this repository, which always
    carries the plan; it is no remote, so the checkout's is asked."""
    a_bare_remote(target)
    reserved(target, story_id)
    branch = approved(target, story_id, key)
    git(target.root, "config", f"branch.{branch}.remote", ".")
    if held:
        pushed(target, story_id)
    return REMOTE


#: The branch the developer's checkout stands on where it is not the base's.
TOPIC = "xyzzy-topic"


def the_checkout_tracks_another_branch_of_this_repository(target, story_id, key, held) -> str:
    """The developer's checkout on a branch of its own cut from the local
    base and tracking it, which git records as tracking `.`. That names this
    repository, which always carries the plan; it is no remote, so the one the
    repository has is asked."""
    a_bare_remote(target)
    reserved(target, story_id)
    approved(target, story_id, key)
    if held:
        pushed(target, story_id)
    git(target.root, "checkout", "-q", "-B", TOPIC, "--track", base_of(target.root))
    # The premise: what git wrote for the branch the checkout stands on.
    assert git(target.root, "rev-parse", "--abbrev-ref", "HEAD").strip() == TOPIC
    assert git(target.root, "config", f"branch.{TOPIC}.remote").strip() == "."
    return REMOTE


#: Each way a plan can be on the remote without this clone's branch standing
#: at the remote's tip, with this clone's own record of the remote's branch
#: saying otherwise than the remote does, with more than one remote to ask, or
#: with a branch tracking this repository rather than a remote, as how to make
#: it: the story approved, its plan held by the remote asked or, the same
#: arrangement otherwise, not; the name of the remote asked is answered.
WHERE_A_PLAN_IS = {
    "this clone's branch has gained a commit since":
        this_clones_branch_has_gained_a_commit_since,
    "another clone has pushed onto the branch, not fetched here":
        another_clone_has_pushed_onto_the_branch,
    "this clone's record of the remote's branch says otherwise":
        this_clones_record_of_the_branch_says_otherwise,
    "only a remote-tracking ref carries the plan":
        only_a_remote_tracking_ref_carries_the_plan,
    "the checkout resolves to one of several remotes":
        the_checkout_resolves_to_one_of_several_remotes,
    "the branch tracks a remote of its own": the_branch_tracks_a_remote_of_its_own,
    "the branch tracks another branch of this repository":
        the_branch_tracks_another_branch_of_this_repository,
    "the checkout stands on a branch tracking another of this repository":
        the_checkout_tracks_another_branch_of_this_repository,
}


def refs_of(root: Path) -> str:
    """Every ref the repository holds, the remote-tracking ones included, and
    where each points: what a fetch, a push or a commit would change."""
    return git(root, "for-each-ref", "--format=%(refname) %(objectname)")


@pytest.mark.parametrize("way", list(WHERE_A_PLAN_IS))
def test_a_plan_the_remote_asked_holds_is_expected_at_planned_and_one_it_lacks_at_planning(
        way, target):
    """Both stories in one repository and one run, arranged alike but for the
    plan being on the remote asked. l5-reconcile writes no ref finding out."""
    on_the_remote = an_item(target, COLUMN[PLANNING])
    not_there = an_item(target, COLUMN[PLANNING])
    WHERE_A_PLAN_IS[way](target, "story-002", on_the_remote, True)
    asked = WHERE_A_PLAN_IS[way](target, "story-003", not_there, False)
    refs = refs_of(target.root)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), PLANNED, PLANNING), applied.out
    assert columns_of(target, on_the_remote) == [COLUMN[PLANNED]]
    # The absence, its control beside it: the story whose plan is not there.
    assert waits_on_the_remote(applied.line("story-003"),
                               branch_of(target.root, "story-003"), asked), applied.out
    assert columns_of(target, not_there) == [COLUMN[PLANNING]]
    assert not [one for one in requests_about(target, not_there)
                if one["method"] in ("PUT", "POST")]
    assert refs_of(target.root) == refs
    # The control for that: a ref this test writes is one the reading reports.
    git(target.root, "branch", "xyzzy-a-ref-of-this-test")
    assert refs_of(target.root) != refs


def test_where_a_plan_is_expected_is_the_same_from_every_working_tree(target):
    """The plan went to the remote the developer's checkout resolves to. Asked
    from the kept planning worktree, which stands on the story's branch, or
    from a worktree of neither story, the answer is the checkout's: the story
    on that remote at planned, and the one on the other remote at planning."""
    two_remotes_the_checkout_tracking_one(target)
    on_the_remote = an_item(target, COLUMN[PLANNED], copies=("story-002",))
    not_there = an_item(target, COLUMN[PLANNING], copies=("story-003",))
    kept = approved(target, "story-002", on_the_remote)
    waiting = approved(target, "story-003", not_there)
    reserved(target, "story-003")
    pushed(target, "story-002", REMOTE)
    pushed(target, "story-003", PREFERRED_REMOTE)
    kept_tree, another = target.tmp / "kept", target.tmp / "another"
    git(target.root, "worktree", "add", "-q", str(kept_tree), kept)
    git(target.root, "worktree", "add", "-q", "-b", "xyzzy-another", str(another))
    # The premise: in the kept tree the branch standing there resolves to the
    # other remote, so a rule reading the tree it is run from answers wrongly.
    assert git_remote.resolve(kept_tree) == PREFERRED_REMOTE
    assert git_remote.resolve(target.root) == REMOTE

    for tree in (target.root, kept_tree, another):
        said = reconciled(target, target.config(), apply=False, run_from=tree)
        assert said.code == 0, (tree, said.err)
        assert moments_named(said.line("story-002")) == {PLANNED}, (tree, said.out)
        assert waits_on_the_remote(said.line("story-003"), waiting, REMOTE), (tree, said.out)


def test_finished_work_is_asked_of_its_branchs_own_remote_and_a_plan_of_the_approvals(target):
    """In one clone with two remotes, each branch's work is on the one its own
    name resolves to alone: the finished story is ready to merge there, as it
    was before story-308, and the approved one still waits on the other
    remote, where an approval pushes."""
    two_remotes_the_checkout_tracking_one(target)
    finished = an_item(target, COLUMN[IN_PROGRESS])
    planned = an_item(target, COLUMN[PLANNING])
    ran(target, "story-002", finished, "finished")
    waiting = approved(target, "story-003", planned)
    for story_id in ("story-002", "story-003"):
        reserved(target, story_id)
        pushed(target, story_id, PREFERRED_REMOTE)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line("story-002"), READY_TO_MERGE, IN_PROGRESS), \
        applied.out
    assert columns_of(target, finished) == [COLUMN[READY_TO_MERGE]]
    assert waits_on_the_remote(applied.line("story-003"), waiting, REMOTE), applied.out
    assert columns_of(target, planned) == [COLUMN[PLANNING]]


#: What git says where the remote cannot be read. Unlike anything the harness
#: composes, so finding it says git's own words reached the line.
REMOTE_UNREAD = "fatal-the-remote-would-not-say-what-it-holds"

#: Each way git cannot be asked what a remote holds, as what makes it so and
#: what git says.
UNASKED = {
    "the remotes could not be listed":
        (lambda patch, directory: cannot_list_the_remotes(patch, directory),
         REMOTES_UNLISTED),
    "the remote could not be read":
        (lambda patch, directory: on_path(
            patch, git_that(directory, fails_saying(REMOTE_UNREAD), act="ls-remote")),
         REMOTE_UNREAD),
}


@pytest.mark.parametrize("way", list(UNASKED))
def test_where_git_cannot_say_what_the_remote_holds_each_card_waits_in_gits_words(
        way, target, monkeypatch):
    """Both stories' branches are on the remote and git cannot say so: the
    approved one is expected at planning and the finished one in progress,
    each line carrying git's words, and nothing is written. Once git answers,
    the same --apply moves both."""
    approved_key = an_item(target, COLUMN[PLANNING])
    finished_key = an_item(target, COLUMN[IN_PROGRESS])
    a_bare_remote(target)
    branch = approved(target, "story-002", approved_key)
    ran(target, "story-003", finished_key, "finished")
    for story_id in ("story-002", "story-003"):
        pushed(target, story_id)
    stops_git, words = UNASKED[way]

    with monkeypatch.context() as patch:
        stops_git(patch, target.tmp / "git-that-cannot-say")
        unknown = reconciled(target, target.config(), apply=True)

    assert unknown.code == 0, unknown.err
    line = unknown.line("story-002")
    assert moments_named(line) == {PLANNING, PLANNED}, line
    assert branch in line and words in line, line
    line = unknown.line("story-003")
    assert moments_named(line) == {IN_PROGRESS, READY_TO_MERGE}, line
    assert words in line, line
    assert writes(target) == []

    # The control: the same repository once git answers.
    answered = reconciled(target, target.config(), apply=True)
    assert answered.code == 0, answered.err
    assert columns_of(target, approved_key) == [COLUMN[PLANNED]]
    assert columns_of(target, finished_key) == [COLUMN[READY_TO_MERGE]]


# --------------------------------------------------------------------------
# What is not compared
# --------------------------------------------------------------------------


def a_tree_gone_from_disk(target: Target, story_id: str, key: str) -> None:
    """The story's approved branch with a tree standing on it whose directory
    has since been removed, which git still lists."""
    branch = approved(target, story_id, key)
    tree = target.tmp / f"{story_id}-tree"
    git(target.root, "worktree", "add", "-q", str(tree), branch)
    shutil.rmtree(tree)


def test_a_story_recording_no_brief_or_at_a_stage_no_moment_stands_for_is_not_compared(target):
    unread = an_item(target, COLUMN[PLANNING])
    compared = an_item(target, COLUMN[PLANNING])
    approved(target, "story-002", None)
    a_tree_gone_from_disk(target, "story-003", unread)
    approved(target, "story-004", compared)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert moments_named(applied.line("story-002")) == set(), applied.out
    assert moments_named(applied.line("story-003")) == set(), applied.out
    # The absence: nothing was read for the story not compared, and its item
    # is as it was.
    assert requests_about(target, unread) == []
    assert columns_of(target, unread) == [COLUMN[PLANNING]]
    # The control: the compared story's item, in the same run, was read and moved.
    assert requests_about(target, compared)
    assert columns_of(target, compared) == [COLUMN[PLANNED]]


# --------------------------------------------------------------------------
# The exit status
# --------------------------------------------------------------------------


def two_stories_behind(target: Target) -> tuple[str, str]:
    """Stories approved and not yet run, each item behind its record and
    carrying its story's copy, so the first thing written onto either is its
    move: the key of the one compared first, and of the one compared after
    it."""
    first = an_item(target, COLUMN[PLANNING], copies=("story-002",))
    later = an_item(target, COLUMN[PLANNING], copies=("story-003",))
    approved(target, "story-002", first)
    approved(target, "story-003", later)
    return first, later


def refuses_the_first_read(monkeypatch) -> dict:
    """glab refuses the first issue read and answers every later one, and a
    refused read is asked once."""
    monkeypatch.setenv(conftest.GLAB_FAIL_VARIABLE,
                       f"{conftest.GLAB_ISSUE_READ}{conftest.TRACKER_REFUSAL_SEPARATOR}1")
    return {READ_ATTEMPTS: "1"}


def answers_the_first_read_unreadably(monkeypatch) -> dict:
    """The status job answers its first question with something that is not
    the answer `tracker_jobs` declares, and every later one as it does."""
    real = tracker_jobs.status_answer
    calls = []

    def first_unreadable(*args, **named):
        calls.append(args)
        return "not an answer" if len(calls) == 1 else real(*args, **named)

    monkeypatch.setattr(tracker_jobs, "status_answer", first_unreadable)
    return {}


READS_THAT_FAIL = {"refused": refuses_the_first_read,
                   "answered unreadably": answers_the_first_read_unreadably}


@pytest.mark.parametrize("way", list(READS_THAT_FAIL))
def test_a_read_that_fails_makes_the_exit_non_zero_after_every_other_story_is_compared(
        way, target, monkeypatch):
    first, later = two_stories_behind(target)
    block = READS_THAT_FAIL[way](monkeypatch)

    applied = reconciled(target, target.config(**block), apply=True)

    assert applied.code != 0, applied.out
    failed = applied.line("story-002")
    assert failed in applied.err.splitlines(), applied.out
    assert first in failed, failed
    assert columns_of(target, first) == [COLUMN[PLANNING]]
    # The control: the later story was still compared and moved.
    assert columns_of(target, later) == [COLUMN[PLANNED]]


def test_a_move_that_fails_makes_the_exit_non_zero_after_every_other_story_is_compared(
        target, monkeypatch):
    first, later = two_stories_behind(target)
    monkeypatch.setenv(conftest.GLAB_FAIL_VARIABLE,
                       f"{conftest.GLAB_ISSUE_EDIT}{conftest.TRACKER_REFUSAL_SEPARATOR}1")

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code != 0, applied.out
    failed = applied.line("story-002")
    assert failed in applied.err.splitlines(), applied.out
    assert says_disagreement(failed, PLANNED, PLANNING), failed
    assert columns_of(target, first) == [COLUMN[PLANNING]]
    # The control: the later story's move, in the same run, landed.
    assert columns_of(target, later) == [COLUMN[PLANNED]]


# --------------------------------------------------------------------------
# What is refused before anything, and a tracker with no board
# --------------------------------------------------------------------------


#: Configurations l5-reconcile refuses before anything, each built over the
#: target and the item command `recorder` names.
REFUSED = {
    "no tracker configured": lambda target, recorder: config_of(target.root),
    "an item command and no adapter": lambda target, recorder: {
        **config_of(target.root), COMMAND_KEY: recorder},
    "an adapter beside the item command": lambda target, recorder: {
        **target.config(), COMMAND_KEY: recorder},
    "a setting the adapter refuses": lambda target, recorder: target.config(
        **{READ_ATTEMPTS: "0"}),
    "a bound that cannot be read": lambda target, recorder: {
        **target.config(), TIMEOUT_KEY: "whenever"},
}


@pytest.mark.parametrize("way", list(REFUSED))
def test_a_configuration_without_a_usable_adapter_is_refused_before_anything(way, target):
    key = an_item(target, COLUMN[PLANNING])
    approved(target, "story-002", key)
    questions = target.tmp / "questions"
    recorder = conftest.fake_command(recording(target.tmp / "item-command", questions))
    config = REFUSED[way](target, recorder)

    refused = reconciled(target, config, apply=True, through_main=True)

    assert refused.code != 0, refused.out
    assert refused.err.strip(), refused.out
    assert "story-002" not in refused.out + refused.err
    # The absences: glab was asked nothing, the command was invoked for
    # nothing, and the item is where it was.
    assert conftest.glab_requests(target.ledger) == []
    assert questions_asked(questions) == []
    assert columns_of(target, key) == [COLUMN[PLANNING]]

    # The controls: the same recording command answering the seam directly
    # records the question, and the same target under a usable adapter block
    # reads and moves.
    assert item_update.publish(key, "story-002", None, {COMMAND_KEY: recorder},
                               target.root, status=PLANNED).published
    assert len(questions_asked(questions)) == 1
    usable = reconciled(target, target.config(), apply=True, through_main=True)
    assert usable.code == 0, usable.err
    assert conftest.glab_requests(target.ledger)
    assert columns_of(target, key) == [COLUMN[PLANNED]]


def test_an_adapter_configured_with_no_board_moves_no_item(target):
    """The item carries its story's copy already, so with no board there is
    nothing to write onto it at all."""
    key = an_item(target, COLUMN[PLANNING], copies=("story-002",))
    approved(target, "story-002", key)

    boardless = reconciled(target, target.config(**{STATUS_SCOPE: ""}), apply=True)

    assert boardless.code == 0, boardless.err
    assert moments_named(boardless.line("story-002")) == set(), boardless.out
    assert writes(target) == []
    assert columns_of(target, key) == [COLUMN[PLANNING]]

    # The control: the same item under a status scope is moved.
    scoped = reconciled(target, target.config(), apply=True)
    assert scoped.code == 0, scoped.err
    assert columns_of(target, key) == [COLUMN[PLANNED]]


# --------------------------------------------------------------------------
# The GitHub adapter's status read and move, once
# --------------------------------------------------------------------------


def test_a_behind_item_on_a_github_board_is_moved_forward(tmp_path, configured_workflow):
    """The same comparison through the GitHub adapter: its status read finds
    the issue's item on the board and reads its Status, and the move sets it."""
    root = build_repository(tmp_path, configured_workflow)
    defaults = github_tracker.ADAPTER.defaults()
    columns = {moment: defaults[tracker_jobs.MOMENT_COLUMNS[moment]]
               for moment in item_update.STATUSES}
    field = defaults[github_setting("status_field")]
    owner, number = "xyzzy-owner", "9"
    board = f"{owner}/{number}"
    projects = {board: {"id": "PVT_xyzzy", "title": "a board this module wrote", "items": [],
                        "fields": [{"id": "PVTSSF_xyzzy", "name": field,
                                    "type": "SINGLE_SELECT",
                                    "options": [{"id": f"opt-{index}", "name": name}
                                                for index, name in enumerate(columns.values())]}]}}
    environment, ledger = conftest.fake_tracker(tmp_path, projects=projects)
    url = conftest.seed_tracker_issue(ledger)
    conftest.put_on_the_board(ledger, board, url, {gh_column_key(field): columns[PLANNING]})
    an_approved_branch(root, "story-002", text=plan_recording("story-002", url))
    config = {**config_of(root),
              **conftest.tracker_block(**{github_setting("project"): number,
                                          github_setting("project_owner"): owner})}

    out, err = io.StringIO(), io.StringIO()
    with conftest.tracker_environment(environment):
        code = reconcile.reconcile(root, config, apply=True, out=out, err=err, now=NOW)

    assert code == 0, err.getvalue()
    (item,) = conftest.tracker_ledger(ledger)["projects"][board]["items"]
    assert item[gh_column_key(field)] == columns[PLANNED]


# --------------------------------------------------------------------------
# The script, on every system
# --------------------------------------------------------------------------


def l5_reconcile(target: Target, *arguments: str) -> subprocess.CompletedProcess:
    """`scripts/l5-reconcile` run from inside the target, through the running
    interpreter, with the fake `glab` named in its environment."""
    return subprocess.run([sys.executable, str(L5_RECONCILE), *arguments], cwd=target.root,
                          env=target.environment, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def test_l5_reconcile_starts_refuses_and_moves_from_its_script_on_every_system(target):
    refused = l5_reconcile(target)

    assert refused.returncode != 0, refused.stdout
    assert refused.stderr.strip(), refused.stdout
    assert conftest.glab_requests(target.ledger) == []

    # The control: the same target naming an adapter starts and compares.
    config_file = target.root / ".harness" / "config.yaml"
    config_file.write_text(
        config_file.read_text(encoding="utf-8").rstrip("\n") + "\n"
        + conftest.gitlab_block_text(**{PROJECT: conftest.GLAB_REMOTE_PROJECT,
                                        STATUS_SCOPE: SCOPE}),
        encoding="utf-8")
    nothing = l5_reconcile(target)
    assert nothing.returncode == 0, nothing.stderr
    assert nothing.stdout.strip(), nothing.stderr

    key = an_item(target, COLUMN[PLANNING])
    approved(target, "story-002", key)
    dry = l5_reconcile(target)
    assert dry.returncode == 0, dry.stderr
    assert hint(dry.stdout), dry.stdout
    assert columns_of(target, key) == [COLUMN[PLANNING]]

    applied = l5_reconcile(target, "--apply")
    assert applied.returncode == 0, applied.stderr
    assert columns_of(target, key) == [COLUMN[PLANNED]]


def test_the_command_l5_reconcile_names_is_typed_for_the_running_system(monkeypatch):
    assert story_coordinator.RECONCILE_SCRIPT.resolve() == L5_RECONCILE.resolve()
    assert L5_RECONCILE.is_file()
    for system in operating_system.SYSTEMS:
        monkeypatch.setattr(operating_system, "running", lambda system=system: system)
        printed = story_coordinator.reconcile_command()
        if system == POSIX:
            assert command_words.split(printed, system=POSIX) == [
                str(story_coordinator.RECONCILE_SCRIPT), "--apply"]
        else:
            assert system == WINDOWS
            assert printed.startswith("& "), printed
            assert launching.interpreter() in printed, printed
            assert printed.endswith("--apply"), printed
