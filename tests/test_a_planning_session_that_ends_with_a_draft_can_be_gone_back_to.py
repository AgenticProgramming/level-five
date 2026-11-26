"""story-268 validation: a planning session that ends with a draft and no story
keeps the draft, and can be gone back to.

Leaving a planning session before its story was written used to throw the
whole interview away: l5-plan saw a session that wrote no story, gave the
reserved id back and deleted the planning worktree, with nothing said first and
no way back after. Since this story the planner writes its draft to a file whose
path l5-plan renders into its prompt, the session is started under an id
l5-plan records first, and a session that ends with that draft and no story
keeps the worktree, the claim and the draft and asks whether to go back to the
same conversation, keep the draft for later, or discard it. `l5-plan --resume`
goes back later, planning the brief again stops while its session is kept, and
`l5-run` refuses a story that is still being planned.

How it is driven. Every case runs the real `scripts/l5-plan` and
`scripts/l5-run` as subprocesses against a throwaway target with a bare remote.
The target and the stub `claude` are `tests/test_workflow_proposal.py`'s
`build_planning`, a `Planning` as `tests/test_plan_commit.py` declares it,
whose stub appends one line per invocation, so a first launch and every resume
after it are on record side by side; a target planning from a brief is
`tests/test_plan_from_a_brief.py`'s `asking`, answering the canonical key and
label `tests/test_a_fetched_brief_names_its_canonical_key_and_label.py`
answers. A session that has to be still running is `tests/test_plan_commit.py`'s
own stub and target, which can be told to sleep. Every reply is composed from
the declaration of the choice it answers, through `conftest.menu_answer`, and
is in the terminal before the child starts, through `conftest.run_at_a_terminal`
or the pty helpers `tests/test_plan_commit.py` owns; the cases that drive a pty
and a process group's signal have counterparts at a stand-in terminal, which
run on every system and are what checks them on Windows. The run-time approval is
driven as `tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py`
drives it, stopped by a stage no workflow defines.

Every absence asserted here sits beside a case where the same reading reports
a presence:

  * "the worktree, the claim, the record and the draft are kept" beside a
    discard of the same session, which removes each of them, and "nothing is
    asked" of a session writing no draft beside one writing the draft, which is
    asked;
  * "the draft is gone before the menu", planning's and the run-time
    approval's, beside a session that ends with the draft alone, where the same
    path holds it;
  * "git reports the draft in no working tree" beside a file told from it by
    its name alone, which git reports in each tree;
  * "the run-time approval does not refuse for the draft" beside a file of
    another name in the same place, which it refuses for;
  * "a refusal invoked and changed nothing" beside the same kept session with
    nothing wrong, which `--resume` goes back to;
  * "a resume or a run is held off while the session is open" beside the same
    command once the session has ended;
  * "planning the brief again reserved, created and invoked nothing" beside
    the same brief planned once its kept session is discarded, which reserves
    and invokes;
  * "l5-run names no way back" beside the same story while its session was
    kept, where it did;
  * "a record naming no session is run as before" beside the same worktree
    while its record named one, which was refused;
  * "an interrupt after a draft-only end leaves no traceback" beside the same
    planted hold interrupted in a process where nothing guards it, which dies
    by the signal and prints one;
  * "the record names no base" and "the way back carries no base" of a session
    planned without one beside a session planned on a stated base, whose record
    names it and whose way back carries it, and "the way back on no base is not
    printed" of that session beside the session planned without one, where it
    is.

Nothing here invokes a model.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pytest

import brief_key as brief_key_field
import command_words
import harness_config
import plan_approval
import plan_mandate
import process_tree
import story_ids
import story_lookup
from operating_system import POSIX

import conftest
from test_a_fetched_brief_names_its_canonical_key_and_label import (
    CANONICAL,
    LABEL,
    answer_naming,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    RUN_QUESTION,
    UNDEFINED_STAGE,
    Replies,
    Unusable,
    a_target,
    commits_between,
    files_under,
    next_reserved_id,
    planning_record,
    planning_worktree,
    run_l5_run,
    stories_relative,
)
from test_plan_commit import (
    L5_PLAN,
    PLANNED_WORKFLOW,
    Planning,
    drain,
    remote_refs,
    start_on_a_pty,
    wait_for_the_pty_to_say,
    writes,
)
from test_plan_from_a_brief import (
    KEY,
    a_brief,
    answering_command,
    asking,
    request_given,
)
from test_planner_receives_the_standards import (
    DRAFT_STEP,
    PLACEHOLDER,
    planner_template,
    step_of,
    unsaid,
)
from test_planning_declares_how_hard_it_thinks import (
    SESSION_ARGUMENT,
    arguments_of,
    prompt_of,
    session_id_of,
)
from test_workflow_proposal import (  # noqa: F401 - planning_harness is a fixture used by name
    ADDING,
    DEFAULT_BRANCH,
    RESUMES,
    UNDEFINED,
    build_planning,
    invocations,
    planning_harness,
    story_text,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]

#: The process each place prefixes its lines with, read off the module that
#: names them.
AT_PLANNING = plan_mandate.RECORDED_BY
AT_RUN_TIME = plan_mandate.RUN_RECORDED_BY

#: The answers to the question a session ending with a draft and no story is
#: asked, each composed from the declaration of the choice it answers.
GOES_BACK = conftest.menu_answer(plan_approval.GO_BACK)
KEEPS = conftest.menu_answer(plan_approval.KEEP_DRAFT)
DISCARDS = conftest.menu_answer(plan_approval.DISCARD_DRAFT)

#: The approval menu's question as planning asks it, composed by the module
#: that composes it, so "the menu was shown" is a search for what is printed.
APPROVAL_QUESTION = plan_approval.question(AT_PLANNING, plan_approval.PLANNING_MENU)

#: l5-plan's options, as a developer types them and as this module pastes a
#: printed command back. `--story` is the one brief_key declares.
RESUME_OPTION = "--resume"
BASE_OPTION = "--base"
WORKFLOW_OPTION = "--workflow"
BRIEF_OPTION = "--brief"
STORY_OPTION = brief_key_field.STORY_OPTION

#: The request text a session planned from text is given.
REQUEST = "a story request"

#: How a session planned from the brief is started: under the workflow this
#: module plans under, which the brief names too, so nothing is confirmed.
PLANNING_THE_BRIEF = (WORKFLOW_OPTION, PLANNED_WORKFLOW, KEY)

#: What the stub session writes as its draft.
DRAFT_TEXT = "# The draft as it was last presented\n\nEvery paragraph of it.\n"

#: A file at the top of a working tree that is not the draft, named from the
#: draft's own name so that only the name tells the two apart.
BESIDE_THE_DRAFT = (f"{Path(plan_approval.DRAFT).stem}-beside"
                    f"{Path(plan_approval.DRAFT).suffix}")


# --------------------------------------------------------------------------
# The targets, the sessions, and what is read of them
# --------------------------------------------------------------------------


@contextlib.contextmanager
def standing_in(directory: Path):
    """Compose what follows from `directory`, where l5-plan and l5-run stand.

    The commands they print are typed relative to the directory they were run
    from, so a command composed here for comparison is composed from there.
    """
    previous = os.getcwd()
    os.chdir(directory)
    try:
        yield
    finally:
        os.chdir(previous)


def a_text_target(tmp_path: Path, name: str = "target") -> Planning:
    """A target planning from request text, with a bare origin and the stub
    that appends one line per invocation."""
    return build_planning(tmp_path, name=name)


def a_brief_target(tmp_path: Path, name: str = "briefed") -> Planning:
    """A target whose filed-query command answers the brief with a canonical
    key and a label. The brief names the workflow this module plans under, a
    definition the harness root holds."""
    command = answering_command(
        tmp_path / f"command-{name}",
        answer_naming(brief=a_brief(workflow=PLANNED_WORKFLOW)))
    return asking(tmp_path, name, command)


def the_worktree(planning: Planning, story_id: str) -> Path:
    """The planning worktree of `story_id`, by the one derivation of it, as the
    scripts name it: resolved, since they stand in the resolved target root."""
    return planning_worktree(planning, story_id).resolve()


def the_draft(worktree: Path) -> tuple[str, str]:
    """The stub's write of the draft, at the path orchestration derives."""
    return (str(plan_approval.draft_path(worktree)), DRAFT_TEXT)


def the_story(planning: Planning, story_id: str) -> tuple[str, str]:
    """The stub's write of the story artifact, naming the workflow this module
    plans under, since the targets built here configure one no harness defines."""
    return (stories_relative(planning, story_id),
            story_text(PLANNED_WORKFLOW, story_id=story_id, mandate=False))


def plan(planning: Planning, *arguments: str, reply: str | None = "",
         script: Path = L5_PLAN, **stub) -> subprocess.CompletedProcess:
    """The real l5-plan, run from the target root.

    `reply` is what the terminal holds, followed by the end of input; None
    gives it no terminal at all — an empty pipe, which no system takes for a
    terminal, where Windows answers that the null device is one. stdout and
    stderr are captured apart.
    """
    command = [sys.executable, str(script), *arguments]
    if reply is None:
        return subprocess.run(command, cwd=planning.root, env=planning.env(**stub),
                              input="", capture_output=True,
                              text=True, encoding="utf-8")
    return conftest.run_at_a_terminal(command, reply=reply, cwd=planning.root,
                                      env=planning.env(**stub), capture_output=True,
                                      text=True, encoding="utf-8")


