"""Independent validation for story-248: every line `l5-plan`, `l5-run` and
`l5-status` print names a story by its brief first, its number in parentheses,
and every `l5-run` command the harness prints reaches the story it is for.

A developer tracks work by the brief it was filed under, and the harness used
to name a story only by the number it reserved. Written from the story's
acceptance criteria rather than from the implementation:

  * **the name, worked out by hand.** A story recording a label is named by
    the label, one recording only a key by the key, each followed by its
    number in parentheses; one recording neither by its number alone. Every
    expected name below is composed here, for the fixture's own input, rather
    than asked of the composition under test.

  * **every line.** Each command is driven end to end and every line it
    prints that carries the story's number is read: an `l5-plan` session
    planned from a brief and approved, a run-time approval of one rejected at
    planning, and a coordinator run of a story carrying a key, completing and
    escalating. A line may carry the number inside the story's name, inside a
    branch or a path (a word holding a `/`), inside the subject of a commit
    the story branch holds, or as the argument of the option a printed `l5-run`
    command names a story by — the names the story keeps its number in — and
    nowhere else. `lines_naming_the_number` is that reading, and is shown
    reporting a constructed line beside staying silent on each exempt form.
    An `l5-plan` session is read from its approval screen on, because what it
    prints before then is the reservation of the number itself.

  * **the lines those drives do not reach.** The inspection's announcements,
    made once and made again; the refusal of a resume nothing has changed
    since its escalation; the refusal of a story that already ended; and the
    suite-pass lines, not published and refused its bound. Each is driven
    through the fixture that already reaches it, with the story carrying a
    brief, and read the same way.

  * **l5-status.** Both listings and the detail view name every story
    brief-first, and neither listing asks the tracker anything, beside the
    detail view by a key, which does.

  * **one composition each.** The name composition and the argument
    composition are each replaced by one producing a marker, and every row,
    the detail view, the list, a refusal, the approval screen, the printed run
    command, the offer sentence and the coordinator's resume command must then
    carry the marker: a site composing its own name or command would not.

  * **the commands printed reach the story.** The command `l5-plan` prints for
    a plan, and the coordinator's resume command in its login, pause and
    escalation texts, are each handed to `l5-run`'s entry, whose run-time
    approval and run are spies, and must reach the story they were printed
    for. A brief split across plans is printed with --story for each, and so
    is a brief planned again after a story planned from it was merged, where
    the key alone is shown to be refused. A command for a key a shell would
    split, read as a comment or act on is run by a shell, and the words the
    shell hands over are the key, whole, and reach its story.

  * **the number is kept where it is the internal name.** The story branch,
    the commit subjects the coordinator's readers recognise, and the files a
    plan commit holds are what they were, and the name is stored in none of
    them.

`l5-run` is driven through the lookup module's `l5_run`, whose spies stand in
for the run-time approval and `run_story`. Planning targets, stub sessions
and the built workflows are the planning fixtures'; the coordinator run is
`tests/test_a_brief_follows_its_story.py`'s target, runner and harness; the
inspection's is `tests/test_a_completed_story_is_inspected.py`'s, the
escalated resume's `tests/test_resume_guard.py`'s, and the stub `l5-run` a
shell hands its words to `tests/test_plan_run_offer.py`'s.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

import conftest
from agent_runner import AgentResult

import brief_key
import filed_query
import harness_config
import inspection
import plan_approval
import plan_run_offer
import run_status
import story_coordinator
import story_inspection
import story_lookup
import story_picker
import suite_pass

from test_a_story_is_found_by_its_brief import (  # noqa: F401 - shared builders
    L5_STATUS,
    STORY_OPTION,
    a_story_with_a_run,
    a_tracker,
    committed_on_the_base,
    configure,
    l5_run,
    l5_status,
    merged_on_the_base,
    on_a_local_story_branch,
    waiting_in_a_planning_worktree,
)
from test_a_completed_story_is_inspected import (  # noqa: F401 - the inspection's fixture
    ANNOUNCEMENT,
    Inspector,
    ROOMY_CAP,
    SEVERITY_ENUM,
    Runner as InspectedRunner,
    STORY_ID as INSPECTED_STORY,
    build_target as an_inspected_target,
    harness,
    install,
    kinds_and_messages,
    run as run_inspected,
)
from test_filed_query import exits
from test_plan_run_offer import stubbed_harness
from test_resume_guard import (
    DEFAULT_BRANCH as GUARDED_BASE,
    Runner as GuardedRunner,
    STORY_BRANCH as GUARDED_BRANCH,
    STORY_ID as GUARDED_STORY,
    build_target as a_guarded_target,
    escalate,
    run_dir_of as guarded_run_dir,
    story_path_of as guarded_story_path,
)
from test_a_fetched_brief_names_its_canonical_key_and_label import (
    CANONICAL,
    LABEL,
    a_planning_target,
    answer_naming,
    plan_from_the_brief,
)
from test_a_brief_follows_its_story import (  # noqa: F401 - the run fixtures
    DEFAULT_BRANCH,
    FAIL,
    KEY as RUN_KEY,
    PASS,
    STORY_ID as RUN_STORY,
    a_target,
    events,
    harness_root,
    run,
    run_dir as the_run_dir,
)
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    REJECTS,
    next_reserved_id,
    run_l5_run,
    stories_relative,
)
from test_plan_commit import remote_refs, writes
from test_plan_from_a_brief import KEY, a_brief
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401
    NOW,
    config_of,
    git,
    repository,
)
from test_workflow_proposal import (  # noqa: F401 - fixtures used by name
    ADDING,
    APPROVES,
    CONFIRMS,
    DECLINES,
    plan_on_a_terminal,
    planning_harness,
    story_text,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]


def named(story_id: str, key: str | None = None, label: str = "") -> str:
    """The name a person is shown for a story, worked out here: its label,
    else its key, then its number in parentheses; or its number alone."""
    shown = label or key
    return f"{shown} ({story_id})" if shown else story_id


# ==========================================================================
# 1. The composition
# ==========================================================================


@pytest.mark.parametrize("key, label, expected", [
    ("464", "#464", "#464 (story-239)"),
    ("464", "", "464 (story-239)"),
    ("https://tracker.invalid/issues/464", "", "https://tracker.invalid/issues/464 (story-239)"),
    ("", "", "story-239"),
])
def test_a_story_is_named_by_its_label_else_its_key_then_its_number(key, label, expected):
    assert brief_key.story_name("story-239", key, label) == expected
    assert named("story-239", key, label) == expected


# ==========================================================================
# 2. Reading every line a command prints
# ==========================================================================


def lines_naming_the_number(text: str, story_id: str, name: str,
                            subjects: tuple[str, ...] = ()) -> list[str]:
    """Every line of `text` that names `story_id` other than inside `name`,
    inside a word holding a `/` (a branch or a path), inside one of the
    commit `subjects`, or as the argument of the option a printed `l5-run`
    command names a story by — the forms a story keeps its number in."""
    number = re.compile(rf"(?<![\w-]){re.escape(story_id)}(?![\w-])")
    kept = (name, f"{STORY_OPTION} {story_id}", *subjects)
    found = []
    for line in text.splitlines():
        rest = line
        # An empty text would be "found" between every character, and the
        # number would then never be seen at all.
        for one in (one for one in kept if one):
            rest = rest.replace(one, " ")
        rest = " ".join(word for word in rest.split() if "/" not in word)
        if number.search(rest):
            found.append(line)
    return found


def test_the_reading_reports_a_line_naming_the_number_and_passes_the_kept_forms():
    """The control for every "no line names the number" below: constructed
    lines, one of each kind, read by the same function."""
    story_id, name = "story-001", named("story-001", "item-17", "#17")
    subject = "Plan story-001: A planned story"
    command = f"{RUN_SCRIPT} {STORY_OPTION} {story_id}"
    reported = [
        "l5-plan: story-001 runs on a mandate conferred by A Developer",
        "[stamp] item status in_progress sent for story-001",
        "story-001",
        f"story-001 stopped; run it again with: {command}",
    ]
    kept = [
        f"l5-plan: {name}: A planned story",
        "l5-plan: pushed story/story-001 to origin",
        f"l5-plan: committed .harness/stories/story-001.yaml as {subject}",
        "l5-plan: planning in /tmp/a-target-worktrees/story-001, cut from main.",
        "story-0010 is another story altogether",
        f"{name} stopped; run it again with: {command}",
    ]
    # An empty subject among them leaves the reading as it was.
    assert lines_naming_the_number("\n".join(reported), story_id, name,
                                   (subject, "")) == reported
    assert lines_naming_the_number("\n".join(reported), story_id, name,
                                   (subject,)) == reported
    assert lines_naming_the_number("\n".join(kept), story_id, name,
                                   (subject,)) == []


def subjects_on_the_story_branch(planning, story_id: str) -> tuple[str, ...]:
    """The subject of every commit the story's branch holds beyond the base."""
    repository, revision = planning.planned_in(story_id)
    result = subprocess.run(
        ["git", "-C", str(repository), "log", "--format=%s", revision,
         "--not", planning.head()],
        capture_output=True, text=True, check=True)
    return tuple(line for line in result.stdout.splitlines() if line)


