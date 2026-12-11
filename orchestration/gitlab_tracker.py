"""The GitLab tracker adapter: every job the harness asks of a tracker, in process.

It files a brief as an issue, answers what is filed and fetches one brief,
publishes a planned story onto an issue or moves it across a board, one in
each question, records a passing suite run as a commit status and looks one
up, says what its tracker still needs set up — from its settings, and live,
every configured column whose status label no board of the project has a list
for — closes the brief a merged story was planned from, and reads, without
writing, which of a story's moments an issue's status label stands for and
which stories' copies the issue carries (`_status`), against gitlab.com or a
self-managed GitLab. A plan whose copy
would put an issue's description over `BODY_LIMIT` is published as the
shortened copy the question carries, linked to the committed artifact in the
project its push address names (`_artifact_link`). It does what the GitHub
adapter does, in the terms of each job's contract, and everything the two
share — the markers, the reading of each question, the routing of a new
item's column, the mapping of a moment to its column and back, the projection
region and the size rule, the status read's answer, the pass text, the
reading of a remote URL and the frame a job runs in — is `tracker_jobs`. What
is here is what is about GitLab.

**glab, and ssh only to read a push address's server.** Every call goes
through `run_glab`, the adapter's one service seam, which starts the words
`launching.glab_command` answers — glab found by the rule gh is found by —
through `process_tree.run_bounded` with the time the job has left. The one
other program it starts is ssh, through `tracker_jobs.run_ssh`, and only for
a pass or lookup whose server comes from a push address git reaches over SSH,
where neither the question nor the configuration names a host: ssh is asked
which server that address's host stands for, never to connect, so a nickname
from the developer's SSH settings reaches the real server, and
`SSH_PORT_443_SERVERS` reads gitlab.com's server for SSH over port 443 as
gitlab.com, whether ssh named it or the address did. Where ssh gives no
answer the address's host is used as written, or gitlab.com where it is
that port-443 server, and a pass that then fails, or a lookup that then
finds no pass, says why beside glab's own words. It calls only `glab api`,
naming the method,
the host where one is known (`--hostname`) and a body on stdin (`--input -`),
never on the command line. It reads a listing page by page itself, by `page`
and `per_page`, until a page comes back short, rather than through
`--paginate`, whose output differs between glab versions; and it never reads
an HTTP status out of glab's words. The token is glab's — its login, or
`GITLAB_TOKEN` as glab reads it — and the harness reads none.

**A board's columns are labels.** A story's column and each part of a brief's
classification are written as a scoped label, `<scope>::<value>`, under the
scope the configuration names; an empty status scope writes no status label.
GitLab holds only one label per scope on Premium and Ultimate, so a move
removes every other label in the status scope itself, the same on every tier.

**A brief is held once, where GitLab keeps it.** Its title and description
are the issue's, each part of its classification is in its scoped label
where its `*_scope` is set (`_Job.classification_columns`) and otherwise in a
hidden marker in the description, and its key, paths, slug and the kind it
was filed under are in markers (`tracker_jobs.read_entry`). The kind's own
label, under `category_label_prefix`, is applied only where no scope holds
the kind, and a filing tried again applies it only where the issue carries no
label naming a kind (`tracker_jobs.kind_labels`), as it adds a scoped label
only where the issue holds none in that scope; and where a `*_scope` setting
was emptied while the filing waited, the issue an earlier attempt made is
given the part's marker (`tracker_jobs.with_missing_markers`). A fetch reads
each part back from the issue's labels and description as they are now
(`tracker_jobs.fetched`), so a label a person corrects reaches the next plan,
and names each part it finds nowhere with where it looked; more than one label
in one classification scope, or more than one kind label, fails the fetch
naming them rather than answering a guess. A question asking for a key alone
reads the issue and what placing it takes, and none of this. The "Blocked by"
lines the adapter writes are left out of the body read
back, for a fetch and for the dedupe's summary alike (`_without_blocked_by`),
since they are the adapter's words and not the brief's. A line is taken for
one only where it stands directly above the key marker and names nothing but
an issue's address after those words, as the adapter writes it; any other
line opening with them is the brief's own and stays, a brief's last line
among them. An issue filed before this carries an encoded copy of its brief,
read only for a part it holds nowhere else.

**A dependency is a blocking link or a related one.** GitLab records one issue
blocking another only on Premium and Ultimate. With `dependency_link: blocks`
a blocker is linked from its own side as blocking the new issue; with the
default, `relates_to`, it is linked as related, a "Blocked by" line naming it is
written into the description, and the filing says on stderr that the
dependency was recorded only weakly.

**A pass goes where the push landed.** A pass a completed run hands over
carries the push address and names no project, and is posted in the project
that address names, whatever project the tracker block names for filing; a
push address naming no GitLab project — a path on this machine, a drive
path, a `file://` address whatever host it names, or one handing the push to
a helper program, with none of which git would reach a server — is refused
before anything is started. `_place` holds the whole order.

**A fetched issue is named by its number at home and by its address
elsewhere.** A fetch answers the key `tracker_jobs.fetched` decides: a number,
or `#` and a number, is answered that number, with no read beyond those a
fetch by number has always made; an address is answered the issue's number
where the issue is in the project a bare number resolves to, and the issue's
`web_url` otherwise, so the key names the same issue when it is handed back to
the item job. Which it is, is
established by comparing what GitLab answers about the issue — its project's
id, and its address, which carries its server — with what GitLab answers about
the project a bare number resolves to, the configured one or the one glab
resolves from the target's remote, read at most once a job and only for an
address. Where that cannot be read, the fetch fails rather than guesses.

**An address is read beneath its GitLab's web root.** On a GitLab served
under a sub-path, such as https://example.com/gitlab, every page's path begins
with the sub-path, and the project is the path after it. Where that root is,
is learned from GitLab itself rather than configured: its answer about the
account glab is logged in as (`GET user`) carries that account's web address,
which is the root followed by its username. It is read at most once per server
in a job, and only in a job that reads an address — an issue's address in a
fetch, an item job or a filing's blocker, or a pass's HTTPS push address — so
such a job costs one more read on every GitLab, root-hosted ones included, and
no setting has to be kept in step with glab's. It is read on the server glab
is asked about for what the address names: an issue's address's own server,
and for a pass or lookup, the server it is posted on or looked for on. The
root is matched with case ignored, as the server and the username it is read
beside are, so an address writing the sub-path in other capitals is read
beneath it: it can name nothing else on that server, and GitLab finds a
project's path in any capitals. A push address over SSH carries no web root,
and its path is read as it is.

**glab is told a server read from an address by its name alone.** An issue's
address's server is read by `tracker_jobs.repository_of_url`, which starts
from `tracker_jobs._url_parts`, the one reading of an address, as
`tracker_jobs.server_of_url` does in reading the server a push address
reaches, so it is the address's server without user information or a port,
in the capitals the address writes it in, and an issue address and a push
address on one server name the same server to glab.
glab refuses to be told a server carrying a port (`glab api --hostname`
takes a name alone), so a GitLab on another port is reached through glab's
own API-host setting for the server's name — its login's API host, or
`GITLAB_API_HOST` — as one under a sub-path is reached through its subfolder
setting; the harness configures and reads neither. Where the root cannot be
read on an address's own server and the address writes a port, the failure
says glab was asked about that server without the port, and how such a GitLab
is reached (`_port_left_out`). An address whose text after its server's colon
is not a port names no issue. A host the configuration or a question names is
handed to glab as written. An issue's address is read after any user
information it carries, a user name and password or a token, so it names the
issue the same address without it names, glab is handed none of it, and the
two share one read of the root; what a job prints never carries it, because
`tracker_jobs` removes it from every line a job prints on stderr. An address
that is not beneath its server's root, or a root that cannot be read, fails
the job before anything is written.

**A pass is trusted by role or by name.** A recorded pass is trusted where
its author is named in `trusted_accounts`, letter case ignored as GitLab
ignores it in an account's name (`tracker_jobs.same_name`), or is a member of
the project, directly or inherited, at `trusted_minimum_role` or above; a
project or group access token posts as a bot user who is a member at the
token's role. A member
whose role comes through a group shared with the project is counted where
GitLab lists them to the account the lookup reads as, which `_trusted` says
when; where GitLab does not, their passes are trusted only by name.

A refused read is asked again and a refused write is not, and the status job
only reads. Each job answers as a command would: an exit status and what it
printed, and a job that runs past its bound answers as a command killed at it,
except a question asking what is filed that had already read some briefs,
which answers those filed against the asked paths and names every asked path
(`tracker_jobs.dedupe_answer`).
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from urllib.parse import quote, urlencode, urlsplit

import adapters
import harness_config
import launching
import markdown_fences
import process_tree
import tracker
import tracker_jobs
from tracker_jobs import KEY_MARKER_PREFIX, PASS_CONTEXT, PATH_MARKER_PREFIX, TRANSIENT  # noqa: F401
from tracker_jobs import ToolResult as GlabResult  # what one glab call answered

NAME = "gitlab"

#: GitLab's default roles, by the name the configuration gives one, and the
#: access level GitLab's API reports a member at for each ("Roles and
#: permissions"; the Members API's `access_level`).
ROLES = {"guest": 10, "planner": 15, "reporter": 20, "developer": 30,
         "maintainer": 40, "owner": 50}

#: The two ways a blocker is recorded: as related, which every tier offers,
#: or as blocking, which Premium and Ultimate offer.
RELATES_TO = "relates_to"
BLOCKS = "blocks"

#: The link type a blocker linked from its own side as blocking an issue
#: carries on that issue's list of links.
IS_BLOCKED_BY = "is_blocked_by"

#: What opens the description line naming a blocker under `relates_to`.
BLOCKED_BY = "Blocked by"

#: gitlab.com's server for SSH over port 443, and the main server it stands
#: for, a setup GitLab documents ("Alternative SSH connections"). Whichever
#: way a push address's server is read — ssh's answer, or the host as the
#: address writes it — where it is the first, a pass is posted on the second.
SSH_PORT_443_SERVERS = {"altssh.gitlab.com": "gitlab.com"}

#: How many items one page of a listing asks for: the most GitLab answers.
PAGE_SIZE = 100

#: The most characters GitLab holds in an issue's description, as its Issues
#: API states for the description of a new or edited issue ("Limited to" this
#: many characters). A plan whose copy would put the description over it is
#: published as the shortened copy (`tracker_jobs.fitted_body`).
BODY_LIMIT = 1048576

#: What separates a scoped label's scope from its value.
SCOPE_SEPARATOR = "::"

#: The heading of the section in the harness's own README, not the target's,
#: that says how a GitLab is set up for the harness, which the host setting's
#: description and a failed read of a web root name. It is held here once so
#: a test can compare it with the heading README.md carries.
SETUP_SECTION_HEADING = "Setting up GitLab"

#: The heading of the section in the harness's own README, not the target's,
#: that shows the CI job closing a merged story's brief, which SUMMARY names.
#: It is held here once so a test can compare it with the heading README.md
#: carries.
CLOSE_SECTION_HEADING = "Closing a merged story's brief"

_T = adapters.TEXT


def _scope_setting(part: str) -> adapters.Setting:
    elsewhere = ("its label, under category_label_prefix" if part == "category"
                 else "a hidden marker in the issue's text")
    return adapters.Setting(
        f"{part}_scope", _T, "",
        f"The scope a brief's {part} is held under as a scoped label, and read back "
        f"from by a fetch; empty holds it in {elsewhere} instead. Changing this moves "
        "nothing already filed: each brief keeps the part where this named when it "
        "was filed.")


SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("host", _T, "",
                     "The GitLab host a job is asked on, unless the job names its own: a "
                     "pass or lookup question's host, or an issue named by its full "
                     "address, which is asked on the host that address names. Empty "
                     "leaves it to glab for filing, query, fetch and item update: the "
                     "target's remote, GITLAB_HOST, else gitlab.com. For a pass or lookup carrying a push address, empty "
                     "means the server that address reaches, read through ssh for an "
                     "address reached over SSH. A GitLab served under a sub-path, such "
                     "as https://example.com/gitlab, is named by its server alone "
                     "(example.com): glab is told the sub-path through its own "
                     "subfolder setting, and the adapter asks GitLab where its web pages "
                     "start. So is a GitLab served on a port other than its scheme's "
                     "default, such as https://example.com:8443 (example.com again): "
                     "glab refuses a host carrying a port, and is told the port through "
                     "its API-host setting for that name, as the harness's README says "
                     f"under \"{SETUP_SECTION_HEADING}\"."),
    adapters.Setting("project", _T, "",
                     "The project, by full path such as group/subgroup/name or by numeric "
                     "id; empty means the project the target's git remote names, as glab "
                     "resolves it. A pass or lookup question that names no project of its "
                     "own but carries a push address goes to the project that address "
                     "names, nested groups included, whatever this names."),
    *tracker_jobs.FILING_SETTINGS,
    adapters.Setting("rejected_label", _T, "l5-rejected",
                     "The label you add when you close a brief nobody wants, so what is "
                     "filed still reports it and it is not filed again; empty reports "
                     "nothing closed."),
    adapters.Setting("status_scope", _T, "",
                     "The scope a story's column is written under as a scoped label "
                     "(status::Planned, say); a board with one list per column label "
                     "shows the moves. Empty writes no status label and moves nothing."),
    *tracker_jobs.ROUTING_SETTINGS,
    *(_scope_setting(part) for part in tracker_jobs.CLASSIFICATION),
    *tracker_jobs.MOMENT_SETTINGS,
    adapters.Setting("dependency_link", _T, RELATES_TO,
                     "How a brief's blocker is recorded: relates_to, on every tier, "
                     "links it as related and names it in a \"Blocked by\" line, and the "
                     "filing reports the dependency as recorded only weakly; blocks, on "
                     "Premium and Ultimate, links it as blocking.",
                     choices=(RELATES_TO, BLOCKS)),
    adapters.Setting("trusted_minimum_role", _T, "maintainer",
                     "Whose recorded suite pass CI trusts: a member of the project, "
                     "directly or inherited, at this role or above, an access token's bot "
                     "user by its role included, and the accounts trusted_accounts names, "
                     "whatever their role. A member through a group shared with the "
                     "project counts where GitLab lists them to the account the lookup "
                     "reads as: on GitLab 17.0 and later whenever that account is itself "
                     "a member of the project, as a project access token's bot user "
                     "always is, and otherwise only where the group is public or that "
                     "account belongs to it. Name one GitLab does not list in "
                     "trusted_accounts.",
                     choices=tuple(ROLES)),
    adapters.Setting("trusted_accounts", adapters.TEXT_LIST, (),
                     "Accounts whose recorded suite pass CI trusts whatever their role. "
                     "Letter case is ignored in each name, as GitLab ignores it."),
    *tracker_jobs.CLOSE_SETTINGS,
    *tracker_jobs.READ_SETTINGS,
)

#: What a reader of the block GitLab's adapter writes is told above it.
SUMMARY = (
    "GitLab's adapter reaches a project on gitlab.com or a self-managed GitLab. "
    "It needs the GitLab CLI (glab), logged in with \"glab auth login\" (with "
    "--hostname for a self-managed GitLab) or given a token in GITLAB_TOKEN, and "
    "nothing else; the harness never reads the token. A board's columns are "
    "labels on GitLab, so a story's column and a brief's classification are "
    "written as scoped labels, <scope>::<value>. An empty column writes no "
    "status label; a part of a brief's classification with no scope is held in a "
    "hidden marker in the issue's text instead, and the kind in its own label. "
    "Changing a scope setting moves nothing already filed: a brief keeps each "
    "part where the settings held it when it was filed, so put a changed scope "
    "back, or give the values where the settings look now, before planning an "
    "older brief. GitLab makes any label the project lacks. "
    "GitLab's adapter offers no file for closing a merged story's brief: with "
    "close_merged_briefs at yes, a brief is closed only once a job of the "
    "project's own CI runs l5-tracker close --before \"$CI_COMMIT_BEFORE_SHA\" "
    "--after \"$CI_COMMIT_SHA\" on each push to the default branch, as the "
    f"harness's README shows under \"{CLOSE_SECTION_HEADING}\", and until "
    "such a job exists nothing closes one."
)

#: Where the configuration's settings are changed, as a setup item says it.
CONFIG_WHERE = harness_config.CONFIG_PATH.as_posix()


# --- the one service seam ------------------------------------------------

def run_glab(args: list[str], *, input: bytes | None = None, timeout: float,
             cwd=None, env=None) -> GlabResult:
    """Run glab once with `args` under `timeout`. Every glab call goes through here."""
    try:
        argv = list(launching.glab_command(environ=env if env is not None else os.environ))
        argv += list(args)
        run = process_tree.run_bounded(argv, timeout, input=input, cwd=cwd, env=env)
    except launching.ProgramUnavailable as error:
        return GlabResult(None, "", f"glab could not be started: {error}", False)
    except OSError as error:
        return GlabResult(None, "", f"glab could not be started: {error}. "
                          f"{launching.GLAB_GUIDANCE}", False)
    return GlabResult(run.returncode, process_tree.decoded(run.stdout),
                      process_tree.decoded(run.stderr), run.timed_out)


# --- small helpers -------------------------------------------------------

said = tracker_jobs.said
parsed = tracker_jobs.parsed


def scoped(scope: str, value: str) -> str:
    """The scoped label for `value` under `scope`."""
    return f"{scope}{SCOPE_SEPARATOR}{value}"


def scope_of(label: str) -> str:
    """The scope a label is in, GitLab's way: all before its last `::`, or ""."""
    if SCOPE_SEPARATOR not in label:
        return ""
    return label.rsplit(SCOPE_SEPARATOR, 1)[0]


