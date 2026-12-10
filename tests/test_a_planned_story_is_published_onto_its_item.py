"""story-126 validation: a planned story is published onto the item it was
planned from.

When a brief is planned, the artifact is written, committed and pushed, and the
tracker item the developer has been watching still shows the brief and nothing
about the plan approved from it. This story gives the harness a way to publish
the planned story onto that item and has `l5-plan` use it. What goes onto the
item is a **projection and not a move**: the artifact in the repository stays
the source of truth and stays what a run reads, and an edit made on the item
reaches nothing.

Written from the acceptance criteria rather than from the implementation, at
three altitudes:

  * **the seam** — `orchestration/item_update.py` — driven directly against
    commands this module wrote. What the command receives, what it is told in
    its environment, what is read back from it and what every way of failing
    comes back as are observations at the command rather than of the source.

  * **the GitHub adapter** — the item job of `orchestration/github_tracker.py`
    — run in this process against the fake `gh` `tests/conftest.py` holds, over
    an item that the adapter's own *sync* job filed. So "a second publish
    replaces the first" and "the markers the other two jobs depend on survive"
    are facts about the shipped adapter rather than about a paraphrase of it.
    The same publish is also put through the seam, `item_update.publish`, with
    a configuration naming the adapter, and refused beside a command key.

  * **the planning session** — the real `scripts/l5-plan`, driven end to end
    against a throwaway repository with a stub `claude` on PATH, a fake
    filed-query command and a fake item-update command this module wrote. What
    was published, when, keyed by what, and what a failure to publish cost the
    session are observations of the script.

Every absence asserted here carries a demonstration that it can fail:

  * "a session planned from request text publishes nothing" sits beside the
    same target planned from a brief, which publishes exactly one projection;
  * "no status rides on a publish" sits beside a question given a status
    alone, which carries it — and, since story-307, a question given both is
    refused and invokes nothing, beside that same command recording the
    question given one;
  * "the move to planned is asked though the publish failed" sits beside the
    publish's own failure line, so the move was asked of a command that did
    refuse the document;
  * "a rejected plan and a refused push publish nothing" sit beside the
    approved, pushed session that publishes; and, since story-308, "a push
    that landed says nothing of an item left as it was" sits beside the
    refused push whose session says it;
  * "what was published is not the text the session wrote" sits beside the
    equality that shows what *was* published — the artifact as committed;
  * "the markers the sync and query jobs wrote survive a publish" is
    asserted against a body observed to carry them beforehand, and the query
    is then run over the published item and required to still find it;
  * "the projection is not on any command line" sits beside the same call's
    recorded command line, which does name the item;
  * "no run path reaches this module" is a scan shown reporting a planted
    importer and a planted reader;
  * "the backgrounded child is gone, and wrote nothing" — the kill reaching
    the command's process group, decided by the child's recorded pid polled
    out of the process table and the marker it would have written checked
    once, since a child that finished its sleep also leaves the table and
    leaves the marker behind — sits beside the same child spawned by a
    command that exits normally, which is seen still in the process table
    once its leader has gone and then writes its marker. A run whose leader
    was killed before it had backgrounded the child reports through
    `machine_load.inconclusive` rather than passing on nothing.

Nothing here invokes a model, reaches a network or touches a tracker. Every
command driven as an item-update command is a file this module wrote, and the
one `gh` the adapter sees is the fake the harness's own `gh` seam names.
"""
from __future__ import annotations

import dataclasses
import json
import re
import subprocess
import time
from pathlib import Path

import pytest

import command_transport
import conftest
import github_tracker
import harness_config
import item_update
import launching
import own_brief
import plan_mandate
import story_coordinator
import story_ids
import tracker
import tracker_jobs

from conftest import (  # the shared kill bounds and helpers, from their one home
    KILL_BOUND_SECONDS,
    KILL_CEILING_SECONDS,
    LONGER_THAN_ANY_BOUND,
    PATIENCE_SECONDS,
    SPAWN_BOUND_SECONDS,
    alive,
    spawned_child_pid,
    the_kill_landed_before_the_child_could_write,
    wait_until,
)
from test_filed_query import (  # noqa: F401 - shared idioms and fixtures
    AT_ITS_DEFAULTS,
    ITEM_JOB,
    REPO_ROOT,
    STATUS_FIELD_SETTING,
    SYNC_JOB,
    THIS_REPOSITORY,
    THIS_REPOSITORYS_SETTINGS,
    THIS_TARGETS_STATUS_FIELD,
    a_filed_brief,
    asked_the_adapter,
    board_items,
    bodies,
    file_through_the_adapter,
    fixture_command,
    fixture_file,
    gh_column_key,
    in_a_case_the_board_does_not_use,
    initialized,
    planted_root,
    project_calls,
    setting,
    settings_of,
    sources_importing,
    sources_reading,
    spawns_a_child,
    stub_tracker,
    unlaunchable,
    waited_for,
)
from test_plan_commit import (  # noqa: F401 - shared idioms
    Planning,
    refuse_updates_of,
    remote_refs,
    writes,
)
from test_plan_from_a_brief import (  # noqa: F401 - shared idioms
    KEY,
    a_brief,
    answering_command,
    asking,
)
from test_workflow_proposal import (  # noqa: F401 - fixtures used by name
    ADDING,
    APPROVES,
    CONFIRMS,
    REJECTS,
    PLANNED_ID,
    plan_on_a_terminal,
    planned,
    planning_harness,
    relative_artifact,
    story_text,
)

#: What the module says about itself, so this file names no configuration key,
#: no environment variable and no bound of its own.
COMMAND_KEY = item_update.COMMAND_KEY
TIMEOUT_KEY = item_update.TIMEOUT_KEY
KEY_VARIABLE = item_update.KEY_ENVIRONMENT_VARIABLE
DEFAULT_TIMEOUT_SECONDS = item_update.DEFAULT_TIMEOUT_SECONDS
ERROR_TAIL_LENGTH = item_update.ERROR_TAIL_LENGTH

#: The column setting each status token is moved to, one for each token the
#: harness sends. Settings are named through the one place the suite names an
#: adapter setting, so one renamed or dropped in the adapter fails here.
STATUS_COLUMN_SETTING = {
    item_update.PLANNING: setting("planning_column"),
    item_update.PLANNED: setting("planned_column"),
    item_update.IN_PROGRESS: setting("in_progress_column"),
    item_update.READY_TO_MERGE: setting("ready_to_merge_column"),
}

#: The story a publish is about, and the artifact it publishes. The artifact is
#: prose this module composed rather than a story read from anywhere: what the
#: seam does with a document is not a function of the document being a story.
STORY = "story-417"
ARTIFACT = "story:\n  id: story-417\n  title: A thing that was planned\n"

#: The item a publish is put onto, in a form nothing could resolve: it is not a
#: path in any repository, not a number, and not a URL that resolves. The key
#: is opaque, and a seam that had started deciding something from its form
#: would have to decide something about this one.
ITEM_KEY = "https://tracker.invalid/items/17"

#: The bounds every kill case shares, and the helpers each one decides by,
#: are imported above from their one home in conftest; the child a kill case
#: spawns, the wait for its marker and the path at which nothing exists, from
#: theirs in tests/test_filed_query.py.


# --------------------------------------------------------------------------
# The fixture commands, each a file this module wrote
# --------------------------------------------------------------------------


def recording(directory: Path, questions: Path, *,
              name: str = "records-the-publish.sh", then: str = "",
              refs_from: Path | None = None) -> Path:
    """A command that records every publish it is asked to make.

    Each invocation writes the document it read on stdin to a file of its own,
    the value of the key variable beside it, and what the remote holds at the
    moment it ran beside that — so "one invocation per artifact", "the two
    spellings of the key agree" and "the push had landed already" are read off
    what the command saw rather than inferred from the call.

    The remote is named by path rather than by remote name, because the name a
    target gives its origin is that target's business and this command is run
    from wherever the seam launches it. A publish driven with no remote to
    watch records an empty refs file, so every question is read the same way.
    """
    questions.mkdir(parents=True, exist_ok=True)
    listing = (f'git ls-remote "{launching.posix_path(refs_from)}" > "$out.refs" 2>/dev/null || :\n'
               if refs_from is not None else ': > "$out.refs"\n')
    return fixture_command(
        directory, name,
        f'out="$(mktemp "{launching.posix_path(questions)}/question.XXXXXX")"\n'
        'cat > "$out"\n'
        f'printf %s "${KEY_VARIABLE}" > "$out.key"\n'
        + listing + then)


def prints_a_page(directory: Path) -> Path:
    """Publishes, and says a great deal about it on stdout, which is one thing
    too many: nothing reads it."""
    return fixture_command(directory, "noisy.sh",
                           "echo 'https://tracker.invalid/items/17#note-4'\n"
                           "echo 'published, and here is the whole body'\n")


def prints_nothing(directory: Path) -> Path:
    return fixture_command(directory, "silent.sh", "exit 0\n")


def exits(directory: Path, code: int, message: str, *,
          name: str | None = None) -> Path:
    return fixture_command(directory, name or f"exits-{code}.sh",
                           f'echo "{message}" >&2\nexit {code}\n')


def says_far_more_than_the_tail(directory: Path) -> Path:
    """A command whose last words are longer than the bound on carrying them."""
    said = fixture_file(directory, "much-to-say.txt",
                        "x" * (ERROR_TAIL_LENGTH * 3), executable=False)
    return fixture_command(directory, "verbose-failure.sh",
                           f'cat "{launching.posix_path(said)}" >&2\nexit 1\n')