def powershell_words(command: str) -> list[str]:
    """The words PowerShell reads in `command`: bare words, and words in single
    quotes, where a doubled quote is one quote — the two forms the harness
    writes a printed command's words in on Windows."""
    words, index = [], 0
    while index < len(command):
        if command[index] == " ":
            index += 1
            continue
        if command[index] == "'":
            word, index = [], index + 1
            while index < len(command):
                if command[index] == "'":
                    if command[index + 1:index + 2] == "'":
                        word.append("'")
                        index += 2
                        continue
                    index += 1
                    break
                word.append(command[index])
                index += 1
            words.append("".join(word))
            continue
        end = command.find(" ", index)
        end = len(command) if end == -1 else end
        words.append(command[index:end])
        index = end
    return words


def typed_words(command: str) -> list[str]:
    """The words a printed command hands the script it names, the script first.

    On macOS and Linux the command is the script and its words, read by a POSIX
    shell. On Windows it is written for PowerShell as the call operator, the
    interpreter and then the script and its words, so the operator and the
    interpreter are read off it and the rest is what the script is handed.
    """
    if not conftest.ON_WINDOWS:
        return command_words.split(command, system=POSIX)
    words = powershell_words(command)
    assert words[:1] == ["&"] and len(words) > 2, command
    return words[2:]


def go_back(planning: Planning, command: str, *, reply: str | None = "",
            **stub) -> subprocess.CompletedProcess:
    """Run a printed command exactly as a developer pastes it back."""
    typed = typed_words(command)
    return plan(planning, *typed[1:], reply=reply, script=Path(typed[0]), **stub)


def the_way_back_command(planning: Planning, story_id: str, *,
                         key: str | None = None, base: str | None = None,
                         harness_root: Path = HARNESS_ROOT) -> str:
    """The command going back to `story_id`'s kept session, by the one
    composition every line naming it uses. `harness_root` is the harness the
    l5-plan that printed it ran out of, whose script the command names."""
    config = harness_config.load_config(planning.root)
    with standing_in(planning.root):
        return plan_approval.go_back_command(
            harness_root, story_id, base, key, planning.root, config)


def the_way_back(planning: Planning, story_id: str, *,
                 key: str | None = None, base: str | None = None,
                 harness_root: Path = HARNESS_ROOT) -> str:
    """The sentence naming that command, by the same composition."""
    config = harness_config.load_config(planning.root)
    with standing_in(planning.root):
        return plan_approval.go_back_sentence(
            harness_root, story_id, base, key, planning.root, config)


def said_of(planning: Planning, story_id: str) -> list[str]:
    """What a refusal says of `story_id`'s kept session as it stands now —
    open or ended, its draft, the way back — by the one composition the guard
    and l5-run both print."""
    config = harness_config.load_config(planning.root)
    kept = plan_approval.kept_session(planning.root, config, story_id)
    assert kept is not None and kept.kept, kept
    with standing_in(planning.root):
        return plan_approval.kept_session_said(
            AT_RUN_TIME, kept, HARNESS_ROOT, planning.root, config)


def refused_with(result: subprocess.CompletedProcess, lines: list[str]) -> list[str]:
    """The lines of a refusal's list `result` did not print, in the shape the
    shared refusal prints each one."""
    return [line for line in lines if f"  - {line}" not in result.stderr]


def kept_state(planning: Planning, story_id: str) -> dict:
    """Everything keeping a draft keeps, and a refusal must leave as it found.

    The planning worktree's files, the draft among them; its planning record;
    the claim on the id, which is the story branch's ref on the remote, and
    every other ref the remote holds; the worktrees git knows; how many
    sessions have been started; and the developer's own checkout.
    """
    worktree = the_worktree(planning, story_id)
    present = worktree.is_dir()
    record = planning_record(worktree) if present else None
    refs = remote_refs(planning.remote)
    return {
        "worktree files": files_under(worktree) if present else None,
        "planning record": (record.read_text(encoding="utf-8")
                            if record is not None and record.is_file() else None),
        "claim": refs.get(f"refs/heads/{planning.planned_branch(story_id)}"),
        "remote refs": refs,
        "worktrees": planning.git("worktree", "list", "--porcelain").stdout,
        "sessions started": len(invocations(planning)),
        "checkout status": planning.status(),
        "checkout head": planning.head(),
    }


def assert_gone(planning: Planning, story_id: str) -> None:
    """The worktree, its record and the claim on the id are all gone."""
    after = kept_state(planning, story_id)
    assert (after["worktree files"], after["planning record"], after["claim"]) \
        == (None, None, None), after


def assert_kept(planning: Planning, story_id: str, printed: str, *,
                key: str | None = None, base: str | None = None,
                harness_root: Path = HARNESS_ROOT) -> None:
    """The draft, the worktree, its record and the claim are all kept, and
    what was printed names the draft, the worktree and the way back."""
    worktree = the_worktree(planning, story_id)
    draft = plan_approval.draft_path(worktree)
    assert draft.read_text(encoding="utf-8") == DRAFT_TEXT, printed
    assert kept_state(planning, story_id)["claim"] == planning.head(), printed
    record = plan_approval.read_planning_record(worktree)
    assert record.present and record.problems == () and record.session_id, record
    assert str(draft) in printed, printed
    assert str(worktree) in printed, printed
    assert the_way_back(planning, story_id, key=key, base=base,
                        harness_root=harness_root) in printed, printed


def times_asked(printed: str) -> int:
    """How many times the question a draft-only end asks was put.

    Counted by the lines offering each of its choices, which every asking
    prints once each. The counts must agree, so a line that only mentions one
    choice's words is reported rather than counted.
    """
    lines = printed.splitlines()
    counts = {choice.words: sum(choice.words in line for line in lines)
              for choice in plan_approval.DRAFT_QUESTION}
    assert len(set(counts.values())) == 1, counts
    return next(iter(counts.values()))


def resumed_arguments(first: dict) -> list[str]:
    """The arguments a resume of the `first` launch is expected to carry.

    Every one the first carried, in its place, with the session it was started
    under resumed rather than started, and without the request.
    """
    arguments = arguments_of(first)
    at = arguments.index(SESSION_ARGUMENT)
    resumed = [*arguments[:at], RESUMES, session_id_of(first), *arguments[at + 2:]]
    resumed.remove(request_given(first))
    return resumed


def reported_by_git(tree: Path) -> set[str]:
    """Every path `git status` reports in `tree`, untracked files one by one."""
    listed = subprocess.run(
        ["git", "-C", str(tree), "status", "--porcelain", "-uall"],
        capture_output=True, text=True, check=True).stdout
    return {line[3:] for line in listed.splitlines() if line.strip()}


def an_id_after(story_id: str, offset: int) -> str:
    """The id `offset` past `story_id`, spelled as the harness spells one."""
    number = int(re.search(r"\d+", story_id).group(0))
    return story_ids.story_id_of(str(number + offset))


def commit_a_story(planning: Planning, story_id: str, key: str) -> None:
    """Commit and push, on the base, a story recording `key` as its brief: a
    story planned from that brief and since merged."""
    path = planning.root / stories_relative(planning, story_id)
    path.write_text(story_text(PLANNED_WORKFLOW, story_id=story_id)
                    + f"\n{brief_key_field.FIELD}: {key}\n", encoding="utf-8")
    conftest.commit_setup(planning.root, f"merge {story_id}")
    pushed = planning.git("push", "-q")
    assert pushed.returncode == 0, pushed.stderr


def lines_holding(printed: str, text: str) -> list[str]:
    return [line for line in printed.splitlines() if text in line]


# ==========================================================================
# 1. The draft: where the planner writes it, and where git does not see it
# ==========================================================================


#: What the step presenting the draft says since story-268, each statement
#: with the phrases that state it, for the path this session's draft is at.
def draft_step_states(draft: Path) -> dict[str, tuple[str, ...]]:
    return {
        "each time a draft is presented, the whole of it is written": (
            "Each time you present a draft, write the whole of it",),
        "to the path this session's draft is derived at": (
            f"to {draft}, replacing what was there",),
        "the approval request says the story is not written yet": (
            "say outright that the story is not written yet",),
        "that leaving now ends the session before the story is written": (
            "leaving the session now ends it before the story is written",),
        "that l5-plan then offers to bring them back, keep the draft or "
        "discard it": (
            "l5-plan then offers to bring them back to this conversation",
            "to keep the draft for later",
            "or to discard it"),
        "and that typing approve approves": ("typing approve approves the draft",),
    }


#: What the planner is told to say once the artifact is written.
ARTIFACT_WRITTEN_STATES = {
    "the story id is given": ("tell the developer the story id",),
    "the story is said to be written now": ("say that the story is now written",),
    "leaving now is said to bring up the approval menu": (
        "leaving the session now brings up l5-plan's approval menu",),
}


