"""story-235 validation: the GitHub adapter records a passing whole-suite run on
a commit, and finds one only where it can be trusted.

A completed run that has already passed the whole suite on exactly the files it
pushed hands the tracker the pushed commit, and a CI workflow asks whether such
a pass names the tree it is about to test before it runs the suite itself. The
GitHub adapter, `orchestration/github_tracker.py`, answers both: its `pass` job
puts one commit status on the commit it is handed, and its `lookup` job says
whether a status naming a given tree can be trusted. This module runs both jobs
in this process, against the suite's fake tracker — the `gh` that
`tests/conftest.py` writes, which answers status reads and writes, and the
`ssh` written beside it — and reaches no network and none of the machine's own
SSH settings.

What it holds:

  * the pass job posts one status on the commit it is handed, in the success
    state and under the pass context the adapter declares, in the repository
    the question names or the push URL it carries names, on the host the
    question names or else the server the push URL reaches, with a text
    naming the tree and the runner's version, and makes that write once;
  * a push URL is read the way git reads it: a pass pushed to a form git
    reads as asking the same server for the same repository — a slash after
    the colon or at the end, an empty port — is posted, and found by a
    lookup, where one pushed to the plain scp-like form is; a host in
    brackets is read whole; and a URL with which git would reach no server —
    a file:// URL whatever host it names, a drive path, or a push handed to a
    helper program — is refused in one line before gh or ssh is started;
  * the server a push URL git reaches over SSH reaches is the one ssh says
    its host connects to, asked about as git hands it, without brackets, so a
    nickname from the SSH settings reaches the real server, a host ssh could
    read as an option is never handed to it, bracketed or not, and a question
    naming its repository asks ssh nothing; GitHub's server for SSH over port
    443 reads as the main server it stands for however it was read — ssh's
    answer, an HTTPS URL's host, or the host as written where ssh gives no
    answer; where ssh gives no answer the host is otherwise used as written,
    and a failed post says why, naming the server used; and no line a pass
    prints carries a credential the URL held;
  * the lookup job reports a pass for exactly such a record, and no pass for a
    record differing from it in one trust condition — the repository, the
    context, the state, the creator, the tree or the version — nor for
    statuses that could not be read, which it asks for again as many times as
    the adapter's `read_attempts` setting says, whatever that is set to;
  * the account that recorded a pass, the accounts the settings name, the
    repository's owner and the repository are each matched whatever capitals
    they are written in, and one differing in a letter is another's;
  * a lookup whose server came from a push URL ssh gave no answer for, and
    which finds no pass, says why, as a failed post does, whether the
    statuses could not be read or held no trusted pass; one where ssh
    answered, whose question names its repository, or which finds a pass
    says nothing about ssh;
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
settings name it; "nothing is found under another context" sits beside the
lookup under that context, which finds it; "ssh was not asked" sits beside
the same pass asking it; "nothing printed carries ssh's reason" sits beside
the failed post whose line the same scan finds it in; "a URL naming no server
reached neither gh nor ssh" sits beside the same question pushed to a
repository, which reaches both; and "a lookup says nothing about ssh" sits
beside the same lookup on a server ssh gave no answer for, whose failure the
same scan finds it in.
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

#: A nickname a developer's SSH settings give a server, a push URL naming it,
#: a credential a push URL can carry, and a host ssh would read as one of its
#: options.
NICKNAME = "github-xyzzy-work"
NICKNAMED = f"git@{NICKNAME}:{REPOSITORY}.git"
SECRET = "xyzzy-a-token-no-line-may-carry"
OPTION_HOST = "-oProxyCommand=xyzzy-never-run"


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
    the repository it names, on the server it reaches, which for a URL git
    reaches over SSH is the one ssh says its host connects to, and the fake
    ssh answers a host no setting names as itself."""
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
# The server a push URL reaches, read through ssh
# --------------------------------------------------------------------------


def posted_on(ledger: Path) -> list[str]:
    """The host each status post the fake was asked for named, in order."""
    return [call["host"] for call in status_calls(ledger)]


