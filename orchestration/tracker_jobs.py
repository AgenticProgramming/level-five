"""What every built-in tracker adapter's jobs share, whichever tracker answers them.

The GitHub adapter (`github_tracker`) and the GitLab adapter (`gitlab_tracker`)
carry out the same jobs, those `tracker.JOBS` names, against different
services. Everything about those jobs that is not about a service is here,
once, and both adapters use it:

- **the markers** an item's body carries (`l5-sync-key: `, `l5-path: `,
  `l5-slug: `, `l5-category: ` and a marker for each other part of a brief's
  classification no column holds, such as `l5-severity: `, and the
  `l5-story-begin`/`l5-story-end` projection region), with the one reader of
  a marker line's value (`marker_value`); how a filed body is composed from
  an entry (`read_entry`); and how a brief and a filed item are read back out
  of an issue (`fetched`, `filed_item`), through the one reader of an issue's
  brief body (`brief_body`). **A brief is held once**, where the tracker
  already keeps it: its title and body as the issue's own, what a story
  should leave alone under a heading in that body
  (`NOT_IN_SCOPE_HEADING`), each part of its classification in the column
  the adapter's settings give it (`Job.classification_columns`) or, where
  none does, in its marker, and the key, paths, slug and the kind it was
  filed under in markers. No encoded copy is written; an issue filed before
  this carries one (`l5-payload: `), which is read for a part it holds
  nowhere else. An issue an earlier attempt at filing an entry may have made
  is given the marker of each part no column is to hold and its text holds
  nowhere (`with_missing_markers`), so a part is not lost where the setting
  naming its column was emptied while the filing waited. A marker is read
  only where it is a line of its own outside every fenced code block
  (`markdown_fences`), since GitHub and GitLab show
  one quoted in a fenced block, a code span or an indented code block as
  code, and none of those is a marker line of its own outside a fence; and
  before the markers are written, a fence the brief's body or a story's copy
  leaves open is closed, so the markers written are read back, and a value
  no marker line can hold is refused before anything is written;
- **the issue filed under a key**: of the issues a search for the key
  answered, the earliest filed whose body carries the key's marker as a line
  of its own (`issue_filed_under`). An issue carrying the marker whose number
  is not a whole number is never chosen: where one is among them, which
  issue is the earliest is not known, and the lookup fails;
- **how the dedupe answer ends** (`dedupe_answer`): what was read, with the
  asked paths it does not cover in full named and why, where a read was
  refused or the job's time ran out after something had been read, and the
  failure itself where nothing had;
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
  otherwise, so the key always names the issue when handed back. A question
  asking for the key alone (`KEY_ALONE`) is answered that key and its label
  (`resolved`), and nothing that only composing the brief reads or refuses
  stands in its way;
- **which labels name a brief's kind** (`kind_labels`): those whose words
  after the configured prefix are a kind the target's list declares, or a
  name one of them replaced, the list being the one the job is handed
  (`tracker.Declared`);
- **what a fetch says of a part it found nowhere** (`FOUND_NOWHERE`): the
  part and where it was looked for, each adapter naming the column that
  should hold it or the setting that is empty (`Job.looked_for`);
- **the routing** of a newly filed item's column, the mapping of a story's
  moment to its column, and back, the moments a column stands for
  (`moments_of`);
- **the status read's answer**: which moments an item's column stands for,
  the column, whether the item is closed, whether a board is configured at
  all and which stories' copies the item carries, written by `status_answer`
  and read by `read_status_answer`, each adapter supplying the read of its own
  service and handing over the body it read, whose region markers are read as
  a publish reads them (`copies_in`);
- **the pass text** a passing suite run is recorded under, the reading of it
  back, and the one comparison of the names a pass is trusted by, letter
  case ignored (`same_name`);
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
  as it is, except the reason a dedupe answer gives for a path it left: that
  quotes a tool's words, so it is answered without the user information
  (`dedupe_answer`);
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
KEY_MARKER_PREFIX = "l5-sync-key: "
SLUG_MARKER_PREFIX = "l5-slug: "
#: The marker an issue filed before each part of its brief was held once
#: carries the whole brief under, encoded. Nothing writes it any longer; it is
#: read for a part such an issue holds nowhere else.
PAYLOAD_MARKER_PREFIX = "l5-payload: "

#: What opens and closes a story's projection region, with the story id after.
STORY_BEGIN_PREFIX = "l5-story-begin: "
STORY_END_PREFIX = "l5-story-end: "

#: The words a brief's list of what a story should leave alone is written
#: under: as a heading in a filed issue's visible text, and in the request a
#: planning session is given for a brief that carries the list apart.
NOT_IN_SCOPE_HEADING = "What a story planned from this should deliberately leave alone"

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

#: The marker each part of the classification is held in where no column
#: holds it. The category's marker is written on every filing, since it
#: records the kind the brief was filed under, which a person correcting the
#: kind does not change.
CLASSIFICATION_MARKER_PREFIXES = {part: f"l5-{part}: " for part in CLASSIFICATION}
CATEGORY_MARKER_PREFIX = CLASSIFICATION_MARKER_PREFIXES["category"]

#: Every marker that is the harness's own line in an issue's body rather than
#: part of the brief's text: a fetch and the dedupe's summary drop each one.
HARNESS_MARKER_PREFIXES = (KEY_MARKER_PREFIX, PATH_MARKER_PREFIX, SLUG_MARKER_PREFIX,
                           PAYLOAD_MARKER_PREFIX, *CLASSIFICATION_MARKER_PREFIXES.values(),
                           STORY_BEGIN_PREFIX, STORY_END_PREFIX)

#: The tokens a story's moment is named by, and the setting naming its column.
MOMENT_COLUMNS = {
    "planning": "planning_column",
    "planned": "planned_column",
    "in_progress": "in_progress_column",
    "ready_to_merge": "ready_to_merge_column",
}

_T = adapters.TEXT

#: The filing label and the prefix of a brief's kind label.
FILING_SETTINGS: tuple[adapters.Setting, ...] = (
    adapters.Setting("label", _T, "l5", "The label every filed issue carries."),
    adapters.Setting("category_label_prefix", _T, "l5-",
                     "The prefix a brief's kind label is applied under. The label is "
                     "applied only where no column holds the kind — on GitHub no "
                     "project or no category_field, on GitLab no category_scope — and "
                     "is then the kind's one visible place, which a fetch reads back. "
                     "Of the labels beginning with the prefix, only one whose remaining "
                     "words are a kind the repository's list of brief kinds declares, or "
                     "a name one of them replaced, is read as a brief's kind; any other "
                     "is the repository's own and is passed over."),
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


#: What opens and closes the comment a marker line is written as.
_MARKER_OPENING, _MARKER_CLOSING = "<!-- ", " -->"


def marker_line(marker: str) -> str:
    """The line a body carries `marker` on."""
    return f"{_MARKER_OPENING}{marker}{_MARKER_CLOSING}"


def marker_value(line: str, prefix: str) -> str | None:
    """The value `line` carries as the marker `prefix` names, trailing
    whitespace aside, or None where it is not that marker's line.

    The one reader of a marker line's value, for every marker the harness
    writes. Whether the line stands outside every fenced code block is the
    caller's to ask (`markdown_fences`), since that is a question about the
    text around it."""
    line = line.rstrip()
    start = f"{_MARKER_OPENING}{prefix}"
    if (len(line) >= len(start) + len(_MARKER_CLOSING) and line.startswith(start)
            and line.endswith(_MARKER_CLOSING)):
        return line[len(start):len(line) - len(_MARKER_CLOSING)]
    return None


def marker_values(body: str, prefix: str) -> list[str]:
    """Every value `body` carries under `prefix` on a line of its own outside
    every fenced code block, in order."""
    found = (marker_value(line, prefix) for line in markdown_fences.unfenced_lines(body or ""))
    return [value for value in found if value is not None]


def holds_in_a_marker(value: str) -> bool:
    """Whether a marker line can hold `value`: it carries no line break and
    no `-->`, which would end the comment before the value does."""
    return not ("\n" in value or "\r" in value or "-->" in value)


def recorded_payload(body: str, marker: str):
    """The payload last recorded under `marker` on a line outside every fenced
    code block, None where none is; raises if undecodable."""
    found = marker_values(body, marker)
    if not found:
        return None
    return json.loads(base64.b64decode(found[-1], validate=True).decode("utf-8"))


def carries_key_marker(body: str, key: str) -> bool:
    """Whether `body` carries the key marker for `key` as a line of its own,
    outside every fenced code block."""
    return key in marker_values(body, KEY_MARKER_PREFIX)


def _is_marker_line(line: str) -> bool:
    """Whether `line` is one of the harness's own marker lines
    (`HARNESS_MARKER_PREFIXES`), whether it stands outside every fenced code
    block being the caller's to ask."""
    return any(marker_value(line, prefix) is not None for prefix in HARNESS_MARKER_PREFIXES)


