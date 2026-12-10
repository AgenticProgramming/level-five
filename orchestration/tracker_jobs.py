"""What every built-in tracker adapter's jobs share, whichever tracker answers them.

The GitHub adapter (`github_tracker`) and the GitLab adapter (`gitlab_tracker`)
carry out the same jobs, those `tracker.JOBS` names, against different
services. Everything about those jobs that is not about a service is here,
once, and both adapters use it:

- **the markers** an item's body carries (`l5-sync-key: `, `l5-path: `,
  `l5-payload: `, and the `l5-story-begin`/`l5-story-end` projection region),
  how a filed body is composed from an entry and how a recorded payload and a
  filed item are read back out of one. A marker is read only where it is a
  line of its own outside every fenced code block (`markdown_fences`), since
  GitHub and GitLab show one quoted in a fenced block, a code span or an
  indented code block as code, and none of those is a marker line of its own
  outside a fence; and before the markers are
  written, a fence the brief's body or a story's copy leaves open is closed,
  so the markers written are read back;
- **the issue filed under a key**: of the issues a search for the key
  answered, the earliest filed whose body carries the key's marker as a line
  of its own (`issue_filed_under`). An issue carrying the marker whose number
  is not a whole number is never chosen: where one is among them, which
  issue is the earliest is not known, and the lookup fails;
- **how each job's question is read**, with the words a malformed one is
  refused in — an item question carrying both a document and a status among
  them, refused as one carrying neither is, before anything is read or
  written;
- **the size rule** a document is published by (`fitted_body`): the full
  projection where the item's body then fits the service's limit, otherwise
  the shortened copy the question carries, with a link to the committed
  artifact where the adapter can name one, and otherwise nothing at all, the
  job failing to say the plan would not fit even shortened. Each adapter
  supplies its service's limit and its link;
- **the key a fetch answers**: a key written as a number, or as `#` and a
  number, is that number; an issue's address is its number where the issue
  is in the project or repository a bare number resolves to, and its address
  otherwise, so the key always names the issue when handed back;
- **the routing** of a newly filed item's column, the mapping of a story's
  moment to its column, and back, the moments a column stands for
  (`moments_of`);
- **the status read's answer**: which moments an item's column stands for,
  the column, whether the item is closed, whether a board is configured at
  all and which stories' copies the item carries, written by `status_answer`
  and read by `read_status_answer`, each adapter supplying the read of its own
  service and handing over the body it read, whose region markers are read as
  a publish reads them (`copies_in`);
- **the pass text** a passing suite run is recorded under, and the reading of
  it back;
- **the reading of a remote URL** into the host and the repository path it
  names, the way git reads it, an address with which git would reach no
  server — a path on this machine, a drive path, a `file://` address, or one
  handing the push to a helper program — read as naming none; and of the
  server a push address reaches: for an address git reaches over SSH, the
  server ssh says it would connect to for that host, as gh and glab read the
  same addresses, and each adapter's own server for SSH over port 443 read
  as its main server however the server was read. `run_ssh` is the one place
  ssh is started, found by `launching.ssh_command` and run through
  `process_tree.run_bounded` inside the time the job has left, and only ever
  asked to print the settings it would use, never to connect;
- **the frame a job runs in**: its bound, a read asked again up to
  `read_attempts` times and a write made once, the failure vocabulary — exit
  75 for a sync, so the entry stays pending, and 1 for every other job — the
  bounded tail of what the service's tool said, cut by `tracker.tail`, and
  the line naming the item a sync already made, printed on every transient
  answer it gives once its item exists (`command_transport.ITEM_MADE_PREFIX`);
- **what a job prints on stderr carries no user information**: the user name,
  password or token an address written with a scheme carries before its host
  (`https://user:token@host/...`) is removed (`without_user_information`)
  from a tool's words before they are cut to their tail, so a cut falling
  inside an address leaves no part of a secret, and from every line a job
  prints on stderr however the job ends — answered, failed, raised or past
  its bound — so neither an adapter's own words nor the tool's quoted in them
  print it. The address itself is still named, without it. This is the one
  place either adapter removes it, and what a job answers on stdout is left
  as it is;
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
import markdown_fences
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
#: The bound a failure's words are cut to, held by reference: it is declared
#: once, in `tracker`, and named here for the callers that reach it here.
ERROR_TAIL_LENGTH = tracker.ERROR_TAIL_LENGTH
TRANSIENT = 75
JOB_NAMES = (tracker.SYNC, tracker.QUERY, tracker.ITEM, tracker.PASS, tracker.LOOKUP,
             tracker.SETUP, tracker.CLOSE, tracker.STATUS)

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


#: The user information an address written with a scheme carries: everything
#: after its `://` up to the last `@` before its path, query or fragment
#: begins. A character no address may hold unencoded — white space, a
#: quotation mark, an angle bracket, a backtick and the like — ends it, and so
#: do the square brackets, which may stand around a host and never in user
#: information, so an `@` beyond the address, in the text around it, is not
#: read as one. An `@` after the host, in the path, query or fragment, follows
#: a `/`, `?` or `#` and is left alone, as is the scp-like `user@host:path`,
#: which carries no `://`.
_USER_INFORMATION = re.compile(r"://(?:[^/?#@\s\"<>`\[\]{}|\\^]*@)+")


def without_user_information(text: str) -> str:
    """`text` with the user information removed from every address in it
    written with a scheme, so `https://user:token@host/path` reads
    `https://host/path`; text carrying none is answered as it was."""
    return _USER_INFORMATION.sub("://", text)


def _cut(text: str) -> str:
    """A tool's words cut to their end (`tracker.tail`), the user information
    any address in them carries removed before the cut, so a cut falling
    inside an address leaves no part of a secret."""
    return tracker.tail(without_user_information(text or ""))


def said(result: ToolResult) -> str:
    """What a tool said on stderr, as a clause a failure ends with."""
    words = _cut(result.stderr)
    return f": {words}" if words else ""


def said_or_printed(result: ToolResult) -> str:
    """What a tool said on stderr, or where it said nothing there, what it printed."""
    if result.stderr.strip() or not result.stdout.strip():
        return said(result)
    return f": {_cut(result.stdout)}"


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
    """The payload last recorded under `marker` on a line outside every fenced
    code block, None where none is; raises if undecodable."""
    start, end = f"<!-- {marker}", " -->"
    found = None
    for line in markdown_fences.unfenced_lines(body):
        if line.startswith(start) and line.endswith(end):
            found = line[len(start):-len(end)]
    if found is None:
        return None
    return json.loads(base64.b64decode(found, validate=True).decode("utf-8"))


def carries_key_marker(body: str, key: str) -> bool:
    """Whether `body` carries the key marker for `key` as a line of its own,
    outside every fenced code block."""
    wanted = marker_line(f"{KEY_MARKER_PREFIX}{key}")
    return any(line.rstrip() == wanted
               for line in markdown_fences.unfenced_lines(body or ""))


#: An issue's number written as a whole number: decimal digits alone.
_WHOLE_NUMBER = re.compile(r"[0-9]+")


def issue_number(value) -> int | None:
    """An issue's number as a whole number, or None where it is not one.

    Decimal digits alone are a whole number. Anything else is not: a number
    a service answered as a word, a fraction or a sign, and digits that are
    not decimal, such as a superscript, which `str.isdigit` accepts and
    `int` refuses.
    """
    if isinstance(value, bool):
        return None
    written = str(value) if value is not None else ""
    return int(written) if _WHOLE_NUMBER.fullmatch(written) else None


class UnreadableNumber(Exception):
    """An issue carrying a key's marker whose number is not a whole number.

    Its number cannot be ordered, so whether it is the earliest issue filed
    under the key is not known, and the lookup is a failure to know rather
    than an answer. `value` is the number as the service answered it.
    """

    def __init__(self, value):
        super().__init__(f"an issue carrying its marker answered the number {value!r}, "
                         "which is not a whole number")
        self.value = value

    def words(self, searched: str) -> str:
        """The failure a sync reports, `searched` naming the search."""
        return (f"{searched} answered an issue carrying its marker whose number could "
                f"not be read ({self.value!r}), so which issue it is filed under is not "
                "known and nothing was created")


def issue_filed_under(issues, key: str, *, body: str, number: str) -> dict | None:
    """The issue filed under `key` among `issues`, the issues a search for
    the key answered: the lowest-numbered of those whose body carries the
    key's marker as a line of its own outside every fenced code block
    (`carries_key_marker`), or None where none does.

    A tracker's search over-matches — it may answer an issue that carries the
    key elsewhere, in its title, its comments, its prose, a longer key's
    marker or a code block quoting the marker — so an issue is taken as filed
    under the key only where its body carries the marker itself. Where several
    do, the earliest filed is the one, and it is chosen by number rather than
    by the order the search answered in, which need not be the order the
    issues were filed in. `body` and `number` name the fields of an issue
    holding its body and its number in the service's answer; an item that is
    not an issue is passed over.

    An issue carrying the marker whose number is not a whole number
    (`issue_number`) is never chosen. Where one is among them, the lookup
    raises `UnreadableNumber`: that issue may be the earliest, and dropping it
    would land the entry on a later one, or file a second issue where it is
    the only one carrying the marker.
    """
    held = [one for one in issues if isinstance(one, dict)
            and carries_key_marker(str(one.get(body) or ""), key)]
    if not held:
        return None
    for one in held:
        if issue_number(one.get(number)) is None:
            raise UnreadableNumber(one.get(number))
    return min(held, key=lambda one: issue_number(one.get(number)))


# --- the frame a job runs in ---------------------------------------------

class Job:
    """One job's state: its bound, its settings and what it has said so far.

    An adapter's own job class names the service in `service`, which starts
    the adapter's tool once under the time the job has left; every call the
    job makes goes through `call`, or through `read` for one that only asks.
    `clock` is the module the job reads the time from and pauses through.

    `made` is the reference of the item a sync has found or created for its
    entry, set by the adapter's sync the moment it is known: a sync that
    answers transiently after that names it on stdout, so the queue records
    where the entry's item already is.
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
        self.made = ""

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


