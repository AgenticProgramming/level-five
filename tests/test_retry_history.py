"""story-012: retry-history.json, the backward-looking record of each attempt.

retry-guidance.json looks forward — it tells the next implementer attempt
what to fix. This story adds the artifact that looks backward: one entry per
retry a run actually took, naming the attempt that failed, the blocking
issues the verifier recorded against it, the stage execution was rerouted to,
the guidance that failure produced, and the attempts/attempt-N/ directory
story-010 archived that attempt's own artifacts into.

What these tests cover: the entry count for each run shape, the absence of
the file on a run that never retried, the two escalation paths that take no
retry and so write nothing, the correspondence between an entry and the
archive it names, the blocking issues carried field for field rather than
summarized, schema conformance, and that nothing routes on any of it.

Every absence asserted here is paired with a demonstration that the same
check reports the violation it exists to catch — against a mutated copy of
the coordinator loaded as its own module, or against a run shape where the
subject is present. `orchestration/` is never written to.
"""
import ast
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import first_retry_route, load_mutant
import conftest

import context_assembler
import harness_config
import run_status
import schema_validator
import story_coordinator
from agent_runner import AgentResult

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
#: The workflow these runs execute, assembled by the builder in
#: `tests/conftest.py` rather than resolved out of what this repository
#: deploys. story-048 made the change: the subject here is *what a retry
#: records* — one entry per routed attempt, naming where it went and what it
#: archived — and the stage list is an input to that question rather than its
#: subject.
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
        # Declared because a red fresh-clone run, made before each
        # verification this declaration turns on, is handed to the verifier
        # and writes no entry of its own, and an assertion below is about
        # that absence beside the entry the verdict on it writes.
        clean_clone={"result": conftest.CLEAN_CLONE_RESULT},
        retry_routing={"implementation-defect": {
            "stage": conftest.StageRef(0),
            "when": "the behaviour the story asked for is missing"}}),
    name="retry-history-workflow",
)

STAGE_NAMES = [stage["name"] for stage in WORKFLOW["stages"]]
WRITING, VALIDATING, DOCUMENTING, VERIFYING = STAGE_NAMES


@pytest.fixture
def configured_workflow() -> str:
    """Point the shared target fixture at the definition built above."""
    return WORKFLOW["name"]


#: The retry ceiling these runs execute under. It is this module's own, written
#: into the rules of the harness it builds, because the subject is what a retry
#: records and the ceiling is only an input to that: every count, attempt list
#: and verdict plan below is derived from it, so the ceiling this repository
#: deploys can change without moving any of them.
MAX_RETRIES = 3


def ceiling_rules() -> dict:
    """The harness's rules with the module's own retry ceiling written in.

    A module re-running the assertions below builds its harness with these,
    so it runs under the ceiling they are derived from.
    """
    return {**harness_config.load_rules(conftest.HARNESS_ROOT),
            "max_retries": MAX_RETRIES}


@pytest.fixture
def harness_root(tmp_path: Path) -> Path:
    """A harness root carrying that definition, under the module's own
    retry ceiling."""
    return conftest.materialize_workflow(
        WORKFLOW, tmp_path / "retry-history-harness", rules=ceiling_rules())


#: Read off the loaded workflow rather than written here, so this file names
#: no stage the definition does not.
VERIFIER_STAGE = next(s for s in WORKFLOW["stages"] if "on_failure" in s)
#: Since story-028 the route is a category-keyed table rather than a constant,
#: so the category a failing verdict names and the stage it routes to are read
#: off that table through the shared helper.
RETRY_CATEGORY, RETRY_STAGE = first_retry_route(WORKFLOW)

ARTIFACT = "retry-history.json"
#: The name the assembler reads the guidance by, which the harness fixes.
GUIDANCE_ARTIFACT = conftest.RETRY_GUIDANCE
HISTORY_SCHEMA = schema_validator.load_schema("retry-history")
GUIDANCE_SCHEMA = schema_validator.load_schema("retry-guidance")

PASS = {"status": "passed", "blocking_issues": [], "unverified": [],
        "retry_recommended": False}


def failing_verdict(attempt: int) -> dict:
    """A failing verdict whose fields all name the attempt that produced it.

    Every field differs per attempt, so an entry carrying the wrong attempt's
    findings — or a prose summary of them — is distinguishable from one
    carrying the right ones.
    """
    return {
        "status": "failed",
        "blocking_issues": [
            {
                "severity": "high",
                "issue": f"attempt {attempt} did not implement the sample behavior",
                "location": f"src/attempt_{attempt}.py",
                "required_behavior": f"the sample behavior exists after attempt {attempt}",
            },
            {
                "severity": "low",
                "issue": f"attempt {attempt} left a stray note",
                "location": f"src/notes_{attempt}.md",
                "required_behavior": f"no stray note after attempt {attempt}",
            },
        ],
        "unverified": [],
        "retry_recommended": True,
        "retry_target": RETRY_CATEGORY,
    }


def exhausting_verdicts() -> list[dict]:
    """A failing verdict for every attempt a run under the module's ceiling
    takes: one per retry, and one for the attempt the ceiling escalates."""
    return [failing_verdict(attempt) for attempt in range(1, MAX_RETRIES + 2)]


#: The attempts a run that exhausts the module's ceiling takes a retry after,
#: which are the attempts its history has an entry for.
RETRIED_ATTEMPTS = list(range(1, MAX_RETRIES + 1))


def guidance_for(attempt: int) -> dict:
    """The guidance the verifier writes for the attempt *after* `attempt`."""
    return {
        "current_focus": [{
            "focus": f"guidance issued after attempt {attempt}",
            "satisfied_when": f"attempt {attempt + 1} closes what it names",
        }],
        "preserve_behavior": ["existing behavior"],
        "retry_scope": [f"src/attempt_{attempt}.py"],
    }


def write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


