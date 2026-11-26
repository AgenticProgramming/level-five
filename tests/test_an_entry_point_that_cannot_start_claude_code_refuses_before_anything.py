"""An entry point that cannot start Claude Code refuses before it does anything.

`l5-plan`, `l5-run` and `l5-inspect` each start Claude Code partway through
their work: planning once it has claimed an id and cut a worktree, a run once
it has approved a waiting plan, cut the story's worktree and recorded the run,
an inspection once it has begun. Claude Code may be impossible to start: on
Windows the only launcher on PATH can be npm's batch file, which the harness
will not start, and on every system `L5_CLAUDE_COMMAND` can name a command
that cannot be used. Finding that out at the first agent would stop the work
partway through, with a worktree cut and a run left recorded as running. So
each entry point asks first, and refuses in words, naming the reason, before
it has claimed, cut, approved, recorded or started anything. `l5-assist`, whose
session is all it starts, refuses in words the same way rather than failing.

How it is driven. The unusable command is one this system's lookup refuses: a
batch launcher on Windows, the case the refusal exists for there, and a
command whose quote is never closed on macOS and Linux, which start a batch
file like any other program. Each test first asks the lookup itself, so the
reason an entry point is expected to name is the lookup's own, and a value the
lookup accepted fails here as itself rather than as a missing refusal.

`l5-run` and `l5-inspect` are driven through their `main`, in this process, in
the target the coordinator tests run in. What each reaches first past the
check — the story lookup, the approval of a waiting plan, the run, the
inspection — is replaced by a stand-in that stops the drive, naming itself.
`l5-plan` and `l5-assist` run as subprocesses in a planning target with a bare
remote and the shared fake Claude Code.

Every absence here sits beside a case where the same reading reports a
presence. "Nothing past the check was reached" sits beside the same drive
given a usable command, which reaches it. "Nothing was left in the target"
sits beside the same reading once a worktree, a branch, a claim on the remote
and a run's files are made in the target by hand.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import brief_key
import conftest
import harness_config
import launching
import worktrees
from test_plan_commit import remote_refs
from test_planning_declares_how_hard_it_thinks import THE_REQUEST
from test_workflow_proposal import (  # noqa: F401 - planning_harness is a
    ADDING,                           # fixture this module's cases request
    build_planning,
    invocations,
    planning_harness,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_ASSIST = HARNESS_ROOT / "scripts" / "l5-assist"

VARIABLE = launching.CLAUDE_COMMAND_VARIABLE


def an_unusable_claude_command(directory: Path) -> str:
    """A value for `L5_CLAUDE_COMMAND` that this system's lookup refuses.

    On Windows, a batch-file launcher of the kind npm installs, which Windows
    would run through `cmd.exe`. On macOS and Linux, which start a batch file
    like any other program, a command whose quote is never closed, which no
    POSIX shell could split into words.
    """
    if conftest.ON_WINDOWS:
        directory.mkdir(parents=True, exist_ok=True)
        launcher = directory / f"{launching.CLAUDE}{launching.BATCH_SUFFIXES[0]}"
        launcher.write_text("@echo off\n", encoding="utf-8")
        return str(launcher)
    return f'{launching.CLAUDE} "never closed'


def the_lookups_reason(environ: dict) -> str:
    """Why the lookup refuses to start Claude Code in `environ`, asked of it.

    Fails here where the lookup accepts the value, so a case built on a value
    that was never unusable fails as itself.
    """
    with pytest.raises(launching.ClaudeUnavailable) as refused:
        launching.claude_command(environ=environ)
    return str(refused.value)


# --------------------------------------------------------------------------
# What a refusal could leave behind, and its control
# --------------------------------------------------------------------------


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, check=True).stdout


def files_under(root: Path) -> dict:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def left_in(root: Path, remote: Path | None = None) -> dict:
    """Everything an entry point could leave in a target and its remote.

    Every file in the target outside `.git` — a run's records and logs among
    them — what git reports changed there, the working trees and local
    branches git knows of, everything in the directory the target's worktrees
    are made in, and every ref the remote holds, where an id is claimed.
    """
    trees = worktrees.worktree_root(root, harness_config.load_config(root))
    return {
        "files": files_under(root),
        "status": git(root, "status", "--porcelain", "-uall"),
        "worktrees": git(root, "worktree", "list", "--porcelain"),
        "branches": git(root, "branch", "--format=%(refname:short)"),
        "beside": files_under(trees) if trees.is_dir() else None,
        "remote": remote_refs(remote) if remote is not None else None,
    }


def the_reading_sees_what_is_made_by_hand(root: Path, before: dict,
                                          remote: Path | None = None) -> None:
    """The control for "nothing was left": each reading `left_in` makes
    reports a change once a worktree and its branch, a run's files and, where
    there is a remote, a claim on it are made in the target by hand. Each is
    asserted to have landed, so a control that made nothing fails here."""
    trees = worktrees.worktree_root(root, harness_config.load_config(root))
    tree = trees / "xyzzy-cut-by-hand"
    git(root, "worktree", "add", "-q", "-b", "xyzzy-cut-by-hand", str(tree))
    assert tree.is_dir()
    record = root / ".harness" / "runs" / "xyzzy-cut-by-hand" / "state.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("{}\n", encoding="utf-8")
    if remote is not None:
        git(root, "push", "-q", str(remote), "HEAD:refs/heads/xyzzy-claimed")
        assert "refs/heads/xyzzy-claimed" in remote_refs(remote)
    after = left_in(root, remote)
    changed = sorted(name for name in before if after[name] != before[name])
    expected = ["beside", "branches", "files", "status", "worktrees"]
    if remote is not None:
        expected.append("remote")
    assert changed == sorted(expected)


# --------------------------------------------------------------------------
# l5-run and l5-inspect, driven through their main
# --------------------------------------------------------------------------


class Reached(Exception):
    """What a stand-in for the work past the check raises, naming itself."""


def stopping_at(monkeypatch, owner, *names: str) -> None:
    """Replace each of `owner`'s `names` with a stand-in that stops the drive."""
    for name in names:
        def reached(*args, _name=name, **keywords):
            raise Reached(_name)
        monkeypatch.setattr(owner, name, reached)


