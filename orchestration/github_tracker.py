"""The GitHub tracker adapter: every job the harness asks of a tracker, in process.

It files a brief as an issue, answers what is filed and fetches one brief,
publishes a planned story onto an item or moves its Status, one in each
question, records a passing suite run as a commit status and looks one up,
says what its tracker still needs set up (`_setup`), closes the brief a merged
story was planned from (`_close`) and reads, without writing, which of a
story's moments an item's Status stands for and which stories' copies the
item carries (`_status`). A plan whose copy
would put an issue's body over `BODY_LIMIT` is published as the shortened copy
the question carries, linked to the committed artifact on the repository its
push address names (`_artifact_link`), by the rule `tracker_jobs.fitted_body`
holds. It offers a repository one file, the workflow that asks that close
on every push to the default branch (`CLOSE_WORKFLOW`). It reaches GitHub only through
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
refused before anything is started.

A brief is held once, where GitHub already keeps it (`tracker_jobs.read_entry`):
its title and body as the issue's, each part of its classification in the
board field its `*_field` setting names while a project is set
(`_Job.classification_columns`) and otherwise in a hidden marker, and its
key, paths, slug and the kind it was filed under in markers. The kind's label
is applied only where no board field holds the kind, and a filing tried again
applies it only where the issue carries no kind label. A field or option the
board lacks for a part the brief carries leaves the filing pending, the
issue it made named, until the board has it. A fetch reads each part back
from where the issue holds it now (`tracker_jobs.fetched`), reading the
issue's item on the board only where some part is held there, found among the
items the board holds by the issue's node id, so a value a
person corrects on the board reaches the next plan; an issue filed before
this, by this adapter or by the deleted script, carries an encoded copy of
its brief (`l5-payload: `), read only for a part it holds nowhere else.

What every tracker adapter's jobs share — the markers and the composing and
reading of a filed body, the choice of the issue filed under a key among those
a search answered, the reading of each job's question, the routing of a
new item's column, the mapping of a moment to its column and back, the
projection region and the size rule, the status read's answer, the pass text,
the reading of a remote URL, the frame a job runs in and the settings both
adapters declare alike — is `tracker_jobs`, which the GitLab adapter uses too.
What is here is what is about GitHub.

A refused read is asked again and a refused write is not: every call that only
asks something is repeated up to `read_attempts` times on a non-zero exit,
while creating an issue or a label, editing an issue or a board field, adding
an item to a board, adding a dependency and closing an issue each make exactly
one attempt. The setup job only reads, its board reads, field matching and
the board's automations among them; a read it cannot make is reported as not
checked, never as a condition met. The status job only reads too, and a read
it cannot make fails it rather than answering an empty column.

An issue body is never put on gh's command line; create and edit hand it over
on stdin with `--body-file -`. An item's board field values are read whole,
paging through them until none remain; a page that cannot be read is a failure
to know, never an empty item. One rule matches a configured field name to the
board's, for reading and writing alike: spaces removed and case ignored, while
option names stay verbatim.

Each job answers as a command would: an exit status and what it printed. A job
that runs past its bound answers as a command killed at it, except a question
asking what is filed that had already answered for some of its paths, which
answers what it read and names the rest (`tracker_jobs.dedupe_answer`).
"""
from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
from urllib.parse import quote

import adapters
import harness_config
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

#: The most characters GitHub holds in an issue's body: its API refuses a
#: longer one with the validation error "Body is too long", which names this
#: maximum. A plan whose copy would put the body over it is published as the
#: shortened copy (`tracker_jobs.fitted_body`).
BODY_LIMIT = 65536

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


def _field_setting(part: str) -> adapters.Setting:
    elsewhere = ("its label, under category_label_prefix" if part == "category"
                 else "a hidden marker in the issue's text")
    return adapters.Setting(
        f"{part}_field", _T, "",
        f"The board field a brief's {part} is held in while project is set, and read "
        f"back from by a fetch; empty, or no project, holds it in {elsewhere} instead. "
        "A field or option the board lacks leaves the filing pending, naming them, "
        "until the board has them.")


SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("project", _T, "",
                     "The project board new briefs are put on, by its number or URL. "
                     "Empty means issues only, no board."),
    adapters.Setting("project_owner", _T, "@me", "Who owns the project board."),
    adapters.Setting("status_field", _T, "Status", "The board's status field, by name."),
    *tracker_jobs.FILING_SETTINGS,
    *tracker_jobs.ROUTING_SETTINGS,
    *(_field_setting(part) for part in tracker_jobs.CLASSIFICATION),
    *tracker_jobs.MOMENT_SETTINGS,
    adapters.Setting("trusted_accounts", adapters.TEXT_LIST, (),
                     "Accounts whose recorded suite pass CI trusts, beside the "
                     "repository's owner and GitHub's Actions bot "
                     "(github-actions[bot])."),
    adapters.Setting(SEARCH_LIMIT, adapters.POSITIVE_INTEGER, 500,
                     "How many issues one search for what is filed may return. A "
                     "single path whose page fills keeps the briefs the page held and is "
                     "named as not checked in full. Where a scope would take more "
                     "searches than the requests one reading of every filed brief, up to "
                     "this many, takes, that reading answers it instead, and its paths are "
                     "searched for where the reading's page fills. A filing's search for "
                     "an entry's key "
                     "reads up to the same limit, and one whose page fills leaves the "
                     f"entry pending rather than filing it. Refused above "
                     f"{SEARCH_RESULT_CAP}, the most results one GitHub search answers.",
                     maximum=SEARCH_RESULT_CAP,
                     maximum_reason=(f"GitHub's issue search returns at most "
                                     f"{SEARCH_RESULT_CAP} results, so a page cut there "
                                     "would read as complete")),
    # github.com's issue search reads OR as a union: measured on 2026-12-02
    # against this repository, two path markers matching 11 issues each, 2 of
    # them in common, answered 20 together. An older GitHub Enterprise server
    # may not, so a search for several markers is trusted only once the
    # tracker is shown to read it that way (`_AskedPaths`).
    adapters.Setting("search_batch", adapters.POSITIVE_INTEGER, 20,
                     "How many path markers one search for what is filed carries. A "
                     "batch whose search is refused or whose page fills is asked again "
                     "one path at a time. On a server not shown to answer such a search "
                     "with the issues carrying any of the markers, its answer is not "
                     "trusted, and the paths are asked about one at a time or, where that "
                     "would take more searches than one reading of every filed brief takes "
                     "requests, answered by that reading."),
    *tracker_jobs.CLOSE_SETTINGS,
    *tracker_jobs.READ_SETTINGS,
)

