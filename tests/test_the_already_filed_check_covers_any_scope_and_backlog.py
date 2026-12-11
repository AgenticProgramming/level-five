"""story-311 validation: the already-filed check covers a scope of any size
against a backlog of any size, and names each path it could not check.

One question carries the whole scope. Where its answer is past a bound, or an
answer itself names paths it did not cover, the check asks again about fewer
paths and joins what it was told. What it could not have is named, never read
as nothing filed.

The subjects:

  * **asking in parts**, over a configured command: an answer past each bound
    asked for in halves and joined, beside the same question answered whole in
    one; a single path past a bound, named with the bound; an answer in part
    asked again for what it left, for as long as that covers more; and the
    query's own bound in time.

  * **GitHub's query job**, over the fake `gh`: what its searches leave out,
    the one reading of every filed brief, what it answers where it is cut
    short, and what it trusts of a search for several paths, against a tracker
    that reads OR as any of them and one that reads it as all of them.

  * **GitLab's query job**, over the fake `glab`: the briefs it had read, where
    a page could not be read or its time ran out.

  * **both through the harness's own query**, and the length of the text an
    item carries from either adapter and from a configured command.

No test waits for a machine. An adapter's time runs out on a clock the test
supplies (`conftest.time_runs_out_after`), and the query's own bound is driven
by a tracker in this process that moves the clock the query reads. Nothing
here reaches a real tracker.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import conftest
import filed_query
import github_tracker
import gitlab_tracker
import tracker
import tracker_jobs
from test_a_filed_query_scales_with_its_scope import terms_of
from test_filed_query import (
    COMMAND_KEY,
    MAX_ITEMS_KEY,
    MAX_STDOUT_BYTES,
    READ_ATTEMPTS,
    SEARCH_BATCH_SETTING,
    SEARCH_LIMIT_SETTING,
    TIMEOUT_KEY,
    knows_nothing,
)


def paths_of(count: int) -> tuple[str, ...]:
    """A scope of `count` paths, none of them the beginning of another."""
    return tuple(f"xyzzy-src/module_{index:02d}.py" for index in range(count))


def reported(answer: filed_query.Answer) -> dict[str, tuple[str, ...]]:
    """Each item an answer carries, once, with the paths it carries. An item
    reported twice fails here rather than being folded into one."""
    keys = [item.key for item in answer.items]
    assert len(keys) == len(set(keys)), keys
    return {item.key: tuple(sorted(item.paths)) for item in answer.items}


def left_unchecked(answer: filed_query.Answer) -> dict[str, str]:
    """Each path an answer names as not checked in full, with why."""
    return {one.path: one.reason for one in answer.unchecked}


# ==========================================================================
# Asking in parts, over a configured command
# ==========================================================================

FOUR = paths_of(4)

#: The item bound the cases below declare. Three items fit an answer and four
#: do not, which is what decides where the byte-bound cases split as well.
FITS = 3


def filed(key: str, *paths: str, text: str = "") -> dict:
    return {"key": f"xyzzy-{key}", "title": f"the brief {key}", "summary": text,
            "paths": list(paths)}


def past_the_item_bound() -> tuple[str, dict]:
    """Items of no size, under a configuration that reads `FITS` of them."""
    return "", {MAX_ITEMS_KEY: str(FITS)}


def past_the_byte_bound() -> tuple[str, dict]:
    """Items each carrying enough text that `FITS` of them are within what the
    harness reads and one more is not, under no item bound of their own."""
    return "x" * (MAX_STDOUT_BYTES // (FITS + 1) + 1), {}


#: Each way an answer is past what is read of one, and what names the bound.
BOUNDS = {"items": (past_the_item_bound, MAX_ITEMS_KEY),
          "bytes": (past_the_byte_bound, str(MAX_STDOUT_BYTES))}


def ask(directory: Path, items, paths, config: dict | None = None, **fake):
    """One query of the fake command, and the paths of each question it was
    asked for it."""
    command, ledger = conftest.fake_filed_query(directory, items, **fake)
    answer = filed_query.query(paths, {COMMAND_KEY: command, **(config or {})},
                               target_root=directory)
    return answer, conftest.filed_query_questions(ledger)


@pytest.mark.parametrize("bound", sorted(BOUNDS))
def test_an_answer_past_a_bound_is_asked_for_in_halves_and_joined(bound, tmp_path):
    """A brief about each path and one about the first and the last, so its
    paths are reported by different questions. Together they are past the
    bound, and the briefs about either half of the scope are not."""
    sized, _ = BOUNDS[bound]
    text, config = sized()
    items = [filed(f"about-{index}", path, text=text) for index, path in enumerate(FOUR)]
    items.append(filed("spanning", FOUR[0], FOUR[-1], text=text))
    expected = {one["key"]: tuple(sorted(one["paths"])) for one in items}

    answer, questions = ask(tmp_path / "in-parts", items, FOUR, config)

    assert answer.whole, filed_query.unchecked_said(answer)
    assert reported(answer) == expected
    assert questions == [list(FOUR), list(FOUR[:2]), list(FOUR[2:])]

    # The control: the same briefs answered within both bounds are one
    # question, so what asked for the halves is the bound.
    small = [{**one, "summary": ""} for one in items]
    whole, asked_once = ask(tmp_path / "whole", small, FOUR)
    assert whole.whole and reported(whole) == expected
    assert asked_once == [list(FOUR)]


@pytest.mark.parametrize("bound", sorted(BOUNDS))
def test_a_path_whose_own_answer_is_past_a_bound_is_named_and_the_rest_reported(
        bound, tmp_path):
    """One path more briefs than fit are filed against, and one brief about
    each other path. No question is narrower than one about the path alone,
    so it is named with the bound, and nothing else is."""
    sized, names_the_bound = BOUNDS[bound]
    text, config = sized()
    hot = FOUR[1]
    against_it = [filed(f"hot-{index}", hot, text=text) for index in range(FITS + 1)]
    beside = [filed(f"about-{index}", path, text=text)
              for index, path in enumerate(FOUR) if path != hot]

    answer, questions = ask(tmp_path, [*against_it, *beside], FOUR, config)

    assert [hot] in questions, questions
    unchecked = left_unchecked(answer)
    assert list(unchecked) == [hot]
    assert names_the_bound in unchecked[hot], unchecked
    assert answer.answered and not answer.whole
    found = reported(answer)
    assert {one["key"] for one in beside} <= set(found)
    # An answer over the item bound gives the items the bound allows, and one
    # over the byte bound is never parsed, so a brief only such an answer held
    # is not reported. The briefs beside it are the control: the same reader
    # reports what an answer within the bound holds.
    read = [one["key"] for one in against_it if one["key"] in found]
    assert read == ([one["key"] for one in against_it[:FITS]] if bound == "items" else [])


def test_an_answer_naming_paths_it_left_is_asked_again_about_those_alone(tmp_path):
    """Each answer covers two paths more of five, so the third covers the last."""
    five = paths_of(5)
    items = [filed(f"about-{index}", path) for index, path in enumerate(five)]

    answer, questions = ask(tmp_path, items, five, covers=2)

    assert questions == [list(five), list(five[2:]), list(five[4:])]
    assert answer.whole, filed_query.unchecked_said(answer)
    assert reported(answer) == {one["key"]: tuple(one["paths"]) for one in items}


def test_a_path_no_answer_covers_ends_the_asking_and_is_named(tmp_path):
    """The second question covers no more than the first left, so there is no
    third, and the path is named for the reason the tracker gave."""
    stubborn = FOUR[2]
    items = [filed(f"about-{index}", path) for index, path in enumerate(FOUR)]

    answer, questions = ask(tmp_path, items, FOUR, never_covers=[stubborn])

    assert questions == [list(FOUR), [stubborn]]
    assert left_unchecked(answer) == {stubborn: conftest.FILED_QUERY_LEFT}
    assert reported(answer) == {one["key"]: tuple(one["paths"]) for one in items
                                if one["paths"] != [stubborn]}


def test_what_an_answer_in_part_gave_stands_where_the_next_question_is_refused(tmp_path):
    """Its briefs are used, and the path it left is named for the reason that
    answer gave, which says more of the path than the refusal after it."""
    items = [filed(f"about-{index}", path) for index, path in enumerate(FOUR)]

    answer, questions = ask(tmp_path, items, FOUR, covers=3, answers=1)

    assert questions == [list(FOUR), [FOUR[3]]]
    assert answer.answered
    assert reported(answer) == {one["key"]: tuple(one["paths"]) for one in items[:3]}
    assert left_unchecked(answer) == {FOUR[3]: conftest.FILED_QUERY_LEFT}


@pytest.mark.parametrize("bound", sorted(BOUNDS))
def test_a_path_an_answer_left_whose_own_answer_is_past_a_bound_is_named_with_the_bound(
        bound, tmp_path):
    """The first answer leaves the second path for a reason of its own, and
    asking about that path alone is answered past the bound. The bound is what
    stopped it, so the bound is the reason given. The control is the case
    above, where that second question is refused and the first reason stands."""
    sized, names_the_bound = BOUNDS[bound]
    text, config = sized()
    covered, hot = paths_of(2)
    beside = filed("beside", covered, text=text)
    against_it = [filed(f"hot-{index}", hot, text=text) for index in range(FITS + 1)]

    answer, questions = ask(tmp_path, [beside, *against_it], (covered, hot), config,
                            covers=1)

    assert questions == [[covered, hot], [hot]]
    unchecked = left_unchecked(answer)
    assert list(unchecked) == [hot]
    assert names_the_bound in unchecked[hot], unchecked
    assert reported(answer)[beside["key"]] == (covered,)


def test_a_tracker_that_answers_nothing_is_asked_once(tmp_path):
    """Nothing is known, every path is named, and no half is asked about: a
    refusal is not an answer past a bound."""
    answer, questions = ask(tmp_path, [], FOUR, answers=0)

    assert questions == [list(FOUR)]
    assert knows_nothing(answer)
    unchecked = left_unchecked(answer)
    assert tuple(unchecked) == FOUR
    assert all(conftest.FILED_QUERY_REFUSAL in why for why in unchecked.values()), unchecked


def test_the_first_question_carries_the_paths_as_they_were_handed_over(tmp_path):
    """The order and a path given twice are the caller's, and the question a
    configured command is handed carries them as it always has."""
    given = (FOUR[2], FOUR[0], FOUR[2])
    answer, questions = ask(tmp_path, [filed("one", FOUR[0])], given)

    assert questions == [list(given)]
    assert answer.whole
    assert answer.asked == (FOUR[2], FOUR[0])


# --------------------------------------------------------------------------
# What an answer says it left
# --------------------------------------------------------------------------


def answered_with(monkeypatch, printed: str) -> filed_query.Answer:
    """One query about `FOUR` of a tracker that prints `printed` whatever it
    is asked."""
    class Prints:
        def describe(self) -> str:
            return "a tracker that prints one thing"

        def run(self, question: bytes, timeout: float, **_limits) -> tracker.Outcome:
            return tracker.Outcome(0, stdout=printed.encode("utf-8"))

    monkeypatch.setattr(tracker, "carrier", lambda config, job: (Prints(), ""))
    return filed_query.query(FOUR, {})


def leaving(*unchecked) -> str:
    return json.dumps({"items": [filed("one", FOUR[0])], "unchecked": list(unchecked)})


def test_a_path_an_answer_left_is_named_only_where_it_was_asked_about(monkeypatch):
    """An answer naming some other path covers every asked one, and one giving
    a path no reason still has a reason said for it."""
    elsewhere = answered_with(
        monkeypatch, leaving({"path": "xyzzy-not-asked.py", "reason": "xyzzy"}))
    assert elsewhere.whole and list(reported(elsewhere)) == ["xyzzy-one"]

    unexplained = answered_with(monkeypatch, leaving({"path": FOUR[1], "reason": " "}))
    assert list(left_unchecked(unexplained)) == [FOUR[1]]
    assert left_unchecked(unexplained)[FOUR[1]].strip()


#: What a tracker prints that is not an answer: what it left named in another
#: shape, and two documents a reader refuses by raising something other than a
#: complaint about their syntax, one for its depth and one for a number's size.
NOT_ANSWERS = {
    "a-path-with-no-reason": leaving({"path": FOUR[0]}),
    "paths-alone": leaving(FOUR[0]),
    "nested-past-reading": "[" * 200_000,
    "a-number-past-reading": '{"items": ' + "9" * 5_000 + "}",
}


@pytest.mark.parametrize("printed", sorted(NOT_ANSWERS))
def test_what_is_not_an_answer_is_nothing_known_and_raises_nothing(printed, monkeypatch):
    answer = answered_with(monkeypatch, NOT_ANSWERS[printed])

    assert knows_nothing(answer)
    assert tuple(left_unchecked(answer)) == FOUR


# --------------------------------------------------------------------------
# The query's own bound in time
# --------------------------------------------------------------------------


@dataclass
class TimedTracker:
    """A tracker in this process, each of whose answers covers one more of the
    asked paths and takes `takes` seconds on the clock the query reads.

    A question allowed less time than that is stopped when its time is up, as
    a command killed at its timeout is. `allowed` is the time each question
    was given, in order, and `now` what the clock reads.
    """

    takes: float
    now: float = 0.0
    allowed: list = field(default_factory=list)

    def describe(self) -> str:
        return "a tracker that takes its time"

    def run(self, question: bytes, timeout: float, **_limits) -> tracker.Outcome:
        self.allowed.append(timeout)
        if timeout < self.takes:
            self.now += timeout
            return tracker.Outcome(None, timed_out=True)
        self.now += self.takes
        first, *rest = json.loads(question)["paths"]
        return tracker.Outcome(0, stdout=json.dumps({
            "items": [filed(first, first)],
            "unchecked": [{"path": one, "reason": "not reached yet"} for one in rest],
        }).encode("utf-8"))


#: One question's time, and how many times it one query may take, both this
#: module's own: what is asserted is that the query obeys them.
A_TIMEOUT = 10.0
TIMEOUTS = 3


def timed_query(monkeypatch, paths, *, takes: float) -> tuple[filed_query.Answer, TimedTracker]:
    asked = TimedTracker(takes)
    monkeypatch.setattr(filed_query, "QUERY_TIMEOUTS", TIMEOUTS)
    monkeypatch.setattr(filed_query, "time",
                        conftest.TimeModuleWith(monotonic=lambda: asked.now))
    monkeypatch.setattr(tracker, "carrier", lambda config, job: (asked, ""))
    return filed_query.query(paths, {TIMEOUT_KEY: str(A_TIMEOUT)}), asked


def test_one_query_stops_at_its_own_bound_and_names_what_it_had_not_reached(monkeypatch):
    """Seven tenths of a timeout to an answer, so each question is given a
    timeout of its own or what the query has left, whichever is less, and the
    fifth, with a fifth of a timeout left, is stopped there."""
    scope = paths_of(9)
    takes = 0.7 * A_TIMEOUT

    answer, asked = timed_query(monkeypatch, scope, takes=takes)

    assert asked.now == pytest.approx(TIMEOUTS * A_TIMEOUT)
    assert asked.allowed == [
        pytest.approx(min(A_TIMEOUT, TIMEOUTS * A_TIMEOUT - takes * before))
        for before in range(5)]
    assert asked.allowed[-1] < takes
    assert set(reported(answer)) == {f"xyzzy-{one}" for one in scope[:4]}
    unchecked = left_unchecked(answer)
    assert tuple(unchecked) == scope[4:]
    assert all(TIMEOUT_KEY in why for why in unchecked.values()), unchecked

    # The control: the same scope and a tracker quick enough is answered whole
    # in as many questions as it has paths, so the bound is what ended it.
    quick, asked_all = timed_query(monkeypatch, scope, takes=0.1 * A_TIMEOUT)
    assert quick.whole and len(asked_all.allowed) == len(scope)


def test_no_question_is_asked_once_the_querys_time_is_gone(monkeypatch):
    """Answers that each take the whole of a question's time leave nothing for
    the one after the last the bound holds."""
    scope = paths_of(TIMEOUTS + 2)

    answer, asked = timed_query(monkeypatch, scope, takes=A_TIMEOUT)

    assert asked.allowed == [A_TIMEOUT] * TIMEOUTS
    assert tuple(left_unchecked(answer)) == scope[TIMEOUTS:]


def test_a_tracker_that_never_answers_costs_one_questions_time(monkeypatch):
    answer, asked = timed_query(monkeypatch, FOUR, takes=2 * A_TIMEOUT)

    assert asked.allowed == [A_TIMEOUT]
    assert knows_nothing(answer)
    assert tuple(left_unchecked(answer)) == FOUR


# ==========================================================================
# GitHub's query job
# ==========================================================================

#: The states a brief's issue is in, as the fake `gh` is seeded with them.
OPEN = {"state": "OPEN"}
REJECTED = {"state": "CLOSED", "reason": "NOT_PLANNED"}
COMPLETED = {"state": "CLOSED", "reason": "COMPLETED"}


@dataclass
class Asked:
    """What GitHub's query job answered one question with, and what it cost."""

    run: conftest.TrackerRun
    searches: list

    @property
    def document(self) -> dict:
        assert self.run.returncode == 0 and not self.run.timed_out, self.run
        return json.loads(self.run.stdout)

    @property
    def items(self) -> dict[str, list[str]]:
        keys = [one["key"] for one in self.document["items"]]
        assert len(keys) == len(set(keys)), keys
        return {one["key"]: one["paths"] for one in self.document["items"]}

    @property
    def unchecked(self) -> dict[str, str]:
        return {one["path"]: one["reason"]
                for one in self.document.get("unchecked", [])}

    @property
    def kinds(self) -> list[str]:
        """What each search asked: every filed brief at once, how OR is read,
        a batch of paths, or one path."""
        return [kind_of(one) for one in self.searches]


