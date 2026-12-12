"""Independent validation for the filed query: asking one command what is
already filed against a path set.

Written from the story's acceptance criteria rather than from the
implementation. The subjects are kept apart deliberately:

  * **the question.** Observed at the command rather than inferred from the
    call: a fake writes what it read on stdin to a file, and the test parses
    that file and requires it to be one JSON document carrying exactly the
    paths that were asked about.

  * **the answer.** What the command reported and nothing else — a minimal
    item gets no summary and no paths, and a command that reported no items
    has none invented for it.

  * **nothing known against nothing filed.** The two are driven side by side
    and required to agree in the item list and differ in the flag, because a
    caller that can only read the items would report silence as agreement.

  * **every way of knowing nothing.** Absent, unlaunchable, an argument list
    with nothing in it, a command string that cannot be split, a non-zero
    exit, a timeout, prose beside the document, valid JSON of the wrong
    shape, more stdout than the harness reads, and a configuration that was
    refused. Each is driven on its own against a fake this module wrote,
    because a repair can get one right while getting another wrong, and the
    reasons are then required to differ from one another: "nothing known" is
    not the whole answer, "which way it was" is.

  * **the bounds, none of them silent.** The item cap, the per-field length
    bound and the stdout quantity bound are each driven past, and each is
    required to name what it left out in the answer it returns.

  * **the kill.** A command that never exits is observed being killed — by
    the wall-clock time the call took, not by the arguments it was handed —
    and the child it backgrounded is observed gone from the process table,
    by the pid the fixture recorded, polled so a kill that lands in a
    millisecond costs a millisecond. The marker the child would have written
    after its sleep is then checked once, with nothing waited for: a child
    that finished its sleep also leaves the process table and leaves the
    marker behind, so the absence of both is what says "killed" rather than
    "finished". A run in which the leader was killed before it had
    backgrounded the child has no pid to decide by and reports through
    `machine_load.inconclusive` rather than passing on nothing, and so does a
    run whose call came back no sooner than the child's sleep: the kill may
    then have landed after the child had written, and the marker says nothing
    about the group either way.

  * **the shape.** `schemas/filed-items.schema.json` is a live harness
    artifact and is the subject of the assertions that name it: a conforming
    document is accepted and each way of malforming it is refused. The
    generic sweeps in `tests/test_artifact_schemas.py` already cover it as
    one of the shipped schemas — that it is registered, that every required
    name is a declared property, that it constrains nothing the validator
    cannot check — so what is added here is the coverage particular to this
    shape, beside the module whose answer it describes.

  * **the seam and its absence of callers.** Scans over `orchestration/` and
    `scripts/`, each shown reporting a violation planted in a throwaway root.

  * **the GitHub adapter.** `orchestration/github_tracker.py`, `scripts/l5-init`
    and this repository's own `.harness/config.yaml` are live harness
    artifacts and are the subjects of the assertions that name them: what
    this repository ships is read as it ships. One adapter answers every job
    the tracker seam asks, so the sync job and the query job are two jobs of
    one subject declaring their markers once rather than two files that have
    to be held to agreeing. It is run in this process against the fake `gh`
    conftest writes, so "the pair agrees" is a fact about what the jobs do
    rather than about what a declaration says.

  * **the board, on two readings of the adapter's settings.** The mechanics
    are the adapter's and the values are a target's, so the same assertions
    are made of both: this repository's own tracker block, handed nothing
    beside it, and the adapter's declared defaults handed exactly the board
    values that block sets. An entry reaches the board in the configured
    column; every failure below the issue's creation answers with the code
    the transport reads as transient, with the issue still filed; an entry
    whose board call failed reaches the board on the next sweep with no
    second issue created; an item the board already reports a Status for is
    left where it is; and an item whose field values could not be read is
    answered transiently rather than overwritten.

  * **the classification a filed brief carries.** A brief's category,
    severity, confidence, effort and workflow reach the board as
    single-select fields, and its kind is shown in one place: its board
    field where one is named, and otherwise its label beside the one every
    entry gets. The values driven are resolved from
    `schemas/story-brief.schema.json`'s enums and from the harness's own
    workflow listing rather than written here, so a category added to the
    schema is a case in the sweep without this module being edited. The two
    rules that differ are driven apart: a kind label the repository does not
    have is created and then applied, while a field the board does not have
    — or an option it does not offer — leaves the filing pending, the issue
    it made named, until the board has it, when the next sync lands on that
    same issue. Where the board lacks more than one, the reason names each.

  * **the column a filed brief lands in.** Routing rather than a verdict:
    this repository's tracker block is driven with nothing beside it over a
    deferring category, the same category under a path the rule overrides on,
    a path that merely begins like one, a category no list names, a payload
    carrying no paths and an entry that is not a brief at all — and the column
    each reaches is asserted. Every category and every path driven is chosen
    out of the two lists that block declares rather than written here. The
    same block with its deferred column emptied is driven over the same cases
    and files every one of them at its new-item column, which is what a
    target that has configured none of this gets, and a brief a person then
    moves out of the column it landed in is left where they put it.

  * **what a target that configures nothing gets.** The adapter's declared
    defaults name no project, no column, no field and no deferring category,
    while this repository's block names every one of them — asserted of the
    declaration the adapter reads its settings against, so a value particular
    to this deployment cannot reach every other target as a default.

  * **this repository's own configuration, end to end.** The sync job files a
    brief on this repository's tracker block, and the harness's own query and
    fetch, handed the configuration `.harness/config.yaml` holds, answer for
    it and fetch it back whole.

Every absence asserted here carries a demonstration that it can fail:

  * "no item is synthesized" sits beside an answering command whose items are
    read back field by field, so an empty tuple is a fact about what the
    command said rather than about a reader that finds nothing;
  * "the excess was not truncated silently" sits beside the same answer's
    `unchecked`, whose reason for each path must name the bound and the count;
  * "the backgrounded child is gone, and wrote nothing" sits beside the same
    child spawned by a command that exits normally, which is seen still in the
    process table once its leader has answered — the predicate the kill case
    negates, holding where the group was not killed — and where the marker it
    writes does then appear;
  * "`filed_query.py` is the only source that reads the command key" and "no
    source imports it" each sit beside a throwaway root with a second reader
    and an importer planted in it, which the same scans report;
  * "a payload carrying no paths writes no path marker" sits beside the same
    filing with paths, whose body carries one marker per path;
  * "no item was added" and "no `item-edit` was made" each sit beside the same
    drive with nothing broken, where the item is added and the Status written,
    which the fake's record of every board call it was made shows;
  * "no second issue was created" sits beside a filing under a different key,
    which does create one;
  * "the defaults name no project, no column and no field" sits beside the
    same search over this repository's settings, which names them;
  * "the defaults name neither column the routing chooses between" sits
    beside the same search over the defaults with both names set, which
    reports each;
  * "a payload carrying no category adds no label and creates none" sits beside
    the same filing of a brief, which does both;
  * "no kind label beside a category field" sits beside the same brief filed
    where no board field holds the kind, which carries the label;
  * "the field the board lacks is not written" sits beside the next sync of
    the same entry once the board has the field or the option, which writes
    it on the same issue;
  * "the field the board already reports is not edited" sits beside a field
    cleared on the same item, which is written by the same filing;
  * "the label the sync job creates is what lets it be applied" sits beside
    the same filing against a fake told to answer the create with nothing,
    which refuses the add;
  * "a filing lists no project" sits beside the fake invoked with the listing
    directly, which its ledger records;
  * "a job the adapter does not answer to prints nothing and reaches nothing"
    sits beside the same question asked as the sync job, which files an
    issue and prints its reference;
  * "no job but the sync answers a failure with the transient code" sits
    beside the sync job failed below the issue's creation, which does.

Every command driven as a `filed_query_command` here is a file this module
wrote, and `fixture_command_problems` is what makes that a checked property
rather than a habit. Nothing here reaches a network: the GitHub adapter is
run against the fake `gh` conftest writes, named through
`launching.GH_COMMAND_VARIABLE`.
"""
from __future__ import annotations

import ast
import difflib
import inspect
import json
import re
import time
from pathlib import Path
from typing import NamedTuple

import pytest

import adapters
import brief_fetch
import command_transport
import conftest
import filed_query
import github_tracker
import harness_config
import harness_source
import launching
import machine_load
import schema_validator
import tracker
from conftest import (  # the shared kill bounds and helpers, from their one home
    CHILD_SLEEP_SECONDS,
    KILL_BOUND_SECONDS,
    KILL_CEILING_SECONDS,
    LONGER_THAN_ANY_BOUND,
    PATIENCE_SECONDS,
    SPAWN_BOUND_SECONDS,
    alive,
    spawned_child_pid,
    the_kill_landed_before_the_child_could_write,
    wait_until,
)

REPO_ROOT = Path(filed_query.__file__).resolve().parents[1]
TEMPLATES = REPO_ROOT / "templates"

#: The jobs of the tracker seam this module and the modules importing it drive,
#: named as the seam names them.
SYNC_JOB = tracker.SYNC
QUERY_JOB = tracker.QUERY
ITEM_JOB = tracker.ITEM

#: The GitHub adapter's declaration — every setting's name and its default —
#: read from the adapter rather than written here.
DECLARED_SETTINGS = github_tracker.ADAPTER.declared()
DEFAULTS = github_tracker.ADAPTER.defaults()


def setting(name: str) -> str:
    """One setting of the GitHub adapter this suite drives by name.

    Resolved against the adapter's declaration, so a setting renamed or
    dropped there fails while this module is collected, naming it, rather
    than becoming an override that quietly overrides nothing. This is the one
    place the suite names a setting; its default is never written beside it.
    """
    assert name in DECLARED_SETTINGS, (
        f"the GitHub adapter declares no {name!r}; it declares {DECLARED_SETTINGS}")
    return name


#: The settings that place a filing on the board and the columns its routing
#: chooses between.
PROJECT_SETTING = setting("project")
PROJECT_OWNER_SETTING = setting("project_owner")
STATUS_FIELD_SETTING = setting("status_field")
STATUS_OPTION_SETTING = setting("new_item_column")
REVIEW_COLUMN_SETTING = setting("review_column")
DEFERRED_COLUMN_SETTING = setting("deferred_column")
DEFERRING_CATEGORIES_SETTING = setting("deferring_categories")
OVERRIDING_PREFIXES_SETTING = setting("overriding_path_prefixes")

#: The columns the item job moves an item to, one for each status token.
IN_PROGRESS_OPTION_SETTING = setting("in_progress_column")
ITEM_BRANCH_OPTION_SETTINGS = (setting("planning_column"),
                               setting("planned_column"),
                               IN_PROGRESS_OPTION_SETTING,
                               setting("ready_to_merge_column"))

#: The settings bounding what is asked and how often, and the labels a filing
#: carries.
SEARCH_LIMIT_SETTING = setting("search_limit")
SEARCH_BATCH_SETTING = setting("search_batch")
READ_ATTEMPTS_SETTING = setting("read_attempts")
TRUSTED_ACCOUNTS_SETTING = setting("trusted_accounts")
LABEL_SETTING = setting("label")
CATEGORY_LABEL_PREFIX_SETTING = setting("category_label_prefix")

#: This repository's own tracker block, as its configuration holds it, and
#: the settings the adapter reads from it. Every board value this module and
#: the modules importing it use comes from this one reading of the file that
#: decides them.
THIS_REPOSITORYS_BLOCK = {
    name: value for name, value in
    harness_config.load_config(REPO_ROOT)[tracker.TRACKER_KEY].items()
    if name != adapters.ADAPTER_KEY}
THIS_REPOSITORYS_SETTINGS = conftest.tracker_settings(**THIS_REPOSITORYS_BLOCK)


def this_targets(name: str, settings: dict | None = None):
    """What this repository's tracker block sets for one of the adapter's settings.

    Read out of the configuration rather than written down, because a value
    written here is this suite's second copy of a configured value. A value
    must be non-empty, so a repository that has configured no board fails
    while this module is collected rather than passing every board assertion
    vacuously. `settings` is a reading other than this repository's, which is
    how the same derivation is applied to settings declaring invented values.
    """
    declared = (THIS_REPOSITORYS_SETTINGS if settings is None else settings)[name]
    assert declared, f"{name} declares no value, so no board is configured"
    return declared


#: The board this repository files against, and the column a newly filed
#: entry lands in, each read out of its tracker block.
THIS_TARGETS_PROJECT = this_targets(PROJECT_SETTING)
THIS_TARGETS_PROJECT_OWNER = this_targets(PROJECT_OWNER_SETTING)
THIS_TARGETS_STATUS_FIELD = this_targets(STATUS_FIELD_SETTING)
THIS_TARGETS_STATUS_OPTION = this_targets(STATUS_OPTION_SETTING)


def gh_column_key(field_name: str) -> str:
    """The key the fake gives a field's column on an item it holds.

    The field's name with its spaces removed and its case lowered. This is the
    one place the suite outside the fake spells that keying, so a read of a
    board column goes through here rather than typing the key; the fake's own
    `board_key` stays as the fake's statement of how it keys.
    """
    return field_name.replace(" ", "").lower()


#: A column nothing files into: what a human moved a landed item to, and what a
#: later sweep must leave it at.
A_COLUMN_A_HUMAN_MOVED_IT_TO = "In progress"

#: The rule that decides which column a filed brief lands in: the two columns
#: it chooses between, and the two lists it decides with, each read out of this
#: repository's tracker block — which categories defer, which paths override
#: and what the two columns are called are this repository's judgements about
#: its own backlog, and a copy of any of them here would be a second answer to
#: a question the configuration already answers.
THIS_TARGETS_REVIEW_COLUMN = this_targets(REVIEW_COLUMN_SETTING)
THIS_TARGETS_DEFERRED_COLUMN = this_targets(DEFERRED_COLUMN_SETTING)
THIS_TARGETS_DEFERRING_CATEGORIES = this_targets(DEFERRING_CATEGORIES_SETTING)
THIS_TARGETS_OVERRIDING_PREFIXES = this_targets(OVERRIDING_PREFIXES_SETTING)

#: Which of those settings name a column on the board, and which name a list
#: the rule decides with.
COLUMN_SETTINGS = (STATUS_OPTION_SETTING, REVIEW_COLUMN_SETTING,
                   DEFERRED_COLUMN_SETTING)
LIST_SETTINGS = (DEFERRING_CATEGORIES_SETTING, OVERRIDING_PREFIXES_SETTING)

#: The two lists as the adapter reads them.
DEFERRING_CATEGORIES = tuple(THIS_TARGETS_DEFERRING_CATEGORIES)
OVERRIDING_PREFIXES = tuple(THIS_TARGETS_OVERRIDING_PREFIXES)


class Axis(NamedTuple):
    """One part of a brief's classification, on its way to the board.

    `payload_field` is what the brief calls it, `setting` is the adapter's
    setting naming its board field, `field_name` is what this repository calls
    that field on its board, `values` is every value the field may be written
    with, as the board names the option it lands on, and `members` is each of
    those values as it is declared — what a brief carries in its payload, an
    integer for the severity — in the same order.
    """

    payload_field: str
    setting: str
    field_name: str
    values: tuple[str, ...]
    members: tuple


BRIEF_SHAPE = schema_validator.load_schema(brief_fetch.BRIEF_SCHEMA, REPO_ROOT)


def declared_enum(name: str) -> list:
    """Every value the brief schema allows for one of its classifying fields,
    as the loaded schema declares it — the category's filled in from the
    vocabulary it refers to, and the severity's still integers. The one place
    this suite's sample briefs take a kind or a scale value from, so none of
    them types a value out beside the declaration."""
    return BRIEF_SHAPE["properties"][name]["enum"]


def option_name(member) -> str:
    """The name of the board option a declared value lands on: the string the
    value is written as, which is what turns the integer severity into an
    option name."""
    return str(member)


def declared_values(name: str) -> tuple[str, ...]:
    """Every value the brief schema allows for one of its classifying fields.

    Resolved out of the shipped schema rather than listed here, because the
    acceptable values *are* the schema's enums: a category added there is a
    case in the sweep below without this module being edited, and a field that
    stopped declaring an enum is a resolution that raises rather than a sweep
    that quietly drives nothing. Rendered as the strings a board option is
    named with, through `option_name`.
    """
    return tuple(option_name(value) for value in declared_enum(name))


def axis(payload_field: str, name: str, members) -> Axis:
    """One axis, its board field name read out of this repository's tracker block.

    The values are not written here either: they are the schema's and the
    harness's, and restating them would be a second list beside them.
    `members` is that list as it is declared, so a brief can carry each one in
    the type the schema gives it, and each is rendered to the option it lands
    on beside it.

    Refused unless the values are at least two non-empty strings: the sweep
    over the classification drives each value, so an axis resolving to none
    drives nothing, and one resolving to a single value makes a filing that
    writes it no choice at all.
    """
    members = tuple(members)
    values = tuple(option_name(member) for member in members)
    assert len(values) >= 2 and all(values), (
        f"the {payload_field} axis resolves to {members!r}")
    return Axis(payload_field, setting(name), this_targets(name), values,
                members)


#: The fields a brief's classification is written into, under the names this
#: repository's tracker block declares for them.
CLASSIFICATION = (
    axis("category", "category_field", declared_enum("category")),
    axis("severity", "severity_field", declared_enum("severity")),
    axis("confidence", "confidence_field", declared_enum("confidence")),
    axis("effort", "effort_field", declared_enum("effort")),
    #: The workflow a brief is planned under is not an enum: the acceptable
    #: names are the definitions the harness holds, so they are read from the
    #: same listing the coordinator refuses an unknown name against.
    axis("workflow", "workflow_field", harness_config.workflow_names(REPO_ROOT)),
)

#: Every setting this repository's board values are read out of.
BOARD_SETTINGS = (PROJECT_SETTING, PROJECT_OWNER_SETTING,
                  STATUS_FIELD_SETTING) + COLUMN_SETTINGS + LIST_SETTINGS \
    + ITEM_BRANCH_OPTION_SETTINGS \
    + tuple(one.setting for one in CLASSIFICATION)

#: A category the routing defers and one it does not, chosen out of the two
#: lists this target declares and the categories the brief schema allows, so
#: neither is a name this module writes down. A category the schema allows and
#: no list names is what an unlisted category is, and the rule lands it in the
#: review column.
A_DEFERRED_CATEGORY = next(
    (one for one in declared_values("category") if one in DEFERRING_CATEGORIES),
    None)
A_REVIEWED_CATEGORY = next(
    (one for one in declared_values("category")
     if one not in DEFERRING_CATEGORIES), None)

#: A path the routing overrides on, a path that merely begins with the same
#: letters as one of the declared prefixes, and the paths every other filing in
#: this module carries — which the rule must not override on.
A_PATH_UNDER_AN_OVERRIDING_PREFIX = \
    f"{OVERRIDING_PREFIXES[0]}a-file-an-agent-reads.md" \
    if OVERRIDING_PREFIXES else ""
A_PATH_MERELY_BEGINNING_LIKE_ONE = \
    f"not-{A_PATH_UNDER_AN_OVERRIDING_PREFIX}"

#: What the module says about itself, read off it so this file names no key,
#: bound or schema of its own.
COMMAND_KEY = filed_query.COMMAND_KEY
TIMEOUT_KEY = filed_query.TIMEOUT_KEY
MAX_ITEMS_KEY = filed_query.MAX_ITEMS_KEY
ITEMS_SCHEMA = filed_query.ITEMS_SCHEMA
DEFAULT_TIMEOUT_SECONDS = filed_query.DEFAULT_TIMEOUT_SECONDS
DEFAULT_MAX_ITEMS = filed_query.DEFAULT_MAX_ITEMS
MAX_STDOUT_BYTES = filed_query.MAX_STDOUT_BYTES
MAX_TEXT_LENGTH = filed_query.MAX_TEXT_LENGTH

#: The paths a question asks about. Two of them, so an answer that reported
#: one path can be told from an answer that echoed the question.
ASKED = ("src/app.py", "src/parser.py")

#: One item as a tracker might report it, and the same item stripped to what
#: the shape requires. Both are what a *command* said; nothing here is a
#: field the harness would supply.
FULL_ITEM = {
    "key": "https://tracker.example/issues/17",
    "title": "the parser drops the last token",
    "summary": "reported twice already",
    "paths": ["src/parser.py"],
}
MINIMAL_ITEM = {"key": "PROJ-4219", "title": "an item with nothing else on it"}

#: The bounds every kill case shares — how long a command meant to be killed
#: is asked to run, the bound a killed command is given and the ceiling it
#: must come back inside, the larger bound a process-group kill case gives,
#: the child's sleep before it writes its marker, and the patience of a poll —
#: and the helpers each case decides by are imported above from their one home
#: in conftest. The timing cases keep the one-second bound: a kill they only
#: have to observe happening is made more certain by load, not less.


