"""A merged story's brief is closed: by its tracker's close job, for every story a push to the default branch brought there, through the workflow GitHub's adapter offers.

Closing a brief when its story merged used to be two files this repository
kept for itself, a workflow and a script reading the merged branch's name,
which another repository had to copy by hand, which closed too early when a
story merged into another story's branch, and which closed one brief when a
merge carried several stories. Now closing is a job each tracker adapter
carries out for one brief key; `l5-tracker close --before --after` asks it for
the brief of every story whose plan a push to the default branch brought
there; and GitHub's adapter offers a workflow running that on every push,
which l5-init installs and this repository holds byte for byte.

The subjects, kept apart because they answer different questions:

  * **the close job**, for each shipped adapter against the suite's fake
    `gh` and fake `glab`: an open issue of the repository closed after its
    state is read, an issue already closed left alone, a key naming an issue
    elsewhere left open, closing switched off, a refused close and an
    unreadable state each failing with the tool's words, and nothing else
    written on the issue;
  * **which stories a push brought**, driven through `l5-tracker close` in
    repositories this module builds and commits into: each commit's stories
    directory read from the configuration that commit holds, whatever the
    working tree's configuration names, and the default directory where a
    commit holds none; the story artifacts whose name the later commit's
    directory holds and the earlier commit's does not, so a push that only
    moves the directory brings no story by it, each read through the story
    parser; every outcome on a line naming its story, and which outcomes exit
    non-zero, every other story still attempted; a configuration a commit
    holds that is not UTF-8 text or names no one directory refused naming
    the commit; a commit written as an option handed to no git command as
    one, established from what git was asked; the refusals before anything
    is asked; and the bound each close is held to;
  * **the workflow** GitHub's adapter offers, read from the template the
    adapter declares: its trigger, its guard, its permissions, its two
    checkouts, the harness's taken at the revision the revision variable
    names and from nothing else, the step that fails where no harness was
    checked out, naming both variables — run, in a shell — and the hand-over
    of the push's commits through the environment; this repository's copy
    being what l5-init installs; and what l5-init says of it on installing
    it naming the revision variable.

What the module it replaces asserted of the removed script survives here in
the form the story gives it: the brief recorded at the top level of an
artifact, not a mention inside a block scalar, is the one read; the quiet
paths ask the tracker nothing; the state read asks for the state; the close
carries nothing but the issue; a value the event supplies reaches a command
as data; nothing links a pull request to the issue; and no value this
repository configures is written into the shipped workflow.

Every absence asserted has its control beside it: no call to the tracker
beside a drive that makes one, in the same push wherever the push is read,
and, where a commit of it is refused, in the same push with every commit
readable; nothing
written on an issue beside a copy of the adapter whose close writes a
comment, which the same reading reports; no git command handed an option
beside the same module with its refusal of such a commit taken away, which
the same reading of what git was asked reports; each declaration read off the
template beside the same reader over a copy with it removed; and no
configured value written down beside the same reader over a copy with one
planted.
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import brief_close
import brief_key
import conftest
import git_process
import github_tracker
import gitlab_tracker
import harness_config
import item_update
import tracker
import tracker_jobs

HARNESS_ROOT = conftest.HARNESS_ROOT
L5_TRACKER = HARNESS_ROOT / "scripts" / "l5-tracker"

#: The workflow GitHub's adapter offers, as it declares it: the template it is
#: installed from, and this repository's copy, at the path it is installed to.
OFFERED = github_tracker.CLOSE_WORKFLOW
TEMPLATE = HARNESS_ROOT.joinpath(*OFFERED.template.split("/"))
THIS_REPOSITORYS_COPY = HARNESS_ROOT.joinpath(*OFFERED.installs_to.split("/"))
TEMPLATE_TEXT = TEMPLATE.read_text(encoding="utf-8")

CLOSED, ALREADY_CLOSED = tracker_jobs.CLOSED, tracker_jobs.ALREADY_CLOSED
ELSEWHERE, SWITCHED_OFF = tracker_jobs.ELSEWHERE, tracker_jobs.SWITCHED_OFF
CLOSING = tracker_jobs.CLOSE_MERGED_BRIEFS_KEY


# ==========================================================================
# The close job, for each shipped adapter
# ==========================================================================


@dataclass
class Fake:
    """One shipped adapter and the fake its tool is, holding issues of the
    repository a bare number names, each open or closed."""

    adapter: str
    environment: dict
    ledger: Path

    def ask(self, question, block: dict | None = None, module=None) -> conftest.TrackerRun:
        if self.adapter == github_tracker.NAME:
            settings = conftest.tracker_settings(**(block or {}))
        else:
            settings = conftest.gitlab_settings(**(block or {}))
        return conftest.run_adapter_job(
            module or (github_tracker if self.adapter == github_tracker.NAME
                       else gitlab_tracker),
            tracker.CLOSE, question, settings, self.environment)

    def is_open(self, number: str) -> bool:
        if self.adapter == github_tracker.NAME:
            (issue,) = [one for one in conftest.tracker_ledger(self.ledger)["issues"]
                        if str(one["number"]) == number]
            return issue["state"] == "OPEN"
        return conftest.glab_issue(self.ledger, int(number))["state"] == "opened"

    def issue(self, number: str) -> dict:
        if self.adapter == github_tracker.NAME:
            (issue,) = [one for one in conftest.tracker_ledger(self.ledger)["issues"]
                        if str(one["number"]) == number]
            return {key: issue[key] for key in ("title", "body", "labels")}
        issue = conftest.glab_issue(self.ledger, int(number))
        return {key: issue[key] for key in ("title", "description", "labels")}

    def calls(self) -> list[str]:
        """Every call the fake was made, by name, in order."""
        if self.adapter == github_tracker.NAME:
            return conftest.tracker_attempts(self.ledger)
        return [one["call"] for one in conftest.glab_requests(self.ledger)]

    def reads(self) -> list:
        """Every read of an issue's state, as the fake was asked it."""
        if self.adapter == github_tracker.NAME:
            return conftest.tracker_invocations(self.ledger, conftest.ISSUE_VIEW_CALL)
        return conftest.glab_requests(self.ledger, conftest.GLAB_ISSUE_READ)

    def closes(self) -> list:
        """Every close the fake was asked to make, as it was asked it."""
        if self.adapter == github_tracker.NAME:
            return conftest.tracker_invocations(self.ledger, conftest.ISSUE_CLOSE_CALL)
        return conftest.glab_requests(self.ledger, conftest.GLAB_ISSUE_STATE)

    def refusing(self, which: str) -> "Fake":
        """The same fake told to refuse every state read, or every close."""
        if self.adapter == github_tracker.NAME:
            call = {"read": conftest.ISSUE_VIEW_CALL, "close": conftest.ISSUE_CLOSE_CALL}
            variable = conftest.TRACKER_FAIL_VARIABLE
        else:
            call = {"read": conftest.GLAB_ISSUE_READ, "close": conftest.GLAB_ISSUE_STATE}
            variable = conftest.GLAB_FAIL_VARIABLE
        return Fake(self.adapter, {**self.environment, variable: call[which]}, self.ledger)

    def refusal_words(self, which: str) -> str:
        """What the fake says when it refuses that call."""
        if self.adapter == github_tracker.NAME:
            return {"read": "the stub was told to fail at issue view",
                    "close": "the stub was told to fail at issue close"}[which]
        return {"read": f"{conftest.GLAB_TOLD_TO_REFUSE} {conftest.GLAB_ISSUE_READ}",
                "close": f"{conftest.GLAB_TOLD_TO_REFUSE} {conftest.GLAB_ISSUE_STATE}"}[which]

    def address(self, number: str) -> str:
        """The address of issue `number` of the repository the fake stands for."""
        if self.adapter == github_tracker.NAME:
            return f"{conftest.TRACKER_REPOSITORY}/issues/{number}"
        return conftest.glab_issue_address(int(number))


