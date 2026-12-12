"""A durable local queue for work the harness wants to file externally, and the
permanent record of what has already been filed.

**Two directories, because they are two kinds of object.** The queue holds what
still has to be filed and drains to nothing in normal operation; the receipt
index holds what was filed and never leaves, because it is what makes local
dedupe work with no network. A landed entry is already a different kind of
object — `_land` drops the payload and what remains is a key, an identity, a
reference and two timestamps — so what the split moved is where a landed entry
lives and nothing about what one means. Both readers of the queue paid for the
mixture before it: a sweep opened and schema-validated every landed entry it
could never file, and the Inspector's index read the whole directory the same
way, at a cost growing with everything ever filed rather than with what is
waiting to be filed.

One guarantee holds the whole module up: **a failure to file never blocks a
story, never delays a commit and never refuses a run**. Durability is
unconditional and the network is opportunistic. `enqueue` is total over the
payload and the identity it is handed — an item it cannot render is refused
rather than coerced, and the run is kept; `sync` drains the queue through an
injected transport and returns a summary whatever happens; neither raises into
its caller, for any transport behaviour — one that fails, one that raises, one
that returns nonsense, and one that is absent. Every other guarantee here rests
on that one.

A refused item is not a silent one. Every drop produces a message, on stderr
always and in the run's events.log when `enqueue` is given a run directory, so
a later reader sees that something went wrong rather than inferring it from an
absence. Nothing is coerced on the way: a `default=str` would let an entry say
something the producer did not say, and a transport would deliver it later as
though the producer had said it. Refusing loses the item, which is the failure
mode this module already documents and accepts for a queue that cannot be
written to.

The failure that decides the design is the **ambiguous write**: the request
arrived, the item was created, and the response never came back. The existence
of a local file cannot distinguish that from a clean failure, so a naive sweep
re-files it and leaves a human reconciling duplicates — worse than losing one.
Every entry therefore carries a client-generated idempotency key derived from a
caller-declared *identity* rather than from the payload, and an entry that has
been attempted is looked up by that key before it is filed again. The provider
is authoritative for what was filed; local state is only evidence of what was
attempted.

The lookup covers an entry that has been offered before, and nothing about it
covers two sweeps reaching one entry on its *first* offer — both read attempts
of zero, both skip the ask, and both file. The queue belongs to the repository
rather than to a worktree and every run sweeps it twice, so under parallel
execution one run's pre-flight sweep runs beside another run's completion sweep
as a matter of course. So a sweep **claims** an entry before the transport is
called: one atomic rename of the entry file out of the queue into the in-flight
directory beneath it, so of two sweeps reaching one entry exactly one holds it
and the other finds the file gone and moves on. The queue listing lists files
only, so a claimed entry stops being offered the moment it is claimed. The
entry's state stays pending; the location is the claim, and no state is added.
Only a sweep's own listing leaves a claimed entry out: every reader asking what
this harness already holds — `local_index`, `local_state` and the status
listing — reads the in-flight directory beside the queue's own files, so an
entry a sweep holds is counted as the pending entry it is rather than looking,
for the length of a filing, as if it had never been written down.
After the transport answers the outcome is written and the in-flight copy
removed, write first and unlink second, and a filing that exits without
settling the entry returns it to the queue with its attempt counted. What no
handler covers is a sweep killed outright, so every sync begins by reclaiming
from the in-flight directory: an entry claimed longer ago than the bound handed
in is held by nobody and goes back to the queue with its attempt counted. A
claim that cannot be made for any reason other than the file being gone files
the entry unclaimed, as before, and notes it — every path fails toward filing.

The transport is injected, the way the agent runner and the sleep already are,
so every state the queue can be in is proven against a fake and nothing here
reaches a network. What a transport must provide is two operations:

    file(entry) -> Filing      files an entry and answers with a reference,
                               a terminal error, or a transient error
    look_up(key) -> str        answers with the reference the provider holds
                               for that key, or "" for a key it does not know

The three answers a filing can give map onto the three states an entry can be
in: a reference lands it, a terminal error fails it, a transient error leaves
it pending with the attempt counted and the error recorded. A transport that
*raises* is treated as a transient failure and the exception does not escape.
An answer that leaves the entry pending may also name the item the attempt
already made, which is recorded as the pending entry's reference and kept
until the entry lands with the reference its landing names; it decides
nothing about the entry's state.

Sweeps do now run inside a story run, and they reach this module through one
seam: `orchestration/outbox_sweep.py` is the only caller of `sync`, and the
coordinator sweeps through it in the l5-run pre-flight and again after the
completion commit. `l5-sync` stays the explicit drain. Two of those sweeps
running beside each other over one queue is the ordinary case rather than an
edge, which is what the claim above is for. That those sweeps are safe to
place inside a run rests entirely on the guarantee above — `sync` never raises
into its caller and has no way to tell one to stop — which is why the seam is
a module with a total entry point rather than a call site each. The reclaim
bound arrives through `sync`'s parameters from that seam: this module reads
no configuration key at all.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import atomic_write
import local_time
import run_display
import schema_validator

#: Where the queue lives beneath a target repository. A constant rather than a
#: configured key: a key would have to be declared in the harness
#: configuration schema and proven to govern, and nothing about this queue is
#: a target's choice to make. It is gitignored rather than merely untracked,
#: because the clean-tree pre-flight reads `git status --porcelain`, which
#: reports untracked files — a pending entry that was only untracked would
#: refuse the next run, and the mechanism whose whole purpose is never to
#: block would be the thing blocking.
#:
#: The pair is one per *repository* rather than one per working tree, and
#: `queue_dir` is where that is arranged: both directories resolve beneath the
#: repository's primary working tree, so a run in a worktree, an explicit drain
#: from the developer's checkout, an assist session anywhere in the repository
#: and the read-only status listing all name one queue and one index. A
#: worktree's own queue would be read by nothing that outlives the worktree —
#: the in-run sweep reads the run's tree, the next run is a run of another
#: story in another tree, and l5-sync resolves from wherever it was invoked —
#: so an entry filed by a run whose transport was unreachable would sit in a
#: directory nothing later opens, and local dedupe would restart from empty in
#: every new tree. A directory git cannot answer for keeps its queue beneath
#: itself, which is what it answered before this derivation existed.
QUEUE_DIR = (".harness", "outbox")

#: Where the receipt index lives beneath a target repository: the permanent
#: record of what this harness has already filed, which is what makes local
#: dedupe work with no network. A constant rather than a configured key for the
#: reason QUEUE_DIR already records — nothing about where this lives is a
#: target's choice, and the harness configuration gains no key for it.
#:
#: Gitignored, like the queue, and the cost is real and accepted: receipts do
#: not survive a fresh clone, so a clone loses local dedupe until it files
#: again. Sweeps run inside runs — the l5-run pre-flight and again after the
#: completion commit — so a versioned index would write a new file into a
#: tracked directory mid-run and the next run's clean-tree pre-flight would
#: refuse it, which is exactly the blocking the queue is gitignored to avoid.
#:
#: One per repository, beside the queue and for the queue's reason: a receipt
#: is what makes local dedupe answer without a network, and an index that
#: restarted from empty in every new working tree would let one brief be filed
#: once per tree. What a run in a worktree therefore writes is a gitignored
#: file into the developer's checkout — stated rather than hidden, and it is
#: what makes the index outlive the tree that filed into it. Nothing tracked is
#: written, so no clean-tree pre-flight sees it.
RECEIPTS_DIR = (".harness", "receipts")

#: The name of the directory beneath the queue that holds the entries a sweep
#: is filing right now. Beneath the queue rather than beside it so that the
#: three directories cannot disagree about which repository they belong to —
#: it is derived from the queue a sweep was handed and from nothing else — and
#: because `entry_files` lists files only, so an entry moved beneath the queue
#: stops being offered the moment it is moved. The move is the claim: a single
#: `os.rename`, which of two sweeps exactly one wins. The entry's state does
#: not change with the move, and its change time, which the rename itself
#: sets, is when the claim was made. Gitignored with the queue it sits under.
IN_FLIGHT_DIR = "in-flight"

#: What a reclaimed or unsettled entry says happened to it. The same words on
#: both paths, because both mean the same thing: a sweep held the entry and
#: did not settle it, so the next offer asks the provider first.
UNSETTLED_ERROR = "claimed by a sweep and not settled"

#: What a pending entry another sweep holds says about why it waits, in a
#: report of the sweep that found it held.
CLAIMED_ELSEWHERE = "being filed by another sweep"

#: What opens the words naming the item an earlier attempt already made, on
#: an entry that has not landed: the entry's `reference` follows it. Worded
#: once, for every report of such an entry.
ITEM_ALREADY_MADE = "an earlier attempt already made"

#: The shape an entry is written in and read back against. One file, so what
#: the outbox writes and what it decides is poisoned cannot drift. A receipt is
#: the landed entry, under the same `<key>.json` name and validated by this
#: same schema: what moved in story-107 is where a landed entry lives and
#: nothing about what one means.
ENTRY_SCHEMA = "outbox-entry"

#: The three states, and what each one means. `pending` is written but not
#: filed. `landed` is confirmed by the provider, records the reference, and
#: drops the payload it no longer needs. `failed` is terminal and is not
#: retried unattended.
PENDING = "pending"
LANDED = "landed"
FAILED = "failed"

#: What the already-filed-by-this-harness outcome says, worded once, for both
#: routes that state it: an inspection's drop and a brief filed by hand. It
#: says what the local record establishes — this harness filed the item and a
#: provider named what it holds — and names no directory, because which one
#: answered is an implementation detail and has moved before: a landed entry
#: lives in the receipt index, and one written before the split still sits in
#: the queue until a sweep relocates it.
ALREADY_FILED_LOCALLY_WORDING = (
    "this harness's own record holds it landed, so this harness filed it and "
    "a provider named what it holds"
)

# Not a state an entry is ever written in: what `local_state` answers where an
# entry file is there and the harness's own entry shape could not be loaded,
# so whether it is landed, pending or failed could not be judged.
UNJUDGED = "unjudged"

# The optional entry field carrying the keys of the other identities the item
# may already be filed under. Absent on an entry with none.
ALIASES = "aliases"

#: Where an entry records what it waits on: one record per `blocked_by` entry
#: its brief named, a key as written (`{"key": ...}`) or a slug with the held
#: entry it resolved to when the brief was filed (`{"slug": ..., "entry": ...}`).
#: Outside the payload, so it survives the landing that drops the payload, and
#: a later filing can tell whether a brief already waits on another.
WAITS_ON = "waits_on"

#: The suffix a half-written entry wears while it is being written. It is not
#: the suffix the queue is read by, so a process killed mid-write leaves
#: nothing a sync will read, rather than half an entry it would call poisoned.
PARTIAL_SUFFIX = ".partial"

#: What the queue is read by.
ENTRY_SUFFIX = ".json"

#: The form an entry's timestamps are written in: another name for the one
#: `local_time.FORMAT` declares, which events.log, execution-history.json and
#: the mandate block are written in too, so a timestamp on an entry and a
#: timestamp in a log are one form.
TIMESTAMP_FORMAT = local_time.FORMAT

#: What a drop says. Composed in one place so the reasons a drop can have
#: cannot disagree about what a drop looks like.
DROP_MESSAGE = "outbox: dropped an item for identity {identity}: {reason}"

#: What an identity renders as when even repr will not answer for it.
UNRENDERABLE_IDENTITY = "<an identity that cannot be rendered>"


def _repository_root(target_root: Path) -> Path:
    """The repository's primary working tree for `target_root`.

    The one derivation of where the pair lives, so the queue and the index
    cannot come to disagree about which tree they belong to. The import is
    inside the body in the idiom `_report_drop` already uses: a caller that
    never asks for a queue pays nothing for the capability, and no import at
    module scope can close a cycle with a module that reaches this one.

    `primary_root` reports rather than raises, answering with the path it was
    given wherever git cannot say, so a target that is not a repository keeps
    its queue beneath itself — which is what a tmpdir target has always had.
    """
    from worktrees import primary_root

    return primary_root(Path(target_root))


def queue_dir(target_root: Path) -> Path:
    """The queue directory of `target_root`'s repository: what is still to file.

    Beneath the repository's primary working tree rather than beneath the tree
    it was asked from, so a run working in a worktree files into the queue an
    explicit drain and every later run will actually read. See QUEUE_DIR above
    for what that costs and why a per-tree queue could not work.
    """
    return _repository_root(target_root).joinpath(*QUEUE_DIR)


def receipts_dir(target_root: Path) -> Path:
    """The receipt index of `target_root`'s repository: what was filed.

    Resolved through the same derivation the queue is, so the pair is one pair
    for the repository and `receipts_beside` keeps agreeing with this function:
    both roots are now the same root.
    """
    return _repository_root(target_root).joinpath(*RECEIPTS_DIR)


def receipts_beside(queue: Path) -> Path:
    """The receipt index that belongs to a queue directory.

    `sync` is handed a queue rather than a target root, so the index it moves a
    landed entry into is derived from the queue it was given. That is a
    derivation rather than a guess: QUEUE_DIR and RECEIPTS_DIR differ only in
    their last component, so the index for a queue is its sibling, and a caller
    that built the queue through `queue_dir` gets exactly the path
    `receipts_dir` would have given it.
    """
    return queue.parent / RECEIPTS_DIR[-1]


def in_flight_beside(queue: Path) -> Path:
    """The in-flight directory that belongs to a queue directory.

    Beneath the queue, derived from it in the shape `receipts_beside` takes,
    so a sweep handed a queue names the same in-flight directory whichever
    tree it stands in — the derivation is the queue's, and the queue is the
    repository's.
    """
    return queue / IN_FLIGHT_DIR


# --------------------------------------------------------------------------
# The transport contract, expressed as the answers a filing can give
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Filing:
    """One answer to an attempt to file an entry.

    Three answers and three states, decided by presence rather than by a
    fourth field naming which of them this is: a `reference` lands the entry,
    an `error` marked `terminal` fails it, and an `error` that is not marked
    terminal leaves it pending for a later sync. An answer carrying neither —
    a transport that returned nonsense — is read as a transient failure, which
    is the reading that loses nothing and duplicates nothing. `item_reference`
    decides none of the three: it rides on an answer that does not land.
    """

    reference: str = ""
    error: str = ""
    terminal: bool = False
    #: What the provider said about a dependency it recorded only weakly, on
    #: an entry that landed. It changes nothing about the landing; the sweep's
    #: report names it, so a reader learns the dependency is not what it seems.
    warning: str = ""
    #: The item an attempt that did not land already made, where the transport
    #: named one: recorded as the entry's `reference` while it stays pending,
    #: and kept by every later write until the entry lands with the reference
    #: its landing names.
    item_reference: str = ""


def filed(reference: str, warning: str = "") -> Filing:
    """The provider took it and named it. The entry lands."""
    return Filing(reference=reference, warning=warning)


def refused(error: str) -> Filing:
    """The provider refused it on its own terms. The entry fails, terminally."""
    return Filing(error=error, terminal=True)


def deferred(error: str, item_reference: str = "") -> Filing:
    """The attempt did not settle. The entry stays pending for a later sync,
    carrying the item the attempt already made where one is named."""
    return Filing(error=error, item_reference=item_reference)


# --------------------------------------------------------------------------
# The key
# --------------------------------------------------------------------------


def identity_key(identity) -> str:
    """The idempotency key for an identity: a digest of the identity alone.

    A sha256 over the canonical JSON of the mapping — sorted keys, no
    incidental whitespace — in the shape `story_digest` already uses. Two
    calls carrying the same identity therefore produce the same key however
    their payloads differ, which is the whole point of the identity being
    separate from the payload: an entry already filed is not filed again
    because its payload gained a field.
    """
    canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _now(now: float | None = None) -> str:
    return local_time.written(now)


# --------------------------------------------------------------------------
# Writing an entry
# --------------------------------------------------------------------------


def entry_path(queue: Path, key: str) -> Path:
    """Where the entry for a key lives. One key, one file, one name."""
    return queue / f"{key}{ENTRY_SUFFIX}"


def write_entry(queue: Path, entry: dict) -> Path:
    """Write one entry so that a process killed mid-write loses nothing.

    Through `atomic_write.write_json`, the harness's one implementation of a
    write through a temporary file in the same directory replaced into place,
    so what is on disk is either the previous entry or the new one and never a
    half of either. The queue hands it the entry's key as the temporary's
    prefix, its own suffix — one the queue is not read by, so even the window
    before the replace holds nothing a sync would meet — and its sorted key
    order, so an entry is written byte for byte as it was before that write
    was shared. A failure removes the temporary and is raised as it was met.
    """
    queue.mkdir(parents=True, exist_ok=True)
    return atomic_write.write_json(
        entry_path(queue, entry["key"]), entry,
        prefix=entry["key"], suffix=PARTIAL_SUFFIX, sort_keys=True,
    )


def relocate_entry(queue: Path, receipts: Path, entry: dict) -> None:
    """Move an entry out of the queue and into the receipt index.

    One helper rather than two call sites, so landing an entry and migrating
    one a sweep still finds in the queue cannot drift about what the move is.

    **Write first and unlink second**, through the atomic `write_entry` already
    here. A process killed between the two leaves the key in both places, which
    every reader sees as one landed key — the index answers for landed, and the
    copy the queue still holds is relocated again by the next sweep that meets
    it. The window is stated here rather than defended against.
    """
    write_entry(receipts, entry)
    entry_path(queue, entry["key"]).unlink(missing_ok=True)


@dataclass(frozen=True)
class Claim:
    """What one attempt to claim an entry established.

    `held` is a claim this sweep won: the file is in the in-flight directory
    and no other sweep will be offered it. `gone` is a claim lost to another
    sweep — the source was not there to rename, because someone else claimed
    or landed it between this sweep's listing and its rename — and the entry
    is skipped. Neither, with a `problem`, is a claim that could not be made
    for a reason having nothing to do with another sweep, and the caller files
    the entry unclaimed, as every sweep did before claims existed.
    """

    held: bool = False
    gone: bool = False
    problem: str = ""


def claim_entry(queue: Path, key: str) -> Claim:
    """Move one entry from the queue into the in-flight directory, atomically.

    One `os.rename` and nothing else stands between the entry being offered
    and the entry being held: of two sweeps reaching one key exactly one
    rename succeeds, and the other meets a source that is no longer there. The
    directory is created first so that a missing source is the only way to
    meet a FileNotFoundError, and that error is read as the claim being lost
    rather than as anything being wrong. Any other OSError — the directory
    cannot be created, the rename is refused — is a claim that could not be
    made, reported so the caller can file unclaimed and say so.

    The rename sets the file's change time, so the claim carries its own
    timestamp with no second write between the two.

    A sweep that has settled everything it held removes the empty in-flight
    directory behind it, so a FileNotFoundError can also be the directory
    going away between this sweep's mkdir and its rename. The two are told
    apart by the source: a source still in the queue is a claim that met a
    vanished directory and is made again, and a source that is gone is a
    claim lost. The second try is the last, so two sweeps cannot chase each
    other's mkdir and rmdir forever.
    """
    in_flight = in_flight_beside(queue)
    source, destination = entry_path(queue, key), entry_path(in_flight, key)
    for last_try in (False, True):
        try:
            in_flight.mkdir(parents=True, exist_ok=True)
            os.rename(source, destination)
        except FileNotFoundError as error:
            if not source.exists():
                return Claim(gone=True)
            if last_try:
                return Claim(problem=f"the claim could not be made: {error}")
            continue
        except OSError as error:
            return Claim(problem=f"the claim could not be made: {error}")
        return Claim(held=True)
    return Claim(problem="the claim could not be made")  # unreachable


def release_in_flight(queue: Path) -> None:
    """Remove the in-flight directory when a sync has left it empty.

    A directory that holds nothing is nothing to reclaim, and every reader of
    the queue that was written before the directory existed lists the queue's
    names and opens each as an entry. An in-flight directory holding a claim
    another sweep is filing, or one the reclaim left alone, stays exactly as
    it is — the rmdir is refused on a directory that is not empty, and that
    refusal is the whole of the guard.
    """
    try:
        in_flight_beside(queue).rmdir()
    except OSError:
        pass


def rendered_identity(identity) -> str:
    """An identity rendered for a drop message, by means that cannot fail.

    Through `repr` rather than through json, because the identity in a drop
    message is by definition one json could not render, and a message that
    raised while explaining a drop would be the failure this reporting exists
    to remove. An object whose own `repr` raises is not rendered either, and
    then it is named as unrenderable rather than allowed to escape.
    """
    try:
        return repr(identity)
    except Exception:  # noqa: BLE001 - a total rendering has no other answer
        return UNRENDERABLE_IDENTITY


def _report_drop(message: str, run_dir: Path | None) -> None:
    """Say that an item was dropped, on every sink that can be reached.

    stderr always, through the run's problem line, which prints it whole in
    its own words and draws it in the problem colour on a run's terminal; and
    the run's events.log too when a run directory is given — through the
    coordinator's shared append, so a drop reaches the log in the one-line
    format the log already carries rather than through a second writer of it.
    That import is inside the function body for two reasons: the producer
    story will have a module the coordinator reaches importing this one, and
    an import at module scope would close that cycle; and a call that never
    drops anything then pays nothing for the capability. The run's terminal
    does not show that log line a second time.

    Every sink is guarded on its own, so a sink that fails degrades to the
    next one and a failure to report is never a failure to enqueue. Where no
    sink can be reached the drop is unreported — the same case as a queue
    directory that cannot be written to, stated here rather than hidden.
    """
    try:
        run_display.problem(message, file=sys.stderr)
    except Exception:  # noqa: BLE001 - reporting may not become the failure
        pass
    if run_dir is None:
        return
    try:
        from story_coordinator import append_event

        append_event(Path(run_dir), message)
    except Exception:  # noqa: BLE001 - reporting may not become the failure
        pass


def enqueue(queue: Path, payload: dict, identity: dict, now: float | None = None,
            *, run_dir: Path | None = None, aliases=(), waits_on=()) -> str:
    """Write one pending entry, total over the payload and the identity given.

    Whatever it is handed, it returns: an item that cannot be rendered as an
    entry is refused and the run is kept. Nothing is written, nothing is
    raised, and the empty string comes back to say that nothing landed. The
    key — the digest of the identity — is returned only once the entry is on
    disk, so calling this twice with one identity writes one entry twice
    rather than two entries, the second write replacing the first at the same
    name, which is what an idempotency key is for. Nothing is filed here and
    no transport is consulted: durability is what this call buys, and the
    network is somebody else's opportunity.

    What a drop costs is stated rather than hidden: the item is lost. A
    payload or an identity json cannot render, a recursive structure, and a
    queue that cannot be written to are all that same loss, and none of them
    is coerced into something writable — an entry that says something the
    producer did not say is delivered later as though the producer had said
    it. Losing one item is the lesser failure; the alternative is a producer
    inside a run raising, which is the queue becoming the thing that stops a
    story, the one outcome every part of this module exists to prevent.

    A refused item is not a silent one. Every drop is reported on stderr, and
    in the run's events.log as well when `run_dir` names one.

    `aliases` are the keys of the other identities the item may already be
    filed under — each one a key `identity_key` derived, handed in by the
    caller — and are recorded on the entry under "aliases" so a filing command
    can search them after its own key finds nothing, and a retried filing
    searches the same ones. The entry's own key, and any key given twice, is
    left out; an entry with none carries no such field and is written exactly
    as an entry was before the field existed.

    `waits_on` is what the brief's `blocked_by` resolved to when it was
    checked, recorded under "waits_on" (see `WAITS_ON`); the drain hands this
    entry over only once each one has landed. An entry waiting on nothing
    carries no such field.
    """
    try:
        key = identity_key(identity)
        stamped = _now(now)
        entry = {
            "key": key,
            "identity": identity,
            "state": PENDING,
            "payload": payload,
            "attempts": 0,
            "created_at": stamped,
            "updated_at": stamped,
        }
        others = list(dict.fromkeys(
            alias for alias in aliases
            if isinstance(alias, str) and alias and alias != key
        ))
        if others:
            entry[ALIASES] = others
        if waits_on:
            entry[WAITS_ON] = [dict(one) for one in waits_on]
        write_entry(queue, entry)
    except (OSError, TypeError, ValueError) as error:
        # One drop site rather than three, so the queue that cannot be
        # written to, the value json cannot render and the recursive
        # structure cannot disagree about what a drop looks like. TypeError
        # is what json raises for a value it cannot render and ValueError is
        # what it raises for a structure that refers to itself; the key
        # derivation is inside the guard because identity_key raises the
        # first of those before write_entry is ever reached.
        _report_drop(
            DROP_MESSAGE.format(identity=rendered_identity(identity), reason=error),
            run_dir,
        )
        return ""
    return key


# --------------------------------------------------------------------------
# Reading the queue back
# --------------------------------------------------------------------------


def entry_files(queue: Path) -> list[Path]:
    """Every file the queue is read by, in a stable order.

    A directory that does not exist holds no entries rather than being an
    error: a target that has never enqueued anything has an empty queue, and
    saying so is not a failure to report.
    """
    if not queue.is_dir():
        return []
    return sorted(
        path for path in queue.iterdir()
        if path.is_file() and path.name.endswith(ENTRY_SUFFIX)
    )


def entry_shape_problem(harness_root: Path | None = None) -> str:
    """Why the entry shape cannot be loaded, naming its file, or "".

    The shape is the harness's own, so one that cannot be loaded says nothing
    about any entry: an entry read against it is neither valid nor poisoned,
    it is an entry that could not be judged.
    """
    _, reason = schema_validator.load_schema_or_reason(ENTRY_SCHEMA, harness_root)
    return reason


def read_entry(path: Path, harness_root: Path | None = None):
    """One entry, or the reason it is poisoned or could not be judged.

    Returns `(entry, problems)`. A file that is not valid JSON, that is not an
    object, or that does not satisfy the entry schema is poisoned: `entry` is
    None and `problems` says which. Poisoned is a decidable condition rather
    than a judgement precisely because the schema decides it, and the schema
    is the same file `enqueue` writes to.

    An entry shape that cannot be loaded raises nothing here: `entry` is None
    and `problems` is one reason naming the shape's file and saying that
    nothing was checked against it — never that the file is malformed, since
    nothing about it was judged. `entry_shape_problem` tells that case apart
    for a caller that must.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        return None, [f"could not be read: {error}"]
    try:
        entry = json.loads(text)
    except json.JSONDecodeError as error:
        return None, [f"is not valid JSON: {error}"]
    if not isinstance(entry, dict):
        return None, ["is not a JSON object"]
    schema, shape_problem = schema_validator.load_schema_or_reason(
        ENTRY_SCHEMA, harness_root)
    if schema is None:
        return None, [shape_problem]
    problems = schema_validator.validate(entry, schema)
    if problems:
        return None, problems
    return entry, []