def brief_body(body: str) -> str:
    """An issue's body as the brief's text: the body less the harness's own
    lines — each marker line outside every fenced code block
    (`HARNESS_MARKER_PREFIXES`), an older issue's encoded copy among them, and
    every story's projection region, its begin and end markers included —
    with the blank lines left at its end dropped.

    The one reader of an issue's brief body: a fetch answers it whole as the
    brief's body, and the dedupe answers its opening as an item's summary. A closer
    the filing wrote after a fence the brief's body left open is the brief's
    text, so a body filed open comes back closed."""
    rows = markdown_fences.lines(body or "")
    fenced = markdown_fences.fenced_lines(body or "")
    kept: list[str] = []
    region = None
    for row, inside in zip(rows, fenced):
        if region is not None:
            if not inside and marker_value(row, STORY_END_PREFIX) == region:
                region = None
            continue
        if not inside:
            begun = marker_value(row, STORY_BEGIN_PREFIX)
            if begun is not None:
                region = begun
                continue
            if _is_marker_line(row):
                continue
        kept.append(row)
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept)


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

    `classification_columns`, `looked_for` and `own_label` are the adapter's
    to answer: which parts of a brief's classification its settings hold in a
    column of the tracker's own, where beside the issue's text a fetch looked
    for a part, and which labels it applies for itself rather than for a
    brief's kind. A job that answers none of them holds every part in a
    marker and owns only the filing label.

    `declared` is what is declared of the values a brief's parts may hold, as
    the tracker seam hands it over; a job handed none reads the harness's own.
    """

    def __init__(self, settings: dict, timeout: float, cwd, env, *, clock=time,
                 declared: tracker.Declared | None = None):
        self.declared = declared if declared is not None else tracker.Declared()
        self._kinds_read = False
        self._kinds = None
        self.settings = settings
        self.cwd = cwd
        self.env = env
        self.clock = clock
        self.deadline = clock.monotonic() + timeout
        self.err: list[str] = []
        self.out: list[str] = []
        self.fail_code = 1
        self.made = ""

    def classification_columns(self) -> tuple[str, ...]:
        """The parts of `CLASSIFICATION` a column of the tracker holds, in
        declared order; every other part is held in its marker."""
        return ()

    def looked_for(self, part: str) -> str:
        """Where, beside the issue's text, a fetch that found `part` nowhere
        looked for it, in words following "looked for in": the column its
        setting names and what stands there, or no column and the setting
        that is empty. "" where the adapter holds no part in a column."""
        return ""

    def kinds(self):
        """The target's list of kinds (`story_brief.KindList`), read at most
        once in the job, or None where it cannot be read."""
        if not self._kinds_read:
            self._kinds_read, self._kinds = True, self.declared.kinds()
        return self._kinds

    def own_label(self, label: str) -> bool:
        """Whether `label` is one the adapter applies for itself, which is
        never read as a brief's kind label."""
        filing = self.settings.get("label") or ""
        return bool(filing) and label == filing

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
    anything else a job raises answers 75 for a sync and 1 for the others. A
    question asking what is filed that had read something before its bound
    passed or a read was refused ends neither way: it answers what it read,
    with exit status zero (`dedupe_answer`). Every answer, one stopped at its
    bound among them, is held to the limits given, as a configured command's
    output is read.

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
    where the payload names none, for the adapter to write to each part's
    column; `document` is the entry as handed over. `markers` are the markers
    the body carries, each as the part it holds, its prefix and its value.
    `offered_before` says an earlier attempt at the entry reached the tracker
    (`_offered_before`), so the issue found under its key may be one that
    attempt made.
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
    markers: tuple[tuple[str, str, str], ...] = ()
    offered_before: bool = False