def test_the_planner_is_told_to_write_its_whole_draft_where_l5_plan_looks(tmp_path):
    """The rendered prompt names this session's draft path, and a session
    writing there is asked about its draft; the control is a session writing
    the same text under another name, which is asked nothing and is handled as
    a session that wrote nothing always was."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    draft = plan_approval.draft_path(worktree)

    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))

    (session,) = invocations(planning)
    prompt = prompt_of(session)
    step = step_of(prompt, DRAFT_STEP)
    for statement, phrases in draft_step_states(draft).items():
        assert unsaid(step, phrases) == [], statement
    for statement, phrases in ARTIFACT_WRITTEN_STATES.items():
        assert unsaid(prompt, phrases) == [], statement
    assert times_asked(kept.stdout) == 1, kept.stdout + kept.stderr
    assert draft.read_text(encoding="utf-8") == DRAFT_TEXT

    # The template names the draft's place through a placeholder alone: its
    # name is in no part of it, and is in the rendered step, where the path is.
    template = planner_template()
    assert PLACEHOLDER.findall(step_of(template, DRAFT_STEP))
    assert plan_approval.DRAFT not in template
    assert plan_approval.DRAFT in step

    elsewhere = a_text_target(tmp_path, "elsewhere")
    other_id = next_reserved_id(elsewhere)
    other_tree = the_worktree(elsewhere, other_id)
    nothing = plan(elsewhere, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                   L5_STUB_WRITE=writes((str(other_tree / BESIDE_THE_DRAFT),
                                         DRAFT_TEXT)))
    assert nothing.returncode == 0, nothing.stdout + nothing.stderr
    assert times_asked(nothing.stdout) == 0
    assert_gone(elsewhere, other_id)


def test_git_reports_the_draft_in_no_working_tree_and_removing_the_worktree_removes_it(
        tmp_path):
    """Read while the draft is on disk, in the planning worktree and in the
    developer's own checkout with a file of the draft's name put there; the
    control is a file told from it by its name alone, which each tree reports."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    draft = plan_approval.draft_path(worktree)
    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))
    assert draft.is_file(), kept.stdout + kept.stderr
    in_the_checkout = planning.root / plan_approval.DRAFT
    in_the_checkout.write_text(DRAFT_TEXT, encoding="utf-8")

    for tree in (worktree, planning.root):
        assert plan_approval.DRAFT not in reported_by_git(tree), tree
    for tree in (worktree, planning.root):
        beside = tree / BESIDE_THE_DRAFT
        beside.write_text(DRAFT_TEXT, encoding="utf-8")
        assert BESIDE_THE_DRAFT in reported_by_git(tree), tree
        beside.unlink()
    in_the_checkout.unlink()

    discarded = go_back(planning, the_way_back_command(planning, story_id),
                        reply=DISCARDS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr
    assert not draft.exists()
    assert not worktree.exists()


def test_a_draft_beside_a_written_story_is_gone_before_the_menu_and_trips_no_run_time_check(
        tmp_path):
    """Rejected at the menu, which removes nothing, so a draft gone afterwards
    was gone before it; the control is a session ending with the draft alone,
    which leaves it at the path read here."""
    alone = a_text_target(tmp_path, "draft-alone")
    alone_id = next_reserved_id(alone)
    alone_tree = the_worktree(alone, alone_id)
    kept = plan(alone, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(alone_tree)))
    assert plan_approval.draft_path(alone_tree).is_file(), kept.stdout + kept.stderr

    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    draft = plan_approval.draft_path(worktree)
    rejected = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST,
                    reply=conftest.REJECTS,
                    L5_STUB_WRITE=writes(the_draft(worktree),
                                         the_story(planning, story_id)))
    assert rejected.returncode == 1, rejected.stdout + rejected.stderr
    assert APPROVAL_QUESTION in rejected.stdout
    assert times_asked(rejected.stdout) == 0
    assert (worktree / stories_relative(planning, story_id)).is_file()
    assert not draft.exists()

    # A draft left beside the plan — one that could not be deleted — is not a
    # change the run-time approval refuses a planning worktree for: it asks.
    # And it deletes the draft before its menu, as planning does, since approve
    # and run starts the run in this worktree: the reply rejects, which removes
    # nothing, so a draft gone afterwards was gone before the menu. The control
    # is the session ending with the draft alone above, which leaves it at the
    # path read here.
    draft.write_text(DRAFT_TEXT, encoding="utf-8")
    asked = run_l5_run(planning, story_id, conftest.REJECTS)
    assert RUN_QUESTION in asked.stdout, asked.stdout + asked.stderr
    assert not draft.exists(), asked.stdout + asked.stderr
    # The control: a file of another name in the same place is refused for,
    # by name, before the question.
    (worktree / BESIDE_THE_DRAFT).write_text(DRAFT_TEXT, encoding="utf-8")
    refused = run_l5_run(planning, story_id, conftest.REJECTS)
    assert RUN_QUESTION not in refused.stdout, refused.stdout
    assert BESIDE_THE_DRAFT in refused.stderr, refused.stderr


# ==========================================================================
# 2. The session id, and going back to the same conversation
# ==========================================================================


@conftest.skipped_on_windows(
    "tests/test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to.py"
    "::test_while_a_session_runs_at_a_stand_in_terminal_a_run_or_a_resume_waits_for_its_end")
def test_the_record_names_the_session_while_it_runs_and_a_run_or_a_resume_waits_for_its_end(
        tmp_path):
    """The stub sleeps inside the session, so the record read then was written
    before it. While the session is open l5-run says so and --resume is held
    off; once it has ended, l5-run says that instead and the same --resume
    goes back to it."""
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    process, master = start_on_a_pty(
        [sys.executable, str(L5_PLAN), WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST],
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes(the_draft(worktree)), L5_STUB_SLEEP=600))
    try:
        wait_for_the_pty_to_say(master, "stub sleeping")
        started = planning.session()
        record = plan_approval.read_planning_record(worktree)
        assert record.present and record.problems == (), record
        assert record.session_id == session_id_of(started)
        assert record.workflow == PLANNED_WORKFLOW

        still_open = said_of(planning, story_id)
        before = kept_state(planning, story_id)
        held = run_l5_run(planning, story_id, None)
        assert held.returncode != 0
        assert UNDEFINED_STAGE not in held.stderr, held.stderr
        assert refused_with(held, still_open) == [], held.stderr
        waited = plan(planning, RESUME_OPTION, STORY_OPTION, story_id, reply=KEEPS)
        assert waited.returncode != 0
        assert planning.session() == started, waited.stdout + waited.stderr
        assert kept_state(planning, story_id) == before
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        drain(process, master)

    ended = said_of(planning, story_id)
    assert ended[0] != still_open[0]
    after = run_l5_run(planning, story_id, None)
    assert refused_with(after, ended) == [], after.stderr

    gone_back = plan(planning, RESUME_OPTION, STORY_OPTION, story_id, reply=DISCARDS,
                     L5_STUB_WRITE=writes(the_draft(worktree)))
    assert gone_back.returncode == 0, gone_back.stdout + gone_back.stderr
    resumed = arguments_of(planning.session())
    assert resumed[resumed.index(RESUMES) + 1] == record.session_id
    assert_gone(planning, story_id)