def _labels(issue: dict) -> list[str]:
    return tracker_jobs.label_names(issue.get("labels"))


def _segment(project: str) -> str:
    """A project, by numeric id or full path, as one segment of an API path."""
    return quote(project, safe="")


@dataclass(frozen=True)
class Where:
    """Where one issue is: the host (empty for glab's own), the project's
    segment of an API path, and the issue's number in its project."""

    host: str
    project: str
    iid: str

    @property
    def endpoint(self) -> str:
        return f"projects/{self.project}/issues/{self.iid}"


#: An issue's address, as its shape and its path: http or https, then any
#: user information and the server, then its path from the first `/` to the
#: issue's number, the web root of a GitLab under a sub-path included. The
#: server is not read here: `tracker_jobs.repository_of_url` reads it, as it
#: reads a push address's, without user information or a port.
_ADDRESS = re.compile(
    r"^https?://(?:[^/?#]*@)?[^/?#@]+"
    r"(/.+?(?:/-)?/(?:issues|work_items)/[0-9]+)/?(?:[?#].*)?$")

#: The path of an issue beneath its GitLab's web root: the project's full
#: path and the issue's number in it.
_ISSUE_PATH = re.compile(r"^/(.+?)(?:/-)?/(?:issues|work_items)/([0-9]+)$")