def _within(out: bytes, err: bytes, stdout_limit, stderr_limit) -> tuple[bytes, bytes]:
    """What a job printed, held to the limits it was given, as a configured
    command's read holds it: stdout's first bytes and stderr's last, a limit
    of zero keeping nothing and no limit keeping all."""
    if stdout_limit is not None:
        out = out[:max(0, stdout_limit)]
    if stderr_limit is not None:
        err = err[max(0, len(err) - max(0, stderr_limit)):]
    return out, err


def _printed(lines: list[str]) -> bytes:
    """`lines` as a job prints them on stderr, each without the user
    information an address in it carries."""
    return _bytes([without_user_information(line) for line in lines])


def run(name: str, question: bytes, make_job, jobs: dict, *,
        stdout_limit=None, stderr_limit=None) -> tracker.Outcome:
    """Carry out one job as a command would: an exit status, stdout and stderr.

    `make_job` builds the adapter's job state; `jobs` maps each job name to
    the adapter's function answering it, which returns what it prints on
    stdout, or None where it prints nothing. A job past its bound answers as
    a command killed at it; a failure answers with its code and its words; and
    anything else a job raises answers 75 for a sync and 1 for the others.
    Every answer, one stopped at its bound among them, is held to the limits
    given, as a configured command's output is read.

    A sync that answers transiently — a failure with 75, a raise, or its
    bound passing — after its item was found or created (`Job.made`) prints
    one line on stdout naming that item, in the form
    `command_transport.item_made` reads, so the queue records where the
    pending entry's item already is.

    Every line printed on stderr, on each of those endings, is printed without
    the user information an address in it carries (`without_user_information`),
    so a key, a blocker or a push address a job names, and the tool's words a
    failure quotes, never print a secret; stdout is printed as answered.
    """
    from command_transport import item_made_line

    if name not in JOB_NAMES:
        return tracker.Outcome(1, stderr=_within(b"", _printed([
            f"the job {name} is not one this adapter answers to; it answers to one of: "
            + ", ".join(JOB_NAMES)]), stdout_limit, stderr_limit)[1])
    state = None
    timed_out = False
    try:
        state = make_job()
        code = 0
        answered = jobs[name](state, question)
        if answered is not None:
            state.out.append(answered)
    except Expired:
        code, timed_out = None, True
        if state is None:
            return tracker.Outcome(None, timed_out=True)
    except Failure as failure:
        code = failure.code
        state.say(failure.message)
        state.out = []
    except Exception as error:  # noqa: BLE001 - a job answers; it never raises
        code = TRANSIENT if name == tracker.SYNC else 1
        if state is None:
            return tracker.Outcome(code, stderr=_within(
                b"", _printed([f"{type(error).__name__}: {error}"]),
                stdout_limit, stderr_limit)[1])
        state.say(f"{name} failed: {type(error).__name__}: {error}")
    if name == tracker.SYNC and state.made and (timed_out or code == TRANSIENT):
        state.out = [item_made_line(state.made)]
    out, err = _within(_bytes(state.out), _printed(state.err), stdout_limit, stderr_limit)
    return tracker.Outcome(code, out, err, timed_out=timed_out)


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
    """The entry on stdin, read and composed for filing, or the reason it cannot be.

    The body filed is the brief's body, with any fenced code block it leaves
    open closed, followed by the key marker, a marker per path and the
    payload marker.
    """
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
    # A fence the brief's body leaves open is closed first, so the markers
    # below stand outside it and a later sync reads them; a body leaving none
    # open is filed exactly as before.
    closing = markdown_fences.closing_fence(body)
    if closing:
        body += f"\n{closing}"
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
    path or payload markers, and its kind from the recorded payload.

    A path is attributed only where its marker is a line of its own, trailing
    whitespace aside, outside every fenced code block, as the kind is read
    only from a payload on such a line, so a brief quoting another's markers
    in a fenced block, a code span or an indented code block is not
    attributed its paths. The summary drops every line carrying a path or
    payload marker wherever it sits, which only shortens what the inspector
    reads.
    """
    kept = [line for line in body.split("\n")
            if f"<!-- {PATH_MARKER_PREFIX}" not in line
            and f"<!-- {PAYLOAD_MARKER_PREFIX}" not in line]
    unfenced = {line.rstrip() for line in markdown_fences.unfenced_lines(body)}
    item = {
        "key": key,
        "title": title,
        "summary": "\n".join(kept),
        "paths": [one for one in asked
                  if marker_line(PATH_MARKER_PREFIX + one) in unfenced],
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
    """An item question: the item, the story, and a document or a status.

    A document question also carries what publishing a plan too long for its
    item needs: the `shortened` copy, the `revision` the publishing tree's
    push landed at, the artifact's `path` in the repository and the
    `push_address` that push went to, each empty where the question carried
    none. A status question carries none of them.
    """

    key: str
    story_id: str
    document: str
    status: str
    shortened: str = ""
    revision: str = ""
    path: str = ""
    push_address: str = ""


def read_item_question(job: Job, question: bytes) -> ItemQuestion:
    """The item question on stdin, or the reason it cannot be acted on.

    A question carrying neither a document nor a status is refused, and so is
    one carrying both: a document and a status travel in questions of their
    own, so a document that cannot be published never decides whether a
    status is sent. Either refusal comes before anything is read or written.
    """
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
    if projection and status:
        job.fail("the question carried both a document and a status, and an item "
                 f"question carries one or the other, so nothing was done to {key}")
    return ItemQuestion(key, story_id, projection, status,
                        shortened=text(document.get("shortened")),
                        revision=text(document.get("revision")),
                        path=text(document.get("path")),
                        push_address=text(document.get("push_address")))


def link_scheme(address: str) -> str:
    """The scheme a link to a page on the server `address` reaches is written
    with: http where the address itself is written with it, https otherwise,
    since an address reached over SSH says nothing of the web."""
    return "http" if address.strip().lower().startswith("http://") else "https"


def link_line(link: str) -> str:
    """The line a shortened copy ends with where the adapter names a link."""
    return f"The whole plan, at that revision: {link}"


def fitted_body(job: Job, body: str, asked: ItemQuestion, limit: int, link) -> str:
    """The item's body with the story's region holding the copy that fits.

    The size rule, written once for every adapter. `body` is the item's body
    as read, `limit` the most characters the service holds in one, declared
    by the adapter, and `link` a callable answering the address of the
    committed artifact at the question's revision, or "" where it can name
    none; it is called only where the shortened copy is the one published and
    the question names a revision and a path, and a failure it raises is said
    on stderr and leaves the copy unlinked.

    Where the full projection leaves the body within `limit`, the body carries
    it. Otherwise, where the question carries a shortened copy, the body
    carries that copy, followed by `link_line` where `link` names an address,
    and where that body fits it is the answer. Otherwise the job fails saying
    the plan would not fit on the item even shortened, naming the limit, and
    nothing is written. Each of these replaces the story's earlier region, a
    full copy or a shortened one, as `with_projection` does.
    """
    full = with_projection(body, asked.story_id, asked.document)
    if len(full) <= limit:
        return full
    if not asked.shortened:
        job.fail(f"{asked.story_id}'s copy would put the body of {asked.key} over the "
                 f"{limit} characters it may hold, and the question carried no "
                 "shortened copy, so nothing was published onto it")
    named = ""
    if asked.revision and asked.path:
        # The link is a convenience beside the path and revision the copy
        # already names, so a read it needed that failed is said and the
        # copy goes unlinked rather than unpublished.
        try:
            named = link()
        except Failure as failure:
            job.say(f"the shortened copy of {asked.story_id} carries no link: "
                    f"{failure.message}")
    copy = asked.shortened + (f"\n\n{link_line(named)}" if named else "")
    short = with_projection(body, asked.story_id, copy)
    if len(short) <= limit:
        return short
    job.fail(f"{asked.story_id}'s copy would put the body of {asked.key} over the "
             f"{limit} characters it may hold even shortened to the plan's opening, "
             "so nothing was published onto it")


def _region_marker(line: str) -> tuple[str, str] | None:
    """The marker of a story's region `line` is, as its prefix and the story
    it names, or None where it is not one. Trailing whitespace is ignored and
    nothing else is: `line` is a marker exactly where it is the `marker_line`
    of that prefix and story."""
    written = line.rstrip()
    for prefix in (STORY_BEGIN_PREFIX, STORY_END_PREFIX):
        opening, closing = f"<!-- {prefix}", " -->"
        if written.startswith(opening) and written.endswith(closing):
            story_id = written[len(opening):-len(closing)]
            if written == marker_line(f"{prefix}{story_id}"):
                return prefix, story_id
    return None


def _region_lines(body: str) -> list[tuple[str, tuple[str, str] | None]]:
    """Each line of `body` beside the region marker it is, None where it is
    none: the one reading of a region's markers, by which a copy is placed
    (`with_projection`) and by which the stories whose copies an item carries
    are named (`copies_in`). A marker is read only where it is a line of its
    own outside every fenced code block, so one quoted in a fenced block, a
    code span or an indented code block is none."""
    lines = body.rstrip("\n").split("\n") if body.strip("\n") else []
    fenced = markdown_fences.fenced_lines("\n".join(lines)) if lines else []
    return [(line, None if inside else _region_marker(line))
            for line, inside in zip(lines, fenced)]


def copies_in(body: str) -> list[str]:
    """The stories whose copy `body` carries, each once, in the order their
    regions begin: each story a region's begin marker names, read as
    `with_projection` reads the region a later publish replaces."""
    found: list[str] = []
    for _, marker in _region_lines(body):
        if marker and marker[0] == STORY_BEGIN_PREFIX and marker[1] \
                and marker[1] not in found:
            found.append(marker[1])
    return found


def with_projection(body: str, story_id: str, projection: str) -> str:
    """`body` with the story's earlier projection region replaced by `projection`.

    Every line outside the region is kept as it was, so the markers the sync
    and query jobs depend on are not disturbed; a body with no region gains
    one at its end. The region's markers are read by `_region_lines`, so a
    copy of one quoted as code is never taken for the region. Before the
    begin marker, a fence the kept body leaves open is closed, and before the
    end marker, one the projection leaves open, so both markers stand outside
    a fence and the next publish finds the region; a body and a projection
    leaving none open are written exactly as before.
    """
    begin = marker_line(f"{STORY_BEGIN_PREFIX}{story_id}")
    end = marker_line(f"{STORY_END_PREFIX}{story_id}")
    kept, skipping = [], False
    for line, marker in _region_lines(body):
        if marker == (STORY_BEGIN_PREFIX, story_id):
            skipping = True
        elif marker == (STORY_END_PREFIX, story_id):
            skipping = False
        elif not skipping:
            kept.append(line)
    head = "\n".join(kept).rstrip("\n")
    closing = markdown_fences.closing_fence(head)
    if closing:
        head += f"\n{closing}"
    closing = markdown_fences.closing_fence(projection)
    if closing:
        projection += f"\n{closing}"
    return head + "\n" + f"\n{begin}\n\n" + projection + f"\n\n{end}\n"


def moment_column(job: Job, status: str, key: str) -> str:
    """The column a moment's token maps to, refusing an unknown token or no column."""
    if status not in MOMENT_COLUMNS:
        job.fail(f"the status {status} is not one this command knows an option for, "
                 f"so {key} was not moved")
    column = job.settings[MOMENT_COLUMNS[status]]
    if not column:
        job.fail(f"this copy names no board option for {status}, so {key} was not moved")
    return column


