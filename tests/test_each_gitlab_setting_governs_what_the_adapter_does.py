"""Each setting the GitLab adapter declares governs what the adapter does.

The adapter's declaration is the one place a setting's name, kind and default
are stated, so the cases here are read from it: one per declared setting, and
a setting declared later with no scenario below fails its own case, naming it.
Each case drives the job the setting bears on against the fake `glab` the
suite writes, twice — once with the setting at its declared default and once
at a value this module supplies — and holds what the fake saw each time to
what that value says should happen. The two drives must also differ, so a
setting the adapter reads and then ignores is told from one it obeys.

Where one drive observes nothing — no host named, no status label, no trusted
pass, no pause — the other drive, against the same fake and the same question,
observes it. That is the control showing the nothing is the setting's doing
rather than a fake that cannot show it.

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
import gitlab_tracker
import item_update
import tracker
import tracker_jobs

DECLARED = gitlab_tracker.ADAPTER.declared()
DEFAULTS = gitlab_tracker.ADAPTER.defaults()
BY_NAME = {one.name: one for one in gitlab_tracker.SETTINGS}

scoped = conftest.gitlab_scoped

#: What this module supplies. Each carries the token `xyzzy`, so nothing the
#: adapter would pick for itself can be what an observation shows.
A_HOST = "gitlab.xyzzy.invalid"
A_PROJECT = "xyzzy-group/xyzzy-subgroup/xyzzy-project"
A_SCOPE = "xyzzy-status"
INBOX = "xyzzy Inbox"
REVIEW = "xyzzy Review"
LATER = "xyzzy Later"
KIND = "xyzzy-kind"
PATH_PREFIX = "xyzzy-src/"
PATH = f"{PATH_PREFIX}asked-about.py"
SYNC_KEY = "xyzzy-sync-key"
STORY = "story-xyzzy"
REVIEWER = "xyzzy-reviewer"
A_DEVELOPER = "xyzzy-developer"
COMMIT = "c0ffee"
TREE = "0a1b2c3d4e"
A_REJECTION_LABEL = "xyzzy-rejected"

PLAIN_BRIEF = {"title": "xyzzy: a brief"}
KIND_BRIEF = {**PLAIN_BRIEF, "category": KIND}
PATHED_BRIEF = {**KIND_BRIEF, "paths": [PATH]}
FULL_BRIEF = {**PLAIN_BRIEF, **{part: f"xyzzy-{part}" for part in
                                tracker_jobs.CLASSIFICATION}}

#: The role the developer this module seeds is a member at, and a role at
#: least as high as it among those `trusted_minimum_role` offers, read from
#: the declaration.
DEVELOPER_ROLE = "developer"
assert DEVELOPER_ROLE in BY_NAME["trusted_minimum_role"].choices


@dataclass(frozen=True)
class Fake:
    """The fake `glab` one drive asks, and what it holds."""

    environment: dict
    ledger: Path

    def ask(self, job: str, question: dict, block: dict,
            extra: dict | None = None) -> conftest.TrackerRun:
        return conftest.run_gitlab_job(job, question, conftest.gitlab_settings(**block),
                                       {**self.environment, **(extra or {})})

    def issues(self) -> list[dict]:
        return conftest.glab_issues(self.ledger)


def a_fake(directory: Path, *, tier: str = conftest.GITLAB_FREE) -> Fake:
    environment, ledger = conftest.fake_glab(directory, tier=tier, projects=[A_PROJECT])
    return Fake(environment, ledger)


def filed(directory: Path, block: dict, brief: dict) -> Fake:
    """The fake after the adapter filed `brief` through it."""
    fake = a_fake(directory)
    run = fake.ask(tracker.SYNC, {"key": SYNC_KEY, "payload": brief}, block)
    assert run.returncode == 0, run.stderr
    return fake


def in_scope(labels, scope: str) -> list[str]:
    return sorted(one for one in labels if scope and one.startswith(scoped(scope, "")))


# --------------------------------------------------------------------------
# What each scenario observes
# --------------------------------------------------------------------------

def hosts_named(directory, block, monkeypatch):
    """Every host a filing's glab calls named."""
    fake = filed(directory, block, PLAIN_BRIEF)
    return sorted({one["host"] for one in conftest.glab_requests(fake.ledger)})


