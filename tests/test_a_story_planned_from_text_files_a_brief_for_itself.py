"""story-261 validation: a story planned from typed text files a brief for
itself and carries its key.

A story planned from a brief someone already filed has an item on the tracker
for its whole life: the plan is put onto the item, the item moves as the work
does, and it closes when the story merges. A story planned from typed request
text had no item at all, so it was invisible on the board from plan to merge.
Now, when the developer approves such a plan, the harness files a brief for the
story itself — composed from the plan and a short classification the planner
writes into it — sends that one brief to the tracker at once, asks the tracker
for its number and writes the number onto the plan before committing it. Where
the tracker cannot be reached then, `l5-run` tries again once the story's run
completes.

What this module checks is that behaviour as a developer meets it: what is
filed and when, what the committed plan carries, what reaches the item, what
is said when the tracker cannot be reached, and when nothing at all is filed.
It leaves alone how a brief planned from a filed one is linked, which its own
modules hold, and checks only that such a session files nothing here.

How it is driven. The real `scripts/l5-plan` and `scripts/l5-run` out of the
harness root `tests/test_workflow_proposal.py` builds, against a throwaway
target with a bare remote and the stub `claude` writing the plan, and with
fake tracker commands this module writes: a sync command that records
every entry it is handed and does what the test tells it to, a filed-query
command that records every question and answers it, and the item command
`tests/test_a_planned_story_is_published_onto_its_item.py` writes, which
records every publish. The completion attempt is `own_brief.complete`, driven
in the tree a completed run would leave, as `l5-run` calls it after the run;
that `l5-run` makes it after a run it drove completes, and after no other, is
driven through the script's own `main` over a real run. Nothing here invokes a
model or reaches a network.

The subjects are kept apart:

  * **the brief composed from a plan**, at `own_brief.compose` and at the
    sync command, which reads what was sent rather than what was meant;
  * **the approval at `l5-plan`**: filed once every plan-time check has
    passed, that one entry sent, the reference it landed under resolved, and
    the key and label on the committed plan; the publish after the push; the
    queue's other entries untouched; every line after the key naming the
    story by its brief;
  * **what files nothing**: a session given a brief, a plan already carrying
    a key, a plan carrying no block, a rejected plan, a plan the checks
    refuse, and a target configuring no sync command;
  * **every way the filing fails**, each one line naming the story and the
    reason, with the plan still committed, pushed and offered;
  * **the approval at `l5-run`** of a plan planning left unapproved, and
    what its screen tells the developer approving will file;
  * **the plan-time check of the block**, at `plan_validation` and at both
    approval places, and the run's pre-flight, which refuses nothing for it;
  * **the completion attempt**: the same brief and the same key at approval
    and at completion, in another clone or the one that queued it, the key
    committed alone, pushed and published, and — in a question of its own
    since story-307, asked whatever the publish answered — moved to ready to
    merge; or, where the push or the commit does not land, nothing published
    and nothing left behind, and a line saying how the board hears once the
    branch is on the remote; and nothing attempted for a run that escalated
    or paused;
  * **the announcement** that a brief is being filed, made before the
    tracker is asked anything.

Every absence asserted here sits beside a presence the same observation
reports:

  * "a session given a brief files nothing" beside a session given text, on
    a target built alike, that files one;
  * "a plan already carrying a key, carrying no block, refused by the checks,
    rejected, or on a target configuring no sync command files nothing" each
    beside the approved session of `linked`, built by the same builder and
    read by the same reader, that files one — and the refused and rejected
    plans beside their own approval at `l5-run`, which files;
  * "the queue's other entry was neither read nor attempted" beside a whole
    sweep of the same queue afterwards, which attempts it;
  * "no line after the key names the bare number" beside the lines before
    it, which the same reading reports;
  * "the run-time screen says nothing of filing a brief" for a plan already
    carrying a key, for a plan carrying no block on a target that files, or
    on a target configuring no sync command, beside the plan carrying the
    block on a target that files, whose screen says it;
  * "the plan-time check reports nothing for a well-formed block" beside the
    malformed, replaced and undefined variants it does report, and "the run
    refuses no artifact for its block" beside the plan-time check refusing
    the same artifact;
  * "nothing was written into the run directory" beside the same comparison
    reporting a file planted there;
  * "nothing was published and no status sent" where a push or a commit did
    not land, beside the landed completion that publishes;
  * "ready to merge was asked though the publish failed" beside the
    publish's own failure line and the document question the same command
    recorded;
  * "nothing was attempted for an escalated or paused run" beside the
    completed run that attempts it;
  * "the run itself filed nothing for the story" beside the completion
    attempt `l5-run` makes after it, which the same journal records filing;
    and "`l5-run` filed nothing after a run that did not complete" beside the
    same drive over a run that did.
"""
from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import re
import subprocess
from pathlib import Path

import pytest

import brief_filing
import brief_key
import command_transport
import conftest
import filed_query
import harness_config
import item_update
import launching
import outbox
import outbox_sweep
import own_brief
import plan_validation
import schema_validator
import story_brief
import story_coordinator
import tracker

from test_a_fetched_brief_names_its_canonical_key_and_label import (
    CANONICAL,
    LABEL,
    answer_naming,
    recorded_on,
)
from test_a_planned_story_is_published_onto_its_item import (
    REFUSES_A_DOCUMENT,
    REFUSES_A_DOCUMENT_SAYING,
    one_publish,
    questions_asked,
    recording,
    status_moves_asked,
    the_document_question,
)
from test_a_renamed_kind_keeps_its_filed_briefs import (
    OLD_NAME,
    RENAMED,
    recording as recording_a_rename,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    REJECTS,
    RUN_QUESTION,
    UNDEFINED_STAGE,
    files_under,
    next_reserved_id,
    refuse_commits_of_story_artifacts,
    run_l5_run,
    stories_relative,
)
from test_branch_base import answers_at_once, git_that, on_path
from conftest import KILL_BOUND_SECONDS, LONGER_THAN_ANY_BOUND
from test_every_line_names_a_story_by_its_brief_first import (
    lines_naming_the_number,
    named,
    subjects_on_the_story_branch,
)
from test_filed_query import BRIEF_SHAPE, fixture_command, fixture_file
from test_opportunistic_sweep import (
    Runner as SweepRunner,
    STORY_ID as SWEPT_STORY,
    WORKFLOW as SWEPT_WORKFLOW,
    WRITING as SWEPT_WRITING,
    build_target as a_swept_target,
    journal_lines,
    run as run_swept,
)
from test_plan_commit import (
    Planning,
    bare_remote,
    committed_paths,
    kept_worktree_in,
    refuse_updates_of,
    remote_refs,
    writes,
)
from test_plan_from_a_brief import KEY, a_brief
from test_the_kinds_a_brief_is_filed_under_are_stated_once import (
    FIELD as KIND_FIELD,
)
from test_workflow_proposal import (  # noqa: F401 - fixtures used by name
    ADDING,
    APPROVES,
    CONFIG as TARGET_CONFIG,
    CONFIGURED,
    CONFIRMS,
    PRESERVING,
    TARGET_LOGS_DIR,
    TESTS_DIR,
    build_harness,
    build_planning,
    plan_on_a_terminal,
    planning_harness,
)

#: What the modules say about themselves, so this file names no configuration
#: key, environment variable, exit code or field of its own.
SYNC_COMMAND_KEY = outbox_sweep.COMMAND_KEY
SYNC_TIMEOUT_KEY = outbox_sweep.TIMEOUT_KEY
QUERY_COMMAND_KEY = filed_query.COMMAND_KEY
ITEM_COMMAND_KEY = item_update.COMMAND_KEY
SYNC_KEY_VARIABLE = command_transport.KEY_ENVIRONMENT_VARIABLE
TRANSIENT_EXIT_CODE = command_transport.TRANSIENT_EXIT_CODE
BLOCK = brief_key.OWN_BRIEF_FIELD
KEY_FIELD = brief_key.FIELD
KINDS_FILE_KEY = harness_config.BRIEF_CATEGORIES_FILE_KEY

#: The reference the sync command names for the entry it lands. A web address
#: rather than the canonical key the filed query answers for it, so a plan
#: carrying `CANONICAL` can only have been given it by the resolution, and a
#: plan carrying this can only have been given the reference itself.
REFERENCE = "https://tracker.invalid/issues/61"
assert REFERENCE != CANONICAL

#: A key a plan carries of its own, in a form nothing could resolve.
OWN_KEY = "https://tracker.invalid/issues/23"


# ==========================================================================
# The plan a session writes, and the block it classifies its brief in
# ==========================================================================


def declared_value(field: str):
    """The first value the brief schema allows for `field`, or one this fixture
    coins where the schema declares none to choose from."""
    allowed = BRIEF_SHAPE["properties"][field].get("enum")
    return allowed[0] if allowed else f"a-{field}-this-fixture-chose"


#: The block's fields as the planner writes them: every value a string, since
#: the story parser coerces nothing. And the value each must reach the brief
#: as, which is the declared value itself — so the severity as its integer.
BLOCK_VALUES = {field: str(declared_value(field)) for field in own_brief.FIELDS}
BRIEF_VALUES = {field: declared_value(field) for field in own_brief.FIELDS}

#: A field the brief schema itself holds to a list of allowed values — not the
#: kind, whose list is the target's to keep — and a value no declaration allows
#: for it: what a malformed block is made of here.
CHECKED_FIELD = next(field for field in own_brief.FIELDS
                     if BRIEF_SHAPE["properties"][field].get("enum")
                     and field != KIND_FIELD)