# --------------------------------------------------------------------------
# Every command this module drives as a query command is a file it wrote
# --------------------------------------------------------------------------


def fixture_command_problems(path: Path) -> list[str]:
    """What would stop `path` from being a command this module wrote itself.

    A predicate rather than a pair of inline assertions, so it can be *shown*
    reporting a violation rather than only observed to be silent. A path that
    already exists is one somebody else wrote, and a path inside this
    repository is a shipped artifact — driving either as a query command would
    make this module's behaviour depend on a program it does not control.
    """
    problems = []
    if path.exists():
        problems.append(f"{path} already exists, so this module did not write it")
    if REPO_ROOT in path.parents:
        problems.append(f"{path} is inside {REPO_ROOT}, so it is a shipped file "
                        f"rather than one this module wrote")
    return problems


def fixture_file(directory: Path, name: str, text: str, *,
                 executable: bool = True) -> Path:
    """One file this module writes for itself, and drives as a command."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    problems = fixture_command_problems(path)
    assert problems == [], problems
    path.write_text(text, encoding="utf-8")
    if executable:
        path.chmod(0o755)
    return path


def fixture_command(directory: Path, name: str, body: str) -> Path:
    """A shell script this module wrote, ready to be a `filed_query_command`."""
    return fixture_file(directory, name, "#!/bin/sh\n" + body)


# --------------------------------------------------------------------------
# The fixture commands, each a file this module writes
# --------------------------------------------------------------------------


def document(*items: dict) -> str:
    return json.dumps({"items": list(items)})


def answering(directory: Path, *items: dict, name: str = "answers.sh") -> Path:
    """A command that prints one JSON document and exits zero.

    The document is written to a file beside the script and printed with
    `cat`, so nothing about the answer depends on a shell's quoting.
    """
    body = fixture_file(directory, f"{name}.document", document(*items),
                        executable=False)
    return fixture_command(directory, name, f'cat "{launching.posix_path(body)}"\n')


def recording(directory: Path, transcript: Path) -> Path:
    """A command that writes what it read on stdin, then answers emptily."""
    return fixture_command(
        directory, "records-the-question.sh",
        f'cat > "{launching.posix_path(transcript)}"\n'
        f"printf '%s' '{document()}'\n")


def exits(directory: Path, code: int, message: str) -> Path:
    return fixture_command(directory, "exits-non-zero.sh",
                           f'echo "{message}" >&2\nexit {code}\n')


def prints_prose_beside_the_document(directory: Path) -> Path:
    """Answers correctly and says so on stdout, which is one thing too many."""
    return fixture_command(
        directory, "noisy.sh",
        "echo 'searching the tracker'\n"
        f"printf '%s' '{document(MINIMAL_ITEM)}'\n")


def prints_json_of_the_wrong_shape(directory: Path) -> Path:
    """Valid JSON, and not this shape: `items` is required and absent."""
    return fixture_command(
        directory, "wrong-shape.sh",
        "printf '%s' '" + json.dumps({"issues": [MINIMAL_ITEM]}) + "'\n")


def prints_more_than_the_bound(directory: Path) -> Path:
    """A document that would be valid if the harness read the whole of it."""
    oversized = document({**MINIMAL_ITEM,
                          "summary": "x" * (MAX_STDOUT_BYTES + 1)})
    assert len(oversized) > MAX_STDOUT_BYTES
    body = fixture_file(directory, "oversized.document", oversized,
                        executable=False)
    return fixture_command(directory, "oversized.sh", f'cat "{launching.posix_path(body)}"\n')


def sleeps_forever(directory: Path) -> Path:
    return fixture_command(directory, "sleeps.sh",
                           f"sleep {LONGER_THAN_ANY_BOUND}\n")


def spawns_a_child(directory: Path, marker: Path, *, name: str,
                   then: str, child_pid: Path) -> Path:
    """A command that backgrounds a child which would outlive it.

    The child's pid is recorded to `child_pid` so the test can ask the
    operating system whether it is still there, which is what the kill case
    decides by. The marker it writes after sleeping is what separates the two
    ways of leaving the process table: a child that survived its leader writes
    it, and a child killed with the group never does. `then` is what the
    leader does afterwards — sleeping past every bound, or answering and
    exiting — and it runs only once the pid is on disk.

    The pid goes on disk once the child is running its own commands, not
    merely once it has been forked. A forked child is still starting: on
    macOS `/bin/sh` is a launcher that starts the shell it selects, so the
    child is two programs starting one after the other, and on a loaded
    machine they can still be starting when the leader's bound expires. One clean-clone
    run saw a child whose pid had been recorded outlive the kill sent to its
    group and write its marker, and the likeliest reading of that record is a
    child caught partway through starting. Whatever the cause, a child that
    had not started had not reached the question this idiom asks. So the
    child's first act is to write its own pid beside `child_pid`, and the
    leader waits for that write before it records `$!`. A leader the kill
    reached writes nothing afterwards, so a pid on disk means the child was
    already running when the kill came, and no pid is the precondition
    `spawned_child_pid` reports. The wait polls every twentieth of a second;
    where a `sleep` refuses a fraction it exits at once and the loop still
    works, only without pausing.
    """
    running = child_pid.with_name(child_pid.name + ".running")
    return fixture_command(
        directory, name,
        f'sh -c \'echo $$ > "{launching.posix_path(running)}"; sleep {CHILD_SLEEP_SECONDS}; '
        f'echo survived > "{launching.posix_path(marker)}"\' &\n'
        f'until [ -s "{launching.posix_path(running)}" ]; do sleep 0.05; done\n'
        f'echo $! > "{launching.posix_path(child_pid)}"\n'
        + then)


def unlaunchable(directory: Path) -> str:
    """A path inside a directory this module owns, at which nothing exists."""
    return str(directory / "nothing-was-ever-written-here.sh")


# --------------------------------------------------------------------------
# Driving the query
# --------------------------------------------------------------------------


def asked(command, tmp_path: Path, *, paths=ASKED, **overrides) -> filed_query.Answer:
    """One question put to `command`, from a target root this test owns.

    A fixture script this module wrote is configured through
    `conftest.fake_command`, and a command written as text as it stands.
    """
    config = {COMMAND_KEY: conftest.fake_command(command), **overrides}
    return filed_query.query(paths, config, target_root=tmp_path)


def knows_nothing(answer: filed_query.Answer) -> bool:
    return answer.items == () and answer.answered is False and bool(answer.reason)


# --------------------------------------------------------------------------
# The question the command is asked
# --------------------------------------------------------------------------


def test_the_command_is_handed_one_json_document_carrying_the_asked_paths(
        tmp_path):
    """Observed at the command, not inferred from the call.

    The fake writes what it actually read, and the assertion is on that file:
    it parses whole as one JSON document — `raw_decode` must consume all of
    it, so a second document or a trailing line would be reported — and it
    carries exactly the paths the question was about.
    """
    transcript = tmp_path / "the-question"
    answer = asked(recording(tmp_path / "fake", transcript), tmp_path)
    assert answer.answered is True

    read = transcript.read_text(encoding="utf-8")
    question, consumed = json.JSONDecoder().raw_decode(read)
    assert read[consumed:].strip() == "", read
    assert question == {"paths": list(ASKED)}


# --------------------------------------------------------------------------
# The answer carries what the command reported and nothing else
# --------------------------------------------------------------------------


def test_the_items_carry_the_fields_the_command_reported(tmp_path):
    answer = asked(answering(tmp_path / "fake", FULL_ITEM), tmp_path)
    assert answer.answered is True
    assert answer.reason == ""
    assert answer.excluded == ()
    assert len(answer.items) == 1
    item = answer.items[0]
    assert item.key == FULL_ITEM["key"]
    assert item.title == FULL_ITEM["title"]
    assert item.summary == FULL_ITEM["summary"]
    assert item.paths == tuple(FULL_ITEM["paths"])


def test_an_item_reported_without_a_summary_or_paths_is_given_neither(tmp_path):
    """The harness invents nothing for a field the command did not report.

    The control is the assertion above: the same reader over an item that
    *does* carry both reads both back, so the emptiness here is a fact about
    what this command said rather than about a reader that finds nothing.
    """
    answer = asked(answering(tmp_path / "fake", MINIMAL_ITEM), tmp_path)
    item = answer.items[0]
    assert item.key == MINIMAL_ITEM["key"]
    assert item.title == MINIMAL_ITEM["title"]
    assert item.summary == ""
    assert item.paths == ()


def test_a_command_that_reported_no_items_has_none_synthesized(tmp_path):
    answer = asked(answering(tmp_path / "fake"), tmp_path)
    assert answer.items == ()
    assert answer.answered is True


def test_the_commands_own_order_is_the_order_the_items_come_back_in(tmp_path):
    ordered = [{"key": f"K-{n}", "title": f"the {n}th thing filed"}
               for n in range(4)]
    answer = asked(answering(tmp_path / "fake", *ordered), tmp_path)
    assert [item.key for item in answer.items] == [one["key"] for one in ordered]


# --------------------------------------------------------------------------
# Nothing known is not nothing filed
# --------------------------------------------------------------------------


def test_nothing_known_and_nothing_filed_agree_in_the_items_and_differ_in_the_flag(
        tmp_path):
    """The distinction the whole seam exists to preserve.

    A caller reading only the item list cannot tell these two apart — that is
    asserted here rather than argued — so the flag is what separates them, and
    a caller that cannot get one must say dedupe did not run.
    """
    nothing_filed = asked(answering(tmp_path / "empty"), tmp_path)
    nothing_known = asked(
        exits(tmp_path / "failing", 1, "the tracker refused the search"),
        tmp_path)

    assert nothing_filed.items == nothing_known.items == ()
    assert nothing_filed.answered is True
    assert nothing_known.answered is False
    assert nothing_filed.reason == ""
    assert nothing_known.reason


# --------------------------------------------------------------------------
# Every way of knowing nothing, each driven against a real fake
# --------------------------------------------------------------------------


def ways_of_knowing_nothing(tmp_path: Path) -> dict[str, filed_query.Answer]:
    """Every failure mode the story names, each put to the query for real.

    Built as a mapping rather than as a parametrization so the answers can
    also be compared with one another below: what separates these modes is
    the reason each gives, and a repair that collapsed two of them into one
    string would pass every assertion made about them individually.
    """
    return {
        "absent": filed_query.query(ASKED, {}, target_root=tmp_path),
        "unlaunchable": asked(unlaunchable(tmp_path), tmp_path),
        "empty argument list": asked("   ", tmp_path),
        "unsplittable": asked("'never-closed", tmp_path),
        "non-zero exit": asked(
            exits(tmp_path / "failing", 1, "the tracker refused the search"),
            tmp_path),
        "prose beside the document": asked(
            prints_prose_beside_the_document(tmp_path / "noisy"), tmp_path),
        "wrong shape": asked(
            prints_json_of_the_wrong_shape(tmp_path / "shape"), tmp_path),
        "more stdout than is read": asked(
            prints_more_than_the_bound(tmp_path / "oversized"), tmp_path),
        "a refused configuration": asked(
            answering(tmp_path / "fake"), tmp_path, **{MAX_ITEMS_KEY: "none"}),
    }


def test_every_way_of_knowing_nothing_returns_an_answer_and_raises_on_none(
        tmp_path):
    """Total: the query answers on every path.

    A failed query costs dedupe and costs nothing else, so each of these comes
    back as an answer carrying no items, `answered` false, and a reason —
    rather than as an exception a caller would have to defend against.
    """
    for way, answer in ways_of_knowing_nothing(tmp_path).items():
        assert isinstance(answer, filed_query.Answer), way
        assert knows_nothing(answer), (way, answer)


def test_each_way_of_knowing_nothing_says_which_way_it_was(tmp_path):
    """"Nothing known" is not the whole answer; which one it was is.

    The reasons are required to be distinct from one another, so a repair that
    funnelled two modes into one string is reported here even though every
    assertion about them individually would still hold.
    """
    answers = ways_of_knowing_nothing(tmp_path)
    reasons = [answer.reason for answer in answers.values()]
    assert len(set(reasons)) == len(reasons), reasons


#: What each way's reason must name, so that a caller reading it can tell
#: which way it was. One table over one set of answers rather than a
#: parametrization, because rebuilding every fake per case would spawn each
#: command nine times to assert nine strings.
NAMES_ITS_WAY = {
    "absent": COMMAND_KEY,
    "unlaunchable": "could not be launched",
    "empty argument list": "could not be launched",
    "unsplittable": "could not be launched",
    "non-zero exit": "exited 1",
    "prose beside the document": "not a single JSON document",
    "wrong shape": "schema",
    "more stdout than is read": str(MAX_STDOUT_BYTES),
    "a refused configuration": MAX_ITEMS_KEY,
}


def test_every_reason_names_the_way_it_was(tmp_path):
    answers = ways_of_knowing_nothing(tmp_path)
    assert set(answers) == set(NAMES_ITS_WAY)
    for way, expected in NAMES_ITS_WAY.items():
        assert expected in answers[way].reason, (way, answers[way].reason)


def test_a_command_that_failed_carries_its_own_words_back(tmp_path):
    """Its stderr is where it said why, so a tail of it is the reason's tail."""
    said = "the tracker refused the search"
    answer = asked(exits(tmp_path / "failing", 1, said), tmp_path)
    assert said in answer.reason


def test_a_command_printing_prose_beside_its_document_is_not_parsed_anyway(
        tmp_path):
    """Not best-effort parsed, so a target cannot half-work.

    The document this command prints is a valid one and carries an item; a
    query that dug it out of the surrounding line would report that item. That
    it reports none instead is what makes stdout-is-one-document a rule rather
    than a preference.
    """
    answer = asked(prints_prose_beside_the_document(tmp_path / "noisy"),
                   tmp_path)
    assert knows_nothing(answer)
    assert MINIMAL_ITEM["key"] not in answer.reason


# --------------------------------------------------------------------------
# No bound is silent
# --------------------------------------------------------------------------


def test_more_items_than_the_cap_about_one_path_names_the_path_and_what_was_not_read(
        tmp_path):
    """The cap keeps the command's own order, and what it left out is said.

    This command answers the same for any question, so asking about each path
    alone finds no fewer items: each path is named as not checked in full,
    with the cap and how many items were not read. What is asked again where
    fewer paths have fewer items is `tests/
    test_the_already_filed_check_covers_any_scope_and_backlog.py`'s subject.
    The control is the same answer under a cap it fits, which is whole.
    """
    cap = 2
    reported = [{"key": f"K-{n}", "title": f"the {n}th thing filed"}
                for n in range(cap + 3)]
    command = answering(tmp_path / "fake", *reported)
    answer = asked(command, tmp_path, **{MAX_ITEMS_KEY: str(cap)})

    assert answer.answered is True
    assert [item.key for item in answer.items] == \
        [one["key"] for one in reported[:cap]]
    assert [one.path for one in answer.unchecked] == list(ASKED)
    for one in answer.unchecked:
        assert MAX_ITEMS_KEY in one.reason, one
        assert str(cap) in one.reason, one
        assert str(len(reported) - cap) in one.reason, one

    whole = asked(command, tmp_path, **{MAX_ITEMS_KEY: str(len(reported))})
    assert [item.key for item in whole.items] == [one["key"] for one in reported]
    assert whole.unchecked == ()


def test_a_text_field_past_the_per_field_bound_is_shortened_and_says_so(
        tmp_path):
    long_title = "t" * (MAX_TEXT_LENGTH + 1)
    answer = asked(
        answering(tmp_path / "fake", {**MINIMAL_ITEM, "title": long_title}),
        tmp_path)

    assert answer.answered is True
    assert len(answer.items[0].title) == MAX_TEXT_LENGTH
    stated = " ".join(answer.excluded)
    assert str(MAX_TEXT_LENGTH) in stated, stated


def test_a_field_inside_the_per_field_bound_is_left_whole(tmp_path):
    """The control for the bound above: it shortens what exceeds it and
    nothing else, so an answer's `excluded` is empty when nothing was left
    out."""
    at_the_bound = "t" * MAX_TEXT_LENGTH
    answer = asked(
        answering(tmp_path / "fake", {**MINIMAL_ITEM, "title": at_the_bound}),
        tmp_path)
    assert answer.items[0].title == at_the_bound
    assert answer.excluded == ()


def test_a_document_past_the_stdout_bound_is_not_read_whole_or_parsed(tmp_path):
    """A document truncated mid-token is not a document.

    The fake's document is a *valid* one — the only thing wrong with it is its
    size — so an answer carrying its item would mean the bound had been
    applied after the read rather than before it.
    """
    answer = asked(prints_more_than_the_bound(tmp_path / "oversized"), tmp_path)
    assert knows_nothing(answer)
    assert str(MAX_STDOUT_BYTES) in answer.reason
    assert MINIMAL_ITEM["key"] not in answer.reason


# --------------------------------------------------------------------------
# The settings a query runs under
# --------------------------------------------------------------------------


def test_an_absent_command_is_not_a_problem():
    """A target that queries nothing is the ordinary case, not a misconfigured
    one: it gets no settings and no complaint."""
    settings, problem = filed_query.resolve_settings({})
    assert settings is None
    assert problem == ""


def test_the_two_bounded_keys_default_in_source(tmp_path):
    """A positive number and a positive integer, read off the module.

    Asserted at the resolution rather than at the constants alone, so what a
    query with neither key configured actually runs under is what is pinned.
    """
    assert isinstance(DEFAULT_TIMEOUT_SECONDS, (int, float))
    assert DEFAULT_TIMEOUT_SECONDS > 0
    assert isinstance(DEFAULT_MAX_ITEMS, int)
    assert DEFAULT_MAX_ITEMS > 0

    settings, problem = filed_query.resolve_settings(
        {COMMAND_KEY: "a-command-nothing-here-runs"})
    assert problem == ""
    assert settings.timeout == DEFAULT_TIMEOUT_SECONDS
    assert settings.max_items == DEFAULT_MAX_ITEMS


@pytest.mark.parametrize("key,value", [
    pytest.param(TIMEOUT_KEY, "0", id="timeout-zero"),
    pytest.param(TIMEOUT_KEY, "-1", id="timeout-negative"),
    pytest.param(TIMEOUT_KEY, "soon", id="timeout-not-a-number"),
    pytest.param(MAX_ITEMS_KEY, "0", id="items-zero"),
    pytest.param(MAX_ITEMS_KEY, "-2", id="items-negative"),
    pytest.param(MAX_ITEMS_KEY, "several", id="items-not-an-integer"),
])
def test_a_bound_that_is_not_one_is_a_problem_naming_the_key_and_the_value(
        key, value):
    settings, problem = filed_query.resolve_settings(
        {COMMAND_KEY: "a-command-nothing-here-runs", key: value})
    assert settings is None
    assert key in problem
    assert value in problem


def test_a_bound_that_cannot_be_read_is_reported_even_with_no_command():
    """Checked above the command, so a target that declares an unusable bound
    and no command is still told about the bound rather than told nothing."""
    settings, problem = filed_query.resolve_settings({TIMEOUT_KEY: "soon"})
    assert settings is None
    assert TIMEOUT_KEY in problem


def test_both_bounds_being_wrong_reports_both():
    _, problem = filed_query.resolve_settings(
        {TIMEOUT_KEY: "soon", MAX_ITEMS_KEY: "several"})
    assert TIMEOUT_KEY in problem
    assert MAX_ITEMS_KEY in problem


def test_the_query_consumes_a_refused_configuration_into_its_answer(tmp_path):
    """A misconfigured target loses dedupe and loses nothing else.

    The control is the same command under a configuration that resolves, which
    answers: so the silence here is the bound being refused rather than the
    command being unable to answer.
    """
    command = answering(tmp_path / "fake", MINIMAL_ITEM)
    refused = asked(command, tmp_path, **{TIMEOUT_KEY: "soon"})
    assert knows_nothing(refused)
    assert TIMEOUT_KEY in refused.reason

    resolved = asked(command, tmp_path)
    assert resolved.answered is True
    assert len(resolved.items) == 1


# --------------------------------------------------------------------------
# Every path through the query is bounded in time
# --------------------------------------------------------------------------


def test_a_command_that_never_exits_is_killed_at_the_configured_bound(tmp_path):
    """The kill is observed, rather than the argument being asserted.

    What is measured is how long the call took: the command was asked to sleep
    for far longer than the ceiling below, so a call that returned inside it
    can only have returned because the command was killed.
    """
    started = time.monotonic()
    answer = asked(sleeps_forever(tmp_path / "fake"), tmp_path,
                   **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)})
    elapsed = time.monotonic() - started

    assert knows_nothing(answer)
    assert str(KILL_BOUND_SECONDS) in answer.reason
    assert elapsed < KILL_CEILING_SECONDS, elapsed
    assert elapsed < LONGER_THAN_ANY_BOUND


