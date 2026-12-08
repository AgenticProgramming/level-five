"""The GitHub tracker adapter: every job the harness asks of a tracker, in process.

It files a brief as an issue, answers what is filed and fetches one brief,
publishes a planned story onto an item and moves its Status, records a passing
suite run as a commit status and looks one up. It reaches GitHub only through
`gh`, started through `run_gh`, the one seam a test replaces. The one other
program it starts is ssh, through `tracker_jobs.run_ssh`, and only where a
pass's server comes from a push address git reaches over SSH: ssh is asked
which server that address's host stands for, as gh itself asks it, so a
nickname from the developer's SSH settings reaches the real server, and
`SSH_PORT_443_SERVERS` reads GitHub's server for SSH over port 443 as
github.com, whether ssh named it or the address did. Where ssh gives no
answer the host is used as written, or github.com where the host is that
port-443 server, and a pass that then fails, or a lookup that then finds no
pass, says why beside gh's own words. A push address with which git would
reach no server — a path on this machine, a drive path, a `file://` address
or one handing the push to a helper program — names no repository, and is
refused before anything is started. It writes the
markers the issues have always carried (`l5-sync-key: `, `l5-path: `,
`l5-payload: `, and the `l5-story-begin`/`l5-story-end` regions), so an issue
filed by an earlier command and one filed by this adapter are one body of issues.

What every tracker adapter's jobs share — the markers and the composing and
reading of a filed body, the choice of the issue filed under a key among those
a search answered, the reading of each job's question, the routing of a
new item's column, the mapping of a moment to its column, the projection
region, the pass text, the reading of a remote URL, the frame a job runs in
and the settings both adapters declare alike — is `tracker_jobs`, which the
GitLab adapter uses too. What is here is what is about GitHub.

A refused read is asked again and a refused write is not: every call that only
asks something is repeated up to `read_attempts` times on a non-zero exit,
while creating an issue or a label, editing an issue or a board field, adding
an item to a board and adding a dependency each make exactly one attempt.

An issue body is never put on gh's command line; create and edit hand it over
on stdin with `--body-file -`. An item's board field values are read whole,
paging through them until none remain; a page that cannot be read is a failure
to know, never an empty item. One rule matches a configured field name to the
board's, for reading and writing alike: spaces removed and case ignored, while
option names stay verbatim.

Each job answers as a command would: an exit status and what it printed. A job
that runs past its bound answers as a command killed at it.
"""
from __future__ import annotations

import json
import os
import re
import time

import adapters
import launching
import process_tree
import tracker
import tracker_jobs
# Named here as well for the callers and tests that reach them through this
# adapter; each is declared once, in tracker_jobs.
from tracker_jobs import (  # noqa: F401
    ERROR_TAIL_LENGTH,
    JOB_NAMES,
    KEY_MARKER_PREFIX,
    PASS_CONTEXT,
    PATH_MARKER_PREFIX,
    PAYLOAD_MARKER_PREFIX,
    TRANSIENT,
    pass_text,
    recorded_payload,
    repository_of_url,
)
from tracker_jobs import ToolResult as GhResult  # what one gh call answered

NAME = "github"

#: GitHub's own server, which gh reaches without being named a host.
GITHUB_SERVER = "github.com"

#: GitHub's server for SSH over port 443, and the main server it stands for,
#: a setup GitHub documents ("Using SSH over the HTTPS port"). gh reads the
#: first as the second for its own commands, and so does the reading of a
#: push address's server, whichever way that server was read.
SSH_PORT_443_SERVERS = {"ssh.github.com": GITHUB_SERVER}

CATEGORY_LABEL_COLOR = "ededed"
#: The most labels the filing's read of the repository's labels asks for; a
#: page holding this many without the filing label is a failure to know.
LABEL_READ_LIMIT = 1000

#: The most results one GitHub issue search answers, however many are asked
#: for: GitHub documents that its search "provides up to 1,000 results for each
#: search" (REST API, "Search", About search). A page cut at this cap holds
#: fewer issues than a larger search_limit, so it would read as complete;
#: search_limit is therefore refused above it when the configuration is read.
SEARCH_RESULT_CAP = 1000

#: The setting bounding how many issues one search reads, named here for the
#: failures that tell a developer to raise it.
SEARCH_LIMIT = "search_limit"

