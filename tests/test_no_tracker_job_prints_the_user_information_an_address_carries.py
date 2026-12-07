"""No tracker job prints the user information an address carries.

An address can carry a user name and password, or a token written as its
user name, before its host (https://user:token@host/...), as a push address
git keeps often does and as an issue's address a person pastes may. What
either tracker adapter prints on stderr, its own words naming a key or a
blocker and the words of glab or gh it quotes alike, goes through the one
frame both adapters run a job in, which removes that user information from
every address it prints and still names the address. Each case drives that
frame, or an adapter in this process against the suite's fakes or a
stand-in for its one service seam, and reads what was printed.

  * **However a job ends.** Answered, failed, raised before or after its
    state was built, past its bound, or refused as a job the adapter does not
    answer to: no line on stderr carries the user information, and a line
    that named the address still names it without it.
  * **Wherever the address came from.** On both adapters: a key, with gh's
    words quoting it; a blocker, in the GitLab adapter's report of a weak
    dependency and in a GitHub filing's failure, with gh's words quoting it;
    and the words a refusing tool said, for every job. A pass's push address
    is held by the cases this story leaves unedited,
    `test_no_line_a_pass_prints_carries_a_credential_its_push_address_held`
    and `test_a_pass_whose_push_address_carries_user_information_fails_without_printing_it`.
  * **A cut inside an address.** A tool's words cut to their bounded tail
    carry no part of the user information, even where the cut falls inside
    it.
  * **Nothing else.** Text carrying no user information is printed as it
    was said: an address without it, the scp-like form git@host:path, an
    address with an @ after its host in its path, query or fragment, an @ in
    the words after an address, and a mail address. What a job answers on
    stdout is printed as it answered it.
  * **Written once.** Both adapters print through the one removal, and the
    GitLab adapter's pass names its push address through it rather than
    through a removal of its own.

Every absence asserted here sits beside its control, named where it stands.
"""
from __future__ import annotations

import json

import pytest

import command_transport
import conftest
import github_tracker
import gitlab_tracker
import tracker
import tracker_jobs
from test_a_gitlab_address_under_a_sub_path_names_its_issue import (
    CREDENTIALS,
    SECRET,
    USER,
    a_pass,
    carrying,
    https_push_carrying,
    under_a_sub_path,
    user_information_in,
)
from test_every_adapter_failure_carries_what_gh_said import QUESTIONS as GITHUB_QUESTIONS
from test_every_adapter_failure_carries_what_gh_said import refusing_every_call as refusing_gh
from test_the_github_adapter_keeps_its_jobs_promises_on_every_system import (
    an_entry as github_entry,
)
from test_the_github_adapter_keeps_its_jobs_promises_on_every_system import reference
from test_the_github_adapter_keeps_its_jobs_promises_on_every_system import run as on_github
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    KEY,
    address_of,
    an_entry,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    QUESTIONS as GITLAB_QUESTIONS,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    refusing_every_call as refusing_glab,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import run as on_gitlab

#: A host and a path this module names for itself.
A_HOST = "xyzzy-host.invalid"
A_PATH = "/xyzzy-owner/xyzzy-project"

#: The schemes an address in a printed line is written with here: a web
#: address's, and one git reaches over SSH.
SCHEMES = ["https", "ssh"]

#: The address an address carrying user information is printed as: the same
#: one without it.
WITHOUT = ""


def an_address(credentials: str = WITHOUT, scheme: str = "https") -> str:
    """An address on `A_HOST`, carrying `credentials` before the host."""
    return f"{scheme}://{credentials}{A_HOST}{A_PATH}"


def a_brief_quoting(address: str) -> dict:
    """A brief whose body quotes `address`, as a brief about a credential
    left in a push address may."""
    return {"title": "xyzzy: a push address keeps its token",
            "body": f"The remote is {address}, token and all.",
            "paths": ["xyzzy-src/remote.py"]}


# ===========================================================================
# However a job ends
# ===========================================================================

def a_job() -> tracker_jobs.Job:
    """A job's state as the frame holds one, with no settings: no job here
    reads one."""
    return tracker_jobs.Job({}, 60.0, None, None)


def saying_then(line: str, then):
    """A job that says `line`, then ends as `then` does, handed its state."""
    def job(state, question):
        state.say(line)
        return then(state)
    return job


def raising(line: str):
    def raised(*args):
        raise RuntimeError(line)
    return raised


def expiring(state):
    raise tracker_jobs.Expired()


