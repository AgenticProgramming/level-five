"""On a GitLab under a sub-path, an address names the issue or project beneath it.

A GitLab can be served under a sub-path, such as https://example.com/gitlab,
so that every web address it gives begins with that sub-path, while its API
names a project by its path alone. The GitLab adapter reads an address against
where that GitLab's web pages start, which it learns from GitLab's answer about
the account glab is logged in as, rather than from anything configured. Each
case drives the adapter in this process against the suite's fake `glab`
(conftest's), standing for a GitLab under the sub-path below, and reads what
happened from the fake's own record.

The fake under the sub-path also holds a decoy: a project whose path is the
sub-path followed by the path of the project a bare number names, with an
issue of the same number. That is the project an address would name if the
sub-path were read as part of the project's path, so a reading that does that
acts on the decoy, and the cases below see it.

  * **Every job that reads an address.** The fetch, the item job's publish and
    moves, and the recording of a blocker each act on the issue an address
    under the sub-path names, and on no other. That includes the address the
    sync job itself returned. A pass whose project is read from an HTTPS push
    address under the sub-path is posted in the project it names, and one read
    from an SSH push address, which carries no sub-path, in the project its
    path names.
  * **At the root of its server.** On a GitLab with no sub-path, an address
    whose project's first group is named like the sub-path above names that
    project, in the fetch, the item job, a blocker and a pass.
  * **Failing before any write.** Where the read of where the web pages start
    is refused after its retries, the job fails naming the address and writes
    nothing, and a filing waiting on a blocker named that way stays pending.
    Where an address is not beneath them, the job fails naming the address
    and writes nothing. A pass whose HTTPS push address carries a user name
    and password, or a token as its user name, fails naming that address
    without them.
  * **In any capitals.** An address writing the sub-path in other capitals
    is read beneath it, in the fetch, the item job's publish and moves, a
    blocker and a pass's HTTPS push address, each acting on the issue or
    project it names and not on the decoy. An address whose first segment
    runs on past the sub-path is beneath no web page whatever its capitals,
    and the job fails naming the address before anything is written.
  * **Read sparingly.** Where the web pages start is read at most once in a
    job however many addresses it reads, again in the next job, never for a
    number, and never for a pass whose project is named or whose push address
    is over SSH.
  * **User information in an issue's address.** An issue's address carrying
    a user name and password, or a token as its user name, names the issue
    the same address without it names, in the fetch, the item job's publish
    and a blocker. No argument handed to glab carries the user information,
    the server reaches glab as the address writes it, capitals included, and
    addresses with and without user information share one read of where the
    web pages start.

Every absence asserted here sits beside its control, named where it stands.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import gitlab_tracker
import tracker
import tracker_jobs
from test_a_fetched_key_names_its_issue_when_handed_back import (
    A_PERSONS_TEXT,
    A_SCOPE,
    DOCUMENT,
    LAST,
    OTHER_PROJECT,
    carries_the_story,
    column_of,
    hand_back_to_gitlab,
    in_the_scope,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    A_BRIEF,
    COMMIT,
    KEY,
    RUNNER,
    STORY,
    TREE,
    address_of,
    an_entry,
    requests_since,
    writes,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import run as on_gitlab

PROJECT = conftest.gitlab_setting("project")
READ_ATTEMPTS = conftest.gitlab_setting("read_attempts")

HOME = conftest.GLAB_REMOTE_PROJECT
SERVER = conftest.GLAB_HOST

#: The path the fake's GitLab serves its web pages beneath.
SUB_PATH = "/xyzzy-gitlab"

#: The project an address under `SUB_PATH` would name if the sub-path were
#: read as part of the project's path. On a GitLab at the root of its server
#: it is a project whose first group is named like that sub-path.
DECOY = f"{SUB_PATH.lstrip('/')}/{HOME}"

#: `SUB_PATH` written in other capitals, as a person may type it.
SUB_PATH_IN_CAPITALS = SUB_PATH.upper()

#: A first segment that begins with the sub-path in other capitals and runs
#: on past it, so it is beneath no web page of that GitLab whatever its
#: capitals: a match that ignored the end of the segment would take it for
#: the sub-path.
RUN_ON = f"{SUB_PATH_IN_CAPITALS}-xyzzy"


def under_a_sub_path(tmp_path: Path) -> tuple[dict, Path]:
    """The fake `glab` serving its pages beneath `SUB_PATH`, holding the
    project a bare number names, the decoy and another project."""
    return conftest.fake_glab(tmp_path, root=SUB_PATH, projects=[DECOY, OTHER_PROJECT])


def at_the_root(tmp_path: Path) -> tuple[dict, Path]:
    """The fake `glab` at the root of its server, holding the project a bare
    number names and the project named like a sub-path."""
    return conftest.fake_glab(tmp_path, projects=[DECOY])


def under(project: str, iid: int, root: str = SUB_PATH) -> str:
    """The address the fake gives issue `iid` of `project` beneath `root`."""
    return conftest.glab_issue_address(iid, project, root=root)


def https_push(project: str, root: str = SUB_PATH) -> str:
    return f"https://{SERVER}{root}/{project}.git"


def ssh_push(project: str) -> str:
    return f"git@{SERVER}:{project}.git"


def a_pass(**question) -> dict:
    return {"commit": COMMIT, "tree": TREE, "runner_version": RUNNER, **question}


def the_status(ledger: Path) -> dict:
    (status,) = conftest.glab_ledger(ledger)["statuses"]
    return status


def links(ledger: Path) -> list[list]:
    """Each link the fake holds, as the two issues it joins, in either order."""
    return [sorted([one["source"], one["target"]]) for one in conftest.glab_ledger(ledger)["links"]]


def root_reads(ledger: Path, count: int) -> list[dict]:
    return requests_since(ledger, count, conftest.GLAB_USER_READ)


# ===========================================================================
# Every job that reads an address, under a sub-path
# ===========================================================================

@pytest.mark.parametrize("project", [HOME, OTHER_PROJECT],
                         ids=["where-a-bare-number-resolves", "in-another-project"])
def test_under_a_sub_path_a_fetch_by_address_reads_the_issue_the_address_names(
        project, tmp_path):
    """The decoy's issue of the same number records no brief, so an answer
    carrying the brief was read from the issue the address names."""
    environment, ledger = under_a_sub_path(tmp_path)
    decoy = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                                   block={PROJECT: project}))
    (filed,) = conftest.glab_issues(ledger, project)
    assert filed["iid"] == decoy
    assert address == under(project, decoy)

    fetched = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    key = str(decoy) if project == HOME else address
    assert json.loads(fetched.stdout) == {"key": key, "label": f"#{decoy}", "brief": A_BRIEF}


def test_under_a_sub_path_the_address_the_sync_returned_publishes_onto_and_moves_its_issue(
        tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    decoy = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path))
    number = conftest.glab_issues(ledger, HOME)[-1]["iid"]
    assert number == decoy
    decoy_before = conftest.glab_issue(ledger, decoy, DECOY)

    hand_back_to_gitlab(address, environment, tmp_path)

    issue = conftest.glab_issue(ledger, number)
    assert carries_the_story(issue["description"]), issue["description"]
    assert in_the_scope(issue) == [conftest.gitlab_scoped(A_SCOPE, column_of(LAST))]
    assert conftest.glab_issue(ledger, decoy, DECOY) == decoy_before

    # The control for the decoy being left as it was: its own address, under
    # the sub-path, does publish onto it, and the same comparison sees that.
    hand_back_to_gitlab(under(DECOY, decoy), environment, tmp_path, statuses=())
    assert conftest.glab_issue(ledger, decoy, DECOY) != decoy_before


def test_under_a_sub_path_a_blocker_named_by_its_address_is_recorded_on_the_issue_it_names(
        tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    decoy = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    blocker = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    assert blocker == decoy
    address = under(HOME, blocker)

    filed = on_gitlab(tracker.SYNC, an_entry(KEY, blockers=[address]), environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    new = conftest.glab_issues(ledger, HOME)[-1]
    assert links(ledger) == [sorted([[HOME, new["iid"]], [HOME, blocker]])]
    assert f"{gitlab_tracker.BLOCKED_BY} {address}" in new["description"].split("\n")


#: A pass's question, and how many times it reads where the web pages start:
#: once for an HTTPS push address, whose path carries the sub-path, and never
#: for an SSH one, which carries none, or where the question names the project.
#: Each case that reads it nowhere is controlled by the HTTPS one beside it,
#: where the same count sees the read.
PUSHES = [
    pytest.param({"remote_url": https_push(HOME)}, 1, id="https"),
    pytest.param({"remote_url": ssh_push(HOME)}, 0, id="ssh"),
    pytest.param({"repo": HOME, "remote_url": https_push(HOME)}, 0,
                 id="named-beside-an-https-remote"),
]


@pytest.mark.parametrize("question, reads", PUSHES)
def test_under_a_sub_path_a_pass_is_posted_in_the_project_its_push_address_names(
        question, reads, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)

    posted = on_gitlab(tracker.PASS, a_pass(**question), environment, tmp_path)

    assert posted.returncode == 0, posted.stderr
    assert (the_status(ledger)["project"], the_status(ledger)["sha"]) == (HOME, COMMIT)
    (request,) = conftest.glab_requests(ledger, conftest.GLAB_STATUS_CREATE)
    assert request["host"] == SERVER
    assert len(root_reads(ledger, 0)) == reads


def test_under_a_sub_path_a_pass_pushed_over_https_goes_past_the_configured_project(tmp_path):
    """Story-295 puts the push address ahead of the configured project, and
    story-296 reads an HTTPS one beneath the web root; together, a pass pushed
    to a sub-path GitLab lands in the pushed project, not in the configured
    one and not in a project whose path begins with the sub-path. The control
    is the same configuration with the question naming no push address,
    whose pass goes to the configured project."""
    environment, ledger = under_a_sub_path(tmp_path)

    posted = on_gitlab(tracker.PASS, a_pass(remote_url=https_push(HOME)), environment,
                       tmp_path, block={PROJECT: OTHER_PROJECT})

    assert posted.returncode == 0, posted.stderr
    assert the_status(ledger)["project"] == HOME

    control = tmp_path / "control"
    environment, ledger = under_a_sub_path(control)
    posted = on_gitlab(tracker.PASS, a_pass(), environment, control,
                       block={PROJECT: OTHER_PROJECT})
    assert posted.returncode == 0, posted.stderr
    assert the_status(ledger)["project"] == OTHER_PROJECT


# ===========================================================================
# Every job that reads an address, the sub-path written in other capitals
# ===========================================================================

@pytest.mark.parametrize("project", [HOME, OTHER_PROJECT],
                         ids=["where-a-bare-number-resolves", "in-another-project"])
def test_under_a_sub_path_a_fetch_by_an_address_in_other_capitals_reads_the_issue_it_names(
        project, tmp_path):
    """The decoy's issue of the same number records no brief, so an answer
    carrying the brief was read from the issue the address names."""
    assert SUB_PATH_IN_CAPITALS != SUB_PATH
    environment, ledger = under_a_sub_path(tmp_path)
    decoy = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                                   block={PROJECT: project}))
    (filed,) = conftest.glab_issues(ledger, project)
    assert filed["iid"] == decoy
    assert address == under(project, decoy)

    fetched = on_gitlab(tracker.QUERY, {"key": under(project, decoy, SUB_PATH_IN_CAPITALS)},
                        environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    key = str(decoy) if project == HOME else address
    assert json.loads(fetched.stdout) == {"key": key, "label": f"#{decoy}", "brief": A_BRIEF}


def test_under_a_sub_path_an_address_in_other_capitals_publishes_onto_and_moves_its_issue(
        tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    decoy = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    number = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    assert number == decoy
    decoy_before = conftest.glab_issue(ledger, decoy, DECOY)

    hand_back_to_gitlab(under(HOME, number, SUB_PATH_IN_CAPITALS), environment, tmp_path)

    issue = conftest.glab_issue(ledger, number)
    assert carries_the_story(issue["description"]), issue["description"]
    assert in_the_scope(issue) == [conftest.gitlab_scoped(A_SCOPE, column_of(LAST))]
    assert conftest.glab_issue(ledger, decoy, DECOY) == decoy_before

    # The control for the decoy being left as it was: its own address, under
    # the sub-path, does publish onto it, and the same comparison sees that.
    hand_back_to_gitlab(under(DECOY, decoy), environment, tmp_path, statuses=())
    assert conftest.glab_issue(ledger, decoy, DECOY) != decoy_before


def test_under_a_sub_path_a_blocker_named_by_an_address_in_other_capitals_is_recorded_on_its_issue(
        tmp_path):
    """The Blocked by line names the blocker as GitLab answers it, so a line
    naming the decoy's address would show the decoy was read."""
    environment, ledger = under_a_sub_path(tmp_path)
    decoy = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    blocker = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    assert blocker == decoy

    filed = on_gitlab(tracker.SYNC,
                      an_entry(KEY, blockers=[under(HOME, blocker, SUB_PATH_IN_CAPITALS)]),
                      environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    new = conftest.glab_issues(ledger, HOME)[-1]
    assert links(ledger) == [sorted([[HOME, new["iid"]], [HOME, blocker]])]
    assert f"{gitlab_tracker.BLOCKED_BY} {under(HOME, blocker)}" in \
        new["description"].split("\n")


def test_under_a_sub_path_a_pass_pushed_to_an_address_in_other_capitals_is_posted_in_its_project(
        tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)

    posted = on_gitlab(tracker.PASS, a_pass(remote_url=https_push(HOME, SUB_PATH_IN_CAPITALS)),
                       environment, tmp_path)

    assert posted.returncode == 0, posted.stderr
    assert (the_status(ledger)["project"], the_status(ledger)["sha"]) == (HOME, COMMIT)


# ===========================================================================
# At the root of its server
# ===========================================================================

def test_at_the_root_an_address_whose_first_group_is_named_like_a_sub_path_is_fetched_and_moved(
        tmp_path):
    """The project a bare number names holds an issue of the same number,
    recording no brief, which a reading stripping a sub-path that is not
    there would act on instead."""
    environment, ledger = at_the_root(tmp_path)
    here = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                                   block={PROJECT: DECOY}))
    (filed,) = conftest.glab_issues(ledger, DECOY)
    assert filed["iid"] == here
    assert address == under(DECOY, here, root="")
    here_before = conftest.glab_issue(ledger, here)

    fetched = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout) == {"key": address, "label": f"#{here}", "brief": A_BRIEF}
    hand_back_to_gitlab(address, environment, tmp_path)
    there = conftest.glab_issue(ledger, here, DECOY)
    assert carries_the_story(there["description"]), there["description"]
    assert in_the_scope(there) == [conftest.gitlab_scoped(A_SCOPE, column_of(LAST))]
    assert conftest.glab_issue(ledger, here) == here_before

    # The control for the issue here being left as it was: its own number
    # does publish onto it, and the same comparison sees that.
    hand_back_to_gitlab(str(here), environment, tmp_path, statuses=())
    assert conftest.glab_issue(ledger, here) != here_before


