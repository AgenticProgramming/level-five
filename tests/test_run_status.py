"""Unit validation of the l5-status module: the listing's rows under its
columns, what it says when it cannot read a run, and one story's detail view.

Since story-229 the listing is built from every working tree of the repository
and every story branch rather than from the run folders of the tree it is asked
from, so every run here is where a run really is — in the worktree a run of its
story works in, made by `conftest.run_directory_a_run_left` — and the module is
asked from the primary checkout, which holds none of them. The columns, the
cell with no value and the label for a state that cannot be read are read off
the module; the statuses and stages are what each fixture records.
"""
import json
import re
import time
from dataclasses import asdict
from pathlib import Path

import pytest

import conftest
from conftest import load_mutant

import harness_config
import outbox
import run_status
import story_coordinator
from story_coordinator import RunState

CONFIG = """\
runs_dir: .harness/runs
"""

RUN_STATUS_PATH = Path(story_coordinator.__file__).resolve().parent / "run_status.py"

#: The clock the detail views below are measured against, supplied rather than
#: read, so two renderings of one run cannot differ by when they were made.
NOW = time.mktime((2026, 7, 15, 12, 0, 0, 0, 0, -1))


@pytest.fixture
def status_root(tmp_path: Path) -> Path:
    root = tmp_path / "status-target"
    (root / ".harness").mkdir(parents=True)
    (root / ".harness" / "config.yaml").write_text(CONFIG, encoding="utf-8")
    conftest.init_repository(root)
    return root


def make_run(root: Path, story_id: str, **overrides) -> Path:
    """A run of `story_id` in its own worktree, recording what it is told to."""
    run_dir = conftest.run_directory_a_run_left(root, story_id)
    branch = story_coordinator.story_branch(harness_config.load_config(root), story_id)
    state = RunState(story_id=story_id, branch=branch, **overrides)
    (run_dir / "state.json").write_text(
        json.dumps(asdict(state)) + "\n", encoding="utf-8"
    )
    return run_dir


def cells(line: str) -> list[str]:
    """A printed line split into the cells its columns are padded into."""
    return re.split(r"\s{2,}", line.strip())


def rows_by_story(text: str) -> dict[str, list[str]]:
    return {found[0]: found for found in map(cells, text.splitlines())
            if found and found[0].startswith("story-")}


def either_spelling(path: Path, text: str) -> bool:
    return str(path) in text or str(path.resolve()) in text


def test_listing_shows_all_runs_sorted_by_story_id_under_the_declared_columns(
        status_root, capsys):
    make_run(status_root, "story-002", status="running", current_stage="tester")
    make_run(status_root, "story-001", status="completed", retry_count=1)

    assert run_status.main(status_root) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert cells(lines[0]) == list(run_status.COLUMNS)
    first, second = cells(lines[1]), cells(lines[2])
    assert first[0] == "story-001" and second[0] == "story-002"
    assert {"completed", run_status.NO_FIGURE, "1"} <= set(first)
    assert {"running", "tester", "0"} <= set(second)


def test_listing_flags_missing_state_without_aborting(status_root, capsys):
    make_run(status_root, "story-001", status="completed")
    conftest.run_directory_a_run_left(status_root, "story-002")

    assert run_status.main(status_root) == 0
    rows = rows_by_story(capsys.readouterr().out)
    assert "completed" in rows["story-001"]
    assert run_status.UNREADABLE in rows["story-002"]


def test_listing_flags_unparseable_state_without_aborting(status_root, capsys):
    run_dir = make_run(status_root, "story-001")
    (run_dir / "state.json").write_text("{not json", encoding="utf-8")

    assert run_status.main(status_root) == 0
    assert run_status.UNREADABLE in rows_by_story(capsys.readouterr().out)["story-001"]


def assert_lists_no_story_and_still_prints_the_queue(root: Path, out: str) -> None:
    assert rows_by_story(out) == {}, out
    assert list(run_status.COLUMNS) not in [cells(line) for line in out.splitlines()]
    assert out.splitlines()[0].strip(), "the listing says something where it has no row"
    assert either_spelling(outbox.queue_dir(root), out), out