@pytest.mark.parametrize("address", [
    pytest.param(NICKNAMED, id="scp-like"),
    pytest.param(f"ssh://git@{NICKNAME}/{REPOSITORY}.git", id="ssh-url"),
])
@pytest.mark.parametrize("servers, host", [
    pytest.param({NICKNAME: ANOTHER_HOST}, ANOTHER_HOST, id="ssh-names-the-real-server"),
    pytest.param({}, NICKNAME, id="ssh-answers-the-nickname-as-itself"),
])
def test_a_nickname_from_the_ssh_settings_reaches_the_server_ssh_says_it_connects_to(
        address, servers, host, tmp_path):
    """Read as gh itself reads the same URL: ssh is asked once which server
    the host stands for, and the status is posted there. The control differs
    in what ssh answers: a host no setting names answers as itself."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    posted = publish(environment, repo=None, remote_url=address,
                     extra=conftest.ssh_connects(servers))

    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    assert posted_on(ledger) == [host]
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


def test_githubs_server_for_ssh_over_port_443_is_read_as_the_main_server_it_stands_for(
        tmp_path):
    """Read from the adapter's own declaration: where ssh says a host connects
    to the port-443 server, and where the URL names that server itself, the
    status is posted on the server a question naming the main server posts on."""
    declared = github_tracker.SSH_PORT_443_SERVERS
    assert declared, "the GitHub adapter declares no server for SSH over port 443"
    for port_443, main in declared.items():
        environment, ledger = conftest.fake_tracker(tmp_path / port_443)
        for question, extra in [
                ({"repo": None, "remote_url": NICKNAMED},
                 conftest.ssh_connects({NICKNAME: port_443})),
                ({"repo": None, "remote_url": f"ssh://git@{port_443}:443/{REPOSITORY}.git"},
                 {}),
                ({"host": main}, {})]:
            posted = publish(environment, extra=extra, **question)
            assert posted.returncode == 0, (question, posted.stderr)
        through_ssh, written, named = posted_on(ledger)
        assert through_ssh == written == named, (port_443, posted_on(ledger))
        assert through_ssh != port_443


def test_a_pass_naming_its_repository_asks_ssh_nothing_whatever_its_push_url(tmp_path):
    """The push URL decides the server only where the question names no
    repository. The control is the same question naming none, which asks ssh
    about the URL's host and posts on the server it names."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    connects = conftest.ssh_connects({NICKNAME: ANOTHER_HOST})

    named = publish(environment, remote_url=NICKNAMED, extra=connects)

    assert named.returncode == 0, named.stderr
    assert conftest.ssh_starts(environment) == []
    pushed = publish(environment, repo=None, remote_url=NICKNAMED, extra=connects)
    assert pushed.returncode == 0, pushed.stderr
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]
    assert posted_on(ledger)[-1] == ANOTHER_HOST


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_where_ssh_gives_no_answer_the_host_is_used_as_written_and_only_a_failure_says_why(
        how, tmp_path):
    """A pass posted on the host as written says nothing about ssh; the same
    pass failing says why ssh gave no answer, naming the host it was asked
    about, beside gh's own words, which is the control showing the scan of
    the posted pass's output finds it where it is said. Where ssh did answer,
    the same failure carries gh's words and nothing about ssh, and the failure
    above is that absence's control."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    refusing = {conftest.TRACKER_FAIL_VARIABLE: conftest.STATUS_CREATE_CALL}
    about_ssh = [NICKNAME, *([words] if words else [])]

    posted = publish(environment, repo=None, remote_url=NICKNAMED, extra=silenced)

    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    assert posted_on(ledger) == [NICKNAME]
    assert [line for line in conftest.lines_printed(posted)
            if any(one in line for one in about_ssh)] == []

    failed = publish(environment, repo=None, remote_url=NICKNAMED,
                     extra={**silenced, **refusing})

    assert failed.returncode not in (0, None), failed
    (line,) = conftest.lines_printed(failed)
    assert COMMIT in line
    # gh's own words: the fake names the call it was told to refuse.
    assert conftest.STATUS_CREATE_CALL in line
    assert all(one in line for one in about_ssh), line
    assert NICKNAMED not in line

    answered = publish(environment, repo=None, remote_url=NICKNAMED,
                       extra={**conftest.ssh_connects({NICKNAME: ANOTHER_HOST}), **refusing})

    assert answered.returncode not in (0, None), answered
    (plain,) = conftest.lines_printed(answered)
    assert conftest.STATUS_CREATE_CALL in plain
    assert NICKNAME not in plain


@pytest.mark.parametrize("form", ["git@{host}:{repository}.git",
                                  "ssh://git@{host}/{repository}.git"])
def test_a_host_ssh_could_read_as_an_option_is_never_handed_to_ssh(form, tmp_path):
    """The control is the same URL with a host that is not an option, which
    ssh is asked about."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    publish(environment, repo=None,
            remote_url=form.format(host=OPTION_HOST, repository=REPOSITORY))

    assert conftest.ssh_starts(environment) == []
    publish(environment, repo=None,
            remote_url=form.format(host=NICKNAME, repository=REPOSITORY))
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