def sleeps_forever(directory: Path) -> Path:
    return fixture_command(directory, "sleeps.sh",
                           f"sleep {LONGER_THAN_ANY_BOUND}\n")


# --------------------------------------------------------------------------
# Driving the seam
# --------------------------------------------------------------------------


def publish(command, tmp_path: Path, *, key: str = ITEM_KEY,
            story_id: str = STORY, document: str | None = None,
            status: str | None = None, **overrides) -> item_update.Published:
    """One publish put to `command`, from a target root this test owns."""
    config = {COMMAND_KEY: conftest.fake_command(command), **overrides}
    return item_update.publish(
        key, story_id,
        ARTIFACT if document is None else document,
        config, tmp_path, status)


def questions_asked(questions: Path) -> list[dict]:
    """Every publish a recording command was asked to make, story id first.

    Each document is required to parse whole — `raw_decode` must consume all of
    it — so a second document or a trailing line would be reported rather than
    ignored. The environment's copy of the key and the remote's refs at the
    moment of the call travel beside it.
    """
    found = []
    for path in sorted(questions.iterdir()):
        if path.name.endswith((".key", ".refs")):
            continue
        read = path.read_text(encoding="utf-8")
        document, consumed = json.JSONDecoder().raw_decode(read)
        assert read[consumed:].strip() == "", read
        found.append({
            "document": document,
            "environment_key": Path(f"{path}.key").read_text(encoding="utf-8"),
            "refs": Path(f"{path}.refs").read_text(encoding="utf-8"),
        })
    return sorted(found, key=lambda one: one["document"].get("story_id", ""))


def one_question(questions: Path) -> dict:
    asked_for = questions_asked(questions)
    assert len(asked_for) == 1, asked_for
    return asked_for[0]


def publishes_asked(questions: Path) -> list[dict]:
    """Every question that published a projection: those carrying a document.

    Since story-231 a session planned from a brief also moves its item to
    planning as it opens, a status-only question carrying no document, so a
    brief-driven session's questions are that move and then its publishes.
    What tells them apart is the document, which a publish always carries and
    a status move never does — so no status token is read to decide it.
    """
    return [one for one in questions_asked(questions)
            if "document" in one["document"]]


def one_publish(questions: Path) -> dict:
    published = publishes_asked(questions)
    assert len(published) == 1, questions_asked(questions)
    return published[0]


def status_moves_asked(questions: Path, story_id: str | None = None) -> list[dict]:
    """Every question that moved a status — those carrying no document — as
    each question's document, optionally only those about `story_id`.

    Since story-307 an approval asks two questions, the document and then the
    status, so an approved plan's move to planned is one of these rather than
    a half of its publish.
    """
    return [one["document"] for one in questions_asked(questions)
            if "document" not in one["document"]
            and (story_id is None or one["document"].get("story_id") == story_id)]


#: What a publish carries besides the item's key, the story and the document:
#: what publishing a plan too long for its item needs, each field present only
#: where the publishing tree could read it. Since story-307.
WHAT_A_TOO_LONG_PLAN_NEEDS = ("shortened", "revision", "path", "push_address")


def the_document_question(question: dict) -> dict:
    """The key, the story and the document a publish's question carried.

    The question is first held to carrying no status — a document and a
    status travel in questions of their own — and nothing beside the three but
    what a plan too long for its item needs, so a fifth kind of field, or a
    status riding on the publish again, is reported here.
    """
    assert "status" not in question, question
    assert set(question) - {"key", "story_id", "document"} \
        <= set(WHAT_A_TOO_LONG_PLAN_NEEDS), question
    return {name: question[name] for name in ("key", "story_id", "document")
            if name in question}


#: A command line a fixture command runs last to refuse every document
#: question it was asked, after recording it, and to answer every status
#: question: what makes "the status is asked whatever the document's question
#: answered" observable. Read with the shell's own `case`, so it needs no
#: program a Windows shell might not carry.
REFUSES_A_DOCUMENT_SAYING = "the item refused the copy"
REFUSES_A_DOCUMENT = (
    'case "$(cat "$out")" in\n'
    f'  *\'"document"\'*) echo "{REFUSES_A_DOCUMENT_SAYING}" >&2; exit 3 ;;\n'
    'esac\n')


# ==========================================================================
# 1. The document the command is handed
# ==========================================================================


def test_the_command_is_handed_the_key_the_story_and_the_projection(tmp_path):
    """Observed at the command rather than inferred from the call.

    The document carries exactly three fields — the item's key, the story id
    and the document to publish — so a fourth would be reported here.
    """
    questions = tmp_path / "questions"
    answer = publish(recording(tmp_path / "fake", questions), tmp_path,
                     document=item_update.projection(STORY, ARTIFACT))

    assert answer.published is True, answer.reason
    document = one_question(questions)["document"]
    assert document == {
        "key": ITEM_KEY,
        "story_id": STORY,
        "document": item_update.projection(STORY, ARTIFACT),
    }


def test_a_status_is_carried_only_where_a_caller_supplied_one(tmp_path):
    """A status travels in a question of its own, and never beside a document.

    A caller that supplies a status and no document has it carried alone,
    which is the control for the absence above: the document question there
    carries no status because none was supplied rather than because the seam
    cannot carry one. Since story-307 a caller that supplies both is refused
    and nothing is invoked — the recording command records no question —
    because a document that cannot be published must never decide whether a
    status is sent.
    """
    questions = tmp_path / "questions"
    command = recording(tmp_path / "fake", questions)
    alone = item_update.publish(ITEM_KEY, STORY, None,
                                {COMMAND_KEY: conftest.fake_command(command)},
                                tmp_path, "Planned")

    assert alone.published is True, alone.reason
    document = one_question(questions)["document"]
    assert document == {"key": ITEM_KEY, "story_id": STORY, "status": "Planned"}

    both = publish(command, tmp_path, status="Planned")
    assert both.published is False
    assert both.reason.strip()
    assert len(questions_asked(questions)) == 1


#: Keys of shapes a resolution would have to disagree about: a URL, a
#: repository-relative path, a digest, a number, and one carrying a space.
#: Every one of them is a key, and which of them a target's keys are is the
#: invoked command's business rather than the harness's.
OPAQUE_KEYS = (
    "https://tracker.invalid/items/17",
    "docs/decisions/0004-the-parser.md",
    "sha256:2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
    "4219",
    "PROJ 4219",
    "../outside/the/target",
)


@pytest.mark.parametrize("key", OPAQUE_KEYS)
def test_the_key_is_sent_exactly_as_it_was_given(key, tmp_path):
    """Nothing resolves it, normalizes it, joins it against the target root or
    decides anything from its form.

    Every shape publishes, and every shape arrives at the command as the string
    it was given: a seam that had joined a key against the root, or checked
    that it named something, would have had to answer differently for at least
    one of these — one of them names nothing, one climbs out of the root, and
    one carries a space.
    """
    questions = tmp_path / "questions"
    answer = publish(recording(tmp_path / "fake", questions), tmp_path,
                     key=key)

    assert answer.published is True, answer.reason
    assert one_question(questions)["document"]["key"] == key


@pytest.mark.parametrize("key", OPAQUE_KEYS)
def test_the_environment_carries_the_key_the_document_carries(key, tmp_path):
    """Both spellings come from one value, so they cannot disagree."""
    questions = tmp_path / "questions"
    publish(recording(tmp_path / "fake", questions), tmp_path, key=key)

    question = one_question(questions)
    assert question["environment_key"] == question["document"]["key"] == key


# ==========================================================================
# 2. What is published
# ==========================================================================


def test_the_projection_is_headed_by_the_story_and_by_what_it_cannot_do():
    """The heading is what a reader meets before the copy.

    It names the story id the copy was taken from, says that the artifact in
    the repository is what runs, and says that an edit made on the item reaches
    nothing — because a reader who believes otherwise will edit the copy and
    expect a run to obey it.
    """
    projected = item_update.projection(STORY, ARTIFACT)

    assert ARTIFACT in projected
    heading = projected[:projected.index(ARTIFACT)]
    assert STORY in heading
    assert re.search(r"(?i)repositor", heading), heading
    assert re.search(r"(?i)\bruns\b", heading), heading
    assert re.search(r"(?i)reaches nothing", heading), heading


def test_the_projection_carries_the_artifact_it_was_given_and_not_another():
    """Derived from its argument rather than read from anywhere.

    Two artifacts differing only in their text project differently, so a
    composition that had gone and read a file would be reported here.
    """
    other = ARTIFACT.replace("A thing that was planned", "Something else")
    assert item_update.projection(STORY, other) != \
        item_update.projection(STORY, ARTIFACT)
    assert other in item_update.projection(STORY, other)
    assert ARTIFACT not in item_update.projection(STORY, other)


# ==========================================================================
# 3. What is read back: an exit code, and nothing else
# ==========================================================================


def test_a_command_that_printed_a_page_publishes_as_one_that_printed_nothing(
        tmp_path):
    """Stdout is not read: no reference is recorded and nothing is parsed."""
    noisy = publish(prints_a_page(tmp_path / "noisy"), tmp_path)
    silent = publish(prints_nothing(tmp_path / "silent"), tmp_path)

    assert noisy == silent
    assert noisy.published is True
    assert noisy.reason == ""


def test_nothing_the_command_printed_on_stdout_is_carried_back(tmp_path):
    """The absence, with the control that shows the same words getting through
    when they are said where the seam does read.

    The marker is printed on stdout by one command and on stderr by another
    that also fails; it reaches the answer only from the second, so its absence
    from the first is stdout going unread rather than a search that would not
    have found it anyway.
    """
    marker = "the-command-said-this"
    printing = fixture_command(tmp_path / "on-stdout", "says.sh",
                               f"echo '{marker}'\n")
    answered = publish(printing, tmp_path)
    assert marker not in json.dumps(dataclasses.asdict(answered))

    said = publish(exits(tmp_path / "on-stderr", 1, marker), tmp_path)
    assert marker in said.reason


