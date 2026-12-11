"""The GitLab adapter keeps the promises its jobs make, on every system.

Each case drives the adapter in this process against the suite's one fake
`glab` (conftest's), and the suite's one fake `ssh` beside it, so nothing here
needs bash, jq, a network or the machine's own SSH settings, and each runs
alike on Windows, macOS and Linux. What a case holds is read from the fakes'
own records of what they were asked and what they now hold, never from the
adapter's account of what it did. The fake `glab` answers as GitLab does where a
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
    to the request that created the issue was lost, and where the brief's
    body leaves a code block open; an issue carrying the key
    anywhere but in its key marker on a line of its own outside every fenced
    code block is never landed on, under the entry's own key or an alias, a
    marker quoted in a block closed or left open among them; where several
    issues carry the key marker, the earliest filed is landed on, and where
    one of them answers a number that cannot be read the entry waits, nothing
    is written, and the failure names the search and the number; an entry
    whose key finds nothing lands on the issue one of its aliases finds and
    changes nothing on it; an entry whose blockers are not a list of issue
    references is refused before glab is asked anything, whether its key is
    new, already filed, or filed under an alias, with the refusal the outbox
    marks failed. A new issue carries every label it is filed with in the
    one request that creates it; an issue found under its own key gains, in
    one edit, only the labels it lacks, none in a scope it already holds one
    in, and nothing is written where nothing is missing; the kind's own label
    is among them only where no scope holds the kind. A Blocked-by line
    quoted in a code block is not counted as written, and the line is
    written above the key marker that stands outside every block. A sync
    that found its issue and then answered transiently names the issue on
    the line a filing command marks an item already made with.
  * **Query.** The dedupe answer reads the open briefs and the rejected closed
    ones rather than searching, attributes exactly the asked paths each
    carries on a line of its own outside every fenced code block and reports
    no brief whose only marker for a path is quoted in one, with the kind each
    was filed under and a summary that opens as its body does where a fetch
    reads it, reads every page until one comes back short, and names every
    asked path as unchecked where a page cannot be read, beside the briefs
    the pages before it held. A fetch answers the key that
    names the issue when handed back, its label and the brief recorded on it:
    the issue's number, by any form of reference, where it is in the project
    a bare number names, and its address where it is in another project.
  * **Item.** A document replaces the story's earlier projection and keeps
    every marker; a status replaces every label in the status scope, moves
    nothing where no scope is set, and is refused where it is unknown or has no
    column; a question carrying both a document and a status is refused
    before glab is asked anything, since story-307 has each travel in a
    question of its own.
  * **Pass.** A success status named for the pass is posted on the commit,
    with the text GitHub's pass carries. A pass asked as a completed run asks
    it lands in the project its push address names rather than the project
    the tracker block names; the question's own project comes first, and the
    configured project, then glab's, serve a question with no push address.
    A push address naming no GitLab project — a folder on this machine, a
    file:// address whatever host it names, a drive path, a push handed to a
    helper program, or a path no project could have — is refused before
    anything is started, in one line naming the commit, and no line a pass
    prints carries a credential the address held. A pass pushed to a form git
    reads as asking the same server for the same project — a slash after the
    colon or at the end, an empty port — is posted, and found by a lookup,
    where one pushed to the plain scp-like form is, and a host in brackets is
    read whole. The server is the question's, else the configured one, else
    the one the push address reaches, and only the last asks ssh, about the
    host as git hands it, without brackets: a nickname reaches the server ssh
    names, a host ssh could read as an option is never handed to it,
    bracketed or not, and GitLab's server for SSH over port 443 reads as the
    main server it stands for however it was read — ssh's answer, an HTTPS
    address's host, or the host as written where ssh gives no answer. Where
    ssh gives no answer the host is otherwise used as written, and a failed
    post, or a lookup that finds no pass, says why, naming the server used;
    a lookup where ssh answered, whose question names its server, or which
    finds a pass says nothing about ssh.
  * **The seam.** Every glab call goes through the one bounded run with the
    time its job has left, and so does ssh; nothing but glab is started, and
    ssh only for a job whose server or link comes from an SSH push address; a job
    past its bound answers as a command killed at it, ssh's wait included,
    unless it is a question asking what is filed that had read some briefs,
    which answers those; a refused read is asked again up to the configured
    attempts and a refused write is made once; a failure carries a bounded
    tail of what glab said; an absent glab fails each job with guidance; and
    no issue body travels on glab's command line.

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
import markdown_fences
import outbox
import outbox_sweep
import process_tree
import schema_validator
import suite_pass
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
ANOTHER_TREE = "b0b5" * 10
RUNNER = "xyzzy-runner 9.8.7"
#: A nickname a developer's SSH settings give a server, the server it stands
#: for, and a push address naming the nickname.
NICKNAME = "xyzzy-gitlab-work"
REAL_SERVER = "gitlab.real.xyzzy.invalid"
NICKNAMED = f"git@{NICKNAME}:{NESTED}.git"
#: A credential a push address can carry, and a host ssh would read as one of
#: its options.
SECRET = "xyzzy-a-token-no-line-may-carry"
OPTION_HOST = "-oProxyCommand=xyzzy-never-run"
PATH_A, PATH_B, PATH_C, PATH_Z = ("xyzzy-src/a.py", "xyzzy-src/b.py",
                                  "xyzzy-src/c.py", "xyzzy-src/z.py")

CLASSIFIED = {part: f"xyzzy-{part}-value" for part in tracker_jobs.CLASSIFICATION}
#: A brief carrying every part a fetch looks for, so a fetch of it names no
#: part as found nowhere and its whole answer can be compared whole.
A_BRIEF = {"title": "xyzzy: the parser drops a token", "body": "It drops the last one.",
           "slug": "xyzzy-the-parser-drops-a-token",
           "paths": [PATH_A], **CLASSIFIED, "category": A_KIND}
FULL_BRIEF = {"title": "xyzzy: a brief carrying every classification",
              "body": "Each part of it is classified.", **CLASSIFIED}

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
    """Every label a filing of `brief` under `block` carries, worked out by hand:
    the filing label; the kind's own label only where no scope holds the
    kind (story-304), since beside a category scope it would be a second
    place to correct the kind; a scoped label per part a scope holds; and
    the column's."""
    settings = conftest.gitlab_settings(**block)
    wanted = [settings[LABEL]]
    if brief.get("category") and not settings[CLASSIFICATION_SCOPES["category"]]:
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


#: A brief whose body leaves a code block open, so a marker written straight
#: after it would stand inside the block.
OPEN_BRIEF = {**A_BRIEF, "body": "What the brief says, with code:\n\n```\nunclosed()"}


def test_a_brief_leaving_a_code_block_open_is_found_again_by_the_next_sync_on_gitlab(
        tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)

    first = address_of(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment, tmp_path))
    (filed,) = conftest.glab_issues(ledger)
    again = address_of(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment, tmp_path))

    assert again == first
    assert len(conftest.glab_issues(ledger)) == 1
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE)) == 1
    assert filed["description"].startswith(OPEN_BRIEF["body"])
    # The control: the same issue with its key marker written straight after
    # the brief's open block is not found, and the next sync files a second.
    change_issue(ledger, filed["iid"],
                 description=f"{OPEN_BRIEF['body']}\n\n{key_marker(KEY)}")
    assert address_of(run(tracker.SYNC, an_entry(KEY, OPEN_BRIEF), environment,
                          tmp_path)) != first
    assert len(conftest.glab_issues(ledger)) == 2


