#!/usr/bin/env python3
"""Filing one brief a developer asked for, and the entry point that invokes it.

Briefs are written by several things and filed by few. The Inspector reads a
scope of code deliberately and enqueues what survives, through the inspection
module's own filing; everything else files through here. An assist session,
which the developer talks to, writes a brief and files it with this entry
point, and so does a planning session filing a gap its plan leaves; and when a
plan planned from typed request text is approved, the harness composes a brief
for the story itself from the plan and files it through `file_brief` here,
after which `own_brief` offers that one entry to the tracker at once — the
sending lives there rather than here, so this module still reaches no
transport of its own. This is the deterministic filing of one brief, so that
each of those briefs and an inspection's are the same artifact filed the same
way.

**It is the outbox rather than a directory of files, and that is the design.**
A second producer path writing files would have to rebuild everything the queue
already provides beside it — the dedupe identity, the idempotency key, the sync
transport, the landed/pending/failed record — and dedupe would never see those
briefs, so the Inspector would go on filing findings a developer had already
filed by hand. Enqueueing costs nothing extra and makes the two
indistinguishable downstream, which is right, because they are the same
artifact differing only in what noticed the work. A target that wants briefs as
local files gets them by configuring a files-in-source-control sync command and
filed-query command, which the filing design names as a first-class target
rather than a workaround; a GitHub or GitLab target names its built-in adapter
in its tracker block instead.

**Nothing here plans, and nothing here writes to the repository.** A filed
brief becomes a story through l5-plan's interview, and the mandate is conferred
when the developer approves the plan that interview writes, either at the end
of the interview or later when running the story offers it; this stamps no
mandate, writes nothing beneath the stories directory, marks no brief planned,
and changes the status of nothing already filed. What
it widens is what an assist agent may do — it writes, not to the repository,
but to a tracker outside it, through the tracker's sync job — and the
case for that is that a brief is inert: nothing executes one, nothing is
authorized by one, and a brief nobody wants costs a human reading it and
deciding no. The producer discipline the outbox already imposes is what keeps
an unwanted brief from being filed repeatedly.

**Every judgement is here and every word a developer reads is the entry
point's**, in the shape `brief_fetch` and `plan_commit` already take: the
functions below return what happened rather than printing it, and `main` turns
a result into lines and an exit status. Nothing raises out of the entry point:
every way of not filing is reported and turned into a status, so an assist
session can tell filed from not filed without reading prose.

**Dedupe is the two sources the Inspector already consults**, asked about this
brief's keys rather than about a scope: its own identity's key, and the key of
each identity it may already be filed under — under a name the list of kinds
records its kind as replacing, and under any kind the tracker's answer reports
for an item about its paths that the list does not account for. The filed
query asks a tracker what it holds against this brief's paths, and an item it
reports is this brief where one of those keys is one the item can be
recognised by (`filed_query.by_every_key`): its own, or one it is filed under,
since an adapter names an item by its address and no brief is filed under
that. The receipt
index, the local queue and the in-flight directory beneath it — where an entry
a sweep is filing sits until the filing is settled — are asked directly for
the entry each key would be written to, which is a file read apiece because a
key names its own file in each. An entry this harness holds that cannot be
judged, because the harness's own entry shape could not be loaded, refuses the
filing with a status naming the shape's file rather than filing over an entry
that may really be pending — in the queue or held by a sweep alike. Which
state that entry is in decides what it is evidence of: a landed entry means a
provider named what it holds and suppresses, and the outcome says so in the
one wording `outbox.ALREADY_FILED_LOCALLY_WORDING` declares, which names no
directory; a pending entry, in the queue or held by a sweep, is written down
here and not known to have landed on a tracker, though an earlier attempt may
already have made its item, which the entry then names, so it is reported as
already queued rather than already filed, its filing not having landed; a
failed one is terminal and suppresses
nothing, because it is a brief that reached nobody and suppressing on it would
lose the brief permanently with no signal. A query that could not answer costs
dedupe and costs nothing else — the brief is filed anyway and the developer is
told dedupe did not run, because losing dedupe is not a reason to lose the
brief. One whose answer left some of the brief's paths unchecked is used for
what it did report, and the developer is told which paths and why.

**Every outcome names the brief.** One the tracker holds is named by that
item's key and title; one this harness filed earlier, by the reference it
landed under; one waiting in the queue, by its key there, and by the item an
earlier attempt already made where there is one. One newly filed is named by
its title and the queue's key, and the report says that key is the queue's and
that the tracker gives the brief one of its own when it is sent. So a person,
or a plan recording which brief carries a gap, names it by the tracker's key
wherever one is known. A brief refused or lost is held nowhere, so it has no
key and is named by its title.

**A brief filed over a failed entry is said so.** Filing it writes a whole
pending entry at the key, which erases the failed entry's attempts and last
error — the only record of why filing that identity kept failing. So the
outcome carries whether the brief's own key was held failed before the
enqueue, by the key-level rule the inspection's mark uses, and the report
prints beneath the key that the brief was filed over a terminal failure and
that the failed entry's record was overwritten. It decides nothing: the brief
is filed either way.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

if __name__ == "__main__" and __package__ is None:  # pragma: no cover - launch
    # Run directly, this is the entry point an assist session invokes, and its
    # sibling modules are reached the way every entry point the harness ships
    # reaches them. Imported as a module, this does nothing: the caller's path
    # already holds this directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import filed_query  # noqa: E402
import harness_config  # noqa: E402
import launching  # noqa: E402
import outbox  # noqa: E402
import schema_validator  # noqa: E402
import story_brief  # noqa: E402
import tracker  # noqa: E402

#: The shape a brief is held to. One definition, injected into the prompts that
#: ask for a brief and read by the two paths that file one.
BRIEF_SCHEMA = "story-brief"

#: The harness this module ships with, resolved the way every entry point
#: resolves it, so the schemas and the workflow definitions a filing is judged
#: against are the ones beside this file.
HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The outcomes, one per way this can end. Each is named so that a developer
#: reading the result is told which of them decided it, and the three dedupe
#: outcomes are distinct because they are not the same evidence: a tracker
#: holds it, this harness filed it, or this harness has it written down and it
#: is not known to have landed on a tracker, though an earlier attempt may
#: already have made its item, which the entry then names.
FILED = "filed"
ALREADY_FILED = "already filed"
ALREADY_FILED_LOCALLY = "already filed by this harness"
ALREADY_QUEUED = "already queued"
MALFORMED = "malformed"
SHAPE_UNREADABLE = "the brief shape, or the list of kinds it is held to, could not be read"
UNKNOWN_WORKFLOW = "names a workflow the harness does not define"
LOST_BY_THE_QUEUE = "lost by the queue"
REPLACED_KIND = "names a kind the list records as replaced"
QUEUE_UNJUDGED = "the local queue's entries could not be judged"
BLOCKERS_REFUSED = "names what it waits on in a way that cannot be filed"


@dataclass(frozen=True)
class Outcome:
    """What happened to one brief, and which check decided it.

    `outcome` is one of the constants above and is the whole of the decision;
    `detail` says why in words a developer reads. `key` is set only where the
    brief reached the queue, because story-090's contract is that an enqueue
    answering with the empty string is the item having been lost rather than a
    key — so nothing here is named after one and nothing is reported as filed
    on one.

    `title` is what the brief is called: the tracker's title for an item it
    reported, the brief's own otherwise, and empty where the document names
    none. `tracker_key` is the tracker's own key for it wherever one is known:
    the item the filed query reported, the reference an earlier filing landed
    under, or the item an earlier attempt already made for an entry still
    waiting. It is empty where the tracker is not known to hold the brief.

    `dedupe_ran` is whether the filed query checked every one of the brief's
    paths, and is a statement about that query alone. The local queue is
    a subset that knows only what this machine filed, so reading it says
    nothing about a brief somebody else filed, and an answer nobody could get
    from the tracker is dedupe not having run whatever the queue said.
    `dedupe_answered` is whether the query answered at all, and `unchecked`
    says which paths it did not check and why, or that it checked none, and is
    empty where it checked them all. `dedupe_asked` is whether the question
    was reached at all, which is what
    keeps a brief refused above it from being reported as one whose dedupe
    failed — a check that never ran did not fail.

    `refiled_over_failure` is whether the local queue held the key this brief
    is enqueued under — its own identity's key, the one the enqueue writes —
    in the terminal failed state before the enqueue. The enqueue overwrites
    that entry whole, so its attempts and its last error do not survive the
    filing, and this is the only place a developer meets that fact. It decides
    nothing and is false on every outcome that did not reach the queue.
    """

    outcome: str
    detail: str = ""
    key: str = ""
    dedupe_asked: bool = False
    dedupe_ran: bool = False
    dedupe_reason: str = ""
    #: One sentence per kind the tracker reported for an item about the
    #: brief's paths that the list of kinds does not account for, saying how
    #: to record it. Empty where none was reported, so a status is then what
    #: it was before.
    unaccounted: tuple[str, ...] = ()
    refiled_over_failure: bool = False
    #: The key whose entry decided an already-filed-by-this-harness, an
    #: already-queued or a could-not-be-judged outcome — the brief's own or one
    #: of its other keys — so a caller that goes on to send or read that entry
    #: names the one this harness holds. Empty on every other outcome.
    held_under: str = ""
    title: str = ""
    tracker_key: str = ""
    dedupe_answered: bool = False
    unchecked: str = ""

    @property
    def filed(self) -> bool:
        """Whether this brief reached the queue."""
        return self.outcome == FILED


def read_brief(path: Path):
    """One brief document read off disk, or the reason there is none.

    Returns `(brief, problem)`. Reading is a judgement like the rest of them,
    so it lives here rather than in the entry point: a document that is not
    there, cannot be read, is not JSON, or is not an object is refused in the
    same shape a document that fails the schema is.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, f"there is no brief document at {path}"
    except OSError as error:
        return None, f"the brief document at {path} could not be read: {error}"
    try:
        document = json.loads(text)
    except ValueError as error:
        return None, f"the brief document at {path} is not JSON: {error}"
    if not isinstance(document, dict):
        return None, f"the brief document at {path} is not a JSON object"
    return document, ""