_T = adapters.TEXT
SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("project", _T, "", "The project board's number or URL; empty means no board."),
    adapters.Setting("project_owner", _T, "@me", "Who owns the project board."),
    adapters.Setting("status_field", _T, "Status", "The board's Status field, by name."),
    *tracker_jobs.FILING_SETTINGS,
    *tracker_jobs.ROUTING_SETTINGS,
    adapters.Setting("category_field", _T, "", "The board field a brief's category is written to."),
    adapters.Setting("severity_field", _T, "", "The board field a brief's severity is written to."),
    adapters.Setting("confidence_field", _T, "", "The board field a brief's confidence is written to."),
    adapters.Setting("effort_field", _T, "", "The board field a brief's effort is written to."),
    adapters.Setting("workflow_field", _T, "", "The board field a brief's workflow is written to."),
    adapters.Setting("area_field", _T, "", "The board field a brief's area is written to."),
    *tracker_jobs.MOMENT_SETTINGS,
    adapters.Setting("trusted_accounts", adapters.TEXT_LIST, (),
                     "Accounts whose pass is trusted beside the owner and github-actions[bot]."),
    adapters.Setting(SEARCH_LIMIT, adapters.POSITIVE_INTEGER, 500,
                     "How many issues one search may return.",
                     maximum=SEARCH_RESULT_CAP,
                     maximum_reason=(f"GitHub's issue search returns at most "
                                     f"{SEARCH_RESULT_CAP} results, so a page cut there "
                                     "would read as complete")),
    # GitHub's issue search reads OR as a union: measured on 2026-12-02 against
    # this repository, two path markers matching 11 issues each, 2 of them in
    # common, answered 20 together.
    adapters.Setting("search_batch", adapters.POSITIVE_INTEGER, 20,
                     "How many path markers one search carries."),
    *tracker_jobs.READ_SETTINGS,
)


# --- the one service seam ------------------------------------------------

def run_gh(args: list[str], *, input: bytes | None = None, timeout: float,
           cwd=None, env=None) -> GhResult:
    """Run gh once with `args` under `timeout`. Every gh call goes through here."""
    try:
        argv = list(launching.gh_command(environ=env if env is not None else os.environ))
        argv += list(args)
        run = process_tree.run_bounded(argv, timeout, input=input, cwd=cwd, env=env)
    except OSError as error:
        return GhResult(None, "", f"gh could not be started: {error}", False)
    return GhResult(run.returncode, process_tree.decoded(run.stdout),
                    process_tree.decoded(run.stderr), run.timed_out)


# --- small helpers -------------------------------------------------------

_said = tracker_jobs.said
_text = tracker_jobs.text
_json = tracker_jobs.parsed
_compact = tracker_jobs.compact


def same_field_name(left: str, right: str) -> bool:
    """The one rule that matches a configured field name to a board's."""
    return left.replace(" ", "").casefold() == right.replace(" ", "").casefold()