#: What a reader of the block GitHub's adapter writes is told above it.
SUMMARY = (
    "GitHub's adapter needs the GitHub CLI (gh), logged in, and nothing else: "
    "no bash and no jq. The filing label, and a brief's kind label where no "
    "category field holds the kind, are each created where the repository lacks "
    "them. The columns and fields name your board's own: a field is matched by "
    "name with spaces and letter case ignored, and a column exactly as the board "
    "spells it. Each part of a brief's classification is held once, in its field "
    "where one is named and otherwise in a hidden marker in the issue's text, "
    "and a field or option the board lacks leaves the filing pending until the "
    "board has it. An empty column leaves the board's status as it is. l5-init "
    "lists what the board still needs, such as its Item closed workflow, each "
    "time it runs."
)

#: The Actions variable naming the harness's repository, the optional Actions
#: variable naming the revision of it the workflow checks out, the secret the
#: workflow checks a private harness out with, and the harness's entry point
#: the workflow runs, whose presence in a repository's own root makes that
#: repository the harness, which needs no variable.
HARNESS_REPOSITORY_VARIABLE = "L5_HARNESS_REPOSITORY"
HARNESS_REF_VARIABLE = "L5_HARNESS_REF"
HARNESS_TOKEN_SECRET = "L5_HARNESS_TOKEN"
HARNESS_ENTRY_POINT = "scripts/l5-tracker"

#: The workflow this adapter offers a repository, which closes the brief of
#: every story a push to the default branch brought, through l5-tracker close.
CLOSE_WORKFLOW = adapters.Offered(
    template="templates/github/close-merged-briefs.yml",
    installs_to=".github/workflows/l5-close-merged-briefs.yml",
    does=("It closes the brief of every story a push to the default branch "
          "brings there, through l5-tracker close; close_merged_briefs: no in the "
          "tracker block turns that off and keeps l5-init from installing it again."),
    needs=(f"It checks the harness out from the repository the "
           f"{HARNESS_REPOSITORY_VARIABLE} Actions variable names, as owner/name: set "
           "it in the repository's Settings, then Secrets and variables, then "
           f"Actions, and where the harness's repository is private set the "
           f"{HARNESS_TOKEN_SECRET} secret there to a token that can read it. "
           f"It checks out the revision the {HARNESS_REF_VARIABLE} Actions "
           "variable names there, a branch, a tag or a full commit SHA; while "
           "that variable is unset it checks out the harness repository's "
           "default branch as it stands at each push, so a change made there "
           "reaches this repository's next merge, with permission to close its "
           "issues, without a step on this repository's side."),
    needs_nothing_where=HARNESS_ENTRY_POINT)

#: The close glue a repository copied by hand before the workflow existed.
#: The workflow does their job, so each one still present closes a brief a
#: second time.
COPIED_CLOSE_FILES = (".github/workflows/close-brief-on-merge.yml",
                      ".harness/scripts/close-brief.sh")

#: The board automations the setup job reads, by the name GitHub gives each.
#: Read on 2026-12-07 from this repository's board, which listed Auto-add
#: sub-issues to project, Auto-add to project, Auto-close issue, Item added
#: to project, Item closed, Pull request linked to issue and Pull request
#: merged. GitHub's GraphQL schema gave ProjectV2Workflow only createdAt,
#: enabled, fullDatabaseId, id, name, number, project and updatedAt, so the
#: Status an automation sets is not readable, and deleteProjectV2Workflow as
#: its only workflow mutation, so no automation can be turned on, off or
#: changed through the API.
ITEM_CLOSED = "Item closed"
LINKED_PULL_REQUEST_WORKFLOWS = ("Pull request linked to issue", "Pull request merged")
WORKFLOWS_WHERE = "the project's ⋯ menu, then Workflows"
CANNOT_CHANGE_AUTOMATIONS = (
    "the adapter cannot change a board automation: GitHub's API offers none but "
    "deleting one")

#: Where the configuration's settings are changed, as a setup item says it.
CONFIG_WHERE = harness_config.CONFIG_PATH.as_posix()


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