#: How `l5-run` is told which story to run, and what it reaches first past
#: the check for each: the waiting plan's approval for a story named by its
#: number, and the story lookup for a story named by its brief.
RUN_REQUESTS = {
    "a story named by its number": (
        [brief_key.STORY_OPTION, conftest.SAMPLE_STORY_ID], "approve_waiting_plan"),
    "a story named by its brief": (["xyzzy-brief-1"], "look_up"),
}


def drive_l5_run(monkeypatch, target: Path, argv: list[str]) -> int:
    """`l5-run` through its `main` in `target`, given `argv`, with every piece
    of work past the check replaced by a stand-in that stops it."""
    script = conftest.load_script("l5-run", name="l5_run_refusing_claude")
    stopping_at(monkeypatch, script.plan_approval, "approve_waiting_plan")
    stopping_at(monkeypatch, script.story_coordinator, "run_story")
    stopping_at(monkeypatch, script.story_lookup, "look_up")
    stopping_at(monkeypatch, script.story_picker, "choose")
    monkeypatch.setattr(sys, "argv", ["l5-run", *argv])
    monkeypatch.chdir(target)
    return script.main()


def drive_l5_inspect(monkeypatch, target: Path) -> int:
    """`l5-inspect` through its `main` in `target` as a dry run, with the
    inspection replaced by a stand-in that stops it."""
    script = conftest.load_script("l5-inspect", name="l5_inspect_refusing_claude")
    stopping_at(monkeypatch, script.inspection, "inspect")
    monkeypatch.setattr(sys, "argv", ["l5-inspect", "--dry-run"])
    monkeypatch.chdir(target)
    return script.main()


