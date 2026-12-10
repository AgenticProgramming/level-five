"""story-308 validation: l5-reconcile puts back a plan's copy its card is missing.

An approval copies the plan onto the story's card once its push has landed.
Where the push failed, or the copy was refused, the card went without one and
nothing put it there later, because `l5-reconcile` only moved cards. Now it
also reports a card lacking its story's copy of the plan, and `--apply` puts
there the copy the approval would have. This module checks that as a developer
meets it: which stories' cards should carry a copy, what is reported and what
is written, what waits and what is left alone, and what one refused copy does
to the rest of the run.

How it is driven. The stories, the fake trackers and the run of
`l5-reconcile` are those of
`tests/test_l5_reconcile_puts_each_card_where_its_story_is.py`, whose builders
this module takes: real story branches in a real repository, a bare remote
pushed to by hand, and the suite's fake `glab` (and, once, its fake `gh`)
behind the adapter's own status read and its own item job. What a copy should
say is worked out from the committed plan through `item_update`'s own
projection of it, and what an approval leaves is what `plan_approval.publish`
leaves, asked over the same item as it was. One case makes a real approval at
run time whose push the remote refuses, and one stands in for the item job, to
refuse in words running over several lines, which the fake never does.

A line is checked for whether it speaks of a copy at all, and for the moments,
the branch and the remote it names, never for its phrasing.

Every absence asserted here sits beside a presence the same reading reports:

  * "the item carrying its copy was not reported and not written onto" beside
    the item lacking one in the same run, which was both;
  * "the dry run wrote nothing" and "the second --apply wrote nothing" beside
    the --apply between them, which did;
  * "the story still being planned was given no copy" beside the approved
    story in the same run, which was;
  * "no copy was published while the plan is not on the remote" beside the
    same story once it is;
  * "the closed item was not written onto" beside the open one in the same
    run, which was;
  * "the item was not moved" beside the copy the same run put on it, and
    beside the column the same reading names;
  * "the item whose copy was refused carries none" beside the later story's
    item, which carries its own, and beside the same item on the next --apply;
  * "the remote was not asked about the running story whose item carries its
    copy" beside the running story whose item lacks one, which it was.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import conftest

import brief_key
import github_tracker
import item_update
import plan_approval
import story_coordinator
import tracker_jobs

from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    APPROVES,
    ITEMS_SCOPE,
    approve_here,
    with_its_item_on_a_tracker,
)
from test_l5_reconcile_puts_each_card_where_its_story_is import (  # noqa: F401 - shared builders and the fixture used by name
    BEGUN,
    COLUMN,
    ELSEWHERE,
    ENDINGS,
    IN_PROGRESS,
    PLANNED,
    PLANNING,
    READY_TO_MERGE,
    REMOTE,
    STATUS_SCOPE,
    Target,
    a_bare_remote,
    an_item,
    approved,
    columns_of,
    committed_on,
    completed_run_folder,
    hint,
    moments_named,
    plan_recording,
    pushed,
    ran,
    reconciled,
    requests_about,
    reserved,
    says_disagreement,
    target,
    writes,
)
from test_plan_commit import refuse_updates_of
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    REMOTE as UNREACHABLE_REMOTE,
    a_planning_tree,
    an_approved_branch,
    branch_of,
    build_repository,
    config_of,
    git,
    only_on_the_remote,
    plan_of,
)

STORY = "story-002"
BESIDE = "story-003"


def the_copy(body: str, story_id: str) -> str | None:
    """What the story's one region on `body` holds, or None where it carries
    none."""
    begin, end = (tracker_jobs.marker_line(f"{prefix}{story_id}")
                  for prefix in (tracker_jobs.STORY_BEGIN_PREFIX, tracker_jobs.STORY_END_PREFIX))
    lines = body.split("\n")
    if begin not in lines:
        return None
    assert lines.count(begin) == 1 and lines.count(end) == 1, body
    return "\n".join(lines[lines.index(begin) + 1:lines.index(end)]).strip("\n")


def body_of(target: Target, key: str) -> str:
    """The body of the issue at `key` on the fake `glab`."""
    return conftest.glab_issue(target.ledger, int(key))["description"]


def a_copy_of(story_id: str, text: str) -> str:
    """The whole copy of the plan `text`, as a region holds one."""
    return item_update.projection(story_id, text).strip("\n")


def says_a_copy_is_missing(line: str) -> bool:
    """Whether `line` speaks of a copy at all: a line about an item carrying
    its story's copy says nothing of one."""
    return re.search(r"\bcopy\b", line) is not None


