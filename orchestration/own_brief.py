"""The brief a story planned from typed request text files for itself.

A story planned from a brief already filed has an item on the tracker for its
whole life: the plan is published onto it, it moves as the work does, and it
closes when the story merges. A story planned from typed text had none, so it
was invisible on the board from plan to merge. This module gives it one. When
the developer approves such a plan, the harness composes a brief for the story
from the plan itself — its title, its description's plain-English opening, the
workflow it names and the files its scope modifies — together with a short
classification the planner writes into the plan's own_brief block, files it,
offers that one brief to the tracker at once, resolves the reference it landed
under to the tracker's canonical key and label, and records both on the plan
before it is committed. From then on the story behaves exactly as one planned
from a filed brief does.

**Where the tracker cannot be reached at approval**, the plan is committed and
pushed without a key, and `complete` below tries again when l5-run's run of the
story ends completed: it composes the same brief from the committed plan, files
it or finds it already filed, records the key on the plan in a commit of its
own, pushes the story branch, publishes the plan onto the item and then moves
it to ready to merge, in a question of its own. Nothing is attempted before a
resume, at an escalation or at a pause, and the coordinator's run never edits
the plan that governs it.

**One composition, read by four callers.** `compose` is the only function that
turns a plan into its brief, and the plan-time check, both approval places and
the completion attempt all call it. Because every field it composes comes from
the committed plan, the brief composed at approval and the one composed when
the run completes have the same identity, and so the same filing key,
whichever clone composes them — which is what lets the sync command, idempotent
on that key, land the second filing on the item the first one made.

**Nothing here restates a rule.** The brief is held to its shape, its list of
kinds and its workflow through `brief_filing.brief_refusal`, filed through
`brief_filing.file_brief` — the one filing path a brief filed by hand takes —
and sent by `file_and_send` below through the sweep seam's drain asked about
that one key, read back through the queue's own reader of a landed entry's
reference, resolved through `brief_fetch.resolve`,
and recorded, committed, pushed and published through `plan_approval`'s
wrappers. The reference a filing lands under is passed on unparsed, and nothing
decides anything from its form.

**Nothing here refuses, unwinds or changes an exit status.** Every way the
filing can fail — no reference, a reference that cannot be resolved, a key that
cannot be recorded — is one printed line naming the story and the reason, and
the plan goes on to be checked, committed, pushed and offered exactly as it
would have. A target whose tracker block names no adapter and which
configures no sync command files nothing and is told nothing, as a target
that files nothing always has been.

`plan_approval` imports this module, and this module reaches `plan_approval`
only inside the two functions that need its wrappers, so the two can import
each other without a cycle; `plan_validation` imports it for the block check.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import brief_fetch
import brief_filing
import brief_key
import harness_config
import outbox
import outbox_sweep
import story_brief
import story_coordinator
import tracker

#: The block a plan carries its own brief's classification in, spelled once in
#: the module that spells the key it leads to.
BLOCK = brief_key.OWN_BRIEF_FIELD

#: The fields the planner writes into the block, each the brief schema's field
#: of the same name, and the one it may leave out.
FIELDS = ("slug", "category", "severity", "confidence", "effort")
AREA = "area"

#: The sync command a filing is sent through where no adapter is named. A
#: target configuring neither files nothing for a story and is told nothing;
#: whether either is configured is the tracker seam's answer.
SYNC_COMMAND_KEY = "sync_command"

#: What the wait the filing announces is worth, said beside the line that
#: announces it, so a developer watching the terminal can tell a bounded wait
#: from a hang. It is stated in the terms the bounds are configured in rather
#: than as a number of seconds, as story_coordinator's OUTBOX_SWEEP_COST states
#: the sweep's: each bound is a target's to configure, and a filing offered once
#: before waits out the sync command's a second time. The sync command runs
#: unless the brief turns out to be filed already. The filed-query command is
#: named only as running where one is configured, and as running again about
#: fewer paths, since each of those runs has a timeout of its own.
FILING_COST = (
    "this runs the filed-query command where one is configured, again about "
    "fewer paths where its answer is not whole, and then the sync command, "
    "each run under its own timeout"
)

#: The process the completion attempt speaks as.
COMPLETION_PROCESS = "l5-run"

#: The subject of the one commit the completion attempt makes. It leads with
#: none of the shapes the coordinator's readers take for a completion, an
#: escalation, a pause or a mid-run commit, and does not begin with the story
#: id, so a search for a story's commits still finds one completion apiece.
RECORD_SUBJECT = "Record the brief key of {story_id}: {key}"


def block_of(story: dict | None) -> dict | None:
    """The plan's own_brief block, or None where it carries none."""
    block = (story or {}).get(BLOCK)
    return block if isinstance(block, dict) else None