class _Job(tracker_jobs.Job):
    """One job's state, and what it knows of the board it moves items on."""

    def __init__(self, settings: dict, timeout: float, cwd, env):
        # The clock is this module's, read when the job starts, so a test
        # standing in for it here is the clock every pause is taken through.
        super().__init__(settings, timeout, cwd, env, clock=time)
        self.project_id = ""
        self.fields: dict | None = None
        self.item_values: dict | None = None
        self.item_id = ""

    def service(self, args: list[str], *, input: bytes | None, timeout: float) -> GhResult:
        return run_gh(args, input=input, timeout=timeout, cwd=self.cwd, env=self.env)

    def gh(self, args: list[str], *, input: bytes | None = None) -> GhResult:
        """One gh call, made once."""
        return self.call(args, input=input)

    # --- the board ---

    @property
    def project(self) -> str:
        return self.settings["project"]

    def project_args(self) -> list[str]:
        return [self.project, "--owner", self.settings["project_owner"]]

    def read_the_project(self) -> None:
        if self.fields is not None:
            return
        viewed = self.read(["project", "view", *self.project_args(), "--format", "json"])
        if viewed.returncode != 0:
            self.fail(f"project {self.project} could not be read, so none of its fields "
                      f"were set{_said(viewed)}")
        document = _json(viewed.stdout)
        project_id = document.get("id") if isinstance(document, dict) else None
        if not project_id:
            self.fail(f"project {self.project} named no id")
        listed = self.read(["project", "field-list", *self.project_args(), "--format", "json"])
        if listed.returncode != 0:
            self.fail(f"the fields of project {self.project} could not be read{_said(listed)}")
        fields = _json(listed.stdout)
        if not isinstance(fields, dict):
            self.fail(f"project {self.project} named no fields")
        self.project_id = str(project_id)
        self.fields = fields

    def field_id_for(self, name: str) -> str:
        for field in (self.fields or {}).get("fields") or []:
            if isinstance(field, dict) and same_field_name(str(field.get("name", "")), name):
                return str(field.get("id") or "")
        return ""

    def option_id_for(self, name: str, option: str) -> str:
        for field in (self.fields or {}).get("fields") or []:
            if isinstance(field, dict) and same_field_name(str(field.get("name", "")), name):
                for one in field.get("options") or []:
                    if isinstance(one, dict) and one.get("name") == option and one.get("id"):
                        return str(one["id"])
        return ""

    def read_the_item(self) -> None:
        """The item's single-select values, every page of them."""
        if self.item_values is not None:
            return
        unknown = (f"the field values of item {self.item_id} in project {self.project} "
                   "could not be read, so its fields are unknown")
        query = """
    query($item: ID!, $after: String) {
      node(id: $item) {
        ... on ProjectV2Item {
          fieldValues(first: 100, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes {
              ... on ProjectV2ItemFieldSingleSelectValue {
                name
                field { ... on ProjectV2FieldCommon { name } }
              }
            }
          }
        }
      }
    }"""
        values: dict = {}
        cursor = ""
        seen = set()
        while True:
            args = ["api", "graphql", "-f", f"item={self.item_id}"]
            if cursor:
                args += ["-f", f"after={cursor}"]
            args += ["-f", f"query={query}"]
            answered = self.read(args)
            if answered.returncode != 0:
                self.fail(f"{unknown}{_said(answered)}")
            document = _json(answered.stdout)
            try:
                connection = document["data"]["node"]["fieldValues"]
                nodes = connection["nodes"]
            except (TypeError, KeyError):
                self.fail(unknown)
            if not isinstance(nodes, list):
                self.fail(unknown)
            for node in nodes:
                if (isinstance(node, dict) and node.get("name") is not None
                        and isinstance(node.get("field"), dict)
                        and node["field"].get("name") is not None):
                    values[str(node["field"]["name"])] = str(node["name"])
            info = connection.get("pageInfo") if isinstance(connection, dict) else None
            if not (isinstance(info, dict) and info.get("hasNextPage")):
                break
            cursor = info.get("endCursor") or ""
            if not cursor or cursor in seen:
                self.fail(unknown)
            seen.add(cursor)
        self.item_values = dict(sorted(values.items()))

    def board_value(self, name: str) -> str:
        for key, value in (self.item_values or {}).items():
            if same_field_name(key, name):
                return value
        return ""

    def add_to_board(self, url: str) -> GhResult:
        return self.gh(["project", "item-add", *self.project_args(),
                        "--url", url, "--format", "json"])

    def edit_item(self, field_id: str, option_id: str) -> GhResult:
        return self.gh(["project", "item-edit", "--id", self.item_id,
                        "--project-id", self.project_id, "--field-id", field_id,
                        "--single-select-option-id", option_id])


# ==========================================================================
# sync
# ==========================================================================

def _raise_the_limit(limit: int) -> str:
    """What changes a search page that fills: raising `SEARCH_LIMIT` while it
    is below `SEARCH_RESULT_CAP`, naming both, and at the cap, nothing — it
    cannot be raised further. The one composition of that remedy, for the
    key search and the dedupe search alike."""
    if limit < SEARCH_RESULT_CAP:
        return (f"raising {SEARCH_LIMIT}, now {limit}, toward {SEARCH_RESULT_CAP}, the "
                "most GitHub's search answers, lets the page hold more")
    return (f"{SEARCH_LIMIT} is {limit}, the most GitHub's search answers, so it cannot "
            "be raised further")


def _filed_under(job: _Job, key: str, marker: str, searched: str) -> str:
    """The URL of the issue filed under `key`, or "" where none is.

    GitHub is searched for `marker`, the key's marker, as a quoted phrase, in
    issues of every state, and up to `search_limit` issues are read with each
    one's number, URL and body. The sync composes `marker` beside the key it
    chooses, so its own key and each alias are searched under the one key
    marker it writes. GitHub matches the phrase anywhere in an issue —
    its title, its comments, prose quoting the marker, a longer key's marker —
    so the issue filed under the key is chosen by the rule both adapters
    share, `tracker_jobs.issue_filed_under`: the lowest-numbered issue whose
    body carries the key's marker as a line of its own. The lowest number is
    taken rather than the first issue answered, because GitHub answers a
    search in its best-match order, which is neither the order issues were
    filed in nor the order they were updated in: measured on 2026-12-04
    against this repository, a search for one path marker answered issues
    643, 626, 635, 634 and 631, in that order, and another answered 33, 201,
    589, 593, 587, 34 and on.

    `searched` names the search in each failure, which leaves the entry
    pending with nothing written to the tracker: a search refused after its
    attempts, a page holding `search_limit` issues, which may have been cut
    short and may lack the earliest issue carrying the marker, an answer
    that is not a list of issues, an issue carrying the marker whose number
    could not be read, which may be the earliest, and an issue chosen under
    the key that names no URL, which would otherwise read as nothing filed.

    A full page gives the same answer on every later sync until it no longer
    fills, so its failure says so and says what changes it: raising
    `search_limit` while it is below `SEARCH_RESULT_CAP`, and at the cap,
    that it cannot be raised further (`_raise_the_limit`).
    """
    limit = int(job.settings[SEARCH_LIMIT])
    result = job.read(["issue", "list", "--search", f'"{marker}"', "--state", "all",
                       "--limit", str(limit), "--json", "number,url,body"])
    if result.returncode != 0:
        job.fail(f"{searched} failed, so nothing was created{_said(result)}")
    page = _json(result.stdout)
    if not isinstance(page, list) or not all(isinstance(one, dict) for one in page):
        job.fail(f"{searched} answered something that is not a list of issues, so whether "
                 "an issue is filed under it is not known and nothing was created"
                 f"{tracker_jobs.said_or_printed(result)}")
    if len(page) >= limit:
        job.fail(f"{searched} filled its page of {limit} and may be truncated, so whether "
                 "an issue is filed under it is not known and nothing was created"
                 f"{_said(result)}. That full page is what holds the entry: every later "
                 "sync meets the same page until it no longer fills, and "
                 f"{_raise_the_limit(limit)}")
    try:
        issue = tracker_jobs.issue_filed_under(page, key, body="body", number="number")
    except tracker_jobs.UnreadableNumber as unread:
        job.fail(f"{unread.words(searched)}{_said(result)}")
    if issue is None:
        return ""
    url = str(issue.get("url") or "").strip()
    if not url:
        job.fail(f"{searched} chose issue {issue.get('number')}, which carries its marker "
                 f"but named no URL, so nothing was created{_said(result)}")
    return url