def test_at_the_root_a_blocker_whose_project_is_named_like_a_sub_path_is_recorded_on_it(
        tmp_path):
    environment, ledger = at_the_root(tmp_path)
    blocker = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT, project=DECOY)
    address = under(DECOY, blocker, root="")

    filed = on_gitlab(tracker.SYNC, an_entry(KEY, blockers=[address]), environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    new = conftest.glab_issues(ledger, HOME)[-1]
    assert links(ledger) == [sorted([[HOME, new["iid"]], [DECOY, blocker]])]
    assert f"{gitlab_tracker.BLOCKED_BY} {address}" in new["description"].split("\n")


def test_at_the_root_a_pass_pushed_to_a_project_named_like_a_sub_path_is_posted_in_it(
        tmp_path):
    environment, ledger = at_the_root(tmp_path)

    posted = on_gitlab(tracker.PASS, a_pass(remote_url=https_push(DECOY, root="")),
                       environment, tmp_path)

    assert posted.returncode == 0, posted.stderr
    assert (the_status(ledger)["project"], the_status(ledger)["sha"]) == (DECOY, COMMIT)


# ===========================================================================
# Failing before any write
# ===========================================================================

def a_fetch(ledger: Path, root: str) -> tuple[str, dict, str]:
    address = under(HOME, conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT), root)
    return tracker.QUERY, {"key": address}, address