#: For each way a pass can end, a push URL carrying a credential, what the
#: environment carries besides, and whether the pass is posted.
CREDENTIALED = {
    "refused": (f"https://x-access-token:{SECRET}@github.com/xyzzy-no-owner.git", {}, False),
    "failed": (f"https://x-access-token:{SECRET}@github.com/{REPOSITORY}.git",
               {conftest.TRACKER_FAIL_VARIABLE: conftest.STATUS_CREATE_CALL}, False),
    "posted": (f"https://x-access-token:{SECRET}@github.com/{REPOSITORY}.git", {}, True),
    "failed-after-ssh-gave-no-answer": (
        f"ssh://git:{SECRET}@{NICKNAME}/{REPOSITORY}.git",
        {conftest.TRACKER_FAIL_VARIABLE: conftest.STATUS_CREATE_CALL,
         **conftest.ssh_fails(conftest.SSH_REFUSAL)}, False),
}


@pytest.mark.parametrize("case", sorted(CREDENTIALED))
def test_no_line_a_pass_prints_carries_a_credential_its_push_url_held(case, tmp_path):
    """Whether the pass is refused, fails or is posted, nothing it prints
    carries the credential or the URL. The control for the scan: a pass that
    was not posted says so in a line the same scan reads the commit in, and a
    posted one landed in the repository the URL names, so the URL was read."""
    address, extra, posts = CREDENTIALED[case]
    environment, ledger = conftest.fake_tracker(tmp_path)

    answer = publish(environment, repo=None, remote_url=address, extra=extra)

    assert (answer.returncode == 0) is posts, answer
    said = conftest.lines_printed(answer)
    assert [line for line in said if SECRET in line or address in line] == []
    if posts:
        assert len(statuses(ledger)) == 1
    else:
        assert [line for line in said if COMMIT in line], said
    assert [word for argv in conftest.tracker_invocations(ledger) for word in argv
            if SECRET in word] == []


# --------------------------------------------------------------------------
# A push URL read the way git reads it
# --------------------------------------------------------------------------

#: The forms a push URL reaching the nickname for the fixture's repository is
#: written in, keyed as `tests/conftest.py` keys them: the plain one, and
#: those whose path git reads as the plain form's though it is written
#: otherwise.
REACHING = conftest.push_addresses_reaching(NICKNAME, REPOSITORY)


@pytest.mark.parametrize("form", conftest.PUSH_FORMS_READ_AS_THE_PLAIN_ONE)
def test_a_pass_pushed_to_any_form_git_reads_as_the_same_repository_is_posted_and_found_where_the_plain_form_is(
        form, tmp_path):
    """git asks the same server for the same repository whichever of these
    forms the URL is written in, so the pass is posted where the same pass
    pushed to the plain scp-like form is — the same call, on the server ssh
    named for the same host, which is asked about each time — and a lookup
    asked with the form finds the pass, reading on that server."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    connects = conftest.ssh_connects({NICKNAME: ANOTHER_HOST})

    plain = publish(environment, repo=None, remote_url=REACHING[conftest.PLAIN_PUSH_FORM],
                    extra=connects)
    written = publish(environment, repo=None, remote_url=REACHING[form], extra=connects)

    assert plain.returncode == 0, plain.stderr
    assert written.returncode == 0, written.stderr
    first, second = status_calls(ledger)
    assert second["argv"] == first["argv"], (first, second)
    assert posted_on(ledger) == [ANOTHER_HOST, ANOTHER_HOST]
    assert len(statuses(ledger)) == 2
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME, NICKNAME]

    found = look_up(environment, repo=None, remote_url=REACHING[form], extra=connects)

    assert found_a_pass(found), found.stderr
    assert status_calls(ledger)[-1]["host"] == ANOTHER_HOST


#: Each form of a push URL with which git would reach no server, ending in the
#: fixture's repository as a URL reaching a server would.
NO_SERVER = conftest.push_addresses_naming_no_server(REPOSITORY)


@pytest.mark.parametrize("form", sorted(NO_SERVER))
def test_a_pass_pushed_where_git_would_reach_no_server_is_refused_in_one_line_before_anything_starts(
        form, tmp_path):
    """A folder on this machine, whatever host a file:// URL names and however
    its scheme is written, a drive path on every system, and a push handed to
    a helper program are refused rather than posted on a server named by
    part of the address, in one line naming the commit and not the URL,
    before gh or ssh is started. A drive path with a slash after its colon
    is in the list because a slash after the colon is read: without the
    drive path read first, it would be a server named by its letter. The
    control is the same question pushed to a repository, which reaches both."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    address = NO_SERVER[form]

    refused = publish(environment, repo=None, remote_url=address)

    assert refused.returncode not in (0, None), refused
    (line,) = conftest.lines_printed(refused)
    assert COMMIT in line
    assert address not in line
    assert conftest.tracker_attempts(ledger) == []
    assert conftest.ssh_starts(environment) == []

    posted = publish(environment, repo=None, remote_url=NICKNAMED)
    assert posted.returncode == 0, posted.stderr
    assert conftest.tracker_attempts(ledger) == [conftest.STATUS_CREATE_CALL]
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


