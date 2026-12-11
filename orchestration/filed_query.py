"""Asking the tracker what is already filed against a path set.

This is the read side of the harness's external filing, and it is the filing
side's shape run backwards. The tracker is asked a scoped question, the
question goes to it as JSON, the answer comes back as JSON, and the exit code
says whether it answered. Who answers is the tracker seam's choice: the
adapter the `tracker` block names, run in this process (GitHub's and
GitLab's are built in), or the `filed_query_command` a target configured for
a tracker no adapter covers (Jira, files in source control), exactly as
`sync_command` files for one. Either answers in a command's terms, and the
reading below is the same for both.

**The question is scoped rather than a listing, and that is what makes it
scale.** A command asked to enumerate everything open transfers a tracker's
whole backlog in order to answer a question about one directory, and it gets
worse as the tracker grows. A command asked what is filed against a path set
transfers what is about that code, and it pushes the searching to the only
thing that knows how the tracker searches. So there is no listing operation
here and no call site may ask for everything. The question stays scoped
however an answerer finds the answer: GitLab's issue search reads every term
as AND and has no OR, so the GitLab adapter's query job (`gitlab_tracker`)
answers it by reading the open briefs and the rejected ones, and the GitHub
adapter's (`github_tracker`) answers a scope of many paths from one reading of
every filed brief, where that takes fewer requests than searching for the
paths would. What crosses this boundary is still only what is about that code.

**Nothing known and nothing filed are different answers, and a caller must be
able to tell them apart.** An empty item list is what both look like, so the
answer says whether it was answered at all — a caller reading only the items
would report silence as agreement, and file a duplicate while believing dedupe
had run. `Answer.answered` is that flag, and a later caller that cannot get one
should say dedupe did not run rather than proceed as though the tracker were
empty.

**An answer too large or too slow to have in one go is asked for in parts.**
What is filed against one path set is not small on a tracker that has held
every brief of a long-running repository: measured on 2026-12-10, one module
directory of this repository matched 188 briefs. The first question carries
the whole scope. Where the answer to a question is longer than
`MAX_STDOUT_BYTES`, or holds more items than `filed_query_max_items`, the
question is asked again about each half of its paths, down to a single path;
where an answer itself names paths it does not cover, the question is asked
again about those paths alone, for as long as each answer covers some of what
the one before left. The answers are joined, each item once with every path
any of them gave it. Each question is held to one `filed_query_timeout_seconds`
however many paths it carries, and one query stops asking once it has taken
`QUERY_TIMEOUTS` times that. A scope whose first answer is whole is asked
about once, and a tracker that answers nothing is asked once.

**A part that could not be had is named, never read as nothing filed.** Each
asked path the answers did not cover in full is in `Answer.unchecked` with
why — its own answer past a bound, the answerer not covering it, the question
about it failing, or the query's time gone before it was reached — and what
was read for the other paths is used. `unchecked_said` words what went
unchecked, once, for every report of it.

The query is **total**: every failure mode returns an answer, and none of them
raises. An absent command, one that cannot be launched, one that exits
non-zero, one that runs past its timeout, one whose stdout is not a single JSON
document and one whose stdout does not satisfy the filed-items schema each
answer nothing for the paths they were asked about, and a query none of whose
questions was answered is nothing known, with the reason. A failed query costs
dedupe and costs nothing else. Only `resolve_settings` refuses, and only to a
terminal caller that asked for a refusal; `query` consumes its problem into
the answer.

**No silent bound.** A path whose own answer passes the byte bound or the item
bound is named as unchecked with the bound it passed, and a text field
shortened to the per-field bound is named in `Answer.excluded`. A document over
the byte bound is never parsed: cut off partway it could still parse, and would
then report a missing brief as not filed. The one limit that says nothing in
the answer is an item's summary, cut to `tracker.ITEM_SUMMARY_LENGTH`, because
the contract says only its opening is read.

**An item is known by every key it is filed under.** A brief is compared by its
own identity's key, and an adapter reports an item by the tracker's name for
it, which no brief is filed under. So an item may carry the keys it is filed
under beside its own, and `by_every_key` answers every key an answer's items
can be recognised by, which is what every caller compares through.

**Whether a closed item suppresses a refiling is the answering command's
policy.** The harness must not encode it, must not infer it, and must not add a
field that would let it start; see `schemas/filed-items.schema.json`, where a
reader meets the rule, the GitHub adapter's query job, which reports open
items and items closed as not planned, and the GitLab adapter's, which reports
open items and closed items carrying its rejection label.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import schema_validator
import tracker

#: The command that answers what is already filed against a path set.
COMMAND_KEY = "filed_query_command"

#: How long that command may run before it is killed.
TIMEOUT_KEY = "filed_query_timeout_seconds"

#: How many items the harness will read out of one answer.
MAX_ITEMS_KEY = "filed_query_max_items"

#: The shape a command's stdout must satisfy.
ITEMS_SCHEMA = "filed-items"

#: How long the command may run when the target configures no timeout. A real
#: duration rather than zero, for `sync_timeout_seconds`' reason: zero here
#: would be no bound at all, which is the failure a bound exists to prevent.
#: Every path through this query is bounded in time.
DEFAULT_TIMEOUT_SECONDS = 30.0

#: How many timeouts' worth of time one query may take over every question it
#: asks. Each question has a whole timeout to itself, so a scope asked about
#: in parts takes longer than one timeout, and this is what ends it however
#: the tracker behaves: no question is asked past it, and the last is stopped
#: at it.
QUERY_TIMEOUTS = 10

#: How many items one answer may carry when the target declares no bound. Set
#: where an answer within `MAX_STDOUT_BYTES` ordinarily holds fewer — measured
#: on 2026-12-10, the 188 briefs filed against one module directory of this
#: repository were 359 KB — so the byte bound is the one that normally decides
#: whether a question is asked again in parts. A bound an ordinary answer
#: passes splits a question that one answer would have settled.
DEFAULT_MAX_ITEMS = 1000

#: The most stdout this will read from a command. A document larger than this
#: is not read whole and is not parsed at all, because a document truncated
#: mid-token is not a document — so an over-long answer is asked for again
#: about fewer paths, rather than read as a partial answer that looks complete.
MAX_STDOUT_BYTES = 1 << 20

#: The longest any one text field of an item may be, its summary aside. Longer
#: text is shortened to the bound and the shortening is named in the answer,
#: because the fields go on to be read by a person and an unbounded one is an
#: unbounded read of somebody else's stdout.
MAX_TEXT_LENGTH = 4096


@dataclass(frozen=True)
class Item:
    """One item the command reported, and nothing the harness invented.

    Every field is what the command said, bounded in length: no status is
    parsed, no policy is inferred, and no field is synthesized for a command
    that did not report one. Beside the key and the paths, `category` and
    `filed_under` are read rather than only recorded.
    `category` is the kind the item was filed under, where the command could
    say; a caller compares it with the list of kinds it files under, to try a
    kind that list does not account for as a possible old name for a filing.
    `filed_under` is the keys the item is filed under, where the command could
    say; a brief is recognised as filed by any of them as by `key`
    (`by_every_key`). Each is empty where the command reported none.
    """

    key: str
    title: str
    summary: str = ""
    paths: tuple[str, ...] = ()
    category: str = ""
    filed_under: tuple[str, ...] = ()


@dataclass(frozen=True)
class Unchecked:
    """One asked path the answer does not cover in full, and why."""

    path: str
    reason: str


@dataclass(frozen=True)
class Answer:
    """What one query established, including that it established nothing.

    `answered` is the whole of the difference between nothing filed and
    nothing known: it is true only where at least one question was answered in
    the shape this module accepts. `items` is empty in both cases, so a caller
    reading it alone cannot tell them apart and must read the flag.

    `asked` is the paths the query was about and `unchecked` each of them that
    is not covered in full, with why — every one of them on an answer that
    establishes nothing. `whole` is the one reading of both: every path was
    checked. Items read for an unchecked path are in `items` all the same.

    `reason` says why nothing was known, and is empty on an answer that was
    given. `excluded` names what a bound left out of the items themselves.
    """

    items: tuple[Item, ...] = ()
    answered: bool = False
    reason: str = ""
    excluded: tuple[str, ...] = ()
    asked: tuple[str, ...] = ()
    unchecked: tuple[Unchecked, ...] = ()

    @property
    def whole(self) -> bool:
        """Whether every path asked about was checked in full."""
        return self.answered and not self.unchecked


@dataclass(frozen=True)
class Settings:
    """What a query needs from the target's configuration, already resolved."""

    command: str
    timeout: float
    max_items: int
    #: What answers the question, as the tracker seam chose it: the adapter
    #: the tracker block names or the configured command. Unset, `command`
    #: is run.
    carrier: object = None

    def answerer(self):
        """The carrier that answers, the configured command where none was chosen."""
        return self.carrier if self.carrier is not None else tracker.Command(self.command)