UNDECLARED_VALUE = "a-value-no-declaration-allows"


def block(**values) -> str:
    """The block as the planner writes it, each of `values` changed, or left
    out where it is given None."""
    written = {**BLOCK_VALUES, **values}
    return f"{BLOCK}:\n" + "".join(
        f"  {field}: {value}\n" for field, value in written.items()
        if value is not None)


TITLE = "A sample thing a developer typed a request for"

#: The description's paragraphs: the first wrapped across lines, as a planner
#: wraps prose, and each as a reader shows it, on one line.
FIRST_LINES = ("A developer typed this request at the command line, and the",
               "planner wrote it up as a story.")
SECOND = "The second paragraph says why the work is wanted."
OPENING = (" ".join(FIRST_LINES), SECOND)
assert len(OPENING) <= own_brief.OPENING_PARAGRAPHS_MAX, (
    "the description is longer than an opening, so a brief opening with all "
    "of it would not be opening with the plain-English opening alone")

#: What the plan's scope modifies, as bare paths.
MODIFIED = "src/"

PLANNED_FROM_TEXT = """\
story:
  id: {story_id}
  title: {title}
  description: |
    {first_line}
    {second_line}

    {second}
{workflow_line}
tasks:
  - do the sample work

acceptance_criteria:
  - the sample behavior exists

scope:
  modify:
{modify}
  do_not_modify:
    - rules/ (blocked for every stage, and this story changes no rule)

verification_requirements:
  - confirm the sample behavior

constraints:
  - preserve existing behavior
"""


def planned_from_text(story_id: str, *, carrying: str | None = None,
                      workflow: str | None = ADDING["name"],
                      modify: tuple[str, ...] = (MODIFIED,)) -> str:
    """What the stub session writes for a session given typed text: the plan
    and, unless `carrying` says otherwise, the block. No mandate, because
    l5-plan confers it."""
    text = PLANNED_FROM_TEXT.format(
        story_id=story_id, title=TITLE, first_line=FIRST_LINES[0],
        second_line=FIRST_LINES[1], second=SECOND,
        workflow_line=f"  workflow: {workflow}\n" if workflow else "",
        modify="".join(f"    - {path}\n" for path in modify))
    written = block() if carrying is None else carrying
    return f"{text}\n{written}" if written else text


def parsed(text: str) -> dict:
    reading = story_coordinator.read_story(text)
    assert reading.parsed is not None, reading.problems
    return reading.parsed


def key_its_brief_files_under(text: str, config: dict) -> str:
    """The key the brief a plan composes for itself is filed under, derived
    as the filing derives it."""
    brief, problem = own_brief.compose(parsed(text), config)
    assert brief is not None, problem
    return outbox.identity_key(story_brief.identity(brief))


# ==========================================================================
# The target, and the tracker commands it is configured with
# ==========================================================================


#: What the sync command does by default once it has recorded what it was
#: handed: names the reference, which lands the entry.
LANDS = f'echo "{REFERENCE}"\n'

#: The same command failing in each way it can, each recording first.
REFUSES = 'echo "the tracker refused the brief" >&2\nexit 3\n'
CANNOT_SETTLE = (f'echo "the tracker could not be reached" >&2\n'
                 f"exit {TRANSIENT_EXIT_CODE}\n")
OUTLASTS_ITS_BOUND = f"sleep {LONGER_THAN_ANY_BOUND}\n"
NAMES_NOTHING = "exit 0\n"

#: The filed-query command failing on every question it is asked.
CANNOT_BE_ASKED = 'echo "the tracker could not be asked" >&2\nexit 1\n'

#: Passed as `query` to a target configuring no filed-query command at all.
NO_QUERY = object()

#: The git subcommand the completion attempt's push stand-in intercepts, as
#: git spells it.
PUSH = "push"


@dataclasses.dataclass
class Target:
    """A throwaway target configured to file, and where its commands record.

    `sent_to` holds one file per entry the sync command was handed, beside the
    key its environment carried; `asked` one line per question put to the
    filed-query command; `questions` one file per publish, as the item
    command `recording` writes. What each command does after recording is a
    file it sources, so a test can change it between one moment and the next.
    """

    planning: Planning
    sent_to: Path
    asked: Path
    questions: Path
    sync_behaviour: Path
    query_behaviour: Path
    answers: str

    def sync_does(self, text: str) -> None:
        self.sync_behaviour.write_text(text, encoding="utf-8")

    def query_does(self, text: str) -> None:
        self.query_behaviour.write_text(text, encoding="utf-8")

    def config(self) -> dict:
        return harness_config.load_config(self.planning.root)

    def relative(self, story_id: str) -> str:
        return stories_relative(self.planning, story_id)

    def committed(self, story_id: str) -> str:
        """The plan as its commit on the story branch holds it."""
        return self.planning.planned_file(self.relative(story_id), story_id)


#: The queue and the receipt index, ignored as a target ignores them, so an
#: entry this module seeds is not a change in the developer's checkout.
IGNORED = "".join(f"{'/'.join(parts)}/\n"
                  for parts in (outbox.QUEUE_DIR, outbox.RECEIPTS_DIR))


def a_target(tmp_path: Path, name: str, *, sync: str | None = LANDS,
             query=None, item_does: str = "", **settings) -> Target:
    """A target configured with a sync command, a filed-query command and an
    item command, each a file this module wrote.

    `sync` None configures no sync command; `query` is what the filed-query
    command does in place of answering, or `NO_QUERY` to configure none;
    `item_does` is what the item command runs once it has recorded a question,
    as `recording` takes it — `REFUSES_A_DOCUMENT`, for one. The
    answers it gives by default are a canonical key and label for a reference
    it is asked about — beside the brief `tests/test_plan_from_a_brief.py`
    plans from, so a session given that brief can fetch it here too — and
    nothing filed for a set of paths. The configuration is committed before
    the bare remote is made, so the target stands level with it.
    """
    commands = tmp_path / f"commands-{name}"
    sent_to = tmp_path / f"sent-{name}"
    sent_to.mkdir()
    asked = tmp_path / f"asked-{name}.jsonl"
    questions = tmp_path / f"questions-{name}"
    sync_behaviour = fixture_file(commands, "sync-does.sh", sync or LANDS,
                                  executable=False)
    sync_command = fixture_command(
        commands, "sync.sh",
        f'out="$(mktemp "{launching.posix_path(sent_to)}/sent.XXXXXX")"\n'
        'cat > "$out"\n'
        f'printf %s "${SYNC_KEY_VARIABLE}" > "$out.key"\n'
        f'. "{launching.posix_path(sync_behaviour)}"\n')
    fetched = fixture_file(commands, "fetched.json",
                           json.dumps(answer_naming(brief=a_brief())),
                           executable=False)
    nothing_filed = fixture_file(commands, "nothing-filed.json",
                                 json.dumps({"items": []}), executable=False)
    answers = ('case "$question" in\n'
               f"  '{{\"key\": '*) cat \"{launching.posix_path(fetched)}\" ;;\n"
               f'  *) cat "{launching.posix_path(nothing_filed)}" ;;\n'
               "esac\n")
    query_behaviour = fixture_file(
        commands, "query-does.sh",
        answers if query in (None, NO_QUERY) else query, executable=False)
    query_command = fixture_command(
        commands, "query.sh",
        'question="$(cat)"\n'
        f'printf "%s\\n" "$question" >> "{launching.posix_path(asked)}"\n'
        f'. "{launching.posix_path(query_behaviour)}"\n')
    item_dir = tmp_path / f"item-{name}"
    item_command = item_dir / "records-the-publish.sh"

    # Each command is started by naming its shell, which Windows needs, and
    # written by conftest's rule for a configured command in YAML.
    commands_declared = {ITEM_COMMAND_KEY: item_command}
    if sync is not None:
        commands_declared[SYNC_COMMAND_KEY] = sync_command
    if query is not NO_QUERY:
        commands_declared[QUERY_COMMAND_KEY] = query_command
    declared = {key: conftest.yaml_command(conftest.fake_command(command))
                for key, command in commands_declared.items()}
    declared.update(settings)
    planning = build_planning(
        tmp_path, name=name, remote=False,
        declares="".join(f"{key}: {value}\n" for key, value in declared.items()))
    (planning.root / ".gitignore").write_text(IGNORED, encoding="utf-8")
    planning.git("add", "-A")
    planning.git("commit", "-q", "-m", "ignore the queue and the receipt index")
    planning.remote = bare_remote(tmp_path, planning, name=f"origin-{name}",
                                  upstream=True)
    # Written after the remote exists, at the path already configured, so it
    # can list what the remote holds at the moment of each publish.
    assert recording(item_dir, questions, refs_from=planning.remote,
                     then=item_does) == item_command
    return Target(planning, sent_to, asked, questions, sync_behaviour,
                  query_behaviour, answers)


def sent(target: Target) -> list[dict]:
    """Every entry the sync command was handed, with its environment's key."""
    found = []
    for path in sorted(target.sent_to.iterdir()):
        if path.suffix == ".key":
            continue
        found.append({
            "entry": json.loads(path.read_text(encoding="utf-8")),
            "key": Path(f"{path}.key").read_text(encoding="utf-8"),
        })
    return found


def keys_sent(target: Target) -> list[str]:
    return [one["key"] for one in sent(target)]


