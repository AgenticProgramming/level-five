"""The decision behind the mandate stamp, kept out of the scripts.

Every function here returns what happened rather than printing it, exactly as
`plan_commit` and `plan_validation` do: the caller decides the wording, and
this module decides nothing about it. The one thing printed here is the
approval menu's prompt, handed in by its caller word for word, because asking
again on an empty answer, or on one naming no choice on offer, means printing
the prompt again from inside the loop that reads the answers.

What a mandate is and what a run does with it is declared in
schemas/story.schema.json and resolved by the coordinator. What this module
adds is the other half of that contract: the block is written by the harness
process that observed the authorizing act, and never by an agent. So an
artifact that arrives from a session already carrying one is refused rather
than trusted — the rule that a required output must be written by the attempt
that ran, applied to an output no attempt is asked for. Nothing here lets a
stage prompt, a stage output or a planning session supply the block.

What the observing process observes is the developer choosing an approving
number from the approval menu, and two processes observe it: `l5-plan`, which
offers the menu when a planning session ends, and `l5-run`, which offers it
when it finds a plan that planning left unapproved. Both read the answer
through `menu_choice` below, and that choice is the whole of the evidence
behind a block, so each block and each conferring record names which of the
two saw it. `l5-plan` also reads, through the same reader, the question it asks
when a planning session ends with a draft and no story; nothing chosen there
keeps the draft, and nothing chosen there is an approval. Nothing else here
reads a stream, and `confer` reads none at all,
so a process holding a recorded approval of some other kind confers through
the same seam without prompting.

The conferring record goes into the declared harness-scoped log through the
coordinator's own per-log append, with the history directory passed
explicitly. That seam is what this module needed and did not have:
`append_event` takes a run directory as its first argument, and a process that
observes an authorizing act has no run. Factoring the append out was the
answer rather than giving this module a second way of writing a declared log.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, TextIO, TypeVar

import git_process
import git_words
import harness_config
import launching
import local_time
import plan_run_offer
import requester
import story_coordinator

#: The key the block is written under, and the only line this module looks for
#: when deciding whether a session wrote one of its own.
MANDATE_KEY = "mandate"

#: What planning records itself as when it observes the approval at the end of
#: its session. It is the process that observed the act, never the agent that
#: wrote the body around it, and it is what a caller naming no process gets,
#: because planning confers on every path but the run-time approval's.
RECORDED_BY = "l5-plan"

#: What the run records itself as when it observes the approval of a plan that
#: planning left unapproved.
RUN_RECORDED_BY = "l5-run"

#: The event kind the conferring record carries. What routes it is the enum in
#: schemas/cross-run-history.schema.json that names it; nothing here decides
#: which log it reaches.
CONFERRED_EVENT = "mandate-conferred"

#: The form the block's timestamp is written in: another name for the one
#: `local_time.FORMAT` declares, which events.log and execution-history.json
#: are written in too, so a timestamp in the block and a timestamp in the log
#: are one form rather than two.
TIMESTAMP_FORMAT = local_time.FORMAT

#: Whatever a menu's caller has its answers name.
T = TypeVar("T")

#: The command the developer is handed on macOS and Linux on a rejection, so
#: the artifacts left in the tree can be removed with one command rather than
#: by hand. Handed over rather than acted on, following PAUSE_UNDO_COMMAND: a
#: rejection deletes nothing, and a destructive default would belong behind a
#: flag this adds none of. The whole hint, every path quoted and PowerShell's
#: own command on Windows, is `launching.removal_hint`.
REMOVE_COMMAND = launching.POSIX_REMOVE_COMMAND


@dataclass(frozen=True)
class Mandate:
    """One conferral: what was observed, or why nothing was.

    `stamped` is whether the block was appended. When it is false, `detail`
    says why and the artifact on disk is untouched — this module never
    rewrites, repairs or removes an artifact except where the developer has
    just authorized the discard, and never appends twice.

    `discarded_block` is whether that conferral removed a block that was never
    committed — one the session wrote, or one an earlier approval stamped
    before something stopped the plan's commit. It is what the conferring record says
    so a reader of the log can tell a conferral onto a clean artifact from one
    the developer approved with such a block in front of them.

    `recorded_by` is the process that observed the approval, and it is what
    both the block and the conferring record name, taken from this one value
    so the two cannot disagree.
    """

    path: Path
    story_id: str
    source_kind: str
    conferred_by: str
    conferred_at: str
    stamped: bool
    detail: str
    discarded_block: bool = False
    recorded_by: str = RECORDED_BY


def menu_choice(stream: TextIO, prompt: str, answers: Mapping[str, T]) -> T | None:
    """The choice the developer on `stream` names, asking until one is named.

    `answers` maps each answer on offer — a choice's number — to the choice it
    names; the menu itself is the caller's. `prompt` is printed, whole and word
    for word as the caller composed it, before each read. An empty or
    whitespace-only reply, and one naming no choice on offer, prints it again
    and reads again, so nothing is chosen by a slip of the keyboard; and a read
    that reaches the end of input chooses nothing and is not asked again,
    because nothing more can arrive. Choosing nothing is never an approval and
    never removes anything: the approval menu's caller reads it as a
    rejection, and the caller of the question asked when a planning session
    ends with a draft and no story reads it as keeping the draft.

    No answer is a default, so this replaced the yes-or-no reader that stood
    here under another name, and a caller written for that one fails at once
    rather than waiting on a reply it will never send.

    A stream that is not a terminal chooses nothing *without reading*, and
    without prompting — the same one-directional bias `can_prompt` already
    takes, reused rather than spelled a second time here.
    """
    if not plan_run_offer.can_prompt(stream):
        return None
    while True:
        print(prompt, end="", flush=True)
        reply = stream.readline()
        if reply == "":
            return None
        answer = reply.strip()
        if answer in answers:
            return answers[answer]


def strip_mandate(text: str) -> str:
    """The artifact without its block, and with every other byte where it was.

    By line extent — the key line and the indented region beneath it — never by
    parsing and re-serialising, which would reformat everything the session
    wrote in order to remove four lines of it.

    A blank line and a full-line comment are held rather than decided on when
    they are met, because either can be inside the block or after it: held
    lines are discarded once another indented line proves the block continues,
    and written back out once a top-level key or the end of the file proves it
    did not. So a block ending the file, one followed by another top-level key,
    and one carrying blank or comment lines of its own all come out with the
    rest of the artifact untouched.
    """
    lines = text.splitlines(keepends=True)
    kept: list[str] = []
    index = 0
    while index < len(lines):
        if not _opens_the_block(lines[index]):
            kept.append(lines[index])
            index += 1
            continue
        index += 1
        held: list[str] = []
        while index < len(lines):
            line = lines[index]
            if _undecided(line):
                held.append(line)
                index += 1
                continue
            if line.startswith((" ", "\t")):
                held = []
                index += 1
                continue
            break
        kept.extend(held)
    return "".join(kept)


def _opens_the_block(line: str) -> bool:
    content = line.rstrip("\r\n")
    return content.rstrip() == f"{MANDATE_KEY}:" or content.startswith(
        f"{MANDATE_KEY}: "
    )


def _undecided(line: str) -> bool:
    content = line.strip()
    return content == "" or content.startswith("#")


def carries_a_mandate(text: str) -> bool:
    """Whether an artifact already carries a block at the top level.

    What the block is depends on when this is asked. At planning it can only be
    the session's: the artifact has just been written, so any block in it came
    from the session that wrote the body. At run time it may also be one an
    earlier approval stamped before the plan's commit was stopped, which left
    the stamped artifact uncommitted for the run to offer again. Read as a
    top-level key, because that is where the declaration puts it and where the
    parse would find it.
    """
    return any(
        line.rstrip() == f"{MANDATE_KEY}:" or line.startswith(f"{MANDATE_KEY}: ")
        for line in text.splitlines()
    )


def block(
    conferred_by: str, conferred_at: str, recorded_by: str = RECORDED_BY
) -> str:
    """The block as the artifact dialect writes it.

    A source of kind human and no id, because a human is where a resolution
    walk ends and there is nothing further to follow. Composed here so the text
    appended to an artifact and the fields the record carries come from one
    place. `recorded_by` is the process that observed the approval.
    """
    return (
        f"\n{MANDATE_KEY}:\n"
        f"  source:\n"
        f"    kind: {story_coordinator.HUMAN}\n"
        f"  conferred_at: {conferred_at}\n"
        f"  conferred_by: {conferred_by}\n"
        f"  recorded_by: {recorded_by}\n"
    )


def confer(
    path: Path,
    target_root: Path,
    now: float | None = None,
    *,
    discarding: bool = False,
    recorded_by: str = RECORDED_BY,
) -> Mandate:
    """Append a mandate to one artifact, or report why nothing was appended.

    This neither prompts nor reads any stream. What it is handed is a decision
    already taken — `now` is when the authorizing act was observed,
    `discarding` says the developer was shown a block that was never committed
    and approved anyway, and `recorded_by` is the process that saw them do it —
    so a process that observed an act some other way confers through exactly
    this seam.

    Two things refuse, and neither touches the artifact: an artifact already
    carrying a block the caller has not authorized discarding, and a target
    whose git identity cannot say who conferred anything. That identity is
    the target repository's own, read through `requester.git_identity`, so the
    person the harness records is the person git would record for the commit
    this act produces; the reader refuses nothing, and the refusal is this
    function's, because recording an act with nobody attached to it would be a
    block that resolves to a human who is not named. Otherwise the block
    is appended to the text the session wrote, leaving every byte of it in
    place, and what was written is returned so the caller can record it.
    """
    story_id = path.stem
    text = path.read_text(encoding="utf-8")
    conferred_at = local_time.written(now)
    discarded = False
    if carries_a_mandate(text):
        if not discarding:
            return Mandate(
                path,
                story_id,
                "",
                "",
                "",
                False,
                f"the artifact already carries a {MANDATE_KEY} block, and a "
                f"block this process did not write is a block nothing "
                f"observed",
            )
        # The developer was shown the block and approved its discard, so the
        # write happens here rather than in the script: the scan that holds
        # `report` to writing nothing is what keeps the observing process's
        # writes in one module.
        text = strip_mandate(text)
        discarded = True
    conferred_by = requester.git_identity(target_root)
    if not conferred_by:
        return Mandate(
            path,
            story_id,
            "",
            "",
            "",
            False,
            "the target repository's git identity names nobody, so there is "
            "no human to record as having conferred anything",
        )
    ending = "" if text.endswith("\n") else "\n"
    path.write_text(
        text + ending + block(conferred_by, conferred_at, recorded_by),
        encoding="utf-8", newline="\n",
    )
    return Mandate(
        path,
        story_id,
        story_coordinator.HUMAN,
        conferred_by,
        conferred_at,
        True,
        "",
        discarded,
        recorded_by,
    )


def record(
    target_root: Path,
    config: dict,
    conferred: Mandate,
    planning_starter: requester.Requester | None = None,
) -> Path:
    """Write the conferring record into the declared log, and say where.

    Through the coordinator's own per-log append, with the history directory
    resolved exactly as a run resolves it and passed explicitly, because this
    process has no run directory to resolve one from. What reaches which log is
    read off schemas/cross-run-history.schema.json: this builds an entry
    carrying the kind that declaration names and hands it over, so no condition
    here decides where it goes.

    The recording process is the one `conferred` carries, which is the one the
    block names, so the record and the block say the same process saw the act.
    Both callers write this only once the stamped artifact has passed every
    plan-time check, so a plan the checks refuse leaves no record behind.

    `planning_starter` is who started the planning session the plan came from,
    as that session's planning record names them, and is written beside the
    rest as `planning_started_by` and its source as
    `planning_started_by_source`: the planning record goes with its worktree,
    and this record is what outlives it. The identity is left out where no
    identity was given, and both are left out where the planning record names
    no starter — one written before the field existed, or none at all — so a
    record carrying neither is one nothing said the starter of. It changes
    neither who conferred the mandate nor whether one was conferred.
    """
    directory = harness_config.history_dir(target_root, config)
    entry: dict = {
        "event": CONFERRED_EVENT,
        "timestamp": conferred.conferred_at,
        "conferred_by": conferred.conferred_by,
        "source_kind": conferred.source_kind,
        "recorded_by": conferred.recorded_by,
        "discarded_session_block": conferred.discarded_block,
    }
    if planning_starter is not None and planning_starter.source:
        if planning_starter.identity:
            entry["planning_started_by"] = planning_starter.identity
        entry["planning_started_by_source"] = planning_starter.source
    story_coordinator.append_history_records(
        directory, entry, conferred.story_id, [],
    )
    return directory


@dataclass(frozen=True)
class Commit:
    """What committing the conferring records did, or why it did nothing."""

    paths: tuple[str, ...]
    subject: str
    committed: bool
    detail: str


def commit_records(target_root: Path, directory: Path, conferred) -> Commit:
    """Commit the conferring records this process wrote, before the artifacts.

    The cross-run history is versioned, so a record left in the working tree is
    a file the next thing to stage everything would absorb — and, sooner than
    that, a dirty tree the run approve and run starts in the planning worktree,
    or a later l5-run, would be refused for. So the record is committed here
    rather than left for someone to notice.

    It is not `plan_commit`'s to commit and the division is not arbitrary: that
    module commits what the *session* produced, decided by what appeared under
    the stories directory, and composes a subject naming the stories it found.
    A conferring record is produced by this process rather than by the session,
    so it is neither one of those artifacts nor nameable by that subject.

    It is committed *before* the artifacts, so the artifact commit is still the
    branch tip and still says what it said: a reader of the log meets `Plan
    story-NNN` where they always did, with the record it rests on beneath it.
    Nothing here amends, resets or pushes, and only the paths named are staged.

    What is staged is the segment file the record was written to — each
    story's own segment of the history, resolved through the same writer-side
    resolver the append took — so what is committed is what was written.
    """
    conferred = list(conferred)
    paths = tuple(
        sorted(
            {
                (
                    harness_config.history_segment(directory, one.story_id) / log
                ).relative_to(target_root).as_posix()
                for one in conferred
                for log in _logs_holding([one])
            }
        )
    )
    ids = ", ".join(sorted({one.story_id for one in conferred}))
    subject = f"Record the mandate conferred for {ids}"
    if not paths:
        return Commit((), subject, False, "no conferring record was written")
    staged = git_process.git(target_root, "add", "--", *paths)
    if staged.returncode != 0:
        return Commit(paths, subject, False, git_words.said(
            staged, f"git add exited {staged.returncode}"))
    committed = git_process.git(target_root, "commit", "-m", subject, "--", *paths)
    if committed.returncode != 0:
        return Commit(paths, subject, False, git_words.said(
            committed, f"git commit exited {committed.returncode}"))
    return Commit(paths, subject, True, "")


def _logs_holding(conferred) -> set[str]:
    """The declared logs a conferring record reaches, read off the declaration.

    Asked of the same projection the append took, so what is committed is what
    was written: a log the declaration stops naming for this kind stops being
    staged with no change here.
    """
    declarations = story_coordinator.history_log_declarations()
    return {
        log
        for log, declaration in declarations.items()
        for one in conferred
        if story_coordinator.history_record(
            {"event": CONFERRED_EVENT, "timestamp": one.conferred_at},
            [],
            one.story_id,
            declaration,
        )
        is not None
    }