#: Each way a job can end, built from a line naming an address: the job name
#: the frame is asked to carry out, how it builds the job's state, and the
#: jobs it answers to. An answered job answers the same line on stdout.
ENDINGS = {
    "answered": lambda line: (tracker.QUERY, a_job,
                              {tracker.QUERY: saying_then(line, lambda state: line)}),
    "failed": lambda line: (tracker.QUERY, a_job,
                            {tracker.QUERY: lambda state, question: state.fail(line)}),
    "raised": lambda line: (tracker.QUERY, a_job, {tracker.QUERY: raising(line)}),
    "raised-before-its-state-was-built": lambda line: (
        tracker.QUERY, raising(line), {tracker.QUERY: saying_then(line, lambda state: None)}),
    "past-its-bound": lambda line: (tracker.QUERY, a_job,
                                    {tracker.QUERY: saying_then(line, expiring)}),
    "refused-as-a-job-it-does-not-answer-to": lambda line: (line, a_job, {}),
}

#: How each ending shows in what the frame answers, so a case is known to
#: have ended the way it is named.
ENDED_AS = {
    "answered": lambda outcome: outcome.returncode == 0,
    "failed": lambda outcome: outcome.returncode not in (0, None),
    "raised": lambda outcome: outcome.returncode not in (0, None),
    "raised-before-its-state-was-built": lambda outcome: outcome.returncode not in (0, None),
    "past-its-bound": lambda outcome: outcome.timed_out and outcome.returncode is None,
    "refused-as-a-job-it-does-not-answer-to": lambda outcome: outcome.returncode not in (0, None),
}


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize("credentials", CREDENTIALS)
@pytest.mark.parametrize("ending", list(ENDINGS))
def test_no_line_on_stderr_carries_user_information_however_the_job_ends(
        ending, credentials, scheme):
    line = f"xyzzy: the job named {an_address(credentials, scheme)} here"
    name, make_job, jobs = ENDINGS[ending](line)

    outcome = tracker_jobs.run(name, b"{}", make_job, jobs)

    assert ENDED_AS[ending](outcome), outcome
    printed = outcome.stderr.decode("utf-8")
    assert user_information_in(printed) == []
    assert an_address(WITHOUT, scheme) in printed, printed

    # The control for that absence: the line the job said carries the user
    # information the check looks for, so a line printed as it was said is
    # one the same check reports.
    assert user_information_in(line)
    if ending == "answered":
        # What the job answered on stdout is printed as it answered it, the
        # user information included: the removal touches stderr alone.
        assert outcome.stdout.decode("utf-8") == f"{line}\n"


# ===========================================================================
# Wherever the address came from
# ===========================================================================

