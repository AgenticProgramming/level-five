"""Independent validation for story-023: l5-plan commits and pushes the
artifact it caused to be written.

The subject is a *script that outlives its interactive session*, so almost
nothing here is asserted from source. A throwaway target repository is built
under tmp_path, a stub `claude` is put on PATH, and the real
`scripts/l5-plan` is run against it as a subprocess. What the script does with
what the stub wrote is whatever the script does.

The stub's prompt is never read by the stub, and the stub never commits
anything: that is the point of the first test. If the artifact ends up
committed, the script committed it.

Every assertion here that claims an absence carries a control showing the
same check reporting the violation it exists to catch:

  * "the commit holds only the artifact" sits beside the same reader run over
    a control commit made with `git add -A` in the same repository, which
    reports the unrelated files;
  * "a session that added nothing created no commit" sits beside the same
    fixture whose stub added an artifact, where HEAD does move;
  * "nothing was pushed" sits beside the same remote after a run that did
    push, where its refs do move;
  * "a plan push that exited zero and moved nothing is not pushed", directly
    and through l5-plan, sits beside the same push landing, where the remote
    moves and l5-plan says it pushed; "a push whose read-back was refused is
    not reported as pushed" sits beside the same approval push once the remote
    reads back again, which reports it; "the remote the caller did not name
    was left where it was" sits beside the same call naming no remote, which
    moves it; and "a remote list git could not read is not told as no remote"
    sits beside the same repository once git lists its remotes, which is;
  * "no `git add -A` and no staging outside the new artifacts" sits beside the
    same scanner run over copies of this story's own source with each of those
    violations planted in it;
  * "scripts/l5-plan holds no git logic" sits beside the same scanner over a
    copy of the script with a git call planted;
  * "prompts/planner.md no longer tells the planner to commit" sits beside the
    same scanner run over the pre-story text of that same file, read out of
    git history, which does tell it to.

The baseline for anything read out of git is `conftest.story_commit_range`,
never HEAD and never the working tree against the repository root: the
coordinator commits the tree at the end of a successful run, so those go
vacuously green the moment this story commits.

Not asserted here, deliberately: terminal resize behaviour under the new
process model. A test in this file could not observe whether SIGWINCH reaches
the session and the pane redraws correctly; asserting it would be asserting
something the test cannot see. The story's own verification requirements put
that on the developer to confirm by hand, and this file does not claim it was
verified.

No model is invoked anywhere in this file.
"""
import ast
import json
import os
import re
import selectors
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

import conftest

# A module that exists on macOS and Linux only, bound where it exists so this
# module loads on Windows too; a test using it there fails naming it.
pty = conftest.module_where_it_exists("pty")

import git_remote  # noqa: E402
import harness_config  # noqa: E402
import machine_load  # noqa: E402
import plan_approval
import plan_commit
import plan_mandate
import story_coordinator
import worktrees

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_PLAN = HARNESS_ROOT / "scripts" / "l5-plan"
PLAN_COMMIT = HARNESS_ROOT / "orchestration" / "plan_commit.py"
VALIDATION_FILE = Path(__file__).resolve()

#: The source this story adds, which the staging scan reads. Named by path
#: rather than imported, because the scan is over text.
STORY_SOURCE = {
    "orchestration/plan_commit.py": PLAN_COMMIT,
    "scripts/l5-plan": L5_PLAN,
}

CONFIG = """\
workflow: story-workflow
branch_prefix: story/
permission_mode: acceptEdits
stories_dir: {stories_dir}
runs_dir: .harness/runs
logs_dir: .harness/logs
standards_dir: .harness/standards
architecture_docs:
  - .harness/docs/ARCHITECTURE.md
test_command: echo tests-ok
tests_dir: tests/
""" + conftest.INSPECTION_SWITCHED_OFF

ARTIFACT = """\
story:
  id: {story_id}
  title: {title}
  description: |
    A stand-in story written by the stub session.

tasks:
  - do the sample work

acceptance_criteria:
  - the sample behavior exists

scope:
  modify:
    - src/
  do_not_modify:
    - rules/ (blocked for every stage, and this story changes no rule)

verification_requirements:
  - confirm the sample behavior

constraints:
  - preserve existing behavior
"""

#: A stub `claude`. It records the argument list and whether its standard
#: streams are a terminal, writes whatever files it was told to write
#: *relative to the cwd it inherited*, and exits with the status it was told
#: to exit with. It reads none of the prompt it is handed and it runs no git
#: command, so a commit that exists afterwards was made by l5-plan.
STUB = '''\
#!/usr/bin/env python3
import json
import os
import pathlib
import sys
import time

log = os.environ.get("L5_STUB_LOG")
if log:
    pathlib.Path(log).write_text(
        json.dumps({
            "argv": sys.argv,
            "cwd": os.getcwd(),
            "tty": [os.isatty(0), os.isatty(1), os.isatty(2)],
        }),
        encoding="utf-8",
    )
for relative, body in json.loads(os.environ.get("L5_STUB_WRITE", "[]")):
    path = pathlib.Path(relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Bytes rather than text, so the file holds exactly what it was handed:
    # a text-mode write on Windows would turn each line ending into CRLF.
    path.write_bytes(body.encode("utf-8"))
sys.stdout.write("stub session\\n")
sys.stdout.flush()
_sleep = float(os.environ.get("L5_STUB_SLEEP", "0"))
if _sleep:
    # Said immediately before the sleep, and flushed, so a caller waiting on
    # it knows the session is *inside* the sleep rather than approaching it.
    # A caller that waits on the artifact instead is waiting on something
    # written before this line, and the runway it thinks it has is whatever
    # is left of the sleep by the time it is scheduled again.
    sys.stdout.write("stub sleeping\\n")
    sys.stdout.flush()
time.sleep(_sleep)
sys.exit(int(os.environ.get("L5_STUB_EXIT", "0")))
'''


# --------------------------------------------------------------------------
# The throwaway repository, the stub on PATH, and the runner.
# --------------------------------------------------------------------------


@dataclass
class Planning:
    """A target repository with a stub standing in for Claude Code."""

    root: Path
    bin_dir: Path
    stories_dir: Path
    log: Path
    remote: Path | None = None

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True, text=True,
        )

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").stdout.strip()

    def subject(self, revision: str = "HEAD") -> str:
        return self.git("log", "-1", "--format=%s", revision).stdout.strip()

    def status(self) -> str:
        return self.git("status", "--porcelain", "-uall").stdout

    def tree(self) -> dict:
        # Relative paths with forward slashes, so `.git/` is recognised on
        # every system.
        return {
            p.relative_to(self.root).as_posix(): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git/" not in p.relative_to(self.root).as_posix()
        }

    def env(self, **stub) -> dict:
        # The stub is named as the command started in place of `claude` and
        # run through the interpreter, the shared fake both systems start;
        # Windows would not start a file named `claude` found on PATH.
        environment = conftest.fake_claude_environment(self.bin_dir / "claude")
        environment["PATH"] = f"{self.bin_dir}{os.pathsep}{environment['PATH']}"
        environment["L5_STUB_LOG"] = str(self.log)
        environment.update({k: str(v) for k, v in stub.items()})
        return environment

    def session(self) -> dict:
        return json.loads(self.log.read_text(encoding="utf-8"))

    # ----------------------------------------------------------------------
    # Where a plan lands since story-117
    #
    # The whole of planning happens in a worktree of its own, cut from the
    # base, and approving and exiting removes that worktree and its local
    # branch once the push has landed. So the invoked checkout's HEAD does not move,
    # and what survives an invocation is the story branch on the remote. These
    # three read the plan where it is: on the remote when the push landed, and
    # on the local branch when it did not — which is the state the two tests
    # about a failing push leave behind.
    # ----------------------------------------------------------------------

    def planned_branch(self, story_id: str = "story-900") -> str:
        return story_coordinator.story_branch(
            harness_config.load_config(self.root), story_id)

    def planned_in(self, story_id: str = "story-900") -> tuple[Path, str]:
        """The repository and revision the plan of `story_id` is committed at."""
        branch = self.planned_branch(story_id)
        if self.remote is not None \
                and f"refs/heads/{branch}" in remote_refs(self.remote):
            return self.remote, f"refs/heads/{branch}"
        return self.root, branch

    def planned_head(self, story_id: str = "story-900") -> str:
        repo, revision = self.planned_in(story_id)
        return subprocess.run(
            ["git", "-C", str(repo), "rev-parse", revision],
            capture_output=True, text=True).stdout.strip()

    def planned_subject(self, story_id: str = "story-900") -> str:
        repo, revision = self.planned_in(story_id)
        return subprocess.run(
            ["git", "-C", str(repo), "log", "-1", "--format=%s", revision],
            capture_output=True, text=True).stdout.strip()

    def planned_paths(self, story_id: str = "story-900") -> list[str]:
        repo, revision = self.planned_in(story_id)
        return committed_paths(repo, revision)

    def planned_file(self, relative: str, story_id: str = "story-900") -> str:
        """One file's text as the plan commit holds it.

        Read out of the commit rather than off disk, because the worktree the
        plan was committed in is gone by the time a caller asks: approving and
        exiting removes it once the push has landed.
        """
        repo, revision = self.planned_in(story_id)
        return subprocess.run(
            ["git", "-C", str(repo), "show", f"{revision}:{relative}"],
            capture_output=True, text=True, check=True,
        ).stdout


