"""The one approval of a plan, asked when planning ends and again when it is run.

A plan is approved by a person at a terminal choosing from a numbered menu,
and until this module that choice was offered in one place: at the end of
`l5-plan`, once. A developer who pressed Enter there out of habit rejected the
plan, and nothing could approve it afterwards — running the story refused it
for the mandate it did not carry, and the only way back was a second planning
session rebuilding a plan the developer had already read and accepted.

So the approval has two places now, and everything they share lives here so
that it is written once: the menu's choices, each with the number that answers
it and the words it is shown with; the short screen above the menu, which
names each plan, how many gaps it leaves and whether approving discards a
mandate block nobody committed; the full view the first choice opens in the
developer's pager, which holds each plan whole; the loop that shows the screen
and the menu again after reading; and the
wrappers that say what stamping, recording the approval, recording the brief
key, validating, committing, pushing and publishing did. The acts beneath the
wrappers are the modules that already did them — `plan_mandate`, `brief_key`,
`plan_validation`, `plan_commit` and `item_update` — called as they are. A plan
planned from typed request text carries no key of its own, so at both places,
once it has passed every plan-time check and before it is committed, it files
a brief for itself through `own_brief.link`, which records the key that brief
landed under through `record_keys` below; where the tracker cannot be reached
then, `own_brief.complete` tries again when l5-run's run of the story ends
completed, and publishes through `publish` with the status ready to merge. The
order the acts run in is composed once per entry point, because only the
run-time approval stands a worktree on a branch first: `l5-plan`'s `report`
composes planning's order, and `approve_waiting_plan` below composes the run's.

**The planning record and the planning lock.** Right after creating its
worktree, `l5-plan` writes a record of the workflow the session is rendered
against, the brief key it was given and who started the session, and takes an
exclusive lock it holds until it exits. Both live in that worktree's own git
directory, which is never part of a working tree and goes when the worktree is
removed. The record is what lets a later approval check the plan on the terms
it was planned under; the lock is what keeps a run from offering a plan whose
session is still open, and two runs from approving one plan at the same
moment. Who started the session, and from which source, is written into the
conferring record wherever a plan is approved, because the planning record
goes with its worktree and the conferring record is committed.

**Finding a plan waiting for approval** asks only local questions. One reading
of what is waiting in a tree — the uncommitted story artifacts it holds, by the
id each carries — is made of every worktree planning created, and the status
listing makes the same reading. A plan is found by the id it carries, in
whichever planning worktree holds it, and is offered only when that is the id
the worktree holds: the id the planning record names as claimed, or, where the
record names none, the id the worktree's path was derived for. A plan carrying
another id, and one id held in more than one worktree, are refused before
anything is asked. A story with no plan waiting costs nothing extra, and a run
takes the path it always took.

**A claim on the id a plan carries.** Where a session wrote no artifact
carrying the id planning reserved, planning claims the id the first artifact
carries before anything is asked, records it in the planning record, and only
then gives the reserved id back, so the plan can later be approved without
taking over an id another planning session holds. `hold_carried_id` is that
claim.

**The sentence naming the command that offers a plan** is composed once, by
`offer_sentence`, and printed by both places for every outcome that leaves a
plan uncommitted; `offer_lines` adds what the outcome left that would stop that
command from asking.

**A session that ended with a draft and no story.** The planning record also
names the Claude Code session the interview runs under and, where the session
was planned with --base, that base, and the planner writes its draft to the one
file `draft_path` derives from the worktree, which `exclude_draft` keeps out of
git. When a session ends with that draft and no story, `l5-plan` asks the
question `DRAFT_QUESTION` declares — go back, keep the draft and leave, or
discard it — through the approval menu's reader; nothing chosen keeps.
`kept_session` is the one reading of a planning worktree holding a story whose
plan is not written, shared by `l5-plan --resume`, the guard on planning a
brief again (through `kept_sessions`) and `l5-run`, which refuses such a story
in `approve_waiting_plan` because it is still being planned. Every line naming
the way back takes it from `go_back_sentence`, and a line printed by a later
process builds it from the base the kept session's record names, never from
that process's own. The run-time approval deletes a draft left beside the plan
it offers, through the same `remove_draft` planning uses, before its menu.

**The publish and the planning move.** An approved plan is published onto the
item its committed artifact names, at either place, through one `publish`
called the same way — the item of the brief it was planned from, or of the
brief it filed for itself — which asks two questions: the document, shortened
and linked where the whole would not fit, and then, whatever that answered,
the status, through the coordinator's own status move. The document question
is composed once, in `publish_copy`, which `l5-reconcile --apply` asks too for
an item that lacks its story's copy. Where an approval's push did not land or
could not be confirmed nothing is published, and `say_held_back` says, at
either place, which items were left as they were and how the board catches up.
A session planned from
a brief moves that brief's item to planning just before it opens, through the
coordinator's own status move; a session planned from typed text has no item
until its plan is approved, and so is moved nowhere then.

**The menu still needs a person.** A stream that is not a terminal is never
shown the menu and never read, an empty answer or one naming no choice on
offer asks again, the end of input rejects, reading the full plan approves
nothing, and no default, flag or environment value approves: only an
approving number typed at a terminal does. A run with no terminal refuses a
waiting plan, as it refused it before, and says where the plan is and how to
approve it.

Everything a developer reads is printed here, prefixed with the name of the
process asking, so the two places word each act identically. Refusals go
through the coordinator's shared refusal, as every other refusal does.
"""
from __future__ import annotations

import json
import pydoc
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterator, Sequence, TextIO

import brief_key as brief_key_field
import exclusive_lock
import git_process
import git_remote
import git_words
import harness_config
import item_update
import launching
import own_brief
import plan_commit
import plan_mandate
import plan_run_offer
import plan_validation
import requester
import schema_validator
import story_coordinator
import story_ids
import worktrees

#: What an approval interrupted by the developer exits with, at either place.
#: A shell reports a process killed by SIGINT as 128 + the signal, so this is
#: the status a developer's own terminal shows either way; what naming it once
#: buys is that each script *exits* with it rather than dying by the signal, so
#: a caller reading the return code of the process — a test, a script, anything
#: that is not a shell — is told the same thing the shell is told. Defined here
#: and nowhere else, so `l5-plan` and `l5-run` cannot come to disagree.
INTERRUPTED_EXIT_CODE = 130

#: The planning record's file name inside the planning worktree's git
#: directory, and the schema it is read against.
PLANNING_RECORD = "l5-planning-record.json"
PLANNING_RECORD_SCHEMA = "planning-record"

#: The planning lock's file name, beside the record.
PLANNING_LOCK = "l5-planning.lock"

#: The fixed opening of the advice a run-time refusal gives for a plan
#: carrying an id other than the one its planning worktree holds, where that
#: worktree holds no plan under its held id: the advice goes on to name the
#: held id, to say to give the plan that id, and to name the command that then
#: offers it. Worded once here, so the advice is composed from it and a test
#: can find it, or find it absent, without spelling it again. It is not given
#: where the worktree already holds a plan carrying its held id, because
#: renaming onto that plan's file would overwrite a plan nothing has
#: committed, and running the held id offers both already.
RENAME_ADVICE = (
    "A plan is offered only under the id its planning worktree holds; rename "
    "the plan to"
)


# --------------------------------------------------------------------------
# The menu, the short screen and the full view
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Choice:
    """One choice on the approval menu: the number that answers it and the
    words it is shown with."""

    number: str
    words: str


#: The approval menu, declared once, in the order it is shown. Each place that
#: asks names the choices it offers from these, and a choice a place does not
#: offer is left out together with its number, so a number answers the same
#: choice wherever the menu is shown: 3 always approves and runs, and 2 never
#: runs anything.
READ = Choice("1", "read the full plan")
APPROVE_AND_EXIT = Choice("2", "approve and exit")
APPROVE_AND_RUN = Choice("3", "approve and run")
REJECT = Choice("4", "reject")
MENU = (READ, APPROVE_AND_EXIT, APPROVE_AND_RUN, REJECT)

#: What the end of planning offers a session that wrote one plan.
PLANNING_MENU = MENU

#: What the end of planning offers a session that wrote more than one plan:
#: approving and running is left out, because there is no order to run several
#: plans in.
PLANNING_MENU_FOR_SEVERAL = (READ, APPROVE_AND_EXIT, REJECT)

#: What `l5-run` offers for a plan waiting for approval, where approving
#: already starts the run, so approving and exiting is left out.
RUN_TIME_MENU = (READ, APPROVE_AND_RUN, REJECT)

#: The choices that approve. Nothing else does: not an empty answer, not the
#: end of input, not a number a place does not offer.
APPROVING = (APPROVE_AND_EXIT, APPROVE_AND_RUN)

#: The question asked when a planning session ends having written a draft and
#: no story, declared beside the menu and read through the menu's reader. Only
#: the discard choice removes anything; choosing nothing — the end of input, an
#: interrupt, no terminal to ask at — keeps the draft, as keeping does.
GO_BACK = Choice("1", "go back to the session")
KEEP_DRAFT = Choice("2", "keep the draft and leave")
DISCARD_DRAFT = Choice("3", "discard the draft")
DRAFT_QUESTION = (GO_BACK, KEEP_DRAFT, DISCARD_DRAFT)

#: The draft's name inside the planning worktree, declared once. The planner
#: writes the whole of its current draft there each time it presents one; it
#: sits at the worktree's top, outside the stories directory, so what a session
#: wrote as a story is still decided by what appeared there alone.
DRAFT = "l5-planning-draft.md"


@dataclass(frozen=True)
class Plan:
    """One artifact as the approval reads it.

    Every field comes from one reading of the artifact through the
    coordinator's own reader, so the short screen, the full view, the
    session-written-block check, the titles the printed commands name stories
    by and the brief key a publish uses are all answers about the same text.
    `text` is the artifact as that reading found it, which is what the full
    view shows, so no artifact is read a second time to show it. An artifact
    that does not parse answers with empty fields and `readable` false, and is
    named by its id alone; one whose gaps cannot be read answers with
    `gaps_readable` false. The fault either carries is the validation's to
    report. `carries_own_brief` is whether the artifact carries the own_brief
    block a plan planned from typed text files a brief for itself from.
    """

    path: Path
    title: str
    gaps: tuple[str, ...]
    carries_a_mandate: bool
    brief_key: str
    workflow: str
    brief_label: str = ""
    text: str = ""
    readable: bool = True
    gaps_readable: bool = True
    carries_own_brief: bool = False

    @property
    def story_id(self) -> str:
        return self.path.stem

    @property
    def name(self) -> str:
        """The story as every line names it: its brief first, its number after."""
        return brief_key_field.story_name(self.story_id, self.brief_key, self.brief_label)


def plan_of(path: Path, text: str, parsed: dict | None) -> Plan:
    """Everything the approval shows about one artifact, from one reading of it.

    `parsed` is the coordinator's reading of `text`, which the caller has
    already made — `l5-plan` reads each artifact once and serves every reader
    from that reading, and `read_plans` below makes the same reading for the
    run-time approval — so nothing here reads a story a second way.
    """
    inner = (parsed or {}).get("story")
    declared = inner.get("workflow") if isinstance(inner, dict) else None
    gaps = story_coordinator.gaps_left(parsed, strict=True)
    return Plan(
        path=path,
        title=story_coordinator.story_title(parsed),
        gaps=tuple(gaps or ()),
        carries_a_mandate=plan_mandate.carries_a_mandate(text),
        brief_key=brief_key_field.key_of(parsed),
        workflow=declared if isinstance(declared, str) else "",
        brief_label=brief_key_field.label_of(parsed),
        text=text,
        readable=isinstance(parsed, dict),
        gaps_readable=gaps is not None,
        carries_own_brief=own_brief.block_of(parsed) is not None,
    )


