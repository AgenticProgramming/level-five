"""Independent validation for the brief fetch: asking the same configured
command a second question, by key, and getting one brief back whole.

Written from the story's acceptance criteria rather than from the
implementation. The subjects are kept apart deliberately:

  * **the question.** Observed at the command rather than inferred from the
    call: a fake writes what it read on stdin to a file, and the test parses
    that file and requires it to be one JSON document carrying the key and no
    paths. The dedupe question is driven at the same fake beside it, so
    "neither question changed the other" is an observation of two documents
    rather than a claim about one.

  * **the opacity of the key.** A URL, a repository-relative document path and
    a hex digest are each sent through and read back off the command's own
    transcript, so what is asserted is what arrived rather than what was
    passed.

  * **the whole brief.** A body longer than the per-field bound the dedupe
    answer applies comes back unshortened, and the control beside it is the
    same text put through the dedupe question, where it *is* shortened -- so
    "no bound shortened it" is a fact about this question rather than about a
    bound that never fires.

  * **every way of not having a brief.** An empty key, a whitespace key, no
    configured command, a refused configuration, a command that cannot be
    launched, one that exits non-zero, one that runs past its timeout, one
    whose stdout is prose beside the document, one whose answer fails the
    envelope, one that answered with no brief, one whose brief fails the brief
    schema, and one whose brief names a workflow the harness does not define.
    Each is driven on its own against a fake this module wrote, and the
    reasons are then required to differ from one another: a developer told
    only "no brief" cannot tell a key that did not resolve from a tracker that
    could not be reached.

  * **the bounded run, written once and called twice.** The stdout bound, the
    timeout and the process-group kill are driven past through the fetch, and
    each is required to come back saying what the dedupe query says about the
    same command -- which is what makes "one run" checkable rather than
    asserted. The kill is decided the way `tests/test_filed_query.py` decides
    it, through the fixture borrowed from there and the kill helpers from
    their one home in conftest: the child's
    recorded pid polled out of the process table, and the marker it would
    have written checked once with nothing waited for, since a child that
    finished its sleep also leaves the table and leaves the marker behind. A
    run whose leader was killed before it had backgrounded the child reports
    through conftest's `spawned_child_pid` rather than passing on
    nothing, and a run whose fetch came back no sooner than the child's sleep
    reports through conftest's `the_kill_landed_before_the_child_could_write`,
    because a kill that may have landed after the child had written leaves a
    marker that says nothing about the group.

  * **the query's own totality.** `filed_query.query` is driven over the same
    failing commands and required to return an answer on every one, so the
    difference the story draws -- the fetch refuses where the dedupe query
    absorbs -- is observed on one pair of calls rather than argued.

  * **the shape.** `schemas/fetched-brief.schema.json` is a live harness
    artifact and is the subject of the assertions that name it. What a brief
    is held to is `schemas/story-brief.schema.json` and nothing else, so a
    malformed brief is required to be named by the field that failed.

  * **the GitHub adapter.** The adapter's sync job files the brief and its
    fetch reads it back, in process, against the fake `gh`
    `tests/conftest.py` writes -- so "a filed brief comes back whole" is a
    fact about what the pair does rather than about what its names say. Since
    story-304 a filing records no encoded copy of the brief, and the marker
    an older issue's copy is carried under is still the one a fetch reads. The
    fetch answers an issue's number as the key and `#` and that number as the
    label, and a failure to read the issue is a failure to answer rather than
    a brief that is not there.

The workflows driven here are **built, not shipped**. Which names a brief may
name is the set of definitions a harness root holds, and that set is the
*input* to every assertion about it: a harness root this module builds is what
lets "a third workflow becomes plannable by shipping a definition" be driven
by shipping one, without this file's answers moving when this repository ships
or renames a workflow of its own.

Every absence asserted here carries a demonstration that it can fail:

  * "the question carries no paths" sits beside the dedupe question put to the
    same fake, whose document does carry them;
  * "the long body was not shortened" sits beside the same text through the
    dedupe query, which cuts it to its opening;
  * "an empty key asks the command nothing" sits beside the same command asked
    a non-empty key, which does record a question;
  * "a brief naming an undefined workflow is refused" sits beside the same
    brief after that definition is written into the root, which fetches;
  * "`orchestration/brief_fetch.py` has the importers it declares" sits beside
    a throwaway root with an importer planted in it, which the same scan
    reports;
  * "no run, resume or sweep path reaches the fetch" sits beside a throwaway
    root whose run path reaches it through a module between, which the same
    graph scan reports;
  * "a filing records no encoded copy" sits beside an older issue's body,
    whose copy the same reading finds;
  * "an item carrying neither the key marker nor a copy answers with no
    brief" sits beside the same item with its key marker intact, and beside
    it carrying an older issue's copy, each of which answers with a brief;
  * "the dedupe summary carries none of the harness's markers" sits beside
    the issue it was read from, which carries each of them;
  * "a failure to read the issue is a refusal that says so" sits beside the
    same fetch against a tracker that reads it, which answers with the brief;
  * "the backgrounded child is gone, and wrote nothing" sits beside the same
    child spawned by a command that answers normally, which is seen still in
    the process table once its leader has answered -- the predicate the kill
    case negates, holding where the group was not killed -- and which then
    writes its marker.

Every command driven as a `filed_query_command` here is a file this module or
`tests/test_filed_query.py` wrote, and `fixture_command_problems` is what makes
that a checked property rather than a habit. Nothing here invokes a model or
reaches a network: the adapter is run against the fake `gh` named in the
environment.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
from pathlib import Path

import pytest

import conftest
from conftest import (  # the shared kill bounds and helpers, from their one home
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
from test_filed_query import (  # noqa: F401 - shared fixtures and idioms
    ASKED,
    FAIL_VARIABLE,
    ISSUE_VIEW_CALL,
    PATH_MARKER,
    QUERY_JOB,
    REPO_ROOT,
    STUB_ENVIRONMENT,
    SYNC_JOB,
    bodies,
    declared_enum,
    exits,
    file_through_the_adapter,
    fixture_command,
    fixture_file,
    ledger_state,
    planted_root,
    prints_prose_beside_the_document,
    sleeps_forever,
    sources_importing,
    spawns_a_child,
    stub_tracker,
    unlaunchable,
    waited_for,
)

from test_the_assist_agent_files_a_brief import imported_modules

import brief_fetch
import filed_query
import github_tracker
import launching
import harness_config
import outbox_sweep
import own_brief
import plan_approval
import plan_validation
import schema_validator
import story_coordinator
import tracker
import tracker_jobs
import watch

#: What the modules say about themselves, read off them so this file names no
#: key, bound or schema of its own.
COMMAND_KEY = filed_query.COMMAND_KEY
TIMEOUT_KEY = filed_query.TIMEOUT_KEY
MAX_ITEMS_KEY = filed_query.MAX_ITEMS_KEY
MAX_STDOUT_BYTES = filed_query.MAX_STDOUT_BYTES
MAX_TEXT_LENGTH = filed_query.MAX_TEXT_LENGTH
ENVELOPE_SCHEMA = brief_fetch.ENVELOPE_SCHEMA
BRIEF_SCHEMA = brief_fetch.BRIEF_SCHEMA

#: The entry point the fetch is reached from, as `sources_importing` reports a
#: path. Derived from the module's own location rather than spelled twice.
FETCH_MODULE = Path(brief_fetch.__file__).stem
PLANNING_ENTRY_POINT = str(Path("scripts") / "l5-plan")


# --------------------------------------------------------------------------
# The workflows this module builds
#
# A harness root carrying definitions this repository does not ship, because
# which names a brief may name is the input to every assertion below about
# what is refused -- and reading the shipped set here would turn a deployment
# fact into something this module enforces.
# --------------------------------------------------------------------------

PLANNED_UNDER = "answering-workflow"
ALSO_DEFINED = "preserving-workflow"
#: A name no harness root this module builds carries.
UNDEFINED_WORKFLOW = "cartographer-workflow"


def built_workflow(name: str) -> dict:
    """One definition a harness root can hold, carrying what it must."""
    return conftest.build_workflow(
        conftest.workflow_stage(name=f"{name}-writing"),
        conftest.workflow_stage(name=conftest.VERIFYING_STAGE),
        name=name,
    )


@pytest.fixture
def harness(tmp_path) -> Path:
    """A harness root holding two definitions and nothing this repository ships.

    Its `schemas/` is linked at the shipped inventory by
    `materialize_workflow`, which is correct: a brief is held to the schema
    this harness ships, and that schema is the subject of the assertions that
    name it. What is fixture here is the *workflow* set.
    """
    root = tmp_path / "harness"
    for name in (PLANNED_UNDER, ALSO_DEFINED):
        conftest.materialize_workflow(built_workflow(name), root)
    return root


# --------------------------------------------------------------------------
# The brief a command answers with
# --------------------------------------------------------------------------

def a_brief(**overrides) -> dict:
    """One brief as a tracker would hand it back.

    It carries every field the brief schema requires and both optional lists,
    so "the request carries the paths and the not-in-scope" is answerable from
    what came back. `overrides` is how a case states the one field it is about.
    Its kind and its scale values are declared ones, taken from the schema the
    fetch holds a brief to rather than typed out here.
    """
    brief = {
        "title": "the parser drops the last token",
        "slug": "parser-drops-last-token",
        "body": "The reader stops one token early; see src/parser.py:118.",
        "category": declared_enum("category")[0],
        "severity": declared_enum("severity")[-1],
        "confidence": declared_enum("confidence")[-1],
        "effort": declared_enum("effort")[0],
        "workflow": PLANNED_UNDER,
        "paths": ["src/parser.py", "src/reader.py"],
        "not_in_scope": ["rewriting the tokenizer"],
    }
    brief.update(overrides)
    return brief


#: Keys of three different shapes, none of which the harness may resolve,
#: normalize, join against a root or decide anything from.
KEYS = {
    "a url": "https://tracker.invalid/issues/17",
    "a repository-relative path": ".harness/briefs/parser-drops-last-token.md",
    "a hex digest": "9f2c1d8ab3e04f5c9d7e6a1b2c3d4e5f60718293",
}
ONE_KEY = KEYS["a url"]


def answering(directory: Path, document: dict | str, *,
              name: str = "answers-a-brief.sh") -> Path:
    """A command that prints one document and exits zero.

    The document is written to a file beside the script and printed with
    `cat`, so nothing about the answer depends on a shell's quoting.
    """
    text = document if isinstance(document, str) else json.dumps(document)
    body = fixture_file(directory, f"{name}.document", text, executable=False)
    return fixture_command(directory, name, f'cat "{launching.posix_path(body)}"\n')


def with_a_brief(directory: Path, brief: dict, **kwargs) -> Path:
    return answering(directory, {"brief": brief}, **kwargs)


def recording(directory: Path, transcript: Path, brief: dict | None = None,
              *, name: str = "records-the-question.sh") -> Path:
    """A command that writes what it read on stdin, then answers.

    It answers both questions the same way -- with the document below -- so
    what a caller reads back is not what distinguishes the two questions; the
    transcript is.
    """
    answer = json.dumps({"brief": brief} if brief is not None else {})
    body = fixture_file(directory, f"{name}.document", answer, executable=False)
    return fixture_command(
        directory, name,
        f'cat > "{launching.posix_path(transcript)}"\n'
        f'cat "{launching.posix_path(body)}"\n')


def fetched(command, tmp_path: Path, harness: Path, key: str = ONE_KEY,
            **overrides) -> brief_fetch.Fetched:
    """One brief-fetch question put to `command`, from a root this test owns."""
    config = {COMMAND_KEY: conftest.fake_command(command), **overrides}
    return brief_fetch.fetch(key, config, tmp_path, harness)


def refused(answer: brief_fetch.Fetched) -> bool:
    return (answer.brief is None and answer.fetched is False
            and bool(answer.reason))


# ==========================================================================
# 1. The question the command is asked
# ==========================================================================


def read_one_document(transcript: Path) -> dict:
    """What the command read on stdin, required to be one JSON document.

    `raw_decode` must consume all of it, so a second document or a trailing
    line is reported here rather than parsed past.
    """
    read = transcript.read_text(encoding="utf-8")
    question, consumed = json.JSONDecoder().raw_decode(read)
    assert read[consumed:].strip() == "", read
    return question


def test_the_fetch_asks_one_json_document_carrying_the_key_and_no_paths(
        tmp_path, harness):
    """Observed at the command, not inferred from the call.

    Its control is the test below: the same fake, asked the dedupe question,
    records a document carrying the paths and no key -- so the absence here is
    the fetch's question rather than a transcript nothing writes to.
    """
    transcript = tmp_path / "the-question"
    answer = fetched(recording(tmp_path / "fake", transcript, a_brief()),
                     tmp_path, harness)

    assert answer.fetched is True, answer.reason
    assert read_one_document(transcript) == {"key": ONE_KEY}


def test_the_dedupe_question_is_what_it_was_and_carries_no_key(tmp_path,
                                                              harness):
    """The other half of the same fake: neither question changed the other.

    Driven through `filed_query.query`, which is the caller the dedupe
    question belongs to, so what is compared is the document each caller
    actually sends.
    """
    for_dedupe = tmp_path / "dedupe-question"
    for_fetch = tmp_path / "fetch-question"
    command = recording(tmp_path / "fake", for_dedupe, name="dedupe.sh")

    filed_query.query(ASKED, {COMMAND_KEY: conftest.fake_command(command)}, target_root=tmp_path)
    asked_for_dedupe = read_one_document(for_dedupe)

    fetching = recording(tmp_path / "fake", for_fetch, a_brief(),
                         name="fetch.sh")
    fetched(fetching, tmp_path, harness)
    asked_for_fetch = read_one_document(for_fetch)

    assert asked_for_dedupe == {"paths": list(ASKED)}
    assert asked_for_fetch == {"key": ONE_KEY}
    assert "key" not in asked_for_dedupe
    assert "paths" not in asked_for_fetch


@pytest.mark.parametrize("shape", sorted(KEYS))
def test_every_shape_of_key_reaches_the_command_verbatim(shape, tmp_path,
                                                         harness):
    """The key is opaque: nothing resolves it, normalizes it, joins it against
    a root or decides anything from whether it looks like a URI. What arrived
    is read off the command's own transcript rather than off the call."""
    key = KEYS[shape]
    transcript = tmp_path / "the-question"
    answer = fetched(recording(tmp_path / "fake", transcript, a_brief()),
                     tmp_path, harness, key=key)

    assert answer.fetched is True, answer.reason
    assert read_one_document(transcript) == {"key": key}