def questions_put(target: Target) -> list[dict]:
    """Every question the filed-query command was asked, in order."""
    if not target.asked.is_file():
        return []
    return [json.loads(line) for line in
            target.asked.read_text(encoding="utf-8").splitlines() if line.strip()]


def plan_from_text(target: Target, harness: Path, *, text_for=None,
                   reply: bytes = APPROVES) -> tuple[int, str, str]:
    """One session given typed text, writing its plan under the id it reserved.

    The default reply approves the plan and exits without running it.
    """
    planning = target.planning
    story_id = next_reserved_id(planning)
    text = (text_for or planned_from_text)(story_id)
    status, output = plan_on_a_terminal(
        planning, harness, "--workflow", ADDING["name"], "add a sample thing",
        reply=reply, L5_STUB_WRITE=writes((target.relative(story_id), text)))
    return status, output, story_id


def said_about_a_brief(output: str) -> list[str]:
    """Every line of `output` that speaks of a brief. A session planned from
    text that files nothing has no brief to speak of, and every line the
    filing prints is about one."""
    return [line for line in output.splitlines() if "brief" in line.lower()]


def from_the_line_holding(text: str, held: str) -> tuple[str, str]:
    """`text` split at the first line holding `held`: what came before it, and
    that line and everything after."""
    lines = text.splitlines()
    at = next(index for index, line in enumerate(lines) if held in line)
    return "\n".join(lines[:at]), "\n".join(lines[at:])


RUN_OFFER = re.compile(r"l5-plan: run .*(now\?|with:)")


# ==========================================================================
# 1. The brief composed from a plan
# ==========================================================================


def test_the_brief_is_composed_from_the_plan_and_the_block():
    """Its title is the story's, its body opens with the plain-English opening
    and names the story it was filed for, its workflow is the one the story
    names, its paths are the scope's as bare paths, and every classifying
    field is the block's — the severity as its integer."""
    assert own_brief.FIELDS, "the block declares no field, so nothing is checked"
    story = parsed(planned_from_text(
        "story-417", modify=("src/app.py:12", "docs/", "src/app.py")))

    brief, problem = own_brief.compose(story, {})

    assert problem == "" and brief is not None
    assert brief["title"] == TITLE
    assert brief["body"].startswith(OPENING[0]), brief["body"]
    assert brief["body"].index(OPENING[1]) > brief["body"].index(OPENING[0])
    assert "story-417" in brief["body"]
    assert brief["workflow"] == ADDING["name"]
    assert brief["paths"] == ["docs/", "src/app.py"]
    for field in own_brief.FIELDS:
        assert brief[field] == BRIEF_VALUES[field], field


def test_a_story_naming_no_workflow_files_under_the_configured_one(tmp_path):
    """The configured workflow is read through the target's own configuration,
    which this test writes, so the name is the fixture's own."""
    root = tmp_path / "configures-a-workflow"
    (root / ".harness").mkdir(parents=True)
    (root / ".harness" / "config.yaml").write_text(TARGET_CONFIG.format(
        workflow=PRESERVING["name"], tests_dir=TESTS_DIR,
        logs_dir=TARGET_LOGS_DIR), encoding="utf-8")
    config = harness_config.load_config(root)

    unnamed, _ = own_brief.compose(parsed(planned_from_text(
        "story-417", workflow=None)), config)
    named_one, _ = own_brief.compose(parsed(planned_from_text(
        "story-417", workflow=ADDING["name"])), config)

    assert unnamed["workflow"] == PRESERVING["name"]
    assert named_one["workflow"] == ADDING["name"]


def test_an_area_is_carried_where_the_block_gives_one_and_absent_where_not():
    """An absent area is an answer, so nothing is defaulted in its place."""
    area = "an-area-this-fixture-chose"
    given, _ = own_brief.compose(parsed(planned_from_text(
        "story-417", carrying=block(**{own_brief.AREA: area}))), {})
    left_out, _ = own_brief.compose(parsed(planned_from_text("story-417")), {})

    assert given[own_brief.AREA] == area
    assert own_brief.AREA not in left_out


def test_every_field_the_story_schema_declares_for_the_block_reaches_the_brief():
    """The block's fields as the story schema declares them — what the planner
    is told to write — each reach the brief under their own name, so a field
    the schema gains that the composition does not carry goes red here. And
    every field the composition reads from the block is one the schema
    declares, so none is one the planner is never told to write."""
    declared = schema_validator.load_schema("story")["properties"][BLOCK]["properties"]
    assert declared, "the schema declares no field on the block, so nothing is checked"
    written = {name: BLOCK_VALUES.get(name, f"a-{name}-this-fixture-chose")
               for name in declared}

    brief, problem = own_brief.compose(parsed(planned_from_text(
        "story-417", carrying=block(**written))), {})

    assert problem == "" and brief is not None
    for name in declared:
        assert brief.get(name) == BRIEF_VALUES.get(name, written[name]), name
    assert {*own_brief.FIELDS, own_brief.AREA} <= set(declared)


def test_a_plan_carrying_no_block_composes_no_brief():
    brief, problem = own_brief.compose(
        parsed(planned_from_text("story-417", carrying="")), {})
    assert brief is None
    assert BLOCK in problem


def test_what_approval_and_a_completed_run_record_on_the_plan_leaves_its_identity_alone():
    """Between the moment a brief is composed at approval and the moment it is
    composed again when the run completes, the plan gains a mandate and a run's
    commits — and, in another clone, nothing it was composed from changes. The
    identity, and so the key the brief files under, is the same at both.

    The control is the same composition over a plan whose block names another
    kind, whose identity differs."""
    session = planned_from_text("story-417")
    committed = session + conftest.MANDATE_BLOCK

    def key(text: str) -> str:
        return key_its_brief_files_under(text, {})

    assert key(committed) == key(session)
    another_kind = BRIEF_SHAPE["properties"][KIND_FIELD]["enum"][1]
    other = planned_from_text("story-417", carrying=block(
        **{KIND_FIELD: another_kind}))
    assert key(other) != key(session)


# ==========================================================================
# 2. The approval at l5-plan
# ==========================================================================


#: An entry an earlier filing left waiting in the queue, about another piece of
#: work entirely: what "every other entry" is in the sessions below.
WAITING_IDENTITY = {"kind": "sample", "subject": "a brief filed earlier"}
WAITING_PAYLOAD = {"title": "filed earlier", "body": "still waiting"}


@dataclasses.dataclass
class Linked:
    """An approved session planned from text, and what it left."""

    target: Target
    output: str
    story_id: str
    waiting: str
    waiting_bytes: bytes


@pytest.fixture
def linked(tmp_path, planning_harness) -> Linked:
    """A session given text, approved, on a target whose queue already holds
    another entry waiting; its run is declined."""
    target = a_target(tmp_path, "links")
    queue = outbox.queue_dir(target.planning.root)
    waiting = outbox.enqueue(queue, WAITING_PAYLOAD, WAITING_IDENTITY)
    assert waiting
    waiting_bytes = outbox.entry_path(queue, waiting).read_bytes()

    status, output, story_id = plan_from_text(target, planning_harness)

    assert status == 0, output
    return Linked(target, output, story_id, waiting, waiting_bytes)


def test_an_approved_plan_from_text_is_filed_sent_and_committed_carrying_its_key(
        linked):
    """One entry sent, under the key its identity derives; the reference it
    landed under asked of the filed query; and the committed plan carrying the
    canonical key and label the query answered for that reference."""
    target, story_id = linked.target, linked.story_id

    (one,) = sent(target)
    entry = one["entry"]
    assert one["key"] == entry["key"]
    assert entry["key"] == outbox.identity_key(entry["identity"])
    assert any(REFERENCE in question.values()
               for question in questions_put(target)), questions_put(target)
    assert recorded_on(target.committed(story_id)) == (CANONICAL, LABEL)
    receipt = json.loads(outbox.entry_path(
        outbox.receipts_dir(target.planning.root), entry["key"])
        .read_text(encoding="utf-8"))
    assert receipt["state"] == outbox.LANDED
    assert receipt["reference"] == REFERENCE


def test_the_brief_sent_is_the_one_composed_from_the_plan(linked):
    """Read off what the sync command was handed, so this is what reached the
    tracker rather than what was meant to."""
    (one,) = sent(linked.target)
    payload = one["entry"]["payload"]

    assert payload["title"] == TITLE
    assert payload["body"].startswith(OPENING[0]), payload["body"]
    assert payload["body"].index(OPENING[1]) > payload["body"].index(OPENING[0])
    assert linked.story_id in payload["body"]
    assert payload["workflow"] == ADDING["name"]
    assert payload["paths"] == [MODIFIED]
    assert own_brief.FIELDS
    for field in own_brief.FIELDS:
        assert payload[field] == BRIEF_VALUES[field], field
    # The block gave no area, so the brief names none; the composition test
    # above is the control, where a block giving one carries it.
    assert own_brief.AREA not in payload


def test_the_publish_puts_the_committed_plan_onto_that_item_as_planned(linked):
    """Made after the push landed, onto the canonical key: the publish carrying
    the plan as committed, and — in a question of its own since story-307 —
    the planned status. The publish's shortened copy carries the plan's
    opening paragraphs, so a plan too long for its item still opens with
    them."""
    target, story_id = linked.target, linked.story_id

    assert len(questions_asked(target.questions)) == 2
    published = one_publish(target.questions)
    assert published["document"]["key"] == CANONICAL
    assert published["environment_key"] == CANONICAL
    assert the_document_question(published["document"])["document"] == \
        item_update.projection(story_id, target.committed(story_id))
    assert all(paragraph in published["document"]["shortened"]
               for paragraph in OPENING), published["document"]
    assert status_moves_asked(target.questions, story_id) == [
        {"key": CANONICAL, "story_id": story_id, "status": item_update.PLANNED}]
    branch = target.planning.planned_branch(story_id)
    assert f"refs/heads/{branch}" in published["refs"], published["refs"]