def _every_node(job: "_Job", variable: str, node_id: str, query: str, connection: str,
                unknown: str):
    """Every node of the connection `connection` on the node `node_id`, read
    through `query` page by page with an `after` cursor until none remain.

    The one paged GraphQL read, for an item's field values, an issue's
    blockers, the board items an issue names and the items a board holds
    alike: `query` takes the node as `$variable` and the cursor as `$after`.
    The nodes are yielded as each page is read, so a caller looking for one
    asks for no page after the one holding it. Each page is a read, asked
    again as every read is; a page refused after its attempts, one that is
    not the connection asked for, and a cursor that is empty or comes round
    again each fail the job with `unknown`, so a page that cannot be read is
    a failure to know rather than an empty answer."""
    cursor = ""
    seen = set()
    while True:
        args = ["api", "graphql", "-f", f"{variable}={node_id}"]
        if cursor:
            args += ["-f", f"after={cursor}"]
        args += ["-f", f"query={query}"]
        answered = job.read(args)
        if answered.returncode != 0:
            job.fail(f"{unknown}{_said(answered)}")
        document = _json(answered.stdout)
        try:
            page = document["data"]["node"][connection]
            nodes = page["nodes"]
        except (TypeError, KeyError):
            job.fail(unknown)
        if not isinstance(nodes, list):
            job.fail(unknown)
        yield from nodes
        info = page.get("pageInfo") if isinstance(page, dict) else None
        if not (isinstance(info, dict) and info.get("hasNextPage")):
            return
        cursor = info.get("endCursor") or ""
        if not cursor or cursor in seen:
            job.fail(unknown)
        seen.add(cursor)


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

    def classification_columns(self) -> tuple[str, ...]:
        """The parts of a brief's classification held in a board field: each
        whose `*_field` is set, while a project is."""
        if not self.project:
            return ()
        return tuple(part for part in tracker_jobs.CLASSIFICATION
                     if self.settings[f"{part}_field"])

    def gh(self, args: list[str], *, input: bytes | None = None) -> GhResult:
        """One gh call, made once."""
        return self.call(args, input=input)

    # --- the board ---

    @property
    def project(self) -> str:
        return self.settings["project"]

    def project_args(self) -> list[str]:
        return [self.project, "--owner", self.settings["project_owner"]]

    def read_the_project(self, cost: str = "none of its fields were set") -> None:
        if self.fields is not None:
            return
        viewed = self.read(["project", "view", *self.project_args(), "--format", "json"])
        if viewed.returncode != 0:
            self.fail(f"project {self.project} could not be read, so {cost}"
                      f"{_said(viewed)}")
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
        for node in _every_node(self, "item", self.item_id, query, "fieldValues", unknown):
            if (isinstance(node, dict) and node.get("name") is not None
                    and isinstance(node.get("field"), dict)
                    and node["field"].get("name") is not None):
                values[str(node["field"]["name"])] = str(node["name"])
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


def _set_board_field(job: _Job, part: str, field_name: str, value: str) -> str:
    """Write the brief's `part`, `value`, to the item's `field_name` where the
    item holds nothing there yet, so a value a person set is never
    overwritten. Answers "" where it is held there, and otherwise what the
    board lacks to hold it — the field, or the option — naming the field and
    the value, for the filing to wait on."""
    job.read_the_item()
    if job.board_value(field_name):
        return ""
    job.read_the_project()
    field_id = job.field_id_for(field_name)
    if not field_id:
        return (f"project {job.project} has no field named {field_name} to hold the "
                f"brief's {part}, {value}")
    option_id = job.option_id_for(field_name, value)
    if not option_id:
        return (f"{field_name} in project {job.project} has no option named {value} to "
                f"hold the brief's {part}")
    result = job.edit_item(field_id, option_id)
    if result.returncode != 0:
        job.fail(f"the item is on project {job.project} but its {field_name} could not "
                 f"be set to {value}{_said(result)}")
    return ""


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
    return {str(n["id"]) for n in _every_node(job, "issue", issue, query, "blockedBy", unknown)
            if isinstance(n, dict) and n.get("id")}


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


def _shows_a_kind(job: _Job, url: str) -> bool:
    """Whether the issue at `url` carries a label that counts as a brief's
    kind label (`tracker_jobs.kind_labels`), its labels read as every read is.
    Labels that cannot be read fail the filing, naming the issue, since a kind
    label added without knowing could stand beside one somebody corrected."""
    result = job.read(["issue", "view", url, "--json", "labels"])
    document = _json(result.stdout) if result.returncode == 0 else None
    labels = document.get("labels") if isinstance(document, dict) else None
    if not isinstance(labels, list):
        job.fail(f"the issue is filed at {url} but its labels could not be read, so "
                 "whether it already carries a kind label is not known and none was "
                 f"added{_said(result)}")
    return bool(tracker_jobs.kind_labels(job, tracker_jobs.label_names(labels)))


def _sync(job: _Job, question: bytes) -> str:
    job.fail_code = TRANSIENT
    settings = job.settings
    entry = tracker_jobs.read_entry(job, question)
    # A malformed blockers list is refused here, before the tracker is asked
    # anything, with the terminal refusal rather than the transient answer.
    wanted = tracker_jobs.wanted_blockers(entry)
    key, title, body = entry.key, entry.title, entry.body
    category = entry.classification["category"]
    columns = job.classification_columns()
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
        # colour and description the repository gave it. The kind label below,
        # where one is applied, is created with --force instead, because the
        # harness fixes its colour and description.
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

    # The kind's label is applied only where no board field holds the kind,
    # and is then its one visible place; beside a category field it would be
    # a second place to correct the kind, and the two could disagree. An issue
    # a past sync made is given it only where it carries no kind label, as a
    # board field is written only where it is empty, so a kind somebody
    # corrected while the filing waited stays as they left it.
    if (category and "category" not in columns
            and not (existing and _shows_a_kind(job, url))):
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
        # Each part a board field holds is held nowhere else, so a field or an
        # option the board lacks leaves the entry pending, naming them, rather
        # than landing a brief a fetch could never read back whole.
        lacking = [why for part in columns if entry.classification[part]
                   for why in [_set_board_field(job, part, settings[f"{part}_field"],
                                                entry.classification[part])] if why]
        if lacking:
            job.fail(f"the issue is filed at {url} but the board cannot yet hold every "
                     f"part of its brief: {'; '.join(lacking)}. The entry waits, and the "
                     "next sync after the board has them writes them to this issue")

    if wanted:
        _record_blockers(job, url, wanted)
    return url


# ==========================================================================
# query
# ==========================================================================

#: What every dedupe search may match: a brief the harness files that names a
#: path carries this marker, whatever the path, so one search for it alone
#: reads every such brief.
ANY_PATH_MARKER = PATH_MARKER_PREFIX.strip()

#: What leaves the issues closed as completed out of a dedupe search. They are
#: not reported as filed, and while they were asked for they were over a third
#: of what the searches fetched, measured on 2026-12-10 on this repository's
#: tracker.
NOT_COMPLETED = "-reason:completed"

#: How many issues GitHub's search answers to one request, at most: gh makes
#: one request for each of these a search reads.
ISSUES_PER_REQUEST = 100