# --------------------------------------------------------------------------
# What this harness has already filed
# --------------------------------------------------------------------------
#
# One derivation, two readers. After the split the question has three answers
# coming from three places — landed from the index and from the queue, pending
# and failed from the queue and from the in-flight directory beneath it — and
# that rule is written once here rather than reached for separately by an
# Inspector and a filing path, which would then have two chances to disagree
# about it. The queue is read for landed entries because a pre-split landed
# entry sits there until a sweep relocates it, and a reader that missed it
# would let the Inspector overwrite a receipt. The in-flight directory is read
# because an entry a sweep is filing sits there for the length of the filing,
# still pending, and a reader that missed it would queue a second copy of it.


@dataclass(frozen=True)
class LocalIndex:
    """What this harness has already filed, read once for a whole inspection.

    This is the free tier of the dedupe: no network, no configuration, no
    subprocess and nothing that can fail slowly — the same read `l5-status`
    already makes, through `entry_files` and `read_entry`, after asking
    `entry_shape_problem` whether a directory's entries can be judged at all.
    It is consulted on every inspection rather than only when the filed query
    fails, because both answer the same question and both are asked.

    **It is a subset of what the filed query answers**, and a reader must not
    mistake it for a complete one. It knows only what this machine filed:
    another machine's filings and anything filed by hand are invisible to it,
    so an inspection whose query could not answer still reports that dedupe did
    not run even where this was read successfully. Since the index is
    gitignored it does not survive a fresh clone either, so a clone knows
    nothing here until it files again.

    `landed` is every key held landed in any of the three places: the receipt
    index, where a landed entry now lives; the queue, where a landed entry the
    sweep has not yet relocated still sits and counts as landed; and the
    in-flight directory, read for every state on the queue's terms, though a
    sweep claims only pending entries, so in practice it adds none. `queued`
    and `failed` come from the queue and from the in-flight directory beneath
    it: an entry a sweep holds is a pending entry wherever it is held, so it is
    in `queued` exactly as it was before the sweep claimed it.

    `read` false is a directory that could not be listed — the receipt index,
    the queue or the in-flight directory — with `reason` saying which one and
    why; that costs this tier and costs nothing else. `unreadable` counts the
    files in any of them that could not be read as entries — each contributes
    no key and stops nothing. The default is an index that was read and held
    nothing, which suppresses nothing and claims no failure.

    `failed` is evidence and never a suppression source. Nothing that decides
    whether a finding is filed reads it: it is here so a report can say a brief
    was filed over a terminal failure, which is the only durable sign that
    filing this identity keeps failing — `enqueue` writes a whole entry at the
    same key, so the attempt count and the last error are erased on every
    cycle. Suppressing on it is the rule story-095 refused; see `local_index`.
    """

    read: bool = True
    landed: frozenset = frozenset()
    queued: frozenset = frozenset()
    failed: frozenset = frozenset()
    unreadable: int = 0
    reason: str = ""


