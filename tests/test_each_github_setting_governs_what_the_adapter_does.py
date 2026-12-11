"""Each setting the GitHub adapter declares governs what the adapter does.

The adapter's declaration is the one place a setting's name, kind and default
are stated, so the cases here are read from it: one per declared setting, and
a setting declared later with no scenario below fails its own case, naming it.
Each case drives the job the setting bears on against the fake `gh` the suite
writes, twice — once with the setting at its declared default and once at a
value this module supplies — and holds what the fake saw each time to what
that value says should happen. The two drives must also differ, so a setting
the adapter reads and then ignores is told from one it obeys.

Where one drive observes nothing — no board, no field written, no trusted
pass, no pause — the other drive, against the same fake and the same
question, observes it. That is the control showing the nothing is the
setting's doing rather than a fake that cannot show it.

Every drive runs the adapter in this process, and the fake is started through
the interpreter running the suite, so every case runs alike on Windows, macOS
and Linux. No case waits: the pause before a refused read is asked again is
recorded rather than taken.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pytest

import adapters
import conftest
import github_tracker
import item_update
import tracker
import tracker_jobs

DECLARED = github_tracker.ADAPTER.declared()
DEFAULTS = github_tracker.ADAPTER.defaults()
BY_NAME = {setting.name: setting for setting in github_tracker.SETTINGS}

#: The board's Status field and its owner, each at the declared default.
STATUS = DEFAULTS["status_field"]
DEFAULT_OWNER = DEFAULTS["project_owner"]

#: What this module supplies. Each carries the token `xyzzy`, so nothing the
#: adapter would pick for itself can be what an observation shows.
BOARD = "4917"
OTHER_OWNER = "xyzzy-owner"
STAGE_FIELD = "xyzzy Stage"
INBOX = "xyzzy Inbox"
REVIEW = "xyzzy Review"
LATER = "xyzzy Later"
KIND = "xyzzy-kind"
PATH_PREFIX = "xyzzy-src/"
PATH = f"{PATH_PREFIX}asked-about.py"
SYNC_KEY = "xyzzy-sync-key"
STORY = "story-xyzzy"
REVIEWER = "xyzzy-reviewer"
REPOSITORY = f"{OTHER_OWNER}/xyzzy-repository"
COMMIT = "c0ffee"
TREE = "0a1b2c3d4e"
SEARCHED = ("xyzzy-src/first.py", "xyzzy-src/second.py")

#: The briefs a filing hands the adapter: a plain one, one of a kind, one of a
#: kind about a path, and one carrying every classification a board field may
#: be written from.
PLAIN_BRIEF = {"title": "xyzzy: a brief"}
KIND_BRIEF = {**PLAIN_BRIEF, "category": KIND}
PATHED_BRIEF = {**KIND_BRIEF, "paths": [PATH]}
FULL_BRIEF = {**PLAIN_BRIEF, **{attribute: f"xyzzy-{attribute}" for attribute in
                                ("category", "severity", "confidence", "effort",
                                 "workflow", "area")}}


def brief_field(attribute: str) -> str:
    """The board field this module names for one classification of a brief."""
    return f"xyzzy {attribute} field"


def item_column(status: str) -> str:
    """The column this module names for one status an item is moved to."""
    return f"xyzzy {status}"


#: Every option a board here offers: each text default the declaration
#: states, and each column and classification this module supplies.
OPTIONS = sorted(
    {value for value in DEFAULTS.values() if isinstance(value, str) and value}
    | {INBOX, REVIEW, LATER}
    | {item_column(status) for status in item_update.STATUSES}
    | {value for key, value in FULL_BRIEF.items() if key != "title"})

#: Every field a board here offers, each a single select over `OPTIONS`.
FIELDS = [STATUS, STAGE_FIELD,
          *(brief_field(key) for key in FULL_BRIEF if key != "title")]


def boards(*owners: str) -> dict:
    """One board numbered `BOARD` for each owner, keyed as the fake keys them."""
    return {f"{owner}/{BOARD}": {
        "id": f"PVT_{owner}", "title": f"the board {owner} owns",
        "fields": [{"id": f"PVTSSF_{at}", "name": name, "type": "SINGLE_SELECT",
                    "options": [{"id": f"PVTSSO_{at}_{index}", "name": option}
                                for index, option in enumerate(OPTIONS)]}
                   for at, name in enumerate(FIELDS)],
        "items": []} for owner in owners}


def an_issue(number: int, body: str = "") -> dict:
    """An open issue the fake holds before anything is asked of it."""
    return {"number": number, "title": f"xyzzy: issue {number}", "body": body,
            "labels": [], "url": f"https://xyzzy.invalid/issues/{number}",
            "state": "OPEN", "stateReason": None}


@dataclass(frozen=True)
class Fake:
    """The fake `gh` one drive asks, and what it holds."""

    environment: dict
    ledger: Path

    def ask(self, job: str, question: dict, block: dict) -> conftest.TrackerRun:
        return conftest.run_tracker_job(
            job, question, conftest.tracker_settings(**block), self.environment)

    def held(self) -> dict:
        return conftest.tracker_ledger(self.ledger)


def a_fake(directory: Path, *, projects: dict | None = None, issues=(),
           refused: str = "", posts_as: str = "") -> Fake:
    environment, ledger = conftest.fake_tracker(directory, projects=projects)
    if refused:
        environment[conftest.TRACKER_FAIL_VARIABLE] = refused
    if posts_as:
        environment[conftest.TRACKER_POSTS_AS_VARIABLE] = posts_as
    if issues:
        conftest.rewrite_tracker_ledger(
            ledger, lambda state: state["issues"].extend(issues))
    return Fake(environment, ledger)


def filed(directory: Path, block: dict, brief: dict, projects=None) -> Fake:
    """The fake after the adapter filed `brief` through it."""
    fake = a_fake(directory, projects=projects)
    run = fake.ask(tracker.SYNC, {"key": SYNC_KEY, "payload": brief}, block)
    assert run.returncode == 0, run.stderr
    return fake


def boards_holding_an_item(fake: Fake) -> list[str]:
    return sorted(key for key, board in fake.held()["projects"].items()
                  if board["items"])


def fields_written(fake: Fake) -> dict:
    """Each board field an item holds a value under, by the board's own name
    for it, matched by the adapter's own rule for field names."""
    written = {}
    for board in fake.held()["projects"].values():
        for item in board["items"]:
            for one in board["fields"]:
                for key, value in item.items():
                    if (key not in ("id", "url") and value
                            and github_tracker.same_field_name(key, one["name"])):
                        written[one["name"]] = value
    return written


