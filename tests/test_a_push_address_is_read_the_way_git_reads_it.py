"""A push address is read the way git reads it.

Both tracker adapters post a pass, and look for one, where the push a
completed run made landed, and both work that out from the push address
through one shared reading in `orchestration/tracker_jobs.py`. This module
holds that reading in this process across the syntaxes git's documentation
lists for a remote, where a run through an adapter for each would only repeat
it; each adapter's own module drives the forms through its pass and lookup
jobs. The forms themselves have one home, `tests/conftest.py`, so this module
and the adapters' read the same ones, and what each should read as is worked
out here by hand.

  * **Where git would reach a server**, the reading answers the host the
    address names and the repository path git would ask that server for,
    with no slash at its start or end and no final .git: the scp-like form,
    with or without a user and with or without a slash after the colon; the
    `ssh://` form, its two other spellings and capitals, with a port or an
    empty one; a path ending in a slash; a host in brackets, read whole and
    answered in them; and a URL git reaches by HTTP, its own protocol or FTP,
    with any user information and port dropped. A scheme git hands to a
    helper program by its name, such as `persistent-https`, is read as the
    URL it is, and a one-letter host with no slash after its colon is a
    server, as git on macOS and Linux reads it.
  * **Where git would reach none** — a path on this machine, absolute or
    relative or with a slash before its first colon; a drive path, a letter
    and a colon and then a slash or a backslash, in either case; a `file://`
    address whatever host it names and however its scheme is capitalised;
    and an address handing the push to a helper program, git's own
    `https::` included — it answers no host and no path, which both adapters
    refuse.
  * **Who is asked which server the address reaches.** An address git
    reaches over SSH has ssh asked once, about the host as git hands it,
    which is without its brackets and without a port written inside them,
    and the server is what ssh answers; an address git reaches any other way
    asks ssh nothing and is answered by its host as written, brackets and
    all; and one with which git would reach no server asks ssh nothing and
    answers no server.
  * **A port written inside brackets** (`git@[host:port]:path`). Where ssh
    gives no answer, in each way the fake `ssh` can, the server used is the
    host without that port and those brackets, the one the same push
    written `ssh://git@host:port/path` is used on; and where that host is a
    port-443 server an adapter declares, read from each adapter's own
    declaration, it is the main server the declaration names, which the
    failure's clause names without carrying the address.

Every absence here sits beside its control: "ssh was asked nothing" sits
beside an address git reaches over SSH, read afterwards by the same reading
against the same fake `ssh`, which asks it.
"""
from __future__ import annotations

import pytest

import conftest
import github_tracker
import gitlab_tracker
import tracker_jobs

#: What this module supplies: a host, a repository path nested as GitLab's
#: can be, a user and a credential an address can carry, and a port.
HOST = "xyzzy-git.invalid"
PATH = "xyzzy-group/xyzzy-subgroup/xyzzy-project"
USER = "xyzzy-user"
TOKEN = "xyzzy-token"
WEB_PORT = "8443"
UNBRACKETED = conftest.BRACKETED_HOST
BRACKETED = f"[{UNBRACKETED}]"
BACKSLASHED = PATH.replace("/", "\\")

#: An address git reaches over SSH, read after an absence of ssh starts is
#: asserted, as that absence's control.
OVER_SSH = f"git@{HOST}:{PATH}.git"

