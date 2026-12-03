"""Independent validation for story-030: a story branches from a declared
base, defaulting to the repository's own.

The subject is *what a branch gets cut from*, which is a fact about git and
not about the coordinator's data structures, so nearly everything here is
asserted against throwaway repositories the tests build: a target with a bare
`origin`, an `refs/remotes/origin/HEAD` that is either published or not, and a
base that is either level with its remote or deliberately pushed out of step.
The fake runner records every stage it is asked for, so "no agent was invoked"
is an observable emptiness rather than an argument.

The fixture, the fake runner and the readers are imported from
`test_foreign_work_refusal` and `test_plan_commit` rather than copied.
Those files built them for the coordinator pre-flight and the plan script this
story extends, and one home for one fact is why a regression in either shows
up here.

Every assertion here that claims an absence carries a control showing the same
check reporting the violation it exists to catch:

  * "resolve_base falls back to the literal" is asserted against a repository
    whose branch is `trunk` and whose origin/HEAD is unset, so the literal is
    the only thing that could have produced "main", and sits beside the same
    repository with origin/HEAD published, where the answer is `trunk`;
  * "the refusal created no run directory, no state.json, no log and no
    branch, and invoked no agent" sits beside the same readers after the same
    run on a repository standing where it should, where every one of them is
    created;
  * "only the not-on-base message is printed when both conditions hold" sits
    beside the same repository standing on the base with the same drift, where
    the drift message *is* printed, so the absence is an absence of that text
    and not of the reader;
  * "a repository with no remote, a base with no counterpart, and a root that
    is not a repository produce no refusal" each sit beside the same
    repository given a counterpart that differs, where the refusal appears;
  * "an existing story branch is never refused for its base" sits beside the
    same base state with the branch removed, where it is refused;
  * "l5-plan committed nothing and pushed nothing" sits beside the same
    session on the base, where HEAD moves and the remote's refs move;
  * "orchestration/ holds exactly one literal branch name" sits beside the
    same scanner over a copy of the module with a second literal planted;
  * "the check has nothing to say about a base whose tracking ref is stale"
    is asserted before the refresh and is the demonstration that the refusal
    beside it is the refresh's doing rather than something that held anyway;
  * "the refresh wrote no ref but the one the check reads" sits beside a
    second tracking ref made stale in the identical way, which the same
    function moves the moment it is the base being refreshed;
  * "a refresh that was made prints nothing and appends no note", at both
    entry points, sits beside the same readers over the same sessions with a
    refresh that could not be made, where the line and the note appear;
  * "a repository with nothing to refresh reports no failed refresh" sits
    beside the same function over a repository that does have something to
    refresh and cannot reach it;
  * "a run whose story branch already exists attempted no refresh" sits beside
    the same repository, same unreachable remote, with the branch not yet
    created, where the refresh is attempted and reported;
  * "the refresh fetched the branch git records as the upstream" sits beside
    the same repository with that record removed, where the same call fetches
    the base's own name instead and the check falls silent;
  * "a fetch the platform will not spawn is reported rather than raised" sits
    beside the same repository's refresh without the refused spawn, which
    succeeds and says nothing;
  * "a stalled refresh refuses nothing" sits beside the same repository the
    moment its git answers again, where the same refresh is made and the same
    check does refuse -- so the empty list is the stall's doing rather than a
    repository that was never going to be refused;
  * "no child of the killed fetch outlived it" sits beside the same child,
    backgrounded by a fetch that answers at once instead of stalling, which
    does write its marker;
  * "a fetch whose descendant escaped into a session of its own still answers
    with its own exit status" sits beside that identical subject waited on
    through its *output* under the short bound, where the wait does expire --
    so the outcome above is the doing of which event the helper waits on
    rather than something that would hold of either wait;
  * "a stalled fetch of a story branch answers that the branch is not there"
    sits beside the same clone and the same branch with git answering, where
    the same call fetches it and answers it did resolve;
  * "a fetch that succeeded reports no reason" sits beside the four fetches
    that could not ask, each of which reports one -- so the empty string is a
    fetch that established something rather than a field nothing ever fills;
  * "no configuration key was added for the fetch bound" sits beside the same
    reader over the same schema, which finds the bounds that *are* configured;
  * "a run and l5-plan given a declared base start no refresh, move no
    tracking ref, and print and note nothing about one" sits beside the same
    constructions with the base undeclared, where the refresh's fetch is
    started, the tracking ref moves and the line and the note appear;
  * "a story branch here without its artifact is refused without speaking for
    the remote or sending the developer back to plan, and starts no fetch"
    sits beside the refusal given where the remote was asked and answered
    without the branch, whose claim and direction the absent clauses are taken
    from and whose fetch the same recorder sees;
  * "a remote list git could not read is not answered as a repository with no
    remote" -- by the refresh, the story fetch, a re-run's look at the remote,
    the reservation check and l5-plan's reservation -- sits beside the same
    repository once git lists its remotes and once it lists none, where the
    no-remote answer is the one given.

Since story-146 `fetch_story_branch` reports *why* it could not ask as well as
whether the branch resolves, so the four ways it can fail to ask -- a spawn the
platform refused, an expiry at the bound, a non-zero exit, and no remote
configured at all -- are each driven here against the same clone and asserted
to produce their own sentence; a remote list git could not read is driven
beside them, in the section on remotes git could not list. What each of those
sentences then makes `run_story` print is a different subject and lives in
`test_a_run_that_could_not_ask_the_remote_says_so.py` -- except the refusal
for a story branch that already resolves here, where no fetch is made at all,
which is driven here beside the one given where the remote was asked.

No model is invoked anywhere in this file.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import function_source
import conftest

from test_foreign_work_refusal import (
    CONFIG,
    DEFAULT_BRANCH,
    FAIL_AT_ONCE,
    REPO_ROOT,
    STORY_BRANCH,
    STORY_ID,
    Runner,
    branches,
    build_target,
    commit,
    git,
    log_of,
    run_dir_of,
    snapshot,
    state_of,
    write,
)
from test_plan_commit import (
    Planning,
    artifact,
    bare_remote,
    make_planning,
    remote_refs,
    writes,
)
from test_filed_query import waited_for  # the marker wait, from its one home

HARNESS_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS_ROOT / "orchestration"))

import git_remote  # noqa: E402
import harness_config  # noqa: E402
import launching  # noqa: E402
import process_tree  # noqa: E402
import story_coordinator  # noqa: E402
import story_ids  # noqa: E402

COORDINATOR_REL = "orchestration/story_coordinator.py"
COORDINATOR_PATH = HARNESS_ROOT / COORDINATOR_REL
L5_RUN = HARNESS_ROOT / "scripts" / "l5-run"
L5_PLAN = HARNESS_ROOT / "scripts" / "l5-plan"
VALIDATION_FILE = Path(__file__).resolve()


def prompting_disabled(environment) -> bool:
    """Whether a spawn's environment turns git's terminal prompting off.

    Since story-279 a remote git command carries the setting in the
    environment it is started with, built by `launching`, rather than behind
    an `env` prefix on its argument list.
    """
    return all((environment or {}).get(key) == value
               for key, value in launching.NO_TERMINAL_PROMPT.items())


#: A branch name that is not the git default, used wherever a test needs the
#: base and the repository's default branch to be distinguishable.
OTHER_DEFAULT = "trunk"
ELSEWHERE = "feature-somewhere-else"


# --------------------------------------------------------------------------
# The repositories these tests build
# --------------------------------------------------------------------------


def add_remote(tmp_path: Path, root: Path, *, branch: str = DEFAULT_BRANCH,
               name: str = "origin", set_head: bool = True) -> Path:
    """A bare `origin` the target pushes `branch` to, as a real one would be.

    `set_head` publishes `refs/remotes/origin/HEAD`, which is the ref
    `resolve_base` reads and the reason the normal case needs no
    configuration. It is a separate switch because a repository that has never
    been cloned does not have one, and the fallback below is about exactly
    that repository.
    """
    remote = tmp_path / f"{name}-{root.name}.git"
    # `cwd` is stated for the same reason every other git call in the suite
    # states one: a call that names no target inherits this repository.
    subprocess.run(["git", "init", "-q", "--bare", "-b", branch, str(remote)],
                   cwd=tmp_path, check=True, capture_output=True)
    git(root, "remote", "add", name, str(remote))
    git(root, "push", "-q", "-u", name, branch)
    if set_head:
        git(root, "remote", "set-head", name, branch)
    return remote


@pytest.fixture
def make_based(tmp_path: Path):
    """A target repository, optionally with a remote and an origin/HEAD.

    A factory rather than a fixture value because almost every test below
    holds a subject and its control side by side, and the two differ in
    exactly one thing about the base.
    """
    def make(name: str, *, branch: str = DEFAULT_BRANCH, remote: bool = True,
             set_head: bool = True, base_branch: str | None = None) -> Path:
        root = build_target(tmp_path / name)
        if branch != DEFAULT_BRANCH:
            git(root, "branch", "-M", branch)
        if base_branch is not None:
            write(root / ".harness" / "config.yaml",
                  CONFIG + f"base_branch: {base_branch}\n")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "declare the base")
        if remote:
            add_remote(tmp_path, root, branch=branch, set_head=set_head)
        return root
    return make


@pytest.fixture
def based(make_based) -> Path:
    """The normal case: on `main`, level with `origin/main`, origin/HEAD set."""
    return make_based("based-target")


def config_of(root: Path) -> dict:
    import harness_config

    return harness_config.load_config(root)


def run(target_root: Path, *, base: str | None = None,
        start_stage: str | None = None, verdicts: list | None = None,
        runner: Runner | None = None) -> tuple[int, Runner]:
    runner = runner or Runner(target_root, verdicts)
    code = story_coordinator.run_story(
        STORY_ID, REPO_ROOT, target_root, runner,
        start_stage=start_stage, base=base,
    )
    return code, runner


def base_ahead(root: Path, branch: str = DEFAULT_BRANCH) -> None:
    """One commit on the local base that was never pushed."""
    git(root, "checkout", "-q", branch)
    git(root, "commit", "-q", "--allow-empty", "-m", "local, never pushed")


def base_behind(root: Path, branch: str = DEFAULT_BRANCH) -> None:
    """One commit on the remote base that the local one does not have."""
    git(root, "checkout", "-q", "-b", "_someone-else")
    git(root, "commit", "-q", "--allow-empty", "-m", "someone else's commit")
    git(root, "push", "-q", "origin", f"_someone-else:{branch}")
    git(root, "checkout", "-q", branch)
    git(root, "fetch", "-q", "origin")
    git(root, "branch", "-q", "-D", "_someone-else")


def elsewhere(root: Path, name: str = ELSEWHERE) -> None:
    git(root, "checkout", "-q", "-b", name)


def head_branch(root: Path) -> str:
    return git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def events(target_root: Path) -> list[str]:
    text = (run_dir_of(target_root) / "events.log").read_text(encoding="utf-8")
    return [line.split("] ", 1)[1] for line in text.splitlines() if "] " in line]


def history(target_root: Path) -> list[dict]:
    path = run_dir_of(target_root) / "execution-history.json"
    return json.loads(path.read_text(encoding="utf-8"))


def notes(target_root: Path) -> list[dict]:
    """The run's notes other than the one every run writes about its mandate.

    Since story-087 a run records what its pre-flight mandate walk resolved,
    as a note, on every entry. This module is about the note a *stale branch*
    produces, so the mandate's is dropped — by exact equality with the message
    conftest's shared mandate produces, so a change to either wording brings
    the dropped note back rather than silently widening the filter.
    """
    return [entry for entry in history(target_root)
            if entry["event"] == "note"
            and entry["message"] != conftest.MANDATE_NOTE]


# --------------------------------------------------------------------------
# resolve_base: four steps, first answer winning
# --------------------------------------------------------------------------


def test_the_normal_case_needs_no_configuration_and_no_flag(based, capsys):
    """origin/HEAD answers, and a run standing on the answer proceeds.

    The configuration assertion is part of the claim: the acceptance criterion
    is that nothing had to be written, so the config this repository ran under
    is read back and shown to say nothing about a base.
    """
    text = (based / ".harness" / "config.yaml").read_text(encoding="utf-8")
    assert "base_branch" not in text
    assert git(based, "symbolic-ref", "refs/remotes/origin/HEAD").stdout.strip() \
        == "refs/remotes/origin/main"

    assert story_coordinator.resolve_base(based, config_of(based), None) == "main"

    code, runner = run(based)
    assert code == 0
    assert runner.calls != []
    assert STORY_BRANCH in branches(based)


def test_the_config_key_wins_over_the_ref_that_would_have_answered_differently(
    make_based,
):
    """`base_branch` is consulted before origin/HEAD, so the two must disagree
    for the assertion to be about precedence rather than about agreement."""
    root = make_based("config-key-target", base_branch=OTHER_DEFAULT)
    assert git(root, "symbolic-ref", "refs/remotes/origin/HEAD").stdout.strip() \
        == "refs/remotes/origin/main"
    assert config_of(root).get("base_branch") == OTHER_DEFAULT

    assert story_coordinator.resolve_base(root, config_of(root), None) \
        == OTHER_DEFAULT


def test_the_flag_wins_over_both_the_config_key_and_the_ref(make_based):
    root = make_based("flag-target", base_branch=OTHER_DEFAULT)
    assert story_coordinator.resolve_base(root, config_of(root), "declared") \
        == "declared"


@pytest.mark.parametrize("remote", [True, False], ids=["no-origin-head",
                                                       "no-remote-at-all"])
def test_the_literal_fallback_is_what_answers_when_nothing_else_can(
    make_based, remote,
):
    """The repository's own branch is `trunk`, so "main" cannot have come from
    anywhere but the literal.

    This is the criterion's "exercised by a test rather than only documented":
    a fallback tested against a repository whose branch is already `main`
    would pass whether the fallback existed or not.
    """
    root = make_based(f"fallback-{remote}", branch=OTHER_DEFAULT,
                      remote=remote, set_head=False)
    assert head_branch(root) == OTHER_DEFAULT
    assert story_coordinator.resolve_base(root, config_of(root), None) == "main"


def test_that_same_repository_answers_trunk_once_origin_head_is_published(
    make_based,
):
    """The control for the fallback above: one thing differs — origin/HEAD is
    set — and the answer stops being the literal."""
    root = make_based("fallback-control", branch=OTHER_DEFAULT, set_head=True)
    assert story_coordinator.resolve_base(root, config_of(root), None) \
        == OTHER_DEFAULT


def test_resolve_base_reads_and_only_reads(based):
    before = snapshot(based)
    assert story_coordinator.resolve_base(based, config_of(based), None) == "main"
    assert story_coordinator.base_problems(based, "main", False) == []
    assert snapshot(based) == before


# --------------------------------------------------------------------------
# Leg one: HEAD is not standing on the base
# --------------------------------------------------------------------------


@pytest.fixture
def ran_from_elsewhere(based, capsys):
    """A fresh run started from a branch that is not the base.

    With a commit of its own on that branch, so "cut from the base" and "cut
    from where the developer was standing" are two different histories rather
    than the same commit under two names.
    """
    elsewhere(based)
    write(based / "src" / "from_elsewhere.py", "value = 1\n")
    git(based, "add", "-A")
    git(based, "commit", "-q", "-m", "work on the branch the developer is on")
    before = {"head": git(based, "rev-parse", "HEAD").stdout.strip(),
              "branches": branches(based)}
    capsys.readouterr()
    code, runner = run(based)
    captured = capsys.readouterr()
    return code, runner, based, before, captured.err


def test_a_fresh_run_from_a_branch_that_is_not_the_base_cuts_from_the_base(
    ran_from_elsewhere,
):
    """Where the developer is standing decides nothing about what the branch
    is cut from, because since story-117 the run cuts it in a worktree of its
    own from the base *by name*.

    So the run proceeds, and what it cut from is asserted rather than inferred:
    the base's tip is in the story branch's history and the branch the
    developer was standing on is not.
    """
    code, runner, target, before, err = ran_from_elsewhere
    assert code == 0
    assert runner.calls != []
    assert ELSEWHERE not in err
    base_tip = git(target, "rev-parse", DEFAULT_BRANCH).stdout.strip()
    stood_on = git(target, "rev-parse", ELSEWHERE).stdout.strip()
    assert git(target, "merge-base", "--is-ancestor", base_tip, STORY_BRANCH,
               check=False).returncode == 0
    assert git(target, "merge-base", "--is-ancestor", stood_on, STORY_BRANCH,
               check=False).returncode != 0


def test_that_run_leaves_the_branch_it_was_invoked_from_alone(
    ran_from_elsewhere,
):
    """Each thing the developer's own checkout keeps, separately: the run
    worked somewhere else entirely, so nothing here moved.

    `test_the_head_leg_is_asked_only_of_a_caller_that_cuts_from_head` below is
    what shows the leg those absences used to come from is still there.
    """
    code, runner, target, before, _ = ran_from_elsewhere
    assert not (target / ".harness" / "runs" / STORY_ID).exists()  # not here
    assert not (target / ".harness" / "logs" / f"{STORY_ID}.log").exists()
    assert branches(target) == before["branches"] + [STORY_BRANCH]
    assert git(target, "rev-parse", "HEAD").stdout.strip() == before["head"]
    assert head_branch(target) == ELSEWHERE
    assert git(target, "status", "--porcelain").stdout == ""
    # And the run did work, in the tree it cut for itself.
    assert run_dir_of(target).is_dir()
    assert (run_dir_of(target) / "state.json").is_file()
    assert log_of(target).is_file()


def test_the_head_leg_is_asked_only_of_a_caller_that_cuts_from_head(based):
    """The leg is still there, and `from_head` is the whole of what asks it.

    Both directions on one repository in one state: asked as a caller that cuts
    from HEAD asks it, the leg reports where the developer is standing; asked
    as a caller that cuts from a named ref asks it — which since story-117 is
    every caller in the harness — it says nothing, while the other two
    questions are still asked wherever a branch is cut.
    """
    elsewhere(based)

    from_head = story_coordinator.base_problems(based, "main", False)
    assert len(from_head) == 1
    assert ELSEWHERE in from_head[0]
    assert "main" in from_head[0]
    # The default is the from-HEAD behaviour, so a caller written before the
    # parameter existed is unchanged by it.
    assert story_coordinator.base_problems(
        based, "main", False, from_head=True) == from_head

    assert story_coordinator.base_problems(
        based, "main", False, from_head=False) == []
    # The other two questions are asked either way: a ref that does not resolve
    # and a base that has drifted from its remote both still report.
    assert story_coordinator.base_problems(
        based, "no-such-branch", True, from_head=False) != []
    base_ahead(based)
    drifted = story_coordinator.base_problems(
        based, "main", False, from_head=False)
    assert len(drifted) == 1
    assert "origin/main" in drifted[0]


def test_the_same_run_standing_on_the_base_creates_every_one_of_those(based):
    """The control for the five absences above: one thing differs about the
    repository — which branch is checked out — and each one appears."""
    code, runner = run(based)
    assert code == 0
    assert runner.calls != []
    assert run_dir_of(based).is_dir()
    assert (run_dir_of(based) / "state.json").is_file()
    assert log_of(based).is_file()
    assert STORY_BRANCH in branches(based)


def test_a_detached_head_is_establishably_not_on_the_base_and_refuses(based):
    git(based, "checkout", "-q", "--detach", "HEAD")
    problems = story_coordinator.base_problems(based, "main", False)
    assert len(problems) == 1
    assert "detached" in problems[0]
    assert "main" in problems[0]


# --------------------------------------------------------------------------
# Leg two: the base does not match its remote-tracking counterpart
# --------------------------------------------------------------------------


DRIFTS = {
    "ahead": base_ahead,
    "behind": base_behind,
    "diverged": lambda root: (base_behind(root), base_ahead(root)),
}


@pytest.mark.parametrize("drift", sorted(DRIFTS))
def test_a_base_that_differs_from_its_remote_in_any_direction_refuses(
    based, drift, capsys,
):
    """Behind, ahead and diverged each refuse, and the message says which."""
    DRIFTS[drift](based)
    assert head_branch(based) == DEFAULT_BRANCH

    problems = story_coordinator.base_problems(based, "main", False)
    assert len(problems) == 1
    assert "main" in problems[0]
    assert "origin/main" in problems[0]
    if drift in ("ahead", "diverged"):
        assert "ahead" in problems[0]
    if drift in ("behind", "diverged"):
        assert "behind" in problems[0]

    capsys.readouterr()
    code, runner = run(based)
    err = capsys.readouterr().err
    assert code == 1
    assert problems[0] in err
    assert runner.calls == []
    assert not run_dir_of(based).exists()
    assert STORY_BRANCH not in branches(based)


def test_a_base_identical_to_its_remote_proceeds(based):
    """The control for the three drifts: same repository, no drift."""
    assert story_coordinator.base_problems(based, "main", False) == []
    assert run(based)[0] == 0


# --------------------------------------------------------------------------
# Leg two answers from the base as the remote holds it
#
# The leg above compares the base against its *local* remote-tracking ref, and
# until story-144 nothing refreshed that ref first: a checkout that had not
# fetched since the base moved had `main` and `origin/main` in agreement --
# both behind -- and the check passed cleanly while the branch was cut from a
# tree the shared base had left behind. Everything in this section is built
# against that state, which is why it is built by hand: a push moves the
# tracking ref and a fetch is what the refresh now does, so the only way to
# hold "the remote has moved and nothing here has heard about it" is to move
# the remote and put the tracking ref back where it was.
# --------------------------------------------------------------------------


def move_the_remote_on(run_git, branch: str = DEFAULT_BRANCH,
                       remote: str = "origin") -> str:
    """Advance the remote's `branch`, leaving the tracking ref where it was.

    `run_git` is a callable taking git's arguments, so the same construction
    serves the coordinator's repositories and `Planning`'s. What is left behind
    is a checkout whose base and whose `<remote>/<branch>` agree on a commit
    the remote is no longer standing on, which is exactly the checkout
    story-143 was planned in.

    The commit the remote moved to is returned, so a test can say what the
    refresh was supposed to bring back rather than inferring it.
    """
    tracking = f"refs/remotes/{remote}/{branch}"
    was = run_git("rev-parse", tracking).stdout.strip()
    assert was, f"{tracking} does not resolve, so there is nothing to make stale"
    standing_on = run_git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    side = f"_moved-on-the-remote-{branch}"
    # Cut from the tracking ref rather than from `branch`: where the remote
    # stands is what this helper advances, and a remote branch the checkout has
    # no local branch for -- which is the ordinary case for a base whose
    # upstream is not called what the base is called -- has no name to cut from
    # otherwise. For a branch that does have a local counterpart the two are
    # the same commit, which is the state every caller here builds.
    run_git("checkout", "-q", "-b", side, tracking)
    run_git("commit", "-q", "--allow-empty", "-m",
            f"someone else's merge, landed on {remote}/{branch}")
    moved = run_git("rev-parse", "HEAD").stdout.strip()
    run_git("push", "-q", remote, f"{side}:{branch}")
    run_git("checkout", "-q", standing_on)
    run_git("branch", "-q", "-D", side)
    # The push moved the tracking ref, which is the fact this repository is
    # built not to have heard: put it back.
    run_git("update-ref", tracking, was)
    assert run_git("rev-parse", tracking).stdout.strip() == was
    return moved


def unreachable_remote(run_git, tmp_path: Path, remote: str = "origin") -> None:
    """Point the remote's *fetch* URL at a repository that is not there.

    Its push URL is kept, so the only thing that stops working is a fetch:
    everything else an entry point does with the remote -- a plan's claim, its
    push -- goes on working, and what the test then observes is a refresh that
    could not be made rather than a repository that is broken generally.
    """
    pushes_to = run_git("remote", "get-url", remote).stdout.strip()
    assert pushes_to
    run_git("remote", "set-url", remote,
            str(tmp_path / "there-is-no-repository-here.git"))
    run_git("remote", "set-url", "--push", remote, pushes_to)


def all_refs(root: Path) -> dict[str, str]:
    """Every ref, by what a *write to it* would change.

    A symbolic ref is recorded as what it points at and an ordinary one as the
    object it names, because `%(objectname)` resolves a symbolic ref: with it
    alone, `refs/remotes/origin/HEAD` -- which `git remote set-head` makes a
    symbolic ref to `refs/remotes/origin/main` -- reports a new value whenever
    the ref it follows is written, and a reader comparing two of these
    snapshots sees two refs changed where one was written. Reading its target
    instead leaves it unchanged by a write to the ref it follows, and still
    changed by a write to it -- a retarget -- so a scope assertion built on
    this still fails if anything writes a second ref.
    """
    lines = git(root, "for-each-ref",
                "--format=%(refname) "
                "%(if)%(symref)%(then)%(symref)%(else)%(objectname)%(end)"
                ).stdout.splitlines()
    return dict(line.split(" ", 1) for line in lines)


#: The fragment a refresh that could not be made carries in its sentence. It is
#: written once here because two tests below assert its *absence* -- a refresh
#: that was made, and a run that never attempted one -- and an absence of a
#: string nothing else asserts is an absence that empties itself the moment the
#: wording moves. The presence assertions beside them are what hold it: a
#: wording change reddens those rather than quietly greening these.
REFRESH_FAILED = "could not be refreshed"


@pytest.fixture
def stale_tracking(based) -> Path:
    """`main` level with `origin/main`, and the remote a commit further on."""
    move_the_remote_on(lambda *args: git(based, *args))
    assert git(based, "rev-parse", DEFAULT_BRANCH).stdout \
        == git(based, "rev-parse", f"origin/{DEFAULT_BRANCH}").stdout, \
        "the base and its tracking ref were meant to agree"
    return based


def test_a_base_level_with_a_stale_tracking_ref_is_refused(stale_tracking):
    """The story in one test: the check cannot see a stale base until the ref
    it reads is refreshed, and once it is, it refuses.

    The first assertion is the demonstration that the second one fails without
    the implementation: asked of this repository the way it was asked before
    the refresh existed, the check finds nothing to say, because the two things
    it compares agree. Nothing about the repository changes between the two
    calls except that the tracking ref has been brought up to date.
    """
    unrefreshed = story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False)
    assert unrefreshed == [], \
        "the check answered something without a refresh, so the refusal below " \
        "would hold whether the refresh happened or not"

    assert story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH) == ""

    refused = story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False)
    assert len(refused) == 1
    assert DEFAULT_BRANCH in refused[0]
    assert f"origin/{DEFAULT_BRANCH}" in refused[0]
    assert "behind" in refused[0]


def test_that_refusal_is_the_existing_drifted_base_wording_unchanged(
    stale_tracking, make_based,
):
    """Word for word what a base behind its remote has always been refused
    with: the two repositories are different repositories at different paths,
    so equality here is equality of a message derived from the branch names
    alone -- which is what the unchanged `_refuse_base` produces."""
    fetched = make_based("already-fetched")
    base_behind(fetched)
    known = story_coordinator.base_problems(fetched, DEFAULT_BRANCH, False)
    assert len(known) == 1 and "behind" in known[0]

    story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH)
    assert story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False) == known


def test_a_run_whose_base_is_only_stale_in_the_tracking_ref_refuses(
    stale_tracking, capsys,
):
    """Driven through the entry point, where the refusal has to leave nothing
    behind. Its control is `test_a_base_identical_to_its_remote_proceeds`: the
    same repository with a remote that has not moved runs to completion."""
    capsys.readouterr()
    code, runner = run(stale_tracking)
    err = capsys.readouterr().err

    assert code == 1
    assert f"origin/{DEFAULT_BRANCH}" in err
    assert runner.calls == []
    assert not run_dir_of(stale_tracking).exists()
    assert STORY_BRANCH not in branches(stale_tracking)


def test_the_refresh_writes_the_one_tracking_ref_it_reads_and_nothing_else(
    make_based, tmp_path,
):
    """Every ref before and after, with a second stale tracking ref standing
    beside the base's so the absence is an absence and not an emptiness.

    The control is the same function asked about that second branch at the end:
    `origin/trunk` was left where it was by the refresh of `main`, and moves
    the moment the refresh is asked about `trunk`.
    """
    root = make_based("only-that-ref")
    git(root, "checkout", "-q", "-b", OTHER_DEFAULT)
    git(root, "push", "-q", "-u", "origin", OTHER_DEFAULT)
    git(root, "checkout", "-q", DEFAULT_BRANCH)
    move_the_remote_on(lambda *args: git(root, *args))
    move_the_remote_on(lambda *args: git(root, *args), branch=OTHER_DEFAULT)

    tracked = f"refs/remotes/origin/{DEFAULT_BRANCH}"
    other = f"refs/remotes/origin/{OTHER_DEFAULT}"
    before_refs = all_refs(root)
    before = snapshot(root)

    assert story_coordinator.refresh_base(root, DEFAULT_BRANCH) == ""

    after_refs = all_refs(root)
    changed = {name for name in set(before_refs) | set(after_refs)
               if before_refs.get(name) != after_refs.get(name)}
    assert changed == {tracked}, (before_refs, after_refs)
    assert after_refs[other] == before_refs[other]
    # `origin/HEAD` follows the ref that was written, so it is the case
    # `all_refs` is careful about: read as an object it would report a second
    # ref changed, and it is left in the comparison above -- rather than
    # excluded from it -- so a refresh that *retargeted* it would still fail.
    head = "refs/remotes/origin/HEAD"
    assert before_refs[head] == tracked and after_refs[head] == tracked
    assert git(root, "rev-parse", head).stdout \
        == git(root, "rev-parse", tracked).stdout
    # The working tree, the index, HEAD, the stash and the local branches are
    # what `snapshot` holds; only its branch listing may differ, because that
    # listing includes the one ref above.
    after = snapshot(root)
    assert {k: v for k, v in after.items() if k != "branches"} \
        == {k: v for k, v in before.items() if k != "branches"}

    # The control: that other ref is stale in exactly the same way, and the
    # same function moves it when it is the base being refreshed.
    assert story_coordinator.refresh_base(root, OTHER_DEFAULT) == ""
    assert all_refs(root)[other] != before_refs[other]


def test_the_fetch_runs_with_gits_terminal_prompting_disabled(
    stale_tracking, monkeypatch,
):
    """A checkout with no credentials must report a reason rather than hang a
    pre-flight on a password prompt, and `GIT_TERMINAL_PROMPT=0` is the only
    thing git reads for that.

    Two halves, because either alone would be satisfied by something that does
    not disable anything: the fetch is spawned under the prefix, and a child
    spawned under that prefix really does see the variable set.
    """
    spawned = []
    # The fetch is spawned through `Popen` rather than `run` since story-145
    # bounded it: `run` cannot be waited on under a timeout and then have its
    # process group killed, because it exposes no pid. What is observed here is
    # the argument list the fetch is spawned with and, since story-279, the
    # environment it is spawned with, which carries the setting.
    real = subprocess.Popen

    def watched(command, *args, **kwargs):
        spawned.append((list(command), kwargs.get("env")))
        return real(command, *args, **kwargs)

    monkeypatch.setattr(story_coordinator.subprocess, "Popen", watched)
    assert story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH) == ""

    fetches = [(c, env) for c, env in spawned if "fetch" in c]
    assert len(fetches) == 1, spawned
    command, environment = fetches[0]
    assert prompting_disabled(environment), command

    # This half spawns a child of its own to read the variable back, so it goes
    # through the unpatched `subprocess.run` rather than through the `Popen`
    # the half above is watching.
    seen = subprocess.run(
        ["sh", "-c", "printf %s \"$GIT_TERMINAL_PROMPT\""], env=environment,
        capture_output=True, text=True, check=True)
    assert seen.stdout == "0"


#: A remote-side branch name deliberately unequal to the local base's, so that
#: a refresh which guessed the base's own name and one which read git's record
#: of the upstream fetch different refs and land different objects.
REMOTE_SIDE = "mainline"


@pytest.fixture
def upstream_under_another_name(make_based) -> tuple[Path, str, str]:
    """A base whose upstream branch is not called what the base is called.

    `main` tracks `origin/mainline`, the remote's `mainline` has moved, and the
    remote's `main` has stayed where it was — so the object a refresh brings
    back says which of the two names it fetched. The tracking ref is returned
    with the commit the remote moved `mainline` to.
    """
    root = make_based("upstream-under-another-name")
    git(root, "push", "-q", "origin", f"{DEFAULT_BRANCH}:{REMOTE_SIDE}")
    git(root, "fetch", "-q", "origin")
    git(root, "config", f"branch.{DEFAULT_BRANCH}.merge",
        f"refs/heads/{REMOTE_SIDE}")
    tracking = f"refs/remotes/origin/{REMOTE_SIDE}"
    assert story_coordinator._base_tracking_ref(root, DEFAULT_BRANCH) == tracking
    moved = move_the_remote_on(lambda *args: git(root, *args),
                               branch=REMOTE_SIDE)
    assert git(root, "rev-parse", f"origin/{DEFAULT_BRANCH}").stdout.strip() \
        != moved, "the two remote branches were meant to differ"
    return root, tracking, moved


def test_the_refresh_fetches_the_branch_git_records_as_the_upstream(
    upstream_under_another_name,
):
    """`branch.<base>.merge` is the remote-side name, and the base's own name is
    only the fallback for a base that states no upstream.

    The object is what tells the two apart: the remote's `mainline` has moved
    and its `main` has not, so a refresh that fetched the base's own name would
    write the *unmoved* commit into the tracking ref and the check below would
    find nothing to say. The control beneath makes exactly that repository — the
    same one with the upstream record removed — and shows the check falling
    silent, so the assertions above are the record's doing rather than
    something that held anyway.
    """
    root, tracking, moved = upstream_under_another_name

    assert story_coordinator.refresh_base(root, DEFAULT_BRANCH) == ""

    assert git(root, "rev-parse", tracking).stdout.strip() == moved
    refused = story_coordinator.base_problems(root, DEFAULT_BRANCH, False)
    assert len(refused) == 1 and "behind" in refused[0]

    # The control: with nothing recording an upstream, the refresh has only the
    # base's own name to go on, fetches `main`, leaves `origin/mainline` where
    # it stands, and the check has nothing to say about a base level with it.
    git(root, "config", "--unset", f"branch.{DEFAULT_BRANCH}.merge")
    git(root, "update-ref", tracking,
        git(root, "rev-parse", DEFAULT_BRANCH).stdout.strip())
    assert story_coordinator.refresh_base(root, DEFAULT_BRANCH) == ""
    assert git(root, "rev-parse", tracking).stdout.strip() != moved
    assert story_coordinator.base_problems(root, DEFAULT_BRANCH, False) == []


def test_a_fetch_the_platform_will_not_spawn_is_reported_rather_than_raised(
    stale_tracking, monkeypatch,
):
    """The refresh reports every way it can fail, including the one that is not
    a failed fetch: a platform with nothing to run the prompting prefix with
    raises at the spawn, and a pre-flight may not die of that.

    The control is the same call without the monkeypatch, in the first
    assertion: this repository's refresh does succeed, so the sentence below is
    the refused spawn's and not the repository's.
    """
    assert story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH) == ""
    git(stale_tracking, "update-ref", f"refs/remotes/origin/{DEFAULT_BRANCH}",
        git(stale_tracking, "rev-parse", DEFAULT_BRANCH).stdout.strip())

    # Patched at `Popen` rather than `run` for the reason given above: since
    # story-145 the fetch is spawned there so it can be bounded. What is
    # refused, and what the refusal must be reported as, are unchanged.
    real = subprocess.Popen
    refused = "no such executable to run the refresh with"

    def will_not_spawn(command, *args, **kwargs):
        if prompting_disabled(kwargs.get("env")):
            raise OSError(refused)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(story_coordinator.subprocess, "Popen", will_not_spawn)

    reason = story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH)
    assert REFRESH_FAILED in reason
    assert refused in reason
    assert "\n" not in reason
    # And the decision is the one the unrefreshed ref gives, unchanged.
    assert story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False) == []


def test_a_refresh_that_could_not_be_made_leaves_the_decision_where_it_was(
    stale_tracking, tmp_path, capsys,
):
    """A network condition may not refuse a run: the check reaches exactly the
    verdict it reached before this story, from the tracking ref as it stands,
    and the reason is reported rather than raised.

    Both halves are asserted against the same repository the two tests above
    refuse, so "the decision it would have reached" is one a reader can see is
    different from the decision a reachable remote produces.
    """
    unreachable_remote(lambda *args: git(stale_tracking, *args), tmp_path)
    tracking = git(stale_tracking, "rev-parse",
                   f"origin/{DEFAULT_BRANCH}").stdout.strip()

    reason = story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH)
    assert reason != ""
    assert "\n" not in reason, "one line, printed at an entry point"
    assert DEFAULT_BRANCH in reason
    assert "origin" in reason
    assert REFRESH_FAILED in reason, \
        "the fragment the absences below are asserted against moved"
    # Nothing was refreshed, so the check answers from the ref as it stands.
    assert git(stale_tracking, "rev-parse",
               f"origin/{DEFAULT_BRANCH}").stdout.strip() == tracking
    assert story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False) == []

    capsys.readouterr()
    code, runner = run(stale_tracking)
    out = capsys.readouterr().out
    assert code == 0, "a network condition refused the run"
    assert runner.calls != []
    assert reason in out


def test_a_run_that_proceeded_on_an_unrefreshed_ref_says_so_in_its_own_record(
    stale_tracking, tmp_path,
):
    """One write, two renderings, beside the behind-the-base note.

    Its control is `test_a_refresh_that_was_made_records_nothing` below: the
    same readers over a run whose refresh succeeded find nothing.
    """
    unreachable_remote(lambda *args: git(stale_tracking, *args), tmp_path)
    reason = story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH)
    assert reason != ""

    assert run(stale_tracking)[0] == 0
    entries = notes(stale_tracking)
    assert [entry["message"] for entry in entries] == [reason]
    assert [line for line in events(stale_tracking) if line == reason] == [reason]


def test_a_refresh_that_was_made_records_nothing(based, capsys):
    """The control for the two above: a reachable remote, the same run, and the
    refresh neither prints a line nor appends a note."""
    capsys.readouterr()
    code, runner = run(based)
    out = capsys.readouterr().out

    assert code == 0
    assert runner.calls != []
    assert notes(based) == []
    assert REFRESH_FAILED not in out


@pytest.mark.parametrize("repository", ["no-remote", "no-counterpart",
                                        "not-a-repository"])
def test_nothing_to_refresh_is_not_a_failed_refresh(
    make_based, tmp_path, repository,
):
    """A repository with no remote, a base nobody has pushed, and a root that
    is not a repository each have nothing to refresh and report nothing.

    The control is the fourth case, built in the same loop's shape: the same
    function over a repository that *does* have a counterpart and cannot reach
    its remote answers a sentence.
    """
    if repository == "no-remote":
        root = make_based("nothing-no-remote", remote=False)
        base = DEFAULT_BRANCH
    elif repository == "no-counterpart":
        root = make_based("nothing-no-counterpart")
        git(root, "checkout", "-q", "-b", OTHER_DEFAULT)
        base = OTHER_DEFAULT
        assert git(root, "rev-parse", "--verify", f"refs/remotes/origin/{base}",
                   check=False).returncode != 0
    else:
        root = tmp_path / "nothing-not-a-repository"
        root.mkdir()
        base = DEFAULT_BRANCH

    assert story_coordinator.refresh_base(root, base) == ""

    reachable = make_based("nothing-control")
    unreachable_remote(lambda *args: git(reachable, *args), tmp_path)
    assert story_coordinator.refresh_base(reachable, DEFAULT_BRANCH) != ""


def test_the_refresh_is_not_attempted_for_a_story_branch_that_already_exists(
    stale_tracking, tmp_path, capsys,
):
    """A resume does no network work, so it cannot be told anything about the
    remote -- and is not refused for a base it is not cutting anything from.

    The observable is the failed refresh's own report: with an unreachable
    remote a refresh that was attempted says so, and this run says nothing. Its
    control is the same repository with the same unreachable remote and the
    branch not yet created, where the sentence is printed and noted.
    """
    unreachable_remote(lambda *args: git(stale_tracking, *args), tmp_path)
    git(stale_tracking, "branch", STORY_BRANCH)

    capsys.readouterr()
    code, runner = run(stale_tracking)
    out = capsys.readouterr().out
    assert code == 0
    assert runner.calls != []
    assert REFRESH_FAILED not in out
    assert notes(stale_tracking) == []


def test_that_same_repository_reports_it_when_the_branch_is_not_there_yet(
    stale_tracking, tmp_path, capsys,
):
    """The control for the test above: one thing differs -- whether the story
    branch already exists -- and the refresh is attempted and reported."""
    unreachable_remote(lambda *args: git(stale_tracking, *args), tmp_path)

    capsys.readouterr()
    code, runner = run(stale_tracking)
    out = capsys.readouterr().out
    assert code == 0
    assert runner.calls != []
    assert REFRESH_FAILED in out
    assert len(notes(stale_tracking)) == 1


def fetches_spawned(patch) -> list[list[str]]:
    """Every git fetch started while `patch` holds, as its argument list.

    Recorded at `Popen` as each is started, rather than read out of the source,
    so what a test asserts is the fetches a call really made. Every other
    process is started exactly as it would have been.
    """
    seen: list[list[str]] = []
    real = subprocess.Popen

    def watched(command, *args, **kwargs):
        argv = ([str(word) for word in command]
                if isinstance(command, (list, tuple)) else [])
        if "fetch" in argv:
            seen.append(argv)
        return real(command, *args, **kwargs)

    patch.setattr(story_coordinator.subprocess, "Popen", watched)
    return seen


def refresh_notes(target_root: Path) -> list[str]:
    """The notes a run recorded about a refresh it could not make."""
    return [entry["message"] for entry in notes(target_root)
            if REFRESH_FAILED in entry["message"]]


def test_a_run_makes_no_refresh_of_a_base_the_developer_declared(
    make_based, tmp_path, capsys, monkeypatch,
):
    """A base named with `--base` is not refreshed: the leg of the base check
    that reads the refreshed ref is not asked of a declared base, so a refresh
    would be network work nothing reads, and a sentence about it would be a
    sentence about nothing the run decided.

    The remote's fetch URL is pointed at nothing, so a refresh that was made
    would fail and say so in a line and a note, and every fetch the run starts
    is recorded as it is started. The run declaring its base starts none,
    prints no such line and records no such note.

    The control is a repository built the same way and run without the flag,
    where the refresh's fetch is started and the line and the note appear --
    so the three absences are the declaration's doing rather than a run that
    could not have refreshed anything.
    """
    declared = make_based("declared-base-not-refreshed")
    unreachable_remote(lambda *args: git(declared, *args), tmp_path)

    capsys.readouterr()
    with monkeypatch.context() as watching:
        started = fetches_spawned(watching)
        code, runner = run(declared, base=DEFAULT_BRANCH)
    printed = capsys.readouterr()

    assert code == 0, printed.err
    assert runner.calls != []
    assert started == []
    assert REFRESH_FAILED not in printed.out + printed.err
    assert refresh_notes(declared) == []

    # The control: the same repository undeclared.
    undeclared = make_based("undeclared-base-refreshed")
    unreachable_remote(lambda *args: git(undeclared, *args), tmp_path)

    capsys.readouterr()
    with monkeypatch.context() as watching:
        also_started = fetches_spawned(watching)
        code, runner = run(undeclared)
    printed = capsys.readouterr()

    assert code == 0, printed.err
    assert also_started != []
    assert REFRESH_FAILED in printed.out
    assert len(refresh_notes(undeclared)) == 1


# --------------------------------------------------------------------------
# A fetch that answers with nothing
#
# The refresh already reports a remote that answers with an *error*. What is
# asserted here is the remote that answers with nothing at all: a host dropping
# packets rather than refusing them, an unknown ssh host key, a passphrase with
# no agent. None of those is reached by `GIT_TERMINAL_PROMPT`, so the bound and
# the group kill are what make the promise hold for them.
#
# Every fetch below is driven against a `git` these tests write, which sits
# there rather than answering. Nothing here waits on a real network, and
# nothing here bounds how fast the machine must be: the stub is asked to sit
# for far longer than any ceiling asserted against, so a call that came back
# inside the ceiling can only have come back because the fetch was killed, and
# a loaded machine makes that more true rather than less.
# --------------------------------------------------------------------------


#: How long the stub is asked to sit there rather than answering. Far longer
#: than every bound and ceiling below, so a fetch observed coming back cannot
#: have been waited out.
#:
#: It has to clear one bound that is *not* declared below it. The
#: escaped-descendant case runs under the shipped
#: `story_coordinator.FETCH_TIMEOUT_SECONDS` rather than under a substituted
#: bound, and its subject holds the descriptors it inherited for
#: `CHILD_SLEEP_SECONDS` plus this constant. That hold has to stay above the
#: shipped bound: were it shorter, a helper that had gone back to waiting on
#: pipes would reach end of file inside the bound, and the case would pass
#: while establishing nothing about which event is waited on. So anyone
#: lowering this number, or raising the shipped one, is trading away the
#: case's ability to report that regression.
LONGER_THAN_ANY_BOUND = 45

#: The bound the stalled fetches are driven under, substituted for the shipped
#: `FETCH_TIMEOUT_SECONDS` so a test does not wait the shipped duration. What
#: it is substituted *into* is what the tests are about: one attribute is
#: patched and both fetches are observed obeying it, which is the whole of
#: "one constant, no second spelling that can disagree".
STALL_BOUND_SECONDS = 1.0

#: The wall-clock ceiling a killed fetch must come back inside. Far above the
#: bound and far below the sleep, so it separates a kill from a wait without
#: being a stopwatch on a loaded machine.
KILL_CEILING_SECONDS = 20.0

#: How long the child a stalling fetch backgrounds sleeps before writing its
#: marker, and how long the tests wait for that marker to appear or fail to.
#: Longer than the moment its leader is killed, so a marker that appears can
#: only have been written by a child that outlived the group kill.
CHILD_SLEEP_SECONDS = 3
PATIENCE_SECONDS = 20.0

#: The real git, resolved before anything shadows it on PATH, so the stub can
#: hand everything that is not a fetch to it and the repositories these tests
#: build go on working normally.
REAL_GIT = shutil.which("git")


def background_a_child(marker: Path) -> str:
    """Shell that backgrounds a child which would outlive its leader.

    The marker is the process-group question asked twice: a child that survived
    its leader writes it, and a child killed with the group never does. It
    stands for the ssh a fetch to an ssh remote really does spawn, which is the
    reason the fetch is put in a session of its own at all.
    """
    return (f'sh -c \'sleep {CHILD_SLEEP_SECONDS}; '
            f'echo survived > "{launching.posix_path(marker)}"\' &\n')


def never_answers(marker: Path | None = None) -> str:
    """A fetch that sits there for far longer than any bound asserted here."""
    return ((background_a_child(marker) if marker else "")
            + f"sleep {LONGER_THAN_ANY_BOUND}\nexit 0\n")


def answers_at_once(marker: Path | None = None) -> str:
    """The same fetch without the stall, which is the control's only change."""
    return (background_a_child(marker) if marker else "") + "exit 0\n"