def seed_github_issues(ledger: Path, *states: str) -> list[str]:
    """Give the fake `gh` one issue per state, GitHub's word for each, and
    answer their numbers as a brief key records them."""
    numbers: list[str] = []

    def give(held: dict) -> None:
        for state in states:
            number = len(held["issues"]) + 1
            held["issues"].append({
                "number": number, "title": f"zzz issue {number}",
                "body": f"zzz the body of issue {number}", "labels": [],
                "url": f"{conftest.TRACKER_REPOSITORY}/issues/{number}",
                "state": state, "stateReason": None})
            numbers.append(str(number))
    conftest.rewrite_tracker_ledger(ledger, give)
    return numbers


def a_fake(adapter: str, tmp_path: Path, *open_or_closed: bool) -> tuple[Fake, list[str]]:
    """The fake for `adapter` holding one issue per flag, open where it is
    true, and their numbers."""
    if adapter == github_tracker.NAME:
        environment, ledger = conftest.fake_tracker(tmp_path / "fake-gh")
        numbers = seed_github_issues(ledger, *("OPEN" if one else "CLOSED"
                                               for one in open_or_closed))
    else:
        environment, ledger = conftest.fake_glab(tmp_path / "fake-glab")
        numbers = [str(conftest.seed_glab_issue(
            ledger, state="opened" if one else "closed")) for one in open_or_closed]
    return Fake(adapter, environment, ledger), numbers


def answered(run: conftest.TrackerRun) -> dict:
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


ADAPTERS = [github_tracker.NAME, gitlab_tracker.NAME]


@pytest.mark.parametrize("adapter", ADAPTERS)
@pytest.mark.parametrize("written", ["a-number", "a-hash-and-a-number"])
def test_a_key_naming_an_open_issue_of_the_repository_closes_it_after_reading_its_state(
        adapter, written, tmp_path):
    """Its state is read, then it is closed, by one close carrying nothing but
    the issue, and nothing else about the issue changes. The answer names the
    key and says it was closed."""
    fake, (number,) = a_fake(adapter, tmp_path, True)
    before = fake.issue(number)
    key = number if written == "a-number" else f"#{number}"

    answer = answered(fake.ask({"key": key}))

    assert answer["key"] == key and answer["outcome"] == CLOSED, answer
    assert not fake.is_open(number)
    assert fake.issue(number) == before
    assert len(fake.reads()) == 1 and len(fake.closes()) == 1
    read, close = fake.reads()[0], fake.closes()[0]
    if adapter == github_tracker.NAME:
        assert read[:3] == ["issue", "view", number], read
        assert read[read.index("--json") + 1] == "state", read
        assert close == ["issue", "close", number], close
        assert fake.calls() == [conftest.ISSUE_VIEW_CALL, conftest.ISSUE_CLOSE_CALL]
    else:
        assert read["endpoint"] == close["endpoint"], (read, close)
        assert read["endpoint"].endswith(f"/issues/{number}"), read
        assert close["method"] == "PUT" and close["body"] == {"state_event": "close"}
        assert [one for one in fake.calls() if one != conftest.GLAB_PROJECT_READ] == \
            [conftest.GLAB_ISSUE_READ, conftest.GLAB_ISSUE_STATE]


#: Each adapter's close call, and the same call writing a comment besides,
#: for a copy of the adapter whose close writes something else on the issue.
COMMENTING = {
    github_tracker.NAME: (github_tracker, 'job.gh(["issue", "close", number])',
                          'job.gh(["issue", "close", number, "--comment", "zzz merged"])'),
    gitlab_tracker.NAME: (gitlab_tracker, '{"state_event": "close"}',
                          '{"state_event": "close", "add_labels": "zzz-merged"}'),
}


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_copy_of_the_adapter_whose_close_writes_more_is_reported_by_the_same_reading(
        adapter, tmp_path):
    """The control for "nothing else is written on the issue" above: a copy of
    the adapter differing only in its close also writing on the issue, driven
    the same way, is reported by the same reading of the call it made."""
    module, old, new = COMMENTING[adapter]
    mutant = conftest.load_mutant(Path(module.__file__), [(old, new)],
                                  name=f"{module.__name__}_writing_more", tmp_path=tmp_path)
    fake, (number,) = a_fake(adapter, tmp_path, True)

    answered(fake.ask({"key": number}, module=mutant))

    (close,) = fake.closes()
    if adapter == github_tracker.NAME:
        assert close != ["issue", "close", number], close
    else:
        assert close["body"] != {"state_event": "close"}, close


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_an_issue_already_closed_is_read_and_left_alone(adapter, tmp_path):
    fake, (number,) = a_fake(adapter, tmp_path, False)
    answer = answered(fake.ask({"key": number}))
    assert answer["outcome"] == ALREADY_CLOSED, answer
    assert len(fake.reads()) == 1
    assert fake.closes() == []
    assert not fake.is_open(number)


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_key_naming_an_issue_by_its_address_is_left_open_and_the_tracker_is_asked_nothing(
        adapter, tmp_path):
    """A brief recorded as an issue's address names an issue elsewhere, and is
    left open — even the address of an issue of this very repository — and
    the tracker is asked nothing. The open issue closed by its number, in the
    first test here, is the control."""
    fake, (number,) = a_fake(adapter, tmp_path, True)
    answer = answered(fake.ask({"key": fake.address(number)}))
    assert answer["outcome"] == ELSEWHERE, answer
    assert fake.is_open(number)
    assert fake.calls() == []


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_closing_switched_off_closes_nothing_and_says_so_while_unset_reads_yes(
        adapter, tmp_path):
    """Written no, nothing is asked and the issue stays open, and the answer
    says closing is switched off. Left unset, the same key closes the issue,
    which is the control: an unset setting reads yes."""
    off = tracker_jobs.CLOSE_OFF
    fake, (number,) = a_fake(adapter, tmp_path / "off", True)
    answer = answered(fake.ask({"key": number}, {CLOSING: off}))
    assert answer["outcome"] == SWITCHED_OFF, answer
    assert fake.is_open(number)
    assert fake.calls() == []

    unset, (other,) = a_fake(adapter, tmp_path / "unset", True)
    assert answered(unset.ask({"key": other}))["outcome"] == CLOSED
    assert not unset.is_open(other)


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_refused_close_fails_the_job_with_the_tools_words_after_one_attempt(
        adapter, tmp_path):
    fake, (number,) = a_fake(adapter, tmp_path, True)
    refusing = fake.refusing("close")
    run = refusing.ask({"key": number})
    assert run.returncode not in (0, None), run
    assert refusing.refusal_words("close") in run.stderr, run.stderr
    assert len(fake.closes()) == 1
    assert fake.is_open(number)


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_state_that_cannot_be_read_fails_the_job_with_the_tools_words_and_closes_nothing(
        adapter, tmp_path):
    """The read is asked again, as every read is, as many times as the
    adapter's declared read attempts, and no close is made."""
    fake, (number,) = a_fake(adapter, tmp_path, True)
    refusing = fake.refusing("read")
    run = refusing.ask({"key": number})
    assert run.returncode not in (0, None), run
    assert refusing.refusal_words("read") in run.stderr, run.stderr
    declared = (github_tracker.ADAPTER if adapter == github_tracker.NAME
                else gitlab_tracker.ADAPTER).defaults()["read_attempts"]
    assert len(fake.reads()) == declared
    assert fake.closes() == []
    assert fake.is_open(number)


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_a_question_naming_no_key_fails_and_asks_the_tracker_nothing(adapter, tmp_path):
    fake, _ = a_fake(adapter, tmp_path, True)
    run = fake.ask({})
    assert run.returncode not in (0, None), run
    assert fake.calls() == []