#: A push address whose path is a web address's, and so carries the web root.
_WEB_ADDRESS = re.compile(r"^https?://")

#: How an issue reference is written, for a failure naming one that is not.
REFERENCE_FORMS = "a number, # and a number, or an issue's address"

#: The project a bare number names, as a fetch's failure says it.
HOME = "the project a bare number names"


def _web_root(account) -> str | None:
    """The path a GitLab serves its web pages beneath, "" at the root of its
    server, read off its answer about the account glab is logged in as: that
    account's web address is the root followed by its username. None where
    the answer does not say."""
    if not isinstance(account, dict):
        return None
    address, username = account.get("web_url"), account.get("username")
    if not (isinstance(address, str) and isinstance(username, str) and username):
        return None
    path = urlsplit(address.strip()).path.rstrip("/")
    tail = f"/{username}"
    if not path.casefold().endswith(tail.casefold()):
        return None
    return path[:-len(tail)]


def _port_left_out(server: str, address: str) -> str:
    """Where `server` is `address`'s own server, as `tracker_jobs` reads it,
    and the address writes a port, a clause a failed read of the web root
    ends with: glab was asked about the server by its name without that
    port, and a GitLab served on another port is reached through glab's
    API-host setting for that name. "" otherwise, a server the configuration
    or a question named that differs from the address's own among it; one
    named that is the address's own server, case ignored, gets the clause.
    It names the server and the port the address writes and nothing else of
    the address, so it carries none of the address's user information."""
    own, _ = tracker_jobs.repository_of_url(address)
    port = tracker_jobs.port_of_url(address)
    if not (own and port) or server.casefold() != own.casefold():
        return ""
    return (f"; glab was asked about {server} by that name alone, without the port {port} "
            f"the address writes, because glab is told no server carrying a port, and a "
            f"GitLab served on another port is reached through glab's API-host setting for "
            f"its name, here {server}:{port} recorded as the API host of glab's login for "
            f"{server} or given in GITLAB_API_HOST, as the harness's README says under "
            f"\"{SETUP_SECTION_HEADING}\"")