def conferring_paths(planning: "Planning",
                     *story_ids: str) -> list[str]:
    """Where a conferring record lands, as paths relative to the target root.

    Since story-087 an l5-plan session that stamps a mandate writes a record of
    the conferral and commits it beneath the artifact commit. Which logs it
    reaches is read off the same declaration the append reads, so a schema that
    stops naming the conferring kind for a log stops it being expected here
    with no change to this helper; the directory is resolved through the
    target's own configuration exactly as the script resolves it, and since
    story-165 the segment beneath it — one per story conferred on — through
    the same writer-side resolver the script resolves it through.
    """
    config = harness_config.load_config(planning.root)
    directory = harness_config.history_dir(planning.root, config)
    event = story_coordinator.HISTORY_EVENT_PROPERTY
    # Written with forward slashes, as git names the paths a commit holds on
    # every system.
    return sorted(
        (harness_config.history_segment(directory, story_id) / name)
        .relative_to(planning.root).as_posix()
        for story_id in (story_ids or ("story-900",))
        for name, declaration in
        story_coordinator.history_log_declarations().items()
        if plan_mandate.CONFERRED_EVENT in declaration["properties"][event]["enum"]
    )


def committed_paths(repo: Path, revision: str = "HEAD") -> list[str]:
    """The paths one commit touched.

    Used both to assert what a commit holds and, in the control beside that
    assertion, to show this reader does report unrelated files when they are
    in the commit.
    """
    shown = subprocess.run(
        ["git", "-C", str(repo), "show", "--name-only", "--format=", revision],
        capture_output=True, text=True, check=True,
    )
    return sorted(line for line in shown.stdout.split("\n") if line.strip())


def make_planning(tmp_path: Path, stories_dir: str = ".harness/stories") -> Planning:
    tmp_path.mkdir(parents=True, exist_ok=True)
    root = tmp_path / "plan-target"
    (root / ".harness").mkdir(parents=True)
    (root / stories_dir).mkdir(parents=True, exist_ok=True)
    (root / ".harness" / "config.yaml").write_text(
        CONFIG.format(stories_dir=stories_dir), encoding="utf-8")
    (root / "README.md").write_text("target\n", encoding="utf-8")
    for command in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.email", "test@example.com"],
        ["git", "config", "user.name", "Test"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "-m", "initial"],
    ):
        subprocess.run(command, cwd=root, check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "claude"
    stub.write_text(STUB, encoding="utf-8")
    stub.chmod(0o755)
    return Planning(root, bin_dir, root / stories_dir, tmp_path / "session.json")


@pytest.fixture
def planning(tmp_path: Path) -> Planning:
    """A repository that tracks a bare `origin`, which is the normal case.

    A push that cannot happen is reported and exits non-zero by design, so the
    tests that are about committing give the repository somewhere to push;
    the two that are about the push failing build their own without one.
    """
    planning = make_planning(tmp_path)
    planning.remote = bare_remote(tmp_path, planning, upstream=True)
    return planning


def artifact(story_id: str = "story-900", title: str = "Stub planned story") -> str:
    return ARTIFACT.format(story_id=story_id, title=title)


def stamped(text: str) -> str:
    """One artifact as it stands once l5-plan has conferred a mandate on it.

    `artifact` above is what a *session* writes, and a session writes no
    mandate: since story-087 the block is conferred by l5-plan after the
    session ends, and an artifact that arrives from a session already carrying
    one is refused rather than trusted. So a check driven at `read_story`, at
    `plan_validation.artifact_problems` or at the coordinator — none of which
    ever sees an artifact before the stamp — is handed this, while a check
    driven at l5-plan through the stub session is handed `artifact`.
    """
    return text + conftest.MANDATE_BLOCK


def as_the_session_left_it(path: Path) -> str:
    """What the session wrote, recovered from the artifact l5-plan stamped.

    Since story-087 the stamp happens between the snapshot and the validation,
    so an artifact a later check refuses is on disk as the session's own bytes
    plus the block this process conferred. A byte comparison against the
    session's text therefore compares against this rather than against the file.

    The stamp is asserted rather than discarded: what is removed must be
    exactly the block `plan_mandate.block` composes from the values that block
    itself carries, so nothing but a mandate can be dropped and the caller's
    comparison stays exact in both halves.
    """
    text = path.read_text(encoding="utf-8")
    session, marker, tail = text.partition(f"\n{plan_mandate.MANDATE_KEY}:\n")
    assert marker, f"{path} carries no mandate: {text!r}"
    fields = dict(
        line.strip().split(": ", 1) for line in tail.splitlines() if ": " in line
    )
    assert marker + tail == plan_mandate.block(
        fields["conferred_by"], fields["conferred_at"]
    )
    return session


def writes(*artifacts: tuple[str, str]) -> str:
    return json.dumps([list(pair) for pair in artifacts])


#: The workflow these sessions are rendered against, stated at every call site
#: rather than left to a fallback. Since story-072 l5-plan reads no configured
#: workflow key: without --workflow it proposes one and asks a developer to
#: confirm it, and an invocation with no terminal and no flag is refused. This
#: module's subject is what a session commits, so every session here says which
#: workflow it planned under and none of them reaches the proposal at all.
PLANNED_WORKFLOW = "story-workflow"


def run_plan(planning: Planning, request: str = "add a thing",
             **stub) -> subprocess.CompletedProcess:
    """Run the real scripts/l5-plan against the throwaway repository.

    Stdin is a terminal with an approving reply already in it. Since story-087
    the script stamps the mandate a run resolves only where there is a terminal,
    because a terminal is where the developer who approved the plan was, and an
    artifact carrying no mandate is refused before it is committed. This
    module's subject is what a session commits and where, so its sessions need
    the terminal that lets them get that far; the reply approves and exits, so
    no run is started.
    """
    return conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW, request],
        cwd=planning.root,
        env=planning.env(**stub),
        capture_output=True,
        text=True,
    )


def bare_remote(tmp_path: Path, planning: Planning, name: str = "origin",
                upstream: bool = False) -> Path:
    remote = tmp_path / f"{name}.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)],
                   cwd=tmp_path, check=True)
    planning.git("remote", "add", name, str(remote))
    if upstream:
        planning.git("push", "-q", "-u", name, "main")
    else:
        planning.git("push", "-q", name, "main")
        planning.git("config", "--unset", "branch.main.remote")
        planning.git("config", "--unset", "branch.main.merge")
    return remote


#: How a refusal names the planning worktree it kept. Since story-117 a session
#: whose artifacts were rejected or refused keeps its worktree and says where it
#: is, and that path is where those artifacts are — so a test that wants them
#: reads the path the refusal gave rather than deriving a second one.
KEPT_WORKTREE = re.compile(r"kept the worktree (\S+?);")


def kept_worktree_in(printed: str) -> Path:
    """The planning worktree a refusal kept, read off the text it printed.

    `kept_worktree` below is this for a caller holding the completed process; a
    caller that drove the script on a pty holds one interleaved stream and
    nothing else, and both read the same sentence.
    """
    match = KEPT_WORKTREE.search(printed)
    assert match, printed
    return Path(match.group(1))


def kept_worktree(result: subprocess.CompletedProcess) -> Path:
    return kept_worktree_in(result.stdout)


def remote_refs(remote: Path) -> dict:
    listed = subprocess.run(
        ["git", "-C", str(remote), "for-each-ref", "--format=%(refname) %(objectname)"],
        capture_output=True, text=True, check=True,
    )
    return dict(line.split() for line in listed.stdout.splitlines() if line.strip())


def refuse_updates_of(remote: Path, branch: str) -> Path:
    """A pre-receive hook refusing any push that moves `branch` once it exists,
    and accepting its creation and everything else.

    Since story-231 a session whose plan carries an id other than the one it
    reserved claims that id before anything is asked, by creating the branch's
    ref at the base, so a hook refusing every push to the branch refuses the
    claim and ends the session before the plan push a caller is asking about.
    A ref whose old value is all zeros is being created — the claim — and
    anything else is the plan push onto it.
    """
    hook = remote / "hooks" / "pre-receive"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(
        "#!/bin/sh\n"
        "while read old new ref; do\n"
        f'  if [ "$ref" = "refs/heads/{branch}" ]; then\n'
        '    case "$old" in\n'
        '      *[!0]*) echo "refusing $ref" >&2; exit 1 ;;\n'
        "    esac\n"
        "  fi\n"
        "done\n"
        "exit 0\n",
        encoding="utf-8")
    hook.chmod(0o755)
    return hook


def give_back_a_kept_session(planning: "Planning", printed: str,
                             story_id: str = "story-900") -> None:
    """Remove the worktree a refused session kept, and delete the claim on
    `story_id` it holds on the remote.

    Since story-231 a session whose plan carries an id other than the one it
    reserved claims the carried id, and a refusal keeps that claim with the
    worktree, so a later session writing the same id is refused the claim:
    that id is held by the plan waiting in the kept worktree. A control that
    wants the state the first session started from, rather than the one it
    left, gives both back first. The deletion is asserted to succeed, which it
    does only where the ref was there to delete.
    """
    tree = kept_worktree_in(printed)
    removed = planning.git("worktree", "remove", "--force", str(tree))
    assert removed.returncode == 0, removed.stderr
    (remote,) = planning.git("remote").stdout.split()
    deleted = planning.git("push", "-q", remote, "--delete",
                           planning.planned_branch(story_id))
    assert deleted.returncode == 0, deleted.stderr


def refs_carrying_a_new_commit(planning: "Planning", before: dict) -> dict:
    """The refs the remote gained or moved that hold a commit this run made.

    Since story-117 an invocation reserves its id *before* the session starts,
    by pushing the story branch's ref, so "the remote is exactly where it was"
    is no longer what a refusal leaves and no longer what a test can ask. What
    a refusal must still leave is a remote holding no commit the invocation
    made: every ref it gained points at a commit that was already there.

    So this subtracts the refs that were there unchanged and the refs standing
    at the base, and what is left is a plan that reached the remote. Empty says
    nothing was pushed but the reservation; non-empty is what a session that
    committed produces, which is the control every caller of this has beside
    the assertion.
    """
    base = planning.head()
    return {ref: sha for ref, sha in remote_refs(planning.remote).items()
            if before.get(ref) != sha and sha != base}


