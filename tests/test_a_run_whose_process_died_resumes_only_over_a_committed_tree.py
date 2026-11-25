"""Independent validation for story-256: a run whose process died is resumed
only once what it left uncommitted has been committed or discarded.

A run commits the tree it ends on, so every entry of a run is asked first
whether that tree holds anything uncommitted, and refused if it does — a fresh
run, an escalated one, a paused one. A run whose process died was the one
exception: its state still says it is running, nothing committed when it died,
and running the story again carried on over whatever its tree held, so the
run's commits could stage work no stage of it produced. Now that the run lock
tells a run still going from a dead one, the dead one is asked the same
question, leaving out only the harness's own record directories — its
history, run and log directories — which are the run's record of itself. An
escalated or paused run whose stop recorded that it could not commit what it
left is asked it the same way, leaving out the same directories by the same
decision; tests/test_a_resume_names_the_work_its_stop_could_not_commit_as_the_runs.py
holds that.

This module holds that criterion:

  * **the refusal** — a resume of a run recorded as running, over a tree
    holding an uncommitted change outside the record directories, is refused
    before any act: no attempt archived, no entry opened, no state rewritten,
    no agent invoked. The refusal names every such path, says the run's
    process died and says what clears it, and setting the environment
    variables a developer would reach for first changes none of that;
  * **the committed tree** — the same resume, with the same change committed,
    resumes at the recorded stage;
  * **the record directories** — uncommitted changes only inside them do not
    refuse the resume;
  * **a run lock that could not be taken** — where the lock answers a problem
    other than another holder, nothing establishes that the run's process
    died, so the same resume over the same uncommitted change is refused in
    words that name the lock's problem and do not call the run dead, naming
    every such path and saying what clears it; over a committed tree it
    resumes;
  * **every other entry** — fresh entries, and escalated and paused entries
    whose state records no stop that could not commit, over the same
    uncommitted change are refused as they always were, record directories
    included, and a completed one is refused for being complete.

The crashed run is `tests/test_foreign_work_refusal.py`'s `crashed_run`,
reused rather than copied. The runs execute the workflow
`tests/test_a_run_that_cannot_write_stops_with_the_reason.py` builds, on the
target `tests/conftest.py`'s `target_root` copies, which tracks nothing under
the record directories and ignores none of them, so a file the run left there
is one git reports.

Every absence asserted here sits beside a demonstration that the same reading
reports what it is there to catch:

  * "no attempt archived, no entry opened, the state as it was, no agent
    invoked" beside the committed-tree resume, where the same readings find
    an agent invoked and the state rewritten;
  * "a path inside the record directories is not named" beside the same path
    named by the refusal of an escalated entry;
  * "the refusal of another entry does not say the process died", and "the
    refusal where the lock could not be taken does not", beside the refusal
    of the dead run, which does.

Nothing here invokes a model, sleeps or reads a clock.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import conftest
import exclusive_lock
import harness_config
import story_coordinator
import suite_pass

import test_a_run_that_cannot_write_stops_with_the_reason as stops
import test_foreign_work_refusal as foreign
from test_a_run_that_cannot_write_stops_with_the_reason import (  # noqa: F401 - fixtures used by name
    configured_workflow,
    harness,
)

STORY_ID = stops.STORY_ID
WRITING, VERIFYING = stops.WRITING, stops.VERIFYING

#: Three kinds of uncommitted change `git add -A` would absorb — a file no
#: stage wrote, a tracked file modified, a tracked file deleted — each a path
#: of the sample target outside the record directories.
STRAY = foreign.STRAY
MODIFIED = "src/app.py"
DELETED = ".harness/standards/coding.md"

#: What the refusal says, in the criterion's words: that the run's process
#: died, and what clears it. Each is a check of what a text states.
DIED = "died"
CLEARS = ("commit", "discard")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def tree_of(target: Path) -> Path:
    return conftest.run_root_for(target, STORY_ID)


def record_directories(target: Path) -> list[Path]:
    """The harness's record directories in the tree the run works in, as the
    one derivation of them says."""
    tree = tree_of(target)
    return [tree / relative for relative in suite_pass.record_directories(
        tree, harness_config.load_config(tree))]


def changed_outside_the_records(target: Path) -> list[str]:
    """Leave each kind of change outside the record directories in the tree."""
    tree = tree_of(target)
    write(tree / STRAY, "the dead run's unfinished work\n")
    write(tree / MODIFIED, "print('half of what the dead run meant')\n")
    (tree / DELETED).unlink()
    return [STRAY, MODIFIED, DELETED]


def changed_inside_the_records(target: Path) -> list[str]:
    """Leave a file in each record directory, as the run's own record of
    itself would be left, and answer the directories relative to the tree:
    git names an untracked directory rather than each file in it, and so does
    a refusal that lists what git reports."""
    tree = tree_of(target)
    left = []
    for directory in record_directories(target):
        write(directory / "left-by-the-dead-run.txt", "its own record\n")
        left.append(directory.relative_to(tree).as_posix())
    return left


def everything_under(directory: Path) -> dict[str, bytes]:
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in sorted(directory.rglob("*")) if path.is_file()}


def snapshot(target: Path) -> dict:
    """What a refusal before any act leaves exactly as it found it."""
    tree = tree_of(target)
    run_dir = stops.run_dir_of(target)
    git = lambda *args: subprocess.run(  # noqa: E731
        ["git", "-C", str(tree), *args], capture_output=True, text=True,
        check=True).stdout
    return {
        "run directory": everything_under(run_dir),
        "head": git("rev-parse", "HEAD"),
        "branches": git("branch", "--list", "--all"),
        "worktrees": git("worktree", "list", "--porcelain"),
        "status": git("status", "--porcelain"),
    }


def died(target: Path, stage: str = VERIFYING) -> None:
    """A run of the story whose process died at `stage`."""
    foreign.crashed_run(target, stage=stage)


def test_the_resume_of_a_run_whose_process_died_is_refused_over_uncommitted_work(
        target_root, harness, monkeypatch, capsys):
    """A run died at the judging stage, leaving a file no stage wrote, a
    tracked file modified and one deleted outside the record directories, and
    its own record inside them. Every environment variable a developer would
    reach for to skip the check is set.

    The resume is refused before any act: the runner is never invoked, and
    the run directory — the state among it, so no counter was reset — the
    branch, the worktrees and the tree are byte for byte what they were, so
    no attempt was archived and no entry opened. The refusal names every
    changed path outside the record directories and none inside them, says
    the run's process died and says what clears it.

    The control for each absence is the committed-tree resume below, where
    the same readings find the agent invoked and the state rewritten."""
    died(target_root)
    outside = changed_outside_the_records(target_root)
    changed_inside_the_records(target_root)
    for name in foreign.ENV_ATTEMPTS:
        monkeypatch.setenv(name, "1")
    before = snapshot(target_root)

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    assert snapshot(target_root) == before
    # Exactly the changes outside the record directories, so none inside.
    listed = [line[len("  - "):] for line in refused.err.splitlines()
              if line.startswith("  - ")]
    assert sorted(listed) == sorted(outside)
    assert DIED in refused.err
    assert DIED in refusal_heading(refused.err)
    for words in CLEARS:
        assert words in refused.err.lower()


def test_the_same_resume_over_a_committed_tree_resumes_at_the_recorded_stage(
        target_root, harness, capsys):
    """The control for the refusal above: the same dead run and the same
    changes, committed, which is what the refusal asks for. The resume goes
    on as a resume of a run recorded as running always has: at the recorded
    stage, rewriting the state, and on to the end."""
    died(target_root)
    changed_outside_the_records(target_root)
    conftest.commit_setup(tree_of(target_root), "what the resumed run starts from")
    state_was = story_coordinator._state_path(
        stops.run_dir_of(target_root)).read_bytes()

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING
    assert story_coordinator._state_path(
        stops.run_dir_of(target_root)).read_bytes() != state_was
    assert stops.state_of(target_root)["status"] == "completed"


def test_changes_only_inside_the_record_directories_do_not_refuse_the_resume(
        target_root, harness, capsys):
    """The dead run left uncommitted only its own record, in each of the
    history, run and log directories. The resume is not refused for them: it
    goes on at the recorded stage."""
    died(target_root)
    inside = changed_inside_the_records(target_root)
    assert len(inside) == len(set(inside)) > 1

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING


# --------------------------------------------------------------------------
# A run lock that could not be taken
# --------------------------------------------------------------------------


#: Why the run lock could not be taken, in words of this module's own: a
#: problem other than another process holding it.
LOCK_PROBLEM = "the run lock could not be taken on a filesystem that refuses every lock"


def the_lock_cannot_be_taken(monkeypatch) -> None:
    """Have taking the story's run lock answer `LOCK_PROBLEM`, as it answers
    any failure that is not another holder."""
    monkeypatch.setattr(
        story_coordinator, "take_run_lock",
        lambda target_root, story_id: exclusive_lock.ExclusiveLock(
            None, problem=LOCK_PROBLEM))


def refusal_heading(err: str) -> str:
    """The line a refusal opens with: the one just above the paths it lists."""
    lines = err.splitlines()
    first = next(index for index, line in enumerate(lines)
                 if line.startswith("  - "))
    return lines[first - 1]


def test_where_the_run_lock_could_not_be_taken_the_refusal_does_not_call_the_run_dead(
        target_root, harness, monkeypatch, capsys):
    """The run died at the judging stage leaving the same changes as above,
    and taking its run lock answers a problem other than another holder — so
    nothing establishes that no process is still running it.

    The resume is refused all the same, before any act: no agent invoked, and
    the run directory, the branch, the worktrees and the tree as they were.
    The refusal names every changed path outside the record directories, and
    its heading names the lock's problem and does not say the run's process
    died, since whether a run of the story is still going cannot be told; and
    it says what clears it — which may say what to do if the process did die,
    so it is the heading, where the refusal says what it found, that is read.

    The control for "does not say the process died" is the first case above,
    the same resume with the lock taken, whose heading the same reading finds
    saying it."""
    died(target_root)
    outside = changed_outside_the_records(target_root)
    changed_inside_the_records(target_root)
    the_lock_cannot_be_taken(monkeypatch)
    before = snapshot(target_root)

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    assert snapshot(target_root) == before
    listed = [line[len("  - "):] for line in refused.err.splitlines()
              if line.startswith("  - ")]
    assert sorted(listed) == sorted(outside)
    heading = refusal_heading(refused.err)
    assert LOCK_PROBLEM in heading
    assert DIED not in heading
    for words in CLEARS:
        assert words in refused.err.lower()


def test_where_the_run_lock_could_not_be_taken_a_committed_tree_still_resumes(
        target_root, harness, monkeypatch, capsys):
    """The same run lock that cannot be taken, over the same dead run with its
    changes committed. The resume goes on at the recorded stage, as a lock
    that cannot be taken lets a run proceed: what refused the case above was
    the uncommitted change, not the lock."""
    died(target_root)
    changed_outside_the_records(target_root)
    conftest.commit_setup(tree_of(target_root), "what the resumed run starts from")
    the_lock_cannot_be_taken(monkeypatch)

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == VERIFYING
    assert LOCK_PROBLEM in resumed.err


# --------------------------------------------------------------------------
# Every other entry decides as it did
# --------------------------------------------------------------------------


def entered_as(target: Path, status: str | None) -> None:
    """The tree a run of the story left, with its state recording `status`,
    or with no state at all for a fresh run."""
    if status is None:
        foreign.a_run_worked_here(target)
        return
    died(target)
    run_dir = stops.run_dir_of(target)
    state = story_coordinator.load_state(run_dir)
    state.status = status
    story_coordinator.save_state(run_dir, state)


@pytest.mark.parametrize("status", [None, "escalated", "paused"],
                         ids=["fresh", "escalated", "paused"])
@pytest.mark.parametrize("where", ["outside the record directories",
                                   "only inside the record directories"])
def test_a_fresh_escalated_or_paused_entry_over_uncommitted_work_is_refused_as_before(
        target_root, harness, capsys, status, where):
    """The same uncommitted changes under a fresh, an escalated and a paused
    entry are refused as they always were: before any agent is invoked,
    naming every changed path — those inside the record directories too,
    which the dead run's resume leaves out, as does the resume of a stop that
    recorded it could not commit what it left, which none of these states
    records — with the clean-tree refusal's own words, and saying nothing of a
    process that died.

    The control for "inside the record directories is not named" above is
    this case's naming of the same paths, and the control for "says nothing
    of a process that died" is the dead run's refusal above."""
    entered_as(target_root, status)
    changed = (changed_outside_the_records(target_root)
               if where == "outside the record directories"
               else changed_inside_the_records(target_root))

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    listed = [line[len("  - "):] for line in refused.err.splitlines()
              if line.startswith("  - ")]
    for path in changed:
        assert [one for one in listed
                if one == path or one.rstrip("/") == path], path
    assert DIED not in refused.err


def test_a_completed_entry_is_refused_for_being_complete_as_before(
        target_root, harness, capsys):
    """A run recorded as completed, its tree holding the same uncommitted
    change, is refused for being complete, as it always was, and not for the
    change, which the refusal does not name."""
    entered_as(target_root, "completed")
    changed_outside_the_records(target_root)

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    assert "completed" in refused.err
    assert STRAY not in refused.err
    assert DIED not in refused.err
