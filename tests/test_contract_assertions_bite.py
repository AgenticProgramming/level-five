"""story-016 validation: the coordinator's shape contracts really bite.

story-016 replaces six equality-with-a-historical-implementation tests with
direct assertions about the shapes the coordinator writes, in
`tests/test_coordinator_contract.py`. The one thing that must be true of a
replacement like that is the thing the story says it exists to remove: an
assertion that passes regardless of what the coordinator writes. So this
file does not read the new assertions and agree with them — it violates each
shape *in the coordinator itself* and runs the contract file against the
result, asserting the named contract goes red.

Mutation works on a throwaway repo: `orchestration/` is copied and edited,
every other top-level path is symlinked back at the real one, and pytest
runs there. Nothing under `orchestration/` in this repository is written. An
unmutated copy is run the same way first, so a red under mutation is the
mutation's and not the copy's.

The name-matching scan this file used to carry — "no module under `tests/`
loads a coordinator out of git history", matched on the names of two helpers
— was superseded by story-029. Four modules written after it defined their
own helpers under different names and went unreported; the replacement is a
structural rule in `tests/test_baseline_honesty.py` that names no helper.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import story_coordinator

REPO_ROOT = Path(story_coordinator.__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"
CONTRACT_FILE = TESTS_DIR / "test_coordinator_contract.py"

# --------------------------------------------------------------------------
# Running the contract file against a mutated coordinator
# --------------------------------------------------------------------------


def mutant_repo(tmp_path: Path, replacements: list[tuple[str, str]]) -> Path:
    """A repo whose `orchestration/` is a mutated copy of this one's.

    Everything else — `workflows/`, `schemas/`, `prompts/`, `.git` — is
    symlinked at the real thing, so the copy is cheap and the contract file
    reads the same workflow definition it reads here.
    """
    root = tmp_path / "mutant-repo"
    root.mkdir()
    skip = {"orchestration", "tests", ".venv", ".harness", "__pycache__"}
    for entry in REPO_ROOT.iterdir():
        if entry.name not in skip:
            conftest.shared_into(entry, root / entry.name)
    shutil.copytree(REPO_ROOT / "orchestration", root / "orchestration",
                    ignore=shutil.ignore_patterns("__pycache__"),
                    copy_function=story_coordinator.copy_with_current_access_time)
    (root / "tests").mkdir()
    # `machine_load.py` alongside the shared module because `conftest.py`
    # imports the inconclusive-result ceiling's hooks from it, and
    # `whole_module_split.py` because `conftest.py` registers it as a plugin.
    for name in ("conftest.py", "machine_load.py", "whole_module_split.py",
                 CONTRACT_FILE.name):
        shutil.copy(TESTS_DIR / name, root / "tests" / name)
    # `.harness/` is not symlinked, so a run started in here cannot write into
    # the real one. Its config file is copied in all the same: a workflow
    # declaration may reference configuration, so a root with no config has no
    # answer for the reference and cannot load the definition at all.
    (root / ".harness").mkdir()
    shutil.copy(REPO_ROOT / ".harness" / "config.yaml",
                root / ".harness" / "config.yaml")

    path = root / "orchestration" / "story_coordinator.py"
    source = path.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in source, f"the coordinator no longer contains: {old!r}"
        source = source.replace(old, new, 1)
    path.write_text(source, encoding="utf-8")
    return root


def run_contract(root: Path, names: tuple[str, ...] = ()) -> tuple[int, str]:
    """Run the contract file in `root`; return its exit code and output."""
    command = [sys.executable, "-m", "pytest", f"tests/{CONTRACT_FILE.name}",
               "-q", "-p", "no:cacheprovider"]
    if names:
        command += ["-k", " or ".join(names)]
    # Pin the width pytest formats its summary to. Left to the environment it
    # is the developer's terminal locally and the runner's in CI, so the same
    # failure prints differently in the two places and anything reading this
    # output diverges between them. A fixed wide value makes a local run print
    # what CI prints.
    env = {**os.environ, "COLUMNS": "240"}
    result = subprocess.run(command, cwd=root, capture_output=True, text=True,
                            env=env)
    return result.returncode, result.stdout + result.stderr


def failing_tests(output: str) -> set[str]:
    """The tests pytest's summary reports as failed, by name.

    The node id is taken up to the first space, because pytest appends
    ` - <message>` to the summary line only when the terminal is wide enough
    to hold it. Parsing to end-of-line reads the name plus the message on a
    wide terminal and the bare name on a narrow one, so a test asserting on
    these names passes locally and fails in CI purely on terminal width.
    """
    return {
        line.split("::", 1)[1].split("[", 1)[0].split(" ", 1)[0].strip()
        for line in output.splitlines()
        if line.startswith("FAILED") and "::" in line
    }


#: Each entry violates one shape the contract names, and names the contract
#: tests that must go red — the failure has to be the one the shape predicts,
#: not any failure. Keyed by what the violation is, because that is what a
#: reader of a failure here needs to know.
VIOLATIONS = {
    "a separator inserted into the events.log line format": (
        [('_append_text(run_dir / "events.log", f"[{stamp}] {message}\\n")',
          '_append_text(run_dir / "events.log", f"[{stamp}] :: {message}\\n")')],
        ("test_every_events_log_line_matches_the_frozen_format",),
    ),
    # The contract reads RunState's fields rather than a typed copy of them, so
    # a well-formed field added to the dataclass is written and held, and is
    # no violation at all. What it still catches is a field added that
    # state.json does not carry as declared: here one whose default is not of
    # the type it declares, the mistake a dataclass itself never reports.
    "a field added to RunState": (
        [("    artifacts: list[str] = field(default_factory=list)",
          "    artifacts: list[str] = field(default_factory=list)\n"
          "    mood: int = None")],
        ("test_state_json_holds_the_fields_run_state_declares",),
    ),
    "a field written to state.json that RunState does not declare": (
        [("json.dumps(asdict(state), indent=2)",
          'json.dumps(asdict(state) | {"mood": "hopeful"}, indent=2)')],
        ("test_state_json_holds_the_fields_run_state_declares",),
    ),
    "a field written to state.json with the wrong type": (
        [("json.dumps(asdict(state), indent=2)",
          'json.dumps(asdict(state) | {"retry_count": str(state.retry_count)}, '
          "indent=2)")],
        ("test_state_json_holds_the_fields_run_state_declares",),
    ),
    "a status outside the pinned set": (
        [('    state.status = "completed"', '    state.status = "finished"')],
        ("test_a_completed_run_ends_completed",
         "test_the_coordinator_writes_no_status_outside_the_pinned_set"),
    ),
    # story-319 moved the form into `local_time`, so the mutation is repointed
    # at the line that now writes the stamp through it. It writes a zone after
    # the stamp the declared form gives, so the stamp is no longer one the form
    # reads, whatever form is declared, where the mutation before relied on the
    # form holding a space. The expected failure is the one it was.
    "a changed timestamp format in the events.log line": (
        [("stamp = local_time.written()",
          'stamp = local_time.written() + " UTC"')],
        ("test_every_events_log_line_matches_the_frozen_format",),
    ),
    # story-024 moved the summary's composition out of `_escalate` into the
    # module-level `escalation_summary`, so these five mutations are repointed
    # at the text where each part is now written. Every subject, replacement
    # and expected failure is the one it was.
    "an escalation summary whose heading stops naming the story": (
        [('f"# {state.story_id} Escalation Summary"',
          'f"# Escalation Summary"')],
        ("test_the_escalation_summary_holds_its_five_parts",),
    ),
    "an escalation summary that stops reporting the escalated status": (
        [('f"## Status\\nEscalated"', 'f"## Status"')],
        ("test_the_escalation_summary_holds_its_five_parts",),
    ),
    "an escalation summary that stops pointing at the verification directory": (
        [('f"verification/ directory for verifier findings.",',
          'f"the verifier findings.",')],
        ("test_the_escalation_summary_holds_its_five_parts",),
    ),
    "an escalation summary with no reason": (
        [('f"## Reason\\n{reason}"', '""')],
        ("test_the_escalation_summary_holds_its_five_parts",),
    ),
    "an escalation summary that drops the retry count": (
        [('f"retry count: {state.retry_count}"', '""')],
        ("test_the_escalation_summary_holds_its_five_parts",),
    ),
    "a required artifact a completed run stops writing": (
        [('part("completion-report.md", lambda: _write_text(run_dir / "completion-report.md", report))',
          "report  # deliberately not written")],
        ("test_a_completed_run_produces_the_artifacts_it_must",),
    ),
}


@pytest.fixture(scope="session")
def control_repo(tmp_path_factory) -> Path:
    """An unmutated copy, in which every contract test a violation names
    passes — so each mutation case's red is the mutation's, not the harness's.

    Narrowed with `-k` to the union of the tests the violations name, the way
    each mutation case narrows to its own, so the check costs what the cases
    cost rather than a whole run of the contract file.
    """
    root = mutant_repo(tmp_path_factory.mktemp("control"), [])
    named = tuple(sorted(
        {name for _, expected in VIOLATIONS.values() for name in expected}))
    code, output = run_contract(root, named)
    assert code == 0, (
        f"the contract tests the violations name fail in an unmutated copy, so "
        f"a mutation case going red would say nothing about the mutation\n"
        f"{output}")
    assert "no tests ran" not in output, f"the control selected nothing\n{output}"
    # A selection matching nothing deselects everything and passes nothing,
    # so something passed is what says the names still select tests.
    assert " passed" in output, f"the control selected nothing\n{output}"
    return root


@pytest.mark.parametrize("violation", sorted(VIOLATIONS))
def test_the_contract_fails_when_the_shape_it_names_is_violated(
    violation, tmp_path, control_repo,
):
    """The defect this story exists to remove would be an assertion that
    passes regardless of what the coordinator writes. Violate each shape in
    the coordinator and the contract that names it goes red."""
    replacements, expected = VIOLATIONS[violation]
    root = mutant_repo(tmp_path, replacements)
    code, output = run_contract(root, expected)
    assert code != 0, f"{violation}: the contract passed anyway\n{output}"
    assert "no tests ran" not in output, f"{violation}: selected nothing\n{output}"
    failed = failing_tests(output)
    assert failed & set(expected), (
        f"{violation}: the run went red, but not at the contract that names "
        f"the shape — failures were {sorted(failed)}\n{output}"
    )
