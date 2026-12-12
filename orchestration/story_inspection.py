"""Inspecting what a story changed, within the run that changed it.

The Inspector is a capability a developer invokes. This module makes it
standing: a run inspects what its story touched, so nobody has to remember to
ask. A run makes one of two inspections. Where the workflow declares an
inspection — on the stage that judges the work, as every shipped workflow
does — it is made before that stage on every attempt, and what it finds about
the story's own change is handed to that stage. Where the workflow declares
none, it is made once, after the story completes. Every record either writes
says which it was, in the `position` field beside `mode`, whose spellings are
`inspection.POSITION_PRE_STAGE` and `inspection.POSITION_POST_STORY`.

**It adds no judgement.** What a good finding is stays in `prompts/inspector.md`
and the dedupe, the validation, the identity, the brief cap and the filing stay
in `orchestration/inspection.py`. What is here is the run integration: which
files a story's change puts in scope, the file cap that bounds them, the one
invocation, the record and the commit that makes the record durable.

**It may never block, delay or refuse a run.** That is the queue sweep's rule,
inherited for the sweep's reason: a mechanism whose whole purpose is to be
helpful must not become the thing that stops the work. It is expressed the way
the queue's own sweep seam expresses it, as a total function — no return value, no
exception out of any path, and no parameter by which a caller could be told to
stop — so a later reader cannot make it consistent with the refusing pre-flights
around it and delete the guarantee by accident. A configuration it cannot obey
is *named in the record* rather than refused, because a total function has no
way to refuse and inventing one would be inventing the block.

**The scope is the files the run changed plus their siblings.** Changed files
alone cannot reveal duplication or a parity gap, because both live in the file
the story did not change; the containing directories in full re-inspect a
subsystem on every story that touches it, one level and never recursively. The
expansion is computed here, before any agent is invoked, so it is testable and
its cost is known in advance — which is also why the cap is applied to a list
this module built rather than to whatever an invocation happened to read.

**It says it has started, and then says what it did in two sizes.** The
announcement is written before the invocation is made, in the idiom the suite
reruns use, because in either position the inspection runs outside every
stage — before the judging stage's start line, or after the run has declared
itself complete — and a silence there reads as a hang. What it did is then one
line a person can take in — the counts, the drop reasons and the dedupe
verdict — with the paths it did not read appended to the run's own log under
the configured logs directory, in a block naming which inspection wrote it and,
before the judging stage, which attempt. The summary names that log only where
the names were written there; where the write failed it gives the counts and
says why the names are not recoverable. Nothing bounds how many names go into
that log, because a bound there would be the silent drop the naming exists
against; what bounds them is the file cap the summary reports.

**What it cost is recorded twice, and neither recording enforces anything.**
The figure the invocation reported goes into the cross-run inspection log
beside the mode, the position, the scope size and the three counts, so one
read of one file answers what inspection has cost; and it is appended to that
run's own cost.json beside the stage invocations, because the inspection is
part of that run's life. The inspection before the judging stage spends during
the run, once per attempt, and once more for the same attempt each time a run
that paused at, or is resumed at, the stage the inspection precedes is resumed,
and is recorded against the entry and the attempt it inspected; the inspection
after a completed story spends after the completion
commit and is recorded at attempt 0, being an attempt at nothing. Neither is
ever added to `state.entry_cost_usd`, the live allowance `max_run_cost_usd` is
compared against, and the reason holds for both: the allowance is what the
run's stages spend doing the story's work, and an inspection is a review of
that work which supplies evidence and never decides anything a run routes on,
so charging it there would let reviewing the work stop the work. What bounds
the spend the ceiling does not see is the inspection's own: each invocation
runs under `inspect_max_cost_usd`, an inspection makes one invocation and at
most one retry, and a run makes one inspection per attempt, plus one more for
the same attempt each time a run that paused at, or is resumed at, the stage
the inspection precedes is resumed — so a run's recorded spend can pass the
run ceiling by more than one stage allowance. The
figure is carried and never computed — nothing here reads an agent log back —
and an invocation that reported no cost records that it reported none rather
than recording a zero that would corrupt an average taken over the corpus
later.

**The record is committed.** The run directory is gitignored and reaches no
clone, and the tracked cross-run logs are deliberately summaries, so an
inspection reporting only into events.log would leave no evidence that any
inspection had ever run. The commit stages the record paths *by name* and never
with `git add -A`, so a file the inspection agent changed elsewhere in the
repository is left in the working tree rather than folded into a commit this
module made.

**Every finding a run makes is followed until the run ends, and read in one
place.** The pre-stage inspection hands the findings about the story's own
change to the stage that judges it, and the verdict names what it acted on by
slug. Where every finding of the run stands is read by `where_findings_stand`,
over every inspection the run made — each attempt of each entry and each
inspection a pause set aside — and every reader takes it from there: the
filing at completion, the completion report, the judgement log, the
accounting after a verdict and the list the verifier is handed. What a run
decides about a finding an inspection made is recorded with that inspection
for the rest of the run, or until a later inspection finds the same one
again, whatever retry, pause or resume came between; one the checking stage
raised itself is followed in the record of the attempt whose verdict last
dealt with it. The latest verdict to say something of a finding decides what
became of it, by one rule applied on every verdict: a finding a verdict names
in an accepted entry is acted on even where an earlier verdict left it, a
finding a verdict declines by name is left with that verdict's words even
where an earlier verdict acted on it, a refusal, a spent allowance, a
rejected decision or an unanswered postponed repair leaves it, and a verdict
that says nothing of a finding settles nothing — a drop included, which
stands until a later verdict says something else, however often the finding
is found again. A finding found again goes on from what was decided before,
with its drop, its reason and what is still owed of its fix, until a verdict
says something of it; one found again after it was repaired, or said to be
already fixed, stands anew. Every event of the accounting says how many were
acted on and how many were left, and names every later move.

**A fix counts as made only once every part of it is started.** One part is
one file and the kind of fix asked for in it, so a verdict asking for the
code and the wording of one file to change asks for two. Every part a verdict
asks for is owed until the stage that makes it starts, whatever a later
verdict asks for and whatever kept it from being made: a refusal, a spent
allowance, a wait for the next round, a stage a resume or a retry entered
past, or a repair put back. The accounting records each part under the fixes
not started, `record_started_fixes` strikes a part off once its stage has
passed the run ceiling check, and `record_fixes_taken_back` puts back the
parts a stage that was then refused had struck off, and no others. The notes
of the fixes to start, one for each stage that makes any, on a pass and on a
retry alike, are kept on the run's state, so a stop does not lose one. A
finding with a part never made reads as left, and its brief says which part
is still to be made.

**The verifier can settle a finding without filing it.** Beside a decline,
which leaves a finding to be filed, and a drop, by one of two explicit fields
carrying words — as too small to be worth either cheap route, or as wrong on
the evidence — a declined entry can say a finding is already fixed, or the
same problem as another finding; neither files a brief, and an answer the run
cannot use leaves the finding to be filed, with a note that the answer could
not be read. A verdict may also name a finding only to leave it, in the
declined entry itself: it is one of the checking stage's own from then on,
under the same rule. A decline may restate the finding in the verification's
own words; a drop field or a restatement present without words does nothing
but be reported. Which findings were dropped, and on which ground, is derived
once, by `dropped_findings`, for the accounting, its line and the filing
alike.

**What the verification made of a finding outlives the run.** Every brief
filed for a finding a verification of the run was given closes with what that
verification made of it, worded by `judgement_passage`, and carries its
restatement where the latest declining verdict gave one; a finding about a
file beside the change was examined by no reviewer and is filed exactly as
the Inspector wrote it. At completion `keep_judgements` appends one record
per finding the run's verifications left to the judgement log the cross-run
history declares, so the completion commit carries what the verification
said after the run directory holding its accounting is deleted.

**Nothing an inspection finds during a run reaches the queue until the run
completes.** A run of several attempts inspects once per attempt, and a
second time within one attempt only where a paused run that paused at, or is
resumed at, the stage the inspection precedes is continued before the
attempt's first verdict, the earlier reading being set aside — a pause after
that verdict keeps the reading and every decision made on it; and a
defect re-found on a later attempt is the Inspector's second reading of it —
under a slug, a category and a path set rephrased the way a title is — so a
brief filed per attempt was filed once per attempt under keys nothing could
match. The pre-stage inspection therefore writes the findings that are not
about the change to a held artifact beside its findings record instead of
filing them, the accounting after the verdict files nothing, and when the run
completes `file_at_completion` files, through the one filing call, between
the completion commit and the sweep so the same sweep drains them, every
finding the one reading says is still to be sent on, whichever inspection of
the run found it: once, in the words of the newest inspection that found it
and whose record still holds them. A slug names one finding for the whole
run, and a slug an inspection reuses for a finding sharing no file with the
one the run follows under it is settled when the report is read: to the name
the run already numbered from that slug for a finding it does share a file
with, or else to a new number, so two defects are never filed as one and a
renamed one found again keeps its name. One problem two inspections found
under two slugs is filed once where the verifier, shown both, says they are
one, and twice where it says nothing — a duplicate a person closes rather
than a problem nobody hears of. A run that escalates and is abandoned files
none of what it held.
"""
from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import atomic_write
import git_process
import harness_config
import inspection
import run_display
import story_brief
import tracker

#: The maximum number of files one inspection may take into scope after the
#: expansion below, whichever of the two a run makes — the one before the
#: judging stage or the one after a completed story. Its absence is the cap
#: below, both positions alike, and `SWITCHED_OFF` switches the whole
#: mechanism off. The key keeps the name it was given when the inspection
#: after a completed story was the only one.
MAX_FILES_KEY = "inspect_after_story_max_files"

#: The cap a run inspects under where its target sets no `MAX_FILES_KEY`.
#: Absence once meant no inspection at all, and that was reversed on purpose:
#: a repository that has written nothing has not chosen to go without
#: inspection, it was never told the inspection exists. Declared once, here,
#: so every repository already set up reaches it with no edit, and so
#: whatever states the figure — `l5-init`'s list of what is left to fill in
#: among them — reads it from here.
DEFAULT_MAX_FILES = 60

#: The value of `MAX_FILES_KEY` that switches the inspection off on purpose:
#: no invocation, nothing filed, and, where the workflow declares an
#: inspection, a findings record saying it is switched off. It is not a
#: problem, so it is told apart from a value that is not a usable cap.
SWITCHED_OFF = 0

#: What the findings record a judging stage is handed says where the
#: inspection is switched off: a statement of a choice, worded apart from the
#: problem `max_files` names for a value that is not a usable cap, so the
#: stage and a reader of the record can tell the two apart.
SWITCHED_OFF_REASON = (
    f"{MAX_FILES_KEY} is {SWITCHED_OFF}, which switches the inspection off, "
    "so no inspection was made"
)

#: The kind the record is appended under, and which mode this producer is.
#: Which cross-run log the kind reaches — one, and only the one whose
#: declaration names it — is the cross-run history declaration's to say rather
#: than this module's, so no log filename is written here. Both names are
#: `inspection`'s, reached through here rather than respelled, so this mode's
#: record and the broad mode's are one vocabulary: a reader querying the log
#: for either is querying for the value both producers write.
INSPECTION_EVENT = inspection.INSPECTION_EVENT
MODE = inspection.MODE_NARROW

#: The kind the accounting after a verdict is appended under: the first
#: verdict's split, each later verdict's amendment, and the amendment the
#: record of undone repairs makes when it moves a finding — every line that
#: says what an attempt's decisions record now holds. It is a second record
#: about one attempt's inspection rather than a second inspection, so it has a
#: kind of its own: a reader counting `INSPECTION_EVENT` lines counts
#: inspections, and this line says what became of what one of them routed.
#: The record of started fixes moves no finding between the counts and writes
#: none. Which cross-run log it reaches is the declaration's to say, as above.
ACCOUNTING_EVENT = "inspection-accounted"

#: The kind the filing a run makes at completion is appended under: the one
#: moment anything an inspection found during the run reaches the queue. It is
#: neither an inspection nor an accounting of one, so a reader counting either
#: does not count it; which cross-run log it reaches is the declaration's to
#: say, as above.
FILED_EVENT = "inspection-filed"

#: What an inspection's cost is recorded as in that run's cost.json. The stage
#: name says what the invocation was rather than naming a stage the workflow
#: declares, and is the same for both inspections. The attempt differs: the
#: inspection before the judging stage spends during the run and is recorded at
#: the attempt it inspected, beside the entry index, because a resume restarts
#: attempts at 1 and the pair is what attributes the entry to that attempt; the
#: inspection after a completed story is an attempt at nothing and is recorded
#: at COST_ATTEMPT. Neither is charged to the allowance the run ceiling reads —
#: see `record_cost` for why, and for what bounds that spend instead.
COST_STAGE = "inspection"
COST_ATTEMPT = 0

#: What a finding about a declared architecture document is, said once and
#: carried by both framings below. A document the story changed may be among
#: the files listed, and it is inspected as a document: the sentence says what
#: counts and, so a large document in scope does not become a brief per
#: paragraph, what does not. A section the document marks planned, in the
#: terms of the section-status partial the Inspector's prompt carries, is
#: intent rather than a description of the code, so its describing behaviour
#: the code does not have is not a finding. It stays one line: the fixture
#: template reads each field from one line.
DOCUMENT_FRAMING = (
    "An architecture document the target declares and the story changed may "
    "be among the files listed. A finding about it is a claim the document "
    "contradicts elsewhere in itself, a claim the code contradicts in a "
    "section the document does not mark planned, or a fact the document "
    "states more than once. A section the document marks planned states what "
    "the harness is designed to do rather than what the code does, so "
    "describing behaviour the code does not have is not a finding there; a "
    "paragraph you would have worded differently is not a finding either."
)

#: The question this mode asks, supplied from here because it is this caller's
#: question. Broad mode's is `inspection.BROAD_FRAMING` and is supplied from
#: there for the same reason.
POST_STORY_FRAMING = (
    "A story has just completed and its work is committed. Ask whether that "
    "change left a defect: whether what it added is wrong, whether it agrees "
    "with the files beside it that it did not change, and whether anything it "
    "touched now contradicts something it did not. The files the story changed "
    "are listed first below and the files beside them follow; the change is "
    "your subject and its neighbours are the evidence you judge it against. "
    + DOCUMENT_FRAMING
)

#: What a brief filed from here carries as its provenance. Payload and never
#: identity, so a finding this mode files and the same finding an l5-inspect
#: run rediscovers land on one key.
ORIGIN = "the change made by {story_id}"

#: The question the pre-stage mode asks. It is the post-story question read
#: forward rather than back: the change is committed to the working tree rather
#: than to the branch, and the stage that reads the answer is still able to act
#: on it.
PRE_STAGE_FRAMING = (
    "A story's work is in the working tree and is about to be judged. Ask "
    "whether that change left a defect: whether what it added is wrong, "
    "whether it agrees with the files beside it that it did not change, and "
    "whether anything it touched now contradicts something it did not. The "
    "files the story changed are listed first below and the files beside them "
    "follow; the change is your subject and its neighbours are the evidence "
    "you judge it against. "
    + DOCUMENT_FRAMING
)

#: The subject the record commit carries. It leads with the harness rather
#: than with the story id and carries no COMPLETION_COMMIT_MARKER, so it
#: matches neither the completion shape `completion_commits` reads nor the
#: escalation shape `_head_escalated` reads nor the pause shape beside it.
COMMIT_SUBJECT = "l5 recorded a post-story inspection of {story_id}"

#: The subject the commit of the completion filing's record carries, on the
#: same terms: it is not the post-story inspection's subject, because a run
#: under a workflow declaring an inspection makes no post-story inspection and
#: a reader searching a branch for one must not find this instead.
FILED_COMMIT_SUBJECT = (
    "l5 recorded the briefs filed at the completion of {story_id}"
)

#: The drop reasons that name something other than a finding the invocation
#: produced. Declared in the inspection module beside the drop vocabulary it
#: names, and only named here: the count rule is `inspection.counts`, which the
#: broad record and both run-time records share, so this module holds no
#: derivation of its own.
NOT_A_FINDING = inspection.NOT_A_FINDING


# --------------------------------------------------------------------------
# The bound
# --------------------------------------------------------------------------


def max_files(config: dict):
    """How many files one inspection may take into scope, or why it will not.

    Returns `(cap, problem)`. An *absent* key is `DEFAULT_MAX_FILES`: a target
    that wrote nothing is inspected at the declared default. `SWITCHED_OFF` is
    `(None, "")`, neither a cap nor a problem: the mechanism is off on
    purpose, and the caller reports it only where a stage is waiting to be
    told why it was handed nothing. Any other value that is not a positive
    integer, an empty one included, is a problem, and the problem is named in
    the record rather than refusing anything — a total function cannot refuse,
    and obeying a default in place of a bound the target got wrong would obey
    a number nobody wrote.
    """
    declared = config.get(MAX_FILES_KEY)
    if declared is None:
        return DEFAULT_MAX_FILES, ""
    try:
        cap = int(str(declared))
    except (TypeError, ValueError):
        cap = None
    if cap == SWITCHED_OFF:
        return None, ""
    if cap is None or cap <= 0:
        # Worded for whichever inspection reads it: the line it lands on is
        # headed by that inspection's own label, and the key bounds both.
        return None, (
            f"{MAX_FILES_KEY}: {declared!r} is not a positive integer, so no "
            "inspection was made"
        )
    return cap, ""


#: The settings bounding what one Inspector invocation may spend, how many
#: briefs one whole inspection may file, and the lowest severity it files.
#: Declared in the inspection module beside the rest of an invocation's
#: bounds, and reached through here so a module outside the two that may reach
#: the inspection module — `l5-init`, which states these bounds in its list of
#: what is left to fill in and in the configuration it writes — names them
#: without importing that module or respelling the keys.
MAX_COST_KEY = inspection.MAX_COST_KEY
MAX_FINDINGS_KEY = inspection.MAX_FINDINGS_KEY
MIN_SEVERITY_KEY = inspection.MIN_SEVERITY_KEY


def _bound(config: dict, name: str):
    """`(value, problem)`: the bound called `name` of the ones
    `inspection.bounds` resolves for `config`, or, where they are refused,
    the problem a run records, which makes no inspection.
    """
    bound, problem = inspection.bounds(config)
    if bound is None:
        return None, problem
    return getattr(bound, name), ""


def allowance(config: dict):
    """What one inspection invocation may spend under `config`, or why none
    is resolved.

    Returns `(max_cost_usd, problem)`, taken from `inspection.bounds`, the one
    resolution of an invocation's bounds, which both of a run's inspections
    obey. So whatever states the figure for a repository — `l5-init`'s list
    of what is left to fill in among them — states the amount an inspection
    is held to there, and resolves it nowhere else. Where the bounds are
    refused, this setting or another of them unusable, there is no amount and
    the problem is the one a run records, which makes no inspection.
    """
    return _bound(config, "max_cost_usd")


def findings_limit(config: dict):
    """How many briefs one whole inspection may file under `config`, or why
    none is resolved.

    Returns `(max_findings, problem)` from `inspection.bounds`, on
    `allowance`'s terms, so whatever states the figure — the configuration
    `l5-init` writes among them — states the limit an inspection is held to.
    """
    return _bound(config, "max_findings")


def severity_floor(config: dict):
    """The lowest severity an inspection files under `config`, or why none is
    resolved.

    Returns `(min_severity, problem)` from `inspection.bounds`, on
    `allowance`'s terms.
    """
    return _bound(config, "min_severity")


def severity_scale() -> tuple[int, int]:
    """The lowest and the highest severity the scale defines, as the
    inspection module declares them when this is asked, so a figure stating
    an end of the scale reads it from that declaration.
    """
    lowest, highest = inspection.MIN_SEVERITY_RANGE
    return lowest, highest


def filed_query_defaults() -> dict:
    """The bounds the filed query declares for a target that sets neither,
    by the setting each is the default of: how long one question may take,
    and how many items one answer may carry.

    The inspection's dedupe question is asked under them, and the inspection
    is the declared caller reached here: only the callers the suite declares
    may import the filed query, so a module outside them — `l5-init`, which
    states these defaults in the configuration it writes — reads them here,
    from the declarations as they stand when this is asked.
    """
    declared = inspection.filed_query
    return {declared.TIMEOUT_KEY: declared.DEFAULT_TIMEOUT_SECONDS,
            declared.MAX_ITEMS_KEY: declared.DEFAULT_MAX_ITEMS}


# --------------------------------------------------------------------------
# The expansion
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Expansion:
    """The files one inspection covers, and what was left out of them.

    `changed` is what the run's own stages recorded, in scope and still held by
    the target tree — a file the story created counts whether or not anything
    has staged it, and a path the tree no longer holds does not.
    `siblings` is what the tree holds directly beside those files. They are kept
    apart rather than merged because the cap trims the second before the first.
    `excluded` names every path that was dropped and why, so a scope that is
    smaller than a reader expects says so rather than reading as a repository
    with nothing beside the change.
    """

    changed: tuple[str, ...] = ()
    siblings: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()

    @property
    def paths(self) -> tuple[str, ...]:
        """Everything in scope, changed files before the files beside them."""
        return self.changed + self.siblings


def _held(target_root: Path) -> tuple[str, ...]:
    """Every path the target tree holds, as repository-relative paths.

    The listing is `--cached --others --exclude-standard`, which is the
    tracked-plus-untracked set the coordinator's own tree comparison already
    uses, filtered to the paths that are actually on disk. Asking the index
    instead — `git ls-files` alone — answers correctly only for a caller that
    runs below a commit of the work: `inspect_after_story` does, and
    `inspect_before_stage` runs in the opposite condition, from the stage loop
    with nothing having staged the tree, where every file the story created is
    untracked. One listing serves both, because after the completion commit the
    cached half already covers everything the post-story caller sees and the
    others half adds nothing to it.

    The existence filter is what keeps a deletion out of the scope: an index
    entry whose file has been removed from the working tree is a path there is
    nothing at to read, and it is excluded on exactly the terms a committed
    deletion is.

    Run with a fixed argument list through `git_process`, the one helper that
    starts git for the harness, as `inspection._tracked` is. A repository git
    cannot answer for holds nothing here rather than raising: this module may
    not raise, and an inspection is not the place to discover a broken
    checkout.
    """
    argv = [
        "git", "-C", str(target_root), "ls-files",
        "--cached", "--others", "--exclude-standard", "-z",
    ]
    try:
        completed = git_process.run(argv)
    except OSError:
        return ()
    if completed.returncode != 0:
        return ()
    root = Path(target_root)
    held: list[str] = []
    for one in completed.stdout.split("\0"):
        if not one:
            continue
        try:
            if (root / one).exists():
                held.append(one)
        except OSError:
            continue
    return tuple(held)


def containing_directory(path: str) -> str:
    """The directory a repository-relative path sits directly in.

    "" for a path at the repository root, which is the same value the listing
    gives such a path, so the two compare without a special case.
    """
    head, separator, _ = path.rpartition("/")
    return head if separator else ""


def scope_prefixes(config: dict) -> tuple[str, ...]:
    """The directory prefixes an inspection's scope is bounded to.

    Where the target declares `source_dirs`, those plus `tests_dir`, which is
    the same pair broad mode covers. A target that declares no `source_dirs`
    is bounded to its whole working tree, whatever `tests_dir` says — the
    reading `inspection.scopes` takes, where an unset `source_dirs` is the
    whole tracked tree. Bounding such a target to `tests_dir` alone would
    record a story that changed only source as having changed nothing in an
    inspected scope, and every target `l5-init` sets up declares `tests_dir`.
    The blocked paths stay out either way: `expansion` excludes them after
    this.

    These are the *prefix* half of the scope and not the whole of it: the
    documents the target declares under `architecture_docs` are in scope too,
    as exact paths rather than prefixes, through `declared_documents` beside
    this. They are kept apart because a prefix pulls a directory in and a
    document pulls in itself alone.
    """
    sources = tuple(
        one for one in (_prefix(entry) for entry in
                        config.get(inspection.SOURCE_DIRS_KEY) or [])
        if one
    )
    if not sources:
        return ("",)
    tests_dir = _prefix(config.get(inspection.TESTS_DIR_KEY) or "")
    return sources + ((tests_dir,) if tests_dir else ())


def declared_documents(config: dict) -> tuple[str, ...]:
    """The architecture documents the target declares, as exact paths.

    Each entry of `architecture_docs` is in scope as itself and nothing more:
    a changed declared document is kept in the changed set, and declaring it
    pulls in the document alone — the document is inspected as a declared
    document, not reclassified as source, so its declaration does not pull its
    directory in. A file beside it is a sibling only where that file is in
    scope on its own account: itself declared, or under a prefix
    `scope_prefixes` answers. Where no `source_dirs` is declared that prefix
    is the whole tree, so every file beside a changed document outside the
    blocked paths is a sibling, as in every repository `l5-init` sets up. A
    target declaring
    none computes exactly the scope it computed before the documents were in
    it. The key is fetched under the same literal name every other reader and
    the declared-keys scan use; each entry is matched as one exact path, and
    no directory convention is applied to it here.
    """
    declared = config.get("architecture_docs") or []
    return tuple(
        one for one in (str(entry).strip() for entry in declared) if one
    )


def _prefix(path: str) -> str:
    """One scope key as a prefix, so a path is under it or is not."""
    path = str(path).strip()
    if not path or path.endswith("/"):
        return path
    return path + "/"


def _under(path: str, prefixes: tuple[str, ...]) -> bool:
    """Whether a path sits under any of a set of prefixes."""
    return any(prefix == "" or path.startswith(prefix) for prefix in prefixes)


def expansion(target_root: Path, config: dict, harness_root: Path,
              changed) -> Expansion:
    """The files in scope for one inspection, in either of its positions.

    The changed paths, plus for each of them the files the target tree holds
    *directly* in its containing directory — one level and not recursively, so
    a populated subdirectory beneath a changed file's directory is not pulled
    in. Bounded to the prefixes `scope_prefixes` answers — the `source_dirs`
    and `tests_dir` prefixes, or the whole tree where no `source_dirs` is
    declared — plus the exact paths the target declares under
    `architecture_docs`, and with the execution rules' blocked prefixes
    excluded. A declared document is on the same terms as a changed source
    file: changed, it is in the changed set;
    unchanged, it joins the siblings only where it sits directly beside a
    changed file; and a file beside a changed document that is neither under
    a prefix nor itself declared stays out.

    The scope is what the tree *holds* rather than what the index tracks, and
    the difference is the whole of what makes this answer for both callers. A
    file the story created during the stage loop has nothing in the index yet,
    so an index listing would drop it from the scope of the very inspection
    whose subject it is; the tree holds it either way, and after a completion
    commit the tree and the index agree, so the post-story caller sees exactly
    what it saw before.

    A changed path outside that scope is dropped and named, and its
    directory is not pulled in: what the harness will not inspect it should not
    inspect the neighbours of either. A changed path the tree does not hold —
    deleted by the story, deleted in the working tree with its index entry
    still standing, or never there at all — contributes its containing
    directory but not itself, which falls out of taking the paths from the
    listing rather than from the record. No model is involved in any of this:
    it is two set operations over one `git ls-files`.
    """
    held = frozenset(_held(target_root))
    prefixes = scope_prefixes(config)
    documents = frozenset(declared_documents(config))
    blocked = tuple(
        _prefix(one) for one in inspection.blocked_prefixes(harness_root) if one
    )

    def in_scope(path: str) -> bool:
        # A declared document is an exact-path entry beside the prefixes, so
        # it holds for the document and not for its directory; the blocked
        # exclusion applies after it exactly as it applies to a prefix.
        return ((_under(path, prefixes) or path in documents)
                and not _under(path, blocked))

    kept: list[str] = []
    directories: list[str] = []
    excluded: list[str] = []
    for path in sorted(set(changed)):
        if not in_scope(path):
            excluded.append(f"{path}: outside the inspected scope")
            continue
        directory = containing_directory(path)
        if directory not in directories:
            directories.append(directory)
        if path in held:
            kept.append(path)
        else:
            # Deleted by the story, deleted in the working tree, ignored, or
            # never there at all. Its directory is in scope because what sits
            # beside a removal is exactly what a removal can have broken; the
            # path itself is not, because there is nothing there to read.
            # The wording says only that the listing does not hold the path,
            # because asserting a removal would be false of a path that never
            # existed and asserting that the repository stopped tracking it
            # would be false of one git ignores — which is on disk.
            excluded.append(
                f"{path}: the tree listing this scope is taken from "
                "does not hold it")

    beside = sorted(
        path for path in held
        if containing_directory(path) in directories
        and path not in kept
        and in_scope(path)
    )
    return Expansion(
        changed=tuple(kept),
        siblings=tuple(beside),
        excluded=tuple(excluded),
    )


def cap_paths(found: Expansion, cap: int):
    """The scope trimmed to the cap, and what the cap left out.

    Changed files are ordered before the files beside them, so the cap trims
    siblings before it trims what the story touched. Where the changed files
    alone exceed the cap they are trimmed too, on the same terms and named the
    same way: a cap that silently kept the whole change would be a cap on
    nothing in the case that most needs bounding.
    """
    paths = found.paths
    return paths[:cap], paths[cap:]


# --------------------------------------------------------------------------
# The record
# --------------------------------------------------------------------------


def _append(run_dir: Path, message: str, *, kind: str, **fields) -> str:
    """Append one record through the coordinator's shared append.

    Returns "" where the append returned, and the exception's text where the
    guard below swallowed one. The append writes events.log and the run's
    history before the cross-run projection, so a history directory that
    cannot be written raises out of it with the line already in events.log
    and no segment file behind it; the text is what `commit_record` is handed
    as the cause when it finds no record to stage, so a record that was never
    written is reported as not written with the reason, rather than as
    written and untracked.

    Every value goes through that one call, so events.log, the run's structured
    history and the cross-run log stay one write path and not three. A field
    passed as None is omitted on the append's own terms — which is how an
    invocation that reported no cost records that it reported none rather than
    recording a zero, and how a record that resolved no floor states none.

    Reached only through the two writers below — `_say_inspection` for an
    inspection record, `_say` for the accounting and the filing — so what an
    inspection record must carry is decided where it is written rather than
    left to whoever calls this.

    Imported inside the body, the idiom the queue module already uses for its
    own coordinator import: the coordinator imports this module, and a
    module-scope import would close the cycle. Guarded for the reason
    everything here is guarded — an inspection that could not report is still
    an inspection that must not stop a run.
    """
    try:
        from story_coordinator import append_event

        append_event(Path(run_dir), message, kind=kind, **fields)
    except Exception as error:  # noqa: BLE001 - reporting may not become the failure
        return str(error) or error.__class__.__name__
    return ""


def _say_inspection(run_dir: Path, message: str, *, position: str,
                    dedupe_ran: bool,
                    inspection_made: bool, findings: int, filed: int,
                    dropped: int, scope_files: int, invocations: int,
                    cost_usd: float | None = None,
                    min_severity: int | None = None,
                    duration_seconds: float | None = None) -> str:
    """Write one inspection record, which cannot leave either boolean out.

    The one writer of an inspection's own record, on every path that writes
    one — an inspection that was made, one that could not run, one whose file
    cap or bounds could not be used, one with nothing in scope. `dedupe_ran`
    and `inspection_made` have no default and are refused unless each is a
    boolean, so no call can write a record that leaves either out: each field
    exists only to say its answer, a boolean has a false to say, and absence
    would mean either false or a record written before the field existed. A
    caller holding a report derives both from it — `Report.dedupe_ran` and
    `Report.inspection_made`, each false for an inspection that asked nothing
    or invoked nothing — and a caller that made no invocation states false for
    both.

    The cost, the scope size, the invocation count and the floor are passed
    beside the three counts. `min_severity` is the floor the inspection ran
    under, the one value its bounds resolved, and None where it resolved none
    — so a record of an inspection that never got that far states no floor.

    `position` is which of the run's two inspections wrote the record, one of
    `inspection.POSITIONS`, and it is required on the same terms as the two
    booleans: it has no default, and a value outside those spellings is
    refused, so no inspection record can reach events.log, the run's history
    or the cross-run log without saying which inspection made it. `_say`
    writes the two kinds that are not inspections and takes no position, so
    neither of them can carry one.

    Returns what `_append` returned, so a caller that goes on to commit the
    record can hand `commit_record` the cause of a record never written.
    """
    if position not in inspection.POSITIONS:
        raise TypeError(
            f"an inspection record must say which inspection wrote it, one of "
            f"{', '.join(inspection.POSITIONS)}; it was handed {position!r}, "
            f"so it was not written"
        )
    for name, value in (("dedupe_ran", dedupe_ran),
                        ("inspection_made", inspection_made)):
        if not isinstance(value, bool):
            raise TypeError(
                f"an inspection record states {name} as a boolean, and "
                f"{value!r} is not one"
            )
    from story_coordinator import INSPECTION_OPERATION

    # The duration and the operation name travel together, or not at all: an
    # inspection record carrying a duration is the observation the cross-run
    # duration log records, and one carrying none — a configuration it could
    # not obey, nothing in scope — is not.
    timing = ({"duration_seconds": duration_seconds,
               "operation": INSPECTION_OPERATION}
              if duration_seconds is not None else {})
    return _append(
        run_dir, message, kind=INSPECTION_EVENT,
        findings=findings, filed=filed, dropped=dropped, mode=MODE,
        position=position, cost_usd=cost_usd, scope_files=scope_files, invocations=invocations,
        dedupe_ran=dedupe_ran, inspection_made=inspection_made,
        min_severity=min_severity, **timing,
    )


def _say(run_dir: Path, message: str, *, kind: str,
         filed: int | None = None, dropped: int | None = None,
         routed: int | None = None, acted_on: int | None = None,
         min_severity: int | None = None) -> str:
    """Write one of the two records this module writes that are not
    inspections: the accounting — after the first verdict, at each amendment
    a later verdict makes, of this entry or of a later one, and at the
    amendment the record of undone repairs makes — and the filing at
    completion.

    The accounting carries `routed` and `acted_on` and no cost, no invocation
    count and no dedupe verdict — it made no invocation and asked no query.
    The filing at completion, under FILED_EVENT, carries `filed` and `dropped`
    and the floor it applied where it resolved one. Neither is an inspection,
    so neither carries `dedupe_ran` or `inspection_made`; an inspection record
    is `_say_inspection`'s, and this refuses to write one, so the only writer
    of an inspection record is the one that cannot leave either boolean out.
    """
    if kind == INSPECTION_EVENT:
        raise TypeError(
            "an inspection record is written by _say_inspection, which states "
            "dedupe_ran and inspection_made"
        )
    return _append(run_dir, message, kind=kind, filed=filed, dropped=dropped,
                   routed=routed, acted_on=acted_on, min_severity=min_severity)


def _announce(run_dir: Path, story_id: str, scope_files: int, *,
              retrying: bool = False) -> None:
    """Say the inspection has started and what the wait is worth.

    An inspection is as long as a stage, and it runs outside every stage in
    both of its positions: before the start line of the stage that declares
    it, after the previous stage completed, and — where no stage declares one —
    after the run has said "story completed", the one moment a developer has
    been told they may stop watching. Either way a silence there reads as a
    hang rather than as work. This is the idiom the suite reruns already use,
    reached through the coordinator's own announcer so the announcement
    convention has one home and this module spells no event kind of its own;
    the announcer's estimate says the inspection's time comes on top of the
    stages, since no stage's clock is running while it does.

    `retrying` says this is the second invocation for one inspection, made
    because the first produced no findings artifact. A retry that said nothing
    would be a second silence of a stage's length where a reader has already
    been told the first one is the inspection — the same reading-as-a-hang this
    announcement exists against, met twice. It goes through the same announcer,
    which words it: a second announcer would be a second place to keep the
    wording in step with.

    Imported inside the body and guarded for the reasons `_append` and
    `record_cost` are: the coordinator imports this module, and an announcement
    that cannot be written costs the announcement and never the run. That guard
    is also what makes this safe to hand `inspect_scope` as its announcing
    seam: the seam calls what it is given and guards nothing itself, so the
    guarantee that announcing cannot stop an inspection is stated once, here.
    """
    try:
        from story_coordinator import inspection_started

        inspection_started(Path(run_dir), story_id, scope_files,
                           retrying=retrying)
    except Exception:  # noqa: BLE001 - announcing may not become the failure
        pass


def detail_log(target_root: Path, config: dict, story_id: str) -> Path:
    """The run's own log, where this inspection's detail is appended.

    The same derivation the run that created the file made, reached through
    `harness_config` rather than spelled here: two spellings of one path are
    two answers about which file that is, one of which would append somewhere
    nobody reads.
    """
    return harness_config.run_log_path(Path(target_root), config, story_id)


@dataclass(frozen=True)
class DetailWrite:
    """Whether `write_detail` wrote the names to the run's log, and if not why.

    `written` false with an empty `reason` is a write there was nothing to
    make — nothing trimmed and nothing left out — which names nothing and so
    needs no log. `written` false with a reason is a write that was attempted
    and did not land, and the reason is what the summary says instead of
    naming a log that does not hold the names.
    """

    written: bool = False
    reason: str = ""


#: What a caller that says nothing about a write is taken to mean: that the
#: names went where the summary says. Every caller in this module passes what
#: `write_detail` actually returned; this is the default for a summary composed
#: with no write behind it, which names no path anyway.
DETAIL_WRITTEN = DetailWrite(written=True)


def write_detail(target_root: Path, config: dict, story_id: str,
                 trimmed, excluded, *, position: str,
                 attempt: int | None = None) -> DetailWrite:
    """Append the paths this inspection did not read to the run's own log.

    The naming exists so that a trimmed path stays recoverable rather than
    being silently dropped, and nothing bounds how many are written here,
    because a bound would be exactly that silent drop. What this changes is
    where the names live: the summary line says how many and which log holds
    them, and the log holds them in full.

    The block is headed by the inspection that wrote it — `position`, one of
    `inspection.POSITIONS` — and, for the inspection before the judging stage,
    by the attempt it inspected, because that inspection runs once per attempt
    and a retried run's log holds one block per attempt: the heading is what
    matches a block to the summary line of the same attempt.

    Written at the moment each fact is known rather than at the end of the run,
    which is the shape a watcher reads — a log being appended to while work
    happens — in the separator-and-lines form this file already carries from
    the agent stream, with the directory created the way the agent runner's own
    append creates it.

    Returns whether the names were written, so the summary can name the log
    only where they are in it. Guarded whole: a log that cannot be written
    costs the detail and never the run, which is the rule every other call
    this module makes is held to, and the reason comes back for the summary
    to give in place of the log.
    """
    if not trimmed and not excluded:
        return DetailWrite()
    try:
        path = detail_log(target_root, config, story_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        heading = f"{position} inspection: {story_id}"
        if attempt is not None:
            heading += f", attempt {attempt}"
        lines = [f"\n===== {heading} =====\n"]
        for one in trimmed:
            lines.append(f"trimmed to the file cap: {one}\n")
        for one in excluded:
            lines.append(f"left out of scope: {one}\n")
        with open(path, "a", encoding="utf-8", newline="\n") as log:
            log.write("".join(lines))
    except Exception as error:  # noqa: BLE001 - the detail may not become the failure
        return DetailWrite(
            reason=str(error) or error.__class__.__name__,
        )
    return DETAIL_WRITTEN


def _log_clause(trimmed, excluded, log: str, detail: DetailWrite) -> str:
    """The clause saying how many paths were not read and where they are.

    Composed once, here, and used by both lines that carry it: the summary of
    an inspection that was made, and the line an inspection writes when
    nothing the story changed is in an inspected scope. Empty where nothing
    was trimmed and nothing left out. The log is named only where the write
    landed; where it did not, the counts stand and the clause says the names
    could not be written and why, because naming a log that does not hold
    them would send a reader to look for something that is not there.
    """
    if not trimmed and not excluded:
        return ""
    counts = (f"trimmed to the file cap: {len(trimmed)}; left out of scope: "
              f"{len(excluded)}")
    if detail.written:
        return f"{counts}; both named in {log}"
    return (f"{counts}; the names could not be written to the run's log, so "
            f"they are not recoverable: {detail.reason or 'nothing was written'}")


def _note(run_dir: Path, message: str) -> None:
    """Say one thing in the run's events.log, and only there.

    It carries no kind of its own, so it is a note: it reaches events.log and
    the run's structured history, and it reaches the cross-run inspection log
    not at all — that log holds one record per inspection, and a second entry
    carrying this kind would be a second inspection as far as anything reading
    it is concerned. What the durable record says about dedupe is the
    `dedupe_ran` field on the one line the inspection writes.

    Guarded and imported inside the body for the reasons `_append` is.
    """
    try:
        from story_coordinator import append_event

        append_event(Path(run_dir), message)
    except Exception:  # noqa: BLE001 - reporting may not become the failure
        pass


def _problem_note(run_dir: Path, message: str) -> None:
    """A note reporting a failure: in events.log, and whole on the terminal.

    Written as `_note` writes it, and said through the run's problem line on
    standard output, where the note's echo said it before the run's short
    account took the echo's place — the short account shows no note, so a
    failure said only in one would no longer reach the person running the
    story. Said only for a run's note: with no run directory there is no run
    whose terminal this is. Never raises.
    """
    _note(run_dir, message)
    if run_dir is not None:
        run_display.problem(message, file=sys.stdout)


def record_cost(run_dir: Path, cost: float | None, *, attempt: int) -> None:
    """Append what the inspection cost to that run's cost.json, and only there.

    The inspection is part of that run's life, so its spend belongs in the run's
    own record beside the stage invocations. Where it spends from differs by
    position. The inspection before the judging stage spends during the run,
    once per attempt — and once more for the same attempt each time a run
    that paused at, or is resumed at, the stage the inspection precedes is
    resumed — and is recorded at the attempt it inspected, which `attempt`
    names, beside the entry index. The inspection after a completed
    story spends after the completion commit and is recorded at COST_ATTEMPT,
    being an attempt at nothing.

    It is deliberately **not** added to `state.entry_cost_usd`, in either
    position: that is the live allowance the run ceiling is compared against,
    and the allowance is what the run's stages spend doing the story's work. An
    inspection is a review of that work. It supplies evidence and never
    decides anything a run routes on, so charging it to the allowance would let
    the review stop the work it reviews — before the judging stage, by stopping
    the next stage at the ceiling, and after a completed story, by pushing a
    run over a cap it had already honoured. Recording and enforcing are
    different jobs, and this is the recording one.

    What bounds the spend the ceiling does not see is the inspection's own
    bound: every invocation runs under `inspect_max_cost_usd`, an inspection
    makes one invocation and at most one retry, and a run makes one inspection
    per attempt, plus one more for the same attempt each time a run that
    paused at, or is resumed at, the stage the inspection precedes is resumed,
    or one in all after a completed story. So a run's recorded
    spend can pass `max_run_cost_usd` by those invocations as well as by one
    stage allowance.

    The entry index is the one the run records for the entry now running, read
    off state.json, so the entry a reader sees beside the stage invocations is
    the entry that made them. An invocation that reported no cost adds no entry
    at all, rather than an entry of zero.

    Guarded like everything here: a cost that cannot be recorded costs the
    record and nothing else, and never the run.
    """
    if cost is None:
        return
    try:
        from story_coordinator import append_cost_record, load_state

        state = load_state(Path(run_dir))
        append_cost_record(
            Path(run_dir),
            stage=COST_STAGE,
            entry=state.resume_count if state is not None else 0,
            attempt=attempt,
            cost=cost,
        )
    except Exception:  # noqa: BLE001 - recording may not become the failure
        pass


def record_paths(target_root: Path, config: dict,
                 story_id: str) -> tuple[str, ...]:
    """The repository-relative record paths this inspection's commit stages.

    Asked of the same projection the append took, the shape
    `plan_mandate._logs_holding` established: a declaration that stops routing
    this kind stops staging the file, with no edit here.

    The derivation is `inspection.record_paths`, reached through here rather
    than copied, because both modes write a record of the same kind and two
    derivations of which logs that kind reaches are two answers that can
    disagree. The story is named because since story-165 a run's record goes
    to that story's own segment of the history, and what is staged is what
    was written. The story is required rather than defaulted, so an omission
    fails at the call site rather than staging nothing and saying nothing.

    It raises where the derivation raises: `commit_record` guards its whole
    body, and the exception's text then reaches the detail it notes, where a
    guard here would have turned the raise into no paths and no cause.
    """
    return inspection.record_paths(target_root, config, story_id=story_id)


def _segment_holds_record(target_root: Path, config: dict,
                          story_id: str) -> bool:
    """Whether a history segment file holds this inspection's record.

    The question `commit_record` decides by before it stages, asked by the
    pre-stage inspection before it notes a record as not written. Guarded,
    because `record_paths` raises and a raise here would fall to the entry
    point's guard, which overwrites the held artifact with an empty one: a
    raise counts as no path held, so the note is still written with the
    swallowed text as its cause.
    """
    try:
        return bool(record_paths(target_root, config, story_id))
    except Exception:  # noqa: BLE001 - a raise is no path held
        return False


#: What `commit_record` gives as the cause of a record it found no segment
#: file for, where the append that should have written it swallowed nothing.
NO_SEGMENT_DETAIL = "no history segment holds the record"


def commit_record(run_dir: Path, target_root: Path, config: dict,
                  story_id: str,
                  subject: str = COMMIT_SUBJECT, *,
                  write_problem: str = "") -> inspection.Recorded:
    """Commit the record this inspection wrote, and say when it did not.

    It establishes first whether there is a record to commit, and only then
    stages one. Where the history declaration routes the inspection kind to
    no log, the record was not written, in the words `inspection.record` uses
    for that. Where the declaration routes it somewhere and no segment file
    holds it, the record was not written either: the detail begins "the
    record could not be written" and carries the cause — `write_problem`,
    which is what the record's writer swallowed when the append raised, or a fixed phrase
    saying no history segment holds the record where nothing was swallowed.
    The segment files decide and the swallowed text is only the cause they
    are reported with: the append projects the record before it prints, so
    a raise out of it after the projection leaves the record on disk, and a
    record on disk is staged whatever `_say` returned.

    Otherwise the commit is `inspection.commit_record_paths`, the one commit
    both modes make: the paths are staged **by name** and never with `git add
    -A`, so an edit the inspection agent made elsewhere in the repository is
    left in the working tree rather than folded into this commit; both git
    return codes are checked; and a commit that fails unstages exactly what
    it staged, so the tree is left as the commit found it. A target whose
    ignore rules keep the history out of version control is told no record
    path is tracked, which that function asks of git rather than inferring,
    and gains no commit. The subject carries no completion marker and matches
    neither the completion, escalation nor pause shape, so nothing that reads
    a branch for one of those reads this.

    Whenever the record was not committed, one note goes into the run's
    events.log through `_note`, in the two shapes `scripts/l5-inspect`
    prints: "written but NOT committed: <detail>" for a record that exists
    and did not land, and "NOT committed, because it was not written:
    <detail>" for one that never existed. events.log already carries the
    record line the inspection wrote, so a commit that landed adds nothing
    there.

    Guarded whole, because this producer may not raise: a raise anywhere in
    it becomes a not-committed result carrying the exception's text, noted
    the same way — as not written where the record had not yet been
    established, and as written but not committed where it had. Nothing
    retries, amends, resets past the staged paths or pushes.

    `subject` is the post-story inspection's by default; the completion
    filing passes its own, so the two records a branch can carry are told
    apart by what each commit says about itself.
    """
    established = False
    try:
        if not inspection.routed_logs():
            recorded = inspection.Recorded(detail=inspection.NO_LOG_DETAIL)
        else:
            paths = record_paths(target_root, config, story_id)
            if not paths:
                recorded = inspection.Recorded(
                    detail=f"the record could not be written: "
                           f"{write_problem or NO_SEGMENT_DETAIL}")
            else:
                established = True
                recorded = inspection.commit_record_paths(
                    target_root, paths, subject.format(story_id=story_id)
                )
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        if established:
            recorded = inspection.Recorded(
                written=True, committed=False,
                detail=f"the record could not be committed: {error}",
            )
        else:
            recorded = inspection.Recorded(
                detail=f"whether the record was written could not be "
                       f"established: {error}",
            )
    if recorded.committed:
        return recorded
    if recorded.written:
        _problem_note(run_dir, f"inspection record of {story_id} written but "
                               f"NOT committed: {recorded.detail}")
    else:
        _problem_note(run_dir, f"inspection record of {story_id} NOT "
                               f"committed, because it was not written: "
                               f"{recorded.detail}")
    return recorded


# --------------------------------------------------------------------------
# The artifact the stage reads
# --------------------------------------------------------------------------


def findings_artifact_file(artifact: str, attempt: int) -> str:
    """The declared artifact name keyed by the attempt that wrote it.

    The idiom `correction_pass_result_file` and `self_route_result_file`
    already establish, and it is keyed for their reason turned to this
    mechanism's: an attempt is inspected once, and a retry means the code
    changed, so the two readings must not land on one name. The presence of
    this file is also the whole of the once-per-attempt rule — a self-route or
    a correction pass re-entering the declaring stage within one attempt finds
    it and renders it rather than inspecting again — so nothing counts
    invocations and no state field is added for it. The one re-entry within an
    attempt that does not find it is a paused run that paused at, or is
    resumed at, the declaring stage before the attempt's first verdict: the
    coordinator sets the attempt's records aside on that resume, by their
    names and never by what they say, because a pause can land during the
    inspection's own call, and the stage's next entry inspects again. A pause
    after that verdict finds it, because the attempt's decisions record, named
    by `accounting_artifact_file`, says the inspection had finished, and the
    resume keeps the records.
    """
    stem, _, suffix = str(artifact).rpartition(".")
    if not stem:
        return f"{artifact}-{attempt}"
    return f"{stem}-{attempt}.{suffix}"


def accounting_artifact_file(artifact: str, attempt: int) -> str:
    """The name the accounting of one attempt's routed findings is written under.

    Keyed by the attempt for the reason the findings artifact is, and the
    presence of this file is what tells an attempt's first verdict from a
    later one: the first verdict finds none and makes the split, a later
    verdict of the same attempt — the one a correction or repair pass returns
    to — finds it and amends it by the one rule every verdict is decided by,
    and a retry, whose findings artifact is its own, accounts under the next
    attempt's name. A verdict that finds the file present and unable to be
    read — text that cannot be read or does not parse, a JSON value that is
    not a record, or one of its own fields read as a list holding something
    that is not one — says so, keeps the file unchanged in the next set-aside
    directory, and then accounts as the attempt's first, by the rule a verdict
    that finds no file already follows. A file that reads as a whole and holds
    a damaged entry is not one of those: `read_decisions` leaves the entry out
    and answers the record as its writer would write it, and a verdict that
    writes over it says so. Every reader of it here reads it through
    `read_decisions`, which tells those states apart.

    Its presence has a second reader, and only its presence: a paused resume
    asks whether the attempt's file is there, never what it says, and keeps
    the attempt's inspection records where it is — a verdict being on record
    means the inspection finished before it, so the pause cannot have cut it
    off — and sets them aside to be made again where it is not.

    The declared name is *prefixed* rather than suffixed, so this file is not
    matched by the findings artifact's own attempt-wildcarded glob and a reader
    listing an attempt's findings records does not count its accounting among
    them.
    """
    return f"accounting-of-{findings_artifact_file(artifact, attempt)}"


def held_artifact_file(artifact: str, attempt: int) -> str:
    """The name one attempt's held findings are written under.

    The findings that are *not* about the story's own change — what the
    post-story mode filed as briefs — held beside the attempt's findings
    record rather than filed, because nothing an inspection finds during a run
    reaches the queue until the run completes. Keyed by the attempt for the
    reason the findings artifact is, and prefixed the way the accounting's
    name is, so the findings artifact's own attempt-wildcarded glob does not
    match it.
    """
    return f"held-from-{findings_artifact_file(artifact, attempt)}"


#: The fields of the held record the run reads as lists, declared once beside
#: the writer that writes them, so `read_held` holds a record to what this
#: writer writes: one of them holding anything that is not a list makes the
#: record one that cannot be read.
HELD_LIST_FIELDS = ("findings", "area_suggestions", "refused_area_suggestions")

#: How an entry of a findings or held record's lists is judged, one entry at
#: a time, by the reading: a finding against the brief schema, an area
#: suggestion by the Inspector's own judge of one suggestion, and a refused
#: suggestion by being the string its writer writes.
FINDING = "finding"
AREA_SUGGESTION = "area suggestion"
REFUSED_AREA_SUGGESTION = "refused area suggestion"

#: Which of the held record's lists has its entries judged, and how, keyed by
#: the list. An entry that fails is left out of the record the reading
#: answers and named, and costs only itself: the entries beside it are read
#: as they would be were it not there. What a finding must carry is stated by
#: `schemas/story-brief.schema.json` alone, as loaded, and nowhere here.
HELD_ENTRY_JUDGES = {
    "findings": FINDING,
    "area_suggestions": AREA_SUGGESTION,
    "refused_area_suggestions": REFUSED_AREA_SUGGESTION,
}


def write_held(run_dir: Path, artifact: str, attempt: int, story_id: str,
               findings=(), area_suggestions=(),
               refused_area_suggestions=()) -> None:
    """Write the findings the inspection held for the run's completion.

    As the Inspector wrote them, under the findings record's shape, so the
    filing at completion files exactly what a filing at inspection time would
    have filed from the same reading. Written on every path on which the
    inspection ran, empty or not: a held record, empty or not, is what says
    an inspection was made, and the filing reads every one of them, each
    finding once, the newest wording winning.

    The Inspector's area suggestions travel with the findings, because the
    line saying a filed brief named no area is written where the brief is
    filed, and that is now the run's completion. So do the suggestions the
    reader refused, as the detail of each drop under UNUSABLE_SUGGESTION: a
    refused suggestion is still evidence that the target declares an area
    vocabulary, and the filing at completion can say which filed brief named
    none only if that evidence reaches it. They reach no brief, no payload
    and no queue entry from here, exactly as they reached none at inspection.

    Written through `atomic_write.write_json`, so a write that fails partway
    leaves the record that was there before, or none, and never half of one.
    Guarded like everything else here: a record that cannot be written costs
    that record, and nothing is printed or raised.
    """
    try:
        atomic_write.write_json(
            Path(run_dir) / held_artifact_file(artifact, attempt),
            {
                "story_id": story_id,
                "attempt": attempt,
                "findings": list(findings),
                "area_suggestions": [
                    {"slug": one.slug, "concerns": one.concerns}
                    for one in area_suggestions
                ],
                "refused_area_suggestions": [
                    str(one) for one in refused_area_suggestions
                ],
            },
        )
    except Exception:  # noqa: BLE001 - the totality is the guarantee
        pass


#: The fields of the findings record the run reads as lists, declared once
#: beside the writer that writes them, on `HELD_LIST_FIELDS`' terms.
FINDINGS_LIST_FIELDS = ("findings",)

#: Which of the findings record's lists has its entries judged, on
#: `HELD_ENTRY_JUDGES`' terms: each finding, against the brief schema.
FINDINGS_ENTRY_JUDGES = {"findings": FINDING}


def write_findings(run_dir: Path, artifact: str, attempt: int, story_id: str,
                   *, ran: bool, reason: str = "", findings=()) -> None:
    """Write what the inspection found about the story's own change.

    It is written on **every** path the pre-stage inspection takes, including
    the paths on which no invocation was made, and that is the point: a stage
    handed nothing cannot tell an inspection that found no defect in the change
    from one that could not be made, and reading a silence as agreement is the
    failure this record exists against. `ran` says which happened and `reason`
    says why where it did not.

    Written through `atomic_write.write_json`, so a write that fails partway
    leaves the record that was there before, or none, and never half of one.
    Guarded like everything else here. A record that cannot be written costs
    the record, and nothing is printed or raised: the stage is then rendered
    the absence, and its prompt says what an absence means.
    """
    try:
        atomic_write.write_json(
            Path(run_dir) / findings_artifact_file(artifact, attempt),
            {
                "story_id": story_id,
                "attempt": attempt,
                "ran": bool(ran),
                "reason": reason,
                "findings": list(findings),
            },
        )
    except Exception:  # noqa: BLE001 - the totality is the guarantee
        pass


def about_the_change(found, changed) -> tuple[list, list]:
    """Split what an invocation found into the story's own and the backlog's.

    Returns `(own, others)`. A finding is the story's own when any of its bare
    paths names a file in the expansion's `changed` set — what the run's stages
    recorded they touched — and the backlog's when none of them does. A finding
    naming both a changed file and a file beside it is the story's own, because
    a finding that touches the change at all is a review comment on it.

    The attribution is **file-level**, deliberately: a finding about
    long-standing code that happens to live in a file the story touched is
    treated as the story's. That over-capture is the price of deciding from the
    changed set the harness already records, and it is taken knowingly — the
    alternative is line-level attribution, which nothing here has and which the
    changed-files record cannot supply.

    Bare paths, because a finding may cite a line and the changed set never
    does; `inspection.bare_paths` is the same derivation a brief's identity is
    built from, reached through there rather than respelled.
    """
    names = frozenset(changed)
    own: list = []
    others: list = []
    for one in found:
        try:
            paths = frozenset(inspection.bare_paths(one.finding))
        except Exception:  # noqa: BLE001 - a malformed finding is the backlog's
            paths = frozenset()
        (own if names & paths else others).append(one)
    return own, others


# --------------------------------------------------------------------------
# The entry point
# --------------------------------------------------------------------------


#: What the invocation produced, what was filed, and what was dropped: the one
#: count rule, `inspection.counts`, under the name this module has always used
#: for it. Nothing here derives a count of its own, so the run-time summary
#: line and record count a report exactly as the broad record does.
_counts = inspection.counts


def floor_clause(min_severity) -> str:
    """The clause stating the floor on a run-time line, or "" where none was
    resolved.

    Worded once for both lines that state it — the inspection's summary and
    the completion filing's — and appended wherever a floor was resolved,
    including where it excluded nothing: a bound silent when it dropped nothing
    cannot be told from a bound that is not there. Whether a floor is no floor
    is `inspection.no_floor`, read from the declared severity range, so a floor
    at the lowest severity the scale defines reads as no floor here as it does
    on every other surface.
    """
    if min_severity is None:
        return ""
    if inspection.no_floor(min_severity):
        return "; severity floor: none"
    return f"; severity floor: {min_severity}"


def _drops_by_reason(dropped) -> dict:
    """Each reason the drops carry mapped to how many carried it, in the
    order each reason was first seen.

    The one derivation both lines that name drop reasons — the inspection's
    summary and the completion filing's — count from, so neither holds a
    list of reasons of its own.
    """
    reasons: dict = {}
    for one in dropped:
        reasons[one.reason] = reasons.get(one.reason, 0) + 1
    return reasons


def _dedupe_clause(report) -> str:
    """What a summary says of the filed query, or "" where it checked every
    path of every scope.

    That it did not run, or ran in part, with how many paths went unchecked:
    the note beside the summary names each of them and why, so this counts
    them.
    """
    if report.dedupe_ran:
        return ""
    unchecked = sum(one.unchecked for one in report.dedupe)
    ran = bool(report.dedupe) and all(one.ran for one in report.dedupe)
    clause = "; dedupe ran in part" if ran else "; dedupe did not run"
    return clause + (f": {unchecked} path(s) not checked" if unchecked else "")


def _summary(label: str, report, excluded, trimmed, log: str, *,
             to_the_story: int = 0, held: int = 0,
             detail: DetailWrite = DETAIL_WRITTEN) -> str:
    """One line saying what the inspection did, for the run's own events.log.

    Every way a finding was dropped is named with how many went that way, on
    the no-silent-bound rule the rest of this mechanism already follows: a
    count with no cause reads as a change with nothing wrong in it.

    A *path* left out is still named rather than counted, and nothing bounds
    how many are named, because a bound would be exactly the silent drop the
    naming exists against. What this line no longer carries is the names
    themselves: they live in the run's own log under the configured logs
    directory, and this says how many there are and which log holds them. The
    line was simultaneously the completion notice and the whole report — on one
    run it named about 130 files — and it is the wrong size for either job,
    while a log being appended to as each fact becomes known is the shape a
    watcher reads. The events log stays what it is: a short account of what the
    run decided. `detail` is what `write_detail` returned, and the log is named
    only where it says the names landed: where the write failed the line keeps
    the counts and says why the names are not recoverable, through
    `_log_clause`, the one composition this line and the nothing-in-scope line
    share.

    `to_the_story` is how many findings were about the files the story itself
    changed and so were routed to the stage rather than filed. It is counted as
    a finding and reported on its own terms, because a reader comparing the
    findings count against the filed count would otherwise read the difference
    as a silent drop — which is the one thing every count on this line exists
    to make impossible. The line says they were *routed* and nothing more,
    because at the moment it is written nothing has been decided about them;
    what the verdict acted on, and what was held because it did not, is said
    after the verdict by `account_after_verdict`.

    `held` is how many findings were about files beside the change and so
    were held for the run's completion rather than filed, on the same terms:
    counted as findings, and said in words true when the line is written —
    nothing is filed until the run completes, and what was filed is said then
    by `file_at_completion`.

    Where no invocation produced a findings artifact the line says the
    inspection could not be made, and why, in place of the tally. A tally
    there reports zero findings, which is what an inspection that looked and
    found nothing reports — and the two being indistinguishable in the run's
    own log is half of what let a dead reviewer's findings be lost. The count
    is not merely zero but absent: there is nothing to count, because nothing
    was read. Whether it was made is `inspection.was_made`, the same predicate
    the findings record and the cross-run boolean are decided by, so the three
    statements this run makes about one inspection cannot disagree.

    The reasons are the ones the drops themselves carry, each named once with
    its count in the order it was first seen, so the vocabulary of reasons is
    stated once, in the module that defines it: a reason the inspection
    module defines and no list here names is counted in the total *and*
    named, where a hand-written list would have counted it and named it
    nowhere. Nothing here names a reason constant.

    The counts are `inspection.counts`, the rule the broad record and the
    run-time record share. The floor the inspection ran under — the report's,
    which is the one value its bounds resolved — closes the line wherever one
    was resolved, worded by `floor_clause`, the wording the completion filing's
    line uses too.
    """
    findings, filed, dropped = _counts(report)
    findings += to_the_story + held
    if not inspection.was_made(report.dropped):
        # A tally here would report the inspection as having found nothing,
        # which is the reading this whole mechanism exists to stop: an
        # invocation produced no report at all, twice, so there is no count of
        # findings to state and stating one says the reviewer looked. The
        # clauses below still follow, because a scope was still computed and
        # trimmed and a query was still asked, and dropping them would lose
        # facts that are true of the attempt.
        line = (f"{label}: the inspection could not be made: "
                f"{inspection.not_made_detail(report.dropped)}")
    else:
        line = (
            f"{label}: {findings} finding(s), "
            f"{filed} filed, {dropped} dropped"
        )
    if to_the_story:
        # Worded for the moment it is written: the findings have been handed
        # to the stage and nothing has yet been decided about them. What the
        # verdict does with them is said afterwards, by the accounting.
        line += f"; routed to this story: {to_the_story}"
    if held:
        line += f"; held for the run's completion: {held}"
    for reason, count in _drops_by_reason(report.dropped).items():
        line += f"; {reason}: {count}"
    line += _dedupe_clause(report)
    clause = _log_clause(trimmed, excluded, log, detail)
    if clause:
        line += f"; {clause}"
    return line + floor_clause(report.min_severity)


# --------------------------------------------------------------------------
# What both entry points share
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Preparation:
    """Everything an inspection needs before an agent is invoked, or why not.

    Both entry points reach an invocation through this, so the bound
    resolution, the expansion, the cap and the exclusions are one derivation
    rather than one per mode — which is what makes "the scope the pre-stage
    inspection covers" and "the scope the post-story inspection covers" the
    same sentence rather than two that agree today.

    `problem` non-empty is a reason there will be no invocation, worded for the
    record. `off` is the narrower case of the mechanism being switched off on
    purpose, by `SWITCHED_OFF`, which is not a problem: it is reported only in
    the findings record a stage that judges the work is handed, as
    `SWITCHED_OFF_REASON`, and nowhere else.
    """

    paths: tuple = ()
    trimmed: tuple = ()
    excluded: tuple = ()
    found: Expansion = Expansion()
    bound: object = None
    problem: str = ""
    off: bool = False


def _prepare(run_dir: Path, target_root: Path, config: dict,
             harness_root: Path, story_id: str, stages, *, position: str,
             attempt: int | None = None) -> _Preparation:
    """Resolve the bound, the scope and the cap, or say why there is none.

    `position` and `attempt` head the block the nothing-in-scope path writes
    to the run's log, so that block names its inspection as the one written
    before an invocation does.
    """
    cap, problem = max_files(config)
    if cap is None:
        return _Preparation(problem=problem, off=not problem)

    from story_coordinator import recorded_by_all_stages

    changed = recorded_by_all_stages(run_dir, stages)
    found = expansion(target_root, config, harness_root, changed)
    paths, trimmed = cap_paths(found, cap)
    if not paths:
        # The exclusions this path names are written to the log before its
        # record, so no exclusion survives only in a line this path no longer
        # carries. There is nothing trimmed here: the cap was never reached.
        detail = write_detail(target_root, config, story_id, (),
                              found.excluded, position=position,
                              attempt=attempt)
        # How many paths were left out and where they are named, through the
        # same composition the summary of an inspection that was made uses,
        # so the log is named here only where the names landed in it too.
        clause = _log_clause(
            (), found.excluded,
            harness_config.relative_text(detail_log(target_root, config, story_id), target_root),
            detail,
        )
        return _Preparation(
            excluded=found.excluded,
            found=found,
            problem=("nothing the story changed is in an inspected scope, so "
                     "no inspection was made"
                     + (f"; {clause}" if clause else "")),
        )

    bound, bound_problem = inspection.bounds(config)
    if bound is None:
        return _Preparation(
            paths=tuple(paths), trimmed=tuple(trimmed),
            excluded=found.excluded, found=found, problem=bound_problem,
        )
    return _Preparation(
        paths=tuple(paths), trimmed=tuple(trimmed),
        excluded=found.excluded, found=found, bound=bound,
    )


def _invoke(prepared: _Preparation, run_dir: Path, target_root: Path,
            config: dict, harness_root: Path, story_id: str, framing: str,
            runner, effort: str | None = None, *, position: str,
            attempt: int | None = None):
    """Make the one invocation, returning the scope, what it produced, how
    long it took, whether the names it did not read reached the run's log,
    and the local queue as it was read before invoking.

    One invocation whatever mix of source and tests files the story changed:
    the change is one subject, and splitting it by which half of the tree a
    file sits in would ask two agents about one change.

    The local queue is read once, here, before the invocation, for the
    queue's half of dedupe, and that one read is handed back so the caller
    that files — the post-story inspection — marks a brief it writes over a
    terminal failure from it, and so `_report` can say where it could not be
    read. No second read is made: a key the filing then overwrites is still
    reported as a refile.

    `effort` is how hard that invocation thinks, handed on to `inspect_scope`
    and defaulted so the post-story mode — which has no declaration to read one
    off — invokes exactly as it did before the key existed. `position` and
    `attempt` head the block written to the run's log.
    """
    scope = inspection.Scope(
        path="",
        kind=inspection.CHANGE,
        paths=tuple(prepared.paths),
        origin=ORIGIN.format(story_id=story_id),
        framing=framing,
    )
    if runner is None:
        import agent_runner

        runner = agent_runner.run_agent
    # The detail goes to the log at the point both facts are known — after the
    # cap is applied and before the invocation — rather than at the end, so an
    # inspection's progress is already in the shape a watcher reads.
    detail = write_detail(target_root, config, story_id, prepared.trimmed,
                          prepared.excluded, position=position,
                          attempt=attempt)
    # The announcement is made here, after the scope is computed and the bound
    # resolved and immediately before the invocation, so the gap between it and
    # the summary is the invocation rather than the whole mechanism.
    _announce(run_dir, story_id, len(prepared.paths))
    # The one read of the local queue, made before the invocation and before
    # anything is filed. `local_index` answers rather than raising; this is
    # guarded beside it anyway, because a queue that cannot be read costs the
    # queue's tier — and, on the post-story inspection, which files, the
    # refile report — and nothing else.
    try:
        index = inspection.local_index(target_root, harness_root)
    except Exception as error:  # noqa: BLE001 - a read may not stop the inspection
        index = inspection.LocalIndex(
            read=False, reason=str(error) or error.__class__.__name__)
    # Timed around the invocation alone, after the announcement, so the figure
    # the completion record carries is the inspection's own.
    started = time.monotonic()
    result = inspection.inspect_scope(
        scope, target_root, config, harness_root, prepared.bound, (), runner,
        index,
        # The seam the retry announces itself through. Both narrow modes hand
        # one over, so an invocation made again because the first produced no
        # findings artifact is announced in the run's events.log before it is
        # made, the way a stage being re-run is. The callable is guarded where
        # it is defined, so announcing cannot become the thing that stops the
        # inspection.
        announce=lambda: _announce(run_dir, story_id, len(prepared.paths),
                                   retrying=True),
        effort=effort,
    )
    # Timed around both invocations where two were made: what the duration log
    # records is how long the inspection took, and an inspection that was made
    # twice took that long.
    return scope, result, round(time.monotonic() - started, 3), detail, index


def note_filed_briefs(run_dir: Path, label: str, report) -> None:
    """Write the run's events.log notes about individual filed briefs.

    The one writer of them, called by both run-time routes that file — the
    post-story inspection through `_report` and the completion filing — so a
    note about one filed brief is worded once and written on the same terms
    wherever the brief was filed. Each is read off the report by one
    derivation: `unnamed_areas`, `supplied_workflows` and
    `refiled_over_failures`.

    A filed brief that named no area gets a line of its own, never a clause at
    the end of a summary: the clause is what a failing dedupe had, and it
    stayed true for thirty stories without being read as the standing failure
    it was. Where every filed brief named an area, and on every inspection of a
    target that declares no vocabulary, nothing is said. A brief whose
    workflow the harness supplied gets one on the same terms: the Inspector
    named no workflow, the finding was filled in rather than thrown away, and
    the pick is the reader's to change. And a brief filed over a terminal
    failure gets one, because the filing overwrote the failed entry's attempts
    and last error — the only record of why filing that identity kept
    failing — and this line is where the run says so. That one reports a
    loss rather than recording what was filed, so it is said whole on the
    terminal too, through `_problem_note`; the other two are in events.log
    alone.
    """
    for brief, suggestion in report.unnamed_areas:
        line = f"{label}: no area was named for {brief.slug}"
        if suggestion:
            line += f"; the Inspector says it concerns: {suggestion}"
        _note(run_dir, line)
    for brief in report.supplied_workflows:
        _note(
            run_dir,
            f"{label}: the workflow was supplied for {brief.slug} rather than "
            f"chosen by the Inspector, and may be changed when it is planned",
        )
    for brief in report.refiled_over_failures:
        _problem_note(
            run_dir,
            f"{label}: {brief.slug} was filed over a terminal failure: the "
            f"local queue held its key {brief.key} failed, and this filing "
            f"overwrote that entry's attempts and last error",
        )


def note_unreadable_queue(run_dir: Path, label: str, index, *,
                          refile: bool, dedupe: bool) -> None:
    """Say in the run's own events.log that the local queue could not be read,
    with the reason and what the failed read cost the route that wrote it,
    where it could not.

    Without it, the absence of a refile line or of a queue-based dedupe drop
    would read as there having been none. What a failed read costs differs by
    route, so the caller says which costs apply and the note names those alone:
    `refile` where the route files and so reads the queue for the keys it held
    failed — the post-story inspection and the completion filing — and
    `dedupe` where the route checks the queue for what is already queued or
    landed — both inspections and the completion filing, which puts every
    brief it files to the same already-filed check. The pre-stage inspection
    files nothing, so it is not told a cost it does not have. Silent where the
    queue was read.
    """
    if index is None or index.read:
        return
    costs = []
    if refile:
        costs.append("it cannot be said whether a brief was filed over a "
                     "terminal failure")
    if dedupe:
        costs.append("the queue's half of dedupe did not run")
    line = f"{label}: the local queue could not be read: {index.reason}"
    if costs:
        line += "; so " + ", and ".join(costs)
    _problem_note(run_dir, line)


def _report(run_dir: Path, target_root: Path, config: dict, story_id: str,
            label: str, prepared: _Preparation, report, result,
            to_the_story: int, held: int = 0,
            duration_seconds: float | None = None, index=None, *,
            position: str, cost_attempt: int, detail: DetailWrite,
            files: bool) -> str:
    """Say what the inspection found, in the run's own record and the log.

    Shared by both modes, so the notes a reader relies on — a dedupe that did
    not check every path, a local queue that could not be read, a tracker
    command that moved under the run, and the notes about individual filed
    briefs — are written on the same terms wherever the inspection ran. `held` is the
    pre-stage mode's count of what it held for the run's completion; the
    post-story mode holds nothing and passes none. `duration_seconds` is how
    long the invocation took, as `_invoke` measured it, carried onto the
    completion record so the cross-run duration log holds one observation of
    the inspection per occurrence. `position` is which of the run's
    inspections this is, written on its record; `cost_attempt` is the attempt
    its cost is recorded against in cost.json; `detail` is what
    `write_detail` returned, so the summary names the log only where the names
    are in it. `index` is the local queue as `_invoke`
    read it, and is said here where it could not be read. `files` is whether
    this inspection files what it found — the post-story inspection does, the
    pre-stage inspection holds everything for the run's completion and does
    not — so the note about an unreadable queue names the refile report as a
    cost only where there was a filing for it to describe.

    The record is written through `_say_inspection`, with its counts from
    `inspection.counts`, its floor and both booleans derived from the report.

    Returns what `_say_inspection` returned — "" where the record's append
    returned, and the swallowed exception's text where it did not — so a
    caller that goes on to commit the record can hand `commit_record` the
    cause of a record that was never written.
    """
    findings, filed_count, dropped_count = _counts(report)
    # A failed dedupe gets a line of its own, beside the summary rather than
    # instead of it. As a trailing clause on one long line it stayed true for
    # thirty stories without anybody reading it as the standing failure it was:
    # an inspection that could not ask the tracker may have refiled what is
    # already there, which is a different thing from an inspection that found
    # nothing worth filing, and the two read alike at the end of a summary.
    # Said first, because the summary below it reports what was filed and this
    # is what a reader needs in order to know what that count is worth. A
    # dedupe that checked some of the paths gets one on the same terms, naming
    # those it did not check and why, because what was filed about one of them
    # is in the same doubt.
    for one in report.dedupe:
        if not one.ran:
            _problem_note(
                run_dir,
                f"{label}: dedupe did not run for {one.scope}: "
                f"{one.unchecked_said or one.reason}; "
                f"what was filed may already be filed",
            )
        elif not one.whole:
            _problem_note(
                run_dir,
                f"{label}: dedupe ran in part for {one.scope}: "
                f"{one.unchecked_said}; what was filed about a path not "
                f"checked may already be filed",
            )
    # Beside it, and on the same terms: a local queue that could not be read
    # leaves the queue's half of dedupe with nothing to read, and, where this
    # inspection files, the refile report too, so the absence of either is not
    # read as there being none.
    note_unreadable_queue(run_dir, label, index, refile=files, dedupe=True)
    # Each kind the tracker reported for an item about the inspected paths
    # that the list of kinds does not account for, with the items filed under
    # it and how to record it. Briefs were asked about under it too, so the
    # same work was not filed again; nothing was held back on its account.
    # Where no answer reported one, nothing is said. Each asks the developer
    # to record the kind, so it is said on the terminal too.
    for said in getattr(report, "unaccounted_said", ()):
        _problem_note(run_dir, f"{label}: {said}")
    # Beside that note, and on the same terms: a run that holds a filed-query
    # command or a tracker block the tree no longer names launched its dedupe
    # the way this tree no longer says to, so an empty answer means a stale
    # path rather than an empty tracker. Said whether or not dedupe answered,
    # because a query that ran against a stale-but-existing command answered
    # for a tracker the tree no longer points at, which is the same doubt
    # reached by a different road.
    #
    # What moved is asked of the tracker seam, which compares both the block
    # and the query's command key; noticing a moved configuration is not
    # reaching the query seam itself.
    for moved in tracker.moved(config, target_root, tracker.QUERY):
        _problem_note(
            run_dir,
            f"{label}: {moved.describe()}, so the dedupe query answered for a "
            f"tracker the tree no longer points at; what was filed may already "
            f"be filed",
        )
    # The notes about individual filed briefs — no area named, a workflow
    # supplied, filed over a terminal failure — each on a line of its own and
    # before the summary, because the summary reports what was filed and these
    # say what one of those filings is missing or overwrote. Written by the one
    # function the completion filing calls too.
    note_filed_briefs(run_dir, label, report)
    write_problem = _say_inspection(
        run_dir,
        _summary(
            label, report, prepared.excluded, prepared.trimmed,
            harness_config.relative_text(detail_log(target_root, config, story_id), target_root),
            to_the_story=to_the_story, held=held, detail=detail,
        ),
        position=position,
        findings=findings + to_the_story + held, filed=filed_count,
        dropped=dropped_count,
        # The floor this inspection ran under, the one value its bounds
        # resolved and the one its Inspector was told and its filing applied.
        min_severity=report.min_severity,
        # A statement about the filed query alone, whatever the local index
        # said: that tier holds only what this machine filed, so reading it does
        # not make dedupe complete. Derived from the report, so it is false
        # where no filed query was asked and where one left a path unchecked.
        dedupe_ran=report.dedupe_ran,
        # Carried from the invocation's own result through the scope result,
        # never re-derived: nothing here reads an agent log back. None where the
        # invocation reported nothing, which is how the record says it was told
        # no figure rather than saying the inspection was free.
        cost_usd=result.cost_usd, scope_files=result.scope_files,
        # What the scope actually made rather than the one this mode always
        # makes: an invocation that produced no findings artifact was made
        # again, and the count beside the summed cost is how a reader of the
        # record afterwards can tell that it was.
        invocations=result.invocations,
        # Whether an invocation was made and delivered, derived from the
        # report: `was_made`, the predicate the summary line above and the
        # findings record are decided by, and false where no invocation was
        # made at all.
        inspection_made=report.inspection_made,
        duration_seconds=duration_seconds,
    )
    # Beside the stage invocations in that run's own cost.json, at the attempt
    # the caller inspected, and never added to the allowance the ceiling
    # reads. See `record_cost` for why the two are different jobs.
    record_cost(run_dir, result.cost_usd, attempt=cost_attempt)
    return write_problem


# --------------------------------------------------------------------------
# The entry points
# --------------------------------------------------------------------------


# This entry point must not refuse, and restoring consistency with the
# refusing pre-flights around it would defeat the mechanism. It returns
# nothing, raises on no path, and declares no parameter by which a caller could
# be told to stop — the shape the queue's sweep seam already has, and for its
# reason: a mechanism whose whole purpose is to be helpful must not become the
# thing that stops the work.
def inspect_after_story(run_dir: Path, target_root: Path, config: dict,
                        harness_root: Path, story_id: str, stages,
                        *, runner=None) -> None:
    """Inspect what one completed story changed, and file what is found.

    Called from `_complete`, after the completion commit — so a slow inspection
    cannot delay the durability of the work — and above the completion sweep,
    so briefs it enqueues are filed by that same sweep rather than waiting for
    the next run. Since story-147 it is called there **only where no stage of
    the loaded workflow declares an inspection of its own**: a workflow that
    declares one has already inspected this story's change before that stage
    ran, and inspecting again from here would inspect the same diff twice.

    Every way this can go wrong ends here: the key unusable, no
    changed path in scope, an agent that cannot be reached, a filed query that
    fails, an enqueue that drops every item, a record that cannot be appended
    and a commit that cannot be made. None of them has a way to tell the caller
    anything, because there is no value to tell it with.
    """
    label = f"post-story inspection of {story_id}"
    try:
        _inspect_after_story(
            run_dir, target_root, config, harness_root, story_id, stages,
            runner=runner,
        )
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        # Nothing above is expected to raise — the inspection module is bounded
        # and the git calls are captured — but "expected" is not the standard
        # this function is held to. Returning on every path means every path,
        # including one nobody has thought of.
        run_display.problem(
            f"the post-story inspection could not run: {error}", file=sys.stderr
        )
        # An inspection that failed says so where an inspection that succeeded
        # says what it found, so a reader of either record is not left deducing
        # a failure from a silence. Both halves are guarded in their own right,
        # and this one is guarded again: reporting a failure may not become a
        # second one.
        try:
            write_problem = _say_inspection(
                run_dir,
                f"{label}: it could not run: {error}",
                position=inspection.POSITION_POST_STORY,
                findings=0, filed=0, dropped=0,
                scope_files=0, invocations=0,
                # No invocation was made, so no filed query answered for this
                # run. False is the honest reading; the vacuous true an empty
                # scope list would give would say dedupe ran when nothing asked.
                dedupe_ran=False,
                # And no invocation means no findings artifact, so the
                # inspection was not made. Stated by the caller that knows it
                # made none rather than derived from the drops, which record
                # only what an invocation that *was* made failed to deliver.
                # No floor is stated: nothing here says one was resolved.
                inspection_made=False,
            )
            commit_record(run_dir, target_root, config, story_id,
                          write_problem=write_problem)
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


def _inspect_after_story(run_dir: Path, target_root: Path, config: dict,
                         harness_root: Path, story_id: str, stages,
                         *, runner) -> None:
    """The body of the above, so the guard has one thing to guard."""
    label = f"post-story inspection of {story_id}"
    position = inspection.POSITION_POST_STORY
    # No attempt: this inspection is made once, after the story completes,
    # so its block in the run's log names none. Bound as a local rather than
    # spelled at the call, so both positions reach the scope through one call
    # shape and only what each binds differs.
    attempt = None
    prepared = _prepare(
        run_dir, target_root, config, harness_root, story_id, stages,
        position=position, attempt=attempt,
    )
    if prepared.bound is None:
        if prepared.off:
            # The cap at `SWITCHED_OFF` is the mechanism switched off on
            # purpose: no invocation, no event, no commit, and an events.log
            # byte-for-byte what it was.
            return
        # Named in the record rather than refused. The run completes with the
        # status it would have had with the inspection switched off, which is
        # what a total function's answer to a bad bound has to be.
        # No floor is stated: a file cap or bounds that could not be used, or
        # nothing in scope, resolved none.
        write_problem = _say_inspection(run_dir, f"{label}: {prepared.problem}",
                                        position=position,
                                        findings=0, filed=0, dropped=0,
                                        scope_files=0, invocations=0,
                                        dedupe_ran=False,
                                        inspection_made=False)
        commit_record(run_dir, target_root, config, story_id,
                      write_problem=write_problem)
        return

    scope, result, took, detail, index = _invoke(
        prepared, run_dir, target_root, config, harness_root, story_id,
        POST_STORY_FRAMING, runner, position=position,
    )

    # The cap on briefs, the enqueue and the ways a finding can be dropped on
    # the way to the queue are all `inspection.file_findings`'s, so this
    # producer files under exactly the terms the broad mode does — one brief
    # cap, one queue call, one set of named reasons — rather than under a
    # second copy of them. It is also why nothing here names the queue.
    filed, over = inspection.file_findings(
        target_root, result.found, prepared.bound.max_findings,
        # The same floor, resolved from the same key by the same `bounds` call
        # the broad mode makes, and the one value the Inspector was told and
        # the report and the record below state. `file_findings` has no
        # default for it, so a producer has to hand over the bound it holds.
        min_severity=prepared.bound.min_severity,
        # The failed keys from the one read of the local queue the inspection
        # made before invoking, so a brief this filing writes over a terminal
        # failure is marked, and said beside the others in the run's own
        # events.log. A queue that could not be read holds no failed keys and
        # `_report` says it could not be read.
        failed=index.failed,
        # Each finding carries the answer the inspection already held for its
        # scope, so the other identities its queue entry carries are worked
        # out without asking the tracker again.
        harness_root=harness_root,
        kinds_file=harness_config.brief_categories_file(
            target_root, config, harness_root),
    )
    report = inspection.Report(
        scopes=(scope,),
        # What the scope made, which is two where the first invocation
        # produced no findings artifact and was made again.
        invocations=result.invocations,
        filed=filed,
        dropped=tuple(result.dropped) + tuple(over),
        dedupe=(result.dedupe,) if result.dedupe is not None else (),
        cost_usd=result.cost_usd,
        scope_files=result.scope_files,
        min_severity=prepared.bound.min_severity,
        area_suggestions=tuple(result.area_suggestions),
        unaccounted=tuple(result.unaccounted),
        unaccounted_said=story_brief.unaccounted_report(
            result.unaccounted, story_brief.kind_list(
                harness_root,
                harness_config.brief_categories_file(
                    target_root, config, harness_root))),
    )
    write_problem = _report(run_dir, target_root, config, story_id, label,
                            prepared, report, result, 0,
                            duration_seconds=took, index=index, files=True,
                            position=position, cost_attempt=COST_ATTEMPT,
                            detail=detail)
    commit_record(run_dir, target_root, config, story_id,
                  write_problem=write_problem)


# The same guarantee, made again for the caller that runs inside the stage
# loop rather than after it. It returns nothing, raises on no path, and
# declares no parameter by which a caller could be told to stop — and moving
# the inspection inside the loop a retry re-enters does not weaken that: no
# stage outcome is conditional on it having worked, and there is no value here
# for a coordinator branch to read.
def inspect_before_stage(run_dir: Path, target_root: Path, config: dict,
                         harness_root: Path, story_id: str, stages,
                         *, artifact: str, attempt: int,
                         effort: str | None = None,
                         runner=None, owned=None) -> None:
    """Inspect this attempt's change, ahead of the stage that judges it.

    `owned` is every file the story has changed over the whole run, as
    `story_coordinator.changed_over_the_run` reads it: a finding naming one of
    them is the story's own. None, as for a caller that predates it, decides
    from the files the scope was expanded from, which is what this attempt's
    stages recorded. Which files are read, and how many, is unchanged.

    Called from the stage loop, immediately before a stage that declares an
    inspection is entered, and once per attempt — the artifact this writes is
    what says the attempt has been inspected, so a self-route or a correction
    pass re-entering that stage within the attempt renders what is already
    there and a retry, which means the code changed, inspects again. A paused
    run that paused at, or is resumed at, that stage before the attempt's
    first verdict inspects again too: the coordinator sets the attempt's
    records aside on that resume, by their names and never by what they say,
    so this is called once more for the same attempt. A pause after that
    verdict is not inspected again, because the attempt's decisions record
    says this call had finished and the resume keeps its records.

    What it does with what it finds is the whole of the difference from the
    post-story mode. A finding whose subject is among the files the story
    changed is written to `artifact` for the stage to read: a review comment on
    a change belongs to the change that produced it, and the stage about to
    judge that change is the only one still able to act on it. Every other
    finding is written to the held artifact beside the findings record and
    filed once, whichever attempt held it, by `file_at_completion` when the
    run completes — through the same floor, the same brief cap, the same
    dedupe and the same queue a filing from anywhere else goes through —
    unless a verdict shown it says it is already fixed or the same as
    another. A slug the run already follows, used for a finding sharing no
    file with the one it follows under that slug, is settled first, by
    `settle_names` — to the name the run numbered from it for a finding it
    shares a file with, or to a new number — and said in events.log.

    **It supplies and does not decide.** Nothing here fails a run, forces a
    retry, spends a correction pass or is read by any coordinator branch; the
    stage that reads the artifact triages it on the terms it already triages
    findings on.

    It makes **no commit of its own**. The record it writes is carried by the
    run's completion, escalation or pause commit, and an inspection commit at
    HEAD here would sit where `_complete` reads HEAD to recognise a resumed
    escalation.

    `effort` is how hard the one invocation thinks, threaded down to it from the
    workflow's own `inspection` declaration and decided nowhere here. It is
    defaulted so a caller that supplies none — the broad mode, and every caller
    that predates the key — invokes exactly as it did before, and it is the
    inspection's own value rather than the value the stage carrying the
    declaration runs at.
    """
    label = f"inspection of the change made by {story_id}"
    try:
        _inspect_before_stage(
            run_dir, target_root, config, harness_root, story_id, stages,
            artifact=artifact, attempt=attempt, effort=effort, runner=runner,
            owned=owned,
        )
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(
            f"the pre-stage inspection could not run: {error}", file=sys.stderr
        )
        try:
            _say_inspection(
                run_dir, f"{label}: it could not run: {error}",
                position=inspection.POSITION_PRE_STAGE,
                findings=0, filed=0, dropped=0,
                scope_files=0, invocations=0, dedupe_ran=False,
                inspection_made=False,
            )
            # The stage is told the inspection could not be made rather than
            # being handed nothing: an absence a reader takes for agreement is
            # the failure this record exists against.
            write_findings(
                run_dir, artifact, attempt, story_id, ran=False,
                reason=f"the inspection could not run: {error}",
            )
            # An empty held artifact, so the attempt holds a record saying it
            # inspected and found nothing about other files: an inspection
            # that was attempted and could not run has nothing to file of its
            # own, and the line above already says why. What earlier
            # inspections of the run found is still followed and filed from
            # their own records.
            write_held(run_dir, artifact, attempt, story_id)
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


def _inspect_before_stage(run_dir: Path, target_root: Path, config: dict,
                          harness_root: Path, story_id: str, stages,
                          *, artifact: str, attempt: int,
                          effort: str | None, runner, owned=None) -> None:
    """The body of the above, so the guard has one thing to guard."""
    label = f"inspection of the change made by {story_id}"
    position = inspection.POSITION_PRE_STAGE
    prepared = _prepare(
        run_dir, target_root, config, harness_root, story_id, stages,
        position=position, attempt=attempt,
    )
    if prepared.bound is None:
        reason = prepared.problem or SWITCHED_OFF_REASON
        if not prepared.off:
            # No floor is stated: nothing that resolved one was reached.
            _say_inspection(run_dir, f"{label}: {prepared.problem}",
                            position=position,
                            findings=0, filed=0, dropped=0,
                            scope_files=0, invocations=0, dedupe_ran=False,
                            inspection_made=False)
        # Written on this path too, and on the switched-off path as well: the
        # stage reads a statement of why there is nothing rather than an
        # absence it would have to interpret, and the presence of the file is
        # what keeps the once-per-attempt rule one rule rather than two.
        write_findings(run_dir, artifact, attempt, story_id, ran=False,
                       reason=reason)
        return

    scope, result, took, detail, index = _invoke(
        prepared, run_dir, target_root, config, harness_root, story_id,
        PRE_STAGE_FRAMING, runner, effort=effort, position=position,
        attempt=attempt,
    )

    # A reused name is settled here, after the check for what is already
    # filed — which went by the name the Inspector gave — and before the
    # findings are split and recorded, so every record, prompt and line after
    # this carries the settled name, the area suggested for the finding
    # included.
    found, renamed = settle_names(
        result.found, _known_files(
            run_dir, artifact,
            shape=brief_shape(target_root, config, harness_root)))
    if renamed:
        names = dict(renamed)
        result = replace(result, found=found, area_suggestions=[
            replace(one, slug=names.get(one.slug, one.slug))
            for one in result.area_suggestions])
        _note(run_dir,
              f"{label}: the inspection of attempt {attempt} used a name the "
              f"run already follows for a finding about other files, so each "
              f"such finding is followed by the name the run numbered from it "
              f"for the finding it shares a file with, or by a new one: "
              + "; ".join(f"{old} is followed as {new}" for old, new in renamed))
    changed = (set(prepared.found.changed) | set(owned)
               if owned is not None else prepared.found.changed)
    own, others = about_the_change(result.found, changed)

    # The findings that are not about this story's own change are *held* for
    # the run's completion rather than filed: nothing an inspection finds
    # during a run reaches the queue until the run completes, because a retry's
    # inspection re-finds a defect under a rephrased key and a brief filed per
    # attempt was one defect filed once per attempt. They are written as the
    # Inspector wrote them, so `file_at_completion` files exactly what a filing
    # here would have filed — through the same call, the same floor, the same
    # cap, the same named drop reasons and the same queue — once for the run.
    write_held(run_dir, artifact, attempt, story_id,
               findings=[one.finding for one in others],
               area_suggestions=tuple(result.area_suggestions),
               # The suggestions the reader refused travel too, as their drop
               # details: the completion filing's area gate reads a refusal
               # as evidence of a vocabulary exactly as this inspection's
               # own gate does, and without them a run whose every held
               # brief named no area beside one refused suggestion would be
               # reported at completion as a target declaring no areas.
               refused_area_suggestions=[
                   one.detail for one in result.dropped
                   if one.reason == inspection.UNUSABLE_SUGGESTION
               ])
    report = inspection.Report(
        scopes=(scope,),
        # What the scope made, which is two where the first invocation
        # produced no findings artifact and was made again.
        invocations=result.invocations,
        filed=(),
        dropped=tuple(result.dropped),
        dedupe=(result.dedupe,) if result.dedupe is not None else (),
        cost_usd=result.cost_usd,
        scope_files=result.scope_files,
        min_severity=prepared.bound.min_severity,
        area_suggestions=tuple(result.area_suggestions),
    )
    write_problem = _report(run_dir, target_root, config, story_id, label,
                            prepared, report, result, len(own), len(others),
                            duration_seconds=took, index=index, files=False,
                            position=position,
                            # This inspection spends during the run, once per
                            # attempt, so its cost is recorded against the
                            # attempt it inspected rather than at attempt 0.
                            cost_attempt=attempt, detail=detail)
    if write_problem and not _segment_holds_record(target_root, config,
                                                   story_id):
        # This inspection commits no record of its own — the completion
        # commit carries it — so a record that was never written has no
        # commit to be noted against. It is named here instead, so the line
        # missing from the corpus is said on the path every real run takes
        # and not only on the post-story one. The segment files decide, as
        # they do in `commit_record`, and the swallowed text is only the
        # cause: the append projects the record before it prints, so a raise
        # out of it after the projection leaves the record on disk, and a
        # note saying it was not written would name a record the history
        # holds. After `_report`, so the holding above is not cost by it,
        # and before the findings record, which is written last for the same
        # reason.
        _problem_note(run_dir, f"inspection record of {story_id} NOT "
                               f"written: {write_problem}")
    # Last, so a failure to write the record cannot cost the holding above it.
    # What this record holds is each finding about the story's own change
    # exactly as the Inspector wrote it — title, body, severity and paths
    # unchanged — with one addition where the Inspector named no workflow: the
    # workflow the inspection supplied and the mark saying it was supplied.
    # Nothing is appended to the body. The sentence a filed brief carries
    # about a supplied workflow is written for someone planning the brief, so
    # it is appended where a finding becomes a filed brief, and a routed
    # finding the verdict leaves is filed with it then; nothing here rewrites,
    # rates or summarises a finding, because every finding the stage is given
    # is the Inspector's reading rather than the coordinator's. What the stage
    # is handed is composed from this record by `findings_handed_over`: the
    # findings it keeps, unchanged, and — only where the reading left entries
    # out, or could not read the record at all — a statement of the
    # coordinator's own in a field the Inspector never writes, beside the
    # findings or in place of the record.
    if inspection.was_made(result.dropped):
        write_findings(
            run_dir, artifact, attempt, story_id, ran=True,
            findings=[one.finding for one in own],
        )
    else:
        # Neither invocation produced a findings artifact, so there is nothing
        # the Inspector said about this change — and `ran` true with an empty
        # findings list is the shape that says it looked and found nothing.
        # This is the shape the exception path above already writes and the
        # one `prompts/verifier-layer.md` already tells the verifier how to
        # read: ran false is no inspection was made. Whether it was made is
        # the one predicate the summary line and the cross-run boolean are
        # decided by, so what this record says and what the run said about
        # itself cannot differ.
        write_findings(
            run_dir, artifact, attempt, story_id, ran=False,
            reason=inspection.not_made_detail(result.dropped),
        )


# --------------------------------------------------------------------------
# Accounting for what was routed, after the verdict
# --------------------------------------------------------------------------
#
# A finding routed to the story is written to the artifact above and read by
# the stage that judges the change — and, before what follows existed, by
# nothing after the verdict. A finding the verifier declined to act on was
# therefore neither fixed nor filed. What follows records a declined finding as the
# remainder, and the filing at the run's completion sends what every attempt
# left, each finding once, where a declined finding went before the inspection was moved
# ahead of the verifier: to the backlog, as a brief, through the same call
# every other producer files through. The verifier's judgement is not touched;
# what changes is that declining no longer deletes — and that nothing is filed
# until the run completes, so a defect declined on three attempts is filed
# once rather than three times under three rephrased keys.
#
# Since story-164 the verdict may also say *why* it left a routed finding, in
# an optional `declined_findings` array naming a slug and a reason, and the
# accounting carries that reason beside each left finding — or the fact that
# none was given. The verifier's prompt makes correcting or repairing a routed
# finding the default and declining the exception that is recorded; this is
# where the record lands. It enforces nothing and stops no run: a finding left
# with a reason and one left in silence are both the remainder, both filed at
# completion, and told apart in the artifact, the event and — since story-238
# — the brief itself, which closes with what the verification made of it.
#
# A declined entry may also drop the finding rather than leave it to be filed,
# through one of two explicit fields that must carry words: not_worth_filing,
# for a correct finding too small to be worth either cheap route, and
# wrong_on_the_evidence, for a finding the verification established does not
# hold. It may restate the finding, so the brief carries the verification's
# words in place of the Inspector's under the key it always had. A drop field
# or a restatement present without words drops and restates nothing and is
# recorded as unreadable, so the finding is filed and every place that reports
# it says a drop was asked for and could not be read. The verdict's judgement
# of every finding it left lives in the run directory only until completion,
# when the judgement log takes a copy that outlives it.
#
# Since story-309 an entry may also raise the finding it names, in `finding`,
# where nothing else in the verdict does: a finding named only to be left. It
# sends the story nowhere. It is kept among the checking stage's own by the
# one rule, whichever attempt or stretch of the run named it, and at completion
# it is listed where the entry dropped it and filed where it classified it. The
# entry is a decline whatever its reason says: one whose reason is blank is
# decided by its other fields, and recorded as left with no reason given.


#: What a location must name for a routed finding to count as acted on: the
#: finding's slug, as one whole token. Slug matching rather than file matching
#: is deliberate — a correctable finding about a docstring in a file must not
#: count as acting on a defect the Inspector found in the same file, which
#: would be the silent loss this accounting exists to close, one layer down.
_TOKEN_BOUNDARY = re.compile(r"[^A-Za-z0-9_-]+")


def _tokens(location) -> frozenset:
    """The slug-shaped tokens a verdict entry's location carries."""
    if not isinstance(location, str):
        return frozenset()
    return frozenset(one for one in _TOKEN_BOUNDARY.split(location) if one)


def _slug_of(finding) -> str:
    try:
        slug = finding.get("slug")
    except AttributeError:
        return ""
    return slug if isinstance(slug, str) else ""


def verdict_locations(verdict) -> tuple:
    """Every location the verdict names, on a blocking issue, a correctable
    finding or a repairable finding, as the verdict wrote it.

    A repairable finding counts for the reason a correctable one does: it is
    an entry the verdict raised to have something acted on, so a routed
    finding whose slug it names was acted on rather than declined, and is not
    filed as a brief once the run starts the fix it asks for. A fix asked for
    and never started is read as left by the accounting's readers.
    """
    return tuple(entry.get("location") for entry in verdict_entries(verdict))


def verdict_entries(verdict) -> tuple:
    """Every entry the verdict wrote on a blocking issue, a correctable
    finding or a repairable finding, as it wrote them — the entries whose
    locations `verdict_locations` reads, kept whole where a reader needs more
    of an entry than its location.
    """
    if not isinstance(verdict, dict):
        return ()
    entries: list = []
    for key in ("blocking_issues", "correctable_findings", "repairable_findings"):
        for entry in verdict.get(key) or ():
            if isinstance(entry, dict):
                entries.append(entry)
    return tuple(entries)


def names_a_slug(location, slugs) -> bool:
    """Whether one verdict entry's location names any of `slugs`.

    The one rule that decides a location names a slug, shared by the
    accounting — through `entry_names_key`, which reads an entry's location by
    it — and by the wording of the re-entry events so the two cannot count
    differently. A slug is matched as a whole token of the location — a slug
    that is a prefix of another is not the other — and by nothing else: not the
    file, not the line, not the finding's title.
    """
    return bool(_tokens(location) & frozenset(slugs))


#: The field a verdict entry the checking stage raised itself carries for the
#: judgements a brief needs: its slug, title, category, severity, confidence
#: and effort, in a brief's own vocabulary. Read only where the run leaves the
#: finding, to file it as a brief.
CLASSIFICATION = "classification"


def own_finding_key(finding, routed_slugs=()) -> str:
    """The key a finding the checking stage raised itself is followed by
    across the verdicts of an attempt and across the stretches of a resumed
    run, or "" for an entry that is not one.

    An entry whose location names a routed slug is the inspection's finding
    and has no key of its own. Otherwise the key is the slug of its own its
    classification carries — the prompts ask for it in the location as well,
    derived by the rule the Inspector's slugs follow, so a later stretch's fix
    of the same defect is recognised whether its inspection routed it under
    that slug or its checking stage raised it again — and failing that its
    location: a finding with no slug of its own is followed by its location,
    which is all that can be read of it. An entry carrying neither has no key
    and is followed by nothing.
    """
    if not isinstance(finding, dict):
        return ""
    location = finding.get("location")
    if any(names_a_slug(location, (slug,)) for slug in routed_slugs
           if isinstance(slug, str) and slug):
        return ""
    classification = finding.get(CLASSIFICATION)
    if isinstance(classification, dict):
        slug = classification.get("slug")
        if isinstance(slug, str) and slug.strip():
            return slug.strip()
    return location if isinstance(location, str) and location.strip() else ""


def names_key(location, key) -> bool:
    """Whether a verdict entry's location names a finding's key.

    A routed slug, or a slug of the checking stage's own, is named as a whole
    token by `names_a_slug`; a key that is a location — a finding of the
    checking stage's own carrying no slug — is named by being that location.
    """
    if not (isinstance(key, str) and key):
        return False
    return location == key or names_a_slug(location, (key,))


def entry_names_key(entry, key) -> bool:
    """Whether one verdict entry names a finding's key — the one reading of
    naming the accounting, the owed-file check and a postponement's answer
    all decide by.

    An entry names `key` where its location does, by `names_key`, or where the
    key it would be followed by is `key`: a finding the checking stage raised
    itself is followed by the slug its classification carries, so an entry
    carrying that slug names it whether or not its location spells the slug
    too. Deciding by the location alone would read the identical entry raised
    on a later verdict as naming nothing, and lose the finding it is about.
    """
    if not (isinstance(entry, dict) and isinstance(key, str) and key):
        return False
    return (names_key(entry.get("location"), key)
            or own_finding_key(entry) == key)


def acted_on_by(findings, verdict, *, refused_slugs=()) -> tuple[list, list]:
    """Split routed findings into what the verdict acted on and the rest.

    Returns `(acted_on, remainder)`, in the order given. A finding is acted on
    when the verdict names its slug in the location of a blocking issue, a
    correctable finding or a repairable finding; every other finding is the
    remainder, including one
    the verdict named by file alone and one carrying no slug at all — a
    finding nothing can name is a finding nothing acted on, and filing it is
    the loss-free reading.

    `refused_slugs` names the routed slugs the coordinator refused a file of:
    a fix spanning files is one repairable finding per file sharing one slug,
    and where a bound refused one of them the accepted sibling still names the
    slug in its location. Such a finding is left, whatever its other files
    did, because the pass repairs only the accepted files and the brief the
    completion filing writes is the record of the rest. Empty by default, so
    a verdict carrying no refusal is split exactly as before the parameter
    existed.

    No run path calls it. The accounting asks `_decide` directly, on every
    verdict of an attempt and for both kinds of finding; this function is a
    pure statement of that rule's first-verdict split — `_decide` over an
    attempt nothing has been said about yet — kept so the split can be held
    directly by tests the way the partition tests hold `about_the_change`,
    and written over `_decide` rather than beside it so it is not a second
    statement of what acted on means.
    """
    facts = _Facts.of(verdict, refused_slugs=refused_slugs)
    acted: list = []
    remainder: list = []
    for one in findings:
        slug = _slug_of(one)
        entry = (_decide(slug, None, default=True, facts=facts)[0]
                 if slug else {})
        (acted if entry is None else remainder).append(one)
    return acted, remainder


def declined_reasons(verdict) -> dict:
    """The reason the verdict's `declined_findings` gives for each slug.

    A mapping from slug to reason, read off the verdict's optional
    `declined_findings` array. An entry that is not a mapping, whose slug is
    not a non-empty string, or whose reason is not a string carrying words
    contributes nothing. The verdict schema refuses an entry missing either,
    or giving either as something other than text, before a verdict reaches
    here, and reading defensively is what keeps the accounting total over a
    verdict it was handed anyway; it admits a blank reason, which is a reason
    not given. An entry contributing none may still decline its finding by
    what else it carries, which is `_Facts.declines`' to say. The first entry
    naming a slug with a reason wins.
    Nothing routes on the answer. It is read into the accounting artifact and
    worded into its event, and a slug it carries that no accepted entry of the
    same verdict names is left by that verdict, on every verdict of the
    attempt, with these words as its reason: the latest decline decides.
    """
    if not isinstance(verdict, dict):
        return {}
    reasons: dict = {}
    for entry in verdict.get("declined_findings") or ():
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        reason = entry.get("reason")
        if not (isinstance(slug, str) and slug):
            continue
        if not (isinstance(reason, str) and reason.strip()):
            continue
        reasons.setdefault(slug, reason)
    return reasons


#: The two fields of a declined entry that drop the finding, each mapped to the
#: drop reason the filing at completion names it under: the drop for a correct
#: finding too small to be worth either cheap route, and the drop for a finding
#: the verification established is wrong on the evidence.
NOT_WORTH_FIELD = "not_worth_filing"
WRONG_FIELD = "wrong_on_the_evidence"
DROP_FIELDS = {
    NOT_WORTH_FIELD: inspection.NOT_WORTH_FILING,
    WRONG_FIELD: inspection.WRONG_ON_THE_EVIDENCE,
}

#: The field of a declined entry that restates the finding in the
#: verification's own words: a body, and a title where the framing is in the
#: title too. The brief filed for the finding carries them in place of the
#: Inspector's; the slug, category and paths it is filed under are untouched.
RESTATEMENT_FIELD = "restatement"


def _readable_text(value):
    """A drop field's words, or None where it carries none it can be read by."""
    return value if isinstance(value, str) and value.strip() else None


def _readable_restatement(value):
    """A restatement as the brief will carry it, or None where it is unusable:
    not a mapping, no body with words, or a title given that is not text with
    words. An unusable restatement leaves the Inspector's words filed.
    """
    if not isinstance(value, dict):
        return None
    body = _readable_text(value.get("body"))
    if body is None:
        return None
    readable = {"body": body}
    if "title" in value:
        title = _readable_text(value.get("title"))
        if title is None:
            return None
        readable["title"] = title
    return readable


_FIELD_READERS = {
    NOT_WORTH_FIELD: _readable_text,
    WRONG_FIELD: _readable_text,
    RESTATEMENT_FIELD: _readable_restatement,
}

#: The verifier's two answers that settle a finding without filing it, each a
#: field of a declined entry: the words showing the problem is no longer
#: there, and the slug of the other finding that reports the same problem.
#: Neither files a brief. `already_fixed` settles every part of the fix still
#: owed; `same_as` passes what is owed to the finding it names, which is the
#: one accounted for from then on. An answer the run cannot use leaves the
#: finding to be filed, and the field is recorded among the ones that could
#: not be read.
ALREADY_FIXED_FIELD = "already_fixed"
SAME_AS_FIELD = "same_as"
ANSWER_FIELDS = (ALREADY_FIXED_FIELD, SAME_AS_FIELD)


def verifier_answers(verdict) -> tuple[dict, dict, dict]:
    """The verdict's `already_fixed` and `same_as` answers, each by the slug
    of the entry carrying it, and, for each slug, the answer fields present
    and unreadable: an `already_fixed` with no words, or a `same_as` that is
    not a slug. The first readable answer of a slug wins, on `declined_field`'s
    terms. Whether a readable answer can be used is the accounting's to ask.
    """
    fixed: dict = {}
    same: dict = {}
    unreadable: dict = {}
    if not isinstance(verdict, dict):
        return fixed, same, unreadable
    for entry in verdict.get("declined_findings") or ():
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        if not (isinstance(slug, str) and slug):
            continue
        if ALREADY_FIXED_FIELD in entry:
            words = _readable_text(entry.get(ALREADY_FIXED_FIELD))
            if words is None:
                unreadable.setdefault(slug, []).append(ALREADY_FIXED_FIELD)
            else:
                fixed.setdefault(slug, words)
        if SAME_AS_FIELD in entry:
            other = _readable_text(entry.get(SAME_AS_FIELD))
            if other is None:
                unreadable.setdefault(slug, []).append(SAME_AS_FIELD)
            else:
                same.setdefault(slug, other.strip())
    return fixed, same, {
        slug: tuple(field for field in fields
                    if not (field == ALREADY_FIXED_FIELD and slug in fixed)
                    and not (field == SAME_AS_FIELD and slug in same))
        for slug, fields in unreadable.items()}


def declined_field(verdict, field: str) -> tuple[dict, frozenset]:
    """What the verdict's `declined_findings` carry under one named field, by
    slug, and the slugs for which that field was present and could not be read.

    The one defensive reader of an optional field of a declined entry, so the
    two drops and the restatement are read by one rule rather than three
    copies of it. An entry that is not a mapping, or whose slug is not a
    non-empty string, contributes nothing, on the terms `declined_reasons`
    states; the first entry whose field can be read wins. A field present on an
    entry and unreadable — a drop field empty or only whitespace, a
    restatement with no body carrying words — is reported in the second value
    for its slug, unless another entry naming the slug carries the field in a
    form that can be read. A value of the wrong type is read as unreadable too,
    defensively, though a run never hands one here: the verdict schema types
    each field, and a verdict carrying one is refused before any accounting. The presence of a slug in the first value is the
    whole of what the field does: a drop or a restatement is never read out of
    the prose of a reason, so the coordinator stays deterministic, and a field
    present without words does nothing but be reported.
    """
    read = _FIELD_READERS[field]
    if not isinstance(verdict, dict):
        return {}, frozenset()
    values: dict = {}
    unreadable: set = set()
    for entry in verdict.get("declined_findings") or ():
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        if not (isinstance(slug, str) and slug) or field not in entry:
            continue
        value = read(entry.get(field))
        if value is None:
            unreadable.add(slug)
        else:
            values.setdefault(slug, value)
    return values, frozenset(unreadable - set(values))


def not_worth_filing_texts(verdict) -> dict:
    """What the verdict's `declined_findings` said was not worth filing, by slug.

    `declined_field` over `not_worth_filing`: a finding whose slug this mapping
    carries is dropped rather than filed, as a correct finding too small to be
    worth either cheap route. It is one of the two drops — the other is the
    drop as wrong on the evidence, read by the same reader — and a field
    present without words drops nothing.
    """
    return declined_field(verdict, NOT_WORTH_FIELD)[0]


def unreadable_fields(verdict) -> dict:
    """For each slug, the optional fields of its declined entry that were
    present and could not be read — either drop, or the restatement — in the
    order `_FIELD_READERS` names them. Empty where every field could be read.
    """
    found: dict = {}
    for field in _FIELD_READERS:
        for slug in declined_field(verdict, field)[1]:
            found.setdefault(slug, []).append(field)
    return {slug: tuple(fields) for slug, fields in found.items()}


#: The fields by which a declined entry raises the finding it names, where no
#: entry of the verdict already holds it and the run follows no finding under
#: its slug, whichever attempt, entry or pause found or raised it: the
#: finding in full, and the files it is about. The first one's presence, with words, is the signal. The entry
#: may carry a `CLASSIFICATION` beside them, as a finding raised in an entry
#: does.
RAISED_FIELD = "finding"
RAISED_PATHS = "paths"

#: Where one verdict raised a finding of the checking stage's own in several
#: entries sharing one slug, as it raises a wrong statement once in every file
#: that makes it: the key, inside the first of those entries, the run keeps the
#: others under. The entry for a file a bound refused is kept under it too,
#: while that file is owed, beside the entries a later verdict raised for
#: other files. Present only where there are others.
RAISED_ELSEWHERE = "raised_elsewhere"


def raised_together(entries) -> dict:
    """One finding of the checking stage's own as the run keeps it, from the
    entries that raised it, of which there is at least one: the first, with
    the others in a list under `RAISED_ELSEWHERE`, each as it was written. A
    finding raised in one entry is that entry and nothing else.
    """
    first, *others = entries
    return {**first, RAISED_ELSEWHERE: others} if others else first


def entries_raising(finding) -> tuple:
    """The entries a finding `raised_together` kept was raised in, the first
    of them leading, each as it was written: the first without the list of
    the others, so what this answers can be gathered again and no entry ends
    up held inside another.
    """
    others = finding.get(RAISED_ELSEWHERE)
    first = {name: value for name, value in finding.items()
             if name != RAISED_ELSEWHERE}
    return (first, *(one for one in (others if isinstance(others, list) else ())
                     if isinstance(one, dict)))


def raised_only_to_be_left(verdict) -> dict:
    """The findings the verdict's `declined_findings` raise themselves, keyed
    by the slug each entry names, as the accounting keeps them.

    Each is the finding's words under `RAISED_FIELD`, the files it is about
    under `RAISED_PATHS` — empty where the entry names none — and the
    classification where the entry carries one, under the entry's own slug,
    which is the one the finding is followed by. An entry whose slug is not a
    non-empty string, or whose finding is absent or carries no words, raises
    nothing, and the first entry raising a slug wins, on the terms
    `declined_field` reads its fields by. What the entry's reason says is no
    part of this: one with a blank reason raises its finding too. Whether the
    run already follows a finding under the slug, in any attempt, entry or
    pause, when these words are not used, is the accounting's to ask.
    """
    found: dict = {}
    if not isinstance(verdict, dict):
        return found
    for entry in verdict.get("declined_findings") or ():
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        words = _readable_text(entry.get(RAISED_FIELD))
        if not (isinstance(slug, str) and slug) or words is None or slug in found:
            continue
        paths = entry.get(RAISED_PATHS)
        one = {RAISED_FIELD: words, RAISED_PATHS: [
            path for path in (paths if isinstance(paths, list) else ())
            if isinstance(path, str) and path.strip()]}
        classification = entry.get(CLASSIFICATION)
        if isinstance(classification, dict):
            one[CLASSIFICATION] = {**classification, "slug": slug}
        found[slug] = one
    return found


def named_only_to_be_left(finding) -> bool:
    """Whether a finding of the checking stage's own, as the accounting keeps
    it, is one a declined entry raised rather than one the verdict raised in
    an entry of its own. Such an entry always says where the finding is; a
    declined entry gives the finding's words and names its files and no
    location. A finding the Inspector wrote names files and no location too,
    and carries its words as a brief does, so it is not one.
    """
    return (isinstance(finding, dict) and RAISED_FIELD in finding
            and RAISED_PATHS in finding and "location" not in finding)


def declined_accounting(remainder, reasons, dropped=None,
                        abandoned=None, wrong=None, restated=None,
                        unreadable=None) -> list:
    """One entry per finding the verdict left, saying why or that nothing said.

    Each carries the finding's slug and `reason_given`; the reason itself is
    present only where `declined_findings` gave one for that slug, so the
    marker that none was given is the boolean and not an empty string a reader
    could mistake for a reason that happened to be blank. A finding carrying
    no slug cannot have been declined by name and is recorded as declined
    without a reason.

    `dropped` is the mapping `not_worth_filing_texts` returns, and an entry
    whose slug it carries records `dropped` true beside the verdict's own
    words in `not_worth_filing` — a finding the run drops rather than files,
    recorded here so the accounting says which of the two a left finding was
    and the completion line can name it. A caller passing none records every
    left finding as not dropped, which is what a verdict carrying the field
    nowhere means, and an entry not dropped carries the boolean false and no
    text, on the terms `reason_given` beside it already takes.

    `abandoned` is the mapping the coordinator supplies for the routed slugs a
    spent pass allowance refused a pass for, and an entry whose slug it carries
    records `abandoned` true beside those words in `abandoned_because`. It is a
    marker rather than a reading of any reason's prose, for the reason `dropped`
    beside it is one: what became of a finding is decided by an explicit field
    and never by matching text. An abandoned finding is still left by the
    verdict and is still filed at the run's completion — the allowance refused
    the pass, not the finding — so it is recorded here beside the ones the
    verdict declined rather than in place of them, and the two markers say
    which of the two it was. A caller passing none records every left finding
    as not abandoned, which is what a verdict meeting no spent allowance means.

    `wrong`, `restated` and `unreadable` are the mappings `declined_field` and
    `unreadable_fields` return for the drop as wrong on the evidence, the
    restatement and the fields present but unreadable, recorded on the terms
    `_left_entry` states; a caller passing none records none of them.
    """
    dropped = dropped or {}
    abandoned = abandoned or {}
    wrong = wrong or {}
    restated = restated or {}
    unreadable = unreadable or {}
    return [
        _left_entry(
            slug,
            reason=reasons.get(slug, "") if slug in reasons else "",
            not_worth_filing=dropped.get(slug, "") if slug in dropped else "",
            abandoned_because=abandoned.get(slug, "") if slug in abandoned else "",
            wrong_on_the_evidence=wrong.get(slug, "") if slug in wrong else "",
            restatement=restated.get(slug) if slug in restated else None,
            unreadable=unreadable.get(slug, ()) if slug in unreadable else (),
        )
        for slug in (_slug_of(one) for one in remainder)
    ]


def _left_entry(slug: str, *, reason: str = "", not_worth_filing: str = "",
                abandoned_because: str = "", refused_files=(), owed=(),
                decision_rejected: bool = False,
                wrong_on_the_evidence: str = "", restatement=None,
                unreadable=(), decision_unread: str = "",
                already_fixed: str = "", same_as: str = "") -> dict:
    """The one shape of a left finding's entry, whichever verdict left it.

    Every writer of the accounting builds its entries here, so the fields a
    left finding records cannot come to differ by the path that wrote them.
    `owed` and `decision_rejected` are written on every entry, explicitly, in
    the convention `dropped` and `abandoned` already follow: an empty list and
    a false say that no part of the fix is owed and that no decision was
    rejected, which absence could not tell apart from an entry written before
    the fields existed. `owed` holds the parts of the fix nobody made, each a
    file and the kind of fix asked for in it as `fix_part` builds it, the
    parts in `owed` and the repairs in the files of `refused_files` together;
    an entry written before `owed` existed carries `refused_files` instead,
    which `owed_parts` reads as repairs owed in those files. Whether a later
    verdict can bring the finding back is read off these fields and never off
    a reason's prose.

    `already_fixed` and `same_as` are the verifier's two answers that settle a
    finding without filing it: the words showing the problem is no longer
    there, and the slug of the other finding reporting the same problem. Each
    is written only where given, as `decision_unread` is.

    The drop as wrong on the evidence, the restatement and what could not be
    read are written on the same terms: `dropped_as_wrong`, `restated` and
    `unreadable` on every entry, the evidence and the restatement only where
    given. `dropped` stays true for either drop, so every reader that asks
    whether a left finding is filed reads one field; which drop it was is
    `dropped_as_wrong`. An entry written before these fields existed carries
    none of them, and every reader takes their absence as a false, an empty
    list and no restatement.

    `decision_unread`, the mark saying a finding was left because what the
    verifications decided about it could not be read and on which ground, is,
    unlike every marker above, written only where it is given, never as an
    empty value on every entry. Its absence already says what an empty value would — left by
    a verdict or by a cause the coordinator decided — and that is how an
    entry written before the field existed must be read, so writing it on
    every entry would only change what every untouched run writes.
    """
    entry = {"slug": slug, "reason_given": bool(reason)}
    if reason:
        entry["reason"] = reason
    entry["dropped"] = bool(not_worth_filing or wrong_on_the_evidence)
    if not_worth_filing:
        entry["not_worth_filing"] = not_worth_filing
    entry["abandoned"] = bool(abandoned_because)
    if abandoned_because:
        entry["abandoned_because"] = abandoned_because
    entry[OWED_FIELD] = sorted_parts([
        *owed, *(fix_part(one, PART_REPAIR) for one in refused_files
                 if isinstance(one, str) and one)])
    entry["decision_rejected"] = bool(decision_rejected)
    entry["dropped_as_wrong"] = bool(wrong_on_the_evidence)
    if wrong_on_the_evidence:
        entry["wrong_on_the_evidence"] = wrong_on_the_evidence
    restatement = _readable_restatement(restatement)
    entry["restated"] = restatement is not None
    if restatement is not None:
        entry["restatement"] = restatement
    entry["unreadable"] = [one for one in (*_FIELD_READERS, *ANSWER_FIELDS)
                           if one in set(unreadable)]
    if decision_unread:
        entry[DECISION_UNREAD_FIELD] = decision_unread
    if already_fixed:
        entry[ALREADY_FIXED_FIELD] = already_fixed
    if same_as:
        entry[SAME_AS_FIELD] = same_as
    return entry


# --------------------------------------------------------------------------
# The parts of a fix
# --------------------------------------------------------------------------
#
# One part of a fix is one file and the kind of fix asked for in it. A verdict
# can ask for the code and the wording of one file to change, at two stages,
# so the file alone cannot be the part: making either would then settle both.
# Every part a verdict asks for is owed until the stage that makes it starts,
# whatever a later verdict asks for and whatever kept it from being made.

#: The field of a left entry, and of an entry of fixes not started, holding
#: the parts of the finding's fix nobody made.
OWED_FIELD = "owed"

#: The three kinds of fix a verdict asks for, one for each list of the verdict
#: an entry can come from: a repair of the code, a correction of the words,
#: and the fix a blocking issue sends a retry for.
PART_REPAIR = "repair"
PART_CORRECTION = "correction"
PART_BLOCKING = "blocking"

#: Which kind of fix an entry of each list of a verdict asks for.
PART_OF_LIST = {
    "repairable_findings": PART_REPAIR,
    "correctable_findings": PART_CORRECTION,
    "blocking_issues": PART_BLOCKING,
}

#: The key a verdict entry carries, once it has left the verdict, saying which
#: kind of fix it asks for: added by the coordinator to the entries of a note of
#: fixes to start and of what a carried pass hands the accounting, since a
#: pass record's findings do not say which list of the verdict they came from.
#: A verdict never writes it.
FIX_KIND = "fix_kind"


def fix_part(path, kind: str) -> dict:
    """One part of a fix: a file, and the kind of fix asked for in it."""
    return {"path": path if isinstance(path, str) else "", "kind": kind}


def entry_path(entry) -> str:
    """The file a verdict entry asks a fix of: its path where it names one,
    and otherwise the first file its location names, or "" for none.
    """
    if not isinstance(entry, dict):
        return ""
    path = entry.get("path")
    if isinstance(path, str) and path.strip():
        return path.strip()
    location = entry.get("location")
    if isinstance(location, str) and location.strip():
        return inspection.bare_path(location.strip().split()[0])
    return ""


def entry_kind(entry) -> str:
    """The kind of fix one entry asks for, read off the mark it was given when
    it left the verdict, or "" where it carries none — every entry a note
    written before the mark existed holds.
    """
    kind = entry.get(FIX_KIND) if isinstance(entry, dict) else None
    return kind if kind in PART_OF_LIST.values() else ""


def with_kind(entries, kind: str) -> list:
    """The entries, each marked as asking for `kind` of fix, so what they ask
    for is still known once they have left the verdict.
    """
    return [{**one, FIX_KIND: kind} for one in entries or ()
            if isinstance(one, dict)]


def verdict_entries_with_kind(verdict) -> list:
    """Every entry `verdict_entries` answers, each marked with the kind of fix
    the list it came from asks for.
    """
    if not isinstance(verdict, dict):
        return []
    return [one for name, kind in PART_OF_LIST.items()
            for one in with_kind(verdict.get(name), kind)]


def sorted_parts(parts) -> list:
    """Parts of a fix, each once, in a fixed order, so two records owing the
    same parts compare equal.
    """
    kept = {(one.get("path") or "", one.get("kind") or "")
            for one in parts or () if isinstance(one, dict)}
    return [fix_part(path, kind) for path, kind in sorted(kept)]


def owed_parts(entry) -> list:
    """The parts of a fix an entry records as owed: its `owed` list, or, for an
    entry written before that field existed, a repair owed in each file of its
    `refused_files`. An entry carrying neither owes none.
    """
    if not isinstance(entry, dict):
        return []
    owed = entry.get(OWED_FIELD)
    if isinstance(owed, list):
        return sorted_parts(owed)
    return sorted_parts(fix_part(one, PART_REPAIR)
                        for one in entry.get("refused_files") or ()
                        if isinstance(one, str) and one)


def parts_made_by(entries, key: str) -> list:
    """The parts of `key`'s fix the entries of one stage make: for each entry
    naming the finding, its file and the kind of fix it asks for. An entry
    carrying no kind makes every part owed in its file, as a note written
    before kinds existed is read.
    """
    return [fix_part(entry_path(one), entry_kind(one))
            for one in entries or ()
            if isinstance(one, dict) and entry_names_key(one, key)]


def strike_parts(owed, made) -> list:
    """What is still owed of a fix once the parts `made` were started: a part
    is struck off by one of the same file and kind, and by one of the same
    file carrying no kind.
    """
    made_keys = {(one["path"], one["kind"]) for one in made}
    whole_files = {one["path"] for one in made if not one["kind"]}
    return [one for one in sorted_parts(owed)
            if (one["path"], one["kind"]) not in made_keys
            and one["path"] not in whole_files]


def parts_said(parts) -> str:
    """The parts of a fix in words, for a brief and a line: each file with the
    kind of fix still to be made in it.
    """
    words = {PART_REPAIR: "the repair of", PART_CORRECTION:
             "the correction of the words of", PART_BLOCKING: "the fix of"}
    return "; ".join(
        f"{words.get(one['kind'], 'the fix of')} {one['path'] or 'the finding'}"
        for one in sorted_parts(parts))


@dataclass(frozen=True)
class Dropped:
    """One left finding a verdict dropped: its slug, the drop reason the filing
    names it under, and the verdict's own words for it — and, beside those, the
    left entry the drop was read from and the finding as written, both from
    the one attempt whose drop this is, so whoever keeps the drop keeps the
    finding it is about. The last two take no part in comparing two drops.
    """

    slug: str
    kind: str
    words: str = ""
    entry: dict | None = field(default=None, compare=False)
    finding: dict | None = field(default=None, compare=False)


def dropped_findings(declined, findings=None) -> tuple:
    """Which left findings the verdict dropped, each with its drop's kind and
    words, derived once over a list of left entries — an accounting's
    `declined` entries, or the checking stage's own left entries.

    The accounting artifact's lists and counts of dropped findings, the counts
    on the inspection-accounted line, and the drops the filing at completion,
    the completion report and the judgement log name — the inspection's and
    the checking stage's own alike — all read this, so none of them can
    disagree with another about which findings were dropped or on which
    ground. An entry whose slug is not a non-empty string is not a drop —
    nothing could exclude it from the filing by name, and filing it is the
    loss-free reading — and a slug's first entry wins. An entry carrying both
    drops is the drop as wrong, the stronger of the two judgements.

    Each drop carries the entry it was read from, and the finding as written:
    the entry's own `finding` where it holds one, as a left entry of the
    checking stage's own does, and otherwise the one `findings` — a mapping
    from slug to the finding, read from the same attempt — holds for its slug.
    """
    found: list = []
    seen: set = set()
    for entry in declined or ():
        if not isinstance(entry, dict):
            continue
        if not (entry.get("dropped") or entry.get("dropped_as_wrong")):
            continue
        slug = entry.get("slug")
        if not (isinstance(slug, str) and slug) or slug in seen:
            continue
        seen.add(slug)
        field_name = (WRONG_FIELD if entry.get("dropped_as_wrong")
                      else NOT_WORTH_FIELD)
        words = entry.get(field_name)
        written = entry.get("finding")
        if not isinstance(written, dict):
            written = (findings or {}).get(slug)
        found.append(Dropped(slug, DROP_FIELDS[field_name],
                             words if isinstance(words, str) else "",
                             entry=entry,
                             finding=written if isinstance(written, dict)
                             else None))
    return tuple(found)


def _unreadable_slugs(declined) -> tuple[list, list]:
    """The slugs of the left entries recording a drop asked for and not read,
    and of those recording a restatement given and not read, each in the
    order the entries were recorded, with no usable slug skipped.
    """
    drop: list = []
    restatement: list = []
    for entry in declined or ():
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        if not (isinstance(slug, str) and slug):
            continue
        fields = set(entry.get("unreadable") or ())
        if fields & set(DROP_FIELDS) and slug not in drop:
            drop.append(slug)
        if RESTATEMENT_FIELD in fields and slug not in restatement:
            restatement.append(slug)
    return drop, restatement


def _drop_kind(entry) -> str:
    """Which drop a left entry records — the drop reason — or "" for none, so
    a later verdict moving a finding between the two drops is noticed.
    """
    if not isinstance(entry, dict):
        return ""
    if entry.get("dropped_as_wrong"):
        return DROP_FIELDS[WRONG_FIELD]
    return DROP_FIELDS[NOT_WORTH_FIELD] if entry.get("dropped") else ""


def _drop_unread(entry) -> bool:
    """Whether a left entry records a drop field asked for and not read — so
    a later decline newly asking for a drop it gives no words for is noticed
    even where it leaves which drop the finding has as it was.
    """
    return (isinstance(entry, dict)
            and bool(set(entry.get("unreadable") or ()) & set(DROP_FIELDS)))


def _drop_moved(prior, entry) -> bool:
    """Whether a later decline changed what a left finding's entry says of its
    drop: which drop it has, or a drop it newly asked for and gave no words
    for. Either changes what the run does with the finding or why, so either
    is named in the amendment event.
    """
    return (_drop_kind(prior) != _drop_kind(entry)
            or (_drop_unread(entry) and not _drop_unread(prior)))


def routed_findings_named(locations, routed_slugs) -> int:
    """How many of the routed findings a set of verdict entries names.

    The re-entry events' number, counted over the **routed findings** and not
    over the entries, because a verdict raises an entry per location a repair
    has to reach and so names one finding several times: story-156's first
    repair pass carried seven entries naming three routed findings, and
    counting entries reported six of three — a number that cannot be true of
    the thing it counts. Counting findings is also what makes the claim in
    `names_a_slug` hold, that the events and the accounting cannot count
    differently: the accounting decides each routed finding, by `_decide`, so
    the event has to be over findings for the two to agree.

    Decided by `names_a_slug`, which is that one rule.
    """
    slugs = frozenset(one for one in routed_slugs if isinstance(one, str))
    if not slugs:
        return 0
    return sum(1 for slug in slugs
               if any(names_a_slug(location, {slug}) for location in locations))


@dataclass(frozen=True)
class _Routed:
    """One routed finding on its way to the queue, in the shape
    `inspection.file_findings` files: the finding, and where it came from.
    """

    finding: dict
    scope: object


#: How a JSON value is named when a record holds one where something else
#: was wanted, so what is said of the record names what was found in JSON's
#: own words.
_JSON_KINDS = {list: "an array", dict: "an object", str: "a string",
               bool: "true or false", int: "a number", float: "a number",
               type(None): "null"}


@dataclass(frozen=True)
class LeftOut:
    """One entry the reading left out of a findings or held record, and why.

    `field` is the list it stood in, `position` its place there counting from
    one, `slug` the slug it carried where it carries a usable one and empty
    otherwise, and `problem` what failed: the brief schema's first problem for
    a finding, which names the field, the Inspector's own judge's words for an
    area suggestion, and what it held instead of what its writer writes
    otherwise. It is named, as the Inspector names a finding it drops, by its
    slug where it has one and otherwise by its position.

    `accounted_as` is empty as the reading answers it. `left_out_as_accounted`
    fills it, for a finding whose own slug is what failed, with the slug the
    attempt's decisions record still names that finding by, so every reader
    that follows a finding by its slug follows this one by that: `key` is the
    slug it is followed by, its own or that one, and empty where it has
    neither.

    An entry the reading left out of a decisions record carries, beside
    those, what it costs: `costs` the routed slugs whose recorded decision it
    leaves unable to be read, `own_costs` the keys of the checking stage's own
    findings it does so for whose words read, and `lost` each such finding of
    the checking stage's own whose words do not read, named by key or by its
    entry's position. `derived_key` is, for a left entry of the checking
    stage's own whose key is what failed, the key its finding's words derive
    by `own_finding_key`. One of the record's own fields left out is at
    position 0 and costs nothing.
    """

    field: str
    position: int
    slug: str
    problem: str
    accounted_as: str = ""
    costs: tuple = ()
    own_costs: tuple = ()
    lost: tuple = ()
    derived_key: str = ""

    @property
    def key(self) -> str:
        return self.slug or self.accounted_as or self.derived_key

    @property
    def named(self) -> str:
        if self.slug:
            return self.slug
        if self.position == 0:
            return f"its {self.field} field"
        return f"the entry at position {self.position} of its {self.field} field"

    @property
    def said(self) -> str:
        if self.accounted_as and not self.slug:
            return (f"{self.named} ({self.problem}; its attempt's record of "
                    f"what the verifications decided names it "
                    f"{self.accounted_as})")
        if self.derived_key and not self.slug:
            return (f"{self.named} ({self.problem}; its finding's words give "
                    f"it the key {self.derived_key})")
        return f"{self.named} ({self.problem})"


@dataclass(frozen=True)
class RecordReading:
    """What one of an attempt's inspection records says, or why it says
    nothing — the decisions record, the findings record or the held record.

    Three states, told apart here and nowhere else. Absent: no file at the
    record's name, `record` None and `problem` empty. Unreadable: a file is
    there and cannot be read as a whole — its text cannot be read, it does not
    parse, it holds a JSON value that is not a record, or one of the record's
    own fields the run reads as a list holds something that is not a list —
    and also a findings or held record holding a finding to judge where the
    brief schema it is judged against could not be loaded, and a decisions
    record where the decisions schema could not be loaded; `record` None and
    `problem` saying which of those it was. Readable: `record` is the record,
    every field the run reads as a list is a list where it is there at all,
    and every entry of a judged list that failed its judgement has been left
    out of it — and, for a decisions record, every own field that failed too,
    the record answered as its writer would write it with each finding whose
    recorded decision cannot be read recorded as left on
    `DAMAGED_DECISION_GROUND`.

    `left_out` names each entry so left out, in the order the record held
    them, each a `LeftOut` carrying its list, its position, its slug where it
    carries a usable one and what failed, and for a decisions record what it
    costs; it is empty for a record that left nothing out and in the other
    two states. `fields` is the record, or an
    empty mapping in the other two states, for a reader that takes an absent
    or unreadable record as having recorded nothing. `state` says, for a
    report, whether the record is missing or what was wrong with it, and is
    empty for one that reads.
    """

    path: Path
    record: dict | None = None
    problem: str = ""
    left_out: tuple = ()

    def left_out_slugs(self) -> tuple:
        """The usable slugs of the entries left out, in their order."""
        return tuple(one.slug for one in self.left_out if one.slug)

    @property
    def absent(self) -> bool:
        return self.record is None and not self.problem

    @property
    def unreadable(self) -> bool:
        return bool(self.problem)

    @property
    def fields(self) -> dict:
        return self.record if self.record is not None else {}

    @property
    def state(self) -> str:
        if self.unreadable:
            return f"cannot be read, because {self.problem}"
        if self.absent:
            return "is missing"
        return ""


#: The decisions record's reading keeps the name it was given when it was
#: the only record read this way.
DecisionsReading = RecordReading


@dataclass(frozen=True)
class BriefShape:
    """The shape a finding of a findings or held record is held to.

    `schemas/story-brief.schema.json`, loaded through `schema_validator` with
    the list of kinds the target's `brief_categories_file` names, or the
    harness's own where it names none — the load the Inspector's own judge
    makes before these records are written, so a finding is held to what it
    was held to then. `problem` says why the shape could not be loaded,
    naming the file that failed, and `schema` is then None: a record holding
    a finding to judge against it reads as one that cannot be read, and no
    reader judges against the harness's own list instead.
    """

    schema: dict | None
    problem: str = ""


def brief_shape(target_root: Path | None = None, config: dict | None = None,
                harness_root: Path | None = None) -> BriefShape:
    """The brief schema filled from the target's own list of kinds.

    Every entry point that reads a findings or held record hands its readers
    this, so the findings beside a left-out one are read alike wherever they
    are read. Called with no target it is the harness's own list, which is
    what a reader handed no shape judges against. A harness root holding no
    `schemas/` directory at all is read as holding the harness's shipped
    schemas, as a prompt is assembled for one; this decides only where the
    harness's own files are found, so a list the target names that cannot be
    loaded is still a shape that could not be loaded. Raises nothing.
    """
    import schema_validator

    try:
        root = harness_root
        if root is not None and not schema_validator.schemas_dir(root).is_dir():
            root = None
        kinds_file = (
            harness_config.brief_categories_file(
                Path(target_root), config or {}, root)
            if target_root is not None else None
        )
        schema, problem = schema_validator.load_schema_or_reason(
            inspection.BRIEF_SCHEMA, root, kinds_file)
    except Exception as error:  # noqa: BLE001 - a reading may not raise
        return BriefShape(
            None, f"the {inspection.BRIEF_SCHEMA} shape could not be "
                  f"loaded: {error}")
    return BriefShape(schema, problem)


def _judged(judge: str, entry, shape: BriefShape) -> str:
    """What is wrong with one entry of a judged list, or "" where it passes.

    A finding is held to the brief schema whole, so whatever field fails is
    the one named, a field the schema later adds, removes or retypes among
    them; an area suggestion to `inspection._suggestion_problem`, the
    Inspector's own judge of one; a refused suggestion to being a string.
    """
    import schema_validator

    if judge == AREA_SUGGESTION:
        return inspection._suggestion_problem(entry)
    if judge == REFUSED_AREA_SUGGESTION:
        if isinstance(entry, str):
            return ""
        kind = _JSON_KINDS.get(type(entry), "a value of another kind")
        return f"it holds {kind}, which is not a string"
    if not isinstance(entry, dict):
        kind = _JSON_KINDS.get(type(entry), "a value of another kind")
        return f"it holds {kind}, which is not an object"
    problems = schema_validator.validate(entry, shape.schema)
    return problems[0] if problems else ""


def read_inspection_record(path: Path, list_fields=(),
                           entry_list_fields=None, *, judges=None,
                           shape: BriefShape | None = None) -> RecordReading:
    """The one reading of an attempt's inspection records.

    Each kind of record — the decisions record, the findings record and the
    held record — is read through here, with the fields that kind of record
    is read as a list by: for the decisions record the array-typed fields its
    schema declares, read off the schema as loaded, and for the other two
    `FINDINGS_LIST_FIELDS` and `HELD_LIST_FIELDS`, declared beside their
    writers. So no reader can come to take a record that is present and
    cannot be read for one that is absent, and none meets a number where it
    reads a list and raises: one of those fields that is there and is not a
    list makes the whole record one that cannot be read, saying which field it
    was, because nothing in such a record can be checked one entry at a time.
    A field that is not there at all is read as holding nothing, as every
    record written before the field existed says. `entry_list_fields`, where
    a caller names any, names fields of a list's entries read as lists, one
    of which holding anything else makes the whole record one that cannot be
    read, naming the entry; no reader in this module names any, since every
    kind of record judges its entries one at a time. The decisions record's
    entries and own fields are judged by `read_decisions`, after this.

    For a findings or held record, `judges` names, by list, how each entry of
    that list is judged — `FINDINGS_ENTRY_JUDGES` and `HELD_ENTRY_JUDGES` —
    and each entry is judged on its own: a finding against `shape`, the brief
    schema filled from the target's list of kinds, whatever field fails; an
    area suggestion by the Inspector's own judge of one; a refused suggestion
    by being a string. An entry that fails, or that is not what its list
    holds, is left out of the record this answers and carried in `left_out`
    with what failed, and every entry beside it is read as it would be were
    it not there. Where `shape` could not be loaded, a record holding a
    finding to judge is one that cannot be read, its problem naming the file;
    a record holding none reads as before. Handed no shape, a finding is held
    to the brief schema filled from the harness's own list. Raises nothing.
    """
    path = Path(path)
    if not path.is_file():
        return RecordReading(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        return RecordReading(path, problem=f"its text cannot be read: {error}")
    try:
        record = json.loads(text)
    except ValueError as error:
        return RecordReading(path, problem=f"it does not parse: {error}")
    if not isinstance(record, dict):
        kind = _JSON_KINDS.get(type(record), "a value that is not a record")
        return RecordReading(
            path, problem=f"it holds {kind}, which is not a record")
    for name in list_fields:
        if name in record and not isinstance(record[name], list):
            kind = _JSON_KINDS.get(type(record[name]), "a value that is not a list")
            return RecordReading(
                path, problem=f"its {name} field holds {kind}, which is not a list")
    for name, inner in (entry_list_fields or {}).items():
        entries = record.get(name)
        if not isinstance(entries, list):
            continue
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            for field_name in inner:
                if field_name in entry and not isinstance(entry[field_name], list):
                    kind = _JSON_KINDS.get(type(entry[field_name]),
                                           "a value that is not a list")
                    slug = entry.get("slug")
                    named = (f" ({slug})" if isinstance(slug, str) and slug
                             else "")
                    return RecordReading(
                        path,
                        problem=f"the {field_name} field of entry {index}"
                                f"{named} of its {name} field holds {kind}, "
                                f"which is not a list")
    if not judges:
        return RecordReading(path, record)
    if shape is None:
        shape = brief_shape()
    kept_record = dict(record)
    left_out: list = []
    for name, judge in judges.items():
        entries = record.get(name)
        if not isinstance(entries, list):
            continue
        if judge == FINDING and entries and shape.schema is None:
            return RecordReading(
                path,
                problem=f"its {name} field holds findings to judge, and "
                        f"{shape.problem}")
        kept: list = []
        for position, entry in enumerate(entries, start=1):
            problem = _judged(judge, entry, shape)
            if problem:
                slug = _slug_of(entry)
                left_out.append(LeftOut(
                    field=name, position=position,
                    slug=slug if slug.strip() else "", problem=problem))
                continue
            kept.append(entry)
        kept_record[name] = kept
    if not left_out:
        return RecordReading(path, record)
    return RecordReading(path, kept_record, left_out=tuple(left_out))


def read_decisions(directory: Path, artifact: str,
                   attempt: int) -> RecordReading:
    """The one reading of an attempt's decisions record, the accounting.

    Every reader of the record in this module, and through them the
    coordinator, reads it through here, so none can come to take a record
    that is present and cannot be read for one that is absent, and none reads
    an entry another reader passes over. The shape it is held to is
    `schemas/decisions-record.schema.json`, loaded through `schema_validator`
    on every reading; a shape that cannot be loaded makes a record that is
    there one that cannot be read, its problem naming the schema's file.

    `read_inspection_record` refuses the record as a whole where its text
    cannot be read, it does not parse, it is not a record, or one of its own
    fields the schema declares as an array holds something that is not one:
    a verdict meeting such a record keeps it aside and says so, and the
    filing at completion reads it as one that decided nothing and says so.
    Otherwise each of the record's own fields, and each entry of each of its
    lists, is judged on its own with `schema_validator.validate`, and one that
    fails is left out and carried in `left_out` with what failed and what it
    costs — the findings whose recorded decision it leaves unable to be read,
    by the rules `_answered_decisions` states. The record is then answered as
    its writer would write it, through `accounting_record`, with each of those
    findings recorded as left on `DAMAGED_DECISION_GROUND`, so every reader
    reads the same decision with no change of its own. A record that left
    nothing out is answered as the very record it is. The directory is the
    run root or an earlier entry's, for the reason `_attempts_holding` states.
    Raises nothing.
    """
    path = Path(directory) / accounting_artifact_file(artifact, attempt)
    schema, problem = decisions_schema()
    if schema is None:
        if not path.is_file():
            return RecordReading(path)
        return RecordReading(path, problem=problem)
    reading = read_inspection_record(path, decisions_list_fields(schema))
    if reading.record is None:
        return reading
    try:
        return _judged_decisions(reading, schema, attempt)
    except Exception as error:  # noqa: BLE001 - a reading may not raise
        return RecordReading(
            path, problem=f"its entries could not be judged against the "
                          f"{DECISIONS_SCHEMA} shape: {error}")


def _at(problem: str, where: str) -> str:
    """A validator's problem about one value, said of where it stood."""
    if problem.startswith("$"):
        return f"$.{where}{problem[1:]}"
    return f"$.{where}: {problem}"


def _carried_slug(entry) -> str:
    """The slug an entry of the decisions record carries where it reads."""
    slug = entry.get("slug") if isinstance(entry, dict) else None
    return slug if isinstance(slug, str) and slug.strip() else ""


def _judged_decisions(reading: RecordReading, schema: dict,
                      attempt: int) -> RecordReading:
    """Judge each own field and each entry of a decisions record that reads
    as a whole, leaving out what fails, and answer the record without it.
    """
    import schema_validator

    record = reading.record
    properties = schema.get("properties") or {}
    kept: dict = {}
    failed: list = []
    for name, value in record.items():
        declared = properties.get(name)
        if not isinstance(declared, dict):
            kept[name] = value
            continue
        items = declared.get("items")
        if isinstance(value, list) and isinstance(items, dict):
            entries: list = []
            for position, entry in enumerate(value, start=1):
                problems = schema_validator.validate(entry, items)
                if problems:
                    failed.append((LeftOut(
                        field=name, position=position,
                        slug=_carried_slug(entry),
                        problem=_at(problems[0], f"{name}[{position - 1}]")),
                        entry))
                    continue
                entries.append(entry)
            kept[name] = entries
            continue
        problems = schema_validator.validate(value, declared)
        if problems:
            failed.append((LeftOut(field=name, position=0, slug="",
                                   problem=_at(problems[0], name)), value))
            continue
        kept[name] = value
    if not failed:
        return reading
    left_out, answered = _answered_decisions(kept, failed, attempt)
    return RecordReading(reading.path, answered, left_out=left_out)


#: The lists of the decisions record whose entries are routed slugs, each
#: placing a routed finding as routed, acted on or left. A damaged entry of
#: one of them names no finding.
_PLACING_LISTS = ("routed_slugs", "acted_on_slugs", "remainder_slugs")


def _answered_decisions(kept: dict, failed: list, attempt: int):
    """The entries left out with what each costs, and the record as its
    writer would write it without them.

    An entry that still names its finding — by a slug or key that reads —
    costs that finding alone. One that names none costs the findings its
    list could have been about that the readable entries leave unsettled: an
    entry of the routed, acted-on or left lists costs every routed finding no
    readable entry records as acted on or as left. A routed finding whose left
    entry reads is recorded as left by that entry: a damaged slug of it in
    those lists costs nothing, and the finding is put back among the left
    findings with its entry as written. A left entry costs every finding
    recorded as left that no readable left entry explains; and an entry
    among the fixes not yet started costs every finding the record
    records as acted on, since any of them could be the one whose fix was
    never started. A left or acted-on entry of the checking stage's own costs
    its finding by its own key, or by the key its words derive where its key
    failed; one whose words do not read is lost with it. An entry of a list
    the record derives from its left entries, and one of the record's own
    counts and labels, cost no finding; nor does an entry of
    `SETTLED_AT_FIELD`, whose finding is then read as settled by a verdict of
    the record's own attempt, as a record written before that list existed
    is read.

    Each finding so costed is recorded as left on `DAMAGED_DECISION_GROUND`
    and taken out of what the record says was acted on, started, or acted on
    of the checking stage's own — so nothing the damaged record says of it
    counts as a repair, a drop, an abandonment or a fix not started. Every
    finding no left-out entry costs is read as its readable entries record it
    — exactly as it would be were the left-out entries not there, except that
    a routed finding whose left entry reads is put back among the left
    findings where its slug there was damaged. The held slugs are kept as
    written, so a held finding a verdict decided stays out of the routed
    count. The record is built by `accounting_record`, the writer's own
    derivation, so the counts and derived lists are recomputed as every
    write recomputes them.
    """
    def strings(name: str) -> list:
        return [one for one in kept.get(name) or () if isinstance(one, str)]

    def entries(name: str) -> list:
        return [one for one in kept.get(name) or () if isinstance(one, dict)]

    routed = strings("routed_slugs")
    acted = strings("acted_on_slugs")
    left = strings("remainder_slugs")
    declined = entries("declined")
    own_left = entries("own_left")
    own_acted = entries(OWN_ACTED_ON)
    not_started = entries(NOT_STARTED)
    explained = {one["slug"] for one in declined}
    own_words: dict = {}
    for source in (own_acted, not_started, own_left):
        for one in source:
            if isinstance(one.get("finding"), dict):
                own_words.setdefault(one["slug"], one["finding"])
    own_known = ({one["slug"] for one in own_acted + own_left}
                 | {one["slug"] for one in not_started if one.get("own")})
    unsettled = [one for one in routed
                 if one not in acted and one not in left and one not in explained]
    unexplained = [one for one in left if one not in explained]

    routed_cost: list = []
    own_cost: dict = {}
    lost_keys: list = []
    left_out: list = []
    for one, value in failed:
        costs: list = []
        own: dict = {}
        lost: list = []
        derived = ""
        if one.position == 0:
            pass
        elif one.field in _PLACING_LISTS:
            costs = list(unsettled)
        elif one.field == "declined":
            costs = [one.slug] if one.slug else list(unexplained)
        elif one.field in ("own_left", OWN_ACTED_ON):
            words = value.get("finding") if isinstance(value, dict) else None
            key = one.slug
            if not key and isinstance(words, dict):
                key = derived = own_finding_key(words)
            if not isinstance(words, dict):
                words = own_words.get(key)
            if key and isinstance(words, dict):
                own[key] = words
            else:
                lost.append(key or one.named)
        elif one.field == NOT_STARTED:
            if one.slug:
                words = value.get("finding") if isinstance(value, dict) else None
                is_own = one.slug not in routed and (
                    isinstance(words, dict) or one.slug in own_known
                    or (isinstance(value, dict) and value.get("own") is True))
                if not is_own:
                    costs = [one.slug]
                else:
                    if not isinstance(words, dict):
                        words = own_words.get(one.slug)
                    if isinstance(words, dict):
                        own[one.slug] = words
                    else:
                        lost.append(one.slug)
            else:
                costs = list(acted)
                for entry in own_acted:
                    if isinstance(own_words.get(entry["slug"]), dict):
                        own[entry["slug"]] = own_words[entry["slug"]]
                    else:
                        lost.append(entry["slug"])
        costs = [key for key in dict.fromkeys(costs)
                 if isinstance(key, str) and key]
        for key in costs:
            if key not in routed_cost:
                routed_cost.append(key)
        for key, words in own.items():
            own_cost.setdefault(key, words)
        for key in lost:
            if key not in lost_keys:
                lost_keys.append(key)
        left_out.append(replace(one, costs=tuple(costs),
                                own_costs=tuple(own), lost=tuple(lost),
                                derived_key=derived))

    costed = set(routed_cost)
    gone = set(own_cost) | set(lost_keys)
    placed = set(routed)
    routed_out = list(routed)
    for key in (acted + left + [one["slug"] for one in declined]
                + routed_cost):
        if key not in placed:
            placed.add(key)
            routed_out.append(key)
    acted_out = [key for key in acted if key not in costed]
    restored = [key for key in routed_out
                if key in explained and key not in acted
                and key not in left and key not in costed]
    remainder_out = list(left) + restored + [key for key in routed_cost
                                             if key not in set(left)]
    unmatched = [one for one in declined]
    declined_out: list = []
    for key in remainder_out:
        if key in costed:
            declined_out.append(_left_on_ground(key, ENTRY_DAMAGED))
            continue
        match = next((one for one in unmatched if one["slug"] == key), None)
        if match is not None:
            unmatched.remove(match)
            declined_out.append(match)
    declined_out.extend(one for one in unmatched if one["slug"] not in costed)
    own_left_out = ([one for one in own_left if one["slug"] not in gone]
                    + [{**_left_on_ground(key, ENTRY_DAMAGED),
                        "finding": words} for key, words in own_cost.items()])
    own_acted_out = [one for one in own_acted if one["slug"] not in gone]
    not_started_out = [one for one in not_started
                       if one["slug"] not in costed and one["slug"] not in gone]

    def count(name: str) -> int:
        value = kept.get(name)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    recorded_attempt = kept.get("attempt")
    answered = accounting_record(
        kept.get("story_id") if isinstance(kept.get("story_id"), str) else "",
        recorded_attempt if isinstance(recorded_attempt, int)
        and not isinstance(recorded_attempt, bool) else attempt,
        routed=[{"slug": key} for key in routed_out],
        acted_on=[{"slug": key} for key in acted_out],
        remainder=[{"slug": key} for key in remainder_out],
        declined=declined_out, filed=count("filed"), dropped=count("dropped"),
        reason=kept.get("reason") if isinstance(kept.get("reason"), str) else "",
        own_left=own_left_out, not_started=not_started_out,
        own_acted_on=own_acted_out, held=strings(HELD_SLUGS),
        settled_at=entries(SETTLED_AT_FIELD))
    return tuple(left_out), answered


def decided_about_nothing(reading: RecordReading) -> tuple:
    """What a decisions record's reading left unable to be read: the routed
    slugs and the keys of the checking stage's own findings it now records as
    left on `DAMAGED_DECISION_GROUND`, and the findings of the checking
    stage's own lost with an entry — three tuples, each in order and each key
    once. Empty for a record that left nothing out.
    """
    routed: list = []
    own: list = []
    lost: list = []
    for one in reading.left_out:
        for target, keys in ((routed, one.costs), (own, one.own_costs),
                             (lost, one.lost)):
            for key in keys:
                if key not in target:
                    target.append(key)
    return tuple(routed), tuple(own), tuple(lost)


def decisions_written_over(label: str, reading: RecordReading) -> str:
    """What is said once a decisions record whose reading left entries out
    has been written over: the record, each entry left out with what failed,
    the findings it now records as left because what the verifications
    decided about them could not be read, and any finding of the checking
    stage's own lost with an entry.
    """
    routed, own, lost = decided_about_nothing(reading)
    said = (f"{label}: the decisions record {reading.path.name} held entries "
            f"that could not be read and was written over, leaving them out: "
            + "; ".join(one.said for one in reading.left_out))
    recorded = list(routed) + list(own)
    said += ("; it now records as left, because what the verifications "
             "decided about them could not be read: "
             + (", ".join(recorded) if recorded else "no finding"))
    if lost:
        said += (", and these findings of the checking stage's own were lost "
                 "with their entries, their words not reading: "
                 + ", ".join(lost))
    return said


def read_findings(directory: Path, artifact: str, attempt: int, *,
                  shape: BriefShape | None = None) -> RecordReading:
    """The one reading of an attempt's findings record, on the terms
    `read_decisions` reads the decisions record by as a whole: a findings list
    replaced by something else makes it one that cannot be read. Each finding
    in it is then judged on its own against `shape`, the brief schema filled
    from the target's list of kinds, and one that fails — in whatever field —
    or that is not an object is left out of the record this answers and named
    in its `left_out`, the findings beside it read as they would be without
    it. The directory is the run root or an earlier entry's, as above. Raises
    nothing.
    """
    return read_inspection_record(
        Path(directory) / findings_artifact_file(artifact, attempt),
        FINDINGS_LIST_FIELDS, judges=FINDINGS_ENTRY_JUDGES, shape=shape)


def read_held(directory: Path, artifact: str, attempt: int, *,
              shape: BriefShape | None = None) -> RecordReading:
    """The one reading of an attempt's held record, on the terms
    `read_findings` reads the findings record by: one of its lists replaced
    by something else makes it one that cannot be read, and each entry of
    them is judged on its own — a held finding against `shape`, an area
    suggestion by the Inspector's own judge of one, a refused suggestion by
    being a string — one that fails being left out and named. The directory
    is the run root or an earlier entry's, as above. Raises nothing.
    """
    return read_inspection_record(
        Path(directory) / held_artifact_file(artifact, attempt),
        HELD_LIST_FIELDS, judges=HELD_ENTRY_JUDGES, shape=shape)


#: What is said of a finding the attempt's decisions record names that no
#: entry of the findings record carries the slug of any longer, and that no
#: entry left out without a slug stands where it stood.
NO_ENTRY_CARRIES_IT = (
    "no entry of the findings record carries its slug any longer")


def _names_in_the_decisions(accounting: dict) -> list:
    """The slugs a decisions record names a routed finding by — routed, left,
    dropped or acted on, or named for a fix the run never started — each
    once, the routed slugs first in the order the record routed them, which
    is the order their findings stood in the attempt's findings record. The
    checking stage's own findings are not among them: they were never in
    that record.
    """
    named: list = []
    for field_name in ("routed_slugs", "remainder_slugs", "acted_on_slugs"):
        for one in accounting.get(field_name) or ():
            if isinstance(one, str) and one and one not in named:
                named.append(one)
    for entry in accounting.get("declined") or ():
        slug = entry.get("slug") if isinstance(entry, dict) else None
        if isinstance(slug, str) and slug and slug not in named:
            named.append(slug)
    for key, recorded in _entries_by_slug(accounting.get(NOT_STARTED)).items():
        if not recorded.get("own") and key not in named:
            named.append(key)
    return named


def left_out_as_accounted(findings: RecordReading, accounting) -> tuple:
    """The entries the reading left out of a findings record, each followed
    by the slug the attempt's decisions record knows its finding by.

    An entry that kept its slug is followed by it. One whose slug is what
    failed cannot be told by it, but the decisions record still names the
    finding by the slug it routed, left, dropped or acted on it under — a
    slug no finding the reading kept carries, and no entry left out carries
    either. Each such slug is paired with an entry left out without one, by
    walking the record's findings in the order they stand beside the order
    the decisions record routed them, and that entry carries it as
    `accounted_as`. A slug the decisions record names that no entry can be
    paired with, and that no entry carries, is followed as an entry of its
    own, `NO_ENTRY_CARRIES_IT`, so nothing the decisions record names is lost
    because the findings record lost the words it was named by. Where the
    reading left nothing out, the findings record cannot be read, or there is
    no readable decisions record, the reading's own entries are answered as
    they are. Raises nothing.
    """
    left = findings.left_out
    if not left or findings.record is None or not isinstance(accounting, dict):
        return left
    try:
        kept = [entry for entry in findings.record.get("findings") or ()]
        in_field = {one.position: one for one in left if one.field == "findings"}
        carried = {_slug_of(entry) for entry in kept} | {
            one.slug for one in in_field.values() if one.slug}
        names = _names_in_the_decisions(accounting)
        unaccounted = [slug for slug in names if slug not in carried]
        if not unaccounted:
            return left
        order = {slug: place for place, slug in enumerate(names)}
        unaccounted_set = set(unaccounted)
        paired: dict = {}
        at = 0
        standing = iter(kept)
        for position in range(1, len(kept) + len(in_field) + 1):
            one = in_field.get(position)
            slug = _slug_of(next(standing, None)) if one is None else one.slug
            if slug:
                if slug in order and order[slug] >= at:
                    at = order[slug] + 1
                continue
            if one is None:
                continue
            if at < len(names) and names[at] in unaccounted_set:
                paired[position] = names[at]
                at += 1
        used = set(paired.values())
        answered = [
            replace(one, accounted_as=paired[one.position])
            if one.field == "findings" and one.position in paired else one
            for one in left]
        answered.extend(
            LeftOut(field="findings", position=0, slug=slug,
                    problem=NO_ENTRY_CARRIES_IT)
            for slug in unaccounted if slug not in used)
        return tuple(answered)
    except Exception:  # noqa: BLE001 - a reading may not raise
        return left


def left_out_keys(findings: RecordReading, accounting) -> frozenset:
    """The slugs the entries left out of a findings record are followed by,
    as `left_out_as_accounted` pairs them with the decisions record: the slug
    each kept, and for one whose slug is what failed, the slug the decisions
    record names its finding by.
    """
    return frozenset(one.key for one in left_out_as_accounted(
        findings, accounting) if one.key)


#: The accounting's record of the fixes a verdict asked for that the run has
#: not started: one entry per key — a routed slug, or a key of the checking
#: stage's own carrying `own` and the finding as written — named for a fix on
#: a verdict of the attempt, each with every part of its fix still owed under
#: `OWED_FIELD`. A verdict of a later attempt or entry of the run can name one
#: too, for a finding this record follows, and `_account_in_homes` records it
#: here. `record_started_fixes` strikes a part off once the stage that makes
#: it has started, on a pass or a retry, and removes the key once nothing is
#: owed. Written only where it holds one, so an accounting carrying no such
#: list reads as one whose every fix was started, which is what every
#: accounting written before it says.
NOT_STARTED = "not_started"

#: The accounting's record of the findings the checking stage raised itself
#: that a verdict of the attempt acted on, each keyed by its own key and
#: carrying the finding as written where its words were at hand. Read through
#: `where_findings_stand` by every later verdict of the run, whichever
#: attempt, entry or pause it belongs to, so a decline can leave one in the
#: words that described it.
#: Written only where it holds one.
OWN_ACTED_ON = "own_acted_on"

#: The accounting's record of where in the run the verdict stood that last
#: asked for the fix of a finding this record follows, or said it is already
#: fixed, where that verdict belonged to another attempt, entry or pause than
#: the record's own: one entry per slug, carrying the entry of the run that
#: verdict belonged to, counted from 0 in the order the run's entries ran, and
#: its attempt. `_account_in_home` writes it, and it is read only to decide
#: whether a `same_as` answer names a finding repaired before the finding it
#: is about was found. A finding no entry names was asked for or said fixed,
#: where it was, by a verdict of the record's own attempt, which is how a
#: record written before the field existed reads. Written only where it holds
#: one.
SETTLED_AT_FIELD = "settled_at"

#: The fields of an entry of that list beside its slug: the entry of the run
#: the verdict belonged to, and its attempt.
SETTLED_ENTRY_FIELD = "entry"
SETTLED_ATTEMPT_FIELD = "attempt"

#: The ground a finding is left on when a check of the attempt asked for its
#: fix and the run never started a stage that makes it, or a part of it — a
#: clean-clone check that could not run, an escalation, the run ceiling
#: stopping the run before the stage, a resume that entered past it, a part
#: postponed to a verification that never answered for it, or a stop before
#: the routing.
NOT_STARTED_GROUND = "the fix a check asked for was never started"

#: The ground every routed finding of an attempt is left on when the filing at
#: completion meets that attempt's decisions record present and unable to be
#: read as a whole — not one a damaged entry of which the reading left out,
#: whose ground is the next: nothing it recorded can be taken as repaired,
#: dropped or abandoned,
#: so each is filed as though no verification had decided anything about it.
#: A verdict that kept such a record aside records the same ground, as the
#: reason of each routed finding it leaves without naming it, so the brief and
#: the judgement log say the same thing whichever of the two met the damage.
UNREADABLE_DECISIONS_GROUND = (
    "the record of what the verifications decided could not be read, so it "
    "is filed as though they decided nothing"
)

#: The ground a finding is left on when the decisions record reads as a whole
#: and an entry of it that could have been part of that finding's decision
#: was damaged and left out of the reading, so what the verifications decided
#: about that finding could not be read. Beside the ground above, which is a
#: whole record's: here only the findings a damaged entry costs are left on
#: it, and every other finding is read as the record says.
DAMAGED_DECISION_GROUND = (
    "what the verifications decided about it could not be read, because its "
    "entry in their record of decisions was damaged, so it is filed as "
    "though they decided nothing"
)

#: The field a left entry carries, and only such an entry, when its finding
#: was left on one of the two grounds above — because what the verifications
#: decided about it could not be read — and saying which. It is an explicit
#: field and never a reading of the reason's prose, as the drop and the
#: abandonment are, so a verdict's own reason that happens to repeat a
#: ground's words is still a verdict's reason. `_left_entry` writes it only
#: where it is given, and every writer of the record carries a left entry
#: forward whole, so the mark survives every rewrite.
DECISION_UNREAD_FIELD = "decision_unread"

#: The mark's two values: the attempt's whole record of decisions could not
#: be read, or an entry of it that could have been part of the finding's
#: decision was damaged.
RECORD_UNREADABLE = "record_unreadable"
ENTRY_DAMAGED = "entry_damaged"

#: Each value of the mark, in the order every line counts them, with the
#: ground an entry so marked records as its reason.
UNREAD_DECISION_GROUNDS = {
    RECORD_UNREADABLE: UNREADABLE_DECISIONS_GROUND,
    ENTRY_DAMAGED: DAMAGED_DECISION_GROUND,
}

#: The words each ground's count is said in, stated once: the completion
#: line, the first verdict's accounting event and every amendment event all
#: say a ground's count through `ground_clauses`, so the three cannot word
#: the same count two ways.
GROUND_CLAUSES = {
    RECORD_UNREADABLE: ("routed to an attempt whose record of what the "
                        "verifications decided could not be read"),
    ENTRY_DAMAGED: ("routed findings whose recorded decision could not be "
                    "read, an entry of that record being damaged"),
}


def ground_mark(entry) -> str:
    """Which ground a left entry's finding was left on, read off its mark
    alone — one of `UNREAD_DECISION_GROUNDS` — or "" where it carries none, or
    carries a value that is not one of those, which is a finding left by a
    verdict or by a cause the coordinator decided.
    """
    if not isinstance(entry, dict):
        return ""
    mark = entry.get(DECISION_UNREAD_FIELD)
    return mark if isinstance(mark, str) and mark in UNREAD_DECISION_GROUNDS else ""


@dataclass(frozen=True)
class LeftSplit:
    """The left findings of one decisions record, split by the mark.

    `by_verdict` is every left slug whose entry carries no mark — left by a
    verdict, or by a cause the coordinator decided — in the order the record
    leaves them; `with_reason` and `without_reason` count the unmarked left
    entries carrying a reason and carrying none; `on_ground` maps each value
    of the mark to the left slugs carrying it, every value present.
    """

    by_verdict: tuple
    with_reason: int
    without_reason: int
    on_ground: dict

    @property
    def ground_counts(self) -> dict:
        """How many left slugs carry each value of the mark."""
        return {mark: len(slugs) for mark, slugs in self.on_ground.items()}


def left_split(left_slugs, declined) -> LeftSplit:
    """The one derivation of how a record's left findings split.

    `left_slugs` are the slugs left — a record's `remainder_slugs`, or the
    slugs of the left findings a caller holds — and `declined` their left
    entries. A slug is counted on a ground where its entry carries the mark,
    the first entry naming a slug winning, and among the findings the verdict
    left otherwise; a slug with no entry, or none at all, is the verdict's.
    The record's own declined-with and declined-without counts, the first
    verdict's accounting event, the amendment event's account of what the
    record then holds, and both of the completion line's counting paths read
    this, so none of them counts the split another way.
    """
    entries = [one for one in declined or () if isinstance(one, dict)]
    marks: dict = {}
    for one in entries:
        slug = one.get("slug")
        if isinstance(slug, str) and slug and slug not in marks:
            marks[slug] = ground_mark(one)
    on_ground: dict = {mark: [] for mark in UNREAD_DECISION_GROUNDS}
    by_verdict: list = []
    for slug in left_slugs or ():
        mark = marks.get(slug, "") if isinstance(slug, str) else ""
        if mark:
            on_ground[mark].append(slug)
        else:
            by_verdict.append(slug)
    unmarked = [one for one in entries if not ground_mark(one)]
    with_reason = sum(1 for one in unmarked if one.get("reason_given"))
    return LeftSplit(
        by_verdict=tuple(by_verdict), with_reason=with_reason,
        without_reason=len(unmarked) - with_reason,
        on_ground={mark: tuple(slugs) for mark, slugs in on_ground.items()},
    )


def ground_clauses(counts) -> str:
    """The clause each ground's count is said in, in `GROUND_CLAUSES`' words
    and order, each only where its count is above zero — so a line counting
    no finding on either ground reads exactly as it did before the clauses
    existed. `counts` maps each value of the mark to its count.
    """
    return "".join(
        f"; {counts[mark]} {GROUND_CLAUSES[mark]}"
        for mark in UNREAD_DECISION_GROUNDS if counts.get(mark))


def _left_on_ground(key: str, mark: str) -> dict:
    """A left entry for a finding left on one of the two grounds: the ground
    as its reason and the mark beside it, built by `_left_entry` like every
    other.
    """
    return _left_entry(key, reason=UNREAD_DECISION_GROUNDS[mark],
                       decision_unread=mark)


#: The name the decisions record's shape is loaded by: the one statement of
#: its fields, their types and the shape of an entry of each of its lists.
DECISIONS_SCHEMA = "decisions-record"


def decisions_schema() -> tuple:
    """The decisions record's shape as loaded and "", or None and why it
    could not be, naming the schema's file. Loaded on every call, through
    `schema_validator`, from the schemas the harness ships. Raises nothing.
    """
    import schema_validator

    try:
        return schema_validator.load_schema_or_reason(DECISIONS_SCHEMA)
    except Exception as error:  # noqa: BLE001 - a reading may not raise
        return None, (f"the {DECISIONS_SCHEMA} shape could not be loaded: "
                      f"{error}")


def decisions_list_fields(schema) -> tuple:
    """The decisions record's own fields the run reads as lists: the
    properties its schema declares as arrays, in the order it declares them.
    One of them holding anything that is not a list makes the record one
    `read_decisions` reads as unable to be read as a whole.
    """
    properties = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(properties, dict):
        return ()
    return tuple(name for name, declared in properties.items()
                 if isinstance(declared, dict)
                 and declared.get("type") == "array")


#: The same fields, read off the shipped schema once when the module loads,
#: for a reader outside the reading that wants to name them. The reading
#: itself reads them off the schema it loads, so a field the schema adds,
#: removes or retypes changes what it refuses with no other edit.
ACCOUNTING_LIST_FIELDS = decisions_list_fields(decisions_schema()[0])


def accounting_record(story_id: str, attempt: int, *, routed, acted_on,
                      remainder, declined=None, filed: int = 0,
                      dropped: int = 0, reason: str = "", own_left=None,
                      not_started=None, own_acted_on=None, held=None,
                      settled_at=None) -> dict:
    """The decisions record as its writer writes it, from its inputs: the
    derivation `write_accounting` writes and `read_decisions` answers a
    record it left entries out of with, so the two cannot build it two ways.
    See `write_accounting` for what each field says.
    """
    if declined is None:
        declined = declined_accounting(remainder, {})
    # Declined with and without a reason count the entries the verdict left,
    # read off the one split: an entry marked as left because what was
    # decided about it could not be read is counted on its ground, in
    # neither.
    split = left_split([_slug_of(one) for one in remainder], declined)
    drops = dropped_findings(declined)
    dropped_by_verdict = [one.slug for one in drops]
    dropped_as_wrong = [one.slug for one in drops
                        if one.kind == DROP_FIELDS[WRONG_FIELD]]
    unreadable_drop, unreadable_restatement = _unreadable_slugs(declined)
    abandoned_by_allowance = [one["slug"] for one in declined
                              if one.get("abandoned") and one.get("slug")]
    held = [one for one in dict.fromkeys(held or ())
            if isinstance(one, str) and one]
    record = {
        "story_id": story_id,
        "attempt": attempt,
        "routed": len([one for one in routed if _slug_of(one) not in held]),
        "routed_slugs": [_slug_of(one) for one in routed],
        "acted_on": len(acted_on),
        "acted_on_slugs": [_slug_of(one) for one in acted_on],
        "remainder": len(remainder),
        "remainder_slugs": [_slug_of(one) for one in remainder],
        "declined": declined,
        "declined_with_reason": split.with_reason,
        "declined_without_reason": split.without_reason,
        # A left finding a drop field asked to drop and could not be read
        # for is filed as declined, and said here beside where the record
        # already says a decline carried no reason.
        "unreadable_drop_slugs": unreadable_drop,
        "declined_with_unreadable_drop": len(unreadable_drop),
        "dropped_slugs": dropped_by_verdict,
        "dropped_by_verdict": len(dropped_by_verdict),
        "dropped_as_wrong_slugs": dropped_as_wrong,
        "dropped_as_wrong_by_verdict": len(dropped_as_wrong),
        "abandoned_slugs": abandoned_by_allowance,
        "abandoned_by_spent_allowance": len(abandoned_by_allowance),
        "filed": filed,
        "dropped": dropped,
        "reason": reason,
    }
    if own_left:
        record["own_left"] = list(own_left)
    # A restatement given and not read is said only where there is one, so
    # a verdict that restated nothing writes the record it wrote before.
    if unreadable_restatement:
        record["unreadable_restatement_slugs"] = unreadable_restatement
        record["declined_with_unreadable_restatement"] = len(
            unreadable_restatement)
    if not_started:
        record[NOT_STARTED] = list(not_started)
    if own_acted_on:
        record[OWN_ACTED_ON] = list(own_acted_on)
    if held:
        record[HELD_SLUGS] = held
    if settled_at:
        record[SETTLED_AT_FIELD] = list(settled_at)
    return record


def write_accounting(run_dir: Path, artifact: str, attempt: int,
                     story_id: str, *, routed, acted_on, remainder,
                     declined=None,
                     filed: int = 0, dropped: int = 0,
                     reason: str = "", own_left=None, not_started=None,
                     own_acted_on=None, held=None, settled_at=None) -> None:
    """Write the accounting artifact for one attempt, raising where it cannot.

    It carries the slugs and not only the counts, because the re-entry events
    are worded from it: a correction pass or a retry says how many of the
    findings it carries are among the ones routed, and that is decidable only
    from the slugs. The remainder's slugs are what `file_at_completion` reads
    back to know which of the attempt's routed findings the verdict left
    unanswered. Beside them, `declined` records for each finding the verdict
    left the reason its `declined_findings` gave for the slug, or that none
    was given — see `declined_accounting` for the shape — and the two counts
    say how many were declined each way, read off `left_split`, so an entry
    marked as left because what was decided about it could not be read is
    counted on its ground and in neither; a caller passing none records every
    left finding as declined without a reason, which is what a verdict
    carrying no `declined_findings` means. Beside them `dropped_slugs` names
    the left findings the verdict dropped, by either drop, which the filing at
    completion reads back and excludes from what it files — the counterpart of
    `remainder_slugs`, read through the same accessor the acted-on slugs are —
    and `dropped_as_wrong_slugs` the ones of those it found wrong on the
    evidence; both come from `dropped_findings`, the one derivation the line
    and the filing read too. `unreadable_drop_slugs` and
    `unreadable_restatement_slugs` name the left findings whose drop or
    restatement was present and could not be read, so they were filed in the
    Inspector's words, each with its count beside the count of declines
    carrying no reason.
    Beside those, `abandoned_slugs` names the left findings a spent pass
    allowance refused a pass for, read back through that same accessor: they
    are in the remainder and are filed like every other left finding, and the
    list is what lets the account in the completion report tell a finding the
    verdict declined from one no pass could be run for.
    `filed` and `dropped` are zero when this is written, because the
    accounting files nothing: they are here so the record and the event say
    the same thing. Nothing routes on any of it.

    `own_left` holds the findings the checking stage raised itself that the
    run leaves — raised in an entry of the verdict, or named only to be left in
    a declined entry — each a left entry in `_left_entry`'s shape keyed by the
    finding's own key and carrying the finding as the checking stage wrote it
    under `finding`, every entry of one raised in several kept together by
    `raised_together`. It is written only where it holds one, so the artifact of
    a run that leaves none of its own findings carries exactly the keys it
    carried before; the counts above are the inspection's alone, for the same
    reason.

    `not_started` (written under `NOT_STARTED`) and `own_acted_on` (under
    `OWN_ACTED_ON`) are written on the same terms: only where they hold one,
    so the artifact of a run that started every fix it asked for and fixed
    none of the checking stage's own findings carries exactly the keys it
    carried before. `acted_on_slugs` still counts what the verdict named,
    which is what the accounting event says; the record's readers subtract a
    fix not started, so what a fix not started means is decided once, there.

    It is written through `atomic_write.write_json`, so a write that fails at
    any point before the new record is complete leaves the record that was
    there before exactly as it was, or none where there was none. A write that
    fails raises an `OSError` naming the record and carrying the error the
    operating system gave, and every caller here lets it reach the guard around
    it, which prints it and notes it in events.log. The accounting after a
    verdict, the record of started fixes and the record of undone repairs stay
    total either way.

    `held` names the findings the attempt's inspection held for being about
    another file that a verdict has since said something of. Each is among
    `routed` as well, and decided in the same lists, so it is followed as a
    routed finding is from then on; it is written under `HELD_SLUGS` only
    where there is one, and the count of routed findings leaves it out.

    `settled_at` says, for a finding a verdict of another attempt, entry or
    pause asked to have fixed or said is already fixed, where that verdict
    stood; it is written under `SETTLED_AT_FIELD` only where there is one.

    The record is built by `accounting_record`, the derivation the reading
    answers a record it left entries out of with, and every field it writes
    is one `schemas/decisions-record.schema.json` declares.
    """
    path = Path(run_dir) / accounting_artifact_file(artifact, attempt)
    record = accounting_record(
        story_id, attempt, routed=routed, acted_on=acted_on,
        remainder=remainder, declined=declined, filed=filed, dropped=dropped,
        reason=reason, own_left=own_left, not_started=not_started,
        own_acted_on=own_acted_on, held=held, settled_at=settled_at)
    try:
        atomic_write.write_json(path, record)
    except Exception as error:  # noqa: BLE001 - named and raised, never swallowed
        raise OSError(
            f"the decisions record {path.name} could not be written: {error}"
        ) from error


def findings_slugs(run_dir: Path, artifact: str, attempt: int, *,
                   shape: BriefShape | None = None) -> tuple:
    """The slugs of the findings one attempt's inspection routed to the story,
    read off the findings artifact itself.

    For the caller that runs *before* the accounting exists — the coordinator
    deciding a scope extension needs the routed slugs so a refused finding
    can be declined by name — where `routed_slugs` below reads what the
    accounting recorded afterwards. Read through `read_findings` with `shape`,
    the brief schema filled from the target's list of kinds, so a record that
    is missing and one that cannot be read — a findings list replaced by
    something else among them — both answer no slugs, since nothing can be
    named from either, and a record that reads answers the slugs of the
    findings it kept.

    Beside those, where the attempt's decisions record exists and reads, it
    answers every slug that record records as routed, each once and after the
    kept findings' slugs: a later verdict decides every routed finding by its
    slug whatever the findings record now holds, so the coordinator matching
    a verdict's entries against these must match an entry naming a routed
    finding whose findings-record entry was since left out, or whose findings
    record cannot be read, to that finding rather than count it as one of the
    checking stage's own. Where no decisions record exists the slugs are the
    findings record's alone, as before. Empty where no inspection ran and
    nothing was routed, and read by nothing that routes.
    """
    kept: tuple = ()
    try:
        record = read_findings(run_dir, artifact, attempt, shape=shape).record
        if record is not None and record.get("ran"):
            kept = tuple(
                one["slug"] for one in record.get("findings") or ()
                if isinstance(one, dict) and isinstance(one.get("slug"), str)
                and one["slug"]
            )
    except Exception:  # noqa: BLE001 - reading a record may not become a failure
        kept = ()
    try:
        routed = tuple(
            one for one in read_decisions(run_dir, artifact, attempt).fields.get(
                "routed_slugs") or ()
            if isinstance(one, str) and one)
    except Exception:  # noqa: BLE001 - reading a record may not become a failure
        routed = ()
    return tuple(dict.fromkeys(kept + routed))


#: The field the coordinator adds, beside the findings it hands the judging
#: stage, naming each entry the reading left out of the findings record and
#: what failed — in `LeftOut.said`, the words the first verdict's events.log
#: note names it in. The Inspector never writes it, and the record's writer
#: never writes it, so a finding handed to the stage and the run's own
#: statement about the record cannot be mistaken for each other. Declared once
#: here; the verifier prompts name it and the tests read it from here.
HANDED_LEFT_OUT_FIELD = "coordinator_left_out"

#: The field of the statement the coordinator hands the judging stage in place
#: of a findings record that is present and cannot be read, carrying the
#: reading's own words for why — `RecordReading.problem` — or, where composing
#: what is handed itself failed, what failed. Nothing of the record's text is
#: in it. Declared once here, on `HANDED_LEFT_OUT_FIELD`'s terms.
HANDED_UNREADABLE_FIELD = "coordinator_could_not_read"

#: Both fields, so whatever holds each shipped prompt to naming them reads
#: them from here rather than from a list of its own.
HANDED_STATEMENT_FIELDS = (HANDED_LEFT_OUT_FIELD, HANDED_UNREADABLE_FIELD)


def _could_not_read_statement(words: str) -> str:
    """The statement handed in place of a findings record the run could not
    read: one object carrying `words` under `HANDED_UNREADABLE_FIELD`, and
    nothing of the record's text.
    """
    return json.dumps({HANDED_UNREADABLE_FIELD: words}, indent=2) + "\n"


def findings_handed_over(run_dir: Path, artifact: str, attempt: int, *,
                         shape: BriefShape | None = None) -> str | None:
    """What the judging stage is handed of the attempt's findings record, or
    None where no record is there.

    Composed from the one reading, `read_findings` with `shape` — the brief
    schema filled from the target's list of kinds, the reading every reader of
    the record shares — so what the stage reviews is exactly what the run
    accounts for and files, and what it is handed says what the run did with
    the record:

    - Where the reading left entries out, the record without them, written
      as before, with `HANDED_LEFT_OUT_FIELD` added beside the findings,
      naming each entry left out and what failed, in `LeftOut.said`. A
      record whose every finding was left out is therefore never handed as
      an empty findings list alone, which is what an inspection that found
      nothing is handed.
    - Where the record is present and cannot be read, for any reason the
      reading gives — its text unreadable, not parsing, not an object, a list
      field holding something else, or a finding to judge under a list of
      kinds that cannot be loaded — a statement in place of the record's
      text, carrying the reading's own words for why under
      `HANDED_UNREADABLE_FIELD` and nothing of the text itself.
    - Where the reading left nothing out, the record's text exactly as it
      stands, byte for byte as before, with nothing beside it.

    Both fields are the coordinator's and never the Inspector's, and the
    verifier prompts say what each means. Raises nothing: a failure anywhere
    in composing what is handed hands the could-not-read statement naming what
    failed, never the record's text unread, so this cannot stop the run.
    """
    path = Path(run_dir) / findings_artifact_file(artifact, attempt)
    try:
        if not path.is_file():
            return None
        reading = read_findings(run_dir, artifact, attempt, shape=shape)
        if reading.absent:
            return None
        if reading.unreadable:
            return _could_not_read_statement(reading.problem)
        if reading.left_out:
            handed = dict(reading.record)
            handed[HANDED_LEFT_OUT_FIELD] = [one.said for one in reading.left_out]
            return json.dumps(handed, indent=2) + "\n"
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as error:  # noqa: BLE001 - the hand-off may not stop the run
        try:
            return _could_not_read_statement(
                f"composing what the judging stage is handed failed: "
                f"{type(error).__name__}: {error}")
        except Exception:  # noqa: BLE001 - not even the statement may raise
            return None


#: The field of the statement handed in place of the list of what the run
#: still holds where that list could not be composed, carrying what failed.
HOLDS_UNCOMPOSED_FIELD = "coordinator_could_not_compose"

#: The field the list of what the run still holds is handed under.
HOLDS_FIELD = "findings_the_run_holds"

#: The keys of one finding of that list, beside its slug and its words: who
#: found it, whether the story has changed a file it is about, where it
#: stands, why it was left, each part of its fix still to be made, and, where
#: this attempt's inspection found again something the run had decided, what
#: was decided before — how it stood, and why.
HOLDS_FOUND_BY_FIELD = "found_by"
HOLDS_OWNED_FIELD = "about_a_file_the_story_changed"
HOLDS_STANDS_FIELD = "stands"
HOLDS_WHY_FIELD = "why_it_was_left"
HOLDS_STILL_OWED_FIELD = "still_to_be_made"
HOLDS_DECIDED_BEFORE_FIELD = "decided_before"
HOLDS_STOOD_FIELD = "stood"
HOLDS_WHY_BEFORE_FIELD = "why"


def finding_files(finding) -> frozenset:
    """The files a finding is about: the bare paths a brief's identity is
    built from for one an inspection wrote, and for one the checking stage
    raised the file of each entry raising it and the files it names.
    """
    if not isinstance(finding, dict):
        return frozenset()
    try:
        files = set(inspection.bare_paths(finding))
    except Exception:  # noqa: BLE001 - a malformed finding names what it can
        files = set()
    for one in entries_raising(finding):
        path = entry_path(one)
        if path:
            files.add(inspection.bare_path(path))
    for path in finding.get(RAISED_PATHS) or ():
        if isinstance(path, str) and path.strip():
            files.add(inspection.bare_path(path.strip()))
    return frozenset(files)


def settle_names(found, known: dict) -> tuple[list, list]:
    """The findings of one report with every reused name settled, and each
    renaming as (the name the Inspector gave, the name the run follows it by).

    Slugs name a defect and never a file, so inspections can give one name to
    different defects. Where a finding uses a slug the run already has — in
    an earlier report, `known` mapping each to the files its finding is about,
    or earlier in this same report — it is the finding under that slug, or
    under a name the run numbered from it (`slug-2`, `slug-3` and on), that it
    shares a file with, whatever the category: the bare slug where it shares
    one with that, and otherwise the first numbered name it shares one with,
    so a finding the run renamed and an inspection reports again is followed
    by the one name it already has. Where it shares a file with none of them
    it is numbered: the first of `slug-2`, `slug-3` and on that nothing
    holds. `found` is what an invocation found, each carrying its finding.
    """
    used = {slug: set(files) for slug, files in known.items()}
    settled: list = []
    renamed: list = []
    for one in found:
        finding = getattr(one, "finding", None)
        slug = _slug_of(finding)
        files = finding_files(finding)
        if slug and slug in used and not (used[slug] & files):
            new = _name_followed_by(slug, files, used)
            renamed.append((slug, new))
            one = replace(one, finding={**finding, "slug": new})
            slug = new
        if slug:
            used.setdefault(slug, set()).update(files)
        settled.append(one)
    return settled, renamed


def _name_followed_by(slug: str, files, used: dict) -> str:
    """The name a finding reported under `slug`, sharing no file with the
    finding the run follows under that bare slug, is followed by: the first
    name the run numbered from it whose finding shares a file with this one,
    or the first numbered name nothing holds.
    """
    numbered = re.compile("^" + re.escape(slug) + r"-([1-9]\d*)$")
    taken = sorted((int(matched.group(1)), name) for name in used
                   for matched in [numbered.match(name)]
                   if matched and int(matched.group(1)) >= 2)
    for _, name in taken:
        if used[name] & files:
            return name
    number = 2
    while f"{slug}-{number}" in used:
        number += 1
    return f"{slug}-{number}"


def _known_files(run_dir: Path, artifact: str, *,
                 shape: BriefShape | None = None) -> dict:
    """Each slug the run already follows, with the files its finding is
    about, its records read with `shape`, the brief schema filled from the
    target's list of kinds. Raises nothing: a reading that fails knows no
    slug.
    """
    try:
        return {slug: finding_files(stand.finding)
                for slug, stand in where_findings_stand(
                    run_dir, artifact, shape=shape).items()}
    except Exception:  # noqa: BLE001 - reading a record may not become a failure
        return {}


def _owned(stand, owned) -> bool:
    """Whether the story has changed a file a finding is about."""
    return bool(finding_files(stand.finding) & frozenset(owned or ()))


def _held_item(stand, owned) -> dict:
    """One finding of the list the verifier is handed, as written, with who
    found it, whether the story changed a file it is about, where it stands
    and why, and what of its fix is still to be made.
    """
    if stand.kind == OWN:
        found_by = "raised by a verification of the run"
    elif stand.home is not None:
        found_by = f"the inspection of {stand.home.said()}"
    else:
        found_by = "an inspection of the run"
    item = {"slug": stand.slug, HOLDS_FOUND_BY_FIELD: found_by,
            HOLDS_OWNED_FIELD: _owned(stand, owned),
            HOLDS_STANDS_FIELD: stand.state}
    if isinstance(stand.finding, dict):
        item["finding"] = stand.finding
    entry = _sent_on_entry(stand) if stand.state in SENT_ON else stand.entry
    why = _recorded_ground(entry) if isinstance(entry, dict) else ""
    if why:
        item[HOLDS_WHY_FIELD] = why
    if stand.owed:
        item[HOLDS_STILL_OWED_FIELD] = list(stand.owed)
    return item


def findings_the_run_holds(run_dir: Path, artifact: str, attempt: int, *,
                           shape: BriefShape | None = None,
                           owned=()) -> str | None:
    """What every verification is handed beside the attempt's findings
    record: each finding the run would send on if it completed now, except
    the ones that record holds and no verdict has decided, or None where
    there is none.

    Read through `where_findings_stand`, so it does not depend on the next
    inspection: one that could not be made, or whose record cannot be read,
    loses nothing. Each finding is given as written, with who found it,
    whether the story has changed a file it is about (`owned` being the files
    `story_coordinator.changed_over_the_run` names), why it was left and what
    of its fix is still to be made. One an earlier verdict dropped, repaired
    or settled is not handed on, unless this attempt's inspection found it
    again: then the list says what was decided of it before, and why.

    Composed afresh on every verification. Raises nothing: where it cannot be
    composed, a statement saying what failed is handed in its place.
    """
    try:
        stands = where_findings_stand(run_dir, artifact, shape=shape)
        this = current_inspection(run_dir, attempt)
        held: list = []
        for stand in stands.values():
            here = follows(stand, this)
            before = stand.before
            again = (here and before is not None and before.decided)
            if stand.state in SENT_ON:
                # The attempt's findings record hands the verifier its routed
                # findings itself; one about another file it holds is handed
                # here, so the verifier can say it is already fixed or the
                # same as another.
                if (here and stand.kind == ROUTED and not stand.decided
                        and not again):
                    continue
                item = _held_item(stand, owned)
            elif again:
                item = _held_item(stand, owned)
            else:
                continue
            if again:
                said = {HOLDS_STOOD_FIELD: before.state}
                entry = before.entry if isinstance(before.entry, dict) else {}
                if _recorded_ground(entry):
                    said[HOLDS_WHY_BEFORE_FIELD] = _recorded_ground(entry)
                for name in (ALREADY_FIXED_FIELD, WRONG_FIELD, NOT_WORTH_FIELD,
                             SAME_AS_FIELD):
                    if entry.get(name):
                        said[name] = entry[name]
                item[HOLDS_DECIDED_BEFORE_FIELD] = said
            held.append(item)
        if not held:
            return None
        return json.dumps({HOLDS_FIELD: held}, indent=2) + "\n"
    except Exception as error:  # noqa: BLE001 - the hand-off may not stop the run
        try:
            return json.dumps({HOLDS_UNCOMPOSED_FIELD: (
                f"the list of the findings this run still holds could not be "
                f"composed: {type(error).__name__}: {error}")}, indent=2) + "\n"
        except Exception:  # noqa: BLE001 - not even the statement may raise
            return None


def _accounting_slugs(directory: Path, artifact: str, attempt: int,
                      key: str) -> tuple:
    """One of the slug lists an attempt's accounting artifact records.

    The two readers below differ only in which list they ask for, so they
    share this one rather than each spelling the read: two readings of one
    record are two answers that can come to disagree about what that record
    says. The directory is the run root or an earlier entry's, for the reason
    `_attempts_holding` states. Read through `read_decisions`, so a record
    that is absent and one that is present and cannot be read both record
    nothing here — a record one of whose lists was replaced by something else
    among the second, which that reading refuses rather than leaving this to
    meet a list that is not one and read nothing from it alone — and a record
    holding a damaged entry is read as that reading answers it: the entry
    left out, and each finding it cost recorded as left.
    """
    try:
        record = read_decisions(directory, artifact, attempt).fields
        return tuple(
            one for one in record.get(key) or ()
            if isinstance(one, str) and one
        )
    except Exception:  # noqa: BLE001 - reading a record may not become a failure
        return ()


def routed_slugs(run_dir: Path, artifact: str, attempt: int) -> tuple:
    """The slugs the accounting artifact records as routed on one attempt.

    Read back off the artifact rather than carried in memory, so what an
    event says about the routed findings and what the run directory records
    are one thing. Empty where no attempt was accounted, and read by nothing
    that routes: the coordinator words two events from it and decides nothing.
    """
    return _accounting_slugs(run_dir, artifact, attempt, "routed_slugs")


def _not_started(directory: Path, artifact: str, attempt: int) -> dict:
    """The fixes one attempt's accounting records as asked for and never
    started, keyed by the finding's key. Empty where it records none, which
    is every accounting written before the record existed, and where the
    record is absent or cannot be read — a record whose list of fixes not
    started, or any other list, holds something that is not a list among the
    second. An entry of the list that is damaged is left out by the reading,
    and every acted-on finding it could have been about is then read as left.
    """
    return _entries_by_slug(
        read_decisions(directory, artifact, attempt).fields.get(NOT_STARTED))


def dropped_slugs(directory: Path, artifact: str, attempt: int) -> tuple:
    """The slugs the accounting artifact records the verdict as having dropped,
    by either drop — a finding the run drops rather than sends to the backlog.

    The filing at completion does not read this: it reads each drop off the
    left entries through `dropped_findings`, so a drop whose entry was left
    out of a damaged record is not a drop there. Empty where no attempt was
    accounted and where the verdict dropped nothing, and read by nothing that
    routes.
    """
    return _accounting_slugs(directory, artifact, attempt, "dropped_slugs")


def declined_grounds(directory: Path, artifact: str, attempt: int, *,
                     shape: BriefShape | None = None) -> dict:
    """What one attempt's accounting recorded about each finding it left.

    A mapping from slug to that finding's `declined` entry as the accounting
    wrote it, so the account in the completion report reads the ground the
    verdict gave — or the record that none was given — off the artifact the
    accounting wrote rather than re-reading a verdict the run no longer holds.
    The first entry naming a slug wins, on `declined_reasons`' terms. A routed
    finding whose fix was asked for and never started is read as a left entry
    carrying that ground. Empty where no attempt was accounted, and read by
    nothing that routes.

    Where the record is present and cannot be read, nothing it decided can be
    known, so every routed finding of the attempt — read off its findings
    record through `read_findings` with `shape`, so none where that record is
    missing or cannot be read either, and none the reading left out of it —
    is a left entry carrying `UNREADABLE_DECISIONS_GROUND` and marked
    `RECORD_UNREADABLE`, built by `_left_entry` like every other, so the
    completion line counts it on that ground by its mark. A record one of
    whose lists holds something that is not a list is such a record, so no
    list here is iterated that is not one. A record holding a damaged entry
    is not: the reading leaves the entry out, and each routed finding it cost
    is a left entry carrying `DAMAGED_DECISION_GROUND` and marked
    `ENTRY_DAMAGED`, read off the record the reading answers like any other.
    An entry a writer marked keeps its mark here, as every field it wrote.
    """
    reading = read_decisions(directory, artifact, attempt)
    if reading.unreadable:
        return {
            slug: _left_on_ground(slug, RECORD_UNREADABLE)
            for slug in (_slug_of(one) for one in _findings_in(
                read_findings(directory, artifact, attempt,
                              shape=shape).record))
            if slug
        }
    grounds: dict = {}
    for entry in reading.fields.get("declined") or ():
        if not isinstance(entry, dict):
            continue
        slug = entry.get("slug")
        if isinstance(slug, str) and slug:
            grounds.setdefault(slug, entry)
    for key, recorded in _not_started(directory, artifact, attempt).items():
        if key and not recorded.get("own"):
            grounds.setdefault(key, _left_entry(key, reason=NOT_STARTED_GROUND))
    return grounds


# The same guarantee a third time, for the caller that runs after the verdict
# and before any routing. It returns nothing, raises on no path, and declares
# no parameter by which a caller could be told to stop: a failure inside it —
# an unreadable artifact, a queue that cannot be reached — is printed and
# recorded and changes neither the verdict's routing, the run's status nor its
# exit code.
def account_after_verdict(run_dir: Path, target_root: Path, config: dict,
                          harness_root: Path, story_id: str, *,
                          artifact: str, attempt: int, verdict,
                          refused_slugs=(), abandoned=None,
                          rejected=None, refused_files=None, decided=(),
                          postponed=(), own_findings=None,
                          again: bool = False,
                          first_of_attempt: bool | None = None) -> None:
    """Account for every finding routed to this story, and for every finding
    the checking stage raised itself that a verdict acted on or the run
    leaves, on every verdict of the attempt.

    Called from the verifier branch after the verdict is archived and before
    the passed/failed routing, only where the stage declares an inspection. It
    reads the attempt's findings artifact, splits the routed findings into the
    ones the verdict acted on — named by slug in the location of a blocking
    issue, a correctable finding or a repairable finding — and the remainder,
    writes the accounting artifact carrying both, and says the split in the
    run's own record. `refused_slugs` names the routed slugs the coordinator
    refused a scope extension of; a finding carrying one is left whatever its
    accepted sibling did, so the refusal the verdict now records as declined
    for it is what the accounting reads and the completion filing files.
    Empty when nothing was refused, and then the split is exactly as before
    the parameter existed.

    `abandoned` is a mapping from routed slug to why, naming the findings the
    verdict asked to have fixed by a pass whose allowance was already spent.
    It is the second reason a routed slug the verdict names is not acted on,
    and it reaches the split through the same set the refusals do — one rule
    for what acted on means, rather than a second condition beside it — while
    the mapping carries the marker and the words into the record, so the
    account in the completion report can tell an abandoned finding from a
    declined one. An abandoned finding is in the remainder and is filed at
    completion like any other left finding: the allowance refused the pass,
    not the finding. None, or empty, is a verdict that met no spent allowance,
    and then the split is exactly as before the parameter existed.

    `rejected` is the third cause the seam carries, a mapping from routed slug
    to the ground it is left on: the finding was repaired under a decision the
    repair pass carried, and the verification that pass returned to rejected
    the decision. It reaches the split through the same set the refusals and
    the abandonments do, so a rejected slug is left whatever the verdict
    named, and its ground is recorded as the reason the finding was left —
    the verification's own words, so `reason_given` is true — which is what
    the completion report names it by and what the filing at completion sends
    to the backlog. None, or empty, is a verdict that rejected nothing, and
    the split is then exactly as before the parameter existed. For
    each finding of the remainder it also records the reason the verdict's
    `declined_findings` gave for its slug, or that none was given, and the
    event says how many were declined each way — a report and never a
    decision, so a verdict carrying no `declined_findings` is accounted as it
    always was, with every left finding recorded as declined without a reason.
    It **files nothing**: the remainder is held for the run's completion, where
    `file_at_completion` files what the run still holds, each finding once, through
    `inspection.file_findings`, so its event carries `filed` and `dropped` at
    zero because that is true when it is written.

    **The latest verdict of the attempt that deals with a finding decides what
    became of it**, by one rule applied on every verdict to both kinds of
    finding — `_decide`, below, and no second copy of it. The first verdict's
    split is that rule applied to an attempt nothing has been said about yet,
    where a routed finding the verdict says nothing about is left; a later
    verdict moves findings in both directions. A finding a verdict names in an
    entry the coordinator accepted is acted on, including one an earlier
    verdict left, unless the verification rejected the decision its repair
    rested on, which only an accepted repairable finding carrying a decision
    undoes (`decided`); every part of its fix asked for, now and before, is
    then owed until the stage making it starts. A refusal — a bound refusing
    a file, or a decision naming no source (`refused_files` names the file
    of each refused repair, which stays owed) —, a spent allowance, a rejection
    and a postponed repair the returning verification declined or left
    unanswered (`postponed`) each leave it, and so does a decline by name in
    `declined_findings` that no accepted entry of the same verdict overrides:
    the latest verdict to decline a finding decides, for an earlier verdict's
    acted-on findings as for its left ones, and that verdict's reason or its
    judgement that the finding is not worth filing replaces the earlier words,
    carrying over the parts of a fix still owed and a rejected decision but
    not a spent-allowance marker. A verdict that says nothing about a finding
    keeps what was decided before, and a later verdict that changes nothing
    writes nothing. A left finding already recorded keeps the reason it was
    recorded with when a later verdict leaves it again for a cause the
    coordinator decided. One named only to be left is the exception: a later
    verdict that asks for its fix has decided it otherwise, so where the
    coordinator refuses that fix or has no pass left for it the finding is
    left on that ground, in the words that verdict raised it in, and what was
    said when it was named does not come back.

    **A fix counts as made only once every part of it is started.** Every key
    the verdict names for a fix — routed slugs and the checking stage's own
    keys alike, the latter with the finding as written — is recorded under
    `NOT_STARTED` with every part of its fix owed under `OWED_FIELD`: each
    part this verdict asks for, a file and the kind of fix asked for in it,
    beside every part owed before, whatever kept it from being made. Any key
    an earlier verdict named whose fix is still unstarted and which this
    verdict leaves acted on stays, with what it owed; a key now left is
    dropped, its left entry carrying what is still owed. `record_started_fixes`
    strikes a part off once the stage making it has passed the run ceiling
    check, and removes the key once nothing is owed. The record's readers read
    a fix not started as left, with the ground `NOT_STARTED_GROUND`. The checking
    stage's own findings a verdict acted on are recorded by key under
    `OWN_ACTED_ON`, which a resumed run reads to tell what a later stretch
    fixed, and what the stretch before it did. Both are written only where
    they hold one.

    Every move a later verdict makes on a routed finding is reported in an
    event of this kind naming the finding, the direction and the cause. The
    checking stage's own findings (`own_findings`, keyed by
    `own_finding_key`, each as the checking stage wrote it, whole where it
    raised one in several entries) are decided by
    the same rule, entering the artifact under `own_left` while the run
    leaves one and under `OWN_ACTED_ON` while a verdict has acted on one.
    While the repair of a file of the fix that a refusal refused is still
    owed, the entry recorded for that file is kept beside the entries a later
    verdict raises for other files, so the brief names the file nobody fixed.
    A later decline that moves one from acted on to left, or changes its drop,
    is named in the same event by its key with the decline's words, in a
    clause of its own; its other moves are not, because the refusal,
    rejection, abandonment and self-route events that leave one already say
    so. A retry writes the next attempt's record, beginning from where every
    finding stood when it was made. Two moments reach a later verdict's update: a
    later verdict of the attempt, and the point on the verdict the accounting
    was written on where the coordinator decides what goes back and meets a
    spent repair allowance, which it calls this from with the same facts and
    the abandonment added, for the reason its own comment there gives.

    **Neither a retry nor a stop begins the account again.** Where every
    finding of the run stands is read first, through `where_findings_stand`,
    before this verdict's word is written. A routed finding this attempt's
    inspection found again is left by default on the attempt's first verdict
    on the entry it was left on before, with its drop, its reason and what is
    still owed of its fix, where it has one. A finding of the checking stage's
    own that this attempt's record does not hold, and that this verdict names
    or leaves or a carried pass names, is decided from the latest word the run
    holds on it, wherever the verdict that said it was; one nothing here
    mentions stays where it was recorded, which is where the reading finds
    it. Every other finding an inspection of the run found — one an earlier
    attempt, an earlier entry or a pause's set-aside inspection found and this
    attempt's did not find again, and one about another file this attempt's
    inspection held — is not this record's: `_account_in_homes` decides it in
    the record of the inspection that last found it, wherever the verdict
    says something of it. A declined entry giving such a finding in full is
    read as declining it there and raises nothing here.

    **The verifier can settle a finding without filing it**, in a declined
    entry, by saying it is already fixed or the same as another finding;
    `_unusable_answers` decides which of those answers the run can use, and
    one it cannot is recorded as a field that could not be read, so the
    finding is filed.

    **A finding a declined entry raises only to leave is one of those.** Where
    an entry of `declined_findings` carries the finding in full, under a slug
    nothing in the attempt holds and no accepted entry of the verdict names, it
    is recorded under `own_left` with the entry's reason and drop, and from
    then on it is decided by the same rule as the rest, its words replaced
    where a later verdict raises it again the same way. Such an entry leaves
    its finding whatever its reason says: a blank reason is recorded as none
    given, and whether the finding is listed, filed or reported as one nothing
    can be filed for is read off the entry's other fields, as it is with a
    reason beside them. On a slug the run already follows — in this attempt
    or any earlier attempt, entry or pause, routed, held or the checking
    stage's own — the entry is read as declining that finding, again whatever
    its reason says, and the finding's words it carries are not used.
    Every attempt and stretch of the run keeps a record of its own, so a
    verdict that names or declines such a finding of an earlier one is
    recorded in its own attempt's record, which is what decides it at
    completion; one that says nothing of it leaves it standing where it was
    named. An entry raising no finding, on a slug nothing holds, is recorded
    nowhere.

    An attempt that routed nothing, and whose verdicts raised nothing of their
    own and said nothing of a finding an earlier attempt or stretch holds, is
    not accounted: a findings artifact that
    is absent, that records `ran` false, or that carries no findings leaves
    nothing to act on, nothing to hold and nothing to say, so no artifact and
    no event are written for it. That is what keeps the events.log of a run
    whose inspection was switched off byte-for-byte what it was. A verdict
    accounting as the attempt's first that meets the findings record present
    and unable to be read is not silent, though: it says so in events.log,
    naming the record and what was wrong with it, and that nothing it holds
    is accounted as routed. And one that meets a record that reads, of an
    inspection that ran, from which the reading left entries out names the
    record and each entry left out, with what failed, and says those are not
    accounted as routed; the findings beside them are split as they would be.

    A decisions record that cannot be written raises, naming the record and
    carrying the error the operating system gave, before any line says the
    split or the amendment was made, so the guard below prints it on stderr and
    writes it to events.log as a note — as the record of started fixes and the
    record of undone repairs report theirs — and never as an accounting event.
    So no line the run writes says the decisions were recorded when they were
    not, and the cross-run inspection log gains no record saying the attempt
    routed and acted on nothing. The verdict's routing, the run's status and
    its exit code are what they would have been had the write succeeded.

    A decisions record that is present and cannot be read — its text cannot be
    read, it does not parse, it holds a JSON value that is not a record, a
    field the run reads as a list holds something that is not a list, or the
    shape it is judged against cannot be loaded — is not taken for an absent
    one and written over, and no list in it is iterated.
    The verdict keeps it unchanged in the next
    set-aside directory, says so on stderr and in events.log, and then
    accounts as the attempt's first. Each routed finding it then leaves
    without naming it is left on `UNREADABLE_DECISIONS_GROUND`, recorded as
    that left entry's reason as a refusal's ground is, so its brief and the
    judgement log say the record of what the verifications decided could not
    be read rather than that the verdict recorded no reason; a finding it
    declines by name keeps the verdict's reason, and one a refusal, a spent
    allowance, a rejection or a postponement leaves keeps what that cause
    records. A move that fails raises into the guard, so nothing is written
    over the file.

    A decisions record holding a damaged entry reads: each of its own fields
    and each entry of its lists is judged on its own against the
    decisions-record shape, one that fails is left out, and each finding it
    cost is recorded in the record the reading answers as left on
    `DAMAGED_DECISION_GROUND` — the writer's own derivation, so that record
    holds exactly what a write of it would. A later verdict decides on that
    record, and where it writes over the file it says so on stderr and in
    events.log, naming the record, each entry left out with what failed, and
    the findings now recorded left, as the record of started fixes and the
    record of undone repairs say theirs.

    The attempt's findings record is read through `read_findings`, with the
    brief schema filled from the target's own list of kinds, so each finding
    in it is judged on its own and one that fails is left out of what is
    routed while the findings beside it are routed as they would be. Only the
    first verdict reads it: a later verdict rebuilds the routed findings from
    the slugs the decisions record records as routed, so it decides every one
    of them whatever has since become of the findings record, and the
    findings' words are not needed to decide by slug.

    `again` is true where the coordinator asks about the same verdict a
    second time, as it does on meeting a spent allowance: the second asking
    starts from what the first wrote, changes only what the allowance
    changes, writes no note the first already wrote of the verdict's
    answers, and keeps unusable an `already_fixed` the first asking could
    not use. A later verdict of the attempt, asked about once, can use an
    `already_fixed` even where an earlier verdict of it had the same answer
    refused.

    `first_of_attempt` is the caller's word on whether this verdict is its
    attempt's first: the verdict of the verification no correction or repair
    pass routed in this entry of the run returned to. It decides one thing,
    whether an `already_fixed` is said on the attempt's first verdict, which
    `_unusable_answers` refuses for a finding that attempt's own inspection
    has just made. A first verdict can write no decisions record — one whose
    attempt's inspection routed nothing and that asked only for the fix of a
    finding an earlier inspection made — so the record's absence cannot tell
    a later verdict from the first. None, where the caller does not say,
    keeps the reading from the record: the decisions record absent or
    unreadable. Everything else the record's presence decides — whether the
    split takes the routed findings from the findings record or from the
    record's routed slugs, the routed finding left by default on the first
    split, and the return for an attempt with nothing to account — still
    goes by the record.

    No Inspector is invoked and nothing reaches the queue from here: the agent
    runner is not on this path at all.
    """
    label = _accounting_label(story_id)
    facts_of = dict(refused_slugs=refused_slugs, abandoned=abandoned,
                    rejected=rejected, refused_files=refused_files,
                    decided=decided, postponed=postponed)
    if first_of_attempt is not None:
        first = bool(first_of_attempt)
    else:
        try:
            before = read_decisions(run_dir, artifact, attempt)
            first = before.absent or before.unreadable
        except Exception:  # noqa: BLE001 - reading a record may not become a failure
            first = True
    try:
        _account_after_verdict(
            run_dir, target_root, config, harness_root, story_id,
            artifact=artifact, attempt=attempt, verdict=verdict,
            own_findings=own_findings, again=again,
            first_of_attempt=first_of_attempt, **facts_of,
        )
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"the accounting after the verdict could not run: {error}",
                            file=sys.stderr)
        # A note, as the record of started fixes and the record of undone
        # repairs report theirs: it reaches events.log and the run's history
        # and not the cross-run inspection log, so a failed accounting is not
        # committed there as an attempt that routed and acted on nothing.
        try:
            _note(run_dir, f"{label}: it could not run: {error}")
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass
    try:
        _account_in_homes(
            run_dir, target_root, config, harness_root, story_id,
            artifact=artifact, attempt=attempt, verdict=verdict, first=first,
            say_answers=not again, again=again, **facts_of)
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"the accounting of the findings an earlier inspection found "
                            f"could not run: {error}", file=sys.stderr)
        try:
            _note(run_dir, f"{label}: what this verdict decided of the "
                           f"findings an earlier inspection found could not "
                           f"be recorded: {error}")
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass
    # What a finding said to be the same as another still owes is handed to
    # that other finding's record once a verdict has decided it, so the
    # stage that makes a part strikes it off where it is owed.
    try:
        _hand_owed_over(run_dir, artifact, label=label,
                        shape=brief_shape(target_root, config, harness_root))
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"what a merged finding still owed could not be handed over: "
                            f"{error}", file=sys.stderr)
        try:
            _note(run_dir, f"{label}: what a finding said to be the same as "
                           f"another still owed could not be handed to that "
                           f"other finding's record, so it is still passed "
                           f"to it at every reading: {error}")
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


def _account_after_verdict(run_dir: Path, target_root: Path, config: dict,
                           harness_root: Path, story_id: str, *,
                           artifact: str, attempt: int, verdict,
                           refused_slugs=(), abandoned=None,
                           rejected=None, refused_files=None, decided=(),
                           postponed=(), own_findings=None,
                           again: bool = False,
                           first_of_attempt: bool | None = None) -> None:
    """The body of the above, so the guard has one thing to guard."""
    label = _accounting_label(story_id)
    own_findings = {
        key: finding for key, finding in (own_findings or {}).items()
        if isinstance(key, str) and key and isinstance(finding, dict)
    }
    reading = read_decisions(run_dir, artifact, attempt)
    shape = brief_shape(target_root, config, harness_root)
    # Where every finding of the run stands, read once, before this verdict's
    # word is written: the first verdict after a retry or a resume goes on
    # from the word before it.
    stands = where_findings_stand(run_dir, artifact, shape=shape)
    this = current_inspection(run_dir, attempt)
    facts_of = dict(refused_slugs=refused_slugs, abandoned=abandoned,
                    rejected=rejected, refused_files=refused_files,
                    decided=decided, postponed=postponed)
    facts = _Facts.of(verdict, **facts_of)
    # Whether this is the attempt's first verdict, for the `already_fixed`
    # rule alone: the caller's word where it gave one, since a first verdict
    # can leave no record behind it, and otherwise the record's absence.
    unusable, settled = _unusable_answers(
        facts, stands, this,
        first=(bool(first_of_attempt) if first_of_attempt is not None
               else reading.absent or reading.unreadable),
        again=again)
    if unusable or settled:
        facts = _Facts.of(_without_declines(verdict, settled),
                          unusable=unusable, **facts_of)
    path = reading.path
    # The ground a routed finding this verdict leaves without naming it is
    # left on: none, as a first verdict has always left one, unless the record
    # of the attempt's earlier decisions was kept aside unread, when what is
    # known of it is that those decisions could not be read — which its entry
    # then says by its mark as well as by its reason, so it is counted on
    # that ground whatever later writes over the record.
    unnamed_mark = ""
    if reading.unreadable:
        _keep_unreadable_decisions(run_dir, reading, label)
        unnamed_mark = RECORD_UNREADABLE
    accounting = reading.record
    first = accounting is None
    # Read with the brief schema filled from the target's own list of kinds,
    # so a finding the reading leaves out is left out here as it is at the
    # coordinator's routed-slug readers, the hand-off and the filing.
    findings = read_findings(run_dir, artifact, attempt, shape=shape)
    record = findings.record
    if first:
        # The first verdict's split takes the routed findings from the
        # findings record, as it always has.
        routed = (_findings_in(record)
                  if record is not None and record.get("ran") else [])
    else:
        # A later verdict decides every finding the attempt routed by its
        # slug alone, which is all a decision needs, so it takes them from the
        # accounting's own routed slugs — as the record of started fixes
        # rebuilds them — whatever the findings record now holds: one that
        # leaves a routed finding out, cannot be read or is missing no longer
        # keeps a later verdict's decision about any finding from being
        # recorded.
        routed = [{"slug": one} for one in accounting.get("routed_slugs") or ()
                  if isinstance(one, str)]
    record_name = findings_artifact_file(artifact, attempt)

    if first and findings.unreadable:
        # A first verdict that meets the findings record present and unable to
        # be read says so rather than staying silent: nothing it holds can be
        # accounted as routed, which is what such a verdict then does.
        _problem_note(
            run_dir,
            f"{label}: the attempt's findings record {record_name} "
            f"{findings.state}, so nothing it holds is accounted as routed "
            f"on attempt {attempt}")
    elif first and record is not None and record.get("ran") and findings.left_out:
        # And one that meets a record that reads, of an inspection that ran,
        # names each entry the reading left out of it: those are not
        # accounted as routed, and the findings beside them are split exactly
        # as they would be were the left-out entries not there.
        _problem_note(
            run_dir,
            f"{label}: the attempt's findings record {record_name} left out "
            f"{'; '.join(one.said for one in findings.left_out)}, and none "
            f"of those is accounted as routed on attempt {attempt}")

    routed_here = {_slug_of(one) for one in routed}
    # Every slug an inspection of the run has used, a held one included: an
    # entry of the verdict naming one is about that finding, which is followed
    # in the record of the inspection that last found it, and is never taken
    # for a finding the checking stage raised itself.
    inspected = {slug for slug, stand in stands.items() if stand.kind != OWN}
    # What was decided before of the checking stage's own findings: what this
    # attempt's record says of each one it holds, left or acted on, and, for
    # one it does not hold, the latest word the run holds on it, wherever the
    # verdict that said it was — an earlier attempt, an earlier entry or a
    # pause's — so a finding is decided from where the verdict before left it,
    # as it would be had the run gone on. Taken for a finding this verdict or
    # a pass the run carried says something of: one nothing here mentions
    # stays where it was recorded, which is where the reading finds it.
    own_before: dict = {}
    own_acted_before: dict = {}
    if not first:
        own_before = _entries_by_slug(accounting.get("own_left"))
        own_acted_before = _entries_by_slug(accounting.get(OWN_ACTED_ON))
    held_here = {*own_before, *own_acted_before}
    said_again: dict = {}
    for key, stand in stands.items():
        if (stand.kind != OWN or key in held_here
                or (stand.record is not None and stand.record == this)
                or not (key in own_findings or facts.names(key)
                        or key in facts.leaving() or key in facts.declines())):
            continue
        if stand.state in (LEFT, DROPPED, SAME_AS, ALREADY_FIXED) and stand.entry:
            entry = {**stand.entry}
            if isinstance(stand.finding, dict):
                entry["finding"] = stand.finding
            own_before[key] = entry
            if named_only_to_be_left(stand.finding):
                said_again[key] = entry
        elif stand.state in (REPAIRED, ASKED):
            own_acted_before[key] = {"slug": key, **(
                {"finding": stand.finding}
                if isinstance(stand.finding, dict) else {})}
    # A finding this verdict raises only to leave is a decline of the
    # finding where its slug is one the run already follows, never a second
    # finding beside it.
    raised = {key: one for key, one in facts.raised.items()
              if not facts.names(key) and key not in inspected}
    if (first and not routed and not own_findings and not raised
            and not said_again and not own_before and not own_acted_before):
        # An attempt that routed nothing and whose verdict carried no finding
        # of the checking stage's own, and said nothing of one an earlier
        # attempt or stretch holds, is not accounted, which is what keeps
        # the events.log of a run whose inspection was switched off
        # byte-for-byte what it was. A findings record that could not be read,
        # or that left out every finding it held, has already said so above.
        return

    acted_before = frozenset() if first else frozenset(
        one for one in accounting.get("acted_on_slugs") or ()
        if isinstance(one, str))
    left_before = frozenset() if first else frozenset(
        one for one in accounting.get("remainder_slugs") or ()
        if isinstance(one, str))
    entries_before = {} if first else _entries_by_slug(
        accounting.get("declined"))
    not_started_before = {} if first else _entries_by_slug(
        accounting.get(NOT_STARTED))
    held_before = [] if first else [
        one for one in accounting.get(HELD_SLUGS) or ()
        if isinstance(one, str) and one]
    # What is owed of each routed finding's fix before this verdict: what this
    # record holds of it, or, on the attempt's first verdict, what was owed
    # when this attempt's inspection found it again.
    owed_before: dict = {}
    carried_before: dict = {}
    if first:
        for one in routed:
            stand = stands.get(_slug_of(one))
            if stand is None or stand.record is None or stand.record == this:
                continue
            carried_before[stand.slug] = _carried_entry(stand)
            owed_before[stand.slug] = list(stand.owed or ())
    else:
        for key, recorded in not_started_before.items():
            owed_before[key] = list(_not_started_owed(recorded) or ())

    acted: list = []
    remainder: list = []
    declined: list = []
    moves: list = []
    decided_here: dict = {}
    named_here: list = []
    for one in routed:
        slug = _slug_of(one)
        if not slug:
            # A finding nothing can name is a finding nothing acted on, and
            # filing it is the loss-free reading.
            remainder.append(one)
            declined.append(_left_entry(slug))
            continue
        if slug not in decided_here:
            # On the attempt's first verdict, a finding this attempt's
            # inspection found again goes on from what was decided before:
            # it is left on the entry it was left on, with its drop, its
            # reason and what is still owed of its fix, unless this verdict
            # says something of it.
            prior = (carried_before.get(slug) if first else
                     _left_before(slug, acted_before, left_before,
                                  entries_before))
            entry, cause = _decide(slug, prior, default=first, facts=facts,
                                   default_mark=unnamed_mark,
                                   owed_before=owed_before.get(slug, ()))
            decided_here[slug] = entry
            if cause == "named":
                named_here.append(slug)
            move = None if first else _later_move(slug, prior, entry, cause)
            if move is not None:
                moves.append(move)
        entry = decided_here[slug]
        if entry is None:
            acted.append(one)
        else:
            remainder.append(one)
            declined.append(entry)

    # The checking stage's own findings, decided by the same rule. One the run
    # leaves enters `own_left`; one a verdict acted on is recorded under
    # `OWN_ACTED_ON`, so a later decline can still leave it in the words that
    # described it and so a resumed run can tell what a later stretch fixed.
    # Each is followed through every record that knows it — left, acted on,
    # owed a fix not started, or raised by this verdict — and its words are
    # the latest at hand: this verdict's, then what a live pass carried, then
    # what an earlier record kept.
    own_words: dict = {}
    for source in (said_again, own_acted_before, not_started_before, own_before):
        for key, recorded in source.items():
            if isinstance(recorded.get("finding"), dict):
                own_words[key] = recorded["finding"]
    raised_here = facts.raised_in_entries(inspected | routed_here)
    for key, finding in own_findings.items():
        # While a refusal leaves the repair of a file of the fix owed, the
        # entry recorded for that file is the only account of what is wrong in
        # it, so it stays until a verdict raises the finding for that very
        # file.
        owed = {one["path"] for one in owed_parts(own_before.get(key))
                if one["kind"] == PART_REPAIR}
        if not owed or key not in own_words:
            own_words[key] = finding
        elif key in raised_here:
            # Raised again, for other files or for these: this verdict's
            # entries, then the recorded ones for the files still owed that it
            # did not raise.
            raising = entries_raising(finding)
            owed -= {one.get("path") for one in raising}
            own_words[key] = raised_together([*raising, *(
                one for one in entries_raising(own_words[key])
                if one.get("path") in owed)])
        # Otherwise no entry of this verdict raises it, whether or not a
        # blocking issue names it, and the words at hand are what a live pass
        # carried. That pass carried every entry but the refused one, so the
        # recorded entries, which hold that one too, stay as they are.
    # A finding this verdict raises only to leave takes its words here too,
    # unless what was decided before already holds its slug as something else:
    # a routed finding, one raised in an entry, or one a verdict acted on.
    raised = {
        key: one for key, one in raised.items()
        if key not in routed_here and key not in own_findings
        and key not in own_acted_before and key not in not_started_before
        and (key not in own_before
             or named_only_to_be_left(own_before[key].get("finding")))
    }
    own_words.update(raised)
    said_again = {key: entry for key, entry in said_again.items()
                  if key not in routed_here}
    own_keys = list(dict.fromkeys(
        list(own_before) + list(own_acted_before)
        + [key for key, recorded in not_started_before.items()
           if recorded.get("own")]
        + list(own_findings) + list(raised) + list(said_again)))
    own_left: list = []
    own_acted: list = []
    for key in own_keys:
        prior = own_before.get(key)
        if prior is None and key not in own_acted_before:
            prior = said_again.get(key)
        # A finding named only to be left stands as it was named until a
        # verdict decides it otherwise, and asking for its fix does. Where the
        # coordinator refuses that fix or has no pass left for it, the earlier
        # entry, whichever attempt or stretch wrote it, says nothing of why
        # the finding is left now, so it is left on the coordinator's ground
        # in the words this verdict raised it in, and filed.
        if (prior is not None
                and (key in facts.refused or key in facts.abandoned)
                and named_only_to_be_left(prior.get("finding"))):
            prior = None
        # What is still owed of its fix where it stands acted on: this
        # record's entry among the fixes not started, or the latest word the
        # run holds on it where another record follows it.
        stand = stands.get(key)
        own_owed = (list(stand.owed or ()) if stand is not None
                    and stand.state == ASKED and key not in not_started_before
                    else owed_before.get(key, ()))
        entry, cause = _decide(key, prior, default=False, facts=facts,
                               owed_before=own_owed)
        # A later decline is the one cause no other event reports for a
        # finding of the checking stage's own — a refusal, a rejection, an
        # abandonment and a send-back each write their own — so a decline that
        # moves one from acted on to left, or changes its drop, is named in
        # the event below as a routed finding's is. One named only to be left
        # may carry nothing a brief can be filed from, and then the event says
        # that rather than that it is sent to the backlog.
        finding = own_words.get(key)
        if not first and cause == "declined":
            unfilable = _nothing_to_file(finding, shape)
            if prior is None and entry is not None and key in own_acted_before:
                moves.append(_Move(key, True, cause, prior, own=True,
                                   unfilable=unfilable))
            elif (prior is not None and entry is not None
                    and _drop_moved(prior, entry)):
                moves.append(_Move(key, True, cause, prior, drop_changed=True,
                                   own=True, unfilable=unfilable))
        if entry is None:
            if cause == "named":
                named_here.append(key)
            own_acted.append({"slug": key, **(
                {"finding": finding} if isinstance(finding, dict) else {})})
            continue
        if not isinstance(finding, dict):
            # A finding whose words are not at hand cannot be filed from them,
            # and is skipped as it always was.
            continue
        own_left.append({**{name: value for name, value in entry.items()
                            if name != "finding"},
                         "finding": finding})

    # The fixes this verdict asked for that the run has not started: every key
    # it named for a fix, and every key an earlier verdict named whose fix is
    # still unstarted and which this verdict leaves acted on. A key now left
    # is dropped, being accounted for by its left entry. Each carries every
    # part of its fix owed: what this verdict asks for, beside what was owed
    # before, whatever kept it from being made. `record_started_fixes`
    # strikes a part off once the stage making it starts, and removes the key
    # once nothing is owed.
    acted_keys = ({slug for slug, entry in decided_here.items() if entry is None}
                  | {one["slug"] for one in own_acted})
    own_key_set = frozenset(own_keys)
    named_set = frozenset(named_here)
    not_started: list = []
    for key in list(dict.fromkeys(list(not_started_before) + named_here)):
        if key not in acted_keys:
            continue
        recorded = {"slug": key}
        if key in own_key_set:
            recorded["own"] = True
            if isinstance(own_words.get(key), dict):
                recorded["finding"] = own_words[key]
        if key in named_set:
            left_before_here = (own_before.get(key) if key in own_key_set
                                else entries_before.get(key)
                                or carried_before.get(key))
            recorded[OWED_FIELD] = sorted_parts([
                *owed_parts(left_before_here), *owed_before.get(key, ()),
                *facts.asked_parts(key)])
        elif isinstance(not_started_before.get(key, {}).get(OWED_FIELD), list):
            recorded[OWED_FIELD] = sorted_parts(
                not_started_before[key][OWED_FIELD])
        not_started.append(recorded)

    if first:
        if not routed and not own_left and not own_acted:
            return
        # A record that could not be written raises, naming the record and
        # carrying the operating system's error, before any line says the
        # split was made, as a failed record of started fixes raises, so the
        # guard above reports it on stderr and in events.log and the filing at
        # completion is not left reading a split the run claimed and never kept.
        write_accounting(run_dir, artifact, attempt, story_id,
                         routed=routed, acted_on=acted,
                         remainder=remainder, declined=declined,
                         own_left=own_left, not_started=not_started,
                         own_acted_on=own_acted)
        if routed:
            _say_split(run_dir, label, attempt, routed, acted, remainder,
                       declined, carried=frozenset(carried_before) - named_set
                       - facts.declines() - facts.leaving())
        return

    unchanged = (
        [_slug_of(one) for one in acted] == list(accounting.get("acted_on_slugs") or ())
        and [_slug_of(one) for one in remainder] == list(accounting.get("remainder_slugs") or ())
        and declined == list(accounting.get("declined") or ())
        and own_left == list(accounting.get("own_left") or ())
        and not_started == list(accounting.get(NOT_STARTED) or ())
        and own_acted == list(accounting.get(OWN_ACTED_ON) or ())
    )
    if unchanged:
        # A verdict that changes nothing writes nothing.
        return
    # Raised before the amendment is said, for the reason the first split's
    # write raises.
    write_accounting(run_dir, artifact, attempt, story_id,
                     routed=routed, acted_on=acted,
                     remainder=remainder, declined=declined,
                     own_left=own_left, not_started=not_started,
                     own_acted_on=own_acted, held=held_before,
                     settled_at=accounting.get(SETTLED_AT_FIELD))
    if reading.left_out:
        # The record this verdict wrote over held entries its reading left
        # out; it reads cleanly now, so this is the one place they are said.
        _say_written_over(run_dir, label, reading)
    if moves:
        _say_amendment(run_dir, label, attempt, moves, facts, routed=routed,
                       acted=acted, remainder=remainder, declined=declined,
                       own_acted=own_acted, own_left=own_left)


def _left_before(slug: str, acted, left, entries: dict):
    """What an attempt's record decided about a routed finding before this
    verdict, as `_decide` takes it: None where it stands acted on or nothing
    was decided, and otherwise its left entry, or one saying no reason was
    recorded where the record names it left and holds no entry for it.
    """
    if slug in acted:
        return None
    if slug in entries:
        return entries[slug]
    return _left_entry(slug) if slug in left else None


def _later_move(slug: str, prior, entry, cause: str):
    """The move a verdict after the first made of a routed finding, or None
    where an amendment has nothing to say of it. `prior` and `entry` are its
    left entry before and after, None for a finding acted on.
    """
    if (prior is None) != (entry is None):
        return _Move(slug, entry is not None, cause, prior)
    if cause != "declined" or prior is None:
        return None
    if ground_mark(prior) and not ground_mark(entry):
        # Left before because what was decided about it could not be read, and
        # now declined by name: still left, but counted among the findings the
        # verdict left, so the event names it as one whose count moved —
        # whatever its drop now is.
        return _Move(slug, True, cause, prior, ground_left=True)
    if _drop_moved(prior, entry):
        return _Move(slug, True, cause, prior, drop_changed=True)
    return None


def _say_amendment(run_dir: Path, label: str, attempt: int, moves,
                   facts, *, routed, acted, remainder, declined, own_acted,
                   own_left, later: str | None = None) -> None:
    """Say one amendment of an attempt's decisions record as an accounting
    event: each finding that moved, with why, then what the record now holds.

    A later verdict, a later entry's verdict and the record of undone repairs
    all say theirs here, so an amendment reads the same whichever wrote it.
    `later` is how the verification that moved the findings is named, for one
    that is not a later verification of the attempt. What the record now holds
    is counted off `left_split`, the derivation the record's own counts, the
    first verdict's event and the completion line read: the routed findings
    the verdict left, then — only where one of them moved, so an event about
    routed findings alone reads exactly as it did — the checking stage's own,
    then each ground's count in `ground_clauses`' words, only where it is
    above zero, so a record holding no finding left on either ground is said
    exactly as before.
    """
    split = left_split([_slug_of(one) for one in remainder], declined)
    now = (f"; now {len(acted)} acted on by the verdict, "
           f"{len(split.by_verdict)} left by it")
    if any(one.own for one in moves):
        now += (f", and of the checking stage's own {len(own_acted)} acted "
                f"on and {len(own_left)} left")
    now += ground_clauses(split.ground_counts)
    _say(run_dir,
         f"{label}: amended after attempt {attempt} was accounted; "
         + "; ".join(_move_clauses(moves, facts, later or LATER_IN_THE_ATTEMPT))
         + now + "; 0 filed, 0 dropped",
         kind=ACCOUNTING_EVENT, routed=len(routed), acted_on=len(acted),
         filed=0, dropped=0)


def _keep_unreadable_decisions(run_dir: Path, reading: RecordReading,
                               label: str) -> None:
    """Keep aside a decisions record a verdict cannot read, and say so.

    The file is moved unchanged into the next unused set-aside directory,
    through the coordinator's own `set_aside_records`, so it is named and
    numbered by the one rule a paused resume's records are, never written
    over, never read again and never deleted. Only then is it said, on stderr
    and in events.log: the line names the record and what was wrong with it,
    says the attempt's earlier decisions could not be read and are not carried
    forward, and names where the file was kept. The verdict is then accounted
    as the attempt's first, by the rule a verdict that finds no record follows.

    That verdict leaves each routed finding it does not name on
    `UNREADABLE_DECISIONS_GROUND`, as that left entry's reason, because what is
    known of such a finding is that the record of the earlier decisions about
    it could not be read — not that a verdict left it with no reason.

    A move that fails raises, naming the record and carrying the error, so the
    accounting's guard prints it and notes it and no decisions record is
    written over the unreadable file, which stays exactly as it was.
    """
    from story_coordinator import set_aside_records

    name = reading.path.name
    try:
        destination, moved = set_aside_records(Path(run_dir), [name])
        if name not in moved:
            raise FileNotFoundError(f"{name} was no longer there to move")
    except Exception as error:  # noqa: BLE001 - named and raised into the guard
        raise OSError(
            f"the decisions record {name} cannot be read ({reading.problem}) "
            f"and could not be moved aside: {error}; no decisions record was "
            f"written, so it is left as it was"
        ) from error
    kept = harness_config.relative_text(destination / name, run_dir)
    said = (f"{label}: the decisions record {name} cannot be read "
            f"({reading.problem}), so the attempt's earlier decisions could "
            f"not be read and are not carried forward; it is kept unchanged "
            f"in {kept}, which nothing reads, and this verdict is accounted "
            f"as the attempt's first")
    run_display.problem(said, file=sys.stderr)
    _note(run_dir, said)


def _say_split(run_dir: Path, label: str, attempt: int, routed, acted,
               remainder, declined, carried=frozenset()) -> None:
    """The first verdict's line: the split, in the words it has always had.

    The findings left are split by `left_split`, the derivation the record's
    own counts read: those the verdict left, with and without a reason, and
    then each ground's count in `ground_clauses`' words, only where it is
    above zero — so a verdict that left nothing on either ground writes
    exactly the line it wrote before the clauses existed. `carried` names the
    findings this attempt's inspection found again that the verdict said
    nothing of, which stand as an earlier verdict decided them: they are
    counted apart, in a clause of their own, because this verdict said
    nothing of them.
    """
    split = left_split([_slug_of(one) for one in remainder], declined)
    # The drops are counted off the one derivation the accounting artifact's
    # lists and the filing's report read, so the line and the artifact cannot
    # disagree about which findings were dropped.
    drops = dropped_findings(declined)
    dropped_by_verdict = sum(1 for one in drops
                             if one.kind == DROP_FIELDS[NOT_WORTH_FIELD])
    dropped_as_wrong = [one.slug for one in drops
                        if one.kind == DROP_FIELDS[WRONG_FIELD]]
    unreadable_drop, _ = _unreadable_slugs(declined)
    abandoned_count = sum(1 for one in declined if one["abandoned"])
    # "left by the verdict" rather than "held", because `held` is already this
    # module's word for the *other* set — the findings about files beside the
    # change, which `_summary` and the filing at completion both count under
    # that name. A reader meets the two lines together, and one saying "1 held"
    # where the next says "0 held and 1 left by the verdict" cannot tell that
    # the word changed what it was about. Both sets are held for the
    # completion; only one of them is what `held` counts.
    line = (f"{label}: {len(routed)} routed on attempt {attempt}; "
            f"{len(acted)} acted on by the verdict, {len(split.by_verdict)} "
            f"left by it for the run's completion, of which "
            f"{split.with_reason} declined with a reason and "
            f"{split.without_reason} declined without one")
    # Named only where the verdict dropped something, so a verdict carrying the
    # field nowhere writes exactly the line it wrote before this clause existed.
    if dropped_by_verdict:
        line += (f"; {dropped_by_verdict} of those the verdict judged not "
                 f"worth filing, so nothing is filed for them")
    # The two clauses below are named on the same terms, each only where there
    # is one, and each names its findings: a drop as wrong is a judgement the
    # developer may overrule, and a drop that could not be read is a finding
    # filed that the verdict meant to drop.
    if dropped_as_wrong:
        line += (f"; {len(dropped_as_wrong)} of those the verdict found wrong "
                 f"on the evidence, so nothing is filed for them: "
                 + ", ".join(dropped_as_wrong))
    if unreadable_drop:
        line += (f"; for {len(unreadable_drop)} of those a drop was asked for "
                 f"and could not be read, so they are filed: "
                 + ", ".join(unreadable_drop))
    # Named only where an allowance was spent, on the same terms: a run that
    # abandoned nothing writes exactly the line it wrote before this clause.
    if abandoned_count:
        line += (f"; {abandoned_count} of those a spent pass allowance "
                 f"abandoned, so no pass was run for them")
    # The findings left because what was decided about them could not be
    # read, counted apart from those the verdict left, in the words the
    # completion line counts them in.
    line += ground_clauses(split.ground_counts)
    carried_here = [_slug_of(one) for one in remainder
                    if _slug_of(one) in carried]
    if carried_here:
        line += (f"; {len(carried_here)} of those found again and left as an "
                 f"earlier verdict decided them, this verdict saying nothing "
                 f"of them: " + ", ".join(carried_here))
    _say(run_dir, line + "; 0 filed, 0 dropped",
         kind=ACCOUNTING_EVENT, routed=len(routed), acted_on=len(acted),
         filed=0, dropped=0)


def _accounting_directory(run_dir: Path, entry: int | None,
                          current_entry: int | None) -> Path:
    """Where the accounting of an entry's attempts is: the run root while that
    entry runs, and the directory the resume that ended it moved it under once
    a later entry is running. Omitted entries mean the run root, as it always
    was.
    """
    if (entry is not None and current_entry is not None
            and entry != current_entry):
        from story_coordinator import entry_dir

        return entry_dir(Path(run_dir), entry + 1)
    return Path(run_dir)


def _accounting_label(story_id: str, entry: int | None = None,
                      current_entry: int | None = None) -> str:
    """How a line about an attempt's accounting opens, naming the entry the
    attempt belongs to where that is not the entry now running, since each
    entry of a run numbers its attempts from one.
    """
    label = f"accounting for the findings routed to {story_id}"
    if (entry is not None and current_entry is not None
            and entry != current_entry):
        label += f" in entry {entry} of the run"
    return label


def records_following(run_dir: Path, artifact: str, entries, *,
                      asked_in: Path, attempt: int,
                      shape: BriefShape | None = None) -> list[tuple]:
    """Where what is recorded of the findings some verdict entries name is
    kept: each directory and attempt whose decisions record follows one of
    them, with the entries naming a finding it follows.

    A finding an inspection of the run found is followed in the record of the
    inspection that last found it, wherever a resume or a pause has since
    moved it, as `where_findings_stand` reads it; one the checking stage
    raised itself is followed in the record of the attempt whose verdict asked
    for its fix, `asked_in` and `attempt`. This is the rule a verdict's
    decisions are recorded by, so the record of fixes started, taken back and
    undone moves with it. The records are read with `shape`, the brief schema
    filled from the target's list of kinds, as every other reading of them
    is. Raises nothing: a reading that fails places every entry with the
    asking attempt, as before the rule existed.
    """
    entries = [one for one in entries or () if isinstance(one, dict)]
    placed: dict = {}
    try:
        stands = where_findings_stand(run_dir, artifact, shape=shape)
    except Exception:  # noqa: BLE001 - reading a record may not become a failure
        stands = {}
    for one in entries:
        homes = {(stand.home.directory, stand.home.attempt)
                 for stand in stands.values()
                 if stand.kind != OWN and stand.home is not None
                 and entry_names_key(one, stand.slug)}
        for home in homes or {(Path(asked_in), attempt)}:
            placed.setdefault(home, []).append(one)
    return [(directory, at, found) for (directory, at), found in placed.items()]


def _carried_entry(stand):
    """What an earlier verdict decided of a finding this attempt's inspection
    found again, as `_decide` takes it: its left entry where it was left,
    dropped or said to be the same as another, one left on
    `NOT_STARTED_GROUND` and owing what is still owed where its fix was asked
    for and a part of it never started, and None where nothing was decided.
    """
    if stand is None:
        return None
    if stand.state in (LEFT, DROPPED, SAME_AS) and isinstance(stand.entry, dict):
        return stand.entry
    if stand.state == ASKED:
        return _left_entry(stand.slug, reason=NOT_STARTED_GROUND,
                           owed=stand.owed or ())
    return None


#: Why the run could not use an answer of the verifier's, by the field.
UNUSABLE_ALREADY_FIXED = (
    "already_fixed was said on the attempt's first verdict of a finding that "
    "attempt's own inspection had just made, reading the tree the verdict "
    "judges")
UNUSABLE_SAME_AS = (
    "same_as names the finding itself, closes a circle, names nothing the run "
    "knows, or names a finding repaired before this one was found")


def _unusable_answers(facts: _Facts, stands: dict, this: Inspection, *,
                      first: bool,
                      again: bool = False) -> tuple[dict, frozenset]:
    """Which of the verdict's `already_fixed` and `same_as` answers the run
    cannot use, by key and field, and the keys an `already_fixed` changes
    nothing for, being about a finding the run already counts as repaired.

    An `already_fixed` cannot be used on an attempt's first verdict about a
    finding that attempt's own inspection has just made, because the
    inspection read the tree the verdict judges. The attempt's first verdict
    is the one no correction or repair pass routed in this entry of the run
    returned to, and `first` says whether this is it: the coordinator's word
    where it gave one, handed through `account_after_verdict`, and otherwise
    the attempt's decisions record being absent or unreadable. A verification
    a pass returned to judges a tree a stage has changed since the inspection
    read it, so the answer is used there, even where an earlier verdict of
    the attempt had the same answer refused. `again` is true on the second
    asking of the same
    verdict, where the coordinator meets a spent allowance, and then alone an
    `already_fixed` the first asking could not use stays unusable: without the
    coordinator's word on `first`, the record the first asking wrote makes
    the second look like a later verdict. A `same_as` cannot be used
    where it names the finding itself, closes a circle, names nothing the run
    knows, or names a finding repaired before this one was found, because the
    inspection that found this one read the repaired tree and the problem was
    still in it. Repaired before means that the verdict that asked for the
    named finding's fix, or said it is already fixed, belonged to an attempt
    before the inspection that found this one — `Stand.settled_before` — so a
    finding found first and repaired at the ask of a later verdict, after
    this one was found, can still be named.
    """
    unusable: dict = {}
    settled: set = set()
    for key in facts.already_fixed or {}:
        stand = stands.get(key)
        recorded = (stand.entry if stand is not None
                    and isinstance(stand.entry, dict) else {})
        if stand is not None and stand.state == REPAIRED:
            settled.add(key)
        elif first and follows(stand, this):
            unusable.setdefault(key, []).append(ALREADY_FIXED_FIELD)
        elif (again and stand is not None and stand.record is not None
              and (stand.record.directory, stand.record.attempt)
              == (this.directory, this.attempt)
              and ALREADY_FIXED_FIELD in (recorded.get("unreadable") or ())):
            # The same verdict asked about a second time, where the
            # coordinator meets a spent allowance, and only then: what the
            # first asking found it could not use, it still cannot. A later
            # verdict of the attempt judges a tree a pass has changed, so a
            # refusal an earlier verdict of it met does not carry over.
            unusable.setdefault(key, []).append(ALREADY_FIXED_FIELD)
    own_keys = {own_finding_key(one) for one in facts.entries} | set(
        facts.raised or {})
    chain = {key: stand.entry.get(SAME_AS_FIELD)
             for key, stand in stands.items()
             if stand.state == SAME_AS and isinstance(stand.entry, dict)}
    chain.update(facts.same_as or {})
    for key, other in (facts.same_as or {}).items():
        target = stands.get(other)
        bad = other == key or (target is None and other not in own_keys)
        seen = {key}
        step = other
        while not bad and step in chain:
            if step in seen:
                bad = True
                break
            seen.add(step)
            step = chain[step]
        if step in seen:
            bad = True
        stand = stands.get(key)
        if (not bad and target is not None and target.state in SETTLED
                and stand is not None and stand.home is not None
                and stand.kind != OWN and target.settled_before(stand.home)):
            bad = True
        if bad:
            unusable.setdefault(key, []).append(SAME_AS_FIELD)
    return ({key: tuple(fields) for key, fields in unusable.items()},
            frozenset(settled))


def _without_declines(verdict, keys) -> dict:
    """The verdict with every declined entry naming one of `keys` taken out:
    the entries an `already_fixed` said of a finding the run already counts
    as repaired, which change nothing.
    """
    if not keys or not isinstance(verdict, dict):
        return verdict
    return {**verdict, "declined_findings": [
        one for one in verdict.get("declined_findings") or ()
        if not (isinstance(one, dict) and one.get("slug") in keys)]}


# The same guarantee once more, for the caller in the stage loop that has just
# let a stage the run routed a pass or a retry into through the run ceiling
# check. It returns nothing, raises on no path, and declares no parameter by
# which a caller could be told to stop: a record it cannot read or write costs
# that record, is printed on stderr and said in events.log, and changes no
# routing, status or exit code.
def record_started_fixes(run_dir: Path, *, artifact: str, attempt: int,
                         findings, waiting=(), entry: int | None = None,
                         current_entry: int | None = None,
                         directory: Path | None = None) -> None:
    """Record that the fixes one stage makes for a routed pass or retry were
    started.

    `findings` are the verdict entries that stage makes — the corrections and
    the repairs a pass gives it, or the entries of a failing verdict its
    retry notes for it — each marked with the kind of fix it asks for, and
    `attempt` is the attempt whose record follows them. For each key the
    accounting records as a fix not started that one of them names, by
    `entry_names_key`, the parts those entries make — each file and kind — are
    struck off, an entry carrying no kind striking every part owed in its
    file, and the key is removed once nothing is owed, so the finding reads
    as repaired from then on. Called only once the stage has passed the
    run ceiling check, for a pass once for each stage that makes any of its
    fixes, so a pass routed and then stopped before one of them — by the
    ceiling, a failed clean-clone check, an escalation or a crash — leaves the
    findings that stage was to fix unfixed without having to say so.

    `waiting` are the entries of the same pass or retry whose part of a fix
    nobody has started: those of a stage the run has not reached yet or that
    it entered past, and the repairs the pass postponed. They matter only for
    an entry written before parts were recorded, which owes its fix whole: a
    key one of them names is then kept on the record. An entry owing parts
    keeps every part no starting stage makes, so a part that is never started
    leaves the finding rather than having half a fix reported as made.

    `directory` is where the record that follows the findings is — the run
    root, an earlier entry's directory, or a set-aside directory holding an
    inspection a pause set aside — as `records_following` places it, by the
    rule a verdict's decisions are recorded by. Omitted, `entry` and
    `current_entry` name it as before: the entry whose accounting holds the
    fixes and the entry now running, the accounting being the one the resume
    moved under that earlier entry's directory where they differ, and the
    run root's where both are omitted. The failure note still goes to the
    run's own events.log.

    A call that changes nothing writes nothing, so recording a started fix a
    second time changes nothing; an attempt with no accounting has nothing to
    start. A record holding a damaged entry is amended as the reading answers
    it, and where that write goes over it the run says so on stderr and in
    its own events.log, naming each entry left out and each finding now
    recorded left, so the damage the file held is said where it is lost.
    """
    try:
        directory = (Path(directory) if directory is not None else
                     _accounting_directory(run_dir, entry, current_entry))
        written_over = _record_started_fixes(
            directory, artifact=artifact, attempt=attempt, findings=findings,
            waiting=waiting)
        if written_over is not None:
            _say_written_over(
                run_dir, f"the record of the fixes started on attempt "
                         f"{attempt}", written_over)
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"the record of the fixes a pass or retry started could not be "
                            f"written: {error}", file=sys.stderr)
        try:
            _note(run_dir,
                  f"the record of the fixes the pass or retry routed on attempt "
                  f"{attempt} carries could not be written: {error}; those "
                  f"fixes are read as never started")
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


# And its inverse, for the one moment a start turns out not to have happened:
# the invocation the stage passed the ceiling for was refused, and the run
# pauses. The same guarantee, for the same reason.
def record_fixes_taken_back(run_dir: Path, *, artifact: str, attempt: int,
                            findings, entry: int | None = None,
                            current_entry: int | None = None,
                            directory: Path | None = None) -> None:
    """Record again as not started the fixes `record_started_fixes` recorded
    as started for a stage that then did not run.

    The parameters are that function's, `findings` the entries the stage was
    to make. Each key the accounting reads as acted on that one of them names
    is put back on the record of fixes not started, a finding of the checking
    stage's own with the words the accounting kept of it, so the record says
    what it said before the stage passed the run ceiling check. A key already
    there is left as it is, and a call that changes nothing writes nothing.
    """
    try:
        directory = (Path(directory) if directory is not None else
                     _accounting_directory(run_dir, entry, current_entry))
        written_over = _record_fixes_taken_back(
            directory, artifact=artifact, attempt=attempt, findings=findings)
        if written_over is not None:
            _say_written_over(
                run_dir, f"the record of the fixes not started on attempt "
                         f"{attempt}", written_over)
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"the record of the fixes a refused stage did not start could "
                            f"not be written: {error}", file=sys.stderr)
        try:
            _note(run_dir,
                  f"the record of the fixes the pass routed on attempt "
                  f"{attempt} carries could not be written: {error}; those the "
                  f"refused stage was to make are read as started")
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


def _say_written_over(run_dir: Path, label: str,
                      reading: RecordReading) -> None:
    """Say, on stderr and in the run's own events.log, that a decisions record
    whose reading left entries out has been written over. Reporting may not
    become the failure, so a note that cannot be written is passed over.
    """
    said = decisions_written_over(label, reading)
    run_display.problem(said, file=sys.stderr)
    try:
        _note(run_dir, said)
    except Exception:  # noqa: BLE001 - reporting may not become the failure
        pass


def _record_started_fixes(run_dir: Path, *, artifact: str, attempt: int,
                          findings, waiting=()):
    """The body of the above, so the guard has one thing to guard.

    Answers the reading of the record it wrote over where that reading left
    entries out, for the guard, which holds the run's own directory, to say
    so; None where it wrote nothing or wrote over a record that left nothing
    out.
    """
    reading, owed = _fixes_owed(run_dir, artifact, attempt)
    if not owed:
        return None
    remaining: list = []
    for one in owed:
        key = one["slug"]
        parts = _not_started_owed(one)
        if not parts:
            # Written before parts existed: the fix is owed whole, and is
            # started once a stage making a part of it starts and no stage
            # still to come makes another.
            if not _any_names(findings, key) or _any_names(waiting, key):
                remaining.append(one)
            continue
        left = strike_parts(parts, parts_made_by(findings, key))
        if left:
            remaining.append({**one, OWED_FIELD: left})
    if remaining == owed:
        return None
    return _write_again(run_dir, artifact, attempt, reading,
                        **{NOT_STARTED: remaining})


def _record_fixes_taken_back(run_dir: Path, *, artifact: str, attempt: int,
                             findings):
    """The body of `record_fixes_taken_back`, answering what
    `_record_started_fixes` answers.

    What is put back is composed as the accounting composes a fix not started:
    the slug of a routed finding, and for one of the checking stage's own its
    key, the mark saying so and its words.
    """
    reading, owed = _fixes_owed(run_dir, artifact, attempt)
    if reading.absent:
        return None
    acted = [{"slug": one} for one in reading.record.get("acted_on_slugs") or ()
             if isinstance(one, str)]
    for key, kept in _entries_by_slug(reading.record.get(OWN_ACTED_ON)).items():
        words = kept.get("finding")
        acted.append({"slug": key, "own": True, **(
            {"finding": words} if isinstance(words, dict) else {})})
    by_slug = {one["slug"]: one for one in owed}
    changed = False
    for one in acted:
        made = parts_made_by(findings, one["slug"])
        if not made:
            continue
        existing = by_slug.get(one["slug"])
        if existing is None:
            # Struck off whole by the start taken back: every part the
            # stage was to make is owed again, and no other.
            by_slug[one["slug"]] = {**one, OWED_FIELD: sorted_parts(made)}
            changed = True
            continue
        parts = _not_started_owed(existing)
        if not parts:
            continue
        again = sorted_parts([*parts, *made])
        if again != list(parts):
            by_slug[one["slug"]] = {**existing, OWED_FIELD: again}
            changed = True
    if not changed:
        return None
    return _write_again(run_dir, artifact, attempt, reading,
                        **{NOT_STARTED: list(by_slug.values())})


def _any_names(entries, key: str) -> bool:
    """Whether any of some verdict entries names a finding's key."""
    return any(entry_names_key(entry, key) for entry in entries or ()
               if isinstance(entry, dict))


def _fixes_owed(run_dir: Path, artifact: str, attempt: int) -> tuple:
    """The reading of one attempt's decisions record and the fixes it records
    as not started, none where the attempt has no record. Raises where the
    record is present and cannot be read.
    """
    reading = read_decisions(run_dir, artifact, attempt)
    if reading.unreadable:
        raise ValueError(
            f"the decisions record {reading.path.name} cannot be read: "
            f"{reading.problem}")
    if reading.absent:
        return reading, []
    return reading, [
        one for one in reading.record.get(NOT_STARTED) or ()
        if isinstance(one, dict) and isinstance(one.get("slug"), str)]


def _write_again(run_dir: Path, artifact: str, attempt: int,
                 reading: RecordReading, **changed):
    """Write one attempt's decisions record again as the reading answers it,
    with each list in `changed`, under the name the record gives it, in place
    of the one the reading holds. Answers the reading where it left entries
    out, which this write loses, and None otherwise.
    """
    record = {**reading.record, **changed}

    def by_slug(key: str) -> list:
        return [{"slug": one} for one in record.get(key) or ()
                if isinstance(one, str)]

    write_accounting(
        run_dir, artifact, attempt, str(record.get("story_id") or ""),
        routed=by_slug("routed_slugs"), acted_on=by_slug("acted_on_slugs"),
        remainder=by_slug("remainder_slugs"),
        declined=list(record.get("declined") or ()),
        filed=int(record.get("filed") or 0),
        dropped=int(record.get("dropped") or 0),
        reason=str(record.get("reason") or ""),
        own_left=record.get("own_left"), not_started=record.get(NOT_STARTED),
        own_acted_on=record.get(OWN_ACTED_ON), held=record.get(HELD_SLUGS),
        settled_at=record.get(SETTLED_AT_FIELD),
    )
    return reading if reading.left_out else None


def _account_in_homes(run_dir: Path, target_root: Path, config: dict,
                      harness_root: Path, story_id: str, *, artifact: str,
                      attempt: int, verdict, first: bool,
                      refused_slugs=(), abandoned=None, rejected=None,
                      refused_files=None, decided=(), postponed=(),
                      say_answers: bool = True,
                      again: bool = False) -> None:
    """Record what a verdict decides of every finding an inspection of the run
    found that this attempt's own accounting does not decide, each in the
    record of the inspection that last found it.

    That is every finding an earlier attempt, an earlier entry or a pause's
    set-aside inspection found and this attempt's inspection did not find
    again, and every finding about another file this attempt's inspection
    held: whatever brought it here — a pass the run carried, or the verdict
    naming its slug, asking for its fix again, declining it or answering it —
    what this verdict decides of it is recorded with the inspection that last
    found it, which holds the Inspector's words, the category and the
    severity a brief is filed from, so one record of a finding cannot
    disagree with itself. A held finding is entered among that record's
    routed findings and named under `HELD_SLUGS` the first time a verdict
    says something of it, and a record that is missing is made then.

    The rule is `account_after_verdict`'s, `_decide`, applied to the same
    verdict and the same facts, with the left entry the record already holds
    as what was decided before. One the verdict says nothing about keeps what
    was decided before, and its record is not opened for it: nothing is
    decided by silence. A finding named in an accepted entry stands acted on
    and owes every part of its fix asked for, now and before, until the stage
    making each starts it.

    What moves is said in the run's own events.log as an amendment, naming
    where the record is. Each record is amended on its own, and one that
    cannot be read or written costs the decisions about the findings in it,
    is printed on stderr and noted, and changes no routing, status or exit
    code.

    `first` is whether the verdict is its attempt's first, as
    `account_after_verdict` settled it, and `again` whether this is the
    second asking of the same verdict, both for `_unusable_answers`.
    """
    shape = brief_shape(target_root, config, harness_root)
    stands = where_findings_stand(run_dir, artifact, shape=shape)
    this = current_inspection(run_dir, attempt)
    facts_of = dict(refused_slugs=refused_slugs, abandoned=abandoned,
                    rejected=rejected, refused_files=refused_files,
                    decided=decided, postponed=postponed)
    facts = _Facts.of(verdict, **facts_of)
    unusable, settled = _unusable_answers(facts, stands, this, first=first,
                                          again=again)
    if unusable or settled:
        facts = _Facts.of(_without_declines(verdict, settled),
                          unusable=unusable, **facts_of)
    if say_answers:
        _say_answers(run_dir, _accounting_label(story_id), attempt, facts,
                     unusable, settled)
    decided_here = frozenset(routed_slugs(run_dir, artifact, attempt))
    leaving = facts.leaving()
    homes: dict = {}
    for slug, stand in stands.items():
        if (stand.kind == OWN or stand.home is None or slug in decided_here
                or not (slug in leaving or facts.names(slug))):
            continue
        homes.setdefault(stand.home, []).append(stand)
    for home, followed in homes.items():
        slugs = [one.slug for one in followed]
        try:
            _account_in_home(run_dir, home, artifact=artifact,
                             story_id=story_id, stands=followed, facts=facts,
                             current=home == this,
                             verdict_at=(this.place[0], this.attempt))
        except Exception as error:  # noqa: BLE001 - the totality is the guarantee
            run_display.problem(f"the accounting for {home.said()} could not be amended "
                                f"with a later verdict: {error}", file=sys.stderr)
            try:
                _note(run_dir,
                      f"the accounting for {home.said()} could not be amended "
                      f"with what this verification decided about "
                      f"{', '.join(slugs)}: {error}")
            except Exception:  # noqa: BLE001 - reporting may not become the failure
                pass


def _say_answers(run_dir: Path, label: str, attempt: int, facts: _Facts,
                 unusable: dict, settled) -> None:
    """Say in events.log, once per verdict, which findings it said are
    already fixed or the same as another, which of those answers the run
    could not use and so files the finding, and which changed nothing,
    being about a finding the run already counts as repaired. Says nothing
    where the verdict gave neither answer. Reporting may not become the
    failure.
    """
    clauses: list = []
    if facts.already_fixed:
        clauses.append("said to be already fixed, so nothing is filed for "
                       "them: " + "; ".join(
                           f"{key}: {words}"
                           for key, words in facts.already_fixed.items()))
    if facts.same_as:
        clauses.append("said to be the same as another, which is accounted "
                       "for from then on: " + "; ".join(
                           f"{key} as {other}"
                           for key, other in facts.same_as.items()))
    if unusable:
        clauses.append("an answer the run could not use, so each is filed "
                       "with a note that it could not be read: " + "; ".join(
                           f"{key} ({', '.join(fields)})"
                           for key, fields in unusable.items()))
    if settled:
        clauses.append("said to be already fixed of a finding the run "
                       "already counts as repaired, which changes nothing: "
                       + ", ".join(sorted(settled)))
    if not clauses:
        return
    try:
        _note(run_dir, f"{label}: the verdict on attempt {attempt} answered "
                       f"findings the run holds; " + "; ".join(clauses))
    except Exception:  # noqa: BLE001 - reporting may not become the failure
        pass


def _account_in_home(run_dir: Path, home: Inspection, *, artifact: str,
                     story_id: str, stands, facts, current: bool,
                     verdict_at: tuple = ()) -> None:
    """The body of the above for one record, so the guard has one thing to
    guard. Says what it wrote over and what moved only once the record is
    written, as `_record_undone_repairs` does.

    `verdict_at` is where in the run this verdict stands, as the entry of the
    run counted from 0 and the attempt. Where the record is another attempt's,
    entry's or pause's than this verdict's (`current` false), each finding
    this verdict asks to have fixed or says is already fixed is entered under
    `SETTLED_AT_FIELD` with it, and one it leaves otherwise is taken out of
    that list, so a `same_as` answer naming the finding later is judged by
    when the verdict that settled it stood rather than by where the finding
    was found.
    """
    directory, attempt = home.directory, home.attempt
    reading, owed = _fixes_owed(directory, artifact, attempt)
    if reading.absent:
        reading = replace(reading, record={"story_id": story_id,
                                           "attempt": attempt})
    record = reading.record
    routed = [one for one in record.get("routed_slugs") or ()
              if isinstance(one, str)]
    held = [one for one in record.get(HELD_SLUGS) or () if isinstance(one, str)]
    acted = [one for one in record.get("acted_on_slugs") or ()
             if isinstance(one, str)]
    remainder = [one for one in record.get("remainder_slugs") or ()
                 if isinstance(one, str)]
    declined = list(record.get("declined") or ())
    entries = _entries_by_slug(declined)
    settled_at = [one for one in record.get(SETTLED_AT_FIELD) or ()
                  if isinstance(one, dict)]
    before = (list(routed), list(held), list(acted), list(remainder),
              list(declined), list(owed), list(settled_at))
    moves: list = []

    def settle(slug: str, settled: bool) -> None:
        """Enter where this verdict stands for `slug`, or take it out."""
        nonlocal settled_at
        if current or len(verdict_at) != 2:
            return
        entry = {"slug": slug, SETTLED_ENTRY_FIELD: verdict_at[0],
                 SETTLED_ATTEMPT_FIELD: verdict_at[1]}
        kept = [entry if settled and one.get("slug") == slug else one
                for one in settled_at
                if settled or one.get("slug") != slug]
        if settled and entry not in kept:
            kept.append(entry)
        settled_at = kept

    for stand in stands:
        slug = stand.slug
        # A finding this record has not followed before goes on from what an
        # earlier record decided of it; one it has, from what it says. Only a
        # finding it followed before can have moved within it, so only that
        # one is named as moved.
        followed_before = slug in routed
        if followed_before:
            prior = _left_before(slug, acted, remainder, entries)
        else:
            routed.append(slug)
            if stand.kind == HELD:
                held.append(slug)
            prior = _carried_entry(stand)
        was_owed = next((one for one in owed if one["slug"] == slug), None)
        left, cause = _decide(slug, prior, default=False, facts=facts,
                              owed_before=_not_started_owed(was_owed) or ())
        move = (_later_move(slug, prior, left, cause) if followed_before
                else None)
        if move is not None:
            moves.append(move)
        if left is None:
            if slug not in acted:
                remainder = [one for one in remainder if one != slug]
                declined = [one for one in declined if one.get("slug") != slug]
                acted.append(slug)
            if cause == "named":
                owed = [one for one in owed if one["slug"] != slug]
                owed.append({"slug": slug, OWED_FIELD: sorted_parts([
                    *owed_parts(prior), *(_not_started_owed(was_owed) or ()),
                    *facts.asked_parts(slug)])})
                settle(slug, True)
            continue
        if slug in acted:
            acted.remove(slug)
        if slug not in remainder:
            remainder.append(slug)
        if slug in entries:
            declined = [left if one.get("slug") == slug else one
                        for one in declined]
        else:
            declined.append(left)
            entries[slug] = left
        owed = [one for one in owed if one["slug"] != slug]
        settle(slug, _left_state(left) == ALREADY_FIXED)
    if before == (routed, held, acted, remainder, declined, owed, settled_at):
        return
    written_over = _write_again(
        directory, artifact, attempt, reading, routed_slugs=routed,
        acted_on_slugs=acted, remainder_slugs=remainder, declined=declined,
        **{NOT_STARTED: owed, HELD_SLUGS: held, SETTLED_AT_FIELD: settled_at})
    label = _accounting_label(story_id)
    if home.entry is not None:
        label += f" in entry {home.entry - 1} of the run"
    if home.set_aside:
        label += ", in an inspection a pause set aside"
    if written_over is not None:
        _say_written_over(run_dir, label, written_over)
    if moves:
        _say_amendment(
            run_dir, label, attempt, moves, facts,
            routed=routed, acted=acted,
            remainder=[{"slug": one} for one in remainder],
            declined=declined, own_acted=record.get(OWN_ACTED_ON) or (),
            own_left=record.get("own_left") or (),
            later=(LATER_IN_THE_ATTEMPT if current
                   else LATER_IN_THE_RUN if home.entry is not None
                   else LATER_ATTEMPT))


def _hand_owed_over(run_dir: Path, artifact: str, *, label: str,
                    shape: BriefShape | None = None) -> None:
    """Hand what each finding said to be the same as another still owes of
    its fix over to the record of the finding it names, once a verdict has
    decided that one: merged into its entry among the fixes not started where
    it stands acted on, or into its left entry where it stands left. The
    merged finding's entry then owes nothing, so a part the other finding's
    stage starts is struck off where it is owed and is never passed again.

    Where the finding named has no decision yet, nothing is handed over and
    `_pass_owed` goes on passing what is owed at every reading; where it
    stands dropped, already fixed or merged in turn, neither passes anything
    to it. The other
    finding's record is written first and the merged one's after, so a write
    that fails between them costs at most a part owed in both records, which
    keeps the other finding from being counted repaired and never loses the
    part. A record that cannot be read or written costs that one hand-over,
    said in events.log; the rest go on. Raises only where the reading itself
    fails, for the caller's guard.
    """
    stands = where_findings_stand(run_dir, artifact, shape=shape,
                                  pass_owed=False)
    for slug, stand in stands.items():
        if (stand.state != SAME_AS or not stand.owed or stand.record is None
                or not isinstance(stand.entry, dict)):
            continue
        other = _merged_into(stands, slug)
        target = stands.get(other)
        if (target is None or target.record is None
                or target.state not in (ASKED, REPAIRED, LEFT)):
            continue
        parts = sorted_parts(stand.owed)
        try:
            _owe_parts(target, parts, artifact=artifact)
            _owe_parts(stand, [], artifact=artifact, replace_owed=True)
        except Exception as error:  # noqa: BLE001 - costs this finding alone
            _note(run_dir, f"{label}: what {slug} still owed of its fix, said "
                           f"to be the same as {other}, could not be handed "
                           f"to {other}'s record, so it is still passed to it "
                           f"at every reading: {error}")
            continue
        _note(run_dir, f"{label}: what {slug} still owed of its fix, said to "
                       f"be the same as {other}, is owed of {other} from now "
                       f"on: {parts_said(parts)}")


def _owe_parts(stand, parts, *, artifact: str, replace_owed: bool = False) -> None:
    """Write `parts` as owed of one finding in the record holding the latest
    word on it: beside what it owed, or in its place where `replace_owed`.
    A finding that stands acted on owes them in its entry among the fixes not
    started, made where it has none; one that stands left, in its left
    entry. An entry of fixes not started written before parts existed owes
    the fix whole, and is left as it is.
    """
    made = stand.record
    reading, owed = _fixes_owed(made.directory, artifact, made.attempt)
    if reading.absent:
        return

    def owing(entry: dict) -> dict:
        now = sorted_parts(parts if replace_owed else [*owed_parts(entry), *parts])
        return {**entry, OWED_FIELD: now}

    if stand.state in (LEFT, SAME_AS):
        field = "own_left" if stand.kind == OWN else "declined"
        entries = [owing(one) if isinstance(one, dict)
                   and one.get("slug") == stand.slug else one
                   for one in reading.record.get(field) or ()]
        _write_again(made.directory, artifact, made.attempt, reading,
                     **{field: entries})
        return
    existing = next((one for one in owed if one["slug"] == stand.slug), None)
    if existing is not None and _not_started_owed(existing) is None:
        return
    if existing is None:
        existing = {"slug": stand.slug}
        if stand.kind == OWN:
            existing["own"] = True
            if isinstance(stand.finding, dict):
                existing["finding"] = stand.finding
        owed = [*owed, existing]
    owed = [{**one, OWED_FIELD: sorted_parts(
                [*(_not_started_owed(one) or ()), *parts])}
            if one is existing else one for one in owed]
    _write_again(made.directory, artifact, made.attempt, reading,
                 **{NOT_STARTED: owed})


def record_undone_repairs(run_dir: Path, *, artifact: str, attempt: int,
                          undone, findings=(), entry: int | None = None,
                          current_entry: int | None = None,
                          directory: Path | None = None) -> None:
    """Amend the accounting for an attempt with repairs the coordinator undid.

    A repair resting on the story's own code that touched older code is put
    back to the checkpoint made before it, and the decision it rested on is
    refused. The verdict that routed it named the finding for a fix, so the
    accounting recorded it as acted on; this moves it to the left findings
    with the refusal as its ground, as a spent allowance amends the same
    record, owing the repair put back in each file of its fix beside every
    part its entry among the fixes not started still owed — so it is filed at
    completion, its brief naming each part, unless a later verification asks
    for those parts again and the stages making them start them, and is never
    reported as repaired while one is owed. `undone` maps each key — a routed
    slug, or a key of the checking stage's own — to its ground; `findings`
    are the verdict entries the undone repair carried, whose files are the
    files of the fix, so a finding of the checking stage's own is left in the
    words that described it.

    `entry` is the entry whose accounting holds those findings and
    `current_entry` the entry now running, resolved as `record_started_fixes`
    resolves them: a repair a resume carried, or one a later entry asked for
    of a finding an earlier entry's inspection routed, is put back in a later
    entry than the one its finding is accounted for in, whose record the
    resume moved. What is said still goes to the run's own events.log, naming that
    earlier entry. Omitted, the accounting is the run root's.

    The amendment is said as an accounting event, on the terms a later
    verdict's amendment is, because it moves findings between the counts the
    completion line reads: it names each finding it moved with its ground,
    then says the counts the record then holds, counted off `left_split` like
    every other. It says nothing where nothing moved — an undone repair whose
    finding the record no longer holds as acted on — and a finding it moves
    is left by the coordinator's ground and carries no mark, so it is never
    counted on either ground of a decision that could not be read: a routed
    finding it moves is counted among the findings the verdict left, and one
    of the checking stage's own among the checking stage's own left.

    Total, on the terms `record_started_fixes` is: a failure is printed and
    noted, and the run goes on. A record holding a damaged entry is amended
    as the reading answers it and, where that write goes over it, said on
    `record_started_fixes`' terms, before the amendment's event, so the
    damage the file held is said where it is lost and the counts after it.
    """
    try:
        _record_undone_repairs(
            run_dir, artifact=artifact, attempt=attempt, undone=undone,
            findings=findings, entry=entry, current_entry=current_entry,
            directory=directory)
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"the accounting of an undone repair could not be amended: "
                            f"{error}", file=sys.stderr)
        try:
            _note(run_dir,
                  f"the accounting for attempt {attempt} could not be amended "
                  f"with the repairs the coordinator undid: {error}")
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


def _record_undone_repairs(run_dir: Path, *, artifact: str, attempt: int,
                           undone, findings=(), entry: int | None = None,
                           current_entry: int | None = None,
                           directory: Path | None = None) -> None:
    """The body of the above, so the guard has one thing to guard.

    It says what it amended only once the record is written, as the
    accounting after a verdict does: the written-over note first, where the
    record it wrote over held entries its reading left out, then the
    amendment's event, where a finding moved. Neither saying can raise, so a
    failure the guard reports is always one of reading or writing the record.
    """
    grounds = {key: ground for key, ground in dict(undone or {}).items()
               if isinstance(key, str) and key}
    if not grounds:
        return
    directory = (Path(directory) if directory is not None else
                 _accounting_directory(run_dir, entry, current_entry))
    reading = read_decisions(directory, artifact, attempt)
    if reading.absent:
        return
    if reading.unreadable:
        raise ValueError(
            f"the decisions record {reading.path.name} cannot be read: "
            f"{reading.problem}")
    record = reading.record
    acted = [one for one in record.get("acted_on_slugs") or ()
             if isinstance(one, str)]
    remainder = [one for one in record.get("remainder_slugs") or ()
                 if isinstance(one, str)]
    declined = [one for one in record.get("declined") or ()
                if isinstance(one, dict)]
    own_acted = [one for one in record.get(OWN_ACTED_ON) or ()
                 if isinstance(one, dict)]
    own_left = [one for one in record.get("own_left") or ()
                if isinstance(one, dict)]
    not_started = [one for one in record.get(NOT_STARTED) or ()
                   if isinstance(one, dict)]
    carried = [one for one in findings or () if isinstance(one, dict)]
    not_started_by_slug = _entries_by_slug(not_started)
    changed = False
    moves: list = []
    for key, ground in grounds.items():
        # The repair put back is owed in each file of its fix, beside every
        # part owed before, until the stage making a repair of that file
        # starts one: a later verdict asking for another part alone leaves
        # the finding filed, its brief naming the repair.
        owed = sorted_parts([
            *(_not_started_owed(not_started_by_slug.get(key)) or ()),
            *(fix_part(entry_path(one), PART_REPAIR) for one in carried
              if entry_names_key(one, key) and entry_path(one))])
        left = _left_entry(key, reason=str(ground or ""), owed=owed)
        # The words the event moves the finding with: the coordinator's
        # ground, as the entry records it.
        said = (str(ground or "") or "the coordinator refused the decision "
                "behind its repair and records no ground")
        if key in acted:
            acted.remove(key)
            if key not in remainder:
                remainder.append(key)
            declined = [one for one in declined if one.get("slug") != key]
            declined.append(left)
            moves.append(_Move(key, True, "undone", None, said=said))
            changed = True
            continue
        own = next((one for one in own_acted if one.get("slug") == key), None)
        if own is None:
            continue
        own_acted.remove(own)
        words = own.get("finding")
        if not isinstance(words, dict):
            raising = [one for one in carried if entry_names_key(one, key)]
            words = raised_together(raising) if raising else None
        if isinstance(words, dict):
            own_left = [one for one in own_left if one.get("slug") != key]
            own_left.append({**left, "finding": words})
            moves.append(_Move(key, True, "undone", None, own=True, said=said))
        changed = True
    if not changed:
        return
    not_started = [one for one in not_started
                   if one.get("slug") not in grounds]
    written_over = _write_again(
        directory, artifact, attempt, reading, acted_on_slugs=acted,
        remainder_slugs=remainder, declined=declined, own_left=own_left,
        **{NOT_STARTED: not_started, OWN_ACTED_ON: own_acted})
    if written_over is not None:
        _say_written_over(
            run_dir, f"the accounting for attempt {attempt}, amended with "
                     f"the repairs the coordinator undid", written_over)
    if moves:
        _say_amendment(
            run_dir, _accounting_label(
                str(record.get("story_id") or "the story"), entry,
                current_entry),
            attempt, moves, None, routed=record.get("routed_slugs") or (),
            acted=acted, remainder=[{"slug": one} for one in remainder],
            declined=declined, own_acted=own_acted, own_left=own_left)


def _entries_by_slug(entries) -> dict:
    """An accounting's left entries keyed by the slug they record, first
    winning. The reading has already left out any entry whose slug is not a
    string; the check stays so a list handed in from elsewhere is read
    defensively as every reader of a record here is.
    """
    keyed: dict = {}
    for entry in entries or ():
        if isinstance(entry, dict) and isinstance(entry.get("slug"), str):
            keyed.setdefault(entry["slug"], entry)
    return keyed


def _refusal_reasons(verdict, slugs) -> dict:
    """The reason the verdict's `declined_findings` gives for each of
    `slugs`, taking the *last* entry naming a slug.

    `declined_reasons` takes the first, which is right for the verifier's own
    decline. A refusal is appended by the coordinator after whatever the
    verifier wrote (`verdict_after_refusals` extends the array), so for a
    slug the coordinator refused a file of, the last entry is the refusal —
    which is what the accounting records as the refused finding's reason.
    """
    wanted = frozenset(one for one in slugs if isinstance(one, str))
    reasons: dict = {}
    if not isinstance(verdict, dict):
        return reasons
    for entry in verdict.get("declined_findings") or ():
        if not isinstance(entry, dict):
            continue
        slug, reason = entry.get("slug"), entry.get("reason")
        if slug in wanted and isinstance(reason, str) and reason.strip():
            reasons[slug] = reason
    return reasons


@dataclass(frozen=True)
class _Facts:
    """What one verdict says, and what the coordinator decided about it,
    keyed by the finding each fact is about — a routed slug or a key of the
    checking stage's own.

    `refused` is every key a refusal left: an extension across a bound or a
    decision naming no source. `refused_files` is, for each key, the files a
    bound refused of its fix, which stay owed. `abandoned` maps a key to the
    spent allowance that refused its pass, `rejected` to the ground its
    decision was rejected on, `decided` names the keys the verdict names in
    an accepted repairable finding carrying a decision, and `postponed` the
    keys whose repair a correction pass postponed and the returning
    verification declined or left unanswered. `entries` is every entry the
    verdict wrote that the coordinator accepted, and whether one of them names
    a finding is `entry_names_key`'s answer — the same reading for a routed
    slug and a key of the checking stage's own.
    """

    verdict: dict
    entries: tuple
    refused: frozenset
    refused_files: dict
    abandoned: dict
    rejected: dict
    decided: frozenset
    postponed: frozenset
    reasons: dict
    refusal_reasons: dict
    not_worth: dict
    #: The drop as wrong on the evidence and the restatement, by key, and the
    #: optional fields each key's declined entry carried and could not be
    #: read, all through `declined_field`. Defaulted so a construction made
    #: before they existed means what it meant.
    wrong: dict = None
    restated: dict = None
    unreadable: dict = None
    #: The finding each declined entry raises itself, by its slug, through
    #: `raised_only_to_be_left`. Defaulted on the same terms.
    raised: dict = None
    #: The verifier's `already_fixed` and `same_as` answers the run can use,
    #: by key, through `verifier_answers`; an answer it cannot use is among
    #: `unreadable` instead. Defaulted on the same terms.
    already_fixed: dict = None
    same_as: dict = None

    @classmethod
    def of(cls, verdict, *, refused_slugs=(), abandoned=None, rejected=None,
           refused_files=None, decided=(), postponed=(),
           unusable=None) -> "_Facts":
        """The facts of one verdict. `unusable` maps a key to the answer
        fields of its declined entry the accounting found it cannot use, which
        are then read as fields that could not be read.
        """
        verdict = verdict if isinstance(verdict, dict) else {}
        files = {
            key: tuple(one for one in (paths or ()) if isinstance(one, str))
            for key, paths in (refused_files or {}).items()
            if isinstance(key, str) and key
        }
        refused = frozenset(
            one for one in refused_slugs if isinstance(one, str) and one
        ) | frozenset(files)
        fixed, same, answer_unread = verifier_answers(verdict)
        unusable = {key: tuple(fields) for key, fields in (unusable or {}).items()}
        unreadable = {key: tuple(fields)
                      for key, fields in unreadable_fields(verdict).items()}
        for source in (answer_unread, unusable):
            for key, fields in source.items():
                unreadable[key] = tuple(dict.fromkeys(
                    (*unreadable.get(key, ()), *fields)))
        return cls(
            verdict=verdict,
            entries=tuple(verdict_entries_with_kind(verdict)),
            refused=refused,
            refused_files=files,
            abandoned=dict(abandoned or {}),
            rejected=dict(rejected or {}),
            decided=frozenset(one for one in decided if isinstance(one, str)),
            postponed=frozenset(one for one in postponed if isinstance(one, str)),
            reasons=declined_reasons(verdict),
            refusal_reasons=_refusal_reasons(verdict, refused),
            not_worth=not_worth_filing_texts(verdict),
            wrong=declined_field(verdict, WRONG_FIELD)[0],
            restated=declined_field(verdict, RESTATEMENT_FIELD)[0],
            unreadable=unreadable,
            raised=raised_only_to_be_left(verdict),
            already_fixed={key: words for key, words in fixed.items()
                           if ALREADY_FIXED_FIELD not in unusable.get(key, ())},
            same_as={key: other for key, other in same.items()
                     if SAME_AS_FIELD not in unusable.get(key, ())},
        )

    def declines(self) -> frozenset:
        """Every key a declined entry of this verdict names with something the
        rule reads: a reason, either drop, a restatement, a field present
        and unreadable, a finding the entry raises itself, or one of the
        verifier's two answers that settle a finding.

        A finding raised in full is what keeps a blank reason from deciding
        anything. An entry giving a finding in full says it is left, so it
        leaves its key whatever its reason says, and its other fields say the
        rest; read as naming nothing, it would leave a finding no entry raised
        for a fix counted among the repaired ones.
        """
        return frozenset(set(self.reasons) | set(self.not_worth)
                         | set(self.wrong or {}) | set(self.restated or {})
                         | set(self.unreadable or {}) | set(self.raised or {})
                         | set(self.already_fixed or {})
                         | set(self.same_as or {}))

    def words(self, key: str, *, drops: bool = True) -> dict:
        """What this verdict's decline of `key` says beyond its reason, as
        `_left_entry` takes it: either drop and either answer where `drops`,
        the restatement, and the fields that could not be read. A cause the
        coordinator decided — a refusal, a spent allowance, a rejected
        decision — is filed whatever the verdict said, so it takes the
        restatement and neither a drop nor an answer.
        """
        return {
            "not_worth_filing": self.not_worth.get(key, "") if drops else "",
            "wrong_on_the_evidence": (
                (self.wrong or {}).get(key, "") if drops else ""),
            "restatement": (self.restated or {}).get(key),
            "unreadable": (self.unreadable or {}).get(key, ()),
            "already_fixed": (
                (self.already_fixed or {}).get(key, "") if drops else ""),
            "same_as": (self.same_as or {}).get(key, "") if drops else "",
        }

    def asked_parts(self, key: str) -> list:
        """The parts of `key`'s fix this verdict asks for: for each accepted
        entry naming it, its file and the kind of fix its list asks for.
        """
        return sorted_parts(parts_made_by(self.entries, key))

    def leaving(self) -> frozenset:
        """Every key a cause on this verdict leaves: the coordinator's causes
        whatever else the verdict says, and a decline by name wherever no
        accepted entry of the same verdict names the finding.
        """
        return (self.refused | frozenset(self.abandoned)
                | frozenset(key for key in self.rejected
                            if key not in self.decided)
                | self.postponed
                | frozenset(key for key in self.declines()
                            if not self.names(key)))

    def names(self, key: str) -> bool:
        """Whether an entry this verdict wrote, and the coordinator accepted,
        names `key`.
        """
        return any(entry_names_key(entry, key) for entry in self.entries)

    def raised_in_entries(self, routed_slugs=()) -> frozenset:
        """The keys of the checking stage's own findings this verdict raises
        in a correctable or repairable entry, one the coordinator refused
        among them. A key only a blocking issue names, or only a pass the run
        is returning from carried, is not one.
        """
        return self.refused | frozenset(
            own_finding_key(entry, routed_slugs)
            for name in ("correctable_findings", "repairable_findings")
            for entry in self.verdict.get(name) or ())

    def accepted_paths(self, key: str) -> frozenset:
        """The files of the accepted entries naming `key` — the parts of its
        fix this verdict makes.
        """
        paths: set = set()
        for name in ("correctable_findings", "repairable_findings"):
            for entry in self.verdict.get(name) or ():
                if (entry_names_key(entry, key)
                        and isinstance(entry.get("path"), str)):
                    paths.add(entry["path"])
        return frozenset(paths)

    def still_rejected(self, key: str, was_rejected: bool) -> bool:
        """Whether a finding's decision stands rejected after this verdict:
        rejected here or on an earlier verdict, and answered by no accepted
        repairable finding carrying a decision on this one.
        """
        return ((key in self.rejected or was_rejected)
                and key not in self.decided)


def _decide(key: str, prior, *, default: bool, facts: _Facts,
            default_mark: str = "", owed_before=()):
    """The one rule: what one verdict makes of one finding.

    `owed_before` is what is still owed of the fix of a finding that stands
    acted on, as its entry among the fixes not started records it: whatever
    leaves the finding now — a decline by name, either drop, `same_as`, a
    postponed repair left unanswered, a rejected decision, a spent allowance
    or a refusal — records every part owed before on the left entry beside
    what this verdict adds, and only `already_fixed` settles them.

    `prior` is the finding's left entry as the accounting recorded it, or None
    where the finding stands acted on or has not been seen, and where the
    caller withholds an entry this verdict has already decided against, as the
    accounting does with a finding named only to be left whose fix this
    verdict asked for and the coordinator could not make. Returns the left
    entry the finding now stands on, or None where it is acted on, together
    with the cause that decided it. `default` is true on the first verdict of
    an attempt, where a routed finding the verdict says nothing about is left;
    on a later verdict a finding it says nothing about keeps what was decided
    before. `default_mark` says the ground such a finding is left on: none, as
    a first verdict has always left one, unless the caller knows something of
    it — that the record of the attempt's earlier decisions was kept aside
    unread — when it is one of `UNREAD_DECISION_GROUNDS`, whose ground the
    entry then records as the coordinator's, as a refusal's is, with the mark
    beside it. The mark is written only where the ground is the reason the
    entry records: a finding the verdict gave a reason for is the verdict's,
    and is counted with the findings the verdict left. A finding already left
    keeps the reason it was recorded with, and its mark, when
    this verdict leaves it again for a cause the coordinator decided; what
    moves is whether it is left, the parts of its fix still owed, and whether
    its decision was rejected. A verdict that declines it by name is the
    exception: the latest decline decides, on every verdict, as the first
    verdict's decline always did, so that verdict's words replace the earlier
    ones and a finding an earlier verdict acted on is left by it; a finding
    left before because what was decided about it could not be read is then
    left by the verdict, its entry carrying no mark. Its words are
    everything `_Facts.words` reads off the decline — its reason, either drop,
    its restatement and the fields it carried that could not be read — so a
    later decline replaces an earlier drop and restatement as it replaces an
    earlier reason. A cause the coordinator decided files the finding whatever
    the verdict said, so it takes the restatement and never a drop.

    Whichever cause leaves a finding, the entry records a rejection this same
    verdict made: a refusal or a spent allowance meeting a rejected decision
    on one verdict leaves the finding with `decision_rejected` true, so a
    later restore naming it without a decision cannot bring it back. Only an
    accepted repairable finding carrying a decision answers a rejection, and a
    spent allowance answers none — the pass that would have made the
    corrected decision's change was never run.
    """
    owed = sorted_parts([*owed_parts(prior), *(owed_before or ())])

    def kept(entry: dict) -> dict:
        """`prior` as it stands, owing what is owed beside what it owed."""
        if owed == owed_parts(entry):
            return entry
        return {**entry, OWED_FIELD: owed}

    was_rejected = bool((prior or {}).get("decision_rejected"))
    if key in facts.refused:
        # A bound or a sourceless decision refused the repair of a file of the
        # fix, which is owed until the stage making a repair of that very file
        # starts one, whatever a later verdict asks for of the other parts.
        owed = sorted_parts([*owed, *(
            fix_part(one, PART_REPAIR)
            for one in facts.refused_files.get(key, ()))])
        rejected = facts.still_rejected(key, was_rejected)
        if prior is not None:
            return {**prior, OWED_FIELD: owed,
                    "decision_rejected": rejected}, "refused"
        return _left_entry(
            key,
            reason=facts.refusal_reasons.get(key) or facts.reasons.get(key, ""),
            owed=owed, decision_rejected=rejected,
            **facts.words(key, drops=False),
        ), "refused"
    if key in facts.abandoned:
        # No pass will make what this verdict asked for, so every part of it
        # is owed beside what was owed before.
        owed = sorted_parts([*owed, *facts.asked_parts(key)])
        rejected = was_rejected or key in facts.rejected
        if prior is not None:
            return {**prior, OWED_FIELD: owed,
                    "decision_rejected": rejected}, "abandoned"
        return _left_entry(
            key, reason=facts.reasons.get(key, ""),
            abandoned_because=facts.abandoned[key], owed=owed,
            decision_rejected=rejected, **facts.words(key, drops=False),
        ), "abandoned"
    if key in facts.rejected and key not in facts.decided:
        # A repair naming it without a decision is the restoring a rejection
        # asks for, so only a corrected decision brings it back.
        if prior is not None:
            return {**kept(prior), "decision_rejected": True}, "rejected"
        return _left_entry(
            key, reason=facts.rejected[key], owed=owed,
            decision_rejected=True, **facts.words(key, drops=False),
        ), "rejected"
    if key in facts.postponed:
        rejected = facts.still_rejected(key, was_rejected)
        if prior is not None:
            return {**kept(prior), "decision_rejected": rejected}, "postponed"
        return _left_entry(
            key, reason=facts.reasons.get(key, ""), owed=owed,
            decision_rejected=rejected, **facts.words(key),
        ), "postponed"
    if facts.names(key):
        # Asked for: acted on, and owed every part asked for now and every
        # part owed before until the stage making each starts it, which the
        # accounting records under the fixes not started.
        if was_rejected and key not in facts.decided:
            return prior, ""
        return None, "named"
    if key in facts.declines():
        # The latest verdict to decline a finding by name decides what became
        # of it, whatever an earlier verdict did with it: its words — its
        # reason, either drop, either answer, its restatement and what it
        # asked for that could not be read — replace what an earlier verdict
        # recorded. The parts of a fix still owed and a rejected decision
        # carry over, because a decline undoes neither, except that a finding
        # said to be already fixed owes nothing; a spent-allowance marker does
        # not, because the decline is now the latest word. Naming the finding
        # in an accepted entry, above, still beats declining it on the same
        # verdict. On the first verdict this yields exactly what the default
        # below yields.
        words = facts.words(key)
        return _left_entry(
            key, reason=facts.reasons.get(key, ""),
            owed=() if words["already_fixed"] else owed,
            decision_rejected=facts.still_rejected(key, was_rejected),
            **words,
        ), "declined"
    if prior is None and default:
        reason = facts.reasons.get(key, "")
        mark = "" if reason else default_mark
        return _left_entry(
            key, reason=reason or UNREAD_DECISION_GROUNDS.get(mark, ""),
            decision_unread=mark, owed=owed, **facts.words(key),
        ), ""
    return prior, ""


@dataclass(frozen=True)
class _Move:
    """One finding a later verdict moved: its key, whether it is now left,
    the cause that moved it, and what the accounting recorded before.

    `drop_changed` marks a finding that was left before and is left still,
    whose drop a later decline changed — dropped where it was to be filed, filed
    where it was dropped, or moved between the two drops, judged not worth
    filing where it was found wrong on the evidence or the other way round —
    or newly asked for a drop it gave no words for. It is decided by
    `_drop_moved`, so a move between the drops is noticed, and is named in the
    event beside the findings that moved, because what reaches the backlog,
    or the judgement log, or why, moved with it.

    `own` marks a finding of the checking stage's own rather than a routed
    one. Only a later decline, or a repair the coordinator undid, moves one
    into the event, and it is named in a clause of its own, so the routed
    findings' clauses read as they did.

    `ground_left` marks a routed finding that was left because what the
    verifications decided about it could not be read — its prior entry
    carries the mark — and that a later verdict has declined by name: it is
    left still, but now among the findings the verdict left, so the counts
    moved and the event names it. It is told by the mark alone.

    `said` is the finding's own words for why it moved, where the mover holds
    them rather than a verdict: the record of undone repairs passes the
    coordinator's ground here.

    `unfilable` is why nothing can be filed for a finding named only to be
    left, as `_nothing_to_file` answers it, so its clause does not say it is
    sent to the backlog. Empty for every other finding.
    """

    slug: str
    left: bool
    cause: str
    prior: object
    drop_changed: bool = False
    own: bool = False
    ground_left: bool = False
    said: str = ""
    unfilable: str = ""


#: How an amendment's event names the verification that moved a finding: one
#: that came later in the attempt whose record is amended, or one of a later
#: entry of the run, which goes on deciding the findings that record routed.
LATER_IN_THE_ATTEMPT = "a later verification of the attempt"
LATER_IN_THE_RUN = "a verification of a later entry of the run"
LATER_ATTEMPT = "a verification of a later attempt of the run"


def _declined_cause(later: str) -> str:
    """The words a decline by name is put down to, `later` having made it."""
    return f"{later} declined some of them by name"


#: The words an amendment's event names each cause by, said once so the event
#: and the record cannot disagree about what moved a finding.
_CAUSE_WORDS = {
    "rejected": "the verification rejected the decision behind some of them",
    "abandoned": "a spent pass allowance abandoned some of them",
    "refused": "the coordinator refused part of the fix for some of them",
    "postponed": ("the verification a correction pass returned to declined "
                  "or left unanswered a repair that pass postponed for some "
                  "of them"),
    "declined": _declined_cause(LATER_IN_THE_ATTEMPT),
    "undone": ("the coordinator refused the decision the repair of some of "
               "them rested on, so no repair of theirs stands"),
}

#: How an amendment's event says which ground a finding a later decline has
#: taken over was left on before, keyed by the mark it carried.
_GROUND_BEFORE = {
    RECORD_UNREADABLE: ("the attempt's record of what the verifications "
                        "decided could not be read"),
    ENTRY_DAMAGED: ("its entry in the attempt's record of what the "
                    "verifications decided was damaged"),
}


def _leaving_cause(facts: _Facts, slug: str) -> str:
    """The cause that leaves `slug` on this verdict, in `_decide`'s order."""
    if slug in facts.refused:
        return "refused"
    if slug in facts.abandoned:
        return "abandoned"
    if slug in facts.rejected and slug not in facts.decided:
        return "rejected"
    if slug in facts.postponed:
        return "postponed"
    return "declined"


def _move_clauses(moves, facts: _Facts | None,
                  later: str = LATER_IN_THE_ATTEMPT) -> list:
    """The amendment event's clauses: the routed findings moved out, with
    why, the routed findings moved back in, with what brought each back, the
    routed left findings whose drop a later decline changed, and the routed
    findings left because what was decided about them could not be read that
    a later decline has taken over, each with the ground it was left on
    before — then, in clauses of their own, the checking stage's own findings
    moved from acted on to left or whose drop a later decline changed, each
    named by its key with the words that moved it.

    `facts` is the verdict's, and None where no verdict moved anything — the
    record of undone repairs — every move of which carries its own words.
    `later` names the verification that moved them.
    """
    words = {**_CAUSE_WORDS, "declined": _declined_cause(later)}
    routed = [one for one in moves if not one.own]
    out = [one for one in routed
           if one.left and not one.drop_changed and not one.ground_left]
    back = [one for one in routed if not one.left]
    redropped = [one for one in routed if one.drop_changed]
    regrounded = [one for one in routed if one.ground_left]
    own_out = [one for one in moves if one.own and not one.drop_changed]
    own_redropped = [one for one in moves if one.own and one.drop_changed]
    clauses: list = []

    def causes(group) -> str:
        said: list = []
        for one in group:
            if words[one.cause] not in said:
                said.append(words[one.cause])
        return " and ".join(said)

    def why(one) -> str:
        if one.said:
            return f"{one.slug}: {one.said}"
        if one.cause == "rejected":
            return f"{one.slug}: {facts.rejected[one.slug]}"
        if one.cause == "abandoned":
            return f"{one.slug}: {facts.abandoned[one.slug]}"
        if one.cause == "refused":
            reason = (facts.refusal_reasons.get(one.slug)
                      or facts.reasons.get(one.slug))
            return (f"{one.slug}: {reason}" if reason else
                    f"{one.slug}: the coordinator refused part of the fix "
                    f"for it, and the verdict records no reason")
        if one.cause == "declined":
            return _declined_words(one.slug, facts, unfilable=one.unfilable)
        reason = facts.reasons.get(one.slug)
        return (f"{one.slug}: {reason}" if reason else
                f"{one.slug}: the repair postponed for it was left "
                f"unanswered, so it is declined without a reason")

    def changed(one) -> str:
        unread = _unread_drop_clause(one.slug, facts, unfilable=one.unfilable)
        wrong = (facts.wrong or {}).get(one.slug)
        if wrong:
            return (f"{one.slug}: now dropped as wrong on the evidence, so "
                    f"nothing is filed for it: {wrong}" + unread)
        now = facts.not_worth.get(one.slug)
        if now:
            return (f"{one.slug}: now judged not worth filing, so nothing "
                    f"is filed for it: {now}" + unread)
        reason = (facts.reasons.get(one.slug)
                  or "the verdict records no reason")
        if not _drop_kind(one.prior):
            # Left before and left still, filed either way: what changed is
            # the drop this decline asked for and gave no words for.
            return f"{one.slug}: {reason}" + unread
        was = ("dropped as wrong on the evidence"
               if _drop_kind(one.prior) == DROP_FIELDS[WRONG_FIELD]
               else "judged not worth filing")
        if one.unfilable:
            return (f"{one.slug}: no longer {was}, and nothing can be filed "
                    f"for it because {one.unfilable}: {reason}" + unread)
        return (f"{one.slug}: no longer {was}, so it is "
                f"sent to the backlog: {reason}" + unread)

    if out:
        clauses.append(
            f"{len(out)} moved from acted on to left for the run's completion "
            f"because {causes(out)} — "
            + "; ".join(why(one) for one in out)
        )
    if back:
        def brought(one) -> str:
            prior = one.prior if isinstance(one.prior, dict) else {}
            said = f"{one.slug}: named in an entry the coordinator accepted"
            if prior.get("decision_rejected"):
                said += ", repairing it under a corrected decision"
            # What this verdict asks for, and, apart, what stays owed of the
            # parts nobody made, which it did not ask for again.
            asked = facts.asked_parts(one.slug) if facts is not None else []
            if asked:
                said += f", asking for {parts_said(asked)}"
            still = strike_parts(owed_parts(prior), asked)
            if still:
                said += (", while the parts of its fix nobody made that it "
                         "did not ask for again stay owed: " + parts_said(still))
            return said

        clauses.append(
            f"{len(back)} moved from left to acted on because {later} named "
            f"them — "
            + "; ".join(brought(one) for one in back)
        )
    if redropped:
        clauses.append(
            f"{len(redropped)} left for the run's completion with the drop "
            f"changed because {words['declined']} — "
            + "; ".join(changed(one) for one in redropped)
        )
    if regrounded:
        clauses.append(
            f"{len(regrounded)} left for the run's completion now by the "
            f"verdict, no longer because what the verifications decided about "
            f"them could not be read, as {words['declined']} — "
            + "; ".join(
                f"{_declined_words(one.slug, facts)} (left before because "
                f"{_GROUND_BEFORE[ground_mark(one.prior)]})"
                for one in regrounded)
        )
    if own_out:
        clauses.append(
            f"{len(own_out)} of the checking stage's own moved from acted on "
            f"to left for the run's completion because {causes(own_out)} — "
            + "; ".join(why(one) for one in own_out)
        )
    if own_redropped:
        clauses.append(
            f"{len(own_redropped)} of the checking stage's own left for the "
            f"run's completion with the drop changed because "
            f"{words['declined']} — "
            + "; ".join(changed(one) for one in own_redropped)
        )
    return clauses


def _declined_words(slug: str, facts: _Facts, *, unfilable: str = "") -> str:
    """One finding a later decline left, with that decline's words."""
    unread = _unread_drop_clause(slug, facts, unfilable=unfilable)
    wrong = (facts.wrong or {}).get(slug)
    if wrong:
        return (f"{slug}: dropped as wrong on the evidence, so nothing is "
                f"filed for it: {wrong}" + unread)
    now = facts.not_worth.get(slug)
    if now:
        return (f"{slug}: judged not worth filing, so nothing is filed for "
                f"it: {now}" + unread)
    return (f"{slug}: {facts.reasons.get(slug) or 'the verdict records no reason'}"
            + unread)


def _unread_drop_clause(key: str, facts: _Facts, *, unfilable: str = "") -> str:
    """What an amendment adds of a finding where this verdict's decline of it
    carried a drop field present without words: a drop was asked for and
    could not be read. Said in the first verdict's line's words, and "" where
    no such field was carried, so a decline carrying none is named as before.
    Where the same decline also dropped the finding through the other field,
    the field without words still drops nothing, and that is what is said; and
    where nothing can be filed for it, `unfilable` saying why, it is not said
    to be filed. Parenthesised rather than parted off, so it stays in the
    clause naming the finding it is about.
    """
    if not set((facts.unreadable or {}).get(key, ())) & set(DROP_FIELDS):
        return ""
    if (facts.wrong or {}).get(key) or facts.not_worth.get(key):
        return (" (a further drop was asked for and could not be read, and "
                "drops nothing)")
    if unfilable:
        return " (a drop was asked for and could not be read, and drops nothing)"
    return " (a drop was asked for and could not be read, so it is filed)"


# --------------------------------------------------------------------------
# Filing at completion
# --------------------------------------------------------------------------
#
# The one moment anything an inspection found during the run reaches the
# queue. Every finding any inspection of the run made is sent on once, unless
# the run fixed it in full, a verdict dropped it or settled it: an earlier
# attempt's finding the final attempt's inspection did not report is still a
# problem nobody has fixed, and two readings of one defect are matched by
# their slug and by a verdict saying they are the same — never by a
# similarity threshold, a number nothing checks.


def _attempts_holding(directory: Path, artifact: str) -> list[int]:
    """Every attempt the directory holds a held artifact or an accounting
    artifact for, in ascending order.

    Read by globbing the two names with the attempt wildcarded, through the
    same functions that write them, and taking the attempt back out of each
    match against the name the function composes for a placeholder — so
    discovery cannot drift from writing, and no artifact name is spelled.

    The directory is the run root or an earlier entry's directory: a resume
    moves the attempt-keyed artifacts of the entry it ends into that entry's
    directory, each at the position it held beneath the run directory, so the
    same glob answers there. Pointing it at one is how the filing at
    completion reaches what an interrupted attempt held, and it is why the
    parameter is named for a directory rather than for the run.
    """
    found: set[int] = set()
    for compose in (held_artifact_file, accounting_artifact_file):
        placeholder = "\0"
        head, _, tail = compose(artifact, placeholder).partition(placeholder)
        pattern = re.compile(
            "^" + re.escape(head) + r"(\d+)" + re.escape(tail) + "$"
        )
        for path in Path(directory).glob(compose(artifact, "*")):
            matched = pattern.match(path.name)
            if matched:
                found.add(int(matched.group(1)))
    return sorted(found)


def entry_directories(run_dir: Path) -> list[Path]:
    """The earlier entries' directories this run holds, most recent first.

    A run is re-entered rather than restarted: everything an interrupted entry
    wrote under a name keyed by a counter the re-entry resets is moved into
    that entry's own directory, the inspection's three artifacts among them.
    So a run that was interrupted and resumed holds an earlier reading of its
    own change, and the filing at completion read only the current entry —
    which is why a finding raised before the interruption, including one a
    verifier looked at and reasonably declined, reached the backlog from
    nowhere. Its copy was sitting in the archive with nothing to go and get it.

    Where those directories are is `story_coordinator.entry_dir`'s to say and
    nowhere else's, so this asks that function rather than spelling the path:
    the name is composed for a placeholder and read back off the directories
    beside it, the idiom `_attempts_holding` above already uses for an
    artifact name. A gap in the numbering — which the entry counter cannot
    produce, since it increments by one — is therefore skipped rather than
    stopping the walk, and a directory whose name is not an entry's is not one.

    Most recent first, so the assembled list is ordered newest reading to
    oldest and the dedupe beneath it keeps the newest wording of a defect that
    survived an interruption.
    """
    return [path for _, path in _numbered_entry_directories(run_dir)]


def _numbered_entry_directories(run_dir: Path) -> list[tuple[int, Path]]:
    """What `entry_directories` answers, each with the number it was opened
    under: the number of the entry whose records it holds, plus one.
    """
    from story_coordinator import entry_dir

    placeholder = "\0"
    named = entry_dir(Path(run_dir), placeholder)
    head, _, tail = named.name.partition(placeholder)
    pattern = re.compile("^" + re.escape(head) + r"(\d+)" + re.escape(tail) + "$")
    found: list[tuple[int, Path]] = []
    if named.parent.is_dir():
        for path in named.parent.iterdir():
            matched = pattern.match(path.name)
            if matched and path.is_dir():
                found.append((int(matched.group(1)), path))
    return sorted(found, key=lambda one: -one[0])


def _numbered_directories(compose, parent_of: Path) -> list[tuple[int, Path]]:
    """The directories `compose(parent_of, number)` names that exist, each
    with its number, in ascending order: the name is composed for a
    placeholder and read back off the directories beside it, so what is found
    cannot drift from what the function that names it writes.
    """
    placeholder = "\0"
    named = compose(Path(parent_of), placeholder)
    head, _, tail = named.name.partition(placeholder)
    pattern = re.compile("^" + re.escape(head) + r"(\d+)" + re.escape(tail) + "$")
    found: list[tuple[int, Path]] = []
    if named.parent.is_dir():
        for path in named.parent.iterdir():
            matched = pattern.match(path.name)
            if matched and path.is_dir():
                found.append((int(matched.group(1)), path))
    return sorted(found, key=lambda one: one[0])


def _held_attempts(directory: Path, artifact: str) -> list[int]:
    """Every attempt the directory holds a held record for, in ascending
    order: in a set-aside directory, the inspections a pause set aside, since
    only an inspection that was made writes a held record, and a decisions
    record kept aside unread is kept in a directory of its own holding none.
    """
    placeholder = "\0"
    head, _, tail = held_artifact_file(artifact, placeholder).partition(placeholder)
    pattern = re.compile("^" + re.escape(head) + r"(\d+)" + re.escape(tail) + "$")
    found = {int(matched.group(1))
             for path in Path(directory).glob(held_artifact_file(artifact, "*"))
             for matched in [pattern.match(path.name)] if matched}
    return sorted(found)


@dataclass(frozen=True)
class Inspection:
    """One inspection a run made, as its records say: the directory holding
    them, the attempt they are keyed by, and where in the run it stands.

    `place` orders a run's inspections oldest lowest: by the entry of the run,
    then the attempt, then a pause's set-aside reading before the reading made
    in its place, the set-aside ones in the order they were set aside.
    `entry` is the number of the entry directory holding it — the re-entry
    that closed its entry — or None for the entry now running, and `set_aside`
    says a pause set it aside.
    """

    directory: Path
    attempt: int
    place: tuple
    set_aside: bool = False
    entry: int | None = None

    def said(self) -> str:
        """Where the inspection is, in words."""
        where = f"attempt {self.attempt}"
        if self.entry is not None:
            where += f" of entry {self.entry - 1} of the run"
        if self.set_aside:
            where += ", set aside by a pause"
        return where


def run_inspections(run_dir: Path, artifact: str) -> list:
    """Every inspection the run made, newest first: each attempt of each
    entry, and each inspection a pause set aside, wherever a resume has
    since moved it.

    The entries are the run root and the directories `entry_directories`
    names; an inspection is an attempt such a directory holds a held record
    or a decisions record for, and an inspection a pause set aside is one a
    set-aside directory of that entry holds a held record for. Where those
    directories are is `story_coordinator.entry_dir`'s and
    `story_coordinator.set_aside_dir`'s to say, and neither path is spelled
    here.
    """
    from story_coordinator import set_aside_dir

    entries = sorted(_numbered_entry_directories(run_dir), key=lambda one: one[0])
    found: list = []
    for rank, (number, directory) in enumerate(
            [*entries, (None, Path(run_dir))]):
        for aside_number, aside in _numbered_directories(set_aside_dir, directory):
            for attempt in _held_attempts(aside, artifact):
                found.append(Inspection(aside, attempt,
                                        (rank, attempt, 0, aside_number),
                                        set_aside=True, entry=number))
        for attempt in _attempts_holding(directory, artifact):
            found.append(Inspection(directory, attempt, (rank, attempt, 1, 0),
                                    entry=number))
    return sorted(found, key=lambda one: one.place, reverse=True)


def current_inspection(run_dir: Path, attempt: int) -> Inspection:
    """The inspection of `attempt` of the entry now running, as
    `run_inspections` would name it, whether or not its records exist yet.
    """
    entries = _numbered_entry_directories(run_dir)
    return Inspection(Path(run_dir), attempt, (len(entries), attempt, 1, 0))


# --------------------------------------------------------------------------
# The one reading of where every finding of a run stands
# --------------------------------------------------------------------------
#
# A run follows each finding from the moment an inspection finds it, or a
# verdict raises it, until the run ends, and reads where each one stands in
# this one place. Every reader that asks — the filing at completion, the
# completion report, the judgement log, the accounting after a verdict, and
# what the verifier is handed — takes it from here, so none of them walks the
# run's attempts by a rule of its own.

#: Which kind of finding one is: routed to the story by an inspection, held by
#: an inspection for being about another file, or raised by the checking stage
#: itself.
ROUTED = "routed"
HELD = "held"
OWN = "own"

#: Where a finding stands. Found: an inspection found it and no verdict has
#: said anything of it since. Asked: a verdict asked for its fix and a part of
#: it is still owed. Repaired: every part asked for was started. Left: a
#: verdict, or a cause the coordinator decided, left it to be filed. Dropped:
#: a verdict dropped it. Already fixed, and the same as another: the
#: verifier's two answers.
FOUND = "found"
ASKED = "asked"
REPAIRED = "repaired"
LEFT = "left"
DROPPED = "dropped"
ALREADY_FIXED = ALREADY_FIXED_FIELD
SAME_AS = SAME_AS_FIELD

#: What a later inspection finding a finding again does not carry on from:
#: the new inspection read the tree and found it there, so it stands anew.
SETTLED = (REPAIRED, ALREADY_FIXED)

#: What the run would send on if it completed now.
SENT_ON = (FOUND, ASKED, LEFT)

#: The field of a decisions record naming the findings about another file a
#: verdict said something of, which it then follows as it follows the
#: findings routed to the story: in the same lists, with this one saying
#: which of them were held.
HELD_SLUGS = "held_slugs"


@dataclass(frozen=True)
class Stand:
    """Where one finding of the run stands, as the newest records say.

    `finding` is the finding's words: those of the newest inspection that
    found it and whose record still holds them, or the checking stage's own.
    `entry` is the left entry the latest word recorded, None where the
    finding is found, asked for or repaired. `owed` is what is still owed of
    its fix, each part as `fix_part` builds it, and None where an entry
    written before parts existed owes the fix whole. `home` is the inspection
    whose decisions record follows the finding — the newest to find it, or for
    one of the checking stage's own the one whose record holds its latest
    word — and `record` the one whose decisions record holds the latest word
    on it, None where no verdict has said anything since it was last found
    anew. `before` is what stood when the newest inspection found it again,
    None where nothing had. `settled_at` is where in the run the verdict
    stood that last asked for its fix or said it is already fixed, as the
    entry of the run counted from 0 and the attempt, where `record` says so
    under `SETTLED_AT_FIELD`, and None where that verdict was `record`'s own
    attempt's.
    """

    slug: str
    kind: str
    state: str
    finding: dict | None = None
    entry: dict | None = None
    owed: tuple | None = ()
    home: Inspection | None = None
    record: Inspection | None = None
    before: "Stand | None" = None
    settled_at: tuple | None = None

    def settled_before(self, made: Inspection) -> bool:
        """Whether the verdict that last asked for this finding's fix, or
        said it is already fixed, belonged to an attempt before the one
        `made` inspected for: read from `settled_at` where the record holds
        it, and otherwise from where the record holding that word stands, as
        a record written before the field existed is read.
        """
        if self.record is None:
            return False
        if self.settled_at is not None:
            return tuple(self.settled_at) < (made.place[0], made.attempt)
        return self.record.place < made.place

    @property
    def decided(self) -> bool:
        """Whether a verdict has said something of it since it was found."""
        return self.record is not None


def _left_state(entry) -> str:
    """Where a left entry says its finding stands: dropped, already fixed,
    the same as another, or left to be filed.
    """
    if not isinstance(entry, dict):
        return LEFT
    if entry.get("dropped") or entry.get("dropped_as_wrong"):
        return DROPPED
    if isinstance(entry.get(ALREADY_FIXED_FIELD), str) and entry[ALREADY_FIXED_FIELD]:
        return ALREADY_FIXED
    if isinstance(entry.get(SAME_AS_FIELD), str) and entry[SAME_AS_FIELD]:
        return SAME_AS
    return LEFT


def _not_started_owed(recorded) -> tuple | None:
    """What an entry of fixes not started says is owed: its parts, or None
    for one written before parts existed, which owes the fix whole.
    """
    owed = recorded.get(OWED_FIELD) if isinstance(recorded, dict) else None
    return tuple(sorted_parts(owed)) if isinstance(owed, list) else None


def _found(stands: dict, made: Inspection, slug: str, kind: str,
           words) -> None:
    """Record that an inspection found `slug`: a finding found anew, or one
    found again, which goes on from what was decided before unless that was a
    repair, when it stands anew.
    """
    prior = stands.get(slug)
    carried = prior if prior is not None and prior.state not in SETTLED else None
    stands[slug] = Stand(
        slug=slug, kind=kind,
        state=carried.state if carried else FOUND,
        finding=words if isinstance(words, dict) else (
            prior.finding if prior is not None else None),
        entry=carried.entry if carried else None,
        owed=carried.owed if carried else (),
        home=made,
        record=carried.record if carried else None,
        before=prior,
        settled_at=carried.settled_at if carried else None,
    )


def _decided(stands: dict, made: Inspection, slug: str, *, state: str,
             kind: str = ROUTED, entry=None, owed=(), words=None,
             settled_at=None) -> None:
    """Record the latest word a decisions record says of `slug`.

    `settled_at` is where the verdict that asked for its fix or said it is
    already fixed stood, where the record says so, and None otherwise.
    `words` are the checking stage's own words for a finding it raised. They
    never replace an inspection's: an entry of its own under a slug an
    inspection of the run routed or held is the latest word on that
    inspection's finding, which keeps the inspection's words and kind, so no
    verifier entry's words are ever sent on as a brief of an inspection's
    finding.
    """
    prior = stands.get(slug)
    inspections = prior is not None and prior.kind != OWN
    stands[slug] = Stand(
        slug=slug,
        kind=prior.kind if prior is not None else kind,
        state=state,
        finding=(prior.finding if inspections else
                 words if isinstance(words, dict) else
                 prior.finding if prior is not None else None),
        entry=entry,
        owed=owed,
        home=(prior.home if prior is not None and prior.kind != OWN
              and prior.home is not None else made),
        record=made,
        before=prior.before if prior is not None else None,
        settled_at=settled_at,
    )


def _apply_decisions(stands: dict, made: Inspection, reading) -> None:
    """Fold one decisions record into where the findings stand: what it says
    of each finding it names is the latest word on it, its routed and held
    findings first and the checking stage's own after them, so that a record
    written before this reading existed, holding a copy of a routed finding
    the checking stage raised itself under the same slug, is decided by what
    it said of the routed one.
    """
    fields = reading.fields
    not_started = _entries_by_slug(fields.get(NOT_STARTED))
    placed_by = (SETTLED_ENTRY_FIELD, SETTLED_ATTEMPT_FIELD)
    settled_at = {
        slug: tuple(one[name] for name in placed_by)
        for slug, one in _entries_by_slug(fields.get(SETTLED_AT_FIELD)).items()
        if all(isinstance(one.get(name), int)
               and not isinstance(one.get(name), bool) for name in placed_by)}
    named: set = set()
    for slug in fields.get("acted_on_slugs") or ():
        if not (isinstance(slug, str) and slug):
            continue
        named.add(slug)
        if slug in not_started:
            _decided(stands, made, slug, state=ASKED,
                     owed=_not_started_owed(not_started[slug]),
                     settled_at=settled_at.get(slug))
        else:
            _decided(stands, made, slug, state=REPAIRED,
                     settled_at=settled_at.get(slug))
    for entry in fields.get("declined") or ():
        slug = entry.get("slug") if isinstance(entry, dict) else None
        if not (isinstance(slug, str) and slug) or slug in named:
            continue
        named.add(slug)
        _decided(stands, made, slug, state=_left_state(entry), entry=entry,
                 owed=tuple(owed_parts(entry)),
                 settled_at=settled_at.get(slug))
    for entry in fields.get("own_left") or ():
        slug = entry.get("slug") if isinstance(entry, dict) else None
        if not (isinstance(slug, str) and slug) or slug in named:
            continue
        named.add(slug)
        _decided(stands, made, slug, state=_left_state(entry), kind=OWN,
                 entry=entry, owed=tuple(owed_parts(entry)),
                 words=entry.get("finding"))
    for entry in fields.get(OWN_ACTED_ON) or ():
        slug = entry.get("slug") if isinstance(entry, dict) else None
        if not (isinstance(slug, str) and slug) or slug in named:
            continue
        named.add(slug)
        recorded = not_started.get(slug)
        words = entry.get("finding")
        if not isinstance(words, dict) and isinstance(recorded, dict):
            words = recorded.get("finding")
        if recorded is not None:
            _decided(stands, made, slug, state=ASKED, kind=OWN,
                     owed=_not_started_owed(recorded), words=words)
        else:
            _decided(stands, made, slug, state=REPAIRED, kind=OWN, words=words)


def where_findings_stand(run_dir: Path, artifact: str, *,
                         shape: BriefShape | None = None,
                         inspections=None, before=None,
                         pass_owed: bool = True) -> dict:
    """Where every finding of the run stands, keyed by slug, in the order the
    run first met each.

    Every inspection the run made is read, oldest first — each attempt of
    each entry and each inspection a pause set aside, `run_inspections`
    answering them — and for each, what it found and then what its decisions
    record says. A finding an inspection found again goes on from what was
    decided before, with its drop, its reason and what is still owed of its
    fix, until a verdict says something of it; one found again after it was
    repaired, or said to be already fixed, stands anew, because the new
    inspection read the tree and found it there. Its words are the newest
    inspection's that still holds them. A decisions record's word on a
    finding is the latest, since every verdict records what it decides of a
    finding with the inspection that last found it, or, for one of the
    checking stage's own, in its own attempt's record.

    A routed finding whose inspection's decisions record cannot be read is
    left on `UNREADABLE_DECISIONS_GROUND` unless it was dropped before, so
    nothing that record decided counts as repaired, dropped or abandoned.
    What a finding said to be the same as another still owes is owed of that
    other, through `_pass_owed`, which is then not counted as repaired — the
    accounting hands it over to that other finding's own record once a
    verdict has decided it, `_hand_owed_over` below, and `pass_owed` false
    reads the records without passing it, as that hand-over needs.

    `before` leaves out the inspections from that place on, so a caller can
    ask what stood before an inspection was made. Raises nothing for a record
    that is missing or cannot be read; each reads as holding nothing.
    """
    if inspections is None:
        inspections = run_inspections(run_dir, artifact)
    stands: dict = {}
    for made in reversed(list(inspections)):
        if before is not None and made.place >= before:
            continue
        findings = read_findings(made.directory, artifact, made.attempt,
                                 shape=shape)
        record = findings.record
        routed_words = {
            _slug_of(one): one for one in (
                _findings_in(record) if record is not None and record.get("ran")
                else []) if _slug_of(one)}
        held_words = {_slug_of(one): one for one in held_findings(
            made.directory, artifact, made.attempt, shape=shape)
            if _slug_of(one)}
        decisions = read_decisions(made.directory, artifact, made.attempt)
        fields = decisions.fields
        held_named = [one for one in fields.get(HELD_SLUGS) or ()
                      if isinstance(one, str) and one]
        routed_named = [one for one in fields.get("routed_slugs") or ()
                        if isinstance(one, str) and one
                        and one not in held_named]
        routed = list(dict.fromkeys([*routed_words, *routed_named]))
        for slug in routed:
            _found(stands, made, slug, ROUTED, routed_words.get(slug))
        for slug in dict.fromkeys([*held_words, *held_named]):
            if slug not in routed_words:
                _found(stands, made, slug, HELD, held_words.get(slug))
        if decisions.unreadable:
            for slug in routed:
                prior = stands[slug]
                if prior.state != DROPPED:
                    _decided(stands, made, slug, state=LEFT,
                             entry=_left_on_ground(slug, RECORD_UNREADABLE),
                             owed=prior.owed)
            continue
        _apply_decisions(stands, made, decisions)
    # What a finding said to be the same as another still owes is owed of
    # that other, for every reader alike.
    if pass_owed:
        _pass_owed(stands)
    return stands


def follows(stand, made: Inspection) -> bool:
    """Whether `made`'s decisions record is the one that follows a finding:
    the record of the inspection that last found it.
    """
    return (stand is not None and stand.kind != OWN and stand.home is not None
            and (stand.home.directory, stand.home.attempt)
            == (made.directory, made.attempt))


def _deduped(findings) -> list:
    """The findings with a later duplicate of an earlier one left out.

    By the key the queue would file each under, through
    `inspection.finding_key`, so what counts as the same defect here is
    exactly what the queue counts as the same defect — a second notion of
    sameness would file a duplicate the queue could not collapse, and nothing
    local could notice, because a landed entry drops the payload a comparison
    would have needed.

    First occurrence wins, and the list is assembled current entry first, so a
    defect an interrupted entry raised and this one raised again is filed once
    and under this entry's wording: the current reading is of the tree that
    shipped. A finding whose key cannot be derived — a malformed one — is kept
    rather than dropped, because refusing it here would be a second place that
    decides what a malformed finding costs; `file_findings` names it and drops
    it under its own reason, which is where that decision belongs.
    """
    seen: set[str] = set()
    kept: list = []
    for one in findings:
        try:
            key = inspection.finding_key(one)
        except Exception:  # noqa: BLE001 - a malformed finding is filing's to name
            kept.append(one)
            continue
        if key in seen:
            continue
        seen.add(key)
        kept.append(one)
    return kept


def _findings_in(record) -> list:
    """The findings a record read through `read_inspection_record` holds:
    the ones the reading kept, every one of which is a record that passed its
    judgement, and none for a record that is missing or cannot be read, which
    that reading answers None for. A finding the reading left out is not
    among them; the reading names it in its `left_out`.
    """
    if record is None:
        return []
    found = record.get("findings")
    return [one for one in found if isinstance(one, dict)] if isinstance(
        found, list) else []


def held_findings(directory: Path, artifact: str, attempt: int, *,
                  shape: BriefShape | None = None) -> list:
    """The findings one attempt's inspection held for the run's completion.

    As the Inspector wrote them, and none where the attempt held nothing.
    Read through `read_held` with `shape`, the brief schema filled from the
    target's list of kinds, so a held record that is missing reads as holding
    nothing — the inspection writes one whenever it runs — one that cannot be
    read answers none too, and a held finding the reading left out is not
    among them while the findings beside it are; the assembly at completion
    reads the same record through `read_held` to say what was lost. The
    directory is the run root or an earlier entry's, for the reason
    `_attempts_holding` states.
    """
    return _findings_in(read_held(directory, artifact, attempt,
                                  shape=shape).record)


def held_area_suggestions(directory: Path, artifact: str,
                          attempt: int, *,
                          shape: BriefShape | None = None) -> tuple:
    """The Inspector's area suggestions the held artifact carried, read
    through `read_held`: none where the record is missing or cannot be read,
    and not one the reading left out for failing the Inspector's own judge of
    one suggestion.

    The directory is the run root or an earlier entry's, as above.
    """
    record = read_held(directory, artifact, attempt, shape=shape).record
    if record is None:
        return ()
    found = []
    for one in record.get("area_suggestions") or ():
        if not isinstance(one, dict):
            continue
        slug, concerns = one.get("slug"), one.get("concerns")
        if isinstance(slug, str) and isinstance(concerns, str):
            found.append(inspection.AreaSuggestion(slug, concerns))
    return tuple(found)


def held_refused_area_suggestions(directory: Path, artifact: str,
                                  attempt: int, *,
                                  shape: BriefShape | None = None) -> tuple:
    """The area suggestions the pre-stage inspection refused, as the drops
    that inspection recorded them under.

    Read back as `Drop(UNUSABLE_SUGGESTION, detail)` so the completion
    filing's area gate reads them on the terms the inspection's own gate read
    them: refused is still written, and written is still evidence of a
    vocabulary. Tolerant of the key's absence — a held artifact written before
    the key existed carries none — and of an entry that is not a string,
    which the reading leaves out and this contributes nothing for. These are
    for the gate alone; the filing's own drop count never counts them,
    because the inspection's line already did. Read through `read_held`, so a
    record in which the key holds anything but a list is one that cannot be
    read and answers none. The directory is the run root or an earlier
    entry's, as above.
    """
    record = read_held(directory, artifact, attempt, shape=shape).record
    if record is None:
        return ()
    entries = record.get("refused_area_suggestions")
    if not isinstance(entries, list):
        return ()
    return tuple(
        inspection.Drop(inspection.UNUSABLE_SUGGESTION, one)
        for one in entries if isinstance(one, str)
    )


def remainder_findings(directory: Path, artifact: str, attempt: int, *,
                       shape: BriefShape | None = None) -> list:
    """The routed findings one attempt's verdict left unanswered.

    Read back off the attempt's findings record by the slugs its accounting
    recorded as the remainder, so what is returned is the finding as the
    Inspector wrote it and what decides which are filed is the record the
    verdict was accounted in. What is filed is that finding as `as_judged`
    makes it — in the latest declining verdict's restated words where it gave
    any, and closing with what the verification made of it — which `_assemble`
    applies, keeping these words for the judgement log. A routed finding whose fix a verdict asked for
    and the run never started is among them, since it was not repaired. An
    accounting that records no remainder and no fix not started — or no
    accounting at all — leaves nothing. An accounting that is present and
    cannot be read decided nothing anyone can know, so every routed finding of
    the attempt is returned: what that costs is an extra brief to close. Both
    records are read through their one reading, the findings record with
    `shape`, so a findings record that is missing or cannot be read returns
    none of the findings the accounting names, and one that reads returns
    none the reading left out of it — their text is not at hand — and the
    assembly at completion, which reads the same records, names each of them
    as a finding the filing could not file. The directory is the run root or
    an earlier entry's, as above.
    """
    reading = read_decisions(directory, artifact, attempt)
    if reading.unreadable:
        return _findings_in(read_findings(directory, artifact, attempt,
                                          shape=shape).record)
    accounting = reading.record
    if accounting is None:
        return []
    wanted = frozenset(_left_by_the_record(accounting))
    if not wanted:
        return []
    routed = _findings_in(read_findings(directory, artifact, attempt,
                                        shape=shape).record)
    return [one for one in routed if _slug_of(one) in wanted]


def _left_by_the_record(accounting: dict) -> list:
    """The routed slugs a readable decisions record names as left to be filed
    — the remainder, then the fixes a verdict asked for and the run never
    started — in that order and each once, as the record holds them. Read
    whether or not the attempt's findings record can be read, so what the
    record names left is known even where their text is not.
    """
    named: list = []
    held = set(accounting.get(HELD_SLUGS) or ())
    for one in accounting.get("remainder_slugs") or ():
        if isinstance(one, str) and one not in named and one not in held:
            named.append(one)
    for key, recorded in _entries_by_slug(accounting.get(NOT_STARTED)).items():
        if not recorded.get("own") and key not in named and key not in held:
            named.append(key)
    return named


# The same guarantee a fourth time, for the caller that runs after the
# completion commit and before the sweep. It returns nothing, raises on no
# path, and declares no parameter by which a caller could be told to stop: a
# failure inside it — an unreadable artifact, a queue that cannot be reached —
# is printed and recorded and changes neither the run's status nor its exit
# code, which are settled by the commit above it.
def file_at_completion(run_dir: Path, target_root: Path, config: dict,
                       harness_root: Path, story_id: str, stages) -> None:
    """File, once each, every finding the run still holds.

    Called from `_complete` in the position the post-story inspection
    occupies, after the completion commit and before the sweep, only where a
    stage of the loaded workflow declares an inspection. It reads the artifact
    name off that declaration and takes what to send on from `_assemble`,
    which reads where every finding of the run stands through
    `where_findings_stand`, over every inspection the run made: each attempt
    of each entry and each inspection a pause set aside. Every finding an
    inspection held or a verdict left, or that no verdict was reached on, is
    filed through `inspection.file_findings` with the floor and the cap
    `inspection.bounds` resolves, once, in the words of the newest inspection
    that found it and whose record still holds them. With them go the
    findings the checking stage raised itself that the run left, whichever
    attempt or entry's verdict last dealt with each. Each is filed as
    `own_left_brief` builds it. A finding the run fixed in full, or the
    verifier said is already fixed or the same as another, is not filed. A routed finding is
    filed as `as_judged` makes it — restated where the latest declining verdict
    restated it, under the key it always had, and closing with what that
    verification made of it — and a finding about a file beside the change is
    filed exactly as the Inspector wrote it. A finding a verdict dropped, by
    either drop, is not filed and is named as a drop under that drop's own
    reason. An event of kind
    `inspection-filed` says how many were filed and dropped, each drop reason
    named with its count, and the floor the filing applied; the same record,
    carrying that floor, reaches the cross-run inspection log.

    **Every brief it is handed is first put to the already-filed check** the
    inspections make — `inspection.already_filed`, the one decision — at the
    moment it files: what every inspection of the run held and every verdict
    left, and the checking stage's own leftovers alike. A brief the tracker's
    answer reports an item filed under, or that the local record holds landed,
    or that it holds pending — in the queue or held by a sweep — is not filed
    and is named as a drop under the reason the inspections use for that case,
    decided before the floor and the cap so it never takes one of the cap's
    places. A key the local queue holds failed suppresses nothing, as on every
    route. One query is made, about the paths of what is to be filed, and only
    where something answers one; where nothing is configured to, nothing is
    asked and nothing is said of the tracker. Where the query could not answer,
    events.log says in one line that the tracker's half of the check did not
    run, and where its answer left paths unchecked, one line names each of them
    and why.

    The local queue is read immediately before the filing, for that check and
    for its failed keys, which are handed over, so a brief filed under a key
    the queue held failed gets a line in events.log naming it as filed over a
    terminal failure — written by `note_filed_briefs`, the function the
    post-story inspection's notes are written by too. Where the queue could
    not be read, events.log says so with the reason and both costs.

    **It reads every inspection of the run.** A retry, a pause and a resume
    each leave an earlier reading of the change behind, and a finding only
    that reading made — one a verifier looked at and declined among them —
    is still a problem nobody fixed, which is precisely the thing that is
    supposed to become a backlog item. Each slug is one finding for the whole
    run, so a defect found on several attempts is filed once, under the newest
    wording; the list is deduped besides by the key the queue files under,
    newest first. The completion line says how many came from earlier
    inspections of the run, so the recovery is visible rather than silent.

    What it must not do is file a brief about a defect this same run
    repaired: a finding whose fix a verdict asked for counts as repaired once
    every part of it was started, whichever attempt or entry's verdict asked,
    and one found again after it was repaired stands anew. A finding with a
    part of its fix never started is filed, saying which part. The area
    suggestions are assembled over the same inspections as the findings, the
    newest reading's winning, so a recovered brief that named no area is
    reported with the suggestion the inspection that found it wrote.

    Every record is read through its one reading, which tells a record that
    is missing from one that is present and cannot be read as a whole — its
    text cannot be read, it does not parse, it holds a JSON value that is not
    a record, or a field the run reads as a list holds something that is not
    a list — so no damaged record can stop the filing. Each finding of a
    findings or held record, and each area
    suggestion of a held record, is judged on its own — a finding against the
    brief schema filled from this target's list of kinds, the shape it was
    held to before it was written — and one that fails, or is not an object,
    is left out and costs only itself: the findings beside it are filed,
    reported and kept as they would be without it, and the line below names
    each entry left out of a record that reads, what failed and what it cost.
    Where the target's list cannot be loaded, a record holding a finding to
    judge reads as one that cannot be read, naming the file, and nothing is
    judged against the harness's own list instead. A decisions record it meets unable to
    be read is read as one that decided nothing: nothing it recorded counts as
    repaired, dropped or abandoned, and the findings that attempt's
    inspection routed are filed with `UNREADABLE_DECISIONS_GROUND`, except any
    that an earlier record of the run counts as dropped or that a later
    record of the run decided. The completion line counts the final attempt's
    apart from the ones a verdict left, and goes on counting them apart once
    a later verdict has written a readable record over it, each finding that
    verdict left on that ground carrying the mark that says so. A held record of an attempt it files
    from that cannot be read costs whatever it held about files beside the
    change, and the area suggestions it carried; a findings record of one that
    cannot be read, or that is missing while the attempt's decisions record
    names findings left, costs each finding left that it would have filed,
    which the completion line counts apart and the completion report and the
    judgement log name; and a findings record of any attempt read for a drop's
    finding as written costs that drop its own words in the judgement log. A
    held or findings record that is missing otherwise reads as holding nothing.
    A decisions record that reads has each of its own fields and each entry
    of its lists judged on its own against the decisions-record shape, and
    one that fails is left out and costs only the findings it could have
    been about: each is filed with `DAMAGED_DECISION_GROUND`, as though the
    verifications decided nothing about it, and every other finding is filed
    as the record says. The completion line counts the final attempt's
    routed findings so costed apart from the ones a verdict left — whether
    the damaged record is still there or a later verdict, the record of
    started fixes or the record of undone repairs has written over it since,
    every one of which carries the costed finding's mark forward — and the
    line naming what could not be read names each record holding such an
    entry, each entry left out with what failed, and what each finding it
    cost became. Each ground is counted off the mark a finding's left entry
    carries, never off the record's present reading or a reason's words,
    through the derivation the accounting events count the same findings
    through, and said in the words those events say them in, so the
    completion line and the accounting events cannot count or word a ground
    two ways.
    A finding the verifications left whose entry was left out of a findings
    record that reads costs the same as one whose record could not be read:
    it is counted among what the verdict left and, apart, among those the
    filing could not file, and the report and the judgement log name it. The
    filing says once, on stderr and then in events.log, in one line, every
    record it could not read and what each cost — of a decisions record, what
    it filed from it, whether that attempt's findings record is missing or
    what was wrong with it, and that what it held of the checking stage's own
    findings is lost with it — and every entry left out of a record that
    reads, with what failed and what it cost. A run whose records all read
    and leave nothing out writes exactly the lines it wrote before.

    Where no attempt of any entry holds either artifact, or the ones that do
    have nothing to file, it files nothing and writes no `inspection-filed`
    event — so a run under a workflow declaring no inspection, or one whose
    file cap switches the inspection off, leaves events.log byte-for-byte
    what it was — though the one line naming the records it could not read is
    still written where there are any. With no earlier entry present the behaviour, and the line,
    are what they were before it read them.

    No Inspector is invoked and no model is reached: everything filed comes
    from the artifacts the run directory already holds.
    """
    label = f"filing at the completion of {story_id}"
    try:
        _file_at_completion(
            run_dir, target_root, config, harness_root, story_id, stages
        )
    except Exception as error:  # noqa: BLE001 - the totality is the guarantee
        run_display.problem(f"the filing at completion could not run: {error}",
                            file=sys.stderr)
        try:
            write_problem = _say(run_dir, f"{label}: it could not run: {error}",
                                 kind=FILED_EVENT, filed=0, dropped=0)
            # The record above went into the tracked cross-run log after the
            # completion commit, so it is committed here on the terms the
            # post-story inspection's failure path commits its own: a commit
            # that cannot be made costs the commit and not the run, and a
            # record left uncommitted is what the next run's clean-tree
            # pre-flight refuses on.
            commit_record(run_dir, target_root, config, story_id,
                          FILED_COMMIT_SUBJECT, write_problem=write_problem)
        except Exception:  # noqa: BLE001 - reporting may not become the failure
            pass


@dataclass(frozen=True)
class _Assembly:
    """What the run directory says is left to send on, and what became of the
    rest — read once, by the one function both the filing and the account the
    completion report renders read through.

    One derivation rather than two that agree today: the filing decides what
    reaches the queue and the account says what is being sent on, and a report
    that named a different set than the filing sends would be the defect this
    account exists to remove, one layer down.
    """

    #: The final attempt of the current entry, or 0 where it holds nothing.
    attempt: int
    #: What that attempt held and what its verdict left, before the filters
    #: below — the two numbers the completion line opens with, which are the
    #: ones the accounting event of the same attempt recorded. A routed
    #: finding whose fix that verdict asked for and the run never started is
    #: not among the ones the verdict left, since the accounting event counts
    #: it as acted on; it is counted in `never_started_count` instead, and one
    #: whose left entry is marked as left because what was decided about it
    #: could not be read is counted on its ground, in `unreadable_count` or
    #: `damaged_count`, rather than among the ones the verdict left, by its
    #: mark alone and through `left_split`, the derivation the accounting
    #: events count it through, so the line and the events agree however
    #: the record has since been written over. Where
    #: the attempt's findings record is missing or cannot be read, or reads
    #: and left entries out, what its verdict left and the fixes never started
    #: are counted off its decisions record's own lists, whether or not their
    #: text is at hand, and those whose text is not — the record could not be
    #: read, or the reading left their entry out — are counted in
    #: `unfiled_count`. A held record that cannot be read counts as holding
    #: nothing, and a held finding the reading left out is not counted.
    held_count: int
    remainder_count: int
    #: How many routed findings of that attempt a verdict named for a fix the
    #: run never started. They are sent on with the ones the verdict left, and
    #: counted apart from them so the completion line can say so in a clause
    #: of its own.
    never_started_count: int
    #: The findings to send on, each once, newest reading first and deduped
    #: besides by the key the queue files under. This is what the filing files
    #: and what the account says is going to the backlog.
    assembled: tuple
    #: How many of those came from an inspection of this run other than the
    #: final attempt's.
    from_earlier: int
    #: Slug to its `Dropped` record — the drop it took, the verdict's own
    #: words, the left entry and the finding as written — for each finding
    #: whose latest word, as `where_findings_stand` reads it, is a drop. A drop
    #: stands until a later verdict says something else of the finding, so a
    #: finding a later verdict went on to act on, with every part of its fix
    #: started, is not among them, and one found again and said nothing of is.
    dropped_why: dict
    #: The area suggestions and the refused ones, ordered as the report's area
    #: gate reads them.
    suggestions: tuple
    refused: tuple
    #: The keys some verdict of this run acted on and whose fix the run
    #: started, over every attempt of every entry: what the run repaired or
    #: corrected — the routed slugs and the keys of the checking stage's own
    #: findings alike. A fix a verdict asked for and the run never started is
    #: not among them.
    repaired: frozenset
    #: The slugs of the findings the inspections made about files beside the
    #: change, so the account can say of a brief which of the two it was.
    beside_the_change: frozenset
    #: Slug to the `declined` entry the accounting recorded for it, over the
    #: attempts the assembled findings came from, this entry's winning.
    grounds: dict
    #: The slugs a spent pass allowance abandoned, over those same attempts.
    abandoned: frozenset
    #: The findings the checking stage raised itself that the run leaves to be
    #: filed, each the left entry the latest word on it recorded with the
    #: finding as the checking stage wrote it, as `where_findings_stand`
    #: reads them over every attempt of every entry: one a verdict raised in
    #: an entry, one named only to be left, and one with a part of its fix
    #: never started. One the run repaired, dropped or settled is not among
    #: them. Empty for a run that left none.
    own: tuple = ()
    #: Slug to the finding as written, for every finding an inspection of the
    #: run made — sent on, dropped or settled — in the words of the newest
    #: inspection that still holds them, and for one of the checking stage's
    #: own the verifier settled. The findings in `assembled` that a
    #: verification was given carry the restatement and the judgement
    #: passage; this is what they were before, which the judgement log keeps
    #: wherever nothing else will.
    as_written: dict = field(default_factory=dict)
    #: Each decisions record the reading met present and unable to be read as
    #: a whole, over every attempt of every entry it read; one that reads and
    #: from which the reading left entries out is in `decisions_left_out`
    #: instead. What such a record decided
    #: cannot be known, so nothing it recorded counts as repaired, dropped or
    #: abandoned, and the routed findings of its attempt are sent on with
    #: `UNREADABLE_DECISIONS_GROUND`, except any that an earlier record of the
    #: run counts as dropped or that a later record of the run decided.
    #: The filing at completion says once which they were, in the line that
    #: names every record it could not read, with `unread` beside them; the
    #: report and the judgement log read through this same reading and say
    #: nothing of which records could not be read.
    unreadable: tuple = ()
    #: How many routed findings of the final attempt are left because its
    #: decisions record could not be read: those whose left entry carries
    #: `RECORD_UNREADABLE` — every routed finding, where the record cannot be
    #: read now, and where a later verdict has written a readable record over
    #: one that could not be read, each finding that verdict left on that
    #: ground and has not since declined by name. They are not among the ones
    #: the verdict left, and are counted apart so the completion line can say
    #: so; where the record cannot be read now and the attempt's findings
    #: record could not be read either, none could be sent on and this is 0.
    unreadable_count: int = 0
    #: Each held or findings record the reading could not read, each an
    #: `UnreadRecord` saying what it cost: a held or findings record of an
    #: attempt the filing files from that is present and cannot be read, a
    #: findings record of one that is missing where its decisions record names
    #: findings left, and a findings record of any attempt read for a drop's
    #: finding as written. The filing at completion says them once, in the
    #: line that names the decisions records it could not read; the report and
    #: the judgement log say nothing of which records could not be read. A
    #: record that reads and left entries out is not among them; `left_out`
    #: carries it.
    unread: tuple = ()
    #: Each routed finding the filing could not file for want of its text —
    #: its findings record could not be read, or the reading left its entry
    #: out — paired with the accounting's entry for it, the verification's
    #: decision, in the order the records were read and each once; none of
    #: them is in `assembled`. The completion report names them in a sentence
    #: of their own, and the judgement log keeps a record of each.
    unfiled: tuple = ()
    #: How many of those were the final attempt's, which the completion line
    #: counts apart from what that attempt's verdict left, whichever of the
    #: two causes kept their text from hand.
    unfiled_count: int = 0
    #: Each held or findings record that reads and from which the reading
    #: left entries out, each a `LeftOutRecord` saying what each entry left
    #: out cost: of every attempt the filing files from, and of any attempt
    #: read for a drop's finding as written. The filing at completion says
    #: them in the same line as the records it could not read.
    left_out: tuple = ()
    #: Each decisions record, of every attempt of every entry, that read and
    #: from which the reading left entries out, each a `LeftOutDecisions`
    #: saying what each entry cost. The filing at completion says them in the
    #: same line as the records it could not read; the reading has already
    #: recorded each finding they cost as left on `DAMAGED_DECISION_GROUND`,
    #: so the report and the judgement log read those findings with that
    #: ground and say nothing of which records held damaged entries.
    decisions_left_out: tuple = ()
    #: How many routed findings of the final attempt are left because what
    #: the verifications decided about them could not be read, an entry of
    #: the decisions record being damaged: those whose left entry carries
    #: `ENTRY_DAMAGED`, whether the damaged record is still there or has been
    #: written over since by a later verdict, the record of started fixes or
    #: the record of undone repairs, each of which carries the entry forward
    #: with its mark. They are not among the ones the verdict left, and are
    #: counted apart so the completion line can say so in a clause of its own.
    damaged_count: int = 0
    #: Slug to the left entry of each finding the verifier said is already
    #: fixed, carrying its words: among `repaired`, and named among the
    #: repaired with those words.
    already_fixed: dict = field(default_factory=dict)
    #: Slug to the left entry of each finding the verifier said is the same as
    #: another, carrying the other's slug: named beside that finding, and
    #: nothing filed for it.
    same_as: dict = field(default_factory=dict)
    #: The routed findings sent on that no verification of the run reached a
    #: verdict on, whose briefs say so.
    no_verdict: frozenset = frozenset()

    @property
    def ground_counts(self) -> dict:
        """The two counts above keyed by the mark, as `ground_clauses` says
        them.
        """
        return {RECORD_UNREADABLE: self.unreadable_count,
                ENTRY_DAMAGED: self.damaged_count}


#: The two kinds of record an `UnreadRecord` is, as what is said of it names
#: them.
HELD_RECORD = "held record"
FINDINGS_RECORD = "findings record"


@dataclass(frozen=True)
class UnreadRecord:
    """One held or findings record the assembly at completion could not read,
    and what that cost.

    `kind` is `HELD_RECORD` or `FINDINGS_RECORD`; `problem` is what was wrong
    with it as `read_inspection_record` said, empty for a findings record that
    is missing. A held record costs whatever it held about files beside the
    change and the area suggestions it carried. A findings record costs
    `unfiled`, by slug, the findings its decisions record names as left that
    the filing would otherwise have filed, or says in `unnamed` why none can
    be named; `filed_elsewhere` is the findings its decisions record names as
    left that the filing files anyway, from another entry's record of the
    same finding, so they are taken out of `unfiled` and said of apart. Of
    any findings record, `wordless` is the drops the judgement log keeps
    without the finding's own words, because they were to be read from it;
    `for_words` marks one said for those alone, the filing having no finding
    it would have filed from it. A record that reads, from which the reading
    left entries out, is not one of these: it is a `LeftOutRecord`, which
    says what each entry left out cost.
    """

    record: str
    kind: str
    problem: str = ""
    for_words: bool = False
    unfiled: tuple = ()
    unnamed: str = ""
    wordless: tuple = ()
    filed_elsewhere: tuple = ()


#: What an entry the reading left out of a record cost, as the filing at
#: completion says it: a finding the run would send on — one a verdict left,
#: one with a part of its fix never started, one no verdict reached, or one
#: of an attempt whose decisions record cannot be read — could not be filed;
#: a finding beside the change is not filed; either of those two whose slug
#: the filing files from another entry's record was filed from there
#: instead; a drop's finding is kept in the judgement log without its words;
#: an area suggestion is not read; and a finding a verdict acted on in full or
#: dropped, or that a later entry repaired, costs nothing.
COST_UNFILED = "could not be filed"
COST_FILED_ELSEWHERE = "was filed from another entry's record of it"
COST_BESIDE = "is not filed, being a finding beside the change"
COST_WORDLESS = ("is a drop the judgement log keeps without the finding's "
                 "own words")
COST_SUGGESTION = "is not read"
COST_NOTHING = ("costs nothing, since a verdict acted on it or dropped it, or "
                "a later entry of the run repaired it")

#: The sayings that a left-out finding is not filed: each becomes
#: `COST_FILED_ELSEWHERE` where the filing files the same slug from another
#: entry's record of it, which only the whole assembly can tell.
_NOT_FILED_COSTS = (COST_UNFILED, COST_BESIDE)


@dataclass(frozen=True)
class LeftOutRecord:
    """One held or findings record the assembly at completion read, from
    which the reading left entries out, and what each of those cost.

    `kind` is `HELD_RECORD` or `FINDINGS_RECORD`, and `costs` pairs each
    `LeftOut` with one of the `COST_*` sayings, in the order the record held
    them. The findings beside the left-out ones are read, filed, reported and
    kept as they would be without them; this is what the left-out ones cost.
    """

    record: str
    kind: str
    costs: tuple = ()


#: What a finding an entry left out of a decisions record cost, beside the
#: sayings above that the same resolution reuses — a finding another record
#: of the run counts as dropped, or a later entry as repaired, costs nothing;
#: one whose text is not at hand could not be filed; one filed from another
#: record of the run was filed from there; one the filing files is filed as
#: though the verifications decided nothing about it; a finding of the
#: checking stage's own whose words do not read is lost with its entry; and an
#: entry that cost no finding says so.
COST_FILED_UNDECIDED = ("is filed as though the verifications decided "
                        "nothing about it")
COST_LOST =("is a finding of the checking stage's own whose words do not "
             "read, lost with its entry")
COST_NO_FINDING = "costs no finding"


@dataclass(frozen=True)
class LeftOutDecisions:
    """One decisions record the assembly at completion read, from which the
    reading left entries out, and what each of those cost.

    `costs` pairs each `LeftOut` with a tuple of (finding, saying) pairs —
    each finding it cost, by slug or key, with one of the `COST_*` sayings —
    in the order the record held them; an entry that cost no finding carries
    an empty tuple.
    """

    record: str
    costs: tuple = ()


@dataclass(frozen=True)
class UnreadableDecisions:
    """One decisions record the assembly at completion could not read as a
    whole; one that reads and held a damaged entry is a `LeftOutDecisions`.

    Nothing such a record recorded counts as a repair, a drop or an
    abandonment, and whatever it held of the checking stage's own findings is
    lost with it. Whether the same attempt's findings record is missing, or
    what was wrong with it, is carried in `findings`, so what is said of the
    attempt's findings says which of the two it was. The filing files from
    every inspection of the run, so its attempt's routed findings are filed
    with `UNREADABLE_DECISIONS_GROUND`, except any that an earlier record of
    the run counts as dropped or that a later record of the run decided.
    """

    #: The record's path, relative to the run directory.
    record: str
    #: What was wrong with it, as `read_decisions` said.
    problem: str
    #: What the same attempt's findings record is where it cannot be read —
    #: that it is missing, or what was wrong with it, as `read_findings`'
    #: `state` says — and empty where it reads. Where it does not, nothing of
    #: that attempt can be filed.
    findings: str


UNCLASSIFIED_OWN_FINDING = (
    "the checking stage gave it no classification a brief can be filed from"
)

#: The judgements a classification carries in a brief's own vocabulary, read
#: off the brief schema as loaded rather than restated here: the category's
#: values are the kinds of the target's own list where it names one, or of
#: the harness's `schemas/brief-categories.vocabulary.json` where it names
#: none, filled in at load, and the others are the schema's own enums.
_CLASSIFIED_BY_VOCABULARY = ("category", "severity", "confidence", "effort")


def _brief_vocabulary(harness_root=None, kinds_file=None) -> dict:
    """The values a brief's category, severity, confidence and effort may
    take, as `schemas/story-brief.schema.json` declares them once loaded,
    its category filled from `kinds_file`, the target's own list, or from the
    harness's own list where none is supplied.
    """
    import schema_validator

    return _vocabulary_in(schema_validator.load_schema(
        inspection.BRIEF_SCHEMA, harness_root, kinds_file
    ))


def _vocabulary_in(schema) -> dict:
    """The values a loaded brief schema admits for each judgement a
    classification carries.
    """
    properties = schema.get("properties") or {}
    return {name: tuple((properties.get(name) or {}).get("enum") or ())
            for name in _CLASSIFIED_BY_VOCABULARY}


def own_classification_problem(entry, vocabulary: dict) -> str:
    """Why a left finding of the checking stage's own cannot be filed from
    what it carries, or "" where its classification is usable.

    Usable means every judgement a brief needs is there and in a brief's
    vocabulary: a slug and a title that record words, and a category,
    severity, confidence and effort the brief schema admits. Nothing here
    supplies a missing one.
    """
    finding = entry.get("finding") if isinstance(entry, dict) else None
    classification = (finding or {}).get(CLASSIFICATION)
    if not isinstance(classification, dict):
        return "it carries no classification"
    missing = [name for name in ("slug", "title")
               if not (isinstance(classification.get(name), str)
                       and classification[name].strip())]
    missing += [name for name in _CLASSIFIED_BY_VOCABULARY
                if classification.get(name) not in vocabulary.get(name, ())
                or isinstance(classification.get(name), bool)]
    if missing:
        return "its classification has no usable " + ", ".join(missing)
    return ""


def _nothing_to_file(finding, shape: BriefShape) -> str:
    """Why nothing can be filed for a finding named only to be left, for the
    event saying a later verdict moved it, or "" for one that can be filed.

    "" as well for any other finding of the checking stage's own, whose event
    reads as it did before a verdict could name one only to leave it, and
    where the brief schema could not be loaded, when nothing here can tell.
    """
    if not named_only_to_be_left(finding) or shape.schema is None:
        return ""
    return own_classification_problem({"finding": finding},
                                      _vocabulary_in(shape.schema))


def judgement_passage(entry, *, named_to_leave: bool = False,
                      ground_said: bool = False) -> str:
    """The passage closing every brief filed for a finding a verification of
    the run was given or raised itself: what that verification made of it.

    The one wording, shared by the brief for a routed finding and
    `own_left_brief`, so the two cannot come to say a left finding's ground
    two ways. It carries
    the ground the accounting recorded — the latest declining verdict's own
    words, or the coordinator's ground for an abandonment, a refusal, a
    rejected decision, a fix never started, a decisions record that could not
    be read or a damaged entry of one — or says the verification was
    given the finding and recorded none, and says where a drop was asked for
    and could not be read, or a restatement given and could not be read. A
    finding about a file beside the change that no verdict decided carries no
    ground and gets no passage, so a routed finding's brief carrying none is
    one no reviewer examined.

    `named_to_leave` is for a finding the verification named itself, only to
    be left, which it was therefore never given. `ground_said` is for a ground
    the brief's words already carry above the passage: it is not said a second
    time, while a drop or a restatement that could not be read still is. A
    passage with a ground already said and neither of those is empty.
    """
    entry = entry if isinstance(entry, dict) else {}
    ground = _recorded_ground(entry).strip()
    who = "It"
    if ground and ground_said:
        said = []
        who = "This run's verification"
    elif ground:
        lead = f"What this run's verification made of it: {ground}"
        said = [lead if lead.endswith((".", "!", "?")) else lead + "."]
    elif named_to_leave:
        said = ["This run's verification recorded no reason for leaving it."]
    else:
        said = ["This run's verification was given this finding and recorded "
                "no reason for leaving it."]
    unreadable = set(entry.get("unreadable") or ())
    if unreadable & set(DROP_FIELDS):
        said.append(f"{who} asked for a drop that could not be read, so the "
                    f"finding is filed.")
        who = "It"
    if RESTATEMENT_FIELD in unreadable:
        said.append(f"{who} gave a restatement that could not be read, so the "
                    f"finding is filed in its original words.")
        who = "It"
    if unreadable & set(ANSWER_FIELDS):
        said.append(f"{who} said the finding is already fixed or the same as "
                    f"another, in an answer the run could not use, so the "
                    f"finding is filed.")
    # What of its fix is still to be made, where a part of it nobody made is
    # owed: the brief says which part.
    if owed_parts(entry):
        said.append(f"Still to be made of its fix: {parts_said(owed_parts(entry))}.")
    return " ".join(said)


def _restated(entry):
    """The restatement a left entry records, or None, read on the terms it
    was written by so an entry from any writer is read alike.
    """
    if not isinstance(entry, dict):
        return None
    return _readable_restatement(entry.get(RESTATEMENT_FIELD))


def as_judged(finding, entry) -> dict:
    """A routed finding as its brief is filed: the latest declining verdict's
    restatement, where it gave one, in place of the Inspector's title and
    body, and the judgement passage closing the body.

    A copy, so the finding as the Inspector wrote it is left for the judgement
    log; the slug, category and paths are never touched, so the key the brief
    is filed under is the key it would have had without the restatement. A
    finding whose workflow the harness supplied carries the sentence saying so
    after its body, restated or not and before the passage, so every such
    brief reads in one order: the words, the supplied-workflow sentence, the
    passage. The filing appends the sentence only where a body lacks it, so
    placing it here is what keeps it ahead of the passage rather than after.
    """
    judged = dict(finding)
    restatement = _restated(entry)
    if restatement is not None:
        judged["body"] = restatement["body"].strip()
        if "title" in restatement:
            judged["title"] = restatement["title"].strip()
    body = judged.get("body")
    if isinstance(body, str):
        supplied = finding.get("workflow")
        if inspection._supplied(finding) and isinstance(supplied, str):
            sentence = inspection.SUPPLIED_WORKFLOW_SENTENCE.format(
                workflow=supplied)
            if sentence not in body:
                body = body.rstrip() + "\n\n" + sentence
        judged["body"] = body.rstrip() + "\n\n" + judgement_passage(entry)
    return judged


def own_left_brief(entry, story_id: str, workflow: str) -> dict:
    """The brief a left finding of the checking stage's own is filed as,
    built from what the checking stage wrote: its classification, the
    finding and the correction it describes, where it was raised, its path,
    and `workflow`, closing with `judgement_passage` — the wording a routed
    finding's brief closes with, so a left finding's ground is said one way.
    A restatement the latest declining verdict gave replaces the title and
    the finding's own words, as it does for a routed finding. Only for an
    entry `own_classification_problem` found usable.

    A finding raised in several entries, as a wrong statement is raised once
    in every file that makes it, is one brief about all of them: it gives each
    entry's finding and correction behind the file they are about, says every
    place the finding was raised at, and carries every entry's file in its
    paths. The classification is the first entry's. A restatement replaces
    the words of them all, and the places and the files are still all named.

    A finding a declined entry named only to be left describes no correction
    and names its files and no location, so its brief says neither, and the
    passage closing it leaves out a reason the finding's own words already
    say. A drop or a restatement the entry gave that could not be read is said
    there whatever the reason says, and so is that no reason was given. Its
    workflow is `workflow` too, but marked as supplied, with the sentence
    saying so ahead of the passage as every such brief reads: the checking
    stage chose none, and the one the run was under may be one whose stages
    could not do the work.
    """
    finding = entry["finding"]
    classification = finding[CLASSIFICATION]
    restatement = _restated(entry)
    named_only = named_only_to_be_left(finding)
    raising = entries_raising(finding)
    if restatement is not None:
        said = restatement["body"]
    elif named_only:
        said = str(finding.get(RAISED_FIELD) or "").strip()
    else:
        parts: list = []
        for one in raising:
            words = str(one.get("finding") or "").strip()
            parts += [
                f"In {one.get('path')}: {words}" if len(raising) > 1 else words,
                f"The correction it describes: "
                f"{str(one.get('correction') or '').strip()}",
            ]
        said = "\n\n".join(part for part in parts if part)
    if named_only:
        raised = (f"The verification of {story_id} found this itself, rather "
                  f"than the inspection, and left it.")
        paths = finding[RAISED_PATHS]
        ground = " ".join(_recorded_ground(entry).split())
        repeated = bool(ground) and ground in " ".join(said.split())
    else:
        places = "; at ".join(dict.fromkeys(
            str(one.get("location")) for one in raising))
        raised = (f"The verification of {story_id} raised this itself, at "
                  f"{places}, rather than the inspection.")
        paths = [one.get("path") for one in raising]
        repeated = False
    body = "\n\n".join(part for part in (
        said.strip(),
        raised,
        (inspection.SUPPLIED_WORKFLOW_SENTENCE.format(workflow=workflow)
         if named_only else ""),
        judgement_passage(entry, named_to_leave=named_only,
                          ground_said=repeated),
    ) if part)
    title = (restatement["title"] if restatement is not None
             and "title" in restatement else classification["title"])
    return {
        **({inspection.WORKFLOW_SUPPLIED: True} if named_only else {}),
        "title": title.strip(),
        "slug": classification["slug"].strip(),
        "body": body,
        "category": classification["category"],
        "severity": classification["severity"],
        "confidence": classification["confidence"],
        "effort": classification["effort"],
        "workflow": workflow,
        "paths": list(dict.fromkeys(
            inspection.bare_path(path) for path in paths
            if isinstance(path, str) and path)),
    }


def _run_workflow(run_dir: Path, config: dict) -> str:
    """The workflow the run executed: its own record, else the configured
    default, which is what a run naming none resolves to.
    """
    from story_coordinator import load_state
    import harness_config

    state = load_state(Path(run_dir))
    if state is not None and getattr(state, "workflow", ""):
        return state.workflow
    return harness_config.configured_workflow(config or {})


#: The ground a routed finding is sent on with where no verification of the
#: run reached a verdict on it: the run stopped, or a pause set its
#: inspection aside, before any verdict, and the inspection made in its place
#: did not find it again.
NO_VERDICT_GROUND = "no verification of the run reached a verdict on it"


def _sent_on_entry(stand) -> dict | None:
    """The left entry a finding the run sends on is filed with: the one the
    latest word recorded where it was left, one on `NOT_STARTED_GROUND`
    saying what is still owed where a part of its fix was never started, one
    on `NO_VERDICT_GROUND` for a routed finding no verdict was reached on, and
    None for a finding about another file no verdict said anything of, which
    is filed as the Inspector wrote it.

    Every part still owed of its fix rides on the entry, its own and any a
    finding said to be the same as it passed to it, whatever it stands on —
    left, found with no verdict, or held — so the brief's closing passage
    says each part still to be made.
    """
    owed = sorted_parts(stand.owed or ())
    if stand.state == LEFT and isinstance(stand.entry, dict):
        if not owed or owed == owed_parts(stand.entry):
            return stand.entry
        return {**stand.entry, OWED_FIELD: sorted_parts(
            [*owed_parts(stand.entry), *owed])}
    if stand.state == ASKED or (stand.state == FOUND and owed):
        # The parts still owed ride on the entry, and the brief's closing
        # passage says which part is still to be made.
        return _left_entry(stand.slug, reason=NOT_STARTED_GROUND, owed=owed)
    if stand.state == FOUND and stand.kind == ROUTED:
        return _left_entry(stand.slug, reason=NO_VERDICT_GROUND)
    return None


def _merged_into(stands: dict, slug: str) -> str:
    """The finding a finding said to be the same as another is accounted for
    as: the one its `same_as` names, followed through any that one names in
    turn, or "" where the chain names nothing the run holds.
    """
    entry = stands[slug].entry
    other = entry.get(SAME_AS_FIELD) if isinstance(entry, dict) else ""
    seen = {slug}
    while other in stands and stands[other].state == SAME_AS and other not in seen:
        seen.add(other)
        entry = stands[other].entry
        other = entry.get(SAME_AS_FIELD) if isinstance(entry, dict) else ""
    return other if isinstance(other, str) else ""


def _pass_owed(stands: dict) -> None:
    """Pass what is still owed of a finding said to be the same as another to
    the finding it names, the one accounted for from then on: a part of a fix
    nobody made is owed of that other finding, which is then not counted as
    repaired while it is owed. What the accounting has already handed over to
    that other finding's own record (`_hand_owed_over`) is owed there, and
    the merged finding's entry then owes nothing more to pass.
    """
    for slug, stand in list(stands.items()):
        if stand.state != SAME_AS or not stand.owed:
            continue
        other = _merged_into(stands, slug)
        target = stands.get(other)
        if target is None or target.state in (DROPPED, ALREADY_FIXED, SAME_AS):
            continue
        owed = tuple(sorted_parts([*(target.owed or ()), *stand.owed]))
        state = ASKED if target.state == REPAIRED else target.state
        stands[other] = replace(target, state=state, owed=owed)


def _assemble(run_dir: Path, artifact: str, *,
              shape: BriefShape | None = None) -> _Assembly:
    """Read what this run has left to send on, and what became of the rest.

    Lifted whole out of the filing at completion so the account the report
    renders and the judgement log read the same findings: every decision
    below is the filing's own, and the readers share it.

    Where each finding stands is `where_findings_stand`'s answer, over every
    inspection the run made — each attempt of each entry and each inspection
    a pause set aside — so a finding is sent on once, in the words of the
    newest inspection that found it and whose record still holds them,
    however often the run was retried, paused or resumed. One that stands
    found, left, or asked for with a part of its fix never started is sent on;
    one repaired or said to be already fixed is among the repaired; one
    dropped is named by its drop; one said to be the same as another is named
    beside it, and what was still owed of it is owed of that other.

    The completion line still opens with what the final attempt's inspection
    held and what that attempt's verdicts left, read off that attempt's own
    records as the accounting event of the same attempt counted them, and
    counts beside them what came from earlier inspections of the run.

    Every findings and held record is read with `shape`, the brief schema
    filled from the target's list of kinds, so a finding the reading leaves
    out costs only itself, and what each left-out entry cost is carried in
    `left_out` for the filing to say.
    """
    inspections = run_inspections(run_dir, artifact)
    stands = where_findings_stand(run_dir, artifact, shape=shape,
                                  inspections=inspections)
    attempts = _attempts_holding(run_dir, artifact)
    attempt = attempts[-1] if attempts else 0
    final = current_inspection(run_dir, attempt) if attempts else None

    # What the line below opens with: what the final attempt held and what its
    # verdicts left, counted off that attempt's own records — the numbers the
    # accounting event of the same attempt recorded — before anything is
    # filtered, so the two lines of one run agree.
    held = held_findings(run_dir, artifact, attempt, shape=shape) if attempts else []
    remainder = (remainder_findings(run_dir, artifact, attempt, shape=shape)
                 if attempts else [])
    owed_final = (frozenset(key for key, recorded in
                            _not_started(run_dir, artifact, attempt).items()
                            if not recorded.get("own"))
                  if attempts else frozenset())
    decided = read_decisions(run_dir, artifact, attempt) if attempts else None
    final_findings = (read_findings(run_dir, artifact, attempt, shape=shape)
                      if attempts else None)
    final_grounds = (declined_grounds(run_dir, artifact, attempt, shape=shape)
                     if attempts else {})
    if (attempts and decided.record is not None
            and (final_findings.record is None or final_findings.left_out)):
        split = left_split(
            [one for one in decided.record.get("remainder_slugs") or ()
             if isinstance(one, str)
             and one not in (decided.record.get(HELD_SLUGS) or ())],
            final_grounds.values())
        never_started_count = len(owed_final)
    else:
        rest = [_slug_of(one) for one in remainder
                if _slug_of(one) not in owed_final]
        never_started_count = len(remainder) - len(rest)
        split = left_split(rest, final_grounds.values())
    remainder_count = len(split.by_verdict)
    unreadable_count = split.ground_counts[RECORD_UNREADABLE]
    damaged_count = split.ground_counts[ENTRY_DAMAGED]
    held_count = len(held)

    # Where every finding stands decides what is sent on, newest reading first
    # so the dedupe keeps the newest words of a defect.
    dropped_why: dict = {}
    repaired: set = set()
    already_fixed: dict = {}
    same_as: dict = {}
    as_written: dict = {}
    grounds: dict = {}
    beside: set = set()
    abandoned: set = set()
    no_verdict: set = set()
    sent: list = []
    own: list = []
    unshaped: list = []
    for slug, stand in stands.items():
        if stand.kind == HELD:
            beside.add(slug)
        if stand.kind != OWN and isinstance(stand.finding, dict):
            as_written[slug] = stand.finding
        if (stand.state == DROPPED and stand.kind == OWN
                and isinstance(stand.finding, dict)
                and isinstance(stand.entry, dict)):
            # One of the checking stage's own is kept with its own left
            # entries, as the accounting kept it, so the completion line
            # counts it among them and names it where it was named only to be
            # left; `left_findings` classifies it by its drop.
            own.append({**{name: value for name, value in stand.entry.items()
                           if name != "finding"},
                        "finding": stand.finding})
            continue
        if stand.state == DROPPED:
            words = {slug: stand.finding} if isinstance(stand.finding, dict) else {}
            found = dropped_findings([stand.entry], words)
            if found:
                dropped_why[slug] = found[0]
            continue
        if stand.state == REPAIRED:
            repaired.add(slug)
            continue
        if stand.state in (ALREADY_FIXED, SAME_AS):
            # Kept as written, with the verifier's words, as a drop is: each
            # is a judgement the developer may want to overrule.
            if isinstance(stand.finding, dict):
                as_written[slug] = stand.finding
            if stand.state == ALREADY_FIXED:
                repaired.add(slug)
                already_fixed[slug] = stand.entry
            else:
                same_as[slug] = stand.entry
            continue
        entry = _sent_on_entry(stand)
        if stand.kind == OWN:
            if isinstance(stand.finding, dict) and isinstance(entry, dict):
                own.append({**{name: value for name, value in entry.items()
                               if name != "finding"},
                            "finding": stand.finding})
            continue
        if entry is not None:
            grounds[slug] = entry
            if entry.get("abandoned"):
                abandoned.add(slug)
        if stand.state == FOUND and stand.kind == ROUTED:
            no_verdict.add(slug)
        if not isinstance(stand.finding, dict):
            # Its words are not at hand: what that cost is said of the record
            # that lost them, below.
            continue
        if (shape is not None and shape.schema is not None
                and _judged(FINDING, stand.finding, shape)):
            # Words no brief can be filed from cost this finding alone: it is
            # named among those that could not be filed, and the filing of the
            # others goes on.
            unshaped.append((slug, entry))
            continue
        words = (as_judged(stand.finding, entry)
                 if entry is not None else stand.finding)
        sent.append((stand, words))
    sent.sort(key=lambda one: one[0].home.place if one[0].home else (), reverse=True)
    current = _deduped([words for stand, words in sent
                        if final is not None and stand.home is not None
                        and (stand.home.directory, stand.home.attempt)
                        == (final.directory, final.attempt)])
    assembled = _deduped([words for _, words in sent])

    # The area suggestions travel with the findings they are about, over
    # every inspection of the run, oldest first so the newest reading's
    # suggestion for a slug is the one the gate keeps, last winning.
    suggestions: list = []
    refused: list = []
    for made in reversed(inspections):
        suggestions.extend(held_area_suggestions(
            made.directory, artifact, made.attempt, shape=shape))
        refused.extend(held_refused_area_suggestions(
            made.directory, artifact, made.attempt, shape=shape))

    # What each record the reading could not read, or read and left entries
    # out of, cost, over every inspection: the filing files from every one of
    # them, so each record is one it files from.
    not_sent = frozenset(slug for slug, stand in stands.items()
                         if stand.state not in SENT_ON)
    filing = {_slug_of(one) for one in assembled}
    unread: list = []
    unfiled: list = list(unshaped)
    current_unfiled: set = set()
    left_out: list = []
    for made in inspections:
        here = final is not None and (made.directory, made.attempt) == (
            final.directory, final.attempt)
        made_grounds = declined_grounds(made.directory, artifact, made.attempt,
                                        shape=shape)
        found_here = _records_not_read(run_dir, made.directory, artifact,
                                       made.attempt, not_to_file=not_sent,
                                       shape=shape)
        unread.extend(found_here)
        for one in found_here:
            unfiled.extend((slug, grounds.get(slug) or made_grounds.get(slug))
                           for slug in one.unfiled)
            if here:
                current_unfiled.update(one.unfiled)
        records, costly = _records_left_out(
            run_dir, made.directory, artifact, made.attempt,
            not_to_file=not_sent, shape=shape)
        left_out.extend(records)
        for slug, entry in costly:
            # One no verdict of the run ever reached — its entry was left out
            # before any verdict could read it — is named on the ground a
            # routed finding no verdict reached is sent on with.
            unfiled.append((slug, entry or grounds.get(slug)
                            or made_grounds.get(slug)
                            or (_left_entry(slug, reason=NO_VERDICT_GROUND)
                                if slug not in stands else None)))
            if here:
                current_unfiled.add(slug)
    named_unfiled: list = []
    for slug, entry in unfiled:
        if slug not in filing and all(slug != one for one, _ in named_unfiled):
            named_unfiled.append((slug, entry))
    unread = [replace(
        one,
        unfiled=tuple(slug for slug in one.unfiled if slug not in filing),
        filed_elsewhere=tuple(slug for slug in one.unfiled if slug in filing))
        for one in unread]
    # A dropped finding whose words no record of the run holds is kept by the
    # judgement log without them, which the filing says of the record its
    # words were to be read from: the findings record of the inspection that
    # last found it. One that could not be read, or is missing, says it
    # beside whatever else it cost; one that reads and left the finding's
    # entry out says it of that entry, below.
    wordless_drops = [slug for slug, one in dropped_why.items()
                      if not isinstance(one.finding, dict)
                      and not isinstance(as_written.get(slug), dict)]
    wordless_left_out: dict = {}
    for slug in wordless_drops:
        home = stands[slug].home
        if home is None:
            continue
        reading = read_findings(home.directory, artifact, home.attempt,
                                shape=shape)
        record = harness_config.relative_text(reading.path, run_dir)
        if reading.record is not None:
            # Each entry is followed by the slug it is keyed by, its own or
            # the one its decisions record names it by, so one whose own slug
            # is what failed is found by the slug that record dropped.
            decided = read_decisions(home.directory, artifact,
                                     home.attempt).record
            entries = (left_out_as_accounted(reading, decided)
                       if decided is not None else reading.left_out)
            entry = next((one for one in entries if one.key == slug), None)
            if entry is not None:
                wordless_left_out[(record, slug)] = entry
            continue
        for place, one in enumerate(unread):
            if one.record == record:
                unread[place] = replace(one, wordless=one.wordless + (slug,))
                break
        else:
            unread.append(UnreadRecord(
                record=record, kind=FINDINGS_RECORD, problem=reading.problem,
                for_words=True, wordless=(slug,)))
    resolved: list = []
    said_wordless: set = set()
    for one in left_out:
        costs = []
        for entry, cost in one.costs:
            if cost in _NOT_FILED_COSTS and entry.key and entry.key in filing:
                cost = COST_FILED_ELSEWHERE
            elif cost == _DROP_PENDING:
                if entry.key in wordless_drops:
                    cost = COST_WORDLESS
                    said_wordless.add(entry.key)
                else:
                    cost = COST_NOTHING
            costs.append((entry, cost))
        resolved.append(replace(one, costs=tuple(costs)))
    # A wordless drop whose entry a record that reads left out, where that
    # record's own decisions did not drop it, is said of that record too.
    for (record, slug), entry in wordless_left_out.items():
        if slug in said_wordless:
            continue
        for place, one in enumerate(resolved):
            if one.record == record:
                resolved[place] = replace(
                    one, costs=one.costs + ((entry, COST_WORDLESS),))
                break
        else:
            resolved.append(LeftOutRecord(
                record=record, kind=FINDINGS_RECORD,
                costs=((entry, COST_WORDLESS),)))
    decisions_left: list = []
    for made in inspections:
        reading = read_decisions(made.directory, artifact, made.attempt)
        if not reading.left_out:
            continue
        in_text = {_slug_of(finding) for finding in _findings_in(
            read_findings(made.directory, artifact, made.attempt,
                          shape=shape).record)}
        entries: list = []
        for left in reading.left_out:
            said: list = []
            for key in (*left.costs, *left.own_costs):
                stand = stands.get(key)
                if key in not_sent:
                    cost = COST_NOTHING
                elif stand is not None and stand.record is not None and (
                        stand.record.directory, stand.record.attempt) != (
                        made.directory, made.attempt):
                    cost = COST_FILED_ELSEWHERE
                elif key in left.costs and key not in in_text:
                    cost = COST_FILED_ELSEWHERE if key in filing else COST_UNFILED
                else:
                    cost = COST_FILED_UNDECIDED
                said.append((key, cost))
            said.extend((key, COST_LOST) for key in left.lost)
            entries.append((left, tuple(said)))
        decisions_left.append(LeftOutDecisions(
            record=harness_config.relative_text(reading.path, run_dir),
            costs=tuple(entries)))
    return _Assembly(
        own=tuple(own),
        attempt=attempt,
        held_count=held_count,
        remainder_count=remainder_count,
        never_started_count=never_started_count,
        assembled=tuple(assembled),
        from_earlier=len(assembled) - len(current),
        dropped_why=dropped_why,
        suggestions=tuple(suggestions),
        refused=tuple(refused),
        repaired=frozenset(repaired),
        beside_the_change=frozenset(beside),
        grounds=grounds,
        abandoned=frozenset(abandoned),
        as_written=as_written,
        unreadable=tuple(
            _unreadable_decisions(run_dir, made.directory, artifact,
                                  made.attempt, shape=shape)
            for made in inspections
            if read_decisions(made.directory, artifact, made.attempt).unreadable),
        unreadable_count=unreadable_count,
        unread=tuple(unread),
        unfiled=tuple(named_unfiled),
        unfiled_count=len([slug for slug, _ in named_unfiled
                           if slug in current_unfiled]),
        left_out=tuple(resolved),
        decisions_left_out=tuple(decisions_left),
        damaged_count=damaged_count,
        already_fixed=already_fixed,
        same_as=same_as,
        no_verdict=frozenset(no_verdict),
    )


def _records_not_read(run_dir: Path, directory: Path, artifact: str,
                      attempt: int, *, not_to_file,
                      shape: BriefShape | None = None) -> tuple:
    """The held and findings records of one attempt the filing files from that
    could not be read, each an `UnreadRecord` saying what it cost.

    A held record that is missing reads as holding nothing and is not said:
    the inspection writes one whenever it runs. One that is present and cannot
    be read costs whatever it held about files beside the change, and the
    area suggestions it carried. A findings record that cannot be read is
    always said; one that is missing is said only where the attempt's readable
    decisions record names findings left to be filed from it, and otherwise
    reads as holding nothing. Either costs, by slug, each finding the
    decisions record names as left that the filing would otherwise have filed
    — `not_to_file` is the slugs a verdict dropped or a newer entry repaired,
    which are not among them — and where the decisions record names none, or
    there is none that reads, it says why none can be named. The assembly
    then moves out of `unfiled`, into `filed_elsewhere`, each of those the
    filing files anyway from another entry's record of the same finding,
    which only the whole assembly can tell. A missing findings record beside
    a decisions record that cannot be read is said by that decisions record's
    own clause instead. Both records are read with `shape`; a record that
    reads and left entries out is not one of these, and `_records_left_out`
    says what those entries cost. A decisions record holding a damaged entry
    is read as its reading answers it, so each finding that entry cost is
    among the ones it names left.
    """
    found: list = []
    held = read_held(directory, artifact, attempt, shape=shape)
    if held.unreadable:
        found.append(UnreadRecord(
            record=harness_config.relative_text(held.path, run_dir), kind=HELD_RECORD,
            problem=held.problem))
    findings = read_findings(directory, artifact, attempt, shape=shape)
    if findings.record is not None:
        return tuple(found)
    decisions = read_decisions(directory, artifact, attempt)
    named = (_left_by_the_record(decisions.record)
             if decisions.record is not None else [])
    if findings.absent and not named:
        return tuple(found)
    unnamed = ""
    if not named:
        if decisions.unreadable:
            unnamed = ("its attempt's record of what the verifications decided "
                       "could not be read")
        elif decisions.absent:
            unnamed = ("its attempt has no record of what the verifications "
                       "decided")
        else:
            unnamed = ("its attempt's record of what the verifications decided "
                       "names no finding left")
    found.append(UnreadRecord(
        record=harness_config.relative_text(findings.path, run_dir), kind=FINDINGS_RECORD,
        problem=findings.problem, unnamed=unnamed,
        unfiled=tuple(slug for slug in named
                      if slug and slug not in not_to_file)))
    return tuple(found)


#: A left-out finding a verdict dropped, whose cost the assembly decides once
#: it knows whether the judgement log keeps that drop with its words.
_DROP_PENDING = "drop pending"


def _records_left_out(run_dir: Path, directory: Path, artifact: str,
                      attempt: int, *, not_to_file,
                      shape: BriefShape | None = None) -> tuple:
    """The held and findings records of one attempt the filing files from that
    read and from which the reading left entries out, each a `LeftOutRecord`,
    with the findings that cost the filing, each a slug paired with nothing
    for the caller to pair with the accounting's entry.

    A held finding left out is not filed, being about a file beside the
    change, and an area suggestion left out is not read. A finding left out
    of the findings record costs what the run would do with it: one this
    attempt's record dropped is decided once the assembly knows whether its
    words are kept elsewhere; one `not_to_file` names — the slugs the run
    does not send on, a verdict having acted on every part of its fix,
    dropped it or settled it, or a newer entry having repaired it — costs
    nothing; and every other one, whether a verdict left it, a part of its
    fix was never started or no verdict reached it, could not be filed, and
    is counted and named among those where it has a slug. Each entry is
    followed by the slug `left_out_as_accounted` pairs it with, so one whose
    own slug is what failed costs what the run decided of the finding its
    decisions record still names; a finding the decisions record names that
    no entry carries any longer is followed too. Where the decisions record
    cannot be read, every finding left out is one the filing would otherwise
    have filed, so it could not be filed, unless `not_to_file` names it; but
    no verdict is known to have left it, so it is said in the line alone and
    not counted apart, named in the report or kept in the judgement log, as a
    finding of a findings record that cannot be read beside such a decisions
    record is not. A decisions record holding a damaged entry is read as its
    reading answers it, so a finding that entry cost is one the
    verifications left.
    """
    found: list = []
    unfiled: list = []
    held = read_held(directory, artifact, attempt, shape=shape)
    if held.left_out:
        found.append(LeftOutRecord(
            record=harness_config.relative_text(held.path, run_dir), kind=HELD_RECORD,
            costs=tuple(
                (one, COST_BESIDE if one.field == "findings"
                 else COST_SUGGESTION)
                for one in held.left_out)))
    findings = read_findings(directory, artifact, attempt, shape=shape)
    if not findings.left_out:
        return tuple(found), tuple(unfiled)
    decisions = read_decisions(directory, artifact, attempt)
    costs: list = []
    if decisions.unreadable:
        for one in findings.left_out:
            if one.slug and one.slug in not_to_file:
                costs.append((one, COST_NOTHING))
                continue
            costs.append((one, COST_UNFILED))
    else:
        record = decisions.record
        dropped = frozenset(
            one.slug for one in dropped_findings(record.get("declined"))
        ) if record is not None else frozenset()
        for one in (left_out_as_accounted(findings, record)
                    if record is not None else findings.left_out):
            key = one.key
            # A dropped finding is asked about first: its cost is its words,
            # decided by the assembly, and never that it could not be filed.
            if key and key in dropped:
                costs.append((one, _DROP_PENDING))
            elif key and key in not_to_file:
                costs.append((one, COST_NOTHING))
            else:
                # The run would send it on — a verdict left it, a part of its
                # fix was never started, or no verdict reached it — and its
                # text is not at hand, so it could not be filed, and is
                # counted and named where the filing names those.
                costs.append((one, COST_UNFILED))
                if key:
                    unfiled.append((key, None))
    found.append(LeftOutRecord(
        record=harness_config.relative_text(findings.path, run_dir), kind=FINDINGS_RECORD,
        costs=tuple(costs)))
    return tuple(found), tuple(unfiled)


def _unreadable_decisions(run_dir: Path, directory: Path, artifact: str,
                          attempt: int, *,
                          shape: BriefShape | None = None
                          ) -> UnreadableDecisions:
    """What the assembly says of one decisions record it could not read, and
    of the same attempt's findings record: whether it is missing or what was
    wrong with it, as `read_findings`' `state` says, empty where it reads.
    """
    reading = read_decisions(directory, artifact, attempt)
    return UnreadableDecisions(
        record=harness_config.relative_text(reading.path, run_dir),
        problem=reading.problem,
        findings=read_findings(directory, artifact, attempt,
                               shape=shape).state,
    )


def unreadable_records_note(label: str, unreadable=(), unread=(),
                            left_out=(), decisions_left_out=()) -> str:
    """The one line the filing at completion says of every record it could
    not read, and of every entry it left out of a record that reads, saying
    of each only what that cost.

    `unreadable` is the decisions records, each an `UnreadableDecisions`,
    `unread` the held and findings records, each an `UnreadRecord`,
    `left_out` the held and findings records that read and from which the
    reading left entries out, each a `LeftOutRecord`, and
    `decisions_left_out` the decisions records that read and from which the
    reading left entries out, each a `LeftOutDecisions`; empty where there is
    nothing to say. Of each of those last two: the record, and each entry
    left out — by its slug or key, or its list and position where it has
    none — with what failed and what it cost, in the words the `COST_*`
    sayings give; of a decisions record's entry, each finding it cost by slug
    or key, or that it cost no finding.

    Of every decisions record that cannot be read: which it is and what was
    wrong with it, that
    nothing it recorded is counted as a repair, a drop or an abandonment, and
    that whatever it held of the checking stage's own findings could not be
    read either and is lost with it. The filing files from every inspection
    of the run, so of each: that its routed findings are filed with a note
    saying why, except any that a record of the run counts as dropped or that
    a later entry of the run counts as repaired — or, where that attempt's
    findings record is missing or cannot be read, which of the two and why,
    and that nothing of that attempt can be filed.

    Of a held record: what was wrong with it, and that whatever it held about
    files beside the change is not filed and the area suggestions it carried
    are not read. Of a findings record: whether it is missing or what was
    wrong with it, then, of one said for the findings it would have filed,
    each finding left that the filing could not file for it, named by slug —
    or why none can be named — and, apart, each finding left that is filed
    from another entry's record of it instead; only where it names neither
    and none is unnamed does it say that a verdict dropped or a later entry
    repaired every finding left. And, of any, the drops the judgement log
    keeps without the finding's own words because they were to be read from
    it — of one said for those alone (`for_words`), only that.
    """
    clauses: list = []
    if unreadable:
        records = "; ".join(
            f"{one.record} ({one.problem})" for one in unreadable)
        clauses.append(
            f"the record of what the verifications decided could not be read "
            f"in {records}; nothing those records hold is counted as a repair, "
            f"a drop or an abandonment, and whatever they held of the checking "
            f"stage's own findings could not be read either and is lost with "
            f"them")
        filed = [one.record for one in unreadable if not one.findings]
        if filed:
            clauses.append(
                f"the findings routed to the attempt of {', '.join(filed)} are "
                f"filed with a note saying why, except any that a record of "
                f"the run counts as dropped or that a later entry of the run "
                f"counts as repaired")
        for one in unreadable:
            if one.findings:
                clauses.append(
                    f"the findings record of the attempt of {one.record} "
                    f"{one.findings}, so nothing of that attempt can be filed")
    for one in unread:
        state = (f"cannot be read, because {one.problem}" if one.problem
                 else "is missing")
        if one.kind == HELD_RECORD:
            clauses.append(
                f"the held record {one.record} {state}, so whatever it held "
                f"about files beside the change is not filed and the area "
                f"suggestions it carried are not read")
            continue
        said = f"the findings record {one.record} {state}"
        if not one.for_words:
            if one.unfiled:
                said += (f", so these findings its attempt's verifications left "
                         f"could not be filed, because their text could not be "
                         f"read: {', '.join(one.unfiled)}")
            elif one.unnamed:
                said += (f", and none can be named among the findings it would "
                         f"have filed, because {one.unnamed}")
            if one.filed_elsewhere:
                said += (f", and these findings its attempt's verifications "
                         f"left were filed from another entry's record: "
                         f"{', '.join(one.filed_elsewhere)}")
            if not (one.unfiled or one.unnamed or one.filed_elsewhere):
                said += (", and no finding its attempt's verifications left "
                         "was lost with it, since a verdict dropped or a later "
                         "entry repaired each")
        if one.wordless:
            said += (f"{', so' if one.for_words else ', and'} the judgement "
                     f"log keeps the drop of {', '.join(one.wordless)} without "
                     f"the finding's own words")
        clauses.append(said)
    for one in left_out:
        entries = ", and ".join(
            f"{entry.said}, which {cost}" for entry, cost in one.costs)
        clauses.append(
            f"the {one.kind} {one.record} reads, and these entries were left "
            f"out of it, the entries beside them read as they would be "
            f"without them: {entries}")
    for one in decisions_left_out:
        entries = ", and ".join(
            f"{entry.said}, which "
            + ("cost " + ", ".join(f"{key}, which {cost}"
                                   for key, cost in costs)
               if costs else COST_NO_FINDING)
            for entry, costs in one.costs)
        clauses.append(
            f"the decisions record {one.record} reads, and these entries were "
            f"left out of it, every finding no entry left out cost being read "
            f"as the record says: {entries}")
    return f"{label}: " + "; ".join(clauses)


def _file_at_completion(run_dir: Path, target_root: Path, config: dict,
                        harness_root: Path, story_id: str, stages) -> None:
    """The body of the above, so the guard has one thing to guard."""
    label = f"filing at the completion of {story_id}"
    from story_coordinator import inspection_declaration

    artifact = inspection_declaration(stages or []).get("result")
    if not artifact:
        return
    # Every findings and held record of the run is read against the brief
    # schema filled from this target's own list of kinds, and never against
    # the harness's own where the target's cannot be loaded.
    read = _assemble(run_dir, artifact,
                     shape=brief_shape(target_root, config, harness_root))
    attempt = read.attempt
    dropped_why = read.dropped_why
    held_count = read.held_count
    remainder_count = read.remainder_count
    assembled = list(read.assembled)
    from_earlier = read.from_earlier
    suggestions = list(read.suggestions)
    refused = list(read.refused)

    # One named drop per finding a verdict dropped, under the reason of the
    # drop it took — judged not worth filing, or found wrong on the evidence —
    # and carrying the verdict's own words, so the line below says how many
    # were dropped, on which ground and why, rather than reporting a smaller
    # filing with nothing to account for the difference. They are drops of
    # this filing and not of the inspection that found them: the inspection
    # counted them among what it routed, and this is where they stopped.
    drops = [
        inspection.Drop(
            one.kind,
            f"{slug}: {one.words}" if one.words else slug,
        )
        for slug, one in dropped_why.items()
    ]
    # The checking stage's own findings the run left, filed through the same
    # call as a brief built from the classification the checking stage gave
    # each. One it judged not worth filing is dropped as the inspection's are,
    # and one left without a usable classification is dropped under a reason
    # of its own, named here and in the completion report, rather than filed
    # with judgements the coordinator made up.
    # Classified by `left_findings`, the classification the completion report
    # and the judgement log read, so which drop one of these took is read
    # through `dropped_findings` here as it is there, and one a drop named
    # above already covers is passed over here as it is there.
    if read.own:
        workflow = _run_workflow(run_dir, config)
        configured = harness_config.configured_workflow(config or {})
        vocabulary = _brief_vocabulary(
            harness_root,
            harness_config.brief_categories_file(target_root, config, harness_root),
        )
        for left in left_findings(read, vocabulary):
            if not left.own:
                continue
            if left.drop:
                drops.append(inspection.Drop(
                    left.drop,
                    f"{left.slug}: {left.words}" if left.words else left.slug,
                ))
                continue
            if left.problem:
                drops.append(inspection.Drop(
                    UNCLASSIFIED_OWN_FINDING, f"{left.slug}: {left.problem}"))
                continue
            # The run's workflow, except for a finding named only to be left:
            # the run's own may be one whose stages cannot do that work, so
            # it is filed under the one the configuration names, marked as
            # supplied.
            assembled.append(own_left_brief(
                left.entry, story_id,
                configured if named_only_to_be_left(left.finding) else workflow))
        assembled = _deduped(assembled)
    # A run whose whole remainder was dropped has nothing to assemble and
    # something to say, so the event is written on what there is to report
    # rather than on what there is to file. A run with neither returns having
    # written nothing, exactly as it did before.
    # Every record the reading could not read — the decisions records, and the
    # held and findings records with what each cost — and every entry it left
    # out of a held or findings record that reads, with what each cost, is
    # said once, in one line, here and not by the report or the judgement log
    # beside it, which read through the same reading; said before anything
    # can return, so a run with nothing left to file still says which records
    # it could not read. Printed before it is written to events.log, so a log
    # that cannot be written still leaves the terminal saying it. A run whose
    # records all read and leave nothing out says nothing here.
    if (read.unreadable or read.unread or read.left_out
            or read.decisions_left_out):
        said = unreadable_records_note(label, read.unreadable, read.unread,
                                       read.left_out, read.decisions_left_out)
        run_display.problem(said, file=sys.stderr)
        _note(run_dir, said)
    # A run whose only findings left could not be filed for want of their text
    # still writes its line, so the counts and the clause saying why reach it.
    if (not assembled and not drops and not read.unfiled
            and not read.already_fixed and not read.same_as):
        return

    # What every line below opens with, composed once so the two cannot
    # disagree about what was read. The attempt clause is omitted where the
    # current entry holds nothing — a run resumed past the stage that inspects
    # has only its earlier entries to file from — and the earlier-entry clause
    # where there were none, which is what keeps a run that was never
    # interrupted writing exactly the line it wrote before.
    head = (f"{label}: {held_count} held"
            f" and {remainder_count} left by the verdict")
    if attempt:
        head += f" on attempt {attempt}"
    # Named only where a verdict asked for a fix the run never started, so a
    # run that started every fix it was asked for writes exactly the line it
    # wrote before. These are sent on with the ones the verdict left; the
    # accounting event counted them as acted on, which is why they are not
    # among those.
    if read.never_started_count:
        head += (f"; {read.never_started_count} named for a fix the run never "
                 f"started")
    # The routed findings of the final attempt left because what the
    # verifications decided about them could not be read, one clause per
    # ground — the attempt's whole decisions record not reading, then an
    # entry of it being damaged — each counted off its mark, whatever has
    # since written over the record, and each named only where its count is
    # above zero, so a run that left no finding on either ground writes
    # exactly the line it wrote before. These are sent on with the ones the
    # verdict left, and not counted among them. Said through
    # `ground_clauses`, the one composition both accounting events say the
    # same counts through, so the three lines word each ground alike.
    head += ground_clauses(read.ground_counts)
    # Named only where the final attempt's findings record could not be read,
    # is missing while its decisions record names findings left, or reads and
    # left out the entries of findings its decisions record names left, so a
    # run whose records all read and leave nothing out writes exactly the line
    # it wrote before. The counts above still say what the verdict left; this
    # says how many of those the filing could not file because their text was
    # not at hand, worded to be true of both causes.
    if read.unfiled_count:
        head += (f"; {read.unfiled_count} of the findings left could not be "
                 f"filed, because their findings record could not be read "
                 f"or left their entry out")
    if from_earlier:
        head += f"; from earlier inspections of this run: {from_earlier}"
    # The verifier's two answers that settle a finding without filing it,
    # each named only where there is one, so a run that met neither writes
    # the line it wrote before.
    if read.already_fixed:
        head += (f"; said to be already fixed: "
                 f"{', '.join(read.already_fixed)}")
    if read.same_as:
        head += "; said to be the same as another: " + ", ".join(
            f"{slug} as {str((entry or {}).get(SAME_AS_FIELD) or '')}"
            for slug, entry in read.same_as.items())
    # Named only where the run left a finding of the checking stage's own, so
    # a run that left none writes exactly the line it wrote before.
    if read.own:
        head += (f"; {len(read.own)} raised by the checking stage itself and "
                 f"left by the run")
        named_only = [one["slug"] for one in read.own
                      if named_only_to_be_left(one.get("finding"))]
        if named_only:
            head += (f", {len(named_only)} of them named only to be listed or "
                     f"filed: {', '.join(named_only)}")

    bound, problem = inspection.bounds(config)
    if bound is None:
        # Unreachable while the inspection that held these resolved the same
        # bound, and handled anyway: nothing is filed on a bound the target got
        # wrong, and the record says so rather than obeying a default.
        line = f"{head}; 0 filed, {len(assembled) + len(drops)} dropped: {problem}"
        for reason, count in _drops_by_reason(drops).items():
            line += f"; {reason}: {count}"
        write_problem = _say(
            run_dir, line,
            kind=FILED_EVENT, filed=0, dropped=len(assembled) + len(drops))
        commit_record(run_dir, target_root, config, story_id,
                      FILED_COMMIT_SUBJECT, write_problem=write_problem)
        return

    scope = inspection.Scope(
        path="", kind=inspection.CHANGE,
        origin=ORIGIN.format(story_id=story_id), framing=PRE_STAGE_FRAMING,
    )
    # Through exactly the call every other producer files through — the same
    # floor, the same cap, the same named drop reasons and the same queue —
    # with the held findings first, since they were found first, and the
    # remainder after them.
    #
    # Before that call, every brief this filing was handed is put to the one
    # already-filed decision the inspections make, at the moment it files:
    # what every inspection of the run found and the run still holds, held
    # or left, whichever attempt, entry or pause found it, and the checking
    # stage's own leftovers alike. Most of
    # them were checked when the inspection that found them ran, but that
    # check can be hours old — days, for a run stopped and resumed — and the
    # checking stage's own were never checked at all. So one query is made, for
    # the paths of what this filing is about to file, and its answer is used
    # twice: for every key its items are filed under, which the briefs' keys
    # are compared with, and for the kind each item was filed under, which
    # gives a brief the keys of the other identities it may be filed under —
    # asked about here and carried to the filing command's search. It asks
    # nothing where it has nothing to file, and nothing where nothing answers a
    # query — and says so where it asked and got no answer, or one that did not
    # check every path.
    kinds_file = harness_config.brief_categories_file(
        target_root, config, harness_root)
    kinds = story_brief.kind_list(harness_root, kinds_file)
    answer = None
    if assembled:
        answer = inspection.ask_what_is_filed(
            sorted({path for one in assembled
                    for path in story_brief.bare_paths(one)}),
            config, target_root, harness_root,
        )
    reported = answer.items if answer is not None and answer.answered else ()
    known = inspection.by_every_key(reported)
    # The local queue, read once and immediately before the filing it
    # describes, for both its uses: the queue's half of the already-filed
    # check below, and the keys it held failed, so a brief this filing writes
    # over a terminal failure is marked from what the queue held before the
    # enqueue overwrote it. Read on every pass, including a resumed run's, and
    # guarded beside `local_index`'s own totality: a queue that cannot be read
    # costs those two and nothing else, and the note below says so.
    try:
        index = inspection.local_index(target_root, harness_root)
    except Exception as error:  # noqa: BLE001 - a read may not stop the filing
        index = inspection.LocalIndex(
            read=False, reason=str(error) or error.__class__.__name__)
    # Decided before the floor and the cap, so a brief already filed never
    # takes one of the cap's places and is never reported as beneath the floor
    # or past the cap. A brief whose keys cannot be worked out is passed on
    # unchecked, and the filing decides it as it always has; the briefs beside
    # it are checked as usual.
    already: list = []
    unfiled: list = []
    for one in assembled:
        try:
            keys = inspection.identity_keys(one, kinds, reported)
        except Exception:  # noqa: BLE001 - a check may not stop the filing
            unfiled.append(one)
            continue
        drop = inspection.already_filed(
            keys, known, index, inspection._describe(one, "a brief"),
            inspection._severity(one))
        if drop is None:
            unfiled.append(one)
        else:
            already.append(drop)
    filed, dropped = inspection.file_findings(
        target_root, [_Routed(one, scope) for one in unfiled],
        bound.max_findings,
        # The floor the bounds resolved, the one value this filing applies
        # and its line and record below state.
        min_severity=bound.min_severity,
        failed=index.failed,
        reported=reported, harness_root=harness_root,
        kinds_file=kinds_file,
    )
    # This filing reads the queue for both its uses, so a read that failed
    # costs both, and the note names both.
    note_unreadable_queue(run_dir, label, index, refile=True, dedupe=True)
    if answer is not None and not answer.answered:
        _problem_note(
            run_dir,
            f"{label}: the tracker could not be asked what is already filed: "
            f"{inspection.unchecked_said(answer)}; the tracker's half of the "
            f"already-filed check did not run, so a brief this filing filed "
            f"may already be filed; its briefs were asked about under their "
            f"own keys and the names their kinds are recorded as replacing "
            f"alone",
        )
    elif answer is not None and not answer.whole:
        _problem_note(
            run_dir,
            f"{label}: the tracker's half of the already-filed check ran in "
            f"part: {inspection.unchecked_said(answer)}; a brief this filing "
            f"filed about a path not checked may already be filed",
        )
    for said in story_brief.unaccounted_report(
            story_brief.unaccounted_kinds(reported, kinds), kinds):
        _problem_note(run_dir, f"{label}: {said}")
    # The already-filed drops and the verdict's own join the filing's, so the
    # line below counts and names all of them and a reader meets one account
    # of what did not reach the queue. The already-filed drops come first,
    # since they were decided before the floor and the cap; the verdict's come
    # after the filing's for the reason the remainder is ordered after the
    # held findings.
    dropped = already + list(dropped) + drops
    # A filed brief that named no area is said here, where the brief reached
    # the queue, on the terms `_report` says it: the suggestions travelled with
    # the held findings for exactly this line, and so did the suggestions the
    # pre-stage reader refused — as drops under UNUSABLE_SUGGESTION, which the
    # area gate reads as evidence of a vocabulary exactly as the inspection's
    # own gate did. Both are assembled over the same entries the findings came
    # from, so a recovered brief is reported with the suggestion the entry
    # that found it wrote, and a run whose current entry holds nothing at all
    # is still reported from the entries it recovered. This report serves the
    # gate alone: the line below counts the filing's own drops, because the
    # refused suggestions were already counted on the inspection's line and
    # would be counted twice here.
    report = inspection.Report(
        filed=tuple(filed),
        dropped=tuple(dropped) + tuple(refused),
        min_severity=bound.min_severity,
        area_suggestions=tuple(suggestions),
    )
    # The notes about individual filed briefs, written here where the brief
    # reached the queue by the one function `_report` calls too, so each is
    # worded on the same terms whichever route filed it. A supplied workflow's
    # mark travelled with the finding through the artifact it was held in, and
    # a brief's refile mark is read off the queue read above, which is why a
    # brief filed at the run's completion is marked exactly as one filed
    # straight from an invocation is.
    note_filed_briefs(run_dir, label, report)

    line = f"{head}; {len(filed)} filed as briefs, {len(dropped)} dropped"
    for reason, count in _drops_by_reason(dropped).items():
        line += f"; {reason}: {count}"
    # The floor this filing applied, stated wherever one was resolved,
    # including where it excluded nothing, in the wording the inspection's
    # summary line uses; and carried onto the record beside it.
    line += floor_clause(bound.min_severity)
    write_problem = _say(run_dir, line, kind=FILED_EVENT, filed=len(filed),
                         dropped=len(dropped), min_severity=bound.min_severity)
    # The record reaches the tracked cross-run log after the completion
    # commit, so it is committed the way the post-story inspection commits
    # its own: by name, and under a subject of its own.
    commit_record(run_dir, target_root, config, story_id,
                  FILED_COMMIT_SUBJECT, write_problem=write_problem)



# --------------------------------------------------------------------------
# The account a completed run's report carries
# --------------------------------------------------------------------------
#
# A run examines what it has just built, repairs some of what it finds, sends
# some of it to the backlog, discards a little as too small to be worth
# anyone's time, and — where a pass allowance was already spent — abandons the
# rest. The report a developer reads said none of that: they learned about it
# later, from the backlog, without the run's side of the story.
#
# The account is derived here rather than in the coordinator, and from the
# artifacts the run directory already holds rather than from a second split of
# the findings: it reads the same attempts and the same earlier entries the
# filing at completion reads, through the one `_assemble` both go through, so
# the report and the filing cannot disagree about what is being sent on. It is
# a report and never a decision — nothing here files, drops, routes or refuses
# anything, and the coordinator renders what it returns.
#
# The account also carries every decision the run made on the developer's
# behalf where its approved plan left a choice open — the choices most worth a
# reviewer's attention, because nobody approved them. They are read off the
# run's own structured history, which accounts for the whole run across
# retries and resumed entries, through the projection the decision log is
# written by: the log's declaration is located by the fields only a decision
# record carries, and each entry is put through `history_record` against it.
# So the report names exactly the records the log holds, by one rule, without
# this module naming the log's file or spelling an event kind. Every decision
# is shown whatever the workflow declares, ordered costliest to get wrong
# first, then least sure, then as made — decided in `riskiest_first` alone.


@dataclass(frozen=True)
class AccountedFinding:
    """One finding in the account, named by the slug it is filed under.

    The slug rather than the title, because the slug is what a brief is filed
    under and so what a developer can find the item by; the title is prose the
    Inspector may word differently between two readings of one defect.

    `ground` is what the accounting recorded about why the finding was left —
    the latest declining verdict's own words where its `declined_findings`
    gave them, the abandonment's where a spent allowance refused the pass,
    `NOT_STARTED_GROUND` where a check asked for its fix and the run never
    started it, `UNREADABLE_DECISIONS_GROUND` where its attempt's decisions
    record could not be read, `DAMAGED_DECISION_GROUND` where an entry of
    that record that could have been part of its decision was damaged, and
    empty where none of those did. `beside_the_change` is a finding the inspection made about a
    file beside the change rather than one routed to the story that no
    verdict decided: it carries no ground, and the report says so rather than
    reporting an absent one as a verdict that said nothing; one a verdict
    decided is not marked so, and carries its ground. `unreadable` names
    the optional fields the verdict's decline carried and could not be read —
    a drop asked for that drops nothing, or a restatement left unused — so the
    report can say a finding filed after an unreadable drop was meant to be
    dropped.
    """

    slug: str
    ground: str = ""
    beside_the_change: bool = False
    unreadable: tuple = ()
    #: The finding the verifier said this one is the same as, where it said
    #: so; the report names it beside that finding.
    same_as: str = ""


@dataclass(frozen=True)
class AccountedDecision:
    """One decision a run made on the developer's behalf, as the decision log
    holds it, with every rejection a later verification made of it.

    The fields are the record's own: `finding` is the location of the
    repairable finding the decision was made for, and the rest are the
    decision's question, answer, cited source, rationale, blast radius and
    confidence. `rejections` holds the reason of each rejection record paired
    with this decision — paired with the latest decision recorded before it
    for the same finding and question — and is empty for a decision no
    verification rejected. A reason may itself be empty, which is why being
    rejected is read off the tuple rather than off any one reason. A decision
    a verification rejected stays in the account in its place, because its
    change can still be on the branch and a reviewer needs to see it.

    `rests_on_story_code` is the decision's mark where it rests on code the
    story's own branch added rather than on an existing source — the mark's
    own words, empty for a decision citing a source — and `checkpoint` and
    `repair_commit` are the commit the coordinator made of the tree before the
    repair pass was entered and the commit holding the repair. All three are
    empty for a decision citing a source, whose record carries none of them.
    """

    finding: str = ""
    question: str = ""
    answer: str = ""
    source: str = ""
    rationale: str = ""
    blast_radius: str = ""
    confidence: str = ""
    rejections: tuple = ()
    rests_on_story_code: str = ""
    checkpoint: str = ""
    repair_commit: str = ""


@dataclass(frozen=True)
class FindingsAccount:
    """What became of every problem a completed run found in its own work, and
    every decision it made on the developer's behalf.

    The dispositions are disjoint by construction, so a finding is named once:
    `repaired` is what the run's own verdicts acted on and the run started a
    fix for — the checking stage's own findings among them — `to_the_backlog`
    is what is being sent on, `discarded` is what a verdict judged not worth
    filing, `wrong` is what a verdict dropped as wrong on the evidence, each
    carrying that evidence as its ground, `abandoned` is what a spent pass
    allowance left no pass to run for, and `unclassified` is a finding of the
    checking stage's own the run left without a classification a brief can be
    filed from, so it was left unfixed and nothing can be filed for it — each
    carrying, as its ground, what is wrong with the classification and why the
    run left it.
    `decisions` is every decision the run recorded, each an
    `AccountedDecision`, already in the order the report gives them; a
    decided finding is still named under the disposition it reached, so a
    decision is accounted beside the findings rather than as one of them.
    `inspected` is whether the loaded workflow declares an inspection at all.
    A run under one that does not still carries its decisions, so the account
    has nothing to render only where the workflow declares no inspection and
    the run recorded no decision — and then the report is what it was before
    this existed. `problem` is why the account could not be derived, and an
    account carrying one carries nothing else: the report says that in place
    of the account, and the run completes.

    `judged` is whether the run leaves at least one finding the judgement log
    gets a record for — read off `judgement_records`, the one deciding which
    findings get one — so the report speaks of that log only where the run
    appends to it: a run that repaired everything it was asked about, or left
    only findings about files beside the change, appends nothing there.

    `unfiled` is each routed finding the run left to be filed — declined by a
    verification, or abandoned by a spent pass allowance — that the filing
    could not file, because its text was not at hand — its attempt's findings
    record could not be read, or the reading left its entry out of that
    record — each carrying the ground the accounting recorded: the
    verification's reason, or the coordinator's words for the abandonment. It
    is disjoint from the other dispositions: such a finding is not among the
    findings sent to the backlog, nor among the abandoned ones the report says
    were sent there with the rest. The account says nothing of which records
    could not be read — the filing at completion says that.

    Every field defaults to empty, so an account constructed without
    decisions means exactly what it meant before they were carried.
    """

    inspected: bool = False
    problem: str = ""
    repaired: tuple = ()
    to_the_backlog: tuple = ()
    discarded: tuple = ()
    abandoned: tuple = ()
    decisions: tuple = ()
    unclassified: tuple = ()
    wrong: tuple = ()
    judged: bool = False
    unfiled: tuple = ()
    #: Each finding the verifier said is the same problem as another, named
    #: beside the finding it is the same as, with the verifier's words.
    merged: tuple = ()


def _ground_of(entry) -> str:
    """The ground one accounting `declined` entry recorded, as the account in
    the completion report reads it, or "" for none.

    `_recorded_ground` is the one reading; this is the account's own door to
    it, so a fault met while the account is derived costs the account and
    never the filing or the judgement log, which read it through the other.
    """
    return _recorded_ground(entry)


def _recorded_ground(entry) -> str:
    """The ground one accounting `declined` entry recorded, or "" for none.

    The abandonment's own words first, because a finding a spent allowance
    abandoned was asked to be fixed rather than declined and the words the
    coordinator recorded are what say so; the verdict's reason otherwise.
    """
    if not isinstance(entry, dict):
        return ""
    for key in ("abandoned_because", "reason"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


#: The field a rejection record carries and a decision record does not. The
#: decision log's declaration tells the two apart by their fields, since the
#: kind is not projected, and this is the one field that says which a record
#: is.
REJECTION_FIELD = "rejection"

#: The field a decision resting on the story's own code carries on its record,
#: and a decision citing an existing source does not. Spelled as the verdict
#: spells the mark, so the record and the verdict name it alike.
STORY_CODE_FIELD = "rests_on_story_code"

#: The two fields the order is decided by, read off the decision log's
#: declaration for the vocabulary each is declared in.
BLAST_RADIUS_FIELD = "blast_radius"
CONFIDENCE_FIELD = "confidence"


def riskiest_first(decisions, blast_radii, confidences) -> tuple:
    """`decisions` in the order a reviewer should read them.

    Costliest to get wrong first, by blast radius; among decisions equally
    costly, least sure first, by confidence; among decisions equal on both,
    the order they were made in, which is the order `decisions` is given in.
    Blast radius leads because confidence is a poor proxy for correctness: a
    run's own sureness orders decisions of equal cost and never outranks the
    cost of being wrong, so a costly decision the run was sure of is read
    before a moderately costly one it was unsure of.

    `blast_radii` and `confidences` are the vocabularies the two levels are
    declared in, lowest first — read off the declaration rather than spelled
    here. A level outside its vocabulary is ordered as the riskiest — above
    the costliest blast radius, below the least sure confidence — so it is
    read first rather than dropped.

    This is the one function the order is decided in. The assistant's prompt
    states the same rule in words, because an agent reading the committed log
    has nothing to call.
    """
    blast_radii = list(blast_radii or ())
    confidences = list(confidences or ())

    def costliest(level) -> int:
        return -(blast_radii.index(level) if level in blast_radii
                 else len(blast_radii))

    def least_sure(level) -> int:
        return confidences.index(level) if level in confidences else -1

    ranked = sorted(
        enumerate(decisions),
        key=lambda made: (costliest(made[1].blast_radius),
                          least_sure(made[1].confidence),
                          made[0]),
    )
    return tuple(decision for _, decision in ranked)


def _recorded_text(value) -> str:
    """One field of a projected record as text: the empty string where the
    record carried nothing.
    """
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def decisions_recorded(run_dir: Path) -> tuple:
    """Every decision this run recorded, with each rejection paired to the
    decision it rejected, in the order a reviewer should read them.

    Read off the run's own structured history, which accounts for the whole
    run across retries and resumed entries, through the projection the
    decision log is written by. The log's declaration is located by the
    fields only a decision record carries, and each entry is put through
    `history_record` against it with the run directory's name as the story id
    — so what comes back is exactly a line the decision log holds for this
    run, selected by the rule that log was written by. A record carrying a
    rejection is a rejection; every other record is a decision, and a decision
    whose record carries the mark that it rests on the story's own code is
    read with that mark and its checkpoint and repair commits, so the report
    can tell it apart from a decision citing a source.

    A rejection is paired with the latest decision recorded before it whose
    finding and question it carries, so a finding decided twice — its first
    decision rejected, a second made on a later pass — appears twice, each
    with its own rejection or none. A rejection pairing with no decision,
    which a run does not write, is kept as an entry of its own carrying the
    finding, the question and the rejection, so no record the log holds goes
    unnamed.

    A declaration set carrying no decision log yields no decisions. Anything
    that cannot be read raises, for the account's guard to turn into its
    `problem`.
    """
    from story_coordinator import (
        decision_log_name,
        history_log_declarations,
        history_record,
        load_history,
    )

    declarations = history_log_declarations()
    log = decision_log_name(declarations)
    if log is None:
        return ()
    declaration = declarations[log]
    history = load_history(run_dir)
    made: list[dict] = []
    for position, entry in enumerate(history):
        record = history_record(entry, history[: position + 1], run_dir.name,
                                declaration)
        if record is None:
            continue
        finding = _recorded_text(record.get("finding"))
        question = _recorded_text(record.get("question"))
        if REJECTION_FIELD in record:
            reason = _recorded_text(record.get(REJECTION_FIELD))
            paired = next(
                (one for one in reversed(made)
                 if one["decided"] and one["finding"] == finding
                 and one["question"] == question),
                None,
            )
            if paired is None:
                made.append({"decided": False, "finding": finding,
                             "question": question, "record": record,
                             "rejections": [reason]})
            else:
                paired["rejections"].append(reason)
            continue
        made.append({"decided": True, "finding": finding, "question": question,
                     "record": record, "rejections": []})
    decisions = [
        AccountedDecision(
            finding=one["finding"],
            question=one["question"],
            answer=_recorded_text(one["record"].get("answer")),
            source=_recorded_text(one["record"].get("source")),
            rationale=_recorded_text(one["record"].get("rationale")),
            blast_radius=_recorded_text(one["record"].get(BLAST_RADIUS_FIELD)),
            confidence=_recorded_text(one["record"].get(CONFIDENCE_FIELD)),
            rejections=tuple(one["rejections"]),
            rests_on_story_code=_recorded_text(
                one["record"].get(STORY_CODE_FIELD)),
            checkpoint=_recorded_text(one["record"].get("checkpoint")),
            repair_commit=_recorded_text(one["record"].get("repair_commit")),
        )
        for one in made
    ]
    fields = declaration.get("properties", {})
    return riskiest_first(
        decisions,
        fields.get(BLAST_RADIUS_FIELD, {}).get("enum", ()),
        fields.get(CONFIDENCE_FIELD, {}).get("enum", ()),
    )


def _drop_as_listed(left) -> str:
    """What the report says of one dropped finding: the verdict's own words
    for the drop, and, of a finding named only to be left, the finding's words
    ahead of them. The report is where such a finding is listed and nothing
    else of the run showed it to anyone, so a slug and a reason alone would not
    say what was found.
    """
    if not named_only_to_be_left(left.finding):
        return left.words
    found = " ".join(str(left.finding.get(RAISED_FIELD) or "").split())
    return f"{found} — {left.words}" if left.words else found


def account_for_the_report(run_dir: Path, stages, *,
                           target_root: Path | None = None,
                           config: dict | None = None) -> FindingsAccount:
    """What became of every finding this run made, and every decision it made
    on the developer's behalf, for its completion report.

    `target_root` and `config` are the run's own tree and configuration, so a
    finding of the checking stage's own is classified against the target's
    list of brief kinds, as the filing beside it classifies it. Supplying
    neither classifies it against the harness's own list.

    Read off the artifacts the run directory already holds — each attempt's
    findings record, its accounting record and its held record, each through
    its one reading — through the one assembly the filing at completion
    reads, so the two agree about what is being sent on by construction
    rather than by inspection. A routed finding the run left to be filed —
    declined, or abandoned by a spent pass allowance — that the filing could
    not file, because its text was not at hand — its attempt's findings
    record is missing or cannot be read, or the reading left its entry out of
    that record — is put under `unfiled` with the ground the accounting
    recorded, and never among the findings sent to the backlog; the account
    says nothing of which records could not be read or which entries were
    left out, which the filing at completion says once. Nothing is
    re-derived here: which findings were routed, which the verdict acted on,
    which it declined and on what ground, which it judged not worth filing,
    which a spent allowance abandoned and which fixes the run started were
    each decided when they happened and recorded then.

    The dispositions are disjoint: a finding being sent on, discarded,
    abandoned or left unclassified is not also named as repaired, even where
    an earlier attempt's verdict did act on it and a later attempt's
    inspection found it again — what the report says of a finding is where it
    ended up. The checking stage's own fixed findings are named among the
    repaired by their own keys, and a finding of its own the run left without
    a usable classification is put under `unclassified` with
    `own_classification_problem`'s answer and why the run left it, rather
    than among the discarded: nobody judged it not worth filing.

    The decisions are read by `decisions_recorded`, already ordered, before
    anything else and whatever the workflow declares: a workflow declaring no
    inspection returns an account saying so and carrying the run's decisions,
    which the coordinator renders as no section at all only where there are
    none. Every failure — the reading of the decisions included — is caught
    and returned as `problem`: the completion report is a required artifact
    of every completed run, so nothing here may stop it being written.
    """
    # True until the workflow has been asked, so a failure before that point
    # reports as the account always reported a failure.
    inspected = True
    try:
        from story_coordinator import inspection_declaration

        artifact = inspection_declaration(stages or []).get("result")
        inspected = bool(artifact)
        decisions = decisions_recorded(run_dir)
        if not artifact:
            return FindingsAccount(decisions=decisions)
        # Read against the brief schema filled from the target's own list of
        # kinds, as the filing reads it, so the report names what the filing
        # files and nothing the reading left out as sent to the backlog.
        read = _assemble(run_dir, artifact,
                         shape=brief_shape(target_root, config))
        # Each finding the run left, under the disposition matching the
        # judgement `left_findings` decided for it — the classification the
        # judgement log reads too, so the report and the log cannot disagree
        # about which way a finding went. A finding being sent on carries the
        # ground the accounting recorded, or none where it is about a file
        # beside the change and no verdict decided it; a dropped one
        # carries the verdict's own words for its drop, behind the finding's
        # own where it was named only to be left; one of the checking
        # stage's own left without a usable classification is named in a
        # clause of its own, because it was judged by nobody and nothing can
        # be filed for it.
        kinds_file = (
            harness_config.brief_categories_file(target_root, config or {})
            if target_root is not None else None
        )
        vocabulary = _brief_vocabulary(kinds_file=kinds_file) if read.own else {}
        sent: list = []
        abandoned: list = []
        discarded = []
        wrong: list = []
        unclassified: list = []
        unfiled: list = []
        merged: list = []
        fixed_words: dict = {}
        for left in left_findings(read, vocabulary):
            if left.judgement == SAID_ALREADY_FIXED:
                # Named among the repaired, with the verifier's words.
                fixed_words[left.slug] = left.words
                continue
            if left.same_as:
                merged.append(AccountedFinding(slug=left.slug, ground=left.words,
                                               same_as=left.same_as))
                continue
            if left.unfiled:
                # A finding the run left to be filed — declined, or abandoned
                # by a spent pass allowance — that the filing could not file,
                # because its findings record could not be read or the
                # reading left its entry out: named in a sentence of
                # its own with the ground the accounting recorded, and never
                # among the findings sent to the backlog, whichever way the
                # judgement log records it.
                unfiled.append(AccountedFinding(
                    slug=left.slug, ground=_ground_of(left.entry)))
                continue
            if left.drop:
                (wrong if left.judgement == DROPPED_WRONG else discarded).append(
                    AccountedFinding(slug=left.slug, ground=_drop_as_listed(left)))
                continue
            if left.problem:
                ground = _ground_of(left.entry)
                unclassified.append(AccountedFinding(
                    slug=left.slug,
                    ground=(f"{left.problem}; the run left it because "
                            f"{ground or 'of no ground recorded'}"),
                    # A finding named only to be left may have asked for a
                    # drop in place of a classification, so that is said here
                    # too where it could not be read.
                    unreadable=(
                        tuple((left.entry or {}).get("unreadable") or ())
                        if named_only_to_be_left(left.finding) else ()),
                ))
                continue
            beside = not left.judgement
            (abandoned if left.judgement == ABANDONED_AND_LEFT_TO_BE_FILED
             else sent).append(AccountedFinding(
                slug=left.slug,
                ground="" if beside else _ground_of(left.entry),
                beside_the_change=beside,
                unreadable=() if beside else tuple(
                    (left.entry or {}).get("unreadable") or ()),
            ))
        discarded = tuple(discarded)
        # What the run repaired is what some verdict of it acted on and the
        # run started a fix for — the routed slugs and the checking stage's
        # own keys alike — less whatever ended up somewhere else: a finding
        # acted on by one attempt's verdict and found again by a later
        # attempt's inspection is going to the backlog, and naming it under
        # both would account for one finding twice.
        elsewhere = ({one.slug for one in sent}
                     | {one.slug for one in abandoned}
                     | {one.slug for one in discarded}
                     | {one.slug for one in wrong}
                     | {one.slug for one in unclassified}
                     | {one.slug for one in unfiled})
        elsewhere |= {one.slug for one in merged}
        repaired = tuple(
            AccountedFinding(slug=slug, ground=(
                f"already fixed: {fixed_words[slug]}"
                if slug in fixed_words else ""))
            for slug in sorted(read.repaired - elsewhere) if slug
        )
        return FindingsAccount(
            inspected=True,
            repaired=repaired,
            to_the_backlog=tuple(sent),
            discarded=discarded,
            abandoned=tuple(abandoned),
            decisions=decisions,
            unclassified=tuple(unclassified),
            wrong=tuple(wrong),
            judged=bool(judgement_records(read, vocabulary)),
            unfiled=tuple(unfiled),
            merged=tuple(merged),
        )
    except Exception as error:  # noqa: BLE001 - the report must still be written
        return FindingsAccount(
            inspected=inspected,
            problem=str(error) or error.__class__.__name__,
        )


# --------------------------------------------------------------------------
# The judgement log
# --------------------------------------------------------------------------
#
# What a verification made of each finding the run left — which way it went,
# in the verification's own words, with any restatement — is decided in the
# accounting, and the accounting lives in the run directory, which is deleted
# when the story is cleaned up. So at completion one record per left finding
# is appended through the coordinator's shared append, under an event kind the
# cross-run history declaration routes to the judgement log, and the
# completion commit carries it. It is a record, never a decision: nothing reads
# it back to route, and a record that cannot be written is said and the run
# completes. It is read through `_assemble`, so it names exactly the findings
# the filing and the report do.

#: The event kind of one record of what a verification made of a finding the
#: run left. The judgement log's declaration names it, and no other log does.
JUDGEMENT_EVENT = "finding-judged"

#: Which way a verification decided a left finding, as its record says. A
#: record states the verification's decision and never the filing's outcome:
#: the records are appended before the completion commit and the filing runs
#: after it, and the filing can still drop a left finding — beneath the
#: severity floor, past the brief cap, or as already filed — which it names
#: in the run's own events.log and the inspection log's filing record.
LEFT_TO_BE_FILED = "left_to_be_filed"
ABANDONED_AND_LEFT_TO_BE_FILED = "abandoned_and_left_to_be_filed"
DROPPED_NOT_WORTH = "dropped_as_not_worth_filing"
DROPPED_WRONG = "dropped_as_wrong_on_the_evidence"
LEFT_UNCLASSIFIED = "left_unclassified"
SAID_ALREADY_FIXED = "said_to_be_already_fixed"
SAID_SAME_AS_ANOTHER = "said_to_be_the_same_as_another"

#: Every value a record's judgement may take, stated once here; any prose
#: that lists them is held to this.
JUDGEMENTS = (LEFT_TO_BE_FILED, ABANDONED_AND_LEFT_TO_BE_FILED,
              DROPPED_NOT_WORTH, DROPPED_WRONG, LEFT_UNCLASSIFIED,
              SAID_ALREADY_FIXED, SAID_SAME_AS_ANOTHER)

#: The judgement each drop reason is recorded under.
_DROP_JUDGEMENTS = {DROP_FIELDS[NOT_WORTH_FIELD]: DROPPED_NOT_WORTH,
                    DROP_FIELDS[WRONG_FIELD]: DROPPED_WRONG}

#: The words a record carries where the verification gave none.
NO_WORDS = "the verification recorded no reason"


def _drop_words(words: str, entry) -> str:
    """A drop's own words, with the reason the decline gave beside them where
    it says something else, or that none were given.
    """
    reason = _recorded_ground(entry).strip()
    words = (words or "").strip()
    if words and reason and reason != words:
        return f"{words} (the decline's reason: {reason})"
    return words or reason or NO_WORDS


@dataclass(frozen=True)
class _Left:
    """One finding the run left, classified once.

    `judgement` is which way the verifications decided it — one of
    `JUDGEMENTS` — or "" for a finding about a file beside the change that no
    verdict decided, which carries no ground. `entry` is the accounting's left entry the
    judgement was read from: the routed finding's declined entry, or the
    checking stage's own left entry. `finding` is the finding as written,
    where one is at hand. `drop` is the drop reason a dropped finding is named
    under and `words` the verdict's own words for that drop; `problem` is why
    a finding of the checking stage's own can be filed from no classification.
    """

    slug: str
    judgement: str
    entry: dict | None = None
    finding: dict | None = None
    drop: str = ""
    words: str = ""
    problem: str = ""
    own: bool = False
    unfiled: bool = False
    #: The slug of the finding the verifier said this one is the same as,
    #: where it said so.
    same_as: str = ""


def _same_as_words(other: str, entry) -> str:
    """What the verifier said of a finding it merged into another: the other
    finding, and the reason the entry gave where it gave one.
    """
    reason = _recorded_ground(entry).strip()
    said = f"the same problem as {other}"
    return f"{said}: {reason}" if reason else said


def left_findings(read: _Assembly, vocabulary: dict) -> tuple:
    """Every finding one `_assemble` reading says the run left, classified
    once, for the filing at completion, the completion report and the
    judgement log alike.

    In the order those three have always named them: the findings being sent
    on — the inspection's, those about a file beside the change included —
    then the inspection's findings a verdict dropped, then the checking
    stage's own leftovers, the ones a verdict dropped among them, each
    classified by its drop. One slug is one finding of the run, so no slug
    is among both the inspection's drops and the checking stage's own
    leftovers: the latest word on it decides which. After them
    come the routed findings the filing could not file for want of their
    text — their findings record could not be read, or the reading left
    their entry out — each `unfiled`, judged as the verifications decided —
    left to be filed, or abandoned and left to be filed where a spent pass
    allowance abandoned it, by the rule the findings being sent on are judged
    by — with the accounting's entry and no finding as written; a run whose
    records all read and leave nothing out has none, and is classified
    exactly as before. A finding a damaged entry of a decisions record cost
    is left to be filed like any other, its entry carrying
    `DAMAGED_DECISION_GROUND`, since the reading answers the record with it
    left. Which drop a
    finding took, and the words for it, are read through `dropped_findings`
    for both kinds of finding, so no reader decides a drop's kind or words for
    itself. `vocabulary` is the list of brief kinds a finding of the checking
    stage's own is classified against, and is consulted only for those.
    """
    lefts: list = []
    for one in read.assembled:
        slug = _slug_of(one)
        # One about another file no verdict said anything of carries no
        # ground; one a verdict decided is judged as a routed one is.
        if slug in read.beside_the_change and slug not in read.grounds:
            lefts.append(_Left(slug, ""))
            continue
        lefts.append(_Left(
            slug,
            ABANDONED_AND_LEFT_TO_BE_FILED if slug in read.abandoned
            else LEFT_TO_BE_FILED,
            entry=read.grounds.get(slug),
            finding=read.as_written.get(slug)))
    for slug, dropped in read.dropped_why.items():
        lefts.append(_Left(
            slug, _DROP_JUDGEMENTS[dropped.kind],
            entry=dropped.entry or read.grounds.get(slug),
            finding=dropped.finding or read.as_written.get(slug),
            drop=dropped.kind, words=dropped.words))
    own_drops = {one.slug: one for one in dropped_findings(read.own)}
    for own in read.own:
        slug = own["slug"]
        finding = own.get("finding")
        finding = finding if isinstance(finding, dict) else None
        dropped = own_drops.get(slug)
        if dropped is not None:
            lefts.append(_Left(slug, _DROP_JUDGEMENTS[dropped.kind], entry=own,
                               finding=finding, drop=dropped.kind,
                               words=dropped.words, own=True))
            continue
        problem = own_classification_problem(own, vocabulary)
        if problem:
            lefts.append(_Left(slug, LEFT_UNCLASSIFIED, entry=own,
                               finding=finding, problem=problem, own=True))
            continue
        lefts.append(_Left(
            slug,
            ABANDONED_AND_LEFT_TO_BE_FILED if own.get("abandoned")
            else LEFT_TO_BE_FILED,
            entry=own, finding=finding, own=True))
    for slug, entry in read.unfiled:
        # Judged as the readable path judges the same finding: a spent pass
        # allowance's abandonment is read off the decisions record, which can
        # be read where the findings record holding the finding's text cannot.
        lefts.append(_Left(
            slug,
            ABANDONED_AND_LEFT_TO_BE_FILED if slug in read.abandoned
            else LEFT_TO_BE_FILED,
            entry=entry, unfiled=True))
    # The verifier's two answers that settle a finding without filing it,
    # each kept as written with its words, as a drop is.
    for slug, entry in read.already_fixed.items():
        lefts.append(_Left(
            slug, SAID_ALREADY_FIXED, entry=entry,
            finding=read.as_written.get(slug),
            words=str((entry or {}).get(ALREADY_FIXED_FIELD) or "")))
    for slug, entry in read.same_as.items():
        other = str((entry or {}).get(SAME_AS_FIELD) or "")
        lefts.append(_Left(
            slug, SAID_SAME_AS_ANOTHER, entry=entry,
            finding=read.as_written.get(slug),
            words=_same_as_words(other, entry), same_as=other))
    return tuple(lefts)


def judgement_records(read: _Assembly, vocabulary: dict) -> list:
    """One record per finding the run's verifications left, whatever became of
    it, read off one `_assemble` reading through `left_findings` — the
    classification the completion report reads too, so the two cannot
    disagree about which way a finding went.

    Each carries the finding's slug, which way the verifications decided it,
    their words or that none were given, any restatement and — wherever
    nothing else will hold it — the finding as written: a finding dropped
    either way, one of the checking stage's own left without a classification
    a brief can be filed from, and one whose words a restatement replaced. A
    routed finding the filing could not file for want of its text has a record
    too, with the verification's decision and words and no finding as written,
    since the text was what was not at hand — its findings record could not
    be read, or the reading left its entry out; so is a drop whose finding
    was to be read from such a record. A finding a damaged entry of a
    decisions record cost carries `DAMAGED_DECISION_GROUND` as its words, the
    ground the reading recorded for it. A finding about a file beside
    the change that no verdict decided carries no ground and has no record;
    one a verdict decided has one, as a routed finding does. Total over what
    it reads: it decides nothing and raises on nothing it could have been
    handed by the accounting.
    """
    records: list = []
    for left in left_findings(read, vocabulary):
        if not left.judgement or not left.slug:
            continue
        if not (left.own or left.drop or left.unfiled or left.same_as
                or left.judgement == SAID_ALREADY_FIXED
                or left.slug in read.as_written):
            continue
        settled = left.judgement in (SAID_ALREADY_FIXED, SAID_SAME_AS_ANOTHER)
        if left.drop:
            words = _drop_words(left.words, left.entry)
        elif settled:
            words = (_drop_words(left.words, left.entry)
                     if left.judgement == SAID_ALREADY_FIXED else left.words)
        elif left.problem:
            words = f"{_recorded_ground(left.entry) or NO_WORDS}; {left.problem}"
        else:
            words = _recorded_ground(left.entry)
        restatement = _restated(left.entry)
        one = {"slug": left.slug, "judgement": left.judgement,
               "judgement_words": words or NO_WORDS}
        if restatement is not None:
            one["restatement"] = restatement
        keep = (bool(left.drop or left.problem or settled)
                or restatement is not None)
        if keep and isinstance(left.finding, dict):
            one["finding_as_written"] = left.finding
        records.append(one)
    return records


def _keep_judgement(run_dir: Path, one: dict) -> str:
    """Append one judgement record through the coordinator's shared append,
    answering "" where it returned and the exception's text where it raised.

    The append writes events.log first and the cross-run log last, so a
    history log that cannot be written still leaves the line in events.log.
    Imported inside the body and guarded for the reasons `_say` is.
    """
    try:
        from story_coordinator import append_event

        append_event(
            Path(run_dir),
            f"judgement kept for {one['slug']}: {one['judgement']}; "
            f"{one['judgement_words']}",
            kind=JUDGEMENT_EVENT,
            slug=one["slug"],
            judgement=one["judgement"],
            judgement_words=one["judgement_words"],
            restatement=one.get("restatement"),
            finding_as_written=one.get("finding_as_written"),
        )
    except Exception as error:  # noqa: BLE001 - recording may not become the failure
        return str(error) or error.__class__.__name__
    return ""


# The same guarantee once more, for the caller in `_complete` that runs after
# the staging question is answered and before the story-completed entry, so
# the completion commit carries what it writes. It returns nothing, raises on
# no path, and declares no parameter by which a caller could be told to stop:
# a record that cannot be written is said on stderr and in events.log, and the
# completion goes on exactly as it would have.
def keep_judgements(run_dir: Path, stages, *, target_root: Path | None = None,
                    config: dict | None = None) -> None:
    """Append to the judgement log one record per finding this run's
    verifications left, read through `_assemble` — the reading the filing and
    the report take — so a verification's judgement outlives the run
    directory. A run whose workflow declares no inspection, or whose
    verifications left no finding, writes nothing and leaves events.log as it
    was. `target_root` and `config` classify a finding of the checking stage's
    own against the target's list of brief kinds, as the report does.
    """
    try:
        from story_coordinator import inspection_declaration

        artifact = inspection_declaration(stages or []).get("result")
        if not artifact:
            return
        # Read against the brief schema filled from the target's own list of
        # kinds, as the filing and the report read it.
        read = _assemble(run_dir, artifact,
                         shape=brief_shape(target_root, config))
        kinds_file = (
            harness_config.brief_categories_file(target_root, config or {})
            if target_root is not None else None
        )
        vocabulary = _brief_vocabulary(kinds_file=kinds_file) if read.own else {}
        problems = [problem for problem in (
            _keep_judgement(run_dir, one)
            for one in judgement_records(read, vocabulary)) if problem]
        if problems:
            _not_kept(run_dir, problems[0])
    except Exception as error:  # noqa: BLE001 - the completion must go on
        _not_kept(run_dir, str(error) or error.__class__.__name__)


def _not_kept(run_dir: Path, problem: str) -> None:
    """Say on stderr and in events.log that the judgement records were not
    kept, and why; the run completes either way.
    """
    run_display.problem(f"the verification's judgements were not kept in the judgement "
                        f"log: {problem}", file=sys.stderr)
    _note(run_dir,
          f"the verification's judgements of the findings this run left were "
          f"not kept in the judgement log: {problem}; the lines above, where "
          f"there are any, say what each judgement was")