def a_publish(ledger: Path, root: str) -> tuple[str, dict, str]:
    address = under(HOME, conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT), root)
    return tracker.ITEM, {"key": address, "story_id": STORY, "document": DOCUMENT}, address


def a_filing_waiting_on(ledger: Path, root: str) -> tuple[str, dict, str]:
    address = under(HOME, conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT), root)
    return tracker.SYNC, an_entry(KEY, blockers=[address]), address


def a_pass_pushed_to(ledger: Path, root: str) -> tuple[str, dict, str]:
    address = https_push(HOME, root)
    return tracker.PASS, a_pass(remote_url=address), address


#: Each job that reads an address, built on the fake's ledger for an address
#: beneath `root`: the job, its question and the address it reads.
ADDRESS_READING_JOBS = {"fetch": a_fetch, "publish": a_publish,
                        "filing": a_filing_waiting_on, "pass": a_pass_pushed_to}

#: The jobs among them that write when they are carried out.
WRITING = {"publish", "filing", "pass"}


def fails_before_writing(failed: conftest.TrackerRun, address: str, ledger: Path,
                         count: int) -> None:
    """The job failed naming `address`, with nothing written since `count`."""
    assert failed.returncode not in (0, None), failed
    assert address in failed.stderr, failed.stderr
    assert writes(requests_since(ledger, count)) == []