# --------------------------------------------------------------------------
# What each scenario observes
# --------------------------------------------------------------------------

def boards_filed_onto(directory, block, monkeypatch):
    return boards_holding_an_item(filed(
        directory, block, PLAIN_BRIEF, boards(DEFAULT_OWNER, OTHER_OWNER)))


def fields_written_on_filing(brief: dict):
    def observe(directory, block, monkeypatch):
        return fields_written(filed(directory, block, brief, boards(DEFAULT_OWNER)))
    return observe


def labels_on_filing(brief: dict):
    def observe(directory, block, monkeypatch):
        return filed(directory, block, brief).held()["issues"][0]["labels"]
    return observe


def moved_to(status: str):
    def observe(directory, block, monkeypatch):
        fake = a_fake(directory, projects=boards(DEFAULT_OWNER),
                      issues=[an_issue(1)])
        run = fake.ask(tracker.ITEM, {"key": "1", "story_id": STORY,
                                      "status": status}, block)
        assert run.returncode == 0, run.stderr
        return fields_written(fake)
    return observe


def pass_found_by_lookup(directory, block, monkeypatch):
    """Whether a pass posted by `REVIEWER`, who owns no repository here, is found."""
    fake = a_fake(directory, posts_as=REVIEWER)
    posted = fake.ask(tracker.PASS, {"commit": COMMIT, "tree": TREE,
                                     "repo": REPOSITORY}, block)
    assert posted.returncode == 0, posted.stderr
    found = fake.ask(tracker.LOOKUP, {"tree": TREE, "commits": [COMMIT],
                                      "repo": REPOSITORY}, block)
    creator = json.loads(found.stdout)["creator"] if found.returncode == 0 else None
    return found.returncode, creator


def searched_with_matches(directory, block, monkeypatch):
    """The limits asked, the searches made and the items answered, for a
    scope whose every path one open issue carries the marker of."""
    fake = a_fake(directory, issues=[
        an_issue(number, f"<!-- {github_tracker.PATH_MARKER_PREFIX}{path} -->")
        for number, path in enumerate(SEARCHED, start=1)])
    run = fake.ask(tracker.QUERY, {"paths": list(SEARCHED)}, block)
    assert run.returncode == 0, run.stderr
    limits = tuple(argv[argv.index("--limit") + 1] for argv in
                   conftest.tracker_invocations(fake.ledger, conftest.ISSUE_LIST_CALL))
    return limits, len(fake.held()["searches"]), len(json.loads(run.stdout)["items"])


