"""story-235 validation: the GitHub adapter records a passing whole-suite run on
a commit, and finds one only where it can be trusted.

A completed run that has already passed the whole suite on exactly the files it
pushed hands the tracker the pushed commit, and a CI workflow asks whether such
a pass names the tree it is about to test before it runs the suite itself. The
GitHub adapter, `orchestration/github_tracker.py`, answers both: its `pass` job
puts one commit status on the commit it is handed, and its `lookup` job says
whether a status naming a given tree can be trusted. This module runs both jobs
in this process, against the suite's fake tracker — the `gh` that
`tests/conftest.py` writes, which answers status reads and writes — and reaches
no network.

What it holds:

  * the pass job posts one status on the commit it is handed, in the success
    state and under the pass context the adapter declares, in the repository
    the question names or the push URL it carries names, on the host the
    question or the URL names, with a text naming the tree and the runner's
    version, and makes that write once;
  * the lookup job reports a pass for exactly such a record, and no pass for a
    record differing from it in one trust condition — the repository, the
    context, the state, the creator, the tree or the version — nor for
    statuses that could not be read, which it asks for again as many times as
    the adapter's `read_attempts` setting says, whatever that is set to;
  * both jobs take the context and the text's shape from one declaration each;
  * this repository's configuration reaches its pass job through the adapter.

The context is read out of the adapter, the number of times a read is asked and
the accounts a pass is trusted from are read out of the adapter's declaration
of its settings, the repositories, commits, trees, versions and accounts are
this module's own fixture values, and no record's text is spelled here: a
trusted record is made by the pass job itself, and a test that needs another
record changes one field of that one.

Every absence asserted here is shown able to fail. Each untrusted record is the
trusted one changed in one respect, and the trusted one is reported by the same
lookup; "the write was made once" sits beside the refused read, which the same
ledger shows asked again; "no call reached the tracker" for a question naming
no repository sits beside the same question naming one, which makes the call;
"an account nobody named is not trusted" sits beside the same record once the
settings name it; and "nothing is found under another context" sits beside the
lookup under that context, which finds it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pytest

import conftest
import github_tracker
import harness_config
import tracker
from test_filed_query import DEFAULTS, setting

REPO_ROOT = Path(github_tracker.__file__).resolve().parents[1]

#: The settings of the adapter this module drives, resolved against its
#: declaration.
TRUSTED_ACCOUNTS_SETTING = setting("trusted_accounts")
READ_ATTEMPTS_SETTING = setting("read_attempts")
READ_ATTEMPTS = DEFAULTS[READ_ATTEMPTS_SETTING]


# --------------------------------------------------------------------------
# The fixture's own values
# --------------------------------------------------------------------------

REPOSITORY = "acme/widgets"
OWNER = REPOSITORY.split("/")[0]
ANOTHER_REPOSITORY = "acme/widgets-elsewhere"
COMMIT = "c0ffee" * 6 + "c0ff"
ANOTHER_COMMIT = "decade" * 6 + "deca"
TREE = "7ee5" * 10
ANOTHER_TREE = "b0b5" * 10
RUNNER_VERSION = "xyzzy-runner 9.8.7"
VERSION_PREFIX = "xyzzy-runner 9.8."
ANOTHER_PREFIX = "xyzzy-runner 9.9."
STRANGER = "an-account-nobody-trusted"
NAMED_ACCOUNT = "a-deploy-account-the-settings-name"

#: The account GitHub's own Actions token posts as. It is GitHub's name for it,
#: not a value the harness declares, so it is this module's fixture value.
ACTIONS_BOT = "github-actions[bot]"

#: A host other than GitHub's own, for a repository on another server.
ANOTHER_HOST = "git.example.invalid"


def drive(job: str, question: dict, environment: dict, *,
          settings: dict | None = None,
          extra: dict | None = None) -> conftest.TrackerRun:
    return conftest.run_tracker_job(
        job, question,
        conftest.tracker_settings() if settings is None else settings,
        {**environment, **(extra or {})})


def publish(environment: dict, *, posted_by: str = OWNER,
            extra: dict | None = None, **question) -> conftest.TrackerRun:
    asked = {"commit": COMMIT, "tree": TREE, "runner_version": RUNNER_VERSION,
             "repo": REPOSITORY}
    asked.update(question)
    asked = {key: value for key, value in asked.items() if value is not None}
    return drive(tracker.PASS, asked, environment,
                 extra={conftest.TRACKER_POSTS_AS_VARIABLE: posted_by,
                        **(extra or {})})


def look_up(environment: dict, *, settings: dict | None = None,
            extra: dict | None = None, **question) -> conftest.TrackerRun:
    asked = {"repo": REPOSITORY, "tree": TREE, "version_prefix": VERSION_PREFIX,
             "commits": [COMMIT]}
    asked.update(question)
    asked = {key: value for key, value in asked.items() if value is not None}
    return drive(tracker.LOOKUP, asked, environment, settings=settings,
                 extra=extra)


def statuses(ledger: Path, repository: str = REPOSITORY,
             commit: str = COMMIT) -> list[dict]:
    return conftest.tracker_ledger(ledger)["statuses"].get(
        repository, {}).get(commit, [])


def status_calls(ledger: Path) -> list[dict]:
    return conftest.tracker_ledger(ledger)["status_calls"]


def change_the_record(ledger: Path, change: Callable[[dict], None]) -> None:
    """Apply `change` to the one status the fake holds on the fixture's commit."""
    def edit(state: dict) -> None:
        held = state["statuses"][REPOSITORY][COMMIT]
        assert len(held) == 1, held
        change(held[0])
    conftest.rewrite_tracker_ledger(ledger, edit)


