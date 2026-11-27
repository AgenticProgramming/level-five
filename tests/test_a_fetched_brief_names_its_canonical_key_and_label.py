"""Independent validation for story-248: the tracker's answer names a brief's
canonical key and a display label, and planning records both on the story.

A key can be typed in more than one form — an issue's number, its web address
— and only the tracker knows they name one brief. So the fetch answer may carry
the canonical key the typed key resolved to and a one-line label for it, and a
story planned from a brief records that pair, which is what `l5-run` and
`l5-status` later find and name the story by. Written from the story's
acceptance criteria rather than from the implementation:

  * **the shape.** Which fields of an answer the resolution reads is observed
    rather than listed: an answer carrying a key and a label is resolved, then
    resolved again with each field taken out, and a field whose absence changes
    the resolution is one it reads. Each of those is required to be declared
    by the fetch answer's shape as an optional string beside the brief, and
    named in the configuration schema's account of the command, which must also
    say that `l5-run` and `l5-status` ask, and that a command answering neither
    leaves keys as typed.

  * **both shipped reference scripts.** The template and this repository's
    installed copy are each run as the configured command against the stub
    tracker `tests/test_filed_query.py` writes, for an issue the reference sync
    filed with its brief and for the same issue with the brief taken out of
    its body. Each must answer the issue's number as the key and `#` and that
    number as the label, either way — read back through the harness's own
    resolution, so nothing here names the answer's fields.

  * **what planning records.** A brief-driven `l5-plan` session against a
    command answering a canonical key unlike the typed one, and a label:
    approved, the committed artifact carries that pair and the session was
    handed the canonical key; rejected, the planning record holds the pair, and
    a run-time approval of that plan commits it. The control is the same
    session against a command answering no key, whose artifact carries the
    key as typed and no label. An artifact already carrying a key keeps it and
    gains no label, at planning and at the field's own writer.

The workflows a brief names and the stub sessions are the built ones the
planning fixtures in `tests/test_workflow_proposal.py` and
`tests/test_plan_commit.py` own; the field names are read off `brief_key`, the
configuration keys off `filed_query`, the schema names off `brief_fetch`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import brief_fetch
import brief_key
import command_words
import filed_query
import launching
import plan_approval
import schema_validator
import story_coordinator

import conftest
from test_brief_fetch import (  # noqa: F401 - shared fixtures and helpers
    a_brief as a_fetched_brief,
    declared_payload_marker,
    harness,
    script_text,
    with_the_reference_command,
)
from test_filed_query import (  # noqa: F401 - the stub tracker and both copies
    INSTALLED_SCRIPT,
    INTERPRETER,
    QUERY_JOB,
    TEMPLATE_SCRIPT,
    file_through_the_reference_sync,
    ledger_state,
    needs_jq,
    stub_tracker,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    REJECTS,
    RUN_QUESTION,
    next_reserved_id,
    run_l5_run,
    stories_relative,
)
from test_plan_commit import kept_worktree_in, writes
from test_plan_from_a_brief import (
    KEY,
    a_brief,
    answering_command,
    asking,
    configured,
    request_given,
)
from test_workflow_proposal import (  # noqa: F401 - fixtures used by name
    ADDING,
    APPROVES,
    CONFIRMS,
    invocations,
    plan_on_a_terminal,
    planning_harness,
    story_text,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_RUN = HARNESS_ROOT / "scripts" / "l5-run"
L5_STATUS = HARNESS_ROOT / "scripts" / "l5-status"

COMMAND_KEY = filed_query.COMMAND_KEY
TIMEOUT_KEY = filed_query.TIMEOUT_KEY
FIELD = brief_key.FIELD
LABEL_FIELD = brief_key.LABEL_FIELD

#: The canonical key and label the fake commands below answer. The key is not
#: the one `l5-plan` is given (`KEY`, a web address), so a story carrying it
#: can only have been given it by the command's answer.
CANONICAL = "item-17"
LABEL = "#17"


def answer_naming(canonical: str = CANONICAL, label: str = LABEL, **more) -> dict:
    """An answer naming a canonical key and a label, and whatever `more` adds.

    The answer is what a command says, and is this module's input."""
    return {"key": canonical, "label": label, **more}