# --------------------------------------------------------------------------
# The artifact is committed, by the script, and holds only itself.
# --------------------------------------------------------------------------


def test_session_that_says_nothing_about_committing_ends_with_the_artifact_committed(
        planning: Planning):
    """The stub reads no prompt and runs no git; the commit is the script's."""
    before = planning.head()
    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))

    assert result.returncode == 0, result.stderr
    assert planning.planned_head() != before
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]
    # And the developer's own checkout is where it was: since story-117 the
    # commit is made on the story branch in a worktree of planning's own.
    assert planning.head() == before
    assert planning.status() == ""
    assert "commit" not in STUB  # the stub could not have made it


def test_the_commit_holds_the_artifact_alone_while_the_tree_is_dirty(
        planning: Planning):
    """Unrelated work — modified, untracked and already staged — stays out.

    The control below makes the same commit with `git add -A` in the same
    repository and shows `committed_paths` reporting those very files, so the
    assertion above cannot be green because the reader stopped looking.
    """
    (planning.root / "README.md").write_text("edited by the developer\n",
                                             encoding="utf-8")
    (planning.root / "untracked.txt").write_text("mine\n", encoding="utf-8")
    (planning.root / "staged.txt").write_text("also mine\n", encoding="utf-8")
    planning.git("add", "staged.txt")

    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact()),
        ("notes.txt", "the session wrote this outside stories_dir\n"),
    ))

    assert result.returncode == 0, result.stderr
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]

    after = planning.status()
    assert " M README.md" in after
    assert "?? untracked.txt" in after
    assert "A  staged.txt" in after
    # What the session wrote outside stories_dir is not in the commit and is
    # not in the developer's checkout either: since story-117 the session runs
    # in a worktree of its own, so anything it wrote and the commit did not take
    # went with that worktree rather than being left here.
    assert "notes.txt" not in after
    assert "notes.txt" not in planning.planned_paths()

    # Control: the same reader over a commit that did sweep the tree.
    planning.git("add", "-A")
    planning.git("commit", "-q", "-m", "control: swept the tree")
    swept = committed_paths(planning.root)
    assert "README.md" in swept and "untracked.txt" in swept \
        and "staged.txt" in swept


def test_the_configured_stories_dir_is_what_is_watched(tmp_path: Path):
    """A repository configuring another stories_dir commits from there."""
    planning = make_planning(tmp_path, stories_dir="plans")
    planning.remote = bare_remote(tmp_path, planning, upstream=True)
    result = run_plan(planning, L5_STUB_WRITE=writes(
        ("plans/story-901.yaml", artifact("story-901"))))

    assert result.returncode == 0, result.stderr
    assert planning.planned_paths("story-901") == ["plans/story-901.yaml"]


# --------------------------------------------------------------------------
# Nothing appeared: no commit, no push, and it says so.
# --------------------------------------------------------------------------


def test_a_session_that_added_nothing_commits_nothing_and_says_so(
        planning: Planning):
    """Asserted by HEAD not moving and the remote not moving, not by wording.

    The control is the second run in the same repository: the same fixture
    with an artifact written does move both.
    """
    remote = planning.remote
    before, refs_before = planning.head(), remote_refs(remote)

    result = run_plan(planning)

    assert result.returncode == 0, result.stderr
    assert planning.head() == before
    assert remote_refs(remote) == refs_before
    assert "committed nothing" in result.stdout

    # Control: the same repository, the same remote, one artifact written.
    control = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))
    assert control.returncode == 0, control.stderr
    assert planning.planned_head() != before
    assert remote_refs(remote) != refs_before


def test_a_session_that_only_edits_an_existing_artifact_commits_nothing(
        planning: Planning):
    """Appearance is the test, so an edit in place is not the script's to commit."""
    existing = planning.stories_dir / "story-800.yaml"
    existing.write_text(artifact("story-800"), encoding="utf-8")
    planning.git("add", "-A")
    planning.git("commit", "-q", "-m", "an artifact that already existed")
    # Setup, not subject: since story-030 l5-plan refuses to commit onto a base
    # that differs from its remote, so this commit is pushed the way a
    # developer who really had planned it earlier would have. Nothing about
    # what this test asserts changes.
    planning.git("push", "-q", "origin", "main")
    before = planning.head()

    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-800.yaml",
         artifact("story-800", "Edited by the session"))))

    assert result.returncode == 0, result.stderr
    assert planning.head() == before
    assert "committed nothing" in result.stdout
    # The edit is where the session made it, in the worktree planning ran in,
    # and it is not in the developer's checkout: since story-117 the session
    # never touches that tree.
    assert " M .harness/stories/story-800.yaml" not in planning.status()

    # Control: the same session adding a file as well does produce a commit,
    # holding only the added one.
    control = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-801.yaml", artifact("story-801"))))
    assert control.returncode == 0, control.stderr
    assert planning.planned_head("story-801") != before
    assert planning.planned_paths("story-801") == [
        ".harness/stories/story-801.yaml"]


# --------------------------------------------------------------------------
# The decision comes off the disk, not off the exit status.
# --------------------------------------------------------------------------


def test_a_session_that_wrote_an_artifact_and_failed_still_commits_it(
        planning: Planning):
    before = planning.head()
    result = run_plan(
        planning,
        L5_STUB_WRITE=writes((".harness/stories/story-900.yaml", artifact())),
        L5_STUB_EXIT=3,
    )

    assert result.returncode == 3, result.stderr
    assert planning.planned_head() != before
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]


def test_the_sessions_exit_status_is_the_scripts_exit_status(planning: Planning):
    for code in (0, 1, 7):
        result = run_plan(planning, L5_STUB_EXIT=code)
        assert result.returncode == code, result.stdout + result.stderr


# --------------------------------------------------------------------------
# The push, its remote resolution, and its two failure modes.
# --------------------------------------------------------------------------


def test_the_commit_is_pushed_to_the_remote_the_branch_tracks(tmp_path: Path):
    """The branch tracks a remote that is not origin, and that is where it goes."""
    planning = make_planning(tmp_path / "tracking")
    remote = bare_remote(tmp_path / "tracking", planning, name="upstream",
                         upstream=True)
    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))

    assert result.returncode == 0, result.stderr
    assert remote_refs(remote)["refs/heads/main"] == planning.head()
    assert "upstream" in result.stdout


def test_a_branch_that_tracks_nothing_is_pushed_to_origin(tmp_path: Path):
    planning = make_planning(tmp_path / "untracked")
    remote = bare_remote(tmp_path / "untracked", planning, name="origin",
                         upstream=False)
    assert planning.git("config", "branch.main.remote").stdout.strip() == ""

    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))

    assert result.returncode == 0, result.stderr
    assert remote_refs(remote)["refs/heads/main"] == planning.head()
    # Planning did not write tracking configuration into the developer's
    # repository as a side effect. Control: the same read after `push -u`
    # does report the remote, so the emptiness above is not the reader
    # looking at a key that never has a value.
    assert planning.git("config", "branch.main.remote").stdout.strip() == ""
    planning.git("push", "-q", "-u", "origin", "main")
    assert planning.git("config", "branch.main.remote").stdout.strip() == "origin"


def test_no_remote_configured_leaves_the_commit_and_reports_it(tmp_path: Path):
    planning = make_planning(tmp_path / "remoteless")
    assert planning.git("remote").stdout.strip() == ""
    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))

    assert result.returncode != 0
    # The push had nowhere to go, so the commit is on the local story branch in
    # the worktree planning kept — which is where the refusal says it is.
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]
    assert planning.git("cat-file", "-e", planning.planned_branch()).returncode == 0
    assert planning.planned_branch() in result.stdout
    assert "remote" in result.stdout
    assert planning.status() == ""


def test_a_rejected_push_leaves_the_commit_intact_and_unamended(
        tmp_path: Path, planning: Planning):
    """A remote that takes the reservation and then refuses the plan commit.

    Since story-117 the plan is committed on a story branch of its own rather
    than on `main`, so a diverged `main` is no longer a push this could be
    rejected by. What rejects it here is the remote itself: a hook that refuses
    an update of the branch this plan is committed to and accepts everything
    else, so the reservation still lands and the plan push is what comes back
    rejected. Since story-231 the session's plan carries an id other than the
    one it reserved, so that branch's ref is created first, as the claim on the
    carried id, and the hook lets the creation through. The subject is
    unchanged: a rejected push leaves the commit where it is.
    """
    remote = planning.remote
    refused_branch = story_coordinator.story_branch(
        harness_config.load_config(planning.root), "story-900")
    refuse_updates_of(remote, refused_branch)
    refs_before = remote_refs(remote)

    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))

    assert result.returncode != 0
    # Read off the local story branch by name: the remote holds a ref of that
    # name too now, the claim, which is where `planned_paths` would look.
    local = planning.planned_branch()
    assert committed_paths(planning.root, local) == [".harness/stories/story-900.yaml"]
    assert planning.subject(local).startswith("Plan story-900")
    assert "origin" in result.stdout \
        and planning.planned_branch() in result.stdout
    # Nothing was rolled back, amended or reset: the artifact is still in the
    # tree the session wrote it in, that tree is otherwise clean, and the only
    # ref the remote gained is the claim on the carried id, still at the base
    # it was claimed at rather than at the plan commit the push carried.
    worktree = worktrees.find(planning.root, planning.planned_branch())
    assert worktree is not None, "the worktree was removed after a failed push"
    assert (worktree / ".harness" / "stories" / "story-900.yaml").is_file()
    assert planning.git("-C", str(worktree), "status", "--porcelain").stdout == ""
    claim = f"refs/heads/{planning.planned_branch()}"
    after = remote_refs(remote)
    assert set(after) - set(refs_before) == {claim}, after
    assert after[claim] == refs_before["refs/heads/main"]
    assert after[claim] != planning.git(
        "rev-parse", planning.planned_branch()).stdout.strip()


