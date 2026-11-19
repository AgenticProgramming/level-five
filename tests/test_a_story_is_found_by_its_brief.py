"""Independent validation for story-248: a story is found by the brief it was
planned from.

A developer tracks work by its brief and the harness names a run by its story
number. Given a brief key, `l5-run` and `l5-status` put it once to the
target's tracker command and find the story whose recorded brief key equals
the canonical key the command answered, or the key exactly as typed. Written
from the story's acceptance criteria rather than from the implementation:

  * **wherever the repository knows the story.** One story is put in each
    place a story can be known — committed on the base, committed on a local
    story branch, committed on a story branch that is only a remote-tracking
    ref, in a tree standing on its branch, waiting for approval in a planning
    worktree, and being planned in one — and is looked up by a key typed in a
    form the story did not record, with a tracker answering the canonical key
    it did record.

  * **the canonical key is what found it.** Beside each of those, the same
    story is looked up with a tracker that answers no key at all, and is not
    found; and the same story is found from the canonical key typed directly.
    So a lookup that matched only as typed fails the first case in every
    place, rather than passing it on a key the fixture happened to record.

  * **a run folder in a tree off the story's branch.** A run started in the
    primary checkout on the story's branch leaves its run folder there after
    the checkout moves back to the base, while the story's artifact is
    committed only on its branch. With the branch local, only on its
    remote-tracking ref, or under another tree, the story is found by its
    recorded key, the listing, the detail view and the list `l5-run` offers
    all name it brief-first, and the listing still says its work is in the
    primary checkout. Reading the brief only from the tree holding the run
    folder finds no key there, and fails every one of these.

  * **one ask.** The fake tracker writes every question it is asked to a file
    of its own, so "asked once" is a count of files, made beside several
    stories rather than one.

  * **the refusals.** Two stories carrying one key, one of them merged, and a
    key no story carries: nothing reaches the run-time approval or the run,
    nothing in any tree or git directory changes, and the refusal names each
    story with its state, where it is and the --story form that reaches it, or
    says that only this clone's stories were searched. An artifact or a
    planning record that cannot be read is named in the refusal, and does not
    stop a single readable match from running.

  * **a tracker that cannot answer.** With none configured, the key is matched
    as typed and nothing is said. With one configured that cannot answer — its
    settings refused, failing, killed at its bound, answering prose, answering
    without a key — the key is matched as typed and the invocation says why,
    differently for each.

  * **--story.** A number and an id name the same story; anything else is
    refused; an id given without --story is a brief key like any other, which
    is shown by a second story recording that id as its key and being the one
    found.

How it is driven. The lookup is called directly where its answer is the
subject. `l5-run` is loaded as a module and its `main` called with the
run-time approval and `run_story` replaced by spies, so which story an
invocation reached is read off the spies and nothing beyond the entry runs.
`l5-status` is run as a subprocess, as a developer runs it; it writes nothing
and starts nothing.

Every repository is built with the status listing's own builders, from
`tests/test_the_status_lists_every_story_in_flight_wherever_its_work_lives.py`,
and every tracker command is a file this module or `tests/test_filed_query.py`
wrote, through `fixture_command`. The labels a story's state is listed under,
the option a story number is given with, the configuration keys and the
fields a story records its brief under are read off the modules that declare
them. The keys, labels and story ids are this module's own inputs.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import conftest

import brief_key
import filed_query
import plan_approval
import run_status
import story_coordinator
import story_ids
import story_lookup
import story_picker
import worktrees

from test_filed_query import (  # noqa: F401 - shared fake commands
    KILL_BOUND_SECONDS,
    exits,
    fixture_command,
    fixture_file,
    prints_prose_beside_the_document,
    sleeps_forever,
)
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401
    METHODS,
    NOW,
    a_planning_tree,
    a_run,
    an_approved_branch,
    config_of,
    finished_and_landed,
    git,
    names,
    only_on_the_remote,
    plan_of,
    record_state,
    repository,
    runs_of,
    snapshot,
    the_tree_of,
)

HARNESS_ROOT = Path(__file__).resolve().parents[1]
L5_RUN = HARNESS_ROOT / "scripts" / "l5-run"
L5_STATUS = HARNESS_ROOT / "scripts" / "l5-status"

#: What the modules say about themselves, so this file names no configuration
#: key, field or option of its own.
COMMAND_KEY = filed_query.COMMAND_KEY
TIMEOUT_KEY = filed_query.TIMEOUT_KEY
FIELD = brief_key.FIELD
LABEL_FIELD = brief_key.LABEL_FIELD
STORY_OPTION = brief_key.STORY_OPTION

#: A key as a developer might type it, the canonical key the fake tracker
#: answers for it, and the label it answers beside that. The typed key is not
#: the canonical one, so a story recording the canonical key can only be found
#: from the typed one through the tracker's answer.
TYPED = "https://tracker.invalid/issues/464"
CANONICAL = "464"
LABEL = "#464"
ANSWER = {"key": CANONICAL, "label": LABEL}

#: The stories the fixtures below make. Inputs, as the status module's are.
STORY = "story-002"
OTHER = "story-003"
THIRD = "story-004"

#: A text the story parser cannot read at all, checked as such below rather
#: than assumed.
UNREADABLE_TEXT = ":::\n"


# --------------------------------------------------------------------------
# A tracker this module wrote
# --------------------------------------------------------------------------


@dataclass
class Tracker:
    """A fake filed-query command, and the directory its questions land in."""

    command: Path
    questions: Path

    def asked(self) -> list[dict]:
        """Every question the command was asked, one file each."""
        return [json.loads(path.read_text(encoding="utf-8"))
                for path in sorted(self.questions.iterdir())]


def a_tracker(tmp_path: Path, answer: dict, *, name: str = "tracker") -> Tracker:
    """A command that keeps each question it reads and answers `answer`.

    Each question goes to a file of its own, named by `mktemp`, so two asks are
    two files whatever order or speed they come in. The answer is written
    beside the script and printed with `cat`, so nothing about it depends on a
    shell's quoting.
    """
    directory = tmp_path / name
    questions = tmp_path / f"{name}-questions"
    questions.mkdir(parents=True)
    body = fixture_file(directory, "answer.json", json.dumps(answer),
                        executable=False)
    command = fixture_command(
        directory, "answers-the-fetch.sh",
        f'cat > "$(mktemp "{questions}/question-XXXXXX")"\n'
        f'cat "{body}"\n')
    return Tracker(command, questions)


def configure(root: Path, **settings: str) -> None:
    """Write `settings` into the target's configuration and commit them.

    Committed on the base before any story is placed, so every branch and tree
    a fixture makes afterwards is cut from a base that already carries them.
    """
    config = root / ".harness" / "config.yaml"
    config.write_text(
        config.read_text(encoding="utf-8")
        + "".join(f"{key}: {value}\n" for key, value in settings.items()),
        encoding="utf-8")
    git(root, "add", "--", str(config.relative_to(root)))
    git(root, "commit", "-q", "-m", "configure the tracker command")


def look_up(key: str, root: Path, tracker: Tracker | None = None,
            **settings: str) -> story_lookup.Lookup:
    """The lookup, under the target's configuration and `settings` beside it."""
    config = dict(config_of(root))
    if tracker is not None:
        config[COMMAND_KEY] = str(tracker.command)
    config.update(settings)
    return story_lookup.look_up(key, HARNESS_ROOT, root, config, now=NOW)