def test_listing_with_no_runs_directory_exits_zero(status_root, capsys):
    assert run_status.main(status_root) == 0
    assert_lists_no_story_and_still_prints_the_queue(status_root,
                                                     capsys.readouterr().out)


def test_listing_with_empty_runs_directory_exits_zero(status_root, capsys):
    (status_root / ".harness" / "runs").mkdir(parents=True)

    assert run_status.main(status_root) == 0
    assert_lists_no_story_and_still_prints_the_queue(status_root,
                                                     capsys.readouterr().out)


def test_detail_view_shows_full_state_and_events(status_root, capsys):
    run_dir = make_run(
        status_root,
        "story-001",
        status="running",
        current_stage="verifier",
        retry_count=2,
        verification_iterations=3,
    )
    events = [f"[stamp] event {n}" for n in range(run_status.TAIL_LINES + 5)]
    (run_dir / "events.log").write_text("\n".join(events) + "\n", encoding="utf-8")

    assert run_status.main(status_root, "story-001") == 0
    out = capsys.readouterr().out
    assert "story id" in out and "story-001" in out
    assert "running" in out
    assert "verifier" in out
    assert "story/story-001" in out
    assert "retry count" in out and "2" in out
    assert "verification iterations" in out and "3" in out
    shown = out.splitlines()
    first_shown = len(events) - run_status.TAIL_LINES
    assert events[first_shown] in shown and events[-1] in shown
    assert events[first_shown - 1] not in shown


def test_detail_view_without_events_log(status_root, capsys):
    make_run(status_root, "story-001")

    assert run_status.main(status_root, "story-001") == 0
    assert "(no events recorded)" in capsys.readouterr().out


def test_the_detail_view_finds_a_run_from_any_tree_and_says_where_it_is(status_root):
    """From the primary checkout and from another story's worktree, neither of
    which holds the run folder, the detail view finds it in the run's own tree
    and prints where it is."""
    run_dir = make_run(status_root, "story-001", status="running")
    other_runs = make_run(status_root, "story-002").parent
    other_tree = conftest.run_root_for(status_root, "story-002")
    assert not (other_runs / "story-001").exists()
    assert not (status_root / ".harness" / "runs" / "story-001").exists()

    for asked_from in (status_root, other_tree):
        text = run_status.format_detail(asked_from, "story-001", now=NOW)
        assert either_spelling(run_dir, text), text
        assert "running" in text


def test_unknown_story_id_errors_to_stderr_naming_where_it_looked(status_root, capsys):
    """Every runs directory it looked in is named: the primary checkout's and
    the one worktree's."""
    make_run(status_root, "story-001")
    config = harness_config.load_config(status_root)
    worktree = conftest.run_root_for(status_root, "story-001")

    assert run_status.main(status_root, "story-999") != 0
    captured = capsys.readouterr()
    assert "story-999" in captured.err
    assert captured.out == ""
    for tree in (status_root, worktree):
        assert either_spelling(tree / config["runs_dir"], captured.err), captured.err


def test_detail_with_unreadable_state_errors(status_root, capsys):
    run_dir = make_run(status_root, "story-001")
    (run_dir / "state.json").write_text("{not json", encoding="utf-8")

    assert run_status.main(status_root, "story-001") != 0
    assert "unreadable" in capsys.readouterr().err