def waited_for(marker: Path, seconds: float) -> bool:
    """`wait_until` for the one predicate the controls wait on: a presence."""
    return wait_until(marker.exists, seconds)


# Kept off Windows: what reaches the children is the process group the
# platform layer's process tree kills, which is its POSIX half. Its Windows
# half, a job object, has tests of its own in
# tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py, and
# a query killed at its bound is reported as unanswered on every system by
# test_a_command_that_never_exits_is_killed_at_the_configured_bound above.
@conftest.posix_only(
    "process_tree",
    "the query's command is killed as a process group, and its backgrounded "
    "child is asked after by its POSIX pid")
def test_the_kill_reaches_the_children_the_command_spawned(tmp_path):
    """The command is killed as a process group, so its children go with it.

    Decided by the process table rather than by waiting: the child's pid is
    polled out of it, so a kill that lands in a millisecond costs a
    millisecond, and a slower machine only makes the pid's absence more
    certain rather than less. The marker is read only where the query came
    back inside the child's sleep, so the kill provably landed before the
    child could write; a query the machine held past that sleep reports
    inconclusive through `the_kill_landed_before_the_child_could_write`.

    The absence is controlled below rather than beside itself: the same child,
    spawned by a command that is *not* killed, is seen still running once its
    leader has answered, and does write its marker — so a pid that is gone
    and a marker that never appears are facts about the kill rather than about
    a child that was never going to be there or to write.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    command = spawns_a_child(
        tmp_path / "killed", marker, name="killed-leader.sh",
        then=f"sleep {LONGER_THAN_ANY_BOUND}\n", child_pid=child_pid)

    started = time.monotonic()
    answer = asked(command, tmp_path, **{TIMEOUT_KEY: str(SPAWN_BOUND_SECONDS)})
    came_back_after = time.monotonic() - started
    assert knows_nothing(answer)

    pid = spawned_child_pid(child_pid)
    the_kill_landed_before_the_child_could_write(came_back_after)
    assert wait_until(lambda: not alive(pid)), (
        f"the child {pid} of the killed command was still running once the "
        f"query had come back")
    # The pid leaving the process table is what says the kill reached the
    # group rather than only the leader. On its own it does not say "killed":
    # a child that finished its sleep leaves the table too, and leaves the
    # marker behind on its way out. So the marker is checked once, now, with
    # nothing waited for -- the child whose pid is gone cannot write anything
    # later -- and the absence of both is what separates a child killed with
    # its group from one that finished on its own.
    assert not marker.exists(), "a child of the killed command outlived it"


# Kept off Windows exactly where the kill case it controls is: it drives the
# same backgrounded child, asked after by its POSIX pid.
@conftest.posix_test_machinery(
    "tests/test_filed_query.py::spawns_a_child",
    "a child a POSIX shell backgrounds, asked after by its pid with signal 0")
def test_the_same_child_writes_its_marker_when_its_leader_is_not_killed(
        tmp_path):
    """The control for the absences above.

    The leader answers and exits normally, and its child is then seen still in
    the process table: the predicate the kill case negates, shown holding for
    a group that was not killed. The kill case asserts the pid gone *and* the
    marker absent, so what is asserted here once the leader is gone is the
    exact negation — the child still there, or already finished with its
    marker left behind. The disjunction rather than `alive` alone because the
    child's sleep is a duration and not a hold: a machine slow enough that the
    sleep ran out between the leader's exit and this line has a child that
    finished, which is not a kill and not a fact about this control. What
    neither side admits is the one thing a kill leaves — a child gone with
    nothing written. The marker is then waited for as before, which is what
    a poll is for: a presence.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    document_path = fixture_file(tmp_path / "surviving", "answer.document",
                                 document(), executable=False)
    command = spawns_a_child(
        tmp_path / "surviving", marker, name="surviving-leader.sh",
        then=f'cat "{launching.posix_path(document_path)}"\n', child_pid=child_pid)

    answer = asked(command, tmp_path)
    assert answer.answered is True
    # Read rather than reported through `spawned_child_pid`: the leader ran to
    # its answer, so a pid it did not record is a failure and not a
    # precondition the machine withheld.
    pid = int(child_pid.read_text(encoding="utf-8").strip())
    assert alive(pid) or marker.exists(), (
        f"the child {pid} was gone with nothing written once its leader had "
        f"answered and exited, which is what a group kill leaves and what "
        f"this control exists to show a normal exit does not")
    assert waited_for(marker, PATIENCE_SECONDS), \
        "the child never writes its marker, so its absence above proves nothing"


# --------------------------------------------------------------------------
# The shape a command's stdout must satisfy
# --------------------------------------------------------------------------


def items_schema() -> dict:
    return schema_validator.load_schema(ITEMS_SCHEMA)


def test_a_conforming_document_is_accepted():
    assert schema_validator.validate(
        {"items": [FULL_ITEM, MINIMAL_ITEM]}, items_schema()) == []
    assert schema_validator.validate({"items": []}, items_schema()) == []


#: A value of each JSON type, for building a document the schema accepts out of
#: the types it declares. The types are the schema's; these are only something
#: of each type to put where it names one.
A_VALUE_OF_EACH_TYPE = {"string": "s", "integer": 7, "number": 7.5,
                        "boolean": True, "object": {}, "array": []}


def a_conforming(schema: dict):
    """The smallest instance `schema` accepts: every required property, built
    the same way, and one member in an array, so what sits below it has a place
    to be broken in."""
    declared = schema["type"]
    if declared == "object":
        return {name: a_conforming(schema["properties"][name])
                for name in schema.get("required", [])}
    if declared == "array":
        return [a_conforming(schema["items"])] if "items" in schema else []
    return A_VALUE_OF_EACH_TYPE[declared]


def of_another_type(declared: str):
    """A value no schema declaring `declared` accepts."""
    return 17 if declared == "string" else "a string"


def ways_of_malforming(schema: dict, path: str, place):
    """Every way of breaking a conforming document at or below one position,
    with the path the refusal must name.

    `place` puts a value at this position in an otherwise conforming document.
    A required property left out is refused at its own path, and a value of
    another type than a property or an array member declares is refused at
    that member's path.
    """
    here = a_conforming(schema)
    if schema["type"] == "object":
        for name in schema.get("required", []):
            yield (place({key: value for key, value in here.items()
                          if key != name}), f"{path}.{name}")
        for name, declared in schema.get("properties", {}).items():
            def at(value, name=name):
                return place({**here, name: value})
            yield at(of_another_type(declared["type"])), f"{path}.{name}"
            yield from ways_of_malforming(declared, f"{path}.{name}", at)
    elif schema["type"] == "array" and "items" in schema:
        member = schema["items"]
        yield place([of_another_type(member["type"])]), f"{path}[0]"
        yield from ways_of_malforming(member, f"{path}[0]",
                                      lambda value: place([value]))


#: The ways of malforming the document, built from the schema's own required
#: lists and property types rather than listed here, so a field the schema adds
#: or makes required is a case without this module being edited.
MALFORMED = list(ways_of_malforming(items_schema(), "$", lambda value: value))
# Refused when empty: the test below would otherwise sweep nothing.
assert MALFORMED, "the filed-items schema declares nothing to break"


@pytest.mark.parametrize("instance,path", [
    pytest.param(instance, path, id=f"{index}-{path}")
    for index, (instance, path) in enumerate(MALFORMED)])
def test_each_way_of_malforming_the_document_is_refused(instance, path):
    problems = schema_validator.validate(instance, items_schema())
    assert problems, instance
    assert any(path in problem for problem in problems), problems


def test_the_schema_states_that_the_harness_infers_no_policy():
    """Where a reader meets the rule the code deliberately does not encode.

    A live harness artifact, read as it ships: the recommendation about closed
    items lives in the reference script, and this file says the decision is the
    command's.
    """
    described = json.dumps(items_schema())
    assert "status" in described
    assert "closed" in described.lower()


# --------------------------------------------------------------------------
# The seam, and the callers it does not have
# --------------------------------------------------------------------------


def harness_sources(root: Path) -> list[Path]:
    """Every file a caller of this seam could live in: `orchestration/*.py`
    and all of `scripts/`, which carry no suffix and are parsed as Python."""
    sources = sorted((root / "orchestration").glob("*.py"))
    sources += sorted(path for path in (root / "scripts").iterdir()
                      if path.is_file())
    return sources


def _module_constants(tree: ast.Module) -> dict[str, str]:
    return {target.id: node.value.value
            for node in tree.body if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            for target in node.targets if isinstance(target, ast.Name)}


def sources_reading(key: str, root: Path) -> set[str]:
    """Which sources read `key` out of a `config` mapping, by path.

    Both forms the harness uses, with a key named through a module-level
    constant resolved — which is how this module's own reads are spelled, so a
    scan that did not resolve them would find nothing and say so cheerfully.
    A *mention* is not a read: a comment naming the key is not reported.
    """
    found = set()
    for path in harness_sources(root):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        constants = _module_constants(tree)

        def named(node) -> str | None:
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                return node.value
            if isinstance(node, ast.Name):
                return constants.get(node.id)
            return None

        for node in ast.walk(tree):
            read = None
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "config" and node.args):
                read = named(node.args[0])
            elif (isinstance(node, ast.Subscript)
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "config"):
                read = named(node.slice)
            if read == key:
                found.add(str(path.relative_to(root)))
    return found


def sources_importing(module: str, root: Path) -> set[str]:
    """Which sources import `module`, in either import form."""
    found = set()
    for path in harness_sources(root):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                if any(alias.name == module for alias in node.names):
                    found.add(str(path.relative_to(root)))
            elif isinstance(node, ast.ImportFrom) and node.module == module:
                found.add(str(path.relative_to(root)))
    return found


def planted_root(tmp_path: Path, name: str, source: str) -> Path:
    """A throwaway harness root holding one module and one script.

    Built rather than copied: what the scans below must report is a violation,
    and constructing the smallest tree that carries one keeps the control
    about the scan rather than about this repository.
    """
    root = tmp_path / "planted"
    (root / "orchestration").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    (root / "orchestration" / name).write_text(source, encoding="utf-8")
    (root / "scripts" / "l5-planted").write_text("pass\n", encoding="utf-8")
    return root


def test_the_query_module_is_the_only_source_that_reads_the_command_key():
    # story-290 moved the read into the tracker seam, the one place that says
    # whether the query is answered by an adapter, the command or nothing; it
    # is still exactly one source.
    assert sources_reading(COMMAND_KEY, REPO_ROOT) == \
        {str(Path("orchestration") / "tracker.py")}


def test_the_scan_reports_a_second_source_reading_the_command_key(tmp_path):
    """The control: a scan that reports one file is worth nothing until it has
    been shown to report two."""
    root = planted_root(
        tmp_path, "second_reader.py",
        f'def read(config):\n    return config.get("{COMMAND_KEY}")\n')
    assert sources_reading(COMMAND_KEY, root) == \
        {str(Path("orchestration") / "second_reader.py")}


def test_a_mention_of_the_key_is_not_read_as_a_read(tmp_path):
    """A comment may name the key without reading it, which is why the scan is
    an AST read rather than a substring search — and why this plants a comment
    and requires silence."""
    root = planted_root(tmp_path, "only_a_mention.py",
                        f"# a target opts in by naming {COMMAND_KEY}\n")
    assert sources_reading(COMMAND_KEY, root) == set()


def test_the_seams_callers_are_the_two_producers_and_the_brief_fetch():
    """The seam shipped with no caller, and these are the ones it has.

    Written as an emptiness assertion by the story that shipped the seam, so
    that a caller would be visible as an addition rather than as a line that
    was always there, and narrowed to name the Inspector when that one arrived.
    story-096 adds the second and last: `brief_fetch` asks the same command the
    other question, by key rather than by path, and resolves its settings
    through `resolve_settings` rather than reading the configuration key itself
    — which is why the scan above still reports exactly one source reading
    that key.

    The third and last is `brief_filing`, the second producer of briefs: it
    asks the same question the Inspector asks — what is already filed against
    these paths — about the one brief an assist session was asked to file, and
    resolves its settings the way the fetch does rather than reading the
    configuration key itself, which is why the scan above still reports exactly
    one source reading that key.

    Still an exact set equality in both directions, so a fourth caller fails
    here and a caller that stopped importing fails here too. What the equality
    holds is the property the emptiness was standing in for: the query is asked
    by the two producers of briefs and by the fetch a developer drives from a
    terminal, and by nothing a run, a resume or a sweep reaches. The control
    below is unchanged and is what stops this passing on a scan that has
    stopped reporting.
    """
    assert sources_importing("filed_query", REPO_ROOT) == {
        str(Path("orchestration") / "brief_fetch.py"),
        str(Path("orchestration") / "brief_filing.py"),
        str(Path("orchestration") / "inspection.py"),
    }


def test_the_import_scan_reports_a_caller_when_there_is_one(tmp_path):
    """The control for the absence above, in both import forms."""
    root = planted_root(tmp_path, "a_caller.py",
                        "import filed_query\n\n\ndef ask(paths, config):\n"
                        "    return filed_query.query(paths, config)\n")
    assert sources_importing("filed_query", root) == \
        {str(Path("orchestration") / "a_caller.py")}

    other = planted_root(tmp_path / "from-form", "another_caller.py",
                         "from filed_query import query\n")
    assert sources_importing("filed_query", other) == \
        {str(Path("orchestration") / "another_caller.py")}


# --------------------------------------------------------------------------
# The markers every filed item carries
# --------------------------------------------------------------------------

#: The strings an item's key, paths and payload have been recorded under since
#: they were first filed — by the script this harness used to install and by
#: the GitHub adapter alike. Written here rather than read out of the subject,
#: as a digest every key already filed was built with is: the claim is that
#: the adapter writes and reads what is already on the tracker, so items filed
#: before it stay findable and fetchable, and a test that read the value out
#: of its own subject would pass whatever it had been changed to. The payload
#: is no longer written; an issue filed before carries it, and a fetch reads
#: it for a part such an issue holds nowhere else.
PATH_MARKER = "l5-path: "
KEY_MARKER = "l5-sync-key: "
PAYLOAD_MARKER = "l5-payload: "


def test_the_adapter_writes_the_markers_every_filed_item_already_carries():
    """Declared once in the adapter, and the strings already on the tracker.

    The sync job writes the key and path markers and the query job searches
    the path marker by the same declaration, which the drives below establish
    end to end: a brief filed by the sync job is found by the query job and
    fetched back whole. The payload marker is the one an issue filed before
    each part of a brief was held once carries, and a fetch decodes it by the
    same declaration.
    """
    assert github_tracker.PATH_MARKER_PREFIX == PATH_MARKER
    assert github_tracker.KEY_MARKER_PREFIX == KEY_MARKER
    assert github_tracker.PAYLOAD_MARKER_PREFIX == PAYLOAD_MARKER


# --------------------------------------------------------------------------
# scripts/l5-init installs no script and writes a commented tracker block
# --------------------------------------------------------------------------


@pytest.fixture
def initialized(tmp_path: Path) -> Path:
    """A target built by running the real l5-init, as a target's own would be."""
    root = tmp_path / "fresh"
    result = conftest.initialise(root, "--test-command", "echo tests-ok")
    assert result.returncode == 0, result.stderr
    return root


#: Where l5-init used to install the tracker script, relative to `.harness/`.
#: Named rather than derived: what is asserted is that nothing is made there.
RETIRED_SCRIPTS_DIR = "scripts"


def test_a_freshly_initialized_target_installs_no_tracker_script(initialized):
    """No script is installed and no directory made for one: every job of the
    tracker is the adapter's, run inside the harness.

    The control is beside the absence: the same target does hold its
    `.harness/` and its configuration, so the absence is of the scripts
    directory rather than of everything l5-init writes.
    """
    harness = initialized / ".harness"
    assert (harness / "config.yaml").is_file()
    assert not (harness / RETIRED_SCRIPTS_DIR).exists()


def initialized_choosing(tmp_path: Path, name: str) -> Path:
    """A target built by the real l5-init told to use the adapter `name`, with
    the suite's fake `gh` and fake `glab` in its environment so nothing it
    does can reach a real tracker."""
    environment, _ = conftest.fake_tracker(tmp_path / "fakes")
    environment, _ = conftest.fake_glab(tmp_path / "fakes", environ=environment)
    root = tmp_path / f"chose-{name}"
    result = conftest.initialise(root, "--test-command", "echo tests-ok",
                                 "--tracker", name, env=environment)
    assert result.returncode == 0, result.stderr
    return root


def test_a_freshly_initialized_target_reaches_no_tracker_until_one_is_chosen_and_then_reaches_github_through_the_adapter(
        initialized, tmp_path):
    """Initialized with no tracker chosen, the configuration names none, and
    no job of the tracker seam is carried out. Told to use GitHub, the
    configuration names the GitHub adapter, carries every job of the seam
    through it, and reads exactly as "adapter: github" alone reads — so the
    block l5-init writes and the adapter's own defaults agree. The second is
    the control for the first's absence."""
    config = harness_config.load_config(initialized)
    assert tracker.TRACKER_KEY not in config
    assert tracker.problems(config) == []
    assert not any(tracker.configured(config, job) for job in tracker.JOBS)

    chosen = harness_config.load_config(initialized_choosing(tmp_path, github_tracker.NAME))
    assert tracker.problems(chosen) == []
    assert tracker.adapter_named(chosen) == github_tracker.NAME
    for job in tracker.JOBS:
        assert tracker.configured(chosen, job), job
    alone = {tracker.TRACKER_KEY: {adapters.ADAPTER_KEY: github_tracker.NAME}}
    assert tracker.choose(chosen).chosen.settings == tracker.choose(alone).chosen.settings
    assert tracker.choose(chosen).chosen.settings == DEFAULTS


@pytest.mark.parametrize("name", sorted(tracker.shipped()))
def test_the_block_l5_init_writes_for_each_adapter_shipped_names_it_and_every_setting_it_declares(
        name, tmp_path):
    """For each adapter the tracker seam ships, the block l5-init writes when
    told to use it names that adapter and writes out every setting it
    declares — none left to its default by being left out — each read back
    as its declared default."""
    adapter = tracker.shipped()[name]()
    config = harness_config.load_config(initialized_choosing(tmp_path, name))
    block = config[tracker.TRACKER_KEY]
    choice = tracker.choose({tracker.TRACKER_KEY: block})
    assert choice.problems == (), choice.problems
    assert choice.chosen.adapter.name == name
    assert set(block) - {adapters.ADAPTER_KEY} == set(adapter.declared())
    assert choice.chosen.settings == adapter.defaults()


def test_a_freshly_initialized_target_gets_none_of_the_three_old_directories(
        initialized):
    """The three directories an earlier layout used are not created.

    A target that got them would carry empty directories nothing installs into
    and nothing reads, and a reader of a fresh target would have two places to
    look for one command.
    """
    assert (initialized / ".harness").is_dir()
    for gone in ("sync", "query", "item"):
        assert not (initialized / ".harness" / gone).exists(), gone


def test_a_freshly_initialized_target_sets_none_of_the_three_new_keys(
        initialized):
    """It opts in to asking rather than discovering that it asks.

    The keys are in the file, commented out with their explanation, which is
    what makes opting in an uncomment rather than a search of the schema.
    """
    config = harness_config.load_config(initialized)
    written = (initialized / ".harness" / "config.yaml").read_text(
        encoding="utf-8")
    for key in (COMMAND_KEY, TIMEOUT_KEY, MAX_ITEMS_KEY):
        assert key not in config, key
        assert f"# {key}:" in written, key


def test_this_repository_reaches_its_tracker_through_the_adapter_alone():
    """This repository's configuration names the GitHub adapter, carries none
    of the four command keys, and is one the tracker seam reads with no
    problem — so every one of its jobs is the adapter's.

    The control: the same configuration with one command key added beside the
    block is refused, naming the key, so the empty list of problems is a
    configuration that was read rather than one the seam could not see.
    """
    config = harness_config.load_config(REPO_ROOT)
    assert tracker.problems(config) == []
    assert tracker.adapter_named(config) == github_tracker.NAME
    for key in tracker.COMMAND_KEYS.values():
        assert key not in config, key
    for job in tracker.JOBS:
        assert tracker.configured(config, job), job

    a_key = next(iter(tracker.COMMAND_KEYS.values()))
    mixed = tracker.problems({**config, a_key: "./another-way-in"})
    assert mixed and a_key in mixed[0]


# --------------------------------------------------------------------------
# The GitHub adapter, run against the fake tracker
#
# The adapter is run in this process — its job's own function, or the harness
# reaching it through the tracker seam — against the fake `gh` written by
# `conftest.fake_tracker`, its one home, and named through
# `launching.GH_COMMAND_VARIABLE`. Nothing reaches a network, nothing needs
# bash or jq, and every drive runs on every system.
# --------------------------------------------------------------------------

