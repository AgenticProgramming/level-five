"""A tracker the configuration reaches in a way the harness cannot use is
refused before any work, and the paths that never refuse do nothing.

A configuration reaches its tracker through the adapter its `tracker` block
names or through the command keys, never both; and a block naming an unknown
adapter, a setting the adapter does not declare or a value of the wrong kind
cannot be used either. The tracker seam names each such problem; every entry
point refuses on it before it asks the tracker anything or starts a model;
and every path that never refuses takes the same problem as its reason and
files, asks, moves and publishes nothing.

What the tracker was asked is read off the suite's fake tracker, and whether
a configured command ran off a command of this module's that records each
run, so "nothing was asked" is observed rather than assumed. Each refusal has
its control beside it: the same entry point or path given the adapter alone
goes on to its work.
"""
import contextlib
import io
import itertools
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import conftest

import adapters
import brief_fetch
import brief_key
import filed_query
import github_tracker
import harness_config
import inspection
import item_update
import outbox
import outbox_sweep
import own_brief
import story_coordinator
import tracker

from test_brief_fetch import a_brief
from test_filed_query import setting
from test_inspection import target_repository
from test_the_assist_agent_receives_the_brief_schema_and_the_workflows import (
    launching,
)
from test_workflow_proposal import (
    build_planning,
    invocations,
    plan_without_a_terminal,
)

HARNESS = conftest.HARNESS_ROOT

#: Every command key, read off the seam.
KEYS = tuple(tracker.COMMAND_KEYS.values())

#: A tracker block naming the shipped adapter and nothing else.
NAMED = {adapters.ADAPTER_KEY: github_tracker.NAME}

#: A key the fake tracker files nothing under, for the paths asking about one.
ITEM_KEY = "https://tracker.invalid/issues/1"

#: What is queued for a sweep or a drain to file.
PAYLOAD = {"title": "something to file", "body": "what it says"}
IDENTITY = {"kind": "zzz-sample", "subject": "story-001"}


# --------------------------------------------------------------------------
# The seam names each problem
# --------------------------------------------------------------------------

#: Every set of command keys a configuration could carry beside an adapter.
PRESENT = [subset for size in range(1, len(KEYS) + 1)
           for subset in itertools.combinations(KEYS, size)]


@pytest.mark.parametrize("present", PRESENT, ids="+".join)
def test_an_adapter_named_beside_command_keys_is_refused_naming_each_key_present(
        present):
    # One message; and the keys it leaves unnamed are the control that it
    # names what is present rather than every key there is.
    found = tracker.problems({tracker.TRACKER_KEY: NAMED,
                              **{key: "a-command" for key in present}})
    assert len(found) == 1, found
    for key in KEYS:
        assert (key in found[0]) == (key in present), (key, found[0])


def test_an_adapter_alone_and_command_keys_alone_are_each_no_problem():
    assert tracker.problems({tracker.TRACKER_KEY: NAMED}) == []
    assert tracker.problems({key: "a-command" for key in KEYS}) == []


#: A wrong value for a setting of each kind.
WRONG_BY_KIND = {adapters.TEXT: ["a"], adapters.TEXT_LIST: "a",
                 adapters.POSITIVE_INTEGER: "0",
                 adapters.NON_NEGATIVE_NUMBER: "-1"}


def block_cases() -> dict:
    """Each way a block cannot be used, with what its refusal must name."""
    cases = {
        "an unknown adapter": ({adapters.ADAPTER_KEY: "zzz-nowhere"},
                               ["zzz-nowhere", *tracker.shipped()]),
        "an undeclared setting": ({**NAMED, "zzz_unheard_of": "x"},
                                  ["zzz_unheard_of",
                                   *github_tracker.ADAPTER.declared()]),
    }
    for kind, value in WRONG_BY_KIND.items():
        name = next(one.name for one in github_tracker.ADAPTER.settings
                    if one.kind == kind)
        cases[f"a {kind} of the wrong kind"] = ({**NAMED, name: value},
                                                [name, repr(value)])
    return cases


