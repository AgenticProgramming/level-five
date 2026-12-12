"""One drain, three call sites, and two entry points whose types differ.

The outbox is drained opportunistically, at the points where a failure to
drain costs nothing: a sweep in the l5-run pre-flight, a sweep after the
completion commit, and — reading the queue as data rather than through this
module — the read-only report in l5-status. `l5-sync` stays the explicit entry
point; these are the paths that mean a developer rarely has to run it.

The drain lives here so the sites cannot drift, which is the shape story-080
used for the two capacity resumes. What that leaves is a single module holding
two entry points with **deliberately different types**, because they answer to
different callers:

    build_transport(config, target_root) -> (transport, problem)
        The refusable build. `l5-sync` is a terminal invocation the developer
        asked for, so a configuration it cannot obey is refused rather than
        worked around, and the problem it returns is what refuses it.

    sweep(target_root, config, harness_root, *, run_dir=None) -> Summary
        The total sweep. It returns a Summary on every path and there is no
        parameter, no return value and no exception by which it could tell a
        caller to stop.

**This sweep must not refuse.** Every other pre-flight in the coordinator
refuses, and that consistency is the point of them; this one is the exception
and the exception is the mechanism. A sweep at the top of a run is an attempt
to be helpful with a network that may be down. If it can refuse, the outbox
becomes exactly the blocker the whole design exists to prevent: a queue that
cannot be drained would stop the story that was going to drain it. A later
reader who restores consistency by giving `sweep` a way to say no — a raise, a
boolean, a problem string a call site could branch on — has removed the
guarantee the queue exists to make. The two functions are separate for that
reason and not for tidiness: the refusable one is the one `l5-sync` calls, and
nothing inside a run may reach it.

The configuration reads live here rather than in the queue module, which reads
no configured key at all, and they are written in the literal-resolvable idiom
the rest of the harness's reads are written in so the declared-keys scan can
see them.
"""
from __future__ import annotations

import sys
from pathlib import Path

import outbox
import run_display
import tracker

#: The command an entry is filed by running, for a tracker no adapter covers.
#: Named here for the reasons and reports that name it; whether the sync job
#: is carried out at all, and by what, is the tracker seam's answer
#: (`tracker.carrier`), which holds the literal read of the key the
#: declared-keys scan reads.
COMMAND_KEY = "sync_command"

#: How long filing one entry may take, by adapter or command, before it is stopped.
TIMEOUT_KEY = "sync_timeout_seconds"

#: How many pending entries one sweep may attempt to file.
LIMIT_KEY = "sweep_max_entries"

#: What a sweep attempts when the target declares no limit. A count rather
#: than a duration, and small deliberately: the worst case of one sweep is
#: this multiplied by sync_timeout_seconds, and an opportunistic sweep sits in
#: front of a run that a developer is waiting on.
DEFAULT_MAX_ENTRIES = 20


def _transport_module():
    """The transport module, imported where it is used rather than at module
    scope.

    Two reasons, the same pair the queue module's own deferred import of the
    coordinator carries. `counts` is wanted by l5-status, which builds no
    transport and spawns no subprocess for the outbox, and a module-scope
    import would pull the one module in the harness that does spawn one into
    that path. And a caller that never builds a
    transport pays nothing for the capability.
    """
    import command_transport

    return command_transport


def build_transport(config: dict, target_root: Path):
    """The transport this configuration describes, or the reason it is refused.

    Returns `(transport, problem)`. What files an entry is the tracker seam's
    answer: the adapter the `tracker` block names, run in this process, or
    the configured `sync_command`. Neither configured is not a problem: a
    target that files nothing is the ordinary case, and it gets no transport
    and no complaint. A sync_timeout_seconds that is not a positive number is a
    problem, judged before whether anything is configured, and it is refused
    here rather than obeyed — a timeout of zero or of a word is no timeout at
    all, which is the failure the bound exists to prevent. A tracker block the
    seam refuses is a problem too, in the seam's words.

    This is the **refusable** half of the module, and the only caller that may
    reach it is a terminal invocation a developer asked for. `sweep` below
    consumes the problem rather than passing it on, because a sweep that could
    refuse would be the blocker the queue exists to prevent.
    """
    command_transport = _transport_module()
    declared = config.get(TIMEOUT_KEY)
    if declared is None:
        timeout = command_transport.DEFAULT_TIMEOUT_SECONDS
    else:
        try:
            timeout = float(declared)
        except (TypeError, ValueError):
            timeout = None
        if timeout is None or timeout <= 0:
            return None, (
                f"{TIMEOUT_KEY}: {declared!r} is not a positive number of "
                "seconds, and a sync command must be bounded in time"
            )
    carrier, problem = tracker.carrier(config, tracker.SYNC)
    if problem:
        return None, problem
    if carrier is None:
        return None, ""
    return command_transport.CommandTransport(
        command=carrier.describe(), timeout=timeout, cwd=target_root,
        carrier=carrier,
    ), ""