def kind_of(search: str) -> str:
    terms = terms_of(search)
    if github_tracker.ANY_PATH_MARKER in terms:
        return "reading" if len(terms) == 1 else "check"
    return "batch" if len(terms) > 1 else "path"


@dataclass
class GitHub:
    """The fake `gh`, and the briefs it was seeded with."""

    environment: dict
    ledger: Path
    briefs: dict = field(default_factory=dict)

    def hold(self, *scopes, text: str = "xyzzy: what the brief says", **state) -> list[str]:
        """One brief filed about each of `scopes`, each a tuple of paths."""
        made = conftest.seed_tracker_issues(
            self.ledger, [conftest.filed_body(paths, text=text) for paths in scopes],
            **(state or OPEN))
        self.briefs.update(zip(made, (list(paths) for paths in scopes)))
        return made

    def ask(self, paths, *, batch: int, requests: int = 5, limit: int | None = None,
            **fake) -> Asked:
        """The query job asked about `paths`, `batch` of them to a search.

        `requests` is how many requests one reading of every filed brief takes
        at most, and the page limit is set to what that many read, so a scope
        taking more searches than that is answered by such a reading. `limit`
        names the page limit instead, where a case is about a page that fills.
        `fake` is what the fake is told beside its ledger."""
        page = requests * github_tracker.ISSUES_PER_REQUEST if limit is None else limit
        before = len(conftest.tracker_ledger(self.ledger)["searches"])
        run = conftest.run_tracker_job(
            tracker.QUERY, {"paths": list(paths)},
            conftest.tracker_settings(**{SEARCH_BATCH_SETTING: str(batch),
                                         SEARCH_LIMIT_SETTING: str(page)}),
            {**self.environment, **fake})
        return Asked(run, conftest.tracker_ledger(self.ledger)["searches"][before:])

    def searches_made(self) -> int:
        return len(conftest.tracker_attempts(self.ledger, conftest.ISSUE_LIST_CALL))