def quoted(line: str, *, left_open: bool = False) -> str:
    """A description quoting `line` inside a fenced code block, closed or left
    open to the end of the description."""
    if left_open:
        return f"Another issue's description, quoted:\n\n~~~\n{line}"
    return f"Another issue's description, quoted:\n\n```\n{line}\n```"


#: Descriptions that carry the key, each somewhere other than in its marker
#: on a line of its own outside every fenced code block: two of them carry
#: that very line, quoted in a block closed and in one left open.
DECOYS = {
    "in-prose": f"This issue mentions {KEY} in passing.",
    "in-a-longer-key": key_marker(f"{KEY}-and-more"),
    "in-a-url": f"See https://xyzzy.invalid/threads/{KEY}/latest for the thread.",
    "not-written-as-a-comment": f"{tracker_jobs.KEY_MARKER_PREFIX}{KEY}",
    "with-more-on-its-line": f"{key_marker(KEY)} and a sentence after it",
    "in-a-closed-code-block": quoted(key_marker(KEY)),
    "in-a-code-block-left-open": quoted(key_marker(KEY), left_open=True),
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


@pytest.mark.parametrize("left_open", [False, True], ids=["closed", "left-open"])
def test_an_issue_carrying_an_alias_marker_only_in_a_code_block_is_never_landed_on(
        left_open, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    seeded = conftest.seed_glab_issue(ledger, description=quoted(key_marker(ALIAS),
                                                                 left_open=left_open),
                                      labels=[DEFAULTS[LABEL]])
    before = conftest.glab_issue(ledger, seeded)

    filed = address_of(run(tracker.SYNC, an_entry(KEY, aliases=[ALIAS]), environment,
                           tmp_path))

    # The control: the search for the alias answered the issue.
    searches = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_SEARCH)
    assert any(seeded in one.get("answered", []) for one in searches), searches
    # The absence: it was not landed on and nothing on it changed.
    assert filed != conftest.glab_issue_address(seeded)
    assert len(conftest.glab_issues(ledger)) == 2
    assert conftest.glab_issue(ledger, seeded) == before


@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_an_issue_carrying_the_marker_outside_a_block_beside_a_quoted_copy_is_landed_on(
        under, tmp_path):
    """The control for the fenced decoys above: the same quoted copy, with
    the marker also on a line of its own outside the block, is landed on."""
    environment, ledger = conftest.fake_glab(tmp_path)
    seeded = conftest.seed_glab_issue(
        ledger, description=f"{quoted(key_marker(under))}\n\n{key_marker(under)}",
        labels=[DEFAULTS[LABEL]])

    landed = address_of(run(tracker.SYNC, an_entry(KEY, aliases=[ALIAS]), environment,
                            tmp_path))

    assert landed == conftest.glab_issue_address(seeded)
    assert len(conftest.glab_issues(ledger)) == 1


#: Numbers glab could answer that are not whole numbers: a word, and a
#: superscript digit, which `str.isdigit` accepts and `int` refuses.
UNREADABLE_NUMBERS = github_promises.UNREADABLE_NUMBERS


def the_key_search_renumbers(monkeypatch, iid: int, to) -> None:
    """Every page a key search reads is answered as the fake answers it, with
    the issue numbered `iid` answered as numbered `to`."""
    paged = gitlab_tracker._Job.pages

    def renumbering(self, endpoint, query, **given):
        found, why = paged(self, endpoint, query, **given)
        if found is not None and query.get("search"):
            found = [{**one, "iid": to} if one.get("iid") == iid else one for one in found]
        return found, why

    monkeypatch.setattr(gitlab_tracker._Job, "pages", renumbering)


@pytest.mark.parametrize("unreadable", sorted(UNREADABLE_NUMBERS))
@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_an_issue_carrying_the_marker_whose_number_cannot_be_read_leaves_the_entry_pending_on_gitlab(
        under, unreadable, tmp_path, monkeypatch):
    """Two issues carry the marker, and the later is answered with a number
    that cannot be read, so it may be the earliest. The entry waits, nothing
    is written, and the failure names the search and the number."""
    environment, ledger = conftest.fake_glab(tmp_path)
    earlier, later = conftest.seed_glab_issues(
        ledger, [f"filed first\n\n{key_marker(under)}", f"filed again\n\n{key_marker(under)}"],
        labels=[DEFAULTS[LABEL]])
    value = UNREADABLE_NUMBERS[unreadable]
    the_key_search_renumbers(monkeypatch, later, value)
    count = len(conftest.glab_requests(ledger))

    answer = run(tracker.SYNC, an_entry(KEY, aliases=[ALIAS]), environment, tmp_path)

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert under in answer.stderr and repr(value) in answer.stderr, answer.stderr
    # The premise: the search answered both issues.
    searches = requests_since(ledger, count, conftest.GLAB_ISSUE_SEARCH)
    assert any({earlier, later} <= set(one.get("answered", [])) for one in searches), searches
    # The absence: nothing was written and no issue was created.
    assert writes(requests_since(ledger, count)) == []
    assert len(conftest.glab_issues(ledger)) == 2


@pytest.mark.parametrize("under", [KEY, ALIAS], ids=["its-own-key", "an-alias"])
def test_the_same_issues_numbered_land_the_entry_on_the_earliest_on_gitlab(under, tmp_path):
    """The control for the case above: both numbered, the entry lands on the
    earlier one; under its own key the landing adds the brief's label, which
    the same reading of writes sees."""
    environment, ledger = conftest.fake_glab(tmp_path)
    earlier, _later = conftest.seed_glab_issues(
        ledger, [f"filed first\n\n{key_marker(under)}", f"filed again\n\n{key_marker(under)}"],
        labels=[DEFAULTS[LABEL]])
    count = len(conftest.glab_requests(ledger))

    landed = address_of(run(tracker.SYNC, an_entry(KEY, aliases=[ALIAS]), environment,
                            tmp_path))

    assert landed == conftest.glab_issue_address(earlier)
    assert len(conftest.glab_issues(ledger)) == 2
    if under == KEY:
        assert writes(requests_since(ledger, count))


def test_a_sync_that_found_its_issue_and_then_failed_names_the_issue(tmp_path):
    """The issue is found under the key and the label it lacks cannot be
    added, so the entry waits; the answer names the issue it already has, on
    the line a filing command marks an item already made with."""
    environment, ledger = conftest.fake_glab(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description=f"filed earlier\n\n{key_marker(KEY)}",
                                   labels=[DEFAULTS[LABEL]])

    answer = run(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                 extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_EDIT})

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT)
    assert command_transport.item_made(answer.stdout) == conftest.glab_issue_address(iid)


