"""Publishing a document onto the tracker item a story's brief names.

The item is the one the story was planned from, or — for a story planned from
typed request text — the one the harness filed for the story itself when its
plan was approved. When a brief is planned, the story artifact is written,
committed and pushed, and the tracker item the developer has been watching
still shows the brief and nothing about the plan approved from it. This is the seam that puts the plan
where the decision is read: one configured command, a JSON document on stdin,
an exit code as the answer, and no harness knowledge of whether the target
appended to a body, added a comment or wrote a file.

**What goes onto the item is a projection and not a move.** The story artifact
stays the source of truth and stays what a run reads, because the artifact
governs the run rather than describing it: `scope.modify` and
`scope.do_not_modify` decide which edits a stage may make, and `mandate`
records who approved what and when. A document living in a tracker is editable
by anyone at any moment, including during a run, so a mandate held there would
stop being a record of what was approved; and a run that had to read it would
stop working whenever the tracker was unreachable, in a harness whose every
other tracker interaction is explicitly allowed to fail without stopping
anything. So the item gets a copy, stamped with the story id it was taken from
and saying plainly that the artifact in the repository is what runs and that an
edit made on the item reaches nothing. Nothing in a run reads this back. What
reaches this module is a plan's publish once its push has landed — at the end
of `l5-plan`, when `l5-run` approves a plan planning left unapproved, and when
`l5-run`, after a story's run has completed, records the key of the brief the
story filed for itself where it could not be recorded at approval, all through
the one publish `plan_approval` holds — and the coordinator's status
move, which a run calls at the moments it reports and `l5-plan` calls, through
`plan_approval`, when a session planned from a brief is about to start; no
resume, sweep or pre-flight check reaches it. Since story-235 the coordinator
also runs the suite-pass command through `invoke`, the one invocation below:
that command reads its own key and bound and composes its own question, and
shares the launch, the bound, the kill and the reading of the exit code rather
than carrying a copy of them. Nothing about the item-update command's question,
key or answer changed for it.

**One command rather than two, because the status half shares it.** The command
takes an optional status beside an optional document, and a question carries
each only where a caller supplied one — a publish with nothing to say about
status, a status move with nothing to publish, or both at once. The sibling
work that moves an item's status as its story runs is about the same item, and
two scripts that must agree about one item are two scripts that can disagree,
which is why it fills this half in rather than bringing a second key and a
second script.

**The harness does not know what a status is.** The tokens below are the
words on the wire and nothing more: no code here or above branches on which one
was sent to decide anything about a tracker, nothing composes a sentence from
one, and no status is ever parsed back out of the command. What a token means
in a tracker — an issue label, a project-board column, a row in a markdown
table — is the invoked command's business, exactly as what a key means is.

**The key is opaque.** It is sent exactly as it was given and nothing here
resolves it, normalizes it, joins it against a root, checks that it exists or
decides anything from its form; a URL, a repository-relative document path and
a digest are all keys, and which of those a target's keys are is the invoked
command's business. It travels twice — in the document on stdin and in the
environment as `L5_ITEM_KEY` — taken from the same value, so the two cannot
disagree.

**The command's stdout is not read.** No reference is recorded, nothing is
parsed, and a command that printed nothing publishes exactly as one that
printed a page. The exit code is the whole of the answer: zero means everything
the question asked for was done and any other code means some part of it was
not, with a bounded tail of stderr carried back as the reason. **No exit code is
read as a retry**, because nothing retries: a failure is reported and the run
offer, the commit and the push it followed are untouched.

**A non-zero exit may follow a document that was already published.** A question
carrying both halves is answered in order, the document first, so a status the
command cannot honour leaves the projection on the item and then exits non-zero.
A failure says that not all of the question was answered rather than that none
of it was, and a caller that reads it as nothing-happened will be wrong about
the item's body.

This module **raises on nothing**. An unset command, a command line that cannot
be split, one that cannot be launched, one that exits non-zero and one that
runs past its bound each come back as a result carrying the reason, so the
caller decides what a failure is worth and this decides only what happened.
Nothing here prints: the wording a developer reads lives in the script.
"""
from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

#: The command a document is published onto an item by running.
COMMAND_KEY = "item_update_command"

#: How long that command may run before it is killed.
TIMEOUT_KEY = "item_update_timeout_seconds"

#: The item's key, in the invoked command's environment. Taken from the same
#: value as the copy inside the document on stdin, so the two cannot disagree.
KEY_ENVIRONMENT_VARIABLE = "L5_ITEM_KEY"

#: The moments the work reaches, as the tokens that go on the wire. They
#: are named here, beside the contract they belong to, so the words a call site
#: sends and the words the schema declares are one fact rather than two.
#:
#: They are snake-case tokens rather than display text because a target's
#: script compares them, and because the harness's other seams are spelled that
#: way — the outbox's own states are pending, landed and failed. THE HARNESS
#: ATTACHES NO MEANING TO ANY OF THEM beyond composing the document that
#: carries it: nothing branches on which was sent, and no status is read back.

