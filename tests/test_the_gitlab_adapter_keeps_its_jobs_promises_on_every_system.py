"""The GitLab adapter keeps the promises its jobs make, on every system.

Each case drives the adapter in this process against the suite's one fake
`glab` (conftest's), so nothing here needs bash, jq or a network, and each runs
alike on Windows, macOS and Linux. What a case holds is read from the fake's
own record of what it was asked and what it now holds, never from the
adapter's account of what it did. The fake answers as GitLab does where a
wrong design would differ: its search reads every term as AND and matches a
term anywhere, so it answers issues that merely mention a key; its pages hold
at most what GitLab's do; and on the Free tier, its default, it keeps every
label of a scope rather than dropping the others.

  * **The configuration.** A tracker block naming the adapter with every
    setting at its declared default is accepted, and a setting the adapter
    does not declare, a value of the wrong kind or a value outside a setting's
    declared choices is refused before any work, naming it and, for a choice,
    every choice.
  * **Sync.** One entry filed twice lands on one issue, also where the answer
    to the request that created the issue was lost; an issue carrying the key
    anywhere but in its key marker is never landed on; where several issues
    carry the key marker, the earliest filed is landed on; an entry whose key
    finds nothing lands on the issue one of its aliases finds and changes
    nothing on it; an entry whose blockers are not a list of issue references
    is refused before glab is asked anything, whether its key is new, already
    filed, or filed under an alias, with the refusal the outbox marks failed.
    A new issue carries every label it is filed with in the one request
    that creates it; an issue found under its own key gains, in one edit, only
    the labels it lacks, none in a scope it already holds one in, and nothing
    is written where nothing is missing.
  * **Query.** The dedupe answer reads the open briefs and the rejected closed
    ones rather than searching, attributes exactly the asked paths each
    carries, reads every page until one comes back short, and fails rather than
    shortening where a page cannot be read. A fetch answers the key that
    names the issue when handed back, its label and the brief recorded on it:
    the issue's number, by any form of reference, where it is in the project
    a bare number names, and its address where it is in another project.
  * **Item.** A document replaces the story's earlier projection and keeps
    every marker; a status replaces every label in the status scope, moves
    nothing where no scope is set, and is refused where it is unknown or has no
    column; the document is written before the status.
  * **Pass.** A success status named for the pass is posted on the commit in
    the project and on the host the question names, with the text GitHub's
    pass carries.
  * **The seam.** Every glab call goes through the one bounded run with the
    time its job has left, and nothing but glab is started; a job past its
    bound answers as a command killed at it; a refused read is asked again up
    to the configured attempts and a refused write is made once; a failure
    carries a bounded tail of what glab said; an absent glab fails each job
    with guidance; and no issue body travels on glab's command line.

Every absence asserted here sits beside its control, named where it stands.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import adapters
import command_transport
import command_words
import conftest
import filed_query
import github_tracker
import gitlab_tracker
import harness_config
import item_update
import launching
import outbox
import outbox_sweep
import process_tree
import schema_validator
import tracker
import tracker_jobs
import test_inspection as producer
import test_the_github_adapter_keeps_its_jobs_promises_on_every_system as github_promises
from conftest import KILL_BOUND_SECONDS, LONGER_THAN_ANY_BOUND
from test_filed_query import knows_nothing

setting = conftest.gitlab_setting
scoped = conftest.gitlab_scoped

REPO_ROOT = Path(gitlab_tracker.__file__).resolve().parents[1]

DECLARED = gitlab_tracker.ADAPTER.declared()
DEFAULTS = gitlab_tracker.ADAPTER.defaults()

#: The shape the dedupe answer is held to, as the harness reads it, whichever
#: adapter answers.
ITEMS_SHAPE = schema_validator.load_schema(filed_query.ITEMS_SCHEMA, REPO_ROOT)

HOST = setting("host")
PROJECT = setting("project")
LABEL = setting("label")
CATEGORY_LABEL_PREFIX = setting("category_label_prefix")
REJECTED_LABEL = setting("rejected_label")
STATUS_SCOPE = setting("status_scope")
NEW_ITEM_COLUMN = setting("new_item_column")
PLANNED_COLUMN = setting("planned_column")
READ_ATTEMPTS = setting("read_attempts")
TRUSTED_ACCOUNTS = setting("trusted_accounts")
CLASSIFICATION_SCOPES = {part: setting(f"{part}_scope")
                         for part in tracker_jobs.CLASSIFICATION}

#: What this module supplies. Each carries `xyzzy`, so nothing the adapter
#: would choose for itself can be what an observation shows.
KEY = "xyzzy-sync-key-0001"
ALIAS = "xyzzy-earlier-key-0002"
STORY = "story-xyzzy"
A_SCOPE = "xyzzy-status"
INBOX = "xyzzy Inbox"
ELSEWHERE = "xyzzy Elsewhere"
A_KIND = "xyzzy-kind"
NESTED = "xyzzy-group/xyzzy-subgroup/xyzzy-project"
A_HOST = "gitlab.xyzzy.invalid"
ANOTHER_PROJECT = "xyzzy-elsewhere/xyzzy-other"
ANOTHER_HOST = "gitlab.elsewhere.invalid"
COMMIT = "c0ffee" * 6 + "c0ff"
TREE = "7ee5" * 10
RUNNER = "xyzzy-runner 9.8.7"
PATH_A, PATH_B, PATH_C, PATH_Z = ("xyzzy-src/a.py", "xyzzy-src/b.py",
                                  "xyzzy-src/c.py", "xyzzy-src/z.py")

A_BRIEF = {"title": "xyzzy: the parser drops a token", "body": "It drops the last one.",
           "paths": [PATH_A], "category": A_KIND}
FULL_BRIEF = {"title": "xyzzy: a brief carrying every classification",
              "body": "Each part of it is classified.",
              **{part: f"xyzzy-{part}-value" for part in tracker_jobs.CLASSIFICATION}}

#: A block naming the project the fake's remote names, so a job reads no
#: project first and its first glab call is the one its work begins with.
NAMED_PROJECT = {PROJECT: conftest.GLAB_REMOTE_PROJECT}


def an_entry(key: str, payload: dict | None = None, **rest) -> dict:
    return {"key": key, "identity": {"kind": "finding"}, "state": "pending",
            "payload": A_BRIEF if payload is None else payload, **rest}


def run(job: str, question, environment: dict, tmp_path, *, block: dict | None = None,
        extra: dict | None = None, timeout: float = 60.0) -> conftest.TrackerRun:
    """One job of the adapter against the fake, under settings `block` reads as."""
    return conftest.run_gitlab_job(job, question, conftest.gitlab_settings(**(block or {})),
                                   {**environment, **(extra or {})}, timeout=timeout,
                                   cwd=tmp_path)


def address_of(answer: conftest.TrackerRun) -> str:
    assert answer.returncode == 0, answer.stderr
    return answer.stdout.strip().splitlines()[-1]


def query_of(request: dict) -> dict:
    """The query a request's endpoint carries, each name with its one value."""
    return {name: values[-1]
            for name, values in parse_qs(urlsplit(request["endpoint"]).query).items()}


