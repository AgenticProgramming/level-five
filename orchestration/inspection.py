"""Reading a target's own code and writing story briefs for what is wrong with it.

The harness has never had a mechanism that looks at a target's code and says
what is wrong with it: every story it has run began with a human noticing
something. This module is the deterministic half of the one that does — scope
resolution, the filed query and what is dropped by it, the identity a brief is
filed under, the cap, the drop report, and the one enqueue call. The judgement
half is `prompts/inspector.md`, and the model is reached only through
`orchestration/agent_runner.py`, which is injected here so the suite drives a
fake one.

**A brief is not a story artifact and nothing executes one.** It is a
pre-planning artifact carrying intent, evidence and a severity; it is not an
approved plan and never becomes one on its own. A human plans it into a story
artifact through l5-plan's interview, and the mandate is conferred when the
developer approves the plan that interview writes, either at the end of the
interview or later when running the story offers it. There is nothing here to
refuse, because the coordinator has no path that runs a brief, and nothing in
this module confers a mandate or writes anything under the stories directory.

**This is the outbox's first producer**, and being one carries an obligation
`enqueue` states: it is total over what it is handed and answers with the empty
string when nothing landed. An empty answer is the item having been lost, not a
key — so nothing here is named after one, nothing is reported as filed on one,
and the report says an item was dropped. That is the whole of what a producer
owes the queue, and this module owes it because it is the first one.

**What a brief is filed under is `orchestration/story_brief.py`'s and not this
module's.** The kind, the bare-path rule, the identity and the payload live
there because there are several producers of briefs — this one, an assist
session filing one a developer asked for, a planning session filing a gap its
plan leaves, and the harness filing a story's own brief composed from its plan
— and an identity derived twice is a duplicate filed on every inspection. The names below are that module's, reached
through here so every existing reader of `inspection.identity` goes on reading
the same values. The outbox computes the key from that identity: this module
hashes nothing, derives no digest of its own, and reaches the queue only
through `outbox.enqueue`.

**Dedupe is two sources and neither waits on the other.** The filed query asks a
tracker what is already filed against a scope's paths. The local outbox record
is read as an index of what *this harness* has already filed — the receipt
index, the queue and the entries a sweep holds while it files them — free, with
no network and no configuration, the same read `l5-status` already makes. Both
are consulted wherever this harness decides what becomes of a finding: each
inspection, broad or narrow, before it files what it found — or, for the
inspection a run makes ahead of its judging stage, which files nothing, before
it routes what it found to the story or holds it for the run's completion —
and the filing at a run's completion before it files what the run left, all
through the one decision `already_filed` makes, at the moment each decides. A
brief filed by hand makes
the same check through `brief_filing`, asking one key at a time. The local
index is not a fallback for a query that failed, and the query is not a
fallback for an index that is empty. A fallback would make the answer depend
on which source responded, and story-093 went out of its way to make nothing
known distinguishable from nothing filed precisely so a caller can say dedupe
did not run.

**What the tracker reported is compared by every key it is filed under.** A
finding's keys are digests of what it would be filed under, and an adapter
names an item by the issue's address, so an item is recognised by the keys it
says it is filed under as well as by its own (`by_every_key`, which is
`filed_query`'s). What no key of a finding matches is for the Inspector to
recognise by reading: every brief the query reported is written to one file
(`ALREADY_FILED_LIST`), an inspection's prompt names that file and says to look
each finding up in it, and no brief's title or text is in the prompt itself, so
what a prompt costs does not grow with the backlog.

**`.harness/requests/` is
deliberately not a third source.** It holds the hand-written briefs a developer
filed by editing a file, and a request file carries no slug, no category and no
key, so there is nothing there to compare against the identity a brief is filed
under. Any match against it would be a text heuristic rather than a comparison,
and one that fires wrongly in both directions — suppressing a finding because
some sentence there resembled it, and missing one because nobody phrased it the
way the model did. No code this module runs reads that directory, and saying so
is part of the answer to which sources dedupe consults: an unstated omission is
indistinguishable from an oversight.

**Both sources are asked under every key a finding may already be filed
under**, not its own key alone. A kind's name is part of the identity, so a
brief filed under a kind since renamed or removed carries a key this finding's
own no longer matches. The list of kinds may record the names a kind replaced,
and the tracker's answer may report, per item, the kind it was filed under; a
finding is asked about under its own identity, under the names its kind is
recorded as replacing, and under each kind the answer reports for an item about
its paths that the list does not account for (`identity_keys`). Each reported
kind the list does not account for is named in the report with how to record
it. An answer that could not be had reports no kinds, so a finding is then
asked about under its own key and its recorded names alone.

**Which state a queue entry is in decides what it is evidence of.** A landed
entry means the provider named what it holds, so it suppresses. A pending entry
is in the queue, or held by a sweep that is filing it, and not known to have
landed on a tracker, though an earlier attempt may already have made its item,
so it is reported as already queued rather than already filed — its filing has
not landed, and treating it as filed would let the report claim something not
yet known. A failed entry is
terminal and no later sync will file it, so it must not suppress: a failed entry
is a finding that reached nobody, and suppressing on it would lose the finding
permanently with no signal. "It is in the queue" is the tempting wrong rule.

**The local index is a subset and does not complete dedupe.** It knows only what
this machine filed; another machine's filings and anything filed by hand are
invisible to it, so it can miss a duplicate the query would catch. That is why
it is an addition rather than a replacement, and why `Report.dedupe_ran` remains
a statement about the filed query alone: that it checked every path of every
scope.

**What an inspection cost is carried, never re-derived.** The runner's own
result already reports what its invocation spent, so that figure is kept rather
than dropped on the floor and nothing anywhere reads an agent log back to
recover it. An invocation that reported nothing yields None rather than zero,
which is the distinction the record turns on: a zero is what an inspection that
genuinely cost nothing would carry, and conflating the two corrupts every
average taken from the corpus later. An inspection writes one line to the
declared cross-run log carrying that cost, which mode it was, how large its
scope was and how many findings came back and were filed, and commits it — by
name, never with `git add -A` — so the record does not sit in the working tree
as a dirty tree the next run's pre-flight refuses. Both halves are guarded: a
record that cannot be written costs the record and nothing else.

**An inspection that produced no report is told apart from one that reported
nothing.** A reviewer's process can die before it writes anything, and the
absence of a findings artifact was read as an answer: the run reported zero
findings, told the stage that judges the change that the inspection ran and was
clean, and moved on, while whatever that reviewer would have said was lost.
Every other agent the harness runs is already treated differently — a stage
whose process dies is simply run again — so an invocation that produced no
findings artifact is made once more, and only a second failure records the
drop. The trigger is the missing file and nothing else: never the number of
findings, which is why an envelope carrying an empty findings array is a real
answer and is never retried, and never what the invocation reported spending,
which stays corroboration in the record rather than something the routing
reads. Exactly one retry, fixed in code.

**A floor decides what is filed and never what a rating means.** Filing runs at
roughly three and a half briefs per completed story and planning drains none of
them, so a backlog that nothing bounds grows monotonically; `inspect_min_severity`
is the bound, and it is a floor rather than a quality bar because what the corpus
shows is arithmetic rather than thin briefs. It is applied in `file_findings`,
before the cap, so both producers of briefs get it from the same call and cannot
diverge on it. The Inspector's prompt is told the floor as well, and that is not
a duplication of one fact: the filter decides, and the prompt exists so an
invocation does not spend a three-hundred-word brief on a finding that will be
dropped unread. The severity scale itself is untouched by all of it.

**The area a brief names is the target's word, carried and resolved by
nothing.** Which areas a system has is target knowledge: the harness cannot
know them, must not carry them, and cannot assume a target has a tracker to
display them on. So the vocabulary is a document in the target's own standards
directory, which this module already hands the Inspector whole — the standards
are globbed and no file is looked for by name, so a target that declares no
areas is read as declaring none and is unaffected by every part of this. What
the harness gains is a slot rather than a taxonomy: a free-text field on the
brief, carried on the terms `paths` is already carried. Nothing here coins a
name, and where the Inspector could name none it writes a suggestion instead,
which is reported and filed by nothing.

**No silent bound.** Every way of dropping a finding is named in the report with
what it excluded: already filed by the tracker, already filed by this harness,
already queued, malformed, an unknown workflow, beneath the severity floor, past
the cap, lost by the queue.
A scope whose filed query could not answer is reported as dedupe not having run,
in those terms, and one whose answer left paths unchecked names each of them
and why, in the filed query's one wording. What was read for the other paths is
used, and the findings are filed anyway — losing dedupe is not a reason to lose
the findings.

**One `l5-inspect` works in a working tree at a time, and says when it began
and when it ended.** Every inspection made in a tree writes its findings to one
file there and appends to one log, so two at once would each take or lose the
other's. `l5-inspect` therefore holds a lock for the tree it inspects
(`take_inspection_lock`) for as long as its process lives, which is what
`inspection_going` looks at and how `l5-watch` and `l5-run` know that one is
going. It also marks that log: a line as it begins, with the time and its
scopes, and one as it ends, with what it found and filed (`mark_beginning`,
`mark_ending`, read back by `read_mark`). While an `l5-inspect` is going, what
follows the last beginning is its own, once it has written that beginning.
Once none is going, a run may have inspected the tree since, and it opens its
turns naming the change it made, as no `l5-inspect` does. A lock let go with
no ending written is one whose process died. An inspection a run makes belongs
to the run: it takes no such lock and writes no such line.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import agent_runner
import context_assembler
import exclusive_lock
import filed_query
import git_process
import git_words
import harness_config
import local_time
import outbox
import schema_validator
import story_brief
import workflow_selection
import worktrees

#: What this producer files, and what the other one files: one derivation
#: beneath both, so a brief a developer filed by hand and a finding this module
#: reported land on one key.
KIND = story_brief.KIND

#: The parts of a target's own source an inspection covers when no scope is
#: named on the command line.
SOURCE_DIRS_KEY = "source_dirs"

#: How many briefs one whole inspection may file.
MAX_FINDINGS_KEY = "inspect_max_findings"

#: The allowance one invocation may spend, handed to the invocation.
MAX_COST_KEY = "inspect_max_cost_usd"

#: The lowest severity an inspection files. A floor on what is filed and never
#: on what a rating means: a finding beneath it is rated exactly as the scale
#: says and is not written down anywhere a planner will meet it.
MIN_SEVERITY_KEY = "inspect_min_severity"

#: Where a target's tests live, which is a scope of its own beside the source
#: dirs rather than one of them.
TESTS_DIR_KEY = "tests_dir"

DEFAULT_MAX_FINDINGS = 10
DEFAULT_MAX_COST_USD = 5.0

#: Two, because the Inspector's own scale defines severity 1 as worth fixing the
#: next time somebody has the file open — which by that definition is not a
#: story. One means no floor.
DEFAULT_MIN_SEVERITY = 2

#: The severities the scale defines, which is what a declared floor must name.
MIN_SEVERITY_RANGE = (1, 3)
DEFAULT_LOGS_DIR = ".harness/logs"

#: The prompt the Inspector carries, and the two schemas its answer is held to.
INSPECTOR_PROMPT = "inspector.md"
FINDINGS_SCHEMA = "inspection-findings"
BRIEF_SCHEMA = "story-brief"

#: Where an invocation is asked to write its findings, and where its own output
#: is kept. Inside the workspace, under the configured logs directory, for the
#: reason `workflow_selection.selection_paths` gives: a turn asked to write
#: outside the workspace the permission mode accepts edits within reasons
#: correctly and then cannot deliver.
FINDINGS_ARTIFACT = "inspection-findings.json"
INSPECTION_LOG = "inspection.log"

#: Where the briefs the filed query reported are listed for an inspection, one
#: to a line, beside the findings artifact and for the same reason: the
#: invocation reads it with the tools it already has. It stands from before the
#: first invocation until after the last, and no prompt names one an earlier
#: inspection left.
ALREADY_FILED_LIST = "already-filed.jsonl"

#: The one tool a turn whose whole output is a file needs, granted on top of
#: whatever the target already grants a stage, so an inspector can search the
#: way a stage can and can also deliver.
DELIVERY_TOOL = "Write"

#: Which scope an invocation is looking at. Source and tests are a union rather
#: than a merge, and the Inspector is told which it has. CHANGE is the third,
#: and it is not a part of the tree at all: it is what one story changed, plus
#: what sits beside it, which is a set of paths a caller computes and hands
#: over rather than one a prefix describes.
SOURCE = "source"
TESTS = "tests"
CHANGE = "change"

#: The kind an inspection's record is appended under, and the two modes that
#: appear on one. Which cross-run log the kind reaches is the cross-run history
#: declaration's to say and not this module's, so no log filename is written
#: here. Both spellings live here rather than one per producer, so the narrow
#: mode's record and the broad mode's are one vocabulary and a reader querying
#: the log for either is querying for the value both producers write.
INSPECTION_EVENT = "inspection-completed"
MODE_BROAD = "broad"
MODE_NARROW = "narrow"

#: Which of a run's two inspections wrote a narrow record: the one made before
#: the stage that judges each attempt, where the workflow declares one, or the
#: one made once after the story completes, where it declares none. `mode` says
#: what an inspection covered and is narrow for both; this says when in the run
#: it was made, which `mode` cannot. The spellings are the code's own names for
#: the two and are declared here, beside the modes, so the producer and every
#: reader of a record use one vocabulary. A broad record carries neither, since
#: no run makes it, and neither does any record that is not an inspection.
POSITION_PRE_STAGE = "pre-stage"
POSITION_POST_STORY = "post-story"
POSITIONS = (POSITION_PRE_STAGE, POSITION_POST_STORY)

#: The subject the broad-mode record's commit carries. It leads with the
#: harness and carries no completion marker, so it matches neither the
#: completion shape `completion_commits` reads nor the escalation and pause
#: shapes beside it.
COMMIT_SUBJECT = "l5 recorded an inspection"

#: The question broad mode asks. Supplied by `scopes` below rather than left to
#: default in the render, so that both modes' framings are values their own
#: caller passes and neither can reach the template as the literal None.
BROAD_FRAMING = (
    "Ask whether this code is well designed: whether it says what it means, "
    "whether it agrees with the rules this repository declares about itself, "
    "and whether a competent maintainer would want to know about what you "
    "have found."
)

#: The ways a finding can be dropped. Each is named in the report with what it
#: excluded, because a bound whose effect is not stated reads as a scope with
#: nothing wrong in it.
#: The filed query knew it: a tracker reported it against this scope's paths.
ALREADY_FILED = "already filed"

#: This harness's own record holds it landed: this harness filed it and a
#: provider named what it holds. The detail is worded once, as
#: `outbox.ALREADY_FILED_LOCALLY_WORDING`, which hand filing states too, and
#: names no directory. Distinct from the reason above so a reader is told which
#: source knew, and so a caller counting the ways an inspection dropped things
#: can count the two separately.
ALREADY_FILED_LOCALLY = "already filed by this harness"

#: This harness holds it pending, in the queue or held by a sweep that is
#: filing it: this harness has it written down and it is not known to have
#: landed on a tracker, though an earlier attempt may already have made its
#: item. Distinct from both reasons above because it is not the same evidence —
#: its filing has not landed, so reporting it as filed would claim something
#: not yet known.
ALREADY_QUEUED = "already queued"

MALFORMED = "malformed"
#: An `area_suggestions` entry the reader could not use — not an object, a
#: `slug` or `concerns` missing or not a string, or blank — or a field that is
#: not a list at all. Distinct from MALFORMED because a suggestion is not a
#: finding: it reaches no brief, no payload, no outbox entry and no tracker, so
#: a count of findings must not count it, and a reader is owed which of the two
#: was refused. Named rather than skipped because a usable suggestion is one of
#: only two clues that the target declares an area vocabulary, and a refused
#: one is the same clue: dropping it silently silenced the report of the
#: area-less briefs beside it.
UNUSABLE_SUGGESTION = "unusable area suggestion"
UNKNOWN_WORKFLOW = "names a workflow the harness does not define"

#: The finding is real and rated honestly and is beneath the floor this
#: inspection files at. Distinct from every reason above and from the cap below,
#: because the floor excluded it on its severity alone and a reader is owed
#: which bound decided: it is not a duplicate, it is not malformed, and it was
#: not crowded out by findings that mattered more.
BENEATH_THE_FLOOR = "beneath the severity floor"

#: The finding is real and correct and the verdict that read it judged it
#: beneath what this repository files a brief at. Distinct from the floor above
#: and from the cap below, because a reader is owed which bound decided: the
#: floor reads the severity the Inspector rated, the cap excluded what was
#: crowded out by findings that mattered more, and this is a judgement a
#: verifier made about one finding after reading the change it is about. The
#: drop is never inferred from the prose of a decline: only an explicit drop
#: field carrying words drops a finding — this one's not_worth_filing, or the
#: drop as wrong below — so the coordinator stays deterministic, and a drop
#: field present without words drops nothing.
NOT_WORTH_FILING = "the verdict judged it not worth filing"

#: The finding is wrong, and the verdict that read it established so on the
#: evidence, which its explicit wrong_on_the_evidence carries. Distinct from the
#: drop above because the two are different judgements a reader is owed apart:
#: that one says a correct finding is too small to file, this one says the
#: finding does not hold. Nothing is filed for it; the finding and the evidence
#: are written to the story's committed judgement log, so a developer can
#: overrule the drop by filing the finding.
WRONG_ON_THE_EVIDENCE = "the verdict found it wrong on the evidence"

PAST_THE_CAP = "past the cap"
#: The sibling of `findings` an envelope may carry: what the Inspector could
#: name no area for. Spelled once here, because the envelope schema declares it
#: and this is the only module that reads it.
AREA_SUGGESTIONS = "area_suggestions"
LOST_BY_THE_QUEUE = "lost by the queue"
NO_ARTIFACT = "no findings artifact"

#: The drop reasons that name something other than a finding an invocation
#: produced, so a count of findings does not count them: an invocation that
#: wrote no findings artifact at all, and an area suggestion the reader refused
#: — a suggestion reaches no brief and is not a finding whether or not it was
#: usable. Declared here, beside the drop vocabulary it names, and read by
#: `counts`, the one derivation of how many findings an inspection had: the
#: broad record and both run-time records count from it, so the same outcome
#: records the same findings count in either mode.
NOT_A_FINDING = (NO_ARTIFACT, UNUSABLE_SUGGESTION)

#: The key the supply below records on a finding it supplied a workflow into.
#: Recorded on the finding itself rather than beside it because the finding is
#: what travels: a narrow inspection writes its findings into a run-directory
#: artifact and files them when the run completes, so a mark held anywhere else
#: would be lost between the reading and the filing — and the one fact that
#: makes a supplied brief distinguishable, that the Inspector named no workflow,
#: is destroyed by the supply itself. `file_findings` reads it onto the `Filed`
#: record, and `payload` reads it to append the sentence below where the
#: finding becomes a filed brief. It reaches the filed payload as a consequence
#: of the payload being the brief, which is honest and is routed on by nothing:
#: no check, verdict, dedupe or identity reads it, and the brief schema admits
#: it like any other property it does not declare. A finding the pre-stage
#: inspection routes to the judging stage carries it too, beside the workflow
#: that was supplied, so that stage can see which of the Inspector's findings
#: named none.
WORKFLOW_SUPPLIED = "workflow_supplied"

#: Appended to the body of a filed brief whose workflow the harness supplied,
#: so the person who meets the brief on a board meets the mark on the brief's
#: own text rather than only in a run's record. It says the choice was not the
#: Inspector's and that it may be changed, because that is what makes supplying
#: safe: a workflow is a pick between two named options a human reviews anyway,
#: and correcting one costs a word where a finding thrown away over a missing
#: one costs the whole review. It is appended where the finding becomes a
#: filed brief, in `payload`, and nowhere earlier: a finding routed to the
#: judging stage reaches it in the Inspector's own words, and this sentence is
#: written for someone planning a brief. A body that already carries it — a
#: finding a run directory written before this was moved holds — is filed with
#: it once.
SUPPLIED_WORKFLOW_SENTENCE = (
    "The harness supplied this brief's workflow ({workflow}): the finding named "
    "none, so the workflow this target's configuration declares was filled in "
    "rather than the finding being dropped. It was supplied and not chosen, so "
    "change it when you plan this brief if another workflow suits the work."
)


# --------------------------------------------------------------------------
# What a scope is
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Scope:
    """One unit of invocation: a part of the tree, and which half of it it is.

    `path` is a repository-relative prefix, or "" for everything the
    repository tracks. `kind` is SOURCE, TESTS or CHANGE and is what the
    Inspector is told it is looking at — the first two are a union and not a
    merge, so a tests scope is never folded into a source one. `excluded` is
    what this scope leaves to another scope, which is how the everything-scope
    keeps a declared tests directory out of itself without becoming a merge of
    the two.

    `paths` is an explicit list of the files this scope covers, for a caller
    that has computed them itself rather than describing them with a prefix.
    Where it is empty — every broad-mode scope — the paths are computed from
    `path` exactly as they always were. Where it is not, they are taken as
    given and no prefix is consulted, which is what lets a scope be a set of
    files with nothing structural in common.

    `origin` is where this scope came from where that is not a part of the
    tree, and it is what such a scope is labelled by and what a brief filed
    from it carries as its provenance. Empty for a scope a prefix describes,
    which leaves both of those exactly what they were.

    `framing` is the question the invocation is asked. It carries a value on
    every scope, supplied by whichever caller built it, so the placeholder it
    fills never renders as the literal None.
    """

    path: str
    kind: str
    excluded: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    origin: str = ""
    framing: str = BROAD_FRAMING

    @property
    def label(self) -> str:
        """What this scope is called in a report and in a prompt."""
        return self.origin or self.path or "the whole tracked tree"


def _prefix(path: str) -> str:
    """A scope written as a prefix, so a path is under it or is not.

    A trailing slash is added where the value does not already carry one, so
    `orchestration` and `orchestration/` name the same scope and neither of
    them matches `orchestration-notes.py`.
    """
    path = path.strip()
    if not path or path.endswith("/"):
        return path
    return path + "/"


def scopes(arguments, config: dict) -> tuple[Scope, ...]:
    """The scopes an invocation covers, one per agent invocation.

    Named paths win: two paths on the command line are two scopes and
    therefore two invocations. A named scope at or beneath the configured
    tests directory is a tests scope, so what the Inspector is told about the
    code it is reading does not depend on how the developer reached it.

    With nothing named, the scopes are one per `source_dirs` entry plus one for
    `tests_dir`. With no `source_dirs`, the source scope is the whole tracked
    tree with the tests directory left to its own scope — a target that
    declares neither key is inspected over its tracked tree rather than
    refused. In every arrangement tests_dir is a scope beside the source ones
    rather than one of them, and setting `source_dirs` decides nothing about
    the create restriction tests_dir governs.
    """
    tests_dir = config.get(TESTS_DIR_KEY)
    tests_prefix = _prefix(tests_dir) if tests_dir else ""

    named = [one for one in (argument.strip() for argument in arguments) if one]
    if named:
        return tuple(
            Scope(
                path=one,
                kind=TESTS
                if tests_prefix and _prefix(one).startswith(tests_prefix)
                else SOURCE,
                framing=BROAD_FRAMING,
            )
            for one in named
        )

    declared = config.get(SOURCE_DIRS_KEY) or []
    found = [
        Scope(path=one, kind=SOURCE, framing=BROAD_FRAMING)
        for one in declared if one.strip()
    ]
    if not found:
        # Nothing declared: everything the repository tracks, with the tests
        # directory left to the scope below rather than merged into this one.
        found = [
            Scope(
                path="",
                kind=SOURCE,
                excluded=(tests_prefix,) if tests_prefix else (),
                framing=BROAD_FRAMING,
            )
        ]
    if tests_prefix:
        found.append(Scope(path=tests_dir, kind=TESTS, framing=BROAD_FRAMING))
    return tuple(found)


def blocked_prefixes(harness_root: Path) -> tuple[str, ...]:
    """The paths no inspection reads, read off the execution rules.

    Read rather than restated, so a rule added there is excluded here with no
    edit to this module. A rules file that cannot be read excludes nothing
    rather than raising — but nothing here reaches that state in a working
    installation, and an inspection is not the place to discover it.
    """
    try:
        rules = harness_config.load_rules(harness_root)
    except (OSError, ValueError):
        return ()
    declared = rules.get("blocked_paths") or []
    return tuple(one for one in declared if isinstance(one, str) and one.strip())


def _tracked(target_root: Path, under: Scope) -> list[str]:
    """What git tracks beneath a scope, as repository-relative paths.

    The parameter is `under` rather than `scope` because a standing rule in
    the suite reports any decision under `orchestration/` whose subject reads
    a name called `scope` — that rule is about a suite run's recorded scope,
    which is a different thing entirely, and its matcher is deliberately blunt.
    Renaming one parameter is cheaper than exempting this module from a rule
    that is right about every other one.
    """
    argv = ["git", "-C", str(target_root), "ls-files", "-z", "--"]
    if under.path:
        argv.append(under.path)
    try:
        completed = git_process.run(argv)
    except OSError:
        return []
    if completed.returncode != 0:
        return []
    return [one for one in completed.stdout.split("\0") if one]


def scope_paths(target_root: Path, scope: Scope,
                blocked: tuple[str, ...]) -> tuple[str, ...]:
    """The repository-relative paths beneath a scope that git tracks.

    Every path under a blocked path is excluded, and the blocked set comes
    from the execution rules rather than from anything written here. What the
    scope itself excludes — the tests directory, for the everything-scope — is
    excluded on the same terms, which is what keeps source and tests a union
    of two scopes rather than one scope that happens to contain both.
    """
    excluded = tuple(_prefix(one) for one in (*blocked, *scope.excluded) if one)
    return tuple(
        path for path in _tracked(target_root, scope)
        if not any(path.startswith(one) for one in excluded)
    )


# --------------------------------------------------------------------------
# What a brief is filed under
# --------------------------------------------------------------------------


#: The bare-path rule and the identity, reached through here so that every
#: reader of `inspection.bare_path`, `inspection.bare_paths` and
#: `inspection.identity` goes on reading exactly what it read before, while
#: there is one derivation beneath them rather than one per producer. The
#: reasoning behind each moved with it and is in `story_brief`'s own docstring.
bare_path = story_brief.bare_path
bare_paths = story_brief.bare_paths
identity = story_brief.identity


def payload(finding: dict, scope: Scope) -> dict:
    """What is filed with a brief: the finding, with its paths made bare.

    Where the brief came from is this producer's to supply — a brief nothing
    scoped carries an empty one — so this is the one of the four that is
    reached with an argument of this module's rather than re-exported whole.
    A scope that is a part of the tree carries that part; one that is not
    carries its own account of where it came from, which is what the briefs of
    either of a run's inspections carry — the one before the judging stage and
    the one after a completed story alike. It is payload either way and never
    identity, so
    a finding filed under one and rediscovered under the other collapses onto
    one key.

    This is where a finding becomes a filed brief, and every filing — the broad
    inspection, the post-story inspection and the completion filing, a routed
    finding the verdict left among them — reaches it through `file_findings`,
    so it is where `SUPPLIED_WORKFLOW_SENTENCE` is appended: once, to a body
    that is text, for a finding carrying the `WORKFLOW_SUPPLIED` mark, and not
    where the body already carries the sentence.
    """
    return story_brief.payload(_with_supplied_sentence(finding),
                               scope.origin or scope.path)


def _with_supplied_sentence(finding: dict) -> dict:
    """The finding with the supplied-workflow sentence on its body, once.

    Only for a finding the supply marked, and only where the body is text: a
    body of another type is the schema's to refuse, and appending to it would
    be this function deciding what that value meant. A body already carrying
    the sentence for this workflow is left as it is, so a finding held in a run
    directory written before the sentence moved here is filed with it once.
    Appended rather than prepended: the opening paragraphs are what a person
    reads first and are the Inspector's account of the work, and this is a note
    about how the brief was filed. A new dict rather than an edit, so the
    finding the caller holds stays what it was.
    """
    if not _supplied(finding):
        return finding
    body = finding.get("body")
    if not isinstance(body, str):
        return finding
    sentence = SUPPLIED_WORKFLOW_SENTENCE.format(workflow=finding.get("workflow"))
    if sentence in body:
        return finding
    return {**finding, "body": body.rstrip() + "\n\n" + sentence}


# --------------------------------------------------------------------------
# What an inspection did
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Drop:
    """One finding that was not filed, and which way it was not filed.

    `severity` is carried where the finding had a readable one, so the cap can
    report the severity of each thing it excluded rather than only how many.
    """

    reason: str
    detail: str
    severity: int | None = None


@dataclass(frozen=True)
class AreaSuggestion:
    """One brief the Inspector could name no area for, and what it concerns.

    Reported and never written: nothing here reaches a brief, a payload, an
    outbox entry or a tracker, because the vocabulary of areas grows by a person
    editing the target's own document and a name no developer has approved must
    not be filed under. `slug` is what matches it to a brief that was actually
    filed, so a suggestion about a finding that was dropped is matched to
    nothing and printed by neither report surface.

    Only a usable pair becomes one of these. An entry the reader refused is
    not silently skipped but recorded as a Drop under UNUSABLE_SUGGESTION,
    named and with what was wrong, in the same list as the inspection's other
    drops — and it still counts as evidence that the target declares an area
    vocabulary, which is what keeps the area-less briefs beside it reported.
    """

    slug: str
    concerns: str


@dataclass(frozen=True)
class Filed:
    """One brief that reached the queue, and the key it was filed under."""

    key: str
    slug: str
    title: str
    severity: int
    scope: str
    #: The area of the target's own declared vocabulary this brief named, and
    #: the empty string where it named none. Carried so a report can say which
    #: filed briefs came with no area, which is the whole of what makes a
    #: missing area reported rather than silent. Defaulted so every existing
    #: construction stays valid, and empty is a brief that named none rather
    #: than a record written before the field existed — the two are the same
    #: thing here, because nothing infers an area for a brief that carries
    #: none.
    area: str = ""
    #: Whether the local queue held this brief's key in the terminal failed
    #: state before the filing that wrote it. Evidence that filing this
    #: identity has been tried and keeps failing — `enqueue` overwrites the
    #: whole entry, so the attempt count and the last error do not survive the
    #: refile and this is the only place a developer meets that fact. It
    #: decides nothing: the brief is filed either way. Every route that files
    #: hands `file_findings` the failed keys from a read made before it files —
    #: the broad and post-story inspections from the read they make before
    #: invoking, the completion filing from a read made immediately before it
    #: files — so a key this same filing just overwrote is still reported as a
    #: refile. Defaulted so every existing construction stays valid.
    refiled_over_failure: bool = False
    #: Whether the harness supplied this brief's workflow rather than the
    #: Inspector choosing it. The record of what was filed, beside the brief's
    #: own body, which says the same thing to whoever meets it on a board.
    #: Reported and routed on by nothing — it exists so a person reviewing the
    #: brief knows the choice was not the Inspector's and is theirs to change —
    #: and defaulted so every existing construction stays valid, with false
    #: meaning the workflow came from the finding.
    workflow_supplied: bool = False


def was_made(dropped) -> bool:
    """Whether every invocation behind these drops produced a findings artifact.

    The one predicate beneath everything that has to tell an inspection that
    produced no report from one that reported nothing: the summary line the run
    writes, the findings record the judging stage reads, and the boolean the
    cross-run record carries. Three statements about one inspection, and three
    readings of what makes it true would be three statements that can disagree.

    Read off the drops rather than off a flag, because the drop is already the
    record of it: `NO_ARTIFACT` is appended once per scope whose invocations
    both came back with nothing, and it is appended nowhere else. So this is
    answerable of a scope result and of a whole report alike, which is what
    lets one predicate serve a mode that inspects one scope and a mode that
    inspects several — and over several, false means at least one of them
    produced no report, which is the reading `Report.dedupe_ran` beside it
    already takes of its own question.

    An inspection that made no invocation at all — a bound it could not obey,
    nothing in scope — has no such drop, so this answers true of it. That is
    why it answers the narrower question of whether an invocation that was
    made delivered, and why a record never takes its `inspection_made` from
    here alone: `Report.inspection_made` asks this and whether any invocation
    was made, and a caller that made none states false.
    """
    return not any(one.reason == NO_ARTIFACT for one in dropped)


def counts(report) -> tuple[int, int, int]:
    """How many findings an inspection had, how many it filed, how many it
    dropped.

    The one derivation of the three counts, which the broad record, the
    run-time summary line and the run-time record all take theirs from, so the
    same outcome records the same findings count in either mode. Every drop is
    counted as dropped; a drop whose reason is in `NOT_A_FINDING` — an
    invocation that wrote no findings artifact, an area suggestion the reader
    refused — is not counted as a finding, because it is not one.
    """
    dropped = tuple(report.dropped)
    findings = len(report.filed) + sum(
        1 for one in dropped if one.reason not in NOT_A_FINDING
    )
    return findings, len(report.filed), len(dropped)


def no_floor(min_severity: int) -> bool:
    """Whether a floor at this severity excludes nothing.

    Decided from the declared range rather than a literal: a floor at the
    lowest severity the scale defines files every finding, so it is no floor,
    and every surface that states a floor — the Inspector's prompt, the
    terminal report, the run's own lines — reads it that way through this.
    """
    lowest, _ = MIN_SEVERITY_RANGE
    return min_severity <= lowest


def not_made_detail(dropped) -> str:
    """Why the inspection behind these drops could not be made, in one string.

    The companion of `was_made`, and here for the reason that one is: the
    vocabulary of drop reasons belongs to this module, so a caller wording a
    line about a missing report asks for the words rather than reaching for the
    constant. A standing rule holds the run's summary line to naming no reason
    constant of this module's — it counts whatever reasons the drops carry, so
    that a reason added here reaches that line with no edit there — and a
    caller that had to name this one to say why would have been the exception
    that makes the rule stop meaning anything.

    The details of each such drop, joined, so a mode that inspects several
    scopes says why each of them produced nothing; empty where every
    invocation delivered, which is a caller asking a question it has already
    had answered.
    """
    return "; ".join(one.detail for one in dropped if one.reason == NO_ARTIFACT)


def finding_key(finding) -> str:
    """The outbox key one finding would be filed under.

    The identity this module already derives, put through the queue's own
    digest — so a caller comparing two findings for sameness compares them by
    exactly what the queue would file them under, rather than by a second
    notion of when two findings are the same one. `outbox.identity_key` is
    still the only derivation of a key in the harness and this module still
    hashes nothing; what this adds is a name for the pair, so a reader that is
    not this module's neighbour need not reach the queue to ask the question.
    """
    return outbox.identity_key(identity(finding))


@dataclass(frozen=True)
class Dedupe:
    """Whether the filed query answered for one scope, and what it said.

    `ran` false is dedupe not having run for that scope. The inspection files
    what it found anyway: a query that could not answer costs dedupe and costs
    nothing else, which is the same bias the query module itself takes.

    `unchecked` is how many of the scope's paths were not checked in full and
    `unchecked_said` names them and why, as `filed_query.unchecked_said` words
    it, or says that none was checked. Both are empty where every path was,
    and an answer that left some unchecked is still one that ran: what it
    reported is used.
    """

    scope: str
    ran: bool
    known: int = 0
    reason: str = ""
    excluded: tuple[str, ...] = ()
    unchecked: int = 0
    unchecked_said: str = ""

    @property
    def whole(self) -> bool:
        """Whether every path of the scope was checked."""
        return self.ran and not self.unchecked


#: How an answer's items are recognised and what it left unchecked is worded,
#: each derived once in the query's own module and reached here by the filing
#: at a run's completion, which compares and reports on the terms an
#: inspection does.
by_every_key = filed_query.by_every_key
unchecked_said = filed_query.unchecked_said


#: What this harness has already filed, derived in the one module where the two
#: directories are defined. It moved there in story-107 because a filing path
#: asks the same question, and two derivations of one rule are two answers that
#: can disagree — with nothing local able to notice, since a landed entry drops
#: the payload a comparison would have needed. The names this module already
#: exposed resolve to the same objects, so every existing reader of
#: `inspection.LocalIndex` and `inspection.local_index` reads what it read
#: before.
LocalIndex = outbox.LocalIndex
local_index = outbox.local_index


@dataclass(frozen=True)
class Recorded:
    """What recording an inspection did, or why it did nothing.

    The shape `plan_mandate.commit_records` already has, kept here rather
    than shared with it: sharing the class would couple the inspection to the
    planner for no gain. `written` says the record's line reached the history;
    `committed` says the commit that makes it durable landed; `detail` says
    why not where either is false, in git's own words where git had any. The
    default instance means no record was attempted, which is what a dry run's
    report carries.

    A record that was written and not committed is left in the working tree
    with nothing staged — the tree the commit found, restored rather than
    repaired — and that is what the detail is for: the next run's clean-tree
    pre-flight refuses on exactly that tree, and this is the one line that
    connects the refusal to the inspection that caused it.

    `written` false with `committed` false is a record that never reached the
    history, and the detail says why in the words `record` uses for that —
    the history directory could not be written, or the declaration routes an
    inspection to no log — so a reader is sent to the write and not to the
    commit. A record written and not committed because the target's ignore
    rules keep every record path out of version control carries
    `NOT_TRACKED_DETAIL`, which is an answer git gave to `check-ignore` and
    not an inference from a file's absence; it exists so that target is not
    told its record failed.
    """

    written: bool = False
    committed: bool = False
    detail: str = ""


@dataclass(frozen=True)
class Report:
    """What one inspection inspected, filed and dropped.

    Returned rather than printed, in the shape `plan_commit` and
    `workflow_selection` already have: every decision is here and every word a
    developer reads is `scripts/l5-inspect`'s.
    """

    scopes: tuple[Scope, ...] = ()
    invocations: int = 0
    filed: tuple[Filed, ...] = ()
    dropped: tuple[Drop, ...] = ()
    dedupe: tuple[Dedupe, ...] = ()
    #: What the local queue held, on every inspection including one where it
    #: held nothing — a source that is silent when it found nothing is
    #: indistinguishable from one that did not run. Defaulted so this dataclass
    #: stays constructible as the error paths above already construct it.
    local_index: LocalIndex = LocalIndex()
    dry_run: bool = False
    #: What this inspection's invocations reported spending, summed, and None
    #: where none of them reported anything. Carried from the runner's own
    #: result and never re-derived, so a caller has the figure without a second
    #: traversal and without a second parser of the harness's own output.
    cost_usd: float | None = None
    #: How many files were in scope across every invocation. What a cost means
    #: depends on how much was read, so the two are reported together.
    scope_files: int = 0
    #: The severity floor this inspection ran under — the one value its bounds
    #: resolved, which its Inspector was told and its filing applied — carried
    #: so the report can say it on every inspection including one where the
    #: floor excluded nothing: a bound that is silent when it dropped nothing
    #: is indistinguishable from a bound that is not there. None is an
    #: inspection that resolved no floor — its bounds refused, nothing in
    #: scope — and such a report states none. Defaulted to None rather than to
    #: the harness's floor, because a default here would state a floor nobody
    #: resolved.
    min_severity: int | None = None
    #: What the invocations could name no area for, as they wrote it. Carried
    #: to the report because both report surfaces print it beside the briefs it
    #: is about, and filed by nothing: see `AreaSuggestion`.
    area_suggestions: tuple[AreaSuggestion, ...] = ()
    #: What recording this inspection did — written, committed, or why not.
    #: Defaulted to "no record was attempted", which is what a dry run and
    #: every construction that predates the field carry; `inspect` attaches
    #: the result of `record` on a non-dry run, so `scripts/l5-inspect` can
    #: say on every real inspection whether the record commit landed.
    record: Recorded = Recorded()
    #: Each kind the tracker's answers reported for an item about an inspected
    #: path that the list of kinds neither declares nor records as replaced,
    #: with the items filed under it. Briefs were asked about under each as a
    #: possible old name; nothing was held back on its account. Empty where no
    #: answer reported one, which is what an inspection reported before.
    unaccounted: tuple = ()
    #: The sentences saying how to account for each of `unaccounted`, worded
    #: once in `story_brief.unaccounted_report` and naming the list's file.
    unaccounted_said: tuple[str, ...] = ()

    def dropped_for(self, reason: str) -> tuple[Drop, ...]:
        """Everything dropped one way, so a caller can say each way once."""
        return tuple(drop for drop in self.dropped if drop.reason == reason)

    @property
    def unnamed_areas(self) -> tuple[tuple[Filed, str], ...]:
        """Each filed brief that named no area, with its suggestion or "", and
        nothing at all from an inspection of a target that declares no areas.

        One derivation beneath every report surface, because the reports of a
        run's inspections — before the judging stage, after a completed story,
        and at the completion filing — and the broad inspection's report say
        the same thing on the same
        terms and two derivations of one rule are two answers that can
        disagree. A suggestion is matched to a brief **by slug**, so a
        suggestion naming a finding that was dropped rather than filed matches
        nothing and is printed by neither surface: what an area-less line
        reports is briefs that were filed, and a suggestion about work nobody
        filed would be a line about nothing.

        The gate is what keeps a target that declares no vocabulary reported
        exactly as it was before. The harness may hold and read no target's
        vocabulary, so it never sees the document, and every brief such a target
        files names no area — a line per area-less filing would therefore be a
        line on every brief every target that never opted in ever files. What an
        inspection of such a target cannot have is either of the two things
        below: a suggestion, which the Inspector writes only where a vocabulary
        it was handed declares names none of which fit, or a sibling filing that
        named an area. Where neither is present there is no evidence of a
        vocabulary at all, and nothing is said.

        A suggestion counts as that evidence whether or not it was usable: a
        refused entry — recorded under UNUSABLE_SUGGESTION in `dropped` — was
        still written, and it is written only where a vocabulary was handed
        over. Reading only the usable ones let a slip in the sentence meant to
        explain the gap silence the report of the gap, so an inspection whose
        every brief named no area and whose only suggestion was refused still
        returns each filed brief, with an empty suggestion beside it.
        """
        suggested = {
            one.slug: one.concerns for one in self.area_suggestions
            if one.concerns
        }
        declares_areas = (
            bool(suggested)
            or bool(self.dropped_for(UNUSABLE_SUGGESTION))
            or any(brief.area for brief in self.filed)
        )
        if not declares_areas:
            return ()
        return tuple(
            (brief, suggested.get(brief.slug, ""))
            for brief in self.filed if not brief.area
        )

    @property
    def supplied_workflows(self) -> tuple[Filed, ...]:
        """Each filed brief whose workflow the harness supplied.

        One derivation beneath every report surface, for the reason
        `unnamed_areas` above is one: the broad report and both surfaces the
        narrow modes write say the same thing on the same terms, and two
        derivations of one rule are two answers that can disagree.

        It carries the brief alone where `unnamed_areas` carries a pair, because
        there is no second fact to pair with: an area-less brief may have a
        suggestion the Inspector wrote in a separate array, while what was
        supplied here is on the brief itself. And it needs no gate of the kind
        that one has — a brief filed with a supplied workflow is evidence of
        itself, where an area-less brief means nothing at all until something
        shows the target declares areas.
        """
        return tuple(brief for brief in self.filed if brief.workflow_supplied)

    @property
    def refiled_over_failures(self) -> tuple[Filed, ...]:
        """Each filed brief whose key the local queue held failed before the
        filing that wrote it.

        One derivation beneath every surface that says so, beside
        `supplied_workflows` and for its reason: the run's own events.log and
        the terminal report say the same thing on the same terms. Like that
        one it needs no gate, because a brief filed over a failure is evidence
        of itself.
        """
        return tuple(brief for brief in self.filed if brief.refiled_over_failure)

    @property
    def dedupe_ran(self) -> bool:
        """Whether a filed query was asked and checked every path of every scope.

        False where a scope's query did not answer, and where its answer left
        any of the scope's paths unchecked: what was filed about such a path
        may already be filed.

        A statement about the filed query alone, deliberately: the local index
        is a subset that knows only what this machine filed, so a duplicate
        filed elsewhere is invisible to it and reading it successfully does not
        make dedupe complete.

        False over a report holding no dedupe entries: an inspection that asked
        no filed query — a bound it could not obey, nothing in scope — did not
        run dedupe, and the vacuous true an empty list would give says it did.
        """
        return bool(self.dedupe) and all(one.whole for one in self.dedupe)

    @property
    def inspection_made(self) -> bool:
        """Whether an invocation was made and every invocation delivered.

        False where no invocation was made at all — the vacuous true
        `was_made` gives over no drops would say an inspection nobody invoked
        was made — and false where an invocation produced no findings
        artifact, which is `was_made`'s own question. The one derivation every
        inspection record takes this from where it holds a report.
        """
        return self.invocations > 0 and was_made(self.dropped)


@dataclass
class _Found:
    """One accepted finding on its way to the queue, with where it came from.

    `reported` is the tracker answer's items that covered the finding's scope,
    held so the filing can work out the other identities the brief may be
    filed under from the answer it already has rather than asking again.
    """

    finding: dict
    scope: Scope
    reported: tuple = ()


@dataclass
class _ScopeResult:
    """What one scope produced: what it found, dropped, and cost.

    `cost_usd` is the sum of what the runner's own results reported, carried
    and never computed — nothing here reads an agent log back to recover it.
    None is a runner that returned nothing and a result carrying no cost alike:
    the harness was told no figure, which is not the same as a figure of zero,
    and keeping the two apart is what stops a zero nobody reported from being
    averaged later as though it were one.

    `invocations` is how many invocations were actually made for this scope:
    one ordinarily, and two where the first produced no findings artifact and
    was made again. It is carried rather than assumed by the caller, so the
    `invocations` and `cost_usd` a record reports corroborate each other — a
    record saying two invocations is how a reader of the log afterwards knows
    a retry happened, and a caller that counted one per scope would have said
    the second invocation's cost was the first one's.
    """

    found: list = field(default_factory=list)
    dropped: list = field(default_factory=list)
    dedupe: Dedupe = None
    cost_usd: float | None = None
    scope_files: int = 0
    #: What this invocation could name no area for, read off its envelope.
    area_suggestions: tuple = ()
    invocations: int = 0
    #: The kinds this scope's answer reported that the list of kinds does not
    #: account for, from `story_brief.unaccounted_kinds`.
    unaccounted: tuple = ()


# --------------------------------------------------------------------------
# The bounds
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Bounds:
    """The bounds an inspection runs under, already resolved.

    `min_severity` is the lowest severity this inspection files, defaulted here
    to the harness default so that every construction that predates it stays
    valid and resolves to what a target with the key unset gets. `bounds`
    always passes the value it resolved, so this default decides nothing a
    route states: the floor each route hands its Inspector, its filing, its
    report and its record is the one read off here.
    """

    max_findings: int
    max_cost_usd: float
    min_severity: int = DEFAULT_MIN_SEVERITY


def bounds(config: dict):
    """The bounds, or the reason they are refused.

    Returns `(bounds, problem)`, in the shape `filed_query.resolve_settings`
    and the sweep's transport build already take: a terminal caller refuses a
    configuration it cannot obey. None of them falls back to its default when it
    is declared and unreadable — a bound that cannot be read is a bound the
    target did not declare, and obeying the default in its place would obey a
    number nobody wrote. Every problem is reported together with the others, so
    a target that got more than one wrong is told all of them rather than one at
    a time.
    """
    problems: list[str] = []

    max_findings = DEFAULT_MAX_FINDINGS
    declared = config.get(MAX_FINDINGS_KEY)
    if declared is not None:
        try:
            max_findings = int(str(declared))
        except (TypeError, ValueError):
            max_findings = 0
        if max_findings <= 0:
            problems.append(
                f"{MAX_FINDINGS_KEY}: {declared!r} is not a positive integer, "
                "and an inspection must be bounded in how many briefs it files"
            )

    max_cost = DEFAULT_MAX_COST_USD
    declared = config.get(MAX_COST_KEY)
    if declared is not None:
        try:
            max_cost = float(declared)
        except (TypeError, ValueError):
            max_cost = 0.0
        if max_cost <= 0:
            problems.append(
                f"{MAX_COST_KEY}: {declared!r} is not a positive number of US "
                "dollars, and every invocation must be bounded in cost"
            )

    lowest, highest = MIN_SEVERITY_RANGE
    min_severity = DEFAULT_MIN_SEVERITY
    declared = config.get(MIN_SEVERITY_KEY)
    if declared is not None:
        try:
            min_severity = int(str(declared))
        except (TypeError, ValueError):
            min_severity = 0
        if not lowest <= min_severity <= highest:
            problems.append(
                f"{MIN_SEVERITY_KEY}: {declared!r} is not an integer in "
                f"{lowest} through {highest}, and the floor an inspection files "
                "at has to name a severity the scale defines"
            )

    if problems:
        return None, "; ".join(problems)
    return Bounds(
        max_findings=max_findings,
        max_cost_usd=max_cost,
        min_severity=min_severity,
    ), ""


# --------------------------------------------------------------------------
# One scope
# --------------------------------------------------------------------------


def findings_paths(target_root: Path, config: dict):
    """Where an invocation writes its findings, and where its output is kept.

    Both inside the workspace, under the configured logs directory, and both
    derived here so neither name is written at a call site.
    """
    logs = target_root / config.get("logs_dir", DEFAULT_LOGS_DIR)
    return logs / FINDINGS_ARTIFACT, logs / INSPECTION_LOG


# --------------------------------------------------------------------------
# One l5-inspect in a working tree at a time
# --------------------------------------------------------------------------

#: The inspection lock's file name in the git directory of the working tree an
#: `l5-inspect` inspects, beside where `l5-plan` keeps the planning lock.
INSPECTION_LOCK = "l5-inspect.lock"

#: What the inspection lock is called in any problem with it.
INSPECTION_LOCK_NAMED = "the inspection lock"


def inspection_lock_path(tree: Path) -> tuple[Path | None, str]:
    """Where the inspection lock of the working tree at `tree` lives, or why
    git could not say. It is asked as the planning lock's place is."""
    return worktrees.git_path(tree, INSPECTION_LOCK)


