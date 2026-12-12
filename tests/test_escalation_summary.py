"""Independent validation for story-024: `escalation-summary.md` carries the
finding rather than a pointer to it.

The subject is a *rendering*, so almost everything here is asserted against
summary text produced by a real escalation. A target repository is built under
tmp_path, fake stage agents drive it into each of the escalation shapes the
story names, and the file the coordinator wrote is read back. Where a shape
does not need a run — a passing verdict standing behind an escalation, a
verdict that is present but unparseable — `escalation_summary` is called
directly against a hand-built run directory, which is itself one of the
acceptance criteria.

Every absence asserted here carries a demonstration that the same check can
report the violation it exists to catch. Three of the four criteria about
this summary are absences, and an absence about *rendered text* is the easiest
kind to satisfy by accident: a check for a heading that never appears passes
identically when the summary is empty, when the composition was never called,
and when the assertion is looking at the wrong text. So each one is paired
with the violation constructed against the same subject and the same check:

  * "no `## Outstanding Issues` when there is no verdict" sits beside the same
    run directory with a failing verdict dropped into it, recomposed by the
    same function, which does emit the heading;
  * "no `## Outstanding Issues` when the verdict passed" sits beside the same
    run directory whose verdict's status is flipped to failed;
  * "no `## Retry History` when the run never retried" sits beside the same
    run directory with a retry record dropped into it;
  * "no claim that anything was committed when no commit was recorded" sits
    beside the same state carrying an escalation commit, which does claim it;
  * "the resume paragraph names no recorded stage" sits beside the same state
    with a stage the verifier named recorded on it, whose paragraph names it;
  * "an issue naming no guidance entry is rendered with none" sits beside the
    same attempt's issue that names one, whose block renders it, and the
    summary without the field anywhere sits beside the same summary with it;
  * "a stop at the fresh-clone run is not told the verifier finished its
    work, takes its turn again or is not invoked" sits beside the same run
    directory and state recording a check after the writing stage's turn,
    whose form says each of those.

The four pre-existing sections were checked against the summary the *pre-story*
coordinator writes for the same run, which meant recovering that coordinator
out of git history and running it. story-029 retired that instrument — a
recovered module runs against today's workflow and stops running when the
workflow legitimately changes, which is what happened. Each of those sections
now states what it says, against the summary a real escalation wrote, and
"unchanged by this story" is asserted where the text lives: the composing
source at the two ends of this story's own commit range, read as text.

Nothing here invokes a model: every run goes through a fake agent runner and
every clone source is a local filesystem path.
"""
import dataclasses
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import BASELINE, first_retry_route, function_source, load_mutant
import conftest

import harness_config
import story_coordinator
from agent_runner import AgentResult

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
#: The workflow these runs execute, assembled by the builder in
#: `tests/conftest.py` rather than resolved out of what this repository
#: deploys. story-048 made the change: the subject here is *what the escalation
#: summary says* — which sections it carries, which attempt each renders, what
#: it tells a developer to do next — and the stage list is an input to that
#: question rather than its subject. The retry ceiling below is a different
#: matter and still reads what this repository declares, because a summary
#: written *at the ceiling* is a summary about that number.
WORKFLOW = conftest.build_workflow(
    conftest.workflow_stage(
        outputs=(conftest.CHANGED_FILES, conftest.IMPLEMENTATION_SUMMARY),
        changed_files=conftest.CHANGED_FILES,
        schemas={conftest.CHANGED_FILES: "changed-files"}),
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
        clean_clone={"result": conftest.CLEAN_CLONE_RESULT},
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="escalation-summary-workflow",
)
STAGE_NAMES = [stage["name"] for stage in WORKFLOW["stages"]]
WRITING, VALIDATING, DOCUMENTING, VERIFYING = STAGE_NAMES
VERIFIER_STAGE = next(s for s in WORKFLOW["stages"] if "on_failure" in s)
#: Since story-028 the route is a category-keyed table rather than a constant,
#: so the category a failing verdict names and the stage it routes to are read
#: off that table through the shared helper.
RETRY_CATEGORY, RETRY_STAGE = first_retry_route(WORKFLOW)
MAX_RETRIES = json.loads(
    (REPO_ROOT / "rules" / "execution-rules.json").read_text(encoding="utf-8")
)["max_retries"]

STORY_ID = "story-001"
DEFAULT_BRANCH = "main"

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}


def failing(attempt: int, *, retry: bool) -> dict:
    """A failing verdict whose four fields are distinct per attempt.

    Distinct so a section that rendered some *other* attempt's issue, or one
    field where another was meant, is distinguishable from one that rendered
    what it was handed.
    """
    return {
        "status": "failed",
        "blocking_issues": [
            {
                "severity": "high",
                "issue": f"attempt {attempt} left the sample behavior unimplemented",
                "location": f"src/attempt_{attempt}.py:14",
                "required_behavior": f"the sample behavior exists after attempt {attempt}",
            },
            {
                "severity": "medium",
                "issue": f"attempt {attempt} duplicated the parse in two places",
                "location": f"src/other_{attempt}.py:3",
                "required_behavior": f"one parser after attempt {attempt}",
            },
        ],
        "unverified": [],
        "retry_recommended": retry,
        "retry_target": RETRY_CATEGORY,
    }