def files_anything(config: dict) -> bool:
    """Whether a brief could be sent anywhere: the tracker seam's answer.

    True where the `tracker` block names an adapter or a `sync_command` is
    configured; false where neither is, and where the seam refuses the
    configuration, since then nothing would be filed.
    """
    return tracker.configured(config, tracker.SYNC)


#: How many of a description's paragraphs are its plain-English opening.
OPENING_PARAGRAPHS_MAX = 3


def opening_paragraphs(story: dict | None) -> list[str]:
    """A description's opening paragraphs, each on one line, from a parse.

    The brief a story files for itself opens with the plan's plain-English
    opening, which it takes from the one reading of the artifact `compose` is
    handed. The description is split on blank lines and at most the first
    three non-empty paragraphs are returned, each whole — nothing is cut — with
    its whitespace runs collapsed so it reads as one line. Until story-262 this
    lived in `story_coordinator` for the approval screen, which no longer shows
    the opening; the brief is now its only reader.

    Read defensively: an absent parse, a parse carrying no story mapping, and
    a description that is not a string all answer with an empty list, and the
    fault is the validation's to report.
    """
    if not isinstance(story, dict):
        return []
    inner = story.get("story")
    if not isinstance(inner, dict):
        return []
    description = inner.get("description")
    if not isinstance(description, str):
        return []
    paragraphs = [
        " ".join(block.split()) for block in re.split(r"\n\s*\n", description)
    ]
    return [paragraph for paragraph in paragraphs if paragraph][
        :OPENING_PARAGRAPHS_MAX
    ]


def compose(story: dict | None, config: dict) -> tuple[dict | None, str]:
    """The brief a parsed plan files for itself, or the reason there is none.

    Returns `(brief, problem)`. The title is the story's title; the body is its
    description's plain-English opening followed by a sentence naming the
    story it was filed for; the workflow is the one the story names, or the
    target's configured workflow where it names none; the paths are the plan's
    scope.modify entries as bare paths; and the slug, category, severity,
    confidence, effort and area are the block's, the severity as an integer
    where it is written as a digit. A value the block carries wrongly is
    passed on as it is, so the brief's own checks name the field.
    """
    block = block_of(story)
    if block is None:
        return None, f"the plan carries no {BLOCK} block"
    inner = (story or {}).get("story")
    inner = inner if isinstance(inner, dict) else {}
    story_id = inner.get("id") if isinstance(inner.get("id"), str) else ""
    title = inner.get("title") if isinstance(inner.get("title"), str) else ""
    opening = "\n\n".join(opening_paragraphs(story))
    filed_for = (
        f"Filed by the harness for {story_id}, the story planned from typed "
        f"request text that this brief follows; the story's artifact in the "
        f"repository is what runs."
    )
    body = f"{opening}\n\n{filed_for}" if opening else filed_for
    workflow = inner.get("workflow")
    if not isinstance(workflow, str) or not workflow:
        workflow = harness_config.configured_workflow(config)
    scope = (story or {}).get("scope")
    modify = scope.get("modify") if isinstance(scope, dict) else None
    paths = list(story_brief.bare_paths({"paths": modify or []}))
    brief = {"title": title, "body": body, "workflow": workflow, "paths": paths}
    for field in FIELDS:
        if field in block:
            brief[field] = block[field]
    severity = brief.get("severity")
    if isinstance(severity, str) and severity.strip().isdigit():
        brief["severity"] = int(severity.strip())
    area = block.get(AREA)
    if isinstance(area, str) and area.strip():
        brief[AREA] = area.strip()
    return brief, ""