def test_a_sync_that_failed_before_it_knew_its_issue_names_none(tmp_path):
    """The control for the case above: the key search itself refused, the
    same transient answer prints no marked line."""
    environment, ledger = conftest.fake_glab(tmp_path)
    conftest.seed_glab_issue(ledger, description=f"filed earlier\n\n{key_marker(KEY)}",
                             labels=[DEFAULTS[LABEL]])

    answer = run(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                 extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_SEARCH})

    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    assert command_transport.ITEM_MADE_PREFIX not in answer.stdout
    assert command_transport.item_made(answer.stdout) == ""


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
    own; the filing adds, in one edit, the filing label and every other
    scope's label, the category's among them, and leaves those two scopes as
    they are."""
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


def test_the_kinds_own_label_is_filed_only_where_no_scope_holds_the_kind(tmp_path):
    """story-304: beside a category scope the kind is held in its scoped
    label alone, so the issue carries no label under `category_label_prefix`.
    The control is the same brief filed with the category scope empty, whose
    issue carries the kind's own label and nothing in the scope."""
    category_scope = CLASSIFICATION_SCOPES["category"]
    without_a_scope = {**EVERY_LABEL, category_scope: ""}
    kind = FULL_BRIEF["category"]
    kind_label = conftest.gitlab_settings(**EVERY_LABEL)[CATEGORY_LABEL_PREFIX] + kind
    in_the_scope = scoped(EVERY_LABEL[category_scope], "")
    environment, ledger = conftest.fake_glab(tmp_path)

    address_of(run(tracker.SYNC, an_entry(KEY, FULL_BRIEF), environment, tmp_path,
                   block=EVERY_LABEL))
    address_of(run(tracker.SYNC, an_entry(ALIAS, FULL_BRIEF), environment, tmp_path,
                   block=without_a_scope))

    beside_a_scope, with_no_scope = conftest.glab_issues(ledger)
    assert scoped(EVERY_LABEL[category_scope], kind) in beside_a_scope["labels"]
    assert kind_label not in beside_a_scope["labels"]
    assert kind_label in with_no_scope["labels"]
    assert [one for one in with_no_scope["labels"] if one.startswith(in_the_scope)] == []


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
    keys = {open_a: "k-open-a", open_abc: "k-open-abc", rejected_b: "k-rejected-b"}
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
        # The kind it was filed under, which its category marker records.
        assert item["category"] == A_KIND
        # story-304: the summary is the opening of the body as a fetch reads
        # it, the whole of it for a body this short — the brief's own words,
        # every marker line the filing wrote left out though each is on the
        # issue it summarises.
        assert item["summary"] == f"what {keys[iid]} says"
        for marker in (tracker_jobs.KEY_MARKER_PREFIX, tracker_jobs.PATH_MARKER_PREFIX,
                       tracker_jobs.CATEGORY_MARKER_PREFIX):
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


@pytest.mark.parametrize("unreadable", ["1", "2"], ids=["the-first", "a-later-one"])
def test_a_page_that_cannot_be_read_is_never_read_as_the_end_of_the_briefs(
        unreadable, tmp_path, monkeypatch):
    """A brief about the asked path is on the first page and another on the
    last. Where a later page cannot be read, the adapter answers the first
    brief and names the path as unchecked, and the harness's own query of it
    says the path was not checked rather than that one brief is all there is.
    Where the first page cannot be read nothing was, so the answer fails and
    the query knows nothing. The control is the test above: the same tracker,
    every page readable, answers the brief on the last page."""
    environment, ledger, _oldest = a_tracker_holding_three_pages(tmp_path)
    newest = filed_brief(environment, ledger, tmp_path, "k-newest", [PATH_A])
    refusing = {conftest.GLAB_UNREADABLE_PAGE_VARIABLE: unreadable}

    answered = run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path, extra=refusing)

    assert any(query_of(one).get("page") == unreadable
               for one in conftest.glab_requests(ledger, conftest.GLAB_ISSUE_LIST))
    monkeypatch.setenv(conftest.GLAB_UNREADABLE_PAGE_VARIABLE, unreadable)
    with conftest.glab_environment(environment):
        answer = filed_query.query([PATH_A], conftest.gitlab_block(), target_root=tmp_path)

    if unreadable == "1":
        assert answered.returncode not in (0, None), answered
        assert answered.stdout.strip() == ""
        assert knows_nothing(answer), answer
        return
    assert set(answer_items(answered)) == {conftest.glab_issue_address(newest)}
    assert [one["path"] for one in json.loads(answered.stdout)["unchecked"]] == [PATH_A]
    assert [item.key for item in answer.items] == [conftest.glab_issue_address(newest)]
    assert [one.path for one in answer.unchecked] == [PATH_A]
    assert not answer.whole


def path_marker(path: str) -> str:
    return tracker_jobs.marker_line(tracker_jobs.PATH_MARKER_PREFIX + path)


@pytest.mark.parametrize("left_open", [False, True], ids=["closed", "left-open"])
def test_a_brief_whose_only_path_marker_is_in_a_code_block_is_not_reported(
        left_open, tmp_path):
    """Two open briefs carry an asked path's marker: one only quoted in a
    code block, which is neither reported nor attributed the path, and one on
    a line of its own outside every block, the control, which is."""
    environment, ledger = conftest.fake_glab(tmp_path)
    quoting, carrying = conftest.seed_glab_issues(
        ledger, [quoted(path_marker(PATH_A), left_open=left_open),
                 f"a brief about the path\n\n{path_marker(PATH_A)}"],
        labels=[DEFAULTS[LABEL]])

    items = answer_items(run(tracker.QUERY, {"paths": [PATH_A]}, environment, tmp_path))

    assert items[conftest.glab_issue_address(carrying)]["paths"] == [PATH_A]
    assert conftest.glab_issue_address(quoting) not in items


# ===========================================================================
# Sync: Blocked-by lines stand outside every code block
# ===========================================================================

def a_blocker_and_an_issue_filed_under_the_key(ledger: Path, description) -> tuple[str, int]:
    """The fake holding an issue the entry waits on, and an issue filed under
    the key, holding every label the filing writes, whose description
    `description` composes from the Blocked-by line naming the blocker."""
    blocker = conftest.glab_issue_address(
        conftest.seed_glab_issue(ledger, description="xyzzy: an issue the entry waits on"))
    line = f"{gitlab_tracker.BLOCKED_BY} {blocker}"
    iid = conftest.seed_glab_issue(ledger, description=description(line),
                                   labels=every_label_filed({}, A_BRIEF))
    return blocker, iid


def quoting_the_line_and_the_marker(line: str) -> str:
    """A description quoting a Blocked-by line and a key marker inside a code
    block, above the key marker the filing wrote."""
    return (f"filed earlier, quoting another issue's lines:\n\n"
            f"```\n{line}\n{key_marker(KEY)}\n```\n\n{key_marker(KEY)}")