#: What the stub exits with when it is asked to fail. Any non-zero number
#: would do; it is named so the sentence's fallback can be asserted to carry
#: this one rather than some other.
FETCH_EXIT_CODE = 7


def fails_saying(said: str) -> str:
    """A fetch that answers with an error and says why, as a remote does: on
    stderr, before a non-zero exit."""
    return f'echo "{said}" >&2\nexit {FETCH_EXIT_CODE}\n'


def fails_silently() -> str:
    """The same failure with nothing said, which is the control for the detail
    a fetch that did say something produces."""
    return f"exit {FETCH_EXIT_CODE}\n"


#: The file beside the stand-in `git_that` writes naming the one subcommand it
#: intercepts, so `on_path` can send only that one through it on Windows.
INTERCEPTED = "git-intercepts"


def git_that(directory: Path, on_act: str, *, act: str = "fetch") -> Path:
    """A `git` doing `on_act` for one subcommand and being real git for the rest.

    Everything the refresh and `fetch_story_branch` ask git that is *not* a
    fetch -- the upstream, the remote, the refs the check compares -- has to go
    on answering truthfully, or what the tests below observe would be a
    repository that stopped working rather than a fetch that stopped answering.
    So the stub dispatches on the one subcommand it exists to intercept and
    execs the real git for the rest.

    `act` is that subcommand, and a fetch unless a caller names another. Since
    story-226 the coordinator sends two more git commands to a remote through
    the same bounded helper as the fetches -- the push of a completed run's
    branch and the `ls-remote` that reads the remote's tip back -- and
    `tests/test_a_completed_run_pushes_its_branch.py` drives each of them
    through this one stand-in rather than a copy of it. The stand-ins below
    (`never_answers`, `answers_at_once`, `fails_saying`, `fails_silently`) are
    what the intercepted command does, whichever command that is.
    """
    assert REAL_GIT, "there is no git on PATH to hand the other subcommands to"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / INTERCEPTED).write_text(act, encoding="utf-8")
    stub = directory / "git"
    stub.write_text(
        "#!/bin/sh\n"
        'for arg in "$@"; do\n'
        f'  if [ "$arg" = "{act}" ]; then\n'
        + on_act +
        "  fi\n"
        "done\n"
        f'exec {launching.shell_path(REAL_GIT)} "$@"\n',
        encoding="utf-8")
    stub.chmod(0o755)
    return directory