BLOCK_CASES = block_cases()


@pytest.mark.parametrize("case", sorted(BLOCK_CASES))
def test_a_block_the_seam_cannot_use_is_refused_naming_what_is_wrong(case):
    block, named = BLOCK_CASES[case]
    found = tracker.problems({tracker.TRACKER_KEY: block})
    assert found, case
    assert all(problem.startswith(tracker.TRACKER_KEY) for problem in found)
    for name in named:
        assert name in " ".join(found), (name, found)


def config_from(root: Path, text: str) -> dict:
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(text, encoding="utf-8")
    return harness_config.load_config(root)


@pytest.mark.parametrize("name,value", [(setting("read_attempts"), "0"),
                                        (setting("read_retry_seconds"), "-1")])
def test_a_retry_setting_that_bounds_nothing_is_refused_once_the_file_is_read(
        tmp_path, name, value):
    found = tracker.problems(config_from(
        tmp_path, conftest.tracker_block_text(**{name: value})))
    assert len(found) == 1, found
    assert name in found[0] and repr(value) in found[0], found[0]
    # The control: the same block at its declared defaults is used.
    assert tracker.problems(config_from(
        tmp_path / "defaults", conftest.tracker_block_text())) == []


# --------------------------------------------------------------------------
# Every entry point refuses before any work
# --------------------------------------------------------------------------

#: A configured command that records each run of it, so a run is observable.
RECORDING = '''import sys
with open(sys.argv[1], "a", encoding="utf-8") as handle:
    handle.write("ran\\n")
print("https://tracker.invalid/issues/1")
'''


def recording_command(tmp_path: Path) -> tuple[str, Path]:
    script = tmp_path / "recording-command.py"
    script.write_text(RECORDING, encoding="utf-8")
    transcript = tmp_path / "commands-that-ran.txt"
    return conftest.interpreter_command(script, str(transcript)), transcript


def mixed_text(command: str) -> str:
    """The adapter named beside every command key, as a file carries them."""
    return conftest.tracker_block_text() + "".join(
        f"{key}: {harness_config.written_value(command)}\n" for key in KEYS)


def a_target(root: Path, text: str) -> Path:
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(text, encoding="utf-8")
    return root