def test_going_back_resumes_the_same_conversation_each_time_with_every_argument_but_the_request(
        tmp_path):
    """Gone back to twice from the question and kept, then gone back to with
    the printed command, where each resumed session ends in an error as a
    conversation Claude Code no longer has would, then discarded; after that
    there is nothing to go back to."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)

    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST,
                reply=GOES_BACK + GOES_BACK + KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))

    assert kept.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE), \
        kept.stdout + kept.stderr
    first, *resumed = invocations(planning)
    assert len(resumed) == 2, kept.stdout
    expected = resumed_arguments(first)
    for one in resumed:
        assert arguments_of(one) == expected
        assert (one["cwd"], one["harness_root"], one["tty"]) \
            == (first["cwd"], first["harness_root"], first["tty"])
    assert first["harness_root"] is not None
    assert Path(first["cwd"]).resolve() == worktree
    assert plan_approval.read_planning_record(worktree).session_id \
        == session_id_of(first)
    assert times_asked(kept.stdout) == 3
    assert_kept(planning, story_id, kept.stdout)

    command = the_way_back_command(planning, story_id)
    discarded = go_back(planning, command, reply=GOES_BACK + DISCARDS,
                        L5_STUB_WRITE=writes(the_draft(worktree)), L5_STUB_EXIT=1)
    later = invocations(planning)[1 + len(resumed):]
    assert len(later) == 2, discarded.stdout + discarded.stderr
    for one in later:
        assert arguments_of(one) == expected
    assert times_asked(discarded.stdout) == 2
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr
    assert_gone(planning, story_id)

    gone = go_back(planning, command, reply=KEEPS)
    assert gone.returncode != 0
    assert len(invocations(planning)) == 1 + len(resumed) + len(later)


#: What the planning record says when it cannot be written, planted below.
UNRECORDED = "the planning record could not be written, as this test arranges"

#: Appended to a copy of plan_approval: a writer of the planning record that
#: fails whenever it is handed a session id, and writes as before otherwise.
A_RECORD_THAT_CANNOT_BE_WRITTEN = f'''

_writes_the_planning_record = write_planning_record


def write_planning_record(*arguments, **named):
    if named.get("session_id"):
        return {UNRECORDED!r}
    return _writes_the_planning_record(*arguments, **named)
'''


def test_a_session_whose_id_could_not_be_recorded_is_gone_back_to_by_this_l5_plan_alone(
        tmp_path, planning_harness):
    """Run out of a copy of the harness whose record cannot be written: the
    session is still gone back to from the question, the kept draft's lines say
    a later l5-plan cannot go back to it, and a later one cannot."""
    approval = planning_harness / "orchestration" / "plan_approval.py"
    # Written to, so it has to be the copy: a path resolving into this
    # repository would be the shipped module.
    assert HARNESS_ROOT not in approval.resolve().parents, approval
    approval.write_text(approval.read_text(encoding="utf-8")
                        + A_RECORD_THAT_CANNOT_BE_WRITTEN, encoding="utf-8")
    script = planning_harness / "scripts" / "l5-plan"
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    draft = plan_approval.draft_path(worktree)

    kept = plan(planning, WORKFLOW_OPTION, ADDING["name"], REQUEST,
                reply=GOES_BACK + KEEPS, script=script,
                L5_STUB_WRITE=writes(the_draft(worktree)))

    assert kept.returncode != 0, kept.stdout + kept.stderr
    assert len(lines_holding(kept.stdout, UNRECORDED)) == 1, kept.stdout
    first, resumed = invocations(planning)
    assert arguments_of(resumed) == resumed_arguments(first)
    assert not plan_approval.read_planning_record(worktree).present
    for line in plan_approval.kept_lines(AT_PLANNING, draft, worktree, "",
                                         recorded=False):
        assert line in kept.stdout, kept.stdout

    later = plan(planning, RESUME_OPTION, STORY_OPTION, story_id, reply=KEEPS,
                 script=script)
    assert later.returncode != 0
    assert len(invocations(planning)) == 2


# ==========================================================================
# 3. The question, and what keeping keeps
# ==========================================================================


@pytest.mark.parametrize("chosen", plan_approval.DRAFT_QUESTION,
                         ids=lambda choice: choice.words)
def test_the_question_offers_each_choice_and_asks_again_on_an_answer_naming_none(
        tmp_path, capsys, chosen):
    """An empty answer, a blank one and a number the approval menu answers but
    this question does not each ask again, and the fourth answer is chosen."""
    offered = {choice.number for choice in plan_approval.DRAFT_QUESTION}
    off_the_question = [choice for choice in plan_approval.MENU
                        if choice.number not in offered]
    assert off_the_question, "every number the menu answers is on the question too"
    stream = Replies("\n", "   \n", conftest.menu_answer(off_the_question[0]),
                     conftest.menu_answer(chosen))
    worktree = tmp_path / "planning-worktree"
    draft = plan_approval.draft_path(worktree)

    assert plan_approval.ask_about_draft(
        AT_PLANNING, "a story", draft, worktree, stream=stream) == chosen
    assert stream.reads == 4
    printed = capsys.readouterr().out
    for choice in plan_approval.DRAFT_QUESTION:
        assert choice.words in printed
    assert str(worktree) in printed
    assert str(draft) in printed


def test_the_end_of_input_or_no_terminal_at_the_question_chooses_nothing(tmp_path):
    worktree = tmp_path / "planning-worktree"
    draft = plan_approval.draft_path(worktree)

    ended = Replies("\n", "")
    assert plan_approval.ask_about_draft(
        AT_PLANNING, "a story", draft, worktree, stream=ended) is None
    assert ended.reads == 2

    headless = Replies(terminal=False)
    assert plan_approval.ask_about_draft(
        AT_PLANNING, "a story", draft, worktree, stream=headless) is None
    assert headless.reads == 0


def test_a_kept_draft_whose_session_was_not_recorded_names_no_way_back(tmp_path):
    """The lines every keeping outcome ends with, recorded and not: both name
    the draft and the worktree; only the recorded one names the way back,
    which the other replaces with saying a later l5-plan cannot go back."""
    worktree = tmp_path / "planning-worktree"
    draft = plan_approval.draft_path(worktree)
    way_back = "the way back, as the caller composed it"

    recorded = plan_approval.kept_lines(AT_PLANNING, draft, worktree, way_back, True)
    unrecorded = plan_approval.kept_lines(AT_PLANNING, draft, worktree, way_back, False)

    for lines in (recorded, unrecorded):
        assert any(str(draft) in line and str(worktree) in line for line in lines)
    assert any(way_back in line for line in recorded)
    assert not any(way_back in line for line in unrecorded)
    assert any("cannot be gone back to from a later l5-plan" in line
               for line in unrecorded), unrecorded


#: Each way a draft-only end is left without a choice that removes anything,
#: as the reply the terminal holds; None is no terminal at all.
LEAVINGS = {
    "keep the draft and leave": KEEPS,
    "the end of input": "",
    "no terminal": None,
}


@pytest.mark.parametrize("leaving", sorted(LEAVINGS))
def test_each_way_of_leaving_a_draft_keeps_it_and_names_the_way_back(tmp_path, leaving):
    """The control is discarding the same session, which gives back the
    claim, removes the worktree with the draft in it, says so and exits 0."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    reply = LEAVINGS[leaving]

    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=reply,
                L5_STUB_WRITE=writes(the_draft(worktree)))

    assert kept.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE), \
        kept.stdout + kept.stderr
    assert times_asked(kept.stdout) == (0 if reply is None else 1)
    assert_kept(planning, story_id, kept.stdout)

    discarded = go_back(planning, the_way_back_command(planning, story_id),
                        reply=DISCARDS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr
    assert_gone(planning, story_id)
    after_the_choice = discarded.stdout[
        discarded.stdout.index(plan_approval.DISCARD_DRAFT.words):]
    assert str(plan_approval.draft_path(worktree)) in after_the_choice


@conftest.skipped_on_windows(
    "tests/test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to.py"
    "::test_a_session_held_at_the_question_at_a_stand_in_terminal_holds_off_a_run_and_a_second_plan_and_an_interrupt_keeps_it")
def test_a_session_held_at_the_question_holds_off_a_run_and_a_second_plan_and_an_interrupt_keeps_it(
        tmp_path):
    """Planned from a brief, gone back to once, and held at the second
    question while l5-run and a second plan of the brief are each refused —
    so the lock is held across going back — and then interrupted there."""
    planning = a_brief_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    process, master = start_on_a_pty(
        [sys.executable, str(L5_PLAN), *PLANNING_THE_BRIEF],
        cwd=planning.root, env=planning.env(L5_STUB_WRITE=writes(the_draft(worktree))))
    heard, interrupted = "", False
    try:
        heard += wait_for_the_pty_to_say(master, plan_approval.DISCARD_DRAFT.words)
        os.write(master, GOES_BACK.encode())
        heard += wait_for_the_pty_to_say(master, plan_approval.DISCARD_DRAFT.words)
        first, resumed = invocations(planning)
        assert arguments_of(resumed) == resumed_arguments(first)
        record = plan_approval.read_planning_record(worktree)
        assert (record.workflow, record.brief_key, record.brief_label,
                record.session_id) \
            == (PLANNED_WORKFLOW, CANONICAL, LABEL, session_id_of(first))

        still_open = said_of(planning, story_id)
        before = kept_state(planning, story_id)
        held = run_l5_run(planning, story_id, None)
        again = plan(planning, *PLANNING_THE_BRIEF, reply=None)
        for refused in (held, again):
            assert refused.returncode != 0
            assert refused_with(refused, still_open) == [], refused.stderr
        assert UNDEFINED_STAGE not in held.stderr
        assert kept_state(planning, story_id) == before

        os.killpg(process.pid, signal.SIGINT)
        interrupted = True
    finally:
        if not interrupted:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        status, rest = drain(process, master)

    printed = heard + rest
    assert status == plan_approval.INTERRUPTED_EXIT_CODE, printed
    assert times_asked(printed) == 2
    assert_kept(planning, story_id, printed, key=CANONICAL)
    assert said_of(planning, story_id)[0] != still_open[0]


#: What a planted hold prints once the process is inside it, so a case knows
#: the interrupt it sends lands there.
HELD = "held inside the planted function, as this test arranges"

#: The variable arming a planted hold. The l5-plan a case interrupts is started
#: with it; the l5-plan that then goes back to the session is not, so it is
#: not held.
ARMS_THE_HOLD = "L5_TEST_ARMS_THE_HOLD"

#: What Python prints at the head of an uncaught exception's report, which a
#: process dying by an interrupt nothing caught prints.
TRACEBACK = "Traceback (most recent call last)"


def a_hold_in(function: str) -> str:
    """Appended to a copy of plan_approval: `function` wrapped so that the
    first call in a process the hold is armed in prints HELD and blocks until a
    signal arrives, reading no clock, and every other call does what it did."""
    return f'''


_unheld_{function} = {function}
_held_{function} = []


def {function}(*arguments, **named):
    import os as _os
    import signal as _signal
    if _os.environ.get({ARMS_THE_HOLD!r}) and not _held_{function}:
        _held_{function}.append(True)
        print({HELD!r}, flush=True)
        _signal.pause()
    return _unheld_{function}(*arguments, **named)
'''


def interrupted_once_held(command: list[str], *, cwd: Path, env: dict,
                          answer_first: str = "") -> tuple[int, str]:
    """Start `command` on a pty, answer the question a draft-only end asks
    with `answer_first` once it is asked where one is given, interrupt the
    process group once the planted hold says it is holding, and drain it.
    Returns the status and everything printed."""
    process, master = start_on_a_pty(command, cwd=cwd, env=env)
    heard, interrupted = "", False
    try:
        if answer_first:
            heard += wait_for_the_pty_to_say(master, plan_approval.DISCARD_DRAFT.words)
            os.write(master, answer_first.encode())
        heard += wait_for_the_pty_to_say(master, HELD)
        os.killpg(process.pid, signal.SIGINT)
        interrupted = True
    finally:
        if not interrupted:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        status, rest = drain(process, master)
    return status, heard + rest


#: Where an interrupt lands after a session ends with a draft and no story and
#: outside the question: each as the function l5-plan is held in there, and
#: whether the question is answered with discard first to reach it.
INTERRUPTED_WINDOWS = {
    "before the question, while the way back is composed":
        (plan_approval.go_back_sentence.__name__, False),
    "during a discard, while the claim is given back":
        (plan_approval.give_back.__name__, True),
}


@conftest.skipped_on_windows(
    "tests/test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to.py"
    "::test_an_interrupt_raised_after_a_draft_only_end_exits_interrupted_wherever_it_lands")
@pytest.mark.parametrize("window", sorted(INTERRUPTED_WINDOWS))
def test_an_interrupt_after_a_draft_only_end_exits_interrupted_wherever_it_lands(
        tmp_path, planning_harness, window):
    """Run out of a copy of the harness holding l5-plan inside each window,
    on a pty, and interrupted there. Each exits with the interrupted status
    and no traceback; interrupted before the question, the draft, the worktree,
    the record and the claim are kept and the way back is printed, and pasted
    back it goes back to the recorded session. The interrupt at the question
    itself is the case above."""
    held_in, discards = INTERRUPTED_WINDOWS[window]
    approval = planning_harness / "orchestration" / "plan_approval.py"
    # Written to, so it has to be the copy: a path resolving into this
    # repository would be the shipped module.
    assert HARNESS_ROOT not in approval.resolve().parents, approval
    approval.write_text(approval.read_text(encoding="utf-8") + a_hold_in(held_in),
                        encoding="utf-8")
    harness_root = planning_harness.resolve()
    script = harness_root / "scripts" / "l5-plan"

    # What "no traceback" and "not dead by the signal" are read against: the
    # same planted hold, entered in a process where nothing guards it and
    # interrupted the same way, dies by the signal and prints a traceback the
    # same reading finds. A hold that swallowed the interrupt itself would
    # otherwise pass both below without l5-plan answering anything.
    unguarded_status, unguarded = interrupted_once_held(
        [sys.executable, "-c",
         f"import sys; sys.path.insert(0, {str(approval.parent)!r}); "
         f"import plan_approval; plan_approval.{held_in}()"],
        cwd=tmp_path, env={**os.environ, ARMS_THE_HOLD: "1"})
    assert unguarded_status == -signal.SIGINT, unguarded
    assert TRACEBACK in unguarded, unguarded

    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    status, printed = interrupted_once_held(
        [sys.executable, str(script), WORKFLOW_OPTION, ADDING["name"], REQUEST],
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes(the_draft(worktree)),
                         **{ARMS_THE_HOLD: "1"}),
        answer_first=DISCARDS if discards else "")

    assert len(invocations(planning)) == 1, printed
    assert status == plan_approval.INTERRUPTED_EXIT_CODE, printed
    assert TRACEBACK not in printed, printed
    if discards:
        return
    assert_kept(planning, story_id, printed, harness_root=harness_root)

    gone_back = go_back(
        planning, the_way_back_command(planning, story_id, harness_root=harness_root),
        reply=DISCARDS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert gone_back.returncode == 0, gone_back.stdout + gone_back.stderr
    first, resumed = invocations(planning)
    assert arguments_of(resumed) == resumed_arguments(first)
    assert_gone(planning, story_id)


# --------------------------------------------------------------------------
# The same three cases on every system
#
# The three cases above drive l5-plan on a pty and interrupt it with a signal
# sent to its process group, which Windows has neither of. Each is checked on
# Windows by its counterpart below, which runs on every system: the session is
# started through a stand-in for a terminal that the case answers as it goes,
# it is stopped with everything it started through the platform layer's own
# stop, and an interrupt is what Ctrl-C at a read is on every system — a
# KeyboardInterrupt raised where the read was, or where the planted hold is.
# --------------------------------------------------------------------------

#: The line the stand-in terminal reads as Ctrl-C, raising KeyboardInterrupt
#: at the read that reads it.
CTRL_C = "\x03\n"

#: Where `conftest.TERMINAL_STAND_IN` declares its stand-in's iteration, which
#: the reader below is put in front of, so the stand-in is the shared one with
#: that one method added rather than a second copy of it.
STAND_IN_ANCHOR = "    def __iter__(self):\n"

#: The reader the stand-in gains: a line, unless it is `CTRL_C`.
READS_CTRL_C = (
    "    def readline(self, *limit):\n"
    "        line = self._stream.readline(*limit)\n"
    f"        if line == {CTRL_C!r}:\n"
    "            raise KeyboardInterrupt\n"
    "        return line\n"
)


def answered_as_it_goes_stand_in() -> str:
    """The shared stand-in terminal, reading `CTRL_C` as Ctrl-C."""
    assert conftest.TERMINAL_STAND_IN.count(STAND_IN_ANCHOR) == 1, \
        "the shared stand-in no longer declares the iteration this reader goes before"
    return conftest.TERMINAL_STAND_IN.replace(
        STAND_IN_ANCHOR, READS_CTRL_C + STAND_IN_ANCHOR)


class AnsweredAsItGoes:
    """A harness script at a stand-in terminal a case answers as it goes.

    `command` is an interpreter and the script, then its arguments. Standard
    input is a pipe the stand-in answers is a terminal; standard output and
    standard error are one pipe, read as the script prints. Leaving the block
    stops the script with everything it started, through `process_tree`, where
    it had not ended already.
    """

    def __init__(self, command: list[str], *, cwd: Path, env: dict):
        self.process = process_tree.start(
            [command[0], "-c", answered_as_it_goes_stand_in(), *command[1:]],
            cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT)
        self.heard = b""
        self.status: int | None = None

    @property
    def printed(self) -> str:
        return self.heard.decode("utf-8", "replace")

    def until(self, text: str, times: int = 1) -> None:
        """Read until `text` has been printed `times` times in all; fails naming
        what was printed where the script ends first. Reads no clock: a read
        returns as soon as the script prints anything."""
        while self.printed.count(text) < times:
            chunk = os.read(self.process.stdout.fileno(), 4096)
            if not chunk:
                pytest.fail(f"the script ended before printing {text!r} "
                            f"{times} time(s):\n{self.printed}")
            self.heard += chunk

    def answer(self, reply: str) -> None:
        self.process.stdin.write(reply.encode("utf-8"))
        self.process.stdin.flush()

    def ended(self) -> tuple[int, str]:
        """Read to the end of what the script prints and wait for it; its
        status and everything it printed."""
        self.heard += self.process.stdout.read()
        self.status = self.process.wait()
        return self.status, self.printed

    def __enter__(self) -> "AnsweredAsItGoes":
        return self

    def __exit__(self, *raised) -> bool:
        if self.status is None:
            process_tree.stop(self.process)
            self.ended()
        with contextlib.suppress(OSError):
            self.process.stdin.close()
        return False


def test_while_a_session_runs_at_a_stand_in_terminal_a_run_or_a_resume_waits_for_its_end(
        tmp_path):
    """The record, the hold-off and the resume of the case that holds its
    session open on a pty, with the session held open at the stand-in and
    stopped through the platform layer."""
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    with AnsweredAsItGoes(
            [sys.executable, str(L5_PLAN), WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST],
            cwd=planning.root,
            env=planning.env(L5_STUB_WRITE=writes(the_draft(worktree)),
                             L5_STUB_SLEEP=600)) as session:
        session.until("stub sleeping")
        started = planning.session()
        record = plan_approval.read_planning_record(worktree)
        assert record.present and record.problems == (), record
        assert record.session_id == session_id_of(started)
        assert record.workflow == PLANNED_WORKFLOW

        still_open = said_of(planning, story_id)
        before = kept_state(planning, story_id)
        held = run_l5_run(planning, story_id, None)
        assert held.returncode != 0
        assert UNDEFINED_STAGE not in held.stderr, held.stderr
        assert refused_with(held, still_open) == [], held.stderr
        waited = plan(planning, RESUME_OPTION, STORY_OPTION, story_id, reply=KEEPS)
        assert waited.returncode != 0
        assert planning.session() == started, waited.stdout + waited.stderr
        assert kept_state(planning, story_id) == before

    ended = said_of(planning, story_id)
    assert ended[0] != still_open[0]
    after = run_l5_run(planning, story_id, None)
    assert refused_with(after, ended) == [], after.stderr

    gone_back = plan(planning, RESUME_OPTION, STORY_OPTION, story_id, reply=DISCARDS,
                     L5_STUB_WRITE=writes(the_draft(worktree)))
    assert gone_back.returncode == 0, gone_back.stdout + gone_back.stderr
    resumed = arguments_of(planning.session())
    assert resumed[resumed.index(RESUMES) + 1] == record.session_id
    assert_gone(planning, story_id)


def test_a_session_held_at_the_question_at_a_stand_in_terminal_holds_off_a_run_and_a_second_plan_and_an_interrupt_keeps_it(
        tmp_path):
    """The case held at the second question on a pty, held there at the
    stand-in instead and interrupted by Ctrl-C at that question's read."""
    planning = a_brief_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    with AnsweredAsItGoes(
            [sys.executable, str(L5_PLAN), *PLANNING_THE_BRIEF],
            cwd=planning.root,
            env=planning.env(L5_STUB_WRITE=writes(the_draft(worktree)))) as session:
        session.until(plan_approval.DISCARD_DRAFT.words)
        session.answer(GOES_BACK)
        session.until(plan_approval.DISCARD_DRAFT.words, times=2)
        first, resumed = invocations(planning)
        assert arguments_of(resumed) == resumed_arguments(first)
        record = plan_approval.read_planning_record(worktree)
        assert (record.workflow, record.brief_key, record.brief_label,
                record.session_id) \
            == (PLANNED_WORKFLOW, CANONICAL, LABEL, session_id_of(first))

        still_open = said_of(planning, story_id)
        before = kept_state(planning, story_id)
        held = run_l5_run(planning, story_id, None)
        again = plan(planning, *PLANNING_THE_BRIEF, reply=None)
        for refused in (held, again):
            assert refused.returncode != 0
            assert refused_with(refused, still_open) == [], refused.stderr
        assert UNDEFINED_STAGE not in held.stderr
        assert kept_state(planning, story_id) == before

        session.answer(CTRL_C)
        status, printed = session.ended()

    assert status == plan_approval.INTERRUPTED_EXIT_CODE, printed
    assert times_asked(printed) == 2
    assert_kept(planning, story_id, printed, key=CANONICAL)
    assert said_of(planning, story_id)[0] != still_open[0]


#: The lines of the planted hold that print HELD and wait for a signal, which
#: the interrupt below takes the place of.
WAITS_FOR_THE_SIGNAL = f"        print({HELD!r}, flush=True)\n        _signal.pause()\n"


def an_interrupt_in(function: str) -> str:
    """The planted hold, raising KeyboardInterrupt where it would have waited
    for the signal — which is what an interrupt landing there raises."""
    held = a_hold_in(function)
    assert held.count(WAITS_FOR_THE_SIGNAL) == 1, held
    return held.replace(WAITS_FOR_THE_SIGNAL, "        raise KeyboardInterrupt\n")


@pytest.mark.parametrize("window", sorted(INTERRUPTED_WINDOWS))
def test_an_interrupt_raised_after_a_draft_only_end_exits_interrupted_wherever_it_lands(
        tmp_path, planning_harness, window):
    """The case that interrupts a planted hold on a pty, with the interrupt
    raised in the planted function itself and the session at the stand-in
    terminal. The control is the same: the same planted function called where
    nothing guards it dies of the interrupt and prints a traceback."""
    held_in, discards = INTERRUPTED_WINDOWS[window]
    approval = planning_harness / "orchestration" / "plan_approval.py"
    # Written to, so it has to be the copy: a path resolving into this
    # repository would be the shipped module.
    assert HARNESS_ROOT not in approval.resolve().parents, approval
    approval.write_text(approval.read_text(encoding="utf-8") + an_interrupt_in(held_in),
                        encoding="utf-8")
    harness_root = planning_harness.resolve()
    script = harness_root / "scripts" / "l5-plan"

    unguarded = subprocess.run(
        [sys.executable, "-c",
         f"import sys; sys.path.insert(0, {str(approval.parent)!r}); "
         f"import plan_approval; plan_approval.{held_in}()"],
        cwd=tmp_path, env={**os.environ, ARMS_THE_HOLD: "1"},
        capture_output=True, text=True, encoding="utf-8")
    assert unguarded.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE), unguarded
    assert TRACEBACK in unguarded.stderr, unguarded.stderr

    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    interrupted = conftest.run_at_a_terminal(
        [sys.executable, str(script), WORKFLOW_OPTION, ADDING["name"], REQUEST],
        reply=DISCARDS if discards else "",
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes(the_draft(worktree)),
                         **{ARMS_THE_HOLD: "1"}),
        capture_output=True, text=True, encoding="utf-8")
    printed = interrupted.stdout + interrupted.stderr

    assert len(invocations(planning)) == 1, printed
    assert interrupted.returncode == plan_approval.INTERRUPTED_EXIT_CODE, printed
    assert TRACEBACK not in printed, printed
    if discards:
        return
    assert_kept(planning, story_id, interrupted.stdout, harness_root=harness_root)

    gone_back = go_back(
        planning, the_way_back_command(planning, story_id, harness_root=harness_root),
        reply=DISCARDS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert gone_back.returncode == 0, gone_back.stdout + gone_back.stderr
    first, resumed = invocations(planning)
    assert arguments_of(resumed) == resumed_arguments(first)
    assert_gone(planning, story_id)


# ==========================================================================
# 4. A story written after a draft is approved exactly as one written without
# ==========================================================================


def written_beside_the_draft(planning: Planning, story_id: str,
                             worktree: Path) -> subprocess.CompletedProcess:
    return plan(planning, *PLANNING_THE_BRIEF, reply=conftest.APPROVES,
                L5_STUB_WRITE=writes(the_draft(worktree),
                                     the_story(planning, story_id)))


def written_on_going_back(planning: Planning, story_id: str,
                          worktree: Path) -> subprocess.CompletedProcess:
    return plan(planning, *PLANNING_THE_BRIEF, reply=GOES_BACK + conftest.APPROVES,
                L5_STUB_WRITE=writes(the_draft(worktree)),
                L5_STUB_WRITE_ON_RESUME=writes(the_draft(worktree),
                                               the_story(planning, story_id)))


def written_on_resuming_later(planning: Planning, story_id: str,
                              worktree: Path) -> subprocess.CompletedProcess:
    kept = plan(planning, *PLANNING_THE_BRIEF, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))
    assert kept.returncode != 0, kept.stdout + kept.stderr
    return go_back(planning, the_way_back_command(planning, story_id, key=CANONICAL),
                   reply=conftest.APPROVES,
                   L5_STUB_WRITE=writes(the_draft(worktree),
                                        the_story(planning, story_id)))


