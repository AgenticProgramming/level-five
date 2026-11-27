"""story-235 validation: the reference script records a passing whole-suite run
on a commit, and finds one only where it can be trusted.

A completed run that has already passed the whole suite on exactly the files it
pushed hands a configured command the pushed commit, and a CI workflow asks
whether such a pass names the tree it is about to test before it runs the suite
itself. The reference command the harness ships, `templates/scripts/github.sh`,
answers both: its publishing job puts one commit status on the commit it is
handed, and its lookup job says whether a status naming a given tree can be
trusted. This module drives both jobs, in the template and in this repository's
installed copy, against the suite's stub tracker — the `gh` that
`tests/test_filed_query.py` writes, extended there to answer status reads and
writes — and reaches no network.

What it holds:

  * the publishing job posts one status on the commit it is handed, in the
    success state and under the pass context the script declares, in the
    repository the question names or the push URL it carries names, with a
    text naming the tree and the runner's version, and makes that write once;
  * the lookup job reports a pass for exactly such a record, and no pass for a
    record differing from it in one trust condition — the repository, the
    context, the state, the creator, the tree or the version — nor for
    statuses that could not be read, which it asks for again a bounded number
    of times first;
  * both jobs take the context and the text's shape from one declaration;
  * the jobs CI asks the script for are jobs it answers to, CI records its own
    pass through the publishing job the harness's configuration names, and
    this repository's configuration names the installed script's publishing
    job.

The jobs are named the way their callers name them rather than written here:
the publishing job by this repository's configured pass command, and the lookup
job as the other job `.github/workflows/tests.yml` asks the script for. The
context is read out of the script, GitHub's Actions bot is read out of the
script, the repositories, commits, trees, versions and accounts are this
module's own fixture values, and no record's text is spelled here: a trusted
record is made by the publishing job itself, and a test that needs another
record changes one field of that one.

Every absence asserted here is shown able to fail. Each untrusted record is the
trusted one changed in one respect, and the trusted one is reported by the same
lookup; "the write was made once" sits beside the refused read, which the same
ledger shows asked again; "no call reached the tracker" for a question naming
no repository sits beside the same question naming one, which makes the call;
"an account nobody named is not trusted" sits beside the same record once the
script's configuration names it; and "the original copy finds nothing under
another context" sits beside the copy declaring that context, which finds it.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pytest

import command_words
import harness_config
import suite_pass
from test_filed_query import (
    FAIL_VARIABLE,
    INSTALLED_SCRIPT,
    INTERPRETER,
    POSTS_AS_VARIABLE,
    READ_ATTEMPTS,
    REFUSAL_SEPARATOR,
    STATUS_CREATE_CALL,
    STATUS_READ_CALL,
    TEMPLATE_CONSTANTS,
    TEMPLATE_SCRIPT,
    attempts,
    branch_source,
    ledger_state,
    needs_jq,
    stub_tracker,
)
from test_suite_parallelism import CI_WORKFLOW

REPO_ROOT = Path(suite_pass.__file__).resolve().parents[1]

#: Both copies of the script: the one the harness ships to every target, and
#: the one this repository records its own passes through.
BOTH_COPIES = [pytest.param(TEMPLATE_SCRIPT, id="template"),
               pytest.param(INSTALLED_SCRIPT, id="installed")]


# --------------------------------------------------------------------------
# The jobs, named by their callers
# --------------------------------------------------------------------------

#: This repository's configured pass command, split as the harness splits it
#: before running it: the script, then the job.
CONFIGURED_PASS_COMMAND = command_words.split(
    harness_config.load_config(REPO_ROOT)[suite_pass.COMMAND_KEY])
PASS_JOB = CONFIGURED_PASS_COMMAND[-1]

#: Every place CI's workflow runs the script, as (the script's path, the job).
CI_INVOCATION = re.compile(
    rf"(?P<script>\S*{re.escape(INSTALLED_SCRIPT.name)})\s+(?P<job>[a-z][\w-]*)")


def ci_invocations() -> list[tuple[str, str]]:
    return [(found.group("script"), found.group("job"))
            for found in CI_INVOCATION.finditer(
                CI_WORKFLOW.read_text(encoding="utf-8"))]


def lookup_job() -> str:
    """The job CI asks the script for other than the publishing job.

    Required to be exactly one, so a workflow that stopped asking, or started
    asking for a third job, fails here as itself rather than as a lookup that
    quietly drove the wrong argument.
    """
    others = sorted({job for _script, job in ci_invocations()} - {PASS_JOB})
    assert len(others) == 1, others
    return others[0]


# --------------------------------------------------------------------------
# What the script declares, read out of it
# --------------------------------------------------------------------------

#: The constant naming the context a pass is recorded under, and the one naming
#: the further accounts a pass is trusted from. Names rather than values: the
#: values are read out of the script, and a renamed constant is a resolution
#: that fails rather than an assertion about nothing.
CONTEXT_CONSTANT = "PASS_CONTEXT"
TRUSTED_ACCOUNTS_CONSTANT = "L5_PASS_TRUSTED_ACCOUNTS"


def plain_constant(text: str, name: str) -> str:
    """The value of `name="value"`, assigned once on a line of its own."""
    found = re.findall(rf'^{re.escape(name)}="([^"$]*)"$', text, re.MULTILINE)
    assert len(found) == 1, (name, found)
    return found[0]


def pass_context(script: Path) -> str:
    return plain_constant(script.read_text(encoding="utf-8"), CONTEXT_CONSTANT)


def actions_bot(script: Path) -> str:
    """GitHub's Actions bot, as the script names it in its trust rule."""
    found = set(re.findall(r'"([\w-]+\[bot\])"',
                           script.read_text(encoding="utf-8")))
    assert len(found) == 1, found
    return found.pop()


