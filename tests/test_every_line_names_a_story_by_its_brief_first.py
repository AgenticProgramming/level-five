"""Independent validation for story-248, extended by story-269: every line
`l5-plan`, `l5-run` and `l5-status` print names a story by its brief first, its
number in parentheses, and every `l5-run` command the harness prints reaches
the story it is for.

A developer tracks work by the brief it was filed under, and the harness used
to name a story only by the number it reserved. story-248 left one kind of line
naming the number alone — what `l5-plan` says about a planning session's claim
on a number: reserving it, giving it back, and claiming the number a plan
carries in the reserved one's place — and story-269 names those the same way.
Written from the stories' acceptance criteria rather than from the
implementation:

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
    reporting a constructed line beside staying silent on each exempt form; a
    reservation and a release, each naming the number alone and each naming
    the story, are among the lines constructed. An `l5-plan` session is read
    from its first line, so the line saying the number was reserved is read
    with the rest.

  * **the lines about a planning session's claim.** Each story such a line
    names is named as the rest of the session names it: the plan's story as
    the approval screen names it — by a brief key the plan carries of its own,
    where it carries one — and the reserved story by the brief the session was
    planned from. Each path is driven with a brief through the real `l5-plan`
    and every line it prints is read: a session that writes no plan; one whose
    plan carries another number, approved, with and without a key of its own;
    one whose claim on that number is refused because another planning
    session holds it, where the advice naming the number the plan must be
    given, with the command that then offers it, is the one line naming the
    number alone, because there it is what the developer types; the form
    printed with no remote; a worktree that cannot be created; and a release
    that cannot be made. A claim that cannot be recorded, and a worktree git
    cannot say the commit of, are driven through `hold_carried_id` as
    `l5-plan` calls it, each beside the same call made for a session planned
    from request text, whose lines name the numbers alone and which the same
    reading reports. Each reading that finds no line naming a number alone
    sits beside the claim line it is about, found carrying the name.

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
    carry the marker: a site composing its own name or command would not. So
    must every line `give_back` and `hold_carried_id` print, down each path
    they print on.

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
and the built workflows are the planning fixtures'; the planning tree a
reservation was claimed for, and the number a plan carries in place of the
reserved one, are
`tests/test_a_waiting_plan_is_found_by_the_id_it_carries.py`'s; a plan
carrying a key of its own is
`tests/test_an_approved_plan_is_published_onto_the_item_it_names.py`'s; the
coordinator run is
`tests/test_a_brief_follows_its_story.py`'s target, runner and harness; the
inspection's is `tests/test_a_completed_story_is_inspected.py`'s, the
escalated resume's `tests/test_resume_guard.py`'s, and the stub `l5-run` a
shell hands its words to `tests/test_plan_run_offer.py`'s.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

import conftest
from agent_runner import AgentResult

import brief_key
import command_words
import filed_query
import harness_config
import inspection
import launching
import plan_approval
import plan_run_offer
import run_display
import run_status
import story_coordinator
import story_ids
import story_inspection
import story_lookup
import story_picker
import suite_pass
import worktrees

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
from test_plan_run_offer import run_as_typed, stubbed_harness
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
    planning_record,
    run_l5_run,
    stories_relative,
)
from test_a_waiting_plan_is_found_by_the_id_it_carries import (
    CARRIED,
    a_planning_tree_reserved_on_a_remote,
    reserved_beside,
)
from test_an_approved_plan_is_published_onto_the_item_it_names import carrying
from test_a_planning_session_that_ends_with_a_draft_can_be_gone_back_to import (
    typed_words,
)
from test_plan_commit import PLANNED_WORKFLOW, remote_refs, writes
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
    inside a word holding a `/` or the system's own separator (a branch, or a
    path written for the harness or printed natively for a person), inside
    one of the commit `subjects`, or as the argument of the option a printed
    `l5-run` command names a story by — the forms a story keeps its number
    in."""
    number = re.compile(rf"(?<![\w-]){re.escape(story_id)}(?![\w-])")
    kept = (name, f"{STORY_OPTION} {story_id}", *subjects)
    separators = {"/", os.sep}
    found = []
    for line in text.splitlines():
        rest = line
        # An empty text would be "found" between every character, and the
        # number would then never be seen at all.
        for one in (one for one in kept if one):
            rest = rest.replace(one, " ")
        rest = " ".join(word for word in rest.split()
                        if not any(separator in word for separator in separators))
        if number.search(rest):
            found.append(line)
    return found