def read_plans(artifacts: Sequence[Path]) -> list[Plan]:
    """Read each artifact once, through the coordinator's own reader."""
    plans = []
    for path in artifacts:
        text = path.read_text(encoding="utf-8")
        plans.append(plan_of(path, text, story_coordinator.read_story(text).parsed))
    return plans


def gaps_said(plan: Plan) -> str:
    """What the short screen says about the gaps a plan leaves.

    How many there are, none included, or — in place of a count — that the
    artifact could not be read as a story, or that its gaps could not be read.
    The checks after an approval refuse either, as they always did; this only
    keeps the screen from stating a count nothing established.
    """
    if not plan.readable:
        return (
            "could not be read as a story, so how many gaps it leaves is not "
            "known; the checks after approval say why"
        )
    if not plan.gaps_readable:
        return (
            "leaves gaps that could not be read, so how many is not known; the "
            "checks after approval say why"
        )
    count = len(plan.gaps)
    return f"leaves {count} gap{'' if count == 1 else 's'}"


def show(
    process: str,
    plans: Sequence[Plan],
    offered: Sequence[Choice] = PLANNING_MENU,
) -> None:
    """Print the short screen and the menu beneath it.

    For each artifact: its name — the brief it was planned from first and its
    story number in parentheses, or the number alone — and title, how many
    gaps it leaves or that they could not be read, and — only where it carries
    a mandate block nothing committed — that approving discards that block.
    Nothing else: the description, each gap's text and where the plan is are
    the full view's, which the first choice opens. Beneath them, each choice
    on `offered` by its number and words.
    """
    for plan in plans:
        print(f"{process}: {plan.name}" + (f": {plan.title}" if plan.title else ""))
        print(f"{process}:   {gaps_said(plan)}")
        if plan.carries_a_mandate:
            print(
                f"{process}:   carries a {plan_mandate.MANDATE_KEY} block that was "
                f"never committed — one the session wrote, or one an earlier "
                f"approval stamped before something stopped the plan's commit — and "
                f"approving discards it and stamps the mandate this approval "
                f"records."
            )
    for choice in offered:
        print(f"{process}:   {choice.number}  {choice.words}")


def _listed(numbers: Sequence[str]) -> str:
    if len(numbers) < 2:
        return "".join(numbers)
    return f"{', '.join(numbers[:-1])} or {numbers[-1]}"


def question(process: str, offered: Sequence[Choice] = PLANNING_MENU) -> str:
    """The prompt beneath the menu, naming every way it can be answered."""
    return (
        f"{process}: choose {_listed([choice.number for choice in offered])}; "
        f"an empty answer, or one naming no choice here, asks again, and the end "
        f"of input rejects: "
    )


def full_view(
    plans: Sequence[Plan],
    details: dict[Path, Sequence[str]] | None = None,
    placement: Sequence[str] = (),
) -> str:
    """The whole of every plan, as the first choice shows it.

    Each plan's text whole, from the reading made when the session ended,
    then where the plan is and whatever `details` adds about it; after every
    plan, `placement` — where the plan will go and what it will be checked
    against, which only the run-time approval has to say.
    """
    blocks = []
    for plan in plans:
        heading = plan.name + (f": {plan.title}" if plan.title else "")
        lines = [f"===== {heading} =====", plan.text.rstrip("\n"), ""]
        lines.append(f"{plan.name} is at {plan.path}")
        for line in (details or {}).get(plan.path, ()):
            lines.append(f"{plan.name} {line}")
        blocks.append("\n".join(lines))
    if placement:
        blocks.append("\n".join(f"Approving: {line}" for line in placement))
    return "\n\n".join(blocks) + "\n"


def read_full_plan(
    process: str,
    plans: Sequence[Plan],
    details: dict[Path, Sequence[str]] | None = None,
    placement: Sequence[str] = (),
    page=None,
) -> None:
    """Show the full view, after a line naming each plan's file.

    It opens through the standard library's pager — the developer's MANPAGER
    or PAGER, otherwise a pager it finds — which prints the text whole where
    stdin or stdout is not a terminal, waits for the pager to exit, and leaves
    an interrupt pressed meanwhile to the pager. The line naming each file is
    printed first, so a pager that cannot start still leaves a path to open.
    `page` is the pager unless a caller names another.
    """
    for plan in plans:
        print(f"{process}: the full plan of {plan.name} is {plan.path}", flush=True)
    (pydoc.pager if page is None else page)(full_view(plans, details, placement))
    sys.stdout.flush()


def approve(
    process: str,
    plans: Sequence[Plan],
    *,
    offered: Sequence[Choice] = PLANNING_MENU,
    details: dict[Path, Sequence[str]] | None = None,
    placement: Sequence[str] = (),
    stream: TextIO | None = None,
    page=None,
) -> Choice:
    """Show the short screen and the menu, and return the choice made.

    Reading the full plan shows the full view and then the short screen and
    the same menu again, so reading never approves or rejects anything. The
    end of input answers `REJECT`, and so does a stream that is not a terminal,
    which is never shown the menu and never read. The reading of each answer is
    `plan_mandate.menu_choice`'s: an empty answer, or one naming no choice on
    `offered`, asks again. `stream` is the standard input unless a caller names
    another; `page` is passed to `read_full_plan`.
    """
    stream = sys.stdin if stream is None else stream
    if not plan_run_offer.can_prompt(stream):
        return REJECT
    answers = {choice.number: choice for choice in offered}
    while True:
        show(process, plans, offered)
        choice = plan_mandate.menu_choice(stream, question(process, offered), answers)
        if choice is None:
            return REJECT
        if choice == READ:
            read_full_plan(process, plans, details, placement, page=page)
            continue
        return choice


def offer_sentence(harness_root: Path, story_id: str, base: str | None = None) -> str:
    """The sentence naming the command that offers a plan for approval.

    Composed here and nowhere else, so for the same id and base it is the same
    sentence at planning and at the run-time approval. The command is
    `plan_run_offer.run_command`'s, so what is printed is the command the
    launch is built from, and the wording is the one the rejection has always
    used. `story_id` is the id the plan is offered under: the id its planning
    worktree holds, which is the id the plan carries wherever it is offered.
    The command names the story by `--story` and that id rather than by its
    brief, because the command must reach exactly the plan it names, which
    `--story` and the id do whatever else records the same brief.
    """
    return (
        f"to approve the plan later, run "
        f"{plan_run_offer.run_command(harness_root, story_id, base)} from a "
        f"terminal{launching.where_printed_commands_run()}; it shows the plan "
        f"again and asks."
    )


def offer_lines(
    process: str,
    harness_root: Path,
    story_id: str,
    base: str | None,
    worktree: Path,
    artifacts: Sequence[Path],
    cut_at: str = "",
) -> list[str]:
    """The lines an outcome that leaves a plan uncommitted ends with.

    The shared sentence, and beneath it each thing the outcome left that would
    stop that command from asking: a path changed in the planning worktree
    beside the plan's own artifacts — a conferring record under the history
    directory, say — and, where `cut_at` names the commit the worktree was cut
    from, every commit on top of it. Each is named, because a developer told
    to run a command that then refuses needs to know what to clear first.
    """
    lines = [f"{process}: {offer_sentence(harness_root, story_id, base)}"]
    own = {Path(path).resolve() for path in artifacts}
    for path in _changed_paths(worktree):
        if (worktree / path).resolve() not in own:
            lines.append(
                f"{process}: {path} is changed in {worktree} beside the plan, and "
                f"that command refuses to offer it until {path} is committed, "
                f"moved or removed."
            )
    if cut_at:
        for line in _commits_not_on(worktree, cut_at, "HEAD"):
            lines.append(
                f"{process}: the branch in {worktree} carries {line}, which is "
                f"not on the base, and that command refuses to offer the plan "
                f"until that commit is gone."
            )
    return lines


