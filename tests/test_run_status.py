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
import requester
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


# --------------------------------------------------------------------------
# Who started the run and who last resumed it
#
# story-291 records, on a run's state, who asked for its start and for its
# latest resume, each with where that identity came from: given with l5-run's
# option, read from git, or neither. The one-story view says both. Each run
# below records identities unlike each other and unlike any git identity a
# fixture configures, so a line naming the wrong one fails; the sources are
# the ones `requester` declares, and the view's words for "no identity given"
# and "not recorded" are read off the module that declares them.
# --------------------------------------------------------------------------


#: The labels of the lines story-291 added to the detail view: text the view
#: states, written here as the rows above are.
STARTED_BY_ROW = "started by"
RESUMED_BY_ROW = "last resumed by"
IDENTITY_ROWS = (STARTED_BY_ROW, RESUMED_BY_ROW)

STARTER = "Ada Lovelace <ada@example.com>"
RESUMER = "Grace Hopper <grace@example.com>"

#: Those lines as they stand in the module, so taking them out leaves the
#: view as it printed before story-291. `load_mutant` fails if the anchor has
#: moved, so this cannot quietly become a mutation that changes nothing.
THE_IDENTITY_ROWS = """\
    fields.append(
        ("started by", requester_said(state.started_by, state.started_by_source))
    )
    if state.last_resumed_by_source:
        fields.append((
            "last resumed by",
            requester_said(state.last_resumed_by, state.last_resumed_by_source),
        ))
"""


def detail(root: Path, story_id: str, **recorded) -> str:
    """The detail view of a run of `story_id` whose state records `recorded`."""
    make_run(root, story_id, status="running", **recorded)
    return run_status.format_detail(root, story_id, now=NOW)


def test_the_detail_view_names_who_started_the_run_and_from_which_source(
    status_root,
):
    """The same identity, once given with the option and once read from git:
    each line names the identity, the given one names the option it was given
    with and the one read from git names git, and neither names the other's
    source — each absence controlled by the other line, where the same search
    finds it."""
    given = row(detail(status_root, "story-001", started_by=STARTER,
                       started_by_source=requester.SUPPLIED), STARTED_BY_ROW)
    read = row(detail(status_root, "story-002", started_by=STARTER,
                      started_by_source=requester.GIT), STARTED_BY_ROW)

    assert STARTER in given and STARTER in read
    assert requester.OPTION in given
    assert requester.OPTION not in read
    assert requester.GIT in read.replace(STARTER, "")
    assert requester.GIT not in given.replace(STARTER, "")


def test_the_detail_view_says_plainly_when_no_identity_was_given_and_when_the_run_predates_the_record(
    status_root,
):
    """A run recording that nobody was named, and a run whose state predates
    the record — a state.json written before the fields existed, which loads
    with them empty. Each says what it is in the module's own words, the two
    say different things, and neither names an identity; the control for that
    absence is a run that recorded one, whose line does."""
    none_given = row(detail(status_root, "story-001", started_by="",
                            started_by_source=requester.NONE), STARTED_BY_ROW)
    predates = row(detail(status_root, "story-002"), STARTED_BY_ROW)
    recorded = row(detail(status_root, "story-003", started_by=STARTER,
                          started_by_source=requester.SUPPLIED), STARTED_BY_ROW)

    assert run_status.NONE_GIVEN in none_given
    assert run_status.NOT_RECORDED in predates
    assert run_status.NOT_RECORDED not in none_given
    assert run_status.NONE_GIVEN not in predates
    for line in (none_given, predates):
        assert STARTER not in line, line
    assert STARTER in recorded


def test_the_detail_view_names_who_last_resumed_the_run_only_where_a_resume_is_recorded(
    status_root,
):
    """A run resumed by someone other than its starter names each on its own
    line with its own source; a run whose resumer was nobody says so; a run
    never resumed since the record existed prints no resume line at all, which
    the resumed runs, read by the same reading, control."""
    resumed = detail(status_root, "story-001", started_by=STARTER,
                     started_by_source=requester.SUPPLIED,
                     last_resumed_by=RESUMER,
                     last_resumed_by_source=requester.GIT)
    by_nobody = detail(status_root, "story-002", started_by=STARTER,
                       started_by_source=requester.SUPPLIED,
                       last_resumed_by="",
                       last_resumed_by_source=requester.NONE)
    never = detail(status_root, "story-003", started_by=STARTER,
                   started_by_source=requester.SUPPLIED)

    resumer = row(resumed, RESUMED_BY_ROW)
    assert RESUMER in resumer and STARTER not in resumer
    assert requester.GIT in resumer.replace(RESUMER, "")
    starter = row(resumed, STARTED_BY_ROW)
    assert STARTER in starter and RESUMER not in starter
    assert requester.OPTION in starter
    assert run_status.NONE_GIVEN in row(by_nobody, RESUMED_BY_ROW)
    assert [line for line in never.splitlines()
            if line.startswith(RESUMED_BY_ROW)] == []
    assert STARTER in row(never, STARTED_BY_ROW)


def test_the_lines_printed_before_the_identity_lines_are_printed_unchanged(
    status_root, tmp_path,
):
    """Every line the detail view printed before story-291 prints byte for
    byte as it did, its column alignment included, with the identity lines
    beside them rather than in place of any.

    The comparison is against today's module with those lines taken out, as
    the test of the entry rows above compares. The control on the control: the
    renderings do differ, and only by the identity lines."""
    state_path = resumed_twice(status_root) / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.update(started_by=STARTER, started_by_source=requester.SUPPLIED,
                 last_resumed_by=RESUMER, last_resumed_by_source=requester.GIT)
    state_path.write_text(json.dumps(state) + "\n", encoding="utf-8")
    without = load_mutant(RUN_STATUS_PATH, [(THE_IDENTITY_ROWS, "")],
                          name="run_status_without_the_identity_rows",
                          tmp_path=tmp_path)

    text = run_status.format_detail(status_root, "story-001", now=NOW)
    before = without.format_detail(status_root, "story-001", now=NOW)

    assert text != before
    identity_lines = [line for line in text.splitlines()
                      if line.startswith(IDENTITY_ROWS)]
    assert len(identity_lines) == len(IDENTITY_ROWS), text
    kept = [line for line in text.splitlines() if line not in identity_lines]
    assert kept == before.splitlines()