def requests_since(ledger: Path, count: int, call: str | None = None) -> list[dict]:
    """The requests the fake was made after its first `count`."""
    return [one for one in conftest.glab_requests(ledger)[count:]
            if call is None or one["call"] == call]


def writes(requests: list[dict]) -> list[dict]:
    return [one for one in requests if one["method"] != "GET"]


def labels_listed(text: str) -> list[str]:
    """The labels a request body names, as GitLab reads a comma-separated list."""
    return [one.strip() for one in str(text or "").split(",") if one.strip()]


def key_marker(key: str) -> str:
    return tracker_jobs.marker_line(tracker_jobs.KEY_MARKER_PREFIX + key)


def latest_iid(ledger: Path) -> int:
    return conftest.glab_issues(ledger)[-1]["iid"]


def change_issue(ledger: Path, iid: int, **changes) -> None:
    def change(state: dict) -> None:
        for one in state["issues"]:
            if one["project"] == conftest.GLAB_REMOTE_PROJECT and one["iid"] == iid:
                one.update(changes)
    conftest.rewrite_glab_ledger(ledger, change)


def every_label_filed(block: dict, brief: dict) -> list[str]:
    """Every label a filing of `brief` under `block` carries, worked out by hand."""
    settings = conftest.gitlab_settings(**block)
    wanted = [settings[LABEL]]
    if brief.get("category"):
        wanted.append(settings[CATEGORY_LABEL_PREFIX] + brief["category"])
    wanted += [scoped(settings[name], brief[part])
               for part, name in CLASSIFICATION_SCOPES.items()
               if settings[name] and brief.get(part)]
    if settings[STATUS_SCOPE] and settings[NEW_ITEM_COLUMN]:
        wanted.append(scoped(settings[STATUS_SCOPE], settings[NEW_ITEM_COLUMN]))
    return wanted


# ===========================================================================
# The configuration
# ===========================================================================

def as_configured(value):
    """A declared default as the configuration reader hands one over."""
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


def test_a_block_naming_gitlab_with_every_setting_at_its_default_is_accepted(tmp_path):
    root = tmp_path / "target"
    (root / ".harness").mkdir(parents=True)
    every = {tracker.TRACKER_KEY: {
        adapters.ADAPTER_KEY: gitlab_tracker.NAME,
        **{name: as_configured(DEFAULTS[name]) for name in DECLARED}}}
    (root / ".harness" / "config.yaml").write_text(conftest.configuration_text(every),
                                                   encoding="utf-8")

    config = harness_config.load_config(root)

    assert set(config[tracker.TRACKER_KEY]) - {adapters.ADAPTER_KEY} == set(DECLARED)
    assert tracker.problems(config) == []
    choice = tracker.choose(config)
    assert choice.problems == ()
    assert choice.chosen.adapter.name == gitlab_tracker.NAME
    assert choice.chosen.settings == DEFAULTS
    for job in tracker.JOBS:
        carrier, problem = tracker.carrier(config, job)
        assert carrier is not None and problem == "", (job, problem)


SETTINGS_WITH_CHOICES = [one for one in gitlab_tracker.SETTINGS if one.choices]

#: Each refused: the setting, the value, the choices the refusal must list,
#: and whether it names the value — a setting the adapter does not declare is
#: refused naming the setting and every one declared instead.
REFUSED = [
    pytest.param("zzz_unheard_of", "zzz-anything", (), False, id="undeclared"),
    pytest.param(READ_ATTEMPTS, "zzz-not-a-number", (), True, id="wrong-kind-number"),
    pytest.param(TRUSTED_ACCOUNTS, "zzz-one-account-not-a-list", (), True,
                 id="wrong-kind-list"),
    *[pytest.param(one.name, "zzz-no-such-choice", one.choices, True,
                   id=f"outside-{one.name}") for one in SETTINGS_WITH_CHOICES],
]


def test_the_adapter_declares_settings_offering_choices():
    """What the parametrization below rests on: it has choices to refuse."""
    assert SETTINGS_WITH_CHOICES


@pytest.mark.parametrize("name, value, choices, names_value", REFUSED)
def test_a_setting_the_adapter_cannot_use_is_refused_before_any_work(
        name, value, choices, names_value):
    config = conftest.gitlab_block(**{name: value})

    problems = [one for one in tracker.problems(config) if name in one]

    assert len(problems) == 1, tracker.problems(config)
    if names_value:
        assert value in problems[0], problems[0]
    else:
        for declared in DECLARED:
            assert declared in problems[0], (declared, problems[0])
    for choice in choices:
        assert choice in problems[0].replace(value, ""), (choice, problems[0])
    for job in tracker.JOBS:
        carrier, problem = tracker.carrier(config, job)
        assert carrier is None, job
        assert name in problem, problem
    # The control: the same block without that value is refused by nothing.
    usable = conftest.gitlab_block()
    assert tracker.problems(usable) == []


@pytest.mark.parametrize("declared", SETTINGS_WITH_CHOICES, ids=lambda one: one.name)
def test_every_choice_a_setting_offers_is_read_as_itself(declared):
    """The control for the refusal above: each declared choice reads."""
    for choice in declared.choices:
        assert conftest.gitlab_settings(**{declared.name: choice})[declared.name] == choice


def test_an_entry_under_a_refused_block_reaches_no_glab_and_stays_pending(tmp_path):
    """Before any work: a sweep under a block refusing a choice asks the fake
    nothing and leaves the entry pending. The control is the same sweep under
    the block without it, which files the entry through the fake."""
    environment, ledger = conftest.fake_glab(tmp_path)
    target = producer.target_repository(tmp_path)
    queue = outbox.queue_dir(target)
    key = outbox.enqueue(queue, dict(A_BRIEF), {"kind": "xyzzy", "subject": "refused"})
    (refusing,) = SETTINGS_WITH_CHOICES[:1]

    with conftest.glab_environment(environment):
        outbox_sweep.sweep(target, conftest.gitlab_block(**{refusing.name: "zzz-no"}),
                           REPO_ROOT)
    assert conftest.glab_requests(ledger) == []
    assert outbox.entry_path(queue, key).is_file()

    with conftest.glab_environment(environment):
        summary = outbox_sweep.sweep(target, conftest.gitlab_block(), REPO_ROOT)
    assert key in summary.landed_keys
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE)


# ===========================================================================
# Sync: one entry, one issue
# ===========================================================================

def test_filing_one_entry_twice_lands_it_on_one_issue(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)

    first = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path))
    second = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path))

    (issue,) = conftest.glab_issues(ledger)
    assert first == second == conftest.glab_issue_address(issue["iid"])
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE)) == 1
    assert key_marker(KEY) in issue["description"].split("\n")


def test_a_filing_whose_answer_was_lost_after_the_issue_was_created_lands_on_it_next_time(
        tmp_path):
    """The fake creates the issue and loses the answer, as a dropped response
    would; the entry is left pending, and the next sweep's filing finds the
    issue by its key rather than creating a second."""
    environment, ledger = conftest.fake_glab(tmp_path)

    lost = run(tracker.SYNC, an_entry(KEY), environment, tmp_path,
               extra={conftest.GLAB_SILENT_VARIABLE: conftest.GLAB_ISSUE_CREATE})

    assert lost.returncode == command_transport.TRANSIENT_EXIT_CODE, lost
    assert lost.stdout.strip() == ""
    (created,) = conftest.glab_issues(ledger)

    retried = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path))

    assert retried == conftest.glab_issue_address(created["iid"])
    assert len(conftest.glab_issues(ledger)) == 1
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE)) == 1