def dated_when_taken(
    lock: exclusive_lock.ExclusiveLock, path: Path
) -> exclusive_lock.ExclusiveLock:
    """`lock`, with the file at `path` given the time it was taken where it was.

    The file outlives every process that takes the lock, and nothing else
    writes it, so its time says when the process now holding the lock took it.
    The inspection lock and a story's run lock are both dated this way, for
    `l5-watch`: what a log last written before that time holds was written by
    something that went before. A file that cannot be given the time keeps the
    one it had, and the lock is held all the same.
    """
    if lock.handle is not None:
        try:
            path.touch()
        except OSError:
            pass
    return lock


def take_inspection_lock(tree: Path) -> exclusive_lock.ExclusiveLock:
    """Take the inspection lock of the working tree at `tree`, dating its file.

    An inspection writes its beginning to the log only once it holds the lock,
    so a log last written before the lock was taken holds nothing of this
    inspection, and `l5-watch` takes none of it for this one's.
    """
    path, problem = inspection_lock_path(tree)
    if path is None:
        return exclusive_lock.ExclusiveLock(
            None,
            problem=f"{INSPECTION_LOCK_NAMED} of {tree} could not be located: "
            f"{problem}",
        )
    return dated_when_taken(exclusive_lock.take(path, INSPECTION_LOCK_NAMED), path)