def head_of(worktree: Path) -> str:
    """The commit the worktree stands at, or the empty string where git cannot
    say. Taken before anything is committed, it is what the worktree was cut
    from."""
    result = git_process.git(worktree, "rev-parse", "--verify", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else ""


# --------------------------------------------------------------------------
# What each approval act did, said the same way at both places
# --------------------------------------------------------------------------


def names_of(plans: Sequence[Plan]) -> dict[str, str]:
    """Each plan's story id mapped to the name every line names it by.

    The approval acts below are handed this rather than composing a name of
    their own, because a plan is stamped and its conferral recorded before
    its brief key is on the artifact: the plans the approval screen showed —
    named by `with_brief` from the session's or the planning record's key —
    are what those lines name the story by.
    """
    return {plan.story_id: plan.name for plan in plans}


def _named(names: dict[str, str] | None, story_id: str) -> str:
    """The name `names` gives `story_id`, or the composition of the id alone."""
    return (names or {}).get(story_id) or brief_key_field.story_name(story_id)


def stamp(
    process: str,
    target_root: Path,
    artifacts: Sequence[Path],
    conferred: list,
    *,
    discarding: bool = False,
    now: float | None = None,
    names: dict[str, str] | None = None,
) -> bool:
    """Confer a mandate on each artifact, naming `process` as what observed it.

    Reached only on an approval, so `now` is when that approval was read and is
    what `conferred_at` records. `discarding` is that same approval given over
    a never-committed block the developer was shown. What was conferred is
    appended to `conferred`; its records are written by `record_conferrals`
    once the stamped artifacts have passed the plan-time checks, so a plan
    those checks refuse leaves nothing in the history.

    Returns whether every artifact was stamped. A refusal is printed through
    the coordinator's story refusal, naming the artifact.
    """
    for path in artifacts:
        one = plan_mandate.confer(
            path, target_root, now, discarding=discarding, recorded_by=process
        )
        if not one.stamped:
            story_coordinator.refuse_bad_story(path, [one.detail])
            return False
        conferred.append(one)
        print(
            f"{process}: {_named(names, one.story_id)} runs on a mandate conferred by "
            f"{one.conferred_by} at {one.conferred_at}"
        )
    return True


def record_conferrals(
    process: str,
    target_root: Path,
    config: dict,
    conferred: Sequence,
    *,
    names: dict[str, str] | None = None,
    planning_starter: requester.Requester | None = None,
) -> bool:
    """Write the conferring record of each stamp into the declared history.

    `planning_starter` is who started the planning session the plans came
    from, as that session's planning record names them, or None where it names
    nobody; each record carries it, so who planned an approved story outlives
    the planning record, which goes with its worktree. Both places pass it:
    `l5-plan` the starter it resolved, or read back from the record of a
    session it went back to, and `approve_waiting_plan` the one the record
    names.

    Returns whether every record was written. One that could not be is said,
    and nothing after it is committed.
    """
    for one in conferred:
        try:
            directory = plan_mandate.record(
                target_root, config, one, planning_starter
            )
        except OSError as error:
            print(
                f"{process}: could not record the mandate conferred on "
                f"{_named(names, one.story_id)}: {error}"
            )
            return False
        print(
            f"{process}: recorded the mandate on {_named(names, one.story_id)} "
            f"under {directory}"
        )
    return True


def record_keys(
    process: str,
    artifacts: Sequence[Path],
    brief_key: str | None,
    brief_label: str = "",
    *,
    names: dict[str, str] | None = None,
) -> None:
    """Record the brief's canonical key and label on each artifact, together.

    The key is the one the session was planned from, or — for a plan planned
    from request text — the key of the brief the harness filed for the story
    itself, which `own_brief` hands here once that brief has reached the
    tracker. Where neither exists the artifact carries the fields not at all,
    which is the ordinary case rather than an omission. An artifact already
    carrying a key keeps it and gains no label, which is reported rather than
    refused: the artifact still goes on to the validation and the commit,
    carrying whichever key it has. Every judgement is `brief_key`'s.
    """
    if brief_key is None:
        return
    for artifact in artifacts:
        recorded = brief_key_field.record(artifact, brief_key, brief_label)
        if recorded.recorded:
            print(
                f"{process}: "
                f"{brief_key_field.story_name(artifact.stem, brief_key, brief_label)} "
                f"carries {brief_key_field.FIELD}: {brief_key}, the brief it "
                f"follows."
            )
        else:
            shown = (names or {}).get(artifact.stem) or brief_key_field.story_name(
                artifact.stem, brief_key, brief_label
            )
            print(
                f"{process}: did not record {brief_key_field.FIELD} on "
                f"{shown}: {recorded.detail}."
            )


def validate(
    artifacts: Sequence[Path],
    stages: list[dict],
    root: Path,
    harness_root: Path,
    selected: str,
) -> bool:
    """Hold the artifacts to every plan-time check, and say what refuses them.

    Each refusal is printed through the coordinator's own story refusal, so
    the text a developer reads is the text a run's pre-flight would print, at
    either place. Returns whether every artifact passed.
    """
    problems = plan_validation.artifact_problems(
        artifacts, stages, root, harness_root, selected
    )
    for path, found in problems.items():
        story_coordinator.refuse_bad_story(path, found)
    return not problems


def commit(
    process: str,
    target_root: Path,
    config: dict,
    artifacts: Sequence[Path],
    conferred: Sequence,
    harness_root: Path,
) -> bool:
    """Commit the conferring records and then the artifacts, saying each.

    The records go first, so the artifact commit is the branch tip and says
    what it always said. Only the paths each commit names are staged, so
    anything else in the tree stays uncommitted. Returns whether both landed.
    """
    if conferred:
        recorded = plan_mandate.commit_records(
            target_root, harness_config.history_dir(target_root, config), conferred
        )
        if not recorded.committed:
            print(
                f"{process}: could not commit {', '.join(recorded.paths)}: "
                f"{recorded.detail}"
            )
            return False
        print(f"{process}: committed {', '.join(recorded.paths)} as {recorded.subject}")
    committed = plan_commit.commit_artifacts(target_root, artifacts, harness_root)
    if not committed.committed:
        print(
            f"{process}: could not commit {', '.join(committed.paths)}: "
            f"{committed.detail}"
        )
        return False
    print(f"{process}: committed {', '.join(committed.paths)} as {committed.subject}")
    return True


def push(process: str, target_root: Path, remote: str) -> bool:
    """Push the story branch to `remote`, and say what happened.

    A push that fails removes nothing: the commits are only in `target_root`,
    so that worktree is named as where to push from. The push is reported as
    made only where it landed — the remote read back holding the branch's tip
    — and a push git reported as made whose remote could not be read back is
    reported as unconfirmed and treated as not landed, so nothing is published
    and no run is started on it. That line opens with
    `story_coordinator.PUSH_UNCONFIRMED`, the sentence the run's own push opens
    such an account with, so the two cannot come to say it differently.
    """
    pushed = plan_commit.push_commit(target_root, remote)
    if not pushed.pushed:
        if pushed.unconfirmed:
            unconfirmed = story_coordinator.PUSH_UNCONFIRMED.format(
                branch=pushed.branch, remote=pushed.remote)
            print(
                f"{process}: {unconfirmed}: {pushed.detail}\n"
                f"{process}: the commit is intact on {pushed.branch}; it is "
                f"not known whether {pushed.remote} holds it, so check it or "
                f"push it yourself."
            )
        else:
            print(
                f"{process}: could not push {pushed.branch} to "
                f"{pushed.remote or '<no remote>'}: {pushed.detail}\n"
                f"{process}: the commit is intact on {pushed.branch}; push it yourself."
            )
        print(
            f"{process}: kept the worktree {target_root}, which is where "
            f"{pushed.branch} is checked out and where the commit is."
        )
        return False
    print(f"{process}: pushed {pushed.branch} to {pushed.remote}")
    return True


def _tracks_no_remote(root: Path, branch: str) -> bool:
    """Whether git answered that `branch` tracks no remote: it records none,
    or records `.`, which is what git writes for a branch tracking another
    branch of this repository. False where git could not say."""
    stated = git_process.git(root, "config", f"branch.{branch}.remote")
    # git config exits 1 for a setting nobody wrote, which is an answer.
    return stated.returncode in (0, 1) and stated.stdout.strip() in ("", ".")


def asked_for_the_plans_remote(
    target_root: Path, branch: str
) -> tuple[Path, str | None]:
    """The tree and the branch `git_remote` is asked about for the remote that
    should hold the plan on `branch`, once the approval that pushed it is over.

    Both approval places push to the remote that answers for the developer's
    checkout, because the story branch they cut tracks nothing, so it is the
    checkout, the repository's primary tree, that is asked about: the same
    answer from whichever of the repository's trees asks, the kept planning
    worktree included. A branch recorded as tracking a remote is asked about
    itself, and so is one git could not say that of, for `git_remote` to say
    why.

    The branch the checkout stands on is judged as the story's branch is.
    Where it tracks no remote, the checkout is asked about as one standing on
    no branch, which `git_remote` answers from the remotes git lists. So `.`,
    which names this repository and would always hold the plan, is never the
    remote asked.

    The checkout is read as it stands now, not as it stood at the approval. In
    a clone with several remotes, one that has since moved to a branch
    resolving to another remote is asked about that other one.
    """
    if not _tracks_no_remote(target_root, branch):
        return target_root, branch
    checkout = worktrees.primary_root(target_root)
    if _tracks_no_remote(checkout, git_remote.current_branch(checkout)):
        # What git calls a checkout on no branch, which `git_remote.resolve`
        # reads as a branch that tracks nothing.
        return checkout, "HEAD"
    return checkout, None


#: The status `own_brief`'s completion attempt publishes a story under: the
#: item-update seam's own token, reached through this module so the seam keeps
#: the callers it declares.
READY_TO_MERGE = item_update.READY_TO_MERGE


def publish(
    process: str,
    artifacts: Sequence[Path],
    config: dict,
    worktree: Path,
    *,
    names: dict[str, str] | None = None,
    status: str = item_update.PLANNED,
    remote: str = "",
) -> None:
    """Publish each committed artifact onto the item its own brief key names,
    then tell the tracker the story has reached `status`.

    The key is read off the committed artifact, through the same reading of it
    the projection is taken from, so a plan is published onto the item it
    names and onto no other — whichever place approved it, whatever key the
    session was planned from, whichever form named it, and whether the key is
    that of the brief the plan was planned from or of the brief the harness
    filed for the story itself. An artifact carrying no key publishes nothing.
    What is published is the artifact as committed, read from disk after the
    stamp and the commit, so the projection carries what the run will read.

    Two questions, each reported on a line of its own. The first, which
    `publish_copy` below composes, carries the document alone: the full
    projection, and beside it the shortened copy
    `item_update.shortened_projection` composes from the description's opening
    paragraphs (`own_brief.opening_paragraphs`), with the revision the push
    landed at — this tree's HEAD, read now, after the push — the artifact's
    path and the push address (`git_remote.push_address`) of `remote`, the
    remote the caller's push went to, so a plan too long for its item is
    published shortened and linked rather than not at all, and the link names
    the repository the revision was pushed to. A caller names that remote
    because only it knows which one it pushed to: `l5-plan` resolved it in the
    developer's own checkout, before the worktree it publishes from existed,
    and the story branch there tracks nothing, so resolving it again there
    could answer a different remote. Where the caller names none, it is the
    remote a push naming none goes to, resolved against `worktree` as
    `plan_commit.push_commit` resolves it.
    The second carries `status` alone, sent through
    `story_coordinator.announce_status_of`, the one status move every other
    moment uses, whatever the first answered: planned at both approval places,
    and ready to merge where `own_brief`'s completion attempt records a key
    once the story's run has completed and been pushed.

    Returns nothing, deliberately: there is no value a caller could read as a
    reason to stop. A failure of either question prints its line naming the
    story and the reason, and the commit and the push are untouched by it.
    """
    for artifact, committed, parsed, brief_key in _naming_an_item(process, artifacts, names):
        story_id = artifact.stem
        named = brief_key_field.story_name_of(story_id, parsed)
        # The document and the status are two questions, the status asked
        # whatever the document's answered: a projection that cannot be
        # published — one too long even shortened, an item that cannot be
        # read — never takes the move down with it, and the developer is told
        # each outcome.
        revision, path, address = _published_from(worktree, artifact, config, remote)
        published = publish_copy(
            brief_key, story_id, committed, parsed, config, worktree,
            revision=revision, path=path, push_address=address,
        )
        if published.published:
            print(
                f"{process}: published {named} onto {brief_key}; the "
                f"projection is a copy, and the artifact in the repository is "
                f"what runs."
            )
        else:
            print(
                f"{process}: publishing {named} onto {brief_key} did not "
                f"succeed: {published.reason}. The story is committed and "
                f"pushed; nothing about the plan depends on this."
            )
        moved = story_coordinator.announce_status_of(
            brief_key, story_id, config, worktree, status
        )
        if moved is None:
            continue
        if moved.published:
            print(f"{process}: told the tracker {named} is {status}.")
        else:
            print(
                f"{process}: moving {named} to {status} did not succeed: "
                f"{moved.reason}. The story is committed and pushed; nothing "
                f"about the plan depends on this."
            )


def _naming_an_item(
    process: str, artifacts: Sequence[Path], names: dict[str, str] | None
) -> Iterator[tuple[Path, str, dict | None, str]]:
    """Each committed artifact naming an item, as the artifact, its text, the
    coordinator's parse of it and the key it names the item by.

    One reading for what an approval tells the items its plans name and for
    what it says it left untold, so both speak of the same items. An artifact
    carrying no key is passed over, and one that cannot be read is said.
    """
    for artifact in artifacts:
        try:
            committed = artifact.read_text(encoding="utf-8")
        except OSError as error:
            print(
                f"{process}: did not publish {_named(names, artifact.stem)}: the committed "
                f"artifact could not be read: {error}"
            )
            continue
        parsed = story_coordinator.read_story(committed).parsed
        brief_key = brief_key_field.key_of(parsed)
        if brief_key:
            yield artifact, committed, parsed, brief_key


def publish_copy(
    brief_key: str,
    story_id: str,
    committed: str,
    parsed: dict | None,
    config: dict,
    root: Path,
    *,
    revision: str,
    path: str,
    push_address: str,
) -> item_update.Published:
    """Ask the document question: put the copy of one committed plan onto the
    item `brief_key` names.

    The one composition of that question, asked by `publish` above for an
    approval and by `l5-reconcile --apply` for an item lacking its story's
    copy, so a copy put back later is the copy the approval would have put
    there. `committed` is the plan's text and `parsed` the coordinator's
    reading of it; `revision` is the commit on the remote that carries it,
    `path` its path in the repository and `push_address` where a push to that
    remote lands, each "" where it could not be read. Prints nothing.
    """
    return item_update.publish(
        brief_key,
        story_id,
        item_update.projection(story_id, committed),
        config,
        root,
        shortened=item_update.shortened_projection(
            story_id, own_brief.opening_paragraphs(parsed), path, revision),
        revision=revision,
        path=path,
        push_address=push_address,
    )


def say_held_back(
    process: str,
    artifacts: Sequence[Path],
    config: dict,
    worktree: Path,
    *,
    names: dict[str, str] | None = None,
    remote: str = "",
) -> None:
    """Say what an approval whose push did not land left untold on the board.

    Called at both approval places where `push` answered that the push did not
    land or could not be confirmed, in place of `publish`, with the arguments
    `publish` is given. For every story whose item `publish` would have told,
    one line says that nothing was copied onto the item and that it was not
    moved to planned. A session that wrote several plans puts them all on one
    branch, so how the board catches up is said for the story that branch is
    named for, in the sentence `story_coordinator.board_hears_through_reconcile`
    composes: once the branch is on the remote, or, where there is no remote
    for it to reach, at once. A story recording no brief, and a configuration
    whose tracker carries no item job, would have been told nothing, and
    nothing is said of them.
    """
    branch = git_remote.current_branch(worktree)
    asked = remote or git_remote.resolve(worktree)
    no_remote = not asked and not git_remote.listing_problem(worktree)
    for artifact, _, parsed, brief_key in _naming_an_item(process, artifacts, names):
        if not story_coordinator.status_would_be_sent(brief_key, config):
            continue
        hears = ""
        if story_coordinator.story_branch(config, artifact.stem) == branch:
            hears = " " + story_coordinator.board_hears_through_reconcile(
                config, "" if no_remote else branch,
                status=item_update.PLANNED, copy=True)
        print(
            f"{process}: nothing was copied onto {brief_key} for "
            f"{brief_key_field.story_name_of(artifact.stem, parsed)}, and it was "
            f"not moved to {item_update.PLANNED}.{hears}"
        )


def _published_from(
    worktree: Path, artifact: Path, config: dict, remote: str = ""
) -> tuple[str, str, str]:
    """The revision, path and push address a document question carries.

    The revision is the publishing tree's HEAD, read after the push landed,
    which is the commit that push sent; the path is the artifact's from the
    tree's root, written with forward slashes as a repository names it; the
    address is where a push to `remote`, the remote the push went to, lands
    (`git_remote.push_address`), and where no remote is named it is the one
    a push naming none goes to, resolved against the tree. Each is "" where
    it cannot be read, and a question carries none of those.
    """
    head = git_process.git(worktree, "rev-parse", "HEAD")
    revision = head.stdout.strip() if head.returncode == 0 else ""
    try:
        path = artifact.resolve().relative_to(worktree.resolve()).as_posix()
    except (OSError, ValueError):
        stories = str(harness_config.stories_dir(config)).strip().strip("/")
        path = f"{stories}/{artifact.name}"
    remote = remote or git_remote.resolve(worktree)
    address = git_remote.push_address(worktree, remote) if remote else ""
    return revision, path, address


def move_to_planning(
    process: str,
    brief_key: str | None,
    story_id: str,
    config: dict,
    worktree: Path,
    brief_label: str = "",
) -> None:
    """Tell the tracker the brief's item is being planned, as the session opens.

    One status-only question, through the coordinator's own status move, so
    this moment reaches the item-update seam the way the run's moments do. It
    carries the id the session was reserved. Where there is no key — a session
    planned from request text — or no item job (adapter or command), nothing is invoked
    and nothing is said. A move that does not succeed prints one line naming
    the item, the story and the reason, and planning goes on exactly as it
    would have: nothing refuses on it, and an abandoned session leaves its item
    in planning.
    """
    moved = story_coordinator.announce_status_of(
        brief_key, story_id, config, worktree, item_update.PLANNING
    )
    if moved is None:
        return
    named = brief_key_field.story_name(story_id, brief_key or "", brief_label)
    if moved.published:
        print(
            f"{process}: told the tracker {named} is {item_update.PLANNING}."
        )
    else:
        print(
            f"{process}: moving {named} to {item_update.PLANNING} did not "
            f"succeed: {moved.reason}; planning goes on."
        )


# --------------------------------------------------------------------------
# The planning record and the planning lock
# --------------------------------------------------------------------------


def _git_path(worktree: Path, name: str) -> tuple[Path | None, str]:
    """Where `name` lives in the worktree's own git directory, or why git
    could not say.

    Asked of git with `rev-parse --git-path`, which answers the per-worktree
    directory for a linked worktree, so the record and the lock belong to the
    one planning worktree and go when it is removed.
    """
    result = git_process.git(worktree, "rev-parse", "--git-path", name)
    if result.returncode != 0 or not result.stdout.strip():
        return None, git_words.said(result, "git could not name the worktree's git directory")
    path = Path(result.stdout.strip())
    if not path.is_absolute():
        path = worktree / path
    return path, ""


#: The planning record's property naming the id planning claimed for the plan
#: its worktree holds.
CLAIMED_ID = "claimed_id"

#: The planning record's property naming the Claude Code session the planning
#: interview runs under: the id `l5-plan` generated before the session started
#: and passed to it, which is what going back to the session resumes.
SESSION_ID = "session_id"

#: The planning record's property naming the --base the session was planned
#: with, written only where one was given: what the command that goes back to a
#: kept session is built from when a later process prints it.
BASE = "base"

#: The planning record's properties naming who started the session and where
#: that answer came from, as `requester.resolve` answered it at session start:
#: the identity is written where there is one, and the source wherever the
#: session resolved one, so a record carrying neither predates them.
STARTED_BY = "started_by"
STARTED_BY_SOURCE = "started_by_source"


def write_planning_record(
    worktree: Path,
    workflow: str,
    brief_key: str | None,
    claimed_id: str | None = None,
    brief_label: str = "",
    session_id: str = "",
    base: str | None = None,
    started_by: requester.Requester | None = None,
) -> str:
    """Leave the record of what a planning session was started for.

    Returns the empty string when it was written, and otherwise one sentence
    saying why not, for the caller to print: planning carries on without it,
    and a plan with no record is approved later on the workflow it names and
    the key it carries. `session_id` is the id the interview is started under,
    written before the session starts so a session that ends with a draft and
    no story can be gone back to. `base` is the --base the session was planned
    with, written only where one was given, so the record of a session planned
    without one is unchanged; the command that goes back to a kept session is
    built from it wherever it is printed. `started_by` is who started the
    session and from which source, resolved once at session start; the
    identity is written where there is one and the source wherever it is
    given, and a session written without one leaves both out. `claimed_id` is
    written where the session's plan carries an id other than the reserved one
    and planning claimed it; the record is then rewritten whole, so it names
    the id the worktree holds, and it keeps the session id, the base and the
    starter beside it.
    """
    path, problem = _git_path(worktree, PLANNING_RECORD)
    if path is None:
        return f"the planning record could not be placed in {worktree}: {problem}"
    record: dict[str, str] = {"workflow": workflow}
    if brief_key is not None:
        record[brief_key_field.FIELD] = brief_key
        if brief_label:
            record[brief_key_field.LABEL_FIELD] = brief_label
    if claimed_id is not None:
        record[CLAIMED_ID] = claimed_id
    if session_id:
        record[SESSION_ID] = session_id
    if base is not None:
        record[BASE] = base
    if started_by is not None and started_by.source:
        if started_by.identity:
            record[STARTED_BY] = started_by.identity
        record[STARTED_BY_SOURCE] = started_by.source
    try:
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    except OSError as error:
        return f"the planning record could not be written to {path}: {error}"
    return ""


@dataclass(frozen=True)
class PlanningRecord:
    """What reading the planning record found.

    `present` false is a session that left no record — one planned before the
    record existed, or one whose record could not be written. `problems` is
    non-empty for a record that is there and cannot be used: unreadable, not
    JSON, or not the declared shape. Only a present record with no problems
    carries a workflow and, where the session was planned from a brief, that
    brief's key — whichever form named it, the bare key or --brief — and,
    where planning claimed the id the plan carries, that id, and the id of the
    Claude Code session the interview runs under, where one was recorded, and
    the --base the session was planned with, where one was given (the empty
    string otherwise), and who started the session and from which source,
    where the record names them. An empty `started_by_source` is a record that
    names no starter — one written before the field existed — and reads as
    not recorded; a source of `requester.NONE` says no identity was given.
    """

    present: bool
    workflow: str = ""
    brief_key: str | None = None
    problems: tuple[str, ...] = ()
    claimed_id: str = ""
    brief_label: str = ""
    session_id: str = ""
    base: str = ""
    started_by: str = ""
    started_by_source: str = ""

    @property
    def starter(self) -> requester.Requester | None:
        """Who started the session, or None where the record names nobody.

        None for a record that is absent, unusable, or written before the
        starter was recorded, so a caller tells "not recorded" apart from a
        record saying no identity was given.
        """
        if not self.present or self.problems or not self.started_by_source:
            return None
        return requester.Requester(self.started_by, self.started_by_source)


def read_planning_record(worktree: Path) -> PlanningRecord:
    """Read the planning record, telling absent from usable from unusable."""
    path, problem = _git_path(worktree, PLANNING_RECORD)
    if path is None:
        return PlanningRecord(
            True, problems=(f"the planning record in {worktree} could not be located: {problem}",)
        )
    if not path.exists():
        return PlanningRecord(False)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return PlanningRecord(True, problems=(f"{path} could not be read: {error}",))
    schema, reason = schema_validator.load_schema_or_reason(PLANNING_RECORD_SCHEMA)
    if schema is None:
        return PlanningRecord(True, problems=(reason,))
    found = schema_validator.validate(data, schema)
    if found:
        return PlanningRecord(True, problems=tuple(f"{path}: {one}" for one in found))
    return PlanningRecord(
        True,
        data["workflow"],
        data.get(brief_key_field.FIELD),
        claimed_id=data.get(CLAIMED_ID, ""),
        brief_label=data.get(brief_key_field.LABEL_FIELD, ""),
        session_id=data.get(SESSION_ID, ""),
        base=data.get(BASE, ""),
        started_by=data.get(STARTED_BY, ""),
        started_by_source=data.get(STARTED_BY_SOURCE, ""),
    )


#: An attempt at the planning lock, and the handle that holds it. The lock is
#: taken by the harness's one implementation of an exclusive lock taken without
#: waiting, which the run lock shares; `held_elsewhere` is the one failure that
#: means something — a planning session still open, or a second run approving
#: the same plan — and any other failure is in `problem`.
PlanningLock = exclusive_lock.ExclusiveLock


def take_planning_lock(worktree: Path) -> PlanningLock:
    """Take the planning worktree's lock without waiting for it."""
    path, problem = _git_path(worktree, PLANNING_LOCK)
    if path is None:
        return PlanningLock(
            None, problem=f"the planning lock in {worktree} could not be located: {problem}"
        )
    return exclusive_lock.take(path, "the planning lock")


# --------------------------------------------------------------------------
# Claiming the id a plan carries
# --------------------------------------------------------------------------


def give_back(
    process: str,
    invoked_root: Path,
    remote: str,
    story_id: str,
    branch: str,
    why: str,
    *,
    name: str = "",
) -> bool:
    """Release a claim nothing will consume, and say what happened.

    With no remote there was no claim to give back, and nothing is said. A
    release that could not be made is reported rather than passed over: an
    unreleased claim is a silently burnt id. Returns whether the claim is gone.

    `name` is how both lines name the story whose claim this is: the name a
    caller that knows the story's brief, or the name the approval screen shows
    for it, composed through `brief_key.story_name`. A caller that knows
    neither hands none, and the story is named by that same composition of its
    number alone, so every name these lines print is the one composition's.
    """
    if not remote:
        return True
    shown = name or brief_key_field.story_name(story_id)
    released = story_ids.release(invoked_root, remote, branch)
    if released.released:
        print(
            f"{process}: released the claim on {shown} "
            f"({released.branch} on {released.remote}); {why}."
        )
        return True
    print(
        f"{process}: could not release the claim on {shown} "
        f"({released.branch} on {released.remote}): {released.detail}. "
        f"That id is reserved and unused until the ref is deleted."
    )
    return False


def hold_carried_id(
    process: str,
    invoked_root: Path,
    worktree: Path,
    config: dict,
    remote: str,
    reserved_id: str,
    carried_id: str,
    workflow: str,
    brief_key: str | None,
    brief_label: str = "",
    session_id: str = "",
    base: str | None = None,
    *,
    names: dict[str, str] | None = None,
) -> bool:
    """Make the planning worktree hold the id its plan carries, not the reserved one.

    Called as soon as a session's artifacts are known and none carries the
    reserved id, before anything is asked. In order: the carried id is claimed
    on the remote through `story_ids._claim`, at the commit the worktree was cut
    from — the claim a reservation already makes — so the plan can be approved
    later without taking over a ref another planning session holds; the
    planning record is rewritten to name it as the id this worktree holds; and
    only then is the reserved claim given back. With no remote nothing is
    claimed or given back, and the record still names the carried id.

    Returns whether the worktree now holds the carried id. Where the claim or
    the record cannot be made, the reserved claim is kept and it returns False
    for the caller to refuse: the plan then has to carry the reserved id before
    running that id offers it. A carried claim the record could not be
    written for is given back. A carried claim killed at its bound is not: its
    push may have landed, so the carried branch may stand on the remote, and
    the line it prints names that id as reserved and unused until the ref is
    deleted. Only a claim the remote refused is said to be another planning
    session's; a claim the platform would not start sent no push.

    Every line this prints names each story through `brief_key.story_name` and
    composes no name of its own: the plan's story as `names` — the approval
    screen's names, `names_of` over the session's plans — gives it, and the
    reserved story by the brief the session was planned from, `brief_key` and
    `brief_label`. A caller handing no `names`, and a session planned from no
    brief, get the number alone from that same composition. The names are
    composed when this runs and stored nowhere; the planning record keeps the
    key and the label, as it always has.

    The record is rewritten whole, and it keeps the session id and the base the
    record already names — `session_id` and `base` where the caller gives them,
    and otherwise the ones read back from the record — and who started the
    session and from which source, read back from the record alone, so
    rewriting it never loses the session the interview runs under, the base it
    was planned on or the person it was started for.
    """
    reserved_branch = story_coordinator.story_branch(config, reserved_id)
    carried_branch = story_coordinator.story_branch(config, carried_id)
    previous = read_planning_record(worktree)
    if previous.present and not previous.problems:
        if not session_id:
            session_id = previous.session_id
        if base is None and previous.base:
            base = previous.base
    started_by = previous.starter
    reserved_name = brief_key_field.story_name(reserved_id, brief_key or "", brief_label)
    carried_name = _named(names, carried_id)
    if not remote:
        unrecorded = write_planning_record(
            worktree, workflow, brief_key, claimed_id=carried_id,
            brief_label=brief_label, session_id=session_id, base=base,
            started_by=started_by,
        )
        if unrecorded:
            print(f"{process}: {unrecorded}.")
            return False
        print(
            f"{process}: the plan carries {carried_name}, not {reserved_name}; no "
            f"remote is configured, so nothing was claimed, and the planning "
            f"record names {carried_name} as the id this worktree holds."
        )
        return True
    start = head_of(worktree)
    if not start:
        print(
            f"{process}: could not claim {carried_name}: git could not say which "
            f"commit {worktree} stands at."
        )
        return False
    # The claim's whole outcome, read as `story_ids.reserve` reads it: a claim
    # the remote refused is somebody else's id, while one that was not
    # answered learned nothing about that, and one killed at its bound may
    # have landed. Only the first is said to be another session's.
    claimed = story_ids._claim(invoked_root, remote, carried_branch, start)
    if not claimed.made:
        if not claimed.ended:
            closing = " Another planning session may hold it."
        elif claimed.may_stand:
            closing = (
                f" If {carried_branch} does stand on {remote}, that id is "
                f"reserved and unused until the ref is deleted."
            )
        else:
            closing = ""
        print(
            f"{process}: could not claim {carried_name} on {remote} as "
            f"{carried_branch}: {claimed.detail}.{closing}"
        )
        return False
    print(
        f"{process}: the plan carries {carried_name}, not the reserved "
        f"{reserved_name}; claimed {carried_name} on {remote} as {carried_branch}."
    )
    unrecorded = write_planning_record(
        worktree, workflow, brief_key, claimed_id=carried_id,
        brief_label=brief_label, session_id=session_id, base=base,
        started_by=started_by,
    )
    if unrecorded:
        print(f"{process}: {unrecorded}.")
        give_back(
            process, invoked_root, remote, carried_id, carried_branch,
            "it could not be recorded as the id this worktree holds",
            name=carried_name,
        )
        return False
    print(
        f"{process}: the planning record names {carried_name} as the id this "
        f"worktree holds."
    )
    give_back(
        process, invoked_root, remote, reserved_id, reserved_branch,
        f"the plan carries {carried_name}, which is claimed in its place",
        name=reserved_name,
    )
    return True


# --------------------------------------------------------------------------
# Finding a plan waiting for approval
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Waiting:
    """A plan sitting uncommitted in a planning worktree, found by the id it carries.

    `artifacts` is every file under the stories directory the worktree holds
    uncommitted — untracked, or staged as added — the story's own among them:
    a session that wrote several has them approved together, as planning
    approves them.

    `refused` is non-empty where the plan was found and may not be offered
    under this id: it carries an id other than the one its worktree holds, or
    more than one planning worktree holds a plan for the id. Each entry names
    what was found, and a run refuses on them before anything is asked.

    Where the refusal is the first of those, one of two fields names the id
    the worktree holds, and which one says what the developer is to do.
    `offered_under` is set where the worktree also holds an uncommitted plan
    carrying its held id: running the held id already offers this plan
    together with that one, so this plan needs no new id, and renaming it to
    the held id would overwrite the plan already carrying it. `must_carry` is
    set where the worktree holds no plan under its held id: the plan has to
    carry the held id, and that is the id to run once it does. Both are empty
    otherwise, including where copies sit in more than one worktree.
    """

    story_id: str
    branch: str
    worktree: Path
    artifacts: tuple[Path, ...]
    refused: tuple[str, ...] = ()
    must_carry: str = ""
    offered_under: str = ""


@dataclass(frozen=True)
class PlanningTree:
    """One worktree planning created, and what is waiting in it.

    `reserved_id` is the id the worktree's path was derived for; `held_id` is
    the id the worktree holds — the one the planning record names as claimed
    where it names one, and `reserved_id` otherwise. `plans` maps the id each
    uncommitted story artifact carries to its path. `branch` is the branch the
    worktree stands on, empty while it is detached as planning leaves it.
    """

    worktree: Path
    branch: str
    reserved_id: str
    held_id: str
    record: PlanningRecord
    plans: dict[str, Path]


def plans_in(tree: Path, config: dict) -> dict[str, Path]:
    """What is waiting in `tree`: the uncommitted story artifacts it holds, by
    the id each carries.

    The one reading of what a tree holds, made by the lookup below and by the
    status listing. What it reports is every plan in the tree, offered or not:
    whether a run offers one is `waiting_among`'s decision, and the listing
    asks that decision for every tree, so a plan this reading finds is never
    listed as waiting on the strength of this reading alone. The id an
    artifact carries is its file's stem, which is what planning names a branch
    from and what a run reads a story by.
    """
    stories = harness_config.stories_dir(config)
    return {
        Path(entry).stem: tree / entry
        for entry in _uncommitted(tree, stories)
        if (tree / entry).is_file()
    }


def planning_trees(invoked_root: Path, config: dict) -> list[PlanningTree]:
    """Every worktree planning created, in the order git lists them.

    One is a registered worktree standing where `worktrees.worktree_path`
    derives for the story branch of the id its directory names — which is
    where planning creates one, and where it still is after a run-time
    approval stood it on a story branch. The developer's own checkout is
    never one of them, wherever it is.
    """
    primary = worktrees.primary_root(invoked_root).resolve()
    found = []
    for tree, branch in worktrees.working_trees(invoked_root):
        if tree.resolve() == primary:
            continue
        match = story_ids.STORY_NUMBER.search(tree.name)
        if match is None:
            continue
        reserved = match.group(0)
        derived = worktrees.worktree_path(
            invoked_root, config, story_coordinator.story_branch(config, reserved)
        )
        if derived.resolve() != tree.resolve():
            continue
        record = read_planning_record(tree)
        held = record.claimed_id if record.present and record.claimed_id else reserved
        found.append(
            PlanningTree(tree, branch, reserved, held, record, plans_in(tree, config))
        )
    return found


def _committed_at_head(root: Path, relative: str) -> bool:
    return git_process.git(root, "cat-file", "-e", f"HEAD:{relative}").returncode == 0


def _untracked(root: Path, relative: str) -> list[str]:
    result = git_process.git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", relative)
    if result.returncode != 0:
        return []
    return sorted(entry for entry in result.stdout.split("\0") if entry)


def _staged_as_added(root: Path, relative: str) -> list[str]:
    result = git_process.git(
        root, "diff", "--cached", "--name-only", "--diff-filter=A", "-z", "--", relative
    )
    if result.returncode != 0:
        return []
    return sorted(entry for entry in result.stdout.split("\0") if entry)


def _uncommitted(root: Path, relative: str) -> list[str]:
    """Every file under `relative` that HEAD does not hold, whether git reports
    it untracked or staged as added.
    """
    return sorted(set(_untracked(root, relative)) | set(_staged_as_added(root, relative)))


def find_waiting_plan(
    invoked_root: Path, config: dict, story_id: str
) -> Waiting | None:
    """The plan waiting for approval for `story_id`, or None when there is none.

    Every question here is local. The plan is looked for by the id it carries,
    in every worktree planning created (`planning_trees`), through the one
    reading of a tree (`plans_in`), so the answer is the same from any tree of
    the repository and a plan saved under an id other than the one its session
    reserved is found by the id it carries. The conditions about committed
    copies are unchanged: no committed artifact for the story may exist at the
    worktree's HEAD, at the HEAD of the tree the run was invoked from, or on
    the local story branch — the places a run reads a committed artifact from
    before it asks the remote.

    A plan is offered only when it carries the id its worktree holds — the id
    the planning record names as claimed, or, where it names none, the id the
    worktree's path was derived for. A plan carrying any other id comes back
    with `refused` naming the plan, the worktree and the held id: where that
    worktree also holds a plan carrying the held id, as the id whose run
    already offers this plan together with that one (`offered_under`), and
    otherwise as the id the plan must carry (`must_carry`). More than one
    worktree holding a plan for the id comes back with `refused` naming each.
    A run refuses on any of these before asking. A
    record that cannot be read decides no id here: the plan comes back
    unrefused, and the approval refuses on the record, as it always has.

    The decision is `waiting_among`'s, asked of every tree planning created.
    The status listing asks that same function for every tree — each plan in
    a planning tree, standing on a branch or not, and the story of every tree
    standing on a story branch with no run folder — so what it lists as
    waiting for approval, and in which tree, is exactly what this offers.
    Waiting means this lookup offers the plan; the checks
    `approve_waiting_plan` then makes when it is asked are the approval's and
    not the listing's.
    """
    return waiting_among(
        planning_trees(invoked_root, config), invoked_root, config, story_id
    )


def waiting_among(
    trees: Sequence[PlanningTree], invoked_root: Path, config: dict, story_id: str
) -> Waiting | None:
    """`find_waiting_plan`'s decision, asked of planning trees already read.

    The one statement of which plan a run offers for `story_id` and which it
    refuses: `find_waiting_plan` hands it every tree planning created, and the
    status listing hands it the trees it has read once for every row, asking
    about each plan in a planning tree, standing on a branch or not, and about
    the story of every tree standing on a story branch with no run folder.
    For every tree the listing calls a plan waiting for approval exactly where
    running the story would offer it, in the tree it would be offered from,
    and names a refusal exactly where running it would refuse. What waiting
    means is this decision and nothing more: the checks the approval makes
    once it is asked — a terminal, the planning lock, a clean planning
    worktree, a readable record, a loadable workflow, a usable base and
    remote, a branch carrying nothing the base lacks — are not asked here.

    A plan carrying an id other than the one its worktree holds is refused in
    one of two ways. Where the worktree also holds an uncommitted plan
    carrying its held id, a session left several plans there, and running the
    held id offers them all together: the refusal says so and sets
    `offered_under`, and does not tell the developer to give this plan the
    held id, because that id's file is already in the worktree. Where it holds
    no plan under its held id, the refusal says the plan must carry the held
    id and sets `must_carry`.
    """
    branch = story_coordinator.story_branch(config, story_id)
    stories = harness_config.stories_dir(config)
    relative = f"{stories}/{story_id}.yaml"
    if _committed_at_head(invoked_root, relative):
        return None
    if story_coordinator.story_on_branch(invoked_root, branch, relative) is not None:
        return None
    holding = [
        tree
        for tree in trees
        if story_id in tree.plans and not _committed_at_head(tree.worktree, relative)
    ]
    if not holding:
        return None
    tree = holding[0]
    artifacts = tuple(
        tree.worktree / entry for entry in _uncommitted(tree.worktree, stories)
    )
    if len(holding) > 1:
        return Waiting(story_id, branch, tree.worktree, artifacts, tuple(
            f"{other.plans[story_id]} is waiting in the planning worktree "
            f"{other.worktree}"
            for other in holding
        ))
    if not tree.record.problems and tree.held_id != story_id:
        if tree.held_id in tree.plans:
            return Waiting(story_id, branch, tree.worktree, artifacts, (
                f"{tree.plans[story_id]} carries {story_id}, and the planning "
                f"worktree {tree.worktree} holds {tree.held_id}, beside the plan "
                f"{tree.plans[tree.held_id]} carrying it, so running "
                f"{tree.held_id} offers this plan together with that one",
            ), offered_under=tree.held_id)
        return Waiting(story_id, branch, tree.worktree, artifacts, (
            f"{tree.plans[story_id]} carries {story_id}, and the planning "
            f"worktree {tree.worktree} holds {tree.held_id}, so the plan must "
            f"carry {tree.held_id} to be offered",
        ), must_carry=tree.held_id)
    return Waiting(story_id, branch, tree.worktree, artifacts)


def _changed_paths(root: Path) -> list[str]:
    """Every path the worktree reports changed, untracked files one by one."""
    result = git_process.git(root, "status", "--porcelain", "--untracked-files=all")
    if result.returncode != 0:
        return []
    paths = []
    for line in result.stdout.splitlines():
        entry = line[3:]
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1]
        entry = entry.strip().strip('"')
        if entry:
            paths.append(entry)
    return sorted(set(paths))