def moments_of(settings: dict, column: str) -> list[str]:
    """The moments `column` stands for under these settings, in the order the
    work reaches them: each moment whose configured column is `column`
    exactly, as a move writes it. None for an empty column, and none for a
    column no moment is configured to."""
    if not column:
        return []
    return [moment for moment, key in MOMENT_COLUMNS.items() if settings[key] == column]


# --- status --------------------------------------------------------------

#: The status answer's fields: the moments the item's column stands for, the
#: column as the tracker shows it, whether the item is closed, whether a
#: board the item job moves items on is configured at all, and the stories
#: whose copy of their plan the item carries.
STATUS_MOMENTS = "moments"
STATUS_COLUMN = "column"
STATUS_CLOSED = "closed"
STATUS_BOARD = "board"
STATUS_COPIES = "copies"


@dataclass(frozen=True)
class StatusAnswer:
    """What a status read answered about one item.

    `moments` are the tokens its column stands for, none where it is on no
    board or in a column no moment is configured to; `column` is that column
    as the tracker shows it, "" where it is in none; `closed` says whether the
    item is closed; `board` says whether the tracker is configured with a
    board the item job moves items on — where it is not, no item is moved and
    `moments` is always empty; `copies` are the stories whose copy of their
    plan the item's body carries, answered with a board and without one.
    """

    moments: tuple[str, ...]
    column: str
    closed: bool
    board: bool
    copies: tuple[str, ...] = ()