# ==========================================================================
# Which stories a push brought, through l5-tracker close
# ==========================================================================


#: The stories directory a repository here configures unless its test says
#: otherwise: one this repository does not use, so a story found there was
#: found by reading the configuration.
STORIES = "zzz-plans"

#: The configuration file, by its path from a repository's root as git is
#: handed it, which is the form `committed` takes a path in.
CONFIG_FILE = harness_config.CONFIG_PATH.as_posix()


def configuration(stories: str | None = STORIES, *, block: str | None = None,
                  extra: str = "") -> str:
    """A configuration naming `stories` as its stories directory, or naming
    none where it is None, beside a tracker block, the GitHub adapter's alone
    where none is given."""
    return ((conftest.tracker_block_text() if block is None else block)
            + ("" if stories is None else f"stories_dir: {stories}\n") + extra)


def a_repository(tmp_path: Path, *, block: str | None = None, extra: str = "",
                 name: str = "repository") -> Path:
    """A repository configuring the stories directory above and a tracker
    block, the GitHub adapter's alone where none is given, committed."""
    root = tmp_path / name
    config = root.joinpath(*CONFIG_FILE.split("/"))
    config.parent.mkdir(parents=True)
    config.write_bytes(configuration(block=block, extra=extra).encode("utf-8"))
    (root / "README.md").write_bytes(b"a repository this module built\n")
    conftest.init_repository(root)
    return root


def a_repository_holding_no_configuration(tmp_path: Path,
                                          name: str = "unconfigured") -> Path:
    """A repository whose first commit holds no configuration at all."""
    root = tmp_path / name
    root.mkdir(parents=True)
    (root / "README.md").write_bytes(b"a repository this module built\n")
    conftest.init_repository(root)
    return root


def in_the_working_tree(root: Path, text: str) -> None:
    """Write `text` as the configuration of the checkout, committing nothing:
    the configuration `l5-tracker` loads, and no commit's."""
    root.joinpath(*CONFIG_FILE.split("/")).write_bytes(text.encode("utf-8"))


def head(root: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                          text=True, check=True).stdout.strip()


def committed(root: Path, files: dict[str, str | bytes], *,
              removed: tuple[str, ...] = ()) -> str:
    """Commit `files`, each by its path from the root, text with Unix line
    endings on every system and bytes exactly as given, with each path of
    `removed` taken out, and answer the commit."""
    for relative, content in files.items():
        path = root.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes)
                         else content.encode("utf-8"))
    for relative in removed:
        root.joinpath(*relative.split("/")).unlink()
    conftest.commit_setup(root, "a commit this module made")
    return head(root)


def plan(story_id: str, stories: str = STORIES) -> str:
    return f"{stories}/{story_id}.yaml"


#: The description every artifact here carries, as the shared sample story
#: writes it, and a second line a decoy adds inside its block scalar.
DESCRIPTION = "    A stand-in story used to exercise the workflow deterministically.\n"


def an_artifact(story_id: str, key: str | None = None, *,
                mentioned: str | None = None) -> str:
    """A story artifact for `story_id`, recording `key` as its brief, and
    mentioning `mentioned` as a brief_key inside its description's block
    scalar, which is prose and no field."""
    text = conftest.STORY.replace(f"id: {conftest.SAMPLE_STORY_ID}", f"id: {story_id}")
    assert DESCRIPTION in text
    if mentioned is not None:
        text = text.replace(DESCRIPTION, DESCRIPTION + f"    {brief_key.FIELD}: "
                            f"{mentioned} is a mention inside the block, not the field.\n")
    if key is not None:
        text += f"{brief_key.FIELD}: {key}\n"
    return text


def close(root: Path, environment: dict, before: str, after: str):
    """`l5-tracker close` run in `root` as a repository's CI runs it."""
    return subprocess.run(
        [sys.executable, str(L5_TRACKER), tracker.CLOSE, f"--before={before}",
         f"--after={after}"], cwd=root, env=environment, capture_output=True,
        text=True, encoding="utf-8")


def lines_naming(done, story_id: str, key: str = "") -> list[str]:
    """The lines `l5-tracker close` printed naming the story, as the harness
    names one."""
    name = brief_key.story_name(story_id, key)
    return [line for line in (done.stdout + done.stderr).splitlines() if name in line]


@pytest.fixture
def github(tmp_path):
    """The fake `gh` holding three open issues, and their numbers."""
    fake, numbers = a_fake(github_tracker.NAME, tmp_path, True, True, True)
    return fake, numbers


def test_a_push_bringing_two_stories_plans_closes_both_briefs_and_names_each_story_once(
        tmp_path, github):
    """A merge carrying several stories closes each one's brief. A story
    whose plan the earlier commit already held is not one the push brought,
    and its brief stays open; so does an artifact under a directory the
    configuration does not name its stories directory."""
    fake, (earlier, first, second) = github
    root = a_repository(tmp_path)
    before = committed(root, {plan("story-801"): an_artifact("story-801", earlier)})
    after = committed(root, {
        plan("story-802"): an_artifact("story-802", first),
        plan("story-803"): an_artifact("story-803", second),
        plan("story-801"): an_artifact("story-801", earlier) + "# edited\n",
        plan("story-809", harness_config.DEFAULT_STORIES_DIR):
            an_artifact("story-809", earlier),
    })

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert not fake.is_open(first) and not fake.is_open(second)
    assert fake.is_open(earlier)
    assert len(lines_naming(done, "story-802", first)) == 1, done.stdout
    assert len(lines_naming(done, "story-803", second)) == 1, done.stdout
    assert lines_naming(done, "story-801", earlier) == []


def test_a_push_bringing_no_plan_closes_nothing_and_asks_the_tracker_nothing(
        tmp_path, github):
    """A merge into another story's branch brings that branch's code and no
    plan to the default branch, so nothing is closed until a later push
    brings the plan. The push bringing two plans, above, is the control."""
    fake, (earlier, _, _) = github
    root = a_repository(tmp_path)
    before = committed(root, {plan("story-801"): an_artifact("story-801", earlier)})
    after = committed(root, {"src/work.py": "print('merged')\n"})

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert fake.calls() == []
    assert fake.is_open(earlier)