def _keys_in(directory: Path, label: str, states: set,
             harness_root: Path | None):
    """The keys one directory holds, grouped by the states asked for.

    Returns `(by_state, unreadable, problem)`, where `by_state` maps each state
    asked for to the keys held in it — one listing however many states a caller
    wants, so a directory read for two of them is read once and a poisoned file
    in it is counted once. A directory that cannot be listed is nothing known
    rather than an error, the one-directional bias every other total path here
    takes, and the problem names which directory it was. A directory that does
    not exist needs no special case: `entry_files` already answers it with no
    entries rather than an error.
    """
    by_state: dict = {state: set() for state in states}
    # A directory whose entries cannot be judged, because the harness's own
    # entry shape could not be loaded, is reported as not read, naming the
    # shape's file, which costs this tier and nothing else. A poisoned file
    # contributes no key and stops nothing: the entries beside it in the same
    # directory are indexed exactly as they would have been, and the count is
    # reported.
    entries, unreadable, problem = _entries_in(directory, label, harness_root)
    if problem:
        return by_state, 0, problem
    for entry in entries:
        if entry["state"] in by_state:
            by_state[entry["state"]].add(entry["key"])
    return by_state, unreadable, ""


def _entries_in(directory: Path, label: str, harness_root: Path | None):
    """The entries one directory holds, read as `local_index` reads them.

    Returns `(entries, unreadable, problem)`: every file that reads as an
    entry, how many did not, and why the directory could not be read at all.
    `_keys_in` groups these by state for the index; `held_entries` hands
    them whole to a reader that needs more of each than its key.
    """
    try:
        files = entry_files(directory)
    except OSError as error:
        return [], 0, f"the {label} at {directory} could not be listed: {error}"
    if files:
        shape_problem = entry_shape_problem(harness_root)
        if shape_problem:
            return ([], 0,
                    f"the {label} at {directory} was not read: {shape_problem}")
    entries, unreadable = [], 0
    for path in files:
        entry, _ = read_entry(path, harness_root)
        if entry is None:
            unreadable += 1
            continue
        entries.append(entry)
    return entries, unreadable, ""


