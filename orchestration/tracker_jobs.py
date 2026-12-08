"""What every built-in tracker adapter's jobs share, whichever tracker answers them.

The GitHub adapter (`github_tracker`) and the GitLab adapter (`gitlab_tracker`)
carry out the same seven jobs — sync, query, item, pass, lookup, setup and
close — against different services. Everything about those jobs that is not
about a service is here, once, and both adapters use it:

- **the markers** an item's body carries (`l5-sync-key: `, `l5-path: `,
  `l5-payload: `, and the `l5-story-begin`/`l5-story-end` projection region),
  how a filed body is composed from an entry and how a recorded payload and a
  filed item are read back out of one;
- **the issue filed under a key**: of the issues a search for the key
  answered, the earliest filed whose body carries the key's marker as a line
  of its own (`issue_filed_under`);
- **how each job's question is read**, with the words a malformed one is
  refused in;
- **the key a fetch answers**: a key written as a number, or as `#` and a
  number, is that number; an issue's address is its number where the issue
  is in the project or repository a bare number resolves to, and its address
  otherwise, so the key always names the issue when handed back;
- **the routing** of a newly filed item's column, and the mapping of a story's
  moment to its column;
- **the pass text** a passing suite run is recorded under, and the reading of
  it back;
- **the reading of a remote URL** into the host and path it names, and of
  the server a push address reaches: for an address git reaches over SSH,
  the server ssh says it would connect to for that host, as gh and glab read
  the same addresses, with each adapter's own server for SSH over port 443
  read as its main server. `run_ssh` is the one place ssh is started, found
  by `launching.ssh_command` and run through `process_tree.run_bounded`
  inside the time the job has left, and only ever asked to print the
  settings it would use, never to connect;
- **the frame a job runs in**: its bound, a read asked again up to
  `read_attempts` times and a write made once, the failure vocabulary — exit
  75 for a sync, so the entry stays pending, and 1 for every other job — and
  the bounded tail of what the service's tool said;
- **the setup answer's shape**: what the tracker still needs set up, each
  with what goes wrong until it is done and where to do it, and the checks
  the adapter could not make (`setup_answer`, `read_setup_answer`), and the
  setup items both adapters derive from their settings alike;
- **the close**: whether closing merged briefs is switched off, which keys
  name an issue the adapter closes, and the order of reading the state and
  closing (`close_brief`), each adapter supplying the read and the close.

A setting both adapters declare with one name, kind, default and meaning is
declared here once, and each adapter puts it in its own declaration. What a
service is reached through, how it is searched and what it calls a board stays
with each adapter.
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

#: The markers an item's body carries; sync writes them and query reads them.
PATH_MARKER_PREFIX = "l5-path: "
PAYLOAD_MARKER_PREFIX = "l5-payload: "
KEY_MARKER_PREFIX = "l5-sync-key: "

#: What opens and closes a story's projection region, with the story id after.
STORY_BEGIN_PREFIX = "l5-story-begin: "
STORY_END_PREFIX = "l5-story-end: "

PASS_CONTEXT = "l5/suite-pass"
PASS_TEXT_LIMIT = 140
ERROR_TAIL_LENGTH = 2048
TRANSIENT = 75
JOB_NAMES = (tracker.SYNC, tracker.QUERY, tracker.ITEM, tracker.PASS, tracker.LOOKUP,
             tracker.SETUP, tracker.CLOSE)

#: The parts of a brief's classification an adapter may write, in the order
#: an entry's payload names them.
CLASSIFICATION = ("category", "severity", "confidence", "effort", "workflow", "area")

#: The tokens a story's moment is named by, and the setting naming its column.
MOMENT_COLUMNS = {
    "planning": "planning_column",
    "planned": "planned_column",
    "in_progress": "in_progress_column",
    "ready_to_merge": "ready_to_merge_column",
}

_T = adapters.TEXT

#: The filing label and the prefix of a brief's category label.
FILING_SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("label", _T, "l5", "The label every filed issue carries."),
    adapters.Setting("category_label_prefix", _T, "l5-",
                     "The prefix a brief's category label is applied under."),
)

#: The routing setting whose emptiness turns routing off, and the routing
#: settings a newly filed item's column is read from.
DEFERRED_COLUMN_KEY = "deferred_column"
ROUTED_COLUMN_KEYS = ("new_item_column", "review_column", DEFERRED_COLUMN_KEY)

#: Where a newly filed item lands, read by `routed_column`.
ROUTING_SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("new_item_column", _T, "",
                     "The column a newly filed brief lands in while routing is off; "
                     "empty puts it in no column."),
    adapters.Setting("review_column", _T, "",
                     "The column a brief routed for review lands in while routing is "
                     "on; empty puts it in no column."),
    adapters.Setting(DEFERRED_COLUMN_KEY, _T, "",
                     "The column a deferred brief lands in; empty turns routing off."),
    adapters.Setting("deferring_categories", adapters.TEXT_LIST, (),
                     "Briefs of these kinds are deferred while routing is on, unless a "
                     "path they carry begins with one of overriding_path_prefixes."),
    adapters.Setting("overriding_path_prefixes", adapters.TEXT_LIST, (),
                     "A brief carrying a path that begins with one of these is sent to "
                     "review instead of being deferred."),
)

#: The column for each of a story's moments, read by `moment_column`.
MOMENT_SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("planning_column", _T, "Planning",
                     "The column a story's item is moved to as it is being planned."),
    adapters.Setting("planned_column", _T, "Planned",
                     "The column a story's item is moved to once it is planned."),
    adapters.Setting("in_progress_column", _T, "In progress",
                     "The column a story's item is moved to as it is run."),
    adapters.Setting("ready_to_merge_column", _T, "Ready to merge",
                     "The column a story's item is moved to once its run is complete."),
)

#: How a refused read is asked again, read by `Job.read`.
READ_SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("read_attempts", adapters.POSITIVE_INTEGER, 3,
                     "How many times a refused read is asked. A write is made "
                     "exactly once."),
    adapters.Setting("read_retry_seconds", adapters.NON_NEGATIVE_NUMBER, 1.0,
                     "How many seconds apart a refused read is asked again."),
)

#: The setting that switches closing a merged story's brief on or off, read
#: by `close_brief` and by l5-init, which installs the workflow an adapter
#: offers only where it reads yes.
CLOSE_MERGED_BRIEFS_KEY = "close_merged_briefs"
CLOSE_ON = "yes"
CLOSE_OFF = "no"
CLOSE_SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting(
        CLOSE_MERGED_BRIEFS_KEY, _T, CLOSE_ON,
        "Whether the brief a story was planned from is closed once a push to "
        "the default branch brings that story's plan there. yes closes it, "
        "through l5-tracker close, and l5-init installs the workflow this "
        "tracker offers for it where it offers one and nothing is at its "
        "path; no closes nothing, and l5-init installs nothing for it, so a "
        "deleted workflow stays deleted. Only a brief in this repository is "
        "closed; one recorded as another repository's issue address stays "
        "open, and nothing else is written on the issue.",
        choices=(CLOSE_ON, CLOSE_OFF)),
)


# --- what one call of a service's tool answered --------------------------

@dataclass(frozen=True)
class ToolResult:
    """What one call of a service's command-line tool answered."""

    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False