def test_the_brief_read_is_the_field_and_not_a_mention_inside_a_block_scalar(
        tmp_path, github):
    """An artifact mentioning one key in its description and recording
    another as its field has the field's brief closed and the mentioned one
    left open; an artifact mentioning a key only in prose records no brief,
    closes nothing and still names its story."""
    fake, (field, mentioned, prose_only) = github
    root = a_repository(tmp_path)
    before = head(root)
    after = committed(root, {
        plan("story-811"): an_artifact("story-811", field, mentioned=mentioned),
        plan("story-812"): an_artifact("story-812", mentioned=prose_only),
    })

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert not fake.is_open(field)
    assert fake.is_open(mentioned) and fake.is_open(prose_only)
    assert len(lines_naming(done, "story-812")) == 1, done.stdout


#: Stories whose outcome is ordinary, each with the key its artifact records,
#: as a function of the fake's numbers, and whether its issue is still open
#: afterwards.
ORDINARY = {
    "records-no-brief": (lambda fake, number: None, True),
    "names-a-brief-elsewhere": (lambda fake, number: fake.address(number), True),
    "finds-its-brief-already-closed": (lambda fake, number: number, False),
}


@pytest.mark.parametrize("case", sorted(ORDINARY))
def test_an_ordinary_outcome_exits_zero_on_a_line_naming_its_story(case, tmp_path):
    record, still_open = ORDINARY[case]
    fake, (number,) = a_fake(github_tracker.NAME, tmp_path,
                             case != "finds-its-brief-already-closed")
    root = a_repository(tmp_path)
    before = head(root)
    key = record(fake, number)
    after = committed(root, {plan("story-821"): an_artifact("story-821", key)})

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert len(lines_naming(done, "story-821", key or "")) == 1, done.stdout
    assert fake.is_open(number) == still_open
    assert fake.closes() == []


def test_closing_switched_off_exits_zero_and_closes_nothing(tmp_path, github):
    fake, (number, _, _) = github
    root = a_repository(tmp_path, block=conftest.tracker_block_text(
        **{CLOSING: tracker_jobs.CLOSE_OFF}))
    before = head(root)
    after = committed(root, {plan("story-831"): an_artifact("story-831", number)})

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert fake.is_open(number)
    assert fake.calls() == []
    assert len(lines_naming(done, "story-831", number)) == 1, done.stdout


def test_an_earlier_commit_of_all_zeros_is_a_branchs_first_push_and_closes_nothing(
        tmp_path, github):
    """The push made the branch, so no story is read as merged by it, though
    the later commit holds a plan. The push bringing two plans is the
    control."""
    fake, (number, _, _) = github
    root = a_repository(tmp_path)
    after = committed(root, {plan("story-841"): an_artifact("story-841", number)})

    done = close(root, fake.environment, "0" * len(after), after)

    assert done.returncode == 0, done.stderr
    assert fake.calls() == []
    assert fake.is_open(number)


#: Stories that fail the command, each made the first of two stories a push
#: brings: how the first story's artifact or the fake is made to fail it.
FAILING = ["a-refused-close", "a-state-that-cannot-be-read",
           "an-artifact-that-is-no-story"]


@pytest.mark.parametrize("case", FAILING)
def test_a_story_that_fails_exits_non_zero_after_every_other_story_was_attempted(
        case, tmp_path, github):
    """The second story's brief is still closed, each story is named on its
    own line, and the first story's brief is still open."""
    fake, (first, second, _) = github
    environment = dict(fake.environment)
    attempts = github_tracker.ADAPTER.defaults()["read_attempts"]
    if case == "a-refused-close":
        environment[conftest.TRACKER_FAIL_VARIABLE] = (
            f"{conftest.ISSUE_CLOSE_CALL}{conftest.TRACKER_REFUSAL_SEPARATOR}1")
    elif case == "a-state-that-cannot-be-read":
        environment[conftest.TRACKER_FAIL_VARIABLE] = (
            f"{conftest.ISSUE_VIEW_CALL}{conftest.TRACKER_REFUSAL_SEPARATOR}{attempts}")
    artifact = ("tasks:\n  - an artifact carrying no story\n"
                if case == "an-artifact-that-is-no-story"
                else an_artifact("story-851", first))
    root = a_repository(tmp_path)
    before = head(root)
    after = committed(root, {plan("story-851"): artifact,
                             plan("story-852"): an_artifact("story-852", second)})

    done = close(root, environment, before, after)

    assert done.returncode != 0, done.stdout
    assert fake.is_open(first)
    assert not fake.is_open(second)
    named = [line for line in (done.stdout + done.stderr).splitlines()
             if "story-851" in line]
    assert len(named) == 1, done.stderr
    assert len(lines_naming(done, "story-852", second)) == 1, done.stdout


#: Commits git cannot read, among them one written as shell would run it and
#: one written as an option: each reaches git as data, if at all.
UNREADABLE = {
    "a-commit-git-does-not-hold": "0123abcd" * 5,
    "a-commit-written-as-shell": "$(touch zzz-ran)",
    "a-commit-written-as-an-option": "--output=zzz-ran",
}


@pytest.mark.parametrize("which", ["before", "after"])
@pytest.mark.parametrize("case", sorted(UNREADABLE))
def test_a_commit_git_cannot_read_exits_non_zero_closes_nothing_and_runs_nothing(
        case, which, tmp_path, github):
    fake, (number, _, _) = github
    root = a_repository(tmp_path)
    before = head(root)
    after = committed(root, {plan("story-861"): an_artifact("story-861", number)})
    commits = {"before": before, "after": after, which: UNREADABLE[case]}

    done = close(root, fake.environment, commits["before"], commits["after"])

    assert done.returncode != 0, done.stdout
    assert fake.closes() == []
    assert fake.is_open(number)
    assert not (root / "zzz-ran").exists()


#: Stories directories none of these repositories starts with: one a push
#: moves the stories directory to, and a third one only the working tree's
#: configuration names.
MOVED_TO = "zzz-moved/plans"
THIRD = "zzz-third"


def test_a_push_that_moves_the_stories_directory_brings_only_the_story_new_to_it(
        tmp_path, github):
    """The earlier commit's configuration names one directory holding a
    story's plan, and the later commit's names another holding a plan of the
    same name: that story was not brought, so its brief is not asked about
    and stays open. A story whose plan first appears in the later commit's
    directory in the same push has its brief closed, which is the control."""
    fake, (moved, landed, _) = github
    root = a_repository(tmp_path)
    before = committed(root, {plan("story-901"): an_artifact("story-901", moved)})
    after = committed(root, {
        CONFIG_FILE: configuration(MOVED_TO),
        plan("story-901", MOVED_TO): an_artifact("story-901", moved),
        plan("story-902", MOVED_TO): an_artifact("story-902", landed),
    }, removed=(plan("story-901"),))

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert not fake.is_open(landed)
    assert len(lines_naming(done, "story-902", landed)) == 1, done.stdout
    assert fake.is_open(moved)
    assert lines_naming(done, "story-901", moved) == []
    # The one state read is the landed story's, whose brief it closed.
    assert len(fake.reads()) == 1 and len(fake.closes()) == 1