#: Each form of a push URL writing a host in brackets, for the fixture's
#: repository.
BRACKETED = conftest.push_addresses_in_brackets(conftest.BRACKETED_HOST, REPOSITORY)


@pytest.mark.parametrize("form", sorted(BRACKETED))
def test_a_host_written_in_brackets_is_read_whole_and_handed_to_ssh_without_them(
        form, tmp_path):
    """The colons inside the brackets are the host's, so the repository is
    the one git asks for, and ssh is asked about the host as git hands it,
    without the brackets; the status is posted on the server ssh names."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    posted = publish(environment, repo=None, remote_url=BRACKETED[form],
                     extra=conftest.ssh_connects({conftest.BRACKETED_HOST: ANOTHER_HOST}))

    assert posted.returncode == 0, posted.stderr
    assert len(statuses(ledger)) == 1
    assert posted_on(ledger) == [ANOTHER_HOST]
    assert conftest.ssh_hosts_asked(environment) == [conftest.BRACKETED_HOST]


@pytest.mark.parametrize("form", sorted(BRACKETED))
def test_a_host_in_brackets_ssh_could_read_as_an_option_is_never_handed_to_ssh(
        form, tmp_path):
    """What git would hand ssh is the host without its brackets, which here
    begins with -, so ssh is never started. The control is the same form with
    a host that is not an option, which ssh is asked about without its
    brackets."""
    environment, ledger = conftest.fake_tracker(tmp_path)

    publish(environment, repo=None,
            remote_url=conftest.push_addresses_in_brackets(OPTION_HOST, REPOSITORY)[form])

    assert conftest.ssh_starts(environment) == []
    publish(environment, repo=None,
            remote_url=conftest.push_addresses_in_brackets(NICKNAME, REPOSITORY)[form])
    assert conftest.ssh_hosts_asked(environment) == [NICKNAME]


def test_githubs_server_for_ssh_over_port_443_in_an_https_url_is_read_as_the_main_server(
        tmp_path):
    """Read from the adapter's own declaration: a push that landed on the
    port-443 name landed on the main server, so a pass pushed to it over HTTPS
    is posted where a question naming the main server posts, and ssh is asked
    nothing. The control for that absence is the same server in an scp-like
    URL, which ssh is asked about."""
    declared = github_tracker.SSH_PORT_443_SERVERS
    assert declared, "the GitHub adapter declares no server for SSH over port 443"
    for port_443, main in declared.items():
        environment, ledger = conftest.fake_tracker(tmp_path / port_443)

        over_https = publish(environment, repo=None,
                             remote_url=f"https://{port_443}/{REPOSITORY}.git")
        named = publish(environment, host=main)

        assert over_https.returncode == 0, over_https.stderr
        assert named.returncode == 0, named.stderr
        written, by_name = posted_on(ledger)
        assert written == by_name, (port_443, posted_on(ledger))
        assert len(statuses(ledger)) == 2
        assert conftest.ssh_starts(environment) == []
        over_ssh = publish(environment, repo=None, remote_url=f"git@{port_443}:{REPOSITORY}.git")
        assert over_ssh.returncode == 0, over_ssh.stderr
        assert conftest.ssh_hosts_asked(environment) == [port_443]


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_where_ssh_gives_no_answer_githubs_port_443_server_is_read_as_the_main_server_and_a_failure_names_it(
        how, tmp_path):
    """The port-443 server written in the URL, and ssh giving no answer for
    it: the pass is posted where a question naming the main server posts. The
    same pass failing says why ssh gave no answer, naming the server it was
    asked about, the main server used, standing as a name of its own, and
    ssh's own words where there are any. Its clause is not the one a host
    used as written carries: that one is the clause the same failure carries
    for the nickname, with the port-443 server put in its place."""
    declared = github_tracker.SSH_PORT_443_SERVERS
    assert declared, "the GitHub adapter declares no server for SSH over port 443"
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    refusing = {conftest.TRACKER_FAIL_VARIABLE: conftest.STATUS_CREATE_CALL}
    for port_443, main in declared.items():
        environment, ledger = conftest.fake_tracker(tmp_path / port_443)
        addresses = conftest.push_addresses_over_port_443(port_443, REPOSITORY)
        for address in addresses:
            posted = publish(environment, repo=None, remote_url=address, extra=silenced)
            assert posted.returncode == 0, (address, posted.stderr)
        named = publish(environment, host=main)
        assert named.returncode == 0, named.stderr
        *written, by_name = posted_on(ledger)
        assert written == [by_name] * len(addresses), (port_443, posted_on(ledger))

        failed = publish(environment, repo=None, remote_url=addresses[0],
                         extra={**silenced, **refusing})

        assert failed.returncode not in (0, None), failed
        (line,) = conftest.lines_printed(failed)
        assert COMMIT in line
        assert conftest.STATUS_CREATE_CALL in line
        assert port_443 in line, line
        assert conftest.names_host_alone(line, main), line
        assert words is None or words in line, line
        assert addresses[0] not in line

        as_written = publish(environment, repo=None,
                             remote_url=REACHING[conftest.PLAIN_PUSH_FORM],
                             extra={**silenced, **refusing})
        (ordinary,) = conftest.lines_printed(as_written)
        assert NICKNAME in ordinary, ordinary
        assert line != ordinary.replace(NICKNAME, port_443), line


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


def in_other_capitals(name: str) -> str:
    swapped = name.swapcase()
    assert swapped != name and swapped.lower() == name.lower(), name
    return swapped


def differing_in_a_letter(name: str) -> str:
    """`name` with its first letter replaced by another one."""
    return ("b" if name[0].lower() == "a" else "a") + name[1:]


REPOSITORYS_NAME = REPOSITORY.split("/")[1]


def _answered_as(name: str) -> Callable[[dict], None]:
    """The status's own address naming the repository `name` under its owner."""
    def change(record: dict) -> None:
        record["url"] = record["url"].replace(f"/{REPOSITORYS_NAME}/", f"/{name}/")
    return change