@pytest.mark.parametrize("credentials", CREDENTIALS)
def test_on_gitlab_a_key_carrying_user_information_is_named_without_it(credentials, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    brief = a_brief_quoting(an_address(credentials))
    address_of(on_gitlab(tracker.SYNC, an_entry(KEY, brief), environment, tmp_path))
    plain = conftest.glab_issue_address(conftest.glab_issues(ledger)[-1]["iid"])
    key = carrying(plain, credentials)

    refused = on_gitlab(tracker.QUERY, {"key": key}, environment, tmp_path,
                        extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_ISSUE_READ})

    assert refused.returncode not in (0, None), refused
    assert user_information_in(refused.stderr) == []
    assert plain in refused.stderr, refused.stderr

    # The control for that absence: the key the fetch was handed carries the
    # user information the check looks for.
    assert user_information_in(key)

    # The control for the removal touching stderr alone: the same fetch,
    # answered, answers on stdout the brief as it was filed, the address it
    # quotes carrying its user information.
    answered = on_gitlab(tracker.QUERY, {"key": key}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["brief"] == brief


@pytest.mark.parametrize("credentials", CREDENTIALS)
def test_on_github_a_key_and_ghs_words_quoting_it_are_printed_without_its_user_information(
        credentials, tmp_path):
    """An address naming no issue, which gh refuses quoting it whole."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    brief = a_brief_quoting(an_address(credentials))
    url = reference(on_github(tracker.SYNC, github_entry(KEY, brief), environment, tmp_path))
    plain = f"{conftest.TRACKER_REPOSITORY}/issues/xyzzy"
    key = carrying(plain, credentials)

    refused = on_github(tracker.QUERY, {"key": key}, environment, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert user_information_in(refused.stderr) == []
    assert conftest.TRACKER_INVALID_ISSUE_FORMAT % plain in refused.stderr, refused.stderr

    # The control for that absence: what gh said quotes the key with the
    # user information the check looks for.
    assert user_information_in(conftest.TRACKER_INVALID_ISSUE_FORMAT % key)

    # The control for the removal touching stderr alone: a fetch of the
    # filed issue answers on stdout the brief as it was filed, the address it
    # quotes carrying its user information.
    answered = on_github(tracker.QUERY, {"key": url}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["brief"] == brief


@pytest.mark.parametrize("credentials", CREDENTIALS)
def test_on_gitlab_a_blocker_carrying_user_information_is_reported_without_it(
        credentials, tmp_path):
    """The filing is answered, and reports on stderr that the blocker is
    recorded only as related, naming it."""
    environment, ledger = conftest.fake_glab(tmp_path)
    plain = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))
    blocker = carrying(plain, credentials)

    filed = on_gitlab(tracker.SYNC, an_entry(KEY, blockers=[blocker]), environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    assert user_information_in(filed.stderr) == []
    assert [line for line in filed.stderr.splitlines()
            if line.startswith(command_transport.WEAK_DEPENDENCY_PREFIX) and plain in line], \
        filed.stderr

    # The control for that absence: the blocker the filing was handed
    # carries the user information the check looks for.
    assert user_information_in(blocker)


@pytest.mark.parametrize("credentials", CREDENTIALS)
def test_on_github_a_blocker_and_ghs_words_quoting_it_are_printed_without_its_user_information(
        credentials, tmp_path):
    """A blocker named by an address naming no issue, which gh refuses
    quoting it whole, so the filing fails naming it."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    plain = f"{conftest.TRACKER_REPOSITORY}/issues/xyzzy-blocker"
    blocker = carrying(plain, credentials)

    failed = on_github(tracker.SYNC,
                       github_entry(KEY, a_brief_quoting(an_address()), blockers=[blocker]),
                       environment, tmp_path)

    assert failed.returncode not in (0, None), failed
    assert user_information_in(failed.stderr) == []
    assert conftest.TRACKER_INVALID_ISSUE_FORMAT % plain in failed.stderr, failed.stderr

    # The control for that absence: what gh said quotes the blocker with the
    # user information the check looks for.
    assert user_information_in(conftest.TRACKER_INVALID_ISSUE_FORMAT % blocker)


#: Each adapter: its module, the name of its one service seam there, what
#: stands in for that seam refusing every call with the words it is given,
#: the question each of its jobs is asked, how one job of it is run, and its
#: settings at their defaults.
ADAPTERS = {
    "gitlab": (gitlab_tracker, "run_glab", refusing_glab, GITLAB_QUESTIONS,
               conftest.run_gitlab_job, conftest.gitlab_settings),
    "github": (github_tracker, "run_gh", refusing_gh, GITHUB_QUESTIONS,
               conftest.run_tracker_job, conftest.tracker_settings),
}

#: Every job of every adapter.
ADAPTER_JOBS = [pytest.param(adapter, job, id=f"{adapter}-{job}")
                for adapter, held in ADAPTERS.items() for job in sorted(held[3])]


def refused_by_the_tool(adapter: str, job: str, words: str, monkeypatch,
                        tmp_path) -> conftest.TrackerRun:
    """One job of `adapter`, its tool refusing every call saying `words`."""
    module, seam, refusing, questions, run, settings = ADAPTERS[adapter]
    monkeypatch.setattr(module, seam, refusing(words))
    name, question, _first_call = questions[job]
    return run(name, question, settings(), {}, cwd=tmp_path)


@pytest.mark.parametrize("credentials", CREDENTIALS)
@pytest.mark.parametrize("adapter, job", ADAPTER_JOBS)
def test_the_words_a_refusing_tool_said_are_quoted_without_user_information(
        adapter, job, credentials, monkeypatch, tmp_path):
    words = f"xyzzy: the request to {an_address(credentials)} was refused"

    refused = refused_by_the_tool(adapter, job, words, monkeypatch, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert user_information_in(refused.stderr) == []
    assert an_address() in refused.stderr, refused.stderr

    # The control for that absence: the words the tool said carry the user
    # information the check looks for.
    assert user_information_in(words)


# ===========================================================================
# A cut inside an address
# ===========================================================================

def cut_inside_the_secret(credentials: str) -> tuple[str, str]:
    """A tool's words ending in an address carrying `credentials`, so long
    that the last `ERROR_TAIL_LENGTH` characters of them begin halfway
    through the secret: the words, and the part of the secret those
    characters begin with."""
    bound = tracker_jobs.ERROR_TAIL_LENGTH
    address = an_address(credentials)
    at = address.index(SECRET) + len(SECRET) // 2
    kept = address[at:]
    words = f"xyzzy: {'=' * bound} {address} {'=' * (bound - len(kept) - 1)}"
    return words, SECRET[len(SECRET) // 2:]


@pytest.mark.parametrize("credentials", CREDENTIALS)
@pytest.mark.parametrize("adapter, job", ADAPTER_JOBS)
def test_a_tools_words_cut_inside_an_address_carry_no_part_of_its_user_information(
        adapter, job, credentials, monkeypatch, tmp_path):
    words, part = cut_inside_the_secret(credentials)
    # The precondition: the bounded tail of the words as said begins with
    # part of the secret and not the whole of it, which no check for the
    # whole secret would see.
    cut = words[-tracker_jobs.ERROR_TAIL_LENGTH:]
    assert cut.startswith(part), cut[:40]
    assert user_information_in(cut) == []

    refused = refused_by_the_tool(adapter, job, words, monkeypatch, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert part not in refused.stderr, refused.stderr
    assert user_information_in(refused.stderr) == []
    assert f"{A_HOST}{A_PATH}" in refused.stderr, refused.stderr


# ===========================================================================
# Nothing else
# ===========================================================================

#: Text carrying no user information, each written as a tool may say it.
CARRYING_NONE = {
    "an-address-without-it": an_address(),
    "the-scp-like-form": f"git@{A_HOST}:{A_PATH.lstrip('/')}.git",
    "an-at-in-the-path": f"https://{A_HOST}/xyzzy-owner/xyzzy@project",
    "an-at-in-the-query": f"{an_address()}?by=xyzzy@example.invalid",
    "an-at-in-the-fragment": f"{an_address()}#xyzzy@note",
    "an-at-in-the-words-after-an-address": f"https://{A_HOST} said xyzzy@example.invalid",
    "a-mail-address": "mailto:xyzzy@example.invalid",
}

#: An address beside that text in the same words, on a host of its own, and
#: the user information it carries.
BESIDE = "https://xyzzy-beside.invalid/xyzzy-owner/xyzzy-beside"
BESIDE_CREDENTIALS = f"{USER}:{SECRET}@"


@pytest.mark.parametrize("text", list(CARRYING_NONE))
@pytest.mark.parametrize("adapter", list(ADAPTERS))
def test_text_carrying_no_user_information_is_printed_as_it_was_said(
        adapter, text, monkeypatch, tmp_path):
    said = CARRYING_NONE[text]
    words = f"xyzzy: {said} and {carrying(BESIDE, BESIDE_CREDENTIALS)}"

    refused = refused_by_the_tool(adapter, "fetch", words, monkeypatch, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert said in refused.stderr, refused.stderr

    # The control for "as it was said": the address beside it in the same
    # words is printed without its user information, so the removal was at
    # work on these words and left this text alone.
    assert user_information_in(words)
    assert user_information_in(refused.stderr) == []
    assert BESIDE in refused.stderr, refused.stderr


# ===========================================================================
# Written once
# ===========================================================================

#: What the stand-in for the shared removal writes in place of the secret.
MARKED = "xyzzy-marked-by-the-one-removal"


def test_both_adapters_print_through_the_one_removal_and_the_gitlab_pass_has_none_of_its_own(
        monkeypatch, tmp_path):
    """The shared removal is stood in for by one that marks the secret and
    removes nothing, so a line that went through it carries the mark, and a
    line whose address an adapter had already stripped of its user
    information carries none."""
    monkeypatch.setattr(tracker_jobs, "without_user_information",
                        lambda text: text.replace(SECRET, MARKED))
    credentials = f"{USER}:{SECRET}@"

    gitlab_environment, _ledger = under_a_sub_path(tmp_path / "gitlab")
    pushed = https_push_carrying(credentials, "")
    outside = on_gitlab(tracker.PASS, a_pass(remote_url=pushed), gitlab_environment, tmp_path)

    assert outside.returncode not in (0, None), outside
    assert MARKED in outside.stderr, outside.stderr

    github_environment, _ledger = conftest.fake_tracker(tmp_path / "github")
    key = carrying(f"{conftest.TRACKER_REPOSITORY}/issues/xyzzy", credentials)
    refused = on_github(tracker.QUERY, {"key": key}, github_environment, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert MARKED in refused.stderr, refused.stderr