#: Descriptions that carry the key, each somewhere other than in its marker.
DECOYS = {
    "in-prose": f"This issue mentions {KEY} in passing.",
    "in-a-longer-key": key_marker(f"{KEY}-and-more"),
    "in-a-url": f"See https://xyzzy.invalid/threads/{KEY}/latest for the thread.",
    "not-written-as-a-comment": f"{tracker_jobs.KEY_MARKER_PREFIX}{KEY}",
    "with-more-on-its-line": f"{key_marker(KEY)} and a sentence after it",
}


@pytest.mark.parametrize("decoy", sorted(DECOYS))
def test_an_issue_carrying_the_key_anywhere_but_in_its_key_marker_is_never_landed_on(
        decoy, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    seeded = conftest.seed_glab_issue(ledger, description=DECOYS[decoy],
                                      labels=[DEFAULTS[LABEL]])
    before = conftest.glab_issue(ledger, seeded)

    filed = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path))

    # The control: the fake's search answered the decoy, so the adapter was
    # offered it and had to tell it from an issue filed under the key.
    searches = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_SEARCH)
    assert any(seeded in one.get("answered", []) for one in searches), searches
    # The absence: it was not landed on and nothing on it changed.
    assert filed != conftest.glab_issue_address(seeded)
    assert len(conftest.glab_issues(ledger)) == 2
    assert conftest.glab_issue(ledger, seeded) == before


def test_where_several_issues_carry_the_key_marker_the_earliest_filed_is_landed_on(tmp_path):
    """The fake answers in the ascending order the adapter asks for, so this
    guards the choice, now the rule both adapters share, rather than telling
    the first issue answered from the earliest. A decoy filed before both is
    answered too, so the choice is made among the issues carrying the
    marker, not among every issue answered."""
    environment, ledger = conftest.fake_glab(tmp_path)
    decoy, earlier, later = conftest.seed_glab_issues(
        ledger, [DECOYS["in-prose"], f"filed first\n\n{key_marker(KEY)}",
                 f"filed again\n\n{key_marker(KEY)}"], labels=[DEFAULTS[LABEL]])
    before = conftest.glab_issue(ledger, later)

    landed = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path))

    # The premise: the search answered all three.
    searches = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_SEARCH)
    assert any({decoy, earlier, later} <= set(one.get("answered", [])) for one in searches), \
        searches
    assert landed == conftest.glab_issue_address(earlier)
    assert len(conftest.glab_issues(ledger)) == 3
    # The absence: the later issue is unchanged. The control: with the
    # earlier issue's marker taken away, the same filing lands on the later
    # one and changes it.
    assert conftest.glab_issue(ledger, later) == before
    change_issue(ledger, earlier, description="filed first, its marker since taken away")
    assert address_of(run(tracker.SYNC, an_entry(KEY), environment,
                          tmp_path)) == conftest.glab_issue_address(later)
    assert conftest.glab_issue(ledger, later) != before


def test_an_entry_whose_key_finds_nothing_lands_where_its_alias_is_filed_changing_nothing(
        tmp_path):
    """The entry carries a full classification, a status scope and a blocker,
    any of which would write to the issue it was filed on; landing under the
    alias writes none of them. The control is the same entry with no alias,
    which is filed afresh and has every one of them written."""
    environment, ledger = conftest.fake_glab(tmp_path)
    block = {STATUS_SCOPE: A_SCOPE, NEW_ITEM_COLUMN: INBOX,
             **{name: f"xyzzy-{part}" for part, name in CLASSIFICATION_SCOPES.items()}}
    earlier = address_of(run(tracker.SYNC, an_entry(ALIAS, {"title": "xyzzy: earlier"}),
                             environment, tmp_path))
    blocker = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))
    before = conftest.glab_ledger(ledger)

    landed = address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF, aliases=[ALIAS],
                                                   blockers=[blocker]),
                            environment, tmp_path, block=block))

    assert landed == earlier
    after = conftest.glab_ledger(ledger)
    assert after["issues"] == before["issues"]
    assert after["links"] == before["links"]
    assert writes(requests_since(ledger, len(before["invocations"]))) == []

    fresh = address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF, blockers=[blocker]),
                           environment, tmp_path, block=block))
    assert fresh != earlier
    assert sorted(conftest.glab_issue(ledger, latest_iid(ledger))["labels"]) == sorted(
        every_label_filed(block, FULL_BRIEF))
    assert len(conftest.glab_ledger(ledger)["links"]) == 1


def a_project_where_the_key_is(standing: str, tmp_path) -> tuple[dict, Path, str]:
    """The fake holding an issue the entry waits on and, by `standing`,
    nothing filed under the key or its alias, an issue carrying the key's own
    marker, or one carrying the alias's; answered with the waited-on issue's
    address."""
    environment, ledger = conftest.fake_glab(tmp_path)
    blocker = conftest.glab_issue_address(
        conftest.seed_glab_issue(ledger, description="xyzzy: an issue the entry waits on"))
    filed = {"filed": KEY, "under-an-alias": ALIAS}.get(standing)
    if filed:
        conftest.seed_glab_issue(ledger, description=f"filed earlier\n\n{key_marker(filed)}",
                                 labels=[DEFAULTS[LABEL]])
    return environment, ledger, blocker


@pytest.mark.parametrize("standing", github_promises.STANDING)
@pytest.mark.parametrize("malformed", sorted(github_promises.MALFORMED_BLOCKERS))
def test_a_malformed_blockers_list_is_refused_before_glab_is_asked_anything(
        malformed, standing, tmp_path):
    environment, ledger, _blocker = a_project_where_the_key_is(standing, tmp_path)
    count = len(conftest.glab_requests(ledger))

    answer = run(tracker.SYNC, an_entry(KEY, aliases=[ALIAS],
                                        blockers=github_promises.MALFORMED_BLOCKERS[malformed]),
                 environment, tmp_path)

    # Refused with the answer the outbox marks failed, not the transient one
    # it leaves pending, and saying why.
    assert answer.returncode not in (0, None, command_transport.TRANSIENT_EXIT_CODE), answer
    assert answer.stderr.strip()
    # The absence: glab was asked nothing at all; the control is the test
    # below, in which the same entry with a well-formed list asks it.
    assert requests_since(ledger, count) == []


@pytest.mark.parametrize("standing", github_promises.STANDING)
def test_the_same_entry_with_a_well_formed_blockers_list_is_filed_by_gitlab(standing, tmp_path):
    environment, ledger, blocker = a_project_where_the_key_is(standing, tmp_path)
    count = len(conftest.glab_requests(ledger))
    links = len(conftest.glab_ledger(ledger)["links"])

    address_of(run(tracker.SYNC, an_entry(KEY, aliases=[ALIAS], blockers=[blocker]),
                   environment, tmp_path))

    assert requests_since(ledger, count)
    recorded = 1 if github_promises.RECORDS_ITS_DEPENDENCY[standing] else 0
    assert len(conftest.glab_ledger(ledger)["links"]) == links + recorded