#: What this harness has already filed, for one key, derived in the one module
#: where the queue and the receipt index are defined. It moved there in
#: story-107 for the reason the Inspector's whole-directory index did: the
#: Inspector and this filing path ask one question, and asking it in two places
#: gives them two chances to disagree about which directory answers for which
#: state. The name this module already exposed resolves to the same object.
local_state = outbox.local_state


def _title_of(brief: dict) -> str:
    """What a brief calls itself, or "" where it names no title as text."""
    title = brief.get("title")
    return " ".join(title.split()) if isinstance(title, str) else ""


def _item_already_made(target_root: Path, key: str,
                       harness_root: Path | None) -> str:
    """The tracker item an earlier attempt already made for the entry waiting
    under `key`, or "" where the entry names none or could not be read."""
    held, _ = outbox.held_entries(target_root, harness_root)
    return next((outbox.waiting(one).reference for one in held
                 if one["key"] == key and one["state"] == outbox.PENDING), "")


def brief_refusal(brief: dict, config: dict, target_root: Path,
                  harness_root: Path | None = None) -> Outcome | None:
    """The checks a brief is held to before dedupe, or None where it passes.

    Its shape, held to the target's list of kinds; a kind the list records as
    replaced; and a workflow the harness defines. Each is decided from the
    brief alone and costs nothing, which is why they come first in
    `file_brief`, and they are exposed here so the plan-time check of a
    story's own brief holds it to exactly these rules rather than to a second
    statement of them. Raises on nothing: a refusal is an outcome naming the
    field that failed, and a shape or list that cannot be loaded is reported as
    that rather than as the brief being malformed.
    """
    # The brief's kind is held to the target's own list where it names one,
    # and to the harness's where it names none. A shape that cannot be loaded,
    # or a list of kinds that cannot — the harness's or the target's — is
    # reported as that, naming the file, and never as the brief being
    # malformed: nothing about the brief has been judged. Nothing falls back
    # to the harness's list in place of a target's.
    schema, unreadable = schema_validator.load_schema_or_reason(
        BRIEF_SCHEMA,
        harness_root,
        harness_config.brief_categories_file(target_root, config, harness_root),
    )
    if schema is None:
        return Outcome(SHAPE_UNREADABLE, unreadable)
    # A new brief names a current kind. One naming a name the list records as
    # replaced is refused naming the kind that replaced it, so what the
    # developer is told is what to write instead — the schema's refusal alone
    # would say only that the name is not allowed.
    kinds = story_brief.kind_list(
        harness_root,
        harness_config.brief_categories_file(
            target_root, config, harness_root))
    category = brief.get("category")
    if kinds is not None and isinstance(category, str) and category in kinds.replacing:
        return Outcome(
            REPLACED_KIND,
            f"the brief names the kind '{category}', which the list of kinds "
            f"records as replaced by '{kinds.replacing[category]}'; name "
            f"'{kinds.replacing[category]}' instead",
        )
    problems = schema_validator.validate(brief, schema)
    if problems:
        # Named by the field that failed rather than by the shape, so what the
        # developer is told is what to change.
        return Outcome(MALFORMED, problems[0])

    # The acceptable names are the definitions the harness holds, taken from
    # the one derivation that reports them rather than from a list restated
    # here, so a third workflow becomes filable by shipping a definition and
    # with no edit to this module. The refusal names them, so what the
    # developer is told is what to write instead.
    #
    # Asked here rather than through the fetch's own `workflow_problem`,
    # deliberately: the fetch is a plan-time input reached from the planning
    # entry point and from nothing else, and importing it here would make that
    # a property of a list of modules rather than of the whole import graph.
    # The derivation both spellings share is `harness_config.workflow_names`,
    # and that is the part that must not be written twice.
    defined = harness_config.workflow_names(harness_root)
    if brief.get("workflow") not in defined:
        listed = ", ".join(defined) if defined else "no workflow definitions"
        return Outcome(
            UNKNOWN_WORKFLOW,
            f"the brief names the workflow '{brief.get('workflow')}', which "
            f"the harness does not define; it defines: {listed}",
        )
    return None