from conftest import (  # noqa: E402 - the fake tracker's names, from their one home
    BATCHED_SEARCH_CALL,
    BOARD_FIELDS_CALL,
    DEPENDENCY_ADD_CALL,
    DEPENDENCY_READ_CALL,
    GRAPHQL_CALL,
    ISSUE_CREATE_CALL,
    ISSUE_LIST_CALL,
    ISSUE_VIEW_CALL,
    LABEL_ADD_CALL,
    LABEL_CREATE_CALL,
    LABEL_LIST_CALL,
    STATUS_CREATE_CALL,
    STATUS_READ_CALL,
    TRACKER_EMPTY_VARIABLE as EMPTY_VARIABLE,
    TRACKER_FAIL_VARIABLE as FAIL_VARIABLE,
    TRACKER_LEDGER_VARIABLE as LEDGER_VARIABLE,
    TRACKER_OMIT_VARIABLE as OMIT_VARIABLE,
    TRACKER_PAGE_SIZE_VARIABLE as PAGE_SIZE_VARIABLE,
    TRACKER_POSTS_AS_VARIABLE as POSTS_AS_VARIABLE,
    TRACKER_REFUSAL_SEPARATOR as REFUSAL_SEPARATOR,
    TRACKER_STUB_ACCOUNT as STUB_ACCOUNT,
)

#: What a process driving the fake needs in its environment.
STUB_ENVIRONMENT = conftest.FAKE_TRACKER_ENVIRONMENT

#: How many attempts a read is given before a job gives up, read out of the
#: adapter's declaration.
READ_ATTEMPTS = DEFAULTS[READ_ATTEMPTS_SETTING]


def classification_fields() -> list[dict]:
    """The five fields a brief's classification is written into, as the board
    holds them: each single-select, each offering every value the schema or the
    harness allows."""
    return [
        {
            "id": f"PVTSSF_{one.payload_field}",
            "name": one.field_name,
            "type": "SINGLE_SELECT",
            "options": [{"id": f"opt-{one.payload_field}-{value}", "name": value}
                        for value in one.values],
        }
        for one in CLASSIFICATION
    ]


def status_options() -> list[dict]:
    """The columns the fake's Status field offers.

    Every column this repository's tracker block names — the one a filing
    routed nowhere lands in, the two the rule chooses between, and the ones
    the item job moves an item to — then the item job's columns at their
    declared defaults, and two columns nothing files into beside them, so
    resolving an option by name is a resolution rather than the only option
    there was. De-duplicated by name, because a board cannot offer one option
    twice; a column declared empty names no option and is left out.
    """
    names = [THIS_REPOSITORYS_SETTINGS[name]
             for name in COLUMN_SETTINGS + ITEM_BRANCH_OPTION_SETTINGS]
    names += [DEFAULTS[name] for name in ITEM_BRANCH_OPTION_SETTINGS]
    names += [A_COLUMN_A_HUMAN_MOVED_IT_TO, "Done"]
    options: list[dict] = []
    for name in names:
        if name and name not in [one["name"] for one in options]:
            options.append({"id": f"opt-{len(options)}", "name": name})
    return options


def seeded_board() -> dict:
    """The board the fake starts with: this repository's project, a Status
    field offering the columns above, and the five classification fields.

    A Title field sits beside the Status field so that resolving the Status
    field's id by name is a resolution rather than a choice of the only field
    there is.
    """
    return {
        f"{THIS_TARGETS_PROJECT_OWNER}/{THIS_TARGETS_PROJECT}": {
            "id": "PVT_the-stubs-project",
            "title": "the board this module wrote",
            "fields": [
                {"id": "PVTF_title", "name": "Title", "type": "TITLE"},
                {
                    "id": "PVTSSF_status",
                    "name": THIS_TARGETS_STATUS_FIELD,
                    "type": "SINGLE_SELECT",
                    "options": status_options(),
                },
            ] + classification_fields(),
            "items": [],
        }
    }


def stub_tracker(tmp_path: Path) -> tuple[dict, Path]:
    """The fake `gh` holding the seeded board, the environment naming it, and its ledger."""
    return conftest.fake_tracker(tmp_path, projects=seeded_board())


#: The two settings the adapter is driven on against the fake's board: this
#: repository's own tracker block, and the adapter's declared defaults — which
#: name no board — handed the board values this repository's block sets where
#: a drive reaches the board.
THIS_REPOSITORY = "this-repository"
AT_ITS_DEFAULTS = "defaults"
BOTH_SYNC_COPIES = [
    pytest.param(THIS_REPOSITORY, id=THIS_REPOSITORY),
    pytest.param(AT_ITS_DEFAULTS, id=AT_ITS_DEFAULTS),
]


def settings_of(copy: str, **overrides) -> dict:
    """The adapter's settings for one of the two, with `overrides` set beside them."""
    block = dict(THIS_REPOSITORYS_BLOCK) if copy == THIS_REPOSITORY else {}
    return conftest.tracker_settings(**{**block, **overrides})


def board_settings_for(copy: str) -> dict:
    """What one of the two needs set to file against the fake's board.

    This repository's block needs nothing, which is the point of it. The
    defaults name no project, no column and no field by design, so they are
    handed exactly the values this repository's block sets for those.
    """
    if copy == THIS_REPOSITORY:
        return {}
    return {
        PROJECT_SETTING: THIS_TARGETS_PROJECT,
        STATUS_OPTION_SETTING: THIS_TARGETS_STATUS_OPTION,
        **{one.setting: one.field_name for one in CLASSIFICATION},
    }


def the_column_a_filing_lands_in(copy: str) -> str:
    """Where a brief no list names and no path overrides lands, for one of the two.

    Settings declaring no deferred column route nothing and file at the
    column a new item lands in, which is the defaults, driven at the value
    `board_settings_for` hands them.
    """
    routing = settings_of(copy)[DEFERRED_COLUMN_SETTING]
    return THIS_TARGETS_REVIEW_COLUMN if routing else THIS_TARGETS_STATUS_OPTION


def run_the_sync(copy: str, tmp_path: Path, environment: dict, *,
                 key: str, payload: dict,
                 extra: dict | None = None,
                 fields: dict | None = None,
                 overrides: dict | None = None,
                 settings: dict | None = None) -> conftest.TrackerRun:
    """One run of the adapter's sync job on one entry, whatever it answers.

    `extra` is what the run's environment carries beside the fake's — most
    often what the fake is to be broken with; `overrides` is settings set
    beside `copy`'s; `fields` is what the entry carries beside its key,
    identity, state and payload; `settings` replaces `copy`'s whole.
    """
    entry = {"key": key, "identity": {"kind": "finding"}, "state": "pending",
             "payload": payload, **(fields or {})}
    return conftest.run_tracker_job(
        SYNC_JOB, entry,
        settings if settings is not None else settings_of(copy, **(overrides or {})),
        {**environment, **(extra or {}),
         command_transport.KEY_ENVIRONMENT_VARIABLE: key},
        cwd=tmp_path)


def file_through_the_adapter(tmp_path: Path, environment: dict, *,
                             key: str, payload: dict,
                             copy: str = AT_ITS_DEFAULTS,
                             extra: dict | None = None,
                             fields: dict | None = None,
                             overrides: dict | None = None) -> str:
    """One entry filed by the sync job, and the reference it named."""
    result = run_the_sync(copy, tmp_path, environment, key=key, payload=payload,
                          extra=extra, fields=fields, overrides=overrides)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()[-1]


def sync_to_the_board(copy: str, tmp_path: Path, environment: dict, *,
                      key: str, payload: dict | None = None,
                      breaking: dict | None = None,
                      overrides: dict | None = None) -> conftest.TrackerRun:
    """One run of the sync job against the fake's board.

    `breaking` is what this run alone carries in its environment — most often
    what the fake is to be broken with, so a test can drive the same key twice
    with the board failing the first time and answering the second; and
    `overrides` a setting changed for this run alone.
    """
    return run_the_sync(
        copy, tmp_path, environment, key=key, payload=payload or AN_ENTRY,
        extra=breaking,
        overrides={**board_settings_for(copy), **(overrides or {})})


def asked_the_adapter(tmp_path: Path, environment: dict, *, paths=ASKED,
                      **block) -> filed_query.Answer:
    """One dedupe question put through the harness's own query to a
    configuration naming the adapter with `block` beside it, the fake in this
    process's environment."""
    with conftest.tracker_environment(environment):
        return filed_query.query(paths, conftest.tracker_block(**block),
                                 target_root=tmp_path)


#: The ledger's readers.
ledger_state = conftest.tracker_ledger
attempts = conftest.tracker_attempts


def bodies(ledger: Path) -> list[str]:
    return [issue["body"] for issue in ledger_state(ledger)["issues"]]


def board_items(ledger: Path) -> list[dict]:
    """The items on this repository's project, as the fake holds them."""
    projects = ledger_state(ledger)["projects"]
    return projects[
        f"{THIS_TARGETS_PROJECT_OWNER}/{THIS_TARGETS_PROJECT}"]["items"]


def project_calls(ledger: Path, command: str | None = None) -> list[dict]:
    """Every board call the fake was made, optionally by name: the project
    subcommands under their own names, the read of one item's field values
    under `GRAPHQL_CALL`, and each read of the board's fields or items under
    the name the fake gives it."""
    return [call for call in ledger_state(ledger)["calls"]
            if command is None or call["command"] == command]


def issue_calls(ledger: Path, command: str | None = None) -> list[dict]:
    """Every call made against the issue itself, optionally by name."""
    return [call for call in ledger_state(ledger)["issue_calls"]
            if command is None or call["command"] == command]


def issue_labels(ledger: Path, index: int = 0) -> list[str]:
    """The labels one filed issue carries."""
    return ledger_state(ledger)["issues"][index]["labels"]


def repository_labels(ledger: Path) -> list[str]:
    """The labels the fake's repository holds, whoever made them."""
    return ledger_state(ledger)["labels"]


def label_calls(ledger: Path) -> list[tuple[str, str]]:
    """Every label create and label add, in order, with the label it named.

    Since story-290 a filing creates the filing label before it creates the
    issue, as well as a brief's kind label after it where no board field
    holds the kind, so which label a call named is what tells the two creates
    apart.
    """
    named = []
    for call in issue_calls(ledger):
        argv = call["argv"]
        if call["command"] == LABEL_CREATE_CALL:
            named.append((LABEL_CREATE_CALL, argv[2]))
        elif "--add-label" in argv:
            named.append((LABEL_ADD_CALL, argv[argv.index("--add-label") + 1]))
    return named


def test_the_sync_job_writes_one_marker_per_path_the_payload_carries(
        tmp_path):
    environment, ledger = stub_tracker(tmp_path)
    file_through_the_adapter(
        tmp_path, environment, key="k-with-paths",
        payload={"title": "something to file", "body": "what it says",
                 "paths": list(ASKED)})

    body = bodies(ledger)[0]
    marker = github_tracker.PATH_MARKER_PREFIX
    for path in ASKED:
        assert f"{marker}{path}" in body, path


def test_a_payload_carrying_no_paths_files_exactly_as_it_did_before(tmp_path):
    """The addition is additive.

    The control is the filing above: the same adapter, the same fake, a
    payload differing only in that it carries paths, whose body *does* carry
    the marker — so the absence here is the guard rather than a marker that
    is never written.
    """
    environment, ledger = stub_tracker(tmp_path)
    reference = file_through_the_adapter(
        tmp_path, environment, key="k-without-paths",
        payload={"title": "something to file", "body": "what it says"})
    assert reference.startswith("https://tracker.invalid/")

    marker = github_tracker.PATH_MARKER_PREFIX
    without = bodies(ledger)[0]
    assert marker not in without
    assert "what it says" in without
    assert "k-without-paths" in without

    file_through_the_adapter(
        tmp_path, environment, key="k-with-paths",
        payload={"title": "something else", "body": "what it says",
                 "paths": [ASKED[0]]})
    assert marker in bodies(ledger)[1]


def test_the_query_job_finds_what_the_sync_job_filed(tmp_path):
    """The pair, driven end to end through the harness's own query.

    The query is put to a configuration naming the adapter, so what is
    asserted is an `Answer` the module built out of the query job's answer —
    which is the whole path a target gets when it names the adapter.
    """
    environment, _ = stub_tracker(tmp_path)
    url = file_through_the_adapter(
        tmp_path, environment, key="k-1",
        payload={"title": "the parser drops the last token",
                 "body": "what it says", "paths": list(ASKED)})

    answer = asked_the_adapter(tmp_path, environment)
    unrelated = asked_the_adapter(
        tmp_path, environment, paths=("src/nothing-is-filed-against-this.py",))

    assert answer.answered is True, answer.reason
    assert [item.key for item in answer.items] == [url]
    assert answer.items[0].title == "the parser drops the last token"
    assert set(answer.items[0].paths) == set(ASKED)

    # Nothing is filed against a path the sync job never wrote a marker for,
    # and the query says so as an answer rather than as a silence.
    assert unrelated.answered is True, unrelated.reason
    assert unrelated.items == ()


def test_the_query_job_answers_nothing_known_when_its_search_fails(tmp_path):
    """A search refused before the job had answered for any path leaves it
    nothing to answer, so the query job fails and the harness reads that as
    nothing known.

    The fake cannot answer at all — its ledger variable names a directory, so
    every `gh issue list` it is asked fails before it reads anything — and
    the job's own failure path runs once every attempt has been refused.
    """
    environment, _ = stub_tracker(tmp_path)
    broken = {**environment, LEDGER_VARIABLE: str(tmp_path)}

    answer = asked_the_adapter(tmp_path, broken)

    assert knows_nothing(answer)


# --------------------------------------------------------------------------
# The board, driven on both readings of the adapter's settings
#
# The mechanics are the adapter's and the values are a target's, so the same
# assertions are made of both: this repository's tracker block with nothing
# beside it, and the adapter's declared defaults handed the board values that
# block sets. A mechanic that works on one and not the other is a failing test
# here rather than an unnoticed divergence.
# --------------------------------------------------------------------------

#: Every project subcommand the adapter invokes, read out of its source rather
#: than listed here: the claim below is about *every* call made after the
#: issue exists, and a call added to the adapter without being added to this
#: list would be a claim quietly narrowed.
PROJECT_SUBCOMMANDS = sorted(set(re.findall(
    r'\["project", "([a-z-]+)"', inspect.getsource(github_tracker))))
# Refused when empty: the sweep over every call made after the issue exists
# would then hold only the paged reads and claim every call quietly.
assert PROJECT_SUBCOMMANDS, "the GitHub adapter invokes no project subcommand"

#: Every board call a filing makes, under the names the ledger records them
#: by. The project subcommands answer to their own names; the read of the
#: fields the board holds and the read of one item's own field values, neither
#: of which is a project subcommand, answer to the fake's.
BOARD_CALLS = tuple(PROJECT_SUBCOMMANDS) + (BOARD_FIELDS_CALL, GRAPHQL_CALL)


def project_subcommand(name: str) -> str:
    """One of the project subcommands a test names on its own, refused unless
    the adapter makes it, so a subcommand the adapter stopped making fails
    while this module is collected rather than becoming a call that is never
    asserted on."""
    assert name in PROJECT_SUBCOMMANDS, (
        f"the GitHub adapter makes no project {name}; it makes {PROJECT_SUBCOMMANDS}")
    return name


#: The project subcommands tests here name one at a time: the read of the
#: project, the add of an item and the write of one field's value.
PROJECT_VIEW_CALL = project_subcommand("view")
ITEM_ADD_CALL = project_subcommand("item-add")
ITEM_EDIT_CALL = project_subcommand("item-edit")

#: What the transport reads as "the entry stays pending and a later sweep
#: retries it", bound to the code the transport itself reads, so every
#: transient assertion holds the adapter to what the transport does with it.
TRANSIENT_EXIT = command_transport.TRANSIENT_EXIT_CODE


def calls_below_the_issue(source: str) -> list[str]:
    """Every call the sync job makes against an issue or a label once the
    issue exists, under the name the fake records it by (`<noun>-<verb>`):
    each `issue` or `label` invocation below the job's issue create, comments
    left out."""
    creation = '["issue", "create"'
    below = source[source.index(creation) + len(creation):]
    return sorted({
        f"{noun}-{verb}" for line in below.splitlines()
        if not line.lstrip().startswith("#")
        for noun, verb in re.findall(r'\["(issue|label)", "([a-z-]+)"', line)})


#: Those calls in the adapter's sync job, read out of it rather than listed
#: here, for the reason the project subcommands are: the claim is about
#: *every* call made after the issue exists, and one added to the job is then
#: a case without this module being edited.
CALLS_BELOW_THE_ISSUE = calls_below_the_issue(
    inspect.getsource(github_tracker._sync))
# Refused when empty: the sweep over the label calls would then hold nothing.
assert CALLS_BELOW_THE_ISSUE, \
    "the GitHub adapter's sync job makes no issue or label call below the " \
    "issue's creation"

#: The payload the board tests file. Nothing about the board depends on its
#: shape, so it is the smallest thing the sync job can file.
AN_ENTRY = {"title": "the parser drops the last token",
            "body": "what it says", "paths": list(ASKED)}


def a_filed_brief() -> dict:
    """A payload that is a brief, for the fetch that reads one back whole.

    The workflow is derived from the definitions the harness holds rather than
    named here, because what this asserts is that the pair carries a payload
    back unchanged — a name written here would make it assert which workflows
    this repository ships instead. The kind and the scale values are taken
    from where they are declared for the same reason: the kind is one the
    routing does not defer, which is what lands every filing here in the
    column `the_column_a_filing_lands_in` names, and the rest are declared
    values whichever they are.
    """
    return {
        **AN_ENTRY,
        "slug": "the-parser-drops-the-last-token",
        "category": A_REVIEWED_CATEGORY,
        "severity": declared_enum("severity")[-1],
        "confidence": declared_enum("confidence")[-1],
        "effort": declared_enum("effort")[0],
        "workflow": harness_config.workflow_names(REPO_ROOT)[0],
    }


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_an_entry_filed_with_a_project_configured_lands_on_the_board(
        copy, tmp_path):
    """The item exists and its Status is the configured option."""
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(copy, tmp_path, environment, key="k-board")

    assert result.returncode == 0, result.stderr
    url = result.stdout.strip().splitlines()[-1]
    assert url.startswith("https://tracker.invalid/")

    items = board_items(ledger)
    assert len(items) == 1, items
    assert items[0]["url"] == url
    assert items[0][gh_column_key(THIS_TARGETS_STATUS_FIELD)] == \
        the_column_a_filing_lands_in(copy)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