def block_problems(story: dict | None, root: Path, harness_root: Path,
                   config: dict | None = None) -> list[str]:
    """What the plan-time check refuses an artifact's own_brief block for.

    A plan carrying no block, and one already carrying a brief key, have
    nothing to check: the first is said at approval rather than refused, and
    the second is never filed for. Otherwise the block is composed with its
    plan into the brief and held to the checks a brief filed by hand is held
    to before dedupe — its shape, a kind the list records as replaced, a
    workflow the harness defines — through `brief_filing.brief_refusal`, so
    the rules are stated once. The problem names the field that failed.
    """
    if brief_key.key_of(story) or block_of(story) is None:
        return []
    if config is None:
        try:
            config = harness_config.load_config(Path(root))
        except (OSError, ValueError):
            config = {}
    brief, problem = compose(story, config)
    if brief is None:
        return [f"$.{BLOCK}: {problem}"]
    refused = brief_filing.brief_refusal(brief, config, Path(root), harness_root)
    if refused is None:
        return []
    said = f": {refused.detail}" if refused.detail else ""
    return [
        f"$.{BLOCK}: the brief this story would file for itself, composed "
        f"from this block and the plan, would be refused ({refused.outcome})"
        f"{said}"
    ]


@dataclass(frozen=True)
class Sent:
    """What filing one brief and offering it to the tracker at once came to.

    `reference` is what the entry is landed under — whether this filing landed
    it or an earlier one had — passed on exactly as the transport recorded it,
    or the tracker's own key for an item it reported the brief already filed
    as, where no entry here names one,
    and `reason` is why there is none where it is empty. `filing` is the
    outcome of the filing itself, and `key` the entry the reference was read
    from. Nothing here decides anything from the reference's form.
    """

    filing: brief_filing.Outcome
    reference: str = ""
    reason: str = ""
    key: str = ""

    @property
    def landed(self) -> bool:
        return bool(self.reference)


def file_and_send(brief: dict, config: dict, target_root: Path,
                  harness_root: Path | None = None) -> Sent:
    """File one brief through `brief_filing.file_brief` and offer that entry at once.

    The filing is `file_brief`'s, unchanged, so a story's own brief is held to
    every rule a brief filed by hand is held to and lands on the key any other
    filing of the same identity lands on. Then the one entry it was filed
    under — or the entry an earlier filing left, where dedupe reported this
    harness holding it queued or landed — is offered to the configured sync
    command through the sweep seam, asked about that key alone, so every other
    entry waiting is left unread and unattempted. The answer is the reference
    that entry is landed under, read back from wherever this harness holds it
    through the queue's own reader. Where the tracker reports the brief already
    filed and no entry here names the reference it landed under, as for a brief
    another clone filed, the answer is the tracker's own key for the item it
    reported, so the story is linked to the item it already has. Otherwise
    there is none, and the one reason why: the filing refused or lost the
    brief, or the sync command failed, ran past its bound or named no
    reference.

    The sending lives here rather than in `brief_filing`, so the path an assist
    session files through still reaches no transport of its own. Raises on
    nothing, as `file_brief` and the sweep raise on nothing.
    """
    try:
        filing = brief_filing.file_brief(brief, config, target_root, harness_root)
    except Exception as error:  # noqa: BLE001 - a filing may stop nothing
        return Sent(brief_filing.Outcome(brief_filing.MALFORMED, str(error)),
                    reason=f"the brief could not be filed: {error}")
    if filing.outcome == brief_filing.FILED:
        key = filing.key
    elif filing.outcome in (brief_filing.ALREADY_FILED_LOCALLY,
                            brief_filing.ALREADY_QUEUED):
        key = filing.held_under
    elif filing.outcome == brief_filing.ALREADY_FILED:
        key = outbox.identity_key(story_brief.identity(brief))
    else:
        said = f": {filing.detail}" if filing.detail else ""
        return Sent(filing, reason=f"nothing was filed: {filing.outcome}{said}")
    notes: tuple[str, ...] = ()
    if filing.outcome != brief_filing.ALREADY_FILED_LOCALLY:
        try:
            summary = outbox_sweep.sweep(
                target_root, config, harness_root, key=key)
            notes = summary.notes
        except Exception as error:  # noqa: BLE001 - the sweep is total; so is this
            notes = (f"the sweep could not run: {error}",)
    reference, problem = outbox.landed_reference(target_root, key, harness_root)
    if not reference and filing.outcome == brief_filing.ALREADY_FILED:
        # Another clone filed it, or this one's entry never landed: the item
        # the tracker reported under one of the brief's own keys is the brief.
        reference = filing.tracker_key
        if not reference:
            problem = ("the filed query reports it already filed and names no "
                       "key for it")
    if reference:
        return Sent(filing, reference=reference, key=key)
    if notes:
        problem = f"{problem}; {'; '.join(notes)}"
    return Sent(filing, reason=problem, key=key)