def test_tail_events_returns_the_last_lines_up_to_the_tail_length(status_root):
    run_dir = make_run(status_root, "story-001")
    lines = [f"line {n}" for n in range(run_status.TAIL_LINES + 2)]
    (run_dir / "events.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

    tail = run_status.tail_events(run_dir)
    assert tail == lines[2:]


def test_tail_events_missing_log_is_empty(status_root):
    run_dir = make_run(status_root, "story-001")
    assert run_status.tail_events(run_dir) == []


# --------------------------------------------------------------------------
# The entry index and what the whole run has cost
#
# story-062 made `retry count` and `verification iterations` entry-scoped: a
# resume restores the run's attempt allowance by zeroing them and archives the
# entry it ends. Read alone those two now understate a resumed run, so the
# entry index and the attempts the records hold print beside them -- beside,
# not instead of, which is what the second test here is about.
# --------------------------------------------------------------------------


#: The rows this story added to the detail view. Written here rather than read
#: off the module under test, because a test that derived the labels from the
#: implementation would pass whatever the implementation printed.
ADDED_ROWS = ("entry index", "attempts this run")

#: The two rows they were added to explain, which the pre-existing assertions
#: above already read.
ENTRY_SCOPED_ROWS = ("retry count", "verification iterations")

#: The added rows as they stand in the module, so taking them out leaves what
#: the story found. `load_mutant` fails if the anchor has moved, so this cannot
#: quietly become a mutation that changes nothing.
THE_ADDED_ROWS = """\
        ("entry index", str(state.resume_count)),
        (
            "attempts this run",
            str(story_coordinator.accumulated_attempts(run_dir, state)),
        ),
"""


def resumed_twice(root: Path, story_id: str = "story-001") -> Path:
    """A run in its third entry, with a retry recorded in each of them.

    Three entries have been opened, each opening costs one attempt, and each
    recorded a retry -- so the run has taken six attempts, of which the live
    counter can only account for the one retry of the entry now running.
    """
    run_dir = make_run(root, story_id, status="escalated",
                       current_stage="verifier", resume_count=2,
                       retry_count=1, verification_iterations=2)
    (run_dir / "retry-history.json").write_text(
        json.dumps([{"attempt": n, "blocking_issues": [],
                     "retry_stage": "implementer",
                     "archive_directory": f"attempts/attempt-{n}"}
                    for n in (1, 1, 1)]) + "\n",
        encoding="utf-8")
    return run_dir


def row(text: str, label: str) -> str:
    """The single printed line carrying one label."""
    found = [line for line in text.splitlines() if line.startswith(label)]
    assert len(found) == 1, (label, text)
    return found[0]


def test_the_detail_view_reports_the_entry_index_and_the_accumulated_total(
    status_root, capsys,
):
    """The two numbers a developer needs to read the two above them: which
    entry of the run is executing, and how many attempts the run has taken
    across all of them.

    The total is stated rather than recomposed the way the module does: the
    fixture opened three entries and recorded three retries, so six attempts
    have been taken. Reading it off `accumulated_attempts` would assert only
    that the printer prints what it was handed.
    """
    resumed_twice(status_root)

    assert run_status.main(status_root, "story-001") == 0
    out = capsys.readouterr().out

    assert row(out, "entry index").split() == ["entry", "index", "2"]
    assert row(out, "attempts this run").split() == ["attempts", "this", "run", "6"]
    # The entry-scoped counters are still printed, and still say what the entry
    # now running has spent rather than what the run has.
    assert row(out, "retry count").split() == ["retry", "count", "1"]
    assert row(out, "verification iterations").split() == [
        "verification", "iterations", "2"]


def test_the_lines_printed_before_this_story_are_printed_unchanged(
    status_root, tmp_path,
):
    """Beside, not instead of: every line the detail view printed before this
    story prints byte for byte as it did, including its column alignment.

    The comparison is against today's module with the two rows taken out -- a
    working-tree mutation, which is what a control showing that a change is
    confined is allowed to be. The control on the control is the last pair of
    assertions: the two renderings do differ, and they differ only by the added
    rows, so the equality above is not two readings of one unchanged file.
    """
    resumed_twice(status_root)
    without = load_mutant(RUN_STATUS_PATH, [(THE_ADDED_ROWS, "")],
                          name="run_status_without_the_entry_rows",
                          tmp_path=tmp_path)

    text = run_status.format_detail(status_root, "story-001", now=NOW)
    before = without.format_detail(status_root, "story-001", now=NOW)

    assert text != before
    kept = [line for line in text.splitlines()
            if not line.startswith(ADDED_ROWS)]
    assert kept == before.splitlines()
    for label in ENTRY_SCOPED_ROWS:
        assert row(text, label) == row(before, label), label