# ==========================================================================
# 1. The shape of the answer and the account of the command
# ==========================================================================


def resolved_by(tmp_path: Path, answer: dict, name: str) -> brief_fetch.Resolved:
    command = answering_command(tmp_path / name, answer)
    return brief_fetch.resolve(KEY, {COMMAND_KEY: configured(command)}, tmp_path,
                               HARNESS_ROOT)


def fields_the_resolution_reads(tmp_path: Path) -> list[str]:
    """Every field of an answer the resolution reads, observed: a field whose
    removal changes what the answer resolves to."""
    whole = answer_naming()
    resolved = resolved_by(tmp_path, whole, "whole")
    assert (resolved.key, resolved.label) == (CANONICAL, LABEL), resolved
    read = []
    for name in whole:
        without = {key: value for key, value in whole.items() if key != name}
        if resolved_by(tmp_path, without, f"without-{name}") != resolved:
            read.append(name)
    return read


def test_the_resolution_reads_both_fields_of_the_answer(tmp_path):
    """What the two cases below are built on: both fields are read, so a shape
    declaring them is a shape declaring what the harness reads."""
    assert sorted(fields_the_resolution_reads(tmp_path)) == sorted(answer_naming())


def test_each_field_the_resolution_reads_is_declared_as_an_optional_string_beside_the_brief(
        tmp_path):
    shape = schema_validator.load_schema(brief_fetch.ENVELOPE_SCHEMA)
    properties = shape["properties"]
    read = fields_the_resolution_reads(tmp_path)
    assert read, "the resolution reads no field of the answer"
    for name in read:
        assert name in properties, (name, sorted(properties))
        assert name not in shape.get("required", []), name
    # Beside the brief rather than instead of it: an answer carrying a brief
    # and both fields, as the strings the command answers, satisfies the
    # shape, as one carrying only the brief does.
    assert schema_validator.validate(
        answer_naming(brief=a_fetched_brief()), shape) == []
    assert schema_validator.validate({"brief": a_fetched_brief()}, shape) == []


def description_of(key: str) -> str:
    return schema_validator.load_schema("harness-config")["properties"][key]["description"]


#: What the account of the command has to say about a command answering
#: neither field, in words.
LEFT_AS_TYPED = re.compile(r"(?i)exactly as typed")


def test_the_command_s_account_states_both_fields_the_runtime_ask_and_the_fallback(
        tmp_path):
    said = description_of(COMMAND_KEY)
    for name in fields_the_resolution_reads(tmp_path):
        assert f'"{name}"' in said, name
    for script in (L5_RUN, L5_STATUS):
        assert script.name in said, script.name
    assert LEFT_AS_TYPED.search(said), said


def test_the_bound_s_account_says_it_bounds_the_runtime_ask_too():
    said = description_of(TIMEOUT_KEY)
    for script in (L5_RUN, L5_STATUS):
        assert script.name in said, script.name


# ==========================================================================
# 2. Both shipped copies of the reference script
# ==========================================================================


COPIES = [pytest.param(INSTALLED_SCRIPT, id="installed"),
          pytest.param(TEMPLATE_SCRIPT, id="template")]


def the_query_of(script: Path) -> str:
    """The copy answering the query job, as a configured command line.

    Joined by the running system's rules, which the harness splits a
    configured command back by, and with the script written as the bash it is
    handed to reads it on every system.
    """
    return command_words.join([INTERPRETER, launching.posix_path(script), QUERY_JOB])


def one_filed_issue(tmp_path: Path, environment: dict, ledger: Path, brief: dict,
                    *, recording_its_brief: bool) -> tuple[str, int]:
    """An issue the reference sync filed with `brief`, and its number; with
    the brief taken out of its body where `recording_its_brief` is false, as
    an item filed before the payload marker existed would be."""
    url = file_through_the_reference_sync(tmp_path, environment, key="brief-1",
                                          payload=brief)
    filed = ledger_state(ledger)
    issue = filed["issues"][0]
    if not recording_its_brief:
        marker = declared_payload_marker(script_text())
        assert marker in issue["body"]
        issue["body"] = "\n".join(line for line in issue["body"].splitlines()
                                  if marker not in line)
        ledger.write_text(json.dumps(filed), encoding="utf-8")
    return url, issue["number"]