def _commits_not_on(root: Path, base: str, tip: str) -> list[str]:
    """The commits `tip` carries that `base` does not, one line each."""
    result = git_process.git(root, "log", "--format=%h %s", f"{base}..{tip}")
    if result.returncode != 0:
        return [f"{tip}: {git_words.said(result, 'git could not compare it with ' + base)}"]
    return [line for line in result.stdout.splitlines() if line.strip()]


def _branch_problems(
    invoked_root: Path, remote: str, branch: str, base: str
) -> list[str]:
    """What the story branch carries that the base does not, locally and on
    the remote.

    A branch carrying nothing of its own is safe to reset to the base, which
    is what consumes the reservation planning pushed: the remote branch is at
    the old base, an ancestor of the new one, so the push fast-forwards it. A
    remote tip this clone does not have is not on the base, because the base is
    here and everything reachable from it is too.
    """
    problems = []
    if story_coordinator.branch_exists(invoked_root, branch):
        for line in _commits_not_on(invoked_root, base, branch):
            problems.append(f"{branch} carries {line}, which is not on {base}")
    if not remote:
        return problems
    # A read of the remote, so it goes through the one bounded, prompt-free
    # remote run under the read bound, read at call time.
    listed = story_coordinator._bounded_remote(
        ["git", "-C", str(invoked_root), "ls-remote", "--heads", remote,
         f"refs/heads/{branch}"],
        act="ls-remote", bound=story_coordinator.FETCH_TIMEOUT_SECONDS,
    )
    if listed.timed_out or listed.spawn_problem:
        problems.append(
            f"{remote} could not say where {branch} is: "
            f"{story_coordinator._remote_detail(listed)}"
        )
        return problems
    if listed.returncode != 0:
        problems.append(
            f"{remote} could not say where {branch} is: "
            f"{git_words.said(listed, 'git ls-remote failed')}"
        )
        return problems
    tip = listed.stdout.split()[0] if listed.stdout.split() else ""
    if not tip:
        return problems
    if git_process.git(invoked_root, "cat-file", "-e", f"{tip}^{{commit}}").returncode != 0:
        problems.append(
            f"{branch} on {remote} is at {tip[:12]}, a commit this clone does "
            f"not have, so it is not on {base}"
        )
        return problems
    for line in _commits_not_on(invoked_root, base, tip):
        problems.append(f"{branch} on {remote} carries {line}, which is not on {base}")
    return problems