# --- small helpers -------------------------------------------------------

class Failure(Exception):
    """A job's failure, with the exit code it answers with."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Expired(Exception):
    """The job's bound passed."""


def tail(text: str) -> str:
    """The last of what a tool said, bounded, with the bound made visible."""
    text = (text or "").strip()
    if len(text) <= ERROR_TAIL_LENGTH:
        return text
    return "…" + text[-ERROR_TAIL_LENGTH:]


def said(result: ToolResult) -> str:
    """What a tool said on stderr, as a clause a failure ends with."""
    words = tail(result.stderr)
    return f": {words}" if words else ""


def said_or_printed(result: ToolResult) -> str:
    """What a tool said on stderr, or where it said nothing there, what it printed."""
    if result.stderr.strip() or not result.stdout.strip():
        return said(result)
    return f": {tail(result.stdout)}"


def text(value) -> str:
    """A payload value as text the way `tostring` reads it; absent is empty."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.rstrip("\n")
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def compact(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def parsed(words: str):
    """A JSON document, or None where `words` is not one."""
    try:
        return json.loads(words)
    except ValueError:
        return None


def marker_line(marker: str) -> str:
    """The line a body carries `marker` on."""
    return f"<!-- {marker} -->"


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


def carries_key_marker(body: str, key: str) -> bool:
    """Whether `body` carries the key marker for `key` as a line of its own."""
    wanted = marker_line(f"{KEY_MARKER_PREFIX}{key}")
    return any(line.rstrip() == wanted for line in (body or "").split("\n"))


def _issue_number(value) -> int:
    """An issue's number as a whole number to order by; one that is not a
    whole number orders first, as the GitLab adapter's lookup always took it."""
    return int(value) if str(value).isdigit() else 0


def issue_filed_under(issues, key: str, *, body: str, number: str) -> dict | None:
    """The issue filed under `key` among `issues`, the issues a search for
    the key answered: the lowest-numbered of those whose body carries the
    key's marker as a line of its own (`carries_key_marker`), or None where
    none does.

    A tracker's search over-matches — it may answer an issue that carries the
    key elsewhere, in its title, its comments, its prose or a longer key's
    marker — so an
    issue is taken as filed under the key only where its body carries the
    marker itself. Where several do, the earliest filed is the one, and it is
    chosen by number rather than by the order the search answered in, which
    need not be the order the issues were filed in. `body` and `number` name
    the fields of an issue holding its body and its number in the service's
    answer; an item that is not an issue is passed over.
    """
    held = [one for one in issues if isinstance(one, dict)
            and carries_key_marker(str(one.get(body) or ""), key)]
    if not held:
        return None
    return min(held, key=lambda one: _issue_number(one.get(number, "")))