def test_each_commits_stories_are_read_from_its_own_configuration_whatever_the_working_tree_names(
        tmp_path, github):
    """The working tree's configuration names a third directory, which holds
    a plan only the later commit has: the push's stories are still read from
    the directory both commits' configurations name, so the plan new there
    has its brief closed, the plan both commits hold does not, and the plan
    in the third directory is not brought."""
    fake, (earlier, configured, third) = github
    root = a_repository(tmp_path)
    before = committed(root, {plan("story-911"): an_artifact("story-911", earlier)})
    after = committed(root, {
        plan("story-912"): an_artifact("story-912", configured),
        plan("story-913", THIRD): an_artifact("story-913", third),
    })
    in_the_working_tree(root, configuration(THIRD))

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert not fake.is_open(configured)
    assert len(lines_naming(done, "story-912", configured)) == 1, done.stdout
    assert fake.is_open(earlier) and fake.is_open(third)
    assert lines_naming(done, "story-911", earlier) == []
    assert lines_naming(done, "story-913", third) == []


@pytest.mark.parametrize("holding_none", ["the-earlier", "the-later"])
def test_a_commit_holding_no_configuration_reads_as_naming_the_default_stories_directory(
        holding_none, tmp_path, github):
    """One commit holds no configuration and the other one naming no stories
    directory, while the working tree's names a third directory holding a
    plan only the later commit has. A plan the default directory holds at
    both commits was not brought and its brief stays open; a plan new to the
    default directory has its brief closed; the plan in the third directory
    is not brought."""
    fake, (earlier, landed, third) = github
    default = harness_config.DEFAULT_STORIES_DIR
    naming_none = configuration(None)
    root = a_repository_holding_no_configuration(tmp_path)
    new = {plan("story-922", default): an_artifact("story-922", landed),
           plan("story-923", THIRD): an_artifact("story-923", third)}
    if holding_none == "the-earlier":
        before = committed(root, {plan("story-921", default):
                                  an_artifact("story-921", earlier)})
        after = committed(root, {CONFIG_FILE: naming_none, **new})
    else:
        before = committed(root, {CONFIG_FILE: naming_none,
                                  plan("story-921", default):
                                  an_artifact("story-921", earlier)})
        after = committed(root, new, removed=(CONFIG_FILE,))
    in_the_working_tree(root, configuration(THIRD))

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert not fake.is_open(landed)
    assert len(lines_naming(done, "story-922", landed)) == 1, done.stdout
    assert fake.is_open(earlier) and fake.is_open(third)
    assert lines_naming(done, "story-921", earlier) == []
    assert lines_naming(done, "story-923", third) == []


#: Configurations a commit may hold that the command refuses, each as the
#: bytes committed beside words its refusal carries to say why: one that is
#: not UTF-8 text, and two naming as the stories directory something that is
#: not one directory.
REFUSED_AT_A_COMMIT = {
    "not-utf-8-text": (
        configuration().encode("utf-8") + b"# \xff\xfe is no UTF-8\n",
        "not UTF-8"),
    "a-list-of-directories": (
        configuration(None, extra="stories_dir:\n  - zzz-a\n  - zzz-b\n").encode("utf-8"),
        "not one directory"),
    "a-block": (
        configuration(None, extra="stories_dir:\n  zzz-a: zzz-b\n").encode("utf-8"),
        "not one directory"),
}


@pytest.mark.parametrize("which", ["before", "after"])
@pytest.mark.parametrize("case", sorted(REFUSED_AT_A_COMMIT))
def test_a_configuration_a_commit_holds_that_cannot_be_read_fails_naming_the_commit_and_closes_nothing(
        case, which, tmp_path, github):
    """The command exits non-zero naming the commit whose configuration it
    could not read and saying why, and asks the tracker nothing, so the brief
    of the story the push brings stays open, while the working tree's
    configuration is readable. The same push with that commit's configuration
    readable closes the brief, which is the control."""
    fake, (number, _, _) = github
    held, why = REFUSED_AT_A_COMMIT[case]

    def push(name: str, held: bytes) -> tuple[Path, str, str]:
        root = a_repository(tmp_path, name=name)
        story = {plan("story-931"): an_artifact("story-931", number)}
        if which == "before":
            before = committed(root, {CONFIG_FILE: held})
            after = committed(root, {CONFIG_FILE: configuration(), **story})
        else:
            before = head(root)
            after = committed(root, {CONFIG_FILE: held, **story})
            in_the_working_tree(root, configuration())
        return root, before, after

    root, before, after = push("refused", held)
    done = close(root, fake.environment, before, after)

    assert done.returncode != 0, done.stdout
    assert {"before": before, "after": after}[which] in done.stderr, done.stderr
    assert why in done.stderr, done.stderr
    assert fake.calls() == []
    assert fake.is_open(number)

    readable = push("readable", configuration().encode("utf-8"))
    control = close(readable[0], fake.environment, *readable[1:])
    assert control.returncode == 0, control.stderr
    assert not fake.is_open(number)


#: A commit written as an option git would act on.
AN_OPTION = "--output=zzz-ran"


def handed_as_an_option(argv: list[str], commit: str) -> bool:
    """Whether git's arguments hand it a word beginning with `commit` where
    git reads options: before any `--` or `--end-of-options` ending them."""
    for word in argv[1:]:
        if word in ("--", "--end-of-options"):
            return False
        if word.startswith(commit):
            return True
    return False