def trusted_accounts_variable() -> str:
    variable, _default = TEMPLATE_CONSTANTS[TRUSTED_ACCOUNTS_CONSTANT]
    return variable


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
NAMED_ACCOUNT = "a-deploy-account-the-script-names"


def drive(script: Path, job: str, question: dict, environment: dict,
          tmp_path: Path, extra: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [INTERPRETER, str(script), job],
        input=json.dumps(question), capture_output=True, text=True, timeout=60,
        cwd=tmp_path, env={**environment, **(extra or {})})


def publish(script: Path, environment: dict, tmp_path: Path, *,
            posted_by: str = OWNER, extra: dict | None = None,
            **question) -> subprocess.CompletedProcess:
    asked = {"commit": COMMIT, "tree": TREE, "runner_version": RUNNER_VERSION,
             "repo": REPOSITORY}
    asked.update(question)
    asked = {key: value for key, value in asked.items() if value is not None}
    return drive(script, PASS_JOB, asked, environment, tmp_path,
                 {POSTS_AS_VARIABLE: posted_by, **(extra or {})})


def look_up(script: Path, environment: dict, tmp_path: Path, *,
            extra: dict | None = None, **question) -> subprocess.CompletedProcess:
    asked = {"repo": REPOSITORY, "tree": TREE, "version_prefix": VERSION_PREFIX,
             "commits": [COMMIT]}
    asked.update(question)
    asked = {key: value for key, value in asked.items() if value is not None}
    return drive(script, lookup_job(), asked, environment, tmp_path, extra)


def statuses(ledger: Path, repository: str = REPOSITORY,
             commit: str = COMMIT) -> list[dict]:
    return ledger_state(ledger)["statuses"].get(repository, {}).get(commit, [])


def status_calls(ledger: Path) -> list[dict]:
    return ledger_state(ledger)["status_calls"]


def change_the_record(ledger: Path, change: Callable[[dict], None]) -> None:
    """Apply `change` to the one status the stub holds on the fixture's commit."""
    state = ledger_state(ledger)
    held = state["statuses"][REPOSITORY][COMMIT]
    assert len(held) == 1, held
    change(held[0])
    ledger.write_text(json.dumps(state), encoding="utf-8")


def a_trusted_record(script: Path, tmp_path: Path, **published) -> tuple[dict, Path]:
    """A stub tracker holding one pass, posted by the publishing job itself as
    the repository's owner."""
    environment, ledger = stub_tracker(tmp_path)
    posted = publish(script, environment, tmp_path, **published)
    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    return environment, ledger


def found_a_pass(result: subprocess.CompletedProcess) -> bool:
    """Whether the lookup reported a trusted pass: exit zero and one record."""
    if result.returncode != 0:
        assert result.stdout.strip() == "", result.stdout
        return False
    assert len(result.stdout.strip().splitlines()) == 1, result.stdout
    return True


