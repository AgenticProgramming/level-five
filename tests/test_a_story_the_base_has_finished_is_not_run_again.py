"""Independent validation for story-229: a run of a story the base has already
finished is refused, whether or not the story's branch still exists.

Cleanup deletes the branch of every merged story, and the pre-flight that
refused a re-run read only that branch, so a finished story whose branch was
gone passed it and was run again from a new branch cut from the base. The
existing test of a re-run after a merge points the story branch at the trunk
rather than deleting it, and never reaches that case. Each subject here takes
the story onto the base by a real merge, squash or rebase and then deletes the
branch — or, in one case, puts it back at a commit that carries nothing — so
the base is the only place the finished work can be read from.

A refusal is a set of absences — no run directory, no state, no branch, no
worktree, no agent — so the controls are the same target with the base
carrying nothing of the story, and with the base carrying only the story's
escalation: in both the same call starts the run, invokes an agent, and
creates the directory and the branch the refused run did not. Nothing here
invokes a model: the agent runner records that it was called and produces
nothing.

The target is the shared sample target, `conftest.target_root`, and every
place a run would have written is resolved through `conftest.run_dir_for` and
`conftest.run_root_for`, so the absences are read where a run of the story
would really have written.
"""
import subprocess
from pathlib import Path

import pytest

import conftest

import harness_config
import story_coordinator
import worktrees
from agent_runner import AgentResult

HARNESS_ROOT = Path(story_coordinator.__file__).resolve().parents[1]

#: The story the sample target carries, and so the story every run here asks
#: for.
STORY = conftest.SAMPLE_STORY_ID

TITLE = conftest.CONSTRUCTED_STORY_TITLE

METHODS = list(conftest.MERGE_METHODS.values())
METHOD_IDS = list(conftest.MERGE_METHODS)

#: The remote the remote-tracking case configures. Not `origin`, so nothing
#: here passes because a name was assumed.
REMOTE = "the-fixtures-remote"


class RecordingRunner:
    """An agent runner that records being called and produces nothing.

    A refused run must invoke no agent, so being called at all is the
    observation; what it returns only has to let a control run stop early.
    """

    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, **kwargs):
        self.calls.append(stage)
        return AgentResult(ok=False, result_text="")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, check=True).stdout


def branch_of(root: Path) -> str:
    return story_coordinator.story_branch(harness_config.load_config(root), STORY)


def base_of(root: Path) -> str:
    """The branch the sample target stands on, which every run here declares
    as its base — whatever name the machine's git gave it."""
    base = worktrees.standing_branch(root)
    assert base, "the sample target stands on a branch"
    return base