def inspection_going(tree: Path) -> bool:
    """Whether an `l5-inspect` is going in the working tree at `tree`.

    True only where a look finds its lock held: a lock that has no file or
    cannot be read says nothing, and nothing is refused on it.
    """
    path, _ = inspection_lock_path(tree)
    return path is not None and (
        exclusive_lock.look(path, INSPECTION_LOCK_NAMED).answer
        == exclusive_lock.HELD
    )


#: The lines an `l5-inspect` marks the inspection log with, in the form the
#: agent runner gives the line it opens each invocation with.
INSPECTION_MARK = "===== l5-inspect {act} at {when}: {said} ====="
BEGAN = "began"
ENDED = "ended"


@dataclass(frozen=True)
class Mark:
    """One line an `l5-inspect` marked the inspection log with.

    `act` is `BEGAN` or `ENDED`, `when` the time it was written, and `said`
    its scopes for a beginning and what it found and filed for an ending.
    """

    act: str
    when: str
    said: str


_MARK_READ = re.compile(
    re.escape(INSPECTION_MARK)
    .replace(re.escape("{act}"), f"(?P<act>{BEGAN}|{ENDED})")
    .replace(re.escape("{when}"), "(?P<when>.+?)")
    .replace(re.escape("{said}"), "(?P<said>.*)")
)


