"""Independent validation for the revert check's baseline: kept by stage
(story-037), and taken afresh for each turn of the stage (story-270).

The subject is a *baseline*, so almost nothing here is asserted from source. A
target repository with a real pytest suite is built under tmp_path, fake stage
agents edit its working tree, and the coordinator is run. Whether an edit is
permitted is then whatever the suite does in a clone with that edit restored —
the same question the check asks, answered by running it.

story-037 keyed the baseline by stage alone and made a second capture merge
per path, first seen winning, so a re-entered stage was decided against what
it first found. story-270 reversed that choice for the revert check: its
baseline is now the reference a *turn* of the stage began with — taken
afresh, as a first capture, when a new turn begins (a retry, a correction or
repair pass entering the stage, a later entry reaching it) and kept across a
self-route or a resume that continues the turn. So a retry's unforced addition
to a file the stage repaired on the previous attempt is now refused and
undone, and the earlier repair stays. `before_this_story` reconstructs the
coordinator as it stood before story-270 — today's, with the one mark that
ends a turn removed, so every later invocation keeps the reference its first
turn began with — and the identical two-attempt run is driven through it,
where the addition is permitted. What story-037 kept still holds: the
directory is keyed by the declared name and the stage with no attempt in it,
and the capture function's per-path first-seen merge, which the suite census's
first-found baseline still uses, is asserted directly; `before_story_037`
reconstructs that function as it stood before story-037 for the controls that
need it.

Every absence asserted here carries a control:

  * "the retry's unforced addition is refused" sits beside the same run
    through the coordinator before this story, which permits it — so a check
    that refused everything could not produce both;
  * "the retry's reference holds what attempt 1 left" sits beside the same
    run's reference through the coordinator before this story, which holds
    what the stage first found;
  * "a capture does not overwrite what the baseline holds" sits beside a fresh
    capture into another run directory, which does see the edit, and beside a
    path new since the first capture, which the same call adds;
  * "the baseline path carries no attempt component" is paired with the
    pre-story-037 path built by the same function in that mutant, which does;
  * "a governed path present in the baseline is restored" sits beside the same
    clone built from a baseline lacking that path, which *deletes* it and
    returns the opposite verdict;
  * "the resumed stage captures nothing new" is paired with a fresh capture
    taken at the moment of the resume, which holds the changed content, and
    with the same resume through a coordinator in which every invocation
    begins a turn, which then has nothing to decide;
  * "a path beneath a create restriction inside a confinement is captured" is
    paired with the single listing the capture used to make over the same
    pathspecs, which leaves it out, and with the run through a coordinator
    making that listing, which deletes the path instead of restoring it;
  * "the baseline is not in state.json" is paired with the run directory that
    does hold it.

Nothing here invokes a model: every run goes through a fake agent runner and
every clone source is a local filesystem path.
"""
import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import STORY, first_retry_route, load_mutant
import conftest

import command_words
import harness_config
import schema_validator
import story_coordinator
from agent_runner import AgentResult

REPO_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATION = REPO_ROOT / "orchestration"
COORDINATOR_REL = "orchestration/story_coordinator.py"
COORDINATOR_PATH = REPO_ROOT / COORDINATOR_REL

#: The tests directory the target below configures, and the prefix the writing
#: stage declares it may not create. Written once so the config and the
#: declaration cannot drift apart, and written resolved rather than as the
#: `{{tests_dir}}` token a deployed definition carries: several cases here call
#: `capture_stage_baseline` with the declaration directly, outside the load
#: that expands tokens.
TESTS_DIR = "tests/"

#: The workflow these runs execute, assembled by the builder in
#: `tests/conftest.py` rather than resolved out of what this repository
#: deploys. story-048 made the change: the subject here is *the pre-stage
#: baseline* — when it is captured, what it holds, how a re-capture merges and
#: what the revert check decides against it — and the stage list is an input to
#: that question. What the baseline mechanism needs is a stage declaring a
#: revert check over a governed prefix and a stage that writes into that
#: prefix, which is what is built here; how many stages this repository happens
#: to deploy has nothing to say about any of it.
WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        schemas={conftest.CHANGED_FILES: "changed-files"},
        may_not_create=(TESTS_DIR,),
        revert_check={"result": "revert-check-result.json",
                      "baseline": "stage-baseline"}),
    conftest.workflow_stage(
        outputs=(conftest.TEST_RESULTS, conftest.TESTER_CHANGED_FILES),
        changed_files=conftest.TESTER_CHANGED_FILES,
        schemas={conftest.TEST_RESULTS: "test-results",
                 conftest.TESTER_CHANGED_FILES: "changed-files"}),
    conftest.workflow_stage(
        outputs=(conftest.DOCUMENTATION_REPORT,
                 conftest.DOCUMENTER_CHANGED_FILES),
        changed_files=conftest.DOCUMENTER_CHANGED_FILES,
        schemas={conftest.DOCUMENTER_CHANGED_FILES: "changed-files"}),
    conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE,
        outputs=(conftest.VERIFICATION_RESULT,),
        schemas={conftest.VERIFICATION_RESULT: "verification-result",
                 conftest.RETRY_GUIDANCE: "retry-guidance"},
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    #: Named so that it shares no substring with the baseline directory the
    #: first stage declares above. story-069 made state.json record the name of
    #: the workflow a run loaded, so a fixture workflow named after the baseline
    #: would put that token into state.json without the baseline ever being
    #: recorded there -- and the absence asserted below would redden for a
    #: reason that has nothing to do with what it watches. The guard that keeps
    #: the two names disjoint sits beside that assertion.
    name="pre-stage-capture-workflow",
)
STAGE_NAMES = [stage["name"] for stage in WORKFLOW["stages"]]
WRITING, VALIDATING, DOCUMENTING, VERIFYING = STAGE_NAMES
IMPLEMENTER_STAGE = WORKFLOW["stages"][0]

#: Both names are read off the declaration, never spelled here, for the same
#: reason the coordinator may not spell them.
DECLARATION = IMPLEMENTER_STAGE["revert_check"]
ARTIFACT = DECLARATION["result"]
BASELINE = DECLARATION["baseline"]
PREFIX = IMPLEMENTER_STAGE["may_not_create"][0]

SCHEMA_STEM = "revert-check-result"

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}
FAIL = {
    "status": "failed",
    "blocking_issues": [{
        "severity": "high",
        "issue": "the validation written this run does not hold",
        "location": "tests/",
        "required_behavior": "the suite passes",
    }],
    "unverified": [],
    "retry_recommended": True,
    "retry_target": first_retry_route(WORKFLOW)[0],
}