# --------------------------------------------------------------------------
# Every place a story can be known
# --------------------------------------------------------------------------


def story_text(story_id: str, key: str | None = None, label: str = "") -> str:
    """A story artifact, carrying a brief key and label where they are given.

    The two fields are written under the names `brief_key` declares, as the
    lines planning appends, so the story reads back through the run's own
    reading of an artifact.
    """
    text = f"story:\n  id: {story_id}\n"
    if key is not None:
        text += f"{FIELD}: {key}\n"
        if label:
            text += f"{LABEL_FIELD}: {label}\n"
    return text


@dataclass(frozen=True)
class Placed:
    """What a story put somewhere is listed as: its state, read off
    `run_status`, and what names where it is ("" for the base, which has no
    place of its own to name)."""

    state: str
    where: str


def committed_on_the_base(root: Path, tmp_path: Path, story_id: str,
                          key: str | None, label: str = "",
                          text: str | None = None) -> Placed:
    plan = plan_of(root, story_id)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(text if text is not None else story_text(story_id, key, label),
                    encoding="utf-8")
    git(root, "add", "--", str(plan.relative_to(root)))
    git(root, "commit", "-q", "-m", f"carry the plan of {story_id} on the base")
    return Placed(run_status.NO_RECORDED_RUN, "")


def on_a_local_story_branch(root: Path, tmp_path: Path, story_id: str,
                            key: str | None, label: str = "",
                            text: str | None = None) -> Placed:
    branch = an_approved_branch(
        root, story_id,
        text=text if text is not None else story_text(story_id, key, label))
    return Placed(run_status.APPROVED_NOT_RUN, branch)