STORY = f"""\
story:
  id: {STORY_ID}
  title: Sample story for coordinator tests
  description: |
    A stand-in story used to exercise the workflow deterministically.

tasks:
  - do the sample work

acceptance_criteria:
  - the sample behavior exists
  - existing behavior is preserved

scope:
  modify:
    - src/
  do_not_modify:
    - rules/

verification_requirements:
  - confirm the sample behavior

constraints:
  - preserve existing behavior

mandate:
  source:
    kind: human
  conferred_at: 2026-08-28 09:00:00
  conferred_by: A Developer <developer@example.com>
  recorded_by: l5-plan
"""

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
test_command: echo tests-ok
tests_dir: tests/
""" + conftest.INSPECTION_SWITCHED_OFF

APP_AT_HEAD = "print('hello')\n"


# --------------------------------------------------------------------------
# A target repository and a fake runner
# --------------------------------------------------------------------------


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, payload) -> None:
    write(path, json.dumps(payload, indent=2) + "\n")


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args],
                          capture_output=True, text=True, check=check)


#: What a target ignores when a test needs an escalation to find nothing to
#: commit. The run directory dirties the tree by writing state.json, and the
#: cross-run history dirties it again by appending the record of the run's own
#: outcome; a target is free to decline to version its history, and whether
#: this repository versions its own is asserted where that decision lives.
QUIET_GITIGNORE = ".harness/runs/\n.harness/history/\n"


def build_target(root: Path, gitignore: str = "",
                 test_command: str | None = None) -> Path:
    for sub in (".harness/standards", ".harness/stories", ".harness/runs",
                ".harness/logs", ".harness/docs"):
        (root / sub).mkdir(parents=True)
    config = CONFIG
    if test_command is not None:
        config = config.replace("test_command: echo tests-ok",
                                "test_command: "
                                + conftest.yaml_command(test_command))
    write(root / ".harness" / "config.yaml", config)
    write(root / ".harness" / "stories" / f"{STORY_ID}.yaml", STORY)
    write(root / ".harness" / "standards" / "coding.md", "# Coding\n- simple\n")
    write(root / ".harness" / "standards" / "testing.md", "# Testing\n- test it\n")
    write(root / ".harness" / "docs" / "ARCHITECTURE.md", "# Architecture\n")
    write(root / "src" / "app.py", APP_AT_HEAD)
    if gitignore:
        write(root / ".gitignore", gitignore)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=root, check=True)
    subprocess.run(["git", "branch", "-M", DEFAULT_BRANCH], cwd=root, check=True)
    return root


@pytest.fixture
def target(tmp_path: Path) -> Path:
    return build_target(tmp_path / "summary-target")


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    """A harness root carrying the definition built above, so a converted case
    drives a real coordinator loading a real file."""
    return conftest.materialize_workflow(WORKFLOW, tmp_path / "summary-harness")


class Runner:
    """A fake agent runner: each stage writes the artifacts it declares.

    `silent` names stages that write nothing, which is how the missing-artifact
    escalation — the shape that never reaches the verifier and so has no
    verdict at all — is driven without touching the coordinator.
    """

    def __init__(self, target_root: Path, verdicts: list | None = None,
                 silent: tuple[str, ...] = (), edit: bool = True):
        self.target_root = target_root
        self.run_dir = conftest.run_dir_for(target_root, STORY_ID)
        self.verdicts = verdicts or [PASS]
        self.silent = silent
        self.edit = edit
        self.calls: list[str] = []

    def __call__(self, prompt, *, stage, cwd=None, log_path=None,
                 permission_mode=None, model=None, allowed_tools=None, max_budget_usd=None, run_dir=None):
        self.calls.append(stage)
        if stage in self.silent:
            return AgentResult(ok=True, result_text=f"{stage} wrote nothing")
        attempt = max(1, self.calls.count(RETRY_STAGE))

        if stage == WRITING:
            if self.edit:
                write(Path(cwd) / "src" / "app.py",
                      APP_AT_HEAD + f"print('attempt {attempt}')\n")
            write_json(self.run_dir / conftest.CHANGED_FILES, {
                "modified": ["src/app.py"] if self.edit else [],
                "created": [], "deleted": [],
            })
            write(self.run_dir / conftest.IMPLEMENTATION_SUMMARY,
                  f"Implemented on attempt {attempt}.\n")
        elif stage == VALIDATING:
            write_json(self.run_dir / conftest.TEST_RESULTS, {
                "status": "passed", "tests_written": 1, "tests_run": 1,
                "tests_passed": 1, "tests_failed": 0, "failures": [],
            })
            write_json(self.run_dir / conftest.TESTER_CHANGED_FILES,
                       {"modified": [], "created": [], "deleted": []})
        elif stage == VERIFYING:
            seen = self.calls.count(stage) - 1
            verdict = self.verdicts[min(seen, len(self.verdicts) - 1)]
            write_json(self.run_dir / conftest.VERIFICATION_RESULT, verdict)
        elif stage == DOCUMENTING:
            write(self.run_dir / conftest.DOCUMENTATION_REPORT, "Nothing.\n")
            write_json(self.run_dir / conftest.DOCUMENTER_CHANGED_FILES,
                       {"modified": [], "created": [], "deleted": []})
        return AgentResult(ok=True, result_text=f"{stage} done")


def run_dir_of(target_root: Path) -> Path:
    return conftest.run_dir_for(target_root, STORY_ID)


def state_of(target_root: Path) -> dict:
    return json.loads(
        (run_dir_of(target_root) / "state.json").read_text(encoding="utf-8"))


def summary_of(target_root: Path) -> str:
    return (run_dir_of(target_root) / "escalation-summary.md").read_text(
        encoding="utf-8")


def escalate(target_root: Path, harness_root: Path, **runner_kwargs) -> Runner:
    runner = Runner(target_root, **runner_kwargs)
    code = story_coordinator.run_story(STORY_ID, harness_root, target_root, runner)
    assert code == 2, "the shape was meant to escalate"
    assert state_of(target_root)["status"] == "escalated"
    return runner


# --------------------------------------------------------------------------
# Reading a summary
# --------------------------------------------------------------------------


def sections(text: str) -> dict[str, str]:
    """The summary's `## ` sections, heading to body.

    `### ` subheadings inside a section do not end it, which is what the
    trailing space in the marker is for.
    """
    found: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            found[current] = ""
        elif current is not None:
            found[current] += line + "\n"
    return found


def section(text: str, heading: str) -> str:
    return sections(text).get(heading, "")


def section_body(text: str, heading: str) -> str:
    """A section's body without the blank line that separates it from the next.

    The separator belongs to the join, not to either section: the same
    section's body is followed by one when another section comes after it and
    by nothing when it is last. Stripping it is what lets a section be
    compared byte for byte across two summaries with different section counts.
    """
    return section(text, heading).rstrip("\n")


def without_the_reason(text: str) -> str:
    """The summary with its whole `## Reason` section removed.

    Cut structurally rather than by replacing the reason string, so a reason
    that is empty — or one that happens to appear elsewhere — is cut the same
    way as any other.
    """
    head, rest = text.split("## Reason", 1)
    return head + "## " + rest.split("\n## ", 1)[1]


def retry_records(run_dir: Path) -> list[dict]:
    path = run_dir / "retry-history.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def issue_fields(issue: dict) -> list[str]:
    return [issue["severity"], issue["issue"], issue["location"],
            issue["required_behavior"]]


# --------------------------------------------------------------------------
# The escalation shapes
# --------------------------------------------------------------------------


@pytest.fixture
def escalated_at_the_ceiling(target, harness_root) -> Path:
    """A failing verdict for every retry the ceiling allows, then one more,
    which escalates.

    The shape carrying both conditional sections at once: a failing verdict
    stands behind the escalation and the run has retries to report. Each
    attempt's verdict is distinct, so the retry blocks can be told apart.
    """
    escalate(target, harness_root,
             verdicts=[failing(attempt, retry=True)
                       for attempt in range(1, MAX_RETRIES + 2)])
    assert state_of(target)["retry_count"] == MAX_RETRIES
    return target


@pytest.fixture
def escalated_at_once(target, harness_root) -> Path:
    """A failing verdict recommending no retry: no retry is ever taken."""
    escalate(target, harness_root, verdicts=[failing(1, retry=False)])
    assert state_of(target)["retry_count"] == 0
    return target


@pytest.fixture
def escalated_with_no_verdict(target, harness_root) -> Path:
    """The implementer writes nothing, so the run never reaches the verifier."""
    escalate(target, harness_root, silent=(WRITING,))
    assert not (run_dir_of(target) / conftest.VERIFICATION_RESULT).exists()
    return target


@pytest.fixture
def escalated_after_a_passing_verdict(tmp_path, harness_root) -> Path:
    """The clean-clone path: every verification passes and the suite fails
    where the code ships, until the retries are exhausted.

    A real escalation whose verdict artifact records `passed`, rather than
    one assembled by hand — the artifact is written by the run.
    """
    target = build_target(tmp_path / "clean-clone-target", test_command="false")
    escalate(target, harness_root, verdicts=[PASS])
    verdict = json.loads(
        (run_dir_of(target) / conftest.VERIFICATION_RESULT).read_text(
            encoding="utf-8"))
    assert verdict["status"] == "passed"
    return target


@pytest.fixture
def escalated_without_a_commit(tmp_path, harness_root) -> Path:
    """An escalation that found nothing to commit.

    The run directory is ignored and no stage edits the tree, so the tree is
    clean when the escalation reaches its commit and `escalation_commit` stays
    empty — the one shape in which it does.
    """
    target = build_target(tmp_path / "quiet-target", gitignore=QUIET_GITIGNORE)
    escalate(target, harness_root, verdicts=[failing(1, retry=False)], edit=False)
    assert state_of(target)["escalation_commit"] == ""
    return target


@pytest.fixture
def escalated_because_a_check_could_not_run(tmp_path, harness_root) -> Path:
    """The fresh-clone run before the verifier's turn could not run at all.

    The target configures a `verification_runner` naming an executable this
    machine does not have, outside every repository the run reads, so the
    check that substitutes it cannot start. The check runs before the
    verifier's turn, so the run stops after the stages before it have taken
    theirs and before the verifier has done anything. Since story-250 that
    stop records which check could not run and the stage it belongs to, and
    its summary's Recommended Investigation takes the form that record
    chooses — the one shape here whose resume restores no allowance.
    """
    target = build_target(tmp_path / "could-not-run-target")
    not_installed = tmp_path / "not-installed" / "runner"
    config = target / ".harness" / "config.yaml"
    write(config, config.read_text(encoding="utf-8")
          + f"verification_runner: {conftest.yaml_command(not_installed)}\n")
    git(target, "commit", "-q", "-am", "name a runner this machine lacks")
    escalate(target, harness_root, verdicts=[PASS])
    assert state_of(target)["unrun_check"], "the shape was meant to record its check"
    return target


ALL_SHAPES = ["escalated_at_the_ceiling", "escalated_at_once",
              "escalated_with_no_verdict", "escalated_after_a_passing_verdict",
              "escalated_without_a_commit",
              "escalated_because_a_check_could_not_run"]


# --------------------------------------------------------------------------
# Outstanding Issues
# --------------------------------------------------------------------------


@pytest.mark.parametrize("shape", ["escalated_at_the_ceiling", "escalated_at_once"])
def test_a_failed_verdicts_blocking_issues_are_rendered_field_for_field(
    shape, request,
):
    """The finding itself, not a count and not a pointer at the artifact.

    Every field of every blocking issue the verdict recorded appears in the
    section, verbatim — which is the difference between a developer being able
    to act on the escalation and having to know the verdict artifact exists.
    """
    target = request.getfixturevalue(shape)
    verdict = json.loads(
        (run_dir_of(target) / conftest.VERIFICATION_RESULT).read_text(
            encoding="utf-8"))
    assert verdict["status"] == "failed"
    outstanding = section(summary_of(target), "Outstanding Issues")

    assert outstanding.strip(), "the section is present but empty"
    for issue in verdict["blocking_issues"]:
        for value in issue_fields(issue):
            assert value in outstanding, value


def test_the_outstanding_issues_section_names_the_verdict_it_came_from(
    escalated_at_the_ceiling,
):
    """A reader has to be able to tell which verdict the issues came from, and
    that it may predate the stage the run escalated at."""
    target = escalated_at_the_ceiling
    iterations = state_of(target)["verification_iterations"]
    outstanding = section(summary_of(target), "Outstanding Issues")

    assert conftest.VERIFICATION_RESULT in outstanding
    assert f"verification/iteration-{iterations}.json" in outstanding
    assert (run_dir_of(target) / f"verification/iteration-{iterations}.json").is_file()


def test_an_escalation_with_no_verdict_emits_no_outstanding_issues_heading(
    escalated_with_no_verdict,
):
    """The absence, and beside it the same check reporting the violation.

    The control is the same run directory with a failing verdict dropped into
    it and the summary recomposed by the same function from the same state:
    the heading appears, so its absence above is the missing artifact and not
    a check that stopped seeing anything.
    """
    target = escalated_with_no_verdict
    run_dir = run_dir_of(target)
    assert "## Outstanding Issues" not in summary_of(target)

    state = story_coordinator.RunState(**state_of(target))
    write_json(run_dir / conftest.VERIFICATION_RESULT, failing(1, retry=False))
    recomposed = story_coordinator.escalation_summary(run_dir, state, "any reason")
    assert "## Outstanding Issues" in recomposed
    for value in issue_fields(failing(1, retry=False)["blocking_issues"][0]):
        assert value in section(recomposed, "Outstanding Issues")


def test_a_passing_verdict_emits_no_outstanding_issues_heading(
    escalated_after_a_passing_verdict,
):
    """The clean-clone path escalates with a verdict that passed, so there are
    no outstanding issues to report and no heading is written.

    The control flips that same artifact's status to failed and recomposes:
    the heading appears. Nothing else about the run changes, so `status` is
    what the omission is keyed on.
    """
    target = escalated_after_a_passing_verdict
    run_dir = run_dir_of(target)
    assert "## Outstanding Issues" not in summary_of(target)

    state = story_coordinator.RunState(**state_of(target))
    verdict = json.loads(
        (run_dir / conftest.VERIFICATION_RESULT).read_text(encoding="utf-8"))
    write_json(run_dir / conftest.VERIFICATION_RESULT,
               verdict | {"status": "failed"} | failing(9, retry=False))
    recomposed = story_coordinator.escalation_summary(run_dir, state, "any reason")
    assert "## Outstanding Issues" in recomposed


def test_an_unreadable_verdict_omits_the_section_rather_than_failing_the_report(
    escalated_at_once, tmp_path,
):
    """A report is not where an unparseable artifact raises. The control is
    the same call against the same directory with the artifact intact."""
    run_dir = run_dir_of(escalated_at_once)
    state = story_coordinator.RunState(**state_of(escalated_at_once))
    intact = story_coordinator.escalation_summary(run_dir, state, "any reason")
    assert "## Outstanding Issues" in intact

    (run_dir / conftest.VERIFICATION_RESULT).write_text("{not json",
                                                        encoding="utf-8")
    text = story_coordinator.escalation_summary(run_dir, state, "any reason")
    assert "## Outstanding Issues" not in text
    assert "## Recommended Investigation" in text


# --------------------------------------------------------------------------
# Retry History
# --------------------------------------------------------------------------


def test_every_recorded_retry_is_rendered_as_its_own_block(
    escalated_at_the_ceiling,
):
    """One section, one block per recorded entry, each carrying that entry's
    attempt, where execution was rerouted, what blocked it and where its
    artifacts were archived."""
    target = escalated_at_the_ceiling
    text = summary_of(target)
    records = retry_records(run_dir_of(target))
    assert len(records) == MAX_RETRIES, records
    assert text.count("## Retry History") == 1

    history = section(text, "Retry History")
    for entry in records:
        assert f"{entry['attempt']}" in history
        assert entry["retry_stage"] in history
        assert entry["archive_directory"] in history
        for issue in entry["blocking_issues"]:
            for value in issue_fields(issue):
                assert value in history, value


def test_the_retry_blocks_carry_each_attempts_own_issues_not_the_last_ones(
    escalated_at_the_ceiling,
):
    """The verdicts differ per attempt, so a section rendering the final
    verdict twice — or the artifact's first entry twice — is distinguishable
    from one rendering what each entry recorded."""
    assert MAX_RETRIES >= 1, "the ceiling allows no retry to render"
    history = section(summary_of(escalated_at_the_ceiling), "Retry History")

    def issue_of(attempt: int) -> str:
        return failing(attempt, retry=True)["blocking_issues"][0]["issue"]

    for attempt in range(1, MAX_RETRIES + 1):
        assert issue_of(attempt) in history, attempt
    # The verdict that escalated the run took no retry and is not an entry.
    assert issue_of(MAX_RETRIES + 1) not in history


def test_a_run_that_never_retried_emits_no_retry_history_heading(
    escalated_at_once,
):
    """The artifact is created at the first retry and never in advance, so its
    absence is the evidence. Beside it, the same directory with one record
    dropped in and the summary recomposed: the heading appears."""
    target = escalated_at_once
    run_dir = run_dir_of(target)
    assert not (run_dir / "retry-history.json").exists()
    assert "## Retry History" not in summary_of(target)

    state = story_coordinator.RunState(**state_of(target))
    write_json(run_dir / "retry-history.json", [{
        "attempt": 1,
        "blocking_issues": failing(1, retry=True)["blocking_issues"],
        "retry_stage": RETRY_STAGE,
        "archive_directory": "attempts/attempt-1",
    }])
    recomposed = story_coordinator.escalation_summary(run_dir, state, "any reason")
    assert "## Retry History" in recomposed
    assert "attempts/attempt-1" in section(recomposed, "Retry History")


def test_the_retry_history_has_one_reader_in_orchestration(
    escalated_at_the_ceiling,
):
    """The section renders whatever `load_retry_records` returns rather than
    reading the file a second way: monkeypatching that one reader empties the
    section, which a second reader would defeat."""
    run_dir = run_dir_of(escalated_at_the_ceiling)
    state = story_coordinator.RunState(**state_of(escalated_at_the_ceiling))
    assert "## Retry History" in story_coordinator.escalation_summary(
        run_dir, state, "any reason")

    original = story_coordinator.load_retry_records
    story_coordinator.load_retry_records = lambda _run_dir: []
    try:
        text = story_coordinator.escalation_summary(run_dir, state, "any reason")
    finally:
        story_coordinator.load_retry_records = original
    assert "## Retry History" not in text


# --------------------------------------------------------------------------
# The guidance entry a blocking issue falls under
# --------------------------------------------------------------------------


#: The field of a blocking issue naming the entry of the retry guidance in
#: force it falls under, read off the coordinator's declaration rather than
#: typed here.
GUIDANCE_ENTRY = story_coordinator.GUIDANCE_ENTRY_FIELD

#: How many verdicts a run escalating at the ceiling is handed: one for each
#: retry it takes and the one it escalates on.
VERDICTS_TO_THE_CEILING = MAX_RETRIES + 1


def entry_placed_by(attempt: int) -> str:
    """The guidance entry attempt `attempt`'s first blocking issue falls
    under: distinct per attempt and carried by nothing else in a run."""
    return (f"entry-mark-4d1e the sample behavior exists, as attempt "
            f"{attempt} was asked")


def placing_the_first_issue(attempt: int, *, retry: bool) -> dict:
    """`failing(attempt)` with its first blocking issue placed under that
    attempt's entry and every other under none."""
    verdict = failing(attempt, retry=retry)
    first, *rest = verdict["blocking_issues"]
    assert rest, "the verdict was meant to carry an issue naming no entry"
    return {**verdict, "blocking_issues": [
        {**first, GUIDANCE_ENTRY: entry_placed_by(attempt)}, *rest]}