class RetryRunner:
    """A fake agent runner whose artifacts name the attempt that wrote them.

    It also records, at the entry to every stage, whether the retry history
    existed yet — which is how "created at the first retry, never in advance"
    is checked as a fact about the run rather than about its final state.
    """

    def __init__(self, target_root: Path, verdicts: list[dict],
                 story_id: str = "story-001",
                 delete_history_each_stage: bool = False,
                 silent_on: tuple[int, ...] = ()):
        self.run_dir = conftest.run_dir_for(target_root, story_id)
        self.verdicts = list(verdicts)
        self.delete_history_each_stage = delete_history_each_stage
        #: The attempts whose failed verdict writes no guidance, so the
        #: guidance an earlier attempt's verdict wrote is left lying at the
        #: run root, addressed to an attempt that is over.
        self.silent_on = silent_on
        self.attempt = 1
        self.calls: list[str] = []
        #: (stage, whether retry-history.json existed when the stage started)
        self.history_seen: list[tuple[str, bool]] = []

    def __call__(self, prompt, *, stage, cwd, log_path, permission_mode, model,
                 allowed_tools=None, max_budget_usd=None, run_dir=None):
        self.calls.append(stage)
        self.history_seen.append((stage, (self.run_dir / ARTIFACT).is_file()))
        if self.delete_history_each_stage:
            path = self.run_dir / ARTIFACT
            if path.is_file():
                path.unlink()
        # Every retry returns to the same stage, so counting its calls is the
        # attempt number.
        self.attempt = max(1, self.calls.count(RETRY_STAGE))

        if stage == WRITING:
            write_json(self.run_dir / conftest.CHANGED_FILES, {
                "modified": ["src/app.py"],
                "created": [f"src/attempt_{self.attempt}.py"],
                "deleted": [],
            })
            (self.run_dir / conftest.IMPLEMENTATION_SUMMARY).write_text(
                f"Implemented on attempt {self.attempt}.\n", encoding="utf-8")
        elif stage == VALIDATING:
            write_json(self.run_dir / conftest.TEST_RESULTS, {
                "status": "passed", "tests_written": self.attempt,
                "tests_run": 5, "tests_passed": 5, "tests_failed": 0,
                "failures": [],
            })
            write_json(self.run_dir / conftest.TESTER_CHANGED_FILES, {
                "modified": [],
                "created": [f"tests/test_attempt_{self.attempt}.py"],
                "deleted": [],
            })
        elif stage == VERIFYING:
            # A failed verdict must account for the guidance in force for the
            # attempt it judges, or the coordinator escalates on the
            # mismatch. Every entry is reported unmet, which is the ordinary
            # under-delivery case and routes exactly as it always did.
            verdict = conftest.answering_guidance(
                self.verdicts.pop(0), self.run_dir)
            write_json(self.run_dir / conftest.VERIFICATION_RESULT, verdict)
            if verdict["status"] == "failed" and \
                    self.attempt not in self.silent_on:
                write_json(self.run_dir / GUIDANCE_ARTIFACT,
                           guidance_for(self.attempt))
        elif stage == DOCUMENTING:
            (self.run_dir / conftest.DOCUMENTATION_REPORT).write_text(
                f"Documented after attempt {self.attempt}.\n", encoding="utf-8")
            write_json(self.run_dir / conftest.DOCUMENTER_CHANGED_FILES,
                       {"modified": [], "created": [], "deleted": []})
        return AgentResult(ok=True, result_text=f"{stage} done")


def run_dir_of(target_root: Path, story_id: str = "story-001") -> Path:
    return conftest.run_dir_for(target_root, story_id)


def read_state(run_dir: Path) -> dict:
    return json.loads((run_dir / "state.json").read_text(encoding="utf-8"))


def records_of(run_dir: Path) -> list[dict]:
    return json.loads((run_dir / ARTIFACT).read_text(encoding="utf-8"))


def history_was_written(run_dir: Path) -> bool:
    """The one predicate every absence assertion below goes through.

    Stated once so the controls can drive the same code that the absence
    assertions do: a control that exercised a different check would say
    nothing about whether the assertion can fail.
    """
    return (run_dir / ARTIFACT).exists()


# --------------------------------------------------------------------------
# The four run shapes
# --------------------------------------------------------------------------


@pytest.fixture
def retry_then_pass(target_root, harness_root):
    runner = RetryRunner(target_root, [failing_verdict(1), PASS])
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 0
    return runner, run_dir_of(target_root)


@pytest.fixture
def retries_exhausted(target_root, harness_root):
    """Every retry the ceiling allows taken, then the ceiling escalates the
    attempt after the last of them."""
    runner = RetryRunner(target_root, exhausting_verdicts())
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 2
    return runner, run_dir_of(target_root)


@pytest.fixture
def never_retried(target_root, harness_root):
    runner = RetryRunner(target_root, [PASS])
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 0
    return runner, run_dir_of(target_root)


# --------------------------------------------------------------------------
# One entry per retry taken
# --------------------------------------------------------------------------


def test_retries_up_to_the_ceiling_then_an_escalation_produce_one_entry_per_retry(
    retries_exhausted,
):
    _, run_dir = retries_exhausted
    records = records_of(run_dir)
    assert [entry["attempt"] for entry in records] == RETRIED_ATTEMPTS
    assert [entry["retry_stage"] for entry in records] == [RETRY_STAGE] * MAX_RETRIES
    for attempt, entry in enumerate(records, start=1):
        assert entry["blocking_issues"] == failing_verdict(attempt)["blocking_issues"]


def test_one_retry_then_a_pass_produces_exactly_one_entry(retry_then_pass):
    _, run_dir = retry_then_pass
    records = records_of(run_dir)
    assert len(records) == 1
    assert records[0]["attempt"] == 1
    assert records[0]["retry_stage"] == RETRY_STAGE
    assert records[0]["blocking_issues"] == failing_verdict(1)["blocking_issues"]


