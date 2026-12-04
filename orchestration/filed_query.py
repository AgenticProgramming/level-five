"""Asking the tracker what is already filed against a path set.

This is the read side of the harness's external filing, and it is the filing
side's shape run backwards. The tracker is asked one scoped question, the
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
transfers what is about that code, which stays small however large the tracker
is, and it pushes the searching to the only thing that knows how the tracker
searches. So there is no listing operation here and no call site may ask for
everything: the cost of that grows with the tracker rather than with the code
being asked about. The question stays scoped however an answerer finds the
answer: GitLab's issue search reads every term as AND and has no OR, so the
GitLab adapter's query job (`gitlab_tracker`) answers it by reading the open
briefs and the rejected ones and reporting only those carrying a marker for
an asked path — a cost that grows with the briefs filed rather than with the
scope — and what crosses this boundary is still only what is about that code.

**Nothing known and nothing filed are different answers, and a caller must be
able to tell them apart.** An empty item list is what both look like, so the
answer says whether it was answered at all — a caller reading only the items
would report silence as agreement, and file a duplicate while believing dedupe
had run. `Answer.answered` is that flag, and a later caller that cannot get one
should say dedupe did not run rather than proceed as though the tracker were
empty.

The query is **total**: every failure mode returns an answer carrying no items
and a reason saying which, and none of them raises. An absent command, one that
cannot be launched, one that exits non-zero, one that runs past its timeout, one
whose stdout is not a single JSON document, one whose stdout does not satisfy
the filed-items schema, and one that answered with more than the harness will
read all resolve to nothing known. A failed query costs dedupe and costs nothing
else. Only `resolve_settings` refuses, and only to a terminal caller that asked
for a refusal; `query` consumes its problem into the answer.

**No silent bound.** Every limit here names what it excluded, in the answer it
returns: the item cap says how many it dropped, the per-field bound says how
many fields it shortened, and the stdout bound says the document was never read
whole. A bound whose effect is not stated reads as a tracker with nothing in it.

**How the answering command scales with the scope is that command's business,
not a bound the harness raises.** One question carries the whole scope and is
held to one timeout, and both of those stay where they are however large a scope
gets. The reason is what an answer means here: `Answer.answered` is a statement
about the *whole* question, so a scope trimmed to fit a bound would be a partial
answer reported as a complete one, which is exactly the false agreement the flag
above exists against — and raising the bound only moves the size at which the
same failure returns. So a command whose work is proportional to the scope is
killed partway through and answers nothing, which the harness reports as dedupe
not having run; the repair belongs in the command, and the GitHub adapter's
query job (`github_tracker`) is one written that batches. What that
batched query's cost is bounded by is its page size rather than the scope:
measured on 2026-09-17 against a 198-issue tracker, one batched search of 20
path markers answered 106 items in 2.9 seconds at a page limit of 200, and the
same batch at a page limit of 50 filled its page and was re-asked one path at a
time at 0.6 to 0.9 seconds a path — which is where a 30-second bound goes on a
60-file scope. So the page limit is what decides whether a scope answers, and
it is the answerer's setting and not this module's. Nothing about the timeout,
the scope or what an answer means changes here.

**What is filed against one path set is not small on a tracker that has held
every brief of a long-running repository.** The item cap below defaults to a
count that was right when a tracker held a few briefs; on the tracker measured
above one path alone had 75 items filed against it, and a full scope answers
with well past the default. The default is a fallback for a target that has
declared nothing, not a statement about any target's tracker: a target whose
answers run past it declares `filed_query_max_items` at a size the whole answer
fits under, because an item the harness drops past the cap is an item the
inspector never dedupes against, and the drop is named in the record and never
shown to the inspector.

**Whether a closed item suppresses a refiling is the answering command's
policy.** The harness must not encode it, must not infer it, and must not add a
field that would let it start; see `schemas/filed-items.schema.json`, where a
reader meets the rule, the GitHub adapter's query job, which reports open
items and items closed as not planned, and the GitLab adapter's, which reports
open items and closed items carrying its rejection label.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import process_tree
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

#: How many items one answer may carry when the target declares no bound. A
#: count rather than a duration, and a fallback rather than a statement about
#: any tracker: what is filed against one path set is not small on a tracker
#: that has held every brief of a long-running repository — measured on
#: 2026-09-17, one path of this repository alone had 75 items filed against it,
#: and a full scope answers with well past this. A target whose answers run
#: past it declares `filed_query_max_items` at a size the whole answer fits
#: under, because every item dropped past the cap is one the inspector never
#: dedupes against.
DEFAULT_MAX_ITEMS = 50

#: The most stdout this will read from a command. A document larger than this
#: is not read whole and is not parsed at all, because a document truncated
#: mid-token is not a document — so an over-long answer is nothing known with
#: the bound named, rather than a partial answer that looks complete.
MAX_STDOUT_BYTES = 1 << 20

#: The longest any one text field of an item may be. Longer text is shortened
#: to the bound and the shortening is named in the answer, because the fields
#: go on to be read by a person and an unbounded one is an unbounded read of
#: somebody else's stdout.
MAX_TEXT_LENGTH = 4096

#: How much of a command's stderr is carried back in the reason it did not
#: answer. A tail rather than the whole, and the tail rather than the head
#: because a command's last words are the ones that say why it stopped.
ERROR_TAIL_LENGTH = 2048


@dataclass(frozen=True)
class Item:
    """One item the command reported, and nothing the harness invented.

    Every field is what the command said, bounded in length: no status is
    parsed, no policy is inferred, and no field is synthesized for a command
    that did not report one. One field is read rather than only recorded.
    `category` is the kind the item was filed under, where the command could
    say; a caller compares it with the list of kinds it files under, to try a
    kind that list does not account for as a possible old name for a filing.
    Empty where the command reported none, which is what every item reported
    before the field existed carries.
    """

    key: str
    title: str
    summary: str = ""
    paths: tuple[str, ...] = ()
    category: str = ""


@dataclass(frozen=True)
class Answer:
    """What one query established, including that it established nothing.

    `answered` is the whole of the difference between nothing filed and
    nothing known: it is true only when a command ran and answered in the
    shape this module accepts. `items` is empty in both cases, so a caller
    reading it alone cannot tell them apart and must read the flag.

    `reason` says why nothing was known, and is empty on an answer that was
    given. `excluded` names what a bound left out of an answer that was
    given, so no limit here is silent.
    """

    items: tuple[Item, ...] = ()
    answered: bool = False
    reason: str = ""
    excluded: tuple[str, ...] = ()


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


def _tail(text: str) -> str:
    """The last of a command's stderr, bounded, with the bound made visible."""
    text = (text or "").strip()
    if len(text) <= ERROR_TAIL_LENGTH:
        return text
    return "…" + text[-ERROR_TAIL_LENGTH:]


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