# --------------------------------------------------------------------------
# A planning session that ended with a draft and no story
# --------------------------------------------------------------------------


def draft_path(worktree: Path) -> Path:
    """Where a planning session's draft is, derived from its worktree alone.

    The one derivation: `l5-plan` renders this path into the planner's prompt,
    looks here when the session ends, and every reading of a kept session below
    looks here too, so the file the planner writes is the file asked about.
    """
    return worktree / DRAFT


def exclude_draft(worktree: Path) -> str:
    """Keep the draft out of git in every working tree of the repository.

    Through the repository's common exclude file, by the append the build-state
    links use, anchored at the worktree's top. So the draft never dirties the
    worktree, never trips the run-time approval's check that the planning
    worktree holds nothing but the session's artifacts, never reaches a commit,
    and goes when the worktree is removed. Returns the empty string where the
    exclusion is in place, and otherwise one sentence saying why not, for the
    caller to say: planning carries on without it.
    """
    _, problems = worktrees.exclude_from_git(worktree, [f"/{DRAFT}"])
    if problems:
        return (
            f"the draft {draft_path(worktree)} could not be excluded from git: "
            f"{'; '.join(problems)}"
        )
    return ""


def remove_draft(worktree: Path) -> str:
    """Delete the draft once the session has written a story artifact.

    Before the approval menu, so a run later started in that worktree never
    reads a draft the story has replaced. Two callers: planning's session loop,
    once a session has written a story, and the run-time approval in
    `approve_waiting_plan`, before its menu, for a draft left beside the plan it
    offers. Returns the empty string where there is no draft left, and
    otherwise one sentence saying why it could not be deleted, for the caller
    to say: the approval goes on.
    """
    draft = draft_path(worktree)
    try:
        draft.unlink(missing_ok=True)
    except OSError as error:
        return f"the draft {draft} could not be deleted: {error}"
    return ""