# --------------------------------------------------------------------------
# The publishing job
# --------------------------------------------------------------------------


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_the_publishing_job_puts_one_passing_status_on_the_commit_it_is_handed(
        script, tmp_path):
    environment, ledger = stub_tracker(tmp_path)

    posted = publish(script, environment, tmp_path)

    assert posted.returncode == 0, posted.stderr
    [status] = statuses(ledger)
    assert status["state"] == "success"
    assert status["context"] == pass_context(script)
    assert status["creator"]["login"] == OWNER
    # The text names the tree and the runner's version: both are this
    # module's values, so finding them is reading what the job was handed.
    assert TREE in status["description"]
    assert RUNNER_VERSION in status["description"]
    # One write and nothing else: a publish reads nothing back.
    assert attempts(ledger) == [STATUS_CREATE_CALL]


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
@pytest.mark.parametrize("url, host", [
    pytest.param(f"https://github.com/{REPOSITORY}.git", "", id="https"),
    pytest.param(f"git@github.com:{REPOSITORY}.git", "", id="scp-like"),
    pytest.param(f"ssh://git@github.com/{REPOSITORY}", "", id="ssh-url"),
    pytest.param(f"https://git.example.invalid/{REPOSITORY}.git",
                 "git.example.invalid", id="another-host"),
])
def test_the_status_goes_in_the_repository_the_push_landed_on(
        script, url, host, tmp_path):
    """The harness hands the push URL of the remote its push landed on rather
    than a repository name, so that URL is what decides where the status goes:
    the repository it names, on the host it names."""
    environment, ledger = stub_tracker(tmp_path)

    posted = publish(script, environment, tmp_path, repo=None, remote_url=url,
                     remote="origin", story_id="story-001",
                     tested_tree=ANOTHER_TREE)

    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    [call] = status_calls(ledger)
    assert call["host"] == host


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
@pytest.mark.parametrize("where", [
    pytest.param({"remote_url": "/srv/git/widgets.git"}, id="a-local-path"),
    pytest.param({"remote_url": "../widgets"}, id="a-relative-path"),
    pytest.param({}, id="nothing"),
])
def test_a_question_naming_no_repository_a_status_could_go_in_reaches_no_tracker(
        script, where, tmp_path):
    """A remote on this machine names no repository a status could go in, so
    the job refuses before anything reaches a tracker. The control is the same
    question naming a repository, which makes the call."""
    environment, ledger = stub_tracker(tmp_path)

    refused = publish(script, environment, tmp_path, repo=None, **where)

    assert refused.returncode != 0
    assert refused.stderr.strip()
    assert attempts(ledger) == []

    named = publish(script, environment, tmp_path)
    assert named.returncode == 0, named.stderr
    assert attempts(ledger) == [STATUS_CREATE_CALL]


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_a_refused_post_is_reported_and_not_made_again(script, tmp_path):
    """A write is made once, whatever it exits. The control that this ledger
    sees a call asked again is the refused read below, which it shows asked
    the script's number of times."""
    environment, ledger = stub_tracker(tmp_path)

    refused = publish(script, environment, tmp_path,
                      extra={FAIL_VARIABLE: STATUS_CREATE_CALL})

    assert refused.returncode != 0
    assert refused.stderr.strip()
    assert attempts(ledger) == [STATUS_CREATE_CALL]
    assert statuses(ledger) == []


# --------------------------------------------------------------------------
# The lookup job: what it trusts
# --------------------------------------------------------------------------


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_the_lookup_reports_the_pass_the_publishing_job_recorded(script, tmp_path):
    """The record one job writes is the record the other reads, and the answer
    names the record it trusted."""
    environment, ledger = a_trusted_record(script, tmp_path)

    found = look_up(script, environment, tmp_path)

    assert found_a_pass(found), found.stderr
    named = json.loads(found.stdout)
    assert named["commit"] == COMMIT
    assert named["creator"] == OWNER
    assert TREE in named["description"]
    # Reads only: the lookup posts nothing.
    assert set(attempts(ledger)) == {STATUS_CREATE_CALL, STATUS_READ_CALL}
    assert len(statuses(ledger)) == 1