@pytest.mark.parametrize("shape", ["retry_then_pass", "retries_exhausted"])
def test_the_entry_count_is_the_number_of_retries_the_run_took(shape, request):
    """The artifact and state.json agree about how many retries happened,
    without the artifact being what state.json is derived from."""
    _, run_dir = request.getfixturevalue(shape)
    assert len(records_of(run_dir)) == read_state(run_dir)["retry_count"]


def test_the_ceiling_escalation_adds_no_entry_of_its_own(retries_exhausted):
    """The attempt after the last retry ran and failed; it took no retry, so
    it has no entry.

    Its verification and its rendered prompt are asserted alongside, so this
    is not passing because the run stopped early.
    """
    _, run_dir = retries_exhausted
    state = read_state(run_dir)
    escalated = MAX_RETRIES + 1
    assert state["verification_iterations"] == escalated
    assert (run_dir / "verification" / f"iteration-{escalated}.json").is_file()
    assert (run_dir / story_coordinator.prompt_file(RETRY_STAGE, escalated)).is_file()
    assert [entry["attempt"] for entry in records_of(run_dir)] == RETRIED_ATTEMPTS


def _second_run(target_root: Path, harness_root: Path, tmp_path: Path,
                verdicts: list[dict], expected_code: int) -> Path:
    """Run a second shape against a pristine copy of the target repository.

    A run leaves its target finished — the coordinator refuses to re-run a
    story whose state has ended — so a test comparing two shapes needs two
    repositories. The copy is taken before either run touches it.
    """
    other = tmp_path / "second-target"
    shutil.copytree(target_root, other,
                    copy_function=story_coordinator.copy_with_current_access_time)
    runner = RetryRunner(other, verdicts)
    assert story_coordinator.run_story(
        "story-001", harness_root, other, runner) == expected_code
    return run_dir_of(other)


def test_a_run_that_never_retried_writes_no_history_at_all(
    target_root, harness_root, tmp_path,
):
    """The absence, with the run that does produce the file as its control.

    Both runs go through `history_was_written`; the completing run without a
    retry answers False and the retrying run answers True, so the predicate is
    looking at something that can differ.
    """
    retried = _second_run(target_root, harness_root, tmp_path,
                          [failing_verdict(1), PASS], 0)
    runner = RetryRunner(target_root, [PASS])
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 0

    completed = run_dir_of(target_root)
    assert read_state(completed)["retry_count"] == 0
    assert read_state(completed)["status"] == "completed"
    assert not history_was_written(completed)

    assert read_state(retried)["retry_count"] == 1
    assert history_was_written(retried)


def test_an_escalation_without_a_recommended_retry_writes_no_entry(
    target_root, harness_root, tmp_path,
):
    """The same failing verdict routes here; only retry_recommended differs.

    The control is that other run: identical blocking issues, a retry taken,
    and an entry written.
    """
    retried = _second_run(target_root, harness_root, tmp_path,
                          [failing_verdict(1), PASS], 0)
    verdict = {**failing_verdict(1), "retry_recommended": False}
    runner = RetryRunner(target_root, [verdict])
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 2

    escalated = run_dir_of(target_root)
    state = read_state(escalated)
    assert state["status"] == "escalated"
    assert state["retry_count"] == 0
    assert state["verification_iterations"] == 1
    assert not history_was_written(escalated)

    assert history_was_written(retried)
    assert records_of(retried)[0]["blocking_issues"] == verdict["blocking_issues"]


def test_no_empty_file_and_no_empty_array_is_left_behind(never_retried):
    """Absent is not the same as present-and-empty: a reader that globs the
    run directory must not find an artifact claiming zero retries."""
    _, run_dir = never_retried
    assert ARTIFACT not in [p.name for p in run_dir.rglob("*")]


def test_the_file_appears_at_the_first_retry_and_not_before(retry_then_pass):
    """Observed during the run, not inferred from its end state: absent when
    every stage of attempt 1 started, present when attempt 2's first stage
    did."""
    runner, _ = retry_then_pass
    assert runner.history_seen == [
        *[(stage, False) for stage in STAGE_NAMES],
        *[(stage, True) for stage in STAGE_NAMES],
    ]


# --------------------------------------------------------------------------
# What an entry says about the attempt it describes
# --------------------------------------------------------------------------


def test_each_entry_names_an_archive_directory_that_exists_in_the_run(
    retries_exhausted,
):
    _, run_dir = retries_exhausted
    for entry in records_of(run_dir):
        named = run_dir / entry["archive_directory"]
        assert entry["archive_directory"] == f"attempts/attempt-{entry['attempt']}"
        assert named.is_dir()
        assert list(named.iterdir())


def test_the_archive_an_entry_names_holds_that_attempts_own_artifacts(
    retries_exhausted,
):
    """The correspondence is checked against the archive's contents, not its
    name: attempt N's entry must point at the directory holding attempt N's
    work, which the stamped artifacts make distinguishable."""
    _, run_dir = retries_exhausted
    for entry in records_of(run_dir):
        attempt = entry["attempt"]
        archive = run_dir / entry["archive_directory"]
        assert (archive / conftest.IMPLEMENTATION_SUMMARY).read_text(
            encoding="utf-8") == f"Implemented on attempt {attempt}.\n"
        archived_verdict = json.loads(
            (archive / conftest.VERIFICATION_RESULT).read_text(encoding="utf-8"))
        assert archived_verdict["blocking_issues"] == entry["blocking_issues"]


def test_the_blocking_issues_are_the_verifiers_own_record_field_for_field(
    retries_exhausted,
):
    """Not a prose summary: every field the verifier recorded survives, with
    the same values, in the same order, and nothing is added."""
    _, run_dir = retries_exhausted
    for entry in records_of(run_dir):
        recorded = json.loads(
            (run_dir / "verification" / f"iteration-{entry['attempt']}.json"
             ).read_text(encoding="utf-8"))["blocking_issues"]
        assert entry["blocking_issues"] == recorded
        assert isinstance(entry["blocking_issues"], list)
        for issue in entry["blocking_issues"]:
            assert set(issue) == {"severity", "issue", "location",
                                  "required_behavior"}
        # Distinct severities in the fixture, so a check that collapsed them
        # to one value would show here.
        assert [issue["severity"] for issue in entry["blocking_issues"]] == [
            "high", "low"]


