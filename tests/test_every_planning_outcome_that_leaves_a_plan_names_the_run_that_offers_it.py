"""story-231 validation: every planning outcome that leaves a plan behind names
the run that offers it.

A planning session can end in many ways with its plan still uncommitted in the
planning worktree: the developer rejects it, there is no terminal to ask at,
the stamp or a check or the conferring record or the branch or the commit
fails, or the id the plan carries cannot be claimed. In each of those cases
running the story later, from a terminal, offers the plan for approval again —
but before this story only the rejection said so, several of the others told
the developer to plan again, and the branch-naming failure said the plan was
unstamped when it had been stamped.

What is validated here, for each of those outcomes, is that l5-plan ends by
naming the command that offers the plan, for the id the plan carries, in the
one sentence the run-time approval prints too; that where the outcome left
something in the worktree or on its branch that would stop that command from
asking, it says what; that the commit failure names the worktree and the
branch; and that no outcome tells the developer to plan from a terminal or
calls a stamped plan unstamped. And where a session wrote several plans, one
of them under the id it reserved, the plans are offered under that reserved
id, so each outcome's sentence names it, and not the first plan's id, which
the session would be branched as and whose command would refuse.

How it is driven. The real `scripts/l5-plan`, against a throwaway target with a
bare remote and the stub session, through the fixtures
`tests/test_plan_commit.py` and
`tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py` own. Every
session writes its plan under an id other than the one it reserved, so a
sentence naming the reserved id is told apart from one naming the carried id;
the claim refusal is the one outcome whose plan must carry the reserved id, and
its sentence names that one. The several-plans section drives the outcomes
again with a session writing two plans, the reserved id's sorting second; the
rejection of such a session is held in
`tests/test_a_waiting_plan_is_found_by_the_id_it_carries.py`, together with the
run its command starts. The sentence is composed by
`plan_approval.offer_sentence` from the directory l5-plan was run in, rather
than spelled here.

Every absence asserted here sits beside a presence the same reading reports:
"nothing named beneath the sentence" beside the outcome that does name a path,
"never says unstamped" beside the rejection, which does, and each scan beside a
planted text it reports.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import harness_config
import plan_approval
import plan_mandate

from test_a_run_says_which_story_it_is import run_command_as_the_script_types_it
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    HARNESS_ROOT,
    REJECTS,
    a_target,
    leave_unapproved,
    next_reserved_id,
    refuse_commits_of_story_artifacts,
    run_l5_run,
    stories_relative,
)
from test_plan_commit import (
    L5_PLAN,
    PLANNED_WORKFLOW,
    artifact,
    conferring_paths,
    kept_worktree,
    remote_refs,
    writes,
)

#: The id every session here writes its plan under, which no fresh target
#: reserves first.
CARRIED = "story-950"

#: What l5-plan says its refusals keep, as the fixtures read it.
KEPT = "l5-plan: kept the worktree "

#: The instruction story-231 retired wherever running the story offers the
#: plan. Held as text because it is the absence of exactly this sentence that
#: is asserted.
RETIRED = "Plan from a terminal"


def sentence_for(planning, story_id: str, base: str | None = None) -> str:
    """The sentence naming the command that offers a plan for approval,
    composed by the one function that composes it, from the directory l5-plan
    was run in."""
    previous = os.getcwd()
    os.chdir(planning.root)
    try:
        return plan_approval.offer_sentence(HARNESS_ROOT, story_id, base)
    finally:
        os.chdir(previous)


def plan(planning, written: str, *, reply: str | None,
         extra: tuple[str, ...] = (), **environment) -> subprocess.CompletedProcess:
    """One real l5-plan invocation. `reply` None gives it no terminal at all:
    stdin is an empty pipe, which no system takes for a terminal, where the
    null device is one Windows answers is. Otherwise stdin is a terminal
    holding `reply`."""
    command = [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
               *extra, "a story request"]
    env = planning.env(L5_STUB_WRITE=written, **environment)
    if reply is None:
        return subprocess.run(command, cwd=planning.root, env=env,
                              input="", capture_output=True,
                              text=True, encoding="utf-8", timeout=300)
    return conftest.run_at_a_terminal(command, reply=reply, cwd=planning.root,
                                      env=env, capture_output=True, text=True,
                                      encoding="utf-8", timeout=300)


def writing(planning, text: str, *more: tuple[str, str],
            story_id: str = CARRIED) -> str:
    """What the stub session writes: the plan under `story_id`, and `more`."""
    return writes((stories_relative(planning, story_id), text), *more)


def history_relative(planning) -> str:
    """Where the conferring record goes in the planning target: the history
    directory its configuration resolves, read through the coordinator's own
    reader and relative to the target's root, so a file planted there stands
    in the record's way whatever directory the harness names."""
    resolved = harness_config.history_dir(
        planning.root, harness_config.load_config(planning.root))
    return resolved.relative_to(planning.root).as_posix()