@pytest.mark.parametrize("request_", list(RUN_REQUESTS))
def test_l5_run_refuses_a_claude_code_it_cannot_start_before_it_looks_up_approves_or_runs(
        target_root, monkeypatch, capsys, tmp_path, unnamed_claude_stand_in,
        request_):
    argv, first = RUN_REQUESTS[request_]
    monkeypatch.setenv(VARIABLE, an_unusable_claude_command(tmp_path / "npm"))
    reason = the_lookups_reason(dict(os.environ))
    before = left_in(target_root)
    capsys.readouterr()

    code = drive_l5_run(monkeypatch, target_root, argv)

    said = capsys.readouterr().err
    assert code != 0
    assert reason in said, said
    assert left_in(target_root) == before

    # Control: a usable command, the same drive, reaches the work past the
    # check, which stops it there.
    monkeypatch.setenv(VARIABLE, conftest.interpreter_command(unnamed_claude_stand_in))
    with pytest.raises(Reached) as reached:
        drive_l5_run(monkeypatch, target_root, argv)
    assert reached.value.args == (first,)

    the_reading_sees_what_is_made_by_hand(target_root, before)


def test_l5_inspect_refuses_a_claude_code_it_cannot_start_before_it_inspects(
        target_root, monkeypatch, capsys, tmp_path, unnamed_claude_stand_in):
    monkeypatch.setenv(VARIABLE, an_unusable_claude_command(tmp_path / "npm"))
    reason = the_lookups_reason(dict(os.environ))
    before = left_in(target_root)
    capsys.readouterr()

    code = drive_l5_inspect(monkeypatch, target_root)

    said = capsys.readouterr().err
    assert code != 0
    assert reason in said, said
    assert left_in(target_root) == before

    # Control: a usable command, the same drive, reaches the inspection.
    monkeypatch.setenv(VARIABLE, conftest.interpreter_command(unnamed_claude_stand_in))
    with pytest.raises(Reached) as reached:
        drive_l5_inspect(monkeypatch, target_root)
    assert reached.value.args == ("inspect",)

    the_reading_sees_what_is_made_by_hand(target_root, before)


# --------------------------------------------------------------------------
# l5-plan and l5-assist, run as subprocesses
# --------------------------------------------------------------------------


def started(script: Path, target, *args: str, **environment: str):
    """`script` run in `target` with no terminal, its environment the
    target's with `environment` over it, its output read as the UTF-8 every
    entry point writes."""
    return subprocess.run(
        [sys.executable, str(script), *args], cwd=target.root,
        env=target.env(**environment), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_l5_plan_refuses_a_claude_code_it_cannot_start_before_it_claims_or_cuts_anything(
        tmp_path, planning_harness):
    """Refused above the id it would claim on the remote and the worktree it
    would cut, both of which come before the first session it starts. The
    control is the same invocation in the same kind of target with the shared
    fake Claude Code, which gets as far as a session."""
    target = build_planning(tmp_path, name="refusing")
    unusable = {VARIABLE: an_unusable_claude_command(tmp_path / "npm")}
    reason = the_lookups_reason(target.env(**unusable))
    before = left_in(target.root, target.remote)
    l5_plan = planning_harness / "scripts" / "l5-plan"

    refused = started(l5_plan, target, "--workflow", ADDING["name"], THE_REQUEST,
                      **unusable)

    assert refused.returncode != 0, refused.stdout + refused.stderr
    assert reason in refused.stderr, refused.stderr
    assert left_in(target.root, target.remote) == before

    usable = build_planning(tmp_path, name="usable")
    started(l5_plan, usable, "--workflow", ADDING["name"], THE_REQUEST)
    assert invocations(usable)

    the_reading_sees_what_is_made_by_hand(target.root, before, target.remote)


def test_l5_assist_refuses_a_claude_code_it_cannot_start_in_words(tmp_path):
    """Its session is the only thing it starts, and the words that start it
    are the lookup's, so the refusal says why rather than failing. The control
    is the same launch with the shared fake Claude Code, whose session starts."""
    target = build_planning(tmp_path, name="assist-refusing", remote=False)
    unusable = {VARIABLE: an_unusable_claude_command(tmp_path / "npm")}
    reason = the_lookups_reason(target.env(**unusable))

    refused = started(L5_ASSIST, target, **unusable)

    assert refused.returncode != 0, refused.stdout + refused.stderr
    assert reason in refused.stderr, refused.stderr

    usable = build_planning(tmp_path, name="assist-usable", remote=False)
    session = started(L5_ASSIST, usable)
    assert session.returncode == 0, session.stdout + session.stderr
    assert len(invocations(usable)) == 1