def from_the_screen_on(output: str, name: str) -> str:
    """What a session printed from the first line naming the story by its
    name — its approval screen — onward."""
    lines = output.splitlines()
    first = next(index for index, line in enumerate(lines) if name in line)
    return "\n".join(lines[first:])


@pytest.fixture
def approved(tmp_path, planning_harness):
    """One brief-driven `l5-plan` session, approved and its run declined."""
    planning = a_planning_target(tmp_path, "named", answer_naming(brief=a_brief()))
    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + APPROVES + DECLINES)
    assert status == 0, output
    return planning, output, story_id


def test_every_line_l5_plan_prints_about_the_story_names_it_brief_first(approved):
    planning, output, story_id = approved
    name = named(story_id, CANONICAL, LABEL)

    printed = from_the_screen_on(output, name)

    assert lines_naming_the_number(
        printed, story_id, name,
        subjects_on_the_story_branch(planning, story_id)) == []


#: The script every printed run command starts, by name.
RUN_SCRIPT = plan_run_offer.run_script(HARNESS_ROOT).name


def skip_lines(output: str) -> list[str]:
    """The lines a declined offer prints, each handing over an `l5-run`
    command after " with: "."""
    found = []
    for line in output.splitlines():
        if " with: " not in line:
            continue
        words = shlex.split(line.split(" with: ", 1)[1])
        if words and Path(words[0]).name == RUN_SCRIPT:
            found.append(line)
    return found