# ===========================================================================
# Sync: labels
# ===========================================================================

#: A block writing every label a filing can carry.
EVERY_LABEL = {STATUS_SCOPE: A_SCOPE, NEW_ITEM_COLUMN: INBOX,
               **{name: f"xyzzy-{part}" for part, name in CLASSIFICATION_SCOPES.items()}}


def test_a_new_issue_carries_every_label_it_is_filed_with_in_the_request_creating_it(
        tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    expected = every_label_filed(EVERY_LABEL, FULL_BRIEF)

    address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF), environment, tmp_path,
                   block=EVERY_LABEL))

    (issue,) = conftest.glab_issues(ledger)
    assert sorted(issue["labels"]) == sorted(expected)
    (create,) = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE)
    assert sorted(labels_listed(create["body"]["labels"])) == sorted(expected)
    # No second request carried any of them; the control is the test below,
    # in which the same reading finds the edit adding a label.
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT) == []


def test_an_issue_found_under_its_key_gains_only_labels_in_scopes_it_holds_none_in(
        tmp_path):
    """The issue already holds a status label and a severity label of its
    own; the filing adds, in one edit, the filing label, the category label
    and every other scope's label, and leaves those two scopes as they are."""
    environment, ledger = conftest.fake_glab(tmp_path)
    severity = CLASSIFICATION_SCOPES["severity"]
    held = [scoped(A_SCOPE, ELSEWHERE), scoped(EVERY_LABEL[severity], "xyzzy-held")]
    iid = conftest.seed_glab_issue(ledger, description=f"filed earlier\n\n{key_marker(KEY)}",
                                   labels=held)

    address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF), environment, tmp_path,
                   block=EVERY_LABEL))

    held_scopes = {A_SCOPE, EVERY_LABEL[severity]}
    missing = [one for one in every_label_filed(EVERY_LABEL, FULL_BRIEF)
               if not any(one.startswith(scoped(scope, "")) for scope in held_scopes)]
    (edit,) = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT)
    assert sorted(labels_listed(edit["body"]["add_labels"])) == sorted(missing)
    # Nothing is taken away; the control is a status move below, whose edit
    # the same reading finds taking labels away.
    assert "remove_labels" not in edit["body"]
    assert sorted(conftest.glab_issue(ledger, iid)["labels"]) == sorted(held + missing)
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE) == []


def test_nothing_is_written_to_an_issue_found_under_its_key_that_lacks_no_label(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    every = every_label_filed(EVERY_LABEL, FULL_BRIEF)
    iid = conftest.seed_glab_issue(ledger, description=key_marker(KEY), labels=every)

    address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF), environment, tmp_path,
                   block=EVERY_LABEL))

    assert writes(conftest.glab_requests(ledger)) == []
    # The control: the same issue lacking one of those labels is written once.
    change_issue(ledger, iid, labels=every[1:])
    count = len(conftest.glab_requests(ledger))
    address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF), environment, tmp_path,
                   block=EVERY_LABEL))
    (edit,) = writes(requests_since(ledger, count))
    assert labels_listed(edit["body"]["add_labels"]) == every[:1]


# ===========================================================================
# Query: what is filed
# ===========================================================================

def filed_brief(environment: dict, ledger: Path, tmp_path, key: str, paths) -> int:
    """One brief filed through the adapter's own sync job, so its markers are
    the ones the adapter writes; answered by its number."""
    address_of(run(tracker.SYNC, an_entry(key, {"title": f"xyzzy {key}",
                                                "body": f"what {key} says",
                                                "paths": list(paths),
                                                "category": A_KIND}),
                   environment, tmp_path))
    return latest_iid(ledger)


def answer_items(answer: conftest.TrackerRun) -> dict:
    assert answer.returncode == 0, answer.stderr
    return {item["key"]: item for item in json.loads(answer.stdout)["items"]}


def test_the_dedupe_answer_reports_open_briefs_and_rejected_closed_ones_with_their_paths(
        tmp_path):
    """Reported: an open brief, an open brief carrying more paths than asked,
    and a brief closed carrying the rejection label. Not reported: an open
    issue whose filing label was removed, a closed brief without the rejection
    label, and an open brief carrying no asked path. The controls for those
    absences are the reported ones, which differ from them in one respect
    each, and the two tests below, which report the first two of them."""
    environment, ledger = conftest.fake_glab(tmp_path)
    label, rejected = DEFAULTS[LABEL], DEFAULTS[REJECTED_LABEL]
    open_a = filed_brief(environment, ledger, tmp_path, "k-open-a", [PATH_A])
    open_abc = filed_brief(environment, ledger, tmp_path, "k-open-abc",
                           [PATH_A, PATH_B, PATH_C])
    unlabelled = filed_brief(environment, ledger, tmp_path, "k-unlabelled", [PATH_A])
    rejected_b = filed_brief(environment, ledger, tmp_path, "k-rejected-b", [PATH_B])
    closed_a = filed_brief(environment, ledger, tmp_path, "k-closed-a", [PATH_A])
    filed_brief(environment, ledger, tmp_path, "k-open-c", [PATH_C])
    change_issue(ledger, unlabelled, labels=[])
    change_issue(ledger, rejected_b, state="closed", labels=[label, rejected])
    change_issue(ledger, closed_a, state="closed")
    count = len(conftest.glab_requests(ledger))

    answered = run(tracker.QUERY, {"paths": [PATH_A, PATH_B, PATH_Z]}, environment, tmp_path)
    items = answer_items(answered)

    # The answer is in the shape the harness reads whichever adapter answers;
    # the control is an item missing what that shape requires, which the same
    # validation reports.
    document = json.loads(answered.stdout)
    assert schema_validator.validate(document, ITEMS_SHAPE) == []
    assert schema_validator.validate({"items": [{}]}, ITEMS_SHAPE)
    address = conftest.glab_issue_address
    assert set(items) == {address(open_a), address(open_abc), address(rejected_b)}
    assert items[address(open_a)]["paths"] == [PATH_A]
    assert items[address(open_abc)]["paths"] == [PATH_A, PATH_B]
    assert items[address(rejected_b)]["paths"] == [PATH_B]
    for iid in (open_a, open_abc, rejected_b):
        item, issue = items[address(iid)], conftest.glab_issue(ledger, iid)
        assert item["title"] == issue["title"]
        assert item["category"] == A_KIND
        assert "what k-" in item["summary"]
        # The markers the summary leaves out are on the issue it summarises.
        for marker in (tracker_jobs.PATH_MARKER_PREFIX, tracker_jobs.PAYLOAD_MARKER_PREFIX):
            assert marker in issue["description"]
            assert marker not in item["summary"]
    # Read, not searched: the answer made no search at all, where each filing
    # before it, the control, made one.
    assert requests_since(ledger, count, conftest.GLAB_ISSUE_SEARCH) == []
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_SEARCH)
    assert requests_since(ledger, count, conftest.GLAB_ISSUE_LIST)