def test_a_blocked_by_line_quoted_in_a_code_block_is_written_above_the_marker_outside_it(
        tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    blocker, iid = a_blocker_and_an_issue_filed_under_the_key(
        ledger, quoting_the_line_and_the_marker)
    line = f"{gitlab_tracker.BLOCKED_BY} {blocker}"
    before = conftest.glab_issue(ledger, iid)["description"]

    address_of(run(tracker.SYNC, an_entry(KEY, blockers=[blocker]), environment, tmp_path))

    after = conftest.glab_issue(ledger, iid)["description"]
    # The quoted lines are kept as they were.
    assert after.startswith(before[:before.index("```\n\n")])
    # The line is written once outside every block, directly above the key
    # marker that stands outside one.
    rows = after.split("\n")
    fenced = markdown_fences.fenced_lines(after)
    outside = [index for index, (row, inside) in enumerate(zip(rows, fenced))
               if row == line and not inside]
    assert len(outside) == 1, after
    assert rows[outside[0] + 2] == key_marker(KEY)
    assert not fenced[outside[0] + 2]


def quoting_and_writing_the_line(line: str) -> str:
    """The same description with the Blocked-by line also written above the
    key marker outside the block, as the case above leaves it."""
    return (f"filed earlier, quoting another issue's lines:\n\n"
            f"```\n{line}\n{key_marker(KEY)}\n```\n\n{line}\n\n{key_marker(KEY)}")


def test_a_blocked_by_line_already_outside_a_block_is_not_written_again(tmp_path):
    """The control for the case above: the same description with the line
    also outside the block counts it as written, and is left as it was."""
    environment, ledger = conftest.fake_glab(tmp_path)
    blocker, iid = a_blocker_and_an_issue_filed_under_the_key(
        ledger, quoting_and_writing_the_line)
    before = conftest.glab_issue(ledger, iid)["description"]

    address_of(run(tracker.SYNC, an_entry(KEY, blockers=[blocker]), environment, tmp_path))

    assert conftest.glab_issue(ledger, iid)["description"] == before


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


def test_a_question_carrying_both_a_document_and_a_status_is_refused_and_asks_glab_nothing(
        tmp_path):
    """Since story-307 a document and a status travel in questions of their
    own, so the item job refuses one carrying both before it asks glab
    anything: a non-zero exit, the refusal on stderr, no request at all, and
    the issue as it was.

    The control is the same document and the same status each asked alone of
    the same issue afterwards: the document is written, and then the labels,
    one edit each."""
    environment, ledger = conftest.fake_glab(tmp_path)
    iid, _outside = an_issue_in_the_status_scope(ledger)
    before = conftest.glab_issue(ledger, iid)

    both = run(tracker.ITEM, {"key": str(iid), "story_id": STORY,
                              "document": FIRST_DOCUMENT, "status": item_update.PLANNED},
               environment, tmp_path, block={STATUS_SCOPE: A_SCOPE})

    assert both.returncode not in (0, None), both
    assert both.stderr.strip()
    assert conftest.glab_requests(ledger) == []
    assert conftest.glab_issue(ledger, iid) == before

    for question in ({"document": FIRST_DOCUMENT}, {"status": item_update.PLANNED}):
        alone = run(tracker.ITEM, {"key": str(iid), "story_id": STORY, **question},
                    environment, tmp_path, block={STATUS_SCOPE: A_SCOPE})
        assert alone.returncode == 0, alone.stderr
    edits = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT)
    assert [sorted(one["body"]) for one in edits] == [
        ["description"], ["add_labels", "remove_labels"]]
    assert FIRST_DOCUMENT in conftest.glab_issue(ledger, iid)["description"]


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
                 {PROJECT: NESTED, HOST: A_HOST}, ANOTHER_PROJECT, A_HOST,
                 id="the-pushed-project-before-the-configured-one-on-the-configured-host"),
    pytest.param({"repo": NESTED, "remote_url": f"git@{ANOTHER_HOST}:{ANOTHER_PROJECT}.git"},
                 {PROJECT: conftest.GLAB_REMOTE_PROJECT, HOST: A_HOST}, NESTED, A_HOST,
                 id="the-questions-project-before-the-pushed-and-the-configured-ones"),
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


def a_pass(**question) -> dict:
    """A pass question for this module's commit, carrying `question` besides."""
    return {"commit": COMMIT, "tree": TREE, "runner_version": RUNNER, **question}


def posted_in(ledger: Path) -> list[str]:
    """The project each status the fake holds was posted in, in order."""
    return [one["project"] for one in conftest.glab_ledger(ledger)["statuses"]]


def posted_on(ledger: Path) -> list[str]:
    """The host each status post the fake was asked for named, in order."""
    return [one["host"] for one in conftest.glab_requests(ledger, conftest.GLAB_STATUS_CREATE)]


lines_said = conftest.lines_printed


#: The remote a completed run pushed to, in the repository it pushed from.
REMOTE = "xyzzy-origin"


def a_completed_runs_question(tmp_path: Path, push_address: str) -> dict:
    """The question a completed run hands the tracker for the commit it pushed.

    Built by `suite_pass.decide`, the coordinator's own builder of it, in a
    repository this test makes whose remote is pushed to at `push_address`,
    beside a clean-clone record of a whole-suite pass on exactly its files.
    """
    root = tmp_path / "pushed-from"
    root.mkdir()
    (root / "xyzzy.txt").write_text("the files the suite passed on\n", encoding="utf-8")
    conftest.init_repository(root)
    subprocess.run(["git", "remote", "add", REMOTE, push_address], cwd=root, check=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,
                            capture_output=True, text=True).stdout.strip()
    tree = suite_pass.tree_of(root, commit)
    config: dict = {}
    record = tmp_path / "clean-clone-record.json"
    record.write_text(json.dumps({
        "ran": True, "exit_code": 0, "scope": [], "tree": tree, "runner_version": RUNNER,
        "fingerprint": suite_pass.fingerprint(root, tree, target_root=root, config=config),
    }), encoding="utf-8")
    decision = suite_pass.decide(record, root, config, story_id=STORY, remote=REMOTE,
                                 commit=commit)
    assert decision.question is not None, decision.reason
    return decision.question


PUSHED_TO = [
    pytest.param(f"git@{A_HOST}:{NESTED}.git", id="scp-like"),
    pytest.param(f"ssh://git@{A_HOST}/{NESTED}.git", id="ssh-url"),
    pytest.param(f"https://{A_HOST}/{NESTED}.git", id="https"),
]


@pytest.mark.parametrize("push_address", PUSHED_TO)
def test_a_completed_runs_pass_lands_in_the_project_its_push_landed_in_not_the_configured_one(
        push_address, tmp_path):
    """The brief's case. The tracker block names the project issues are filed
    in and the push went to another, nested groups and all; the pass a
    completed run hands over, carrying the push address and naming no project
    or server of its own, is posted where the push landed. The control
    differs in one respect: the same question without its push address is
    posted in the configured project, so the check that nothing was posted
    there is one that sees a status there when one is."""
    filing_project = ANOTHER_PROJECT
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED, filing_project])
    question = a_completed_runs_question(tmp_path, push_address)
    assert question["remote_url"] == push_address
    carrier, problem = tracker.carrier(conftest.gitlab_block(**{PROJECT: filing_project}),
                                       tracker.PASS)
    assert not problem, problem

    posted = carrier.run(json.dumps(question).encode("utf-8"), 60.0, cwd=str(tmp_path),
                         env=environment)

    assert posted.returncode == 0, posted.stderr
    statuses = conftest.glab_ledger(ledger)["statuses"]
    assert [(one["project"], one["sha"]) for one in statuses] == [(NESTED, question["commit"])]
    assert filing_project not in posted_in(ledger)
    assert posted_on(ledger) == [A_HOST]

    without_it = {name: value for name, value in question.items() if name != "remote_url"}
    carrier.run(json.dumps(without_it).encode("utf-8"), 60.0, cwd=str(tmp_path),
                env=environment)
    assert posted_in(ledger) == [NESTED, filing_project]