def test_each_entry_carries_the_guidance_written_for_the_following_attempt(
    retries_exhausted,
):
    _, run_dir = retries_exhausted
    for entry in records_of(run_dir):
        assert entry["guidance"] == guidance_for(entry["attempt"])
        assert schema_validator.validate(entry["guidance"], GUIDANCE_SCHEMA) == []


def test_the_entries_carry_different_attempts_findings(retries_exhausted):
    """Consecutive entries, compared against each other rather than each
    against a constant: an implementation that recorded the latest verdict
    twice would satisfy every per-entry check above and fail this one."""
    _, run_dir = retries_exhausted
    records = records_of(run_dir)
    assert len(records) >= 2, records
    for first, second in zip(records, records[1:]):
        assert first["blocking_issues"] != second["blocking_issues"]
        assert first["guidance"] != second["guidance"]
        assert first["archive_directory"] != second["archive_directory"]


# --------------------------------------------------------------------------
# The schema
# --------------------------------------------------------------------------


def test_the_schema_uses_only_the_keywords_the_validator_supports():
    assert schema_validator.unsupported_keywords(HISTORY_SCHEMA) == []
    assert schema_validator.validate([], HISTORY_SCHEMA) == []


def test_the_schema_is_declared_in_the_shipped_inventory():
    assert "retry-history" in schema_validator.shipped_schemas()
    assert (REPO_ROOT / "schemas" / "retry-history.schema.json").is_file()


@pytest.mark.parametrize("shape", ["retry_then_pass", "retries_exhausted"])
def test_the_history_a_retrying_run_produced_validates_against_the_schema(
    shape, request,
):
    _, run_dir = request.getfixturevalue(shape)
    assert schema_validator.validate(records_of(run_dir), HISTORY_SCHEMA) == []


def test_the_schema_catches_an_entry_missing_a_required_field(retry_then_pass):
    """The schema constrains something: it is not vacuously satisfied.

    The complete entry is the one a retrying run wrote, and the fields dropped
    from it are the ones the schema requires, so this follows the schema's
    required list wherever it moves and still shows an incomplete entry
    refused, naming the field it lacks.
    """
    _, run_dir = retry_then_pass
    (entry,) = records_of(run_dir)
    assert schema_validator.validate([entry], HISTORY_SCHEMA) == []
    required = HISTORY_SCHEMA["items"]["required"]
    assert required, "the schema requires no field of an entry"
    for name in required:
        incomplete = {key: value for key, value in entry.items() if key != name}
        errors = schema_validator.validate([incomplete], HISTORY_SCHEMA)
        assert len(errors) == 1, (name, errors)
        assert f"$[0].{name}" in errors[0] and "missing" in errors[0], errors


def test_the_schema_catches_a_severity_it_does_not_define():
    errors = schema_validator.validate(
        [{"attempt": 1, "retry_stage": RETRY_STAGE,
          "archive_directory": "attempts/attempt-1",
          "blocking_issues": [{"severity": "catastrophic", "issue": "x",
                               "location": "y", "required_behavior": "z"}]}],
        HISTORY_SCHEMA,
    )
    assert len(errors) == 1
    assert "$[0].blocking_issues[0].severity" in errors[0]


def test_the_schema_catches_an_attempt_that_is_not_a_number():
    errors = schema_validator.validate(
        [{"attempt": "one", "blocking_issues": [], "retry_stage": RETRY_STAGE,
          "archive_directory": "attempts/attempt-1"}],
        HISTORY_SCHEMA,
    )
    assert len(errors) == 1
    assert "$[0].attempt" in errors[0]


# --------------------------------------------------------------------------
# retry-guidance.json is untouched
# --------------------------------------------------------------------------


def test_the_guidance_is_still_written_by_the_verifier_in_the_same_place(
    retry_then_pass,
):
    """Same content, same location, same schema. The coordinator writes no
    guidance of its own: the file at the run root is byte-for-byte what the
    verifier stage wrote."""
    _, run_dir = retry_then_pass
    path = run_dir / GUIDANCE_ARTIFACT
    assert path.is_file()
    assert path.read_text(encoding="utf-8") == (
        json.dumps(guidance_for(1), indent=2) + "\n")
    assert schema_validator.validate(
        json.loads(path.read_text(encoding="utf-8")), GUIDANCE_SCHEMA) == []
    assert VERIFIER_STAGE["schemas"][GUIDANCE_ARTIFACT] == "retry-guidance"


def test_the_new_artifact_did_not_displace_the_guidance_in_the_prompt_context(
    retry_then_pass,
):
    """The forward-looking artifact still reaches the next attempt's prompt."""
    _, run_dir = retry_then_pass
    source = Path(context_assembler.__file__).read_text(encoding="utf-8")
    assert GUIDANCE_ARTIFACT in source
    rendered = (run_dir / f"prompt-{RETRY_STAGE}-attempt-2.md").read_text(
        encoding="utf-8")
    assert "guidance issued after attempt 1" in rendered
    # And the backward-looking record is not smuggled into the same prompt.
    assert "attempts/attempt-1" not in rendered


# --------------------------------------------------------------------------
# History is evidence, never state
# --------------------------------------------------------------------------

#: The only functions permitted to know the artifact exists: the path helper,
#: the reader the writer uses, and the writer — plus, since story-024, the one
#: function that renders the record into `escalation-summary.md`. Rendering a
#: recorded fact into a human report is not a routing decision: nothing
#: branches on what it reads and the summary routes nothing, which is exactly
#: what the scan below and its planted control still hold everywhere else.
#: Since story-062 the same reasoning admits the function that totals the
#: attempts a resumed run has taken in all. Counting a record is not a routing
#: decision either: nothing branches on what it reads, and the number it
#: returns is reported to a developer rather than compared against a ceiling —
#: retry_count is still the only thing max_retries is weighed against.
RECORD_AWARE = ("_retry_record_file", "load_retry_records", "append_retry_record",
                "_retry_history_section", "accumulated_attempts")