def writes_about(target: Target, key: str) -> list[dict]:
    return [one for one in requests_about(target, key) if one["method"] in ("PUT", "POST")]


# --------------------------------------------------------------------------
# A copy missing, beside one already there
# --------------------------------------------------------------------------


def test_a_missing_copy_is_reported_and_only_apply_puts_it_back_and_one_already_there_is_left(
        target):
    """Both items are in the column their records put them in, so the missing
    copy is the one thing to report: the dry run says it and names the
    command, --apply puts it there, and after that nothing is said or
    written."""
    lacking = an_item(target, COLUMN[PLANNED])
    carrying = an_item(target, COLUMN[PLANNED], copies=(BESIDE,))
    a_bare_remote(target)
    for story_id, key in ((STORY, lacking), (BESIDE, carrying)):
        approved(target, story_id, key)
        pushed(target, story_id)
    own_words, there_already = body_of(target, lacking), body_of(target, carrying)
    assert the_copy(own_words, STORY) is None and the_copy(there_already, BESIDE)

    dry = reconciled(target, target.config(), apply=False)

    assert dry.code == 0, dry.err
    assert says_a_copy_is_missing(dry.line(STORY)), dry.out
    assert not says_a_copy_is_missing(dry.line(BESIDE)), dry.out
    assert moments_named(dry.line(STORY)) == moments_named(dry.line(BESIDE)) == {PLANNED}
    assert hint(dry.out), dry.out
    assert writes(target) == []

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert the_copy(body_of(target, lacking), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, lacking))
    assert body_of(target, lacking).startswith(own_words)
    assert columns_of(target, lacking) == [COLUMN[PLANNED]]
    assert body_of(target, carrying) == there_already
    assert writes_about(target, carrying) == []

    written = len(writes(target))
    assert written
    for apply in (False, True):
        again = reconciled(target, target.config(), apply=apply)
        assert again.code == 0, again.err
        assert not says_a_copy_is_missing(again.line(STORY)), again.out
        assert not hint(again.out), again.out
    assert len(writes(target)) == written


def test_after_an_approval_whose_push_failed_the_card_waits_until_the_branch_is_pushed_by_hand(
        tmp_path):
    """A real approval at run time whose push the remote refuses, which
    leaves there the branch the story's number was reserved with and no plan.
    --apply writes nothing onto the card. Once the developer pushes the
    branch, the next --apply leaves the card at planned with the copy of the
    plan the approval committed, and another writes nothing.

    The control is the same approval, in a target built alike, whose push
    lands: its own publish leaves its card where the repaired one ends."""
    def card(waiting) -> tuple[list[str], str | None, str]:
        """The card's column labels, its copy, and the copy the approval's
        committed plan makes."""
        issue = waiting.item()
        plan = waiting.unapproved
        committed = plan.worktree_git("show", f"{plan.branch}:{plan.relative}").stdout
        return (issue["labels"], the_copy(issue["description"], plan.story_id),
                a_copy_of(plan.story_id, committed))

    landed = with_its_item_on_a_tracker(tmp_path / "landed")
    with conftest.glab_environment(landed.environment):
        assert approve_here(landed.unapproved, APPROVES) == plan_approval.Outcome(True)
    at_planned, published, its_plan = card(landed)
    assert at_planned == [conftest.gitlab_scoped(ITEMS_SCOPE, COLUMN[PLANNED])]
    assert published == its_plan

    refused = with_its_item_on_a_tracker(tmp_path / "refused")
    plan = refused.unapproved
    hook = refuse_updates_of(plan.planning.remote, plan.branch)
    with conftest.glab_environment(refused.environment):
        assert approve_here(plan, APPROVES) == plan_approval.Outcome(False, 1)
    over = Target(plan.planning.root, refused.environment, refused.ledger, tmp_path)
    config = plan.config()

    waiting = reconciled(over, config, apply=True)

    assert waiting.code == 0, waiting.err
    assert moments_named(waiting.line(plan.story_id)) == {PLANNING, PLANNED}, waiting.out
    assert writes(over) == []
    assert card(refused)[:2] == \
        ([conftest.gitlab_scoped(ITEMS_SCOPE, COLUMN[PLANNING])], None)

    hook.unlink()
    by_hand = plan.worktree_git("push", "-q", "origin", plan.branch)
    assert by_hand.returncode == 0, by_hand.stderr
    caught_up = reconciled(over, config, apply=True)

    assert caught_up.code == 0, caught_up.err
    labels, put_back, its_plan = card(refused)
    assert labels == at_planned
    assert put_back == its_plan
    written = len(writes(over))
    assert written
    assert reconciled(over, config, apply=True).code == 0
    assert len(writes(over)) == written