def on_a_remote_tracking_story_branch(root: Path, tmp_path: Path, story_id: str,
                                      key: str | None, label: str = "",
                                      text: str | None = None) -> Placed:
    branch = an_approved_branch(
        root, story_id,
        text=text if text is not None else story_text(story_id, key, label))
    ref = only_on_the_remote(root, tmp_path, branch)
    return Placed(run_status.APPROVED_NOT_RUN, ref.removeprefix("refs/remotes/"))


def in_a_tree_standing_on_its_branch(root: Path, tmp_path: Path, story_id: str,
                                     key: str | None, label: str = "",
                                     text: str | None = None) -> Placed:
    an_approved_branch(
        root, story_id,
        text=text if text is not None else story_text(story_id, key, label))
    tree = conftest.worktree_a_run_left(root, story_id)
    return Placed(run_status.APPROVED_NOT_RUN, str(tree))


def waiting_in_a_planning_worktree(root: Path, tmp_path: Path, story_id: str,
                                   key: str | None, label: str = "") -> Placed:
    """A plan not yet approved: it carries no key, and its planning record
    names the one it was planned from."""
    tree = a_planning_tree(root, story_id, plan=True, brief_key=key,
                           brief_label=label)
    return Placed(run_status.WAITING_FOR_APPROVAL, str(tree))


def being_planned_in_a_planning_worktree(root: Path, tmp_path: Path, story_id: str,
                                         key: str | None, label: str = "") -> Placed:
    tree = a_planning_tree(root, story_id, brief_key=key, brief_label=label)
    return Placed(run_status.BEING_PLANNED, str(tree))


PLACES = {
    "committed on the base": committed_on_the_base,
    "committed on a local story branch": on_a_local_story_branch,
    "committed on a remote-tracking story branch": on_a_remote_tracking_story_branch,
    "in a tree standing on its branch": in_a_tree_standing_on_its_branch,
    "waiting for approval in a planning worktree": waiting_in_a_planning_worktree,
    "being planned in a planning worktree": being_planned_in_a_planning_worktree,
}


def says_where(line: str, placed: Placed) -> bool:
    """Whether a refusal line names where the story is, a path in either of
    the spellings a temporary directory has."""
    if not placed.where:
        return True
    return placed.where in line or str(Path(placed.where).resolve()) in line


def test_every_place_puts_the_story_where_the_listing_finds_it(repository, tmp_path):
    """The derivation every lookup case below rests on: each builder leaves a
    story the listing knows, under the state the builder says, and in the
    place it says. A builder that left its story nowhere would turn every
    "not found" below into a fact about the fixture."""
    for index, (name, place) in enumerate(PLACES.items()):
        story_id = story_ids.format_story_id(10 + index)
        placed = place(repository, tmp_path, story_id, f"key-{index}")
        rows = [row for row in story_lookup.stories(repository, config_of(repository), NOW)
                if row.story_id == story_id]
        assert len(rows) == 1, (name, rows)
        assert rows[0].state == placed.state, (name, rows[0])
        assert rows[0].brief_key == f"key-{index}", (name, rows[0])


# --------------------------------------------------------------------------
# Found by its canonical key, wherever it is known
# --------------------------------------------------------------------------


@pytest.mark.parametrize("place", list(PLACES))
def test_a_story_is_found_by_the_canonical_key_its_tracker_answers(
        place, repository, tmp_path):
    PLACES[place](repository, tmp_path, STORY, CANONICAL, LABEL)
    tracker = a_tracker(tmp_path, ANSWER)

    found = look_up(TYPED, repository, tracker)

    assert found.story_id == STORY, found
    assert [row.story_id for row in found.found] == [STORY]
    assert found.canonical == CANONICAL
    assert found.unresolved == ""
    asked = tracker.asked()
    assert len(asked) == 1, asked
    assert TYPED in asked[0].values(), asked


@pytest.mark.parametrize("place", list(PLACES))
def test_that_story_is_not_found_by_a_lookup_matching_only_as_typed(
        place, repository, tmp_path):
    """The control for the case above, in the same place: a tracker answering
    no key leaves only the key as typed, which the story did not record, so
    nothing is found — while the key the story did record finds it."""
    PLACES[place](repository, tmp_path, STORY, CANONICAL, LABEL)

    unresolved = look_up(TYPED, repository,
                         a_tracker(tmp_path, {}, name="answers-no-key"))
    assert unresolved.story_id == "", unresolved
    assert unresolved.found == []

    assert look_up(CANONICAL, repository).story_id == STORY