def _searching_for(markers) -> str:
    """The search for the issues carrying any of `markers`, those closed as
    completed left out.

    Markers joined with OR stand in parentheses of their own. Without them
    the exclusion binds to one marker alone, as it did on the live tracker,
    and the completed issues carrying any other marker come back."""
    quoted = [f'"{one}"' for one in markers]
    asked = quoted[0] if len(quoted) == 1 else f"({' OR '.join(quoted)})"
    return f"{asked} {NOT_COMPLETED}"


def _search_issues(job: _Job, markers, limit: int) -> GhResult:
    return job.read(["issue", "list", "--search", _searching_for(markers), "--state", "all",
                     "--limit", str(limit),
                     "--json", "number,title,body,url,state,stateReason"])


def _page(result: GhResult):
    if result.returncode != 0:
        return None
    page = _json(result.stdout)
    return page if isinstance(page, list) else None


def _words(text: str) -> str:
    """The words of `text`, as a search compares them: case ignored, and
    whatever stands between two of them read as one space."""
    return " ".join(re.findall(r"\w+", text.casefold()))


def _lacks_a_marker(issue, markers) -> bool:
    """Whether `issue`, which a search for `markers` answered, carries at
    least one of them nowhere in its title or body.

    Only a tracker reading OR as any of them answers such an issue. Words are
    compared, as the search compares them, so an issue carrying a longer
    path's marker counts as carrying the marker of the shorter path it begins
    with, and shows nothing. The harness writes a marker in a body and nowhere
    else."""
    if not isinstance(issue, dict):
        return False
    held = _words(f"{issue.get('title') or ''} {issue.get('body') or ''}")
    return any(_words(one) not in held for one in markers)


class _AskedPaths:
    """What one dedupe question has established of the paths it asks about.

    `issues` is every issue a search answered; `left` is the asked paths not
    answered for yet, in order; and `short` is each path whose own search
    filled its page, with why. What such a page held is kept and the path is
    named as not answered for in full: a page that may have been cut short is
    read as whole at no level.

    Several paths are asked about in one search, their markers joined with
    OR, and that is trusted only once the tracker is shown to answer such a
    search with the issues carrying any of them. `any_of` is whether it is,
    None until that is known. A tracker answering only the issues carrying all
    of them answers little or nothing, which reads as nothing filed.
    """

    def __init__(self, job: _Job, paths):
        self.job = job
        self.limit = int(job.settings[SEARCH_LIMIT])
        self.batch_size = int(job.settings["search_batch"])
        self.issues: list = []
        self.left: dict[str, None] = dict.fromkeys(paths)
        self.short: dict[str, str] = {}
        self.any_of: bool | None = None
        self.read_every_brief = False

    def ask(self) -> None:
        """Answer for every path, a batch of them to a search.

        A scope that would take more searches than one reading of every filed
        brief takes requests is answered by that reading, whose cost does not
        follow the scope, and by searching for its paths where the reading is
        refused or its page fills. A batch whose search is refused or whose
        page fills is asked again one path at a time. Where the tracker is not
        shown to answer for any of several markers, every path left is a
        search of its own, and the same choice of one reading is made again."""
        paths = list(self.left)
        if self.one_reading_answers(math.ceil(len(paths) / self.batch_size)):
            return
        for start in range(0, len(paths), self.batch_size):
            batch = paths[start:start + self.batch_size]
            if len(batch) > 1 and self.batch_answers(batch):
                continue
            if self.any_of is False:
                rest = paths[start:]
                if not self.one_reading_answers(len(rest)):
                    self.ask_one_at_a_time(rest)
                return
            self.ask_one_at_a_time(batch)

    def one_reading_answers(self, searches: int) -> bool:
        """Whether one reading of every filed brief answered for every path
        left. It is made at most once a question, and only where `searches`,
        what the paths would cost without it, is more than the requests it
        takes. It joins nothing with OR, so how the tracker reads OR does not
        bear on it."""
        if self.read_every_brief or searches <= math.ceil(self.limit / ISSUES_PER_REQUEST):
            return False
        self.read_every_brief = True
        self.job.say(f"the paths would take {searches} searches, so every filed brief is "
                     "read in one instead")
        result = _search_issues(self.job, [ANY_PATH_MARKER], self.limit)
        page = _page(result)
        if page is None:
            self.job.say("the reading of every filed brief failed or could not be counted, "
                         f"so the paths are searched for{_said(result)}")
            return False
        self.issues.extend(page)
        if len(page) >= self.limit:
            self.job.say(f"the reading of every filed brief filled its page of {self.limit}, "
                         "so it may be truncated and the paths are searched for")
            return False
        self.left.clear()
        return True

    def batch_answers(self, batch: list[str]) -> bool:
        """Whether one search for every path of `batch` answered for them all."""
        markers = [f"{PATH_MARKER_PREFIX}{one}" for one in batch]
        self.job.say(f"searching for {len(batch)} path marker(s) in one search")
        page = _page(_search_issues(self.job, markers, self.limit))
        if page is None:
            self.job.say("the batched search failed or could not be counted, so it is "
                         "re-asked one path at a time")
            return False
        self.issues.extend(page)
        if self.any_of is None and any(_lacks_a_marker(issue, markers) for issue in page):
            self.any_of = True
        if len(page) >= self.limit:
            self.job.say(f"the batched search filled its page of {self.limit}, so it may be "
                         "truncated and is re-asked one path at a time")
            return False
        if self.any_of is None:
            self.any_of = self.answers_for_any()
        if not self.any_of:
            return False
        for one in batch:
            self.left.pop(one, None)
        return True

    def answers_for_any(self) -> bool:
        """Whether the tracker is shown to answer a search for several markers
        with the issues carrying any of them, by the one search nothing else
        can answer: the marker every brief naming a path carries, or one no
        issue carries, made up here and used once. It is asked at most once a
        question, and only where no issue found has shown it already. A search
        that is refused shows nothing, and neither does one answering no
        issue."""
        self.job.say("no issue found shows that a search for several markers answers for any "
                     "of them, so that is asked")
        carried_by_none = f"{PATH_MARKER_PREFIX}{uuid.uuid4().hex}"
        page = _page(_search_issues(self.job, [ANY_PATH_MARKER, carried_by_none], 1))
        if not page:
            self.job.say("it is not shown, so no search for several markers is trusted")
        return bool(page)

    def ask_one_at_a_time(self, paths) -> None:
        for one in paths:
            marker = f"{PATH_MARKER_PREFIX}{one}"
            self.job.say(f"searching for {marker}")
            result = _search_issues(self.job, [marker], self.limit)
            if result.returncode != 0:
                self.job.fail(f"the search for {one} failed, so what is filed is not known"
                              f"{_said(result)}")
            page = _page(result)
            if page is None:
                self.job.fail(f"the page for {one} could not be counted, so what is filed is "
                              "not known")
            self.issues.extend(page)
            if len(page) >= self.limit:
                self.short[one] = (
                    f"its search filled its limit of {self.limit} and may be truncated, and "
                    f"there is no narrower search to fall back to; "
                    f"{_raise_the_limit(self.limit)}")
            self.left.pop(one, None)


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