DRAFTED: dict[str, Callable[[Planning, str, Path], subprocess.CompletedProcess]] = {
    "written beside the draft": written_beside_the_draft,
    "written on going back from the question": written_on_going_back,
    "written on going back later with --resume": written_on_resuming_later,
}


def after_the_approval(printed: str, where: Path) -> str:
    """What was printed from the approval menu on, with the twin's own
    directory and every digit masked: the twins stand in different
    directories, and approve at different moments, which the mandate's
    timestamp records. Nothing else told apart may differ."""
    assert APPROVAL_QUESTION in printed, printed
    shown = printed[printed.index(APPROVAL_QUESTION):]
    for place in sorted({str(where.resolve()), str(where)}, key=len, reverse=True):
        shown = shown.replace(place, "<twin>")
    return re.sub(r"\d", "0", shown)


@pytest.mark.parametrize("drafted", sorted(DRAFTED))
def test_a_story_written_after_a_draft_is_approved_exactly_as_one_written_without(
        tmp_path, drafted):
    """Two targets built alike. One session writes a draft and then its story,
    the other writes its story alone; both approve and exit, and what each
    printed from the menu on, what each committed and pushed, and what each
    left are compared whole."""
    twins = {twin: a_brief_target(tmp_path / twin) for twin in ("drafted", "direct")}
    story_id = next_reserved_id(twins["drafted"])
    assert next_reserved_id(twins["direct"]) == story_id
    worktree = the_worktree(twins["drafted"], story_id)

    ended = DRAFTED[drafted](twins["drafted"], story_id, worktree)
    direct = plan(twins["direct"], *PLANNING_THE_BRIEF, reply=conftest.APPROVES,
                  L5_STUB_WRITE=writes(the_story(twins["direct"], story_id)))

    assert (ended.returncode, direct.returncode) == (0, 0), \
        ended.stdout + ended.stderr + direct.stdout + direct.stderr
    assert times_asked(direct.stdout) == 0
    assert after_the_approval(ended.stdout, tmp_path / "drafted") \
        == after_the_approval(direct.stdout, tmp_path / "direct")
    commits = {
        twin: commits_between(planning.remote, planning.head(),
                              f"refs/heads/{planning.planned_branch(story_id)}")
        for twin, planning in twins.items()
    }
    assert commits["drafted"] == commits["direct"]
    committed = [path for _, paths in commits["drafted"] for path in paths]
    assert stories_relative(twins["drafted"], story_id) in committed
    assert not any(Path(path).name == plan_approval.DRAFT for path in committed)
    assert not worktree.exists()
    assert not the_worktree(twins["direct"], story_id).exists()