def test_a_key_that_looks_like_a_path_is_not_joined_against_the_root(
        tmp_path, harness):
    """The relative-path key names nothing on disk, and the fetch neither
    creates it nor requires it: whether a key resolves is the answering
    command's judgement, and here it answers."""
    key = KEYS["a repository-relative path"]
    answer = fetched(with_a_brief(tmp_path / "fake", a_brief()), tmp_path,
                     harness, key=key)

    assert answer.fetched is True, answer.reason
    assert not (tmp_path / key).exists()


# ==========================================================================
# 2. The whole brief comes back
# ==========================================================================


def test_the_brief_comes_back_exactly_as_the_command_answered(tmp_path,
                                                              harness):
    brief = a_brief()
    answer = fetched(with_a_brief(tmp_path / "fake", brief), tmp_path, harness)

    assert answer.reason == ""
    assert answer.brief == brief


def test_a_body_past_the_dedupe_per_field_bound_comes_back_whole(tmp_path,
                                                                 harness):
    """No per-field bound shortens a fetched brief, because a truncated brief
    is a brief that plans wrong.

    Its control is the second half: the same text carried by the *dedupe*
    answer is cut to the opening an item carries -- so the whole body here is
    this question being unbounded rather than a bound that never fires. The
    body is past that length and past the bound every other text of an item
    is held to, so neither reaches it.
    """
    long_body = "b" * (max(MAX_TEXT_LENGTH, tracker.ITEM_SUMMARY_LENGTH) + 1)
    brief = a_brief(body=long_body)

    answer = fetched(with_a_brief(tmp_path / "fetching", brief), tmp_path,
                     harness)

    assert answer.fetched is True, answer.reason
    assert answer.brief["body"] == long_body
    assert long_body in brief_fetch.render(answer.brief, ONE_KEY)

    shortened = filed_query.query(
        ASKED,
        {COMMAND_KEY: conftest.fake_command(answering(
            tmp_path / "dedupe",
            {"items": [{"key": ONE_KEY, "title": "t", "summary": long_body}]},
            name="dedupe-answer.sh"))},
        target_root=tmp_path)
    assert shortened.answered is True, shortened.reason
    assert shortened.items[0].summary == long_body[:tracker.ITEM_SUMMARY_LENGTH]