#: How the reason of an entry the queue held back ends, as the queue's
#: `blocker_references` words it: something the entry waits on had not landed,
#: so an attempt was counted and the tracker was asked nothing.
_HELD_BACK = "so it was not offered to the tracker"


def _offered_before(entry: dict) -> bool:
    """Whether an earlier attempt at `entry` was offered to the tracker.

    The entry's own count of attempts says so, after a crash as well, since
    the queue counts an attempt whose end it never heard. An attempt the
    queue counted while it held the entry back was not offered, and the
    reason that left on the entry tells the two apart: an entry is offered
    only once everything it waits on has landed, which it then stays, so an
    entry still carrying that reason has never been offered."""
    attempts = entry.get("attempts")
    if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts <= 0:
        return False
    return not text(entry.get("last_error")).endswith(_HELD_BACK)


def _closed(text_: str) -> str:
    """`text_` with the fence it leaves open at the top level closed, so a
    line written after it stands outside every fenced code block; a text
    leaving none open is answered as it is."""
    closing = markdown_fences.closing_fence(text_)
    return f"{text_}\n{closing}" if closing else text_


def not_in_scope_section(entries: list[str]) -> str:
    """What a filed issue's visible text carries for a brief's list of what a
    story should leave alone: `NOT_IN_SCOPE_HEADING` as a heading, then a
    bullet per entry, a line break inside an entry kept inside its bullet."""
    bullets = "\n".join("- " + one.replace("\n", "\n  ") for one in entries)
    return f"## {NOT_IN_SCOPE_HEADING}\n\n{bullets}"