@pytest.mark.parametrize("place", list(PLACES))
def test_a_story_recording_the_key_as_typed_is_found_too(place, repository, tmp_path):
    """A story planned before the tracker answered a canonical key recorded
    the key as it was typed; it is still found from that key, beside the
    canonical one the tracker now answers."""
    PLACES[place](repository, tmp_path, STORY, TYPED)

    found = look_up(TYPED, repository, a_tracker(tmp_path, ANSWER))

    assert found.story_id == STORY, found


def test_the_tracker_is_asked_once_however_many_stories_there_are(repository, tmp_path):
    for index, place in enumerate(PLACES.values()):
        place(repository, tmp_path, story_ids.format_story_id(20 + index),
              f"another-key-{index}")
    on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL, LABEL)
    tracker = a_tracker(tmp_path, ANSWER)

    found = look_up(TYPED, repository, tracker)

    assert found.story_id == STORY
    assert len(tracker.asked()) == 1, tracker.asked()


# --------------------------------------------------------------------------
# Through the scripts
# --------------------------------------------------------------------------


@dataclass
class Started:
    """What an `l5-run` invocation reached: the run-time approval and the run."""

    approvals: list[str] = field(default_factory=list)
    runs: list[dict] = field(default_factory=list)

    @property
    def stories(self) -> list[str]:
        return [run["story_id"] for run in self.runs]


def l5_run(monkeypatch, root: Path, *argv: str) -> tuple[int, Started]:
    """`l5-run`'s entry, invoked from `root` with `argv`, stopped at the run.

    The run-time approval lets the run go on and the run records the story it
    was handed, so what an invocation reached is read off `Started` and nothing
    beyond the entry is executed.
    """
    script = conftest.load_script("l5-run", name="l5_run_found_by_its_brief")
    started = Started()

    def approval(story_id, harness_root, invoked_root, base=None, stream=None):
        started.approvals.append(story_id)
        return plan_approval.Outcome(True)

    def run_story(story_id, harness_root, target_root, runner=None,
                  start_stage=None, base=None):
        started.runs.append({"story_id": story_id, "start_stage": start_stage,
                             "base": base})
        return 0

    monkeypatch.setattr(script.plan_approval, "approve_waiting_plan", approval)
    monkeypatch.setattr(script.story_coordinator, "run_story", run_story)
    monkeypatch.setattr(sys, "argv", [L5_RUN.name, *argv])
    monkeypatch.chdir(root)
    return script.main(), started


def l5_status(root: Path, *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(L5_STATUS), *argv], cwd=root,
                          capture_output=True, text=True)


def test_l5_run_given_a_brief_key_starts_the_story_planned_from_it(
        repository, tmp_path, monkeypatch):
    tracker = a_tracker(tmp_path, ANSWER)
    configure(repository, **{COMMAND_KEY: str(tracker.command)})
    on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL, LABEL)
    on_a_local_story_branch(repository, tmp_path, OTHER, "a-key-nobody-typed")

    status, started = l5_run(monkeypatch, repository, TYPED)

    assert status == 0
    assert started.approvals == [STORY]
    assert started.stories == [STORY]
    assert len(tracker.asked()) == 1, tracker.asked()


def test_stage_and_base_apply_to_the_story_a_brief_key_found(
        repository, tmp_path, monkeypatch):
    on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL, LABEL)

    status, started = l5_run(monkeypatch, repository, CANONICAL,
                             "--stage", "a-stage-named-here",
                             "--base", "a-base-named-here")

    assert status == 0
    assert started.runs == [{"story_id": STORY,
                             "start_stage": "a-stage-named-here",
                             "base": "a-base-named-here"}]


def a_story_with_a_run(root: Path, story_id: str, key: str | None,
                       label: str = "", **state) -> Path:
    """A run of `story_id` in its own tree, that tree holding its artifact; the
    run directory is returned. `state` is what the run records, as the status
    module's `a_run` takes it."""
    run_dir = a_run(root, story_id, **state)
    artifact = plan_of(the_tree_of(root, story_id), story_id)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(story_text(story_id, key, label), encoding="utf-8")
    return run_dir


def names_the_folder(text: str, run_dir: Path) -> bool:
    return str(run_dir) in text or str(run_dir.resolve()) in text


def test_l5_status_given_a_brief_key_shows_the_run_of_the_story_planned_from_it(
        repository, tmp_path):
    tracker = a_tracker(tmp_path, ANSWER)
    configure(repository, **{COMMAND_KEY: str(tracker.command)})
    run_dir = a_story_with_a_run(repository, STORY, CANONICAL, LABEL)
    other_dir = a_story_with_a_run(repository, OTHER, "a-key-nobody-typed")

    shown = l5_status(repository, TYPED)

    assert shown.returncode == 0, shown.stderr
    assert names_the_folder(shown.stdout, run_dir), shown.stdout
    assert not names_the_folder(shown.stdout, other_dir), shown.stdout
    assert len(tracker.asked()) == 1, tracker.asked()