def arguments_of(line: str) -> list[str]:
    """What a printed command hands `l5-run`: the words after the script."""
    return shlex.split(line.split(" with: ", 1)[1])[1:]


def test_the_screen_the_offer_and_the_skip_line_name_the_story_and_the_command_reaches_it(
        approved, monkeypatch):
    planning, output, story_id = approved
    name = named(story_id, CANONICAL, LABEL)
    screen = next(line for line in output.splitlines() if name in line)
    assert screen.split(name, 1)[1].startswith(":"), screen

    [skip] = skip_lines(output)
    assert name in skip, skip
    assert arguments_of(skip) == [CANONICAL]

    status, started = l5_run(monkeypatch, planning.root, *arguments_of(skip))

    assert status == 0
    assert started.stories == [story_id]


def test_the_name_is_stored_nowhere_and_the_branch_and_subjects_keep_the_number(approved):
    planning, output, story_id = approved
    name = named(story_id, CANONICAL, LABEL)
    assert name in output

    repository, revision = planning.planned_in(story_id)
    paths = subprocess.run(
        ["git", "-C", str(repository), "ls-tree", "-r", "--name-only", revision],
        capture_output=True, text=True, check=True).stdout.split()
    assert paths
    for path in paths:
        held = subprocess.run(
            ["git", "-C", str(repository), "show", f"{revision}:{path}"],
            capture_output=True, text=True).stdout
        assert name not in held, path

    branch = planning.planned_branch(story_id)
    assert f"refs/heads/{branch}" in remote_refs(planning.remote)
    for ref in remote_refs(planning.remote):
        assert LABEL not in ref and CANONICAL not in ref, ref
    subjects = subjects_on_the_story_branch(planning, story_id)
    assert subjects
    for subject in subjects:
        assert story_id in subject, subject
        assert LABEL not in subject and CANONICAL not in subject, subject