def on_path(patch, directory: Path) -> None:
    """Put `directory` in front of PATH for the duration of `patch`.

    On Windows, which starts a bare `git` only as a `git.exe`, the stand-in
    `git_that` wrote there is started in git's place through the shell every
    fake written as a shell script is started through, but only for a `git`
    naming the one subcommand the stand-in intercepts, by the rule the
    stand-in itself intercepts by. Every other `git` is the real one, started
    with its words unchanged: Git for Windows' shell rewrites words such as
    `main^{commit}` before the real git it hands them to could read them, so
    passing them through it would be testing that shell rather than the
    harness. That is what the stand-in found first on PATH does on macOS and
    Linux, where the stand-in hands every other subcommand on as it was given.
    """
    patch.setenv("PATH", f"{directory}{os.pathsep}{os.environ['PATH']}")
    if not conftest.ON_WINDOWS:
        return
    stand_in = conftest.shell_argv(directory / "git")
    act = (directory / INTERCEPTED).read_text(encoding="utf-8")
    started = subprocess.Popen

    class InGitsPlace(started):
        def __init__(self, args, *rest, **kwargs):
            if (isinstance(args, (list, tuple)) and args
                    and str(args[0]) in ("git", "git.exe")
                    and act in [str(word) for word in args[1:]]):
                args = [*stand_in, *args[1:]]
            super().__init__(args, *rest, **kwargs)

    patch.setattr(subprocess, "Popen", InGitsPlace)