# --- the frame a job runs in ---------------------------------------------

class Job:
    """One job's state: its bound, its settings and what it has said so far.

    An adapter's own job class names the service in `service`, which starts
    the adapter's tool once under the time the job has left; every call the
    job makes goes through `call`, or through `read` for one that only asks.
    `clock` is the module the job reads the time from and pauses through.
    """

    def __init__(self, settings: dict, timeout: float, cwd, env, *, clock=time):
        self.settings = settings
        self.cwd = cwd
        self.env = env
        self.clock = clock
        self.deadline = clock.monotonic() + timeout
        self.err: list[str] = []
        self.out: list[str] = []
        self.fail_code = 1

    def say(self, line: str) -> None:
        self.err.append(line)

    def fail(self, message: str):
        raise Failure(self.fail_code, message)

    def service(self, args: list[str], *, input: bytes | None, timeout: float) -> ToolResult:
        raise NotImplementedError

    def call(self, args: list[str], *, input: bytes | None = None) -> ToolResult:
        """One call of the service's tool, made once, inside the job's bound."""
        left = self.deadline - self.clock.monotonic()
        if left <= 0:
            raise Expired()
        result = self.service(args, input=input, timeout=left)
        if result.timed_out:
            raise Expired()
        return result

    def read(self, args: list[str]) -> ToolResult:
        """A read, asked again on a non-zero exit up to `read_attempts` times."""
        attempts = max(1, int(self.settings["read_attempts"]))
        attempt = 1
        while True:
            result = self.call(args)
            if result.returncode == 0 or attempt >= attempts:
                return result
            pause = min(float(self.settings["read_retry_seconds"]),
                        max(0.0, self.deadline - self.clock.monotonic()))
            if pause > 0:
                self.clock.sleep(pause)
            attempt += 1


def _bytes(lines: list[str]) -> bytes:
    return "".join(f"{line}\n" for line in lines).encode("utf-8")


def run(name: str, question: bytes, make_job, jobs: dict, *,
        stdout_limit=None, stderr_limit=None) -> tracker.Outcome:
    """Carry out one job as a command would: an exit status, stdout and stderr.

    `make_job` builds the adapter's job state; `jobs` maps each job name to
    the adapter's function answering it, which returns what it prints on
    stdout, or None where it prints nothing. A job past its bound answers as
    a command killed at it; a failure answers with its code and its words; and
    anything else a job raises answers 75 for a sync and 1 for the others.
    """
    if name not in JOB_NAMES:
        return tracker.Outcome(1, stderr=_bytes([
            f"the job {name} is not one this adapter answers to; it answers to one of: "
            + ", ".join(JOB_NAMES)]))
    state = None
    try:
        state = make_job()
        code = 0
        answered = jobs[name](state, question)
        if answered is not None:
            state.out.append(answered)
    except Expired:
        return tracker.Outcome(None, _bytes(state.out) if state else b"",
                               _bytes(state.err) if state else b"", timed_out=True)
    except Failure as failure:
        code = failure.code
        state.say(failure.message)
        state.out = []
    except Exception as error:  # noqa: BLE001 - a job answers; it never raises
        code = TRANSIENT if name == tracker.SYNC else 1
        if state is None:
            return tracker.Outcome(code, stderr=_bytes([f"{type(error).__name__}: {error}"]))
        state.say(f"{name} failed: {type(error).__name__}: {error}")
    out, err = _bytes(state.out), _bytes(state.err)
    if stdout_limit is not None:
        out = out[:stdout_limit]
    if stderr_limit is not None:
        err = err[-stderr_limit:]
    return tracker.Outcome(code, out, err)


# --- sync ----------------------------------------------------------------

def routed_column(settings: dict, category: str, paths: list[str]) -> str:
    """The column a newly filed item lands in, by its category and paths."""
    if not settings["deferred_column"]:
        return settings["new_item_column"]
    column = settings["review_column"]
    prefixes = settings["overriding_path_prefixes"]
    if any(one.startswith(prefix) for one in paths for prefix in prefixes):
        return column
    if category in settings["deferring_categories"]:
        return settings["deferred_column"]
    return column


@dataclass(frozen=True)
class Entry:
    """One entry a sync job is handed, read for filing.

    `body` is the body an item is filed with, the markers composed into it;
    `marker` is the key marker it carries; `column` is the column routing
    chose; `classification` holds each of `CLASSIFICATION` as text, empty
    where the payload names none; `document` is the entry as handed over.
    """

    key: str
    title: str
    body: str
    marker: str
    paths: tuple[str, ...]
    classification: dict
    column: str
    aliases: tuple[str, ...]
    document: dict