def read_mark(line: str) -> Mark | None:
    """The mark `line` is, or None where it is not one. A mark's time is one
    `local_time` reads, which is how `_mark` writes it."""
    found = _MARK_READ.fullmatch(line.strip())
    if found is None or local_time.read(found["when"]) is None:
        return None
    return Mark(**found.groupdict())


def mark_beginning(target_root: Path, config: dict, arguments=()) -> str:
    """Write the line an `l5-inspect` begins with, with the time and its
    scopes; answers why it could not be written, or ""."""
    return _mark(target_root, config, BEGAN,
                 ", ".join(scope.label for scope in scopes(arguments, config)))


def mark_ending(target_root: Path, config: dict, report: Report) -> str:
    """Write the line an `l5-inspect` ends with, with the time and what it
    found and filed; answers why it could not be written, or "".

    Where a scope's invocations delivered no findings file it says so first,
    because a count of none would otherwise read as having looked and found
    nothing.
    """
    findings, filed, _ = counts(report)
    said = f"found {findings}, " + (
        f"would file {filed}, as a dry run files nothing" if report.dry_run
        else f"filed {filed}"
    )
    if not was_made(report.dropped):
        said = f"at least one scope came back with no findings file; {said}"
    return _mark(target_root, config, ENDED, said)


def _mark(target_root: Path, config: dict, act: str, said: str) -> str:
    _, path = findings_paths(target_root, config)
    line = INSPECTION_MARK.format(
        act=act, when=local_time.written(),
        said=" ".join(said.split()))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n",
                  errors="replace") as marked:
            marked.write(f"\n{line}\n")
    except OSError as error:
        return (f"the line saying this inspection {act} could not be written "
                f"to {path}: {error}")
    return ""


