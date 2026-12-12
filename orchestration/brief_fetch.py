"""Fetching one brief by key, so a planning session can be handed a brief.

This is the second question the tracker's query job answers (the adapter the
`tracker` block names, or a configured filed-query command), and it
is the link that makes the chain a loop: without it briefs are filed where
nothing in the harness can read them back, and the only way to plan one is for
a human to copy its body into a shell argument or for an agent to relay it in
its own words -- which is worse, because what the planner then works from is a
paraphrase of the evidence rather than the evidence.

**It is a different question from dedupe and is asked as one.** The dedupe
question asks what is filed against a path set and answers with a key, a title,
a short summary and the paths, every text field bounded, because that answer
must stay cheap however large the tracker grows. This one needs the opposite --
one brief, in full, unbounded by those per-field limits, because a truncated
brief is a brief that plans wrong -- so it is asked by key rather than by path,
since asking by path would answer with a set and leave the caller guessing
which member was meant.

**The fetch refuses where the dedupe query absorbs, and the difference is
deliberate.** `filed_query.query` is total because it runs inside a producer
that must not be blocked by a tracker being unreachable: a failed query costs
dedupe and costs nothing else. This runs inside a terminal invocation a human
asked for, where proceeding on a brief nobody could read would mean planning
against nothing, so every failure here refuses that invocation. Nothing about
`query` changes for it -- this module raises on nothing either, and returns
what happened rather than printing it, so the wording a developer reads lives
in the script.

**The key is opaque.** It is sent exactly as it was given and nothing here
resolves it, normalizes it, joins it against a root, checks that it exists or
decides anything from its form; a URL, a repository-relative document path and
a digest are all keys, and which of those a target's keys are is the answering
command's business. An empty key is the one thing refused without asking,
because there is nothing to ask about.

**A brief is held to `schemas/story-brief.schema.json` and to no second,
looser shape.** The envelope says only that what came back is an object
carrying an optional brief; the brief itself is validated on its own, so one
that is malformed in a field is refused naming the field rather than the shape.
One exception is made before that check, and it is the list of kinds' rather
than this module's: a brief whose kind is a name the list records as replaced
is read as the kind that replaced it, so a brief filed before its kind was
renamed or removed can still be planned. A kind the list neither declares nor
records as replaced is refused as any unknown kind is, and the refusal adds
how to record it as a name a current kind replaced, naming the list's file.

**The question is asked in one place, for two callers.** `_ask` runs it and
checks the envelope; the plan-time `fetch` reads the whole brief out of the
answer and validates it, and `resolve` — what `story_lookup` calls when
`l5-run`, `l5-status`, `l5-watch` or `l5-plan --resume` is given a key — reads
only the canonical key and the display label. A resolution asks a built-in adapter for those two alone, so it
costs reading the issue and what placing it takes, and nothing that only
composing the brief reads or refuses stops it; a configured command is asked
the same document for both,
because its contract knows no other. The fetch refuses on every failure; the
resolution never does, and answers the key as typed with the reason it could
not be resolved.

**A part the tracker holds nowhere is refused with where it was looked for.**
A built-in adapter names, beside the brief, each part it found nowhere and
where it looked. Where the schema requires such a part, the refusal carries
that, and says a brief keeps each part where the settings held it when it was
filed, since a column setting changed afterwards is the usual reason a part
is no longer where anything looks. An answer naming none is refused in the
schema's words alone.

**The brief itself is a plan-time input only.** Nothing here writes the brief
anywhere, stores it or reads it back, and no coordinator, run, resume or sweep
path reaches this module. What survives the planning session is the canonical
key and label `l5-plan` records on the artifact; `story_lookup` asks the
question again only to resolve a typed key to that canonical key.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import filed_query
import harness_config
import schema_validator
import story_brief
import tracker
import tracker_jobs

#: The shape a command answers a brief-fetch question with.
ENVELOPE_SCHEMA = "fetched-brief"

#: The shape the brief it carries is held to, on its own.
BRIEF_SCHEMA = "story-brief"


@dataclass(frozen=True)
class Fetched:
    """One brief, or the reason there is none.

    `brief` is what came back and is None wherever nothing did. `reason` says
    why, and is empty on a fetch that answered. The two are never both set:
    a caller reads the brief or reports the reason.
    """

    brief: dict | None = None
    reason: str = ""
    key: str = ""
    label: str = ""

    @property
    def fetched(self) -> bool:
        """Whether there is a brief to plan from."""
        return self.brief is not None


@dataclass(frozen=True)
class Resolved:
    """What a typed key resolves to: the canonical key and a display label.

    `key` is the canonical key the command answered, or the key as typed where
    it answered none; `label` is the display label it answered, or empty.
    `reason` says why a configured command could not resolve the key, and is
    empty where it did and where no command is configured at all — a target
    that configures none is answered silently with the key as typed.
    """

    key: str
    label: str = ""
    reason: str = ""


@dataclass(frozen=True)
class _Answer:
    """The one ask's outcome: the checked document, or why there is none."""

    document: dict | None = None
    reason: str = ""
    configured: bool = True