def resolve_settings(config: dict):
    """The settings a query runs under, or the reason they are refused.

    Returns `(settings, problem)`, in the shape the sweep's own transport
    build already takes and for its reason: a terminal caller may refuse a configuration it cannot
    obey, while `query` below consumes the problem into its answer rather than
    raising on it. An **absent command is not a problem** — a target that
    queries nothing is the ordinary case, and it gets no settings and no
    complaint.

    A `filed_query_timeout_seconds` that is not a positive number and a
    `filed_query_max_items` that is not a positive integer are each a problem
    naming the key and the value. Neither falls back to its default: a bound
    that cannot be read is a bound the target did not declare, and obeying the
    default in its place would obey a number nobody wrote. Both are checked
    above the command, so a target that declares an unusable bound and no
    command is still told about the bound.
    """
    problems: list[str] = []

    declared_timeout = config.get(TIMEOUT_KEY)
    timeout = DEFAULT_TIMEOUT_SECONDS
    if declared_timeout is not None:
        try:
            timeout = float(declared_timeout)
        except (TypeError, ValueError):
            timeout = 0.0
        if timeout <= 0:
            problems.append(
                f"{TIMEOUT_KEY}: {declared_timeout!r} is not a positive number "
                "of seconds, and a filed-query command must be bounded in time"
            )

    declared_max = config.get(MAX_ITEMS_KEY)
    max_items = DEFAULT_MAX_ITEMS
    if declared_max is not None:
        try:
            max_items = int(str(declared_max))
        except (TypeError, ValueError):
            max_items = 0
        if max_items <= 0:
            problems.append(
                f"{MAX_ITEMS_KEY}: {declared_max!r} is not a positive integer, "
                "and an answer must be bounded in how many items it carries"
            )

    if problems:
        return None, "; ".join(problems)

    carrier, problem = tracker.carrier(config, tracker.QUERY)
    if problem:
        return None, problem
    if carrier is None:
        return None, ""
    return Settings(command=carrier.describe(), timeout=timeout,
                    max_items=max_items, carrier=carrier), ""