def without_the_entry(record: dict) -> dict:
    """`record` with the field taken off every blocking issue it carries."""
    return {**record, "blocking_issues": [
        {key: value for key, value in issue.items() if key != GUIDANCE_ENTRY}
        for issue in record.get("blocking_issues", [])]}


def blocks(body: str) -> list[str]:
    """A section's body, split where the summary separates its blocks."""
    return [block for block in body.split("\n\n") if block.strip()]


@pytest.fixture
def escalated_with_issues_placed(target, harness_root) -> Path:
    """The ceiling shape, each verdict placing its first blocking issue under
    an entry of its own and its second under none."""
    escalate(target, harness_root,
             verdicts=[placing_the_first_issue(attempt, retry=True)
                       for attempt in range(1, VERDICTS_TO_THE_CEILING + 1)])
    assert state_of(target)["retry_count"] == MAX_RETRIES
    return target


@pytest.mark.parametrize("heading,attempts", [
    ("Outstanding Issues", [VERDICTS_TO_THE_CEILING]),
    ("Retry History", list(range(1, VERDICTS_TO_THE_CEILING))),
])
def test_each_section_renders_the_entry_an_issue_falls_under_beside_it(
    escalated_with_issues_placed, heading, attempts,
):
    """In the summary the run wrote, each issue's block carries the entry it
    falls under, beside its four recorded fields; the block of the issue
    naming none, from the same verdict, carries no entry — which is the
    control for that absence, the same check finding the entry one block
    away."""
    body = section(summary_of(escalated_with_issues_placed), heading)

    for attempt in attempts:
        placed, unplaced = placing_the_first_issue(
            attempt, retry=True)["blocking_issues"]
        (placed_block,) = [block for block in blocks(body)
                           if placed["issue"] in block]
        (unplaced_block,) = [block for block in blocks(body)
                             if unplaced["issue"] in block]

        assert entry_placed_by(attempt) in placed_block, (heading, attempt)
        for value in issue_fields(placed):
            assert value in placed_block, (heading, value)
        assert entry_placed_by(attempt) not in unplaced_block, (heading, attempt)
        for value in issue_fields(unplaced):
            assert value in unplaced_block, (heading, value)


def test_the_summary_without_the_entries_is_the_one_the_issues_render_without_them(
    escalated_with_issues_placed,
):
    """The entry adds its own rendering and nothing else.

    The summary composed from the run directory, with the lines carrying an
    entry taken out, is exactly the summary composed once the field is taken
    off every blocking issue in the verdict and in the retry history — so an
    issue naming none, and everything else the summary renders, reads as it
    did before the field existed. The entries are shown to be in the first
    and absent from the second, so the comparison is between a summary that
    renders them and one that does not.
    """
    run_dir = run_dir_of(escalated_with_issues_placed)
    state = story_coordinator.RunState(**state_of(escalated_with_issues_placed))
    reason = story_coordinator.escalation_reason(run_dir)
    entries = [entry_placed_by(attempt)
               for attempt in range(1, VERDICTS_TO_THE_CEILING + 1)]
    with_entries = story_coordinator.escalation_summary(run_dir, state, reason)

    verdict_path = run_dir / "verification-result.json"
    write_json(verdict_path, without_the_entry(
        json.loads(verdict_path.read_text(encoding="utf-8"))))
    write_json(run_dir / "retry-history.json",
               [without_the_entry(record) for record in retry_records(run_dir)])
    without = story_coordinator.escalation_summary(run_dir, state, reason)

    assert all(entry in with_entries for entry in entries)
    assert not any(entry in without for entry in entries)
    kept = [line for line in with_entries.splitlines()
            if not any(entry in line for entry in entries)]
    assert kept == without.splitlines()