#: What a recorded wait was a wait on: the fetch, the stop's own `taskkill`
#: for that fetch, which only the Windows stop starts, or anything else.
THE_FETCH = "the fetch"
THE_FETCHS_STOP = "the stop's taskkill for the fetch"
ANYTHING_ELSE = "anything else"


def recorded_waits(patch) -> list[tuple[str, float | None]]:
    """Every wait the coordinator makes on a spawned process, and on what.

    Recorded by subclassing `Popen` rather than by reading the source, so what
    is asserted is the timeout the fetch's wait was actually given rather than
    the one its call site appears to pass. Each entry says what the process
    waited on was — the fetch, the stop's `taskkill` for that fetch, matched by
    the command `process_tree.taskkill_command` builds for the fetch's pid, or
    anything else — and what bound the wait carried, which is what lets a
    caller assert each part: the fetch's wait is bounded, the stop's own wait
    carries the stop's own bound, and every other git the coordinator spawns
    is waited on exactly as it was before.

    Both ways of waiting are recorded, because the two waits differ in kind
    rather than only in bound: the fetch waits on the *process*, so that a
    descendant still holding its output cannot be mistaken for a fetch that
    never answered, while everything else the coordinator spawns goes through
    `subprocess.run` and waits on the output.
    """
    seen: list[tuple[str, float | None]] = []
    fetches: list[int] = []
    real = subprocess.Popen

    class Recording(real):
        def __init__(self, argv, *rest, **kwargs):
            words = ([str(word) for word in argv]
                     if isinstance(argv, (list, tuple)) else [])
            if "fetch" in words:
                self.waited_on = THE_FETCH
            elif any(words == process_tree.taskkill_command(pid)
                     for pid in fetches):
                self.waited_on = THE_FETCHS_STOP
            else:
                self.waited_on = ANYTHING_ELSE
            super().__init__(argv, *rest, **kwargs)
            if self.waited_on == THE_FETCH:
                fetches.append(self.pid)

        def communicate(self, *args, timeout=None, **kwargs):
            seen.append((self.waited_on, timeout))
            return super().communicate(*args, timeout=timeout, **kwargs)

        def wait(self, timeout=None):
            seen.append((self.waited_on, timeout))
            return super().wait(timeout=timeout)

    patch.setattr(story_coordinator.subprocess, "Popen", Recording)
    return seen


#: What the escaping subject below exits with. Distinct from every other exit
#: status this module produces, so an outcome carrying it can only have carried
#: the subject's own answer: `_RemoteOutcome` (`_FetchOutcome` until story-226
#: generalised it to every git command sent to a remote) defaults `returncode`
#: to None and a fetch killed at the bound is constructed without one, so
#: nothing but the subject exiting could have put this number there.
ESCAPING_EXIT_CODE = 23


def escapes_into_its_own_session(directory: Path, marker: Path) -> Path:
    """A subject that backgrounds a descendant into a session of its own and
    then exits at once with `ESCAPING_EXIT_CODE`.

    Written once and driven by both cases below, so the control drives the
    *same* subject rather than one that resembles it. `os.setsid()` is called
    from Python rather than through a `setsid` binary, which macOS does not
    ship.

    The descendant inherits whatever stdout and stderr the subject was given --
    the anonymous temporary files `process_tree.run_bounded` keeps a bounded
    command's output in under `_bounded_fetch`, pipes under the control --
    and holds them for `LONGER_THAN_ANY_BOUND` after writing its
    marker. That is the whole point: which of the two events a waiter waits on
    is what separates the two cases.
    """
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / "escapes.sh"
    script.write_text(
        "#!/bin/sh\n"
        f"{sys.executable} -c 'import os, time; os.setsid(); "
        f"time.sleep({CHILD_SLEEP_SECONDS}); "
        f'open("{marker}", "w").write("escaped"); '
        f"time.sleep({LONGER_THAN_ANY_BOUND})' &\n"
        f"exit {ESCAPING_EXIT_CODE}\n",
        encoding="utf-8")
    script.chmod(0o755)
    return script


def test_a_fetch_that_never_answers_is_killed_at_the_bound_and_reported(
    stale_tracking, tmp_path, monkeypatch,
):
    """The story in one test: a remote that answers with nothing reaches the
    same reported-never-refused outcome an unreachable one already reaches.

    The kill is observed rather than argued: the stub was asked to sit for far
    longer than the ceiling, so a call that returned inside it can only have
    returned because the fetch was killed at the bound.

    The control is the same repository the moment its git answers again. The
    empty refusal below would hold for a base nobody was ever going to refuse,
    and this one is refused: one thing changes -- whether the fetch answers --
    and the refresh is made and the check refuses.
    """
    tracking = f"origin/{DEFAULT_BRANCH}"
    stood_at = git(stale_tracking, "rev-parse", tracking).stdout.strip()

    with monkeypatch.context() as stalled:
        waits = recorded_waits(stalled)
        on_path(stalled, git_that(tmp_path / "stalling", never_answers()))
        stalled.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                        STALL_BOUND_SECONDS)

        started = time.monotonic()
        reason = story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH)
        elapsed = time.monotonic() - started

    assert elapsed < KILL_CEILING_SECONDS, elapsed
    assert elapsed < LONGER_THAN_ANY_BOUND

    # The fetch was waited on under the bound and then waited on again under
    # the same bound, which is the reap after the kill: a group killed and
    # never reaped leaves a zombie behind, and a reap that could wait forever
    # would give back the guarantee the kill had just established.
    assert [wait for what, wait in waits if what == THE_FETCH] \
        == [STALL_BOUND_SECONDS, STALL_BOUND_SECONDS]
    # And nothing else the coordinator spawned was bounded, so this is a fetch
    # that is bounded rather than a coordinator that became impatient with
    # everything it runs. The second assertion is what stops the first from
    # being a claim about an empty set.
    assert [wait for what, wait in waits if what == ANYTHING_ELSE] != []
    assert {wait for what, wait in waits if what == ANYTHING_ELSE} == {None}
    # The stop's own wait, on the taskkill only the Windows stop starts while
    # the fetch is still running, carries the stop's own bound there; on
    # macOS and Linux the stop starts nothing to wait on.
    stops = [wait for what, wait in waits if what == THE_FETCHS_STOP]
    if conftest.ON_WINDOWS:
        assert stops != []
        assert None not in stops, stops
        assert max(stops) == process_tree.TASKKILL_SECONDS, stops
    else:
        assert stops == []
        # The control for that absence: the same recording, handed a stop's
        # command for a fetch it recorded, classifies the stop's wait as one.
        # The stop's command is the interpreter here, since only Windows has
        # a taskkill to start.
        with monkeypatch.context() as stopping:
            control = recorded_waits(stopping)
            stopping.setattr(process_tree, "taskkill_command",
                             lambda pid: [sys.executable, "-c", "", str(pid)])
            fetch = subprocess.Popen([sys.executable, "-c", "", "fetch"])
            fetch.wait()
            subprocess.run(process_tree.taskkill_command(fetch.pid),
                           check=True, timeout=process_tree.TASKKILL_SECONDS)
        assert [wait for what, wait in control if what == THE_FETCHS_STOP] \
            != [], control

    # One sentence, in the shape a failed fetch already answers with: the base,
    # the remote, a detail, and the ref the check then answered from.
    assert REFRESH_FAILED in reason
    assert "\n" not in reason, "one line, printed at an entry point"
    assert DEFAULT_BRANCH in reason
    assert "origin" in reason
    assert tracking in reason
    assert str(STALL_BOUND_SECONDS) in reason, reason

    # Nothing was refreshed and nothing was refused: the check answers from the
    # ref as it stands, which is the decision it reaches with no refresh at all.
    assert git(stale_tracking, "rev-parse", tracking).stdout.strip() == stood_at
    assert story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False) == []

    # The control for that emptiness.
    assert story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH) == ""
    refused = story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False)
    assert len(refused) == 1 and "behind" in refused[0]


def test_the_kill_reaches_the_process_group_the_fetch_leads(
    stale_tracking, tmp_path, monkeypatch,
):
    """A fetch to an ssh remote spawns an ssh, and killing the fetch alone
    would leave that child running past the bound.

    The absence is controlled by the test below rather than beside itself: the
    same child, backgrounded by a fetch that is not killed, does write its
    marker -- so a marker that never appears is a fact about the kill rather
    than about a child that was never going to write one.
    """
    marker = tmp_path / "the-child-the-fetch-spawned-survived"
    with monkeypatch.context() as stalled:
        on_path(stalled, git_that(tmp_path / "stalling-with-a-child",
                                  never_answers(marker)))
        stalled.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                        STALL_BOUND_SECONDS)
        assert story_coordinator.refresh_base(
            stale_tracking, DEFAULT_BRANCH) != ""

    assert not waited_for(marker, CHILD_SLEEP_SECONDS * 2), \
        "a child of the killed fetch outlived it"


def test_that_same_child_writes_its_marker_when_its_fetch_is_not_killed(
    stale_tracking, tmp_path, monkeypatch,
):
    """The control for the absence above. The stub backgrounds the identical
    child and then exits at once instead of sitting there, so nothing is killed
    and the child runs to its marker."""
    marker = tmp_path / "the-child-the-fetch-spawned-survived"
    with monkeypatch.context() as answering:
        on_path(answering, git_that(tmp_path / "answering-with-a-child",
                                    answers_at_once(marker)))
        answering.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                          STALL_BOUND_SECONDS)
        assert story_coordinator.refresh_base(
            stale_tracking, DEFAULT_BRANCH) == ""

    assert waited_for(marker, PATIENCE_SECONDS), \
        "the child never writes its marker, so its absence above proves nothing"


@conftest.skipped_on_windows(
    "tests/test_branch_base.py"
    "::test_a_descendant_still_holding_the_output_does_not_extend_the_bound")