def read_entry(job: Job, question: bytes) -> Entry:
    """The entry on stdin, read and composed for filing, or the reason it cannot be.

    The body filed is the brief's body, with any fenced code block it leaves
    open closed; then, where the brief carries a list of what a story should
    leave alone, that list under `NOT_IN_SCOPE_HEADING`; then, each a line of
    its own after a blank line, the key marker, a marker per path, the slug's
    marker, the category's marker recording the kind the brief was filed
    under, and the marker of each other part of the classification no column
    holds (`Job.classification_columns`). No encoded copy of the brief is
    written: each part is held once, the title and body as the issue's own,
    each part with a column in that column, and the rest in its marker.

    A value one of those markers would carry that no marker line can hold
    (`holds_in_a_marker`) refuses the entry, naming its part, before anything
    is written.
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
    classification = {name: text(payload.get(name)) for name in CLASSIFICATION}
    raw_paths = payload.get("paths")
    paths = [one for one in (text(p) for p in raw_paths) if one] \
        if isinstance(raw_paths, list) else []
    raw_scope = payload.get("not_in_scope")
    not_in_scope = [one for one in (text(e) for e in raw_scope) if one] \
        if isinstance(raw_scope, list) else []

    columns = job.classification_columns()
    marked = [("key", KEY_MARKER_PREFIX, key)]
    marked += [("path", PATH_MARKER_PREFIX, one) for one in paths]
    marked += [("slug", SLUG_MARKER_PREFIX, text(payload.get("slug")))]
    marked += [(part, CLASSIFICATION_MARKER_PREFIXES[part], classification[part])
               for part in CLASSIFICATION if part == "category" or part not in columns]
    marked = [one for one in marked if one[2]]
    for part, _, value in marked:
        if not holds_in_a_marker(value):
            raise Failure(1, f"the entry's {part}, {value!r}, carries a line break or "
                             "-->, which no marker line can hold, so nothing was written")

    marker = f"{KEY_MARKER_PREFIX}{key}"
    # A fence the brief's body leaves open is closed first, and one the list
    # of what to leave alone leaves open after it, so the markers below stand
    # outside every fence and a later sync reads them.
    body = _closed(text(payload.get("body")))
    if not_in_scope:
        body = _closed(f"{body}\n\n{not_in_scope_section(not_in_scope)}")
    body += "\n\n" + "\n".join(marker_line(prefix + value) for _, prefix, value in marked)
    column = routed_column(job.settings, classification["category"], paths)

    aliases = entry.get("aliases")
    aliases = [text(one) for one in aliases] if isinstance(aliases, list) else []
    return Entry(key=key, title=title, body=body, marker=marker, paths=tuple(paths),
                 classification=classification, column=column,
                 aliases=tuple(one for one in aliases if one), document=entry,
                 markers=tuple(marked), offered_before=_offered_before(entry))


def with_missing_markers(job: Job, entry: Entry, body: str) -> str | None:
    """`body`, the text of the issue found under the entry's key, with the
    marker of each part the entry carries that is held nowhere added to it;
    None where there is nothing to add.

    A filing waiting on a column the board lacks leaves an issue that does not
    yet hold that part. Where the setting naming the column is emptied
    meanwhile, no column is to hold the part and no marker was written for it,
    so its marker is added here, as `read_entry` composes it. A part is held
    already, and adds nothing, where a column is to hold it, where the text
    carries a marker of it whatever its value, or where an older issue's
    encoded copy holds it; so once added, a marker is not added again.

    Only an issue an earlier attempt may have made is finished so
    (`Entry.offered_before`): one an entry finds on its first offer was filed
    already, and its text is left as it is. So is the text of an issue whose
    encoded copy cannot be decoded, since what it holds is not known and a
    fetch refuses that issue whatever is added.

    The markers go directly below the entry's key marker, which is a line of
    its own outside every fenced code block, and end as that line does.
    """
    if not entry.offered_before:
        return None
    try:
        copy = recorded_payload(body, PAYLOAD_MARKER_PREFIX) or {}
        in_copy = {part for part, _, _ in entry.markers
                   if _held(copy.get("paths" if part == "path" else part))}
    except Exception:  # noqa: BLE001 - an undecodable copy holds what nobody knows
        return None
    columns = job.classification_columns()
    missing = [marker_line(prefix + value) for part, prefix, value in entry.markers
               if part not in columns and part not in in_copy
               and not marker_values(body, prefix)]
    if not missing:
        return None
    rows = body.split("\n")
    at = next(index for index, (row, inside)
              in enumerate(zip(rows, markdown_fences.fenced_lines(body)))
              if not inside and marker_value(row, KEY_MARKER_PREFIX) == entry.key)
    ending = "\r" if rows[at].endswith("\r") else ""
    return "\n".join(rows[:at + 1] + [one + ending for one in missing] + rows[at + 1:])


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

#: The fetch question's field that, carried true, asks an adapter for the
#: item's key and label alone and for nothing of its brief. Only an adapter is
#: handed it: a configured command is asked the question it always was.
KEY_ALONE = "key_alone"


@dataclass(frozen=True)
class Query:
    """A query question: a key to fetch, or the paths dedupe asks about.
    `key_alone` says only what the key resolves to is wanted."""

    key: str
    asked: tuple[str, ...]
    paths: tuple[str, ...]
    key_alone: bool = False


def read_query(question: bytes) -> Query:
    """The question on stdin, or the reason it is not one."""
    document = parsed(question.decode("utf-8", "replace"))
    if not isinstance(document, dict):
        raise Failure(1, "the question on stdin is not a JSON document")
    key = text(document.get("key"))
    if key:
        return Query(key, (), (), key_alone=document.get(KEY_ALONE) is True)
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
    """Fail a fetch, or the resolving of a key alone, whose issue could not be
    compared with `home`, the project or repository a bare number resolves to;
    `why` ends the failure."""
    job.fail(f"whether the item {key} is in {home} could not be established, so no key "
             f"is answered for it{why}")


def label_names(held) -> list[str]:
    """The names of the labels a service answered for an issue, each a name
    or an object carrying one; none where it answered no list."""
    if not isinstance(held, list):
        return []
    return [one if isinstance(one, str) else str(one.get("name") or "")
            for one in held if isinstance(one, (str, dict))]


def kind_labels(job: Job, labels) -> list[str]:
    """Those of `labels` that count as a brief's kind label: each beginning
    with `category_label_prefix`, its remaining words a kind the target's list
    declares or a name one of them replaced (`Job.kinds`), that is not the
    adapter's own (`Job.own_label`). Where that list cannot be read, which
    words name a kind is not known, and every label under the prefix but the
    adapter's own counts.

    The one rule for which labels name a kind. A fetch reads the kind from
    what it answers (`_kind_label`), and a filing tried again asks through it
    whether the issue already shows a kind (`shows_a_kind`), which it then
    leaves as it is, so a kind label somebody corrected while the filing
    waited stays the only one. Any other label under the prefix is the
    repository's own and changes neither."""
    prefix = job.settings["category_label_prefix"]
    under = [one for one in labels if one.startswith(prefix) and not job.own_label(one)]
    kinds = job.kinds() if under else None
    if kinds is None:
        return under
    return [one for one in under if one[len(prefix):] in kinds.accounted]