# ==========================================================================
# 5. l5-plan --resume
# ==========================================================================


@dataclass
class Naming:
    """A target and how a session is planned in it, and how the command going
    back to that session is expected to name the story."""

    planning: Planning
    request: tuple[str, ...]
    key: str | None
    base: str | None
    names_it: Callable[[str], list[str]]
    by_key: bool


def by_the_brief(tmp_path: Path) -> Naming:
    return Naming(a_brief_target(tmp_path), (KEY,), CANONICAL, None,
                  lambda story_id: [CANONICAL], True)


def by_the_brief_on_a_stated_base(tmp_path: Path) -> Naming:
    return Naming(a_brief_target(tmp_path), (KEY,), CANONICAL, DEFAULT_BRANCH,
                  lambda story_id: [CANONICAL], True)


def by_its_number_where_another_story_records_the_brief(tmp_path: Path) -> Naming:
    planning = a_brief_target(tmp_path)
    commit_a_story(planning, next_reserved_id(planning), CANONICAL)
    return Naming(planning, (KEY,), CANONICAL, None,
                  lambda story_id: [STORY_OPTION, story_id], False)


def by_its_number_where_it_was_planned_from_text(tmp_path: Path) -> Naming:
    return Naming(a_text_target(tmp_path), (REQUEST,), None, None,
                  lambda story_id: [STORY_OPTION, story_id], False)