def is_carried_out(name: str, answered: conftest.TrackerRun, ledger: Path,
                   count: int) -> None:
    """The control for "nothing written": the job, its address read, is
    carried out, and one that writes is seen writing by the same record."""
    assert answered.returncode == 0, answered.stderr
    if name in WRITING:
        assert writes(requests_since(ledger, count))


@pytest.mark.parametrize("name", list(ADDRESS_READING_JOBS))
def test_under_a_sub_path_a_refused_root_read_fails_the_job_before_anything_is_written(
        name, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    job, question, address = ADDRESS_READING_JOBS[name](ledger, SUB_PATH)
    count = len(conftest.glab_requests(ledger))

    refused = on_gitlab(job, question, environment, tmp_path,
                        extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_USER_READ})

    fails_before_writing(refused, address, ledger, count)
    if name == "filing":
        # A filing that failed this way is one to be tried again, so its
        # entry stays pending.
        assert refused.returncode == tracker_jobs.TRANSIENT, refused
    attempts = int(conftest.gitlab_settings()[READ_ATTEMPTS])
    assert len(root_reads(ledger, count)) == attempts

    count = len(conftest.glab_requests(ledger))
    is_carried_out(name, on_gitlab(job, question, environment, tmp_path), ledger, count)


@pytest.mark.parametrize("name", list(ADDRESS_READING_JOBS))
def test_under_a_sub_path_an_address_outside_it_fails_the_job_naming_the_address(
        name, tmp_path):
    """The address names the project a bare number names by its path on the
    server, without the sub-path, so it is beneath no web page of that GitLab."""
    environment, ledger = under_a_sub_path(tmp_path)
    job, question, address = ADDRESS_READING_JOBS[name](ledger, "")
    count = len(conftest.glab_requests(ledger))

    outside = on_gitlab(job, question, environment, tmp_path)

    fails_before_writing(outside, address, ledger, count)

    # The control: the same job, given the address beneath the sub-path.
    job, question, _address = ADDRESS_READING_JOBS[name](ledger, SUB_PATH)
    count = len(conftest.glab_requests(ledger))
    is_carried_out(name, on_gitlab(job, question, environment, tmp_path), ledger, count)