# ==========================================================================
# 3. Every way of not having a brief
# ==========================================================================


def ways_of_refusing(tmp_path: Path, harness: Path
                     ) -> dict[str, brief_fetch.Fetched]:
    """Every failure the story names, each put to the fetch for real.

    Built as a mapping rather than as a parametrization so the refusals can
    also be compared with one another below: what separates them is the reason
    each gives, and a repair that collapsed two of them into one string would
    pass every assertion made about them individually.
    """
    answering_command = with_a_brief(tmp_path / "fine", a_brief())
    return {
        "an empty key": fetched(answering_command, tmp_path, harness, key=""),
        "no configured command": brief_fetch.fetch(ONE_KEY, {}, tmp_path,
                                                   harness),
        "a refused configuration": fetched(
            answering_command, tmp_path, harness, **{TIMEOUT_KEY: "soon"}),
        "a command that cannot be launched": fetched(
            unlaunchable(tmp_path), tmp_path, harness),
        "a non-zero exit": fetched(
            exits(tmp_path / "failing", 1, "the tracker refused the read"),
            tmp_path, harness),
        "a timeout": fetched(
            sleeps_forever(tmp_path / "sleeping"), tmp_path, harness,
            **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)}),
        "prose beside the document": fetched(
            prints_prose_beside_the_document(tmp_path / "noisy"), tmp_path,
            harness),
        "an answer failing the envelope": fetched(
            answering(tmp_path / "envelope", {"brief": "not an object"},
                      name="bad-envelope.sh"), tmp_path, harness),
        "a key that did not resolve": fetched(
            answering(tmp_path / "unresolved", {}, name="no-brief.sh"),
            tmp_path, harness),
        "a brief failing its schema": fetched(
            with_a_brief(tmp_path / "malformed", a_brief(severity="bad"),
                         name="malformed-brief.sh"), tmp_path, harness),
        "a workflow with no definition": fetched(
            with_a_brief(tmp_path / "undefined",
                         a_brief(workflow=UNDEFINED_WORKFLOW),
                         name="undefined-workflow.sh"), tmp_path, harness),
    }


def test_every_way_of_not_having_a_brief_returns_a_refusal_and_raises_on_none(
        tmp_path, harness):
    """The fetch raises on nothing: every failure comes back carrying its own
    reason, so the caller decides what a refusal is worth."""
    for way, answer in ways_of_refusing(tmp_path, harness).items():
        assert isinstance(answer, brief_fetch.Fetched), way
        assert refused(answer), (way, answer)


def test_each_way_of_not_having_a_brief_says_which_way_it_was(tmp_path,
                                                              harness):
    """"No brief" is not the whole answer; which way it was is.

    The reasons are required to be distinct from one another, so a repair that
    funnelled two ways into one string is reported here even though every
    assertion about them individually would still hold.
    """
    answers = ways_of_refusing(tmp_path, harness)
    reasons = [answer.reason for answer in answers.values()]
    assert len(set(reasons)) == len(reasons), reasons