# --------------------------------------------------------------------------
# The plan push is the run's push: read back, and pushed only where it landed.
#
# The git stand-ins are `tests/test_branch_base.py`'s, imported inside each
# test that uses them rather than at the top, because that module imports
# this one's fixtures and a module-level import either way round would be a
# cycle.
# --------------------------------------------------------------------------

#: What the stand-in git says when it refuses to read the remote back, and
#: when it refuses to list the remotes. Written here and nowhere in the
#: harness, so a detail carrying one carries git's own words.
READ_BACK_DECLINED = "fatal-the-remote-would-not-be-read-back"
LISTING_DECLINED = "fatal-the-remotes-would-not-be-listed"

#: The git subcommands the stand-ins below intercept, as git spells them: the
#: push, the read of the remote's tip back, and the listing of the remotes.
PUSH = "push"
READ_BACK = "ls-remote"
LIST_REMOTES = "remote"

#: The name the approval's push is told it reports for. Any name would do;
#: the approval prints it at the head of each line it says.
PROCESS_NAME = "a-planning-process"


def ahead_of_its_remote(tmp_path: Path, name: str) -> tuple[Planning, Path]:
    """A repository tracking a bare `origin`, with one commit origin lacks."""
    planning = make_planning(tmp_path / name)
    remote = bare_remote(tmp_path / name, planning, upstream=True)
    made = planning.git("commit", "-q", "--allow-empty", "-m", "a plan origin lacks")
    assert made.returncode == 0, made.stderr
    return planning, remote


def recording_the_runs_push(patch) -> list:
    """Every `BranchPush` the run's push returns while `patch` holds, so a test
    can ask the run's own account of the very push the plan reported on."""
    pushes = []
    real = story_coordinator.push_story_branch

    def recording(*args, **kwargs):
        pushes.append(real(*args, **kwargs))
        return pushes[-1]

    patch.setattr(story_coordinator, "push_story_branch", recording)
    return pushes


def worded_as_the_run_words_it(result, pushes: list, run_root: Path) -> None:
    """What the plan says of a push that did not land is what the run's own
    account of that same push says after its opening, so the plan and the run
    cannot come to word one push two ways."""
    assert len(pushes) == 1, pushes
    assert result.detail, result
    account = story_coordinator.push_account(pushes[0], run_root)
    assert account.endswith(result.detail), (account, result.detail)


def test_the_plan_push_counts_as_pushed_only_where_the_remote_reads_back_at_the_tip(
        tmp_path: Path, monkeypatch):
    """An exit status of zero is not the whole answer: the plan push is read
    back, as the run's push is, and one that exited zero and moved nothing is
    not pushed. Nothing established that the remote could not be read, so it
    is not unconfirmed either.

    The landed push beside it, from a repository built alike through the same
    call, is the control: its remote does move, so the remote left where it
    was below is the stand-in's doing rather than a reader that sees nothing.
    """
    from test_branch_base import answers_at_once, git_that, on_path

    landed, landed_remote = ahead_of_its_remote(tmp_path, "landed")
    pushed = plan_commit.push_commit(landed.root, "origin")
    assert pushed.pushed is True, pushed
    assert pushed.unconfirmed is False
    assert remote_refs(landed_remote)[f"refs/heads/{pushed.branch}"] == landed.head()

    moved_nothing, remote = ahead_of_its_remote(tmp_path, "moved-nothing")
    before = remote_refs(remote)
    with monkeypatch.context() as patch:
        on_path(patch, git_that(tmp_path / "push-moves-nothing",
                                answers_at_once(), act=PUSH))
        pushes = recording_the_runs_push(patch)
        result = plan_commit.push_commit(moved_nothing.root, "origin")

    assert result.pushed is False, result
    assert result.unconfirmed is False
    assert result.remote == "origin"
    assert remote_refs(remote) == before
    assert remote_refs(remote)[f"refs/heads/{result.branch}"] != moved_nothing.head()
    worded_as_the_run_words_it(result, pushes, moved_nothing.root)


def test_a_plan_push_whose_remote_cannot_be_read_back_is_unconfirmed_and_not_reported_pushed(
        tmp_path: Path, monkeypatch, capsys):
    """git pushes for real and the read-back is refused, so nothing established
    whether the remote holds the plan: the push is unconfirmed and not pushed,
    and carries what git said. The approval's push, which l5-plan and l5-run's
    approval both report through, reports nothing as pushed and answers that
    the push did not land, so nothing is published and no run is started on
    it.

    The remote does hold the tip, which is what makes "unconfirmed" the right
    word rather than "did not land". The control for the pushed line's absence
    is the same approval push once the remote reads back again, which prints
    it.
    """
    from test_branch_base import fails_saying, git_that, on_path

    planning, remote = ahead_of_its_remote(tmp_path, "unread")
    with monkeypatch.context() as patch:
        on_path(patch, git_that(tmp_path / "read-back-refused",
                                fails_saying(READ_BACK_DECLINED), act=READ_BACK))
        pushes = recording_the_runs_push(patch)
        result = plan_commit.push_commit(planning.root, "origin")
        plans_push = list(pushes)
        capsys.readouterr()
        approved = plan_approval.push(PROCESS_NAME, planning.root, "origin")
        said = capsys.readouterr().out

    assert result.pushed is False, result
    assert result.unconfirmed is True
    assert READ_BACK_DECLINED in result.detail
    assert remote_refs(remote)[f"refs/heads/{result.branch}"] == planning.head()
    worded_as_the_run_words_it(result, plans_push, planning.root)

    reported_pushed = f"{PROCESS_NAME}: pushed {result.branch} to {result.remote}"
    assert approved is False
    assert READ_BACK_DECLINED in said
    assert reported_pushed not in said, said

    assert plan_approval.push(PROCESS_NAME, planning.root, "origin") is True
    assert reported_pushed in capsys.readouterr().out


def test_the_plan_push_goes_to_and_is_read_back_from_the_remote_its_caller_resolved(
        tmp_path: Path):
    """The branch tracks origin and the caller names another remote, as l5-plan
    names the one it reserved the id against: the push lands there, and is
    read back there too, since it counts as pushed only where the remote read
    back holds the tip.

    origin is left where it was. The control is the same call naming no
    remote, which resolves the origin the branch tracks and moves it, so the
    origin left behind is the named remote being the one pushed to rather than
    a remote no push could reach.
    """
    planning = make_planning(tmp_path / "two-remotes")
    other = bare_remote(tmp_path / "two-remotes", planning, name="other")
    origin = bare_remote(tmp_path / "two-remotes", planning, upstream=True)
    made = planning.git("commit", "-q", "--allow-empty", "-m", "a plan neither holds")
    assert made.returncode == 0, made.stderr
    assert git_remote.resolve(planning.root) == "origin"

    result = plan_commit.push_commit(planning.root, "other")

    branch = f"refs/heads/{result.branch}"
    assert result.pushed is True, result
    assert result.remote == "other"
    assert remote_refs(other)[branch] == planning.head()
    assert remote_refs(origin)[branch] != planning.head()

    unnamed = plan_commit.push_commit(planning.root)
    assert unnamed.pushed is True, unnamed
    assert unnamed.remote == "origin"
    assert remote_refs(origin)[branch] == planning.head()


def test_a_repository_whose_remotes_git_could_not_list_is_told_so_rather_than_no_remote(
        tmp_path: Path, monkeypatch):
    """git fails to list the remotes of a repository whose branch tracks
    nothing, so nothing says which remote answers. That is not a repository
    with no remote: the push is not made, and what it reports is git's own
    words, as `git_remote.listing_problem` gives them.

    The same repository once git lists its remotes again, and lists none, is
    the control: it is told it has no remote, in words that are not git's, so
    the detail above is the listing's doing rather than how every repository
    without a remote is reported.
    """
    from test_branch_base import fails_saying, git_that, on_path

    planning = make_planning(tmp_path / "unlisted")
    with monkeypatch.context() as patch:
        on_path(patch, git_that(tmp_path / "listing-refused",
                                fails_saying(LISTING_DECLINED), act=LIST_REMOTES))
        told = git_remote.listing_problem(planning.root)
        result = plan_commit.push_commit(planning.root)

    assert LISTING_DECLINED in told
    assert result.pushed is False
    assert result.remote == ""
    assert result.detail == told

    remoteless = plan_commit.push_commit(planning.root)
    assert git_remote.listing_problem(planning.root) == ""
    assert remoteless.pushed is False
    assert remoteless.remote == ""
    assert LISTING_DECLINED not in remoteless.detail
    assert remoteless.detail != result.detail


@conftest.skipped_on_windows(
    "tests/test_plan_commit.py"
    "::test_the_plan_push_counts_as_pushed_only_where_the_remote_reads_back_at_the_tip",
    "tests/test_plan_run_offer.py::test_a_push_that_fails_returns_1_and_offers_nothing")