# --------------------------------------------------------------------------
# Recommended Investigation
# --------------------------------------------------------------------------


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_every_escalation_says_how_the_run_is_continued(shape, request):
    """On every shape, including the ones that have no verdict and took no
    retry: resume exists, `--stage` overrides where it enters, and it is
    refused while nothing has changed."""
    target = request.getfixturevalue(shape)
    investigation = section(summary_of(target), "Recommended Investigation")

    assert investigation.strip()
    assert story_coordinator.resume_command(STORY_ID) in investigation
    assert "--stage" in investigation
    assert "refused" in investigation and "unchanged" in investigation


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_the_section_names_run_directory_artifacts_that_exist(shape, request):
    """Every file it points at is one a reader can open. A recommendation to
    read something that is not there is the pointer problem again."""
    target = request.getfixturevalue(shape)
    run_dir = run_dir_of(target)
    investigation = section(summary_of(target), "Recommended Investigation")

    named = [line[2:].strip() for line in investigation.splitlines()
             if line.startswith("- ")]
    assert named, investigation
    for name in named:
        assert (run_dir / name).is_file(), name
    assert "state.json" in named


def test_the_commit_claim_is_made_only_when_a_commit_was_recorded(
    escalated_without_a_commit, escalated_at_once,
):
    """The absence and its control, in one test and against two real runs.

    The quiet run recorded no escalation commit, so its section claims no
    commit and names no undo command. The run beside it recorded one, and
    says both — so the silence above is the empty field and not a sentence
    this summary never writes.
    """
    quiet = section(summary_of(escalated_without_a_commit),
                    "Recommended Investigation")
    assert state_of(escalated_without_a_commit)["escalation_commit"] == ""
    assert "committed" not in quiet
    assert story_coordinator.ESCALATION_UNDO_COMMAND not in quiet

    commit = state_of(escalated_at_once)["escalation_commit"]
    committed = section(summary_of(escalated_at_once), "Recommended Investigation")
    assert commit
    assert "committed" in committed
    assert commit in committed
    assert state_of(escalated_at_once)["branch"] in committed
    assert story_coordinator.ESCALATION_UNDO_COMMAND in committed


# --------------------------------------------------------------------------
# Composed from artifacts and state, reachable without a run
# --------------------------------------------------------------------------


def test_the_summary_is_composable_against_a_hand_built_run_directory(tmp_path):
    """The composition is a module-level function taking a run directory, a
    RunState and a reason: no run, no coordinator loop, no repository."""
    run_dir = tmp_path / "hand-built"
    run_dir.mkdir()
    write_json(run_dir / conftest.VERIFICATION_RESULT, failing(7, retry=False))
    write_json(run_dir / "retry-history.json", [{
        "attempt": 1,
        "blocking_issues": failing(7, retry=False)["blocking_issues"],
        "retry_stage": RETRY_STAGE,
        "archive_directory": "attempts/attempt-1",
    }])
    state = story_coordinator.RunState(
        story_id=STORY_ID, branch=f"story/{STORY_ID}", status="escalated",
        current_stage=VERIFYING, retry_count=1, verification_iterations=2,
        escalation_commit="abc123",
    )

    text = story_coordinator.escalation_summary(run_dir, state, "a stated reason")

    assert text.startswith(f"# {STORY_ID} Escalation Summary")
    assert section(text, "Reason").strip() == "a stated reason"
    assert "verification/iteration-2.json" in section(text, "Outstanding Issues")
    for value in issue_fields(failing(7, retry=False)["blocking_issues"][0]):
        assert value in text
    assert "attempts/attempt-1" in section(text, "Retry History")
    assert "abc123" in section(text, "Recommended Investigation")


REASONS = [
    "verification failed and the verifier did not recommend a retry",
    "implementer did not produce required artifacts: changed-files.json",
    "tester modified blocked path: rules/execution-rules.json",
    "the clean-clone check failed and retries are exhausted: 1 failed",
    "",
]


def test_no_section_is_keyed_off_the_escalation_reasons_text(
    escalated_at_the_ceiling,
):
    """The coordinator renders recorded facts; it does not classify why the
    run stopped. Composed against one run directory with five reasons whose
    text differs in kind, every summary is identical once the Reason section
    is taken out — so no other section read the reason."""
    run_dir = run_dir_of(escalated_at_the_ceiling)
    state = story_coordinator.RunState(**state_of(escalated_at_the_ceiling))

    rendered = [story_coordinator.escalation_summary(run_dir, state, reason)
                for reason in REASONS]
    stripped = {without_the_reason(text) for text in rendered}
    assert len(stripped) == 1, "a section other than Reason read the reason"
    # The control: the reason does reach the summary, so the comparison above
    # is not over five identical strings.
    assert len({section(text, "Reason") for text in rendered}) == len(set(REASONS))


# --------------------------------------------------------------------------
# What was there before is unchanged
# --------------------------------------------------------------------------


UNCHANGED_SECTIONS = ["Status", "Reason", "Where Execution Stopped",
                      "Where to Look"]


COORDINATOR_REL = "orchestration/story_coordinator.py"
COORDINATOR_PATH = REPO_ROOT / COORDINATOR_REL

#: The escalation this section is about: three failing verdicts, so the run
#: retries to its ceiling and escalates at the verifier with a verdict, a
#: retry history and a committed tree behind it. It is the shape that
#: exercises every section of the summary at once.
EXHAUSTING_VERDICTS = 3


@pytest.fixture
def exhausted_escalation(tmp_path, harness_root):
    """One escalation, driven by today's coordinator alone.

    It used to be two: the same shape driven by a coordinator recovered out of
    git history beside this one, with every assertion below stated as equality
    between their outputs. story-029 retired that instrument — the recovered
    module runs against today's workflow and stops running when the workflow
    legitimately changes — so each assertion states what it is about instead,
    and this fixture builds only the run those statements are about.

    Splitting it is also what lets
    `test_reason_is_still_the_section_immediately_after_status` stand on
    today's output alone: it never had anything to say about the earlier
    module, and it was failing to *collect* because the fixture it shared
    could no longer build.
    """
    target = build_target(tmp_path / "escalated-target")
    verdicts = [failing(attempt, retry=True)
                for attempt in range(1, EXHAUSTING_VERDICTS + 1)]
    assert story_coordinator.run_story(
        STORY_ID, harness_root, target,
        Runner(target, verdicts=verdicts)) == 2
    return target


def summary_composition(bound: str) -> str:
    """The source that composes the escalation summary, at one bound.

    Read as text at the two ends of this story's own commit range rather than
    by running a module recovered out of history: what the four pre-existing
    sections *say* is the subject, and that is stated in the source. Before
    this story the summary was built inline in `_escalate`; after it, in the
    extracted `escalation_summary`, which is the whole of what the story did
    to the composition — so the function to read is whichever of the two
    exists at that bound.

    story-053 moved where that text comes from. The baseline of this story's
    range is a frozen past text, and resolving it out of this repository's
    commit graph made the assertion depend on the graph rather than on the
    code: a squash makes the range unresolvable in a clone, and a rename gives
    a path a new add-commit and empties the range silently. The baseline text
    is carried as a committed fixture, lifted from exactly the bound this used
    to resolve. The endpoint is the working tree, which is where the
    composition lives and is read from below.
    """
    if bound == BASELINE:
        return conftest.history_fixture(
            "story_coordinator.escalation-summary-composition"
            ".at-story-024-baseline.py.txt")
    for name in ("escalation_summary", "_escalate"):
        try:
            return function_source(COORDINATOR_PATH.read_text(encoding="utf-8"),
                                   name)
        except AssertionError:
            continue
    raise AssertionError(f"no source at {bound} composes the summary")


def test_the_four_pre_existing_sections_carry_the_text_they_carried(
    exhausted_escalation,
):
    """The four sections named, with their bodies stated rather than compared
    against a summary a recovered module wrote once.

    Two statements, and both are needed. What each section *says* today is
    asserted as its own text: the heading line, the status, the reason, the
    stage and attempt execution stopped at, and the three places the reader is
    sent. That this story did not change them is asserted where the text
    lives — each section's composing source is byte-identical at the two ends
    of this story's own commit range.

    The control is the section this story added, absent at the baseline and
    present at the endpoint, so the equalities above are not four readings of
    one unchanged file.
    """
    text = summary_of(exhausted_escalation)
    state = state_of(exhausted_escalation)

    assert text.splitlines()[0] == f"# {STORY_ID} Escalation Summary"
    assert section_body(text, "Status") == "Escalated"
    assert section_body(text, "Reason") == (
        "verification failed and retries are exhausted")
    assert section_body(text, "Where Execution Stopped") == (
        f"Stage: {state['current_stage']}, retry count: {state['retry_count']}")
    assert section_body(text, "Where to Look") == (
        "See events.log for the run history and the verification/ directory "
        "for verifier findings.")

    before = summary_composition(BASELINE)
    for heading in UNCHANGED_SECTIONS:
        assert f"## {heading}" in before, heading
    for literal in ("Escalation Summary",
                    "## Status\\nEscalated",
                    "## Where Execution Stopped\\nStage: ",
                    "retry count: ",
                    "See events.log for the run history and the ",
                    "verification/ directory for verifier findings."):
        assert literal in before, literal

    # The control: the sections this story added, absent at the baseline and
    # present in what the run wrote — so the presences above are not a search
    # that matches anything.
    assert "## Recommended Investigation" in text
    assert "## Recommended Investigation" not in before
    assert "## Outstanding Issues" not in before


