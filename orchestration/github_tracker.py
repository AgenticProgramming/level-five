"""The GitHub tracker adapter: every job the harness asks of a tracker, in process.

It files a brief as an issue, answers what is filed and fetches one brief,
publishes a planned story onto an item and moves its Status, records a passing
suite run as a commit status and looks one up. It reaches GitHub only through
`gh`, started through `run_gh`, the one seam a test replaces. It writes the
markers the issues have always carried (`l5-sync-key: `, `l5-path: `,
`l5-payload: `, and the `l5-story-begin`/`l5-story-end` regions), so an issue
filed by an earlier command and one filed by this adapter are one body of issues.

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

import base64
import json
import os
import re
import time
from dataclasses import dataclass

import adapters
import launching
import process_tree
import tracker

NAME = "github"

#: The markers an item's body carries; sync writes them and query searches them.
PATH_MARKER_PREFIX = "l5-path: "
PAYLOAD_MARKER_PREFIX = "l5-payload: "
KEY_MARKER_PREFIX = "l5-sync-key: "

CATEGORY_LABEL_COLOR = "ededed"
#: The most labels the filing's read of the repository's labels asks for; a
#: page holding this many without the filing label is a failure to know.
LABEL_READ_LIMIT = 1000
PASS_CONTEXT = "l5/suite-pass"
PASS_TEXT_LIMIT = 140
ERROR_TAIL_LENGTH = 2048
TRANSIENT = 75
JOB_NAMES = (tracker.SYNC, tracker.QUERY, tracker.ITEM, tracker.PASS, tracker.LOOKUP)

#: The most results one GitHub issue search answers, however many are asked
#: for: GitHub documents that its search "provides up to 1,000 results for each
#: search" (REST API, "Search", About search). A page cut at this cap holds
#: fewer issues than a larger search_limit, so it would read as complete;
#: search_limit is therefore refused above it when the configuration is read.
SEARCH_RESULT_CAP = 1000

_T = adapters.TEXT
SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("project", _T, "", "The project board's number or URL; empty means no board."),
    adapters.Setting("project_owner", _T, "@me", "Who owns the project board."),
    adapters.Setting("status_field", _T, "Status", "The board's Status field, by name."),
    adapters.Setting("label", _T, "l5", "The label every filed issue carries."),
    adapters.Setting("category_label_prefix", _T, "l5-",
                     "The prefix a brief's category label is applied under."),
    adapters.Setting("new_item_column", _T, "",
                     "The column a newly filed item lands in where nothing routes it elsewhere."),
    adapters.Setting("review_column", _T, "", "The column a brief lands in for review."),
    adapters.Setting("deferred_column", _T, "",
                     "The column a deferred brief lands in; empty turns routing off."),
    adapters.Setting("deferring_categories", adapters.TEXT_LIST, (),
                     "The categories whose briefs are deferred."),
    adapters.Setting("overriding_path_prefixes", adapters.TEXT_LIST, (),
                     "Path prefixes whose briefs go to review rather than being deferred."),
    adapters.Setting("category_field", _T, "", "The board field a brief's category is written to."),
    adapters.Setting("severity_field", _T, "", "The board field a brief's severity is written to."),
    adapters.Setting("confidence_field", _T, "", "The board field a brief's confidence is written to."),
    adapters.Setting("effort_field", _T, "", "The board field a brief's effort is written to."),
    adapters.Setting("workflow_field", _T, "", "The board field a brief's workflow is written to."),
    adapters.Setting("area_field", _T, "", "The board field a brief's area is written to."),
    adapters.Setting("planning_column", _T, "Planning", "The column for a story being planned."),
    adapters.Setting("planned_column", _T, "Planned", "The column for a planned story."),
    adapters.Setting("in_progress_column", _T, "In progress", "The column for a story being run."),
    adapters.Setting("ready_to_merge_column", _T, "Ready to merge",
                     "The column for a story whose run is complete."),
    adapters.Setting("trusted_accounts", adapters.TEXT_LIST, (),
                     "Accounts whose pass is trusted beside the owner and github-actions[bot]."),
    adapters.Setting("search_limit", adapters.POSITIVE_INTEGER, 500,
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
    adapters.Setting("read_attempts", adapters.POSITIVE_INTEGER, 3,
                     "How many times a refused read is asked."),
    adapters.Setting("read_retry_seconds", adapters.NON_NEGATIVE_NUMBER, 1.0,
                     "How long to wait before a refused read is asked again."),
)


# --- the one service seam ------------------------------------------------

@dataclass(frozen=True)
class GhResult:
    """What one gh call answered."""

    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False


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

class _Fail(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class _Expired(Exception):
    """The job's bound passed."""