#: The items the configured board holds, each with the node id of the issue
#: it stands for, by the board's node id. The board's own list is read rather
#: than the items an issue says it is on: GitHub answered an issue's
#: `projectItems` with none for issues that were on a board owned by the
#: signed-in account, in a repository an organization owns, while the board's
#: own list holds every item it has. The items are asked for archived and
#: unarchived alike: GitHub leaves an archived item out of the list unless it
#: is asked for, and an archived item still holds the brief's parts. A draft
#: or a pull request on the board names no issue.
_BOARD_ITEMS_QUERY = """
    query($project: ID!, $after: String) {
      node(id: $project) {
        ... on ProjectV2 {
          items(first: 100, after: $after, archivedStates: [ARCHIVED, NOT_ARCHIVED]) {
            pageInfo { hasNextPage endCursor }
            nodes { id content { ... on Issue { id } } }
          }
        }
      }
    }"""


def _item_on_the_board(job: _Job, issue: str, unknown: str) -> str:
    """The node id of the item standing for the issue on the configured
    board, or "" where the board holds none for it: the board's items,
    archived ones included, read page by page until the one whose issue has
    the node id `issue`. A page that cannot be read fails the job with
    `unknown`. A fetch and the status read both find an item here."""
    for node in _every_node(job, "project", job.project_id, _BOARD_ITEMS_QUERY, "items",
                            unknown):
        content = node.get("content") if isinstance(node, dict) else None
        if (isinstance(content, dict) and str(content.get("id") or "") == issue
                and node.get("id")):
            return str(node["id"])
    return ""


def _board_values(job: _Job, key: str, issue_node: str) -> dict:
    """What the issue's item on the configured board holds in each field a
    part of a brief's classification is held in, "" where it holds nothing
    there or the issue is not on the board. Every read is asked again as
    every read is, and one that cannot be made fails the fetch."""
    if not issue_node:
        job.fail(f"the item {key} named no id, so where its brief is held on project "
                 f"{job.project} is not known and no brief is answered")
    job.read_the_project(f"where the brief of {key} is held on it is not known and no "
                         "brief is answered")
    job.item_id = _item_on_the_board(
        job, issue_node,
        f"the items of project {job.project} could not be read, so where the brief "
        f"of {key} is held on it is not known and no brief is answered")
    if not job.item_id:
        return {}
    job.read_the_item()
    return {part: job.board_value(job.settings[f"{part}_field"])
            for part in job.classification_columns()}


def _fetch(job: _Job, key: str) -> str:
    """The brief the issue `key` names holds, under the key
    `tracker_jobs.fetched` decides: the issue's number where it is in the
    repository a bare number resolves to (`_at_home`), and its address, as gh
    answers it, otherwise.

    The issue is read once, its title, body and labels with it. Where a part
    of a brief's classification is held in a board field, the issue's item
    is found among the items the configured board holds, matched by the
    issue's node id (`_item_on_the_board`), and its field values read
    (`_Job.read_the_item`), and only then; nothing is written."""
    result = job.read(["issue", "view", key, "--json", "body,number,url,title,labels,id"])
    document = _json(result.stdout) if result.returncode == 0 else None
    if not isinstance(document, dict):
        job.fail(f"the item {key} could not be read, so its brief is not known{_said(result)}")
    number, url = str(document.get("number")), str(document.get("url") or "")
    issue_node = str(document.get("id") or "")
    return tracker_jobs.fetched(job, key, number, str(document.get("body") or ""),
                                address=url, is_home=lambda: _at_home(job, key, url, number),
                                home=HOME, title=str(document.get("title") or ""),
                                labels=tracker_jobs.label_names(document.get("labels")),
                                columns=lambda: _board_values(job, key, issue_node))


def _item_of(issue: dict, asked) -> dict:
    url = issue.get("url")
    return tracker_jobs.filed_item(url if url else str(issue.get("number")),
                                   str(issue.get("title") or ""),
                                   str(issue.get("body") or ""), asked)


def _query(job: _Job, question: bytes) -> str:
    """The query question's answer: one brief by its key, or the briefs filed
    against the asked paths.

    A brief is reported where it is open or closed as not planned and its
    body carries an asked path's marker. Where the job's time runs out, or a
    search is refused after its attempts, what was read stands and the paths
    not answered for are named; where none had been answered for, the job
    fails (`tracker_jobs.dedupe_answer`)."""
    asked = tracker_jobs.read_query(question)
    if asked.key:
        return _fetch(job, asked.key)
    if not asked.paths:
        return tracker_jobs.NO_ITEMS
    about = _AskedPaths(job, asked.paths)
    to_answer_for = len(about.left)
    stopped = None
    try:
        about.ask()
    except (tracker_jobs.Expired, tracker_jobs.Failure) as cut:
        stopped = cut
    wanted = {}
    for issue in about.issues:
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
    return tracker_jobs.dedupe_answer(job, items, about.short, stopped=stopped,
                                      left=about.left,
                                      read=len(about.left) < to_answer_for)