def _nothing_known(reason: str, asked=(), unchecked=None) -> Answer:
    """The one construction site for an answer that establishes nothing.

    Every way of knowing nothing funnels through here, so they cannot disagree
    about what such an answer looks like: no items, `answered` false, a reason
    saying which way it was, and every asked path unchecked — for that reason
    where `unchecked` gives no path one of its own.
    """
    asked = tuple(dict.fromkeys(asked))
    why = unchecked or {}
    return Answer(reason=reason, asked=asked,
                  unchecked=tuple(Unchecked(one, why.get(one, reason)) for one in asked))


@dataclass(frozen=True)
class _Run:
    """What one run of the command on one question came to.

    `text` is its stdout decoded, None where there is none to read, with
    `reason` saying why. `over_long` says that is because it answered with
    more than `MAX_STDOUT_BYTES`: the one way of having no text in which the
    tracker did answer, so a question about fewer paths may be.
    """

    text: str | None = None
    reason: str = ""
    over_long: bool = False


def _run(settings: Settings, question: str, target_root: Path | None,
         timeout: float) -> _Run:
    """Run the configured command on one question, held to `timeout` seconds,
    and read what it said, as `run_bounded` describes."""
    run = settings.answerer().run(
        question.encode("utf-8"),
        timeout,
        stdout_limit=MAX_STDOUT_BYTES + 1,
        stderr_limit=tracker.ERROR_READ_BYTES,
        cwd=str(target_root) if target_root is not None else None,
    )
    if run.launch_problem:
        return _Run(reason=run.launch_problem)
    if run.timed_out:
        return _Run(reason=(
            f"the command ran past its timeout of {timeout} seconds "
            f"and was killed: {settings.command}"
        ))
    raw = run.stdout

    if run.returncode != 0:
        said = tracker.said_in_read(run.stderr)
        return _Run(reason=(
            f"the command exited {run.returncode} and did not answer"
            + (f": {said}" if said else "")
        ))

    if len(raw) > MAX_STDOUT_BYTES:
        return _Run(over_long=True, reason=(
            f"the command answered with more than the {MAX_STDOUT_BYTES} bytes "
            "of stdout this query reads, so the document was not read whole "
            "and was not parsed: a document truncated mid-token is not a document"
        ))

    try:
        return _Run(raw.decode("utf-8"))
    except UnicodeDecodeError as error:
        return _Run(reason=(
            f"the command's stdout is not a single JSON document: it is not "
            f"readable as text: {error}"
        ))