def project_filed_into(directory, block, monkeypatch):
    (issue,) = filed(directory, block, PLAIN_BRIEF).issues()
    return issue["project"]


def labels_on_filing(brief: dict):
    def observe(directory, block, monkeypatch):
        (issue,) = filed(directory, block, brief).issues()
        return sorted(issue["labels"])
    return observe


def status_labels_on_filing(brief: dict):
    def observe(directory, block, monkeypatch):
        (issue,) = filed(directory, block, brief).issues()
        return in_scope(issue["labels"], A_SCOPE)
    return observe


def moved_to(status: str):
    def observe(directory, block, monkeypatch):
        fake = a_fake(directory)
        iid = conftest.seed_glab_issue(fake.ledger)
        run = fake.ask(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                                      "status": status}, block)
        assert run.returncode == 0, run.stderr
        return in_scope(conftest.glab_issue(fake.ledger, iid)["labels"], A_SCOPE)
    return observe


def rejected_briefs_reported(directory, block, monkeypatch):
    """The briefs a dedupe answer reports from among two closed ones, one
    carrying the declared rejection label and one this module's."""
    fake = a_fake(directory)
    marker = tracker_jobs.marker_line(tracker_jobs.PATH_MARKER_PREFIX + PATH)
    label = DEFAULTS["label"]
    for rejection in (DEFAULTS["rejected_label"], A_REJECTION_LABEL):
        conftest.seed_glab_issue(fake.ledger, description=marker, state="closed",
                                 labels=[label, rejection])
    run = fake.ask(tracker.QUERY, {"paths": [PATH]}, block)
    assert run.returncode == 0, run.stderr
    reported = {item["key"] for item in json.loads(run.stdout)["items"]}
    return sorted(next(one for one in issue["labels"] if one != label)
                  for issue in fake.issues()
                  if conftest.glab_issue_address(issue["iid"]) in reported)


def links_recorded(directory, block, monkeypatch):
    """The link a filing waiting on a blocker records, from the blocker's
    side, against a fake on the tier that offers both kinds."""
    fake = a_fake(directory, tier=conftest.GITLAB_PREMIUM)
    blocker = conftest.seed_glab_issue(fake.ledger)
    run = fake.ask(tracker.SYNC, {"key": SYNC_KEY, "payload": PLAIN_BRIEF,
                                  "blockers": [conftest.glab_issue_address(blocker)]},
                   block)
    assert run.returncode == 0, run.stderr
    (link,) = conftest.glab_ledger(fake.ledger)["links"]
    blocker_end = [conftest.GLAB_REMOTE_PROJECT, blocker]
    side = "from-the-blocker" if link["source"] == blocker_end else "from-the-filing"
    return link["link_type"], side


def pass_found_by_lookup(poster: str, role: str | None):
    """Whether a pass posted by `poster`, a member at `role` or none, is found."""
    def observe(directory, block, monkeypatch):
        fake = a_fake(directory)
        if role:
            conftest.seed_glab_member(fake.ledger, poster, role)
        posted = fake.ask(tracker.PASS, {"commit": COMMIT, "tree": TREE}, block,
                          {conftest.GLAB_POSTS_AS_VARIABLE: poster})
        assert posted.returncode == 0, posted.stderr
        found = fake.ask(tracker.LOOKUP, {"tree": TREE, "commits": [COMMIT]}, block)
        creator = json.loads(found.stdout)["creator"] if found.returncode == 0 else None
        return found.returncode, creator
    return observe


def state_after_a_close(directory, block, monkeypatch):
    """The state of an open issue once the close job is asked about it."""
    fake = a_fake(directory)
    iid = conftest.seed_glab_issue(fake.ledger)
    run = fake.ask(tracker.CLOSE, {"key": str(iid)}, block)
    assert run.returncode == 0, run.stderr
    return conftest.glab_issue(fake.ledger, iid)["state"]