def test_sending_the_brief_attempts_that_one_entry_and_leaves_every_other_alone(
        linked):
    """The entry already waiting is neither attempted nor rewritten. Its
    control is a whole sweep of the same queue afterwards, which does attempt
    it — so the waiting entry was one the send could have reached."""
    target = linked.target
    queue = outbox.queue_dir(target.planning.root)

    assert linked.waiting not in keys_sent(target)
    assert len(keys_sent(target)) == 1
    assert outbox.entry_path(queue, linked.waiting).read_bytes() \
        == linked.waiting_bytes

    outbox_sweep.sweep(target.planning.root, target.config())
    assert linked.waiting in keys_sent(target)


def test_every_line_after_the_key_is_recorded_names_the_story_by_its_brief(
        linked):
    """From the line recording the key on, no line names the bare number —
    the run offer among them. The lines before it, the approval screen and the
    announcement of the filing, still do: the same reading reports them."""
    target, story_id = linked.target, linked.story_id
    name = named(story_id, CANONICAL, LABEL)
    subjects = subjects_on_the_story_branch(target.planning, story_id)

    before, after = from_the_line_holding(
        linked.output, f"{KEY_FIELD}: {CANONICAL}")

    assert lines_naming_the_number(after, story_id, name, subjects) == []
    offers = [line for line in after.splitlines() if RUN_OFFER.search(line)]
    assert offers and all(name in line for line in offers), after
    assert lines_naming_the_number(before, story_id, name, subjects) != []


def test_a_target_configuring_no_filed_query_records_the_reference_itself(
        tmp_path, planning_harness):
    """Nothing resolves the reference, so it is recorded as typed, as a typed
    key is where nothing resolves it, and the plan is published onto it. The
    linked session, whose target configures a query, records the canonical key
    instead."""
    target = a_target(tmp_path, "unresolved", query=NO_QUERY)

    status, output, story_id = plan_from_text(target, planning_harness)

    assert status == 0, output
    assert recorded_on(target.committed(story_id)) == (REFERENCE, "")
    assert one_publish(target.questions)["document"]["key"] == REFERENCE


# ==========================================================================
# 3. What files nothing
# ==========================================================================


def test_a_session_planned_from_a_brief_files_nothing_beside_one_given_text_that_files(
        tmp_path, planning_harness):
    """A session given a brief already holds its key, whatever its plan
    carries — here the block too. The same plan given as text, on a target
    built alike, files one."""
    briefed = a_target(tmp_path, "briefed")
    story_id = next_reserved_id(briefed.planning)
    status, output = plan_on_a_terminal(
        briefed.planning, planning_harness, "--brief", KEY,
        reply=CONFIRMS + APPROVES,
        L5_STUB_WRITE=writes((briefed.relative(story_id),
                              planned_from_text(story_id))))
    assert status == 0, output
    assert sent(briefed) == []
    assert recorded_on(briefed.committed(story_id)) == (CANONICAL, LABEL)

    texted = a_target(tmp_path, "texted")
    status, output, _ = plan_from_text(texted, planning_harness)
    assert status == 0, output
    assert len(sent(texted)) == 1


def test_a_plan_already_carrying_a_key_files_nothing_and_keeps_its_key(
        tmp_path, planning_harness):
    target = a_target(tmp_path, "keyed")

    status, output, story_id = plan_from_text(
        target, planning_harness,
        text_for=lambda sid: f"{planned_from_text(sid)}\n{KEY_FIELD}: {OWN_KEY}\n")

    assert status == 0, output
    assert sent(target) == []
    assert recorded_on(target.committed(story_id))[0] == OWN_KEY
    assert one_publish(target.questions)["document"]["key"] == OWN_KEY


def test_a_plan_carrying_no_block_files_nothing_and_is_said_so_in_one_line(
        tmp_path, planning_harness):
    target = a_target(tmp_path, "unclassified")

    status, output, story_id = plan_from_text(
        target, planning_harness,
        text_for=lambda sid: planned_from_text(sid, carrying=""))

    assert status == 0, output
    assert sent(target) == []
    (line,) = said_about_a_brief(output)
    assert story_id in line and BLOCK in line, line
    assert recorded_on(target.committed(story_id)) == ("", "")


def test_a_target_configuring_no_sync_command_files_nothing_and_is_told_nothing(
        tmp_path, planning_harness):
    """The plan carries the block, so the only reason nothing is filed is the
    target. Nothing is said about a brief at all — the reading the no-block
    session above reports its one line through."""
    target = a_target(tmp_path, "files-nothing", sync=None)

    status, output, story_id = plan_from_text(target, planning_harness)

    assert status == 0, output
    assert sent(target) == []
    assert questions_put(target) == []
    assert said_about_a_brief(output) == []
    assert target.planning.planned_paths(story_id) == [target.relative(story_id)]
    assert recorded_on(target.committed(story_id)) == ("", "")


# ==========================================================================
# 4. Every way the filing fails
# ==========================================================================


#: Every way the filing can fail at approval: what the sync command or the
#: filed-query command does instead, the configuration it needs, and what it
#: says on stderr where it says anything. Where it says nothing, the reason is
#: what the queue recorded against the entry.
FAILING_WAYS = {
    "the sync command refused the brief": dict(sync=REFUSES),
    "the sync command could not settle": dict(sync=CANNOT_SETTLE),
    "the sync command ran past its bound": dict(
        sync=OUTLASTS_ITS_BOUND, settings={SYNC_TIMEOUT_KEY: KILL_BOUND_SECONDS}),
    "the sync command named no reference": dict(sync=NAMES_NOTHING),
    "the filed-query command could not be asked": dict(query=CANNOT_BE_ASKED),
}
SAID_ON_STDERR = {
    "the sync command refused the brief": "the tracker refused the brief",
    "the sync command could not settle": "the tracker could not be reached",
    "the filed-query command could not be asked": "the tracker could not be asked",
}


def held_entry(root: Path, key: str) -> dict:
    """The entry this harness holds for `key`, wherever it holds it."""
    queue = outbox.queue_dir(root)
    for directory in (outbox.receipts_dir(root), queue,
                      outbox.in_flight_beside(queue)):
        path = outbox.entry_path(directory, key)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise AssertionError(f"this harness holds no entry for {key}")


@pytest.mark.parametrize("way", sorted(FAILING_WAYS))
def test_a_filing_that_fails_is_one_line_and_the_plan_is_still_committed_pushed_and_offered(
        way, tmp_path, planning_harness):
    """The exit status is the one an approved session that filed has, the plan
    is on the remote carrying no key, the run is still offered, and one line
    names the story and why. The filing really was attempted, so the line is
    about a failure rather than about a filing that never started: the entry
    landed, which only a reference the sync command named does, or the queue
    counted the attempt the transport made on it.

    The attempt is read off the queue rather than off what the stub recorded,
    because a stub killed at its bound can be killed, on a loaded machine,
    before it has written anything — which would be a claim about how fast the
    machine started it, not about the filing."""
    failing = FAILING_WAYS[way]
    target = a_target(tmp_path, "fails", sync=failing.get("sync", LANDS),
                      query=failing.get("query"), **failing.get("settings", {}))

    status, output, story_id = plan_from_text(target, planning_harness)

    assert status == 0, output
    entry = held_entry(target.planning.root, key_its_brief_files_under(
        target.committed(story_id), target.config()))
    assert entry["state"] == outbox.LANDED or entry["attempts"] == 1, entry
    reason = SAID_ON_STDERR.get(way) or entry["last_error"]
    naming = [line for line in output.splitlines()
              if story_id in line and reason in line]
    assert len(naming) == 1, output
    assert target.planning.planned_paths(story_id) == [target.relative(story_id)]
    branch = target.planning.planned_branch(story_id)
    assert f"refs/heads/{branch}" in remote_refs(target.planning.remote)
    assert recorded_on(target.committed(story_id)) == ("", "")
    assert RUN_OFFER.search(output), output
    assert questions_asked(target.questions) == []


@dataclasses.dataclass
class Said:
    """A stand-in for stdout recording each line written, beside how many
    questions the tracker had been asked when it was written."""

    target: Target
    lines: list = dataclasses.field(default_factory=list)
    partial: str = ""

    def asked_so_far(self) -> int:
        return len(sent(self.target)) + len(questions_put(self.target))

    def write(self, text: str) -> int:
        self.partial += text
        while "\n" in self.partial:
            line, self.partial = self.partial.split("\n", 1)
            self.lines.append((line, self.asked_so_far()))
        return len(text)

    def flush(self) -> None:
        pass


@pytest.fixture
def harness(tmp_path) -> Path:
    """A harness root holding the planning definitions, for the calls made
    in-process rather than through a script."""
    return build_harness(tmp_path / "in-process-harness", (ADDING, PRESERVING))


def a_plan_on_disk(tmp_path: Path, story_id: str = "story-417") -> Path:
    """A stamped plan carrying the block, where the approval would hold it."""
    path = tmp_path / "plans" / f"{story_id}.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(planned_from_text(story_id) + conftest.MANDATE_BLOCK,
                    encoding="utf-8")
    return path