TEST_COMMAND = command_words.join([sys.executable, "-m", "pytest", "tests", "-q",
                                   "-p", "no:cacheprovider"])

CONFIG = f"""\
workflow: {WORKFLOW['name']}
branch_prefix: story/
permission_mode: acceptEdits
stories_dir: .harness/stories
runs_dir: .harness/runs
logs_dir: .harness/logs
standards_dir: .harness/standards
architecture_docs:
  - .harness/docs/ARCHITECTURE.md
test_command: {TEST_COMMAND}
tests_dir: {TESTS_DIR}
""" + conftest.INSPECTION_SWITCHED_OFF

# --------------------------------------------------------------------------
# The target repository: a real module and a real suite over it.
# --------------------------------------------------------------------------

APP_AT_HEAD = '''\
def greet(name):
    return f"hello, {name}"
'''

#: The rename attempt 1 makes. The pre-existing test cannot survive it, so the
#: test edit that accompanies it is forced.
APP_RENAMED = '''\
def salute(name):
    return f"hello, {name}"
'''

APP_ADDITIVE = APP_AT_HEAD + '''

def shout(name):
    return greet(name).upper()
'''

TEST_APP_AT_HEAD = '''\
from app import greet


def test_greet():
    assert greet("world") == "hello, world"
'''

TEST_APP_REPAIRED = '''\
from app import salute


def test_greet():
    assert salute("world") == "hello, world"
'''

#: Coverage nothing forced, appended by attempt 2 on top of attempt 1's repair.
#: It passes against the tree as attempt 1 left it and as attempt 2 leaves it,
#: so reverting *it alone* costs nothing — which is why, judged against what
#: attempt 2's turn found, it is refused, and why story-036 read the same
#: refusal as forced work thrown away before story-037 decided a retry against
#: what the stage first found.
FREE_COVERAGE = '''

def test_salute_again():
    assert salute("again") == "hello, again"
'''

TEST_APP_WITH_FREE_COVERAGE = TEST_APP_REPAIRED + FREE_COVERAGE

TESTS_CONFTEST_AT_HEAD = '''\
import pytest
'''

#: An unused fixture: appended to tests/conftest.py it is an edit nothing
#: forced, on a path attempt 1 never touched.
TESTS_CONFTEST_WITH_FIXTURE = TESTS_CONFTEST_AT_HEAD + '''

@pytest.fixture
def unused():
    return 42
'''

#: The file the tester creates during the run, in its broken form: the case a
#: governed path first appearing *between* two invocations of the implementer
#: reduces to.
TEST_NEW_BROKEN = '''\
from app import shout


def test_shout():
    assert shout("world") == "hello, world"
'''

TEST_NEW_REPAIRED = '''\
from app import shout


def test_shout():
    assert shout("world") == "HELLO, WORLD"
'''

ROOT_CONFTEST = '''\
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
'''


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, payload) -> None:
    write(path, json.dumps(payload, indent=2) + "\n")


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, check=check)