def held_entries(target_root: Path,
                 harness_root: Path | None = None) -> tuple[list, str]:
    """Every entry this harness holds, wherever it is held, or why not.

    The receipt index, the queue and the in-flight directory beneath it, read
    by the one reading `local_index` makes of them, so a brief named by slug
    is looked for in exactly the places a filing's dedupe looks. Returns
    `(entries, problem)`; any place that cannot be read makes the whole
    answer nothing known, with the problem naming it.
    """
    queued_at = queue_dir(target_root)
    entries, problems = [], []
    for directory, label in ((receipts_dir(target_root), "receipt index"),
                             (queued_at, "queue"),
                             (in_flight_beside(queued_at), "in-flight directory")):
        found, _, problem = _entries_in(directory, label, harness_root)
        if problem:
            problems.append(problem)
        entries.extend(found)
    if problems:
        return [], "; ".join(problems)
    return entries, ""


def local_index(target_root: Path,
                harness_root: Path | None = None) -> LocalIndex:
    """The keys this harness holds, by the state their entries are in.

    The receipt index is where a landed entry now lives, and the queue is read
    for pending and failed entries and for the landed entries a sweep has not
    yet relocated — an entry written by a harness older than the split, which
    is landed wherever it sits. `local_state` already answered LANDED for such
    an entry; a reader here that missed it would tell the Inspector the key is
    unfiled, and the Inspector enqueues directly at `<key>.json`, overwriting
    the landed entry, reference and all, with a pending one the next sweep
    files a second time. So the two readers read every state in both places.

    The in-flight directory beneath the queue is read on the queue's terms, for
    the same states, because an entry a sweep is filing sits there for the
    length of the filing and is still the pending entry it was: missed, it
    would read as never written down, and a check would queue a second copy of
    it while the first is being sent. A file there that cannot be read as an
    entry contributes no key and is counted with the queue's, and a directory
    that cannot be listed makes the index not read with the reason naming it,
    as the queue's own would. What a sweep lists and offers is unchanged: the
    sweep lists the queue's files alone, so it is still never offered an entry
    another sweep holds.

    A failed entry suppresses nothing, deliberately, and that rule is unchanged
    by its keys being reported. It is terminal: no later sync will file it, so
    it is a finding that reached nobody, and suppressing on it would lose that
    finding permanently with no signal. Leaving it out of the suppression means
    the finding is enqueued again and replaces the failed entry at the same key
    with a pending one — the finding getting another chance rather than a
    duplicate, since the key is derived from the identity alone. `failed` is
    that third set, held as evidence so a report can say so; nothing that
    decides whether a finding is filed reads it.

    The queue is listed once for the pending, failed and landed keys, and the
    in-flight directory once for the same, so a file in either that cannot be
    read as an entry contributes no key to any of them and is counted once.

    Read once for a whole inspection rather than once per scope, because
    none of the three is scoped: they record what this harness filed, and every
    scope asks them the same question.
    """
    queued_at = queue_dir(target_root)
    receipts, landed_unreadable, landed_problem = _keys_in(
        receipts_dir(target_root), "receipt index", {LANDED}, harness_root)
    queue, queued_unreadable, queued_problem = _keys_in(
        queued_at, "queue", {PENDING, FAILED, LANDED}, harness_root)
    held, held_unreadable, held_problem = _keys_in(
        in_flight_beside(queued_at), "in-flight directory",
        {PENDING, FAILED, LANDED}, harness_root)

    problems = [problem
                for problem in (landed_problem, queued_problem, held_problem)
                if problem]
    if problems:
        return LocalIndex(read=False, reason="; ".join(problems))

    return LocalIndex(
        read=True,
        landed=frozenset(receipts[LANDED] | queue[LANDED] | held[LANDED]),
        # A claimed entry is pending, so it is queued wherever a sweep holds it.
        queued=frozenset(queue[PENDING] | held[PENDING]),
        failed=frozenset(queue[FAILED] | held[FAILED]),
        unreadable=landed_unreadable + queued_unreadable + held_unreadable,
    )