@pytest.mark.parametrize("subcommand", BOARD_CALLS)
def test_every_failure_after_the_issue_exists_is_transient(
        subcommand, copy, tmp_path):
    """The issue is the record and the board is a view of it.

    Each board call the sync job makes is failed in turn — the project
    subcommands, the read of the board's fields and the read of the item's own
    field values alike — and each
    must answer with the transport's transient code rather than 0 or 1: a zero
    would report an entry as landed with the board call lost, and any other
    non-zero would fail the entry terminally and lose it. The issue is filed either way, which is what
    makes the retry the next sweep performs find it rather than create a second
    one.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(copy, tmp_path, environment, key="k-fails",
                               breaking={FAIL_VARIABLE: subcommand})

    assert result.returncode == TRANSIENT_EXIT, (result.returncode, result.stderr)
    assert len(ledger_state(ledger)["issues"]) == 1
    assert project_calls(ledger, subcommand), \
        f"the adapter never made the {subcommand} call"


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_board_failure_leaves_the_entry_pending_with_no_item(
        copy, tmp_path):
    """The first half of the retry, stated on its own.

    The control is the test above it: the same settings, the same fake and the
    same entry with nothing broken files an item — so "no item" here is the
    board call having failed rather than a board nothing ever reaches.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(copy, tmp_path, environment, key="k-retry",
                               breaking={FAIL_VARIABLE: ITEM_ADD_CALL})

    assert result.returncode == TRANSIENT_EXIT, result.stderr
    assert len(ledger_state(ledger)["issues"]) == 1
    assert board_items(ledger) == []


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_the_next_sweep_reaches_the_board_for_an_issue_already_created(
        copy, tmp_path):
    """The repair, driven rather than read.

    One key, two runs, the board failing on the first and answering on the
    second. The second run's search finds the issue the first one created,
    and the whole claim is that it goes on to do the board work anyway: a job
    whose found-existing path answers and returns leaves the board empty here
    forever.

    The absence — no second issue — is controlled beside itself: a third run
    under a *different* key does create one, so the count staying at one is
    idempotency rather than a fake that stopped filing.
    """
    environment, ledger = stub_tracker(tmp_path)

    failed = sync_to_the_board(copy, tmp_path, environment, key="k-twice",
                               breaking={FAIL_VARIABLE: ITEM_ADD_CALL})
    assert failed.returncode == TRANSIENT_EXIT, failed.stderr
    assert board_items(ledger) == []
    created = ledger_state(ledger)["issues"][0]["url"]

    retried = sync_to_the_board(copy, tmp_path, environment, key="k-twice")
    assert retried.returncode == 0, retried.stderr
    assert retried.stdout.strip().splitlines()[-1] == created

    assert len(ledger_state(ledger)["issues"]) == 1, "a second issue was created"
    items = board_items(ledger)
    assert len(items) == 1, items
    assert items[0]["url"] == created
    assert items[0][gh_column_key(THIS_TARGETS_STATUS_FIELD)] == \
        the_column_a_filing_lands_in(copy)

    other = sync_to_the_board(copy, tmp_path, environment, key="k-a-different-one")
    assert other.returncode == 0, other.stderr
    assert len(ledger_state(ledger)["issues"]) == 2
    assert len(board_items(ledger)) == 2


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_an_item_whose_status_the_board_reports_is_left_where_it_is(
        copy, tmp_path):
    """Nothing moves an item out of the column a human put it in.

    The write and its absence are driven in one test so each controls the
    other: the first filing finds an empty Status and writes, which is
    observed both in the item and in the `item-edit` the fake recorded; a human
    then moves the item; and the second filing over the same entry makes no
    `item-edit` at all and leaves the value alone.
    """
    environment, ledger = stub_tracker(tmp_path)
    first = sync_to_the_board(copy, tmp_path, environment, key="k-settled")
    assert first.returncode == 0, first.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1

    state = ledger_state(ledger)
    project = state["projects"][
        f"{THIS_TARGETS_PROJECT_OWNER}/{THIS_TARGETS_PROJECT}"]
    project["items"][0][gh_column_key(THIS_TARGETS_STATUS_FIELD)] = \
        A_COLUMN_A_HUMAN_MOVED_IT_TO
    state["calls"] = []
    ledger.write_text(json.dumps(state), encoding="utf-8")

    again = sync_to_the_board(copy, tmp_path, environment, key="k-settled")
    assert again.returncode == 0, again.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        A_COLUMN_A_HUMAN_MOVED_IT_TO
    assert project_calls(ledger, ITEM_EDIT_CALL) == []


#: The two ways the item's own field values can fail to be obtained, as the
#: fake is told to produce them: a read that answers with no such node while
#: the item is in fact there, and a read that fails outright. Both are a
#: failure to know rather than a set of empty fields, and the sync job must
#: answer both the same way.
WAYS_OF_NOT_KNOWING = [
    pytest.param({OMIT_VARIABLE: "1"}, id="no-such-node"),
    pytest.param({FAIL_VARIABLE: GRAPHQL_CALL}, id="read-failed"),
]


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
@pytest.mark.parametrize("breaking", WAYS_OF_NOT_KNOWING)
def test_an_item_whose_field_values_were_not_obtained_is_a_failure_to_know(
        breaking, copy, tmp_path):
    """A read that did not describe the item is not an empty Status.

    The item is on the board and the read either fails or answers with no such
    node — which is what a tracker whose read has not caught up with the add
    looks like. Read as an empty Status the item would be written into; read as
    a failure to know it is answered transiently and left exactly as it was.

    The control is the same drive with the read answering, below the
    assertions: there the `item-edit` is made and the Status is written, so the
    absence here is the guard and not a write that never happens.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()
    blind = sync_to_the_board(copy, tmp_path, environment, key="k-unread",
                              payload=brief, breaking=breaking)

    assert blind.returncode == TRANSIENT_EXIT, (blind.returncode, blind.stderr)
    items = board_items(ledger)
    assert len(items) == 1, items
    assert gh_column_key(THIS_TARGETS_STATUS_FIELD) not in items[0], items[0]
    for axis in CLASSIFICATION:
        assert board_field_value(ledger, axis.field_name) == "", axis.field_name
    assert project_calls(ledger, ITEM_EDIT_CALL) == []

    seeing = sync_to_the_board(copy, tmp_path, environment, key="k-unread",
                               payload=brief)
    assert seeing.returncode == 0, seeing.stderr
    assert gh_column_key(THIS_TARGETS_STATUS_FIELD) in board_items(ledger)[0]
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)
    for axis in CLASSIFICATION:
        assert board_field_value(ledger, axis.field_name) == \
            str(brief[axis.payload_field]), axis.field_name
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1 + len(CLASSIFICATION)


def digits_beside(message: str, *names: str) -> str:
    """Every digit in `message` that is not part of one of `names`.

    The transient message is required to name the item and the project, both of
    which are spelled with digits on this board, so "and no count of items" is
    asserted of what is left once those two are taken out.
    """
    for name in sorted(names, key=len, reverse=True):
        message = message.replace(name, " ")
    return "".join(character for character in message if character.isdigit())


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
@pytest.mark.parametrize("breaking", WAYS_OF_NOT_KNOWING)
def test_the_transient_answer_names_the_item_and_the_project_and_no_count(
        breaking, copy, tmp_path):
    """A developer reading that line is not told about a bound.

    The message the script used to give named the size of a listing, which was
    the wrong cause on every board smaller than it — so what is asserted is
    that the item and the project are named and that no other number is.

    The absence of a number is controlled beside itself: the same reduction
    over the message this one replaced, constructed here rather than read out
    of the tree, does report a number.
    """
    environment, ledger = stub_tracker(tmp_path)
    blind = sync_to_the_board(copy, tmp_path, environment, key="k-unread",
                              breaking=breaking)
    assert blind.returncode == TRANSIENT_EXIT, blind.stderr

    item_id = board_items(ledger)[0]["id"]
    said = blind.stderr.strip()
    assert item_id in said, said
    assert THIS_TARGETS_PROJECT in said, said
    assert digits_beside(said, item_id, THIS_TARGETS_PROJECT) == "", said

    superseded = (f"item {item_id} was not in the first 5000 items of project "
                  f"{THIS_TARGETS_PROJECT}, so its fields are unknown")
    assert digits_beside(superseded, item_id, THIS_TARGETS_PROJECT) != "", \
        "the reduction reports no number in a message that names a bound"


def test_this_repositorys_block_files_to_its_own_board_with_nothing_beside_it(
        tmp_path):
    """This deployment's own wiring, rather than anything the drive supplies.

    The settings the sync job is handed are this repository's tracker block as
    the adapter reads it, with nothing overridden — asserted rather than
    assumed — so the project and the column the item lands in can only have
    come out of `.harness/config.yaml` itself. The one setting every drive
    against the fake sets, how long a refused read waits before it is asked
    again, cannot decide which board is reached or which column an item lands
    in.
    """
    environment, ledger = stub_tracker(tmp_path)
    handed = settings_of(THIS_REPOSITORY)
    assert handed == THIS_REPOSITORYS_SETTINGS

    result = run_the_sync(THIS_REPOSITORY, tmp_path, environment,
                          key="k-this-target", payload=AN_ENTRY)
    assert result.returncode == 0, result.stderr

    projects = ledger_state(ledger)["projects"]
    landed = projects[
        f"{THIS_TARGETS_PROJECT_OWNER}/{THIS_TARGETS_PROJECT}"]["items"]
    assert len(landed) == 1, landed
    assert landed[0][gh_column_key(THIS_TARGETS_STATUS_FIELD)] == \
        THIS_TARGETS_REVIEW_COLUMN


def test_the_defaults_with_no_project_configured_file_exactly_as_before(
        tmp_path):
    """A target that configures no project must file as it always has.

    The adapter is run at its declared defaults, which is what every target
    naming only the adapter gets: the issue is filed, the reference is named,
    and the board is not touched at all. The control is the same defaults
    handed the board values this repository sets, which does add an item.

    Between the two, the defaults are given a project and a new-item column
    declared empty, which is the column they ship with: the item is added,
    and nothing writes its Status. That absence is controlled by the
    configured drive after it, whose item does carry a Status, written by an
    `item-edit`.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = run_the_sync(AT_ITS_DEFAULTS, tmp_path, environment,
                          key="k-no-project", payload=AN_ENTRY)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1].startswith(
        "https://tracker.invalid/")
    assert len(ledger_state(ledger)["issues"]) == 1
    assert project_calls(ledger) == []
    assert board_items(ledger) == []

    status_column = gh_column_key(THIS_TARGETS_STATUS_FIELD)
    no_column = run_the_sync(
        AT_ITS_DEFAULTS, tmp_path, environment, key="k-no-column",
        payload=AN_ENTRY,
        overrides={PROJECT_SETTING: THIS_TARGETS_PROJECT,
                   STATUS_OPTION_SETTING: ""})
    assert no_column.returncode == 0, no_column.stderr
    added = board_items(ledger)
    assert len(added) == 1, added
    assert status_column not in added[0], added[0]
    assert project_calls(ledger, ITEM_EDIT_CALL) == []

    configured = sync_to_the_board(AT_ITS_DEFAULTS, tmp_path, environment,
                                   key="k-with-a-project")
    assert configured.returncode == 0, configured.stderr
    assert len(board_items(ledger)) == 2
    landed = [one for one in board_items(ledger)
              if one["url"] == configured.stdout.strip().splitlines()[-1]]
    assert len(landed) == 1, board_items(ledger)
    assert status_column in landed[0], landed[0]
    assert project_calls(ledger, ITEM_EDIT_CALL) != []


# --------------------------------------------------------------------------
# The classification a filed brief carries: its kind, shown in its board field
# or, where no board field is named for it, in its label, and its other parts
#
# The same two readings of the settings are driven, for the same reason. What
# is written is the payload's own classification, and the values driven are
# resolved from the brief schema and from the harness's workflow listing
# rather than written here, so a category added to the schema is a case in
# the sweep below without this module being edited.
# --------------------------------------------------------------------------


def a_brief_carrying(**overrides) -> dict:
    """The brief above with one part of its classification replaced."""
    return {**a_filed_brief(), **overrides}


#: The setting naming the board field a brief's kind is held in, read out of
#: the classification table rather than written here.
CATEGORY_FIELD_SETTING = next(one.setting for one in CLASSIFICATION
                              if one.payload_field == "category")

#: What a run sets beside either reading so that no board field holds a
#: brief's kind: the kind's label is then its one visible place, and the
#: filing makes the label work the tests below are about.
HELD_BY_ITS_LABEL = {CATEGORY_FIELD_SETTING: ""}


def labels_of(copy: str) -> tuple[str, str]:
    """The label every entry gets and the prefix a brief's kind label carries.

    Read out of whichever settings are being driven rather than written here,
    so this repository's block is held to its own values and the defaults to
    the adapter's declared ones.
    """
    settings = settings_of(copy)
    return settings[LABEL_SETTING], settings[CATEGORY_LABEL_PREFIX_SETTING]


def stub_project(state: dict) -> dict:
    return state["projects"][
        f"{THIS_TARGETS_PROJECT_OWNER}/{THIS_TARGETS_PROJECT}"]


def board_field_value(ledger: Path, field_name: str) -> str:
    """What the board holds for one field of the item it carries.

    Keyed the way the fake keys an item's columns, through `gh_column_key`,
    which is the same derivation the fake makes and reports values back under.
    """
    item = board_items(ledger)[0]
    return item.get(gh_column_key(field_name), "")


def rewrite_the_board(ledger: Path, change) -> None:
    """Edit the fake's project in place, as a board somebody else changed."""
    conftest.rewrite_tracker_ledger(ledger, lambda state: change(stub_project(state)))


def board_without_the_field(ledger: Path, field_name: str) -> None:
    """A board that never had one of the fields this target names."""
    def drop(project):
        project["fields"] = [field for field in project["fields"]
                             if field["name"] != field_name]
    rewrite_the_board(ledger, drop)


def board_without_the_option(ledger: Path, field_name: str,
                             option_name: str) -> None:
    """A board whose field does not offer the value the payload carries."""
    def drop(project):
        for field in project["fields"]:
            if field["name"] == field_name:
                field["options"] = [option for option in field["options"]
                                    if option["name"] != option_name]
    rewrite_the_board(ledger, drop)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_filed_briefs_kind_is_its_label_only_where_no_board_field_holds_it(
        copy, tmp_path):
    """A brief's kind is shown in one place a person reads and corrects it.

    Where a board field holds the kind, the field is that place: the kind is
    written there, and the issue carries the label every entry carries and
    no kind label beside it, so the two can never disagree. Where no board
    field holds it, the kind's label — the configured prefix and the
    payload's own kind, neither written here — is that place, beside the
    label every entry carries. Each side is the other's control: the same
    settings and the same brief, differing only in the category field, apply
    the label on one side and not on the other.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()
    every_entry, prefix = labels_of(copy)
    kind_label = f"{prefix}{brief['category']}"

    in_a_field = sync_to_the_board(copy, tmp_path, environment, key="k-in-a-field",
                                   payload=brief)
    assert in_a_field.returncode == 0, in_a_field.stderr
    assert board_field_value(ledger, CATEGORY_AXIS.field_name) == brief["category"]
    assert issue_labels(ledger, 0) == [every_entry]
    assert (LABEL_CREATE_CALL, kind_label) not in label_calls(ledger)
    assert kind_label not in repository_labels(ledger)

    by_its_label = sync_to_the_board(copy, tmp_path, environment, key="k-by-its-label",
                                     payload=brief, overrides=HELD_BY_ITS_LABEL)
    assert by_its_label.returncode == 0, by_its_label.stderr
    assert issue_labels(ledger, 1) == [every_entry, kind_label]
    assert gh_column_key(CATEGORY_AXIS.field_name) not in board_items(ledger)[1]


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_category_whose_label_the_repository_lacks_is_created_then_applied(
        copy, tmp_path):
    """The label is made by the sync job rather than by hand.

    The fake's repository starts with no labels at all and refuses to add one
    it does not hold, exactly as gh refuses it — so a filing that lands with
    the label on the issue can only have created it first. The order is read
    off the calls as well, so "created then applied" is a sequence rather than
    an inference from the outcome.

    The control is below, in `test_the_same_filing_fails_when_the_create
    _makes_nothing`: the same filing against a fake whose create makes no
    label is refused the add, so the create here is what the filing rests on.

    Since story-290 the filing label is created too, once, before the issue
    is; the kind's label is still created and then applied after it. Driven
    where no board field holds the kind, the one case a kind label is
    applied in.
    """
    environment, ledger = stub_tracker(tmp_path)
    assert repository_labels(ledger) == []
    brief = a_filed_brief()
    every_entry, prefix = labels_of(copy)
    expected = f"{prefix}{brief['category']}"

    result = sync_to_the_board(copy, tmp_path, environment, key="k-new-label",
                               payload=brief, overrides=HELD_BY_ITS_LABEL)
    assert result.returncode == 0, result.stderr
    assert repository_labels(ledger) == [every_entry, expected]
    assert expected in issue_labels(ledger)
    assert label_calls(ledger) == [(LABEL_CREATE_CALL, every_entry),
                                   (LABEL_CREATE_CALL, expected),
                                   (LABEL_ADD_CALL, expected)]


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_the_same_filing_fails_when_the_create_makes_nothing(copy, tmp_path):
    """The control for the create above, on the fake rather than the adapter.

    The fake is told to answer the label create with nothing — reached, a zero
    exit, and no label made — so the add that follows applies a label nothing
    made, and the fake refuses it as gh does. That is what makes the create
    the thing that carries the filing rather than a call that happens to be
    there: the filing is answered transiently with the issue filed, and the
    repository holds no label but the one it started with.

    Both calls are asserted to have been asked, so the refusal is the add
    being refused rather than a filing that never reached its label work.

    The repository starts holding the filing label: the fake refuses an issue
    create naming a label the repository lacks, as gh does, and every label
    create here makes nothing, so without it the filing would stop at the
    issue's creation rather than reach the kind's label, which is this
    control's subject. Driven where no board field holds the kind, as the
    filing it controls is.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)
    conftest.rewrite_tracker_ledger(
        ledger, lambda state: state["labels"].append(every_entry))
    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-no-create", payload=a_filed_brief(),
                               breaking={EMPTY_VARIABLE: LABEL_CREATE_CALL},
                               overrides=HELD_BY_ITS_LABEL)

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert attempts(ledger, LABEL_CREATE_CALL), "the create was never asked"
    assert attempts(ledger, LABEL_ADD_CALL), "the add was never asked"
    assert repository_labels(ledger) == [every_entry]
    assert len(ledger_state(ledger)["issues"]) == 1