@pytest.fixture
def github(tmp_path) -> GitHub:
    return GitHub(*conftest.fake_tracker(tmp_path))


#: Each way the job asks about a scope of two paths: both in one search, each
#: in its own, and one reading of every filed brief.
WAYS = {"batch": {"batch": 2}, "path": {"batch": 1},
        "reading": {"batch": 1, "requests": 1}}


@pytest.mark.parametrize("way", sorted(WAYS))
def test_open_and_rejected_briefs_are_reported_and_no_completed_one_is_asked_for(
        way, github, monkeypatch):
    """An open, a rejected and a completed brief about each of two paths. The
    issues each search answered are the fake's own record, so a completed one
    fetched and then thrown away is seen here."""
    two = paths_of(2)
    wanted = [*github.hold(*((path,) for path in two), **OPEN),
              *github.hold(*((path,) for path in two), **REJECTED)]
    completed = github.hold(*((path,) for path in two), **COMPLETED)

    asked = github.ask(two, **WAYS[way])

    assert set(asked.kinds) == {way}, asked.searches
    assert asked.items == {one: github.briefs[one] for one in wanted}
    assert "unchecked" not in asked.document

    def fetched() -> list[str]:
        held = conftest.tracker_ledger(github.ledger)
        answered = {number for one in held["search_answers"] for number in one["answered"]}
        return [one["url"] for one in held["issues"]
                if one["number"] in answered and one["url"] in completed]

    assert fetched() == []

    # The control: the same exclusion written without the parentheses binds to
    # one marker alone, and the same record shows a completed brief fetched.
    monkeypatch.setattr(
        github_tracker, "_searching_for",
        lambda markers: " OR ".join(f'"{one}"' for one in markers)
        + (f" {github_tracker.NOT_COMPLETED}" if len(markers) > 1 else ""))
    github.ask(two, **WAYS[way])
    assert fetched() != []