def local_state(target_root: Path, key: str,
                harness_root: Path | None = None) -> str:
    """The state this harness holds one key in, or "" where it holds none.

    The same rule `local_index` applies, asked about a single key: the index
    first, where a landed entry now is, the queue second, and the in-flight
    directory beneath it third, where an entry a sweep is filing sits for the
    length of the filing and is still pending. A key names its own file in
    each, so this is three reads rather than an index of everything — the
    question a single filing asks is about a single key.

    A file that is not there is a key that location does not hold, and one that
    cannot be read as an entry is that same answer rather than an error — a
    poisoned entry stops nothing here, exactly as it stops nothing when the
    Inspector indexes the three places, and the brief is filed and replaces it.

    Where an entry file is there and the harness's own entry shape cannot be
    loaded, the entry could not be judged: the answer is `UNJUDGED` rather
    than "", because "" would let a caller file over an entry that may really
    be pending. That holds of an entry a sweep holds as of one in the queue.
    `entry_shape_problem` names the file for a caller reporting it.
    """
    entry, unjudged = _held_entry(target_root, key, harness_root)
    if unjudged:
        return UNJUDGED
    return entry.get("state", "") if entry is not None else ""


def _held_entry(target_root: Path, key: str,
                harness_root: Path | None = None):
    """The entry this harness holds for one key, and whether it could be judged.

    Returns `(entry, unjudged)`. The one lookup of the three places a key is
    held — the receipt index first, the queue second and the in-flight
    directory beneath it third — which `local_state` and `landed_reference`
    both read, so the state a filing is decided by and the reference a landed
    entry is read for cannot come to be looked for in different places. A file
    that is not there, or that cannot be read as an entry, is a place that does
    not hold the key; an entry file that is there while the harness's own entry
    shape cannot be loaded answers `unjudged` true and no entry.
    """
    queue = queue_dir(target_root)
    for directory in (receipts_dir(target_root), queue,
                      in_flight_beside(queue)):
        path = entry_path(directory, key)
        if not path.is_file():
            continue
        if entry_shape_problem(harness_root):
            return None, True
        entry, _ = read_entry(path, harness_root)
        if entry is None:
            continue
        return entry, False
    return None, False


def landed_reference(target_root: Path, key: str,
                     harness_root: Path | None = None) -> tuple[str, str]:
    """The reference a landed entry recorded for one key, or why there is none.

    Returns `(reference, problem)`, read from wherever `local_state` would find
    the key, through the lookup the two share. The reference is passed on
    exactly as the transport recorded it: nothing here reads its content or
    decides anything from its form. An entry that is held but not landed, one
    that landed and carries no reference, a key nothing holds and an entry that
    could not be judged each come back with an empty reference and a sentence
    saying which it was. A reference is answered only for a landed entry: one
    a pending or failed entry carries names the item an earlier attempt
    already made, and the sentence for that entry names it rather than
    answering it. Raises on nothing.
    """
    try:
        entry, unjudged = _held_entry(target_root, key, harness_root)
    except OSError as error:
        return "", f"the entry for key {key} could not be read: {error}"
    if unjudged:
        return "", entry_shape_problem(harness_root)
    if entry is None:
        return "", f"this harness holds no entry for key {key}"
    state = entry.get("state", "")
    if state != LANDED:
        error = entry.get("last_error")
        said = f": {error}" if isinstance(error, str) and error else ""
        made = entry.get("reference")
        made = (f"; {ITEM_ALREADY_MADE} {made}"
                if isinstance(made, str) and made else "")
        return "", (f"the entry for key {key} is {state or 'in no state'}, "
                    f"not {LANDED}{said}{made}")
    reference = entry.get("reference")
    if not isinstance(reference, str) or not reference:
        return "", f"the landed entry for key {key} recorded no reference"
    return reference, ""


# --------------------------------------------------------------------------
# What a sync did
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Poisoned:
    """A file in the queue that is not an entry, and what is wrong with it.

    It is named and counted and nothing else: never repaired, never rewritten,
    never deleted. The harness cannot know what a human meant by it.
    """

    path: str
    problems: tuple[str, ...]


@dataclass(frozen=True)
class Waiting:
    """Why one pending entry waits, as the entry's own record says it.

    `attempts`, `last_error` and `reference` are the entry's own: how often
    it was offered, what the last attempt reported, and the item an earlier
    attempt already made, "" where none was named. `offered` is whether the
    sweep that read it offered it to the tracker and the tracker's answer
    left it pending — false for an entry the sweep did not offer, and for one
    whose transport failed to answer at all, which a note already counts once
    for every entry it met. `sweep_said` is why the sweep left the entry
    pending where the entry's record does not say it: another sweep held it,
    or this sweep met an error on it that a note also names.
    """

    key: str
    attempts: int = 0
    last_error: str = ""
    reference: str = ""
    offered: bool = False
    sweep_said: str = ""


def waiting(entry: dict, *, offered: bool = False, sweep_said: str = "") -> Waiting:
    """The record of why `entry`, a pending entry, waits, read off the entry.

    Total over what an entry file can hold: a field missing or of the wrong
    kind reads as absent rather than raising.
    """
    attempts = entry.get("attempts")
    if not isinstance(attempts, int) or isinstance(attempts, bool):
        attempts = 0
    error, reference = entry.get("last_error"), entry.get("reference")
    return Waiting(
        key=str(entry.get("key", "")),
        attempts=attempts,
        last_error=error if isinstance(error, str) else "",
        reference=reference if isinstance(reference, str) else "",
        offered=offered,
        sweep_said=sweep_said,
    )


@dataclass(frozen=True)
class Summary:
    """What a sync found and what it did, collected rather than printed.

    The module decides nothing about a terminal: it returns counts, the keys
    behind the two states a sweep cannot resolve unattended, and the poisoned
    files it left alone, and the caller decides how to say it. `blocked` is a
    fact about the queue rather than a presentation of one — whether the queue
    holds something no later sweep will clear on its own.

    `waiting` holds a `Waiting` record for each pending key the sync left —
    its recorded reason, whether it was ever offered, and any item an
    attempt already made — so a report can say why each entry waits. A
    summary carrying none reports exactly as one did before the records
    existed.
    """

    landed: int = 0
    pending: int = 0
    failed: int = 0
    poisoned: int = 0
    landed_keys: tuple[str, ...] = ()
    pending_keys: tuple[str, ...] = ()
    failed_keys: tuple[str, ...] = ()
    poisoned_files: tuple[Poisoned, ...] = ()
    transport: bool = True
    notes: tuple[str, ...] = ()
    waiting: tuple[Waiting, ...] = ()

    def waiting_for(self, key: str) -> Waiting | None:
        """The record of why the pending entry at `key` waits, or None."""
        return next((one for one in self.waiting if one.key == key), None)

    @property
    def blocked(self) -> bool:
        """Whether the queue holds a failed or poisoned entry.

        Pending is not blocked: an entry a later sync will retry is the queue
        working as intended, and a run that left only pending entries drained
        as cleanly as it could.
        """
        return bool(self.failed_keys or self.poisoned_files)