def test_l5_plan_reports_no_plan_pushed_where_its_push_moved_nothing(
        tmp_path: Path, planning: Planning, monkeypatch):
    """l5-plan's own plan push exits zero and moves nothing: l5-plan says it
    could not push, does not say it pushed, exits non-zero, and the remote
    holds no commit the session made; the plan is committed on its branch,
    where it stays.

    Only the plan push is made to move nothing. The stand-in intercepts the
    refspec that push alone carries, so the reservation's claim before it,
    which pushes the same branch from the base, is the real one.

    The control is a repository built alike planned without the stand-in,
    where l5-plan says it pushed and the remote gains the plan commit.

    Skipped on Windows, where a git stand-in written as a script is started
    in git's place only inside this process and l5-plan, a process of its own,
    starts the real git. The tests the marker names hold it on Windows
    together: the rule, at the plan push l5-plan calls, and l5-plan's report
    and exit where its plan push did not land.
    """
    from test_branch_base import answers_at_once, git_that, on_path

    branch = planning.planned_branch()
    plan_push = f"refs/heads/{branch}:refs/heads/{branch}"
    reported_pushed = f"l5-plan: pushed {branch} to origin"
    before = remote_refs(planning.remote)
    with monkeypatch.context() as patch:
        on_path(patch, git_that(tmp_path / "plan-push-moves-nothing",
                                answers_at_once(), act=plan_push))
        result = run_plan(planning, L5_STUB_WRITE=writes(
            (".harness/stories/story-900.yaml", artifact())))

    assert result.returncode != 0, result.stdout + result.stderr
    assert reported_pushed not in result.stdout, result.stdout
    assert branch in result.stdout
    assert refs_carrying_a_new_commit(planning, before) == {}
    assert committed_paths(planning.root, branch) == [".harness/stories/story-900.yaml"]

    control = make_planning(tmp_path / "control")
    control.remote = bare_remote(tmp_path / "control", control, upstream=True)
    control_before = remote_refs(control.remote)
    landed = run_plan(control, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact())))

    assert landed.returncode == 0, landed.stdout + landed.stderr
    assert reported_pushed in landed.stdout, landed.stdout
    assert refs_carrying_a_new_commit(control, control_before) != {}


# --------------------------------------------------------------------------
# The commit subject.
# --------------------------------------------------------------------------


def test_the_subject_names_the_story_and_carries_its_title(planning: Planning):
    run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-900.yaml", artifact(title="Stub planned story"))))
    assert planning.planned_subject() == "Plan story-900: Stub planned story"


def test_the_fallback_subject_is_used_when_an_artifact_does_not_parse(tmp_path: Path):
    """The subject falls back when the parse fails; the commit is elsewhere.

    Repointed by story-025, which validates before committing, so an
    unparseable artifact no longer reaches a commit at all (that end of it is
    asserted in this file by
    test_an_unparseable_artifact_is_not_committed_and_stays_in_the_tree).
    What this test always established about plan_commit — that a failed parse
    costs the title and nothing more — is unchanged and is asserted on
    commit_subject directly, where it lives.
    """
    sys.path.insert(0, str(HARNESS_ROOT / "orchestration"))
    import plan_commit

    unparseable = tmp_path / "story-902.yaml"
    unparseable.write_text("this: is: not: a story\n\t- ?\n", encoding="utf-8")
    assert plan_commit.commit_subject([unparseable]) == "Plan story-902"


def test_an_unparseable_artifact_is_not_committed_and_stays_in_the_tree(
        planning: Planning):
    """Since story-025 l5-plan validates between the snapshot and the commit."""
    before = planning.head()
    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-902.yaml", "this: is: not: a story\n\t- ?\n")))

    assert result.returncode != 0
    assert planning.head() == before
    # In the worktree the session wrote it in, which a refusal over artifacts
    # to repair keeps and names — the developer's own checkout never held it.
    assert (kept_worktree(result) / ".harness" / "stories"
            / "story-902.yaml").is_file()
    assert not (planning.stories_dir / "story-902.yaml").exists()


def test_more_than_one_new_artifact_is_one_commit_naming_each(planning: Planning):
    before = planning.head()
    result = run_plan(planning, L5_STUB_WRITE=writes(
        (".harness/stories/story-903.yaml", artifact("story-903")),
        (".harness/stories/story-904.yaml", artifact("story-904")),
    ))

    assert result.returncode == 0, result.stderr
    assert planning.planned_paths("story-903") == [
        ".harness/stories/story-903.yaml",
        ".harness/stories/story-904.yaml",
    ]
    # story-087: the session's artifacts are still one commit naming each, and
    # what stands beneath them is the record of the mandates l5-plan conferred
    # on them. Both commits are named rather than the count being loosened, so
    # a third commit appearing here still fails.
    repo, revision = planning.planned_in("story-903")
    assert subprocess.run(
        ["git", "-C", str(repo), "rev-list", "--count", f"{before}..{revision}"],
        capture_output=True, text=True).stdout.strip() == "2"
    assert committed_paths(repo, f"{revision}~1") == \
        conferring_paths(planning, "story-903", "story-904")
    assert "story-903" in planning.planned_subject("story-903")
    assert "story-904" in planning.planned_subject("story-903")


# --------------------------------------------------------------------------
# The interactive session under a terminal.
# --------------------------------------------------------------------------


#: What every program a pty case may interrupt is started through: a short
#: interpreter that puts SIGINT back at its default disposition, unblocks it,
#: and then becomes the program by exec, keeping its pid. The disposition
#: survives the exec, and an interpreter that starts with SIGINT at its default
#: installs the handler that turns it into `KeyboardInterrupt`.
#:
#: It exists because of how a suite is often started. A command run with `&`
#: from a non-interactive shell script starts with SIGINT ignored; a Python
#: interpreter that starts that way leaves it ignored rather than installing
#: its handler, and the disposition passes through fork and exec to everything
#: beneath it. An l5 script started straight from such a pytest never hears
#: the interrupt its case sends, waits at its question until `drain`'s
#: deadline, and the case fails for a reason that has nothing to do with the
#: script. Through this, the script starts with interrupts as a developer's
#: terminal gives them, whatever this process inherited, so how the suite was
#: launched decides nothing.
#:
#: An exec rather than `preexec_fn`: Python documents `preexec_fn` as unsafe in
#: a process with threads, and an xdist worker has threads.
WITH_INTERRUPTS_AT_THEIR_DEFAULT = (
    "import os, signal, sys\n"
    "signal.signal(signal.SIGINT, signal.SIG_DFL)\n"
    "signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})\n"
    "os.execv(sys.argv[1], sys.argv[1:])\n")


def start_on_a_pty(command: list[str], *, cwd: Path, env: dict,
                   reply: str = ""):
    """Start `command` on a pty, in a session of its own, with SIGINT at its
    default disposition, and return the child and the pty master.

    The one way a case starts a program it means to interrupt. `command[0]` is
    the program to become, by path, since an exec searches nothing. The child
    leads a session and so a process group of its own, which is what lets a
    case signal the group and lets `drain` kill it.

    `reply` is written into the master *before* the child is started, which is
    the arrangement `tests/conftest.py`'s `a_terminal_for_stdin` already makes
    for every module that drives a script through a terminal, and for its
    reason: an answer written behind a running child arrives when the
    scheduler lets it, so a test whose outcome depends on the child having the
    answer depends on winning a race it does not run. An answer already in the
    terminal is there whenever the child looks, and nothing about when it
    looks can change what it finds.
    """
    master, slave = pty.openpty()
    if reply:
        os.write(master, reply.encode())
    process = subprocess.Popen(
        [sys.executable, "-c", WITH_INTERRUPTS_AT_THEIR_DEFAULT, *command],
        cwd=cwd, env=env,
        stdin=slave, stdout=slave, stderr=slave,
        start_new_session=True,
    )
    os.close(slave)
    return process, master


def run_plan_on_a_pty(planning: Planning, *, reply: str = "", **stub):
    """Run l5-plan with a pty for stdin, stdout and stderr.

    Started through `start_on_a_pty`, so the script has SIGINT at its default
    and the interrupt cases below reach their verdict however this suite was
    launched. `reply` is what that helper writes into the terminal before the
    child starts. It defaults to writing nothing, so a caller that says nothing
    about it starts a child with an empty terminal exactly as before --
    including the caller in `tests/test_the_approval_is_observed.py`, which
    writes its answers behind the child on purpose because the gap it opens by
    doing so is what that test measures.
    """
    return start_on_a_pty(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
         "add a thing"],
        cwd=planning.root, env=planning.env(**stub), reply=reply)


#: The whole time `drain` will wait for a child to finish and its output to
#: reach end of file. It is the only bound on a child that never exits, so it
#: is generous: a session that is merely slow must not be killed and reported
#: as a hang.
DRAIN_DEADLINE = 120.0


def drain(process, master: int,
          deadline: float = DRAIN_DEADLINE) -> tuple[int, str]:
    """Read the pty to end of output, reap the child, close the master last.

    The order is the whole of it. A teardown that closes the master while the
    child is still alive and still holding it makes the child's own exit-time
    flush fail, and a child that cannot flush its standard streams exits 120
    whatever status it meant to exit with -- so the teardown overwrites the
    status the test is asserting. Reading to end of output means the loop ends
    when the child has closed its side, which is to say when it has exited, so
    nothing this function does can land between the signal and the status.

    A child that never exits is bounded by `deadline` rather than by a window
    of silence: silence is not end of output, and a child that says nothing for
    a while and then exits must be drained to its true status. The deadline is
    the floor under a hang and nothing else, so reaching it is a failure and
    never a skip, whoever the caller is: a program that never ended is a defect
    or a hang, and a busy machine is not what it says. On expiry the child's
    process group is killed, the child is reaped, and the failure names the
    deadline and says which of two things it found -- the child still running,
    or the child exited while something else still held its terminal, which is
    typically a descendant it left behind. Both look alike from here, because
    "its output never reached end of file" is what either produces, so the
    failure says which rather than leaving a reader to guess. It also carries
    everything this read before the deadline. A child that said nothing at
    all is told apart from one that printed a line on its way to stalling,
    such as a lost interrupt's "Exception ignored", and a hang nobody could
    reproduce leaves that much behind.

    Every caller starts its child in a session of its own, as `start_on_a_pty`
    does, so the child leads a process group of its own, named by its pid.
    """
    output, selector = b"", selectors.DefaultSelector()
    selector.register(master, selectors.EVENT_READ)
    expires = time.monotonic() + deadline
    try:
        while True:
            remaining = expires - time.monotonic()
            if remaining <= 0 or not selector.select(timeout=remaining):
                # Read before the kill, after which every child has exited.
                raise _expired(process, deadline, process.poll(), output)
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break            # EIO: the child has closed its side of the pty
            if not chunk:
                break
            output += chunk
        try:
            status = process.wait(timeout=max(expires - time.monotonic(), 0))
        except subprocess.TimeoutExpired:
            # The wait that timed out is itself the reading: still running.
            raise _expired(process, deadline, None, output) from None
    finally:
        selector.close()
        os.close(master)
    return status, output.decode(errors="replace")