#: Every form git reaches a server with: the address, the host and the
#: repository path git asks it for, and the host git hands ssh where it
#: reaches the server over SSH, or None; each worked out by hand.
REACHING_A_SERVER = {
    **{f"over-ssh-{form}": (address, HOST, PATH, HOST)
       for form, address in conftest.push_addresses_reaching(HOST, PATH).items()},
    **{f"in-brackets-{form}": (address, BRACKETED, PATH, UNBRACKETED)
       for form, address in conftest.push_addresses_in_brackets(UNBRACKETED, PATH).items()},
    "scp-like-without-a-user": (f"{HOST}:{PATH}.git", HOST, PATH, HOST),
    "scp-like-in-brackets-without-a-user": (f"{BRACKETED}:{PATH}.git", BRACKETED, PATH,
                                            UNBRACKETED),
    "scp-like-without-a-final-dot-git": (f"git@{HOST}:{PATH}", HOST, PATH, HOST),
    "scp-like-with-a-slash-at-both-ends": (f"git@{HOST}:/{PATH}/", HOST, PATH, HOST),
    "ssh-url-in-capitals": (f"SSH://git@{HOST}/{PATH}.git", HOST, PATH, HOST),
    "git-plus-ssh-url": (f"git+ssh://git@{HOST}/{PATH}.git", HOST, PATH, HOST),
    "ssh-plus-git-url": (f"ssh+git://git@{HOST}/{PATH}.git", HOST, PATH, HOST),
    "ssh-url-in-brackets-with-an-empty-port": (f"ssh://git@{BRACKETED}:/{PATH}.git",
                                               BRACKETED, PATH, UNBRACKETED),
    "a-one-letter-host-with-no-slash-after-its-colon": (f"g:{PATH}.git", "g", PATH, "g"),
    "https": (f"https://{HOST}/{PATH}.git", HOST, PATH, None),
    "https-with-a-user-and-a-credential": (f"https://{USER}:{TOKEN}@{HOST}/{PATH}.git",
                                           HOST, PATH, None),
    "https-with-a-port": (f"https://{HOST}:{WEB_PORT}/{PATH}.git", HOST, PATH, None),
    "https-ending-in-a-slash": (f"https://{HOST}/{PATH}/", HOST, PATH, None),
    "https-in-brackets": (f"https://{BRACKETED}/{PATH}.git", BRACKETED, PATH, None),
    "http": (f"http://{HOST}/{PATH}.git", HOST, PATH, None),
    "git-protocol": (f"git://{HOST}/{PATH}.git", HOST, PATH, None),
    "ftps": (f"ftps://{HOST}/{PATH}.git", HOST, PATH, None),
    "a-scheme-git-hands-a-helper-by-its-name": (f"persistent-https://{HOST}/{PATH}.git",
                                                HOST, PATH, None),
}

#: Every form with which git would reach no server.
REACHING_NO_SERVER = {
    **conftest.push_addresses_naming_no_server(PATH),
    "an-absolute-path": f"/srv/git/{PATH}.git",
    "a-relative-path": f"../{PATH}",
    "a-path-with-a-slash-before-its-first-colon": f"./xyzzy:{PATH}.git",
    "a-name-with-no-colon": "xyzzy-project",
    "a-file-url-naming-no-host": f"file:///srv/git/{PATH}.git",
    "a-file-url-in-mixed-capitals": f"File://localhost/{PATH}.git",
    "a-drive-path-in-small-letters": f"c:/{PATH}.git",
    "a-drive-path-of-backslashes-alone": f"D:\\srv\\{BACKSLASHED}.git",
    "gits-own-https-helper": f"https::https://{HOST}/{PATH}.git",
    "a-helper-handed-a-url": f"gcrypt::rsync://{HOST}/{PATH}",
    "nothing": "",
}


#: Each adapter's declaration of its provider's servers for SSH over port 443,
#: read from the adapter itself.
PORT_443_DECLARATIONS = {
    "github": github_tracker.SSH_PORT_443_SERVERS,
    "gitlab": gitlab_tracker.SSH_PORT_443_SERVERS,
}


def server_read(address: str, tmp_path, *, extra: dict | None = None,
                port_443: dict[str, str] | None = None) -> tuple[tracker_jobs.Server, list]:
    """The server the shared reading answers for `address`, asked inside a
    job whose environment names the suite's fake `ssh` under `tmp_path`, with
    `extra` set over it, and the host each start of that fake has asked about
    so far. `port_443` is the declaration of servers for SSH over port 443
    the reading is handed; where None, none is declared, so what is answered
    is what was read."""
    environment, _ = conftest.fake_ssh(tmp_path)
    environment.update(extra or {})
    job = tracker_jobs.Job({}, 60.0, str(tmp_path), environment)
    server = tracker_jobs.server_of_url(job, address, port_443 or {})
    return server, conftest.ssh_hosts_asked(environment)


def port_inside_brackets(host: str, port: str, path: str) -> str:
    """An scp-like push address writing `host` and `port` inside brackets,
    asking for the repository `path`."""
    return f"git@[{host}:{port}]:{path}.git"


@pytest.mark.parametrize("name", sorted(REACHING_A_SERVER))
def test_an_address_git_reaches_a_server_with_names_its_host_and_the_path_git_asks_for(name):
    address, host, path, _ = REACHING_A_SERVER[name]

    assert tracker_jobs.repository_of_url(address) == (host, path), address


@pytest.mark.parametrize("name", sorted(REACHING_NO_SERVER))
def test_an_address_git_reaches_no_server_with_names_no_host_and_no_path(name):
    address = REACHING_NO_SERVER[name]

    assert tracker_jobs.repository_of_url(address) == ("", ""), address