def run_bounded(settings: Settings, question: str,
                target_root: Path | None = None):
    """Run the configured command on one question and read what it said.

    Returns `(text, reason)`: the command's stdout decoded, or None with the
    reason there is none. It **raises on nothing** — every way of failing to
    get an answer comes back as a reason — so a caller may be total by
    consuming the reason and a caller that refuses may print it.

    The brief fetch in `brief_fetch` calls it, and the dedupe question below
    is run by the same `_run`, so both are bounded the same way. The question
    goes to whatever the tracker seam chose: the named adapter's query job, in
    this process, or the configured command through `tracker.run_command`, the
    one place a tracker command is split, launched and bounded (a session of
    its own, a job on Windows, so the timeout's kill reaches everything it
    started). Either answers in a command's terms. What this holds is the
    reading of it: one byte past
    `MAX_STDOUT_BYTES` so an answer that reaches the bound can be told from one
    that exceeds it without the whole of it being read, and the end of stderr
    — its last `tracker.ERROR_READ_BYTES` bytes, read back by
    `tracker.said_in_read` — carried back in the reason a non-zero exit
    gives, so a long error reaches the reason by its last words, opening with
    the cut mark wherever that read came back full.

    What it does **not** hold is what an answer means: parsing it, holding it
    to a shape and deciding what an empty one says are the caller's, because
    the two questions answer in two shapes.
    """
    run = _run(settings, question, target_root, settings.timeout)
    return run.text, run.reason


def _text(value) -> str:
    """One text field as text every report, log and file can hold.

    A command that cut a text midway through a character some languages count
    as two, an emoji say, sends half of it, which JSON can spell and no UTF-8
    file can hold. It is read here as a question mark, so nothing that goes on
    to write the text can fail on it."""
    text = value if isinstance(value, str) else ""
    return text.encode("utf-8", "replace").decode("utf-8")


def _bounded_text(value, excluded: list[str]) -> str:
    """One text field, shortened to the per-field bound if it exceeds it."""
    text = _text(value)
    if len(text) <= MAX_TEXT_LENGTH:
        return text
    excluded.append(
        f"a text field of {len(text)} characters was shortened to the "
        f"{MAX_TEXT_LENGTH} character bound this query reads"
    )
    return text[:MAX_TEXT_LENGTH]


def _texts(values, excluded: list[str]) -> tuple[str, ...]:
    """A list of text fields, each held to the per-field bound."""
    return tuple(_bounded_text(one, excluded)
                 for one in (values if isinstance(values, list) else ()))


def _item(reported: dict, excluded: list[str]) -> Item:
    """One reported item, carrying what the command said and nothing else.

    Its summary is cut to its opening and no note says so, since the opening
    is all the contract says is read; the rest is held to the per-field
    bound."""
    return Item(
        key=_bounded_text(reported.get("key"), excluded),
        title=_bounded_text(reported.get("title"), excluded),
        summary=_text(reported.get("summary"))[:tracker.ITEM_SUMMARY_LENGTH],
        paths=_texts(reported.get("paths"), excluded),
        category=_bounded_text(reported.get("category", ""), excluded),
        filed_under=_texts(reported.get("filed_under"), excluded),
    )


@dataclass(frozen=True)
class _Reply:
    """What one question about some of the asked paths came to.

    `answered` says an answer was read, and `items` and `excluded` are what it
    carried. `uncovered` is each of those paths it did not cover in full, with
    why: every one of them where nothing was read. `past_a_bound` says the
    answer was longer, or held more items, than is read, so the same question
    about fewer paths may have an answer that is not.
    """

    answered: bool = False
    items: tuple[Item, ...] = ()
    excluded: tuple[str, ...] = ()
    uncovered: dict[str, str] = field(default_factory=dict)
    past_a_bound: bool = False
    reason: str = ""