def read_status_question(job: Job, question: bytes) -> str:
    """The item key a status question carries, or the reason it carries none."""
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        job.fail("the question on stdin is not a JSON document")
    key = text(document.get("key")).strip()
    if not key:
        job.fail("the question named no item key, so there is nothing to read")
    return key


def status_answer(job: Job, column: str, *, closed: bool, board: bool,
                  body: str = "") -> str:
    """The status read's answer: one JSON document, the moments read off the
    job's settings for `column` through `moments_of`, and the stories whose
    copies the item carries read off `body`, the item's body as the adapter
    read it, through `copies_in`; an item with no body carries none."""
    return compact({STATUS_MOMENTS: moments_of(job.settings, column) if board else [],
                    STATUS_COLUMN: column if board else "",
                    STATUS_CLOSED: bool(closed), STATUS_BOARD: bool(board),
                    STATUS_COPIES: copies_in(body)})


def read_status_answer(words: str) -> StatusAnswer:
    """The status read's answer out of what the job printed; raises
    ValueError naming what is wrong where `words` is not one."""
    document = parsed(words)
    if not isinstance(document, dict):
        raise ValueError("the answer is not a JSON document")
    for field, held in ((STATUS_MOMENTS, "moments"), (STATUS_COPIES, "stories")):
        listed = document.get(field)
        if not isinstance(listed, list) or not all(isinstance(one, str) for one in listed):
            raise ValueError(f"the answer carries no list of {held} under {field!r}")
    column = document.get(STATUS_COLUMN)
    if not isinstance(column, str):
        raise ValueError(f"the answer carries no column under {STATUS_COLUMN!r}")
    for field in (STATUS_CLOSED, STATUS_BOARD):
        if not isinstance(document.get(field), bool):
            raise ValueError(f"the answer carries no true or false under {field!r}")
    return StatusAnswer(tuple(document[STATUS_MOMENTS]), column, document[STATUS_CLOSED],
                        document[STATUS_BOARD], tuple(document[STATUS_COPIES]))