def started(script: Path, root: Path, environment: dict, *arguments: str):
    """An entry point started as a process of its own, as a developer starts it."""
    done = subprocess.run([sys.executable, str(script), *arguments], cwd=root,
                          env=environment, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    return done.returncode != 0, done.stdout + done.stderr


class Reached(Exception):
    """Raised by a stand-in for the work an entry point goes on to."""


# Each driver answers whether the entry point refused, what it said, whether
# it went on to its work (asked the fake, or reached the stand-in for its
# work) and whether it started a session or an agent.


def through_l5_tracker(root, text, ledger, ctx):
    a_target(root, text)
    refused, said = started(HARNESS / "scripts" / "l5-tracker", root,
                            ctx.environment, "lookup", "--repo", "zzz-owner/zzz-repo",
                            "--tree", "zzz-tree", "--commit", "zzz-commit")
    return refused, said, bool(conftest.tracker_attempts(ledger)), False


def through_l5_sync(root, text, ledger, ctx):
    a_target(root, text)
    outbox.enqueue(outbox.queue_dir(root), PAYLOAD, IDENTITY)
    refused, said = started(HARNESS / "scripts" / "l5-sync", root, ctx.environment)
    return refused, said, bool(conftest.tracker_attempts(ledger)), False


def through_brief_filing(root, text, ledger, ctx):
    a_target(root, text)
    document = root / "zzz-brief.json"
    document.write_text(json.dumps(a_brief(
        workflow=harness_config.workflow_names(HARNESS)[0])), encoding="utf-8")
    refused, said = started(HARNESS / "orchestration" / "brief_filing.py", root,
                            ctx.environment, str(document))
    return refused, said, bool(conftest.tracker_attempts(ledger)), False


def through_l5_plan(root, text, ledger, ctx):
    planning = build_planning(root.parent, name=root.name, remote=False,
                              declares=text)
    done = plan_without_a_terminal(
        planning, HARNESS, "--brief", ITEM_KEY,
        **{name: ctx.environment[name] for name in conftest.FAKE_TRACKER_ENVIRONMENT})
    return (done.returncode != 0, done.stdout + done.stderr,
            bool(conftest.tracker_attempts(ledger)), bool(invocations(planning)))


def through_l5_assist(root, text, ledger, ctx):
    a_target(root, text)
    ctx.monkeypatch.chdir(root)
    try:
        launching(ctx.monkeypatch, harness_root=HARNESS)
    except SystemExit as exited:
        return True, str(exited.code), False, False
    return False, "", True, True


def through_l5_inspect(root, text, ledger, ctx):
    target = a_target(target_repository(root.parent, name=root.name), text)
    reached: list = []

    def stand_in(*args, **kwargs):
        reached.append(args)
        raise Reached

    module = conftest.load_script("l5-inspect", name="l5_inspect_under_test")
    ctx.monkeypatch.chdir(target)
    ctx.monkeypatch.setattr(module.sys, "argv", ["l5-inspect"])
    ctx.monkeypatch.setattr(inspection, "inspect", stand_in)
    try:
        code = module.main()
    except Reached:
        return False, "", True, True
    return code != 0, ctx.capsys.readouterr().err, False, bool(reached)


def through_l5_run(root, text, ledger, ctx):
    target = ctx.request.getfixturevalue("target_root")
    config = target / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + text, encoding="utf-8")
    conftest.commit_setup(target, "configure the tracker")
    calls: list = []

    def runner(prompt, **kwargs):
        calls.append(kwargs.get("stage"))
        raise Reached

    try:
        code = story_coordinator.run_story(conftest.SAMPLE_STORY_ID, HARNESS,
                                           target, runner)
    except Reached:
        code = None
    refused = code == 1 and not conftest.run_dir_for(target).exists()
    return refused, ctx.capsys.readouterr().err, bool(calls), bool(calls)


ENTRY_POINTS = {
    "l5-tracker": through_l5_tracker,
    "l5-sync": through_l5_sync,
    "brief filing": through_brief_filing,
    "l5-plan": through_l5_plan,
    "l5-assist": through_l5_assist,
    "l5-inspect": through_l5_inspect,
    "l5-run": through_l5_run,
}