def a_trusted_record(tmp_path: Path, **published) -> tuple[dict, Path]:
    """A fake tracker holding one pass, posted by the pass job itself as the
    repository's owner."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    posted = publish(environment, **published)
    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    return environment, ledger


def found_a_pass(result: conftest.TrackerRun) -> bool:
    """Whether the lookup reported a trusted pass: exit zero and one record."""
    if result.returncode != 0:
        assert result.stdout.strip() == "", result.stdout
        return False
    assert len(result.stdout.strip().splitlines()) == 1, result.stdout
    return True


# --------------------------------------------------------------------------
# The pass job
# --------------------------------------------------------------------------


def test_the_pass_job_puts_one_passing_status_on_the_commit_it_is_handed(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)

    posted = publish(environment)

    assert posted.returncode == 0, posted.stderr
    [status] = statuses(ledger)
    assert status["state"] == "success"
    assert status["context"] == github_tracker.PASS_CONTEXT
    assert status["creator"]["login"] == OWNER
    # The text names the tree and the runner's version: both are this
    # module's values, so finding them is reading what the job was handed.
    assert TREE in status["description"]
    assert RUNNER_VERSION in status["description"]
    # One write and nothing else: a pass reads nothing back.
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]


@pytest.mark.parametrize("url, host", [
    pytest.param(f"https://github.com/{REPOSITORY}.git", "", id="https"),
    pytest.param(f"git@github.com:{REPOSITORY}.git", "", id="scp-like"),
    pytest.param(f"ssh://git@github.com/{REPOSITORY}", "", id="ssh-url"),
    pytest.param(f"https://{ANOTHER_HOST}/{REPOSITORY}.git", ANOTHER_HOST,
                 id="another-host"),
])
def test_the_status_goes_in_the_repository_the_push_landed_on(url, host, tmp_path):
    """The harness hands the push URL of the remote its push landed on rather
    than a repository name, so that URL is what decides where the status goes:
    the repository it names, on the host it names."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    posted = publish(environment, repo=None, remote_url=url,
                     remote="origin", story_id="story-001",
                     tested_tree=ANOTHER_TREE)

    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    [call] = status_calls(ledger)
    assert call["host"] == host


@pytest.mark.parametrize("named, recorded", [
    pytest.param(ANOTHER_HOST, ANOTHER_HOST, id="another-host"),
    pytest.param("github.com", "", id="githubs-own-host"),
    pytest.param(None, "", id="no-host"),
])
def test_a_repository_named_directly_is_posted_in_on_the_host_the_question_names(
        named, recorded, tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)

    posted = publish(environment, host=named)

    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    [call] = status_calls(ledger)
    assert call["host"] == recorded