#: Each name a recorded pass is trusted by, respelled in one place by the way
#: of respelling given: the change that makes to the record, and the accounts
#: the settings then name.
NAMED_IN_A_PASS = {
    "the-owner-who-recorded-it": lambda respelled: (_made_by(respelled(OWNER)), []),
    "the-actions-bot": lambda respelled: (_made_by(respelled(ACTIONS_BOT)), []),
    "a-trusted-account-as-it-recorded-it": lambda respelled: (
        _made_by(respelled(NAMED_ACCOUNT)), [NAMED_ACCOUNT]),
    "a-trusted-account-as-the-settings-write-it": lambda respelled: (
        _made_by(NAMED_ACCOUNT), [respelled(NAMED_ACCOUNT)]),
    "the-repository-as-github-answers-it": lambda respelled: (
        _answered_as(respelled(REPOSITORYS_NAME)), []),
}

#: How a name is respelled, and whether it is then still the same one.
RESPELLED = ((in_other_capitals, True), (differing_in_a_letter, False))


@pytest.mark.parametrize("named", sorted(NAMED_IN_A_PASS))
def test_a_name_a_pass_is_trusted_by_is_matched_whatever_capitals_it_is_written_in(
        named, tmp_path):
    """GitHub ignores letter case in an account's name and a repository's, so
    one written in other capitals is the same one. The control is the same
    record with one letter of that name changed, which is another's and is no
    pass."""
    for respelled, same in RESPELLED:
        change, accounts = NAMED_IN_A_PASS[named](respelled)
        environment, ledger = a_trusted_record(tmp_path / respelled.__name__)
        change_the_record(ledger, change)

        found = look_up(environment, settings=conftest.tracker_settings(
            **{TRUSTED_ACCOUNTS_SETTING: accounts}))

        assert found_a_pass(found) is same, (respelled.__name__, found.stderr)