def test_with_no_rejection_label_no_closed_brief_is_reported(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    open_a = filed_brief(environment, ledger, tmp_path, "k-open-a", [PATH_A])
    rejected_a = filed_brief(environment, ledger, tmp_path, "k-rejected-a", [PATH_A])
    change_issue(ledger, rejected_a, state="closed",
                 labels=[DEFAULTS[LABEL], DEFAULTS[REJECTED_LABEL]])
    count = len(conftest.glab_requests(ledger))

    items = answer_items(run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path,
                             block={REJECTED_LABEL: ""}))

    assert set(items) == {conftest.glab_issue_address(open_a)}
    listings = requests_since(ledger, count, conftest.GLAB_ISSUE_LIST)
    assert listings
    assert [one for one in listings if query_of(one).get("state") != "opened"] == []
    # The control: under the default rejection label the same brief is reported.
    assert conftest.glab_issue_address(rejected_a) in answer_items(
        run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path))


def test_with_an_empty_filing_label_every_open_issue_is_read(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    unlabelled = filed_brief(environment, ledger, tmp_path, "k-unlabelled", [PATH_A])
    change_issue(ledger, unlabelled, labels=[])

    items = answer_items(run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path,
                             block={LABEL: ""}))

    assert set(items) == {conftest.glab_issue_address(unlabelled)}
    # The control: under the default filing label the same issue is not read.
    assert answer_items(run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path)) == {}


def a_tracker_holding_three_pages(tmp_path) -> tuple[dict, Path, int]:
    """The fake holding one brief carrying a marker for `PATH_A`, filed first,
    so a listing newest first, GitLab's default, answers it last; and more open
    briefs filed after it than two of GitLab's pages hold, so it is on a third."""
    environment, ledger = conftest.fake_glab(tmp_path)
    oldest = filed_brief(environment, ledger, tmp_path, "k-oldest", [PATH_A])
    conftest.seed_glab_issues(
        ledger, [f"a brief about nothing asked, number {index}"
                 for index in range(2 * conftest.GITLAB_MOST_PER_PAGE)],
        labels=[DEFAULTS[LABEL]])
    return environment, ledger, oldest


def test_the_dedupe_answer_reads_every_page_until_one_comes_back_short(tmp_path):
    """The pages expected are worked out from the page size the adapter
    declares, as the fake answers it (never more than one of GitLab's pages),
    and the open briefs the fake holds: reading until a page comes back short
    asks every full page and then the one past them, which holds the rest of
    the briefs, or none where they fill whole pages. So the list holds at any
    page size up to GitLab's cap, and goes red where the adapter stops before
    the short page, as the brief filed first, answered last, also shows."""
    environment, ledger, oldest = a_tracker_holding_three_pages(tmp_path)
    count = len(conftest.glab_requests(ledger))
    size = min(gitlab_tracker.PAGE_SIZE, conftest.GITLAB_MOST_PER_PAGE)
    held = len([one for one in conftest.glab_issues(ledger, conftest.GLAB_REMOTE_PROJECT)
                if one["state"] == "opened" and DEFAULTS[LABEL] in one["labels"]])

    items = answer_items(run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path))

    assert set(items) == {conftest.glab_issue_address(oldest)}
    opened = [query_of(one) for one in requests_since(ledger, count, conftest.GLAB_ISSUE_LIST)
              if query_of(one).get("state") == "opened"]
    expected = [str(page) for page in range(1, held // size + 2)]
    # The tracker holds more than one page, so a reader stopping after the
    # first could not pass for one reading them all.
    assert len(expected) > 1, (held, size)
    assert [one["page"] for one in opened] == expected


def test_a_page_that_cannot_be_read_fails_the_dedupe_answer_rather_than_shortening_it(
        tmp_path, monkeypatch):
    """The adapter's answer fails, and the harness's own query of it knows
    nothing rather than knowing of no brief. The control is the test above:
    the same tracker, every page readable, answers the brief on the last
    page."""
    environment, ledger, _oldest = a_tracker_holding_three_pages(tmp_path)
    unreadable = {conftest.GLAB_UNREADABLE_PAGE_VARIABLE: "2"}

    failed = run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path, extra=unreadable)

    assert failed.returncode not in (0, None), failed
    assert failed.stdout.strip() == ""
    assert any(query_of(one).get("page") == "2"
               for one in conftest.glab_requests(ledger, conftest.GLAB_ISSUE_LIST))
    monkeypatch.setenv(conftest.GLAB_UNREADABLE_PAGE_VARIABLE, "2")
    with conftest.glab_environment(environment):
        answer = filed_query.query([PATH_A], conftest.gitlab_block(), target_root=tmp_path)
    assert knows_nothing(answer), answer


# ===========================================================================
# Query: one brief, by its key
# ===========================================================================

@pytest.mark.parametrize("form", ["number", "hash-and-number", "address"])
def test_a_fetch_by_any_form_of_reference_answers_the_number_its_label_and_the_brief(
        form, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    address = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path))
    number = str(latest_iid(ledger))
    key = {"number": number, "hash-and-number": f"#{number}", "address": address}[form]

    answer = run(tracker.QUERY, {"key": key}, environment, tmp_path)

    assert answer.returncode == 0, answer.stderr
    assert json.loads(answer.stdout) == {"key": number, "label": f"#{number}",
                                         "brief": A_BRIEF}