def read_entry(job: Job, question: bytes) -> Entry:
    """The entry on stdin, read and composed for filing, or the reason it cannot be."""
    entry = parsed(question.decode("utf-8", "replace"))
    if not isinstance(entry, dict):
        raise Failure(1, "the entry on stdin is not a JSON document")
    key = text(entry.get("key")) or (job.env or os.environ).get("L5_SYNC_KEY", "")
    if not key:
        raise Failure(1, "the entry carries no key; there is no key to be idempotent on")
    payload = entry.get("payload")
    payload = payload if isinstance(payload, dict) else {}

    title = text(payload.get("title")) or f"l5: {key}"
    body = text(payload.get("body"))
    classification = {name: text(payload.get(name)) for name in CLASSIFICATION}

    marker = f"{KEY_MARKER_PREFIX}{key}"
    body += f"\n\n{marker_line(marker)}"
    raw_paths = payload.get("paths")
    paths = [one for one in (text(p) for p in raw_paths) if one] \
        if isinstance(raw_paths, list) else []
    for one in paths:
        body += f"\n{marker_line(PATH_MARKER_PREFIX + one)}"
    column = routed_column(job.settings, classification["category"], paths)
    encoded = base64.b64encode(compact(payload).encode("utf-8")).decode("ascii")
    body += f"\n\n{marker_line(PAYLOAD_MARKER_PREFIX + encoded)}"

    aliases = entry.get("aliases")
    aliases = [text(one) for one in aliases] if isinstance(aliases, list) else []
    return Entry(key=key, title=title, body=body, marker=marker, paths=tuple(paths),
                 classification=classification, column=column,
                 aliases=tuple(one for one in aliases if one), document=entry)


def wanted_blockers(entry: Entry) -> list[str] | None:
    """The blockers the entry was handed with, None where it was handed none."""
    blockers = entry.document.get("blockers")
    if blockers is None:
        return None
    if not isinstance(blockers, list) or not all(
            isinstance(one, (str, int)) and not isinstance(one, bool) for one in blockers):
        raise Failure(1, "the entry's blockers are not a list of issue references")
    return [str(one).strip() for one in blockers if str(one).strip()]


# --- query ---------------------------------------------------------------

@dataclass(frozen=True)
class Query:
    """A query question: a key to fetch, or the paths dedupe asks about."""

    key: str
    asked: tuple[str, ...]
    paths: tuple[str, ...]


def read_query(question: bytes) -> Query:
    """The question on stdin, or the reason it is not one."""
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        raise Failure(1, "the question on stdin is not a JSON document")
    key = text(document.get("key"))
    if key:
        return Query(key, (), ())
    asked = document.get("paths", [])
    if not isinstance(asked, list):
        raise Failure(1, "the question on stdin is not a JSON document carrying paths")
    asked = [one for one in asked if isinstance(one, str)]
    return Query("", tuple(asked), tuple(one for one in asked if one))


NO_ITEMS = '{"items":[]}'

#: A key written as an issue's number, or as `#` and its number.
_NUMBER = re.compile(r"^#?([0-9]+)$")


def number_form(key: str) -> str | None:
    """The number `key` is written as, where it is a number or `#` and a
    number, and None where it is written any other way, such as an address.

    A key in this form names an issue of the project or repository a bare
    number resolves to, and nothing more is asked to know which."""
    found = _NUMBER.match(key.strip())
    return found.group(1) if found else None


def uncompared(job: Job, key: str, home: str, why: str):
    """Fail a fetch whose issue could not be compared with `home`, the project
    or repository a bare number resolves to; `why` ends the failure."""
    job.fail(f"whether the item {key} is in {home} could not be established, so no key "
             f"is answered for it{why}")


def fetched(job: Job, key: str, number: str, body: str, *, address: str,
            is_home, home: str) -> str:
    """The fetch question's answer: the key the item is recorded under, its
    label and the brief recorded on it.

    The key is the one that names the item when it is handed back to the same
    adapter's item job, decided once here for every adapter:

    - a key in `number_form` is answered `number`, and nothing more is asked;
    - any other key, an issue's address, is answered `number` where `is_home`
      establishes that the issue is in `home`, the project or repository a
      bare number resolves to, and otherwise `address`, the issue's address as
      the service answered it, never the key as typed;
    - where `is_home` cannot establish which, it fails the fetch through
      `uncompared`, and where the issue is elsewhere and the service answered
      no address for it, the fetch fails here; either way no key is answered.

    `is_home` is called only for a key not in number form, so a fetch by a
    number makes no request beyond reading the issue. The label is always `#`
    and the number.
    """
    try:
        brief = recorded_payload(body, PAYLOAD_MARKER_PREFIX)
    except Exception:  # noqa: BLE001 - an undecodable payload is this answer's failure
        job.fail(f"the payload recorded against {key} could not be decoded")
    if number_form(key) is not None or is_home():
        answered = number
    elif address:
        answered = address
    else:
        job.fail(f"the item {key} is not in {home}, and no address was answered for it, "
                 "so no key names it")
    answer = {"key": answered, "label": f"#{number}"}
    if brief is not None:
        answer["brief"] = brief
    return compact(answer)