def test_reason_is_still_the_section_immediately_after_status(
    exhausted_escalation,
):
    """`escalation_reason` splits on the next `##`, so a section inserted
    between the two would truncate every reason it reads.

    It stands on today's output alone: it never had anything to say about a
    coordinator recovered out of history, and shared the two-escalation
    fixture only because the fixture was there. story-029 split it off.
    """
    headings = [line for line in summary_of(exhausted_escalation).splitlines()
                if line.startswith("## ")]
    assert headings[:2] == ["## Status", "## Reason"]


def test_escalation_reason_returns_the_string_it_returned_before(
    exhausted_escalation,
):
    """The one reader of this file, held to the string it returns rather than
    to agreement between two implementations.

    The reason is named outright, and it is the same string the escalation
    event and `state.json`'s own reason carry — so this is the reader agreeing
    with the run rather than with itself.

    The control is a summary with a section inserted between Status and
    Reason, which the same reader truncates: that is what makes the equality
    above the reader working rather than the reader having stopped reading.
    """
    run_dir = run_dir_of(exhausted_escalation)
    reason = story_coordinator.escalation_reason(run_dir)

    assert reason == "verification failed and retries are exhausted"
    assert reason in (run_dir / "events.log").read_text(encoding="utf-8")

    summary = summary_of(exhausted_escalation)
    (run_dir / "escalation-summary.md").write_text(
        summary.replace(reason, "something else entirely", 1), encoding="utf-8")
    assert story_coordinator.escalation_reason(run_dir) == "something else entirely"


#: The files an escalation at the retry ceiling leaves at the run-directory
#: root: every artifact a stage of the workflow declares, as an output or as
#: an artifact its schemas name, taken from the definition this module runs,
#: and the coordinator's own files beside them. Every one of them predates
#: this story: each section the story added renders an artifact that already
#: existed, so the story added no file to this set. Every stage runs before
#: the run escalates at the verifier, so each has already written its
#: artifacts.
ESCALATION_RUN_DIRECTORY = {
    *(artifact for stage in WORKFLOW["stages"]
      for artifact in (*stage.get("outputs", ()), *stage.get("schemas", {}))),
    # The canonical clean-clone record, named off its declaration: since
    # story-286 the run is made before every verification, so a run that
    # escalates at a verdict has written it too.
    *(stage["clean_clone"]["result"] for stage in WORKFLOW["stages"]
      if "clean_clone" in stage),
    "escalation-summary.md", "events.log", "execution-history.json",
    "retry-history.json", "state.json",
}

#: The rendered prompts, one per stage and attempt. Named by shape rather than
#: enumerated, because how many there are is a property of the run's retry
#: count rather than of what this story did.
RENDERED_PROMPT = "prompt-"

#: The signature of the target tree the coordinator captures before each stage
#: that declares a changed-files record. Named by shape for the reason the
#: prompts are, and derived from the function that writes the name so the two
#: cannot drift: how many there are is a property of how many stages declare a
#: record, and story-111 introduced it rather than the story this module is
#: about.
TREE_SIGNATURE = story_coordinator.stage_signature_file("").partition(".")[0]

#: The pre-stage artifact snapshot the coordinator persists for a stage to
#: read, taken from the coordinator's own name for it so the two cannot drift.
#: Excluded for the reason the signature above is: a-stage-can-check-its-own-
#: outputs introduced it rather than the story this module is about.
OUTPUT_BASELINE = story_coordinator.OUTPUT_BASELINE

#: The reference each turn of a stage is judged against, which the coordinator
#: writes before a turn's first invocation for every stage declaring a
#: changed-files record. Named by shape and derived from the function that
#: writes the name, for the reason the tree signature is: how many there are is
#: a property of how many stages declare a record, and story-270 introduced it
#: rather than the story this module is about.
TURN_REFERENCE = story_coordinator.turn_reference_file("").partition(".")[0]

#: The pair each verification's fresh-clone run is retained under, beside the
#: canonical record, keyed by the attempt and the verification. Named by shape
#: through the coordinator's own functions, wildcarded, for the reason the
#: turn reference is: how many there are is a property of how many
#: verifications the run made, and story-286 introduced them rather than the
#: story this module is about.
RETAINED_CLEAN_CLONE = story_coordinator.retained_suite_result_file(
    conftest.CLEAN_CLONE_RESULT, conftest.VERIFYING_STAGE, "*", "*")
RETAINED_CLEAN_CLONE_OUTPUT = story_coordinator.suite_output_file(
    RETAINED_CLEAN_CLONE)


#: The copy of what each whole-suite run prints, written as it prints it, taken
#: from the coordinator's own name for it. Excluded for the reason the output
#: baseline is: story-313 introduced it rather than the story this module is
#: about.
SUITE_COPY = story_coordinator.SUITE_COPY


def retained_clean_clone(name: str) -> bool:
    return (fnmatch.fnmatch(name, RETAINED_CLEAN_CLONE)
            or fnmatch.fnmatch(name, RETAINED_CLEAN_CLONE_OUTPUT))


def test_an_escalation_writes_no_new_file_to_the_run_directory(
    exhausted_escalation,
):
    """Every new section renders an artifact that already existed, stated as
    the run directory's own contents rather than as equality with a directory
    a recovered module produced.

    The set is the workflow's stage artifacts and the coordinator's own
    files, and every name in it predates this story, as its definition says.

    The controls: the directory is populated rather than empty, and a file
    added to it is reported — so "no new file" is a reading that can see one.
    """
    run_dir = run_dir_of(exhausted_escalation)
    present = {path.name for path in run_dir.iterdir() if path.is_file()
               and not path.name.startswith(RENDERED_PROMPT)
               and not path.name.startswith(TREE_SIGNATURE)
               and not path.name.startswith(TURN_REFERENCE)
               and not retained_clean_clone(path.name)
               and path.name not in (OUTPUT_BASELINE, SUITE_COPY)}

    # The exclusion sees the retained pairs this run wrote, so it is not
    # excluding by a pattern that matches nothing.
    assert any(retained_clean_clone(path.name) for path in run_dir.iterdir())
    assert present <= ESCALATION_RUN_DIRECTORY, present - ESCALATION_RUN_DIRECTORY
    assert "escalation-summary.md" in present
    assert "state.json" in present

    (run_dir / "a-new-artifact.json").write_text("{}\n", encoding="utf-8")
    assert {path.name for path in run_dir.iterdir() if path.is_file()
            and not path.name.startswith(RENDERED_PROMPT)} != present


# --------------------------------------------------------------------------
# The whole summary, against the standing contract
# --------------------------------------------------------------------------


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_every_shape_satisfies_the_standing_contract(shape, request):
    """The contract in `tests/test_coordinator_contract.py` states these
    sections for every escalation; each shape here is one it must hold for,
    with that run's own artifacts saying which conditional sections are due."""
    sys.path.insert(0, str(Path(__file__).parent))
    from test_coordinator_contract import escalation_summary_problems

    target = request.getfixturevalue(shape)
    run_dir = run_dir_of(target)
    state = state_of(target)
    verdict_path = run_dir / conftest.VERIFICATION_RESULT
    verdict = (json.loads(verdict_path.read_text(encoding="utf-8"))
               if verdict_path.is_file() else {})

    assert escalation_summary_problems(
        summary_of(target),
        story_id=state["story_id"],
        stage=state["current_stage"],
        retry_count=state["retry_count"],
        blocking_issues=(verdict.get("blocking_issues", [])
                         if verdict.get("status") == "failed" else []),
        retries=retry_records(run_dir),
    ) == []


# --------------------------------------------------------------------------
# What the run has cost, and what a resume restores
#
# story-062 made retry_count entry-scoped: a resume restores the run's attempt
# allowance by zeroing it. The book asks that a resumed run report the
# accumulated total, so a developer decides with the number in front of them,
# and the section a developer reads for that decision is this one. Both
# additions are facts every escalation has, so they are asserted on every
# shape rather than on the one that has a retry history.
# --------------------------------------------------------------------------


def stated_total(investigation: str) -> int:
    """The number of attempts the section says the run has taken.

    Read out of the prose rather than compared with a rendered sentence, so
    the assertion is about the count being right rather than about the wording
    carrying it.
    """
    stated = re.findall(r"(\d+) attempt", investigation)
    assert len(stated) == 1, investigation
    return int(stated[0])


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_every_escalation_reports_what_the_run_has_cost_so_far(shape, request):
    """The accumulated total, checked against the record rather than against
    the way the coordinator composes it: one attempt opens the entry and
    `retry-history.json` holds one record per retry taken, so a run in its
    first entry has taken one more attempt than it has records.

    A run resumed more than once is the case this arithmetic could still get
    wrong, and it is asserted where such a run exists —
    `tests/test_resume_restores_the_allowance.py` drives one and compares the
    number against the attempts its own runner counted.
    """
    target = request.getfixturevalue(shape)
    investigation = section(summary_of(target), "Recommended Investigation")
    state = state_of(target)

    assert state["resume_count"] == 0, "these shapes are all first entries"
    assert stated_total(investigation) == len(retry_records(run_dir_of(target))) + 1