def test_the_filing_is_announced_before_the_tracker_is_asked_anything(
        tmp_path, harness, monkeypatch):
    """The first line the filing prints names the story, says what the wait
    is worth in the terms its bounds are configured in, and was written before
    any question reached either command; by the time the key is recorded the
    tracker has been asked, so a zero there is a moment and not a count that
    never moves."""
    target = a_target(tmp_path, "announces")
    plan = a_plan_on_disk(tmp_path)
    said = Said(target)
    monkeypatch.setattr("sys.stdout", said)

    linked = own_brief.link("a-process", [plan], target.config(),
                            target.planning.root, harness)

    monkeypatch.undo()
    assert linked == [plan]
    assert said.lines, "the filing said nothing"
    first, asked_then = said.lines[0]
    assert plan.stem in first, said.lines
    assert own_brief.FILING_COST in first, said.lines
    assert asked_then == 0, said.lines
    recorded = [asked for line, asked in said.lines if CANONICAL in line]
    assert recorded and all(asked > 0 for asked in recorded), said.lines


def printed_by(call) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        call()
    return out.getvalue()


def test_a_landed_reference_that_cannot_be_read_back_is_one_line_and_records_no_key(
        tmp_path, harness, monkeypatch):
    """The entry lands and its receipt is then unreadable, so there is no
    reference to resolve. Its control is the announcement test above, where
    the same filing records the key."""
    target = a_target(tmp_path, "unreadable")
    plan = a_plan_on_disk(tmp_path)
    before = plan.read_bytes()
    real_sweep = outbox_sweep.sweep

    def sweep_then_spoil_the_receipt(*args, key=None, **kwargs):
        summary = real_sweep(*args, key=key, **kwargs)
        outbox.entry_path(outbox.receipts_dir(target.planning.root), key) \
            .write_text("not an entry\n", encoding="utf-8")
        return summary

    monkeypatch.setattr(outbox_sweep, "sweep", sweep_then_spoil_the_receipt)
    printed = printed_by(lambda: own_brief.link(
        "a-process", [plan], target.config(), target.planning.root, harness))

    (one,) = sent(target)
    assert plan.read_bytes() == before
    naming = [line for line in printed.splitlines()
              if plan.stem in line and one["key"] in line]
    assert len(naming) == 1, printed


def test_a_key_that_cannot_be_recorded_is_one_line_and_leaves_the_plan_as_it_was(
        tmp_path, harness):
    """The plan cannot be written, so the key the tracker answered goes nowhere;
    the line names the story and the plan it could not write."""
    target = a_target(tmp_path, "unwritable")
    plan = a_plan_on_disk(tmp_path)
    before = plan.read_bytes()
    plan.chmod(0o444)
    try:
        linked = []
        printed = printed_by(lambda: linked.extend(own_brief.link(
            "a-process", [plan], target.config(), target.planning.root,
            harness)))
    finally:
        plan.chmod(0o644)

    assert linked == []
    assert len(sent(target)) == 1
    assert plan.read_bytes() == before
    naming = [line for line in printed.splitlines()
              if plan.stem in line and str(plan) in line]
    assert len(naming) == 1, printed


# ==========================================================================
# 5. The approval at l5-run, and the plan-time check at both places
# ==========================================================================


def l5_run_approving(target: Target, story_id: str, harness: Path):
    """`l5-run` from a terminal, approving the waiting plan and then stopping
    at a stage no workflow defines, so the run goes no further."""
    return run_l5_run(target.planning, story_id, conftest.APPROVES_AND_RUNS,
                      script=harness / "scripts" / "l5-run")


def test_a_plan_left_unapproved_is_filed_for_and_linked_when_l5_run_approves_it(
        tmp_path, planning_harness):
    """Rejected at planning, so nothing is filed; approved when its story is
    run, so it is filed, sent and linked before it is committed, and the plan
    commit itself carries the key. Every line l5-run prints about the story
    after that names it by its brief, beside the lines before it, which the
    same reading reports."""
    target = a_target(tmp_path, "waits")
    status, output, story_id = plan_from_text(
        target, planning_harness, reply=REJECTS.encode())
    assert status == 1, output
    kept_worktree_in(output)
    assert sent(target) == []

    approved = l5_run_approving(target, story_id, planning_harness)

    assert approved.stdout.count(RUN_QUESTION) == 1, approved.stdout + approved.stderr
    assert UNDEFINED_STAGE in approved.stderr, approved.stderr
    assert len(sent(target)) == 1
    assert target.planning.planned_paths(story_id) == [target.relative(story_id)]
    assert recorded_on(target.committed(story_id)) == (CANONICAL, LABEL)
    published = one_publish(target.questions)
    assert the_document_question(published["document"])["key"] == CANONICAL
    assert status_moves_asked(target.questions, story_id) == [
        {"key": CANONICAL, "story_id": story_id, "status": item_update.PLANNED}]

    name = named(story_id, CANONICAL, LABEL)
    subjects = subjects_on_the_story_branch(target.planning, story_id)
    before, after = from_the_line_holding(
        approved.stdout, f"{KEY_FIELD}: {CANONICAL}")
    assert lines_naming_the_number(after, story_id, name, subjects) == []
    assert lines_naming_the_number(before, story_id, name, subjects) != []


#: What the run-time approval screen says, in words a developer reads, of a
#: plan that will file a brief for itself: that approving files a brief on the
#: tracker and records on the plan the key it lands under. Searched for within
#: one line, so words from the placement sentence beneath every plan and from a
#: plan's own line are not taken together for it.
SAYS_APPROVING_FILES_ITS_BRIEF = re.compile(
    r"approving files a brief\b.*\btracker\b.*\brecords\b.*\bkey\b")


def screen_l5_run_shows(target: Target, story_id: str, harness: Path) -> str:
    """What `l5-run` prints about the waiting plan before the developer
    answers: the short screen, then the full plan reading opens, where the key
    line is, then the menu again. The developer reads and then rejects, so
    nothing after the second question runs."""
    shown = run_l5_run(target.planning, story_id, conftest.READS + REJECTS,
                       script=harness / "scripts" / "l5-run")
    assert shown.stdout.count(RUN_QUESTION) == 2, shown.stdout + shown.stderr
    return shown.stdout[:shown.stdout.rindex(RUN_QUESTION)]


#: The plans the run-time screen is shown for: the target each is planned on,
#: what its session writes (None for the plan and the block), and whether
#: approving it files a brief for itself. The first files; the others are its
#: controls, planned by the same builder and read by the same reading.
SCREENED = {
    "carrying the block and no key, on a target that files": (
        dict(), None, True),
    "already carrying a key": (
        dict(), lambda sid: f"{planned_from_text(sid)}\n{KEY_FIELD}: {OWN_KEY}\n",
        False),
    "on a target configuring no sync command": (dict(sync=None), None, False),
    "carrying no block, on a target that files": (
        dict(), lambda sid: planned_from_text(sid, carrying=""), False),
}


@pytest.mark.parametrize("case", list(SCREENED))
def test_the_run_time_screen_says_approving_files_the_storys_brief_where_it_will(
        case, tmp_path, planning_harness):
    """A plan carrying the block and no key, on a target configuring a sync
    command, is shown — in the full plan reading opens, before it is
    answered — that approving files a brief for the story on the tracker and
    records its key on the plan. The same
    drive over a plan already carrying a key, over a plan carrying no block on
    a target that files, or on a target configuring no sync command, finds no
    such line: the case that files is the control that the reading finds the
    statement where it is made."""
    settings, text_for, files = SCREENED[case]
    target = a_target(tmp_path, "screens", **settings)
    status, output, story_id = plan_from_text(
        target, planning_harness, text_for=text_for, reply=REJECTS.encode())
    assert status == 1, output
    kept_worktree_in(output)

    screen = screen_l5_run_shows(target, story_id, planning_harness)

    stating = [line for line in screen.splitlines()
               if SAYS_APPROVING_FILES_ITS_BRIEF.search(line)]
    assert bool(stating) is files, screen


def names_the_field(text: str, field: str) -> bool:
    """Whether a line of `text` refuses the block naming `field`."""
    return any(f"$.{BLOCK}" in line and field in line
               for line in text.splitlines())


def test_a_block_the_checks_refuse_is_refused_at_both_places_and_filed_once_repaired(
        tmp_path, planning_harness):
    """Approved at planning and refused there for its block, naming the field,
    with nothing filed; refused alike when l5-run offers it; and filed and
    linked once the developer repairs the block in the worktree planning
    kept."""
    target = a_target(tmp_path, "refuses")
    status, output, story_id = plan_from_text(
        target, planning_harness, text_for=lambda sid: planned_from_text(
            sid, carrying=block(**{CHECKED_FIELD: UNDECLARED_VALUE})))

    assert status == 1, output
    assert names_the_field(output, CHECKED_FIELD), output
    assert sent(target) == []
    plan = kept_worktree_in(output) / target.relative(story_id)

    refused = l5_run_approving(target, story_id, planning_harness)

    assert refused.returncode != 0
    assert names_the_field(refused.stdout + refused.stderr, CHECKED_FIELD), \
        refused.stdout + refused.stderr
    assert UNDEFINED_STAGE not in refused.stderr
    assert sent(target) == []

    text = plan.read_text(encoding="utf-8")
    wrong = f"  {CHECKED_FIELD}: {UNDECLARED_VALUE}\n"
    assert wrong in text
    plan.write_text(text.replace(
        wrong, f"  {CHECKED_FIELD}: {BLOCK_VALUES[CHECKED_FIELD]}\n"),
        encoding="utf-8")

    repaired = l5_run_approving(target, story_id, planning_harness)

    assert UNDEFINED_STAGE in repaired.stderr, repaired.stdout + repaired.stderr
    assert len(sent(target)) == 1
    assert recorded_on(target.committed(story_id)) == (CANONICAL, LABEL)


