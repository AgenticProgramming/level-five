"""story-311 validation: the harness recognises an identical brief itself, from
what either built-in tracker adapter reports.

A finding is filed under keys digested from its kind, its paths and its slug,
and an adapter names an item by the issue's address, so the two never matched
while only the item's own key was compared. Each item now carries the keys its
issue is filed under beside its address, and every route that decides whether
a brief is already filed compares through one function.

So every case here that names an adapter reads that adapter's own answer: the
brief is filed by the adapter's own sync job, as another machine's filing
leaves it, and the route under test asks the adapter's own query job. Nothing
is recorded on this machine, so the local queue decides none of it. Beside the
finding that is recognised stands one differing in its slug alone, which is
filed: what recognised the first is the whole of what it is filed under, and
not the file it is about.

The subjects: the broad inspection, the two inspections a run makes, the
filing at a run's completion and the filing by hand, over each adapter; a brief
closed as completed and one closed as rejected; a configured command's item,
known by its own key and by any key it says it is filed under; and a story's
own brief, linked from a clone that holds no entry for it.

Nothing here reaches a real tracker or a model.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pytest

import brief_filing
import conftest
import filed_query
import gitlab_tracker
import harness_config
import inspection
import own_brief
import outbox
import schema_validator
import story_brief
import story_inspection
import tracker
import tracker_jobs
from test_a_fetched_brief_names_its_canonical_key_and_label import recorded_on
from test_a_story_planned_from_text_files_a_brief_for_itself import a_plan_on_disk
from test_an_inspection_records_what_it_cost import (  # noqa: F401 - shared fixtures
    CHANGED_SOURCE,
    ROOMY_CAP,
    STORY_ID as POST_STORY_ID,
    WORKFLOW as POST_STORY_WORKFLOW,
    Inspector,
    build_target as build_post_story_target,
    finding as a_post_story_finding,
    harness,
    no_model,
)
from test_inspection import (
    ALREADY_FILED,
    brief,
    configuration,
    harness_mirror,
    inspecting,
    target_repository,
    writes,
)
from test_inspection_findings_reach_the_story import (
    SIBLING_FILE,
    finding as a_run_finding,
    held_record,
)
from test_the_assist_agent_files_a_brief import entries, key_of, report_text
from test_the_post_story_inspection_reports_its_other_outcomes import (  # noqa: F401
    filing_driven,
    history_established,
    pre_stage_harness,
    pre_stage_run,
)
from test_workflow_proposal import ADDING, PRESERVING, build_harness

REJECTED_LABEL = gitlab_tracker.ADAPTER.defaults()[
    conftest.gitlab_setting("rejected_label")]


# ==========================================================================
# A tracker holding briefs its own adapter filed
# ==========================================================================


def close_on_github(ledger: Path, completed: bool) -> None:
    def close(state: dict) -> None:
        for issue in state["issues"]:
            issue.update(state="CLOSED",
                         stateReason="COMPLETED" if completed else "NOT_PLANNED")
    conftest.rewrite_tracker_ledger(ledger, close)


def close_on_gitlab(ledger: Path, completed: bool) -> None:
    def close(state: dict) -> None:
        for issue in state["issues"]:
            issue["state"] = "closed"
            if not completed:
                issue["labels"].append(REJECTED_LABEL)
    conftest.rewrite_glab_ledger(ledger, close)


@dataclass
class Tracker:
    """One adapter's fake, and the configuration naming the adapter."""

    block: dict
    environment: dict
    ledger: Path
    job: Callable
    settings: dict
    closing: Callable

    def file(self, filed: dict) -> str:
        """`filed` as the adapter's own sync files it, and its issue's address."""
        run = self.job(tracker.SYNC,
                       {"key": key_of(filed), "payload": story_brief.payload(filed)},
                       self.settings, self.environment)
        assert run.returncode == 0, run.stderr
        return run.stdout.strip().splitlines()[-1]

    def configured(self) -> dict:
        """The block as a configuration file's lines carry it, for a target a
        run reads its configuration from: its key, and its lines under that."""
        (key, _), = self.block.items()
        _, _, lines = conftest.configuration_text(self.block).partition(f"{key}:")
        return {key: lines.rstrip("\n")}