def attempts_at_a_refused_read(directory, block, monkeypatch):
    fake = a_fake(directory)
    iid = conftest.seed_glab_issue(fake.ledger)
    run = fake.ask(tracker.QUERY, {"key": str(iid)}, block,
                   {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_READ})
    return run.returncode, len(conftest.glab_requests(fake.ledger,
                                                      conftest.GLAB_ISSUE_READ))


def pauses_before_a_refused_read_is_asked_again(directory, block, monkeypatch):
    asked: list[float] = []
    monkeypatch.setattr(gitlab_tracker, "time", conftest.TimeModuleWith(sleep=asked.append))
    fake = a_fake(directory)
    iid = conftest.seed_glab_issue(fake.ledger)
    fake.ask(tracker.QUERY, {"key": str(iid)}, block,
             {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_READ})
    return tuple(asked)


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


ON_THE_BOARD = {"status_scope": A_SCOPE}


def held_on_filing(brief: dict, part: str):
    """Where a filing of `brief` holds `part`: the issue's labels, and the
    values its description carries under the part's hidden marker."""
    prefix = tracker_jobs.CLASSIFICATION_MARKER_PREFIXES[part]

    def observe(directory, block, monkeypatch):
        (issue,) = filed(directory, block, brief).issues()
        return sorted(issue["labels"]), tracker_jobs.marker_values(issue["description"], prefix)
    return observe


def held_where_the_scope_says(part: str, value: str) -> tuple[list[str], list[str]]:
    """Worked out by hand for story-304: a part with a scope is held in its
    scoped label and, the kind aside, in no marker; with none, in its marker.
    The kind's marker records the kind the brief was filed under, so it is
    written either way, and the kind's own label is applied only where no
    scope holds the kind."""
    labels = [DEFAULTS["label"]]
    if not (part == "category" and value):
        labels.append(DEFAULTS["category_label_prefix"] + FULL_BRIEF["category"])
    if value:
        labels.append(scoped(value, FULL_BRIEF[part]))
    marked = [FULL_BRIEF[part]] if part == "category" or not value else []
    return sorted(labels), marked


def classification_scenario(part: str) -> Scenario:
    return Scenario(
        changed=f"xyzzy-{part}-scope", observe=held_on_filing(FULL_BRIEF, part),
        expected=lambda value: held_where_the_scope_says(part, value))


def column_scenario(status: str) -> Scenario:
    return Scenario(
        changed=f"xyzzy {status}", support=ON_THE_BOARD, observe=moved_to(status),
        expected=lambda value: [scoped(A_SCOPE, value)])


def level_of(role: str) -> int:
    return gitlab_tracker.ROLES[role]


