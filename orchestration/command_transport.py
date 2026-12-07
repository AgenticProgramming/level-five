"""Filing an outbox entry through the tracker's sync job.

The harness files an entry by handing it to the sync job and knowing nothing
else about the tracker. The payload goes over as JSON, a reference comes back
on stdout, and the exit code says landed, retry or stop. What carries the job
out is the tracker seam's choice: the adapter the configuration's `tracker`
block names — GitHub's or GitLab's — run in this process, or a configured
`sync_command` for a tracker no adapter covers — Jira, files in source
control. Either answers in a command's terms, so everything below reads them
the same way.

This module once recorded the decision against built-in providers: a
provider per tracker would be the no-target-stack rule broken once per
tracker, so every tracker was a script the target wrote, as `test_command`
is. That decision was reversed for the trackers the harness ships an adapter
for (GitHub's and GitLab's). The script every GitHub target copied was the harness's
code in all but name — a target edited its constants and never its logic —
and it needed bash and jq, which a Windows machine does not have, and it put
issue bodies on a command line Windows caps. An adapter run in process needs
neither, and is chosen by a configuration block rather than copied; the
command keys stay for every tracker no adapter covers.

It also dissolves the multi-call problem. Filing a finding means creating the
issue, labelling it and putting it on a project board — three API calls and a
partial-failure surface. The harness makes one invocation. Those three calls
are the command's business, and atomicity is a contract the command owes
rather than state the harness has to track.

**The command must be idempotent given the key.** That is the sentence the
whole design rests on. The harness hands the command the idempotency key, on
stdin and in the environment, and the command is expected to search by that
key before it creates. That is what makes the ambiguous write — created,
response lost — safe to retry. An entry may also carry, under `aliases`, the
keys of the other identities its item may already be filed under — the same
brief under a name its kind replaced, or under a kind the tracker reported that
the list of kinds does not account for — each derived by the harness and
handed over in the entry this transport already passes whole. A command that
searches them where the entry's own key finds nothing lands a renamed kind's
brief on the item it already has; one that ignores them searches its own key
alone, exactly as before. The harness cannot enforce either, so it is
documented here as a contract and kept by each built-in adapter's sync job
(`github_tracker`, `gitlab_tracker`), which a command for another tracker can
be read against. An entry whose brief waits on others is handed over only
once they have landed, with their tracker references under `blockers`; a
command may ignore them, and one that records a dependency only weakly says
so on stderr (see `WEAK_DEPENDENCY_PREFIX`), as the GitLab adapter does where
it records one as a related link.
It is also why this transport offers **no `look_up` at all**: an ambiguous
write is resolved by re-invoking an idempotent command, not by a second call
the harness makes, and `outbox._look_up` already reports no problem for a
transport offering none.

Three outcomes are read as transient rather than terminal, all for one
reason — nothing was established about whether the request arrived: the
command that ran past its timeout, the command that could not be launched at
all, and the command that exited zero without naming a reference. A
misconfiguration a human fixes should be waiting pending when they fix it,
rather than marked failed and needing reconciliation.

An answer that leaves the entry pending may still name the item the command
already made, on a stdout line beginning `ITEM_MADE_PREFIX`: the issue it
created before a label, a board or a blocker failed, or before its bound
passed. The queue records that reference on the pending entry and every
report of the entry shows it; whether the entry lands is decided exactly as
without it, and the line is never read as a landing reference.

Nothing here reads the reference. It is recorded and never parsed, and no
decision in the harness is taken from its content.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import process_tree
import tracker
from outbox import Filing, deferred, filed, refused

#: The exit code a command uses to say that the attempt did not settle and is
#: worth retrying. 75 is EX_TEMPFAIL, the sysexits convention for a temporary
#: failure that should be retried, and it is far from the codes a shell
#: produces by accident: 1 and 2 are ordinary failures, 126 and 127 are a
#: command that could not be executed, and 128+N is a signal. A small number
#: would collide with all of those; this one collides with nothing.
TRANSIENT_EXIT_CODE = 75

#: How long a command may run when the target configures no timeout. Sixty
#: seconds rather than the zero `max_pause_wait_seconds` defaults to: a
#: timeout of zero here would be no timeout at all, which is the failure the
#: rule exists to prevent, so the default duration written in harness source
#: is a real one. Every path through this transport is bounded in time.
DEFAULT_TIMEOUT_SECONDS = 60

#: The longest reference this transport will accept. The reference is written
#: into a durable file and validated against the entry schema, so an
#: unbounded one is an unbounded write of somebody else's stdout into the
#: queue. A command naming something longer is transient with a reason rather
#: than written: nothing was established, and a human who fixes the command
#: finds the entry still pending.
REFERENCE_MAX_LENGTH = 2048

#: Where the entry's key is put in the command's environment, beside the copy
#: inside the document on stdin. Both are taken from `entry["key"]`, so the
#: two cannot disagree.
KEY_ENVIRONMENT_VARIABLE = "L5_SYNC_KEY"

#: How a filing that landed says a dependency was recorded only weakly: a
#: line on stderr beginning with this, the rest of the line saying what. The
#: entry lands all the same and the sweep's report names it. A tracker that
#: records every dependency it is handed, as GitHub's adapter does, never
#: writes one; GitLab's adapter writes one for each blocker it records as a
#: related link.
WEAK_DEPENDENCY_PREFIX = "l5-weak-dependency:"

#: How a filing that did not land names the item it already made: a line on
#: stdout beginning with this, the rest of the line the item's reference. A
#: sync that created its issue and then failed to label it, place it on a
#: board or record a blocker, or ran past its bound, has an item a later sync
#: will find again; naming it lets the queue record that reference on the
#: pending entry, so every report of the entry says where its item already
#: is. It is read only from an answer that leaves the entry pending — exit
#: 75, a zero exit naming no reference, or a run stopped at its bound — and
#: never taken for the reference a landing answer names. Optional: a command
#: that never prints one leaves its entries exactly as before. Each built-in
#: adapter's sync job prints one on every such answer made after its issue
#: exists.
ITEM_MADE_PREFIX = "l5-item-made:"


def _marked(text: str, prefix: str) -> list[str]:
    """What each line of `text` beginning with `prefix` says after it, stripped.

    The one reading of a marked line, shared by the weak-dependency line on
    stderr and the item-made line on stdout, in the order the lines came.
    """
    return [line.strip()[len(prefix):].strip()
            for line in (text or "").splitlines()
            if line.strip().startswith(prefix)]


def weak_dependencies(stderr: str) -> str:
    """What a landed filing said about dependencies it recorded only weakly."""
    said = _marked(stderr, WEAK_DEPENDENCY_PREFIX)
    return tracker.tail("; ".join(one for one in said if one))


def item_made_line(reference: str) -> str:
    """The stdout line naming `reference` as the item a sync already made."""
    return f"{ITEM_MADE_PREFIX} {reference}"


def item_made(stdout: str) -> str:
    """The item an answer that did not land names as already made, or "".

    The last item-made line decides. A line with nothing after the marker
    names nothing, and a reference longer than `REFERENCE_MAX_LENGTH` is not
    recorded, for the reason a landing reference that long is not: either
    way the entry stays pending with its error, and nothing is recorded.
    """
    named = _marked(stdout, ITEM_MADE_PREFIX)
    reference = named[-1] if named else ""
    return reference if len(reference) <= REFERENCE_MAX_LENGTH else ""


def last_reference(stdout: str) -> str:
    """The last non-empty line of a command's stdout that is not an item-made line.

    The last rather than the first, so a command free to print whatever it
    likes on the way — a search it made, a board it updated — still names the
    reference it settled on by printing it last. A line beginning with
    `ITEM_MADE_PREFIX` is never the reference: it names an item on an answer
    that did not land. It is stripped and otherwise unread: this transport
    never parses a reference and decides nothing from its content, so a
    reference that is not a URL lands exactly as one that is.
    """
    for line in reversed((stdout or "").splitlines()):
        if line.strip() and not line.strip().startswith(ITEM_MADE_PREFIX):
            return line.strip()
    return ""


@dataclass(frozen=True)
class CommandTransport:
    """A transport that files an entry by running one configured command.

    It answers only in the `Filing` values `orchestration/outbox.py` already
    defines, so the mapping from an exit code to a state is stated once here
    and the queue decides the state from the answer exactly as it does for any
    transport. `outbox.sync` consumes this through the contract it already
    has, and the queue module carries no subprocess of its own.

    It deliberately exposes no `look_up`. See the module docstring: an
    ambiguous write is resolved by re-invoking an idempotent command.
    """

    command: str = ""
    timeout: float = DEFAULT_TIMEOUT_SECONDS
    cwd: Path | None = None
    #: What carries the filing out, where the tracker seam chose it: the
    #: adapter the tracker block names, or the configured command. Unset, the
    #: `command` above is run.
    carrier: object = None

    def describe(self) -> str:
        """What files an entry, in the words a reason names it by."""
        return self._carrier().describe()

    def _carrier(self):
        return self.carrier if self.carrier is not None else tracker.Command(self.command)

    def file(self, entry: dict) -> Filing:
        """Hand one entry over and read its answer off the exit code.

        Never raises: every failure this can meet — a command line that
        cannot be split, a command that cannot be launched, one that runs past
        the timeout, one that exits zero saying nothing — comes back as a
        `Filing`, because a transport that raised would put the queue's own
        totality at the mercy of a target's script. An adapter's job answers
        in a command's terms, so it is read exactly the same way.
        """
        carrier = self._carrier()
        key = entry["key"]
        document = json.dumps(entry, sort_keys=True)
        environment = {**os.environ, KEY_ENVIRONMENT_VARIABLE: key}

        # The bounded run the target's commands share: the document is
        # written to its stdin first, its output is kept in anonymous
        # temporary files rather than pipes, it is waited on as a process
        # under the timeout, and on expiry everything it started is stopped
        # and it is reaped under that same bound — so the transport leaves
        # nothing behind and a grandchild still holding an output stream
        # cannot keep the wait open.
        run = carrier.run(
            document.encode("utf-8"),
            self.timeout,
            cwd=str(self.cwd) if self.cwd is not None else None,
            env=environment,
        )
        if run.launch_problem:
            # Nothing was established about whether the request arrived,
            # because no request was made. A path that does not exist and a
            # file that is not executable both land here, and both are a
            # misconfiguration a human fixes — so the entry waits pending for
            # them rather than being failed and needing reconciliation.
            return deferred(run.launch_problem)

        stdout = process_tree.decoded(run.stdout)
        stderr = process_tree.decoded(run.stderr)
        # Every answer below that leaves the entry pending carries the item
        # the command says it already made, where it names one; nothing else
        # it printed is recorded.
        made = item_made(stdout)
        said = tracker.tail(stderr)
        if run.timed_out:
            return deferred(
                f"the command ran past its timeout of {self.timeout} seconds "
                f"and was killed: {carrier.describe()}"
                + (f": {said}" if said else ""),
                made,
            )

        if run.returncode == 0:
            reference = last_reference(stdout)
            if not reference:
                return deferred(
                    "the command exited 0 and named no reference, which "
                    "establishes nothing about whether the request arrived",
                    made,
                )
            if len(reference) > REFERENCE_MAX_LENGTH:
                return deferred(
                    f"the command named a reference of {len(reference)} "
                    f"characters, past the bound of {REFERENCE_MAX_LENGTH} "
                    "this transport will write",
                    made,
                )
            return filed(reference, weak_dependencies(stderr))

        error = said or f"the command exited {run.returncode} and said nothing"
        if run.returncode == TRANSIENT_EXIT_CODE:
            return deferred(error, made)
        return refused(error)