def git_asked(monkeypatch) -> list[list[str]]:
    """Every git command started in this process from here on, as the
    arguments it was started with, each still started as it was asked."""
    asked: list[list[str]] = []
    started = subprocess.run

    def watching(argv, *args, **kwargs):
        words = [str(word) for word in argv] if isinstance(argv, (list, tuple)) else []
        if words[:1] == [git_process.GIT]:
            asked.append(words)
        return started(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", watching)
    return asked


def closed_in_this_process(root: Path, fake: Fake, before: str, after: str) -> int:
    """`brief_close.close` for the push, run in this process so what git is
    asked can be watched, with the checkout's configuration and the fake's
    environment, as `l5-tracker close` runs it."""
    with conftest.tracker_environment(fake.environment):
        return brief_close.close(root, harness_config.load_config(root), before, after,
                                 harness_root=HARNESS_ROOT, out=io.StringIO(),
                                 err=io.StringIO())


@pytest.mark.parametrize("which", ["before", "after"])
def test_a_commit_written_as_an_option_reaches_no_git_command_as_an_option(
        which, tmp_path, monkeypatch, github):
    """Established from what git was asked: no git command started while the
    push is read is handed the commit where git reads options, at either
    commit, and the command fails, closing nothing. The controls: the same
    module with its refusal of such a commit taken away hands git the commit
    as an option, which the same reading of what git was asked reports; and
    the push read from its own two commits closes the brief."""
    fake, (number, _, _) = github
    root = a_repository(tmp_path)
    before = head(root)
    after = committed(root, {plan("story-941"): an_artifact("story-941", number)})
    commits = {"before": before, "after": after, which: AN_OPTION}
    asked = git_asked(monkeypatch)

    code = closed_in_this_process(root, fake, commits["before"], commits["after"])

    assert code != 0
    assert [argv for argv in asked if handed_as_an_option(argv, AN_OPTION)] == []
    assert fake.closes() == []
    assert fake.is_open(number)

    with monkeypatch.context() as unguarded:
        unguarded.setattr(brief_close, "_guarded", lambda commit: commit)
        assert closed_in_this_process(root, fake, commits["before"],
                                      commits["after"]) != 0
    assert [argv for argv in asked if handed_as_an_option(argv, AN_OPTION)], asked
    assert fake.is_open(number)

    assert closed_in_this_process(root, fake, before, after) == 0
    assert not fake.is_open(number)


def test_a_gitlab_repository_closes_its_brief_through_its_own_adapter(tmp_path):
    fake, (number,) = a_fake(gitlab_tracker.NAME, tmp_path, True)
    root = a_repository(tmp_path, block=conftest.gitlab_block_text())
    before = head(root)
    after = committed(root, {plan("story-871"): an_artifact("story-871", number)})

    done = close(root, fake.environment, before, after)

    assert done.returncode == 0, done.stderr
    assert not fake.is_open(number)
    assert len(lines_naming(done, "story-871", number)) == 1, done.stdout


#: Configurations `l5-tracker close` refuses before anything is asked: one
#: naming no adapter, reaching its tracker through a command key, and one
#: naming the adapter beside a command key, which the seam refuses.
A_COMMAND_KEY = tracker.COMMAND_KEYS[tracker.SYNC]
REFUSED_CONFIGURATIONS = {
    "no-adapter": f"{A_COMMAND_KEY}: zzz-our-sync\n",
    "an-adapter-beside-a-command-key":
        conftest.tracker_block_text() + f"{A_COMMAND_KEY}: zzz-our-sync\n",
}


@pytest.mark.parametrize("case", sorted(REFUSED_CONFIGURATIONS))
def test_l5_tracker_close_is_refused_before_anything_is_asked(case, tmp_path, github):
    """Refused, exiting non-zero, the tracker asked nothing and the brief
    left open; a configuration carrying the seam's problem is refused naming
    the key. The adapter alone closes the same brief, which is the control."""
    fake, (number, _, _) = github
    root = a_repository(tmp_path, block=REFUSED_CONFIGURATIONS[case])
    before = head(root)
    after = committed(root, {plan("story-881"): an_artifact("story-881", number)})

    done = close(root, fake.environment, before, after)

    assert done.returncode != 0, done.stdout
    assert fake.calls() == []
    assert fake.is_open(number)
    if case == "an-adapter-beside-a-command-key":
        assert A_COMMAND_KEY in done.stderr, done.stderr

    alone = a_repository(tmp_path, name="alone")
    alone_before = head(alone)
    alone_after = committed(alone, {plan("story-881"): an_artifact("story-881", number)})
    assert close(alone, fake.environment, alone_before, alone_after).returncode == 0
    assert not fake.is_open(number)


class RecordingCarrier:
    """What carries the close job out, recording the bound each close is
    held to and handing the question on."""

    def __init__(self, carrier, bounds: list):
        self.carrier, self.bounds = carrier, bounds

    def describe(self) -> str:
        return self.carrier.describe()

    def run(self, question, timeout, **options):
        self.bounds.append(timeout)
        return self.carrier.run(question, timeout, **options)


#: A bound this module configures, which nothing declares.
A_BOUND = "7.25"


@pytest.mark.parametrize("configured", [A_BOUND, None], ids=["configured", "unset"])
def test_each_close_is_held_to_the_item_update_bound_or_its_default(
        configured, tmp_path, monkeypatch, github):
    fake, (number, _, _) = github
    extra = "" if configured is None else f"{item_update.TIMEOUT_KEY}: {configured}\n"
    root = a_repository(tmp_path, extra=extra)
    before = head(root)
    after = committed(root, {plan("story-891"): an_artifact("story-891", number)})
    bounds: list = []
    found_by_the_seam = tracker.carrier
    monkeypatch.setattr(tracker, "carrier", lambda config, job: (
        lambda found: (RecordingCarrier(found[0], bounds) if found[0] else None, found[1])
    )(found_by_the_seam(config, job)))

    with conftest.tracker_environment(fake.environment):
        code = brief_close.close(root, harness_config.load_config(root), before, after,
                                 harness_root=HARNESS_ROOT, out=io.StringIO(),
                                 err=io.StringIO())

    assert code == 0
    expected = (item_update.DEFAULT_TIMEOUT_SECONDS if configured is None
                else float(configured))
    assert bounds == [expected]
    assert not fake.is_open(number)


def test_a_bound_that_is_not_a_positive_number_is_refused_before_anything_is_closed(
        tmp_path, github):
    fake, (number, _, _) = github
    root = a_repository(tmp_path, extra=f"{item_update.TIMEOUT_KEY}: zzz-not-a-number\n")
    before = head(root)
    after = committed(root, {plan("story-892"): an_artifact("story-892", number)})

    done = close(root, fake.environment, before, after)

    assert done.returncode != 0, done.stdout
    assert item_update.TIMEOUT_KEY in done.stderr, done.stderr
    assert fake.calls() == []
    assert fake.is_open(number)


# ==========================================================================
# The workflow GitHub's adapter offers
# ==========================================================================
#
# Every reader takes the text as a parameter, so the reader that is silent
# about the template is the one run over a copy with a declaration removed.
# Nothing here is a YAML parser: each reader is confined to the shape the
# template writes.


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def block_under(text: str, key: str) -> dict[str, str]:
    """The `name: value` lines written immediately under a top-level `key:`."""
    found: dict[str, str] = {}
    inside = False
    for line in text.splitlines():
        if re.match(rf"^{re.escape(key)}:\s*$", line):
            inside = True
            continue
        if inside:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[:1].isspace():
                break
            named = re.match(r"^\s+([\w.-]+):\s*(.*)$", line)
            if named:
                found[named.group(1)] = named.group(2).strip()
    return found


def events(text: str) -> list[str]:
    """The events the workflow's `on:` block names."""
    return list(block_under(text, "on"))


def guards(text: str) -> list[str]:
    """Every `if:` condition a job or a step declares."""
    return [line.split(":", 1)[1].strip() for line in text.splitlines()
            if re.match(r"^\s+if:\s", line)]


def permission_blocks(text: str) -> int:
    """How many `permissions:` blocks the workflow declares, anywhere."""
    return sum(1 for line in text.splitlines() if re.match(r"^\s*permissions:", line))


def steps(text: str) -> list[list[str]]:
    """Each step of the workflow's one job, as its lines."""
    lines = text.splitlines()
    (start,) = [index for index, line in enumerate(lines) if line.strip() == "steps:"]
    base = indent(lines[start])
    found: list[list[str]] = []
    depth = None
    for line in lines[start + 1:]:
        if not line.strip():
            continue
        if line.lstrip().startswith("#") and (depth is None or indent(line) <= depth):
            continue
        if indent(line) <= base:
            break
        if line.lstrip().startswith("- ") and depth in (None, indent(line)):
            depth = indent(line)
            found.append([line])
        else:
            found[-1].append(line)
    return found


def value(step: list[str], key: str) -> str | None:
    """The value a step writes after `key:`, on the step's own line or
    beneath it."""
    for line in step:
        found = re.match(rf"^\s*(?:-\s+)?{re.escape(key)}:\s*(.*)$", line)
        if found:
            return found.group(1).strip()
    return None


def script_of(step: list[str]) -> str | None:
    """The command a step runs: its `run:` value, or the block beneath it."""
    for index, line in enumerate(step):
        found = re.match(r"^(\s*)(?:-\s+)?run:\s*(.*)$", line)
        if not found:
            continue
        if found.group(2) not in ("|", ">"):
            return found.group(2)
        beneath = [one for one in step[index + 1:] if indent(one) > indent(line)]
        margin = min(indent(one) for one in beneath)
        return "\n".join(one[margin:] for one in beneath) + "\n"
    return None


def environment_of(step: list[str]) -> dict[str, str]:
    """The `env:` a step declares, by variable."""
    found: dict[str, str] = {}
    for index, line in enumerate(step):
        if re.match(r"^\s*env:\s*$", line):
            for one in step[index + 1:]:
                if indent(one) <= indent(line):
                    break
                named = re.match(r"^\s+([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", one)
                if named:
                    found[named.group(1)] = named.group(2).strip()
    return found


def checkouts(text: str) -> list[list[str]]:
    return [step for step in steps(text)
            if (value(step, "uses") or "").startswith("actions/checkout")]


def the_repositorys_checkout(text: str) -> list[str] | None:
    """The checkout naming no other repository: the pushed repository's own."""
    found = [step for step in checkouts(text) if value(step, "repository") is None]
    return found[0] if len(found) == 1 else None


def the_harness_checkout(text: str) -> list[str] | None:
    found = [step for step in checkouts(text) if value(step, "repository") is not None]
    return found[0] if len(found) == 1 else None


def harness_path(text: str) -> str:
    return value(the_harness_checkout(text), "path")


def revision_variable(text: str) -> str | None:
    """The Actions variable the harness checkout takes its revision from,
    where its revision is that variable's value and nothing else; None
    otherwise."""
    harness = the_harness_checkout(text)
    written = (value(harness, "ref") if harness else None) or ""
    found = re.fullmatch(r"\$\{\{\s*vars\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}", written)
    return found.group(1) if found else None


def entry_point(text: str) -> str:
    """The harness's entry point, as the workflow reaches it in its checkout."""
    return f"{harness_path(text)}/{github_tracker.HARNESS_ENTRY_POINT}"


def the_close_step(text: str) -> list[str] | None:
    found = [step for step in steps(text)
             if re.search(rf"{re.escape(entry_point(text))}\s+{tracker.CLOSE}\b",
                          script_of(step) or "")]
    return found[0] if len(found) == 1 else None


def handed_over(text: str) -> dict[str, str]:
    """For each of the push's two commits, the variable the close step puts it
    in and hands `l5-tracker close` as data; empty where it is not."""
    step = the_close_step(text)
    if step is None:
        return {}
    script = script_of(step)
    found = {}
    for flag, payload in (("before", "github.event.before"), ("after", "github.event.after")):
        variables = [name for name, written in environment_of(step).items()
                     if re.fullmatch(rf"\$\{{\{{\s*{re.escape(payload)}\s*\}}\}}", written)]
        if len(variables) == 1 and re.search(
                rf'--{flag}\s+"\${variables[0]}"', script):
            found[flag] = variables[0]
    return found


def interpolating_commands(text: str) -> list[str]:
    """Every command a step runs that an expression is interpolated into."""
    return [script for script in map(script_of, steps(text))
            if script is not None and "${{" in script]


def test_the_workflow_runs_on_a_push_and_nothing_else():
    assert events(TEMPLATE_TEXT) == ["push"]


def test_its_job_runs_only_for_a_push_to_the_repositorys_default_branch():
    """One guard, holding the pushed ref equal to the default branch's: a
    story merged into another story's branch runs nothing."""
    (guard,) = guards(TEMPLATE_TEXT)
    compared = re.fullmatch(r"github\.ref\s*==\s*(?P<branch>.+)", guard)
    assert compared, guard
    assert "github.event.repository.default_branch" in compared["branch"], guard
    assert "refs/heads/" in compared["branch"], guard


def test_it_asks_for_reading_contents_and_writing_issues_and_no_other_permission():
    assert block_under(TEMPLATE_TEXT, "permissions") == {"contents": "read",
                                                         "issues": "write"}
    assert permission_blocks(TEMPLATE_TEXT) == 1


def test_it_checks_the_repository_out_at_the_pushed_commit_with_its_whole_history():
    """So the push's earlier commit can be read as well."""
    own = the_repositorys_checkout(TEMPLATE_TEXT)
    assert own is not None
    assert value(own, "fetch-depth") == "0"
    assert value(own, "ref") == "${{ github.sha }}"


def test_it_checks_the_harness_out_from_the_variable_or_the_repository_itself():
    """From the repository the Actions variable names, else this repository;
    with the secret where it is set, else the job's own token."""
    harness = the_harness_checkout(TEMPLATE_TEXT)
    assert harness is not None
    repository = value(harness, "repository")
    assert f"vars.{github_tracker.HARNESS_REPOSITORY_VARIABLE}" in repository
    assert re.search(r"\|\|\s*github\.repository\b", repository), repository
    token = value(harness, "token")
    assert f"secrets.{github_tracker.HARNESS_TOKEN_SECRET}" in token
    assert re.search(r"\|\|\s*github\.token\b", token), token
    assert harness_path(TEMPLATE_TEXT)


def test_it_checks_the_harness_out_at_the_revision_the_variable_names_and_from_nothing_else():
    """The harness checkout's revision is the revision variable's value
    alone, with no fallback beside it, so with the variable unset the
    checkout is handed no revision. The reader's control is among the
    removals below."""
    assert revision_variable(TEMPLATE_TEXT) == github_tracker.HARNESS_REF_VARIABLE


def test_where_the_harness_checkout_holds_no_entry_point_a_step_fails_naming_the_variable(
        tmp_path):
    """The step checking the harness was checked out, run in a shell: in a
    directory without the harness's entry point it fails, saying to set the
    repository variable and naming the revision variable, since a revision
    holding no entry point is another way to reach it; with the entry point,
    it passes."""
    checking = [step for step in steps(TEMPLATE_TEXT)
                if entry_point(TEMPLATE_TEXT) in (script_of(step) or "")
                and step != the_close_step(TEMPLATE_TEXT)]
    assert len(checking) == 1, checking
    script = tmp_path / "check.sh"
    script.write_bytes(script_of(checking[0]).encode("utf-8"))
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    missing = subprocess.run(conftest.shell_argv(script), cwd=workspace,
                             capture_output=True, text=True)
    assert missing.returncode != 0
    assert github_tracker.HARNESS_REPOSITORY_VARIABLE in missing.stdout + missing.stderr
    assert github_tracker.HARNESS_REF_VARIABLE in missing.stdout + missing.stderr

    present = workspace.joinpath(*entry_point(TEMPLATE_TEXT).split("/"))
    present.parent.mkdir(parents=True)
    present.write_text("# the harness's entry point\n", encoding="utf-8")
    passing = subprocess.run(conftest.shell_argv(script), cwd=workspace,
                             capture_output=True, text=True)
    assert passing.returncode == 0, passing.stdout + passing.stderr


def test_it_hands_the_pushs_commits_to_l5_tracker_close_through_the_environment():
    """Each commit reaches the command as the value of a variable, and no
    command the workflow runs has an expression interpolated into it. The
    entry point it runs is the harness's own, which starts by itself, since
    the workflow names no interpreter. The control is below."""
    assert set(handed_over(TEMPLATE_TEXT)) == {"before", "after"}
    assert interpolating_commands(TEMPLATE_TEXT) == []
    entry = HARNESS_ROOT.joinpath(*github_tracker.HARNESS_ENTRY_POINT.split("/"))
    assert entry.is_file() and os.access(entry, os.X_OK)
    assert entry.read_text(encoding="utf-8").startswith("#!")


def test_the_same_readers_report_a_copy_interpolating_the_commits_into_the_command():
    """The control for the hand-over: a copy with the environment entries
    removed and the commits interpolated straight into the command, the form
    the template's comment warns against, is reported by both readers."""
    variables = handed_over(TEMPLATE_TEXT)
    interpolated = TEMPLATE_TEXT
    for flag, variable in variables.items():
        interpolated = interpolated.replace(f'"${variable}"',
                                            "${{ github.event.%s }}" % flag)
        interpolated = re.sub(rf"(?m)^\s+{variable}:.*\n", "", interpolated)
    assert interpolated != TEMPLATE_TEXT
    assert handed_over(interpolated) == {}
    assert interpolating_commands(interpolated)


#: Each declaration the template makes, a rewriting of it removing exactly
#: that one, and the reader that must then report it gone.
REMOVALS = {
    "the-push-trigger": (r"(?m)^  push:.*\n", events),
    "the-default-branch-guard": (r"(?m)^\s+if:.*\n", guards),
    "the-issues-permission": (r"(?m)^\s+issues:\s*write\s*\n",
                              lambda text: block_under(text, "permissions").get("issues")),
    "the-whole-history": (r"(?m)^\s+fetch-depth:.*\n",
                          lambda text: value(the_repositorys_checkout(text), "fetch-depth")),
    "the-harness-repository": (r"(?m)^\s+repository:.*\n", the_harness_checkout),
    "the-harness-revision": (
        rf"(?m)^\s+ref:.*\bvars\.{re.escape(github_tracker.HARNESS_REF_VARIABLE)}\b.*\n",
        revision_variable),
}


@pytest.mark.parametrize("case", sorted(REMOVALS))
def test_each_reader_reports_its_declaration_gone_from_a_copy(case):
    removing, reader = REMOVALS[case]
    stripped = re.sub(removing, "", TEMPLATE_TEXT)
    assert stripped != TEMPLATE_TEXT, case
    assert reader(TEMPLATE_TEXT), case
    assert not reader(stripped), case


def test_a_copy_asking_for_one_more_permission_is_reported():
    """The control for "no other permission": the same reader over a copy
    asking for one more reports it."""
    asking = TEMPLATE_TEXT.replace("  issues: write\n",
                                   "  issues: write\n  pull-requests: write\n")
    assert asking != TEMPLATE_TEXT
    assert block_under(asking, "permissions") != block_under(TEMPLATE_TEXT, "permissions")


#: What would link a pull request to the issue: a comment on it, an edit to
#: its body, or a closing keyword naming it. A linked pull request drives the
#: board card's Status and fights the harness's own moves while it is open.
LINKING = (
    re.compile(r"--comment\b"),
    re.compile(r"--body(-file)?\b"),
    re.compile(r"(?i)\b(clos(e|es|ed)|fix(e[sd])?|resolv(e|es|ed))\s+#\d"),
)


def linking_lines(text: str) -> list[str]:
    return [line for line in text.splitlines()
            if any(pattern.search(line) for pattern in LINKING)]


def test_the_workflow_links_no_pull_request_to_an_issue():
    assert linking_lines(TEMPLATE_TEXT) == []


@pytest.mark.parametrize("planted", [
    pytest.param("        run: gh issue close 14 --comment done\n", id="a-comment"),
    pytest.param("        run: gh issue edit 14 --body-file x\n", id="a-body-edit"),
    pytest.param("# closes #14 when this merges\n", id="a-closing-keyword"),
])
def test_the_same_scan_reports_a_link_planted_in_the_workflow(planted):
    assert linking_lines(TEMPLATE_TEXT + planted) == [planted.rstrip("\n")]


#: The settings whose values this repository configures and the workflow
#: must not write a second time: where its stories are, and how its story
#: branches are named.
CONFIGURED_KEYS = ("stories_dir", "branch_prefix")
THIS_REPOSITORYS_CONFIG = conftest.repository_config()


def writing_down(text: str, written: str) -> list[str]:
    return [line for line in text.splitlines() if written in line]


@pytest.mark.parametrize("key", CONFIGURED_KEYS)
def test_the_workflow_writes_down_no_value_this_repository_configures(key):
    """It reads the stories a push brought through l5-tracker close, which
    reads the configuration, so no configured value is written into it."""
    configured = THIS_REPOSITORYS_CONFIG.get(key)
    assert isinstance(configured, str) and configured.strip(), key
    assert writing_down(TEMPLATE_TEXT, configured) == [], key


@pytest.mark.parametrize("key", CONFIGURED_KEYS)
def test_the_same_reader_reports_a_configured_value_planted_in_a_copy(key):
    configured = THIS_REPOSITORYS_CONFIG[key]
    planted = f"        # {key} is {configured}"
    assert writing_down(TEMPLATE_TEXT + planted + "\n", configured) == [planted]


def test_this_repository_holds_the_workflow_exactly_as_l5_init_installs_it(tmp_path):
    """A repository l5-init sets up with GitHub's adapter gets the workflow
    at the path the adapter declares, byte for byte the template, and this
    repository's copy at that path is the same bytes."""
    environment, _ = conftest.fake_tracker(tmp_path / "fake")
    target = tmp_path / "target"
    done = conftest.initialise(target, "--tracker", github_tracker.NAME, env=environment)
    assert done.returncode == 0, done.stderr
    installed = target.joinpath(*OFFERED.installs_to.split("/"))
    assert installed.read_bytes() == TEMPLATE.read_bytes()
    assert THIS_REPOSITORYS_COPY.read_bytes() == TEMPLATE.read_bytes()


def test_installing_the_workflow_in_a_repository_that_is_not_the_harness_l5_init_names_the_revision_variable(
        tmp_path):
    """What l5-init says of the workflow it installs is what the adapter
    declares the workflow needs, and that names the revision variable."""
    environment, _ = conftest.fake_tracker(tmp_path / "fake")
    target = tmp_path / "target"
    done = conftest.initialise(target, "--tracker", github_tracker.NAME, env=environment)
    assert done.returncode == 0, done.stderr
    assert not target.joinpath(*OFFERED.needs_nothing_where.split("/")).exists()
    assert target.joinpath(*OFFERED.installs_to.split("/")).is_file()
    assert github_tracker.HARNESS_REF_VARIABLE in OFFERED.needs
    assert OFFERED.needs in done.stdout, done.stdout