@pytest.mark.parametrize("name", sorted(REACHING_A_SERVER))
def test_ssh_is_asked_once_about_the_host_git_hands_it_and_only_where_git_reaches_over_ssh(
        name, tmp_path):
    """Over SSH, ssh is asked about the host as git hands it, and the fake
    answers a host as itself, as ssh does for one no setting names, so the
    server is that host. Any other way, ssh is asked nothing and the server
    is the host as the address writes it; the control for that absence is
    an address git reaches over SSH, read afterwards, which asks it."""
    address, host, _, handed = REACHING_A_SERVER[name]

    server, asked = server_read(address, tmp_path)

    if handed is not None:
        assert asked == [handed], address
        assert server == tracker_jobs.Server(handed), address
        return
    assert asked == [], address
    assert server == tracker_jobs.Server(host), address
    _, asked = server_read(OVER_SSH, tmp_path)
    assert asked == [HOST]


@pytest.mark.parametrize("name", sorted(REACHING_NO_SERVER))
def test_an_address_git_reaches_no_server_with_asks_ssh_nothing_and_answers_no_server(
        name, tmp_path):
    """The control for the absence of an ssh start is an address git reaches
    over SSH, read afterwards, which asks it."""
    address = REACHING_NO_SERVER[name]

    server, asked = server_read(address, tmp_path)

    assert asked == [], address
    assert server == tracker_jobs.Server(""), address
    _, asked = server_read(OVER_SSH, tmp_path)
    assert asked == [HOST]


def test_a_port_written_inside_brackets_is_handed_to_ssh_apart_from_the_host(tmp_path):
    """git hands ssh the host without its brackets and without the port
    written inside them, so ssh is asked once about the host alone, and the
    repository path is the one git asks that server for."""
    address = port_inside_brackets(HOST, conftest.A_PORT, PATH)

    _, path = tracker_jobs.repository_of_url(address)
    server, asked = server_read(address, tmp_path)

    assert path == PATH, address
    assert asked == [HOST], address
    assert server == tracker_jobs.Server(HOST), address


@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_where_ssh_gives_no_answer_a_port_inside_brackets_is_left_out_of_the_server_used(
        how, tmp_path):
    """The same push written as an `ssh://` URL, its port outside the host,
    is used on the host alone; written with the port inside brackets it is
    used on that same host, rather than on the bracketed text, which no gh or
    glab login names. Each read carries why ssh gave no answer, which is what
    shows ssh gave none: the fake answers a host as itself, so a read ssh
    answered would name the host whatever the reading did with the port."""
    silenced, _ = conftest.ssh_giving_no_answer(how, tmp_path)
    bracketed = port_inside_brackets(HOST, conftest.A_PORT, PATH)
    as_a_url = conftest.push_addresses_reaching(HOST, PATH)["ssh-url-with-a-port"]

    from_brackets, _ = server_read(bracketed, tmp_path, extra=silenced)
    from_the_url, _ = server_read(as_a_url, tmp_path, extra=silenced)

    assert from_brackets.unanswered, bracketed
    assert from_the_url.unanswered, as_a_url
    assert from_brackets.host == from_the_url.host == HOST, (from_brackets, from_the_url)


@pytest.mark.parametrize("adapter", sorted(PORT_443_DECLARATIONS))
@pytest.mark.parametrize("how", conftest.SSH_NO_ANSWER)
def test_where_ssh_gives_no_answer_a_port_443_server_with_its_port_inside_brackets_is_the_main_server(
        how, adapter, tmp_path):
    """Read with the adapter's own declaration: a push to the port-443 server
    written with its port inside brackets landed on the main server the
    declaration names, so that is the server used, and the clause saying why
    ssh gave no answer names it as a name of its own and does not carry the
    address, which can hold a credential."""
    declared = PORT_443_DECLARATIONS[adapter]
    assert declared, f"the {adapter} adapter declares no server for SSH over port 443"
    silenced, _ = conftest.ssh_giving_no_answer(how, tmp_path)
    for port_443, main in declared.items():
        address = port_inside_brackets(port_443, conftest.SSH_OVER_HTTPS_PORT, PATH)

        server, _ = server_read(address, tmp_path, extra=silenced, port_443=declared)

        assert server.host == main, (address, server)
        assert conftest.names_host_alone(server.unanswered, main), server.unanswered
        # The control for the address's absence below: the same clause names
        # the host the address carries, so the check reads the clause about
        # this address rather than an empty one.
        assert port_443 in server.unanswered, server.unanswered
        assert address not in server.unanswered, server.unanswered