def file_brief(brief: dict, config: dict, target_root: Path,
               harness_root: Path | None = None) -> Outcome:
    """File one brief, or say which check decided not to.

    The order is the order the checks cost something in. The schema and the
    workflow are decided from the brief alone and cost nothing — they are
    `brief_refusal`'s; the identity is derived once and is what both dedupe
    sources are asked about; the tracker is asked, then the local queue; and
    the enqueue is made once, for a brief that survived all of them.

    Raises on nothing. Every failure comes back as an outcome carrying its
    reason, so a failure to file is a status rather than a traceback. Every
    outcome names the brief, by the tracker's own key for it wherever one is
    known.
    """
    title = _title_of(brief)
    refused = brief_refusal(brief, config, target_root, harness_root)
    if refused is not None:
        return replace(refused, title=title)
    kinds = story_brief.kind_list(
        harness_root,
        harness_config.brief_categories_file(
            target_root, config, harness_root))

    # The identity is `story_brief`'s and the key is the outbox's: this path
    # hashes nothing and derives no digest of its own, which is what makes a
    # brief filed here and a finding the Inspector filed land on one key.
    identity = story_brief.identity(brief)
    key = outbox.identity_key(identity)

    # What the brief waits on is held to the one check the inspection's
    # filing shares, before anything is asked: an entry naming both or
    # neither of key and slug, or a slug naming no brief, more than one, this
    # brief itself or one already waiting on it, is refused, naming why.
    waits_on, blocked = story_brief.resolve_blockers(
        brief, key, target_root, harness_root)
    if blocked:
        return Outcome(BLOCKERS_REFUSED, blocked, title=title)

    paths = story_brief.bare_paths(brief)
    answer = filed_query.query(paths, config, target_root, harness_root)
    # The brief may already be filed under more than its own identity: under
    # a name the list records its kind as replacing, and under any kind the
    # answer reports for an item about its paths that the list does not
    # account for. Every key is asked about, each derived by the outbox, and
    # the unaccounted kinds are said with how to record them.
    unaccounted = story_brief.unaccounted_kinds(answer.items, kinds, paths)
    others = story_brief.identities(
        brief, story_brief.other_names(brief, kinds, answer.items))[1:]
    aliases = tuple(outbox.identity_key(one) for one in others)
    every = (key, *aliases)
    asked = {"dedupe_asked": True, "dedupe_ran": answer.whole,
             "dedupe_answered": answer.answered,
             "dedupe_reason": answer.reason,
             "unchecked": filed_query.unchecked_said(answer),
             "unaccounted": story_brief.unaccounted_report(unaccounted, kinds)}
    # What the answer reports is compared by every key its items are filed
    # under, as the inspections compare a finding.
    known = filed_query.by_every_key(answer.items)
    reported = next((known[one] for one in every if one in known), None)
    if reported is not None:
        return Outcome(ALREADY_FILED,
                       "the filed query already reported it against these "
                       "paths", title=reported.title or title,
                       tracker_key=reported.key, **asked)

    asked["title"] = title
    states = [local_state(target_root, one, harness_root) for one in every]
    if outbox.UNJUDGED in states:
        # Filing over an entry that could not be judged could file over one
        # that is really pending, so this refuses and names the shape's file.
        return Outcome(QUEUE_UNJUDGED, outbox.entry_shape_problem(harness_root),
                       held_under=every[states.index(outbox.UNJUDGED)], **asked)
    if outbox.LANDED in states:
        held = every[states.index(outbox.LANDED)]
        reference, _ = outbox.landed_reference(target_root, held, harness_root)
        return Outcome(ALREADY_FILED_LOCALLY,
                       outbox.ALREADY_FILED_LOCALLY_WORDING,
                       held_under=held, tracker_key=reference, **asked)
    if outbox.PENDING in states:
        held = every[states.index(outbox.PENDING)]
        made = _item_already_made(target_root, held, harness_root)
        return Outcome(ALREADY_QUEUED,
                       "the local queue holds it pending, so it is written "
                       "down here " + (
                           f"and waiting to be sent, though {outbox.ITEM_ALREADY_MADE} "
                           "an item for it on the tracker" if made else
                           "and no tracker is known to have it yet"),
                       held_under=held, tracker_key=made, **asked)
    # A key the queue holds *failed* reaches here deliberately and is filed: a
    # failed entry is terminal, no later sync will file it, and suppressing on
    # it would lose the brief permanently with no signal. It is replaced at the
    # same key by the pending entry written below, which is the brief getting
    # another chance rather than a duplicate, since the key is derived from the
    # identity alone. Whether its own key was held failed is read here, before
    # the enqueue overwrites it: the key the enqueue writes is the brief's own,
    # so that is the one the mark is about, as the inspection's mark is.
    refiled = states[0] == outbox.FAILED

    written = outbox.enqueue(outbox.queue_dir(target_root),
                             story_brief.payload(brief), identity,
                             aliases=aliases, waits_on=waits_on)
    if not written:
        return Outcome(LOST_BY_THE_QUEUE,
                       "the queue dropped the item, so nothing was filed",
                       **asked)
    return Outcome(FILED, "", key=written, refiled_over_failure=refiled,
                   **asked)