def searches_for_a_scope(directory, block, monkeypatch):
    """How many searches a scope costs where one open issue carries the marker
    of each of its paths, so a search for several of them is shown to answer
    for any by what it answered and no search more is asked to find out."""
    _, searches, _ = searched_with_matches(directory, block, monkeypatch)
    return searches


def state_after_a_close(directory, block, monkeypatch):
    """The state of an open issue once the close job is asked about it."""
    fake = a_fake(directory, issues=[an_issue(1)])
    run = fake.ask(tracker.CLOSE, {"key": "1"}, block)
    assert run.returncode == 0, run.stderr
    return fake.held()["issues"][0]["state"]


def attempts_at_a_refused_read(directory, block, monkeypatch):
    fake = a_fake(directory, issues=[an_issue(1)], refused=conftest.ISSUE_VIEW_CALL)
    run = fake.ask(tracker.QUERY, {"key": "1"}, block)
    return run.returncode, len(conftest.tracker_attempts(
        fake.ledger, conftest.ISSUE_VIEW_CALL))


class PausesAsked:
    """Stands in for the clock module the adapter pauses through: each pause
    asked is recorded and none is taken; everything else is the real module's."""

    def __init__(self, real):
        self.real = real
        self.asked: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.asked.append(seconds)

    def __getattr__(self, name: str):
        return getattr(self.real, name)


#: The adapter's own clock module, kept before any case stands in for it.
ADAPTER_CLOCK = github_tracker.time


def pauses_before_a_refused_read_is_asked_again(directory, block, monkeypatch):
    pauses = PausesAsked(ADAPTER_CLOCK)
    monkeypatch.setattr(github_tracker, "time", pauses)
    fake = a_fake(directory, issues=[an_issue(1)], refused=conftest.ISSUE_VIEW_CALL)
    fake.ask(tracker.QUERY, {"key": "1"}, block)
    return tuple(pauses.asked)


# --------------------------------------------------------------------------
# One scenario per declared setting
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Scenario:
    """How one setting is driven, and what each value of it should show.

    `changed` is the value this module supplies, as the configuration reader
    holds one. `observe` drives the adapter against a fake under a tracker
    block and returns what the fake saw. `expected` is what that should be
    for a value of the setting as the adapter reads it. `support` is what
    the rest of the block carries for the setting to bear on anything.
    """

    changed: object
    observe: Callable
    expected: Callable
    support: dict = field(default_factory=dict)


ON_THE_BOARD = {"project": BOARD}


def brief_field_scenario(attribute: str) -> Scenario:
    return Scenario(
        changed=brief_field(attribute), support=ON_THE_BOARD,
        observe=fields_written_on_filing(FULL_BRIEF),
        expected=lambda value: {value: FULL_BRIEF[attribute]} if value else {})


def item_column_scenario(status: str) -> Scenario:
    return Scenario(
        changed=item_column(status), support=ON_THE_BOARD,
        observe=moved_to(status), expected=lambda value: {STATUS: value})


def searches_expected(value: int) -> tuple:
    searches = 1 if value > len(SEARCHED) else 1 + len(SEARCHED)
    return (str(value),) * searches, searches, len(SEARCHED)