def lines_of(result: subprocess.CompletedProcess) -> list[str]:
    return result.stdout.replace("\r", "").splitlines()


def beneath_the_sentence(result, planning, story_id: str) -> list[str]:
    """The lines an outcome printed after the sentence and before it said
    which worktree it kept: what it names as standing in that command's way."""
    lines = lines_of(result)
    start = lines.index(f"l5-plan: {sentence_for(planning, story_id)}")
    end = next(index for index in range(start, len(lines))
               if lines[index].startswith(KEPT))
    return lines[start + 1:end]


def holds_the_hint(result, planning, story_id: str = CARRIED) -> None:
    """What every outcome below is held to: the sentence for the id the plan
    carries is printed on a line of its own, and the instruction to plan from a
    terminal is printed nowhere."""
    assert f"l5-plan: {sentence_for(planning, story_id)}" in lines_of(result), \
        result.stdout + result.stderr
    assert RETIRED not in result.stdout + result.stderr


def stamped(worktree: Path, planning, story_id: str = CARRIED) -> bool:
    return plan_mandate.carries_a_mandate(
        (worktree / stories_relative(planning, story_id)).read_text(encoding="utf-8"))


def a_carrying_target(tmp_path: Path):
    planning = a_target(tmp_path)
    reserved = next_reserved_id(planning)
    assert reserved != CARRIED
    return planning, reserved


# --------------------------------------------------------------------------
# Each outcome
# --------------------------------------------------------------------------


def test_the_rejection_names_the_run_for_the_id_the_plan_carries(tmp_path: Path):
    """And not the reserved id's; and, its plan being unstamped, it says so,
    which is the control for the stamped outcomes below never saying it."""
    planning, reserved = a_carrying_target(tmp_path)
    result = plan(planning, writing(planning, artifact(CARRIED)), reply=REJECTS)

    assert result.returncode == 1, result.stdout + result.stderr
    holds_the_hint(result, planning)
    assert run_command_as_the_script_types_it(reserved, planning.root) \
        not in result.stdout
    assert not stamped(kept_worktree(result), planning)
    assert "unstamped" in result.stdout


def test_the_headless_refusal_of_a_session_written_block_names_the_run(
        tmp_path: Path):
    """No terminal, and the session wrote a mandate block of its own."""
    planning, _ = a_carrying_target(tmp_path)
    result = plan(planning,
                  writing(planning, artifact(CARRIED) + conftest.MANDATE_BLOCK),
                  reply=None)

    assert result.returncode != 0
    holds_the_hint(result, planning)


def test_a_stamp_that_fails_names_the_run(tmp_path: Path):
    """The target's git identity names nobody, so nothing can be stamped."""
    planning, _ = a_carrying_target(tmp_path)
    for key in ("user.name", "user.email"):
        assert planning.git("config", "--unset", key).returncode == 0
    nobody = tmp_path / "an-empty-git-config"
    nobody.write_text("", encoding="utf-8")

    result = plan(planning, writing(planning, artifact(CARRIED)),
                  reply=conftest.APPROVES, GIT_CONFIG_GLOBAL=str(nobody),
                  GIT_CONFIG_NOSYSTEM="1")

    assert result.returncode != 0
    assert not stamped(kept_worktree(result), planning)
    holds_the_hint(result, planning)