#: Exit codes a publish answers the same way for. The transient code is read
#: off the transport that does read one as "try again later", so "no code means
#: retry here" is stated against the harness's own idea of a retryable code
#: rather than against a number written down twice.
EXIT_CODES = (1, 2, 42, command_transport.TRANSIENT_EXIT_CODE)


@pytest.mark.parametrize("code", EXIT_CODES)
def test_no_exit_code_is_read_as_a_retry(code, tmp_path):
    """Every non-zero code is one answer: it did not publish.

    The result carries whether it published and why not, and nothing a caller
    could read as an instruction to try again — there is nothing behind this to
    try again with, because a publish enters no queue.
    """
    answer = publish(exits(tmp_path / f"code-{code}", code, "no"), tmp_path)

    assert answer.published is False
    assert str(code) in answer.reason
    assert {field.name for field in dataclasses.fields(answer)} == \
        {"published", "reason"}


def test_a_failing_commands_own_words_come_back_as_the_reason(tmp_path):
    said = "the item could not be updated"
    answer = publish(exits(tmp_path / "spoke", 3, said), tmp_path)

    assert answer.published is False
    assert said in answer.reason


def test_a_command_that_said_far_more_than_the_bound_is_carried_bounded(
        tmp_path):
    """A tail rather than the whole, so one command cannot fill a terminal.

    Its control is the test above: a short message comes back whole, so what is
    bounded here is the length rather than the reporting.
    """
    answer = publish(says_far_more_than_the_tail(tmp_path / "verbose"),
                     tmp_path)

    assert answer.published is False
    assert len(answer.reason) < ERROR_TAIL_LENGTH * 2
    assert "x" in answer.reason


# ==========================================================================
# 4. The seam raises on nothing
# ==========================================================================


def ways_of_not_publishing(tmp_path: Path) -> dict[str, item_update.Published]:
    """Every way a publish can fail, each driven rather than described.

    That this function returns at all is the whole of the "raises on nothing"
    claim: any of these raising would fail every test below as an error rather
    than as an assertion.
    """
    return {
        "no command configured":
            item_update.publish(ITEM_KEY, STORY, ARTIFACT, {}, tmp_path),
        "a command line that cannot be split":
            publish('publishes --with "an unbalanced quote', tmp_path),
        "a command line that is empty once split":
            publish("   ", tmp_path),
        "a command that could not be launched":
            publish(unlaunchable(tmp_path / "empty"), tmp_path),
        "a command that exited non-zero":
            publish(exits(tmp_path / "refused", 4, "the tracker said no"),
                    tmp_path),
        "a command that ran past its bound":
            publish(sleeps_forever(tmp_path / "slow"), tmp_path,
                    **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)}),
        "a bound that is not a positive number":
            publish(prints_nothing(tmp_path / "quick"), tmp_path,
                    **{TIMEOUT_KEY: "whenever"}),
    }


def test_every_way_of_not_publishing_is_a_result_carrying_a_reason(tmp_path):
    ways = ways_of_not_publishing(tmp_path)
    for way, answer in ways.items():
        assert isinstance(answer, item_update.Published), way
        assert answer.published is False, way
        assert answer.reason.strip(), way


def test_each_way_of_not_publishing_says_which_way_it_was(tmp_path):
    """A developer told only "it did not publish" cannot tell a command that is
    not configured from one that ran and refused."""
    ways = ways_of_not_publishing(tmp_path)
    reasons = [answer.reason for answer in ways.values()]
    assert len(set(reasons)) == len(reasons), sorted(reasons)

    assert COMMAND_KEY in ways["no command configured"].reason
    assert TIMEOUT_KEY in ways["a bound that is not a positive number"].reason
    assert "whenever" in ways["a bound that is not a positive number"].reason
    assert "4" in ways["a command that exited non-zero"].reason
    assert str(KILL_BOUND_SECONDS) in ways["a command that ran past its bound"].reason


def test_the_seam_prints_nothing_on_any_path(tmp_path, capsys):
    """Every word a developer reads lives in the script; every judgement lives
    here. A module that printed would put one of them in the other's place."""
    ways_of_not_publishing(tmp_path)
    publish(prints_nothing(tmp_path / "published"), tmp_path)

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_a_bad_bound_does_not_fall_back_to_the_default(tmp_path):
    """A bound that cannot be read is a bound the target did not declare, and
    obeying the default in its place would obey a number nobody wrote.

    Its control is the unset case beside it, which does take the default and
    does publish.
    """
    for declared in ("whenever", "0", "-1", ""):
        answer = publish(prints_nothing(tmp_path / f"bound-{declared or 'empty'}"),
                         tmp_path, **{TIMEOUT_KEY: declared})
        assert answer.published is False, declared
        assert TIMEOUT_KEY in answer.reason, declared

    assert publish(prints_nothing(tmp_path / "unset"), tmp_path).published


# ==========================================================================
# 5. The invocation is bounded in time, and the kill reaches the group
# ==========================================================================


def test_a_command_that_never_exits_is_killed_at_the_configured_bound(tmp_path):
    """The kill is observed rather than the argument asserted.

    What is measured is how long the call took: the command was asked to sleep
    for far longer than the ceiling, so a call that returned inside it can only
    have returned because the command was killed. A loaded machine makes the
    kill more certain rather than less, so this bounds the operation and not
    the machine.
    """
    started = time.monotonic()
    answer = publish(sleeps_forever(tmp_path / "fake"), tmp_path,
                     **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)})
    elapsed = time.monotonic() - started

    assert answer.published is False
    assert str(KILL_BOUND_SECONDS) in answer.reason
    assert elapsed < KILL_CEILING_SECONDS, elapsed
    assert elapsed < LONGER_THAN_ANY_BOUND


def test_the_default_bound_is_a_real_duration_rather_than_zero():
    """Zero would be no bound at all, which is the failure a bound exists to
    prevent."""
    assert DEFAULT_TIMEOUT_SECONDS > 0


def test_a_target_that_configures_no_bound_is_held_to_the_default(
        tmp_path, monkeypatch):
    """The default in source is the bound an unconfigured publish runs under.

    Observed rather than read: the constant is moved to a duration a test can
    wait out, no bound is configured, and the command asked to sleep past it is
    killed at *that* number — so a seam that had stopped falling back to the
    constant would run to the sleep and fail here.
    """
    monkeypatch.setattr(item_update, "DEFAULT_TIMEOUT_SECONDS",
                        KILL_BOUND_SECONDS)
    answer = publish(sleeps_forever(tmp_path / "fake"), tmp_path)

    assert answer.published is False
    assert str(KILL_BOUND_SECONDS) in answer.reason


# Kept off Windows: what reaches the children is the process group the
# platform layer's process tree kills, which is its POSIX half. Its Windows
# half, a job object, has tests of its own in
# tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py, and
# a publish killed at its bound is reported unpublished on every system by
# test_a_command_that_never_exits_is_killed_at_the_configured_bound above.
@conftest.posix_only(
    "process_tree",
    "the publish's command is killed as a process group, and its "
    "backgrounded child is asked after by its POSIX pid")