class _Job(tracker_jobs.Job):
    """One job's state, the project it is about once it is known, and the web
    root of each GitLab it has read an address on."""

    def __init__(self, settings: dict, timeout: float, cwd, env,
                 declared: tracker.Declared | None = None):
        # The clock is this module's, read when the job starts.
        super().__init__(settings, timeout, cwd, env, clock=time, declared=declared)
        self.host = settings["host"].strip()
        self._project = ""
        self._project_answer: dict | None = None
        self._roots: dict[str, str] = {}

    def service(self, args: list[str], *, input: bytes | None, timeout: float) -> GlabResult:
        return run_glab(args, input=input, timeout=timeout, cwd=self.cwd, env=self.env)

    def classification_columns(self) -> tuple[str, ...]:
        """The parts of a brief's classification held in a scoped label:
        each whose `*_scope` is set."""
        return tuple(part for part in tracker_jobs.CLASSIFICATION
                     if self.settings[f"{part}_scope"])

    def looked_for(self, part: str) -> str:
        """The scope that should hold `part`, in which the issue carries no
        label, or no scope, and the setting that is empty."""
        scope = self.settings[f"{part}_scope"]
        if not scope:
            return f"no scope, because the {part}_scope setting is empty"
        return f"the scope {scope}, in which the issue carries no label"

    def own_label(self, label: str) -> bool:
        """The filing label, the rejection label, and every label in a scope
        the settings name, the status scope included."""
        settings = self.settings
        named = {settings["label"], settings["rejected_label"]} - {""}
        scopes = {settings["status_scope"],
                  *(settings[f"{part}_scope"] for part in tracker_jobs.CLASSIFICATION)} - {""}
        return label in named or scope_of(label) in scopes

    def _args(self, method: str, endpoint: str, host: str, has_body: bool) -> list[str]:
        args = ["api", "--method", method]
        if host:
            args += ["--hostname", host]
        if has_body:
            args += ["--header", "Content-Type: application/json", "--input", "-"]
        return args + [endpoint]

    def get(self, endpoint: str, *, host: str | None = None) -> GlabResult:
        """A read, asked again as every read is."""
        return self.read(self._args("GET", endpoint, self.host if host is None else host,
                                    False))

    def write(self, method: str, endpoint: str, body: dict, *,
              host: str | None = None) -> GlabResult:
        """A write, made once, its body on glab's stdin."""
        return self.call(self._args(method, endpoint, self.host if host is None else host,
                                    True),
                         input=json.dumps(body, ensure_ascii=False).encode("utf-8"))

    def project(self) -> str:
        """The configured project's segment of an API path, or, where none is
        configured, the id of the project glab resolves from the target's
        git remote, read once for the job."""
        if self._project:
            return self._project
        configured = self.settings["project"].strip()
        if configured:
            self._project = _segment(configured)
            return self._project
        read = self.get("projects/:id")
        document = parsed(read.stdout) if read.returncode == 0 else None
        found = document.get("id") if isinstance(document, dict) else None
        if found is None or str(found) == "":
            self.fail("the project the target's git remote names could not be read, so "
                      f"nothing was asked of it{said(read)}; name it in the tracker "
                      "block's project setting where glab cannot tell it from the remote")
        self._project_answer = document
        self._project = _segment(str(found))
        return self._project

    def project_answer(self, key: str) -> dict:
        """What GitLab answers about the project a bare number resolves to —
        the configured one, or the one glab resolves from the target's git
        remote — read at most once in the job; where it cannot be read, the
        fetch or the resolving of `key` fails, saying so."""
        if self._project_answer is None:
            configured = self.settings["project"].strip()
            read = self.get(f"projects/{_segment(configured)}" if configured
                            else "projects/:id")
            document = parsed(read.stdout) if read.returncode == 0 else None
            if not isinstance(document, dict) or str(document.get("id") or "") == "":
                tracker_jobs.uncompared(self, key, HOME,
                                        f"; that project could not be read{said(read)}")
            self._project_answer = document
            if not self._project:
                self._project = _segment(str(document["id"]))
        return self._project_answer

    def holds(self, issue: dict, key: str) -> bool:
        """Whether `issue`, as GitLab answered it for `key`, is in the project
        a bare number resolves to: the same project by the id GitLab gives it,
        and on the same GitLab, its address beneath that project's address.
        Ids are numbered per GitLab, so the address tells two GitLabs apart."""
        project = self.project_answer(key)
        issue_project = str(issue.get("project_id") or "")
        if not issue_project:
            tracker_jobs.uncompared(self, key, HOME,
                                    "; GitLab answered no project for the issue")
        if issue_project != str(project.get("id")):
            return False
        here = str(project.get("web_url") or "").rstrip("/")
        there = str(issue.get("web_url") or "")
        if not here or not there:
            tracker_jobs.uncompared(self, key, HOME, "; GitLab answered no address for the "
                                    "issue or for that project, so their servers could not "
                                    "be compared")
        return there.casefold().startswith(f"{here.casefold()}/")

    def web_root(self, server: str, address: str) -> str:
        """The path the GitLab on `server` serves its web pages beneath, ""
        at the root of its server, read from that GitLab's answer about the
        account glab is logged in as, at most once per server in the job;
        where it cannot be read, the job fails before anything is written,
        saying, where `server` is the address's own server and the address
        writes a port, that glab was asked about it without that port and
        how such a GitLab is reached (`_port_left_out`)."""
        held = self._roots.get(server.casefold())
        if held is not None:
            return held
        read = self.get("user", host=server)
        root = _web_root(parsed(read.stdout) if read.returncode == 0 else None)
        if root is None:
            self.fail(f"the address {address} could not be read, because where the GitLab "
                      f"on {server} serves its web pages could not be read from its answer "
                      f"about the account glab is logged in as, so nothing was written"
                      f"{said(read)}{_port_left_out(server, address)}")
        self._roots[server.casefold()] = root
        return root

    def beneath_root(self, address: str, server: str, path: str) -> str:
        """The part of `path`, the path `address` names on `server`, beneath
        the web root of the GitLab there, starting with `/`; the whole of it
        on a GitLab at the root of its server. The root is matched with case
        ignored, as the server and the username it is read beside are: a
        path whose sub-path differs from the root only in capitals can name
        nothing else on that server, and GitLab finds a project's path in any
        capitals. Where it is not beneath that root, the job fails naming the
        address before anything is written."""
        root = self.web_root(server, address)
        if not root:
            return path
        if path[:len(root) + 1].casefold() == f"{root}/".casefold():
            return path[len(root):]
        self.fail(f"the address {address} is not beneath {root}, where the GitLab on "
                  f"{server} serves its web pages, so it names nothing there and nothing "
                  "was written")

    def pages(self, endpoint: str, query: dict, *, host: str | None = None,
              found: list | None = None) -> tuple[list | None, str]:
        """Every item a listing holds, read page by page until one comes back
        short; or None and why, where a page could not be read. `found`, where
        a caller gives one, is the list each page's items are added to as it
        is read, so what was read before a page that could not be, or before
        the job's time ran out, is the caller's still."""
        found = [] if found is None else found
        page = 1
        while True:
            asked = urlencode({**query, "per_page": PAGE_SIZE, "page": page})
            read = self.get(f"{endpoint}?{asked}", host=host)
            items = parsed(read.stdout) if read.returncode == 0 else None
            if not isinstance(items, list):
                return None, f": page {page} could not be read{said(read)}"
            found.extend(items)
            if len(items) < PAGE_SIZE:
                return found, ""
            page += 1

    def where(self, reference: str) -> Where | None:
        """Where the issue `reference` names is, or None where it names none.

        A number, or `#` and a number (`tracker_jobs.number_form`), is an
        issue of the project a bare number resolves to, and no web root is
        read for it. An address names its issue wherever it is: its path is
        read beneath the web root of the GitLab on its server (`beneath_root`), so
        on a GitLab under a sub-path such as https://example.com/gitlab the
        project is the path after the sub-path, and on one at the root of its
        server it is the whole path, as it always was. `_ADDRESS` decides the
        address's shape and path; its server is read by
        `tracker_jobs.repository_of_url`, as a push address's is, so the
        server handed to glab is the address's server alone, without any user
        information the address carries or the port it writes, in the
        capitals the address writes it in. So an address carrying a user name
        and password, or a token, names the issue the same address without it
        names, and glab is handed none of it; glab reaches a sub-path through
        its subfolder setting and another port through its API-host setting,
        and is told no server carrying a port. An address whose text after its
        server's colon is not a port names no issue."""
        reference = reference.strip()
        number = tracker_jobs.number_form(reference)
        if number is not None:
            return Where(self.host, self.project(), number)
        found = _ADDRESS.match(reference)
        if not found:
            return None
        server, _ = tracker_jobs.repository_of_url(reference)
        if not server:
            return None
        issue = _ISSUE_PATH.match(self.beneath_root(reference, server, found.group(1)))
        if not issue:
            return None
        return Where(server, _segment(issue.group(1)), issue.group(2))

    def issue(self, where: Where, unknown: str) -> dict:
        """The issue at `where`, or the job's failure, `unknown` saying what it costs."""
        read = self.get(where.endpoint, host=where.host)
        document = parsed(read.stdout) if read.returncode == 0 else None
        if not isinstance(document, dict):
            self.fail(f"{unknown}{said(read)}")
        return document


def _address(job: _Job, issue: dict, what: str) -> str:
    address = str(issue.get("web_url") or "")
    if not address:
        job.fail(f"{what} named no address")
    return address


# ==========================================================================
# sync
# ==========================================================================

def _filed_under(job: _Job, key: str, searched: str) -> dict | None:
    """The issue filed under `key`: the one whose description carries the
    key's marker as a line of its own outside every fenced code block, or
    None.

    GitLab is searched for the key alone, restricted to descriptions. Its
    search is token based, and a term standing alone, as the key stands in its
    marker, was found where measured: on 2026-12-03 against gitlab.com's
    public projects, measured on 40-character commit hashes, a term standing
    alone was found in 30 of 30 issues carrying one, across gitlab-org/cli and
    gitlab-org/gitlab-runner, while a term inside a longer token, such as a
    URL, was missed in 13 of 30 and 7 of 56. The keys the harness files
    under are 64 hexadecimal characters, a sha256 hexdigest, and those were
    not measured, so whether GitLab's search finds one, and so whether a
    retried filing finds its issue, is not established. The search also answers issues that carry the key anywhere
    else, so an issue is taken as filed under the key only where its
    description carries the marker exactly, and a search that over-matches
    never lands an entry on the wrong issue. Every page is read; where more
    than one issue carries the marker, the earliest filed is the one, by the
    rule both adapters share (`tracker_jobs.issue_filed_under`).

    `searched` names the search in each failure, which leaves the entry
    pending with nothing written: a page that could not be read, and an
    issue carrying the marker whose number could not be read, which may be
    the earliest.
    """
    issues, why = job.pages(f"projects/{job.project()}/issues",
                            {"search": key, "in": "description",
                             "order_by": "created_at", "sort": "asc"})
    if issues is None:
        job.fail(f"{searched} failed, so nothing was created{why}")
    try:
        return tracker_jobs.issue_filed_under(issues, key, body="description", number="iid")
    except tracker_jobs.UnreadableNumber as unread:
        job.fail(unread.words(searched))


def _wanted_labels(job: _Job, entry: tracker_jobs.Entry) -> list[tuple[str, str]]:
    """Each label a filing carries, with the scope it is held one-to in, "" for none.

    The kind's own label, under `category_label_prefix`, is among them only
    where no scope holds the kind: it is then the kind's one visible place,
    and beside a category scope it would be a second one."""
    settings = job.settings
    wanted: list[tuple[str, str]] = []
    if settings["label"]:
        wanted.append((settings["label"], ""))
    category = entry.classification["category"]
    if category and "category" not in job.classification_columns():
        wanted.append((tracker_jobs.kinds_own_label(job, category), ""))
    for part in tracker_jobs.CLASSIFICATION:
        scope, value = settings[f"{part}_scope"], entry.classification[part]
        if scope and value:
            wanted.append((scoped(scope, value), scope))
    if settings["status_scope"] and entry.column:
        wanted.append((scoped(settings["status_scope"], entry.column),
                       settings["status_scope"]))
    unique: list[tuple[str, str]] = []
    for one in wanted:
        if one[0] not in (label for label, _ in unique):
            unique.append(one)
    return unique