NO_PROJECT = [
    pytest.param("/srv/git/xyzzy-group/xyzzy-project.git", id="a-local-path"),
    pytest.param("../xyzzy-project", id="a-relative-path"),
    pytest.param("file:///srv/git/xyzzy-group/xyzzy-project.git", id="a-file-url"),
    pytest.param(f"git@{A_HOST}:xyzzy-project.git", id="no-namespace-over-ssh"),
    pytest.param(f"https://{A_HOST}/xyzzy-project.git", id="no-namespace-over-https"),
    pytest.param(f"https://{A_HOST}/xyzzy-group//xyzzy-project.git", id="an-empty-segment"),
    *[pytest.param(address, id=form)
      for form, address in conftest.push_addresses_naming_no_server(NESTED).items()],
]


@pytest.mark.parametrize("address", NO_PROJECT)
def test_a_pass_pushed_to_no_gitlab_project_is_refused_in_one_line_before_anything_starts(
        address, tmp_path):
    """A push to something that is not a GitLab project — a folder on this
    machine, whatever host a file:// address names and however its scheme is
    written, a drive path on every system, a push handed to a helper program,
    or a path no project could have — is refused rather than sent to the
    configured project, where the commit cannot be, or to a server named by
    part of the address, and before glab or ssh is started. A drive path with
    a slash after its colon is among them because a slash after the colon is
    read: without the drive path read first, it would be a server named by
    its letter. The control is the same question pushed to a project, under
    the same block, which reaches both."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED, ANOTHER_PROJECT])
    block = {PROJECT: ANOTHER_PROJECT}

    refused = run(tracker.PASS, a_pass(remote_url=address), environment, tmp_path,
                  block=block)

    assert refused.returncode not in (0, None), refused
    (line,) = lines_said(refused)
    assert COMMIT in line
    assert address not in line
    assert conftest.glab_requests(ledger) == []
    assert conftest.ssh_starts(environment) == []

    posted = run(tracker.PASS, a_pass(remote_url=f"git@{A_HOST}:{NESTED}.git"),
                 environment, tmp_path, block=block)
    assert posted.returncode == 0, posted.stderr
    assert posted_in(ledger) == [NESTED]
    assert conftest.ssh_hosts_asked(environment) == [A_HOST]


#: For each way a pass can end, a push address carrying a credential, what
#: the environment carries besides, and whether the pass is posted.
CREDENTIALED = {
    "refused": (f"https://oauth2:{SECRET}@{A_HOST}/xyzzy-project.git", {}, False),
    "failed": (f"https://oauth2:{SECRET}@{A_HOST}/{NESTED}.git",
               {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_STATUS_CREATE}, False),
    "posted": (f"https://oauth2:{SECRET}@{A_HOST}/{NESTED}.git", {}, True),
    "failed-after-ssh-gave-no-answer": (
        f"ssh://git:{SECRET}@{NICKNAME}/{NESTED}.git",
        {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_STATUS_CREATE,
         **conftest.ssh_fails(conftest.SSH_REFUSAL)}, False),
}


@pytest.mark.parametrize("case", sorted(CREDENTIALED))
def test_no_line_a_pass_prints_carries_a_credential_its_push_address_held(case, tmp_path):
    """Whether the pass is refused, fails or is posted, nothing it prints
    carries the credential or the address. The control for the scan: a pass
    that was not posted says so in a line the same scan reads the commit in,
    and a posted one landed in the project the address names, so the address
    was read."""
    address, extra, posts = CREDENTIALED[case]
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    answer = run(tracker.PASS, a_pass(remote_url=address), environment, tmp_path,
                 extra=extra)

    assert (answer.returncode == 0) is posts, answer
    said = lines_said(answer)
    assert [line for line in said if SECRET in line or address in line] == []
    if posts:
        assert posted_in(ledger) == [NESTED]
    else:
        assert [line for line in said if COMMIT in line], said
    assert [word for request in conftest.glab_requests(ledger)
            for word in request["argv"] if SECRET in word] == []


#: The push address names a nickname whose server ssh is told; each case
#: names, or does not, a server of its own, and says where the pass is posted
#: and which hosts ssh is asked about.
SERVER_ORDER = [
    pytest.param({"host": A_HOST}, {HOST: ANOTHER_HOST}, A_HOST, [],
                 id="the-questions-server"),
    pytest.param({}, {HOST: ANOTHER_HOST}, ANOTHER_HOST, [], id="the-configured-server"),
    pytest.param({}, {}, REAL_SERVER, [NICKNAME], id="the-server-the-push-address-reaches"),
]


@pytest.mark.parametrize("question, block, server, asked", SERVER_ORDER)
def test_a_pass_is_posted_on_the_questions_server_else_the_configured_else_the_pushed_one(
        question, block, server, asked, tmp_path):
    """A server named by the question or the tracker block wins over the one
    the push address reaches, and ssh is then not asked; the last case, with
    neither naming one, is the control showing the same fake asked."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    posted = run(tracker.PASS, a_pass(remote_url=NICKNAMED, **question), environment,
                 tmp_path, block=block, extra=conftest.ssh_connects({NICKNAME: REAL_SERVER}))

    assert posted.returncode == 0, posted.stderr
    assert posted_in(ledger) == [NESTED]
    assert posted_on(ledger) == [server]
    assert conftest.ssh_hosts_asked(environment) == asked


NICKNAMED_FORMS = [
    pytest.param(NICKNAMED, id="scp-like"),
    pytest.param(f"ssh://git@{NICKNAME}/{NESTED}.git", id="ssh-url"),
    pytest.param(f"ssh://git@{NICKNAME}:2222/{NESTED}.git", id="ssh-url-with-a-port"),
]