def test_the_reading_reports_a_line_naming_the_number_and_passes_the_kept_forms():
    """The control for every "no line names the number" below: constructed
    lines, one of each kind, read by the same function."""
    story_id, name = "story-001", named("story-001", "item-17", "#17")
    subject = "Plan story-001: A planned story"
    command = f"{RUN_SCRIPT} {STORY_OPTION} {story_id}"
    # The claim lines among them, each carrying the branch the claim is made
    # as, which holds the number inside a word the reading passes: so a claim
    # line naming the number alone beside it is reported, and the same line
    # naming the story is not.
    reported = [
        "l5-plan: story-001 runs on a mandate conferred by A Developer",
        "[stamp] item status in_progress sent for story-001",
        "story-001",
        f"story-001 stopped; run it again with: {command}",
        "l5-plan: reserved story-001 on origin as story/story-001.",
        "l5-plan: released the claim on story-001 (story/story-001 on origin); "
        "the session wrote no artifact.",
    ]
    kept = [
        f"l5-plan: {name}: A planned story",
        "l5-plan: pushed story/story-001 to origin",
        f"l5-plan: committed .harness/stories/story-001.yaml as {subject}",
        "l5-plan: planning in /tmp/a-target-worktrees/story-001, cut from main.",
        # The same line naming the tree as a person is shown it on the running
        # system: natively, absolute, in the system's own separators.
        f"l5-plan: planning in "
        f"{os.path.join(os.path.abspath(os.sep), 'a-target-worktrees', story_id)}, "
        f"cut from main.",
        "story-0010 is another story altogether",
        f"{name} stopped; run it again with: {command}",
        f"l5-plan: reserved {name} on origin as story/story-001.",
        f"l5-plan: released the claim on {name} (story/story-001 on origin); "
        f"the session wrote no artifact.",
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


def the_line(text: str, *phrases: str) -> str:
    """The one line of `text` holding every one of `phrases`: how a line a
    command prints is found to be printed before what it names is read."""
    found = [line for line in text.splitlines()
             if all(phrase in line for phrase in phrases)]
    assert len(found) == 1, (phrases, text)
    return found[0]


def the_screen(output: str, name: str) -> str:
    """The approval screen's line naming the story: the last line naming it
    above the first choice of the menu the screen is shown with. Found by the
    menu rather than as the first line naming the story, because the lines
    about the claim, which come first, name it too."""
    lines = output.splitlines()
    menu = next(index for index, line in enumerate(lines)
                if plan_approval.READ.words in line)
    return next(line for line in reversed(lines[:menu]) if name in line)


@pytest.fixture
def approved(tmp_path, planning_harness):
    """One brief-driven `l5-plan` session, approved and its run declined."""
    planning = a_planning_target(tmp_path, "named", answer_naming(brief=a_brief()))
    status, output, story_id = plan_from_the_brief(
        planning, planning_harness, CONFIRMS + APPROVES)
    assert status == 0, output
    return planning, output, story_id


def test_every_line_l5_plan_prints_about_the_story_names_it_brief_first(approved):
    """Read from the session's first line: the reservation is read with the
    rest, and is found naming the story by its brief."""
    planning, output, story_id = approved
    name = named(story_id, CANONICAL, LABEL)

    assert name in the_line(output, "l5-plan: reserved "), output
    assert lines_naming_the_number(
        output, story_id, name,
        subjects_on_the_story_branch(planning, story_id)) == []


#: The script every printed run command starts, by name.
RUN_SCRIPT = plan_run_offer.run_script(HARNESS_ROOT).name


def skip_lines(output: str) -> list[str]:
    """The lines a declined offer prints, each handing over an `l5-run`
    command after " with: ".

    The command is printed for a person by the harness's printed form, so it
    is read back as `typed_words` reads a printed command on each system. A
    line handing over some other command is not read as one."""
    found = []
    for line in output.splitlines():
        if " with: " not in line:
            continue
        handed = line.split(" with: ", 1)[1]
        words = typed_words(handed) if RUN_SCRIPT in handed else []
        if words and Path(words[0]).name == RUN_SCRIPT:
            found.append(line)
    return found


def arguments_of(line: str) -> list[str]:
    """What a printed command hands `l5-run`: the words after the script."""
    return typed_words(line.split(" with: ", 1)[1])[1:]


def test_the_screen_the_offer_and_the_skip_line_name_the_story_and_the_command_reaches_it(
        approved, monkeypatch):
    planning, output, story_id = approved
    name = named(story_id, CANONICAL, LABEL)
    screen = the_screen(output, name)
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
        reply=CONFIRMS + APPROVES, L5_STUB_WRITE=writes(*written))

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
        planning, planning_harness, CONFIRMS + APPROVES)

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

    result = run_l5_run(planning, story_id, conftest.APPROVES_AND_RUNS,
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
    """Everything a coordinator run printed and logged — the summary l5-run
    prints last among it, printed as l5-run prints it — and the subjects of
    the commits it left on its branch. `settings` are added to the target's
    configuration."""
    target = a_target(tmp_path, called, **settings)
    capsys.readouterr()
    code = run(target, harness, verdicts=verdicts)
    run_display.finish(code)
    said = capsys.readouterr()
    assert conftest.printed_account(said.out).summary, said.out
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
    configure(repository,
              **{filed_query.COMMAND_KEY: conftest.fake_command(tracker.command)})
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


#: The process the claim lines below are printed for. This module's input:
#: each line begins with whatever process it is handed.
PROCESS = "a-planning-process"


def refusing_deletes(remote: Path) -> None:
    """A hook in the bare `remote` refusing every push that deletes a ref and
    accepting every other, so a claim is made there and its release refused."""
    hook = remote / "hooks" / "pre-receive"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(
        "#!/bin/sh\n"
        "while read old new ref; do\n"
        '  case "$new" in\n'
        "    *[!0]*) ;;\n"
        '    *) echo "this remote refuses every delete" >&2; exit 1 ;;\n'
        "  esac\n"
        "done\n"
        "exit 0\n",
        encoding="utf-8")
    hook.chmod(0o755)


def test_every_line_about_a_claim_names_its_stories_through_the_one_composition(
        tmp_path, monkeypatch, capsys):
    """The one-composition check, carried to `give_back` and
    `hold_carried_id`: with the name composition replaced by the marker, every
    line either prints naming a story carries the marker, down each path it
    prints on — the plan's number claimed, recorded and the reserved claim
    given back; that claim refused, because the number is held now; a
    worktree git cannot say the commit of; the form with no remote; the
    plan's number claimed and its record not written, so that claim is given
    back; and a release made and one refused, each handed no name, so that
    the story is named by the composition of its number alone. A name
    composed on its own leaves its number outside a marker, which the check
    reports even on a line whose other name carries one.

    The plan's story is named as the approval screen names it, through
    `names_of` over the plan read and named by the brief, as `l5-plan` names
    it before handing the names over."""
    planning, config, reserved, tree = a_planning_tree_reserved_on_a_remote(
        tmp_path / "marked")
    unrecorded, unrecorded_config, unrecorded_reserved, unrecorded_tree = \
        a_planning_tree_reserved_on_a_remote(tmp_path / "unrecorded")
    plan_path = tree / stories_relative(planning, CARRIED)
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(f"story:\n  id: {CARRIED}\n", encoding="utf-8")
    monkeypatch.setattr(brief_key, "story_name", marked)
    [plan] = plan_approval.read_plans([plan_path])
    names = plan_approval.names_of([plan_approval.with_brief(plan, CANONICAL, LABEL)])

    def held(worktree: Path, remote: str = "origin") -> bool:
        return plan_approval.hold_carried_id(
            PROCESS, planning.root, worktree, config, remote, reserved, CARRIED,
            PLANNED_WORKFLOW, CANONICAL, LABEL, names=names)

    carried_branch = planning.planned_branch(CARRIED)
    capsys.readouterr()
    assert held(tree) is True
    assert held(tree) is False
    assert held(tmp_path / "a-worktree-that-is-not-there") is False
    assert held(tree, remote="") is True
    assert plan_approval.give_back(PROCESS, planning.root, "origin", CARRIED,
                                   carried_branch, "a reason") is True
    made, detail = story_ids.claim(planning.root, "origin", carried_branch, "main")
    assert made, detail
    refusing_deletes(planning.remote)
    assert plan_approval.give_back(PROCESS, planning.root, "origin", CARRIED,
                                   carried_branch, "a reason") is False

    lines = capsys.readouterr().out.splitlines()
    assert any(marked(reserved) in line for line in lines), lines
    for line in lines:
        assert marked(reserved) in line or marked(CARRIED) in line, line
        # The marker on one name does not vouch for the other: a number
        # standing outside its own marker, and outside a branch or a path, is
        # reported.
        assert lines_naming_the_number(line, reserved, marked(reserved)) == [], line
        assert lines_naming_the_number(line, CARRIED, marked(CARRIED)) == [], line

    # The plan's number claimed and its record not written, so that claim is
    # given back. Read apart from the lines above, because the line saying the
    # record could not be written names no story and carries no marker.
    record = planning_record(unrecorded_tree)
    record.unlink()
    record.mkdir()
    assert plan_approval.hold_carried_id(
        PROCESS, unrecorded.root, unrecorded_tree, unrecorded_config, "origin",
        unrecorded_reserved, CARRIED, PLANNED_WORKFLOW, CANONICAL, LABEL,
        names=names) is False
    printed = capsys.readouterr().out
    assert marked(unrecorded_reserved) in the_line(printed, "; claimed "), printed
    assert marked(CARRIED) in the_line(printed, "released the claim on"), printed
    assert lines_naming_the_number(printed, CARRIED, marked(CARRIED)) == []
    assert lines_naming_the_number(printed, unrecorded_reserved,
                                   marked(unrecorded_reserved)) == []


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
    # Joined with spaces from words no system quotes, so the running system's
    # split reads back the words it was joined from.
    assert command_words.split(command)[0] == RUN_SCRIPT

    escalated = tmp_path / "an-escalated-run"
    escalated.mkdir()
    for where, text in coordinator_texts(story_id, escalated).items():
        assert command in text, where

    status, started = l5_run(monkeypatch, repository,
                             *command_words.split(command)[1:])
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

    # `l5-run` is started through the interpreter running the harness.
    started = launching.script_argv(plan_run_offer.run_script(HARNESS_ROOT))
    assert launched[0] == [*started, STORY_OPTION, "story-002"]
    assert launched[1][:len(started) + 2] == [*started, STORY_OPTION, "story-002"]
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
    """The command is split as a shell splits it — by the shell it is printed
    for, a POSIX shell on macOS and Linux and PowerShell on Windows, which
    hands its words to a stub `l5-run` that records them — and those words are
    the key, whole, which reaches the story that recorded it. Joined with plain
    spaces, each of these keys reaches `l5-run` as other words, or none."""
    on_a_local_story_branch(repository, tmp_path, "story-002", key)
    stub = stubbed_harness(tmp_path / "stubbed")
    monkeypatch.chdir(tmp_path)
    command = plan_run_offer.run_command(stub.root, "story-002", key=key)

    run_as_typed(command, cwd=tmp_path, check=True, capture_output=True,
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


# ==========================================================================
# 7. The lines about a planning session's claim on a number
#
# Each session below is planned from a brief, so the reserved story's name is
# the brief's label then its number; each control made for a session planned
# from request text says so where it is made. A plan written under
# another number is named as the approval screen names it: by the session's
# brief where it carries no key, and by its own key where it carries one.
# ==========================================================================


#: A key a plan carries of its own, which is not the brief the session was
#: planned from. This module's input.
PLAN_S_OWN_KEY = "a-key-the-plan-carries-of-its-own"


def a_briefed_target(tmp_path: Path, name: str):
    """A planning target whose filed-query command answers a brief, with the
    canonical key and label every name below is worked out from."""
    return a_planning_target(tmp_path, name, answer_naming(brief=a_brief()))


def the_plan_under(planning, story_id: str) -> str:
    """What the stub session writes: one plan, under `story_id`."""
    return writes((stories_relative(planning, story_id),
                   story_text(ADDING["name"], story_id=story_id, mandate=False)))


def test_a_session_that_writes_no_plan_names_the_story_brief_first_on_every_line(
        tmp_path, planning_harness):
    """Nothing is written, so the claim is given back. Read from the first
    line, the reservation and the release each name the story by its brief,
    and no line names its number alone."""
    planning = a_briefed_target(tmp_path, "nothing")
    reserved = next_reserved_id(planning)

    status, output = plan_on_a_terminal(planning, planning_harness, "--brief", KEY,
                                        reply=CONFIRMS)

    assert status == 0, output
    name = named(reserved, CANONICAL, LABEL)
    assert name in the_line(output, "l5-plan: reserved "), output
    assert name in the_line(output, "released the claim on"), output
    assert lines_naming_the_number(output, reserved, name) == []


#: Each plan a session writes under a number other than the one it reserved,
#: as what is done to the plan the stub writes, and the key and label the
#: approval screen then names it by.
CARRYING = {
    "the session's brief": (lambda text: text, (CANONICAL, LABEL)),
    "a key of its own": (lambda text: carrying(text, PLAN_S_OWN_KEY),
                         (PLAN_S_OWN_KEY, "")),
}


@pytest.mark.parametrize("plan", list(CARRYING))
def test_a_plan_carrying_another_number_names_both_stories_brief_first_on_every_line(
        plan, tmp_path, planning_harness):
    """The plan's number is claimed in the reserved one's place, recorded, and
    the reserved claim given back with the reason; approved, the plan is
    branched on its own number. Every line names the plan's story as the
    approval screen names it and the reserved story by the session's brief,
    and neither by its number alone outside a branch, a path or the subject of
    a commit the plan's branch holds."""
    planning = a_briefed_target(tmp_path, "carried")
    reserved = reserved_beside(planning)
    written, (key, label) = CARRYING[plan]
    text = written(story_text(ADDING["name"], story_id=CARRIED, mandate=False))

    status, output = plan_on_a_terminal(
        planning, planning_harness, "--brief", KEY, reply=CONFIRMS + APPROVES,
        L5_STUB_WRITE=writes((stories_relative(planning, CARRIED), text)))

    assert status == 0, output
    carried = named(CARRIED, key, label)
    reserved_name = named(reserved, CANONICAL, LABEL)
    assert the_screen(output, carried).split(carried, 1)[1].startswith(":"), output
    claim = the_line(output, "; claimed ")
    assert carried in claim and reserved_name in claim, claim
    assert carried in the_line(output, "the planning record names"), output
    release = the_line(output, "released the claim on")
    assert reserved_name in release and carried in release, release
    branching = the_line(output, "branching as")
    assert carried in branching and reserved_name in branching, branching
    subjects = subjects_on_the_story_branch(planning, CARRIED)
    assert lines_naming_the_number(output, CARRIED, carried, subjects) == []
    assert lines_naming_the_number(output, reserved, reserved_name, subjects) == []


def test_a_claim_another_session_holds_is_refused_naming_both_stories_brief_first(
        tmp_path, planning_harness):
    """A first session leaves a plan under a number it claimed, unapproved; a
    second planned from the same brief writes its plan under that number too,
    so its claim is refused and the plan must carry the number it reserved.
    Every line the second session prints names both stories by their brief,
    except the advice naming the number the plan must be given, with the
    command that then offers it: that is the one line naming the reserved
    number alone, because there the number is what the developer types."""
    planning = a_briefed_target(tmp_path, "held")
    reserved_beside(planning)
    first, said = plan_on_a_terminal(
        planning, planning_harness, "--brief", KEY,
        reply=CONFIRMS + REJECTS.encode(),
        L5_STUB_WRITE=the_plan_under(planning, CARRIED))
    assert first == 1, said
    reserved = reserved_beside(planning)

    status, output = plan_on_a_terminal(
        planning, planning_harness, "--brief", KEY, reply=CONFIRMS,
        L5_STUB_WRITE=the_plan_under(planning, CARRIED))

    assert status == 1, output
    # The claim kept is the reservation predicted above.
    assert f"refs/heads/{planning.planned_branch(reserved)}" \
        in remote_refs(planning.remote)
    carried = named(CARRIED, CANONICAL, LABEL)
    reserved_name = named(reserved, CANONICAL, LABEL)
    assert carried in the_line(output, "could not claim"), output
    assert carried in the_line(
        output, "could not make the planning worktree hold"), output
    refusal = the_line(output, "the session wrote")
    assert carried in refusal and reserved_name in refusal, refusal
    assert reserved_name in the_line(output, "is kept"), output
    assert lines_naming_the_number(output, CARRIED, carried) == []
    advice = lines_naming_the_number(output, reserved, reserved_name)
    assert len(advice) == 1 and f"{STORY_OPTION} {reserved}" in advice[0], advice


def test_with_no_remote_a_plan_carrying_another_number_names_both_stories_brief_first(
        tmp_path, planning_harness):
    """No remote, so nothing is reserved or claimed: the line saying so, and
    the line saying the plan carries another number that the planning record
    names in the reserved one's place, each name the stories by the brief."""
    planning = a_briefed_target(tmp_path, "remoteless")
    [remote] = planning.git("remote").stdout.split()
    removed = planning.git("remote", "remove", remote)
    assert removed.returncode == 0, removed.stderr
    planning.remote = None
    reserved = reserved_beside(planning)

    status, output = plan_on_a_terminal(
        planning, planning_harness, "--brief", KEY,
        reply=CONFIRMS + REJECTS.encode(),
        L5_STUB_WRITE=the_plan_under(planning, CARRIED))

    assert status == 1, output
    carried = named(CARRIED, CANONICAL, LABEL)
    reserved_name = named(reserved, CANONICAL, LABEL)
    assert reserved_name in the_line(output, "no reservation was made"), output
    unclaimed = the_line(output, "nothing was claimed")
    assert carried in unclaimed and reserved_name in unclaimed, unclaimed
    assert lines_naming_the_number(output, CARRIED, carried) == []
    assert lines_naming_the_number(output, reserved, reserved_name) == []


def test_a_worktree_that_cannot_be_created_gives_the_claim_back_naming_the_story_brief_first(
        tmp_path, planning_harness):
    """Something already stands where the planning worktree would be made, so
    none is, and the claim is given back naming the story by its brief."""
    planning = a_briefed_target(tmp_path, "occupied")
    reserved = next_reserved_id(planning)
    occupied = worktrees.worktree_path(planning.root,
                                       harness_config.load_config(planning.root),
                                       planning.planned_branch(reserved))
    occupied.mkdir(parents=True)
    (occupied / "in-the-way").write_text("where the worktree would go\n",
                                         encoding="utf-8")

    status, output = plan_on_a_terminal(planning, planning_harness, "--brief", KEY,
                                        reply=CONFIRMS)

    assert status != 0, output
    name = named(reserved, CANONICAL, LABEL)
    assert name in the_line(output, "released the claim on"), output
    assert lines_naming_the_number(output, reserved, name) == []


def test_a_release_that_could_not_be_made_names_the_story_brief_first(
        tmp_path, planning_harness):
    """The remote refuses deletes, so the claim of a session that wrote nothing
    stays where it is, and the line saying it could not be given back names
    the story by its brief."""
    planning = a_briefed_target(tmp_path, "unreleased")
    refusing_deletes(planning.remote)
    reserved = next_reserved_id(planning)

    status, output = plan_on_a_terminal(planning, planning_harness, "--brief", KEY,
                                        reply=CONFIRMS)

    assert status == 0, output
    assert f"refs/heads/{planning.planned_branch(reserved)}" \
        in remote_refs(planning.remote)
    name = named(reserved, CANONICAL, LABEL)
    assert name in the_line(output, "could not release the claim on"), output
    assert lines_naming_the_number(output, reserved, name) == []


def held_for(planning, config, reserved: str, tree: Path, *, briefed: bool) -> bool:
    """`hold_carried_id` called as `l5-plan` calls it: for a session planned
    from a brief, the plan named as the approval screen names one carrying a
    key of its own; or, `briefed` false, for one planned from request text,
    with no brief and no names."""
    if not briefed:
        return plan_approval.hold_carried_id(
            PROCESS, planning.root, tree, config, "origin", reserved, CARRIED,
            PLANNED_WORKFLOW, None)
    return plan_approval.hold_carried_id(
        PROCESS, planning.root, tree, config, "origin", reserved, CARRIED,
        PLANNED_WORKFLOW, CANONICAL, LABEL,
        names={CARRIED: named(CARRIED, PLAN_S_OWN_KEY)})


def test_a_claim_that_cannot_be_recorded_is_given_back_naming_the_plan_s_story_brief_first(
        tmp_path, capsys):
    """The planning record's path is a directory, so the claim made on the
    plan's number cannot be recorded and is given back. For a session planned
    from a brief, the claim and its release name the plan's story as the
    screen names it and the reserved story by the brief.

    The control is the same call made for a session planned from request
    text: the same reading, looking for the same names, reports its claim line
    and its release, each naming the numbers alone."""
    def unrecordable(where: str, briefed: bool) -> tuple[str, str]:
        planning, config, reserved, tree = a_planning_tree_reserved_on_a_remote(
            tmp_path / where)
        record = planning_record(tree)
        record.unlink()
        record.mkdir()
        capsys.readouterr()
        assert held_for(planning, config, reserved, tree, briefed=briefed) is False
        return reserved, capsys.readouterr().out

    reserved, printed = unrecordable("from-a-brief", True)
    carried = named(CARRIED, PLAN_S_OWN_KEY)
    reserved_name = named(reserved, CANONICAL, LABEL)
    claim = the_line(printed, "; claimed ")
    assert carried in claim and reserved_name in claim, claim
    assert carried in the_line(printed, "released the claim on"), printed
    assert lines_naming_the_number(printed, CARRIED, carried) == []
    assert lines_naming_the_number(printed, reserved, reserved_name) == []

    _, unbriefed = unrecordable("from-request-text", False)
    assert lines_naming_the_number(unbriefed, CARRIED, carried) == [
        the_line(unbriefed, "; claimed "),
        the_line(unbriefed, "released the claim on")]


def test_a_worktree_git_cannot_say_the_commit_of_names_the_plan_s_story_brief_first(
        tmp_path, capsys):
    """The worktree's git directory is gone, so git cannot say which commit it
    stands at and the plan's number is not claimed; for a session planned from
    a brief, the line saying so names the plan's story as the screen names it.

    The control is the same call made for a session planned from request
    text, whose line the same reading reports naming the number alone."""
    def unreadable(where: str, briefed: bool) -> str:
        planning, config, reserved, tree = a_planning_tree_reserved_on_a_remote(
            tmp_path / where)
        # Removed before it is written again: git on Windows marks a linked
        # worktree's `.git` file hidden, and Windows refuses to open a hidden
        # file for rewriting, where a new file is written as anywhere else.
        (tree / ".git").unlink()
        (tree / ".git").write_text(
            f"gitdir: {tmp_path / where / 'a-git-directory-that-is-gone'}\n",
            encoding="utf-8")
        capsys.readouterr()
        assert held_for(planning, config, reserved, tree, briefed=briefed) is False
        return capsys.readouterr().out

    printed = unreadable("from-a-brief", True)
    carried = named(CARRIED, PLAN_S_OWN_KEY)
    assert carried in the_line(printed, "could not claim"), printed
    assert lines_naming_the_number(printed, CARRIED, carried) == []

    unbriefed = unreadable("from-request-text", False)
    assert lines_naming_the_number(unbriefed, CARRIED, carried) == [
        the_line(unbriefed, "could not claim")]