# --------------------------------------------------------------------------
# A run folder in a tree that does not stand on the story's branch
# --------------------------------------------------------------------------


def the_branch_alone(root: Path, tmp_path: Path, story_id: str, text: str) -> None:
    an_approved_branch(root, story_id, text=text)


def the_branch_only_on_its_remote(root: Path, tmp_path: Path, story_id: str,
                                  text: str) -> None:
    only_on_the_remote(root, tmp_path, an_approved_branch(root, story_id, text=text))


def the_branch_under_another_tree(root: Path, tmp_path: Path, story_id: str,
                                  text: str) -> None:
    an_approved_branch(root, story_id, text=text)
    conftest.worktree_a_run_left(root, story_id)


#: Where the story's branch is while its run folder sits in the primary
#: checkout. In each the artifact is committed on the branch and nowhere else.
BRANCHES_BESIDE_THE_RUN_FOLDER = {
    "a local story branch no tree stands on": the_branch_alone,
    "a story branch only on its remote-tracking ref": the_branch_only_on_its_remote,
    "a story branch another tree stands on": the_branch_under_another_tree,
}


def a_run_folder_off_its_branch(place: str, root: Path, tmp_path: Path,
                                story_id: str, key: str, label: str) -> Path:
    """A story whose run folder is in the primary checkout, standing on the
    base, and whose artifact is committed only on its branch: what a run
    started in the primary checkout on the story's branch leaves once the
    checkout moves back. The run records a status `l5-run` continues, read off
    the coordinator's declaration, so the list offers the story too. The run
    directory is returned."""
    BRANCHES_BESIDE_THE_RUN_FOLDER[place](root, tmp_path, story_id,
                                          story_text(story_id, key, label))
    run_dir = record_state(runs_of(root, config_of(root)) / story_id, root, story_id,
                           status=story_coordinator.CONTINUED_RUN_STATUSES[0])
    # What makes this case: the tree holding the run folder holds no artifact.
    assert not plan_of(root, story_id).exists()
    return run_dir


def row_named(listing: str, name: str) -> list[str]:
    """The one row of a listing whose first cell is `name`, as its cells."""
    rows = [cells for cells in (re.split(r"\s{2,}", line.strip())
                                for line in listing.splitlines())
            if cells[0] == name]
    assert len(rows) == 1, (name, listing)
    return rows[0]


@pytest.mark.parametrize("place", list(BRANCHES_BESIDE_THE_RUN_FOLDER))
def test_a_story_whose_run_folder_is_off_its_branch_is_found_by_its_brief(
        place, repository, tmp_path, monkeypatch):
    a_run_folder_off_its_branch(place, repository, tmp_path, STORY, CANONICAL, LABEL)

    found = look_up(TYPED, repository, a_tracker(tmp_path, ANSWER))

    assert found.story_id == STORY, found
    [row] = found.found
    assert Path(row.where).resolve() == repository.resolve(), row

    status, started = l5_run(monkeypatch, repository, CANONICAL)
    assert status == 0
    assert started.stories == [STORY]


@pytest.mark.parametrize("place", list(BRANCHES_BESIDE_THE_RUN_FOLDER))
def test_that_story_is_named_brief_first_where_it_is_shown_and_listed_where_its_folder_is(
        place, repository, tmp_path):
    a_run_folder_off_its_branch(place, repository, tmp_path, STORY, CANONICAL, LABEL)
    name = f"{LABEL} ({STORY})"

    listed = l5_status(repository)
    shown = l5_status(repository, STORY_OPTION, STORY)
    offered = story_picker.offered(repository, config_of(repository), NOW)

    assert listed.returncode == 0, listed.stderr
    assert names(row_named(listed.stdout, name), repository), listed.stdout
    assert shown.returncode == 0, shown.stderr
    assert name in shown.stdout, shown.stdout
    assert [one.story_id for one in offered] == [STORY]
    assert any(name in line for line in story_picker.lines(offered, 0)), offered


# --------------------------------------------------------------------------
# None found, or more than one: refused, naming each
# --------------------------------------------------------------------------


def merged_on_the_base(root: Path, tmp_path: Path, story_id: str, key: str,
                       label: str = "") -> Placed:
    """A story whose plan is committed on the base and whose finished work the
    base has taken, by the first of the shared merge methods."""
    committed_on_the_base(root, tmp_path, story_id, key, label)
    finished_and_landed(root, story_id, METHODS[0])
    return Placed(run_status.MERGED, "")