# --- pass and lookup -----------------------------------------------------

#: An address that hands the push to a helper program, `<helper>::<address>`,
#: the helper's name written as git reads one.
_HELPER_FORM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+.-]*::")

#: A drive path, a letter, a colon and then a slash or a backslash, which is
#: a folder on Windows and is read as one on every system.
_DRIVE_FORM = re.compile(r"^[A-Za-z]:[/\\]")

#: An address with a scheme, `scheme://` and what follows it, the scheme
#: written as git reads one.
_URL_FORM = re.compile(r"^([A-Za-z0-9][A-Za-z0-9+.-]*)://(.*)$", re.DOTALL)

#: A port as git reads one after a host: digits, or none at all.
_PORT = re.compile(r"[0-9]*")

#: The schemes git reaches a remote over SSH by.
SSH_SCHEMES = ("ssh", "git+ssh", "ssh+git")

#: The scheme of an address naming a folder on this machine, whatever host
#: it names.
FILE_SCHEME = "file"

#: The highest port git reads as one; a larger number is kept in the host.
_HIGHEST_PORT = 65535


def _is_port(written: str) -> bool:
    """Whether `written`, what follows a host's colon, is a port as git reads
    one: digits no higher than `_HIGHEST_PORT`, or nothing, which git drops."""
    return bool(_PORT.fullmatch(written)) and (not written or int(written) <= _HIGHEST_PORT)