#: A second plan a session writes from the same brief.
SECOND_PLAN = "story-950"


def test_plans_split_from_one_brief_are_each_printed_with_story(
        tmp_path, planning_harness, monkeypatch):
    planning = a_planning_target(tmp_path, "split", answer_naming(brief=a_brief()))
    first = next_reserved_id(planning)
    written = [(stories_relative(planning, story_id),
                story_text(ADDING["name"], story_id=story_id, mandate=False))
               for story_id in (first, SECOND_PLAN)]

    status, output = plan_on_a_terminal(
        planning, planning_harness, "--brief", KEY,
        reply=CONFIRMS + APPROVES + DECLINES, L5_STUB_WRITE=writes(*written))

    assert status == 0, output
    lines = skip_lines(output)
    assert len(lines) == 2, output
    for story_id in (first, SECOND_PLAN):
        [line] = [line for line in lines if named(story_id, CANONICAL, LABEL) in line]
        assert arguments_of(line) == [STORY_OPTION, story_id]
        reached, started = l5_run(monkeypatch, planning.root, *arguments_of(line))
        assert reached == 0
        assert started.stories == [story_id]


def test_a_brief_a_merged_story_here_records_is_printed_with_story_and_reaches_the_new_plan(
        tmp_path, planning_harness, monkeypatch):
    """A brief planned again after a story planned from it was merged. Every
    story this clone knows is searched by a key, merged ones included, so the
    command the skip line hands over names the new plan by --story — and the
    key alone is shown to be refused, which is why it must.

    The control is the approved session above, where no other story records
    the brief and the same line names the plan by its key."""
    planning = a_planning_target(tmp_path, "replanned", answer_naming(brief=a_brief()))
    earlier = next_reserved_id(planning)
    merged_on_the_base(planning.root, tmp_path, earlier, CANONICAL, LABEL)
    # Level with the remote again, as planning's own base check requires.
    [remote] = planning.git("remote").stdout.split()
    pushed = planning.git("push", "-q", remote, "HEAD")
    assert pushed.returncode == 0, pushed.stderr

    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + APPROVES + DECLINES)

    assert status == 0, output
    assert story_id != earlier
    [skip] = skip_lines(output)
    assert named(story_id, CANONICAL, LABEL) in skip, skip
    assert arguments_of(skip) == [STORY_OPTION, story_id]
    reached, started = l5_run(monkeypatch, planning.root, *arguments_of(skip))
    assert reached == 0
    assert started.stories == [story_id]

    refused, nothing = l5_run(monkeypatch, planning.root, CANONICAL)
    assert refused != 0
    assert nothing.approvals == [] and nothing.runs == []


def test_every_line_a_run_time_approval_prints_about_the_story_names_it_brief_first(
        tmp_path, planning_harness):
    planning = a_planning_target(tmp_path, "later", answer_naming(brief=a_brief()))
    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + REJECTS.encode())
    assert status == 1, output

    result = run_l5_run(planning, story_id, conftest.APPROVES,
                        script=planning_harness / "scripts" / "l5-run")

    name = named(story_id, CANONICAL, LABEL)
    printed = result.stdout + result.stderr
    assert name in printed, printed
    assert lines_naming_the_number(
        printed, story_id, name,
        subjects_on_the_story_branch(planning, story_id)) == []


# --------------------------------------------------------------------------
# A coordinator run of a story carrying a key
# --------------------------------------------------------------------------


def subjects_on_the_run_branch(target) -> tuple[str, ...]:
    """The subject of every commit a run left on its story's branch."""
    branch = story_coordinator.story_branch(
        harness_config.load_config(target.root), RUN_STORY)
    return tuple(git(target.root, "log", "--format=%s", branch,
                     "--not", DEFAULT_BRANCH).splitlines())


def a_run_printed(tmp_path, harness: Path, capsys, verdicts: list, *,
                  called: str = "names", **settings: str) -> tuple[str, tuple]:
    """Everything a coordinator run printed and logged, and the subjects of
    the commits it left on its branch. `settings` are added to the target's
    configuration."""
    target = a_target(tmp_path, called, **settings)
    capsys.readouterr()
    run(target, harness, verdicts=verdicts)
    said = capsys.readouterr()
    return said.out + said.err + events(target), subjects_on_the_run_branch(target)