def every_tree(root: Path) -> tuple[Path, ...]:
    """The repository and every tree beside it a fixture made, git directories
    included, as the status module's snapshot reads them."""
    trees = worktrees.worktree_root(root, config_of(root))
    return (root, trees) if trees.exists() else (root,)


def refusal_line(err: str, story_id: str, key: str, label: str = "") -> str:
    """The one line of a refusal naming a story, found by the name a person is
    shown for it, worked out here for the input this module gave."""
    name = f"{label or key} ({story_id})"
    lines = [line for line in err.splitlines() if name in line]
    assert len(lines) == 1, (name, err)
    return lines[0]


def test_two_stories_planned_from_one_brief_are_refused_naming_each_and_nothing_runs(
        repository, tmp_path, monkeypatch, capsys):
    tracker = a_tracker(tmp_path, ANSWER)
    configure(repository, **{COMMAND_KEY: str(tracker.command)})
    stories = {
        STORY: on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL, LABEL),
        OTHER: merged_on_the_base(repository, tmp_path, OTHER, CANONICAL, LABEL),
        THIRD: in_a_tree_standing_on_its_branch(repository, tmp_path, THIRD,
                                                CANONICAL, LABEL),
    }
    before = snapshot(*every_tree(repository))
    capsys.readouterr()

    status, started = l5_run(monkeypatch, repository, TYPED)

    err = capsys.readouterr().err
    assert status != 0
    assert started.approvals == [] and started.runs == []
    assert snapshot(*every_tree(repository)) == before
    for story_id, placed in stories.items():
        line = refusal_line(err, story_id, CANONICAL, LABEL)
        assert placed.state in line, line
        assert says_where(line, placed), (placed, line)
        assert f"{STORY_OPTION} {story_id}" in line, line


def test_the_same_refusal_reaches_l5_status_which_shows_nothing(repository, tmp_path):
    tracker = a_tracker(tmp_path, ANSWER)
    configure(repository, **{COMMAND_KEY: str(tracker.command)})
    a_story_with_a_run(repository, STORY, CANONICAL, LABEL)
    on_a_local_story_branch(repository, tmp_path, OTHER, CANONICAL, LABEL)

    shown = l5_status(repository, TYPED)

    assert shown.returncode != 0
    assert shown.stdout == ""
    for story_id in (STORY, OTHER):
        assert f"{STORY_OPTION} {story_id}" in refusal_line(
            shown.stderr, story_id, CANONICAL, LABEL)


#: What a refusal finding no story has to say, in words: that the search was
#: of the stories this clone knows and no others.
ONLY_THIS_CLONE = re.compile(
    r"(?i)only (?:the )?stories (?:that )?this clone knows")


def test_a_key_no_story_recorded_is_refused_saying_only_this_clones_stories_were_searched(
        repository, tmp_path, monkeypatch, capsys):
    """Its control is the found case above, where the same entry reaches the
    approval and the run."""
    configure(repository, **{COMMAND_KEY: str(a_tracker(tmp_path, ANSWER).command)})
    on_a_local_story_branch(repository, tmp_path, STORY, "a-key-nobody-typed")
    before = snapshot(*every_tree(repository))
    capsys.readouterr()

    status, started = l5_run(monkeypatch, repository, TYPED)

    err = capsys.readouterr().err
    assert status != 0
    assert started.approvals == [] and started.runs == []
    assert snapshot(*every_tree(repository)) == before
    assert ONLY_THIS_CLONE.search(err), err
    assert STORY_OPTION in err, err


UNREADABLE_PLACES = {
    "committed on the base": committed_on_the_base,
    "committed on a local story branch": on_a_local_story_branch,
    "in a tree standing on its branch": in_a_tree_standing_on_its_branch,
}


def test_the_unreadable_text_is_one_the_story_reader_cannot_read():
    """What every unreadable case rests on."""
    assert story_coordinator.read_story(UNREADABLE_TEXT).parsed is None
    assert story_coordinator.read_story(story_text(STORY, CANONICAL)).parsed is not None


@pytest.mark.parametrize("place", list(UNREADABLE_PLACES))
def test_an_artifact_that_could_not_be_read_is_named_in_the_refusal(
        place, repository, tmp_path, monkeypatch, capsys):
    configure(repository, **{COMMAND_KEY: str(a_tracker(tmp_path, ANSWER).command)})
    UNREADABLE_PLACES[place](repository, tmp_path, OTHER, None,
                             text=UNREADABLE_TEXT)
    capsys.readouterr()

    status, started = l5_run(monkeypatch, repository, TYPED)

    err = capsys.readouterr().err
    assert status != 0
    assert started.runs == []
    named = plan_of(repository, OTHER).name
    assert any(named in line for line in err.splitlines()), err