@dataclass
class _Tally:
    """The mutable half of a summary, so `sync` has one place to record into."""

    landed: list = field(default_factory=list)
    pending: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    poisoned: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    #: The reasons a transport failed to answer usefully, in the order they
    #: were first met and one entry per attempt that met them. Collected here
    #: rather than noted per entry so that a queue of twenty entries behind one
    #: unreachable provider reports the reason once with a count, rather than
    #: twenty times in a line a run's events.log carries.
    transport_problems: list = field(default_factory=list)
    #: How many entries have been offered to a transport, and how many were
    #: left pending because the bound had been reached. Counted separately
    #: because the bound is on *filing attempts*: an entry that never reaches
    #: a transport — landed, failed, poisoned — costs nothing and is reported
    #: however small the bound is.
    attempted: int = 0
    unattempted: int = 0
    #: How many entries this sweep found already claimed by another sweep,
    #: and the reasons a claim could not be made at all — each counted as a
    #: transport problem is, into one note per distinct reason, so twenty
    #: entries behind one unwritable in-flight directory say so once.
    claimed_elsewhere: int = 0
    unclaimed: list = field(default_factory=list)
    #: How many in-flight entries this sync returned to the queue because they
    #: had been claimed longer ago than the reclaim bound.
    reclaimed: int = 0
    #: Why each pending key waits, by key, the latest record for a key kept.
    waiting: dict = field(default_factory=dict)

    def wait(self, record: Waiting) -> None:
        """Count `record`'s entry as pending, recording why it waits."""
        self.pending.append(record.key)
        self.waiting[record.key] = record

    def summary(self, transport: bool) -> Summary:
        return Summary(
            landed=len(self.landed),
            pending=len(self.pending),
            failed=len(self.failed),
            poisoned=len(self.poisoned),
            landed_keys=tuple(self.landed),
            pending_keys=tuple(self.pending),
            failed_keys=tuple(self.failed),
            poisoned_files=tuple(self.poisoned),
            transport=transport,
            notes=tuple(self.notes),
            waiting=tuple(self.waiting.values()),
        )


# --------------------------------------------------------------------------
# The drain
# --------------------------------------------------------------------------


def sync(queue: Path, transport=None, harness_root: Path | None = None,
         now: float | None = None, *, limit: int | None = None,
         receipts: Path | None = None,
         reclaim_after: float | None = None,
         key: str | None = None) -> Summary:
    """Drain the queue through a transport, and never raise into the caller.

    Every path through this function returns a summary. A transport that is
    absent files nothing and the queue is reported as it stands; a transport
    that raises is treated as a transient failure and the exception does not
    escape; a transport that answers with nonsense is read as a transient
    failure too. That total-ness is not politeness — it is the guarantee the
    whole queue exists to make, and a caller may call this anywhere in a run
    knowing it cannot be the thing that stops one.

    Both of those last two also leave a **note** naming the reason, once per
    distinct reason with the number of attempts that met it. A sweep reports
    itself in one line, and a queue reported as counts alone says nothing
    about why nothing was filed — which for an unreachable provider is the
    only thing a reader wants to know.

    `limit` bounds how many pending entries this sweep *attempts to file*, so
    that a sweep in front of a run has a worst case a reader can compute: the
    limit multiplied by however long one filing may take. It counts filing
    attempts and not entries read — a landed, failed or poisoned entry reaches
    no transport, costs nothing, and is fully reported however small the bound
    is. Entries past the bound are left pending and unattempted, and the
    summary carries a note naming the limit and how many it left undone: a cap
    whose effect is not stated is a cap that reads as an empty queue.

    `reclaim_after` is the bound, in seconds, past which an entry in the
    in-flight directory is held by nobody: a sweep killed outright cannot
    settle what it claimed, and one filing is killed at the transport's own
    timeout, so the seam that builds the transport hands in twice that bound.
    Before the queue is listed — and whether or not a transport is present —
    every in-flight entry whose change time is older than the bound is
    written back into the queue as pending with its attempt counted and a
    last_error saying it was claimed and not settled, and its in-flight copy
    removed; one younger than the bound is left where it is. A caller giving
    no bound reclaims nothing: this module reads no configuration key, and
    the bound is the seam's to derive.

    **Only the queue's files are listed**, and the in-flight directory beneath
    it is not one of them, so an entry a sweep holds is not offered to another
    while it is held. A landed entry lives in the receipt index and reaches no
    transport, so opening one would be a read that grows with everything ever
    filed rather than with what is waiting to be filed. A landed entry a sweep
    still finds in the queue — this deployment's entries as they stood before
    the split — is relocated into the index by the same move `_land` makes,
    and is tallied as landed exactly as it was before. That is the whole of
    the migration: no one-off command and no flag day, so a deployment that
    never runs a migration step cannot silently lose dedupe.

    `key`, where given, narrows the drain to the one entry filed under it: the
    queue's listing, and the in-flight listing the reclaim reads, are cut to
    that key's file before any entry is read, so every other entry is left
    unread, unattempted and exactly as it was. That is how a story's own brief
    is sent to the tracker the moment it is filed, without the filing of one
    brief becoming a sweep of everything else waiting.
    """
    tally = _Tally()
    if receipts is None:
        receipts = receipts_beside(queue)
    in_flight = in_flight_beside(queue)
    if reclaim_after is not None:
        reclaim_stale(queue, reclaim_after, now, tally, harness_root, key=key)
    try:
        files = _only_key(entry_files(queue), key)
    except OSError as error:
        tally.notes.append(f"the queue could not be listed: {error}")
        return tally.summary(transport is not None)
    # An entry is attempted after the entries it waits on, so a blocker filed
    # in this same drain has landed by the time its dependent is offered.
    files = _in_dependency_order(files, harness_root)
    for path in files:
        try:
            _sync_one(queue, receipts, in_flight, path, transport, tally,
                      harness_root, now, limit)
        except Exception as error:  # noqa: BLE001 - the guarantee is the point
            tally.notes.append(f"{path.name}: {error}")
            # A record an earlier step made for this entry, such as the
            # return of one left unsettled, already says why it waits.
            tally.wait(tally.waiting.get(path.stem) or Waiting(
                path.stem, sweep_said=f"this sweep met an error on it: {error}"))
    for problem, count in _counted(tally.transport_problems):
        tally.notes.append(
            f"{count} entr{'y' if count == 1 else 'ies'} could not be filed: "
            f"{problem}"
        )
    for problem, count in _counted(tally.unclaimed):
        tally.notes.append(
            f"{count} entr{'y' if count == 1 else 'ies'} filed unclaimed: "
            f"{problem}"
        )
    if tally.claimed_elsewhere:
        tally.notes.append(
            f"{tally.claimed_elsewhere} entr"
            f"{'y was' if tally.claimed_elsewhere == 1 else 'ies were'} "
            "being filed by another sweep"
        )
    if tally.reclaimed:
        tally.notes.append(
            f"{tally.reclaimed} in-flight entr"
            f"{'y' if tally.reclaimed == 1 else 'ies'} claimed longer ago than "
            f"{reclaim_after} seconds returned to the queue"
        )
    if tally.unattempted:
        tally.notes.append(
            f"the limit of {limit} filing attempt(s) left "
            f"{tally.unattempted} pending entr"
            f"{'y' if tally.unattempted == 1 else 'ies'} unattempted"
        )
    release_in_flight(queue)
    return tally.summary(transport is not None)


def _counted(problems: list) -> list[tuple[str, int]]:
    """Each distinct problem once, with how many attempts met it.

    First-seen order rather than sorted, so a reader of the notes meets the
    reasons in the order the sweep met them.
    """
    counts: dict[str, int] = {}
    for problem in problems:
        counts[problem] = counts.get(problem, 0) + 1
    return list(counts.items())


def claim_past_bound(path: Path, reclaim_after: float,
                     now: float | None = None) -> bool:
    """Whether the in-flight claim at `path` is older than the reclaim bound,
    so a sync given that bound reclaims it.

    The one statement of which claims are past the bound: `reclaim_stale`
    decides by it, and the sweep counting what its drain will attempt reads
    it rather than restating the rule. A claim's time is its file's change
    time, which the rename that claimed it set. Read-only — it changes
    nothing, and a stat that fails raises for the caller to decide about.
    """
    cutoff = (now if now is not None else time.time()) - reclaim_after
    return path.stat().st_ctime <= cutoff


def _only_key(files: list[Path], key: str | None) -> list[Path]:
    """`files` cut to the one entry file named for `key`, or all of them where
    no key is given. Decided by the file's name alone, so no entry is opened
    to decide it."""
    if key is None:
        return files
    return [path for path in files if path.stem == key]