def _tail(text: str) -> str:
    text = (text or "").strip()
    if len(text) <= ERROR_TAIL_LENGTH:
        return text
    return "…" + text[-ERROR_TAIL_LENGTH:]


def _said(result: GhResult) -> str:
    said = _tail(result.stderr)
    return f": {said}" if said else ""


def _text(value) -> str:
    """A payload value as text the way `tostring` reads it; absent is empty."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.rstrip("\n")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _compact(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def same_field_name(left: str, right: str) -> bool:
    """The one rule that matches a configured field name to a board's."""
    return left.replace(" ", "").casefold() == right.replace(" ", "").casefold()


def recorded_payload(body: str, marker: str):
    """The payload last recorded under `marker`, None where none; raises if undecodable."""
    start, end = f"<!-- {marker}", " -->"
    found = None
    for line in body.split("\n"):
        line = line.rstrip("\r")
        if line.startswith(start) and line.endswith(end):
            found = line[len(start):-len(end)]
    if found is None:
        return None
    return json.loads(base64.b64decode(found, validate=True).decode("utf-8"))


def _json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


class _Job:
    """One job's state: its bound, its settings and what it has said so far."""

    def __init__(self, settings: dict, timeout: float, cwd, env):
        self.settings = settings
        self.cwd = cwd
        self.env = env
        self.deadline = time.monotonic() + timeout
        self.err: list[str] = []
        self.out: list[str] = []
        self.project_id = ""
        self.fields: dict | None = None
        self.item_values: dict | None = None
        self.item_id = ""
        self.fail_code = 1

    def say(self, line: str) -> None:
        self.err.append(line)

    def fail(self, message: str):
        raise _Fail(self.fail_code, message)

    def gh(self, args: list[str], *, input: bytes | None = None) -> GhResult:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise _Expired()
        result = run_gh(args, input=input, timeout=left, cwd=self.cwd, env=self.env)
        if result.timed_out:
            raise _Expired()
        return result

    def read(self, args: list[str]) -> GhResult:
        """A read, asked again on a non-zero exit up to `read_attempts` times."""
        attempts = max(1, int(self.settings["read_attempts"]))
        attempt = 1
        while True:
            result = self.gh(args)
            if result.returncode == 0 or attempt >= attempts:
                return result
            pause = min(float(self.settings["read_retry_seconds"]),
                        max(0.0, self.deadline - time.monotonic()))
            if pause > 0:
                time.sleep(pause)
            attempt += 1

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

def _routed_column(job: _Job, category: str, paths: list[str]) -> str:
    settings = job.settings
    if not settings["deferred_column"]:
        return settings["new_item_column"]
    column = settings["review_column"]
    prefixes = settings["overriding_path_prefixes"]
    if any(one.startswith(prefix) for one in paths for prefix in prefixes):
        return column
    if category in settings["deferring_categories"]:
        return settings["deferred_column"]
    return column