NAMINGS = {
    "by the brief no other story records": by_the_brief,
    "by the brief, on the base it was planned on": by_the_brief_on_a_stated_base,
    "by its number, where another story records the brief":
        by_its_number_where_another_story_records_the_brief,
    "by its number, where it was planned from text":
        by_its_number_where_it_was_planned_from_text,
}


@pytest.mark.parametrize("naming", sorted(NAMINGS))
def test_the_printed_command_names_the_story_as_the_lookup_reaches_it_and_goes_back(
        tmp_path, naming):
    """The kept draft's lines carry the command; pasted back, it resumes the
    recorded session, whose end is handled as the first one's is."""
    case = NAMINGS[naming](tmp_path)
    planning = case.planning
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    stated = [BASE_OPTION, case.base] if case.base else []

    kept = plan(planning, *stated, WORKFLOW_OPTION, PLANNED_WORKFLOW, *case.request,
                reply=KEEPS, L5_STUB_WRITE=writes(the_draft(worktree)))

    assert kept.returncode != 0, kept.stdout + kept.stderr
    assert_kept(planning, story_id, kept.stdout, key=case.key, base=case.base)
    command = the_way_back_command(planning, story_id, key=case.key, base=case.base)
    typed = typed_words(command)
    assert typed[1:] == [*stated, RESUME_OPTION, *case.names_it(story_id)]
    if case.by_key:
        found = story_lookup.look_up(typed[-1], HARNESS_ROOT, planning.root,
                                     harness_config.load_config(planning.root))
        assert found.story_id == story_id, found

    (first,) = invocations(planning)
    gone_back = go_back(planning, command, reply=DISCARDS,
                        L5_STUB_WRITE=writes(the_draft(worktree)))
    assert gone_back.returncode == 0, gone_back.stdout + gone_back.stderr
    _, resumed = invocations(planning)
    assert arguments_of(resumed) == resumed_arguments(first)
    assert times_asked(gone_back.stdout) == 1
    assert_gone(planning, story_id)


@dataclass
class Kept:
    """A text-planned session kept with its draft, which --resume is asked
    to go back to."""

    planning: Planning
    story_id: str
    worktree: Path


#: A brief key no story records, and one two stories record.
UNRECORDED_KEY = "xyzzy-a-brief-no-story-records"
SHARED_KEY = "xyzzy-a-brief-two-stories-record"


def resuming(kept: Kept) -> list[str]:
    return [RESUME_OPTION, STORY_OPTION, kept.story_id]


def nothing_wrong(kept: Kept):
    return resuming(kept), KEEPS, ()


def request_text_beside_it(kept: Kept):
    return [RESUME_OPTION, *REQUEST.split()], KEEPS, (REQUEST,)


def a_brief_beside_it(kept: Kept):
    return [BRIEF_OPTION, KEY, *resuming(kept)], KEEPS, (KEY,)


def a_workflow_beside_it(kept: Kept):
    return [WORKFLOW_OPTION, PLANNED_WORKFLOW, *resuming(kept)], KEEPS, (PLANNED_WORKFLOW,)


def a_key_no_story_records(kept: Kept):
    return [RESUME_OPTION, UNRECORDED_KEY], KEEPS, (UNRECORDED_KEY,)


def a_key_two_stories_record(kept: Kept):
    merged = [an_id_after(kept.story_id, offset) for offset in (10, 11)]
    for story_id in merged:
        commit_a_story(kept.planning, story_id, SHARED_KEY)
    return [RESUME_OPTION, SHARED_KEY], KEEPS, tuple(merged)


def a_story_no_planning_worktree_holds(kept: Kept):
    other = an_id_after(kept.story_id, 10)
    return [RESUME_OPTION, STORY_OPTION, other], KEEPS, (other,)


def a_worktree_already_holding_a_plan(kept: Kept):
    written, text = the_story(kept.planning, kept.story_id)
    path = kept.worktree / written
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    with standing_in(kept.planning.root):
        offered = plan_approval.offer_sentence(HARNESS_ROOT, kept.story_id)
    return resuming(kept), KEEPS, (offered,)


def an_unreadable_planning_record(kept: Kept):
    planning_record(kept.worktree).write_text("{ this is not json\n", encoding="utf-8")
    return resuming(kept), KEEPS, (plan_approval.PLANNING_RECORD,)


def a_record_naming_no_session(kept: Kept):
    """The record as an l5-plan older than the session id wrote it."""
    assert plan_approval.write_planning_record(kept.worktree, PLANNED_WORKFLOW, None) == ""
    return resuming(kept), KEEPS, (str(kept.worktree),)


def a_record_naming_a_workflow_with_no_definition(kept: Kept):
    session_id = plan_approval.read_planning_record(kept.worktree).session_id
    assert session_id
    assert plan_approval.write_planning_record(
        kept.worktree, UNDEFINED, None, session_id=session_id) == ""
    return resuming(kept), KEEPS, (UNDEFINED,)


def no_terminal(kept: Kept):
    return resuming(kept), None, ()


NOTHING_WRONG = "nothing wrong"

RESUME_BREAKAGES = {
    NOTHING_WRONG: nothing_wrong,
    "request text beside it": request_text_beside_it,
    "--brief beside it": a_brief_beside_it,
    "--workflow beside it": a_workflow_beside_it,
    "a key no story records": a_key_no_story_records,
    "a key two stories record": a_key_two_stories_record,
    "a story no planning worktree holds": a_story_no_planning_worktree_holds,
    "a worktree already holding a plan": a_worktree_already_holding_a_plan,
    "an unreadable planning record": an_unreadable_planning_record,
    "a record naming no session": a_record_naming_no_session,
    "a record naming a workflow with no definition":
        a_record_naming_a_workflow_with_no_definition,
    "no terminal": no_terminal,
}


@pytest.mark.parametrize("breakage", sorted(RESUME_BREAKAGES))
def test_resume_refuses_invoking_and_changing_nothing(tmp_path, breakage):
    """Each breakage is the only difference from the row with nothing wrong,
    where --resume goes back to the session; a refusal names what it found
    where there is something to name. A session still open is the sleeping
    case above."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    first = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                 L5_STUB_WRITE=writes(the_draft(worktree)))
    assert first.returncode != 0, first.stdout + first.stderr
    arguments, reply, found = RESUME_BREAKAGES[breakage](
        Kept(planning, story_id, worktree))
    before = kept_state(planning, story_id)

    result = plan(planning, *arguments, reply=reply,
                  L5_STUB_WRITE=writes(the_draft(worktree)))

    after = kept_state(planning, story_id)
    if breakage == NOTHING_WRONG:
        assert after["sessions started"] == before["sessions started"] + 1, \
            result.stdout + result.stderr
        return
    assert result.returncode != 0
    assert after == before, result.stdout + result.stderr
    for text in found:
        assert text in result.stderr, result.stderr


#: A brief key holding whitespace, as `--brief` takes and records one.
SPACED_KEY = "a brief key holding whitespace"


def test_a_brief_key_holding_whitespace_is_gone_back_to_by_the_command_printed_for_it(
        tmp_path):
    """The kept session's record is rewritten to name a key holding whitespace,
    keeping its workflow and its session, as the record-rewriting rows above
    do. The command composed for that key names it after --resume as one
    argument, and pasted back it goes back to the session; several words after
    --resume stay request text, which the row of the refusals above holds."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))
    assert kept.returncode != 0, kept.stdout + kept.stderr
    session_id = plan_approval.read_planning_record(worktree).session_id
    assert session_id
    assert plan_approval.write_planning_record(
        worktree, PLANNED_WORKFLOW, SPACED_KEY, session_id=session_id) == ""

    command = the_way_back_command(planning, story_id, key=SPACED_KEY)
    assert typed_words(command)[1:] == [RESUME_OPTION, SPACED_KEY], command
    gone_back = go_back(planning, command, reply=DISCARDS,
                        L5_STUB_WRITE=writes(the_draft(worktree)))

    assert gone_back.returncode == 0, gone_back.stdout + gone_back.stderr
    first, resumed = invocations(planning)
    assert arguments_of(resumed) == resumed_arguments(first)
    assert times_asked(gone_back.stdout) == 1
    assert_gone(planning, story_id)


# ==========================================================================
# 6. Planning the brief again, and l5-run, while its session is kept
# ==========================================================================