def test_a_planning_record_that_could_not_be_read_is_named_in_the_refusal(
        repository, tmp_path, monkeypatch, capsys):
    configure(repository, **{COMMAND_KEY: str(a_tracker(tmp_path, ANSWER).command)})
    tree = a_planning_tree(repository, OTHER, plan=True)
    record = Path(git(tree, "rev-parse", "--git-path",
                      plan_approval.PLANNING_RECORD).strip())
    record = record if record.is_absolute() else tree / record
    record.write_text("this is not a planning record\n", encoding="utf-8")
    assert plan_approval.read_planning_record(tree).problems
    capsys.readouterr()

    status, started = l5_run(monkeypatch, repository, TYPED)

    err = capsys.readouterr().err
    assert status != 0
    assert started.runs == []
    assert any(record.name in line for line in err.splitlines()), err


@pytest.mark.parametrize("place", list(UNREADABLE_PLACES))
def test_a_single_readable_match_still_runs_beside_an_unreadable_artifact(
        place, repository, tmp_path, monkeypatch):
    configure(repository, **{COMMAND_KEY: str(a_tracker(tmp_path, ANSWER).command)})
    on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL, LABEL)
    UNREADABLE_PLACES[place](repository, tmp_path, OTHER, None,
                             text=UNREADABLE_TEXT)

    status, started = l5_run(monkeypatch, repository, TYPED)

    assert status == 0
    assert started.stories == [STORY]


# --------------------------------------------------------------------------
# A tracker that cannot answer
# --------------------------------------------------------------------------


def test_with_no_command_configured_the_key_is_matched_as_typed_and_nothing_is_said(
        repository, tmp_path, monkeypatch, capsys):
    """Its control is the case below, where a configured command that cannot
    answer is said on the same stream."""
    on_a_local_story_branch(repository, tmp_path, STORY, TYPED)
    assert COMMAND_KEY not in config_of(repository)
    capsys.readouterr()

    status, started = l5_run(monkeypatch, repository, TYPED)

    said = capsys.readouterr()
    assert status == 0
    assert started.stories == [STORY]
    assert said.err == ""


def ways_of_not_answering(tmp_path: Path) -> dict[str, dict[str, str]]:
    """The configuration of a command that cannot answer, one per way.

    Every command is one this module or `tests/test_filed_query.py` wrote. The
    command killed at its bound is asked to sleep far past it; the bound is
    the shortest the filed-query module's own kill cases use.
    """
    return {
        "its settings were refused": {
            COMMAND_KEY: str(a_tracker(tmp_path, ANSWER, name="refused").command),
            TIMEOUT_KEY: "0"},
        "it failed": {
            COMMAND_KEY: str(exits(tmp_path / "fails", 3,
                                   "the tracker could not be reached"))},
        "it ran past its bound": {
            COMMAND_KEY: str(sleeps_forever(tmp_path / "sleeps")),
            TIMEOUT_KEY: str(KILL_BOUND_SECONDS)},
        "it answered unreadably": {
            COMMAND_KEY: str(prints_prose_beside_the_document(tmp_path / "noisy"))},
        "it answered without a key": {
            COMMAND_KEY: str(a_tracker(tmp_path, {"label": LABEL},
                                       name="keyless").command)},
    }


def test_a_command_that_cannot_answer_matches_the_key_as_typed_and_says_why(
        repository, tmp_path, monkeypatch, capsys):
    """Each way on its own, on one repository: the story recording the key as
    typed is run every time, and every invocation says why the key could not
    be resolved — differently for each way, so what is said is the reason and
    not one fixed sentence."""
    on_a_local_story_branch(repository, tmp_path, STORY, TYPED)
    config = repository / ".harness" / "config.yaml"
    as_committed = config.read_text(encoding="utf-8")
    said: dict[str, str] = {}
    for way, settings in ways_of_not_answering(tmp_path).items():
        config.write_text(as_committed + "".join(
            f"{key}: {value}\n" for key, value in settings.items()),
            encoding="utf-8")
        capsys.readouterr()

        status, started = l5_run(monkeypatch, repository, TYPED)

        err = capsys.readouterr().err
        assert status == 0, (way, err)
        assert started.stories == [STORY], way
        assert TYPED in err, (way, err)
        said[way] = err
    assert "the tracker could not be reached" in said["it failed"]
    assert TIMEOUT_KEY in said["its settings were refused"]
    assert len(set(said.values())) == len(said), said