def _create(job: _Job, entry: tracker_jobs.Entry) -> dict:
    """A new issue carrying the entry's title, body and labels, in one request;
    GitLab makes any label the project lacks."""
    body = {"title": entry.title, "description": entry.body}
    labels = [label for label, _ in _wanted_labels(job, entry)]
    if labels:
        body["labels"] = ",".join(labels)
    created = job.write("POST", f"projects/{job.project()}/issues", body)
    if created.returncode != 0:
        job.fail(f"the issue could not be created{tracker_jobs.said_or_printed(created)}")
    issue = parsed(created.stdout)
    if not isinstance(issue, dict):
        job.fail("the issue was created but named no address")
    _address(job, issue, "the issue was created but")
    return issue


def _add_missing_labels(job: _Job, entry: tracker_jobs.Entry, issue: dict,
                        address: str) -> None:
    """On an issue found under its own key, add in one edit whatever label it
    lacks: a scoped label only where it holds none in that scope, and the
    kind's own label only where it carries none naming a kind
    (`tracker_jobs.shows_a_kind`), so a value or a kind somebody corrected
    while the filing waited stays as they left it."""
    held = _labels(issue)
    scopes = {scope_of(one) for one in held}
    category = entry.classification["category"]
    kinds_own = tracker_jobs.kinds_own_label(job, category)
    shows_a_kind = tracker_jobs.shows_a_kind(job, category, held)
    missing = [label for label, scope in _wanted_labels(job, entry)
               if label not in held and not (scope and scope in scopes)
               and not (shows_a_kind and label == kinds_own and not job.own_label(label))]
    if not missing:
        return
    added = job.write("PUT", f"projects/{job.project()}/issues/{issue.get('iid')}",
                      {"add_labels": ",".join(missing)})
    if added.returncode != 0:
        job.fail(f"the issue is filed at {address} but the labels {', '.join(missing)} "
                 f"could not be added{said(added)}")


def _finish_the_description(job: _Job, entry: tracker_jobs.Entry, issue: dict,
                            address: str) -> dict:
    """The issue found under its own key, its description given the marker of
    each part of the brief held nowhere (`tracker_jobs.with_missing_markers`),
    or as it was where none is missing and nothing is written. The issue is
    answered as it then stands, so what is written into its description after
    this is written over these markers too."""
    updated = tracker_jobs.with_missing_markers(
        job, entry, str(issue.get("description") or ""))
    if updated is None:
        return issue
    written = job.write("PUT", f"projects/{job.project()}/issues/{issue.get('iid')}",
                        {"description": updated})
    if written.returncode != 0:
        job.fail(f"the issue is filed at {address} but the parts of its brief no scope is to "
                 f"hold could not be written into its description{said(written)}")
    return {**issue, "description": updated}


def _key_marker_at(rows: list[str], fenced: list[bool]) -> int | None:
    """Where the first key marker outside every fenced code block stands
    among `rows`, the line the adapter's Blocked-by lines go above; None
    where there is none."""
    return next((index for index, (row, inside) in enumerate(zip(rows, fenced))
                 if not inside and tracker_jobs.marker_value(row, KEY_MARKER_PREFIX) is not None),
                None)


def _is_blocked_by_line(row: str) -> bool:
    """Whether `row` reads as `_record_blockers` writes a blocker's line:
    `BLOCKED_BY`, a space and one word that is an issue's address, trailing
    white space aside. The word is held to carrying no white space because
    `_ADDRESS` lets anything follow a `?` or a `#`."""
    opening = f"{BLOCKED_BY} "
    named = row[len(opening):].rstrip()
    return (row.startswith(opening) and named.split() == [named]
            and _ADDRESS.match(named) is not None)


def _without_blocked_by(description: str) -> str:
    """`description` as the brief's text: less the Blocked-by lines the
    adapter wrote into it, with the blank line written after each.

    A line is the adapter's only where both its place and its wording say so.
    It stands directly above the first key marker outside every fenced code
    block, with nothing between but blank lines and other such lines, which is
    where `_with_blocked_by` writes it; and it names an issue's address and
    nothing more, which is what `_record_blockers` writes
    (`_is_blocked_by_line`). The first line above that is neither blank nor
    worded so ends the reading: it is the brief's own, whatever words it opens
    with, and it stays with everything above it. A description with no such
    key marker is answered as it is.

    Two lines are still misread. A brief's own last line that is exactly those
    words and an issue's address is left out, since it reads the same as the
    adapter's. A line naming its blocker by number, which the adapter writes
    only where GitLab answered no address for the blocker, stays.

    The one reading of a description as a brief's text, for a fetch's body and
    the dedupe's summary alike."""
    rows = description.split("\n")
    marker = _key_marker_at(rows, markdown_fences.fenced_lines(description))
    if marker is None:
        return description
    first = at = marker
    while at and (not rows[at - 1].strip() or _is_blocked_by_line(rows[at - 1])):
        at -= 1
        if rows[at].strip():
            first = at
    return "\n".join(rows[:first] + rows[marker:])


def _with_blocked_by(description: str, lines: list[str]) -> str | None:
    """`description` with each of `lines` it lacks written above its key
    marker, outside the markers and the projection; None where it lacks none.

    Only lines outside every fenced code block count: a line quoted in a
    block is not written, and the first key marker outside a block is the
    one the lines go above. A description carrying none has them appended,
    after closing any fence it leaves open, so the next filing reads them as
    written."""
    rows = description.split("\n")
    fenced = markdown_fences.fenced_lines(description)
    held = {row.rstrip() for row, inside in zip(rows, fenced) if not inside}
    missing = [line for line in lines if line not in held]
    if not missing:
        return None
    added = [row for line in missing for row in (line, "")]
    at = _key_marker_at(rows, fenced)
    if at is None:
        closing = markdown_fences.closing_fence(description)
        return "\n".join(rows + ([closing] if closing else []) + [""] + added).rstrip("\n")
    return "\n".join(rows[:at] + added + rows[at:])


def _record_blockers(job: _Job, issue: dict, address: str, blockers: list[str],
                     places: dict) -> None:
    """Record each blocker on the issue, reading what it is linked to first;
    `places` holds where each blocker is, read before anything was written."""
    from command_transport import WEAK_DEPENDENCY_PREFIX

    this_project, this_iid = str(issue.get("project_id") or ""), str(issue.get("iid") or "")
    links_read = job.get(f"projects/{job.project()}/issues/{this_iid}/links")
    links = parsed(links_read.stdout) if links_read.returncode == 0 else None
    if not isinstance(links, list):
        job.fail(f"the issue is filed at {address} but what it is linked to could not be "
                 f"read, so no blocker was recorded{said(links_read)}")
    linked = {(str(one.get("project_id")), str(one.get("iid"))): str(one.get("link_type") or "")
              for one in links if isinstance(one, dict)}
    mode = job.settings["dependency_link"]
    lines: list[str] = []
    weak: list[str] = []
    for reference in blockers:
        where = places[reference]
        if where is None:
            job.fail(f"the issue is filed at {address} but {reference} is not an issue "
                     f"reference ({REFERENCE_FORMS}), so it was not recorded as a blocker")
        blocker = job.issue(where, f"the issue is filed at {address} but {reference} "
                                   "could not be read, so it was not recorded as a blocker")
        pair = (str(blocker.get("project_id")), str(blocker.get("iid")))
        held = linked.get(pair)
        if mode == BLOCKS:
            if held is None:
                made = job.write(
                    "POST", f"projects/{_segment(pair[0])}/issues/{pair[1]}/links",
                    {"target_project_id": this_project, "target_issue_iid": this_iid,
                     "link_type": BLOCKS}, host=where.host)
                if made.returncode != 0:
                    job.fail(f"the issue is filed at {address} but {reference} could not be "
                             f"recorded as blocking it{said(made)}; GitLab Free and "
                             "Community Edition offer only related links, which "
                             f"dependency_link: {RELATES_TO} records")
                linked[pair] = IS_BLOCKED_BY
            elif held != IS_BLOCKED_BY:
                weak.append(f"{reference} was already linked to {address} as {held}, and "
                            "GitLab holds one link between two issues, so it was left "
                            f"alone and does not record that {reference} blocks it")
            continue
        if held is None:
            made = job.write("POST", f"projects/{job.project()}/issues/{this_iid}/links",
                             {"target_project_id": pair[0], "target_issue_iid": pair[1],
                              "link_type": RELATES_TO})
            if made.returncode != 0:
                job.fail(f"the issue is filed at {address} but {reference} could not be "
                         f"linked to it{said(made)}")
            linked[pair] = RELATES_TO
        line = f"{BLOCKED_BY} {blocker.get('web_url') or reference}"
        if line not in lines:
            lines.append(line)
        if linked[pair] != IS_BLOCKED_BY:
            weak.append(f"{reference} is linked to {address} as related and named in a "
                        f"{BLOCKED_BY} line, because dependency_link is {RELATES_TO}: "
                        "GitLab records one issue blocking another only on Premium and "
                        "Ultimate")
    updated = _with_blocked_by(str(issue.get("description") or ""), lines)
    if updated is not None:
        written = job.write("PUT", f"projects/{job.project()}/issues/{this_iid}",
                            {"description": updated})
        if written.returncode != 0:
            job.fail(f"the issue is filed at {address} but its {BLOCKED_BY} lines could not "
                     f"be written{said(written)}")
    for one in weak:
        job.say(f"{WEAK_DEPENDENCY_PREFIX} {one}")