@pytest.fixture
def ctx(tmp_path, monkeypatch, capsys, request):
    """The fake tracker named in this process and in every child, and a
    guard turning a started model into a failure."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    conftest.refuse_a_model(monkeypatch)
    with conftest.tracker_environment(environment):
        yield SimpleNamespace(environment=environment, ledger=ledger,
                              monkeypatch=monkeypatch, capsys=capsys,
                              request=request)


@pytest.mark.parametrize("entry", sorted(ENTRY_POINTS))
def test_each_entry_point_refuses_an_adapter_beside_command_keys_before_any_work(
        entry, tmp_path, ctx):
    command, transcript = recording_command(tmp_path)
    refused, said, went_on, invoked = ENTRY_POINTS[entry](
        tmp_path / "refused", mixed_text(command), ctx.ledger, ctx)
    assert refused, said
    for key in KEYS:
        assert key in said, (key, said)
    assert conftest.tracker_attempts(ctx.ledger) == []
    assert not transcript.exists()
    assert not went_on and not invoked


@pytest.mark.parametrize("entry", sorted(ENTRY_POINTS))
def test_the_same_entry_point_with_the_adapter_alone_goes_on_to_its_work(
        entry, tmp_path, ctx):
    """The control for every absence above."""
    _, said, went_on, _ = ENTRY_POINTS[entry](
        tmp_path / "going-on", conftest.tracker_block_text(), ctx.ledger, ctx)
    assert went_on, said


# --------------------------------------------------------------------------
# The paths that never refuse take the problem as their reason
# --------------------------------------------------------------------------


def swept(root, config):
    outbox.enqueue(outbox.queue_dir(root), PAYLOAD, IDENTITY)
    return " ".join(outbox_sweep.sweep(root, config).notes)


def suite_pass_published(root, config):
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        story_coordinator._publish_suite_pass(
            SimpleNamespace(story_id=conftest.SAMPLE_STORY_ID), root, config,
            [], None, "origin", root)
    return said.getvalue()


#: Each path, answering the reason it gave for what it did.
PATHS = {
    "the sweep": swept,
    "the transport build": lambda root, config: outbox_sweep.build_transport(
        config, root)[1],
    "the query settings": lambda root, config: filed_query.resolve_settings(config)[1],
    "the filed query": lambda root, config: filed_query.query(
        ["src/app.py"], config, root).reason,
    "the brief fetch": lambda root, config: brief_fetch.fetch(
        ITEM_KEY, config, root).reason,
    "the key resolution": lambda root, config: brief_fetch.resolve(
        ITEM_KEY, config, root).reason,
    "the inspection's question": lambda root, config: inspection.ask_what_is_filed(
        ["src/app.py"], config, root).reason,
    "the item publish": lambda root, config: item_update.publish(
        ITEM_KEY, conftest.SAMPLE_STORY_ID, "a document", config, root).reason,
    "the suite-pass publish": suite_pass_published,
}


@pytest.mark.parametrize("path", sorted(PATHS))
def test_a_path_that_never_refuses_gives_the_problem_as_its_reason_and_does_nothing(
        path, tmp_path, ctx):
    command, transcript = recording_command(tmp_path)
    config = {tracker.TRACKER_KEY: conftest.tracker_block()[tracker.TRACKER_KEY],
              **{key: command for key in KEYS}}
    reason = PATHS[path](a_target(tmp_path / "target", ""), config)
    for key in KEYS:
        assert key in reason, (key, reason)
    assert conftest.tracker_attempts(ctx.ledger) == []
    assert not transcript.exists()


#: The paths above that ask the tracker something once nothing stops them.
ASKING = {"the sweep", "the filed query", "the brief fetch", "the key resolution",
          "the inspection's question", "the item publish"}


@pytest.mark.parametrize("path", sorted(PATHS))
def test_the_same_path_with_the_adapter_alone_goes_on(path, tmp_path, ctx):
    """The control: under the adapter alone no path gives the seam's problem
    as its reason, and each that asks the tracker something reaches it."""
    problem = tracker.problems({tracker.TRACKER_KEY: NAMED, KEYS[0]: "a-command"})[0]
    reason = PATHS[path](a_target(tmp_path / "target", ""), conftest.tracker_block())
    assert problem not in reason
    assert bool(conftest.tracker_attempts(ctx.ledger)) == (path in ASKING), reason


def test_nothing_is_said_to_be_sent_or_filed_under_a_refused_configuration():
    refused = {tracker.TRACKER_KEY: NAMED, **{key: "a-command" for key in KEYS}}
    story = {brief_key.FIELD: ITEM_KEY}
    assert not story_coordinator.status_would_be_sent(ITEM_KEY, refused)
    assert not story_coordinator.item_status_would_be_sent(story, refused)
    assert not own_brief.files_anything(refused)
    # The control: the adapter alone would send and file.
    alone = {tracker.TRACKER_KEY: NAMED}
    assert story_coordinator.status_would_be_sent(ITEM_KEY, alone)
    assert story_coordinator.item_status_would_be_sent(story, alone)
    assert own_brief.files_anything(alone)