def test_a_validation_refusal_at_a_terminal_names_the_run_and_nothing_beneath_it(
        tmp_path: Path):
    """Approved and stamped, then refused by the plan-time checks: nothing is
    written beside the plan, so nothing is named beneath the sentence."""
    planning, _ = a_carrying_target(tmp_path)
    broken = artifact(CARRIED).replace("tasks:\n  - do the sample work\n", "")
    assert broken != artifact(CARRIED)

    result = plan(planning, writing(planning, broken), reply=conftest.APPROVES)

    assert result.returncode != 0
    holds_the_hint(result, planning)
    assert stamped(kept_worktree(result), planning)
    assert "unstamped" not in result.stdout + result.stderr
    assert beneath_the_sentence(result, planning, CARRIED) == []


def test_a_validation_refusal_with_no_terminal_names_the_run(tmp_path: Path):
    """No terminal, so no mandate, so the plan-time checks refuse it."""
    planning, _ = a_carrying_target(tmp_path)
    result = plan(planning, writing(planning, artifact(CARRIED)), reply=None)

    assert result.returncode != 0
    holds_the_hint(result, planning)


def test_a_conferring_record_that_cannot_be_written_names_the_run_and_what_stands_in_its_way(
        tmp_path: Path):
    """The session left a file where the history directory goes, so the
    conferring record cannot be written; that file is changed in the worktree
    beside the plan, and it is named beneath the sentence."""
    planning, _ = a_carrying_target(tmp_path)
    in_the_way = history_relative(planning)
    result = plan(planning,
                  writing(planning, artifact(CARRIED),
                          (in_the_way, "a file where a directory goes\n")),
                  reply=conftest.APPROVES)

    assert result.returncode != 0
    holds_the_hint(result, planning)
    assert stamped(kept_worktree(result), planning)
    assert "unstamped" not in result.stdout + result.stderr
    named = beneath_the_sentence(result, planning, CARRIED)
    assert any(in_the_way in line for line in named), result.stdout


def test_a_branch_that_cannot_be_named_says_the_plan_is_stamped_and_names_the_record(
        tmp_path: Path):
    """A local branch of that name already exists, so the branch cannot be
    named. The plan is stamped and its conferring record written, and that is
    what is said: never that it is unstamped. The record is changed in the
    worktree beside the plan, which stops the named command from asking, so it
    is named beneath the sentence."""
    planning, _ = a_carrying_target(tmp_path)
    branch = planning.planned_branch(CARRIED)
    assert planning.git("branch", branch, "main").returncode == 0

    result = plan(planning, writing(planning, artifact(CARRIED)),
                  reply=conftest.APPROVES)

    assert result.returncode != 0
    assert branch in result.stderr, result.stderr
    holds_the_hint(result, planning)
    worktree = kept_worktree(result)
    assert stamped(worktree, planning)
    (record,) = conferring_paths(planning, CARRIED)
    assert (worktree / record).is_file()
    assert "unstamped" not in result.stdout + result.stderr
    named = beneath_the_sentence(result, planning, CARRIED)
    assert any(record in line for line in named), result.stdout


def test_a_commit_that_fails_names_the_worktree_the_branch_and_the_commit_in_the_way(
        tmp_path: Path):
    """A hook refuses the artifact's commit after the conferring record's has
    landed. The failure names the worktree and the branch, ends with the
    sentence, and names the commit the branch now carries beneath it, which is
    what would stop the named command from asking."""
    planning, _ = a_carrying_target(tmp_path)
    refuse_commits_of_story_artifacts(planning, tmp_path / "hooks")
    branch = planning.planned_branch(CARRIED)

    result = plan(planning, writing(planning, artifact(CARRIED)),
                  reply=conftest.APPROVES)

    assert result.returncode != 0
    worktree = kept_worktree(result)
    holds_the_hint(result, planning)
    said = "\n".join(line for line in lines_of(result) if not line.startswith(KEPT))
    assert branch in said and str(worktree) in said, result.stdout
    carried_commit = planning.subject(branch)
    assert carried_commit, "the conferring record's commit did not land"
    named = beneath_the_sentence(result, planning, CARRIED)
    assert any(carried_commit in line for line in named), result.stdout