def test_a_fetch_by_address_reads_the_issue_in_the_project_and_on_the_host_it_names(
        tmp_path):
    """An address names its issue wherever it is: here a nested group's
    project, on the host the address names. The project the remote names
    holds an issue of the same number recording no brief, so an answer
    carrying the brief was read from the project the address names. That
    project is not the one a bare number names, so the key answered is the
    issue's address, which names it when handed back, and not its number,
    which would name the other issue."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    same_number = conftest.seed_glab_issue(ledger, description="written by a person")
    address = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                             block={PROJECT: NESTED}))
    (filed,) = conftest.glab_issues(ledger, NESTED)
    assert filed["iid"] == same_number
    count = len(conftest.glab_requests(ledger))

    answer = run(tracker.QUERY, {"key": address}, environment, tmp_path)

    assert answer.returncode == 0, answer.stderr
    assert json.loads(answer.stdout) == {"key": address,
                                         "label": f"#{filed['iid']}", "brief": A_BRIEF}
    (read,) = requests_since(ledger, count, conftest.GLAB_ISSUE_READ)
    assert read["host"] == conftest.GLAB_HOST


def test_an_issue_recording_no_brief_answers_without_one(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description="written by a person")

    answer = run(tracker.QUERY, {"key": str(iid)}, environment, tmp_path)

    assert answer.returncode == 0, answer.stderr
    assert json.loads(answer.stdout) == {"key": str(iid), "label": f"#{iid}"}


def test_a_key_naming_no_issue_fails_the_fetch(tmp_path):
    """The control is the fetch above of an issue that exists."""
    environment, _ledger = conftest.fake_glab(tmp_path)

    answer = run(tracker.QUERY, {"key": "#4917"}, environment, tmp_path)

    assert answer.returncode not in (0, None), answer
    assert answer.stdout.strip() == ""


# ===========================================================================
# Item: publishing a story onto its issue, and moving it
# ===========================================================================

FIRST_DOCUMENT = "xyzzy: the story as first planned"
SECOND_DOCUMENT = "xyzzy: the story as planned again"


def test_a_document_replaces_the_earlier_projection_and_keeps_every_marker(tmp_path):
    """The issue is filed waiting on a blocker, so its description carries a
    "Blocked by" line beside the markers; publishing twice leaves one
    projection, the second, and every line the filing wrote, each publish one
    edit."""
    environment, ledger = conftest.fake_glab(tmp_path)
    blocker = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))
    address = address_of(run(tracker.SYNC, an_entry(KEY, blockers=[blocker]),
                             environment, tmp_path))
    iid = latest_iid(ledger)
    filed = conftest.glab_issue(ledger, iid)["description"]
    assert blocker in filed

    for document in (FIRST_DOCUMENT, SECOND_DOCUMENT):
        count = len(conftest.glab_requests(ledger))
        published = run(tracker.ITEM, {"key": address, "story_id": STORY,
                                       "document": document}, environment, tmp_path)
        assert published.returncode == 0, published.stderr
        assert len(writes(requests_since(ledger, count))) == 1

    description = conftest.glab_issue(ledger, iid)["description"]
    assert SECOND_DOCUMENT in description
    assert FIRST_DOCUMENT not in description
    assert description.startswith(filed.rstrip("\n"))
    lines = description.split("\n")
    for prefix in (tracker_jobs.STORY_BEGIN_PREFIX, tracker_jobs.STORY_END_PREFIX):
        assert lines.count(tracker_jobs.marker_line(prefix + STORY)) == 1


def an_issue_in_the_status_scope(ledger: Path) -> tuple[int, list[str]]:
    """An issue holding two labels in the status scope and two outside it."""
    outside = [DEFAULTS[LABEL], scoped("xyzzy-other", "kept")]
    iid = conftest.seed_glab_issue(ledger, labels=[
        *outside, scoped(A_SCOPE, ELSEWHERE), scoped(A_SCOPE, "xyzzy Further")])
    return iid, outside


def test_a_status_replaces_every_label_in_the_status_scope_with_its_columns(tmp_path):
    """Against the fake's Free tier, which keeps every label of a scope, so
    the labels the move takes away are taken away by the adapter."""
    environment, ledger = conftest.fake_glab(tmp_path)
    iid, outside = an_issue_in_the_status_scope(ledger)
    moved_to = scoped(A_SCOPE, DEFAULTS[PLANNED_COLUMN])

    moved = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                               "status": item_update.PLANNED},
                environment, tmp_path, block={STATUS_SCOPE: A_SCOPE})

    assert moved.returncode == 0, moved.stderr
    assert sorted(conftest.glab_issue(ledger, iid)["labels"]) == sorted(outside + [moved_to])
    (edit,) = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT)
    assert labels_listed(edit["body"]["add_labels"]) == [moved_to]
    assert sorted(labels_listed(edit["body"]["remove_labels"])) == sorted(
        [scoped(A_SCOPE, ELSEWHERE), scoped(A_SCOPE, "xyzzy Further")])

    again = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                               "status": item_update.PLANNED},
                environment, tmp_path, block={STATUS_SCOPE: A_SCOPE})
    assert again.returncode == 0, again.stderr
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT)) == 1


def test_with_no_status_scope_a_status_moves_nothing_and_fails_nothing(tmp_path):
    """The control is the test above, where a scope is set and the same move
    writes."""
    environment, ledger = conftest.fake_glab(tmp_path)
    iid, _outside = an_issue_in_the_status_scope(ledger)
    before = conftest.glab_issue(ledger, iid)

    moved = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                               "status": item_update.PLANNED},
                environment, tmp_path, block={STATUS_SCOPE: ""})

    assert moved.returncode == 0, moved.stderr
    assert writes(conftest.glab_requests(ledger)) == []
    assert conftest.glab_issue(ledger, iid) == before


REFUSED_MOVES = [
    pytest.param("xyzzy-not-a-moment", {}, id="unknown-token"),
    pytest.param(item_update.PLANNED, {PLANNED_COLUMN: ""}, id="no-column"),
]


@pytest.mark.parametrize("scope", ["", A_SCOPE], ids=["no-scope", "a-scope"])
@pytest.mark.parametrize("status, block", REFUSED_MOVES)
def test_a_status_unknown_or_without_a_column_is_refused_whether_or_not_a_scope_is_set(
        status, block, scope, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    iid, _outside = an_issue_in_the_status_scope(ledger)

    refused = run(tracker.ITEM, {"key": str(iid), "story_id": STORY, "status": status},
                  environment, tmp_path, block={**block, STATUS_SCOPE: scope})

    assert refused.returncode not in (0, None), refused
    assert status in refused.stderr, refused.stderr
    assert writes(conftest.glab_requests(ledger)) == []
    # The control: a known moment with its column, under the same scope, is
    # carried out.
    known = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                               "status": item_update.PLANNED},
                environment, tmp_path, block={STATUS_SCOPE: scope})
    assert known.returncode == 0, known.stderr


def test_the_document_is_written_before_the_status(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    iid, _outside = an_issue_in_the_status_scope(ledger)

    both = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                              "document": FIRST_DOCUMENT, "status": item_update.PLANNED},
               environment, tmp_path, block={STATUS_SCOPE: A_SCOPE})

    assert both.returncode == 0, both.stderr
    edits = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT)
    assert [sorted(one["body"]) for one in edits] == [
        ["description"], ["add_labels", "remove_labels"]]

    # A status that cannot be honoured leaves the document it follows in place.
    refused = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                                 "document": SECOND_DOCUMENT,
                                 "status": "xyzzy-not-a-moment"},
                  environment, tmp_path, block={STATUS_SCOPE: A_SCOPE})
    assert refused.returncode not in (0, None), refused
    assert SECOND_DOCUMENT in conftest.glab_issue(ledger, iid)["description"]


# ===========================================================================
# Pass
# ===========================================================================

PLACES = [
    pytest.param({"repo": NESTED, "host": A_HOST}, {}, NESTED, A_HOST,
                 id="named-in-the-question"),
    pytest.param({}, {PROJECT: NESTED, HOST: A_HOST}, NESTED, A_HOST, id="configured"),
    pytest.param({"repo": NESTED, "host": A_HOST},
                 {PROJECT: ANOTHER_PROJECT, HOST: ANOTHER_HOST}, NESTED, A_HOST,
                 id="the-question-before-the-configuration"),
    pytest.param({"remote_url": f"https://{A_HOST}/{NESTED}.git"}, {}, NESTED, A_HOST,
                 id="read-off-an-https-remote"),
    pytest.param({"remote_url": f"git@{A_HOST}:{NESTED}.git"}, {}, NESTED, A_HOST,
                 id="read-off-an-ssh-remote"),
    pytest.param({"remote_url": f"git@{ANOTHER_HOST}:{ANOTHER_PROJECT}.git"},
                 {PROJECT: NESTED, HOST: A_HOST}, NESTED, A_HOST,
                 id="the-configuration-before-the-remote"),
    pytest.param({}, {}, conftest.GLAB_REMOTE_PROJECT, "", id="as-glab-reads-the-remote"),
]


@pytest.mark.parametrize("question, block, project, host", PLACES)
def test_a_pass_posts_a_success_status_naming_the_tree_in_the_project_on_the_host_named(
        question, block, project, host, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED, ANOTHER_PROJECT])

    posted = run(tracker.PASS, {"commit": COMMIT, "tree": TREE, "runner_version": RUNNER,
                                **question}, environment, tmp_path, block=block)

    assert posted.returncode == 0, posted.stderr
    (status,) = conftest.glab_ledger(ledger)["statuses"]
    assert (status["project"], status["sha"]) == (project, COMMIT)
    assert status["status"] == "success"
    assert status["name"] == tracker_jobs.PASS_CONTEXT
    assert status["description"] == github_tracker.pass_text(TREE, RUNNER)
    (request,) = conftest.glab_requests(ledger, conftest.GLAB_STATUS_CREATE)
    assert request["host"] == host


# ===========================================================================
# The seam
# ===========================================================================

def a_blocked_filing(tmp_path) -> tuple[dict, Path, dict]:
    """The fake holding a blocker, and an entry waiting on it: a filing that
    makes many glab calls, reads and writes both."""
    environment, ledger = conftest.fake_glab(tmp_path)
    blocker = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))
    return environment, ledger, an_entry(KEY, blockers=[blocker])


def test_every_glab_call_goes_through_the_bounded_run_with_the_time_its_job_has_left(
        tmp_path, monkeypatch):
    environment, ledger, entry = a_blocked_filing(tmp_path)
    bound = 60.0
    real = process_tree.run_bounded
    asked: list[tuple[list[str], float]] = []

    def recording(argv, timeout, **rest):
        asked.append(([str(word) for word in argv], timeout))
        return real(argv, timeout, **rest)

    monkeypatch.setattr(process_tree, "run_bounded", recording)

    answer = run(tracker.SYNC, entry, environment, tmp_path, timeout=bound)

    assert answer.returncode == 0, answer.stderr
    assert len(asked) == len(conftest.glab_requests(ledger)) > 1
    words = launching.glab_command(environ=environment)
    assert [argv[:len(words)] for argv, _ in asked] == [words] * len(asked)
    timeouts = [timeout for _, timeout in asked]
    assert all(0 < timeout <= bound for timeout in timeouts), timeouts
    # Each is what the job has left, so none is longer than the one before.
    assert timeouts == sorted(timeouts, reverse=True), timeouts


def test_the_adapter_starts_no_process_but_glab_for_any_job(tmp_path, monkeypatch):
    environment, ledger = conftest.fake_glab(tmp_path)
    conftest.seed_glab_member(ledger, "xyzzy-maintainer",
                              DEFAULTS[setting("trusted_minimum_role")])
    started: list[list[str]] = []
    starting = subprocess.Popen

    class Recording(starting):
        def __init__(self, args, *rest, **given):
            started.append([str(word) for word in
                            ([args] if isinstance(args, (str, bytes)) else args)])
            super().__init__(args, *rest, **given)

    monkeypatch.setattr(subprocess, "Popen", Recording)
    block = {STATUS_SCOPE: A_SCOPE}
    address = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                             block=block))
    poster = {conftest.GLAB_POSTS_AS_VARIABLE: "xyzzy-maintainer"}
    for job, question, extra in [
            (tracker.QUERY, {"paths": A_BRIEF["paths"]}, None),
            (tracker.QUERY, {"key": address}, None),
            (tracker.ITEM, {"key": address, "story_id": STORY, "document": "a document",
                            "status": item_update.PLANNED}, None),
            (tracker.PASS, {"commit": COMMIT, "tree": TREE}, poster),
            (tracker.LOOKUP, {"tree": TREE, "commits": [COMMIT]}, None)]:
        answer = run(job, question, environment, tmp_path, block=block, extra=extra)
        assert answer.returncode == 0, (job, answer.stderr)

    words = launching.glab_command(environ=environment)

    def not_glab(starts):
        return [argv for argv in starts if argv[:len(words)] != words]

    assert started
    assert not_glab(started) == []
    assert len(started) == len(conftest.glab_requests(ledger))
    # The control: a start of something else, made under the same recorder,
    # is reported by the same filter.
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert not_glab(started) == [[sys.executable, "-c", "pass"]]


#: One question for each job, and the first glab call it makes under a block
#: naming its project, so nothing is read before it.
QUESTIONS = {
    "sync": (tracker.SYNC, an_entry(KEY), conftest.GLAB_ISSUE_SEARCH),
    "dedupe": (tracker.QUERY, {"paths": [PATH_A]}, conftest.GLAB_ISSUE_LIST),
    "fetch": (tracker.QUERY, {"key": "1"}, conftest.GLAB_ISSUE_READ),
    "item": (tracker.ITEM, {"key": "1", "story_id": STORY, "document": "d"},
             conftest.GLAB_ISSUE_READ),
    "pass": (tracker.PASS, {"commit": COMMIT, "tree": TREE}, conftest.GLAB_STATUS_CREATE),
    "lookup": (tracker.LOOKUP, {"commits": [COMMIT], "tree": TREE},
               conftest.GLAB_STATUS_LIST),
}


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_a_job_held_past_its_bound_comes_back_stopped_at_it(name, tmp_path):
    """The fake sleeps far longer than the job's bound at the job's first
    call; the job answers as a command killed at its bound answers — stopped,
    with no exit status — rather than waiting the sleep out."""
    job, question, first_call = QUESTIONS[name]
    environment, ledger = conftest.fake_glab(tmp_path)
    conftest.seed_glab_issue(ledger)
    sleeping = {conftest.GLAB_SLEEP_VARIABLE:
                f"{first_call}{conftest.TRACKER_REFUSAL_SEPARATOR}{LONGER_THAN_ANY_BOUND}"}

    stopped = run(job, question, environment, tmp_path, block=NAMED_PROJECT, extra=sleeping,
                  timeout=KILL_BOUND_SECONDS)

    # The precondition: the job did reach the call the fake sleeps at.
    assert conftest.glab_requests(ledger, first_call), conftest.glab_requests(ledger)
    assert stopped.timed_out is True, stopped
    assert stopped.returncode is None, stopped


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_the_same_job_unheld_answers_with_an_exit_status(name, tmp_path):
    """The control for the bound case: the same job against the same fake,
    with nothing asleep, comes back with an exit status and is not stopped."""
    job, question, _first_call = QUESTIONS[name]
    environment, ledger = conftest.fake_glab(tmp_path)
    conftest.seed_glab_issue(ledger)

    answered = run(job, question, environment, tmp_path, block=NAMED_PROJECT)

    assert answered.timed_out is False, answered
    assert answered.returncode is not None, answered


def test_a_refused_read_is_asked_again_up_to_the_attempts_and_a_refused_write_once(
        tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    iid = conftest.seed_glab_issue(ledger)
    refusing = {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_READ}

    read = run(tracker.QUERY, {"key": str(iid)}, environment, tmp_path,
               block=NAMED_PROJECT, extra=refusing)

    assert read.returncode not in (0, None), read
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_READ)) == \
        DEFAULTS[READ_ATTEMPTS]
    assert conftest.GLAB_TOLD_TO_REFUSE in read.stderr, read.stderr

    for job, question, call in [
            (tracker.PASS, {"commit": COMMIT, "tree": TREE}, conftest.GLAB_STATUS_CREATE),
            (tracker.SYNC, an_entry(KEY), conftest.GLAB_ISSUE_CREATE)]:
        refused = run(job, question, environment, tmp_path, block=NAMED_PROJECT,
                      extra={conftest.GLAB_FAIL_VARIABLE: call})
        assert refused.returncode not in (0, None), (job, refused)
        assert len(conftest.glab_requests(ledger, call)) == 1, job
        assert conftest.GLAB_TOLD_TO_REFUSE in refused.stderr, refused.stderr


def test_a_read_refused_fewer_times_than_the_attempts_is_answered(tmp_path):
    """The control for the read above: asking again reaches an answer."""
    environment, ledger = conftest.fake_glab(tmp_path)
    iid = conftest.seed_glab_issue(ledger)
    refusals = DEFAULTS[READ_ATTEMPTS] - 1
    refusing = {conftest.GLAB_FAIL_VARIABLE:
                f"{conftest.GLAB_ISSUE_READ}{conftest.TRACKER_REFUSAL_SEPARATOR}{refusals}"}

    read = run(tracker.QUERY, {"key": str(iid)}, environment, tmp_path,
               block=NAMED_PROJECT, extra=refusing)

    assert read.returncode == 0, read.stderr
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_READ)) == refusals + 1


#: What glab says when it refuses: a beginning, far more than the adapter's
#: tail bound in between, and an end, each marked.
BEGINNING = "glab-refusal-begins-here"
ENDING = "glab-refusal-ends-here"
LONG_REFUSAL = (BEGINNING + " " + "x" * (tracker_jobs.ERROR_TAIL_LENGTH * 2) + " " + ENDING)
SHORT_REFUSAL = f"{BEGINNING} and {ENDING}"


def refusing_every_call(said: str):
    """A stand-in for the adapter's service seam that refuses every call with `said`."""
    def run_glab(args, *, input=None, timeout, cwd=None, env=None):
        return gitlab_tracker.GlabResult(1, "", said)
    return run_glab


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_a_refusal_carries_the_end_of_what_glab_said_and_not_all_of_it(
        name, monkeypatch, tmp_path):
    job, question, _first_call = QUESTIONS[name]
    monkeypatch.setattr(gitlab_tracker, "run_glab", refusing_every_call(LONG_REFUSAL))

    refused = conftest.run_gitlab_job(job, question, conftest.gitlab_settings(), {},
                                      cwd=tmp_path)

    assert refused.returncode not in (0, None), refused
    assert ENDING in refused.stderr, refused.stderr
    # The beginning is what the bound cuts off; the control is the short
    # refusal below, whose beginning the same job does carry.
    assert BEGINNING not in refused.stderr, refused.stderr
    assert len(refused.stderr) < len(LONG_REFUSAL)


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_a_short_refusal_is_carried_whole_and_only_a_sync_answers_it_as_transient(
        name, monkeypatch, tmp_path):
    """The control for the bound: nothing of a refusal inside it is cut. A
    sync's failure leaves its entry pending, so it answers with the code the
    transport reads that way; every other job's failure answers otherwise."""
    job, question, _first_call = QUESTIONS[name]
    monkeypatch.setattr(gitlab_tracker, "run_glab", refusing_every_call(SHORT_REFUSAL))

    refused = conftest.run_gitlab_job(job, question, conftest.gitlab_settings(), {},
                                      cwd=tmp_path)

    assert refused.returncode not in (0, None), refused
    assert SHORT_REFUSAL in refused.stderr, refused.stderr
    assert (refused.returncode == command_transport.TRANSIENT_EXIT_CODE) == \
        (job == tracker.SYNC), refused