def filed_item(key: str, title: str, body: str, asked) -> dict:
    """One item of the dedupe answer: the asked paths it carries, its body without
    path or payload markers, and its kind from the recorded payload."""
    kept = [line for line in body.split("\n")
            if f"<!-- {PATH_MARKER_PREFIX}" not in line
            and f"<!-- {PAYLOAD_MARKER_PREFIX}" not in line]
    item = {
        "key": key,
        "title": title,
        "summary": "\n".join(kept),
        "paths": [one for one in asked if marker_line(PATH_MARKER_PREFIX + one) in body],
    }
    try:
        kind = recorded_payload(body, PAYLOAD_MARKER_PREFIX).get("category")
    except Exception:  # noqa: BLE001 - no usable payload is no kind
        kind = None
    if isinstance(kind, str) and kind:
        item["category"] = kind
    return item


def items_answer(items: list[dict]) -> str:
    return compact({"items": items})


# --- item ----------------------------------------------------------------

@dataclass(frozen=True)
class ItemQuestion:
    """An item question: the item, the story, and a document, a status or both."""

    key: str
    story_id: str
    document: str
    status: str


def read_item_question(job: Job, question: bytes) -> ItemQuestion:
    """The item question on stdin, or the reason it cannot be acted on."""
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        raise Failure(1, "the question on stdin is not a JSON document")
    key = text(document.get("key")) or (job.env or os.environ).get("L5_ITEM_KEY", "")
    if not key:
        job.fail("no item key was given; there is nothing to publish onto")
    story_id = text(document.get("story_id"))
    if not story_id:
        job.fail("the question named no story id, so nothing could be marked with one")
    projection = text(document.get("document"))
    status = text(document.get("status"))
    if not projection and not status:
        job.fail("the question carried neither a document nor a status; "
                 f"there was nothing to do to {key}")
    return ItemQuestion(key, story_id, projection, status)


def with_projection(body: str, story_id: str, projection: str) -> str:
    """`body` with the story's earlier projection region replaced by `projection`.

    Every line outside the region is kept as it was, so the markers the sync
    and query jobs depend on are not disturbed; a body with no region gains
    one at its end.
    """
    begin = marker_line(f"{STORY_BEGIN_PREFIX}{story_id}")
    end = marker_line(f"{STORY_END_PREFIX}{story_id}")
    kept, skipping = [], False
    for line in body.rstrip("\n").split("\n") if body.strip("\n") else []:
        if begin in line:
            skipping = True
        elif end in line:
            skipping = False
        elif not skipping:
            kept.append(line)
    return ("\n".join(kept).rstrip("\n") + "\n" + f"\n{begin}\n\n" + projection
            + f"\n\n{end}\n")


def moment_column(job: Job, status: str, key: str) -> str:
    """The column a moment's token maps to, refusing an unknown token or no column."""
    if status not in MOMENT_COLUMNS:
        job.fail(f"the status {status} is not one this command knows an option for, "
                 f"so {key} was not moved")
    column = job.settings[MOMENT_COLUMNS[status]]
    if not column:
        job.fail(f"this copy names no board option for {status}, so {key} was not moved")
    return column


# --- pass and lookup -----------------------------------------------------

#: A remote URL with a scheme, `scheme://[user@]host[:port]/path`, and the
#: scp-like form git reaches over SSH, `[user@]host:path`.
_SCHEME_FORM = re.compile(
    r"^([A-Za-z][A-Za-z0-9+.-]*)://(?:[^@/]+@)?([^/:]+)(?::[0-9]+)?/(.+)$")
_SCP_FORM = re.compile(r"^(?:[^@/:]+@)?([^/:]+):([^/].*)$")

#: The schemes git reaches a remote over SSH by.
SSH_SCHEMES = ("ssh", "git+ssh", "ssh+git")


def _url_parts(url: str) -> tuple[str, str, bool]:
    """The host and path a remote URL names, and whether git reaches it over
    SSH; ("", "", False) where it names no host."""
    url = url.strip()
    found = _SCHEME_FORM.match(url)
    if found:
        return found.group(2), found.group(3), found.group(1).lower() in SSH_SCHEMES
    found = _SCP_FORM.match(url)
    if found:
        return found.group(1), found.group(2), True
    return "", "", False