SCENARIOS: dict[str, Scenario] = {
    "host": Scenario(
        changed=A_HOST, observe=hosts_named, expected=lambda value: [value]),
    "project": Scenario(
        changed=A_PROJECT, observe=project_filed_into,
        expected=lambda value: value or conftest.GLAB_REMOTE_PROJECT),
    "label": Scenario(
        changed="xyzzy-label", observe=labels_on_filing(PLAIN_BRIEF),
        expected=lambda value: [value]),
    "category_label_prefix": Scenario(
        changed="xyzzy-kinds/", observe=labels_on_filing(KIND_BRIEF),
        expected=lambda value: sorted([DEFAULTS["label"], f"{value}{KIND}"])),
    "rejected_label": Scenario(
        changed=A_REJECTION_LABEL, observe=rejected_briefs_reported,
        expected=lambda value: [value] if value else []),
    "status_scope": Scenario(
        changed=A_SCOPE, support={"new_item_column": INBOX},
        observe=labels_on_filing(PLAIN_BRIEF),
        expected=lambda value: sorted([DEFAULTS["label"]]
                                      + ([scoped(value, INBOX)] if value else []))),
    "new_item_column": Scenario(
        changed=INBOX, support=ON_THE_BOARD, observe=status_labels_on_filing(PLAIN_BRIEF),
        expected=lambda value: [scoped(A_SCOPE, value)] if value else []),
    "review_column": Scenario(
        changed=REVIEW, support={**ON_THE_BOARD, "deferred_column": LATER},
        observe=status_labels_on_filing(PLAIN_BRIEF),
        expected=lambda value: [scoped(A_SCOPE, value)] if value else []),
    "deferred_column": Scenario(
        changed=LATER,
        support={**ON_THE_BOARD, "new_item_column": INBOX, "review_column": REVIEW,
                 "deferring_categories": [KIND]},
        observe=status_labels_on_filing(KIND_BRIEF),
        expected=lambda value: [scoped(A_SCOPE, value or INBOX)]),
    "deferring_categories": Scenario(
        changed=[KIND],
        support={**ON_THE_BOARD, "review_column": REVIEW, "deferred_column": LATER},
        observe=status_labels_on_filing(KIND_BRIEF),
        expected=lambda value: [scoped(A_SCOPE, LATER if KIND in value else REVIEW)]),
    "overriding_path_prefixes": Scenario(
        changed=[PATH_PREFIX],
        support={**ON_THE_BOARD, "review_column": REVIEW, "deferred_column": LATER,
                 "deferring_categories": [KIND]},
        observe=status_labels_on_filing(PATHED_BRIEF),
        expected=lambda value: [scoped(A_SCOPE, REVIEW if any(
            PATH.startswith(prefix) for prefix in value) else LATER)]),
    **{f"{part}_scope": classification_scenario(part) for part in tracker_jobs.CLASSIFICATION},
    "planning_column": column_scenario(item_update.PLANNING),
    "planned_column": column_scenario(item_update.PLANNED),
    "in_progress_column": column_scenario(item_update.IN_PROGRESS),
    "ready_to_merge_column": column_scenario(item_update.READY_TO_MERGE),
    "dependency_link": Scenario(
        changed=next(one for one in BY_NAME["dependency_link"].choices
                     if one != DEFAULTS["dependency_link"]),
        observe=links_recorded,
        expected=lambda value: ((gitlab_tracker.BLOCKS, "from-the-blocker")
                                if value == gitlab_tracker.BLOCKS
                                else (gitlab_tracker.RELATES_TO, "from-the-filing"))),
    "trusted_minimum_role": Scenario(
        changed=DEVELOPER_ROLE, observe=pass_found_by_lookup(A_DEVELOPER, DEVELOPER_ROLE),
        expected=lambda value: ((0, A_DEVELOPER)
                                if level_of(DEVELOPER_ROLE) >= level_of(value)
                                else (1, None))),
    "trusted_accounts": Scenario(
        changed=[REVIEWER], observe=pass_found_by_lookup(REVIEWER, None),
        expected=lambda value: (0, REVIEWER) if REVIEWER in value else (1, None)),
    tracker_jobs.CLOSE_MERGED_BRIEFS_KEY: Scenario(
        changed=next(one for one in BY_NAME[tracker_jobs.CLOSE_MERGED_BRIEFS_KEY].choices
                     if one != DEFAULTS[tracker_jobs.CLOSE_MERGED_BRIEFS_KEY]),
        observe=state_after_a_close,
        expected=lambda value: "closed" if value == tracker_jobs.CLOSE_ON else "opened"),
    "read_attempts": Scenario(
        changed="5", observe=attempts_at_a_refused_read,
        expected=lambda value: (1, value)),
    "read_retry_seconds": Scenario(
        changed="0.25", observe=pauses_before_a_refused_read_is_asked_again,
        expected=lambda value: (value,) * (DEFAULTS["read_attempts"] - 1) if value else ()),
}


def test_the_scenarios_name_exactly_the_settings_the_adapter_declares():
    assert sorted(SCENARIOS) == sorted(DECLARED)


@pytest.mark.parametrize("name", DECLARED)
def test_each_declared_setting_governs_what_the_adapter_does(name, tmp_path, monkeypatch):
    assert name in SCENARIOS, (
        f"the GitLab adapter declares {name} and no scenario here drives it, "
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
        read = conftest.gitlab_settings(**block)[name]
        observed[drive] = scenario.observe(tmp_path / drive, block, monkeypatch)
        assert observed[drive] == scenario.expected(read), (name, drive, read)
    assert observed["at-the-default"] != observed["at-the-supplied-value"], name