# ==========================================================================
# 6. The plan-time check of the block, and the pre-flight that makes none
# ==========================================================================


@dataclasses.dataclass
class Checked:
    """A target to check plans against, and the harness root holding the
    definitions they name."""

    root: Path
    harness: Path

    def configure(self, workflow: str, extra: str = "") -> None:
        (self.root / ".harness" / "config.yaml").write_text(
            TARGET_CONFIG.format(workflow=workflow, tests_dir=TESTS_DIR,
                                 logs_dir=TARGET_LOGS_DIR) + extra,
            encoding="utf-8")

    def problems(self, text: str) -> list[str]:
        """What the plan-time check reports about `text`, stamped."""
        path = self.root / ".harness" / "stories" / "story-900.yaml"
        path.write_text(text + conftest.MANDATE_BLOCK, encoding="utf-8")
        return plan_validation.artifact_problems(
            [path], ADDING["stages"], self.root, self.harness,
            ADDING["name"]).get(path, [])


@pytest.fixture
def checked(tmp_path, harness) -> Checked:
    root = tmp_path / "checked-target"
    (root / ".harness" / "stories").mkdir(parents=True)
    checking = Checked(root, harness)
    checking.configure(ADDING["name"])
    return checking


def about_the_block(problems: list[str]) -> list[str]:
    return [problem for problem in problems if f"$.{BLOCK}" in problem]


def test_a_well_formed_block_is_not_refused(checked):
    """The control for every refusal below."""
    assert checked.problems(planned_from_text("story-900")) == []


@pytest.mark.parametrize("field", own_brief.FIELDS)
def test_a_block_leaving_out_a_field_the_brief_needs_is_refused_naming_it(
        field, checked):
    assert set(own_brief.FIELDS) <= set(BRIEF_SHAPE["required"])
    refused = about_the_block(checked.problems(
        planned_from_text("story-900", carrying=block(**{field: None}))))
    assert len(refused) == 1 and field in refused[0], refused


def test_a_block_naming_a_value_no_declaration_allows_is_refused_as_hand_filing_refuses_it(
        checked):
    """The refusal carries hand filing's own words for the same brief, so the
    plan-time check holds it to the rules a brief filed by hand is held to
    rather than to a second statement of them."""
    text = planned_from_text("story-900", carrying=block(
        **{CHECKED_FIELD: UNDECLARED_VALUE}))
    composed, _ = own_brief.compose(parsed(text), {})
    by_hand = brief_filing.file_brief(
        composed, harness_config.load_config(checked.root), checked.root,
        checked.harness)
    assert not by_hand.filed and by_hand.detail

    (refused,) = about_the_block(checked.problems(text))

    assert CHECKED_FIELD in refused
    assert by_hand.detail in refused


def test_a_block_naming_a_kind_the_list_records_as_replaced_is_refused_naming_its_replacement(
        checked):
    """The target keeps a list of kinds of its own, recording one kind's old
    name. The block naming the kind itself is accepted."""
    kinds = checked.root / "kinds.json"
    kinds.write_text(json.dumps(
        {schema_validator.VOCABULARY_ENTRIES: list(recording_a_rename([OLD_NAME]))}),
        encoding="utf-8")
    checked.configure(ADDING["name"], f"{KINDS_FILE_KEY}: kinds.json\n")

    refused = about_the_block(checked.problems(planned_from_text(
        "story-900", carrying=block(**{KIND_FIELD: OLD_NAME}))))
    accepted = about_the_block(checked.problems(planned_from_text(
        "story-900", carrying=block(**{KIND_FIELD: RENAMED}))))

    assert len(refused) == 1 and RENAMED in refused[0], refused
    assert accepted == []


def test_a_block_whose_brief_would_name_an_undefined_workflow_is_refused_naming_it(
        checked):
    """The plan names no workflow, so its brief takes the configured one;
    configured as a name no definition carries, the block is refused, and
    configured as one the harness defines, the same plan is accepted."""
    unnamed = planned_from_text("story-900", workflow=None)

    checked.configure(CONFIGURED)
    refused = about_the_block(checked.problems(unnamed))
    checked.configure(ADDING["name"])
    accepted = about_the_block(checked.problems(unnamed))

    assert len(refused) == 1 and CONFIGURED in refused[0], refused
    assert accepted == []


def test_a_plan_carrying_a_key_is_not_checked_for_its_block(checked):
    """A plan carrying a key is never filed for, so its block decides nothing.
    The same malformed block on a plan carrying none is refused."""
    malformed = planned_from_text("story-900", carrying=block(
        **{CHECKED_FIELD: UNDECLARED_VALUE}))

    assert about_the_block(checked.problems(
        f"{malformed}\n{KEY_FIELD}: {OWN_KEY}\n")) == []
    assert about_the_block(checked.problems(malformed)) != []


def a_story_carrying(tmp_path: Path, text: str) -> tuple[Path, Path, Path]:
    """A target a run completes in, its story carrying `text` as well, and the
    journal its sync command and its runner write to."""
    journal = tmp_path / "journal.txt"
    target = a_swept_target(tmp_path / "run-target", journal)
    story = target / ".harness" / "stories" / f"{SWEPT_STORY}.yaml"
    story.write_text(story.read_text(encoding="utf-8") + "\n" + text,
                     encoding="utf-8")
    subprocess.run(["git", "-C", str(target), "commit", "-qam",
                    "the story classifies its own brief"], check=True)
    return target, journal, story


def test_a_run_refuses_no_artifact_for_its_block(tmp_path):
    """The run's pre-flight reads nothing of the block: a story whose block
    the plan-time check refuses still runs to completion. The plan-time check
    refusing the same story is the control."""
    harness_root = conftest.materialize_workflow(SWEPT_WORKFLOW,
                                                 tmp_path / "run-harness")
    target, journal, story = a_story_carrying(
        tmp_path, block(**{CHECKED_FIELD: UNDECLARED_VALUE}))

    status = run_swept(target, harness_root, SweepRunner(target, journal))

    assert status == 0
    assert story_coordinator.load_state(conftest.run_dir_for(
        target, SWEPT_STORY)).status == story_coordinator.COMPLETED_EXECUTION_STATUS
    assert about_the_block(plan_validation.artifact_problems(
        [story], SWEPT_WORKFLOW["stages"], target, harness_root,
        SWEPT_WORKFLOW["name"]).get(story, [])) != []


@dataclasses.dataclass
class Drove:
    """What `l5-run` came to when it drove a run of the story: the status it
    returned, the keys the sync command had been handed when the run itself
    returned, and those it had been handed by the time `l5-run` returned."""

    status: int
    filed_by_the_run: list
    filed_by_l5_run: list


def keys_filed(journal: Path) -> list[str]:
    """The key of each filing the swept target's sync command was handed."""
    return [line.split()[1] for line in journal_lines(journal)
            if line.startswith("filed ")]


def l5_run_driving(monkeypatch, target: Path, journal: Path,
                   harness_root: Path, runner: SweepRunner) -> Drove:
    """`scripts/l5-run`'s own `main`, invoked from inside `target` naming the
    story by its number. The run it drives is the coordinator's own
    `run_story`, handed this module's harness root and `runner` in place of a
    model; everything after it is the script's."""
    script = conftest.load_script("l5-run")
    run_story = story_coordinator.run_story
    filed_by_the_run: list[str] = []

    def the_run(story_id, _harness_root, target_root, **options):
        status = run_story(story_id, harness_root, target_root, runner,
                           sleep=lambda _seconds: None, **options)
        filed_by_the_run.extend(keys_filed(journal))
        return status

    monkeypatch.setattr(story_coordinator, "run_story", the_run)
    monkeypatch.setattr(script, "HARNESS_ROOT", harness_root)
    monkeypatch.setattr("sys.argv", [script.PROCESS, brief_key.STORY_OPTION,
                                     SWEPT_STORY])
    monkeypatch.chdir(target)
    returned = []
    printed_by(lambda: returned.append(script.main()))
    return Drove(returned[0], filed_by_the_run, keys_filed(journal))


def test_l5_run_files_the_brief_after_a_run_it_drove_completes_and_the_run_itself_files_none(
        tmp_path, monkeypatch):
    """A story carrying the block and no key is run through `l5-run`. When the
    run returns, completed, neither of its sweeps has handed the sync command
    the story's brief; by the time `l5-run` returns it has been handed it once
    — the completion attempt `l5-run` makes after the run. The run escalating
    below is the control, where the same drive finds nothing handed."""
    harness_root = conftest.materialize_workflow(SWEPT_WORKFLOW,
                                                 tmp_path / "run-harness")
    target, journal, story = a_story_carrying(tmp_path, block())

    drove = l5_run_driving(monkeypatch, target, journal, harness_root,
                           SweepRunner(target, journal))

    assert drove.status == 0
    assert story_coordinator.load_state(conftest.run_dir_for(
        target, SWEPT_STORY)).status == story_coordinator.COMPLETED_EXECUTION_STATUS
    assert drove.filed_by_the_run == []
    assert drove.filed_by_l5_run == [key_its_brief_files_under(
        story.read_text(encoding="utf-8"), harness_config.load_config(target))]