# ==========================================================================
# item
# ==========================================================================

def _artifact_link(job: _Job, asked: tracker_jobs.ItemQuestion) -> str:
    """The address of the committed artifact at the question's revision, on
    the repository its push address names, read as the pass job reads that
    address (`_repository`); "" where the address names no repository."""
    if not asked.push_address:
        return ""
    where = _repository(job, {"remote_url": asked.push_address})
    if where is None:
        return ""
    server, repo = where
    host = server.host or GITHUB_SERVER
    return (f"{tracker_jobs.link_scheme(asked.push_address)}://{host}/{repo}/blob/"
            f"{quote(asked.revision, safe='')}/{quote(asked.path, safe='/')}")


def _item(job: _Job, question: bytes) -> None:
    """One half of the item question: the document, or the status.

    A document is published by the size rule (`tracker_jobs.fitted_body`):
    the full projection where the body then fits `BODY_LIMIT`, otherwise the
    shortened copy linked to the committed artifact, otherwise nothing.
    """
    settings = job.settings
    asked = tracker_jobs.read_item_question(job, question)
    key, story_id, status = asked.key, asked.story_id, asked.status

    if asked.document:
        read = job.read(["issue", "view", key, "--json", "body", "--jq", ".body // \"\""])
        if read.returncode != 0:
            job.fail(f"the item {key} could not be read, so nothing was published onto it"
                     f"{_said(read)}")
        updated = tracker_jobs.fitted_body(job, read.stdout, asked, BODY_LIMIT,
                                           lambda: _artifact_link(job, asked))
        edited = job.gh(["issue", "edit", key, "--body-file", "-"], input=updated.encode("utf-8"))
        if edited.returncode != 0:
            job.fail(f"the item {key} could not be updated, so {story_id} was not "
                     f"published onto it{_said(edited)}")
        return

    option = tracker_jobs.moment_column(job, status, key)

    if job.project:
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


def _pages(text: str) -> list | None:
    """Every JSON document in gh's paginated output, which writes one per page
    with nothing between them, in order; None where the output is not such a
    run."""
    decoder, at, found = json.JSONDecoder(), 0, []
    text = text.strip()
    while at < len(text):
        try:
            value, at = decoder.raw_decode(text, at)
        except ValueError:
            return None
        found.append(value)
        while at < len(text) and text[at].isspace():
            at += 1
    return found


def _statuses(text: str) -> list | None:
    """Every status in paginated output: a run of JSON arrays, flattened."""
    pages = _pages(text)
    if pages is None:
        return None
    return [status for page in pages if isinstance(page, list) for status in page]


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
# setup
# ==========================================================================

_Needed = tracker_jobs.Needed
_Unchecked = tracker_jobs.Unchecked


def _in_repository(job: _Job, path: str) -> bool:
    """Whether the repository the job runs in holds a file at `path`."""
    root = job.cwd or os.getcwd()
    return os.path.isfile(os.path.join(root, *path.split("/")))


def _closing(job: _Job) -> bool:
    return job.settings[tracker_jobs.CLOSE_MERGED_BRIEFS_KEY] == tracker_jobs.CLOSE_ON


def _from_settings(job: _Job, asked) -> list:
    """What the settings and the repository's files say is still needed; the
    columns the board must spell as configured only where the board is not
    about to be read, which reports each one it lacks instead."""
    settings = job.settings
    needed = []
    if not job.project:
        needed.append(_Needed(
            "no board", "a filed brief is put on no board and a story's item is never "
            "moved", f"the tracker block's project in {CONFIG_WHERE}: the board's number "
            "or URL"))
    for part in tracker_jobs.CLASSIFICATION:
        name = f"{part}_field"
        if not settings[name]:
            held = ("its kind label" if part == "category"
                    else "a hidden marker in the issue's text")
            needed.append(_Needed(
                f"{name} is empty",
                f"a brief's {part} is held in {held} rather than a board field, so the "
                "board can neither sort by it nor be used to correct it",
                f"the tracker block's {name} in {CONFIG_WHERE}: the board field's name"))
    needed += tracker_jobs.routing_needs(settings, CONFIG_WHERE)
    columns = tracker_jobs.configured_columns(settings)
    if job.project and columns and not asked.live:
        needed.append(_Needed(
            "the board's Status options must match the configured columns",
            f"each of {', '.join(columns)} must be an option of the board's "
            f"{settings['status_field']} field exactly as spelled, or a filing or a "
            "story's move to it fails",
            f"the board's {settings['status_field']} field, or the column settings in "
            f"{CONFIG_WHERE}"))
    for path in COPIED_CLOSE_FILES:
        if _in_repository(job, path):
            needed.append(_Needed(
                f"{path} is still here", _copied_close_why(job),
                f"delete {path}"))
    return needed


def _copied_close_why(job: _Job) -> str:
    """Why a copied close-brief file is listed: a second closer while the
    harness closes merged briefs, and the only closer once that is switched
    off, since the copied glue reads no harness setting."""
    if _closing(job):
        return (f"{CLOSE_WORKFLOW.installs_to} now closes a merged story's brief, so "
                "this copied close glue does the same job a second time")
    return (f"closing merged briefs is switched off for the harness "
            f"({tracker_jobs.CLOSE_MERGED_BRIEFS_KEY}: {tracker_jobs.CLOSE_OFF}), so "
            "the harness closes no brief; this copied close glue does not read that "
            "setting and can still close a merged story's brief")