def go_back_command(
    harness_root: Path,
    story_id: str,
    base: str | None,
    key: str | None,
    invoked_root: Path,
    config: dict,
) -> str:
    """The command that goes back to a kept planning session, as it is typed.

    Named by the brief where the story has a key and no other story this clone
    knows records it, and by `--story` otherwise — the rule `l5-plan` applies to
    the run commands it prints, through `run_status.recorded_elsewhere` and the
    one composition in `plan_run_offer`. Where that enumeration cannot be read,
    `--story` is printed, which reaches the story whatever else records the key.
    """
    key = key or ""
    shared = False
    if key:
        # Imported here because run_status reads the planning trees this
        # module holds, and a module-scope import back would close a cycle.
        import run_status

        try:
            shared = run_status.recorded_elsewhere(key, story_id, invoked_root, config)
        except Exception:  # noqa: BLE001 — --story reaches the story whatever else records the key
            shared = True
    return plan_run_offer.go_back_command(
        harness_root, story_id, base, key=key, shared=shared
    )


def go_back_sentence(
    harness_root: Path,
    story_id: str,
    base: str | None,
    key: str | None,
    invoked_root: Path,
    config: dict,
) -> str:
    """The sentence naming the way back to a kept planning session.

    Composed here and nowhere else, so every line that names the way back —
    the lines a kept draft ends with, the refusal of planning a brief again
    while its session is kept, and `l5-run`'s refusal of a story still being
    planned — says it in the same words with the same command.
    """
    command = go_back_command(harness_root, story_id, base, key, invoked_root, config)
    return (
        f"to go back to the planning session, run {command} from a "
        f"terminal{launching.where_printed_commands_run()}; it "
        f"resumes the same conversation, and the session ends as any planning "
        f"session does."
    )


def ask_about_draft(
    process: str,
    name: str,
    draft: Path,
    worktree: Path,
    stream: TextIO | None = None,
) -> Choice | None:
    """Ask what becomes of a session that ended with a draft and no story.

    Says that the story is not written, that the worktree, the claim on the id
    and the draft are kept, and offers going back to the session, keeping the
    draft and leaving, and discarding it. Read through the approval menu's
    reader, so an empty answer, or one naming no choice on offer, asks again.
    Returns the choice made, or None where nothing was chosen — the end of
    input, or a stream that is not a terminal — which the caller keeps.
    """
    stream = sys.stdin if stream is None else stream
    print(
        f"{process}: the planning session for {name} ended with a draft and no "
        f"story; the story is not written."
    )
    print(
        f"{process}: kept the worktree {worktree}, the claim on the id and the "
        f"draft {draft}."
    )
    for choice in DRAFT_QUESTION:
        print(f"{process}:   {choice.number}  {choice.words}")
    answers = {choice.number: choice for choice in DRAFT_QUESTION}
    prompt = (
        f"{process}: choose {_listed([choice.number for choice in DRAFT_QUESTION])}; "
        f"an empty answer, or one naming no choice here, asks again, and the end "
        f"of input keeps the draft: "
    )
    return plan_mandate.menu_choice(stream, prompt, answers)