#: What each way's reason must name, so a developer reading it can tell which
#: way it was. One table over one set of answers rather than a parametrization,
#: because rebuilding every fake per case would spawn each command once per
#: assertion.
NAMES_ITS_WAY = {
    "an empty key": "empty key",
    "no configured command": COMMAND_KEY,
    "a refused configuration": TIMEOUT_KEY,
    "a command that cannot be launched": "could not be launched",
    "a non-zero exit": "exited 1",
    "a timeout": str(KILL_BOUND_SECONDS),
    "prose beside the document": "not a single JSON document",
    "an answer failing the envelope": ENVELOPE_SCHEMA,
    "a key that did not resolve": "did not resolve",
    "a brief failing its schema": BRIEF_SCHEMA,
    "a workflow with no definition": UNDEFINED_WORKFLOW,
}


def test_every_refusal_names_the_way_it_was(tmp_path, harness):
    answers = ways_of_refusing(tmp_path, harness)
    assert set(answers) == set(NAMES_ITS_WAY)
    for way, expected in NAMES_ITS_WAY.items():
        assert expected in answers[way].reason, (way, answers[way].reason)


def test_an_answer_carrying_no_brief_is_worded_as_the_key_not_resolving(
        tmp_path, harness):
    """A command that ran and looked has said something a command that never
    ran has not, and the two are told apart from what each refusal says."""
    answers = ways_of_refusing(tmp_path, harness)
    unresolved = answers["a key that did not resolve"].reason
    unreachable = answers["a command that cannot be launched"].reason

    assert ONE_KEY in unresolved
    assert unresolved != unreachable
    assert "could not be launched" not in unresolved


def test_an_empty_key_is_refused_without_the_command_being_asked(tmp_path,
                                                                harness):
    """The one refusal made without asking, because there is nothing to ask
    about. Its control is the second half: the same command asked a non-empty
    key does record a question, so the missing transcript is the refusal
    rather than a fake that never writes one."""
    transcript = tmp_path / "the-question"
    command = recording(tmp_path / "fake", transcript, a_brief())

    for nothing_to_ask_about in ("", "   "):
        answer = fetched(command, tmp_path, harness, key=nothing_to_ask_about)
        assert refused(answer), repr(nothing_to_ask_about)
        assert "empty key" in answer.reason
        assert not transcript.exists(), repr(nothing_to_ask_about)

    assert fetched(command, tmp_path, harness).fetched is True
    assert transcript.exists()


@pytest.mark.parametrize(
    "field", schema_validator.load_schema(BRIEF_SCHEMA)["required"])
def test_a_malformed_brief_is_refused_naming_the_field_that_failed(
        field, tmp_path, harness):
    """Named by field rather than by shape, which is why the envelope types the
    brief only as an object. Every field the brief schema requires is dropped
    in turn, read off the schema rather than chosen here. Its control is the
    same brief unmodified, which fetches."""
    brief = a_brief()
    brief.pop(field)

    answer = fetched(with_a_brief(tmp_path / "malformed", brief), tmp_path,
                     harness)

    assert refused(answer)
    assert field in answer.reason, answer.reason
    assert fetched(with_a_brief(tmp_path / "whole", a_brief(),
                                name="whole-brief.sh"),
                   tmp_path, harness).fetched is True


def test_a_brief_naming_an_undefined_workflow_is_refused_listing_the_defined(
        tmp_path, harness):
    """The acceptable set is the definitions the harness holds, so the refusal
    can list them beside the name it refused."""
    answer = fetched(with_a_brief(tmp_path / "undefined",
                                  a_brief(workflow=UNDEFINED_WORKFLOW)),
                     tmp_path, harness)

    assert refused(answer)
    assert UNDEFINED_WORKFLOW in answer.reason
    for defined in harness_config.workflow_names(harness):
        assert defined in answer.reason, defined


def test_a_third_workflow_becomes_plannable_by_shipping_a_definition(
        tmp_path, harness):
    """The control for the refusal above, and the property the derivation buys:
    the same brief, the same command, and one definition written into the root
    between the two calls."""
    command = with_a_brief(tmp_path / "third",
                           a_brief(workflow=UNDEFINED_WORKFLOW))
    assert refused(fetched(command, tmp_path, harness))

    conftest.materialize_workflow(built_workflow(UNDEFINED_WORKFLOW), harness)

    answer = fetched(command, tmp_path, harness)
    assert answer.fetched is True, answer.reason
    assert answer.brief["workflow"] == UNDEFINED_WORKFLOW


# ==========================================================================
# 4. The bounded run is written once and called twice
# ==========================================================================


def bounded_reasons(command, tmp_path: Path, harness: Path,
                    **overrides) -> tuple[str, str]:
    """What each caller says about the same command overrunning the same bound.

    The pair is the assertion: the reason the dedupe query gives has to be
    carried in the reason the fetch gives, which is what one shared run means
    and what two spellings of one bound could not satisfy.
    """
    fetch = fetched(command, tmp_path, harness, **overrides)
    query = filed_query.query(
        ASKED, {COMMAND_KEY: conftest.fake_command(command), **overrides}, target_root=tmp_path)
    return fetch.reason, query.reason


def test_the_fetch_obeys_the_stdout_bound_the_dedupe_query_obeys(tmp_path,
                                                                 harness):
    """A document truncated mid-token is not a document, whichever question it
    answers. The fake's answer is a *valid* fetched-brief document; the only
    thing wrong with it is its size."""
    oversized = json.dumps({"brief": a_brief(body="x" * MAX_STDOUT_BYTES)})
    assert len(oversized) > MAX_STDOUT_BYTES
    command = answering(tmp_path / "oversized", oversized,
                        name="oversized.sh")

    fetch_reason, query_reason = bounded_reasons(command, tmp_path, harness)

    assert str(MAX_STDOUT_BYTES) in fetch_reason
    assert query_reason in fetch_reason


def test_the_fetch_obeys_the_timeout_the_dedupe_query_obeys(tmp_path, harness):
    """The kill is observed rather than the argument asserted: the command was
    asked to sleep for far longer than the ceiling, so a call that returned
    inside it can only have returned because the command was killed."""
    command = sleeps_forever(tmp_path / "sleeping")

    started = time.monotonic()
    answer = fetched(command, tmp_path, harness,
                     **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)})
    elapsed = time.monotonic() - started

    assert refused(answer)
    assert str(KILL_BOUND_SECONDS) in answer.reason
    assert elapsed < KILL_CEILING_SECONDS, elapsed
    assert elapsed < LONGER_THAN_ANY_BOUND

    fetch_reason, query_reason = bounded_reasons(
        command, tmp_path, harness, **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)})
    assert query_reason in fetch_reason