def test_a_claim_that_cannot_be_made_names_the_run_for_the_reserved_id(
        tmp_path: Path):
    """Another session's worktree already holds the id this plan carries, so
    the plan has to carry the id this session reserved before running it
    offers the plan: that is the id the sentence names."""
    first = leave_unapproved(tmp_path, carrying=CARRIED)
    planning = first.planning
    reserved = next_reserved_id(planning)
    assert reserved != CARRIED

    result = plan(planning, writing(planning, artifact(CARRIED)), reply=REJECTS)

    assert result.returncode != 0
    assert sentence_for(planning, reserved) in result.stdout, result.stdout
    assert RETIRED not in result.stdout + result.stderr
    assert not stamped(kept_worktree(result), planning)


# --------------------------------------------------------------------------
# A session that wrote several plans
# --------------------------------------------------------------------------


def two_plans(planning, first: str, reserved: str, first_text: str | None = None,
              *more: tuple[str, str]) -> str:
    """What the stub session writes: a plan under `first`, which sorts before
    the reserved id and so is the one the session would be branched as, a plan
    under the reserved id, and `more`."""
    return writing(planning, first_text or artifact(first),
                   (stories_relative(planning, reserved), artifact(reserved)),
                   *more, story_id=first)


def headless_with_a_block_the_session_wrote(planning, tmp_path, first, reserved):
    return plan(planning,
                two_plans(planning, first, reserved,
                          artifact(first) + conftest.MANDATE_BLOCK),
                reply=None)


def a_stamp_that_fails(planning, tmp_path, first, reserved):
    for key in ("user.name", "user.email"):
        assert planning.git("config", "--unset", key).returncode == 0
    nobody = tmp_path / "an-empty-git-config"
    nobody.write_text("", encoding="utf-8")
    return plan(planning, two_plans(planning, first, reserved),
                reply=conftest.APPROVES, GIT_CONFIG_GLOBAL=str(nobody),
                GIT_CONFIG_NOSYSTEM="1")


def a_validation_refusal_at_a_terminal(planning, tmp_path, first, reserved):
    broken = artifact(first).replace("tasks:\n  - do the sample work\n", "")
    assert broken != artifact(first)
    return plan(planning, two_plans(planning, first, reserved, broken),
                reply=conftest.APPROVES)


def a_validation_refusal_with_no_terminal(planning, tmp_path, first, reserved):
    return plan(planning, two_plans(planning, first, reserved), reply=None)


def a_conferring_record_that_cannot_be_written(planning, tmp_path, first, reserved):
    return plan(planning,
                two_plans(planning, first, reserved, None,
                          (history_relative(planning),
                           "a file where a directory goes\n")),
                reply=conftest.APPROVES)


def a_branch_that_cannot_be_named(planning, tmp_path, first, reserved):
    assert planning.git("branch", planning.planned_branch(first), "main").returncode == 0
    return plan(planning, two_plans(planning, first, reserved),
                reply=conftest.APPROVES)


def a_commit_that_fails(planning, tmp_path, first, reserved):
    refuse_commits_of_story_artifacts(planning, tmp_path / "hooks")
    return plan(planning, two_plans(planning, first, reserved),
                reply=conftest.APPROVES)


#: Each outcome above that ends with the sentence, driven by a session that
#: wrote two plans; set up exactly as the single-plan case of the same outcome.
OUTCOMES_OF_SEVERAL_PLANS = (
    headless_with_a_block_the_session_wrote,
    a_stamp_that_fails,
    a_validation_refusal_at_a_terminal,
    a_validation_refusal_with_no_terminal,
    a_conferring_record_that_cannot_be_written,
    a_branch_that_cannot_be_named,
    a_commit_that_fails,
)


@pytest.mark.parametrize("outcome", OUTCOMES_OF_SEVERAL_PLANS,
                         ids=lambda outcome: outcome.__name__)