def _nothing_known(reason: str) -> Answer:
    """The one construction site for an answer that establishes nothing.

    Every way of knowing nothing funnels through here, so they cannot disagree
    about what such an answer looks like: no items, `answered` false, and a
    reason saying which way it was.
    """
    return Answer(items=(), answered=False, reason=reason, excluded=())


def run_bounded(settings: Settings, question: str,
                target_root: Path | None = None):
    """Run the configured command on one question and read what it said.

    Returns `(text, reason)`: the command's stdout decoded, or None with the
    reason there is none. It **raises on nothing** — every way of failing to
    get an answer comes back as a reason — so a caller may be total by
    consuming the reason and a caller that refuses may print it.

    Called by the dedupe question below and by the brief fetch in
    `brief_fetch`, so both are bounded the same way. The question goes to
    whatever the tracker seam chose: the named adapter's query job, in this
    process, or the configured command through `tracker.run_command`, the one
    place a tracker command is split, launched and bounded (a session of its
    own, a job on Windows, so the timeout's kill reaches everything it
    started). Either answers in a command's terms. What this holds is the
    reading of it: one byte past
    `MAX_STDOUT_BYTES` so an answer that reaches the bound can be told from one
    that exceeds it without the whole of it being read, and a tail of stderr
    carried back in the reason a non-zero exit gives.

    What it does **not** hold is what an answer means: parsing it, holding it
    to a shape and deciding what an empty one says are the caller's, because
    the two questions answer in two shapes.
    """
    run = settings.answerer().run(
        question.encode("utf-8"),
        settings.timeout,
        stdout_limit=MAX_STDOUT_BYTES + 1,
        stderr_limit=ERROR_TAIL_LENGTH * 2,
        cwd=str(target_root) if target_root is not None else None,
    )
    if run.launch_problem:
        return None, run.launch_problem
    if run.timed_out:
        return None, (
            f"the command ran past its timeout of {settings.timeout} seconds "
            f"and was killed: {settings.command}"
        )
    raw = run.stdout
    stderr = run.stderr.decode("utf-8", "replace")

    if run.returncode != 0:
        said = _tail(stderr)
        return None, (
            f"the command exited {run.returncode} and did not answer"
            + (f": {said}" if said else "")
        )

    if len(raw) > MAX_STDOUT_BYTES:
        return None, (
            f"the command answered with more than the {MAX_STDOUT_BYTES} bytes "
            "of stdout this query reads, so the document was not read whole "
            "and was not parsed: a document truncated mid-token is not a document"
        )

    try:
        return raw.decode("utf-8"), ""
    except UnicodeDecodeError as error:
        return None, (
            f"the command's stdout is not a single JSON document: it is not "
            f"readable as text: {error}"
        )