def _search_for_the_key(job: _Job, marker: str) -> tuple[bool, str, GhResult]:
    result = job.read(["issue", "list", "--search", f'"{marker}"', "--state", "all",
                       "--limit", "1", "--json", "url", "--jq", '.[0].url // ""'])
    return result.returncode == 0, result.stdout.strip(), result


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
    entry = _json(question.decode("utf-8", "replace"))
    if not isinstance(entry, dict):
        raise _Fail(1, "the entry on stdin is not a JSON document")
    key = _text(entry.get("key")) or (job.env or os.environ).get("L5_SYNC_KEY", "")
    if not key:
        raise _Fail(1, "the entry carries no key; there is no key to be idempotent on")
    payload = entry.get("payload")
    payload = payload if isinstance(payload, dict) else {}

    title = _text(payload.get("title")) or f"l5: {key}"
    body = _text(payload.get("body"))
    category, severity, confidence, effort, workflow, area = (
        _text(payload.get(name)) for name in
        ("category", "severity", "confidence", "effort", "workflow", "area"))

    marker = f"{KEY_MARKER_PREFIX}{key}"
    body += f"\n\n<!-- {marker} -->"
    raw_paths = payload.get("paths")
    paths = [one for one in (_text(p) for p in raw_paths) if one] \
        if isinstance(raw_paths, list) else []
    for one in paths:
        body += f"\n<!-- {PATH_MARKER_PREFIX}{one} -->"
    status_option = _routed_column(job, category, paths)
    encoded = base64.b64encode(_compact(payload).encode("utf-8")).decode("ascii")
    body += f"\n\n<!-- {PAYLOAD_MARKER_PREFIX}{encoded} -->"

    ok, existing, result = _search_for_the_key(job, marker)
    if not ok:
        job.fail(f"the search for {key} failed, so nothing was created{_said(result)}")
    own_key = True
    if existing:
        url = existing
    else:
        aliases = entry.get("aliases")
        landed_on = ""
        for alias in ([_text(a) for a in aliases] if isinstance(aliases, list) else []):
            if not alias:
                continue
            ok, landed_on, result = _search_for_the_key(job, f"{KEY_MARKER_PREFIX}{alias}")
            if not ok:
                job.fail(f"the search for {alias}, a key {key} may already be filed "
                         f"under, failed, so nothing was created{_said(result)}")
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
            job.fail(f"the issue could not be created{_said(created)}"
                     f"{': ' + _tail(created.stdout) if not created.stderr.strip() and created.stdout.strip() else ''}")
        urls = re.findall(r"https://\S+", created.stdout + "\n" + created.stderr)
        if not urls:
            job.fail("the issue was created but named no URL")
        url = urls[-1]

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

    blockers = entry.get("blockers")
    if blockers is not None:
        if not isinstance(blockers, list) or not all(
                isinstance(one, (str, int)) and not isinstance(one, bool) for one in blockers):
            raise _Fail(1, "the entry's blockers are not a list of issue references")
        wanted = [str(one).strip() for one in blockers if str(one).strip()]
        if wanted and own_key:
            _record_blockers(job, url, wanted)
    return url


# ==========================================================================
# query
# ==========================================================================

def _search_issues(job: _Job, search: str) -> GhResult:
    return job.read(["issue", "list", "--search", search, "--state", "all",
                     "--limit", str(job.settings["search_limit"]),
                     "--json", "number,title,body,url,state,stateReason"])


def _page(result: GhResult):
    if result.returncode != 0:
        return None
    page = _json(result.stdout)
    return page if isinstance(page, list) else None


def _query_batch(job: _Job, batch: list[str], found: list) -> None:
    limit = int(job.settings["search_limit"])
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
                     "is not known")
        found.extend(page)


def _fetch(job: _Job, key: str) -> str:
    result = job.read(["issue", "view", key, "--json", "body,number"])
    document = _json(result.stdout) if result.returncode == 0 else None
    if not isinstance(document, dict):
        job.fail(f"the item {key} could not be read, so its brief is not known{_said(result)}")
    try:
        brief = recorded_payload(str(document.get("body") or ""), PAYLOAD_MARKER_PREFIX)
    except Exception:  # noqa: BLE001 - an undecodable payload is this answer's failure
        job.fail(f"the payload recorded against {key} could not be decoded")
    number = str(document.get("number"))
    answer = {"key": number, "label": f"#{number}"}
    if brief is not None:
        answer["brief"] = brief
    return _compact(answer)


def _item_of(issue: dict, asked: list[str]) -> dict:
    body = str(issue.get("body") or "")
    url = issue.get("url")
    kept = [line for line in body.split("\n")
            if f"<!-- {PATH_MARKER_PREFIX}" not in line
            and f"<!-- {PAYLOAD_MARKER_PREFIX}" not in line]
    item = {
        "key": url if url else str(issue.get("number")),
        "title": str(issue.get("title") or ""),
        "summary": "\n".join(kept),
        "paths": [one for one in asked if f"<!-- {PATH_MARKER_PREFIX}{one} -->" in body],
    }
    try:
        kind = recorded_payload(body, PAYLOAD_MARKER_PREFIX).get("category")
    except Exception:  # noqa: BLE001 - no usable payload is no kind
        kind = None
    if isinstance(kind, str) and kind:
        item["category"] = kind
    return item