def test_the_kill_reaches_the_children_the_command_spawned(tmp_path):
    """The command leads a session of its own, so the kill reaches its group.

    Decided by the process table rather than by waiting: the child's pid is
    polled out of it, so a kill that lands in a millisecond costs a
    millisecond, and a slower machine only makes the pid's absence more
    certain rather than less. The marker is read only where the publish came
    back inside the child's sleep, so the kill provably landed before the
    child could write; a publish the machine held past that sleep reports
    inconclusive through `the_kill_landed_before_the_child_could_write`.

    The absence is controlled below rather than beside itself: the same child,
    spawned by a command that is not killed, is seen still running once its
    leader has exited, and does write its marker — so a pid that is gone and
    a marker that never appears are facts about the kill rather than about a
    child that was never going to be there or to write.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    command = spawns_a_child(tmp_path / "killed", marker,
                             name="killed-leader.sh",
                             then=f"sleep {LONGER_THAN_ANY_BOUND}\n",
                             child_pid=child_pid)

    started = time.monotonic()
    answer = publish(command, tmp_path,
                     **{TIMEOUT_KEY: str(SPAWN_BOUND_SECONDS)})
    came_back_after = time.monotonic() - started

    assert answer.published is False
    pid = spawned_child_pid(child_pid)
    the_kill_landed_before_the_child_could_write(came_back_after)
    assert wait_until(lambda: not alive(pid)), (
        f"the child {pid} of the killed command was still running once the "
        f"publish had come back")
    # The pid leaving the process table is what says the kill reached the
    # group rather than only the leader. On its own it does not say "killed":
    # a child that finished its sleep leaves the table too, and leaves the
    # marker behind on its way out. So the marker is checked once, now, with
    # nothing waited for — the child whose pid is gone cannot write anything
    # later — and the absence of both is what separates a child killed with
    # its group from one that finished on its own.
    assert not marker.exists(), "a child of the killed command outlived it"


# Kept off Windows exactly where the kill case it controls is: it drives the
# same backgrounded child, asked after by its POSIX pid.
@conftest.posix_test_machinery(
    "tests/test_filed_query.py::spawns_a_child",
    "a child a POSIX shell backgrounds, asked after by its pid with signal 0")
def test_the_same_child_writes_its_marker_when_its_leader_is_not_killed(
        tmp_path):
    """The control for the absences above.

    The leader exits normally, and its child is then seen still in the process
    table: the predicate the kill case negates, shown holding for a group that
    was not killed. Asserted as the exact negation of the kill case's
    conjunction — the child still there, or already finished with its marker
    left behind — rather than as `alive` alone, because the child's sleep is a
    duration and not a hold: a machine slow enough that the sleep ran out
    between the leader's exit and this line has a child that finished, which
    is not a kill. What neither side admits is the one thing a kill leaves, a
    child gone with nothing written. The marker is then waited for as before,
    which is what a poll is for: a presence.
    """
    marker = tmp_path / "the-child-survived"
    child_pid = tmp_path / "child.pid"
    command = spawns_a_child(tmp_path / "surviving", marker,
                             name="surviving-leader.sh", then="exit 0\n",
                             child_pid=child_pid)

    assert publish(command, tmp_path).published is True
    # Read rather than reported through `spawned_child_pid`: the leader ran to
    # its exit, so a pid it did not record is a failure and not a precondition
    # the machine withheld.
    pid = int(child_pid.read_text(encoding="utf-8").strip())
    assert alive(pid) or marker.exists(), (
        f"the child {pid} was gone with nothing written once its leader had "
        f"exited, which is what a group kill leaves and what this control "
        f"exists to show a normal exit does not")
    assert waited_for(marker, PATIENCE_SECONDS), \
        "the child never writes its marker, so its absence above proves nothing"


# ==========================================================================
# 6. The seam has one caller, and it is not a run
# ==========================================================================

MODULE = str(Path("orchestration") / "item_update.py")
#: Where an approved plan is published from. Since story-225 that is the one
#: approval module both `l5-plan` and the run-time approval in `l5-run` call,
#: rather than the planning script itself.
APPROVAL_MODULE = str(Path("orchestration") / "plan_approval.py")

#: The filing path this story leaves alone. A publish is a separate invocation
#: and enters no queue, so the module reaches none of these.
THE_QUEUE = ("outbox", "outbox_sweep", "command_transport")


#: Who may reach the seam, each with what earns it. story-126 shipped it with
#: one caller and story-127 gave it a second: the coordinator announces the
#: run-time moments, so a run does reach it now, and what stays true is that no
#: sweep and no pre-flight does and that a resume announces nothing. story-231
#: added the move to planning without adding a caller: `l5-plan` reaches the
#: seam through the approval module's wrapper over the coordinator's own status
#: move. Declared rather than asserted loosely, so another caller has to be
#: added here deliberately.
MAY_REACH_THE_SEAM = {
    APPROVAL_MODULE: "publishes the projection and moves the item to planned, "
                     "for an approval at planning or at a run, and names the "
                     "planning token for the move made as a session opens",
    str(Path("orchestration") / "story_coordinator.py"):
        "moves the item at the run's start and at its completion, and holds "
        "the one status move the planning move goes through",
    # story-290: l5-tracker publishes nothing through the seam; it reads the
    # bound its pass job is held to through the seam's reader of a bound.
    str(Path("scripts") / "l5-tracker"):
        "judges the bound its pass job is held to through item_update.bound_from, "
        "and publishes nothing",
    # story-301: closing a merged story's brief is held to the item-update
    # bound, read through the seam's reader of a bound.
    str(Path("orchestration") / "brief_close.py"):
        "judges the bound each close is held to through item_update.bound_from, "
        "and publishes nothing",
    # story-307: l5-reconcile reads the moments and their order, holds each
    # status read to the item-update bound, and moves an item through the
    # coordinator's one status move rather than asking the seam itself. Since
    # story-308 it also puts back a copy an item lacks, through the approval
    # module's one composition of the document question, which
    # tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py holds
    # it to.
    str(Path("orchestration") / "reconcile.py"):
        "reads the moments and their order, judges the bound each status read "
        "is held to through item_update.bound_from, moves an item only "
        "through the coordinator's status move, and puts back a missing copy "
        "only through the approval module's document question",
}


def test_the_seams_callers_are_the_ones_declared():
    """Only the declared callers reach it, and each of them still does.

    A set equality in both directions, so a caller that is not declared fails
    here and a declared caller that stopped importing fails here too.
    """
    assert sources_importing("item_update", REPO_ROOT) == \
        set(MAY_REACH_THE_SEAM)


def test_the_import_scan_reports_a_caller_when_there_is_one(tmp_path):
    """The control for the absence above, in both import forms."""
    root = planted_root(tmp_path, "a_caller.py",
                        "import item_update\n\n\ndef go(config):\n"
                        "    return item_update.publish('k', 's', 'd', config)\n")
    assert sources_importing("item_update", root) == \
        {str(Path("orchestration") / "a_caller.py")}

    other = planted_root(tmp_path / "from-form", "another_caller.py",
                         "from item_update import publish\n")
    assert sources_importing("item_update", other) == \
        {str(Path("orchestration") / "another_caller.py")}


#: The one source reading each key. Since story-290 the command key is read by
#: the tracker seam, the one place that says whether the item job is carried
#: out by an adapter, the command or nothing; the bound is still read here.
THE_ONE_READER = {
    COMMAND_KEY: str(Path("orchestration") / "tracker.py"),
    TIMEOUT_KEY: MODULE,
}


@pytest.mark.parametrize("key", (COMMAND_KEY, TIMEOUT_KEY))
def test_the_module_is_the_only_source_that_reads_either_key(key):
    assert sources_reading(key, REPO_ROOT) == {THE_ONE_READER[key]}


@pytest.mark.parametrize("key", (COMMAND_KEY, TIMEOUT_KEY))
def test_the_key_scan_reports_a_second_reader(key, tmp_path):
    """The control: a scan reporting one file is worth nothing until it has
    been shown to report two."""
    root = planted_root(tmp_path / key, "second_reader.py",
                        f'def read(config):\n    return config.get("{key}")\n')
    assert sources_reading(key, root) == \
        {str(Path("orchestration") / "second_reader.py")}


@pytest.mark.parametrize("module", THE_QUEUE)
def test_the_publish_reaches_nothing_in_the_filing_queue(module):
    """It is a separate invocation rather than an entry: the outbox, its
    sweeps and its transport are not on this path at all."""
    assert MODULE not in sources_importing(module, REPO_ROOT)


@pytest.mark.parametrize("module", THE_QUEUE)
def test_the_scan_reports_a_module_that_did_reach_the_queue(module, tmp_path):
    """The control for each absence above."""
    root = planted_root(tmp_path / module, "item_update.py",
                        f"import {module}\n")
    assert sources_importing(module, root) == \
        {str(Path("orchestration") / "item_update.py")}


# ==========================================================================
# 7. The GitHub adapter's item job, against the fake tracker
#
# The shipped adapter is the subject here, so it is run as it ships, in this
# process. What it talks to is not: `gh` is the fake `tests/conftest.py` holds,
# named in the environment the adapter is handed, so nothing reaches a network.
# ==========================================================================

#: How the item job delimits one story's block, and so how a projection is
#: found again. Written here rather than read out of the subject, as the
#: markers the filing path writes are in `tests/test_filed_query.py`: the claim
#: is that the adapter writes the strings every item already published onto
#: carries, so that a block published before the adapter existed is still the
#: block a second publish replaces. A test that read them out of its own
#: subject would pass whatever they had been changed to.
STORY_BEGIN_MARKER = "<!-- l5-story-begin: {story_id} -->"
STORY_END_MARKER = "<!-- l5-story-end: {story_id} -->"


def story_markers(story_id: str) -> tuple[str, str]:
    """The two markers that delimit one story's block on an item."""
    return (STORY_BEGIN_MARKER.format(story_id=story_id),
            STORY_END_MARKER.format(story_id=story_id))


#: The harness's markers no filing writes: the encoded copy's, which only an
#: issue filed before a brief was held once carries, and the two a publish
#: writes around a story's copy.
NOT_WRITTEN_BY_A_FILING = (tracker_jobs.PAYLOAD_MARKER_PREFIX,
                           tracker_jobs.STORY_BEGIN_PREFIX,
                           tracker_jobs.STORY_END_PREFIX)


def sync_markers() -> list[str]:
    """Every marker the sync job writes into a body, as `tracker_jobs` declares them.

    The harness's markers it declares, less those a filing does not write. One
    filing writes them all only for a brief carrying every part, under settings
    that name a column for none, since a part a column holds has no marker but
    the kind's. Read from that declaration, so a marker added to it is one a
    publish is required to leave alone without this module being edited.
    """
    found = [marker for marker in tracker_jobs.HARNESS_MARKER_PREFIXES
             if marker not in NOT_WRITTEN_BY_A_FILING]
    assert found and all(found), found
    return found


def publish_through_the_adapter(
        tmp_path: Path, environment: dict, *, key: str, story_id: str,
        document: str, copy: str = AT_ITS_DEFAULTS,
        extra: dict | None = None,
        overrides: dict | None = None) -> conftest.TrackerRun:
    """One run of the adapter's item job carrying a document, whatever it answers.

    `copy` names which settings it runs under, as `settings_of` reads it: the
    adapter's declared defaults, which name no board, or this repository's own
    tracker block. `extra` is whatever this run alone is driven with, which is
    how the fake is broken for one publish rather than for a whole test — the
    same parameter, for the same reason, that the move below takes; and
    `overrides` are settings changed for this run alone.
    """
    question = {"key": key, "story_id": story_id, "document": document}
    return conftest.run_tracker_job(
        ITEM_JOB, question, settings_of(copy, **(overrides or {})),
        {**environment, **(extra or {}), KEY_VARIABLE: key}, cwd=tmp_path)