def repository_of_url(url: str) -> tuple[str, str]:
    """The host and repository path a remote URL names, as written, or ("", "")
    where it names no host, as a local or relative path does.

    The host is the one the address carries. Where the server a push landed
    on is about to be used, `server_of_url` reads it instead, through SSH for
    an address git reaches over SSH.
    """
    host, path, _ = _url_parts(url)
    if not host:
        return "", ""
    path = re.sub(r"\.git$", "", path)
    return host, re.sub(r"/$", "", path)


# --- the server an SSH push address reaches ------------------------------

#: The option `ssh -G` prints the server it would connect to under.
SSH_SERVER_OPTION = "hostname"


@dataclass(frozen=True)
class Server:
    """The server a pass is posted on or looked for on, and, where it came
    from a push address git reaches over SSH and SSH either gave no answer
    for its host or was not asked because the host begins with - and could
    be read as an option, why: a clause a failure of the job carries beside
    the tool's own words; empty where SSH answered, or where the server did
    not come from an address git reaches over SSH."""

    host: str
    unanswered: str = ""

    @property
    def said(self) -> str:
        """Why SSH gave no answer for the host, or was not asked, as a clause
        a failure ends with, or ""."""
        return f"; {self.unanswered}" if self.unanswered else ""


def run_ssh(args: list[str], *, timeout: float, cwd=None, env=None) -> ToolResult:
    """Run ssh once with `args` under `timeout`. Every ssh start goes through here.

    The words are the ones `launching.ssh_command` answers, found by the rule
    gh and glab are found by, started through `process_tree.run_bounded`, the
    one bounded run, with an empty stdin, so ssh reads nothing of the
    harness's own.
    """
    try:
        argv = list(launching.ssh_command(environ=env if env is not None else os.environ))
        argv += list(args)
        run = process_tree.run_bounded(argv, timeout, input=b"", cwd=cwd, env=env)
    except launching.ProgramUnavailable as error:
        return ToolResult(None, "", f"ssh could not be started: {error}", False)
    except OSError as error:
        return ToolResult(None, "", f"ssh could not be started: {error}. "
                          f"{launching.SSH_GUIDANCE}", False)
    return ToolResult(run.returncode, process_tree.decoded(run.stdout),
                      process_tree.decoded(run.stderr), run.timed_out)


def _printed_server(printed: str) -> str:
    """The server `ssh -G` printed, or "" where it printed none."""
    for line in printed.split("\n"):
        words = line.strip().split(None, 1)
        if len(words) == 2 and words[0].lower() == SSH_SERVER_OPTION:
            return words[1].strip()
    return ""


def server_of_url(job: Job, url: str, port_443: dict[str, str]) -> Server:
    """The server a push address reaches, read the way gh and glab read it.

    For an address git reaches over SSH — `[user@]host:path`, or an `ssh://`
    one — ssh is asked which server it would connect to for the address's
    host, as `ssh -G` prints it, so a nickname from the developer's SSH
    settings reads as the real server. It is only asked to print its
    settings, never to connect, and is started inside the time the job has
    left; where that passes, the job answers as one that ran past its bound.
    `port_443` is the adapter's declaration of its provider's server for SSH
    over port 443 and the main server it stands for, and where ssh names the
    first, the second is answered.

    An address reached any other way starts nothing and its host is answered
    as written. So is one whose host ssh could read as an option, which is
    never handed to it, and one ssh gives no answer for — it cannot be
    started, exits non-zero or prints no server — and each of those keeps
    why, without the address, which can carry a credential.
    """
    host, _, over_ssh = _url_parts(url)
    if not host or not over_ssh:
        return Server(host)
    if host.startswith("-"):
        return Server(host, f"ssh was not asked which server {host} stands for, because "
                            "it begins with - and would be read as an option, so it was "
                            "used as written")
    left = job.deadline - job.clock.monotonic()
    if left <= 0:
        raise Expired()
    answer = run_ssh(["-G", host], timeout=left, cwd=job.cwd, env=job.env)
    if answer.timed_out:
        raise Expired()
    unanswered = (f"ssh gave no answer for which server {host} stands for, so it was "
                  "used as written")
    if answer.returncode is None:
        return Server(host, f"{unanswered}{said(answer)}")
    if answer.returncode != 0:
        return Server(host, f"{unanswered}: ssh exited {answer.returncode}{said(answer)}")
    server = _printed_server(answer.stdout)
    if not server:
        return Server(host, f"{unanswered}: ssh printed no {SSH_SERVER_OPTION}")
    for port_443_server, main_server in port_443.items():
        if server.casefold() == port_443_server.casefold():
            return Server(main_server)
    return Server(server)


def pass_text(tree: str, runner: str) -> str:
    text_ = f"tree {tree}; runner {runner}" if runner else f"tree {tree}"
    return text_[:PASS_TEXT_LIMIT]