RUNS = {"completing": [PASS], "escalating": [FAIL]}


@pytest.mark.parametrize("outcome", list(RUNS))
def test_a_run_s_first_line_names_the_story_brief_first(
        outcome, tmp_path, harness_root, capsys):
    printed, _ = a_run_printed(tmp_path, harness_root, capsys, RUNS[outcome])

    first = next(line for line in printed.splitlines() if RUN_STORY in line)
    assert named(RUN_STORY, RUN_KEY) in first, first


@pytest.mark.parametrize("outcome", list(RUNS))
def test_every_line_a_run_prints_about_the_story_names_it_brief_first(
        outcome, tmp_path, harness_root, capsys):
    printed, subjects = a_run_printed(tmp_path, harness_root, capsys,
                                      RUNS[outcome])

    assert lines_naming_the_number(printed, RUN_STORY, named(RUN_STORY, RUN_KEY),
                                   subjects) == []


# ==========================================================================
# 3. l5-status
# ==========================================================================


def named_stories(root: Path, tmp_path: Path) -> dict[str, str]:
    """Stories in flight in several places, each by the name it is shown."""
    stories = {
        "story-002": ("key-of-two", "#two"),
        "story-003": ("key-of-three", ""),
        "story-004": (None, ""),
    }
    for story_id, (key, label) in stories.items():
        on_a_local_story_branch(root, tmp_path, story_id, key, label)
    waiting_in_a_planning_worktree(root, tmp_path, "story-005", "key-of-five", "#five")
    stories["story-005"] = ("key-of-five", "#five")
    a_story_with_a_run(root, "story-006", "key-of-six", "#six")
    stories["story-006"] = ("key-of-six", "#six")
    return {story_id: named(story_id, key, label)
            for story_id, (key, label) in stories.items()}


def first_cells(listing: str) -> list[str]:
    """The first cell of every line of a listing, cells being separated by the
    runs of spaces the columns are padded with."""
    return [re.split(r"\s{2,}", line.strip())[0]
            for line in listing.splitlines() if line.strip()]


#: A story the base carries, which only the listing with details shows.
ON_THE_BASE = "story-009"


def test_both_listings_and_the_detail_view_name_every_story_brief_first(
        repository, tmp_path):
    committed_on_the_base(repository, tmp_path, ON_THE_BASE, "key-of-nine", "#nine")
    names = named_stories(repository, tmp_path)

    listed = l5_status(repository)
    detailed = l5_status(repository, "-d")
    shown = l5_status(repository, STORY_OPTION, "story-006")

    for result in (listed, detailed, shown):
        assert result.returncode == 0, result.stderr
    for story_id, name in names.items():
        assert first_cells(listed.stdout).count(name) == 1, (name, listed.stdout)
        assert first_cells(detailed.stdout).count(name) == 1, (name, detailed.stdout)
    on_the_base = named(ON_THE_BASE, "key-of-nine", "#nine")
    assert on_the_base in first_cells(detailed.stdout)
    assert on_the_base not in listed.stdout
    assert names["story-006"] in shown.stdout, shown.stdout


def test_the_listings_ask_the_tracker_nothing_while_the_detail_view_by_a_key_does(
        repository, tmp_path):
    tracker = a_tracker(tmp_path, {"key": "key-of-six", "label": "#six"})
    configure(repository, **{filed_query.COMMAND_KEY: str(tracker.command)})
    named_stories(repository, tmp_path)

    for argv in ([], ["-d"]):
        assert l5_status(repository, *argv).returncode == 0
    assert tracker.asked() == []

    # The control: the same tracker, asked by the detail view a key reaches.
    assert l5_status(repository, "a-key-typed-some-other-way").returncode == 0
    assert len(tracker.asked()) == 1


# ==========================================================================
# 4. One composition for the name, one for the command
# ==========================================================================


def marked(story_id: str, key: str = "", label: str = "") -> str:
    return f"<{story_id} as composed>"


