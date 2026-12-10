"""Publishing a document onto the tracker item a story's brief names.

The item is the one the story was planned from, or — for a story planned from
typed request text — the one the harness filed for the story itself when its
plan was approved. When a brief is planned, the story artifact is written,
committed and pushed, and the tracker item the developer has been watching
still shows the brief and nothing about the plan approved from it. This is the seam that puts the plan
where the decision is read: the tracker's item job — the adapter the
`tracker` block names, run in this process, or a configured
`item_update_command` for a tracker no adapter covers — a JSON document as
the question, an exit code as the answer, and no harness knowledge of whether
the item's body was appended to, a comment added or a file written.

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
reaches this module is a document question and a status question. The document
question puts a plan's copy on its item, composed in one place,
`plan_approval.publish_copy`. It is asked by a plan's publish once its push
has landed — at the end of `l5-plan`, when `l5-run` approves a plan planning
left unapproved, and when `l5-run`, after a story's run has completed, records
the key of the brief the story filed for itself where it could not be recorded
at approval — and by `l5-reconcile --apply`, for an item lacking its story's
copy of a plan the remote holds, or of one this clone holds where the
repository has no remote. The status question is the coordinator's
status move, which a run calls at the moments it reports, `l5-plan` calls,
through `plan_approval`, when a session planned from a brief is about to start,
that same publish calls once its document question has been asked, and
`l5-reconcile --apply` calls for an item behind its story's record; no resume,
sweep or pre-flight check reaches it. Since story-235 the coordinator also runs
the suite-pass command through `invoke`, the one invocation below: that command
reads its own key and bound and composes its own question, and shares the
launch, the bound, the kill and the reading of the exit code rather than
carrying a copy of them. Nothing about the item-update command's question, key
or answer changed for it.

**One command, and one half per question.** The command takes a document or a
status, and a question carries exactly one of them: a publish carries the
document and nothing about status, and a status move carries the status and
publishes nothing. A question carrying both is refused here, as one carrying
neither is, and invokes nothing; each built-in adapter's item job refuses one
the same way. An approval that publishes a plan and moves its item to planned
asks two questions — the document, and then, whatever that answered, the
status through the coordinator's one status move — so a document that cannot
be published never takes the move down with it, and each outcome is reported
on its own. The
sibling work that moves an item's status as its story runs is about the same
item, and two scripts that must agree about one item are two scripts that can
disagree, which is why both halves share this command rather than a second key
and a second script.

**A plan too long for its item travels with a shortened copy.** Beside the full
projection a document question carries `shortened_projection`'s copy — the
same heading and statement, the description's opening paragraphs, and a
sentence naming the committed artifact's path and the revision its push landed
at — with that revision, that path and the address the push went to. Whoever
answers the question publishes the full projection where it fits on the item,
and otherwise the shortened one, with a link to the artifact at that revision
where the address names a repository. Each built-in adapter does so by the rule
`tracker_jobs` writes once, against the body limit its service states.

**The harness knows the moments and their order, and what each means is not
its business.** The tokens below are the words on the wire, named in the order
the work reaches them. No run reads a moment back from a tracker; only
`l5-reconcile` reads an item back, through an adapter's status read, which
answers its moment and which stories' copies it carries, and moves an item
only forward in that order. What a token means in a tracker —
an issue label, a project-board column, a row in a markdown table — stays the
adapter's or the invoked command's business, exactly as what a key means is.

**The key is opaque.** It is sent exactly as it was given and nothing here
resolves it, normalizes it, joins it against a root, checks that it exists or
decides anything from its form; a URL, a repository-relative document path and
a digest are all keys, and which of those a target's keys are is the invoked
command's business. It travels twice — in the document on stdin and in the
environment as `L5_ITEM_KEY` — taken from the same value, so the two cannot
disagree.

**The command's stdout is not read.** No reference is recorded, nothing is
parsed, and a command that printed nothing publishes exactly as one that
printed a page. The exit code is the whole of the answer: zero means the
question's one half was done and any other code means it was not, with the
exit code and a bounded tail of stderr carried back as the reason, which says
what the command said and claims nothing about what it did before it stopped.
**No exit code is read as a retry**, because nothing retries on its own: a
failure is reported and the run offer, the commit and the push it followed are
untouched. What a failure left undone is asked again only where a person runs
`l5-reconcile --apply`, which finds it by reading the item rather than from
any record of the failure.

This module **raises on nothing**. Nothing configured, a tracker block the
seam refuses, a command line that cannot be split, one that cannot be launched, one that exits non-zero and one that
runs past its bound each come back as a result carrying the reason, so the
caller decides what a failure is worth and this decides only what happened.
Nothing here prints: the wording a developer reads lives in the script.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import tracker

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
#: way — the outbox's own states are pending, landed and failed. The harness
#: knows these moments and the order the work reaches them in, and nothing
#: more: what one means in a tracker is the adapter's or the command's. No run
#: reads one back; `l5-reconcile` alone reads an item's moment back, beside the
#: stories whose copies it carries, and moves an item only forward in
#: `STATUSES`.

#: A planning session for the brief is about to start. Sent by `l5-plan` alone,
#: immediately before the session opens and only where the session was planned
#: from a brief — a resumed run sends none — and it refuses nothing: a move that
#: does not succeed is one printed line and planning goes on.
PLANNING = "planning"

#: The planning session's artifact has been committed and its push has landed.
#: An approval whose push did not land sends nothing, because the plan then
#: exists only in one clone; once the remote holds the plan, `l5-reconcile
#: --apply` is how the item reaches it. Where there is no remote an approval
#: sends nothing either, and `l5-reconcile --apply` is how the item reaches it
#: at any time.
PLANNED = "planned"

#: The run for that story has begun. Sent on a fresh run only — a resumed run
#: has already been announced, and a run reads nothing back to learn whether
#: the tracker moved the item on since; `l5-reconcile --apply` moves an item
#: still behind it.
IN_PROGRESS = "in_progress"

#: The run completed and its branch reached the remote, or no remote resolved,
#: so there is a branch to review. A completed run whose push did not land
#: withholds it, because the remote's branch then lacks the work or is not
#: known to hold it; once the branch is on the remote, `l5-reconcile --apply`
#: is how the item reaches it.
READY_TO_MERGE = "ready_to_merge"

#: Every token, in the order the work reaches them. Written once so a reader —
#: and a target's script — meets the whole vocabulary in one place, and read
#: by `l5-reconcile` as that order: it moves an item only toward a later token,
#: never back to an earlier one.
STATUSES = (PLANNING, PLANNED, IN_PROGRESS, READY_TO_MERGE)

#: How long the command may run when the target configures no bound. A real
#: duration rather than zero, for `sync_timeout_seconds`' reason: zero here
#: would be no bound at all, which is the failure a bound exists to prevent.
DEFAULT_TIMEOUT_SECONDS = 60.0

#: How much of a command's stderr is carried back in the reason it did not
#: publish, held by reference to the one bound in `tracker`. The last
#: `tracker.ERROR_READ_BYTES` bytes of the command's stderr are read, and the
#: reason carries their end, read back by `tracker.said_in_read` — so a
#: command that said more than that has its last words carried, the ones that
#: say why it stopped, opening with the cut mark, as the filed query's reason
#: does.
ERROR_TAIL_LENGTH = tracker.ERROR_TAIL_LENGTH


@dataclass(frozen=True)
class Published:
    """Whether the job answered that it did what the question asked, and why not.

    `published` is true only when the job ran and exited zero. `reason` is
    empty then and otherwise says what happened: that nothing was invoked and
    why, that the job could not be started, that it ran past its bound, or that
    it exited with a code, carrying that code and the job's own words. A reason
    claims nothing the answer did not say — a job that exited non-zero may have
    written something before it stopped — so a caller reports what actually
    happened rather than that nothing did.
    """

    published: bool = False
    reason: str = ""


def _not_published(reason: str) -> Published:
    """The one construction site for a question not answered as done.

    Every way a question goes unanswered funnels through here, so they cannot
    disagree about what such an answer looks like: not done, and a reason
    saying what happened.
    """
    return Published(published=False, reason=reason)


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
    return "\n".join([*_projection_head(story_id), "", artifact])


def _projection_head(story_id: str) -> list[str]:
    """The heading and the statement every copy of a plan opens with, the full
    one and the shortened one alike."""
    return [
        f"l5 story {story_id}, as planned and committed.",
        "",
        f"This is a copy of the story artifact committed as {story_id}. The "
        "artifact in the repository is what runs: it is what the harness "
        "reads, what decides which files each stage may change, and what "
        "records who approved the work and when. An edit made here reaches "
        "nothing — change the artifact in the repository instead.",
    ]


def shortened_projection(story_id: str, opening: list[str], path: str,
                         revision: str) -> str:
    """The copy published where the whole plan would not fit on its item.

    The same heading and statement `projection` opens with, then `opening` —
    the description's opening paragraphs, which the caller reads, so this
    module needs no reader of a story of its own — and a sentence naming the
    committed artifact's `path` and the `revision` its push landed at. Where
    the revision could not be read the sentence names the path alone. Whoever
    publishes it adds a link to the artifact at that revision where it knows
    the repository; this text carries none, because only the publisher knows
    where that repository is served.
    """
    where = f"{path} at revision {revision}" if revision else path
    return "\n".join([
        *_projection_head(story_id),
        "",
        *[line for paragraph in opening for line in (paragraph, "")],
        f"The whole plan is too long to copy onto this item, so this copy "
        f"carries its opening alone; the whole plan is committed as {where}.",
    ])


def publish(key: str, story_id: str, document: str | None, config: dict,
            target_root: Path | None = None,
            status: str | None = None, *,
            shortened: str | None = None, revision: str = "",
            path: str = "", push_address: str = "") -> Published:
    """Say one thing about the item `key` names, or say why nothing was said.

    Raises on nothing: every failure comes back as a result carrying its
    reason. The caller decides what a failure is worth, and in this harness it
    is worth one reported line — the commit, the push, the run and the
    completion this follows have already landed by the time this is invoked,
    and none of them is reconsidered on its answer.

    The question is one JSON document on stdin carrying the item's key and the
    story id, and exactly one of a `document` and a `status`. A call giving
    neither, and one giving both, is reported rather than invoking anything, in
    this module's own shape of returning a result carrying a reason: a document
    and a status travel in questions of their own, so a document that cannot be
    published never decides whether a status is sent.

    A document question also carries, where the caller gave them, the
    `shortened` copy `shortened_projection` composes, the `revision` the
    publishing tree's push landed at, the artifact's `path` in the repository
    and the `push_address` that push went to, so whoever answers can publish
    the shortened copy, linked to the artifact at that revision, where the
    whole would not fit on the item. A status question carries none of them.

    The key goes into the question verbatim and into the environment as
    `L5_ITEM_KEY`, from the same value.

    Nothing reads the command's stdout. Zero means the question's half was
    done; any other exit code means it was not, with that code and a bounded
    tail of the command's stderr as the reason, and no code is read as a retry,
    because nothing retries on its own.
    """
    if document is None and status is None:
        return _not_published(
            "the question carried neither a document nor a status, so there "
            "was nothing to say about that item and no command was invoked"
        )
    if document is not None and status is not None:
        return _not_published(
            "the question carried both a document and a status, and an item "
            "question carries one or the other, so no command was invoked"
        )

    # The bound is judged before whether anything is configured, so an
    # unusable bound is reported whether or not a command or adapter is.
    timeout, problem = _bound(config)
    if problem:
        return _not_published(
            f"the configuration a publish runs under was refused: {problem}"
        )

    carrier, problem = tracker.carrier(config, tracker.ITEM)
    if problem:
        return _not_published(
            f"the configuration a publish runs under was refused: {problem}"
        )
    if carrier is None:
        return _not_published(
            f"no tracker adapter and no {COMMAND_KEY} is configured, so there "
            "is nothing to publish the story onto that item with"
        )

    # Exactly one half is carried — a question with neither or both was
    # refused above. A status is a token this composes into a document and
    # nothing more: no branch here reads which one it is, and none ever should.
    question = {"key": key, "story_id": story_id}
    if document is not None:
        question["document"] = document
        for field, value in (("shortened", shortened), ("revision", revision),
                             ("path", path), ("push_address", push_address)):
            if value:
                question[field] = value
    else:
        question["status"] = status

    # A configured command is handed over as the command line it is, so a
    # command-configured target publishes exactly as before.
    if isinstance(carrier, tracker.Command):
        carrier = carrier.command
    return invoke(carrier, timeout, question, target_root,
                  environment={KEY_ENVIRONMENT_VARIABLE: key})


def invoke(command, timeout: float, question: dict,
           target_root: Path | None = None, *,
           environment: dict[str, str] | None = None) -> Published:
    """Hand `question` to one tracker job that reads nothing back, under `timeout`.

    The invocation both jobs that say something to a tracker and read nothing
    back go through — the item move and the suite pass — so the bounded tail
    of stderr and the reading of the exit code are written once. `command` is
    what the tracker seam chose: a carrier (the named adapter's job, run in
    this process, or a configured command), or a configured command line as
    text. A command is run by `tracker.run_command`, the one place a tracker
    command is split, launched and bounded: the question is written to its
    stdin first, its output is kept in anonymous temporary files, it is
    waited on as a process under the bound, and on expiry everything it
    started is stopped and it is reaped under that bound. Its stdout is kept
    and never read. Each caller reads its own key and bound and composes its
    own question; what an answer means is the same for both: zero was done,
    anything else was not, and no code is a retry. `environment` is added to
    the child's environment, from values the caller already holds.

    Raises on nothing, as `publish` does not.
    """
    carrier = tracker.Command(command) if isinstance(command, str) else command
    payload = json.dumps(question, sort_keys=True).encode("utf-8")
    run = carrier.run(
        payload,
        timeout,
        # Not read: no reference is recorded and nothing is parsed, so a
        # command that printed a page publishes exactly as one that printed
        # nothing.
        stdout_limit=0,
        stderr_limit=tracker.ERROR_READ_BYTES,
        cwd=str(target_root) if target_root is not None else None,
        env=tracker.environment(environment),
    )
    if run.launch_problem:
        return _not_published(run.launch_problem)
    if run.timed_out:
        return _not_published(
            f"the command ran past its bound of {timeout} seconds and was "
            f"killed: {carrier.describe()}"
        )
    if run.returncode != 0:
        # The code and the command's words, and nothing more: a command that
        # exited non-zero may have written something before it stopped, so
        # the reason claims nothing about what it did.
        said = tracker.said_in_read(run.stderr)
        return _not_published(
            f"the command exited {run.returncode}"
            + (f": {said}" if said else " and said nothing")
        )

    return Published(published=True, reason="")