SCENARIOS: dict[str, Scenario] = {
    "project": Scenario(
        changed=BOARD, observe=boards_filed_onto,
        expected=lambda value: [f"{DEFAULT_OWNER}/{value}"] if value else []),
    "project_owner": Scenario(
        changed=OTHER_OWNER, support=ON_THE_BOARD, observe=boards_filed_onto,
        expected=lambda value: [f"{value}/{BOARD}"]),
    "status_field": Scenario(
        changed=STAGE_FIELD, support={**ON_THE_BOARD, "new_item_column": INBOX},
        observe=fields_written_on_filing(PLAIN_BRIEF),
        expected=lambda value: {value: INBOX}),
    "label": Scenario(
        changed="xyzzy-label", observe=labels_on_filing(PLAIN_BRIEF),
        expected=lambda value: [value]),
    "category_label_prefix": Scenario(
        changed="xyzzy-kinds/", observe=labels_on_filing(KIND_BRIEF),
        expected=lambda value: [DEFAULTS["label"], f"{value}{KIND}"]),
    "new_item_column": Scenario(
        changed=INBOX, support=ON_THE_BOARD,
        observe=fields_written_on_filing(PLAIN_BRIEF),
        expected=lambda value: {STATUS: value} if value else {}),
    "review_column": Scenario(
        changed=REVIEW, support={**ON_THE_BOARD, "deferred_column": LATER},
        observe=fields_written_on_filing(PLAIN_BRIEF),
        expected=lambda value: {STATUS: value} if value else {}),
    "deferred_column": Scenario(
        changed=LATER,
        support={**ON_THE_BOARD, "new_item_column": INBOX,
                 "review_column": REVIEW, "deferring_categories": [KIND]},
        observe=fields_written_on_filing(KIND_BRIEF),
        expected=lambda value: {STATUS: value or INBOX}),
    "deferring_categories": Scenario(
        changed=[KIND],
        support={**ON_THE_BOARD, "review_column": REVIEW, "deferred_column": LATER},
        observe=fields_written_on_filing(KIND_BRIEF),
        expected=lambda value: {STATUS: LATER if KIND in value else REVIEW}),
    "overriding_path_prefixes": Scenario(
        changed=[PATH_PREFIX],
        support={**ON_THE_BOARD, "review_column": REVIEW, "deferred_column": LATER,
                 "deferring_categories": [KIND]},
        observe=fields_written_on_filing(PATHED_BRIEF),
        expected=lambda value: {STATUS: REVIEW if any(
            PATH.startswith(prefix) for prefix in value) else LATER}),
    "category_field": brief_field_scenario("category"),
    "severity_field": brief_field_scenario("severity"),
    "confidence_field": brief_field_scenario("confidence"),
    "effort_field": brief_field_scenario("effort"),
    "workflow_field": brief_field_scenario("workflow"),
    "area_field": brief_field_scenario("area"),
    "planning_column": item_column_scenario(item_update.PLANNING),
    "planned_column": item_column_scenario(item_update.PLANNED),
    "in_progress_column": item_column_scenario(item_update.IN_PROGRESS),
    "ready_to_merge_column": item_column_scenario(item_update.READY_TO_MERGE),
    "trusted_accounts": Scenario(
        changed=[REVIEWER], observe=pass_found_by_lookup,
        expected=lambda value: (0, REVIEWER) if REVIEWER in value else (1, None)),
    # A batch holding the whole scope, so one search is asked where the page
    # does not fill and the scope is re-asked a path at a time where it does.
    "search_limit": Scenario(
        changed=str(len(SEARCHED)), support={"search_batch": str(len(SEARCHED))},
        observe=searched_with_matches, expected=searches_expected),
    "search_batch": Scenario(
        changed="1", observe=searches_for_a_scope,
        expected=lambda value: -(-len(SEARCHED) // value)),
    tracker_jobs.CLOSE_MERGED_BRIEFS_KEY: Scenario(
        changed=next(one for one in BY_NAME[tracker_jobs.CLOSE_MERGED_BRIEFS_KEY].choices
                     if one != DEFAULTS[tracker_jobs.CLOSE_MERGED_BRIEFS_KEY]),
        observe=state_after_a_close,
        expected=lambda value: "CLOSED" if value == tracker_jobs.CLOSE_ON else "OPEN"),
    "read_attempts": Scenario(
        changed="5", observe=attempts_at_a_refused_read,
        expected=lambda value: (1, value)),
    "read_retry_seconds": Scenario(
        changed="0.25", observe=pauses_before_a_refused_read_is_asked_again,
        expected=lambda value: (value,) * (DEFAULTS["read_attempts"] - 1)
        if value else ()),
}


def test_the_scenarios_name_exactly_the_settings_the_adapter_declares():
    assert sorted(SCENARIOS) == sorted(DECLARED)


@pytest.mark.parametrize("name", DECLARED)
def test_each_declared_setting_governs_what_the_adapter_does(
        name, tmp_path, monkeypatch):
    assert name in SCENARIOS, (
        f"the GitHub adapter declares {name} and no scenario here drives it, "
        "so nothing shows it governs what the adapter does")
    scenario = SCENARIOS[name]
    supplied, problem = adapters.read_value(BY_NAME[name], scenario.changed)
    assert problem == "", problem
    assert supplied != DEFAULTS[name], (
        f"the value supplied for {name} is its declared default, so the two "
        "drives could not differ")
    observed = {}
    for drive, value in (("at-the-default", DEFAULTS[name]),
                         ("at-the-supplied-value", scenario.changed)):
        block = {**scenario.support, name: value}
        read = conftest.tracker_settings(**block)[name]
        observed[drive] = scenario.observe(tmp_path / drive, block, monkeypatch)
        assert observed[drive] == scenario.expected(read), (name, drive, read)
    assert observed["at-the-default"] != observed["at-the-supplied-value"], name