@pytest.mark.parametrize("name", list(ADDRESS_READING_JOBS))
def test_under_a_sub_path_an_address_beneath_no_sub_path_in_any_capitals_fails_naming_it(
        name, tmp_path):
    """The address's first segment is `RUN_ON`: the sub-path in other
    capitals, run on past it, which names no web page of that GitLab."""
    environment, ledger = under_a_sub_path(tmp_path)
    job, question, address = ADDRESS_READING_JOBS[name](ledger, RUN_ON)
    count = len(conftest.glab_requests(ledger))

    outside = on_gitlab(job, question, environment, tmp_path)

    fails_before_writing(outside, address, ledger, count)

    # The control: the same job, given the address beneath the sub-path
    # written in the same capitals.
    job, question, _address = ADDRESS_READING_JOBS[name](ledger, SUB_PATH_IN_CAPITALS)
    count = len(conftest.glab_requests(ledger))
    is_carried_out(name, on_gitlab(job, question, environment, tmp_path), ledger, count)


#: The user information a push address can carry, each part the test's own.
USER = "xyzzy-user"
SECRET = "xyzzy-secret"

#: How a push address carries user information: a user name and a password,
#: and a token written as the user name alone.
CREDENTIALS = [pytest.param(f"{USER}:{SECRET}@", id="user-and-password"),
               pytest.param(f"{SECRET}@", id="token-as-user")]