def filing_label_creates(ledger: Path, label: str) -> list[list[str]]:
    """Every label create the fake was made that named `label`, letter case
    ignored, as GitHub ignores it in a label's name."""
    return [argv for argv in conftest.tracker_invocations(ledger, LABEL_CREATE_CALL)
            if argv[2:3] and argv[2].casefold() == label.casefold()]


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_filing_into_a_repository_holding_no_labels_lands_carrying_the_filing_label(
        copy, tmp_path):
    """story-290: the filing label is created before the issue that carries it.

    gh refuses to create an issue naming a label the repository lacks, and the
    fake refuses it as gh does. So a first filing into a repository holding no
    labels that lands with its issue carrying the filing label created the
    label first: once, before the issue, a write the ledger counts as one
    attempt. The entry carries no category, so the filing label is the only
    label in play.

    The control is the test below: the same filing against a fake whose label
    create makes nothing is refused at the issue's creation.
    """
    environment, ledger = stub_tracker(tmp_path)
    assert repository_labels(ledger) == []
    every_entry, _ = labels_of(copy)
    assert every_entry, "the settings driven name no filing label"

    result = sync_to_the_board(copy, tmp_path, environment, key="k-first-filing")

    assert result.returncode == 0, result.stderr
    assert issue_labels(ledger) == [every_entry]
    assert repository_labels(ledger) == [every_entry]
    assert len(filing_label_creates(ledger, every_entry)) == 1
    called = attempts(ledger)
    assert called.index(LABEL_CREATE_CALL) < called.index(ISSUE_CREATE_CALL), called


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_the_same_filing_is_refused_when_the_filing_label_is_never_created(
        copy, tmp_path):
    """The control for the filing above, on the fake: told to answer the label
    create with nothing, so no label is made, the fake refuses the issue create
    as gh does.

    The issue create is asserted to have been asked, so the refusal is the
    fake refusing an issue naming a label the repository lacks rather than a
    filing that never reached its issue. The entry is left pending with no
    issue filed, and what the fake said reaches the failure.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)

    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-no-filing-label",
                               breaking={EMPTY_VARIABLE: LABEL_CREATE_CALL})

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert attempts(ledger, ISSUE_CREATE_CALL) == [ISSUE_CREATE_CALL]
    assert ledger_state(ledger)["issues"] == []
    assert repository_labels(ledger) == []
    assert every_entry in result.stderr and "not found" in result.stderr, \
        result.stderr


#: How the repository already holding the filing label spells it: exactly as
#: the settings name it, or in the other letter case, which GitHub holds as
#: the same label.
AS_THE_SETTINGS_SPELL_IT = "as-configured"
IN_ANOTHER_CASE = "in-another-case"

#: A colour and description the repository gave its own label, the test's own.
A_COLOUR_OF_THE_REPOSITORYS_OWN = "0e8a16"
A_DESCRIPTION_OF_THE_REPOSITORYS_OWN = "the label this repository made for itself"


@pytest.mark.parametrize("spelled", [AS_THE_SETTINGS_SPELL_IT, IN_ANOTHER_CASE])
@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_filing_into_a_repository_already_holding_the_filing_label_leaves_it_as_it_was(
        copy, spelled, tmp_path):
    """story-290: a filing label the repository already holds is not written to.

    The repository starts holding the filing label, read from the settings
    driven, with a colour and description of the test's own, spelled as the
    settings spell it or in the other letter case, which GitHub holds as the
    same label. A new entry is filed, so an issue is created. The entry lands
    with its issue carrying the label as the repository holds it, the label
    keeps the colour and description the repository gave it, and no label
    create named it. The entry carries no category, so no other label is in
    play.

    The control for that last absence is the test above,
    `test_a_filing_into_a_repository_holding_no_labels_lands_carrying_the_filing_label`:
    the same filing into a repository holding no label makes the filing
    label's create once, before the issue, so the ledger sees such a create
    where one is made. The control for the colour and
    description is at the end of this test: a forced create over the same
    label, made through the adapter's own way of starting gh, changes what
    the same comparison reads, so it can fail.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)
    assert every_entry, "the settings driven name no filing label"
    seeded = every_entry if spelled == AS_THE_SETTINGS_SPELL_IT else every_entry.swapcase()
    if spelled == IN_ANOTHER_CASE:
        assert seeded != every_entry, f"{every_entry!r} has no letter case to change"
    assert A_COLOUR_OF_THE_REPOSITORYS_OWN != github_tracker.CATEGORY_LABEL_COLOR
    conftest.seed_label(ledger, seeded, color=A_COLOUR_OF_THE_REPOSITORYS_OWN,
                        description=A_DESCRIPTION_OF_THE_REPOSITORYS_OWN)
    as_seeded = conftest.tracker_label(ledger, seeded)

    result = sync_to_the_board(copy, tmp_path, environment, key="k-label-held")

    assert result.returncode == 0, result.stderr
    assert len(ledger_state(ledger)["issues"]) == 1
    assert issue_labels(ledger) == [seeded]
    assert repository_labels(ledger) == [seeded]
    assert conftest.tracker_label(ledger, every_entry) == as_seeded
    assert filing_label_creates(ledger, every_entry) == []

    # The control: what a forced create over the label does, which is what a
    # filing that wrote to it would do, is seen by the same comparison.
    github_tracker.run_gh(
        ["label", "create", every_entry,
         "--color", github_tracker.CATEGORY_LABEL_COLOR,
         "--description", "a description the repository never gave it", "--force"],
        timeout=60, env=environment)
    assert filing_label_creates(ledger, every_entry), \
        "the ledger does not record a label create that was in fact made"
    assert conftest.tracker_label(ledger, every_entry) != as_seeded


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_refused_read_of_the_repositorys_labels_is_asked_again(copy, tmp_path):
    """story-290: the filing's read of the repository's labels is a read, and
    a refused read is asked again.

    The fake refuses the read once and answers it afterwards. The filing asks
    it a second time, finds the repository holding no filing label, creates
    the label once and lands with its issue carrying it. The attempt count is
    read from the settings driven, so the test first holds that there is a
    second attempt to show.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)
    assert every_entry, "the settings driven name no filing label"
    assert settings_of(copy)[READ_ATTEMPTS_SETTING] > 1, \
        "the settings driven give a refused read no second attempt"

    result = sync_to_the_board(
        copy, tmp_path, environment, key="k-label-read-refused-once",
        breaking={FAIL_VARIABLE: f"{LABEL_LIST_CALL}{REFUSAL_SEPARATOR}1"})

    assert result.returncode == 0, result.stderr
    assert issue_labels(ledger) == [every_entry]
    assert len(attempts(ledger, LABEL_LIST_CALL)) == 2
    assert len(filing_label_creates(ledger, every_entry)) == 1


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_read_of_the_repositorys_labels_refused_every_time_leaves_the_entry_pending(
        copy, tmp_path):
    """story-290: a filing that cannot learn whether the repository holds its
    label creates nothing.

    The fake refuses every read of the repository's labels. The filing asks
    as many times as the settings driven allow, then leaves the entry pending
    with neither the label nor the issue created, carrying what the fake said.

    The control for the two empty attempt lists is the test above,
    `test_a_refused_read_of_the_repositorys_labels_is_asked_again`: there the
    same refusal is answered on a later attempt, the filing reaches the label's
    create and the issue's, and the ledger records both.

    The words the fake refused with are not written here: the adapter's own
    read, as the ledger recorded it, is put to the same fake once more after
    every ledger assertion, and what the fake says to that is what the filing
    must carry.
    """
    environment, ledger = stub_tracker(tmp_path)
    allowed = settings_of(copy)[READ_ATTEMPTS_SETTING]
    refusing = {FAIL_VARIABLE: LABEL_LIST_CALL}

    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-label-read-refused", breaking=refusing)

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert len(attempts(ledger, LABEL_LIST_CALL)) == allowed
    assert attempts(ledger, LABEL_CREATE_CALL) == []
    assert attempts(ledger, ISSUE_CREATE_CALL) == []
    assert ledger_state(ledger)["issues"] == []

    asked = conftest.tracker_invocations(ledger, LABEL_LIST_CALL)[0]
    refused = github_tracker.run_gh(asked, timeout=60,
                                    env={**environment, **refusing})
    said = refused.stderr.strip()
    assert refused.returncode not in (0, None) and said, refused
    assert said in result.stderr, result.stderr


#: What the repository called each of the labels it made for itself, the
#: test's own; a label's number follows it.
A_LABEL_THE_REPOSITORY_MADE = "a-label-the-repository-made"


def seed_a_full_page_of_labels(ledger: Path, filing_label: str, *,
                               filing_label_first: bool) -> None:
    """Give the fake's repository as many labels of its own as the adapter's
    read asks for, none of them the filing label in any letter case, with the
    filing label made before them where `filing_label_first`.

    The fake answers the read in the order the labels were made, cut at the
    read's limit, so the filing label made first is on the page and the
    filing label not made at all is not.
    """
    own = [f"{A_LABEL_THE_REPOSITORY_MADE}-{n}"
           for n in range(github_tracker.LABEL_READ_LIMIT)]
    assert all(name.casefold() != filing_label.casefold() for name in own), own
    held = [filing_label] + own if filing_label_first else own
    conftest.rewrite_tracker_ledger(ledger, lambda state: state["labels"].extend(held))


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_full_page_of_labels_without_the_filing_label_is_a_failure_to_know(
        copy, tmp_path):
    """story-290: a page of labels the read's limit filled may have been cut
    short, so a filing label missing from it is not known to be missing.

    The fake's repository holds as many labels as the read asks for, none of
    them the filing label. The filing leaves the entry pending, naming the
    limit, with neither the label nor the issue created.

    The control for the absent label create is
    `test_a_filing_into_a_repository_holding_no_labels_lands_carrying_the_filing_label`,
    which shows the ledger records that create where one is made. The
    control for the absent issue is the test below: the same full page with
    the filing label on it files the issue.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)
    assert every_entry, "the settings driven name no filing label"
    seed_a_full_page_of_labels(ledger, every_entry, filing_label_first=False)

    result = sync_to_the_board(copy, tmp_path, environment, key="k-labels-full")

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert attempts(ledger, LABEL_LIST_CALL), "the labels were never read"
    assert filing_label_creates(ledger, every_entry) == []
    assert attempts(ledger, ISSUE_CREATE_CALL) == []
    assert ledger_state(ledger)["issues"] == []
    assert str(github_tracker.LABEL_READ_LIMIT) in result.stderr, result.stderr


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_full_page_of_labels_holding_the_filing_label_files_the_issue(
        copy, tmp_path):
    """The control for the test above: the same full page, with the filing
    label made before the rest so the page holds it, is an answer that the
    repository holds the label. The filing lands with its issue carrying it
    and creates no filing label.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)
    assert every_entry, "the settings driven name no filing label"
    seed_a_full_page_of_labels(ledger, every_entry, filing_label_first=True)

    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-labels-full-holding-it")

    assert result.returncode == 0, result.stderr
    assert issue_labels(ledger) == [every_entry]
    assert filing_label_creates(ledger, every_entry) == []


def test_an_empty_filing_label_creates_none_and_files_an_issue_carrying_none(
        tmp_path):
    """Where the label setting is empty there is no filing label: the filing
    makes no label call, and its issue lands carrying no label.

    The control is the filing above at the declared default, which creates the
    filing label and lands carrying it, so the silence here is the empty
    setting rather than label work that never happens.
    """
    environment, ledger = stub_tracker(tmp_path)

    result = sync_to_the_board(AT_ITS_DEFAULTS, tmp_path, environment,
                               key="k-unlabelled", overrides={LABEL_SETTING: ""})

    assert result.returncode == 0, result.stderr
    assert len(ledger_state(ledger)["issues"]) == 1
    assert issue_labels(ledger) == []
    assert label_calls(ledger) == []
    assert repository_labels(ledger) == []


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_an_entry_carrying_no_category_adds_no_label_and_creates_none(
        copy, tmp_path):
    """A non-brief entry gets no kind label: it adds none and creates none.

    The one label call it makes is the filing label's create, which every
    filing makes before its issue since story-290, so the issue can be
    created carrying it. Both drives are made where no board field holds the
    kind, the one case a brief's kind label is applied in.

    The control is in the same drive: the same settings and the same fake over
    a payload that *is* a brief does create a label and does add one, so the
    absence here is the guard rather than label work that never happens.
    """
    environment, ledger = stub_tracker(tmp_path)
    every_entry, _ = labels_of(copy)

    plain = sync_to_the_board(copy, tmp_path, environment, key="k-no-category",
                              overrides=HELD_BY_ITS_LABEL)
    assert plain.returncode == 0, plain.stderr
    assert issue_labels(ledger) == [every_entry]
    assert repository_labels(ledger) == [every_entry]
    assert label_calls(ledger) == [(LABEL_CREATE_CALL, every_entry)]

    brief = sync_to_the_board(copy, tmp_path, environment, key="k-a-brief",
                              payload=a_filed_brief(), overrides=HELD_BY_ITS_LABEL)
    assert brief.returncode == 0, brief.stderr
    assert len(issue_labels(ledger, 1)) == 2, issue_labels(ledger, 1)
    assert repository_labels(ledger) != [every_entry]


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_second_brief_of_the_same_category_files_over_the_label_it_made(
        copy, tmp_path):
    """The create is idempotent, which is what makes it safe on every filing.

    The fake refuses a create over a label that already exists unless the
    create says it means to update it, as gh does — so a second brief of one
    kind landing here is the create being genuinely idempotent rather than
    the case never arising. Driven where no board field holds the kind, the
    one case a kind label is created in.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()

    first = sync_to_the_board(copy, tmp_path, environment, key="k-one",
                              payload=brief, overrides=HELD_BY_ITS_LABEL)
    assert first.returncode == 0, first.stderr
    second = sync_to_the_board(copy, tmp_path, environment, key="k-two",
                               payload=brief, overrides=HELD_BY_ITS_LABEL)
    assert second.returncode == 0, second.stderr

    every_entry, prefix = labels_of(copy)
    assert repository_labels(ledger) == [every_entry,
                                         f"{prefix}{brief['category']}"]
    assert issue_labels(ledger, 0) == issue_labels(ledger, 1)


@pytest.mark.parametrize("call", CALLS_BELOW_THE_ISSUE)
@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_label_call_that_fails_after_the_issue_exists_is_transient(
        call, copy, tmp_path):
    """The label work sits below the issue's creation, so it answers as the
    board work does: the transport's transient code, the issue filed, the entry
    pending for a later sweep.

    A zero would report an entry as landed with its label lost, and any other
    non-zero would fail the entry terminally and lose the entry. The calls are
    every issue or label call the adapter's sync job makes below the issue's
    creation, read out of it.

    The failing run is a second run of an entry whose issue is already filed,
    which is what puts the failing call below the issue's creation: since
    story-290 a first filing also makes a label create above it, for the
    filing label, and the fake refuses a call by its name wherever it is made.
    Both runs are made where no board field holds the kind, so the kind's
    label work below the issue's creation is made at all. The kind's label is
    taken off the issue between them, because a filing tried again leaves an
    issue that already carries a kind label as it is: with the label still on
    it, the second run would make no label call for the fake to refuse.
    """
    environment, ledger = stub_tracker(tmp_path)
    _, prefix = labels_of(copy)
    kind_label = f"{prefix}{a_filed_brief()['category']}"
    filed = sync_to_the_board(copy, tmp_path, environment, key="k-label-fails",
                              payload=a_filed_brief(), overrides=HELD_BY_ITS_LABEL)
    assert filed.returncode == 0, filed.stderr
    conftest.rewrite_tracker_ledger(
        ledger, lambda state: state["issues"][0]["labels"].remove(kind_label))
    made_before = len(issue_calls(ledger, call))
    assert len(ledger_state(ledger)["issues"]) == 1

    result = sync_to_the_board(copy, tmp_path, environment, key="k-label-fails",
                               payload=a_filed_brief(),
                               breaking={FAIL_VARIABLE: call},
                               overrides=HELD_BY_ITS_LABEL)

    assert result.returncode == TRANSIENT_EXIT, (result.returncode,
                                                 result.stderr)
    assert len(ledger_state(ledger)["issues"]) == 1
    assert len(issue_calls(ledger, call)) > made_before, \
        f"the adapter never made the {call} call"


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_filed_brief_carries_its_classification_on_the_board(
        copy, tmp_path):
    """The five fields, written from the five values the payload carries.

    The severity is asserted where it is written rather than separately: the
    payload carries it as an integer — asserted here, so the case is the one it
    claims to be — and the board carries it as the option named after it, so a
    brief of a declared severity lands on the option named after that level.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()
    assert isinstance(brief["severity"], int), brief["severity"]

    result = sync_to_the_board(copy, tmp_path, environment, key="k-classified",
                               payload=brief)
    assert result.returncode == 0, result.stderr

    for axis in CLASSIFICATION:
        assert board_field_value(ledger, axis.field_name) == \
            str(brief[axis.payload_field]), axis.field_name
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)

    # One edit per field written, the Status among them, and nothing repeated.
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1 + len(CLASSIFICATION)


@pytest.mark.parametrize("axis,member,value", [
    pytest.param(axis, member, value, id=f"{axis.payload_field}-{value}")
    for axis in CLASSIFICATION
    for member, value in zip(axis.members, axis.values)])
def test_every_value_the_schema_and_the_harness_allow_reaches_the_board(
        axis, member, value, tmp_path):
    """The sweep, over values this module does not name.

    Each case is one axis of the classification driven at one of its values,
    with the rest of the brief left as it is — so what the board carries can
    only have come from the payload. The cases come from
    `schemas/story-brief.schema.json`'s enums and from the harness's own
    workflow listing, which is what makes a category added to the schema a case
    here without this module being edited. The payload carries each value as
    it is declared — the severity an integer, as the schema types it — and the
    board is compared with the option that value is named by.

    Driven on this repository's tracker block, which is the one this
    deployment files with; that the defaults behave identically is what the
    parametrization over both readings above holds.

    A kind reaches the one place it is held: the board field this block
    names, with no kind label beside it, and, filed again where no board
    field holds the kind, its label, which is the control for the label's
    absence beside the field.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_brief_carrying(**{axis.payload_field: member})

    result = sync_to_the_board(THIS_REPOSITORY, tmp_path, environment,
                               key=f"k-{axis.payload_field}-{value}",
                               payload=brief)
    assert result.returncode == 0, result.stderr
    assert board_field_value(ledger, axis.field_name) == value

    if axis.payload_field == "category":
        _, prefix = labels_of(THIS_REPOSITORY)
        assert f"{prefix}{value}" not in issue_labels(ledger, 0)
        labelled = sync_to_the_board(THIS_REPOSITORY, tmp_path, environment,
                                     key=f"k-labelled-{value}", payload=brief,
                                     overrides=HELD_BY_ITS_LABEL)
        assert labelled.returncode == 0, labelled.stderr
        assert f"{prefix}{value}" in issue_labels(ledger, 1)


def a_classification_field(field_name: str) -> dict:
    """The classification field named `field_name` as the seeded board holds
    it, every option it offers included."""
    (found,) = [one for one in classification_fields() if one["name"] == field_name]
    return found


def board_with_the_field_again(ledger: Path, field_name: str) -> None:
    """The board gaining the field `board_without_the_field` took away."""
    rewrite_the_board(ledger, lambda project: project["fields"].append(
        a_classification_field(field_name)))


def board_with_the_option_again(ledger: Path, field_name: str, option_name: str) -> None:
    """The board's field gaining the option `board_without_the_option` took away."""
    (option,) = [one for one in a_classification_field(field_name)["options"]
                 if one["name"] == option_name]

    def give(project):
        for field in project["fields"]:
            if field["name"] == field_name:
                field["options"].append(option)
    rewrite_the_board(ledger, give)


def assert_waiting_on_the_board(result: conftest.TrackerRun, ledger: Path, brief: dict,
                                lacking: tuple[Axis, ...], copy: str) -> str:
    """That `result` is a filing left pending because the board cannot hold
    the parts of `brief` in `lacking`: the transient code, the issue it made
    named on stdout as the queue reads an item already made, stderr naming
    the field and the value of each, one issue and one board item, none of
    those parts on it, and every other part and the Status written. Answers
    the issue's address."""
    assert result.returncode == TRANSIENT_EXIT, (result.returncode, result.stderr)
    (issue,) = ledger_state(ledger)["issues"]
    assert command_transport.item_made(result.stdout) == issue["url"], result.stdout
    for axis in lacking:
        assert axis.field_name in result.stderr, result.stderr
        assert str(brief[axis.payload_field]) in result.stderr, result.stderr
    assert len(board_items(ledger)) == 1
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)
    for axis in CLASSIFICATION:
        held = "" if axis in lacking else str(brief[axis.payload_field])
        assert board_field_value(ledger, axis.field_name) == held, axis.field_name
    return issue["url"]