def sweep_limit(config: dict):
    """How many entries one sweep may attempt, or the reason it is refused.

    Returns `(limit, problem)`, in `build_transport`'s shape and for its
    reason: an explicit drain refuses a bound it cannot obey, and an
    opportunistic one notes it and files nothing. A bound that is not a
    positive integer cannot bound anything, and falling back to the default
    would obey a number the target did not declare.
    """
    declared = config.get(LIMIT_KEY)
    if declared is None:
        return DEFAULT_MAX_ENTRIES, ""
    try:
        limit = int(str(declared))
    except (TypeError, ValueError):
        limit = None
    if limit is None or limit <= 0:
        return None, (
            f"{LIMIT_KEY}: {declared!r} is not a positive integer, and a "
            "sweep must be bounded in how many entries it attempts"
        )
    return limit, ""


#: How many transport timeouts an in-flight entry may be held for before a
#: sync reads it as held by nobody. One filing is killed at the timeout, so
#: a claim older than twice it belongs to a sweep that was killed outright.
RECLAIM_TIMEOUTS = 2


def reclaim_bound(transport) -> float:
    """The reclaim bound the queue is handed: twice the transport's timeout.

    Derived here rather than read from configuration, because the queue
    module reads no configured key and the transport already carries the
    timeout it was built with. A transport carrying no usable timeout — a
    fake, or none at all — is bounded by twice the transport module's own
    default, so an explicit drain with no sync_command configured still
    returns a stranded entry to the queue.
    """
    timeout = getattr(transport, "timeout", None)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) \
            or timeout <= 0:
        timeout = _transport_module().DEFAULT_TIMEOUT_SECONDS
    return RECLAIM_TIMEOUTS * float(timeout)


def drain(queue: Path, transport, harness_root: Path | None = None,
          *, limit: int | None = None,
          reclaim_after: float | None = None,
          key: str | None = None) -> outbox.Summary:
    """The one call into the queue's drain that this repository makes.

    Both entry points go through here — `sweep` below with whatever the total
    resolution produced, and `l5-sync` with whatever survived its refusals —
    so the drain itself is written once and the two halves cannot drift into
    passing the queue different things. It decides nothing: what a transport
    and a limit are is settled above it, by the caller whose refusal rules
    apply. The one thing it derives is the reclaim bound, from the transport
    it was handed, so the explicit drain and both coordinator sweeps agree on
    how long a claim may stand before it is held by nobody.

    `key` asks the drain about one entry alone and is passed through
    unchanged: the queue reads that entry and no other, which is how a story's
    own brief is offered to the tracker at the moment it is filed.
    """
    if reclaim_after is None:
        reclaim_after = reclaim_bound(transport)
    return outbox.sync(queue, transport, harness_root=harness_root,
                       limit=limit, reclaim_after=reclaim_after, key=key)


def counts(summary: outbox.Summary) -> str:
    """What the queue holds, in the words both a sweep and the status use.

    The composition of the counts alone, shared by `render` below and by the
    l5-status queue line, so the two cannot come to report one queue in two
    shapes. It says nothing about filing or a transport: a status report reads
    the queue and files nothing, so a clause about what was filed belongs to a
    sweep's line and not to this one.
    """
    return (
        f"outbox: landed {summary.landed}, pending {summary.pending}, "
        f"failed {summary.failed}, poisoned {summary.poisoned}"
    )


#: The most of one pending entry's reason a report shows, in characters: the
#: reason is cut to its last words by the tracker's shortening, the cut
#: marked, so a sweep's one line stays readable however much a tracker said.
REASON_DISPLAY_LENGTH = 300