def _reason(error: BaseException) -> str:
    """The system's own words for an error, without the path it repeats."""
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return str(error) or type(error).__name__


def _named(names: dict[str, str] | None, story_id: str) -> str:
    return (names or {}).get(story_id) or brief_key.story_name(story_id)


def _file_one(process: str, artifact: Path, config: dict, target_root: Path,
              harness_root: Path, names: dict[str, str] | None,
              then: str) -> bool:
    """File, send, resolve and record one artifact's own brief, or say why not.

    Returns whether the key was recorded on the artifact. Every way it is not
    is one line naming the story and the reason, ended by `then`, which says
    what becomes of the plan without a key at the moment this was attempted.
    """
    import plan_approval

    named = _named(names, artifact.stem)
    try:
        text = artifact.read_text(encoding="utf-8")
        parsed = story_coordinator.read_story(text).parsed
        if brief_key.key_of(parsed):
            return False
        if block_of(parsed) is None:
            print(
                f"{process}: {named} carries no {BLOCK} block, so no brief was "
                f"filed for it and it has no item on the tracker."
            )
            return False
        brief, problem = compose(parsed, config)
        if brief is None:
            print(f"{process}: no brief was filed for {named}: {problem}; {then}")
            return False
        print(
            f"{process}: filing a brief for {named}, which was planned from "
            f"typed request text, and sending it to the tracker; "
            f"{FILING_COST}."
        )
        sent = file_and_send(brief, config, target_root, harness_root)
        if not sent.landed:
            print(
                f"{process}: the brief for {named} did not reach the tracker: "
                f"{sent.reason}; {then}"
            )
            return False
        resolved = brief_fetch.resolve(
            sent.reference, config, target_root, harness_root)
        if resolved.reason:
            print(
                f"{process}: the brief for {named} landed under "
                f"{sent.reference}, which could not be resolved to the key the "
                f"tracker records: {resolved.reason}; {then}"
            )
            return False
        try:
            plan_approval.record_keys(
                process, [artifact], resolved.key, resolved.label, names=names)
        except OSError as error:
            # The brief is on the tracker by now; only its key could not be
            # written onto the plan. The plan's path is named once, beside
            # the system's own reason, rather than through str(error), which
            # on Windows repeats the path with every backslash doubled.
            print(
                f"{process}: the brief for {named} landed under "
                f"{sent.reference}, but its key could not be recorded on the "
                f"plan {artifact}: {_reason(error)}; {then}"
            )
            return False
        if not brief_key.carries_a_key(artifact.read_text(encoding="utf-8")):
            print(f"{process}: the key of the brief for {named} was not recorded; {then}")
            return False
        return True
    except Exception as error:  # noqa: BLE001 - a filing may stop nothing
        print(f"{process}: the brief for {named} could not be filed: {error}; {then}")
        return False


def link(process: str, artifacts: Sequence[Path], config: dict,
         target_root: Path, harness_root: Path, *,
         names: dict[str, str] | None = None) -> list[Path]:
    """File each approved plan's own brief and record its key, before the commit.

    Called at both approval places, after the plan has passed every plan-time
    check and before the conferring record and the commit, on plans carrying
    no brief key. Returns the artifacts a key was recorded on, which the
    caller holds to the checks again and names by their new brief from then
    on. A target configuring no sync command files nothing and is told
    nothing. Nothing here refuses: the plan is committed and pushed whatever
    this returns, and a plan left without a key is tried again when the
    story's run completes.
    """
    if not files_anything(config):
        return []
    then = (
        "the plan is committed without a brief key, and l5-run tries again "
        "when the story's run completes."
    )
    return [
        artifact for artifact in artifacts
        if _file_one(process, artifact, config, target_root, harness_root,
                     names, then)
    ]