def _ask(key: str, config: dict, target_root: Path | None,
         harness_root: Path | None, *, key_alone: bool = False) -> _Answer:
    """Ask the tracker the fetch question about `key`, once.

    The one place the question is asked: the settings resolved through the
    tracker seam, the adapter's query job or the configured command run under
    its bound, its stdout read as one JSON document and held to the
    fetched-brief envelope. `key_alone` says only the key and label are
    wanted, which an adapter's question carries (`tracker_jobs.KEY_ALONE`);
    a configured command is handed the same document either way. Raises on
    nothing.
    """
    settings, problem = filed_query.resolve_settings(config)
    if problem:
        return _Answer(
            reason=f"the configuration a fetch runs under was refused: {problem}"
        )
    if settings is None:
        return _Answer(
            reason=(
                f"no tracker adapter and no {filed_query.COMMAND_KEY} is "
                "configured, so there is nothing to ask what is filed under "
                "that key"
            ),
            configured=False,
        )
    question = {"key": key}
    if key_alone and isinstance(settings.answerer(), tracker.AdapterJob):
        question[tracker_jobs.KEY_ALONE] = True
    text, problem = filed_query.run_bounded(
        settings, json.dumps(question, sort_keys=True), target_root)
    if text is None:
        return _Answer(reason=problem)
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        return _Answer(reason=(
            "the command's stdout is not a single JSON document, so nothing "
            f"was read from it: {error}. Diagnostics belong on stderr; stdout "
            "carries the document and nothing else"
        ))
    # A shape that cannot be loaded is refused naming the file, and never as
    # the answer being malformed: nothing has been judged against it.
    envelope, unreadable = schema_validator.load_schema_or_reason(
        ENVELOPE_SCHEMA, harness_root
    )
    if envelope is None:
        return _Answer(reason=unreadable)
    problems = schema_validator.validate(document, envelope)
    if problems:
        return _Answer(reason=(
            "the command's answer does not satisfy the fetched-brief schema: "
            + "; ".join(problems)
        ))
    return _Answer(document=document)


def _answered(document: dict, field: str) -> str:
    """A string field of the answer, or the empty string where it has none."""
    value = document.get(field)
    return value.strip() if isinstance(value, str) else ""


def resolve(key: str, config: dict, target_root: Path | None = None,
            harness_root: Path | None = None) -> Resolved:
    """The canonical key and label `key` resolves to, asked once and bounded.

    Never refuses: where no command is configured the key is answered as typed
    and nothing more is said, and where a configured command cannot answer —
    its settings refused, it failed, ran past its bound, answered unreadably,
    or answered without a key — the key is answered as typed with the reason.
    The key is compared, never interpreted: whatever the command answers is
    the canonical key.

    A built-in adapter is asked for the key and label alone, so it reads the
    issue and what placing it takes, and an issue whose brief a fetch refuses
    still resolves.
    """
    typed = str(key)
    if not typed.strip():
        return Resolved(typed)
    answer = _ask(typed, config, target_root, harness_root, key_alone=True)
    if answer.document is None:
        return Resolved(typed, "", answer.reason if answer.configured else "")
    canonical = _answered(answer.document, "key")
    label = _answered(answer.document, "label")
    if not canonical:
        return Resolved(typed, label, (
            "the command answered without a key, so the key could not be "
            "resolved to the one the tracker records"
        ))
    return Resolved(canonical, label, "")