def _sync(job: _Job, question: bytes) -> str:
    job.fail_code = TRANSIENT
    entry = tracker_jobs.read_entry(job, question)
    blockers = tracker_jobs.wanted_blockers(entry)
    issue = _filed_under(job, entry.key, f"the search for {entry.key}")
    if issue is None:
        for alias in entry.aliases:
            landed = _filed_under(job, alias,
                                  f"the search for {alias}, a key {entry.key} may already "
                                  "be filed under,")
            if landed is not None:
                return _address(job, landed, f"the issue filed under {alias}")
    # Where each blocker is, an address's web root among it, is read before
    # anything is written, so an address that cannot be read fails the
    # filing with nothing written and the entry pending.
    places = {reference: job.where(reference) for reference in blockers or ()}
    if issue is None:
        issue = _create(job, entry)
        address = _address(job, issue, "the issue was created but")
        # Recorded the moment it is known, so a transient answer from here
        # on names the issue the entry already has.
        job.made = address
    else:
        address = _address(job, issue, f"the issue filed under {entry.key}")
        job.made = address
        issue = _finish_the_description(job, entry, issue, address)
        _add_missing_labels(job, entry, issue, address)
    if blockers:
        _record_blockers(job, issue, address, blockers, places)
    return address


# ==========================================================================
# query
# ==========================================================================

def _carries(issue: dict, label: str) -> bool:
    wanted = label.casefold()
    return any(one.casefold() == wanted for one in _labels(issue))


def _briefs(job: _Job) -> tuple[list[dict], Exception | None]:
    """Every open issue carrying the filing label, and every closed one
    carrying it and the rejection label where one is set; and what stopped
    the reading where something did, None where every page was read.

    The dedupe question is answered by reading these rather than by searching,
    because GitLab's issue search reads every term as AND and has no OR:
    measured on 2026-12-03 against gitlab.com's public projects, in
    gitlab-org/cli `pagination` matched 61 issues, `tokens` 356, the two
    together 8, and `pagination OR tokens` 8. Its source agrees:
    `PgFullTextSearchable.build_tsquery` joins every term with `&`, and the
    fallback `Gitlab::SQL::Pattern.fuzzy_arel_match` reduces its terms with
    AND. So one search cannot cover several paths, as GitHub's batched search
    does. Searching path by path would miss some — a path was found in 173 of
    179 issues carrying one, the 6 missed all beginning `./` — and would cost
    0.33 to 0.41 seconds a search, about 25 seconds for a 60-path scope against
    the query's 30-second default bound; reading the open and rejected briefs
    costs a page of 100 per hundred briefs, 1.3 to 2.0 seconds a page, and this
    repository's own tracker held 100 open issues and 158 closed as not
    planned, 3 pages. So the cost grows with the open and rejected briefs
    rather than with the scope.

    A page that cannot be read, and the job's time running out, stop the
    reading, and the briefs read before it are answered beside what stopped
    it. Which paths the briefs not read carry is not known, so a reading that
    stopped vouches for no path.
    """
    settings = job.settings
    label, rejected = settings["label"], settings["rejected_label"]
    opened: list = []
    closed: list = []
    stopped = None
    try:
        endpoint = f"projects/{job.project()}/issues"
        asked = {"state": "opened"}
        if label:
            asked["labels"] = label
        whole, why = job.pages(endpoint, asked, found=opened)
        if whole is None:
            job.fail("the open briefs could not all be read, so what is filed is not known"
                     f"{why}")
        if rejected:
            asked = {"state": "closed",
                     "labels": ",".join(one for one in (label, rejected) if one)}
            whole, why = job.pages(endpoint, asked, found=closed)
            if whole is None:
                job.fail("the briefs closed as rejected could not all be read, so what is "
                         f"filed is not known{why}")
    except (tracker_jobs.Expired, tracker_jobs.Failure) as cut:
        stopped = cut
    briefs = [one for one in opened if isinstance(one, dict)
              and one.get("state") == "opened" and (not label or _carries(one, label))]
    briefs += [one for one in closed if isinstance(one, dict)
               and one.get("state") == "closed" and _carries(one, rejected)
               and (not label or _carries(one, label))]
    return briefs, stopped


def _scoped_values(job: _Job, key: str, issue: dict) -> dict:
    """The value each part of a brief's classification held in a scoped label
    carries on `issue`: the label's value after its scope, "" where the issue
    carries none in that scope. More than one in a scope is never guessed
    between: the fetch fails naming them."""
    labels = _labels(issue)
    values = {}
    for part in job.classification_columns():
        scope = job.settings[f"{part}_scope"]
        held = [one for one in labels if scope_of(one) == scope]
        if len(held) > 1:
            job.fail(f"the item {key} carries more than one label in the scope {scope} "
                     f"({', '.join(held)}), so its brief's {part} cannot be told and no "
                     "brief is answered")
        values[part] = held[0][len(scope) + len(SCOPE_SEPARATOR):] if held else ""
    return values


def _issue_named(job: _Job, key: str, cost: str) -> dict:
    """The issue `key` names, read once, or the job's failure, `cost` saying
    what is then not known."""
    where = job.where(key)
    if where is None:
        job.fail(f"the item {key} is not an issue reference ({REFERENCE_FORMS}), so {cost}")
    return job.issue(where, f"the item {key} could not be read, so {cost}")


def _resolve(job: _Job, key: str) -> str:
    """The key and label of the issue `key` names, as a fetch of it answers
    them (`tracker_jobs.resolved`), from the issue and what finding and
    placing it reads. Nothing it says of its brief is read, so an issue whose
    brief a fetch refuses resolves as any other."""
    issue = _issue_named(job, key, "no key is answered for it")
    return tracker_jobs.resolved(job, key, str(issue.get("iid")),
                                 address=str(issue.get("web_url") or ""),
                                 is_home=lambda: job.holds(issue, key), home=HOME)


def _fetch(job: _Job, key: str) -> str:
    """The brief the issue `key` names holds, under the key
    `tracker_jobs.fetched` decides. The issue is read once: its title,
    description and labels are where its brief is held, a classification
    part's scoped label among them (`_scoped_values`), so no board is read and
    nothing is written. The description is read less the Blocked-by lines the
    adapter wrote into it (`_without_blocked_by`), so the body answered is the
    one the brief was filed with."""
    issue = _issue_named(job, key, "its brief is not known")
    return tracker_jobs.fetched(job, key, str(issue.get("iid")),
                                _without_blocked_by(str(issue.get("description") or "")),
                                address=str(issue.get("web_url") or ""),
                                is_home=lambda: job.holds(issue, key), home=HOME,
                                title=str(issue.get("title") or ""), labels=_labels(issue),
                                columns=lambda: _scoped_values(job, key, issue))


