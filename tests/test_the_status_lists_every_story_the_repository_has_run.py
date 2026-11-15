"""Independent validation for story-229: with -d, l5-status lists every story
the repository knows, and which stories a ref has finished is answered in one
pass that agrees with `completion_commits`.

The details listing reads three places beside the stories in flight: the plans
committed in the primary working tree's stories directory, the stories the
committed execution log there records, and the stories whose finishing commit
the base carries. The fixtures put something different in each — a plan with
no record, a story recorded twice with its later record written first, a
merged story whose record says it escalated, a squashed story nothing else
mentions, a story recorded and never planned here, and a story in flight that
is also planned and recorded — and read the listing from a worktree whose own
HEAD carries none of the plans, so what is listed can only have come from the
primary tree. Records are projected by the coordinator's own
`history_record` and placed where its writers place them, through
`harness_config.history_segment`.

The one-pass answer is held to `completion_commits` as an equality over every
candidate with the shape of a story id, in a constructed history that carries
every shape the recognition has to tell apart, and over real merges, squashes
and rebases of the shared branch shapes. It names story ids alone: a text of
any other shape is never named, even where `completion_commits`, asked about
that text, would find a commit, and the constructed history carries one such
text as the control for that absence.
`completion_commits` itself is held to the function as it stood when this story
started, carried as a committed fixture and loaded into a copy of today's
coordinator, so the comparison is between two implementations of one question.

No state label is written here: merged and no recorded run are read off
`run_status`, and a recorded story's state is the status its record carries.
"""
import json
import re
from pathlib import Path

import pytest

import conftest

import harness_config
import run_status
import story_coordinator
import story_ids

from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (
    MOVED_CONFIG, NOW, STORY, a_run, build_repository, config_of,
    finished_and_landed, git, listing_from, repository, row, spawned, table,
    the_tree_of)
from test_the_status_says_how_long_each_story_has_been_where_it_is import (
    CHANGES, DAY, HOUR, stamp)

COORDINATOR_PATH = Path(story_coordinator.__file__).resolve()

def declared_log() -> tuple[str, dict]:
    """The execution log's name and the shape of a record in it, located
    through the declaration rather than by filename."""
    declarations = story_coordinator.history_log_declarations()
    log = story_coordinator.execution_log_name(declarations)
    assert log is not None
    return log, declarations[log]


#: The integer field of an execution-log record, which is the retry count the
#: details listing shows; located in the declaration by its type rather than
#: spelled here.
RETRY_FIELD = next(name for name, field in declared_log()[1]["properties"].items()
                   if field.get("type") == "integer")