def kinds_own_label(job: Job, category: str) -> str:
    """The label a filing applies for a brief of the kind `category`."""
    return f"{job.settings['category_label_prefix']}{category}"


def shows_a_kind(job: Job, category: str, labels) -> bool:
    """Whether an issue carrying `labels` is left without a label for its
    entry's kind, `category`: it carries that label already, or one that
    names a kind (`kind_labels`)."""
    return kinds_own_label(job, category) in labels or bool(kind_labels(job, labels))


def _kind_label(job: Job, key: str, labels) -> str:
    """The kind the issue's one kind label (`kind_labels`) names, less the
    prefix; "" where it carries none. More than one is never guessed between:
    the fetch fails naming them."""
    kinds = kind_labels(job, labels)
    if len(kinds) > 1:
        job.fail(f"the item {key} carries more than one kind label ({', '.join(kinds)}), "
                 "so which kind its brief is cannot be told and no brief is answered")
    return kinds[0][len(job.settings["category_label_prefix"]):] if kinds else ""


def _held(value) -> bool:
    return value is not None and value != ""


def _as_severity(value):
    """A severity read as text answered as the integer it names; any other
    value as it is, so the story-brief schema names what is wrong with it."""
    if isinstance(value, str) and _WHOLE_NUMBER.fullmatch(value):
        return int(value)
    return value