def assert_landed_on_the_same_issue(result: conftest.TrackerRun, ledger: Path, brief: dict,
                                    lacking, url: str) -> None:
    """That `result` is the next sync of the waiting filing, once the board
    has what it lacked: it lands on the issue already made, no second one,
    and writes the part the board could not hold before."""
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == url
    assert len(ledger_state(ledger)["issues"]) == 1, "a second issue was created"
    assert len(board_items(ledger)) == 1
    assert board_field_value(ledger, lacking.field_name) == \
        str(brief[lacking.payload_field])


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_field_the_project_does_not_have_leaves_the_filing_pending_until_the_board_has_it(
        copy, tmp_path):
    """A part of a brief the board cannot hold is never quietly dropped.

    Each part of a brief's classification a board field holds is held there
    and nowhere else, so a field the board does not have — gh cannot create
    one — leaves the filing pending rather than landing a brief a fetch could
    never read back whole: the issue is made and named, the item is on the
    board with every other part written, and the reason names the field and
    the value. The control is the next sync of the same entry once the board
    has the field: it lands on the same issue and writes the part.
    """
    environment, ledger = stub_tracker(tmp_path)
    missing = CLASSIFICATION[1]
    board_without_the_field(ledger, missing.field_name)
    brief = a_filed_brief()

    waiting = sync_to_the_board(copy, tmp_path, environment, key="k-no-field",
                                payload=brief)

    url = assert_waiting_on_the_board(waiting, ledger, brief, (missing,), copy)

    board_with_the_field_again(ledger, missing.field_name)
    landed = sync_to_the_board(copy, tmp_path, environment, key="k-no-field",
                               payload=brief)

    assert_landed_on_the_same_issue(landed, ledger, brief, missing, url)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_field_whose_options_lack_the_value_leaves_the_filing_pending_until_the_board_has_it(
        copy, tmp_path):
    """A column that does not offer the value waits as no column does.

    The field is there and the option is not, which is what a board configured
    before a category was added to the schema looks like. The filing is left
    pending, the issue made named, with a reason naming the field and the
    value, and every other part written; the next sync once the field offers
    the option lands on the same issue and writes it, which is the control.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()
    narrowed = CLASSIFICATION[2]
    lacked = str(brief[narrowed.payload_field])
    board_without_the_option(ledger, narrowed.field_name, lacked)

    waiting = sync_to_the_board(copy, tmp_path, environment, key="k-no-option",
                                payload=brief)

    url = assert_waiting_on_the_board(waiting, ledger, brief, (narrowed,), copy)

    board_with_the_option_again(ledger, narrowed.field_name, lacked)
    landed = sync_to_the_board(copy, tmp_path, environment, key="k-no-option",
                               payload=brief)

    assert_landed_on_the_same_issue(landed, ledger, brief, narrowed, url)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_filing_the_board_lacks_several_parts_for_names_each_of_them(copy, tmp_path):
    """Everything the board lacks is named at once, so one look at the reason
    is enough to put the board right.

    The board has no field for the brief's kind and its workflow's field does
    not offer the brief's workflow. Named one at a time, the second would be
    learned of only after the first was mended and another sync had run. The
    kind and the workflow are the parts taken because each value is a word of
    its own, which a short one, such as a severity's digit, is not: that could
    stand in the reason for another cause. Once the board has both, the next
    sync lands on the same issue and writes both, which is the control.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()
    missing, narrowed = (next(one for one in CLASSIFICATION if one.payload_field == part)
                         for part in ("category", "workflow"))
    lacked = str(brief[narrowed.payload_field])
    board_without_the_field(ledger, missing.field_name)
    board_without_the_option(ledger, narrowed.field_name, lacked)

    waiting = sync_to_the_board(copy, tmp_path, environment, key="k-two-lacks",
                                payload=brief)

    url = assert_waiting_on_the_board(waiting, ledger, brief, (missing, narrowed), copy)

    board_with_the_field_again(ledger, missing.field_name)
    board_with_the_option_again(ledger, narrowed.field_name, lacked)
    landed = sync_to_the_board(copy, tmp_path, environment, key="k-two-lacks",
                               payload=brief)

    for axis in (missing, narrowed):
        assert_landed_on_the_same_issue(landed, ledger, brief, axis, url)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_the_project_the_fields_and_the_item_are_read_once_per_filing(
        copy, tmp_path):
    """Six writes rather than six reads each.

    Each of the three reads is asserted to have been made exactly once: an
    upper bound alone would pass a filing that made none of them, and this
    filing needs all three, so the equality carries both halves. The third is
    the read of this item's own field values, which every one of the six writes
    consults and which none of them may repeat.

    The item-edit count beside them is what makes "six writes" the premise
    rather than an assumption.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(copy, tmp_path, environment, key="k-read-once",
                               payload=a_filed_brief())
    assert result.returncode == 0, result.stderr

    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1 + len(CLASSIFICATION)
    for subcommand in (PROJECT_VIEW_CALL, BOARD_FIELDS_CALL, GRAPHQL_CALL):
        assert len(project_calls(ledger, subcommand)) == 1, \
            (subcommand, project_calls(ledger, subcommand))

    read = project_calls(ledger, GRAPHQL_CALL)[0]
    assert board_items(ledger)[0]["id"] in " ".join(read["argv"]), read


#: A field name with a space in it. The board this module seeds has none, and
#: the two spellings of such a name — as the board declares it and as the
#: listing used to key it — are what the lookup has to reconcile, so a board
#: carrying one is built here rather than assumed absent.
A_FIELD_NAME_CARRYING_A_SPACE = "Some Category"


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_field_whose_name_carries_a_space_is_written_once_and_then_left(
        copy, tmp_path):
    """A board naming a field with a space resolves as one naming it without.

    The read keys a value by the field's name as the board declares it, and the
    listing it replaces keyed the same value by that name with the spaces taken
    out — so a lookup tolerant of only one of those spellings writes such a
    field on every sweep for ever, moving a value a person set.

    Both halves are driven: the first filing finds the field empty and writes
    it, and the second over the same entry reads back what it wrote and makes
    no edit at all. The write is what controls the absence.
    """
    environment, ledger = stub_tracker(tmp_path)
    axis = CLASSIFICATION[0]
    brief = a_filed_brief()

    def rename(project):
        for field in project["fields"]:
            if field["name"] == axis.field_name:
                field["name"] = A_FIELD_NAME_CARRYING_A_SPACE
    rewrite_the_board(ledger, rename)
    spaced = {axis.setting: A_FIELD_NAME_CARRYING_A_SPACE}

    first = sync_to_the_board(copy, tmp_path, environment, key="k-spaced",
                              payload=brief, overrides=spaced)
    assert first.returncode == 0, first.stderr
    written = board_field_value(ledger, A_FIELD_NAME_CARRYING_A_SPACE)
    assert written == str(brief[axis.payload_field]), written

    state = ledger_state(ledger)
    state["calls"] = []
    ledger.write_text(json.dumps(state), encoding="utf-8")

    again = sync_to_the_board(copy, tmp_path, environment, key="k-spaced",
                              payload=brief, overrides=spaced)
    assert again.returncode == 0, again.stderr
    assert board_field_value(ledger, A_FIELD_NAME_CARRYING_A_SPACE) == written
    assert project_calls(ledger, ITEM_EDIT_CALL) == [], \
        "a field the board already reports was written over"


def in_a_case_the_board_does_not_use(name: str) -> str:
    """The same name, spelled in a case the board does not spell it in.

    Derived from whatever the board calls the field rather than written out, so
    a field renamed on the seeded board is still driven at a name differing
    from it in case alone. Both halves of that are asserted here: a name that
    came back identical would make the filings below the ordinary filings every
    test above already makes, and a name that differed in anything but case
    would be asking a wider question than the one these tests ask.
    """
    swapped = name.swapcase()
    assert swapped != name, name
    assert swapped.lower() == name.lower(), (swapped, name)
    return swapped


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_status_field_configured_in_another_case_is_resolved_and_written(
        copy, tmp_path):
    """A target that configures `status` against a board titled `Status` files.

    The read of the item's current value has always ignored case, so the field
    read as empty; the lookup that resolves the id to write with matched the
    board verbatim, so the write resolved nothing and the filing exited
    transiently — leaving the entry pending and retried for ever without ever
    landing. One rule shared by both lookups is what makes the name the read
    tolerates a name the write resolves.

    The board keeps the field names it is seeded with, and only the configured
    name is spelled differently, so what resolves the field can only be the
    comparison and not a board rewritten to suit it.
    """
    environment, ledger = stub_tracker(tmp_path)
    named = {STATUS_FIELD_SETTING:
             in_a_case_the_board_does_not_use(THIS_TARGETS_STATUS_FIELD)}

    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-status-in-another-case",
                               payload=a_filed_brief(), overrides=named)

    assert result.returncode == 0, result.stderr
    assert len(board_items(ledger)) == 1
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_classification_field_configured_in_another_case_reaches_the_board(
        copy, tmp_path):
    """The same disagreement on a classification field.

    A classification field whose id resolves to nothing leaves the filing
    pending as a board lacking that field would, so a field the board does
    have, configured in another case, would hold every filing back for a
    field that is already there. Driven at the same axis the rest of the
    brief is driven at, so the value on the board can only have come from the
    payload.
    """
    environment, ledger = stub_tracker(tmp_path)
    axis = CLASSIFICATION[0]
    brief = a_filed_brief()
    named = {axis.setting: in_a_case_the_board_does_not_use(axis.field_name)}

    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-classification-in-another-case",
                               payload=brief, overrides=named)

    assert result.returncode == 0, result.stderr
    assert board_field_value(ledger, axis.field_name) == \
        str(brief[axis.payload_field]), result.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_status_option_configured_in_another_case_still_resolves_to_nothing(
        copy, tmp_path):
    """What the field-name rule widened, the option-name rule did not.

    An option is the value a person reads off the board, and the board's own
    spelling of it is the one that goes there — so an option value that does
    not match the board verbatim still resolves to nothing, and for the Status
    field that still costs the filing a transient exit with the entry left
    pending. The field name here is configured exactly as the board spells it,
    so the only thing differing is the option.

    That the item's Status is left unwritten is controlled beside it: the same
    entry swept again with the option spelled as the board spells it is
    written, and the same read reports it.

    Every column a filing can be routed to is configured in that other case,
    rather than only the one settings that route nothing file at: whichever
    of them the settings being driven end up writing, the name it carries is
    one the board does not spell that way.
    """
    environment, ledger = stub_tracker(tmp_path)
    configured = in_a_case_the_board_does_not_use(THIS_TARGETS_STATUS_OPTION)

    result = sync_to_the_board(copy, tmp_path, environment,
                               key="k-option-in-another-case",
                               overrides={name: configured
                                          for name in COLUMN_SETTINGS})

    assert result.returncode == TRANSIENT_EXIT, result.stderr
    assert configured in result.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == ""

    spelled_as_the_board_does = sync_to_the_board(
        copy, tmp_path, environment, key="k-option-in-another-case")
    assert spelled_as_the_board_does.returncode == 0, \
        spelled_as_the_board_does.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        the_column_a_filing_lands_in(copy)


#: The lookups that match a configured field name against the board's, by the
#: names the adapter gives them: the read of this item's current value, and the
#: finding of the field a value is written to, whose id, type and options every
#: writer and check then reads.
#: Written here rather than derived from the adapter, because the claim is
#: about these in particular — a list read out of the adapter would grow with
#: another lookup and go on passing whatever that one did.
FIELD_NAME_LOOKUPS = ("board_value", "field_named")
# Each is a lookup the adapter's job carries, so one renamed there fails while
# this module is collected rather than being a name nothing is ever recorded
# under.
assert all(callable(getattr(github_tracker._Job, name, None))
           for name in FIELD_NAME_LOOKUPS), FIELD_NAME_LOOKUPS


def test_every_field_name_lookup_takes_its_answer_from_the_one_rule(
        monkeypatch, tmp_path):
    """Why the lookups cannot come to disagree.

    What the filings above assert is that the lookups agree today. This
    asserts why: the adapter's one rule of sameness is replaced by a recorder
    that answers as the rule does and notes which lookup asked, and the same
    entry is filed twice — the first filing resolving the fields it writes,
    the second reading back what it wrote — and each of them is among those
    that asked. Then the rule is replaced by one that matches nothing, and a
    filing resolves no Status field and is answered transiently, naming the
    field: the lookups take their answer from the rule rather than consulting
    it beside a rule of their own.
    """
    environment, ledger = stub_tracker(tmp_path)
    rule = github_tracker.same_field_name
    asked_by: list[str] = []

    def recording(left: str, right: str) -> bool:
        asked_by.append(inspect.currentframe().f_back.f_code.co_name)
        return rule(left, right)

    monkeypatch.setattr(github_tracker, "same_field_name", recording)
    for _ in range(2):
        filed = sync_to_the_board(AT_ITS_DEFAULTS, tmp_path, environment,
                                  key="k-one-rule", payload=a_filed_brief())
        assert filed.returncode == 0, filed.stderr
    assert set(FIELD_NAME_LOOKUPS) <= set(asked_by), sorted(set(asked_by))

    monkeypatch.setattr(github_tracker, "same_field_name",
                        lambda left, right: False)
    refused = sync_to_the_board(AT_ITS_DEFAULTS, tmp_path, environment,
                                key="k-no-rule", payload=a_filed_brief())
    assert refused.returncode == TRANSIENT_EXIT, (refused.returncode,
                                                  refused.stderr)
    assert THIS_TARGETS_STATUS_FIELD in refused.stderr, refused.stderr


#: The subcommand that listed a whole project to find one item in it. Written
#: here rather than derived, because what is asserted is that no filing names
#: it any more — a name derived from the adapter would be the empty string and
#: the assertion would hold of everything.
THE_RETIRED_LISTING = "item-list"


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_filing_that_writes_every_field_lists_no_project(copy, tmp_path):
    """The board is never listed, however many fields are written.

    A filing that sets the Status and all five classification fields is driven,
    and the ledger must hold no listing at all. The absence is controlled twice
    over: the read that replaces the listing *is* in the same ledger, asserted
    above; and the fake is then invoked with the listing directly, through the
    adapter's own way of starting gh, which the ledger does record — so
    silence here is the adapter and not a ledger that cannot see a listing.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = sync_to_the_board(copy, tmp_path, environment, key="k-no-list",
                               payload=a_filed_brief())
    assert result.returncode == 0, result.stderr

    assert project_calls(ledger, THE_RETIRED_LISTING) == []
    assert [call for call in project_calls(ledger)
            if THE_RETIRED_LISTING in call["argv"]] == []
    assert project_calls(ledger, GRAPHQL_CALL), \
        "the ledger holds no board read at all, so it saw nothing either way"

    github_tracker.run_gh(
        ["project", THE_RETIRED_LISTING, THIS_TARGETS_PROJECT,
         "--owner", THIS_TARGETS_PROJECT_OWNER, "--format", "json"],
        timeout=60, env=environment)
    assert project_calls(ledger, THE_RETIRED_LISTING), \
        "the ledger does not record a listing that was in fact made"


#: A board with more items on it than the listing the scripts used to make was
#: ever bounded at. Not derived from anything shipped: the bound that listing
#: carried is gone with the scripts, so this is the size of the board the test
#: builds rather than a number read off anything.
A_BOARD_LARGER_THAN_THE_RETIRED_BOUND = 5001


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_board_larger_than_the_retired_bound_files_the_item_added_last(
        copy, tmp_path):
    """The board a bounded listing could never have reported this item on.

    The item a filing adds sits at the end of the board's order, so on a board
    past the retired bound it was exactly the item the listing could not
    report, and the entry stayed pending for ever. Asked for by its own node id
    there is no size to outgrow, so the filing lands.
    """
    environment, ledger = stub_tracker(tmp_path)

    def crowd(project):
        project["items"] = [
            {"id": "PVTI_%d" % (number + 1),
             "url": "https://tracker.invalid/issues/already-%d" % (number + 1)}
            for number in range(A_BOARD_LARGER_THAN_THE_RETIRED_BOUND)]
    rewrite_the_board(ledger, crowd)

    result = sync_to_the_board(copy, tmp_path, environment, key="k-crowded",
                               payload=a_filed_brief())
    assert result.returncode == 0, result.stderr

    items = board_items(ledger)
    assert len(items) == A_BOARD_LARGER_THAN_THE_RETIRED_BOUND + 1
    filed = items[-1]
    assert filed["url"] == result.stdout.strip().splitlines()[-1]
    assert filed[gh_column_key(THIS_TARGETS_STATUS_FIELD)] == \
        the_column_a_filing_lands_in(copy)
    for axis in CLASSIFICATION:
        assert filed.get(gh_column_key(axis.field_name)) == \
            str(a_filed_brief()[axis.payload_field]), axis.field_name


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_field_the_board_already_reports_is_left_alone(copy, tmp_path):
    """Nothing overwrites a value a person edited.

    One filing writes all five; a person then changes one of them and another
    is cleared; the same entry is filed again. The changed one keeps what the
    person put there and the cleared one is written — so the absence of an edit
    is controlled by the edit that is made in the same filing.
    """
    environment, ledger = stub_tracker(tmp_path)
    edited, cleared = CLASSIFICATION[0], CLASSIFICATION[3]
    brief = a_filed_brief()

    first = sync_to_the_board(copy, tmp_path, environment, key="k-settled-field",
                              payload=brief)
    assert first.returncode == 0, first.stderr

    a_person_chose = [value for value in edited.values
                      if value != brief[edited.payload_field]][0]

    def change(project):
        item = project["items"][0]
        item[gh_column_key(edited.field_name)] = a_person_chose
        item.pop(gh_column_key(cleared.field_name))
    rewrite_the_board(ledger, change)
    state = ledger_state(ledger)
    state["calls"] = []
    ledger.write_text(json.dumps(state), encoding="utf-8")

    again = sync_to_the_board(copy, tmp_path, environment,
                              key="k-settled-field", payload=brief)
    assert again.returncode == 0, again.stderr

    assert board_field_value(ledger, edited.field_name) == a_person_chose
    assert board_field_value(ledger, cleared.field_name) == \
        str(brief[cleared.payload_field])
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1