def test_every_site_naming_a_story_names_it_through_the_one_composition(
        repository, tmp_path, monkeypatch, capsys):
    names = named_stories(repository, tmp_path)
    on_a_local_story_branch(repository, tmp_path, "story-007", "key-of-two", "#two")
    monkeypatch.setattr(brief_key, "story_name", marked)

    listing = run_status.format_listing(repository, now=NOW, details=True)
    for story_id in [*names, "story-007"]:
        assert marked(story_id) in first_cells(listing), (story_id, listing)
    assert marked("story-006") in run_status.format_detail(
        repository, "story-006", now=NOW)

    rows = story_picker.offered(repository, config_of(repository), NOW)
    drawn = story_picker.lines(rows, 0)
    assert rows
    for row in rows:
        assert any(marked(row.story_id) in line for line in drawn), drawn

    found = story_lookup.look_up("key-of-two", HARNESS_ROOT, repository,
                                 config_of(repository), now=NOW)
    capsys.readouterr()
    story_lookup.refuse("l5-run", found)
    refused = capsys.readouterr().err
    for story_id in ("story-002", "story-007"):
        assert marked(story_id) in refused, refused

    plan_path = tmp_path / "story-417.yaml"
    plan_path.write_text("story:\n  id: story-417\n", encoding="utf-8")
    plan = plan_approval.with_brief(
        plan_approval.plan_of(plan_path, plan_path.read_text(encoding="utf-8"),
                              story_coordinator.read_story(
                                  plan_path.read_text(encoding="utf-8")).parsed),
        "key-of-417", "#417")
    plan_approval.show("l5-plan", [plan])
    assert marked("story-417") in capsys.readouterr().out


def marked_arguments(story_id: str, key: str = "", *, shared: bool = False) -> list[str]:
    return [f"<arguments for {story_id}>"]


def test_every_printed_command_names_its_story_through_the_one_composition(
        repository, tmp_path, monkeypatch, capsys):
    on_a_local_story_branch(repository, tmp_path, "story-002", "a-shared-key")
    on_a_local_story_branch(repository, tmp_path, "story-003", "a-shared-key")
    monkeypatch.setattr(brief_key, "run_arguments", marked_arguments)
    marker = marked_arguments("story-002")[0]

    assert marker in plan_run_offer.run_command(HARNESS_ROOT, "story-002",
                                                key="a-shared-key")
    assert marker in plan_approval.offer_sentence(HARNESS_ROOT, "story-002")
    assert marker in story_coordinator.resume_command("story-002")
    found = story_lookup.look_up("a-shared-key", HARNESS_ROOT, repository,
                                 config_of(repository), now=NOW)
    capsys.readouterr()
    story_lookup.refuse("l5-run", found)
    assert marker in capsys.readouterr().err


# ==========================================================================
# 5. The commands the harness prints reach the story they are for
# ==========================================================================


def coordinator_texts(story_id: str, run_dir: Path) -> dict[str, str]:
    """Every text the coordinator writes that hands a developer a command to
    continue a run, for one story."""
    state = story_coordinator.RunState(story_id=story_id,
                                       branch=f"a-branch-of-{story_id}",
                                       status="a status", current_stage="a-stage")
    return {
        "the login pause": story_coordinator.login_continuation(story_id),
        "the pause commit": story_coordinator.pause_commit_message(state, "a reason"),
        "the escalation summary": story_coordinator.escalation_summary(
            run_dir, state, "a reason"),
    }


def test_each_resume_command_the_coordinator_writes_reaches_the_story_it_names(
        repository, tmp_path, monkeypatch):
    story_id = "story-002"
    on_a_local_story_branch(repository, tmp_path, story_id, "a-key-of-its-own")
    command = story_coordinator.resume_command(story_id)
    assert shlex.split(command)[0] == RUN_SCRIPT

    escalated = tmp_path / "an-escalated-run"
    escalated.mkdir()
    for where, text in coordinator_texts(story_id, escalated).items():
        assert command in text, where

    status, started = l5_run(monkeypatch, repository, *shlex.split(command)[1:])
    assert status == 0
    assert started.stories == [story_id]