#: The fetch answer's field naming each part of the brief found nowhere, and
#: what each of its items carries: the part, and where it was looked for.
FOUND_NOWHERE = "found_nowhere"
NOWHERE_PART = "part"
NOWHERE_LOOKED_FOR = "looked_for"


def _found_nowhere(job: Job, brief: dict) -> list[dict]:
    """Each part `brief` carries none of, of those an issue holds apart from
    its title and its body's text, with where a fetch looked for it: the
    slug, which only the issue's text holds, and each part of the
    classification."""
    nowhere = []
    for part in ("slug", *CLASSIFICATION):
        if part in brief:
            continue
        places = ["the issue's text"]
        if part == "category":
            places.append("its labels")
        if part in CLASSIFICATION:
            places.append(job.looked_for(part))
        nowhere.append({NOWHERE_PART: part,
                        NOWHERE_LOOKED_FOR: " and ".join(one for one in places if one)})
    return nowhere


def _brief_of(job: Job, key: str, body: str, copy: dict | None, *, title: str,
              labels, columns) -> dict:
    """The brief the issue holds, each part read from where the issue holds
    it now, as `fetched` describes."""
    copy = copy or {}
    held = job.classification_columns()
    in_columns = columns() if held else {}
    brief: dict = {"title": title or copy.get("title") or ""}
    slug = (marker_values(body, SLUG_MARKER_PREFIX) or [""])[-1] or copy.get("slug")
    if _held(slug):
        brief["slug"] = slug
    brief["body"] = brief_body(body)
    for part in CLASSIFICATION:
        value = in_columns.get(part, "") if part in held else ""
        if not value and part == "category":
            value = _kind_label(job, key, labels)
        if not value:
            value = (marker_values(body, CLASSIFICATION_MARKER_PREFIXES[part]) or [""])[-1]
        if not value:
            value = copy.get(part)
        if _held(value):
            brief[part] = _as_severity(value) if part == "severity" else value
    paths = marker_values(body, PATH_MARKER_PREFIX) or copy.get("paths")
    if paths:
        brief["paths"] = paths
    for part in ("not_in_scope", "blocked_by"):
        if _held(copy.get(part)):
            brief[part] = copy[part]
    return brief


def _named(job: Job, key: str, number: str, *, address: str, is_home, home: str) -> dict:
    """The key and the label of the item `key` names, as a fetch and a
    question asking for the key alone are both answered them.

    The key is the one that names the item when it is handed back to the same
    adapter's item job, decided once here for every adapter:

    - a key in `number_form` is answered `number`, and nothing more is asked;
    - any other key, an issue's address, is answered `number` where `is_home`
      establishes that the issue is in `home`, the project or repository a
      bare number resolves to, and otherwise `address`, the issue's address as
      the service answered it, never the key as typed;
    - where `is_home` cannot establish which, it fails the job through
      `uncompared`, and where the issue is elsewhere and the service answered
      no address for it, the job fails here; either way no key is answered.

    `is_home` is called only for a key not in number form, so the key of a
    question asked by a number is decided with no request beyond reading the
    issue. The label is always `#` and the number.
    """
    if number_form(key) is not None or is_home():
        answered = number
    elif address:
        answered = address
    else:
        job.fail(f"the item {key} is not in {home}, and no address was answered for it, "
                 "so no key names it")
    return {"key": answered, "label": f"#{number}"}


def resolved(job: Job, key: str, number: str, *, address: str, is_home, home: str) -> str:
    """The answer to a fetch question asking for the key alone (`KEY_ALONE`):
    the key and label a fetch of the same issue answers (`_named`). It says
    nothing of a brief, neither what the issue's is nor whether it holds one."""
    return compact(_named(job, key, number, address=address, is_home=is_home, home=home))