def pass_names(description: str, tree: str, prefix: str) -> bool:
    """Whether a pass's text names exactly `tree` and, where asked, a runner
    beginning with `prefix`."""
    parts = re.fullmatch(r"tree ([0-9a-f]+)(?:; runner (.*))?", description or "")
    return bool(parts and parts.group(1) == tree
                and (not prefix or (parts.group(2) or "").startswith(prefix)))


@dataclass(frozen=True)
class PassQuestion:
    """A pass question: the commit, its tree and the runner's version."""

    document: dict
    commit: str
    tree: str
    runner: str


def read_pass_question(job: Job, question: bytes) -> PassQuestion:
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        job.fail("the question on stdin is not a JSON document")
    commit, tree = text(document.get("commit")), text(document.get("tree"))
    runner = text(document.get("runner_version"))
    if not commit:
        job.fail("the question named no commit, so no pass was recorded")
    if not tree:
        job.fail("the question named no tree, so no pass was recorded")
    return PassQuestion(document, commit, tree, runner)


@dataclass(frozen=True)
class LookupQuestion:
    """A lookup question: the tree, the runner prefix and the commits to look on."""

    document: dict
    tree: str
    prefix: str
    commits: tuple[str, ...]


def read_lookup_question(job: Job, question: bytes) -> LookupQuestion:
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        job.fail("the question on stdin is not a JSON document")
    tree, prefix = text(document.get("tree")), text(document.get("version_prefix"))
    commits = document.get("commits")
    commits = [c for c in commits if isinstance(c, str) and c] if isinstance(commits, list) else []
    if not tree:
        job.fail("the question named no tree, so no pass can name it")
    return LookupQuestion(document, tree, prefix, tuple(commits))


def found_pass(commit: str, creator, description, created_at, url) -> str:
    """The lookup's answer: the trusted pass it found."""
    return compact({"commit": commit, "creator": creator, "description": description,
                    "created_at": created_at, "url": url})


def no_pass(job: Job, tree: str, repo: str, unread: list[tuple[str, str]]):
    """Fail the lookup: no trusted pass, naming each commit whose statuses could not be read."""
    if unread:
        # Each unread commit carries the tail of what the tool said when its
        # read was refused, so the failure says why and not only which.
        words = "".join(f"; {commit}{said_there}" for commit, said_there in unread
                        if said_there)
        job.fail(f"no trusted pass names tree {tree} in {repo}; the statuses of "
                 f"{' '.join(commit for commit, _ in unread)} could not be read, "
                 f"which is no pass either{words}")
    job.fail(f"no trusted pass names tree {tree} on the commits asked about in {repo}")


# --- setup ---------------------------------------------------------------

#: The setup question's field saying whether to check the live tracker, and
#: the one carrying the configuration's base branch, which the adapter's
#: settings do not hold.
SETUP_LIVE = "live"
SETUP_BASE_BRANCH = "base_branch"

#: The setup answer's two lists: what is still to set up, each with what,
#: why and where, and the checks the adapter could not make, each with what
#: and why.
SETUP_NEEDED = "to_set_up"
SETUP_UNCHECKED = "not_checked"


@dataclass(frozen=True)
class Needed:
    """One thing a tracker still needs set up: what it is, what goes wrong
    until it is done, and where to do it."""

    what: str
    why: str
    where: str


@dataclass(frozen=True)
class Unchecked:
    """One condition an adapter could not read, so it is neither met nor
    unmet: what it is, and why it could not be read."""

    what: str
    why: str


@dataclass(frozen=True)
class SetupQuestion:
    """A setup question: whether to check the live tracker, and the base
    branch the configuration names, "" where it names none."""

    live: bool
    base_branch: str


def read_setup_question(question: bytes) -> SetupQuestion:
    """The setup question on stdin, or the reason it is not one."""
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict) or not isinstance(document.get(SETUP_LIVE), bool):
        raise Failure(1, "the question on stdin is not a JSON document saying, under "
                         f"{SETUP_LIVE!r}, true or false")
    return SetupQuestion(document[SETUP_LIVE], text(document.get(SETUP_BASE_BRANCH)))


def setup_answer(needed: list[Needed], unchecked: list[Unchecked]) -> str:
    """The setup job's answer: one JSON document holding both lists."""
    return compact({
        SETUP_NEEDED: [{"what": one.what, "why": one.why, "where": one.where}
                       for one in needed],
        SETUP_UNCHECKED: [{"what": one.what, "why": one.why} for one in unchecked],
    })