def _expired(process, deadline: float, exited: int | None,
             output: bytes = b"") -> AssertionError:
    """Kill the child's process group, reap the child, and say what expired.

    `exited` is the child's status as it stood when the deadline expired, or
    None if it was still running then. `output` is what was read from the
    child before the deadline, and the failure quotes it.
    """
    # Named by the child's pid rather than asked of the child: a child that has
    # already exited cannot be asked its group on every platform, and that is
    # exactly the case where something it left behind still holds the
    # terminal, in the group the child led, and has to be killed.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    process.wait(timeout=30)
    if exited is None:
        found = "the child was still running"
    else:
        found = (f"the child had exited {exited} while something else still "
                 f"held its terminal, typically a descendant it left behind")
    return AssertionError(
        f"the {deadline:g}s drain deadline expired and {found}; its process "
        f"group was killed and the child reaped. Before the deadline it had "
        f"said: {output.decode(errors='replace')!r}")


#: How long a test waits for the session under the pty to write the artifact it
#: was told to write. Generous, and no longer load-bearing: a session that has
#: not got there is reported inconclusive rather than failed, so this number
#: decides how long a run waits before saying so rather than whether it is red.
SESSION_WRITE_DEADLINE = 60.0


def wait_for_the_session_to_write(path: Path,
                                  deadline: float = SESSION_WRITE_DEADLINE):
    """Wait for the session to write `path`, or report inconclusive.

    Every caller wants this file as the moment the session reached a point --
    somewhere to signal it from, somewhere to start measuring from. None of
    them is asking whether the interpreter starts quickly, so a machine that
    did not let the stub get there inside `deadline` has left the caller's
    real question unasked rather than answered wrongly.
    """
    expires = time.monotonic() + deadline
    while not path.exists():
        if time.monotonic() >= expires:
            machine_load.inconclusive(
                f"the session never got as far as writing {path.name} within "
                f"{deadline:g}s, so it never reached the point this test "
                f"measures from")
        time.sleep(0.05)
    return path


def wait_for_the_planning_session_to_write(
        planning: "Planning", relative: str,
        deadline: float = SESSION_WRITE_DEADLINE) -> Path:
    """The same wait, for a file the session writes in its own worktree.

    Since story-117 a session writes in a worktree named for the id the
    invocation reserved, and a caller does not know that id before the session
    starts — so what is waited on is the path under the worktree root rather
    than one path derived here, and the file that appeared is returned.
    """
    root = worktrees.worktree_root(
        planning.root, harness_config.load_config(planning.root))
    expires = time.monotonic() + deadline
    while True:
        found = sorted(root.glob(f"*/{relative}")) if root.exists() else []
        if found:
            return found[0]
        if time.monotonic() >= expires:
            machine_load.inconclusive(
                f"the session never got as far as writing {relative} in its "
                f"worktree within {deadline:g}s, so it never reached the point "
                f"this test measures from")
        time.sleep(0.05)


def wait_for_the_pty_to_say(master: int, said: str,
                            deadline: float = SESSION_WRITE_DEADLINE) -> str:
    """Read the child's output until it has printed `said`, and return all of
    it.

    `master` is the descriptor the child's output arrives on: the master side
    of the pty the child was given, or the read end of a pipe its output was
    sent to. Either is read the same way, and the end of a pipe reads as the
    end of a pty does.

    Waiting on what the script printed is how a caller reaches a point inside
    the script's own post-session work without timing its way there: a line
    the script prints on its way into a question is the script saying it is at
    that question, and a machine that ran it slowly changes when that line
    arrives rather than whether it does.

    A machine that did not let the child get there inside `deadline` left the
    caller's question unasked, which is `machine_load.inconclusive`'s case. A
    child that reached end of output without ever saying it is a different
    thing -- it ended instead of asking -- and that is reported as a failure,
    because no amount of load makes a script skip a question.
    """
    heard, selector = "", selectors.DefaultSelector()
    selector.register(master, selectors.EVENT_READ)
    expires = time.monotonic() + deadline
    try:
        while said not in heard:
            remaining = expires - time.monotonic()
            if remaining <= 0:
                machine_load.inconclusive(
                    f"the child never printed {said!r} within {deadline:g}s, "
                    f"so it never reached the point this test acts at; it had "
                    f"said: {heard!r}")
            if not selector.select(timeout=remaining):
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:              # EIO: the child closed its side
                chunk = b""
            if not chunk:
                raise AssertionError(
                    f"the child ended without printing {said!r}; it said: "
                    f"{heard!r}")
            heard += chunk.decode(errors="replace")
    finally:
        selector.close()
    return heard


#: What `interrupt_at_the_question` puts in the terminal behind the interrupt:
#: an empty answer, which the menu reader takes as no choice and asks again.
EMPTY_ANSWER = "\n"


def interrupt_at_the_question(process, master: int) -> None:
    """Interrupt a script waiting at a question, then put an empty answer in
    its terminal so that its read of the answer returns.

    Python runs a signal's handler either before the next instruction of the
    code it is running, or once the signal has interrupted a system call the
    script is blocked in and the call has returned early. Printing a question
    tells this test that the script is on
    its way to reading the answer, not that it is already reading. A signal
    that arrives after the script's last instruction before that read, but
    before the read itself begins, is acted on by neither. The handler waits
    until the read returns, and with nothing in the terminal the read never
    does. The script then waits at its question until `drain`'s deadline, as
    though it had never heard the signal.

    A loaded machine opens that window: the script can be descheduled between
    printing the question and reading the answer, while this process hears
    the question and sends the signal. In story-285's clean-clone run, the
    case that interrupts l5-plan at its approval question failed this way. The
    script was still running at the deadline, and nothing on its path could
    have held it there.

    So the empty answer follows the signal. Every question this is used at is
    read through `plan_mandate.menu_choice`, which takes an empty answer as no
    choice and asks again, so the answer can never choose anything:

      * a read the signal interrupted has already ended in the interrupt, and
        it never reads the answer;
      * a read the signal arrived just before returns the answer, and the
        waiting handler runs before the script does anything with it;
      * a script that does not hear the interrupt at all, which is what these
        cases exist to catch, is asked again, waits again, and is drained to
        its deadline as it was before.

    A write refused because the child has already closed its side of the
    terminal is passed over. Closing it means the child has exited, so there
    is no read left to return, and `drain` reports the status it exited with.
    """
    os.killpg(os.getpgid(process.pid), signal.SIGINT)
    try:
        os.write(master, EMPTY_ANSWER.encode())
    except OSError:
        pass


#: Where an interrupt is delivered to a script started through
#: `run_interrupted`: during the planning session, or at the first answer the
#: script reads from its terminal.
DURING_THE_SESSION = "session"
AT_THE_FIRST_ANSWER = "answer"

#: A program that starts a harness script with an interrupt delivered where
#: `L5_TEST_INTERRUPT` names. Windows cannot send a test's child the interrupt
#: a terminal sends, so the interrupt arrives the way Python delivers one to
#: the code that was running when Ctrl-C was pressed: as `KeyboardInterrupt`
#: raised from that code. During the session, from the call that ran it, once
#: the session has done its work; at an answer, from the read of it. The
#: script then runs as the main module, as starting it by its path would.
INTERRUPTING = """\
import os, runpy, sys
from pathlib import Path

script = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(script.parents[1] / "orchestration"))
where = os.environ["L5_TEST_INTERRUPT"]
if where == "session":
    import launching

    session = launching.run_session

    def interrupted(*arguments, **options):
        session(*arguments, **options)
        raise KeyboardInterrupt

    launching.run_session = interrupted
else:
    class Interrupting:
        def __init__(self, stream):
            self._stream = stream

        def readline(self, *arguments):
            raise KeyboardInterrupt

        def __getattr__(self, name):
            return getattr(self._stream, name)

    sys.stdin = Interrupting(sys.stdin)
sys.argv = sys.argv[1:]
runpy.run_path(str(script), run_name="__main__")
"""


def run_interrupted(command: list[str], where: str, *, directory: Path,
                    env: dict, reply: str | None = None,
                    **options) -> subprocess.CompletedProcess:
    """Run `command` — an interpreter, a harness script and its arguments — at
    a terminal, with an interrupt delivered `where`.

    The counterpart, on every system, of starting the script on a pty and
    sending its process group the interrupt: the terminal is
    `conftest.run_at_a_terminal`'s, and the interrupt is raised where
    `INTERRUPTING` says. `directory` is where the program above is written.
    """
    program = directory / "interrupting.py"
    program.write_text(INTERRUPTING, encoding="utf-8")
    return conftest.run_at_a_terminal(
        [command[0], str(program), *command[1:]], reply=reply,
        env=dict(env, L5_TEST_INTERRUPT=where), **options)


def test_an_interrupt_during_the_session_still_commits_what_was_written_and_exits_as_interrupted(
        planning: Planning, tmp_path: Path):
    """The counterpart on every system of the pty case below that interrupts a
    live session: the interrupt is raised from the call that ran the session,
    once the session has written its artifact, and the approval waiting in
    the terminal approves and exits. The artifact is still committed and
    pushed, and the script exits with the interrupted status."""
    result = run_interrupted(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW, "add a thing"],
        DURING_THE_SESSION, directory=tmp_path, cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes(
            (".harness/stories/story-900.yaml", artifact()))),
        capture_output=True, text=True)

    assert result.returncode == plan_approval.INTERRUPTED_EXIT_CODE, \
        result.stdout + result.stderr
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]