#: What a pending entry says where it has never been offered to the tracker.
NOT_YET_OFFERED = "not yet offered to the tracker"

#: What a pending entry says where it was offered and recorded no reason.
NO_REASON_RECORDED = "attempted, and no reason was recorded"


def _one_line(text: str) -> str:
    """`text` with every run of whitespace, line breaks among it, one space."""
    return " ".join(str(text).split())


def item_already_made(reference: str) -> str:
    """The words naming the item an earlier attempt already made."""
    return f"{outbox.ITEM_ALREADY_MADE} {_one_line(reference)}"


def waiting_reason(record: outbox.Waiting) -> str:
    """What one pending entry says about why it waits, as one line.

    The one composition every report of a pending entry uses — `l5-sync`,
    the l5-status queue section and a sweep's lines — so they cannot come to
    say it differently: why the sweep left it, where the entry's own record
    does not say; otherwise its recorded reason; otherwise that it has not
    yet been offered to the tracker, or that it was and recorded no reason.
    The reason is one line, cut to `REASON_DISPLAY_LENGTH` through
    `tracker.tail`, and the item an earlier attempt already made follows it.
    """
    if record.sweep_said:
        reason = record.sweep_said
    elif record.last_error:
        reason = record.last_error
    elif not record.attempts:
        reason = NOT_YET_OFFERED
    else:
        reason = NO_REASON_RECORDED
    said = tracker.tail(_one_line(reason), REASON_DISPLAY_LENGTH)
    if record.reference:
        said += f"; {item_already_made(record.reference)}"
    return said


def why_waiting(summary: outbox.Summary, key: str) -> str:
    """What the pending entry at `key` says about why it waits, or ""."""
    record = summary.waiting_for(key)
    return waiting_reason(record) if record is not None else ""


def offered_and_waiting(summary: outbox.Summary) -> list[str]:
    """One phrase for each entry this sweep offered and left pending.

    Only those: an entry the sweep did not offer is counted in the counts
    and, where it says why, in a note, and one whose transport failed to
    answer at all is reported by the note counting that failure. So a
    sweep's line grows at most by its own attempt limit.
    """
    return [f"pending {record.key}: {waiting_reason(record)}"
            for record in summary.waiting if record.offered]


def render(summary: outbox.Summary) -> str:
    """What a sweep did, in one line.

    One rendering shared by the two coordinator sweeps, so they say the same
    thing about the same queue rather than each composing their own sentence.
    The counts are composed by `counts` above, which the l5-status queue line
    reads too; what this adds is what a sweep did — whether a transport was
    used, the notes the drain left, and why each entry it offered and left
    pending waits (`offered_and_waiting`). `l5-sync` keeps its own multi-line
    report: a terminal invocation the developer asked for says more than an
    aside inside a run.
    """
    line = counts(summary)
    if not summary.transport:
        # "was used" rather than "is configured": a sweep inside a run that
        # built no transport reports through here exactly as one whose command
        # is unset does, because neither filed anything.
        line += "; no transport was used, so nothing was filed"
    for note in summary.notes:
        line += f"; {note}"
    for waits in offered_and_waiting(summary):
        line += f"; {waits}"
    return line