@pytest.mark.parametrize("shape", ALL_SHAPES)
def test_every_escalation_says_what_a_resume_does_to_the_allowance(shape, request):
    """Stated on every shape, including the ones that never reached a verdict
    and never took a retry: what a resume does to the allowance is a fact a
    developer reading a summary decides from. Nothing here branches on the
    reason, which `test_no_section_is_keyed_off_the_escalation_reasons_text`
    states from the other side.

    Since story-250 there are two such facts, chosen by what the run recorded
    rather than by why it says it stopped. A stop that recorded a check it
    could not run may be resumed by running that check again in the same
    entry, so its section says the retry count and the spending allowance stay
    where they are for that resume, and never says in every other shape's
    words that the retry count goes back to zero. It says too that a resume
    re-entering the stage instead restores them, which is how such a stop is
    resumed where it could not commit what the run left. Every other shape
    says a resume restores the allowance. Each branch is the other's control:
    the phrase one shape must not carry is shown carried by the rest.
    """
    target = request.getfixturevalue(shape)
    investigation = section(summary_of(target), "Recommended Investigation").lower()

    assert "allowance" in investigation
    if state_of(target)["unrun_check"]:
        assert "spending allowance stay where they are" in investigation
        assert "retry count goes back to zero" not in investigation
    else:
        assert "restores" in investigation
        assert "retry count goes back to zero" in investigation


def test_the_added_sentences_claim_no_commit_on_a_run_that_recorded_none(
    escalated_without_a_commit,
):
    """The story forbids the word this section already uses for a committed
    escalation from appearing in what it added, because an existing assertion
    requires its absence from a run that recorded no commit. Stated over the
    added text itself so the constraint is checked where it applies rather
    than only over the section as a whole.

    The control is the run beside it, which did record a commit and does say
    so — `test_the_commit_claim_is_made_only_when_a_commit_was_recorded` holds
    that pairing, and this states the added paragraph is not what would break
    it.
    """
    investigation = section(summary_of(escalated_without_a_commit),
                            "Recommended Investigation")
    added = [block for block in investigation.split("\n\n")
             if "allowance" in block]

    assert len(added) == 1, investigation
    assert "committed" not in added[0]


#: The paragraph story-062 added to this section, as it stands in the composing
#: source. Taking it out leaves the summary the story found, which is what the
#: sections it left alone are compared against. `load_mutant` fails if the
#: anchor has moved, so this cannot quietly become a mutation that changes
#: nothing.
#:
#: Since story-250 it is the `else` of a branch chosen by whether the stop
#: recorded a check it could not run, so it is taken out with the `else` that
#: holds it: what is left composes exactly as the source did without the
#: paragraph for every run carrying no such record, which the exhausted
#: escalation this is composed against does not.
THE_ADDED_PARAGRAPH = """\
    else:
        blocks.append(
            f"This run has taken {accumulated_attempts(run_dir, state)} attempt(s) "
            f"in all, across {state.resume_count + 1} entry(s) of it. Resuming "
            f"opens another entry and restores the run's attempt allowance: the "
            f"retry count goes back to zero, so a failing verdict after the resume "
            f"takes a retry rather than stopping the run again at the ceiling. "
            f"Nothing already taken is discarded — the run's records account for "
            f"every attempt on both sides of a resume, and each earlier entry's "
            f"artifacts move under resumes/resume-K/."
        )
"""


def test_the_summary_is_unchanged_apart_from_the_paragraph_this_story_added(
    exhausted_escalation, tmp_path,
):
    """The whole summary, either side of the addition, composed against one run
    directory: the heading and every section but Recommended Investigation are
    byte for byte what they were, and that one section gains a paragraph and
    keeps the ones it had.

    The comparison is against today's composing source with the added
    paragraph taken out — a working-tree mutation, which is what a control
    demonstrating that a change is confined is allowed to be. That this is not
    two readings of one unchanged file is the first assertion: the two
    summaries differ, and the last says where.
    """
    run_dir = run_dir_of(exhausted_escalation)
    state = story_coordinator.RunState(**state_of(exhausted_escalation))
    reason = story_coordinator.escalation_reason(run_dir)
    without = load_mutant(COORDINATOR_PATH, [(THE_ADDED_PARAGRAPH, "")],
                          name="coordinator_without_the_added_paragraph",
                          tmp_path=tmp_path)

    text = story_coordinator.escalation_summary(run_dir, state, reason)
    before = without.escalation_summary(run_dir, state, reason)

    assert text != before
    assert text.splitlines()[0] == before.splitlines()[0]
    assert list(sections(text)) == list(sections(before))
    for heading in sections(before):
        if heading == "Recommended Investigation":
            continue
        assert section(text, heading) == section(before, heading), heading

    kept = section_body(before, "Recommended Investigation").split("\n\n")
    now = section_body(text, "Recommended Investigation").split("\n\n")
    assert [block for block in kept if block not in now] == []
    added = [block for block in now if block not in kept]
    assert len(added) == 1, added
    assert "allowance" in added[0]


# --------------------------------------------------------------------------
# story-250: the summary of a stop whose check could not run
#
# A stop only because a check the harness runs could not run at all records
# which check and which stage. A check after a stage's turn is run again
# without that stage's agent, in the same entry; the fresh-clone run comes
# before the verifier's turn, so its stop comes before the verifier has done
# anything and its resume runs the check and then takes that turn. Either way
# what the developer is told to do — and what they are told the resume will
# cost — is different from every other stop, and the section says so in a form
# chosen from that record.
# --------------------------------------------------------------------------


#: What the could-not-run form says of a stop after its stage's turn and must
#: never say of a stop at the fresh-clone run, which comes before the
#: verifier's turn: that the stage finished its work, that a re-entry takes
#: its turn again, and that the resume does not invoke the stage's agent.
SAID_ONLY_AFTER_A_TURN = ("finished its work", "takes its turn again",
                          "without invoking")

#: The checks a stop can record that run after their stage's turn: every one
#: the coordinator lists but the fresh-clone run.
AFTER_A_TURN = [check for check in story_coordinator.UNRUN_CHECKS
                if check != story_coordinator.UNRUN_CLEAN_CLONE]


def after_a_turn_record(check: str) -> dict:
    """A could-not-run record naming `check` on the writing stage, as a stop
    after that stage's turn writes it."""
    return {story_coordinator.UNRUN_CHECK: check,
            story_coordinator.UNRUN_STAGE: WRITING,
            story_coordinator.UNRUN_CONDITIONAL_WRITTEN: []}


def flat_investigation(run_dir: Path, state, reason: str, **changes) -> str:
    """The Recommended Investigation section composed for the run directory
    and `state` with `changes` made to it, its line breaks folded away."""
    return " ".join(investigation_of(story_coordinator, run_dir, state, reason,
                                     **changes).split())


def test_a_stop_whose_check_could_not_run_says_its_work_is_kept_and_how_it_resumes(
    escalated_because_a_check_could_not_run,
):
    """What the could-not-run form states of a stop at the fresh-clone run,
    read off a real stop's summary: the run stopped before the verifier's
    turn, which has done nothing, so nothing was judged; the stages before it
    keep their work; the resume runs the check again and then takes the
    verifier's turn; that resume is not refused for nothing having changed;
    the Reason is what to fix first; the retry count and the spending
    allowance stay where they are; and committing, changing the story or
    naming a stage re-enters the stage instead, a re-entry of the verifier
    running the check before its turn. It still names the resume command,
    `--stage` and the branch. Composed for the same stop where it could not
    commit, the form says the resume re-enters the verifier, restoring the
    allowance, and runs the check before its turn.

    Neither form says the verifier finished its work, that its turn is taken
    again or that its agent is not invoked. Those absences are read beside the
    form the same run directory and state get with the record naming the
    revert check on the writing stage, a check after that stage's turn, which
    carries each phrase — so each is one this reading finds where it is said.

    The check it names is the one the stop recorded, named in the words the
    coordinator names that check by, so the section is about this stop rather
    than a sentence any could-not-run stop would carry.
    """
    target = escalated_because_a_check_could_not_run
    state = state_of(target)
    investigation = " ".join(
        section(summary_of(target), "Recommended Investigation").split())
    recorded = state["unrun_check"][story_coordinator.UNRUN_CHECK]
    stage_name = state["unrun_check"][story_coordinator.UNRUN_STAGE]
    words = story_coordinator.unrun_check_words(recorded)

    assert recorded == story_coordinator.UNRUN_CLEAN_CLONE
    assert stage_name == state["current_stage"] == VERIFYING
    assert words in investigation
    assert f"stopped before the {stage_name} stage's turn" in investigation
    assert f"{stage_name} stage has done nothing" in investigation
    assert "nothing was judged" in investigation
    assert "is kept and will not be redone" in investigation
    assert (f"runs {words} again on the work as it stands and then takes the "
            f"{stage_name} stage's turn") in investigation
    assert "is not refused for nothing having changed" in investigation
    assert "Fix what the Reason section names first" in investigation
    assert ("the retry count and the spending allowance stay where they are"
            in investigation)
    assert "re-enters the stage instead" in investigation
    assert (f"a re-entry of the {stage_name} stage runs {words} before its "
            f"turn") in investigation
    assert story_coordinator.resume_command(STORY_ID) in investigation
    assert "--stage" in investigation
    assert state["branch"] in investigation

    run_dir = run_dir_of(target)
    shown = story_coordinator.RunState(**state)
    reason = story_coordinator.escalation_reason(run_dir)
    uncommitted = flat_investigation(run_dir, shown, reason,
                                     stop_could_not_commit=True)
    assert uncommitted != investigation
    assert f"stopped before the {stage_name} stage's turn" in uncommitted
    assert (f"re-enters the {stage_name} stage, restoring the allowance, and "
            f"that re-entry runs {words} before the {stage_name} stage's "
            f"turn") in uncommitted

    after_a_turn = [
        flat_investigation(run_dir, shown, reason,
                           unrun_check=after_a_turn_record(
                               story_coordinator.UNRUN_REVERT_CHECK),
                           stop_could_not_commit=could_not_commit)
        for could_not_commit in (False, True)
    ]
    for phrase in SAID_ONLY_AFTER_A_TURN:
        assert any(phrase in form for form in after_a_turn), phrase  # control
        assert phrase not in investigation, phrase
        assert phrase not in uncommitted, phrase