def test_a_descendant_that_escaped_the_group_does_not_extend_the_bound(
    tmp_path,
):
    """A fetch answers, and something it spawned outlives it in a session of
    its own -- which is what a daemonizing child does, and what git's own
    background maintenance does.

    Such a child holds whatever descriptors the fetch was given for as long as
    it lives, so a wait on the fetch's *output* waits out the child rather than
    the fetch. The bound is on the fetch answering, so the helper comes back
    when the fetch does, however long its escaped descendant goes on running.

    That claim is decided here by what the fetch did and not by how long the
    call took. A fetch that answered carries its own exit status and a fetch
    killed at the bound carries none, so the outcome tells the two apart with
    no clock in it -- and the descendant is then observed still running, which
    is what makes this a bound that followed the fetch rather than a subject
    that had nothing to outlive it.

    So this case runs under the shipped `FETCH_TIMEOUT_SECONDS` rather than
    substituting a short bound for it. That is the stall cases' own argument
    read in the other direction: there, a stub asked to sit far *longer* than
    the bound makes a return inside it a kill, and here a bound sitting far
    *above* a shell, a Python interpreter and a `setsid` makes exceeding it a
    fetch that genuinely hung rather than a machine that was busy.
    """
    marker = tmp_path / "the-descendant-that-escaped-is-still-running"
    script = escapes_into_its_own_session(tmp_path / "escaping", marker)

    outcome = story_coordinator._bounded_fetch(conftest.shell_argv(script))

    # It answered by its own exit status rather than being reported as a fetch
    # that never answered, which is what a wait on the output would have said.
    # `returncode` is the field a fetch killed at the bound does not carry, so
    # this number can only have come from the subject exiting.
    assert outcome.spawn_problem == ""
    assert outcome.returncode == ESCAPING_EXIT_CODE

    # And the descendant that escaped is running still, now that the call has
    # come back: it writes its marker a few seconds in and then sleeps far past
    # any bound here, so a marker observed after the return is a descendant the
    # fetch did not wait for.
    assert waited_for(marker, PATIENCE_SECONDS), \
        "the descendant never escaped, so the outcome above outlived nothing"


@conftest.skipped_on_windows(
    "tests/test_branch_base.py"
    "::test_that_same_descendant_waited_on_through_the_output_does_time_out")
def test_that_same_subject_waited_on_through_its_output_does_time_out(
    tmp_path,
):
    """The control for the case above: the identical subject, waited on through
    its *output* under the short bound, where the wait expires.

    Without it the assertion above would hold just as happily of a helper that
    waited on the output, and would be saying nothing about which event the
    bound is placed on.

    Its soundness does not depend on how fast this machine is. The escaped
    descendant holds the inherited pipes for `LONGER_THAN_ANY_BOUND` -- far
    above the bound this wait is given -- so end of file cannot arrive inside
    that bound however the machine is loaded. A loaded machine holds those
    descriptors open for longer, which makes the expiry more certain rather
    than less.

    `Popen` and `communicate` rather than `subprocess.run(..., timeout=)`, so
    what is being waited on is stated at the call site rather than resting on
    what `run` does internally once a wait expires.
    """
    marker = tmp_path / "the-descendant-that-escaped-is-still-running"
    script = escapes_into_its_own_session(tmp_path / "escaping", marker)

    process = subprocess.Popen(conftest.shell_argv(script),
                               stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            process.communicate(timeout=STALL_BOUND_SECONDS)
    finally:
        # The shell itself has long since exited; this reaps it so nothing is
        # left behind, and it cannot block for that reason.
        process.kill()
        process.wait()


#: A subject that starts a descendant holding its output and exits at once
#: with `ESCAPING_EXIT_CODE`, the descendant writing the marker named on its
#: command line a few seconds in and then holding the output far past any
#: bound. Python rather than a shell, and no new session, so both systems
#: run it: the descendant stays where it was started, and what it holds is
#: the output, which is what separates a wait on the fetch from a wait on
#: what the fetch started.
STARTS_A_DESCENDANT_AND_EXITS = (
    "import subprocess, sys\n"
    "subprocess.Popen([sys.executable, '-c', "
    "'import sys, time; time.sleep(' + sys.argv[2] + '); '"
    "'open(sys.argv[1], \"w\").write(\"held\"); '"
    "'time.sleep(' + sys.argv[3] + ')', sys.argv[1]])\n"
    "sys.exit(int(sys.argv[4]))\n")


def a_subject_whose_descendant_holds_its_output(marker: Path) -> list[str]:
    return [sys.executable, "-c", STARTS_A_DESCENDANT_AND_EXITS, str(marker),
            str(CHILD_SLEEP_SECONDS), str(LONGER_THAN_ANY_BOUND),
            str(ESCAPING_EXIT_CODE)]


def test_a_descendant_still_holding_the_output_does_not_extend_the_bound(
    tmp_path,
):
    """The case of the escaped descendant, on every system: the fetch answers
    and something it started goes on holding the output it was given.

    Decided as that case decides it, by what the fetch did rather than by a
    clock: the outcome carries the subject's own exit status, which a fetch
    killed at the bound does not, and the descendant is then observed still
    running. Run under the shipped bound for that case's reason.
    """
    marker = tmp_path / "the-descendant-is-still-running"

    outcome = story_coordinator._bounded_fetch(
        a_subject_whose_descendant_holds_its_output(marker))

    assert outcome.spawn_problem == ""
    assert outcome.returncode == ESCAPING_EXIT_CODE
    assert waited_for(marker, PATIENCE_SECONDS), \
        "the descendant never ran, so the outcome above outlived nothing"


def test_that_same_descendant_waited_on_through_the_output_does_time_out(
    tmp_path,
):
    """The control for the case above, as the escaped case's control is for
    it: the identical subject waited on through its output under the short
    bound, where the wait expires, because the descendant holds the pipes for
    far longer than that bound however loaded the machine is."""
    marker = tmp_path / "the-descendant-is-still-running"
    process = subprocess.Popen(a_subject_whose_descendant_holds_its_output(marker),
                               stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            process.communicate(timeout=STALL_BOUND_SECONDS)
    finally:
        process.kill()
        process.wait()


def test_what_a_failing_remote_said_still_reaches_the_reported_sentence(
    stale_tracking, tmp_path, monkeypatch,
):
    """A fetch that exits non-zero is reported exactly as it was before this
    story, and that is not free.

    Bounding the fetch moved its output off pipes and onto the anonymous
    temporary files the one bounded run keeps it in -- a wait on the pipes is
    a wait for the fetch's *descendants* to let go of them, which
    is a different event from the fetch answering. So what a remote said now
    reaches the sentence by a route nothing else here exercises, and a break in
    it would show up only as a detail that quietly stopped naming the remote's
    own words.

    The control is the same failure with nothing said, where the detail falls
    back to naming the exit code: the message found above is the remote's words
    rather than a sentence that would have read the same whatever git wrote.
    """
    said = "fatal-the-remote-declined-this-one"

    with monkeypatch.context() as failing:
        on_path(failing, git_that(tmp_path / "failing-with-a-message",
                                  fails_saying(said)))
        reason = story_coordinator.refresh_base(stale_tracking, DEFAULT_BRANCH)

    assert REFRESH_FAILED in reason
    assert "\n" not in reason, "one line, printed at an entry point"
    assert said in reason, reason
    assert f"exited {FETCH_EXIT_CODE}" not in reason, reason

    with monkeypatch.context() as silent:
        on_path(silent, git_that(tmp_path / "failing-without-a-message",
                                 fails_silently()))
        fallback = story_coordinator.refresh_base(
            stale_tracking, DEFAULT_BRANCH)

    assert REFRESH_FAILED in fallback
    assert f"exited {FETCH_EXIT_CODE}" in fallback, fallback
    assert said not in fallback

    # Neither attempt refreshed anything and neither refused anything, which is
    # what a failed fetch answered before this story and answers now.
    assert story_coordinator.base_problems(
        stale_tracking, DEFAULT_BRANCH, False) == []


def only_on_the_remote(root: Path, branch: str = STORY_BRANCH) -> None:
    """Put the story branch on the remote and take it out of this clone.

    Which is the state `fetch_story_branch` exists for: a plan is pushed from
    the worktree it was written in, that worktree is removed when its run offer
    is declined, and the artifact is then on its branch on the remote and in no
    tree here.
    """
    git(root, "checkout", "-q", "-b", branch)
    git(root, "commit", "-q", "--allow-empty", "-m", "the story's plan")
    git(root, "push", "-q", "origin", branch)
    git(root, "checkout", "-q", DEFAULT_BRANCH)
    git(root, "branch", "-q", "-D", branch)
    assert not story_coordinator.branch_exists(root, branch)


def test_a_stalled_fetch_of_a_story_branch_leaves_it_a_branch_this_clone_lacks(
    based, tmp_path, monkeypatch,
):
    """The module's other fetch, bounded by the same constant and answering
    what it already answered for a fetch that failed.

    One attribute is patched and this fetch obeys it too, which is what says
    there is no second spelling of the bound: a fetch bounded somewhere else
    would have sat for the stub's own far longer sleep.

    The control is the same clone, the same branch and the same call with git
    answering, where the branch is fetched and `resolved` is True -- so the
    False below is the stall rather than a branch that was never there to get.

    Since story-146 the call answers with an object carrying `resolved` rather
    than with the bare bool, so the assertion this test has always made is made
    of that field. It is the same assertion: a stalled fetch does not report the
    branch as fetched.
    """
    only_on_the_remote(based)

    config = config_of(based)
    with monkeypatch.context() as stalled:
        on_path(stalled, git_that(tmp_path / "stalling-story-branch",
                                  never_answers()))
        stalled.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                        STALL_BOUND_SECONDS)

        started = time.monotonic()
        fetched = story_coordinator.fetch_story_branch(
            based, config, STORY_BRANCH)
        elapsed = time.monotonic() - started

    assert fetched.resolved is False
    assert elapsed < KILL_CEILING_SECONDS, elapsed
    assert elapsed < LONGER_THAN_ANY_BOUND
    assert not story_coordinator.branch_exists(based, STORY_BRANCH)

    # The control.
    answered = story_coordinator.fetch_story_branch(based, config, STORY_BRANCH)
    assert answered.resolved is True
    assert story_coordinator.branch_exists(based, STORY_BRANCH)


# --------------------------------------------------------------------------
# Why this clone could not ask
#
# `fetch_story_branch` answers whether the branch resolves *and* why it could
# not ask. There are four ways it cannot ask -- a spawn the platform refused,
# an expiry at the bound, a non-zero exit, and no remote configured at all --
# and every one of them used to come back as the same silence, which is what
# let the caller state something about the remote that nothing had established.
#
# Each is driven below against one clone, so the differences between the four
# sentences are the differences between the four failures and not between four
# repositories. The fetch that works is driven last on the same clone and is
# the control for every emptiness asserted here.
# --------------------------------------------------------------------------


#: What the platform says when it will not spawn the story branch's fetch.
#: Named so the sentence can be asserted to carry the platform's own words
#: rather than a wording of the coordinator's.
SPAWN_REFUSED = "no such executable to run the story fetch with"

#: What the remote says when it answers with an error. Named for the same
#: reason, and deliberately unlike anything the coordinator would compose.
REMOTE_DECLINED = "fatal-the-remote-declined-this-branch"


def will_not_spawn_the_fetch(patch) -> None:
    """Make every spawn under the prompting prefix raise, as a platform with
    nothing to run that prefix with does.

    Patched at `Popen` rather than at `run` because since story-145 the fetch
    is spawned there so it can be bounded, and guarded on the prefix so that
    every other git these repositories need goes on working.
    """
    real = subprocess.Popen

    def refusing(command, *args, **kwargs):
        if prompting_disabled(kwargs.get("env")):
            raise OSError(SPAWN_REFUSED)
        return real(command, *args, **kwargs)

    patch.setattr(story_coordinator.subprocess, "Popen", refusing)


#: The keys the fixture below answers under. Named here so each test says which
#: way of not asking it is about, and so a way that stopped being driven would
#: show up as a missing key rather than as an assertion nobody made.
REFUSED_SPAWN = "a spawn the platform refused"
EXPIRY = "a fetch killed at the bound"
NON_ZERO = "a fetch that exited non-zero"
NO_REMOTE = "no remote configured at all"
THE_FETCH_THAT_WORKED = "a fetch that succeeded"


@pytest.fixture
def what_the_story_fetch_answered(based, tmp_path, monkeypatch) -> dict:
    """One clone, each way of not being able to ask, then the fetch that works.

    The order is what makes one clone enough: none of the four failures brings
    the branch in, so each is asked of a clone still lacking it, and the fetch
    that succeeds is asked last. The branch it brought in is then deleted and
    the remote removed, which is the no-remote case -- the same clone, with the
    one thing that case is about taken away.
    """
    only_on_the_remote(based)
    config = config_of(based)

    def fetch():
        return story_coordinator.fetch_story_branch(based, config, STORY_BRANCH)

    answers = {}
    with monkeypatch.context() as refused:
        will_not_spawn_the_fetch(refused)
        answers[REFUSED_SPAWN] = fetch()
    with monkeypatch.context() as stalled:
        on_path(stalled, git_that(tmp_path / "stalling-story-reason",
                                  never_answers()))
        stalled.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                        STALL_BOUND_SECONDS)
        answers[EXPIRY] = fetch()
    with monkeypatch.context() as failing:
        on_path(failing, git_that(tmp_path / "failing-story-reason",
                                  fails_saying(REMOTE_DECLINED)))
        answers[NON_ZERO] = fetch()

    answers[THE_FETCH_THAT_WORKED] = fetch()
    assert story_coordinator.branch_exists(based, STORY_BRANCH), \
        "the control never fetched anything, so the failures above prove nothing"

    git(based, "branch", "-q", "-D", STORY_BRANCH)
    git(based, "remote", "remove", "origin")
    answers[NO_REMOTE] = fetch()
    return answers


def test_every_way_the_story_fetch_could_not_ask_answers_its_own_reason(
    what_the_story_fetch_answered,
):
    """Four failures, four sentences, none of them shared -- and the fetch that
    worked answering with none.

    The emptiness is the claim this story turns on, so it is asserted as an
    equality against the four sentences beside it: a `problem` that were always
    empty would satisfy the control alone, and a `problem` that were always
    filled would satisfy the four alone.

    Distinctness is asserted over the set rather than pair by pair, because
    what a caller needs is that the sentence it prints tells the developer
    which of the four happened -- two failures sharing a sentence would leave
    the developer where the single silence left them.
    """
    answers = dict(what_the_story_fetch_answered)
    worked = answers.pop(THE_FETCH_THAT_WORKED)

    assert worked.resolved is True
    assert worked.problem == ""

    for way, answer in answers.items():
        assert answer.resolved is False, way
        assert answer.problem != "", way
        # One line, because a caller prints it inside a sentence at an entry
        # point, exactly as the refresh's reason is printed.
        assert "\n" not in answer.problem, way

    reasons = [answer.problem for answer in answers.values()]
    assert len(set(reasons)) == len(reasons), reasons


def test_each_reason_names_the_thing_that_made_that_way_of_not_asking_itself(
    what_the_story_fetch_answered,
):
    """Distinctness alone would be satisfied by four sentences that differed and
    said nothing, so each is held to naming what a developer would act on: what
    the platform said, the bound the fetch was killed at, what git wrote, and
    the branch there is no remote to ask for.

    The control for each is the other three: `SPAWN_REFUSED` appears in the
    refused spawn's sentence and in no other, which is what makes the first
    assertion about that sentence rather than about a fragment every reason
    carries.
    """
    answers = what_the_story_fetch_answered

    assert SPAWN_REFUSED in answers[REFUSED_SPAWN].problem
    assert str(STALL_BOUND_SECONDS) in answers[EXPIRY].problem, \
        answers[EXPIRY].problem
    assert REMOTE_DECLINED in answers[NON_ZERO].problem
    assert "no remote" in answers[NO_REMOTE].problem, answers[NO_REMOTE].problem
    assert STORY_BRANCH in answers[NO_REMOTE].problem

    elsewhere = {SPAWN_REFUSED: REFUSED_SPAWN,
                 str(STALL_BOUND_SECONDS): EXPIRY,
                 REMOTE_DECLINED: NON_ZERO,
                 "no remote": NO_REMOTE}
    for fragment, its_own in elsewhere.items():
        for way, answer in answers.items():
            if way in (its_own, THE_FETCH_THAT_WORKED):
                continue
            assert fragment not in answer.problem, (fragment, way)