#: How a pass reading its push address fails: the root it is read beneath,
#: and what the fake is told to refuse.
PUSH_FAILURES = [
    pytest.param(SUB_PATH, {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_USER_READ},
                 id="root-read-refused"),
    pytest.param("", {}, id="outside-the-sub-path"),
]


def https_push_carrying(credentials: str, root: str) -> str:
    """The HTTPS push address of the project a bare number names beneath
    `root`, carrying `credentials` as git stores them."""
    return f"https://{credentials}{SERVER}{root}/{HOME}.git"


def user_information_in(text: str) -> list[str]:
    return [part for part in (USER, SECRET) if part in text]


@pytest.mark.parametrize("root, refused", PUSH_FAILURES)
@pytest.mark.parametrize("credentials", CREDENTIALS)
def test_a_pass_whose_push_address_carries_user_information_fails_without_printing_it(
        credentials, root, refused, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    pushed = https_push_carrying(credentials, root)
    named = https_push(HOME, root)
    count = len(conftest.glab_requests(ledger))

    failed = on_gitlab(tracker.PASS, a_pass(remote_url=pushed), environment, tmp_path,
                       extra=refused)

    fails_before_writing(failed, named, ledger, count)
    assert user_information_in(failed.stderr) == []

    # The control for that absence: the failure names the address in what the
    # check reads, and the address the pass was handed carries the user
    # information the check looks for, so a failure naming the address as git
    # stores it is one the same check reports.
    assert user_information_in(pushed)
    assert user_information_in(failed.stderr.replace(named, pushed)) == \
        user_information_in(pushed)

    # The control for the address being read at all: the same pass, its
    # address beneath the sub-path and the root read answered, is posted in
    # the project the address names, and the record that held no write sees
    # this one.
    count = len(conftest.glab_requests(ledger))
    posted = on_gitlab(tracker.PASS, a_pass(remote_url=https_push_carrying(credentials,
                                                                          SUB_PATH)),
                       environment, tmp_path)
    assert posted.returncode == 0, posted.stderr
    assert writes(requests_since(ledger, count))
    assert (the_status(ledger)["project"], the_status(ledger)["sha"]) == (HOME, COMMIT)


# ===========================================================================
# Read sparingly
# ===========================================================================

def test_under_a_sub_path_the_root_is_read_once_in_a_job_and_again_in_the_next(tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    blockers = [under(HOME, conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT))
                for _ in range(2)]

    filed = on_gitlab(tracker.SYNC, an_entry(KEY, blockers=blockers), environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    assert len(links(ledger)) == len(blockers)
    assert len(root_reads(ledger, 0)) == 1

    count = len(conftest.glab_requests(ledger))
    fetched = on_gitlab(tracker.QUERY, {"key": blockers[0]}, environment, tmp_path)
    assert fetched.returncode == 0, fetched.stderr
    assert len(root_reads(ledger, count)) == 1


#: Each job that can be handed an issue reference, built from the reference.
REFERRING_JOBS = {
    "fetch": lambda reference: (tracker.QUERY, {"key": reference}),
    "publish": lambda reference: (tracker.ITEM, {"key": reference, "story_id": STORY,
                                                 "document": DOCUMENT}),
    "filing": lambda reference: (tracker.SYNC, an_entry(KEY, blockers=[reference])),
}

NUMBER_FORMS = {"number": lambda iid: str(iid), "hash-and-number": lambda iid: f"#{iid}"}


@pytest.mark.parametrize("form", list(NUMBER_FORMS))
@pytest.mark.parametrize("name", list(REFERRING_JOBS))
def test_under_a_sub_path_no_root_is_read_for_an_issue_named_by_its_number(
        name, form, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    count = len(conftest.glab_requests(ledger))

    by_number = on_gitlab(*REFERRING_JOBS[name](NUMBER_FORMS[form](iid)), environment,
                          tmp_path)

    assert by_number.returncode == 0, by_number.stderr
    assert root_reads(ledger, count) == []

    # The control: the same job naming the same issue by its address reads
    # the root once, and the same count sees it.
    count = len(conftest.glab_requests(ledger))
    by_address = on_gitlab(*REFERRING_JOBS[name](under(HOME, iid)), environment, tmp_path)
    assert by_address.returncode == 0, by_address.stderr
    assert len(root_reads(ledger, count)) == 1


# ===========================================================================
# An issue's address carrying user information
# ===========================================================================

def carrying(address: str, credentials: str) -> str:
    """`address` carrying `credentials` before its server, as a person may
    paste an address copied with them."""
    scheme, separator, rest = address.partition("://")
    return f"{scheme}{separator}{credentials}{rest}"


def on_the_server(address: str, server: str) -> str:
    """`address` with its server written as `server`."""
    return address.replace(f"://{SERVER}/", f"://{server}/", 1)


#: What each job that can be handed an issue's address did with the issue
#: `iid` of the project a bare number names, read from its answer and the
#: fake: the fetch answers its number, the publish writes the story onto it,
#: and the filing links the new issue to it as a blocker.
DONE_TO_THE_ISSUE = {
    "fetch": lambda answer, ledger, iid: json.loads(answer.stdout) == {"key": str(iid),
                                                                       "label": f"#{iid}"},
    "publish": lambda answer, ledger, iid: carries_the_story(
        conftest.glab_issue(ledger, iid)["description"]),
    "filing": lambda answer, ledger, iid: links(ledger) == [
        sorted([[HOME, conftest.glab_issues(ledger, HOME)[-1]["iid"]], [HOME, iid]])],
}

#: How the address writes its server: as the fake's addresses do, and in
#: other capitals, which reach glab as written.
SERVERS = {"as-the-fake-writes-it": SERVER, "in-other-capitals": SERVER.upper()}


@pytest.mark.parametrize("server", list(SERVERS))
@pytest.mark.parametrize("name", list(REFERRING_JOBS))
@pytest.mark.parametrize("credentials", CREDENTIALS)
def test_an_issue_address_carrying_user_information_names_its_issue_and_glab_gets_none_of_it(
        credentials, name, server, tmp_path):
    written = SERVERS[server]
    environment, ledger = under_a_sub_path(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    address = carrying(on_the_server(under(HOME, iid), written), credentials)
    count = len(conftest.glab_requests(ledger))

    answered = on_gitlab(*REFERRING_JOBS[name](address), environment, tmp_path)

    assert answered.returncode == 0, answered.stderr
    assert DONE_TO_THE_ISSUE[name](answered, ledger, iid), answered
    asked = requests_since(ledger, count)
    assert [word for one in asked for word in one["argv"] if user_information_in(word)] == []
    assert {one["host"] for one in asked if one["host"]} == {written}

    # The control for that absence: the scan read the words the server was
    # handed to glab in, and that server written with the user information
    # before it, as the address carried it, holds what the scan looks for, so
    # a server handed over that way is one the same scan reports.
    handed = [word for one in asked for word in one["argv"] if word == written]
    assert handed
    assert user_information_in(f"{credentials}{handed[0]}")


def test_addresses_with_and_without_user_information_share_one_read_of_the_root(tmp_path):
    """Two blockers on the same server, one named by an address carrying a
    user name and password: where the web pages start is read once."""
    environment, ledger = under_a_sub_path(tmp_path)
    first, second = (conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
                     for _ in range(2))
    blockers = [carrying(under(HOME, first), f"{USER}:{SECRET}@"), under(HOME, second)]

    filed = on_gitlab(tracker.SYNC, an_entry(KEY, blockers=blockers), environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    assert len(links(ledger)) == len(blockers)
    assert len(root_reads(ledger, 0)) == 1