def _query(job: _Job, question: bytes) -> str:
    document = _json(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        raise _Fail(1, "the question on stdin is not a JSON document")
    key = _text(document.get("key"))
    if key:
        return _fetch(job, key)
    asked = document.get("paths", [])
    if not isinstance(asked, list):
        raise _Fail(1, "the question on stdin is not a JSON document carrying paths")
    asked = [one for one in asked if isinstance(one, str)]
    paths = [one for one in asked if one]
    if not paths:
        return '{"items":[]}'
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
    items = [_item_of(wanted[url], asked) for url in sorted(wanted)]
    return _compact({"items": items})


# ==========================================================================
# item
# ==========================================================================

def _item(job: _Job, question: bytes) -> None:
    settings = job.settings
    document = _json(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        raise _Fail(1, "the question on stdin is not a JSON document")
    key = _text(document.get("key")) or (job.env or os.environ).get("L5_ITEM_KEY", "")
    if not key:
        job.fail("no item key was given; there is nothing to publish onto")
    story_id = _text(document.get("story_id"))
    if not story_id:
        job.fail("the question named no story id, so nothing could be marked with one")
    projection = _text(document.get("document"))
    status = _text(document.get("status"))
    if not projection and not status:
        job.fail("the question carried neither a document nor a status; "
                 f"there was nothing to do to {key}")

    if projection:
        begin = f"<!-- l5-story-begin: {story_id} -->"
        end = f"<!-- l5-story-end: {story_id} -->"
        read = job.read(["issue", "view", key, "--json", "body", "--jq", ".body // \"\""])
        if read.returncode != 0:
            job.fail(f"the item {key} could not be read, so nothing was published onto it"
                     f"{_said(read)}")
        kept, skipping = [], False
        for line in read.stdout.rstrip("\n").split("\n") if read.stdout.strip("\n") else []:
            if begin in line:
                skipping = True
            elif end in line:
                skipping = False
            elif not skipping:
                kept.append(line)
        updated = ("\n".join(kept).rstrip("\n") + "\n" + f"\n{begin}\n\n" + projection
                   + f"\n\n{end}\n")
        edited = job.gh(["issue", "edit", key, "--body-file", "-"], input=updated.encode("utf-8"))
        if edited.returncode != 0:
            job.fail(f"the item {key} could not be updated, so {story_id} was not "
                     f"published onto it{_said(edited)}")

    option = ""
    if status:
        columns = {"planning": settings["planning_column"],
                   "planned": settings["planned_column"],
                   "in_progress": settings["in_progress_column"],
                   "ready_to_merge": settings["ready_to_merge_column"]}
        if status not in columns:
            job.fail(f"the status {status} is not one this command knows an option for, "
                     f"so {key} was not moved")
        option = columns[status]
        if not option:
            job.fail(f"this copy names no board option for {status}, so {key} was not moved")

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

_URL_FORMS = (
    re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://(?:[^@/]+@)?([^/:]+)(?::[0-9]+)?/(.+)$"),
    re.compile(r"^(?:[^@/:]+@)?([^/:]+):([^/].*)$"),
)


def repository_of_url(url: str) -> tuple[str, str]:
    """The host and owner/name a remote URL names, or ("", "") where it names no host."""
    for form in _URL_FORMS:
        found = form.match(url.strip())
        if found:
            host, path = found.group(1), found.group(2)
            path = re.sub(r"\.git$", "", path)
            return host, re.sub(r"/$", "", path)
    return "", ""


def _repository(question: dict) -> tuple[str, str] | None:
    repo, host = _text(question.get("repo")), _text(question.get("host"))
    if not repo:
        url = _text(question.get("remote_url"))
        if not url:
            return None
        host, repo = repository_of_url(url)
        if not repo:
            return None
    if repo.count("/") != 1 or repo.startswith("/") or repo.endswith("/"):
        return None
    return host, repo


def _api(host: str, args: list[str]) -> list[str]:
    if host and host != "github.com":
        return ["api", "--hostname", host, *args]
    return ["api", *args]


def pass_text(tree: str, runner: str) -> str:
    text = f"tree {tree}; runner {runner}" if runner else f"tree {tree}"
    return text[:PASS_TEXT_LIMIT]


def _pass(job: _Job, question: bytes) -> None:
    document = _json(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        job.fail("the question on stdin is not a JSON document")
    commit, tree = _text(document.get("commit")), _text(document.get("tree"))
    runner = _text(document.get("runner_version"))
    if not commit:
        job.fail("the question named no commit, so no pass was recorded")
    if not tree:
        job.fail("the question named no tree, so no pass was recorded")
    where = _repository(document)
    if where is None:
        job.fail("the question names no repository a status could be posted in, so no "
                 f"pass was recorded on {commit}")
    host, repo = where
    posted = job.gh(_api(host, ["--method", "POST", f"repos/{repo}/statuses/{commit}",
                                "-f", "state=success", "-f", f"context={PASS_CONTEXT}",
                                "-f", f"description={pass_text(tree, runner)}"]))
    if posted.returncode != 0:
        job.fail(f"the pass could not be posted on {commit} in {repo}{_said(posted)}")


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
    document = _json(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        job.fail("the question on stdin is not a JSON document")
    tree, prefix = _text(document.get("tree")), _text(document.get("version_prefix"))
    commits = document.get("commits")
    commits = [c for c in commits if isinstance(c, str) and c] if isinstance(commits, list) else []
    if not tree:
        job.fail("the question named no tree, so no pass can name it")
    where = _repository(document)
    if where is None:
        job.fail("the question names no repository to look for a pass in")
    host, repo = where
    owner = repo.split("/")[0]
    trusted = {owner, "github-actions[bot]", *job.settings["trusted_accounts"]}
    unread: list[tuple[str, str]] = []
    for commit in commits:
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
                    and (creator.get("login") or "") in trusted):
                parts = re.fullmatch(r"tree ([0-9a-f]+)(?:; runner (.*))?",
                                     str(status.get("description") or ""))
                if (parts and parts.group(1) == tree
                        and (not prefix or (parts.group(2) or "").startswith(prefix))):
                    return _compact({
                        "commit": commit, "creator": creator.get("login"),
                        "description": status.get("description"),
                        "created_at": status.get("created_at"), "url": status.get("url")})
    if unread:
        # Each unread commit carries the tail of what gh said when its read was
        # refused, so the failure says why and not only which.
        said = "".join(f"; {commit}{words}" for commit, words in unread if words)
        job.fail(f"no trusted pass names tree {tree} in {repo}; the statuses of "
                 f"{' '.join(commit for commit, _ in unread)} could not be read, "
                 f"which is no pass either{said}")
    job.fail(f"no trusted pass names tree {tree} on the commits asked about in {repo}")


# ==========================================================================
# the runner
# ==========================================================================

def _bytes(lines: list[str]) -> bytes:
    return "".join(f"{line}\n" for line in lines).encode("utf-8")


def run_job(job: str, question: bytes, settings: dict, *, timeout: float,
            cwd: str | None = None, env: dict | None = None,
            stdout_limit=None, stderr_limit=None) -> tracker.Outcome:
    """Carry out one job as a command would: an exit status, stdout and stderr."""
    if job not in JOB_NAMES:
        return tracker.Outcome(1, stderr=_bytes([
            f"the job {job} is not one this adapter answers to; it answers to one of: "
            + ", ".join(JOB_NAMES)]))
    state = None
    try:
        state = _Job(settings, timeout, cwd, env)
        code = 0
        if job == tracker.SYNC:
            state.out.append(_sync(state, question))
        elif job == tracker.QUERY:
            state.out.append(_query(state, question))
        elif job == tracker.ITEM:
            _item(state, question)
        elif job == tracker.PASS:
            _pass(state, question)
        else:
            state.out.append(_lookup(state, question))
    except _Expired:
        return tracker.Outcome(None, _bytes(state.out) if state else b"",
                               _bytes(state.err) if state else b"", timed_out=True)
    except _Fail as failure:
        code = failure.code
        state.say(failure.message)
        state.out = []
    except Exception as error:  # noqa: BLE001 - a job answers; it never raises
        code = TRANSIENT if job == tracker.SYNC else 1
        if state is None:
            return tracker.Outcome(code, stderr=_bytes([f"{type(error).__name__}: {error}"]))
        state.say(f"{job} failed: {type(error).__name__}: {error}")
    out, err = _bytes(state.out), _bytes(state.err)
    if stdout_limit is not None:
        out = out[:stdout_limit]
    if stderr_limit is not None:
        err = err[-stderr_limit:]
    return tracker.Outcome(code, out, err)


ADAPTER = adapters.Adapter(name=NAME, settings=SETTINGS, runner=run_job)