#: The three ways a function could reach the artifact.
RECORD_REFERENCES = ("load_retry_records", "_retry_record_file", "retry-history")


def record_readers(source: str) -> list[str]:
    """Every function outside the writer trio that reaches the artifact.

    Stated as a function so the control below can run the identical scan over
    a source that does reach it. `append_retry_record` call sites are writes
    and are not references this looks for.
    """
    offenders = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef) or node.name in RECORD_AWARE:
            continue
        text = ast.unparse(node)
        if any(reference in text for reference in RECORD_REFERENCES):
            offenders.append(node.name)
    return offenders


COORDINATOR_PATH = Path(story_coordinator.__file__)
COORDINATOR_SOURCE = COORDINATOR_PATH.read_text(encoding="utf-8")


def test_no_routing_decision_reads_the_retry_history():
    assert record_readers(COORDINATOR_SOURCE) == []
    # The reads in the module are the writer appending to what is there, the
    # escalation summary rendering it, and — since story-062 — the total the
    # summary and l5-status report of a resumed run.
    assert COORDINATOR_SOURCE.count("load_retry_records(") == 4
    body = ast.unparse(next(
        node for node in ast.parse(COORDINATOR_SOURCE).body
        if isinstance(node, ast.FunctionDef) and node.name == "append_retry_record"
    ))
    assert "load_retry_records(" in body


def test_the_reader_scan_reports_a_routing_read_that_was_planted():
    """The control: the same scan over a coordinator that branches on the
    artifact names the function that does it."""
    planted = COORDINATOR_SOURCE.replace(
        "    index = stage_names.index(state.current_stage)",
        "    if load_retry_records(run_dir):\n        return 9\n"
        "    index = stage_names.index(state.current_stage)",
        1,
    )
    assert planted != COORDINATOR_SOURCE
    assert record_readers(planted) == ["run_story"]


def test_no_other_module_reaches_the_artifact():
    for module in (context_assembler, run_status):
        source = Path(module.__file__).read_text(encoding="utf-8")
        for reference in RECORD_REFERENCES:
            assert reference not in source, (module.__name__, reference)
    # The control for the same three strings: they are present where the
    # artifact is actually written.
    assert all(reference in COORDINATOR_SOURCE for reference in RECORD_REFERENCES)


def test_a_run_whose_retry_history_keeps_disappearing_routes_identically(
    target_root, harness_root, tmp_path,
):
    """The functional proof that nothing routes on it: delete the artifact
    before every stage and the run takes the same path, reaches the same
    state, and writes the same log as a run that kept it."""
    control_root = tmp_path / "control-target"
    shutil.copytree(target_root, control_root,
                    copy_function=story_coordinator.copy_with_current_access_time)
    control = RetryRunner(control_root, exhausting_verdicts())
    assert story_coordinator.run_story(
        "story-001", harness_root, control_root, control) == 2

    runner = RetryRunner(target_root, exhausting_verdicts(),
                         delete_history_each_stage=True)
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 2

    run_dir, control_dir = run_dir_of(target_root), run_dir_of(control_root)
    assert runner.calls == control.calls
    # Every field but the escalation commit, which since story-020 records the
    # commit each escalation makes on its own branch: these are two copies of
    # one repository, so the two shas differ for a reason that has nothing to
    # do with routing. Compared field by field so a new field is included by
    # default rather than needing to be added here. Since story-286 the state
    # also keeps each fresh-clone run's record, whose output path is absolute
    # and so names the copy it was made in; each state is read with its own
    # copy's location written out of it, so those records are compared too,
    # all but the fields `_SET_ASIDE_FROM_A_RUNS_RECORD` names.
    volatile = {"escalation_commit"}
    ours = _routing_state(_located_alike(run_dir, target_root))
    theirs = _routing_state(_located_alike(control_dir, control_root))
    assert ({k: v for k, v in ours.items() if k not in volatile}
            == {k: v for k, v in theirs.items() if k not in volatile})
    assert _log_messages(run_dir) == _log_messages(control_dir)
    # The records set aside were there to set aside, and the field naming the
    # tree a run tested apart from the record directories, which is compared,
    # agrees between the two copies.
    assert ours["passing_runs"] and theirs["passing_runs"]
    for entry in ours["passing_runs"] + theirs["passing_runs"]:
        assert entry["fingerprint"] == entry["record"]["fingerprint"]
    assert [entry["fingerprint"] for entry in ours["passing_runs"]] == \
        [entry["fingerprint"] for entry in theirs["passing_runs"]]
    # And the control run did keep a full history, so the comparison above is
    # between a run missing the artifact and one that had it.
    assert [entry["attempt"] for entry in records_of(control_dir)] \
        == RETRIED_ATTEMPTS


#: What a target's own location is replaced by when two copies' states are
#: compared.
_THE_TARGET = "<the target>"


def _located_alike(run_dir: Path, target_root: Path) -> dict:
    """The state a run left, with every spelling of its target's location
    written as one placeholder, so two copies of one repository compare equal
    where they differ only in where they were made."""
    text = (run_dir / "state.json").read_text(encoding="utf-8")
    for spelling in sorted({str(target_root), str(target_root.resolve())},
                           key=len, reverse=True):
        text = text.replace(json.dumps(spelling)[1:-1], _THE_TARGET)
    return json.loads(text)