def _bracket_end(text: str, start: int) -> int:
    """Where the host beginning at `start` in `text` ends, read as git reads
    it: at its closing bracket where it is written in brackets, so the colons
    inside the brackets are not read as ending it, and otherwise at `start`."""
    if text[start:start + 1] == "[":
        close = text.find("]", start + 1)
        if close >= 0:
            return close
    return start


def _url_host_and_path(rest: str) -> tuple[str, str, str]:
    """The host, path and port of an address with a scheme, `rest` being what
    follows `scheme://`; ("", "", "") where it names no host, or no path.

    The host ends at the first slash after it, a slash inside brackets apart.
    User information, everything before the last @ ahead of the host, is not
    the host. A port is not part of the host: it is answered apart, "" where
    none is written or an empty one is, and a host followed by anything git
    would not read as a port names no host."""
    first_slash = rest.find("/")
    start = rest.rfind("@", 0, first_slash if first_slash >= 0 else len(rest)) + 1
    slash = rest.find("/", _bracket_end(rest, start))
    if slash < 0:
        return "", "", ""
    written, path = rest[start:slash], rest[slash:]
    end = _bracket_end(written, 0)
    if end:
        host, after = written[:end + 1], written[end + 1:]
    else:
        host, colon, port = written.partition(":")
        after = colon + port
    if after and not (after.startswith(":") and _is_port(after[1:])):
        return "", "", ""
    return host, path, after[1:]


def _scp_host_and_path(url: str) -> tuple[str, str]:
    """The host and path of the scp-like form, `[user@]host:path`, read as
    git reads it: the path follows the first colon after the host, which is
    after its closing bracket where the host is written in brackets, so the
    path may begin with a slash or not; the host is what precedes that colon
    without the user information before its last @. ("", "") where no colon
    follows a bracketed host, as git finds no path there."""
    bracketed = url.find("@[")
    start = bracketed + 1 if bracketed >= 0 else 0
    end = _bracket_end(url, start)
    colon = url.find(":", end)
    if colon < 0:
        return "", ""
    written = url[:colon]
    host = written[start:] if end != start else written.rpartition("@")[2]
    return host, url[colon + 1:]