def detail_of(sentence: str) -> str:
    """The parenthesised detail a could-not-fetch sentence carries.

    Both fetches report in the same shape -- what could not be done, from which
    remote, and the detail in parentheses -- so reading the parentheses is how
    the two sentences are compared on the one part that has to agree.
    """
    assert "(" in sentence and ")" in sentence, sentence
    return sentence.split("(", 1)[1].rsplit(")", 1)[0]


@pytest.mark.parametrize("failure", [REFUSED_SPAWN, EXPIRY, NON_ZERO],
                         ids=["refused-spawn", "expiry", "non-zero"])
def test_the_two_fetches_word_the_same_outcome_the_same_way(
    based, tmp_path, monkeypatch, failure,
):
    """The module spawns two fetches against the same remote, and a developer
    who saw one of them fail and then the other must not be told the same thing
    twice in two different sentences.

    So each outcome is driven through both and their details compared, rather
    than each being compared against a wording written down here: a wording
    written down here would be a third copy, and the defect this guards against
    is a second.

    The no-remote case is not among these. There was no fetch, so there is no
    `_RemoteOutcome` to word, and the refresh answers a repository with no
    remote with silence rather than with a sentence.
    """
    only_on_the_remote(based)
    config = config_of(based)

    stub = tmp_path / "shared-wording"
    with monkeypatch.context() as patch:
        if failure == REFUSED_SPAWN:
            will_not_spawn_the_fetch(patch)
        elif failure == EXPIRY:
            on_path(patch, git_that(stub, never_answers()))
            patch.setattr(story_coordinator, "FETCH_TIMEOUT_SECONDS",
                          STALL_BOUND_SECONDS)
        else:
            on_path(patch, git_that(stub, fails_saying(REMOTE_DECLINED)))
        refresh = story_coordinator.refresh_base(based, DEFAULT_BRANCH)
        story = story_coordinator.fetch_story_branch(
            based, config, STORY_BRANCH)

    assert refresh != "", "the refresh reported nothing, so there is no wording"
    assert story.problem != ""
    assert detail_of(story.problem) == detail_of(refresh)

    # And the two sentences are not simply the same sentence: they say what
    # could not be done, and the two acts differ.
    assert story.problem != refresh
    assert STORY_BRANCH in story.problem and STORY_BRANCH not in refresh


def test_a_story_fetch_that_said_nothing_falls_back_to_naming_its_exit_status(
    based, tmp_path, monkeypatch,
):
    """The control for the reason carrying what git wrote: the same failure with
    nothing written names the exit code instead.

    Without it, `REMOTE_DECLINED in problem` would hold just as well for a
    sentence that pasted the whole of git's output in whatever the fetch did,
    and nothing would say the words came from git rather than from the
    coordinator.
    """
    only_on_the_remote(based)
    config = config_of(based)

    with monkeypatch.context() as silent:
        on_path(silent, git_that(tmp_path / "silent-story-failure",
                                 fails_silently()))
        answer = story_coordinator.fetch_story_branch(
            based, config, STORY_BRANCH)

    assert answer.resolved is False
    assert f"exited {FETCH_EXIT_CODE}" in answer.problem, answer.problem
    assert REMOTE_DECLINED not in answer.problem


def test_the_story_fetch_runs_with_gits_terminal_prompting_disabled(
    based, monkeypatch,
):
    """A checkout with no credentials must report a reason rather than block on
    a password prompt whose output is redirected to a file the developer never
    sees, and `GIT_TERMINAL_PROMPT=0` is the only thing git reads for that.

    The sibling assertion for the refresh's fetch is
    `test_the_fetch_runs_with_gits_terminal_prompting_disabled` above; the
    prefix is read from the module rather than spelled here, so the two are
    held to the same tuple rather than to two spellings of one.

    The control is the assertion that a fetch was spawned at all: an empty list
    of fetches would satisfy a prefix check vacuously.
    """
    only_on_the_remote(based)
    spawned = []
    real = subprocess.Popen

    def watched(command, *args, **kwargs):
        spawned.append((list(command), kwargs.get("env")))
        return real(command, *args, **kwargs)

    monkeypatch.setattr(story_coordinator.subprocess, "Popen", watched)
    answer = story_coordinator.fetch_story_branch(
        based, config_of(based), STORY_BRANCH)
    assert answer.resolved is True

    fetches = [(command, env) for command, env in spawned if "fetch" in command]
    assert fetches != [], spawned
    for fetch, environment in fetches:
        assert prompting_disabled(environment), fetch


def test_a_clone_that_already_holds_the_story_branch_spawns_no_fetch(
    based, monkeypatch,
):
    """Reporting a reason put no network call in front of a clone that needed
    none: the branch resolves here, so nothing is asked and there is nothing to
    say about why it could not be.

    The control is the same clone and the same reader the moment that branch is
    taken away, where a fetch of it is spawned -- so the empty list is the
    branch being present rather than a recorder that sees no fetches.
    """
    only_on_the_remote(based)
    config = config_of(based)
    git(based, "branch", STORY_BRANCH)
    assert story_coordinator.branch_exists(based, STORY_BRANCH)

    def fetches_of_the_branch(patch) -> list[list[str]]:
        seen: list[list[str]] = []
        real = subprocess.Popen

        def watched(command, *args, **kwargs):
            argv = list(command) if isinstance(command, (list, tuple)) else []
            if f"{STORY_BRANCH}:{STORY_BRANCH}" in argv:
                seen.append(argv)
            return real(command, *args, **kwargs)

        patch.setattr(story_coordinator.subprocess, "Popen", watched)
        return seen

    with monkeypatch.context() as watching:
        spawned = fetches_of_the_branch(watching)
        answer = story_coordinator.fetch_story_branch(
            based, config, STORY_BRANCH)

    assert answer.resolved is True
    assert answer.problem == ""
    assert spawned == []

    # The control.
    git(based, "branch", "-q", "-D", STORY_BRANCH)
    with monkeypatch.context() as watching:
        also_spawned = fetches_of_the_branch(watching)
        story_coordinator.fetch_story_branch(based, config, STORY_BRANCH)
    assert also_spawned != []


# --------------------------------------------------------------------------
# A story branch here that carries no artifact
#
# Where the story branch already resolves in this clone no fetch is made, so
# the remote is not asked, and the fetch says so. A run that then finds no
# artifact on that branch may say only what this clone holds: the sentence a
# run prints where the remote was asked and answered without the branch would
# speak for a remote nobody asked.
# --------------------------------------------------------------------------


def take_the_story_out_of_the_tree(root: Path) -> str:
    """Commit the removal of `root`'s story artifact, and give back its path
    relative to `root` as a run names it.

    Which is the tree a clone that did not plan the story holds: the artifact
    was written and committed somewhere else.
    """
    artifact = root / ".harness" / "stories" / f"{STORY_ID}.yaml"
    assert artifact.is_file(), artifact
    artifact.unlink()
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "the story was planned somewhere else")
    return artifact.relative_to(root).as_posix()


def refused_run(target_root: Path, patch, capsys) -> tuple[int, str, list]:
    """Drive `run_story` while `patch` holds, recording the fetches it starts;
    its status, what it wrote to stderr, and those fetches."""
    capsys.readouterr()
    started = fetches_spawned(patch)
    code, _ = run(target_root)
    return code, capsys.readouterr().err, started


def test_a_branch_here_without_its_artifact_is_refused_for_what_this_clone_holds(
    make_based, tmp_path, monkeypatch, capsys,
):
    """The story branch resolves here and carries no artifact, so no fetch is
    made and the refusal says what this clone holds and that the remote was not
    asked -- and neither speaks for the remote nor sends the developer back to
    plan the story.

    The two absences are controlled by the refusal a run gives where the remote
    *was* asked and answered without the branch, printed by the same function
    for the same story id on a repository differing in that alone: the claim
    about the remote and the direction to plan again are both found there, and
    the clauses asserted absent here are taken from that sentence rather than
    spelled here. The fetch the same reader records there is the control for
    the fetch not started here.
    """
    here = make_based("a-branch-here-without-its-artifact")
    relative = take_the_story_out_of_the_tree(here)
    git(here, "branch", STORY_BRANCH)

    answer = story_coordinator.fetch_story_branch(
        here, config_of(here), STORY_BRANCH)
    assert answer.resolved is True
    assert answer.fetched is False
    assert answer.problem == ""

    with monkeypatch.context() as watching:
        code, printed, started = refused_run(here, watching, capsys)

    assert code == 1
    assert started == []
    assert str(here / relative) in printed
    assert STORY_BRANCH in printed
    assert relative in printed
    assert "in this clone" in printed, printed
    assert "was not asked" in printed, printed

    # The control: the remote asked, answering without the branch.
    asked = make_based("the-remote-asked-and-answered")
    take_the_story_out_of_the_tree(asked)
    with monkeypatch.context() as answering:
        on_path(answering, git_that(tmp_path / "answering-without-the-branch",
                                    answers_at_once()))
        fetched = story_coordinator.fetch_story_branch(
            asked, config_of(asked), STORY_BRANCH)
        assert fetched.fetched is True
        assert fetched.resolved is False and fetched.problem == ""
        code, ordinary, also_started = refused_run(asked, answering, capsys)

    assert code == 1
    assert also_started != []
    assert ", and " in ordinary, ordinary
    claim = ordinary.split(", and ", 1)[1].strip()
    direction = ordinary.strip().rsplit(". ", 1)[1]
    assert "on the remote" in claim and direction in claim, ordinary

    assert claim not in printed, printed
    assert direction not in printed, printed
    assert "on the remote" not in printed, printed
    assert "was not asked" not in ordinary, ordinary


# --------------------------------------------------------------------------
# Remotes git could not list
#
# `git_remote.resolve` answers "this repository has no remote" and "git could
# not list its remotes" alike, with nothing. Every reader that acts on there
# being no remote tells the second from the first, and says it as what it is,
# carrying what git said. Each is driven below with a `git` whose listing of
# the remotes fails, beside the same repository once git lists them, and once
# it lists none.
#
# `resolve` asks the branch's own tracking setting before it lists the
# remotes, so the branch each reader asks about tracks nothing here: a base
# whose upstream is unset, or a story branch pushed without one.
# --------------------------------------------------------------------------


#: What git says when it cannot list the remotes. Deliberately unlike anything
#: the harness would compose, so finding it in a sentence says git's own words
#: reached it.
REMOTES_UNLISTED = "fatal-git-could-not-read-the-remotes-it-keeps"


def cannot_list_the_remotes(patch, directory: Path) -> None:
    """Make `git remote`, the listing of the remotes, fail saying
    `REMOTES_UNLISTED` while `patch` holds, and every other git command answer
    truthfully -- `git config branch.<name>.remote` and `git ls-remote` among
    them, which name the subcommand as no argument of their own."""
    on_path(patch, git_that(directory, fails_saying(REMOTES_UNLISTED),
                            act="remote"))


def tracking_nothing(root: Path, branch: str = DEFAULT_BRANCH) -> Path:
    """`root` with `branch`'s upstream unset, so which remote answers for it is
    asked of the listing of the remotes."""
    git(root, "branch", "--unset-upstream", branch)
    assert git_remote.resolve(root, branch) == "origin"
    return root


def test_a_refresh_whose_remotes_git_could_not_list_says_so(
    make_based, tmp_path, monkeypatch,
):
    """Reported as a refresh that could not be made, carrying what git said,
    rather than as a base with nothing to refresh.

    The controls are the same repository once git lists its remotes, where the
    refresh is made, and once it lists none, where there is nothing to refresh
    -- so the sentence is the listing's failure and not a repository with no
    remote, which still answers nothing.
    """
    root = tracking_nothing(make_based("remotes-unlisted-refresh"))

    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted-refresh")
        reason = story_coordinator.refresh_base(root, DEFAULT_BRANCH)

    assert REFRESH_FAILED in reason, reason
    assert REMOTES_UNLISTED in reason, reason
    assert DEFAULT_BRANCH in reason
    assert "\n" not in reason, "one line, printed at an entry point"

    assert story_coordinator.refresh_base(root, DEFAULT_BRANCH) == ""
    git(root, "remote", "remove", "origin")
    assert story_coordinator.refresh_base(root, DEFAULT_BRANCH) == ""


def test_a_story_fetch_whose_remotes_git_could_not_list_says_so_and_not_that_there_are_none(
    based, tmp_path, monkeypatch,
):
    """No fetch is made, and the reason carries what git said rather than the
    sentence a clone with no remote configured is given.

    The controls are the same clone once git lists its remotes, where the
    branch is fetched, and once it lists none, where the no-remote sentence is
    given -- and the absence of that sentence here is held against it.
    """
    only_on_the_remote(based)
    tracking_nothing(based)
    config = config_of(based)

    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted-story-fetch")
        answer = story_coordinator.fetch_story_branch(based, config, STORY_BRANCH)

    assert answer.resolved is False
    assert answer.fetched is False
    assert REMOTES_UNLISTED in answer.problem, answer.problem
    assert STORY_BRANCH in answer.problem
    assert "\n" not in answer.problem

    listed = story_coordinator.fetch_story_branch(based, config, STORY_BRANCH)
    assert listed.resolved is True and listed.fetched is True
    assert listed.problem == ""

    git(based, "branch", "-q", "-D", STORY_BRANCH)
    git(based, "remote", "remove", "origin")
    none = story_coordinator.fetch_story_branch(based, config, STORY_BRANCH)
    assert "no remote" in none.problem, none.problem
    assert REMOTES_UNLISTED not in none.problem

    assert "no remote" not in answer.problem, answer.problem


def test_a_re_run_s_look_at_the_remote_says_git_could_not_list_the_remotes(
    based, tmp_path, monkeypatch, capsys,
):
    """Beneath a re-run refusal, a clone whose remotes git could not list is
    told so, carrying what git said, rather than passed over as a clone with
    no remote. The control is the same clone once git lists none, where the
    same report says nothing."""
    git(based, "branch", STORY_BRANCH)

    capsys.readouterr()
    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted-report")
        story_coordinator._report_branch_on_remote(based, STORY_BRANCH)
    said = capsys.readouterr().err

    assert REMOTES_UNLISTED in said, said
    assert STORY_BRANCH in said

    git(based, "remote", "remove", "origin")
    story_coordinator._report_branch_on_remote(based, STORY_BRANCH)
    assert capsys.readouterr().err == ""


def test_the_reservation_check_refuses_remotes_git_could_not_list_as_unreachable(
    based, tmp_path, monkeypatch,
):
    """The check l5-plan's reservation and l5-run's approval refuse an
    unreachable remote by: a remote list git could not read resolves no
    remote, and is answered with what git said rather than as a repository
    with no remote to reserve against.

    The controls are the same clone once git lists its remote, which is
    reachable, and once it lists none, which plans on a local claim -- both
    answered with nothing.
    """
    tracking_nothing(based)

    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted-reservation")
        remote = git_remote.resolve(based)
        unreachable = story_ids.remote_unreachable(based, remote)

    assert remote == ""
    assert REMOTES_UNLISTED in unreachable, unreachable

    assert story_ids.remote_unreachable(based, git_remote.resolve(based)) == ""
    git(based, "remote", "remove", "origin")
    assert git_remote.resolve(based) == ""
    assert story_ids.remote_unreachable(based, "") == ""