def reclaim_stale(queue: Path, reclaim_after: float, now: float | None,
                  tally: _Tally, harness_root: Path | None = None,
                  *, key: str | None = None) -> None:
    """Return every in-flight entry claimed longer ago than the bound.

    A sweep that exits through the transport call returns its entry itself;
    what no handler can cover is a sweep killed outright, and this is the
    cover for it. An entry's claim time is its file's change time — the
    rename that claimed it set that, so no second write stands between the
    claim and its timestamp — and one older than `now - reclaim_after`, as
    `claim_past_bound` decides, is held by nobody, because one filing is
    killed at the timeout the bound is derived from. It goes back into the
    queue as pending with its attempt
    counted and a last_error saying so, write first and unlink second, so the
    next offer asks the provider before filing. One younger than the bound is
    left exactly where it is — a sweep is holding it — and is counted as
    pending with the note saying another sweep was filing it, so a reader of
    this sync's one line sees the entry rather than an emptier queue than
    there is. This runs before this sync claims anything, so what it counts is
    other sweeps' claims and never its own.

    Two sweeps reclaiming one entry write the same thing and both unlink, so
    the path is idempotent. Every entry is guarded on its own: a stat that
    fails, a file that cannot be read as an entry, or a write that fails is
    noted and stops nothing, and an unreadable in-flight file is left where
    it is rather than moved somewhere its problems would read as poison.

    `key`, where given, cuts the listing to that one key's file, as `sync`
    cuts the queue's, so a one-key drain reads no other in-flight entry.
    """
    in_flight = in_flight_beside(queue)
    try:
        files = _only_key(entry_files(in_flight), key)
    except OSError as error:
        tally.notes.append(
            f"the in-flight directory could not be listed: {error}")
        return
    moment = now if now is not None else time.time()
    for path in files:
        try:
            if not claim_past_bound(path, reclaim_after, moment):
                tally.claimed_elsewhere += 1
                tally.wait(Waiting(path.stem, sweep_said=CLAIMED_ELSEWHERE))
                continue
            entry, problems = read_entry(path, harness_root)
            if entry is None:
                tally.notes.append(
                    f"{path.name}: in flight and could not be read: "
                    + "; ".join(problems))
                continue
            entry["attempts"] = entry["attempts"] + 1
            entry["state"] = PENDING
            entry["last_error"] = UNSETTLED_ERROR
            entry["updated_at"] = _now(now)
            write_entry(queue, entry)
            path.unlink(missing_ok=True)
            tally.reclaimed += 1
        except Exception as error:  # noqa: BLE001 - reclaiming may not stop a run
            tally.notes.append(f"{path.name}: could not be reclaimed: {error}")


def _sync_one(queue: Path, receipts: Path, in_flight: Path, path: Path,
              transport, tally: _Tally, harness_root: Path | None,
              now: float | None, limit: int | None = None) -> None:
    if not path.exists():
        # Listed a moment ago and gone now: another sweep claimed or landed it
        # between this sweep's listing and its read. Not poisoned, and not
        # this sweep's to file.
        tally.claimed_elsewhere += 1
        tally.wait(Waiting(path.stem, sweep_said=CLAIMED_ELSEWHERE))
        return
    shape_problem = entry_shape_problem(harness_root)
    if shape_problem:
        # The harness's own shape, not this entry, is what could not be read:
        # the caller's per-entry guard leaves the entry pending with this
        # reason noted, exactly as a sweep met a broken shape before.
        raise ValueError(shape_problem)
    entry, problems = read_entry(path, harness_root)
    if entry is None:
        if not path.exists():
            # The same race, met one step later.
            tally.claimed_elsewhere += 1
            tally.wait(Waiting(path.stem, sweep_said=CLAIMED_ELSEWHERE))
            return
        # Left exactly as it is: named, counted, and otherwise untouched.
        tally.poisoned.append(Poisoned(path.name, tuple(problems)))
        return
    state = entry["state"]
    if state == LANDED:
        # A landed entry in the queue is one filed before the split, and this
        # is where it is migrated. Guarded, so a failure to move costs the
        # migration and nothing else: the entry is still tallied as landed and
        # the sweep carries on, because a sweep that raised would be the queue
        # becoming the thing that stops a run.
        try:
            relocate_entry(queue, receipts, entry)
        except OSError as error:
            tally.notes.append(
                f"{entry['key']}: could not be moved to the receipt index: "
                f"{error}"
            )
        tally.landed.append(entry["key"])
        return
    if state == FAILED:
        # Terminal. A sweep does not file it again, and says so by naming it.
        tally.failed.append(entry["key"])
        return
    if transport is None:
        tally.wait(waiting(entry))
        return
    if limit is not None and tally.attempted >= limit:
        # The bound is checked here rather than at the top of the loop, so an
        # entry that would never have reached a transport is still read and
        # still reported. What the bound leaves behind is left exactly as it
        # is — pending, unattempted, and counted so the note can name it.
        tally.unattempted += 1
        tally.wait(waiting(entry))
        return
    # The claim, before the transport is called. A claim lost to another sweep
    # is that sweep's entry and not this one's; a claim that cannot be made
    # files the entry unclaimed, as every sweep did before claims existed, and
    # says so. Only a claim this sweep holds is re-read from where it now is:
    # between this sweep's read above and its rename, another sweep may have
    # claimed the entry, had its transport answer transiently and written the
    # entry back with the attempt counted — and the file this sweep renamed
    # is that one, whose attempt count is what decides whether to ask first.
    claim = claim_entry(queue, entry["key"])
    if claim.gone:
        tally.claimed_elsewhere += 1
        tally.wait(waiting(entry, sweep_said=CLAIMED_ELSEWHERE))
        return
    held = None
    if claim.held:
        held = entry_path(in_flight, entry["key"])
        entry, problems = read_entry(held, harness_root)
        if entry is None:
            # Held and unreadable, which nothing above this should have let
            # through. Returned to the queue as it is rather than filed from
            # a reading that does not exist; the next sweep meets it there.
            os.replace(held, path)
            tally.poisoned.append(Poisoned(path.name, tuple(problems)))
            return
    else:
        tally.unclaimed.append(claim.problem)
    # Before the entry reaches the tracker, everything it waits on must have
    # landed. Where something has not, the entry is deferred without being
    # offered — pending, its attempt counted and the reason naming each
    # blocker and its state, the transient outcome a failed board write has —
    # and it costs no filing attempt.
    blockers, waits = blocker_references(queue, receipts, in_flight, entry,
                                         harness_root)
    if waits:
        entry["attempts"] = entry["attempts"] + 1
        entry["last_error"] = waits
        entry["updated_at"] = _now(now)
        entry["state"] = PENDING
        _settle_in_queue(queue, held, entry)
        # Not offered to the tracker, and the note below already says why.
        tally.wait(waiting(entry))
        tally.notes.append(f"{entry['key']}: {waits}")
        return
    tally.attempted += 1
    _file_one(queue, receipts, held, entry, transport, tally, now,
              blockers=blockers)


def _in_dependency_order(files: list[Path],
                         harness_root: Path | None) -> list[Path]:
    """The queue's files with each entry after the entries it waits on.

    Otherwise in the order listed. An entry that cannot be read, or that
    waits on nothing in this listing, keeps its place; a wait that loops
    back on itself, which filing refuses, is broken where it is met rather
    than stopping the drain.
    """
    by_key = {path.stem: path for path in files}
    waits: dict = {}
    for path in files:
        try:
            entry, _ = read_entry(path, harness_root)
        except Exception:  # noqa: BLE001 - ordering may not become the failure
            entry = None
        records = (entry or {}).get(WAITS_ON) or []
        waits[path.stem] = [one.get("entry") for one in records
                            if isinstance(one, dict) and one.get("entry") in by_key]
    ordered: list[Path] = []
    placed: set = set()
    visiting: set = set()

    def place(stem: str) -> None:
        if stem in placed or stem in visiting:
            return
        visiting.add(stem)
        for blocker in waits.get(stem, []):
            place(blocker)
        visiting.discard(stem)
        placed.add(stem)
        ordered.append(by_key[stem])

    for path in files:
        place(path.stem)
    return ordered


def blocker_references(queue: Path, receipts: Path, in_flight: Path,
                       entry: dict, harness_root: Path | None = None
                       ) -> tuple[list[str], str]:
    """The tracker reference of everything `entry` waits on, or why it must wait.

    Returns `(references, waiting)`. A key the brief named is its reference
    as written; a slug's reference is the one its held entry landed with.
    Where any slug's entry has not landed, `waiting` names each such slug
    and its entry's state — pending, failed, or found nowhere — and no
    reference is handed over.
    """
    references: list[str] = []
    unlanded: list[str] = []
    for one in entry.get(WAITS_ON) or []:
        if not isinstance(one, dict):
            continue
        if isinstance(one.get("key"), str):
            references.append(one["key"])
            continue
        slug, held_key = one.get("slug", ""), one.get("entry", "")
        found = None
        for directory in (receipts, queue, in_flight):
            path = entry_path(directory, held_key) if held_key else None
            if path is not None and path.is_file():
                found, _ = read_entry(path, harness_root)
                if found is not None:
                    break
        if found is None:
            unlanded.append(
                f"'{slug}', which is found nowhere this harness holds briefs")
        elif found.get("state") != LANDED or not found.get("reference"):
            unlanded.append(
                f"'{slug}', which is {found.get('state') or 'in no state'}")
        else:
            references.append(found["reference"])
    if unlanded:
        return [], ("waits on " + "; and on ".join(unlanded)
                    + ", so it was not offered to the tracker")
    return references, ""