def _url_parts(url: str) -> tuple[str, str, bool, str]:
    """The host and path a remote URL names, whether git reaches it over SSH,
    and the port written after its host; ("", "", False, "") where git would
    reach no server with it.

    It is read in git's order. An address handing the push to a helper
    program (`<helper>::<address>`) names no server, because what follows the
    :: need not be an address at all. A drive path names none, on every
    system. A URL names the host it carries, except a `file://` one, whatever
    host it names and however its scheme is written, which git reads as a
    folder on this machine; git reaches it over SSH where its scheme is one of
    `SSH_SCHEMES`. An address with no colon, or with a slash before its first
    colon, is a path on this machine. Anything else is the scp-like form, git
    reaches it over SSH, and its path may begin with a slash or not. A host
    written in brackets is answered with them, as the address writes it. The
    port is a URL's, written after its host, "" where it writes none or an
    empty one; the scp-like form writes none there, a port inside the
    brackets of its host being ssh's (`_bracketed`).
    """
    url = url.strip()
    if not url or _HELPER_FORM.match(url) or _DRIVE_FORM.match(url):
        return "", "", False, ""
    found = _URL_FORM.match(url)
    if found:
        scheme = found.group(1).lower()
        if scheme == FILE_SCHEME:
            return "", "", False, ""
        host, path, port = _url_host_and_path(found.group(2))
        if not host:
            return "", "", False, ""
        return host, path, scheme in SSH_SCHEMES, port
    colon, slash = url.find(":"), url.find("/")
    if colon < 0 or 0 <= slash < colon:
        return "", "", False, ""
    host, path = _scp_host_and_path(url)
    if not host:
        return "", "", False, ""
    return host, path, True, ""


def repository_of_url(url: str) -> tuple[str, str]:
    """The host and repository path a remote URL names, or ("", "") where git
    would reach no server with it, as with a path on this machine, a drive
    path, a `file://` address or one handing the push to a helper program.

    The host is the one the address carries, without the user information
    before it or a port after it, in the capitals the address writes it in,
    and in brackets where it is written in them; the GitLab adapter tells
    glab an issue's address's server as this host, since glab is told no
    server carrying a port, and `port_of_url` answers the port from the same
    reading. The repository path is the path
    git would ask that server for, with no slash at its start or end and no
    final .git. Where the server a push landed on is about to be used,
    `server_of_url` reads it instead, through ssh for an address git reaches
    over SSH.
    """
    host, path, _, _ = _url_parts(url)
    if not host:
        return "", ""
    path = re.sub(r"\.git$", "", path.strip("/"))
    return host, path.strip("/")


def port_of_url(url: str) -> str:
    """The port an address writes after its host, from the same reading
    `repository_of_url` answers its host from; "" where it writes none or an
    empty one, where it names no server, and for the scp-like form, which
    writes none after its host."""
    return _url_parts(url)[3]


# --- the server an SSH push address reaches ------------------------------

#: The option `ssh -G` prints the server it would connect to under.
SSH_SERVER_OPTION = "hostname"