#: The fields of a passing fresh-clone run's record, kept on the state for a
#: later verification to reuse, that say where a copy of the run was made or
#: what its record directories held rather than how the run routed. Each is
#: set aside for the reason beside it; every other field of the record, and
#: of the state, is compared.
_SET_ASIDE_FROM_A_RUNS_RECORD = {
    # A fresh temporary directory each run builds its clone in, so two runs
    # never name the same one.
    "clone_path": "the scratch directory the clone was built in",
    # git's tree hash of the clone's whole tree, the run directory included:
    # one copy's run directory lost its retry history before every stage, so
    # the two hashes differ by exactly the artifact this test deletes. The
    # fingerprint, which is this hash with the record directories left out,
    # is compared instead.
    "tree": "the clone's whole tree, record directories included",
}


def _routing_state(state: dict) -> dict:
    """A state with the fields `_SET_ASIDE_FROM_A_RUNS_RECORD` names taken out
    of each passing run's kept record, and everything else as it was."""
    return {**state, "passing_runs": [
        {**entry, "record": {field: value
                             for field, value in entry["record"].items()
                             if field not in _SET_ASIDE_FROM_A_RUNS_RECORD}}
        for entry in state.get("passing_runs", [])]}


def _log_messages(run_dir: Path) -> list[str]:
    return [line.split("] ", 1)[1]
            for line in (run_dir / "events.log").read_text(
                encoding="utf-8").splitlines() if "] " in line]


def test_the_retry_ceiling_and_its_counters_are_unchanged(retries_exhausted):
    runner, run_dir = retries_exhausted
    state = read_state(run_dir)
    assert state["status"] == "escalated"
    assert state["retry_count"] == MAX_RETRIES
    assert state["verification_iterations"] == MAX_RETRIES + 1
    assert runner.calls.count(RETRY_STAGE) == MAX_RETRIES + 1
    # The run did not finish. Stated as the completion report's
    # absence rather than as the documenter never running: since
    # story-045 the documenter runs before the verifier.
    assert not (run_dir / "completion-report.md").is_file()
    assert (run_dir / "escalation-summary.md").is_file()


def test_execution_history_still_records_each_retry_decision(retries_exhausted):
    """The overlap is expected. This artifact is the retry-scoped record; the
    chronological stream still carries the same decisions among all events."""
    _, run_dir = retries_exhausted
    history = json.loads(
        (run_dir / "execution-history.json").read_text(encoding="utf-8"))
    decisions = [entry["retry_decision"] for entry in history
                 if "retry_decision" in entry]
    assert decisions == ["retry"] * MAX_RETRIES + ["escalate"]
    assert schema_validator.validate(
        history, schema_validator.load_schema("execution-history")) == []
    assert len(history) == len(_log_messages(run_dir))


# --------------------------------------------------------------------------
# The absences above, shown failing against a mutated coordinator
#
# Each mutant breaks exactly one guarantee this story is responsible for. The
# mutation is applied to a copy loaded as its own module; orchestration/ is
# never written to.
# --------------------------------------------------------------------------


#: The call the two escalation-path mutants insert, at the indentation of the
#: `return _escalate(` they precede.
_PLANTED_APPEND = (
    '                append_retry_record(run_dir, state.retry_count + 1, '
    'stage["on_failure"]["retry_routing"][verdict["retry_target"]]["stage"], '
    'verdict, conditional_artifacts(stage))\n'
)

MUTANTS = {
    "the artifact created in advance": (
        # Since story-256 the directory is made through the helper that names
        # it when it cannot be made.
        '    _make_directory(run_dir / "verification")\n',
        '    _make_directory(run_dir / "verification")\n'
        '    _retry_record_file(run_dir).write_text("[]\\n", encoding="utf-8")\n',
    ),
    "an entry written at the retry ceiling": (
        '                return _escalate(\n'
        '                    run_dir,\n'
        '                    state,\n'
        '                    "verification failed and retries are exhausted",\n',
        _PLANTED_APPEND
        + '                return _escalate(\n'
          '                    run_dir,\n'
          '                    state,\n'
          '                    "verification failed and retries are exhausted",\n',
    ),
    "an entry written where no retry was recommended": (
        '                return _escalate(\n'
        '                    run_dir,\n'
        '                    state,\n'
        '                    "verification failed and the verifier did not '
        'recommend a retry",\n',
        _PLANTED_APPEND
        + '                return _escalate(\n'
          '                    run_dir,\n'
          '                    state,\n'
          '                    "verification failed and the verifier did not '
          'recommend a retry",\n',
    ),
    # The read the guidance fix replaced: the artifacts the workflow declares
    # a stage may write, rather than the ones this attempt actually wrote.
    # Since story-286 the one path that appends an entry is a verdict's routed
    # retry, which reads that answer through `conditional_answer`; the checks
    # that could not run call it too, so the arguments around it — the
    # destination and the verdict — are what make this anchor that call and
    # no other.
    "the guidance read off the run root unconditionally": (
        '                    destination,\n'
        '                    verdict,\n'
        '                    conditional_answer(conditional),\n',
        '                    destination,\n'
        '                    verdict,\n'
        '                    conditional,\n',
    ),
}


def mutant(name: str, tmp_path: Path):
    """The named mutation applied to the working-tree coordinator.

    Built through `conftest.load_mutant` since story-029: the mutation-loading
    idiom this file shared byte for byte with `tests/test_story_014_validation.py`
    lives in one place, and it takes a working-tree path and its replacements
    rather than arbitrary source text, so source recovered out of git history
    is not a value it accepts. The mutations, their anchors and every
    assertion below are unchanged.
    """
    return load_mutant(
        COORDINATOR_PATH, [MUTANTS[name]],
        name=f"mutant_story_coordinator_{abs(hash(name))}", tmp_path=tmp_path)