@needs_jq
@pytest.mark.parametrize("recording_its_brief", [True, False],
                         ids=["an issue recording a brief", "an issue recording none"])
@pytest.mark.parametrize("script", COPIES)
def test_each_copy_answers_the_issue_number_as_the_key_and_hash_number_as_the_label(
        script, recording_its_brief, tmp_path, harness):
    environment, ledger = stub_tracker(tmp_path)
    brief = a_fetched_brief()
    url, number = one_filed_issue(tmp_path, environment, ledger, brief,
                                  recording_its_brief=recording_its_brief)
    config = {COMMAND_KEY: the_query_of(script)}

    def ask():
        return (brief_fetch.resolve(url, config, tmp_path, harness),
                brief_fetch.fetch(url, config, tmp_path, harness))

    resolved, fetched = with_the_reference_command(environment, ask)

    assert resolved.reason == "", resolved.reason
    assert resolved.key == str(number)
    assert resolved.label == f"#{number}"
    assert resolved.key != url
    if recording_its_brief:
        assert fetched.fetched is True, fetched.reason
        assert fetched.brief == brief
        assert (fetched.key, fetched.label) == (str(number), f"#{number}")
    else:
        # The control on what the answer is about: no brief, so the fetch is
        # refused, while the item it resolved to is still named.
        assert fetched.fetched is False


# ==========================================================================
# 3. What planning records
# ==========================================================================


def a_planning_target(tmp_path: Path, name: str, answer: dict):
    """A throwaway planning target whose command answers `answer`."""
    return asking(tmp_path, name, answering_command(tmp_path / f"query-{name}",
                                                     answer))


def plan_from_the_brief(planning, harness: Path, reply: bytes,
                        text_for=None) -> tuple[int, str, str]:
    """One brief-driven session, writing its plan under the id it reserved.

    Under that id rather than another, so no claiming happens and the session
    is the plain case. `text_for` composes the artifact from the id."""
    story_id = next_reserved_id(planning)
    text = (text_for or (lambda sid: story_text(
        ADDING["name"], story_id=sid, mandate=False)))(story_id)
    status, output = plan_on_a_terminal(
        planning, harness, "--brief", KEY, reply=reply,
        L5_STUB_WRITE=writes((stories_relative(planning, story_id), text)))
    return status, output, story_id


def recorded_on(text: str) -> tuple[str, str]:
    """The key and label an artifact carries, through the run's own reading."""
    reading = story_coordinator.read_story(text)
    assert reading.parsed is not None, reading.problems
    return brief_key.key_of(reading.parsed), brief_key.label_of(reading.parsed)


def committed(planning, story_id: str) -> str:
    return planning.planned_file(stories_relative(planning, story_id), story_id)


def the_request(planning) -> str:
    made = [invocation for invocation in invocations(planning)
            if any(argument.startswith("Story request: ")
                   for argument in invocation["argv"])]
    assert len(made) == 1, made
    return request_given(made[0])


def test_an_approved_plan_carries_the_canonical_key_and_label_and_the_session_was_given_the_key(
        tmp_path, planning_harness):
    planning = a_planning_target(tmp_path, "canonical",
                                 answer_naming(brief=a_brief()))

    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + APPROVES)

    assert status == 0, output
    assert recorded_on(committed(planning, story_id)) == (CANONICAL, LABEL)
    request = the_request(planning)
    assert CANONICAL in request
    assert KEY not in request


def test_a_command_answering_no_key_leaves_the_key_as_typed_and_no_label(
        tmp_path, planning_harness):
    """The control for the case above: the same session, a command answering
    the brief alone."""
    planning = a_planning_target(tmp_path, "as-typed", {"brief": a_brief()})

    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + APPROVES)

    assert status == 0, output
    text = committed(planning, story_id)
    assert recorded_on(text) == (KEY, "")
    assert f"{LABEL_FIELD}:" not in text
    assert KEY in the_request(planning)