def kept_lines(
    process: str,
    draft: Path,
    worktree: Path,
    way_back: str,
    recorded: bool,
) -> list[str]:
    """The lines every outcome that keeps a draft ends with.

    The draft and the worktree it is in, named, and the way back — the go-back
    sentence — or, where the session id could not be recorded, that this draft
    cannot be gone back to from a later `l5-plan`, because nothing outside this
    process knows which conversation it was.
    """
    lines = [
        f"{process}: kept the draft {draft}, in the worktree {worktree}, with "
        f"the claim on its id; nothing was committed or pushed."
    ]
    if recorded:
        lines.append(f"{process}: {way_back}")
    else:
        lines.append(
            f"{process}: the session id could not be recorded, so this draft "
            f"cannot be gone back to from a later l5-plan; the draft is kept in "
            f"{draft} to read or plan from."
        )
    return lines


@dataclass(frozen=True)
class KeptSession:
    """A planning worktree holding a story whose plan is not written yet.

    `story_id` is the id the worktree holds; `tree` is what reading it found,
    its planning record among it; `draft` is the draft kept in it, or None
    where there is none. A worktree whose story is committed — at its own HEAD,
    at the HEAD of the tree asked from, or on the local story branch — is not
    one: its planning is over.
    """

    story_id: str
    tree: PlanningTree
    draft: Path | None

    @property
    def worktree(self) -> Path:
        return self.tree.worktree

    @property
    def record(self) -> PlanningRecord:
        return self.tree.record

    @property
    def session_id(self) -> str:
        """The session the record names, or the empty string where the record
        is absent, cannot be read, or names none."""
        record = self.tree.record
        return record.session_id if record.present and not record.problems else ""

    @property
    def base(self) -> str | None:
        """The --base the record names the session as planned with, or None
        where the record is absent, cannot be read, or names none."""
        record = self.tree.record
        if record.present and not record.problems and record.base:
            return record.base
        return None

    @property
    def kept(self) -> bool:
        """Whether this is a session kept with no story: no plan in the tree,
        and a session recorded to go back to."""
        return not self.tree.plans and bool(self.session_id)


def _story_committed(tree: Path, invoked_root: Path, config: dict, story_id: str) -> bool:
    stories = harness_config.stories_dir(config)
    relative = f"{stories}/{story_id}.yaml"
    branch = story_coordinator.story_branch(config, story_id)
    return (
        _committed_at_head(tree, relative)
        or _committed_at_head(invoked_root, relative)
        or story_coordinator.story_on_branch(invoked_root, branch, relative) is not None
    )


def _kept(tree: PlanningTree) -> KeptSession:
    draft = draft_path(tree.worktree)
    return KeptSession(tree.held_id, tree, draft if draft.is_file() else None)


def kept_session(
    invoked_root: Path,
    config: dict,
    story_id: str,
    trees: Sequence[PlanningTree] | None = None,
) -> KeptSession | None:
    """The planning worktree holding `story_id` with its story unwritten, or None.

    The one reading of a kept planning session: `l5-plan --resume` asks it
    for the story it was named, the guard on planning a brief again asks it of
    every planning tree through `kept_sessions`, and `l5-run` asks it before a
    story with no plan waiting is run. It reads the planning trees through
    `planning_trees` and each record through `read_planning_record`, and
    decides nothing: whether the tree holds a plan, whether its record can be
    read and names a session, and whether that session is still open are each
    the caller's to ask of what is returned.
    """
    for tree in planning_trees(invoked_root, config) if trees is None else trees:
        if tree.held_id != story_id:
            continue
        if _story_committed(tree.worktree, invoked_root, config, story_id):
            continue
        return _kept(tree)
    return None


def kept_sessions(invoked_root: Path, config: dict) -> list[KeptSession]:
    """Every planning session kept with no story, in the order git lists them."""
    found = []
    for tree in planning_trees(invoked_root, config):
        if _story_committed(tree.worktree, invoked_root, config, tree.held_id):
            continue
        kept = _kept(tree)
        if kept.kept:
            found.append(kept)
    return found


def session_open(worktree: Path) -> bool:
    """Whether the planning session in `worktree` is still open.

    Asked of the planning lock the session's `l5-plan` holds until it exits,
    by taking it without waiting and giving it straight back. A lock held
    elsewhere is an open session; a lock that cannot be taken for any other
    reason says nothing either way, and is answered as not open.
    """
    lock = take_planning_lock(worktree)
    if lock.handle is None:
        return lock.held_elsewhere
    lock.release()
    return False


def kept_session_said(
    process: str,
    kept: KeptSession,
    harness_root: Path,
    invoked_root: Path,
    config: dict,
) -> list[str]:
    """What a refusal says about a kept planning session: where it is, whether
    it is still open, the draft where one is kept, and the way back.

    The way back is built from the base the kept session's record names, None
    where it names none — never from a base of the process printing it — so
    the guard on planning a brief again and `l5-run`'s refusal both print the
    base the session was planned with.
    """
    open_now = session_open(kept.worktree)
    said = [
        f"the planning session for {kept.story_id} in {kept.worktree} is "
        + ("still open" if open_now else "ended, with no story written")
    ]
    if kept.draft is not None:
        said.append(f"its draft is kept in {kept.draft}")
    said.append(go_back_sentence(
        harness_root, kept.story_id, kept.base, kept.record.brief_key,
        invoked_root, config,
    ))
    return said


# --------------------------------------------------------------------------
# The run-time approval
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    """What the run-time approval decided: whether the run goes on, and the
    status to exit with when it does not."""

    go_on: bool
    status: int = 0