def test_an_interrupt_at_the_approval_question_exits_as_interrupted_rather_than_dying_of_it(
        planning: Planning, tmp_path: Path):
    """The counterpart on every system of the pty case below that interrupts
    the script at its approval question: the interrupt is raised from the
    read of the answer, after the question was printed. The script exits with
    the interrupted status and says so."""
    result = run_interrupted(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW, "add a thing"],
        AT_THE_FIRST_ANSWER, directory=tmp_path, cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes(
            (".harness/stories/story-900.yaml", artifact()))),
        capture_output=True, text=True)

    said = result.stdout + result.stderr
    assert result.returncode == plan_approval.INTERRUPTED_EXIT_CODE, said
    # The read that was interrupted is the approval question's: it was asked.
    asked = said.index(plan_approval.question(plan_mandate.RECORDED_BY))
    assert "l5-plan: interrupted." in said[asked:], said


#: The keyword arguments by which a call to `subprocess.run` hands its child a
#: stream other than its parent's own. A child started without any of them
#: inherits all three of its parent's streams.
STREAM_KEYWORDS = frozenset({"stdin", "stdout", "stderr", "capture_output"})

LAUNCHING = HARNESS_ROOT / "orchestration" / "launching.py"


def streams_handed_over(source: str, function: str) -> set[str]:
    """The stream keywords `function`'s calls to `subprocess.run` pass."""
    from test_plan_run_offer import subprocess_run_keywords

    return set(subprocess_run_keywords(source, function)) & STREAM_KEYWORDS


def test_the_session_inherits_every_stream_and_the_classifying_turn_none_read_from_the_calls():
    """The planning interview is started with the streams l5-plan was given,
    and the classifying turn with streams of its own, as each call reads.

    The counterpart on Windows of the cases that observe it on a pty — there,
    `test_the_developers_terminal_is_the_sessions_terminal` and its sibling in
    tests/test_planning_declares_how_hard_it_thinks.py — which Windows cannot
    hand a child. The interview goes through `launching.run_session`, so what
    that call passes is what the session gets; it passes no stream at all, so
    the session inherits the developer's three. The control plants a capture
    in the same call and shows the reading reports it.
    """
    interview = conftest.function_source(L5_PLAN.read_text(encoding="utf-8"),
                                         "run_interview")
    assert "launching.run_session(" in interview
    launching_source = LAUNCHING.read_text(encoding="utf-8")
    assert streams_handed_over(launching_source, "run_session") == set()
    planted = launching_source.replace("cwd=cwd,", "cwd=cwd, stdout=subprocess.PIPE,", 1)
    assert planted != launching_source, "the session's call site has moved"
    assert streams_handed_over(planted, "run_session") == {"stdout"}

    assert streams_handed_over(L5_PLAN.read_text(encoding="utf-8"),
                               "choose_workflow") == {"stdin", "stdout", "stderr"}


# Observed on a pty, which Windows cannot hand a child. There the session
# handed every stream l5-plan was given is read from the calls, and l5-plan
# exiting on the session's own status is checked through a session at the
# stand-in terminal.
@conftest.skipped_on_windows(
    "tests/test_plan_commit.py"
    "::test_the_session_inherits_every_stream_and_the_classifying_turn_none_read_from_the_calls",
    "tests/test_plan_time_validation.py"
    "::test_a_session_that_added_nothing_still_says_so_and_exits_on_its_own_status")
def test_the_developers_terminal_is_the_sessions_terminal(planning: Planning):
    process, master = run_plan_on_a_pty(planning, L5_STUB_EXIT=7)
    status, _ = drain(process, master)

    assert status == 7
    assert planning.session()["tty"] == [True, True, True]


@conftest.skipped_on_windows(
    "tests/test_plan_commit.py"
    "::test_an_interrupt_during_the_session_still_commits_what_was_written_and_exits_as_interrupted")
def test_an_interrupt_still_commits_what_was_written_and_exits_as_interrupted(
        planning: Planning):
    """An interrupted session commits what it wrote, and the script exits with
    the status plan_approval declares for an interrupt.

    Both answers are in the terminal before the child is started, and nothing
    is written into it after the signal. What story-150 observed of this case,
    in the transcript rather than from the assertion that failed:

      * The stub does not sleep out the sleep it is given. The signal goes to
        the process group, so it reaches the stub too, and the stub dies of it
        immediately -- its own `KeyboardInterrupt` out of `time.sleep` is in
        the transcript. The sleep is here to keep the session alive long
        enough to be interrupted, and that is all it does.
      * Essentially the whole of this case's cost is spent *before* the signal,
        getting the session to the point where there is something to interrupt:
        the base refresh, the id reservation pushed to the remote, the
        worktree, the build-state link, the workflow load, the prompt render
        and the stub's own start. Measured at the signal, everything after it
        was a fraction of a second on every machine story-150 ran it on, quiet
        and loaded. A reader wondering where this case's time went should look
        above this line rather than at the sleep.
      * The script is started through `start_on_a_pty`, so it hears the
        signal however this suite was launched. A suite started with `&` from
        a script hands everything it starts SIGINT ignored; a script started
        straight from it would never hear the signal, and the case would run
        to `drain`'s deadline over a script that was simply waiting.
      * The answers never decide the status. `l5-plan` ends with
        `sys.exit(status or committing)`, and an interrupt sets that status to
        the interrupted exit code whatever the answers did. What they decide is whether there is a
        commit to assert about and whether the process finishes at all: with
        nothing in the terminal this invocation blocks at the approval question
        and never ends, which is a hang rather than a failure.
      * The status this asserts was once the script's alone to get wrong, and
        story-150 found it doing so: an interrupt arriving after the session
        had ended left `main` uncaught and the process died *by* the signal,
        which a shell shows as the same number as the interrupted exit code but
        which anything reading the return code sees as -SIGINT. That is repaired in the script, and the case
        below this one drives the repaired point.
    """
    process, master = run_plan_on_a_pty(
        planning,
        # The interrupted session's artifact is still committed and pushed.
        # This pty is a terminal, so the approval menu is asked and has to be
        # answered: since story-088 the plan is approved, which is what lets an
        # interrupted session's artifact be committed at all, and since
        # story-262 the answer is approve and exit, so no run starts. It waits
        # in the terminal from before the child exists, so no answer this
        # invocation needs is racing the signal that follows.
        reply=conftest.APPROVES,
        L5_STUB_WRITE=writes((".harness/stories/story-900.yaml", artifact())),
        # Longer than `drain`'s own deadline on purpose. The sleep is the
        # window the signal has to land in, and a window shorter than the
        # deadline lets a signal that never arrived look like a session that
        # finished its work: the script exits 0 and the case reports 0 against
        # the interrupted exit code beside a complete, untroubled log. Longer, a signal that does not
        # arrive is drained to its deadline and reported as the hang it is.
        L5_STUB_SLEEP=600,
    )
    # Reached by what the session said rather than by what it wrote, on the
    # idiom the case below already uses. The artifact is written *before* the
    # stub prints and sleeps, so a caller waiting on it is told the session
    # exists and nothing about whether it is still inside the sleep -- and a
    # machine that deschedules this process between the two spends the runway
    # the case depends on. This line is printed immediately before the sleep,
    # so hearing it is the session saying it is in the window.
    heard = wait_for_the_pty_to_say(master, "stub sleeping")
    os.killpg(os.getpgid(process.pid), signal.SIGINT)

    status, output = drain(process, master)

    assert status == plan_approval.INTERRUPTED_EXIT_CODE, heard + output
    assert planning.planned_paths() == [".harness/stories/story-900.yaml"]


@conftest.skipped_on_windows(
    "tests/test_plan_commit.py"
    "::test_an_interrupt_at_the_approval_question_exits_as_interrupted_rather_than_dying_of_it")
def test_an_interrupt_after_the_session_ends_exits_as_interrupted_rather_than_dying_of_it(
        planning: Planning):
    """The same end reached at a different moment, and the same status.

    The case above interrupts a live session. This one interrupts the script's
    own post-session work, which story-150 found to be the moment the script
    did not handle: the `try` around the session covered the session alone, so
    an interrupt arriving while `l5-plan` was committing, stamping, validating,
    publishing or waiting at one of its own questions left `main` through an
    uncaught `KeyboardInterrupt`, and the process died by the signal instead of
    exiting. `Popen.wait` reports that as -SIGINT, not as the interrupted exit
    code. A shell shows the same number for both ends, which is why it stood so
    long.

    The point is reached by what the script says rather than by waiting a
    chosen number of seconds: the stub writes and exits at once, nothing is
    put in the terminal before the signal, and the script therefore stops at
    the approval question and stays there. The question being printed is the
    script saying it is past the session and inside the work this case is
    about, so the signal lands where it is meant to on a machine of any speed.
    The empty answer `interrupt_at_the_question` puts behind the signal is
    what lets a signal that lands just before the script starts reading be
    acted on. It asks the question again and chooses nothing.
    """
    process, master = run_plan_on_a_pty(
        planning,
        L5_STUB_WRITE=writes((".harness/stories/story-900.yaml", artifact())),
    )
    heard = wait_for_the_pty_to_say(
        master, plan_approval.question(plan_mandate.RECORDED_BY))
    interrupt_at_the_question(process, master)

    status, output = drain(process, master)

    assert status == plan_approval.INTERRUPTED_EXIT_CODE, heard + output
    # The script exited rather than died, and said so: the line is what tells
    # a developer that what had already been committed and pushed stands and
    # that nothing below the interrupt was done.
    assert "l5-plan: interrupted." in heard + output