def already_filed_list(artifact: Path) -> Path:
    """Where the briefs the query reported are listed for the Inspector:
    beside the findings artifact, `artifact`."""
    return artifact.with_name(ALREADY_FILED_LIST)


def _write_already_filed(listed: Path, items) -> None:
    """Write each item the query reported to `listed`, one to a line as JSON.

    A line opens with the item's title, so a reader scanning the file meets
    what each brief is before its text; then its key, the paths it carries and
    its text. UTF-8 with Unix line endings on every system, as every text the
    harness writes.
    """
    listed.write_text(
        "".join(
            json.dumps({"title": item.title, "key": item.key,
                        "paths": list(item.paths), "text": item.summary},
                       ensure_ascii=False) + "\n"
            for item in items),
        encoding="utf-8", newline="\n")


def _already_filed_block(answer, listed: Path | None = None) -> str:
    """What the query established, rendered as data for the Inspector.

    It says how many briefs the query reported and names the file listing them
    (`listed`), and holds no brief's title or text: the Inspector looks each
    finding up there, as its prompt says to. The deterministic drop removes
    every finding filed under any key it may already be filed under, so what
    the reading is for is the rest — the same work filed in other words —
    which a reader rather than a comparison is needed for.

    It says nothing is filed only where the answer is whole and empty, that
    nothing is known where the query did not answer, and otherwise names each
    path that was not checked and why.
    """
    if not answer.answered:
        return ("The query that would say what is already filed did not answer, "
                "so nothing is known about it and dedupe has not run for this "
                f"scope: {unchecked_said(answer)}")
    if not answer.items and answer.whole:
        return "Nothing is already filed against these paths."
    said = []
    if answer.items:
        said.append(
            f"The query reported {len(answer.items)} brief(s) already filed against "
            "these paths. This file lists them, one to a line as JSON, each opening "
            "with its title, then its key, the paths it is filed against and the "
            f"opening of its text:\n\n\t{listed}")
    else:
        said.append("The query reported no brief, and it did not check every path, so "
                    "it has not said that nothing is filed.")
    if not answer.whole:
        said.append(
            f"The check is not whole: {unchecked_said(answer)}. A brief about such a "
            "path may be filed that the query did not report, so file what you find "
            "about it.")
    return "\n\n".join(said)


def _severity_floor_block(min_severity: int) -> str:
    """The floor in force, rendered for the Inspector.

    In the shape `_already_filed_block` has, and for the reason that one is a
    block rather than a bare value: a floor of 1 has to read as there being no
    floor rather than as nothing below severity 1, which is the same sentence
    and tells an invocation nothing. It states the floor and says what to do
    about it — write no brief — because the failure this exists against is an
    invocation spending a long brief on a finding the filter will drop unread.
    Telling the invocation is not the enforcement: `file_findings` is, and this
    block only saves the effort.
    """
    if no_floor(min_severity):
        return ("There is no severity floor on this inspection. A finding is "
                "filed whatever its severity, so write a brief for anything "
                "worth reporting.")
    return (
        f"This inspection files severity {min_severity} and above. A finding "
        f"beneath severity {min_severity} is not filed: it is dropped, and no "
        "planner ever sees it. So write no brief for such a finding — the "
        "effort is wasted, and raising its rating to get it past the floor is "
        "not the fix, because the scale above means what it says and a rating "
        "that has been inflated to clear a filter makes every other rating "
        "worth less."
    )


def _render(harness_root: Path, target_root: Path, config: dict, scope: Scope,
            paths: tuple[str, ...], answer, artifact: Path,
            min_severity: int = DEFAULT_MIN_SEVERITY,
            listed: Path | None = None) -> str:
    """The prompt one invocation is given, telling the kinds of the target's
    own list where it names one, and naming `listed`, the file the briefs
    already filed are listed in, where `answer` reported any."""
    context = context_assembler.schema_context(
        harness_root,
        harness_config.brief_categories_file(target_root, config, harness_root),
    )
    context["scope"] = scope.label
    context["scope_kind"] = scope.kind
    # Supplied by the scope its caller built rather than defaulted here, so the
    # two modes' questions are each their own caller's and neither can reach
    # the template unset.
    context["framing"] = scope.framing
    context["scope_paths"] = "\n".join(paths) or "(this scope tracks no files)"
    # Whatever the target declares as standards, as one undifferentiated body,
    # read by the shared reader every judged stage's context is built from —
    # globbed there, never looked for by name, so a target with one standards
    # file and one with twelve are read identically and one with none is read
    # as declaring none. Reading it here a second time would be a second
    # answer to what the standards say.
    context["repository_standards"] = context_assembler.standards_context(
        target_root, config
    )["repository_standards"] or None
    context["already_filed"] = _already_filed_block(answer, listed)
    context["severity_floor"] = _severity_floor_block(min_severity)
    context["findings_path"] = str(artifact)
    context["workflow_candidates"] = workflow_selection.candidate_block(
        workflow_selection.candidates(harness_root)
    )
    prose = context_assembler.resolved_partial(
        harness_root, context_assembler.PROSE_LAYER, context
    )
    if prose is not None:
        context["prose_layer"] = prose
    # What a section a configured document marks planned is, so the Inspector
    # in every mode reads one as intent rather than as drift.
    section_status = context_assembler.resolved_partial(
        harness_root, context_assembler.SECTION_STATUS_LAYER, context
    )
    if section_status is not None:
        context["section_status_layer"] = section_status
    template = context_assembler.load_template(harness_root, INSPECTOR_PROMPT)
    return context_assembler.render(template, context)


def _read_findings(artifact: Path, harness_root: Path | None):
    """The envelope one invocation wrote, or the reason there is none.

    Returns `(document, problem)`. The findings are a file the agent wrote and
    nothing is parsed out of what it printed: an invocation that wrote no
    file, wrote one that is not JSON, or wrote one that does not satisfy the
    envelope schema yields no findings for that scope and says which of those
    it was. A format enforced by nothing breaks silently, and a malformed
    finding read out of prose would be indistinguishable from none.
    """
    try:
        text = artifact.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, "the invocation wrote no findings file"
    except OSError as error:
        return None, f"the findings file could not be read: {error}"
    try:
        document = json.loads(text)
    except ValueError as error:
        return None, f"the findings file is not JSON: {error}"
    problems = schema_validator.validate(
        document, schema_validator.load_schema(FINDINGS_SCHEMA, harness_root)
    )
    if problems:
        return None, ("the findings file does not satisfy the "
                      f"inspection-findings schema: {problems[0]}")
    return document, ""


def _describe(finding, fallback: str) -> str:
    """A finding named for a report, by whatever it carried to be named by."""
    if isinstance(finding, dict):
        for key in ("slug", "title"):
            value = finding.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return fallback


def _reported_cost(invoked) -> float | None:
    """What one invocation reported spending, or None if it reported nothing.

    Read off the result the runner returns and off nothing else: `run_agent`
    already parses `total_cost_usd` from the result event, so reading an agent
    log back here would be a second parser of the harness's own output. A
    runner that returns nothing — which every fake runner in the suite that
    predates this is free to do — and a result whose cost is absent both yield
    None, because the harness was told no figure. None is not zero: an
    inspection that reported no cost records none, where a zero would be
    indistinguishable from one that genuinely cost nothing.
    """
    reported = getattr(invoked, "cost_usd", None)
    if reported is None or isinstance(reported, bool):
        return None
    if not isinstance(reported, (int, float)):
        return None
    return float(reported)


def _area_suggestions(
        document) -> tuple[tuple[AreaSuggestion, ...], tuple[Drop, ...]]:
    """What one envelope said it could name no area for, and what of that it
    said unusably: the usable suggestions, and one Drop per refused entry.

    The envelope declares the field and holds it to nothing, so this filter is
    where a suggestion is judged and it is the only thing that judges one. That
    is deliberate: the field is read for the report and filed by nothing, so a
    suggestion may not become the thing that stops an inspection, and a shape
    the envelope enforced would cost a whole scope's findings over one slip in
    an entry that reaches no brief, no payload, no outbox entry and no tracker.
    So an envelope carrying the sibling not at all — every envelope written
    before the field existed, and every envelope an inspection of a target
    declaring no areas writes — yields nothing and drops nothing.

    A refused entry is a named drop rather than a silent skip, on the rule the
    findings loop already follows for one malformed finding: it costs the
    entries beside it nothing, and it is named — by its slug where it carries a
    readable one, otherwise by its position — with what was wrong with it, so
    it shows up in the same list where the inspection reports its other drops.
    A field that is not a list at all is one such drop rather than a per-entry
    one. Naming it matters beyond the report of the drop itself: a suggestion
    is written only where a vocabulary the Inspector was handed declared names
    none of which fit, so a refused one is evidence of a vocabulary exactly as
    a usable one is, and `Report.unnamed_areas` reads it as such. Nothing here
    reaches a brief, a payload, an outbox entry or a tracker.
    """
    declared = document.get(AREA_SUGGESTIONS)
    if declared is None:
        return (), ()
    if not isinstance(declared, list):
        return (), (Drop(
            UNUSABLE_SUGGESTION,
            f"the {AREA_SUGGESTIONS} field is not a list "
            f"(found {type(declared).__name__})",
        ),)
    found = []
    dropped = []
    for position, one in enumerate(declared, start=1):
        named = _describe(one, f"the suggestion at position {position}")
        problem = _suggestion_problem(one)
        if problem:
            dropped.append(Drop(UNUSABLE_SUGGESTION, f"{named}: {problem}"))
            continue
        found.append(AreaSuggestion(
            slug=one["slug"].strip(), concerns=one["concerns"].strip()))
    return tuple(found), tuple(dropped)


def _suggestion_problem(one) -> str:
    """What is wrong with one `area_suggestions` entry, or "" for a usable pair."""
    if not isinstance(one, dict):
        return f"not an object (found {type(one).__name__})"
    for key in ("slug", "concerns"):
        if key not in one:
            return f"'{key}' is missing"
        value = one[key]
        if not isinstance(value, str):
            return f"'{key}' is not a string (found {type(value).__name__})"
        if not value.strip():
            return f"'{key}' is blank"
    return ""


def _area(finding) -> str:
    """The area a finding named, and "" where it named none.

    Carried exactly as it was given: the vocabulary is the target's and the
    harness resolves, normalizes and validates no name in it. A finding that
    named none is a finding that named none — nothing here infers one, and
    nothing here reads the paths to guess.
    """
    if isinstance(finding, dict):
        value = finding.get("area")
        if isinstance(value, str):
            return value.strip()
    return ""