def test_an_artifact_created_in_advance_is_caught(tmp_path, target_root,
                                                  harness_root):
    """The control for `test_a_run_that_never_retried_writes_no_history_at_all`
    and for `test_no_empty_file_and_no_empty_array_is_left_behind`."""
    module = mutant("the artifact created in advance", tmp_path)
    runner = RetryRunner(target_root, [PASS])
    assert module.run_story("story-001", harness_root, target_root, runner) == 0

    run_dir = run_dir_of(target_root)
    assert read_state(run_dir)["retry_count"] == 0
    assert history_was_written(run_dir)
    assert records_of(run_dir) == []
    assert ARTIFACT in [p.name for p in run_dir.rglob("*")]


def test_an_entry_written_at_the_retry_ceiling_is_caught(tmp_path, target_root,
                                                         harness_root):
    """The control for `test_the_ceiling_escalation_adds_no_entry_of_its_own` and
    for the entry count of an exhausted run."""
    module = mutant("an entry written at the retry ceiling", tmp_path)
    runner = RetryRunner(target_root, exhausting_verdicts())
    assert module.run_story("story-001", harness_root, target_root, runner) == 2

    run_dir = run_dir_of(target_root)
    assert [entry["attempt"] for entry in records_of(run_dir)] \
        == list(range(1, MAX_RETRIES + 2))
    assert len(records_of(run_dir)) != read_state(run_dir)["retry_count"]


def test_an_entry_written_without_a_recommended_retry_is_caught(
    tmp_path, target_root, harness_root,
):
    """The control for
    `test_an_escalation_without_a_recommended_retry_writes_no_entry`."""
    module = mutant("an entry written where no retry was recommended", tmp_path)
    verdict = {**failing_verdict(1), "retry_recommended": False}
    runner = RetryRunner(target_root, [verdict])
    assert module.run_story("story-001", harness_root, target_root, runner) == 2

    run_dir = run_dir_of(target_root)
    assert read_state(run_dir)["retry_count"] == 0
    assert history_was_written(run_dir)
    assert [entry["attempt"] for entry in records_of(run_dir)] == [1]


# --------------------------------------------------------------------------
# A red fresh-clone run writes no entry, and guidance stays with its attempt
#
# story-014 added a second rerouting path, a clean-clone failure after a
# passing verdict, which took a retry of its own. story-286 removed it: the
# fresh-clone run is made before each verification and a red one is handed to
# the verifier, so the one path that appends an entry is a verdict's routed
# retry. What these assert is what replaced that path — a red run adds no
# entry, and an attempt whose verdict wrote no guidance carries none, however
# stale a guidance the run root still holds.
# --------------------------------------------------------------------------


def _make_the_test_command_fail(target_root: Path) -> None:
    """Point the target's configured test command at a command that fails.

    Only the configuration changes; the red run below is the real check
    running the real command in a real clone. The edit is committed so the
    clone carries it.
    """
    config = target_root / ".harness" / "config.yaml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "test_command: echo tests-ok", "test_command: false"),
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(target_root), "add", "-A"], check=True,
                   capture_output=True, text=True)
    subprocess.run(
        ["git", "-C", str(target_root), "-c", "user.email=t@t",
         "-c", "user.name=t", "commit", "-q", "-m", "a failing test command"],
        check=True, capture_output=True, text=True,
    )


def _red_runs(run_dir: Path) -> list[dict]:
    """Every event recording a red fresh-clone run, read by its kind."""
    history = json.loads(
        (run_dir / "execution-history.json").read_text(encoding="utf-8"))
    return [entry for entry in history if entry["event"] == "clean-clone-failed"]


@pytest.fixture
def red_runs_handed_on(target_root, harness_root):
    """Every verification is given a red fresh-clone run: the first verdict
    fails and routes a retry, the second passes over its red run, and the run
    is refused at its end for the failure still outstanding."""
    _make_the_test_command_fail(target_root)
    runner = RetryRunner(target_root, [failing_verdict(1), PASS])
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 2
    return runner, run_dir_of(target_root)


@pytest.fixture
def guidance_left_lying(target_root, harness_root):
    """Attempt 1's verdict fails and writes guidance for attempt 2; attempt
    2's verdict fails and writes none; attempt 3 passes.

    The shape where guidance outlives the attempt it was written for: the
    conditional artifact is never cleared from the run root, so when attempt
    2's retry is routed the file lying there is attempt 1's, addressed to an
    attempt that is over.
    """
    runner = RetryRunner(target_root,
                         [failing_verdict(1), failing_verdict(2), PASS],
                         silent_on=(2,))
    assert story_coordinator.run_story(
        "story-001", harness_root, target_root, runner) == 0
    return runner, run_dir_of(target_root)


def test_a_red_run_handed_to_the_verifier_writes_no_entry_of_its_own(
    red_runs_handed_on,
):
    """Two verifications, each given a red run, and one retry, routed by the
    first verdict: the history holds that retry's entry and nothing for
    either red run. The entry the verdict wrote is the control for the
    absence — the same file, in the same run, does record a retry where one
    was taken."""
    runner, run_dir = red_runs_handed_on
    state = read_state(run_dir)

    assert runner.calls.count(VERIFYING) == 2
    assert len(_red_runs(run_dir)) == 2
    assert state["status"] == "escalated"
    assert state["unshadowed_suite_failure"]["exit_code"] != 0
    assert state["retry_count"] == 1
    records = records_of(run_dir)
    assert [entry["attempt"] for entry in records] == [1]
    assert len(records) == state["retry_count"]
    assert records[0]["retry_stage"] == RETRY_STAGE
    assert records[0]["blocking_issues"] == failing_verdict(1)["blocking_issues"]
    assert (run_dir / records[0]["archive_directory"]).is_dir()
    assert schema_validator.validate(records, HISTORY_SCHEMA) == []


def test_a_retry_whose_verdict_wrote_no_guidance_carries_none(
    guidance_left_lying,
):
    """The attempt's verdict wrote no guidance, so the optional field is
    absent rather than invented, and the history still validates. The entry
    before it, whose verdict did write guidance, carries it — so the absence
    is about what attempt 2 wrote rather than about entries that never carry
    any."""
    _, run_dir = guidance_left_lying
    records = records_of(run_dir)

    assert [entry["attempt"] for entry in records] == [1, 2]
    assert records[0]["guidance"] == guidance_for(1)
    assert "guidance" not in records[1]
    assert records[1]["blocking_issues"] == failing_verdict(2)["blocking_issues"]
    assert schema_validator.validate(records, HISTORY_SCHEMA) == []