def a_record(root: Path, story_id: str, kind: str, when: float, retries: int) -> dict:
    """One line of the execution log, as the coordinator projects it, appended
    to the file its writers append that story's records to."""
    log, declaration = declared_log()
    entry = {story_coordinator.HISTORY_EVENT_PROPERTY: kind, "timestamp": stamp(when)}
    record = story_coordinator.history_record(entry, [], story_id, declaration)
    assert record is not None, kind
    record[RETRY_FIELD] = retries
    segment = harness_config.history_segment(
        harness_config.history_dir(root, config_of(root)), story_id)
    segment.mkdir(parents=True, exist_ok=True)
    with open(segment / log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    return record


def status_of(record: dict) -> str:
    """The status a record carries: the value of the field the execution log's
    declaration admits a finished run's status in."""
    return record[next(name for name, field in declared_log()[1]["properties"].items()
                       if story_coordinator.COMPLETED_EXECUTION_STATUS
                       in field.get("enum", []))]


def a_committed_plan(root: Path, story_id: str) -> Path:
    plan = root / config_of(root)["stories_dir"] / f"{story_id}.yaml"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(f"story:\n  id: {story_id}\n", encoding="utf-8")
    return plan


def known(cells: list[str]) -> set[str]:
    """What a row says, without the cells that say nothing."""
    return set(cells) - {run_status.NO_FIGURE}


# --------------------------------------------------------------------------
# Every story the repository knows, once each
# --------------------------------------------------------------------------


PLANNED_ONLY = "story-020"
RECORDED_TWICE = "story-021"
MERGED_AND_RECORDED = "story-022"
SQUASHED_ONLY = "story-023"
RECORDED_ONLY = "story-024"


def a_repository_that_knows_every_kind_of_story(root: Path) -> dict:
    """The fixture the module describes; the records it wrote are returned by
    story, the later-written first."""
    a_run(root, STORY)
    finished_and_landed(root, MERGED_AND_RECORDED, conftest.merge_commit)
    finished_and_landed(root, SQUASHED_ONLY, conftest.squash_merge)
    for story_id in (PLANNED_ONLY, RECORDED_TWICE, MERGED_AND_RECORDED, STORY):
        a_committed_plan(root, story_id)
    later = a_record(root, RECORDED_TWICE, CHANGES[-1], NOW - HOUR, 4)
    earlier = a_record(root, RECORDED_TWICE, CHANGES[0], NOW - DAY, 1)
    records = {
        RECORDED_TWICE: [later, earlier],
        MERGED_AND_RECORDED: [a_record(root, MERGED_AND_RECORDED, CHANGES[0],
                                       NOW - DAY, 2)],
        RECORDED_ONLY: [a_record(root, RECORDED_ONLY, CHANGES[-1], NOW - DAY, 0)],
        STORY: [a_record(root, STORY, CHANGES[0], NOW - DAY, 5)],
    }
    conftest.commit_setup(root, "the plans and the history this repository holds")
    return records


def test_details_lists_every_story_the_repository_knows_once_each(repository):
    """Each story once, whichever of the places it appears in; each with what
    is known of it, by the rule that decides it:

      * the base carries its finishing commit — merged, whatever its record
        says, with its latest record's retry count where it has a record;
      * otherwise its latest record by timestamp — that record's status and
        retry count, though the earlier record was written after it;
      * otherwise no recorded run;

    and the story in flight is its live row, not a second one. The listing is
    asked from the in-flight story's own worktree, whose HEAD carries none of
    the plans.
    """
    records = a_repository_that_knows_every_kind_of_story(repository)
    later = records[RECORDED_TWICE][0]
    assert status_of(later) != status_of(records[RECORDED_TWICE][1])
    worktree = the_tree_of(repository, STORY)
    plans = config_of(repository)["stories_dir"]
    assert git(worktree, "ls-tree", "-r", "--name-only", "HEAD", "--", plans) == ""

    listing = listing_from(worktree, details=True)
    rows = table(listing)

    for story_id in (STORY, PLANNED_ONLY, RECORDED_TWICE, MERGED_AND_RECORDED,
                     SQUASHED_ONLY, RECORDED_ONLY):
        assert len(rows.get(story_id, [])) == 1, (story_id, listing)
    assert known(row(listing, PLANNED_ONLY)) == {PLANNED_ONLY, run_status.NO_RECORDED_RUN}
    assert known(row(listing, RECORDED_TWICE)) == {
        RECORDED_TWICE, status_of(later), str(later[RETRY_FIELD])}
    assert known(row(listing, MERGED_AND_RECORDED)) == {
        MERGED_AND_RECORDED, run_status.MERGED,
        str(records[MERGED_AND_RECORDED][0][RETRY_FIELD])}
    assert known(row(listing, SQUASHED_ONLY)) == {SQUASHED_ONLY, run_status.MERGED}
    assert known(row(listing, RECORDED_ONLY)) == {
        RECORDED_ONLY, status_of(records[RECORDED_ONLY][0]),
        str(records[RECORDED_ONLY][0][RETRY_FIELD])}
    assert status_of(records[STORY][0]) not in row(listing, STORY)


def test_without_details_none_of_the_stories_not_in_flight_are_listed(repository):
    """The control for the listing above: the same repository without -d lists
    the story in flight and none of the others."""
    a_repository_that_knows_every_kind_of_story(repository)

    rows = table(listing_from(the_tree_of(repository, STORY)))

    assert set(rows) == {STORY}


def lines_naming(listing: str, path: Path) -> list[str]:
    return [line for line in listing.splitlines()
            if str(path) in line or str(path.resolve()) in line]


def test_a_history_that_cannot_be_read_is_reported_and_everything_else_is_printed(
        repository, capsys):
    """A line of the log that is not JSON. The listing names the history it
    could not read and still prints the plan and the merged story, and still
    exits zero. The control is the same repository before the line was
    spoiled, where no line names the history."""
    a_repository_that_knows_every_kind_of_story(repository)
    history = harness_config.history_dir(repository, config_of(repository))
    assert lines_naming(listing_from(repository, details=True), history) == []

    log, _ = declared_log()
    spoiled = harness_config.history_segment(history, RECORDED_ONLY) / log
    with open(spoiled, "a", encoding="utf-8") as handle:
        handle.write("{this is not json\n")

    assert run_status.main(repository, details=True) == 0
    listing = capsys.readouterr().out

    assert lines_naming(listing, history), listing
    assert known(row(listing, PLANNED_ONLY)) == {PLANNED_ONLY, run_status.NO_RECORDED_RUN}
    assert run_status.MERGED in row(listing, SQUASHED_ONLY)
    assert run_status.MERGED in row(listing, MERGED_AND_RECORDED)


def test_details_read_every_place_from_the_targets_configuration(
        tmp_path, configured_workflow):
    """Plans, history and base all moved off their defaults, and each is still
    where the details find what they list."""
    root = build_repository(tmp_path, configured_workflow, name="moved",
                            config_text=MOVED_CONFIG.format(
                                workflow=configured_workflow))
    git(root, "branch", "-M", config_of(root)["base_branch"])
    finished_and_landed(root, SQUASHED_ONLY, conftest.squash_merge)
    a_committed_plan(root, PLANNED_ONLY)
    record = a_record(root, RECORDED_ONLY, CHANGES[-1], NOW - DAY, 3)
    conftest.commit_setup(root)

    listing = listing_from(root, details=True)

    assert known(row(listing, PLANNED_ONLY)) == {PLANNED_ONLY, run_status.NO_RECORDED_RUN}
    assert known(row(listing, RECORDED_ONLY)) == {
        RECORDED_ONLY, status_of(record), str(record[RETRY_FIELD])}
    assert known(row(listing, SQUASHED_ONLY)) == {SQUASHED_ONLY, run_status.MERGED}


def git_logs(seen: list[list[str]]) -> int:
    return sum(1 for argv in seen if "log" in argv)


def test_the_stories_the_base_has_finished_cost_the_same_however_many_are_planned(
        repository, spawned):
    """One pass over the base, not one per committed plan: the details listing
    reads the base's history as many times with eight more plans committed as
    with none, and the control is that the recorder does see it read it."""
    finished_and_landed(repository, SQUASHED_ONLY, conftest.squash_merge)
    spawned.clear()
    listing_from(repository, details=True)
    few = git_logs(spawned)

    for number in range(30, 38):
        a_committed_plan(repository, f"story-{number:03d}")
    conftest.commit_setup(repository)
    spawned.clear()
    listing_from(repository, details=True)

    assert few > 0, "the recorder saw no read of the base's history"
    assert git_logs(spawned) == few


# --------------------------------------------------------------------------
# The one-pass answer agrees with completion_commits
# --------------------------------------------------------------------------


TITLE = conftest.CONSTRUCTED_STORY_TITLE
MARKER = story_coordinator.COMPLETION_COMMIT_MARKER

#: A body line's text before ": " that is not a story id, in a commit that
#: also carries a completion subject and the marker: `completion_commits`,
#: asked about it, finds that commit, and the one-pass answer names no such
#: text.
NOT_A_STORY = "Note"


def completion(story_id: str, *, amended: bool = False) -> str:
    return story_coordinator.completion_commit_message(
        story_coordinator.RunState(story_id=story_id, branch=f"story/{story_id}"),
        TITLE, amended=amended)


def escalation(story_id: str) -> str:
    return story_coordinator.escalation_commit_message(
        story_coordinator.RunState(story_id=story_id, branch=f"story/{story_id}",
                                   current_stage="verifier"), "it stopped here")


def subject(story_id: str) -> str:
    return story_coordinator.completion_commit_subject(story_id, TITLE)


#: Every message shape the recognition has to tell apart, oldest first.
MESSAGES = [
    completion("story-030"),
    escalation("story-031"),
    subject("story-032"),
    f"Housekeeping\n\n{MARKER}",
    f"Mentions story-033 in passing\n\nThis talks about {subject('story-033')}\n\n"
    f"{MARKER}",
    "Land two stories (#9)\n\n"
    + "\n\n".join(f"{bullet}{completion(story_id)}".replace("\n", "\n  ")
                  for bullet, story_id in zip(story_coordinator.MERGE_BULLETS,
                                              ("story-034", "story-035"))),
    completion("story-036", amended=True),
    completion("story-1"),
    completion("story-10"),
    f"{subject('story-038')}\n\n{NOT_A_STORY}: the body has a line of the same shape"
    f"\n\n{MARKER}",
    f"{story_coordinator.completion_commit_subject('story-039', '')}\n\n{MARKER}",
    completion("story-030"),
]


@pytest.fixture
def every_shape(tmp_path: Path) -> Path:
    """A repository whose history is `MESSAGES`, one commit each."""
    root = Path(tmp_path) / "every-shape"
    conftest.build_history(root, [
        {"write": {"work.txt": f"commit {index}\n"}, "message": message}
        for index, message in enumerate(MESSAGES)])
    return root


def candidates(root: Path, refs: list[str]) -> set[str]:
    """Every name worth asking about: whatever the one-pass answer named on
    any ref, every story id any message mentions, the text before every ": "
    in every message, and an id no message mentions."""
    found = {"story-999"}
    for ref in refs:
        found |= set(story_coordinator.finished_stories(root, ref))
    for message in MESSAGES:
        found |= set(re.findall(r"story-\d+", message))
        for line in message.splitlines():
            text = line.strip()
            for bullet in story_coordinator.MERGE_BULLETS:
                text = text.removeprefix(bullet)
            if ": " in text:
                found.add(text.split(": ", 1)[0])
    return found


def assert_agree(root: Path, ref: str, names: set[str]) -> None:
    named = story_coordinator.finished_stories(root, ref)
    for name in sorted(names):
        commits = story_coordinator.completion_commits(root, ref, name)
        assert (name in named) == bool(commits), (ref, name, commits)
        if commits:
            assert named[name] == commits, (ref, name)


def story_shaped(names: set[str]) -> tuple[set[str], set[str]]:
    """`names` split into those whose whole text has the shape story ids are
    read with, as `story_ids` declares it, and every other."""
    stories = {name for name in names if story_ids.STORY_NUMBER.fullmatch(name)}
    return stories, names - stories


def test_the_one_pass_answer_names_exactly_the_stories_completion_commits_finds(
        every_shape):
    """For every ref asked — the tip, a commit partway down, and a ref that
    does not resolve — and every candidate with the shape of a story id, a
    story is in the one-pass answer exactly when `completion_commits` finds a
    finishing commit for it, and with the same lines in the same order; and no
    candidate of any other shape is named at all. The history carries shapes
    on both sides of the recognition, and both sides are reached: some stories
    are found and some are not.

    The absence has its control beside it: a candidate outside the story-id
    shape for which `completion_commits` does find a commit on the tip,
    `NOT_A_STORY`. So an answer naming every text the recognition would accept
    is caught here, rather than the absence holding only because no such text
    was there to name."""
    refs = ["HEAD", "HEAD~6", "refs/heads/no-such-ref"]
    stories, others = story_shaped(candidates(every_shape, refs))
    assert stories and others, (stories, others)

    for ref in refs:
        assert_agree(every_shape, ref, stories)
        named = story_coordinator.finished_stories(every_shape, ref)
        assert not others & set(named), (ref, others & set(named))

    assert NOT_A_STORY in others
    assert story_coordinator.completion_commits(every_shape, "HEAD", NOT_A_STORY), (
        "the control: completion_commits finds a commit for a text that is not "
        "a story id, so the absence above is one the one-pass answer chose")

    tip = story_coordinator.finished_stories(every_shape, "HEAD")
    assert {"story-030", "story-034", "story-035", "story-036", "story-1",
            "story-10", "story-038"} <= set(tip), tip
    assert not {"story-031", "story-032", "story-033", "story-039",
                "story-999"} & set(tip), tip
    assert len(tip["story-030"]) == 2, "both of story-030's completions, newest first"
    assert story_coordinator.finished_stories(every_shape, "refs/heads/no-such-ref") == {}


METHODS = list(conftest.MERGE_METHODS.items())


@pytest.mark.parametrize("shape", conftest.BRANCH_SHAPES)
@pytest.mark.parametrize("method", [m for _, m in METHODS], ids=[n for n, _ in METHODS])
def test_the_one_pass_answer_agrees_after_every_merge_method(tmp_path, method, shape):
    """Real merges, squashes and rebases of every branch shape, including the
    one a rebase drops the completion of: on the trunk the one-pass answer is
    `completion_commits`' answer for the story, and names nothing else."""
    root = conftest.story_branch_on_trunk(tmp_path, shape=shape)
    method(root, f"story/{conftest.CONSTRUCTED_STORY_ID}")
    trunk = conftest.CONSTRUCTED_TRUNK

    named = story_coordinator.finished_stories(root, trunk)
    commits = story_coordinator.completion_commits(root, trunk,
                                                   conftest.CONSTRUCTED_STORY_ID)

    assert named.get(conftest.CONSTRUCTED_STORY_ID, []) == commits
    assert set(named) <= {conftest.CONSTRUCTED_STORY_ID}


#: `completion_commits` as it stood when this story started.
COMPLETION_COMMITS_AT_BASELINE = (
    "story_coordinator.completion_commits.at-story-229-baseline.py.txt")


def completion_commits_as_it_was(tmp_path: Path):
    """Today's coordinator with `completion_commits` put back as it stood."""
    today = conftest.function_source(COORDINATOR_PATH.read_text(encoding="utf-8"),
                                     "completion_commits")
    return conftest.load_mutant(
        COORDINATOR_PATH,
        [(today, conftest.history_fixture(COMPLETION_COMMITS_AT_BASELINE))],
        name="coordinator_with_completion_commits_as_it_was", tmp_path=tmp_path)


def test_completion_commits_answers_what_it_answered_when_this_story_started(
        every_shape, tmp_path):
    """Every ref and every name above, asked of `completion_commits` as it is
    and as it was, answer the same; and so does every merged branch shape. The
    control is that the two texts differ, so this compares two
    implementations rather than one read twice."""
    before = completion_commits_as_it_was(tmp_path)
    assert conftest.function_source(COORDINATOR_PATH.read_text(encoding="utf-8"),
                                    "completion_commits") \
        != conftest.history_fixture(COMPLETION_COMMITS_AT_BASELINE)
    refs = ["HEAD", "HEAD~6", "refs/heads/no-such-ref"]

    for ref in refs:
        for name in sorted(candidates(every_shape, refs)):
            assert story_coordinator.completion_commits(every_shape, ref, name) \
                == before.completion_commits(every_shape, ref, name), (ref, name)

    for shape in conftest.BRANCH_SHAPES:
        for method_name, method in METHODS:
            root = conftest.story_branch_on_trunk(
                tmp_path, shape=shape, name=f"{shape}-{method_name.replace(' ', '-')}")
            method(root, f"story/{conftest.CONSTRUCTED_STORY_ID}")
            for ref in (conftest.CONSTRUCTED_TRUNK,
                        f"story/{conftest.CONSTRUCTED_STORY_ID}"):
                assert story_coordinator.completion_commits(
                    root, ref, conftest.CONSTRUCTED_STORY_ID) \
                    == before.completion_commits(
                        root, ref, conftest.CONSTRUCTED_STORY_ID), (shape, method_name)
