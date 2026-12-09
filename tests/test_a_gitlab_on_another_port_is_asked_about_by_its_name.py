"""A GitLab on another port is asked about by its server's name alone.

A self-managed GitLab can serve its pages and API on a port other than its
scheme's default, so its addresses write that port after the server, such as
https://gitlab.example.com:8443/group/project/-/issues/7. glab refuses to be
told a server carrying a port: `glab api --hostname` takes a name alone, and
the port reaches glab through its own API-host setting for that name. So the
GitLab adapter tells glab every server it reads from an address by its name
alone, whichever address it reads, and reads where that GitLab's web pages
start on the server a pass is posted on or looked for on. Each case drives the
adapter in this process against the suite's fake `glab` (conftest's), which
refuses a `--hostname` carrying a colon or a slash as `glab api` does, so a
job handing glab a server with its port fails, and reads what happened from
the fake's own record. The fake serves its pages beneath the sub-path its
sibling module uses (test_a_gitlab_address_under_a_sub_path_names_its_issue),
so every address read below is read beneath a web root.

  * **An issue's address writing a port.** The fetch, the item job's publish
    and the recording of a blocker each act on the issue such an address
    names, and glab is told its server alone, in the capitals the address
    writes it in, after any user information it carries. An issue address and
    a push address on one server reach glab as the same server, and addresses
    with and without the port share one read of where the pages start.
  * **A push address writing a port.** A pass is posted in the project its
    HTTPS push address names, and a lookup finds the pass there, glab told
    the server alone each time.
  * **The root read on the pass's server.** Where the question or the
    configuration names a host, where the pages start is read on that host,
    the question's first, and not on the server the push address names.
  * **A host named as written.** A host the question or the configuration
    names carrying a port is handed to glab as written, and the job fails in
    glab's own words.
  * **Text after the colon that is no port.** An issue address writing
    anything but a port after its server names no issue, and glab is asked
    nothing about it.
  * **The failure's port clause.** Where the pages' start cannot be read on
    the address's own server and the address writes a port, glab having been
    asked about the server by its name alone, the failure says more than the
    same failure for the address without the port: the server and its port,
    as glab's API-host setting takes them. Where it is read on another
    host the question or the configuration names, the failure says nothing
    the same failure without the port does not. The clause carries none of the
    user information the address held.
  * **The README sections the adapter's texts name.** The harness's README
    carries a heading for each section the adapter declares that its texts
    send a person to, and each of those texts names its section by that
    declaration: the host setting's description and the port clause name the
    GitLab setup section, and the adapter's summary names the section on
    closing a merged story's brief.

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
from test_a_fetched_key_names_its_issue_when_handed_back import A_PERSONS_TEXT
from test_a_gitlab_address_under_a_sub_path_names_its_issue import (
    CREDENTIALS,
    DONE_TO_THE_ISSUE,
    HOME,
    REFERRING_JOBS,
    SECRET,
    SERVER,
    USER,
    carrying,
    https_push,
    links,
    on_the_server,
    root_reads,
    under,
    under_a_sub_path,
    user_information_in,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    A_HOST,
    ANOTHER_HOST,
    COMMIT,
    HOST,
    KEY,
    POSTER,
    RUNNER,
    TREE,
    TRUSTING,
    a_lookup,
    a_pass,
    an_entry,
    posted_in,
    posted_on,
    read_on,
    requests_since,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import run as on_gitlab

#: The port this module's GitLab serves on, the suite's port for a form that
#: writes one: no scheme's default.
PORT = conftest.A_PORT

#: What the fake is told to refuse so where the pages start cannot be read.
ROOT_REFUSED = {conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_USER_READ}


def ported(address: str, server: str = SERVER, credentials: str = "") -> str:
    """`address`, one the fake gives on its own server, with that server
    written as `server` followed by `PORT`, and `credentials` before it."""
    written = on_the_server(address, f"{server}:{PORT}")
    assert written != address, address
    return carrying(written, credentials)


def hosts_asked(requests: list[dict]) -> set[str]:
    """Every server the fake was told by `--hostname` in `requests`."""
    return {one["host"] for one in requests if one["host"]}


def a_pass_pushed_to(address: str, **question) -> tuple[str, dict]:
    return tracker.PASS, a_pass(remote_url=address, **question)


def a_lookup_pushed_to(address: str, **question) -> tuple[str, dict]:
    return tracker.LOOKUP, a_lookup(remote_url=address, **question)


#: Each job that takes its project from a push address, built from the
#: address and anything else its question carries.
PUSHING_JOBS = {"pass": a_pass_pushed_to, "lookup": a_lookup_pushed_to}

#: What each of them did in the project a bare number names, read from its
#: answer and the fake: the pass posted its status there, and the lookup found
#: the pass `POSTER` posted there (`with_a_pass_to_find`).
DONE_IN_THE_PROJECT = {
    "pass": lambda answer, ledger: posted_in(ledger)[-1] == HOME,
    "lookup": lambda answer, ledger: json.loads(answer.stdout)["creator"] == POSTER,
}

#: Every job that reads an address: those handed an issue's address, and
#: those handed a push address.
ADDRESS_JOBS = [*REFERRING_JOBS, *PUSHING_JOBS]


def with_a_pass_to_find(ledger: Path) -> None:
    """A pass `POSTER` posted on this module's commit in the project a bare
    number names, which a lookup trusting `POSTER` finds."""
    conftest.seed_glab_status(ledger, COMMIT, name=tracker_jobs.PASS_CONTEXT, author=POSTER,
                              description=tracker_jobs.pass_text(TREE, RUNNER), project=HOME)


def an_address_read_by(name: str, ledger: Path) -> str:
    """The address job `name` is handed, on the fake's own server and writing
    no port: an issue's address in the project a bare number names, for a
    job handed one, and that project's HTTPS push address otherwise."""
    if name in REFERRING_JOBS:
        return under(HOME, conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT))
    return https_push(HOME)