@dataclass(frozen=True)
class OneCondition:
    """A record differing from the trusted one in one trust condition.

    `record` changes the status the tracker holds; `asked` changes what the
    lookup is asked; `published` changes what the publishing job was handed.
    Each case sets exactly one of them.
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


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
@pytest.mark.parametrize("case", sorted(UNTRUSTED))
def test_a_record_differing_from_a_trusted_one_in_one_condition_is_no_pass(
        script, case, tmp_path):
    """Each trust condition on its own. The control for every case is
    `test_the_lookup_reports_the_pass_the_publishing_job_recorded`: the same
    record and the same question with nothing changed, which is a pass."""
    condition = UNTRUSTED[case]
    environment, ledger = a_trusted_record(script, tmp_path,
                                           **condition.published)
    if condition.record is not None:
        change_the_record(ledger, condition.record)

    result = look_up(script, environment, tmp_path, **condition.asked)

    assert not found_a_pass(result), result.stdout
    assert result.stderr.strip()


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_a_pass_made_by_githubs_actions_bot_is_trusted(script, tmp_path):
    """The account a CI workflow's own token posts as. A stranger in the same
    place is no pass, which is the case above."""
    environment, ledger = a_trusted_record(script, tmp_path)
    change_the_record(ledger, _made_by(actions_bot(script)))

    assert found_a_pass(look_up(script, environment, tmp_path))


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_an_account_the_scripts_configuration_names_is_trusted_and_no_other(
        script, tmp_path):
    """How an organisation-owned repository, whose owner cannot post a status,
    names who may. The template names nobody until a target edits it."""
    assert TEMPLATE_CONSTANTS[TRUSTED_ACCOUNTS_CONSTANT][1] == ""
    environment, ledger = a_trusted_record(script, tmp_path)
    change_the_record(ledger, _made_by(NAMED_ACCOUNT))
    variable = trusted_accounts_variable()

    assert not found_a_pass(look_up(script, environment, tmp_path))
    assert found_a_pass(look_up(
        script, environment, tmp_path,
        extra={variable: f"{STRANGER} {NAMED_ACCOUNT}"}))
    assert not found_a_pass(look_up(
        script, environment, tmp_path, extra={variable: STRANGER}))


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_with_no_version_required_a_record_carrying_none_is_trusted(
        script, tmp_path):
    """The other side of the version condition: the same record a required
    version refuses is a pass when no version is asked for."""
    environment, _ledger = a_trusted_record(script, tmp_path,
                                            runner_version=None)

    assert found_a_pass(look_up(script, environment, tmp_path,
                                version_prefix=None))
    assert not found_a_pass(look_up(script, environment, tmp_path))


# --------------------------------------------------------------------------
# The lookup job: what it asks
# --------------------------------------------------------------------------


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_statuses_that_could_not_be_read_are_asked_again_and_then_are_no_pass(
        script, tmp_path):
    """A read is asked again a bounded number of times, and a read that never
    answered is no pass. The control is the same read refused one time fewer
    than the bound, which is asked again and answers."""
    environment, ledger = a_trusted_record(script, tmp_path)

    unread = look_up(script, environment, tmp_path,
                     extra={FAIL_VARIABLE: STATUS_READ_CALL})

    assert not found_a_pass(unread)
    assert unread.stderr.strip()
    assert len(attempts(ledger, STATUS_READ_CALL)) == READ_ATTEMPTS

    environment, ledger = a_trusted_record(script, tmp_path / "answered")
    answered = look_up(
        script, environment, tmp_path,
        extra={FAIL_VARIABLE:
               f"{STATUS_READ_CALL}{REFUSAL_SEPARATOR}{READ_ATTEMPTS - 1}"})

    assert found_a_pass(answered), answered.stderr
    assert len(attempts(ledger, STATUS_READ_CALL)) == READ_ATTEMPTS


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_the_lookup_asks_every_commit_it_is_handed(script, tmp_path):
    """CI hands it a pushed commit, its parents and the heads of pull requests
    associated with it, and the pass is wherever the harness's push put it —
    so a pass on a later commit in the list is found, and so is one behind a
    commit whose statuses could not be read at all."""
    environment, ledger = a_trusted_record(script, tmp_path)

    later = look_up(script, environment, tmp_path,
                    commits=[ANOTHER_COMMIT, COMMIT])
    assert found_a_pass(later), later.stderr
    assert json.loads(later.stdout)["commit"] == COMMIT

    behind_an_unread_one = look_up(
        script, environment, tmp_path, commits=[ANOTHER_COMMIT, COMMIT],
        extra={FAIL_VARIABLE:
               f"{STATUS_READ_CALL}{REFUSAL_SEPARATOR}{READ_ATTEMPTS}"})
    assert found_a_pass(behind_an_unread_one), behind_an_unread_one.stderr

    assert not found_a_pass(look_up(script, environment, tmp_path,
                                    commits=[ANOTHER_COMMIT]))


# --------------------------------------------------------------------------
# One declaration serves both jobs
# --------------------------------------------------------------------------

#: A context no copy of the script declares, for the copy that declares it.
ANOTHER_CONTEXT = "xyzzy/a-context-only-the-copy-declares"


@needs_jq
@pytest.mark.parametrize("script", BOTH_COPIES)
def test_both_jobs_take_the_context_from_one_declaration(script, tmp_path):
    """A copy of the script with only that declaration changed records under
    the new context and finds what it recorded, so neither job carries a
    context of its own; and the copy as shipped finds nothing under it, so the
    lookup really is asking for a context rather than accepting any."""
    text = script.read_text(encoding="utf-8")
    shipped = plain_constant(text, CONTEXT_CONSTANT)
    copy = tmp_path / "copy" / script.name
    copy.parent.mkdir()
    copy.write_text(text.replace(f'{CONTEXT_CONSTANT}="{shipped}"',
                                 f'{CONTEXT_CONSTANT}="{ANOTHER_CONTEXT}"'),
                    encoding="utf-8")
    assert pass_context(copy) == ANOTHER_CONTEXT
    environment, ledger = stub_tracker(tmp_path)

    posted = publish(copy, environment, tmp_path)

    assert posted.returncode == 0, posted.stderr
    assert [status["context"] for status in statuses(ledger)] == [ANOTHER_CONTEXT]
    assert found_a_pass(look_up(copy, environment, tmp_path))
    assert not found_a_pass(look_up(script, environment, tmp_path))


def job_function(text: str, job: str) -> str:
    """The function the dispatcher hands `job` to, read off its case arm."""
    found = re.findall(rf"^\s*{re.escape(job)}\)\s*shift;\s*(\w+)\s*;;\s*$",
                       text, re.MULTILINE)
    assert len(found) == 1, (job, found)
    return found[0]


@pytest.mark.parametrize("script", BOTH_COPIES)
def test_both_jobs_take_the_texts_shape_from_one_declaration(script):
    """The text a pass carries is composed by one jq declaration and read back
    by the same one: it is assigned once, above both jobs, and both jobs refer
    to it and define no jq function and parse no text of their own. The
    round trip is the lookup test above, which finds what the publishing job
    wrote."""
    text = script.read_text(encoding="utf-8")
    publishing = branch_source(text, job_function(text, PASS_JOB))
    looking = branch_source(text, job_function(text, lookup_job()))
    declarations = re.findall(r"^([A-Z][A-Z0-9_]*)='def ", text, re.MULTILINE)
    shared = [name for name in declarations
              if name in publishing and name in looking]

    assert len(shared) == 1, shared
    assert len(re.findall(rf"^{shared[0]}=", text, re.MULTILINE)) == 1
    for body in (publishing, looking):
        assert "def " not in body
        assert "capture(" not in body
        assert CONTEXT_CONSTANT in body
    assert len(re.findall(rf"^{CONTEXT_CONSTANT}=", text, re.MULTILINE)) == 1


# --------------------------------------------------------------------------
# Who asks the script for which job
# --------------------------------------------------------------------------


#: A job no copy of the script answers to, whose refusal is the shape a refused
#: job of CI's would take.
NO_SUCH_JOB = "xyzzy-not-a-job"


@needs_jq
def test_ci_asks_the_script_only_for_jobs_it_answers_to(tmp_path):
    """Read off what the script says when refusing, rather than off its
    dispatcher's text: a job it does not answer to is named in the refusal,
    so the refusal a job of CI's would draw is that one with its name in it."""
    environment, _ledger = stub_tracker(tmp_path)
    refusal = drive(INSTALLED_SCRIPT, NO_SUCH_JOB, {}, environment, tmp_path)
    assert refusal.returncode != 0
    assert NO_SUCH_JOB in refusal.stderr

    asked = sorted({job for _script, job in ci_invocations()})
    assert asked
    for job in asked:
        answered = drive(INSTALLED_SCRIPT, job, {}, environment, tmp_path)
        assert refusal.stderr.replace(NO_SUCH_JOB, job) not in answered.stderr, job