# --------------------------------------------------------------------------
# The pre-story texts, carried as committed fixtures.
# --------------------------------------------------------------------------


#: The two pre-story texts this module reads, carried as committed fixtures
#: rather than resolved out of this repository's commit graph.
PRE_STORY_FIXTURES = {
    "scripts/l5-plan": "l5-plan.at-story-023-baseline.py.txt",
    "prompts/planner.md": "prompts-planner.at-story-023-baseline.md.txt",
}


def pre_story_text(rel: str) -> str:
    """One repository file as it stood before this story's own run.

    story-029 folded this module's three private `git show` calls into
    `conftest.repository_file_at`, which resolved the same shared baseline they
    each resolved for themselves. story-053 moved where the text comes from:
    it is an *input* — an earlier version of a script or a template, read below
    beside today's — and resolving an input out of this repository's commit graph
    made it move whenever something was committed, renamed, squashed or
    rebased. Subject and strictness unchanged; the text is the same text,
    lifted from exactly that baseline and committed under
    `tests/history-fixtures/`.
    """
    return conftest.history_fixture(PRE_STORY_FIXTURES[rel])


# --------------------------------------------------------------------------
# What the source may and may not contain.
# --------------------------------------------------------------------------


def python_code(source: str) -> str:
    """The source with its comments and docstrings removed.

    Every scan below is a claim about what the *code* does, and a comment
    describing what the code no longer does — "no longer goes through
    os.execvp" — is not the code doing it. Stripping the prose is what makes
    the scan see the subject rather than the description of it; the controls
    beside each scan plant their violation in code, so the stripping cannot
    hide a real one.
    """
    tree = ast.parse(source)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list):
            node.body = [
                statement for statement in body
                if not (isinstance(statement, ast.Expr)
                        and isinstance(statement.value, ast.Constant)
                        and isinstance(statement.value.value, str))
            ] or [ast.Pass()]
    return ast.unparse(tree)


#: Ways of staging more than the paths handed in. `git add -A`, `--all` and
#: `add .` in either the argument-list or the shell-string spelling.
STAGING_VIOLATIONS = (
    re.compile(r"""add["'\s,]+["']?-A\b"""),
    re.compile(r"""add["'\s,]+["']?--all\b"""),
    re.compile(r"""add["'\s,]+["']?\.["'\s,)]"""),
    re.compile(r"""["']add["']\s*,\s*["']:/"""),
)


def staging_violations(source: str) -> list[str]:
    """Every way this source stages something other than the paths given it."""
    return [match.group(0) for pattern in STAGING_VIOLATIONS
            for match in pattern.finditer(source)]


@pytest.mark.parametrize("relative", sorted(STORY_SOURCE))
def test_the_story_stages_nothing_but_the_artifacts(relative: str):
    source = python_code(STORY_SOURCE[relative].read_text(encoding="utf-8"))
    assert staging_violations(source) == []


@pytest.mark.parametrize("planted", [
    '_git(target_root, "add", "-A")',
    '_git(target_root, "add", "--all")',
    '_git(target_root, "add", ".")',
    'subprocess.run("git add -A", shell=True)',
    '_git(target_root, "add", ":/")',
])
def test_the_staging_scan_reports_the_violations_it_exists_to_catch(planted: str):
    """The control for the scan above.

    Each spelling is planted into a copy of this story's own source and the
    same scanner is run over it, so a green scan means the source is clean
    rather than the scanner blind.
    """
    source = PLAN_COMMIT.read_text(encoding="utf-8")
    assert staging_violations(python_code(f"{source}\n{planted}\n")) != []


def test_the_committed_pathspec_comes_from_the_artifacts_and_nothing_else():
    """`git add` and `git commit` are handed the artifact paths, not a wildcard."""
    source = PLAN_COMMIT.read_text(encoding="utf-8")
    assert '"add", "--", *relative' in source
    assert '"commit", "-m", subject, "--", *relative' in source
    # Written with forward slashes on every system since story-279, so the
    # pathspec git is handed is the same on Windows as elsewhere.
    assert 'relative = tuple(a.relative_to(target_root).as_posix() for a in artifacts)' \
        in source


def git_calls(source: str) -> list[str]:
    """Every line of this source that runs git."""
    return [line.strip() for line in source.splitlines()
            if re.search(r"""["'\[]git\b""", line)]


def test_scripts_l5_plan_is_wiring_and_holds_no_git_logic():
    """The snapshot, commit, push and remote resolution live in orchestration.

    Since story-225 the commit and the push are reached through the approval
    module's wrappers, which the run-time approval calls too, and those
    wrappers are what call `plan_commit`; the snapshot is still the script's
    own call, because only planning has a session to snapshot around.

    The control below plants a git call into a copy of the script and shows
    the same reader reporting it.
    """
    source = python_code(L5_PLAN.read_text(encoding="utf-8"))
    assert git_calls(source) == []
    for name in ("snapshot", "new_artifacts"):
        assert f"plan_commit.{name}" in source
    approval = (HARNESS_ROOT / "orchestration" / "plan_approval.py").read_text(
        encoding="utf-8")
    for wrapper, name in (("commit", "commit_artifacts"), ("push", "push_commit")):
        assert f"plan_approval.{wrapper}(" in source
        assert f"plan_commit.{name}(" in conftest.function_source(approval, wrapper)
    planted = python_code(
        f'{L5_PLAN.read_text(encoding="utf-8")}\nsubprocess.run(["git", "add", "x"])\n')
    assert git_calls(planted) != []


def test_scripts_l5_plan_no_longer_execs():
    source = python_code(L5_PLAN.read_text(encoding="utf-8"))
    assert "execvp" not in source
    assert "subprocess.run(" in source
    # Control: the pre-story script, read at the same baseline, does exec —
    # so "execvp is absent" is a change rather than a word that was never here.
    old = pre_story_text("scripts/l5-plan")
    assert "execvp" in python_code(old)


# --------------------------------------------------------------------------
# One act, one mechanism.
# --------------------------------------------------------------------------


#: An instruction addressed to the agent reading the prompt, telling it to
#: commit. "l5-plan commits the artifact" and "Do not commit anything" are
#: statements about the harness, not instructions to commit, and the control
#: below shows the difference is one this scanner can actually see.
COMMIT_INSTRUCTIONS = (
    re.compile(r"(?im)^\s*(?:\d+\.\s*)?commit\b"),
    re.compile(r"(?i)\byou (?:must |should |then )?commit\b"),
    re.compile(r"(?i)\bcommit (?:that|the|this) (?:file|artifact|story)\b"),
)


def commit_instructions(text: str) -> list[str]:
    return [match.group(0) for pattern in COMMIT_INSTRUCTIONS
            for match in pattern.finditer(text)]


def test_the_planner_prompt_no_longer_asks_the_planner_to_commit():
    prompt = (HARNESS_ROOT / "prompts" / "planner.md").read_text(encoding="utf-8")
    assert commit_instructions(prompt) == []
    assert "l5-plan commits" in prompt

    # Control: the same scanner over the pre-story text of this same file,
    # read at the story's baseline. It told the planner to commit, and the
    # scanner says so.
    old = pre_story_text("prompts/planner.md")
    assert commit_instructions(old) != []


def test_no_other_prompt_asks_an_agent_to_commit_the_artifact():
    """The second mechanism must not survive somewhere else either.

    Since story-281 the sweep reads the prompts alone: what a script's comments
    and docstrings say is documentation prose, whose wording the testing
    standard says no test is needed to check.
    """
    candidates = sorted((HARNESS_ROOT / "prompts").glob("*.md"))
    assert len(candidates) > 5, "the sweep found almost nothing to sweep"
    offenders = {
        str(path.relative_to(HARNESS_ROOT)): found
        for path in candidates
        if (found := commit_instructions(path.read_text(encoding="utf-8")))
    }
    assert offenders == {}
    # Control: the same sweep over the same files with the pre-story planner
    # instruction planted into one of the prompts it swept.
    planted = "5. Commit that file, and only that file, on the branch you are on."
    assert commit_instructions(planted) != []
    host = candidates[0]
    assert commit_instructions(host.read_text(encoding="utf-8") + planted) != []


# --------------------------------------------------------------------------
# plan_commit's own decisions, without a session.
# --------------------------------------------------------------------------


def test_snapshot_of_a_stories_dir_that_does_not_exist_is_empty(tmp_path: Path):
    import plan_commit

    assert plan_commit.snapshot(tmp_path / "nothing-here") == frozenset()
    (tmp_path / "stories").mkdir()
    before = plan_commit.snapshot(tmp_path / "stories")
    (tmp_path / "stories" / "story-001.yaml").write_text("x", encoding="utf-8")
    assert plan_commit.new_artifacts(tmp_path / "stories", before) == \
        (tmp_path / "stories" / "story-001.yaml",)


def test_new_artifacts_ignores_a_file_that_was_only_edited(tmp_path: Path):
    import plan_commit

    stories = tmp_path / "stories"
    stories.mkdir()
    existing = stories / "story-001.yaml"
    existing.write_text("before", encoding="utf-8")
    before = plan_commit.snapshot(stories)
    existing.write_text("after, and longer than before", encoding="utf-8")

    assert plan_commit.new_artifacts(stories, before) == ()


def test_the_subject_falls_back_to_the_id_when_the_artifact_cannot_be_read(
        tmp_path: Path):
    import plan_commit

    broken = tmp_path / "story-905.yaml"
    broken.write_text("not: a: story\n\t?\n", encoding="utf-8")
    assert plan_commit.story_title(broken, HARNESS_ROOT) == ""
    assert plan_commit.commit_subject([broken], HARNESS_ROOT) == "Plan story-905"