def test_planning_a_brief_again_while_its_session_is_kept_stops_before_anything_is_reserved(
        tmp_path):
    """The control is the same brief planned once its kept session has been
    discarded, which reserves an id and starts a session."""
    planning = a_brief_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    first = plan(planning, *PLANNING_THE_BRIEF, reply=KEEPS,
                 L5_STUB_WRITE=writes(the_draft(worktree)))
    assert first.returncode != 0, first.stdout + first.stderr
    before = kept_state(planning, story_id)

    again = plan(planning, *PLANNING_THE_BRIEF, reply="",
                 L5_STUB_WRITE=writes(the_draft(worktree)))

    assert again.returncode != 0
    assert kept_state(planning, story_id) == before, again.stdout + again.stderr
    assert refused_with(again, said_of(planning, story_id)) == [], again.stderr
    assert str(worktree) in again.stderr

    discarded = go_back(planning, the_way_back_command(planning, story_id, key=CANONICAL),
                        reply=DISCARDS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr
    cleared = kept_state(planning, story_id)
    replanned_tree = the_worktree(planning, next_reserved_id(planning))
    replanned = plan(planning, *PLANNING_THE_BRIEF, reply=KEEPS,
                     L5_STUB_WRITE=writes(the_draft(replanned_tree)))
    assert len(invocations(planning)) == cleared["sessions started"] + 1, \
        replanned.stdout + replanned.stderr
    assert remote_refs(planning.remote) != cleared["remote refs"]
    assert plan_approval.draft_path(replanned_tree).is_file()


def test_l5_run_refuses_a_story_still_being_planned_before_anything_runs(tmp_path):
    """With no terminal and at one alike; the control is the same story once
    its kept session has been discarded, where l5-run names no way back."""
    planning = a_brief_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    first = plan(planning, *PLANNING_THE_BRIEF, reply=KEEPS,
                 L5_STUB_WRITE=writes(the_draft(worktree)))
    assert first.returncode != 0, first.stdout + first.stderr
    before = kept_state(planning, story_id)
    said = said_of(planning, story_id)
    way_back = the_way_back(planning, story_id, key=CANONICAL)
    assert way_back in said
    assert any(str(plan_approval.draft_path(worktree)) in line for line in said)

    for reply in (None, conftest.REJECTS):
        refused = run_l5_run(planning, story_id, reply)
        assert refused.returncode != 0
        assert RUN_QUESTION not in refused.stdout, refused.stdout
        assert UNDEFINED_STAGE not in refused.stderr, refused.stderr
        assert refused_with(refused, said) == [], refused.stderr
        assert kept_state(planning, story_id) == before

    discarded = go_back(planning, the_way_back_command(planning, story_id, key=CANONICAL),
                        reply=DISCARDS, L5_STUB_WRITE=writes(the_draft(worktree)))
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr
    after = run_l5_run(planning, story_id, None)
    assert way_back not in after.stderr, after.stderr


def recorded(worktree: Path) -> dict:
    """The planning record as it was written, every property it holds."""
    return json.loads(planning_record(worktree).read_text(encoding="utf-8"))


def test_every_way_back_printed_later_carries_the_base_the_session_was_planned_on(
        tmp_path):
    """Two sessions planned from the brief and kept, one on a stated base and
    one on none, each met later by a process that states the other: l5-run,
    planning the brief again and --resume each print the way back on the base
    the session was planned on, never on their own. Each session is the
    other's control: what one record lacks the other holds, and the way back
    one refusal does not print is the one the other does."""
    stated = a_brief_target(tmp_path, "stated")
    stated_id = next_reserved_id(stated)
    stated_tree = the_worktree(stated, stated_id)
    kept = plan(stated, BASE_OPTION, DEFAULT_BRANCH, *PLANNING_THE_BRIEF, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(stated_tree)))
    assert kept.returncode != 0, kept.stdout + kept.stderr
    assert recorded(stated_tree)[plan_approval.BASE] == DEFAULT_BRANCH
    on_its_base = the_way_back(stated, stated_id, key=CANONICAL, base=DEFAULT_BRANCH)
    on_no_base = the_way_back(stated, stated_id, key=CANONICAL)
    assert on_its_base != on_no_base

    # l5-run and planning the brief again, neither stating a base.
    held = run_l5_run(stated, stated_id, None)
    again = plan(stated, *PLANNING_THE_BRIEF, reply="")
    for refused in (held, again):
        assert refused.returncode != 0
        assert refused_with(refused, [on_its_base]) == [], refused.stderr
        assert on_no_base not in refused.stderr, refused.stderr
    assert UNDEFINED_STAGE not in held.stderr, held.stderr

    # --resume by the key, stating no base, kept again.
    (first,) = invocations(stated)
    resumed = go_back(stated, the_way_back_command(stated, stated_id, key=CANONICAL),
                      reply=KEEPS, L5_STUB_WRITE=writes(the_draft(stated_tree)))
    assert resumed.returncode not in (0, plan_approval.INTERRUPTED_EXIT_CODE), \
        resumed.stdout + resumed.stderr
    _, gone_back_to = invocations(stated)
    assert arguments_of(gone_back_to) == resumed_arguments(first)
    assert times_asked(resumed.stdout) == 1
    assert_kept(stated, stated_id, resumed.stdout, key=CANONICAL, base=DEFAULT_BRANCH)
    assert on_no_base not in resumed.stdout, resumed.stdout

    # Planned on no base, and met by an l5-run stating one that resolves.
    unstated = a_brief_target(tmp_path, "unstated")
    unstated_id = next_reserved_id(unstated)
    unstated_tree = the_worktree(unstated, unstated_id)
    left = plan(unstated, *PLANNING_THE_BRIEF, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(unstated_tree)))
    assert left.returncode != 0, left.stdout + left.stderr
    assert plan_approval.BASE not in recorded(unstated_tree)
    unstated_on_no_base = the_way_back(unstated, unstated_id, key=CANONICAL)
    unstated_on_a_base = the_way_back(unstated, unstated_id, key=CANONICAL,
                                      base=DEFAULT_BRANCH)
    run_on_a_base = run_l5_run(unstated, unstated_id, None, BASE_OPTION, DEFAULT_BRANCH)
    assert run_on_a_base.returncode != 0
    assert UNDEFINED_STAGE not in run_on_a_base.stderr, run_on_a_base.stderr
    assert refused_with(run_on_a_base, [unstated_on_no_base]) == [], run_on_a_base.stderr
    assert unstated_on_a_base not in run_on_a_base.stderr, run_on_a_base.stderr


#: Each way a planning record names no session to go back to, made in place of
#: the one the session left.
RECORDS_NAMING_NO_SESSION = {
    "a record an l5-plan older than the session id wrote":
        lambda worktree: plan_approval.write_planning_record(
            worktree, PLANNED_WORKFLOW, None),
    "a record that cannot be read":
        lambda worktree: planning_record(worktree).write_text(
            "{ this is not json\n", encoding="utf-8"),
}


@pytest.mark.parametrize("record", sorted(RECORDS_NAMING_NO_SESSION))
def test_a_planning_worktree_whose_record_names_no_session_goes_on_to_the_run_as_before(
        tmp_path, capsys, record):
    """The run-time approval asked in-process with a stream that may not be
    touched: refused while the record names the session, and going on, saying
    nothing, once it does not."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    first = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                 L5_STUB_WRITE=writes(the_draft(worktree)))
    assert first.returncode != 0, first.stdout + first.stderr

    held = plan_approval.approve_waiting_plan(
        story_id, HARNESS_ROOT, planning.root, stream=Unusable())
    assert held == plan_approval.Outcome(False, 1)
    assert capsys.readouterr().err

    RECORDS_NAMING_NO_SESSION[record](worktree)
    outcome = plan_approval.approve_waiting_plan(
        story_id, HARNESS_ROOT, planning.root, stream=Unusable())
    assert outcome == plan_approval.Outcome(True)
    assert capsys.readouterr() == ("", "")


# ==========================================================================
# 7. What cannot be done is said, and planning carries on
# ==========================================================================


def test_an_exclusion_that_cannot_be_written_is_said_once_and_planning_carries_on(
        tmp_path):
    """The repository's info directory is made a file, so its exclude file
    cannot be written; the sentence is the one the exclusion gives for that
    tree, asked again afterwards."""
    planning = a_text_target(tmp_path)
    info = planning.root / ".git" / "info"
    shutil.rmtree(info)
    info.write_text("not a directory\n", encoding="utf-8")
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)

    kept = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST, reply=KEEPS,
                L5_STUB_WRITE=writes(the_draft(worktree)))

    unexcluded = plan_approval.exclude_draft(worktree)
    assert unexcluded, "the exclusion this case breaks was written after all"
    assert len(lines_holding(kept.stdout, unexcluded)) == 1, kept.stdout
    assert len(invocations(planning)) == 1
    assert times_asked(kept.stdout) == 1
    assert_kept(planning, story_id, kept.stdout)


def test_a_draft_that_cannot_be_deleted_is_said_once_and_the_approval_goes_on(tmp_path):
    """The session writes its draft as a directory, which deleting a file
    cannot remove, beside its story; rejected at the menu so the worktree is
    there to ask the deletion again."""
    planning = a_text_target(tmp_path)
    story_id = next_reserved_id(planning)
    worktree = the_worktree(planning, story_id)
    draft = plan_approval.draft_path(worktree)

    rejected = plan(planning, WORKFLOW_OPTION, PLANNED_WORKFLOW, REQUEST,
                    reply=conftest.REJECTS,
                    L5_STUB_WRITE=writes((str(draft / "inside.md"), DRAFT_TEXT),
                                         the_story(planning, story_id)))

    assert draft.is_dir(), rejected.stdout + rejected.stderr
    undeleted = plan_approval.remove_draft(worktree)
    assert undeleted, "the draft this case keeps from being deleted was deleted"
    assert len(lines_holding(rejected.stdout, undeleted)) == 1, rejected.stdout
    assert APPROVAL_QUESTION in rejected.stdout
    assert rejected.returncode == 1