def test_a_scope_costing_more_searches_than_one_reading_is_answered_by_that_reading(
        github):
    """Three paths, one to a search, against a reading of one request. The
    control is the same scope where the reading costs as much as the searches,
    which are then made, and the two answer alike."""
    three = paths_of(3)
    github.hold(*((path,) for path in three), (three[0], three[2]), ("xyzzy-other.py",))
    expected = {url: paths for url, paths in github.briefs.items()
                if set(paths) & set(three)}

    read = github.ask(three, batch=1, requests=1)
    searched = github.ask(three, batch=1, requests=3)

    assert read.kinds == ["reading"]
    assert searched.kinds == ["path"] * 3
    assert read.items == searched.items == expected
    assert "unchecked" not in read.document and "unchecked" not in searched.document


def test_a_reading_whose_page_fills_is_answered_by_path(github):
    """Six briefs about six paths, and a page of four: the reading of them all
    fills it, and a search for two paths does not."""
    six = paths_of(6)
    github.hold(*((path,) for path in six))

    asked = github.ask(six, batch=2, limit=4)

    assert asked.kinds[0] == "reading"
    assert asked.kinds.count("reading") == 1 and "batch" in asked.kinds
    assert asked.items == github.briefs
    assert "unchecked" not in asked.document


# --------------------------------------------------------------------------
# GitHub's answer cut short
# --------------------------------------------------------------------------