def _query(job: _Job, question: bytes) -> str:
    """The query question's answer: one brief by its key, or the open and
    rejected briefs (`_briefs`) filed against the asked paths.

    Where the reading of the briefs stopped after some were read, those filed
    against the asked paths are answered and every asked path is named as not
    answered for in full; where none had been read, the job fails
    (`tracker_jobs.dedupe_answer`)."""
    asked = tracker_jobs.read_query(question)
    if asked.key:
        return _resolve(job, asked.key) if asked.key_alone else _fetch(job, asked.key)
    if not asked.paths:
        return tracker_jobs.NO_ITEMS
    # A brief is reported only where `filed_item` attributes it an asked
    # path, as the GitHub adapter's query reports, so a path marker quoted
    # in a fenced code block reports nothing. Its description is read as a
    # fetch reads it, so the summary opens as the body a fetch answers does.
    briefs, stopped = _briefs(job)
    wanted: dict[str, dict] = {}
    for issue in briefs:
        key = str(issue.get("web_url") or issue.get("iid"))
        if key in wanted:
            continue
        item = tracker_jobs.filed_item(key, str(issue.get("title") or ""),
                                       _without_blocked_by(str(issue.get("description") or "")),
                                       asked.asked)
        if any(item["paths"]):
            wanted[key] = item
    return tracker_jobs.dedupe_answer(job, [wanted[key] for key in sorted(wanted)],
                                      stopped=stopped, left=dict.fromkeys(asked.paths),
                                      read=bool(briefs))


# ==========================================================================
# item
# ==========================================================================

def _artifact_link(job: _Job, asked: tracker_jobs.ItemQuestion) -> str:
    """The address of the committed artifact at the question's revision, in
    the project its push address names, read as the pass job reads that
    address (`_place`) and beneath the web root of the GitLab it names; ""
    where the address names no project."""
    if not asked.push_address:
        return ""
    place = _place(job, {"remote_url": asked.push_address})
    if place is None or not place.host:
        return ""
    root = job.web_root(place.host, asked.push_address)
    return (f"{tracker_jobs.link_scheme(asked.push_address)}://{place.host}{root}/"
            f"{place.named}/-/blob/{quote(asked.revision, safe='')}/"
            f"{quote(asked.path, safe='/')}")


def _item(job: _Job, question: bytes) -> None:
    """One half of the item question: the document, or the status.

    A document is published by the size rule (`tracker_jobs.fitted_body`):
    the full projection where the description then fits `BODY_LIMIT`,
    otherwise the shortened copy linked to the committed artifact, otherwise
    nothing.
    """
    asked = tracker_jobs.read_item_question(job, question)
    key, story_id, status = asked.key, asked.story_id, asked.status
    found: list = []

    def where_and_issue(unknown: str) -> tuple[Where, dict]:
        if not found:
            where = job.where(key)
            if where is None:
                job.fail(f"the item {key} is not an issue reference ({REFERENCE_FORMS}), "
                         f"so {unknown}")
            found.append((where, job.issue(where, f"the item {key} could not be read, "
                                                  f"so {unknown}")))
        return found[0]

    if asked.document:
        where, issue = where_and_issue("nothing was published onto it")
        updated = tracker_jobs.fitted_body(job, str(issue.get("description") or ""),
                                           asked, BODY_LIMIT,
                                           lambda: _artifact_link(job, asked))
        edited = job.write("PUT", where.endpoint, {"description": updated}, host=where.host)
        if edited.returncode != 0:
            job.fail(f"the item {key} could not be updated, so {story_id} was not "
                     f"published onto it{said(edited)}")
        return

    column = tracker_jobs.moment_column(job, status, key)
    scope = job.settings["status_scope"]
    if not scope:
        return
    where, issue = where_and_issue(f"it was not moved to {column}")
    label = scoped(scope, column)
    held = _labels(issue)
    stale = [one for one in held if scope_of(one) == scope and one != label]
    if not stale and label in held:
        return
    change = {"add_labels": label}
    if stale:
        change["remove_labels"] = ",".join(stale)
    moved = job.write("PUT", where.endpoint, change, host=where.host)
    if moved.returncode != 0:
        job.fail(f"the item {key} could not be moved to {column}{said(moved)}")


# ==========================================================================
# pass and lookup
# ==========================================================================

@dataclass(frozen=True)
class Place:
    """Where a pass is posted or looked for: the host (empty for glab's own),
    the project's segment of an API path and the project as a reader names it;
    and, where the host came from a push address ssh gave no answer for, why,
    naming the host used, as a clause a failed post and a lookup that finds no
    pass end with."""

    host: str
    project: str
    named: str
    ssh_said: str = ""


def _is_project_path(path: str) -> bool:
    """Whether `path` can be a GitLab project's full path: a namespace and a
    name, nested groups included, as a push address names one."""
    parts = path.split("/")
    return len(parts) >= 2 and all(parts)


def _is_project(project: str) -> bool:
    """Whether `project` can name a GitLab project: a numeric id, or a full
    path of a namespace and a name, nested groups included."""
    return project.isdigit() or _is_project_path(project)


def _pushed_to(job: _Job, url: str, server: str, path: str) -> str:
    """The project a push address names, `server` being the server the pass
    is posted on or looked for on, as `_place` decided it. Over HTTPS its
    path is a web address's, read beneath the web root of the GitLab on that
    server as `where` reads an issue's address, so a GitLab under a sub-path
    is read past it; over SSH it carries no web root, and its path is the
    project's as it is. A failure names the HTTPS address as it was handed
    over; a user name, password or token kept there is never printed,
    because `tracker_jobs.run` removes the user information from every line
    a job prints on stderr."""
    if not path or not _WEB_ADDRESS.match(url):
        return path
    return job.beneath_root(url, server, f"/{path}")[1:]


def _place(job: _Job, question: dict) -> Place | None:
    """Where a pass is posted, or looked for, as the question and the
    configuration say.

    The project is the question's `repo`; otherwise, where the question
    carries a push address, the project that address names, nested groups
    included, so a pass a completed run hands over lands in the project the
    push landed in; otherwise the configured project; otherwise the project
    glab resolves from the target's git remote. A push address with which
    git would reach no server — a local or relative path, a drive path, a
    `file://` address whatever host it names, or one handing the push to a
    helper program — or whose path no project could have, gives no place,
    and neither does a `repo` no project could have — each decided before
    anything is started.

    The host is the question's `host`, else the configured host, else the
    server the push address reaches, read through ssh for an address git
    reaches over SSH (`tracker_jobs.server_of_url`), with `SSH_PORT_443_SERVERS`
    read as gitlab.com however that server was read, and without the port an
    address writes; ssh is asked nothing where the question or the
    configuration names a host. Empty leaves the host to glab.

    Only once the host is decided is an HTTPS push address's path read
    beneath the web root of the GitLab on that host (`_pushed_to`), which is
    read for it then and only then, so the root comes from the GitLab the
    pass is posted on or looked for on, and a GitLab under a sub-path is read
    past it; an SSH one's path is the project's as it is, a slash after the
    colon or not. What lies beneath the root that no project could have gives
    no place.
    """
    url = tracker_jobs.text(question.get("remote_url"))
    project = tracker_jobs.text(question.get("repo"))
    url_path = ""
    if not project and url:
        url_host, url_path = tracker_jobs.repository_of_url(url)
        if not url_host or not _is_project_path(url_path):
            return None
    elif not project:
        project = job.settings["project"].strip()
    if project and not _is_project(project):
        return None
    server = tracker_jobs.Server(tracker_jobs.text(question.get("host")) or job.host)
    if not server.host and url:
        server = tracker_jobs.server_of_url(job, url, SSH_PORT_443_SERVERS)
    if url_path:
        project = _pushed_to(job, url, server.host, url_path)
        if not _is_project_path(project):
            return None
    if not project:
        job.host = server.host
        return Place(server.host, job.project(), "the project the target's git remote names",
                     server.said)
    return Place(server.host, _segment(project), project, server.said)


def _pass(job: _Job, question: bytes) -> None:
    asked = tracker_jobs.read_pass_question(job, question)
    place = _place(job, asked.document)
    if place is None:
        job.fail("the question names no project a status could be posted in, so no "
                 f"pass was recorded on {asked.commit}")
    posted = job.write("POST", f"projects/{place.project}/statuses/{asked.commit}",
                       {"state": "success", "name": PASS_CONTEXT,
                        "description": tracker_jobs.pass_text(asked.tree, asked.runner)},
                       host=place.host)
    if posted.returncode != 0:
        job.fail(f"the pass could not be posted on {asked.commit} in {place.named}"
                 f"{said(posted)}{place.ssh_said}")