def with_supplied_workflow(finding, workflow: str):
    """The finding as the loop works with it: a workflow supplied where it named
    none, and marked as supplied.

    A finding complete in every other respect used to be thrown away whole over
    this one field — the defect, the evidence, the severity and the paths with
    it — and a workflow is the one required field where that trade is plainly
    wrong: it is a pick between named options a person reviews when they plan
    the brief, so a supplied value costs a word to correct where a dropped
    finding costs the whole review to recover.

    The trigger is the field being **absent** and nothing else. A `workflow`
    carrying a name no definition answers, an empty one, and one that is not a
    string are each a wrong answer rather than a missing one: the first two go
    to the unknown-workflow drop below and the third to the schema's, and
    supplying over any of them would bury a mistake the Inspector made. Nothing
    else the brief's shape requires is supplied for, either — a finding missing
    anything else is dropped as malformed exactly as it was.

    Returns the finding to work with, and nothing beside it: whether a workflow
    was supplied is recorded on the finding, which is the thing that travels, so
    a second return value would be a second answer that only the call site
    below could read. A new dict rather than an edit, so what the invocation
    wrote stays what it wrote, and anything this cannot read — a finding that is
    not an object at all — comes back untouched for the validation below to
    refuse.

    The body is left exactly as the Inspector wrote it. The sentence saying the
    workflow was supplied is written for someone planning the brief, so it is
    appended where the finding becomes a filed brief, in `payload`; a finding
    the pre-stage inspection routes to the judging stage reaches that stage in
    the Inspector's own words, carrying the supplied workflow and the mark.
    """
    if not isinstance(finding, dict) or "workflow" in finding:
        return finding
    return {**finding, "workflow": workflow, WORKFLOW_SUPPLIED: True}


def _supplied(finding) -> bool:
    """Whether the supply above marked this finding, read where it is filed.

    Read off the finding rather than carried beside it, so the answer survives
    every artifact a finding travels through between the inspection that
    supplied the value and the filing that records it.
    """
    return isinstance(finding, dict) and finding.get(WORKFLOW_SUPPLIED) is True


def _severity(finding) -> int | None:
    """A finding's severity where it has a readable one, for the drop report."""
    if isinstance(finding, dict):
        value = finding.get("severity")
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _one_invocation(scope: Scope, target_root: Path, config: dict,
                    harness_root: Path, bound: Bounds, paths: tuple[str, ...],
                    answer, artifact: Path, log_path: Path, runner,
                    effort: str | None = None, listed: Path | None = None):
    """Invoke the Inspector once and read back what it wrote.

    Returns `(document, problem, cost)`: the envelope the invocation wrote and
    "" where it wrote one, or None and the reason there is none. Factored out
    of `inspect_scope` so that invoking again is a second call to one thing
    rather than a second copy of the sequence — the artifact removed before
    and after, the runner called, the cost read off its result, the envelope
    read back — because two copies of that sequence are two chances for the
    retry to differ from the attempt it is retrying.

    The artifact is removed before the invocation and again after it is read,
    so an artifact an earlier invocation left is never read as this one's and
    this one leaves none for the next. That is what makes a retry sound: the
    second invocation starts from nothing on disk, so a document it comes back
    with is a document it wrote.

    The allowance handed down is the ceiling as the bounds resolved it, not a
    remainder of it. The ceiling is declared per invocation, so a second
    invocation gets its own — the shape a self-route already has, where a
    stage that runs again in place is handed its stage ceiling rather than
    what the failed invocation left of it.

    `effort` is passed to the runner only where one was given, so an invocation
    under no declaration — every broad-mode one — is made with exactly the
    arguments it was made with before the keyword existed. `listed` is the
    file the prompt names the briefs already filed in. It is the caller's to
    write before the first invocation and to remove after the last, so the
    retry is pointed at the same one; an invocation that raises removes it,
    since the caller is not reached again.
    """
    artifact.unlink(missing_ok=True)
    try:
        granted = list(config.get("allowed_tools") or ())
        if DELIVERY_TOOL not in granted:
            granted.append(DELIVERY_TOOL)
        invoked = runner(
            _render(harness_root, target_root, config, scope, paths, answer,
                    artifact, bound.min_severity, listed),
            stage=f"inspector:{scope.label}",
            cwd=target_root,
            log_path=log_path,
            permission_mode=config.get("permission_mode", "acceptEdits"),
            model=config.get("model"),
            allowed_tools=granted,
            # Handed to the invocation rather than checked after it, so the
            # invocation stops itself. The ceiling is per invocation, which is
            # per scope; the report says how many invocations were made.
            max_budget_usd=bound.max_cost_usd,
            # Present only where a level was declared, so the broad mode's
            # invocation is built exactly as it was before this keyword existed.
            **({} if effort is None else {"effort": effort}),
        )
        # The figure the invocation itself reported, kept rather than dropped
        # on the floor. It is read off the result the runner already returns —
        # the same event the result text is read off — so nothing anywhere
        # parses an agent log back to recover it. A runner that returns nothing
        # and a result carrying no cost both leave it None.
        cost = _reported_cost(invoked)
        document, problem = _read_findings(artifact, harness_root)
    except BaseException:
        if listed is not None:
            listed.unlink(missing_ok=True)
        raise
    finally:
        artifact.unlink(missing_ok=True)
    return document, problem, cost


def inspect_scope(scope: Scope, target_root: Path, config: dict,
                  harness_root: Path, bound: Bounds, blocked: tuple[str, ...],
                  runner, index: LocalIndex = LocalIndex(),
                  announce=None, effort: str | None = None) -> _ScopeResult:
    """One scope: ask what is filed, invoke once, and read what was written.

    The order is the point. What is already filed against this scope's paths is
    asked for *before* the invocation and listed in a file the prompt names
    (`ALREADY_FILED_LIST`), which stands through the retry and is removed
    after it. A finding any of whose keys an item the query reported can be
    recognised by is dropped without the model being asked about it a second
    time — its own identity's key, and the keys of the identities its kind is
    given under a name the list records as replaced or under a kind this
    answer reports that the list does not account for. A query that could not
    answer is recorded as dedupe not having run for this scope and the findings
    are filed anyway, asked about under their own keys and recorded names
    alone; one whose answer left paths unchecked is recorded with them, and
    what it did report is used.

    `index` is the local queue read once for the whole inspection and handed
    down, because the queue is not scoped. It defaults to an empty index, so a
    caller that does not supply one gets exactly what it got before the local
    tier existed.

    A scope carrying an explicit path list is taken at its word; every other
    scope has its paths computed from its prefix exactly as it always did.

    **An invocation that produced no findings artifact is made once more.**
    Every other agent the harness runs is already treated that way — a stage
    whose process dies is simply run again — and the inspection was the one
    place with no equivalent, so a reviewer's process dying before it wrote
    anything was read as "looked, found nothing" and the findings it would have
    reported were lost. The trigger is the **absence of the artifact and
    nothing else**: not how many findings came back, not what the invocation
    reported spending, not anything it printed. An invocation that wrote a
    well-formed envelope carrying an empty findings array is a real answer —
    the Inspector looked and found nothing — and is never retried. Exactly one
    retry, fixed here rather than configured: a workflow key could not govern
    both modes, because a broad-mode inspection is made with no workflow
    loaded.

    `announce` is the seam by which a caller says the second invocation is
    being made, called once and immediately before it. A caller that supplies
    none — every broad-mode path — announces nothing, which is what every
    caller did before the retry existed. What the callable does, and whether a
    failure in it may escape, is its own: the narrow modes hand over a guarded
    one, so announcing cannot become the thing that stops an inspection, and
    guarding it a second time here would be a second answer to that question.

    `effort` is how hard the invocation thinks, threaded from the workflow
    declaration that carries it down to the one runner call and decided nowhere
    here. Defaulted so a caller that supplies none — every broad-mode path —
    invokes with exactly the arguments it invoked with before the key existed,
    and so a retry is handed the same level the first invocation was.
    """
    result = _ScopeResult()
    paths = scope.paths or scope_paths(target_root, scope, blocked)
    result.scope_files = len(paths)
    answer = filed_query.query(paths, config, target_root, harness_root)
    result.dedupe = Dedupe(
        scope=scope.label,
        ran=answer.answered,
        known=len(answer.items),
        reason=answer.reason,
        excluded=answer.excluded,
        unchecked=len(answer.unchecked),
        unchecked_said=unchecked_said(answer),
    )
    # The two sources are a union, decided by `already_filed`: a finding
    # either of them knows is dropped, and neither source's answer depends on
    # the other having answered.
    known = by_every_key(answer.items)
    # The list of kinds, read afresh for this scope, and the kinds this
    # scope's answer reported that it does not account for: a finding is
    # asked about under the names its kind is recorded as replacing and under
    # each of those kinds too, so the same work filed under a kind since
    # renamed or removed is recognised rather than filed again. An answer that
    # was not had reports no kinds, and a finding is asked about under its own
    # key and its recorded names alone.
    kinds = story_brief.kind_list(
        harness_root,
        harness_config.brief_categories_file(
            target_root, config, harness_root))
    result.unaccounted = story_brief.unaccounted_kinds(answer.items, kinds)

    artifact, log_path = findings_paths(target_root, config)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    listed = already_filed_list(artifact)
    invoke = (scope, target_root, config, harness_root, bound, paths, answer,
              artifact, log_path, runner, effort, listed)

    # An inspection killed before it finished leaves its list behind, and that
    # one is never what this prompt names: it is removed whether or not this
    # answer reported anything to list.
    listed.unlink(missing_ok=True)
    if answer.items:
        _write_already_filed(listed, answer.items)
    document, first_problem, first_cost = _one_invocation(*invoke)
    costs = [first_cost]
    result.invocations = 1
    second_problem = ""

    if document is None:
        # No findings artifact, which is the one trigger: the invocation did
        # not deliver, whatever it reported and whatever it printed. Said
        # before the second one is made, so a reader watching the run meets the
        # retry announced the way a stage being re-run is rather than a second
        # silence of the same length.
        if announce is not None:
            announce()
        document, second_problem, second_cost = _one_invocation(*invoke)
        costs.append(second_cost)
        result.invocations = 2
    # Both invocations have read it, and it lists what was filed at a moment
    # that has passed. One that raised removed it on the way out.
    listed.unlink(missing_ok=True)

    # Summed on the terms the single figure was carried on: a cost neither
    # invocation reported stays None rather than becoming zero, because zero is
    # what an invocation that genuinely cost nothing would report, and averaging
    # the two together corrupts every figure taken from the corpus later.
    result.cost_usd = reported_total(costs)

    if document is None:
        # Recorded only once both invocations have produced nothing, and named
        # for both: a reader meeting this drop is meeting an inspection that
        # was tried twice, and a detail naming one attempt would read as an
        # inspection that was tried once.
        result.dropped.append(Drop(
            NO_ARTIFACT,
            f"{scope.label}: two invocations were made and neither produced a "
            f"findings artifact; the first: {first_problem}; "
            f"the second: {second_problem}",
        ))
        return result

    # A refused suggestion is a named drop beside the findings' own, so it
    # reaches Report.dropped on both paths through the same list.
    result.area_suggestions, refused = _area_suggestions(document)
    result.dropped.extend(refused)

    # Each finding's kind is held to the list the Inspector was told: the
    # target's own where it names one.
    brief_schema = schema_validator.load_schema(
        BRIEF_SCHEMA,
        harness_root,
        harness_config.brief_categories_file(target_root, config, harness_root),
    )
    defined = harness_config.workflow_names(harness_root)
    # Read once for the scope, through the one derivation that spells the
    # fallback, so an inspection and a run of the same target cannot come to
    # name different workflows.
    configured = harness_config.configured_workflow(config)
    for position, finding in enumerate(document["findings"], start=1):
        # Before the validation below, which is what makes the supply reach a
        # finding at all: the field is required, so a finding that named no
        # workflow fails the shape and is dropped before anything downstream
        # sees it. Everything the validation then decides is untouched — the
        # supplied value goes through the same schema check and the same
        # unknown-workflow drop as a value the Inspector named.
        finding = with_supplied_workflow(finding, configured)
        named = _describe(finding, f"the finding at position {position}")
        problems = schema_validator.validate(finding, brief_schema)
        if problems:
            # One malformed finding costs only itself: it is named with the
            # field that failed, and the findings beside it in the same file
            # are filed exactly as they would have been.
            result.dropped.append(
                Drop(MALFORMED, f"{named}: {problems[0]}", _severity(finding))
            )
            continue
        if finding["workflow"] not in defined:
            # The acceptable names are the definitions the harness holds, so a
            # third workflow becomes selectable by shipping a definition and
            # with no edit here or to the brief schema.
            result.dropped.append(Drop(
                UNKNOWN_WORKFLOW,
                f"{named}: '{finding['workflow']}' is not a workflow the "
                f"harness defines; it defines: "
                f"{', '.join(defined) if defined else 'no workflow definitions'}",
                _severity(finding),
            ))
            continue
        drop = already_filed(identity_keys(finding, kinds, answer.items),
                             known, index, named, _severity(finding))
        if drop is not None:
            result.dropped.append(drop)
            continue
        # What the finding waits on is held to the one check brief filing
        # holds a brief to, and a finding that fails it is dropped with the
        # reason named, as any malformed finding is.
        _, waits_problem = story_brief.resolve_blockers(
            finding, outbox.identity_key(identity(finding)), target_root,
            harness_root)
        if waits_problem:
            result.dropped.append(
                Drop(MALFORMED, f"{named}: {waits_problem}", _severity(finding)))
            continue
        # A key the local queue holds *failed* reaches here deliberately and is
        # filed: see `local_index` for why a terminal entry must not suppress.
        result.found.append(
            _Found(finding=finding, scope=scope, reported=answer.items))
    return result


