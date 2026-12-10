"""story-309 validation: a run holds the prompts it started with.

The coordinator's code is loaded when a run starts and its prompts used to be
read as each stage began, so a merge to the checkout the harness runs from,
made while a run was going, handed that run's later stages prompts written for
code it was not running. A prompt that named a text the merge had not yet
brought left its instructions out, and the stage ran without them.

A run now reads the template of each of its stages, and each shared text a
template names, once, before it creates anything, and renders every stage from
what it read:

  * one that cannot be read — missing, or not text in UTF-8 — refuses the run
    before any act, naming the stage and the file, on a first run and on a
    resume alike; a shared text no template names is not asked for;
  * a template or a shared text changed while the run goes reaches none of
    that run's stages, and a resume, which is a new reading, gives its stages
    what the files say then.

Each case builds its harness root, and writes the templates and the shared
texts itself, each carrying a marker of its own, so which reading a stage was
given is read off the prompt it was handed. Which shared texts there are comes
from the assembler's own table of them. The workflow, the target, the fake
runner and the resume are the sibling modules'; nothing here reaches a model.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import context_assembler
import story_coordinator

import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_a_story_is_not_run_twice_at_once import everything_under, snapshot
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)

PASS = inspected.PASS
STAGES = inspected.STAGE_NAMES
JUDGING = inspected.JUDGING

#: The file of every shared text a template may name.
SHARED = tuple(context_assembler.SHARED_TEXTS.values())
NAMING_EVERY_SHARED_TEXT = "".join(
    f"\n{{{{{placeholder}}}}}\n" for placeholder in context_assembler.SHARED_TEXTS)

#: What a file says as the run starts, and what it says once it is changed.
AT_THE_START = "MARKER-AT-THE-START"
CHANGED_SINCE = "MARKER-CHANGED-SINCE"

#: The prompt file of each stage of the workflow these runs execute.
TEMPLATES = {stage["name"]: stage["prompt"]
             for stage in fixed.checking_workflow()["stages"]}


def said_by(file: str, marker: str = AT_THE_START) -> str:
    return f"{marker} in {file}"


def fresh(tmp_path: Path, name: str, *, naming=STAGES) -> tuple[Path, Path]:
    """A target and a harness root for one case, allowed no retry: every
    shared text in the root, each stage's template carrying a marker of its
    own, and the templates of the stages in `naming` naming every shared
    text."""
    target, harness = every_path.fresh(tmp_path, name, max_retries=0)
    prompts = harness / "prompts"
    for file in SHARED:
        (prompts / file).write_text(f"{said_by(file)}\n", encoding="utf-8")
    for stage, file in TEMPLATES.items():
        (prompts / file).write_text(
            f"{said_by(file)}\n"
            + (NAMING_EVERY_SHARED_TEXT if stage in naming else ""),
            encoding="utf-8")
    return target, harness


def drive(target: Path, harness: Path, tmp_path: Path, name: str, verdicts,
          runner_type=inspected.Runner):
    return inspected.drive(target, harness, tmp_path, verdicts=verdicts,
                           name=name, runner_type=runner_type)


# ==========================================================================
# A run that cannot read one is refused
# ==========================================================================

#: The two ways a file there is to read cannot be read as one, and what puts
#: each in its place.
UNREADABLE = {
    "missing": lambda path: path.unlink(),
    "not text in UTF-8": lambda path: path.write_bytes(b"\xff\xfe not text"),
}


def what_stands(target: Path) -> dict:
    """The target and everything a run makes for it, as they stand."""
    return {**snapshot(target),
            "files": {path: text for path, text in everything_under(target).items()
                      if not path.startswith(".git/")}}


@pytest.mark.parametrize("how", sorted(UNREADABLE))
@pytest.mark.parametrize("file", [TEMPLATES[JUDGING], *SHARED])
def test_a_prompt_that_cannot_be_read_refuses_the_run_before_any_act(
        tmp_path, capsys, file, how):
    """The last stage's template, or a shared text that template names: the
    run is refused before the first stage is paid for, saying which stage and
    which file, and leaves the target, its branches and its worktrees exactly
    as it found them. No other stage is named, because no other stage's
    template asks for the file.

    The control is the same root with the file put back: the run starts, and
    the same readings find what it made."""
    target, harness = fresh(tmp_path, "unreadable", naming=(JUDGING,))
    path = harness / "prompts" / file
    held = path.read_bytes()
    UNREADABLE[how](path)
    before = what_stands(target)
    capsys.readouterr()

    refused = drive(target, harness, tmp_path, "refused", [PASS])
    said = capsys.readouterr().err
    assert refused.code != 0
    assert refused.runner.calls == []
    assert f"{JUDGING}: {path}" in said, said
    for other in STAGES:
        assert other == JUDGING or other not in said, said
    assert what_stands(target) == before

    path.write_bytes(held)
    started = drive(target, harness, tmp_path, "put-back", [PASS])
    assert started.code == 0, started.messages
    assert started.runner.calls == STAGES
    assert what_stands(target) != before


def test_a_shared_text_several_stages_name_is_named_for_each(tmp_path, capsys):
    """What has to be put back is one file, and the refusal says every stage
    that would have gone without it."""
    target, harness = fresh(tmp_path, "named-for-each", naming=STAGES[1:])
    path = harness / "prompts" / SHARED[0]
    path.unlink()
    capsys.readouterr()
    assert drive(target, harness, tmp_path, "refused", [PASS]).code != 0
    said = capsys.readouterr().err
    assert [stage for stage in STAGES if f"{stage}: {path}" in said] == STAGES[1:]


def test_a_shared_text_no_template_names_is_not_asked_for(tmp_path):
    """A root need not carry a text none of the run's templates names, so a
    run without any of them starts and completes. The refusal above is what
    the same absence does where one template names it."""
    target, harness = fresh(tmp_path, "unnamed", naming=())
    for file in SHARED:
        (harness / "prompts" / file).unlink()
    run = drive(target, harness, tmp_path, "unnamed", [PASS])
    assert run.code == 0, run.messages
    assert run.runner.calls == STAGES


# ==========================================================================
# What a run reads, it holds; a resume reads again
# ==========================================================================


def change_every_prompt(harness: Path) -> None:
    for file in (*TEMPLATES.values(), *SHARED):
        path = harness / "prompts" / file
        text = path.read_text(encoding="utf-8")
        assert AT_THE_START in text, file
        path.write_text(text.replace(AT_THE_START, CHANGED_SINCE),
                        encoding="utf-8")


def readings_given(run) -> dict:
    """For each stage the run invoked, the marker each prompt file carried in
    each prompt it was handed: the one it held as the run started, the one it
    was changed to, or both or neither."""
    return {
        (stage, at, file): tuple(
            marker for marker in (AT_THE_START, CHANGED_SINCE)
            if said_by(file, marker) in prompt)
        for stage, given in run.runner.prompts.items()
        for at, prompt in enumerate(given)
        for file in (TEMPLATES[stage], *SHARED)
    }


def test_a_prompt_changed_while_a_run_goes_reaches_its_resume_and_not_the_run(
        tmp_path):
    """Every template and every shared text is changed as the first stage
    runs. Each later stage of that run is given what the files said when the
    run started. The run is then resumed, and every stage the resume invokes
    is given what they say now — which is what shows the change was there to
    be read all along."""
    target, harness = fresh(tmp_path, "changed")

    class Changing(inspected.Runner):
        def __call__(self, prompt, **invocation):
            if not self.calls:
                change_every_prompt(harness)
            return super().__call__(prompt, **invocation)

    stopped = drive(target, harness, tmp_path, "stopped",
                    [inspected.failing_into(fixed.CATEGORY)], Changing)
    assert stopped.state["status"] == "escalated", stopped.messages
    assert stopped.runner.calls == STAGES
    given = readings_given(stopped)
    assert set(given.values()) == {(AT_THE_START,)}, given

    filed_once.ready_to_resume(stopped, "MARKER-RESUMED")
    resumed = drive(target, harness, tmp_path, "resumed", [PASS])
    assert resumed.code == 0, resumed.messages
    assert resumed.state["resume_count"] == 1
    given = readings_given(resumed)
    assert set(given.values()) == {(CHANGED_SINCE,)}, given


def test_a_resume_that_cannot_read_a_prompt_is_refused_and_loses_nothing(
        tmp_path, capsys):
    """A resume is refused as a first run is, before any act: the run it would
    have resumed is left as it stood, and resumes once the file is back."""
    target, harness = fresh(tmp_path, "resume-refused")
    stopped = drive(target, harness, tmp_path, "stopped",
                    [inspected.failing_into(fixed.CATEGORY)])
    assert stopped.state["status"] == "escalated", stopped.messages
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED")

    path = harness / "prompts" / TEMPLATES[JUDGING]
    held = path.read_bytes()
    path.unlink()
    before = what_stands(target)
    capsys.readouterr()
    refused = drive(target, harness, tmp_path, "refused", [PASS])
    assert refused.code != 0
    assert refused.runner.calls == []
    assert f"{JUDGING}: {path}" in capsys.readouterr().err
    assert what_stands(target) == before

    path.write_bytes(held)
    resumed = drive(target, harness, tmp_path, "resumed", [PASS])
    assert resumed.code == 0, resumed.messages
    assert resumed.state["status"] == "completed"