# --------------------------------------------------------------------------
# The copy put back is the approval's
# --------------------------------------------------------------------------


def a_plan(story_id: str, key: str, *, tasks: str = "a task of the plan") -> str:
    """A plan with an opening a shortened copy carries, and `tasks`, which
    only the whole copy does."""
    return (f"story:\n  id: {story_id}\n  title: A plan this module wrote\n"
            "  description: |\n"
            "    xyzzy: the plan's opening paragraph, in plain English.\n\n"
            "    xyzzy: its second, saying what the work leaves alone.\n\n"
            f"tasks:\n  - {tasks}\n\n{brief_key.FIELD}: {key}\n")


def published_by_the_approval(target: Target, config: dict, story_id: str, revision: str,
                              remote: str, in_environment) -> None:
    """The copy an approval of the plan committed at `revision`, pushed to
    `remote`, puts onto its item: `plan_approval.publish` over a tree standing
    where that approval's stood."""
    tree = target.tmp / f"{story_id}-as-approved"
    git(target.root, "worktree", "add", "-q", "--detach", str(tree), revision)
    with in_environment(target.environment):
        plan_approval.publish("xyzzy-approval", [plan_of(tree, story_id)], config, tree,
                              remote=remote)


def test_the_copy_put_back_is_asked_for_exactly_as_the_plans_approval_asks_for_it(
        target, monkeypatch):
    """A run has committed on top of the plan since, and the story has
    finished. The question --apply asks about the copy is the one the
    approval's publish asks, down to the revision, which is the commit that
    carried the plan rather than the branch's tip, the path and the address
    the push went to; and the item is left as that publish leaves the same
    item as it was."""
    key = an_item(target, COLUMN[READY_TO_MERGE])
    bare = a_bare_remote(target)
    branch = an_approved_branch(target.root, STORY, text=a_plan(STORY, key))
    approved_at = git(target.root, "rev-parse", branch).strip()
    committed_on(target, STORY, ENDINGS["finished"](target.root, STORY))
    pushed(target, STORY)
    assert git(target.root, "rev-parse", branch).strip() != approved_at
    before = target.ledger.read_text(encoding="utf-8")
    asked = []
    real = item_update.publish

    def watched(*question, **named):
        if question[2] is not None:
            asked.append((question[:3], named))
        return real(*question, **named)

    monkeypatch.setattr(item_update, "publish", watched)

    applied = reconciled(target, target.config(), apply=True)
    assert applied.code == 0, applied.err
    put_back = body_of(target, key)

    target.ledger.write_text(before, encoding="utf-8")
    published_by_the_approval(target, target.config(), STORY, approved_at, REMOTE,
                              conftest.glab_environment)

    assert len(asked) == 2, asked
    assert asked[0] == asked[1]
    assert approved_at in asked[0][1].values()
    assert str(bare) in asked[0][1].values()
    assert put_back == body_of(target, key)
    assert the_copy(put_back, STORY) == a_copy_of(STORY, a_plan(STORY, key))