def an_item_already_filed(tmp_path: Path, environment: dict) -> str:
    """One item filed by the adapter's *sync* job, with its markers on it.

    The item a projection goes onto in this repository is one the filing path
    made, so that is what these are driven against rather than an empty body.
    It is filed under the defaults, which name no board, so the item is on no
    board until something moves it onto one.
    """
    return file_through_the_adapter(
        tmp_path, environment, key="k-1",
        payload={"title": "the parser drops the last token",
                 "body": "what it says", "paths": ["src/parser.py"]})


def test_a_publish_puts_the_projection_on_the_item(tmp_path):
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    projected = item_update.projection(STORY, ARTIFACT)

    result = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY, document=projected)

    assert result.returncode == 0, result.stderr
    body = bodies(ledger)[0]
    begin, end = story_markers(STORY)
    assert projected in body
    assert begin in body and end in body
    # The projection sits between the two markers and nowhere else, so a
    # second publish for the story replaces it rather than adding another.
    assert projected in body.split(begin, 1)[1].split(end, 1)[0]


def test_a_second_publish_for_one_story_replaces_its_projection(tmp_path):
    """Idempotent given the story id: an item that grew a second copy of a
    story each time would be worse than one that had none."""
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    begin, _ = story_markers(STORY)

    first = item_update.projection(STORY, ARTIFACT)
    revised = item_update.projection(
        STORY, ARTIFACT.replace("A thing that was planned", "Planned again"))
    for document in (first, revised):
        result = publish_through_the_adapter(
            tmp_path, environment, key=item, story_id=STORY,
            document=document)
        assert result.returncode == 0, result.stderr

    body = bodies(ledger)[0]
    assert body.count(begin) == 1, body
    assert revised in body
    assert "A thing that was planned" not in body


def test_a_second_storys_projection_lands_beside_the_first(tmp_path):
    """The markers name the story, so one item carries several stories'
    projections side by side rather than one replacing another."""
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    other = f"{STORY}-b"

    for story_id in (STORY, other):
        result = publish_through_the_adapter(
            tmp_path, environment, key=item, story_id=story_id,
            document=item_update.projection(story_id, ARTIFACT))
        assert result.returncode == 0, result.stderr

    body = bodies(ledger)[0]
    for story_id in (STORY, other):
        begin, end = story_markers(story_id)
        assert body.count(begin) == 1, body
        assert body.count(end) == 1, body


def test_a_second_publish_keeps_every_other_storys_block_as_it_was(tmp_path):
    """Replacing one story's block touches no other story's, nor the text the
    filing wrote before the first of them.

    The first story's block is read between its own markers before the second
    story is published and again after a re-publish of the second, so
    "unchanged" is a comparison of what was there rather than a search.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    other = f"{STORY}-b"
    first_begin, first_end = story_markers(STORY)

    for story_id in (STORY, other):
        result = publish_through_the_adapter(
            tmp_path, environment, key=item, story_id=story_id,
            document=item_update.projection(story_id, ARTIFACT))
        assert result.returncode == 0, result.stderr
    before = bodies(ledger)[0]
    block_before = before.split(first_begin, 1)[1].split(first_end, 1)[0]
    assert block_before.strip()

    result = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=other,
        document=item_update.projection(
            other, ARTIFACT.replace("A thing that was planned", "Revised")))
    assert result.returncode == 0, result.stderr

    after = bodies(ledger)[0]
    assert after != before
    assert after.split(first_begin, 1)[1].split(first_end, 1)[0] == block_before
    assert after.split(first_begin, 1)[0] == before.split(first_begin, 1)[0]


def test_publishing_one_document_twice_leaves_the_body_where_it_was(tmp_path):
    """A publish that is repeated changes nothing, so an item that is
    re-published onto does not drift a line at a time."""
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    projected = item_update.projection(STORY, ARTIFACT)

    bodies_seen = []
    for _ in range(3):
        result = publish_through_the_adapter(
            tmp_path, environment, key=item, story_id=STORY,
            document=projected)
        assert result.returncode == 0, result.stderr
        bodies_seen.append(bodies(ledger)[0])

    assert bodies_seen[1] == bodies_seen[2]


def test_the_markers_the_other_two_jobs_depend_on_survive_a_publish(tmp_path):
    """Filing, dedupe and brief fetch keep working over a published item.

    The brief carries every part and is filed at the adapter's defaults, which
    name no board, so every marker a filing writes is on the item. Each is
    asserted to be on the body *before* the publish, and each line carrying
    one to be a line of it still after, so their presence afterwards is the
    publish leaving them alone rather than a search that would have found them
    anywhere.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = file_through_the_adapter(
        tmp_path, environment, key="k-1",
        payload={**a_filed_brief(), "area": "xyzzy-area"})

    before = bodies(ledger)[0].split("\n")
    written = {marker: [line for line in before if marker in line]
               for marker in sync_markers()}
    for marker, lines in written.items():
        assert lines, (marker, before)

    result = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY,
        document=item_update.projection(STORY, ARTIFACT))
    assert result.returncode == 0, result.stderr

    after = bodies(ledger)[0].split("\n")
    for marker, lines in written.items():
        for line in lines:
            assert line in after, (marker, line, after)


def test_the_query_still_finds_an_item_that_was_published_onto(tmp_path):
    """The family, driven end to end: filed by the sync job, published onto by
    the item job, and still found by the query job.

    The control is the same question asked about a path nothing was filed
    against, which is answered rather than found — so "it was found" is the
    dedupe working rather than the query reporting everything.
    """
    environment, _ = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)

    result = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY,
        document=item_update.projection(STORY, ARTIFACT))
    assert result.returncode == 0, result.stderr

    answer = asked_the_adapter(tmp_path, environment, paths=("src/parser.py",))
    unrelated = asked_the_adapter(
        tmp_path, environment, paths=("src/nothing-is-filed-against-this.py",))

    assert answer.answered is True, answer.reason
    assert [one.key for one in answer.items] == [item]
    assert unrelated.answered is True, unrelated.reason
    assert unrelated.items == ()


def test_a_publish_onto_an_item_that_cannot_be_read_publishes_nothing(
        tmp_path):
    """The adapter's own failure path: it exits non-zero and says why, which is
    the whole of what the harness reads back from it."""
    environment, ledger = stub_tracker(tmp_path)
    an_item_already_filed(tmp_path, environment)
    before = bodies(ledger)[0]

    result = publish_through_the_adapter(
        tmp_path, environment, key="https://tracker.invalid/issues/404",
        story_id=STORY, document=item_update.projection(STORY, ARTIFACT))

    assert result.returncode != 0
    assert result.stderr.strip()
    assert bodies(ledger)[0] == before


def test_a_refused_edit_leaves_the_body_as_it_was_and_says_so(tmp_path):
    """The body is rewritten by one edit, so a refused edit changes nothing.

    The fake is told to refuse the edit alone, so the read of the body
    succeeded and the failure is the write's. Its control is the same publish
    with nothing refused, which does change the body — a body that is the same
    afterwards is the refusal rather than a publish that never writes.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    before = bodies(ledger)[0]
    projected = item_update.projection(STORY, ARTIFACT)

    refused = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY, document=projected,
        extra={conftest.TRACKER_FAIL_VARIABLE: conftest.LABEL_ADD_CALL})

    assert refused.returncode != 0
    assert refused.stderr.strip()
    assert bodies(ledger)[0] == before

    accepted = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY, document=projected)
    assert accepted.returncode == 0, accepted.stderr
    assert bodies(ledger)[0] != before


def test_the_projection_travels_on_stdin_and_not_on_the_command_line(tmp_path):
    """A body is never put on gh's command line: the edit hands it over on
    stdin, so no projection is long or sensitive enough to meet an argument
    limit or a process listing.

    The control is the recorded command line itself, which does name the item
    and says where the body comes from — so an argument list that held no
    projection is a list that was read rather than one that was empty.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    projected = item_update.projection(STORY, ARTIFACT)

    result = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY, document=projected)
    assert result.returncode == 0, result.stderr

    edits = conftest.tracker_invocations(ledger, conftest.LABEL_ADD_CALL)
    assert len(edits) == 1, edits
    (argv,) = edits
    assert item in argv, argv
    assert "-" in argv, argv
    assert not any(ARTIFACT.strip() in word or projected in word
                   for word in argv), argv


def test_a_publish_reaches_no_board_and_reads_no_field_values(tmp_path):
    """A document alone is a question about the item's body, so the board is
    not asked anything, even where one is configured.

    Run under this repository's own tracker block, which names a board, so the
    absence is the adapter's choice rather than a configuration that had
    nowhere to go. The control is the move below, made under the same
    settings, which does call the board.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    before = project_calls(ledger)

    result = publish_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY, copy=THIS_REPOSITORY,
        document=item_update.projection(STORY, ARTIFACT))
    assert result.returncode == 0, result.stderr
    assert project_calls(ledger) == before

    moved = move_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY,
        status=item_update.IN_PROGRESS)
    assert moved.returncode == 0, moved.stderr
    assert project_calls(ledger) != before


# --------------------------------------------------------------------------
# The same publish, put through the seam
# --------------------------------------------------------------------------


def test_the_seam_publishes_through_the_adapter_a_tracker_block_names(tmp_path):
    """`item_update.publish` with a configuration naming the adapter runs the
    adapter's item job in this process and reads its exit status.

    The fake is named in this process's environment, which is what the seam
    hands the adapter. The projection is read off the item afterwards, between
    the story's own markers.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    projected = item_update.projection(STORY, ARTIFACT)
    begin, end = story_markers(STORY)

    with conftest.tracker_environment(environment):
        answer = item_update.publish(
            item, STORY, projected, conftest.tracker_block(), tmp_path)

    assert answer.published is True, answer.reason
    assert projected in bodies(ledger)[0].split(begin, 1)[1].split(end, 1)[0]