def _read_reply(document: dict, part: tuple[str, ...], max_items: int) -> _Reply:
    """The reply a validated document describes, for the paths `part`.

    The command's own order is kept. An answer holding more items than the
    bound gives the items the bound allows and covers none of its paths in
    full, since which paths the rest are filed against is not read. A path the
    answer names that was not asked about is passed over.
    """
    excluded: list[str] = []
    reported = document["items"]
    items = tuple(_item(one, excluded) for one in reported[:max_items])
    if len(reported) > max_items:
        why = (f"{MAX_ITEMS_KEY} is {max_items} and the command answered with "
               f"{len(reported)} items, so {len(reported) - max_items} were not read")
        if not part:
            excluded.append(why)
        return _Reply(answered=True, items=items, excluded=tuple(excluded),
                      uncovered=dict.fromkeys(part, why), past_a_bound=True)
    named = {one["path"]: (_bounded_text(one["reason"], excluded).strip()
                           or "the command gave no reason")
             for one in document.get("unchecked", ())}
    return _Reply(answered=True, items=items, excluded=tuple(excluded),
                  uncovered={one: named[one] for one in part if one in named})


def _ask(settings: Settings, paths, part: tuple[str, ...], shape: dict,
         target_root: Path | None, timeout: float) -> _Reply:
    """Put one question to the command and read its answer.

    `paths` is what the question carries and `part` the same paths, each once.
    The question carries the paths, where the brief-fetch question carries a
    key: one JSON document on stdin either way.
    """
    def unanswered(reason: str, *, past_a_bound: bool = False) -> _Reply:
        return _Reply(uncovered=dict.fromkeys(part, reason), reason=reason,
                      past_a_bound=past_a_bound)

    question = json.dumps({"paths": list(paths)}, sort_keys=True)
    run = _run(settings, question, target_root, timeout)
    if run.text is None:
        return unanswered(run.reason, past_a_bound=run.over_long)
    try:
        document = json.loads(run.text)
    except (ValueError, RecursionError) as error:
        return unanswered(
            "the command's stdout is not a single JSON document, so nothing "
            f"was read from it: {error}. Diagnostics belong on stderr; stdout "
            "carries the document and nothing else"
        )
    problems = schema_validator.validate(document, shape)
    if problems:
        return unanswered(
            "the command's stdout does not satisfy the filed-items schema, so "
            "it is read as nothing known rather than best-effort parsed: "
            + "; ".join(problems)
        )
    return _read_reply(document, part, settings.max_items)


def _ask_in_parts(settings: Settings, paths: tuple[str, ...], shape: dict,
                  target_root: Path | None) -> tuple[list[_Reply], dict[str, str]]:
    """Ask about `paths`, in parts where one question does not settle them.

    Returns every reply in the order it came, and each path none of them
    covers in full, with why. Each question after the first is about fewer
    paths than the one it follows from: half of them where that one's answer
    passed a bound, and those it left uncovered where it covered some. So the
    asking ends whatever the answers are, and it ends at the query's own bound
    in time, the last question stopped at what is left of that.
    """
    allowed = settings.timeout * QUERY_TIMEOUTS
    out_of_time = (f"the query stopped asking after the {allowed} seconds it may take "
                   f"in all, {QUERY_TIMEOUTS} times {TIMEOUT_KEY}, before this path "
                   "was answered for")
    stops_at = time.monotonic() + allowed
    replies: list[_Reply] = []
    unchecked: dict[str, str] = {}
    # Why an answer left each path it named, kept for where asking again about
    # it is refused: the answer's own account of the path says more than the
    # failure of the question after it.
    left_by_an_answer: dict[str, str] = {}
    # The parts still to ask about, the next one first. The first is the whole
    # scope, asked about exactly as it was handed over.
    waiting = [tuple(dict.fromkeys(paths))]
    while waiting:
        part = waiting.pop(0)
        time_left = stops_at - time.monotonic()
        if time_left <= 0:
            unchecked.update(dict.fromkeys(part, out_of_time))
            continue
        timeout = min(settings.timeout, time_left)
        reply = _ask(settings, part if replies else paths, part, shape,
                     target_root, timeout)
        replies.append(reply)
        if reply.past_a_bound and len(part) > 1:
            middle = len(part) // 2
            waiting[:0] = [part[:middle], part[middle:]]
            continue
        left = tuple(one for one in part if one in reply.uncovered)
        if left and len(left) < len(part):
            left_by_an_answer.update(reply.uncovered)
            waiting.insert(0, left)
            continue
        why = dict(reply.uncovered)
        if not reply.answered and not reply.past_a_bound:
            why.update({one: left_by_an_answer[one] for one in left
                        if one in left_by_an_answer})
            # A question stopped at what was left of the query's time, rather
            # than at a timeout of its own, was stopped by the query.
            if timeout < settings.timeout and time.monotonic() >= stops_at:
                why = dict.fromkeys(left, out_of_time)
        unchecked.update(why)
    return replies, unchecked