def _refused(reason: str) -> Fetched:
    """The one construction site for a fetch that carries no brief.

    Every way of not having one funnels through here, so they cannot disagree
    about what such an answer looks like: no brief, and a reason saying which
    way it was.
    """
    return Fetched(brief=None, reason=reason)


#: What a refusal naming a part found nowhere says after the parts: why one is
#: where nothing looks, and the ways out.
KEPT_WHERE_IT_WAS_FILED = (
    "A brief keeps each part where the settings held it when it was filed, so "
    "a setting changed since then has to be put back, or the values given "
    "where the settings look now"
)


def _nowhere_said(document: dict, brief, shape: dict) -> str:
    """What a refusal adds for the parts `shape` requires, `brief` lacks and
    the answer names as found nowhere: each with where it was looked for, then
    `KEPT_WHERE_IT_WAS_FILED`. "" where there is no such part, as for an
    answer naming none. A part the shape does not require is not said, since
    planning reads nothing of it."""
    missing = [one for one in document.get(tracker_jobs.FOUND_NOWHERE) or ()
               if one[tracker_jobs.NOWHERE_PART] in shape.get("required", ())
               and one[tracker_jobs.NOWHERE_PART] not in brief]
    if not missing:
        return ""
    said = "; ".join(f"{one[tracker_jobs.NOWHERE_PART]}, looked for in "
                     f"{one[tracker_jobs.NOWHERE_LOOKED_FOR]}" for one in missing)
    return f". Found nowhere: {said}. {KEPT_WHERE_IT_WAS_FILED}"


def fetch(key: str, config: dict, target_root: Path | None = None,
          harness_root: Path | None = None) -> Fetched:
    """The brief filed under `key`, or the reason it could not be planned from.

    Raises on nothing: every failure comes back as a refusal carrying its
    reason, so the caller decides what a refusal is worth and this decides
    only what happened.

    The settings come from `filed_query.resolve_settings`, so this module reads
    no configuration key of its own and the command that answers both questions
    is named in one place. The question is one JSON document on stdin carrying
    the key under "key", where the dedupe question carries the paths under
    "paths"; the key goes into it verbatim.

    An answer that satisfies the envelope but carries no brief is refused as
    the key not having resolved, and is worded differently from an answer that
    could not be obtained at all -- a command that ran and looked has said
    something a command that never ran has not.

    A brief lacking a part the schema requires is refused naming, where the
    answer says, every such part and where each was looked for
    (`_nowhere_said`).
    """
    if not str(key).strip():
        # The one refusal made without asking the command, because there is
        # nothing to ask about. Every other judgement about what a key means
        # belongs to the command that answers.
        return _refused(
            "no brief key was given, and an empty key names nothing to fetch"
        )

    answer = _ask(key, config, target_root, harness_root)
    if answer.document is None:
        return _refused(answer.reason)
    document = answer.document

    brief = document.get("brief")
    if brief is None:
        return _refused(
            f"the command ran and found nothing filed under {key}, so that key "
            "did not resolve to a brief"
        )

    # The brief's kind is held to the target's own list where it names one,
    # and a named list that cannot be loaded is refused naming the file,
    # never replaced by the harness's list.
    shape, unreadable = schema_validator.load_schema_or_reason(
        BRIEF_SCHEMA,
        harness_root,
        harness_config.brief_categories_file(
            Path(target_root or "."), config, harness_root
        ),
    )
    if shape is None:
        return _refused(unreadable)
    # A brief filed under a name the list of kinds records as replaced is read
    # as the kind that replaced it, so it validates and can be planned: the
    # list records the rename precisely so work filed under the old name is
    # not stranded. A copy is changed, never the answer itself.
    kinds = story_brief.kind_list(
        harness_root,
        harness_config.brief_categories_file(
            Path(target_root or "."), config, harness_root
        ),
    )
    category = brief.get("category") if isinstance(brief, dict) else None
    if kinds is not None and isinstance(category, str) and category in kinds.replacing:
        brief = {**brief, "category": kinds.replacing[category]}
    problems = schema_validator.validate(brief, shape)
    if problems:
        # Named by the field that failed rather than by the shape, in the way
        # the Inspector already names a finding it dropped.
        reason = (
            f"the brief filed under {key} does not satisfy the story-brief "
            f"schema: {problems[0]}"
        )
        if (kinds is not None and isinstance(category, str)
                and category not in kinds.accounted):
            # The kind it was filed under is one the list neither declares
            # nor records as replaced. Saying how to account for it is what
            # lets this brief be planned once someone records it.
            reason += (
                f". The kind '{category}' is one the list of kinds neither "
                f"declares nor records as replaced; if a current kind took over "
                f"its work, record '{category}' under "
                f"\"{schema_validator.ENTRY_REPLACES}\" on that kind, in "
                f"{kinds.file}, and the brief is then read as that kind"
            )
        return _refused(reason + _nowhere_said(document, brief, shape))

    undefined = workflow_problem(brief, harness_root)
    if undefined:
        return _refused(undefined)

    return Fetched(
        brief=brief,
        reason="",
        key=_answered(document, "key") or key,
        label=_answered(document, "label"),
    )