def _set_board_field(job: _Job, field_name: str, value: str) -> None:
    if not field_name or not value:
        return
    job.read_the_item()
    if job.board_value(field_name):
        return
    job.read_the_project()
    field_id = job.field_id_for(field_name)
    if not field_id:
        job.say(f"project {job.project} has no field named {field_name}, "
                f"so {value} was not written there")
        return
    option_id = job.option_id_for(field_name, value)
    if not option_id:
        job.say(f"{field_name} in project {job.project} has no option named {value}, "
                "so it was not written there")
        return
    result = job.edit_item(field_id, option_id)
    if result.returncode != 0:
        job.fail(f"the item is on project {job.project} but its {field_name} could not "
                 f"be set to {value}{_said(result)}")


def _issue_id(job: _Job, reference: str) -> str:
    result = job.read(["issue", "view", reference, "--json", "id"])
    document = _json(result.stdout) if result.returncode == 0 else None
    node = document.get("id") if isinstance(document, dict) else None
    if not node:
        job.fail(f"the issue {reference} could not be resolved to an id, so it was not "
                 f"recorded as a blocker{_said(result)}")
    return str(node)


def _already_blocked_by(job: _Job, issue: str) -> set[str]:
    query = """
    query($issue: ID!, $after: String) {
      node(id: $issue) {
        ... on Issue {
          blockedBy(first: 100, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes { id }
          }
        }
      }
    }"""
    unknown = f"what {issue} is blocked by could not be read, so no blocker was recorded"
    found: set[str] = set()
    cursor = ""
    seen = set()
    while True:
        args = ["api", "graphql", "-f", f"issue={issue}"]
        if cursor:
            args += ["-f", f"after={cursor}"]
        args += ["-f", f"query={query}"]
        answered = job.read(args)
        if answered.returncode != 0:
            job.fail(f"{unknown}{_said(answered)}")
        document = _json(answered.stdout)
        try:
            connection = document["data"]["node"]["blockedBy"]
            nodes = connection["nodes"]
        except (TypeError, KeyError):
            job.fail(unknown)
        if not isinstance(nodes, list):
            job.fail(unknown)
        found.update(str(n["id"]) for n in nodes if isinstance(n, dict) and n.get("id"))
        info = connection.get("pageInfo")
        if not (isinstance(info, dict) and info.get("hasNextPage")):
            return found
        cursor = info.get("endCursor") or ""
        if not cursor or cursor in seen:
            job.fail(unknown)
        seen.add(cursor)


def _record_blockers(job: _Job, url: str, blockers: list[str]) -> None:
    issue = _issue_id(job, url)
    existing = _already_blocked_by(job, issue)
    mutation = ("mutation($issue: ID!, $blocking: ID!) { "
                "addBlockedBy(input: {issueId: $issue, blockingIssueId: $blocking}) "
                "{ clientMutationId } }")
    for reference in blockers:
        blocking = _issue_id(job, reference)
        if blocking in existing:
            continue
        added = job.gh(["api", "graphql", "-f", f"issue={issue}",
                        "-f", f"blocking={blocking}", "-f", f"query={mutation}"])
        if added.returncode != 0:
            job.fail(f"the issue is filed at {url} but {reference} could not be "
                     f"recorded as blocking it{_said(added)}")
        existing.add(blocking)


