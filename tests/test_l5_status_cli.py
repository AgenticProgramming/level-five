"""End-to-end validation of scripts/l5-status, invoked as a subprocess.

These tests run the real command against fixture repositories, independently
of the run_status module's own unit tests. No model invocations occur.

Since story-229 the command lists every story in flight wherever its work
lives rather than the run folders of the tree it is started in, so each run
here is in the worktree a run of its story works in, made by
`conftest.run_directory_a_run_left`, and the command is started from a tree
that does not hold it. The columns and the labels the command prints are read
off `run_status`; the statuses and stages are what each fixture records.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import conftest

import harness_config
import run_status
import story_coordinator
import worktrees

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_STATUS = HARNESS_ROOT / "scripts" / "l5-status"

CONFIG = """\
runs_dir: .harness/runs
"""


def write_state(root: Path, story_id: str, **fields) -> Path:
    """A run of `story_id` in its own worktree, its state.json written as the
    fields say."""
    run_dir = conftest.run_directory_a_run_left(root, story_id)
    state = {
        "story_id": story_id,
        "branch": story_coordinator.story_branch(harness_config.load_config(root),
                                                 story_id),
        "status": "running",
        "current_stage": "",
        "retry_count": 0,
        "verification_iterations": 0,
        "artifacts": [],
    }
    state.update(fields)
    (run_dir / "state.json").write_text(json.dumps(state) + "\n", encoding="utf-8")
    return run_dir


@pytest.fixture
def cli_root(tmp_path: Path) -> Path:
    root = tmp_path / "cli-target"
    (root / ".harness").mkdir(parents=True)
    (root / ".harness" / "config.yaml").write_text(CONFIG, encoding="utf-8")
    conftest.init_repository(root)
    return root


def run_cli(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(L5_STATUS), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def tree_of(root: Path, story_id: str) -> Path:
    return conftest.run_root_for(root, story_id)


def cells(line: str) -> list[str]:
    return re.split(r"\s{2,}", line.strip())


def rows(stdout: str) -> dict[str, list[str]]:
    return {found[0]: found for found in map(cells, stdout.splitlines())
            if found and found[0].startswith("story-")}


def snapshot(*directories: Path) -> dict[str, str]:
    return {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for directory in directories
        for path in Path(directory).rglob("*")
        if path.is_file()
    }


def test_cli_lists_runs_sorted_with_the_declared_columns(cli_root):
    write_state(cli_root, "story-003", status="running", current_stage="implementer")
    write_state(cli_root, "story-001", status="completed", retry_count=2)

    result = run_cli(cli_root)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.strip().splitlines()
    assert cells(lines[0]) == list(run_status.COLUMNS)
    assert cells(lines[1])[0] == "story-001"
    assert cells(lines[2])[0] == "story-003"
    assert {"completed", "2"} <= set(cells(lines[1]))
    assert "implementer" in cells(lines[2])


def test_cli_lists_the_same_runs_from_inside_a_worktree(cli_root):
    write_state(cli_root, "story-003", status="running", current_stage="implementer")
    write_state(cli_root, "story-001", status="completed", retry_count=2)

    result = run_cli(tree_of(cli_root, "story-003"))

    assert result.returncode == 0, result.stderr
    assert "completed" in rows(result.stdout)["story-001"]
    assert "implementer" in rows(result.stdout)["story-003"]


def test_cli_detail_shows_full_state_and_last_ten_events(cli_root):
    run_dir = write_state(
        cli_root,
        "story-001",
        status="running",
        current_stage="tester",
        retry_count=1,
        verification_iterations=4,
    )
    (run_dir / "events.log").write_text(
        "\n".join(f"[t] event-{n:02d}" for n in range(25)) + "\n", encoding="utf-8"
    )

    result = run_cli(cli_root, "--story", "story-001")
    assert result.returncode == 0, result.stderr
    out = result.stdout
    for expected in ("story-001", "running", "tester", "story/story-001", "4"):
        assert expected in out
    assert "event-15" in out and "event-24" in out
    assert "event-14" not in out
    assert str(run_dir.resolve()) in out or str(run_dir) in out


def test_cli_unknown_story_id_exits_nonzero_naming_where_it_looked(cli_root):
    write_state(cli_root, "story-001")

    result = run_cli(cli_root, "--story", "story-404")
    assert result.returncode != 0
    assert "story-404" in result.stderr
    assert result.stdout == ""
    for tree in (cli_root, tree_of(cli_root, "story-001")):
        runs = tree / ".harness" / "runs"
        assert str(runs) in result.stderr or str(runs.resolve()) in result.stderr


def test_cli_with_no_story_in_flight_lists_no_row_and_still_exits_zero(cli_root):
    result = run_cli(cli_root)
    assert result.returncode == 0
    assert rows(result.stdout) == {}
    assert result.stdout.strip()

    (cli_root / ".harness" / "runs").mkdir()
    result = run_cli(cli_root)
    assert result.returncode == 0
    assert rows(result.stdout) == {}


def test_cli_unreadable_state_flagged_without_aborting_listing(cli_root):
    write_state(cli_root, "story-001", status="completed")
    broken = conftest.run_directory_a_run_left(cli_root, "story-002")
    (broken / "state.json").write_text("{{{", encoding="utf-8")
    conftest.run_directory_a_run_left(cli_root, "story-003")  # no state.json at all

    result = run_cli(cli_root)
    assert result.returncode == 0, result.stderr
    listed = rows(result.stdout)
    assert "completed" in listed["story-001"]
    for run_id in ("story-002", "story-003"):
        assert run_status.UNREADABLE in listed[run_id]


def test_cli_finds_target_root_from_subdirectory(cli_root):
    write_state(cli_root, "story-001", status="completed")
    nested = cli_root / "src" / "deep"
    nested.mkdir(parents=True)

    result = run_cli(nested)
    assert result.returncode == 0, result.stderr
    assert "story-001" in rows(result.stdout)


def test_cli_outside_any_harness_root_fails(tmp_path):
    result = run_cli(tmp_path)
    assert result.returncode != 0
    assert "config.yaml" in result.stderr


def test_cli_rejects_extra_arguments(cli_root):
    result = run_cli(cli_root, "story-001", "extra")
    assert result.returncode != 0
    assert result.stderr != ""


def a_committed_plan(root: Path, story_id: str) -> None:
    config = harness_config.load_config(root)
    plans = root / config.get("stories_dir", ".harness/stories")
    plans.mkdir(parents=True, exist_ok=True)
    (plans / f"{story_id}.yaml").write_text(f"story:\n  id: {story_id}\n",
                                            encoding="utf-8")
    conftest.commit_setup(root, "a plan the repository holds")


@pytest.mark.parametrize("flag", ["-d", "--details"])
def test_cli_details_lists_every_story_the_repository_knows(cli_root, flag):
    """A plan committed and never run is listed with the flag, as having no
    recorded run, and not without it; the story in flight is listed either
    way."""
    a_committed_plan(cli_root, "story-050")
    write_state(cli_root, "story-001")

    plain = run_cli(tree_of(cli_root, "story-001"))
    detailed = run_cli(tree_of(cli_root, "story-001"), flag)

    assert plain.returncode == 0 and detailed.returncode == 0, detailed.stderr
    assert "story-050" not in rows(plain.stdout)
    assert run_status.NO_RECORDED_RUN in rows(detailed.stdout)["story-050"]
    assert "story-001" in rows(plain.stdout) and "story-001" in rows(detailed.stdout)


def test_cli_details_with_a_story_id_is_a_usage_error(cli_root):
    write_state(cli_root, "story-001")

    result = run_cli(cli_root, "-d", "--story", "story-001")

    assert result.returncode != 0
    assert result.stderr != ""
    assert result.stdout == ""


def test_cli_a_malformed_story_name_is_refused_apart_from_a_usage_error(cli_root):
    """A `--story` value that names no story is refused with the status
    `l5-run` refuses one with, and not the one a misuse of the command's
    arguments exits with: the same value beside `-d`, which takes no story,
    is still that."""
    write_state(cli_root, "story-001")

    refused = run_cli(cli_root, "--story", "not-a-story")
    misused = run_cli(cli_root, "-d", "--story", "not-a-story")

    assert (refused.returncode, misused.returncode) == (1, 2)
    assert "not-a-story" in refused.stderr
    assert refused.stdout == "" and misused.stdout == ""


def test_cli_is_read_only(cli_root):
    """Every file in the primary checkout, the worktrees and the git directory
    is as it was after each way of invoking the command."""
    run_dir = write_state(cli_root, "story-001", status="running",
                          current_stage="verifier")
    (run_dir / "events.log").write_text("[t] one\n", encoding="utf-8")
    trees = worktrees.worktree_root(cli_root, harness_config.load_config(cli_root))
    before = snapshot(cli_root, trees)

    assert run_cli(cli_root).returncode == 0
    assert run_cli(cli_root, "-d").returncode == 0
    assert run_cli(cli_root, "--story", "story-001").returncode == 0
    assert run_cli(cli_root, "--story", "story-404").returncode != 0
    assert run_cli(tree_of(cli_root, "story-001")).returncode == 0

    assert snapshot(cli_root, trees) == before
