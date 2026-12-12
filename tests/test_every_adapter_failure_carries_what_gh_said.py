"""Every job of the GitHub adapter fails in its own terms, carrying what gh said.

The adapter reaches GitHub only through gh, so when a job cannot do what it
was asked, the words gh printed are the one account of why a person reading
the failure gets. These tests hold what follows of every job — filing a brief,
the dedupe question, the fetch, publishing onto an item, recording a pass and
looking one up:

  * **a refusal carries a bounded tail of gh's words.** gh's stderr is far
    longer than the adapter's tail bound, and the job's failure carries its
    end and not its beginning; a short refusal is carried whole, which is the
    control showing the first case's missing beginning is the bound at work
    rather than words that never arrived.
  * **a job held past its bound at its first call answers as a command
    stopped at it.** The fake is told to sleep far past the job's bound at
    the job's first call, and the job comes back stopped at its bound rather
    than with an exit status.
  * **an absent gh fails the job.** The command named in gh's place names a
    program that does not exist, and the job fails, saying so, rather than
    answering as though GitHub had been reached.

Every job is run in this process, against the fake `gh` conftest writes or
against a stand-in for the adapter's one service seam, so each runs on every
system.
"""
from __future__ import annotations

import pytest

import command_words
import conftest
import github_tracker
import launching
import tracker
from conftest import KILL_BOUND_SECONDS, LONGER_THAN_ANY_BOUND

#: A repository, a commit and a tree this module names for itself.
REPOSITORY = "an-owner/a-repository"
COMMIT = "c0ffee"
TREE = "abc123"

#: One question for each job, and the first gh call that job makes — the one
#: the fake is told to sleep at for the bound case.
QUESTIONS = {
    "sync": (tracker.SYNC, {"key": "k-1", "payload": {"title": "t", "body": "b"}},
             conftest.ISSUE_LIST_CALL),
    "dedupe": (tracker.QUERY, {"paths": ["src/a.py"]}, conftest.ISSUE_LIST_CALL),
    "fetch": (tracker.QUERY, {"key": "1"}, conftest.ISSUE_VIEW_CALL),
    "item": (tracker.ITEM, {"key": "1", "story_id": "story-1", "document": "d"},
             conftest.ISSUE_VIEW_CALL),
    "pass": (tracker.PASS, {"commit": COMMIT, "tree": TREE, "repo": REPOSITORY},
             conftest.STATUS_CREATE_CALL),
    "lookup": (tracker.LOOKUP, {"commits": [COMMIT], "tree": TREE,
                                "repo": REPOSITORY},
               conftest.STATUS_READ_CALL),
}

#: What gh says when it refuses: a beginning, far more than the adapter's tail
#: bound in between, and an end — each marked, so which part a failure carries
#: is read off it.
BEGINNING = "gh-refusal-begins-here"
ENDING = "gh-refusal-ends-here"
LONG_REFUSAL = (BEGINNING + " " + "x" * (github_tracker.ERROR_TAIL_LENGTH * 2)
                + " " + ENDING)
SHORT_REFUSAL = f"{BEGINNING} and {ENDING}"


def refusing_every_call(said: str):
    """A stand-in for the adapter's service seam that refuses every call with `said`."""
    def run_gh(args, *, input=None, timeout, cwd=None, env=None):
        return github_tracker.GhResult(1, "", said)
    return run_gh


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_a_refusal_carries_the_end_of_what_gh_said_and_not_all_of_it(
        name, monkeypatch, tmp_path):
    job, question, _ = QUESTIONS[name]
    monkeypatch.setattr(github_tracker, "run_gh", refusing_every_call(LONG_REFUSAL))
    run = conftest.run_tracker_job(job, question, conftest.tracker_settings(),
                                   {}, cwd=tmp_path)

    assert run.returncode not in (0, None), run
    assert ENDING in run.stderr, run.stderr
    # The beginning is what the bound cuts off. The control is the short
    # refusal below, whose beginning the same job does carry.
    assert BEGINNING not in run.stderr, run.stderr
    assert len(run.stderr) < len(LONG_REFUSAL), len(run.stderr)


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_a_short_refusal_is_carried_whole(name, monkeypatch, tmp_path):
    """The control for the bound: nothing of a refusal inside it is cut."""
    job, question, _ = QUESTIONS[name]
    monkeypatch.setattr(github_tracker, "run_gh", refusing_every_call(SHORT_REFUSAL))
    run = conftest.run_tracker_job(job, question, conftest.tracker_settings(),
                                   {}, cwd=tmp_path)

    assert run.returncode not in (0, None), run
    assert SHORT_REFUSAL in run.stderr, run.stderr


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_a_job_held_past_its_bound_comes_back_stopped_at_it(name, tmp_path):
    """The fake sleeps far longer than the job's bound at the job's first
    call; the job answers as a command killed at its bound answers — stopped,
    with no exit status — rather than waiting the sleep out."""
    job, question, first_call = QUESTIONS[name]
    environment, ledger = conftest.fake_tracker(tmp_path)
    sleeping = {conftest.TRACKER_SLEEP_VARIABLE:
                f"{first_call}{conftest.TRACKER_REFUSAL_SEPARATOR}"
                f"{LONGER_THAN_ANY_BOUND}"}
    run = conftest.run_tracker_job(job, question, conftest.tracker_settings(),
                                   {**environment, **sleeping},
                                   timeout=KILL_BOUND_SECONDS, cwd=tmp_path)

    # The precondition: the job did reach the call the fake sleeps at.
    assert first_call in conftest.tracker_attempts(ledger), \
        conftest.tracker_attempts(ledger)
    assert run.timed_out is True, run
    assert run.returncode is None, run


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_the_same_job_unheld_answers_with_an_exit_status(name, tmp_path):
    """The control for the bound case: the same job against the same fake,
    with nothing asleep, comes back with an exit status and is not stopped."""
    job, question, _ = QUESTIONS[name]
    environment, _ = conftest.fake_tracker(tmp_path)
    run = conftest.run_tracker_job(job, question, conftest.tracker_settings(),
                                   environment, cwd=tmp_path)

    assert run.timed_out is False, run
    assert run.returncode is not None, run


@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_an_absent_gh_fails_the_job_saying_it_could_not_be_started(name, tmp_path):
    job, question, _ = QUESTIONS[name]
    missing = tmp_path / "no-gh-was-ever-installed-here"
    environment = {launching.GH_COMMAND_VARIABLE: command_words.join([str(missing)])}
    run = conftest.run_tracker_job(job, question, conftest.tracker_settings(),
                                   environment, cwd=tmp_path)

    assert run.returncode not in (0, None), run
    assert missing.name in run.stderr, run.stderr