def test_a_plan_too_long_for_its_item_is_put_back_shortened_and_linked_as_its_approval_leaves_it(
        tmp_path, configured_workflow):
    """On GitHub, with no board: the plan is longer than an issue's body may
    be, so what is put back is its opening with a link to the committed plan,
    at the commit that carried it, on the repository a push to its remote
    goes to. Only a remote-tracking ref carries the branch, a run's commit on
    top of the plan, so nothing is asked of that address."""
    root = build_repository(tmp_path, configured_workflow)
    environment, ledger = conftest.fake_tracker(tmp_path)
    url = conftest.seed_tracker_issue(ledger, body="xyzzy: what the brief says")
    over = Target(root, environment, ledger, tmp_path)
    text = a_plan(STORY, url, tasks="x" * github_tracker.BODY_LIMIT)
    branch = an_approved_branch(root, STORY, text=text)
    approved_at = git(root, "rev-parse", branch).strip()
    committed_on(over, STORY, ENDINGS["finished"](root, STORY))
    repository = "https://github.xyzzy.invalid/xyzzy-owner/xyzzy-repository"
    git(root, "remote", "add", UNREACHABLE_REMOTE, f"{repository}.git")
    only_on_the_remote(root, tmp_path, branch)
    config = {**config_of(root), **conftest.tracker_block()}
    before = ledger.read_text(encoding="utf-8")

    def body() -> str:
        (issue,) = conftest.tracker_ledger(ledger)["issues"]
        return issue["body"]

    applied = reconciled(over, config, apply=True,
                         in_environment=conftest.tracker_environment)

    assert applied.code == 0, applied.err
    put_back = body()
    assert len(put_back) <= github_tracker.BODY_LIMIT < len(a_copy_of(STORY, text))
    path = plan_of(root, STORY).relative_to(root).as_posix()
    copy = the_copy(put_back, STORY)
    assert copy is not None and copy.endswith(
        tracker_jobs.link_line(f"{repository}/blob/{approved_at}/{path}")), put_back
    assert "xyzzy: the plan's opening paragraph, in plain English." in copy

    ledger.write_text(before, encoding="utf-8")
    published_by_the_approval(over, config, STORY, approved_at, UNREACHABLE_REMOTE,
                              conftest.tracker_environment)
    assert body() == put_back


# --------------------------------------------------------------------------
# Whose item should carry a copy
# --------------------------------------------------------------------------


#: Each way a story's plan has been approved, as how to make one recording a
#: key: not yet run, a run begun, stopped or paused, and finished.
APPROVED = {
    "approved and not yet run": approved,
    **BEGUN,
    "finished, its completion on its branch":
        lambda target, story_id, key: ran(target, story_id, key, "finished"),
    "finished, a run folder recording it": completed_run_folder,
}


@pytest.mark.parametrize("stage", list(APPROVED))
def test_a_story_whose_plan_was_approved_is_given_its_copy_and_one_still_planned_is_not(
        stage, target):
    """In a repository with no remote, where the plan is this clone's own.
    The item is in a column no moment stands for, so where it is has no say
    in it. A plan waiting for approval is not committed, and its item is
    given no copy of it."""
    key = an_item(target, ELSEWHERE)
    APPROVED[stage](target, STORY, key)
    waiting = an_item(target, COLUMN[PLANNING])
    a_planning_tree(target.root, BESIDE, plan=True, brief_key=waiting)
    assert git(target.root, "remote").strip() == ""

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert the_copy(body_of(target, key), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, key)), applied.out
    assert not says_a_copy_is_missing(applied.line(BESIDE)), applied.out
    assert writes_about(target, waiting) == []


# --------------------------------------------------------------------------
# What waits, and what is left alone
# --------------------------------------------------------------------------


def test_a_copy_waits_until_the_remote_holds_the_plan_and_the_move_does_not_wait_for_it(
        target):
    """A stopped run, its branch on the remote only as its number's
    reservation left it. The card is moved to in progress, which nothing the
    remote holds decides, and its line says what the copy waits on. The plan
    reaching the remote is enough for the copy, though the run's own commit
    has not."""
    key = an_item(target, COLUMN[PLANNED])
    a_bare_remote(target)
    reserved(target, STORY)
    branch = ran(target, STORY, key, "stopped")

    waiting = reconciled(target, target.config(), apply=True)

    assert waiting.code == 0, waiting.err
    line = waiting.line(STORY)
    assert says_a_copy_is_missing(line), line
    assert branch in line and REMOTE in line, line
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]
    assert the_copy(body_of(target, key), STORY) is None
    # Nothing is left that --apply would do, so no command is named.
    dry = reconciled(target, target.config(), apply=False)
    assert says_a_copy_is_missing(dry.line(STORY)) and not hint(dry.out), dry.out

    git(target.root, "push", "-q", REMOTE, f"{branch}~1:refs/heads/{branch}")
    dry = reconciled(target, target.config(), apply=False)
    applied = reconciled(target, target.config(), apply=True)

    assert hint(dry.out), dry.out
    assert applied.code == 0, applied.err
    assert the_copy(body_of(target, key), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, key))
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]