def test_the_commit_subjects_the_coordinator_reads_back_still_name_the_number():
    story_id = "story-002"
    state = story_coordinator.RunState(story_id=story_id, branch="a-branch",
                                       current_stage="a-stage")
    pause = story_coordinator.pause_commit_message(state, "a reason").splitlines()[0]
    escalation = story_coordinator.escalation_commit_message(
        state, "a reason").splitlines()[0]

    assert story_coordinator.paused_story(pause) == story_id
    assert story_coordinator.escalated_story(escalation) == story_id


def test_the_offer_s_enter_starts_the_story_by_its_number(monkeypatch):
    launched = []

    def recorded(argv, **kwargs):
        launched.append(list(argv))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(plan_run_offer.subprocess, "run", recorded)

    assert plan_run_offer.launch_run(HARNESS_ROOT, "story-002") == 0
    assert plan_run_offer.launch_run(HARNESS_ROOT, "story-002", "a-base") == 0

    script = str(plan_run_offer.run_script(HARNESS_ROOT))
    assert launched[0] == [script, STORY_OPTION, "story-002"]
    assert launched[1][:3] == [script, STORY_OPTION, "story-002"]
    assert launched[1][-1] == "a-base"


#: Keys a tracker could answer that a shell would split, read as a comment,
#: act on or refuse, were a printed command to carry them as they are. This
#: module's inputs.
KEYS_A_SHELL_WOULD_BREAK = (
    "a key holding spaces",
    "#464",
    "issues?state=open&page=2",
    "it's $HOME; `true` | cat > a-file-nobody-asked-for",
)


@pytest.mark.parametrize("key", KEYS_A_SHELL_WOULD_BREAK)
def test_a_printed_command_for_a_key_a_shell_would_break_reaches_its_story(
        key, repository, tmp_path, monkeypatch):
    """The command is split as a shell splits it — by a shell, which hands its
    words to a stub `l5-run` that records them — and those words are the key,
    whole, which reaches the story that recorded it. Joined with plain spaces,
    each of these keys reaches `l5-run` as other words, or none."""
    on_a_local_story_branch(repository, tmp_path, "story-002", key)
    stub = stubbed_harness(tmp_path / "stubbed")
    monkeypatch.chdir(tmp_path)
    command = plan_run_offer.run_command(stub.root, "story-002", key=key)

    subprocess.run(command, shell=True, cwd=tmp_path, check=True,
                   capture_output=True,
                   env=dict(os.environ, L5_RUN_STUB_LOG=str(stub.log)))
    handed = stub.launched()["argv"][1:]

    assert handed == [key]
    status, started = l5_run(monkeypatch, repository, *handed)
    assert status == 0
    assert started.stories == ["story-002"]


# ==========================================================================
# 6. The lines the drives above do not reach
# ==========================================================================


#: The brief the stories below record, and the label it is shown by. Inputs.
RECORDED_KEY = "key-of-a-story-in-flight"
RECORDED_LABEL = "#in-flight"


def a_brief_recorded_on(story: Path, key: str, label: str) -> None:
    """The brief recorded on a fixture's committed story through the field's
    own writer, and committed where the story is, as a plan commit lands."""
    recorded = brief_key.record(story, key, label)
    assert recorded.recorded, recorded.detail
    git(story.parent, "add", "--", story.name)
    git(story.parent, "commit", "-q", "-m", "record the brief this was planned from")


def delivers_nothing(prompt, **keywords):
    """An Inspector that finishes without writing a findings file, so the
    inspection is made again and announced again."""
    return AgentResult(ok=True, result_text="inspected, and wrote nothing")


#: The Inspector each inspection is made with, and how many announcements it
#: is made under: one, and one more for the second invocation.
INSPECTIONS = {
    "announced once": (lambda target, config, journal:
                       Inspector(target, config, journal), 1),
    "announced again": (lambda target, config, journal: delivers_nothing, 2),
}