# Kept off Windows: what reaches the children is the process group the
# platform layer's process tree kills, which is its POSIX half. Its Windows
# half, a job object, has tests of its own in
# tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py, and
# a fetch killed at its bound is refused on every system by
# test_the_fetch_obeys_the_timeout_the_dedupe_query_obeys above.
@conftest.posix_only(
    "process_tree",
    "the fetch's command is killed as a process group, and its backgrounded "
    "child is asked after by its POSIX pid")
def test_the_fetchs_kill_reaches_the_children_the_command_spawned(tmp_path,
                                                                  harness):
    """The command is killed as a process group here too, so its children go
    with it.

    Decided by the process table rather than by waiting, the way the dedupe
    query's own case is: the child's pid is polled out of it, so a kill that
    lands in a millisecond costs a millisecond, and a slower machine only
    makes the pid's absence more certain rather than less. The bound is the
    spawn bound rather than the kill bound the timeout case above uses,
    because this case needs the command to have backgrounded its child before
    the kill arrives, and a run in which it had not reports inconclusive
    through conftest's `spawned_child_pid` rather than deciding on nothing.

    The marker means something only where the kill landed before the child's
    sleep could end, and the fetch is timed so that can be known: a fetch
    that came back inside the sleep killed the group inside it, since the
    child starts after the fetch is asked and the kill is sent before it
    returns. A fetch the machine held past the sleep reports inconclusive
    through conftest's `the_kill_landed_before_the_child_could_write`
    rather than reading a marker the child may have written before the kill
    arrived.

    The absence is controlled below rather than beside itself: the same child,
    spawned by a command that is not killed, is seen still running once its
    leader has answered, and does write its marker -- so a pid that is gone
    and a marker that never appears are facts about the kill rather than about
    a child that was never going to be there or to write.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    command = spawns_a_child(
        tmp_path / "killed", marker, name="killed-leader.sh",
        then=f"sleep {LONGER_THAN_ANY_BOUND}\n", child_pid=child_pid)

    started = time.monotonic()
    answer = fetched(command, tmp_path, harness,
                     **{TIMEOUT_KEY: str(SPAWN_BOUND_SECONDS)})
    came_back_after = time.monotonic() - started

    assert refused(answer)
    pid = spawned_child_pid(child_pid)
    the_kill_landed_before_the_child_could_write(came_back_after)
    assert wait_until(lambda: not alive(pid)), (
        f"the child {pid} of the killed command was still running once the "
        f"fetch had come back")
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
def test_the_same_child_writes_its_marker_when_its_leader_answers(tmp_path,
                                                                  harness):
    """The control for the absences above.

    The leader answers and exits normally, and its child is then seen still in
    the process table: the predicate the kill case negates, shown holding for
    a group that was not killed. Asserted as the exact negation of the kill
    case's conjunction -- the child still there, or already finished with its
    marker left behind -- rather than as `alive` alone, because the child's
    sleep is a duration and not a hold: a machine slow enough that the sleep
    ran out between the leader's exit and this line has a child that
    finished, which is not a kill. What neither side admits is the one thing
    a kill leaves, a child gone with nothing written. The marker is then
    waited for as before, which is what a poll is for: a presence.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    document = fixture_file(tmp_path / "surviving", "answer.document",
                            json.dumps({"brief": a_brief()}), executable=False)
    command = spawns_a_child(
        tmp_path / "surviving", marker, name="surviving-leader.sh",
        then=f'cat "{document}"\n', child_pid=child_pid)

    answer = fetched(command, tmp_path, harness)

    assert answer.fetched is True, answer.reason
    # Read rather than reported through `spawned_child_pid`: the leader ran to
    # its answer, so a pid it did not record is a failure and not a
    # precondition the machine withheld.
    pid = int(child_pid.read_text(encoding="utf-8").strip())
    assert alive(pid) or marker.exists(), (
        f"the child {pid} was gone with nothing written once its leader had "
        f"answered and exited, which is what a group kill leaves and what "
        f"this control exists to show a normal answer does not")
    assert waited_for(marker, PATIENCE_SECONDS), \
        "the child never writes its marker, so its absence above proves nothing"


# ==========================================================================
# 5. The fetch refuses where the dedupe query absorbs
# ==========================================================================


def test_the_query_stays_total_over_the_commands_the_fetch_refuses(tmp_path,
                                                                   harness):
    """Two callers of one run, and the difference between them is deliberate.

    Every command that makes the fetch refuse is put to `filed_query.query`,
    which must come back with an answer rather than an exception, carrying no
    items, `answered` false and a reason -- its contract before this story and
    after it. A failed query costs dedupe and costs nothing else; a failed
    fetch refuses the invocation a developer asked for.
    """
    commands = {
        "unlaunchable": unlaunchable(tmp_path),
        "non-zero exit": conftest.fake_command(exits(tmp_path / "failing", 1, "refused")),
        "prose beside the document": conftest.fake_command(
            prints_prose_beside_the_document(tmp_path / "noisy")),
        "not this shape": conftest.fake_command(answering(tmp_path / "shape", {"brief": {}},
                                               name="brief-not-items.sh")),
    }
    for way, command in commands.items():
        answer = filed_query.query(ASKED, {COMMAND_KEY: command},
                                   target_root=tmp_path)
        assert isinstance(answer, filed_query.Answer), way
        assert answer.items == (), way
        assert answer.answered is False, way
        assert answer.reason, way

        assert refused(fetched(command, tmp_path, harness)), way


def test_a_command_answering_both_questions_serves_dedupe_and_the_fetch(
        tmp_path, harness):
    """The control for the totality above: the same seam, asked two questions
    it can answer, answers both -- so the silence above is the failure rather
    than a query that no longer works at all."""
    brief = a_brief()
    dedupe = filed_query.query(
        ASKED,
        {COMMAND_KEY: conftest.fake_command(answering(
            tmp_path / "dedupe",
            {"items": [{"key": ONE_KEY, "title": brief["title"]}]},
            name="items.sh"))},
        target_root=tmp_path)

    assert dedupe.answered is True, dedupe.reason
    assert [item.key for item in dedupe.items] == [ONE_KEY]
    assert fetched(with_a_brief(tmp_path / "fetch", brief), tmp_path,
                   harness).brief == brief


# ==========================================================================
# 6. The shape a command answers with
# ==========================================================================


def envelope_schema() -> dict:
    return schema_validator.load_schema(ENVELOPE_SCHEMA)