@pytest.mark.parametrize("address", NICKNAMED_FORMS)
@pytest.mark.parametrize("servers, server", [
    pytest.param({NICKNAME: REAL_SERVER}, REAL_SERVER, id="ssh-names-the-real-server"),
    pytest.param({}, NICKNAME, id="ssh-answers-the-nickname-as-itself"),
])
def test_a_nickname_from_the_ssh_settings_reaches_the_server_ssh_says_it_connects_to(
        address, servers, server, tmp_path):
    """Read as gh and glab read the same address: ssh is asked once which
    server the host stands for, and the pass is posted there. The control
    differs in what ssh answers: a host no setting names answers as itself."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    posted = run(tracker.PASS, a_pass(remote_url=address), environment, tmp_path,
                 extra=conftest.ssh_connects(servers))

    assert posted.returncode == 0, posted.stderr
    assert posted_in(ledger) == [NESTED]
    assert posted_on(ledger) == [server]
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


def test_gitlabs_server_for_ssh_over_port_443_is_read_as_the_main_server_it_stands_for(
        tmp_path):
    """Read from the adapter's own declaration: where ssh says a host connects
    to the port-443 server, and where the address names that server itself,
    the pass is posted on the server a pass naming the main server is."""
    declared = gitlab_tracker.SSH_PORT_443_SERVERS
    assert declared, "the GitLab adapter declares no server for SSH over port 443"
    for port_443, main in declared.items():
        environment, ledger = conftest.fake_glab(tmp_path / port_443, projects=[NESTED])
        for question, extra in [
                (a_pass(remote_url=NICKNAMED), conftest.ssh_connects({NICKNAME: port_443})),
                (a_pass(remote_url=f"ssh://git@{port_443}:443/{NESTED}.git"), {}),
                (a_pass(repo=NESTED, host=main), {})]:
            posted = run(tracker.PASS, question, environment, tmp_path, extra=extra)
            assert posted.returncode == 0, (question, posted.stderr)
        through_ssh, written, named = posted_on(ledger)
        assert through_ssh == written == named, (port_443, posted_on(ledger))
        assert through_ssh != port_443


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_where_ssh_gives_no_answer_the_host_is_used_as_written_and_only_a_failure_says_why(
        how, tmp_path):
    """A pass posted on the host as written says nothing about ssh; the same
    pass failing says why ssh gave no answer, naming the host it was asked
    about, beside glab's own words, which is the control showing the scan of
    the posted pass's output finds it where it is said. Where ssh did answer,
    the same failure carries glab's words and nothing about ssh, and the
    failure above is that absence's control."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    refusing = {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_STATUS_CREATE}
    about_ssh = [NICKNAME, *([words] if words else [])]

    posted = run(tracker.PASS, a_pass(remote_url=NICKNAMED), environment, tmp_path,
                 extra=silenced)

    assert posted.returncode == 0, posted.stderr
    assert posted_in(ledger) == [NESTED]
    assert posted_on(ledger) == [NICKNAME]
    assert [line for line in lines_said(posted)
            if any(one in line for one in about_ssh)] == []

    failed = run(tracker.PASS, a_pass(remote_url=NICKNAMED), environment, tmp_path,
                 extra={**silenced, **refusing})

    assert failed.returncode not in (0, None), failed
    (line,) = lines_said(failed)
    assert COMMIT in line
    assert conftest.GLAB_TOLD_TO_REFUSE in line
    assert all(one in line for one in about_ssh), line
    assert NICKNAMED not in line

    answered = run(tracker.PASS, a_pass(remote_url=NICKNAMED), environment, tmp_path,
                   extra={**conftest.ssh_connects({NICKNAME: REAL_SERVER}), **refusing})

    assert answered.returncode not in (0, None), answered
    (plain,) = lines_said(answered)
    assert conftest.GLAB_TOLD_TO_REFUSE in plain
    assert NICKNAME not in plain


ADDRESS_FORMS = ["git@{host}:{project}.git", "ssh://git@{host}/{project}.git"]


@pytest.mark.parametrize("form", ADDRESS_FORMS)
def test_a_host_ssh_could_read_as_an_option_is_never_handed_to_ssh(form, tmp_path):
    """The control is the same address with a host that is not an option,
    which ssh is asked about."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    run(tracker.PASS, a_pass(remote_url=form.format(host=OPTION_HOST, project=NESTED)),
        environment, tmp_path)

    assert conftest.ssh_starts(environment) == []
    run(tracker.PASS, a_pass(remote_url=form.format(host=NICKNAME, project=NESTED)),
        environment, tmp_path)
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


#: An account a block names as trusted, who posts the passes a lookup below
#: is to find.
POSTER = "xyzzy-trusted-poster"
TRUSTING = {TRUSTED_ACCOUNTS: [POSTER]}
POSTING = {conftest.GLAB_POSTS_AS_VARIABLE: POSTER}


def a_lookup(**question) -> dict:
    """A lookup question for this module's tree on its commit, carrying
    `question` besides, asking for a pass of any runner."""
    return {"tree": TREE, "commits": [COMMIT], **question}


def read_on(ledger: Path) -> list[str]:
    """The host each status read the fake was asked for named, in order."""
    return [one["host"] for one in conftest.glab_requests(ledger, conftest.GLAB_STATUS_LIST)]


#: The forms a push address reaching the nickname for the nested project is
#: written in, keyed as `tests/conftest.py` keys them: the plain one, and
#: those whose path git reads as the plain form's though it is written
#: otherwise.
REACHING = conftest.push_addresses_reaching(NICKNAME, NESTED)


@pytest.mark.parametrize("form", conftest.PUSH_FORMS_READ_AS_THE_PLAIN_ONE)
def test_a_pass_pushed_to_any_form_git_reads_as_the_same_project_is_posted_and_found_where_the_plain_form_is(
        form, tmp_path):
    """git asks the same server for the same project whichever of these forms
    the address is written in, so the pass is posted where the same pass
    pushed to the plain scp-like form is — the same request, on the server
    ssh named for the same host, which is asked about each time — and a
    lookup asked with the form finds the pass, reading on that server."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    connects = conftest.ssh_connects({NICKNAME: REAL_SERVER})

    for address in (REACHING[conftest.PLAIN_PUSH_FORM], REACHING[form]):
        posted = run(tracker.PASS, a_pass(remote_url=address), environment, tmp_path,
                     extra={**connects, **POSTING})
        assert posted.returncode == 0, (address, posted.stderr)

    first, second = conftest.glab_requests(ledger, conftest.GLAB_STATUS_CREATE)
    assert (second["host"], second["endpoint"]) == (first["host"], first["endpoint"])
    assert posted_in(ledger) == [NESTED, NESTED]
    assert posted_on(ledger) == [REAL_SERVER, REAL_SERVER]
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME, NICKNAME]

    found = run(tracker.LOOKUP, a_lookup(remote_url=REACHING[form]), environment, tmp_path,
                block=TRUSTING, extra=connects)

    assert found.returncode == 0, found.stderr
    assert json.loads(found.stdout)["creator"] == POSTER
    assert read_on(ledger) == [REAL_SERVER]


#: Each form of a push address writing a host in brackets, for the nested
#: project.
BRACKETED = conftest.push_addresses_in_brackets(conftest.BRACKETED_HOST, NESTED)


@pytest.mark.parametrize("form", sorted(BRACKETED))
def test_a_host_written_in_brackets_is_read_whole_and_handed_to_ssh_without_them(
        form, tmp_path):
    """The colons inside the brackets are the host's, so the project is the
    one git asks for, and ssh is asked about the host as git hands it,
    without the brackets; the pass is posted on the server ssh names."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    posted = run(tracker.PASS, a_pass(remote_url=BRACKETED[form]), environment, tmp_path,
                 extra=conftest.ssh_connects({conftest.BRACKETED_HOST: REAL_SERVER}))

    assert posted.returncode == 0, posted.stderr
    assert posted_in(ledger) == [NESTED]
    assert posted_on(ledger) == [REAL_SERVER]
    assert conftest.ssh_hosts_asked(environment) == [conftest.BRACKETED_HOST]


@pytest.mark.parametrize("form", sorted(BRACKETED))
def test_a_host_in_brackets_ssh_could_read_as_an_option_is_never_handed_to_ssh(
        form, tmp_path):
    """What git would hand ssh is the host without its brackets, which here
    begins with -, so ssh is never started. The control is the same form with
    a host that is not an option, which ssh is asked about without its
    brackets."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    run(tracker.PASS, a_pass(remote_url=conftest.push_addresses_in_brackets(
        OPTION_HOST, NESTED)[form]), environment, tmp_path)

    assert conftest.ssh_starts(environment) == []
    run(tracker.PASS, a_pass(remote_url=conftest.push_addresses_in_brackets(
        NICKNAME, NESTED)[form]), environment, tmp_path)
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