def test_ci_records_its_own_pass_through_the_publishing_job_the_harness_runs():
    """CI's pass goes through the same job, in the same copy of the script, as
    the harness's, so the record CI writes is one the lookup reads."""
    invoked = ci_invocations()
    assert PASS_JOB in {job for _script, job in invoked}
    assert {script for script, _job in invoked} == {CONFIGURED_PASS_COMMAND[0]}


@needs_jq
def test_this_repository_publishes_through_the_installed_scripts_publishing_job(
        tmp_path):
    """The configured command, as configured, is the installed copy, and the
    job it names is the one that puts a pass on a commit."""
    script, *arguments = CONFIGURED_PASS_COMMAND
    assert (REPO_ROOT / script).resolve() == INSTALLED_SCRIPT.resolve()
    environment, ledger = stub_tracker(tmp_path)

    posted = subprocess.run(
        [INTERPRETER, str(REPO_ROOT / script), *arguments],
        input=json.dumps({"commit": COMMIT, "tree": TREE, "repo": REPOSITORY}),
        capture_output=True, text=True, timeout=60, cwd=tmp_path,
        env={**environment, POSTS_AS_VARIABLE: OWNER})

    assert posted.returncode == 0, posted.stderr
    [status] = statuses(ledger)
    assert status["context"] == pass_context(INSTALLED_SCRIPT)