def configured_keys() -> list[str]:
    """Every key the harness's configuration surface admits.

    Asked of `harness_config.declared_config_keys`, which is the whole of that
    surface rather than a sample of it: since story-043 a loaded config
    carrying a key the schema does not declare refuses the run, so a bound
    that were configurable would have to be declared there to be readable at
    all. Asked through the module's own reader rather than by resolving the
    schema out of this repository, so this module reads no live harness
    artifact to make the claim.
    """
    return list(harness_config.declared_config_keys())


def test_one_positive_constant_bounds_the_fetches_and_no_key_configures_it():
    """The bound is a real duration in harness source and nowhere else.

    Zero would be no bound at all, which is the failure a bound exists to
    prevent, so a positive number is part of the claim rather than a detail.

    The absence of a key is controlled by the same reader over the same
    surface, which finds the bounds that *are* configured: an empty list here
    is the fetch bound not being configurable rather than a reader that sees
    no configuration at all.
    """
    assert isinstance(story_coordinator.FETCH_TIMEOUT_SECONDS, (int, float))
    assert story_coordinator.FETCH_TIMEOUT_SECONDS > 0

    keys = configured_keys()
    assert [key for key in keys if "fetch" in key] == []
    assert {"sync_timeout_seconds", "filed_query_timeout_seconds"} <= set(keys)


def test_base_problems_keeps_its_signature_and_decides_nothing_new(based):
    """The refresh changes what the second leg reads, never what the check
    decides, so the check the rest of this module asserts against is the one it
    was asserted against before: same parameters, in the same order."""
    import inspect

    assert list(inspect.signature(
        story_coordinator.base_problems).parameters) \
        == ["target_root", "base", "declared", "from_head"]
    assert story_coordinator.base_problems(based, DEFAULT_BRANCH, False) == []


# --------------------------------------------------------------------------
# Both at once: which of the two is reported
# --------------------------------------------------------------------------


def test_when_both_conditions_hold_only_the_not_on_base_message_is_printed(
    make_based, capsys,
):
    """The absence asserted is the absence of the drift sentence, and its
    control is the same drift on the same repository with HEAD on the base,
    where that sentence is exactly what is printed."""
    control = make_based("both-control")
    base_ahead(control)
    drift = story_coordinator.base_problems(control, "main", False)
    assert len(drift) == 1 and "ahead" in drift[0]

    subject = make_based("both-subject")
    base_ahead(subject)
    elsewhere(subject)

    problems = story_coordinator.base_problems(subject, "main", False)
    assert len(problems) == 1
    assert ELSEWHERE in problems[0], "the not-on-base leg is what was reported"
    assert drift[0] not in problems, "the drift leg was reported as well"

    # Driven, where the precedence no longer arises: a run cuts from the base
    # by name and does not ask the HEAD leg at all, so the sentence it prints
    # for a repository in this state is the drift one — the leg that is asked
    # wherever a branch is cut.
    capsys.readouterr()
    code, _ = run(subject)
    err = capsys.readouterr().err
    assert code == 1
    assert ELSEWHERE not in err
    assert drift[0] in err

    # The control, run the same way: the drift sentence does reach stderr when
    # it is the leg that has something to say.
    capsys.readouterr()
    assert run(control)[0] == 1
    assert drift[0] in capsys.readouterr().err


# --------------------------------------------------------------------------
# --base: a deliberate departure, not a bypass
# --------------------------------------------------------------------------


def other_branch(root: Path, name: str = "story/story-000") -> str:
    """A branch standing in for another story's branch, with work of its own."""
    git(root, "checkout", "-q", "-b", name)
    write(root / "src" / "from_the_other_branch.py", "value = 1\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "work on another story's branch")
    tip = git(root, "rev-parse", "HEAD").stdout.strip()
    git(root, "checkout", "-q", DEFAULT_BRANCH)
    return tip


def test_a_declared_base_is_what_the_new_branch_is_cut_from(based):
    tip = other_branch(based)
    code, _ = run(based, base="story/story-000")
    assert code == 0
    assert STORY_BRANCH in branches(based)
    assert git(based, "merge-base", "--is-ancestor", tip, STORY_BRANCH,
               check=False).returncode == 0
    # In the tree the run works in, which is where the branch is checked out.
    assert (conftest.run_root_for(based, STORY_ID) / "src"
            / "from_the_other_branch.py").is_file()


def test_without_the_flag_the_branch_is_not_cut_from_that_ref(based):
    """The control for the ancestry above: the same repository, same other
    branch, no flag — and the other branch's tip is not in the history."""
    tip = other_branch(based)
    assert run(based)[0] == 0
    assert git(based, "merge-base", "--is-ancestor", tip, STORY_BRANCH,
               check=False).returncode != 0
    assert not (conftest.run_root_for(based, STORY_ID) / "src"
                / "from_the_other_branch.py").exists()


def test_a_declared_base_suppresses_both_legs(based):
    """HEAD elsewhere and the named ref ahead of its remote: neither refuses.

    This is the case the flag exists for — a story branched from another
    story's branch, which by construction is not the base and by construction
    is not level with anything shared.
    """
    other_branch(based)
    base_ahead(based)
    elsewhere(based)
    assert story_coordinator.base_problems(based, "story/story-000", True) == []
    assert story_coordinator.base_problems(based, DEFAULT_BRANCH, True) == []
    # Undeclared, the same repository in the same state refuses.
    assert story_coordinator.base_problems(based, DEFAULT_BRANCH, False) != []

    code, runner = run(based, base="story/story-000")
    assert code == 0
    assert runner.calls != []


def test_a_declared_base_that_does_not_resolve_is_refused(based, capsys):
    capsys.readouterr()
    code, runner = run(based, base="no-such-branch")
    err = capsys.readouterr().err
    assert code == 1
    assert "no-such-branch" in err
    assert runner.calls == []
    assert not run_dir_of(based).exists()
    assert STORY_BRANCH not in branches(based)


def test_an_undeclared_base_that_does_not_resolve_says_nothing(make_based):
    """The harness guessed, and a guess that resolves to nothing establishes
    nothing. Its control is the declared case above, which does refuse."""
    root = make_based("unresolvable-base", branch=OTHER_DEFAULT, remote=False,
                      set_head=False)
    assert story_coordinator.resolve_base(root, config_of(root), None) == "main"
    assert git(root, "rev-parse", "--verify", "main",
               check=False).returncode != 0
    assert story_coordinator.base_problems(root, "main", False) == []
    assert story_coordinator.base_problems(root, "main", True) != []


# --------------------------------------------------------------------------
# The one-directional bias
# --------------------------------------------------------------------------


def test_a_repository_with_no_remote_produces_no_base_refusal(make_based):
    root = make_based("no-remote", remote=False)
    assert story_coordinator.base_problems(root, DEFAULT_BRANCH, False) == []
    assert run(root)[0] == 0


def test_a_base_with_no_remote_tracking_counterpart_produces_no_refusal(
    tmp_path, make_based,
):
    """A remote exists; the base has simply never been pushed to it."""
    root = make_based("no-counterpart")
    git(root, "checkout", "-q", "-b", OTHER_DEFAULT)
    write(root / ".harness" / "config.yaml", CONFIG + f"base_branch: {OTHER_DEFAULT}\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "declare a base nobody has pushed")

    assert story_coordinator.resolve_base(root, config_of(root), None) \
        == OTHER_DEFAULT
    assert git(root, "rev-parse", "--verify", f"refs/remotes/origin/{OTHER_DEFAULT}",
               check=False).returncode != 0
    assert story_coordinator.base_problems(root, OTHER_DEFAULT, False) == []
    assert run(root)[0] == 0


def test_that_same_base_refuses_once_it_has_a_counterpart_that_differs(
    tmp_path, make_based,
):
    """The control for the two absences above: give the base a counterpart and
    let them differ, and the same check reports it."""
    root = make_based("counterpart-control")
    git(root, "checkout", "-q", "-b", OTHER_DEFAULT)
    git(root, "push", "-q", "-u", "origin", OTHER_DEFAULT)
    assert story_coordinator.base_problems(root, OTHER_DEFAULT, False) == []
    git(root, "commit", "-q", "--allow-empty", "-m", "local, never pushed")
    problems = story_coordinator.base_problems(root, OTHER_DEFAULT, False)
    assert len(problems) == 1 and OTHER_DEFAULT in problems[0]


def test_a_root_that_is_not_a_repository_produces_no_base_refusal(tmp_path):
    plain = tmp_path / "not-a-repository"
    plain.mkdir()
    assert story_coordinator.base_problems(plain, "main", False) == []
    assert story_coordinator.base_problems(plain, "main", True) == []
    assert story_coordinator.branch_behind(plain, STORY_BRANCH, "main") is None


# --------------------------------------------------------------------------
# The check is creation-time: an existing story branch is reported, not refused
# --------------------------------------------------------------------------


def test_an_existing_story_branch_is_never_refused_whatever_the_base_is_doing(
    based,
):
    git(based, "branch", STORY_BRANCH)
    base_ahead(based)
    elsewhere(based)
    assert story_coordinator.base_problems(based, "main", False) != [], \
        "the base state here is one that would refuse a branch not yet created"

    code, runner = run(based)
    assert code == 0
    assert runner.calls != []


def test_the_same_base_state_refuses_when_that_branch_does_not_exist(based):
    """The control for the test above: one thing differs — whether the story
    branch already exists — and the identical base state refuses."""
    base_ahead(based)
    elsewhere(based)
    code, runner = run(based)
    assert code == 1
    assert runner.calls == []


def test_a_resume_of_an_escalated_run_is_not_refused_for_its_base(based):
    """After an escalation the run's tree is on the story branch, which is by
    construction not the base, so a guard that applied to a resume would refuse
    every one of them."""
    code, _ = run(based, verdicts=[FAIL_AT_ONCE])
    assert code == 2
    assert state_of(based)["status"] == "escalated"
    # The run's own tree since story-117, rather than the developer's checkout,
    # which the escalation left where it found it.
    tree = conftest.run_root_for(based, STORY_ID)
    assert head_branch(tree) == STORY_BRANCH

    # Something establishable has to have changed, or the resume is refused by
    # story-021's own guard rather than reaching the base question at all. Done
    # in that tree, because that is the tree the guard and the clean-tree
    # pre-flight both read.
    commit(tree, "the developer's own repair")
    base_ahead(based, DEFAULT_BRANCH)

    code, runner = run(based)
    assert code == 0, "the resume was refused"
    assert runner.calls != []


# --------------------------------------------------------------------------
# The stale-base note
# --------------------------------------------------------------------------


@pytest.fixture
def stale(based) -> Path:
    """A story branch that exists and predates two commits of the base."""
    git(based, "branch", STORY_BRANCH)
    for index in range(2):
        git(based, "commit", "-q", "--allow-empty", "-m", f"base moves {index}")
    git(based, "push", "-q", "origin", DEFAULT_BRANCH)
    return based


def test_branch_behind_counts_the_commits_of_the_base_the_branch_lacks(stale):
    assert story_coordinator.branch_behind(stale, STORY_BRANCH, DEFAULT_BRANCH) == 2


def test_a_run_on_a_stale_branch_notes_it_once_in_both_renderings(stale):
    code, runner = run(stale)
    assert code == 0
    assert runner.calls != [], "the run did not proceed"

    entries = notes(stale)
    assert len(entries) == 1
    message = entries[0]["message"]
    assert STORY_BRANCH in message
    assert DEFAULT_BRANCH in message
    assert "2" in message

    # One write, two renderings: the same message, once, in events.log.
    assert [line for line in events(stale) if line == message] == [message]


def test_a_branch_that_is_not_behind_gets_no_note(based):
    """The control for the note: the same reader over the same run whose
    branch is level with the base finds nothing, so the assertion above is
    about the note and not about the reader."""
    git(based, "branch", STORY_BRANCH)
    assert story_coordinator.branch_behind(based, STORY_BRANCH, DEFAULT_BRANCH) == 0
    assert run(based)[0] == 0
    assert notes(based) == []


def test_the_note_does_not_change_where_execution_goes(stale, make_based):
    """The stale branch runs the same stages, in the same order, as a run whose
    branch is not stale — the stages the workflow both runs execute declares,
    in its order."""
    code, stale_runner = run(stale)
    assert code == 0

    fresh = make_based("not-stale")
    git(fresh, "branch", STORY_BRANCH)
    fresh_code, fresh_runner = run(fresh)
    assert fresh_code == 0

    assert fresh_runner.calls, "the run whose branch is not stale ran no stage"
    assert stale_runner.calls == fresh_runner.calls
    assert stale_runner.calls == [
        stage["name"] for stage in conftest.shipped_workflow()["stages"]]
    assert notes(fresh) == []


# --------------------------------------------------------------------------
# l5-plan refuses before it commits
# --------------------------------------------------------------------------


@pytest.fixture
def planning(tmp_path: Path) -> Planning:
    """A planning repository on `main`, tracking a bare origin whose HEAD is
    published — the case a developer is normally in."""
    planning = make_planning(tmp_path)
    planning.remote = bare_remote(tmp_path, planning, upstream=True)
    planning.git("remote", "set-head", "origin", "main")
    return planning


#: The workflow these sessions render against, stated rather than left to a
#: fallback: since story-072 l5-plan reads no configured workflow key, and an
#: invocation with no terminal and no --workflow is refused before the session
#: starts. This module's subject is where the plan commit lands.
PLANNED_WORKFLOW = "story-workflow"


def run_plan(planning: Planning, *argv: str, **stub) -> subprocess.CompletedProcess:
    """Run l5-plan with a terminal for stdin and a declining reply in it.

    Since story-087 the script stamps the mandate only where stdin is a
    terminal, and an artifact carrying none is refused before it is committed.
    This module's subject is where a plan commit lands, so its sessions need to
    reach the commit at all.
    """
    return conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW, *argv],
        cwd=planning.root, env=planning.env(**stub),
        capture_output=True, text=True,
    )


PLANNED = ".harness/stories/story-900.yaml"


def planning_stub() -> str:
    return writes((PLANNED, artifact("story-900")))


@pytest.mark.parametrize("condition", ["base-drifted"])
def test_l5_plan_refuses_on_the_same_conditions_before_anything_is_created(
    planning: Planning, condition,
):
    """Since story-117 the refusal happens above the worktree and above the
    session, so nothing was created, nothing was invoked and nothing written.

    The HEAD-standing-on-the-base leg is no longer one of these conditions and
    is not silently dropped: l5-plan cuts its worktree from the base *by name*,
    so where the developer is standing is not a fact about the plan. The test
    below is that half, stated positively.
    """
    planning.git("commit", "-q", "--allow-empty", "-m", "local, never pushed")
    before_head = planning.head()
    before_refs = remote_refs(planning.remote)

    result = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert result.returncode == 1
    # The refusal, and then that it happened before anything at all.
    assert "base" in result.stderr
    assert planning.head() == before_head, "HEAD moved"
    assert remote_refs(planning.remote) == before_refs, "something was pushed"
    assert planning.status() == "", \
        "a refusal above the session was meant to write nothing"
    assert not planning.log.exists(), "the session was invoked"