def test_a_finished_story_whose_plan_alone_is_on_the_remote_is_given_its_copy_and_waits_to_move(
        target):
    """The two questions put to one remote: it holds the plan, so the copy
    goes there, and not the finished work, so ready to merge goes on waiting
    on the branch."""
    key = an_item(target, COLUMN[IN_PROGRESS])
    a_bare_remote(target)
    branch = approved(target, STORY, key)
    pushed(target, STORY)
    committed_on(target, STORY, ENDINGS["finished"](target.root, STORY))

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    line = applied.line(STORY)
    assert moments_named(line) == {IN_PROGRESS, READY_TO_MERGE}, line
    assert branch in line and REMOTE in line, line
    assert the_copy(body_of(target, key), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, key))
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]


def test_a_closed_item_lacking_its_copy_is_reported_and_left_while_an_open_one_is_given_it(
        target):
    closed = an_item(target, COLUMN[PLANNED], closed=True)
    opened = an_item(target, COLUMN[PLANNED])
    approved(target, STORY, closed)
    approved(target, BESIDE, opened)
    before = body_of(target, closed)

    dry = reconciled(target, target.config(), apply=False)
    applied = reconciled(target, target.config(), apply=True)

    assert (dry.code, applied.code) == (0, 0), applied.err
    assert says_a_copy_is_missing(applied.line(STORY)), applied.out
    assert writes_about(target, closed) == []
    assert body_of(target, closed) == before
    assert the_copy(body_of(target, opened), BESIDE) is not None
    # The closed item is all that is left to say, and --apply would do nothing
    # about it, so no command is named, where the dry run before named one.
    assert hint(dry.out), dry.out
    assert not hint(reconciled(target, target.config(), apply=False).out)


def test_an_item_ahead_of_its_record_is_given_its_own_storys_copy_and_is_not_moved(target):
    key = an_item(target, COLUMN[IN_PROGRESS])
    approved(target, STORY, key)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    assert says_disagreement(applied.line(STORY), PLANNED, IN_PROGRESS), applied.out
    assert the_copy(body_of(target, key), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, key))
    assert columns_of(target, key) == [COLUMN[IN_PROGRESS]]


def test_an_item_two_stories_record_is_given_each_storys_own_copy_and_is_not_moved(target):
    """Copies are kept apart by the story they are of, and a column is not."""
    key = an_item(target, COLUMN[PLANNING])
    for story_id in (STORY, BESIDE):
        approved(target, story_id, key)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code == 0, applied.err
    for story_id in (STORY, BESIDE):
        assert says_disagreement(applied.line(story_id), PLANNED, PLANNING), applied.out
        assert the_copy(body_of(target, key), story_id) == \
            a_copy_of(story_id, plan_recording(story_id, key))
    assert columns_of(target, key) == [COLUMN[PLANNING]]


def test_with_no_board_configured_a_missing_copy_is_reported_and_put_back_and_nothing_is_moved(
        target):
    key = an_item(target, COLUMN[PLANNING])
    approved(target, STORY, key)
    boardless = target.config(**{STATUS_SCOPE: ""})

    dry = reconciled(target, boardless, apply=False)
    assert dry.code == 0, dry.err
    assert says_a_copy_is_missing(dry.line(STORY)) and hint(dry.out), dry.out
    assert writes(target) == []

    applied = reconciled(target, boardless, apply=True)

    assert applied.code == 0, applied.err
    assert the_copy(body_of(target, key), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, key))
    assert columns_of(target, key) == [COLUMN[PLANNING]]


def test_with_no_board_configured_the_line_says_in_full_what_a_missing_copy_waits_on(target):
    """With a board, the part of the line about the column has already said
    what the plan waits on. Without one nothing has, so the part about the copy
    names the branch and the remote itself."""
    key = an_item(target, COLUMN[PLANNING])
    a_bare_remote(target)
    branch = reserved(target, STORY)
    approved(target, STORY, key)
    boardless = target.config(**{STATUS_SCOPE: ""})

    waiting = reconciled(target, boardless, apply=True)

    assert waiting.code == 0, waiting.err
    line = waiting.line(STORY)
    assert says_a_copy_is_missing(line), line
    assert branch in line and REMOTE in line, line
    assert writes(target) == []

    # The control: the same story, its plan now on the remote, is given its copy.
    pushed(target, STORY)
    caught_up = reconciled(target, boardless, apply=True)
    assert caught_up.code == 0, caught_up.err
    assert the_copy(body_of(target, key), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, key))