def test_the_envelope_is_registered_and_loads_under_the_name_the_module_uses():
    assert ENVELOPE_SCHEMA in schema_validator.shipped_schemas()
    assert "brief" in envelope_schema()["properties"]


def test_an_answer_with_a_brief_and_an_answer_with_none_both_satisfy_it():
    """The property the optional field buys: a command that looked and found
    nothing has answered, and its answer is not a malformed one."""
    assert schema_validator.validate({"brief": a_brief()},
                                     envelope_schema()) == []
    assert schema_validator.validate({}, envelope_schema()) == []


@pytest.mark.parametrize("instance", [
    pytest.param({"brief": "the parser drops the last token"}, id="brief-is-text"),
    pytest.param({"brief": [a_brief()]}, id="brief-is-a-list"),
    pytest.param({"brief": None}, id="brief-is-null"),
])
def test_an_answer_whose_brief_is_not_an_object_is_refused(instance):
    assert schema_validator.validate(instance, envelope_schema())


def test_a_brief_is_held_to_the_brief_schema_and_to_no_second_shape():
    """There is one definition of what a brief is: the envelope says only that
    it is an object, and the brief schema is what decides the rest.

    Driven as the pair the module drives: a brief the envelope accepts and the
    brief schema refuses is refused, which is what makes the second validation
    load-bearing rather than decorative.
    """
    missing_a_field = a_brief()
    missing_a_field.pop("workflow")

    assert schema_validator.validate({"brief": missing_a_field},
                                     envelope_schema()) == []
    assert schema_validator.validate(
        missing_a_field, schema_validator.load_schema(BRIEF_SCHEMA))


# ==========================================================================
# 7. What renders the brief as a request
# ==========================================================================


def test_the_rendered_request_carries_the_briefs_own_prose(tmp_path):
    """The planner receives the evidence rather than a paraphrase of it."""
    brief = a_brief()
    rendered = brief_fetch.render(brief, ONE_KEY)

    assert brief["title"] in rendered
    assert brief["body"] in rendered
    for path in brief["paths"]:
        assert path in rendered, path
    for one in brief["not_in_scope"]:
        assert one in rendered, one


def test_the_rendered_request_carries_the_key_and_the_instruction_to_record_it(
):
    """The prose half of the traceability: the brief is not written into the
    artifact, and its key is named in the description as prose beside the
    canonical key and label l5-plan records on it."""
    rendered = brief_fetch.render(a_brief(), ONE_KEY)

    assert ONE_KEY in rendered
    assert re.search(r"(?i)record", rendered), rendered
    assert re.search(r"(?i)description", rendered), rendered


def test_a_brief_carrying_neither_optional_list_renders_without_their_headings(
):
    """The control for the render above: with the lists, their headings are
    there; without them the block carries neither, rather than an empty
    heading a planner would read as a statement."""
    bare = {"title": "the parser drops the last token",
            "body": "The reader stops one token early.",
            "workflow": PLANNED_UNDER}
    without = brief_fetch.render(bare, ONE_KEY)
    with_both = brief_fetch.render(a_brief(), ONE_KEY)

    assert "src/parser.py" in with_both
    assert "rewriting the tokenizer" in with_both
    assert "src/parser.py" not in without
    assert "rewriting the tokenizer" not in without
    assert bare["title"] in without
    assert bare["body"] in without


# ==========================================================================
# 8. Who reaches the fetch
# ==========================================================================


def test_the_fetch_is_imported_by_the_planning_entry_point_the_lookup_and_the_own_brief_alone(
):
    """The brief is a plan-time input; the lookup asks only for its key, and so
    does the module that resolves the key of a brief a story filed for itself.

    An exact set equality in both directions over `orchestration/` and
    `scripts/`: the planning entry point, which plans from the brief, the
    lookup, which reaches the fetch question for the canonical key alone, and
    the story's own brief, which reaches it for the canonical key of the
    reference its brief landed under, are the only importers, so another
    importer fails here and any one that stopped importing fails here too. The
    lookup in turn is imported by what resolves a typed key and by nothing
    else — the run and the status listing, since story-268 the planning entry
    point, whose --resume reaches a kept session's story through the lookup as
    l5-run does and which already imports the fetch, and since story-313
    l5-watch, which refuses a malformed key through it, and the module behind
    l5-watch, which resolves the story it is told to follow through it — and
    the story's own brief by the approval places — the planning script and
    the run-time approval it shares with `l5-run` — by the plan-time check
    that composes its brief, and by `l5-run`, which makes the completion
    attempt after a run. That is what makes "no coordinator, run, resume or
    sweep path reaches the fetch" a fact about the whole graph: a module a run
    reaches cannot reach either without appearing here, and which of these a
    run can reach is the import-graph test below.

    Its control is beside it, where the same scan over a throwaway root with an
    importer planted in it reports that importer.
    """
    lookup = str(Path("orchestration") / "story_lookup.py")
    resolver = str(Path("orchestration") / Path(own_brief.__file__).name)
    assert sources_importing(FETCH_MODULE, REPO_ROOT) == {
        PLANNING_ENTRY_POINT, lookup, resolver}
    assert sources_importing(Path(lookup).stem, REPO_ROOT) == {
        PLANNING_ENTRY_POINT,
        str(Path("scripts") / "l5-run"),
        str(Path("scripts") / "l5-status"),
        str(Path("scripts") / "l5-watch"),
        str(Path("orchestration") / Path(watch.__file__).name),
    }
    assert sources_importing(Path(resolver).stem, REPO_ROOT) == {
        PLANNING_ENTRY_POINT,
        str(Path("scripts") / "l5-run"),
        str(Path("orchestration") / Path(plan_approval.__file__).name),
        str(Path("orchestration") / Path(plan_validation.__file__).name),
    }


#: Where a run, a resume and a sweep start: the module `run_story` and its
#: resume and completion live in, and the module both of the run's sweeps go
#: through.
RUN_PATHS = (Path(story_coordinator.__file__).stem,
             Path(outbox_sweep.__file__).stem)


def modules_reached_from(start: str, root: Path) -> set[str]:
    """Every module under `root`'s `orchestration/` that `start` imports,
    directly or through another, wherever in a module the import stands — a
    function body's import is a path a call can take."""
    available = {path.stem: path
                 for path in (root / "orchestration").glob("*.py")}
    reached: set[str] = set()
    waiting = [start]
    while waiting:
        name = waiting.pop()
        if name in reached or name not in available:
            continue
        reached.add(name)
        waiting.extend(imported_modules(
            available[name].read_text(encoding="utf-8")))
    return reached