def test_l5_run_files_nothing_after_a_run_it_drove_that_did_not_complete(
        tmp_path, monkeypatch):
    """The same drive, its run stopped at its writing stage: the run returns
    without completing, and nothing has been handed the sync command when
    `l5-run` returns. The completed drive above, which finds the story's brief
    handed, is the control."""
    harness_root = conftest.materialize_workflow(SWEPT_WORKFLOW,
                                                 tmp_path / "run-harness")
    target, journal, _ = a_story_carrying(tmp_path, block())

    drove = l5_run_driving(monkeypatch, target, journal, harness_root,
                           SweepRunner(target, journal, fails_at=SWEPT_WRITING))

    assert drove.status != 0
    assert story_coordinator.load_state(conftest.run_dir_for(
        target, SWEPT_STORY)).status in story_coordinator.CONTINUED_RUN_STATUSES
    assert drove.filed_by_l5_run == []


# ==========================================================================
# 7. The completion attempt
# ==========================================================================


@dataclasses.dataclass
class Unlinked:
    """A plan approved while the tracker could not be reached: committed and
    pushed carrying no key, its brief offered once under `key`."""

    target: Target
    story_id: str
    key: str

    @property
    def branch(self) -> str:
        return self.target.planning.planned_branch(self.story_id)


def unlinked(tmp_path: Path, harness: Path, name: str, *,
             sync: str = CANNOT_SETTLE, query=None, item_does: str = "") -> Unlinked:
    target = a_target(tmp_path, name, sync=sync, query=query, item_does=item_does)
    status, output, story_id = plan_from_text(target, harness)
    assert status == 0, output
    (key,) = keys_sent(target)
    assert recorded_on(target.committed(story_id)) == ("", "")
    assert questions_asked(target.questions) == []
    return Unlinked(target, story_id, key)


def git(repository: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repository), *args],
                          capture_output=True, text=True, check=True).stdout


def a_clone_on_the_story_branch(tmp_path: Path, plan: Unlinked) -> Path:
    """Another clone of the remote, standing on the story branch, as the
    machine a story is run on can be."""
    clone = tmp_path / "another-clone"
    subprocess.run(["git", "-C", str(tmp_path), "clone", "-q", "-b", plan.branch,
                    str(plan.target.planning.remote), str(clone)], check=True)
    git(clone, "config", "user.email", "t@example.com")
    git(clone, "config", "user.name", "T")
    return clone


def the_checkout_on_the_story_branch(plan: Unlinked) -> Path:
    """The developer's own checkout, the one whose queue holds what approval
    filed, standing on the story branch."""
    root = plan.target.planning.root
    remote = f"origin-{root.name}"
    git(root, "fetch", "-q", remote)
    git(root, "checkout", "-q", "-b", plan.branch, "--track",
        f"{remote}/{plan.branch}")
    return root


def as_completed(tree: Path, plan: Unlinked,
                 status: str = story_coordinator.COMPLETED_EXECUTION_STATUS) -> Path:
    """Leave the run directory a run of the story that ended `status` leaves,
    through the coordinator's own state writer."""
    run_dir = conftest.run_dir_for(tree, plan.story_id)
    run_dir.mkdir(parents=True)
    story_coordinator.save_state(run_dir, story_coordinator.RunState(
        story_id=plan.story_id, branch=plan.branch, status=status))
    return run_dir


def completed(plan: Unlinked, harness: Path, tree: Path) -> str:
    """What the completion attempt printed, made as l5-run makes it."""
    return printed_by(lambda: own_brief.complete(plan.story_id, harness, tree))


def test_a_brief_that_could_not_reach_the_tracker_is_linked_when_the_run_completes_in_another_clone(
        tmp_path, planning_harness):
    """In a clone that never saw the approval, the brief composed from the
    committed plan files under the key the approval offered, lands, and is
    resolved; the key is committed alone on top of what the run left, the
    branch pushed, and the committed plan published onto the item as ready to
    merge. A tracked file the run left changed stays out of the commit, and
    the run directory is left exactly as it was."""
    plan = unlinked(tmp_path, planning_harness, "completes")
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    (clone / "README.md").write_text("an edit nothing committed\n",
                                     encoding="utf-8")
    run_dir = as_completed(clone, plan)
    run_files = files_under(run_dir)
    tip = git(clone, "rev-parse", "HEAD").strip()
    relative = plan.target.relative(plan.story_id)

    printed = completed(plan, planning_harness, clone)

    assert keys_sent(plan.target) == [plan.key, plan.key], printed
    assert committed_paths(clone, "HEAD") == [relative]
    assert git(clone, "rev-parse", "HEAD~1").strip() == tip
    committed = git(clone, "show", f"HEAD:{relative}")
    assert recorded_on(committed) == (CANONICAL, LABEL)
    assert " M README.md" in git(clone, "status", "--porcelain")
    head = git(clone, "rev-parse", "HEAD").strip()
    assert remote_refs(plan.target.planning.remote)[
        f"refs/heads/{plan.branch}"] == head

    published = one_publish(plan.target.questions)
    assert the_document_question(published["document"]) == {
        "key": CANONICAL, "story_id": plan.story_id,
        "document": item_update.projection(plan.story_id, committed)}
    assert f"{head}\trefs/heads/{plan.branch}" in published["refs"]
    # Since story-307 ready_to_merge is a question of its own after the
    # publish, and the publish names the revision the key's push landed at.
    assert published["document"]["revision"] == head
    assert status_moves_asked(plan.target.questions, plan.story_id) == [
        {"key": CANONICAL, "story_id": plan.story_id,
         "status": item_update.READY_TO_MERGE}]

    # Nothing was written into the run directory; the same comparison
    # reports a file planted there.
    assert files_under(run_dir) == run_files
    (run_dir / "planted.txt").write_text("planted\n", encoding="utf-8")
    assert files_under(run_dir) != run_files

    name = named(plan.story_id, CANONICAL, LABEL)
    subjects = tuple(git(clone, "log", "--format=%s").splitlines())
    before, after = from_the_line_holding(printed, f"{KEY_FIELD}: {CANONICAL}")
    assert lines_naming_the_number(after, plan.story_id, name, subjects) == []
    assert lines_naming_the_number(before, plan.story_id, name, subjects) != []


def test_a_copy_the_command_refuses_at_completion_still_leaves_ready_to_merge_asked(
        tmp_path, planning_harness):
    """Since story-307 the completion attempt asks ready_to_merge in a
    question of its own, whatever the publish answered: an item command that
    refuses every document question and answers every status one leaves the
    item told the story is ready to merge, and each outcome is printed on a
    line of its own, naming the story by its brief.

    The document question the same command recorded, and the refusal's own
    line, are the control that the publish did fail."""
    plan = unlinked(tmp_path, planning_harness, "refuses-the-copy",
                    item_does=REFUSES_A_DOCUMENT)
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    as_completed(clone, plan)

    printed = completed(plan, planning_harness, clone)

    the_document_question(one_publish(plan.target.questions)["document"])
    assert status_moves_asked(plan.target.questions, plan.story_id) == [
        {"key": CANONICAL, "story_id": plan.story_id,
         "status": item_update.READY_TO_MERGE}]
    name = named(plan.story_id, CANONICAL, LABEL)
    naming = [line for line in printed.splitlines() if name in line]
    refused = [line for line in naming if REFUSES_A_DOCUMENT_SAYING in line]
    assert len(refused) == 1, printed
    told = [line for line in naming if REFUSES_A_DOCUMENT_SAYING not in line
            and item_update.READY_TO_MERGE in line]
    assert len(told) == 1, printed


def test_the_completion_commit_is_not_taken_for_a_completion_escalation_pause_or_mid_run_commit(
        tmp_path, planning_harness):
    """Each of the coordinator's readers of a story's commits is asked about
    the subject the completion attempt committed under, and recognises none.
    Each is shown recognising a subject of its own kind, so a None is a
    reading rather than a reader that recognises nothing."""
    plan = unlinked(tmp_path, planning_harness, "subject")
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    as_completed(clone, plan)

    completed(plan, planning_harness, clone)
    subject = git(clone, "log", "-1", "--format=%s").strip()

    story_id = plan.story_id
    assert story_coordinator.escalated_story(subject) is None
    assert story_coordinator.paused_story(subject) is None
    assert story_coordinator.mid_run_story(subject) is None
    completion = story_coordinator.completion_commit_subject(story_id, "")
    assert not subject.startswith(completion), subject

    assert story_coordinator.escalated_story(
        story_coordinator.escalation_commit_subject(story_id, "a-stage")) == story_id
    assert story_coordinator.paused_story(
        story_coordinator.pause_commit_subject(story_id, "a-stage")) == story_id
    assert story_coordinator.mid_run_story(
        story_coordinator.mid_run_commit_subject(story_id, "a checkpoint")) == story_id
    assert story_coordinator.completion_commit_subject(
        story_id, TITLE).startswith(completion)


#: What approval can leave in the developer's own checkout when the key could
#: not be recorded, how the tracker is put right before the run completes, and
#: how many times the sync command has then been handed the brief in all.
LEFT_IN_THE_CHECKOUT = {
    "the brief waiting in the queue": dict(
        sync=CANNOT_SETTLE, query=None, fix="sync", sent=2),
    "the brief landed and its key unresolved": dict(
        sync=LANDS, query=CANNOT_BE_ASKED, fix="query", sent=1),
}