def refused(github: GitHub, monkeypatch, after: int) -> dict:
    """The fake told to refuse every search after `after` of them."""
    return {conftest.TRACKER_FAIL_VARIABLE:
            conftest.refused_after(after, conftest.ISSUE_LIST_CALL)}


def out_of_time(github: GitHub, monkeypatch, after: int) -> dict:
    """The job's clock running out once `after` more searches were made."""
    monkeypatch.setattr(github_tracker, "time", conftest.time_runs_out_after(
        github.searches_made() + after, github.searches_made))
    return {}


CUT_SHORT = {"refused": refused, "out-of-time": out_of_time}

FIVE = paths_of(5)


@pytest.mark.parametrize("batch", [1, 2], ids=["a-path-to-a-search", "two-to-a-search"])
@pytest.mark.parametrize("cut", sorted(CUT_SHORT))
def test_a_job_cut_short_answers_what_it_read_and_names_exactly_the_paths_left(
        cut, batch, github, monkeypatch):
    """The first search answers and nothing after it does."""
    github.hold(*((path,) for path in FIVE))
    covered, left = FIVE[:batch], FIVE[batch:]

    asked = github.ask(FIVE, batch=batch, **CUT_SHORT[cut](github, monkeypatch, 1))

    assert asked.items == {url: paths for url, paths in github.briefs.items()
                           if paths[0] in covered}
    assert tuple(asked.unchecked) == left
    assert all(why.strip() for why in asked.unchecked.values()), asked.unchecked

    # The control: the same question left to finish covers every path and
    # names none.
    monkeypatch.undo()
    finished = github.ask(FIVE, batch=batch)
    assert finished.items == github.briefs
    assert "unchecked" not in finished.document


@pytest.mark.parametrize("cut", sorted(CUT_SHORT))
def test_a_job_cut_short_before_it_answered_for_any_path_fails(cut, github, monkeypatch):
    """A job stopped at its bound ends as one stopped, and a refused one as
    one that failed; neither prints an answer."""
    github.hold(*((path,) for path in FIVE))

    run = github.ask(FIVE, batch=1, **CUT_SHORT[cut](github, monkeypatch, 0)).run

    assert run.stdout.strip() == ""
    assert run.timed_out is (cut == "out-of-time")
    assert run.returncode != 0, run


