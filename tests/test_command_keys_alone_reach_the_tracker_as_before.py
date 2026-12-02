"""A configuration naming only command keys reaches its tracker exactly as
before, and one naming neither files, asks, publishes and records nothing.

With no `tracker` block, each job a command key configures is carried out by
that command, through the one place a configured tracker command is split,
started and bounded, and the command answers as it always has. With neither
a block nor a command, no job has a carrier and nothing is a problem. And a
job's bound is judged before whether the job is configured at all, so a bound
the harness cannot obey is reported where nothing would have run.
"""
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import conftest

import adapters
import filed_query
import github_tracker
import inspection
import item_update
import outbox
import outbox_sweep
import own_brief
import story_coordinator
import suite_pass
import tracker

#: A command that keeps the question it was handed and answers with the
#: contents of a file it is pointed at.
ANSWERING = '''import sys
question = sys.stdin.read()
with open(sys.argv[1], "a", encoding="utf-8") as handle:
    handle.write(question + "\\n")
with open(sys.argv[2], encoding="utf-8") as handle:
    sys.stdout.write(handle.read())
'''

ITEM_KEY = "https://tracker.invalid/issues/1"
PATHS = ["src/app.py"]


def answering_command(tmp_path: Path, answer: str) -> tuple[str, Path]:
    script = tmp_path / "answering-command.py"
    script.write_text(ANSWERING, encoding="utf-8")
    said = tmp_path / "the-answer.txt"
    said.write_text(answer, encoding="utf-8")
    transcript = tmp_path / "questions-asked.txt"
    return conftest.interpreter_command(script, str(transcript), str(said)), transcript


def through_command_transport(tmp_path):
    command, transcript = answering_command(tmp_path, ITEM_KEY)
    transport, problem = outbox_sweep.build_transport(
        {tracker.COMMAND_KEYS[tracker.SYNC]: command}, tmp_path)
    assert problem == ""
    filing = transport.file({"key": "zzz-key", "payload": {"title": "t"}})
    assert filing.reference == ITEM_KEY, filing
    return command, transcript


def through_filed_query(tmp_path):
    item = {"key": ITEM_KEY, "title": "already filed"}
    command, transcript = answering_command(tmp_path, json.dumps({"items": [item]}))
    answer = filed_query.query(PATHS, {tracker.COMMAND_KEYS[tracker.QUERY]: command},
                               tmp_path)
    assert answer.answered, answer.reason
    assert [one.key for one in answer.items] == [ITEM_KEY]
    return command, transcript


def through_item_update(tmp_path):
    command, transcript = answering_command(tmp_path, "")
    published = item_update.publish(ITEM_KEY, conftest.SAMPLE_STORY_ID, "a document",
                                    {tracker.COMMAND_KEYS[tracker.ITEM]: command},
                                    tmp_path)
    assert published.published, published.reason
    return command, transcript


SEAMS = {"command_transport": through_command_transport,
         "filed_query": through_filed_query,
         "item_update": through_item_update}


@pytest.mark.parametrize("seam", sorted(SEAMS))
def test_a_configured_command_runs_through_the_one_place_and_answers_as_before(
        seam, tmp_path, monkeypatch):
    ran: list = []
    real = tracker.run_command

    def recording(command, *args, **kwargs):
        ran.append(command)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(tracker, "run_command", recording)
    command, transcript = SEAMS[seam](tmp_path)
    assert ran == [command]
    # The command itself ran, handed one JSON question on stdin.
    asked = transcript.read_text(encoding="utf-8").splitlines()
    assert len(asked) == 1 and isinstance(json.loads(asked[0]), dict), asked


def test_a_configuration_naming_neither_carries_no_job_and_has_no_problem():
    assert tracker.problems({}) == []
    for job in tracker.JOBS:
        assert tracker.carrier({}, job) == (None, "")
    # The controls: a command key gives its own job a command, and the
    # adapter gives every job one.
    for job, key in tracker.COMMAND_KEYS.items():
        found, _ = tracker.carrier({key: "a-command"}, job)
        assert isinstance(found, tracker.Command), job
    named = {tracker.TRACKER_KEY: {adapters.ADAPTER_KEY: github_tracker.NAME}}
    for job in tracker.JOBS:
        found, _ = tracker.carrier(named, job)
        assert isinstance(found, tracker.AdapterJob), job


def test_a_configuration_naming_neither_files_asks_publishes_and_records_nothing(
        tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    queue = outbox.queue_dir(tmp_path)
    key = outbox.enqueue(queue, {"title": "t", "body": "b"},
                         {"kind": "zzz-sample", "subject": "story-001"})
    with conftest.tracker_environment(environment):
        swept = outbox_sweep.sweep(tmp_path, {})
        assert not swept.transport and swept.pending == 1 and swept.landed == 0
        assert outbox_sweep.build_transport({}, tmp_path) == (None, "")
        assert not filed_query.query(PATHS, {}, tmp_path).answered
        assert inspection.ask_what_is_filed(PATHS, {}, tmp_path) is None
        assert not item_update.publish(ITEM_KEY, conftest.SAMPLE_STORY_ID,
                                       "a document", {}, tmp_path).published
        assert not story_coordinator.status_would_be_sent(ITEM_KEY, {})
        assert not own_brief.files_anything({})
    assert [path.name for path in outbox.entry_files(queue)] == [
        outbox.entry_path(queue, key).name]
    assert conftest.tracker_attempts(ledger) == []
    # The control: the adapter named, the same sweep reaches the fake.
    with conftest.tracker_environment(environment):
        outbox_sweep.sweep(tmp_path, conftest.tracker_block())
    assert conftest.tracker_attempts(ledger)


# --------------------------------------------------------------------------
# A job's bound is judged before whether the job is configured
# --------------------------------------------------------------------------


def suite_pass_said(root, config):
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        story_coordinator._publish_suite_pass(
            SimpleNamespace(story_id=conftest.SAMPLE_STORY_ID), root, config,
            [], None, "origin", root)
    return said.getvalue()


#: Each job's bound key, beside what the job says under a configuration.
BOUNDS = {
    item_update.TIMEOUT_KEY: lambda root, config: item_update.publish(
        ITEM_KEY, conftest.SAMPLE_STORY_ID, "a document", config, root).reason,
    suite_pass.TIMEOUT_KEY: suite_pass_said,
    filed_query.TIMEOUT_KEY: lambda root, config: filed_query.resolve_settings(
        config)[1],
    outbox_sweep.TIMEOUT_KEY: lambda root, config: outbox_sweep.build_transport(
        config, root)[1],
}


@pytest.mark.parametrize("key", sorted(BOUNDS))
@pytest.mark.parametrize("value", ["0", "x"])
def test_an_unusable_bound_is_reported_with_nothing_configured(key, value, tmp_path):
    said = BOUNDS[key](tmp_path, {key: value})
    assert key in said and repr(value) in said, said
    # The control: with no bound declared the same job says nothing of it.
    assert key not in BOUNDS[key](tmp_path, {})