def test_a_rejected_plan_leaves_the_pair_in_its_planning_record_and_a_run_time_approval_commits_it(
        tmp_path, planning_harness):
    planning = a_planning_target(tmp_path, "rejected",
                                 answer_naming(brief=a_brief()))

    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + REJECTS.encode())

    assert status == 1, output
    worktree = kept_worktree_in(output)
    record = plan_approval.read_planning_record(worktree)
    assert record.problems == ()
    assert (record.brief_key, record.brief_label) == (CANONICAL, LABEL)
    left = (worktree / stories_relative(planning, story_id)).read_text(
        encoding="utf-8")
    assert f"{FIELD}:" not in left

    result = run_l5_run(planning, story_id, conftest.APPROVES_AND_RUNS,
                        script=planning_harness / "scripts" / "l5-run")

    screen = result.stdout[:result.stdout.index(RUN_QUESTION)]
    assert f"{LABEL} ({story_id})" in screen, result.stdout + result.stderr
    assert recorded_on(committed(planning, story_id)) == (CANONICAL, LABEL)


#: A key an artifact carries of its own, which is neither the typed key nor the
#: canonical one.
OWN_KEY = "https://tracker.invalid/issues/23"


def test_an_artifact_already_carrying_a_key_keeps_it_and_gains_no_label_at_planning(
        tmp_path, planning_harness):
    planning = a_planning_target(tmp_path, "own-key",
                                 answer_naming(brief=a_brief()))

    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + APPROVES,
        text_for=lambda sid: story_text(ADDING["name"], story_id=sid,
                                        mandate=False) + f"\n{FIELD}: {OWN_KEY}\n")

    assert status == 0, output
    text = committed(planning, story_id)
    assert recorded_on(text) == (OWN_KEY, "")
    assert f"{LABEL_FIELD}:" not in text
    assert CANONICAL not in text


# --------------------------------------------------------------------------
# The writer of the two fields
# --------------------------------------------------------------------------


#: An artifact carrying no key, as a session leaves it.
ARTIFACT = "story:\n  id: story-417\n  title: A thing that was planned\n"


def test_recording_writes_the_key_and_the_label_together(tmp_path):
    path = tmp_path / "story-417.yaml"
    path.write_text(ARTIFACT, encoding="utf-8")

    recorded = brief_key.record(path, CANONICAL, LABEL)

    assert recorded.recorded, recorded.detail
    text = path.read_text(encoding="utf-8")
    assert text.startswith(ARTIFACT)
    assert recorded_on(text) == (CANONICAL, LABEL)


def test_recording_with_no_label_writes_the_key_alone(tmp_path):
    path = tmp_path / "story-417.yaml"
    path.write_text(ARTIFACT, encoding="utf-8")

    assert brief_key.record(path, CANONICAL).recorded

    text = path.read_text(encoding="utf-8")
    assert recorded_on(text) == (CANONICAL, "")
    assert f"{LABEL_FIELD}:" not in text


def test_an_artifact_already_carrying_a_key_gains_neither_field(tmp_path):
    """Its control is the first case above, where the same call on an artifact
    carrying no key writes both."""
    path = tmp_path / "story-417.yaml"
    carrying = ARTIFACT + f"{FIELD}: {OWN_KEY}\n"
    path.write_text(carrying, encoding="utf-8")

    recorded = brief_key.record(path, CANONICAL, LABEL)

    assert not recorded.recorded
    assert path.read_text(encoding="utf-8") == carrying
    assert recorded_on(carrying) == (OWN_KEY, "")


def test_the_planning_record_holds_the_key_and_label_it_was_written_with(tmp_path):
    root = tmp_path / "a-repository"
    root.mkdir()
    conftest.init_repository(root)

    assert plan_approval.write_planning_record(root, "a-workflow", CANONICAL,
                                               brief_label=LABEL) == ""

    record = plan_approval.read_planning_record(root)
    assert record.problems == ()
    assert (record.brief_key, record.brief_label) == (CANONICAL, LABEL)