def _trusted(job: _Job, place: Place, author: dict, known: dict) -> bool:
    """Whether a pass's author is trusted: named in `trusted_accounts`, letter
    case ignored (`tracker_jobs.same_name`), or a member of the project,
    directly or inherited, at the minimum role or above.

    A project or group access token posts as a bot user who is a member at the
    token's role, so its passes are trusted by the same rule. Membership is
    asked of the member list filtered by the author, which answers empty for a
    non-member rather than failing; a list that cannot be read leaves the
    author untrusted, said.

    That list, `members/all`, also counts a member whose role comes through a
    group shared with the project, wherever GitLab lists such a member to the
    account doing the reading: where the shared group is public, where that
    account belongs to it, or where that account is itself a member of the
    project, which GitLab has done by default since 17.0. A project access
    token's account is always a member of the project, so read with one, such
    a maintainer is trusted on GitLab 17.0 and later. Otherwise, and on an
    earlier version where the group is private, GitLab does not list them, so
    their passes are not trusted, and CI runs the suite, unless they are named
    in `trusted_accounts`.
    """
    username = str(author.get("username") or "")
    if any(tracker_jobs.same_name(username, one)
           for one in job.settings["trusted_accounts"]):
        return True
    user = str(author.get("id") or "")
    if not user.isdigit():
        return False
    if user not in known:
        asked = urlencode({"user_ids": user})
        read = job.get(f"projects/{place.project}/members/all?{asked}", host=place.host)
        members = parsed(read.stdout) if read.returncode == 0 else None
        if not isinstance(members, list):
            job.say(f"the membership of {username or user} in {place.named} could not be "
                    f"read, so the passes they posted are not trusted{said(read)}")
            known[user] = False
        else:
            levels = [int(one.get("access_level") or 0) for one in members
                      if isinstance(one, dict) and str(one.get("id")) == user
                      and str(one.get("access_level") or "0").isdigit()]
            minimum = ROLES[job.settings["trusted_minimum_role"]]
            known[user] = max(levels, default=0) >= minimum
    return known[user]


def _lookup(job: _Job, question: bytes) -> str:
    asked = tracker_jobs.read_lookup_question(job, question)
    place = _place(job, asked.document)
    if place is None:
        job.fail("the question names no project to look for a pass in")
    known: dict = {}
    unread: list[tuple[str, str]] = []
    for commit in asked.commits:
        statuses, why = job.pages(
            f"projects/{place.project}/repository/commits/{commit}/statuses",
            {"name": PASS_CONTEXT, "all": "true"}, host=place.host)
        if statuses is None:
            unread.append((commit, why))
            continue
        for status in statuses:
            if not isinstance(status, dict):
                continue
            author = status.get("author") if isinstance(status.get("author"), dict) else {}
            if (status.get("name") == PASS_CONTEXT
                    and status.get("status") == "success"
                    and tracker_jobs.pass_names(str(status.get("description") or ""),
                                                asked.tree, asked.prefix)
                    and _trusted(job, place, author, known)):
                return tracker_jobs.found_pass(
                    commit, author.get("username"), status.get("description"),
                    status.get("created_at"), status.get("target_url"))
    tracker_jobs.no_pass(job, asked.tree, place.named, unread, place.ssh_said)


# ==========================================================================
# setup
# ==========================================================================

def _from_settings(job: _Job, asked) -> list:
    """What the settings say is still needed."""
    settings = job.settings
    needed = []
    if not settings["status_scope"]:
        needed.append(tracker_jobs.Needed(
            "no status labels (status_scope is empty)",
            "a story's issue is never moved across a board and a filed brief lands in "
            "no column",
            f"the tracker block's status_scope in {CONFIG_WHERE}: the scope of the "
            "labels a board's lists are made from, such as status"))
    needed += tracker_jobs.routing_needs(settings, CONFIG_WHERE)
    for part in tracker_jobs.CLASSIFICATION:
        name = f"{part}_scope"
        if not settings[name]:
            held = ("its kind label" if part == "category"
                    else "a hidden marker in the issue's text")
            needed.append(tracker_jobs.Needed(
                f"{name} is empty",
                f"a brief's {part} is held in {held} rather than a scoped label, so no "
                "board list or label filter shows it",
                f"the tracker block's {name} in {CONFIG_WHERE}: the scope its label is "
                "written under"))
    return needed


def _live(job: _Job, asked, needed: list, unchecked: list) -> None:
    """Every configured column whose status label has no list on any of the
    project's own boards. A group's boards are not read, so an item says what
    was read rather than that no board anywhere has the list."""
    scope = job.settings["status_scope"]
    if not scope:
        return
    boards, why = job.pages(f"projects/{job.project()}/boards", {})
    if boards is None:
        unchecked.append(tracker_jobs.Unchecked(
            "the project's boards", f"they could not be read{why}"))
        return
    listed = {str(one["label"].get("name") or "")
              for board in boards if isinstance(board, dict)
              for one in board.get("lists") or []
              if isinstance(one, dict) and isinstance(one.get("label"), dict)}
    for column in tracker_jobs.configured_columns(job.settings):
        label = scoped(scope, column)
        if label not in listed:
            needed.append(tracker_jobs.Needed(
                f"no board of the project has a list for {label}",
                f"an issue moved to {column} is shown in no list on the project's boards",
                f"a board of the project: add a list for the label {label}"))


def _setup(job: _Job, question: bytes) -> str:
    return tracker_jobs.setup(job, question, from_settings=_from_settings, live=_live)


# ==========================================================================
# close
# ==========================================================================

def _close(job: _Job, question: bytes) -> str:
    def endpoint(number: str) -> str:
        return f"projects/{job.project()}/issues/{number}"

    def is_open(number: str) -> bool:
        read = job.get(endpoint(number))
        document = parsed(read.stdout) if read.returncode == 0 else None
        state = document.get("state") if isinstance(document, dict) else None
        if not isinstance(state, str) or not state:
            job.fail(f"the state of issue #{number} could not be read, so nothing "
                     f"establishes whether it is still open{said(read)}")
        return state == "opened"

    def close(number: str) -> None:
        closed = job.write("PUT", endpoint(number), {"state_event": "close"})
        if closed.returncode != 0:
            job.fail(f"closing issue #{number} was refused"
                     f"{tracker_jobs.said_or_printed(closed)}")

    return tracker_jobs.close_brief(job, question, is_open=is_open, close=close,
                                    home=HOME)


# ==========================================================================
# status
# ==========================================================================

def _status(job: _Job, question: bytes) -> str:
    """Which moments the issue's status label stands for and which stories'
    copies its description carries, read without writing.

    The issue is read once, asked again as every read is, wherever its key
    names it (`where`). Its state says whether it is closed, and its
    description names the copies, answered with a board and without one.
    Where `status_scope` is empty no board is configured and none is answered;
    otherwise its column is the value of its one label in that scope, none
    where it carries none, and every value joined where it carries several,
    which stands for no single moment. An issue that cannot be read fails the
    job: a column that cannot be read is not an empty one.
    """
    key = tracker_jobs.read_status_question(job, question)
    unknown = "its column is not known"
    where = job.where(key)
    if where is None:
        job.fail(f"the item {key} is not an issue reference ({REFERENCE_FORMS}), so "
                 f"{unknown}")
    issue = job.issue(where, f"the item {key} could not be read, so {unknown}")
    state = issue.get("state")
    if not isinstance(state, str) or not state:
        job.fail(f"the item {key} answered no state, so {unknown}")
    closed = state != "opened"
    body = str(issue.get("description") or "")
    scope = job.settings["status_scope"]
    if not scope:
        return tracker_jobs.status_answer(job, "", closed=closed, board=False, body=body)
    held = [one[len(scoped(scope, "")):] for one in _labels(issue)
            if scope_of(one) == scope]
    return tracker_jobs.status_answer(job, ", ".join(held), closed=closed, board=True,
                                      body=body)


# ==========================================================================
# the runner
# ==========================================================================

def run_job(job: str, question: bytes, settings: dict, *, timeout: float,
            cwd: str | None = None, env: dict | None = None,
            stdout_limit=None, stderr_limit=None,
            declared: tracker.Declared | None = None) -> tracker.Outcome:
    """Carry out one job as a command would: an exit status, stdout and stderr.
    `declared` is what is declared of the values a brief's parts may hold, the
    harness's own lists where none is handed over."""
    return tracker_jobs.run(
        job, question, lambda: _Job(settings, timeout, cwd, env, declared),
        {tracker.SYNC: _sync, tracker.QUERY: _query, tracker.ITEM: _item,
         tracker.PASS: _pass, tracker.LOOKUP: _lookup, tracker.SETUP: _setup,
         tracker.CLOSE: _close, tracker.STATUS: _status},
        stdout_limit=stdout_limit, stderr_limit=stderr_limit)


ADAPTER = adapters.Adapter(name=NAME, settings=SETTINGS, runner=run_job,
                           summary=SUMMARY)