def reading(name: str, address: str, **question) -> tuple[str, dict]:
    """Job `name` and its question, handed `address`."""
    if name in REFERRING_JOBS:
        assert not question, question
        return REFERRING_JOBS[name](address)
    return PUSHING_JOBS[name](address, **question)


def put_back(failed: conftest.TrackerRun, address: str, plain: str) -> str:
    """What `failed`, a job handed `address`, printed on stderr, with `plain`,
    the same address without its port, in place of the address it names: so
    whatever it says beyond what the same job handed `plain` says is what the
    port changed."""
    assert failed.returncode not in (0, None), failed
    assert address in failed.stderr, failed.stderr
    return failed.stderr.replace(address, plain)


# ===========================================================================
# An issue's address writing a port
# ===========================================================================

#: How an issue's address writes its server before the port: as the fake's
#: addresses do, in other capitals, and after user information. The server
#: is the one glab is told in each, in the capitals the address writes it in.
WRITTEN = [
    pytest.param(SERVER, "", id="as-the-fake-writes-it"),
    pytest.param(SERVER.upper(), "", id="in-other-capitals"),
    pytest.param(SERVER, f"{USER}:{SECRET}@", id="after-user-information"),
]


@pytest.mark.parametrize("server, credentials", WRITTEN)
@pytest.mark.parametrize("name", list(REFERRING_JOBS))
def test_an_issue_address_writing_a_port_names_its_issue_and_glab_is_told_its_server_alone(
        name, server, credentials, tmp_path):
    """glab refuses a server carrying a port, so a job handing it the
    address's server with the port fails; a host named with a port is seen
    failing that way below
    (`test_a_named_host_carrying_a_port_is_handed_to_glab_as_written_and_refused`)."""
    environment, ledger = under_a_sub_path(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    address = ported(under(HOME, iid), server, credentials)
    count = len(conftest.glab_requests(ledger))

    answered = on_gitlab(*REFERRING_JOBS[name](address), environment, tmp_path)

    assert answered.returncode == 0, answered.stderr
    assert DONE_TO_THE_ISSUE[name](answered, ledger, iid), answered
    assert hosts_asked(requests_since(ledger, count)) == {server}
    assert [one["host"] for one in root_reads(ledger, count)] == [server]


def test_an_issue_address_and_a_push_address_writing_a_port_reach_glab_as_one_server(tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)

    fetched = on_gitlab(tracker.QUERY, {"key": ported(under(HOME, iid))}, environment, tmp_path)
    posted = on_gitlab(*a_pass_pushed_to(ported(https_push(HOME))), environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    assert posted.returncode == 0, posted.stderr
    (read,) = conftest.glab_requests(ledger, conftest.GLAB_ISSUE_READ)
    assert [read["host"]] == posted_on(ledger) == [SERVER]
    assert [one["host"] for one in root_reads(ledger, 0)] == [SERVER, SERVER]


def test_blockers_with_and_without_a_port_on_one_server_share_one_read_of_the_root(tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    first, second = (conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
                     for _ in range(2))
    blockers = [ported(under(HOME, first)), under(HOME, second)]

    filed = on_gitlab(tracker.SYNC, an_entry(KEY, blockers=blockers), environment, tmp_path)

    assert filed.returncode == 0, filed.stderr
    assert len(links(ledger)) == len(blockers)
    assert [one["host"] for one in root_reads(ledger, 0)] == [SERVER]


# ===========================================================================
# A push address writing a port
# ===========================================================================

@pytest.mark.parametrize("name", list(PUSHING_JOBS))
def test_a_push_address_writing_a_port_names_its_project_and_glab_is_told_its_server_alone(
        name, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    with_a_pass_to_find(ledger)

    answered = on_gitlab(*PUSHING_JOBS[name](ported(https_push(HOME))), environment, tmp_path,
                         block=TRUSTING)

    assert answered.returncode == 0, answered.stderr
    assert DONE_IN_THE_PROJECT[name](answered, ledger), answered
    assert hosts_asked(conftest.glab_requests(ledger)) == {SERVER}
    assert [one["host"] for one in root_reads(ledger, 0)] == [SERVER]


# ===========================================================================
# The root read on the pass's server
# ===========================================================================

#: Where a pass or a lookup is told its server beside its push address: in
#: the question, as `l5-tracker --host` hands it; in the configuration; and in
#: both, the question's first. `A_HOST` is the server it is posted on or
#: looked for on in each.
NAMED_HOSTS = [
    pytest.param({"host": A_HOST}, {}, id="named-in-the-question"),
    pytest.param({}, {HOST: A_HOST}, id="configured"),
    pytest.param({"host": A_HOST}, {HOST: ANOTHER_HOST},
                 id="the-question-before-the-configuration"),
]


@pytest.mark.parametrize("question, block", NAMED_HOSTS)
@pytest.mark.parametrize("name", list(PUSHING_JOBS))
def test_where_a_host_is_named_the_root_is_read_on_it_and_not_on_the_push_addresses_server(
        name, question, block, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    with_a_pass_to_find(ledger)
    pushed = ported(https_push(HOME))

    answered = on_gitlab(*PUSHING_JOBS[name](pushed, **question), environment, tmp_path,
                         block={**TRUSTING, **block})

    assert answered.returncode == 0, answered.stderr
    assert DONE_IN_THE_PROJECT[name](answered, ledger), answered
    assert [one["host"] for one in root_reads(ledger, 0)] == [A_HOST]
    assert hosts_asked(conftest.glab_requests(ledger)) == {A_HOST}
    assert (posted_on(ledger) if name == "pass" else read_on(ledger)) == [A_HOST]

    # The control for the push address's server being asked nothing: the same
    # job, no host named, reads the root on that server, and the same record
    # sees it.
    count = len(conftest.glab_requests(ledger))
    unnamed = on_gitlab(*PUSHING_JOBS[name](pushed), environment, tmp_path, block=TRUSTING)
    assert unnamed.returncode == 0, unnamed.stderr
    assert [one["host"] for one in root_reads(ledger, count)] == [SERVER]


# ===========================================================================
# A host named as written
# ===========================================================================

@pytest.mark.parametrize("question, block", [
    pytest.param({"host": f"{SERVER}:{PORT}"}, {}, id="named-in-the-question"),
    pytest.param({}, {HOST: f"{SERVER}:{PORT}"}, id="configured"),
])
def test_a_named_host_carrying_a_port_is_handed_to_glab_as_written_and_refused(
        question, block, tmp_path):
    """Only a server read from an address loses its port. This is also the
    case showing that a server handed to glab with its port fails the job,
    which is what lets the cases above, where every job is carried out, show
    that none was handed one."""
    environment, ledger = conftest.fake_glab(tmp_path)

    refused = on_gitlab(tracker.PASS, a_pass(repo=HOME, **question), environment, tmp_path,
                        block=block)

    assert refused.returncode not in (0, None), refused
    assert conftest.GLAB_REFUSES_HOSTNAME in refused.stderr, refused.stderr
    assert posted_on(ledger) == [f"{SERVER}:{PORT}"]
    assert conftest.glab_ledger(ledger)["statuses"] == []

    # The control for no status being held: the same pass, naming the server
    # alone in the same place, is carried out, and the same record then holds
    # the status it posted.
    posted = on_gitlab(tracker.PASS, a_pass(repo=HOME, **{name: SERVER for name in question}),
                       environment, tmp_path, block={name: SERVER for name in block})
    assert posted.returncode == 0, posted.stderr
    assert posted_in(ledger) == [HOME]


# ===========================================================================
# Text after the colon that is no port
# ===========================================================================

#: What an address can write after its server's colon that git reads as no
#: port: letters, and a number above the highest port.
NOT_PORTS = [
    pytest.param("xyzzy", id="letters"),
    pytest.param(str(tracker_jobs._HIGHEST_PORT + 1), id="above-the-highest-port"),
]


@pytest.mark.parametrize("written", NOT_PORTS)
@pytest.mark.parametrize("name", ["fetch", "publish"])
def test_an_issue_address_writing_no_port_after_its_colon_names_no_issue(
        name, written, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    iid = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    address = on_the_server(under(HOME, iid), f"{SERVER}:{written}")
    count = len(conftest.glab_requests(ledger))

    failed = on_gitlab(*REFERRING_JOBS[name](address), environment, tmp_path)

    assert failed.returncode not in (0, None), failed
    assert address in failed.stderr, failed.stderr
    assert gitlab_tracker.REFERENCE_FORMS in failed.stderr, failed.stderr
    assert requests_since(ledger, count) == []

    # The control for glab being asked nothing: the same address writing a
    # port there names its issue, and the same record sees glab asked.
    answered = on_gitlab(*REFERRING_JOBS[name](ported(under(HOME, iid))), environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert requests_since(ledger, count)


# ===========================================================================
# The failure's port clause
# ===========================================================================

@pytest.mark.parametrize("name", ADDRESS_JOBS)
def test_a_root_unread_on_an_addresses_own_server_is_said_to_have_been_asked_without_its_port(
        name, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    plain = an_address_read_by(name, ledger)
    address = ported(plain)
    count = len(conftest.glab_requests(ledger))

    failed = on_gitlab(*reading(name, address), environment, tmp_path, block=TRUSTING,
                       extra=ROOT_REFUSED)

    assert hosts_asked(root_reads(ledger, count)) == {SERVER}
    without = on_gitlab(*reading(name, plain), environment, tmp_path, block=TRUSTING,
                        extra=ROOT_REFUSED)
    assert without.returncode not in (0, None), without
    told = put_back(failed, address, plain)
    assert told != without.stderr, told
    assert f"{SERVER}:{PORT}" in told, told


#: A pass or lookup naming the push address's own server as its host: in the
#: question, and configured in other capitals. The server is the one the
#: root is read on, as named.
OWN_SERVER_NAMED = [
    pytest.param({"host": SERVER}, {}, SERVER, id="named-in-the-question"),
    pytest.param({}, {HOST: SERVER.upper()}, SERVER.upper(), id="configured-in-other-capitals"),
]


@pytest.mark.parametrize("question, block, named", OWN_SERVER_NAMED)
@pytest.mark.parametrize("name", list(PUSHING_JOBS))
def test_a_root_unread_on_the_push_addresses_own_server_named_as_the_host_is_said_to_lack_the_port(
        name, question, block, named, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    plain = https_push(HOME)
    address = ported(plain)
    settings = {**TRUSTING, **block}

    failed = on_gitlab(*reading(name, address, **question), environment, tmp_path,
                       block=settings, extra=ROOT_REFUSED)
    without = on_gitlab(*reading(name, plain, **question), environment, tmp_path,
                        block=settings, extra=ROOT_REFUSED)

    assert hosts_asked(root_reads(ledger, 0)) == {named}
    assert without.returncode not in (0, None), without
    told = put_back(failed, address, plain)
    assert told != without.stderr, told
    assert f"{named}:{PORT}" in told, told


@pytest.mark.parametrize("question, block", NAMED_HOSTS)
@pytest.mark.parametrize("name", list(PUSHING_JOBS))
def test_a_root_unread_on_another_named_host_is_said_to_fail_with_nothing_about_the_port(
        name, question, block, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    plain = https_push(HOME)
    address = ported(plain)
    settings = {**TRUSTING, **block}

    failed = on_gitlab(*reading(name, address, **question), environment, tmp_path,
                       block=settings, extra=ROOT_REFUSED)
    without = on_gitlab(*reading(name, plain, **question), environment, tmp_path,
                        block=settings, extra=ROOT_REFUSED)

    assert hosts_asked(root_reads(ledger, 0)) == {A_HOST}
    assert without.returncode not in (0, None), without
    assert put_back(failed, address, plain) == without.stderr

    # The control for the failure adding nothing: the same job naming no
    # host reads the root on the push address's own server, and the same
    # comparison finds what the port adds there.
    failed = on_gitlab(*reading(name, address), environment, tmp_path, block=TRUSTING,
                       extra=ROOT_REFUSED)
    without = on_gitlab(*reading(name, plain), environment, tmp_path, block=TRUSTING,
                        extra=ROOT_REFUSED)
    assert put_back(failed, address, plain) != without.stderr


@pytest.mark.parametrize("credentials", CREDENTIALS)
@pytest.mark.parametrize("name", ADDRESS_JOBS)
def test_a_failure_saying_the_port_was_left_out_carries_no_user_information(
        name, credentials, tmp_path):
    environment, ledger = under_a_sub_path(tmp_path)
    plain = an_address_read_by(name, ledger)
    address = ported(plain)
    handed = carrying(address, credentials)

    failed = on_gitlab(*reading(name, handed), environment, tmp_path, block=TRUSTING,
                       extra=ROOT_REFUSED)

    told = put_back(failed, address, plain)
    assert f"{SERVER}:{PORT}" in told, told
    assert user_information_in(failed.stderr) == []

    # The control for that absence: the address the job was handed carries
    # the user information the check looks for, so a failure naming the
    # address as it was handed is one the same check reports.
    assert user_information_in(handed)
    assert user_information_in(failed.stderr.replace(address, handed)) == \
        user_information_in(handed)


# ===========================================================================
# The README sections the adapter's texts name
# ===========================================================================

#: The harness's own README, whose sections the adapter's texts send a person
#: to. It is the subject here, so it is read as shipped.
README = conftest.HARNESS_ROOT / "README.md"


def readme_heading(heading: str) -> str:
    """`heading`, a section's heading the adapter declares, once the README
    is seen to carry a heading line whose text is exactly it, outside any
    fenced block, as the shared reading of a document finds one. It is read
    from the adapter rather than typed here, so a heading renamed in step
    with the code is the one looked for; a README carrying none fails here,
    naming the heading and listing those it carries."""
    carried = [section.heading[section.level:].strip()
               for section in conftest.document_sections(README.read_text(encoding="utf-8"))]
    assert heading in carried, (
        f"README.md carries no heading {heading!r}, a section the GitLab adapter's "
        f"texts name; its headings are {carried}")
    return heading


def test_each_readme_section_the_adapters_texts_name_is_a_heading_there_named_by_its_declaration(
        tmp_path):
    setup = readme_heading(gitlab_tracker.SETUP_SECTION_HEADING)
    close = readme_heading(gitlab_tracker.CLOSE_SECTION_HEADING)

    (host,) = [one for one in gitlab_tracker.SETTINGS if one.name == HOST]
    assert setup in host.description, host.description
    assert close in gitlab_tracker.SUMMARY, gitlab_tracker.SUMMARY

    # The clause a failed read of the root ends with, on the push address's
    # own server where the address writes a port: what it adds to the same
    # failure for the address without the port names the setup section.
    environment, ledger = under_a_sub_path(tmp_path)
    plain = an_address_read_by("pass", ledger)
    address = ported(plain)
    failed = on_gitlab(*reading("pass", address), environment, tmp_path, block=TRUSTING,
                       extra=ROOT_REFUSED)
    without = on_gitlab(*reading("pass", plain), environment, tmp_path, block=TRUSTING,
                        extra=ROOT_REFUSED)
    assert without.returncode not in (0, None), without
    told = put_back(failed, address, plain)
    assert told.count(setup) > without.stderr.count(setup), told