def test_no_entry_carries_guidance_addressed_to_a_different_attempt(
    guidance_left_lying,
):
    """"The retry guidance written for the following attempt" — and no other.

    The guidance at the run root is not cleared between attempts, so it
    outlives the attempt it was written for. Attempt 1 failed verification and
    its guidance was written for attempt 2; attempt 2 then failed again and
    its verdict wrote none. Attempt 2's entry must therefore carry none — the
    field is optional precisely so an entry can stand without one. Carrying
    the file that happens to be lying at the root attributes attempt 1's
    guidance to attempt 2 and tells the documenter, the assist agent and the
    adjudicator that attempt 3 was instructed to do something nobody asked of
    it. The guidance in force for attempt 3 is empty for the same reason.

    The fixture stamps each guidance with the attempt it followed, so a
    correct entry for attempt N carries guidance_for(N) or nothing.
    """
    _, run_dir = guidance_left_lying
    records = records_of(run_dir)
    assert [entry["attempt"] for entry in records] == [1, 2]
    # Attempt 1's entry is the control: guidance was written for the attempt
    # that followed it, and the entry carries exactly that.
    assert records[0]["guidance"] == guidance_for(1)
    assert "guidance" not in records[1], records[1]["guidance"]
    # And the stale file really is lying at the root, so the assertion above
    # is not passing because there was nothing there to pick up.
    assert json.loads((run_dir / GUIDANCE_ARTIFACT).read_text(
        encoding="utf-8")) == guidance_for(1)


def test_a_coordinator_that_reads_the_root_guidance_carries_the_stale_one(
    tmp_path, target_root, harness_root,
):
    """The control for the absence in the test above.

    It asserts a field is *not* on an entry, which would read the same way if
    the shape never produced a stale file, if the entry never carried guidance
    at all, or if the check were looking at the wrong entry. So: the same run
    shape, against a coordinator whose verdict-routed retry passes the
    artifacts the workflow declares instead of the ones this attempt actually
    wrote — the read the fix replaced — and attempt 2's entry does carry
    attempt 1's guidance, addressed to an attempt nobody wrote it for.
    """
    module = mutant("the guidance read off the run root unconditionally",
                    tmp_path)
    runner = RetryRunner(target_root,
                         [failing_verdict(1), failing_verdict(2), PASS],
                         silent_on=(2,))
    assert module.run_story("story-001", harness_root, target_root, runner) == 0

    records = records_of(run_dir_of(target_root))
    assert [entry["attempt"] for entry in records] == [1, 2]
    assert records[1]["guidance"] == guidance_for(1)


def test_the_conditional_artifact_set_is_the_verifiers_guidance_and_no_other():
    """What the coordinator narrows is derived from the loaded workflow, not
    from an artifact name written into orchestration code."""
    assert story_coordinator.conditional_artifacts(VERIFIER_STAGE) == [
        GUIDANCE_ARTIFACT]
    for stage in WORKFLOW["stages"]:
        if stage is not VERIFIER_STAGE:
            assert story_coordinator.conditional_artifacts(stage) == []
    # The name appears nowhere in the code that locates or records it — it is
    # read off the stage. (It does appear in prose elsewhere in the module,
    # which is why this is scoped to the two functions rather than the file.)
    tree = ast.parse(COORDINATOR_SOURCE)
    for name in ("conditional_artifacts", "append_retry_record"):
        node = next(n for n in tree.body
                    if isinstance(n, ast.FunctionDef) and n.name == name)
        assert GUIDANCE_ARTIFACT not in ast.unparse(node), name
    # The control for that absence: the same scan over a copy that does name
    # the artifact reports it.
    planted = ast.parse(COORDINATOR_SOURCE.replace(
        'def conditional_artifacts(stage: dict) -> list[str]:',
        'def conditional_artifacts(stage: dict) -> list[str]:\n'
        f'    _ = "{GUIDANCE_ARTIFACT}"', 1))
    node = next(n for n in planted.body
                if isinstance(n, ast.FunctionDef)
                and n.name == "conditional_artifacts")
    assert GUIDANCE_ARTIFACT in ast.unparse(node)


def test_an_artifact_left_untouched_across_a_window_counts_as_unwritten(
    tmp_path,
):
    """The predicate the fix turns on, exercised directly.

    The absence — "this attempt wrote no guidance" — is asserted against a
    file that is present the whole time, and the control is the same window
    with a write inside it.
    """
    (tmp_path / GUIDANCE_ARTIFACT).write_text(
        json.dumps(guidance_for(1)), encoding="utf-8")
    artifacts = [GUIDANCE_ARTIFACT]

    before = story_coordinator.artifact_signatures(tmp_path, artifacts)
    assert before  # the file is there; the window is not looking at nothing
    assert story_coordinator.artifacts_written_since(
        tmp_path, artifacts, before) == []

    write_json(tmp_path / GUIDANCE_ARTIFACT, guidance_for(2))
    assert story_coordinator.artifacts_written_since(
        tmp_path, artifacts, before) == [GUIDANCE_ARTIFACT]


def test_an_artifact_that_did_not_exist_before_the_window_counts_as_written(
    tmp_path,
):
    artifacts = [GUIDANCE_ARTIFACT]
    before = story_coordinator.artifact_signatures(tmp_path, artifacts)
    assert before == {}
    assert story_coordinator.artifacts_written_since(
        tmp_path, artifacts, before) == []

    write_json(tmp_path / GUIDANCE_ARTIFACT, guidance_for(1))
    assert story_coordinator.artifacts_written_since(
        tmp_path, artifacts, before) == [GUIDANCE_ARTIFACT]