def _repository_holds_label(job: _Job, label: str) -> bool:
    """Whether the repository already holds `label`, its labels read whole.

    GitHub holds label names unique without regard to letter case, so each
    label the repository holds is compared with `label` as a whole name, case
    ignored; no search narrows the read, since one for `l5` also answers every
    `l5-<category>` label. A page holding `LABEL_READ_LIMIT` labels without
    `label` among them may have been cut short, so it is a failure to know
    rather than an answer that the label is absent.
    """
    result = job.read(["label", "list", "--json", "name",
                       "--limit", str(LABEL_READ_LIMIT)])
    labels = _json(result.stdout) if result.returncode == 0 else None
    if not isinstance(labels, list):
        job.fail(f"the repository's labels could not be read, so neither the label "
                 f"{label} nor the issue was created{_said(result)}")
    wanted = label.strip().casefold()
    if any(isinstance(one, dict) and str(one.get("name") or "").strip().casefold() == wanted
           for one in labels):
        return True
    if len(labels) >= LABEL_READ_LIMIT:
        job.fail(f"the repository holds at least {LABEL_READ_LIMIT} labels and {label} is "
                 f"not among the {LABEL_READ_LIMIT} read, so whether it holds {label} is "
                 "unknown and neither the label nor the issue was created")
    return False


def _sync(job: _Job, question: bytes) -> str:
    job.fail_code = TRANSIENT
    settings = job.settings
    entry = tracker_jobs.read_entry(job, question)
    # A malformed blockers list is refused here, before the tracker is asked
    # anything, with the terminal refusal rather than the transient answer.
    wanted = tracker_jobs.wanted_blockers(entry)
    key, title, body = entry.key, entry.title, entry.body
    category, severity, confidence, effort, workflow, area = (
        entry.classification[name] for name in tracker_jobs.CLASSIFICATION)
    status_option = entry.column

    existing = _filed_under(job, key, f"{KEY_MARKER_PREFIX}{key}", f"the search for {key}")
    if existing:
        url = existing
        job.made = url
    else:
        landed_on = ""
        for alias in entry.aliases:
            landed_on = _filed_under(job, alias, f"{KEY_MARKER_PREFIX}{alias}",
                                     f"the search for {alias}, a key {key} may already "
                                     "be filed under,")
            if landed_on:
                break
        if landed_on:
            return landed_on
        # gh refuses to create an issue naming a label the repository lacks, so
        # a read, asked again as every read is, finds out whether the
        # repository holds the filing label, and only where it does not is the
        # label created, as one write without --force. A filing label the
        # repository already holds is not written to at all and keeps the
        # colour and description the repository gave it. The category label
        # below is created with --force instead, because the harness fixes its
        # colour and description.
        if settings["label"] and not _repository_holds_label(job, settings["label"]):
            made = job.gh(["label", "create", settings["label"],
                           "--color", CATEGORY_LABEL_COLOR,
                           "--description", "filed by the l5 harness"])
            if made.returncode != 0:
                job.fail(f"the label {settings['label']} could not be created, so nothing "
                         f"was created{_said(made)}")
        created = job.gh(["issue", "create", "--title", title, "--body-file", "-",
                          "--label", settings["label"]], input=body.encode("utf-8"))
        if created.returncode != 0:
            job.fail(f"the issue could not be created{tracker_jobs.said_or_printed(created)}")
        urls = re.findall(r"https://\S+", created.stdout + "\n" + created.stderr)
        if not urls:
            job.fail("the issue was created but named no URL")
        url = urls[-1]
        # Recorded the moment it is known, so a transient answer from here
        # on names the issue the entry already has.
        job.made = url

    if category:
        label = f"{settings['category_label_prefix']}{category}"
        made = job.gh(["label", "create", label, "--color", CATEGORY_LABEL_COLOR,
                       "--description", f"l5 brief category: {category}", "--force"])
        if made.returncode != 0:
            job.fail(f"the issue is filed at {url} but the label {label} could not be "
                     f"created{_said(made)}")
        added = job.gh(["issue", "edit", url, "--add-label", label])
        if added.returncode != 0:
            job.fail(f"the issue is filed at {url} but the label {label} could not be "
                     f"added{_said(added)}")

    if job.project:
        added = job.add_to_board(url)
        if added.returncode != 0:
            job.fail(f"the issue was created at {url} but it could not be added to "
                     f"project {job.project}{_said(added)}")
        document = _json(added.stdout)
        job.item_id = str(document.get("id") or "") if isinstance(document, dict) else ""
        if not job.item_id:
            job.fail(f"the issue was added to project {job.project} but it named no item")
        status_field = settings["status_field"]
        if status_option:
            job.read_the_item()
            if not job.board_value(status_field):
                job.read_the_project()
                field_id = job.field_id_for(status_field)
                option_id = job.option_id_for(status_field, status_option)
                if not field_id:
                    job.fail(f"project {job.project} has no field named {status_field}")
                if not option_id:
                    job.fail(f"{status_field} in project {job.project} has no option "
                             f"named {status_option}")
                edited = job.edit_item(field_id, option_id)
                if edited.returncode != 0:
                    job.fail(f"the item is on project {job.project} but its {status_field} "
                             f"could not be set to {status_option}{_said(edited)}")
        for name, value in (("category_field", category), ("severity_field", severity),
                            ("confidence_field", confidence), ("effort_field", effort),
                            ("workflow_field", workflow), ("area_field", area)):
            _set_board_field(job, settings[name], value)

    if wanted:
        _record_blockers(job, url, wanted)
    return url