def on_github(tmp_path: Path) -> Tracker:
    environment, ledger = conftest.fake_tracker(tmp_path)
    return Tracker(conftest.tracker_block(), environment, ledger,
                   conftest.run_tracker_job, conftest.tracker_settings(), close_on_github)


def on_gitlab(tmp_path: Path) -> Tracker:
    environment, ledger = conftest.fake_glab(tmp_path)
    return Tracker(conftest.gitlab_block(), environment, ledger,
                   conftest.run_gitlab_job, conftest.gitlab_settings(), close_on_gitlab)


ADAPTERS = {"github": (on_github, conftest.FAKE_TRACKER_ENVIRONMENT),
            "gitlab": (on_gitlab, conftest.FAKE_GLAB_ENVIRONMENT)}


@pytest.fixture(params=sorted(ADAPTERS))
def held(request, tmp_path, monkeypatch) -> Tracker:
    """Each adapter's fake in turn, named in this process's environment for
    the routes that ask it from here."""
    builds, names = ADAPTERS[request.param]
    made = builds(tmp_path / "tracker")
    for name in names:
        monkeypatch.setenv(name, made.environment[name])
    return made


# ==========================================================================
# Every route that decides it
# ==========================================================================


@dataclass(frozen=True)
class Route:
    """One route a brief is filed through: a finding of its own shape by
    slug, and what drives it, answering the slugs it let through."""

    finding: Callable[[str], dict]
    drive: Callable


def broadly(tmp_path, request, held, findings) -> list[str]:
    found = inspecting(tmp_path, act=writes(*findings),
                       config=configuration(**held.block))
    return found.filed_slugs


def after_a_story(tmp_path, request, held, findings) -> list[str]:
    """The inspection made after a completed story, over a change to one
    source file."""
    target = build_post_story_target(tmp_path / "target", **{
        story_inspection.MAX_FILES_KEY: ROOMY_CAP, **held.configured()})
    run_dir = tmp_path / "runs" / POST_STORY_ID
    run_dir.mkdir(parents=True)
    for stage in POST_STORY_WORKFLOW["stages"]:
        if stage.get("changed_files"):
            (run_dir / stage["changed_files"]).write_text(json.dumps(
                {"modified": [CHANGED_SOURCE], "created": [], "deleted": []}),
                encoding="utf-8")
    config = harness_config.load_config(target)
    inspector = Inspector(target, config, findings=findings)
    with history_established(target):
        story_inspection.inspect_after_story(
            run_dir, target, config, request.getfixturevalue("harness"), POST_STORY_ID,
            POST_STORY_WORKFLOW["stages"], runner=inspector)
    assert inspector.invocations, "the inspection was never made"
    return [entry["payload"]["slug"] for entry in entries(target)]


def before_the_verifier(tmp_path, request, held, findings) -> list[str]:
    """The inspection a run makes before its judging stage, read off what it
    held for the run's completion."""
    run = pre_stage_run(tmp_path, request.getfixturevalue("pre_stage_harness"), "run",
                        findings=list(findings), **held.configured())
    assert run.code == 0
    return [one["slug"] for one in held_record(run)["findings"]]


def at_completion(tmp_path, request, held, findings) -> list[str]:
    target, _ = filing_driven(tmp_path, request.getfixturevalue("pre_stage_harness"),
                              "target", findings=findings, **held.configured())
    return [entry["payload"]["slug"] for entry in entries(target)]


def beside_the_change(slug: str) -> dict:
    return a_run_finding(slug, [SIBLING_FILE], f"zzz-body of {slug}")