@pytest.mark.parametrize("check", AFTER_A_TURN)
def test_a_stop_whose_check_after_its_stages_turn_could_not_run_says_that_stage_finished_and_is_not_invoked(
    check, escalated_because_a_check_could_not_run,
):
    """The form a stop gets where the check that could not run comes after
    its stage's turn, for each such check the coordinator lists: composed of
    the fresh-clone stop's run directory and state with the record naming that
    check on the writing stage. The stage finished its work and nothing about
    it was judged; the work is kept and will not be redone; the resume runs
    the check again, and the checks after it, without invoking that stage's
    agent, and is not refused for nothing having changed; and a re-entry takes
    the stage's turn again and restores the allowance. Where the stop could
    not commit, the stage still finished its work, and the resume re-enters
    it, taking its turn again, rather than running the check again.

    The words are the coordinator's own for the check, so each form is about
    the check its record names.
    """
    target = escalated_because_a_check_could_not_run
    run_dir = run_dir_of(target)
    state = story_coordinator.RunState(**state_of(target))
    reason = story_coordinator.escalation_reason(run_dir)
    words = story_coordinator.unrun_check_words(check)
    record = after_a_turn_record(check)

    committed = flat_investigation(run_dir, state, reason, unrun_check=record)
    assert (f"The {WRITING} stage finished its work and nothing about that "
            f"work was judged") in committed
    assert words in committed
    assert "is kept and will not be redone" in committed
    assert (f"runs {words} again, and the checks after it, on the work as it "
            f"stands, without invoking the {WRITING} stage's agent") in committed
    assert "is not refused for nothing having changed" in committed
    assert ("re-enters the stage instead, which takes its turn again and "
            "restores the allowance") in committed

    uncommitted = flat_investigation(run_dir, state, reason, unrun_check=record,
                                     stop_could_not_commit=True)
    assert f"The {WRITING} stage finished its work" in uncommitted
    assert (f"re-enters the {WRITING} stage, which takes its turn again and "
            f"restores the allowance, rather than running {words} "
            f"again") in uncommitted


def test_the_record_changes_the_recommended_investigation_and_nothing_else(
    escalated_because_a_check_could_not_run,
):
    """The stop's own summary beside the summary of the same run directory and
    state with the record taken off: the heading and the Status, Reason, Where
    Execution Stopped and Where to Look sections are byte for byte the same,
    the sections come in the same order with Reason still immediately after
    Status, and only Recommended Investigation differs — so the record chooses
    that section's form and touches nothing else, and the summary without it
    is the one every other stop gets.

    The control is the difference itself: the two summaries are not equal, so
    the equalities above are not two renderings of one unchanged text.
    """
    run_dir = run_dir_of(escalated_because_a_check_could_not_run)
    state = story_coordinator.RunState(
        **state_of(escalated_because_a_check_could_not_run))
    reason = story_coordinator.escalation_reason(run_dir)
    assert state.unrun_check

    recorded = story_coordinator.escalation_summary(run_dir, state, reason)
    unrecorded = story_coordinator.escalation_summary(
        run_dir, dataclasses.replace(state, unrun_check={}), reason)

    assert recorded != unrecorded                                   # control
    assert recorded.splitlines()[0] == unrecorded.splitlines()[0]
    assert list(sections(recorded)) == list(sections(unrecorded))
    assert list(sections(recorded))[:2] == ["Status", "Reason"]
    for heading in UNCHANGED_SECTIONS:
        assert section(recorded, heading) == section(unrecorded, heading), heading
    assert section(recorded, "Recommended Investigation") \
        != section(unrecorded, "Recommended Investigation")


# --------------------------------------------------------------------------
# story-255: the stage the verifier named as where a resume should enter
#
# A verdict judging the work unfinishable by retry may name the stage the work
# picks up at once the blocker it describes is cleared. A stage the loaded
# workflow defines is recorded on the state, a resume given no stage enters it,
# and the summary's closing resume sentence says so. Every other section, Where
# Execution Stopped among them, keeps its text.
# --------------------------------------------------------------------------


#: The stage a verdict below names: defined by the fixture's workflow, and
#: neither the stage the escalation stops at nor the one a retry routes to, so
#: a sentence naming it is told apart from one naming either of those.
NAMED_STAGE = next(name for name in STAGE_NAMES
                   if name not in (VERIFIER_STAGE["name"], RETRY_STAGE))


#: What the resume paragraph says of a recorded stage: that the verifier named
#: it. A phrase rather than the word, because the fixture's judging stage is
#: itself named for what it does and every resume paragraph names the stage
#: the run stopped at.
VERIFIER_NAMED = "verifier named"


def resume_block(investigation: str) -> str:
    """The paragraph of a Recommended Investigation section that names the
    resume command, with its line breaks folded away."""
    (block,) = [" ".join(block.split()) for block in investigation.split("\n\n")
                if story_coordinator.resume_command(STORY_ID) in block]
    return block


def test_a_recorded_resume_stage_changes_the_resume_sentence_and_nothing_else(
    escalated_at_once,
):
    """The same run directory and state composed twice, differing only in a
    recorded resume stage. The heading and the Status, Reason, Where Execution
    Stopped and Where to Look sections are byte for byte the same, and so is
    every paragraph of Recommended Investigation but the one naming the
    resume command: that one names the recorded stage, says the verifier
    named it, still names the stage the run stopped at, and still says
    `--stage` overrides it.

    The control is the summary with nothing recorded, whose resume paragraph
    names the stage the run stopped at and not the recorded one — so the
    naming is the record's doing, and the equalities are not two renderings of
    one unchanged text."""
    run_dir = run_dir_of(escalated_at_once)
    state = story_coordinator.RunState(**state_of(escalated_at_once))
    reason = story_coordinator.escalation_reason(run_dir)
    assert state.recorded_resume_stage == ""
    assert NAMED_STAGE != state.current_stage

    recorded = story_coordinator.escalation_summary(
        run_dir, dataclasses.replace(state, recorded_resume_stage=NAMED_STAGE),
        reason)
    unrecorded = story_coordinator.escalation_summary(run_dir, state, reason)

    assert recorded != unrecorded                                   # control
    assert list(sections(recorded)) == list(sections(unrecorded))
    for heading in UNCHANGED_SECTIONS:
        assert section(recorded, heading) == section(unrecorded, heading), heading
    assert section_body(recorded, "Where Execution Stopped") == (
        f"Stage: {state.current_stage}, retry count: {state.retry_count}")

    with_stage = section(recorded, "Recommended Investigation")
    without = section(unrecorded, "Recommended Investigation")
    changed = [block for block in with_stage.split("\n\n")
               if block not in without.split("\n\n")]
    assert len(changed) == 1, changed
    named = resume_block(with_stage)
    assert " ".join(changed[0].split()) == named
    assert NAMED_STAGE in named
    assert VERIFIER_NAMED in named
    assert state.current_stage in named
    assert "--stage" in named
    plain = resume_block(without)
    assert NAMED_STAGE not in plain                                 # control
    assert VERIFIER_NAMED not in plain                              # control
    assert state.current_stage in plain


def test_a_verdict_naming_a_stage_writes_a_summary_naming_it(target, harness_root):
    """A real escalation on a verdict judging the work unfinishable and naming
    a stage the fixture defines: the state records the stage, and the summary
    the run wrote names it in the resume paragraph, saying the verifier named
    it, with Where Execution Stopped naming the stage the run stopped at.

    The control is a second run, on a target of its own, whose otherwise
    identical verdict names no stage: its state records none and its resume
    paragraph does not name the stage."""
    judged = {**failing(1, retry=False),
              "unfinishable_by_retry": "what remains needs a follow-on story"}
    escalate(target, harness_root,
             verdicts=[{**judged,
                        story_coordinator.RESUME_STAGE_FIELD: NAMED_STAGE}])
    state = state_of(target)
    assert state["recorded_resume_stage"] == NAMED_STAGE
    text = summary_of(target)
    named = resume_block(section(text, "Recommended Investigation"))
    assert NAMED_STAGE in named and VERIFIER_NAMED in named
    assert section_body(text, "Where Execution Stopped") == (
        f"Stage: {state['current_stage']}, retry count: {state['retry_count']}")
    assert state["current_stage"] != NAMED_STAGE

    unnamed = build_target(target.parent / "unnamed-target")
    escalate(unnamed, harness_root, verdicts=[judged])
    assert state_of(unnamed)["recorded_resume_stage"] == ""         # control
    plain = resume_block(section(summary_of(unnamed), "Recommended Investigation"))
    assert NAMED_STAGE not in plain and VERIFIER_NAMED not in plain