def workflow_problem(brief: dict, harness_root: Path | None = None) -> str:
    """Why the brief's workflow cannot be planned under, or "" where it can.

    The acceptable set is the definitions the harness holds rather than a list
    written here, so a third workflow becomes plannable by shipping a
    definition and with no edit to this module or to either schema -- which is
    the same derivation the Inspector makes when it drops a finding naming a
    workflow nothing defines.
    """
    named = brief.get("workflow")
    defined = harness_config.workflow_names(harness_root)
    if named in defined:
        return ""
    listed = ", ".join(defined) if defined else "no workflow definitions"
    return (
        f"the brief names the workflow '{named}', which the harness does not "
        f"define; it defines: {listed}"
    )


def render(brief: dict, key: str) -> str:
    """The brief as the request text a planning session is given.

    A block rather than a summary: the planner receives the brief's own prose,
    so what it plans from is the evidence rather than a paraphrase of it. It
    lives here rather than in the script for the reason
    `workflow_selection.candidate_block` does -- it is content a test should be
    able to assert on without driving a session, and it is derived from the
    brief rather than written at a call site.

    The key is carried into it with the instruction to record it in the story's
    description, as prose a reader can follow. The brief itself is not written
    into the artifact, stored or re-read; what traces the story to it is the
    canonical key and label `l5-plan` records on the artifact once the plan is
    approved, which `l5-run`, `l5-status`, `l5-watch` and `l5-plan --resume`
    find the story by.
    """
    lines = [brief["title"], "", brief["body"]]

    paths = brief.get("paths") or ()
    if paths:
        lines.append("")
        lines.append("The paths this is about:")
        lines.extend(f"  - {path}" for path in paths)

    # A brief filed since each part was held once carries this list in its
    # body, under the same words; one filed before carries it apart.
    not_in_scope = brief.get("not_in_scope") or ()
    if not_in_scope:
        lines.append("")
        lines.append(f"{tracker_jobs.NOT_IN_SCOPE_HEADING}:")
        lines.extend(f"  - {one}" for one in not_in_scope)

    lines.append("")
    lines.append(
        f"This request is the brief filed under {key}. Record that key in the "
        "story's description, as prose, so the story says what it was planned "
        "from."
    )
    return "\n".join(lines)