def _board_checks(job: _Job, needed: list, unchecked: list) -> None:
    """The board's Status options, classification fields and automations."""
    settings = job.settings
    try:
        job.read_the_project("its Status options, fields and automations were not "
                             "checked")
    except tracker_jobs.Failure as failure:
        unchecked.append(_Unchecked(f"project {job.project}", failure.message))
        return
    status = settings["status_field"]
    if not job.field_id_for(status):
        unchecked.append(_Unchecked(
            "the configured columns", f"project {job.project} has no field named "
            f"{status}, so its options could not be read"))
    else:
        options = [str(one.get("name")) for field in job.fields.get("fields") or []
                   if isinstance(field, dict)
                   and same_field_name(str(field.get("name", "")), status)
                   for one in field.get("options") or [] if isinstance(one, dict)]
        for column in tracker_jobs.configured_columns(settings):
            if not job.option_id_for(status, column):
                needed.append(_Needed(
                    f"{status} has no option {column!r}",
                    f"a filing or a story's move to {column} fails; the board's "
                    f"{status} options are: {', '.join(options) or 'none'}",
                    f"the board's {status} field, or the column setting naming "
                    f"{column} in {CONFIG_WHERE}; a column is matched exactly as "
                    "spelled"))
    for part in tracker_jobs.CLASSIFICATION:
        name = settings[f"{part}_field"]
        if name and not job.field_id_for(name):
            needed.append(_Needed(
                f"project {job.project} has no field named {name}",
                f"a filing whose brief carries a {part} waits, pending, until the board "
                "has the field",
                f"the board, or the tracker block's {part}_field in {CONFIG_WHERE}"))
    _automation_checks(job, needed, unchecked)


#: The board's automations, by the project's node id.
_WORKFLOWS_QUERY = """
    query($project: ID!) {
      node(id: $project) {
        ... on ProjectV2 { workflows(first: 100) { nodes { name enabled } } }
      }
    }"""


def _automation_checks(job: _Job, needed: list, unchecked: list) -> None:
    """Item closed off, and an automation driven by a linked pull request on."""
    read = job.read(["api", "graphql", "-f", f"project={job.project_id}",
                     "-f", f"query={_WORKFLOWS_QUERY}"])
    document = _json(read.stdout) if read.returncode == 0 else None
    try:
        nodes = document["data"]["node"]["workflows"]["nodes"]
    except (TypeError, KeyError):
        nodes = None
    if not isinstance(nodes, list):
        unchecked.append(_Unchecked(
            "the board's automations", f"they could not be read{_said(read)}"))
        return
    enabled = {str(one.get("name")): one.get("enabled") for one in nodes
               if isinstance(one, dict)}
    if ITEM_CLOSED not in enabled:
        unchecked.append(_Unchecked(
            f"the board's {ITEM_CLOSED} automation",
            f"project {job.project} lists no automation named {ITEM_CLOSED}"))
    elif enabled[ITEM_CLOSED] is not True:
        needed.append(_Needed(
            f"the board's {ITEM_CLOSED} automation is off",
            "a brief closed when its story merges stays in its column instead of "
            "moving to Done",
            f"{WORKFLOWS_WHERE}: turn {ITEM_CLOSED} on and set its Status to Done, "
            f"which GitHub's API does not show; {CANNOT_CHANGE_AUTOMATIONS}"))
    for name in LINKED_PULL_REQUEST_WORKFLOWS:
        if enabled.get(name) is True:
            needed.append(_Needed(
                f"the board's {name} automation is on",
                "it drives a card's Status from its linked pull request and fights "
                "the harness's own moves for as long as that pull request is open",
                f"{WORKFLOWS_WHERE}: turn {name} off; {CANNOT_CHANGE_AUTOMATIONS}"))


#: The organization's Actions variables shared with the repository, every
#: page of them. The workflow's vars context resolves one of these as it does
#: the repository's own, and gh variable list lists only the repository's own.
#: gh fills {owner} and {repo} from the repository it runs in, as gh variable
#: list reads it; 30 is the most a page of this endpoint holds.
ORGANIZATION_VARIABLES_ENDPOINT = (
    "repos/{owner}/{repo}/actions/organization-variables?per_page=30")


def _variable_names(listed) -> set[str]:
    return {str(one.get("name")) for one in listed if isinstance(one, dict)}


def _organization_variables(job: _Job) -> tuple[set[str] | None, str]:
    """The names of the organization variables shared with the repository, or
    None and what gh said where they could not be read."""
    read = job.read(["api", "--paginate", ORGANIZATION_VARIABLES_ENDPOINT])
    pages = _pages(read.stdout) if read.returncode == 0 else None
    if not pages or not all(isinstance(page, dict)
                            and isinstance(page.get("variables"), list)
                            for page in pages):
        return None, _said(read)
    return {name for page in pages for name in _variable_names(page["variables"])}, ""


def _variable_checks(job: _Job, needed: list, unchecked: list) -> None:
    """The variable the installed workflow checks the harness out from, held
    by the repository's own Actions variables or by its organization's shared
    with it, either of which the workflow reads. The organization's are read
    only where the repository's own lack it."""
    variable = f"the {HARNESS_REPOSITORY_VARIABLE} Actions variable"
    read = job.read(["variable", "list", "--json", "name"])
    variables = _json(read.stdout) if read.returncode == 0 else None
    if not isinstance(variables, list):
        unchecked.append(_Unchecked(
            variable, f"the repository's Actions variables could not be read{_said(read)}"))
        return
    if HARNESS_REPOSITORY_VARIABLE in _variable_names(variables):
        return
    shared, said = _organization_variables(job)
    if shared is None:
        unchecked.append(_Unchecked(
            variable, "the repository's own Actions variables do not hold it, and the "
            f"organization variables shared with the repository could not be read{said}"))
    elif HARNESS_REPOSITORY_VARIABLE not in shared:
        needed.append(_Needed(
            f"{variable} is not set",
            f"neither the repository's Actions variables nor its organization's "
            f"shared with it hold it, so {CLOSE_WORKFLOW.installs_to} cannot check the "
            "harness out, fails and closes nothing",
            "the repository's Settings, then Secrets and variables, then Actions: "
            f"set {HARNESS_REPOSITORY_VARIABLE} to the harness's repository as "
            f"owner/name, and {HARNESS_TOKEN_SECRET} to a token that can read it "
            "where it is private"))