@pytest.mark.parametrize("how", list(INSPECTIONS))
def test_the_inspection_s_announcements_name_the_story_brief_first(
        how, tmp_path, harness, monkeypatch):
    journal = tmp_path / "inspected-journal.txt"
    target = an_inspected_target(tmp_path / "inspected", journal, **{
        story_inspection.MAX_FILES_KEY: ROOMY_CAP,
        inspection.MIN_SEVERITY_KEY: str(min(SEVERITY_ENUM))})
    config = harness_config.load_config(target)
    a_brief_recorded_on(target / config["stories_dir"] / f"{INSPECTED_STORY}.yaml",
                        RECORDED_KEY, RECORDED_LABEL)
    inspector, count = INSPECTIONS[how]
    install(monkeypatch, inspector(target, config, journal))

    assert run_inspected(target, harness, InspectedRunner(target, journal)) == 0

    announced = [message for kind, message in kinds_and_messages(target)
                 if kind == ANNOUNCEMENT]
    name = named(INSPECTED_STORY, RECORDED_KEY, RECORDED_LABEL)
    assert len(announced) == count, announced
    for message in announced:
        assert name in message, message
    assert lines_naming_the_number("\n".join(announced), INSPECTED_STORY, name) == []


def test_a_resume_refused_because_nothing_changed_names_the_story_brief_first(
        tmp_path, capsys):
    root = a_guarded_target(tmp_path / "guarded", harness_inside=True,
                            on_the_story_branch=True)
    a_brief_recorded_on(guarded_story_path(root), RECORDED_KEY, RECORDED_LABEL)
    escalate(root, root)
    capsys.readouterr()

    refused = story_coordinator.run_story(GUARDED_STORY, root, root,
                                          GuardedRunner(root))

    said = capsys.readouterr()
    printed = said.out + said.err
    name = named(GUARDED_STORY, RECORDED_KEY, RECORDED_LABEL)
    reason = story_coordinator.escalation_reason(guarded_run_dir(root))
    assert refused != 0
    # The refusal that quotes why the run escalated, which is this one.
    assert reason and reason in printed, printed
    assert name in printed, printed
    subjects = tuple(git(root, "log", "--format=%s", GUARDED_BRANCH,
                         "--not", GUARDED_BASE).splitlines())
    assert lines_naming_the_number(printed, GUARDED_STORY, name,
                                   subjects + tuple(reason.splitlines())) == []


def test_a_story_that_already_ended_is_named_brief_first_when_it_is_run_again(
        tmp_path, harness_root, capsys):
    target = a_target(tmp_path, "ended")
    assert run(target, harness_root, verdicts=[PASS]) == 0
    capsys.readouterr()

    again = run(target, harness_root, verdicts=[PASS])

    said = capsys.readouterr()
    printed = said.out + said.err
    name = named(RUN_STORY, RUN_KEY)
    ended = story_coordinator.load_state(the_run_dir(target)).status
    assert again != 0
    assert ended in printed, printed
    assert name in printed, printed
    assert lines_naming_the_number(printed, RUN_STORY, name,
                                   subjects_on_the_run_branch(target)) == []


def test_the_suite_pass_lines_name_the_story_brief_first(tmp_path, harness_root, capsys):
    """Without a remote the push cannot land, so a configured command is told
    nothing and one line says why; a bound that is not a number refuses the
    publish in a line naming the key. Each is the one line naming the story
    that the same run without the command does not print."""
    command = str(exits(tmp_path / "suite-pass-command", 0, "a pass recorded"))
    printed = {
        "unconfigured": a_run_printed(tmp_path, harness_root, capsys, [PASS],
                                      called="no-suite-pass"),
        "not published": a_run_printed(tmp_path, harness_root, capsys, [PASS],
                                       called="suite-pass",
                                       **{suite_pass.COMMAND_KEY: command}),
        "refused": a_run_printed(tmp_path, harness_root, capsys, [PASS],
                                 called="suite-pass-refused",
                                 **{suite_pass.COMMAND_KEY: command,
                                    suite_pass.TIMEOUT_KEY: "0"}),
    }
    name = named(RUN_STORY, RUN_KEY)

    def naming(text: str) -> list[str]:
        return [line for line in text.splitlines() if name in line]

    unconfigured, _ = printed["unconfigured"]
    for outcome in ("not published", "refused"):
        text, subjects = printed[outcome]
        assert len(naming(text)) == len(naming(unconfigured)) + 1, (outcome, text)
        assert lines_naming_the_number(text, RUN_STORY, name, subjects) == [], outcome
    refused, _ = printed["refused"]
    [bound] = [line for line in refused.splitlines() if suite_pass.TIMEOUT_KEY in line]
    assert name in bound, bound
