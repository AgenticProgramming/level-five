"""The Story Coordinator: deterministic execution of the story workflow.

The workflow definition says what should happen. The coordinator makes it
happen: it assembles context, invokes stage agents, saves state, and
routes execution from structured artifacts. It never reasons; every
decision here is a rule applied to a recorded fact.

The revert check defined below decides at one granularity, and it is worth
knowing before reading its verdict as more than it is: it reverts the whole
set of governed paths in a single run of the suite and decides on that one
result. So a set containing one forced repair is permitted *in full*, added
coverage in the other files of that set included, and a single file mixing a
forced repair with added coverage is not caught at all. The record names the
paths that were reverted, so a reader can see exactly what the decision
covered. Reading the diff remains the verifier's job; this check bounds a
class of edit, it does not audit one.

Its refusal does not stop the run, and that is not leniency: reaching a
refusal means the check built a clone with exactly those paths restored to
what the stage found and watched the suite pass in it, so undoing them in the
working tree reproduces a tree the harness has already proved good. The
coordinator restores them, keeps the stage's own version of each in the run
directory, records what it did, and the run continues. What still stops a run
is a check that reached no verdict — nothing was proved, so nothing may be
undone — and a file *created* under a governed path, against whose absence no
suite has ever been run.

A permission has a third disposition beside the two above, and it belongs to
the restriction rather than to the check. The check asks whether an edit was
needed; whether the stage was entitled to make it is a different question,
answered per sense by the table beside `_SENSES`. A stage confined by
`may_only_change` whose outside edit the suite needs has done another stage's
work: the edits are undone by the same restore the refusal uses, kept under
the same discarded directory, and recorded as permitted with a `routed` key
naming the confinement, under an event kind of their own. The tree then lacks
work it needs, which is what the next suite run turns red on and delivers to
the verifier to route. A create-restricted stage's necessary modification is
still permitted and left standing exactly as before.
"""
from __future__ import annotations

import functools
import hashlib
import json
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import agent_runner
import atomic_write
import exclusive_lock
import brief_key
import context_assembler
import git_remote
import harness_config
import held_answers
import item_update
import outbox_sweep
import story_inspection
import schema_validator
import story_parser
import suite_pass
import usage_limit_question
import worktrees


@dataclass
class RunState:
    story_id: str
    branch: str
    status: str = "running"
    current_stage: str = ""
    retry_count: int = 0
    verification_iterations: int = 0
    artifacts: list[str] = field(default_factory=list)
    # Everything below is defaulted so RunState(**json) still loads a state
    # file written before these fields existed, and empty means "not
    # established" everywhere it is read.
    #: The story artifact as this run first read it, so a refusal can say
    #: whether it has been amended since. It informs a message; it authorizes
    #: nothing.
    story_digest: str = ""
    #: The commit _escalate made on the story branch, empty when there was
    #: nothing to commit. Tells an escalation the harness committed from one a
    #: developer committed from one where nothing was committed.
    escalation_commit: str = ""
    #: The harness revision at the moment the run escalated.
    harness_revision: str = ""
    #: How many times the stage named by current_stage has re-run itself in
    #: place after a mechanical failure. The *live* count only, scoped
    #: implicitly by current_stage: it is reset every time a stage is entered
    #: other than by a self-route or by a continuation re-entering the stage it
    #: stopped in — a re-run of a check that could not run, or a paused run
    #: resumed in the stage it paused in, which keep the count the stage had —
    #: so nothing here accumulates across stages and nothing reads it to learn
    #: what happened earlier. A re-entry still zeroes it. How many times a
    #: stage self-routed over the run is a query against the history, where
    #: one `self-routed` entry per self-route names its stage.
    self_route_count: int = 0
    #: How many of those re-entries were bookkeeping — a required artifact
    #: missing, or one the freshness check read as a previous attempt's. Live
    #: state scoped by current_stage exactly as self_route_count is, and
    #: zeroed wherever that one is, so the two agree by construction rather
    #: than by two resets that match today. It is a *subset* of
    #: self_route_count and never a second total: the failure budget is spent
    #: by the difference between them, so a reader of state.json can say how
    #: many times the stage has run without reading prose. A stage whose
    #: workflow declares no bookkeeping budget leaves this at zero however it
    #: re-enters, which is what makes such a stage spend every cause exactly
    #: as it spent them before the split existed.
    bookkeeping_self_route_count: int = 0
    #: The entries of the retry guidance directing the attempt now running:
    #: every current_focus focus and every preserve_behavior string of the
    #: guidance the attempt that just ended actually wrote. Set where a retry
    #: is routed with freshly written guidance and cleared where a retry is
    #: routed without any, so the input to the defective-guidance check is
    #: state rather than a read of retry-history.json or the attempts/
    #: archive — every routing decision must be reconstructable from
    #: state.json and events.log. Empty means no guidance is in force, and a
    #: verification then routes exactly as a first verification does.
    guidance_in_force: list[str] = field(default_factory=list)
    #: How many correction passes this run has taken. Live *and* cumulative,
    #: unlike self_route_count: the budget is one pass per run, so the count
    #: is what makes termination a property rather than a hope, and it is
    #: saved and restored with the rest of the state so a resumed run cannot
    #: spend the pass a second time. A correction pass spends nothing a retry
    #: spends, so this is a separate count and neither reads nor writes
    #: retry_count.
    correction_pass_count: int = 0
    #: How many repair passes this run has taken. Cumulative for the run like
    #: correction_pass_count, and for the same reason: the budget the verifier
    #: stage declares is per run, and the count is what makes a repair the
    #: verifier keeps rejecting terminate rather than cycle. Saved and restored
    #: with the rest of the state so a resumed run cannot spend the pass again,
    #: and defaulted so a state file written before it existed still loads. A
    #: repair pass spends nothing a retry spends and neither reads nor writes
    #: retry_count.
    repair_pass_count: int = 0
    #: Which entry of the run is now executing: zero for the first, one after
    #: the first resume, and so on. A run is re-entered rather than restarted,
    #: and each re-entry opens an entry whose counter-keyed artifacts are kept
    #: under their own directory, so retry_count and verification_iterations
    #: can be reset without an earlier entry's evidence being written over.
    #: A paused run's resume and a re-run of a check that could not run open
    #: no entry: both continue the entry they stopped in, so this does not
    #: move for either. Defaulted like every field beside it, so a state file
    #: written before it existed still loads and reads as the first entry.
    resume_count: int = 0
    #: What the current entry's stage invocations have spent, in US dollars,
    #: summed from what each one reported — not everything the entry spent: an
    #: inspection's spend, before the judging stage or after a completed story,
    #: is recorded in cost.json and never added here, so in an entry where one
    #: spent money the entry's recorded spend is higher than this figure. This
    #: is the *live allowance*: it is
    #: what the run ceiling is compared against, so it is policy rather than
    #: accounting, and a resume that re-enters the run zeroes it exactly as it
    #: zeroes the other live counters — a human typing l5-run is the
    #: authorization to spend another allowance. A resume that continues the
    #: run in place — a paused run's, or a re-run of a check that could not
    #: run — leaves it where it stood. What the run cost is the record's
    #: question, and cost.json answers it across every entry; one name does
    #: not serve both. One number
    #: rather than one per stage, because the run ceiling is the only
    #: cumulative comparison the harness makes and no per-stage total is
    #: accumulated anywhere. Defaulted, so a state file written before it
    #: existed still loads.
    entry_cost_usd: float = 0.0
    #: Whether this run stopped because a cost ceiling was reached. Recorded so
    #: the unchanged-since-escalation guard can be skipped on a resume: that
    #: guard refuses a resume when the story, the branch and the harness are
    #: all unchanged, which is exactly the state a run stopped on cost is in,
    #: and refusing it would refuse the resume this ceiling exists to allow.
    #: Cleared by the resume, like the allowance it accompanies.
    stopped_on_cost: bool = False
    #: The name of the workflow definition this run loaded. Recorded so a
    #: resume loads the same definition it was executing rather than
    #: re-resolving the choice: amending the story artifact to name another
    #: workflow must not change what an interrupted run is resumed under, and
    #: the run's own record is the only thing that can say so. Defaulted like
    #: every field beside it, so a state file written before it existed still
    #: loads and reads as no recorded workflow — which resolves exactly as a
    #: fresh run does.
    workflow: str = ""
    #: The declared suite run that failed and has not been superseded: the
    #: stage, the attempt, the try, the recorded scope, the exit code, and the
    #: retained result and output paths of that run — everything a refusal has
    #: to name, so the failure is reconstructable from state.json alone. Written
    #: where a declared suite run fails and the run advances, so the failure is
    #: outstanding from the moment it happens, and cleared only by a later green
    #: run — declared or clean-clone — whose recorded scope shadows it. A resume
    #: does not clear it: it is
    #: evidence that a failure is unrepaired rather than a live allowance, so it
    #: is restored with the rest of the state while the live counters beside it
    #: are zeroed. What a resume does do is repoint its two paths: the retained
    #: pair moves under the entry directory the resume opens, and the record
    #: follows it through repoint_outstanding_failure, so result_path and
    #: output_path name the pair where it now stands — still run-relative and
    #: absolute respectively — and every line composed from the record names a
    #: path that holds the file. That is the one way this field departs from
    #: retry-history.json, whose moved archive path is resolved by the log and
    #: never rewritten: this is a live pointer the coordinator routes on and
    #: reads back into prose, not append-only evidence. Defaulted like every
    #: field above, so a state file written before it existed loads and reads
    #: as no failure outstanding.
    unshadowed_suite_failure: dict = field(default_factory=dict)
    #: The check after a stage that could not run, when that is why the run
    #: stopped: which check it was, the stage whose work it was checking, and
    #: which of that stage's conditional artifacts the stage's turn wrote —
    #: the one answer the pre-turn snapshot gave, which exists only in memory
    #: and is made of file times a fresh checkout rewrites. Written onto the
    #: state at the stop, in the save `_escalate` makes, by
    #: `record_unrun_check`. A resume of a run carrying it re-runs that check
    #: and the ones after it without invoking the stage's agent, where the
    #: story and the branch are exactly as the stop left it, and is not put to
    #: the nothing-has-changed guard; otherwise it re-enters the stage and the
    #: record is removed. On a re-run it is removed, with a save, as soon as
    #: the check it names answers — including where that check finds nothing
    #: to decide — and in every other way the re-run's first iteration can end
    #: without it answering: before the loop enters another stage or re-runs
    #: this one, when the loop ends, and in any stop but that check failing to
    #: run again, which writes it afresh. A check that ran and failed writes
    #: none.
    #: Defaulted, so a state file written before it existed loads as carrying
    #: none and resumes exactly as it always did.
    unrun_check: dict = field(default_factory=dict)
    #: Whether this run stopped on an operating-system error from its first
    #: write onward: something it had to write could not be written — a full
    #: disk, most often — or any other OSError the run met, such as an agent
    #: executable that could not be started; and whether a completion ended
    #: escalated because a write before its commit failed or git refused the
    #: commit. Recorded by the stop at run_story's boundary and by the
    #: completion so the unchanged-since-escalation guard's call site exempts
    #: the resume: what clears such a stop — freeing the disk, putting the
    #: executable back — changes nothing the guard compares, and the resume is
    #: exactly what the stop exists to allow. A completion stopped by a defect
    #: in the harness's own code is not recorded here. Read off this record and
    #: never off the reason's text, and cleared where a resume re-enters the
    #: recorded stage. Defaulted, so an older state file loads as carrying no
    #: such stop.
    stopped_on_failed_write: bool = False
    #: The stage a verdict judging the work unfinishable by retry named as
    #: where a resume should enter once its blocker is cleared, where the
    #: loaded workflow defines it; empty where no verdict named one, and where
    #: one named a stage the workflow does not define. A resume given no
    #: --stage enters it, ahead of the stage the run stopped at; the resume
    #: that re-enters clears it, so a later stop resumes where that stop
    #: recorded, and a refused resume leaves it in place. Defaulted, so a
    #: state file written before it existed loads as naming none.
    recorded_resume_stage: str = ""
    #: What the latest re-entry decided for the latest pass record of each
    #: kind: one mapping per record, naming the kind, the pass, the entry that
    #: wrote it, the two pass counts it recorded, the entry it was carried
    #: into, whether it carries, and why. A carried record is live on the
    #: first attempt of that entry while both counts equal the state's, which
    #: `pass_record_is_live` reads here; an ended one is live nowhere. Empty
    #: where no re-entry has decided anything. Defaulted, so an older state
    #: file loads as carrying none.
    pass_carry: list = field(default_factory=list)
    #: The note of a fix to start: where a correction pass, a repair pass or
    #: a retry is routed, the stage it enters, the entry and attempt whose
    #: verdict asked for the fixes, the inspection artifact accounting them,
    #: and the entries that carry them. Saved where routed and cleared, with a
    #: save, where `story_inspection.record_started_fixes` is called, so a
    #: stop no longer loses it; a pass that ends at a resume takes its note
    #: with it. Empty where no fix is waiting to start. Defaulted, so an older
    #: state file loads as noting none.
    fix_to_start: dict = field(default_factory=dict)
    #: The stage the current entry's resume record is due to: set by the
    #: re-entry of an escalated or crashed run beside the record's write, and
    #: emptied at the stage loop's head, in the save the head already makes,
    #: at the first iteration that runs any other stage. Every invocation of
    #: that stage until then is given the record, read back off
    #: resume_record_file(resume_count) — whether the run waited out a pause
    #: in place, paused and was continued by a later process, or re-ran a
    #: check that could not run — because every path reads this one fact off
    #: the state rather than off the memory of the process that wrote the
    #: record. The re-entry's and the loop's, never the pause's: a pause and a
    #: re-run write nothing here. Defaulted, so a state file written before it
    #: existed loads as giving no stage the record, and such a run continues
    #: as it did.
    resume_record_stage: str = ""


@dataclass(frozen=True)
class StoryReading:
    """The run's one reading of a story artifact: the parse and its problems."""

    parsed: dict | None
    problems: list[str]


def read_story(story_text: str, harness_root: Path | None = None) -> StoryReading:
    """Read a story artifact once, structurally, and report what is wrong.

    The story is parsed with schemas/story.schema.json steering the parse,
    then the parsed structure is validated against that same schema, so the
    shape the planner is asked to produce and the shape enforced here are one
    file. A parse failure is a single line-numbered message; a structural
    failure is one message per offending path.

    The parse is returned rather than discarded: it is the only reading of the
    artifact the run makes, and every structural value the coordinator derives
    from a story comes from it.
    """
    schema = schema_validator.load_schema("story", harness_root)
    try:
        parsed = story_parser.parse(story_text, schema)
    except story_parser.StoryParseError as error:
        return StoryReading(None, [str(error)])
    return StoryReading(parsed, schema_validator.validate(parsed, schema))


#: The longest story title this harness prints beside a story id. The bound
#: keeps an id and its title inside a conventional terminal line, so a message
#: naming both stays one line at the width a developer is most likely reading
#: at. It is bounded at the point it is printed rather than trusted because a
#: title is prose an agent wrote: nothing about the story contract constrains
#: its length or forbids it a newline, and a message assembled from it is a
#: message whose shape the planner would otherwise decide.
PRINTED_TITLE_MAX_LENGTH = 60


def story_title(story: dict | None) -> str:
    """The story's title, collapsed to one line and bounded for printing.

    The one reader of a story artifact's title for the messages that name a
    story beside its id. Whitespace runs collapse to single spaces, so a title
    carrying a newline prints as one line; a title longer than the bound is cut
    to it and ended with a single-character ellipsis.

    An absent parse, a parse carrying no story mapping and a story carrying no
    title all answer with the empty string, so a caller that could not read a
    title names the story by its id alone rather than by a placeholder.
    """
    if not isinstance(story, dict):
        return ""
    inner = story.get("story")
    if not isinstance(inner, dict):
        return ""
    title = inner.get("title")
    if not isinstance(title, str):
        return ""
    collapsed = " ".join(title.split())
    if len(collapsed) <= PRINTED_TITLE_MAX_LENGTH:
        return collapsed
    return collapsed[:PRINTED_TITLE_MAX_LENGTH] + "…"


#: The top-level field a story plan records each gap it leaves in, with the
#: developer's reason for leaving it. Spelled once here, where its readers
#: are, so plan validation and the approval's short screen cannot name the
#: list two ways. No check, routing or pre-flight decision in a run reads it; a
#: stage sees it only in the story text it is handed whole.
GAPS_LEFT = "gaps_left"


def gaps_left(story: dict | None, *, strict: bool = False) -> list[str] | None:
    """The gaps a story plan leaves, each on one line, from a parse.

    Beside story_title and for the same callers: the approval's short screen
    counts the gaps from the one reading of each artifact it already makes for
    the title, and plan validation reads them here too, so what is checked is
    what the developer is told the plan leaves. Each entry is whole — nothing
    is cut — with its whitespace runs collapsed so it reads as one line.

    Read defensively, as story_title reads a title: an absent parse, a parse
    that is not a mapping, a field that is not a list, and an entry that is
    not a string all read as nothing, so a story leaving no gap and a story
    whose gaps could not be read both answer with an empty list. With
    `strict`, which is how the approval's short screen asks, each of those
    answers with None instead — a list holding anything but strings among
    them — so the screen can say the gaps could not be read rather than count
    them as none; a plan recording no gaps answers with an empty list either
    way. A parse failing its schema is the validation's to report, not this
    reader's.
    """
    unreadable = None if strict else []
    if not isinstance(story, dict):
        return unreadable
    if GAPS_LEFT not in story:
        return []
    entries = story[GAPS_LEFT]
    if not isinstance(entries, list):
        return unreadable
    if strict and not all(isinstance(entry, str) for entry in entries):
        return unreadable
    return [" ".join(entry.split()) for entry in entries if isinstance(entry, str)]


def story_digest(story_text: str) -> str:
    """A digest of the story artifact exactly as the run was given it.

    Taken from the same text read_story was handed, so the digest and the
    reading describe one artifact. It is recorded on state.json at run start
    for one purpose: a refusal to resume can say whether the story has been
    amended since the run escalated. It never authorizes or triggers a resume —
    an incidental edit to a story must not silently restart a run.
    """
    return hashlib.sha256(story_text.encode("utf-8")).hexdigest()


#: The one kind the resolution walk recognises, and the one it stops at.
#: Everything else is a link to follow, and what any other kind means is
#: settled by the schema that declares it and by what a lookup can answer for
#: it, never here.
HUMAN = "human"

MANDATE_MAX_DEPTH_KEY = "mandate_max_depth"

#: How many links the walk follows when the target configures no bound. A
#: count of hops rather than a duration: the bound exists because a chain that
#: cannot terminate is refused rather than followed, and raising it only
#: decides how long the harness spends discovering that.
DEFAULT_MANDATE_MAX_DEPTH = "8"


def mandate_max_depth(config: dict) -> int:
    """The configured bound on the resolution walk, as a count of hops.

    Read as the string `load_config` produces, because the config parser
    coerces nothing, and parsed here. A value that is not a non-negative
    integer falls back to the default rather than bounding the walk by
    something that is not a count: the bound decides only how long a walk that
    is not going to terminate is followed, so a bad value must not be able to
    make an unresolvable chain resolve.
    """
    configured = config.get(MANDATE_MAX_DEPTH_KEY, DEFAULT_MANDATE_MAX_DEPTH)
    try:
        bound = int(str(configured))
    except (TypeError, ValueError):
        return int(DEFAULT_MANDATE_MAX_DEPTH)
    return bound if bound >= 0 else int(DEFAULT_MANDATE_MAX_DEPTH)


@dataclass(frozen=True)
class MandateResolution:
    """What a resolution walk reached, or the problems that stopped it.

    `kind` and `identity` describe the terminating source and are empty when
    the walk did not terminate; `problems` is empty exactly when it did. The
    walk composes no message about itself beyond the problems, so the caller
    decides the wording around them.
    """

    kind: str
    identity: str
    hops: int
    problems: list[str]

    @property
    def resolved(self) -> bool:
        return not self.problems


def resolve_mandate(mandate, lookup, maximum: int) -> MandateResolution:
    """Follow a mandate's source until a kind of human is reached.

    `lookup` is handed a source the walk cannot terminate on and answers with
    the mandate that source carries, or answers nothing at all. Answering
    nothing is an id that did not resolve rather than a permission, which is
    the whole of the bias here: the walk refuses on anything it cannot
    establish and permits only on positive evidence of a human.

    Four things stop it, and each is its own problem so a reader of the
    message can tell which happened: there is no block to resolve, an id that
    nothing answered for, a return to an id already visited, and a chain
    longer than `maximum`. A repeat visit is recognised before the bound is
    compared, so a chain that comes back to itself says it is a cycle rather
    than reporting whichever of the two a small bound happened to reach first.

    A kind of human terminates in one hop with the lookup never called, so a
    mandate conferred directly by a person reaches nothing at all.
    """
    if not isinstance(mandate, dict):
        return MandateResolution(
            "",
            "",
            0,
            [
                "there is no mandate to resolve: nothing recorded what "
                "conferred the right to run this work"
            ],
        )
    visited: list[str] = []
    current = mandate
    hops = 0
    while True:
        source = current.get("source")
        source = source if isinstance(source, dict) else {}
        kind = source.get("kind", "")
        if kind == HUMAN:
            return MandateResolution(kind, current.get("conferred_by", ""), hops, [])
        hops += 1
        identifier = source.get("id")
        if not isinstance(identifier, str) or not identifier:
            return MandateResolution(
                "",
                "",
                hops,
                [
                    f"the source of kind '{kind}' carries no id, so there is "
                    f"nothing to resolve it through and no way to reach a "
                    f"source whose kind is '{HUMAN}'"
                ],
            )
        if identifier in visited:
            return MandateResolution(
                "",
                "",
                hops,
                [
                    f"the chain of sources returns to id '{identifier}', which "
                    f"it has already visited: it is a cycle, and following it "
                    f"further cannot reach a source whose kind is '{HUMAN}'"
                ],
            )
        visited.append(identifier)
        if hops > maximum:
            return MandateResolution(
                "",
                "",
                hops,
                [
                    f"the chain of sources is longer than "
                    f"{MANDATE_MAX_DEPTH_KEY} ({maximum}) and has not reached "
                    f"a source whose kind is '{HUMAN}'"
                ],
            )
        answered = lookup(source)
        if not isinstance(answered, dict):
            return MandateResolution(
                "",
                "",
                hops,
                [
                    f"the id '{identifier}' named by the source of kind "
                    f"'{kind}' did not resolve: nothing answered for it"
                ],
            )
        current = answered


def resolves_nothing(source: dict) -> dict | None:
    """The lookup this deployment hands the walk: it answers for nothing.

    A fact about the deployment rather than about the walk. This harness has
    no store a non-human source could be fetched from, so every source the
    walk cannot terminate on is an id that did not resolve. A deployment that
    acquires such a store passes a lookup that answers, and the walk is
    unchanged by it.
    """
    return None


#: The workflow key declaring what a stage may not *add* to. A path at or
#: beneath one of its prefixes is governed; a path outside all of them is not.
CREATE_RESTRICTION = "may_not_create"

#: The workflow key confining a stage's repository writes to the prefixes it
#: names. It is the mirror image of the key above: a path *outside* every named
#: prefix is governed, and a path at or beneath one of them is not.
CONFINEMENT = "may_only_change"


def _inside(prefix: str, path: str) -> bool:
    """Whether `path` is at or beneath a confinement prefix or a granted value.

    A value ending in a slash is a directory and covers everything beneath it;
    any other value is exactly one file and covers only the identical path.
    This is the one reading of what a value covers: `grant_covers` is defined
    in terms of it rather than beside it, so a confinement and a grant cannot
    come to disagree about what a slash-less value means.
    """
    if prefix.endswith("/"):
        return path.startswith(prefix)
    return path == prefix


@dataclass(frozen=True)
class StageRestriction:
    """One declared restriction on where a stage may write, and what it means.

    A restriction carries its stage, the prefix it is named for, its sense, and
    the predicate deciding whether it governs a given path — so every reader
    asks `governs` rather than matching a prefix itself, and neither the
    coordinator's enforcement path nor the plan-time checks need a conditional
    on which sense they are looking at. Adding a sense is adding a member of
    `_SENSES` below; no reader changes.

    `prefixes` is the whole list the declaration this restriction came from
    named, because a confinement is a statement about that list rather than
    about any one of its members: a stage confined to two directories is
    governed only outside *both*, while the restriction is still reported once
    per declared prefix so a reader meets each one in its own wording.
    """

    stage: str
    prefix: str
    sense: str
    prefixes: tuple[str, ...]

    def governs(self, path: str) -> bool:
        """Whether this restriction has anything to say about this path.

        A create restriction speaks for its own prefix alone: a stage
        restricted from two directories is governed beneath each of them
        independently, and reading the group would make one prefix's
        restriction claim a path only its sibling covers. A confinement is the
        opposite and has to read the group, because being confined to two
        directories means being governed only outside *both*.

        A prefix not ending in a slash is exactly that file, not a directory
        whose name it happens to be: `.harness/docs/ARCHITECTURE.md` confines a
        stage to that one file, so `.harness/docs/ARCHITECTURE.md.bak` is
        governed rather than read as inside it. That is the meaning `grant_covers`
        already gives a slash-less value and the meaning the `:(exclude,top)`
        pathspec the baseline capture builds already has; a prefix ending in a
        slash keeps its directory meaning. A confinement decides `inside` per
        prefix rather than by `startswith`, so a slash-less prefix admits only
        the identical path.
        """
        if self.sense == CREATE_RESTRICTION:
            return path.startswith(self.prefix)
        return not any(_inside(prefix, path) for prefix in self.prefixes)

    @property
    def wording(self) -> str:
        """The restriction stated as the workflow declares it, in one sentence.

        Composed here so a prompt, a plan-time refusal and a run-time
        escalation state the same restriction identically rather than in three
        spellings that agree today.
        """
        return f"{self.stage} {_SENSES[self.sense]} {self.prefix}"

    @property
    def routes_necessary_edits(self) -> bool:
        """Whether a governed edit the revert check finds necessary is routed
        rather than permitted.

        The check asks whether an edit was needed; whether the stage was
        entitled to make it is a different question, and the answer depends on
        the sense. A confinement says the stage's work is what lies inside its
        prefixes, so a necessary edit outside them is another stage's work
        that this stage did — needed by the tree, and not this stage's to
        leave standing. A create restriction says only what the stage may not
        add; a modification it was forced into is maintenance of something it
        may own, and stands. Read off `_ROUTES_NECESSARY_EDITS` so no call
        site compares the sense; adding a sense is adding a row there.
        """
        return _ROUTES_NECESSARY_EDITS[self.sense]

    @property
    def governs_modifications(self) -> bool:
        """Whether this restriction governs a change to a file that exists.

        A confinement governs every write outside its prefixes, whether the
        file is there or not: modifying an existing file outside the lane is
        exactly what it forbids. A create restriction governs only a creation,
        so a change to a file that already exists beneath its prefix is
        maintenance the stage may own — which is the reading the ownership
        check and the revert check already take, since the first reads
        `created` alone and the second decides a modification by reverting
        it. The scope-extension bound reads this so it asks the same question
        the enforcement asks, rather than treating a stage forbidden to create
        somewhere as forbidden to change anything there. Read off
        `_GOVERNS_MODIFICATIONS` so no call site compares the sense; adding a
        sense is adding a row there.
        """
        return _GOVERNS_MODIFICATIONS[self.sense]


#: How each sense reads in prose, keyed by the workflow key that declares it.
#: The one place a restriction's words are written; `StageRestriction.wording`
#: is its only reader.
_SENSES = {
    CREATE_RESTRICTION: "may not create files under",
    CONFINEMENT: "may only change files under",
}

#: Whether a necessary edit under each sense is routed rather than permitted,
#: keyed as `_SENSES` is. `StageRestriction.routes_necessary_edits` is its
#: only reader, and a sense declared in one table and not the other fails
#: loudly there rather than falling through to either disposition.
_ROUTES_NECESSARY_EDITS = {
    CREATE_RESTRICTION: False,
    CONFINEMENT: True,
}

#: Whether each sense governs a modification of a file that already exists,
#: keyed as `_SENSES` is. A confinement does; a create restriction governs
#: only a creation. `StageRestriction.governs_modifications` is its only
#: reader, and a sense declared in `_SENSES` and not here fails loudly there
#: rather than falling through to either reading.
_GOVERNS_MODIFICATIONS = {
    CREATE_RESTRICTION: False,
    CONFINEMENT: True,
}


def restrictions_on(stage: dict) -> list[StageRestriction]:
    """One stage's declared restrictions, in the order the senses are declared.

    The per-stage accessor the coordinator's enforcement path reads, so the
    ownership check, the revert check and the baseline capture are driven by
    the same derivation plan time reads rather than by a second reading of a
    declaration key at the call site.
    """
    return [
        StageRestriction(stage["name"], prefix, sense, tuple(prefixes))
        for sense in _SENSES
        for prefixes in [stage.get(sense, [])]
        for prefix in prefixes
    ]


def stage_restrictions(stages: list[dict]) -> list[StageRestriction]:
    """The workflow's declared path restrictions, in declared order.

    The mapping from a stage to what it may not write is derived here and
    nowhere else, so the exception cross-check below, the coordinator's
    enforcement path, the baseline capture, both plan-time checks in
    plan_validation and the planner injection read one derivation rather than
    several copies of it that can disagree. No stage name, no prefix and no
    sense conditional is written in any of them; all of it comes off the loaded
    workflow definition and travels in the restriction.
    """
    return [
        restriction for stage in stages for restriction in restrictions_on(stage)
    ]


def stage_exception_problems(story: dict, stages: list[dict]) -> list[str]:
    """Cross-check a story's stage exceptions against the loaded workflow.

    read_story answers whether a story conforms to its schema. This answers
    the separate question the schema cannot: whether an exception means
    anything against the workflow this run actually loaded. An exception
    naming a stage that does not exist, or granting a path its stage was
    never restricted on, grants nothing — a planning error rather than a
    harmless one, so both refuse the run. Stage names and prefixes come from
    the workflow definition; none is named here.

    A grant is accepted when one of that stage's restrictions *governs* the
    granted value, which is the same question the ownership check and the
    revert check ask of a path — so what a grant may name is decided by the
    restriction rather than by a prefix comparison written here, and each sense
    accepts what it governs: a create restriction accepts a value at or beneath
    a declared prefix, so a grant may name a single file, or a directory,
    beneath one rather than only the whole prefix; a confinement accepts a
    value outside every prefix it names, which is where that stage's writes are
    governed. Widening what is accepted narrows nothing: a whole-prefix grant
    keeps its meaning and its effect on both checks. A value no restriction
    governs is still refused with the message it prints today — a grant that
    lifts nothing grants nothing — as is a stage the loaded workflow does not
    define.
    """
    restricted: dict[str, list[StageRestriction]] = {
        stage["name"]: [] for stage in stages
    }
    for restriction in stage_restrictions(stages):
        restricted[restriction.stage].append(restriction)
    problems = []
    for index, exception in enumerate(story.get("stage_exceptions", [])):
        name, granted = exception["stage"], exception["create"]
        if name not in restricted:
            problems.append(
                f"$.stage_exceptions[{index}]: names stage '{name}', which the "
                f"loaded workflow does not define"
            )
        elif not any(
            restriction.governs(granted) for restriction in restricted[name]
        ):
            problems.append(
                f"$.stage_exceptions[{index}]: grants '{granted}' to stage "
                f"'{name}', which was never restricted from creating it"
            )
    return problems


def _clean_clone_route(stage: dict) -> context_assembler.RetryRoute | None:
    """The route a clean-clone failure on this stage takes, if it declares one.

    The clean-clone declaration names both artifacts of that check — the
    result it writes and the stage a failure routes to — so one key still
    turns the whole check on and its route is held to the same pre-flight as
    the categories the verifier chooses between. It is not one of those
    categories: nothing chooses it, so it carries no `when` and is never
    rendered into a prompt.
    """
    declaration = stage.get("clean_clone")
    if not isinstance(declaration, dict) or "retry_stage" not in declaration:
        return None
    return context_assembler.RetryRoute(
        stage["name"], "clean_clone", declaration["retry_stage"], ""
    )


def retry_routing_problems(stages: list[dict]) -> list[str]:
    """Check every route the workflow declares against the workflow itself.

    A route is validated when the workflow loads rather than when a retry
    happens, because a table naming a stage that does not exist is a defect
    in the definition and a run that discovers it three stages in has
    already spent an implementer, a tester and a verifier on it.

    Two problems, and they are the only two a definition can state without
    knowing what any run will do. A destination the workflow does not define
    cannot be routed to at all. A destination at or after the stage that
    declares the route routes *forward*, which would carry the run past the
    verification that sent it back — the retry would never be checked.

    Both the retry_routing entries and the clean-clone route are held to it.
    No category name and no destination is written here; both come off the
    loaded workflow definition.
    """
    names = [stage["name"] for stage in stages]
    declared = list(context_assembler.retry_routes(stages))
    declared += [
        route for route in map(_clean_clone_route, stages) if route is not None
    ]
    problems = []
    for route in declared:
        if route.stage not in names:
            problems.append(
                f"the '{route.category}' route on stage '{route.declared_by}' "
                f"names stage '{route.stage}', which the loaded workflow does "
                f"not define"
            )
        elif names.index(route.stage) >= names.index(route.declared_by):
            problems.append(
                f"the '{route.category}' route on stage '{route.declared_by}' "
                f"names stage '{route.stage}', which does not sit before it; "
                f"routing forward would skip verification"
            )
    return problems


def self_route_problems(stages: list[dict]) -> list[str]:
    """Check every declared self-route budget against what a budget can be.

    Both budgets, on the same terms and in the same loop: a stage may declare
    a bookkeeping budget beside its failure budget, and a bookkeeping budget
    that is not a count cannot be spent any more than a failure one can, so a
    definition declaring an unspendable one is refused at pre-flight rather
    than discovered mid-run.

    Beside `retry_routing_problems` and for its reason: a budget that is not a
    count is a defect in the definition, every run under that definition has
    it, and discovering it at the first mechanical failure has already spent
    the stages before it.

    A stage that declares nothing is not checked — declaring no budget is the
    normal case and means the stage escalates on a mechanical failure exactly
    as it always has. A declared value must be a non-negative integer: zero is
    a deliberate declaration of no budget and is accepted, a negative one is a
    count that cannot be spent, and `True` is not a budget however much Python
    is willing to treat it as one. No stage name and no budget value is written
    here; both come off the loaded workflow definition.
    """
    problems = []
    for stage in stages:
        for key in (SELF_ROUTE_BUDGET_KEY, BOOKKEEPING_SELF_ROUTE_BUDGET_KEY):
            if key not in stage:
                continue
            budget = stage[key]
            if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
                problems.append(
                    f"stage '{stage['name']}' declares {key} "
                    f"{budget!r}, which is not a non-negative integer"
                )
    return problems


def correction_pass_problems(stages: list[dict]) -> list[str]:
    """Check the correction-pass declaration's entry stage against the workflow.

    Beside `retry_routing_problems` and `self_route_problems`, and for their
    reason: a declaration naming a stage the workflow does not define is a
    defect every run under that definition carries, and a run that discovers
    it only when a passing verdict happens to carry a correctable finding has
    spent the whole workflow first — and discovers it at the one moment
    everything else went right.

    The cross-check is the one the coordinator already makes against a story's
    `stage_exceptions`: the named stage must be among the stages the loaded
    workflow defines. A declaration that names none at all is the same defect
    said differently, because the entry stage is what the declaration is for.
    A workflow carrying no declaration is not checked — that is how the whole
    mechanism is switched off. No stage name is written here; it comes off the
    loaded definition.

    The budget is checked here too, and **zero is accepted where the repair
    pass beside it refuses zero**. The asymmetry is what a zero means to each.
    A declared correction budget of zero is a switch read at its other end: the
    mechanism is on, no pass may be routed, and the findings are recorded in
    the spent-budget event and abandoned to the backlog, which is a deliberate
    setting a target can want. An *absent* or unusable budget is not a setting
    at all — nobody declared an allowance — and `pass_budget` answers zero for
    it, so every reader downstream reads a definition defect as an allowance
    that has been spent: the run completes, and every finding the verdict
    named for a correction is recorded as abandoned by an allowance that was
    never declared. That is a run continuing in a degraded state on a
    definition no run under it could ever use, so it stops here instead, where
    it costs a refused run rather than a whole workflow. What counts as a
    budget at all is `_is_a_pass_budget`, shared with the repair pass's check
    and with `pass_budget`; only the reading of zero is this check's own.
    """
    declaration = correction_pass_declaration(stages)
    if not declaration:
        return []
    names = [stage["name"] for stage in stages]
    entry = declaration.get("stage")
    if entry is None:
        return [
            "the correction_pass declaration names no stage to enter at; it "
            f"must name one of: {', '.join(names)}"
        ]
    if entry not in names:
        return [
            f"the correction_pass declaration names stage '{entry}', which "
            f"the loaded workflow does not define; it defines: "
            f"{', '.join(names)}"
        ]
    budget = declaration.get("budget")
    if not _is_a_pass_budget(budget):
        return [
            f"the correction_pass declaration carries the budget {budget!r}, "
            f"which is not a non-negative integer; a declared zero means no "
            f"pass may be routed, and a missing or unusable one would be read "
            f"as an allowance that is already spent"
        ]
    return []


def repair_pass_problems(stages: list[dict]) -> list[str]:
    """Check the repair-pass declaration against the workflow that carries it.

    Beside `correction_pass_problems`, and for its reason: a declaration every
    run under the definition would trip on is refused before any run state is
    created rather than at the one moment everything else went right. Two
    things a definition can be wrong about here. The budget must be a positive
    integer, because a budget that is not a count cannot be spent and a budget
    of zero is a declaration that should have been left out. And the stage
    declaring the pass must declare a retry_routing table, because a repair
    pass names no entry stage of its own: each finding's category is looked up
    in that table exactly as a failed verdict's retry_target is, so a stage
    with no table has nowhere to send a repair. A workflow carrying no
    declaration is not checked — that is how the mechanism is switched off.
    No stage name is written here; it comes off the loaded definition.
    """
    problems: list[str] = []
    for stage in stages:
        declaration = stage.get("repair_pass")
        if not declaration:
            continue
        budget = declaration.get("budget")
        # Through the shared predicate plus this check's own reading of zero,
        # so what counts as a budget at all is one rule and only the zero
        # differs between the two passes.
        if not _is_a_pass_budget(budget) or budget < 1:
            problems.append(
                f"stage '{stage['name']}' declares a repair_pass budget of "
                f"{budget!r}, which is not a positive integer"
            )
        routes = (stage.get("on_failure") or {}).get("retry_routing") or {}
        if not routes:
            problems.append(
                f"stage '{stage['name']}' declares a repair_pass but no "
                f"retry_routing table, so a repairable finding's category "
                f"has nothing to resolve against"
            )
    return problems


def _is_a_ceiling(value) -> bool:
    """Whether a declared ceiling is a value a ceiling can take.

    A non-negative number, and not a bool: `isinstance(True, int)` holds, so a
    bare number test would accept a declaration of `true` as a ceiling of one
    dollar. Zero is accepted and means a deliberate refusal to run at all,
    which is a different declaration from making none.
    """
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and value >= 0
    )


def cost_ceiling_problems(workflow: dict) -> list[str]:
    """Check every declared cost ceiling against what a ceiling can be.

    Beside `retry_routing_problems` and `self_route_problems`, and for their
    reason: a ceiling that is not a number cannot be compared or handed to an
    invocation, every run under that definition carries the defect, and
    discovering it at the first stage has already spent one.

    Two ceilings are checked, the workflow's own `max_run_cost_usd` and each
    stage's `max_execution_cost_usd`. A definition declaring neither is not
    checked at all — absent means unbounded, which is the behaviour every
    workflow had before ceilings existed. The sibling `_reason` keys are not
    read here or anywhere else; they record the judgement where a reader of
    the definition meets the number.
    """
    problems = []
    if "max_run_cost_usd" in workflow:
        ceiling = workflow["max_run_cost_usd"]
        if not _is_a_ceiling(ceiling):
            problems.append(
                f"workflow '{workflow.get('name')}' declares max_run_cost_usd "
                f"{ceiling!r}, which is not a non-negative number"
            )
    for stage in workflow.get("stages", []):
        if "max_execution_cost_usd" not in stage:
            continue
        ceiling = stage["max_execution_cost_usd"]
        if not _is_a_ceiling(ceiling):
            problems.append(
                f"stage '{stage['name']}' declares max_execution_cost_usd "
                f"{ceiling!r}, which is not a non-negative number"
            )
    return problems


def effort_problems(workflow: dict) -> list[str]:
    """Check every declared effort against the levels the CLI accepts.

    Beside `cost_ceiling_problems`, and for its reason: a level the CLI does
    not accept is a defect every invocation under that definition carries, so a
    typo is refused before a stage is spent on it rather than failing each
    invocation in turn. A definition declaring no effort anywhere is not
    checked at all — absent means the CLI's own default, which is what every
    invocation did before the key existed.

    Two places declare one: a stage's own `effort`, and the `effort` on a
    stage's `inspection` block, which is the pre-stage inspection's rather than
    that stage's. Both are held to the same set, and the acceptable levels come
    from `agent_runner.EFFORT_LEVELS` rather than being restated here — that
    module is the one that talks to the CLI, so the vocabulary has one home and
    this check reads it.

    The sibling `effort_reason` keys are not read here or anywhere else; they
    record the judgement where a reader of the definition meets the value.
    """
    accepted = agent_runner.EFFORT_LEVELS
    problems = []
    for stage in workflow.get("stages", []):
        declared = [("effort", stage.get("effort"))] if "effort" in stage else []
        inspection = stage.get("inspection")
        if isinstance(inspection, dict) and "effort" in inspection:
            declared.append(("inspection effort", inspection["effort"]))
        for what, level in declared:
            if level not in accepted:
                problems.append(
                    f"stage '{stage.get('name')}' declares {what} {level!r}, "
                    f"which is not one of the levels the CLI accepts: "
                    f"{', '.join(accepted)}"
                )
    return problems


#: The name of the stage that judges the work: the one stage name the harness
#: itself keys on. The verdict branch of `run_story` reads its verdict when the
#: stage of this name has run, and `inspection_declaration_problems` admits an
#: inspection declaration on this stage and on no other. Declared once, so the
#: two cannot come to disagree about which stage judges, and read by the test
#: fixtures that build a workflow whose run must reach a verdict rather than
#: restated there.
VERIFYING_STAGE = "verifier"

#: The key a stage's inspection declaration names its findings artifact under:
#: the run-directory artifact the inspection writes for the judging stage to
#: read. It is the key every check declaration beside it names its result
#: under, and the one every reader of the inspection declaration takes the
#: artifact from; it is named here so the declaration check can say which key
#: a declaration left empty.
INSPECTION_RESULT_KEY = "result"


def inspection_declaration_problems(workflow: dict) -> list[str]:
    """Check that a workflow declares an inspection, if at all, once and on
    the stage that judges the work, naming its findings artifact.

    Beside `effort_problems`, and refused before the run creates anything for
    its reason: a declaration the run cannot honour is a defect every run under
    that definition carries. Three things are wrong with a declaration, and
    each is named with the stage concerned.

    - It sits on a stage other than `VERIFYING_STAGE`. No shipped prompt shows
      any other stage what an inspection found about the story's own change,
      and nothing after the verdict accounts for what such a stage was handed,
      so the findings routed to it would be neither shown nor filed.
    - More than one stage declares one, which a workflow naming two stages
      alike could otherwise do whatever the stages are called. Every reader of
      the declaration outside the stage loop takes the first declaring stage
      as the workflow's answer — see `inspection_declaration` — and a second
      declaration would inspect again before its stage while those readers
      went on reading only the first, pulling the run's completion filing
      away from what the second inspection held.
    - It names no findings artifact under `INSPECTION_RESULT_KEY`. The run
      cannot honour it: the inspection before the stage has no file to write
      what it finds for the stage to read. Where the declaration is a
      non-empty block whose name is missing or empty, it also switches both
      inspections off at once: the stage loop inspects nothing without an
      artifact to write, and `_complete` makes no post-story inspection
      because a declaration exists.

    A workflow declaring no inspection anywhere is not checked at all, and
    runs its inspection after the story completes exactly as before.
    """
    problems = []
    declaring = [
        (position, stage) for position, stage
        in enumerate(workflow.get("stages", []), start=1)
        if stage.get("inspection") is not None
    ]
    for position, stage in declaring:
        name = stage.get("name")
        if name != VERIFYING_STAGE:
            problems.append(
                f"stage '{name}' (stage {position}) declares an inspection, "
                f"which only the stage that judges the work, "
                f"'{VERIFYING_STAGE}', may declare: no other stage is shown "
                f"what the inspection found or accounts for it afterwards"
            )
        declaration = stage.get("inspection")
        result = (declaration.get(INSPECTION_RESULT_KEY)
                  if isinstance(declaration, dict) else None)
        if not isinstance(result, str) or not result.strip():
            problems.append(
                f"stage '{name}' (stage {position}) declares an inspection "
                f"that names no findings artifact under "
                f"'{INSPECTION_RESULT_KEY}': it found {declaration!r}, and "
                f"the run cannot honour a declaration naming none, because "
                f"the inspection before the stage then has no file to write "
                f"what it finds for the stage to read"
            )
    if len(declaring) > 1:
        named = ", ".join(
            f"'{stage.get('name')}' (stage {position})"
            for position, stage in declaring
        )
        problems.append(
            f"stages {named} each declare an inspection: at most one stage "
            f"may, because every reader of the declaration outside the stage "
            f"loop takes the first declaring stage as the workflow's answer"
        )
    return problems


#: What a target that configures no pause wait waits: nothing. Zero is the
#: default here because here zero means "do not wait". The default sync
#: timeout in `orchestration/outbox_sweep.py` is non-zero because there zero
#: would mean no bound at all, and it says so.
NO_PAUSE_WAIT = "0"


def pause_wait_bound(config: dict) -> float:
    """The configured ceiling on an in-place wait, in seconds.

    Read as the string `load_config` produces, because the config parser
    coerces nothing, and parsed here. Only ever called after
    `pause_wait_problems` has passed, so the parse cannot fail: a value that is
    not a non-negative number refuses the run at pre-flight rather than
    reaching a comparison.
    """
    return float(config.get("max_pause_wait_seconds", NO_PAUSE_WAIT))


def pause_wait_problems(config: dict) -> list[str]:
    """Check the configured pause wait against what a bound can be.

    Shaped like `cost_ceiling_problems`, and for its reason: a bound that
    cannot be compared against a wait is a defect every run under that
    configuration carries, so it is refused before a stage is spent on it. An
    absent key is not checked at all — absent means zero, which is never
    waiting, and is what every run did before this key existed.
    """
    if "max_pause_wait_seconds" not in config:
        return []
    configured = config["max_pause_wait_seconds"]
    try:
        bound = float(configured)
    except (TypeError, ValueError):
        bound = -1.0
    if bound < 0 or bound != bound:  # NaN compares unequal to itself
        return [
            f"max_pause_wait_seconds is {configured!r}, which is not a "
            f"non-negative number of seconds"
        ]
    return []


def applies_when_problems(workflow: dict) -> list[str]:
    """Check that the definition says when it is the workflow to plan under.

    Beside `cost_ceiling_problems`, `self_route_problems` and
    `retry_routing_problems`, and for their reason: a definition that cannot
    say what it is for is a defect every run under it carries, and discovering
    it at the first stage has already spent one.

    Unlike those three, `applies_when` is required rather than optional, and
    the required-ness is what the field is for: the developer chooses between
    the definitions the harness holds by reading what each says it is for, so a
    definition that says nothing is a definition that cannot be chosen between.
    A value that is not a string, or one that is only whitespace, is no more
    usable than an absent one and is reported the same way.
    """
    declared = workflow.get("applies_when")
    if isinstance(declared, str) and declared.strip():
        return []
    return [
        f"workflow '{workflow.get('name')}' declares applies_when "
        f"{declared!r}, which does not say when this workflow is the right "
        f"one to plan under"
    ]


def granted_paths(story: dict, stage_name: str) -> list[str]:
    """The values this story's stage_exceptions grant to one stage, in order.

    Public because plan_validation reads it: the plan-time check asks whether
    a grant already covers a file, which is the same question the run-time
    checks ask, and a second reader of the story's grants would be a second
    answer to it.
    """
    return [
        exception["create"]
        for exception in story.get("stage_exceptions", [])
        if exception["stage"] == stage_name
    ]


def grant_covers(granted: list[str], path: str) -> bool:
    """Whether any granted value covers this path.

    One function decides this, and the three readers that need it — the
    plan-time assignment check, the ownership check and the revert check —
    all call it, so a grant cannot mean one thing when a plan is written and
    another when it runs.

    A granted value ending in a slash is a directory and covers every path
    beneath it, which is what a whole-prefix grant has always meant. Any other
    granted value names one path and covers exactly and only that path — it is
    not a prefix match, so granting one file beneath a prefix leaves every
    other file beneath it governed. That reading is `_inside`'s, and this
    function delegates to it rather than restating it, so a grant and a
    confinement give one answer for every value.
    """
    return any(_inside(value, path) for value in granted)


def _state_path(run_dir: Path) -> Path:
    return run_dir / "state.json"


#: Marks an OSError composed by `failed_write`, so a failure already naming
#: its operation and path is not wrapped a second time on its way out, and so
#: the stop at run_story's boundary can tell a write the run could not make
#: from any other operating-system error. The agent runner marks a failed
#: write to the run log the same way, which is why the mark is its constant.
_NAMED_FAILURE = agent_runner.WRITE_FAILURE_MARK


def failed_write(operation: str, path, error: BaseException) -> OSError:
    """An OSError naming the operation, the path it was made on and the error.

    A failed `write()` carries no file name, so a disk that fills partway
    through a record would otherwise reach the developer as an error naming
    nothing. Every write the run makes goes through one of the helpers below,
    which raise this in place of what they met; the stop at run_story's
    boundary puts its words in the escalation's reason. A failure already
    composed here is returned unchanged.
    """
    if getattr(error, _NAMED_FAILURE, False):
        return error  # type: ignore[return-value]
    words = (
        error.strerror if isinstance(error, OSError) and error.strerror
        else str(error) or type(error).__name__
    )
    failure = OSError(f"could not {operation} {path}: {words}")
    failure.errno = getattr(error, "errno", None)
    setattr(failure, _NAMED_FAILURE, True)
    return failure


def _write_text(path: Path, text: str) -> None:
    """Write a file of the run whole, through a temporary replaced into place.

    A reader finds the previous version or the new one and never part of
    either; a failure is raised naming the file.
    """
    try:
        atomic_write.write_text(path, text)
    except OSError as error:
        raise failed_write("write", path, error) from error


def _append_text(path: Path, text: str) -> None:
    """Append to a log a later run reads, leaving it as it was on failure."""
    try:
        atomic_write.append_text(path, text)
    except OSError as error:
        raise failed_write("append to", path, error) from error


def _copy_into_run(source: Path, destination: Path) -> None:
    """Copy a file into the run directory whole, naming the destination where it fails.

    Through `atomic_write.copy_file`, the harness's one whole-file write, so a
    copy the disk cuts off partway leaves the destination as it was, or absent
    where there was none, and never part of the file.
    """
    try:
        atomic_write.copy_file(source, destination)
    except OSError as error:
        raise failed_write(f"copy {source} to", destination, error) from error


def _copy_file(source: Path, destination: Path) -> None:
    """Copy a file into a working tree, naming the destination where it fails.

    For a file restored in the tree or carried into a clone, which no reader
    of a run directory reads; a copy into the run directory goes through
    `_copy_into_run` instead.
    """
    try:
        copy_with_current_access_time(source, destination)
    except OSError as error:
        raise failed_write(f"copy {source} to", destination, error) from error


def _remove_file(path: Path) -> None:
    """Remove a file of the run where it exists, naming it where that fails."""
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise failed_write("remove", path, error) from error


def _move_path(source: Path, destination: Path) -> None:
    """Move a path within the run, naming the destination where it fails."""
    try:
        shutil.move(str(source), str(destination))
    except OSError as error:
        raise failed_write(f"move {source} to", destination, error) from error


def _make_directory(path: Path) -> None:
    """Make a directory of the run and its parents, naming it where it fails."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise failed_write("make the directory", path, error) from error


def save_state(run_dir: Path, state: RunState) -> None:
    """Write the run's state whole, so a reader never finds half of it.

    Through a temporary replaced into place, so a write cut off partway —
    the disk filling, the process killed — leaves the previous state where
    it was, and a failure is raised naming the file rather than as an error
    that names nothing.
    """
    _write_text(_state_path(run_dir), json.dumps(asdict(state), indent=2) + "\n")


def load_state(run_dir: Path) -> RunState | None:
    path = _state_path(run_dir)
    if not path.is_file():
        return None
    return RunState(**json.loads(path.read_text(encoding="utf-8")))


def _history_path(run_dir: Path) -> Path:
    return run_dir / "execution-history.json"


def load_history(run_dir: Path) -> list[dict]:
    """The run's structured history so far, empty before the first event."""
    path = _history_path(run_dir)
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# The cross-run history
#
# A run directory is execution state and is correctly not versioned, so
# everything the harness knew about an execution goes with the directory when
# it is deleted. The answer is a separate collection of append-only records
# that outlive the executions they describe: harness-scoped logs under
# history_dir, written through append_event as events occur rather than
# assembled as a terminal summary, summaries and never copies, and bounded by
# configuration.
#
# Which events are significant is read from
# schemas/cross-run-history.schema.json and from nowhere else. Each declared
# log names the execution-history kinds routed to it and the fields projected
# into a record there, so selection and record shape are one file and no
# condition in append_event decides either — the harness does not acquire a
# fourth place where "which events matter" is settled.
# --------------------------------------------------------------------------

#: The declaration everything below reads.
CROSS_RUN_HISTORY_SCHEMA = "cross-run-history"

#: The one declared property of a log that is a selection rather than a
#: projected field: its enum names the execution-history kinds routed there.
#: A record carries the other declared fields, so what routed it is read off
#: the enum that named its kind rather than repeated on every line.
HISTORY_EVENT_PROPERTY = "event"

#: How a record's timestamp is written, matching what append_event stamps an
#: events.log line and an execution-history entry with. It is what a retention
#: bound is compared against.
HISTORY_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"

#: The configured retention bound. Absent keeps everything, so pruning is
#: opt-in.
HISTORY_RETENTION_KEY = "history_retention_days"

#: The resolved history directory for the run now executing, established once
#: at run-directory creation rather than passed to each append_event call. A
#: keyword argument with a default can be omitted at one call site and silently
#: drop a record, which is the one failure mode an append-only store cannot
#: have. None is "no run has established one", and then nothing is projected —
#: which is what a caller appending an event to a hand-built run directory,
#: outside any run, gets.
_history_dir: Path | None = None

#: How many records each history file holds past the configured retention
#: bound, as this run's startup read counted them, keyed by the file's path
#: relative to the history directory. Established once per run beside
#: `_history_dir` and in the same shape, so no terminal path can be handed a
#: count by a keyword argument a call site omits. Empty is "nothing past the
#: bound, or no bound at all", and then the run's end reports nothing. It
#: routes nothing: the run never rewrites the history, and what it holds here
#: is only what the end-of-run note says.
_history_past_bound: dict[str, int] = {}

#: The configured bound those counts were taken against, as the configuration
#: spells it, so the end-of-run note can name the value without a terminal
#: path having to be handed the configuration.
_history_retention_bound: object = None


def set_history_dir(directory: Path | None) -> None:
    """Establish where this run's cross-run records go, for the whole run.

    Establishing a directory is the start of a run's dealings with the
    history, so whatever an earlier run in this process counted past the
    bound is void here: the counts are cleared until this run's own read
    establishes them, and a caller establishing none — a hand-built run
    directory outside any run — owes no end-of-run note. For the same reason no
    stage's clock is running at the start of a run: a run in a process that
    ran another starts from nothing.
    """
    global _history_dir
    _history_dir = directory
    set_history_past_bound({})
    set_duration_estimates({})
    _stage_clock_stopped()


def set_history_past_bound(counts: dict[str, int], bound: object = None) -> None:
    """Establish what this run's startup read counted past the bound, and the
    bound it counted against, for the whole run.
    """
    global _history_past_bound, _history_retention_bound
    _history_past_bound = dict(counts)
    _history_retention_bound = bound


# --------------------------------------------------------------------------
# How long a long step is expected to take
#
# Every long step announces itself before it starts and says what the wait is
# worth. What it said was self-referential — "as long as a suite run", "about
# as long as a stage" — which tells a reader the step is long and nothing
# about how long. The harness measured stage durations on every
# stage-completed entry and threw them away with the run directory. Now every
# timed operation leaves one record in the declared duration log, and a run
# reads an estimate off that log at the moment a step announces itself: the
# median of a bounded window of the most recent observations of the same kind.
#
# For a stage the kind is the pass. A stage's first completion in a story does
# the whole of its work, and a later one — a retry, a correction pass, a
# repair pass — redoes a fraction of it, so a median pooled over both was
# dragged down by the short re-entries and every first pass ran long against
# it. A stage is therefore estimated twice, from its first completions and
# from its later ones, and its start line shows the estimate of the kind the
# entry it starts is. The checks and the inspection do the same work on every
# occurrence and keep one estimate each.
#
# Time nests, and every estimate says how. The suite run a stage declares, the
# revert check's whole-suite run and the suite census are part of the stage
# whose clock is running when they start; and the inspection before its stage,
# the inspection after a completed story and the clean-clone check after a
# passing verdict come on top of the stages. Nothing waits for another run's
# suite, so no wait is left out of any stage's time. Stage records written
# while runs of one repository took turns at the suite (from story-233's merge
# until story-241's) left that wait out of their duration and carry it beside
# it; only the whole-run total reads it, to rebuild such a stage's span, and no
# run writes it now.
#
# The estimate is a report to a person and never a bound. No timeout reads it,
# no check compares against it, and a step that runs past it is a step,
# running. Where too few observations of the right kind exist the step says
# exactly what it said before, so a fresh target announces nothing invented.
#
# The same records answer a second question, which a run says once at its
# start: how long the whole story takes. Adding the per-step figures up gives
# the wrong answer, because they cover one pass through the work and some runs
# go round again — so the whole-story figures are taken per story rather than
# per step, from the stories the execution log records as completed under the
# workflow this run loaded, split by whether the story was sent back. A record
# whose time lies within a stage record of the same story is already in that
# stage's time and is not added again, a stage record spanning from its start
# line — its duration, with the suite wait added back where a record written
# while runs took turns carries one. That line is
# a report to a person on exactly the terms above: nothing routes, waits,
# stops or compares on it.

#: How many of the most recent observations of one kind an estimate is the
#: median of — of a check's or the inspection's occurrences, or of one stage's
#: first completions, or of its later ones, each window counted separately. A
#: module constant rather than configuration: the window decides how quickly
#: the figure follows a change in the machine or the suite, which is a
#: judgement about the estimate and not about any target.
DURATION_ESTIMATE_WINDOW = 10

#: How many observations an operation needs before a figure is announced at
#: all. Below it the step announces what it announced before this existed.
DURATION_ESTIMATE_MINIMUM = 3

#: How many of the most recent stories the whole-story figures are taken over,
#: ordered by each story's latest duration record. A module constant rather
#: than configuration, for the reason the per-operation window is one: it
#: decides how quickly the two figures and the rate follow a change in the
#: machine, in the suite or in how stories are planned, which is a judgement
#: about the estimate rather than about any target.
WHOLE_STORY_ESTIMATE_WINDOW = 20

#: How many stories each group — the ones that went straight through, and the
#: ones that were sent back — needs before the whole-story line is announced
#: at all. Below it in either group the run says nothing, the way a step with
#: too little history announces nothing invented. A constant rather than
#: configuration for the same reason the window is one.
WHOLE_STORY_ESTIMATE_MINIMUM = 3

#: The status an execution-log record carries for a story whose run finished.
#: A story counts toward the whole-story figures only where the execution log
#: records it under this status, so an abandoned run's partial total does not
#: drag a median down.
COMPLETED_EXECUTION_STATUS = "completed"

#: The recorded run statuses `l5-run` continues when a developer runs the story
#: again: an escalated run is re-entered and a paused one continued. Declared
#: once, and read by `run_story`'s clean-tree check, which refuses a resume of
#: a run in these statuses over any uncommitted work, and by `story_picker`,
#: which offers exactly the stories in these statuses beside the ones waiting
#: for approval or approved and not yet run. The resume decision itself spells
#: the statuses it branches on and does not read this. A run recorded as
#: running is resumed too once its process has died — the run lock tells a run
#: still going from a dead one, refusing a second run while the first holds
#: it — and its resume meets the same clean-tree check, leaving out only the
#: harness's record directories. It is not offered from the list, which reads
#: no lock; telling the two apart there is other work.
CONTINUED_RUN_STATUSES = ("escalated", "paused")

#: The fixed operation names for the checks and the inspection. A stage's
#: operation is its own name, so it is not spelled here.
CLEAN_CLONE_OPERATION = "clean-clone"
SUITE_RUN_OPERATION = "suite-run"
REVERT_CHECK_OPERATION = "revert-check"
SUITE_CENSUS_OPERATION = "suite-census"
INSPECTION_OPERATION = "inspection"

#: The operations that are not stages. A record carrying any other operation
#: is a stage's: what separates a stage record from a check's is fixed by the
#: harness, where which stages there are is fixed by the workflow a story ran
#: under, so a story run under another workflow is still read correctly.
NON_STAGE_OPERATIONS = frozenset({
    CLEAN_CLONE_OPERATION,
    SUITE_RUN_OPERATION,
    REVERT_CHECK_OPERATION,
    SUITE_CENSUS_OPERATION,
    INSPECTION_OPERATION,
})

#: The field a duration-log stage record carries a wait for the suite in — the
#: seconds its duration_seconds leaves out. Only records written while runs of
#: one repository took turns at the suite, from story-233's merge until
#: story-241's, carry it; no run writes it now, because no run waits for
#: another's suite. The whole-run total adds it back to rebuild such a stage's
#: span from its start line, so a check that ran in the stage before the wait
#: still lies within it. Absent on every record written before story-233 and
#: after story-241, and on one whose stage waited for nothing.
SUITE_WAIT_FIELD = "suite_wait_seconds"

#: The two kinds of pass a stage is estimated by: its first completion in a
#: story, and every completion after it.
FIRST_PASS = "first"
LATER_PASS = "later"

#: The per-operation estimates this run announces with, in seconds. A check's
#: or the inspection's is keyed by its operation; a stage's is keyed by the
#: stage and the kind of pass, so the stage holds one estimate per kind.
#: Established once per run from the startup read of the history, in the shape
#: `_history_past_bound` takes and for its reason: a keyword argument a call
#: site omits would silently drop the figure, and module state established
#: once cannot be omitted. Empty means no operation has enough history, and
#: then every announcement renders exactly what it rendered before. Nothing
#: routes on it.
_duration_estimates: dict[object, float] = {}

#: What `duration_estimate` is asked when the operation is not a stage asked
#: by its kind of pass.
_NOT_BY_PASS = object()


def set_duration_estimates(estimates: dict[object, float]) -> None:
    """Establish the per-operation estimates this run announces with."""
    global _duration_estimates
    _duration_estimates = dict(estimates)


def duration_estimate(operation: str | None, *,
                      first_pass: object = _NOT_BY_PASS) -> float | None:
    """The estimate this run holds for `operation`, in seconds, or None where
    it holds none — too few observations, or no history read at all.

    A check and the inspection are asked by operation alone. A stage is asked
    with `first_pass`: True for the stage's first completion in its story,
    False for a later one, and None where which it is could not be decided —
    which answers None, so a line whose kind is unknown carries no estimate
    rather than an estimate of the other kind.
    """
    if operation is None:
        return None
    if first_pass is _NOT_BY_PASS:
        return _duration_estimates.get(operation)
    if first_pass is None:
        return None
    return _duration_estimates.get(
        (operation, FIRST_PASS if first_pass else LATER_PASS))


def duration_log_name(declarations: dict[str, dict]) -> str | None:
    """The declared log whose record shape carries an operation and a duration.

    Located through the declaration and never by filename: the log is the one
    whose `properties` declare both `operation` and `duration_seconds`, so a
    deployment that named the file differently would still be read.
    """
    for name, declaration in declarations.items():
        fields = declaration.get("properties", {})
        if "operation" in fields and "duration_seconds" in fields:
            return name
    return None


def decision_log_name(declarations: dict[str, dict]) -> str | None:
    """The declared log whose record shape carries a decision's confidence and
    blast radius.

    Located through the declaration and never by filename, exactly as
    `duration_log_name` locates the duration log: those two fields are the
    ones only a decision record carries, so the log is the one whose
    `properties` declare both, and a deployment that named the file
    differently would still be read. The completion report's account of the
    decisions a run made reads that log's declaration, so the report and the
    durable log select the same records by one rule.
    """
    for name, declaration in declarations.items():
        fields = declaration.get("properties", {})
        if "confidence" in fields and "blast_radius" in fields:
            return name
    return None


def _observation(record: object) -> tuple[float, str, float] | None:
    """One record read as an observation: (when, operation, seconds), or None.

    A record whose duration is not a number, whose operation is not a string,
    or whose timestamp cannot be read is not an observation and stops nothing —
    the same treatment `_record_is_older` gives a timestamp it cannot judge.
    """
    if not isinstance(record, dict):
        return None
    seconds = record.get("duration_seconds")
    operation = record.get("operation")
    stamp = record.get("timestamp")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return None
    if not isinstance(operation, str) or not isinstance(stamp, str):
        return None
    try:
        when = time.mktime(time.strptime(stamp, HISTORY_TIMESTAMP_FORMAT))
    except (TypeError, ValueError, OverflowError):
        return None
    return when, operation, float(seconds)


def _is_a_duration(value: object) -> bool:
    """Whether a recorded duration is a number of seconds."""
    return not isinstance(value, bool) and isinstance(value, (int, float))


def is_first_completion(stage: str, earlier: Iterable[object]) -> bool:
    """Whether a completion of `stage` is that stage's first in its story.

    The one rule, asked of the history an estimate is taken over and of the
    entry whose start line shows it: a completion is the first when nothing
    `earlier` in the same story is a completion of the same stage — a record
    or entry naming `stage` as its operation and carrying a duration. The
    caller decides what is earlier and in the same story: the duration log's
    records of that story with an earlier timestamp, or the run's own
    execution history, which keeps every entry's records across a resume.

    A self-routed invocation completes nothing, so its re-run is still the
    stage's first completion; an escalated entry carries a duration and no
    operation, so it is no completion either.
    """
    for record in earlier:
        if (isinstance(record, dict) and record.get("operation") == stage
                and _is_a_duration(record.get("duration_seconds"))):
            return False
    return True


def duration_estimates(records: Iterable[object],
                       stage_names: Iterable[str] = ()) -> dict[object, float]:
    """Per-operation estimates from the duration log's parsed records.

    Pure over its input. Observations are grouped by kind, ordered by their
    record timestamp — never by file order, since a log is gathered from
    segments whose names do not sort in time order — the most recent
    `DURATION_ESTIMATE_WINDOW` of each kind are kept, and where at least
    `DURATION_ESTIMATE_MINIMUM` exist their median is the estimate. A kind with
    fewer has no entry, and a record that is not an observation contributes
    nothing.

    A check and the inspection are one kind each, keyed by operation. A record
    whose operation is one of `stage_names` is a stage's, and is the stage's
    first completion in its story where `is_first_completion` says so of the
    records of the same story with earlier timestamps; it is keyed by the
    stage and `FIRST_PASS` or `LATER_PASS`. A stage record naming no story
    cannot be classified and contributes nothing. Given no stage names, every
    operation is one kind, as it was before passes were told apart.
    """
    stages = set(stage_names)
    observed: list[tuple[float, str, float, dict]] = []
    by_story: dict[str, list[tuple[float, dict]]] = {}
    for record in records:
        observation = _observation(record)
        if observation is None:
            continue
        when, operation, seconds = observation
        observed.append((when, operation, seconds, record))
        story = record.get("story_id")
        if isinstance(story, str) and story:
            by_story.setdefault(story, []).append((when, record))
    by_kind: dict[object, list[tuple[float, float]]] = {}
    for when, operation, seconds, record in observed:
        key: object = operation
        if operation in stages:
            story = record.get("story_id")
            if not isinstance(story, str) or not story:
                continue
            earlier = [other for other_when, other in by_story[story]
                       if other_when < when]
            first = is_first_completion(operation, earlier)
            key = (operation, FIRST_PASS if first else LATER_PASS)
        by_kind.setdefault(key, []).append((when, seconds))
    estimates: dict[object, float] = {}
    for key, observations in by_kind.items():
        recent = sorted(observations)[-DURATION_ESTIMATE_WINDOW:]
        if len(recent) < DURATION_ESTIMATE_MINIMUM:
            continue
        estimates[key] = float(statistics.median(seconds for _, seconds in recent))
    return estimates


def first_completion_in_run(run_dir: Path, stage: str) -> bool | None:
    """Whether the entry of `stage` now starting will be its first completion
    in this story, read off the run's own execution history; None where that
    history cannot be read, and then the start line carries no estimate and
    the run goes on.

    The run's own history keeps every entry's records, the ones a resume moved
    aside included, so a stage resumed after it completed once is a later pass.
    The rule is `is_first_completion`, the same one the history's records are
    classified by.
    """
    try:
        return is_first_completion(stage, load_history(run_dir))
    except Exception:  # noqa: BLE001 - an estimate's kind may not stop a run
        return None


def history_duration_records(reading: "HistoryReading") -> list[object]:
    """Every parsed record of the duration log the startup read found.

    The log is located through `duration_log_name` over the declarations the
    read itself walked; a declaration set carrying no such log yields nothing,
    and then no estimate is established. A record made before estimates were
    told apart by pass keeps the measurement it was made under and is read as
    it is: a verifier record then included the inspection that preceded it,
    and a stage record made while runs of one repository took turns at the
    suite, before that wait was recorded apart, included the wait.
    """
    log = duration_log_name(history_log_declarations())
    if log is None:
        return []
    return [record for path, lines in reading.files.items()
            if path.name == log for _, record in lines]


def _figure(seconds: float) -> str:
    """An estimate in words: whole minutes, or whole seconds under a minute,
    each singular at one.
    """
    if seconds < 60:
        count, unit = max(0, round(seconds)), "second"
    else:
        count, unit = max(1, round(seconds / 60)), "minute"
    plural = "" if count == 1 else "s"
    return f"{count} {unit}{plural}"


def estimated_run_time(seconds: float, nesting: str | None = None) -> str:
    """The parenthesised clause an estimate is announced in.

    Whole minutes, or whole seconds when the estimate is under a minute, each
    singular at one — exactly the form "(Estimated run time: 3 minutes)". No
    completion time is printed: every line is already stamped with its write
    time. Where `nesting` is given — the words `estimate_nesting` composes —
    they follow the figure inside the parentheses, after a semicolon. This is
    the one spelling of the form; `_announcement` renders it with the nesting
    words for the steps that announce, and a stage's start line renders it
    without them, because a stage's own time is what the others are part of
    or on top of.
    """
    clause = f"Estimated run time: {_figure(seconds)}"
    if nesting:
        clause = f"{clause}; {nesting}"
    return f"({clause})"


#: The words an estimate carries when its time is part of the stage whose
#: clock is running, before `{stage}` is filled with that stage's name.
PART_OF_STAGE = "part of the {stage} stage's time"

#: What follows those words where the stage's start line gave an estimate,
#: before `{figure}` is filled with that estimate in words.
STAGE_ESTIMATE_GIVEN = ", which its start line estimated at {figure}"

#: The words an estimate carries when no stage's clock is running, so its
#: time comes on top of the stages' rather than inside any of them.
ON_TOP_OF_STAGES = "on top of the stages' time"

#: The stage whose clock is running and the estimate its start line rendered,
#: or None where no stage's clock is running. Set by the start line, cleared
#: by the entry that completes the stage and at the top of every loop
#: iteration — so the inspection before a stage, the clean-clone check after
#: a passing verdict and the inspection after a completed story are announced
#: while no stage is running — and at the start of every run. Read by
#: `estimate_nesting` alone; nothing routes on it.
_running_stage: tuple[str, float | None] | None = None


def _stage_started_line(name: str, estimate: float | None) -> str:
    """A stage's start line, carrying `estimate` where there is one, and the
    record that this stage's clock is now running with that estimate.

    The renderer for the one line that announces a stage: it has no cost
    clause, which `_announcement` would refuse, and no nesting words, since a
    stage's own time is what the others are part of. Recording here is what
    makes "the estimate its start line gave" one value: what an announcement
    inside the stage repeats is what this rendered, not a second reading.
    """
    global _running_stage
    _running_stage = (name, estimate)
    return _with_estimate(f"{name} stage started", estimate)


def _stage_clock_stopped() -> None:
    """Record that no stage's clock is running: the stage was completed or
    ended, or the loop is between stages.
    """
    global _running_stage
    _running_stage = None


def estimate_nesting() -> str:
    """Whether an estimate announced now is part of a stage or on top of the
    stages, in words.

    The one place those words are composed; `_announcement` renders them into
    every announced estimate, so no announcing site spells them. While a
    stage's clock is running the words name that stage and say the time is
    part of it, repeating the estimate the stage's start line gave in this
    entry where it gave one; while none is running they say the time comes on
    top of the stages.
    """
    if _running_stage is None:
        return ON_TOP_OF_STAGES
    stage, given = _running_stage
    words = PART_OF_STAGE.format(stage=stage)
    if given is not None:
        words += STAGE_ESTIMATE_GIVEN.format(figure=_figure(given))
    return words


def _with_estimate(message: str, estimate: float | None,
                   nesting: str | None = None) -> str:
    """`message`, followed by the estimate's clause where there is one, the
    nesting words inside it where they are given.
    """
    if estimate is None:
        return message
    return f"{message} {estimated_run_time(estimate, nesting)}"


@dataclass(frozen=True)
class WholeStoryTotals:
    """The per-story totals the whole-story figures are taken over, split by
    whether the story was sent back for another pass.

    Each entry is one story's whole working time in seconds — every timed
    operation of that story's run added up, each minute once: a record whose
    time lies within a stage record of the same story is already in that
    stage's time and adds nothing, a stage record spanning from its start line
    — its duration, with the suite wait added back where a record written
    while runs took turns carries one, since that duration leaves the wait
    out. The split is by how many records the story
    holds for the workflow's first stage: one and it went straight through,
    more than one and it went round again. A story holding none of that
    stage's records is in neither group and in neither denominator, since
    nothing about it says which way it went.
    """

    straight_through: list[float]
    sent_back: list[float]


def execution_log_name(declarations: dict[str, dict]) -> str | None:
    """The declared log whose record shape says what point an execution
    reached.

    Located through the declaration and never by filename, exactly as
    `duration_log_name` locates the duration log: the log is the one whose
    `status` property admits the value a finished run is recorded under, so a
    deployment that named the file differently would still be read.
    """
    for name, declaration in declarations.items():
        status = declaration.get("properties", {}).get("status", {})
        if COMPLETED_EXECUTION_STATUS in status.get("enum", []):
            return name
    return None


def completed_story_ids(reading: "HistoryReading") -> set[str]:
    """The stories the execution log records as having completed.

    These are the stories that count toward the whole-story figures. A run
    that escalated, paused or was abandoned leaves duration records for the
    operations it did make, and summing those would report a story that did
    less work as a story that took less time.
    """
    log = execution_log_name(history_log_declarations())
    if log is None:
        return set()
    completed: set[str] = set()
    for path, lines in reading.files.items():
        if path.name != log:
            continue
        for _, record in lines:
            if not isinstance(record, dict):
                continue
            if record.get("status") != COMPLETED_EXECUTION_STATUS:
                continue
            story = record.get("story_id")
            if isinstance(story, str) and story:
                completed.add(story)
    return completed


#: How far a record's span may stray past a stage record's span and still lie
#: within it, in seconds. Record timestamps are whole seconds while durations
#: are not, so a record that began or ended in the same second as its stage
#: can appear to start before it or end after it by up to one second.
WHOLE_SECOND_TOLERANCE = 1.0


def _lies_within(when: float, took: float,
                 spans: list[tuple[float, float]]) -> bool:
    """Whether a record ending at `when` after `took` seconds lies within one
    of `spans`, each a stage record's (start, end), allowing for timestamps
    being whole seconds.
    """
    began = when - took
    return any(start - WHOLE_SECOND_TOLERANCE <= began
               and when <= end + WHOLE_SECOND_TOLERANCE
               for start, end in spans)


def _suite_wait_of(record: object) -> float:
    """The suite wait a stage record carries, in seconds, or zero.

    Only a record written while runs took turns at the suite carries one. A
    wait that is absent, boolean, not a number or negative reads as zero, so a
    record made before the field existed — whose duration still included any
    wait — and every record made since no run waits keep the span of their
    duration.
    """
    if not isinstance(record, dict):
        return 0.0
    wait = record.get(SUITE_WAIT_FIELD)
    if not _is_a_duration(wait):
        return 0.0
    return max(0.0, float(wait))


def whole_story_totals(
    records: Iterable[object], counted: set[str], stage_names: Iterable[str]
) -> WholeStoryTotals:
    """Per-story totals from the duration log's parsed records, split by
    whether the story was sent back.

    Pure over its inputs. A record belongs to a story through its own
    `story_id`; only the stories `counted` names contribute, and of those only
    the stories whose stage records name exactly `stage_names` — the stages of
    the workflow the run loaded — so a story run under a workflow with other
    stages counts in neither group. A stage record is one whose operation is
    not in `NON_STAGE_OPERATIONS`. The stories are ordered by each one's
    latest record timestamp — never by file order, since a log is gathered
    from segments whose names do not sort in time order — and the most recent
    `WHOLE_STORY_ESTIMATE_WINDOW` are kept.

    Each minute is counted once. A stage record spans from its start line to
    its timestamp: its timestamp less its duration and less the suite wait it
    carries (`SUITE_WAIT_FIELD`). Only a record written while runs took turns
    at the suite carries one, and its duration leaves the wait out, so a check
    that ran in the stage before the wait would otherwise fall outside the
    span. A record carrying no wait — every record made before the field
    existed, whose duration still included any wait, and every record made
    since no run waits — spans its duration. A
    record of the same story that is not a stage record and lies within such a
    span — `_lies_within`, allowing for whole-second timestamps — adds nothing,
    because its time is already in the stage's: the suite run a stage
    declares, the revert check and the census inside their stages, and the
    inspection inside a verifier record made before the inspection was moved
    ahead of its stage. Every stage record is added, its duration alone, so
    the wait is in no total. The first of `stage_names` classifies
    straight-through from sent-back exactly as before. A record that is not an
    observation contributes nothing and stops nothing.
    """
    names = list(stage_names)
    first_stage = names[0] if names else None
    by_story: dict[str, list[tuple[float, str, float, float]]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        observed = _observation(record)
        if observed is None:
            continue
        story = record.get("story_id")
        if not isinstance(story, str) or story not in counted:
            continue
        by_story.setdefault(story, []).append(
            (*observed, _suite_wait_of(record)))
    seconds: dict[str, float] = {}
    entries: dict[str, int] = {}
    latest: dict[str, float] = {}
    for story, observations in by_story.items():
        stage_records = [(when, operation, took, wait)
                         for when, operation, took, wait in observations
                         if operation not in NON_STAGE_OPERATIONS]
        if {operation for _, operation, _, _ in stage_records} != set(names):
            continue
        spans = [(when - took - wait, when)
                 for when, _, took, wait in stage_records]
        total = 0.0
        for when, operation, took, _ in observations:
            if (operation in NON_STAGE_OPERATIONS
                    and _lies_within(when, took, spans)):
                continue
            total += took
        seconds[story] = total
        latest[story] = max(when for when, _, _, _ in observations)
        entries[story] = sum(1 for _, operation, _, _ in stage_records
                             if operation == first_stage)
    recent = sorted(latest, key=lambda story: (latest[story], story))
    straight_through: list[float] = []
    sent_back: list[float] = []
    for story in recent[-WHOLE_STORY_ESTIMATE_WINDOW:]:
        passes = entries.get(story, 0)
        if passes == 1:
            straight_through.append(seconds[story])
        elif passes > 1:
            sent_back.append(seconds[story])
    return WholeStoryTotals(straight_through, sent_back)


def whole_story_run_time(
    straight_through: float, sent_back: float, rate: float
) -> str:
    """The line a starting run says about the story as a whole.

    All three parts are needed and none stands alone: one number would be
    wrong by a factor of two or three for whichever kind of run it did not
    describe, and without the share a reader cannot tell which of the two to
    expect. Nothing in a run waits for another run's suite, so the figures are
    what the runs measured and the line carries no clause about waiting.
    The rate is rounded to the nearest five percent because the history behind
    it does not support a finer one, and the two figures to whole minutes.
    This is the one spelling of the form; it is not `estimated_run_time`,
    which says what one operation takes, and it does not disturb it.
    """
    straight_minutes = max(1, round(straight_through / 60))
    sent_minutes = max(1, round(sent_back / 60))
    share = 5 * round(rate * 100 / 5)
    unit = "minute" if straight_minutes == 1 else "minutes"
    return (
        f"Estimated: {straight_minutes} {unit}, or {sent_minutes} if it is "
        f"sent back (about {share}% are)."
    )


def whole_story_estimate(
    reading: "HistoryReading", stage_names: Iterable[str]
) -> str | None:
    """The whole-story line this run announces, or None where it announces
    none.

    Composed from the startup read the run already makes, so nothing here
    reads the history a second time. Taken over the completed stories that ran
    the workflow this run loaded — `stage_names` are its stages — with each
    minute counted once, as `whole_story_totals` says. Where either group holds
    fewer than `WHOLE_STORY_ESTIMATE_MINIMUM` stories there is nothing to say
    and None is what a target with thin history gets, the way a step with too
    few observations announces what it announced before this existed.
    """
    totals = whole_story_totals(
        history_duration_records(reading),
        completed_story_ids(reading),
        stage_names,
    )
    if (len(totals.straight_through) < WHOLE_STORY_ESTIMATE_MINIMUM
            or len(totals.sent_back) < WHOLE_STORY_ESTIMATE_MINIMUM):
        return None
    counted = len(totals.straight_through) + len(totals.sent_back)
    return whole_story_run_time(
        float(statistics.median(totals.straight_through)),
        float(statistics.median(totals.sent_back)),
        len(totals.sent_back) / counted,
    )


def history_log_declarations(harness_root: Path | None = None) -> dict[str, dict]:
    """Each declared log's filename mapped to the shape of a record in it.

    The schema ships with the harness code, so it is resolved by
    schema_validator relative to its own module exactly as every other schema
    is. A log declares itself as that log read whole — an array of parsed
    lines — so the record shape is its `items`.
    """
    schema = schema_validator.load_schema(CROSS_RUN_HISTORY_SCHEMA, harness_root)
    return {name: log["items"] for name, log in schema["properties"].items()}


def history_record(
    entry: dict, history: list[dict], story_id: str, declaration: dict
) -> dict | None:
    """The record a history entry projects into one log, or None for no record.

    The entry's kind is checked against the log's declared enum and against
    nothing else: an entry whose kind appears in no log's enum is projected
    nowhere, so the selection is decided by the declaration alone.

    Three values are derived rather than threaded through the coordinator to
    serve this projection: the story id from the run directory's own name, the
    status from the event kind that produced the record, and the retry count
    from the retry decisions already present in the run's own execution
    history, which append_event has loaded to number the entry it is
    appending. Everything else comes off the entry, and a field the entry does
    not carry is omitted rather than written null — the rule the run's own
    structured history already follows. A caller with no work item to name is
    held to that same rule: an empty story id is not set at all, so the field is
    absent rather than present and empty. A broad-mode inspection is such a
    caller — it is not made by a run and has no story to name — and an empty
    string there would be a value every reader of the log would have to know to
    discount.

    The declaration's `required` list is the second half of the selection. A
    record that would lack a field the log requires is not written there at
    all, because a line missing what every line must carry is a line every
    reader has to know to discount. That is what lets one kind be named by two
    logs recording different facts about it: the duration log names the
    completion kinds of every timed operation and requires the duration, so an
    occurrence of such a kind that was not timed — a revert check decided by its
    nomination selector, an inspection that could not run — reaches the log
    that records what happened and not the one that records how long it took.
    No kind is named here; the required list is read off the declaration.
    """
    kinds = declaration["properties"][HISTORY_EVENT_PROPERTY]["enum"]
    kind = entry.get("event")
    if kind not in kinds:
        return None
    values = dict(entry)
    if story_id:
        values["story_id"] = story_id
    values["status"] = kind.removeprefix("story-")
    values["retry_count"] = sum(
        1 for recorded in history if recorded.get("retry_decision") == "retry"
    )
    record = {
        name: values[name]
        for name in declaration["properties"]
        if name != HISTORY_EVENT_PROPERTY and name in values
    }
    if any(name not in record for name in declaration.get("required", [])):
        return None
    return record


def append_history_records(
    history_directory: Path, entry: dict, story_id: str, history: list[dict]
) -> tuple[Path, ...]:
    """Project one entry into every log whose declaration names its kind.

    The history directory is explicit, so a caller outside a run — a process
    that observes something the harness records and has no run directory to
    resolve one from — appends a declared record through exactly this path
    rather than through a second way of writing a declared log. Nothing about
    which records reach which log lives here: the declaration decides it, and
    an entry whose kind appears in no log's enum writes nothing at all.

    Where a record goes within the directory is the writer-side resolver's
    answer, `harness_config.history_segment`: a record for a story is appended
    under that story's own segment, and one with no story under a segment
    named for the moment it is written. The files written are returned, so a
    caller staging what it wrote stages exactly that rather than re-deriving
    a moment it cannot know.

    Opened for appending and never for writing, through the append that cuts
    a log back to the length it had where the append fails, so a log a later
    run reads is left as it was rather than ending in half a line: a record
    already written is never rewritten by an append, and the single point at which a log is
    rewritten is `prune_history` below, invoked only by `l5-prune` on the
    default branch, which prints each file it dropped from. A run itself only
    reads and, at its end, reports what a set bound would drop.
    """
    segment: Path | None = None
    written: list[Path] = []
    for log, declaration in history_log_declarations().items():
        record = history_record(entry, history, story_id, declaration)
        if record is None:
            continue
        if segment is None:
            segment = harness_config.history_segment(history_directory, story_id)
            _make_directory(segment)
        _append_text(segment / log, json.dumps(record) + "\n")
        written.append(segment / log)
    return tuple(written)


def history_log_files(history_directory: Path, log: str) -> list[Path]:
    """Every file holding one declared log: the reader-side resolver.

    The root-level file of that name, if present — every record written
    before the segments existed, left exactly where it is — followed by each
    segment's file of that name in sorted segment order. Only files that exist
    are named, so a log nothing has written to yet resolves to nothing.
    """
    files: list[Path] = []
    if (history_directory / log).is_file():
        files.append(history_directory / log)
    if history_directory.is_dir():
        for segment in sorted(history_directory.iterdir()):
            if segment.is_dir() and (segment / log).is_file():
                files.append(segment / log)
    return files


def _append_history_records(run_dir: Path, entry: dict, history: list[dict]) -> None:
    """The projection a run takes, through the module-global directory.

    Unchanged in what it writes and where: it keeps its signature and its
    resolution of the directory, and is now a caller of the function above
    rather than a second copy of it.
    """
    if _history_dir is None:
        return
    append_history_records(_history_dir, entry, run_dir.name, history)


@dataclass(frozen=True)
class HistoryPrune:
    """What one prune of the whole store did: what stopped it, and what it
    dropped, keyed by the file's path relative to the history directory.
    """

    problems: list[str]
    dropped: dict[str, int]


def _record_is_older(record: object, cutoff: float) -> bool:
    """Whether a parsed record's own timestamp puts it before the bound.

    A record carrying no readable timestamp is *kept*. This store never
    discards what it cannot judge, and dropping a line because its timestamp
    could not be read would be the silent repair the prune exists to refuse.
    """
    stamp = record.get("timestamp") if isinstance(record, dict) else None
    if not isinstance(stamp, str):
        return False
    try:
        when = time.mktime(time.strptime(stamp, HISTORY_TIMESTAMP_FORMAT))
    except (TypeError, ValueError, OverflowError):
        return False
    return when < cutoff


@dataclass(frozen=True)
class HistoryReading:
    """What one read of the whole history found: what stopped it, what it
    counted past the bound, and the parsed lines the prune rewrites from.

    `past_bound` is keyed by the file's path relative to the history directory,
    exactly as `HistoryPrune.dropped` keys what the prune dropped, so the
    end-of-run note and the prune's announcement name a file the same way.
    `cutoff` is None where the bound is unset, and then `past_bound` is empty.
    """

    problems: list[str]
    past_bound: dict[str, int]
    cutoff: float | None
    files: dict[Path, list[tuple[str, object]]]


def read_history(directory: Path, config: dict) -> HistoryReading:
    """Read and judge every file of every declared log, rewriting nothing.

    This is the read that both a run's startup and the prune make, and it is
    the only reader of a log: the run calls it to refuse on a history it cannot
    parse and to count what a configured bound would drop, and `prune_history`
    calls it to know what to rewrite. One parser rather than two, so the run's
    refusal and the prune's refusal are one fact.

    It refuses rather than repairs. A line that is not valid JSON stops the
    read naming the file and the line number: a store that discards what it
    cannot parse and carries on is not append-only. Every file is read and
    parsed before anything is judged, so a caller that goes on to rewrite has
    parsed every file first. A `history_retention_days` that is not a
    non-negative number is refused the same way rather than ignored.

    An unset bound counts nothing, and the files are still read, because a
    corrupted record is worth refusing on whether or not this deployment
    prunes. A record whose timestamp cannot be read is not counted as past the
    bound, by the same judgement (`_record_is_older`) the prune drops by.
    """
    parsed: dict[Path, list[tuple[str, object]]] = {}
    for name in history_log_declarations():
        for path in history_log_files(directory, name):
            lines: list[tuple[str, object]] = []
            for number, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                try:
                    lines.append((line, json.loads(line)))
                except json.JSONDecodeError as error:
                    return HistoryReading(
                        [f"{path}, line {number}: is not valid JSON ({error.msg})"],
                        {}, None, {},
                    )
            parsed[path] = lines

    configured = config.get(HISTORY_RETENTION_KEY)
    if configured is None:
        return HistoryReading([], {}, None, parsed)
    try:
        days = float(configured)
    except (TypeError, ValueError):
        days = -1.0
    if days < 0 or days != days:  # NaN compares unequal to itself
        return HistoryReading(
            [
                f"{HISTORY_RETENTION_KEY} is {configured!r}, which is not a "
                f"non-negative number of days"
            ],
            {}, None, {},
        )

    cutoff = time.time() - days * 86400
    past_bound: dict[str, int] = {}
    for path, lines in parsed.items():
        older = sum(1 for _, record in lines if _record_is_older(record, cutoff))
        if older:
            past_bound[path.relative_to(directory).as_posix()] = older
    return HistoryReading([], past_bound, cutoff, parsed)


def prune_history(directory: Path, config: dict) -> HistoryPrune:
    """Bound the cross-run history by history_retention_days, or refuse.

    This is the only thing that rewrites a log, and it reads through the one
    read above, which is what confines the rewrite of a committed record to a
    single point and leaves the append path itself append-only. Since story-168
    that point is outside any run: a story run reads and reports, and the
    rewrite happens only through `l5-prune` on the repository's default branch,
    so two story branches never both rewrite the same file and their merge has
    nothing to reconcile.

    It refuses rather than repairs, on the read's terms: a line that is not
    valid JSON stops it naming the file and the line number, and every file is
    parsed *before* any is rewritten, so a malformed line in a later log cannot
    leave an earlier one already rewritten, and the malformed line and every
    other line are still there afterwards.

    An unset bound keeps everything: nothing is dropped and no log is
    rewritten. A log is every file the reader-side resolver names for it — the
    root-level file and each segment's — judged alike, and a record is dropped
    from whichever file holds it. What was dropped is keyed by the file
    relative to the history directory, so the announcement names the file that
    was rewritten.
    """
    reading = read_history(directory, config)
    if reading.problems:
        return HistoryPrune(list(reading.problems), {})
    if reading.cutoff is None:
        return HistoryPrune([], {})

    dropped: dict[str, int] = {}
    for path, lines in reading.files.items():
        kept = [line for line, record in lines
                if not _record_is_older(record, reading.cutoff)]
        if len(kept) == len(lines):
            continue
        dropped[path.relative_to(directory).as_posix()] = len(lines) - len(kept)
        path.write_text(
            "".join(f"{line}\n" for line in kept), encoding="utf-8"
        )
    return HistoryPrune([], dropped)


#: The command that rewrites the history, named in the end-of-run note and in
#: the completion report so a reader is told what to run rather than only that
#: something is past the bound.
PRUNE_COMMAND = "l5-prune"


def history_past_bound_sentence(bound: object, counts: dict[str, int]) -> str:
    """The one sentence a run reports a history past the bound with.

    Composed once so the end-of-run note and the completion report's Next Step
    say the same thing: the bound and its value, each file relative to the
    history directory with the count of records past the bound in it, and the
    command to run. Repeated by every run until the prune happens, because a
    command nobody is reminded to run never runs.
    """
    named = ", ".join(
        f"{name}: {count}" for name, count in sorted(counts.items())
    )
    return (
        f"the cross-run history holds records past "
        f"{HISTORY_RETENTION_KEY}={bound} ({named}); run {PRUNE_COMMAND} on "
        f"the default branch to prune them"
    )


def _history_past_bound_report() -> str:
    """The sentence this run owes at its end, or "" when it owes none."""
    if not _history_past_bound:
        return ""
    return history_past_bound_sentence(_history_retention_bound, _history_past_bound)


def _report_history_past_bound(run_dir: Path) -> None:
    """Append the end-of-run note, when this run counted anything past the
    bound; nothing otherwise, so a deployment leaving the bound unset appends
    no event here. Called by each terminal path before the commit it leaves —
    completion and escalation, and not a pause, which is not an end.
    """
    sentence = _history_past_bound_report()
    if sentence:
        # A note, which is append_event's default kind: one kind is spelled
        # in one function, and `note` is already run_story's to spell.
        append_event(run_dir, sentence)


def _refuse_bad_history(
    directory: Path, problems: list[str], *, then: str = "run the story again"
) -> int:
    """Refuse a run — or a prune — whose cross-run history could not be read.

    `then` is what the caller asks the person to do once the line is repaired:
    a run says to run the story again, and l5-prune says to run it again.
    """
    return refuse(
        f"The cross-run history under {directory} could not be read:",
        problems,
        "Nothing was discarded, rewritten or dropped around: a store that "
        "repairs what it cannot parse is not append-only. Repair the named "
        f"line by hand, then {then}.",
    )


def prune_store(target_root: Path) -> int:
    """The orchestration side of l5-prune: rewrite the history on the default
    branch, and commit what was rewritten.

    The prune is store-wide maintenance and belongs on the base branch outside
    any run: a story run reads and reports and rewrites nothing, because two
    story branches that both rewrote the same file would conflict on merge in
    exactly the shape per-writer segments removed for the append. So this
    refuses when the tree is not standing on the repository's default branch —
    resolved the way the run's own --base check resolves it — refuses through
    the same bad-history refusal a run makes on a malformed line or an unusable
    bound, says so and exits 0 when the bound is unset or nothing is past it,
    and otherwise prunes, prints each rewritten file with the count dropped
    from it, and commits exactly the rewritten files with a message naming the
    bound. It does not push.
    """
    config = harness_config.load_config(target_root)
    default = resolve_base(target_root, config, None)
    standing = worktrees.standing_branch(target_root)
    if standing != default:
        where = f"branch {standing}" if standing else "a detached HEAD"
        return refuse(
            f"{PRUNE_COMMAND} rewrites the cross-run history and belongs on "
            f"the repository's default branch:",
            [f"this tree is standing on {where}, and the default branch is "
             f"{default}"],
            "Nothing was rewritten and nothing was committed. Check out "
            f"{default} and run {PRUNE_COMMAND} again.",
        )

    directory = harness_config.history_dir(target_root, config)
    pruned = prune_history(directory, config)
    if pruned.problems:
        return _refuse_bad_history(
            directory, pruned.problems, then=f"run {PRUNE_COMMAND} again")
    configured = config.get(HISTORY_RETENTION_KEY)
    if configured is None:
        print(f"{HISTORY_RETENTION_KEY} is unset; nothing to prune.")
        return 0
    if not pruned.dropped:
        print(f"Nothing in the cross-run history is past "
              f"{HISTORY_RETENTION_KEY}={configured}; nothing to prune.")
        return 0

    for name, count in sorted(pruned.dropped.items()):
        print(f"{name}: dropped {count} record(s)")
    relative = directory.relative_to(target_root)
    paths = [str(relative / name) for name in sorted(pruned.dropped)]
    added = _git(target_root, "add", "--", *paths)
    if added.returncode != 0:
        print(f"The rewritten files could not be staged: "
              f"{added.stderr.strip()}", file=sys.stderr)
        return 1
    committed = _git(
        target_root, "commit", "-m",
        f"Prune the cross-run history to {HISTORY_RETENTION_KEY}={configured}",
        "--", *paths,
    )
    if committed.returncode != 0:
        print(f"The rewritten files could not be committed: "
              f"{committed.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Committed the rewritten files on {default}; not pushed.")
    return 0


def append_event(
    run_dir: Path,
    message: str,
    *,
    kind: str = "note",
    stage: str | None = None,
    artifacts: list[str] | None = None,
    duration_seconds: float | None = None,
    verifier_outcome: str | None = None,
    retry_decision: str | None = None,
    retry_reason: str | None = None,
    retry_category: str | None = None,
    retry_stage: str | None = None,
    findings: int | None = None,
    filed: int | None = None,
    dropped: int | None = None,
    mode: str | None = None,
    position: str | None = None,
    cost_usd: float | None = None,
    scope_files: int | None = None,
    invocations: int | None = None,
    dedupe_ran: bool | None = None,
    inspection_made: bool | None = None,
    min_severity: int | None = None,
    routed: int | None = None,
    acted_on: int | None = None,
    abandoned: int | None = None,
    operation: str | None = None,
    finding: str | None = None,
    question: str | None = None,
    answer: str | None = None,
    source: str | None = None,
    rationale: str | None = None,
    confidence: str | None = None,
    blast_radius: str | None = None,
    rejection: str | None = None,
    rests_on_story_code: str | None = None,
    checkpoint: str | None = None,
    repair_commit: str | None = None,
    slug: str | None = None,
    judgement: str | None = None,
    judgement_words: str | None = None,
    restatement: dict | None = None,
    finding_as_written: dict | None = None,
) -> None:
    """Append one event in both renderings, from one call.

    events.log stays exactly what it was — one `[timestamp] message` line,
    written from the prose message alone — because it is the format l5-status
    reads and the appendix documents. The structured keyword fields feed
    execution-history.json, the same events rendered for a reader that wants
    to route a query rather than read a stream. One write path is the point:
    a second one, however correct, is drift waiting to happen.

    A third output rides on the same call and is not a second write path: the
    entry this builds is projected into every cross-run log whose declaration
    names its kind, so a record outlives the run directory it describes. What
    reaches which log is read from schemas/cross-run-history.schema.json; no
    condition here decides it, and events.log and execution-history.json keep
    exactly the format and content they have.

    History is evidence, never state. Nothing here is read back to make a
    routing decision; state.json remains the coordinator's only routing
    source.

    events.log is appended to so that a failed append leaves it as it was, and
    execution-history.json is rewritten whole through a temporary replaced into
    place, so a reader finds either rendering as it was or with the new entry
    and never half of either; a failure is raised naming the file.
    """
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    _append_text(run_dir / "events.log", f"[{stamp}] {message}\n")

    history = load_history(run_dir)
    entry: dict = {
        "sequence": len(history) + 1,
        "timestamp": stamp,
        "event": kind,
        "message": message,
    }
    optional = {
        "stage": stage,
        "artifacts": artifacts,
        "duration_seconds": duration_seconds,
        "verifier_outcome": verifier_outcome,
        "retry_decision": retry_decision,
        "retry_reason": retry_reason,
        "retry_category": retry_category,
        "retry_stage": retry_stage,
        # An inspection's three counts, flat keyword fields in the idiom
        # verifier_outcome and retry_decision already use: absent on every
        # entry that is not one, and present on one that is even where the
        # count is zero, because zero findings is an answer.
        "findings": findings,
        "filed": filed,
        "dropped": dropped,
        # What that inspection was and what it cost, on exactly the terms the
        # three counts above are on: omitted when absent, and absent is how an
        # invocation that reported no cost is recorded — a zero there would be
        # indistinguishable from an inspection that genuinely cost nothing.
        "mode": mode,
        # Which of the run's two inspections wrote the entry — the one before
        # the judging stage or the one after a completed story, spelled as
        # `inspection.POSITIONS` declares — beside `mode`, which is narrow for
        # both and so cannot say. On the same omitted-when-None terms: absent
        # on every entry that is not an inspection, and on a broad record,
        # which no run makes. The producer of an inspection record requires
        # it, so an inspection entry without one is not written at all.
        "position": position,
        "cost_usd": cost_usd,
        "scope_files": scope_files,
        "invocations": invocations,
        # Whether that inspection's filed query answered. Written on every
        # inspection entry including one where it did, rather than only where it
        # did not, because a boolean has a false to say and absence would then
        # mean either that or an entry written before this field existed — the
        # treatment `discarded_session_block` already gets one log over. The
        # `is not None` filter below is what lets a false through.
        "dedupe_ran": dedupe_ran,
        # Whether that inspection was made at all — whether an invocation
        # produced a findings artifact to read. Written on every inspection
        # entry, false included, for the reason `dedupe_ran` above is: a
        # boolean has a false to say, and absence would mean either that or an
        # entry written before this field existed. A false is the case this
        # exists for: an inspection whose invocations produced nothing used to
        # record zero findings, which is indistinguishable from one that looked
        # and found nothing.
        "inspection_made": inspection_made,
        # The severity floor an inspection ran under, or the floor a filing at
        # a run's completion applied: the one value its bounds resolved, which
        # the Inspector was told and the filing applied. Omitted when absent
        # on the same terms as the counts above, and absent is an inspection
        # or a filing that resolved no floor — bounds refused, nothing in
        # scope, an inspection that could not run — rather than a default
        # nobody resolved.
        "min_severity": min_severity,
        # The accounting after a verdict: how many findings the pre-stage
        # inspection routed to the story, and how many of those the verdict
        # acted on. On the same omitted-when-None terms as the counts above;
        # present on an accounting entry even where a count is zero, because
        # none acted on is an answer.
        "routed": routed,
        "acted_on": acted_on,
        # How many findings a spent pass allowance abandoned, on the same
        # omitted-when-None terms. It is what makes the abandonment durable:
        # the two spent-budget entries are the only ones that carry it, so a
        # record in the cross-run inspection log carrying it is an abandonment
        # and one that does not is one of the three kinds beside it — the kind
        # itself is not projected, so a field is what tells them apart.
        "abandoned": abandoned,
        # Which timed operation the entry completes, beside its
        # duration_seconds: the stage's own name for a stage, a fixed name for
        # a check or the inspection. It is the key the cross-run duration log
        # records an observation under and an announcement reads an estimate
        # under, so the two are one string. Absent on every entry that
        # completes nothing timed.
        "operation": operation,
        # A decision a repair pass carries, recorded where that pass is routed:
        # the finding it was made for, by its location, and the decision's own
        # words, which the decision log keeps because nothing else outlives
        # the run directory holding them. The rejection is the verification's
        # reason, on the entry that records a rejection as a record of its
        # own. Omitted when absent on the same terms as every field above, and
        # read by nothing that routes — confidence and blast_radius included.
        "finding": finding,
        "question": question,
        "answer": answer,
        "source": source,
        "rationale": rationale,
        "confidence": confidence,
        "blast_radius": blast_radius,
        "rejection": rejection,
        # A decision resting on the story's own code rather than on an
        # existing source: its mark as the verdict carried it, the commit the
        # coordinator made of the tree before the repair pass carrying it was
        # entered, and the commit holding the repair. Carried on the record of
        # such a decision and on the checkpoint, repair and roll-back entries,
        # omitted everywhere else, and routed on by nothing.
        "rests_on_story_code": rests_on_story_code,
        "checkpoint": checkpoint,
        "repair_commit": repair_commit,
        # What a verification made of one finding the run left, recorded at
        # completion so it outlives the run directory: the finding's slug,
        # which way it went, the verification's words or that none were
        # given, any restatement, and the finding as written wherever nothing
        # else will hold it. The judgement log keeps these words for the
        # decision log's reason, and nothing routes on any of them.
        "slug": slug,
        "judgement": judgement,
        "judgement_words": judgement_words,
        "restatement": restatement,
        "finding_as_written": finding_as_written,
    }
    entry.update({key: value for key, value in optional.items() if value is not None})
    history.append(entry)
    _write_text(_history_path(run_dir), json.dumps(history, indent=2) + "\n")
    _append_history_records(run_dir, entry, history)

    print(f"[{stamp}] {message}")


def _git(target_root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(target_root), *args],
        capture_output=True,
        text=True,
    )


def _revision(root: Path, revision: str = "HEAD") -> str:
    """The revision `root` is at, or "" when that cannot be established.

    Empty is the honest answer for a directory that is not a git repository,
    and every reader treats it as not-established rather than as a value to
    compare — which is what keeps the resume guard from refusing on evidence
    it does not have.
    """
    result = _git(root, "rev-parse", revision)
    return result.stdout.strip() if result.returncode == 0 else ""


def same_repository(target_root: Path, harness_root: Path) -> bool:
    """Whether both roots are one working tree, decided by toplevel equality.

    Decided from `git rev-parse --show-toplevel` in each root: shared only when
    both invocations succeed and report the same path. That is a question about
    the working tree and not about the repository: a linked worktree and its
    primary share one repository — one object store, one set of refs — and
    resolve to two toplevels, so they are not one tree here and the guard puts
    them to the recorded-revision comparison, which is the answer it needs. The
    revision read from the harness root is what that comparison is about, and
    under two trees of one repository it is a fact the run's own commits do
    not move.

    A failing invocation on either side is the not-established answer and
    returns False, which is the same one-directional bias `_revision`,
    `dirty_paths`, `completion_commits` and `base_problems` already take — a
    root that is not a git repository reports not-shared rather than a false
    shared.
    """
    target = _git(target_root, "rev-parse", "--show-toplevel")
    harness = _git(harness_root, "rev-parse", "--show-toplevel")
    if target.returncode != 0 or harness.returncode != 0:
        return False
    return target.stdout.strip() == harness.stdout.strip()


def dirty_paths(target_root: Path) -> list[str]:
    """The paths `git status --porcelain` reports as uncommitted, sorted.

    This is the whole of the clean-tree pre-flight's evidence, and it only
    *reads* the target repository: no commit, no branch, no stash, no index
    change. A root that is not a git repository, or a git that fails for any
    other reason, reports nothing dirty — the run is refused for what can be
    established, never for what cannot, which is the same bias the resume
    guard takes.

    Untracked files count, because a file no stage produced is exactly what
    `git add -A` would absorb into the run's commit. Ignored files do not,
    which is why a gitignored run directory is not what this is about.
    """
    result = _git(target_root, "status", "--porcelain")
    if result.returncode != 0:
        return []
    return porcelain_paths(result.stdout)


def porcelain_paths(porcelain: str) -> list[str]:
    """The paths `git status --porcelain` output names, sorted and distinct.

    The one reading of that output, shared by the clean-tree pre-flight and
    the comparison that decides whether a story branch is as its escalation
    left it, so the two cannot disagree about which paths a status names.
    """
    paths = []
    for line in porcelain.splitlines():
        entry = line[3:]
        # A rename is reported as "old -> new"; the new path is the one a
        # developer would look for, and the old one no longer exists.
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1]
        entry = entry.strip().strip('"')
        if entry:
            paths.append(entry)
    return sorted(set(paths))


def story_branch(config: dict, story_id: str) -> str:
    """The branch a story's run works on, derived in one place.

    The prefix comes from the target repository's config; no branch name is
    written into orchestration. It exists because two callers now need the
    name — the fresh run's RunState, and the pre-flight that asks whether that
    branch already holds the story's finished work — and two derivations would
    be one fact in two places.

    This promise used to read "no branch name and no default base branch is
    written into orchestration", and story-030 revised it rather than leaving
    it standing beside code that contradicts it: `resolve_base` below ends in
    the literal "main" when a repository states no base and publishes no
    origin/HEAD to read one from. The revision is deliberate — a fallback that
    is *only* documented is a fallback nobody has exercised — and the literal
    is confined to that one line, which is the half of the sentence that still
    holds and is the half worth keeping true.
    """
    return config.get("branch_prefix", "story/") + story_id


def resolve_base(target_root: Path, config: dict, base: str | None) -> str:
    """The branch a story's branch is cut from, settled in one place.

    Four steps, first answer winning: the `base` argument when the developer
    declared one, the target repository's optional `base_branch` config key,
    the branch `refs/remotes/origin/HEAD` names, and the literal "main". The
    normal case is the third — a developer standing on the repository's own
    default branch needs no flag and no configuration — and the fourth exists
    only so a repository that publishes no origin/HEAD still has an answer.

    Both entry points read this; the base is derived here and nowhere else, so
    `l5-run` and `l5-plan` cannot disagree about what a story branches from.
    """
    if base is not None:
        return base
    configured = config.get("base_branch")
    if configured:
        return configured
    # A ref that is unset returns non-zero, which is the same as having no
    # answer here: fall through rather than reporting a failure.
    result = _git(target_root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if result.returncode == 0:
        prefix = "refs/remotes/origin/"
        ref = result.stdout.strip()
        if ref.startswith(prefix) and ref[len(prefix):]:
            return ref[len(prefix):]
    return "main"


def _base_remote(target_root: Path, base: str) -> str:
    """The remote the base is pushed to, or "" when there is none to name.

    Git's own record first — `branch.<base>.remote`, which a branch that tracks
    something has stated — and the repository's remotes otherwise, preferring
    `origin` and taking the first one named when there is no `origin`. A
    repository with no remote has nothing to name and answers "".

    It is a function rather than two copies because two readers need it: the
    tracking ref below, and the refresh that brings that ref up to date. Two
    derivations would be two answers to which remote the base belongs to.
    Since story-200 the derivation itself lives in `git_remote`, where every
    other asker in the harness reads it, so the one answer the two readers here
    share is the one answer the rest of the harness shares with them; this
    function stays because what it names — the remote the *base* belongs to —
    is what those two readers ask for.
    """
    return git_remote.resolve(target_root, base)


#: The prefix that runs every git command this module sends to a remote -- the
#: two fetches, the run's push of its story branch and the read-back of that
#: branch's tip -- with git's terminal prompting disabled.
#: `GIT_TERMINAL_PROMPT=0` is the only thing git reads for this --
#: there is no configuration equivalent -- so it has to reach the child's
#: environment, and it reaches it through `env` rather than through a copy of
#: this process's own. That is not a detour around the standing scan in
#: `tests/test_foreign_work_refusal.py` but the thing that scan is about: this
#: module reads no environment at all, so no flag or variable anywhere can tell
#: a check here to stand down, and setting one variable for one child does not
#: need a read to do it. A platform with no `env` on its path raises `OSError`
#: at the spawn, which the caller reports as a refresh it could not make.
NO_TERMINAL_PROMPT = ("env", "GIT_TERMINAL_PROMPT=0")

#: The bound in seconds on every *read* this module makes of a remote: the two
#: fetches -- the refresh below and `fetch_story_branch` -- and the read-back of
#: a story branch's tip, which the run makes after its push and the two re-run
#: refusals make to say whether the remote holds a finished branch. Deliberately
#: one bound for all of them rather than one per site: each is one ref asked of
#: the same remote, so a second constant would be a second answer that can
#: disagree with this one. The push is not a read and has a bound of its own,
#: `PUSH_TIMEOUT_SECONDS` below, for the reasons written there. It is a real
#: duration rather than zero, because zero here would mean no bound at all --
#: which is the failure a bound exists to prevent -- and twenty seconds is
#: chosen because every read here is one ref, which is fast on any healthy
#: remote: twenty seconds reads as slow rather than as hung.
#:
#: It is a constant in harness source rather than a configured key, unlike
#: `sync_timeout_seconds` and `filed_query_timeout_seconds`, which bound
#: commands a *target* supplies and whose cost is therefore the target's to
#: state. Nothing about a read of one ref is a target's choice, and a
#: configured key is permanent surface for a knob nobody is expected to turn.
#: Adding the key later, if a real remote proves this wrong, is a small change.
FETCH_TIMEOUT_SECONDS = 20

#: The bound in seconds on the run's push of its story branch, which is longer
#: than the read bound above for two reasons, and both are the push's own. A
#: push carries every commit the story made over the network rather than one
#: ref's worth of answer, so a slow link takes longer over it. And a push runs
#: the repository's own pre-push hooks before it sends anything, inside this
#: same bound: a repository may make those do real work -- a lint, a quick test
#: pass -- and five minutes leaves room for a hook that does a few minutes of it
#: while still reading a hook that runs past it, or one waiting on a prompt
#: nobody is there to answer, as hung rather than slow. Like the read bound it
#: is a real duration, because zero would be no bound, and it is a constant in
#: harness source rather than a configured key for the same reason: nothing
#: about a completed run's push is a target's choice to tune. A push killed at
#: the bound costs a completed run nothing but a printed command, which is the
#: whole of what being generous here risks.
PUSH_TIMEOUT_SECONDS = 300


def _kill_group(process: subprocess.Popen) -> None:
    """Kill the process group a remote command leads, not merely the command.

    Every git command this module sends to a remote is spawned in its own
    session, so a kill delivered to its group reaches the children it spawned
    -- the ssh git runs for an ssh remote, above all, and a push's pre-push
    hook. Killing the process alone would leave that child running past the
    bound, which is the whole reason the session is new.

    `suite_pass.runner_version` kills through this too, when the runner the
    clean-clone check asks for its version runs past its bound: that runner is
    spawned in its own session for the same reason, and the kill is reused
    rather than written a fifth time.

    Three near-identical copies of this live in `orchestration/filed_query.py`,
    `orchestration/command_transport.py` and `orchestration/item_update.py`.
    That is known; extracting them into one home is a separate story and not
    this one, and a fourth copy here is cheaper than widening this story's
    scope to three modules it otherwise does not touch.
    """
    # `getpgid` and `killpg` are imported by name rather than reached through
    # `os`, so this module still names no environment reader at all -- see
    # NO_TERMINAL_PROMPT above for what that property is for. A process-group
    # kill reads no environment; being able to see at a glance that nothing
    # here does is worth the import.
    from os import getpgid, killpg
    from signal import SIGKILL

    try:
        killpg(getpgid(process.pid), SIGKILL)
    except OSError:
        # The group is already gone, or this platform will not answer for it.
        # Either way the process itself must not be left behind.
        try:
            process.kill()
        except OSError:
            pass


@dataclass(frozen=True)
class _RemoteOutcome:
    """What one bounded git command against a remote did.

    Every site that sends git to a remote consumes this one shape -- the two
    fetches, the run's push of its story branch, and the read-back of that
    branch's tip -- so no site words an outcome its own way. `act` is the git
    subcommand that was run and `bound` the seconds it was given, both carried
    so the words describing a failure name the act that failed and the bound it
    was killed at: a push is never described as a fetch.

    The three ways a command can fail to succeed are reported distinctly,
    because they are three different things to say to a developer:
    `spawn_problem` is a command the platform would not start at all,
    `timed_out` is one killed at the bound, and a non-zero `returncode` is a
    remote that answered with an error. `returncode` is None for the first two,
    since neither produced one.
    """

    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    spawn_problem: str = ""
    act: str = "fetch"
    bound: float | None = None

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0


def _bounded_fetch(argv: list[str]) -> _RemoteOutcome:
    """Spawn a git fetch, wait on it under FETCH_TIMEOUT_SECONDS, report.

    The fetch is one caller of `_bounded_remote`, the helper every git command
    this module sends to a remote goes through, rather than a copy of it. It is
    kept as a name because both fetch sites read as one act against one bound,
    and `FETCH_TIMEOUT_SECONDS` is read here at call time rather than frozen
    into a default, so a bound substituted for it is the bound the fetch gets.
    """
    return _bounded_remote(argv, act="fetch", bound=FETCH_TIMEOUT_SECONDS)


def _bounded_remote(argv: list[str], *, act: str, bound: float) -> _RemoteOutcome:
    """Spawn one git command against a remote, wait on it under `bound`, report.

    The one bounded, prompt-free way this module runs git against a remote:
    the two fetches through `_bounded_fetch`, the run's push of its story
    branch under `PUSH_TIMEOUT_SECONDS`, and the read-back of that branch's tip
    under `FETCH_TIMEOUT_SECONDS`. `act` names the git subcommand, so a failure
    is worded as what it was.

    It raises on nothing, so a caller can be total: a platform that refuses the
    spawn, a command that exits non-zero and a command that never comes back
    all come back as an outcome. On expiry the process group is killed and the
    process reaped, so no child of the command outlives the bound and no zombie
    is left behind.

    The bound is what `refresh_base`'s docstring promises and what every other
    caller needs for the same reason: the ways git stalls against a remote
    rather than answering -- a host that drops packets instead of refusing
    them, an unknown ssh host key, a passphrase with no agent, and for a push a
    pre-push hook waiting on input -- are not reached by `GIT_TERMINAL_PROMPT`,
    because the middle two ask on `/dev/tty`.

    What is bounded is the command *answering*, and that is why the output goes
    to files rather than to pipes. `communicate` waits for the pipes to reach
    end of file, which is a different event: a command that exited zero while
    something it spawned still holds the inherited descriptors -- git's own
    background maintenance is the obvious candidate -- would be killed and
    reported as one that never answered, which is exactly backwards. It would
    also make the reap after the kill unbounded, since a descendant that
    escaped the group by starting a session of its own holds those pipes open
    for as long as it lives. Waiting on the process itself has neither
    property, and the reap is bounded by the same bound so the kill and its
    aftermath cannot between them outlast twice the bound.
    """
    with tempfile.TemporaryDirectory(prefix=f"l5-{act}-") as scratch:
        out_path = Path(scratch) / "stdout"
        err_path = Path(scratch) / "stderr"
        try:
            with open(out_path, "w") as out, open(err_path, "w") as err:
                process = subprocess.Popen(
                    argv,
                    stdout=out,
                    stderr=err,
                    start_new_session=True,
                )
        except OSError as problem:
            return _RemoteOutcome(
                spawn_problem=" ".join(str(problem).split()), act=act,
                bound=bound,
            )
        timed_out = False
        try:
            process.wait(timeout=bound)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_group(process)
            # Reaped after the kill so the command does not linger as a zombie,
            # and reaped under a bound because a reap that could wait forever
            # would give back the very guarantee the kill just established.
            try:
                process.wait(timeout=bound)
            except subprocess.TimeoutExpired:
                pass
        # What the command managed to say before it was killed is kept, though
        # a stalled command has usually said nothing.
        stdout = _read_remote_output(out_path)
        stderr = _read_remote_output(err_path)
    if timed_out:
        return _RemoteOutcome(stdout=stdout, stderr=stderr, timed_out=True,
                              act=act, bound=bound)
    return _RemoteOutcome(
        returncode=process.returncode, stdout=stdout, stderr=stderr, act=act,
        bound=bound,
    )


def _read_remote_output(path: Path) -> str:
    """What a bounded remote command wrote to one of its output files.

    A file that was never written, or that carries bytes this platform cannot
    decode, reports nothing rather than raising: `_bounded_remote` raises on
    nothing, and what a command said is a detail in a sentence rather than
    something anything decides from -- except the read-back's answer, which is
    parsed, and an unreadable answer there reads as one naming no tip.
    """
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def _remote_detail(outcome: _RemoteOutcome) -> str:
    """How this module words each way a remote command failed to succeed.

    One wording for every git command this module sends to a remote, so no two
    sites describe the same outcome two ways, and each names the act that
    failed: a spawn the platform refused carries what the platform said, an
    expiry names the bound it was killed at, and a non-zero exit carries what
    git wrote, or the exit status when git wrote nothing. The two fetches
    therefore still word one outcome identically, and a push is never
    described as a fetch.

    It is only asked of an outcome that did not succeed; a successful command
    has no detail to give and its callers do not ask.
    """
    if outcome.spawn_problem:
        return f"git {outcome.act} could not be started: {outcome.spawn_problem}"
    if outcome.timed_out:
        return (
            f"git {outcome.act} did not answer within {outcome.bound}s and was "
            "killed at that bound"
        )
    said = _without_hints(outcome.stderr) or _without_hints(outcome.stdout)
    if said:
        return " ".join(said.split())
    return f"git {outcome.act} exited {outcome.returncode}"


def _without_hints(text: str) -> str:
    """What git said, less the lines it marks as advice.

    A refused push is followed by `hint:` lines suggesting what to run next,
    and an account that carried them would be offering commands it did not
    choose -- including, after a remote that diverged, one this module offers
    none of on purpose. What happened is in the other lines.
    """
    kept = [line for line in text.splitlines()
            if not line.lstrip().startswith("hint:")]
    return "\n".join(kept).strip()


def refresh_base(target_root: Path, base: str) -> str:
    """Bring the base's remote-tracking ref up to date, reporting why not.

    The empty string means the check below may go ahead on current
    information: either the ref was refreshed, or there was nothing to refresh
    — no remote, no remote-tracking counterpart, or a counterpart that is not a
    remote-tracking ref at all. A single sentence means a refresh was attempted
    and could not be made, and it is the caller's to print and to record.

    This exists because `base_problems`' second leg compares the base against
    its *local* remote-tracking ref, and nothing refreshed that ref first: a
    checkout that has not fetched since the base moved has the two in
    agreement, both behind, and the check passes cleanly while the branch is
    cut from a tree the shared base left behind. Refreshing first is the whole
    of what this changes; what the check *decides* is untouched, and nothing
    here rebases, pulls or moves anything on the developer's behalf.

    What is fetched is one ref into one ref, named explicitly rather than left
    to the remote's configured refspec, so a refresh cannot touch a ref the
    check is not about — and nothing else: not the working tree, not the index,
    not HEAD. It runs under `NO_TERMINAL_PROMPT` above, so a checkout with no
    credentials reports a reason rather than hanging a pre-flight on a password
    prompt.

    The fetch is also bounded at `FETCH_TIMEOUT_SECONDS`, and the process group
    it leads is killed at that bound. Prompt suppression does not reach every
    way a remote can decline to answer: a TCP connection to a host that drops
    packets rather than refusing them simply waits, and an unknown ssh host key
    or a passphrase with no agent asks on `/dev/tty`, which
    `GIT_TERMINAL_PROMPT` does not govern. So the bound is what makes this
    promise cover a remote that answers with *nothing* as well as one that
    answers with an error.

    A refresh that cannot be made is reported and never refused. This is
    network work in a pre-flight, and this harness's standing bias is that
    reporting may not become the failure: offline, an unreachable remote,
    absent credentials, and a remote that never comes back all leave the check
    exactly where it was, answering from what is known and saying that is what
    it did. A fetch killed at the bound is reported by the same one sentence a
    fetch that failed is reported by, with the bound named in its detail.
    """
    tracking = _base_tracking_ref(target_root, base)
    if tracking is None or not tracking.startswith("refs/remotes/"):
        return ""
    remote = _base_remote(target_root, base)
    if not remote:
        return ""
    merge = _git(target_root, "config", f"branch.{base}.merge")
    remote_branch = merge.stdout.strip() if merge.returncode == 0 else ""
    if not remote_branch:
        remote_branch = f"refs/heads/{base}"
    fetched = _bounded_fetch(
        [
            *NO_TERMINAL_PROMPT,
            "git",
            "-C",
            str(target_root),
            "fetch",
            "--quiet",
            remote,
            f"+{remote_branch}:{tracking}",
        ]
    )
    if fetched.succeeded:
        return ""
    detail = _remote_detail(fetched)
    short = tracking.removeprefix("refs/remotes/")
    return (
        f"the base {base} could not be refreshed from {remote} ({detail}), so "
        f"the base check answered from {short} as the last fetch left it"
    )


def _base_tracking_ref(target_root: Path, base: str) -> str | None:
    """The base's remote-tracking counterpart, or None when there is none.

    The configured upstream first, because a branch that states one has stated
    the answer; the base's own name under the resolved remote otherwise, which
    is what a branch pushed without tracking configuration has. Anything that
    does not resolve is no counterpart at all, and the caller then says
    nothing rather than something false.

    Within a run the counterpart is held through the pre-flight base checks,
    which are its only readers in a run — the refresh, the check that the base
    agrees with its remote, and the check that the base has not already
    finished the story — and the run forgets it at the cut of its worktree,
    where the pre-flight ends. Nothing in that stretch can change it: the
    refresh fetches only into a counterpart that already exists, which moves
    where the ref points and never its name or whether it exists, and nothing
    else in the pre-flight writes a ref or a branch's configuration. A
    counterpart that vanished anyway would be read by each of those readers as
    absent, the same answer as having none. A named counterpart is held, and
    so is "none" where the run holds git's answer that the base has no remote
    to name one under. A remote that names no `refs/remotes/<remote>/<base>`
    is not told from a git that failed by anything read here, so that "none"
    is asked again by the next reader.
    """

    def ask() -> tuple[str | None, bool]:
        upstream = _git(
            target_root, "rev-parse", "--verify", "--symbolic-full-name",
            f"{base}@{{upstream}}"
        )
        if upstream.returncode == 0 and upstream.stdout.strip():
            return upstream.stdout.strip(), True
        remote = _base_remote(target_root, base)
        if not remote:
            # No remote at all is git's own answer where the run holds it, and
            # a base with no remote has no counterpart to name.
            return None, git_remote.answered(target_root, base)
        candidate = f"refs/remotes/{remote}/{base}"
        if _git(target_root, "rev-parse", "--verify", candidate).returncode != 0:
            return None, False
        return candidate, True

    return held_answers.held(BASE_TRACKING, (str(target_root), base), ask)


#: The kind of answer `_base_tracking_ref` holds within a run.
BASE_TRACKING = "base's remote-tracking counterpart"


def base_problems(
    target_root: Path, base: str, declared: bool, *, from_head: bool = True
) -> list[str]:
    """What refuses a run or a plan that would cut a branch from `base`.

    The empty list is the whole of "go ahead". A declared base is checked for
    one thing only — that the ref resolves — because stating a base is stating
    a deliberate departure: branching one story from another's branch is the
    case it exists for, so neither leg below applies to it.

    Otherwise two legs, in this order, returning after the first that has
    something to say. Leg one is that HEAD is standing on the base, because a
    branch cut from HEAD is cut from what is checked out. Leg two is that the
    base matches its remote-tracking counterpart in *either* direction —
    behind, ahead or diverged — because a branch cut from a local base that is
    not the shared one is a branch nobody else can see the history of. Only the
    first is printed when both hold: the second is not actionable until the
    first is fixed, and two refusals for one act read as two problems.

    `from_head` says whether the caller cuts the branch from HEAD, and it is the
    whole of what leg one is about. A caller that cuts from the base *by name* —
    which since story-117 is every caller that creates a worktree — passes
    False, because where the developer happens to be standing decides nothing
    for it, and asking anyway would refuse a plan or a run for a fact about a
    tree neither is going to touch. It defaults to True so that every caller
    that cut from HEAD before this parameter existed is unchanged by it, and so
    that this stays one definition of the check with one refusal that prints
    it rather than a second copy with one leg removed. The ref-resolves
    question and leg two are asked wherever a branch is cut.

    It carries the one-directional bias `unchanged_since_escalation` and
    `dirty_paths` already take: a root that is not a git repository, a base
    with no remote-tracking counterpart, a repository with no remote and any
    git invocation that fails all report *no* problem rather than a false one.
    A detached HEAD is the exception, and it is not an inconsistency — it is
    establishably not on the base, so it refuses like any other branch would.
    """
    if _git(target_root, "rev-parse", "--git-dir").returncode != 0:
        return []
    if _git(target_root, "rev-parse", "--verify", f"{base}^{{commit}}").returncode != 0:
        # A declared base that does not resolve is the developer naming
        # something that is not there. An undeclared one that does not resolve
        # is the harness having guessed, which establishes nothing.
        if declared:
            return [f"the base {base} does not resolve to a commit in {target_root}"]
        return []
    if declared:
        return []

    if from_head:
        head = _git(target_root, "rev-parse", "--abbrev-ref", "HEAD")
        if head.returncode == 0 and head.stdout.strip():
            current = head.stdout.strip()
            if current != base:
                where = "a detached HEAD" if current == "HEAD" else f"branch {current}"
                return [
                    f"HEAD is on {where}, not on the base {base}, so a new story "
                    f"branch would be cut from there instead"
                ]

    tracking = _base_tracking_ref(target_root, base)
    if tracking is None:
        return []
    counts = _git(target_root, "rev-list", "--left-right", "--count", f"{tracking}...{base}")
    if counts.returncode != 0:
        return []
    fields = counts.stdout.split()
    if len(fields) != 2:
        return []
    try:
        behind, ahead = int(fields[0]), int(fields[1])
    except ValueError:
        return []
    if not behind and not ahead:
        return []
    short = tracking.removeprefix("refs/remotes/")
    differences = []
    if ahead:
        differences.append(f"{ahead} commit(s) ahead of")
    if behind:
        differences.append(f"{behind} commit(s) behind")
    return [
        f"the base {base} is {' and '.join(differences)} {short}, so a new "
        f"story branch would be cut from a base that is not the shared one"
    ]


def branch_behind(target_root: Path, branch: str, base: str) -> int | None:
    """How many commits of `base` are not reachable from `branch`.

    None when that cannot be established, on the same bias as everything else
    reading the target repository here. It feeds a note on an existing story
    branch and no refusal: an existing branch is reported, never refused,
    because resume must keep working whatever the base has done since.
    """
    result = _git(target_root, "rev-list", "--count", f"{branch}..{base}")
    if result.returncode != 0:
        return None
    try:
        return int(result.stdout.strip())
    except ValueError:
        return None


@dataclass(frozen=True)
class RunRoot:
    """Where a run works, and how that was decided.

    `path` may not exist yet: resolving where a run works is a *decision* and
    creating the worktree is an *act*, and this repository keeps every refusal
    above every act. So the decision is made early — above the run directory,
    the state read and the dirty-tree check, all of which have to read the tree
    the run will actually work in — and `create` says whether the act is still
    owed when the run reaches the point its branch checkout used to sit at.
    """

    path: Path
    branch: str
    reason: str
    create: bool


def resolve_run_root(target_root: Path, config: dict, branch: str) -> RunRoot:
    """Which tree this run works in: the invoked one, an existing worktree, or a new one.

    Three answers, first winning. The invoked tree when it already stands on
    the story branch — which is what approve and run at the end of planning
    starts the run in, since planning left its worktree standing there, and there is nothing
    to create. An existing worktree for that branch when there is one, so a
    resume returns to the tree its earlier entry worked in and two runs of one
    story never stand in two trees on one branch. Otherwise a new worktree at
    the path `worktrees.worktree_path` derives, which is outside the repository
    and is created below, once every refusal has been made.

    The developer's own checkout is therefore left where it is unless it is
    already standing on the story branch: nothing checks it out, nothing
    commits to it, and its uncommitted work is neither read nor absorbed.
    """
    if worktrees.stands_on(target_root, branch):
        return RunRoot(target_root, branch, "the invoked tree stands on it", False)
    found = worktrees.find(target_root, branch)
    if found is not None:
        return RunRoot(found, branch, "an existing worktree stands on it", False)
    return RunRoot(
        worktrees.worktree_path(target_root, config, branch),
        branch,
        "a new worktree for it",
        True,
    )


def link_configured_build_state(
    source_root: Path, destination: Path, config: dict
) -> worktrees.BuildState:
    """Give `destination` the build state the target's configured commands name.

    The directories come from the commands the target already configures — the
    first word of `test_command`, and `verification_runner` — so no directory
    name is written into the harness and a target naming its environments
    differently needs no change. This is the whole of the configuration reading;
    `worktrees.interpreter_roots` decides which words have a root to link and
    `worktrees.link_build_state` does the linking, so the clean-clone path and
    this one share both.

    Reported, never raised, and no caller refuses on the result: a command word
    that is absolute, that is a bare name looked up on PATH, or whose root is
    absent from the source leaves nothing linked and every existing report for a
    command that could not be run exactly as it was.
    """
    command = config.get("test_command")
    words: list[str | None] = []
    if command:
        try:
            argv = shlex.split(command)
        except ValueError:
            # A command the harness cannot split is a command it cannot derive
            # a root from. Whatever else that breaks is the existing reports'
            # business; nothing new is refused here.
            argv = []
        if argv:
            words.append(argv[0])
    words.append(config.get("verification_runner"))
    return worktrees.link_build_state(
        source_root, destination, worktrees.interpreter_roots(words)
    )


def branch_exists(target_root: Path, branch: str) -> bool:
    """Whether `branch` resolves to a commit in this repository."""
    return _git(target_root, "rev-parse", "--verify", branch).returncode == 0


@dataclass(frozen=True)
class StoryBranchFetch:
    """Whether a story branch resolves here, and why this clone could not ask.

    `resolved` is what `fetch_story_branch` has always answered: whether the
    branch resolves in this clone once the fetch, if there was one, is done.

    `problem` follows `refresh_base`'s convention — the empty string means the
    caller may go ahead on what it knows, so a caller that would otherwise say
    the remote does not have the branch may say it. A non-empty problem is one
    sentence saying why this clone could not ask, and a caller that has one may
    not say anything about what the remote holds, because nothing established
    it.
    """

    resolved: bool
    problem: str = ""


def fetch_story_branch(
    target_root: Path, config: dict, branch: str
) -> StoryBranchFetch:
    """Bring a story branch that exists only on the remote into this clone.

    A plan is pushed from the worktree it was written in and that worktree is
    removed when the developer chooses approve and exit, so a story's artifact is routinely
    on its branch on the remote and in no tree here. Fetching it is what makes
    `l5-run --story <story-id>` work from a clone that has never seen the
    story. A brief key given to `l5-run` finds only the stories this clone
    knows, so a story planned elsewhere and never fetched is reached by
    `--story`, which takes this path.

    It reports whether the branch resolves afterwards *and* why it could not
    ask, in the shape `refresh_base` uses: a spawn the platform refused, a
    fetch killed at the `FETCH_TIMEOUT_SECONDS` bound together with the process
    group it leads — being bounded changes nothing about what this answers, a
    fetch killed at the bound leaving the branch unfetched — a non-zero
    exit carrying what git said, and a clone with no remote configured at all
    each come back as their own sentence. The problem is empty when the fetch
    succeeded, when the branch already resolved without a fetch, and when the
    fetch exited zero without producing the branch — the last because a remote
    that answered and did not have the branch is a remote that does not have
    it, which is what the caller's existing sentence correctly says.

    Which remote is asked is `git_remote.resolve`, the one resolver every
    asker in the harness calls, rather than a choice composed here: since
    story-200 this path reads the branch's own tracking configuration first
    like its neighbours do, and a clone whose one remote is named something
    other than `origin` is answered by that remote here exactly as it is
    everywhere else.

    It runs under `NO_TERMINAL_PROMPT`, as its sibling does, so a checkout with
    no credentials reports a reason rather than blocking on a prompt whose
    output is redirected to a file the developer never sees.

    The one-directional bias still holds and is what the reported reason is
    for: this answers rather than raises, so a clone that could not ask answers
    that the branch does not resolve here — and now says why, so the caller
    refuses with something it established rather than with a statement about a
    remote nobody reached.
    """
    if branch_exists(target_root, branch):
        return StoryBranchFetch(resolved=True)
    remote = git_remote.resolve(target_root)
    if not remote:
        # Not silence: a clone with no remote is one that could not ask, and a
        # caller told nothing here would say the branch is absent from a remote
        # that does not exist. Decided before any fetch is spawned, so the
        # empty answer produces this sentence rather than a fetch's.
        return StoryBranchFetch(
            resolved=False,
            problem=(
                f"there is no remote configured in {target_root} to ask for "
                f"branch {branch}"
            ),
        )
    fetched = _bounded_fetch(
        [
            *NO_TERMINAL_PROMPT,
            "git",
            "-C",
            str(target_root),
            "fetch",
            remote,
            f"{branch}:{branch}",
        ]
    )
    problem = ""
    if not fetched.succeeded:
        problem = (
            f"branch {branch} could not be fetched from {remote} "
            f"({_remote_detail(fetched)})"
        )
    return StoryBranchFetch(
        resolved=branch_exists(target_root, branch), problem=problem
    )


#: How many commits an account of a branch the remote does not hold names one by
#: one. A story branch carries a handful, but a remote this clone has never
#: fetched from is known to hold nothing, and a list of the whole history would
#: bury the command beneath it. The rest are not dropped silently: the account
#: says how many more there are.
UNPUSHED_LISTED = 10


@dataclass(frozen=True)
class RemoteStanding:
    """Where a remote's copy of a branch stands against this clone's.

    Read through `_bounded_remote` with `git ls-remote`, so it is bounded and
    prompt-free like every other git command this module sends to a remote,
    and it changes nothing anywhere: not the remote, not a local ref, not the
    tree. The run's push reads it back after pushing, and both re-run refusals
    read it to say whether a finished branch is on the remote.

    `local_tip` is the branch's commit in this clone. `remote_tip` is what the
    remote reports for the same branch, and empty where the remote reports no
    such branch or could not be read. `read_problem` is why it could not be read,
    and empty where it was. `diverged` is the remote's branch holding commits
    this clone's branch does not contain -- its tip is not this branch's tip
    and is not an ancestor of it. `moved_past` is the one case of that in which
    the remote's branch still holds this branch's tip: its tip is a commit this
    clone has, and this branch's tip is an ancestor of it, so the remote holds
    every commit here and has moved on with commits after them -- what an
    "update branch" merge or a follow-up commit pushed from another clone
    leaves. It is decidable only where this clone has fetched the remote's
    tip; a tip this clone has never seen is not taken to contain anything.
    `missing` names, as "<sha> <subject>", the
    commits on this clone's branch the remote is not known to hold, at most
    `UNPUSHED_LISTED` of them, with `missing_beyond` counting the rest.

    "Not known to hold" is the accurate claim and the only one made: where the
    remote's tip was read and this clone has it, the commits are those between
    that tip and this branch's; where it could not be read, or names a commit
    this clone has never seen, they are those no ref this clone keeps for that
    remote reaches -- which is what this clone knows of the remote, and says
    nothing about what the remote holds beyond it.
    """

    remote: str
    branch: str
    local_tip: str
    remote_tip: str = ""
    read_problem: str = ""
    diverged: bool = False
    moved_past: bool = False
    missing: tuple[str, ...] = ()
    missing_beyond: int = 0

    @property
    def holds_tip(self) -> bool:
        """The remote was read and reports this branch at this clone's tip.

        This is what a push counts as landed: equality, never containment.
        """
        return (not self.read_problem and bool(self.local_tip)
                and self.remote_tip == self.local_tip)

    @property
    def contains_tip(self) -> bool:
        """The remote holds this clone's tip: at it, or moved on past it."""
        return self.holds_tip or (not self.read_problem and self.moved_past)


def _branch_tip(target_root: Path, branch: str) -> str:
    """The commit `branch` names in this clone, or "" where it names none."""
    result = _git(target_root, "rev-parse", "--verify", "--quiet",
                  f"refs/heads/{branch}^{{commit}}")
    return result.stdout.strip() if result.returncode == 0 else ""


def _listed_commits(target_root: Path, *revisions: str) -> tuple[tuple[str, ...], int]:
    """The commits `revisions` select, as "<sha> <subject>", and how many more.

    At most `UNPUSHED_LISTED` are named, newest first; the second value counts
    the rest so an account can say there are more rather than stop silently.
    A git that cannot answer names nothing, which an account reports as nothing
    it can name rather than as a branch the remote holds whole.
    """
    result = _git(target_root, "log", "--format=%h %s", *revisions)
    if result.returncode != 0:
        return (), 0
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    return tuple(lines[:UNPUSHED_LISTED]), max(0, len(lines) - UNPUSHED_LISTED)


def _not_known_to_the_remote(
    target_root: Path, local_tip: str, remote: str
) -> tuple[tuple[str, ...], int]:
    """The commits on `local_tip` that no ref this clone keeps for `remote` reaches."""
    return _listed_commits(target_root, local_tip, "--not", f"--remotes={remote}")


def read_remote_standing(
    target_root: Path,
    remote: str,
    branch: str,
    *,
    not_known: tuple[tuple[str, ...], int] | None = None,
) -> RemoteStanding:
    """Ask `remote` where its `branch` points and compare it with this clone's.

    `not_known` is what to name as not known to the remote where the remote's
    own tip cannot settle it -- it could not be read, or it names a commit this
    clone has never seen. The run's push passes the reading it took *before*
    pushing, because a push that git reports as landed updates the ref this
    clone keeps for the remote, and a reading taken afterwards would then call
    commits known that the read-back could not confirm. Omitted, it is taken
    now.

    What is read is the remote's *push* URL, which git answers with the plain
    URL where no separate one is set: the question is where a push of this
    branch lands, and a remote whose fetch URL names somewhere else would
    otherwise be read at a repository the push never reached. It is the same
    remote `git_remote.resolve` answered, asked at the address
    `git_remote.push_address` gives — the one asker of where a push to a
    remote lands, which the published pass reads too and which a run holds
    from this read-back until it ends — so no second rule chooses between
    remotes and no second place asks where a push goes.

    Raises on nothing: a remote that cannot be read is a standing whose
    `read_problem` says why, in the words `_remote_detail` gives every remote
    command.
    """
    local = _branch_tip(target_root, branch)
    address = git_remote.push_address(target_root, remote)
    read = _bounded_remote(
        [
            *NO_TERMINAL_PROMPT,
            "git",
            "-C",
            str(target_root),
            "ls-remote",
            address or remote,
            f"refs/heads/{branch}",
        ],
        act="ls-remote",
        bound=FETCH_TIMEOUT_SECONDS,
    )

    def fallback() -> tuple[tuple[str, ...], int]:
        if not_known is not None:
            return not_known
        return _not_known_to_the_remote(target_root, local, remote) if local else ((), 0)

    if not read.succeeded:
        missing, beyond = fallback()
        return RemoteStanding(
            remote=remote, branch=branch, local_tip=local,
            read_problem=_remote_detail(read), missing=missing,
            missing_beyond=beyond,
        )
    wanted = f"refs/heads/{branch}"
    tip = ""
    for line in read.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == wanted:
            tip = parts[0]
            break
    if not local or tip == local:
        return RemoteStanding(remote=remote, branch=branch, local_tip=local,
                              remote_tip=tip)
    known_here = bool(tip) and _git(
        target_root, "cat-file", "-e", f"{tip}^{{commit}}").returncode == 0
    diverged = bool(tip) and not (
        known_here and _git(target_root, "merge-base", "--is-ancestor",
                            tip, local).returncode == 0
    )
    moved_past = known_here and _git(
        target_root, "merge-base", "--is-ancestor", local, tip).returncode == 0
    if known_here:
        missing, beyond = _listed_commits(target_root, f"{tip}..{local}")
    else:
        missing, beyond = fallback()
    return RemoteStanding(
        remote=remote, branch=branch, local_tip=local, remote_tip=tip,
        diverged=diverged, moved_past=moved_past, missing=missing,
        missing_beyond=beyond,
    )


def push_command(remote: str, branch: str) -> str:
    """The command that sends `branch` to `remote`, never forcing.

    Spelled once so every account that offers it offers the same command, and
    so none can offer a forced one: a refspec without `+`, no `--force` and no
    `--force-with-lease`. An account of a remote that has diverged offers no
    command at all, because the only push that would make its branch this
    clone's tip is one that discards the commits the remote holds.
    """
    return f"git push {remote} {branch}"


def _commits_clause(standing: RemoteStanding) -> str:
    """The commits on the branch the remote is not known to hold, as a clause."""
    if not standing.missing:
        return "none this clone can name"
    named = "; ".join(standing.missing)
    if standing.missing_beyond:
        named += f"; and {standing.missing_beyond} earlier"
    return named


def remote_standing_account(standing: RemoteStanding, run_root: Path) -> str:
    """What a standing in which the remote is not at the branch tip says, in one line.

    One line, because it is appended to events.log, whose format is one
    timestamped line per entry, and because the same text is printed and
    written into the completion report: the three must read identically.

    Where the remote could not be read, it says so, names the commits not
    known to be there, and gives the command, claiming nothing about what the
    remote holds. Where the remote's branch has moved on past this branch's
    tip, it says the remote holds every commit here and commits after them,
    which were left where they are, and that nothing needs sending. Where the
    remote's branch has diverged, it says so, says the remote's commits were
    left where they are, names this branch's commits the remote does not hold,
    and gives no command, since none that would make the remote hold this tip
    would keep them. Otherwise it names the commits the remote does not hold
    and the command that sends them, to be run from `run_root`.
    """
    remote, branch = standing.remote, standing.branch
    if standing.read_problem:
        return (
            f"{remote} could not be read back ({standing.read_problem}), so "
            f"what it holds of {branch} is not known; the commits on {branch} "
            f"it is not known to hold: {_commits_clause(standing)}. To send "
            f"them, run {push_command(remote, branch)} from {run_root}."
        )
    if standing.moved_past:
        return (
            f"{remote}'s {branch} has moved on past this branch's tip "
            f"{standing.local_tip[:12]} to {standing.remote_tip[:12]}: it holds "
            f"every commit on {branch} and commits after them that this branch "
            f"does not contain, which were left where they are. Nothing needs "
            f"sending."
        )
    if standing.diverged:
        return (
            f"{remote}'s {branch} has diverged: it holds commits this branch "
            f"does not contain, and they were left where they are. The commits "
            f"on {branch} it does not hold: {_commits_clause(standing)}. No "
            f"command is given that would replace the remote's commits: bring "
            f"them into this branch first, then send it without forcing."
        )
    where = (f"holds {branch} at {standing.remote_tip[:12]}"
             if standing.remote_tip else f"holds no branch {branch}")
    return (
        f"{remote} {where}, not at its tip {standing.local_tip[:12]}; the "
        f"commits on {branch} it does not hold: {_commits_clause(standing)}. "
        f"To send them, run {push_command(remote, branch)} from {run_root}."
    )


@dataclass(frozen=True)
class BranchPush:
    """What became of a completed run's push of its story branch.

    `remote` is empty where no remote resolves, and then nothing was spawned
    and nothing else here is filled in. Otherwise `pushed` is the push's own
    outcome and `standing` is the remote read back afterwards, and the push
    `landed` only where that read-back reports this branch at this clone's
    tip: an exit status of zero is not the whole answer, because a push can
    exit zero without moving the remote's branch.

    A push that did not land is one of two things, and what the run says of
    it differs between them. Usually something established that the remote
    does not hold the tip: git refused the push, it was killed at its bound,
    the platform would not start it, or the remote was read back and is
    somewhere else. But where git exited zero and the remote then could not be
    read back, nothing established either way, and the push is `unconfirmed`:
    it still counts as not landed, and nothing the run says of it may claim
    the branch did not reach the remote.
    """

    remote: str = ""
    branch: str = ""
    pushed: _RemoteOutcome | None = None
    standing: RemoteStanding | None = None

    @property
    def landed(self) -> bool:
        return self.standing is not None and self.standing.holds_tip

    @property
    def unconfirmed(self) -> bool:
        """git exited zero and the remote could not be read back to confirm it."""
        return (self.pushed is not None and self.pushed.succeeded
                and self.standing is not None and bool(self.standing.read_problem))

    @property
    def may_announce(self) -> bool:
        """Whether the tracker may be told the story is ready to merge.

        Where no remote resolves there is no stale branch to merge from, so it
        may; otherwise only where the push landed.
        """
        return not self.remote or self.landed


#: How the run says a push did not reach its remote, in every case but one:
#: git refused the push, it was killed at its bound, the platform would not
#: start it, or the remote was read back and is not at the branch's tip. Each
#: of those established that the remote does not hold the tip.
PUSH_NOT_REACHED = "{branch} did not reach {remote}"

#: How the run says it could not tell whether a push landed: git exited zero
#: and the remote then could not be read back. Nothing established what the
#: remote holds, so nothing said of this case claims the branch did not reach
#: it -- see `BranchPush.unconfirmed`.
PUSH_UNCONFIRMED = "the push of {branch} to {remote} could not be confirmed"


def push_opening(push: BranchPush) -> str:
    """What an account of a push that did not land opens with.

    `PUSH_UNCONFIRMED` where git exited zero and the remote could not be read
    back, and `PUSH_NOT_REACHED` in every other case.
    """
    opening = PUSH_UNCONFIRMED if push.unconfirmed else PUSH_NOT_REACHED
    return opening.format(branch=push.branch, remote=push.remote)


def push_story_branch(target_root: Path, branch: str) -> BranchPush:
    """Push `branch` to the remote that answers for it, and read it back.

    The remote is `git_remote.resolve(target_root, branch)`, the one rule every
    asker in the harness calls, so no second place in the source decides
    between remotes. Within a run it is the answer the completion report's
    branch section was resolved from only where no agent took a turn between
    that section and this push, so there the section names the remote this
    push reaches; where the post-story inspection ran between them, `_complete`
    forgets that answer after it — an agent may run `git branch`, which can
    write a branch's tracking setting — and this asks git again. The read-back
    asks the remote at the one push address `git_remote.push_address` gives.
    Where it answers nothing, nothing is spawned and the push reports no
    remote. Otherwise `refs/heads/<branch>` is pushed to the same
    name on the remote -- never forcing, so a remote branch holding commits this
    one lacks is refused rather than overwritten, and never with `-u`, so no
    upstream or other configuration is written into the repository -- through
    `_bounded_remote` under `PUSH_TIMEOUT_SECONDS`, with the repository's own
    pre-push hooks running inside that bound. Then the remote's tip is read
    back under `FETCH_TIMEOUT_SECONDS`, and the push counts as landed only
    where that tip is this clone's.

    A remote that refuses the push, never answers it or cannot be read back is
    an outcome this returns rather than raises. It can still raise: its reads
    of this clone run git with text output, and one of them, the listing of
    the commits the remote is not known to hold, runs before the push is
    spawned. What keeps a completed run from failing on its own push is the
    guard around this call in `_report_push`, which accounts for a push that
    could not be attempted as it accounts for one that did not land.
    """
    remote = git_remote.resolve(target_root, branch)
    if not remote:
        return BranchPush(branch=branch)
    local = _branch_tip(target_root, branch)
    # What this clone knew of the remote before the push, taken before the push
    # because a push git reports as landed moves the ref this clone keeps for
    # the remote -- see `read_remote_standing` for why that matters.
    before = _not_known_to_the_remote(target_root, local, remote) if local else ((), 0)
    pushed = _bounded_remote(
        [
            *NO_TERMINAL_PROMPT,
            "git",
            "-C",
            str(target_root),
            "push",
            remote,
            f"refs/heads/{branch}:refs/heads/{branch}",
        ],
        act="push",
        bound=PUSH_TIMEOUT_SECONDS,
    )
    standing = read_remote_standing(target_root, remote, branch, not_known=before)
    return BranchPush(remote=remote, branch=branch, pushed=pushed, standing=standing)


def push_account(push: BranchPush, run_root: Path) -> str:
    """The one account of a push that did not land, in one line.

    It opens with `push_opening`: that the branch did not reach the remote,
    except where git exited zero and the remote could not be read back, where
    it opens by saying the push could not be confirmed, since nothing then
    established what the remote holds. What prevented the push comes next:
    git's own words, the bound it was killed at, or the platform's refusal to
    start it -- or, where git exited zero, that it did, and, where the remote
    was read, that it nonetheless does not report the branch at its tip. The
    standing's own account follows, saying what the remote is not known to
    hold and the command that sends it, or that the remote could not be read
    back, or that it diverged. It is only composed for a push that did not
    land.
    """
    standing = push.standing
    pushed = push.pushed
    if pushed is not None and not pushed.succeeded:
        prevented = _remote_detail(pushed)
    elif push.unconfirmed:
        prevented = "git push exited 0"
    else:
        prevented = "git push exited 0, but the remote's branch is not at this branch's tip"
    rest = remote_standing_account(standing, run_root) if standing is not None else ""
    return (
        f"{push_opening(push)}: {prevented.rstrip('.')}. {rest}"
    ).strip()


def unattempted_push_account(
    target_root: Path, remote: str, branch: str, problem: BaseException
) -> str:
    """The one account of a push that could not be attempted, in one line.

    One line for the reason `push_account` gives: it is printed, appended to
    events.log and written into the completion report, and the three must read
    identically. It says `branch` was not pushed because the push could not be
    attempted, in the exception's own words with its whitespace collapsed, then
    names the commits on the branch `remote` is not known to hold -- read under
    a guard of their own, so a read that raises again names none this clone
    can name -- and gives the command that sends them, to be run from
    `target_root`. The push was never made, so nothing here claims anything
    about what the remote holds beyond what this clone knows of it.

    Where no remote resolves there is nothing to send, and it says the branch
    exists only in this clone instead of giving a command.
    """
    detail = " ".join(str(problem).split()) or type(problem).__name__
    opening = (
        f"{branch} was not pushed, because the push could not be attempted: "
        f"{detail.rstrip('.')}"
    )
    if not remote:
        return (
            f"{opening}. No remote resolves for {branch}, so it exists only in "
            f"this clone and there is nothing to send."
        )
    try:
        local = _branch_tip(target_root, branch)
        missing, beyond = (
            _not_known_to_the_remote(target_root, local, remote) if local
            else ((), 0)
        )
    except Exception:  # noqa: BLE001 - an account may not fail on its own reads
        local, missing, beyond = "", (), 0
    standing = RemoteStanding(
        remote=remote, branch=branch, local_tip=local, missing=missing,
        missing_beyond=beyond,
    )
    return (
        f"{opening}. The commits on {branch} {remote} is not known to hold: "
        f"{_commits_clause(standing)}. To send them, run "
        f"{push_command(remote, branch)} from {target_root}."
    )


def branch_section(remote: str, branch: str, account: str = "") -> str:
    """The completion report's account of what becomes of the branch.

    Written before the completion commit, so where a remote resolves it says
    what is about to happen and that this section is rewritten if it does not:
    left as written, it means the push landed. Where none resolves it says the
    branch exists only in this clone. `account` is the one account of a push
    that did not land, which replaces the section's body when there is one;
    every other section of the report is left byte for byte as it was.
    """
    if account:
        body = account
    elif remote:
        body = (
            f"The coordinator pushes {branch} to {remote} once its last commit "
            f"is made, and reads {remote}'s tip of {branch} back to confirm the "
            f"push landed. If it did not land, this section is rewritten to say "
            f"why; left as written, it means {remote} holds the branch's tip."
        )
    else:
        body = (
            f"{branch} exists only in this clone: no remote is configured for "
            f"it, so nothing pushes it."
        )
    return f"## Branch\n{body}\n\n"


def story_on_branch(target_root: Path, branch: str, relative: str) -> str | None:
    """The story artifact as `branch` carries it, or None when it carries none."""
    result = _git(target_root, "show", f"{branch}:{relative}")
    if result.returncode != 0:
        return None
    return result.stdout


def is_blocked(path: str, blocked: list[str]) -> bool:
    """Whether a repository path falls under a repository-wide blocked prefix.

    The one reading of what a blocked prefix matches, so the check that
    escalates on a blocked path and the completeness check that subtracts them
    before reporting an omission cannot disagree about which paths are the
    coordinator's own to write.
    """
    return any(path.startswith(prefix) for prefix in blocked)


def _blocked_violation(run_dir: Path, record_name: str, blocked: list[str]) -> str | None:
    changed = json.loads((run_dir / record_name).read_text(encoding="utf-8"))
    for group in ("modified", "created", "deleted"):
        for path in changed.get(group, []):
            if is_blocked(path, blocked):
                return path
    return None


@dataclass(frozen=True)
class OwnershipViolation:
    """A path a stage created that one of its own restrictions governs.

    The restriction travels with the path rather than only its prefix, so the
    escalation states the rule in the workflow's own terms and a confinement
    does not have to be reported under a creation label.
    """

    path: str
    restriction: StageRestriction

    @property
    def prefix(self) -> str:
        """The prefix the restriction is named for."""
        return self.restriction.prefix


def _ownership_violation(
    run_dir: Path,
    record_name: str,
    restrictions: list[StageRestriction],
    granted: list[str],
) -> OwnershipViolation | None:
    """Hold a stage to the outputs it declared it does not own.

    Only the created array is checked. The line falls between creating and
    modifying because the rule is about independence, not directories: an
    implementer must be able to update an existing test whose call site its
    own signature change broke, but validation it authors itself checks what
    it built rather than what was asked.

    The stage's restrictions arrive whole; a path the story's grants cover is
    exempted rather than a restriction being dropped, so a grant naming one
    path leaves every other path the same restriction governs governed.
    Whether a grant covers a path is grant_covers's decision and no other's,
    and whether a restriction governs a path is the restriction's — so this
    check reads neither a declaration key nor a sense, and a creation outside a
    confinement escalates here for the reason a creation beneath a
    may_not_create prefix does.
    """
    changed = json.loads((run_dir / record_name).read_text(encoding="utf-8"))
    for path in changed.get("created", []):
        if grant_covers(granted, path):
            continue
        for restriction in restrictions:
            if restriction.governs(path):
                return OwnershipViolation(path, restriction)
    return None


def _schema_violation(
    run_dir: Path, stage: dict, kinds_file: Path | None = None
) -> str | None:
    """Check the stage's declared artifacts against their schemas.

    The artifact-to-schema mapping lives in the workflow definition, so no
    artifact or schema name is named here. An artifact the stage did not
    write is skipped: whether it is required is the outputs list's job, and
    a conditional artifact like retry-guidance.json is legitimately absent.

    `kinds_file` is the target's list of brief kinds, so a verdict's
    classification is held to the repository's kinds; supplying none holds it
    to the harness's own, exactly as before the argument existed. A list that
    is supplied is loaded first, before any artifact is read, and one that
    cannot be loaded raises UnloadableVocabulary naming the file — whatever
    the stage's artifacts refer to, and whether or not it wrote any. The load
    is made here rather than by the caller so that output_check.check, which
    calls this function for a stage still in its turn, gives the coordinator's
    own answer for every stage: a stage whose artifacts carry no kind is told
    the list is broken as surely as one whose verdict classifies its findings.
    """
    if kinds_file is not None:
        schema_validator.load_vocabulary_file(kinds_file)
    for artifact, schema_name in sorted(stage.get("schemas", {}).items()):
        path = run_dir / artifact
        if not path.is_file():
            continue
        try:
            instance = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            return f"{artifact} is not parseable as JSON: {error}"
        errors = schema_validator.validate(
            instance, schema_validator.load_schema(schema_name, kinds_file=kinds_file)
        )
        if errors:
            return (
                f"{artifact} does not match the {schema_name} schema: "
                + "; ".join(errors)
            )
    return None


def archivable_artifacts(stages: list[dict]) -> list[str]:
    """Collect every artifact name the loaded workflow declares under a stage.

    The union of four sources: each stage's outputs, its changed_files record,
    the keys of its schemas map, and the result artifact of every check
    declaration that stage carries. The first three are the places the
    coordinator already reads *stage* artifact names from; the fourth is where
    it reads the names of the records the *checks* write, which are declared
    nowhere else and so were never archived — a retry overwrote each in place
    and what the harness decided about a superseded attempt was unrecoverable.

    A check declaration is recognised by its shape rather than by its key: a
    value of the stage dict that is a mapping carrying a string `result`. That
    is what keeps this name-agnostic — no check name, no declaration key spelled
    as an artifact name and no stage name is written here, so a check declared
    later archives its result with no change to this function. Sorted, so the
    archive is deterministic.

    interrupted_attempt_artifacts is built on this, so a resume's archive
    carries the check results for the same reason a retry's does, with no
    second collection to keep in step.
    """
    names: set[str] = set()
    for stage in stages:
        names.update(stage.get("outputs", []))
        record = stage.get("changed_files")
        if record:
            names.add(record)
        names.update(stage.get("schemas", {}))
        for value in stage.values():
            if isinstance(value, dict) and isinstance(value.get("result"), str):
                names.add(value["result"])
    return sorted(names)


def attempt_dir(run_dir: Path, attempt: int) -> Path:
    """Where one attempt's superseded artifacts are kept.

    The one place the archive directory is named. Both readers derive it from
    here: the archive that writes it, and the resume that refuses when it
    already exists rather than writing over the evidence in it.
    """
    return run_dir / "attempts" / f"attempt-{attempt}"


def entry_dir(run_dir: Path, entry: int) -> Path:
    """Where one entry of the run keeps its counter-keyed artifacts.

    A run is re-entered rather than restarted, and re-entry K opens
    resumes/resume-K/ holding everything the entry it ends had written under a
    name keyed by a counter the re-entry resets. The one place that directory
    is named, in attempt_dir's shape and for attempt_dir's reason: the move
    that writes it and the refusal that guards it both derive it from here, so
    the two cannot disagree about where an entry's evidence went.

    The directory is numbered by the re-entry that opens it, and an entry of
    the run by the resume_count it ran under, starting at 0, so re-entry K
    holds the records of entry K - 1, the entry it ends. A reader resolving an
    entry's records from its number adds one.
    """
    return run_dir / "resumes" / f"resume-{entry}"


def archive_attempt(run_dir: Path, artifacts: list[str], attempt: int) -> list[str]:
    """Copy the superseded attempt's artifacts into attempts/attempt-N/.

    Evidence is not silently overwritten. The live copies stay at the
    run-directory root under their canonical names, where every reader
    expects them; the archive keeps those same names one directory down.
    An artifact the attempt did not write is skipped, the way an absent
    conditional artifact is skipped by _schema_violation. Returns the names
    actually archived.

    A copied record that points at a companion file of its own brings that file
    with it. The pointer is followed off the record's own `output_path` field
    rather than off any filename, which is what keeps this name-agnostic: no
    artifact name and no naming convention is written here, so a record of a
    shape declared later is followed for free. The companion is copied into the
    archive under its basename and the pointer is rewritten *in the archived
    copy alone* — the live record and the live output file keep their contents
    and their canonical names — so reading an archived record leads to the
    output of the attempt that record belongs to rather than to whatever the
    next attempt wrote over it. A record that is not JSON, that is not an
    object, that carries no `output_path`, or whose `output_path` names nothing
    that exists inside the run directory, is copied exactly as before.
    """
    destination = attempt_dir(run_dir, attempt)
    _make_directory(destination)
    archived = []
    for artifact in artifacts:
        source = run_dir / artifact
        if not source.is_file():
            continue
        archived_copy = destination / artifact
        _copy_into_run(source, archived_copy)
        archived.append(artifact)
        companion = _archive_companion_output(run_dir, archived_copy, destination)
        if companion is not None:
            archived.append(companion)
    return archived


def _archive_companion_output(
    run_dir: Path, archived_copy: Path, destination: Path
) -> str | None:
    """Bring an archived record's own output file with it, and repoint the copy.

    Returns the name the companion was archived under, or None when the record
    points at nothing archivable. The pointed-at file must live inside the run
    directory: a record naming something outside it is naming a file this
    archive has no claim on, and is left pointing where it points.
    """
    try:
        record = json.loads(archived_copy.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return None
    if not isinstance(record, dict):
        return None
    pointer = record.get("output_path")
    if not isinstance(pointer, str) or not pointer:
        return None
    output = Path(pointer)
    if not output.is_absolute():
        output = run_dir / output
    try:
        inside = output.resolve().is_relative_to(run_dir.resolve())
    except OSError:
        return None
    if not inside or not output.is_file():
        return None
    companion = destination / output.name
    _copy_into_run(output, companion)
    record["output_path"] = str(companion)
    _write_text(archived_copy, json.dumps(record, indent=2) + "\n")
    return output.name


def interrupted_attempt_artifacts(
    stages: list[dict], attempt: int, *, run_dir: Path | None = None
) -> list[str]:
    """What a resumed run would write over if the interrupted attempt stayed.

    The stage artifacts archive_attempt already derives from the workflow, plus
    that attempt's rendered prompts. The prompts are the addition a resume
    needs: a resumed run carries retry_count forward — it must, since resetting
    it would overwrite the escalated attempt's verification iteration — so it
    re-renders under the same attempt number and would write over the prompt
    the interrupted stage was actually given. No stage name and no artifact
    name is written here; both come off the loaded workflow.

    A resume also zeroes self_route_count, so a resumed stage's first mechanical
    failure is try 1 of that same attempt again and lands on exactly the names
    the interrupted attempt's own self-routes wrote. Those names cannot be
    derived from the workflow alone — the count that produced them is live state
    the resume has already discarded — so when the run directory is given they
    are read off it by self_route_artifacts. The retained suite-run pairs that
    attempt wrote are keyed by the same discarded count and are read off the
    directory beside them, by retained_suite_artifacts. The run directory is
    optional so a caller asking only what the workflow declares gets exactly
    what it got before.
    """
    names = archivable_artifacts(stages) + [
        prompt_file(stage["name"], attempt) for stage in stages
    ]
    if run_dir is not None:
        names += self_route_artifacts(run_dir, stages, attempt)
        names += retained_suite_artifacts(run_dir, stages, attempt)
    return names


def retained_suite_artifacts(
    run_dir: Path, stages: list[dict], attempt: int | str
) -> list[str]:
    """The retained suite-run pairs one attempt left behind.

    Read off the run directory for the reason self_route_artifacts is: the try
    number keying them is the self-route count, which is live state a resume has
    already zeroed, so nothing records how high it reached. The globs come from
    retained_suite_result_file and suite_output_file — the same functions that
    write the names, with the try wildcarded — so what is found cannot drift
    from what was written, and the artifact comes off the workflow's own
    suite-run declaration rather than from a literal. A workflow declaring no
    suite run has no such names, and this reports none.
    """
    declared = suite_run_declaration(stages).get("result")
    if not declared:
        return []
    names: list[str] = []
    for stage in stages:
        result = retained_suite_result_file(declared, stage["name"], attempt, "*")
        for pattern in (result, suite_output_file(result)):
            names.extend(sorted(path.name for path in run_dir.glob(pattern)))
    return names


def inspection_artifacts(
    run_dir: Path, stages: list[dict], attempt: int | str
) -> list[str]:
    """The pre-stage inspection records one attempt left behind.

    Keyed by the attempt, because an attempt is inspected once and a retry —
    which means the code changed — inspects again. A resume zeroes the retry
    count, so the next entry's attempt 1 would land on the ending entry's
    attempt 1 and, worse, would *find* it and skip inspecting: the once-per-
    attempt rule is decided by the file being there, so leaving it behind would
    hand a resumed run the previous entry's reading of a tree it no longer has.

    The glob comes from `story_inspection.findings_artifact_file` — the same
    function that writes the name — so what is found cannot drift from what was
    written, and the artifact comes off the workflow's own inspection
    declaration rather than from a literal. A workflow declaring none has no
    such names and this reports none.
    """
    declared = inspection_declaration(stages).get("result")
    if not declared:
        return []
    names: list[str] = []
    # The accounting artifact travels with the findings record it accounts
    # for, and for the same reason: its presence is what says an attempt was
    # accounted, so one left behind would have the next entry's first verdict
    # of attempt 1 taken for a later verdict, amending the previous entry's
    # record and counting as acted on a finding that record said nothing of
    # and the verdict left unnamed. The held artifact travels with
    # both, because the filing at completion files the highest attempt that
    # holds one, and one left behind would have a resumed run file the
    # previous entry's reading of a tree it no longer has.
    for pattern in (
        story_inspection.findings_artifact_file(declared, attempt),
        story_inspection.accounting_artifact_file(declared, attempt),
        story_inspection.held_artifact_file(declared, attempt),
    ):
        names.extend(path.name for path in run_dir.glob(pattern))
    return sorted(names)


def entry_artifacts(run_dir: Path, stages: list[dict]) -> list[str]:
    """The run-root names a reset of the counters would re-land on.

    Everything at the run root whose name is keyed by retry_count or by
    verification_iterations: the attempt-numbered prompts, the try-suffixed
    prompts and self-route records those attempts wrote, the retained suite-run
    pairs those attempts wrote, the pre-stage inspection records those attempts
    wrote, the verification iteration files, and the
    attempts/ directory. Zeroing the counters puts the next attempt back on
    attempt 1 and iteration 1, so these are exactly the names an entry has to
    take with it.

    The prompt and self-route names come through prompt_file and
    self_route_result_file with the attempt and the try number wildcarded, the
    way self_route_artifacts already discovers what a discarded count wrote, so
    discovery cannot drift from writing; the stage names come off the loaded
    workflow, and the retained pairs through retained_suite_artifacts, which
    reads the artifact off the workflow's own suite-run declaration. The
    attempts directory is derived from attempt_dir for the same reason. Names
    are run-relative, so a move keeps each one's position beneath the run
    directory rather than flattening it.

    The record is not here and must not be: the run's retry record, its cost
    record, its two renderings of the event stream, its state file and its
    escalation summary account for the whole run, are never keyed by a
    counter, and stay at the root. Nor is any stage artifact a resumed stage
    reads as input — those keep canonical names a reset does not touch.
    """
    names: list[str] = []
    for stage in stages:
        for pattern in (
            prompt_file(stage["name"], "*"),
            prompt_file(stage["name"], "*", "*"),
            self_route_result_file(stage["name"], "*", "*"),
        ):
            names.extend(path.name for path in run_dir.glob(pattern))
    names.extend(retained_suite_artifacts(run_dir, stages, "*"))
    names.extend(inspection_artifacts(run_dir, stages, "*"))
    names.extend(
        str(path.relative_to(run_dir))
        for path in run_dir.glob("verification/iteration-*.json")
    )
    attempts = attempt_dir(run_dir, 1).parent
    if attempts.is_dir():
        names.append(attempts.name)
    return sorted(set(names))


def move_entry_artifacts(
    run_dir: Path, names: list[str], destination: Path
) -> list[str]:
    """Move one entry's counter-keyed artifacts under the entry directory.

    Each name keeps its position relative to the run directory, so
    verification/iteration-1.json lands at verification/iteration-1.json inside
    the destination rather than beside it. Nothing here parses, validates or
    repairs what it moves: a truncated file a dying stage left is moved exactly
    as it is, which is the same claim archive_attempt declines to make about
    what it copies. Returns the names actually moved.
    """
    moved = []
    for name in names:
        source = run_dir / name
        if not source.exists():
            continue
        target = destination / name
        _make_directory(target.parent)
        _move_path(source, target)
        moved.append(name)
    return moved


def repoint_outstanding_failure(
    outstanding: dict, moved: list[str], opened: Path, run_dir: Path
) -> dict:
    """The outstanding-failure record, following the move a resume just made.

    The record names the failure's retained result and output — result_path
    run-relative, output_path absolute, as the suite-run check writes them —
    and every line composed from it afterwards names those paths: the
    carry-forward note, the note a clean-clone pass clears it with, and the
    end-of-run refusal. A resume moves the retained pair under the entry
    directory it opens, so a record left as it was would point at paths that
    no longer hold the files. This returns the record with both paths
    repointed to where the pair now stands, in the forms they already take,
    so what those lines read moves with the evidence and none of them has to
    change what it says.

    Pure over its inputs. The record is returned exactly as it was when it is
    empty or its result_path is not among the names the resume moved — a pair
    already under an earlier entry directory, or never retained, did not move
    in this resume, so a second resume does not repoint it twice. output_path
    is repointed only where it is non-empty and its run-relative form is among
    the moved names, and is left as it was otherwise. Nothing here matches the
    resumes/ spelling: the destination is `opened`, the entry directory the
    caller derived from entry_dir, which stays the one place that directory
    is named.

    This is a deliberate exception to the rule that a record is never
    rewritten and the log resolves a moved path, which is how the run's retry
    record is treated. That record is append-only evidence; this field is a
    live pointer the coordinator routes on and reads back into prose, and what
    it points at is the retained pair itself, which the resume already moves.
    The retry record and the resume's own archive note are untouched.
    """
    if not outstanding:
        return outstanding
    result_path = outstanding.get("result_path") or ""
    if result_path not in moved:
        return outstanding
    below = opened.relative_to(run_dir)
    repointed = dict(outstanding)
    repointed["result_path"] = str(below / result_path)
    output_path = outstanding.get("output_path") or ""
    if output_path:
        try:
            output_name = str(Path(output_path).relative_to(run_dir))
        except ValueError:
            output_name = ""
        if output_name in moved:
            repointed["output_path"] = str(opened / output_name)
    return repointed


def accumulated_attempts(run_dir: Path, state: RunState) -> int:
    """How many attempts this run has taken, across every entry of it.

    retry_count is entry-scoped — a resume restores the allowance by zeroing it
    — so the run's total cannot be read off the live counter and is composed
    from the record instead. One attempt opens each entry, and
    retry-history.json holds one entry per retry actually taken, on both sides
    of every resume. Records are never reset, which is what makes the addition
    sound.
    """
    return state.resume_count + 1 + len(load_retry_records(run_dir))


def conditional_artifacts(stage: dict) -> list[str]:
    """The artifacts a stage may write but is not required to.

    Read off the loaded workflow the way every other artifact name the
    coordinator handles is: a stage's schemas map names everything it may
    write, its outputs name what it must write, and its changed_files record
    is required too, so what remains is exactly the conditional set —
    the verifier's retry guidance, written only on a failing verdict. Naming
    it here instead would put an artifact name in orchestration code and give
    the harness a second place to change when the workflow changes.
    """
    required = set(stage.get("outputs", []))
    record = stage.get("changed_files")
    if record:
        required.add(record)
    return sorted(set(stage.get("schemas", {})) - required)


def required_artifacts(stage: dict) -> list[str]:
    """The artifacts a stage must write, read off the loaded workflow.

    The mirror of conditional_artifacts and read from the same places: a
    stage's outputs plus its changed_files record. No artifact name is
    written here, so a workflow declaring an output the shipped one does not
    is covered with no change to orchestration code. Sorted, for determinism.
    """
    names = set(stage.get("outputs", []))
    record = stage.get("changed_files")
    if record:
        names.add(record)
    return sorted(names)


def artifact_signatures(run_dir: Path, artifacts: list[str]) -> dict[str, tuple]:
    """What the named artifacts looked like at this moment, for comparison.

    A conditional artifact is not cleared between attempts: the retry guidance
    an attempt writes stays at the run-directory root, where the next
    implementer's context reads it. That makes "the file is present" a useless
    test of whether *this* attempt wrote it. Taking a signature before the
    stage runs and comparing after is the test that holds, and it names no
    artifact — the caller passes whichever the loaded workflow declares.

    An artifact that does not exist has no entry, so its later presence is
    itself a change.
    """
    signatures = {}
    for artifact in artifacts:
        path = run_dir / artifact
        if path.is_file():
            stat = path.stat()
            signatures[artifact] = (stat.st_mtime_ns, stat.st_size)
    return signatures


def artifacts_written_since(
    run_dir: Path, artifacts: list[str], before: dict[str, tuple]
) -> list[str]:
    """Which of the named artifacts were written after `before` was taken."""
    now = artifact_signatures(run_dir, artifacts)
    return [name for name, signature in now.items() if before.get(name) != signature]


def stale_artifacts(
    run_dir: Path, artifacts: list[str], before: dict[str, tuple]
) -> list[str]:
    """Which of the named artifacts are present but a previous attempt's.

    The reader that turns the pre-stage snapshot into a verdict about
    required outputs. An artifact present now and unchanged since `before`
    was taken was not written by the attempt that just ran. This adds no
    second comparison: it is the same snapshot and the same freshness test
    artifacts_written_since applies to conditional artifacts, read the other
    way round. Absent artifacts are not stale — they are missing, which is a
    distinct condition with its own reason.

    Detection only. Where a stale artifact routes is the caller's decision,
    so changing that destination is a routing change rather than a rewrite.
    """
    present = artifact_signatures(run_dir, artifacts)
    return sorted(
        name for name, signature in present.items() if before.get(name) == signature
    )


# --------------------------------------------------------------------------
# The pre-stage output baseline
#
# The snapshot above is taken in memory and the coordinator decides its own
# missing, stale and schema checks from it. A stage inside its own turn cannot
# reach it, so it finds out it left a required output unwritten only after the
# turn has ended and the coordinator re-enters it — a whole agent invocation
# spent writing one JSON file.
#
# So the same snapshot is written to the run directory, where a stage may read
# it. The written copy is a *report*, not a second source of truth: every
# check the coordinator makes still reads the in-memory dict it already holds,
# so a stage that rewrites this file changes what it is told about itself and
# nothing about what the coordinator decides.

OUTPUT_BASELINE = "output-baseline.json"


def output_baseline_file(run_dir: Path) -> Path:
    """Where the pre-stage snapshot is written for a stage to read."""
    return run_dir / OUTPUT_BASELINE


@dataclass(frozen=True)
class OutputBaseline:
    """What a stage's outputs looked like when its turn began."""

    stage: str
    signatures: dict[str, tuple]


def write_output_baseline(
    run_dir: Path, stage_name: str, signatures: dict[str, tuple]
) -> None:
    """Persist the snapshot the coordinator has just taken, for the stage to read."""
    _write_text(
        output_baseline_file(run_dir),
        json.dumps(
            {
                "stage": stage_name,
                "signatures": {
                    name: list(signature)
                    for name, signature in sorted(signatures.items())
                },
            },
            indent=2,
        )
        + "\n"
    )


def read_output_baseline(run_dir: Path) -> OutputBaseline | None:
    """The persisted snapshot, or None where there is none to read.

    The signatures come back in the tuple form artifact_signatures produces,
    because that is the form stale_artifacts compares against. JSON renders a
    tuple as a list, and a reader that returned lists would find every
    artifact changed, report no stale artifact at all, and tell a stage it was
    complete in precisely the case this exists to catch.

    An absent or unreadable file is None rather than an exception: the two
    readers of this — a command a stage may run on itself and a hook that runs
    at the end of its turn — each answer for that themselves, one by saying so
    and one by deciding nothing.
    """
    try:
        held = json.loads(
            output_baseline_file(run_dir).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    if not isinstance(held, dict):
        return None
    signatures = held.get("signatures")
    if not isinstance(signatures, dict):
        return None
    return OutputBaseline(
        stage=str(held.get("stage") or ""),
        signatures={
            name: tuple(signature) for name, signature in signatures.items()
        },
    )


def stage_allowed_tools(
    *, allowed_tools: list[str] | None, harness_root: Path
) -> list[str]:
    """The target's grants, plus the grant for the stage's own output check.

    The check is invited in every stage's prompt, so it has to be runnable
    without a target repository editing its .harness/config.yaml or the
    template every new target is created from. It is appended rather than
    substituted: the configured grants arrive whole and unchanged, and this
    adds one.

    The module is imported here rather than at module scope because it imports
    this one.
    """
    import output_check

    return [*(allowed_tools or []), output_check.grant(harness_root)]


def _retry_record_file(run_dir: Path) -> Path:
    return run_dir / "retry-history.json"


def load_retry_records(run_dir: Path) -> list[dict]:
    """The retries recorded so far, empty before the first one is taken."""
    path = _retry_record_file(run_dir)
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def append_retry_record(
    run_dir: Path,
    attempt: int,
    retry_stage: str,
    verdict: dict,
    guidance_artifacts: list[str],
) -> dict:
    """Record one retry that was taken, and return the entry appended.

    The verifier's guidance looks forward — it tells the next attempt what to
    fix. This looks backward: what the attempt that just ended tried, why it
    failed, where execution went, and where that attempt's own artifacts were
    archived. Neither absorbs the other, and neither replaces
    attempts/attempt-N/, which holds the evidence itself; an entry references
    that directory rather than copying its contents.

    Everything an entry needs is in hand at the retry decision point. The
    blocking issues are carried as the verifier recorded them, field for
    field, rather than summarized. The guidance comes from `guidance_artifacts`,
    which the caller has already narrowed to what *this* attempt wrote — a
    conditional artifact is never cleared from the run root, so an attempt that
    wrote none would otherwise inherit an earlier attempt's. It is omitted when
    the attempt produced none — a clean-clone failure reroutes after a passing
    verdict, which writes no guidance at all — following the
    optional-by-absence convention the history schema already uses.

    The file is created here, at the first retry, and never in advance: a run
    that never retries has no such file, so the absence is itself evidence.
    History is evidence, never state — nothing read back here routes anything.
    """
    entry: dict = {
        "attempt": attempt,
        "blocking_issues": verdict.get("blocking_issues", []),
        "retry_stage": retry_stage,
        "archive_directory": f"attempts/attempt-{attempt}",
    }
    for artifact in guidance_artifacts:
        path = run_dir / artifact
        if path.is_file():
            entry["guidance"] = json.loads(path.read_text(encoding="utf-8"))
            break

    records = load_retry_records(run_dir)
    records.append(entry)
    _write_text(
        _retry_record_file(run_dir),
        json.dumps(records, indent=2) + "\n"
    )
    return entry


def _cost_record_file(run_dir: Path) -> Path:
    return run_dir / "cost.json"


def load_cost_record(run_dir: Path) -> dict:
    """What the run has recorded spending so far.

    An empty record before the first invocation reports a cost, so a reader
    need not distinguish "no file yet" from "nothing spent yet" — the total is
    zero either way, which is the true answer to what has been recorded.
    """
    path = _cost_record_file(run_dir)
    if not path.is_file():
        return {"total_usd": 0.0, "invocations": []}
    return json.loads(path.read_text(encoding="utf-8"))


def append_cost_record(
    run_dir: Path, stage: str, entry: int, attempt: int, cost: float
) -> dict:
    """Record one invocation's cost and rewrite the total. Returns the record.

    The record accounts for the whole run and is never reset: a re-entry
    leaves it at the run root and it continues from where it stood rather than
    restarting at zero, which is the half of the split the live allowance on
    state.json is the other side of.

    The total is the plain sum of the invocations beside it, computed in their
    recorded order and rounded not at all, so a reader summing the list gets
    the number the record reports rather than one differing in its last bits.
    Nothing here rewrites, repairs or prunes what is already recorded.
    """
    record = load_cost_record(run_dir)
    record["invocations"].append(
        {"stage": stage, "entry": entry, "attempt": attempt, "cost_usd": cost}
    )
    record["total_usd"] = sum(
        invocation["cost_usd"] for invocation in record["invocations"]
    )
    _write_text(
        _cost_record_file(run_dir),
        json.dumps(record, indent=2) + "\n"
    )
    return record


def recorded_cost(run_dir: Path) -> float:
    """What this run has cost across every entry of it, from the record.

    The live allowance is entry-scoped and a resume zeroes it, so the run's
    total cannot be read off state.json and is read off cost.json instead —
    the same division `accumulated_attempts` makes between the counter that
    routes and the record that accounts.
    """
    return load_cost_record(run_dir)["total_usd"]


def format_usd(amount: float) -> str:
    """One spelling of a dollar figure, for every message that states one."""
    return f"${amount:.2f}"


# --------------------------------------------------------------------------
# Guidance that may not sanction the outcome it fails
#
# The verifier writes retry-guidance.json to direct a retry, and until now
# nothing stood between two checks: the guidance's shape, and the verdict's
# route. Between them, guidance could instruct a stage to deliver a partial
# result and the same verifier could then fail the run for delivering it.
#
# The check is behavioural and reads no prose. Guidance declares its own
# success condition when it is written, in each current_focus entry's
# satisfied_when; the next verdict answers the guidance entry by entry in
# guidance_outcomes, echoing each entry verbatim and marking the ones it did
# not meet, and each of its blocking issues may name the entry it falls under.
# The coordinator compares sets of strings and inspects what no string says. A
# failed verdict whose echoed set does not match the guidance in force
# escalates naming the mismatch, and one reporting an entry unmet routes as an
# ordinary failure. A failed verdict that accounts for every entry, reports
# none unmet and places at least one blocking issue under an entry in force is
# a contradiction — the guidance authorized the outcome it is failing — and
# the verifier runs again in place on the budget its own stage declares,
# spending no retry. One whose blocking issues fall under no entry is not: the
# retry did what it was asked and the problems are new, so the verdict routes
# as any failed verdict does, and the run's events say so.
# --------------------------------------------------------------------------

#: The self-route failure for guidance that sanctioned the outcome it fails:
#: a failed verdict met every entry and placed a blocking issue under one. It
#: is a self-route cause for the reason the mechanical ones are: it is a fact
#: computed from what the stage produced, not a judgement about the work.
DEFECTIVE_RETRY_GUIDANCE = "defective-retry-guidance"


def guidance_entries(guidance: dict | None) -> list[str]:
    """Every string of a guidance that the next verdict must account for.

    One flat list of the strings themselves: each current_focus entry's focus
    and every preserve_behavior string. The preserved behaviour is in it so a
    retry that regressed something it was told to leave alone fails normally
    rather than reading as defective guidance, and satisfied_when is not,
    because the verdict answers the entry rather than restating its condition.

    The guidance handed here is the one the record of the retry just taken was
    built from, already narrowed to what the attempt that just ended actually
    wrote, so a stale guidance left at the run root can never be read as in
    force. Nothing is read back off disk here.
    """
    if not guidance:
        return []
    entries = [
        item["focus"]
        for item in guidance.get("current_focus", [])
        if isinstance(item, dict) and isinstance(item.get("focus"), str)
    ]
    entries += [
        text for text in guidance.get("preserve_behavior", []) if isinstance(text, str)
    ]
    return entries


@dataclass(frozen=True)
class GuidanceComparison:
    """What one verdict said about the guidance in force.

    `missing` and `extra` are the two directions of set difference — a
    misquoted entry appears as one of each — and `matched` is the whole of
    whether the verdict's guidance_outcomes accounted for the guidance.
    `unmet` names the entries the verdict reported it did not meet.

    `named` is the entries of the guidance in force that some blocking issue
    names as the entry it falls under, and `unnamed` the names a blocking
    issue gave that equal no entry in force, which count as naming none. When
    the set matched, nothing is unmet and something is named, the guidance
    sanctioned the outcome it failed; when nothing is named, the problems the
    verdict fails on are not the guidance's.
    """

    missing: tuple[str, ...]
    extra: tuple[str, ...]
    unmet: tuple[str, ...]
    named: tuple[str, ...] = ()
    unnamed: tuple[str, ...] = ()

    @property
    def matched(self) -> bool:
        return not self.missing and not self.extra


def compare_guidance_outcomes(
    in_force: list[str], verdict: dict
) -> GuidanceComparison:
    """Compare what a verdict echoed and named against the guidance in force.

    Set equality over strings and nothing else: no branch here reads what a
    guidance entry, an unmet reason or a blocking issue says, so varying the
    wording of any of them while holding the sets equal cannot change what
    this returns. An absent guidance_outcomes echoes nothing and so reports
    every entry missing, which is what stops silence being read as everything
    met or as nothing met.

    The entry a blocking issue falls under is read off the field
    GUIDANCE_ENTRY_FIELD declares and decided by exact equality with an entry
    in force. A name equal to none is returned in `unnamed` and counts as
    naming no entry; an absent field names none, and a value that is not a
    string is the verdict schema's to refuse and is read as naming none here.
    """
    echoed = [
        outcome["guidance"]
        for outcome in verdict.get("guidance_outcomes", [])
        if isinstance(outcome, dict) and isinstance(outcome.get("guidance"), str)
    ]
    unmet = [
        outcome["guidance"]
        for outcome in verdict.get("guidance_outcomes", [])
        if isinstance(outcome, dict)
        and isinstance(outcome.get("guidance"), str)
        and "unmet" in outcome
    ]
    names = [
        issue[GUIDANCE_ENTRY_FIELD]
        for issue in verdict.get("blocking_issues") or []
        if isinstance(issue, dict)
        and isinstance(issue.get(GUIDANCE_ENTRY_FIELD), str)
    ]
    entries = set(in_force)
    return GuidanceComparison(
        missing=tuple(sorted(entries - set(echoed))),
        extra=tuple(sorted(set(echoed) - entries)),
        unmet=tuple(sorted(set(unmet))),
        named=tuple(sorted(set(names) & entries)),
        unnamed=tuple(sorted(set(names) - entries)),
    )


def guidance_met_unnamed_note(comparison: GuidanceComparison) -> str:
    """Say that a failed verdict met every entry and placed nothing under one.

    Written into the run's events at the verification it is about, so the
    route taken — an ordinary failure rather than the defective-guidance
    re-run — is reconstructable from events.log alone. A name a blocking
    issue gave that equals no entry in force is quoted, so a misquoted entry
    is visible rather than silently counted as none.
    """
    note = (
        "every entry of the retry guidance in force was reported met and no "
        "blocking issue falls under one, so the verdict's problems are new "
        "rather than the guidance's and it routes as an ordinary failure"
    )
    if comparison.unnamed:
        quoted = "; ".join(repr(name) for name in comparison.unnamed)
        note += f"; names equal to no entry in force, counted as none: {quoted}"
    return note


def guidance_mismatch_reason(
    comparison: GuidanceComparison, verdict: dict
) -> str:
    """Say what did not match, so the escalation is actionable as it stands.

    Named rather than counted, and the absent case is said outright: a verdict
    carrying no guidance_outcomes at all and one carrying the wrong entries
    both escalate here, and a developer should be able to tell them apart from
    the recorded reason alone.
    """
    parts = []
    if "guidance_outcomes" not in verdict:
        parts.append("it carried no guidance_outcomes at all")
    if comparison.missing:
        parts.append(
            f"it does not account for: {', '.join(comparison.missing)}"
        )
    if comparison.extra:
        parts.append(
            f"it accounts for entries the guidance in force does not carry: "
            f"{', '.join(comparison.extra)}"
        )
    return (
        f"the verifier's guidance_outcomes does not match the retry guidance "
        f"in force; {'; '.join(parts)}"
    )


# --------------------------------------------------------------------------
# The clean-clone check
#
# The verifier runs the suite in the working tree, which is the one
# environment where the story's own commit does not exist yet: _complete
# commits the tree after every check the workflow performs. Everything below
# runs the same suite once more where the code actually ships — a fresh clone
# of the repository with the story committed into it — after the verifier
# passes. Since story-045 the verifier is the workflow's last stage, so the
# tree it clones already holds the documenter's edits.
# --------------------------------------------------------------------------

#: How much of the run's combined output the record keeps. Enough to identify
#: what failed; not the whole log, which the run directory is not a home for.
CLEAN_CLONE_OUTPUT_TAIL = 8000


@dataclass(frozen=True)
class CleanCloneResult:
    """What the clean-clone check did, as it is recorded in the run directory.

    Optional fields are expressed by absence in the written record rather than
    by null, matching the execution-history convention: a check that refused to
    run has no exit code and no output to report, only a reason.

    `scope` is not one of those. It carries the selections the coordinator
    substituted into the configured command, and it is required and always
    written — an empty scope is the claim that nothing narrowed the configured
    command, which is a different claim from an absent one and must not
    serialize alike. It carries no default for the same reason: a construction
    site added later cannot omit it and have an unnarrowed run recorded by
    accident.

    `tree`, `fingerprint` and `runner_version` are what the clean-clone check
    tested: git's tree hash of the commit the suite ran against in the clone,
    that tree with the harness's record directories left out (see
    `suite_pass.fingerprint`), and the first line the runner printed when asked
    its version there. Only `clean_clone_check` fills them in, and only where
    the suite ran, so the revert check's record — which embeds this one — and
    the declared suite run's record keep the shape they have. Each is absent
    where it could not be read.

    `duration_seconds` is the one field the written record does not carry. It
    is how long the run took, measured by the check around the work its
    announcement precedes, and it travels on the result to the completion
    entry the caller appends — where the cross-run duration log reads it —
    rather than into the artifact, which records what the run decided and not
    how long it took to decide it. None where the run was not made or not
    timed.
    """

    ran: bool
    command: str
    runner: str
    scope: tuple[str, ...]
    clone_path: str | None = None
    exit_code: int | None = None
    output_tail: str | None = None
    output_path: str | None = None
    reason: str | None = None
    duration_seconds: float | None = None
    tree: str | None = None
    fingerprint: str | None = None
    runner_version: str | None = None

    def as_record(self) -> dict:
        record: dict = {
            "ran": self.ran,
            "command": self.command,
            "runner": self.runner,
            "scope": list(self.scope),
        }
        optional = {
            "clone_path": self.clone_path,
            "exit_code": self.exit_code,
            "output_tail": self.output_tail,
            "output_path": self.output_path,
            "reason": self.reason,
            "tree": self.tree,
            "fingerprint": self.fingerprint,
            "runner_version": self.runner_version,
        }
        record.update({key: value for key, value in optional.items() if value is not None})
        return record


def suite_run_shadows(
    passing_scope: Iterable[str], failing_scope: Iterable[str]
) -> bool:
    """Whether a passing suite run supersedes an earlier failing one.

    The rule: a later pass supersedes an earlier failure only when the pass
    ran at least as much as the failure did, which is recorded scope by set
    containment — the passing run's scope must be a subset of the failing
    run's. A rerun narrowed by nothing shadows whatever failed; a rerun at the
    same scope shadows, so an ordinary fix-and-rerun is unaffected; a rerun
    carrying a selection the failure did not carry filtered *more* than the
    failure did and establishes nothing about what it stopped running, so it
    shadows nothing.

    The limit, which is why this is a comparison and not an understanding: a
    scope entry is compared as an opaque string. The harness does not parse,
    normalise or interpret the target's selector syntax here or anywhere, so
    two spellings of one selection are two strings, and a run made broader by
    *rewriting* a selection rather than by dropping one is not recognised as
    broader. Such a rerun is treated as narrowing and refused; the way out is
    to rerun at a scope this comparison can see is no larger, not to teach
    this function a syntax.
    """
    return set(passing_scope) <= set(failing_scope)


def suite_output_file(artifact: str) -> str:
    """Where a suite run's full combined output is written, from its result name.

    The one place a full-output filename is shaped, so no call site spells one:
    each of the coordinator's suite runs already knows the artifact it writes,
    and the output beside it is named from that. The tail stays in the record
    whatever this holds, so each artifact remains readable on its own; what the
    file adds is what a tail loses, which is everything that happened early in
    a long run.
    """
    stem = artifact[: -len(".json")] if artifact.endswith(".json") else artifact
    return f"{stem}-output.txt"


@dataclass(frozen=True)
class Restoration:
    """Which of the restored-or-removed halves each path fell to.

    Returned by the one function that makes the decision rather than recomputed
    beside it, so what a revert *reports* it did and what it *did* cannot
    disagree.
    """

    restored: tuple[str, ...]
    removed: tuple[str, ...]


def copy_with_current_access_time(
    source: str | Path, destination: str | Path
) -> Path:
    """Copy a file keeping its content, permission bits and modification time,
    and give the copy the moment of copying as its access time.

    Why not `shutil.copy2`, which keeps the access time as well: the clean-clone
    and revert checks build their clones in the temporary folder, and macOS
    empties that folder once a day, deleting every file whose creation time
    and last access time are both more than three days old. A copy keeping its
    source's modification time has its creation time moved back to match on
    APFS, and a copy keeping its source's access time as well looks abandoned
    from the moment it is written whenever its source is more than three days
    old -- a file in a checkout planned days ago, a resumed run, a stage
    baseline captured on an earlier entry. The cleaner can then delete it from
    a clone before the suite reads it. A current access time is what keeps the
    copy; the modification time is kept because it is what an output's
    freshness signature and any age read from the copy are taken from, so
    those are what they would have been.

    Two of the coordinator's copies go through this: the untracked files
    `_build_clone` carries into a clone, and every file `restore_from_baseline`
    puts back, whether into a clone or into the working tree. The copies into
    a run's own directory keep `shutil.copy2`, because nothing cleans the
    repository a run directory lives in. Where the suite copies a file into a
    temporary directory and the copy's modification time matters, it reaches
    for this one -- as `shutil.copytree`'s `copy_function`, or in place of
    `shutil.copy2` -- rather than a second copy written beside it.

    A `destination` that is a directory receives the copy under the source's
    name, which is where `shutil.copy2` would put it, and the path written is
    returned. A copy that cannot be made, or whose times cannot be set, raises
    `OSError` naming both paths, rather than leaving behind a file that looks
    unused or carries times its source did not have.
    """
    # `utime` is imported by name rather than reached through `os`, so this
    # module still names no environment reader at all -- the same reason
    # `_kill_group` imports what it needs by name. Setting a file's times
    # reads no environment.
    from os import utime

    source, destination = Path(source), Path(destination)
    if destination.is_dir():
        destination = destination / source.name
    try:
        shutil.copyfile(source, destination)
        shutil.copymode(source, destination)
        modified = source.stat().st_mtime_ns
        utime(destination, ns=(time.time_ns(), modified))
    except OSError as error:
        raise OSError(
            f"Could not copy {source} to {destination} with a current access "
            f"time: {error}"
        ) from error
    return destination


def restore_from_baseline(
    baseline: Path, tree: Path, paths: list[str] | tuple[str, ...]
) -> Restoration:
    """Put the named paths of a tree back to what the stage baseline holds.

    The rule, written once: a path the baseline holds is restored to that
    content, and a governed path the baseline does not hold is removed, because
    a path absent from the baseline did not exist when the stage started.
    Nothing here reverts to HEAD — a file an earlier stage of the same run
    created has no HEAD version and its pre-stage state is knowable all the
    same.

    Two callers: the clone the revert check takes its proof on, and the working
    tree that proof licenses reverting. They must decide restore-or-remove
    identically, because reproducing the content the proof was taken on is the
    whole of why reverting the working tree is safe — two copies of this rule
    could leave a tree the proof does not cover.

    A restored file keeps the content, permission bits and modification time
    the baseline holds and takes the moment of restoring as its access time,
    through copy_with_current_access_time, for both callers. A baseline keeps
    the times of its first capture, which on a re-entered stage, a resumed run
    or a plan run days after it was made can be days old, and a clone built in
    the temporary folder holding a file with both an old creation time and an
    old access time can lose it to macOS's daily cleaner before the suite
    reads it. The working tree takes the same copy so that it ends
    holding what the clone the proof was taken on held.

    The baseline is asserted to exist by the caller: this reports nothing and
    decides nothing about a baseline that is not there.
    """
    restored, removed = [], []
    for rel in paths:
        source, destination = baseline / rel, tree / rel
        if source.is_file():
            _make_directory(destination.parent)
            _copy_file(source, destination)
            restored.append(rel)
        else:
            if destination.is_file():
                destination.unlink()
            removed.append(rel)
    return Restoration(tuple(restored), tuple(removed))


def _write_suite_output(destination: Path | None, output: str) -> str | None:
    """Write a suite run's whole combined output, and say where it went.

    Returns None when the caller named no destination, which is the optional-
    by-absence convention the surrounding records use: a run whose output was
    not kept records no path rather than a null one.
    """
    if destination is None:
        return None
    _make_directory(destination.parent)
    _write_text(destination, output)
    return str(destination)


def _resolve_interpreter(target_root: Path, interpreter: str) -> Path | None:
    """The interpreter as something runnable, or None when it does not exist.

    A path is read relative to the target repository, the way the configured
    test command already reads it; a bare name is looked up on PATH.
    """
    candidate = Path(interpreter)
    if not candidate.is_absolute():
        candidate = target_root / candidate
    if candidate.is_file():
        return candidate
    found = shutil.which(interpreter)
    return Path(found) if found else None


def _build_clone(
    target_root: Path,
    clone: Path,
    *,
    revert: list[str] | tuple[str, ...] = (),
    baseline: Path | None = None,
) -> None:
    """Clone the target locally and commit its working tree into the clone.

    A clone, not a tree copy: the point of the check is that the story is
    present as a *commit*, which is the state a test resolving a baseline out
    of git history actually sees. The source is a filesystem path, so no
    network access is possible by construction.

    The clone is built over git's normal transport (`--no-local`): git
    negotiates a pack over a pipe rather than walking the source's
    `.git/objects` as a directory tree. It replaces `--no-hardlinks`, which
    carried exactly one property — the clone's object files are its own copies
    rather than hardlinks into the source, so nothing the source later does to
    its objects can reach the clone. The normal transport gives that property
    inherently: a packed object stream never references the source's object
    files at all, so there is nothing left to unlink from.

    What `--no-hardlinks` did *not* give is why it is gone. A directory copy
    enumerates the source's object store and then copies what it enumerated,
    and any file that disappears in between is a hard failure. Three CI runs
    failed exactly that way; one of the files git could not copy was
    `.git/objects/pack/multi-pack-index.lock`, which exists only while
    something is writing a multi-pack index in the source. The transport was
    chosen over disabling that writer because it makes the failure impossible
    rather than unlikely: the copy path is fragile against *any* concurrent
    writer, not only the one that was observed, and the normal transport never
    reads the source's object files whatever is writing them. It costs
    wall-clock on every clean-clone and revert check; the measurement is
    recorded in `.harness/docs/ARCHITECTURE.md`.

    Files .gitignore excludes reach the clone by neither route — the clone
    carries committed files and the two applications below carry tracked edits
    and untracked-but-not-ignored files — so the clone holds the same set of
    files _complete's `git add -A` would commit. The target repository is only
    read: every write happens inside the clone.

    The untracked files are copied through copy_with_current_access_time, so
    each keeps its content, permission bits and modification time and takes
    the moment of copying as its access time. The clone is built in the
    temporary folder, which macOS empties daily of files whose creation time
    and access time are both more than three days old, and a
    copy keeping the access time of a file in a checkout that old would look
    abandoned the moment it was written. Every other file reaches the clone by
    git, which writes it now.

    `revert` names repository-relative paths to restore from `baseline`
    *inside the clone*, after the working tree has been applied and before the
    commit, so the clone holds every change the working tree carries except
    those. It defaults to reverting nothing, which is the clean-clone check's
    behavior and is unchanged by its existence.

    The baseline is a directory of file copies taken before the stage ran, not
    a revision: a path the baseline holds is restored to the content it held
    then, and a governed path the baseline does not hold is *removed* from the
    clone, because a path absent from the baseline did not exist when the
    stage started. Nothing here reverts to HEAD — a file an earlier stage of
    the same run created has no HEAD version, and its pre-stage state is
    knowable all the same.
    """
    result = subprocess.run(
        ["git", "clone", "--quiet", "--no-local", str(target_root), str(clone)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Could not clone {target_root}: {result.stderr.strip()}")

    diff = _git(target_root, "diff", "--binary", "HEAD").stdout
    if diff.strip():
        applied = subprocess.run(
            ["git", "-C", str(clone), "apply", "--whitespace=nowarn", "-"],
            input=diff,
            capture_output=True,
            text=True,
        )
        if applied.returncode != 0:
            raise RuntimeError(
                f"Could not apply the working tree to {clone}: {applied.stderr.strip()}"
            )

    untracked = _git(
        target_root, "ls-files", "--others", "--exclude-standard", "-z"
    ).stdout.split("\0")
    for rel in filter(None, untracked):
        source = target_root / rel
        if not source.is_file():
            continue
        destination = clone / rel
        _make_directory(destination.parent)
        _copy_file(source, destination)

    if revert:
        if baseline is None or not baseline.is_dir():
            raise RuntimeError(
                f"Could not revert {', '.join(revert)} in {clone}: no captured "
                f"baseline to restore them from ({baseline})"
            )
        restore_from_baseline(baseline, clone, revert)

    _git(clone, "add", "-A")
    commit = _git(
        clone,
        "-c",
        "user.email=harness@l5.local",
        "-c",
        "user.name=l5 harness",
        "commit",
        "--quiet",
        "--allow-empty",
        "-m",
        "the story's working tree, committed for the clean-clone check",
    )
    if commit.returncode != 0:
        raise RuntimeError(
            f"Could not commit the working tree in {clone}: {commit.stderr.strip()}"
        )


def _link_interpreter_roots(target_root: Path, clone: Path, interpreters: list[str]) -> None:
    """Link the directories the configured interpreters live in into the clone.

    A virtualenv is gitignored and therefore absent from the clone, so the
    configured path would not resolve there. The directory names come from the
    configured paths rather than being written here, so a repository that names
    its environments differently needs no change.

    The links are made after the commit and excluded inside the clone, so the
    environment the suite needs is present without the clone's working tree
    reporting anything the target's does not. A `.gitignore` entry for a
    directory does not cover a symlink standing in its place.

    Since story-119 the derivation and the linking are `worktrees`', not this
    function's: a worktree has the same absence for the same reason, and one
    fact with one home is what stops a clone and a worktree disagreeing about
    what an interpreter's root is. This keeps its signature, its callers and its
    effect on the clone; what it lost is a second copy of the reasoning.
    """
    worktrees.link_build_state(
        target_root, clone, worktrees.interpreter_roots(interpreters)
    )


def run_clean_clone(
    target_root: Path,
    command_to_run: str,
    verification_runner: str | None,
    destination: Path,
    revert: list[str] | tuple[str, ...] = (),
    baseline: Path | None = None,
    output_path: Path | None = None,
    *,
    scope: tuple[str, ...] = (),
) -> CleanCloneResult:
    """Run a command in a fresh clone with the story committed.

    The command is the caller's, and every caller takes it from the target
    repository's own configuration: the configured `test_command` for the
    checks that run the whole suite, and the configured `test_selection_command`
    with a nominated test substituted into it for the revert check's
    short-circuit. Nothing about either is written here — which is what lets
    the selector run through the same builder the suite does, so the applied
    and reverted runs differ only in what is reverted.

    Only its *first word* is substituted, and only when the
    configuration names a `verification_runner`, so the check can exercise an
    environment other than the one the developer works in and find an
    incompatibility before CI rather than by it. The caller owns `destination`
    and removes it whatever the result.

    That substitution is a first-word swap and nothing more: every remaining
    argument is the configured command's own. A target whose environment
    difference cannot be expressed by replacing the first word expresses it in
    `test_command` instead.

    This is the single build-a-clone-and-run-the-suite path. `revert` and the
    `baseline` it is restored from are passed through to the clone builder and
    default to reverting nothing, so the clean-clone check runs exactly as it
    did; the revert check is this same operation with the governed paths
    restored to the state the stage found them in rather than applied.

    `output_path` is where the run's whole combined output is written. The
    caller names it, because the caller is the one that knows which result
    artifact this run is recorded under and the name is derived from that. It
    defaults to writing nothing, so a caller that names none records none.

    `scope` is what the caller narrowed the configured command by, recorded on
    the result and interpreted nowhere: the harness neither parses nor
    understands the target's selector syntax. It is passed through rather than
    derived from `command_to_run`, because only the caller knows what it
    substituted. An empty scope says the configured command ran unnarrowed,
    which is what every whole-suite caller here means.
    """
    argv = shlex.split(command_to_run)
    runner = verification_runner or argv[0]
    command = shlex.join([runner, *argv[1:]])

    resolved = _resolve_interpreter(target_root, runner)
    if verification_runner and resolved is None:
        return CleanCloneResult(
            ran=False,
            command=command,
            runner=runner,
            scope=scope,
            reason=(
                f"verification_runner names {verification_runner}, which is not "
                f"an executable that exists under {target_root}"
            ),
        )

    clone = destination / "clone"
    _build_clone(target_root, clone, revert=revert, baseline=baseline)
    _link_interpreter_roots(target_root, clone, [argv[0], runner])

    result = subprocess.run(
        [runner, *argv[1:]],
        cwd=clone,
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    return CleanCloneResult(
        ran=True,
        command=command,
        runner=runner,
        scope=scope,
        clone_path=str(clone),
        exit_code=result.returncode,
        output_tail=output[-CLEAN_CLONE_OUTPUT_TAIL:],
        output_path=_write_suite_output(output_path, output),
    )


#: What an inspection's wait is worth, in either position — before the judging
#: stage or after a completed story. An agent invocation, so a stage's rather
#: than a suite run's.
INSPECTION_COST = "this takes about as long as a stage"

#: What the pre-flight outbox sweep's wait is worth. One invocation of the
#: configured sync command per entry the drain attempts to file, each under
#: its own timeout, so what the wait is worth is stated in the terms the bound
#: is stated in. Said only where a transport was built: with none the drain
#: runs no sync command, files nothing and is not announced, so this never
#: promises a command that will not run.
OUTBOX_SWEEP_COST = (
    "this runs the configured sync command once per entry, under its timeout"
)


def _announcement(message: str, cost: str, *, estimate: float | None = None) -> str:
    """One line saying a long step has started and what the wait is worth.

    This is the single home of the announcement convention as it holds for a
    run. Every long step inside a run says so *before* it starts, and says
    what the wait is worth beside it, so a reader watching a console does not
    read a wait as a fault — which is the one reading a silence always admits.
    The lines composed here are the suite runs the coordinator makes — the
    suite run a stage declares, the revert check's whole-suite run and the
    nomination selector it may make instead, and the clean-clone check — the
    suite census, the inspection in both of its positions, and the outbox
    sweep's opening line. Each passes a cost
    clause, so each says what its wait is worth; a step added later carries
    the convention by calling this rather than by imitating a neighbour's
    f-string.

    What the wait is worth is said in one of two ways. With an `estimate` — the
    seconds the operation has taken before, read off the cross-run duration log
    at run start — the line is the message followed by the parenthesised
    figure, because a figure says how long where the cost clause could only
    say that the step is long. Inside the parentheses the figure is followed
    by `estimate_nesting`'s words: while a stage's clock is running they name
    that stage, say this time is part of it and repeat the estimate its start
    line gave, and while none is running they say this time comes on top of
    the stages — "(Estimated run time: 4 minutes; part of the tester stage's
    time, which its start line estimated at 30 minutes)". Without an estimate
    the line is the message, the separator and the cost clause, exactly what
    it rendered before estimates existed, so a fresh target announces nothing
    invented. The estimate is a report and never a bound.

    A stage's start line is the one announcement not composed here. It has no
    cost clause, because a stage's wait is the stage and saying so would say
    nothing, and no nesting words, because a stage's own time is what the
    others are part of or on top of; `_stage_started_line` renders it with
    the same estimate clause and records that the stage's clock is running.

    An empty cost clause raises whether or not an estimate is given, on the
    fail-loudly standard: a line that says a step started and not what the wait
    is worth is the line this convention exists against, and rendering it
    silently would make the omission indistinguishable from a step whose wait
    genuinely costs nothing. An estimate does not excuse the clause, because
    the estimate is present only where the history happens to hold enough.
    """
    if not cost.strip():
        raise ValueError(
            "an announcement with no cost clause says a step started and not "
            f"what the wait is worth: {message!r}"
        )
    if estimate is not None:
        return _with_estimate(message, estimate, estimate_nesting())
    return f"{message}; {cost}"


def _timing(operation: str, duration_seconds: float | None) -> dict:
    """The two fields a timed operation's completion entry carries.

    A completion entry built through this helper carries both fields or
    neither: a duration with no operation could not be keyed, and an
    operation with no duration is an occurrence that was not timed — a revert
    check decided by its nomination selector — which must leave no duration
    record. That is a rule for the entries built here, not for every entry:
    an escalated entry appended in `run_story` carries the stage's elapsed
    time without an operation, because it completes no timed operation and
    keys no observation.
    Splatted into `append_event` beside the entry's other fields. A stage's
    completion is not built here: `run_story` appends it directly, with
    `operation` set to the stage's own name and `duration_seconds` set to its
    elapsed time from its start line — after any pre-stage inspection, so the
    inspection is not in a stage's estimate. Nothing is subtracted from that
    time and nothing is carried beside it: no run waits for another run's
    suite, so a stage's recorded duration is the whole of its time.
    """
    if duration_seconds is None:
        return {}
    return {"duration_seconds": duration_seconds, "operation": operation}


def _measured(started: float) -> float:
    """Seconds elapsed since `started` on the monotonic clock, rounded as the
    stage duration is.
    """
    return round(time.monotonic() - started, 3)


def _suite_rerun_started(
    run_dir: Path,
    stage_name: str,
    artifact: str,
    phrase: str,
    *,
    cost: str = "this takes as long as a suite run",
    operation: str | None = None,
) -> None:
    """Announce a check that is about to re-run the configured test command.

    `operation` names the timed operation the check is, when it is one, and is
    what the estimate is read under: a check with enough history announces the
    figure in place of its cost clause, and one without announces the clause
    exactly as before. The nomination selector names none, because it states a
    bound rather than a guess and is not timed. The figure says whether the
    check's time is part of a stage, through `_announcement`: the suite run a
    stage declares, the revert check and the census run while their stage's
    clock is running and are part of it, and the clean-clone check runs after
    the verdict that completed the verifier and comes on top of the stages.

    Every stage says it has started before it works. A check that re-runs the
    whole suite said nothing at all, so the console sat silent for the length
    of a suite run with the previous line still on screen, which reads as a
    hang. This is the general rule rather than one missing event: a check that
    re-runs the configured test command says so before doing so.

    It is an event rather than a bare print because `append_event` is the
    coordinator's one write path — a second output path, however correct, is
    drift waiting to happen — and because an event is what makes the wait
    visible in `l5-status` and in the run's structured history rather than only
    on the console of whoever started the run.

    No stage name and no artifact name is written here. Both come from the
    declaration the caller already read, and `phrase` says what is being re-run
    and why, so every announcement comes from this one function rather than
    being spelled per check. `cost` is what the wait is worth defaulted to a
    suite run, because a check that re-runs the whole suite is what this was
    written for; a check whose wait is a different size says so rather than
    claiming a suite run's.

    The line is rendered through `_announcement`, which is where the convention
    lives; the kind stays a literal in this function's own body, because a
    shared writer taking the kind as a parameter would forward a variable into
    `append_event` — which the standing scan over this module's source refuses
    outright — and would collapse the one-kind-one-emitter rule beside it. The
    composer is therefore the shared part and the event write is not.
    """
    append_event(
        run_dir,
        _announcement(
            f"re-running the suite {phrase}", cost,
            estimate=duration_estimate(operation),
        ),
        kind="suite-rerun-started",
        stage=stage_name,
        artifacts=[artifact],
    )


#: The brief key and label the story each run directory belongs to records,
#: read from the run's one reading of its artifact and keyed by the resolved
#: run directory. It holds the recorded fields and never a name: a line that
#: names the story composes the name from them, through `story_named`, at the
#: moment it is printed. Keyed by run directory rather than story id, so a
#: line about a run this process never started — a run directory nothing
#: established — finds nothing and names the story by its number alone,
#: rather than by the key another run of the same id recorded.
_recorded_briefs: dict[str, tuple[str, str]] = {}


def set_recorded_brief(run_dir: Path, story: dict | None) -> None:
    """Hold the brief key and label `story` records, for `run_dir`'s lines.

    Established once per run, from the run's one reading of its artifact, so
    the lines a run prints from functions that are handed only its run
    directory and its story id still name the story brief-first.
    """
    _recorded_briefs[str(Path(run_dir).resolve())] = (
        brief_key.key_of(story), brief_key.label_of(story)
    )


def story_named(run_dir: Path, story_id: str) -> str:
    """The story `run_dir` belongs to, named as every line names it.

    Composed by `brief_key.story_name` from the fields `set_recorded_brief`
    holds for that run directory; the number alone where none are held.
    Raises on nothing.
    """
    try:
        key, label = _recorded_briefs.get(str(Path(run_dir).resolve()), ("", ""))
    except (OSError, RuntimeError, TypeError):
        key, label = "", ""
    return brief_key.story_name(story_id, key, label)


def inspection_started(run_dir: Path, story_id: str, scope_files: int,
                       *, retrying: bool = False) -> None:
    """Announce an inspection invocation, before the invocation is made.

    An inspection takes about as long as a stage, and it runs in one of two
    positions, neither of them inside a stage. Where a stage declares one, it
    runs before that stage's start line, after the previous stage completed, so
    without a line of its own the last line on screen would sit unchanged for
    as long as the inspection and the stage together. Where no stage declares
    one, it runs after the run has said "story completed" — the one moment a
    developer has been given permission to stop watching — and a silence there
    reads as a run that hung after finishing. Either way it is an agent
    invocation that must say it has started and what the wait is worth, and in
    both positions its estimate says its time comes on top of the stages,
    because no stage's clock is running while it does.

    Public because `orchestration/story_inspection.py` calls it. It names the
    story and the size of the scope, so a reader knows what is being inspected
    and roughly how much of it, and renders through the shared composer with
    the kind spelled as a literal here, on the terms `_suite_rerun_started`
    states.

    `retrying` says this is the second invocation for one inspection, made
    because the first produced no findings artifact. It is a wording of this
    announcement rather than an announcement of its own, and deliberately: one
    kind is spelled in one function here, so a sibling announcer for the retry
    would be a second definition of one event, free to drift from this one in
    message and in what it says the wait is worth — one call in one body, with
    the message saying which occasion it is. The estimate and the
    cost clause are the same either way, because a retry is another whole
    invocation rather than a remainder of the first: what the wait is worth is
    what it was worth a moment ago.
    """
    named = story_named(run_dir, story_id)
    began = (
        f"the inspection of what {named} changed produced no findings "
        f"file; inspecting it again, over {scope_files} file(s)"
    ) if retrying else (
        f"inspecting what {named} changed, over {scope_files} file(s)"
    )
    append_event(
        run_dir,
        _announcement(
            began,
            INSPECTION_COST,
            estimate=duration_estimate(INSPECTION_OPERATION),
        ),
        kind="inspection-started",
    )


def outbox_sweep_started(run_dir: Path, attempts: int) -> None:
    """Announce the pre-flight outbox sweep, before the queue is drained.

    The sweep sits at the top of a run, above the first stage line, and runs
    the configured sync command once per entry it attempts to file under a
    per-entry timeout — so a run over a full queue opened with the same
    silence the inspection opened with, in the place a developer is most
    likely to be watching for the run to start.

    `attempts` is the number of entries the drain will attempt to file, as
    `orchestration/outbox_sweep.py` counts it once the transport and the limit
    are resolved: pending entries in the queue and the claims it will reclaim
    from a killed sweep, at most the limit. Entries it will not attempt —
    failed, landed or unreadable ones — are not in it, so the line promises no
    filing the sweep will not make. The caller announces only where a
    transport was built, so `OUTBOX_SWEEP_COST` never names a command that
    will not run.

    Public because `orchestration/outbox_sweep.py` calls it. Nothing about the
    count it carries is read by either call site: it says how much there is to
    drain and decides nothing.
    """
    append_event(
        run_dir,
        _announcement(
            f"draining the outbox: {attempts} entry(s) to file",
            OUTBOX_SWEEP_COST,
        ),
        kind="outbox-sweep-started",
    )


def suite_failure_carried_forward_note(outstanding: dict) -> str:
    """What the events log says where a red suite advances instead of routing back.

    A red suite says the tree is broken and says nothing about which stage
    broke it, so the coordinator records the failure and advances; the verifier
    is where the failure is judged, from the routing table it already reads.
    Without this line the run would appear to advance on a passing suite, which
    is the one thing a reader of events.log must not conclude here — so the
    message names the declaring stage, the exit code, and the retained record
    and output the failure left behind, all off the outstanding-failure record
    rather than off a second reading of the run. The paths it names are
    current: a resume that moves the retained pair repoints the record to
    follow it (repoint_outstanding_failure), so this line, composed on a
    resumed run, still names paths that hold the files.

    This composes the line and does not append it. Both routes that carry a
    failure forward append it with the generic `note` kind, and the kind is
    spelled in `run_story` alone, where every other note in this run's stream
    is spelled: one kind, one emitting function. `note` rather than a kind of
    its own because a kind has to be declared in the history schema, which a
    run's history is validated against and which this story does not own; and
    the reader that a shared kind could collide with asserts the *absence* of
    notes on a run whose suite never failed, while this line is written only
    where one did.
    """
    return (
        f"the suite the coordinator ran after {outstanding.get('stage')} exited "
        f"{outstanding.get('exit_code')}; carrying the failure forward to the "
        f"next stage rather than re-entering {outstanding.get('stage')}, for "
        f"the verifier to judge. Its record is "
        f"{outstanding.get('result_path')} and its output is "
        f"{outstanding.get('output_path')}"
    )


def suite_failure_shadowed_by_clean_clone_note(outstanding: dict) -> str:
    """What the events log says where a clean-clone pass clears an outstanding failure.

    The clean-clone check runs the configured command in a fresh clone with the
    story committed, and where it exits zero at a scope no narrower than the
    outstanding failure's it shadows that failure on the same terms a green
    declared run does. Whichever path clears the field, the clear is a routing
    decision — it is what lets the run complete — so it is recorded on both
    paths and is reconstructable from events.log as well as from state.json:
    the line names the failure that was cleared, off the outstanding-failure
    record rather than off a second reading of the run, in the shape the
    carry-forward line takes. `suite_failure_shadowed_by_declared_rerun_note`
    is this composer's sibling for the other path, a declared rerun that
    passes at a scope no narrower than the failure's; the two differ only in
    which run they say did the clearing. The route this line was written for
    is a run resumed at the verifier, and the resume moves the retained pair
    under its entry directory before the verifier runs; the record's paths
    follow that move (repoint_outstanding_failure), so the pair this line
    names is where a reader finds it.

    This composes the line and does not append it; `run_story` appends it with
    the generic `note` kind, where every other note in a run's stream is
    spelled, and for the reason the carry-forward line is a note rather than a
    kind of its own.
    """
    return (
        f"the clean-clone check passed at a scope no narrower than the suite "
        f"failure outstanding since {outstanding.get('stage')} exited "
        f"{outstanding.get('exit_code')}; that failure is cleared. Its record "
        f"was {outstanding.get('result_path')} and its output was "
        f"{outstanding.get('output_path')}"
    )


def suite_failure_shadowed_by_declared_rerun_note(outstanding: dict) -> str:
    """What the events log says where a declared rerun clears an outstanding failure.

    The suite the coordinator runs after the declaring stage's turn, where it
    exits zero at a scope no narrower than the outstanding failure's, shadows
    that failure and clears the field. The reason the clear is written down is
    the one `suite_failure_shadowed_by_clean_clone_note` gives, and it is not
    specific to either path: the clear is a routing decision, it lets the run
    complete, and so it is reconstructable from events.log as well as from
    state.json. Without this line the only trace of a declared clear was the
    absence of a carry-forward line after the rerun's announcement, and a
    reader had to infer the clear from that absence and from state.json no
    longer carrying the field. The line names the failure that was cleared —
    its stage, its exit code, and the retained record and output it left
    behind — off the outstanding-failure record rather than off a second
    reading of the run, in the shape its sibling and the carry-forward line
    take; the paths it names are current for the reason theirs are.

    This composes the line and does not append it; `run_story` appends it with
    the generic `note` kind and the declaring stage's name, where every other
    note in a run's stream is spelled, and for the reason the carry-forward
    line is a note rather than a kind of its own.
    """
    return (
        f"a declared suite rerun passed at a scope no narrower than the suite "
        f"failure outstanding since {outstanding.get('stage')} exited "
        f"{outstanding.get('exit_code')}; that failure is cleared. Its record "
        f"was {outstanding.get('result_path')} and its output was "
        f"{outstanding.get('output_path')}"
    )


def clean_clone_check(
    run_dir: Path,
    target_root: Path,
    config: dict,
    artifact: str,
    *,
    stage_name: str,
) -> CleanCloneResult:
    """Run the check in a scratch directory and record what it did.

    The clone is built under a temporary directory outside the target
    repository and removed once the run of the suite completes, whatever its
    result. The record stays: a reader can tell the check ran rather than
    inferring it from a pass.

    The announcement is made here rather than at the call site, so it cannot
    happen without the check running: removing the `clean_clone` declaration
    silences the announcement and the result together. `stage_name` is required
    and keyword-only for the reason `capture_stage_baseline`'s `accounted_for`
    is — a defaulted argument would let a later call site silence the
    announcement by omission.

    The whole suite starts when the check reaches it, whether or not another
    run of the same repository is running its own: suites share the machine's
    cores.
    """
    _suite_rerun_started(
        run_dir,
        stage_name,
        artifact,
        "in a fresh clone with the story committed, to check that it still "
        "passes where the code ships",
        operation=CLEAN_CLONE_OPERATION,
    )
    # Timed from here — after the announcement, around the work the
    # announcement precedes — so the figure is the check's own.
    started = time.monotonic()
    scratch = Path(tempfile.mkdtemp(prefix="l5-clean-clone-"))
    try:
        result = run_clean_clone(
            target_root,
            config["test_command"],
            config.get("verification_runner"),
            scratch,
            output_path=run_dir / suite_output_file(artifact),
            # The configured test command as configured: the coordinator
            # narrows it by nothing here.
            scope=(),
        )
        # What was tested, read while the clone still exists: this check's
        # record alone carries it, so a completed run can publish the pass
        # for exactly these files and no other check's record changes.
        if result.ran and result.clone_path:
            result = _with_what_was_tested(
                result, Path(result.clone_path), target_root, config
            )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if result.ran:
        result = replace(result, duration_seconds=_measured(started))
    _write_text(
        run_dir / artifact,
        json.dumps(result.as_record(), indent=2) + "\n"
    )
    return result


def _with_what_was_tested(
    result: CleanCloneResult, clone: Path, target_root: Path, config: dict
) -> CleanCloneResult:
    """The result carrying the tree it tested, its fingerprint and the runner's version.

    The tree is the clone's commit, which is the story's working tree committed
    for the check; the fingerprint is that tree with the record directories the
    configuration names left out, resolved against the target root; the
    version is what the runner the suite ran under printed when asked, in the
    clone, under a short bound. None of the three can stop the check: each is
    left absent where it could not be read.
    """
    tree = suite_pass.tree_of(clone, "HEAD")
    return replace(
        result,
        tree=tree,
        fingerprint=(
            suite_pass.fingerprint(clone, tree, target_root=target_root,
                                   config=config)
            if tree else None
        ),
        runner_version=suite_pass.runner_version(clone, result.runner),
    )


def _clean_clone_passed(
    run_dir: Path, stage_name: str, artifact: str,
    duration_seconds: float | None = None,
) -> None:
    """The pass event. `duration_seconds` is the check's own, carried with the
    operation name so the cross-run duration log records the observation.
    """
    append_event(
        run_dir,
        "clean-clone suite passed with the story committed",
        kind="clean-clone-passed",
        stage=stage_name,
        artifacts=[artifact],
        **_timing(CLEAN_CLONE_OPERATION, duration_seconds),
    )


def _clean_clone_failed(
    run_dir: Path,
    stage: dict,
    artifact: str,
    destination: str,
    retry_count: int,
    max_retries: int,
    duration_seconds: float | None,
) -> None:
    """The reroute event, at module level rather than inline.

    Not only for reading length. tests/test_execution_history.py proves its
    own non-vacuity by deleting the first `retry_decision="retry",` line at the
    verification-failed branch's indentation; an inline clean-clone branch
    nests deeper, its own line contains that same indented text, and it sits
    earlier in the file, so the mutation would silently land here instead of
    where it was aimed.

    `duration_seconds` is the check's own — how long the suite took in the
    clone — not the stage's, so the entry is an observation of the clean-clone
    operation the cross-run duration log can record.
    """
    append_event(
        run_dir,
        f"clean-clone suite failed; retry {retry_count} of {max_retries} "
        f"rerouted to {destination}",
        kind="clean-clone-failed",
        stage=stage["name"],
        artifacts=[artifact],
        **_timing(CLEAN_CLONE_OPERATION, duration_seconds),
        retry_decision="retry",
        retry_stage=destination,
        retry_reason=(
            "the suite failed in a clean clone with the story committed and "
            "the retry ceiling was not reached"
        ),
    )


def _clean_clone_failures(output: str) -> str:
    """The failing tests named in the run's output, collapsed to one line.

    events.log's line format is frozen at one line, so the evidence is
    summarized rather than pasted. `FAILED` is the marker the output carries,
    not the command that produced it; when nothing in the output is
    recognizable the last non-empty line stands in, so the reason is never
    empty.
    """
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    failures = [line for line in lines if line.startswith("FAILED")]
    if not failures:
        return lines[-1] if lines else "the run produced no output"
    if len(failures) > 5:
        return "; ".join(failures[:5]) + f"; and {len(failures) - 5} more"
    return "; ".join(failures)


# --------------------------------------------------------------------------
# The suite run a stage declares
#
# A stage that authors validation used to run the target's whole suite inside
# its own turn. On a target whose suite outlasts the agent tool's per-call
# ceiling that cannot work: the command is forced into the background, the
# stage polls, and the turn ends on a result that only arrives if the turn
# continues. It is arithmetic rather than misbehaviour — the command cannot
# complete inside one call.
#
# The other whole-suite runs in a cycle are coordinator subprocesses, and
# neither has ever failed that way, because a subprocess cannot end its turn.
# So this is a third one: the stage authors and records, and the coordinator
# runs the configured test command after the turn ends and reads its exit
# status. Zero advances; non-zero brings the stage back in place.
#
# It is declared on a stage rather than written into the orchestration, the
# way revert_check, clean_clone, claim_support and correction_pass are, so a
# target whose stage should keep running its own suite declares nothing and is
# left exactly as it is.
#
# The exit status is the whole of what the coordinator reads. Nothing here
# parses the output for a count of tests, a framework's summary line or a list
# of failing names: that would be a contract on the target's test framework,
# which is the assumption the harness spent two stories removing.


def suite_run_declaration(stages: list[dict]) -> dict:
    """The workflow's suite-run declaration, wherever a stage carries it.

    Read off the loaded definition rather than looked up by stage name, in the
    shape `correction_pass_declaration` established, so a workflow that moves
    the declaration is followed and one that declares it nowhere disables the
    mechanism entirely. The first declaration wins; a definition carrying two
    would be declaring one mechanism twice.
    """
    for stage in stages:
        declaration = stage.get("suite_run")
        if declaration:
            return declaration
    return {}


def inspection_declaration(stages: list[dict]) -> dict:
    """The workflow's pre-stage inspection declaration: the first stage's that
    carries one.

    Read off the loaded definition in the shape `suite_run_declaration` and
    `correction_pass_declaration` established, so a workflow that declares
    none behaves exactly as it did before the key existed and is inspected
    once, after the story completes.

    Every reader outside the stage loop takes its answer from here:

    - the resume clean-up, `inspection_artifacts`, which `entry_artifacts`
      calls to carry an ending entry's inspection records into its entry
      directory, and which `set_aside_interrupted_inspection` calls to set an
      interrupted attempt's records aside on a paused resume;
    - `_complete`'s choice between the post-story inspection and the
      completion filing, which invokes the post-story inspection **only**
      where this returns nothing — so the two cannot both fire and no run
      inspects the same diff twice — and the completion report's cost line,
      which reads the same answer to say whether its figure includes what an
      inspection spent;
    - the completion filing, `story_inspection._file_at_completion`, which
      files the final attempt's held findings and remainder under the
      artifact this names;
    - the report's account, `story_inspection.account_for_the_report`, which
      reads the same artifacts to say what became of each finding;
    - the judgement log written at completion, `story_inspection.keep_judgements`,
      which records what the verifications made of each finding left under
      the artifact this names;
    - the check of repairs resting on the story's own code, which reads the
      artifact this names after a verdict to find the fixes it must check
      against their checkpoint.

    The stage loop reads each stage's own declaration rather than this,
    because which stage is about to be entered is exactly what it is deciding
    about.

    The first declaring stage is the workflow's answer because there is at
    most one, and it is the stage every completed run passes through:
    `inspection_declaration_problems` refuses at pre-flight a declaration on
    any stage but `VERIFYING_STAGE`, on more than one stage, or naming no
    findings artifact. That is what makes each reader above right by
    construction rather than each having to learn about several declarations.
    So the declaration cannot be moved to another stage, or added to a second
    one, without a change here and in every reader above — the pre-flight
    refuses either until then.
    """
    for stage in stages:
        declaration = stage.get("inspection")
        if declaration:
            return declaration
    return {}


def suite_run_check(
    run_dir: Path,
    target_root: Path,
    config: dict,
    artifact: str,
    *,
    stage_name: str,
    attempt: int,
    try_number: int,
) -> CleanCloneResult:
    """Run the target's configured test command in its own working tree.

    No clone: the question this asks is whether the suite passes where the
    stage left the tree, which is exactly the run the stage used to make
    itself. The record it writes is shaped like the other two suite runs'
    because it is the same fact — a command, the executable it ran under, an
    exit status, the tail and the path to the whole output.

    The announcement is made here rather than at the call site, so it cannot
    happen without the check running: removing the `suite_run` declaration
    silences the announcement and the result together. `stage_name` is
    required and keyword-only for the reason `clean_clone_check`'s is — a
    defaulted argument would let a later call site silence the announcement by
    omission.

    The configured command is run exactly as written, with no substitution of
    its first word. `verification_runner` is deliberately not read here: that
    key exists so the clean-clone check can exercise an environment other than
    the one the developer works in and find an incompatibility before CI does,
    and this run is *in* the tree the developer works in — it is the run the
    stage used to make for itself, made where the stage would have made it.
    The record's `runner` is therefore the command's own first word.

    A target that configures no test command has nothing to run, which is
    reported as a check that did not run rather than as a pass; nothing is
    announced on that path, because nothing is about to take a suite run's
    worth of time.

    Every path here records an empty scope: this run is the configured test
    command as configured, and the coordinator narrows it by nothing. That
    says nothing about what the configured command covers.

    Two pairs are written, not one. The canonical pair at the run-directory
    root keeps its present meaning exactly — the most recent run — so every
    reader that already knows those names reads what it read before. Beside it
    a pair keyed by the stage, the attempt and the try is written through
    `retained_suite_result_file`, so no run's evidence is written over by the
    run after it: a self-route caused by a red suite points its reader at a
    path that still holds what that self-route saw. Each record's `output_path`
    names the output file beside it rather than the other pair's, and the
    result returned names the retained output, so the self-route record and the
    statement it hands the re-running stage cite what survives.

    `attempt` and `try_number` are required and keyword-only for the reason
    `stage_name` is: a defaulted argument would let a call site write an unkeyed
    run by omission, which is the overwrite this keying exists to remove.
    """
    command = config.get("test_command")
    if not command:
        return CleanCloneResult(
            ran=False,
            command="",
            runner="",
            scope=(),
            reason=(
                "the target configures no test_command, so there is no suite "
                "for the coordinator to run"
            ),
        )

    retained = retained_suite_result_file(artifact, stage_name, attempt, try_number)
    argv = shlex.split(command)
    runner = argv[0]
    named = shlex.join(argv)

    # The whole suite starts here, whether or not another run of the same
    # repository is running its own: suites share the machine's cores.
    _suite_rerun_started(
        run_dir,
        stage_name,
        artifact,
        "in the target's own working tree, because the stage that authors "
        "the validation no longer runs it",
        operation=SUITE_RUN_OPERATION,
    )
    # Timed around the command alone — after the announcement — so the figure
    # is the suite's own.
    started = time.monotonic()
    try:
        result = subprocess.run(
            argv,
            cwd=target_root,
            capture_output=True,
            text=True,
        )
    except OSError as error:
        decided = CleanCloneResult(
            ran=False,
            command=named,
            runner=runner,
            scope=(),
            reason=f"the configured test command could not be run: {error}",
        )
        canonical_output = None
    else:
        output = result.stdout + result.stderr
        # The whole output is written twice, beside each record that points at
        # it, so following either record's own pointer reaches that record's
        # run rather than the other pair's file.
        canonical_output = _write_suite_output(
            run_dir / suite_output_file(artifact), output
        )
        decided = CleanCloneResult(
            ran=True,
            command=named,
            runner=runner,
            scope=(),
            exit_code=result.returncode,
            output_tail=output[-CLEAN_CLONE_OUTPUT_TAIL:],
            output_path=_write_suite_output(
                run_dir / suite_output_file(retained), output
            ),
            duration_seconds=_measured(started),
        )
    # One record, written twice with each copy's output_path repointed at the
    # output file beside it, in the shape _archive_companion_output already uses
    # for an archived record. The returned result carries the retained pointer,
    # so a caller citing it cites the path the next run will not write over.
    retained_record = decided.as_record()
    canonical_record = dict(retained_record)
    if canonical_output is None:
        canonical_record.pop("output_path", None)
    else:
        canonical_record["output_path"] = canonical_output
    _write_text(
        run_dir / artifact,
        json.dumps(canonical_record, indent=2) + "\n"
    )
    _write_text(
        run_dir / retained,
        json.dumps(retained_record, indent=2) + "\n"
    )
    return decided


def _suite_run_completed(
    run_dir: Path, stage_name: str, artifact: str, ran: CleanCloneResult
) -> None:
    """The declared suite run's completion event, whatever it exited with.

    The run had no completion kind of its own: a green suite fell through to
    the advance and a red one to the carry-forward note, so the only thing that
    said how long it took was the gap between two stamps. This entry carries the
    exit code in its message and the run's own duration beside the operation
    name, which is what the cross-run duration log records the observation
    from. It decides nothing — the exit code is read where it always was — and
    it is spelled by this one function on the terms `_suite_rerun_started`'s
    docstring states.
    """
    append_event(
        run_dir,
        f"the suite the {stage_name} stage declares finished with exit code "
        f"{ran.exit_code}",
        kind="suite-run-completed",
        stage=stage_name,
        artifacts=[artifact],
        **_timing(SUITE_RUN_OPERATION, ran.duration_seconds),
    )


# --------------------------------------------------------------------------
# The revert check
#
# A stage's may_not_create declaration says what it must not *add*. It says
# nothing about modifying or deleting, deliberately: a legitimate change can
# break an existing test, and the suite has to stay green. What must not
# happen is the stage authoring its own validation. The two acts are separated
# exactly, with no judgement, by reverting: maintenance is by definition the
# edit without which the suite fails.
#
# So an edit under a prefix the stage declared it may not create is permitted
# iff reverting it makes the suite fail. This is the clean-clone operation with
# the governed paths restored to the state the stage found them in rather than
# applied.
#
# The state the stage found them in, not HEAD. HEAD is the right baseline only
# for files that existed before the story: on a retry the implementer routinely
# repairs a test the tester wrote earlier in the same run, a file with no
# version at HEAD because the coordinator commits once, at _complete. The
# pre-stage content of every governed prefix is therefore captured before the
# stage agent is invoked, and the check restores from that.
#
# Granularity. The check reverts every governed path in one run and decides on
# that one result — see the module docstring, which states plainly what that
# does not catch.
# --------------------------------------------------------------------------


def stage_baseline_dir(run_dir: Path, baseline: str, stage_name: str) -> Path:
    """Where one stage's pre-stage content is kept.

    The directory name comes off the loaded workflow declaration; only the
    keying is written here, and it is by stage alone because the baseline is
    what that stage first found. An attempt-keyed directory made the second
    attempt of a stage decide against the first attempt's own edits, which is
    not the question the revert check asks.
    """
    return run_dir / baseline / stage_name


#: What a capture marker says the interrupted capture was: a first capture,
#: which admits every governed file, or a re-capture, which admits only what
#: another stage's record accounts for.
_FIRST_CAPTURE, _RECAPTURING = "first capture", "re-capture"


def capture_marker(run_dir: Path, baseline: str, stage_name: str) -> Path:
    """The file marking a stage's baseline capture as still in progress.

    Beside the stage's directory rather than inside it, so nothing reading the
    baseline's files — the clone a check builds, the census — ever meets it.
    """
    return run_dir / baseline / f".{stage_name}.capturing"


def _capture_begun(run_dir: Path, baseline: str, stage_name: str) -> bool:
    """Mark a stage's baseline capture in progress; say whether it is a re-capture.

    A marker left by a capture the run did not finish says what that capture
    was, and the capture now beginning is taken on the same terms. With no
    marker, an existing directory is a capture that finished, so this one is
    a re-capture; no directory, and it is the first. The marker is written
    before the directory is made, so a capture that could not even begin
    leaves nothing to be mistaken for a finished one.
    """
    marker = capture_marker(run_dir, baseline, stage_name)
    if marker.is_file():
        recapture = marker.read_text(encoding="utf-8").strip() == _RECAPTURING
    else:
        recapture = stage_baseline_dir(run_dir, baseline, stage_name).exists()
    _write_text(marker, (_RECAPTURING if recapture else _FIRST_CAPTURE) + "\n")
    return recapture


def _capture_ended(run_dir: Path, baseline: str, stage_name: str) -> None:
    """Remove a stage's capture marker once the last copy is in place."""
    _remove_file(capture_marker(run_dir, baseline, stage_name))


def recorded_by_all_stages(run_dir: Path, stages: list[dict]) -> set[str]:
    """Every repository path any stage's changed-files record names.

    The one derivation of what a run touched, read off the records the writing
    stages declare in the workflow. Two questions are asked of it and both are
    asked here rather than each reading the records for itself: what *another*
    stage touched, which the baseline merge turns on, and what the *run*
    touched, which is what either of a run's inspections takes into scope —
    the one before the judging stage on each attempt, or the one after a
    completed story.

    A record that is absent or unreadable contributes nothing rather than
    raising — the question is what a stage is *known* to have touched, and an
    answer that cannot be established is not one. It names no stage and no
    artifact; both come off the loaded workflow.
    """
    paths: set[str] = set()
    for stage in stages:
        record = stage.get("changed_files")
        if not record:
            continue
        try:
            changed = json.loads((run_dir / record).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for group in ("modified", "created", "deleted"):
            paths.update(changed.get(group, []))
    return paths


def recorded_by_other_stages(
    run_dir: Path, stages: list[dict], stage_name: str
) -> set[str]:
    """Every repository path some *other* stage's changed-files record names.

    Whoever created a governed path is the fact the baseline merge turns on,
    and this is where the harness already records it: the records of every
    stage but this one are the account of what this stage did not write. It is
    the derivation above filtered by stage name, so the two share one reading
    of the records rather than reading them twice and being able to disagree.

    The route a stage was entered by is not consulted and must not be: a resume
    can change several things between two entries, so it is a proxy for
    authorship rather than the fact itself.
    """
    return recorded_by_all_stages(
        run_dir, [stage for stage in stages if stage["name"] != stage_name]
    )


def capture_stage_baseline(
    run_dir: Path,
    target_root: Path,
    baseline: str,
    stage_name: str,
    prefixes: list[str],
    *,
    accounted_for: set[str],
) -> Path:
    """Record what the tree held under a stage's governed prefixes before it ran.

    The file set is `git ls-files --cached --others --exclude-standard` under
    each prefix — the same tracked-plus-untracked set `_build_clone` carries
    into a clone — so a file an earlier stage of this run created and never
    committed is captured. Tracked files alone would miss exactly that file,
    which is the whole reason this exists.

    First seen wins, per path rather than per directory: a path the baseline
    already holds keeps the content it was first captured with, and a path new
    since the last capture is added at its current content. So a re-entered
    stage is decided against what it originally found rather than against its
    own completed edits.

    The merge is per path because reusing the earlier capture's directory whole
    would get the second half wrong. A governed path that first appears between
    two invocations of this stage — a test file another stage created in the
    meantime — would be absent from the baseline, and a path absent from the
    baseline is deleted in the clone rather than restored, because absent means
    it did not exist when the stage started.

    What a re-capture may add is narrowed by `accounted_for`, the paths another
    stage's changed-files record names. A path that appeared since the last
    capture and that no other stage's record accounts for is this stage's own
    partial work — what a crashed invocation left in the tree — and admitting
    it would decide the stage's next invocation against itself, which is the
    failure the first-seen rule exists to prevent. The two cases are one rule:
    the tester's file across a backward retry is accounted for and is merged in
    at its current content; the crash leftover across a self-route is not, and
    is left out. It is narrowed by who created the path rather than by the
    route the stage was entered on, because the harness records the first and a
    resume can defeat the second.

    A first capture admits everything, having nothing of this stage's to
    mistake for the tree's: the capture is taken before the stage is invoked.

    The directory is created even when it captures nothing, so its existence
    answers "was a baseline taken" and its absence is a distinct, reportable
    condition rather than an empty capture.

    A capture in progress is marked beside the directory, by a file
    `capture_marker` names, written before the directory is made and removed
    once the last copy is in place. A capture the disk stopped partway is
    therefore not taken, when the run is resumed, for the baseline the stage
    first found: the marker says whether that capture was a first one or a
    re-capture, and the next capture is taken on the same terms, keeping every
    file already copied whole (each copy goes through the harness's one
    whole-file write, so none is part of a file) and adding the rest. A first
    capture cut short is completed as a first capture, so the re-entered stage
    is decided against everything the tree held before it first ran.

    It names no stage and no prefix: both come from the loaded workflow. The
    result is evidence — nothing routes on it, and it is not in state.json.
    """
    directory = stage_baseline_dir(run_dir, baseline, stage_name)
    recapture = _capture_begun(run_dir, baseline, stage_name)
    _make_directory(directory)
    if not prefixes:
        _capture_ended(run_dir, baseline, stage_name)
        return directory
    # One listing over every pathspec asked for, rather than one per pathspec
    # whose results are unioned. For a set of plain prefixes the two are the
    # same answer; for a confinement they are not, because its pathspecs are
    # the whole tree and a subtraction from it, and a union would add back
    # exactly what the subtraction removed.
    listed = _git(
        target_root,
        "ls-files",
        "--cached",
        "--others",
        "--exclude-standard",
        "-z",
        "--",
        *prefixes,
    ).stdout
    for rel in filter(None, listed.split("\0")):
        source = target_root / rel
        if not source.is_file():
            continue
        destination = directory / rel
        if destination.exists():
            continue
        if recapture and rel not in accounted_for:
            continue
        _make_directory(destination.parent)
        _copy_into_run(source, destination)
    _capture_ended(run_dir, baseline, stage_name)
    return directory


@dataclass(frozen=True)
class GovernedEdits:
    """The stage's own modifications and deletions its restrictions govern.

    `created` is not collected: the ownership check has already escalated on
    it, so anything reaching here is an edit to something that already existed.

    `wordings` states each restriction that matched in the workflow's own
    terms, so what the check reports about a confinement does not have to be
    read off a bare prefix. It carries a default because a caller with nothing
    to report constructs an empty set of edits, which has no restriction to
    word.

    `routed` is the wording of each matched restriction whose necessary edits
    are routed rather than permitted, at the same whole-set granularity the
    check decides at: the set is routed when any restriction that matched
    routes, because the check reverts and decides on the whole set and cannot
    tell which path a permission belonged to. Empty when nothing that matched
    routes, which is what every create-restricted stage's edits carry.
    """

    paths: tuple[str, ...]
    prefixes: tuple[str, ...]
    wordings: tuple[str, ...] = ()
    routed: tuple[str, ...] = ()

    @property
    def routes(self) -> bool:
        """Whether a permission over this set is routed rather than left."""
        return bool(self.routed)


def governed_edits(
    run_dir: Path,
    record_name: str,
    restrictions: list[StageRestriction],
    granted: list[str],
) -> GovernedEdits:
    """Read a stage's record for the edits the revert check decides on.

    Names no stage, no prefix and no sense; the caller passes the stage's
    restrictions whole and, beside them, the values the story grants that
    stage. Whether a restriction governs a path is the restriction's decision,
    so a confinement's edits reach this check by the same route a create
    restriction's do. A path a grant covers is skipped, so it is exempt from
    this check exactly as it is exempt from the ownership check, and by the
    same decision — grant_covers, which both read. Sorted, so the record and
    what the check reports are deterministic. Whether a permission over the
    set is routed is the matched restrictions' answer, carried on the set, so
    the call site asks the edits rather than any restriction's sense.
    """
    changed = json.loads((run_dir / record_name).read_text(encoding="utf-8"))
    paths, matched = set(), set()
    for group in ("modified", "deleted"):
        for path in changed.get(group, []):
            if grant_covers(granted, path):
                continue
            for restriction in restrictions:
                if restriction.governs(path):
                    paths.add(path)
                    matched.add(restriction)
    return GovernedEdits(
        tuple(sorted(paths)),
        tuple(sorted(restriction.prefix for restriction in matched)),
        tuple(sorted(restriction.wording for restriction in matched)),
        tuple(sorted(restriction.wording for restriction in matched
                     if restriction.routes_necessary_edits)),
    )


# --------------------------------------------------------------------------
# A stage records every file it touched
#
# A changed-files record is what the whole governance layer reads:
# recorded_by_all_stages derives what a run touched from the records, and
# recorded_by_other_stages derives from the same reading which stage created a
# governed path — which is what the baseline merge and the revert check turn
# on. A file missing from a record is therefore a file the revert check does
# not consider governed, a file neither of a run's inspections — before the
# judging stage or after a completed story — takes into scope, and a file no
# reader of the run can see was touched at all.
#
# So the coordinator takes a signature of the target tree before each stage
# that declares a record is invoked, compares it after that stage's turn, and
# reports any path the stage changed that its record does not name. It amends
# no record: a record is the writing stage's own account of its own work, and
# the only stage that may correct one is the stage that wrote it. An omission
# therefore re-enters that stage as a self-route on a bookkeeping cause — the
# stage did the work and did not record it, which is the same fact the two
# artifact causes state.
#
# Detection is placed before the blocked-path, ownership and revert checks
# deliberately: all three read the record, and an omitted governed path is
# exactly how an edit escapes the check that decides whether it was forced.


def stage_signature_file(stage_name: str) -> str:
    """Where one stage's pre-stage tree signature is written.

    The one place the name is shaped, in the idiom self_route_result_file and
    prompt_file already establish, and keyed by stage so a coordinator process
    that exits and resumes compares against the signature the first invocation
    took. It lives in the run directory rather than in memory for that reason.
    """
    return f"tree-signature-{stage_name}.json"


def _tracked_and_untracked(target_root: Path) -> list[str]:
    """The repository-relative paths git reports as tracked or untracked-not-ignored.

    The same set capture_stage_baseline and _build_clone already use, so a
    path git excludes as ignored is out before anything else looks at it —
    which is what keeps a suite run inside a stage's turn from reading as that
    stage's omission. `-z` so a path containing a newline cannot corrupt the
    listing.
    """
    listed = _git(
        target_root, "ls-files", "--cached", "--others", "--exclude-standard", "-z"
    ).stdout
    return [rel for rel in listed.split("\0") if rel]


def _content_hash(path: Path) -> str | None:
    """A digest of one file's content, or None where there is nothing to read.

    Hashed here rather than by shelling to `git hash-object`, so a path
    containing a newline cannot corrupt a listing on the way back. A path that
    is not a readable regular file — a directory, a dangling symlink, a file
    removed between the listing and the read — has no content to compare, and
    answering None is what keeps it out of the signature rather than raising.
    """
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def tree_signature(target_root: Path) -> dict[str, str]:
    """What the target tree holds now: every readable path mapped to its content.

    Names no stage and no prefix. Sorted by construction on the way out, so a
    signature written twice over one tree is byte-identical.
    """
    signature: dict[str, str] = {}
    for rel in _tracked_and_untracked(target_root):
        digest = _content_hash(target_root / rel)
        if digest is not None:
            signature[rel] = digest
    return dict(sorted(signature.items()))


def capture_tree_signature(
    run_dir: Path,
    target_root: Path,
    stage_name: str,
    attempt: int,
    entry: int,
    *,
    accounted_for: set[str],
) -> dict[str, str]:
    """Record what the tree held before a stage ran, first-seen-wins.

    First seen wins within one attempt, mirroring capture_stage_baseline's
    rule and for its reason: a signature re-taken at a self-route would hold
    the stage's own uncorrected edits, and the omission this exists to find
    would become invisible — a re-entered stage that ignores the report would
    pass rather than being reported again.

    A new attempt takes a fresh one, and that is where this parts company with
    the baseline beside it, because the two answer different questions. The
    baseline asks what the stage found, once, so the revert check decides an
    attempt's edits against the tree before any of them; this asks whether the
    record at the run directory root accounts for the attempt it describes,
    and each attempt writes its own record and is decided on it. Carrying one
    signature across a retry would make a retried stage re-declare edits an
    earlier attempt already recorded and had adjudicated, which would widen
    what the revert check governs on the later attempt — an edit already
    decided being re-decided in company, and this check does not decide
    whether an edit was permitted. A new entry of the run takes a fresh one for
    that reason and one of its own: a resume restores the attempt allowance, so
    the attempt number alone repeats, and the tree a resumed stage starts from
    is the tree the developer committed before deciding to resume — work nobody
    may attribute to a stage. Both are stored beside the paths rather than
    written into the filename, so nothing here is keyed by a counter a resume
    zeroes and no name has to be moved when one is.

    What a re-capture within an attempt may admit is narrowed by
    `accounted_for`, the paths some other stage's changed-files record names,
    so a file another stage created or removed between two invocations of this
    one is taken at its current state and is not attributed here, while this
    stage's own crash leftovers are not admitted and stay reportable. It is
    narrowed by who changed the path rather than by the route the stage was
    entered on, because the harness records the first and a resume can defeat
    the second.

    A first capture admits everything, having nothing of this stage's to
    mistake for the tree's: it is taken before the stage is invoked.

    The result is written into the run directory under a name one function
    shapes, so a coordinator process that exits and resumes compares against
    what the first invocation took rather than against a fresh reading.
    """
    destination = run_dir / stage_signature_file(stage_name)
    now = tree_signature(target_root)
    signature = now
    if destination.exists():
        held = json.loads(destination.read_text(encoding="utf-8"))
        if (held.get("attempt"), held.get("entry")) == (attempt, entry):
            signature = held.get("paths", {})
            for path in accounted_for:
                if path in now:
                    signature[path] = now[path]
                else:
                    signature.pop(path, None)
            signature = dict(sorted(signature.items()))
    _write_text(
        destination,
        json.dumps(
            {"attempt": attempt, "entry": entry, "paths": signature}, indent=2
        )
        + "\n"
    )
    return signature


#: The groups a changed-files record uses, and therefore the groups a
#: derivation of what a stage actually changed is expressed in. Written once
#: so the derivation, the comparison against a record and the report all read
#: one list.
CHANGED_FILE_GROUPS = ("modified", "created", "deleted")


def coordinator_written_prefixes(config: dict) -> list[str]:
    """The directories the coordinator writes into during a stage's turn.

    The run directory, the raw agent log and the cross-run history: each is the
    coordinator's own write, made while a stage is running and named by that
    stage's turn rather than by anything the stage did, so none of them is that
    stage's to record. They are subtracted from what the completeness check
    reports for the reason the repository-wide blocked paths are.

    Two of the three are gitignored here and the third is blocked by this
    repository's rules, so this deployment would meet none of them — but
    nothing in the harness establishes any of that for a target. `l5-init`
    writes no ignore rule, and a target's blocked paths are the target's to
    declare, so a target that tracks its logs or does not block its history
    would otherwise have the coordinator's own writes reported against every
    stage of every run. Blocking them is a statement about who may write them;
    this is a statement about who did, and the check needs the second whether
    or not a target has made the first. The locations come off the target's own
    configuration, spelled as the sites that write them spell it, so a target
    that relocates any of the three is covered by the same subtraction.
    """
    return [
        f"{str(config.get(key, default)).rstrip('/')}/"
        for key, default in (
            ("runs_dir", ".harness/runs"),
            ("logs_dir", ".harness/logs"),
            ("history_dir", harness_config.DEFAULT_HISTORY_DIR),
        )
    ]


def tree_changes(
    signature: dict[str, str], target_root: Path, blocked: list[str]
) -> dict[str, list[str]]:
    """What changed in the target tree since a signature was taken.

    Expressed in the groups the changed-files schema already uses, so what is
    derived and what a record declares are the same vocabulary. `blocked` is
    subtracted through the same reading the blocked-path check makes, so the
    coordinator's own writes during a stage's turn do not read as that stage's
    work. A path git excludes as ignored is already out, because the listing
    this compares against is the tracked-plus-untracked set.

    Names no stage and no prefix: the caller passes the signature it captured
    for one stage and the prefixes it read off the rules and the config.
    """
    now = tree_signature(target_root)
    groups: dict[str, list[str]] = {
        "modified": [
            path
            for path, digest in now.items()
            if path in signature and signature[path] != digest
        ],
        "created": [path for path in now if path not in signature],
        "deleted": [path for path in signature if path not in now],
    }
    return {
        group: sorted(path for path in paths if not is_blocked(path, blocked))
        for group, paths in groups.items()
    }


def unrecorded_changes(
    run_dir: Path, record_name: str, changes: dict[str, list[str]]
) -> dict[str, list[str]]:
    """The paths a stage changed that its own changed-files record does not name.

    Omissions only. A record naming a path the tree does not show as changed is
    not reported: the question is whether the record accounts for what the
    stage did, and a stage that recorded more than the tree can confirm has not
    hidden anything from the readers this protects.

    Membership is tested against everything the record names, across all three
    groups rather than group by group, because a path recorded under a
    different heading is a classification quibble and not an omission — the
    readers this exists for take the union.

    A record that cannot be read names nothing, so everything the tree shows is
    reported; the schema check above this has already escalated on a record
    that is not well-formed, and this reports rather than raising for the
    reason every other reader of these records does.
    """
    try:
        changed = json.loads((run_dir / record_name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        changed = {}
    recorded = {
        path for group in CHANGED_FILE_GROUPS for path in changed.get(group, [])
    }
    return {
        group: [path for path in changes.get(group, []) if path not in recorded]
        for group in CHANGED_FILE_GROUPS
    }


def describe_unrecorded(omitted: dict[str, list[str]]) -> str:
    """The omitted paths, grouped, for a reason a human reads.

    Only the groups that have something in them appear, so a report never
    names a heading with nothing under it.
    """
    return "; ".join(
        f"{group} {', '.join(paths)}"
        for group in CHANGED_FILE_GROUPS
        if (paths := omitted.get(group))
    )


#: Where a nominated test is substituted into the target's configured
#: selection command. A literal the harness looks for and replaces, and the
#: whole of what it knows about that command: the selector syntax on either
#: side of it belongs to the target.
TEST_SUBSTITUTION = "{test}"


def nominated_test(run_dir: Path, record_name: str) -> str | None:
    """The test a stage's record nominates as failing without its change.

    The field is optional, so a record that carries none, carries a
    non-string, or carries only whitespace nominates nothing — none of which
    is an error, because a nomination that is not there costs nothing and
    decides nothing. Names no stage: the caller passes the record it already
    read for the governed edits.
    """
    changed = json.loads((run_dir / record_name).read_text(encoding="utf-8"))
    nomination = changed.get("test_that_fails_without_this_change")
    if not isinstance(nomination, str) or not nomination.strip():
        return None
    return nomination.strip()


@dataclass(frozen=True)
class Nomination:
    """What the nominated test decided, and when it decided nothing, why.

    `short_circuited` is the only permission a nomination can establish, and
    it takes both exit codes to establish it: the selector must pass on the
    tree the stage left and fail with the governed edits reverted. Every other
    outcome sets `fell_through_because` and leaves the whole suite to decide,
    which is why a stage nominating the test that judges its own edit can buy
    nothing by nominating badly — a bad nomination costs one extra selector
    run over today's runtime and changes no verdict.
    """

    short_circuited: bool
    test: str | None = None
    command: str | None = None
    applied_exit_code: int | None = None
    reverted_exit_code: int | None = None
    fell_through_because: str | None = None

    def as_record(self) -> dict:
        record: dict = {"short_circuited": self.short_circuited}
        optional = {
            "test": self.test,
            "command": self.command,
            "applied_exit_code": self.applied_exit_code,
            "reverted_exit_code": self.reverted_exit_code,
            "fell_through_because": self.fell_through_because,
        }
        record.update({key: value for key, value in optional.items() if value is not None})
        return record


@dataclass(frozen=True)
class RevertedEdits:
    """What a refused verdict undid in the target working tree, and what it kept.

    Present on the record only when a refusal was acted on, so its absence is
    the ordinary case — a permitted check undoes nothing and has nothing to
    say here. It is the correction *beside* the stage's changed-files record
    rather than an edit to it: an attestation is not rewritten behind its
    author, so what the stage said it changed still says exactly that and this
    is where a reader learns which of those edits no longer stand.
    """

    restored: tuple[str, ...]
    removed: tuple[str, ...]
    discarded: str | None = None
    kept: tuple[str, ...] = ()

    def as_record(self) -> dict:
        record: dict = {
            "restored": list(self.restored),
            "removed": list(self.removed),
            "kept": list(self.kept),
        }
        if self.discarded is not None:
            record["discarded"] = self.discarded
        return record


@dataclass(frozen=True)
class RevertCheckResult:
    """What the revert check did, as it is recorded in the run directory.

    `permitted` is absent from the record when the check reached no verdict,
    following the optional-by-absence convention the other coordinator-written
    records use: a check that could not run decided nothing, and null would
    claim it decided something.

    `result.ran` keeps meaning what it has always meant — the configured test
    command ran in the clone with the edits reverted — so a check the
    nomination decided records it false while carrying `permitted` true. The
    two are therefore no longer the same question, which is why the call site
    escalates on a check that reached no verdict rather than on one that did
    not run.

    The record carries one of three dispositions. `permitted` true alone: the
    suite failed with the edits reverted, so they were needed and they stand.
    `permitted` false with a `reverted` block: the suite passed without them,
    so they were undone and the block names what was restored, what was
    removed and where the stage's own versions were kept. `permitted` true
    with a `reverted` block *and* a `routed` key: the edits were needed, and
    were undone anyway because the restriction that governs them says they
    are another stage's work — `routed` carries that restriction's wording as
    `StageRestriction.wording` composes it. The tree the run carries on with
    then lacks work it needs, which is what delivers the edit to the stage
    that owns it rather than leaving it where it was written. The two
    undoings are told apart by `permitted`, and the routed permission from
    the standing one by `routed`.
    """

    result: CleanCloneResult
    paths: tuple[str, ...]
    permitted: bool | None
    baseline: str | None = None
    nomination: Nomination | None = None
    reverted: RevertedEdits | None = None
    routed: str | None = None

    def as_record(self) -> dict:
        record = {"ran": self.result.ran, "paths": list(self.paths)}
        record.update(
            {key: value for key, value in self.result.as_record().items() if key != "ran"}
        )
        if self.permitted is not None:
            record["permitted"] = self.permitted
        if self.baseline is not None:
            record["baseline"] = self.baseline
        if self.nomination is not None:
            record["nomination"] = self.nomination.as_record()
        if self.reverted is not None:
            record["reverted"] = self.reverted.as_record()
        if self.routed is not None:
            record["routed"] = self.routed
        return record


def _run_selection(
    target_root: Path,
    config: dict,
    command: str,
    *,
    scope: tuple[str, ...],
    revert: tuple[str, ...] = (),
    baseline: Path | None = None,
) -> CleanCloneResult:
    """Run one selection command in a clone, through the suite's own builder.

    The selector and the suite differ in the command and in nothing else: the
    same clone builder, the same first-word swap for the configured
    verification_runner, the same environment linked into the clone. That is
    what makes the applied and reverted runs differ only in what is reverted,
    which is the whole of what the nomination is asked to establish.

    A clone that cannot be built is reported as a run that did not happen,
    with the reason, rather than raising: the caller falls through to the
    whole suite on it, and a selector that cannot be run must never be read as
    having decided anything.

    `scope` is what this run was narrowed to — the nomination the caller
    substituted — carried on the result so a filtered invocation and an
    unfiltered one are distinguishable from the record alone. It is required
    and keyword-only: a selector run that recorded an empty scope would claim
    it ran the configured command unnarrowed, which is the one thing it never
    does.
    """
    scratch = Path(tempfile.mkdtemp(prefix="l5-selection-"))
    try:
        return run_clean_clone(
            target_root,
            command,
            config.get("verification_runner"),
            scratch,
            revert=list(revert),
            baseline=baseline,
            scope=scope,
        )
    except (RuntimeError, OSError) as error:
        return CleanCloneResult(
            ran=False,
            command=command,
            runner=config.get("verification_runner") or command,
            scope=scope,
            reason=f"the clone could not be built: {error}",
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def run_nomination(
    target_root: Path,
    config: dict,
    nomination: str | None,
    paths: tuple[str, ...],
    baseline: Path,
    announce: Callable[[], None] | None = None,
) -> Nomination:
    """Decide whether the nominated test may stand in for the whole suite.

    The check establishes a *failure*, and one failing test proves a failing
    suite while no number of passing tests proves a passing suite. That
    asymmetry is what lets a subset stand in for the whole here and nowhere
    the verdict runs the other way.

    The nomination must be shown to discriminate before it is believed. A
    selector that fails to collect exits non-zero exactly as a failing test
    does, and telling those apart means reading *which* non-zero, which is
    framework-specific and forbidden here — the harness reads exit statuses
    and nothing else. So the selector runs twice: once in a clone with the
    working tree applied, where it must pass, and once in the clone with the
    governed paths reverted, where it must fail. Pass-then-fail is the
    permission; every other outcome falls through to the whole suite with the
    reason recorded, and none of them is a permission.

    The reverted run is reached only from a passing applied run, so a bad
    nomination costs one extra selector run over today's runtime and buys
    nothing — which is what makes it harmless for the stage judging its own
    edit to be the one nominating.

    RESIDUAL RISK, stated here because this is the check and this is where a
    reader would otherwise have to discover it: a test that fails in isolation
    and would have passed inside the full suite is a **false permit** — the
    edits are reported forced when the suite standing in for them would have
    passed. The applied run narrows it, since a test that also fails in
    isolation on the tree the stage left establishes nothing and falls
    through, and it does not close it: a test whose isolated failure depends
    on the reverted content alone survives both runs. Nothing here detects
    that, and widening the check to detect it would mean running the suite,
    which is the cost the short-circuit exists to avoid.

    This is the executable counterpart of a plan's reverting_breaks_the_suite
    declaration and **not** the same thing. That one is written at plan time,
    before the edit exists, as prose a human reviewer weighs, and it leaves
    this check governing the path. This one is named after the edit exists and
    is decided by running it.
    """
    if nomination is None:
        return Nomination(
            False,
            fell_through_because=(
                "the stage's changed-files record nominated no test that fails "
                "without this change"
            ),
        )

    selection = config.get("test_selection_command")
    if not selection:
        return Nomination(
            False,
            test=nomination,
            fell_through_because=(
                "the target configures no test_selection_command, so there is "
                "no command to substitute the nomination into"
            ),
        )
    if TEST_SUBSTITUTION not in selection:
        return Nomination(
            False,
            test=nomination,
            fell_through_because=(
                f"the configured test_selection_command carries no "
                f"{TEST_SUBSTITUTION} substitution point, so the nomination "
                f"could not be substituted into it"
            ),
        )

    substituted = selection.replace(TEST_SUBSTITUTION, nomination)
    try:
        argv = shlex.split(substituted)
    except ValueError as error:
        argv = []
        problem = str(error)
    else:
        problem = "" if argv else "it is empty"
    if problem:
        return Nomination(
            False,
            test=nomination,
            command=substituted,
            fell_through_because=(
                f"the nomination substituted into the configured "
                f"test_selection_command could not be run at all: {problem}"
            ),
        )

    # Announced here rather than at the top: every fall-through above this
    # line runs nothing, and a wait announced before a check that turns out to
    # have nothing to run is the announcement claiming a cost it did not take.
    if announce is not None:
        announce()

    applied = _run_selection(target_root, config, substituted, scope=(nomination,))
    if not applied.ran:
        return Nomination(
            False,
            test=nomination,
            command=applied.command,
            fell_through_because=(
                f"the nomination could not be run on the tree the stage left: "
                f"{applied.reason}"
            ),
        )
    if applied.exit_code != 0:
        return Nomination(
            False,
            test=nomination,
            command=applied.command,
            applied_exit_code=applied.exit_code,
            fell_through_because=(
                f"the nomination did not pass on the tree the stage left "
                f"(exit {applied.exit_code}), so it discriminates nothing — a "
                f"test present only in the new version of a reverted file "
                f"fails here for the same reason a broken selector does"
            ),
        )

    reverted = _run_selection(
        target_root,
        config,
        substituted,
        scope=(nomination,),
        revert=paths,
        baseline=baseline,
    )
    if not reverted.ran:
        return Nomination(
            False,
            test=nomination,
            command=reverted.command,
            applied_exit_code=applied.exit_code,
            fell_through_because=(
                f"the nomination could not be run with the edits reverted: "
                f"{reverted.reason}"
            ),
        )
    if reverted.exit_code == 0:
        return Nomination(
            False,
            test=nomination,
            command=reverted.command,
            applied_exit_code=applied.exit_code,
            reverted_exit_code=reverted.exit_code,
            fell_through_because=(
                "the nomination passed with the edits reverted, so it does not "
                "show they were needed"
            ),
        )

    return Nomination(
        True,
        test=nomination,
        command=reverted.command,
        applied_exit_code=applied.exit_code,
        reverted_exit_code=reverted.exit_code,
    )


def revert_check(
    run_dir: Path,
    target_root: Path,
    config: dict,
    artifact: str,
    paths: tuple[str, ...],
    baseline: Path | None = None,
    *,
    stage_name: str,
    nomination: str | None = None,
) -> RevertCheckResult:
    """Run the suite once with every governed path reverted, and record it.

    Shaped like clean_clone_check: a scratch directory outside the target
    repository, the shared runner, and removal in a finally whatever the
    result. The decision is the suite's exit status — a non-zero exit means
    the edits were needed, which is what makes them maintenance rather than
    authorship.

    The paths are restored to the content `baseline` holds for them, and a
    governed path the baseline does not hold is deleted in the clone rather
    than skipped: skipping decides nothing and would report a permission the
    check never established.

    Two things stop the check from running, and both are reported as a check
    that reached no verdict, with the reason, rather than as a permission: a
    stage that declares the check with no baseline captured, and a clone that
    cannot be built at all.

    A `nomination` is asked first, when there is one. Passing on the tree the
    stage left and failing with the governed paths reverted permits the edits
    with the configured test command never run; every other outcome falls
    through to the whole suite below and today's verdict, unchanged, with the
    reason recorded. What is asked, what is reverted and what a verdict means
    are the same as they were — only how many tests a permission can be
    established from moved.

    The announcement is made inside the branch that builds the clone, not at
    the top: the no-baseline path runs no suite and so has nothing to announce.
    Its quiet used to look fine only because the check sits between the
    implementer's started and completed lines, so a reader already had a line
    on screen saying work was in progress — hidden by position rather than by
    design, and the silence would reappear the moment it moved.
    """
    command = config["test_command"]
    runner = config.get("verification_runner") or shlex.split(command)[0]
    resolved = baseline if baseline is not None and baseline.is_dir() else None
    decided_by_nomination: Nomination | None = None

    if resolved is None:
        result = CleanCloneResult(
            ran=False,
            command=command,
            runner=runner,
            scope=(),
            reason=(
                "no baseline was captured for the stage, so there is no state "
                f"to revert the edits to: {baseline}"
            ),
        )
    else:
        decided_by_nomination = run_nomination(
            target_root,
            config,
            nomination,
            paths,
            resolved,
            announce=lambda: _suite_rerun_started(
                run_dir,
                stage_name,
                artifact,
                f"restricted to the nominated {nomination}, twice — once on "
                f"the tree {stage_name} left and once with "
                f"{', '.join(paths)} reverted",
                cost="this takes seconds rather than a suite run",
            ),
        )
        if decided_by_nomination.short_circuited:
            decided = RevertCheckResult(
                result=CleanCloneResult(
                    ran=False,
                    command=command,
                    runner=runner,
                    # The coordinator narrowed the configured command by
                    # nothing on this path — it never ran it at all. What the
                    # selector runs were narrowed to is nomination.test, which
                    # is where a reader finds it.
                    scope=(),
                    reason=None,
                ),
                paths=paths,
                permitted=True,
                baseline=str(resolved),
                nomination=decided_by_nomination,
            )
            return _record_revert_check(run_dir, artifact, decided)

        # The whole-suite fallthrough starts here, whether or not another run
        # of the same repository is running its own suite.
        _suite_rerun_started(
            run_dir,
            stage_name,
            artifact,
            f"with {', '.join(paths)} reverted, to decide whether those "
            "edits were needed",
            operation=REVERT_CHECK_OPERATION,
        )
        # Timed from here, so the figure is the whole-suite fallthrough's
        # own: the nomination's selector runs above are not timed.
        started = time.monotonic()
        scratch = Path(tempfile.mkdtemp(prefix="l5-revert-check-"))
        try:
            result = run_clean_clone(
                target_root,
                command,
                config.get("verification_runner"),
                scratch,
                revert=list(paths),
                baseline=resolved,
                output_path=run_dir / suite_output_file(artifact),
                # The whole suite, narrowed by nothing. What was reverted is
                # `paths`, which is a different fact and has its own field.
                scope=(),
            )
        except (RuntimeError, OSError) as error:
            result = CleanCloneResult(
                ran=False,
                command=command,
                runner=runner,
                scope=(),
                reason=(
                    "the clone with the edits reverted could not be built: "
                    f"{error}"
                ),
            )
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        if result.ran:
            result = replace(result, duration_seconds=_measured(started))

    decided = RevertCheckResult(
        result=result,
        paths=paths,
        permitted=(result.exit_code != 0) if result.ran else None,
        baseline=str(resolved) if resolved is not None else None,
        nomination=decided_by_nomination,
    )
    return _record_revert_check(run_dir, artifact, decided)


def _record_revert_check(
    run_dir: Path, artifact: str, decided: RevertCheckResult
) -> RevertCheckResult:
    """Write the revert check's record, and say what was written.

    One writer, so the record the check leaves and the record a refusal
    rewrites with what it undid are the same serialization rather than two.
    """
    _write_text(
        run_dir / artifact,
        json.dumps(decided.as_record(), indent=2) + "\n"
    )
    return decided


def revert_refused_edits(
    run_dir: Path,
    target_root: Path,
    paths: tuple[str, ...],
    baseline: Path,
    discarded: str | None,
) -> RevertedEdits:
    """Undo a refused stage's governed edits in the target working tree.

    Safe by construction rather than by judgement. A refusal means the check
    built a clone with exactly these paths restored to what the stage found and
    watched the suite pass there, so reproducing that content in the working
    tree reproduces the tree the proof was taken on — which is why the restore
    goes through restore_from_baseline, the same function the clone build
    calls, rather than through a second copy of the rule that could leave a
    tree the proof does not cover.

    The stage's own version of each path is written under the run-directory
    directory the declaration names before anything is undone, so the work a
    refusal discards survives in the run's evidence and a reviewer can read
    what the stage said. A path the stage deleted has no version in the tree to
    keep, and is recorded as reverted without one.
    """
    kept: list[str] = []
    if discarded is not None:
        for rel in paths:
            source = target_root / rel
            if not source.is_file():
                continue
            destination = run_dir / discarded / rel
            _make_directory(destination.parent)
            _copy_into_run(source, destination)
            kept.append(rel)
    restoration = restore_from_baseline(baseline, target_root, paths)
    return RevertedEdits(
        restored=restoration.restored,
        removed=restoration.removed,
        discarded=discarded,
        kept=tuple(kept),
    )


def _revert_check_reverted(
    run_dir: Path,
    stage_name: str,
    artifact: str,
    edits: GovernedEdits,
    reverted: RevertedEdits,
    duration_seconds: float | None = None,
) -> None:
    """The refusal event. `duration_seconds` is the whole-suite fallthrough's
    own, so the entry is an observation of the revert-check operation.
    """
    undone = ", ".join(edits.paths)
    where = (
        f", the stage's own versions kept under {reverted.discarded}"
        if reverted.discarded
        else ""
    )
    append_event(
        run_dir,
        f"{stage_name} edits governed by {'; '.join(edits.wordings)} were not "
        f"needed: the suite passes with {undone} reverted, so they were "
        f"reverted in the working tree{where}",
        kind="revert-check-reverted",
        stage=stage_name,
        artifacts=[artifact],
        **_timing(REVERT_CHECK_OPERATION, duration_seconds),
    )


def _revert_check_routed(
    run_dir: Path,
    stage_name: str,
    artifact: str,
    edits: GovernedEdits,
    reverted: RevertedEdits,
) -> None:
    """Say that a confined stage's necessary outside edits were undone.

    Shaped like `_revert_check_reverted` and distinct from it on purpose: a
    reader of the log alone has to be able to see that a confined stage wrote
    outside its confinement, that the tree needed what it wrote, and that the
    work was undone to reach the stage that owns it rather than because it
    was unneeded.
    """
    undone = ", ".join(edits.paths)
    where = (
        f", the stage's own versions kept under {reverted.discarded}"
        if reverted.discarded
        else ""
    )
    append_event(
        run_dir,
        f"{stage_name} edits governed by {'; '.join(edits.routed)} were needed "
        f"— the suite fails with {undone} reverted — but are another stage's "
        f"work, so they were reverted in the working tree{where} and routed "
        f"rather than permitted",
        kind="revert-check-routed",
        stage=stage_name,
        artifacts=[artifact],
    )


def _revert_check_permitted(
    run_dir: Path, stage_name: str, artifact: str, edits: GovernedEdits,
    duration_seconds: float | None = None,
) -> None:
    """The permission event. `duration_seconds` is the whole-suite
    fallthrough's own and is None where the nomination decided it, so a
    permission the selector established leaves no duration record.
    """
    append_event(
        run_dir,
        f"{stage_name} edits governed by {'; '.join(edits.wordings)} permitted: "
        f"the suite fails with {', '.join(edits.paths)} reverted",
        kind="revert-check-permitted",
        stage=stage_name,
        artifacts=[artifact],
        **_timing(REVERT_CHECK_OPERATION, duration_seconds),
    )


# --------------------------------------------------------------------------
# The suite census
#
# The ownership check and the revert check between them make one assumption:
# that every legitimate edit to a stage's validation is forced by a change
# elsewhere. That holds over a workflow whose stages implement a story and
# fails over one whose whole correctness claim is that behaviour is unchanged,
# because there the edit to the validation *is* the work. A workflow for such
# work drops both declarations — and dropping them removes enforcement rather
# than replacing it, leaving no guard at all against the threat that kind of
# work actually carries: not authoring the validation that judges your own
# work, but weakening the validation that already exists.
#
# So a third proxy stands in their place. The target supplies a command that
# prints a JSON object of counter names to integers; the coordinator runs it
# in a clone at the stage's baseline and again in the tree the stage left, and
# refuses the run when a counter present at the baseline is missing afterwards
# or has decreased. The coordinator never learns what a counter means. The
# target chooses the counters and phrases them so that a larger number is a
# stronger suite, which is the whole of what keeps the harness free of any
# knowledge of the target's test framework: no framework summary line is read,
# no framework command is run, and no counter name is interpreted.
#
# The proxy is deterministic, and it is narrow. It assumes weakening shows up
# as a smaller count, so a change that leaves every counter where it is and
# loosens an assertion in place passes. That is stated here, in the census
# result's own schema description, and in the target's census command, rather
# than left for a reader to infer coverage the check does not have.

#: How much of a failing census command's output a refusal carries.
CENSUS_OUTPUT_TAIL = 2000


@dataclass(frozen=True)
class CensusRegression:
    """One counter the baseline carried that the later census did not keep.

    `after` is None when the later census does not carry the counter at all,
    which is its own kind of regression and is reported as one: a target that
    stops counting something has stopped watching it.
    """

    counter: str
    baseline: int
    after: int | None

    def as_record(self) -> dict:
        record: dict = {"counter": self.counter, "baseline": self.baseline}
        if self.after is not None:
            record["after"] = self.after
        return record

    def describe(self) -> str:
        if self.after is None:
            return (
                f"{self.counter} was {self.baseline} at the baseline and the "
                f"later census does not carry it"
            )
        return (
            f"{self.counter} fell from {self.baseline} at the baseline to "
            f"{self.after}"
        )


@dataclass(frozen=True)
class CensusResult:
    """What the suite census did, as it is recorded in the run directory.

    Optional fields are expressed by absence in the written record rather than
    by null, matching the other coordinator-written records: a census that
    could not be taken has no counts and no verdict, only a reason.

    `duration_seconds` is not written into the record, on the terms
    `CleanCloneResult`'s is not: it travels to the completion entry, where the
    cross-run duration log reads it, and is None where no census was taken.
    """

    ran: bool
    command: str
    baseline: dict[str, int] | None = None
    after: dict[str, int] | None = None
    baseline_path: str | None = None
    permitted: bool | None = None
    regressions: tuple[CensusRegression, ...] = ()
    reason: str | None = None
    duration_seconds: float | None = None

    def as_record(self) -> dict:
        record: dict = {"ran": self.ran, "command": self.command}
        optional = {
            "baseline": self.baseline,
            "after": self.after,
            "baseline_path": self.baseline_path,
            "permitted": self.permitted,
            "reason": self.reason,
        }
        record.update({key: value for key, value in optional.items() if value is not None})
        if self.ran:
            record["regressions"] = [item.as_record() for item in self.regressions]
        return record


def census_regressions(
    baseline: dict[str, int], after: dict[str, int]
) -> tuple[CensusRegression, ...]:
    """Compare two censuses over the counters the *baseline* carried.

    Every counter the baseline carries must still be there and must not have
    fallen. A counter the later census reports and the baseline did not is no
    violation and is not looked at, so a target may add a counter without the
    addition reading as one.

    This is the one place the comparison is made, and it reads no counter name:
    the direction is the target's to establish by naming its counters so that
    larger is stronger.
    """
    regressions = []
    for counter, before in sorted(baseline.items()):
        if counter not in after:
            regressions.append(CensusRegression(counter, before, None))
        elif after[counter] < before:
            regressions.append(CensusRegression(counter, before, after[counter]))
    return tuple(regressions)


def census_paths(target_root: Path, baseline: Path, prefixes: list[str]) -> list[str]:
    """The files a census clone restores, from a stage's declared paths.

    The clone builder restores and deletes *files*, because the revert check
    hands it the file paths a stage's own record named. A census declares
    directories instead — the suite is the thing being counted, not one edit
    to it — so the two sides are enumerated here and handed over as one set:
    every file the tree now holds under a declared path, so one the stage
    added is deleted in the clone, and every file the baseline captured under
    it, so one the stage deleted is restored. The union is what makes the
    clone hold the declared paths exactly as the stage first found them.

    A declared path that names a single file rather than a directory works
    unchanged, which is why the capture is asked whether it is a file before
    it is walked as a directory.
    """
    paths: set[str] = set()
    for prefix in prefixes:
        listed = _git(
            target_root,
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            prefix,
        ).stdout
        paths.update(filter(None, listed.split("\0")))
        captured = baseline / prefix
        if captured.is_file():
            paths.add(prefix)
        elif captured.is_dir():
            for path in captured.rglob("*"):
                if path.is_file():
                    paths.add(path.relative_to(baseline).as_posix())
    return sorted(paths)


def _take_census(command: str, cwd: Path, where: str) -> tuple[dict[str, int] | None, str]:
    """Run the target's census command in one place and read what it printed.

    Returns the object and an empty reason, or None and the reason it could
    not be read. Each of the three ways this fails — a non-zero exit, output
    that is not a JSON object, a value that is not an integer — is reported as
    itself, because a refusal saying only that the census failed leaves the
    developer to run the command by hand to find out which.

    A bool is refused along with every other non-integer: `isinstance(True,
    int)` holds, so a bare integer test would read a printed `true` as the
    count 1.
    """
    try:
        result = subprocess.run(
            shlex.split(command), cwd=cwd, capture_output=True, text=True
        )
    except OSError as error:
        return None, f"the census command could not be run {where}: {error}"
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip()[-CENSUS_OUTPUT_TAIL:]
        return None, (
            f"the census command exited {result.returncode} {where}: {tail}"
        )
    try:
        printed = json.loads(result.stdout)
    except ValueError as error:
        return None, (
            f"the census command printed output that is not JSON {where}: {error}"
        )
    if not isinstance(printed, dict):
        return None, (
            f"the census command printed a JSON value that is not an object "
            f"{where}: {result.stdout.strip()[:CENSUS_OUTPUT_TAIL]}"
        )
    for counter, value in sorted(printed.items()):
        if isinstance(value, bool) or not isinstance(value, int):
            return None, (
                f"the census command printed a value that is not an integer "
                f"{where}: {counter} is {json.dumps(value)}"
            )
    return printed, ""


def suite_census_check(
    run_dir: Path,
    target_root: Path,
    config: dict,
    artifact: str,
    paths: list[str],
    baseline: Path | None = None,
    *,
    stage_name: str,
) -> CensusResult:
    """Take the census twice and record both, the command, and the verdict.

    Shaped like the revert check beside it: the baseline comes from the shared
    stage-baseline resolution, the clone is built by the existing clone builder
    with the declared paths restored to what the stage first found, and the
    scratch directory goes whatever the result.

    Three conditions stop it, and none of them permits. A target that
    configures no census command has nothing to take, which is recorded as a
    check that did not run and announced nowhere, because nothing is about to
    take a census's worth of time. A stage that declares the census with no
    baseline captured has nothing to compare against. And a command that fails
    or prints something the coordinator cannot read as an object of names to
    integers is reported as the failure it was rather than read as a pass.

    The announcement is made inside the branch that builds the clone, for the
    reason the revert check's is: a path that runs nothing has nothing to
    announce.
    """
    command = config.get("census_command")
    if not command:
        decided = CensusResult(
            ran=False,
            command="",
            reason=(
                "the target configures no census_command, so there is no "
                "census for the coordinator to take"
            ),
        )
        return _record_census(run_dir, artifact, decided)

    resolved = baseline if baseline is not None and baseline.is_dir() else None
    if resolved is None:
        decided = CensusResult(
            ran=False,
            command=command,
            reason=(
                "no baseline was captured for the stage, so there is no state "
                f"to take the earlier census at: {baseline}"
            ),
        )
        return _record_census(run_dir, artifact, decided)

    _suite_rerun_started(
        run_dir,
        stage_name,
        artifact,
        "in a clone at this stage's baseline and again in the tree as the "
        "stage left it, to compare the suite census",
        cost="this takes a census of the suite twice",
        operation=SUITE_CENSUS_OPERATION,
    )

    # Timed around both censuses, from here to the verdict.
    started = time.monotonic()
    scratch = Path(tempfile.mkdtemp(prefix="l5-suite-census-"))
    try:
        clone = scratch / "clone"
        _build_clone(
            target_root,
            clone,
            revert=census_paths(target_root, resolved, list(paths)),
            baseline=resolved,
        )
        before, reason = _take_census(command, clone, "in a clone at the stage's baseline")
    except (RuntimeError, OSError) as error:
        before, reason = None, (
            f"the clone at the stage's baseline could not be built: {error}"
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    after: dict[str, int] | None = None
    if before is not None:
        after, reason = _take_census(
            command, target_root, "in the tree as the stage left it"
        )

    if before is None or after is None:
        decided = CensusResult(
            ran=False,
            command=command,
            baseline=before,
            baseline_path=str(resolved),
            reason=reason,
        )
        return _record_census(run_dir, artifact, decided)

    regressions = census_regressions(before, after)
    decided = CensusResult(
        ran=True,
        command=command,
        baseline=before,
        after=after,
        baseline_path=str(resolved),
        permitted=not regressions,
        regressions=regressions,
        duration_seconds=_measured(started),
    )
    return _record_census(run_dir, artifact, decided)


def _record_census(run_dir: Path, artifact: str, decided: CensusResult) -> CensusResult:
    _write_text(
        run_dir / artifact,
        json.dumps(decided.as_record(), indent=2) + "\n"
    )
    return decided


def _suite_census_completed(
    run_dir: Path, stage_name: str, artifact: str, census: CensusResult
) -> None:
    """The census's completion event, on the terms `_suite_run_completed`
    states: the census had no completion kind of its own, this one carries the
    verdict in its message and the census's own duration beside the operation
    name, and it decides nothing.
    """
    verdict = "no regression" if census.permitted else "a regression"
    append_event(
        run_dir,
        f"the suite census declared on {stage_name} found {verdict}",
        kind="suite-census-completed",
        stage=stage_name,
        artifacts=[artifact],
        **_timing(SUITE_CENSUS_OPERATION, census.duration_seconds),
    )


#: The pathspec naming the whole repository from its root, whatever directory
#: the listing is run from. A confinement's capture opens with it and then
#: subtracts, because git resolves a set of exclusions against a positive
#: pathspec and answers nothing without one.
_WHOLE_TREE = ":(top)"


def baseline_pathspecs(restrictions: list[StageRestriction]) -> list[str]:
    """The git pathspecs covering everything a stage's restrictions govern.

    One list, so the capture makes one listing and the senses compose rather
    than each getting a listing whose results would be unioned — a union is the
    wrong operation for a confinement, whose whole content is a subtraction.
    A create restriction contributes its prefix; a confinement contributes the
    whole tree once and an exclusion per prefix it names, which is the same set
    its `governs` reports and is why neither is written twice.
    """
    pathspecs: list[str] = []
    for restriction in restrictions:
        if restriction.sense == CREATE_RESTRICTION:
            asked = [restriction.prefix]
        else:
            asked = [_WHOLE_TREE, f":(exclude,top){restriction.prefix}"]
        for pathspec in asked:
            if pathspec not in pathspecs:
                pathspecs.append(pathspec)
    return pathspecs


def stage_baseline_requests(stage: dict) -> dict[str, list[str]]:
    """The baseline captures a stage's declarations between them ask for.

    Two declarations decide against what the stage first found — the revert
    check, over whatever that stage's restrictions govern, and the suite
    census, over the paths it declares. Both name the run-directory directory
    their baseline is kept in. They are collected into one capture per named
    directory, with the union of the pathspecs asked for it, because capturing
    twice would make the second call a re-capture of the first's directory and
    narrow what it may admit for a reason that has nothing to do with the stage
    running again.

    What the revert check asks for is the restriction's own answer rather than
    its prefixes: a create restriction is governed at or beneath each prefix
    and asks for that, while a confinement is governed everywhere *else* and
    asks for the repository minus the prefixes it names. That is what brings
    the baseline with the confinement — a stage confined to one directory has a
    baseline covering the tree it may not freely change, which is the evidence
    a revert needs and the half a create restriction's baseline never had to
    cover.

    It names no stage, no prefix and no directory; all three come off the
    loaded workflow, and a stage carrying neither declaration asks for nothing.
    """
    requests: dict[str, list[str]] = {}
    asked = (
        (stage.get("revert_check"), baseline_pathspecs(restrictions_on(stage))),
        (stage.get("suite_census"), (stage.get("suite_census") or {}).get("paths", [])),
    )
    for declaration, prefixes in asked:
        if not declaration:
            continue
        collected = requests.setdefault(declaration["baseline"], [])
        for prefix in prefixes:
            if prefix not in collected:
                collected.append(prefix)
    return requests


# --------------------------------------------------------------------------
# Whether a documented claim is something the repository could support
# --------------------------------------------------------------------------
#
# An architecture document is tracked and permanent; the run directories,
# logs and requests a stage writes it from are not. So a stage can write a
# factual claim into the repository whose only support is a file local to one
# machine, invisible to whoever judges it, and absent from any clone.
#
# Nothing here reads prose to decide what a factual claim is: that is not
# tractable, and a check that half-works is worse than none. The tractable
# seam is the reference. A claim about another story names it in a fixed
# shape, and whether that story's work is in this repository's history is a
# question git answers. So the whole decision is: text this run added to a
# configured document, naming a story with no completion commit reachable
# from the run's base, in a block that also carries a quantity.
#
# The forward-reference case survives structurally rather than by judgement.
# A document legitimately describes the story currently landing, which is by
# definition unmerged when it is written — but a phrase-shaped forward
# reference ("the next story in this line") carries no story number at all,
# because a story number does not exist until the story is planned, and the
# run's own story id is exempt outright.

#: The shape a claim about another story wears. The reference is the seam the
#: whole check is keyed on, so it is one pattern read in three places: the
#: references a block names, the run's own id being subtracted from them, and
#: the quantity test below, which looks outside the references it removes.
STORY_REFERENCE = re.compile(r"story-\d+")

#: What counts as a quantity: a digit, or one word of the bounded set below.
#: The boundary is stated rather than papered over. Matched: any digit, and
#: any of NUMBER_WORDS — the cardinals two through nineteen, the tens twenty
#: through ninety, hundred, thousand, million and dozen, and the ordinals
#: second through nineteenth plus the -ieth forms — case-insensitively and
#: only as a whole word. Deliberately not matched: `one`, `a`, `an` and
#: `first`, which the set excludes on purpose (see NUMBER_WORDS); a number
#: word inside a longer word, so "often" is not "ten" and "someone" is not
#: "one"; any number word outside the set, so "quadrillion" and "twentieth-
#: century" prose beyond the -ieth forms are quantities this does not see;
#: and anything that would need the text read as language. The set is a
#: bounded vocabulary match, decidable without parsing prose, which is the
#: property the whole check is built on.
QUANTITY = re.compile(r"\d")

#: The bounded set of words that count as a quantity, written as a list so a
#: reader meets the set rather than a regex. `one`, `a`, `an` and `first` are
#: excluded on purpose rather than overlooked: they appear in ordinary prose
#: constantly ("one of the two", "a paragraph", "the first sentence") and
#: carry no enumeration, so admitting them would report almost every added
#: block naming an unmerged story. Everything here enumerates something.
NUMBER_WORDS = (
    # cardinals two through nineteen
    "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
    # the tens
    "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty",
    "ninety",
    # the multipliers, and the informal one
    "hundred", "thousand", "million", "dozen",
    # the matching ordinals, second through nineteenth
    "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth",
    "ninth", "tenth", "eleventh", "twelfth", "thirteenth", "fourteenth",
    "fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth",
    # and the -ieth forms of the tens
    "twentieth", "thirtieth", "fortieth", "fiftieth", "sixtieth",
    "seventieth", "eightieth", "ninetieth",
)

#: NUMBER_WORDS as one case-insensitive alternation, longest token first so
#: "seventeen" claims its own match rather than being read as "seven"
#: followed by "teen". The boundaries are non-letter lookarounds rather than
#: `\b`, so a hyphenated compound reports on the strength of the set alone —
#: "twenty-two" is `twenty` followed by a non-letter — while a number word
#: inside a longer word is not a quantity, because "often" has a letter
#: before "ten" and "someone" has one before "one".
NUMBER_WORD = re.compile(
    r"(?<![A-Za-z])(?:"
    + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
    + r")(?![A-Za-z])",
    re.IGNORECASE,
)


def added_blocks(diff: str) -> list[str]:
    """The contiguous blocks of text a unified diff adds.

    Added lines are grouped into blocks, and a blank added line ends a block
    the way an unchanged line does, so a block is a paragraph of added prose
    rather than a whole hunk. That is the granularity the report is about: a
    reference and a quantity in one paragraph are one claim, while the same
    two in paragraphs a page apart are not.

    Reads a diff and nothing else — no git invocation, no filesystem — so the
    grouping can be exercised against a diff a caller composed.
    """
    blocks: list[str] = []
    current: list[str] = []
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            text = line[1:]
            if text.strip():
                current.append(text)
                continue
        if current:
            blocks.append("\n".join(current))
            current = []
    if current:
        blocks.append("\n".join(current))
    return blocks


def story_references(text: str, story_id: str) -> list[str]:
    """The stories `text` names, sorted, less the run's own.

    The run's own story is exempt outright: its work is by definition
    unmerged while it is landing, so a document describing the story it is
    part of would otherwise be reported on every run.
    """
    return sorted(set(STORY_REFERENCE.findall(text)) - {story_id})


def carries_a_quantity(text: str) -> bool:
    """Whether `text` carries a quantity outside the story references in it.

    A quantity is a digit or one word of the bounded NUMBER_WORDS set: the
    two are alternatives of one decision rather than two decisions, so the
    reference stripping and the block granularity are shared by construction
    and no caller changes.

    The references are removed before looking, because `story-049` is a name
    and the digits in it are part of that name rather than an assertion about
    how many of anything there were.
    """
    stripped = STORY_REFERENCE.sub(" ", text)
    return bool(QUANTITY.search(stripped) or NUMBER_WORD.search(stripped))


@dataclass(frozen=True)
class ClaimSupportResult:
    """What one claim-support check found, as the run directory records it.

    `reports` is absent from the record when the check did not run, and
    `reason` absent when it did, following the optional-by-absence convention
    the other coordinator-written records use: a check that could not run
    reported nothing and cleared nothing, and an empty list would claim it
    had looked.
    """

    ran: bool
    base: str | None = None
    story_id: str | None = None
    documents: tuple[str, ...] = ()
    reports: tuple[dict, ...] = ()
    reason: str | None = None

    def as_record(self) -> dict:
        record: dict = {"ran": self.ran}
        if self.base is not None:
            record["base"] = self.base
        if self.story_id is not None:
            record["story_id"] = self.story_id
        if self.documents:
            record["documents"] = list(self.documents)
        if self.ran:
            record["reports"] = [dict(report) for report in self.reports]
        if self.reason is not None:
            record["reason"] = self.reason
        return record


def unsupported_claims(
    document: str,
    diff: str,
    story_id: str,
    has_merged_work,
) -> list[dict]:
    """The added blocks of one document's diff that assert what nothing checks.

    One report per block naming a story with no merged work and carrying a
    quantity. `has_merged_work` is the merged decision, passed in rather than
    made here, so the question "has this story's work landed" has one answer
    in the coordinator rather than a second spelling of it.

    No branch reads what a block *says* beyond the references in it and
    whether a quantity — a digit or a word of the bounded NUMBER_WORDS set —
    appears outside them, so varying a reported figure — to another wrong
    value or to the right one — cannot change what is reported.
    """
    reports = []
    for block in added_blocks(diff):
        referenced = story_references(block, story_id)
        if not referenced:
            continue
        unmerged = [ref for ref in referenced if not has_merged_work(ref)]
        if not unmerged:
            continue
        if not carries_a_quantity(block):
            continue
        reports.append(
            {"document": document, "stories": unmerged, "text": block}
        )
    return reports


def claim_support_check(
    run_dir: Path,
    target_root: Path,
    config: dict,
    artifact: str,
    base: str,
    story_id: str,
    *,
    branch: str = "HEAD",
) -> ClaimSupportResult:
    """Report the added claims about another story that nothing tracked can hold.

    Scans the text this run added to each of the target's configured
    architecture documents, against the commit the story branch was cut from
    — the merge base of the run's resolved base and `branch`, established by
    `story_cut_point` as every reading of what a story added is — and never
    against the base's current tip, so a paragraph the base amended after the
    cut that the story never touched is not read as text this run added. The
    merged
    question is put to `completion_commits`, the same reader the finished-branch
    pre-flight uses, so what counts as a story's merged work is one fact.

    It routes nothing and escalates nothing: the record is written, injected
    into the verifier, and read by the stage whose job is judging.

    Three conditions stop it, and each is recorded as a check that could not
    run *with the reason* rather than as a check that found nothing — a target
    configuring no architecture documents must not read as a document whose
    added claims are all supportable.
    """
    documents = tuple(config.get("architecture_docs", []) or ())
    if not documents:
        return _record_claim_support(
            run_dir,
            artifact,
            ClaimSupportResult(
                ran=False,
                story_id=story_id,
                reason=(
                    "the target configures no architecture documents, so there "
                    "is nothing to scan; this is not a document whose added "
                    "claims are all supportable"
                ),
            ),
        )

    if _git(target_root, "rev-parse", "--verify", base).returncode != 0:
        return _record_claim_support(
            run_dir,
            artifact,
            ClaimSupportResult(
                ran=False,
                story_id=story_id,
                documents=documents,
                reason=(
                    f"the run's base '{base}' does not resolve, so there is no "
                    f"horizon to ask what this run added or what has merged"
                ),
            ),
        )

    cut = story_cut_point(target_root, base, branch)
    if not cut.commit:
        return _record_claim_support(
            run_dir,
            artifact,
            ClaimSupportResult(
                ran=False,
                base=base,
                story_id=story_id,
                documents=documents,
                reason=cut.reason,
            ),
        )

    merged: dict[str, bool] = {}

    def has_merged_work(story: str) -> bool:
        if story not in merged:
            merged[story] = bool(completion_commits(target_root, base, story))
        return merged[story]

    reports: list[dict] = []
    for document in documents:
        diff = _git(target_root, "diff", cut.commit, "--", document)
        if diff.returncode != 0:
            return _record_claim_support(
                run_dir,
                artifact,
                ClaimSupportResult(
                    ran=False,
                    base=base,
                    story_id=story_id,
                    documents=documents,
                    reason=(
                        f"the text this run added to {document} could not be "
                        f"read: git diff against {cut.commit}, the commit the "
                        f"story branch was cut from, failed: "
                        f"{diff.stderr.strip()}"
                    ),
                ),
            )
        reports.extend(
            unsupported_claims(document, diff.stdout, story_id, has_merged_work)
        )

    return _record_claim_support(
        run_dir,
        artifact,
        ClaimSupportResult(
            ran=True,
            base=base,
            story_id=story_id,
            documents=documents,
            reports=tuple(reports),
        ),
    )


def _record_claim_support(
    run_dir: Path, artifact: str, result: ClaimSupportResult
) -> ClaimSupportResult:
    _write_text(
        run_dir / artifact,
        json.dumps(result.as_record(), indent=2) + "\n"
    )
    return result


def _claim_support_recorded(
    run_dir: Path, stage_name: str, artifact: str, result: ClaimSupportResult
) -> None:
    """Say what the check found. Nothing routes on it.

    Its own event kind rather than the generic `note`, because a note is the
    kind an existing reader uses to *find* the stale-base note and to assert
    its absence; sharing it would make that reader report this instead. The
    kind says only that the check ran and what it saw — the coordinator
    computes the fact and the verifier decides what to do with it, so no
    route, no retry and no escalation hangs off this line.
    """
    if not result.ran:
        message = (
            f"claim support check on {stage_name}'s documents did not run: "
            f"{result.reason}"
        )
    elif result.reports:
        listed = "; ".join(
            f"{report['document']} names {', '.join(report['stories'])}"
            for report in result.reports
        )
        message = (
            f"claim support check on {stage_name}'s documents reports "
            f"{len(result.reports)} added claim(s) nothing tracked can "
            f"support: {listed}"
        )
    else:
        message = (
            f"claim support check on {stage_name}'s documents reports nothing"
        )
    append_event(
        run_dir,
        message,
        kind="claim-support-checked",
        stage=stage_name,
        artifacts=[artifact],
    )


# --------------------------------------------------------------------------
# The self-route
#
# Mechanical failures route differently from verdicts. There is no defect to
# categorize and no other stage to send the work to, so the failed stage runs
# again: a self-route. A stage that failed to produce something may plausibly
# produce it next time. That is exactly the reasoning that does not apply to a
# boundary violation, where retrying the same instructions would produce the
# same violation again, so boundary violations still escalate — as do schema
# violations, stage output ownership, the revert check's no-verdict escalation
# and the clean-clone check's two. The revert check's *refusal* is not on that
# list and never was a boundary violation of this kind: it is a verdict the
# check has already proved harmless, so the edits are undone and the run
# carries on rather than being routed anywhere.
#
# The global ceiling survives the exception, because a self-route cannot
# alternate: when it succeeds the workflow advances, and the only way it
# repeats is by failing again in the same place. A self-route therefore spends
# neither retry_count nor max_retries and reads neither; it archives nothing
# under attempts/attempt-N/, appends nothing to retry-history.json, and does
# not move the attempt number in any rendered prompt filename.
#
# A self-routed stage has no agent-authored guidance — no verifier looked at
# the work — so the coordinator states why the stage is re-running itself,
# naming the output that was missing or stale. It writes that statement as an
# artifact on disk as well as injecting it, so a run directory can say why a
# stage ran twice. A routable failure without injected evidence replays the
# conditions that produced it.
# --------------------------------------------------------------------------

#: The three mechanical failures. Each is a fact about what the stage did not
#: produce rather than a judgement about the work, which is what makes running
#: the stage again a plausible answer to all three.
AGENT_PROCESS_FAILED = "agent-process-failed"
MISSING_REQUIRED_ARTIFACTS = "missing-required-artifacts"
STALE_REQUIRED_ARTIFACTS = "stale-required-artifacts"

#: The stage changed a repository file its own changed-files record does not
#: name. Like the two artifact causes it is a fact about what the stage did
#: not write down rather than a judgement about what it did, and the only
#: stage that may amend a record is the stage that wrote it — so the omission
#: re-enters that stage rather than being repaired anywhere else.
INCOMPLETE_CHANGED_FILES = "incomplete-changed-files"

#: The verification a correction pass returned to left a repair that pass
#: postponed unanswered: it neither asked for the repair again nor declined it
#: by name. A fact about the verdict's record rather than a judgement about
#: the work, decided by the slugs its entries name, so it is classified with
#: the record-keeping causes. It is sent back once and never escalates: a
#: repair still unanswered after that, or with no re-run left, is treated as
#: declined without a reason.
UNANSWERED_POSTPONED_REPAIRS = "unanswered-postponed-repairs"

#: Every cause a self-route can be taken for. Declared so the classification
#: below is held *total* against it rather than against a list written at a
#: call site or in a test: a cause added later and left unclassified is a
#: cause on neither side of the split, which is a question the suite can ask
#: and answer.
SELF_ROUTE_FAILURES = (
    AGENT_PROCESS_FAILED,
    MISSING_REQUIRED_ARTIFACTS,
    STALE_REQUIRED_ARTIFACTS,
    DEFECTIVE_RETRY_GUIDANCE,
    INCOMPLETE_CHANGED_FILES,
    UNANSWERED_POSTPONED_REPAIRS,
)

#: The bookkeeping subset: the stage did the work and did not record it, or
#: recorded it somewhere the freshness check reads as a previous attempt's, or
#: recorded it incompletely — and, for the verifier, a verdict that did not
#: record its answer to a repair a correction pass postponed, which the stage
#: is sent back once to write down. Nothing about the work is in question in any of
#: the three, which is what makes spending a budget of its own the right price
#: for them. The incomplete record is the sharpest instance of the fact the
#: other two state: the tree already holds the change and the account of it is
#: what is missing.
#:
#: agent-process-failed is deliberately not here. A process that exited
#: without completing produced no account of what it did, so what is missing
#: is not the bookkeeping but the whole turn: nobody can say whether the work
#: was done, and re-entering it is not a correction pass over a known-good
#: tree. defective-retry-guidance is not here for the plainer reason that it
#: is a fact about the judgement of the work rather than about the record of
#: it.
BOOKKEEPING_SELF_ROUTE_FAILURES = (
    MISSING_REQUIRED_ARTIFACTS,
    STALE_REQUIRED_ARTIFACTS,
    INCOMPLETE_CHANGED_FILES,
    UNANSWERED_POSTPONED_REPAIRS,
)

#: The declaration each budget is read off, and the name a stop is reported
#: under. Written once so the key the workflow declares, the key the
#: pre-flight refuses on and the name the escalation reason carries are one
#: string rather than three that agree today.
SELF_ROUTE_BUDGET_KEY = "max_self_routes"
BOOKKEEPING_SELF_ROUTE_BUDGET_KEY = "max_bookkeeping_self_routes"


def self_route_result_file(
    stage_name: str, attempt: int, try_number: int | str
) -> str:
    """Where one self-route's evidence is written, keyed so none overwrites another.

    The stage, the attempt and the try together, because a stage can self-route
    more than once within one attempt and more than one stage can self-route in
    one run. The try number is the self-route count the state carries, which is
    the same number the re-run prompt's filename uses, so the two agree by
    construction rather than by two derivations that match today.

    A caller may pass `"*"` for the try number to build the glob that finds
    every such name already written for one stage and attempt. That is why the
    number is not an int alone: the discovery and the writing then share one
    spelling of the name rather than two that agree today.
    """
    return f"self-route-{stage_name}-attempt-{attempt}-try-{try_number}.json"


def retained_suite_result_file(
    artifact: str, stage_name: str, attempt: int, try_number: int | str
) -> str:
    """Where one suite run's result is kept, keyed so no later run overwrites it.

    The declared artifact's stem, then the stage, the attempt and the try, in
    the shape `self_route_result_file` and `prompt_file` already establish. The
    stem is stripped the way `suite_output_file` strips it, so the artifact name
    is the workflow's and nothing here spells one. The retained output filename
    comes from passing this name to `suite_output_file`, so the output is
    derived from the result rather than shaped a second time.

    The try number is the self-route count the state carries — the same number
    the prompt file for the invocation this run judges is keyed by — so the
    prompt a stage was given and the suite run judging that turn share a key
    rather than two derivations that happen to agree.

    A caller may pass `"*"` for the attempt or the try to build the glob over
    what is already written, so discovery and writing share one spelling.
    """
    stem = artifact[: -len(".json")] if artifact.endswith(".json") else artifact
    return f"{stem}-{stage_name}-attempt-{attempt}-try-{try_number}.json"


def prompt_file(stage_name: str, attempt: int, try_number: int | str = 0) -> str:
    """Where one invocation's rendered prompt is written.

    The one place the prompt filename is shaped. A first invocation writes the
    name it has always written, with no try suffix; a self-route adds the
    suffix, keyed by the same count self_route_result_file uses, so a re-run
    does not write over the prompt the failed invocation was actually given.
    As there, `"*"` builds the glob over what is already written.
    """
    suffix = f"-try-{try_number}" if try_number else ""
    return f"prompt-{stage_name}-attempt-{attempt}{suffix}.md"


def self_route_artifacts(run_dir: Path, stages: list[dict], attempt: int) -> list[str]:
    """The self-route evidence and try-suffixed prompts one attempt left behind.

    Read off the run directory rather than derived, because a self-route's
    names are keyed by a count that is live state: by the time a resume asks,
    the count has been zeroed and nothing records how high it reached. The two
    globs come from the same functions that write the names, with the try
    number wildcarded, so what is found cannot drift from what was written, and
    the stage names come off the loaded workflow as everywhere else.
    """
    names: list[str] = []
    for stage in stages:
        for pattern in (
            self_route_result_file(stage["name"], attempt, "*"),
            prompt_file(stage["name"], attempt, "*"),
        ):
            names.extend(sorted(path.name for path in run_dir.glob(pattern)))
    return names


def self_route_statement(
    failure: str,
    artifacts: list[str],
    entries: list[str] | None = None,
    *,
    named: list[str] | None = None,
) -> str:
    """What the coordinator tells a stage it is re-running, in its own words.

    Nothing here is an agent's judgement and the text says so. The failed
    process gets a statement of its own deliberately: there is no output to
    name, because the invocation did not reach the point of declaring what it
    had done, and what the stage most needs to know is that the tree already
    holds whatever that invocation wrote before it exited.

    The defective-guidance statement names, verbatim, each entry the
    verdict's blocking issues fall under — `named` — and still carries every
    entry in force — `entries` — so the re-running verifier can account for
    them again; it says what each answer does to the route. It says that
    rewriting the guidance does not by itself change how this verdict routes,
    because the coordinator compares the verdict with the guidance in force it
    recorded rather than with guidance written for the next attempt. The
    incomplete-record statement carries its omitted paths through `entries`
    and on the same terms.

    Every cause reaches its text by its own condition and none by falling off
    the end, so a cause added to SELF_ROUTE_FAILURES later has to be given
    words rather than silently inheriting another cause's. An unknown cause
    raises, which is the loud failure this repository prefers to a degraded
    one.
    """
    named_artifacts = ", ".join(artifacts)
    if failure == DEFECTIVE_RETRY_GUIDANCE:
        listed = "; ".join(entries or [])
        under = "; ".join(named or [])
        return (
            f"Your verdict reported every entry of the retry guidance in "
            f"force met, failed the work anyway, and placed its blocking "
            f"issues under these entries of it: {under}. A blocking issue "
            f"under an entry reported met says the guidance sanctioned the "
            f"outcome being failed, and guidance may not sanction the outcome "
            f"it fails. Every entry in force, which your guidance_outcomes "
            f"accounts for again: {listed}. This is the coordinator's own "
            f"statement, not an agent's, and no verifier judged it — it is "
            f"computed from the guidance in force and the verdict you wrote, "
            f"by comparing strings alone. The artifacts it is between are "
            f"{named_artifacts}. What each answer does to the route: an entry "
            f"whose condition did not hold is reported unmet, saying why, and "
            f"routes an ordinary retry; problems that are new — introduced "
            f"while carrying out an entry in a place or respect it did not "
            f"address, drift the retry's changes caused, or noticed for the "
            f"first time — name no entry, and where no blocking issue names "
            f"one the verdict routes as an ordinary failure that spends a "
            f"retry; a failure that does fall under an entry reported met, and "
            f"stays there, ends the run when this stage has no re-run left. "
            f"Rewriting the guidance does not by itself change how this "
            f"verdict routes: the coordinator compares it with the guidance in "
            f"force it recorded, never with guidance written for the next "
            f"attempt. A failed verdict recommending a retry writes the next "
            f"attempt's guidance in this invocation, because a retry carries "
            f"only the guidance the invocation that routed it wrote, and none "
            f"where it wrote none. No retry has been spent and no attempt "
            f"archived; this is the same attempt, running the verification "
            f"again."
        )
    if failure == AGENT_PROCESS_FAILED:
        return (
            "The previous invocation of this stage exited without completing, "
            "so there is no output to name: it did not reach the point of "
            "declaring what it had done. This is not a judgement about the "
            "work — no verifier saw it. The working tree already holds "
            "whatever that invocation wrote before it exited, so read what is "
            "there before repeating it."
        )
    if failure == MISSING_REQUIRED_ARTIFACTS:
        return (
            f"The previous invocation of this stage ended without writing "
            f"required output it declared: {named_artifacts}. This is not a judgement "
            f"about the work — no verifier saw it. Produce the named output "
            f"this time."
        )
    if failure == STALE_REQUIRED_ARTIFACTS:
        return (
            f"The previous invocation of this stage left required output "
            f"unwritten: {named_artifacts}. What sits at the run directory root under "
            f"those names is a previous attempt's, not that invocation's. "
            f"This is not a judgement about the work — no verifier saw it. "
            f"Write the named output afresh this time."
        )
    if failure == INCOMPLETE_CHANGED_FILES:
        listed = "; ".join(entries or [])
        return (
            f"You changed repository files your changed-files record does not "
            f"name. The record is {named_artifacts}, and the paths missing from it are: "
            f"{listed}. This is not a judgement about the work — no verifier "
            f"saw it, and it is not an assertion by any agent: the coordinator "
            f"took a signature of the tree before your turn began and compared "
            f"it after, subtracting the repository-wide blocked paths and "
            f"whatever git excludes as ignored. Your record is the only "
            f"account of what you touched, and every check that decides "
            f"whether an edit was permitted reads it, so a path missing from "
            f"it is a path nothing can adjudicate. Amend your own record so it "
            f"names every path above, in the group that describes what you did "
            f"to it; no other stage may write it for you. The signature is not "
            f"re-taken, so an omission left uncorrected is reported again. No "
            f"retry has been spent and no attempt archived; this is the same "
            f"attempt, running again."
        )
    if failure == UNANSWERED_POSTPONED_REPAIRS:
        listed = "; ".join(entries or [])
        return (
            f"The correction pass this verification returned from postponed "
            f"repairs to it, and your verdict answered none of these: "
            f"{listed}. Each postponed repair must be answered on this "
            f"verification — asked for again in an entry naming it, or "
            f"declined by name in declined_findings with the reason. This is "
            f"the coordinator's own statement, not an agent's: it compared the "
            f"slugs the postponed repairs name with the slugs your entries and "
            f"declined findings name, and read nothing as language. You are "
            f"sent back once. A repair still unanswered after this is treated "
            f"as declined without a reason and is filed at the run's "
            f"completion rather than fixed here. The artifacts it is between "
            f"are {named_artifacts}. No retry has been spent and no attempt archived; "
            f"this is the same attempt, running the verification again."
        )
    raise ValueError(f"no self-route statement for failure {failure!r}")


@dataclass(frozen=True)
class SelfRouteDecision:
    """What one mechanical failure decided: run the stage again, or escalate.

    `reason` is the escalation reason when the stage did not self-route, and it
    names the mechanical failure in the words that site already used. When the
    budget was declared and is spent it names the exhausted budget too, so a
    developer reading the escalation learns both what failed and why the stage
    stopped trying.
    """

    taken: bool
    reason: str


def self_route(
    run_dir: Path,
    state: RunState,
    stage: dict,
    *,
    failure: str,
    reason: str,
    artifacts: list[str],
    attempt: int,
    entries: list[str] | None = None,
    named: list[str] | None = None,
) -> SelfRouteDecision:
    """Decide one self-routing failure, and record it when the stage runs again.

    The one decision behind every self-routing failure site, for whichever of
    the causes SELF_ROUTE_FAILURES declares the site met, so the sites share
    a rule rather than repeating it per site. A stage that declares no budget escalates
    with exactly the reason its site would escalate with if self-routing did
    not exist, which is what made landing this change nothing until a
    workflow opted in.

    `entries` and `named` are handed to self_route_statement unchanged; only
    the defective-guidance statement reads `named`.

    Two budgets are spent rather than one, and which of them a failure spends
    is decided by the declared classification above rather than by a condition
    written here. A stage declaring a bookkeeping budget spends it on the
    bookkeeping causes and spends max_self_routes on the rest; a stage
    declaring none spends max_self_routes on everything, which is what the
    stage did before the split and is why landing it is nothing until a
    definition opts in.

    When there is budget left the count is incremented, the coordinator's own
    evidence is written under a name keyed by stage, attempt and try, one
    `self-routed` event is appended, and the state is saved so a crash mid-stage
    leaves a count a reader can trust. The budget comes off the loaded stage
    dict exactly as may_not_create and clean_clone do; no stage name and no
    budget value is written here.
    """
    name = stage["name"]
    budget = stage.get(SELF_ROUTE_BUDGET_KEY, 0)
    bookkeeping_budget = stage.get(BOOKKEEPING_SELF_ROUTE_BUDGET_KEY)
    # An absent bookkeeping budget means *unsplit*, not zero: the stage has
    # not opted in, so every cause spends max_self_routes and is reported the
    # way it was reported before the split existed. Only a stage that declares
    # one has its bookkeeping causes taken out of the failure budget.
    bookkeeping = (
        bookkeeping_budget is not None
        and failure in BOOKKEEPING_SELF_ROUTE_FAILURES
    )
    if bookkeeping:
        spent, governing = state.bookkeeping_self_route_count, bookkeeping_budget
        governing_key = BOOKKEEPING_SELF_ROUTE_BUDGET_KEY
    else:
        # The failure budget is spent by the re-entries that were not
        # bookkeeping, which is the difference between the total and the
        # subset — so a stage re-entered for a forgotten file reaches a later
        # suite failure with the failure budget it would have had.
        spent = state.self_route_count - state.bookkeeping_self_route_count
        governing, governing_key = budget, SELF_ROUTE_BUDGET_KEY
    if spent >= governing:
        if governing:
            # An unsplit stage's escalation is worded exactly as it was, so
            # landing the split changes nothing until a definition opts in. A
            # split one names the budget that stopped it, so a bookkeeping
            # exhaustion and a failure exhaustion do not read as one stop.
            named_budget = (
                "self-route"
                if bookkeeping_budget is None
                else governing_key
            )
            return SelfRouteDecision(
                False,
                f"{reason}; {name} has exhausted its {named_budget} budget of "
                f"{governing}",
            )
        return SelfRouteDecision(False, reason)

    # The total is incremented for every cause, so the try number stays the
    # count of this stage entry's re-entries and every self-route record and
    # re-run prompt keyed by it is written and discovered exactly as it is.
    state.self_route_count += 1
    if bookkeeping:
        state.bookkeeping_self_route_count += 1
        spent = state.bookkeeping_self_route_count
    else:
        spent = state.self_route_count - state.bookkeeping_self_route_count
    record: dict = {
        "stage": name,
        "attempt": attempt,
        "try": state.self_route_count,
        "failure": failure,
        "reason": reason,
        "statement": self_route_statement(
            failure, artifacts, entries, named=named
        ),
    }
    # Optional by absence, as clean-clone-result and execution-history already
    # are: a failed process names no artifact, and null would claim it named
    # none rather than that naming one does not apply.
    if artifacts:
        record["artifacts"] = list(artifacts)
    _write_text(
        run_dir / self_route_result_file(name, attempt, state.self_route_count),
        json.dumps(record, indent=2) + "\n"
    )
    # The same rule the escalation reason follows: an unsplit stage's event
    # reads as it always did, and a split one says which budget it spent.
    spend = (
        f"self-route {state.self_route_count} of {budget}"
        if bookkeeping_budget is None
        else f"{governing_key} {spent} of {governing}"
    )
    append_event(
        run_dir,
        f"self-routed: {name} runs again in place ({reason}); {spend}",
        kind="self-routed",
        stage=name,
        # A self-route names its own stage: there is no other destination, and
        # recording it keeps the route reconstructable from the history alone.
        retry_stage=name,
        retry_reason=reason,
    )
    save_state(run_dir, state)
    return SelfRouteDecision(True, reason)


# --------------------------------------------------------------------------
# A minor, correct finding has somewhere to go
#
# A verifier that notices something real but too small to fail a run used to
# record it in `unverified`, where nothing read it: no routing decision touched
# it, no stage received it, and the observation shipped uncorrected. A verdict
# may now carry `correctable_findings` instead — findings the verifier judges
# correct, mechanically fixable, and a correction to words rather than to
# behaviour — and on a passing verdict the workflow re-enters at the stage the
# correction-pass declaration names and runs through to verification again.
#
# The entry stage is declared rather than derived from a finding's category,
# and the clean-clone check now runs after the pass rather than before it. Both
# are story-067's, and the reasoning for each sits where the behaviour is: the
# declaration at `correction_destination`, the ordering at the verifier branch
# that reads the two blocks.
#
# That is a retry's shape minus everything a retry spends: no retry_count, no
# attempts/attempt-N/ archive, no retry-history.json entry, and the verdict
# that routed it is unchanged. The budget is declared in the workflow the way
# clean_clone is, so removing the key disables the whole mechanism with no
# change here, and nothing below writes a stage name or a category: both come
# off the loaded definition, as every other route does.


def _is_a_pass_budget(value) -> bool:
    """Whether a declared pass budget is a value a budget can take.

    A non-negative integer, and not a bool: `isinstance(True, int)` holds, so a
    bare integer test would accept a declaration of `true` as an allowance of
    one. Sitting beside `_is_a_ceiling`, which asks the same kind of question
    of a money ceiling, and written once because three readers ask it — the two
    pre-flights that refuse a declaration carrying no usable budget, and
    `pass_budget`, which answers zero for one. Two spellings of it would be two
    spellings that can disagree about what a run may be started under, and the
    disagreement would show up as a run refused for a budget another reader was
    happy with, or worse, one admitted for a budget nothing can spend. What it
    does *not* decide is whether zero is acceptable: that differs between the
    two passes, so each check says so for itself.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def pass_budget(declaration: dict) -> int:
    """How many passes of one kind a run may take, off that pass's declaration.

    The one reading, and the reason it is one is that the coordinator asks the
    same question in three places — the correction block, the repair block, and
    `abandoned_routed_slugs`, which says what a spent allowance leaves behind.
    Two readings of one declaration are two readings that can come to disagree
    about what an absent or unusable value means, and the disagreement is
    invisible: a block indexing the key raises where a predicate defaulting it
    to zero reads every finding as abandoned, so the same run would crash and
    record an abandonment for findings nothing ever refused a pass for.

    A declaration carrying no usable count answers zero, which every reader
    then reads as an allowance with nothing left: no pass is routed for it and
    the findings it named are recorded as abandoned, so nothing goes silently
    nowhere. **A run under a definition declaring either pass once reaches
    here with no such declaration**, because both pre-flights refuse one before
    any run state is created — `correction_pass_problems` and
    `repair_pass_problems`, each naming the value — so the zero this answers
    for an unusable count is what a caller outside a run gets rather than what
    a run is decided by. Declaring one pass twice is out of contract for the
    older reason `correction_pass_declaration` records, and is the one shape
    that could still reach here. What counts as a budget at all is
    `_is_a_pass_budget`, the one predicate the two pre-flights are decided by
    too, so this and they cannot come to disagree about what is unusable.
    A *declared* zero is a different thing and is answered as itself: the
    correction pass admits it as the switch that routes no pass, and the repair
    pass's pre-flight refuses it, each for the reason its own check records.
    """
    budget = declaration.get("budget")
    return budget if _is_a_pass_budget(budget) else 0


def pass_allowance_spent(declaration: dict, findings, count: int) -> bool:
    """Whether the pass this declaration names has no allowance left to run
    for `findings`.

    The one predicate behind both pass blocks and behind the record of what a
    spent allowance abandoned, for `pass_budget`'s reason: what makes an
    allowance spent is one rule rather than one per reader. A declaration
    naming no result artifact and a verdict naming no finding of that kind are
    each a pass there is nothing to run, so neither is spent — the mechanism is
    switched off by the declaration's absence, and a verdict asking for nothing
    meets no allowance.
    """
    if not declaration.get("result") or not findings:
        return False
    return count >= pass_budget(declaration)


def correction_pass_declaration(stages: list[dict]) -> dict:
    """The workflow's correction-pass declaration, wherever a stage carries it.

    Read off the loaded definition rather than looked up by stage name, so a
    workflow that declares the pass on a different stage is found here and one
    that declares it nowhere disables the mechanism entirely. The first
    declaration wins; a definition carrying two would be declaring one
    mechanism twice.
    """
    for stage in stages:
        declaration = stage.get("correction_pass")
        if declaration:
            return declaration
    return {}


def correction_pass_result_file(artifact: str, number: int) -> str:
    """Where one correction pass's record is written, keyed so none overwrites another.

    The declared artifact name carries the pass number before its extension.
    The budget is one pass per run today, so no run reaches a second name; the
    key exists because the alternative is a name that silently becomes wrong
    the moment a workflow declares a larger budget, which is the failure the
    self-route records already key against.
    """
    stem, dot, extension = artifact.rpartition(".")
    if not dot:
        return f"{artifact}-{number}"
    return f"{stem}-{number}{dot}{extension}"


#: The key a correction record carries the repairable findings it deferred
#: under, when the routing verdict carried both kinds.
DEFERRED_REPAIRABLE_FINDINGS = "deferred_repairable_findings"

#: The key a repair record carries saying whether a clean-clone check ran on
#: the verdict that routed it.
CLEAN_CLONE_CHECKED = "clean_clone_checked"


@dataclass(frozen=True)
class PassRecord:
    """One pass record read back off the run directory: its parsed content
    and the text it was read from, so a reader that injects it renders what
    the file holds rather than a re-serialisation of it.
    """

    parsed: dict
    text: str


def _pass_record(run_dir: Path, artifact: str, number: int) -> PassRecord:
    """Read pass record `number` of the declared artifact, or raise.

    Called only where the state says that pass was taken, so a record that
    is absent or unreadable then is a run whose evidence and whose state
    disagree, and the harness fails loudly on that rather than silently
    granting nothing and rendering nothing.
    """
    record = run_dir / correction_pass_result_file(artifact, number)
    try:
        text = record.read_text(encoding="utf-8")
        parsed = json.loads(text)
    except (OSError, ValueError) as error:
        raise RuntimeError(
            f"the state records pass {number} of {artifact}, but its record "
            f"{record.name} could not be read: {error}"
        ) from error
    if not isinstance(parsed, dict):
        raise RuntimeError(
            f"the state records pass {number} of {artifact}, but its record "
            f"{record.name} is not a JSON object"
        )
    return PassRecord(parsed, text)


#: The key a pass record carries the entry that wrote it under.
PASS_RECORD_ENTRY = "entry"
#: The key a pass record carries the verification iteration whose verdict
#: routed it under, counted within the entry that wrote it.
PASS_RECORD_ROUTED_BY = "routed_by"


#: The keys of the note of a fix to start, `RunState.fix_to_start`.
FIX_STAGE = "stage"
FIX_ENTRY = "entry"
FIX_ATTEMPT = "attempt"
FIX_ARTIFACT = "artifact"
FIX_FINDINGS = "findings"
FIX_PASS_KIND = "pass_kind"


def note_fix_to_start(
    run_dir: Path, state: RunState, stage_name: str, *, artifact: str,
    attempt: int, findings, pass_kind: str = "",
) -> None:
    """Note, on the state and with a save, the fixes a routed pass or retry
    carries, to be recorded as started once `stage_name` passes the run
    ceiling check. Beside the stage, the attempt and the findings it carries
    the entry whose verdict asked for them, so the start is recorded against
    that entry's accounting wherever a resume has since moved it.
    """
    state.fix_to_start = {
        FIX_STAGE: stage_name,
        FIX_ENTRY: state.resume_count,
        FIX_ATTEMPT: attempt,
        FIX_ARTIFACT: artifact,
        FIX_FINDINGS: list(findings or ()),
    }
    if pass_kind:
        state.fix_to_start[FIX_PASS_KIND] = pass_kind
    save_state(run_dir, state)


def fix_to_start_arguments(state: RunState) -> dict:
    """The keywords `story_inspection.record_started_fixes` is called with for
    the note the state carries: the inspection artifact, the attempt and the
    entry whose verdict named the fixes, the entry now running, and the
    entries that carry them.
    """
    note = state.fix_to_start
    return dict(
        artifact=note.get(FIX_ARTIFACT, ""),
        attempt=note.get(FIX_ATTEMPT, 0),
        findings=note.get(FIX_FINDINGS) or [],
        entry=note.get(FIX_ENTRY, state.resume_count),
        current_entry=state.resume_count,
    )


def pass_record_entry(record: dict) -> int:
    """The entry that wrote a pass record; the first entry for one that says
    nothing, which is every record written before the field existed.
    """
    entry = record.get(PASS_RECORD_ENTRY)
    return entry if isinstance(entry, int) and not isinstance(entry, bool) else 0


def _carried_into_this_entry(record: dict, state: RunState) -> bool:
    """Whether the latest re-entry decided this record carries into it."""
    for decision in state.pass_carry or ():
        if not isinstance(decision, dict) or not decision.get("carries"):
            continue
        if (
            decision.get("into") == state.resume_count
            and decision.get("entry") == pass_record_entry(record)
            and decision.get("pass") == record.get("pass")
            and decision.get("correction_pass_count")
            == record.get("correction_pass_count")
            and decision.get("repair_pass_count")
            == record.get("repair_pass_count")
        ):
            return True
    return False


def pass_record_is_live(record: dict, state: RunState, attempt: int) -> bool:
    """Whether a pass record still applies to the stage now running.

    One predicate decides it for both kinds of record, and every reader of a
    live record takes it: the grants, both prompt injections, the rejections
    a verdict is matched against, the story-code check and its roll-back, the
    postponed repairs and the entries carried into the checking stage's own
    findings. Both pass counts the record recorded must equal the state's, so
    a pass's permission ends when another pass routes — a correction grant
    does not linger into a repair pass's re-entry of the same stage, and the
    reverse. And the record must be in force for the attempt now running:
    the attempt it records, in the entry that wrote it, or the first attempt
    of an entry the latest re-entry decided it carries into. So a retry ends
    it, and so does a resume unless that resume carried it; a record written
    before entries were recorded is read as the first entry's. A record
    carrying no counts, which no coordinator since this predicate existed
    writes, is not live.
    """
    if (
        record.get("correction_pass_count") != state.correction_pass_count
        or record.get("repair_pass_count") != state.repair_pass_count
    ):
        return False
    if pass_record_entry(record) == state.resume_count:
        return record.get("attempt") == attempt
    return attempt == 1 and _carried_into_this_entry(record, state)


def _live_pass_record(
    run_dir: Path, declared: str | None, number: int, state: RunState, attempt: int
) -> PassRecord | None:
    """The pass record read through `_pass_record` when it is live, else None.

    None when the run has taken no pass of this kind or the workflow declares
    none — nothing is owed then — and when the record exists but no longer
    applies. A record the state says exists and that cannot be read raises.
    """
    if not number or not declared:
        return None
    record = _pass_record(run_dir, declared, number)
    if not pass_record_is_live(record.parsed, state, attempt):
        return None
    return record


def correction_pass_grants(
    run_dir: Path, stages: list[dict], state: RunState, stage_name: str, attempt: int
) -> list[str]:
    """The files this pass's findings grant one stage to change for one pass.

    A correctable finding names a `path`, and naming it is the grant: at the
    stage the pass enters, the exempt list the ownership and revert checks read
    gains that path, so a finding grants its stage the one file it names for
    this pass. The record is read off the run directory rather than passed in
    memory, exactly as the prompt injection of the same record is, so what the
    checks exempt and what the prompt reports are one thing.

    The grant is bounded to the stage and to the record being live, decided
    by `pass_record_is_live`: a documenter re-entered by a later retry runs at
    a later attempt, and one re-entered by a repair pass runs under a moved
    repair count, so the grant is inherited by neither; a resume ends it too,
    unless the resume carried the pass because no verification had judged
    its work, in which case it applies on the first attempt of the resumed
    entry from the pass's own stage on. A record for another
    stage grants nothing here either. A run that has taken no pass and a
    workflow that declares none grant nothing; a record the state says exists
    and that is absent or unreadable raises.
    """
    declared = correction_pass_declaration(stages).get("result")
    record = _live_pass_record(
        run_dir, declared, state.correction_pass_count, state, attempt
    )
    if record is None or record.parsed.get("stage") != stage_name:
        return []
    return [
        finding["path"]
        for finding in record.parsed.get("findings", [])
        if isinstance(finding, dict) and finding.get("path")
    ]


def correction_pass_statement(stage_name: str) -> str:
    """What the coordinator tells the stage a correction pass routes to.

    A passing verdict writes no retry guidance, so there is no agent-authored
    guidance behind this and the statement says so, exactly as the self-route
    statement does. What the stage most needs to know is the boundary: this
    corrects words and never behaviour.

    It does not ask the stage to prove that. The instruction that the suite
    must pass unchanged across the pass used to be here, and what it bought
    was a stage starting a whole-suite run it could not finish inside its
    turn — story-063's implementer, which spent an invocation and two
    self-routes on a line wrap without ever writing the edit's artifacts. The
    constraint is unchanged and is still stated where the verifier reads what
    may go in a correctable finding; what moved is who is asked to establish
    it, and the answer is the clean-clone check the coordinator runs after the
    pass, which runs the whole suite in a fresh clone and needs nothing of the
    stage.
    """
    return (
        f"The verification passed. It also recorded findings it judges correct, "
        f"too small to fail the run, and fixable in the words alone, and the "
        f"coordinator has re-entered the workflow at {stage_name} so they have "
        f"somewhere to go. This is the coordinator's own statement, not an "
        f"agent's: a passing verdict writes no retry guidance, so nothing here "
        f"was authored by a verifier beyond the findings themselves. This is "
        f"not a retry and no retry budget was spent — the retry count is "
        f"unchanged, no attempt was archived, and the passing verdict stands. "
        f"Correct the words each finding names and nothing else: a correction "
        f"pass changes prose — a comment, a docstring, a schema description, a "
        f"document — and never behaviour, so nothing you change here may alter "
        f"what any test asserts about the system. You are not asked to "
        f"establish that: the clean-clone check the coordinator runs after "
        f"this pass confirms the correction changed no behaviour. The approved "
        f"story artifact is never edited by a correction pass — if a finding "
        f"names it, correct nothing and say so in your own output. Then let "
        f"the workflow run through to verification again as it normally would."
    )


@dataclass(frozen=True)
class CorrectionRouting:
    """Where a verdict's correctable findings send execution, or why they cannot.

    `stage` is the entry stage the workflow's correction-pass declaration
    names. It is a property of the definition rather than something derived
    from the findings: whatever categories they carry, a pass enters where the
    declaration says and runs forward from there.

    `unknown` holds the categories no route in the table defines, in the order
    the findings named them and without repeats. It is non-empty exactly when
    the run must escalate instead of routing, which is the same strictness an
    unrecognised `retry_target` already gets: absorbing an unknown category
    into a default destination would be the drift the routing table exists to
    remove. That the category no longer *selects* a destination does not make
    it optional — it is still a required, validated field, and one naming a
    category the workflow does not declare is still a bug in what the verifier
    produced.
    """

    stage: str | None
    unknown: list[str]


def correction_destination(
    declaration: dict, findings: list[dict], routes: dict
) -> CorrectionRouting:
    """The entry stage the correction-pass declaration names, or why none applies.

    Declared rather than derived. It used to be the earliest stage in workflow
    order among the categories the findings named, which priced a one-word fix
    at every stage after that entry point: story-063 categorised a line wrap
    as an implementation defect, re-entered at the implementer, and spent an
    invocation and two self-routes on it. A pass now costs the stages after
    the declared entry and no more, whatever category a finding carries.

    The routes table is still read, and still by walking the findings, because
    an unknown category still escalates the run. No category name and no stage
    name is written here: the destination comes off the declaration and the
    vocabulary off the table, both read from the loaded definition.
    """
    unknown: list[str] = []
    for finding in findings:
        category = finding.get("category")
        if category not in routes and category not in unknown:
            unknown.append(category)
    if unknown:
        return CorrectionRouting(None, unknown)
    return CorrectionRouting(declaration.get("stage"), [])


def _unknown_categories(findings: list[dict], routes: dict) -> list[str]:
    """The categories the findings name that the table does not define, in
    the order named and without repeats.
    """
    unknown: list = []
    for finding in findings:
        category = finding.get("category") if isinstance(finding, dict) else None
        if category not in routes and category not in unknown:
            unknown.append(category)
    return unknown


def _directory_shaped(findings: list[dict]) -> list[str]:
    """The paths the findings name that end in a slash, in order."""
    return [
        finding.get("path")
        for finding in findings
        if isinstance(finding, dict)
        and isinstance(finding.get("path"), str)
        and finding["path"].endswith("/")
    ]


def _malformed_findings(
    correctable: list[dict], repairable: list[dict], routes: dict
) -> str | None:
    """Why a passing verdict's findings cannot be routed, or None.

    Asked above the correction block and above the clean-clone check, so a
    verdict the routing would refuse stops before any pass record is written
    and before a suite run is spent on it. Two defects, for either kind of
    finding: a category the routing table does not define, and a path ending
    in a slash — a directory, where the rule grants one file and never a
    directory. The wording names the categories or the paths so the
    escalation is actionable without opening the verdict. Each caller hands
    over only the findings whose pass the workflow declares, so a workflow
    declaring neither is asked nothing.
    """
    for kind, findings in (("correctable", correctable), ("repairable", repairable)):
        unknown = _unknown_categories(findings, routes)
        if unknown:
            named = ", ".join(f"'{one}'" for one in unknown)
            return (
                f"a {kind} finding named {named}, which is not a retry "
                f"category this workflow defines"
            )
    for kind, findings in (("correctable", correctable), ("repairable", repairable)):
        paths = _directory_shaped(findings)
        if paths:
            named = ", ".join(f"'{one}'" for one in paths)
            return (
                f"a {kind} finding named the directory-shaped path {named}; "
                f"a finding's path is one file and never a directory, so a "
                f"trailing slash stops the run"
            )
    return None


def _correction_pass_routed(
    run_dir: Path,
    stage_name: str,
    destination: str,
    findings: list[dict],
    number: int,
    budget: int,
    routed_slugs=(),
    deferred: list[dict] | None = None,
) -> None:
    """Record a correction pass, and where its findings came from.

    `routed_slugs` is what the pre-stage inspection routed to this story on
    this attempt, read back off the accounting artifact. When any were, the
    line says how many of the findings the pass carries are among them — by
    the accounting's own slug rule — so a reader of events.log can tell a
    re-entry spent on the Inspector's reading from one spent on the verifier's
    own. A workflow declaring no inspection routes none and writes the line
    exactly as before.

    `deferred` is the repairable findings the same verdict carried, which the
    correction pass leaves for the verification it returns to. When any were,
    the line names each by its location, so a reader can see the pass forgot
    nothing; a verdict carrying none writes the line exactly as before.
    """
    deferred_clause = ""
    if deferred:
        named = "; ".join(str(one.get("location")) for one in deferred)
        deferred_clause = (
            f"; deferring {len(deferred)} repairable finding(s) to the "
            f"verification the pass returns to: {named}"
        )
    append_event(
        run_dir,
        f"correction pass {number} of {budget}: verification passed carrying "
        f"{len(findings)} correctable finding(s); re-entering at {destination}"
        + routed_among(findings, routed_slugs)
        + deferred_clause,
        kind="correction-pass-routed",
        stage=stage_name,
        retry_stage=destination,
    )


def routed_among(entries: list[dict], routed_slugs) -> str:
    """The clause a re-entry event carries when findings were routed.

    Empty when none were, so an event under a workflow declaring no inspection
    is byte-for-byte what it was. Otherwise it says how many of the findings
    routed to this story the entries name — the accounting's rule, reached
    through `story_inspection` rather than respelled here, so the event and the
    accounting cannot count differently.

    Both halves of the clause count findings. A verdict raises an entry per
    location a repair has to reach, so the entries it carries are the wrong
    unit to put against a count of findings: story-156's first repair pass
    carried seven entries naming three routed findings, and the clause read
    "6 of them are among the 3 findings routed to this story", which no reading
    makes true. "They name" rather than "of them" for the same reason — what is
    counted is no longer a subset of the entries.
    """
    slugs = tuple(routed_slugs)
    if not slugs:
        return ""
    locations = [entry.get("location") for entry in entries
                 if isinstance(entry, dict)]
    named = story_inspection.routed_findings_named(locations, slugs)
    return (f"; they name {named} of the {len(slugs)} findings "
            f"routed to this story")


def _correction_pass_recorded(
    run_dir: Path, stage_name: str, findings: list[dict], budget: int
) -> None:
    """Record findings a spent budget leaves uncorrected, and complete the run.

    The bound is one pass per run and it is what makes termination a property
    rather than a hope: a fix the verifier keeps rejecting cannot cycle. A
    second verdict still carrying findings is not an error and routes nowhere,
    so the findings are abandoned: they are named in the event stream, the
    count of them travels into the repository's committed history, and the
    run completes.

    The count is the whole of what makes the abandonment durable. The event
    stream is in the run directory, which is gitignored and deleted when the
    story is cleaned up, so a finding named there and nowhere else went
    nowhere; `abandoned` is projected into the cross-run inspection log, where
    it outlives the run and is what tells this record apart from the three
    kinds of record beside it.

    **It counts every finding the verdict named for the pass, and the
    completion report's account covers the routed ones.** The verifier may
    name a finding of its own in the same array as one the inspection routed
    to the story — the prompt says so outright — and both are abandoned here.
    A routed one is left by the verdict, so the accounting after that verdict
    carries it in the remainder, the report's account names it and the filing
    at the run's completion sends it to the backlog like every other finding
    the verdict left. A verifier's own has no routed finding for the account
    to be about and reaches no backlog, so this count and the message beside
    it are the whole of what is recorded for it — which is a gap this record
    makes visible rather than one it closes.
    """
    named = "; ".join(
        f"{finding.get('location')}: {finding.get('finding')}"
        for finding in findings
    )
    append_event(
        run_dir,
        f"correction pass budget of {budget} is spent; verification passed "
        f"still carrying correctable findings, which are recorded here and "
        f"left uncorrected: {named}",
        kind="correction-pass-recorded",
        stage=stage_name,
        abandoned=len(findings),
    )


# --------------------------------------------------------------------------
# A finding about the story's own change is fixed by the stage that owns it
#
# A verifier that wants a finding fixed had two routes, and most findings fit
# neither: a correctable finding enters at the declared correction stage and
# is bounded to the words alone, and a blocking issue fails the verdict and
# spends a retry. A finding whose fix is one line in a file the correction
# stage does not own could be had only by failing the whole run, so story-154
# filed five such findings as briefs instead.
#
# The repair pass is the third route. A passing verdict may carry
# `repairable_findings`, each naming a path, a location, the finding, the
# correction and a retry category. The category is looked up in the verifier
# stage's retry_routing table exactly as a failed verdict's retry_target is,
# the workflow re-enters at the earliest stage in workflow order among the
# resolved stages, and runs forward to verification again. It has the
# correction pass's cost and the retry routing's reach: nothing a retry spends
# is spent — no retry_count increment, no attempts/attempt-N/ archive, no
# retry-history entry, and the passing verdict that routed it stands — and
# each stage entered is granted the paths of the findings whose category
# resolves to it, for that attempt alone.
#
# Because a repair may change behaviour, it is built on a verified tree: it
# routes only after the clean-clone check on the routing verdict has passed,
# and the verification it returns to runs the check again. The budget is
# declared on the verifier stage beside correction_pass, and the declaration
# carries no stage key because the stage comes off the routing table. Nothing
# below writes a stage name, a category or an artifact name.


def repair_pass_declaration(stages: list[dict]) -> dict:
    """The workflow's repair-pass declaration, wherever a stage carries it.

    In `correction_pass_declaration`'s shape and for its reason: read off the
    loaded definition rather than looked up by stage name, and a workflow that
    declares it nowhere disables the mechanism entirely.
    """
    for stage in stages:
        declaration = stage.get("repair_pass")
        if declaration:
            return declaration
    return {}


def repair_pass_result_file(artifact: str, number: int) -> str:
    """Where one repair pass's record is written, keyed by the pass number.

    Keyed for the reason `correction_pass_result_file` keys: the budget is
    more than one, so a second pass would otherwise write over the first's
    record.
    """
    return correction_pass_result_file(artifact, number)


def repair_pass_grants(
    run_dir: Path, stages: list[dict], state: RunState, stage_name: str, attempt: int
) -> list[str]:
    """The files this pass's findings grant one stage to change for one attempt.

    Read off the current pass record exactly as `correction_pass_grants` reads
    the correction record, so what the checks exempt and what the prompt
    reports are one thing. The difference is that a repair pass enters more
    than one stage: the record carries each finding with the stage its
    category resolved to, and a stage is granted only the paths of the
    findings that resolved to it. Bounded to the record being live, decided
    by `pass_record_is_live`, so a stage re-entered by a later retry, or by a
    correction pass that routed after this one, inherits nothing. A run that
    has taken no pass and a workflow that declares none grant nothing; a
    record the state says exists and that is absent or unreadable raises. A
    finding carrying a scope_extension is granted here exactly as any other:
    the extension was decided when the pass was routed, and a finding the
    bounds refused is not in the record.
    """
    return [
        finding["path"]
        for finding in _repair_pass_findings(run_dir, stages, state, stage_name, attempt)
    ]


def _repair_pass_findings(
    run_dir: Path, stages: list[dict], state: RunState, stage_name: str, attempt: int
) -> list[dict]:
    """The live pass record's findings that resolved to `stage_name`, each
    naming a path — the one reading behind the grants and the extension
    announcements. Nothing when the record is not live; a raise when the
    state says a pass was taken and its record cannot be read.
    """
    declared = repair_pass_declaration(stages).get("result")
    record = _live_pass_record(
        run_dir, declared, state.repair_pass_count, state, attempt
    )
    if record is None:
        return []
    return [
        finding
        for finding in record.parsed.get("findings", [])
        if isinstance(finding, dict)
        and finding.get("stage") == stage_name
        and finding.get("path")
    ]


def repair_pass_statement(
    entry_stage: str, *, clean_clone_checked: bool = True, decided: bool = False,
    story_code: bool = False,
) -> str:
    """What the coordinator tells the stages a repair pass re-enters.

    A passing verdict writes no retry guidance, so there is no agent-authored
    guidance behind this and the statement says so, as the correction-pass
    statement does. What the stage most needs to know is that it is told the
    findings and the corrections and nothing else, that only the files those
    findings name are its to change on this pass, and that this is not a
    licence to revisit the work.

    `clean_clone_checked` selects the opening: the statement says the
    clean-clone check passed only where one ran on the routing verdict. Under
    a workflow declaring a repair pass and no clean-clone check the tree the
    pass is built on was verified where the verifier stood and nowhere else,
    and the statement says that rather than asserting a check nobody made.

    `decided` adds one sentence, where any finding the pass carries rests on a
    decision: the choice was made by the verification and the source it
    names, so the stage makes the correction as the finding says and does not
    decide the question again. A pass carrying no decision is told exactly
    what it was told before the field existed.

    `story_code` adds one more, only where the pass carries a decision resting
    on the story's own code: its fix's files may be changed only on the lines
    the story added, which the pass record gives per file as the checkpoint
    holds them — rewrite or delete only those, insert only beside them — and
    an edit to an older line puts the fix back to the checkpoint and sends the
    finding to the backlog. A pass carrying no such decision is told exactly
    what it was told before.
    """
    deciding = (
        " A finding carrying a decision rests on a choice the approved plan "
        "left open, made by the verification and settled by the source it "
        "names: make the correction as that finding says, and do not decide "
        "the question again."
        if decided else ""
    )
    if story_code:
        deciding += (
            " A decision marked as resting on this story's own code was made "
            "on code the story's branch added, and the coordinator committed "
            "the tree as a checkpoint before this pass: in each file of that "
            "fix, keep your edits on the lines the story added, which the "
            "pass record lists per file as the checkpoint holds them — "
            "rewrite or delete only those lines and insert only beside them. "
            "An edit to an older line puts the fix back to the checkpoint "
            "and sends the finding to the backlog."
        )
    if clean_clone_checked:
        opening = (
            "The verification passed, and the clean-clone check on that "
            "verdict passed too."
        )
        closing = (
            " The verification it returns to runs the clean-clone check "
            "again on the repaired tree."
        )
    else:
        opening = (
            "The verification passed. No clean-clone check ran on that "
            "verdict, because this workflow declares none, so the tree this "
            "pass is built on was verified where the verifier stood and "
            "nowhere else."
        )
        closing = ""
    return (
        f"{opening} It also recorded findings it judges correct, too small "
        f"to fail the run, and fixable by one stage in the file each names, "
        f"and the coordinator has re-entered the workflow at {entry_stage} so "
        f"they are fixed by the stage that owns them rather than filed for a "
        f"later story. This is the coordinator's own statement, not an "
        f"agent's: a passing verdict writes no retry guidance, so nothing here "
        f"was authored by a verifier beyond the findings themselves. This is "
        f"not a retry and no retry budget was spent — the retry count is "
        f"unchanged, no attempt was archived, and the passing verdict stands. "
        f"Each finding below names the stage its category resolved to; if "
        f"none names yours, you are running because the workflow runs forward "
        f"from the entry stage, and you have nothing to repair. Make the "
        f"correction each of your findings names, in the file it names, and "
        f"nothing else: those files are yours to change for this pass, and an "
        f"edit to any other governed file is put to the revert check after "
        f"your turn. A finding carrying scope_extension names a file outside "
        f"the story's declared scope; the coordinator has granted it for this "
        f"pass, and the reason recorded on the finding is why — the rule the "
        f"story changed and the line in that file that states it.{deciding} "
        f"A repair pass is not a licence to revisit the work.{closing}"
    )


@dataclass(frozen=True)
class RepairRouting:
    """Where a verdict's repairable findings send execution, or why they cannot.

    `stage` is the entry stage: the earliest in workflow order among the
    stages the findings' categories resolved to, so a verdict naming two
    categories costs one pass that runs forward through both. `resolved` is
    each finding with its resolved stage added, in the order the verdict
    carried them, so the pass record can say which stage owns which fix.
    `unknown` holds the categories the table does not define, and it is
    non-empty exactly when the run must escalate instead of routing — the
    strictness an unrecognised retry_target already gets.
    """

    stage: str | None
    resolved: list[dict]
    unknown: list[str]


def repair_destination(
    findings: list[dict], routes: dict, stage_names: list[str]
) -> RepairRouting:
    """Resolve each finding's category through the routing table.

    The table is the same one a failed verdict's retry_target is looked up
    in, so the categories a repair pass may name and the stages it may enter
    are exactly the ones the workflow already declares for a retry. No
    category name and no stage name is written here.
    """
    unknown: list[str] = []
    resolved: list[dict] = []
    for finding in findings:
        category = finding.get("category")
        route = routes.get(category) if isinstance(category, str) else None
        if route is None:
            if category not in unknown:
                unknown.append(category)
            continue
        resolved.append({**finding, "stage": route.get("stage")})
    if unknown:
        return RepairRouting(None, [], unknown)
    stages = {one["stage"] for one in resolved}
    entry = next((name for name in stage_names if name in stages), None)
    return RepairRouting(entry, resolved, [])


def verdict_entry_of(entry):
    """A repair pass record's entry as the verdict wrote it.

    `repair_destination` adds the stage each finding's category resolved to,
    so the record can say which stage owns which fix; that key is the
    coordinator's, not the verdict's. A reader keeping the finding's words —
    the accounting, and through it the judgement log's copy of the finding as
    written — takes the entry through this, so it keeps no key the verdict did
    not write. Anything that is not a mapping is handed back as it is.
    """
    if not isinstance(entry, dict):
        return entry
    return {name: value for name, value in entry.items() if name != "stage"}


def _repair_pass_routed(
    run_dir: Path,
    stage_name: str,
    destination: str,
    findings: list[dict],
    number: int,
    budget: int,
    routed_slugs=(),
    clean_clone_checked: bool = True,
) -> None:
    """Record a repair pass, and where its findings came from.

    Worded with `routed_among` as the correction-pass event is, so a reader of
    events.log can tell a re-entry spent on the Inspector's reading from one
    spent on the verifier's own. The line says the clean-clone check passed
    only where one ran on the routing verdict.
    """
    checked = (
        "verification passed and the clean-clone check passed"
        if clean_clone_checked
        else "verification passed, with no clean-clone check declared"
    )
    append_event(
        run_dir,
        f"repair pass {number} of {budget}: {checked}, carrying "
        f"{len(findings)} repairable finding(s); re-entering at {destination}"
        + routed_among(findings, routed_slugs),
        kind="repair-pass-routed",
        stage=stage_name,
        retry_stage=destination,
    )


def _repair_pass_recorded(
    run_dir: Path, stage_name: str, findings: list[dict], budget: int
) -> None:
    """Record findings a spent budget leaves unrepaired, and complete the run.

    The bound is what makes termination a property rather than a hope: a fix
    the verifier keeps rejecting cannot cycle. A later verdict still carrying
    findings is not an error and routes nowhere, so the findings are
    abandoned: they are named in the event stream, the count of them travels
    into the repository's committed history, and the run completes.

    The count is what makes the abandonment durable, on exactly the terms
    `_correction_pass_recorded` states above: the event stream lives in a
    gitignored run directory that the story's cleanup deletes, and `abandoned`
    is projected into the cross-run inspection log, where it outlives the run
    and is the field that tells this record from the three kinds beside it.

    It counts every finding the verdict named for the pass, which the section
    above states in full and which is the same split here: a routed finding is
    left by the verdict, so the accounting after that verdict carries it in the
    remainder, the completion report's account names it, and the filing at the
    run's completion sends it to the backlog like every other finding the
    verdict left — while a finding the verifier raised itself was routed by
    nothing, so the account has no routed finding to be about and this count is
    the whole of what is recorded for it.
    """
    named = "; ".join(
        f"{finding.get('location')}: {finding.get('finding')}"
        for finding in findings
    )
    append_event(
        run_dir,
        f"repair pass budget of {budget} is spent; verification passed "
        f"still carrying repairable findings, which are recorded here and "
        f"left unrepaired: {named}",
        kind="repair-pass-recorded",
        stage=stage_name,
        abandoned=len(findings),
    )


# --------------------------------------------------------------------------
# A repair may reach a file outside the story's declared scope
#
# A repairable finding may name a file the story did not declare when that
# file states or consumes the rule the story changed, and says so in
# scope_extension. The coordinator decides each such reach against three
# bounds it holds itself — the execution rules' blocked paths, the resolved
# stage's own restrictions, and a reasoned scope.do_not_modify entry — and
# refuses one that crosses any, naming the bound. The blocked-path bound is
# asked of every finding, with or without a scope_extension, because a grant
# can reach no blocked path whatever the finding says; the other two bounds
# are an extension's.
#
# The reasoned entry bars the path unless the finding records that the verifier
# read the reason and it speaks elsewhere. The reading belongs with the stage
# that reviews the work, so the refusal is the default and the finding's
# do_not_modify_judgement is what lifts it: absent, or judged to address the
# fix, the extension is refused and the two wordings differ so the accounting
# says which of the two a decline stood on; judged to speak to another
# concern, the extension is accepted and the grant announcement quotes the
# entry the verifier judged and its reading. The other two bounds carry no
# reason for anyone to read, so neither has a judgement to consult and both
# refuse and accept exactly as they did. The restriction bound asks the question the enforcement
# asks: a confinement governs a change whether or not the file exists, and a
# create restriction governs only a creation, so an implementer's reach into
# an existing test is accepted and its reach to a test that is not there is
# refused as the creation it would be. A refusal drops that finding from the
# pass and never stops the run: the verdict the accounting is handed records
# it as declined with the bound as its reason, and a refusal made on a later
# verdict of the same attempt amends the accounting already written, so it is
# filed as a brief at completion rather than lost. Nothing below writes a
# stage name, a category or an artifact name; no model is called.


#: The field a repairable finding carries to ask for an extension.
SCOPE_EXTENSION = "scope_extension"

#: The field a repairable finding carries to record that the verifier read a
#: reasoned do_not_modify entry's reason and judged what it speaks to.
DO_NOT_MODIFY_JUDGEMENT = "do_not_modify_judgement"

#: The judgement that the reason speaks to the finding, so the entry stands.
ADDRESSES_THE_FIX = "addresses_the_fix"

#: The judgement that the reason speaks elsewhere, so the entry is lifted.
SPEAKS_TO_ANOTHER_CONCERN = "speaks_to_another_concern"


@dataclass(frozen=True)
class DoNotModifyJudgement:
    """One verdict's judgement of one reasoned do_not_modify entry: the reason
    text the verifier quoted from the story, which of the two judgements it
    reached, and why.

    `entry` is a judgement written for a human reviewer, on the terms
    stage_exceptions.reason and technical_plan's reverting_breaks_the_suite
    already sit on: no check parses, matches or scores it, and it is what makes
    the record say which reason the verifier had in front of it.
    """

    entry: str
    judgement: str
    reading: str


def _do_not_modify_judgement(finding: dict) -> DoNotModifyJudgement | None:
    """The judgement a repairable finding records, or None where it records
    none the coordinator can read.

    Defensive in the shape every other reader of a verdict here is: a value
    that is not a mapping, a judgement outside the two the schema's enum
    declares, and a field of any other type each answer None, which is the
    refusing answer — the schema refuses such a verdict before the coordinator
    is asked, so meeting one here means reading it as no judgement rather than
    as a permission nobody recorded.

    An entry or a reading that records no words answers None for the same
    reason, on the truthiness terms `scope_extension` beside it is read on: the
    two text fields exist so a reviewer meeting the refusal or the grant can
    see which reason was judged and how, and the stronger of the two
    permissions may not be given for a record that says neither. The schema
    cannot refuse it from its side — this validator subset declares no length
    constraint — so it is refused here.
    """
    recorded = finding.get(DO_NOT_MODIFY_JUDGEMENT)
    if not isinstance(recorded, dict):
        return None
    entry, judgement, reading = (
        recorded.get("entry"), recorded.get("judgement"), recorded.get("reading")
    )
    if judgement not in (ADDRESSES_THE_FIX, SPEAKS_TO_ANOTHER_CONCERN):
        return None
    if not all(isinstance(one, str) and one.strip() for one in (entry, reading)):
        return None
    return DoNotModifyJudgement(entry, judgement, reading)


def _closing_parenthetical_start(entry: str) -> int | None:
    """The index of the "(" opening the parenthetical `entry` closes with.

    Walks back from the end of the stripped entry counting depth, so a reason
    may itself carry parentheses — `(see story-025 (plan time))` opens at
    the first "(" — and returns None where no "(" balances the ")" the walk
    meets. The one walk both readers of an entry make: `carries_a_reason`
    asks what stands either side of the opening, and `_entry_paths` splits
    the text before it. Written once so the two cannot come to judge one
    entry at two positions.

    The walk itself does not ask whether the entry *ends* with ")": that is
    `carries_a_reason`'s question, asked before it walks, and `_entry_paths`
    never asked it — a committed artifact carries an entry whose
    parenthetical sits mid-text, which `_entry_paths` has always split at
    that opening, and the shared walk keeps every committed entry split and
    judged exactly as before.
    """
    text = entry.rstrip()
    depth = 0
    for position in range(len(text) - 1, -1, -1):
        character = text[position]
        if character == ")":
            depth += 1
        elif character == "(":
            depth -= 1
            if depth == 0:
                return position
    return None


def carries_a_reason(entry: str) -> bool:
    """Whether a reasoned list entry carries the developer's reason.

    The entries it reads are of two lists: a scope.do_not_modify entry, which
    is a path or area followed by the reason it is left alone, and a
    gaps_left entry, which is a gap the plan leaves followed by the reason it
    is left. True when non-empty text — the path, area or gap — precedes a
    closing parenthetical holding at least one word character. The
    parenthetical is the one the entry ends with, found by
    `_closing_parenthetical_start` — the walk `_entry_paths` also reads — so
    a reason may itself carry parentheses. Shape alone is read: the reason's
    text is neither parsed nor scored, so a bare entry and an empty
    parenthetical are the two things refused and any reason at all passes.

    Defined here rather than in plan_validation, which imports it back under
    the same name, because the plan-time reason checks over both lists and
    the run-time do_not_modify bound below must read one definition and
    plan_validation already imports this module.
    """
    text = entry.rstrip()
    if not text.endswith(")"):
        return False
    opening = _closing_parenthetical_start(text)
    if opening is None:
        return False
    reason, before = text[opening + 1:-1], text[:opening]
    return before.strip() != "" and re.search(r"\w", reason) is not None


#: The boundary between the paths one do_not_modify entry lists before its
#: parenthetical: a comma, a semicolon or a standalone "and" — the clause
#: boundary plan_validation's strictness check already splits an entry on.
_ENTRY_PATH_BOUNDARY = re.compile(r"[,;]|\band\b")


def _entry_paths(entry: str) -> list[str]:
    """The paths a reasoned do_not_modify entry lists before its closing
    parenthetical, each stripped — the path or area the reason is about.

    Planners write one entry for several files ("prompts/a.md, prompts/b.md
    and prompts/c.md (the reason)"), so the text is split on the clause
    boundary and each piece is a path in its own right. An entry naming one
    path yields that one piece. Where no parenthetical balances —
    `_closing_parenthetical_start` returns None — the whole entry is split,
    as it always was.
    """
    text = entry.rstrip()
    opening = _closing_parenthetical_start(text)
    before = text if opening is None else text[:opening]
    return [piece.strip() for piece in _ENTRY_PATH_BOUNDARY.split(before)
            if piece.strip()]


def _names_path(entry_path: str, path: str) -> bool:
    """Whether a do_not_modify entry's path equals `path` or is a directory
    prefix of it: `workflows/` and `workflows` both cover
    `workflows/refactor-workflow.json`, and `orchestration/story_coordinator.py`
    covers itself alone.
    """
    if not entry_path:
        return False
    if entry_path == path:
        return True
    directory = entry_path if entry_path.endswith("/") else entry_path + "/"
    return path.startswith(directory)


def do_not_modify_bound(story: dict | None, path: str) -> str | None:
    """The reasoned scope.do_not_modify entry that bars `path`, if any.

    An entry bars a path when it carries a reason — decided by
    `carries_a_reason`, the plan-time predicate — and any path its text
    before the parenthetical lists equals the path or is a directory prefix
    of it. A bare entry carrying no reason bars nothing: it is a planner's
    default rather than a developer's decision, which is the distinction the
    reason exists to draw. An area-style entry naming no path bars nothing
    either, since no piece of it equals or prefixes a repository path.

    This finds the barring entry and decides nothing about a judgement: whether
    the entry's reason speaks to a finding is read off that finding by
    `scope_extension_check`, which asks this for the entry to judge against.
    """
    # Bound to `declared` rather than `scope`: the standing scan in
    # tests/test_suite_run_scope.py reports a decision under orchestration/
    # taken on a name called `scope`, which is the suite-run record's field
    # and not the story's.
    declared = (story or {}).get("scope") or {}
    for entry in declared.get("do_not_modify") or []:
        if not isinstance(entry, str) or not carries_a_reason(entry):
            continue
        if any(_names_path(one, path) for one in _entry_paths(entry)):
            return entry
    return None


@dataclass(frozen=True)
class RefusedExtension:
    """One extension the coordinator refused: the finding as the verdict
    carried it, the stage its category resolved to, and the bound crossed in
    the bound's own words.
    """

    finding: dict
    stage: str
    bound: str


@dataclass(frozen=True)
class ScopeExtensionCheck:
    """What the bounds decided about a verdict's repairable findings.

    `accepted` holds every finding the pass may carry, as the verdict carried
    it — a finding with no scope_extension is accepted without being asked,
    and one with an extension is accepted where no bound applies. `refused`
    holds the rest with the bound each crossed.

    Since story-219 `refused` may also hold a `RefusedDecision`: a finding
    taken out of the pass because the decision its fix rests on names no
    source. It is added by `decision_check` over what this check accepted, so
    a refused decision leaves the pass through exactly the seam a refused
    extension does — `refused_routed_slugs`, `verdict_after_refusals` and the
    accounting's `refused_slugs` — rather than a second path beside it.
    """

    accepted: list[dict]
    refused: list[RefusedExtension | RefusedDecision]


def scope_extension_check(
    findings: list[dict],
    routes: dict,
    stage_names: list[str],
    stages: list[dict],
    story: dict | None,
    rules: dict,
    *,
    exists,
) -> ScopeExtensionCheck:
    """Decide each repairable finding against the bounds that apply to it.

    Pure over its inputs; it has no tree to look at, so `exists` — a required
    keyword answering whether a repository-relative path is already in the
    tree — is what it asks about existence, and the verifier branch supplies
    it from the run's target root. The blocked-path bound is asked of every
    finding, with or without a scope_extension: a path under a
    repository-wide blocked path from the execution rules can be reached by
    no grant, so a finding naming one is refused here, before the pass is
    routed, rather than routed, granted, edited and only then stopping the
    run at the blocked-path check. The other two bounds are asked of a
    finding carrying an extension alone: the stage its category resolves to
    declares a restriction that governs the extension, or a reasoned
    scope.do_not_modify entry names the path or a directory it is under and the
    finding records no judgement lifting it. The bounds are asked in that order
    and the first that applies is the one named.

    The reasoned entry is found by `do_not_modify_bound` and judged here. A
    finding recording no readable do_not_modify_judgement, and one recording
    ADDRESSES_THE_FIX, are both refused, in two wordings that differ — so the
    reason the accounting records and the line the completion filing writes say
    which of the two a decline stood on. One recording
    SPEAKS_TO_ANOTHER_CONCERN is accepted, and the grant announcement quotes
    the entry the verifier judged and its reading. The refusal is the default,
    so an extension into a reasoned path is refused unless the verifier has
    written down that it read the reason and the reason is about something
    else; a judgement on a path no reasoned entry bars is read by nothing.

    A restriction governs an extension when `StageRestriction.governs` is
    true of the path and either the restriction's sense governs
    modifications — a confinement, so a tester's extension cannot reach the
    implementation, unlike an in-scope repairable finding whose grant lifts
    the confinement for that file — or the path does not exist, a create
    restriction meeting a creation. Which senses govern modifications is
    read off `governs_modifications`, so nothing here compares the sense:
    that is the question the ownership check and the revert check already
    ask, and an implementer's reach into an existing test is accepted rather
    than refused over a file nobody would create. A refusal under a create
    restriction says the path does not exist and the extension would create
    it, beside the restriction's own wording.

    A finding whose category the routing table does not define is left in
    `accepted` before any bound is asked, whatever its path, because the
    routing that follows escalates naming the unknown category and the
    bounds have no stage to ask about — a refusal there would name an empty
    stage and hide the category behind it.
    """
    by_name = {stage["name"]: stage for stage in stages}
    blocked = list(rules.get("blocked_paths") or [])
    accepted: list[dict] = []
    refused: list[RefusedExtension] = []
    for finding in findings:
        if not isinstance(finding, dict):
            accepted.append(finding)
            continue
        extension = finding.get(SCOPE_EXTENSION)
        route = routes.get(finding.get("category"))
        stage_name = route.get("stage") if isinstance(route, dict) else None
        if stage_name not in by_name:
            accepted.append(finding)
            continue
        path = finding.get("path") or ""
        bound: str | None = None
        if is_blocked(path, blocked):
            prefix = next(one for one in blocked if path.startswith(one))
            bound = f"{path} is under {prefix}, a path the execution rules block for every stage"
        elif not extension:
            accepted.append(finding)
            continue
        else:
            # Existence is asked once per finding and only where a restriction
            # governs the path at all, so a stage declaring none never has
            # the tree consulted on its account.
            present = None
            governing = None
            for one in restrictions_on(by_name[stage_name]):
                if not one.governs(path):
                    continue
                if one.governs_modifications:
                    governing = one
                    break
                if present is None:
                    present = bool(exists(path))
                if not present:
                    governing = one
                    break
            if governing is not None and governing.governs_modifications:
                bound = f"{governing.wording}, and {path} is governed by it"
            elif governing is not None:
                bound = (
                    f"{governing.wording}, and {path} does not exist, "
                    f"so the extension would create it"
                )
        if bound is None:
            entry = do_not_modify_bound(story, path)
            if entry is not None:
                judged = _do_not_modify_judgement(finding)
                if judged is None:
                    bound = (
                        f"the story's scope.do_not_modify names it with a reason "
                        f"and the verdict recorded no judgement of that reason: {entry}"
                    )
                elif judged.judgement == ADDRESSES_THE_FIX:
                    bound = (
                        f"the story's scope.do_not_modify names it with a reason "
                        f"the verifier judged to address the fix: {entry}"
                    )
        if bound is None:
            accepted.append(finding)
        else:
            refused.append(RefusedExtension(finding, stage_name, bound))
    return ScopeExtensionCheck(accepted, refused)


def refusal_reason(refused: RefusedExtension | RefusedDecision) -> str:
    """The one wording of a refusal: what the event says and what the
    accounting records as the declined finding's reason.

    A refused decision is worded by `decision_refusal_reason`, the one
    function that composes it, and is handed there, so every reader of a
    refusal's reason — the event, `verdict_after_refusals` and through it the
    accounting — reads one wording per kind of refusal.
    """
    if isinstance(refused, RefusedDecision):
        return decision_refusal_reason(refused)
    finding = refused.finding
    return (
        f"scope extension refused for {finding.get('location')}: {refused.stage} "
        f"may not change {finding.get('path')} for this pass because {refused.bound}"
    )


def refused_routed_slugs(
    check: ScopeExtensionCheck, routed_slugs=()
) -> tuple[str, ...]:
    """The routed slugs the refused findings' locations name, in the order
    the refusals were made and each slug once.

    This is the one match between a refusal and a routed finding:
    `verdict_after_refusals` keys its declined entries by it, and
    `refusal_facts`, which hands the accounting its refused keys, matches by
    the same `names_a_slug`, so the two cannot disagree about which routed
    finding a refusal was of. A check that refused nothing names nothing.
    """
    named: list[str] = []
    for one in check.refused:
        location = one.finding.get("location")
        for slug in routed_slugs:
            if (isinstance(slug, str) and slug and slug not in named
                    and story_inspection.names_a_slug(location, (slug,))):
                named.append(slug)
    return tuple(named)


def verdict_after_refusals(
    verdict: dict, check: ScopeExtensionCheck, routed_slugs=()
) -> dict:
    """The verdict handed to the accounting once the bounds have decided.

    Each refused finding is removed from repairable_findings, so the
    accounting does not count it as acted on, and a declined_findings entry
    is added for every routed slug its location names, carrying the refusal
    as its reason, so the accounting counts it as left with a reason and the
    completion filing files it as a brief. Where its location names no routed
    slug, the entry is keyed by the location itself — a record of the refusal
    in the shape the schema takes, matching no routed finding. A check that
    refused nothing returns the verdict it was given.

    Which routed slug a refusal names is decided by `refused_routed_slugs`,
    the same match the accounting is handed, so a slug this records as
    declined is a slug the accounting leaves whatever its accepted sibling
    did.

    A refused decision is removed and declined here on exactly those terms,
    with `decision_refusal_reason`'s wording as the reason through
    `refusal_reason`: the seam carries two kinds of refusal and declines them
    alike. What becomes of the finding afterwards is not alike, and is not
    decided here: a bound's refusal leaves the refused file owed, so a later
    verdict brings the finding back only by making that very part, while a
    refused decision owes nothing and a later verdict naming the finding
    decides it as for any left finding. `refusal_facts` hands the accounting
    which kind each was, off the refusal's own class.

    A refused finding the checking stage raised itself is declined under its
    own key — the slug its classification carries, or its location — so the
    accounting reads the refusal as the ground it is left on.
    """
    if not check.refused:
        return verdict
    removed = [id(one.finding) for one in check.refused]
    declined = list(verdict.get("declined_findings") or [])
    for one in check.refused:
        location = one.finding.get("location")
        named = refused_routed_slugs(
            ScopeExtensionCheck(accepted=(), refused=(one,)), routed_slugs
        )
        own = story_inspection.own_finding_key(one.finding, routed_slugs)
        for slug in named or (own or str(location),):
            declined.append({"slug": slug, "reason": refusal_reason(one)})
    return {
        **verdict,
        "repairable_findings": [
            one for one in verdict.get("repairable_findings") or []
            if id(one) not in removed
        ],
        "declined_findings": declined,
    }


def _scope_extension_refused(
    run_dir: Path, stage_name: str, refused: RefusedExtension
) -> None:
    """One event per refusal, naming the location, the file, the stage and
    the bound, so a refusal is reconstructable from events.log alone.
    """
    append_event(
        run_dir,
        refusal_reason(refused),
        kind="scope-extension-refused",
        stage=stage_name,
    )


@dataclass(frozen=True)
class GrantedExtension:
    """One granted extension as the announcement reports it: the file, the
    scope_extension reason, and — where the grant lifted a reasoned
    do_not_modify entry — the entry the verifier judged and its reading.

    `judgement` is None where no reasoned entry barred the path, which is what
    keeps a judgement on such a path read by nothing: the finding is decided
    exactly as one carrying none, and the announcement says nothing about it.
    """

    path: str
    reason: str
    judgement: DoNotModifyJudgement | None = None


def repair_pass_extensions(
    run_dir: Path, stages: list[dict], state: RunState, stage_name: str, attempt: int,
    *, story: dict | None,
) -> list[GrantedExtension]:
    """Each granted extension this stage carries on this attempt, read off the
    pass record exactly as `repair_pass_grants` reads the paths, so the
    announcement and the grant cannot disagree.

    `story` is required and keyword-only because whether a grant *lifted* a
    reasoned entry is a question about the story rather than about the record: a
    defaulted argument would let a call site drop the lifted entry from the
    announcement by omission. Whether one was lifted is `do_not_modify_bound`,
    the same finder the check asked, and the entry echo and the reading come off
    the finding's own judgement — the reason the verifier quoted rather than the
    entry as the story spells it.
    """
    granted: list[GrantedExtension] = []
    for finding in _repair_pass_findings(
        run_dir, stages, state, stage_name, attempt
    ):
        reason = finding.get(SCOPE_EXTENSION)
        if not reason:
            continue
        lifted = (
            _do_not_modify_judgement(finding)
            if do_not_modify_bound(story, finding["path"]) is not None
            else None
        )
        granted.append(GrantedExtension(finding["path"], reason, lifted))
    return granted


def scope_extension_grant_line(stage_name: str, granted: GrantedExtension) -> str:
    """The one wording of a grant announcement: the stage, the file and the
    scope_extension reason, and where the grant lifted a reasoned
    do_not_modify entry, the entry the verifier judged and its reading — so a
    reader of the run can see which reason was judged and how.
    """
    line = (
        f"scope-extension grant applied: {stage_name} may change "
        f"{granted.path}: {granted.reason}"
    )
    if granted.judgement is None:
        return line
    return (
        f"{line}; a reasoned do_not_modify entry names it and the verifier "
        f"judged that reason to speak to another concern: "
        f"{granted.judgement.entry} — {granted.judgement.reading}"
    )


# These two sit below the scope-extension section rather than among it, and
# the placement is the assertion's rather than taste: story-183's rule that no
# budget key is read for an extension is held by slicing this module's source
# between `def scope_extension_check` and `def repair_pass_extensions`, and a
# function reading a pass allowance inside that window is reported by it. What
# the rule says is still true — an extension reads no budget — and these read
# one because they are about an allowance rather than about an extension.
#: Which declaration key, which of the verdict's finding arrays, which count
#: on the state and which words name one pass. One row per pass rather than a
#: parameter per part, so a caller names the pass it is asking about and
#: nothing at a call site spells the four halves of one kind separately.
PASSES = {
    "correction_pass": ("correctable_findings", "correction_pass_count",
                        "correction pass"),
    "repair_pass": ("repairable_findings", "repair_pass_count",
                    "repair pass"),
}


def abandoned_routed_slugs(
    stage: dict, verdict: dict, state: RunState, routed_slugs=(), *, kind: str,
    include_own: bool = False,
) -> dict[str, str]:
    """The routed slugs the verdict named for the pass `kind` where that pass's
    allowance refuses to run, each with the reason, in the order the findings
    were named.

    A verdict that asks for a finding to be corrected or repaired and meets a
    spent allowance leaves that finding nowhere: the pass the verifier asked
    for cannot be run, the verdict named the slug so the accounting would read
    it as acted on, and the filing at completion skips anything already marked
    as answered. So the slugs are handed to the accounting through the seam a
    refused scope extension already uses, and the reason travels with each so
    the account in the completion report can say which allowance ran out.

    Decided from the state, the stage's own declarations and the verdict, all
    of which this reads and none of which it changes; whether the allowance is
    spent is `pass_allowance_spent` and the number is `pass_budget`, the same
    two readings the blocks that act branch on, so this and they cannot come
    to disagree about what a spent allowance is. A verdict that did not pass
    abandons nothing, because both pass blocks are on the passing route.

    **It is asked about one pass at a time, by whichever site can answer for
    that pass without predicting what the run will do next.** The ordering
    between the two blocks was transcribed here once, and the transcription
    was wrong twice in a way nothing could see. Writing a finding into the
    record as dealt with when nothing dealt with it is the class of false
    record this whole mechanism exists to remove, and a prediction made above
    the accounting does exactly that for every route that ends the run before
    the block it predicted — the findings are recorded as abandoned and no
    spent-budget event fires for them, so the count and the accounting
    disagree. The clean-clone check was the first such route: it sits between
    the two blocks and takes a failed check away before the repair block is
    reached, which is why the repair pass's question is asked **at its block**,
    where it amends the accounting the seam above already wrote. Two
    escalations were the second: a malformed verdict and a correctable
    category the routing table does not define each ended the run between the
    accounting and the correction block. Those were moved **above** the
    accounting instead, so the correction pass's question can still be asked
    there — and the reason it is safe there is now a property of the code
    rather than a claim made here, since every refusal that could stand
    between is made before anything about the verdict is recorded.

    `include_own` adds the findings the checking stage raised itself, keyed
    by their own keys, so one a spent allowance leaves reaches the accounting
    and the backlog like a routed one. False by default, so a caller asking
    about the routed findings alone is answered exactly as before.
    """
    findings_key, count_field, name = PASSES[kind]
    if verdict.get("status") != "passed":
        return {}
    declaration = stage.get(kind) or {}
    findings = verdict.get(findings_key) or []
    if not pass_allowance_spent(declaration, findings,
                                getattr(state, count_field)):
        return {}
    return _abandoned_among(
        findings, routed_slugs,
        f"the {name} allowance of {pass_budget(declaration)} was already "
        f"spent, so no pass could be run for it",
        include_own=include_own,
    )


def _abandoned_among(findings, routed_slugs, reason: str, *,
                     include_own: bool = False) -> dict[str, str]:
    """The routed slugs a set of abandoned findings' locations name, each with
    `reason`, first naming winning — and, where `include_own`, the own key of
    each finding that names no routed slug.

    Decided by `names_a_slug`, the one rule `refused_routed_slugs` is decided
    by, so a refusal and an abandonment cannot disagree about which routed
    finding a verdict entry was about.
    """
    named: dict[str, str] = {}
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        location = finding.get("location")
        for slug in routed_slugs:
            if (isinstance(slug, str) and slug and slug not in named
                    and story_inspection.names_a_slug(location, (slug,))):
                named[slug] = reason
        if include_own:
            own = story_inspection.own_finding_key(finding, routed_slugs)
            if own and own not in named:
                named[own] = reason
    return named


# --------------------------------------------------------------------------
# A finding whose fix an existing source settles is repaired under a decision
#
# A fix often needs a choice between two or three reasonable designs that the
# approved plan never made, and where an existing source already settles it —
# a repository standard, a configured architecture document, the way this
# codebase already solves the same problem — sending the finding to the
# backlog costs a planning conversation, a run, a review and a merge to recover
# an answer that was written down. So a repairable finding may carry a
# `decision`: the question, the answer, the source that settles it, why this
# answer rather than another, how sure the verifier is and how costly a wrong
# answer would be to undo. What the coordinator does with one is three things,
# each in one place and none a second path:
#
# - A decision whose source is absent or records no words is refused here,
#   through the seam a refused scope extension takes: the finding and every
#   finding sharing its routed slug leave the pass, the refusal is one event,
#   and the finding is left with the refusal as its ground — filed at
#   completion unless a later verdict of the attempt names it in an accepted
#   entry, which decides it as for any left finding, since a refused decision
#   owes no file. It is deliberately not refused as a malformed verdict,
#   because sending the verdict back for a missing source invites a source
#   written to satisfy the check.
# - A decision a routed repair pass carries is recorded as one event per
#   finding, appended where the pass record is written, so a spent allowance, a
#   refusal or a correction pass's deferral records nothing, and a run resumed
#   inside the pass — which re-enters without routing again — records nothing
#   twice. The cross-run projection writes it to the decision log.
# - The verification that pass returns to may reject a decision. Each
#   rejection naming a decision the live pass record carries is one event of
#   its own, the decision's record is never rewritten, and a finding whose
#   decision is rejected is handed to the accounting with the rejection as its
#   ground: it is left unless that verification or a later one of the attempt
#   repairs it again in an accepted repairable finding carrying a decision — a
#   repair carrying none is the restoring the rejection asks for. A finding
#   the checking stage raised itself is followed by its own key on the same
#   terms and, if the run leaves it, filed from the classification it carries.
#   For a decision citing a source the coordinator does not undo the
#   change: it cannot tell what later work leans on it, and a tree it changed
#   after the verification would be a tree nothing verified. Undoing it is
#   that verification's job, with the routes it already has.
#
# One exception rides on the same decision field, and its own section below
# states it: a decision marked as resting on code this story's own branch
# added (`rests_on_story_code`) needs no existing source. It is refused at
# verdict time where its repair could never stand, its pass is entered only
# after a checkpoint commit, its repair is compared against that checkpoint
# and recorded only once it stood and was committed, and its rejection is
# rolled back by the coordinator — which can undo that change, because the
# checkpoint says exactly what the tree was before it.
#
# The independence this buys is weak and is stated as such: the verifier
# decides, the owning stage repairs, and a second invocation of the same stage
# judges the decision. The safety is that a decision names a source a reviewer
# can open — or, resting on the story's own code, a repair commit the harness
# proved stayed on the story's own lines — and is visible in a record that
# outlives the run. Nothing routes on confidence or blast_radius; they are
# recorded so a reviewer can read the risky decisions first.


#: The field a repairable finding carries to record the decision its fix
#: rests on.
DECISION = "decision"

#: The verdict's field naming the decisions the live repair pass carried that
#: the verification rejects.
REJECTED_DECISIONS = "rejected_decisions"


def decision_of(finding) -> dict | None:
    """The decision a repairable finding carries, or None where it carries
    none the coordinator can read as one. Defensive in the shape every reader
    of a verdict here is.
    """
    if not isinstance(finding, dict):
        return None
    decision = finding.get(DECISION)
    return decision if isinstance(decision, dict) else None


def decision_names_a_source(decision: dict) -> bool:
    """Whether a decision names a source that records words: present, a
    string, and not blank. The whole of what the sourceless refusal turns on,
    and true of every decision the coordinator accepts — a decision resting on
    the story's own code included, whose source names that new code in words.
    """
    source = decision.get("source")
    return isinstance(source, str) and bool(source.strip())


@dataclass(frozen=True)
class RefusedDecision:
    """One finding the coordinator took out of a pass because the decision
    its fix rests on names no source: the finding as the verdict carried it,
    the stage its category resolved to, and the finding that carried the
    decision — the finding itself, or the one whose routed slug it shares.

    `ground` is empty for the refusal of a decision naming no source, and
    otherwise says which refusal of a decision resting on the story's own code
    this was: the cut point could not be established, a file of the fix holds
    no line the story added, another finding of the verdict names a file of
    the fix, the checkpoint could not be made, or the repair touched older
    code. Each is worded once, by `decision_refusal_reason`.
    """

    finding: dict
    stage: str
    decided: dict
    ground: str = ""


def decision_check(
    check: ScopeExtensionCheck, routes: dict, routed_slugs=(), *,
    story_code: "StoryCode | None" = None,
) -> ScopeExtensionCheck:
    """`check` with every finding whose fix rests on a decision naming no
    source moved from accepted to refused.

    Decided over what the extension bounds accepted, so a finding is refused
    once, by whichever bound applied first. A finding carrying a sourceless
    decision is refused, and so is every accepted finding whose location names
    a routed slug the decided finding's location names: a refused decision
    takes every file of its fix out of the pass, which is where this differs
    from a refused extension, whose accepted siblings still route. A decided
    finding naming no routed slug — one the verifier raised itself — is
    refused alone. Its location names a slug of the verifier's own, which the
    findings of a fix of its own spanning files share, but the coordinator
    holds only the routed slugs, so nothing it can read ties those files
    together: a sibling sharing that slug still routes unless it carries a
    sourceless decision itself. That holds of a decision without the mark; one
    carrying it, as the paragraph below says, takes those siblings with it.

    A finding whose category the routing table does not define is left
    accepted, on the terms `scope_extension_check` states: the routing that
    follows escalates naming the category, and a refusal here would hide it
    behind a stage it could not name. A check refusing no decision is
    returned as it was given.

    A decision carrying the mark that it rests on the story's own code is
    refused here too, before anything is spent on it, through the same seam
    and with every finding of its fix, where its repair could never stand:
    `story_code` is what the coordinator established about the story's own
    code for this verdict, and None — or a cut point it could not establish —
    refuses every such decision. A file of the fix git could not read at the
    cut, or compare against it, refuses it, naming git's error; so does a file
    of the fix that already exists and holds no line the story added, and a
    repairable finding of the verdict outside the fix that names a file of the
    fix. The fix here
    is the decided finding and every finding whose location names the same
    slug — the routed slug, or, for a finding the verifier raised itself, the
    slug of its own its classification carries — and that is the fix such a
    decision takes with it when it is refused for naming no source as well. A
    decision without the mark is accepted or refused exactly as before.
    """
    def stage_of(finding) -> str | None:
        route = routes.get(finding.get("category")) if isinstance(finding, dict) else None
        return route.get("stage") if isinstance(route, dict) else None

    grounds: list[tuple[dict, str]] = [
        (finding, "") for finding in check.accepted
        if stage_of(finding) is not None
        and (decision := decision_of(finding)) is not None
        and not decision_names_a_source(decision)
    ]
    for finding in check.accepted:
        if stage_of(finding) is None or any(finding is one for one, _ in grounds):
            continue
        if story_code_mark(decision_of(finding)) is None:
            continue
        ground = story_code_refusal_ground(
            finding, check.accepted, routed_slugs, story_code
        )
        if ground:
            grounds.append((finding, ground))
    if not grounds:
        return check
    taken: dict[int, RefusedDecision] = {}
    for decided, ground in grounds:
        # A decision carrying the mark takes the findings sharing the slug of
        # its own with it on every ground, the sourceless one included, since
        # the fix of a decision on the story's own code is read that way; one
        # without the mark is refused alone, as before.
        in_fix = _fix_membership(
            decided, routed_slugs,
            own=story_code_mark(decision_of(decided)) is not None,
        )
        for finding in check.accepted:
            if id(finding) in taken or stage_of(finding) is None:
                continue
            if in_fix(finding):
                taken[id(finding)] = RefusedDecision(
                    finding, stage_of(finding), decided, ground)
    return ScopeExtensionCheck(
        accepted=[one for one in check.accepted if id(one) not in taken],
        refused=list(check.refused) + [
            taken[id(one)] for one in check.accepted if id(one) in taken
        ],
    )


def decision_refusal_reason(refused: RefusedDecision) -> str:
    """The one wording of a refused decision: what its event says and what
    the accounting records as the declined finding's reason.
    """
    finding = refused.finding
    decided = refused.decided
    question = (decision_of(decided) or {}).get("question")
    if refused.ground:
        part = (
            "" if decided is finding else
            f" — it is part of the fix the decision on "
            f"{decided.get('location')} would have made —"
        )
        return (
            f"decision refused for {finding.get('location')}: {refused.stage} "
            f"may not change {finding.get('path')} for this pass{part} because "
            f"the decision it rests on ({question}) rests on this story's own "
            f"code and {refused.ground}, so the finding goes to the backlog"
        )
    because = (
        "the decision it rests on names no source that settles its question"
        if decided is finding else
        f"it is part of the fix the decision on {decided.get('location')} "
        f"would have made, and that decision names no source that settles "
        f"its question"
    )
    return (
        f"decision refused for {finding.get('location')}: {refused.stage} "
        f"may not change {finding.get('path')} for this pass because "
        f"{because} ({question}), so the choice is left for a person to make"
    )


def _decision_refused(
    run_dir: Path, stage_name: str, refused: RefusedDecision
) -> None:
    """One event per finding a refused decision took out of the pass, so the
    refusal is reconstructable from events.log alone. Nothing reaches the
    decision log for it: the kind is named by no log.
    """
    append_event(
        run_dir,
        refusal_reason(refused),
        kind="decision-refused",
        stage=stage_name,
    )


def _decision_recorded(run_dir: Path, stage_name: str, finding: dict, *,
                       checkpoint: str = "", repair_commit: str = "") -> None:
    """Record one decision a routed repair pass carries.

    The one place a decision becomes a record. A decision citing an existing
    source is recorded from the repair block's routing branch, where the pass
    record is written, and its record carries none of the fields below. A
    decision resting on the story's own code is recorded only once its repair
    has been compared against the checkpoint and stood, from
    `check_story_code_repairs`, and its record carries the mark beside the
    checkpoint and repair commits. The entry carries the decision's own words,
    and the cross-run projection writes them to the decision log under the
    story's segment, where they outlive the run directory. `stage_name` is
    the stage whose verdict made the decision.
    """
    decision = decision_of(finding) or {}
    location = finding.get("location")
    mark = story_code_mark(decision)
    settled = (
        f"resting on this story's own code ({mark}), its repair committed as "
        f"{repair_commit or 'no commit of its own'} on checkpoint {checkpoint}"
        if mark else f"settled by {decision.get('source')}"
    )
    append_event(
        run_dir,
        f"decision recorded for {location}: {decision.get('question')} — "
        f"answered {decision.get('answer')}, {settled} (confidence "
        f"{decision.get('confidence')}, blast radius "
        f"{decision.get('blast_radius')})",
        kind="decision-recorded",
        stage=stage_name,
        finding=location,
        question=decision.get("question"),
        answer=decision.get("answer"),
        source=decision.get("source"),
        rationale=decision.get("rationale"),
        confidence=decision.get("confidence"),
        blast_radius=decision.get("blast_radius"),
        rests_on_story_code=mark,
        checkpoint=(checkpoint or None) if mark else None,
        repair_commit=(repair_commit or None) if mark else None,
    )


def _decision_rejected(
    run_dir: Path, stage_name: str, finding: dict, reason: str
) -> None:
    """Record one rejection of a decision the live repair pass carried, as a
    record of its own naming the decision by its finding and its question,
    with the verification's reason. The decision's own record is not
    touched.
    """
    question = (decision_of(finding) or {}).get("question")
    location = finding.get("location")
    append_event(
        run_dir,
        f"decision rejected for {location}: {question} — {reason}",
        kind="decision-rejected",
        stage=stage_name,
        finding=location,
        question=question,
        rejection=reason,
    )


def decision_rejection_reason(finding: dict, reason: str) -> str:
    """The ground a routed finding whose decision was rejected is left on, as
    the accounting records it and the completion report names it.
    """
    question = (decision_of(finding) or {}).get("question")
    return (
        f"the verification this repair returned to rejected the decision it "
        f"rested on ({question}): {reason}"
    )


def judge_rejections(
    run_dir: Path,
    stage_name: str,
    stages: list[dict],
    state: RunState,
    attempt: int,
    verdict: dict,
    routed_slugs=(),
    *,
    recording: bool = True,
) -> dict[str, str]:
    """Record each rejection the verdict makes of a decision the repair pass
    it returned from carried, and return the routed slugs whose decision was
    rejected, each with the ground it is left on.

    The facts and the record of them are separate: with `recording` false
    nothing is written — no rejection event, no decision record, no note —
    and the same rejections are returned. That is how a re-run of a
    clean-clone check, whose replayed verdict was judged and recorded on the
    run's first pass through it, works the rejections out again so the
    accounting it writes once the check passes is given the grounds a
    first-time run gives it, without writing any of them a second time.

    The pass the verdict returned from is the live repair pass record, read
    through `_live_pass_record` on the terms every reader of a pass record
    takes, and it is read here because this runs when the verdict is judged —
    before any new pass routes and before the accounting. A rejection is
    matched only against the decisions that record carries, by
    `story_inspection.entry_names_key` over each decided finding — its location,
    or the slug of its own its classification carries — the reading the
    accounting names a finding by, so a later verification, which sees the
    tree but not that record, cannot reject an earlier pass's decision.

    Each match is one decision-rejected event. A rejection naming no decision
    the pass carried — or made where no repair pass is live — is said in the
    run's events as a note, records nothing in the decision log, and changes
    no accounting. The keys returned are the routed slugs a matched finding's
    location names, or the finding's own key where it names none — a decided
    finding the checking stage raised itself — and are handed to the
    accounting with the rejection as their ground. They leave the finding
    unless this verdict or a later one of the attempt names it in an accepted
    repairable finding carrying a decision: a repair naming it with no
    decision is the restoring a rejection asks for, and is not a fresh
    repair. The accounting decides that; this only reports the rejections.
    Putting a rejected decision's change back is not done here either: for a
    decision resting on the story's own code `roll_back_rejected_story_code`
    does it from the checkpoint, and for one citing a source it is the
    verification's to do.

    A record the state says exists and that cannot be read raises, as it does
    for every reader of a pass record.
    """
    entries = verdict.get(REJECTED_DECISIONS) if isinstance(verdict, dict) else None
    if not entries:
        return {}
    declared = repair_pass_declaration(stages).get("result")
    record = _live_pass_record(
        run_dir, declared, state.repair_pass_count, state, attempt
    )
    findings = (record.parsed.get("findings") or []) if record else []
    carried = [finding for finding in findings
               if decision_of(finding) is not None]
    rejected: dict[str, str] = {}
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        slug, reason = entry.get("slug"), entry.get("reason")
        if not (isinstance(slug, str) and slug) or slug in seen:
            continue
        seen.add(slug)
        reason = reason if isinstance(reason, str) else ""
        matched = [
            finding for finding in carried
            if story_inspection.entry_names_key(finding, slug)
        ]
        if not matched:
            if not recording:
                continue
            where = ("the repair pass this verification returned from"
                     if record is not None else
                     "any repair pass this verification returned from")
            append_event(
                run_dir,
                f"rejection of {slug} names no decision {where} carried, so "
                f"nothing was recorded and no accounting changed: {reason}",
                stage=stage_name,
            )
            continue
        for finding in matched:
            if recording:
                _decision_rejected(run_dir, stage_name, finding, reason)
            for routed in routed_slugs:
                if (isinstance(routed, str) and routed and routed not in rejected
                        and story_inspection.names_a_slug(
                            finding.get("location"), (routed,))):
                    rejected[routed] = decision_rejection_reason(finding, reason)
            # A decided finding the checking stage raised itself is left by its
            # own key on the same terms, so it is filed from its classification
            # rather than disappearing.
            own = story_inspection.own_finding_key(finding, routed_slugs)
            if own and own not in rejected:
                rejected[own] = decision_rejection_reason(finding, reason)
    return rejected


# --------------------------------------------------------------------------
# A decision resting on the story's own code
#
# A decision citing an existing source is the rule above. Beside it is one
# exception: a choice about code this story's own branch added — the
# unfinished edge of a feature the run wrote — may be made by the verifier
# with no existing source, marked as resting on the story's own code, because
# the code the choice builds on is the story's and the fix stays on it. The
# harness does not take the verifier's word that the fix stays there; it
# proves it from the change.
#
# What a line the story added means is decided against the commit the story
# branch was cut from — the merge base of the run's resolved base and the
# story branch — never the base's current tip, so a line the base changed
# after the cut is never counted as the story's. A file absent at that commit
# is the story's throughout. That commit is established by `story_cut_point`
# alone, and the claim-support check reads it too.
#
# Before a repair pass carrying such a decision is entered, the coordinator
# commits the tree as a checkpoint and records, for each file of the fix, the
# lines the story added as the checkpoint holds them. Once every stage owning
# a file of the fix has taken its turn, the repair is compared against the
# checkpoint: every line it deleted or rewrote must be one the story added,
# and every line it inserted must sit directly beside one, or be in a file
# absent at the cut. A repair that stands becomes a commit of its own and only
# then is its decision recorded; one that does not is put back to the
# checkpoint, its decision refused, and its finding sent to the backlog. A
# decision the returning verification rejects is rolled back the same way, as
# a commit of its own, before the clean-clone check runs on that verdict.
#
# The commits made here carry a marker of their own, recognised by
# `mid_run_story`, which neither completion_commits nor escalated_story takes
# for theirs. Every one is an event, and the pass record says what was done,
# so a resumed run neither checkpoints twice nor checks, commits, records or
# rolls back a repair a second time.
# --------------------------------------------------------------------------


#: The field a decision carries to say it rests on code this story's own
#: branch added rather than on an existing source. Presence-as-signal: its
#: words name the code the choice builds on.
STORY_CODE_MARK = "rests_on_story_code"

#: The pass record's field holding the checkpoint, the cut point and each
#: such fix with the lines the story added per file and what became of it.
STORY_CODE = "story_code"

#: The field a file's entry in that record carries git's error in, where git
#: could not read the file at the checkpoint or the cut or compare the two
#: when the record was written. A fix with such a file does not stand.
READ_PROBLEM = "read_problem"

#: The marker every commit the coordinator makes partway through a run
#: carries at the head of its subject. It is not the completion subject's
#: shape and not the escalation's or the pause's marker, so none of those
#: recognitions takes one of these commits for theirs.
MID_RUN_COMMIT_MARKER = "l5 mid-run:"

#: A mid-run commit's subject, written once so the composition and
#: `mid_run_story` are one fact.
MID_RUN_SUBJECT_TEMPLATE = f"{MID_RUN_COMMIT_MARKER} {{story_id}} {{what}}"

#: Where the run directory keeps the versions of a repair the coordinator
#: undid, as the revert check keeps the edits it undoes.
STORY_CODE_UNDONE_DIR = "story-code-undone"


def story_code_mark(decision) -> str | None:
    """The mark a decision carries that it rests on the story's own code —
    its words, stripped — or None where it carries none the coordinator can
    read as one.
    """
    if not isinstance(decision, dict):
        return None
    mark = decision.get(STORY_CODE_MARK)
    if isinstance(mark, str) and mark.strip():
        return mark.strip()
    return None


def mid_run_commit_subject(story_id: str, what: str) -> str:
    """The subject of a commit the coordinator makes partway through a run."""
    return MID_RUN_SUBJECT_TEMPLATE.format(story_id=story_id, what=what)


def mid_run_story(subject: str) -> str | None:
    """The story id a mid-run commit's subject names, or None.

    The one recognizer for the commits the coordinator makes partway through
    a run — a checkpoint, a repair, a roll-back — built from
    `MID_RUN_SUBJECT_TEMPLATE` as `escalated_story` is built from its own, so
    a reader of a story's history asks this rather than spelling the marker.
    """
    pattern = re.escape(MID_RUN_SUBJECT_TEMPLATE)
    pattern = pattern.replace(re.escape("{story_id}"), r"(?P<story_id>\S+)")
    pattern = pattern.replace(re.escape("{what}"), r"\S.*")
    match = re.fullmatch(pattern, (subject or "").strip())
    return match.group("story_id") if match else None


@dataclass(frozen=True)
class CutPoint:
    """The commit the story branch was cut from, or why it is not known.

    `commit` is empty exactly where `reason` is not.
    """

    commit: str = ""
    reason: str = ""


def story_cut_point(target_root: Path, base: str, branch: str = "HEAD") -> CutPoint:
    """The commit the story branch was cut from: the merge base of the run's
    resolved base and the story branch.

    The one place that commit is established. Never the base's current tip —
    a line the base changed after the cut is not the story's. Reads only, and
    answers with a reason rather than raising where either ref does not
    resolve or git cannot name a merge base.
    """
    for ref in (base, branch):
        if not ref or _git(target_root, "rev-parse", "--verify", "--quiet",
                           f"{ref}^{{commit}}").returncode != 0:
            return CutPoint(reason=(
                f"'{ref}' does not resolve, so the commit the story branch was "
                f"cut from cannot be established"
            ))
    merged = _git(target_root, "merge-base", base, branch)
    commit = merged.stdout.strip() if merged.returncode == 0 else ""
    if not commit:
        return CutPoint(reason=(
            f"git names no merge base of '{base}' and '{branch}', so the commit "
            f"the story branch was cut from cannot be established"
        ))
    return CutPoint(commit=commit)


@dataclass(frozen=True)
class StoryLines:
    """What the story added to one file, as one revision of it holds it.

    `exists` is whether the file is there at that revision; `whole` is whether
    it was absent at the cut, which makes every line of it the story's; and
    `lines` is the line numbers, as that revision numbers them, that the
    comparison against the cut shows as added — written or rewritten by the
    story. `problem` is git's error where git could not read the file at the
    cut or at the revision, or could not compare the two: a failure, never
    read as the file being absent or holding no line the story added, so no
    line of such a file counts as the story's.
    """

    exists: bool
    whole: bool
    lines: frozenset = frozenset()
    problem: str = ""

    def is_storys(self, line: int) -> bool:
        """Whether one line, as this revision numbers it, is the story's."""
        return not self.problem and (self.whole or line in self.lines)

    def as_record(self) -> dict:
        """How the pass record gives it: git's error in a field of its own,
        `read_problem`, only where the reading failed.
        """
        record = {"exists": self.exists, "whole": self.whole,
                  "lines": sorted(self.lines)}
        if self.problem:
            record[READ_PROBLEM] = self.problem
        return record


_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _hunks(diff: str) -> list[tuple[int, int, int, int]]:
    """Each hunk of a zero-context diff as (old start, old count, new start,
    new count).
    """
    found = []
    for line in diff.splitlines():
        match = _HUNK.match(line)
        if match:
            found.append((
                int(match.group(1)),
                int(match.group(2)) if match.group(2) is not None else 1,
                int(match.group(3)),
                int(match.group(4)) if match.group(4) is not None else 1,
            ))
    return found


def _presence_at(target_root: Path, revision: str, path: str) -> tuple[bool, str]:
    """Whether a revision holds a path, and git's error where git could not
    say.

    Absent is answered only where git answered it: `git ls-tree` exiting 0
    and listing no entry of that name. Any other answer — a revision that does
    not resolve, a repository git cannot read — comes back as the error, with
    held false, and a caller treats it as a failure rather than as absence.
    """
    listed = _git(target_root, "ls-tree", "-z", revision, "--", path)
    if listed.returncode != 0:
        return False, ((listed.stderr or listed.stdout).strip()
                       or f"git ls-tree exited {listed.returncode}")
    for entry in listed.stdout.split("\0"):
        if entry.partition("\t")[2] == path:
            return True, ""
    return False, ""


def story_lines(target_root: Path, cut: str, path: str,
                revision: str | None = None) -> StoryLines:
    """What the story added to `path`, as `revision` holds it — the working
    tree where `revision` is None.

    Read from a zero-context comparison of the file at the cut against the
    file at `revision`: every line the comparison shows as added is the
    story's. A file absent at the cut is the story's throughout. Where git
    cannot read the file at the cut or at `revision`, or cannot make the
    comparison, the answer carries git's error as its `problem` and nothing
    else is read into it.
    """
    if revision is None:
        exists = (target_root / path).exists()
    else:
        exists, problem = _presence_at(target_root, revision, path)
        if problem:
            return StoryLines(exists=False, whole=False, problem=(
                f"git could not read whether {revision} holds it: {problem}"))
    at_cut, problem = _presence_at(target_root, cut, path)
    if problem:
        return StoryLines(exists=exists, whole=False, problem=(
            f"git could not read whether the cut {cut} holds it: {problem}"))
    if not at_cut:
        return StoryLines(exists=exists, whole=True)
    if not exists:
        return StoryLines(exists=False, whole=False)
    args = ["diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", cut]
    if revision is not None:
        args.append(revision)
    diff = _git(target_root, *args, "--", path)
    if diff.returncode != 0:
        return StoryLines(exists=True, whole=False, problem=(
            f"git could not compare it against the cut {cut}: "
            f"{(diff.stderr or diff.stdout).strip() or diff.returncode}"))
    lines: set[int] = set()
    for _old, _count, start, count in _hunks(diff.stdout):
        lines.update(range(start, start + count))
    return StoryLines(exists=True, whole=False, lines=frozenset(lines))


@dataclass(frozen=True)
class StoryCode:
    """What the coordinator established about the story's own code for one
    verdict, for `decision_check` to refuse a decision resting on it.

    `cut` is the commit the story branch was cut from, empty where `reason`
    says why it is not known; `lines` answers what the story added to a path
    as the working tree holds it; `findings` is every repairable finding of
    the verdict as the verifier wrote it.
    """

    cut: str
    reason: str
    lines: Callable[[str], StoryLines]
    findings: tuple = ()


def _fix_membership(decided: dict, routed_slugs=(), *, own: bool = False):
    """The predicate saying whether a finding is part of the fix a decided
    finding's decision would make: the decided finding itself, and every
    finding whose location names a routed slug the decided finding's location
    names — and, where `own` is set, the slug of its own a finding the
    verifier raised itself carries, which `own_finding_key` reads.
    """
    slugs = tuple(
        slug for slug in routed_slugs
        if isinstance(slug, str) and slug
        and story_inspection.names_a_slug(decided.get("location"), (slug,))
    )
    key = (story_inspection.own_finding_key(decided, routed_slugs)
           if own and not slugs else "")

    def member(finding) -> bool:
        if finding is decided:
            return True
        if not isinstance(finding, dict):
            return False
        if slugs and story_inspection.names_a_slug(finding.get("location"), slugs):
            return True
        return bool(key) and story_inspection.entry_names_key(finding, key)

    return member


def story_code_refusal_ground(decided: dict, accepted, routed_slugs,
                              story_code: StoryCode | None) -> str:
    """Why a decision resting on the story's own code could never stand, in
    words that complete `decision_refusal_reason`'s sentence, or "" where
    nothing refuses it at verdict time.
    """
    if story_code is None or not story_code.cut:
        reason = (story_code.reason if story_code is not None else
                  "no cut point was established for this verdict")
        return (f"the commit the story branch was cut from cannot be "
                f"established ({reason})")
    member = _fix_membership(decided, routed_slugs, own=True)
    fix = [finding for finding in accepted if member(finding)]
    paths = []
    for finding in fix:
        path = finding.get("path")
        if isinstance(path, str) and path and path not in paths:
            paths.append(path)
    for path in paths:
        lines = story_code.lines(path)
        if lines.problem:
            return (f"{path}, a file of its fix, could not be read against the "
                    f"commit the story branch was cut from — {lines.problem}")
        if lines.exists and not lines.whole and not lines.lines:
            return f"{path}, a file of its fix, holds no line the story added"
    for other in story_code.findings:
        if not isinstance(other, dict) or member(other):
            continue
        if other.get("path") in paths:
            return (f"{other.get('location')}, a repairable finding outside "
                    f"its fix, also names {other.get('path')}, a file of the "
                    f"fix")
    return ""


def story_code_fixes(findings, routed_slugs=()) -> list[tuple[dict, list]]:
    """Each finding of a routed pass carrying a decision resting on the
    story's own code, with every finding of its fix, in the pass's order.
    """
    fixes = []
    for decided in findings or ():
        if story_code_mark(decision_of(decided)) is None:
            continue
        member = _fix_membership(decided, routed_slugs, own=True)
        fixes.append((decided, [one for one in findings if member(one)]))
    return fixes


def older_line_touched(target_root: Path, checkpoint: str, path: str,
                       story: StoryLines) -> str:
    """Where a repair of `path` touched code older than the story, compared
    against the checkpoint, or "" where it stands.

    It stands when every line it deleted or rewrote is one the story had added
    as of the checkpoint, and every line it inserted sits directly beside such
    a line or is in a file absent at the cut — so a line slipped into the
    middle of older code counts as touching older code. The answer names the
    file and an older line it touched, as the checkpoint numbers it. Where the
    story's lines in the file could not be read when the pass record was
    written, no line of it can be shown to be the story's, so the repair does
    not stand and the answer names the file and git's error.
    """
    if story.problem:
        return (f"{path}, whose lines the story added could not be read when "
                f"the pass record was written: {story.problem}")
    if story.whole:
        return ""
    if not story.exists:
        if (target_root / path).exists():
            return (f"{path} line 1: the repair wrote a file the story had "
                    f"removed, which is older code")
        return ""
    diff = _git(target_root, "diff", "-U0", "--no-color", "--no-ext-diff",
                "--no-renames", checkpoint, "--", path)
    if diff.returncode != 0:
        return (f"{path}: the repair could not be compared against the "
                f"checkpoint: {diff.stderr.strip()}")
    for old, count, _start, _new_count in _hunks(diff.stdout):
        if count:
            for line in range(old, old + count):
                if not story.is_storys(line):
                    return (f"{path} line {line}, which the repair rewrote "
                            f"or deleted and the story did not add")
            continue
        beside = [line for line in (old, old + 1) if line >= 1]
        if not any(story.is_storys(line) for line in beside):
            return (f"{path} line {max(old, 1)}, beside which the repair "
                    f"inserted lines, and which the story did not add")
    return ""


@dataclass(frozen=True)
class MidRunCommit:
    """A commit the coordinator made partway through a run, or why it could
    not be made. `made` says whether a commit was written: a checkpoint of a
    tree with nothing uncommitted is the branch tip, and is not one.
    """

    commit: str = ""
    made: bool = False
    problem: str = ""


def make_checkpoint(target_root: Path, story_id: str, pass_number: int) -> MidRunCommit:
    """Commit the working tree on the story branch as the checkpoint a repair
    resting on the story's own code is compared against and put back to.

    Where nothing is uncommitted the branch tip is the checkpoint and no
    commit is made. A commit git cannot make is reported, never raised.
    """
    status = _git(target_root, "status", "--porcelain")
    if status.returncode != 0:
        return MidRunCommit(problem=(
            f"the working tree could not be read: {status.stderr.strip()}"))
    if status.stdout.strip():
        _git(target_root, "add", "-A")
        committed = _git(
            target_root, "commit", "-m",
            mid_run_commit_subject(
                story_id, f"checkpoint before repair pass {pass_number}"),
        )
        if committed.returncode != 0:
            _git(target_root, "reset", "-q")
            return MidRunCommit(problem=(
                f"git could not commit the checkpoint: "
                f"{(committed.stderr or committed.stdout).strip()}"))
        return MidRunCommit(commit=_revision(target_root), made=True)
    head = _revision(target_root)
    if not head:
        return MidRunCommit(problem="the branch tip could not be read")
    return MidRunCommit(commit=head)


def _commit_paths(target_root: Path, paths, subject: str) -> MidRunCommit:
    """Commit the changes to `paths` as one commit holding them and nothing
    else, or say why git would not.

    git refuses the whole set where any one pathspec matches nothing — `add`
    one matching nothing in the working tree or the index, `commit` one
    matching nothing in the index or the branch tip — so only the paths the
    working tree or the index holds are staged, and only those git then shows
    a staged change for against the branch tip are committed. A file a finding
    named that no stage wrote is left out rather than stopping the commit.
    Where nothing is left to stage or nothing shows a change, no commit is made
    and the branch tip is answered, made false.
    """
    paths = [path for path in paths if isinstance(path, str) and path]
    if not paths:
        return MidRunCommit(commit=_revision(target_root))
    indexed = _git(target_root, "ls-files", "-z", "--", *paths)
    if indexed.returncode != 0:
        return MidRunCommit(problem=(
            f"git could not list {', '.join(paths)} in the index: "
            f"{indexed.stderr.strip()}"))
    in_index = set(indexed.stdout.split("\0"))
    present = [path for path in paths
               if path in in_index or (target_root / path).exists()
               or (target_root / path).is_symlink()]
    if not present:
        return MidRunCommit(commit=_revision(target_root))
    added = _git(target_root, "add", "-A", "--", *present)
    if added.returncode != 0:
        return MidRunCommit(problem=(
            f"git could not stage {', '.join(present)}: {added.stderr.strip()}"))
    staged = _git(target_root, "diff", "--cached", "--name-only",
                  "--no-renames", "-z", "--", *present)
    if staged.returncode != 0:
        return MidRunCommit(problem=(
            f"git could not read what is staged of {', '.join(present)}: "
            f"{staged.stderr.strip()}"))
    changed = [name for name in staged.stdout.split("\0") if name]
    if not changed:
        return MidRunCommit(commit=_revision(target_root))
    committed = _git(target_root, "commit", "-m", subject, "--", *changed)
    if committed.returncode != 0:
        return MidRunCommit(problem=(
            f"git could not commit {', '.join(changed)}: "
            f"{(committed.stderr or committed.stdout).strip()}"))
    return MidRunCommit(commit=_revision(target_root), made=True)


def _restore_paths(target_root: Path, checkpoint: str, paths) -> str:
    """Put each path back to the checkpoint, removing one the checkpoint did
    not hold, answering "" or why it could not be done.

    A path is removed only where git answered that the checkpoint does not
    hold it. Where git could not say, or could not read the checkpoint's
    version, the path is left as it is and the answer is why: a put-back that
    cannot be made, never a removal.
    """
    for path in paths:
        destination = target_root / path
        try:
            held, problem = _presence_at(target_root, checkpoint, path)
            if problem:
                return (f"{path}: git could not read whether checkpoint "
                        f"{checkpoint} holds it, so it was neither restored "
                        f"nor removed: {problem}")
            if held:
                shown = subprocess.run(
                    ["git", "-C", str(target_root), "show",
                     f"{checkpoint}:{path}"],
                    capture_output=True,
                )
                if shown.returncode != 0:
                    return (f"{path} could not be read at the checkpoint: "
                            f"{shown.stderr.decode(errors='replace').strip()}")
                _make_directory(destination.parent)
                destination.write_bytes(shown.stdout)
            elif destination.exists() or destination.is_symlink():
                destination.unlink()
        except OSError as error:
            return f"{path} could not be put back to the checkpoint: {error}"
    return ""


def _story_code_checkpointed(run_dir: Path, stage_name: str, decided,
                             made: MidRunCommit) -> None:
    """One event per checkpoint: the commit the repairs resting on the story's
    own code that a pass carries are compared against and put back to, naming
    the decided findings it was taken for.
    """
    how = ("the coordinator committed the working tree"
           if made.made else
           "nothing was uncommitted, so the branch tip is the checkpoint")
    named = "; ".join(str(one.get("location")) for one in decided)
    append_event(
        run_dir,
        f"checkpoint {made.commit} taken before the repair pass carrying a "
        f"decision resting on this story's own code, for {named}: {how}",
        kind="story-code-checkpointed",
        stage=stage_name,
        finding=named,
        checkpoint=made.commit,
    )


def _story_code_repair_committed(run_dir: Path, stage_name: str, fix: dict,
                                 made: MidRunCommit) -> None:
    """One event per repair resting on the story's own code that stood: its
    commit, that nothing differed from the checkpoint so no commit was needed,
    or that git could not make it and the repair lands in the next. Only the
    first names a repair commit, so the event, the pass record and the decision
    record agree on whether there is one.
    """
    if made.problem:
        message = (
            f"the repair resting on this story's own code for "
            f"{fix.get('finding')} stands, but its commit could not be made, "
            f"so it lands in the next commit: {made.problem}"
        )
    elif made.made:
        message = (
            f"the repair resting on this story's own code for "
            f"{fix.get('finding')} stands against checkpoint "
            f"{fix.get('checkpoint')} and is committed as {made.commit}"
        )
    else:
        message = (
            f"the repair resting on this story's own code for "
            f"{fix.get('finding')} stands against checkpoint "
            f"{fix.get('checkpoint')}: nothing in its files differed from what "
            f"is already committed, so no commit was needed"
        )
    append_event(
        run_dir,
        message,
        kind="story-code-repair-committed",
        stage=stage_name,
        finding=fix.get("finding"),
        checkpoint=fix.get("checkpoint"),
        repair_commit=made.commit if made.made else None,
    )


def _story_code_rolled_back(run_dir: Path, stage_name: str, fix: dict,
                            made: MidRunCommit) -> None:
    """One event per decision resting on the story's own code whose repair was
    put back to its checkpoint because the returning verification rejected it.
    """
    what = (f"committed as {made.commit}" if made.made else
            "nothing differed from the checkpoint, so no commit was needed")
    append_event(
        run_dir,
        f"the repair resting on this story's own code for {fix.get('finding')} "
        f"was rolled back to checkpoint {fix.get('checkpoint')} after the "
        f"verification it returned to rejected its decision: {what}",
        kind="story-code-rolled-back",
        stage=stage_name,
        finding=fix.get("finding"),
        checkpoint=fix.get("checkpoint"),
        repair_commit=fix.get("repair_commit") or None,
    )


def story_code_record(target_root: Path, cut: str, checkpoint: str,
                      fixes, decided_by: str) -> dict:
    """The pass record's account of the decisions resting on the story's own
    code it carries: the checkpoint, the cut, and per fix the files with the
    lines the story added as the checkpoint holds them.
    """
    entries = []
    for decided, members in fixes:
        files: dict = {}
        for finding in members:
            path = finding.get("path")
            if isinstance(path, str) and path and path not in files:
                files[path] = story_lines(
                    target_root, cut, path, revision=checkpoint).as_record()
        entries.append({
            "finding": decided.get("location"),
            "decided_by": decided_by,
            "decided": decided,
            "stages": sorted({one.get("stage") for one in members
                              if isinstance(one.get("stage"), str)}),
            "findings": members,
            "files": files,
        })
    return {"checkpoint": checkpoint, "cut": cut, "fixes": entries}


def _story_lines_of(entry) -> StoryLines:
    """A file's entry in the pass record, read back as `StoryLines`."""
    entry = entry if isinstance(entry, dict) else {}
    problem = entry.get(READ_PROBLEM)
    return StoryLines(
        exists=bool(entry.get("exists")),
        whole=bool(entry.get("whole")),
        lines=frozenset(one for one in entry.get("lines") or ()
                        if isinstance(one, int)),
        problem=problem if isinstance(problem, str) else "",
    )


def _write_pass_record(run_dir: Path, declared: str, number: int,
                       record: dict) -> None:
    """Rewrite one repair pass record in place."""
    _write_text(
        run_dir / repair_pass_result_file(declared, number),
        json.dumps(record, indent=2) + "\n"
    )


def check_story_code_repairs(
    run_dir: Path, target_root: Path, stages: list[dict], state: RunState,
    attempt: int, stage_name: str, inspection_artifact: str | None,
    routed_slugs=(),
) -> str:
    """Compare each repair resting on the story's own code against its
    checkpoint, once the last stage owning a file of its fix has taken its
    turn, answering "" or the files a put-back git could not make.

    Called after `stage_name`'s own checks and before any suite run declared
    on it. A fix whose last owning stage is not `stage_name`, and one already
    checked, are left alone, so a resumed run checks nothing twice. A repair
    that stands is committed as a commit of its own holding exactly the fix's
    files, and only then is its decision recorded. One that does not — it
    touched a line older than the story, or a file of its fix carries git's
    error in `read_problem` because its story lines could not be read when the
    record was written — is put back to the checkpoint, the repair's own
    versions kept in the run directory, its decision refused through the seam
    the verdict-time refusals take, the accounting amended so the finding is
    left, and the pass record told why, so the verification the pass returns
    to reads it. A put-back that cannot be made is answered rather than passed
    over, so the caller stops the run naming the files: the tree would
    otherwise carry a change the check refused. A repair version that cannot
    be kept in the run directory is said in an event naming the path.
    """
    declared = repair_pass_declaration(stages).get("result")
    live = _live_pass_record(run_dir, declared, state.repair_pass_count,
                             state, attempt)
    if live is None:
        return ""
    record = live.parsed
    story = record.get(STORY_CODE)
    if not isinstance(story, dict):
        return ""
    names = [one["name"] for one in stages]
    checkpoint = story.get("checkpoint") or ""
    for fix in story.get("fixes") or ():
        if not isinstance(fix, dict) or fix.get("outcome"):
            continue
        owners = [one for one in fix.get("stages") or () if one in names]
        if not owners or max(owners, key=names.index) != stage_name:
            continue
        files = fix.get("files") or {}
        touched = ""
        unread = False
        for path, entry in files.items():
            lines = _story_lines_of(entry)
            unread = bool(lines.problem)
            touched = older_line_touched(target_root, checkpoint, path, lines)
            if touched:
                break
        # A file whose story lines git could not read when the record was
        # written cannot be shown to keep the repair on them, so the fix does
        # not stand, worded for that rather than as an older line touched.
        cause = ("the lines the story added to a file of the fix could not be "
                 "read, so the repair cannot be shown to stay on them"
                 if unread else "the repair touched code older than the story")
        decided = fix.get("decided") if isinstance(fix.get("decided"), dict) else {}
        if not touched:
            made = _commit_paths(
                target_root, list(files),
                mid_run_commit_subject(
                    state.story_id,
                    f"repair of {fix.get('finding')} on repair pass "
                    f"{record.get('pass')}"),
            )
            fix["outcome"] = "stood"
            fix["repair_commit"] = made.commit if made.made else ""
            if made.problem:
                fix["commit_problem"] = made.problem
            _write_pass_record(run_dir, declared, state.repair_pass_count, record)
            fix = {**fix, "checkpoint": checkpoint}
            _story_code_repair_committed(run_dir, stage_name, fix, made)
            _decision_recorded(
                run_dir, str(fix.get("decided_by") or stage_name), decided,
                checkpoint=checkpoint,
                repair_commit=made.commit if made.made else "",
            )
            continue
        kept = run_dir / STORY_CODE_UNDONE_DIR / f"pass-{record.get('pass')}"
        for path in files:
            source = target_root / path
            if source.is_file():
                destination = kept / path
                try:
                    _make_directory(destination.parent)
                    _copy_into_run(source, destination)
                except OSError as error:
                    append_event(
                        run_dir,
                        f"the repair's own version of {path}, resting on this "
                        f"story's own code for {fix.get('finding')}, could not "
                        f"be kept at {destination.relative_to(run_dir)} in the "
                        f"run directory before the file was put back to "
                        f"checkpoint {checkpoint}: {error}",
                        stage=stage_name,
                    )
        problem = _restore_paths(target_root, checkpoint, list(files))
        fix["outcome"] = "undone"
        if problem:
            fix["reason"] = (
                f"{cause} — {touched} — "
                f"and putting the files of the fix back to checkpoint "
                f"{checkpoint} failed, so the run stops naming them: {problem}"
            )
        else:
            fix["reason"] = (
                f"{cause} — {touched} — "
                f"so every file of the fix was put back to checkpoint "
                f"{checkpoint}, its own versions kept under "
                f"{STORY_CODE_UNDONE_DIR}/ in the run directory, and the "
                f"finding goes to the backlog"
            )
        _write_pass_record(run_dir, declared, state.repair_pass_count, record)
        ground = (f"the lines the story added to a file of its fix could not "
                  f"be read: {touched}" if unread else
                  f"the repair touched older code: {touched}")
        undone: dict = {}
        for finding in fix.get("findings") or ():
            if not isinstance(finding, dict):
                continue
            same = (finding.get("location") == decided.get("location")
                    and finding.get("path") == decided.get("path"))
            refused = RefusedDecision(finding, str(finding.get("stage") or ""),
                                      finding if same or not decided else decided,
                                      ground)
            _decision_refused(run_dir, stage_name, refused)
            for key in _keys_named(finding, routed_slugs):
                undone.setdefault(key, refusal_reason(refused))
        if inspection_artifact and undone:
            story_inspection.record_undone_repairs(
                run_dir, artifact=inspection_artifact, attempt=attempt,
                undone=undone, findings=fix.get("findings") or ())
        if problem:
            return (f"the repair resting on this story's own code for "
                    f"{fix.get('finding')} did not stand ({cause}) and could "
                    f"not be put back to checkpoint {checkpoint}, so the tree "
                    f"would carry a change the check refused — "
                    f"{', '.join(files)}: {problem}")
    return ""


def checkpoint_story_code(
    run_dir: Path, target_root: Path, stage_name: str, state: RunState,
    routing: "RepairRouting", stage_names: list[str], base: str,
    inspection_artifact: str | None, attempt: int, routed_slugs=(),
) -> tuple["RepairRouting", dict | None]:
    """Take the checkpoint a repair pass carrying a decision resting on the
    story's own code is compared against, before any stage of it is entered.

    Answers the routing the pass goes ahead with and the pass record's account
    of the decisions it carries, or None where it carries none — in which case
    nothing is committed and the routing is returned as it was given. Where
    the checkpoint cannot be made, each such decision is refused, saying why,
    with every finding of its fix, the accounting amended, and the rest of the
    pass routes: the routing answered then carries the other findings alone,
    and none where nothing is left.
    """
    fixes = story_code_fixes(routing.resolved, routed_slugs)
    if not fixes:
        return routing, None
    cut = story_cut_point(target_root, base, state.branch)
    made = (make_checkpoint(target_root, state.story_id,
                            state.repair_pass_count + 1)
            if cut.commit else MidRunCommit(problem=cut.reason))
    if not made.problem:
        _story_code_checkpointed(
            run_dir, stage_name, [decided for decided, _ in fixes], made)
        return routing, story_code_record(
            target_root, cut.commit, made.commit, fixes, stage_name)
    ground = (f"the checkpoint its repair would be compared against could not "
              f"be made: {made.problem}")
    taken: list[dict] = []
    undone: dict = {}
    for decided, members in fixes:
        for finding in members:
            if any(finding is one for one in taken):
                continue
            taken.append(finding)
            refused = RefusedDecision(finding, str(finding.get("stage") or ""),
                                      decided, ground)
            _decision_refused(run_dir, stage_name, refused)
            for key in _keys_named(finding, routed_slugs):
                undone.setdefault(key, refusal_reason(refused))
    if inspection_artifact and undone:
        story_inspection.record_undone_repairs(
            run_dir, artifact=inspection_artifact, attempt=attempt,
            undone=undone, findings=taken)
    remaining = [one for one in routing.resolved
                 if not any(one is gone for gone in taken)]
    if not remaining:
        return RepairRouting(None, [], []), None
    return repair_destination(remaining, _routes_of(remaining), stage_names), None


def _routes_of(resolved) -> dict:
    """The routing table a resolved finding list implies: each category to
    the stage it already resolved to, so a narrowed pass re-resolves to the
    stages it had.
    """
    return {one.get("category"): {"stage": one.get("stage")}
            for one in resolved if isinstance(one, dict)}


def roll_back_rejected_story_code(
    run_dir: Path, target_root: Path, stages: list[dict], state: RunState,
    attempt: int, stage_name: str, verdict: dict,
) -> str:
    """Put back to its checkpoint each repair resting on the story's own code
    whose decision the verification it returned to rejects, as a commit of its
    own, answering "" or why a roll-back git could not make stops the run.

    Run after `judge_rejections` and before the clean-clone check on the same
    verdict, so the tree that check clones no longer carries the rejected
    change. Matched against the live repair pass record by the reading
    `judge_rejections` matches by. A fix already rolled back is not rolled
    back again. A rejection of a decision citing an existing source is left
    as it was: its change is the verification's to undo.

    A roll-back has two steps and the answer says which failed, naming the
    files and git's error. Where the files could not be put back, the tree
    would carry the change the verification rejected. Where they were put back
    and only the roll-back's commit could not be made, they are as the
    checkpoint held them, uncommitted, and only the commit is missing.
    """
    entries = verdict.get(REJECTED_DECISIONS) if isinstance(verdict, dict) else None
    if not entries:
        return ""
    declared = repair_pass_declaration(stages).get("result")
    live = _live_pass_record(run_dir, declared, state.repair_pass_count,
                             state, attempt)
    if live is None:
        return ""
    record = live.parsed
    story = record.get(STORY_CODE)
    if not isinstance(story, dict):
        return ""
    slugs = [entry.get("slug") for entry in entries
             if isinstance(entry, dict) and isinstance(entry.get("slug"), str)]
    checkpoint = story.get("checkpoint") or ""
    for fix in story.get("fixes") or ():
        if not isinstance(fix, dict) or fix.get("outcome") != "stood":
            continue
        if fix.get("rolled_back") is not None:
            continue
        decided = fix.get("decided") if isinstance(fix.get("decided"), dict) else {}
        if not any(story_inspection.entry_names_key(decided, slug)
                   for slug in slugs if slug):
            continue
        files = list((fix.get("files") or {}).keys())
        problem = _restore_paths(target_root, checkpoint, files)
        if problem:
            return (f"the repair resting on this story's own code for "
                    f"{fix.get('finding')} could not be rolled back to "
                    f"checkpoint {checkpoint}, so the tree would carry a "
                    f"change the verification rejected — {', '.join(files)}: "
                    f"{problem}")
        made = _commit_paths(
            target_root, files,
            mid_run_commit_subject(
                state.story_id,
                f"roll-back of {fix.get('finding')}, whose decision the "
                f"verification rejected"),
        )
        if made.problem:
            return (f"the files of the repair resting on this story's own code "
                    f"for {fix.get('finding')} — {', '.join(files)} — are back "
                    f"as checkpoint {checkpoint} held them, uncommitted, but "
                    f"the roll-back commit could not be made: {made.problem}")
        fix["rolled_back"] = made.commit if made.made else ""
        _write_pass_record(run_dir, declared, state.repair_pass_count, record)
        _story_code_rolled_back(run_dir, stage_name,
                                {**fix, "checkpoint": checkpoint}, made)
    return ""


# --------------------------------------------------------------------------
# What the accounting is told about one verdict
#
# The accounting decides what became of each finding by one rule, written once
# in story_inspection; what it is handed here are the facts that rule needs,
# each read through the reading the run already has for it: whether an entry
# names a slug through names_a_slug, whether a finding carries a decision
# through decision_of, which findings the bounds accepted off the check, which
# kind a refusal was off its own class, and which repairs a correction pass
# postponed off the live pass record through _live_pass_record. Nothing here
# decides what became of a finding, and nothing the accounting records is read
# back to route.
# --------------------------------------------------------------------------


def _keys_named(finding, routed_slugs=()) -> tuple[str, ...]:
    """The keys one verdict entry is about: the routed slugs its location
    names, or the key of the checking stage's own where it names none.
    """
    if not isinstance(finding, dict):
        return ()
    location = finding.get("location")
    routed = tuple(
        slug for slug in routed_slugs
        if isinstance(slug, str) and slug
        and story_inspection.names_a_slug(location, (slug,))
    )
    if routed:
        return routed
    own = story_inspection.own_finding_key(finding, routed_slugs)
    return (own,) if own else ()


def refusal_facts(
    check: ScopeExtensionCheck, routed_slugs=()
) -> tuple[tuple[str, ...], dict[str, list[str]]]:
    """Every key a refusal left, and the files a bound refused for each.

    A refused extension is a bound refusing one file of a fix, so its file is
    recorded against the finding and stays owed until a later verdict makes
    that very part. A refused decision takes the fix out of the pass on its
    own ground and owes no file: a later verdict naming the finding decides it
    as for any left finding. The kind is read off the refusal's own class.
    """
    keys: list[str] = []
    files: dict[str, list[str]] = {}
    for one in check.refused:
        for key in _keys_named(one.finding, routed_slugs):
            if key not in keys:
                keys.append(key)
            if isinstance(one, RefusedExtension):
                path = one.finding.get("path")
                if isinstance(path, str) and path:
                    files.setdefault(key, [])
                    if path not in files[key]:
                        files[key].append(path)
    return tuple(keys), files


def decided_keys(check: ScopeExtensionCheck, routed_slugs=()) -> tuple[str, ...]:
    """The keys the verdict names in an accepted repairable finding carrying
    a decision — what brings back a finding whose decision was rejected.
    """
    keys: list[str] = []
    for finding in check.accepted:
        if decision_of(finding) is None:
            continue
        for key in _keys_named(finding, routed_slugs):
            if key not in keys:
                keys.append(key)
    return tuple(keys)


def own_findings_of(
    routed_slugs=(), *sources, carried=(), routed_before=()
) -> dict[str, dict]:
    """The findings the checking stage raised itself, keyed by their own
    keys, as it wrote them — first source first and first finding winning.

    The sources are lists of verdict entries: the verdict's correctable and
    repairable findings as written. `carried` are lists of entries a live pass
    record carries — the repairs a live correction pass postponed, and the
    findings a live repair pass carried — read after the sources, so a finding
    a later verdict leaves without naming it again is still recorded in the
    words that described it.

    A carried entry is read against `routed_before` as well as
    `routed_slugs`: the slugs earlier stretches of a resumed run routed. A
    pass an earlier stretch routed that the resume carried into this stretch
    is live on the resumed stretch's first attempt, carrying entries that
    name that stretch's routed findings. Such an entry is the inspection's
    finding in the stretch that routed it, never a finding of the checking
    stage's own, and is keyed by nothing here. The verdict's own entries are
    read against `routed_slugs` alone, so a finding the checking stage raises
    under a slug an earlier stretch's inspection used is still its own.
    """
    found: dict[str, dict] = {}
    carried_routed = tuple(routed_slugs) + tuple(routed_before)
    for source, routed in [(one, routed_slugs) for one in sources] + [
        (one, carried_routed) for one in carried
    ]:
        for finding in source or ():
            key = story_inspection.own_finding_key(finding, routed)
            if key and key not in found:
                found[key] = finding
    return found


@dataclass(frozen=True)
class Postponement:
    """What a correction pass postponed and what the verification it returned
    to said about each: the postponed findings by key, the keys it asked for
    again, the keys it declined by name, and the keys it left unanswered.
    """

    findings: dict
    asked: tuple
    declined: tuple
    unanswered: tuple


def postponed_repairs(
    run_dir: Path,
    stage: dict,
    state: RunState,
    attempt: int,
    verdict: dict,
    routed_slugs=(),
) -> Postponement:
    """The repairs the live correction pass postponed, and how this verdict
    answered each.

    The record read is the live correction pass record, through
    `_live_pass_record` on the terms every reader of one takes: the pass this
    verification returned from, and only while its counts are the state's. A
    repair is asked for again where any entry the verdict wrote names its key,
    and declined where the verdict's declined_findings names it; one neither
    is unanswered. Whether an entry names a key is
    `story_inspection.entry_names_key`, the reading the accounting decides by,
    so a repair of the checking stage's own asked for again in an entry whose
    location does not spell its slug is still asked for again. Decided by the
    keys entries name, never by their prose. No live record, or one postponing
    nothing, postpones nothing.
    """
    correction = stage.get("correction_pass") or {}
    record = _live_pass_record(
        run_dir, correction.get("result"), state.correction_pass_count,
        state, attempt,
    )
    deferred = (record.parsed.get(DEFERRED_REPAIRABLE_FINDINGS) or []) if record else []
    findings: dict[str, dict] = {}
    for finding in deferred:
        for key in _keys_named(finding, routed_slugs):
            findings.setdefault(key, finding)
    entries = story_inspection.verdict_entries(verdict)
    declined_named = {
        entry.get("slug") for entry in (verdict.get("declined_findings") or [])
        if isinstance(entry, dict) and isinstance(entry.get("slug"), str)
    }
    asked, declined, unanswered = [], [], []
    for key in findings:
        if any(story_inspection.entry_names_key(entry, key) for entry in entries):
            asked.append(key)
        elif key in declined_named:
            declined.append(key)
        else:
            unanswered.append(key)
    return Postponement(findings, tuple(asked), tuple(declined), tuple(unanswered))


def sent_back_for_postponed(
    run_dir: Path, stage_name: str, state: RunState, attempt: int
) -> bool:
    """Whether this entry of the stage has already been sent back for an
    unanswered postponed repair, read off the self-route records this entry
    wrote — tries 1 to the live count — so it is sent back once.
    """
    for number in range(1, state.self_route_count + 1):
        path = run_dir / self_route_result_file(stage_name, attempt, number)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("failure") == UNANSWERED_POSTPONED_REPAIRS:
            return True
    return False


# --------------------------------------------------------------------------
# Ending a run so it can be resumed
#
# A successful run's work is durable: _complete commits it. An escalated run's
# was not, so it lived in the working tree and survived exactly until someone
# checked out another branch — a normal thing to do while deciding what to do
# about an escalation. Resume cannot recover what the harness did not preserve,
# so the escalation commits too.
#
# It commits the same way _complete does — `git add -A` on the working tree —
# and since story-021 that is an accurate statement about what the run
# produced rather than a loose one. Neither commit was changed to make it so:
# the clean-tree pre-flight above establishes that the tree held nothing the
# run did not produce *before* any stage ran, so staging everything and
# staging what the run produced are the same set. Staging less would be the
# regression — it would commit a tree no stage validated and silently drop a
# real change no record happened to name.
#
# The guarantee holds for every entry. A resume of a run whose process died is
# held to a clean tree too: nothing commits when a process dies, so its tree
# holds the run's unfinished work, and the pre-flight refuses the resume until
# the developer has committed what it should start from and discarded the
# rest. Only the harness's own record directories are left out of that
# question, and no stage may write the history among them.
#
# The escalation ends in *two* commits, and the second one is not bookkeeping
# for its own sake. Everything the escalation writes — state.json, both
# renderings of the event stream, the summary — has to be inside the commit,
# because a repository that tracks its run directory is otherwise left dirty by
# the very writes that record the escalation, and the checkout this exists to
# make safe is refused. But state.json records the sha of the commit it is
# committed in, and no commit can contain its own sha: the content is hashed
# into the identity being recorded. So the work is committed first, the sha of
# that commit is written to state.json, and a second commit carries the record
# on top. It is made even when it has nothing to add — a repository that
# ignores its run directory has nothing to record — so the branch an escalation
# leaves always has the same shape and the undo command named in the message
# can name one revision.
# --------------------------------------------------------------------------

#: Leads the escalation commit's subject. _complete's subject is
#: "<story-id>: <title>", so a subject beginning with a marker naming what the
#: commit is cannot be read as a completion in `git log --oneline`, in a PR
#: title, or by anyone scanning the branch.
ESCALATION_COMMIT_MARKER = "l5 escalated:"

#: How the escalation commit's changes are put back in the working tree. Named
#: in the body, because a developer deciding what to do about an escalation
#: should not have to work it out. Two revisions, because an escalation that
#: commits makes two commits — the work and the record of it — and both belong
#: back in the tree.
ESCALATION_UNDO_COMMAND = "git reset --mixed HEAD~2"

#: Leads the completion commit's body, and is what identifies a completion
#: commit on a branch. The subject alone cannot: "<story-id>: <title>" is a
#: shape any hand-written commit about the story can wear, and a pre-flight
#: that refused on it would refuse work the harness never did. The marker is
#: written by _complete and by nothing else, so a commit carrying both the
#: subject and this sentence is evidence that a run of this story finished.
COMPLETION_COMMIT_MARKER = "Implemented by the l5 harness story workflow."


def completion_commit_subject(story_id: str, title: str) -> str:
    """The completion commit's subject line.

    Extracted so the composition and the pre-flight that recognizes it are one
    fact: `completion_commits` matches on the prefix this builds, rather than
    on a second spelling of the same shape.
    """
    return f"{story_id}: {title}"


#: The paragraph the amended completion commit carries in addition to the
#: marker. Amending this story's escalation commit rewrites the only
#: trunk-visible record of the escalation, so what that record said has to
#: survive into the message replacing it: that the run escalated, that this
#: commit carries the whole working tree the escalation committed, and that
#: the escalation's undo command no longer describes the branch.
AMENDED_COMPLETION_NOTE = (
    "This run escalated before it finished, and this commit is that "
    "escalation's, amended rather than added to. It carries the whole "
    "working tree the escalation committed, and the escalation's undo "
    f"command ({ESCALATION_UNDO_COMMAND}) no longer applies to it."
)


def completion_commit_message(
    state: RunState, title: str, *, amended: bool = False
) -> str:
    """The completion commit's message: the story it finished, and by what.

    Without `amended` this is byte for byte what `_complete` composed inline
    before it was extracted. The subject names the story as a reader scanning
    the branch would want it named; the body is the single marker sentence,
    which is what makes the commit recognizable as a finished run's rather
    than as anyone's commit about the story.

    `amended` is for the one case in which `_complete` rewrites a commit
    instead of adding one — a clean tree standing on this story's own
    escalation commit, see `_complete`. It adds a paragraph *below* the
    marker: the subject and the marker sentence are unchanged, so the amended
    commit is recognised by exactly what recognises every other completion,
    and there is still one composition of both.
    """
    body = COMPLETION_COMMIT_MARKER
    if amended:
        body = f"{body}\n\n{AMENDED_COMPLETION_NOTE}"
    return (
        f"{completion_commit_subject(state.story_id, title)}\n"
        f"\n"
        f"{body}"
    )


#: What a squash merge writes before each folded commit's subject when it
#: composes the merge commit's body. Stripped before a line is compared
#: against the completion subject shape, so a completion that reaches the
#: trunk as one bullet of a squashed body is still recognised.
MERGE_BULLETS = ("* ", "- ")


def _completion_lines(message: str) -> Iterable[str]:
    """Each line of `message` in order, as the completion shape is compared
    against it.

    The line is stripped, and where it opens with one of `MERGE_BULLETS` that
    bullet is removed and what remains is stripped again. This is the one
    statement of how a line is tidied before the completion subject is looked
    for in it, so `_carries_completion_subject` and `finished_stories` read the
    same lines and cannot come to disagree about which shapes a completion
    may arrive in.
    """
    for line in message.splitlines():
        text = line.strip()
        for bullet in MERGE_BULLETS:
            if text.startswith(bullet):
                text = text[len(bullet):].strip()
                break
        yield text


def _carries_completion_subject(message: str, story_id: str) -> bool:
    """Whether any line of `message` names `story_id` in the completion shape.

    Any line rather than the subject line, because a merge method decides
    where a commit's subject ends up: a squash merge writes the pull request's
    title as the subject and the folded commits' messages into the body, so
    the completion subject arrives as a bulleted line partway down. The bullet
    is stripped before the comparison; nothing else about the line is
    tolerated, so a commit whose message merely mentions the story is not a
    completion.
    """
    prefix = completion_commit_subject(story_id, "")
    for text in _completion_lines(message):
        if text.startswith(prefix) and text != prefix:
            return True
    return False


def completion_commits(target_root: Path, branch: str, story_id: str) -> list[str]:
    """Commits reachable from `branch` that a finished run of `story_id` made.

    One "<abbrev sha> <subject>" line per match, newest first, and an empty
    list when there is nothing to say. A commit qualifies on two pieces of
    evidence together: a line of the completion shape for *this* story, and
    `COMPLETION_COMMIT_MARKER`. Neither alone is enough — the subject shape is
    one a hand-written commit can wear, and the marker without a line naming
    this story would report another story's run.

    Both are required *anywhere in the message*, subject and body together,
    rather than in particular fields of it, and that is what makes a
    squash-merged completion recognisable: a squash writes the pull request's
    title as the subject and the folded commits' messages into the body, so
    matching the completion subject against `%s` alone found nothing however
    the run had ended. Requiring both together still holds, so a commit
    carrying only the subject shape and one carrying only the marker are both
    rejected. Together with `_complete` amending this story's escalation
    commit rather than adding an empty one on top of it, no merge method can
    drop the completion any longer: a merge commit keeps it, a rebase has a
    non-empty commit to replay, and a squash folds its message into the body
    where this reads it.

    Reachability from the branch is the whole test, deliberately rather than
    `<base>..<branch>`. Being ahead of a base is no longer the same thing as
    having finished: since story-020 an escalation leaves two commits, so an
    ahead-of-base test would refuse every escalated resume. It is also base-
    free, which is what makes it still hold when the developer is standing on
    the story branch a completed run left them on.

    The target repository is only read: no commit, no branch, no checkout, no
    index change, no stash. A branch that does not exist, a root that is not a
    git repository, and a git invocation that fails all return an empty list —
    the check refuses only on positive evidence of finished work, the same
    one-directional bias `dirty_paths` and `unchanged_since_escalation` take.
    """
    found = []
    for sha, subject, body in _commit_records(target_root, branch):
        message = f"{subject}\n{body}"
        if COMPLETION_COMMIT_MARKER not in message:
            continue
        if not _carries_completion_subject(message, story_id):
            continue
        # The commit's real subject, not the line that matched: a squashed
        # completion's subject is the pull request's title, and that is what a
        # reader scanning the trunk sees.
        found.append(f"{sha} {subject}")
    return found


def _commit_records(target_root: Path, ref: str) -> list[tuple[str, str, str]]:
    """Every commit reachable from `ref` as (abbrev sha, subject, body), newest
    first.

    The one read of a ref's history both `completion_commits` and
    `finished_stories` make, so the two ask git the same question and parse the
    answer the same way. A ref that does not resolve, a root that is not a git
    repository and a git that fails all answer with no commits.
    """
    if _git(target_root, "rev-parse", "--verify", ref).returncode != 0:
        return []
    result = _git(target_root, "log", "--format=%h%x1f%s%x1f%b%x1e", ref)
    if result.returncode != 0:
        return []
    records = []
    for record in result.stdout.split("\x1e"):
        fields = record.strip("\n").split("\x1f")
        if len(fields) == 3:
            records.append((fields[0], fields[1], fields[2]))
    return records


def finished_stories(target_root: Path, ref: str) -> dict[str, list[str]]:
    """Which stories' finishing commits `ref` carries, answered in one pass.

    Each story id mapped to its "<abbrev sha> <subject>" lines, newest first —
    for every story id, exactly what `completion_commits(target_root, ref,
    story)` answers, and no story id for which it answers nothing. The
    recognition is the same function's, not a second spelling of it: the ref's
    history is read once through `_commit_records`, the commits considered are
    the ones carrying `COMPLETION_COMMIT_MARKER`, and a story is named only
    where `_carries_completion_subject` says the message carries its completion
    subject.

    Only story ids are named. A candidate is the text before a ": " on a line
    of such a commit, kept where the whole of it has the shape story ids are
    read with (`story_ids.STORY_NUMBER`) — so the line a squash folds into its
    body naming an escalation reason, or a sentence that happens to hold a
    colon, is not a story this ref finished, even where `completion_commits`
    asked about that text would find a commit.

    Asked story by story through `completion_commits`, the same question would
    cost one pass over the ref per story asked about; this is one pass.
    """
    # Imported here rather than at module scope: story_ids imports this module.
    import story_ids

    separator = completion_commit_subject("", "")
    found: dict[str, list[str]] = {}
    for sha, subject, body in _commit_records(target_root, ref):
        message = f"{subject}\n{body}"
        if COMPLETION_COMMIT_MARKER not in message:
            continue
        named: list[str] = []
        for text in _completion_lines(message):
            start = 0
            while True:
                at = text.find(separator, start)
                if at < 0:
                    break
                candidate = text[:at]
                if (candidate not in named
                        and story_ids.STORY_NUMBER.fullmatch(candidate)
                        and _carries_completion_subject(message, candidate)):
                    named.append(candidate)
                start = at + 1
        for story in named:
            found.setdefault(story, []).append(f"{sha} {subject}")
    return found


#: The escalation commit's subject, written once as a template so that the
#: composition below and the reader below it are one fact rather than two
#: spellings — the pairing `completion_commit_subject` already gives
#: `completion_commits`. `escalated_story` derives its own pattern from this
#: string, so a change to the subject's shape moves both halves together.
ESCALATION_SUBJECT_TEMPLATE = (
    f"{ESCALATION_COMMIT_MARKER} {{story_id}} stopped at {{stage}}"
)


def escalation_commit_subject(story_id: str, stage: str) -> str:
    """The escalation commit's subject line."""
    return ESCALATION_SUBJECT_TEMPLATE.format(story_id=story_id, stage=stage)


def escalated_story(subject: str) -> str | None:
    """The story id an escalation commit's subject names, or None.

    The pattern is built from `ESCALATION_SUBJECT_TEMPLATE` rather than written
    beside it, so what this reads is exactly what `escalation_commit_subject`
    writes. A subject of any other shape — a completion, a planning commit,
    anyone's commit about the story — is not an escalation and yields None.
    """
    pattern = re.escape(ESCALATION_SUBJECT_TEMPLATE)
    pattern = pattern.replace(re.escape("{story_id}"), r"(?P<story_id>\S+)")
    pattern = pattern.replace(re.escape("{stage}"), r"\S.*")
    match = re.fullmatch(pattern, subject.strip())
    return match.group("story_id") if match else None


def _head_escalated(target_root: Path) -> str | None:
    """The story id HEAD's subject names as an escalation, or None.

    Reads only, and answers None whenever it cannot establish otherwise — an
    unreadable HEAD, a root that is not a git repository, a subject of any
    other shape. `_complete` amends only on a positive answer, the same
    one-directional bias `completion_commits` and `dirty_paths` take: the cost
    of answering None is the empty commit the harness already wrote, and the
    cost of a false yes is a rewritten commit that was not this run's.
    """
    result = _git(target_root, "log", "-1", "--format=%s")
    if result.returncode != 0:
        return None
    return escalated_story(result.stdout.strip())


#: Leads a pause commit's subject, and is deliberately not
#: `ESCALATION_COMMIT_MARKER`: `escalated_story` builds its pattern from the
#: escalation's template, so a pause commit reusing that subject would be
#: reported as an escalation by `_head_escalated` and amended over by
#: `_complete`. A pause is not an escalation and its commit says so in the
#: first thing a reader of `git log --oneline` meets.
PAUSE_COMMIT_MARKER = "l5 paused:"

#: How a pause commit's changes are put back in the working tree. Two
#: revisions, for the reason the escalation's undo command names two: a pause
#: that commits makes the same two commits — the run's own record of the pause,
#: and the work on top of it.
PAUSE_UNDO_COMMAND = "git reset --mixed HEAD~2"

#: The pause commit's subject, written once so the composition below and
#: `paused_story` are one fact rather than two spellings — the pairing
#: `ESCALATION_SUBJECT_TEMPLATE` already gives the escalation. The slot
#: `waiting_for` names what the run is waiting for, because a run pauses for
#: either of two reasons and its subject should say which; `paused_story` reads
#: the slot wildcarded, so it recognises a pause of either kind.
PAUSE_SUBJECT_TEMPLATE = (
    f"{PAUSE_COMMIT_MARKER} {{story_id}} waiting for {{waiting_for}} "
    f"at {{stage}}"
)

#: What a run paused because capacity ran out is waiting for, as its pause
#: commit's subject says it.
WAITING_FOR_CAPACITY = "capacity"

#: What a run paused because its agent could not log in is waiting for.
WAITING_FOR_A_LOGIN = "a login"

#: The heading of the section in the harness's own README that says how runs
#: log in. It is the harness's README and not the target's: the harness runs
#: from its own checkout against other repositories, so a bare "the README"
#: in a target's console, events.log or pause commit would read as that
#: target's README, which has no such section.
LOGIN_SECTION_HEADING = "How runs log in"

#: Where a developer is pointed to give runs a login that does not lapse
#: mid-run, named once so every text a login pause writes points at the same
#: place. It names the harness by the name its README carries and the section
#: by its heading, and no path, since where the harness is checked out is a
#: fact about one machine.
LOGIN_GUIDANCE = (
    f'the section "{LOGIN_SECTION_HEADING}" in the README of the level-five '
    f"(l5) harness, which says how to give runs a long-lived token and where "
    f"to keep it"
)


def pause_commit_subject(
    story_id: str, stage: str, waiting_for: str = WAITING_FOR_CAPACITY
) -> str:
    """The pause commit's subject line."""
    return PAUSE_SUBJECT_TEMPLATE.format(
        story_id=story_id, stage=stage, waiting_for=waiting_for
    )


def paused_story(subject: str) -> str | None:
    """The story id a pause commit's subject names, or None.

    The counterpart of `escalated_story`, and the reason there are two readers
    rather than one: each answers for its own kind only, so a pause commit is
    never read as an escalation and an escalation commit is never read as a
    pause. The pattern is built from `PAUSE_SUBJECT_TEMPLATE`, with what the
    run is waiting for wildcarded, so what this reads is exactly what
    `pause_commit_subject` writes for a pause of either kind.
    """
    pattern = re.escape(PAUSE_SUBJECT_TEMPLATE)
    pattern = pattern.replace(re.escape("{story_id}"), r"(?P<story_id>\S+)")
    pattern = pattern.replace(re.escape("{waiting_for}"), r".+?")
    pattern = pattern.replace(re.escape("{stage}"), r"\S.*")
    match = re.fullmatch(pattern, subject.strip())
    return match.group("story_id") if match else None


def resume_command(story_id: str) -> str:
    """The `l5-run` command a run's own texts name to continue it.

    Composed by `brief_key.run_arguments`, the one composition of the arguments
    that name a story to `l5-run`. The coordinator reads no other story, so it
    cannot know whether a brief key is carried by one story alone, and names the
    story by `--story` and its id, which always reaches exactly this story.
    """
    return " ".join(["l5-run", *brief_key.run_arguments(story_id)])


def login_continuation(story_id: str) -> str:
    """What a login pause tells a developer to do, worded once.

    Every text a login pause writes — the console line, the events.log line and
    the pause commit — carries this, so they cannot come to disagree about
    how the run is continued.
    """
    return (
        f"log in again, or replace the token runs are given, then run "
        f"`{resume_command(story_id)}` to continue the run from the stage it paused "
        f"at; to stop this happening mid-run, see {LOGIN_GUIDANCE}"
    )


def pause_commit_message(
    state: RunState, reason: str, login: agent_runner.LoginStop | None = None
) -> str:
    """The pause commit's message: what it is, why, and how to undo it.

    It says outright that nothing about the work has been rejected and that a
    resume continues it, because the two commits a pause leaves are otherwise
    indistinguishable at a glance from the two an escalation leaves, and the
    difference between them is exactly whether a developer has anything to
    look at.

    A run pauses for one of two reasons, and the message says which. Given no
    login stop, it is the message a capacity pause has always written. Given
    one, it says the stage's agent could not log in, carries what the CLI said,
    and says how to continue, in place of the capacity wording.
    """
    stage = state.current_stage or "no stage"
    if login is not None:
        return (
            f"{pause_commit_subject(state.story_id, stage, WAITING_FOR_A_LOGIN)}"
            f"\n"
            f"\n"
            f"The run paused because the {stage} stage's agent could not log "
            f"in, and this commit is a holding place for what it left in the "
            f"working tree, so the work survives a checkout of another branch "
            f"or a wait of several days.\n"
            f"\n"
            f"Nothing about the work has been rejected. No stage failed, no "
            f"verifier judged it, and no attempt was spent: the invocation "
            f"could not run. To continue, "
            f"{login_continuation(state.story_id)}.\n"
            f"\n"
            f"The CLI said: {login.message}\n"
            f"\n"
            f"Paused because: {reason}\n"
            f"\n"
            f"To put these changes back in the working tree:\n"
            f"    {PAUSE_UNDO_COMMAND}\n"
        )
    return (
        f"{pause_commit_subject(state.story_id, stage)}\n"
        f"\n"
        f"The run paused because capacity ran out, and this commit is a "
        f"holding place for what it left in the working tree, so the work "
        f"survives a checkout of another branch or a wait of several days.\n"
        f"\n"
        f"Nothing about the work has been rejected. No stage failed, no "
        f"verifier judged it, and no attempt was spent: the invocation did "
        f"not run. Running `{resume_command(state.story_id)}` again resumes this run "
        f"at stage {stage}, with every counter exactly where it is now.\n"
        f"\n"
        f"Paused because: {reason}\n"
        f"\n"
        f"To put these changes back in the working tree:\n"
        f"    {PAUSE_UNDO_COMMAND}\n"
    )


def escalation_commit_message(state: RunState, reason: str) -> str:
    """The escalation commit's message: what it is, why, and how to undo it.

    The subject names the stage execution stopped at. The body says outright
    that this is a holding place rather than a decision about the work, carries
    the escalation reason, and names the command that returns the changes to
    the working tree.
    """
    stage = state.current_stage or "no stage"
    return (
        f"{escalation_commit_subject(state.story_id, stage)}\n"
        f"\n"
        f"The run escalated and this commit is a holding place for what it "
        f"left in the working tree, so the work survives a checkout of another "
        f"branch. It is not a decision about that work: the story did not "
        f"finish and nothing here has been accepted or reviewed.\n"
        f"\n"
        f"Escalation reason: {reason}\n"
        f"\n"
        f"To put these changes back in the working tree:\n"
        f"    {ESCALATION_UNDO_COMMAND}\n"
    )


def commit_escalated_work(
    target_root: Path,
    state: RunState,
    reason: str,
    *,
    run_dir: Path | None = None,
    message: str | None = None,
) -> str:
    """Open the escalation's commit of what the run left, and name it.

    `message` is what the commit carries, defaulting to the escalation's own.
    It is a parameter because a capacity pause makes the same two commits for
    the same reason — work left uncommitted for days is what this exists to
    protect, and the clean-tree pre-flight refuses a resume of a dirty tree —
    and differs from an escalation only in what it says. What it must not
    share is the *subject*: `escalated_story` and `_head_escalated` identify
    an escalation commit by its subject, and a pause is not one.

    This is the first of the two commits an escalation makes: the run's own
    record of the escalation — state.json, both renderings of the event stream
    — so that the sha it returns can be written into state.json and committed,
    with the work, by `commit_escalated_tree` on top of it. A commit cannot
    carry its own sha, and that is the whole reason the record and the work are
    two commits rather than one.

    Returns the commit, or "" when the escalated run left nothing to commit at
    all — an escalation with a clean tree records no commit, commits nothing
    further, and is not an error. A commit git refuses — a hook, a full disk,
    an identity it cannot find — is not that: it raises `RefusedCommit`
    carrying git's own words, so the caller reports the refusal rather than
    reading it as a clean tree. It establishes nothing about the tree it
    commits, exactly as _complete does not: both stage whatever the working
    tree holds.

    `--allow-empty`, because a repository that ignores its run directory has no
    record to commit here and must still leave the same two-commit shape: the
    undo command named in the message names one revision and has to be right in
    both shapes.
    """
    status = _git(target_root, "status", "--porcelain")
    if status.returncode != 0:
        raise RefusedCommit(f"git status could not be read: {_git_words(status)}")
    if not status.stdout.strip():
        return ""
    if run_dir is not None:
        # Staged where the target tracks its run directory; git refuses the
        # add of an ignored one, which is the ordinary case and no refusal.
        _git(target_root, "add", "-A", "--", str(run_dir))
    committed = _git(
        target_root,
        "commit",
        "--allow-empty",
        "-m",
        message if message is not None else escalation_commit_message(state, reason),
    )
    if committed.returncode != 0:
        raise RefusedCommit(_git_words(committed))
    return _revision(target_root)


def commit_escalated_tree(
    target_root: Path,
    state: RunState,
    reason: str,
    *,
    message: str | None = None,
) -> None:
    """Commit the work the escalated run left, on top of its record.

    The second of the two commits, and the branch tip an escalation leaves. It
    carries the same message as the commit it sits on, because it is the same
    escalation: a reader scanning the branch should meet the escalation rather
    than a bookkeeping entry. `message` is that message, defaulted to the
    escalation's own for the reason it is on `commit_escalated_work`. A commit
    git refuses raises `RefusedCommit` with git's words, as there.
    """
    added = _git(target_root, "add", "-A")
    if added.returncode != 0:
        raise RefusedCommit(_git_words(added))
    committed = _git(
        target_root,
        "commit",
        "--allow-empty",
        "-m",
        message if message is not None else escalation_commit_message(state, reason),
    )
    if committed.returncode != 0:
        raise RefusedCommit(_git_words(committed))


def _readable_json(path: Path):
    """An artifact's contents, or None when it is absent or unparseable.

    A report is not the place an unreadable artifact raises: the coordinator
    already skips an artifact it cannot read rather than failing out of one,
    and a summary that cannot be written is worse than a summary missing a
    section whose source is unreadable.
    """
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _issue_line(issue: dict) -> str:
    """One blocking issue, carrying the four fields the verifier recorded.

    Rendered, never summarized: a reader must be able to act on the finding
    without opening the artifact it came from. Where the issue names the
    entry of the retry guidance in force it falls under, that entry is
    rendered beneath the four fields, so a reader can tell which problems the
    guidance covered without opening the verdict; an issue naming none is
    rendered exactly as it was before the field existed.
    """
    line = (
        f"- [{issue.get('severity')}] {issue.get('issue')}\n"
        f"  Location: {issue.get('location')}\n"
        f"  Required behavior: {issue.get('required_behavior')}"
    )
    entry = issue.get(GUIDANCE_ENTRY_FIELD)
    if isinstance(entry, str):
        line += f"\n  Falls under the guidance entry: {entry}"
    return line


def _outstanding_issues_section(run_dir: Path, state: RunState) -> str | None:
    """What the last verdict said still blocks acceptance.

    Rendered from `verification-result.json` and only when that artifact
    records a failure. A missing-artifact, blocked-path or clean-clone
    escalation has no failing verdict behind it, and an empty section under a
    heading is the failure mode this exists to remove — so nothing is emitted
    at all.

    The opening line names both the artifact read and the iteration file
    holding the same verdict, because the verdict may predate the stage the
    run escalated at and a reader has to be able to tell.
    """
    verdict = _readable_json(run_dir / "verification-result.json")
    if not isinstance(verdict, dict) or verdict.get("status") != "failed":
        return None
    blocks = [
        f"## Outstanding Issues\n"
        f"From verification-result.json, the same verdict recorded as "
        f"verification/iteration-{state.verification_iterations}.json. It may "
        f"predate the stage this run escalated at.",
        *(_issue_line(issue) for issue in verdict.get("blocking_issues", [])),
    ]
    return "\n\n".join(blocks)


def _retry_history_section(run_dir: Path) -> str | None:
    """Each retry this run took, as `retry-history.json` recorded it.

    The artifact is created at the first retry and never in advance, so its
    absence is itself evidence: a run that never retried gets no section
    rather than an empty one.
    """
    records = load_retry_records(run_dir)
    if not records:
        return None
    blocks = ["## Retry History"]
    for record in records:
        blocks.append(
            f"### Attempt {record.get('attempt')}, rerouted to "
            f"{record.get('retry_stage')}"
        )
        blocks.extend(_issue_line(issue) for issue in record.get("blocking_issues", []))
        blocks.append(f"Archived at {record.get('archive_directory')}")
    return "\n\n".join(blocks)


def _recommended_investigation_section(run_dir: Path, state: RunState) -> str:
    """Where to start, composed from facts already in hand.

    Every conditional here is over something recorded — which artifacts are on
    disk, whether the escalation made a commit, and whether the stop recorded
    a check after a stage that could not run — never over the escalation
    reason's text. The coordinator renders what it knows; it does not classify
    why the run stopped. A stop carrying that record gets the could-not-run
    form: the stage's work is kept, resuming runs the check again without the
    stage's agent and is not refused for nothing having changed, the retry
    count and spending allowance stay where they are, and committing, changing
    the story or naming a stage re-enters the stage instead. It ends with the
    split every summary ends with, naming its own kind of stop between that
    split's two sentences as one more that resumes with nothing changed; and
    where this stop committed nothing, it says first that the resume compares
    the branch against the last escalation commit the run made, and that a run
    none of whose stops has committed re-enters the stage.

    Every other summary ends with the same split, and a stop recorded as
    `stopped_on_failed_write` names its own kind of stop inside it too, since
    the guard's call site exempts it on that record; an ordinary escalation's
    summary names no further stop.
    """
    # The summary itself is left off the list it renders. It exists on a
    # re-escalation and not on a first one, and a report naming itself as
    # something to open would be the only part of this section that differed
    # between the two for no reason a reader could use.
    artifacts = sorted(
        path.name
        for path in run_dir.iterdir()
        if path.is_file() and path.name != "escalation-summary.md"
    )
    blocks = ["## Recommended Investigation"]
    if artifacts:
        listing = "\n".join(f"- {name}" for name in artifacts)
        blocks.append(f"Artifacts this run left in {run_dir}:\n\n{listing}")
    if state.escalation_commit:
        blocks.append(
            f"The escalated work is committed on branch {state.branch} at "
            f"{state.escalation_commit}, so it survives a checkout of another "
            f"branch. To put those changes back in the working tree:\n\n"
            f"    {ESCALATION_UNDO_COMMAND}"
        )
    # A developer deciding whether to resume should decide with the run's whole
    # cost in front of them, and with the allowance the resume restores stated
    # rather than inferred. Both are facts every escalation has, so neither
    # branches on the reason's text. The total comes from the record and the
    # entry index rather than from retry_count, which this story made
    # entry-scoped.
    # A stop because a check after a stage could not run is the one whose
    # resume does not restore the allowance, so it says so in its own form,
    # chosen from the record and never from the reason's text; every other
    # escalation's section is exactly what it was.
    unrun = state.unrun_check
    if unrun:
        blocks.append(
            f"This run has taken {accumulated_attempts(run_dir, state)} "
            f"attempt(s) in all, across {state.resume_count + 1} entry(s) of "
            f"it. Resuming this stop does not restore the run's attempt "
            f"allowance: the retry count and the spending allowance stay where "
            f"they are, because the resume continues this entry rather than "
            f"opening another."
        )
    else:
        blocks.append(
            f"This run has taken {accumulated_attempts(run_dir, state)} attempt(s) "
            f"in all, across {state.resume_count + 1} entry(s) of it. Resuming "
            f"opens another entry and restores the run's attempt allowance: the "
            f"retry count goes back to zero, so a failing verdict after the resume "
            f"takes a retry rather than stopping the run again at the ceiling. "
            f"Nothing already taken is discarded — the run's records account for "
            f"every attempt on both sides of a resume, and each earlier entry's "
            f"artifacts move under resumes/resume-K/."
        )
    # What the run cost, on the same terms as the attempts above: a fact every
    # escalation has, read off the record rather than off the entry-scoped
    # allowance, and stated without branching on the escalation's reason. The
    # entry's figure is described as what the ceiling compares and not as
    # everything the entry spent: an inspection's spend is in the total and
    # never in that figure, so in an entry where one spent money the two
    # differ.
    blocks.append(
        f"This run has cost {format_usd(recorded_cost(run_dir))} in all, as "
        f"cost.json records it, inspections included; "
        f"{format_usd(state.entry_cost_usd)} of that is what the current "
        f"entry's stage invocations spent, which is the figure a run ceiling "
        f"is compared against and which "
        + (
            "resuming this stop leaves where it is. "
            if unrun
            else "resuming returns to zero. "
        )
        + f"What an inspection spent is recorded there too and never counts "
        f"toward that figure."
    )
    # The rule for every escalation, stated without branching on this one's
    # reason: which stops resume as they stand is decided at the guard's call
    # site in run_story from the recorded counters and the loaded rules, and
    # this block says the same split so the developer is not sent to change
    # something the resume itself is about to restore. The could-not-run form
    # also names its own kind of stop inside that split, since the call site
    # exempts it from the same guard.
    if unrun:
        words = unrun_check_words(unrun.get(UNRUN_CHECK, ""))
        stage_name = unrun.get(UNRUN_STAGE, state.current_stage)
        # The escalation commit on the state is this stop's own answer while
        # the summary is composed: _escalate assigns it before composing and
        # saves it only when non-empty, so an empty one here means this stop
        # committed nothing and the saved state still holds whatever earlier
        # stop of the run did commit — which is what the resume compares
        # against.
        committed_nothing = (
            "" if state.escalation_commit else UNRUN_STOP_COMMITTED_NOTHING + " "
        )
        blocks.append(
            f"The {stage_name} stage finished its work and nothing about that "
            f"work was judged: the run stopped because {words} could not run. "
            f"That work is kept and will not be redone. Fix what the Reason "
            f"section names first. Then `{resume_command(state.story_id)}` runs "
            f"{words} again, and the checks after it, on the work as it stands, "
            f"without invoking the {stage_name} stage's agent, and this resume "
            f"is not refused for nothing having changed. Committing on branch "
            f"{state.branch}, changing the story artifact, or naming a stage "
            f"with `--stage <stage>` re-enters the stage instead, which takes "
            f"its turn again and restores the allowance. "
            + committed_nothing
            + _which_stops_resume_unchanged(UNRUN_STOP_RESUMES_UNCHANGED)
        )
        return "\n\n".join(blocks)
    # A stop on a failed write is exempt from the guard at the same call site,
    # read off its own record, so its summary names it inside the split too
    # rather than leaving it under the sentence saying every other escalation
    # is refused. Chosen from the record and never from the reason's text.
    if state.recorded_resume_stage:
        where = (
            f"resumes this run at {state.recorded_resume_stage}, the stage the "
            f"verifier named as where the work picks up once the blocker is "
            f"cleared, rather than at the stage it stopped at "
            f"({state.current_stage})"
        )
    else:
        where = (
            f"resumes this run at the stage it stopped at "
            f"({state.current_stage})"
        )
    blocks.append(
        f"`{resume_command(state.story_id)}` {where}; `--stage <stage>` "
        f"overrides that and enters somewhere else. "
        + _which_stops_resume_unchanged(
            FAILED_WRITE_STOP_RESUMES_UNCHANGED
            if state.stopped_on_failed_write else ""
        )
    )
    return "\n\n".join(blocks)


#: The sentence the could-not-run form of the Recommended Investigation section
#: puts between the two sentences `_which_stops_resume_unchanged` returns, so
#: that a stop because a check after its stage could not run is named among the
#: stops that resume with nothing changed and is not covered by the sentence
#: saying every other escalation is refused.
UNRUN_STOP_RESUMES_UNCHANGED = (
    "So does a run stopped, as this one was, because a check after its stage "
    "could not run, since its resume runs that check again rather than the "
    "stage."
)

#: The sentence the summary of a stop recorded as `stopped_on_failed_write`
#: puts between the two sentences `_which_stops_resume_unchanged` returns, so
#: that a run stopped on a failed write, or a completion whose commit git
#: refused, is named among the stops that resume with nothing changed and is
#: not covered by the sentence saying every other escalation is refused.
FAILED_WRITE_STOP_RESUMES_UNCHANGED = (
    "So does a run stopped, as this one was, because the operating system "
    "refused something it was doing, most often a write on a full disk, or "
    "because git refused the commit that would have completed it, since what "
    "clears that changes nothing the guard compares; where the stop could not "
    "commit the work the run left, that work is committed first, as the "
    "clean-tree check asks."
)

#: What the could-not-run form adds where this stop committed nothing: the
#: resume compares the branch against the last escalation commit an earlier
#: stop of the run made, and a run none of whose stops has committed has none,
#: so `decide_unrun_check_resume` re-enters it.
UNRUN_STOP_COMMITTED_NOTHING = (
    "This stop had nothing to commit, so the resume compares the branch "
    "against the last escalation commit this run made; a run none of whose "
    "stops has committed has none to compare against, and its resume "
    "re-enters the stage instead."
)


def _which_stops_resume_unchanged(also: str = "") -> str:
    """The split every summary states about resuming with nothing changed.

    One composition both forms of the Recommended Investigation section end
    with, so a stop recorded as a check that could not run tells the developer
    the same thing about every other kind of stop that every other summary
    does. It is the split the guard's call site in `run_story` makes: a spent
    retry allowance, a spent self-route budget and a cost ceiling are exempt
    because the resume restores what stopped them; a stop recorded as a check
    that could not run and a stop recorded as `stopped_on_failed_write` are
    exempt, each read off its own record; and every other stop is refused
    while nothing has changed.

    Called with no argument it returns exactly its two sentences — the stops
    that resume because the resume restores what stopped them, and every other
    escalation refused — which is what an ordinary summary ends with. Given
    `also`, it
    puts that sentence between the two, so a summary naming one more kind of
    stop that resumes with nothing changed names it before the sentence saying
    every other escalation is refused: the could-not-run form passes
    `UNRUN_STOP_RESUMES_UNCHANGED`, and the summary of a stop on a failed write
    passes `FAILED_WRITE_STOP_RESUMES_UNCHANGED`.
    """
    resumes = (
        "A run stopped because its retries were spent, its self-route budget "
        "was spent, or a cost ceiling was reached resumes with nothing "
        "changed, because the resume restores what stopped it. "
    )
    refused = (
        "Every other "
        "escalation is refused while the story artifact, the branch and the "
        "harness are all unchanged, because it would reach the same point the "
        "same way."
    )
    return resumes + (f"{also} " if also else "") + refused


def escalation_summary(run_dir: Path, state: RunState, reason: str) -> str:
    """The escalation report, composed from the run's recorded facts.

    A developer meeting this file should not have to reconstruct the run to
    learn what went wrong. Every section renders an artifact that already
    exists — nothing new is written to disk — and a section whose source is
    absent is omitted entirely rather than emitted empty.

    The first four sections are what they have always been, and `## Reason`
    stays immediately after `## Status` so `escalation_reason`'s split reads
    the same text it has always read.
    """
    blocks = [
        f"# {state.story_id} Escalation Summary",
        f"## Status\nEscalated",
        f"## Reason\n{reason}",
        f"## Where Execution Stopped\nStage: {state.current_stage}, "
        f"retry count: {state.retry_count}",
        _outstanding_issues_section(run_dir, state),
        _retry_history_section(run_dir),
        f"## Where to Look\nSee events.log for the run history and the "
        f"verification/ directory for verifier findings.",
        _recommended_investigation_section(run_dir, state),
    ]
    return "\n\n".join(block for block in blocks if block) + "\n"


def escalation_reason(run_dir: Path) -> str | None:
    """The reason the escalation summary recorded, for a message only.

    Nothing routes on this. The resume guard decides entirely from state.json,
    and this is read afterwards so a refusal can say what the run escalated
    for; a missing or reshaped summary costs the message a sentence and changes
    no decision.
    """
    path = run_dir / "escalation-summary.md"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if "## Reason" not in text:
        return None
    return text.split("## Reason", 1)[1].split("##", 1)[0].strip() or None


#: The checks after a stage whose failing to run at all is recorded on the
#: state, so that resuming runs that check again rather than the stage. Each
#: name is what the record carries. Beside it, the stage key whose declaration
#: turns the check on — None for the output schema check, which every stage's
#: artifacts are put to — and the words a resume and a summary name it by.
UNRUN_OUTPUT_SCHEMA = "output-schema"
UNRUN_REVERT_CHECK = "revert-check"
UNRUN_SUITE_CENSUS = "suite-census"
UNRUN_SUITE_RUN = "suite-run"
UNRUN_CLEAN_CLONE = "clean-clone"
UNRUN_CHECKS: dict[str, tuple[str | None, str]] = {
    UNRUN_OUTPUT_SCHEMA: (
        None,
        "the output schema check, whose list of brief kinds could not be "
        "loaded",
    ),
    UNRUN_REVERT_CHECK: ("revert_check", "the revert check"),
    UNRUN_SUITE_CENSUS: ("suite_census", "the suite census"),
    UNRUN_SUITE_RUN: ("suite_run", "the suite run the stage declares"),
    UNRUN_CLEAN_CLONE: ("clean_clone", "the clean-clone check"),
}
#: The record's keys, spelled once so its writer and its readers agree.
UNRUN_CHECK = "check"
UNRUN_STAGE = "stage"
UNRUN_CONDITIONAL_WRITTEN = "conditional_written"


def record_unrun_check(
    state: RunState, check: str, stage_name: str, written: list[str]
) -> None:
    """Record on the state that `check` could not run after `stage_name`.

    Called at the stop, immediately before `_escalate`, so the save that
    function makes carries it. `written` is which of the stage's conditional
    artifacts its turn wrote, the answer a re-run builds a retry from in place
    of a snapshot it cannot take again.
    """
    state.unrun_check = {
        UNRUN_CHECK: check,
        UNRUN_STAGE: stage_name,
        UNRUN_CONDITIONAL_WRITTEN: sorted(written),
    }


def clear_unrun_check(run_dir: Path, state: RunState) -> None:
    """Remove the record, with a save, and answer None for the caller's copy.

    Called on a re-run as soon as the check the record names returns an
    answer, before the run acts on it — so a crash while the check is still
    running resumes as a re-run again, and one after it resumes as any run
    does — and on a resume that re-enters the stage instead. A re-run whose
    recorded check finds nothing to decide has its answer there too. Where the
    re-run's first iteration ends without reaching the check at all, the loop
    calls this before entering another stage or re-running this one, and once
    more when the loop itself ends; a stop of another kind removes the record
    in `_escalate`. So no agent is invoked, and no later stop is saved, while
    a record the run has gone past is still on the state.
    """
    state.unrun_check = {}
    save_state(run_dir, state)
    return None


def unrun_check_words(check: str) -> str:
    """The words a recorded check is named by in a resume and a summary."""
    return UNRUN_CHECKS.get(check, (None, f"the {check} check"))[1]


def declares_unrun_check(stages: list[dict], stage_name: str, check: str) -> bool:
    """Whether the loaded workflow still declares `check` on `stage_name`.

    Read off the stage's own declaration, as the stage loop reads it, so a
    definition that has since stopped declaring the check is told apart from
    one that still does. The clean-clone check is asked of the judging stage
    alone, because that is the only stage the loop runs it on.
    """
    stage = next((each for each in stages if each.get("name") == stage_name), None)
    if stage is None or check not in UNRUN_CHECKS:
        return False
    key = UNRUN_CHECKS[check][0]
    if key is None:
        return True
    if check == UNRUN_CLEAN_CLONE and stage_name != VERIFYING_STAGE:
        return False
    return bool((stage.get(key) or {}).get("result"))


def branch_moved_since_escalation(
    state: RunState, target_root: Path, config: dict | None = None
) -> str:
    """Why the story branch is not exactly as the escalation left it, or "".

    The one comparison the nothing-has-changed guard and the decision to
    re-run a check both make. It establishes that the branch tip is the very
    commit the escalation made on top of `state.escalation_commit`, and that
    nothing in the working tree outside the paths the coordinator itself
    writes differs from that tip. Anything it cannot establish is answered as
    a reason, never as sameness.

    The tip's parent being the escalation commit is not enough: an amend of
    the holding commit, or a reset followed by a new commit, keeps that
    parent. So the branch's history of moves is read too: the escalation's
    two commits are the branch's two latest moves, each a plain commit, and
    the newest of them is the tip. An amend, a reset or any later commit adds
    a move of its own, and a repository that keeps no such history cannot
    establish the tip at all. The coordinator's own writes — the run
    directory, the raw log and the cross-run history — are left out of the
    working-tree comparison, because a re-run interrupted by a crash has
    already written to them and must still be taken for the tree the stop
    left.
    """
    if not state.escalation_commit:
        return (
            "the stop committed nothing, so there is no commit to compare the "
            "branch against"
        )
    tip = _revision(target_root, state.branch)
    if not tip:
        return f"the tip of branch {state.branch} could not be read"
    if _revision(target_root, f"{state.branch}~1") != state.escalation_commit:
        return (
            f"branch {state.branch} has moved: its tip no longer sits on the "
            f"escalation commit {state.escalation_commit[:12]}"
        )
    moves = _git(
        target_root, "log", "-g", "--max-count=2", "--format=%H%x00%gs",
        f"refs/heads/{state.branch}",
    )
    entries = [
        line.split("\x00", 1)
        for line in (moves.stdout.splitlines() if moves.returncode == 0 else [])
        if "\x00" in line
    ]
    if len(entries) < 2:
        return (
            f"branch {state.branch}'s history of moves could not be read, so it "
            f"cannot be established that its tip is the commit the escalation "
            f"made"
        )
    (newest, newest_move), (below, below_move) = entries[0], entries[1]
    if not (
        newest == tip
        and below == state.escalation_commit
        and newest_move.startswith("commit:")
        and below_move.startswith("commit:")
    ):
        return (
            f"branch {state.branch}'s tip is not the commit the escalation made "
            f"on top of {state.escalation_commit[:12]}: the holding commit was "
            f"amended, or reset and committed again"
        )
    status = _git(target_root, "status", "--porcelain")
    if status.returncode != 0:
        return "the working tree could not be read"
    prefixes = coordinator_written_prefixes(config or {})
    differing = [
        path for path in porcelain_paths(status.stdout)
        if not is_blocked(path, prefixes)
    ]
    if differing:
        return (
            f"the working tree differs from the tip of branch {state.branch}: "
            + ", ".join(differing)
        )
    return ""


#: The field of a verdict naming the stage a resume should enter once the
#: blocker an unfinishable_by_retry judgement describes is cleared.
RESUME_STAGE_FIELD = "resume_stage"

#: The field of a verdict's blocking issue naming the entry of the retry
#: guidance in force that the issue falls under. Declared once so the
#: comparison reads it and a test reads the name rather than typing it.
GUIDANCE_ENTRY_FIELD = "guidance_entry"

#: Where the stage a run is entered at came from, in the words a refusal and
#: the resume record name it by.
ENTRY_FROM_FLAG = "the --stage given"
ENTRY_FROM_VERIFIER = "the stage the verifier named"
ENTRY_FROM_STOP = "the stage the run stopped at"
ENTRY_FRESH = "the workflow's first stage"


@dataclass(frozen=True)
class EntryStage:
    """Where a run is entered, and where that answer came from."""

    stage: str
    source: str

    @property
    def chosen_by_verifier(self) -> bool:
        return self.source == ENTRY_FROM_VERIFIER


def resume_entry_stage(
    state: RunState | None, start_stage: str | None, stage_names: list[str]
) -> EntryStage:
    """The one answer to where a run enters.

    A stage the developer named with --stage, then the stage a verdict that
    judged the work unfinishable by retry recorded as where it picks up —
    read only for a run that would be re-entered, which is the only kind that
    can carry one — then the stage the run stopped at. A fresh run enters at
    the workflow's first stage. Decided from the state and the argument
    alone, so the pre-flight, the first and second passes of the resume, the
    resumed line and the resume record all read one answer.
    """
    if start_stage is not None:
        return EntryStage(start_stage, ENTRY_FROM_FLAG)
    if state is None:
        return EntryStage(stage_names[0] if stage_names else "", ENTRY_FRESH)
    if state.status in ("escalated", "running") and state.recorded_resume_stage:
        return EntryStage(state.recorded_resume_stage, ENTRY_FROM_VERIFIER)
    return EntryStage(state.current_stage, ENTRY_FROM_STOP)


def entry_stage_refusal(
    entry: EntryStage, workflow_name: str, stage_names: list[str]
) -> str:
    """Why a run whose entry stage the loaded workflow does not define is
    refused, naming the stage and where it came from.
    """
    return (
        f"'{entry.stage}' is not a stage the loaded workflow defines, and it is "
        f"{entry.source}, which is where this run would enter. "
        f"{workflow_name} defines: {', '.join(stage_names)}."
    )


#: The two kinds of pass whose records a resume decides to carry or end, with
#: the reader every other reader of that kind's record finds its declaration
#: through, and the count the record is keyed by.
PASS_KINDS = (
    ("correction", correction_pass_declaration, "correction_pass_count"),
    ("repair", repair_pass_declaration, "repair_pass_count"),
)


@dataclass(frozen=True)
class PassCarry:
    """What a re-entry decided for the latest pass record of each kind.

    `decisions` are the mappings recorded on `RunState.pass_carry`; `problem`
    names a record the state says exists and that cannot be read, which
    refuses the resume above every act.
    """

    decisions: tuple
    problem: str = ""


def decide_pass_carry(
    run_dir: Path, state: RunState, stages: list[dict], entry: EntryStage
) -> PassCarry:
    """Carry or end the latest pass record of each kind at a re-entry.

    A record carries where it is live at the attempt the run stopped in, no
    verification has judged the work since its pass was routed, and the
    resume enters at the pass's own stage or a later one; otherwise it ends,
    which includes a resume --stage sends to an earlier stage, so a stage
    before the pass is never told it runs for one. A record written before
    records carried their entry and routing verification says nothing about
    either, and is read as judged, so it ends: the direction that never
    grants an edit no pass asked for. Decided from the state and the records
    alone; the latest record of each kind is the only one that could be live,
    because both pass counts must equal the state's.
    """
    stage_names = [stage["name"] for stage in stages]
    stopped_attempt = state.retry_count + 1
    decisions = []
    for kind, declaration_of, count_field in PASS_KINDS:
        number = getattr(state, count_field)
        # The declaration every other reader of this kind's record takes, so
        # the carry is decided for the record the grants and the prompt read.
        declared = declaration_of(stages).get("result")
        if not number or not declared:
            continue
        try:
            record = _pass_record(run_dir, declared, number).parsed
        except RuntimeError as error:
            return PassCarry(tuple(decisions), str(error))
        routed_by = record.get(PASS_RECORD_ROUTED_BY)
        pass_stage = record.get("stage")
        if not pass_record_is_live(record, state, stopped_attempt):
            carries, why = False, "it was no longer live where the run stopped"
        elif PASS_RECORD_ENTRY not in record or not isinstance(routed_by, int):
            carries, why = False, (
                "it was written before a pass record said which entry and "
                "which verification routed it, so it is read as judged"
            )
        elif (
            # In the entry that wrote it, any verification after the one that
            # routed it has judged its work; in an entry it was carried into,
            # any verification of that entry has.
            state.verification_iterations > routed_by
            if pass_record_entry(record) == state.resume_count
            else state.verification_iterations > 0
        ):
            carries, why = False, (
                f"a verification judged the work after verification "
                f"{routed_by} of entry {pass_record_entry(record)} routed it"
            )
        elif (
            pass_stage not in stage_names
            or entry.stage not in stage_names
            or stage_names.index(entry.stage) < stage_names.index(pass_stage)
        ):
            carries, why = False, (
                f"the resume enters at {entry.stage}, before the pass's own "
                f"stage {pass_stage}"
            )
        else:
            carries, why = True, (
                f"no verification judged its work before the entry stopped and "
                f"the resume enters at {entry.stage}, at or after its stage "
                f"{pass_stage}"
            )
        decisions.append({
            "kind": kind,
            "pass": record.get("pass"),
            "record": correction_pass_result_file(declared, number),
            "stage": pass_stage,
            "entry": pass_record_entry(record),
            "correction_pass_count": record.get("correction_pass_count"),
            "repair_pass_count": record.get("repair_pass_count"),
            "into": state.resume_count + 1,
            "carries": carries,
            "reason": why,
        })
    return PassCarry(tuple(decisions))


def pass_carry_line(decision: dict) -> str:
    """The events.log line saying what a re-entry decided for one pass."""
    verb = "carries into" if decision.get("carries") else "ends at"
    return (
        f"{decision.get('kind')} pass {decision.get('pass')} "
        f"({decision.get('record')}) {verb} entry {decision.get('into')}: "
        f"{decision.get('reason')}"
    )


@dataclass(frozen=True)
class UnrunCheckResume:
    """How a resume treats a run whose stop recorded a check that could not run.

    `rerun` is whether the resume runs that check again without the stage's
    turn; `note` is what the resumed line says about it, and is empty for a
    run carrying no record, whose line is exactly what it always was. `entry`
    is where the resume enters, the one answer every later reading takes, and
    `carry` what a re-entry decided for each pass record, filled in by the
    first pass of the resume decisions.
    """

    rerun: bool
    note: str
    entry: EntryStage | None = None
    carry: PassCarry | None = None


def decide_unrun_check_resume(
    state: RunState | None,
    story_text: str,
    target_root: Path,
    stages: list[dict],
    start_stage: str | None,
    config: dict | None = None,
    *,
    entry: EntryStage | None = None,
) -> UnrunCheckResume:
    """Re-run the recorded check, or re-enter the stage, and say why.

    A run that is escalated, or running after a crash, and carries the record
    for the stage it stopped at re-runs that stage's checks when no `--stage`
    was given, the story artifact is byte for byte the one the run read, the
    branch is exactly as the stop left it, and the loaded workflow still
    declares the recorded check on that stage. Otherwise it is re-entered, and
    the note says which condition sent it there or what could not be
    established. Decided from `state.json`, the story artifact and git alone.

    It is also where the resume's entry stage is settled: `entry` is the one
    answer `resume_entry_stage` gives — --stage, then the stage the verifier
    recorded, then the stage the run stopped at — computed here where the
    caller hands none, and returned on the decision so every later reading of
    where the resume enters reads it. A run entering anywhere but the stage it
    stopped at is re-entered rather than re-run.
    """
    if entry is None:
        stage_names = [stage["name"] for stage in stages]
        entry = resume_entry_stage(state, start_stage, stage_names)
    if state is None or not state.unrun_check:
        return UnrunCheckResume(False, _entered_note(entry), entry)
    if state.status not in ("escalated", "running"):
        return UnrunCheckResume(False, "", entry)
    check = state.unrun_check.get(UNRUN_CHECK, "")
    stage_name = state.unrun_check.get(UNRUN_STAGE, "")
    words = unrun_check_words(check)
    if stage_name != state.current_stage:
        reason = (
            f"the record names stage {stage_name}, not {state.current_stage}, "
            f"where the run stopped"
        )
    elif start_stage is not None:
        reason = f"--stage {start_stage} was given"
    elif entry.stage != state.current_stage:
        reason = f"the resume enters at {entry.stage}, {entry.source}"
    elif not state.story_digest:
        reason = "the run recorded no digest of the story artifact to compare"
    elif state.story_digest != story_digest(story_text):
        reason = "the story artifact has changed since the stop"
    elif not declares_unrun_check(stages, stage_name, check):
        reason = (
            f"the loaded workflow no longer declares {words} on {stage_name}"
        )
    else:
        reason = branch_moved_since_escalation(state, target_root, config)
    if reason:
        return UnrunCheckResume(
            False,
            f"; re-entering {stage_name}, whose turn is taken again with its "
            f"allowance restored, rather than re-running {words}, because "
            f"{reason}" + _entered_note(entry),
            entry,
        )
    return UnrunCheckResume(
        True,
        f"; re-running {words} and the checks after it on {stage_name}'s work "
        f"as it stands, without invoking its agent, because that check could "
        f"not run and the story and the branch are exactly as the run left "
        f"them",
        entry,
    )


def _entered_note(entry: EntryStage | None) -> str:
    """What the resumed line adds where the verifier chose the entry stage;
    nothing otherwise, so every other resume writes the line it always did.
    """
    if entry is None or not entry.chosen_by_verifier:
        return ""
    return (
        f"; entering {entry.stage} because the verifier named it as where the "
        f"work picks up once the blocker is cleared"
    )


def unchanged_since_escalation(
    state: RunState,
    story_text: str,
    target_root: Path,
    harness_root: Path,
    config: dict | None = None,
) -> list[str]:
    """Evidence that resuming would reach the same point the same way.

    Three comparisons, each of which must be *establishable* before it can say
    anything: the story artifact against the digest recorded at run start, the
    branch against the escalation commit the harness made, and the harness
    against the revision recorded when the run escalated.

    Returns the evidence only when all three are establishable and identical,
    and an empty list otherwise. Anything the guard cannot establish counts as
    not-the-same, so an absent digest, an escalation that committed nothing, a
    target whose HEAD cannot be read, or a harness root that is not a git
    repository produces no refusal rather than a false one.

    A run that stopped on an exhausted self-route budget is exempted ahead of
    all three, and for a different reason than they are: not that the guard
    cannot establish sameness, but that sameness is the wrong conclusion. The
    resume zeroes `self_route_count`, so the stage is entered with a budget it
    did not have when it stopped — the resource whose exhaustion stopped it.
    A run stopped at the retry ceiling and a run stopped on a cost ceiling are
    exempted on the same reasoning, but at the guard's call site in `run_story`
    rather than here, so this function's text and its three comparisons stay as
    they are. So is a run carrying the record of a check that could not run,
    decided there from the record and never from the escalation's reason: its
    resume runs that check again rather than the stage, so nothing needs to
    have changed for it to be useful.

    The branch comparison is `branch_moved_since_escalation`, the one the
    decision to re-run a check also makes: the tip must be the very commit the
    escalation made on top of the escalation commit, so a holding commit
    amended, or reset and committed again, counts as a change, and nothing
    outside the paths the coordinator itself writes may differ from it.

    The third comparison has two forms, decided by whether the tree the run
    works in and the harness root are one working tree. The harness is read
    from `harness_root` for the whole run — the tree the developer invoked it
    in, since story-117 — and `target_root` here is the run root that
    `resolve_run_root` chose. When the two are one toplevel, the run root *is*
    the harness tree, and `resolve_run_root` guarantees that tree stands on
    `state.branch`: it returns the invoked tree only when it already stands on
    the story branch. Leg two has then established that the branch is exactly
    the escalation commit and the `status --porcelain` leg beside it that the
    tree is clean, so the harness source is covered and the leg appends its
    evidence and returns. Otherwise — a separate checkout, or a worktree of the
    same repository, which is the ordinary shape of a run here — the recorded
    revision of `harness_root` is compared, character for character as the
    separate-repository deployment always had it. What that leg establishes is
    exactly this: the revision of the harness root this resume was invoked
    from equals the revision recorded from the harness root the escalation
    was invoked from. So it refuses only where those are one tree that has not
    moved, or two trees whose revisions agree. Under a worktree the comparison
    is sound for a resume invoked from the same tree the escalation was,
    because the escalation commits land in the run root and move the harness
    tree's revision not at all: a developer who fixes the harness on the base
    and re-runs has moved it, and is admitted; one who re-runs with nothing
    changed has not, and is refused naming the recorded revision. A run
    escalated while invoked from inside its own worktree and resumed from
    another checkout is admitted though nothing changed: the recorded revision
    is a story-branch commit the other checkout cannot stand on, so the two
    never agree. That is the permissive side of the guard's bias, kept as it
    is.

    The branch comparison resolves `state.branch~1` rather than `HEAD~1`,
    because the story branch is what it means and HEAD is only the same thing
    when the developer happens to be standing on it. The working-tree half of
    it needs no such repointing: the working tree is one tree whatever branch
    is checked out, and the dirty-tree pre-flight above this guard has already
    refused for every status that could reach it, so what it establishes is
    unchanged by where the run is standing.

    A tree hash over the harness's own source directories was considered and
    not taken. It is a second definition of "has the harness changed" living
    beside the branch comparison that already answers it, and it would have to
    choose which directories count — a choice nothing else in the harness
    makes.
    """
    # A run stopped on an exhausted self-route budget is exempted before any
    # comparison, because for that run the guard's conclusion is false rather
    # than unestablishable. The three comparisons below would all hold — the
    # artifact, the branch and the harness are untouched — and the run would
    # still not reach the same point the same way, because the resume restores
    # the very resource whose exhaustion stopped it: the resume path sets
    # `self_route_count` back to zero, saying in as many words that a resumed
    # stage starts with its full budget. Refusing here tells a developer
    # nothing has changed while the harness is about to change it.
    #
    # Read off the live counter rather than the escalation's reason text, which
    # is prose the guard would have to match. The counter is what the budget
    # comparison in `self_route` reads, so this asks the same question that
    # stopped the run.
    if state.self_route_count:
        return []
    if not state.story_digest or state.story_digest != story_digest(story_text):
        return []
    evidence = [
        "the story artifact is byte for byte the one the escalated run read"
    ]

    # The escalation commit is the branch tip's parent, not the tip: the record
    # of its sha is committed on top of it, because a commit cannot carry its
    # own sha. Asking only whether the tip's parent is that commit could not
    # see a holding commit amended, or reset and committed again, both of
    # which keep the parent; so this is the one comparison the decision to
    # re-run a check also makes, which establishes that the tip is the very
    # commit the escalation made and that nothing outside the coordinator's
    # own writes differs from it. Anything it cannot establish is a change.
    #
    # Resolved against `state.branch` rather than HEAD, because the story
    # branch is what the comparison means and HEAD is only the same thing when
    # the developer happens to be standing on it. The guard runs above the
    # checkout — it refuses, so it stays above every act — so an off-branch
    # resume asked about HEAD could never establish sameness and could never
    # refuse.
    if branch_moved_since_escalation(state, target_root, config):
        return []
    evidence.append(
        f"branch {state.branch} is exactly the escalation commit "
        f"{state.escalation_commit[:12]}, with nothing uncommitted"
    )

    # The harness is read from `harness_root` for the whole run. When that is
    # the tree the run works in — `target_root` here is the run root, and
    # `resolve_run_root` returns the invoked tree only when it already stands on
    # `state.branch` — the branch comparison above already covers the harness
    # source: leg two established that the branch is exactly the escalation
    # commit and the `status --porcelain` leg that the tree is clean, and the
    # tree is that branch's by construction. So the leg appends its evidence
    # and returns. Otherwise — a separate checkout, or a worktree of the same
    # repository, which `same_repository` answers False for because it decides
    # by toplevel — the recorded revision of `harness_root` is compared below.
    # Under a worktree the escalation commits land in the run root and do not
    # move the harness tree, so the recorded revision is what to compare
    # against. What this leg compares is the revision of the harness root this
    # resume was invoked from with the revision recorded from the harness root
    # the escalation was invoked from, so it refuses only where those are one
    # unmoved tree or two whose revisions agree. A run escalated while invoked
    # from inside its own worktree records a story-branch commit, which a
    # resume invoked from another checkout cannot stand on, so that resume is
    # admitted though nothing changed — the permissive side of the guard's
    # bias, deliberately left. A tree hash over the harness's source directories was rejected
    # rather than reached for: it is a second definition of "has the harness
    # changed" beside the one already answering it, and it would have to choose
    # which directories count.
    if same_repository(target_root, harness_root):
        evidence.append(
            f"the harness is the same checkout as the target, standing on "
            f"{state.branch}, so it is covered by the branch comparison above"
        )
        return evidence

    if not state.harness_revision or _revision(harness_root) != state.harness_revision:
        return []
    evidence.append(
        f"the harness is still at revision {state.harness_revision[:12]}"
    )
    return evidence


def _resume_refusal(
    story_path: Path, run_dir: Path, state: RunState, evidence: list[str]
) -> str:
    reason = escalation_reason(run_dir)
    lines = [
        f"{story_named(run_dir, state.story_id)} escalated at stage "
        f"{state.current_stage} and nothing establishable has changed since:",
        *(f"  - {item}" for item in evidence),
    ]
    if reason:
        lines.append(f"It escalated because: {reason}")
    lines.append(
        f"Resuming now would reach the same point the same way. Amend "
        f"{story_path}, change the code on branch {state.branch}, or update the "
        f"harness, then run the story again."
    )
    return "\n".join(lines)


def refuse(header: str, problems: list[str], guidance: str) -> int:
    """The one refusal path: exit 1, one message per problem.

    Every refusal that has problems to enumerate goes through here — the two
    story-artifact refusals, the clean-tree one, and l5-plan's plan-time
    validation — so the shape stays a single code path rather than a copy per
    reason. What differs between them is the sentence above the list and the
    sentence below it, which is what a caller supplies.

    It is public because plan time and pre-flight must print a given problem
    identically: the same defect in the same artifact produces the same text
    whether it is caught when the artifact is written or when it is run.
    """
    print(header, file=sys.stderr)
    for problem in problems:
        print(f"  - {problem}", file=sys.stderr)
    print(guidance, file=sys.stderr)
    return 1


def refuse_bad_story(story_path: Path, problems: list[str]) -> int:
    return refuse(
        f"{story_path} is not a valid story artifact:",
        problems,
        "Fix the artifact or re-run planning before executing the story.",
    )


def _refuse_unresolved_mandate(problems: list[str]) -> int:
    """Refuse work whose mandate does not resolve to a human.

    One more thin caller of the shared refusal, so this reads like every other
    refusal the harness prints. What it adds around the walk's own problems is
    the one thing the walk deliberately does not say: where a mandate comes
    from, and therefore what the repair is. It names no kind it was not given.
    """
    return refuse(
        "This work has no mandate that resolves to a human:",
        problems,
        "A mandate is written by the harness process that observed the "
        "authorizing act and never by an agent, so the repair is to have the "
        "act observed again rather than to write the block by hand. Nothing "
        "was created and no agent was invoked.",
    )


def _refuse_bad_routing(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow whose retry routing cannot be followed.

    The definition is wrong, not the story and not the tree, so the guidance
    points at the file that has to change rather than at anything a developer
    could do to their repository.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares retry routes that cannot be "
        f"followed:",
        problems,
        "Fix the workflow definition's retry routing before running a story "
        "under it.",
    )


def _refuse_bad_self_routes(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow whose self-route budget is not a count.

    Thin, like every other caller of `refuse`. The definition is wrong, not the
    story and not the tree, so the guidance points at the file that has to
    change.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares a self-route budget that "
        f"cannot be spent:",
        problems,
        "Fix the workflow definition's self-route budgets before running a "
        "story under it.",
    )


def _refuse_bad_correction_pass(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow whose correction pass has nowhere to enter.

    Thin, like every other caller of `refuse`. The definition is wrong, not the
    story and not the tree, so the guidance points at the file that has to
    change.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares a correction pass that cannot "
        f"be entered:",
        problems,
        "Fix the workflow definition's correction_pass stage before running a "
        "story under it.",
    )


def _refuse_bad_repair_pass(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow whose repair pass cannot be spent or cannot route.

    Thin, like every other caller of `refuse`. The definition is wrong, not the
    story and not the tree, so the guidance points at the file that has to
    change.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares a repair pass that cannot "
        f"be taken:",
        problems,
        "Fix the workflow definition's repair_pass declaration before running "
        "a story under it.",
    )


def _refuse_bad_cost_ceilings(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow whose declared cost ceiling is not a number.

    Thin, like every other caller of `refuse`. The definition is wrong, not the
    story and not the tree, so the guidance points at the file that has to
    change.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares a cost ceiling that cannot be "
        f"applied:",
        problems,
        "Fix the workflow definition's cost ceilings before running a story "
        "under it.",
    )


def _refuse_bad_effort(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow declaring an effort the CLI does not accept.

    Thin, like every other caller of `refuse`, and beside
    `_refuse_bad_cost_ceilings` for its reason: the definition is wrong, not the
    story and not the tree, so the guidance points at the file that has to
    change.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares an effort that cannot be "
        f"applied:",
        problems,
        "Fix the workflow definition's effort declarations before running a "
        "story under it.",
    )


def _refuse_bad_inspection_declaration(workflow: dict,
                                       problems: list[str]) -> int:
    """Refuse a workflow whose inspection declaration the run cannot honour.

    Thin, like every other caller of `refuse`, and beside `_refuse_bad_effort`
    for its reason: the definition is wrong, not the story and not the tree,
    so the guidance points at the file that has to change and says what a
    declaration the harness can honour looks like.
    """
    return refuse(
        f"Workflow '{workflow['name']}' declares an inspection the run cannot "
        f"honour:",
        problems,
        f"Declare the inspection once, on the '{VERIFYING_STAGE}' stage, naming "
        f"its findings artifact under '{INSPECTION_RESULT_KEY}', or declare "
        f"none so the story is inspected once after it completes.",
    )


def _refuse_bad_applies_when(workflow: dict, problems: list[str]) -> int:
    """Refuse a workflow that does not say when it is the one to plan under.

    Thin, like every other caller of `refuse`. The definition is wrong, not the
    story and not the tree, so the guidance points at the file that has to
    change.
    """
    return refuse(
        f"Workflow '{workflow['name']}' does not say when it applies:",
        problems,
        "Give the workflow definition an applies_when saying when it is the "
        "right workflow to plan under, before running a story under it.",
    )


def _budget_stopped(run_dir: Path, stage_name: str, reason: str) -> None:
    """Say that the run stopped on a cost ceiling, in its own event kind.

    Its own kind rather than the `escalated` one that follows it, so a reader
    of events.log can tell a budget stop from an escalation about the work.
    The stop itself goes through the existing escalation path — the commit, the
    summary and the resume path are exactly what they are for any other
    escalation — and this line is what distinguishes it.
    """
    append_event(
        run_dir,
        f"stopped on a cost ceiling: {reason}",
        kind="budget-stopped",
        stage=stage_name,
    )


def refuse_unknown_workflow(unknown: harness_config.UnknownWorkflow) -> int:
    """Refuse a workflow asked for by a name no definition under workflows/ has.

    Thin, like every other caller of `refuse`. The problem it enumerates is
    composed by harness_config and names the workflow asked for beside the
    definitions the harness holds, so the refusal is actionable without
    listing the directory.

    Public for the reason `refuse_bad_story` is: a story artifact naming an
    undefined workflow is refused when the planning session ends and again at
    pre-flight, and the two must report it identically rather than from two
    wordings that agree today.
    """
    return refuse(
        f"No workflow definition named '{unknown.workflow}':",
        unknown.problems,
        "Name a workflow the harness defines, or add its definition under "
        "workflows/, before running a story under it.",
    )


def _refuse_unresolved_workflow_token(
    unresolved: harness_config.UnresolvedWorkflowToken,
) -> int:
    """Refuse a workflow that references configuration the harness cannot answer.

    Thin, like every other caller of `refuse`. The header names the workflow
    and each problem names the token, so the pair a developer needs is in the
    message rather than one of them being left to inference.
    """
    return refuse(
        f"Workflow '{unresolved.workflow}' references configuration the harness "
        f"cannot resolve:",
        unresolved.problems,
        "Fix the workflow definition's configuration references before running "
        "a story under it.",
    )


def _refuse_undeclared_config_keys(target_root: Path, problems: list[str]) -> int:
    """Refuse a run whose configuration carries a key the harness does not read.

    Thin, like every other caller of `refuse`. The configuration is wrong, not
    the story and not the tree, so the guidance names the file to edit and the
    edit to make.
    """
    return refuse(
        f"{target_root / '.harness' / 'config.yaml'} carries configuration keys "
        f"the harness does not read:",
        problems,
        "Remove or correct each key before running a story.",
    )


def refuse_unloadable_brief_categories(
    target_root: Path, problems: list[str]
) -> int:
    """Refuse work whose configuration names a kinds list that cannot load.

    Thin, like every other caller of `refuse`, and public for the reason it
    is: a run's pre-flight and l5-plan refuse the same defect in the same
    words. The problem names the file, and nothing goes further rather than
    telling an agent the harness's kinds in place of the repository's.
    """
    return refuse(
        f"{target_root / '.harness' / 'config.yaml'} names a list of brief "
        f"kinds that cannot be loaded:",
        problems,
        "Repair the file it names, or point brief_categories_file at one that "
        "loads. Nothing was created, invoked, written or committed.",
    )


def _refuse_bad_pause_wait(target_root: Path, problems: list[str]) -> int:
    """Refuse a run whose configured pause wait is not a duration.

    Thin, like every other caller of `refuse`. The configuration is wrong, not
    the story and not the tree, so the guidance names the file to edit and what
    the key may hold.
    """
    return refuse(
        f"{target_root / '.harness' / 'config.yaml'} configures a pause wait "
        f"that cannot be compared against a wait:",
        problems,
        "Set max_pause_wait_seconds to a non-negative number of seconds, or "
        "remove it — removed, the harness never waits and a capacity pause "
        "always exits.",
    )


def _refuse_dirty_tree(target_root: Path, paths: list[str]) -> int:
    """Refuse a run whose target tree already holds work no stage produced.

    The friction here is the point of contact a developer meets most often, so
    the message names every dirty path and says what clears it.
    """
    return refuse(
        f"{target_root} has uncommitted changes, so a run starting here could "
        f"not establish that what it commits is what it produced:",
        paths,
        "Commit or stash them, then run the story again.",
    )


def _refuse_dead_run_tree(target_root: Path, paths: list[str]) -> int:
    """Refuse to resume a run whose process died over the work it left.

    A run recorded as running with no process holding its lock is one whose
    process ended without recording a stop, and the changes named are its
    unfinished work and anything changed in the tree since. Resuming over them
    would carry them into the run's commits unexamined, so the developer
    decides which of them the resumed run starts from.
    """
    return refuse(
        f"The run recorded in {target_root} as running is not running: its "
        f"process died without recording a stop, and left these changes "
        f"uncommitted — its unfinished work, and anything changed since:",
        paths,
        "Commit what the resumed run should start from and discard the rest, "
        "then run the story again.",
    )


def _refuse_unknown_run_tree(
    target_root: Path, paths: list[str], lock_problem: str
) -> int:
    """Refuse to resume a run recorded as running when its lock could not be taken.

    The lock is what tells a run whose process died from one still going, and
    where it could not be taken neither can be established, so the refusal
    says that rather than calling the run dead, names every uncommitted path,
    and says what clears it in either case.
    """
    return refuse(
        f"The run recorded in {target_root} as running may still be going: its "
        f"run lock could not be taken ({lock_problem}), so whether a run of it "
        f"is still going cannot be told, and these changes are uncommitted:",
        paths,
        "If a run of this story is still going in another terminal, let it "
        "finish or stop it. If its process died, commit what the resumed run "
        "should start from and discard the rest. Then run the story again.",
    )


def _refuse_checkout(branch: str, problems: list[str]) -> int:
    """Refuse a run that cannot stand on its story branch.

    The checkout is the run's first act, so a checkout git will not make is
    refused the way every neighbouring pre-flight refuses rather than raising
    out of a run: exit 1, the branch named, one line per path git named, and
    guidance saying what clears them. Thin, like every other caller of
    `refuse`.
    """
    return refuse(
        f"Branch {branch} could not be checked out, so this run cannot stand "
        f"on the branch it would write to:",
        problems,
        f"Commit or stash the paths above, or check out {branch} by hand, then "
        f"run the story again. Nothing was created and no agent was invoked.",
    )


def _refuse_base(base: str, problems: list[str]) -> int:
    """Refuse a run or a plan that would branch or commit from the wrong base.

    Thin, like every other caller of `refuse`, and shared by both entry points
    on purpose: the same condition must read the same way whether l5-run met it
    at pre-flight or l5-plan met it before committing an artifact.
    """
    return refuse(
        f"The base for this story is {base}, and the repository is not standing "
        f"where a branch cut from it would be the branch you meant:",
        problems,
        f"Check out {base} and bring it level with its remote, then try again. "
        f"To branch deliberately from something else, pass --base <branch>; it "
        f"states a base, it does not skip the check.",
    )


def _refuse_finished_branch(branch: str, run_dir: Path, commits: list[str]) -> int:
    """Refuse a run whose branch already carries the story's finished work.

    The refusal names what it found and what to do about each of the two things
    a re-run would otherwise silently sit on top of: the branch, whose reset or
    deletion discards work a run finished, and the run directory, which is
    gitignored and therefore lost rather than merely uncommitted.
    """
    return refuse(
        f"Branch {branch} already carries a completion commit for this story, "
        f"so a run starting here would re-run a story that has already "
        f"finished:",
        commits,
        f"A completion commit reachable from the branch you plan to run from "
        f"means the story has already shipped; the right response is a new "
        f"story describing what is still wanted, not a reset. To genuinely run "
        f"this one again, reset or delete {branch} — which discards the "
        f"finished work — and delete {run_dir}, which is gitignored and will "
        f"not come back. Archive either to .harness/runs-archive/ first if it "
        f"is worth keeping.",
    )


def _report_branch_on_remote(target_root: Path, branch: str) -> None:
    """Say, beneath a re-run refusal, whether the remote holds a finished branch.

    Both refusals of a story that already finished say this: the one meeting
    the branch's completion commit and the one meeting a completed state. A run
    killed between its last commit and its push is caught here, and a push that
    did not land is surfaced again on every re-run until somebody sends it. A
    remote whose branch has moved on past the finished tip -- a merge of the
    base into it, or a follow-up commit pushed from another clone, fetched
    here -- holds the finished work, and the refusal says so rather than
    calling it missing or diverged. It
    reads the remote through `read_remote_standing`, bounded and prompt-free
    like every other git command this module sends to a remote, and it never
    pushes. Where no remote resolves, or the branch does not resolve in this
    clone, it says nothing, so each refusal says exactly what it said before.

    It prints and changes nothing: not the refusal's exit status, not any file,
    not any ref. Guarded whole, because a refusal may not fail on a report
    about the remote.
    """
    try:
        remote = git_remote.resolve(target_root, branch)
        if not remote or not _branch_tip(target_root, branch):
            return
        standing = read_remote_standing(target_root, remote, branch)
        if standing.holds_tip:
            said = (
                f"{remote} holds {branch} at its tip "
                f"{standing.local_tip[:12]}, so the finished work is on the "
                f"remote."
            )
        elif standing.contains_tip:
            said = (
                f"{remote} holds {branch}'s finished work, and its branch has "
                f"moved on since: {remote_standing_account(standing, target_root)}"
            )
        else:
            said = (
                f"{remote} is not known to hold {branch}'s finished work: "
                f"{remote_standing_account(standing, target_root)}"
            )
        print(said, file=sys.stderr)
    except Exception:  # noqa: BLE001 - a report may not fail a refusal
        pass


def _refuse_finished_on_base(base: str, commits: list[str]) -> int:
    """Refuse a run of a story whose finishing commit the base already carries.

    The branch half of this check cannot see it once the story's branch has
    been deleted after its merge, which cleanup does to every merged story;
    this half names the base and each finishing commit found on it.
    """
    return refuse(
        f"The base {base} already carries this story's finishing work, so a "
        f"run would cut a new branch and run a story that has already "
        f"finished:",
        commits,
        f"The story has already been merged into {base}; the right response is "
        f"a new story describing what is still wanted, not a re-run.",
    )


def _commits_the_tree_it_ends_on(escalate):
    """Commit the escalated work after the escalation has finished writing.

    The work commit has to be the last thing that happens: every file the
    escalation writes — state.json, both renderings of the event stream, the
    escalation summary — belongs inside it, or a repository that tracks its run
    directory is left dirty by the very writes that record the escalation, and
    the checkout this story exists to make safe is refused. Wrapping is how the
    ordering is expressed without moving the escalation's own writing around,
    whose last act is the summary a separate request owns.
    """

    @functools.wraps(escalate)
    def escalate_and_commit(
        run_dir: Path,
        state: RunState,
        reason: str,
        *,
        target_root: Path,
        harness_root: Path,
        **event_fields,
    ) -> int:
        recording = StopRecording("escalation")
        code = escalate(
            run_dir,
            state,
            reason,
            target_root=target_root,
            harness_root=harness_root,
            recording=recording,
            **event_fields,
        )
        if state.escalation_commit:
            recording.attempt(
                "the escalation's commit of the work",
                lambda: commit_escalated_tree(target_root, state, reason),
            )
        recording.report(run_dir)
        return code

    return escalate_and_commit


@_commits_the_tree_it_ends_on
def _escalate(
    run_dir: Path,
    state: RunState,
    reason: str,
    *,
    target_root: Path,
    harness_root: Path,
    keeps_unrun_check: bool = False,
    recording: StopRecording | None = None,
    **event_fields,
) -> int:
    """End the run, recording the escalation in both renderings.

    Every part of the recording is attempted, and none raises: a part that
    fails — the state cannot be saved, the event cannot be appended, git
    refuses a commit, the summary cannot be written — is named in `recording`
    with its cause and the next part is attempted, and the wrapper above
    reports them all on stderr and in events.log where that is writable. A
    commit git refuses is reported in git's words; a commit not made because
    nothing was uncommitted is not an error.

    A run that failed must be as reconstructable as one that passed, so the
    history ends with this entry. Callers forward whatever structured fields
    the escalation has — the stage's elapsed time, the verifier's outcome,
    the decision that routed here — through event_fields.

    The run's record of the escalation is committed here, and the sha of that
    commit is written into state.json for the commit that follows to carry —
    the wrapper above commits the tree once this has written everything, so
    that the escalation's own evidence is inside the commit and the tree it
    leaves is clean. The harness revision is recorded here too, for the same
    reader: a resume can then tell whether the harness itself has changed
    since.

    A stop because a check after a stage could not run writes its record on
    the state just before calling this, and says so with `keeps_unrun_check`.
    Every other stop removes any such record before the state is saved: on a
    re-run whose recorded check has not yet answered, a stop of another kind
    is not that check failing to run again, and the record it would otherwise
    carry would send the next resume past the check that actually stopped it.
    """
    part = (recording or StopRecording("escalation")).attempt
    state.harness_revision = part(
        "the harness revision",
        lambda: _revision(harness_root),
        default=state.harness_revision,
    )
    if not keeps_unrun_check:
        state.unrun_check = {}
    state.status = "escalated"
    part("state.json", lambda: save_state(run_dir, state))
    # What the startup read counted past the retention bound, said before the
    # escalation's own entry so the history still ends with that entry, and
    # before the commit below so the note is inside it, as every record this
    # path writes is; nothing when nothing was counted.
    part("the retention note", lambda: _report_history_past_bound(run_dir))
    part(
        "the escalated event",
        lambda: append_event(
            run_dir,
            f"escalated: {reason}",
            kind="escalated",
            stage=state.current_stage or None,
            **event_fields,
        ),
    )
    state.escalation_commit = part(
        "the escalation's commit of its record",
        lambda: commit_escalated_work(target_root, state, reason, run_dir=run_dir),
        default="",
    )
    if state.escalation_commit:
        part("state.json", lambda: save_state(run_dir, state))
    part(
        "escalation-summary.md",
        lambda: _write_text(
            run_dir / "escalation-summary.md",
            escalation_summary(run_dir, state, reason),
        ),
    )
    return 2


#: What a paused process returns. Distinct from completion (0) and from
#: escalation (2), so a caller can tell a run that must be looked at from one
#: that may simply be run again — once capacity is back, or once its agent can
#: log in again, whichever of the two paused it.
PAUSE_EXIT_CODE = 3


#: How long after a limit's reset the stage is restarted automatically. A
#: local clock slightly ahead of the service's would otherwise restart the
#: stage a moment before the limit had reset there, into the same refusal.
RESTART_MARGIN_SECONDS = 30

#: The longest one piece of a capacity wait lasts. The wait is taken in pieces
#: so it follows the wall clock — time the machine spent asleep counts toward
#: it, and it ends as soon as the clock shows its reset or its bound has
#: passed — and so an answer at the terminal is taken as soon as it is typed.
PAUSE_POLL_SECONDS = 60

#: The subject of the commit holding what a pause wrote into a tracked run
#: directory after its pause commit — what it said about the refusal and what
#: it chose to do — so the tree is left with nothing uncommitted while the run
#: waits and once it exits, for the next l5-run to accept.
PAUSE_RECORD_SUBJECT = (
    "l5 recorded what {story_id}'s capacity pause wrote after its pause commit"
)


def future_reset(reset_at: float | None, now: float) -> float | None:
    """The reset time if it is still to come at `now`, else None.

    A reset at or before the present is no reset time, so nothing restarts
    the stage at once into the refusal it is waiting out.
    """
    if reset_at is None or reset_at <= now:
        return None
    return reset_at


def pause_wait_seconds(
    reset_at: float | None, now: float, bound: float
) -> float | None:
    """How long to wait unattended before restarting the stage, or None.

    The bound is how long a run waits with nobody answering. A known reset
    time still to come and within the bound is waited for, and the wait runs
    to `RESTART_MARGIN_SECONDS` after it. A known reset time beyond the bound
    is None, because a run that would sit longer than the developer authorized
    stops and is restarted deliberately — or, at a terminal, waits on because
    the developer said so. An *unknown* reset time is None whatever the bound
    says: the bound is a ceiling on a wait whose length the harness has been
    told, never a duration it sleeps in the absence of one. And a reset already
    past is None too, rather than a wait of nothing: a stale reset would
    restart the stage at once into the same refusal, again and again.

    A bound of zero — which is what a target configuring none has — never
    waits, so the reset time is not even consulted.
    """
    if not bound or future_reset(reset_at, now) is None:
        return None
    until = reset_at - now
    return until + RESTART_MARGIN_SECONDS if until <= bound else None


def _clock_time(epoch: float) -> str:
    """An epoch second as the local date and time an events.log line carries."""
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))


def _capacity_choice(
    run_dir: Path,
    stage_name: str,
    choice: str,
    at: float,
    *,
    answered: str = "",
    default: str = "",
) -> None:
    """Record what a capacity pause chose, when, and whether it was answered.

    One `note` line in events.log, through `append_event` like every other
    line: the choice, the time the run's clock read when it was taken, and
    either who answered it or why it was taken by default. The choice is
    acted on whether or not the line could be written; where it could not, the
    terminal says so.
    """
    how = (f"answered {answered} at {_clock_time(at)}" if answered
           else f"taken by default at {_clock_time(at)}: {default}")
    try:
        append_event(
            run_dir, f"capacity-pause choice: {choice}, {how}",
            stage=stage_name,
        )
    except Exception as problem:  # noqa: BLE001 - a record may not undo a choice
        print(
            f"the capacity-pause choice to {choice} is acted on, but it could "
            f"not be recorded in events.log: {problem}",
            file=sys.stderr,
        )


def _pause_pair_base(target_root: Path, story_id: str) -> str:
    """The commit this story's latest pause pair was made on, or "".

    Walks the branch back from its tip, past the records commits a pause makes
    above its pair, to the pair itself — the two commits `paused_story` reads
    as this story's — and answers the parent of the earlier of the two. That
    is the revision `PAUSE_UNDO_COMMAND` reaches while the pair is the tip,
    named here rather than counted, so a records commit above the pair, now or
    later, cannot move it. A history git cannot read, and a tip that is not
    such a pair beneath records commits, answer "".
    """
    records = PAUSE_RECORD_SUBJECT.format(story_id=story_id)
    log = _git(target_root, "log", "--first-parent",
               "--format=%H%x1f%P%x1f%s%x1e", "HEAD")
    if log.returncode != 0:
        return ""
    pair: list[str] = []
    for entry in log.stdout.split("\x1e"):
        fields = entry.strip("\n").split("\x1f")
        if len(fields) != 3:
            continue
        _, parents, subject = fields
        if not pair and subject == records:
            continue
        if paused_story(subject) != story_id:
            break
        pair.append(parents.split()[0] if parents.split() else "")
        if len(pair) == 2:
            break
    return pair[-1] if pair else ""


def _commit_pause_records(
    run_dir: Path, state: RunState, target_root: Path
) -> None:
    """Commit what the pause wrote after its pause commit, where it is tracked.

    Through `_commit_tracked_run_directory`, so a target that ignores its run
    directory gets no commit, and one whose pause wrote nothing more gets none
    either. A commit that could not be made is said on the terminal, and the
    run goes on to wait or to stop exactly as it would have.

    The commit sits above the pause pair, so the undo the pause commit names,
    which counts two commits back from the branch tip, no longer reaches the
    commit the pair was made on. Its message therefore names that commit by
    revision, found by `_pause_pair_base` as the commit is made, and says the
    pause commit's own undo no longer applies; the pause commit is unchanged.
    """
    subject = PAUSE_RECORD_SUBJECT.format(story_id=state.story_id)
    try:
        base = _pause_pair_base(target_root, state.story_id)
        stale = (
            f"The pause commit's own undo command ({PAUSE_UNDO_COMMAND}) "
            f"counts two commits back from the branch tip, and no longer "
            f"applies with this commit above it."
        )
        undo = (
            f"To put the paused work back in the working tree, reset to the "
            f"commit the pause's two commits were made on:\n"
            f"    git reset --mixed {base}\n\n{stale}\n"
            if base else
            f"The commit the pause's two commits were made on could not be "
            f"found on {state.branch}, so no undo is named here. {stale}\n"
        )
        changed, sha = _commit_tracked_run_directory(
            run_dir, state, target_root, subject,
            f"{subject}\n\n"
            f"What the run wrote into its run directory after its pause "
            f"commit — what it said about the refusal for capacity and what it "
            f"chose to do — committed so the tree is left with nothing "
            f"uncommitted while the run waits and once it exits.\n\n"
            f"{undo}",
        )
        if changed and not sha:
            print(
                f"what the pause of {state.story_id} wrote after its pause "
                f"commit could not be committed on {state.branch}",
                file=sys.stderr,
            )
    except Exception as problem:  # noqa: BLE001 - recording may not stop a pause
        print(
            f"what the pause of {state.story_id} wrote after its pause commit "
            f"could not be committed on {state.branch}: {problem}",
            file=sys.stderr,
        )


def _can_ask(question) -> bool:
    """Whether the question handed to the run has a terminal to ask on."""
    if question is None:
        return False
    try:
        return bool(question.can_ask())
    except Exception:  # noqa: BLE001 - a question that cannot say asks nothing
        return False


def _wait_unattended(deadline: float, budget: float, clock, sleep) -> None:
    """Sleep until the clock reads `deadline`, and never longer than `budget`.

    In pieces of at most `PAUSE_POLL_SECONDS`, reading the clock before each,
    so a clock that jumps forward — after the machine slept — ends the wait at
    once, and a clock that does not move ends it once the pieces add up to
    the budget.
    """
    spent = 0.0
    while True:
        left = min(budget - spent, deadline - clock())
        if left <= 0:
            return
        piece = min(float(PAUSE_POLL_SECONDS), left)
        sleep(piece)
        spent += piece


def capacity_wait(
    run_dir: Path,
    state: RunState,
    capacity: agent_runner.CapacityStop,
    *,
    said: str,
    bound: float,
    clock,
    sleep,
    question,
    target_root: Path,
    again: bool = False,
) -> bool:
    """After a capacity pause is committed: restart the stage, or stop.

    Answers True to restart the stage — through `resume_from_capacity`, which
    the caller makes — and False to stop with the pause exit code, having
    printed the command `resume_command` composes. Nothing here spends a retry,
    a self-route or a verification iteration, and nothing here commits the
    pause itself: that is done before this is called, exactly as before.

    With a terminal to ask on — a question handed, its `can_ask` true, and a
    bound above zero — the message and the choices are shown, and the run waits
    up to `bound` seconds for whichever comes first of the reset and an answer.
    The reset restarts the stage whether or not anyone answered. An answer is
    acted on at once: wait waits for the reset however far off it is, still
    taking stop and restart meanwhile; stop stops; restart restarts. An empty
    or unrecognised answer changes nothing, and an interrupt is stop. With no
    reset still to come, wait is not offered, and no answer within the bound
    stops. End of input on the terminal is unattended from then on.

    With no terminal to ask on, or a bound of zero, nothing is asked: the same
    message is printed without the choices, and the run restarts at a reset
    within the bound and otherwise stops at once.

    Every wait follows the wall clock in pieces and never takes longer in total
    than it was set for. Each choice, and when it was taken, is an events.log
    line, and what this writes is committed before the run waits and before it
    stops, where the target tracks its run directory.
    """
    stage = state.current_stage
    story = story_named(run_dir, state.story_id)
    resume = resume_command(state.story_id)
    now = clock()
    reset = future_reset(capacity.reset_at, now)
    restart_at = None if reset is None else reset + RESTART_MARGIN_SECONDS
    within = pause_wait_seconds(reset, now, bound) is not None
    attended = bool(bound) and _can_ask(question)
    offered = (
        (usage_limit_question.WAIT, usage_limit_question.STOP,
         usage_limit_question.RESTART) if reset is not None
        else (usage_limit_question.STOP, usage_limit_question.RESTART)
    ) if attended else ()

    def show(unanswered: str) -> None:
        text = usage_limit_question.message(
            story=story, stage=stage, limit_record=capacity.limit_record,
            reset_at=reset, now=now, said=said, unanswered=unanswered,
            offered=offered, resume=resume, again=again,
        )
        if offered:
            question.show(text)
        else:
            print(text, flush=True)

    def stop(*, answered: str = "", default: str = "") -> bool:
        _capacity_choice(run_dir, stage, usage_limit_question.STOP, clock(),
                         answered=answered, default=default)
        _commit_pause_records(run_dir, state, target_root)
        print(f"{story} is paused at its {stage} stage; restart it with "
              f"`{resume}`", flush=True)
        return False

    def restart(*, answered: str = "", default: str = "") -> bool:
        _capacity_choice(run_dir, stage, usage_limit_question.RESTART, clock(),
                         answered=answered, default=default)
        return True

    if not attended:
        why = ("the configured wait is zero, so nothing is asked" if not bound
               else "no terminal could be asked")
        if not within:
            show("the run stops now")
            return stop(default=why)
        show(f"the run waits and restarts the stage at "
             f"{usage_limit_question.local_time(restart_at)}")
        _capacity_choice(run_dir, stage, usage_limit_question.WAIT, now,
                         default=why)
        _commit_pause_records(run_dir, state, target_root)
        try:
            _wait_unattended(restart_at, restart_at - now, clock, sleep)
        except KeyboardInterrupt:
            return stop(answered="by an interrupt")
        return restart(default="the reset came first")

    if within:
        deadline, to_reset = restart_at, True
        show(f"the run waits and restarts the stage at "
             f"{usage_limit_question.local_time(restart_at)}")
    else:
        deadline, to_reset = now + bound, False
        show(f"the run stops at "
             f"{usage_limit_question.local_time(deadline)}, "
             f"{usage_limit_question.how_long(bound)} from now")
    _commit_pause_records(run_dir, state, target_root)
    asking, budget, spent = True, deadline - now, 0.0
    try:
        while True:
            left = min(budget - spent, deadline - clock())
            if left <= 0:
                break
            piece = min(float(PAUSE_POLL_SECONDS), left)
            # Only a piece that ran its length is counted against the budget:
            # a read that returned a line, or reached end of input, returned
            # before its piece was over, and charging it the whole piece would
            # bring the restart or the stop forward by that much for every
            # line typed. Time a returned read did take is on the wall clock.
            line = None
            if asking:
                try:
                    line = question.read(piece)
                except EOFError:
                    asking = False
                    if not to_reset:
                        return stop(default="the terminal reached end of "
                                            "input, so nothing more can be "
                                            "asked")
                    continue
                if line is None:
                    spent += piece
            else:
                sleep(piece)
                spent += piece
            choice = usage_limit_question.choice_of(line, offered)
            if choice is None:
                if line is not None and line.strip():
                    question.show(usage_limit_question.reminder(offered))
                continue
            if choice == usage_limit_question.STOP:
                return stop(answered="at the terminal")
            if choice == usage_limit_question.RESTART:
                return restart(answered="at the terminal")
            _capacity_choice(run_dir, stage, usage_limit_question.WAIT, clock(),
                             answered="at the terminal")
            # Committed before the wait the answer starts, which may last
            # days: a process ended during it leaves nothing uncommitted.
            _commit_pause_records(run_dir, state, target_root)
            if not to_reset:
                deadline, to_reset = restart_at, True
                budget, spent = restart_at - clock(), 0.0
    except KeyboardInterrupt:
        return stop(answered="by an interrupt")
    if to_reset:
        return restart(default="the reset came first")
    return stop(default="the bound passed with no answer")


def _capacity_paused(
    run_dir: Path,
    stage_name: str,
    capacity: agent_runner.CapacityStop,
    reason: str,
) -> None:
    """Say that the run paused on capacity, in its own event kind.

    What was detected and when capacity is expected back go here rather than
    on `state.json`, because they are a record of why and when rather than
    something routed on: the pause is expressed by the `status` value alone,
    and `append_event` stays the single write path for events.
    """
    when = (
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(capacity.reset_at))
        if capacity.reset_at is not None
        else "no known time"
    )
    append_event(
        run_dir,
        f"paused on capacity: {reason}; capacity expected back at {when}",
        kind="capacity-paused",
        stage=stage_name,
    )


def _login_paused(
    run_dir: Path,
    story_id: str,
    stage_name: str,
    login: agent_runner.LoginStop,
    reason: str,
) -> None:
    """Say that the run paused because its agent could not log in.

    A kind of its own rather than `capacity-paused`, so no record anywhere
    calls a login failure a capacity stop. The line carries what the CLI said
    and how to continue, because a developer reading it the next morning needs
    both and nothing else the run wrote tells them how this pause is cleared.
    """
    append_event(
        run_dir,
        f"paused because {reason}; the CLI said: {login.message}; to continue, "
        f"{login_continuation(story_id)}",
        kind="login-paused",
        stage=stage_name,
    )


def pause_reason(
    stage_name: str,
    capacity: agent_runner.CapacityStop | None,
    login: agent_runner.LoginStop | None,
) -> str:
    """Why a stage's invocation paused the run, worded from the stop.

    A login stop decides where an invocation reports both, since waiting
    cannot clear it. A capacity stop is worded from what came with the
    refusal: a usage limit where it carried a record of the account's limit,
    and the service refusing for capacity where it did not, with the flag the
    CLI put on the refusal in either case.
    """
    if login is not None:
        return f"the {stage_name} stage's agent could not log in"
    if capacity is None:
        raise ValueError("a pause needs a capacity stop or a login stop")
    if capacity.limit_record:
        return (f"{stage_name} was refused because a usage limit was reached "
                f"({capacity.signal})")
    return (f"{stage_name} was refused by the service for capacity "
            f"({capacity.signal})")


def _pause(
    run_dir: Path,
    state: RunState,
    capacity: agent_runner.CapacityStop | None,
    reason: str,
    *,
    target_root: Path,
    login: agent_runner.LoginStop | None = None,
) -> None:
    """Pause the run where it stands, durably, before anything waits.

    The state, the event and the commit all land here, in that order, so the
    run's own record of the pause is inside the commit — the ordering
    `_commits_the_tree_it_ends_on` already enforces for an escalation. That
    ordering is also the whole reason a sleep is safe afterwards: the
    durability is unconditional and the wait is opportunistic, so a process
    killed mid-sleep leaves a run a fresh process resumes with nothing lost.

    A run pauses for one of two reasons — capacity ran out, or the stage's
    agent could not log in — and the sequence is the same for both. `login`
    is what decides what is recorded and said: given one, the event is the
    login pause's own kind and the commit says the agent could not log in;
    given none, the event and the commit are the capacity pause's, exactly as
    they have always been.

    No counter is touched, no escalation summary is written and no escalation
    event is appended. The stage did not fail — it did not run — so there is
    nothing to spend and nothing to report a verdict on.

    The two commits are the escalation's own functions carrying a different
    message, because what a pause needs of them is exactly what an escalation
    needs: work left uncommitted for days is what they exist to protect, and
    the clean-tree pre-flight would otherwise refuse the very resume this
    pause exists to allow. What is not shared is the subject; see
    `pause_commit_subject`. The commit's sha is not recorded, because
    `state.json` gains no field for a pause: the status is the whole of it,
    and which kind of pause it was is not stored there either.

    Every part of that recording is attempted and none raises: a part that
    fails is reported with its cause on stderr and in events.log where that is
    writable, and a commit git refuses is reported in git's own words.
    """
    recording = StopRecording("pause")
    part = recording.attempt
    state.status = "paused"
    part("state.json", lambda: save_state(run_dir, state))
    if login is not None:
        part(
            "the pause event",
            lambda: _login_paused(
                run_dir, state.story_id, state.current_stage, login, reason
            ),
        )
    else:
        part(
            "the pause event",
            lambda: _capacity_paused(run_dir, state.current_stage, capacity, reason),
        )
    message = pause_commit_message(state, reason, login)
    committed = part(
        "the pause's commit of its record",
        lambda: commit_escalated_work(
            target_root, state, reason, run_dir=run_dir, message=message
        ),
        default="",
    )
    if committed:
        part(
            "the pause's commit of the work",
            lambda: commit_escalated_tree(target_root, state, reason, message=message),
        )
    recording.report(run_dir)


def _resumed(run_dir: Path, state: RunState, *, note: str = "") -> None:
    """Say that the run resumed, in the one place that kind is spelled.

    Three paths reach a resume — the escalated-or-crashed one, which re-enters
    the run; the paused one, which simply continues it; and the re-run of a
    check that could not run, which continues the run in place at that check
    without the stage's turn — and one kind of event says so. `note` is what
    distinguishes them, in the shape `_suite_rerun_started`'s `phrase` already
    established: without it this writes byte for byte the line the resume
    wrote before a second path existed. The paused path's note names no kind
    of pause, because a resume in a fresh process reads only `state.json`,
    which records none. A run whose stop recorded a check that could not run
    is told which of the two it gets and why — a re-run, or a re-entry and the
    condition that sent it there — and a run carrying no record writes exactly
    the line it always did. A re-entry the verifier chose the stage of says
    so, naming the stage; one entering where the run stopped, or where --stage
    sent it, adds nothing for that.
    """
    append_event(
        run_dir,
        f"resumed at stage {state.current_stage} under workflow "
        f"{state.workflow}{note}",
        kind="resumed",
        stage=state.current_stage,
    )


def resume_record_file(entry: int) -> str:
    """The name the record of re-entry `entry` is written under at the run
    root: keyed by the entry, so a second resume never overwrites the first,
    and named by no counter a later resume resets, so it is never moved.
    """
    return f"resume-record-{entry}.md"


def _read_resume_record(run_dir: Path, state: RunState) -> str:
    """The resume record the state says is due, read back off the file, as
    the prompt carries it, or raise.

    Called only where `state.resume_record_stage` names the stage about to
    be invoked, so a record that is absent or unreadable then is a run whose
    evidence and whose state disagree, and the harness fails loudly naming
    it, as `_pass_record` does for a pass record the state names, rather than
    invoking the stage as though it were not resuming at all.
    """
    record = run_dir / resume_record_file(state.resume_count)
    try:
        return record.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        raise RuntimeError(
            f"the state records that resume record {record.name} is due to "
            f"stage {state.resume_record_stage}, but it could not be read: "
            f"{error}"
        ) from error


def _fix_note_after_resume(
    note: dict, decisions: list, stage_names: list[str], entered: str
) -> dict:
    """The note of a fix to start a re-entry keeps, or nothing.

    A note made for a pass that ends at this resume goes with it, and so does
    a note for a stage the resume enters past, whose start the new entry can
    never record. A retry's note, and a carried pass's, stay, so the start is
    recorded against the entry and attempt whose verdict asked for it once
    the noted stage passes the run ceiling.
    """
    if not note:
        return {}
    stage = note.get(FIX_STAGE)
    if (
        stage not in stage_names
        or entered not in stage_names
        or stage_names.index(entered) > stage_names.index(stage)
    ):
        return {}
    kind = note.get(FIX_PASS_KIND)
    if kind:
        for decision in decisions:
            if decision.get("kind") == kind and not decision.get("carries"):
                return {}
    return dict(note)


def _commits_since_escalation(target_root: Path, state: RunState) -> list[str]:
    """The commits made on the story branch since the escalation commit,
    leaving out the harness's own holding commits, or nothing where that
    cannot be read.
    """
    if not state.escalation_commit:
        return []
    listing = _git(
        target_root, "log", "--reverse", "--format=%h %s",
        f"{state.escalation_commit}..{state.branch}",
    )
    if listing.returncode != 0:
        return []
    return [
        line for line in listing.stdout.splitlines()
        if line.strip()
        and escalated_story(line.partition(" ")[2]) != state.story_id
    ]


def resume_record(
    run_dir: Path,
    state: RunState,
    target_root: Path,
    *,
    story_text: str,
    stopped_entry: int,
    stopped_status: str,
    stopped_at: str,
    entry: EntryStage,
    opened: Path,
    decisions: list,
    outstanding: dict,
) -> str:
    """What the stage a re-entry entered is told about why it is running.

    Composed by the coordinator at a re-entry of an escalated or crashed run,
    after the move and the reset, from the state, the run directory and git:
    that this is a resume, why the earlier entry stopped — the escalation's
    recorded reason, read only where the state said escalated, because the
    summary at the run root may be an older stop's — where that entry's
    retained artifacts and last verdict are, where the run re-entered and
    why, any suite failure still outstanding — `outstanding`, the record the
    run loop hands in already repointed by the move — which earlier pass
    carries on,
    and what can be established as changed since the stop. What the record
    means is written here, once; each stage prompt carries only its heading
    and placeholder.
    """
    lines = [
        f"This is a resume of {state.story_id}: entry {state.resume_count} of "
        f"the run, continuing entry {stopped_entry}, which stopped at "
        f"{stopped_at}. The coordinator wrote this record; no agent did. The "
        f"branch already holds the earlier entry's work, and any fixes the "
        f"developer committed since.",
    ]
    if stopped_status == "escalated":
        reason = escalation_reason(run_dir)
        lines.append(
            f"Why entry {stopped_entry} stopped: {reason}" if reason else
            f"Why entry {stopped_entry} stopped: the escalation's recorded "
            f"reason could not be read from escalation-summary.md."
        )
    else:
        lines.append(
            f"Why entry {stopped_entry} stopped: its process ended without "
            f"recording a reason, so nothing says why it stopped."
        )
    retained = opened.relative_to(run_dir)
    last = context_assembler._latest_iteration(opened)
    lines.append(
        f"Entry {stopped_entry}'s retained artifacts are under {retained}"
        + (f"; its last verdict is {last.relative_to(run_dir)}." if last
           else "; it recorded no verdict.")
    )
    lines.append(f"The run re-entered at {entry.stage}, {entry.source}.")
    if outstanding:
        lines.append(
            f"A suite failure is outstanding: the declared suite run after "
            f"{outstanding.get('stage')} on attempt {outstanding.get('attempt')} "
            f"failed, and its retained record is "
            f"{outstanding.get('result_path')} with its output at "
            f"{outstanding.get('output_path')}."
        )
    carried = [one for one in decisions if one.get("carries")]
    if carried:
        for one in carried:
            lines.append(
                f"The {one.get('kind')} pass {one.get('pass')} routed in entry "
                f"{one.get('entry')} carries into this entry: no verification "
                f"judged its work before the entry stopped, so its record "
                f"{one.get('record')} still applies from its stage "
                f"{one.get('stage')} on."
            )
    else:
        lines.append("No earlier pass carries into this entry.")
    if not state.story_digest:
        # Nothing was recorded to compare against, so nothing is claimed
        # about whether the artifact moved.
        lines.append(
            "The story artifact could not be compared with the one the run "
            "first read: the run recorded no digest of it."
        )
    elif story_digest(story_text) != state.story_digest:
        lines.append("The story artifact has changed since the run first read it.")
    else:
        lines.append("The story artifact is the one the run first read.")
    if stopped_status == "escalated":
        commits = _commits_since_escalation(target_root, state)
        if commits:
            lines.append(
                "Commits made on the branch since the escalation commit: "
                + "; ".join(commits) + "."
            )
        else:
            lines.append(
                "No commit was made on the branch since the escalation commit, "
                "or none could be read."
            )
    return "\n\n".join(lines) + "\n"


def set_aside_dir(run_dir: Path, number: int) -> Path:
    """Where a run keeps records it must no longer read and may not delete.

    Two things set records aside here: a paused resume, which sets aside the
    inspection records of an attempt whose inspection it makes again, and a
    verdict that meets a decisions record it cannot read, which keeps that
    record here unchanged before accounting as the attempt's first. Both go
    through `set_aside_records`, so the directory is named here and nowhere
    else and numbered only by taking the first unused number.

    The one place that directory is named, in `entry_dir`'s shape. It sits
    beneath the run directory and outside both `resumes/` and `attempts/`,
    because what is kept here must be read by nothing: the once-per-attempt
    rule and the filing at completion read the run root and each entry
    directory, and a later escalated resume carries the run root's
    counter-keyed names into an entry directory — so a record kept in either
    place would be read again, and one kept here never is. Nothing in it is
    deleted.
    """
    return run_dir / "set-aside" / f"set-aside-{number}"


def next_set_aside_dir(run_dir: Path) -> Path:
    """The first set-aside directory not already holding anything."""
    number = 1
    while set_aside_dir(run_dir, number).exists():
        number += 1
    return set_aside_dir(run_dir, number)


def set_aside_records(run_dir: Path, names: list[str]) -> tuple[Path, list[str]]:
    """Move the named run-relative records, unchanged, into the next unused
    set-aside directory, each keeping its position beneath the run directory.

    Answers the directory and the names actually moved. A second call takes
    the next number, so nothing set aside earlier is written over. A move
    that fails raises, so a caller never goes on as though the record had
    been kept.
    """
    destination = next_set_aside_dir(run_dir)
    return destination, move_entry_artifacts(run_dir, names, destination)


def _declares_an_inspection(stages: list[dict], stage_name: str) -> bool:
    """Whether the named stage of this workflow is preceded by an inspection."""
    stage = next((each for each in stages if each.get("name") == stage_name), {})
    return bool((stage.get("inspection") or {}).get("result"))


def set_aside_interrupted_inspection(
    run_dir: Path,
    state: RunState,
    stages: list[dict],
    *,
    paused_at: str | None = None,
) -> list[str]:
    """Set aside the inspection records of the attempt a paused run resumes,
    unless a verdict of that attempt is already on record.

    A pause may land while the stage the inspection precedes is being run, or
    while the inspection's own agent call is being made — a lapsed login loses
    that call — and either way the attempt's inspection record is there, or
    says the inspection could not be made. The once-per-attempt rule is
    decided by the record being there, so a resume that left it would hand the
    stage a reading it may never have had. So where the stage the run paused
    at, or the stage it now resumes at, declares an inspection, and no verdict
    of the attempt has been recorded yet, that attempt's records are moved
    aside here and the inspected stage's next entry inspects again.

    Where the attempt's decisions record — the accounting a verdict writes,
    named by `story_inspection.accounting_artifact_file` — is present, the
    records are kept where they are and nothing is made again. The inspection
    runs only on the inspected stage's first entry of an attempt, before any
    verdict, so a decisions record on hand means that inspection finished
    before the first verdict and the pause cannot have cut it off: the pause
    landed on a later look, the one a correction or repair pass returns to.
    Setting the records aside there would lose every decision the earlier
    verdicts made, because the next verdict would be taken for the attempt's
    first. Kept, the resumed look sees exactly what it would have seen without
    the pause. Where no decisions record exists, no decision is on record, so
    setting the records aside loses nothing that was not already lost. A
    decisions record that is a file is kept whatever it says, even one that
    cannot be read: the verdict the resume leads to meets it exactly as an
    unpaused one would, says so, and keeps it aside itself.

    Either stage is enough, and both count for a reason. The stage it paused
    at is where the interrupted call may have been made: a run paused there
    and resumed earlier with `--stage` runs forward within the same attempt
    and would otherwise reach that stage and find the interrupted record. The
    stage it resumes at is where execution re-enters: a run resumed at an
    inspected stage from a pause elsewhere is inspected afresh there. Both
    are subject to the same rule about the decisions record, so a run paused
    after a verdict and resumed earlier with `--stage` reaches the inspected
    stage with the findings record from before the pause, as an unpaused
    later look has. `--stage` decides only where execution re-enters, which is
    how the escalated resume already treats it. `paused_at` is the stage
    `state.json` recorded before any override; a caller that passes none — the
    in-place wait, which applies no override — has the two stages agree.

    What is moved, or kept, is decided by where the run stands — the stage it
    paused at, the stage it resumes at, and the attempt it is on — and by the
    records' names, through `inspection_artifacts`, the same set an escalated
    resume carries, and whether the decisions record is among them; nothing
    here opens or reads what any record says, so the inspection still
    supplies and never decides. Nothing is deleted: records set aside are kept
    beneath `set_aside_dir`, which nothing reads. Where neither stage declares
    an inspection, and where the attempt has no records yet, nothing is set
    aside, nothing is kept and nothing is said; otherwise a note says which.

    A move that fails raises, so the run stops loudly before the stage runs
    rather than letting the stage read the interrupted record.
    """
    paused_stage = paused_at or state.current_stage
    if _declares_an_inspection(stages, state.current_stage):
        inspected = state.current_stage
    elif _declares_an_inspection(stages, paused_stage):
        inspected = paused_stage
    else:
        return []
    attempt = state.retry_count + 1
    names = inspection_artifacts(run_dir, stages, attempt)
    if not names:
        return []
    decisions = story_inspection.accounting_artifact_file(
        inspection_declaration(stages)["result"], attempt
    )
    if (run_dir / decisions).is_file():
        append_event(
            run_dir,
            f"kept the inspection records of attempt {attempt}: "
            f"{', '.join(names)}; a verdict of the attempt is on record in "
            f"{decisions}, so the inspection is not made again before "
            f"{inspected} runs",
            stage=state.current_stage,
        )
        return []
    destination, moved = set_aside_records(run_dir, names)
    if moved:
        append_event(
            run_dir,
            f"set aside the inspection records of attempt "
            f"{attempt} in "
            f"{destination.relative_to(run_dir)}: "
            f"{', '.join(moved)}; the inspection is made again before "
            f"{inspected} runs",
            stage=state.current_stage,
        )
    return moved


def resume_from_capacity(
    run_dir: Path,
    state: RunState,
    stages: list[dict],
    *,
    paused_at: str | None = None,
) -> None:
    """The state transitions a paused resume makes, and nothing else.

    Named for the first of the two pauses it serves: a run paused because
    capacity ran out and a run paused because its agent could not log in are
    resumed by this one function, and the name is kept because the suite reads
    it by name. Written once because two paths take it: the in-process wait,
    which sleeps and then re-enters the same stage, and the fresh-process
    resume, which reaches the same point having been started by a developer.
    Waiting in place is then the ordinary resume plus a sleep rather than a
    second recovery path, and the two cannot drift.

    A paused resume archives nothing, opens no entry and resets nothing. That
    is where it differs from an escalated or crashed resume, and the difference
    follows from what each is: those follow a developer deciding, after
    investigating, to fund another attempt, while this continues a run whose
    stage did not fail and did not run. The consequence worth naming is that a
    paused run cannot spend its way past the run ceiling by pausing — the
    allowance survives the pause exactly as the retry count does. It writes
    no resume record of its own and leaves `state.resume_record_stage` where
    it stands, so a stage an earlier re-entry's record is still due to is
    given that record on both paths alike.

    It moves one thing, and only where the stage the run paused at or the
    stage it resumes at declares an inspection and no verdict of the attempt
    is on record yet: that attempt's inspection records, set aside by
    `set_aside_interrupted_inspection` so the inspection is made again before
    the inspected stage next runs. Where the attempt's decisions record is
    already present the pause landed after a verdict, the inspection had
    finished, and the records stay where they are, so every decision the
    earlier verdicts made carries through the pause. `paused_at` is the
    stage `state.json` recorded before a `--stage` override replaced it, and
    defaults to the stage being resumed, which is what the in-place wait has.
    Which kind of pause it was is not known here and is not needed — a fresh
    process reads only `state.json`, which records none — so the resumed line
    names no kind of pause either.
    """
    set_aside_interrupted_inspection(
        run_dir, state, stages, paused_at=paused_at
    )
    state.status = "running"
    save_state(run_dir, state)
    _resumed(run_dir, state, note=" after a pause")


def announce_item_status(
    story: dict | None, config: dict, target_root: Path, status: str
) -> item_update.Published | None:
    """Move the item this story was planned from to `status`, if there is one.

    Returns `None` where nothing was invoked, and a result where something
    was — so a caller reports what happened without asking a second question
    about whether anything did. Two things make it `None`, and both are
    ordinary rather than failures: a story artifact carrying no brief key,
    which is a story planned from typed request text whose own brief has not
    reached the tracker — on a target configuring no sync command, where its
    plan carries no own_brief block, or until l5-run records the key once the
    run completes — and a target
    configuring no item-update command, which is every target that tracks its
    work somewhere the harness has not been told about. Neither is announced,
    because a run that invoked nothing has nothing to say.

    Nothing here raises, nothing here refuses, and nothing here prints. The
    caller decides where a result is reported, which differs between the two
    call sites: a run's start reports into its own events.log, and a run's
    completion reports on stderr and appends nothing at all, because a line
    written after the completion commit leaves the tree dirty for the next
    run's clean-tree pre-flight to refuse on.

    `status` is a token composed into the question and read by nothing here:
    no branch anywhere in the harness decides anything from which token was
    sent, and no status is ever read back out of the command.
    """
    return announce_status_of(
        brief_key.key_of(story), state_story_id(story), config, target_root, status
    )


def announce_status_of(
    key: str | None, story_id: str, config: dict, target_root: Path, status: str
) -> item_update.Published | None:
    """The status move itself, given the item's key and the story's id.

    `announce_item_status` reads both off a parsed story for the run's moments;
    a moment that has no story artifact yet — a planning session about to
    start, which has a brief key and a reserved id and nothing else — gives
    them here. One status move, so every moment reaches the item-update seam
    the same way. Returns `None` where nothing was invoked, as
    `announce_item_status` does, and raises, refuses and prints nothing.
    """
    if not status_would_be_sent(key, config):
        return None
    return item_update.publish(
        key,
        story_id,
        # No document: there is nothing new to publish at a status move, and
        # the projection, where there is one, is published by the invocation
        # that carries planned.
        None,
        config,
        target_root,
        status=status,
    )


def item_status_would_be_sent(story: dict | None, config: dict) -> bool:
    """Whether `announce_item_status` would invoke anything for this story.

    The one statement of the two things that make it invoke nothing -- a story
    carrying no brief key, or a target configuring no item-update command -- so
    a completion that withholds ready_to_merge says it withheld a status only
    where a status would otherwise have been sent, and never reports a status
    withheld from a tracker that was never going to be told.
    """
    return status_would_be_sent(brief_key.key_of(story), config)


def status_would_be_sent(key: str | None, config: dict) -> bool:
    """Whether a status move for `key` would invoke anything: there is a key,
    and the target configures an item-update command.
    """
    return bool(key) and bool(config.get(item_update.COMMAND_KEY))


def state_story_id(story: dict | None) -> str:
    """The story id a parsed story names, or the empty string for none.

    Taken off the reading the caller already has rather than from a second
    parse, and answering emptily rather than raising, because what it feeds is
    a report about a tracker and never a routing decision.
    """
    value = (story or {}).get("story", {}).get("id", "")
    return value if isinstance(value, str) else ""


def _findings_account_section(account) -> str:
    """The completion report's account of what became of the run's findings,
    and of the decisions the run made on the developer's behalf.

    Rendered in the shape the sections beside it take — a `##` heading and
    prose. It is empty only for a run whose workflow declares no inspection
    and which recorded no decision: such a run has nothing to account for, and
    its report is byte for byte what it was before this section existed. Every
    run under a workflow declaring an inspection gets the section, including
    one whose inspection found nothing to route: a report that omitted the
    account there would be indistinguishable from one written before the
    account existed. A run under a workflow declaring none that did record a
    decision gets the section with the decisions alone, and says nothing about
    an inspection it did not make.

    Each finding is named by the slug it is filed under, because a count says
    which outcome was reached and not which defect reached it. The checking
    stage's own fixed findings are named among the repaired by their own keys,
    and a finding of its own the run left without a usable classification has
    a clause of its own, saying it was left unfixed and not sent to the
    backlog because nothing can be filed for it, rendered only where it names
    something; it is never named among the findings judged not worth filing,
    since nobody judged it. A finding a verdict dropped as wrong on the
    evidence is named in a sentence of its own beside the ones judged not
    worth filing, with the evidence, and a finding filed after a drop the
    verdict asked for and that could not be read says so in its clause. A
    routed finding the run left to be filed — declined by a verification, or
    abandoned by a spent pass allowance — that the filing could not file,
    because its text could not be read, is named in a sentence of its own,
    rendered only where it names something, with the ground recorded for
    leaving it, and never among the findings sent to the backlog; the sentence
    does not say a verification left it, since an abandoned one was asked to
    be fixed. Which record could not be read is the filing's to say.
    Where the run leaves a finding the judgement log gets a record for, the
    section says what the verification made of each is appended to that log
    as the run completes, and that events.log says where it could not be;
    it says nothing of the log for a run that appends nothing there. The section
    says where the outcome of the filing is recorded rather than how many
    briefs reached the queue: the report is written and committed before the
    filing runs, so a number here would be a claim about something that has
    not happened yet.

    The decisions are the section's closing paragraphs, after everything it
    said before they existed, so the section a run that recorded none renders
    is unchanged and the decisions read as one block. They arrive already in
    the order the account decided, and are rendered in it.
    """
    if not account.inspected and not account.decisions and not account.problem:
        return ""
    body: list[str] = []
    if account.problem and account.inspected:
        # Reported rather than raised: the account is a report, and a report
        # that stopped the completion report being written would be worse
        # than no account at all.
        body.append(
            f"The account of what became of this run's findings could not be "
            f"derived: {account.problem}. events.log carries what each "
            f"inspection and each verdict of this run recorded."
        )
    elif account.problem:
        # The same report for a run whose workflow declares no inspection,
        # whose account is its decisions alone: worded so it says nothing
        # about an inspection the run did not make.
        body.append(
            f"The account of the decisions this run made could not be "
            f"derived: {account.problem}. events.log carries what each "
            f"verdict of this run recorded."
        )
    elif account.inspected:
        if account.repaired:
            # No ground: a finding the run fixed was not declined, so there is
            # no reason for leaving it to report.
            body.append(
                "Repaired or corrected within the run: "
                + _named_findings(account.repaired, with_ground=False) + "."
            )
        if account.to_the_backlog:
            body.append(
                "Sent to the backlog: "
                + _named_findings(account.to_the_backlog) + "."
            )
        if account.discarded:
            body.append(
                "Discarded as not worth filing: "
                + _named_findings(account.discarded) + "."
            )
        # A sentence of its own, beside the findings too small to file and
        # only where it names something: a finding a verdict found wrong on
        # the evidence is dropped on a judgement the developer may overrule,
        # and its record, with the evidence, is appended to the judgement log
        # as the run completes, for that. Worded as what happens rather than
        # as done, because this report is written before the record is
        # appended.
        if getattr(account, "wrong", ()):
            body.append(
                "Dropped as wrong on the evidence, with the verification's "
                "evidence beside each, and appended to the story's judgement "
                "log as the run completes, so a drop can be overruled by "
                "filing the finding: "
                + _named_findings(account.wrong) + "."
            )
        if account.abandoned:
            body.append(
                "Abandoned because a pass allowance was spent, and sent to "
                "the backlog with the rest: "
                + _named_findings(account.abandoned) + "."
            )
        # Rendered only where it names something, so a run whose checking
        # stage left none of its own findings unclassified renders the section
        # it rendered before. Such a finding was judged by nobody: it is not
        # among the discarded, which a verdict judged not worth filing.
        if getattr(account, "unclassified", ()):
            body.append(
                "Raised by the checking stage itself and left unfixed, and not "
                "sent to the backlog because nothing can be filed for it "
                "without a classification: "
                + _named_findings(account.unclassified) + "."
            )
        # Rendered only where it names something, so a run whose records all
        # read renders the section it rendered before. Such a finding was left
        # to be filed — declined by a verification, or abandoned by a spent
        # pass allowance, which its ground says — and the filing could not file
        # it because its text could not be read: it is not among the findings
        # sent to the backlog. Worded so it says neither way of being left of
        # every finding it names, since each finding's ground says which it
        # was. Which record could not be read is the filing's to say, and this
        # sentence does not say it.
        if getattr(account, "unfiled", ()):
            body.append(
                "Not filed and not sent to the backlog, because their text "
                "could not be read, each with the ground recorded for leaving "
                "it: "
                + _named_findings(account.unfiled) + "."
            )
        if body:
            # Where the verification's judgement of each finding outlives the
            # run directory, said only where the run leaves a finding the
            # judgement log gets a record for — a run that repaired every
            # finding it was asked about, or left only findings about files
            # beside the change, appends nothing there — and ahead of the
            # sentence about the filing so that sentence still closes what the
            # section says about the findings. Worded as what happens as the
            # run completes rather than as done, on the filing sentence's
            # terms: this report is written before the records are appended,
            # so a sentence saying they are kept would be untrue of a run
            # whose append failed, which events.log reports instead.
            if getattr(account, "judged", False):
                body.append(
                    "What the verification made of each finding the run left, "
                    "in its own words and with any restatement, is appended to "
                    "the story's judgement log under the committed history as "
                    "the run completes; where those records could not be "
                    "written, this run's events.log says so."
                )
            # Where the outcome of the filing is recorded, rather than what it
            # was: this report is written and committed before the filing runs,
            # so a count here would claim something that has not happened yet.
            # It is said only where something was named above, because a run
            # with nothing to send on has no filing outcome to point at.
            body.append(
                "Which of the briefs above reached the queue is not known when "
                "this report is written, because the filing runs after the "
                "completion commit: it is recorded in this run's events.log and "
                "in the story's inspection log under the committed history."
            )
        else:
            body.append(
                "This run's inspection found nothing to route to the story "
                "and nothing to send on."
            )
    # The decisions close the section whatever the workflow declares. An
    # account that could not be derived carries none, so a run whose account
    # failed says that and nothing more.
    body.extend(_named_decisions(account.decisions))
    return "## Findings\n" + "\n\n".join(body) + "\n\n"


def _named_findings(findings, *, with_ground: bool = True) -> str:
    """One clause per finding, naming its slug and the ground recorded for it.

    A finding about a file beside the change says so instead of a ground: it
    was never put to the verdict, and reporting its absent ground as a verdict
    that said nothing would be a claim about a judgement nobody made.
    `with_ground` is false for the findings the run fixed, which were not left
    and so have no ground to report.
    """
    named: list[str] = []
    for one in findings:
        slug = one.slug or "a finding carrying no slug"
        if not with_ground:
            named.append(slug)
        elif one.beside_the_change:
            named.append(f"{slug} (about a file beside the change)")
        else:
            said = one.ground or "the verdict recorded no ground"
            # A finding filed after a drop the verdict asked for and that
            # could not be read says so, so the developer meets it knowing the
            # verdict meant to drop it.
            if set(getattr(one, "unreadable", ()) or ()) & set(
                    story_inspection.DROP_FIELDS):
                said += "; a drop was asked for and could not be read"
            named.append(f"{slug} ({said})")
    return "; ".join(named)


def _named_decisions(decisions) -> list[str]:
    """The decisions a run made on the developer's behalf, as the closing
    paragraphs of the account: one sentence saying what follows and the order
    it is in, then one paragraph per decision.

    A decision's paragraph opens with the finding it was made for, by its
    location, and the blast radius and confidence it was recorded with — the
    two things the order is decided by, so a reader skimming the top sees why
    a decision is there — and beneath that its question, its answer, the
    source it cites and its rationale. A decision a later verification
    rejected is marked rejected beside its levels and carries that
    verification's reason on a line of its own, one per rejection; a decision
    no verification rejected carries neither. No count is written.

    Every value is the record's own words with runs of whitespace collapsed,
    so a newline in a rationale cannot split one decision's paragraph in two,
    and a value the record did not carry is said to be missing rather than
    left blank. No decision renders nothing at all, which is what keeps the
    report of a run that recorded none what it was.

    A decision resting on the story's own code rather than on an existing
    source is told apart in its paragraph: its head says so, and a line
    beneath its source names the code it rests on and the repair commit that
    holds its change, so a reviewer reads that commit rather than looking for
    a source that supports it. It takes its place in the same order as every
    other decision. A decision citing a source is rendered as it always was.
    """
    if not decisions:
        return []
    paragraphs = [
        "Decisions this run made on the developer's behalf where its approved "
        "plan left a choice open, each resting on a source it cites or on code "
        "this story's own branch added. They are listed costliest to get "
        "wrong first and, among decisions equally costly, least sure first:"
    ]
    for one in decisions:
        mark = getattr(one, "rests_on_story_code", "")
        head = (f"- {_decision_text(one.finding)} — blast radius "
                f"{_decision_text(one.blast_radius)}, confidence "
                f"{_decision_text(one.confidence)}")
        if mark:
            head += " — rests on the story's own code"
        if one.rejections:
            head += " — rejected"
        lines = [
            head,
            f"  - Question: {_decision_text(one.question)}",
            f"  - Answer: {_decision_text(one.answer)}",
            f"  - Source: {_decision_text(one.source)}",
        ]
        if mark:
            lines.append(
                f"  - Rests on code this story's own branch added rather than "
                f"on an existing source: {_decision_text(mark)}; its change is "
                f"the repair commit "
                f"{_decision_text(getattr(one, 'repair_commit', ''))}, made "
                f"on top of the checkpoint "
                f"{_decision_text(getattr(one, 'checkpoint', ''))}"
            )
        lines.append(f"  - Rationale: {_decision_text(one.rationale)}")
        for reason in one.rejections:
            said = " ".join(str(reason).split())
            lines.append(
                f"  - Rejected by the verification this repair returned to: "
                f"{said}"
                if said else
                "  - Rejected by the verification this repair returned to, "
                "which gave no reason"
            )
        paragraphs.append("\n".join(lines))
    return paragraphs


def _decision_text(value) -> str:
    """One value of a decision as its paragraph shows it: the record's words
    with whitespace collapsed, or a statement that the record carried none.
    """
    said = " ".join(str(value).split()) if value is not None else ""
    return said or "none recorded"


#: The record the stage that writes the validation keeps of what it authored,
#: read here by the fixed name every reader of it uses, and the optional list
#: in it naming the existing tests a run removed with the criterion each meets
#: and why. The three field names are the record's; the criteria themselves
#: are the target's standards' and are held nowhere here.
TEST_RESULTS_RECORD = "test-results.json"
REMOVED_TESTS = "removed_tests"
REMOVED_TEST = "test"
REMOVED_CRITERION = "criterion"
REMOVED_REASON = "reason"


def removed_tests_recorded(run_dir: Path) -> tuple[list[dict], str]:
    """The tests the record this run ends with lists as removed, and why the
    list could not be read where it could not.

    Answers an empty list and no problem where the record is absent, carries
    no list or carries an empty one, which is every run whose story removed no
    test. Answers a problem, and no entries, where the record is there and its
    list cannot be read: a file that cannot be opened or decoded, a record
    that is not an object, a list that is not a list, or an entry that is not
    an object carrying the three texts. It raises on nothing, because it feeds
    a report and nothing routes on it.
    """
    path = run_dir / TEST_RESULTS_RECORD
    if not path.is_file():
        return [], ""
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return [], f"{TEST_RESULTS_RECORD} could not be read ({error})"
    if not isinstance(record, dict):
        return [], f"{TEST_RESULTS_RECORD} is not an object"
    removed = record.get(REMOVED_TESTS)
    if removed is None:
        return [], ""
    if not isinstance(removed, list):
        return [], f"{REMOVED_TESTS} in {TEST_RESULTS_RECORD} is not a list"
    for position, entry in enumerate(removed, start=1):
        if not isinstance(entry, dict) or not all(
                isinstance(entry.get(field), str)
                for field in (REMOVED_TEST, REMOVED_CRITERION, REMOVED_REASON)):
            return [], (f"entry {position} of {REMOVED_TESTS} in "
                        f"{TEST_RESULTS_RECORD} does not carry the test, the "
                        f"criterion and the reason as text")
    return removed, ""


def removed_tests_section(run_dir: Path) -> str:
    """The completion report's account of the existing tests this run removed,
    each with the criterion it meets and why, in the record's own words.

    Present only where the record this run ends with lists a removal, so the
    report of a run that removed no test is byte for byte what it was before
    this section existed. A list that cannot be read is reported in a sentence
    in the section's place, and anything else that goes wrong here is reported
    the same way rather than raised: the completion report is a required
    artifact of every completed run, and nothing added to it may stop it
    being written. The criterion is rendered as the record states it and is
    checked against nothing, because the criteria are the target's standards'
    to state and are held nowhere in the harness.
    """
    try:
        removed, problem = removed_tests_recorded(run_dir)
        if problem:
            return (
                f"## Removed Tests\nThe list of tests this run removed could "
                f"not be read: {problem}. Read {TEST_RESULTS_RECORD} in the "
                f"run directory for what it holds.\n\n"
            )
        if not removed:
            return ""
        lines = [
            "The existing tests this run removed because its story called for "
            "removing them, each with the criterion it meets in the "
            "repository's testing standards and why, as the record the run "
            "ended with lists them:"
        ]
        for entry in removed:
            # The record's own words with whitespace collapsed, read the way a
            # decision's values are, so a newline in a reason cannot split one
            # removal's item in two.
            lines.append(
                f"- {_decision_text(entry.get(REMOVED_TEST))}\n"
                f"  - Criterion: {_decision_text(entry.get(REMOVED_CRITERION))}\n"
                f"  - Why: {_decision_text(entry.get(REMOVED_REASON))}"
            )
        return "## Removed Tests\n" + "\n".join(lines) + "\n\n"
    except Exception as error:  # noqa: BLE001 - a report never stops completion
        return (
            f"## Removed Tests\nThe list of tests this run removed could not "
            f"be read: {error}. Read {TEST_RESULTS_RECORD} in the run "
            f"directory for what it holds.\n\n"
        )


class _UnrecordedCompletion(Exception):
    """A completion whose record or commit could not be made, saying which.

    `failed_write` is whether what stopped it was a write that failed or a
    commit git refused — which freeing the disk or putting git right clears,
    so the resume is exempt from the unchanged-since-escalation guard — rather
    than a defect in the harness's own code, which would only be met again.
    """

    def __init__(self, reason: str, *, failed_write: bool):
        super().__init__(reason)
        self.failed_write = failed_write


#: Where state.json is kept, as it stood before a completion began, while the
#: completion records itself: in the repository's common git directory beside
#: the run lock, where no commit can carry it and no reader of the run
#: directory meets it.
STATE_BEFORE_COMPLETION_TEMPLATE = "l5-run-{story_id}.state-before-completion"


def _state_before_completion_places(run_dir: Path, target_root: Path,
                                    story_id: str) -> list[Path]:
    """Where the state kept through a completion may be, in the order tried.

    The common git directory first. A hard link cannot cross filesystems, so
    where that directory is on another one — or there is none — the run
    directory itself, which is on the state file's filesystem by definition.
    """
    common, _ = worktrees.common_git_dir(target_root)
    places = []
    if common is not None:
        places.append(common / STATE_BEFORE_COMPLETION_TEMPLATE.format(story_id=story_id))
    places.append(run_dir / f".{_state_path(run_dir).name}.before-completion")
    return places


def _keep_state_before_completion(run_dir: Path, target_root: Path,
                                  story_id: str) -> tuple[Path | None, str]:
    """Keep state.json as it stands under a second name; the name, or why not."""
    state_file = _state_path(run_dir)
    if not state_file.is_file():
        return None, f"there was no {state_file} to keep"
    problems = []
    for place in _state_before_completion_places(run_dir, target_root, story_id):
        try:
            return atomic_write.keep_previous(state_file, place), ""
        except OSError as error:
            problems.append(f"{place}: {error}")
    return None, "; ".join(problems)


def _put_back_state_before_completion(kept: Path | None, not_kept: str,
                                      run_dir: Path) -> str:
    """Put state.json back as it was before the completion; '' or why it could not be.

    Never raises: what could not be done is said, and the escalation that
    follows is still attempted.
    """
    if kept is None:
        return (
            f"state.json could not be kept as it was before the completion "
            f"({not_kept}), so it could not be put back"
        )
    try:
        atomic_write.put_back(kept, _state_path(run_dir))
    except OSError as error:
        return (
            f"state.json could not be put back as it was before the completion "
            f"from {kept}: {error}"
        )
    return ""


def _drop_state_before_completion(run_dir: Path, target_root: Path,
                                  story_id: str) -> None:
    """Remove the state kept through a completion, wherever it was kept.

    Best effort: a name left behind is replaced by the next completion's keep
    and read by nothing.
    """
    for place in _state_before_completion_places(run_dir, target_root, story_id):
        try:
            place.unlink(missing_ok=True)
        except OSError:
            pass


def _escalates_a_completion_it_cannot_record(complete):
    """End a completion that could not be recorded as an escalation instead.

    A completion records itself and then commits, and the commit is how a
    finished run is recognised. Where a write before that commit fails, or git
    refuses the commit, the run has not finished in any sense a later run can
    read, so it ends escalated at the stage it finished, with a reason saying
    which, and the stop is recorded on the state as a write failure so running
    the story again re-enters that stage rather than being refused for nothing
    having changed. A part of the record that met a defect in the harness's
    own code ends the completion escalated the same way, its traceback already
    printed, but is not recorded as a write failure: nothing outside the
    harness clears it, so a resume with nothing changed is refused as any
    ordinary escalation's is. A failure after the completion commit was made
    is not this wrapper's: the run is finished, and the failure goes on to
    run_story's boundary as any other would.

    The completion's first write is its state, recorded as completed, so that
    the commit carries it. On a disk that stays full the escalation cannot
    write its own state over that, and a completed status left by a
    completion that never committed would have the next run refuse the story
    as finished. So before the completion begins, state.json is kept under a
    second name (`atomic_write.keep_previous`), and where the completion does
    not commit it is put back (`atomic_write.put_back`) before the escalation
    writes: both need no space. The escalation's own state then lands over it
    where it can be written, and where it cannot, state.json holds byte for
    byte what it held before the completion began — the run recorded as
    running at the stage it finished, which the next run resumes as a run
    whose process stopped without recording it, once what the run left
    uncommitted is committed. On each of those paths stderr then says what
    state.json records, read rather than assumed. An error of any other kind
    that escapes the completion before its commit has the kept state put back
    too, and is then raised with its traceback, with nothing printed about
    the state; the next run resumes it as a run whose process died.
    """

    @functools.wraps(complete)
    def complete_or_escalate(run_dir, state, story, target_root, **kwargs):
        finished_stage = state.current_stage
        head_before = _revision(target_root)

        def committed() -> bool:
            return bool(head_before) and _revision(target_root) != head_before

        kept, not_kept = _keep_state_before_completion(
            run_dir, target_root, state.story_id)
        try:
            try:
                return complete(run_dir, state, story, target_root, **kwargs)
            except _UnrecordedCompletion as stopped:
                reason = str(stopped)
                on_a_failed_write = stopped.failed_write
            except OSError as error:
                if committed():
                    raise
                reason = (
                    f"the completion could not be recorded before its commit, "
                    f"so the run did not complete: {error}"
                )
                on_a_failed_write = True
            except BaseException:
                if not committed():
                    _put_back_state_before_completion(kept, not_kept, run_dir)
                raise
            put_back = _put_back_state_before_completion(kept, not_kept, run_dir)
            state.current_stage = finished_stage
            state.stopped_on_failed_write = on_a_failed_write
            code = _escalate(
                run_dir, state, reason,
                target_root=target_root, harness_root=kwargs.get("harness_root"),
            )
            if put_back:
                print(f"l5-run: {put_back}", file=sys.stderr)
            print(f"l5-run: {_what_the_state_file_records(run_dir)}.", file=sys.stderr)
            return code
        finally:
            _drop_state_before_completion(run_dir, target_root, state.story_id)

    return complete_or_escalate


@_escalates_a_completion_it_cannot_record
def _complete(run_dir: Path, state: RunState, story: dict, target_root: Path,
              *, config: dict | None = None,
              harness_root: Path | None = None,
              stages: list[dict] | None = None) -> int:
    # Every part of the completion's record up to its commit is attempted and
    # none raises: a part that fails is named with its cause, reported, and
    # the completion is not committed — the wrapper above ends the run
    # escalated at the stage it finished instead. The state is written as
    # completed first, so the commit carries it; the wrapper kept state.json
    # as it stood before this write, and puts that back where the completion
    # does not commit, so a completed status never outlives a completion that
    # did not commit, even where the escalation cannot write its own state.
    recording = StopRecording("completion")
    part = recording.attempt
    state.status = "completed"
    state.current_stage = ""
    part("state.json", lambda: save_state(run_dir, state))
    # The schema marks title required and the run cannot reach here without
    # having passed validation, so a missing title is a loud failure rather
    # than a silently empty report.
    title = story["story"]["title"]
    # The same sentence the end-of-run note carries, under Next Step, when the
    # startup read counted records past the retention bound; the report is
    # byte-for-byte what it was otherwise.
    past_bound = _history_past_bound_report()
    next_step = (
        "Review the branch and merge it when you accept the story."
        + (f" Also: {past_bound}." if past_bound else "")
    )
    # What became of every problem this run found in its own work, and every
    # decision it made on the developer's behalf. Derived beside the filing it
    # must agree with, from what the run directory already holds — the
    # decisions read through the same projection the decision log is written
    # by — and guarded there: the section below renders whatever it returns,
    # and a derivation that could not be made renders as a sentence saying
    # so, because the completion report is a required artifact of every
    # completed run and nothing added to it may stop it being written. A run
    # whose workflow declares no inspection gets the section only where it
    # recorded a decision.
    account = story_inspection.account_for_the_report(
        run_dir, stages or [], target_root=target_root, config=config
    )
    # What becomes of the branch, in a section of its own ahead of Next Step.
    # Written now, before the completion commit, so where a remote resolves it
    # says what is about to happen and that it is rewritten if that does not
    # happen; the push itself comes after every commit this run makes. The
    # remote is found by the lookup `push_story_branch` uses. Where no agent
    # takes a turn between here and the push, the push reads the answer the run
    # holds from here, so the section cannot name a remote the push does not
    # reach. Where the post-story inspection runs below, an agent's turn comes
    # between them, so the run forgets that answer after it and the push asks
    # git again, as it did before the run held anything.
    remote = git_remote.resolve(target_root, state.branch)
    branch_report = branch_section(remote, state.branch)
    # Whether a stage of this workflow declares an inspection decides two
    # things below: what the cost line can say its figure includes, and which
    # of the two end-of-run steps follows the completion commit. One reading
    # serves both, so the report cannot describe one path while the run takes
    # the other. Where a stage declares one, every inspection has spent by the
    # time this report is written; where none does, the inspection after a
    # completed story is made below the completion commit, after this report,
    # so its spend is not in the figure.
    inspected_before_the_report = bool(inspection_declaration(stages or []))
    # The existing tests this run removed, each with the criterion it meets
    # and why, beside the findings account: present only where the record the
    # run ends with lists a removal, and a sentence where that list cannot be
    # read, so it can neither change the report of a run that removed nothing
    # nor stop the report being written.
    removed_report = removed_tests_section(run_dir)
    report = (
        f"# {state.story_id} Completion Report\n\n"
        f"## Story\n{title}\n\n"
        f"## Outcome\nCompleted on branch {state.branch} after "
        f"{state.retry_count} retr{'y' if state.retry_count == 1 else 'ies'}.\n\n"
        # From the record rather than the live allowance, which is
        # entry-scoped: what the run cost is the whole run's question.
        f"## Cost\nThis run cost {format_usd(recorded_cost(run_dir))}, "
        + (
            "summed from what each stage invocation and each inspection "
            "reported. cost.json records them one by one; what the "
            "inspections spent is never counted against the allowance the "
            "run ceiling is compared against.\n\n"
            if inspected_before_the_report else
            "summed from what each stage invocation reported. cost.json "
            "records them one by one. The inspection of this story's change, "
            "where one is made, is made after this report, once the "
            "completion is committed, and appends what it spends to "
            "cost.json afterwards, so cost.json's total ends higher than "
            "this figure by that amount; what an inspection spends is never "
            "counted against the allowance the run ceiling is compared "
            "against.\n\n"
        )
        + f"## Evidence\n"
        f"- {TEST_RESULTS_RECORD}\n"
        f"- verification/iteration-{state.verification_iterations}.json (passed)\n"
        f"- documentation-report.md\n\n"
        f"{_findings_account_section(account)}"
        f"{removed_report}"
        f"{branch_report}"
        f"## Next Step\n{next_step}\n"
    )
    part("completion-report.md", lambda: _write_text(run_dir / "completion-report.md", report))
    _git(target_root, "add", "-A")
    # The staging question is asked about the *work* and answered before
    # anything is appended, then held. Appending first and looking at the index
    # afterwards would make the tree dirty at the three-way choice every time,
    # and the amend case below — a clean tree standing on this story's own
    # escalation commit — would never occur again: the staged history line
    # alone would route every completion to the ordinary commit. Asking first
    # and re-staging afterwards keeps the choice about what the stages left and
    # still sweeps the run's own completion record into the commit that
    # completion leaves.
    stages_left_work = _git(target_root, "diff", "--cached", "--quiet").returncode != 0
    # The record is appended *before* the commit, which is the rule every
    # terminal path follows: `_escalate`, the budget stop that goes through it,
    # and `_pause` all write their record and then commit it. The cost is that a
    # record states an outcome a moment before that outcome is demonstrably
    # committed; the alternative is the untracked record this ordering exists to
    # remove, so it is accepted. append_event is the only writer of the history
    # logs and nothing later in the run stages the completion's own record, so
    # a completion appended after the commit is a completion whose own record
    # is untracked. (The two record commits below the completion commit — of
    # what the run directory gained after it, and of a push that did not land —
    # stage the run directory alone: what the inspection appends to the history
    # is committed by its own record commit, and the account of a push is a
    # note, which reaches no history log.)
    #
    # The end-of-run note about records past the retention bound goes first,
    # for the same reason and so the completion entry stays the last thing the
    # history says; it appends nothing when the startup read counted nothing.
    part("the retention note", lambda: _report_history_past_bound(run_dir))
    # Beside it, and for the same reason, the line saying the item-update
    # command moved under the run. It was appended after the completion commit
    # until story-226, which left a target that tracks its run directory with
    # that one line uncommitted; written here it is inside the commit with
    # everything else. Its content and the condition that writes it are
    # unchanged, and it appends nothing where the command did not move.
    part(
        "the moved-command note",
        lambda: _report_moved_item_command(run_dir, config or {}, target_root),
    )
    # And, where the account could not be derived, why — where the rest of the
    # inspection machinery reports its failures. The report already says it,
    # and this is what a reader of the run's own record meets; it goes before
    # the completion entry so that entry stays the last thing the history
    # says, and appends nothing at all for a run whose account was derived.
    if account.problem:
        print(
            f"the account of this run's findings could not be derived: "
            f"{account.problem}",
            file=sys.stderr,
        )
        # A note, which is append_event's default kind: one kind is spelled
        # in one function, and `note` is already run_story's to spell — the
        # same reason the end-of-run note above names no kind either.
        part(
            "the note that the account could not be derived",
            lambda: append_event(
                run_dir,
                f"the account of what became of this run's findings could not "
                f"be derived: {account.problem}; the completion report says so "
                f"in place of the account",
            ),
        )
    # What each verification made of every finding the run left, kept in the
    # judgement log the cross-run history declares — the run directory that
    # holds the accounting is deleted when the story is cleaned up, and these
    # words would go with it. Appended here, after the staging question is
    # answered and before the completion entry, for the reason the notes above
    # are: the completion commit carries them, and the completion entry stays
    # the last thing the history says. Total: a record that cannot be written
    # is said on stderr and in events.log, and the run completes. A run whose
    # verifications left nothing appends nothing.
    story_inspection.keep_judgements(
        run_dir, stages or [], target_root=target_root, config=config
    )
    if recording.failures:
        recording.report(run_dir)
        raise _UnrecordedCompletion(
            "the completion could not be recorded before its commit, so the run "
            "did not complete: " + "; ".join(recording.failures),
            failed_write=not recording.defect,
        )
    head_before = _revision(target_root)
    append_event(
        run_dir,
        f"story completed on branch {state.branch}",
        kind="story-completed",
    )
    _git(target_root, "add", "-A")
    # Three outcomes, decided by what staging left and by what the branch tip
    # is. `--allow-empty` in two of them, for the reason the escalation commits
    # carry it: the commit is how a finished run is recognised —
    # completion_commits reads it, and the pre-flight that refuses a re-run
    # onto a finished branch reads that — so a run whose last stage changed no
    # repository file must still leave one. Before story-045 the documenter ran
    # last and all but guaranteed a dirty tree here; with the verifier last, a
    # run that entered at it writes only run-directory artifacts, which a
    # repository ignoring its run directory has nothing to commit from.
    #
    # The middle case is the one story-065 adds. An empty commit exists on the
    # branch and says the story finished, but a rebase merge discards it and a
    # squash folds it, so a run that escalated and then resumed reached the
    # trunk with nothing saying it had ended. When the tree is clean *and* the
    # branch tip is an escalation commit of the story being run, the completion
    # message amends that commit instead: the trunk then sees one commit that
    # both carries the work the escalation committed and says the story
    # finished, which every merge method preserves. The amend is confined to
    # exactly that shape — the escalation is recognised through
    # `escalated_story`, by what the commit says about itself rather than by
    # its position or by counting — because rewriting anyone else's commit,
    # including another story's escalation, is not this run's to do.
    if stages_left_work:
        committed = _git(target_root, "commit", "--allow-empty", "-m",
                         completion_commit_message(state, title))
    elif _head_escalated(target_root) == state.story_id:
        committed = _git(target_root, "commit", "--amend", "--allow-empty", "-m",
                         completion_commit_message(state, title, amended=True))
    else:
        committed = _git(target_root, "commit", "--allow-empty", "-m",
                         completion_commit_message(state, title))
    # A commit git refused leaves HEAD where it stood, and a run whose
    # completion commit was not made has not finished in the sense a later run
    # reads — `completion_commits` finds nothing — so it ends escalated at the
    # stage it finished rather than recording itself completed. Where HEAD
    # could not be read before the commit, nothing is established either way
    # and the completion stands. Whether the commit was made is decided by
    # HEAD; why it was not is what git said, recorded in git's words as a
    # refused escalation or pause commit is.
    if head_before and _revision(target_root) == head_before:
        refused = (
            f"git refused the completion commit on {state.branch}: "
            f"{_git_words(committed)}"
            if committed.returncode != 0
            else f"git did not make the completion commit on {state.branch}"
        )
        raise _UnrecordedCompletion(
            f"{refused}; HEAD is still {head_before[:12]}, so the run did not "
            f"complete",
            failed_write=True,
        )
    # The commit is made, so the completed state stands and the state kept
    # in case it had to be put back is no longer needed. Dropped here rather
    # than only when the wrapper returns, so a copy the run directory had to
    # hold is gone before the record commits below look at that directory.
    _drop_state_before_completion(run_dir, target_root, state.story_id)
    # The post-story inspection, between the completion commit above and the
    # sweep below, and both halves of that position are load-bearing. It is
    # below the commit so that a slow inspection cannot delay the durability of
    # the work — an inspection is an agent invocation, and nothing about
    # whether the story's work survives may wait on one. It is above the sweep
    # so that a brief it enqueues is filed by that same sweep rather than
    # waiting for the next run to drain the queue. story-092's criterion that
    # `_complete` sweeps after the completion commit stays exactly true: this
    # inserts between the two and moves neither.
    #
    # It must not refuse, for the reason the sweep beside it must not. It
    # returns nothing, so there is no value to branch on here, and it raises on
    # no path, so nothing below it is conditional on it having worked.
    #
    # Since story-147 it happens here **only where no stage of the loaded
    # workflow declares an inspection of its own**. A workflow that declares one
    # has already inspected this story's change before that stage was entered,
    # and inspecting again from here would read the same diff a second time and
    # file against the next story what the last one has already answered. A
    # workflow declaring none is unchanged: same position, same scope, same
    # filing, same record.
    if not inspected_before_the_report:
        story_inspection.inspect_after_story(
            run_dir, target_root, config or {}, harness_root, state.story_id,
            stages or [],
        )
        # That inspection is an agent's turn, and an agent may run
        # `git branch` — the Bash guard denies no form of it and both shipped
        # configurations grant it — whose `--set-upstream-to`, `--track` and
        # `--unset-upstream` write a branch's tracking setting. So the answer
        # to which remote answers for a branch, which the report's branch
        # section above was resolved from, is not held across it: the push
        # below asks git again, as it did before the run held anything.
        held_answers.forget(git_remote.REMOTE_FOR_A_BRANCH)
    else:
        # A workflow declaring an inspection inspected each attempt's change
        # before its declaring stage and filed none of it: what those
        # inspections held, and what the final verdict left unanswered, is
        # filed here, once, from the final attempt — in the same position and
        # for the same two reasons, below the commit so the durability of the
        # work never waits on a queue and above the sweep so the same sweep
        # drains what this filed. It must not refuse, for the reason its
        # neighbour must not: it returns nothing and raises on no path, so
        # nothing below it is conditional on it having worked.
        story_inspection.file_at_completion(
            run_dir, target_root, config or {}, harness_root, state.story_id,
            stages or [],
        )
    # Both of those write into the run directory below the completion commit —
    # lines in events.log and execution-history.json, an entry in cost.json —
    # and their own record commits stage the cross-run history alone. Where the
    # run directory is tracked and shows changes, those records are committed
    # here, before the push, so a target that tracks its run directory is left
    # with nothing uncommitted whatever becomes of the push, and the tip the
    # push sends carries them. A target that ignores its run directory gets no
    # commit. Guarded inside, so nothing below is conditional on it working.
    _commit_completion_records(run_dir, state, target_root)
    # The push, after the last commit this run makes before it — the completion
    # commit above, the record commit the inspection or the completion filing
    # makes, and the commit of the run directory's records just above — and
    # before the suite-pass publish, the sweep and the tracker status below, so
    # that when the publishing command and the item command run the remote
    # already holds the branch tip. A run that
    # escalates or pauses never reaches here and pushes nothing: its branch is
    # the developer's to inspect, not work offered for merging. What the push
    # did is reported by `_report_push`, which returns the push it made — or
    # None where the push could not be attempted — so the tracker status below
    # is decided from it and the withheld line can say which case it met; it
    # raises on no path and decides no status and no exit code.
    push = _report_push(
        run_dir, state, target_root, report, branch_report, remote
    )
    # The suite-pass publish, the push's sibling and on the item status's
    # terms: only after a push that landed, said on stderr alone, refusing
    # nothing and changing no exit status, with nothing retrying it. It writes
    # to no file, because after the push the tree must stay as the push left
    # it. Where the clean-clone record shows the configured test command ran
    # unnarrowed, exited zero and tested exactly the files the pushed tip holds
    # outside the record directories, the configured command is handed the
    # pushed commit to record the pass on; an unconfigured command invokes
    # nothing and says nothing.
    _publish_suite_pass(state, target_root, config or {}, stages or [], push,
                        remote, run_dir)
    # The second opportunistic sweep, *after* the completion commit and not
    # before it. A sweep talks to a provider that may be slow or unreachable,
    # and nothing about the durability of the work may wait on that: the work
    # is committed above, and only then is the queue offered to the network.
    #
    # This one must not refuse either, for the reason the pre-flight sweep must
    # not: making it consistent with the checks that refuse would let a queue
    # nobody can drain turn a finished story into a failed one. Its result is
    # read by nothing — the return below is 0 whatever the sweep found — and
    # `_escalate` and `_pause` sweep nothing at all, so a crashed, escalated or
    # paused run leaves its entries in the repository's one queue. That queue
    # is the repository's rather than this working tree's, which is what makes
    # leaving them safe: both readers named here reach the same directory
    # whichever tree they stand in — the next run's pre-flight sweep, whatever
    # story it is running and whatever worktree it works in, and an explicit
    # l5-sync, wherever in the repository it is invoked from.
    #
    # It is the one sweep that reports into no run directory, and that is the
    # same rule seen from the other side rather than an inconsistency. Every
    # line this run appends before its push is inside a commit above, where the
    # run directory is tracked: the completion commit holds what was appended
    # before it, and the commit of the run directory's records holds what the
    # inspection or the completion filing appended after it. A push that
    # landed writes nothing anywhere, so the tip the remote holds is the tip
    # the run leaves; a push that did not land, or could not be attempted at
    # all, appends its account and commits it, again only where the run
    # directory is tracked. The suite-pass publish just above writes to no
    # file either, and says what it did on stderr. A line the sweep appended
    # would leave events.log and execution-history.json modified, and in a
    # target that tracks its run directory the *next* run's clean-tree
    # pre-flight then refuses — the sweep having become the thing that blocks a
    # run, which is the one outcome this whole design exists to prevent. So the
    # sweep runs and reports nowhere. What it did is observable where it can be
    # observed without writing: at the transport, which is called after the
    # commit.
    outbox_sweep.sweep(target_root, config or {}, harness_root)
    # The run's completion moment, beside that sweep and reported the way it
    # is reported: on stderr, appending nothing to events.log, to
    # execution-history.json or to any other file. A line appended after the
    # completion commit leaves the tree dirty for the next run's clean-tree
    # pre-flight to refuse on, which is the rule the sweep above already obeys
    # and the one thing this report may not break — a run that finished is
    # finished whether or not its tracker heard, so a status update must not be
    # able to fail the thing it reported on.
    #
    # It is asked for only where the push landed or no remote resolved. A push
    # that did not land is either one established to have left the remote's
    # branch short of the work, or one git reported as made while the remote
    # could not be read back to confirm it — and since planning reserves a
    # story's number by pushing its branch, the remote always holds one,
    # carrying the plan alone, so a board saying "ready to merge" would invite
    # exactly the merge that brings in the plan and nothing else unless the
    # remote is known to hold the tip. So it is withheld, and the terminal says
    # so and why, in words that claim nothing about the remote where it could
    # not be read; the account in events.log is what makes the decision
    # reconstructable afterwards. Without a remote there is no stale branch to
    # merge from, and it is sent as before.
    #
    # Nothing branches on the result: the return below is 0 whatever it found,
    # and a story carrying no brief key or a target configuring no command
    # invokes nothing and says nothing.
    named = brief_key.story_name_of(state.story_id, story)
    if push is None or not push.may_announce:
        if item_status_would_be_sent(story, config or {}):
            print(
                f"item status {item_update.READY_TO_MERGE} was withheld for "
                f"{named}: {_withheld_because(push, state.branch)}",
                file=sys.stderr,
            )
        return 0
    moved = announce_item_status(
        story, config or {}, target_root, item_update.READY_TO_MERGE
    )
    if moved is not None:
        print(
            f"item status {item_update.READY_TO_MERGE} sent for {named}"
            if moved.published
            else f"item status {item_update.READY_TO_MERGE} was not sent for "
            f"{named}: {moved.reason}",
            file=sys.stderr,
        )
    return 0


def clean_clone_artifact(stages: list[dict]) -> str:
    """The record the workflow's clean-clone check writes, or empty where none is declared."""
    for stage in stages:
        declaration = stage.get("clean_clone")
        if isinstance(declaration, dict) and isinstance(declaration.get("result"), str):
            return declaration["result"]
    return ""


def _publish_suite_pass(
    state: RunState, target_root: Path, config: dict, stages: list[dict],
    push: BranchPush | None, remote: str, run_dir: Path,
) -> None:
    """Hand the configured suite-pass command the pushed commit, or say why not.

    Invoked once, after `_report_push`. Nothing is invoked and nothing is said
    where no command is configured. Otherwise `suite_pass.decide` says whether
    the push landed and whether the clean-clone record is an unnarrowed pass of
    exactly the files the pushed tip holds outside the record directories, and
    either the command is run through `item_update.invoke` — the one invocation
    the item-update command runs through too — or one line says why nothing
    was published. Every outcome is one line on stderr: nothing here writes to
    a file, retries, refuses or changes the run's exit status, and a failure
    anywhere in it is that one line rather than a raise.
    """
    named = story_named(run_dir, state.story_id)
    try:
        command, declared = suite_pass.settings(config)
        if not command:
            return
        timeout, problem = item_update.bound_from(
            declared, suite_pass.TIMEOUT_KEY, suite_pass.DEFAULT_TIMEOUT_SECONDS,
            "a suite-pass command",
        )
        if problem:
            print(f"no suite pass was published for {named}: the "
                  f"configuration it runs under was refused: {problem}",
                  file=sys.stderr)
            return
        artifact = clean_clone_artifact(stages)
        landed = push is not None and push.landed
        decision = suite_pass.decide(
            run_dir / artifact if artifact else None, target_root, config,
            story_id=state.story_id,
            remote=push.remote if push is not None else remote,
            commit=push.standing.local_tip if landed else "",
        )
        if decision.question is None:
            print(f"no suite pass was published for {named}: "
                  f"{decision.reason}", file=sys.stderr)
            return
        answer = item_update.invoke(command, timeout, decision.question,
                                    target_root)
        question = decision.question
        if answer.published:
            print(f"published the suite pass for {named} on "
                  f"{question['commit'][:12]} at {question['remote']}, naming "
                  f"tree {question['tree']}", file=sys.stderr)
        else:
            print(f"no suite pass was published for {named}: "
                  f"{answer.reason}", file=sys.stderr)
    except Exception as problem:  # noqa: BLE001 - a publish may not fail a completion
        print(f"no suite pass was published for {named}: {problem}",
              file=sys.stderr)


def _withheld_because(push: BranchPush | None, branch: str) -> str:
    """Why ready_to_merge was withheld, for the line that says it was.

    Where git exited zero and the remote could not be read back, it says the
    push could not be confirmed and that it is not known whether the remote's
    branch holds the work, claiming nothing about the remote. In every other
    case something established that the remote does not hold the tip — or the
    push was never attempted — and it says the branch did not reach the remote.
    """
    if push is not None and push.unconfirmed:
        return (
            f"{push_opening(push)}, so the board is not told the story is ready "
            f"to merge while it is not known whether the remote's branch holds "
            f"the work"
        )
    remote = push.remote if push is not None and push.remote else "its remote"
    return (
        f"{PUSH_NOT_REACHED.format(branch=branch, remote=remote)}, so the board "
        f"is not told the story is ready to merge while the remote's branch "
        f"lacks the work"
    )


def _report_push(
    run_dir: Path, state: RunState, target_root: Path, report: str,
    branch_report: str, remote: str,
) -> BranchPush | None:
    """Push the completed run's branch and say what became of it.

    Returns the push it made, so the caller decides the ready_to_merge status
    from it — `BranchPush.may_announce`, true where the push landed or no
    remote resolved — and can say which case it met where the status is
    withheld; or None where the push could not be attempted at all, which
    withholds the status too.

    Where no remote resolves, nothing is spawned and nothing is written: the
    terminal says the branch exists only in this clone, which the completion
    report already says. Where the push landed, the terminal says so and
    nothing is written to any file, so the tip the remote holds is the tip the
    run leaves. Where it did not land, one account is composed once and used
    three times, identically: printed, appended to events.log as a note — a
    kind that routes to no cross-run history log — and written into the
    report's branch section with every other section byte for byte as it was.
    That account opens by saying the branch did not reach the remote, except
    where git exited zero and the remote could not be read back, where it opens
    by saying the push could not be confirmed (`push_opening`). Then, where the
    run directory is tracked and shows changes, those records are committed
    through `commit_escalated_work` under an "l5 recorded" subject no
    completion, escalation or pause reader recognises, and the terminal names
    that commit as one the remote does not hold.

    Where `push_story_branch` raises, the push was never made, and that is
    accounted for the same way: `unattempted_push_account` composes the one
    account — the exception's words, the commits on the branch `remote` is not
    known to hold, and the command that sends them — and it is printed,
    appended to events.log and written into the report's branch section, so
    the section no longer says the remote holds the tip. Where the run
    directory is tracked and shows changes, those records are committed under
    `PUSH_RECORD_SUBJECT`. `remote` is the one `_complete` resolved for the
    report's branch section. None is returned, so the status is withheld.

    A completion never fails on any of this. Every write is guarded on its own
    and a write that fails is said on the terminal; the guard around
    `push_story_branch` is what keeps a push that raises from failing the
    completion; and nothing here changes the run's status or exit code.
    """
    try:
        push = push_story_branch(target_root, state.branch)
    except Exception as problem:  # noqa: BLE001 - a push may not fail a completion
        try:
            account = unattempted_push_account(
                target_root, remote, state.branch, problem
            )
        except Exception as composing:  # noqa: BLE001 - reporting may not fail a completion
            account = (
                f"{state.branch} was not pushed, because the push could not be "
                f"attempted: {' '.join(str(problem).split())}; the account of "
                f"what the remote lacks could not be composed: {composing}"
            )
        _record_push_account(
            run_dir, state, report, branch_report, remote, account
        )
        if remote:
            _commit_push_record(
                run_dir, state, target_root,
                BranchPush(remote=remote, branch=state.branch), account,
            )
        else:
            _commit_completion_records(run_dir, state, target_root)
        return None
    if not push.remote:
        print(
            f"{state.branch} exists only in this clone: no remote is configured "
            f"for it, so it was not pushed",
            file=sys.stderr,
        )
        return push
    if push.landed:
        print(
            f"pushed {state.branch} to {push.remote}, which now holds its tip "
            f"{push.standing.local_tip[:12]}",
            file=sys.stderr,
        )
        return push
    try:
        account = push_account(push, target_root)
    except Exception as problem:  # noqa: BLE001 - reporting may not fail a completion
        account = (
            f"{push_opening(push)}, and the account of why could not be "
            f"composed: {problem}"
        )
    _record_push_account(
        run_dir, state, report, branch_report, push.remote, account
    )
    _commit_push_record(run_dir, state, target_root, push, account)
    return push


def _record_push_account(
    run_dir: Path, state: RunState, report: str, branch_report: str,
    remote: str, account: str,
) -> None:
    """Use the one account of a push that did not land, identically, three times.

    Printed on the terminal, appended to events.log as a note — a kind that
    routes to no cross-run history log — and written into the completion
    report in place of the branch section `branch_report` was, every other
    section byte for byte as it was. Each write is guarded on its own and a
    write that fails is said on the terminal, so nothing here raises.
    """
    print(account, file=sys.stderr)
    try:
        append_event(run_dir, account)
    except Exception as problem:  # noqa: BLE001 - reporting may not fail a completion
        print(
            f"the account above could not be appended to events.log: {problem}",
            file=sys.stderr,
        )
    try:
        _write_text(
            run_dir / "completion-report.md",
            report.replace(
                branch_report, branch_section(remote, state.branch, account),
                1,
            )
        )
    except Exception as problem:  # noqa: BLE001 - reporting may not fail a completion
        print(
            f"the completion report's branch section could not be rewritten "
            f"with the account above: {problem}",
            file=sys.stderr,
        )


#: The subject of the commit that records a push which did not land. It leads
#: with "l5 recorded", the convention the harness's other record commits follow,
#: and carries neither the completion subject's `<story-id>: ` shape nor the
#: completion marker, nor the escalation or pause subject's shape, so no reader
#: that recognises a finished, escalated or paused run recognises it.
PUSH_RECORD_SUBJECT = (
    "l5 recorded that {story_id}'s branch did not reach {remote}"
)

#: The subject of the commit that records a push which could not be confirmed:
#: git exited zero and the remote then could not be read back, so nothing
#: established what the remote holds and the subject does not say the branch
#: did not reach it. It follows the convention `PUSH_RECORD_SUBJECT` above
#: follows, for the same reason.
PUSH_UNCONFIRMED_RECORD_SUBJECT = (
    "l5 recorded that {story_id}'s push to {remote} could not be confirmed"
)

#: The subject of the commit that records what a completed run wrote into its
#: run directory after its completion commit and before its push — the lines
#: the post-story inspection or the completion filing appends to events.log
#: and execution-history.json, and the entry it adds to cost.json. It follows
#: the same convention as `PUSH_RECORD_SUBJECT` above, for the same reason: no
#: reader that recognises a finished, escalated or paused run recognises it.
COMPLETION_RECORD_SUBJECT = (
    "l5 recorded what {story_id}'s run wrote after its completion commit"
)


def _commit_tracked_run_directory(
    run_dir: Path, state: RunState, target_root: Path, reason: str,
    message: str,
) -> tuple[bool, str]:
    """Commit the run directory's changes, where it is tracked and shows any.

    Answers whether the run directory showed changes and the commit made of
    them, which is "" where none was made: a target that ignores its run
    directory shows no change there, so it answers (False, "") and gets no
    commit at all. The commit is made by `commit_escalated_work`, called and
    not changed, with the run directory as the one path it stages, so nothing
    outside the run directory is swept into it. Raises whatever git or the
    filesystem raises; each caller guards it and says what it means.
    """
    changed = _git(target_root, "status", "--porcelain", "--", str(run_dir))
    if changed.returncode != 0 or not changed.stdout.strip():
        return False, ""
    return True, commit_escalated_work(
        target_root, state, reason, run_dir=run_dir, message=message,
    )


def _commit_completion_records(
    run_dir: Path, state: RunState, target_root: Path,
) -> None:
    """Commit what the run wrote after its completion commit, before its push.

    The post-story inspection and the completion filing both run below the
    completion commit, and both write into the run directory — lines in both
    renderings of the event stream, an entry in cost.json — while their own
    record commits stage the cross-run history alone. A target that tracks
    its run directory would otherwise be left with those records uncommitted
    after every completion, for its next run's clean-tree pre-flight to refuse
    on, and the push would carry a tip short of them. So they are committed
    here, under `COMPLETION_RECORD_SUBJECT`, through the one helper the record
    of a push that did not land is committed through, and only where the run
    directory is tracked and shows changes: a target that ignores its run
    directory gets no commit, and a run whose completion wrote nothing there
    gets none either.

    Nothing is said on the terminal when the commit is made, since it is
    bookkeeping the push then carries with the rest. Guarded whole: a commit
    that could not be made is said on the terminal, and the completion goes on.
    """
    subject = COMPLETION_RECORD_SUBJECT.format(story_id=state.story_id)
    try:
        changed, sha = _commit_tracked_run_directory(
            run_dir, state, target_root, subject,
            f"{subject}\n\n"
            f"The records the post-story inspection or the completion filing "
            f"wrote into the run directory after the completion commit, "
            f"committed before the branch is pushed so the remote's tip "
            f"carries them and the run directory is left with nothing "
            f"uncommitted.\n",
        )
        if changed and not sha:
            print(
                f"the records {story_named(run_dir, state.story_id)}'s run wrote "
                f"after its completion "
                f"commit could not be committed on {state.branch}, so the run "
                f"directory is left with them uncommitted",
                file=sys.stderr,
            )
    except Exception as problem:  # noqa: BLE001 - recording may not fail a completion
        print(
            f"the records {story_named(run_dir, state.story_id)}'s run wrote "
            f"after its completion "
            f"commit could not be committed on {state.branch}: {problem}",
            file=sys.stderr,
        )


def _commit_push_record(
    run_dir: Path, state: RunState, target_root: Path, push: BranchPush,
    account: str,
) -> None:
    """Commit what a push that did not land wrote, where the run directory is tracked.

    A target that tracks its run directory would otherwise be left with the
    account in events.log and the rewritten report uncommitted, for its next
    run's clean-tree pre-flight to refuse on. A target that ignores its run
    directory shows no change there and gets no commit at all. The commit is
    made through `_commit_tracked_run_directory`, so by `commit_escalated_work`
    with the run directory as the one path it stages; its message is the
    account under `PUSH_RECORD_SUBJECT`, or under
    `PUSH_UNCONFIRMED_RECORD_SUBJECT` where git exited zero and the remote
    could not be read back. The terminal then names the commit as one the
    remote does not hold, which the same command sends — unless the remote
    diverged, where no command is offered. Where the push was established not
    to have landed, it is one more the remote does not hold, sent with the
    rest; where the push could not be confirmed, it says only that the remote
    does not hold this commit, made after the push, and implies nothing about
    the rest of the branch.

    Guarded whole: a commit that could not be made is said on the terminal.
    """
    try:
        unconfirmed = push.unconfirmed
        subject = (
            PUSH_UNCONFIRMED_RECORD_SUBJECT if unconfirmed
            else PUSH_RECORD_SUBJECT
        ).format(story_id=state.story_id, remote=push.remote)
        changed, sha = _commit_tracked_run_directory(
            run_dir, state, target_root, account,
            f"{subject}\n\n{account}\n",
        )
        if not changed:
            return
        if not sha:
            print(
                f"the account above could not be committed on {state.branch}, "
                f"so the run directory is left with it uncommitted",
                file=sys.stderr,
            )
            return
        command = push_command(push.remote, state.branch)
        if unconfirmed:
            print(
                f"the account above was committed on {state.branch} as "
                f"{sha[:12]} ({subject}), a commit made after the push, which "
                f"{push.remote} does not hold; {command} sends it",
                file=sys.stderr,
            )
            return
        sends = (
            "" if push.standing is not None and push.standing.diverged
            else f"; {command} sends it with the rest"
        )
        print(
            f"the account above was committed on {state.branch} as "
            f"{sha[:12]} ({subject}), which {push.remote} does not hold "
            f"either{sends}",
            file=sys.stderr,
        )
    except Exception as problem:  # noqa: BLE001 - recording may not fail a completion
        print(
            f"the account above could not be committed on {state.branch}: "
            f"{problem}",
            file=sys.stderr,
        )


def _report_moved_item_command(
    run_dir: Path, config: dict, target_root: Path
) -> None:
    """Say in the run's events.log where the item command moved under the run.

    A run holds the configuration it loaded before the run directory existed,
    so a story whose own work moves the item-update command sends its
    ready-to-merge status through the path it has just removed. The line is
    appended with the other end-of-run notes, before the completion commit, so
    a target that tracks its run directory commits it with everything else; a
    reader meeting "was not sent" on the terminal learns from it whether the
    command is broken or merely the one the tree has moved on from.

    Nothing routes on it: the status that was sent is the status that was sent,
    the run's exit code is unchanged, and a completion may not fail on a report
    about itself — so every path here is guarded and every path returns.
    """
    try:
        moved = harness_config.moved_command(
            config, target_root, item_update.COMMAND_KEY
        )
        if moved is None:
            return
        append_event(run_dir, moved.describe())
    except Exception:  # noqa: BLE001 - noticing may not become a failure
        pass


# --------------------------------------------------------------------------
# One run of a story at a time
#
# A run holds a lock for its story for as long as its process lives, in the
# repository's common git directory, so every working tree of the repository
# resolves the same file. A second l5-run of a story whose lock another process
# holds is refused before it reads anything about the run's recorded state;
# once that process has exited, however it exited, the lock is free. The lock
# is the harness's one exclusive lock taken without waiting, the one the
# planning lock is also taken through.
# --------------------------------------------------------------------------

#: The run lock's file name in the repository's common git directory.
RUN_LOCK_TEMPLATE = "l5-run-{story_id}.lock"


def take_run_lock(target_root: Path, story_id: str) -> exclusive_lock.ExclusiveLock:
    """Take the run lock for `story_id` without waiting for it."""
    name = f"the run lock for {story_id}"
    common, problems = worktrees.common_git_dir(target_root)
    if common is None:
        return exclusive_lock.ExclusiveLock(
            None,
            problem=f"{name} could not be located: "
            f"{'; '.join(problems) or 'git named no common directory'}",
        )
    return exclusive_lock.take(common / RUN_LOCK_TEMPLATE.format(story_id=story_id), name)


def _refuse_run_still_going(story_id: str, problem: str) -> int:
    """Refuse a run of a story another process is still running."""
    return refuse(
        f"A run of {story_id} is still going in another process:",
        [problem],
        "Let it finish, or stop it, then run the story again.",
    )


def _one_run_of_a_story_at_a_time(run):
    """Hold the story's run lock for as long as `run` runs, and refuse if held.

    Taken first thing, before any decision about a recorded state, and
    released when the run returns however it returns. A lock that cannot be
    taken for any reason other than another holder is said once on stderr and
    the run proceeds, which is the pre-flight's existing bias of refusing only
    for what it can establish. Why it could not be taken is kept for the length
    of the run in `_run_lock_untaken`, so the pre-flight does not call a run
    recorded as running dead on the strength of a lock it never held.
    """

    @functools.wraps(run)
    def run_holding_the_lock(story_id, harness_root, target_root, *args, **kwargs):
        lock = take_run_lock(Path(target_root), story_id)
        if lock.held_elsewhere:
            return _refuse_run_still_going(story_id, lock.problem)
        if lock.problem:
            print(
                f"l5-run: {lock.problem}; the run proceeds without it, so "
                f"nothing here refuses a second run of {story_id} beside it.",
                file=sys.stderr,
            )
        _run_lock_untaken["problem"] = lock.problem
        try:
            return run(story_id, harness_root, target_root, *args, **kwargs)
        finally:
            _run_lock_untaken.clear()
            lock.release()

    return run_holding_the_lock


#: Why the run lock could not be taken, for the run now going, where it could
#: not for a reason other than another holder; empty where it was taken. The
#: pre-flight reads it so a run recorded as running is called dead only where
#: the lock showed no process holds it. Set by the wrapper above for the
#: length of the run and dropped however it ends.
_run_lock_untaken: dict = {}


# --------------------------------------------------------------------------
# A run that cannot write stops the way every other stop does
#
# From the run's first write onward an OSError ends the run through the
# escalation path rather than as a traceback: the reason names what the error
# carries — for a write the run made, the operation, the path and the
# operating system's words — and the stop is recorded on the state so a resume
# once the disk is freed is not refused for nothing having changed. A reason
# says the run could not write only where a write failed; any other OSError
# is named in words that claim no write. Where the run has no state yet to
# record, the terminal is told and the process exits with the escalation's
# status. Any other error raised out of the run still raises with its
# traceback, which is the account a defect in the harness needs. One raised
# while a stop is being recorded is not allowed to raise — the stop's other
# parts are still attempted — but its traceback is printed on stderr, and a
# completion it ends escalated is not recorded as a stop on a failed write.
# --------------------------------------------------------------------------

#: The run registered with the boundary once its first write is made: its
#: directory, its state once there is one, the tree it commits and the harness
#: root. Set by run_story and dropped however run_story ends.
_live_run: dict = {}

#: What the stop's reason opens with, ahead of what the error carries, where
#: the error names a write the run could not make.
WRITE_FAILURE_REASON = "the run could not write, so it stopped"

#: What the stop's reason opens with for any other operating-system error —
#: an agent executable that could not be started, a file that could not be
#: read — which says nothing about a write.
OPERATION_FAILURE_REASON = (
    "the operating system refused an operation the run needed, so it stopped"
)


def _register_live_run(**facts) -> None:
    """Record what the boundary needs to stop this run, as it becomes known."""
    _live_run.update(facts)


@dataclass
class StopRecording:
    """Each part of recording a stop that could not be made, with its cause.

    The escalation, the pause and the completion each attempt every part of
    their recording through `attempt`, which never raises: a part that fails
    is named here and the next part is attempted, so a full disk costs the
    parts it touches and nothing else, and every failure is reported.

    A part that fails with neither an OSError nor a refused commit has met a
    defect in the harness's own code rather than a disk or git, and its
    traceback is printed on stderr as it is met, because that is the account
    needed to fix it; `defect` then says so, which is what keeps a completion
    ended by it from being recorded as a stop on a failed write.
    """

    stop: str
    failures: list[str] = field(default_factory=list)
    defect: bool = False

    def attempt(self, part: str, action, default=None):
        try:
            return action()
        except RefusedCommit as refused:
            self.failures.append(f"{part}: git refused the commit: {refused}")
        except OSError as error:
            self.failures.append(f"{part} could not be recorded: {error}")
        except Exception as error:  # noqa: BLE001 - reported, never raised
            self.defect = True
            self.failures.append(f"{part} could not be recorded: {error}")
            print(
                f"l5: recording the {self.stop} met a defect in the harness at "
                f"{part}; its traceback follows:",
                file=sys.stderr,
            )
            traceback.print_exception(
                type(error), error, error.__traceback__, file=sys.stderr
            )
        return default

    def report(self, run_dir: Path) -> None:
        """Say each failure on stderr, and in events.log where that is writable."""
        if not self.failures:
            return
        for failure in self.failures:
            print(f"l5: {self.stop} not fully recorded: {failure}", file=sys.stderr)
        try:
            append_event(
                run_dir,
                f"{self.stop} not fully recorded: " + "; ".join(self.failures),
            )
        except Exception as error:  # noqa: BLE001 - the terminal is the last place left
            print(
                f"l5: and events.log could not be written either: {error}",
                file=sys.stderr,
            )


class RefusedCommit(Exception):
    """A commit git refused, carrying git's own words."""

    def __init__(self, words: str):
        super().__init__(words)
        #: What git said, as the refusal is reported.
        self.words = words


def _git_words(result: subprocess.CompletedProcess) -> str:
    """What git said about a command that did not succeed."""
    said = " ".join(
        part.strip() for part in (result.stderr or "", result.stdout or "") if part.strip()
    )
    return said or f"git exited {result.returncode}"


def _what_the_state_file_records(run_dir: Path) -> str:
    """A sentence naming what state.json now says, read rather than assumed."""
    try:
        recorded = load_state(run_dir)
    except Exception as error:  # noqa: BLE001 - said, not raised
        return f"{_state_path(run_dir)} could not be read: {error}"
    if recorded is None:
        return f"there is no state file at {_state_path(run_dir)}"
    stage = f" at stage {recorded.current_stage}" if recorded.current_stage else ""
    return f"{_state_path(run_dir)} records the run as {recorded.status}{stage}"


def stop_reason(error: OSError) -> str:
    """The reason a stop on `error` records, opened by what kind of error it was.

    A write the run could not make — one `failed_write` composed, or a write
    to the run log the agent runner names — opens with
    `WRITE_FAILURE_REASON`; any other OSError opens with
    `OPERATION_FAILURE_REASON`, which claims no write. Decided from the mark
    the error carries and never from its words.
    """
    opening = (
        WRITE_FAILURE_REASON if getattr(error, _NAMED_FAILURE, False)
        else OPERATION_FAILURE_REASON
    )
    return f"{opening}: {error}"


def _stop_on_failed_write(error: OSError) -> int:
    """End the run that met `error`, recording the stop where it can be."""
    reason = stop_reason(error)
    run_dir = _live_run.get("run_dir")
    state = _live_run.get("state")
    target_root = _live_run.get("target_root")
    harness_root = _live_run.get("harness_root")
    print(f"l5-run: {reason}", file=sys.stderr)
    if state is None or run_dir is None:
        print(
            "l5-run: the run had no state to record the stop on, so nothing "
            "but this terminal records it; "
            + (_what_the_state_file_records(run_dir) if run_dir else "no run directory exists")
            + ".",
            file=sys.stderr,
        )
        return 2
    state.stopped_on_failed_write = True
    code = _escalate(
        run_dir, state, reason, target_root=target_root, harness_root=harness_root
    )
    recorded = _what_the_state_file_records(run_dir)
    print(f"l5-run: {recorded}.", file=sys.stderr)
    return code


def _stops_when_it_cannot_write(run):
    """End the run through the escalation path on an OSError, from its first write.

    Below run_story's pre-flight: an OSError raised before the run's first
    write is the pre-flight's to report, and propagates as it always did.
    """

    @functools.wraps(run)
    def run_and_stop(*args, **kwargs):
        _live_run.clear()
        try:
            return run(*args, **kwargs)
        except OSError as error:
            if not _live_run.get("writing"):
                raise
            return _stop_on_failed_write(error)
        finally:
            _live_run.clear()

    return run_and_stop


@held_answers.for_the_run
@_one_run_of_a_story_at_a_time
@_stops_when_it_cannot_write
def run_story(
    story_id: str,
    harness_root: Path,
    target_root: Path,
    runner=agent_runner.run_agent,
    start_stage: str | None = None,
    *,
    base: str | None = None,
    sleep=time.sleep,
    clock=time.time,
    question=None,
) -> int:
    """Execute one story, from a fresh run or from where a run left off.

    `start_stage` overrides where execution enters. Without it a fresh run
    enters at the workflow's first stage, and a resume enters at the stage a
    verdict judging the work unfinishable named as where it picks up, where
    one is recorded, and otherwise at the stage the run stopped at; that one
    answer is `resume_entry_stage`'s, and a stage the loaded workflow does not
    define is refused before anything is touched. It is named
    `start_stage` rather than `stage` because `stage` is the loop's name for
    the stage being executed, and one name for two things is how this
    repository has repeatedly confused itself.

    `base` declares what a *new* story branch is cut from. None is the normal
    case and means the repository's own default branch; see `resolve_base`.

    `sleep` is how the run waits in place for capacity to come back, injected
    for the reason the agent runner is: a test observes the decision to wait
    without taking it. What it is handed is a piece of a wait, at most
    `PAUSE_POLL_SECONDS` long; the wait it is a piece of is bounded by the
    configured `max_pause_wait_seconds`, or runs to `RESTART_MARGIN_SECONDS`
    after a reset the developer chose to wait for, and never sleeps longer in
    total than it was set for.

    `clock` is the wall clock the wait reads the current time from — the
    moment a capacity reset time is compared against, and the clock each piece
    of the wait is checked against, so time the machine spent asleep counts
    toward it — and is injected beside `sleep` for the same reason. In a real
    run it is the wall clock; in a test a fixed clock lets a reset be set
    exactly so many seconds from the moment the decision reads, and a clock
    that jumps forward ends the wait as the wall clock would after a sleep.

    `question` is what asks the developer, at a terminal, what a run refused
    for capacity should do: wait for the reset, stop now, or restart now. It
    is handed in as the runner, the sleep and the clock are, and only
    `scripts/l5-run` hands one, so a run handed none asks nothing and behaves
    as a run with no terminal does: it restarts at a reset within the bound
    and otherwise stops. See `capacity_wait`.

    A run holds the git answers nothing it does can change, from git's first
    answer until it ends: `held_answers.for_the_run`, above, opens the holding
    as the run starts and drops it however the run ends — completed, refused,
    escalated, paused or raising. A resume is a new run and asks again.

    A run holds its story's run lock for as long as it runs, taken by the
    wrapper above before anything about the recorded state is read, so a second
    run of a story still going is refused; a run recorded as running that finds
    the lock free is one whose process died, and it is resumed only over a tree
    holding nothing uncommitted outside the harness's record directories. Where
    the lock could not be taken for a reason other than another holder, the run
    proceeds without it, and the same tree is refused in words saying whether a
    run of the story is still going cannot be told, rather than calling it dead.

    From the run's first write onward an OSError ends the run through the
    escalation path rather than as a traceback, through the wrapper that
    `_register_live_run` tells what to record the stop on: the reason names
    what the error carries — for a write the run could not make, the
    operation, the path and the operating system's error, opened by words
    saying the run could not write, and for any other OSError words that claim
    no write — the stop is recorded on the state so the resume is not refused
    for nothing having changed, and where the run has no state yet the terminal
    is told and the escalation's status returned. Any other error raised out of
    the run still raises with its traceback. One met while a stop or a
    completion is being recorded does not raise — every other part of the
    record is still attempted — but its traceback is printed on stderr, and a
    completion it ends escalated is not recorded as a stop on a failed write.
    """
    config = harness_config.load_config(target_root)

    # Pre-flight: a key the schema does not declare is refused rather than
    # ignored. Ignoring one lets the run fall back to a default and quietly
    # exercise something other than what the config asked for — a retired name
    # left after a rename, or a mistyping of a declared key. Above every other
    # pre-flight, because it is decidable the moment the config loads: a
    # refusal here leaves no run directory, no state.json, no log, no new
    # branch, and invokes no agent.
    undeclared = harness_config.undeclared_config_problems(config, harness_root)
    if undeclared:
        return _refuse_undeclared_config_keys(target_root, undeclared)

    # And the same pre-flight for the one configured value the harness has to
    # compare a duration against. A pause wait that is not a non-negative
    # number cannot bound anything, and every run under that configuration
    # carries the defect, so it is refused here rather than at the first
    # capacity failure — above the run directory, so a refusal leaves nothing
    # behind and invokes no agent.
    wait_problems = pause_wait_problems(config)
    if wait_problems:
        return _refuse_bad_pause_wait(target_root, wait_problems)

    # The story artifact and any existing run state are read before the
    # workflow, because both can name the workflow this run loads. Reading
    # them here creates nothing — the run directory is derived from
    # configuration alone, and load_state reads a file rather than requiring a
    # directory — so every refusal below still leaves no run directory, no
    # state.json, no log, no branch and no agent invoked.
    stories_dir = config.get("stories_dir", ".harness/stories")
    relative_story = f"{stories_dir}/{story_id}.yaml"
    story_path = target_root / relative_story
    invoked_branch = story_branch(config, story_id)
    if story_path.is_file():
        story_text = story_path.read_text(encoding="utf-8")
    else:
        # The artifact is not in the invoked tree, which is the ordinary state
        # of a clone that did not plan the story: planning happens in a worktree
        # of its own, pushes the artifact on the story branch, and removes that
        # worktree when the developer chooses approve and exit. So a story id whose artifact
        # is not here is resolved through its branch — fetched from the remote
        # when this clone has never seen it — rather than refused, and the run
        # root below is cut from that branch.
        fetched = fetch_story_branch(target_root, config, invoked_branch)
        from_branch = (
            story_on_branch(target_root, invoked_branch, relative_story)
            if fetched.resolved
            else None
        )
        if from_branch is None:
            # Two refusals, one status, and which one is printed turns on
            # whether the fetch established anything. With nothing to report the
            # remote answered and did not have the branch, so the sentence this
            # has always printed is true. With a reason, nobody reached the
            # remote: saying the branch is absent from it would be a statement
            # the fetch did not establish, and telling the developer to plan a
            # story that may already be planned is how that statement misleads.
            if fetched.problem:
                print(
                    f"No story artifact at {story_path}, and this clone could "
                    f"not reach the remote to find out whether branch "
                    f"{invoked_branch} carries one: {fetched.problem}.",
                    file=sys.stderr,
                )
            else:
                print(
                    f"No story artifact at {story_path}, and none on branch "
                    f"{invoked_branch} here or on the remote. Run l5-plan first.",
                    file=sys.stderr,
                )
            return 1
        story_text = from_branch

    # Pre-flight: refuse a bad story before any run state exists, so a
    # rejection leaves no run directory, no state.json, and no new branch.
    # The schema ships with the harness code, so it is resolved by
    # schema_validator relative to its own module, not from harness_root.
    reading = read_story(story_text)
    if reading.problems:
        return refuse_bad_story(story_path, reading.problems)

    # Pre-flight: what conferred the right to run this work has to resolve to
    # a human before anything is spent on it. Directly below the reading that
    # produced the block, because the walk needs a parse and has nothing to say
    # about an artifact that has none, and above everything a run creates: a
    # refusal here leaves no run directory, no state.json, no log, no new
    # branch, and invokes no agent.
    #
    # It is re-run on every entry, against the artifact as it is now, so a
    # resume is judged by the artifact it is resuming under rather than by what
    # the first entry read. The lookup this deployment passes answers for
    # nothing, which is a fact about the deployment and not about the walk.
    resolution = resolve_mandate(
        (reading.parsed or {}).get("mandate"),
        resolves_nothing,
        mandate_max_depth(config),
    )
    if not resolution.resolved:
        return _refuse_unresolved_mandate(resolution.problems)

    # Where this run works, decided before anything reads or writes a tree.
    # Resolving it is a decision and creating a worktree is an act, so the
    # decision is made here — above the run directory, the state read and the
    # dirty-tree check, every one of which has to be about the tree the run
    # will actually work in — and the act waits until the point the branch
    # checkout used to sit at, with every refusal still above it.
    #
    # `invoked_root` is the developer's own checkout and stays the repository
    # every git question about branches and bases is asked of. `target_root`
    # becomes the run root below the creation, so the rest of this function —
    # the run directory, the history, the stage baselines, the checks and both
    # terminal commits — is against the tree the run works in.
    invoked_root = target_root
    run_root = resolve_run_root(invoked_root, config, invoked_branch)

    # Pre-flight: a list of brief kinds the configuration names has to load
    # before any agent is told the kinds or held to them, and nothing falls
    # back to the harness's list in its place. Read from the tree the run will
    # work in where that tree already exists — a resume's worktree, or the
    # invoked tree standing on the story branch — and otherwise from the
    # invoked tree the configuration was read from. Below the decision of
    # where the run works and above every act: a refusal here leaves no run
    # directory, no state.json, no log, no branch and no worktree, and invokes
    # no agent.
    kinds_problems = harness_config.brief_categories_problems(
        invoked_root if run_root.create else run_root.path, config, harness_root
    )
    if kinds_problems:
        return refuse_unloadable_brief_categories(invoked_root, kinds_problems)

    run_dir = run_root.path / config.get("runs_dir", ".harness/runs") / story_id
    set_recorded_brief(run_dir, reading.parsed)
    story_shown = brief_key.story_name_of(story_id, reading.parsed)
    state = load_state(run_dir)
    # Whether this entry is a fresh run rather than a resume, read off the same
    # loaded state the resume decision below is made from — captured here
    # because that state is replaced by the fresh run's own RunState further
    # down, and one reading of it is what keeps the two decisions agreeing.
    fresh_run = state is None

    # Which workflow this run executes, in this order: what a resumed run
    # recorded loading, then what the story artifact names, then what the
    # target configuration names. The recorded run comes first because a
    # resume must load the definition it was executing — amending the artifact
    # between two entries of one run must not change what the second entry
    # runs under. The artifact comes next because the choice belongs to the
    # work item. The configured default is last, and is read through the one
    # derivation that spells it — so an artifact naming no workflow runs
    # precisely what it ran before this field existed, and a second reader of
    # the same fact cannot come to name a different workflow than a run does.
    declared = (reading.parsed or {}).get("story", {}).get("workflow")
    workflow_name = (
        (state.workflow if state else "")
        or declared
        or harness_config.configured_workflow(config)
    )

    # The definition may reference the target's configuration, so it is loaded
    # against the config that has just been read. A reference the config
    # cannot answer, and a name no definition answers, are both defects every
    # run under that choice carries, so both are refused here, beside the
    # other pre-flight refusals and above everything a run creates: no run
    # directory, no state.json, no log, no branch, and no agent invoked.
    try:
        workflow = harness_config.load_workflow(harness_root, workflow_name, config)
    except harness_config.UnknownWorkflow as unknown:
        return refuse_unknown_workflow(unknown)
    except harness_config.UnresolvedWorkflowToken as unresolved_token:
        return _refuse_unresolved_workflow_token(unresolved_token)
    rules = harness_config.load_rules(harness_root)
    stages = workflow["stages"]
    stage_names = [s["name"] for s in stages]

    # Where a resume enters is one decision, the first of the resume decisions
    # and above every act: a stage the developer named, then the stage a
    # verdict judging the work unfinishable recorded as where it picks up,
    # then the stage the run stopped at. A stage the developer named is what
    # makes a resume useful — an escalation caused by an amended story is
    # re-entered at the implementer rather than at the verifier that recorded
    # it. Whichever stage that is, one the loaded workflow does not define is
    # refused above everything else, in the shape the other pre-flight
    # refusals take — exit 1, one message naming the stage and where it came
    # from, nothing created, nothing archived, moved or reset, and no agent
    # run. Every later reading of where the resume enters reads this answer.
    entry = resume_entry_stage(state, start_stage, stage_names)
    # A completed run enters nowhere — it is refused below with the message it
    # always had — so only a run that would execute is held to the entry.
    if (state is None or state.status != "completed") and entry.stage not in stage_names:
        print(entry_stage_refusal(entry, workflow["name"], stage_names),
              file=sys.stderr)
        return 1

    # Pre-flight: the routing table is checked when the workflow loads, not
    # when a retry happens. A route that cannot be followed is a defect in the
    # definition, and every run under that definition has it; discovering it at
    # the first retry spends three stages first. Above the run-directory
    # creation and the branch checkout with the other refusals, so a rejection
    # leaves no run directory, no state.json, no log, no new branch, and
    # invokes no agent.
    routing_problems = retry_routing_problems(stages)
    if routing_problems:
        return _refuse_bad_routing(workflow, routing_problems)

    # The same pre-flight for the other budget the definition declares. A
    # max_self_routes that is not a count cannot be spent, and every run under
    # that definition carries the defect.
    budget_problems = self_route_problems(stages)
    if budget_problems:
        return _refuse_bad_self_routes(workflow, budget_problems)

    # And the same pre-flight for where a correction pass enters. The entry
    # stage is a declared property of the workflow rather than something a
    # finding's category selects, so it is a declaration the definition can be
    # wrong about, and a run that discovers it only when a passing verdict
    # carries a correctable finding has already spent the whole workflow.
    entry_problems = correction_pass_problems(stages)
    if entry_problems:
        return _refuse_bad_correction_pass(workflow, entry_problems)

    # And the same pre-flight for the repair pass. Its budget has to be a
    # count that can be spent, and the stage declaring it has to declare the
    # retry_routing table a repairable finding's category is resolved through,
    # or a passing verdict carrying one would have nowhere to send it.
    repair_problems = repair_pass_problems(stages)
    if repair_problems:
        return _refuse_bad_repair_pass(workflow, repair_problems)

    # And the same pre-flight for the two cost ceilings. A ceiling that is not
    # a number can be neither compared against a spend nor handed to an
    # invocation, so a definition that cannot work is refused before a stage is
    # spent on it. A definition declaring no ceiling anywhere is not checked and
    # runs exactly as it did before ceilings existed.
    ceiling_problems = cost_ceiling_problems(workflow)
    if ceiling_problems:
        return _refuse_bad_cost_ceilings(workflow, ceiling_problems)

    # And the same pre-flight for every declared effort. A level the CLI does
    # not accept cannot be handed to an invocation, so a typo refuses the run
    # here rather than failing every invocation in it. A definition declaring no
    # effort anywhere is not checked and runs exactly as it did before the key
    # existed.
    bad_effort = effort_problems(workflow)
    if bad_effort:
        return _refuse_bad_effort(workflow, bad_effort)

    # And where the definition declares its inspection. A declaration on a
    # stage other than the one that judges the work, on more than one stage,
    # or naming no findings artifact is one the run cannot honour — its
    # findings would be shown to nothing, or the readers that take the first
    # declaring stage would miss the second, or the inspection before the
    # stage would have no file to write, which for a non-empty block whose
    # name is missing or empty also switches both inspections off — so it is
    # refused here, beside the other declaration checks and above everything
    # the run would create, a resume included.
    bad_inspection = inspection_declaration_problems(workflow)
    if bad_inspection:
        return _refuse_bad_inspection_declaration(workflow, bad_inspection)

    # And the same pre-flight for what the definition says it is for. A
    # definition that cannot say when it applies cannot be chosen between at
    # planning time, and discovering that at the first stage has already spent
    # one.
    purpose_problems = applies_when_problems(workflow)
    if purpose_problems:
        return _refuse_bad_applies_when(workflow, purpose_problems)

    # Conformance is one question, agreement with this workflow another. A
    # stage exception is checked against the workflow that was selected, so it
    # sits below the load rather than beside read_story; both refusals stay
    # above run-directory creation.
    exception_problems = stage_exception_problems(reading.parsed, stages)
    if exception_problems:
        return refuse_bad_story(story_path, exception_problems)

    # Pre-flight: refuse a run of a story whose work is already finished, asked
    # of the story branch here and of the base further down. This one reads the
    # story branch: `resolve_run_root` returns to an existing worktree for the
    # branch, and `worktrees.add` cuts a new one onto the existing branch rather
    # than resetting it, so deleting only the run directory puts the implementer
    # in a repository where the story is already done, the tester finds the
    # tests written and passing, the verifier verifies a tree that genuinely
    # satisfies the story, and the run reports success having changed nothing.
    # The branch alone is not enough, because the branch of a merged story is
    # deleted at cleanup and a branch that does not resolve carries nothing, so
    # the second check, below the base's resolution and refresh, asks the same
    # question of the base: a story the base has finished is refused whether or
    # not its branch still exists.
    #
    # The evidence for both is deliberately a *finished run* — `_complete`'s own
    # commit, recognized by its subject and marker — and not the existence of
    # commits. Those are different statements, and only the first is what makes
    # a re-run pointless: an escalation already leaves two commits, so an
    # ahead-of-base test would refuse every escalated resume, and a later design
    # that commits partial progress would have to unpick a check written that
    # way. The branch check is base-free for the same reason, so it still holds
    # when the developer is standing on the branch a completed run left them on.
    # Both refuse only on that positive evidence: a ref that cannot be read
    # refuses nothing.
    #
    # A loaded state recording `completed` keeps its own refusal below: that one
    # has the run directory to point at and says more.
    if not (state and state.status == "completed"):
        branch = state.branch if state else story_branch(config, story_id)
        finished = completion_commits(target_root, branch, story_id)
        if finished:
            # Beneath the refusal, whether the remote holds what the branch
            # finished: read, never pushed, and said only where a remote
            # resolves. A `finally` so it follows the refusal's own lines while
            # the refusal keeps its exit status.
            try:
                return _refuse_finished_branch(branch, run_dir, finished)
            finally:
                _report_branch_on_remote(target_root, branch)

    # Pre-flight: a story branch is cut from something, and until this check
    # that something was whatever happened to be checked out. The base is
    # resolved once here and read again below for the stale-base note.
    #
    # The check is creation-time. It answers "what will this branch be cut
    # from", which is a question only a branch that does not exist yet has, so
    # an existing story branch is never refused for its base however far the
    # base has moved — resume must keep working, and a resume that met this
    # would be refused for a decision a previous run already made. It sits
    # above the clean-tree check and above the run-directory creation, so a
    # refusal leaves no run directory, no state.json, no log, no new branch,
    # and invokes no agent.
    story_branch_name = state.branch if state else story_branch(config, story_id)
    branch_existed = (
        _git(target_root, "rev-parse", "--verify", story_branch_name).returncode == 0
    )
    resolved_base = resolve_base(target_root, config, base)
    # Why a refresh could not be made, held for the note below once there is a
    # run directory to record it in. Empty is the ordinary case: the ref was
    # refreshed, or there was nothing to refresh, and neither says anything.
    refresh_reason = ""
    if not branch_existed:
        # The base's remote-tracking ref is brought up to date immediately above
        # the check that reads it, inside this guard so a resume — and a story
        # branch that already exists — does no network work. A refresh that
        # could not be made is printed and carried, never refused: the check
        # then reaches exactly the decision it would have reached before.
        refresh_reason = refresh_base(target_root, resolved_base)
        if refresh_reason:
            print(refresh_reason)
        # Asked without its HEAD-standing-on-the-base leg: since story-117 a run
        # cuts its branch in a worktree, from the base *by name*, so where the
        # developer happens to be standing decides nothing about what the branch
        # is cut from and refusing them for it would refuse a run over a tree it
        # never touches. The ref-resolves question and the base-agrees-with-its-
        # remote leg are asked here exactly as they were.
        problems = base_problems(
            target_root, resolved_base, base is not None, from_head=False
        )
        if problems:
            return _refuse_base(resolved_base, problems)

    # Pre-flight: the base half of the finished-story check described above the
    # branch half. Asked of the base and of its remote-tracking counterpart,
    # after the refresh above where one is made, through the same recognition
    # the branch half uses. A base that cannot be read and a base carrying only
    # this story's escalation commit refuse nothing; a `completed` state keeps
    # its own refusal below.
    if not (state and state.status == "completed"):
        finished_on_base: list[str] = []
        for ref in (resolved_base, _base_tracking_ref(target_root, resolved_base)):
            if ref:
                finished_on_base += [
                    line for line in completion_commits(target_root, ref, story_id)
                    if line not in finished_on_base
                ]
        if finished_on_base:
            return _refuse_finished_on_base(resolved_base, finished_on_base)

    # Pre-flight: a run commits the tree it ends on, so it has to start from a
    # tree it can account for. Which runs this applies to is decided by the
    # state the run is *starting from*, which is already loaded above for the
    # resume decision. No state is a fresh run; an escalated state is a resume
    # of a run whose stop committed what it left or, where git refused that
    # commit, reported the refusal and left the work uncommitted. So anything
    # uncommitted now is the developer's own fix, the work a refused stop
    # commit left, or both, and having it committed deliberately before the
    # run goes on is what this check is for. A `running` state is asked too: the run lock
    # taken before anything was read says no process is running it, so its
    # process died, and nothing commits when a process dies — the tree holds
    # its unfinished work and anything changed since, which the developer
    # commits or discards before the resume, as every other entry requires.
    # Only the harness's record directories are left out of that question.
    #
    # It sits above the run-directory creation and the branch checkout, so a
    # refusal leaves no run directory, no state.json, no log, no new branch,
    # and invokes no agent. There is deliberately no flag, environment variable
    # or configuration key that skips it: a bypass on a correctness guard
    # becomes the default invocation.
    # A `paused` state joins `escalated` here on the same reasoning: a pause
    # commits what the run left or, where git refuses that commit, reports the
    # refusal and leaves the work uncommitted, so anything uncommitted now is
    # the developer's own, the work a refused pause commit left, or both.
    # Leaving it out would have the
    # clean-tree check refuse the very resume the pause exists to allow.
    #
    # Read against the run root rather than against the invoked tree, because
    # the run root is the tree the run commits. A fresh run cutting a worktree
    # of its own is therefore not refused for a developer's uncommitted work —
    # that work is in a tree the run never touches and no file of it appears in
    # any commit the run makes — while a resume, whose run root is the worktree
    # its earlier entry left, is still refused for a dirty one.
    if state is None or state.status in CONTINUED_RUN_STATUSES:
        dirty = dirty_paths(run_root.path)
        if dirty:
            return _refuse_dirty_tree(run_root.path, dirty)
    elif state.status != "completed":
        # A run recorded as running whose process is gone — the run lock taken
        # above says no process holds it — left whatever its stages had
        # written uncommitted, because nothing commits when a process dies. A
        # resume over that tree would carry on over work the harness cannot
        # account for, so it is asked the same question every other entry is,
        # leaving out only the harness's own record directories: no stage may
        # write the history, and the run and log directories are the run's own
        # record of itself.
        #
        # Where the lock could not be taken for a reason other than another
        # holder, nothing establishes that no process holds the run, so the
        # same tree is refused in words that say so rather than calling the
        # run dead: its process may still be going in another terminal.
        records = suite_pass.record_directories(run_root.path, config)
        dirty = [
            path for path in dirty_paths(run_root.path)
            if not any(_inside(f"{record}/", path) for record in records)
        ]
        if dirty:
            untaken = _run_lock_untaken.get("problem", "")
            if untaken:
                return _refuse_unknown_run_tree(run_root.path, dirty, untaken)
            return _refuse_dead_run_tree(run_root.path, dirty)

    if state and state.status == "completed":
        # Name the branch as well as the run directory. resolve_run_root and
        # worktrees.add reuse an existing branch rather than resetting it — the
        # run returns to the worktree already standing on it, or cuts a new one
        # onto it — so deleting only the run directory re-runs the story on top
        # of the finished work: the
        # implementer opens a repository where the story is already done, and
        # the run reports success having changed nothing. This guard is about
        # finished work; an escalated run resumes below, because its work is
        # not finished and its evidence is what the resume exists to keep.
        print(
            f"{story_shown} already ended with status '{state.status}'. "
            f"Inspect {run_dir} to review it.\n"
            f"To run the story again, delete {run_dir} *and* reset branch "
            f"{state.branch}, which still holds the finished work. Archive both "
            f"first if the run is worth keeping — {run_dir} is gitignored.",
            file=sys.stderr,
        )
        # And whether the remote holds the branch tip, read and never pushed,
        # as the finished-branch refusal above says it: a run that completed
        # and whose push did not land is told so on every re-run.
        _report_branch_on_remote(target_root, state.branch)
        return 1
    # A resume is handled in two passes, and the checkout goes between them.
    # This is the first: the decisions, every one of which is a refusal, made
    # here so that the ordering the harness already keeps — every refusal above
    # every act — survives the checkout becoming the run's first act. It reads
    # `attempt_dir` and `entry_dir` for existence only, which needs no run
    # directory, and mutates nothing. The second pass, below the checkout,
    # performs what these decisions permitted.
    #
    # A paused run takes no decision here because it takes none of those acts:
    # it is continued rather than re-entered, so there is nothing for a
    # collision to collide with and no escalation for the guard to establish
    # sameness against.
    #
    # Nor does a run that stopped because a check after a stage could not run,
    # where the record of that stop is honoured: the decision below re-runs
    # that check, and the ones after it, on the stage's work as it stands,
    # without the stage's turn. Such a re-run continues the run in place, as a
    # paused one does — it archives no attempt and opens no entry, so neither
    # collision refusal protects anything it writes — and it is never refused
    # for nothing having changed. It is taken only where no --stage was given,
    # the story artifact is the one the run read, the branch is exactly as the
    # stop left it and the workflow still declares the recorded check on that
    # stage; otherwise the run is re-entered as any resume is, and the note the
    # resumed line carries says why.
    resume_attempt: int | None = None
    resume_entry: int | None = None
    unrun_resume = decide_unrun_check_resume(
        state, story_text, run_root.path, stages, start_stage, config,
        entry=entry,
    )
    rerunning_checks = unrun_resume.rerun
    if state and state.status != "paused" and not rerunning_checks:
        # A re-entry decides, for the latest pass record of each kind, whether
        # it carries into the entry about to open or ends there. Decided here
        # with the other resume decisions, above every act, so a record the
        # state names and that cannot be read refuses the resume before
        # anything is archived, moved, reset or invoked.
        carry = decide_pass_carry(run_dir, state, stages, entry)
        if carry.problem:
            print(
                f"resuming {story_shown} needs a pass record that cannot be "
                f"read, so nothing was archived, moved, reset or invoked: "
                f"{carry.problem}",
                file=sys.stderr,
            )
            return 1
        unrun_resume = replace(unrun_resume, carry=carry)
        if (
            state.status == "escalated"
            and not state.stopped_on_cost
            and not state.stopped_on_failed_write
            and state.retry_count < rules["max_retries"]
            and not state.unrun_check
        ):
            # Resuming is inferred from the recorded status and from nothing
            # else. What the guard adds is a refusal in the one case where a
            # resume is knowably pointless: the story, the tree and the harness
            # are all establishably what they were when the run escalated.
            #
            # A run stopped on a cost ceiling is exempted here, at the call
            # site, rather than inside the guard: the guard keeps saying only
            # what it establishes, and what it establishes is true of a budget
            # stop — nothing has changed, and nothing needs to have. Resuming
            # such a run is the decision to fund another allowance, which is
            # precisely the resume this ceiling exists to allow, so refusing it
            # on the guard's evidence would refuse the only useful response to
            # the stop.
            #
            # A run stopped at the retry ceiling is exempted here on the same
            # terms, and for the reason the self-route exemption inside
            # `unchanged_since_escalation` gives for its own budget: the resume
            # zeroes `retry_count`, so it restores the very resource whose
            # exhaustion stopped the run, and the run will take the retry it
            # could not take before rather than reach the same point the same
            # way. Refusing would tell the developer nothing has changed while
            # the harness is about to change it. The condition reads the
            # recorded counter against the ceiling the rules declare — the same
            # comparison the escalation sites make — and never the escalation's
            # reason text. Because only the counter is read, a run that spent
            # its retries and then stopped on the final attempt for any other
            # reason is exempted too; that is the imprecision the self-route
            # exemption accepts, in the guard's permit-over-refuse direction.
            # It is read as "at or past" rather than "equal to"
            # because a resume zeroes the counter and a state file written by an
            # older coordinator may hold a count the current ceiling no longer
            # admits; either way the allowance it stopped on is spent.
            #
            # A run carrying the record of a check that could not run is
            # exempted here too, read off that record and never off the
            # escalation's reason text: nothing about the stage's work was
            # judged, and the cause is usually the machine, so a fix to the
            # environment alone is what its resume needs and the guard cannot
            # see one. A re-run never reaches here; a re-entry of such a run —
            # one naming --stage, say — is exempted on the same terms.
            #
            # A run that stopped because something it had to write could not be
            # written is exempted on those terms as well, read off the record
            # the stop wrote on the state: freeing the disk changes nothing the
            # guard compares, and the resume is what the stop exists to allow.
            evidence = unchanged_since_escalation(
                state, story_text, run_root.path, harness_root, config
            )
            if evidence:
                print(
                    _resume_refusal(story_path, run_dir, state, evidence),
                    file=sys.stderr,
                )
                return 1
        # The interrupted attempt is archived below under the attempt number it
        # was written with, and the entry directory this re-entry opens is
        # written there too. Both are refused rather than written over — the
        # archive and the entry are the evidence a resume exists to preserve —
        # and both are decided here, above every act, so a refused resume
        # archives nothing, moves nothing and resets nothing.
        resume_attempt = state.retry_count + 1
        destination = attempt_dir(run_dir, resume_attempt)
        if destination.exists():
            print(
                f"{destination} already holds an archived attempt, and "
                f"resuming {story_shown} would write attempt {resume_attempt} over "
                f"it. Move or remove it if that attempt is not worth "
                f"keeping, then run the story again.",
                file=sys.stderr,
            )
            return 1
        resume_entry = state.resume_count + 1
        opened = entry_dir(run_dir, resume_entry)
        if opened.exists():
            print(
                f"{opened} already holds an archived entry, and resuming "
                f"{story_shown} would open entry {resume_entry} over it. Move or "
                f"remove it if that entry is not worth keeping, then run the "
                f"story again.",
                file=sys.stderr,
            )
            return 1

    # The checkout, and it is the run's first act: nothing the run writes —
    # tracked or gitignored — happens above this line. It used to sit below the
    # run directory, the history prune and every re-entry mutation a resume
    # makes, so those writes landed on whatever branch the developer typed
    # l5-run from and a tracked cross-run history that differs between branches
    # made git refuse the checkout after the run had already archived an entry,
    # zeroed its counters and appended three history records.
    #
    # Every check that can be made without standing here stays above it, so a
    # checkout git will not make refuses the way its neighbours refuse rather
    # than raising. The branch name comes from the loaded state on a resume and
    # from the configured prefix on a fresh run, which is the same expression
    # the base check above already resolved.
    #
    # A branch that already exists is checked out in the worktree as it stands;
    # one that does not is cut from the resolved base, which the pre-flight
    # above has already checked. The developer's own checkout is not moved
    # either way: nothing here checks a branch out in the invoked tree unless
    # that tree was already standing on the story branch, in which case there is
    # nothing to create.
    #
    # From here on the run writes, so from here on an OSError ends it through
    # the escalation path rather than as a traceback: the boundary around
    # run_story is told what it needs to record the stop — the run directory,
    # the tree the run commits, and the state once there is one.
    _register_live_run(
        writing=True,
        run_dir=run_dir,
        target_root=run_root.path,
        harness_root=harness_root,
        state=state,
    )
    if run_root.create:
        # A base that does not resolve establishes nothing — the harness
        # guessed, or a target names a branch it does not have — and the branch
        # is then cut where it was cut before this story: from the invoked
        # tree's HEAD. A declared base that does not resolve was refused above.
        start_point = (
            resolved_base
            if branch_exists(invoked_root, resolved_base)
            else "HEAD"
        )
        made = worktrees.add(
            invoked_root,
            run_root.path,
            story_branch_name,
            None if branch_existed else start_point,
        )
        if made.problems:
            return _refuse_checkout(story_branch_name, made.problems)

    # The pre-flight ends here, and so does every held answer that the cut
    # above could have changed or that only the pre-flight reads. Two kinds of
    # act in a run can write a branch's tracking setting: cutting the worktree
    # — git may record one for the new branch, depending on the developer's
    # branch.autoSetupMerge — and an agent's turn, since an agent may run
    # `git branch`, which the Bash guard denies in no form and both shipped
    # configurations grant, and whose `--set-upstream-to`, `--track` and
    # `--unset-upstream` write that setting. No pre-flight reader runs after an
    # agent's turn, so which remote answers for a branch is forgotten here, at
    # the cut, and asked again by its next reader, the completion report's
    # branch section; `_complete` forgets it again after the post-story
    # inspection, the one agent turn that can come after that reader. The
    # base's remote-tracking counterpart has no reader below. Forgotten whether
    # or not a tree was cut, so what is held below this line never depends on
    # which way the run root was resolved.
    held_answers.forget(git_remote.REMOTE_FOR_A_BRANCH, BASE_TRACKING)

    # Every act below is against the tree the run works in.
    target_root = run_root.path

    if run_root.path != invoked_root:
        # The build state the configured commands name, linked from the tree the
        # harness was invoked from, for the reason the log directory below is
        # created: a fresh worktree holds tracked files alone, and an
        # interpreter the target configures inside its own tree is gitignored
        # and therefore not there. Without it the coordinator's own suite run
        # resolves a relative first word against a directory that has no such
        # file, and the clean-clone check's runner resolves to nothing.
        #
        # Guarded on the run root not being the invoked tree rather than on
        # run_root.create, so a resume into a worktree cut before story-119
        # gains the links it was missing; the linking skips a path the
        # destination already has, so a second run over the same worktree does
        # nothing. A failure to link is not a refusal — it leaves the existing
        # reports for a command that could not be run exactly as they are.
        link_configured_build_state(invoked_root, run_root.path, config)

    _make_directory(run_dir)
    _make_directory(run_dir / "verification")
    # Derived rather than spelled here, so this site and the inspection that
    # appends its detail to the same file — whichever of the two this run
    # makes — cannot disagree about which file that is.
    log_path = harness_config.run_log_path(target_root, config, story_id)
    # Created rather than assumed, for the reason the run directory above is.
    # Until story-117 the run worked in the tree it was invoked from, where the
    # log directory was whatever the developer's checkout already had; a run now
    # works in a worktree cut from the base, and a log directory that is ignored
    # rather than tracked — which is what this repository's own `.gitignore`
    # makes of `.harness/logs/` — is simply not in a fresh worktree. Without
    # this the first stage's log append raises FileNotFoundError before any
    # agent is invoked.
    _make_directory(log_path.parent)

    # The cross-run history, established once for the whole run rather than
    # handed to each append_event call: a keyword argument with a default can
    # be omitted at one call site and silently drop a record, which is the one
    # failure mode an append-only store cannot have.
    #
    # The history is read here, at run-directory creation and above this run's
    # first append, and it is read only: every file of every declared log is
    # parsed, a line that cannot be parsed refuses the run with nothing
    # discarded and nothing rewritten around, and a configured bound counts
    # what is past it. The run rewrites nothing whatever the bound says. Until
    # story-168 the whole-store rewrite itself ran at this same point,
    # and two story branches that both ran under a bound then both rewrote
    # every file holding an old record, so merging them conflicted in exactly
    # the shape per-writer segments removed for the append. Pruning is
    # store-wide maintenance and belongs on the base branch outside any run,
    # which is `l5-prune`; what a run does with the count is report it at its
    # end, on every run until the prune happens.
    #
    # Below the checkout, so the files it reads are the story branch's own
    # rather than the base's.
    history_directory = harness_config.history_dir(target_root, config)
    set_history_dir(history_directory)
    history_read = read_history(history_directory, config)
    if history_read.problems:
        return _refuse_bad_history(history_directory, history_read.problems)
    set_history_past_bound(
        history_read.past_bound, config.get(HISTORY_RETENTION_KEY))
    # The per-operation estimates every announcement in this run reads, from
    # the one startup read above and never re-read: a report to a person that
    # no timeout, bound, check or routing decision consults. Handed the loaded
    # workflow's stage names, so each stage holds one estimate over its first
    # completions in a story and one over its later ones.
    set_duration_estimates(
        duration_estimates(history_duration_records(history_read),
                           stage_names))

    # Set by the resume branches below: whether a continuation re-enters the
    # stage it stopped in, which keeps that stage's self-route counts. Which
    # stage a re-entry's resume record is due to is not held here but on the
    # state, `state.resume_record_stage`, so a paused resume and a re-run in a
    # fresh process read the same fact the in-place wait reads.
    continuing_in_place = False
    if state and state.status == "paused":
        # A resume of a run that paused — because capacity ran out, or because
        # a stage's agent could not log in — which is the third interruption
        # beside a crash and an escalation and is unlike both: nothing failed,
        # nothing was judged, and the stage did not run. So it takes none of
        # the acts below — no archive, no entry directory, no counter reset —
        # and no unchanged-since-escalation guard, which applies to an
        # escalation and has nothing to establish about a pause. It continues
        # at the recorded stage with every counter carried forward, through the
        # one function the in-process wait also calls; the one thing that
        # function may move is an interrupted inspection's records, set aside
        # where the stage the run paused at, or the stage it resumes at,
        # declares an inspection and no verdict of the attempt is on record yet,
        # so it is made again. Where the attempt's decisions record is present
        # the inspection finished before that verdict, so the records are kept
        # and the earlier decisions carry through. The stage it paused at is
        # read before `--stage` overrides it, because a pause at an inspected
        # stage may have interrupted the inspection's own call whichever stage
        # execution re-enters at.
        paused_at = state.current_stage
        if start_stage:
            state.current_stage = start_stage
        # Continued in a fresh process in the stage it paused in, the stage
        # keeps the self-route counts it had, as the in-place wait keeps them;
        # entered at another stage with --stage, it starts that stage with a
        # full budget, as advancing does.
        continuing_in_place = state.current_stage == paused_at
        resume_from_capacity(run_dir, state, stages, paused_at=paused_at)
    elif state and rerunning_checks:
        # A re-run of the check that could not run, decided in the first pass.
        # It continues the run in place: the same attempt, nothing archived, no
        # entry opened, and no retry count, verification count or allowance
        # reset, so nothing the stop's checks recorded is recorded again and a
        # failing check meets the allowance the run actually has. It does not
        # go through resume_from_capacity, whose one move — setting aside an
        # interrupted inspection's records — answers a pause and would here
        # discard an inspection that finished; it sets the status back and
        # announces itself as that function does, and says which resume it is.
        # The record stays on the state until its check answers in the loop.
        if state.status == "escalated":
            state.status = "running"
            save_state(run_dir, state)
        # The re-run's first iteration re-enters the stage it stopped in, so
        # the stage keeps its self-route counts: a self-route it takes is
        # numbered after those it took before the stop and overwrites none of
        # their evidence. It writes no resume record of its own; where an
        # earlier re-entry's record is still due to that stage, the state says
        # so and an invocation the re-run makes of it is given the record.
        continuing_in_place = True
        _resumed(run_dir, state, note=unrun_resume.note)
    elif state:
        # A resume, of a crashed run or an escalated one. Chapter 18 treats
        # the two identically and so does this: restore nothing, because the
        # artifacts and the state are already here, and continue at the
        # recorded stage.
        #
        # What the resume does reinitialize is the run's attempt allowance. A
        # counter routes and a record accounts; a counter is reset by the
        # decision to continue and a record is never reset at all. Carrying
        # retry_count forward meant a run that escalated at the ceiling resumed
        # with its attempts already spent, so the first failing verdict
        # escalated it again — a second escalation rather than a resume. So
        # retry_count and verification_iterations go to zero here, and
        # self_route_count keeps the zeroing it already had: the three counters
        # agreeing is the point rather than a coincidence.
        #
        # What must not be reset is the record, and the reset would land the
        # next attempt straight back on names the earlier attempts occupy. So
        # the run is *re-entered* rather than restarted: re-entry K opens
        # resumes/resume-K/ and every counter-keyed name at the run root moves
        # into it, keeping its position. attempt-N therefore keeps meaning the
        # Nth attempt of one entry. What stays at the root is the half that
        # accounts for the whole run — retry-history.json,
        # execution-history.json, events.log, state.json, the escalation
        # summary — together with every stage artifact the resumed stage reads
        # as input, whose names no counter keys.
        #
        # This is the second pass. Every refusal a resume makes — the unchanged
        # guard, the attempt collision and the entry collision — was made above
        # the checkout; what is left here is what those decisions permitted.
        # It is the re-entry: a run whose stop recorded a check that could not
        # run comes here only where the first pass decided against re-running
        # that check, and the resumed line says why.
        #
        # Where it enters is the one answer the first pass settled: --stage,
        # then the stage the verifier recorded, then the stage the run stopped
        # at. The recorded stage is used by this one re-entry and cleared, so a
        # later stop resumes where that stop recorded.
        stopped_at = state.current_stage
        stopped_status = state.status
        stopped_entry = state.resume_count
        state.current_stage = unrun_resume.entry.stage
        state.recorded_resume_stage = ""
        # The entry being closed may still be naming the stage its own record
        # was due to; this entry's record is not written yet, so until it is
        # the state says no record is due.
        state.resume_record_stage = ""
        # What the first pass decided for each pass record, recorded on the
        # state so the liveness of a carried record is reconstructable from
        # state.json, and said in events.log below. A pass that ends takes its
        # note of a fix to start with it; so does a note for a stage this
        # resume enters past.
        carry_decisions = list(unrun_resume.carry.decisions) if unrun_resume.carry else []
        state.pass_carry = carry_decisions
        state.fix_to_start = _fix_note_after_resume(
            state.fix_to_start, carry_decisions, stage_names, state.current_stage
        )
        # A resumed stage starts with its full self-route budget. The count is
        # the live count for one stage invocation and nothing carries it across
        # a resume: the stage is being entered afresh, not re-running itself.
        # The bookkeeping subset is zeroed with it, wherever it is zeroed, so
        # the two cannot disagree about the same stage entry.
        state.self_route_count = 0
        state.bookkeeping_self_route_count = 0
        # The interrupted attempt is archived before the resumed stage runs,
        # under the attempt number it was written with. This happens for both
        # resumed statuses: a crashed run stopped for a reason nobody recorded,
        # which is when a partial artifact is most likely to be the only
        # account of what happened, and a resume carries retry_count forward,
        # so the stage loop would re-render the prompt under the very number
        # the dead attempt used. Refuse rather than overwrite: the archive is
        # the evidence a resume exists to preserve, and story-010 recorded
        # exactly this case as open.
        #
        # Archiving makes no claim about what it copied. A stage that died
        # mid-write may leave a truncated or schema-invalid file, and
        # preserving that file exactly as it is is the point — nothing here
        # parses, validates or repairs an archived artifact.
        #
        # What does not generalize with it is the state transition below and
        # the unchanged guard above the checkout. A crashed run is already
        # running, so assigning that status would state a transition that did
        # not happen; and a crashed run has no escalation commit to compare
        # against, so unchanged_since_escalation could establish nothing and its
        # refusal would be meaningless.
        attempt = resume_attempt
        entry = resume_entry
        opened = entry_dir(run_dir, entry)
        archive_attempt(
            run_dir,
            interrupted_attempt_artifacts(stages, attempt, run_dir=run_dir),
            attempt,
        )
        # The move runs below the archive, so the attempt it archives is
        # numbered by the counters as they stood and travels into the entry
        # directory with the rest of attempts/, and above the reset, so the
        # counters still describe the entry being closed while it is closed.
        moved = move_entry_artifacts(run_dir, entry_artifacts(run_dir, stages), opened)
        state.resume_count = entry
        state.retry_count = 0
        state.verification_iterations = 0
        # The outstanding-failure record follows the move. Its retained pair is
        # among the counter-keyed names just moved, and every line composed
        # from the record afterwards — the carry-forward note, the clean-clone
        # shadowing note, the end-of-run refusal — names the paths it holds;
        # left as it was, a reader following any of them would find nothing
        # at the path named. Repointed by the moved names rather than by the
        # entry directory's spelling, above the save below and the resumed
        # event, so the state saved for the re-entry already carries the
        # current paths. A record whose pair did not move in this resume is
        # returned unchanged, so a second resume does not repoint it twice.
        # This is the one record a resume rewrites: retry-history.json and the
        # archive note below stay as written and are resolved by the log,
        # because they are evidence; this field is a live pointer the run
        # routes on, and the pair it points at is what the resume moved.
        state.unshadowed_suite_failure = repoint_outstanding_failure(
            state.unshadowed_suite_failure, moved, opened, run_dir
        )
        # The cost allowance is a live counter and resets where the other live
        # counters reset. The rule it conforms to is the one they already
        # follow: a counter is policy and is reset by the decision to continue,
        # a record accounts and is never reset at all. So the allowance goes to
        # zero and cost.json is left exactly where it is, continuing from where
        # it stood. The ceiling bounds what an *unattended* execution may spend;
        # a human typing l5-run is the authorization to spend another
        # allowance. Read before the reset, so the note below can say what the
        # entry that is ending spent.
        spent_before_resume = state.entry_cost_usd
        state.entry_cost_usd = 0.0
        stopped_on_cost = state.stopped_on_cost
        state.stopped_on_cost = False
        # A stop on a failed write is exempt from the guard only for the resume
        # it exists to allow; re-entering the recorded stage spends it.
        state.stopped_on_failed_write = False
        # Record what this entry loaded. For a run resumed from a state file
        # written before the field existed this is the first time the run says
        # so; for every other resume it is the name the resume resolved from,
        # written back unchanged.
        state.workflow = workflow_name
        # A run whose stop recorded a check that could not run, re-entered
        # rather than re-run, carries the record no further: the stage's turn
        # is taken again, so the stop it describes is over.
        if state.unrun_check:
            state.unrun_check = {}
            save_state(run_dir, state)
        if state.status == "escalated":
            state.status = "running"
            save_state(run_dir, state)
        _resumed(run_dir, state, note=unrun_resume.note)
        for decision in carry_decisions:
            append_event(run_dir, pass_carry_line(decision),
                         stage=state.current_stage)
        # The record the stage this resume entered is told why it is running:
        # composed after the move and the reset, written keyed by this entry
        # so a second resume never overwrites it, and read back off the file
        # into that stage's prompt until the run moves past it. Which stage it
        # is due to is set on the state once the record is written, and saved
        # at the stage loop's head before any stage runs, so a pause or a
        # stopped check continued by a later process reads it there.
        _write_text(
            run_dir / resume_record_file(entry),
            resume_record(
                run_dir,
                state,
                target_root,
                story_text=story_text,
                stopped_entry=stopped_entry,
                stopped_status=stopped_status,
                stopped_at=stopped_at,
                entry=unrun_resume.entry,
                opened=opened,
                decisions=carry_decisions,
                outstanding=state.unshadowed_suite_failure,
            ),
        )
        state.resume_record_stage = state.current_stage
        # What moved and where, said once. A retry record written before the
        # move names its archive as a path relative to the run directory, and
        # that path is now one directory further down; the record is evidence
        # and evidence is never rewritten, so the log is what resolves it. Both
        # halves are run-relative for exactly that reason, and the names are
        # written out rather than counted so the resolution needs nothing else.
        append_event(
            run_dir,
            f"entry {stopped_entry} archived under {opened.relative_to(run_dir)}: "
            + ", ".join(moved),
            kind="note",
            stage=state.current_stage,
        )
        # What the resume decided about money, said where a reader of the log
        # meets the resume. The accumulated total comes from the record, which
        # accounts for every entry, and the entry's own spend from the
        # allowance that has just been zeroed — reporting both is what makes
        # the reset a decision rather than an accident. A run that stopped on a
        # ceiling says outright that resuming funds another allowance, which is
        # the whole of what the developer is authorizing.
        # The entry's figure is the allowance it used, which is what its
        # stage invocations spent: an inspection's spend is in the recorded
        # total and never in the allowance, so the note says which it is.
        spend_note = (
            f"recorded spend so far: {format_usd(recorded_cost(run_dir))} "
            f"across the run, inspections included; "
            f"{format_usd(spent_before_resume)} of allowance used by the "
            f"entry just ended, which is what its stage invocations spent "
            f"and what the run ceiling compares; the allowance is back to zero "
            f"and cost.json continues from where it stood"
        )
        if stopped_on_cost:
            spend_note += (
                ", and resuming a run stopped on a cost ceiling is the "
                "decision to fund another allowance"
            )
        append_event(
            run_dir, spend_note, kind="note", stage=state.current_stage
        )
    else:
        state = RunState(
            story_id=story_id,
            branch=story_branch(config, story_id),
            current_stage=start_stage or stage_names[0],
            # Recorded from the same text read_story was given, so the digest
            # and the run's one reading describe one artifact.
            story_digest=story_digest(story_text),
            # Recorded from the name this run resolved and loaded, so a resume
            # loads the definition this entry executed rather than resolving
            # the choice again against an artifact that may since have been
            # amended.
            workflow=workflow_name,
        )
        _register_live_run(state=state)
        save_state(run_dir, state)
        # The first line on the console and the first line of events.log both
        # say which definition is executing as well as which story, because two
        # definitions differing in their stage list make implementer-then-
        # documenter ambiguous between a correct refactor and a story that
        # skipped its tester. The name is already resolved, so this says what
        # the run already knows. The title comes from the reading this run
        # already made, for the reason the id does: a number is not what a
        # developer recognises, and an afternoon that planned several stories
        # is where it cannot be resolved from memory. Still one append_event
        # call under the kind the event already carried, so events.log and
        # execution-history.json stay two renderings of one write.
        title = story_title(reading.parsed)
        append_event(
            run_dir,
            f"workflow {workflow_name} started for "
            f"{brief_key.story_name_of(story_id, reading.parsed)}"
            + (f": {title}" if title else ""),
            kind="workflow-started",
        )

    # What the pre-flight walk resolved, recorded now that there is a run
    # directory to record it in. Evidence rather than state: nothing reads it
    # back, and the run was permitted above rather than here. It names the
    # source kind the walk terminated at and the identity it terminated on, so
    # a reader of the run's own record can say what this execution ran on
    # without opening the artifact it came from.
    #
    # Below the announcement rather than above it, because the first thing a
    # run says is still which workflow is executing for which story: this is
    # the second thing it says, on every entry, since the walk is re-run on
    # every entry against the artifact as it is now.
    append_event(
        run_dir,
        f"mandate resolved in {resolution.hops} hop(s): source kind "
        f"'{resolution.kind}', conferred by "
        f"{resolution.identity or 'an identity the mandate does not name'}",
        kind="note",
    )

    # What the whole story is expected to take, said once and only on a fresh
    # run: a resumed run would be told about work it has already done. It is
    # composed from the startup read above — the same records the per-stage
    # estimates come from, read once — and from the workflow's own stage names
    # rather than names written here, so the stories counted are the ones that
    # ran the definition this run executes and the classification follows its
    # first stage. A history too thin in either group says nothing at all,
    # which is every target that has not run stories here.
    #
    # Its own kind, so a reader of the stream can tell it from the notes
    # beside it, and it reaches this run's events.log and structured history
    # and no cross-run log: what the whole story takes is derived from the
    # durable records rather than being a second durable record itself.
    # Nothing reads it back — no timeout, check, bound, retry or routing
    # decision consults these figures, and a run over a seeded history takes
    # exactly the route the same run over none takes.
    if fresh_run:
        whole_story = whole_story_estimate(history_read, stage_names)
        if whole_story is not None:
            append_event(run_dir, whole_story, kind="whole-story-estimated")

    # The opportunistic sweep, below every refusing pre-flight and above the
    # first stage invocation. Every check above this point refuses — the
    # undeclared configuration key, the bad pause wait, the unreadable story,
    # the unresolved mandate, the unknown workflow, the finished branch, the
    # bad base, the dirty tree, the two resume collisions, the refused
    # checkout and the unparseable history — so a run refused for any of those
    # reasons leaves the queue exactly as it was. It sits below the workflow
    # announcement and the mandate note for story-072's reason: the first thing
    # a run says is still which workflow is executing for which story.
    #
    # **This one must not refuse, and that is the whole reason it is a
    # different function from the one l5-sync calls.** Restoring consistency
    # with the refusals above it would defeat the mechanism: a sweep is an
    # attempt to be helpful with a network that may be down, and a sweep that
    # could say no would make the outbox the blocker the queue exists to
    # prevent — an undrainable queue stopping the run that was going to drain
    # it. `outbox_sweep.sweep` returns a Summary on every path and raises on
    # none, and nothing about its result is read here: no branch, no early
    # return, no status. The run directory is passed so what it did reaches
    # this run's events.log, which is safe here and is not safe after the
    # completion commit — see the sweep at the end of `_complete`.
    outbox_sweep.sweep(target_root, config, harness_root, run_dir=run_dir)

    # The run's start moment, beside that sweep and on a fresh run
    # only. A resumed run has already been announced, and nothing here knows
    # whether the tracker moved the item on since, so re-announcing on every
    # escalated, crashed and capacity resume would make the harness the author
    # of a status history nobody asked for. The cost is stated: a story that
    # escalated and was resumed shows no fresh movement in the tracker for the
    # second half of its life, and the moment that follows is the completion.
    #
    # Whether this entry is a fresh run is decided by the same loaded state
    # that decides the resume, captured before that state was replaced.
    #
    # It may not refuse, for the reason the sweep above it may not: an item
    # that cannot be moved is not a reason to refuse the run it was reporting
    # on. Nothing branches on the result — what it did is reported into this
    # run's events.log, which is safe here and is not safe after the
    # completion commit, and a run that invoked nothing says nothing.
    if fresh_run:
        moved = announce_item_status(
            reading.parsed, config, target_root, item_update.IN_PROGRESS
        )
        if moved is not None:
            append_event(
                run_dir,
                f"item status {item_update.IN_PROGRESS} sent for {story_shown}"
                if moved.published
                else f"item status {item_update.IN_PROGRESS} was not sent for "
                f"{story_shown}: {moved.reason}",
                kind="note",
            )

    # A branch that already existed was cut from the base as it stood then, and
    # the base has moved since or it has not. Say so once, as a note: what to
    # do about it is the developer's call, and nothing here rebases, resets or
    # routes on it. One append_event call, so events.log and
    # execution-history.json stay two renderings of one write.
    if branch_existed:
        behind = branch_behind(target_root, state.branch, resolved_base)
        if behind:
            append_event(
                run_dir,
                f"branch {state.branch} is {behind} commit(s) behind base "
                f"{resolved_base}",
                kind="note",
            )

    # A base check that answered from an unrefreshed tracking ref says so in the
    # run's own record, beside the note above, so a run that proceeded on old
    # information is not indistinguishable from one that proceeded on current
    # information. A refresh that was made appends nothing.
    if refresh_reason:
        append_event(run_dir, refresh_reason, kind="note")

    # Stage timing: started where the stage-started event is appended — below
    # the stage's declared pre-stage inspection, so the inspection's time is on
    # top of the stage's rather than inside it — and read at whichever event
    # ends the stage, so a completed or escalated stage carries a duration that
    # leaves the inspection out. Nothing in a stage waits for another run's
    # suite, so nothing else is left out of it.
    stage_started_at: float | None = None

    # What routed the attempt now running, for the stage receiving it to read.
    # Set where a retry is routed and read where the next stage's context is
    # assembled; the values themselves come off the loaded workflow.
    routed_category: str | None = None
    routed_stage: str | None = None

    # The fixes a routed correction pass, repair pass or retry carries are
    # noted on the state, `state.fix_to_start`, where it is routed, and
    # recorded as started only once the stage it enters has passed the run
    # ceiling check below. Recorded where the start happens rather than
    # corrected at each place the run can leave, so a failed clean-clone
    # check, an escalation, the ceiling stopping the run first and a crash
    # all leave the fix not started without any of them having to say so —
    # and, being saved, the note survives a stop, so a resumed entry that
    # takes the stage past the ceiling records the start against the entry
    # and attempt whose verdict asked for it. Nothing reads it back to route.

    def elapsed() -> float | None:
        if stage_started_at is None:
            return None
        return round(time.monotonic() - stage_started_at, 3)

    # Whether the iteration about to begin is a stage re-running itself, or a
    # continuation re-entering the stage it stopped in. Every other way of
    # entering a stage — advancing, a retry's reroute, the first iteration
    # after a re-entry, a continuation that --stage sends elsewhere — starts
    # that stage with its full budget, so the count is zeroed unless this is
    # set. A re-run of a check that could not run and a paused run resumed in
    # a fresh process keep the counts the stage had, as the in-place wait
    # keeps them, so a self-route it then takes is numbered after the ones it
    # took before the stop.
    self_routed = continuing_in_place

    # The stage last restarted after a capacity pause in this process, until
    # the run moves on to another stage: a refusal of that stage then says it
    # was refused again, and a first refusal of any other stage does not.
    capacity_restarted: str | None = None

    # A re-run of the checks a stage's turn was put to, decided in the first
    # pass of resume decisions: the record the stop wrote, the check the loop
    # skips to, and the conditional-artifact answer the stop took over the
    # pre-turn snapshot, which exists only in memory and is made of file times
    # a fresh checkout rewrites. The record itself stays on state until the
    # check it names answers, so a crash before then resumes as a re-run
    # again; these locals last for the first iteration alone, and where that
    # iteration ends without the check answering, the record goes with them.
    rerun = dict(state.unrun_check) if rerunning_checks else None
    skip_to = rerun.get(UNRUN_CHECK) if rerun else None
    rerun_conditional = (
        list(rerun.get(UNRUN_CONDITIONAL_WRITTEN) or []) if rerun else None
    )
    rerun_entered = False

    def conditional_answer(names: list[str]) -> list[str]:
        """Which of the stage's conditional artifacts its turn wrote.

        Over the pre-turn snapshot on an ordinary iteration, and the answer
        the stop recorded on a re-run, whose turn was taken before the stop.
        """
        if rerun_conditional is not None:
            return list(rerun_conditional)
        return artifacts_written_since(run_dir, names, artifacts_before)

    index = stage_names.index(state.current_stage)
    while index < len(stages):
        stage = stages[index]
        name = stage["name"]
        if rerun_entered:
            # A re-run's first iteration ended — advancing, re-running the
            # stage in place, or routed elsewhere — without its recorded check
            # answering, so the record is removed here, with a save, before
            # this iteration can invoke any agent: past that point the run is
            # no longer a re-run of that check.
            if rerun is not None:
                clear_unrun_check(run_dir, state)
            rerun, skip_to, rerun_conditional = None, None, None
        rerun_entered = True
        if capacity_restarted != name:
            capacity_restarted = None
        # The resume record is read into the stage the resume entered on that
        # stage's invocations before the run moves past it, and on no other:
        # the first iteration that runs any other stage ends it for the entry.
        # The end is written on the state, in the save just below, so a pause
        # or a stopped check after it continued in a fresh process cannot give
        # the record to a stage the run has already moved past.
        if state.resume_record_stage and name != state.resume_record_stage:
            state.resume_record_stage = ""
        state.current_stage = name
        if not self_routed:
            state.self_route_count = 0
            state.bookkeeping_self_route_count = 0
        self_routed = False
        save_state(run_dir, state)
        # Between stages no stage's clock is running, so what is announced
        # before this stage's start line — its pre-stage inspection — says its
        # time comes on top of the stages.
        _stage_clock_stopped()

        attempt = state.retry_count + 1

        # A stage that declares an inspection is preceded by one: the Inspector
        # reads what this attempt has produced, and its findings about the files
        # the story itself changed are handed to this stage as evidence while
        # the change can still be answered, instead of being filed as briefs
        # against whatever story comes next. Every other finding it makes is
        # held beside the findings record for the run's completion, where
        # _complete files the final attempt's once through file_at_completion.
        #
        # Once per attempt, decided by whether the attempt has already written
        # its artifact rather than by a counter: a self-route or a correction
        # pass re-entering this stage within the attempt finds the file and
        # renders it, and a retry — which means the code changed, and a stale
        # reading is worse than none — writes its own under the next attempt's
        # name. A paused run that paused at, or resumes at, this stage before
        # the attempt's first verdict is the one re-entry within an attempt that
        # does not find the file: `resume_from_capacity` has set the attempt's
        # records aside, because a pause can interrupt the inspection's own
        # call, so this entry inspects again — including where `--stage`
        # resumed the run earlier and it has run forward to here within the
        # same attempt. A pause after that verdict finds the file, because the
        # attempt's decisions record says the inspection had finished and the
        # resume kept the records. The declaration
        # is read off the stage about to be entered, so no
        # stage name and no artifact name is written here, and a workflow
        # declaring none renders None and inspects from `_complete` as before.
        #
        # Nothing below branches on any of this. The inspection returns nothing,
        # raises on no path, and what it wrote is read only to be rendered: the
        # verifier decides and the inspection supplies. Its text is read with
        # bytes that are not UTF-8 replaced rather than raised on, so a record
        # damaged that way reaches the stage as text, as a record damaged any
        # other way already does, and cannot stop the run; what it costs at the
        # run's completion is the filing's to say.
        #
        # The inspection runs before this stage's start line and before its
        # clock starts, so its announcement and summary come first, its time is
        # on top of the stage's rather than inside it, and the start line marks
        # where the stage's own work begins. The stage is still the run's
        # recorded current stage while it runs: that was saved above.
        #
        # A re-run's first iteration takes none of the stage's turn: the turn
        # was taken before the stop, so there is no inspection call — the
        # attempt's findings are on record — no start line, no clock, no run
        # ceiling comparison, no prompt and no runner call. The stage's
        # completion, when it comes, then carries no duration.
        inspection_findings = None
        declaration = stage.get("inspection") or {}
        declared_inspection = declaration.get("result")
        if declared_inspection and rerun is None:
            record = run_dir / story_inspection.findings_artifact_file(
                declared_inspection, attempt
            )
            if not record.is_file():
                story_inspection.inspect_before_stage(
                    run_dir, target_root, config or {}, harness_root,
                    state.story_id, stages,
                    artifact=declared_inspection, attempt=attempt,
                    # How hard the inspection thinks, read off the same
                    # declaration the artifact name is read off — so it is the
                    # inspection's own value and not the value the stage that
                    # carries the declaration runs at. A declaration carrying
                    # none threads None, and the invocation is made exactly as
                    # it was before the key existed.
                    effort=declaration.get("effort"),
                )
            if record.is_file():
                inspection_findings = record.read_text(
                    encoding="utf-8", errors="replace")

        # The stage's start line, and the start of its clock. Bare where the
        # history holds too few observations of this stage's kind of pass, and
        # carrying the parenthesised estimate where it holds enough: the
        # estimate of the stage's first completions where this entry would be
        # its first in the story, and of its later completions otherwise —
        # decided from the run's own history by the rule the history's records
        # are classified by, and no estimate where that cannot be read. The
        # line records that this stage's clock is running with that estimate,
        # so an announcement inside the stage says its time is part of it.
        if rerun is None:
            stage_started_at = time.monotonic()
            append_event(
                run_dir,
                _stage_started_line(name, duration_estimate(
                    name, first_pass=first_completion_in_run(run_dir, name))),
                kind="stage-started",
                stage=name,
            )

        if rerun is None:
            # A stage running again after a mechanical failure carries the
            # coordinator's own statement of why. It is read back off the artifact
            # just written rather than passed along in memory, so what the prompt
            # says and what the run directory records are one thing. A stage that
            # did not self-route has a zero count and renders None — including a
            # stage running after another stage self-routed earlier, because the
            # count is reset at every entry that is not itself a self-route.
            self_route_result = None
            if state.self_route_count:
                evidence = run_dir / self_route_result_file(
                    name, attempt, state.self_route_count
                )
                if evidence.is_file():
                    self_route_result = evidence.read_text(encoding="utf-8")

            # A stage running because a passing verdict carried a correctable
            # finding carries the coordinator's own record of that pass. Read back
            # off the artifact just written rather than passed along in memory, so
            # what the prompt says and what the run directory records are one
            # thing, exactly as the self-route evidence above is. The artifact name
            # comes off the workflow's declaration wherever a stage carries it, so
            # no stage name and no artifact name is written here. It renders as
            # None for every stage of a run that took no pass, including the
            # stages that ran before one, and — through the same liveness
            # predicate the grants are decided by — for every stage running after
            # the record stopped applying: a retry that moved the attempt, or a
            # pass of the other kind that routed since.
            correction_record = _live_pass_record(
                run_dir,
                correction_pass_declaration(stages).get("result"),
                state.correction_pass_count,
                state,
                attempt,
            )
            correction_pass_result = (
                correction_record.text if correction_record is not None else None
            )

            # The same for a repair pass: the current pass record, read back off
            # the artifact the coordinator wrote, into every stage prompt, so the
            # stage a pass entered is told the findings and the corrections and
            # nothing else. None for every stage of a run that took none, and for
            # every stage the record is no longer live for.
            repair_record = _live_pass_record(
                run_dir,
                repair_pass_declaration(stages).get("result"),
                state.repair_pass_count,
                state,
                attempt,
            )
            repair_pass_result = (
                repair_record.text if repair_record is not None else None
            )

            # The coordinator's record of the suite it ran after some stage's turn
            # ended. Read back off the artifact rather than passed along in memory,
            # for the reason the two records above are, and named off the
            # workflow's own declaration wherever a stage carries it, so no stage
            # name and no artifact name is written here. It renders as None for
            # every stage of a run under a workflow that declares no suite run, and
            # for the stages that run before the first one.
            suite_run_result = None
            declared_suite = suite_run_declaration(stages).get("result")
            if declared_suite:
                record = run_dir / declared_suite
                if record.is_file():
                    suite_run_result = record.read_text(encoding="utf-8")

            # What every revert check this run has reached decided, read back off
            # the artifacts rather than passed along in memory, and named off each
            # stage's own declaration wherever a stage carries one — so no stage
            # name and no artifact name is written here and a workflow declaring no
            # revert check renders None. A stage is named beside its record because
            # more than one stage can declare the check and a reader has to be able
            # to tell whose edits were undone.
            revert_records = [
                f"{stage_name}:\n{(run_dir / artifact).read_text(encoding='utf-8')}"
                for stage_name, artifact in (
                    (declaring["name"], (declaring.get("revert_check") or {}).get("result"))
                    for declaring in stages
                )
                if artifact and (run_dir / artifact).is_file()
            ]

            # The grants this stage is invoked with: the target's own, plus the
            # one that makes the output check it is invited to run permitted. One
            # read of the configured key feeds both sites that pass them, so the
            # rendered prompt lists exactly what the invocation permits.
            stage_tools = stage_allowed_tools(
                allowed_tools=config.get("allowed_tools"),
                harness_root=harness_root,
            )

            # The render reads the target's list of brief kinds from the run's own
            # tree each time, so a list that has become unloadable since pre-flight
            # — one never committed to the tree the run cut, or one this story's
            # own work broke — stops the run here, naming the file, rather than
            # raising or telling the stage the harness's kinds in its place.
            try:
                context = context_assembler.build_context(
                    story_text=story_text,
                    story=reading.parsed,
                    run_dir=run_dir,
                    target_root=target_root,
                    harness_root=harness_root,
                    config=config,
                    rules=rules,
                    workflow=workflow,
                    retry_count=state.retry_count,
                    retry_category=routed_category,
                    retry_stage=routed_stage,
                    allowed_tools=stage_tools,
                    self_route_result=self_route_result,
                    correction_pass_result=correction_pass_result,
                    repair_pass_result=repair_pass_result,
                    suite_run_result=suite_run_result,
                    revert_check_result="\n".join(revert_records) or None,
                    inspection_findings=inspection_findings,
                    resume_record=(
                        _read_resume_record(run_dir, state)
                        if state.resume_record_stage == name
                        else None
                    ),
                    stage=name,
                )
            except schema_validator.UnloadableVocabulary as unloadable:
                return _escalate(
                    run_dir,
                    state,
                    f"{name}'s prompt could not be rendered, because the list of "
                    f"brief kinds it is told cannot be loaded: {unloadable}",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )
            template = context_assembler.load_template(harness_root, stage["prompt"])
            prompt = context_assembler.render(template, context)
            # A self-route does not move the attempt number, so the re-run's prompt
            # would otherwise be written over the prompt the failed invocation was
            # actually given — the evidence a re-run exists to build on. The try
            # suffix appears only when a self-route occurred; a first invocation
            # writes exactly the filename it has always written.
            _write_text(
                run_dir / prompt_file(name, attempt, state.self_route_count),
                prompt
            )

        # What this stage's artifacts looked like before it ran. One snapshot,
        # covering the conditional artifacts and the required ones together,
        # feeding one comparison function. The conditional readers ask which
        # of them this attempt wrote — nothing clears the retry guidance
        # between attempts — and the required reader below asks the same
        # question of the outputs, because a retry that leaves one untouched
        # satisfies a presence check with a superseded attempt's file.
        # artifacts_written_since narrows by the names its caller passes, so
        # widening what is covered here changes neither conditional reader.
        conditional = conditional_artifacts(stage)
        required = required_artifacts(stage)
        artifacts_before = artifact_signatures(run_dir, conditional + required)
        # The same snapshot, written where the stage can read it, so a stage
        # can ask about its own outputs while its turn is still open. Every
        # check below still reads the in-memory dict: this is what the stage
        # is told, never what the coordinator decides. A re-run takes no turn,
        # so it has nothing to tell the stage and leaves the baseline the
        # stage's own turn was given.
        if rerun is None:
            write_output_baseline(run_dir, name, artifacts_before)

        # What the whole tree held before this stage ran, so the completeness
        # check below can say what the stage changed without asking the stage.
        # Taken beside the stage baselines below and from the same tree;
        # first-seen-wins within the attempt, so a stage re-entered in place is
        # compared against what it originally found rather than against its own
        # uncorrected edits. Driven off the changed_files declaration alone: a
        # stage that declares no record has nothing to be held to, and no stage
        # name is written here.
        # The same account the baseline capture below is narrowed by, bound to
        # a name rather than spelled a second time at the call: two identical
        # calls would be two call sites a reader — and anything that rewrites
        # one to show what it decides — could not tell apart.
        changed_elsewhere = recorded_by_other_stages(run_dir, stages, name)
        signature = (
            capture_tree_signature(
                run_dir, target_root, name, attempt, state.resume_count,
                accounted_for=changed_elsewhere,
            )
            if stage.get("changed_files")
            else {}
        )

        # What the tree held under this stage's governed prefixes before it
        # ran, which is the baseline the revert check below decides against.
        # Both names come off the stage's declaration, so removing that one
        # key disables the capture and the check together. Captured over the
        # declared prefixes rather than the grant-subtracted list: the
        # enforced list is computed after the stage, and capturing a superset
        # costs a few file copies while the restore set stays narrowed. What a
        # re-entry may add to it is narrowed the other way, to the paths
        # another stage's own record accounts for, so a re-run is never decided
        # against the partial work a crashed invocation left behind.
        # The suite census below decides against the same fact and resolves it
        # the same way, so the two declarations are collected into one capture
        # per baseline directory they name rather than each capturing for
        # itself — a second capture of the same directory would be read as a
        # re-capture and narrow what it may admit for a reason that has nothing
        # to do with the stage running again.
        declaration = stage.get("revert_check") or {}
        census_declaration = stage.get("suite_census") or {}
        baselines = {
            baseline: capture_stage_baseline(
                run_dir,
                target_root,
                baseline,
                name,
                prefixes,
                accounted_for=recorded_by_other_stages(run_dir, stages, name),
            )
            for baseline, prefixes in stage_baseline_requests(stage).items()
        }
        baseline_dir = baselines.get(declaration.get("baseline"))
        census_baseline = baselines.get(census_declaration.get("baseline"))

        if rerun is None:
            # The run ceiling, compared immediately above the invocation it would
            # stop. It bounds *repetition* — how much a run may spend across every
            # stage and every attempt of its current entry — where the per-execution
            # allowance below bounds one call. An absent ceiling compares nothing:
            # absent is unbounded, which is what every run did before ceilings
            # existed. `is not None` rather than truthiness, because zero is a
            # deliberate refusal to run at all and must stop the first invocation.
            run_ceiling = workflow.get("max_run_cost_usd")
            if run_ceiling is not None and state.entry_cost_usd >= run_ceiling:
                # The figure is the allowance the ceiling compares — what this
                # entry's stage invocations spent — and is said to be that rather
                # than everything the run spent: an inspection's spend is recorded
                # in cost.json and never counted here, so in an entry where one
                # spent money the run's recorded spend is higher.
                reason = (
                    f"this entry's stage invocations have spent "
                    f"{format_usd(state.entry_cost_usd)} of allowance, at or past "
                    f"the run ceiling of {format_usd(run_ceiling)}, so {name} was "
                    f"not invoked; what an inspection spent is recorded in "
                    f"cost.json and is not counted against the ceiling"
                )
                state.stopped_on_cost = True
                _budget_stopped(run_dir, name, reason)
                return _escalate(
                    run_dir,
                    state,
                    reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

            # The stage a routed pass or retry entered has passed the ceiling, so
            # the fixes it carries are started from here, recorded where the
            # verdict that asked for them was accounted. The arguments were noted
            # where the pass or retry was routed. Total, and read back by nothing
            # that routes.
            if state.fix_to_start.get(FIX_STAGE) == name:
                story_inspection.record_started_fixes(
                    run_dir, **fix_to_start_arguments(state))
                state.fix_to_start = {}
                save_state(run_dir, state)

            # The allowance this one invocation is handed: the stage's declared
            # ceiling, unmodified by what the stage or the run has already spent.
            # Flat rather than a remainder, deliberately — a self-route has to redo
            # the work the failed invocation was doing, and handing it what is left
            # invites it to fail again for a new reason. Repetition is bounded by
            # max_self_routes, max_retries and the run ceiling above; the size of
            # one call is bounded here. The consequence is that a run may finish
            # above the run ceiling by at most one execution allowance, which is
            # the price of not starving a legitimate retry.
            #
            # The keyword is passed only when the stage declares a ceiling, so a
            # stage under none calls the runner with exactly the arguments it
            # passed before this existed and every fake runner keeps its signature.
            execution_ceiling = stage.get("max_execution_cost_usd")
            budget = (
                {} if execution_ceiling is None else {"max_budget_usd": execution_ceiling}
            )

            # How hard this stage's agent thinks, read off the stage about to be
            # invoked. Built the way the ceiling above is and for its reason: the
            # keyword is passed only where the stage declares a value, so a stage
            # under no declaration calls the runner with exactly the arguments it
            # called it with before this existed and a runner whose signature has
            # no `effort` parameter still drives a workflow declaring none. The
            # value is handed on and never decided here — the coordinator reads a
            # declaration, and a level the CLI would refuse was refused at
            # pre-flight.
            declared_effort = stage.get("effort")
            thinking = {} if declared_effort is None else {"effort": declared_effort}

            # The configured test command, handed to the stage's Bash guard so a
            # run of it inside the turn is denied. Built the way the ceiling above
            # is: present only for a stage whose workflow entry declares that it
            # runs no suite, absent otherwise, so a stage under no declaration is
            # invoked with exactly the arguments it was invoked with before. A
            # target configuring no test command has nothing to compare against, so
            # the keyword is absent there too.
            #
            # Unlike the ceiling above, this does reach the fake runners: a suite
            # test driving either shipped definition drives a stage that declares
            # the restriction, so the keyword is passed and the runner must accept
            # it. The absent-when-undeclared shape bounds which runners that is, it
            # does not spare them all.
            test_command = config.get("test_command")
            no_suite = (
                {"suite_command": test_command}
                if stage.get("may_not_run_suite") and test_command
                else {}
            )

            result = runner(
                prompt,
                stage=name,
                cwd=target_root,
                log_path=log_path,
                permission_mode=config.get("permission_mode", "acceptEdits"),
                model=config.get("model"),
                allowed_tools=stage_tools,
                run_dir=run_dir,
                **thinking,
                **budget,
                **no_suite,
            )

            # The cost the invocation reported, added to the live allowance and
            # appended to the record. An invocation reporting none adds nothing to
            # either: the harness carries what it was told and infers nothing.
            cost = result.cost_usd
            if cost is not None:
                state.entry_cost_usd += cost
                append_cost_record(
                    run_dir,
                    stage=name,
                    entry=state.resume_count,
                    attempt=attempt,
                    cost=cost,
                )
                save_state(run_dir, state)

            # Then, before the mechanical-failure checks: did this invocation's own
            # reported cost reach the allowance it was handed? It did, and the run
            # stops on the ceiling; it did not, and the checks below decide as they
            # always have. Deciding it from the recorded cost rather than from the
            # wording of a result the harness does not own keeps this off a string
            # it cannot rely on, and keeps a budget stop out of the self-route path
            # — which would otherwise re-run the stage and spend the money again.
            if (
                execution_ceiling is not None
                and cost is not None
                and cost >= execution_ceiling
            ):
                reason = (
                    f"{name} spent {format_usd(cost)} of its execution allowance "
                    f"of {format_usd(execution_ceiling)}, so the invocation was "
                    f"stopped on its budget rather than failing at its work"
                )
                state.stopped_on_cost = True
                _budget_stopped(run_dir, name, reason)
                return _escalate(
                    run_dir,
                    state,
                    reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

            # Before any of that: did the invocation fail because capacity ran
            # out, or because its agent could not log in? A budget ceiling is a
            # reason to stop; capacity exhaustion and a lapsed login are only
            # reasons to wait for something outside the run, so this run pauses
            # rather than ending. It is decided from the fields the agent runner
            # set and from no string — the coordinator never reasons about either
            # failure — and it sits *above* the self-route decision deliberately:
            # the stage did not fail at its work, it did not run, so it must not
            # spend a self-route. Where an invocation reports both, the login stop
            # decides, since waiting cannot clear it.
            #
            # The pause is written and committed before anything is shown or
            # waited on. What follows a capacity pause is `capacity_wait`: at a
            # terminal it says what stopped the run and offers to wait for the
            # reset, stop now or restart now, and waits for whichever comes
            # first of the reset and an answer; with nobody to ask it restarts
            # at a reset within the configured bound and otherwise stops. A
            # restart re-enters this same stage through resume_from_capacity; a
            # stop — and every login stop, which never waits — returns the
            # pause exit code, leaving a run a fresh l5-run resumes at exactly
            # this stage.
            if not result.ok and (result.login or result.capacity):
                reason = pause_reason(name, result.capacity, result.login)
                _pause(
                    run_dir,
                    state,
                    result.capacity,
                    reason,
                    target_root=target_root,
                    login=result.login,
                )
                # A login stop never waits in place, whatever bound the target
                # configures: nothing about a lapsed login clears by waiting, and
                # its console line — the login pause's own event, which
                # `append_event` prints — has already said how to continue.
                if result.login is not None:
                    return PAUSE_EXIT_CODE
                if not capacity_wait(
                    run_dir,
                    state,
                    result.capacity,
                    said=result.capacity.message or result.result_text,
                    bound=pause_wait_bound(config),
                    clock=clock,
                    sleep=sleep,
                    question=question,
                    target_root=target_root,
                    again=capacity_restarted == name,
                ):
                    return PAUSE_EXIT_CODE
                resume_from_capacity(run_dir, state, stages)
                capacity_restarted = name
                # Re-entered as the same attempt of the same stage: nothing was
                # spent, so nothing moves. `self_routed` is set for its one effect
                # here — it is what stops the loop's head zeroing self_route_count,
                # which a pause must leave exactly where it found it.
                self_routed = True
                continue

            # The first of the three mechanical failures. Each is routed through
            # one decision: re-enter the loop at this same index when the stage has
            # unspent budget, escalate with the same reason it always escalated
            # with when it has none.
            if not result.ok:
                decision = self_route(
                    run_dir,
                    state,
                    stage,
                    failure=AGENT_PROCESS_FAILED,
                    reason=f"{name} agent process failed",
                    artifacts=[],
                    attempt=attempt,
                )
                if decision.taken:
                    self_routed = True
                    continue
                return _escalate(
                    run_dir,
                    state,
                    decision.reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

        missing = [out for out in stage.get("outputs", []) if not (run_dir / out).is_file()]
        if missing and rerun is None:
            decision = self_route(
                run_dir,
                state,
                stage,
                failure=MISSING_REQUIRED_ARTIFACTS,
                reason=(
                    f"{name} did not produce required artifacts: "
                    f"{', '.join(missing)}"
                ),
                artifacts=missing,
                attempt=attempt,
            )
            if decision.taken:
                self_routed = True
                continue
            return _escalate(
                run_dir,
                state,
                decision.reason,
                target_root=target_root,
                harness_root=harness_root,
                duration_seconds=elapsed(),
            )

        # Present is not written. On a retry an artifact a superseded attempt
        # left at the run root satisfies the check above, and the run finishes
        # carrying a record of an attempt that no longer describes it. Read
        # after the missing case so an absent artifact keeps its own reason;
        # the two are indistinguishable to a reader of the run directory
        # afterwards, which is what let one ship unnoticed. story-022 recorded
        # the escalation here as provisional, pending a route from a stage that
        # skipped its output back to that stage; this is that route, so a stage
        # with unspent budget now runs again in place and only a stage without
        # one escalates. Either way no attempt number is consumed.
        stale = stale_artifacts(run_dir, required, artifacts_before)
        if stale and rerun is None:
            decision = self_route(
                run_dir,
                state,
                stage,
                failure=STALE_REQUIRED_ARTIFACTS,
                reason=(
                    f"{name} left required artifacts unwritten; these are a "
                    f"previous attempt's, not this one's: {', '.join(stale)}"
                ),
                artifacts=stale,
                attempt=attempt,
            )
            if decision.taken:
                self_routed = True
                continue
            return _escalate(
                run_dir,
                state,
                decision.reason,
                target_root=target_root,
                harness_root=harness_root,
                duration_seconds=elapsed(),
            )

        # A re-run enters here having taken no turn, and every check before
        # the one it recorded as unable to run has already answered on this
        # same tree, so each is skipped until that check is reached; skip_to
        # is None on every iteration that is not a re-run's first. Each check
        # a stop can record is reached by setting skip_to back to None.
        if skip_to == UNRUN_OUTPUT_SCHEMA:
            skip_to = None
        # A verdict's classification is held to the target's list of brief
        # kinds, read from the run's own tree each time a stage's artifacts are
        # checked, so a retry, a correction pass and a repair pass are each held
        # to the list as it stands — and a stage whose own work broke it is
        # caught here. The list is loaded inside _schema_violation rather than
        # here, so that output_check.check, which calls the same function for a
        # stage still in its turn, gives this check's answer for every stage.
        # A list that cannot be loaded stops the run, naming the file, rather
        # than passing an artifact it could not check.
        kinds_file = harness_config.brief_categories_file(target_root, config)
        try:
            violation = (
                _schema_violation(run_dir, stage, kinds_file)
                if skip_to is None else None
            )
        except schema_validator.UnloadableVocabulary as unloadable:
            record_unrun_check(
                state, UNRUN_OUTPUT_SCHEMA, name,
                conditional_answer(conditional),
            )
            return _escalate(
                run_dir,
                state,
                f"{name}'s artifacts could not be checked, because the list of "
                f"brief kinds they are held to cannot be loaded: {unloadable}",
                target_root=target_root,
                harness_root=harness_root,
                keeps_unrun_check=True,
                duration_seconds=elapsed(),
            )
        if rerun is not None and skip_to is None:
            rerun = clear_unrun_check(run_dir, state)
        if violation:
            return _escalate(
                run_dir,
                state,
                f"{name} wrote an invalid artifact: {violation}",
                target_root=target_root,
                harness_root=harness_root,
                duration_seconds=elapsed(),
            )

        record_name = stage.get("changed_files")
        if record_name:
            # Is the record complete? Asked first, and before the three checks
            # below that read it, because all three decide from what it names:
            # an omitted governed path is precisely how an edit escapes the
            # revert check that exists to decide whether it was forced, and a
            # path no record names is one neither of the run's inspections
            # takes into scope.
            #
            # The coordinator does not amend a record. It reports the omission
            # and re-enters the stage that wrote it, which is the only stage
            # that may correct it — the block on .harness/runs/ stays, and
            # nothing here creates a route around it. The cause is a
            # bookkeeping one, so a stage with an unspent bookkeeping budget
            # runs again in place and a stage without one escalates with the
            # omitted paths named.
            omitted = unrecorded_changes(
                run_dir,
                record_name,
                tree_changes(
                    signature,
                    target_root,
                    rules.get("blocked_paths", [])
                    + coordinator_written_prefixes(config),
                ),
            )
            missing = describe_unrecorded(omitted)
            if missing and skip_to is None:
                decision = self_route(
                    run_dir,
                    state,
                    stage,
                    failure=INCOMPLETE_CHANGED_FILES,
                    reason=(
                        f"{name} changed repository files {record_name} does "
                        f"not name: {missing}"
                    ),
                    artifacts=[record_name],
                    attempt=attempt,
                    entries=[
                        f"{group}: {path}"
                        for group in CHANGED_FILE_GROUPS
                        for path in omitted[group]
                    ],
                )
                if decision.taken:
                    self_routed = True
                    continue
                return _escalate(
                    run_dir,
                    state,
                    decision.reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

            violation = _blocked_violation(run_dir, record_name, rules.get("blocked_paths", []))
            if violation and skip_to is None:
                return _escalate(
                    run_dir,
                    state,
                    f"{name} modified blocked path: {violation}",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

            # Stage output ownership, read from the workflow definition the
            # way blocked paths are read from the rules. A story may lift a
            # declared prefix for one stage; the grant is recorded so the
            # routing stays reconstructable from events.log.
            # The stage's restrictions arrive whole, off the one derivation
            # plan time reads, so no declaration key and no sense conditional
            # is read here: whether a restriction governs a path is the
            # restriction's decision. A grant is an exemption on the paths it
            # covers rather than the removal of a restriction, so a story
            # granting one file leaves the rest of what that restriction
            # governs governed. One event per grant whatever its granularity.
            enforced = restrictions_on(stage)
            exempt = granted_paths(reading.parsed, name)
            for granted in exempt if skip_to is None else ():
                append_event(
                    run_dir,
                    f"stage exception applied: {name} may create {granted}",
                    kind="stage-exception-applied",
                    stage=name,
                )
            # A correction pass grants the stage it enters the files its
            # findings name, for that pass alone. The verifier's verdict copied
            # verbatim into the pass record is the grant, so what was granted is
            # recorded by the act that granted it; the exempt list here is the
            # story's own grants plus the path of every finding in the current
            # pass record, when that record names this stage and this attempt.
            # Each granted path is an event beside `stage exception applied` so
            # the two read alike in events.log.
            pass_grants = correction_pass_grants(
                run_dir, stages, state, name, attempt
            )
            for granted in pass_grants if skip_to is None else ():
                append_event(
                    run_dir,
                    f"correction-pass grant applied: {name} may change {granted}",
                    kind="correction-pass-grant-applied",
                    stage=name,
                )
            # A repair pass grants each stage it enters the files of the
            # findings whose category resolved to that stage, for that attempt
            # alone, on the same exempt list and the same terms: the record
            # copies the findings with their resolved stages, so what was
            # granted is recorded by the act that granted it.
            repair_grants = repair_pass_grants(
                run_dir, stages, state, name, attempt
            )
            for granted in repair_grants if skip_to is None else ():
                append_event(
                    run_dir,
                    f"repair-pass grant applied: {name} may change {granted}",
                    kind="repair-pass-grant-applied",
                    stage=name,
                )
            # A finding the pass carries into a file outside the story's
            # declared scope is granted above as any other finding is; what
            # is added is the announcement, one per extension, in the form
            # the grant lines take and through the same writer, so
            # events.log, execution-history.json and the console stay
            # renderings of one write. Where the grant lifted a reasoned
            # do_not_modify entry the line names the entry the verifier judged
            # and its reading, on the existing kind: the clause is what makes
            # the act greppable, so the history contract is unchanged.
            for granted in repair_pass_extensions(
                run_dir, stages, state, name, attempt, story=reading.parsed
            ) if skip_to is None else ():
                append_event(
                    run_dir,
                    scope_extension_grant_line(name, granted),
                    kind="scope-extension-grant-applied",
                    stage=name,
                )
            exempt = exempt + pass_grants + repair_grants
            ownership = _ownership_violation(run_dir, record_name, enforced, exempt)
            if ownership and skip_to is None:
                return _escalate(
                    run_dir,
                    state,
                    f"{name} created {ownership.path}, which the workflow "
                    f"does not permit: {ownership.restriction.wording}",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

            # The revert check, on the same record, the same enforced
            # prefixes and the same exemption the ownership check just used —
            # so a granted path is exempt from both — the one record whose
            # edits under those prefixes are known to be this stage's alone.
            # The artifact name comes off the loaded workflow definition, so
            # removing that declaration disables the check with no change here.
            # It is the same declaration the baseline was captured under, read
            # here for the other name it carries.
            revert_artifact = declaration.get("result")
            edits = (
                governed_edits(run_dir, record_name, enforced, exempt)
                if revert_artifact
                else GovernedEdits((), ())
            )
            if skip_to == UNRUN_REVERT_CHECK:
                skip_to = None
            # A re-run of the revert check whose stage's edits no longer give
            # it anything to decide has its answer: nothing is governed. The
            # record goes now, with a save, and the checks after it run.
            if rerun is not None and skip_to is None and not edits.paths:
                rerun = clear_unrun_check(run_dir, state)
            if edits.paths and skip_to is None:
                governed = "; ".join(edits.wordings)
                listed = ", ".join(edits.paths)
                decided = revert_check(
                    run_dir,
                    target_root,
                    config,
                    revert_artifact,
                    edits.paths,
                    baseline_dir,
                    stage_name=name,
                    nomination=nominated_test(run_dir, record_name),
                )
                # Three dispositions, and they answer different questions.
                #
                # A check that reached no verdict escalates: nothing was
                # proved, so nothing may be undone. That is not the same
                # question as a check that did not *run* — since the nomination
                # can permit these edits without the configured test command
                # being run at all, `ran` false would escalate a permission.
                #
                # A refusal does not escalate, because it is the one verdict
                # the harness has already proved harmless: the check built a
                # clone with exactly these paths restored to what the stage
                # found and watched the suite pass there. Reproducing that
                # content in the working tree reproduces the tree the proof was
                # taken on, so the coordinator restores the offending paths
                # from the stage's baseline, records what it undid and what it
                # discarded, and the run continues. A stopped run over a case
                # the harness has proved harmless is the failure; the record
                # beside the stage's own attestation is the correction.
                #
                # A permission is left standing or routed, and the edits say
                # which: the check answers whether they were needed, and
                # whether the stage was entitled to make them is the matched
                # restriction's answer, carried on the set. Routed edits are
                # undone by the same restore the refusal uses, kept under the
                # same discarded directory, and recorded as permitted with a
                # `routed` key beside the reverted block, so the tree carries
                # on lacking work that belongs to another stage — which is what
                # the suite run after the authoring stage, and the clean-clone
                # check after the verifier, turn red on and deliver to the
                # verifier to route. No sense is compared here.
                if decided.permitted is None:
                    record_unrun_check(
                        state, UNRUN_REVERT_CHECK, name,
                        conditional_answer(conditional),
                    )
                    return _escalate(
                        run_dir,
                        state,
                        f"the revert check on {name}'s edits ({listed}), "
                        f"governed by {governed}, could not run: "
                        f"{decided.result.reason}",
                        target_root=target_root,
                        harness_root=harness_root,
                        keeps_unrun_check=True,
                        duration_seconds=elapsed(),
                    )
                if rerun is not None:
                    rerun = clear_unrun_check(run_dir, state)
                if not decided.permitted:
                    reverted = revert_refused_edits(
                        run_dir,
                        target_root,
                        edits.paths,
                        baseline_dir,
                        declaration.get("discarded"),
                    )
                    _record_revert_check(
                        run_dir,
                        revert_artifact,
                        replace(decided, reverted=reverted),
                    )
                    _revert_check_reverted(
                        run_dir, name, revert_artifact, edits, reverted,
                        decided.result.duration_seconds,
                    )
                elif edits.routes:
                    reverted = revert_refused_edits(
                        run_dir,
                        target_root,
                        edits.paths,
                        baseline_dir,
                        declaration.get("discarded"),
                    )
                    _record_revert_check(
                        run_dir,
                        revert_artifact,
                        replace(
                            decided,
                            reverted=reverted,
                            routed="; ".join(edits.routed),
                        ),
                    )
                    _revert_check_routed(
                        run_dir, name, revert_artifact, edits, reverted
                    )
                else:
                    _revert_check_permitted(
                        run_dir, name, revert_artifact, edits,
                        decided.result.duration_seconds,
                    )

        # A stage declaring no changed-files record reaches the revert check's
        # position here, so a re-run of that check releases its skip here too:
        # the check has nothing to decide, the record goes with a save, and
        # the checks after it still run.
        if skip_to == UNRUN_REVERT_CHECK:
            skip_to = None
            if rerun is not None:
                rerun = clear_unrun_check(run_dir, state)

        # The suite census, declared like the checks above it: one key names
        # the artifact and turns the check on, so no stage name appears here
        # and a workflow declaring it nowhere takes no census and announces
        # nothing. It stands in for the ownership and revert checks under a
        # workflow whose stages legitimately edit the validation, and it reads
        # the same stage baseline they do.
        census_artifact = census_declaration.get("result")
        if skip_to == UNRUN_SUITE_CENSUS:
            skip_to = None
        if census_artifact and skip_to is None:
            census = suite_census_check(
                run_dir,
                target_root,
                config,
                census_artifact,
                census_declaration.get("paths", []),
                census_baseline,
                stage_name=name,
            )
            # A census that could not be taken permits nothing, exactly as the
            # revert check's own could-not-run path decides — except where the
            # target configured no census command at all, which is a target
            # declining the check rather than a check that failed.
            if not census.ran and config.get("census_command"):
                record_unrun_check(
                    state, UNRUN_SUITE_CENSUS, name,
                    conditional_answer(conditional),
                )
                return _escalate(
                    run_dir,
                    state,
                    f"the suite census declared on {name} could not be taken: "
                    f"{census.reason}",
                    target_root=target_root,
                    harness_root=harness_root,
                    keeps_unrun_check=True,
                    duration_seconds=elapsed(),
                )
            if rerun is not None:
                rerun = clear_unrun_check(run_dir, state)
            if census.ran:
                # Its completion, said before the verdict is acted on, so how
                # long it took is recorded whether or not it permits.
                _suite_census_completed(run_dir, name, census_artifact, census)
            if census.permitted is False:
                fell = "; ".join(item.describe() for item in census.regressions)
                return _escalate(
                    run_dir,
                    state,
                    f"the suite census taken after {name} is weaker than the "
                    f"one taken at its baseline: {fell}",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                )

        # The claim-support check, declared like the two above: one key names
        # the artifact and turns the check on, so the stage it runs after is
        # read off the workflow and no stage name appears here. It reports and
        # routes nothing — the record is written, a note is appended, and the
        # verifier that receives the record decides what a report means. A run
        # whose record reports a claim is therefore routed exactly as the same
        # run with an empty record.
        claim_support = stage.get("claim_support") or {}
        claim_artifact = claim_support.get("result")
        if claim_artifact and skip_to is None:
            supported = claim_support_check(
                run_dir,
                target_root,
                config,
                claim_artifact,
                resolved_base,
                story_id,
                branch=state.branch,
            )
            _claim_support_recorded(run_dir, name, claim_artifact, supported)

        # A repair resting on the story's own code is compared against the
        # checkpoint taken before its pass once the last stage owning a file of
        # its fix has taken its turn — here, after that stage's own checks, the
        # revert check among them, and before the suite next runs on the tree.
        # It does nothing on a stage the live repair pass record names no such
        # fix for, and nothing for a fix it has already checked, so a run
        # carrying no such decision is untouched and a resumed run checks
        # nothing twice. A fix whose story lines git could not read when the
        # pass record was written does not stand, as one touching older code
        # does not. A repair that stands or is put back escalates nothing; a
        # put-back git cannot make — a checkpoint version git could not read
        # among them — stops the run naming the files, as a roll-back git
        # cannot make does, because the tree would otherwise carry a change
        # the check refused.
        inspected_by = inspection_declaration(stages).get("result")
        not_put_back = check_story_code_repairs(
            run_dir, target_root, stages, state, attempt, name, inspected_by,
            story_inspection.findings_slugs(run_dir, inspected_by, attempt)
            if inspected_by else (),
        ) if skip_to is None else ()
        if not_put_back:
            return _escalate(
                run_dir,
                state,
                not_put_back,
                target_root=target_root,
                harness_root=harness_root,
                duration_seconds=elapsed(),
            )

        # The suite run a stage declares, run here because the stage that
        # authors validation cannot run a command longer than its own turn. It
        # sits below the required-output, freshness and schema checks, so a
        # stage that produced nothing is not charged a suite run, and above the
        # advance, so the workflow moves on only over a green suite. The
        # declaration is read off the loaded stage dict, so no stage name
        # appears here and a workflow declaring it nowhere runs the stage
        # exactly as it ran before this existed.
        suite_run = stage.get("suite_run") or {}
        suite_artifact = suite_run.get("result")
        if skip_to == UNRUN_SUITE_RUN:
            skip_to = None
        if suite_artifact and skip_to is None:
            # The attempt and the try key the pair this run retains. The try is
            # the same self_route_count the prompt for the invocation this run
            # judges was keyed by, so the two share a key by construction.
            ran = suite_run_check(
                run_dir,
                target_root,
                config,
                suite_artifact,
                stage_name=name,
                attempt=attempt,
                try_number=state.self_route_count,
            )
            retained_suite = retained_suite_result_file(
                suite_artifact, name, attempt, state.self_route_count
            )
            if not ran.ran:
                # A check that could not run permits nothing, as the
                # clean-clone check's own could-not-run path already decides.
                record_unrun_check(
                    state, UNRUN_SUITE_RUN, name,
                    conditional_answer(conditional),
                )
                return _escalate(
                    run_dir,
                    state,
                    f"the suite run declared on {name} could not run: "
                    f"{ran.reason}",
                    target_root=target_root,
                    harness_root=harness_root,
                    keeps_unrun_check=True,
                    duration_seconds=elapsed(),
                )
            if rerun is not None:
                rerun = clear_unrun_check(run_dir, state)
            # The run's completion, said before its exit code is acted on, so
            # how long it took is recorded whether it was green or red.
            _suite_run_completed(run_dir, name, suite_artifact, ran)
            if ran.exit_code != 0:
                # The failure is outstanding from the moment it happens, and it
                # is written here — where the failure is met — rather than in a
                # second place that could disagree with this one. Its shape and
                # its values are what this block wrote before the failure
                # started being carried forward rather than routed back: the
                # stage, the attempt, the try, the recorded scope, the exit
                # code, and the retained result and output paths.
                # Everything a later refusal has to name comes off the run
                # just made and the retained paths already computed above, so
                # the failure is reconstructable from state.json alone.
                state.unshadowed_suite_failure = {
                    "stage": name,
                    "attempt": attempt,
                    "try": state.self_route_count,
                    "scope": list(ran.scope),
                    "exit_code": ran.exit_code,
                    "result_path": retained_suite,
                    "output_path": ran.output_path or "",
                }
                # The failure is carried forward rather than attributed. A red
                # suite says the tree is broken and says nothing about which
                # stage broke it, which is a judgement the coordinator is not
                # able to make — and for the stage that authors validation it
                # is backwards by construction, since that stage may only
                # change files under the tests directory and is the one stage
                # forbidden to fix the usual cause. So the run advances to the
                # next stage, no self-route is taken and no retry is spent, and
                # the failure reaches the verifier, which already reads the
                # workflow's retry_routing table and already writes back a
                # category the coordinator routes on. The harness gains no
                # judgement source and no category: the judgement moves to the
                # agent that was always making judgements of this kind. What
                # stops a run that nothing superseded the failure for is the
                # refusal at the end of this function.
                append_event(
                    run_dir,
                    suite_failure_carried_forward_note(
                        state.unshadowed_suite_failure
                    ),
                    kind="note",
                    stage=name,
                )
                save_state(run_dir, state)
            elif state.unshadowed_suite_failure:
                # A green suite is the more recent result, which is not by
                # itself a reason to supersede the failure before it: a rerun
                # narrowed until the answer is convenient establishes nothing
                # about what it stopped running. The pass supersedes the
                # failure only when it ran at least as much, by the recorded
                # scopes alone.
                outstanding = state.unshadowed_suite_failure
                if suite_run_shadows(ran.scope, outstanding.get("scope", [])):
                    state.unshadowed_suite_failure = {}
                    # Saved where the decision is made rather than at the next
                    # stage's start, so a crash between the two cannot leave a
                    # failure recorded that a shadowing pass has superseded.
                    save_state(run_dir, state)
                    # Recorded after the save, as the clean-clone block records
                    # its clear: the clear is a routing decision on either
                    # path, so it is reconstructable from events.log and not
                    # only from the field's absence in state.json. The line
                    # names the failure that was cleared, off the record read
                    # before the field was emptied.
                    append_event(
                        run_dir,
                        suite_failure_shadowed_by_declared_rerun_note(
                            outstanding
                        ),
                        kind="note",
                        stage=name,
                    )
                else:
                    # What stands is the suite failure, and a standing red
                    # suite never re-enters the authoring stage by any path:
                    # this route advances too, leaving the outstanding failure
                    # in state for the verifier to judge and for the
                    # end-of-run refusal to stop the run on if nothing
                    # supersedes it. The event names the *original* failure's
                    # stage, exit code and retained pair rather than this
                    # rerun's, because that is the failure a reader has to be
                    # pointed at.
                    append_event(
                        run_dir,
                        suite_failure_carried_forward_note(outstanding),
                        kind="note",
                        stage=name,
                    )

        if name == VERIFYING_STAGE:
            # A re-run of the clean-clone check reaches here with the verdict
            # already recorded: everything below up to that check is the
            # recording of the verdict — its archive and count, its refusals,
            # its rejections, its accounting, its passing event — and was done
            # when the verdict was first judged. So the verdict is read again
            # for what the check and the blocks after it are decided from, and
            # none of that is recorded a second time.
            replaying = skip_to == UNRUN_CLEAN_CLONE
            verdict = json.loads((run_dir / "verification-result.json").read_text(encoding="utf-8"))
            if not replaying:
                state.verification_iterations += 1
                archive = run_dir / "verification" / f"iteration-{state.verification_iterations}.json"
                _write_text(archive, json.dumps(verdict, indent=2) + "\n")
            # Every finding the pre-stage inspection routed to this story, and
            # every finding the checking stage raised itself that the run
            # leaves, is accounted for below on every verdict of the attempt,
            # after the verdict is archived and before any routing: the latest
            # verdict that deals with a finding decides what became of it, by
            # one rule the accounting holds, and what the run leaves is filed
            # at the run's completion, not here.
            # Only where the stage declares an inspection, and read off that
            # declaration, so no artifact name is written here. The call is a
            # bare statement and returns nothing; what it recorded is read back
            # off its artifact for wording the two re-entry events below and by
            # no routing decision.
            # Where a failed verification goes is read off the table this
            # stage declares, keyed on the category the verifier reported.
            # There is no default: a recommended retry naming no category, or
            # one the table does not define, escalates below rather than being
            # absorbed by a fallback route — a silent fallback is the drift the
            # table exists to remove. No category name appears here.
            routes = stage.get("on_failure", {}).get("retry_routing", {})
            # A repairable finding reaching outside the story's declared
            # scope is decided here, before the accounting and before any
            # pass record is written: each finding carrying scope_extension is
            # put to the three bounds, a refusal is one event naming the
            # bound, and the verdict the accounting is handed has the refused
            # finding removed and recorded as declined with the refusal as its
            # reason. The archived verdict above is what the verifier wrote;
            # this is what the run decided about it. Nothing here escalates.
            # Whether a reached path already exists is decided against the
            # run's target root — the tree the run works in — because a
            # create restriction governs only a creation, and the check has
            # no tree of its own to ask.
            declared_inspection = (stage.get("inspection") or {}).get("result")
            # The repairable findings as the verifier wrote them, read once
            # here and handed to the malformed-verdict check below. The
            # bounds refuse a finding and drop it from the verdict, and a
            # slash-terminated path is a prefix every bound reads as under
            # it, so asked of the verdict after refusals the directory-shaped
            # question never sees the path the prompts say stops the run. A
            # passing verdict whose repair pass is declared and whose
            # findings carry such a path is not put to the bounds at all: it
            # escalates below naming the path, and a refusal event about a
            # verdict the run refuses would be a decision made about nothing.
            repairable_as_written = verdict.get("repairable_findings") or []
            repair_declared = bool((stage.get("repair_pass") or {}).get("result"))
            stops_on_a_directory = (
                verdict.get("status") == "passed"
                and repair_declared
                and bool(_directory_shaped(repairable_as_written))
            )
            # The routed slugs this attempt's inspection handed the verdict,
            # read off its findings record before the accounting exists: a
            # refused extension and a refused decision are declined by them,
            # a rejected decision's finding is left by them, and a postponed
            # repair is answered by them. A pure read, so it sits above the
            # send-back below, which must be decided before anything about
            # this verdict is recorded.
            routed_named: tuple = (
                story_inspection.findings_slugs(
                    run_dir, declared_inspection, attempt
                ) if declared_inspection else ()
            )
            # The repairs a correction pass postponed to this verification,
            # read off the live correction pass record, and how the verdict
            # answered each. Every postponed repair must be answered — asked
            # for again in an entry naming it, or declined by name. One left
            # unanswered sends this verification back once, in place,
            # through self_route under a cause of its own, before any refusal,
            # rejection or accounting is recorded about the verdict, so the
            # re-run verdict is judged afresh and nothing is recorded twice.
            # No retry is spent. Where the send-back was already made for
            # this entry of the stage, or no re-run is left, it is not an
            # escalation: the unanswered repair is treated as declined
            # without a reason and handed to the accounting as left. Only a
            # passing verdict is sent back — a failing one retries, and the
            # next attempt is inspected and accounted afresh.
            postponement = postponed_repairs(
                run_dir, stage, state, attempt, verdict, routed_named
            )
            if (
                postponement.unanswered
                and verdict.get("status") == "passed"
                and not replaying
            ):
                if not sent_back_for_postponed(run_dir, name, state, attempt):
                    unanswered = [
                        f"{key} ({postponement.findings[key].get('location')})"
                        for key in postponement.unanswered
                    ]
                    decision = self_route(
                        run_dir,
                        state,
                        stage,
                        failure=UNANSWERED_POSTPONED_REPAIRS,
                        reason=(
                            f"the verification a correction pass returned to "
                            f"left repairs that pass postponed unanswered: "
                            f"{'; '.join(unanswered)}"
                        ),
                        artifacts=sorted(conditional + required),
                        attempt=attempt,
                        entries=unanswered,
                    )
                    if decision.taken:
                        self_routed = True
                        continue
                append_event(
                    run_dir,
                    f"postponed repairs left unanswered on the verification a "
                    f"correction pass returned to, with no send-back left for "
                    f"it: {', '.join(postponement.unanswered)}; each is "
                    f"treated as declined without a reason",
                    stage=name,
                )
            # The keys this verdict leaves through a postponement: declined by
            # name, or unanswered when no send-back is made for them.
            postponed_left = tuple(postponement.declined) + tuple(
                postponement.unanswered
            )
            extensions = scope_extension_check(
                [] if stops_on_a_directory else repairable_as_written,
                routes, stage_names, stages, reading.parsed, rules,
                exists=lambda path, root=target_root: (root / path).exists(),
            )
            # A decision naming no source is refused beside the extension
            # bounds and through the same seam, decided over what those
            # bounds accepted: the finding and every finding sharing its
            # routed slug leave the pass, and each is one event. It is not a
            # malformed verdict — the verdict is not sent back for a source —
            # and nothing here escalates. A decision marked as resting on the
            # story's own code is refused through the same seam where its
            # repair could never stand — no cut point, a file of its fix git
            # could not read against the cut, a file of its fix holding no
            # line the story added, or another finding of the verdict naming
            # a file of the fix — read against the commit the
            # story branch was cut from, which is established only where a
            # finding carries the mark.
            story_code = None
            if any(story_code_mark(decision_of(one)) is not None
                   for one in repairable_as_written):
                cut = story_cut_point(target_root, resolved_base, state.branch)
                story_code = StoryCode(
                    cut=cut.commit,
                    reason=cut.reason,
                    lines=lambda path, root=target_root, at=cut.commit: (
                        story_lines(root, at, path)),
                    findings=tuple(repairable_as_written),
                )
            extensions = decision_check(extensions, routes, routed_named,
                                        story_code=story_code)
            for refused in extensions.refused if not replaying else ():
                if isinstance(refused, RefusedDecision):
                    _decision_refused(run_dir, name, refused)
                else:
                    _scope_extension_refused(run_dir, name, refused)
            # The keys the refusals left, computed once and handed to the
            # accounting beside the transformed verdict: a finding fixed as
            # two repairable findings sharing one slug is otherwise counted as
            # acted on through its accepted sibling when the coordinator
            # refused the other file, and the brief the refusal promised is
            # never filed. Beside them, the files a bound refused for each,
            # which stay owed until a later verdict makes that very part, and
            # the keys the verdict names in an accepted repairable finding
            # carrying a decision, which is what brings back a finding whose
            # decision was rejected. Each is read off the check — the
            # accepted findings, and the refusal's own class — rather than
            # off any prose. Empty when nothing was refused or decided.
            refused_slugs, refused_files = refusal_facts(extensions, routed_named)
            decided = decided_keys(extensions, routed_named)
            if extensions.refused:
                verdict = verdict_after_refusals(verdict, extensions, routed_named)
            # Every refusal a passing verdict can meet before its correction
            # block is made here, above everything the run records about that
            # verdict, and the ordering is the record's rather than taste. The
            # accounting below reads a routed slug the verdict named for a pass
            # as acted on unless the coordinator says otherwise, and one of the
            # things that says otherwise is the correction pass's allowance
            # being spent — decided just below. A verdict the run is about to
            # escalate on must therefore meet its refusals before any of that
            # is written, or a finding is recorded as abandoned by a pass the
            # run never reached, with no spent-budget event beside it, which is
            # the false record this accounting exists to remove written the
            # other way round. Two refusals move up here for it: a finding of
            # either kind the routing table cannot route, and a correctable
            # category that table does not define. Each is read once and the
            # correction block acts on what this settled, so there is one
            # reading of each rather than one per site.
            #
            # The declarations below are what both refusals and both pass
            # blocks are decided from, hoisted with them so each is spelled
            # once. The repairable findings the first refusal is asked about
            # are the ones the verifier wrote rather than the ones the bounds
            # above left, for the reason recorded where they were read.
            declared = ", ".join(routes) or "no retry categories"
            correction = stage.get("correction_pass") or {}
            correction_artifact = correction.get("result")
            findings = verdict.get("correctable_findings") or []
            repair = stage.get("repair_pass") or {}
            repair_artifact = repair.get("result")
            repairable = verdict.get("repairable_findings") or []
            correction_routing = None
            if verdict.get("status") == "passed":
                # A malformed verdict stops before the correction pass routes
                # and before the clean-clone check spends a suite run on it:
                # the categories of both kinds of finding are held to the
                # routing table, and a path of either kind that ends in a
                # slash — a directory where the rule grants one file — is
                # refused naming the path. Each escalates through _escalate,
                # so retry_count is untouched and nothing is archived, for the
                # reason the unroutable-retry escalations sit above the
                # ceiling: a defect in what the verifier produced is the reason
                # a developer should read, not the budget. Each kind is
                # validated only where its pass is declared, so a workflow
                # declaring neither routes the verdict exactly as it did before
                # this existed. The routing and budget decisions for each kind
                # stay in the two blocks below.
                malformed = _malformed_findings(
                    correction_artifact and findings or [],
                    repair_artifact and repairable_as_written or [],
                    routes,
                )
                if malformed is not None:
                    return _escalate(
                        run_dir,
                        state,
                        f"{malformed}; {workflow['name']} defines: {declared}",
                        target_root=target_root,
                        harness_root=harness_root,
                        duration_seconds=elapsed(),
                        verifier_outcome=verdict.get("status"),
                        retry_decision="escalate",
                        retry_reason=malformed,
                    )
                if correction_artifact and findings:
                    # Where a correction pass would enter, resolved once here
                    # so the block below routes on what this settled. Its
                    # unknown-category refusal is unreachable after the
                    # validation beside it and is kept as the routing's own
                    # strictness — this block would refuse such a category even
                    # if nothing above had — and it moved up with that
                    # validation rather than staying below the record, because
                    # a refusal left behind is a refusal the record precedes.
                    correction_routing = correction_destination(
                        correction, findings, routes
                    )
                    if correction_routing.unknown:
                        named = ", ".join(
                            f"'{one}'" for one in correction_routing.unknown
                        )
                        return _escalate(
                            run_dir,
                            state,
                            f"a correctable finding named {named}, which is "
                            f"not a retry category {workflow['name']} defines; "
                            f"it defines: {declared}",
                            target_root=target_root,
                            harness_root=harness_root,
                            duration_seconds=elapsed(),
                            verifier_outcome=verdict.get("status"),
                            retry_decision="escalate",
                            retry_reason=(
                                f"a correctable finding named the unknown "
                                f"category {named}"
                            ),
                        )
            # And the routed slugs the correction pass's spent allowance
            # abandons. The same seam as the refusals for the same reason: the
            # verdict names the slug, so the accounting would read it as acted
            # on and the filing at completion would skip it, and the finding
            # would go nowhere. Both the writing path and the amending path of
            # the accounting are handed it, since a verdict can find an
            # allowance spent on its first pass through an attempt and on the
            # returning verdict of a later one.
            #
            # The *correction* pass alone is asked about here, and it is asked
            # here only because the block above has already made every refusal
            # that stood between this point and the correction block, so what
            # that block will do with its allowance is settled. The repair pass
            # is not asked about here: the clean-clone check sits between the
            # two blocks and a failed check takes the retry route, so an
            # abandonment predicted here would be recorded against a pass the
            # run never reached. It is recorded in the repair block instead,
            # where the allowance is met.
            abandoned: dict = {}
            if declared_inspection:
                abandoned = abandoned_routed_slugs(
                    stage, verdict, state, routed_named,
                    kind="correction_pass", include_own=True,
                )
            # The decisions the repair pass this verdict returned from carried,
            # judged against the rejections the verdict makes. Read here, when
            # the verdict is judged — below every refusal that could end the
            # run on it and above the accounting and any new pass — because a
            # new pass routing below moves the counts the live record is
            # decided by, and the accounting below is what a rejection
            # amends. Each rejection of a carried decision is a record of its
            # own; a finding whose decision was rejected — routed, or the
            # checking stage's own — is handed to the accounting with the
            # rejection as its ground, which leaves it unless this verdict or
            # a later one of the attempt repairs it again under a decision the
            # coordinator accepts. Honoured on a failing verdict too, because this and the
            # accounting both run before the passed and failed routing. The
            # change itself is not undone here: that is the verification's
            # own job, with the routes it already has.
            # A replayed verdict's rejections are worked out again and not
            # recorded again, so the accounting a re-run writes is given the
            # grounds a first-time run is given.
            rejected = judge_rejections(
                run_dir, name, stages, state, attempt, verdict, routed_named,
                recording=not replaying,
            )
            # The exception to the paragraph above: a rejected decision that
            # rests on the story's own code is rolled back here, by the
            # coordinator, to the checkpoint taken before its repair pass, as a
            # commit of its own — before the clean-clone check runs on this
            # verdict, so the tree it clones no longer carries the change. The
            # coordinator can undo it because the checkpoint says exactly what
            # the tree was. A roll-back git cannot make stops the run naming
            # the files and saying which step failed: where the files could
            # not be put back, the tree would carry the change the
            # verification rejected; where they were put back and only the
            # roll-back's commit could not be made, they are as the checkpoint
            # held them and only the commit is missing. A rejection of a
            # decision citing an existing source is left to the verification,
            # as before.
            unrolled = "" if replaying else roll_back_rejected_story_code(
                run_dir, target_root, stages, state, attempt, name, verdict
            )
            if unrolled:
                return _escalate(
                    run_dir,
                    state,
                    unrolled,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                )
            routed_slugs: tuple = ()
            # What the accounting is told about this verdict, gathered once
            # and handed to both calls below — this one, and the repair
            # block's where a spent allowance is met — so the second applies
            # the rule to the same facts with the abandonment added rather
            # than to a subset that would undo what the first decided. The
            # checking stage's own findings are taken from the verdict as
            # written, from the repairs the live correction pass postponed
            # and from the findings the live repair pass carried, so one this
            # verdict leaves without naming again is recorded in the words
            # that described it. A carried entry naming a slug an earlier
            # stretch of a resumed run routed is that stretch's routed finding,
            # live in this stretch only because the resume carried its pass,
            # and is never taken for one of the checking stage's own. Nor is an
            # entry whose fix the run never started: a pass a resume carried
            # but entered past its stage made no fix in any entry, the entry
            # that routed it still records the fix as not started, and an
            # entry it carries read here would be counted as a fix this verdict
            # leaves made. The accounting applies one rule to every
            # key — the latest verdict to decline a finding by name decides it,
            # as the latest to name it in an accepted entry does — and records
            # each key this verdict named for a fix as a fix not started, which
            # counts as made only once a pass or retry carrying it is routed
            # and its stage passes the run ceiling check below. Nothing it
            # records is read back here to route.
            accounting_facts: dict = {}
            if declared_inspection:
                live_repair = _live_pass_record(
                    run_dir, repair_pass_declaration(stages).get("result"),
                    state.repair_pass_count, state, attempt,
                )
                carried_repairs: list = []
                if live_repair:
                    unstarted = story_inspection.fixes_never_started(
                        run_dir, declared_inspection,
                        live_repair.parsed.get("attempt"),
                        entry=pass_record_entry(live_repair.parsed),
                        current_entry=state.resume_count,
                    )
                    carried_repairs = [
                        verdict_entry_of(one)
                        for one in live_repair.parsed.get("findings") or []
                        if not any(story_inspection.entry_names_key(one, key)
                                   for key in unstarted)
                    ]
                accounting_facts = {
                    "refused_slugs": refused_slugs,
                    "refused_files": refused_files,
                    "rejected": rejected,
                    "decided": decided,
                    "postponed": postponed_left,
                    "own_findings": own_findings_of(
                        routed_named,
                        repairable_as_written,
                        verdict.get("correctable_findings") or [],
                        carried=(
                            list(postponement.findings.values()),
                            carried_repairs,
                        ),
                        routed_before=story_inspection.slugs_routed_before(
                            run_dir, declared_inspection
                        ),
                    ),
                }
                if not replaying:
                    story_inspection.account_after_verdict(
                        run_dir, target_root, config or {}, harness_root,
                        state.story_id, artifact=declared_inspection,
                        attempt=attempt, verdict=verdict,
                        abandoned=abandoned, **accounting_facts,
                    )
                routed_slugs = story_inspection.routed_slugs(
                    run_dir, declared_inspection, attempt
                )
            # The artifacts an entry names come off the stage's declared
            # outputs in the loaded workflow, never a list written here.
            outputs = stage.get("outputs", [])
            target = verdict.get("retry_target")
            # What the verdict said about the guidance in force, computed once
            # for the branches below that read it. A failed verdict that
            # reports every entry met and places no blocking issue under one
            # is not a defective-guidance finding: its problems are new, so it
            # reaches the branches an ordinary failed verdict reaches, and the
            # run's events say so here, at this verification, so the route is
            # reconstructable from events.log and state.json.
            comparison = (
                compare_guidance_outcomes(state.guidance_in_force, verdict)
                if state.guidance_in_force
                else None
            )
            if (
                comparison is not None
                and verdict.get("status") == "failed"
                and comparison.matched
                and not comparison.unmet
                and not comparison.named
            ):
                append_event(
                    run_dir, guidance_met_unnamed_note(comparison), stage=name
                )
            if verdict.get("status") == "passed":
                if not replaying:
                    took = elapsed()
                    append_event(
                        run_dir,
                        "verification passed",
                        kind="verification-passed",
                        stage=name,
                        artifacts=outputs,
                        duration_seconds=took,
                        # The verifier's completion is this entry rather than a
                        # stage-completed one, so its operation — its own name,
                        # as every stage's is — travels here for the duration
                        # log; a re-run started no clock, so neither travels.
                        operation=name if took is not None else None,
                        verifier_outcome=verdict["status"],
                    )
                # This entry completes the verifier, so what is announced after
                # it — the clean-clone check — comes on top of the stages.
                _stage_clock_stopped()

                # The two blocks below are read in this order — correction
                # first, clean-clone second — and the order is story-067's,
                # reversing the one story-055 chose deliberately. What it buys
                # is one suite run instead of two: a pass that routes skips the
                # check here and meets it on the verification the pass returns
                # to, so a run taking a correction runs the whole suite in a
                # fresh clone once rather than on both sides of an edit that
                # changes only words. What it costs is that the correction is
                # performed on a tree not yet known clean-clone-good, so a
                # pre-existing clean-clone failure is discovered one stage
                # later than it used to be, with the pass already spent on it.
                #
                # That trade holds only while a correction changes prose and
                # never behaviour. If a pass is ever allowed to change what the
                # code does, the correction would be built on an unverified
                # tree and story-055's order — check first, then correct — has
                # to be restored rather than reasoned about again.
                #
                # A run that routes no pass reaches the check exactly where it
                # reached it before: the correction block falls through when
                # the findings are absent, when the declaration is absent, or
                # when the budget is spent.

                # A finding too small to fail the run has somewhere to go.
                # Read on a passing verdict, because a failed verdict already
                # routes and the correction travels in the retry guidance it
                # writes. Both names come off the one declaration, exactly as
                # clean_clone's do, so removing that key disables the whole
                # mechanism with no change here and the same verdict completes
                # the run as it did before this existed. The declaration, the
                # findings and where a pass would enter were all read above,
                # where the refusals this block would otherwise have made are
                # now made. A clean-clone re-run is past this block already:
                # the verdict it replays reached the check, so whatever this
                # block did with it — nothing, or a spent allowance recorded —
                # was done and is not done again.
                if correction_artifact and findings and not replaying:
                    routing = correction_routing
                    # The allowance and the number through the two readings the
                    # record of what a spent one abandons is decided by, so the
                    # decision that acts and the record of it cannot disagree.
                    budget = pass_budget(correction)
                    if pass_allowance_spent(correction, findings,
                                            state.correction_pass_count):
                        _correction_pass_recorded(run_dir, name, findings, budget)
                    else:
                        state.correction_pass_count += 1
                        # The verdict's repairable findings, if any, are
                        # deferred to the verification the pass returns to:
                        # carried verbatim on the record under their own key,
                        # so the returning verifier is handed them, and named
                        # in the event. That verification must answer each —
                        # ask for it again or decline it by name — and one it
                        # leaves unanswered sends it back once; a repair still
                        # unanswered after that is declined without a reason
                        # and filed, so a postponed repair is either fixed or
                        # filed and never silently counted as made.
                        # The two pass counts recorded here, beside the
                        # attempt, are what pass_record_is_live compares
                        # against the state, so the grant this record makes
                        # ends when another pass routes.
                        record = {
                            "pass": state.correction_pass_count,
                            "attempt": attempt,
                            "stage": routing.stage,
                            "findings": findings,
                            "correction_pass_count": state.correction_pass_count,
                            "repair_pass_count": state.repair_pass_count,
                            PASS_RECORD_ENTRY: state.resume_count,
                            PASS_RECORD_ROUTED_BY: state.verification_iterations,
                            "statement": correction_pass_statement(routing.stage),
                        }
                        if repair_artifact and repairable:
                            record[DEFERRED_REPAIRABLE_FINDINGS] = repairable
                        _write_text(
                            run_dir
                            / correction_pass_result_file(
                                correction_artifact, state.correction_pass_count
                            )
                        ,
                            json.dumps(record, indent=2) + "\n",
                        )
                        # The passing verdict that routed this wrote no
                        # guidance, so none is in force for the verification
                        # the pass runs back into. Cleared here for the same
                        # reason the clean-clone reroute clears it: a stale
                        # guidance read as in force would subject a
                        # verification to a check about an attempt it is not
                        # judging.
                        state.guidance_in_force = []
                        save_state(run_dir, state)
                        _correction_pass_routed(
                            run_dir,
                            name,
                            routing.stage,
                            findings,
                            state.correction_pass_count,
                            budget,
                            routed_slugs,
                            deferred=record.get(DEFERRED_REPAIRABLE_FINDINGS),
                        )
                        # The fixes this pass carries are its correctable
                        # findings' and not the repairs it defers: those stay
                        # unstarted until a repair pass carrying them is
                        # routed. Noted here and recorded as started once the
                        # entered stage passes the run ceiling check.
                        if declared_inspection:
                            note_fix_to_start(
                                run_dir, state, routing.stage,
                                artifact=declared_inspection, attempt=attempt,
                                findings=findings, pass_kind="correction")
                        # Nothing a retry spends is spent: retry_count is
                        # untouched, archive_attempt is not reached, and no
                        # retry-history entry is appended. The pass is not a
                        # retry, so it names no retry category and no retry
                        # destination; what the stage is told comes off the
                        # record just written. The clean-clone check below is
                        # not run for this verdict — it runs on the one the
                        # pass returns to.
                        routed_category, routed_stage = None, None
                        index = stage_names.index(routing.stage)
                        continue

                # The verdict passed where the verifier stood; run the suite
                # once more where the code ships, and put the outcome to the
                # outstanding failure below, since the declared suite may
                # still be red here. The artifact name comes off the loaded
                # workflow definition, so removing that declaration disables
                # the check with no change here.
                # Both names come off the one declaration: the result the
                # check writes and the stage a failure routes to. One key
                # still turns the whole check on, so removing the declaration
                # disables it with no change here.
                clean_clone = stage.get("clean_clone") or {}
                artifact = clean_clone.get("result")
                if skip_to == UNRUN_CLEAN_CLONE:
                    skip_to = None
                if artifact:
                    clean = clean_clone_check(
                        run_dir, target_root, config, artifact, stage_name=name
                    )
                    if not clean.ran:
                        record_unrun_check(
                            state, UNRUN_CLEAN_CLONE, name,
                            conditional_answer(conditional),
                        )
                        return _escalate(
                            run_dir,
                            state,
                            f"the clean-clone check could not run: {clean.reason}",
                            target_root=target_root,
                            harness_root=harness_root,
                            keeps_unrun_check=True,
                            duration_seconds=elapsed(),
                        )
                    if rerun is not None:
                        rerun = clear_unrun_check(run_dir, state)
                    if clean.exit_code != 0:
                        failures = _clean_clone_failures(clean.output_tail or "")
                        if state.retry_count >= rules["max_retries"]:
                            return _escalate(
                                run_dir,
                                state,
                                f"the clean-clone check failed and retries are "
                                f"exhausted: {failures}",
                                target_root=target_root,
                                harness_root=harness_root,
                                duration_seconds=elapsed(),
                                retry_decision="escalate",
                                retry_reason=(
                                    f"the retry ceiling of {rules['max_retries']} "
                                    f"was reached"
                                ),
                            )
                        # The same retry path a failed verification takes:
                        # archive above the increment, so the attempt number
                        # names the attempt that just ended.
                        destination = clean_clone["retry_stage"]
                        archive_attempt(
                            run_dir, archivable_artifacts(stages), state.retry_count + 1
                        )
                        entry = append_retry_record(
                            run_dir,
                            state.retry_count + 1,
                            destination,
                            verdict,
                            # On a re-run the stage's turn was taken before
                            # the stop, so what it wrote is the answer the
                            # stop recorded rather than a fresh snapshot.
                            conditional_answer(conditional),
                        )
                        # A retry routed with no guidance this attempt wrote
                        # leaves none in force, so the verification that
                        # follows is not subjected to the defective-guidance
                        # check. This is that path: a clean-clone failure
                        # follows a passing verdict, which writes no guidance
                        # at all. Taken off the same freshness-checked view
                        # the retry-history entry was built from rather than
                        # read back out of the run root, so a stale guidance
                        # can never be read as in force.
                        state.guidance_in_force = guidance_entries(
                            entry.get("guidance")
                        )
                        state.retry_count += 1
                        save_state(run_dir, state)
                        _clean_clone_failed(
                            run_dir,
                            stage,
                            artifact,
                            destination,
                            state.retry_count,
                            rules["max_retries"],
                            clean.duration_seconds,
                        )
                        # A clean-clone failure carries no category: nothing
                        # chose it, the declaration names the route outright.
                        routed_category, routed_stage = None, destination
                        index = stage_names.index(destination)
                        continue
                    _clean_clone_passed(
                        run_dir, name, artifact, clean.duration_seconds
                    )
                    if state.unshadowed_suite_failure:
                        # A check that ran and exited zero is put to the same
                        # rule a green declared run is put to, on the same
                        # terms: it supersedes the outstanding failure only
                        # where its recorded scope is no narrower than the
                        # failure's, decided by suite_run_shadows over the
                        # recorded scopes and never by recency. A check that
                        # did not run escalated above and clears nothing.
                        # Without this a run resumed past the declaring stage
                        # could pass every check and still be refused at the
                        # end of the workflow, because the declared-run block
                        # is the only other place the field is cleared and a
                        # resume entering here never reaches it. Decided here,
                        # where the exit code is read, rather than inside
                        # clean_clone_check — mirroring the declared run, whose
                        # check does not touch the field either.
                        outstanding = state.unshadowed_suite_failure
                        if suite_run_shadows(
                            clean.scope, outstanding.get("scope", [])
                        ):
                            state.unshadowed_suite_failure = {}
                            # Saved at the decision, so a crash between here
                            # and the run's end cannot leave a failure recorded
                            # that a shadowing pass has superseded.
                            save_state(run_dir, state)
                            append_event(
                                run_dir,
                                suite_failure_shadowed_by_clean_clone_note(
                                    outstanding
                                ),
                                kind="note",
                                stage=name,
                            )
                        else:
                            # The same carry-forward the declared block
                            # appends: the failure stands, pointed at by its
                            # own retained pair, for the end-of-run refusal.
                            append_event(
                                run_dir,
                                suite_failure_carried_forward_note(outstanding),
                                kind="note",
                                stage=name,
                            )

                # A finding about the story's own change whose fix is not to
                # the words alone has somewhere to go, and it goes there only
                # once the tree is known clean-clone-good. This block sits
                # below the clean-clone check deliberately, where the
                # correction block sits above it: a repair may change
                # behaviour, so it is built on a verified tree and the
                # verification it returns to runs the check again on the
                # repaired one. A verdict whose clean-clone check failed has
                # already taken the retry route above and never reaches here.
                # Both names come off the declaration, so removing the key
                # disables the whole mechanism with no change here. Whether a
                # clean-clone check ran on this verdict is read off the
                # clean_clone declaration above and recorded on the pass
                # record, so the statement the entered stage reads says the
                # check passed only where it did; the block does not gate on
                # that declaration, because a workflow declaring no check has
                # no check to wait for.
                if repair_artifact and repairable:
                    routing = repair_destination(repairable, routes, stage_names)
                    if routing.unknown:
                        # Above the budget comparison, for the reason the
                        # correction block's escalation is: a finding naming a
                        # category the workflow does not define is a bug in
                        # what the verifier produced. Through _escalate, so
                        # retry_count is untouched, and above archive_attempt,
                        # so no attempts/attempt-N/ is written.
                        named = ", ".join(f"'{one}'" for one in routing.unknown)
                        return _escalate(
                            run_dir,
                            state,
                            f"a repairable finding named {named}, which is "
                            f"not a retry category {workflow['name']} defines; "
                            f"it defines: {declared}",
                            target_root=target_root,
                            harness_root=harness_root,
                            duration_seconds=elapsed(),
                            verifier_outcome=verdict.get("status"),
                            retry_decision="escalate",
                            retry_reason=(
                                f"a repairable finding named the unknown "
                                f"category {named}"
                            ),
                        )
                    # Through the same two readings the correction block above
                    # branches on and the record of an abandonment is decided
                    # by, so all three agree about what a spent allowance is.
                    repair_budget = pass_budget(repair)
                    spent = pass_allowance_spent(repair, repairable,
                                                 state.repair_pass_count)
                    # A pass carrying an accepted decision resting on the
                    # story's own code has its checkpoint taken here — after
                    # the clean-clone check on this verdict and before the pass
                    # record is written, so the record can name it — and a
                    # checkpoint git cannot make refuses that decision while
                    # the rest of the pass routes. A pass carrying no such
                    # decision makes no commit and is routed exactly as before.
                    story_code_entry = None
                    if not spent:
                        routing, story_code_entry = checkpoint_story_code(
                            run_dir, target_root, name, state, routing,
                            stage_names, resolved_base, declared_inspection,
                            attempt, routed_named,
                        )
                    if spent:
                        _repair_pass_recorded(
                            run_dir, name, repairable, repair_budget
                        )
                        # And the accounting is amended here, where the
                        # allowance was met, rather than from a prediction made
                        # above the clean-clone check: a verdict whose check
                        # failed took the retry route above and never arrives,
                        # so nothing is recorded as abandoned by a pass the run
                        # did not reach. The accounting for this attempt was
                        # written above with these findings read as acted on —
                        # the verdict named them for a pass — so the rule is
                        # applied again to the same verdict with the same facts
                        # and the abandonment added: each moves from acted on to
                        # left for the run's completion, carrying the allowance
                        # that ran out as its ground, and the filing at
                        # completion sends it on. A finding the checking stage
                        # raised itself is left on the same terms and filed
                        # from its classification. The record of fixes not
                        # started is carried forward by this application, not
                        # reset: a key now left is dropped from it, and every
                        # other key it holds stays unstarted. A verdict naming
                        # no finding for the pass abandons nothing and amends
                        # nothing.
                        if declared_inspection:
                            left = abandoned_routed_slugs(
                                stage, verdict, state, routed_named,
                                kind="repair_pass", include_own=True,
                            )
                            if left:
                                story_inspection.account_after_verdict(
                                    run_dir, target_root, config or {},
                                    harness_root, state.story_id,
                                    artifact=declared_inspection,
                                    attempt=attempt, verdict=verdict,
                                    abandoned={**abandoned, **left},
                                    **accounting_facts,
                                )
                    elif routing.resolved:
                        state.repair_pass_count += 1
                        clean_clone_checked = bool(artifact)
                        carrying_decisions = [
                            finding for finding in routing.resolved
                            if decision_of(finding) is not None
                        ]
                        record = {
                            "pass": state.repair_pass_count,
                            "attempt": attempt,
                            "stage": routing.stage,
                            "findings": routing.resolved,
                            "correction_pass_count": state.correction_pass_count,
                            "repair_pass_count": state.repair_pass_count,
                            PASS_RECORD_ENTRY: state.resume_count,
                            PASS_RECORD_ROUTED_BY: state.verification_iterations,
                            CLEAN_CLONE_CHECKED: clean_clone_checked,
                            "statement": repair_pass_statement(
                                routing.stage,
                                clean_clone_checked=clean_clone_checked,
                                decided=bool(carrying_decisions),
                                story_code=story_code_entry is not None,
                            ),
                        }
                        if story_code_entry is not None:
                            record[STORY_CODE] = story_code_entry
                        _write_text(
                            run_dir
                            / repair_pass_result_file(
                                repair_artifact, state.repair_pass_count
                            )
                        ,
                            json.dumps(record, indent=2) + "\n",
                        )
                        # Cleared for the reason the correction block clears
                        # it: the passing verdict that routed this wrote no
                        # guidance, so none is in force for the verification
                        # the pass runs back into.
                        state.guidance_in_force = []
                        save_state(run_dir, state)
                        # The findings the pass carries: the verdict's, less
                        # any a checkpoint that could not be made refused.
                        _repair_pass_routed(
                            run_dir,
                            name,
                            routing.stage,
                            repairable
                            if len(routing.resolved) == len(repairable)
                            else routing.resolved,
                            state.repair_pass_count,
                            repair_budget,
                            routed_slugs,
                            clean_clone_checked=clean_clone_checked,
                        )
                        # Each decision the pass carries is recorded here, where
                        # the pass carrying it is routed and nowhere else: a
                        # spent allowance above, a refusal before the pass and
                        # a correction pass's deferral each record nothing, and
                        # a run resumed inside this pass re-enters at the saved
                        # stage without routing again, so it records nothing
                        # twice. The verification the pass returns to is handed
                        # the decision in the record just written. A decision
                        # resting on the story's own code is not recorded here:
                        # it is recorded only once its repair has been compared
                        # against the checkpoint and stood.
                        for finding in carrying_decisions:
                            if story_code_mark(decision_of(finding)) is None:
                                _decision_recorded(run_dir, name, finding)
                        # The fixes this pass carries, noted here and recorded
                        # as started once the stage it enters passes the run
                        # ceiling check — not before, so a pass the ceiling
                        # stops leaves its fixes unstarted.
                        if declared_inspection:
                            note_fix_to_start(
                                run_dir, state, routing.stage,
                                artifact=declared_inspection, attempt=attempt,
                                findings=routing.resolved, pass_kind="repair")
                        # Nothing a retry spends is spent: retry_count is
                        # untouched, archive_attempt is not reached, and no
                        # retry-history entry is appended. The pass names no
                        # retry category and no retry destination; what each
                        # stage is told comes off the record just written.
                        routed_category, routed_stage = None, None
                        index = stage_names.index(routing.stage)
                        continue
            elif verdict.get("retry_recommended") and not target:
                # Above the ceiling comparison deliberately: a verdict that
                # cannot be routed is a bug in what the verifier produced, and
                # that is the reason a developer should read, not the budget.
                # Through _escalate, so retry_count is untouched, and above
                # archive_attempt, so no attempts/attempt-N/ is written — the
                # artifacts at the run root already describe the attempt that
                # failed, and nothing is being superseded.
                return _escalate(
                    run_dir,
                    state,
                    f"the verifier recommended a retry without naming a "
                    f"retry_target, so there is no category to route it on; "
                    f"{workflow['name']} defines: {declared}",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason="the recommended retry named no retry_target",
                )
            elif verdict.get("retry_recommended") and target not in routes:
                return _escalate(
                    run_dir,
                    state,
                    f"the verifier recommended a retry to '{target}', which is "
                    f"not a retry category {workflow['name']} defines; it "
                    f"defines: {declared}",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason=(
                        f"the recommended retry named the unknown retry_target "
                        f"'{target}'"
                    ),
                    retry_category=target,
                )
            elif comparison is not None and not comparison.matched:
                # Placed after the two escalations for an unroutable
                # recommended retry, so how one of those is reported is
                # unchanged, and before the unfinishable_by_retry branch,
                # deliberately: a fast exit paired with guidance that still
                # sanctions partial results is worse than what came before it,
                # because the verifier then escalates confidently on runs that
                # were only stalling because it misdirected them. Misdirection
                # is ruled out first.
                #
                # There is no default and no assumption about what silence
                # meant — the same strictness retry_target is held to. Through
                # _escalate, so retry_count is untouched, and above
                # archive_attempt, so no attempts/attempt-N/ is written.
                reason = guidance_mismatch_reason(comparison, verdict)
                return _escalate(
                    run_dir,
                    state,
                    reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason=reason,
                )
            elif (
                comparison is not None
                and not comparison.unmet
                and comparison.named
            ):
                # Every entry of the guidance in force was accounted for and
                # none was reported unmet, the verdict failed the work anyway,
                # and at least one blocking issue falls under an entry of the
                # guidance in force — an entry the same verdict reports met.
                # That is a failure of what the guidance covered, so the
                # guidance sanctioned the outcome being failed, which indicts
                # the guidance rather than the stage. Only that case is taken
                # here: a verdict whose blocking issues fall under no entry
                # has problems the guidance never named, was noted above, and
                # falls through to the branches an ordinary failed verdict
                # reaches — unfinishable_by_retry, the retry below the
                # ceiling, and the escalations after it. Which entry an issue
                # falls under is decided by string equality in
                # compare_guidance_outcomes and nowhere else.
                #
                # A defective-guidance finding spends no retry budget: the
                # verifier runs again in place on the self-route budget its
                # own stage already declares, told which entries its blocking
                # issues fall under and every entry in force. Routed through
                # the existing self_route decision rather than a new path, so
                # when the budget is already spent the run escalates with the
                # reason self_route already returns — escalation is the
                # fallback without a second escalation path being written for
                # it.
                fallen_under = list(comparison.named)
                reason = (
                    f"the retry guidance in force was met in full and the "
                    f"verifier failed the work anyway on blocking issues it "
                    f"placed under entries it reports met, so the guidance "
                    f"sanctioned the outcome it failed; the entries the "
                    f"blocking issues fall under: {'; '.join(fallen_under)}"
                )
                decision = self_route(
                    run_dir,
                    state,
                    stage,
                    failure=DEFECTIVE_RETRY_GUIDANCE,
                    reason=reason,
                    # The artifacts the contradiction is between, named off
                    # the stage's own declarations rather than written here.
                    artifacts=sorted(conditional + required),
                    attempt=attempt,
                    entries=list(state.guidance_in_force),
                    named=fallen_under,
                )
                if decision.taken:
                    self_routed = True
                    continue
                return _escalate(
                    run_dir,
                    state,
                    decision.reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason=decision.reason,
                )
            elif verdict.get("unfinishable_by_retry"):
                # The verifier's judgement that retrying cannot finish this,
                # read on the first sighting and above the ceiling comparison
                # deliberately: a verdict saying no number of retries closes
                # the gap must not be weighed against how much budget is left,
                # or the run spends a budget the verifier has just said cannot
                # cover the work. Through _escalate, so retry_count is
                # untouched and the budget is left unspent, and above
                # archive_attempt, so no attempts/attempt-N/ is written — the
                # artifacts at the run root already describe the attempt that
                # just ended, and nothing is being superseded. That is the same
                # shape as the two escalations above, for the same reasons.
                #
                # The recorded reason is the verifier's own text, so the
                # escalation summary and the history entry carry the judgement
                # rather than a coordinator paraphrase of it. The one exception
                # is a verdict that also recommends a retry: it says both that
                # retrying is the answer and that retrying cannot finish, and
                # neither half is silently preferred — the reason names the
                # contradiction and still carries the text.
                judgement = verdict["unfinishable_by_retry"]
                if verdict.get("retry_recommended"):
                    reason = (
                        f"the verifier's verdict contradicts itself: it "
                        f"recommended a retry and also reported that retrying "
                        f"cannot finish this work: {judgement}"
                    )
                else:
                    reason = judgement
                # The stage the verifier says the work picks up at once the
                # blocker is cleared. One the loaded workflow defines is
                # recorded on the state, which the save _escalate makes
                # carries, and said in events.log, so a resume given no stage
                # enters there. A name the workflow does not define is recorded
                # nowhere and named in the reason as ignored; with no name the
                # reason is the verifier's text exactly as before.
                named = verdict.get(RESUME_STAGE_FIELD)
                if isinstance(named, str) and named in stage_names:
                    state.recorded_resume_stage = named
                    append_event(
                        run_dir,
                        f"the verifier named {named} as the stage a resume "
                        f"should enter once the blocker is cleared; recorded, "
                        f"so a resume given no --stage enters {named}",
                        stage=name,
                    )
                elif named not in (None, ""):
                    reason += (
                        f"; the verdict named {named!r} as the stage a resume "
                        f"should enter, which the loaded workflow does not "
                        f"define, so it was ignored and the run resumes where "
                        f"it stopped"
                    )
                return _escalate(
                    run_dir,
                    state,
                    reason,
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason=reason,
                )
            elif verdict.get("retry_recommended") and state.retry_count < rules["max_retries"]:
                # Archive before the retry begins, while the root artifacts
                # still describe the attempt that just failed. The attempt
                # number is the one the rendered prompts already use, so
                # prompt-implementer-attempt-1.md and attempts/attempt-1/
                # describe one attempt.
                archive_attempt(
                    run_dir, archivable_artifacts(stages), state.retry_count + 1
                )
                # The backward-looking record of the attempt that just failed,
                # appended on the path that actually reroutes and on neither
                # escalation path, which take no retry. Above the increment for
                # the same reason the archive is: state.retry_count + 1 names
                # the attempt that ended, matching attempts/attempt-N/.
                destination = routes[target]["stage"]
                entry = append_retry_record(
                    run_dir,
                    state.retry_count + 1,
                    destination,
                    verdict,
                    conditional_answer(conditional),
                )
                # The guidance directing the attempt about to begin, recorded
                # on the state so the check on the next verdict reads a
                # routing input reconstructable from state.json and events.log
                # alone. Built from the same freshness-checked view the
                # retry-history entry was, so an attempt that wrote no
                # guidance clears it rather than inheriting the run root's.
                state.guidance_in_force = guidance_entries(entry.get("guidance"))
                state.retry_count += 1
                save_state(run_dir, state)
                append_event(
                    run_dir,
                    f"verification failed; retry {state.retry_count} of "
                    f"{rules['max_retries']} rerouted to {destination} "
                    f"for {target}"
                    + routed_among(verdict.get("blocking_issues") or [],
                                   routed_slugs),
                    kind="verification-failed",
                    stage=name,
                    artifacts=outputs,
                    duration_seconds=elapsed(),
                    # As on the passing entry: the verifier's own name, so a
                    # failed verification is an observation of the stage too,
                    # and neither where a re-run started no clock.
                    operation=name if elapsed() is not None else None,
                    verifier_outcome=verdict.get("status"),
                    retry_decision="retry",
                    retry_reason=(
                        "the verifier recommended a retry and the retry ceiling "
                        "was not reached"
                    ),
                    retry_category=target,
                    retry_stage=destination,
                )
                _stage_clock_stopped()
                # The retry carries every fix this verdict named, recorded as
                # started in the accounting of the attempt that just ended
                # once the stage it enters passes the run ceiling check.
                if declared_inspection:
                    note_fix_to_start(
                        run_dir, state, destination,
                        artifact=declared_inspection, attempt=attempt,
                        findings=story_inspection.verdict_entries(verdict))
                routed_category, routed_stage = target, destination
                index = stage_names.index(destination)
                continue
            elif verdict.get("retry_recommended"):
                return _escalate(
                    run_dir,
                    state,
                    "verification failed and retries are exhausted",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason=f"the retry ceiling of {rules['max_retries']} was reached",
                )
            else:
                return _escalate(
                    run_dir,
                    state,
                    "verification failed and the verifier did not recommend a retry",
                    target_root=target_root,
                    harness_root=harness_root,
                    duration_seconds=elapsed(),
                    verifier_outcome=verdict.get("status"),
                    retry_decision="escalate",
                    retry_reason="the verifier did not recommend a retry",
                )
        else:
            append_event(
                run_dir,
                f"{name} stage completed",
                kind="stage-completed",
                stage=name,
                artifacts=stage.get("outputs", []),
                duration_seconds=elapsed(),
                # A stage's operation is its own name, which is what the
                # duration log records the stage's observation under. A re-run
                # started no clock, so its completion carries neither: it is no
                # observation of the stage's time.
                operation=name if stage_started_at is not None else None,
            )
            _stage_clock_stopped()

        index += 1

    # The loop can end on a re-run's first iteration, on the last stage, and
    # a run that completes carries no record of a check that could not run.
    if rerun is not None:
        rerun = clear_unrun_check(run_dir, state)

    if state.unshadowed_suite_failure:
        # A run must not reach completion carrying a declared suite failure
        # nothing has superseded. The suite-run block records a failure and
        # advances — it attributes nothing and refuses nothing — and the
        # clean-clone block above clears the failure where its check ran and
        # exited zero at a scope no narrower than the failure's. So what
        # arrives here with one outstanding is a run whose verifying stage
        # declares no clean-clone check, or whose check did not run, or whose
        # check passed at a scope narrower than the failure's. This refusal is
        # what stops such a run completing, escalating naming the failure
        # that still stands. It costs no suite run: the verdict is read off
        # state.json. The record and output the reason names are where they
        # stand now, on a resumed run too: the resume repoints the record to
        # follow the pair it moved, so the reason is composed from current
        # paths rather than from the ones the failure was first recorded
        # under.
        outstanding = state.unshadowed_suite_failure
        return _escalate(
            run_dir,
            state,
            (
                f"the workflow ended with a suite failure still outstanding: the "
                f"suite the coordinator ran after {outstanding.get('stage')} "
                f"exited {outstanding.get('exit_code')} and no later run shadowed "
                f"it; its record is {outstanding.get('result_path')} and its "
                f"output is {outstanding.get('output_path')}"
            ),
            target_root=target_root,
            harness_root=harness_root,
            duration_seconds=elapsed(),
        )

    return _complete(
        run_dir, state, reading.parsed, target_root,
        config=config, harness_root=harness_root, stages=stages,
    )