def land(root: Path, method, *, finished: bool) -> str:
    """The story's work committed on its branch, taken onto the base by
    `method`, and the branch deleted, as cleanup deletes it.

    The branch carries the story's escalation, amended into its completion
    where `finished`, as a run that escalated and then finished leaves it. The
    base takes a commit of its own first, so a merge is a real merge. The base
    as it stood before the story was taken is returned.
    """
    base = base_of(root)
    branch = branch_of(root)
    state = story_coordinator.RunState(story_id=STORY, branch=branch,
                                       current_stage="verifier")
    git(root, "checkout", "-q", "-b", branch, base)
    (root / "src" / "app.py").write_text("print('the story')\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m",
        story_coordinator.escalation_commit_message(state, "it stopped here"))
    if finished:
        git(root, "commit", "-q", "--amend", "--allow-empty", "-m",
            story_coordinator.completion_commit_message(state, TITLE, amended=True))
    git(root, "checkout", "-q", base)
    (root / "base-moved.txt").write_text("the base moved on\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "the base moved on")
    before = git(root, "rev-parse", base).strip()
    method(root, branch, base)
    git(root, "branch", "-q", "-D", branch)
    return before


def run(root: Path) -> RecordingRunner:
    runner = RecordingRunner()
    runner.code = story_coordinator.run_story(STORY, HARNESS_ROOT, root, runner,
                                              base=base_of(root))
    return runner


def assert_refused_above_every_act(root: Path, runner: RecordingRunner, *,
                                   branch_existed: bool) -> None:
    """Each absence separately, because a non-zero exit alone would hold for a
    run that got as far as creating something and then failed."""
    branch = branch_of(root)
    assert runner.code == 1
    assert runner.calls == [], "a refused run must invoke no agent"
    assert not conftest.run_dir_for(root, STORY).exists(), "no run directory"
    assert not (conftest.run_dir_for(root, STORY) / "state.json").exists(), "no state"
    assert story_coordinator.branch_exists(root, branch) is branch_existed, \
        "no branch made or removed"
    assert worktrees.find(root, branch) is None, "no worktree on the branch"
    assert not conftest.run_root_for(root, STORY).exists(), "no worktree made"


def assert_names_the_base_and_each_commit(err: str, base: str, commits: list[str]) -> None:
    assert commits, "the fixture must leave finishing commits to name"
    assert base in err, err
    for line in commits:
        assert line in err, (line, err)


@pytest.mark.parametrize("method", METHODS, ids=METHOD_IDS)
def test_a_story_the_base_has_finished_is_refused_once_its_branch_is_deleted(
        target_root, capsys, method):
    land(target_root, method, finished=True)
    base = base_of(target_root)
    assert not story_coordinator.branch_exists(target_root, branch_of(target_root))
    found = story_coordinator.completion_commits(target_root, base, STORY)
    capsys.readouterr()

    runner = run(target_root)
    err = capsys.readouterr().err

    assert_refused_above_every_act(target_root, runner, branch_existed=False)
    assert_names_the_base_and_each_commit(err, base, found)


def test_a_story_the_base_has_finished_is_refused_while_its_branch_carries_nothing(
        target_root, capsys):
    """The other half of "whether or not the branch still exists": the branch
    is back, at the base as it stood before the story was taken, so it carries
    no finishing commit and the branch's own check has nothing to refuse on."""
    before = land(target_root, conftest.merge_commit, finished=True)
    branch = branch_of(target_root)
    git(target_root, "branch", branch, before)
    assert story_coordinator.completion_commits(target_root, branch, STORY) == []
    base = base_of(target_root)
    found = story_coordinator.completion_commits(target_root, base, STORY)
    capsys.readouterr()

    runner = run(target_root)
    err = capsys.readouterr().err

    assert_refused_above_every_act(target_root, runner, branch_existed=True)
    assert git(target_root, "rev-parse", branch).strip() == before
    assert_names_the_base_and_each_commit(err, base, found)


def test_a_story_only_the_bases_remote_tracking_counterpart_has_finished_is_refused(
        target_root, tmp_path, capsys):
    """The local base is put back to before the story was taken, and the
    remote holds the base that took it. The run's own refresh of the
    counterpart brings that base in, and the refusal names the commits it
    found there."""
    before = land(target_root, conftest.merge_commit, finished=True)
    base = base_of(target_root)
    remote = tmp_path / "remote.git"
    git(target_root, "clone", "--bare", "-q", str(target_root), str(remote))
    git(target_root, "remote", "add", REMOTE, str(remote))
    git(target_root, "fetch", "-q", REMOTE)
    git(target_root, "reset", "-q", "--hard", before)
    tracking = f"refs/remotes/{REMOTE}/{base}"
    assert story_coordinator.completion_commits(target_root, base, STORY) == [], \
        "the local base must carry nothing for this case to be about the other"
    found = story_coordinator.completion_commits(target_root, tracking, STORY)
    capsys.readouterr()

    runner = run(target_root)
    err = capsys.readouterr().err

    assert_refused_above_every_act(target_root, runner, branch_existed=False)
    assert_names_the_base_and_each_commit(err, base, found)


@pytest.mark.parametrize("carries", ["nothing", "only-its-escalation"])
def test_a_story_the_base_has_not_finished_still_runs(target_root, carries):
    """The control for every absence above: the same target and the same
    call, with the base carrying nothing of the story or only the escalation
    it was taken with. The run starts — an agent is invoked, and the run
    directory, its state and the story branch all exist."""
    base = base_of(target_root)
    if carries == "only-its-escalation":
        land(target_root, conftest.merge_commit, finished=False)
        escalated = story_coordinator.escalation_commit_message(
            story_coordinator.RunState(story_id=STORY, branch=branch_of(target_root),
                                       current_stage="verifier"),
            "it stopped here").splitlines()[0]
        assert escalated in git(target_root, "log", "--format=%s", base).splitlines()
    assert story_coordinator.completion_commits(target_root, base, STORY) == []

    runner = run(target_root)

    assert runner.calls != [], "with nothing finished the same call runs the story"
    assert conftest.run_dir_for(target_root, STORY).is_dir()
    assert (conftest.run_dir_for(target_root, STORY) / "state.json").is_file()
    assert story_coordinator.branch_exists(target_root, branch_of(target_root))