def fetched(job: Job, key: str, number: str, body: str, *, address: str,
            is_home, home: str, title: str = "", labels=(), columns=None) -> str:
    """The fetch question's answer: the key the item is recorded under, its
    label and the brief the issue holds.

    The brief is composed from the issue, each part read from where the issue
    holds it now, so a value a person corrects on the board is what the next
    plan reads:

    - the title is the issue's `title`, and the body is the issue's `body`
      as `brief_body` reads it, the harness's own lines dropped;
    - each part of the classification is the first of: its column's value,
      where the adapter holds that part in a column
      (`Job.classification_columns`) and the item holds one there, read by
      `columns()`, which answers each such part's value, "" where the item
      holds none; for the kind, its kind label among `labels` (`_kind_label`);
      the part's marker, the category's marker for the kind; and the
      encoded copy an issue filed before this reading carries, where it
      carries one. A severity read as text is answered as an integer;
    - the slug is its marker's, else the encoded copy's; the paths are the
      path markers', in order, else the encoded copy's; and the list of what
      to leave alone and the blockers come only from an encoded copy, since a
      brief filed now carries the first in its body and its blockers in the
      tracker's own record.

    An issue carrying neither a key marker nor an encoded copy holds no
    brief, and is answered without one. `columns` is called only for an
    issue that holds a brief and an adapter holding some part in a column,
    so a fetch reads the board only then; it fails the fetch where what it
    reads cannot be read. Nothing is written.

    Where a brief is answered, the slug and each part of the classification
    it was found to carry nowhere are named beside it, under `FOUND_NOWHERE`,
    with where each was looked for (`_found_nowhere`). Whether a brief may do
    without one is its reader's to decide: an area, which a brief need not
    name, is among them wherever none is found.

    The key and the label are `_named`'s.
    """
    try:
        copy = recorded_payload(body, PAYLOAD_MARKER_PREFIX)
        if copy is not None and not isinstance(copy, dict):
            raise ValueError("the payload is not a JSON object")
    except Exception:  # noqa: BLE001 - an undecodable payload is this answer's failure
        job.fail(f"the payload recorded against {key} could not be decoded")
    answer = _named(job, key, number, address=address, is_home=is_home, home=home)
    if copy is not None or marker_values(body, KEY_MARKER_PREFIX):
        brief = _brief_of(job, key, body, copy, title=title, labels=labels,
                          columns=columns or dict)
        answer["brief"] = brief
        nowhere = _found_nowhere(job, brief)
        if nowhere:
            answer[FOUND_NOWHERE] = nowhere
    return compact(answer)


def filed_item(key: str, title: str, body: str, asked) -> dict:
    """One item of the dedupe answer: the asked paths it carries, the opening
    of its body, the keys it is filed under, and the kind it was filed under.

    A path is attributed only where its marker is a line of its own, trailing
    whitespace aside, outside every fenced code block, as the kind and the
    keys are read only from a marker on such a line, so a brief quoting
    another's markers in a fenced block, a code span or an indented code
    block is attributed none of them. The kind is the category marker's,
    which records the kind the brief was filed under, or, for an issue filed
    before that marker was written, its encoded copy's; a kind a person
    corrected on the board is not it, since what a brief is filed under does
    not change. The summary is the opening of the body a fetch answers whole
    (`brief_body`), cut to `tracker.ITEM_SUMMARY_LENGTH`.

    `key` is the issue's address, which no brief is filed under, so the keys
    its own key markers hold are answered beside it, under `filed_under`:
    they are what a brief about to be filed is compared with. An issue
    carrying no key marker is answered without the field.
    """
    carried = set(marker_values(body, PATH_MARKER_PREFIX))
    item = {
        "key": key,
        "title": title,
        "summary": brief_body(body)[:tracker.ITEM_SUMMARY_LENGTH],
        "paths": [one for one in asked if one in carried],
    }
    filed_under = [one for one in dict.fromkeys(marker_values(body, KEY_MARKER_PREFIX))
                   if one]
    if filed_under:
        item["filed_under"] = filed_under
    kinds = marker_values(body, CATEGORY_MARKER_PREFIX)
    if kinds:
        kind = kinds[-1]
    else:
        try:
            kind = recorded_payload(body, PAYLOAD_MARKER_PREFIX).get("category")
        except Exception:  # noqa: BLE001 - no usable payload is no kind
            kind = None
    if isinstance(kind, str) and kind:
        item["category"] = kind
    return item


#: Why a path went unanswered where the job's own bound passed first.
OUT_OF_TIME = "the tracker job ran out of time before this path was answered for in full"

#: The most characters of why an answer was cut short that each path it left
#: carries. Every one of them carries it, so for a scope of many paths a long
#: refusal repeated whole could by itself make the answer longer than is read.
STOPPED_REASON_LENGTH = 240