def test_a_session_writing_several_plans_names_the_run_for_the_reserved_id_at_every_outcome(
        tmp_path: Path, outcome):
    """A session writes two plans: one under the id it reserved, and one under
    an id sorting before it, which is the id the session would be branched as.
    The planning worktree holds the reserved id, so running that id is what
    offers the plans, and every outcome that leaves them uncommitted names its
    command. The first plan's command is printed nowhere: running it would
    refuse rather than ask. That absence sits beside the reserved id's command,
    found by the same search in the same output."""
    planning = a_target(tmp_path)
    reserved = next_reserved_id(planning)
    first = f"story-{int(reserved.rsplit('-', 1)[1]) - 1:03d}"
    assert sorted([reserved, first]) == [first, reserved], (first, reserved)

    result = outcome(planning, tmp_path, first, reserved)

    assert result.returncode != 0, result.stdout + result.stderr
    # The case is the one it is about: one plan carries the reserved id, so
    # nothing was claimed in its place, and its reservation is what the remote
    # holds.
    refs = remote_refs(planning.remote)
    assert f"refs/heads/{planning.planned_branch(reserved)}" in refs, refs
    assert f"refs/heads/{planning.planned_branch(first)}" not in refs, refs
    holds_the_hint(result, planning, reserved)
    printed = result.stdout + result.stderr
    assert run_command_as_the_script_types_it(reserved, planning.root) in printed
    assert run_command_as_the_script_types_it(first, planning.root) not in printed, \
        printed


# --------------------------------------------------------------------------
# One sentence, at both places
# --------------------------------------------------------------------------


@pytest.mark.parametrize("base", [None, "main"], ids=["no base", "a named base"])
def test_planning_and_the_run_time_approval_say_the_same_sentence(
        tmp_path: Path, base: str | None):
    """For the same id and base: the rejection at planning and the run-time
    approval's refusal with no terminal print the one composed sentence."""
    planning, _ = a_carrying_target(tmp_path)
    extra = ("--base", base) if base else ()
    rejected = plan(planning, writing(planning, artifact(CARRIED)), reply=REJECTS,
                    extra=extra)
    assert rejected.returncode == 1, rejected.stdout + rejected.stderr
    sentence = sentence_for(planning, CARRIED, base)
    assert f"l5-plan: {sentence}" in lines_of(rejected)

    refused = run_l5_run(planning, CARRIED, None, *extra)
    assert refused.returncode != 0
    assert sentence in " ".join(refused.stderr.split()), refused.stderr


def sources() -> dict[str, str]:
    paths = sorted((HARNESS_ROOT / "orchestration").glob("*.py")) \
        + sorted(path for path in (HARNESS_ROOT / "scripts").iterdir() if path.is_file())
    return {path.relative_to(HARNESS_ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in paths}


def composing(texts: dict[str, str], wording: str) -> list[str]:
    return sorted(name for name, text in texts.items() if wording in text)


def the_sentence_s_own_wording() -> str:
    """The words the sentence opens with, read off what it composes: what it
    says before the command it names."""
    sentence = plan_approval.offer_sentence(HARNESS_ROOT, CARRIED)
    command = sentence.split(" from a terminal")[0].split(" run ", 1)[1]
    return sentence[:sentence.index(command)]


def test_the_sentence_is_composed_in_one_place():
    """Its wording is spelled in the approval module and in no other source,
    the planning script included."""
    wording = the_sentence_s_own_wording()
    assert wording.strip()
    assert composing(sources(), wording) == ["orchestration/plan_approval.py"]


def test_the_composition_scan_reports_a_second_speller():
    texts = dict(sources())
    texts["scripts/l5-plan"] += f'\nprint("{the_sentence_s_own_wording()}")\n'
    assert composing(texts, the_sentence_s_own_wording()) == [
        "orchestration/plan_approval.py", "scripts/l5-plan"]


def test_the_reading_beneath_the_sentence_reports_what_lies_there(tmp_path: Path):
    """The control for the empty reading above, on printed text composed here:
    a line between the sentence and the kept worktree is read back, and the
    lines before the sentence and from the kept worktree on are not."""
    planning = a_target(tmp_path)
    printed = "\n".join([
        "l5-plan: something before",
        f"l5-plan: {sentence_for(planning, CARRIED)}",
        "l5-plan: a path stands in the way",
        f"{KEPT}/somewhere; the artifacts are in it",
        "l5-plan: something after",
    ]) + "\n"
    composed = subprocess.CompletedProcess([], 0, stdout=printed, stderr="")
    assert beneath_the_sentence(composed, planning, CARRIED) == [
        "l5-plan: a path stands in the way"]