ROUTES = {
    "the-broad-inspection": Route(lambda slug: brief(slug=slug), broadly),
    "the-inspection-after-a-story": Route(
        lambda slug: a_post_story_finding(slug=slug), after_a_story),
    "the-inspection-before-the-verifier": Route(beside_the_change, before_the_verifier),
    "the-filing-at-completion": Route(beside_the_change, at_completion),
}


@pytest.fixture
def drops(monkeypatch) -> list[inspection.Drop]:
    """Every finding left out as already filed, through the one decision every
    inspection and the completion filing make."""
    found: list[inspection.Drop] = []
    deciding = inspection.already_filed

    def deciding_and_recording(*asked, **keywords):
        drop = deciding(*asked, **keywords)
        if drop is not None:
            found.append(drop)
        return drop

    monkeypatch.setattr(inspection, "already_filed", deciding_and_recording)
    return found


@pytest.mark.parametrize("route", sorted(ROUTES))
def test_a_finding_an_adapter_reports_is_left_out_and_one_with_another_slug_is_filed(
        route, held, tmp_path, request, drops, no_model):
    """The drop says which of the tracker's items the finding already is."""
    same = ROUTES[route].finding("zzz-the-one-already-filed")
    other = ROUTES[route].finding("zzz-the-one-nobody-has-filed")
    assert key_of(same) != key_of(other)
    address = held.file(same)

    let_through = ROUTES[route].drive(tmp_path, request, held, [same, other])

    assert let_through == [other["slug"]]
    (drop,) = drops
    assert drop.reason == ALREADY_FILED
    assert address in drop.detail and same["title"] in drop.detail, drop.detail


def by_hand(held: Tracker, tmp_path: Path, one: dict, name: str = "target"):
    """`one` filed by hand into a target of its own, and that target."""
    target = target_repository(tmp_path, name=name)
    return brief_filing.file_brief(one, held.block, target,
                                   harness_mirror(tmp_path)), target


def test_hand_filing_finds_a_brief_an_adapter_reports_and_files_one_with_another_slug(
        held, tmp_path):
    same = brief(slug="zzz-the-one-already-filed")
    other = brief(slug="zzz-the-one-nobody-has-filed")
    address = held.file(same)

    found, target = by_hand(held, tmp_path, same)
    assert found.outcome == brief_filing.ALREADY_FILED, found
    assert found.tracker_key == address
    assert address in report_text(found)
    assert entries(target) == []

    filed, target = by_hand(held, tmp_path, other, name="another-slug")
    assert filed.outcome == brief_filing.FILED, filed
    assert [entry["key"] for entry in entries(target)] == [key_of(other)]


@pytest.mark.parametrize("completed", [False, True], ids=["rejected", "completed"])
def test_a_rejected_brief_keeps_its_like_out_and_a_completed_one_does_not(
        completed, held, tmp_path):
    """The adapter decides which of its items count as filed, so the same
    brief is recognised where it was rejected and filed where it was
    completed. Each case is the other's control."""
    same = brief(slug="zzz-the-one-already-filed")
    held.file(same)
    held.closing(held.ledger, completed=completed)

    outcome, _ = by_hand(held, tmp_path, same)

    assert outcome.dedupe_ran, outcome.unchecked
    assert outcome.outcome == (brief_filing.FILED if completed
                               else brief_filing.ALREADY_FILED), outcome


# ==========================================================================
# Which keys an item is known by
# ==========================================================================

AN_ADDRESS = "https://tracker.invalid/issues/17"

#: How a configured command's item can carry the key a finding is filed
#: under, and whether the finding is recognised by it.
CARRIED = {
    "its-own-key": (lambda key: {"key": key}, True),
    "a-key-it-is-filed-under": (
        lambda key: {"key": AN_ADDRESS, "filed_under": ["zzz-another-key", key]}, True),
    "only-other-keys": (
        lambda key: {"key": AN_ADDRESS, "filed_under": ["zzz-another-key"]}, False),
    "no-key-it-is-filed-under": (lambda key: {"key": AN_ADDRESS}, False),
}