@pytest.mark.parametrize("where", [
    pytest.param({"remote_url": "/srv/git/widgets.git"}, id="a-local-path"),
    pytest.param({"remote_url": "../widgets"}, id="a-relative-path"),
    pytest.param({}, id="nothing"),
])
def test_a_question_naming_no_repository_a_status_could_go_in_reaches_no_tracker(
        where, tmp_path):
    """A remote on this machine names no repository a status could go in, so
    the job refuses before anything reaches a tracker. The control is the same
    question naming a repository, which makes the call."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    refused = publish(environment, repo=None, **where)

    assert refused.returncode != 0
    assert refused.stderr.strip()
    assert conftest.tracker_attempts(ledger) == []

    named = publish(environment)
    assert named.returncode == 0, named.stderr
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]


def test_a_refused_post_is_reported_and_not_made_again(tmp_path):
    """A write is made once, whatever it exits. The control that this ledger
    sees a call asked again is the refused read below, which it shows asked
    the adapter's number of times."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    refused = publish(environment,
                      extra={conftest.TRACKER_FAIL_VARIABLE:
                             conftest.STATUS_CREATE_CALL})

    assert refused.returncode != 0
    assert refused.stderr.strip()
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]
    assert statuses(ledger) == []


# --------------------------------------------------------------------------
# The lookup job: what it trusts
# --------------------------------------------------------------------------


def test_the_lookup_reports_the_pass_the_pass_job_recorded(tmp_path):
    """The record one job writes is the record the other reads, and the answer
    names the record it trusted."""
    environment, ledger = a_trusted_record(tmp_path)

    found = look_up(environment)

    assert found_a_pass(found), found.stderr
    named = json.loads(found.stdout)
    assert named["commit"] == COMMIT
    assert named["creator"] == OWNER
    assert TREE in named["description"]
    # Reads only: the lookup posts nothing.
    assert set(conftest.tracker_attempts(ledger)) == {
        conftest.STATUS_CREATE_CALL, conftest.STATUS_READ_CALL}
    assert len(statuses(ledger)) == 1


@dataclass(frozen=True)
class OneCondition:
    """A record differing from the trusted one in one trust condition.

    `record` changes the status the tracker holds; `asked` changes what the
    lookup is asked; `published` changes what the pass job was handed. Each
    case sets exactly one of them.
    """

    record: Callable[[dict], None] | None = None
    asked: dict = field(default_factory=dict)
    published: dict = field(default_factory=dict)


def _in_another_repository(record: dict) -> None:
    # The tracker answers for this repository's commit with a status whose own
    # url names another repository — the one way a status from elsewhere could
    # reach the lookup, and the condition the lookup checks.
    record["url"] = record["url"].replace(f"/repos/{REPOSITORY}/",
                                          f"/repos/{ANOTHER_REPOSITORY}/")
    assert ANOTHER_REPOSITORY in record["url"]


def _under_another_context(record: dict) -> None:
    record["context"] = f"{record['context']}-somewhere-else"


def _in_state(state: str) -> Callable[[dict], None]:
    def change(record: dict) -> None:
        record["state"] = state
    return change


def _made_by(login: str) -> Callable[[dict], None]:
    def change(record: dict) -> None:
        record["creator"]["login"] = login
    return change


UNTRUSTED = {
    "the-status-is-in-another-repository": OneCondition(record=_in_another_repository),
    "the-status-carries-another-context": OneCondition(record=_under_another_context),
    "the-status-failed": OneCondition(record=_in_state("failure")),
    "the-status-is-pending": OneCondition(record=_in_state("pending")),
    "the-status-errored": OneCondition(record=_in_state("error")),
    "a-stranger-made-it": OneCondition(record=_made_by(STRANGER)),
    "it-names-another-tree": OneCondition(asked={"tree": ANOTHER_TREE}),
    "it-names-a-tree-longer-than-the-one-asked":
        OneCondition(asked={"tree": TREE[:12]}),
    "it-names-a-tree-shorter-than-the-one-asked":
        OneCondition(asked={"tree": TREE + "0"}),
    "its-version-does-not-begin-with-the-prefix":
        OneCondition(asked={"version_prefix": ANOTHER_PREFIX}),
    "a-version-is-required-and-it-carries-none":
        OneCondition(published={"runner_version": None}),
}


@pytest.mark.parametrize("case", sorted(UNTRUSTED))
def test_a_record_differing_from_a_trusted_one_in_one_condition_is_no_pass(
        case, tmp_path):
    """Each trust condition on its own. The control for every case is
    `test_the_lookup_reports_the_pass_the_pass_job_recorded`: the same record
    and the same question with nothing changed, which is a pass."""
    condition = UNTRUSTED[case]
    environment, ledger = a_trusted_record(tmp_path, **condition.published)
    if condition.record is not None:
        change_the_record(ledger, condition.record)

    result = look_up(environment, **condition.asked)

    assert not found_a_pass(result), result.stdout
    assert result.stderr.strip()