def test_the_seam_reports_the_adapters_own_words_when_it_refuses(tmp_path):
    """A refusal by the adapter comes back as a result carrying its reason.

    The item is one the fake does not hold, so the adapter says it could not
    read it; the control is the seam's answer for the item that is held, which
    publishes.
    """
    environment, _ = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    projected = item_update.projection(STORY, ARTIFACT)

    with conftest.tracker_environment(environment):
        refused = item_update.publish(
            "https://tracker.invalid/issues/404", STORY, projected,
            conftest.tracker_block(), tmp_path)
        accepted = item_update.publish(
            item, STORY, projected, conftest.tracker_block(), tmp_path)

    assert refused.published is False
    assert "could not be read" in refused.reason, refused.reason
    assert accepted.published is True, accepted.reason


def test_the_seam_refuses_an_adapter_named_beside_the_item_command(tmp_path):
    """A configuration naming an adapter and the item-update command is
    refused, and nothing is published by either.

    The reason names the command key it found. The control is the command
    alone, which publishes, so the refusal is the pairing rather than a
    command that would not have run anyway.
    """
    questions = tmp_path / "questions"
    command = recording(tmp_path / "fake", questions)
    command_key = {COMMAND_KEY: conftest.fake_command(command)}

    both = item_update.publish(
        ITEM_KEY, STORY, ARTIFACT,
        {**conftest.tracker_block(), **command_key}, tmp_path)

    assert both.published is False
    assert COMMAND_KEY in both.reason, both.reason
    assert questions_asked(questions) == []

    alone = item_update.publish(ITEM_KEY, STORY, ARTIFACT, command_key, tmp_path)
    assert alone.published is True, alone.reason
    assert len(questions_asked(questions)) == 1


# ==========================================================================
# 8. A target publishes from nothing until it says so
# ==========================================================================


def test_a_freshly_initialized_target_publishes_nothing_until_it_says_to(
        initialized):
    """Initializing a target files nothing, asks nothing and publishes
    nothing: a target opts in by naming an adapter or a command, and one that
    has named neither is a target the seam declines to publish from.

    The control is every publish above, which names one and does publish.
    """
    config = harness_config.load_config(initialized)
    assert COMMAND_KEY not in config
    assert tracker.TRACKER_KEY not in config
    assert item_update.publish(
        ITEM_KEY, STORY, ARTIFACT, config, initialized).published is False


# ==========================================================================
# 9. The planning session, driven end to end
# ==========================================================================


@dataclasses.dataclass
class Session:
    """A throwaway target that publishes, and where its publishes are recorded."""

    planning: Planning
    questions: Path
    command: str | None


#: Passed as `command` to build a target that names no item-update command at
#: all, which is a different thing from naming one that fails. The key is left
#: out of the configuration the target is first committed with, rather than
#: removed from it afterwards: the target stands level with its remote from the
#: moment it is built, which is the state `l5-plan`'s base check requires, and a
#: later commit on top of it would leave the session refused for a reason that
#: has nothing to do with publishing.
NAMES_NONE = object()


def a_publishing_target(tmp_path: Path, name: str, *,
                        command: str | object | None = None,
                        answer: dict | None = None,
                        asked: Path | None = None,
                        then: str = "",
                        **settings) -> Session:
    """A target configured to fetch a brief and to publish what it planned.

    The questions directory is created whether or not anything is published, so
    "nothing was published" is an empty directory rather than a missing one.

    `answer` is what the target's filed-query command answers, the brief alone
    where it is not given; `asked`, where it is given, is the directory that
    command records each question it is asked in, which `questions_put_to`
    reads back. `then` is what the recording item command runs once it has
    recorded a question, as `recording` takes it — `REFUSES_A_DOCUMENT`, for
    one — and is read only where the target records its questions.
    """
    questions = tmp_path / f"questions-{name}"
    questions.mkdir()
    item_dir = tmp_path / f"item-{name}"
    recorder = item_dir / "records-the-publish.sh"
    if command is NAMES_NONE:
        invoked = None
    elif command is None:
        invoked = conftest.fake_command(recorder)
    else:
        invoked = command
    planning = asking(
        tmp_path, name,
        answering_command(tmp_path / f"query-{name}",
                          {"brief": a_brief()} if answer is None else answer,
                          recording_to=asked),
        **({} if invoked is None else {COMMAND_KEY: invoked}), **settings)
    if command is None:
        # Written after the target has its remote, and at the path already
        # configured above, so the command can list the remote this session
        # pushes to rather than guessing what it is called.
        assert recording(item_dir, questions, refs_from=planning.remote,
                         then=then) == recorder
    return Session(planning, questions, invoked)


def plan_session(session: Session, harness: Path, *args: str,
                 artifacts=None,
                 reply: bytes | None = None) -> tuple[int, str]:
    """One planning session on a terminal against `session`'s target.

    The default replies are the three a brief-driven session is asked for, in
    the order the script asks them: the workflow confirmation the brief's own
    workflow is put through, the approval the mandate is stamped from, and the
    offer to run what was committed. A session driven some other way passes the
    replies its own path asks for.
    """
    written = artifacts or ((relative_artifact(), planned(ADDING["name"])),)
    return plan_on_a_terminal(
        session.planning, harness, *args,
        reply=reply if reply is not None else CONFIRMS + APPROVES,
        L5_STUB_WRITE=writes(*written))


def reserved_in(output: str) -> str:
    """The id a session reserved, read off the line saying it was reserved.

    Since story-269 that line names the story the way every other line does —
    by its brief first, its number in parentheses, and by the number alone in
    a session with no brief — so the id is not the word after "reserved". It is
    the one word on the line that, its parentheses aside, is a story id as
    `story_ids` spells one; the branch it was reserved as holds the id too, but
    inside a word carrying a `/`, which spells no id.
    """
    line = output.split("l5-plan: reserved ", 1)[1].splitlines()[0]
    words = [word.strip("()") for word in line.split()]
    [reserved] = [word for word in words if story_ids.story_id_of(word) == word]
    return reserved


def artifact_relative(story_id: str) -> str:
    return f".harness/stories/{story_id}.yaml"