#: A planning session for the brief is about to start. Sent by `l5-plan` alone,
#: immediately before the session opens and only where the session was planned
#: from a brief — a resumed run sends none — and it refuses nothing: a move that
#: does not succeed is one printed line and planning goes on.
PLANNING = "planning"

#: The planning session's artifact has been committed and pushed.
PLANNED = "planned"

#: The run for that story has begun. Sent on a fresh run only — a resumed run
#: has already been announced, and nothing here knows whether the tracker moved
#: the item on since.
IN_PROGRESS = "in_progress"

#: The run completed and its branch reached the remote, or no remote resolved,
#: so there is a branch to review. A completed run whose push did not land
#: withholds it, because the remote's branch then lacks the work or is not
#: known to hold it.
READY_TO_MERGE = "ready_to_merge"

#: Every token, in the order the work reaches them. Written once so a reader —
#: and a target's script — meets the whole vocabulary in one place. Nothing in
#: this module reads it to decide anything; it is the list, not a check.
STATUSES = (PLANNING, PLANNED, IN_PROGRESS, READY_TO_MERGE)

#: How long the command may run when the target configures no bound. A real
#: duration rather than zero, for `sync_timeout_seconds`' reason: zero here
#: would be no bound at all, which is the failure a bound exists to prevent.
DEFAULT_TIMEOUT_SECONDS = 60.0

#: How much of a command's stderr is carried back in the reason it did not
#: publish. The reason carries the tail of the stderr that was *read*, and only
#: ERROR_TAIL_LENGTH * 2 bytes are read off the command at all — so a command
#: that said more than that has the middle of what it said carried, not its
#: last words. The bound is on what one failure may cost a terminal rather than
#: on which words survive. This is `filed_query.py`'s idiom, held to byte for
#: byte, so the two seams stay recognisably the same.
ERROR_TAIL_LENGTH = 2048


@dataclass(frozen=True)
class Published:
    """Whether the document reached the item, and the reason where it did not.

    `published` is true only when the command ran and exited zero. `reason` is
    empty then and says which way it failed otherwise, so a caller reports what
    actually happened rather than that something did.
    """

    published: bool = False
    reason: str = ""


def _not_published(reason: str) -> Published:
    """The one construction site for a publish that did not happen.

    Every way of not publishing funnels through here, so they cannot disagree
    about what such an answer looks like: not published, and a reason saying
    which way it was.
    """
    return Published(published=False, reason=reason)


def _tail(text: str) -> str:
    """The last of what was read of a command's stderr, bounded.

    The bound is made visible, and what arrives here is already bounded by what
    the caller read off the command — see ERROR_TAIL_LENGTH.
    """
    text = (text or "").strip()
    if len(text) <= ERROR_TAIL_LENGTH:
        return text
    return "…" + text[-ERROR_TAIL_LENGTH:]


def bound_from(declared, key: str, default: float, what: str):
    """The time bound a configured command runs under, or why it has none.

    Returns `(timeout, problem)`. A value that is not a positive number does
    not fall back to the default, for the reason the filed query's own bounds
    do not: a bound that cannot be read is a bound the target did not declare,
    and obeying the default in its place would obey a number nobody wrote.
    Unset is not a problem — it is the ordinary case, and it takes the default.

    Shared by the item-update command and the suite-pass command, each reading
    its own key and handing the declared value here, so the two bounds are
    judged by one rule and refused in the same words.
    """
    if declared is None:
        return default, ""
    try:
        timeout = float(declared)
    except (TypeError, ValueError):
        timeout = 0.0
    if timeout <= 0:
        return None, (
            f"{key}: {declared!r} is not a positive number of seconds, "
            f"and {what} must be bounded in time"
        )
    return timeout, ""


def _bound(config: dict):
    """The time bound a publish runs under, or the reason it has none."""
    declared = config.get(TIMEOUT_KEY)
    return bound_from(declared, TIMEOUT_KEY, DEFAULT_TIMEOUT_SECONDS,
                      "an item-update command")


def projection(story_id: str, artifact: str) -> str:
    """The story artifact as it is published onto an item.

    Composed here rather than at a call site for the reason
    `brief_fetch.render` is: it is content a test should be able to assert on
    without driving a planning session, and it is derived from what it is given
    rather than written wherever it happens to be sent from.

    It is headed by the story id it was taken from and by the statement the
    whole design rests on — that the artifact in the repository is what runs,
    and that an edit made on the item reaches nothing. A reader who believes
    otherwise will edit a copy and expect a run to obey it, so the copy says so
    where they meet it.
    """
    return "\n".join([
        f"l5 story {story_id}, as planned and committed.",
        "",
        f"This is a copy of the story artifact committed as {story_id}. The "
        "artifact in the repository is what runs: it is what the harness "
        "reads, what decides which files each stage may change, and what "
        "records who approved the work and when. An edit made here reaches "
        "nothing — change the artifact in the repository instead.",
        "",
        artifact,
    ])