@pytest.mark.parametrize("carried", sorted(CARRIED))
def test_a_configured_commands_item_is_known_by_its_key_and_every_key_it_is_filed_under(
        carried, tmp_path):
    composes, recognised = CARRIED[carried]
    one = brief()
    item = {**composes(key_of(one)), "title": "zzz-what-the-tracker-calls-it",
            "paths": one["paths"]}
    command, _ = conftest.fake_filed_query(tmp_path / "query", [item])

    found = inspecting(tmp_path, act=writes(one),
                       config=configuration(**{filed_query.COMMAND_KEY: command}))

    assert found.filed_slugs == ([] if recognised else [one["slug"]])
    assert (item["key"] in found.detail(ALREADY_FILED)) is recognised


def test_the_first_item_reported_under_a_shared_key_is_the_one_a_drop_names():
    first = filed_query.Item("zzz-1", "the first", filed_under=("shared",))
    second = filed_query.Item("zzz-2", "the second", filed_under=("shared", "its own"))

    known = filed_query.by_every_key([first, second])

    assert known == {"zzz-1": first, "shared": first, "zzz-2": second, "its own": second}


def test_the_shape_takes_the_keys_an_item_is_filed_under_as_a_list_of_texts():
    """The shipped shape is the subject: the field is optional, and anything
    but a list of texts in it is refused."""
    shape = schema_validator.load_schema(filed_query.ITEMS_SCHEMA)

    def problems(**carrying) -> list[str]:
        item = {"key": "k", "title": "t", **carrying}
        return schema_validator.validate({"items": [item]}, shape)

    assert problems() == []
    assert problems(filed_under=["zzz-a-key"]) == []
    assert problems(filed_under="zzz-a-key")
    assert problems(filed_under=[7])


def test_a_key_marker_quoted_in_a_code_block_is_not_one_the_issue_is_filed_under():
    """A brief quoting another's markers is not that brief. The marker on a
    line of its own beside the block is the control."""
    quoted, own = (tracker_jobs.marker_line(f"{tracker_jobs.KEY_MARKER_PREFIX}{key}")
                   for key in ("zzz-quoted", "zzz-own"))
    body = f"It quotes another's marker:\n\n```\n{quoted}\n```\n"

    quoting = tracker_jobs.filed_item("k", "t", body, ())
    filed = tracker_jobs.filed_item("k", "t", f"{body}\n{own}\n", ())

    assert "filed_under" not in quoting
    assert filed["filed_under"] == ["zzz-own"]


# ==========================================================================
# A story's own brief
# ==========================================================================


def test_a_storys_own_brief_is_linked_from_a_clone_that_holds_no_entry_for_it(
        held, tmp_path):
    """One clone files it and records its key. A second, whose queue and
    receipts hold nothing of it, finds the tracker reporting it already filed
    and records the same key, and the tracker still holds the one issue."""
    root = build_harness(tmp_path / "planning-harness", (ADDING, PRESERVING))
    config = {"workflow": ADDING["name"], **held.block}

    def linked(clone: str) -> tuple[tuple, Path]:
        target = target_repository(tmp_path, name=clone)
        plan = a_plan_on_disk(tmp_path / f"{clone}-plans")
        assert recorded_on(plan.read_text(encoding="utf-8")) == ("", "")
        assert own_brief.link("a-process", [plan], config, target, root) == [plan]
        return recorded_on(plan.read_text(encoding="utf-8")), target

    recorded, filed_from = linked("files-it")
    again, finds_it = linked("finds-it")

    assert recorded[0] and again == recorded
    assert len(conftest.tracker_ledger(held.ledger)["issues"]) == 1
    # What each clone holds is what makes the second the case this is about:
    # the first landed an entry, and the second has none of any kind.
    assert outbox.entry_files(outbox.receipts_dir(filed_from)) != []
    assert outbox.entry_files(outbox.receipts_dir(finds_it)) == []
    assert entries(finds_it) == []