def test_the_lookup_records_why_for_each_way_and_nothing_where_none_is_configured(
        repository, tmp_path):
    on_a_local_story_branch(repository, tmp_path, STORY, TYPED)
    reasons = {}
    for way, settings in ways_of_not_answering(tmp_path).items():
        found = look_up(TYPED, repository, **settings)
        assert found.story_id == STORY, way
        assert found.unresolved, way
        reasons[way] = found.unresolved
    assert len(set(reasons.values())) == len(reasons), reasons

    unconfigured = look_up(TYPED, repository)
    assert unconfigured.story_id == STORY
    assert unconfigured.unresolved == ""


# --------------------------------------------------------------------------
# --story
# --------------------------------------------------------------------------


#: A story number, and the id the reservation writes for it.
NUMBER = 7
NUMBERED = story_ids.format_story_id(NUMBER)


def test_story_takes_a_number_or_an_id_and_reaches_the_same_story(
        repository, monkeypatch):
    by_number = l5_run(monkeypatch, repository, STORY_OPTION, str(NUMBER))
    by_id = l5_run(monkeypatch, repository, STORY_OPTION, NUMBERED)

    assert by_number[0] == by_id[0] == 0
    assert by_number[1].stories == by_id[1].stories == [NUMBERED]
    assert by_number[1].approvals == by_id[1].approvals == [NUMBERED]


def test_l5_status_story_takes_a_number_or_an_id_and_shows_the_same_run(repository):
    run_dir = a_story_with_a_run(repository, NUMBERED, CANONICAL)

    by_number = l5_status(repository, STORY_OPTION, str(NUMBER))
    by_id = l5_status(repository, STORY_OPTION, NUMBERED)

    for shown in (by_number, by_id):
        assert shown.returncode == 0, shown.stderr
        assert names_the_folder(shown.stdout, run_dir), shown.stdout


#: Values that are neither a story number nor a story id.
NEITHER = ("seven", "story-", "story-seven", f"{NUMBER}a", f"{NUMBERED}-and-more")


@pytest.mark.parametrize("value", NEITHER)
def test_a_story_value_that_is_neither_a_number_nor_an_id_is_refused(
        value, repository, monkeypatch):
    status, started = l5_run(monkeypatch, repository, STORY_OPTION, value)

    assert status != 0
    assert started.approvals == [] and started.runs == []
    shown = l5_status(repository, STORY_OPTION, value)
    assert shown.returncode != 0
    assert shown.stdout == ""


def test_a_story_id_given_without_story_is_looked_up_as_a_brief_key(
        repository, tmp_path, monkeypatch):
    """The id of one story, typed alone, finds the story that recorded that id
    as its brief key — not the story the id names, which `--story` reaches."""
    on_a_local_story_branch(repository, tmp_path, STORY, None)
    on_a_local_story_branch(repository, tmp_path, OTHER, STORY)

    status, started = l5_run(monkeypatch, repository, STORY)
    assert status == 0
    assert started.stories == [OTHER]

    status, started = l5_run(monkeypatch, repository, STORY_OPTION, STORY)
    assert status == 0
    assert started.stories == [STORY]


def test_a_story_id_no_story_recorded_as_its_key_is_refused_rather_than_run(
        repository, tmp_path, monkeypatch):
    on_a_local_story_branch(repository, tmp_path, STORY, None)

    status, started = l5_run(monkeypatch, repository, STORY)

    assert status != 0
    assert started.runs == []


def test_a_brief_key_and_story_together_are_refused(repository, tmp_path, monkeypatch):
    on_a_local_story_branch(repository, tmp_path, STORY, CANONICAL)

    status, started = l5_run(monkeypatch, repository, CANONICAL, STORY_OPTION, STORY)

    assert status != 0
    assert started.approvals == [] and started.runs == []


@pytest.mark.parametrize("argv", [
    ("-d", CANONICAL),
    ("-d", STORY_OPTION, STORY),
    ("--details", STORY_OPTION, STORY),
    (CANONICAL, STORY_OPTION, STORY),
])
def test_l5_status_refuses_details_with_a_story_and_a_key_with_story(argv, repository):
    """Its control is `-d` alone, which lists."""
    a_story_with_a_run(repository, STORY, CANONICAL)

    refused = l5_status(repository, *argv)

    assert refused.returncode != 0
    assert refused.stdout == ""
    assert l5_status(repository, "-d").returncode == 0