def _file_one(queue: Path, receipts: Path, held: Path | None, entry: dict,
              transport, tally: _Tally, now: float | None, *,
              blockers=()) -> None:
    """File one pending entry, resolving an ambiguous write by asking first.

    `held` is the in-flight copy when this sweep holds the claim, and None
    when the entry is being filed unclaimed. `blockers` are the tracker
    references of what the entry waits on, handed over beside the entry under
    "blockers" and never written into it. Every outcome writes its result
    first and unlinks the held copy second, and the `finally` returns an
    entry the body exited without settling — a transport that raised
    something no `except Exception` catches, a write that failed — to the
    queue with its attempt counted, so the next offer asks first. The
    exception still propagates exactly as it did before.
    """
    settled = False
    try:
        if entry["attempts"]:
            # The entry has been offered to a provider before, so its absence
            # here says nothing about whether it arrived. Ask about the key
            # rather than risk a duplicate a human would have to reconcile.
            reference, problem = _look_up(transport, entry["key"])
            if problem:
                # The lookup established nothing and the entry falls through
                # to filing exactly as it did before, but the reason survives
                # rather than being swallowed by the helper that met it.
                tally.notes.append(f"{entry['key']}: {problem}")
            if reference:
                _land(queue, receipts, held, entry, reference, tally, now)
                settled = True
                return
        offered = {**entry, "blockers": list(blockers)} if blockers else entry
        answer, problem = _file(transport, offered)
        if problem:
            # The transport failed to answer at all, which is a fact about
            # the sweep rather than about this entry: the entry records it as
            # its own last_error either way, and a sweep's line reports it
            # once with a count rather than once per entry it met, so a queue
            # behind one unreachable provider says the cause once. The entry
            # is therefore recorded below as not offered, which keeps it out
            # of the per-entry reasons a sweep's line carries.
            tally.transport_problems.append(problem)
        if answer.reference:
            _land(queue, receipts, held, entry, answer.reference, tally, now)
            settled = True
            if answer.warning:
                tally.notes.append(
                    f"{entry['key']}: landed, and a dependency was recorded "
                    f"only weakly: {answer.warning}")
            return
        entry["attempts"] = entry["attempts"] + 1
        entry["last_error"] = (answer.error
                               or "the transport answered with nothing")
        entry["updated_at"] = _now(now)
        # The item an attempt already made, where the transport named one,
        # replaces any named before; an answer naming none keeps the one the
        # entry carries, until a landing records its own.
        if isinstance(answer.item_reference, str) and answer.item_reference:
            entry["reference"] = answer.item_reference
        if answer.terminal:
            entry["state"] = FAILED
            _settle_in_queue(queue, held, entry)
            settled = True
            tally.failed.append(entry["key"])
            return
        entry["state"] = PENDING
        _settle_in_queue(queue, held, entry)
        settled = True
        # Offered, and left pending by the tracker's own answer; a transport
        # that failed to answer at all is reported by the note counting it.
        tally.wait(waiting(entry, offered=not problem))
    finally:
        if not settled and held is not None:
            _return_unsettled(queue, held, entry, tally, now)


def _settle_in_queue(queue: Path, held: Path | None, entry: dict) -> None:
    """Write an entry's outcome back into the queue and release the claim.

    Write first and unlink second, in the shape `relocate_entry` has: a
    process killed between the two leaves the key in both places, and the
    in-flight copy is older than the bound by the time anything reclaims it,
    so a sweep meeting it then writes the same pending entry back and unlinks
    — one more attempt counted, and one more ask before filing.
    """
    write_entry(queue, entry)
    if held is not None:
        held.unlink(missing_ok=True)


def _return_unsettled(queue: Path, held: Path, entry: dict, tally: _Tally,
                      now: float | None) -> None:
    """Put an entry the filing exited without settling back in the queue.

    With its attempt counted, because the transport may have been called and
    nothing established whether the request arrived — the ambiguous write —
    so the next offer asks first. Guarded whole: this runs in a `finally`
    while an exception may be propagating, and a failure to return the entry
    is noted and never replaces the exception it is running beside. An entry
    it could not return stays in flight, where the reclaim meets it.
    """
    try:
        entry["attempts"] = entry.get("attempts", 0) + 1
        entry["state"] = PENDING
        entry["last_error"] = UNSETTLED_ERROR
        entry["updated_at"] = _now(now)
        _settle_in_queue(queue, held, entry)
        tally.wait(waiting(entry))
    except Exception as error:  # noqa: BLE001 - returning may not become the failure
        tally.notes.append(
            f"{entry.get('key', held.stem)}: could not be returned to the "
            f"queue and is left in flight: {error}")


def _land(queue: Path, receipts: Path, held: Path | None, entry: dict,
          reference: str, tally: _Tally, now: float | None) -> None:
    """Record the reference and drop the payload the entry no longer needs.

    The provider is authoritative for what was filed, so once it has named
    what it holds the local copy of the body is evidence of nothing.

    What is recorded is unchanged — the state, the reference, the dropped
    payload and the updated timestamp, in that same shape. What moved is where
    the entry lands: into the receipt index, with the queue file for that key
    removed — any copy the queue has gained at that key meanwhile, which is
    what the unlink-by-key does — and the in-flight copy removed after it.
    The receipt is written before either unlink. The reference the landing
    names replaces any item reference the pending entry carried.
    """
    earlier = entry.get("reference")
    entry["state"] = LANDED
    entry["reference"] = reference
    payload = entry.pop("payload", None)
    entry["updated_at"] = _now(now)
    try:
        relocate_entry(queue, receipts, entry)
    except BaseException:
        # Nothing landed, so the entry the `finally` above returns to the
        # queue is the pending one it was handed, body and any item an
        # earlier attempt made included.
        entry["state"] = PENDING
        if earlier is None:
            entry.pop("reference", None)
        else:
            entry["reference"] = earlier
        if payload is not None:
            entry["payload"] = payload
        raise
    if held is not None:
        held.unlink(missing_ok=True)
    tally.landed.append(entry["key"])


def _file(transport, entry: dict) -> tuple[Filing, str]:
    """The transport's filing operation, with a raise read as transient.

    Returns `(filing, problem)`, in `_look_up`'s shape and for its reason. A
    transport that raises has told us nothing about whether the request
    arrived, which is exactly the ambiguous write — so it leaves the entry
    pending with the attempt counted, and the next sync asks about the key.
    One that answers with something that is not a filing has said just as
    little. The *routing* of both is unchanged; what the problem adds is that
    the reason survives to the summary rather than reaching only the entry
    file, which no reader of a sweep's one line ever opens.

    A transport that answered — a refusal, or a deferral of its own — reports
    no problem, because nothing about the transport failed. That answer is the
    provider speaking, and it is already carried by the entry's own state.
    """
    try:
        answer = transport.file(entry)
    except Exception as error:  # noqa: BLE001 - a raise is a transient failure
        problem = f"the transport raised: {error}"
        return deferred(problem), problem
    if not isinstance(answer, Filing):
        problem = "the transport answered with something that is not a filing"
        return deferred(problem), problem
    return answer, ""


def _look_up(transport, key: str) -> tuple[str, str]:
    """What the provider holds for a key, and the reason it could not say.

    Returns `(reference, problem)`. A lookup that raises, that is not offered
    at all, or that answers with something other than a reference establishes
    nothing, and the entry is filed as it would have been without the lookup.
    That is the safe direction: the filing operation is what a provider is
    asked to make idempotent, and the key is what it is asked to make it
    idempotent on.

    What changed is that a lookup that *raises* carries its reason back rather
    than having it swallowed here, so the caller can record it. A transport
    offering no lookup at all reports no problem, because nothing failed —
    there was nothing to fail.
    """
    look_up = getattr(transport, "look_up", None)
    if look_up is None:
        return "", ""
    try:
        answer = look_up(key)
    except Exception as error:  # noqa: BLE001 - establishing nothing is the answer
        return "", f"the lookup raised: {error}"
    return (answer if isinstance(answer, str) else ""), ""