# This sweep must not refuse, and restoring consistency with the refusing
# pre-flights around it would defeat the mechanism. It is the total half of the
# module: a Summary on every path, no exception out of any of them, and no
# value a call site could read as "stop". A sweep is an attempt to be helpful
# with a network that may be down; a sweep that could say no would make an
# undrainable queue the thing that blocks the run that was going to drain it.
def sweep(target_root: Path, config: dict, harness_root: Path | None = None,
          *, run_dir: Path | None = None,
          key: str | None = None, notes_to=None) -> outbox.Summary:
    """Drain the queue opportunistically, and tell no caller to stop.

    Every way this can go wrong comes back as a note on the returned summary:
    a timeout that is not a positive number, a limit that is not a positive
    integer, a transport that is absent, one that raises on every entry, one
    that answers with nonsense, and a queue directory that cannot be listed.
    Where the build reports a problem the queue is swept with **no transport**,
    so the entries are still read and reported and nothing is filed, and the
    problem is carried into the summary's notes rather than raised.

    When `run_dir` names a run directory the sweep says it has started, where
    the drain will attempt to file anything — counted once the transport and
    the limit are resolved — and reports what it did afterwards —
    both into that run's events.log through the coordinator's shared append.
    The sweep given no run directory does neither. Nothing about the count, the
    announcement or the result is read by either coordinator call site: no
    branch, no early return, no status.

    `key` narrows the sweep to the one entry filed under it, leaving every
    other entry unread and unattempted; it is how filing a story's own brief
    sends that brief at once. A one-key sweep announces nothing, because the
    announcement counts what a whole sweep would attempt.

    `notes_to`, a stream, is where a sweep that reports into no run
    directory says its notes, one line each, followed by one line for each
    entry it offered and left pending saying why it waits: the completion
    sweep's go to the terminal beside the ready-to-merge line, so a
    configuration that moved under the run, or an entry left waiting and
    why, is read by the developer finishing the story. Saying them is
    guarded like everything else here, and nothing about them reaches the
    caller as a decision.
    """
    try:
        queue = outbox.queue_dir(target_root)
        transport, problem = build_transport(config, target_root)
        limit, limit_problem = sweep_limit(config)
        if problem or limit_problem:
            # A configuration this sweep cannot obey files nothing rather than
            # refusing anything. The queue is still read and still reported, so
            # a developer sees the queue and the reason in one place.
            transport = None
            limit = None
        # Counted after the transport and the limit are resolved, because what
        # the drain attempts depends on both, and before the drain, because
        # after it the queue is whatever the drain left. Announced only where
        # there is something to file and somewhere to say it: a run over a
        # queue with nothing to attempt writes no line at all, and the
        # completion sweep, which is given no run directory, announces nothing
        # whatever the queue holds — its silence is an existing decision with
        # reasons of its own and this does not reopen it.
        if run_dir is not None and key is None:
            _announce(run_dir, queue, transport, limit, harness_root)
        summary = drain(
            queue,
            transport,
            harness_root=harness_root,
            limit=limit,
            key=key,
        )
        # A run holds the configuration it loaded before anything happened, so
        # a story whose own work moves the sync command or the tracker block
        # spends the rest of its run filing the way the tree no longer says.
        # Nothing here routes on that: an unlaunchable command is deferred by
        # the transport rather than failed, so the entries stay pending and a
        # later run files them the new way. What the note adds is why they are
        # still pending. It asks the seam about `config`, the configuration
        # this sweep's transport was built from, so the key it compares is the
        # one the seam reads rather than a second spelling of it.
        drift = tuple(
            f"{moved.describe()}, so an entry was offered the way this tree "
            "no longer says to file it and a later run will file it the new way"
            for moved in tracker.moved(config, target_root, tracker.SYNC)
        )
        notes = tuple(
            note for note in (problem, limit_problem) if note
        ) + drift + summary.notes
        summary = replace_notes(summary, notes)
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        # Nothing above this is expected to raise — the queue module is total
        # and the two resolvers are pure — but "expected" is not the standard
        # this function is held to. A Summary on every path means every path,
        # including one nobody has thought of.
        summary = outbox.Summary(
            transport=False,
            notes=(f"the sweep could not run: {error}",),
        )
    if run_dir is not None:
        _report(run_dir, summary)
    if notes_to is not None:
        try:
            for note in [*summary.notes, *offered_and_waiting(summary)]:
                run_display.problem(f"outbox: {note}", file=notes_to)
        except Exception:  # noqa: BLE001 - saying may not become the failure
            pass
    return summary


def replace_notes(summary: outbox.Summary, notes) -> outbox.Summary:
    """The same summary carrying a different set of notes.

    A small helper rather than a mutation, because `Summary` is frozen: the
    build's problems belong on the summary a call site reads, and they are
    known before the drain rather than during it. Everything else, the record
    of why each pending entry waits among it, is carried across unchanged.
    """
    return outbox.Summary(
        landed=summary.landed,
        pending=summary.pending,
        failed=summary.failed,
        poisoned=summary.poisoned,
        landed_keys=summary.landed_keys,
        pending_keys=summary.pending_keys,
        failed_keys=summary.failed_keys,
        poisoned_files=summary.poisoned_files,
        transport=summary.transport,
        notes=tuple(notes),
        waiting=summary.waiting,
    )