@pytest.mark.parametrize("copy", BOTH_SYNC_COPIES)
def test_a_retry_reaches_the_label_work_and_the_field_work(copy, tmp_path):
    """A filing whose board work failed is finished by the next sweep.

    The first filing is failed at the item-add, below the issue's creation
    and below the label add, so the entry is left with an issue, a label and no
    board item. The kind's label is taken off the issue before the second
    filing, because a filing tried again leaves an issue that already carries
    a kind label as it is: with the label still on it, the second filing would
    have no label to apply, and the label asserted at the end would be the
    first one's. The second filing finds that issue and must go on to do both,
    applying the label the issue now lacks and writing the fields the first
    one never reached, without creating a second issue. Both filings are made
    where no board field holds the kind, so the kind's label is the label work
    there is, and every other part of the classification is the field work.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_filed_brief()
    _, prefix = labels_of(copy)
    kind_label = f"{prefix}{brief['category']}"

    failed = sync_to_the_board(copy, tmp_path, environment, key="k-finished",
                               payload=brief,
                               breaking={FAIL_VARIABLE: ITEM_ADD_CALL},
                               overrides=HELD_BY_ITS_LABEL)
    assert failed.returncode == TRANSIENT_EXIT, failed.stderr
    assert board_items(ledger) == []
    created = ledger_state(ledger)["issues"][0]["url"]
    conftest.rewrite_tracker_ledger(
        ledger, lambda state: state["issues"][0]["labels"].remove(kind_label))
    assert kind_label not in issue_labels(ledger)

    retried = sync_to_the_board(copy, tmp_path, environment, key="k-finished",
                                payload=brief, overrides=HELD_BY_ITS_LABEL)
    assert retried.returncode == 0, retried.stderr
    assert retried.stdout.strip().splitlines()[-1] == created
    assert len(ledger_state(ledger)["issues"]) == 1, "a second issue was created"

    assert kind_label in issue_labels(ledger)
    for axis in CLASSIFICATION:
        if axis is not CATEGORY_AXIS:
            assert board_field_value(ledger, axis.field_name) == \
                str(brief[axis.payload_field]), axis.field_name


def test_the_defaults_with_nothing_configured_write_no_field(tmp_path):
    """A target that has configured no field files as it does today.

    The defaults are handed a project and a column and no field name at all,
    which is what a target that set neither gets: the brief is filed, the
    item lands in its column, and the only edit made is the Status one. The
    control is the drive after it through the same defaults *with* the five
    names set, where all five are written.
    """
    environment, ledger = stub_tracker(tmp_path)
    result = run_the_sync(
        AT_ITS_DEFAULTS, tmp_path, environment, key="k-no-fields",
        payload=a_filed_brief(),
        overrides={PROJECT_SETTING: THIS_TARGETS_PROJECT,
                   STATUS_OPTION_SETTING: THIS_TARGETS_STATUS_OPTION})

    assert result.returncode == 0, result.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        THIS_TARGETS_STATUS_OPTION
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1
    for axis in CLASSIFICATION:
        assert board_field_value(ledger, axis.field_name) == "", axis.field_name

    configured = sync_to_the_board(AT_ITS_DEFAULTS, tmp_path, environment,
                                   key="k-with-fields", payload=a_filed_brief())
    assert configured.returncode == 0, configured.stderr
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == \
        1 + 1 + len(CLASSIFICATION)


# --------------------------------------------------------------------------
# Where a filed brief lands: the column its classification already decides
#
# Every drive here is of this repository's tracker block with nothing handed
# beside it, so the column an item reaches can only have come from the four
# settings that block declares. None of those four is written down: the two
# columns are read out of the configuration, and the category and the path
# each case carries are chosen out of the two lists it declares.
# --------------------------------------------------------------------------

#: The axis a routed brief's category is written into, picked out of the table
#: by the field the payload carries rather than by its position in it.
CATEGORY_AXIS = next(one for one in CLASSIFICATION
                     if one.payload_field == "category")

#: The rule's outcomes, one case each: a deferring category, the same category
#: with a path the rule overrides on, the same category with a path that merely
#: begins with the same letters as a declared prefix, a deferring category
#: with no paths at all, a category no list names, and an entry that is not a
#: brief. Every value comes out of this repository's tracker block or the
#: brief schema.
ROUTED = [
    pytest.param(A_DEFERRED_CATEGORY, ASKED, THIS_TARGETS_DEFERRED_COLUMN,
                 id="a-deferring-category"),
    pytest.param(A_DEFERRED_CATEGORY, (A_PATH_UNDER_AN_OVERRIDING_PREFIX,),
                 THIS_TARGETS_REVIEW_COLUMN, id="an-overriding-path"),
    pytest.param(A_DEFERRED_CATEGORY, (A_PATH_MERELY_BEGINNING_LIKE_ONE,),
                 THIS_TARGETS_DEFERRED_COLUMN, id="a-path-only-beginning-alike"),
    pytest.param(A_DEFERRED_CATEGORY, (), THIS_TARGETS_DEFERRED_COLUMN,
                 id="a-deferring-category-and-no-paths"),
    pytest.param(A_REVIEWED_CATEGORY, ASKED, THIS_TARGETS_REVIEW_COLUMN,
                 id="a-category-no-list-names"),
    pytest.param(A_REVIEWED_CATEGORY, (), THIS_TARGETS_REVIEW_COLUMN,
                 id="a-category-no-list-names-and-no-paths"),
    pytest.param(A_REVIEWED_CATEGORY, (A_PATH_UNDER_AN_OVERRIDING_PREFIX,),
                 THIS_TARGETS_REVIEW_COLUMN, id="overridden-and-not-deferred"),
    pytest.param(None, ASKED, THIS_TARGETS_REVIEW_COLUMN,
                 id="an-entry-that-is-not-a-brief"),
]

# Each case is built out of the two lists and the two columns this
# repository's tracker block declares, so a case that resolved to nothing — a
# deferring list naming no category the schema allows, a prefix list that is
# empty, two columns that are one column — would be a sweep driving something
# other than the rule while going on passing. Refused here, before anything
# is collected.
assert A_DEFERRED_CATEGORY and A_REVIEWED_CATEGORY, DEFERRING_CATEGORIES
assert A_DEFERRED_CATEGORY != A_REVIEWED_CATEGORY
assert OVERRIDING_PREFIXES, \
    "this repository's tracker block declares no overriding prefix"
assert any(A_PATH_UNDER_AN_OVERRIDING_PREFIX.startswith(prefix)
           for prefix in OVERRIDING_PREFIXES)
# The near miss and the paths every other filing here carries begin with no
# declared prefix, so the override is a prefix match rather than a substring
# one and the rest of this module is unaffected by it.
assert not [path for path in (A_PATH_MERELY_BEGINNING_LIKE_ONE,) + ASKED
            if any(path.startswith(prefix) for prefix in OVERRIDING_PREFIXES)]
assert THIS_TARGETS_REVIEW_COLUMN != THIS_TARGETS_DEFERRED_COLUMN
assert THIS_TARGETS_DEFERRED_COLUMN != THIS_TARGETS_STATUS_OPTION, (
    "the column a deferred brief lands in is the one settings that route "
    "nothing file at, so nothing below could tell the two apart")
assert {THIS_TARGETS_REVIEW_COLUMN, THIS_TARGETS_DEFERRED_COLUMN} <= {
    one["name"] for one in status_options()}
# The table expects both columns, so a rule that answered one of them for
# everything would fail rather than satisfy every case.
assert len({case.values[2] for case in ROUTED}) == 2

#: A column the seeded board offers that none of this target's routing columns
#: names: what settings are given as their review column where the review
#: column has to be told apart from the new-item column, which this target may
#: declare as one column.
A_REVIEW_COLUMN_APART = next(
    (one["name"] for one in status_options()
     if one["name"] not in [this_targets(name)
                            for name in COLUMN_SETTINGS]), None)
assert A_REVIEW_COLUMN_APART, status_options()

#: This repository's block with the switch off — its deferred column emptied —
#: and a review column of its own apart from its new-item column, so settings
#: that went on routing to review would land somewhere other than where
#: settings that route nothing land.
ROUTING_NOTHING = {DEFERRED_COLUMN_SETTING: "",
                   REVIEW_COLUMN_SETTING: A_REVIEW_COLUMN_APART}
ROUTING_NOTHING_SETTINGS = settings_of(THIS_REPOSITORY, **ROUTING_NOTHING)
assert ROUTING_NOTHING_SETTINGS[DEFERRED_COLUMN_SETTING] == ""
assert this_targets(REVIEW_COLUMN_SETTING, ROUTING_NOTHING_SETTINGS) != \
    this_targets(STATUS_OPTION_SETTING, ROUTING_NOTHING_SETTINGS), (
    "the settings that route nothing review in the column they file at, so a "
    "filing routed to review would pass for one that was not")


def a_brief_routed_by(category: str | None,
                      paths: tuple[str, ...]) -> dict:
    """One payload, carrying the category and the paths a case is about.

    A category of `None` is an entry that is not a brief at all, which carries
    no category and so is named by no list — the payload every other board
    test here files.
    """
    payload = dict(AN_ENTRY if category is None else a_filed_brief())
    if category is not None:
        payload["category"] = category
    payload.pop("paths", None)
    if paths:
        payload["paths"] = list(paths)
    return payload


@pytest.mark.parametrize("category,paths,column", ROUTED)
def test_a_filed_brief_lands_in_the_column_its_classification_decides(
        category, paths, column, tmp_path):
    """The rule, driven rather than read.

    This repository's tracker block is handed to the sync job with nothing
    beside it, so the column the item reaches is the one that block's own
    settings decide. The labels and the category field are asserted beside
    it, because routing moves where a brief lands and nothing else about how
    it is filed: the kind is in the category field this block names, and the
    issue carries exactly the label every entry carries.
    """
    environment, ledger = stub_tracker(tmp_path)

    result = run_the_sync(THIS_REPOSITORY, tmp_path, environment,
                          key="k-routed", payload=a_brief_routed_by(category,
                                                                    paths))

    assert result.returncode == 0, result.stderr
    items = board_items(ledger)
    assert len(items) == 1, items
    assert items[0][gh_column_key(THIS_TARGETS_STATUS_FIELD)] == column
    every_entry, _ = labels_of(THIS_REPOSITORY)
    assert issue_labels(ledger) == [every_entry]
    if category is not None:
        assert board_field_value(ledger, CATEGORY_AXIS.field_name) == category


@pytest.mark.parametrize("category,paths,column", ROUTED)
def test_a_copy_declaring_no_deferred_column_files_where_it_always_did(
        category, paths, column, tmp_path):
    """The switch: a target that has configured none of this inherits none of
    it.

    This repository's tracker block with its deferred column emptied is
    driven over the same cases the test above drives, and every one of them
    files at that block's new-item column, whatever its category and whatever
    its paths. That is what the adapter's defaults, which declare every
    routing setting empty, give every other deployment. The block declares a
    review column apart from that new-item column, on a board offering both,
    so settings that went on routing with the switch off would land a
    reviewed brief in the review column and fail here.

    The contrast is the test above rather than a claim made here: the same
    table through the block that does declare a deferred column reaches two
    different columns, and one of them is not this one.
    """
    environment, ledger = stub_tracker(tmp_path)

    result = run_the_sync(THIS_REPOSITORY, tmp_path, environment,
                          key="k-routes-nothing",
                          payload=a_brief_routed_by(category, paths),
                          overrides=ROUTING_NOTHING)

    assert result.returncode == 0, result.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        this_targets(STATUS_OPTION_SETTING, ROUTING_NOTHING_SETTINGS)


def test_a_routed_item_the_board_already_reports_is_left_where_it_is(tmp_path):
    """Routing decides where a brief starts and never moves it afterwards.

    A brief the rule defers is filed, a person moves it out of that column, and
    the same entry is swept again: the second sweep makes no `item-edit` at all.
    The write the first sweep makes is what controls the absence — without it
    the second sweep would have nothing to decline to do.
    """
    environment, ledger = stub_tracker(tmp_path)
    deferred = a_brief_routed_by(A_DEFERRED_CATEGORY, ASKED)

    first = run_the_sync(THIS_REPOSITORY, tmp_path, environment,
                         key="k-routed-settled", payload=deferred)
    assert first.returncode == 0, first.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        THIS_TARGETS_DEFERRED_COLUMN
    assert len(project_calls(ledger, ITEM_EDIT_CALL)) == 1 + len(CLASSIFICATION)

    def moved_by_a_person(state):
        stub_project(state)["items"][0][
            gh_column_key(THIS_TARGETS_STATUS_FIELD)] = A_COLUMN_A_HUMAN_MOVED_IT_TO
        state["calls"] = []
    conftest.rewrite_tracker_ledger(ledger, moved_by_a_person)

    again = run_the_sync(THIS_REPOSITORY, tmp_path, environment,
                         key="k-routed-settled", payload=deferred)
    assert again.returncode == 0, again.stderr
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        A_COLUMN_A_HUMAN_MOVED_IT_TO
    assert project_calls(ledger, ITEM_EDIT_CALL) == []


# --------------------------------------------------------------------------
# The adapter's defaults carry no value particular to this deployment
# --------------------------------------------------------------------------


def settings_naming(settings: dict, name: str) -> list[str]:
    """Which settings in one reading of the adapter's settings carry `name`:
    a text setting whose value contains it, or a list setting one of whose
    members does."""
    found = []
    for setting_name, value in settings.items():
        members = value if isinstance(value, (list, tuple)) else (value,)
        if any(name in str(member) for member in members):
            found.append(setting_name)
    return found


def test_the_defaults_name_no_project_no_status_option_and_no_field():
    """A shipped declaration and the subject: what a target naming only the
    adapter is given.

    Defaults carrying a project number would file another repository's briefs
    onto this board, and defaults carrying a field name would name a column
    another board has no reason to have. The owner is allowed the generic
    default it ships with, and that is asserted as the claim this sentence
    makes — that the default is non-empty and generic — rather than as an
    equality with what this target's owner happens to be, which would redden a
    test about the defaults the day this target changed owner. The project,
    the new-item column and the five field names must all default to empty,
    and the column this target files into must be named by no default.

    The prefix a category's label carries is deliberately not in that list: it
    is a mechanic every target that files briefs wants rather than a property
    of a board, so the defaults are required to carry a non-empty one.

    The control is the same reading and the same search over this
    repository's settings, which do name all of them — so the emptiness here
    is the defaults' rather than a search that stopped matching anything. This
    repository's side is asserted as non-emptiness rather than as an equality
    with a value read out of the same block, which would be that value
    compared against itself.
    """
    installed = settings_of(THIS_REPOSITORY)

    assert DEFAULTS[PROJECT_SETTING] == ""
    assert DEFAULTS[STATUS_OPTION_SETTING] == ""
    assert DEFAULTS[PROJECT_OWNER_SETTING] != ""
    assert settings_naming(DEFAULTS, THIS_TARGETS_STATUS_OPTION) == []
    assert DEFAULTS[CATEGORY_LABEL_PREFIX_SETTING] != ""

    assert installed[PROJECT_SETTING] != ""
    assert installed[STATUS_OPTION_SETTING] != ""
    assert STATUS_OPTION_SETTING in \
        settings_naming(installed, THIS_TARGETS_STATUS_OPTION)
    for name in BOARD_SETTINGS:
        assert installed[name], name

    for one in CLASSIFICATION:
        assert DEFAULTS[one.setting] == "", one.setting
        assert installed[one.setting] != "", one.setting


def test_the_defaults_name_neither_column_and_defer_no_category():
    """A shipped declaration and the subject: what the defaults route.

    Defaults carrying this deployment's columns would file another
    repository's briefs into columns its board has no reason to have, and
    defaults carrying this deployment's deferring list would hand every other
    target the judgement about which findings can wait. All four are settings
    the adapter declares, and all four default to empty.

    The absences are controlled beside themselves: the same reading of this
    repository's block reports all four set, so the emptiness here is the
    defaults' rather than a reading that found nothing; and the same search
    over the defaults with both column names set reports each of them, so a
    name the defaults do not carry is the defaults'.
    """
    routing = COLUMN_SETTINGS[1:] + LIST_SETTINGS

    for name in routing:
        assert name in DECLARED_SETTINGS, name
        assert not DEFAULTS[name], name
        assert THIS_REPOSITORYS_SETTINGS[name], name

    assert settings_naming(DEFAULTS, THIS_TARGETS_REVIEW_COLUMN) == []
    assert settings_naming(DEFAULTS, THIS_TARGETS_DEFERRED_COLUMN) == []

    planted = settings_of(AT_ITS_DEFAULTS, **{
        REVIEW_COLUMN_SETTING: THIS_TARGETS_REVIEW_COLUMN,
        DEFERRED_COLUMN_SETTING: THIS_TARGETS_DEFERRED_COLUMN})
    assert REVIEW_COLUMN_SETTING in \
        settings_naming(planted, THIS_TARGETS_REVIEW_COLUMN)
    assert DEFERRED_COLUMN_SETTING in \
        settings_naming(planted, THIS_TARGETS_DEFERRED_COLUMN)


def lines_that_differ(left: str, right: str) -> list[str]:
    """Every line one text has and the other does not, without its diff mark."""
    return [line[1:] for line in difflib.unified_diff(
        left.splitlines(), right.splitlines(), lineterm="", n=0)
        if line[:1] in "+-" and not line.startswith(("---", "+++"))]


# --------------------------------------------------------------------------
# This repository's own configuration, driven end to end
# --------------------------------------------------------------------------


def test_this_repositorys_own_block_files_and_its_query_and_fetch_answer_for_it(
        tmp_path):
    """The configuration this repository runs is the one its suite exercises.

    The sync job files a brief on this repository's own tracker block, and the
    harness's own query and fetch — handed the configuration
    `harness_config.load_config` reads out of `.harness/config.yaml`, rather
    than any reading of it made here — answer for it and fetch it back whole.
    A deployment whose block named a board, a column or a marker its suite
    did not drive would fail here.

    Nothing reaches a network: the fake `gh` is what the adapter starts, for
    the filing and for the harness's own jobs alike, and the board it writes
    to is a file under `tmp_path`.
    """
    config = harness_config.load_config(REPO_ROOT)
    assert tracker.adapter_named(config) == github_tracker.NAME, \
        tracker.problems(config)

    brief = a_filed_brief()
    environment, ledger = stub_tracker(tmp_path)
    url = file_through_the_adapter(
        tmp_path, environment, key="k-this-repositorys-own", payload=brief,
        copy=THIS_REPOSITORY)
    assert board_field_value(ledger, THIS_TARGETS_STATUS_FIELD) == \
        THIS_TARGETS_REVIEW_COLUMN

    with conftest.tracker_environment(environment):
        answer = filed_query.query(ASKED, config, target_root=REPO_ROOT)
        unrelated = filed_query.query(
            ("src/nothing-is-filed-against-this.py",), config,
            target_root=REPO_ROOT)
        fetched = brief_fetch.fetch(url, config, target_root=REPO_ROOT,
                                    harness_root=REPO_ROOT)

    # A second inspection over the same paths recognises the first one's brief
    # rather than refiling it, which is the whole point of turning the query
    # side on.
    assert answer.answered is True, answer.reason
    assert [item.key for item in answer.items] == [url]
    assert answer.items[0].title == brief["title"]
    assert set(answer.items[0].paths) == set(ASKED)

    # Nothing is filed against a path no marker was written for, and the pair
    # says so as an answer rather than as a silence. Its control is the
    # assertion above, where the same pair over the filed paths reports one.
    assert unrelated.answered is True, unrelated.reason
    assert unrelated.items == ()

    # The brief comes back whole rather than as a title and a body: each part
    # is read back from where the issue holds it — its title and body, the
    # board's fields this block names, and the markers for its slug and paths
    # — so every field the brief was filed with is the field it is fetched
    # with.
    assert fetched.brief is not None, fetched.reason
    assert fetched.brief == brief


# --------------------------------------------------------------------------
# No target stack entered the harness with this module
# --------------------------------------------------------------------------


def test_the_scan_that_holds_harness_source_free_of_target_literals_covers_it():
    """The existing scan, run rather than cited.

    Its subject is what this repository ships, so it is pointed at this
    repository and required to report nothing in the new module. The control
    is a copy of the module with a provider named in it, which the same scan
    must report — so silence here is a fact about the module rather than about
    a scan that does not look at it.
    """
    relative = "orchestration/filed_query.py"
    assert [finding for finding in harness_source.scan(REPO_ROOT)
            if finding.path == relative] == []
    assert any(path.name == "filed_query.py"
               for path in (REPO_ROOT / "orchestration").glob("*.py"))


def test_that_scan_reports_a_provider_named_in_the_module(tmp_path):
    """The control, built against a throwaway root rather than by editing this
    repository."""
    root = tmp_path / "scanned"
    (root / "orchestration").mkdir(parents=True)
    source = (REPO_ROOT / "orchestration" / "filed_query.py").read_text(
        encoding="utf-8")
    planted = source + '\n\nPLANTED = "pytest -q"\n'
    (root / "orchestration" / "filed_query.py").write_text(planted,
                                                           encoding="utf-8")
    reported = [finding for finding in harness_source.scan(root)
                if finding.path.endswith("filed_query.py")]
    assert reported, "the scan sees nothing in the module it is pointed at"


# --------------------------------------------------------------------------
# One adapter, every job: what it refuses, and the failure vocabularies
# --------------------------------------------------------------------------


#: A question the sync job can file, asked of a job name in the tests below.
A_SYNC_QUESTION = {"key": "k-refused", "identity": {}, "state": "pending",
                   "payload": dict(AN_ENTRY)}


@pytest.mark.parametrize("job", [
    pytest.param("", id="no-job"),
    pytest.param("sinc", id="mistyped"),
    pytest.param(SYNC_JOB.upper(), id="wrong-case")])
def test_the_adapter_refuses_a_job_it_does_not_answer_to(job, tmp_path):
    """It refuses rather than guesses, so a mistyped job is reported.

    Answering a mistyped job as some other job would file an entry the
    harness asked to have queried, or publish onto an item it asked to have
    filed, and a target would have no way to see that it had happened. So
    every such job fails saying what it was given and naming every job the
    tracker seam asks, and none performs any part of any job: nothing is
    filed, nothing is read and nothing is printed on stdout. That the
    `l5-tracker` entry point's own usage refuses a job it does not know is
    asserted beside that entry point.

    The absences are controlled beside themselves: the same question asked of
    the sync job, against the same fake and the same settings, prints the
    reference it filed and changes what the fake holds — so the silence and
    the untouched ledger are the refusal rather than a drive that reaches
    nothing.
    """
    assert job not in tracker.JOBS, job
    environment, ledger = stub_tracker(tmp_path)
    settings = settings_of(AT_ITS_DEFAULTS, **board_settings_for(AT_ITS_DEFAULTS))
    before = ledger.read_text(encoding="utf-8")

    result = conftest.run_tracker_job(job, A_SYNC_QUESTION, settings,
                                      environment, cwd=tmp_path)

    assert result.returncode not in (0, None), result.returncode
    assert result.stdout == ""
    # It says what it was given, where there was something to say, and what it
    # does answer to either way — so the repair is in the message.
    if job:
        assert job in result.stderr, result.stderr
    for answered in tracker.JOBS:
        assert answered in result.stderr, answered

    # No part of any job ran: nothing reached the tracker at all.
    assert ledger.read_text(encoding="utf-8") == before
    assert ledger_state(ledger)["issues"] == []

    filed = conftest.run_tracker_job(SYNC_JOB, A_SYNC_QUESTION, settings,
                                     environment, cwd=tmp_path)
    assert filed.returncode == 0, filed.stderr
    assert filed.stdout != ""
    assert ledger.read_text(encoding="utf-8") != before
    assert len(ledger_state(ledger)["issues"]) == 1


#: A failure of each job other than the sync: the job, what it is asked, and
#: the call of the fake's that is refused — each one the job cannot answer
#: without. The repository a status is posted in or read from is owned by the
#: fake's own account, so a lookup that read its statuses would trust them.
#: The setup job reports a call it cannot make as a check not made rather
#: than failing, so it is failed by a question it cannot read, and no call is
#: refused for it.
A_TREE, A_COMMIT = "0123abcd", "4567cdef"
A_REPOSITORY = f"{STUB_ACCOUNT}/a-repository"
A_QUESTION_NO_JOB_CAN_READ = b"zzz: not a JSON document"
FAILURES_OF_EVERY_OTHER_JOB = [
    pytest.param(tracker.SETUP, A_QUESTION_NO_JOB_CAN_READ, None, id="setup"),
    pytest.param(tracker.CLOSE, {"key": "1"}, ISSUE_VIEW_CALL, id="close"),
    pytest.param(tracker.STATUS, {"key": "1"}, ISSUE_VIEW_CALL, id="status"),
    pytest.param(QUERY_JOB, {"paths": list(ASKED)}, ISSUE_LIST_CALL,
                 id="query-by-paths"),
    pytest.param(QUERY_JOB, {"key": "1"}, ISSUE_VIEW_CALL, id="query-by-key"),
    pytest.param(ITEM_JOB, {"key": "1", "story_id": "story-1",
                            "document": "the plan"}, ISSUE_VIEW_CALL,
                 id="item"),
    pytest.param(tracker.PASS, {"commit": A_COMMIT, "tree": A_TREE,
                                "repo": A_REPOSITORY}, STATUS_CREATE_CALL,
                 id="pass"),
    pytest.param(tracker.LOOKUP, {"tree": A_TREE, "commits": [A_COMMIT],
                                  "repo": A_REPOSITORY}, STATUS_READ_CALL,
                 id="lookup"),
]
# Every job the seam asks but the sync is a case, so a job added to the seam
# is a failure here until it is driven.
assert {one.values[0] for one in FAILURES_OF_EVERY_OTHER_JOB} == \
    set(tracker.JOBS) - {SYNC_JOB}


def answered_transiently(run: conftest.TrackerRun) -> bool:
    """Whether a job answered with the code the transport reads as "the entry
    stays pending and a later sweep tries again"."""
    return run.returncode == TRANSIENT_EXIT


@pytest.mark.parametrize("job,question,refused", FAILURES_OF_EVERY_OTHER_JOB)
def test_only_the_sync_job_answers_a_failure_with_the_transient_code(
        job, question, refused, tmp_path):
    """The failure vocabularies stay apart.

    The transport's transient code means "the entry stays pending and a later
    sweep tries again", and nothing retries behind the query, the item, the
    pass, the lookup, the setup or the close — that code there would name a
    mechanism that does not exist. So each of them, failed at a call it
    cannot do without, or, for the setup, at a question it cannot read,
    answers with a failure that is not the transient code.

    The control is in the same test: the sync job failed below the issue's
    creation, against the same fake, is answered transiently under the same
    check — so a check that could never report the code is not what passes
    here.
    """
    environment, ledger = stub_tracker(tmp_path)
    breaking = {FAIL_VARIABLE: refused} if refused else {}

    failed = conftest.run_tracker_job(
        job, question, settings_of(THIS_REPOSITORY),
        {**environment, **breaking}, cwd=tmp_path)

    assert failed.returncode not in (0, None), (failed.returncode, failed.stderr)
    if refused:
        assert attempts(ledger, refused), f"the {job} job never made the {refused} call"
    assert not answered_transiently(failed), failed.stderr

    sync = sync_to_the_board(THIS_REPOSITORY, tmp_path, environment,
                             key="k-transient",
                             breaking={FAIL_VARIABLE: ITEM_ADD_CALL})
    assert answered_transiently(sync), (sync.returncode, sync.stderr)