def test_the_adapter_refuses_a_job_it_does_not_answer_to(tmp_path):
    """It refuses rather than guesses, asking glab nothing; the control is a
    job it does answer to, which asks the fake."""
    environment, ledger = conftest.fake_glab(tmp_path)
    unknown = "xyzzy-not-a-job"

    refused = run(unknown, {"key": "1"}, environment, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert unknown in refused.stderr, refused.stderr
    assert conftest.glab_requests(ledger) == []
    run(tracker.QUERY, {"key": "1"}, environment, tmp_path)
    assert conftest.glab_requests(ledger)


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_an_absent_glab_fails_the_job_saying_so_with_guidance(name, tmp_path):
    job, question, _first_call = QUESTIONS[name]
    missing = tmp_path / "no-glab-was-ever-installed-here"
    environment = {launching.GLAB_COMMAND_VARIABLE: command_words.join([str(missing)])}

    failed = conftest.run_gitlab_job(job, question, conftest.gitlab_settings(), environment,
                                     cwd=tmp_path)

    assert failed.returncode not in (0, None), failed
    assert missing.name in failed.stderr, failed.stderr
    assert launching.GLAB_GUIDANCE in failed.stderr, failed.stderr


A_BODY_SENTENCE = "This sentence belongs to a brief whose body no command line could carry. "
A_DOCUMENT_SENTENCE = "This sentence belongs to a story published onto that brief's issue. "


def longer_than_any_windows_command_line(sentence: str) -> str:
    return sentence * (launching.WINDOWS_COMMAND_LINE_LIMIT // len(sentence) + 2)


def words_carrying(ledger: Path, text: str) -> list[str]:
    """Every argv word the fake was started with that carries `text`."""
    return [word for request in conftest.glab_requests(ledger) for word in request["argv"]
            if text in word]


def test_no_issue_body_travels_on_glabs_command_line(tmp_path):
    long_body = longer_than_any_windows_command_line(A_BODY_SENTENCE)
    long_document = longer_than_any_windows_command_line(A_DOCUMENT_SENTENCE)
    assert len(long_body) > launching.WINDOWS_COMMAND_LINE_LIMIT
    environment, ledger = conftest.fake_glab(tmp_path)
    blocker = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))

    address = address_of(run(tracker.SYNC, an_entry(KEY, {
        "title": "xyzzy: a brief too long for a command line", "body": long_body},
        blockers=[blocker]), environment, tmp_path))
    published = run(tracker.ITEM, {"key": address, "story_id": STORY,
                                   "document": long_document}, environment, tmp_path)
    assert published.returncode == 0, published.stderr

    description = conftest.glab_issue(ledger, latest_iid(ledger))["description"]
    # The control: the body and the document reached the fake whole.
    assert long_body in description
    assert long_document in description
    # The absence: neither travelled as an argument.
    assert words_carrying(ledger, A_BODY_SENTENCE) == []
    assert words_carrying(ledger, A_DOCUMENT_SENTENCE) == []
    # The control for that scan: the key does travel on glab's command line,
    # in the search for it, and the same scan finds it.
    assert words_carrying(ledger, KEY)