# --------------------------------------------------------------------------
# The entry point an assist session invokes
# --------------------------------------------------------------------------


#: What a brief the tracker has not been sent is told of its key there.
KEY_STILL_TO_COME = "the tracker gives the brief a key of its own when it is sent"


def named(outcome: Outcome) -> list[str]:
    """What names the brief an outcome is about, a line to each fact.

    Its title, with the tracker's own key for it where the tracker is known
    to hold it. Then the queue's key, said to be the queue's, for a brief the
    queue holds — except that the key a filing reached the queue under is
    already on the line above, so a filed brief's is only said to be the
    queue's — and for one this harness filed where no key of the tracker's
    could be read. A brief refused or lost is held nowhere and is named by its
    title alone, and a document naming no title names nothing.
    """
    title = f': "{outcome.title}"' if outcome.title else ""
    said = []
    if outcome.tracker_key:
        said.append(f"the brief is {outcome.tracker_key} on the tracker{title}")
    elif title:
        said.append(f"the brief{title}")
    if outcome.filed:
        said.append(f"that key is the local queue's; {KEY_STILL_TO_COME}")
    elif outcome.held_under and (outcome.outcome != ALREADY_FILED_LOCALLY
                                 or not outcome.tracker_key):
        coming = (f"; {KEY_STILL_TO_COME}"
                  if outcome.outcome == ALREADY_QUEUED and not outcome.tracker_key
                  else "")
        said.append(f"the local queue's key for it is {outcome.held_under}{coming}")
    return said