@pytest.mark.parametrize("beside", [0, 2], ids=["a-scope-of-one", "among-others"])
def test_a_path_whose_page_fills_keeps_the_page_and_is_named_with_the_remedy(
        beside, github):
    """Three briefs about one path, under a page of two."""
    scope = paths_of(1 + beside)
    hot = scope[0]
    page = 2
    against_it = github.hold((hot,), (hot,), (hot,))
    others = github.hold(*((path,) for path in scope[1:]))

    asked = github.ask(scope, batch=len(scope), limit=page)

    assert set(asked.items) == {*against_it[:page], *others}
    assert list(asked.unchecked) == [hot]
    why = asked.unchecked[hot]
    assert SEARCH_LIMIT_SETTING in why and str(page) in why, why

    # The control: a page that holds them all names nothing.
    whole = github.ask(scope, batch=len(scope), limit=len(github.briefs) + 1)
    assert set(whole.items) == set(github.briefs)
    assert "unchecked" not in whole.document


# --------------------------------------------------------------------------
# How a search for several paths is read
# --------------------------------------------------------------------------

THREE = paths_of(3)

AS_ALL = {conftest.TRACKER_OR_AS_ALL_VARIABLE: "yes"}
CHECK_REFUSED = {conftest.TRACKER_FAIL_VARIABLE:
                 conftest.refused_after(1, conftest.BATCHED_SEARCH_CALL)}

#: The briefs a tracker reading OR as all answers a search for every path of
#: `THREE` with, each beside one brief about each path alone, which it does
#: not: none, one naming every path asked about, and one naming a longer path
#: beside two of them, whose marker satisfies the search for the shorter.
ANSWERED_AS_ALL = {
    "an-empty-page": [],
    "a-brief-naming-every-path": [THREE],
    "a-brief-naming-a-longer-path": [(f"{THREE[0]}.orig", *THREE[1:])],
}


@pytest.mark.parametrize("check", ["answered", "refused"])
@pytest.mark.parametrize("page", sorted(ANSWERED_AS_ALL))
def test_a_tracker_reading_or_as_all_still_has_every_brief_reported(
        page, check, github, monkeypatch):
    """The batched search answers little or nothing there, which reads as
    nothing filed, so it is not trusted and the paths are asked about one at
    a time."""
    github.hold(*ANSWERED_AS_ALL[page], *((path,) for path in THREE))
    expected = {url: [path for path in THREE if path in paths]
                for url, paths in github.briefs.items()}
    told = {**AS_ALL, **(CHECK_REFUSED if check == "refused" else {})}

    asked = github.ask(THREE, batch=len(THREE), **told)

    assert asked.items == expected
    assert "unchecked" not in asked.document
    assert asked.kinds[:2] == ["batch", "check"]
    assert asked.kinds[-len(THREE):] == ["path"] * len(THREE)

    # The control: the same search taken as whole loses every brief about one
    # path, so a tracker read this way does answer too little.
    monkeypatch.setattr(github_tracker._AskedPaths, "answers_for_any", lambda self: True)
    trusted = github.ask(THREE, batch=len(THREE), **AS_ALL)
    assert set(trusted.items) < set(expected)


def test_an_issue_lacking_one_marker_shows_how_or_is_read_and_nothing_more_is_asked(github):
    """Only a tracker answering for any of the paths answers it."""
    github.hold((THREE[1],))

    asked = github.ask(THREE, batch=len(THREE))

    assert asked.kinds == ["batch"]
    assert asked.items == {url: paths for url, paths in github.briefs.items()}


@pytest.mark.parametrize("found", ["nothing", "a-brief-naming-every-path"])
def test_how_or_is_read_is_asked_once_a_question_where_no_issue_shows_it(found, github):
    """Two batches and no issue showing it in the first: a page with nothing,
    or with a brief about every path of it. The tracker answers for any, the
    one check shows it, and both batches are trusted."""
    four = paths_of(4)
    github.hold(("xyzzy-other.py",), *([four[:2]] if found != "nothing" else []))

    asked = github.ask(four, batch=2)

    assert asked.kinds == ["batch", "check", "batch"]
    assert asked.items == {url: paths for url, paths in github.briefs.items()
                           if set(paths) & set(four)}
    assert "unchecked" not in asked.document


def test_a_scope_whose_batches_are_not_trusted_is_answered_by_one_reading(github):
    """Three paths cost one batch, which is no more than a reading takes. Read
    as all, they would cost three searches, which is, so one reading answers."""
    github.hold(*((path,) for path in THREE))

    asked = github.ask(THREE, batch=len(THREE), requests=1, **AS_ALL)

    assert asked.kinds == ["batch", "check", "reading"]
    assert asked.items == github.briefs
    assert "unchecked" not in asked.document


# ==========================================================================
# GitLab's query job
# ==========================================================================