def _workflow_checks(job: _Job, asked, needed: list, unchecked: list) -> None:
    """The installed workflow's variable, and the branch its guard names."""
    if not (_closing(job) and _in_repository(job, CLOSE_WORKFLOW.installs_to)):
        return
    if not _in_repository(job, HARNESS_ENTRY_POINT):
        _variable_checks(job, needed, unchecked)
    if not asked.base_branch:
        return
    read = job.read(["repo", "view", "--json", "defaultBranchRef"])
    document = _json(read.stdout) if read.returncode == 0 else None
    branch = document.get("defaultBranchRef") if isinstance(document, dict) else None
    default = branch.get("name") if isinstance(branch, dict) else None
    if not isinstance(default, str) or not default:
        unchecked.append(_Unchecked(
            "the repository's default branch", f"it could not be read{_said(read)}"))
    elif default != asked.base_branch:
        needed.append(_Needed(
            f"the configured base_branch {asked.base_branch} is not the repository's "
            f"default branch {default}",
            f"{CLOSE_WORKFLOW.installs_to} runs only on a push to {default}, so a story "
            f"merged into {asked.base_branch} closes no brief",
            f"the if: guard of the job in {CLOSE_WORKFLOW.installs_to}, to name "
            f"refs/heads/{asked.base_branch}"))


def _live(job: _Job, asked, needed: list, unchecked: list) -> None:
    if job.project:
        _board_checks(job, needed, unchecked)
    _workflow_checks(job, asked, needed, unchecked)


def _setup(job: _Job, question: bytes) -> str:
    return tracker_jobs.setup(job, question, from_settings=_from_settings, live=_live)


# ==========================================================================
# close
# ==========================================================================

def _is_open(job: _Job, number: str) -> bool:
    read = job.read(["issue", "view", number, "--json", "state"])
    document = _json(read.stdout) if read.returncode == 0 else None
    state = document.get("state") if isinstance(document, dict) else None
    if not isinstance(state, str) or not state:
        job.fail(f"the state of issue #{number} could not be read, so nothing "
                 f"establishes whether it is still open{_said(read)}")
    return state.upper() == "OPEN"


def _close_issue(job: _Job, number: str) -> None:
    closed = job.gh(["issue", "close", number])
    if closed.returncode != 0:
        job.fail(f"closing issue #{number} was refused"
                 f"{tracker_jobs.said_or_printed(closed)}")


def _close(job: _Job, question: bytes) -> str:
    return tracker_jobs.close_brief(
        job, question, is_open=lambda number: _is_open(job, number),
        close=lambda number: _close_issue(job, number), home=HOME)


# ==========================================================================
# status
# ==========================================================================

#: The issue's own items on boards, read first because it is one page for
#: almost every issue.
_ISSUE_ITEMS_QUERY = """
    query($node: ID!, $after: String) {
      node(id: $node) {
        ... on Issue {
          projectItems(first: 100, after: $after) {
            pageInfo { hasNextPage endCursor }
            nodes { id project { id } }
          }
        }
      }
    }"""


def _board_item(job: _Job, issue: str, key: str) -> str:
    """The id of the issue's item on the configured board, "" where the issue
    is on no item of that board: the issue's own list of board items first,
    and where it names none on the board, the board's own items
    (`_item_on_the_board`), every page of each list read until the item is
    found. The issue's side answers only the boards the reading account may
    see from the issue, so reading both before answering "on no board" keeps
    a column that exists from being answered as none. A page that cannot be
    read is a failure to know."""
    unknown = (f"the items of project {job.project} could not be read, so whether {key} "
               "is on it is not known")
    for node in _every_node(job, "node", issue, _ISSUE_ITEMS_QUERY, "projectItems", unknown):
        project = node.get("project") if isinstance(node, dict) else None
        if (isinstance(project, dict) and str(project.get("id") or "") == job.project_id
                and node.get("id")):
            return str(node["id"])
    return _item_on_the_board(job, issue, unknown)


def _status(job: _Job, question: bytes) -> str:
    """Which moments the item's Status stands for and which stories' copies its
    body carries, read without writing.

    The issue's state and body are read in one request, and, where a board is
    configured, the board, the issue's item on it — found among the issue's
    own board items, never by adding it — and that item's field values, every
    page of them; the Status is the value of the configured status field,
    matched by the one rule a field name is matched by. An issue on no item
    of the board answers no column. The copies are answered with a board and
    without one. Every read is asked again as every read is, and one that
    cannot be made fails the job: a column that cannot be read is not an
    empty one.
    """
    key = tracker_jobs.read_status_question(job, question)
    read = job.read(["issue", "view", key, "--json", "id,state,body"])
    document = _json(read.stdout) if read.returncode == 0 else None
    if (not isinstance(document, dict) or not document.get("id")
            or not isinstance(document.get("state"), str) or not document["state"]):
        job.fail(f"the item {key} could not be read, so its column is not known{_said(read)}")
    closed = document["state"].upper() != "OPEN"
    body = str(document.get("body") or "")
    if not job.project:
        return tracker_jobs.status_answer(job, "", closed=closed, board=False, body=body)
    job.read_the_project(cost=f"the column of {key} is not known")
    item = _board_item(job, str(document["id"]), key)
    if not item:
        return tracker_jobs.status_answer(job, "", closed=closed, board=True, body=body)
    job.item_id = item
    job.read_the_item()
    column = job.board_value(job.settings["status_field"])
    return tracker_jobs.status_answer(job, column, closed=closed, board=True, body=body)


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
         tracker.PASS: _pass, tracker.LOOKUP: _lookup, tracker.SETUP: _setup,
         tracker.CLOSE: _close, tracker.STATUS: _status},
        stdout_limit=stdout_limit, stderr_limit=stderr_limit)


ADAPTER = adapters.Adapter(name=NAME, settings=SETTINGS, runner=run_job,
                           summary=SUMMARY, offers=(CLOSE_WORKFLOW,))