def test_no_run_resume_or_sweep_path_reaches_the_fetch_or_the_own_brief():
    """A story's key is resolved only by what the two entry points call
    outside `run_story`: neither the fetch nor the module that files and links
    a story's own brief is among the modules the coordinator or the sweep
    reaches, however indirectly. The scan is shown reaching what each start
    imports, so an empty intersection is about the graph rather than about a
    scan that reached nothing."""
    resolver = Path(own_brief.__file__).stem
    for start in RUN_PATHS:
        reached = modules_reached_from(start, REPO_ROOT)
        assert start in reached and len(reached) > 1, (start, reached)
        assert {FETCH_MODULE, resolver}.isdisjoint(reached), (
            start, sorted({FETCH_MODULE, resolver} & reached))


def test_the_graph_scan_reports_the_fetch_reached_through_a_module_between(
        tmp_path):
    """The control for the disjointness above: a throwaway root whose run path
    imports, inside a function, a module that imports the fetch."""
    root = planted_root(tmp_path, "between.py", f"import {FETCH_MODULE}\n")
    start = RUN_PATHS[0]
    (root / "orchestration" / f"{start}.py").write_text(
        "def later():\n    import between\n", encoding="utf-8")
    (root / "orchestration" / f"{FETCH_MODULE}.py").write_text(
        "", encoding="utf-8")

    assert {"between", FETCH_MODULE} <= modules_reached_from(start, root)


def test_the_import_scan_reports_an_orchestration_importer_when_there_is_one(
        tmp_path):
    """The control for the equality above, in both import forms."""
    root = planted_root(
        tmp_path, "a_run_path.py",
        f"import {FETCH_MODULE}\n\n\ndef reach(key, config):\n"
        f"    return {FETCH_MODULE}.fetch(key, config)\n")
    assert sources_importing(FETCH_MODULE, root) == \
        {str(Path("orchestration") / "a_run_path.py")}

    other = planted_root(tmp_path / "from-form", "another_run_path.py",
                         f"from {FETCH_MODULE} import fetch\n")
    assert sources_importing(FETCH_MODULE, other) == \
        {str(Path("orchestration") / "another_run_path.py")}


def test_the_fetch_reads_no_configuration_key_of_its_own(tmp_path):
    """It resolves its settings through `filed_query.resolve_settings`, which
    is why `filed_query.py` remains the only source that reads the command key.

    Driven behaviourally rather than by reading the source: a configuration
    whose bounds are refused refuses the fetch too, which a module reading the
    key directly and skipping the resolution would not do.
    """
    settings, problem = filed_query.resolve_settings({TIMEOUT_KEY: "soon"})
    assert settings is None and TIMEOUT_KEY in problem

    answer = brief_fetch.fetch(
        ONE_KEY, {COMMAND_KEY: "a-command-nothing-here-runs",
                  TIMEOUT_KEY: "soon"}, tmp_path)
    assert refused(answer)
    assert TIMEOUT_KEY in answer.reason


# ==========================================================================
# 9. The GitHub adapter, and the payload it records
#
# The adapter is the subject here, run in this process as it ships. What it
# talks to is not: `gh` is the fake `tests/conftest.py` writes, named in the
# environment, so nothing reaches a network.
# ==========================================================================

#: The adapter's own name for the payload marker: what an issue filed before
#: story-304 carries its brief's encoded copy under, and what a fetch reads
#: such a copy back by.
PAYLOAD_MARKER = github_tracker.PAYLOAD_MARKER_PREFIX

#: The adapter's own name for the key marker: an issue carrying it holds a
#: brief, whether or not it carries an encoded copy.
KEY_MARKER = github_tracker.KEY_MARKER_PREFIX

#: The string a filed brief's payload has been recorded under since story-096,
#: written here rather than read out of the subject: the claim is that the
#: move into the harness left it alone, so a brief already filed can still be
#: fetched.
THE_PAYLOAD_MARKER_SINCE_STORY_096 = "l5-payload: "


def filed_back(brief: dict) -> dict:
    """`brief` as a fetch answers it once the adapter has filed it.

    Every part comes back as it was filed, except the list of what a story
    should leave alone: since story-304 a filing writes it into the issue's
    visible text, under the heading `tracker_jobs` states the words of, and a
    fetch answers it as part of the body. The layout — a blank line, the
    heading, a blank line and a bullet per entry — is worked out by hand for
    the brief given."""
    back = {name: value for name, value in brief.items() if name != "not_in_scope"}
    entries = brief.get("not_in_scope") or []
    if entries:
        bullets = "\n".join(f"- {one}" for one in entries)
        back["body"] = (f"{brief['body']}\n\n## {tracker_jobs.NOT_IN_SCOPE_HEADING}"
                        f"\n\n{bullets}")
    return back


def encoded_copy_line(payload: dict) -> str:
    """The line an issue filed before story-304 carries its whole brief on,
    encoded, under the marker those issues were written with."""
    encoded = base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    return tracker_jobs.marker_line(f"{THE_PAYLOAD_MARKER_SINCE_STORY_096}{encoded}")


def carrying_a_copy(body: str) -> list[str]:
    """Every line of `body` that carries an encoded copy of a brief."""
    return [line for line in body.splitlines() if PAYLOAD_MARKER in line]