def read_setup_answer(words: str) -> tuple[list[Needed], list[Unchecked]]:
    """Both lists out of a setup answer; raises ValueError naming what is
    wrong where `words` is not one."""
    document = parsed(words)
    if not isinstance(document, dict):
        raise ValueError("the answer is not a JSON document")
    lists = []
    for name, fields, make in ((SETUP_NEEDED, ("what", "why", "where"), Needed),
                               (SETUP_UNCHECKED, ("what", "why"), Unchecked)):
        items = document.get(name)
        if not isinstance(items, list):
            raise ValueError(f"the answer carries no list under {name!r}")
        read = []
        for item in items:
            if not isinstance(item, dict) or not all(
                    isinstance(item.get(one), str) for one in fields):
                raise ValueError(f"an item under {name!r} does not carry "
                                 f"{', '.join(fields)} as text")
            read.append(make(*(item[one] for one in fields)))
        lists.append(read)
    return lists[0], lists[1]


def routing_needs(settings: dict, where: str) -> list[Needed]:
    """What routing still needs while it is on: a review column, and kinds to
    defer. `where` names the configuration file the settings are in."""
    if not settings[DEFERRED_COLUMN_KEY]:
        return []
    needed = []
    if not settings["review_column"]:
        needed.append(Needed(
            "review_column is empty while routing is on",
            "a brief routed for review lands in no column",
            f"the tracker block's review_column in {where}"))
    if not settings["deferring_categories"]:
        needed.append(Needed(
            "deferring_categories is empty while routing is on",
            "no brief is ever deferred, so every brief is routed for review",
            f"the tracker block's deferring_categories in {where}, one kind on "
            "each - line beneath it"))
    return needed


def configured_columns(settings: dict) -> list[str]:
    """Every column a filing or a story's move may set, as configured, each
    once, in declared order: the routing columns in use and the moment
    columns."""
    keys = ((DEFERRED_COLUMN_KEY, "review_column") if settings[DEFERRED_COLUMN_KEY]
            else ("new_item_column",))
    found: list[str] = []
    for key in (*keys, *MOMENT_COLUMNS.values()):
        if settings[key] and settings[key] not in found:
            found.append(settings[key])
    return found


def setup(job: Job, question: bytes, *, from_settings, live) -> str:
    """The setup job: what the adapter's settings say is still needed and,
    where asked, what the live tracker says, as one answer.

    `from_settings(job, asked)` and `live(job, asked, needed, unchecked)` are
    the adapter's: the first answers the list from the settings and the
    repository's files alone, and the second adds what it reads from the
    tracker. A live check only reads; a read it cannot make is the adapter's
    to report as not checked, and a failure raised inside it is reported here
    the same way, never as a condition met.
    """
    asked = read_setup_question(question)
    needed: list[Needed] = list(from_settings(job, asked))
    unchecked: list[Unchecked] = []
    if asked.live:
        try:
            live(job, asked, needed, unchecked)
        except Failure as failure:
            unchecked.append(Unchecked("the live tracker", failure.message))
    return setup_answer(needed, unchecked)


# --- close ---------------------------------------------------------------

#: What a close job did with its key, as its answer names it.
CLOSED = "closed"
ALREADY_CLOSED = "already_closed"
ELSEWHERE = "elsewhere"
SWITCHED_OFF = "switched_off"


def read_close_question(job: Job, question: bytes) -> str:
    """The brief key a close question carries, or the reason it carries none."""
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        job.fail("the question on stdin is not a JSON document")
    key = text(document.get("key")).strip()
    if not key:
        job.fail("the question named no brief key, so there is nothing to close")
    return key


def close_answer(key: str, outcome: str, words: str) -> str:
    """The close job's answer: the key, what became of it and a sentence."""
    return compact({"key": key, "outcome": outcome, "said": words})


def close_brief(job: Job, question: bytes, *, is_open, close, home: str) -> str:
    """The close job, decided once for every adapter.

    Where `close_merged_briefs` reads no, nothing is closed. Otherwise a key in
    `number_form` names an issue in `home`, the repository or project a bare
    number resolves to: `is_open(number)` reads its state, a read asked again,
    and fails the job where it cannot be read; `close(number)` closes it, one
    write, failing the job with the tool's words where it is refused, and is
    called only where the issue is open. Any other key names an issue
    elsewhere and is left open. Nothing else is written on the issue.
    """
    key = read_close_question(job, question)
    if job.settings[CLOSE_MERGED_BRIEFS_KEY] == CLOSE_OFF:
        return close_answer(key, SWITCHED_OFF, (
            f"closing merged briefs is switched off ({CLOSE_MERGED_BRIEFS_KEY}: "
            f"{CLOSE_OFF}), so {key} was left as it is"))
    number = number_form(key)
    if number is None:
        return close_answer(key, ELSEWHERE, (
            f"{key} names an issue outside {home}, so it was left open"))
    if not is_open(number):
        return close_answer(key, ALREADY_CLOSED, (
            f"issue #{number} is already closed, so it was left alone"))
    close(number)
    return close_answer(key, CLOSED, f"closed issue #{number}")