GITLAB_DEFAULTS = gitlab_tracker.ADAPTER.defaults()
LABEL = GITLAB_DEFAULTS[conftest.gitlab_setting("label")]
REJECTED_LABEL = GITLAB_DEFAULTS[conftest.gitlab_setting("rejected_label")]


@dataclass
class GitLab:
    """The fake `glab`, read two issues to a page, and the briefs it holds."""

    environment: dict
    ledger: Path
    briefs: dict = field(default_factory=dict)

    def hold(self, *scopes, rejected: bool = False) -> None:
        made = conftest.seed_glab_issues(
            self.ledger, [conftest.filed_body(paths) for paths in scopes],
            labels=[LABEL, REJECTED_LABEL] if rejected else [LABEL],
            state="closed" if rejected else "opened")
        self.briefs.update(zip((conftest.glab_issue_address(one) for one in made),
                               (list(paths) for paths in scopes)))

    def ask(self, paths, **fake) -> Asked:
        run = conftest.run_gitlab_job(tracker.QUERY, {"paths": list(paths)},
                                      conftest.gitlab_settings(),
                                      {**self.environment, **fake})
        return Asked(run, [])

    def pages(self) -> list[dict]:
        """Each listing the fake was asked for, in order."""
        return conftest.glab_requests(self.ledger, conftest.GLAB_ISSUE_LIST)

    def read(self) -> dict[str, list[str]]:
        """Each brief a page the fake answered held, with its paths."""
        answered = [conftest.glab_issue_address(one)
                    for page in self.pages() for one in page.get("answered", [])]
        return {one: self.briefs[one] for one in answered}


@pytest.fixture
def gitlab(tmp_path, monkeypatch) -> GitLab:
    monkeypatch.setattr(gitlab_tracker, "PAGE_SIZE", 2)
    return GitLab(*conftest.fake_glab(tmp_path))


def gitlab_refused(gitlab: GitLab, monkeypatch, after: int) -> dict:
    return {conftest.GLAB_FAIL_VARIABLE:
            conftest.refused_after(after, conftest.GLAB_ISSUE_LIST)}


def gitlab_out_of_time(gitlab: GitLab, monkeypatch, after: int) -> dict:
    monkeypatch.setattr(gitlab_tracker, "time", conftest.time_runs_out_after(
        after, lambda: len(gitlab.pages())))
    return {}


GITLAB_CUT_SHORT = {"refused": gitlab_refused, "out-of-time": gitlab_out_of_time}


@pytest.mark.parametrize("pages", [1, 2], ids=["among-the-open", "before-the-rejected"])
@pytest.mark.parametrize("cut", sorted(GITLAB_CUT_SHORT))
def test_gitlabs_job_cut_short_answers_the_briefs_it_had_read_and_names_every_path(
        cut, pages, gitlab, monkeypatch):
    """Three open briefs fill one page and part of a second, and one rejected
    brief is on a listing after them. Which paths the briefs not read carry is
    not known, so every asked path is named, the ones reported included."""
    gitlab.hold(*((path,) for path in THREE))
    gitlab.hold((THREE[0],), rejected=True)

    asked = gitlab.ask(THREE, **GITLAB_CUT_SHORT[cut](gitlab, monkeypatch, pages))

    read = gitlab.read()
    assert read and set(read) < set(gitlab.briefs)
    assert asked.items == read
    assert tuple(asked.unchecked) == THREE
    assert all(why.strip() for why in asked.unchecked.values()), asked.unchecked

    # The control: the same question left to finish reports them all and
    # names no path. Only the clock is put back; the page size stays.
    monkeypatch.setattr(gitlab_tracker, "time", conftest.TimeModuleWith())
    finished = gitlab.ask(THREE)
    assert finished.items == gitlab.briefs
    assert "unchecked" not in finished.document


@pytest.mark.parametrize("cut", sorted(GITLAB_CUT_SHORT))
def test_gitlabs_job_cut_short_before_it_read_any_brief_fails(cut, gitlab, monkeypatch):
    gitlab.hold(*((path,) for path in THREE))

    run = gitlab.ask(THREE, **GITLAB_CUT_SHORT[cut](gitlab, monkeypatch, 0)).run

    assert run.stdout.strip() == ""
    assert run.timed_out is (cut == "out-of-time")
    assert run.returncode != 0, run


# ==========================================================================
# Both adapters through the harness's own query
# ==========================================================================


def test_what_githubs_job_left_is_asked_about_alone_and_joined(github, monkeypatch):
    """The second search of the first question is refused for every attempt it
    is given, and the tracker then answers again: the query asks about the
    paths left, and the whole answer is the two joined."""
    github.hold(*((path,) for path in THREE))
    monkeypatch.setenv(conftest.TRACKER_FAIL_VARIABLE, conftest.refused_after(
        1, conftest.ISSUE_LIST_CALL, times=READ_ATTEMPTS))

    with conftest.tracker_environment(github.environment):
        answer = filed_query.query(THREE, conftest.tracker_block(
            **{SEARCH_BATCH_SETTING: "1"}))

    assert answer.whole, filed_query.unchecked_said(answer)
    assert reported(answer) == {url: tuple(paths) for url, paths in github.briefs.items()}
    asked = [terms_of(one)[0].removeprefix(github_tracker.PATH_MARKER_PREFIX)
             for one in conftest.tracker_ledger(github.ledger)["searches"]]
    assert asked == [THREE[0], *[THREE[1]] * READ_ATTEMPTS, THREE[1], THREE[2]]