def approve_waiting_plan(
    story_id: str,
    harness_root: Path,
    invoked_root: Path,
    base: str | None = None,
    stream: TextIO | None = None,
) -> Outcome:
    """Offer a plan planning left unapproved, and place it on approve and run.

    Called by `l5-run` before the run. A story with no plan waiting goes on to
    the run exactly as it always did, unless its planning worktree holds no
    plan but records a session: that story is still being planned, and is
    refused before anything runs or is written, saying whether the session is
    open or ended, naming the draft where one is kept, and giving the command
    that goes back to it. Otherwise the run refuses before asking,
    asks nothing and starts nothing when the plan carries an id other than the
    one its planning worktree holds, when more than one planning worktree
    holds a plan for the story, when there is no terminal, when a planning
    session for the story is still open, when the planning worktree holds
    anything but the session's artifacts, when the planning record cannot be
    used, when the workflow cannot be loaded, when the base or the remote
    cannot be used, or when the story branch carries a commit the base does
    not. Then a draft left beside the plan is deleted, as planning deletes one
    before its own menu, and it shows the short screen and a menu offering
    read, approve and run, and reject — the key line, which says for a plan
    that will file a brief for itself that approving files it and records its
    key, and where the plan will be placed are in the full view, which reading
    opens. A refusal for a plan carrying
    another id ends with the command that offers it: where its worktree also
    holds a plan under the held id, the held id's, which offers both together
    and needs no renaming; otherwise `RENAME_ADVICE`, naming the held id, and
    then that id's command.

    On approve and run the acts run in a fixed order: the planning worktree is stood on the
    story branch at the tip of the base, the mandate is stamped naming
    `l5-run`, the brief key is recorded, the plan is held to every plan-time
    check against that tree, a plan carrying no key — one planned from typed
    text — files a brief for itself through `own_brief.link` and is held to
    the checks again where its key was recorded, the conferring record is
    written, carrying who started the planning session as the planning record
    names them, the records
    and then the artifacts are committed, the branch is pushed and each plan is
    published onto the item its committed artifact names. The lock is
    released and the run goes on, finding the planning worktree on the story
    branch. Nothing here claims an id: the story branch's ref on the remote is
    the claim planning made, for the id the plan carries.

    Every outcome that leaves the plan uncommitted says `offer_sentence`.
    A failure stops and starts no run. Before the commits the plan is left
    uncommitted on the story branch, where the next run offers it again; after
    a failed push the commits stay on the local branch, as planning leaves
    them, and `say_held_back` says the items were left as they were. Reject,
    and the end of input, change nothing. An interrupt exits with
    `INTERRUPTED_EXIT_CODE` and undoes nothing.
    """
    process = plan_mandate.RUN_RECORDED_BY
    stream = sys.stdin if stream is None else stream
    lock: PlanningLock | None = None
    try:
        config = harness_config.load_config(invoked_root)
        trees = planning_trees(invoked_root, config)
        waiting = waiting_among(trees, invoked_root, config, story_id)
        if waiting is None:
            # A story whose planning worktree holds no plan but records a
            # session is still being planned: its session ended with a draft and
            # no story, or is still open. Refused before anything runs or is
            # written, naming the way back to it. Every other story with no plan
            # waiting goes on exactly as it always did, a record that cannot be
            # read or names no session among them.
            kept = kept_session(invoked_root, config, story_id, trees)
            if kept is None or not kept.kept:
                return Outcome(True)
            named = brief_key_field.story_name(
                story_id, kept.record.brief_key or "", kept.record.brief_label
            )
            return Outcome(False, story_coordinator.refuse(
                f"l5-run will not run {named}, because it is still being planned:",
                kept_session_said(process, kept, harness_root, invoked_root, config),
                "Its plan is not written yet, so there is nothing to approve or "
                "run. Nothing was run, written, committed or pushed.",
            ))
        # Every line below names the story brief-first, through the one name
        # composition, from the key the planning record holds: the plan
        # itself carries none until it is approved.
        early = read_planning_record(waiting.worktree)
        named = brief_key_field.story_name(
            story_id, early.brief_key or "", early.brief_label
        ) if early.present and not early.problems else story_id
        command = plan_run_offer.run_command(harness_root, story_id, base)
        sentence = offer_sentence(harness_root, story_id, base)
        refusing = f"l5-run will not offer the plan for {named} for approval:"
        nothing = "Nothing was written, committed or pushed, and no run was started."
        if waiting.refused:
            # A plan beside its worktree's own held-id plan is already offered,
            # together with that one, by running the held id. A plan in a
            # worktree holding no plan under its held id is offered only once
            # it carries that id, and then by running it, not the one run here.
            # Copies in several worktrees are offered by running this id again
            # once only one is left.
            if waiting.offered_under:
                advice = (
                    f"Running {waiting.offered_under} offers this plan together "
                    f"with the plan carrying {waiting.offered_under}, so nothing "
                    f"needs renaming; "
                    f"{offer_sentence(harness_root, waiting.offered_under, base)}"
                )
            elif waiting.must_carry:
                advice = (
                    f"{RENAME_ADVICE} {waiting.must_carry} and give it "
                    f"that id, and then, "
                    f"{offer_sentence(harness_root, waiting.must_carry, base)}"
                )
            else:
                advice = (
                    f"A plan is offered from exactly one planning worktree; move "
                    f"or remove the other copies, and run {command} again."
                )
            return Outcome(False, story_coordinator.refuse(
                refusing,
                list(waiting.refused),
                f"{advice} {nothing}",
            ))
        if not plan_run_offer.can_prompt(stream):
            return Outcome(False, story_coordinator.refuse(
                f"l5-run found the plan for {named} waiting for approval, and "
                f"there is no terminal here to ask at:",
                [
                    f"{path} is in the planning worktree {waiting.worktree}, "
                    f"uncommitted"
                    for path in waiting.artifacts
                ],
                f"Only a person at a terminal can approve a plan, so {sentence} "
                f"{nothing}",
            ))
        lock = take_planning_lock(waiting.worktree)
        if lock.handle is None:
            found = (
                [f"a planning session for {named} is still open in {waiting.worktree}"]
                if lock.held_elsewhere
                else [lock.problem]
            )
            return Outcome(False, story_coordinator.refuse(
                refusing, found,
                f"Let the planning session finish, or the other approval end, "
                f"and run {command} again. {nothing}",
            ))
        session = {path.relative_to(waiting.worktree).as_posix() for path in waiting.artifacts}
        others = [path for path in _changed_paths(waiting.worktree) if path not in session]
        if others:
            return Outcome(False, story_coordinator.refuse(
                refusing,
                [f"{path} is changed in {waiting.worktree}" for path in others],
                f"An approval commits the session's artifacts and nothing else, "
                f"so the planning worktree has to hold nothing else. Commit, move "
                f"or remove what is listed and run {command} again. {nothing}",
            ))
        record = read_planning_record(waiting.worktree)
        if record.problems:
            return Outcome(False, story_coordinator.refuse(
                refusing, list(record.problems),
                f"The planning record says which workflow the plan is checked "
                f"against, and one that cannot be read is not guessed past. "
                f"Repair or remove it and run {command} again. {nothing}",
            ))
        as_read = read_plans(waiting.artifacts)
        plans = [
            with_brief(plan, record.brief_key, record.brief_label)
            if record.present else plan
            for plan in as_read
        ]
        own = next(plan for plan in plans if plan.story_id == story_id)
        if record.present:
            selected = record.workflow
            source = "which the planning record names"
        elif own.workflow:
            selected = own.workflow
            source = "which the plan names, because there is no planning record"
        else:
            selected = harness_config.configured_workflow(config)
            source = (
                "the workflow the target configures, because there is no "
                "planning record and the plan names none"
            )
        try:
            workflow = harness_config.load_workflow(harness_root, selected, config)
        except harness_config.UnknownWorkflow as unknown:
            return Outcome(False, story_coordinator.refuse_unknown_workflow(unknown))
        except harness_config.UnresolvedWorkflowToken as unresolved:
            return Outcome(
                False, story_coordinator._refuse_unresolved_workflow_token(unresolved)
            )
        resolved_base = story_coordinator.resolve_base(invoked_root, config, base)
        if git_process.git(invoked_root, "rev-parse", "--verify", f"{resolved_base}^{{commit}}").returncode != 0:
            return Outcome(False, story_coordinator._refuse_base(
                resolved_base,
                [f"the base {resolved_base} does not resolve to a commit in {invoked_root}"],
            ))
        # A base the developer named is not refreshed: the leg of the check
        # that reads the refreshed ref is not asked of a declared base, so
        # nothing is refused about a refresh that was not made.
        refresh = (
            story_coordinator.refresh_base(invoked_root, resolved_base)
            if base is None else ""
        )
        if refresh:
            return Outcome(False, story_coordinator._refuse_base(resolved_base, [refresh]))
        base_found = story_coordinator.base_problems(
            invoked_root, resolved_base, base is not None, from_head=False
        )
        if base_found:
            return Outcome(False, story_coordinator._refuse_base(resolved_base, base_found))
        remote = git_remote.resolve(invoked_root)
        # Remotes git could not list are answered by the reachability check as
        # an unreachable remote, and refused as one, rather than read as a
        # repository with no remote.
        unreachable = story_ids.remote_unreachable(invoked_root, remote)
        if unreachable:
            return Outcome(False, story_coordinator.refuse(
                f"l5-run could not reach {remote or 'the remote'}, where the "
                f"plan for {named} would be pushed:",
                [unreachable],
                f"An approved plan is pushed before its run starts, so an "
                f"unreachable remote refuses the approval. {nothing}",
            ))
        carried = _branch_problems(invoked_root, remote, waiting.branch, resolved_base)
        if carried:
            return Outcome(False, story_coordinator.refuse(
                refusing, carried,
                f"The plan is placed on {waiting.branch} at the tip of "
                f"{resolved_base}, which would lose what is listed, so nothing "
                f"is moved. {nothing}",
            ))

        details = {
            plan.path: [
                _key_line(
                    plan, record, files_own_brief=own_brief.files_anything(config)
                )
            ]
            for plan in as_read
        }
        placement = [
            f"approving commits the plan on {waiting.branch} at the tip of "
            f"{resolved_base}, pushes it to {remote or 'no remote'} and starts "
            f"the run.",
            f"it is checked against the workflow {selected}, {source}.",
        ]
        # A draft left beside the plan — l5-plan ended between the session's end
        # and its own deletion of the draft, or that deletion failed — is
        # deleted here as planning deletes it, before the menu, because approve
        # and run starts the run in this same worktree and a run must never read
        # a draft the plan replaced. One that cannot be deleted is said, and the
        # approval goes on.
        undeleted = remove_draft(waiting.worktree)
        if undeleted:
            print(f"{process}: {undeleted}; the approval goes on.")
        # The menu here offers no approve-and-exit, because approving already
        # starts the run; the key line and the placement lines are the full
        # view's, so the short screen says what it says at planning.
        choice = approve(
            process,
            plans,
            offered=RUN_TIME_MENU,
            details=details,
            placement=placement,
            stream=stream,
        )
        if choice != APPROVE_AND_RUN:
            print(
                f"{process}: rejected; stamped nothing, committed nothing, "
                f"pushed nothing and started no run."
            )
            print(f"{process}: the plan is still in {waiting.worktree}; {sentence}")
            return Outcome(False, 1)
        approved_at = time.time()
        artifacts = list(waiting.artifacts)
        left = (
            f"{process}: committed nothing, pushed nothing and started no run; "
            f"the plan is in {waiting.worktree}; {sentence}"
        )
        moved = worktrees.stand_on_branch(waiting.worktree, waiting.branch, resolved_base)
        if moved:
            return Outcome(False, story_coordinator.refuse(
                f"l5-run could not place the plan for {named} on "
                f"{waiting.branch} at {resolved_base}:",
                moved,
                f"The plan is still in {waiting.worktree}; {sentence} {nothing}",
            ))
        conferred: list = []
        if not stamp(
            process,
            waiting.worktree,
            artifacts,
            conferred,
            discarding=any(plan.carries_a_mandate for plan in plans),
            now=approved_at,
            names=names_of(plans),
        ):
            print(left)
            return Outcome(False, 1)
        if record.present:
            record_keys(
                process, artifacts, record.brief_key, record.brief_label,
                names=names_of(plans),
            )
        if not validate(
            artifacts, workflow["stages"], waiting.worktree, harness_root, selected
        ):
            print(left)
            return Outcome(False, 1)
        # A plan planned from typed text, carrying no key, files a brief for
        # itself here — once every plan-time check has passed, so a plan the
        # checks refuse files nothing, and before the conferring record and
        # the commit, so the artifact committed and pushed carries the key.
        # An artifact a key was recorded on is held to the checks again, and
        # every line after this names the story by its new brief.
        linked = own_brief.link(
            process, artifacts, config, waiting.worktree, harness_root,
            names=names_of(plans),
        )
        if linked:
            if not validate(
                artifacts, workflow["stages"], waiting.worktree, harness_root,
                selected,
            ):
                print(left)
                return Outcome(False, 1)
            plans = renamed(plans, linked)
        if not record_conferrals(
            process, waiting.worktree, config, conferred, names=names_of(plans),
            planning_starter=record.starter,
        ):
            print(left)
            return Outcome(False, 1)
        if not commit(process, waiting.worktree, config, artifacts, conferred, harness_root):
            print(
                f"{process}: started no run; what was committed is on "
                f"{waiting.branch} in {waiting.worktree}."
            )
            return Outcome(False, 1)
        if not push(process, waiting.worktree, remote):
            say_held_back(process, artifacts, config, waiting.worktree,
                          names=names_of(plans), remote=remote)
            print(f"{process}: started no run.")
            return Outcome(False, 1)
        publish(process, artifacts, config, waiting.worktree, names=names_of(plans),
                remote=remote)
        return Outcome(True)
    except KeyboardInterrupt:
        print(
            f"{process}: interrupted. Whatever had already been committed and "
            f"pushed stands; nothing after the interrupt was done, and no run "
            f"was started."
        )
        return Outcome(False, INTERRUPTED_EXIT_CODE)
    finally:
        if lock is not None:
            lock.release()


def renamed(plans: Sequence[Plan], linked: Sequence[Path]) -> list[Plan]:
    """`plans`, each one a key was just recorded on named by that key.

    Read back off the artifact, through the one reader, so the name every line
    after the link gives a story is the name its artifact now carries.
    """
    keyed = {plan.path: plan for plan in read_plans(linked)}
    return [
        with_brief(plan, keyed[plan.path].brief_key, keyed[plan.path].brief_label)
        if plan.path in keyed and not plan.brief_key else plan
        for plan in plans
    ]


def with_brief(plan: Plan, key: str | None, label: str = "") -> Plan:
    """`plan` named by the brief it was planned from, where it carries no key yet.

    A plan is approved before its key is recorded on it, so the screen asking
    for that approval names it by the key the session or the planning record
    holds. A plan already carrying a key keeps it and gains no label, as
    recording does; nothing here writes to the artifact.
    """
    if plan.brief_key or not key:
        return plan
    return replace(plan, brief_key=key, brief_label=label or "")


def _key_line(plan: Plan, record: PlanningRecord, *, files_own_brief: bool) -> str:
    """The brief key an artifact will carry once approved, and why that one.

    `plan` is the artifact as read, before `with_brief` named it by the
    record's key, so a key it already carries is told apart from one the
    planning record will give it. `files_own_brief` is whether the target
    configures a sync job (an adapter or a sync command) a story's own brief
    could be sent by.

    Where the artifact carries no key, the planning record names none, the
    artifact carries the own_brief block and the target configures a sync
    command, the line also says what approving does about that: it files a
    brief for the story on the tracker and records on the plan the key that
    brief lands under, and where the tracker cannot be reached the plan is
    committed without one and l5-run tries again when the story's run
    completes — the acts `own_brief.link` performs after the answer. Every
    other artifact is told only which key it carries or will carry.
    """
    named = record.brief_key if record.present else None
    if plan.brief_key and named and named != plan.brief_key:
        return (
            f"keeps the brief key {plan.brief_key} it already carries; the "
            f"planning record names {named}."
        )
    if plan.brief_key:
        return f"carries the brief key {plan.brief_key}."
    if named and record.brief_label:
        return (
            f"will carry the brief key {named} ({record.brief_label}), which "
            f"the planning record names, recorded with its label."
        )
    if named:
        return (
            f"will carry the brief key {named}, which the planning record "
            f"names; the record holds no label, so none is recorded."
        )
    if plan.carries_own_brief and files_own_brief:
        held = (
            "the planning record names none" if record.present
            else "there is no planning record to name one"
        )
        return (
            f"carries no brief key, and {held}; approving files a brief for "
            f"this story on the tracker, composed from the plan and its "
            f"{own_brief.BLOCK} block, and records on the plan the key that "
            f"brief lands under — or, where the tracker cannot be reached, "
            f"commits the plan without one, and l5-run tries again when the "
            f"story's run completes."
        )
    if record.present:
        return "carries no brief key, and the planning record names none."
    return "carries no brief key, and there is no planning record to name one."
