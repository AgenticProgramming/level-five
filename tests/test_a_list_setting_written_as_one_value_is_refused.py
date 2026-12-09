"""A setting the configuration schema declares as a list, written as one value on its line, is refused before any work.

A list setting is written with each entry on its own `- ` line beneath its
key. Written as one value on the key's own line — `source_dirs: src/` — the
configuration reader holds it as text, and a reader taking it as a list reads
it letter by letter, so the harness quietly used a setting nobody wrote. Now
every command that reads a list setting refuses such a configuration before
it does anything, naming the setting and saying how to write it: l5-run's
pre-flight, l5-plan on a new session and on going back to one, and
l5-inspect. The same setting written with nothing after it reads as an empty
list, which is a list, and is not refused. Since the story planned from the
brief filed under 668 the words say that too, beside how to write each entry,
so whoever wrote `[]` meaning an empty list is told how to write one: each
problem says both, which is all l5-init's list shows of it, and so does the
guidance every refusing entry point shows after the problems.

The list settings are read from the configuration schema, each by the kind it
declares, so a list setting the schema declares later is a case here with no
edit. Each entry point is driven as far as it goes: l5-run with a runner that
stops the run the moment a stage is invoked, l5-plan and l5-inspect with the
check each makes next stood in for by one that records it was reached.

Every refusal sits beside its control: the same entry point given the same
setting written with nothing after it goes on to its next step, so "nothing
was reached" is the refusal's doing and not a drive that reaches nothing.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import conftest
import harness_config
import inspection
import schema_validator
import story_coordinator
from test_inspection import target_repository

HARNESS_ROOT = conftest.HARNESS_ROOT

SCHEMA = schema_validator.load_schema(harness_config.CONFIG_SCHEMA_NAME)


def list_settings() -> list[str]:
    """Every setting the configuration schema declares as a list, read from
    the schema by the kind JSON Schema names a list.

    Every case below rests on there being one to write, so a schema declaring
    none fails this module where it is collected, rather than collecting the
    refusals and their controls as cases with nothing to check.
    """
    found = sorted(key for key, declared in SCHEMA["properties"].items()
                   if isinstance(declared, dict) and declared.get("type") == "array")
    assert found, (f"{harness_config.CONFIG_SCHEMA_NAME} declares no list setting, "
                   "so no refusal here would check anything")
    return found


LIST_SETTINGS = list_settings()

#: A value this module writes on a list setting's own line.
ONE_VALUE = "zzz-one-value"


def written(key: str, how: str) -> str:
    """`key` written as one value on its line, or with nothing after it."""
    return f"{key}: {ONE_VALUE}\n" if how == "one-value" else f"{key}:\n"


class Reached(Exception):
    """Raised by a stand-in for the step an entry point goes on to."""


class ATerminal:
    """Standard input that is a terminal, for l5-plan going back to a session
    in this process: it says it is one and has no descriptor, so the
    harness's terminal check takes its word on every system. Nothing here
    reads it."""

    def isatty(self) -> bool:
        return True

    def readline(self) -> str:
        raise AssertionError("l5-plan read the terminal before refusing")


def a_target(root: Path, text: str) -> Path:
    (root / ".harness").mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(text, encoding="utf-8")
    return root


# Each driver answers whether the entry point refused, what it said, and
# whether it went on to its next step.


def through_l5_run(root, line, ctx):
    target = ctx.request.getfixturevalue("target_root")
    config = target / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8") + line, encoding="utf-8")
    conftest.commit_setup(target, "configure a list setting")
    invoked: list = []

    def runner(prompt, **kwargs):
        invoked.append(kwargs.get("stage"))
        raise Reached

    try:
        code = story_coordinator.run_story(conftest.SAMPLE_STORY_ID, HARNESS_ROOT,
                                           target, runner)
    except Reached:
        code = None
    refused = code == 1 and not conftest.run_dir_for(target).exists()
    return refused, ctx.capsys.readouterr().err, bool(invoked)


def l5_plan(ctx):
    """l5-plan as a module, its check of the brief kinds — the step after the
    list settings, on both paths — stood in for by one recording it."""
    module = conftest.load_script("l5-plan", name="l5_plan_refusing_a_list_setting")

    def next_step(*args, **kwargs):
        raise Reached

    ctx.monkeypatch.setattr(harness_config, "brief_categories_problems", next_step)
    return module


def through_l5_plan_new(root, line, ctx):
    target = a_target(root, line)
    module = l5_plan(ctx)
    ctx.monkeypatch.chdir(target)
    ctx.monkeypatch.setattr(sys, "argv", ["l5-plan", "plan a story about a list setting"])
    try:
        module.main()
    except Reached:
        return False, "", True
    except SystemExit as exited:
        return exited.code not in (0, None), ctx.capsys.readouterr().err, False
    return False, "", False


def through_l5_plan_resume(root, line, ctx):
    target = a_target(root, line)
    module = l5_plan(ctx)
    ctx.monkeypatch.chdir(target)
    ctx.monkeypatch.setattr(sys, "stdin", ATerminal())
    try:
        code = module.resume_session(["zzz-a-brief-key"], None, None, None)
    except Reached:
        return False, "", True
    return code not in (0, None), ctx.capsys.readouterr().err, False


def through_l5_inspect(root, line, ctx):
    target = a_target(target_repository(root.parent, name=root.name), line)
    module = conftest.load_script("l5-inspect", name="l5_inspect_refusing_a_list_setting")

    def next_step(*args, **kwargs):
        raise Reached

    ctx.monkeypatch.setattr(inspection, "bounds", next_step)
    ctx.monkeypatch.chdir(target)
    ctx.monkeypatch.setattr(sys, "argv", ["l5-inspect"])
    try:
        code = module.main()
    except Reached:
        return False, "", True
    return code != 0, ctx.capsys.readouterr().err, False


ENTRY_POINTS = {
    "l5-run": through_l5_run,
    "l5-plan-new-session": through_l5_plan_new,
    "l5-plan-going-back": through_l5_plan_resume,
    "l5-inspect": through_l5_inspect,
}


@pytest.fixture
def ctx(tmp_path, monkeypatch, capsys, request):
    """A guard turning a started model into a failure, and what the drivers
    need."""
    conftest.refuse_a_model(monkeypatch)
    return SimpleNamespace(monkeypatch=monkeypatch, capsys=capsys, request=request)


@pytest.mark.parametrize("key", LIST_SETTINGS)
@pytest.mark.parametrize("entry", sorted(ENTRY_POINTS))
def test_a_list_setting_written_as_one_value_is_refused_before_any_work(
        entry, key, tmp_path, ctx):
    """Refused, naming the setting and saying how to write a list, and the
    entry point goes on to nothing."""
    refused, said, went_on = ENTRY_POINTS[entry](tmp_path / "refused",
                                                 written(key, "one-value"), ctx)
    assert refused, said
    assert not went_on
    assert key in said, said
    assert harness_config.LIST_SETTING_GUIDANCE in said, said


@pytest.mark.parametrize("key", LIST_SETTINGS)
@pytest.mark.parametrize("entry", sorted(ENTRY_POINTS))
def test_the_same_setting_written_with_nothing_after_it_is_not_refused(
        entry, key, tmp_path, ctx):
    """The control for every refusal above: an empty list is a list, and the
    same entry point goes on to its next step."""
    refused, said, went_on = ENTRY_POINTS[entry](tmp_path / "empty",
                                                 written(key, "nothing-after-it"), ctx)
    assert not refused, said
    assert went_on, said


#: The two ways a list setting is written, as `unsaid` names the one a text
#: leaves out.
EACH_ENTRY = "each entry on a line of its own beginning with -"
AN_EMPTY_LIST = "an empty list as the key with nothing after it"


def unsaid(text: str) -> list[str]:
    """Which of the two ways a list setting is written `text` leaves unsaid:
    each entry on a line of its own, marked by a dash standing alone, and an
    empty list, as the key with nothing after it."""
    words = " ".join(text.lower().split())
    missing = []
    if not re.search(r"(?<!\S)-(?!\S)", words):
        missing.append(EACH_ENTRY)
    if "empty list" not in words or "nothing after" not in words:
        missing.append(AN_EMPTY_LIST)
    return missing


@pytest.mark.parametrize("key", LIST_SETTINGS)
def test_the_problem_and_the_guidance_each_say_how_to_write_each_entry_and_an_empty_list(key):
    """The problem a list setting written as one value is refused for, which
    every refusing entry point and l5-init's list show, and the guidance every
    refusing entry point shows after the problems, each say both. The same
    reading reports words saying only one of the two, which is the control."""
    (problem,) = harness_config.list_setting_problems(
        harness_config.config_from_text(written(key, "one-value")))
    assert unsaid(problem) == [], problem
    assert unsaid(harness_config.LIST_SETTING_GUIDANCE) == []

    assert unsaid(f"{key}: write each entry on its own - line beneath it") \
        == [AN_EMPTY_LIST]
    assert unsaid(f"for an empty list write {key}: with nothing after it") \
        == [EACH_ENTRY]