def ask_what_is_filed(paths, config: dict, target_root: Path,
                      harness_root: Path | None = None):
    """The filed query's answer about `paths`, or None where nothing is asked.

    For a filing that holds no answer of its own. None where the tracker seam
    says nothing answers the query — no adapter named and no query command
    configured — so a caller says nothing beyond what it says today; an
    answer otherwise, which may be one that could not be had and says why
    (a bound that cannot be used, or a tracker block the seam refuses, among
    them). Total, as the query it asks is.
    """
    # The settings are resolved as the query resolves them, its bounds judged
    # before the seam is asked whether anything answers, so an unusable bound
    # is reported whether or not anything is configured.
    settings, problem = filed_query.resolve_settings(config)
    if settings is None and not problem:
        return None
    return filed_query.query(paths, config, target_root, harness_root)


def identity_keys(finding: dict, kinds, items=()) -> frozenset:
    """Every key a finding may already be filed under.

    Its own identity's key, and one per other name `story_brief.other_names`
    gives it — the names its kind is recorded as replacing, and each kind the
    answer's items about its paths report that the list does not account for.
    Every key comes from `outbox.identity_key`, so this hashes nothing of its
    own. With nothing recorded and nothing reported this is the one key the
    finding's own identity gives, exactly as before.
    """
    return frozenset(
        outbox.identity_key(one)
        for one in story_brief.identities(
            finding, story_brief.other_names(finding, kinds, items))
    )


def already_filed(keys, known, index: LocalIndex, named: str,
                  severity: int | None = None) -> Drop | None:
    """The drop for a finding already filed, or None where nothing holds it.

    The one decision whether a finding is already filed, made wherever this
    harness decides what becomes of a finding: an inspection, broad or narrow,
    before it files what it found or routes it to the story, and the filing at
    a run's completion before it files what the run left. `keys` is every key the finding may be filed under — `identity_keys`
    gives them — `known` is every key the items of the tracker's answer can be
    recognised by, each with its item (`by_every_key`), empty where no answer
    was had, and `index` is the local record this harness keeps, read once by
    the caller.

    Asked in order, and the order decides only which source the reader is told
    knew it: the tracker reported an item filed under one of the keys, which
    the drop names (`ALREADY_FILED`); this
    harness's record holds one landed (`ALREADY_FILED_LOCALLY`, worded as
    `outbox.ALREADY_FILED_LOCALLY_WORDING`); this harness holds one pending,
    in the queue or held by a sweep that is filing it (`ALREADY_QUEUED`).
    Either source alone is enough to drop, and neither waits on the other.

    A key held *failed* decides nothing here and the finding is not dropped:
    a failed entry is terminal and no later sync will file it, so suppressing
    on it would lose the finding permanently with no signal — see
    `local_index`. An index that could not be read holds no keys, which costs
    the local half of the check and nothing else.
    """
    item = next((known[key] for key in known if key in keys), None)
    if item is not None:
        return Drop(ALREADY_FILED,
                    f"{named}: the filed query already reported it, as {item.key} "
                    f"({item.title})", severity)
    if keys & index.landed:
        return Drop(ALREADY_FILED_LOCALLY,
                    f"{named}: {outbox.ALREADY_FILED_LOCALLY_WORDING}", severity)
    if keys & index.queued:
        # Written down here and not known to have landed on a tracker, though
        # an earlier attempt may already have made its item, so it is not the
        # same evidence a landed entry is: it is reported as already queued,
        # and the report does not count it as newly filed.
        return Drop(ALREADY_QUEUED,
                    f"{named}: the local queue holds it pending, not yet filed",
                    severity)
    return None


def alias_keys(finding: dict, kinds, items=()) -> tuple[str, ...]:
    """The keys of a finding's other identities, its own left out, in order.

    What an enqueued brief carries in its queue entry, so the filing command
    can search them after its own key finds nothing.
    """
    found = story_brief.identities(
        finding, story_brief.other_names(finding, kinds, items))
    return tuple(outbox.identity_key(one) for one in found[1:])


# --------------------------------------------------------------------------
# The whole inspection
# --------------------------------------------------------------------------


def capped(found: list, max_findings: int):
    """The findings kept and the ones the cap excluded.

    Applied across the whole inspection rather than per scope, because the
    bound is on what an inspection files. Sorted by severity so the ones kept
    are the highest-severity rather than the first written — a cap on writing
    order would be a cap on nothing worth bounding — and the sort is stable, so
    findings of one severity keep the order their scopes produced them in.
    """
    ordered = sorted(found, key=lambda one: -one.finding["severity"])
    return ordered[:max_findings], ordered[max_findings:]


def file_findings(target_root: Path, found: list, max_findings: int, *,
                  min_severity: int, dry_run: bool = False,
                  failed: frozenset = frozenset(), reported=(),
                  harness_root: Path | None = None,
                  kinds_file: Path | None = None):
    """Apply the cap and file what survives it, reporting both.

    Returns `(filed, dropped)`. This is the whole of what a producer of
    findings does with them, and it is here rather than at a call site because
    there is more than one producer: an inspection of a part of the tree and an
    inspection of what one story changed file under the same cap, through the
    same enqueue, and drop what they drop for the same named reasons. A second
    copy of this would be a second answer to what filing a finding means.

    `min_severity` is the floor: a finding beneath it is dropped under a reason
    of its own, carrying its severity, and never reaches the cap. It is applied
    **before** the cap so that a finding the floor excluded is never reported as
    having been crowded out — the cap may not even have been reached — and so
    that the cap spends its places on findings that were going to be filed. It
    is required and has no default: every caller holds the bound its route
    resolved and hands that one value over, so the floor a filing applies is
    the floor its report and its record state, and no call can apply a floor
    nobody resolved.

    Each brief's payload is built by `payload`, which is where a supplied
    workflow's sentence is appended, so every route that files a supplied
    finding files it with the sentence once.

    `dry_run` reports exactly what an ordinary call would file and enqueues
    nothing: the floor and the cap are applied identically and only the call
    into the queue is not made.

    `failed` is the keys the local queue held in the terminal failed state
    before this filing, and it only marks what it files — nothing here drops a
    finding on it. Every route hands over the failed keys of a read it made
    before filing: the broad and post-story inspections the read they make
    before invoking, the completion filing one made immediately before it
    files. It is read from before any filing rather than as the queue now
    stands, so a key this call has just overwritten with a pending entry is
    still reported as a refile.

    Filing a finding is enqueuing it under its own identity and carrying, in
    its queue entry, the keys of the other identities it may already be filed
    under: the names its kind is recorded as replacing, and each kind a
    tracker answer reported for an item about its paths that the list of kinds
    does not account for. The answer is the one each finding was found under
    (`_Found.reported`) together with `reported`, the items of an answer a
    caller holding none asked for once; nothing here asks the tracker. A
    finding with no other identity is enqueued exactly as before. The list of
    kinds is read once for the call, from `kinds_file`, the target's own list,
    where one is given and from `harness_root`'s schemas otherwise.
    """
    kinds = story_brief.kind_list(harness_root, kinds_file)
    above = [one for one in found if one.finding["severity"] >= min_severity]
    beneath = [one for one in found if one.finding["severity"] < min_severity]
    dropped = [
        Drop(
            BENEATH_THE_FLOOR,
            f"{one.finding['slug']}: severity {one.finding['severity']}, "
            f"beneath the floor of {min_severity}",
            one.finding["severity"],
        )
        for one in beneath
    ]

    kept, excluded = capped(above, max_findings)
    dropped.extend(
        Drop(
            PAST_THE_CAP,
            f"{one.finding['slug']}: severity {one.finding['severity']}",
            one.finding["severity"],
        )
        for one in excluded
    )
    filed: list = []
    queue = outbox.queue_dir(target_root)
    for one in kept:
        key = ""
        if not dry_run:
            # What it waits on, resolved again at the moment of filing, so the
            # entry records the held entries its slugs name now.
            waits_on, waits_problem = story_brief.resolve_blockers(
                one.finding, outbox.identity_key(identity(one.finding)),
                target_root, harness_root)
            if waits_problem:
                dropped.append(Drop(
                    MALFORMED, f"{one.finding['slug']}: {waits_problem}",
                    one.finding["severity"]))
                continue
            key = outbox.enqueue(
                queue, payload(one.finding, one.scope), identity(one.finding),
                aliases=alias_keys(one.finding, kinds,
                                   tuple(getattr(one, "reported", ()))
                                   + tuple(reported)),
                waits_on=waits_on,
            )
            if not key:
                # story-090's contract: the empty string is the item having
                # been lost rather than a key. Nothing is named after it and
                # nothing is reported as filed on it.
                dropped.append(Drop(
                    LOST_BY_THE_QUEUE,
                    f"{one.finding['slug']}: the queue dropped it",
                    one.finding["severity"],
                ))
                continue
        filed.append(Filed(
            key=key,
            slug=one.finding["slug"],
            title=one.finding["title"],
            severity=one.finding["severity"],
            scope=one.scope.label,
            # Carried as the brief gave it, and empty where the brief named
            # none. Both producers reach filing through here, so what a filed
            # brief's record says about its area is one fact rather than one
            # per producer.
            area=_area(one.finding),
            refiled_over_failure=_held_failed(one.finding, failed),
            # Read off the finding, which is where the supply recorded it, so a
            # brief filed from a run-directory artifact hours after the
            # inspection that supplied its workflow is marked exactly as one
            # filed straight from the invocation is. Both producers reach
            # filing through here, so what a filed brief's record says about
            # this is one fact rather than one per producer.
            workflow_supplied=_supplied(one.finding),
        ))
    return tuple(filed), dropped


def _held_failed(finding, failed: frozenset) -> bool:
    """Whether the local queue held this finding's key in the failed state.

    Derived rather than read off the key `enqueue` returned, because a dry run
    returns no key and reports exactly what an ordinary call would file.
    Guarded because this is a report and may not become the thing that stops a
    filing: an identity `identity_key` cannot render is refused by `enqueue`,
    which is where that decision belongs.
    """
    if not failed:
        return False
    try:
        return finding_key(finding) in failed
    except (TypeError, ValueError):
        return False


def reported_total(costs) -> float | None:
    """The sum of what a set of invocations reported, or None if none did.

    None rather than zero where nothing was reported, which is the distinction
    this whole record turns on: a zero is what an inspection that genuinely
    cost nothing would carry, and averaging one over the other corrupts every
    figure taken from the corpus later.
    """
    reported = [one for one in costs if one is not None]
    return sum(reported) if reported else None


#: What a record that reached no log is reported as, by both modes: the
#: broad mode's `record` says it where the append wrote nothing, and the
#: narrow mode's commit says it before staging, so the two cannot word the
#: one outcome two ways.
NO_LOG_DETAIL = ("the record could not be written: the history declaration "
                 "routes an inspection to no log")

#: What a commit that had no record path to stage is reported as. It says
#: nothing about tracking, because nothing about tracking was asked: it is
#: the answer to a caller that named no path at all.
NO_PATH_DETAIL = "nothing staged: no record path was named"

#: What a commit whose every record path git ignores is reported as. A
#: target whose ignore rules keep the history directory out of version
#: control gets this rather than a git add failure, because it is what that
#: target asked for and not a failure of anything.
NOT_TRACKED_DETAIL = "nothing staged: no record path is tracked"


def routed_logs() -> tuple[str, ...]:
    """The declared logs the inspection kind can reach, by filename.

    Asked of the same projection the append takes, the shape
    `plan_mandate._logs_holding` established: a declaration that stops routing
    this kind stops naming the file here, with no edit and no log filename
    written at any call site.

    The projection is asked with an entry carrying every field each log's
    declaration requires, so the answer is which logs this kind *can* reach
    rather than which it reached on one occurrence: since story-173 a log may
    require a field only some occurrences of a kind carry — the duration log
    requires the seconds an inspection that made its invocation took — and a
    probe carrying only what every occurrence carries would leave the file the
    real record went to unstaged.

    Exposed on its own so the narrow mode's commit can ask whether the
    declaration routes the kind anywhere before it looks for a record on disk,
    through this derivation rather than a copy of it.
    """
    import story_coordinator

    return tuple(
        log for log, declaration in
        story_coordinator.history_log_declarations().items()
        if story_coordinator.history_record(
            {"event": INSPECTION_EVENT, "timestamp": "",
             **{field: "" for field in declaration.get("required", [])}},
            [], "", declaration,
        ) is not None
    )


