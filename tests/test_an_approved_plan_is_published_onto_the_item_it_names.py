"""story-231 validation: an approved plan is published onto the item its
committed artifact names, at either approval place.

An approved plan is published as a projection onto a tracker item. Before this
story which item depended on where it was approved: at planning it was the item
`--brief` named for the session, whatever the artifact carried, and a session
planned from request text published nothing even where its artifact named an
item; at a run it was the item named in the artifact. The two could disagree
about the same plan.

What is validated here is that both places publish each committed artifact
onto the key it carries and onto no other, through the one publish called the
same way:

  * at planning, an artifact carrying a key other than the one `--brief` gave
    is published onto its own, and the `--brief` item is told only that it is
    being planned;
  * at planning, a session planned from request text whose artifact carries a
    key publishes onto it, and one whose artifact carries none publishes
    nowhere;
  * at a run, the same holds for a plan planning left unapproved;
  * the planning script and the run-time approval call the publish alike, and
    neither hands it a key.

How it is driven. The real `scripts/l5-plan` and `scripts/l5-run` out of the
harness root `tests/test_workflow_proposal.py` builds, against the publishing
target `tests/test_a_planned_story_is_published_onto_its_item.py` builds, whose
item command records every question it is asked. A publish is read off those
records as a question carrying a document; the move to planning a brief-driven
session sends as it opens carries none, and neither does the move to planned
an approval asks beside its publish, a question of its own since story-307.

Every absence asserted here sits beside a presence the same reading reports:
"nothing published onto the --brief item" beside the status-only question the
same records show that item was asked, "published nowhere" beside the same
session whose artifact carries a key, and the call scan beside a planted call
that hands the publish a key.
"""
from __future__ import annotations

import ast
import inspect
from pathlib import Path

import brief_key
import conftest
import item_update
import plan_approval
import story_coordinator

from test_a_planned_story_is_published_onto_its_item import (
    a_publishing_target,
    committed_artifact,
    one_publish,
    plan_session,
    publishes_asked,
    questions_asked,
    status_moves_asked,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    L5_PLAN,
    PLAN_APPROVAL,
    REJECTS,
    RUN_QUESTION,
    next_reserved_id,
    run_l5_run,
    stories_relative,
)
from test_plan_commit import kept_worktree_in, writes
from test_plan_from_a_brief import KEY
from test_workflow_proposal import (  # noqa: F401 - the fixture, used by name
    ADDING,
    APPROVES,
    PLANNED_ID,
    plan_on_a_terminal,
    planned,
    planning_harness,
    relative_artifact,
    story_text,
)

FIELD = brief_key.FIELD

#: A key an artifact carries of its own, which is not the one the brief was
#: fetched under, in a form nothing could resolve.
OWN_KEY = "https://tracker.invalid/issues/23"
assert OWN_KEY != KEY


def carrying(text: str, key: str) -> str:
    return f"{text}\n{FIELD}: {key}\n"


def keys_published(questions: Path) -> list[str]:
    return [one["document"]["key"] for one in publishes_asked(questions)]


def committed_key(session, story_id: str) -> str:
    return brief_key.key_of(story_coordinator.read_story(
        committed_artifact(session.planning, story_id, at=story_id)).parsed)


# --------------------------------------------------------------------------
# At planning
# --------------------------------------------------------------------------


def test_at_planning_an_artifact_carrying_its_own_key_is_published_onto_it(
        tmp_path: Path, planning_harness: Path):
    """Planned from a brief, written carrying another key. The committed
    artifact keeps the key it carried, the plan is published onto that item in
    both spellings of the key, and the item `--brief` named is asked only the
    status-only move to planning — so it stays in planning."""
    session = a_publishing_target(tmp_path, "own-key")
    status, output = plan_session(
        session, planning_harness, "--brief", KEY,
        artifacts=((relative_artifact(),
                    carrying(planned(ADDING["name"]), OWN_KEY)),))
    assert status == 0, output

    assert committed_key(session, PLANNED_ID) == OWN_KEY
    published = one_publish(session.questions)
    assert published["document"]["key"] == OWN_KEY
    assert published["environment_key"] == OWN_KEY
    assert published["document"]["story_id"] == PLANNED_ID
    assert KEY not in keys_published(session.questions)
    asked_of_the_brief = [one for one in questions_asked(session.questions)
                          if one["document"]["key"] == KEY]
    assert len(asked_of_the_brief) == 1, questions_asked(session.questions)
    assert "document" not in asked_of_the_brief[0]["document"]
    assert asked_of_the_brief[0]["document"]["status"] == item_update.PLANNING


def test_at_planning_a_request_text_artifact_carrying_a_key_is_published_onto_it(
        tmp_path: Path, planning_harness: Path):
    """No brief, so no planning move and no key from the session; the artifact
    names an item of its own, and the plan is published onto it — and, since
    story-307 in a question of its own, the item is told it is planned. The
    same session in a target built alike, its artifact carrying no key,
    publishes nowhere and asks the command nothing at all."""
    keyed = a_publishing_target(tmp_path, "keyed-text")
    status, output = plan_session(
        keyed, planning_harness, "--workflow", ADDING["name"], "add a thing",
        reply=APPROVES,
        artifacts=((relative_artifact(),
                    carrying(planned(ADDING["name"]), OWN_KEY)),))
    assert status == 0, output
    asked = questions_asked(keyed.questions)
    assert len(asked) == 2, asked
    published = one_publish(keyed.questions)
    assert published["document"]["key"] == OWN_KEY
    assert published["environment_key"] == OWN_KEY
    assert status_moves_asked(keyed.questions) == [
        {"key": OWN_KEY, "story_id": PLANNED_ID, "status": item_update.PLANNED}]

    unkeyed = a_publishing_target(tmp_path, "unkeyed-text")
    status, output = plan_session(
        unkeyed, planning_harness, "--workflow", ADDING["name"], "add a thing",
        reply=APPROVES)
    assert status == 0, output
    assert committed_key(unkeyed, PLANNED_ID) == ""
    assert questions_asked(unkeyed.questions) == []