@pytest.mark.parametrize("left", sorted(LEFT_IN_THE_CHECKOUT))
def test_the_completion_attempt_in_the_checkout_that_filed_finds_the_entry_it_left(
        left, tmp_path, planning_harness):
    """In the checkout whose queue holds what approval filed, the attempt
    finds that entry rather than filing a second: a waiting entry is sent
    again under its own key, and a landed one is not sent at all, its
    reference resolved where it is. Either way the key is recorded."""
    case = LEFT_IN_THE_CHECKOUT[left]
    plan = unlinked(tmp_path, planning_harness, "same-checkout",
                    sync=case["sync"], query=case["query"])
    if case["fix"] == "sync":
        plan.target.sync_does(LANDS)
    else:
        plan.target.query_does(plan.target.answers)
    tree = the_checkout_on_the_story_branch(plan)
    as_completed(tree, plan)

    printed = completed(plan, planning_harness, tree)

    assert keys_sent(plan.target) == [plan.key] * case["sent"], printed
    committed = git(tree, "show", f"HEAD:{plan.target.relative(plan.story_id)}")
    assert recorded_on(committed) == (CANONICAL, LABEL)
    the_document_question(one_publish(plan.target.questions)["document"])
    assert status_moves_asked(plan.target.questions, plan.story_id) == [
        {"key": CANONICAL, "story_id": plan.story_id,
         "status": item_update.READY_TO_MERGE}]


def test_a_push_that_did_not_land_publishes_nothing_sends_no_status_and_says_so(
        tmp_path, planning_harness):
    """The key is committed in the clone and the remote refuses the branch's
    update, so no item may name the commit: nothing is published, no status is
    sent, and a line says what was withheld and why. The landed completion
    above, built alike, is the control that publishes."""
    plan = unlinked(tmp_path, planning_harness, "unpushed")
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    as_completed(clone, plan)
    refs = remote_refs(plan.target.planning.remote)
    refuse_updates_of(plan.target.planning.remote, plan.branch)

    printed = completed(plan, planning_harness, clone)

    committed = git(clone, "show", f"HEAD:{plan.target.relative(plan.story_id)}")
    assert recorded_on(committed) == (CANONICAL, LABEL)
    assert remote_refs(plan.target.planning.remote) == refs
    assert questions_asked(plan.target.questions) == []
    assert any(CANONICAL in line and plan.branch in line
               for line in printed.splitlines()), printed
    # Since story-307 the line saying no status was sent also says how the
    # board hears once the branch is on the remote, in the one sentence the
    # coordinator composes for every line withholding ready_to_merge.
    hears = story_coordinator.board_hears_through_reconcile(
        harness_config.load_config(clone), plan.branch)
    assert any(CANONICAL in line and hears in line
               for line in printed.splitlines()), (hears, printed)


def names_an_adapter(tree: Path) -> dict:
    """Rewrite the tree's configuration to name the GitLab adapter in place of
    its tracker commands, and return it as it then reads."""
    config_file = tree / ".harness" / "config.yaml"
    commands = tuple(f"{key}:" for key in tracker.COMMAND_KEYS.values())
    kept = [line for line in config_file.read_text(encoding="utf-8").splitlines()
            if not line.startswith(commands)]
    config_file.write_text(
        "\n".join(kept) + "\n" + conftest.gitlab_block_text(**{
            conftest.gitlab_setting("project"): conftest.GLAB_REMOTE_PROJECT}),
        encoding="utf-8")
    return harness_config.load_config(tree)


def test_a_push_that_did_not_land_says_the_plans_copy_catches_up_beside_the_status(
        tmp_path, planning_harness):
    """Since story-308 the line saying nothing was published says how the copy
    catches up too. The sentence speaks of the copy only where the tracker is
    an adapter `l5-reconcile` can read, so the clone the run completed in names
    one: the brief is filed on the fake `glab`, its key committed, and the push
    refused.

    The control is the sentence a completed run's own withheld status ends
    with, which names the branch and the command alike and speaks of no copy;
    the line carries the other."""
    plan = unlinked(tmp_path, planning_harness, "unpushed-adapter")
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    config = names_an_adapter(clone)
    as_completed(clone, plan)
    environment, ledger = conftest.fake_glab(tmp_path)
    refuse_updates_of(plan.target.planning.remote, plan.branch)

    with conftest.glab_environment(environment):
        printed = completed(plan, planning_harness, clone)

    (issue,) = conftest.glab_issues(ledger)
    key, _ = recorded_on(git(clone, "show", f"HEAD:{plan.target.relative(plan.story_id)}"))
    assert key == str(issue["iid"]), printed
    with_the_copy, the_move_alone = (
        story_coordinator.board_hears_through_reconcile(config, plan.branch, copy=copy)
        for copy in (True, False))
    assert with_the_copy != the_move_alone
    assert any(line.endswith(with_the_copy) for line in printed.splitlines()), printed
    assert the_move_alone not in printed
    # Nothing was copied onto the issue and it was not moved.
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_EDIT) == []
    assert conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE) != []


def test_a_push_that_exited_zero_without_moving_the_remote_announces_nothing_in_the_runs_words(
        tmp_path, planning_harness, monkeypatch):
    """git reports the push of the key commit as made and the remote's branch
    does not move. The attempt pushes as the run's own completion pushes, read
    back, so this is a push that did not land and `may_announce` does not
    hold: nothing is published onto the item, so no ready_to_merge is sent,
    and what the attempt says of it is what the run's completion says of a
    push that did not land — the account and the opening the coordinator
    composes from the push this attempt made. Nothing is written into the run
    directory.

    The landed completion at the head of this section, built alike, is the
    control that publishes; the planted file is the control for the run
    directory's comparison.
    """
    plan = unlinked(tmp_path, planning_harness, "moves-nothing")
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    run_dir = as_completed(clone, plan)
    run_files = files_under(run_dir)
    refs = remote_refs(plan.target.planning.remote)
    pushes = []
    real = story_coordinator.push_story_branch

    def watched(tree, *rest, **named):
        push = real(tree, *rest, **named)
        pushes.append((tree, push))
        return push

    with monkeypatch.context() as patch:
        patch.setattr(story_coordinator, "push_story_branch", watched)
        on_path(patch, git_that(tmp_path / "push-moves-nothing",
                                answers_at_once(), act=PUSH))
        printed = completed(plan, planning_harness, clone)

    [(tree, push)] = pushes
    assert push.pushed is not None and push.pushed.succeeded, push
    assert push.landed is False
    assert push.may_announce is False
    assert remote_refs(plan.target.planning.remote) == refs
    committed = git(clone, "show", f"HEAD:{plan.target.relative(plan.story_id)}")
    assert recorded_on(committed) == (CANONICAL, LABEL)

    assert questions_asked(plan.target.questions) == []

    lines = printed.splitlines()
    account = (f"{own_brief.COMPLETION_PROCESS}: "
               f"{story_coordinator.push_account(push, tree)}")
    assert account in lines, printed
    opening = story_coordinator.push_opening(push)
    assert opening == story_coordinator.PUSH_NOT_REACHED.format(
        branch=plan.branch, remote=push.remote)
    assert any(opening in line and CANONICAL in line
               for line in lines if line != account), printed

    assert files_under(run_dir) == run_files
    (run_dir / "planted.txt").write_text("planted\n", encoding="utf-8")
    assert files_under(run_dir) != run_files


def test_a_commit_that_fails_leaves_the_tree_as_it_found_it(
        tmp_path, planning_harness):
    """A hook refuses the commit, so the key recorded on the plan is taken back
    off it: the plan is as the run left it, nothing is staged, the branch has
    not moved, and nothing is pushed or published."""
    plan = unlinked(tmp_path, planning_harness, "uncommitted")
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    as_completed(clone, plan)
    relative = plan.target.relative(plan.story_id)
    before = (clone / relative).read_bytes()
    tip = git(clone, "rev-parse", "HEAD").strip()
    refs = remote_refs(plan.target.planning.remote)
    refuse_commits_of_story_artifacts(
        Planning(clone, plan.target.planning.bin_dir,
                 clone / Path(relative).parent, plan.target.planning.log),
        tmp_path / "hooks")

    printed = completed(plan, planning_harness, clone)

    assert keys_sent(plan.target) == [plan.key, plan.key], printed
    assert (clone / relative).read_bytes() == before
    assert git(clone, "status", "--porcelain", "--", relative) == ""
    assert git(clone, "rev-parse", "HEAD").strip() == tip
    assert remote_refs(plan.target.planning.remote) == refs
    assert questions_asked(plan.target.questions) == []


@pytest.mark.parametrize("status", story_coordinator.CONTINUED_RUN_STATUSES)
def test_nothing_is_attempted_for_a_run_that_escalated_or_paused(
        status, tmp_path, planning_harness):
    """A run that will be resumed is not over, and its plan is not touched:
    the brief is not filed again, the plan and the branch are as they were,
    and nothing is published. The completed run above is the control."""
    plan = unlinked(tmp_path, planning_harness, "continues")
    plan.target.sync_does(LANDS)
    clone = a_clone_on_the_story_branch(tmp_path, plan)
    as_completed(clone, plan, status)
    relative = plan.target.relative(plan.story_id)
    before = (clone / relative).read_bytes()
    tip = git(clone, "rev-parse", "HEAD").strip()

    completed(plan, planning_harness, clone)

    assert keys_sent(plan.target) == [plan.key]
    assert (clone / relative).read_bytes() == before
    assert git(clone, "rev-parse", "HEAD").strip() == tip
    assert questions_asked(plan.target.questions) == []