def worth_saying(summary: outbox.Summary) -> bool:
    """Whether this sweep found anything a reader of the log needs told.

    A sweep of a queue that holds nothing and met no problem did nothing, and
    saying so on every run of every target — almost all of which file nothing
    — would put a line in every run's events.log that is only ever the same
    line. That is the rule the end-of-run history note already follows, where
    a run appends a note about records past history_retention_days only when
    its startup read counted something past the bound and nothing otherwise,
    and the suite census, where a target configuring no census command
    announces nothing.
    """
    return bool(
        summary.landed or summary.pending or summary.failed
        or summary.poisoned or summary.notes
    )


def attempts_to_file(queue: Path, transport, limit: int | None,
                     harness_root: Path | None = None) -> int:
    """How many entries a drain of `queue` will attempt to file.

    The pending entries in the queue and the claims the drain will reclaim
    from a killed sweep — those `outbox.claim_past_bound` says are past the
    bound `reclaim_bound` derives from `transport`, the rule the drain's own
    reclaim decides by — counted once each and at most `limit`. Entries the
    drain will not attempt are not counted: failed and landed ones, an entry
    that cannot be read, which reaches no transport, and every entry where
    there is no transport, since then the drain files nothing. Reads only;
    an unlistable queue or in-flight directory raises for the caller.
    """
    if transport is None:
        return 0
    keys: set[str] = set()
    for path in outbox.entry_files(queue):
        entry, _ = outbox.read_entry(path, harness_root)
        if entry is not None and entry.get("state") == outbox.PENDING:
            keys.add(entry["key"])
    reclaim_after = reclaim_bound(transport)
    in_flight = outbox.in_flight_beside(queue)
    if in_flight.is_dir():
        for path in outbox.entry_files(in_flight):
            try:
                if not outbox.claim_past_bound(path, reclaim_after):
                    continue
            except OSError:
                continue
            entry, _ = outbox.read_entry(path, harness_root)
            if entry is not None:
                keys.add(entry["key"])
    count = len(keys)
    return count if limit is None else min(count, limit)


def _announce(run_dir: Path, queue: Path, transport, limit: int | None,
              harness_root: Path | None = None) -> None:
    """Say the sweep has started, where there is anything to file.

    The sweep sits at the top of a run above the first stage line and runs the
    tracker's sync job (adapter or configured command) once per entry it
    attempts to file under a
    per-entry timeout, so a run with a full queue opened in silence at exactly
    the moment a developer is watching for it to start. Announced through the
    coordinator's own announcer, so the convention has one home and this
    module spells no event kind of its own.

    Called once the transport and the limit are resolved, with the count
    `attempts_to_file` gives — what the drain then attempts, not what the
    queue holds — so the line promises no filing the sweep will not make.
    Where there is no transport the drain runs no sync job and attempts
    nothing, so nothing is announced and no command is promised.

    Both the count and the announcement are guarded, and neither is read by
    either call site: a queue that cannot be listed is still swept and still
    reported afterwards, and a run with nothing to attempt writes nothing at
    all, on the rule `worth_saying` beside it already follows.
    """
    try:
        attempts = attempts_to_file(queue, transport, limit, harness_root)
    except Exception:  # noqa: BLE001 - counting may not become the failure
        return
    if not attempts:
        return
    try:
        from story_coordinator import outbox_sweep_started

        outbox_sweep_started(Path(run_dir), attempts)
    except Exception:  # noqa: BLE001 - announcing may not become the failure
        pass


def _report(run_dir: Path, summary: outbox.Summary) -> None:
    """Say what the sweep did in the run's own events.log.

    Through the coordinator's shared append, so the line lands in the one-line
    format the log already carries rather than through a second writer of it,
    and imported inside the body because the coordinator imports this module.
    Guarded for the reason everything else here is guarded: a sweep that could
    not report is still a sweep that must not stop a run.

    The run's terminal shows no note, so where the sweep met a problem — a
    note it left, or an entry that failed or was poisoned — the same line is
    said whole there too, through the run's problem line on standard output,
    where the note's echo said it before the run's short account replaced the
    echo. A sweep that met none says nothing on the terminal.
    """
    if not worth_saying(summary):
        return
    line = render(summary)
    try:
        from story_coordinator import append_event

        append_event(Path(run_dir), line, kind="note")
    except Exception:  # noqa: BLE001 - reporting may not become the failure
        pass
    if summary.notes or summary.failed or summary.poisoned:
        run_display.problem(line, file=sys.stdout)