def test_gitlabs_server_for_ssh_over_port_443_in_an_https_address_is_read_as_the_main_server(
        tmp_path):
    """Read from the adapter's own declaration: a push that landed on the
    port-443 name landed on the main server, so a pass pushed to it over HTTPS
    is posted where a pass naming the main server is, and ssh is asked
    nothing. The control for that absence is the same server in an scp-like
    address, which ssh is asked about."""
    declared = gitlab_tracker.SSH_PORT_443_SERVERS
    assert declared, "the GitLab adapter declares no server for SSH over port 443"
    for port_443, main in declared.items():
        environment, ledger = conftest.fake_glab(tmp_path / port_443, projects=[NESTED])

        over_https = run(tracker.PASS, a_pass(remote_url=f"https://{port_443}/{NESTED}.git"),
                         environment, tmp_path)
        named = run(tracker.PASS, a_pass(repo=NESTED, host=main), environment, tmp_path)

        assert over_https.returncode == 0, over_https.stderr
        assert named.returncode == 0, named.stderr
        written, by_name = posted_on(ledger)
        assert written == by_name, (port_443, posted_on(ledger))
        assert posted_in(ledger) == [NESTED, NESTED]
        assert conftest.ssh_starts(environment) == []
        over_ssh = run(tracker.PASS, a_pass(remote_url=f"git@{port_443}:{NESTED}.git"),
                       environment, tmp_path)
        assert over_ssh.returncode == 0, over_ssh.stderr
        assert conftest.ssh_hosts_asked(environment) == [port_443]


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_where_ssh_gives_no_answer_gitlabs_port_443_server_is_read_as_the_main_server_and_a_failure_names_it(
        how, tmp_path):
    """The port-443 server written in the address, and ssh giving no answer
    for it: the pass is posted where a pass naming the main server is. The
    same pass failing says why ssh gave no answer, naming the server it was
    asked about, the main server used, standing as a name of its own, and
    ssh's own words where there are any. Its clause is not the one a host
    used as written carries: that one is the clause the same failure carries
    for the nickname, with the port-443 server put in its place."""
    declared = gitlab_tracker.SSH_PORT_443_SERVERS
    assert declared, "the GitLab adapter declares no server for SSH over port 443"
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    refusing = {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_STATUS_CREATE}
    for port_443, main in declared.items():
        environment, ledger = conftest.fake_glab(tmp_path / port_443, projects=[NESTED])
        addresses = conftest.push_addresses_over_port_443(port_443, NESTED)
        for address in addresses:
            posted = run(tracker.PASS, a_pass(remote_url=address), environment, tmp_path,
                         extra=silenced)
            assert posted.returncode == 0, (address, posted.stderr)
        named = run(tracker.PASS, a_pass(repo=NESTED, host=main), environment, tmp_path)
        assert named.returncode == 0, named.stderr
        *written, by_name = posted_on(ledger)
        assert written == [by_name] * len(addresses), (port_443, posted_on(ledger))

        failed = run(tracker.PASS, a_pass(remote_url=addresses[0]), environment, tmp_path,
                     extra={**silenced, **refusing})

        assert failed.returncode not in (0, None), failed
        (line,) = lines_said(failed)
        assert COMMIT in line
        assert conftest.GLAB_TOLD_TO_REFUSE in line
        assert port_443 in line, line
        assert conftest.names_host_alone(line, main), line
        assert words is None or words in line, line
        assert addresses[0] not in line

        as_written = run(tracker.PASS, a_pass(remote_url=REACHING[conftest.PLAIN_PUSH_FORM]),
                         environment, tmp_path, extra={**silenced, **refusing})
        (ordinary,) = lines_said(as_written)
        assert NICKNAME in ordinary, ordinary
        assert line != ordinary.replace(NICKNAME, port_443), line


@pytest.mark.parametrize("unread", [
    pytest.param(True, id="statuses-that-could-not-be-read"),
    pytest.param(False, id="statuses-holding-no-pass"),
])
@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_a_lookup_finding_no_pass_on_a_server_ssh_gave_no_answer_for_says_why(
        how, unread, tmp_path):
    """A lookup whose server came from a push address ssh gave no answer for
    ends its failure with why, naming the host ssh was asked about and ssh's
    own words where there are any, after the lookup's own words, as a failed
    post does; whether the statuses could not be read or were read and held
    no trusted pass. Where ssh answered, and where the question names its
    server, the same failure says nothing about ssh; the failure above is
    both absences' control."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    about_ssh = [NICKNAME, *([words] if words else [])]
    reads = {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_STATUS_LIST} if unread else {}

    missed = run(tracker.LOOKUP, a_lookup(remote_url=NICKNAMED), environment, tmp_path,
                 extra={**silenced, **reads})

    assert missed.returncode not in (0, None), missed
    assert missed.stdout.strip() == "", missed.stdout
    (line,) = lines_said(missed)
    assert TREE in line
    assert all(one in line for one in about_ssh), line
    # The lookup's own words come first: glab's refusal where the statuses
    # could not be read, the tree where they held no pass.
    own = line.rindex(conftest.GLAB_TOLD_TO_REFUSE if unread else TREE)
    assert own < min(line.index(one) for one in about_ssh), line
    assert NICKNAMED not in line
    assert read_on(ledger)[-1] == NICKNAME

    answered = run(tracker.LOOKUP, a_lookup(remote_url=NICKNAMED), environment, tmp_path,
                   extra={**conftest.ssh_connects({NICKNAME: REAL_SERVER}), **reads})

    assert answered.returncode not in (0, None), answered
    (plain,) = lines_said(answered)
    assert TREE in plain
    assert [one for one in about_ssh if one in plain] == [], plain

    started = len(conftest.ssh_starts(environment))
    named = run(tracker.LOOKUP, a_lookup(remote_url=NICKNAMED, host=A_HOST), environment,
                tmp_path, extra={**silenced, **reads})

    assert named.returncode not in (0, None), named
    (plain,) = lines_said(named)
    assert TREE in plain
    assert [one for one in about_ssh if one in plain] == [], plain
    assert len(conftest.ssh_starts(environment)) == started
    assert read_on(ledger)[-1] == A_HOST


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_a_lookup_that_finds_a_pass_says_nothing_about_ssh(how, tmp_path):
    """A pass found on the host a push address ssh gave no answer for names,
    used as written, is answered with nothing about ssh. The control is the
    same lookup asked about another tree, which finds none and says why."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    conftest.seed_glab_status(ledger, COMMIT, name=tracker_jobs.PASS_CONTEXT, author=POSTER,
                              description=tracker_jobs.pass_text(TREE, RUNNER), project=NESTED)
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    about_ssh = [NICKNAME, *([words] if words else [])]

    found = run(tracker.LOOKUP, a_lookup(remote_url=NICKNAMED), environment, tmp_path,
                block=TRUSTING, extra=silenced)

    assert found.returncode == 0, found.stderr
    assert json.loads(found.stdout)["creator"] == POSTER
    assert read_on(ledger) == [NICKNAME]
    assert [line for line in lines_said(found) if any(one in line for one in about_ssh)] == []

    missed = run(tracker.LOOKUP, a_lookup(remote_url=NICKNAMED, tree=ANOTHER_TREE),
                 environment, tmp_path, block=TRUSTING, extra=silenced)

    assert missed.returncode not in (0, None), missed
    (line,) = lines_said(missed)
    assert all(one in line for one in about_ssh), line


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