def sentences_of(investigation: str) -> list[str]:
    """A Recommended Investigation section read as sentences, with the
    section's line breaks folded away."""
    return re.split(r"(?<=\.)\s+", " ".join(investigation.split()))


def resume_split(investigation: str) -> list[str]:
    """The sentences of a Recommended Investigation section that say which
    stops resume with nothing changed and which are refused while nothing has
    — read as sentences, with the section's line breaks folded away."""
    return [sentence for sentence in sentences_of(investigation)
            if "nothing changed" in sentence or "unchanged" in sentence]


def missing_from(investigation: str, split: list[str]) -> list[str]:
    """The sentences of `split` that `investigation` does not carry."""
    flat = " ".join(investigation.split())
    return [sentence for sentence in split if sentence not in flat]


#: The could-not-run form's closing as it now ends, on the split both forms
#: share with this form's own kind of stop named inside it, and two closings
#: it had before: a sentence saying every other escalation is refused while
#: nothing has changed, which left out the stops that resume with nothing
#: changed; and the shared split alone, which left this form's own kind of
#: stop under the sentence saying every other escalation is refused.
#: `load_mutant` fails if the anchor has moved, so neither planted control can
#: quietly become one that changes nothing.
SHARED_CLOSING = (
    '            + committed_nothing\n'
    '            + _which_stops_resume_unchanged(UNRUN_STOP_RESUMES_UNCHANGED)\n'
)
REFUSED_CLOSING = (
    '            + committed_nothing\n'
    '            + f"Every other escalation is refused while the story artifact, "\n'
    '            f"the branch and the harness are all unchanged."\n'
)
SPLIT_ALONE_CLOSING = (
    '            + committed_nothing\n'
    '            + _which_stops_resume_unchanged()\n'
)


def test_a_stop_whose_check_could_not_run_says_which_stops_resume_with_nothing_changed(
    escalated_because_a_check_could_not_run, tmp_path,
):
    """The could-not-run form tells the developer the same thing about every
    other kind of stop that every other summary does: a run stopped because
    its retries were spent, its self-route budget was spent or a cost ceiling
    was reached resumes with nothing changed, and every other escalation is
    refused while nothing has changed. The split is read off the summary the
    same run directory gets without the record — the form every other stop
    gets — and is asserted to name each of those stops, so what the
    could-not-run form is held to is that split rather than any sentence
    about being refused.

    The planted control puts back the closing the could-not-run form had
    before it shared the split, a sentence saying only that every other
    escalation is refused while nothing has changed; the same reading finds
    the could-not-run summary it writes missing the sentence about the stops
    that resume.
    """
    run_dir = run_dir_of(escalated_because_a_check_could_not_run)
    state = story_coordinator.RunState(
        **state_of(escalated_because_a_check_could_not_run))
    reason = story_coordinator.escalation_reason(run_dir)
    assert state.unrun_check

    def investigation(module, recorded: bool) -> str:
        shown = state if recorded else dataclasses.replace(state, unrun_check={})
        return section(module.escalation_summary(run_dir, shown, reason),
                       "Recommended Investigation")

    split = resume_split(investigation(story_coordinator, recorded=False))
    stated = " ".join(split)
    assert "retries were spent" in stated
    assert "self-route budget was spent" in stated
    assert "cost ceiling was reached" in stated
    assert "resumes with nothing changed" in stated
    assert "refused" in stated

    assert missing_from(investigation(story_coordinator, recorded=True),
                        split) == []

    refused_alone = load_mutant(
        COORDINATOR_PATH, [(SHARED_CLOSING, REFUSED_CLOSING)],
        name="coordinator_whose_could_not_run_form_refuses_every_other",
        tmp_path=tmp_path)
    missing = missing_from(investigation(refused_alone, recorded=True), split)
    assert any("cost ceiling was reached" in sentence
               for sentence in missing), missing                    # control


def investigation_of(module, run_dir: Path, state, reason: str,
                     **changes) -> str:
    """The Recommended Investigation section `module` composes for the run
    directory and `state` with `changes` made to it."""
    shown = dataclasses.replace(state, **changes)
    return section(module.escalation_summary(run_dir, shown, reason),
                   "Recommended Investigation")


def named_inside_the_split(investigation: str, split: list[str]) -> list[str]:
    """The sentences of `investigation` about the resume of a stop whose check
    could not run that stand inside `split`: after its sentence naming the
    stops that resume with nothing changed and before its sentence saying
    every other escalation is refused. Where either of those is not carried,
    nothing stands inside it."""
    said = sentences_of(investigation)
    resumes = next(s for s in split if "resumes with nothing changed" in s)
    refused = next(s for s in split if "refused" in s)
    if resumes not in said or refused not in said:
        return []
    inside = said[said.index(resumes) + 1:said.index(refused)]
    return [s for s in inside if "could not run" in s and "resume" in s]


def test_a_stop_whose_check_could_not_run_names_its_own_kind_among_the_stops_that_resume(
    escalated_because_a_check_could_not_run, tmp_path,
):
    """The could-not-run form tells the developer its resume is not refused
    for nothing having changed, so the split it ends with must not leave this
    kind of stop under the sentence saying every other escalation is refused.
    A sentence naming a stop because a check could not run, and its resume,
    stands inside that split: after the sentence naming the stops that resume
    with nothing changed and before the one saying every other escalation is
    refused. The split is read off the summary the same run directory and
    state get with the record taken off — the form every other stop gets —
    and that summary carries no sentence about a check that could not run at
    all; the could-not-run form beside it is that absence's control.

    The planted control puts back the closing the could-not-run form had
    before it named its own kind: the shared split alone. That summary still
    carries both of the split's sentences, and still says earlier that a
    check could not run, so the same reading finding no such sentence inside
    the split shows it reads where the sentence stands and not whether the
    words occur somewhere — the contradiction that carrying the split's
    sentences alone let through.
    """
    run_dir = run_dir_of(escalated_because_a_check_could_not_run)
    state = story_coordinator.RunState(
        **state_of(escalated_because_a_check_could_not_run))
    reason = story_coordinator.escalation_reason(run_dir)
    assert state.unrun_check

    unrecorded = investigation_of(story_coordinator, run_dir, state, reason,
                                  unrun_check={})
    split = resume_split(unrecorded)
    recorded = investigation_of(story_coordinator, run_dir, state, reason)

    assert named_inside_the_split(recorded, split) != [], recorded
    assert [s for s in sentences_of(unrecorded) if "could not run" in s] == []

    split_alone = load_mutant(
        COORDINATOR_PATH, [(SHARED_CLOSING, SPLIT_ALONE_CLOSING)],
        name="coordinator_whose_could_not_run_form_ends_on_the_split_alone",
        tmp_path=tmp_path)
    contradicted = investigation_of(split_alone, run_dir, state, reason)
    assert missing_from(contradicted, split) == []
    assert any("could not run" in s for s in sentences_of(contradicted))
    assert named_inside_the_split(contradicted, split) == []        # control


#: What the could-not-run form says where its stop committed nothing, as
#: phrases of the sentence a reader is told it in: the stop had nothing to
#: commit, the resume compares the branch against the last escalation commit
#: the run made, and a run none of whose stops has committed has none.
COMMITTED_NOTHING_SAYS = ("nothing to commit",
                          "compares the branch against the last escalation commit",
                          "none of whose stops has committed")


def test_a_could_not_run_stop_that_committed_nothing_says_what_its_resume_compares(
    escalated_because_a_check_could_not_run,
):
    """A stop that committed nothing leaves the resume an earlier stop's
    escalation commit to compare the branch against, and a run none of whose
    stops has committed has none, so its resume re-enters the stage rather
    than running the check again. Composed with no escalation commit, the
    could-not-run form says so: this stop had nothing to commit, the resume
    compares the branch against the last escalation commit the run made, and
    a run none of whose stops has committed re-enters the stage.

    Composed with the commit the stop recorded it says none of that, and
    neither does the summary without the record, with the commit or without
    it. Each of those absences is read with the same phrases the form that
    committed nothing is shown carrying, which is their control.
    """
    run_dir = run_dir_of(escalated_because_a_check_could_not_run)
    state = story_coordinator.RunState(
        **state_of(escalated_because_a_check_could_not_run))
    reason = story_coordinator.escalation_reason(run_dir)
    assert state.unrun_check
    assert state.escalation_commit, "the shape was meant to commit at its stop"

    nothing_committed = investigation_of(story_coordinator, run_dir, state,
                                         reason, escalation_commit="")
    said = [s for s in sentences_of(nothing_committed)
            if all(phrase in s for phrase in COMMITTED_NOTHING_SAYS)]
    assert len(said) == 1, nothing_committed                        # control
    assert "re-enters the stage" in said[0]

    for changes in ({}, {"unrun_check": {}},
                    {"unrun_check": {}, "escalation_commit": ""}):
        flat = " ".join(investigation_of(story_coordinator, run_dir, state,
                                         reason, **changes).split())
        assert [phrase for phrase in COMMITTED_NOTHING_SAYS
                if phrase in flat] == [], changes