def _bounded_text(value, excluded: list[str]) -> str:
    """One text field, shortened to the per-field bound if it exceeds it."""
    text = value if isinstance(value, str) else ""
    if len(text) <= MAX_TEXT_LENGTH:
        return text
    excluded.append(
        f"a text field of {len(text)} characters was shortened to the "
        f"{MAX_TEXT_LENGTH} character bound this query reads"
    )
    return text[:MAX_TEXT_LENGTH]


def _item(reported: dict, excluded: list[str]) -> Item:
    """One reported item, carrying what the command said and nothing else."""
    paths = reported.get("paths")
    return Item(
        key=_bounded_text(reported.get("key"), excluded),
        title=_bounded_text(reported.get("title"), excluded),
        summary=_bounded_text(reported.get("summary", ""), excluded),
        paths=tuple(
            _bounded_text(path, excluded)
            for path in (paths if isinstance(paths, list) else ())
        ),
        category=_bounded_text(reported.get("category", ""), excluded),
    )


def _read_answer(document: dict, max_items: int) -> Answer:
    """The answer a validated document describes, bounded and named.

    The command's own order is kept: an answer past the item cap loses its
    tail rather than being reordered, and what it lost is named.
    """
    excluded: list[str] = []
    reported = document["items"]
    if len(reported) > max_items:
        excluded.append(
            f"{MAX_ITEMS_KEY} is {max_items} and the command answered with "
            f"{len(reported)} items, so {len(reported) - max_items} were dropped"
        )
        reported = reported[:max_items]
    items = tuple(_item(one, excluded) for one in reported)
    return Answer(items=items, answered=True, reason="", excluded=tuple(excluded))


def query(paths, config: dict, target_root: Path | None = None,
          harness_root: Path | None = None) -> Answer:
    """What is already filed against `paths`, or the reason that is not known.

    Total: this returns an `Answer` on every path and raises on none. A failed
    query costs dedupe and costs nothing else — it never blocks, never refuses
    and never fails a run — so every failure mode below comes back as an answer
    carrying no items, `answered` false, and a reason naming which one it was.

    The question the command is asked is one JSON document on stdin carrying
    the paths. Its stdout must be a single JSON document satisfying the
    filed-items schema and nothing else: a command that prints a debug line, a
    progress message or a shell trace beside its document has printed something
    that is not one document, and this reads that as nothing known rather than
    parsing what it can. Diagnostics belong on stderr, where a tail of them is
    carried back in the reason.
    """
    settings, problem = resolve_settings(config)
    if problem:
        return _nothing_known(
            f"the query was not run because the configuration was refused: {problem}"
        )
    if settings is None:
        return _nothing_known(
            f"no tracker adapter and no {COMMAND_KEY} is configured, so nothing "
            "was asked and nothing "
            "is known about what is already filed"
        )

    # The question carries the paths, where the brief-fetch question carries a
    # key. One JSON document on stdin either way, and the shared run below is
    # what makes both obey one bound, one timeout and one kill.
    question = json.dumps({"paths": list(paths)}, sort_keys=True)
    text, problem = run_bounded(settings, question, target_root)
    if text is None:
        return _nothing_known(problem)

    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        return _nothing_known(
            "the command's stdout is not a single JSON document, so nothing "
            f"was read from it: {error}. Diagnostics belong on stderr; stdout "
            "carries the document and nothing else"
        )

    # The items shape is the harness's own, and one that cannot be loaded is
    # an answer of nothing known naming the file rather than a raise: this
    # function's contract is that it raises on nothing.
    shape, reason = schema_validator.load_schema_or_reason(ITEMS_SCHEMA, harness_root)
    if shape is None:
        return _nothing_known(reason)
    problems = schema_validator.validate(document, shape)
    if problems:
        return _nothing_known(
            "the command's stdout does not satisfy the filed-items schema, so "
            "it is read as nothing known rather than best-effort parsed: "
            + "; ".join(problems)
        )

    return _read_answer(document, settings.max_items)