def _joined(replies: list[_Reply]) -> tuple[Item, ...]:
    """The items of every reply, each item once, in first-reported order.

    One reply's items are its own, as it reported them. Across several, an
    item is the same item where its key is, and it carries every path and
    every key it is filed under that any reply gave it.
    """
    if len(replies) == 1:
        return replies[0].items
    found: dict[str, Item] = {}
    for reply in replies:
        for item in reply.items:
            held = found.get(item.key)
            found[item.key] = item if held is None else replace(
                held,
                summary=held.summary or item.summary,
                category=held.category or item.category,
                paths=tuple(dict.fromkeys(held.paths + item.paths)),
                filed_under=tuple(dict.fromkeys(held.filed_under + item.filed_under)),
            )
    return tuple(found.values())


def query(paths, config: dict, target_root: Path | None = None,
          harness_root: Path | None = None) -> Answer:
    """What is already filed against `paths`, or the reason that is not known.

    Total: this returns an `Answer` on every path and raises on none. A failed
    query costs dedupe and costs nothing else — it never blocks, never refuses
    and never fails a run — so every failure mode below comes back as an answer
    naming the paths it left unchecked and why, and a query none of whose
    questions was answered carries no items, `answered` false, and the reason.

    A question the command is asked is one JSON document on stdin carrying
    the paths: the whole scope in the first, and fewer of its paths in each
    one after it, where an answer could not be had whole, as this module's own
    account says. Its stdout must be a single JSON document satisfying the
    filed-items schema and nothing else: a command that prints a debug line, a
    progress message or a shell trace beside its document has printed something
    that is not one document, and this reads that as no answer rather than
    parsing what it can. Diagnostics belong on stderr, where a tail of them is
    carried back in the reason.
    """
    paths = tuple(paths)
    settings, problem = resolve_settings(config)
    if problem:
        return _nothing_known(
            f"the query was not run because the configuration was refused: {problem}",
            paths,
        )
    if settings is None:
        return _nothing_known(
            f"no tracker adapter and no {COMMAND_KEY} is configured, so nothing "
            "was asked and nothing "
            "is known about what is already filed",
            paths,
        )
    # The items shape is the harness's own, and one that cannot be loaded is
    # an answer of nothing known naming the file rather than a raise: this
    # function's contract is that it raises on nothing.
    shape, reason = schema_validator.load_schema_or_reason(ITEMS_SCHEMA, harness_root)
    if shape is None:
        return _nothing_known(reason, paths)

    asked = tuple(dict.fromkeys(paths))
    replies, unchecked = _ask_in_parts(settings, paths, shape, target_root)
    if not any(reply.answered for reply in replies):
        reasons = [*(reply.reason for reply in replies), *unchecked.values()]
        return _nothing_known("; ".join(dict.fromkeys(reasons)), asked, unchecked)
    excluded = [one for reply in replies for one in reply.excluded]
    return Answer(
        items=_joined([reply for reply in replies if reply.answered]),
        answered=True,
        excluded=tuple(excluded if len(replies) == 1 else dict.fromkeys(excluded)),
        asked=asked,
        unchecked=tuple(Unchecked(one, unchecked[one]) for one in asked
                        if one in unchecked),
    )


def by_every_key(items) -> dict[str, Item]:
    """Every key an answer's items can be recognised by, each with its item.

    An item is known by its own key and by every key it says it is filed
    under; where two items share one, the first reported holds it. The one
    account of what a brief's keys are compared with, for every caller that
    asks whether a brief is already filed.
    """
    known: dict[str, Item] = {}
    for item in items:
        for key in (item.key, *item.filed_under):
            known.setdefault(key, item)
    return known


def unchecked_said(answer: Answer) -> str:
    """What `answer` leaves unchecked and why, or "" where it is whole.

    The one wording, for every report that names it: each unchecked path with
    its reason, paths sharing a reason named together, or, where that is every
    path asked about, that none of them was checked and why. An answer that
    establishes nothing checked none.
    """
    if answer.whole:
        return ""
    if not answer.answered:
        return f"none of the paths asked about was checked: {answer.reason}"
    by_reason: dict[str, list[str]] = {}
    for one in answer.unchecked:
        by_reason.setdefault(one.reason, []).append(one.path)
    if len(answer.unchecked) == len(answer.asked):
        return ("none of the paths asked about was checked in full: "
                + "; ".join(by_reason))
    return "not checked in full: " + "; ".join(
        f"{', '.join(paths)} ({reason})" for reason, paths in by_reason.items())