def test_a_pass_made_by_githubs_actions_bot_is_trusted(tmp_path):
    """The account a CI workflow's own token posts as. A stranger in the same
    place is no pass, which is the case above."""
    environment, ledger = a_trusted_record(tmp_path)
    change_the_record(ledger, _made_by(ACTIONS_BOT))

    assert found_a_pass(look_up(environment))


def test_an_account_the_settings_name_is_trusted_and_no_other(tmp_path):
    """How an organisation-owned repository, whose owner cannot post a status,
    names who may. The adapter's default names nobody until a target does."""
    assert not DEFAULTS[TRUSTED_ACCOUNTS_SETTING]
    environment, ledger = a_trusted_record(tmp_path)
    change_the_record(ledger, _made_by(NAMED_ACCOUNT))

    assert not found_a_pass(look_up(environment))
    assert found_a_pass(look_up(
        environment, settings=conftest.tracker_settings(
            **{TRUSTED_ACCOUNTS_SETTING: [STRANGER, NAMED_ACCOUNT]})))
    assert not found_a_pass(look_up(
        environment, settings=conftest.tracker_settings(
            **{TRUSTED_ACCOUNTS_SETTING: [STRANGER]})))


def test_with_no_version_required_a_record_carrying_none_is_trusted(tmp_path):
    """The other side of the version condition: the same record a required
    version refuses is a pass when no version is asked for."""
    environment, _ledger = a_trusted_record(tmp_path, runner_version=None)

    assert found_a_pass(look_up(environment, version_prefix=None))
    assert not found_a_pass(look_up(environment))


# --------------------------------------------------------------------------
# The lookup job: what it asks
# --------------------------------------------------------------------------


def refusing_reads(times: int | None = None) -> dict:
    """The environment change that has the fake refuse a status read: every
    time, or the given number of times and then answer."""
    named = conftest.STATUS_READ_CALL
    return {conftest.TRACKER_FAIL_VARIABLE:
            named if times is None
            else f"{named}{conftest.TRACKER_REFUSAL_SEPARATOR}{times}"}


def test_statuses_that_could_not_be_read_are_asked_again_and_then_are_no_pass(
        tmp_path):
    """A read is asked again a bounded number of times, and a read that never
    answered is no pass. The control is the same read refused one time fewer
    than the bound, which is asked again and answers."""
    environment, ledger = a_trusted_record(tmp_path)

    unread = look_up(environment, extra=refusing_reads())

    assert not found_a_pass(unread)
    assert unread.stderr.strip()
    assert len(conftest.tracker_attempts(
        ledger, conftest.STATUS_READ_CALL)) == READ_ATTEMPTS

    environment, ledger = a_trusted_record(tmp_path / "answered")
    answered = look_up(environment, extra=refusing_reads(READ_ATTEMPTS - 1))

    assert found_a_pass(answered), answered.stderr
    assert len(conftest.tracker_attempts(
        ledger, conftest.STATUS_READ_CALL)) == READ_ATTEMPTS


def test_the_number_of_times_a_refused_read_is_asked_is_the_one_the_settings_give(
        tmp_path):
    """The bound is a setting, so a target that sets it changes it: more asks
    where it is raised and fewer where it is lowered. The control is the
    default, which the test above shows."""
    raised = READ_ATTEMPTS + 2
    environment, ledger = a_trusted_record(tmp_path)

    unread = look_up(environment, extra=refusing_reads(), settings=(
        conftest.tracker_settings(**{READ_ATTEMPTS_SETTING: str(raised)})))

    assert not found_a_pass(unread)
    assert len(conftest.tracker_attempts(
        ledger, conftest.STATUS_READ_CALL)) == raised

    environment, ledger = a_trusted_record(tmp_path / "answered")
    answered = look_up(environment, extra=refusing_reads(raised - 1), settings=(
        conftest.tracker_settings(**{READ_ATTEMPTS_SETTING: str(raised)})))

    assert found_a_pass(answered), answered.stderr
    assert len(conftest.tracker_attempts(
        ledger, conftest.STATUS_READ_CALL)) == raised

    environment, ledger = a_trusted_record(tmp_path / "once")
    once = look_up(environment, extra=refusing_reads(), settings=(
        conftest.tracker_settings(**{READ_ATTEMPTS_SETTING: "1"})))

    assert not found_a_pass(once)
    assert len(conftest.tracker_attempts(
        ledger, conftest.STATUS_READ_CALL)) == 1