# ==========================================================================
# query
# ==========================================================================

def _search_issues(job: _Job, search: str) -> GhResult:
    return job.read(["issue", "list", "--search", search, "--state", "all",
                     "--limit", str(job.settings[SEARCH_LIMIT]),
                     "--json", "number,title,body,url,state,stateReason"])


def _page(result: GhResult):
    if result.returncode != 0:
        return None
    page = _json(result.stdout)
    return page if isinstance(page, list) else None


def _query_batch(job: _Job, batch: list[str], found: list) -> None:
    limit = int(job.settings[SEARCH_LIMIT])
    search = " OR ".join(f'"{PATH_MARKER_PREFIX}{one}"' for one in batch)
    job.say(f"searching for {len(batch)} path marker(s) in one search")
    result = _search_issues(job, search)
    page = _page(result)
    if page is None:
        job.say("the batched search failed or could not be counted, so it is re-asked "
                "one path at a time")
    elif len(page) >= limit:
        job.say(f"the batched search filled its page of {limit}, so it may be truncated "
                "and is re-asked one path at a time")
    else:
        found.extend(page)
        return
    for one in batch:
        marker = f"{PATH_MARKER_PREFIX}{one}"
        job.say(f"searching for {marker}")
        result = _search_issues(job, f'"{marker}"')
        if result.returncode != 0:
            job.fail(f"the search for {one} failed, so what is filed is not known"
                     f"{_said(result)}")
        page = _page(result)
        if page is None:
            job.fail(f"the page for {one} could not be counted, so what is filed is not known")
        if len(page) >= limit:
            job.fail(f"the page for {one} filled its limit of {limit} and may be truncated, "
                     "and there is no narrower search to fall back to, so what is filed "
                     f"is not known; {_raise_the_limit(limit)}")
        found.extend(page)


#: The repository a bare number names, as a fetch's failure says it.
HOME = "the repository a bare number names"


def _at_home(job: _Job, key: str, url: str, number: str) -> bool:
    """Whether the issue `key` named, whose address gh answered as `url`, is in
    the repository gh resolves a bare number against.

    That repository is asked of `gh browse --no-browser`, which prints its
    address. gh resolves it as it resolves the bare number an issue command is
    handed: `browse` takes the same `--repo` override, and `GH_REPO` with it,
    and the same default repository of the clone, so whatever gh honours for a
    bare number it honours here, where `gh repo view` takes no `--repo`. It is
    one read more, asked again as every read is, and made only for a key that
    is not a number. The issue's repository is its address less its
    `/issues/<number>`, and the two are compared with case ignored, as GitHub
    ignores it in an owner's and a repository's names.

    browse prints the repository as the clone's remote names it, which is
    the name it had when the clone was made, while gh answers an issue's
    address under the repository's current name. So where the two differ,
    `gh repo view` is asked for the current address of the repository browse
    printed, named by that address, and the issue's repository is compared
    with that: a home renamed or moved since keeps its issues' numbers. That
    read is made only where the names differ — for an issue genuinely
    elsewhere, or a home under a former name — and is asked again as every
    read is; where it is refused after its attempts, or answers no address,
    whether the issue is at home cannot be established and the fetch fails.
    """
    read = job.read(["browse", "--no-browser"])
    home = read.stdout.strip().rstrip("/") if read.returncode == 0 else ""
    if not home:
        tracker_jobs.uncompared(job, key, HOME,
                                f"; that repository could not be read{_said(read)}")
    tail = f"/issues/{number}"
    if not url.casefold().endswith(tail):
        tracker_jobs.uncompared(job, key, HOME,
                                "; gh answered no address naming the issue's repository")
    repository = url[:-len(tail)].casefold()
    if repository == home.casefold():
        return True
    viewed = job.read(["repo", "view", home, "--json", "url"])
    document = _json(viewed.stdout) if viewed.returncode == 0 else None
    current = document.get("url") if isinstance(document, dict) else None
    current = current.strip().rstrip("/") if isinstance(current, str) else ""
    if not current:
        tracker_jobs.uncompared(job, key, HOME,
                                f"; the current address of {home}, the repository's address "
                                f"as gh names it, could not be read{_said(viewed)}")
    return repository == current.casefold()