def committed_artifact(planning: Planning, story_id: str,
                       at: str = PLANNED_ID) -> str:
    """One artifact as it was committed, read at the revision the plan landed.

    Read out of the commit rather than off the working tree, because what a
    projection must carry is what the run will read.
    """
    repository, revision = planning.planned_in(at)
    result = subprocess.run(
        ["git", "-C", str(repository), "show",
         f"{revision}:{artifact_relative(story_id)}"],
        capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.fixture
def publishing(tmp_path) -> Session:
    return a_publishing_target(tmp_path, "publishes")


def test_a_brief_driven_session_publishes_what_it_committed(
        publishing, planning_harness):
    """One publish, carrying the artifact as committed.

    The artifact the session wrote carried no mandate; the artifact that was
    committed carries the one this process stamped. What was published is
    equal to the projection of the committed text, so the read happens after
    the stamp and after the commit rather than reusing what the session first
    wrote.
    """
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    question = one_publish(publishing.questions)["document"]
    committed = committed_artifact(publishing.planning, PLANNED_ID)
    assert question["key"] == KEY
    assert question["story_id"] == PLANNED_ID
    assert question["document"] == item_update.projection(PLANNED_ID, committed)

    # What was published is the committed artifact and not the text the
    # session wrote: the projection of the one differs from the projection of
    # the other, and it is the committed one that was sent. The mandate is the
    # difference — the session wrote none and the commit carries the one this
    # process stamped — so a publish that had reused the pre-stamp text would
    # be equal to the second of these instead of the first.
    assert f"{plan_mandate.MANDATE_KEY}:" in question["document"]
    assert question["document"] != \
        item_update.projection(PLANNED_ID, planned(ADDING["name"]))


def test_the_publish_carries_a_shortened_copy_and_where_the_pushed_plan_is(
        publishing, planning_harness):
    """Since story-307 the publish also carries what a plan too long for its
    item needs: the revision the push landed at — the commit the remote held
    for the story branch at the moment the command ran, which the recording
    command listed — the artifact's path in the repository, the address the
    push went to as git names it, and the shortened copy.

    The shortened copy opens as the whole projection does, carries the
    description's opening paragraphs, read by the plan's own reader of them,
    and names the path and the revision; the mandate the committed artifact
    carries, which the whole projection is asserted to carry, is not in it.
    """
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    asked = one_publish(publishing.questions)
    question = asked["document"]
    branch = publishing.planning.planned_branch()
    pushed = [line.split("\t")[0] for line in asked["refs"].splitlines()
              if line.endswith(f"\trefs/heads/{branch}")]
    assert pushed, asked["refs"]
    assert question["revision"] == pushed[0]
    assert question["path"] == artifact_relative(PLANNED_ID)
    (remote,) = publishing.planning.git("remote").stdout.split()
    address = publishing.planning.git("remote", "get-url", "--push", remote)
    assert address.returncode == 0, address.stderr
    assert question["push_address"] == address.stdout.strip()

    committed = committed_artifact(publishing.planning, PLANNED_ID)
    opening = own_brief.opening_paragraphs(
        story_coordinator.read_story(committed).parsed)
    assert opening, committed
    shortened = question["shortened"]
    assert shortened.startswith(item_update.projection(PLANNED_ID, ""))
    assert all(paragraph in shortened for paragraph in opening), shortened
    assert question["path"] in shortened and question["revision"] in shortened
    mandate = f"{plan_mandate.MANDATE_KEY}:"
    assert mandate in question["document"]
    assert mandate not in shortened


def test_the_published_key_is_the_one_the_brief_was_fetched_under(
        publishing, planning_harness):
    """The item published onto is the item planned from, in both spellings."""
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    question = one_publish(publishing.questions)
    assert question["document"]["key"] == KEY
    assert question["environment_key"] == KEY


def test_a_planning_session_supplies_the_planned_status(publishing,
                                                        planning_harness):
    """The planned status travels in a question of its own, beside the publish.

    story-127 had the one publish carry the planned token; story-307 separates
    them, so a document that cannot be published never takes the move down
    with it. The publish carries no status, and one status question about the
    planned story, onto the brief's key, says it is planned. The move to
    planning story-231 sends as the session opens is about the id the session
    reserved, which is not the one it wrote, so it is told apart by the story
    it names.
    """
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    the_document_question(one_publish(publishing.questions)["document"])
    assert status_moves_asked(publishing.questions, PLANNED_ID) == [
        {"key": KEY, "story_id": PLANNED_ID, "status": item_update.PLANNED}]


def test_the_publish_happens_after_the_push_landed(publishing,
                                                   planning_harness):
    """No projection ever names a story that exists only in one clone.

    The command recorded what the remote held at the moment it ran, and the
    story branch is among those refs — so the push had landed before the
    publish was made rather than after it.
    """
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    branch = publishing.planning.planned_branch()
    refs = one_publish(publishing.questions)["refs"]
    assert f"refs/heads/{branch}" in refs, refs


def test_the_publish_happens_before_the_run_offer(publishing,
                                                  planning_harness):
    """Done whether or not the developer runs the story now, and said in the
    order it happened: pushed, then published, then offered."""
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    pushed = output.index("l5-plan: pushed ")
    published = output.index(f"({PLANNED_ID}) onto ")
    offered = re.search(r"l5-plan: run .*(now\?|with:)", output)
    assert offered, output
    assert pushed < published < offered.start(), output


def test_a_session_planned_from_request_text_publishes_nothing(
        tmp_path, planning_harness):
    """There is no item to publish onto, so the command is invoked on no path.

    The control is the brief-driven session beside it, on a target built the
    same way, which does publish.
    """
    from_text = a_publishing_target(tmp_path, "from-text")
    status, output = plan_session(
        from_text, planning_harness, "--workflow", ADDING["name"],
        "add a thing", reply=APPROVES)
    assert status == 0, output
    assert questions_asked(from_text.questions) == []

    from_a_brief = a_publishing_target(tmp_path, "from-a-brief")
    status, output = plan_session(from_a_brief, planning_harness,
                                         "--brief", KEY)
    assert status == 0, output
    assert len(publishes_asked(from_a_brief.questions)) == 1


SECOND_ID = "story-901"


def test_a_session_that_wrote_two_artifacts_publishes_each_of_them(
        publishing, planning_harness):
    """Keyed by its own story id, because the item's reader wants to see
    everything that was planned from it."""
    status, output = plan_session(
        publishing, planning_harness, "--brief", KEY,
        artifacts=(
            (relative_artifact(), planned(ADDING["name"])),
            (artifact_relative(SECOND_ID),
             story_text(ADDING["name"], story_id=SECOND_ID, mandate=False)),
        ))
    assert status == 0, output

    asked_for = publishes_asked(publishing.questions)
    assert [one["document"]["story_id"] for one in asked_for] == \
        [PLANNED_ID, SECOND_ID]
    for one in asked_for:
        story_id = one["document"]["story_id"]
        committed = committed_artifact(publishing.planning, story_id)
        assert one["document"]["document"] == \
            item_update.projection(story_id, committed)


def test_a_plan_that_was_rejected_publishes_nothing(publishing,
                                                    planning_harness):
    """Nothing was committed, so there is nothing a projection could name.

    The control is every session above: the same target, the same brief, and an
    approval instead of a rejection, which publishes.
    """
    status, output = plan_session(publishing, planning_harness,
                                         "--brief", KEY,
                                         reply=CONFIRMS + REJECTS)

    assert status != 0, output
    assert publishes_asked(publishing.questions) == []


def test_a_push_that_failed_publishes_nothing(tmp_path, planning_harness):
    """The commit exists in one clone alone, so nothing may name it.

    The remote refuses an update of the story branch and accepts everything
    else, so the reservation and the claim still land and the plan push is what
    comes back rejected.
    """
    session = a_publishing_target(tmp_path, "unpushed")
    branch = story_coordinator.story_branch(
        harness_config.load_config(session.planning.root), PLANNED_ID)
    refuse_updates_of(session.planning.remote, branch)

    status, output = plan_session(session, planning_harness, "--brief", KEY)

    assert status != 0, output
    assert publishes_asked(session.questions) == []
    # The push was what failed, rather than the claim: the claim's ref is on
    # the remote at the base, and the commit the push carried is not.
    refs = remote_refs(session.planning.remote)
    assert refs.get(f"refs/heads/{branch}") == refs["refs/heads/main"], refs
    assert "refusing" in output, output


def test_a_push_that_failed_says_each_item_was_left_and_how_the_branchs_story_catches_up(
        tmp_path, planning_harness):
    """Since story-308 the developer is told what the failed push left
    untold. A session that wrote two plans puts them on one branch, so each
    story has a line saying nothing was copied onto its item and it was not
    moved to planned, and the line of the story the branch is named for alone
    ends with how the board catches up, in the sentence the coordinator
    composes for a plan under this target's configuration.

    The control is the same session over a target built alike whose push
    lands: both plans are published, and nothing of this is said. What the
    sentence says where an adapter is named, and at the approval a run makes,
    `tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py` holds.
    """
    two_plans = ((relative_artifact(), planned(ADDING["name"])),
                 (artifact_relative(SECOND_ID),
                  story_text(ADDING["name"], story_id=SECOND_ID, mandate=False)))
    session = a_publishing_target(tmp_path, "held-back")
    config = harness_config.load_config(session.planning.root)
    branch = story_coordinator.story_branch(config, PLANNED_ID)
    hears = story_coordinator.board_hears_through_reconcile(
        config, branch, status=item_update.PLANNED, copy=True)
    refuse_updates_of(session.planning.remote, branch)

    status, output = plan_session(session, planning_harness, "--brief", KEY,
                                  artifacts=two_plans)

    assert status != 0, output
    assert publishes_asked(session.questions) == []

    def left_untold(printed: str, story_id: str) -> list[str]:
        """The lines naming the story that say its item was not moved to
        planned."""
        return [line for line in printed.splitlines() if f"({story_id})" in line
                and re.search(rf"\bnot\b.*\b{re.escape(item_update.PLANNED)}\b", line)]

    (named_for,) = left_untold(output, PLANNED_ID)
    (beside,) = left_untold(output, SECOND_ID)
    for line in (named_for, beside):
        assert KEY in line and re.search(r"\bcopied\b", line), line
    assert named_for.endswith(hears), named_for
    assert hears not in beside, beside

    landed = a_publishing_target(tmp_path, "not-held-back")
    status, output = plan_session(landed, planning_harness, "--brief", KEY,
                                  artifacts=two_plans)
    assert status == 0, output
    assert len(publishes_asked(landed.questions)) == len(two_plans)
    assert hears not in output, output
    assert left_untold(output, PLANNED_ID) == left_untold(output, SECOND_ID) == [], output


# --------------------------------------------------------------------------
# A publish that failed refuses nothing
# --------------------------------------------------------------------------


#: Every way a publish can fail from inside a planning session. Named here so
#: the parametrization and the builder below cannot disagree about them, which
#: the test after them holds.
FAILING_WAYS = (
    "no command configured",
    "a command that could not be launched",
    "a command that exited non-zero",
    "a command that ran past its bound",
)


def failing_targets(tmp_path: Path) -> dict[str, Session]:
    """A target for every way a publish can fail, each one otherwise ordinary.

    "Unset" is a target that names no command at all, which is why it is built
    without the key rather than pointed somewhere.
    """
    return {
        "no command configured": a_publishing_target(
            tmp_path, "unset", command=NAMES_NONE),
        "a command that could not be launched": a_publishing_target(
            tmp_path, "unlaunchable",
            command=unlaunchable(tmp_path / "nowhere")),
        "a command that exited non-zero": a_publishing_target(
            tmp_path, "refused",
            command=conftest.fake_command(exits(
                tmp_path / "refusing", 3, "the tracker refused it"))),
        "a command that ran past its bound": a_publishing_target(
            tmp_path, "slow",
            command=conftest.fake_command(sleeps_forever(tmp_path / "sleeping")),
            **{TIMEOUT_KEY: str(KILL_BOUND_SECONDS)}),
    }


@pytest.mark.parametrize("way", FAILING_WAYS)
def test_a_publish_that_failed_changes_no_exit_status_and_unwinds_nothing(
        way, tmp_path, planning_harness):
    """A planning session whose work is committed and pushed is never refused
    for a tracker.

    The commit and the push have already landed by the time the command is
    invoked, and neither is reconsidered on its answer: the exit status is the
    one a successful publish leaves, the artifact is on the branch, and the
    branch is on the remote.
    """
    session = failing_targets(tmp_path)[way]

    status, output = plan_session(session, planning_harness, "--brief", KEY)

    assert status == 0, output
    # Each way really did fail to publish, so a zero status above is a failure
    # refusing nothing rather than a way that quietly published after all. Its
    # control is the ordinary session, built the same way and recording one
    # question.
    assert questions_asked(session.questions) == []
    assert session.planning.planned_paths() == [relative_artifact()]
    branch = session.planning.planned_branch()
    refs = remote_refs(session.planning.remote)
    assert f"refs/heads/{branch}" in refs, refs


def test_a_failed_publish_and_a_failed_move_each_print_one_line_naming_the_story_and_the_reason(
        tmp_path, planning_harness):
    """One line for each question, so a failure is legible without being an
    incident and each outcome is told.

    The command refuses every question. Since story-307 an approval asks two,
    the document and then the planned status, so two lines name the planned
    story and carry what the command said: one names the item it was not
    published onto, and one the moment it was not moved to. A developer told
    only that something did not happen cannot tell a tracker that is down
    from a command that is not configured, nor which of the two it was.
    """
    said = "the tracker refused it"
    session = a_publishing_target(
        tmp_path, "one-line",
        command=conftest.fake_command(exits(tmp_path / "refusing", 3, said)))

    status, output = plan_session(session, planning_harness, "--brief", KEY)
    assert status == 0, output

    # Read by the story each line names: since story-231 the same refusing
    # command also refuses the move to planning the session sends as it
    # opens, under the id the session reserved, which is not the one it
    # writes, so that line names a different story.
    reserved = reserved_in(output)
    assert reserved != PLANNED_ID, output
    lines = [line for line in output.splitlines()
             if said in line and f"({PLANNED_ID})" in line]
    assert len(lines) == 2, output
    assert all(KEY in line for line in lines), lines
    moved = [line for line in lines
             if re.search(rf"\b{re.escape(item_update.PLANNED)}\b", line)]
    assert len(moved) == 1, lines
    # Each line carries the seam's own reason for that command — its exit
    # code beside its words — read by asking the seam the same command.
    reason = item_update.publish(KEY, PLANNED_ID, None,
                                 {COMMAND_KEY: session.command}, tmp_path,
                                 item_update.PLANNED).reason
    assert said in reason
    assert all(reason in line for line in lines), (reason, lines)


def test_a_document_the_command_refuses_still_leaves_the_move_to_planned_asked(
        tmp_path, planning_harness):
    """The move to planned is a question of its own, asked whatever the
    publish answered: a command that refuses every document question and
    answers every status one leaves the item moved to planned, and the
    developer is told both outcomes, each on its own line.

    The publish's own failure line is the control that the command did refuse
    the document, so the move it then answered was asked after a refusal
    rather than on a publish that went through.
    """
    session = a_publishing_target(tmp_path, "refuses-the-copy",
                                  then=REFUSES_A_DOCUMENT)

    status, output = plan_session(session, planning_harness, "--brief", KEY)
    assert status == 0, output

    the_document_question(one_publish(session.questions)["document"])
    assert status_moves_asked(session.questions, PLANNED_ID) == [
        {"key": KEY, "story_id": PLANNED_ID, "status": item_update.PLANNED}]
    naming = [line for line in output.splitlines() if f"({PLANNED_ID})" in line]
    refused = [line for line in naming if REFUSES_A_DOCUMENT_SAYING in line]
    assert len(refused) == 1 and KEY in refused[0], output
    told = [line for line in naming
            if re.search(rf"\b{re.escape(item_update.PLANNED)}\b", line)
            and REFUSES_A_DOCUMENT_SAYING not in line]
    assert len(told) == 1, output


def test_the_line_a_successful_publish_prints_says_what_it_is(
        publishing, planning_harness):
    """The control for the failure line above, and the whole of what a
    developer is told on the ordinary path: it was published, it is a copy, and
    the artifact in the repository is what runs."""
    status, output = plan_session(publishing, planning_harness, "--brief", KEY)
    assert status == 0, output

    # The line names the story brief-first, its number in parentheses.
    lines = [line for line in output.splitlines()
             if ": published " in line and f"({PLANNED_ID})" in line]
    assert len(lines) == 1, output
    assert KEY in lines[0]
    assert re.search(r"(?i)copy", lines[0]), lines[0]


# ==========================================================================
# 12. One rule for a field name, and one project for every job
#
# The item job resolves a field name through the rule the sync job resolves
# one through, because there is one rule and one adapter. Where the two compared
# a configured field name against the board's differently, a board titled
# `Status` and a target configuring `status` were the same field for one job and
# different fields for the other.
# ==========================================================================


def move_through_the_adapter(
        tmp_path: Path, environment: dict, *, key: str, story_id: str,
        status: str, copy: str = THIS_REPOSITORY,
        extra: dict | None = None,
        overrides: dict | None = None) -> conftest.TrackerRun:
    """One run of the item job asking for a status and no document.

    A status arriving alone rewrites no body, which is what the two run-time
    moments send, so this is the question the board claims are about. It runs
    under this repository's own tracker block unless `copy` says otherwise,
    because that block names a board; `extra` is what this run alone is driven
    with and `overrides` the settings changed for this run alone.
    """
    question = {"key": key, "story_id": story_id, "status": status}
    return conftest.run_tracker_job(
        ITEM_JOB, question, settings_of(copy, **(overrides or {})),
        {**environment, **(extra or {}), KEY_VARIABLE: key}, cwd=tmp_path)


def the_in_progress_option() -> str:
    """The column this repository's tracker block moves an item to for the
    in-progress token, as the adapter reads it — taken from the reading of the
    block rather than written here, so the move is held to where the block
    says it goes."""
    return THIS_REPOSITORYS_SETTINGS[STATUS_COLUMN_SETTING[item_update.IN_PROGRESS]]


def moved_to(ledger: Path, column: str) -> list[dict]:
    """Every item the board reports in `column` of this target's Status field,
    keyed the way gh keys that field's column."""
    return [one for one in board_items(ledger)
            if one.get(gh_column_key(THIS_TARGETS_STATUS_FIELD)) == column]


def test_the_item_job_resolves_a_field_name_the_board_spells_differently(
        tmp_path):
    """A target configuring `status` against a board titled `Status` moves.

    Where two jobs compared the name differently, the same board and the same
    configuration disagreed depending on which was asking — a filing landed in
    its column and every status move the harness asked for reported a failure.
    One rule is what makes the name the sync job resolves a name the item job
    resolves.

    The board keeps the field name it is seeded with and only the configured
    name is spelled differently, so what resolves the field can only be the
    comparison rather than a board rewritten to suit it. The control is below.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    named = {STATUS_FIELD_SETTING:
             in_a_case_the_board_does_not_use(THIS_TARGETS_STATUS_FIELD)}

    result = move_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY,
        status=item_update.IN_PROGRESS, overrides=named)

    assert result.returncode == 0, result.stderr
    assert board_items(ledger)[0][gh_column_key(THIS_TARGETS_STATUS_FIELD)] == \
        the_in_progress_option()


def test_that_same_move_fails_where_the_field_name_is_matched_verbatim(
        tmp_path, monkeypatch):
    """The control: the item job comparing a field name verbatim.

    The shared rule is replaced, for this drive alone, by an equality against
    the board's own name, and the same drive must then report a field the
    project does not have and move nothing. That "nothing moved" is itself
    controlled: the shipped adapter driven the same way afterwards moves the
    item, and the same read reports it.
    """
    environment, ledger = stub_tracker(tmp_path)
    item = an_item_already_filed(tmp_path, environment)
    named = {STATUS_FIELD_SETTING:
             in_a_case_the_board_does_not_use(THIS_TARGETS_STATUS_FIELD)}
    column = the_in_progress_option()

    with monkeypatch.context() as verbatim:
        verbatim.setattr(github_tracker, "same_field_name",
                         lambda left, right: left == right)
        result = move_through_the_adapter(
            tmp_path, environment, key=item, story_id=STORY,
            status=item_update.IN_PROGRESS, overrides=named)

    assert result.returncode != 0
    assert "no field named" in result.stderr
    # Nothing was moved: the board reports the column the passing case above
    # reaches for no item at all.
    assert moved_to(ledger, column) == []

    shipped = move_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY,
        status=item_update.IN_PROGRESS, overrides=named)
    assert shipped.returncode == 0, shipped.stderr
    assert len(moved_to(ledger, column)) == 1, board_items(ledger)


def test_the_one_project_setting_serves_the_filing_and_the_item_job(tmp_path):
    """The behaviour change a merged declaration produces: the board a filing
    lands on is the board a status move reaches, because both read one setting.

    The two are driven under this repository's own tracker block, and every
    board call either makes is read off the fake: each names the project that
    block declares, and the item ends on that board once and not twice.
    """
    environment, ledger = stub_tracker(tmp_path)
    filed = conftest.run_tracker_job(
        SYNC_JOB, {"key": "k-board", "identity": {"kind": "finding"},
                   "state": "pending",
                   "payload": {"title": "a title", "body": "a body"}},
        settings_of(THIS_REPOSITORY), environment, cwd=tmp_path)
    assert filed.returncode == 0, filed.stderr
    item = filed.stdout.strip().splitlines()[-1]
    board = project_calls(ledger, "item-add")
    assert board, "the filing never reached the board"

    moved = move_through_the_adapter(
        tmp_path, environment, key=item, story_id=STORY,
        status=item_update.IN_PROGRESS)
    assert moved.returncode == 0, moved.stderr

    additions = project_calls(ledger, "item-add")
    assert len(additions) > len(board)
    assert len({tuple(call["argv"][2:5]) for call in additions}) == 1, additions
    assert len(board_items(ledger)) == 1, board_items(ledger)