def test_l5_plan_refuses_a_base_that_is_stale_only_in_its_tracking_ref(
    planning: Planning,
):
    """The other entry point over story-144's repository: a plan written in a
    checkout that has not fetched since the base moved is refused, where it
    used to be written against a tree the branch would never hold.

    The first assertion is the demonstration that the refusal is the refresh's
    doing: asked of this repository without one, the check has nothing to say.
    """
    move_the_remote_on(planning.git)
    assert story_coordinator.base_problems(planning.root, "main", False) == [], \
        "the check answered something without a refresh"

    before_head = planning.head()
    before_refs = remote_refs(planning.remote)

    result = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert result.returncode == 1
    assert "behind" in result.stderr
    assert planning.head() == before_head, "HEAD moved"
    assert remote_refs(planning.remote) == before_refs, "something was pushed"
    assert planning.status() == ""
    assert not planning.log.exists(), "the session was invoked"


def test_l5_plan_reports_a_refresh_it_could_not_make_and_plans_anyway(
    planning: Planning,
):
    """Reporting may not become the failure, at this entry point too.

    The fetch is made to fail by pointing the base's upstream at a branch the
    remote does not carry, which leaves the remote reachable for everything
    else the session does with it -- its claim and its push -- so what the
    assertions below see is a refresh that could not be made rather than a
    repository that stopped working. Its control is
    `test_the_same_session_on_the_base_commits_and_pushes`, where the same
    session over a base whose upstream is intact prints no such line.
    """
    planning.git("config", "branch.main.merge", "refs/heads/gone-from-the-remote")
    before_head = planning.head()

    result = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert result.returncode == 0, result.stderr + result.stdout
    assert REFRESH_FAILED in result.stdout
    assert planning.planned_head() != before_head, "the plan was not committed"


def test_l5_plan_no_longer_refuses_a_developer_standing_off_the_base(
    planning: Planning,
):
    """The leg story-117 dropped, asserted rather than left as an absence.

    Standing on another branch was a refusal while planning happened in the
    developer's own checkout. It cannot be one now: the worktree is cut from
    the base by name, so the plan lands on the base whatever the checkout is
    standing on — and the checkout is left standing there.
    """
    planning.git("checkout", "-q", "-b", ELSEWHERE)
    before_head = planning.head()

    result = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert result.returncode == 0, result.stderr + result.stdout
    assert planning.planned_head() != before_head
    assert planning.head() == before_head
    assert planning.git(
        "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == ELSEWHERE


def test_the_same_session_on_the_base_commits_and_pushes(planning: Planning):
    """The control for the refusal above: one thing differs about the
    repository, and the plan's branch moves, the remote's refs move, and the
    developer's working tree is clean of the artifact."""
    before_head = planning.head()
    before_refs = remote_refs(planning.remote)

    result = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert result.returncode == 0, result.stderr
    assert planning.planned_head() != before_head
    assert remote_refs(planning.remote) != before_refs
    assert PLANNED not in planning.status()
    # And a refresh that was made says nothing. Its control is
    # `test_l5_plan_reports_a_refresh_it_could_not_make_and_plans_anyway`,
    # where the same session over a base whose upstream is gone does print it.
    assert REFRESH_FAILED not in result.stdout


def test_l5_plan_takes_base_ahead_of_the_request_and_passes_the_rest_unchanged(
    planning: Planning,
):
    """The flag is consumed, the request reaches the session as it was, and
    neither leg refuses while HEAD is somewhere else entirely."""
    planning.git("checkout", "-q", "-b", ELSEWHERE)
    before_head = planning.head()

    result = run_plan(planning, "--base", "main", "add a thing",
                      L5_STUB_WRITE=planning_stub())

    assert result.returncode == 0, result.stderr + result.stdout
    # The request the session was handed is the words after the flag, joined,
    # and nothing else: neither the flag nor its value reaches it.
    session = planning.session()
    assert session["argv"][-1] == "Story request: add a thing"
    assert planning.planned_head() != before_head, "the artifact was not committed"


def test_l5_plan_still_refuses_a_declared_base_that_does_not_resolve(
    planning: Planning,
):
    before_head = planning.head()
    before_refs = remote_refs(planning.remote)
    result = run_plan(planning, "--base", "no-such-branch", "add a thing",
                      L5_STUB_WRITE=planning_stub())
    assert result.returncode == 1
    assert "no-such-branch" in result.stderr
    assert planning.head() == before_head
    assert remote_refs(planning.remote) == before_refs


def test_l5_plan_makes_no_refresh_of_a_base_the_developer_declared(
    planning: Planning,
):
    """The remote's base has moved on and this checkout has not heard, so a
    refresh would bring `origin/main` forward. Declared with `--base`, the base
    is not refreshed -- the leg of the check that reads the refreshed ref is
    not asked of a declared base -- so `origin/main` stays where the last fetch
    left it and the plan is written.

    The control is the test below: the same construction without the flag,
    where the refresh moves `origin/main` to the commit the remote moved to --
    so the ref standing still here is the declaration's doing rather than a
    refresh that could not have moved it.
    """
    moved = move_the_remote_on(planning.git)
    stood_at = planning.git("rev-parse", "origin/main").stdout.strip()
    assert stood_at != moved
    before_head = planning.head()

    result = run_plan(planning, "--base", "main", "add a thing",
                      L5_STUB_WRITE=planning_stub())

    assert result.returncode == 0, result.stderr + result.stdout
    assert planning.git("rev-parse", "origin/main").stdout.strip() == stood_at
    assert planning.planned_head() != before_head, "the plan was not committed"


def test_l5_plan_refreshes_that_same_base_when_it_is_not_declared(
    planning: Planning,
):
    """The control for the test above: the refresh brings `origin/main` to the
    commit the remote moved to, and the check that reads it then refuses."""
    moved = move_the_remote_on(planning.git)

    result = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert result.returncode == 1
    assert planning.git("rev-parse", "origin/main").stdout.strip() == moved
    assert "behind" in result.stderr


def test_l5_plan_says_nothing_of_a_refresh_it_did_not_make(planning: Planning):
    """The base's upstream names a branch the remote does not carry, so a
    refresh would fail and say so. Declared, no refresh is made, nothing is
    printed about one, and the plan is written.

    The control is `test_l5_plan_reports_a_refresh_it_could_not_make_and_plans_anyway`,
    the same construction without the flag, where the line is printed.
    """
    planning.git("config", "branch.main.merge", "refs/heads/gone-from-the-remote")
    before_head = planning.head()

    result = run_plan(planning, "--base", "main", "add a thing",
                      L5_STUB_WRITE=planning_stub())

    assert result.returncode == 0, result.stderr + result.stdout
    assert REFRESH_FAILED not in result.stdout + result.stderr
    assert planning.planned_head() != before_head, "the plan was not committed"


@conftest.skipped_on_windows(
    "tests/test_branch_base.py"
    "::test_the_reservation_check_refuses_remotes_git_could_not_list_as_unreachable",
    "tests/test_planning_runs_on_its_own_worktree.py"
    "::test_an_unreachable_remote_refuses_before_anything_is_created")
def test_l5_plan_refuses_a_remote_list_git_could_not_read_before_anything_is_created(
    tmp_path: Path, monkeypatch,
):
    """Refused as an unreachable remote is, naming what git said, above the
    worktree and the session -- rather than planned on the local claim a
    repository with no remote plans on.

    Driven with a `git` on PATH whose listing of the remotes fails, which the
    planning script finds as its own git on macOS and Linux; Windows starts no
    such stand-in for a child process, so there the check this refusal is made
    from, naming what git said, and l5-plan refusing an unreachable remote
    above everything it creates, are held by the tests the marker names
    together. The base tracks nothing, so
    which remote answers for it is asked of that listing.

    The control is the same repository the moment git lists its remotes again,
    where the same invocation plans, claims and pushes -- so the refusal, and
    the nothing it created, are the listing's failure.
    """
    planning = make_planning(tmp_path)
    planning.remote = bare_remote(tmp_path, planning)
    planning.git("remote", "set-head", "origin", "main")
    before_head = planning.head()
    before_refs = remote_refs(planning.remote)

    with monkeypatch.context() as unlisted:
        cannot_list_the_remotes(unlisted, tmp_path / "unlisted-l5-plan")
        refused = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert refused.returncode == 1, refused.stdout + refused.stderr
    assert REMOTES_UNLISTED in refused.stderr, refused.stderr
    assert "reserve" in refused.stderr, refused.stderr
    assert planning.head() == before_head, "HEAD moved"
    assert remote_refs(planning.remote) == before_refs, "something was claimed"
    assert planning.status() == ""
    assert not planning.log.exists(), "the session was invoked"

    # The control.
    planned = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())
    assert planned.returncode == 0, planned.stdout + planned.stderr
    assert REMOTES_UNLISTED not in planned.stdout + planned.stderr
    assert remote_refs(planning.remote) != before_refs


# --------------------------------------------------------------------------
# One function, two entry points
# --------------------------------------------------------------------------


def test_the_two_entry_points_print_the_same_condition_identically(
    based, planning: Planning,
):
    """Both real scripts, both over a base that has drifted from its remote,
    and their refusals compared as text: one function or the texts would not
    be equal.

    The condition is the drift rather than where HEAD is standing, because
    since story-117 both entry points cut from the base by name and neither
    asks the HEAD leg — so the leg they *do* both ask is what a comparison of
    one shared function can be made over.

    The control is built in — the two repositories are different repositories
    with different paths, so equality here is equality of a message derived
    from the branch names alone, which is what a shared derivation produces.
    """
    base_ahead(based)
    planning.git("commit", "-q", "--allow-empty", "-m", "local, never pushed")

    from_run = subprocess.run(
        [sys.executable, str(L5_RUN), "--story", STORY_ID],
        cwd=based, capture_output=True, text=True,
    )
    from_plan = run_plan(planning, "add a thing", L5_STUB_WRITE=planning_stub())

    assert from_run.returncode == 1
    assert from_plan.returncode == 1
    assert from_run.stderr.strip() != ""
    assert from_run.stderr == from_plan.stderr


def test_l5_run_forwards_the_base_and_decides_nothing_itself(monkeypatch):
    """The script parses and forwards; the resolution happens in one place.

    Since story-225 the script makes one call before the run, into the
    run-time approval of a plan planning left unapproved, and forwards the
    base to that call too. It is replaced here by a spy that lets the run go
    on, so this stays about the forwarding rather than about whatever the
    repository the test is run from holds; and when the approval says the run
    must not go on, the script exits with its status and starts no run.
    """
    from conftest import load_script

    script = load_script("l5-run", name="l5_run_base_under_test")
    seen: list[dict] = []
    approvals: list[dict] = []

    # `question` is story-259's addition to what l5-run hands run_story; the
    # spy accepts it so this test keeps asking what it asked.
    def spy(story_id, harness_root, target_root, runner=None, start_stage=None,
            base=None, question=None, requested_by=None):
        seen.append({"story_id": story_id, "start_stage": start_stage,
                     "base": base})
        return 0

    def approval_spy(story_id, harness_root, invoked_root, base=None,
                     stream=None):
        approvals.append({"story_id": story_id, "base": base})
        return script.plan_approval.Outcome(True)

    monkeypatch.setattr(script.story_coordinator, "run_story", spy)
    monkeypatch.setattr(script.plan_approval, "approve_waiting_plan",
                        approval_spy)

    for argv, expected in [
        (["--story", "story-001"], {"start_stage": None, "base": None}),
        (["--story", "story-001", "--base", "trunk"], {"start_stage": None, "base": "trunk"}),
        (["--base", "trunk", "--story", "story-001"], {"start_stage": None, "base": "trunk"}),
        (["--story", "story-001", "--stage", "tester", "--base", "trunk"],
         {"start_stage": "tester", "base": "trunk"}),
    ]:
        seen.clear()
        approvals.clear()
        monkeypatch.setattr(sys, "argv", ["l5-run", *argv])
        assert script.main() == 0
        assert seen == [{"story_id": "story-001", **expected}]
        assert approvals == [{"story_id": "story-001", "base": expected["base"]}]

    refusing = script.plan_approval.Outcome(False, 7)
    monkeypatch.setattr(script.plan_approval, "approve_waiting_plan",
                        lambda *args, **kwargs: refusing)
    seen.clear()
    monkeypatch.setattr(sys, "argv", ["l5-run", "--story", "story-001", "--base", "trunk"])
    assert script.main() == refusing.status
    assert seen == []


DERIVATION_MARKERS = ("symbolic-ref", "refs/remotes/origin/HEAD", "base_branch")


@pytest.mark.parametrize("relative", [
    "scripts/l5-run", "scripts/l5-plan", "orchestration/plan_commit.py",
])
def test_no_second_derivation_of_the_base_exists(relative):
    """The base is derived in exactly one place. Its control is the
    coordinator, read by the same scanner, where every marker is present."""
    text = (HARNESS_ROOT / relative).read_text(encoding="utf-8")
    for marker in DERIVATION_MARKERS:
        assert marker not in text, (relative, marker)

    coordinator = COORDINATOR_PATH.read_text(encoding="utf-8")
    for marker in DERIVATION_MARKERS:
        assert marker in coordinator, marker


# --------------------------------------------------------------------------
# Exactly one literal branch name in orchestration/
# --------------------------------------------------------------------------


BRANCH_NAMES = {"main", "master", "develop", "trunk", "mainline"}


def literal_branch_names(source: str) -> list[str]:
    """Every branch name written as a string literal in this source's *code*.

    Docstrings are excluded because a docstring naming the fallback is the
    documentation of it, not a second one; the control below plants its
    literal in code, so the exclusion cannot hide a real violation.
    """
    tree = ast.parse(source)
    docstrings = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list):
            for statement in body:
                if (isinstance(statement, ast.Expr)
                        and isinstance(statement.value, ast.Constant)
                        and isinstance(statement.value.value, str)):
                    docstrings.add(id(statement.value))
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in docstrings and node.value.strip() in BRANCH_NAMES]


def test_orchestration_holds_exactly_one_literal_branch_name():
    found = {
        path.relative_to(HARNESS_ROOT).as_posix(): literal_branch_names(
            path.read_text(encoding="utf-8"))
        for path in sorted((HARNESS_ROOT / "orchestration").glob("*.py"))
    }
    everything = [name for names in found.values() for name in names]
    assert everything == ["main"], found
    assert found[COORDINATOR_REL] == ["main"]

    # And it is resolve_base's, not somewhere else's. Read out of the same
    # working-tree text the count above is taken from: the claim is about where
    # the one literal lives *here*, and reading it at a past story's endpoint
    # made a present-tense claim depend on this repository's commit graph.
    assert literal_branch_names(
        function_source(COORDINATOR_PATH.read_text(encoding="utf-8"),
                        "resolve_base")
    ) == ["main"]


@pytest.mark.parametrize("planted", [
    'DEFAULT = "master"\n',
    'def _elsewhere():\n    return "develop"\n',
])
def test_that_same_scan_reports_a_second_literal_that_was_planted(planted):
    """The control for the count above: the same scanner over the same module
    with one more literal in its code."""
    source = COORDINATOR_PATH.read_text(encoding="utf-8")
    assert sorted(literal_branch_names(source + "\n\n" + planted)) \
        == sorted(["main", planted.rsplit('"', 2)[1]])


@pytest.mark.parametrize("planted", [
    '"""A docstring naming main, master and develop."""\n',
])
def test_the_same_scan_stays_silent_about_prose(planted):
    """The exclusion above is deliberate, so it is shown to be an exclusion of
    prose rather than of everything."""
    source = COORDINATOR_PATH.read_text(encoding="utf-8")
    assert literal_branch_names(source + "\n\ndef _prose():\n    " + planted
                                + "    return None\n") == ["main"]