def _fetch(job: _Job, key: str) -> str:
    """The brief recorded on the issue `key` names, under the key
    `tracker_jobs.fetched` decides: the issue's number where it is in the
    repository a bare number resolves to (`_at_home`), and its address, as gh
    answers it, otherwise."""
    result = job.read(["issue", "view", key, "--json", "body,number,url"])
    document = _json(result.stdout) if result.returncode == 0 else None
    if not isinstance(document, dict):
        job.fail(f"the item {key} could not be read, so its brief is not known{_said(result)}")
    number, url = str(document.get("number")), str(document.get("url") or "")
    return tracker_jobs.fetched(job, key, number, str(document.get("body") or ""),
                                address=url, is_home=lambda: _at_home(job, key, url, number),
                                home=HOME)


def _item_of(issue: dict, asked) -> dict:
    url = issue.get("url")
    return tracker_jobs.filed_item(url if url else str(issue.get("number")),
                                   str(issue.get("title") or ""),
                                   str(issue.get("body") or ""), asked)


def _query(job: _Job, question: bytes) -> str:
    asked = tracker_jobs.read_query(question)
    if asked.key:
        return _fetch(job, asked.key)
    paths = list(asked.paths)
    if not paths:
        return tracker_jobs.NO_ITEMS
    size = int(job.settings["search_batch"])
    found: list = []
    for start in range(0, len(paths), size):
        _query_batch(job, paths[start:start + size], found)
    wanted = {}
    for issue in found:
        if not isinstance(issue, dict):
            continue
        if issue.get("state") == "OPEN" or issue.get("stateReason") == "NOT_PLANNED":
            wanted.setdefault(str(issue.get("url") or ""), issue)
    items = [_item_of(wanted[url], asked.asked) for url in sorted(wanted)]
    # The search matches a marker anywhere in an issue, its comments and a
    # longer path's marker among them, so an issue is reported only where its
    # body carries the marker of an asked path, which is an asked path the
    # item is attributed.
    items = [item for item in items if any(item["paths"])]
    return tracker_jobs.items_answer(items)


# ==========================================================================
# item
# ==========================================================================

def _item(job: _Job, question: bytes) -> None:
    settings = job.settings
    asked = tracker_jobs.read_item_question(job, question)
    key, story_id, status = asked.key, asked.story_id, asked.status

    if asked.document:
        read = job.read(["issue", "view", key, "--json", "body", "--jq", ".body // \"\""])
        if read.returncode != 0:
            job.fail(f"the item {key} could not be read, so nothing was published onto it"
                     f"{_said(read)}")
        updated = tracker_jobs.with_projection(read.stdout, story_id, asked.document)
        edited = job.gh(["issue", "edit", key, "--body-file", "-"], input=updated.encode("utf-8"))
        if edited.returncode != 0:
            job.fail(f"the item {key} could not be updated, so {story_id} was not "
                     f"published onto it{_said(edited)}")

    option = tracker_jobs.moment_column(job, status, key) if status else ""

    if status and job.project:
        field_name = settings["status_field"]
        viewed = job.read(["issue", "view", key, "--json", "url", "--jq", ".url // \"\""])
        url = viewed.stdout.strip()
        if viewed.returncode != 0:
            job.fail(f"the item {key} could not be read, so it was not moved to {option}"
                     f"{_said(viewed)}")
        if not url:
            job.fail(f"the item {key} named no URL, so it was not moved to {option}")
        added = job.add_to_board(url)
        if added.returncode != 0:
            job.fail(f"{key} could not be added to project {job.project}, so it was not "
                     f"moved to {option}{_said(added)}")
        parsed = _json(added.stdout)
        job.item_id = str(parsed.get("id") or "") if isinstance(parsed, dict) else ""
        if not job.item_id:
            job.fail(f"project {job.project} named no item for {key}, so it was not "
                     f"moved to {option}")
        job.read_the_project()
        field_id = job.field_id_for(field_name)
        if not field_id:
            job.fail(f"project {job.project} has no field named {field_name}, so {key} "
                     f"was not moved to {option}")
        option_id = job.option_id_for(field_name, option)
        if not option_id:
            job.fail(f"{field_name} in project {job.project} has no option named "
                     f"{option}, so {key} was not moved")
        moved = job.edit_item(field_id, option_id)
        if moved.returncode != 0:
            job.fail(f"the item is on project {job.project} but its {field_name} could "
                     f"not be set to {option}{_said(moved)}")


# ==========================================================================
# pass and lookup
# ==========================================================================