def test_the_lookup_asks_every_commit_it_is_handed(tmp_path):
    """CI hands it a pushed commit, its parents and the heads of pull requests
    associated with it, and the pass is wherever the harness's push put it —
    so a pass on a later commit in the list is found, and so is one behind a
    commit whose statuses could not be read at all."""
    environment, _ledger = a_trusted_record(tmp_path)

    later = look_up(environment, commits=[ANOTHER_COMMIT, COMMIT])
    assert found_a_pass(later), later.stderr
    assert json.loads(later.stdout)["commit"] == COMMIT

    behind_an_unread_one = look_up(
        environment, commits=[ANOTHER_COMMIT, COMMIT],
        extra=refusing_reads(READ_ATTEMPTS))
    assert found_a_pass(behind_an_unread_one), behind_an_unread_one.stderr

    assert not found_a_pass(look_up(environment, commits=[ANOTHER_COMMIT]))


# --------------------------------------------------------------------------
# One declaration serves both jobs
# --------------------------------------------------------------------------

#: A context the adapter does not declare, for the adapter declaring it.
ANOTHER_CONTEXT = "xyzzy/a-context-only-a-changed-declaration-holds"


def test_both_jobs_take_the_context_from_one_declaration(tmp_path, monkeypatch):
    """With only that declaration changed the adapter records under the new
    context and finds what it recorded, so neither job carries a context of its
    own; and with the declaration as shipped it finds nothing under the new
    one, so the lookup really is asking for a context rather than accepting
    any."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    with monkeypatch.context() as changed:
        changed.setattr(github_tracker, "PASS_CONTEXT", ANOTHER_CONTEXT)

        posted = publish(environment)

        assert posted.returncode == 0, posted.stderr
        assert [status["context"] for status in statuses(ledger)] == [ANOTHER_CONTEXT]
        assert found_a_pass(look_up(environment))
    assert github_tracker.PASS_CONTEXT != ANOTHER_CONTEXT
    assert not found_a_pass(look_up(environment))


def test_both_jobs_take_the_texts_shape_from_one_declaration(tmp_path):
    """The text a pass carries is composed by `pass_text` and read back by the
    lookup: the text the pass job posts is the one `pass_text` composes, and a
    record carrying the text `pass_text` composes for another tree and version
    is found by a lookup for those, and by none for the tree and version the
    fixture published."""
    environment, ledger = a_trusted_record(tmp_path)
    [posted] = statuses(ledger)
    assert posted["description"] == github_tracker.pass_text(TREE, RUNNER_VERSION)

    change_the_record(ledger, lambda record: record.update(
        description=github_tracker.pass_text(ANOTHER_TREE, ANOTHER_PREFIX + "1")))

    assert found_a_pass(look_up(environment, tree=ANOTHER_TREE,
                                version_prefix=ANOTHER_PREFIX))
    assert not found_a_pass(look_up(environment))


# --------------------------------------------------------------------------
# Who carries the pass job out for this repository
# --------------------------------------------------------------------------


def test_this_repository_publishes_through_the_adapters_pass_job(tmp_path):
    """This repository's configuration, as configured, has the adapter carry
    the pass job out, and what it carries out puts a pass on a commit."""
    config = harness_config.load_config(REPO_ROOT)
    carrier, problem = tracker.carrier(config, tracker.PASS)
    assert not problem
    assert isinstance(carrier, tracker.AdapterJob)
    assert carrier.job == tracker.PASS
    assert carrier.chosen.adapter.name == github_tracker.NAME
    environment, ledger = conftest.fake_tracker(tmp_path)

    posted = carrier.run(
        json.dumps({"commit": COMMIT, "tree": TREE,
                    "repo": REPOSITORY}).encode("utf-8"),
        60.0, cwd=str(tmp_path),
        env={**environment, conftest.TRACKER_POSTS_AS_VARIABLE: OWNER})

    assert posted.returncode == 0, posted.stderr
    [status] = statuses(ledger)
    assert status["context"] == github_tracker.PASS_CONTEXT