def dedupe_answer(job: Job, items: list[dict], unchecked: dict[str, str] | None = None, *,
                  stopped: Exception | None = None, left=(), read: bool = True) -> str:
    """The dedupe question's answer, whole or cut short.

    `items` is what was read, and `unchecked` maps each asked path already
    known not to be answered in full to why. `stopped` is what ended the
    reading early, where something did: the job's bound passing (`Expired`)
    or a read that failed after its attempts (`Failure`). `left` is then the
    asked paths it left unanswered, and `read` says whether anything had been
    read before it.

    The one end of an answer cut short, for both adapters. Where nothing had
    been read, `stopped` is raised again, so the job ends as a job stopped or
    refused ends. Where something had, the items stand and each of `left` is
    named with why, on one line and by its end where it is long
    (`STOPPED_REASON_LENGTH`), so the harness can ask again about those paths
    alone; the whole of it is said on stderr. The reason is answered without
    the user information an address in it carries, since stdout is printed as
    answered. An answer with nothing unchecked carries no such field.
    """
    named = dict(unchecked or {})
    if stopped is not None:
        if not read:
            raise stopped
        why = stopped.message if isinstance(stopped, Failure) else OUT_OF_TIME
        job.say(f"the answer was cut short and carries what was read: {why}")
        why = tracker.tail(" ".join(without_user_information(why).split()),
                           STOPPED_REASON_LENGTH)
        named.update(dict.fromkeys(left, why))
    answer: dict = {"items": items}
    if named:
        answer["unchecked"] = [{"path": path, "reason": why}
                               for path, why in named.items()]
    return compact(answer)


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
    it names, read by `marker_value`, or None where it is not one."""
    for prefix in (STORY_BEGIN_PREFIX, STORY_END_PREFIX):
        story_id = marker_value(line, prefix)
        if story_id is not None:
            return prefix, story_id
    return None


def _region_lines(body: str) -> list[tuple[str, bool, tuple[str, str] | None]]:
    """Each line of `body`, whether it stands inside a fenced code block, and
    the region marker it is, None where it is none: the one reading of a
    region's markers, by which a copy is placed (`with_projection`) and by
    which the stories whose copies an item carries are named (`copies_in`). A marker is read only where it is a line of its
    own outside every fenced code block, so one quoted in a fenced block, a
    code span or an indented code block is none."""
    lines = body.rstrip("\n").split("\n") if body.strip("\n") else []
    fenced = markdown_fences.fenced_lines("\n".join(lines)) if lines else []
    return [(line, inside, None if inside else _region_marker(line))
            for line, inside in zip(lines, fenced)]


def copies_in(body: str) -> list[str]:
    """The stories whose copy `body` carries, each once, in the order their
    regions begin: each story a region's begin marker names, read as
    `with_projection` reads the region a later publish replaces."""
    found: list[str] = []
    for _, _, marker in _region_lines(body):
        if marker and marker[0] == STORY_BEGIN_PREFIX and marker[1] \
                and marker[1] not in found:
            found.append(marker[1])
    return found


def with_projection(body: str, story_id: str, projection: str) -> str:
    """`body` with the story's earlier projection region replaced by `projection`.

    Every line outside the region is kept as it was, so the markers the sync
    and query jobs depend on are not disturbed; a body with no region gains
    one at its end. The region's markers are read by `_region_lines`, so a
    copy of one quoted as code is never taken for the region.

    Before the begin marker, a fence the kept body leaves open is closed,
    and before the end marker, one the whole text up to it leaves open, so
    both markers stand outside a fence and the next publish finds the
    region. The text is read whole, rather than the projection alone,
    because a projection can read differently in place than on its own:
    where the body leaves a raw HTML block open, a line holding `<pre>` with
    no `</pre>` after it, the projection's first lines belong to that block,
    and a fence that opens and closes in the projection alone can be left
    open by the text. Taking a region out changes how the lines after it
    read in the same way, so a marker kept after one, another story's among
    them, has a fence left open ahead of it closed too. A text leaving none
    open before a marker is written exactly as before.
    """
    begin = marker_line(f"{STORY_BEGIN_PREFIX}{story_id}")
    end = marker_line(f"{STORY_END_PREFIX}{story_id}")
    kept: list[str] = []
    skipping = removed = False
    for line, inside, marker in _region_lines(body):
        if marker == (STORY_BEGIN_PREFIX, story_id):
            skipping = removed = True
        elif marker == (STORY_END_PREFIX, story_id):
            skipping = False
        elif not skipping:
            if removed and kept and not inside and _is_marker_line(line):
                kept = _closed("\n".join(kept)).split("\n")
            kept.append(line)
    head = _closed("\n".join(kept).rstrip("\n"))
    return _closed(f"{head}\n\n{begin}\n\n{projection}") + f"\n\n{end}\n"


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


def same_name(one: str, other: str) -> bool:
    """Whether `one` and `other` name the same account, or the same
    repository: alike in everything but letter case, which GitHub ignores in
    both names and GitLab in an account's. An empty name is nobody's. The one
    comparison of the names a recorded pass is trusted by, for both adapters."""
    return bool(one) and one.lower() == other.lower()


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