def _is_repository(repo: str) -> bool:
    """Whether `repo` can name a GitHub repository: an owner and a name."""
    return repo.count("/") == 1 and not repo.startswith("/") and not repo.endswith("/")


def _repository(job: _Job, question: dict) -> tuple[tracker_jobs.Server, str] | None:
    """The server and the repository a pass is posted in or looked for in.

    The question's `repo` on its `host`; otherwise the repository its push
    address names, on the server that address reaches, read through ssh for
    an address git reaches over SSH, with `SSH_PORT_443_SERVERS` read as
    github.com however that server was read. None where neither names a
    repository, as a push address with which git would reach no server
    names none, decided before ssh is asked anything.
    """
    repo = _text(question.get("repo"))
    if repo:
        return ((tracker_jobs.Server(_text(question.get("host"))), repo)
                if _is_repository(repo) else None)
    url = _text(question.get("remote_url"))
    if not url:
        return None
    _, repo = repository_of_url(url)
    if not repo or not _is_repository(repo):
        return None
    return tracker_jobs.server_of_url(job, url, SSH_PORT_443_SERVERS), repo


def _api(host: str, args: list[str]) -> list[str]:
    if host and host != GITHUB_SERVER:
        return ["api", "--hostname", host, *args]
    return ["api", *args]


def _pass(job: _Job, question: bytes) -> None:
    asked = tracker_jobs.read_pass_question(job, question)
    commit, tree, runner = asked.commit, asked.tree, asked.runner
    where = _repository(job, asked.document)
    if where is None:
        job.fail("the question names no repository a status could be posted in, so no "
                 f"pass was recorded on {commit}")
    server, repo = where
    posted = job.gh(_api(server.host, ["--method", "POST", f"repos/{repo}/statuses/{commit}",
                                       "-f", "state=success", "-f", f"context={PASS_CONTEXT}",
                                       "-f", f"description={pass_text(tree, runner)}"]))
    if posted.returncode != 0:
        job.fail(f"the pass could not be posted on {commit} in {repo}{_said(posted)}"
                 f"{server.said}")


def _statuses(text: str) -> list | None:
    """Every status in paginated output: a run of JSON arrays, flattened."""
    decoder, at, found = json.JSONDecoder(), 0, []
    text = text.strip()
    while at < len(text):
        try:
            value, at = decoder.raw_decode(text, at)
        except ValueError:
            return None
        if isinstance(value, list):
            found.extend(value)
        while at < len(text) and text[at].isspace():
            at += 1
    return found


def _lookup(job: _Job, question: bytes) -> str:
    asked = tracker_jobs.read_lookup_question(job, question)
    tree, prefix = asked.tree, asked.prefix
    where = _repository(job, asked.document)
    if where is None:
        job.fail("the question names no repository to look for a pass in")
    server, repo = where
    host = server.host
    owner = repo.split("/")[0]
    trusted = {owner, "github-actions[bot]", *job.settings["trusted_accounts"]}
    unread: list[tuple[str, str]] = []
    for commit in asked.commits:
        result = job.read(_api(host, ["--paginate",
                                      f"repos/{repo}/commits/{commit}/statuses?per_page=100"]))
        statuses = _statuses(result.stdout) if result.returncode == 0 else None
        if statuses is None:
            unread.append((commit, _said(result)))
            continue
        for status in statuses:
            if not isinstance(status, dict):
                continue
            creator = status.get("creator") if isinstance(status.get("creator"), dict) else {}
            if (f"/repos/{repo}/statuses/" in str(status.get("url") or "")
                    and status.get("context") == PASS_CONTEXT
                    and status.get("state") == "success"
                    and (creator.get("login") or "") in trusted
                    and tracker_jobs.pass_names(str(status.get("description") or ""),
                                                tree, prefix)):
                return tracker_jobs.found_pass(
                    commit, creator.get("login"), status.get("description"),
                    status.get("created_at"), status.get("url"))
    tracker_jobs.no_pass(job, tree, repo, unread, server.said)


# ==========================================================================
# the runner
# ==========================================================================

def run_job(job: str, question: bytes, settings: dict, *, timeout: float,
            cwd: str | None = None, env: dict | None = None,
            stdout_limit=None, stderr_limit=None) -> tracker.Outcome:
    """Carry out one job as a command would: an exit status, stdout and stderr."""
    return tracker_jobs.run(
        job, question, lambda: _Job(settings, timeout, cwd, env),
        {tracker.SYNC: _sync, tracker.QUERY: _query, tracker.ITEM: _item,
         tracker.PASS: _pass, tracker.LOOKUP: _lookup},
        stdout_limit=stdout_limit, stderr_limit=stderr_limit)


ADAPTER = adapters.Adapter(name=NAME, settings=SETTINGS, runner=run_job)