def record_paths(target_root: Path, config: dict, *, story_id: str = "",
                 segment: Path | None = None) -> tuple[str, ...]:
    """The repository-relative record paths an inspection's commit stages.

    The logs are `routed_logs` above. What is staged is the segment file the
    record was written to, resolved through the writer-side resolver the
    append resolved it through. A record a run wrote went to that story's own
    segment, so the run's producer names its `story_id`. A broad-mode record
    went to a segment named for the moment it was written, which only the
    append that wrote it knows, so `record` passes that `segment` in. A caller
    naming neither is refused rather than answered with a guess, because a
    path staged by a guess is a path nothing wrote.

    What is staged is narrowed to the files the segment holds, because an
    occurrence that carried less wrote to fewer of them and `git add` of a
    path that is not there refuses the whole set. So an empty answer where
    `routed_logs` names a log means no segment file holds the record — which
    the narrow mode's commit reads as a record that was not written.
    """
    if segment is None:
        if not story_id:
            raise ValueError(
                "no history segment to stage: neither a story nor the segment "
                "a record was written to was named"
            )
        segment = harness_config.history_segment(
            harness_config.history_dir(target_root, config), story_id
        )
    return tuple(sorted(
        (segment / log).relative_to(target_root).as_posix() for log in routed_logs()
        if (segment / log).is_file()
    ))


def ignored_paths(target_root: Path, paths) -> frozenset:
    """Which of the named repository-relative paths git ignores.

    `git check-ignore` reports an untracked path an ignore rule matches and
    says nothing about a tracked one, so a path in the answer is one `git add`
    would refuse. The paths go in on stdin NUL-separated and come back the
    same way, so a path carrying an unusual byte arrives as itself. Asked
    with a fixed argument list, and a git that cannot be spawned or that
    errors answers nothing here rather than raising: the question is a
    courtesy before the add, and the add's own return code is still checked.
    """
    paths = tuple(paths)
    if not paths:
        return frozenset()
    try:
        completed = git_process.git(
            target_root, "check-ignore", "--stdin", "-z",
            input="".join(f"{one}\0" for one in paths),
            errors="surrogateescape",
        )
    except OSError:
        return frozenset()
    if completed.returncode not in (0, 1):
        return frozenset()
    return frozenset(one for one in completed.stdout.split("\0") if one)


def commit_record_paths(target_root: Path, paths, subject: str) -> Recorded:
    """Stage the named record paths and commit them, checking what git returned.

    The one commit both modes make, written once so the two cannot disagree
    about what a record commit does. The paths are staged **by name** and
    never with `git add -A`, so a file an inspection agent changed elsewhere
    is left in the working tree rather than folded into a commit this made.
    Both git return codes are checked. A commit that fails — a pre-commit
    hook that rejects it, a git with no identity to commit as — unstages
    exactly the paths that were staged, with `git restore --staged`, so the
    working tree is left as the commit found it: modified, with nothing
    staged. That is restoring what the commit found, not fixing the commit:
    nothing here retries, amends, resets past the staged paths or pushes.

    Returns a `Recorded` with `written` already true, since a caller reaches
    this only once it has established the record is on disk. Nothing staged
    is reported as not committed too, since a record that reached no commit
    is not durable whatever the reason. Two such outcomes are not failures
    and their details say so rather than calling them one: a caller that
    named no path at all, and a target whose ignore rules keep every named
    path out of version control — asked of git with `check-ignore` before
    the add, so that target gets "no record path is tracked" rather than the
    words `git add` would have refused it with. A caller that names no path
    is told that and nothing about tracking, because nothing about tracking
    was asked.

    A failed add or commit is reported in git's words as `git_words` states
    them: git's reason first and on one line, its warnings after, its advice
    left out, and the exit status where git said nothing.

    This raises on nothing but a subprocess that cannot be spawned at all;
    each caller guards for that, because each producer may not raise.
    """
    paths = tuple(paths)
    if not paths:
        return Recorded(written=True, committed=False, detail=NO_PATH_DETAIL)
    if ignored_paths(target_root, paths) >= frozenset(paths):
        # Every record path is one git ignores: the target has kept its
        # history out of version control, which is a decision and not a
        # failure, and staging would only have git say so less clearly.
        return Recorded(written=True, committed=False,
                        detail=NOT_TRACKED_DETAIL)
    added = git_process.git(target_root, "add", "--", *paths)
    if added.returncode != 0:
        return Recorded(
            written=True, committed=False,
            detail="git add failed: " + git_words.said(
                added, f"exit status {added.returncode}"),
        )
    staged = git_process.git(
        target_root, "diff", "--cached", "--quiet", "--", *paths)
    if staged.returncode == 0:
        # Nothing of ours is staged, so there is nothing to commit: an empty
        # commit here would be a commit about a record that is not there.
        return Recorded(
            written=True, committed=False,
            detail="nothing staged: the record paths are unchanged",
        )
    committed = git_process.git(
        target_root, "commit", "-m", subject, "--", *paths)
    if committed.returncode == 0:
        return Recorded(written=True, committed=True)
    # Put the index back as the commit found it: the same paths, and only
    # those, unstaged. The working tree keeps the record; the next run's
    # pre-flight refuses on it and the detail says which inspection left it.
    git_process.git(target_root, "restore", "--staged", "--", *paths)
    return Recorded(
        written=True, committed=False,
        detail="git commit failed: " + git_words.said(
            committed, f"exit status {committed.returncode}"),
    )


def record(target_root: Path, config: dict, report: Report) -> Recorded:
    """Write one line for this inspection and commit it, and say what happened.

    The record goes through the coordinator's own per-log append with the
    history directory resolved exactly as a run resolves it and passed
    explicitly, because a broad-mode inspection has no run directory to resolve
    one from — the shape `plan_mandate.record` established. What reaches which
    log is read off the cross-run history declaration: this builds an entry
    carrying the kind that declaration names and hands it over, so no condition
    here decides where it goes. It names no work item, because a broad-mode
    inspection is not made by a run and has none.

    Its counts come from `counts`, the derivation the run-time records share;
    it carries the floor the inspection ran under where the report resolved
    one; and it states both `dedupe_ran` and `inspection_made` on every line,
    taken from the report, so neither is ever left out and neither answers a
    vacuous true for an inspection that asked nothing or invoked nothing.

    It is committed because the cross-run history is versioned, so a record left
    in the working tree is a dirty tree the next run's pre-flight refuses on.
    The commit is `commit_record_paths`: staged by name, both return codes
    checked, and unstaged again where the commit fails so the tree is left as
    the commit found it.

    Both halves are guarded, and separately: a history directory that cannot be
    written and a git call that fails each cost the record and nothing else.
    The inspection has already happened and has already filed what it found, and
    a failure to write down what that cost may not undo any of it. What each
    path returns is a `Recorded` saying what was done or why it was not — a
    raise on either half becomes a not-committed result carrying the exception
    — so the report a developer is reading can say it. Nothing here raises.

    The imports are inside the body, the idiom the queue module already uses for
    its own coordinator import: the coordinator reaches this module through
    `story_inspection`, and a module-scope import would close the cycle.
    """
    import story_coordinator

    try:
        # The three counts from the one derivation the run-time records take
        # theirs from, so a drop that is not a finding — an invocation that
        # wrote no findings artifact, a refused area suggestion — is counted
        # among the dropped and not among the findings in this mode as in
        # those.
        findings, filed, dropped = counts(report)
        entry = {
            "event": INSPECTION_EVENT,
            "timestamp": local_time.written(),
            "mode": MODE_BROAD,
            "findings": findings,
            "filed": filed,
            "dropped": dropped,
            "scope_files": report.scope_files,
            "invocations": report.invocations,
            # Written on every line rather than only where dedupe failed, so a
            # false is distinguishable from a line written before the field
            # existed. It is the whole of what makes "which inspections ran
            # without dedupe" a question one read of a tracked file answers,
            # once the report this printed has scrolled away. False where no
            # filed query was asked at all, which is `Report.dedupe_ran`'s own
            # reading of a report holding no dedupe entries.
            "dedupe_ran": report.dedupe_ran,
            # Written on every record for the reason `dedupe_ran` beside it
            # is: a boolean has a false to say, and absence would mean either
            # that or a line written before the field existed. False here is
            # an inspection that was not made — no invocation was made, or
            # every invocation for at least one scope came back with no
            # findings artifact, twice — which is the thing this log could not
            # previously be asked about, because such an inspection recorded
            # zero findings and read as one that looked and found nothing.
            "inspection_made": report.inspection_made,
        }
        if report.min_severity is not None:
            # The floor this inspection ran under, the one value its bounds
            # resolved; absent where it resolved none, rather than a default
            # nobody resolved.
            entry["min_severity"] = report.min_severity
        if report.cost_usd is not None:
            # Absent where nothing was reported, rather than zero: the same
            # distinction the schema states, made here by not writing the key.
            entry["cost_usd"] = report.cost_usd
        written = story_coordinator.append_history_records(
            harness_config.history_dir(target_root, config), entry, "", []
        )
    except Exception as error:  # noqa: BLE001 - a record that cannot be
        # written costs the record and nothing else
        return Recorded(detail=f"the record could not be written: {error}")

    if not written:
        return Recorded(detail=NO_LOG_DETAIL)
    try:
        # The segment is the one the append resolved for a record with no
        # story: named for the moment it was written, so it is read off what
        # was written rather than derived a second time.
        paths = record_paths(target_root, config, segment=written[0].parent)
        return commit_record_paths(target_root, paths, COMMIT_SUBJECT)
    except Exception as error:  # noqa: BLE001 - the commit is the record's
        # durability, never the inspection's
        return Recorded(written=True, committed=False,
                        detail=f"the record could not be committed: {error}")


def inspect(target_root: Path, config: dict, harness_root: Path, *,
            arguments=(), dry_run: bool = False,
            runner=agent_runner.run_agent) -> Report:
    """Inspect every scope, file what survives, and report what happened.

    The local queue is read once, then one invocation per scope, then one cap
    across all of them, then one `outbox.enqueue` per surviving brief. Returns
    what happened — including what the local index held, on every inspection
    and not only one where it held something — and prints nothing.

    `dry_run` reports exactly what an ordinary invocation would file and
    enqueues nothing: the scopes are inspected, the query is asked, the
    findings are validated and the cap is applied identically, and only the
    call into the queue is not made.

    The bounds are assumed already resolved by a caller that could refuse on
    them; `bounds` is that caller's half, and this one obeys whatever it is
    given.
    """
    bound, problem = bounds(config)
    if bound is None:
        # A caller that refuses on a bad bound never reaches here. One that did
        # not is given an inspection that made no invocation and filed nothing,
        # rather than one that quietly obeyed a default nobody wrote.
        return Report(dropped=(Drop(MALFORMED, problem),))

    covered = scopes(arguments, config)
    blocked = blocked_prefixes(harness_root)
    # Read once for the whole inspection rather than once per scope: the queue
    # is not scoped, and every scope asks it the same question.
    index = local_index(target_root, harness_root)

    found: list = []
    dropped: list = []
    dedupe: list = []
    costs: list = []
    suggestions: list = []
    unaccounted: list = []
    scope_files = 0
    invocations = 0
    for scope in covered:
        result = inspect_scope(
            scope, target_root, config, harness_root, bound, blocked, runner,
            index,
        )
        # What the scope actually made, rather than one per scope: a scope
        # whose first invocation produced no findings artifact was invoked
        # again, and a count of scopes would report the two invocations' summed
        # cost as one invocation's.
        invocations += result.invocations
        found.extend(result.found)
        dropped.extend(result.dropped)
        dedupe.append(result.dedupe)
        costs.append(result.cost_usd)
        suggestions.extend(result.area_suggestions)
        unaccounted.append(result.unaccounted)
        scope_files += result.scope_files

    merged_unaccounted = story_brief.merged(*unaccounted)
    filed, over = file_findings(
        target_root, found, bound.max_findings,
        # The floor the bounds resolved, applied here rather than at each
        # producer, so this mode and the narrow one — whether its briefs are
        # filed after a completed story or at the completion of a run that
        # inspected before its judging stage — file on one set of terms.
        min_severity=bound.min_severity, dry_run=dry_run,
        # The index read above every invocation, so a brief whose key this same
        # inspection is about to overwrite is still reported as a refile.
        failed=index.failed,
        # Each finding carries the answer its scope already had, so nothing
        # is asked again here.
        harness_root=harness_root,
        kinds_file=harness_config.brief_categories_file(
            target_root, config, harness_root),
    )
    dropped.extend(over)

    report = Report(
        scopes=covered,
        invocations=invocations,
        filed=tuple(filed),
        dropped=tuple(dropped),
        dedupe=tuple(dedupe),
        local_index=index,
        dry_run=dry_run,
        cost_usd=reported_total(costs),
        scope_files=scope_files,
        min_severity=bound.min_severity,
        area_suggestions=tuple(suggestions),
        unaccounted=merged_unaccounted,
        unaccounted_said=story_brief.unaccounted_report(
            merged_unaccounted, story_brief.kind_list(
                harness_root,
                harness_config.brief_categories_file(
                    target_root, config, harness_root))),
    )
    # Written last, and not by a dry run. Two reasons, and the second is the
    # one that decides it. A dry run's filed count is zero because filing was
    # switched off rather than because nothing survived, so a line carrying it
    # describes an inspection that never existed and is indistinguishable in
    # the log from one that found nothing worth filing. And the record is
    # committed, which is a change to the repository a developer asking for a
    # dry run has not asked for. The cost of leaving it out is one real spend
    # missing from the corpus, which is the cheaper of the two.
    if not dry_run:
        # Attached rather than printed, so the report can say on every real
        # inspection whether the record landed; a dry run's report keeps the
        # default, which says no record was attempted.
        report = replace(report, record=record(target_root, config, report))
    return report