# --------------------------------------------------------------------------
# A copy that cannot be published, and what the remote is asked
# --------------------------------------------------------------------------


def test_a_refused_copy_stops_neither_its_storys_move_nor_the_next_story_and_exits_non_zero(
        target, monkeypatch):
    """The tracker refuses the first thing written, which is the first
    story's copy: an approval asks for the copy before the move, and so does
    this. The same line says what became of the copy, in the tracker's words,
    and that the card was moved."""
    first = an_item(target, COLUMN[PLANNING])
    later = an_item(target, COLUMN[PLANNING])
    approved(target, STORY, first)
    approved(target, BESIDE, later)

    with monkeypatch.context() as refusing:
        refusing.setenv(conftest.GLAB_FAIL_VARIABLE,
                        f"{conftest.GLAB_ISSUE_EDIT}{conftest.TRACKER_REFUSAL_SEPARATOR}1")
        applied = reconciled(target, target.config(), apply=True)

    assert applied.code != 0, applied.out
    line = applied.line(STORY)
    assert line in applied.err.splitlines(), applied.out
    assert says_a_copy_is_missing(line) and conftest.GLAB_TOLD_TO_REFUSE in line, line
    assert says_disagreement(line, PLANNED, PLANNING), line
    assert the_copy(body_of(target, first), STORY) is None
    assert columns_of(target, first) == [COLUMN[PLANNED]]
    # The controls: the later story, in the same run, got both; and the next
    # --apply finds the copy still missing and puts it there.
    assert the_copy(body_of(target, later), BESIDE) is not None
    assert columns_of(target, later) == [COLUMN[PLANNED]]
    again = reconciled(target, target.config(), apply=True)
    assert again.code == 0, again.err
    assert the_copy(body_of(target, first), STORY) == \
        a_copy_of(STORY, plan_recording(STORY, first))


#: What a tracker says refusing a copy and refusing a move, each running over
#: several lines as a tracker's own words can, where the fake refuses in one.
COPY_REFUSED = ("xyzzy: the item's body was not changed",
                "xyzzy: because somebody locked the item",
                "xyzzy: and only its owner may unlock it")
MOVE_REFUSED = ("xyzzy: the item's column was not changed",
                "xyzzy: because the board is archived")


def test_a_copy_and_a_move_refused_over_several_lines_are_both_told_on_the_storys_one_line(
        target, monkeypatch):
    """What became of a story stays on one line whatever the tracker says, so
    a line naming the story carries every word of both refusals."""
    key = an_item(target, COLUMN[PLANNING])
    approved(target, STORY, key)

    def refuses(*question, **named):
        words = MOVE_REFUSED if question[2] is None else COPY_REFUSED
        return item_update.Published(reason="\n".join(words))

    monkeypatch.setattr(item_update, "publish", refuses)

    applied = reconciled(target, target.config(), apply=True)

    assert applied.code != 0, applied.out
    line = applied.line(STORY)
    for words in (*COPY_REFUSED, *MOVE_REFUSED):
        assert words in line, (words, applied.err)
    assert applied.err.splitlines() == [line], applied.err


def test_the_remote_is_asked_about_a_running_storys_plan_only_where_its_item_lacks_the_copy(
        target, monkeypatch):
    """Where a running story belongs is in progress whatever the remote
    holds, so the remote is read for it only to put a copy back."""
    lacking = an_item(target, COLUMN[IN_PROGRESS])
    carrying = an_item(target, COLUMN[IN_PROGRESS], copies=(BESIDE,))
    a_bare_remote(target)
    for story_id, key in ((STORY, lacking), (BESIDE, carrying)):
        ran(target, story_id, key, "stopped")
        pushed(target, story_id)
    asked = []
    real = story_coordinator.read_remote_standing

    def watched(target_root: Path, remote: str, branch: str, **named):
        asked.append((remote, branch))
        return real(target_root, remote, branch, **named)

    monkeypatch.setattr(story_coordinator, "read_remote_standing", watched)

    said = reconciled(target, target.config(), apply=False)

    assert said.code == 0, said.err
    assert says_a_copy_is_missing(said.line(STORY)), said.out
    assert not says_a_copy_is_missing(said.line(BESIDE)), said.out
    assert asked == [(REMOTE, branch_of(target.root, STORY))]