def test_ssh_is_started_through_the_bounded_run_with_the_time_its_job_has_left(
        tmp_path, monkeypatch):
    """A pass whose server comes from an SSH push address starts ssh, as its
    own variable names it, through the one bounded run, before glab and with
    no less of the job's time than glab is given after it."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])
    bound = 60.0
    real = process_tree.run_bounded
    asked: list[tuple[list[str], float]] = []

    def recording(argv, timeout, **rest):
        asked.append(([str(word) for word in argv], timeout))
        return real(argv, timeout, **rest)

    monkeypatch.setattr(process_tree, "run_bounded", recording)

    posted = run(tracker.PASS, a_pass(remote_url=NICKNAMED), environment, tmp_path,
                 extra=conftest.ssh_connects({NICKNAME: REAL_SERVER}), timeout=bound)

    assert posted.returncode == 0, posted.stderr
    assert posted_on(ledger) == [REAL_SERVER]
    ssh_words = launching.ssh_command(environ=environment)
    glab_words = launching.glab_command(environ=environment)
    (ssh_argv, ssh_timeout), (glab_argv, glab_timeout) = asked
    assert ssh_argv[:len(ssh_words)] == ssh_words, ssh_argv
    assert NICKNAME in ssh_argv[len(ssh_words):], ssh_argv
    assert glab_argv[:len(glab_words)] == glab_words, glab_argv
    assert 0 < glab_timeout <= ssh_timeout <= bound, (ssh_timeout, glab_timeout)


def test_a_pass_whose_ssh_is_held_past_its_bound_comes_back_stopped_at_it(tmp_path):
    """The fake ssh sleeps far longer than the job's bound; the pass answers as
    a command killed at its bound answers, and the bound passed while ssh was
    asked, so glab was never reached. The control is the same pass with
    nothing asleep, which reaches glab and answers with an exit status."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[NESTED])

    stopped = run(tracker.PASS, a_pass(remote_url=NICKNAMED), environment, tmp_path,
                  extra=conftest.ssh_sleeps(LONGER_THAN_ANY_BOUND), timeout=KILL_BOUND_SECONDS)

    assert stopped.timed_out is True, stopped
    assert stopped.returncode is None, stopped
    assert conftest.glab_requests(ledger) == []

    unheld = run(tracker.PASS, a_pass(remote_url=NICKNAMED), environment, tmp_path)
    assert unheld.timed_out is False, unheld
    assert unheld.returncode == 0, unheld.stderr
    assert conftest.glab_requests(ledger, conftest.GLAB_STATUS_CREATE)


def test_the_adapter_starts_no_process_but_glab_for_any_job_and_ssh_for_an_ssh_push(
        tmp_path, monkeypatch):
    """Every job starts glab and nothing else, except a pass whose server comes
    from a push address git reaches over SSH, and a copy too long for its
    issue whose link names the project such an address names, which each
    start ssh once beside it. A pass pushed over HTTPS starts no ssh, and the
    pass pushed over SSH, under the same recorder and the same filter, is the
    control showing it would be seen; a start of anything else, made under
    the same recorder, is reported."""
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
    glab_words = launching.glab_command(environ=environment)
    ssh_words = launching.ssh_command(environ=environment)

    def ssh_starts(starts):
        return [argv for argv in starts if argv[:len(ssh_words)] == ssh_words]

    def neither(starts):
        return [argv for argv in starts if argv[:len(glab_words)] != glab_words
                and argv[:len(ssh_words)] != ssh_words]

    block = {STATUS_SCOPE: A_SCOPE}
    address = address_of(run(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                             block=block))
    assert ssh_starts(started) == []
    poster = {conftest.GLAB_POSTS_AS_VARIABLE: "xyzzy-maintainer"}
    pushed_over_ssh = f"git@{A_HOST}:{conftest.GLAB_REMOTE_PROJECT}.git"
    pushed_over_https = f"https://{A_HOST}/{conftest.GLAB_REMOTE_PROJECT}.git"
    ssh_started_by: list[tuple[str, int]] = []
    # Since story-307 a document and a status are questions of their own, a
    # copy too long for the issue is published shortened and linked to the
    # artifact in the project its push address names — read through ssh for
    # an SSH address — and the status job reads an issue's column.
    for name, job, question, extra in [
            ("dedupe", tracker.QUERY, {"paths": A_BRIEF["paths"]}, None),
            ("fetch", tracker.QUERY, {"key": address}, None),
            ("item-document", tracker.ITEM, {"key": address, "story_id": STORY,
                                             "document": "a document"}, None),
            ("item-status", tracker.ITEM, {"key": address, "story_id": STORY,
                                           "status": item_update.PLANNED}, None),
            ("item-shortened-pushed-over-ssh", tracker.ITEM,
             {"key": address, "story_id": STORY,
              "document": "x" * gitlab_tracker.BODY_LIMIT,
              "shortened": "a shortened copy", "revision": COMMIT,
              "path": "a/committed/plan.yaml", "push_address": pushed_over_ssh}, None),
            ("status", tracker.STATUS, {"key": address}, None),
            ("pass", tracker.PASS, {"commit": COMMIT, "tree": TREE}, poster),
            ("pass-pushed-over-ssh", tracker.PASS,
             {"commit": COMMIT, "tree": TREE, "remote_url": pushed_over_ssh}, poster),
            ("pass-pushed-over-https", tracker.PASS,
             {"commit": COMMIT, "tree": TREE, "remote_url": pushed_over_https}, poster),
            ("lookup", tracker.LOOKUP, {"tree": TREE, "commits": [COMMIT]}, None)]:
        before = len(started)
        answer = run(job, question, environment, tmp_path, block=block, extra=extra)
        assert answer.returncode == 0, (name, answer.stderr)
        ssh_started_by.append((name, len(ssh_starts(started[before:]))))

    over_ssh = ("pass-pushed-over-ssh", "item-shortened-pushed-over-ssh")
    assert ssh_started_by == [(name, 1 if name in over_ssh else 0)
                              for name, _ in ssh_started_by]
    assert started
    assert neither(started) == []
    assert len(started) - len(ssh_starts(started)) == len(conftest.glab_requests(ledger))
    assert conftest.ssh_hosts_asked(environment) == [A_HOST] * len(over_ssh)
    # The control: a start of something else, made under the same recorder,
    # is reported by the same filter.
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert neither(started) == [[sys.executable, "-c", "pass"]]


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