def test_what_gitlabs_job_read_is_used_and_its_answer_is_not_asked_for_again(
        gitlab, monkeypatch):
    """Its answer names every path, so asking again covers no more."""
    gitlab.hold(*((path,) for path in THREE))
    monkeypatch.setenv(conftest.GLAB_FAIL_VARIABLE,
                       conftest.refused_after(1, conftest.GLAB_ISSUE_LIST))

    with conftest.glab_environment(gitlab.environment):
        answer = filed_query.query(THREE, conftest.gitlab_block())

    assert answer.answered
    assert reported(answer) == {url: tuple(paths) for url, paths in gitlab.read().items()}
    assert tuple(left_unchecked(answer)) == THREE
    attempts = int(GITLAB_DEFAULTS[conftest.gitlab_setting("read_attempts")])
    assert len(gitlab.pages()) == 1 + attempts


#: The scheme, the account and the secret an address in a refusal may carry.
A_SECRET = "xyzzy-token"
AN_ADDRESS_WITH_IT = f"https://xyzzy-user:{A_SECRET}@tracker.invalid/issues"


def test_why_a_path_was_left_carries_no_secret_an_address_in_it_held():
    """Each path's reason is answered on stdout, which is printed as it is. The
    control is the rest of the refusal, which the reason does carry."""
    job = tracker_jobs.Job({}, 1.0, None, None)
    refusal = tracker_jobs.Failure(1, f"xyzzy: {AN_ADDRESS_WITH_IT} refused\nthe read")

    answer = tracker_jobs.dedupe_answer(job, [], stopped=refusal, left=[THREE[0]])

    (left,) = json.loads(answer)["unchecked"]
    assert left["path"] == THREE[0]
    assert "tracker.invalid/issues refused the read" in left["reason"]
    assert A_SECRET not in left["reason"]


# ==========================================================================
# The text an item carries
# ==========================================================================

#: A brief's text longer than an item carries, no two stretches of it alike,
#: so a cut anywhere but at its opening shows.
A_LONG_TEXT = " ".join(f"word-{index}" for index in range(tracker.ITEM_SUMMARY_LENGTH))


def long_brief_on_github(tmp_path: Path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    (url,) = conftest.seed_tracker_issues(
        ledger, [conftest.filed_body([THREE[0]], text=A_LONG_TEXT, keys=["xyzzy-key"])])
    return (conftest.tracker_environment(environment), conftest.tracker_block(), url)


def long_brief_on_gitlab(tmp_path: Path):
    environment, ledger = conftest.fake_glab(tmp_path)
    number = conftest.seed_glab_issue(
        ledger, labels=[LABEL],
        description=conftest.filed_body([THREE[0]], text=A_LONG_TEXT, keys=["xyzzy-key"]))
    return (conftest.glab_environment(environment), conftest.gitlab_block(),
            conftest.glab_issue_address(number))


LONG_BRIEFS = {"github": long_brief_on_github, "gitlab": long_brief_on_gitlab}


@pytest.mark.parametrize("adapter", sorted(LONG_BRIEFS))
def test_an_adapter_sends_the_opening_of_a_brief_and_a_fetch_answers_it_whole(
        adapter, tmp_path):
    """Both asked of one issue, so the fetch is the control for the cut. The
    cut is read off the adapter's own answer, not off the harness's reading
    of it, which holds a configured command's to the same length."""
    environment, block, url = LONG_BRIEFS[adapter](tmp_path)
    with environment:
        carrier, problem = tracker.carrier(block, tracker.QUERY)
        assert problem == ""
        listing, fetched = (
            json.loads(carrier.run(json.dumps(question).encode("utf-8"), 60.0).stdout)
            for question in ({"paths": [THREE[0]]}, {"key": url}))

    (item,) = listing["items"]
    assert item["summary"] == A_LONG_TEXT[:tracker.ITEM_SUMMARY_LENGTH]
    assert fetched["brief"]["body"] == A_LONG_TEXT


def test_a_configured_commands_text_is_cut_to_the_same_opening_without_a_note(tmp_path):
    """The contract says only the opening is read, so the cut is no news. A
    title past its own bound is the control: that is named."""
    long = {**filed("long", THREE[0]), "summary": A_LONG_TEXT}
    answer, _ = ask(tmp_path / "long-text", [long], THREE)

    (item,) = answer.items
    assert item.summary == A_LONG_TEXT[:tracker.ITEM_SUMMARY_LENGTH]
    assert answer.excluded == ()

    titled = {**filed("titled", THREE[0]), "title": A_LONG_TEXT}
    named, _ = ask(tmp_path / "long-title", [titled], THREE)
    assert named.excluded != ()