def complete(story_id: str, harness_root: Path, target_root: Path) -> None:
    """After a completed run, file the story's own brief where approval could not.

    Called by l5-run after a run it drove returns. It acts only where that
    run's recorded status is completed and the story's artifact, in the tree
    the run worked in, carries the own_brief block and no brief key. It
    composes the same brief from the committed plan, files it or finds it
    already filed, sends it, resolves its canonical key and label, records
    them on the artifact, commits that change alone under a subject of its
    own, pushes the story branch through `story_coordinator.push_story_branch`
    — the run's own push, bounded and read back — and publishes the committed
    plan onto the item as ready to merge only where `BranchPush.may_announce`
    holds, the rule the run's own completion announces by — the document and
    the status as two questions, through that one publish. Where it does not,
    it publishes nothing, sends no status and says what the run's completion
    says of a push that did not land, through `push_opening` and
    `push_account`, and how the board gets the plan's copy and hears the
    status once the branch is on the remote
    (`story_coordinator.board_hears_through_reconcile`), since nothing tells it
    on its own; where the commit fails the artifact is put back as it
    was. It writes nothing into the run directory, and nothing here changes
    the exit status the run returned.
    """
    import plan_approval
    import plan_commit

    process = COMPLETION_PROCESS
    try:
        config = harness_config.load_config(target_root)
        if not files_anything(config):
            return
        branch = story_coordinator.story_branch(config, story_id)
        tree = story_coordinator.resolve_run_root(target_root, config, branch).path
        if not tree.is_dir():
            return
        run_dir = tree / config.get("runs_dir", ".harness/runs") / story_id
        state = story_coordinator.load_state(run_dir)
        if state is None or state.status != story_coordinator.COMPLETED_EXECUTION_STATUS:
            return
        artifact = (tree / harness_config.stories_dir(config)
                    / f"{story_id}.yaml")
        if not artifact.is_file():
            return
        original = artifact.read_text(encoding="utf-8")
        parsed = story_coordinator.read_story(original).parsed
        if brief_key.key_of(parsed) or block_of(parsed) is None:
            return
        named = brief_key.story_name_of(story_id, parsed)
        then = "the story stays without a brief key and nothing was committed."
        if not _file_one(process, artifact, config, tree, harness_root,
                         {story_id: named}, then):
            return
        recorded = story_coordinator.read_story(
            artifact.read_text(encoding="utf-8")).parsed
        key = brief_key.key_of(recorded)
        named = brief_key.story_name_of(story_id, recorded)
        committed = plan_commit.commit_paths(
            tree, [artifact], RECORD_SUBJECT.format(story_id=story_id, key=key))
        if not committed.committed:
            artifact.write_text(original, encoding="utf-8", newline="\n")
            print(
                f"{process}: could not commit the brief key on {named}: "
                f"{committed.detail}; the artifact is put back as it was."
            )
            return
        print(f"{process}: committed {', '.join(committed.paths)} as {committed.subject}")
        # The run's own push and its own rule: the story is announced only
        # where `BranchPush.may_announce` holds, and a push that did not land
        # is said in the words the run's completion says it in.
        push = story_coordinator.push_story_branch(tree, branch)
        if not push.may_announce:
            print(f"{process}: {story_coordinator.push_account(push, tree)}")
            print(
                f"{process}: published nothing onto {key} and sent no status, "
                f"because {story_coordinator.push_opening(push)}. "
                + story_coordinator.board_hears_through_reconcile(
                    config, branch, copy=True)
            )
            return
        if push.remote:
            print(
                f"{process}: pushed {branch} to {push.remote}, which now holds "
                f"its tip {push.standing.local_tip[:12]}"
            )
        else:
            print(
                f"{process}: {branch} exists only in this clone: no remote is "
                f"configured for it, so it was not pushed"
            )
        plan_approval.publish(
            process, [artifact], config, tree,
            names={story_id: named}, status=plan_approval.READY_TO_MERGE,
            remote=push.remote,
        )
    except Exception as error:  # noqa: BLE001 - a completed run stays completed
        print(f"{process}: the brief for {story_id} could not be filed after "
              f"its run completed: {error}")