@pytest.fixture
def target(tmp_path: Path) -> Path:
    """A target repository whose configured test command is a real suite."""
    root = tmp_path / "suite-target"
    for sub in (".harness/standards", ".harness/stories", ".harness/runs",
                ".harness/logs", ".harness/docs"):
        (root / sub).mkdir(parents=True)
    write(root / ".harness" / "config.yaml", CONFIG)
    write(root / ".harness" / "stories" / "story-001.yaml", STORY)
    write(root / ".harness" / "standards" / "coding.md", "# Coding\n- simple\n")
    write(root / ".harness" / "standards" / "testing.md", "# Testing\n- test it\n")
    write(root / ".harness" / "docs" / "ARCHITECTURE.md", "# Architecture\n")
    write(root / "conftest.py", ROOT_CONFTEST)
    write(root / "src" / "app.py", APP_AT_HEAD)
    write(root / "tests" / "conftest.py", TESTS_CONFTEST_AT_HEAD)
    write(root / "tests" / "test_app.py", TEST_APP_AT_HEAD)
    write(root / ".gitignore", ".pytest_cache/\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=root, check=True)
    return root


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    """A harness root carrying the definition built above, so a converted case
    drives a real coordinator loading a real file."""
    return conftest.materialize_workflow(WORKFLOW, tmp_path / "baseline-harness")


# --------------------------------------------------------------------------
# The stage edits, each paired with the record that describes it.
# --------------------------------------------------------------------------

NO_CHANGES = {"modified": [], "created": [], "deleted": []}


def unchanged(root: Path, run_dir: Path) -> dict:
    return dict(NO_CHANGES)


def module_only(root: Path, run_dir: Path) -> dict:
    """An implementer change naming no path under the governed prefix."""
    write(root / "src" / "app.py", APP_ADDITIVE)
    return {"modified": ["src/app.py"], "created": [], "deleted": []}


def forced_repair(root: Path, run_dir: Path) -> dict:
    """Attempt 1: a rename the pre-existing test cannot survive, and its repair."""
    write(root / "src" / "app.py", APP_RENAMED)
    write(root / "tests" / "test_app.py", TEST_APP_REPAIRED)
    return {"modified": ["src/app.py", "tests/test_app.py"], "created": [],
            "deleted": []}


def appends_free_coverage(root: Path, run_dir: Path) -> dict:
    """Attempt 2: more of the same governed file, and nothing forced this time.

    This is story-036's shape reduced: a retry that edits a file it also edited
    on the previous attempt.
    """
    write(root / "tests" / "test_app.py", TEST_APP_WITH_FREE_COVERAGE)
    return {"modified": ["tests/test_app.py"], "created": [], "deleted": []}


def appends_an_unused_fixture(root: Path, run_dir: Path) -> dict:
    """Attempt 2 on a governed path attempt 1 never touched, unforced."""
    write(root / "tests" / "conftest.py", TESTS_CONFTEST_WITH_FIXTURE)
    return {"modified": ["tests/conftest.py"], "created": [], "deleted": []}


def creates_the_broken_new_test(root: Path, run_dir: Path) -> dict:
    """The tester writes a governed file this run, and gets it wrong.

    Untracked and uncommitted for the whole of the run: the coordinator commits
    once, at _complete.
    """
    write(root / "tests" / "test_new.py", TEST_NEW_BROKEN)
    return {"modified": [], "created": ["tests/test_new.py"], "deleted": []}


def repairs_the_new_test(root: Path, run_dir: Path) -> dict:
    """The retried implementer fixes the file the tester wrote this run."""
    write(root / "tests" / "test_new.py", TEST_NEW_REPAIRED)
    return {"modified": ["tests/test_new.py"], "created": [], "deleted": []}


class Runner:
    """A fake agent runner: each stage writes its artifacts, and a stage
    holding an edit also makes that edit in the target's working tree.

    `edits` maps a stage to the list of edits it makes, one per invocation; the
    last entry repeats. `verdicts` is the verifier's, read the same way.
    `interrupt` names a stage invocation after which the runner raises, which
    is how a run is left with status running for the resume case below.
    """

    def __init__(self, target_root: Path, edits: dict | None = None,
                 verdicts: list | None = None, interrupt: tuple | None = None,
                 story_id: str = "story-001"):
        self.target_root = target_root
        self.run_dir = conftest.run_dir_for(target_root, story_id)
        self.edits = edits or {}
        self.verdicts = verdicts or [PASS]
        self.interrupt = interrupt
        self.calls: list[str] = []

    def _nth(self, sequence: list, index: int):
        return sequence[min(index, len(sequence) - 1)]

    def _record(self, stage: str, tree: Path) -> dict:
        seen = self.calls.count(stage) - 1
        edit = self._nth(self.edits.get(stage, [unchanged]), seen)
        return edit(tree, self.run_dir)

    def __call__(self, prompt, *, stage, cwd=None, log_path=None,
                 permission_mode=None, model=None, allowed_tools=None, max_budget_usd=None, run_dir=None):
        self.calls.append(stage)
        # The tree the stage was invoked in, which since story-117 is the run's
        # worktree rather than the tree the run was invoked from — and it is
        # the tree the stage baseline is captured over.
        tree = Path(cwd) if cwd else Path(self.target_root)
        if stage == WRITING:
            write_json(self.run_dir / conftest.CHANGED_FILES,
                       self._record(stage, tree))
            write(self.run_dir / conftest.IMPLEMENTATION_SUMMARY, "Did it.\n")
        elif stage == VALIDATING:
            record = self._record(stage, tree)
            write_json(self.run_dir / conftest.TEST_RESULTS, {
                "status": "passed", "tests_written": 1, "tests_run": 2,
                "tests_passed": 2, "tests_failed": 0, "failures": [],
            })
            write_json(self.run_dir / conftest.TESTER_CHANGED_FILES, record)
        elif stage == VERIFYING:
            seen = self.calls.count(stage) - 1
            write_json(self.run_dir / conftest.VERIFICATION_RESULT,
                       self._nth(self.verdicts, seen))
        elif stage == DOCUMENTING:
            write(self.run_dir / conftest.DOCUMENTATION_REPORT, "Nothing.\n")
            write_json(self.run_dir / conftest.DOCUMENTER_CHANGED_FILES,
                       {"modified": [], "created": [], "deleted": []})
        if self.interrupt == (stage, self.calls.count(stage)):
            raise KeyboardInterrupt(f"{stage} interrupted")
        return AgentResult(ok=True, result_text=f"{stage} done")


def run_dir_of(target_root: Path, story_id: str = "story-001") -> Path:
    return conftest.run_dir_for(target_root, story_id)


def worked_in(target_root: Path, story_id: str = "story-001") -> Path:
    """The tree the run worked in, which is what a stage edited and a revert
    undid.

    Since story-117 that is a worktree of its own rather than the checkout the
    run was invoked from, so a reader that looked in the invoked tree would
    find what it always held and report a stage that never ran.
    """
    return conftest.run_root_for(Path(target_root), story_id)


def state_of(target_root: Path) -> dict:
    return json.loads((run_dir_of(target_root) / "state.json").read_text())


def record_of(target_root: Path, artifact: str = ARTIFACT) -> dict:
    return json.loads((run_dir_of(target_root) / artifact).read_text())


def evidence(target_root: Path) -> tuple[str, str]:
    run_dir = run_dir_of(target_root)
    return ((run_dir / "events.log").read_text(),
            (run_dir / "escalation-summary.md").read_text())


def run(target_root: Path, harness: Path, edits: dict | None = None,
        verdicts: list | None = None, interrupt: tuple | None = None,
        coordinator=story_coordinator) -> tuple[int, Runner]:
    """One run, through the real coordinator or through a mutant of it."""
    runner = Runner(target_root, edits, verdicts, interrupt)
    code = coordinator.run_story("story-001", harness, target_root, runner)
    return code, runner


def baseline_at(target_root: Path, stage: str = WRITING) -> Path:
    """The baseline the coordinator captured for one stage."""
    return story_coordinator.stage_baseline_dir(
        run_dir_of(target_root), BASELINE, stage)


def capture(target_root: Path, scratch: Path, prefix: str = PREFIX,
            stage: str = WRITING, accounted_for: set | None = None) -> Path:
    """Capture a baseline the way the coordinator captures one, into scratch.

    `accounted_for` is what another stage's changed-files record names, which
    story-036 made the merge's admission rule: a re-capture adds a path only
    when another stage accounts for it. A caller passing nothing states that no
    other stage recorded anything, which is a first capture's situation.
    """
    return story_coordinator.capture_stage_baseline(
        scratch, target_root, BASELINE, stage, [prefix],
        accounted_for=accounted_for or set())


def contents_of(directory: Path) -> dict:
    """Every file the baseline holds, keyed by its repository-relative path."""
    return {path.relative_to(directory).as_posix(): path.read_text()
            for path in sorted(directory.rglob("*")) if path.is_file()}


# --------------------------------------------------------------------------
# Two reconstructions, each built out of today's source rather than loaded from
# git history, because a coordinator recovered from history runs against
# today's workflow, schemas and config and stops running as soon as any of
# those legitimately changes — which is why `conftest.load_mutant` takes a
# working-tree path.
#
# `before_story_037` puts back what story-037 removed from the capture
# function and the directory it keys: the attempt component of the baseline
# path, and the capture-once early exit that returned an existing directory
# untouched. Only those functions are called on it; its stage loop is never
# run.
#
# `before_this_story` puts back the reference story-270 replaced: the one mark
# that ends a stage's turn is removed, so no turn ever ends and every later
# invocation of a stage keeps the reference its first turn began with — the
# stage-keyed, first-found baseline story-037 chose.
# --------------------------------------------------------------------------

NEW_DIR_SIGNATURE = \
    "def stage_baseline_dir(run_dir: Path, baseline: str, stage_name: str) -> Path:"
OLD_DIR_SIGNATURE = (
    "def stage_baseline_dir(\n"
    "    run_dir: Path, baseline: str, stage_name: str, attempt: int\n"
    ") -> Path:"
)

NEW_DIR_RETURN = "    return run_dir / baseline / stage_name\n"
OLD_DIR_RETURN = '    return run_dir / baseline / f"{stage_name}-attempt-{attempt}"\n'

NEW_CAPTURE_SIGNATURE = """def capture_stage_baseline(
    run_dir: Path,
    target_root: Path,
    baseline: str,
    stage_name: str,
    prefixes: list[str],
    *,
    accounted_for: set[str],
) -> Path:"""
OLD_CAPTURE_SIGNATURE = """def capture_stage_baseline(
    run_dir: Path,
    target_root: Path,
    baseline: str,
    stage_name: str,
    attempt: int,
    prefixes: list[str],
) -> Path:"""

#: Re-anchored by story-256, which routed the directory's making through the
#: coordinator's helper that names a directory it cannot make, and which reads
#: whether a capture is a re-capture through the helper that marks a capture in
#: progress. The mutation's meaning is unchanged: it puts back the attempt
#: keying and the capture-once return.
NEW_CAPTURE_HEAD = """    directory = stage_baseline_dir(run_dir, baseline, stage_name)
    recapture = _capture_begun(run_dir, baseline, stage_name)
    _make_directory(directory)
"""
OLD_CAPTURE_HEAD = """    directory = stage_baseline_dir(run_dir, baseline, stage_name, attempt)
    if directory.exists():
        return directory
    directory.mkdir(parents=True)
"""

#: Re-indented by story-106, which made the capture take one listing over
#: every pathspec asked for instead of one listing per pathspec — a
#: confinement's pathspecs are the whole tree and a subtraction from it, and
#: unioning per-pathspec listings would add back exactly what the subtraction
#: removed. The loop body lost a level of nesting with the outer loop, and the
#: mutation's meaning is unchanged: it takes away the first-seen rule and the
#: authorship narrowing this module's story added.
NEW_FIRST_SEEN = """        destination = directory / rel
        if destination.exists():
            continue
        if recapture and rel not in accounted_for:
            continue
"""
OLD_FIRST_SEEN = """        destination = directory / rel
"""

STORY_037_SUBSTITUTIONS = (
    (NEW_DIR_SIGNATURE, OLD_DIR_SIGNATURE),
    (NEW_DIR_RETURN, OLD_DIR_RETURN),
    (NEW_CAPTURE_SIGNATURE, OLD_CAPTURE_SIGNATURE),
    (NEW_CAPTURE_HEAD, OLD_CAPTURE_HEAD),
    (NEW_FIRST_SEEN, OLD_FIRST_SEEN),
)


def before_story_037(tmp_path: Path):
    """Today's capture function and baseline directory with the attempt
    keying and capture-once put back. Only those two functions are called on
    it: the stage loop still calls them with today's arguments, so it is
    never run."""
    return load_mutant(COORDINATOR_PATH, list(STORY_037_SUBSTITUTIONS),
                       name="coordinator_before_story_037", tmp_path=tmp_path)


#: The stage loop's one marking of a stage's turn as ended.
TURN_ENDS = "        end_turn(run_dir, name)\n"

#: The stage loop's question whether an invocation begins a new turn.
BEGINS_A_TURN = "if turn_has_ended(run_dir, name):"


def before_this_story(tmp_path: Path):
    """Today's coordinator with no turn ever ending: every later invocation of
    a stage keeps the reference its first turn began with."""
    return load_mutant(COORDINATOR_PATH, [(TURN_ENDS, "")],
                       name="coordinator_whose_turns_never_end",
                       tmp_path=tmp_path)


def beginning_a_turn_every_time(tmp_path: Path):
    """Today's coordinator with every invocation beginning a turn, a resume
    re-entering a stopped turn included."""
    return load_mutant(COORDINATOR_PATH, [(BEGINS_A_TURN, "if True:")],
                       name="coordinator_beginning_a_turn_every_time",
                       tmp_path=tmp_path)


#: The run shape story-036 escalated on, reduced: the implementer edits a
#: governed file on attempt 1 and edits it further on attempt 2.
TWO_ATTEMPT_SHAPE = {WRITING: [forced_repair, appends_free_coverage]}


# --------------------------------------------------------------------------
# A retry is a turn of its own: its unforced addition is refused, and the
# repair the previous attempt made stays
# --------------------------------------------------------------------------


def test_the_retrys_unforced_addition_to_a_file_it_repaired_is_refused_and_the_repair_stays(
    target, harness_root,
):
    """Attempt 1 renames the module and repairs the test the rename broke;
    attempt 2 appends coverage nothing forced to that same test file. The
    retry's turn is judged against what that turn found — attempt 1's repair —
    so reverting the addition leaves the suite passing, the addition is
    refused and undone, and the tree keeps the repair.

    The control is the test beneath: the identical run through the
    coordinator before this story permits the addition.
    """
    code, runner = run(target, harness_root, TWO_ATTEMPT_SHAPE, [FAIL, PASS])

    assert code == 0
    assert state_of(target)["status"] == "completed"
    assert runner.calls == [*STAGE_NAMES, *STAGE_NAMES]

    record = record_of(target)
    assert record["ran"] is True
    assert record["permitted"] is False
    assert record["exit_code"] == 0          # the suite passed with it reverted
    assert record["paths"] == ["tests/test_app.py"]
    assert record["reverted"]["restored"] == ["tests/test_app.py"]
    assert (worked_in(target) / "tests" / "test_app.py").read_text() \
        == TEST_APP_REPAIRED


def test_before_this_story_the_retrys_unforced_addition_was_permitted(
    target, harness_root, tmp_path,
):
    """The same run through the coordinator as it stood before story-270: the
    retry is decided against what the stage first found, so the revert takes
    attempt 1's repair with attempt 2's addition, the suite fails, and the
    addition rides along with the repair it sits beside."""
    code, runner = run(target, harness_root, TWO_ATTEMPT_SHAPE, [FAIL, PASS],
                       coordinator=before_this_story(tmp_path))

    assert code == 0
    assert runner.calls == [*STAGE_NAMES, *STAGE_NAMES]
    record = record_of(target)
    assert record["permitted"] is True
    assert record["exit_code"] != 0          # the suite failed with it reverted
    assert record["paths"] == ["tests/test_app.py"]
    assert "reverted" not in record
    assert (baseline_at(target) / "tests" / "test_app.py").read_text() \
        == TEST_APP_AT_HEAD
    assert (worked_in(target) / "tests" / "test_app.py").read_text() \
        == TEST_APP_WITH_FREE_COVERAGE


def test_the_baseline_that_decision_was_made_against_holds_what_the_retrys_turn_found(
    target, harness_root,
):
    """What the check decided against, read off the run directory: the content
    the governed path held as the retry's turn began — attempt 1's repair —
    not what the stage held before its first invocation. The control is the
    test above, whose reference through the coordinator before this story
    holds the content from before attempt 1."""
    assert run(target, harness_root, TWO_ATTEMPT_SHAPE, [FAIL, PASS])[0] == 0

    captured = baseline_at(target) / "tests" / "test_app.py"
    assert captured.read_text() == TEST_APP_REPAIRED
    assert captured.read_text() != TEST_APP_AT_HEAD


def test_a_retry_editing_a_path_it_did_not_touch_before_is_still_refused(
    target, harness_root,
):
    """The same two-attempt run, with attempt 2's unforced edit landing on a
    governed path attempt 1 never touched. The retry's reference holds that
    path at what attempt 1 left it as — which is also what the stage first
    found — so reverting costs nothing, the suite passes, and the edit is
    refused and undone: a retry's unforced edit is refused whichever file it
    lands in.
    """
    code, runner = run(target, harness_root,
                       {WRITING: [forced_repair, appends_an_unused_fixture]},
                       [FAIL, PASS])

    assert code == 0
    assert runner.calls == [*STAGE_NAMES, *STAGE_NAMES]

    record = record_of(target)
    assert record["ran"] is True
    assert record["permitted"] is False
    assert record["paths"] == ["tests/conftest.py"]
    assert record["reverted"]["restored"] == ["tests/conftest.py"]
    assert (worked_in(target) / "tests" / "conftest.py").read_text() \
        == TESTS_CONFTEST_AT_HEAD


# --------------------------------------------------------------------------
# A governed path that first appears between two invocations of the stage
# --------------------------------------------------------------------------

#: The implementer's first invocation touches no governed path; the tester then
#: creates one; the retried implementer repairs it. The path exists in neither
#: HEAD nor the stage's first capture.
BETWEEN_ATTEMPTS_SHAPE = {
    WRITING: [module_only, repairs_the_new_test],
    VALIDATING: [creates_the_broken_new_test, unchanged],
}


def test_a_path_created_between_two_invocations_is_captured_at_what_it_met(
    target, harness_root,
):
    """The file the tester created after the implementer's first invocation is
    in the reference the retry's turn began with, at the content the tester
    left, and the check decides the retry's repair of it as permitted —
    restored rather than deleted. Since story-270 the retry's reference is a
    capture of its own rather than a merge into the first one, and the stage's
    one baseline directory holds it.

    The control is the file attempt 1 did not touch, which the same reference
    holds at the content it has always had: the capture added the new path
    without disturbing one already there.
    """
    code, _ = run(target, harness_root, BETWEEN_ATTEMPTS_SHAPE, [FAIL, PASS])
    assert code == 0

    baseline = baseline_at(target)
    assert (baseline / "tests" / "test_new.py").read_text() == TEST_NEW_BROKEN
    assert (baseline / "tests" / "test_app.py").read_text() == TEST_APP_AT_HEAD

    record = record_of(target)
    assert record["ran"] is True
    assert record["permitted"] is True
    assert record["paths"] == ["tests/test_new.py"]

    # It had no version at HEAD for the whole of the run: HEAD^ is where the
    # run started, and the run's own commit is _complete's, made after the
    # check had already decided. The control is the path that did have one.
    # Asked of the tree the run worked in, which since story-117 is a worktree
    # of its own: the run's commit is on its branch there, and the invoked
    # checkout has no second commit for `HEAD^` to name.
    tree = worked_in(target)
    assert git(tree, "cat-file", "-e", "HEAD^:tests/test_new.py",
               check=False).returncode != 0
    assert git(tree, "cat-file", "-e", "HEAD^:tests/test_app.py",
               check=False).returncode == 0


def test_reusing_the_earlier_capture_whole_would_have_deleted_that_path(
    target, tmp_path,
):
    """The control for the test above, and the reason the retry's reference
    is taken when its turn begins.

    A baseline taken before the tester created the file — which is what
    reusing the earlier attempt's capture wholesale would have handed the
    check — does not hold `tests/test_new.py`, so `_build_clone` *deletes* it
    rather than restoring it, and the suite then passes: the same repair the
    later capture permits would be refused.
    """
    module_only(target, run_dir_of(target))
    stale = capture(target, tmp_path / "before-the-tester")
    created = creates_the_broken_new_test(target, run_dir_of(target))["created"]
    merged = capture(target, tmp_path / "after-the-tester",
                     accounted_for=set(created))
    repairs_the_new_test(target, run_dir_of(target))

    assert not (stale / "tests" / "test_new.py").exists()
    assert (merged / "tests" / "test_new.py").read_text() == TEST_NEW_BROKEN

    deleting = story_coordinator.run_clean_clone(
        target, TEST_COMMAND, None, tmp_path / "deleting",
        revert=["tests/test_new.py"], baseline=stale)
    restoring = story_coordinator.run_clean_clone(
        target, TEST_COMMAND, None, tmp_path / "restoring",
        revert=["tests/test_new.py"], baseline=merged)

    assert deleting.ran is True and deleting.exit_code == 0      # escalates
    assert restoring.ran is True and restoring.exit_code != 0    # permits
    assert not (Path(deleting.clone_path) / "tests" / "test_new.py").exists()
    assert (Path(restoring.clone_path) / "tests" / "test_new.py").read_text() \
        == TEST_NEW_BROKEN


# --------------------------------------------------------------------------
# A capture never overwrites what the baseline already holds
#
# The capture function's own rule, asserted on the function. Since story-270
# the revert check's reference is captured into a directory emptied when its
# turn begins, so every capture of it is a first capture; the per-path merge
# below is what keeps the suite census's baseline what the stage first found.
# --------------------------------------------------------------------------


def test_a_second_capture_keeps_what_the_first_recorded_and_adds_what_is_new(
    target, tmp_path,
):
    """Both halves of first-seen-wins, in one call.

    The control is a fresh capture into a run directory holding no baseline for
    this stage, which does see the edit — so the preservation above is the
    first-seen rule rather than a capture that has stopped reading the tree.
    """
    scratch = tmp_path / "run"
    first = capture(target, scratch)
    assert (first / "tests" / "test_app.py").read_text() == TEST_APP_AT_HEAD
    assert not (first / "tests" / "test_new.py").exists()

    forced_repair(target, run_dir_of(target))
    created = creates_the_broken_new_test(target, run_dir_of(target))["created"]
    again = capture(target, scratch, accounted_for=set(created))

    assert again == first
    assert (again / "tests" / "test_app.py").read_text() == TEST_APP_AT_HEAD
    assert (again / "tests" / "test_new.py").read_text() == TEST_NEW_BROKEN

    fresh = capture(target, tmp_path / "fresh")
    assert (fresh / "tests" / "test_app.py").read_text() == TEST_APP_REPAIRED


def test_the_pre_story_capture_would_have_dropped_the_path_new_since_the_first(
    target, tmp_path,
):
    """The control for the adding half above, which is the half a wholesale
    reuse of the earlier capture gets wrong.

    The capture before story-037 returned an existing directory untouched, so
    the same two calls against the same directory leave `tests/test_new.py`
    out of the baseline entirely — and a governed path the baseline does not
    hold is deleted in the clone rather than restored.
    """
    coordinator = before_story_037(tmp_path)
    scratch = tmp_path / "run"

    def pre_story_capture() -> Path:
        return coordinator.capture_stage_baseline(
            scratch, target, BASELINE, WRITING, 1, [PREFIX])

    first = pre_story_capture()
    assert (first / "tests" / "test_app.py").read_text() == TEST_APP_AT_HEAD

    creates_the_broken_new_test(target, run_dir_of(target))
    again = pre_story_capture()

    assert again == first
    assert not (again / "tests" / "test_new.py").exists()
    # The control on the control: today's capture, over the same tree and the
    # same directory, does add it.
    assert (capture(target, tmp_path / "today") / "tests"
            / "test_new.py").read_text() == TEST_NEW_BROKEN


def test_today_neither_function_accepts_the_attempt_the_pre_story_ones_required(
    target, tmp_path,
):
    """The behavioural form of story-037's signature change: the call before
    it, made with the attempt argument it required, is a TypeError today.

    The control is the same call against the pre-story-037 reconstruction,
    which accepts it — so the rejection below is about today's signature
    rather than about a call that was malformed either way.
    """
    coordinator = before_story_037(tmp_path)
    assert coordinator.capture_stage_baseline(
        tmp_path / "before", target, BASELINE, WRITING, 1, [PREFIX]).is_dir()
    assert coordinator.stage_baseline_dir(tmp_path / "before", BASELINE,
                                          WRITING, 1).name.endswith("-1")

    with pytest.raises(TypeError):
        story_coordinator.capture_stage_baseline(
            tmp_path / "now", target, BASELINE, WRITING, 1, [PREFIX])
    with pytest.raises(TypeError):
        story_coordinator.stage_baseline_dir(tmp_path / "now", BASELINE,
                                            WRITING, 1)


def test_the_captured_set_is_still_tracked_plus_untracked_under_the_prefix(
    target, tmp_path,
):
    """A file created earlier in the run and never committed is still captured.

    The control is the tracked listing, which does not contain it: a capture
    built on `--cached` alone would have held nothing for that path, and the
    restore would have deleted it.
    """
    creates_the_broken_new_test(target, run_dir_of(target))
    baseline = capture(target, tmp_path / "run")

    assert set(contents_of(baseline)) == {
        "tests/conftest.py", "tests/test_app.py", "tests/test_new.py"}
    tracked = git(target, "ls-files", "--", PREFIX).stdout.split()
    assert "tests/test_new.py" not in tracked
    assert "tests/test_app.py" in tracked


# --------------------------------------------------------------------------
# What a confinement asks the capture for
#
# A create restriction is governed at or beneath each prefix and asks for
# that. A confinement is governed everywhere *else* and asks for the
# repository minus the prefixes it names — which is what brings a baseline
# with it, and the half a create restriction's baseline never had to cover.
#
# The pair below is the whole of the difference: the same stage, the same
# revert-check declaration, the same prefix, and the request under each sense
# read off `stage_baseline_requests` rather than composed here.
# --------------------------------------------------------------------------


def declaring(sense: str, prefix: str = PREFIX) -> dict:
    """A stage declaring the revert check and one restriction of `sense`."""
    return {"name": WRITING, "revert_check": DECLARATION, sense: [prefix]}


def test_a_confinement_asks_for_the_repository_outside_the_paths_it_names():
    """Asserted against the create restriction's request, in the same test.

    Neither pathspec list is written here — both are what the function
    returned — so what this states is that the two senses ask for *different*
    things and that the confinement's answer subtracts the prefix rather than
    selecting it.
    """
    confined = story_coordinator.stage_baseline_requests(
        declaring(story_coordinator.CONFINEMENT))[BASELINE]
    creating = story_coordinator.stage_baseline_requests(
        declaring(story_coordinator.CREATE_RESTRICTION))[BASELINE]

    assert creating == [PREFIX]
    assert confined != creating
    assert any(PREFIX in pathspec and "exclude" in pathspec
               for pathspec in confined)


def test_the_capture_a_confinement_asks_for_holds_the_tree_outside_it(
    target, tmp_path,
):
    """Driven through the real capture, not through the request alone.

    The tree the fixture builds has files on both sides of the prefix, and the
    capture is asserted to hold every one outside it and none inside — beside
    the create restriction's capture over the same tree, which holds exactly
    the opposite set. Two captures, one tree, and the sense is the only
    difference between them.
    """
    def captured(sense: str) -> set[str]:
        directory = story_coordinator.capture_stage_baseline(
            tmp_path / sense, target, BASELINE, WRITING,
            story_coordinator.stage_baseline_requests(
                declaring(sense))[BASELINE],
            accounted_for=set())
        return set(contents_of(directory))

    outside = captured(story_coordinator.CONFINEMENT)
    inside = captured(story_coordinator.CREATE_RESTRICTION)

    assert inside
    assert outside
    assert all(path.startswith(PREFIX) for path in inside)
    assert not any(path.startswith(PREFIX) for path in outside)
    # The tree really does hold files on both sides, so neither half above is
    # an empty set agreeing with anything.
    assert "src/app.py" in outside
    assert outside & inside == set()


def test_a_stage_declaring_neither_sense_asks_for_nothing():
    """The control for both: the same declaration with no restriction on it
    asks for an empty capture, so what the two above report is the restriction
    and not the revert-check declaration alone."""
    requests = story_coordinator.stage_baseline_requests(
        {"name": WRITING, "revert_check": DECLARATION})
    assert requests == {BASELINE: []}


# --------------------------------------------------------------------------
# A stage declaring both kinds of restriction
#
# A create restriction governs its prefix and what lies beneath it; a
# confinement governs everything outside the paths it names. On one stage the
# two can overlap in the way that matters here: a create restriction's prefix
# lying inside the confinement's paths, so the confinement does not govern the
# files beneath it and the create restriction does. A capture listing every
# pathspec at once lets the confinement's exclusion subtract that prefix too,
# and the revert check then has no content to restore such a file to.
# --------------------------------------------------------------------------

#: The create restriction's prefix, inside the confinement's — the target's
#: tests directory, which the stage below is confined to.
INSIDE_THE_CONFINEMENT = f"{PREFIX}fixtures/"
FIXTURE_FILE = f"{INSIDE_THE_CONFINEMENT}data.txt"
FIXTURE_AT_HEAD = "the fixture as committed\n"
FIXTURE_EDITED = "the fixture, edited by a stage that may not touch it\n"

assert INSIDE_THE_CONFINEMENT.startswith(PREFIX), INSIDE_THE_CONFINEMENT


def declaring_both() -> dict:
    """The writing stage confined to the tests directory and forbidden from
    creating beneath the fixtures directory inside it."""
    return {"name": WRITING, "revert_check": DECLARATION,
            story_coordinator.CONFINEMENT: [PREFIX],
            story_coordinator.CREATE_RESTRICTION: [INSIDE_THE_CONFINEMENT]}


def with_a_fixture_file(target_root: Path) -> Path:
    write(target_root / FIXTURE_FILE, FIXTURE_AT_HEAD)
    conftest.commit_setup(target_root, "a file beneath the create restriction")
    return target_root


def test_a_stage_declaring_both_kinds_captures_every_path_either_governs(
    target, tmp_path,
):
    """The capture over what the stage's declarations ask for holds the file
    beneath the create restriction's prefix, which only that restriction
    governs, beside a file outside the confinement and without the file the
    confinement lets the stage write freely.

    The control is the single listing the capture used to make over the same
    pathspecs, which leaves the fixture out — so its presence here is the
    capture listing each restriction's paths on their own."""
    with_a_fixture_file(target)
    stage = declaring_both()
    restrictions = story_coordinator.restrictions_on(stage)
    pathspecs = story_coordinator.stage_baseline_requests(stage)[BASELINE]
    captured = set(contents_of(story_coordinator.capture_stage_baseline(
        tmp_path / "run", target, BASELINE, WRITING, pathspecs,
        accounted_for=set())))

    assert FIXTURE_FILE in captured
    assert "src/app.py" in captured
    assert "tests/test_app.py" not in captured
    assert all(any(r.governs(path) for r in restrictions) for path in captured)
    assert [r.sense for r in restrictions if r.governs(FIXTURE_FILE)] \
        == [story_coordinator.CREATE_RESTRICTION]

    listed_once = git(target, "ls-files", "--cached", "--others",
                      "--exclude-standard", "--", *pathspecs).stdout.split()
    assert "src/app.py" in listed_once                               # control
    assert FIXTURE_FILE not in listed_once                           # control


#: The capture's one listing over every pathspec it is asked for, as it was
#: before story-270 made it one listing per group.
LISTED_BY_GROUP = "        for group in _pathspec_groups(prefixes)\n"
LISTED_ONCE = "        for group in [prefixes]\n"


def edits_the_fixture(root: Path, run_dir: Path) -> dict:
    """A modification nothing forced, beneath the create restriction."""
    write(root / FIXTURE_FILE, FIXTURE_EDITED)
    return {"modified": [FIXTURE_FILE], "created": [], "deleted": []}


def run_declaring_both(target_root: Path, tmp_path: Path,
                       coordinator=story_coordinator) -> dict:
    workflow = json.loads(json.dumps(WORKFLOW))
    stage = next(s for s in workflow["stages"] if s["name"] == WRITING)
    stage.update({key: value for key, value in declaring_both().items()
                  if key != "name"})
    harness = conftest.materialize_workflow(workflow, tmp_path / "both-kinds")
    code, _ = run(with_a_fixture_file(target_root), harness,
                  {WRITING: [edits_the_fixture]}, coordinator=coordinator)
    assert code == 0
    return record_of(target_root)


def test_such_a_path_modified_and_not_needed_is_restored_rather_than_deleted(
    target, tmp_path,
):
    record = run_declaring_both(target, tmp_path)
    assert record["paths"] == [FIXTURE_FILE]
    assert record["permitted"] is False
    assert record["reverted"]["restored"] == [FIXTURE_FILE]
    assert record["reverted"]["removed"] == []
    assert (worked_in(target) / FIXTURE_FILE).read_text() == FIXTURE_AT_HEAD


def test_a_capture_listing_every_pathspec_at_once_would_have_deleted_it(
    target, tmp_path,
):
    """The control: the same run through a coordinator whose capture makes
    one listing over every pathspec has no content for the fixture, so the
    refused edit is undone by deleting the file the stage found."""
    coordinator = load_mutant(COORDINATOR_PATH, [(LISTED_BY_GROUP, LISTED_ONCE)],
                              name="coordinator_listing_once", tmp_path=tmp_path)
    record = run_declaring_both(target, tmp_path, coordinator)
    assert record["permitted"] is False
    assert record["reverted"]["removed"] == [FIXTURE_FILE]
    assert not (worked_in(target) / FIXTURE_FILE).exists()


# --------------------------------------------------------------------------
# A resumed run reuses the stage's stored baseline
# --------------------------------------------------------------------------


def test_a_resumed_stage_captures_nothing_new_and_decides_against_the_stored_one(
    target, harness_root, tmp_path,
):
    """A run interrupted inside the implementer and resumed there. The stage is
    re-entered with its edits already in the tree; the resume continues the
    turn the interrupted invocation began, so its reference is kept and
    nothing is captured, and the reused baseline is what makes the decision
    honest.

    The controls are a fresh capture taken at the moment of the resume, which
    holds the interrupted stage's edit — so an overwriting capture would have
    produced a different baseline and reversed the decision — and the test
    beneath, the same resume through a coordinator in which every invocation
    begins a turn.

    Since story-256 a resume of a run whose process ended without recording a
    stop is refused over what it left uncommitted, until the developer has
    committed what the resumed run should start from, so the interrupted
    stage's edits are committed before the resume — which leaves them in the
    tree the stage is re-entered on, as before.
    """
    with pytest.raises(KeyboardInterrupt):
        run(target, harness_root, {WRITING: [forced_repair]},
            interrupt=(WRITING, 1))
    assert state_of(target)["status"] == "running"
    assert (worked_in(target) / "tests" / "test_app.py").read_text() \
        == TEST_APP_REPAIRED

    stored = contents_of(baseline_at(target))
    assert stored["tests/test_app.py"] == TEST_APP_AT_HEAD
    # Taken over the tree the interrupted stage edited, which is the tree the
    # run works in: a capture over the invoked checkout would hold what that
    # checkout always held and would agree with the stored baseline for a
    # reason that has nothing to do with the reuse under test.
    fresh = contents_of(capture(worked_in(target), tmp_path / "at-the-resume"))
    assert fresh["tests/test_app.py"] == TEST_APP_REPAIRED
    conftest.commit_setup(worked_in(target), "what the resumed run starts from")

    code, resumed = run(target, harness_root, {WRITING: [forced_repair]})
    assert code == 0
    assert resumed.calls[0] == WRITING
    assert contents_of(baseline_at(target)) == stored

    record = record_of(target)
    assert record["permitted"] is True
    assert record["baseline"] == str(baseline_at(target))


def test_a_reference_taken_at_the_resume_would_have_judged_nothing(
    target, harness_root, tmp_path,
):
    """The control for the resume above: the same interrupted run, resumed
    through a coordinator in which every invocation begins a turn, takes its
    reference at the resume over the interrupted stage's own repair — so the
    turn changed nothing against it, no revert check is decided and the
    reference holds the repaired content."""
    coordinator = beginning_a_turn_every_time(tmp_path)
    with pytest.raises(KeyboardInterrupt):
        run(target, harness_root, {WRITING: [forced_repair]},
            interrupt=(WRITING, 1), coordinator=coordinator)
    conftest.commit_setup(worked_in(target), "what the resumed run starts from")

    code, resumed = run(target, harness_root, {WRITING: [forced_repair]},
                        coordinator=coordinator)
    assert code == 0
    assert resumed.calls[0] == WRITING
    assert not (run_dir_of(target) / ARTIFACT).exists()
    assert contents_of(baseline_at(target))["tests/test_app.py"] \
        == TEST_APP_REPAIRED


# --------------------------------------------------------------------------
# The path carries no attempt component, and neither signature takes one
# --------------------------------------------------------------------------


def test_neither_function_takes_an_attempt_argument():
    """The control is the parameter list each function does take, asserted
    whole: an absence read off a signature that had stopped being resolved
    could not also match these."""
    assert list(inspect.signature(story_coordinator.stage_baseline_dir)
                .parameters) == ["run_dir", "baseline", "stage_name"]
    assert list(inspect.signature(story_coordinator.capture_stage_baseline)
                .parameters) == ["run_dir", "target_root", "baseline",
                                 "stage_name", "prefixes", "accounted_for"]


def test_the_baseline_path_is_the_declared_name_and_the_stage_and_nothing_else(
    tmp_path,
):
    """The control is the same function in the pre-story-037 reconstruction,
    which builds the attempt-keyed path from the same three arguments — so
    the absence below is about today's keying and not about a comparison that
    could not differ.
    """
    run_dir = tmp_path / "run"
    now = story_coordinator.stage_baseline_dir(run_dir, BASELINE, WRITING)
    assert now == run_dir / BASELINE / WRITING
    assert now.relative_to(run_dir).parts == (BASELINE, WRITING)
    assert "attempt" not in str(now.relative_to(run_dir))

    before = before_story_037(tmp_path).stage_baseline_dir(
        run_dir, BASELINE, WRITING, 2)
    assert "attempt" in str(before.relative_to(run_dir))


# --------------------------------------------------------------------------
# The record names the stage-keyed directory
# --------------------------------------------------------------------------


def test_the_records_baseline_field_names_the_stage_keyed_directory(
    target, harness_root,
):
    assert run(target, harness_root, TWO_ATTEMPT_SHAPE, [FAIL, PASS])[0] == 0
    record = record_of(target)
    run_dir = run_dir_of(target)

    assert record["baseline"] == str(run_dir / BASELINE / WRITING)
    assert Path(record["baseline"]).is_dir()
    assert "attempt" not in Path(record["baseline"]).relative_to(run_dir).as_posix()
    assert schema_validator.validate(
        record, schema_validator.load_schema(SCHEMA_STEM)) == []


# --------------------------------------------------------------------------
# The decision rule and the restore semantics are untouched
# --------------------------------------------------------------------------


def test_an_unforced_edit_on_a_single_attempt_is_still_refused(
    target, harness_root,
):
    """The other half of the decision rule, at the same shape: refused exactly
    when reverting leaves the suite passing — and then undone rather than
    escalated, which is the disposition and not the verdict."""
    code, _ = run(target, harness_root,
                  {WRITING: [appends_an_unused_fixture]})
    assert code == 0
    record = record_of(target)
    assert record["permitted"] is False
    assert record["paths"] == ["tests/conftest.py"]
    assert record["reverted"]["restored"] == ["tests/conftest.py"]


# --------------------------------------------------------------------------
# The baseline is evidence, never state
# --------------------------------------------------------------------------


def test_state_json_gains_no_field_and_never_names_the_baseline(
    target, harness_root,
):
    assert run(target, harness_root, TWO_ATTEMPT_SHAPE, [FAIL, PASS])[0] == 0
    state_text = (run_dir_of(target) / "state.json").read_text()
    fields = set(json.loads(state_text))

    # The guard the fixture's name is chosen for: state.json legitimately
    # records the workflow the run loaded, so the absence below only says
    # anything about the baseline while the two fixture names stay disjoint.
    assert BASELINE not in WORKFLOW["name"]

    assert [name for name in fields if "baseline" in name] == []
    assert BASELINE not in state_text
    # The control: the run this state describes did capture a baseline, so the
    # absence above is about state.json and not about a run that took none.
    assert baseline_at(target).is_dir()