@pytest.mark.parametrize("part", ["the-owner", "the-name"])
def test_a_pass_is_found_where_the_question_writes_the_repository_in_other_capitals(
        part, tmp_path):
    """The question's owner, or its repository's name, in capitals the record
    does not write it in. GitHub answers such a question for the repository it
    names, so the fake is told to answer the record for it, the record's own
    address and its creator as they were recorded. The control is the same
    question one letter away, naming another repository than the record's."""
    for respelled, same in RESPELLED:
        environment, ledger = a_trusted_record(tmp_path / respelled.__name__)
        asked = (f"{respelled(OWNER)}/{REPOSITORYS_NAME}" if part == "the-owner"
                 else f"{OWNER}/{respelled(REPOSITORYS_NAME)}")

        def answered_for_it_too(state: dict) -> None:
            state["statuses"][asked] = state["statuses"][REPOSITORY]
        conftest.rewrite_tracker_ledger(ledger, answered_for_it_too)

        found = look_up(environment, repo=asked)

        assert found_a_pass(found) is same, (asked, found.stderr)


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
# The lookup job: what it says about ssh
# --------------------------------------------------------------------------


@pytest.mark.parametrize("unread", [
    pytest.param(True, id="statuses-that-could-not-be-read"),
    pytest.param(False, id="statuses-holding-no-pass"),
])
@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_a_lookup_finding_no_pass_on_a_server_ssh_gave_no_answer_for_says_why(
        how, unread, tmp_path):
    """A lookup whose server came from a push URL ssh gave no answer for
    ends its failure with why, naming the host ssh was asked about and ssh's
    own words where there are any, after the lookup's own words, as a failed
    post does; whether the statuses could not be read or were read and held
    no trusted pass. Where ssh answered, and where the question names its
    repository, the same failure says nothing about ssh; the failure above is
    both absences' control."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    about_ssh = [NICKNAME, *([words] if words else [])]
    reads = refusing_reads() if unread else {}

    missed = look_up(environment, repo=None, remote_url=NICKNAMED,
                     extra={**silenced, **reads})

    assert not found_a_pass(missed), missed.stdout
    (line,) = conftest.lines_printed(missed)
    assert TREE in line
    assert all(one in line for one in about_ssh), line
    # The lookup's own words come first: gh's refusal where the statuses
    # could not be read, the tree where they held no pass.
    own = line.rindex(conftest.STATUS_READ_CALL if unread else TREE)
    assert own < min(line.index(one) for one in about_ssh), line
    assert NICKNAMED not in line
    assert status_calls(ledger)[-1]["host"] == NICKNAME

    answered = look_up(environment, repo=None, remote_url=NICKNAMED,
                       extra={**conftest.ssh_connects({NICKNAME: ANOTHER_HOST}), **reads})

    assert not found_a_pass(answered), answered.stdout
    (plain,) = conftest.lines_printed(answered)
    assert TREE in plain
    assert [one for one in about_ssh if one in plain] == [], plain

    started = len(conftest.ssh_starts(environment))
    named = look_up(environment, remote_url=NICKNAMED, extra={**silenced, **reads})

    assert not found_a_pass(named), named.stdout
    (plain,) = conftest.lines_printed(named)
    assert TREE in plain
    assert [one for one in about_ssh if one in plain] == [], plain
    assert len(conftest.ssh_starts(environment)) == started


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_a_lookup_that_finds_a_pass_says_nothing_about_ssh(how, tmp_path):
    """A pass found on the host a push URL ssh gave no answer for names, used
    as written, is answered with nothing about ssh. The control is the same
    lookup asked about another tree, which finds none and says why."""
    environment, ledger = a_trusted_record(tmp_path)
    silenced, words = conftest.ssh_giving_no_answer(how, tmp_path)
    about_ssh = [NICKNAME, *([words] if words else [])]

    found = look_up(environment, repo=None, remote_url=NICKNAMED, extra=silenced)

    assert found_a_pass(found), found.stderr
    assert status_calls(ledger)[-1]["host"] == NICKNAME
    assert [line for line in conftest.lines_printed(found)
            if any(one in line for one in about_ssh)] == []

    missed = look_up(environment, repo=None, remote_url=NICKNAMED, tree=ANOTHER_TREE,
                     extra=silenced)

    assert not found_a_pass(missed), missed.stdout
    (line,) = conftest.lines_printed(missed)
    assert all(one in line for one in about_ssh), line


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