@dataclass(frozen=True)
class Server:
    """The server a pass is posted on or looked for on, and, where it came
    from a push address git reaches over SSH and ssh either gave no answer
    for its host or was not asked because the host begins with - and could
    be read as an option, why, naming the server used instead: a clause a
    failed post or a lookup that finds no pass carries beside the tool's own
    words; empty where ssh answered, or where the server did not come from an
    address git reaches over SSH."""

    host: str
    unanswered: str = ""

    @property
    def said(self) -> str:
        """Why ssh gave no answer for the host, or was not asked, as a clause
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


def _main_server(server: str, port_443: dict[str, str]) -> str:
    """The main server `server` stands for where `port_443`, an adapter's
    declaration of its provider's server for SSH over port 443, names it,
    and `server` itself otherwise."""
    for port_443_server, main_server in port_443.items():
        if server.casefold() == port_443_server.casefold():
            return main_server
    return server


def _bracketed(host: str) -> tuple[str, str] | None:
    """A host written in brackets split as git splits it: the text inside
    the brackets, cut at its first colon where what follows is a non-empty
    port as `_is_port` reads one (`[name:port]`), and that port, "" where the
    brackets hold none. None where `host` is not written in brackets."""
    end = _bracket_end(host, 0)
    if not end:
        return None
    unbracketed = host[1:end] + host[end + 1:]
    name, colon, port = unbracketed.partition(":")
    if colon and port and _is_port(port):
        return name, port
    return unbracketed, ""


def _ssh_host(host: str) -> str:
    """The host as git hands it to ssh: without the brackets it is written
    in, and without a port written inside them (`[host:port]`), which git
    hands ssh apart from the host."""
    split = _bracketed(host)
    return split[0] if split else host


def _host_used(host: str) -> str:
    """The host used where ssh gave no answer for `host`, or was not asked:
    one writing a port inside its brackets (`[host:port]`) without that port
    and those brackets, as an address writing its port outside its host is
    used without the port; any other host exactly as written, so a host in
    brackets with no port inside them keeps its brackets."""
    split = _bracketed(host)
    return split[0] if split and split[1] else host


def _unanswered(host: str, port_443: dict[str, str], why: str, reason: str = "") -> Server:
    """The server used where ssh gave no answer for `host`, or was not asked:
    the host `_host_used` answers — the host as written, a port written
    inside its brackets dropped with them — or the main server it stands for
    where `port_443` names it. The clause a failure carries is `why`, the
    server used, and then `reason`, what ssh itself said, where there is any."""
    used_host = _host_used(host)
    server = _main_server(used_host, port_443)
    used = (f"{used_host} was used as written" if server == used_host
            else f"{server} was used, the server {used_host} stands for over port 443")
    return Server(server, f"{why}, so {used}{reason}")


def server_of_url(job: Job, url: str, port_443: dict[str, str]) -> Server:
    """The server a push address reaches, read the way gh and glab read it.

    For an address git reaches over SSH — `[user@]host:path`, with or without
    a slash after the colon, or an `ssh://` one — ssh is asked which server
    it would connect to for the address's host, as git hands it the host, as
    `ssh -G` prints it, so a nickname from the developer's SSH settings reads
    as the real server. It is only asked to print its settings, never to
    connect, and is started inside the time the job has left; where that
    passes, the job answers as one that ran past its bound.

    An address reached any other way starts nothing and its host is answered
    as written. So is one whose host ssh could read as an option, which is
    never handed to it, and one ssh gives no answer for — it cannot be
    started, exits non-zero or prints no server — except that, for those two,
    a host writing a port inside its brackets (`git@[host:port]:path`) is
    used without the port and the brackets, as `ssh://git@host:port/path`
    is, while a host in brackets with no port inside them keeps its
    brackets. Each of those two keeps why, naming the server used, without
    the address, which can carry a credential. An address naming no server
    answers an empty host.

    `port_443` is the adapter's declaration of its provider's server for SSH
    over port 443 and the main server it stands for. Whichever way the server
    was read — ssh's answer, or the host used as written — where it is the
    first, the second is answered, because a push that landed on the port-443
    name landed on the main server.
    """
    host, _, over_ssh, _ = _url_parts(url)
    if not host:
        return Server("")
    if not over_ssh:
        return Server(_main_server(host, port_443))
    asked = _ssh_host(host)
    if asked.startswith("-"):
        return _unanswered(host, port_443, f"ssh was not asked which server {asked} stands "
                                           "for, because it begins with - and would be "
                                           "read as an option")
    left = job.deadline - job.clock.monotonic()
    if left <= 0:
        raise Expired()
    answer = run_ssh(["-G", asked], timeout=left, cwd=job.cwd, env=job.env)
    if answer.timed_out:
        raise Expired()
    unanswered = f"ssh gave no answer for which server {asked} stands for"
    if answer.returncode is None:
        return _unanswered(host, port_443, unanswered, said(answer))
    if answer.returncode != 0:
        return _unanswered(host, port_443, unanswered,
                           f": ssh exited {answer.returncode}{said(answer)}")
    server = _printed_server(answer.stdout)
    if not server:
        return _unanswered(host, port_443, unanswered,
                           f": ssh printed no {SSH_SERVER_OPTION}")
    return Server(_main_server(server, port_443))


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


def no_pass(job: Job, tree: str, repo: str, unread: list[tuple[str, str]],
            ssh_said: str = ""):
    """Fail the lookup: no trusted pass, naming each commit whose statuses
    could not be read. `ssh_said` is the clause saying why ssh gave no answer
    for the server looked on (`Server.said`), or "", and ends the failure
    either way, as it ends a failed post."""
    if unread:
        # Each unread commit carries the tail of what the tool said when its
        # read was refused, so the failure says why and not only which.
        words = "".join(f"; {commit}{said_there}" for commit, said_there in unread
                        if said_there)
        job.fail(f"no trusted pass names tree {tree} in {repo}; the statuses of "
                 f"{' '.join(commit for commit, _ in unread)} could not be read, "
                 f"which is no pass either{words}{ssh_said}")
    job.fail(f"no trusted pass names tree {tree} on the commits asked about in {repo}"
             f"{ssh_said}")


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