def test_a_filing_records_no_encoded_copy_and_an_older_issues_copy_is_read_under_its_marker(
        tmp_path):
    """story-304: a brief filed now is held once, so no line of the issue
    records an encoded copy of it — and the marker the issues filed before it
    carry their copy under is still the one the adapter reads such a copy by.

    The absence's control is the same reading of an older issue's body, which
    finds the one line carrying its copy and decodes it to the brief it holds:
    so the reading sees a copy where one is, and the issue filed now carries
    none. The brief filed now still comes back from what the issue holds.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_brief()

    file_through_the_adapter(tmp_path, environment, key="brief-0",
                             payload=brief)

    assert PAYLOAD_MARKER == THE_PAYLOAD_MARKER_SINCE_STORY_096
    body = bodies(ledger)[0]
    assert carrying_a_copy(body) == []
    assert github_tracker.recorded_payload(body, PAYLOAD_MARKER) is None
    assert tracker_jobs.carries_key_marker(body, "brief-0")
    # The control: an older issue's body, the same brief's words and its
    # encoded copy, is seen carrying one, and the copy reads back whole.
    older = f"{brief['body']}\n\n{encoded_copy_line(brief)}"
    assert len(carrying_a_copy(older)) == 1
    assert github_tracker.recorded_payload(older, PAYLOAD_MARKER) == brief


def test_the_payload_marker_is_not_the_path_marker():
    """Two markers doing two jobs: one searchable per path, one carrying the
    whole payload. A pair that collapsed them would answer a path search with
    a payload."""
    assert github_tracker.PAYLOAD_MARKER_PREFIX != \
        github_tracker.PATH_MARKER_PREFIX
    assert github_tracker.PATH_MARKER_PREFIX == PATH_MARKER


def with_the_adapter(environment: dict, call, **also):
    """Run `call` with the fake tracker's environment in place, and `also` set
    beside it.

    The adapter is run by the harness's own seam in this process, which hands
    it this process's environment, so the fake's names have to be in it for
    the duration -- and out of it afterwards, whatever the call did.
    """
    previous = {name: os.environ.get(name) for name in also}
    os.environ.update({name: str(value) for name, value in also.items()})
    try:
        with conftest.tracker_environment(environment):
            return call()
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def the_adapter() -> dict:
    """The configuration the fetch is asked under: one naming the adapter."""
    return conftest.tracker_block()


def test_a_brief_filed_through_the_adapter_comes_back_whole(tmp_path, harness):
    """The round trip the story exists to close, driven end to end.

    The brief is filed by the adapter's sync job and fetched back through the
    harness's own fetch with the adapter configured, so what is asserted is a
    brief the adapter recorded and answered -- every field, including the
    ones a title and a body alone would have thrown away, and a body longer
    than the dedupe answer's per-field bound. Since story-304 the list of what
    a story should leave alone comes back in the body, under its heading
    (`filed_back`), rather than apart.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_brief(body="the evidence, at length. " * 400)
    assert len(brief["body"]) > MAX_TEXT_LENGTH
    url = file_through_the_adapter(tmp_path, environment,
                                   key="brief-1", payload=brief)

    answer = with_the_adapter(
        environment,
        lambda: brief_fetch.fetch(url, the_adapter(), tmp_path, harness))

    assert answer.fetched is True, answer.reason
    assert answer.brief == filed_back(brief)


def without_the_key_marker(state: dict) -> None:
    """The fake's first issue with its key marker's line taken out: an item
    filed by something other than the harness, or before it marked one."""
    issue = state["issues"][0]
    issue["body"] = "\n".join(line for line in issue["body"].splitlines()
                              if KEY_MARKER not in line)


def test_an_item_carrying_neither_the_key_marker_nor_a_copy_answers_that_the_key_did_not_resolve(
        tmp_path, harness):
    """An item filed by something else, carrying neither the key marker a
    filing writes nor an older issue's encoded copy: the adapter ran and
    looked, and there is nothing under that key.

    Its controls are the first and last halves here: the same item as filed,
    its key marker intact, answers with the brief, and the same item without
    its key marker but carrying an older issue's encoded copy answers with one
    too — so the refusal is the missing key marker and copy rather than an
    adapter that answers nothing.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_brief()
    url = file_through_the_adapter(tmp_path, environment,
                                   key="brief-2", payload=brief)
    assert all(KEY_MARKER in body for body in bodies(ledger))

    whole = with_the_adapter(
        environment,
        lambda: brief_fetch.fetch(url, the_adapter(), tmp_path, harness))
    assert whole.fetched is True, whole.reason

    # Read and written back through the shared shape rather than as a bare
    # list, because the fake's ledger holds a board beside the issues.
    conftest.rewrite_tracker_ledger(ledger, without_the_key_marker)
    assert not any(KEY_MARKER in body or PAYLOAD_MARKER in body for body in bodies(ledger))

    answer = with_the_adapter(
        environment,
        lambda: brief_fetch.fetch(url, the_adapter(), tmp_path, harness))

    assert refused(answer)
    assert "did not resolve" in answer.reason

    # The control: an older issue's encoded copy holds a brief on its own.
    def with_an_encoded_copy(state: dict) -> None:
        issue = state["issues"][0]
        issue["body"] = f"{issue['body']}\n{encoded_copy_line(brief)}"

    conftest.rewrite_tracker_ledger(ledger, with_an_encoded_copy)
    older = with_the_adapter(
        environment,
        lambda: brief_fetch.fetch(url, the_adapter(), tmp_path, harness))
    assert older.fetched is True, older.reason


def test_a_failure_to_read_the_issue_is_a_failure_to_answer(tmp_path, harness):
    """A tracker that could not be reached is not an issue with no brief.

    The fake refuses the read of the issue. The fetch is refused, and its
    reason does not say the key did not resolve — which is what an issue that
    was read and carries no payload is told, so the two are not confused. The
    control is the same fetch against a fake that reads the issue, which
    answers with the brief.
    """
    environment, _ledger = stub_tracker(tmp_path)
    brief = a_brief()
    url = file_through_the_adapter(tmp_path, environment,
                                   key="brief-4", payload=brief)

    answered = with_the_adapter(
        environment,
        lambda: brief_fetch.fetch(url, the_adapter(), tmp_path, harness))
    assert answered.fetched is True, answered.reason

    broken = with_the_adapter(
        environment,
        lambda: brief_fetch.fetch(url, the_adapter(), tmp_path, harness),
        **{FAIL_VARIABLE: ISSUE_VIEW_CALL})

    assert refused(broken)
    assert "did not resolve" not in broken.reason
    assert broken.reason != answered.reason


def test_the_adapter_answers_both_questions_and_neither_changed_the_other(
        tmp_path, harness):
    """One adapter, two questions.

    The dedupe question still answers with the item filed against the paths,
    and its summary is the opening of the body the fetch answers, the whole of
    it for a brief this short: none of the harness's own marker lines leak
    into it, though the issue carries them -- they are not prose a reader
    wants in a tracker summary. The fetch answers with the brief.
    """
    environment, ledger = stub_tracker(tmp_path)
    brief = a_brief()
    url = file_through_the_adapter(tmp_path, environment,
                                   key="brief-3", payload=brief)

    def both():
        dedupe = filed_query.query(brief["paths"], the_adapter(),
                                   target_root=tmp_path)
        fetch = brief_fetch.fetch(url, the_adapter(), tmp_path, harness)
        return dedupe, fetch

    dedupe, fetch = with_the_adapter(environment, both)

    assert dedupe.answered is True, dedupe.reason
    assert [item.key for item in dedupe.items] == [url]
    assert dedupe.items[0].title == brief["title"]
    assert set(dedupe.items[0].paths) == set(brief["paths"])

    assert fetch.fetched is True, fetch.reason
    assert fetch.brief == filed_back(brief)

    summary = dedupe.items[0].summary
    assert summary == fetch.brief["body"]
    for marker in (KEY_MARKER, PATH_MARKER, tracker_jobs.SLUG_MARKER_PREFIX,
                   tracker_jobs.CATEGORY_MARKER_PREFIX):
        # The control: the issue the summary was read from carries the marker.
        assert marker in bodies(ledger)[0], marker
        assert marker not in summary, marker