# --------------------------------------------------------------------------
# At a run
# --------------------------------------------------------------------------


def left_unapproved_from_request_text(tmp_path: Path, name: str, harness: Path,
                                      key: str | None):
    """A request-text session whose plan was rejected, written under the id
    it reserved and carrying `key` where one is given."""
    session = a_publishing_target(tmp_path, name)
    planning = session.planning
    story_id = next_reserved_id(planning)
    text = story_text(ADDING["name"], story_id=story_id, mandate=False)
    if key is not None:
        text = carrying(text, key)
    status, output = plan_on_a_terminal(
        planning, harness, "--workflow", ADDING["name"], "add a thing",
        reply=REJECTS.encode(),
        L5_STUB_WRITE=writes((stories_relative(planning, story_id), text)))
    assert status == 1, output
    kept_worktree_in(output)
    assert questions_asked(session.questions) == []
    return session, story_id


def test_at_a_run_a_plan_is_published_onto_the_key_it_carries_and_one_carrying_none_nowhere(
        tmp_path: Path, planning_harness: Path):
    """Two request-text plans left unapproved and approved when their stories
    are run: the one carrying a key is published onto it, and the one carrying
    none, in a target built alike, is published nowhere."""
    run_script = planning_harness / "scripts" / "l5-run"

    keyed, keyed_id = left_unapproved_from_request_text(
        tmp_path, "keyed-run", planning_harness, OWN_KEY)
    approved = run_l5_run(keyed.planning, keyed_id, conftest.APPROVES_AND_RUNS,
                          script=run_script)
    assert approved.stdout.count(RUN_QUESTION) == 1, approved.stdout + approved.stderr
    published = one_publish(keyed.questions)
    assert published["document"]["key"] == OWN_KEY
    assert published["environment_key"] == OWN_KEY
    assert published["document"]["story_id"] == keyed_id

    unkeyed, unkeyed_id = left_unapproved_from_request_text(
        tmp_path, "unkeyed-run", planning_harness, None)
    approved = run_l5_run(unkeyed.planning, unkeyed_id, conftest.APPROVES_AND_RUNS,
                          script=run_script)
    assert approved.stdout.count(RUN_QUESTION) == 1, approved.stdout + approved.stderr
    assert unkeyed.planning.planned_paths(unkeyed_id) == [
        stories_relative(unkeyed.planning, unkeyed_id)]
    assert questions_asked(unkeyed.questions) == []


# --------------------------------------------------------------------------
# One publish, called the same way
# --------------------------------------------------------------------------


def publish_calls(source: str, spelled: str) -> list[ast.Call]:
    """Every call in `source` whose callee is spelled `spelled`."""
    return [node for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and ast.unparse(node.func) == spelled]


def hands_a_key(call: ast.Call) -> bool:
    """Whether any argument the call passes names a key."""
    arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
    return any("key" in ast.unparse(argument).lower() for argument in arguments) \
        or any("key" in (keyword.arg or "").lower() for keyword in call.keywords)


def call_shapes(planning_script: str, approval: str) -> list[tuple[int, tuple]]:
    """The planning script's calls to the publish, and the run-time
    approval's, each as how many positional arguments it passes and the
    keywords it names, after refusing any that hands it a key."""
    run_time = conftest.function_source(approval, "approve_waiting_plan")
    calls = publish_calls(planning_script, "plan_approval.publish") \
        + publish_calls(run_time, "publish")
    assert not [ast.unparse(call) for call in calls if hands_a_key(call)]
    return [(len(call.args), tuple(sorted(k.arg or "**" for k in call.keywords)))
            for call in calls]


def test_both_places_call_the_one_publish_alike_and_hand_it_no_key():
    """One call at each place, the same shape at both, and no key passed: the
    key is the committed artifact's own, read by the publish itself."""
    shapes = call_shapes(L5_PLAN.read_text(encoding="utf-8"),
                         PLAN_APPROVAL.read_text(encoding="utf-8"))
    assert len(shapes) == 2, shapes
    assert shapes[0] == shapes[1], shapes
    parameters = inspect.signature(plan_approval.publish).parameters
    assert not [name for name in parameters if "key" in name.lower()], parameters


def test_the_call_scan_reports_a_publish_handed_a_key():
    """The control: the planning script's call as it stood before this story,
    handing the publish the --brief key, is refused by the same reading. The
    call is found by its own source text rather than by ast.unparse, which
    renders it on one line however the script lays it out."""
    script = L5_PLAN.read_text(encoding="utf-8")
    (call,) = publish_calls(script, "plan_approval.publish")
    segment = ast.get_source_segment(script, call)
    assert segment and segment in script
    planted = script.replace(
        segment,
        "plan_approval.publish(PROCESS, brief_key, artifacts, config or {}, "
        "target_root)")
    assert planted != script
    (planted_call,) = publish_calls(planted, "plan_approval.publish")
    assert hands_a_key(planted_call)
    assert not hands_a_key(call)