def report(outcome: Outcome) -> int:
    """Say what happened, and answer with the status that says it too.

    Zero when a brief was enqueued and non-zero when nothing was, so a session
    can tell the two apart without reading these words. A drop is reported as a
    drop and never as a key.
    """
    if outcome.filed:
        print(f"filed under key {outcome.key}")
        if outcome.refiled_over_failure:
            print("  filed over a terminal failure: the local queue held this "
                  "key failed, and this filing overwrote that entry's "
                  "attempts and last error")
    else:
        print(f"nothing was filed: {outcome.outcome}")
        if outcome.detail:
            print(f"  {outcome.detail}")
    for said in named(outcome):
        print(f"  {said}")

    # Said only where the question was reached: a brief refused above dedupe
    # did not have a dedupe that failed, and saying so would name a check that
    # never ran as the reason.
    if outcome.dedupe_asked:
        if outcome.dedupe_ran:
            print("  dedupe ran: the filed query answered")
        elif outcome.dedupe_answered:
            print(f"  dedupe ran in part: {outcome.unchecked}")
            if outcome.filed:
                print("      the brief was filed anyway, and one like it may "
                      "already be filed against a path not checked")
        else:
            said = outcome.unchecked or outcome.dedupe_reason
            print("  dedupe did NOT run: the filed query could not answer"
                  + (f": {said}" if said else ""))
            if outcome.filed:
                # Said only where it is true. Losing dedupe is not a reason to
                # lose the brief, so a query that could not answer costs
                # dedupe and costs nothing else.
                print("      the brief was filed anyway rather than refused")
    for said in outcome.unaccounted:
        print(f"  {said}")

    if outcome.filed:
        print("nothing has reached a tracker: a brief is filed into the "
              "outbox, which is drained by l5-sync or by the sweeps a run "
              "makes")
    return 0 if outcome.filed else 1


def main(argv=None) -> int:
    """Read one brief document and file it, holding no decision of its own."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 1 or arguments[0].startswith("-"):
        print("usage: brief_filing.py <brief-document>", file=sys.stderr)
        return 1

    target_root = harness_config.find_target_root(Path.cwd())
    config = harness_config.load_config(target_root)
    # A tracker the configuration reaches in a way the harness cannot use is
    # refused before any work: the dedupe question and the filing would each
    # do nothing for a reason the session was never shown.
    tracker_problems = tracker.problems(config)
    if tracker_problems:
        print(tracker.refusal_text(target_root, tracker_problems),
              file=sys.stderr)
        return 1

    brief, problem = read_brief(Path(arguments[0]))
    if brief is None:
        return report(Outcome(MALFORMED, problem))

    return report(file_brief(brief, config, target_root, HARNESS_ROOT))


if __name__ == "__main__":
    launching.startup()
    sys.exit(main())