def _kill_group(process: subprocess.Popen) -> None:
    """Kill the process group the command leads, not merely the command.

    The command is spawned in its own session, so a kill delivered to its group
    reaches the children it spawned. Killing the process alone would leave a
    command's own children running past this function's return, which is the
    whole reason the session is new.
    """
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except OSError:
        try:
            process.kill()
        except OSError:
            pass


def publish(key: str, story_id: str, document: str | None, config: dict,
            target_root: Path | None = None,
            status: str | None = None) -> Published:
    """Say something about the item `key` names, or say why nothing was said.

    Raises on nothing: every failure comes back as a result carrying its
    reason. The caller decides what a failure is worth, and in this harness it
    is worth one reported line — the commit, the push, the run and the
    completion this follows have already landed by the time this is invoked,
    and none of them is reconsidered on its answer.

    The question is one JSON document on stdin carrying the item's key and the
    story id, a `document` only where one was given and a `status` only where
    one was given. At least one of the two is always there: a call giving
    neither has nothing to say and is reported rather than invoking anything,
    in this module's own shape of returning a result carrying a reason. The
    signature keeps its order, so a caller that publishes a document reads
    exactly as it did before a status could be sent.

    The key goes into the question verbatim and into the environment as
    `L5_ITEM_KEY`, from the same value.

    Nothing reads the command's stdout. Zero means it was done; any other exit
    code means it was not, with a bounded tail of its stderr as the reason, and
    no code is read as a retry, because nothing retries.
    """
    if document is None and status is None:
        return _not_published(
            "the question carried neither a document nor a status, so there "
            "was nothing to say about that item and no command was invoked"
        )

    command = config.get(COMMAND_KEY)
    if not command:
        return _not_published(
            f"no {COMMAND_KEY} is configured, so there is no command to "
            "publish the story onto that item with"
        )

    timeout, problem = _bound(config)
    if problem:
        return _not_published(
            f"the configuration a publish runs under was refused: {problem}"
        )

    # Each half is carried only where a caller supplied one, and at least one
    # of the two is always there — a question with neither was refused above.
    # A status is a token this composes into a document and nothing more: no
    # branch here reads which one it is, and none ever should.
    question = {"key": key, "story_id": story_id}
    if document is not None:
        question["document"] = document
    if status is not None:
        question["status"] = status

    return invoke(command, timeout, question, target_root,
                  environment={KEY_ENVIRONMENT_VARIABLE: key})


def invoke(command: str, timeout: float, question: dict,
           target_root: Path | None = None, *,
           environment: dict[str, str] | None = None) -> Published:
    """Run one configured command with `question` on stdin, under `timeout`.

    The invocation both configured commands that say something to a tracker
    and read nothing back go through — the item-update command and the
    suite-pass command — so the split of the command line, the launch in a
    session of its own, the bound, the process-group kill, the bounded tail of
    stderr and the reading of the exit code are written once. Each caller reads
    its own key and bound and composes its own question; what an answer means
    is the same for both: zero was done, anything else was not, and no code is
    a retry. `environment` is added to the command's environment, from values
    the caller already holds.

    Raises on nothing, as `publish` does not.
    """
    try:
        argv = shlex.split(command)
    except ValueError as error:
        return _not_published(
            f"the command could not be launched: {command!r} cannot be read as "
            f"an argument list: {error}"
        )
    if not argv:
        return _not_published(
            f"the command could not be launched: {command!r} is an empty "
            "argument list"
        )

    child_environment = dict(os.environ)
    child_environment.update(environment or {})

    with tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(  # noqa: S603 - the command is the target's
                argv,
                stdin=subprocess.PIPE,
                # Not read: no reference is recorded and nothing is parsed, so
                # a command that printed a page publishes exactly as one that
                # printed nothing.
                stdout=subprocess.DEVNULL,
                stderr=err,
                cwd=str(target_root) if target_root is not None else None,
                env=child_environment,
                start_new_session=True,
            )
        except OSError as error:
            return _not_published(
                f"the command could not be launched: {command}: {error}"
            )

        payload = json.dumps(question, sort_keys=True).encode("utf-8")
        try:
            process.communicate(payload, timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_group(process)
            try:
                process.communicate()
            except Exception:  # noqa: BLE001 - the answer is already decided
                pass
            return _not_published(
                f"the command ran past its bound of {timeout} seconds and was "
                f"killed: {command}"
            )

        err.seek(0)
        stderr = err.read(ERROR_TAIL_LENGTH * 2).decode("utf-8", "replace")

    if process.returncode != 0:
        said = _tail(stderr)
        return _not_published(
            f"the command exited {process.returncode} and did not publish"
            + (f": {said}" if said else "")
        )

    return Published(published=True, reason="")
