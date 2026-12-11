"""story-131 validation: a filed query answers for a scope of any size.

The tracker tier of the inspector's dedupe never ran, because the query job of
the tracker command searched once per path in a sequential loop: the command
was killed at the harness's bound partway through a scope of sixty files and
never answered. This story stopped the number of searches being proportional to
the scope — several path markers ride in one search — and the harness's bound,
the scope it hands over and what an answer means were all left where they were.
The job is now the GitHub adapter's query job, run in this process, and it
keeps the property.

The subjects are kept apart deliberately:

  * **how many searches a scope costs.** Counted at the tracker rather than
    inferred from how long the answer took: the fake `gh` records every search
    it was made in the order it was made, so a question carrying more paths
    than one batch holds is asserted to cost one search per batch and no more.
    The batch size is the adapter's `search_batch` setting, read from the
    adapter's declaration, and changing it changes the number of searches.
    Since story-311 the batches alone do not decide the count. A search
    for several paths is trusted only once the tracker is shown to answer it
    for any of them, which an issue about one path shows at no cost, so the
    trackers counted here hold one; and a scope costing more searches than one
    reading of every filed brief takes requests is answered by that reading,
    so the page limit each count is taken under is one it does not. Both are
    `tests/test_the_already_filed_check_covers_any_scope_and_backlog.py`'s
    subject.

  * **what the batched answer says.** The same tracker state is asked in
    batches, with the batch size set to one, which is the per-path loop this
    story replaced, and by one reading of every filed brief, and the answers
    are required to be the same items, the same keys, the same titles and the
    same per-item path attribution. An item whose markers span two batches is
    filed deliberately, because two searches returning it is exactly how a
    union that stopped deduplicating would report it twice.

  * **the two answers that cannot be trusted.** A batch whose search failed and
    a batch whose page filled to the `search_limit` setting are each
    constructed at the fake and each required to be re-asked one path at a
    time. The filled page is the sharper of the two: the truncated page is
    short of an item the per-path searches find, so the answer carrying it is
    the fallback having run rather than a page that happened to be complete.

  * **the failure that is still a failure.** A per-path search that fails after
    the fallback, before any path was answered for, fails the whole answer:
    the job exits non-zero naming the path, and the harness reads that as
    nothing known rather than as nothing filed.

  * **this repository's own settings.** The settings this repository's
    tracker block carries are what its own runs ask under, so what a scope
    costs under them is the number of batches its own `search_batch` says, or
    one reading where its own `search_limit` makes that the cheaper.

  * **where the searching reaches.** Only the query job searches for paths: a
    filing that carries paths searches for its key and for none of its paths,
    and the item job searches for nothing.

Every absence asserted here carries a demonstration that it can fail:

  * "no per-path search was made" sits beside the same scope against a fake
    whose batched search fails and against one whose page fills to the limit,
    where the per-path searches are made and are counted;
  * "a filing searches for none of its paths" sits beside the query job on the
    same paths, which searches for every one of them.

Nothing here reaches a network or a model: the adapter is run against the fake
`gh` `tests/conftest.py` writes, named in the environment, and every question
is put through `filed_query.query` — the harness's own path, under the
harness's own default bound.
"""
from __future__ import annotations

import contextlib
import math
import os
import re
from pathlib import Path

import conftest
import github_tracker
from test_filed_query import (  # noqa: F401 - shared idioms and fixtures
    BATCHED_SEARCH_CALL,
    DEFAULTS,
    FAIL_VARIABLE,
    ISSUE_LIST_CALL,
    ITEM_JOB,
    LEDGER_VARIABLE,
    PATH_MARKER,
    QUERY_JOB,
    READ_ATTEMPTS,
    SEARCH_BATCH_SETTING,
    SEARCH_LIMIT_SETTING,
    STUB_ENVIRONMENT,
    THIS_REPOSITORYS_BLOCK,
    THIS_REPOSITORYS_SETTINGS,
    asked_the_adapter,
    file_through_the_adapter,
    knows_nothing,
    ledger_state,
    stub_tracker,
)

#: The adapter's declared batch size and page limit: what a scope is measured
#: against where a test sets neither, read from the declaration rather than
#: written here.
BATCH = int(DEFAULTS[SEARCH_BATCH_SETTING])
LIMIT = int(DEFAULTS[SEARCH_LIMIT_SETTING])

#: The scope the failure this story exists against was measured at: story-130's
#: post-story inspection carried sixty files, one search cost roughly 0.85
#: seconds, and the query is held to the harness's default bound.
THE_SCOPE_THAT_DID_NOT_ANSWER = 60


def scope_of(size: int) -> tuple[str, ...]:
    """A question's worth of paths, distinct and in a stable order."""
    return tuple(f"src/module_{index:03d}.py" for index in range(size))


def a_limit_searched_under(searches: int) -> int:
    """A page limit under which a scope costing `searches` searches is searched
    for: one reading of every filed brief, up to that limit, takes as many
    requests, and the job reads every brief only where that is fewer."""
    return searches * github_tracker.ISSUES_PER_REQUEST


def a_tracker_shown_to_answer_for_any_of(tmp_path: Path, paths) -> tuple[dict, Path]:
    """The fake `gh` holding one brief, about the first of `paths` alone. The
    first search for several of them answers it, and only a tracker answering
    for any of them does, so no search is spent finding that out."""
    environment, ledger = stub_tracker(tmp_path)
    conftest.seed_tracker_issues(ledger, [conftest.filed_body(paths[:1])])
    return environment, ledger


def terms_of(search: str) -> list[str]:
    """The markers one search carried, read as the adapter writes them: quoted
    runs joined by OR, or the whole text where a search carries no quotes."""
    quoted = re.findall(r'"([^"]*)"', search)
    if quoted:
        return [term for term in quoted if term]
    return [search] if search else []


def paths_in(searches: list[str]) -> list[str]:
    """Which paths a list of searches asked about, with the marker removed.

    Sorted rather than deduplicated, so a path asked about twice is visible
    here as two entries rather than folded into one.
    """
    return sorted(term[len(PATH_MARKER):]
                  for one in searches for term in terms_of(one)
                  if term.startswith(PATH_MARKER))


class Searches:
    """Every search one question cost, held apart from the searches the filings
    before it cost.

    The fake records every search in one ledger, and a filing searches too — so
    what a scope cost is the slice of that list its question wrote: marked when
    the question is put and closed when it is answered. Both ends are needed,
    not just the first — a test that asks the same tracker a second question
    would otherwise read the second question's searches into the first
    question's bill.
    """

    def __init__(self, ledger: Path):
        self.ledger = ledger
        self.mark = len(ledger_state(ledger)["searches"])
        self.end: int | None = None

    def close(self) -> "Searches":
        """Fix the far end of the slice, at the moment its question answered."""
        self.end = len(ledger_state(self.ledger)["searches"])
        return self

    @property
    def made(self) -> list[str]:
        return ledger_state(self.ledger)["searches"][self.mark:self.end]

    @property
    def batched(self) -> list[str]:
        """The searches carrying more than one marker."""
        return [one for one in self.made if len(terms_of(one)) > 1]

    @property
    def per_path(self) -> list[str]:
        """The searches carrying exactly one marker, which is what a fallback
        and what the loop this story replaced both make."""
        return [one for one in self.made if len(terms_of(one)) == 1]


@contextlib.contextmanager
def stubbed(environment: dict, **overrides):
    """The fake tracker in this process's environment for the duration, plus
    whatever the test sets.

    The query is put through `filed_query.query`, which runs the adapter with
    the process environment it is called in — so the fake is reached, and
    made to fail, by setting that environment rather than by handing one over.
    """
    previous = dict(os.environ)
    os.environ.update({name: environment[name] for name in STUB_ENVIRONMENT})
    os.environ.update({name: str(value) for name, value in overrides.items()})
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(previous)


def answer_for(tmp_path: Path, environment: dict, paths, *, block=None,
               **overrides):
    """One question put to the adapter's query job, and what it cost.

    Returns `(answer, searches)`. `block` is the settings the tracker block
    carries beside the adapter's name and `overrides` is what the process
    environment carries beside the fake's. The bound is deliberately not
    overridden: every question here is answered under the harness's own
    default, which is the bound the job used to be killed at.
    """
    counted = Searches(Path(environment[LEDGER_VARIABLE]))
    with stubbed(environment, **overrides):
        answer = asked_the_adapter(tmp_path, environment, paths=paths,
                                   **(block or {}))
    return answer, counted.close()


def reported(answer) -> list[tuple]:
    """What an answer said, item by item, in a form two answers compare in."""
    return [(item.key, item.title, tuple(item.paths)) for item in answer.items]


def file_against(tmp_path: Path, environment: dict, key: str, paths) -> str:
    """One brief filed by the adapter's sync job, carrying `paths`.

    Filed through the sync job rather than written into the fake's ledger, so
    what the query job searches for is what the sync job wrote — the one
    marker declaration both of them refer to.
    """
    return file_through_the_adapter(
        tmp_path, environment, key=key,
        payload={"title": f"the finding filed under {key}",
                 "body": "what it says", "paths": list(paths)})


# ==========================================================================
# How many searches a scope costs
# ==========================================================================


def test_a_scope_costs_one_search_per_batch_rather_than_one_per_path(tmp_path):
    """The criterion the story turns on, counted at the tracker.

    The scope is deliberately not a multiple of the batch size, so the last
    short batch is one search of its own rather than something the arithmetic
    happens to absorb.
    """
    paths = scope_of(BATCH * 2 + 1)
    environment, _ledger = a_tracker_shown_to_answer_for_any_of(tmp_path, paths)
    batches = math.ceil(len(paths) / BATCH)

    answer, searches = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_searched_under(batches)})

    assert answer.answered is True, answer.reason
    assert len(searches.made) == batches
    assert len(searches.made) < len(paths)
    # Every path was asked about exactly once, and no search carried more than
    # one batch: the count above is the whole scope in fewer searches rather
    # than part of the scope in the right number of them.
    assert max(len(terms_of(one)) for one in searches.made) <= BATCH
    assert paths_in(searches.made) == sorted(paths)


def test_the_batch_size_setting_decides_how_many_searches_a_scope_costs(
        tmp_path):
    """The same scope asked under two batch sizes costs two different numbers
    of searches, each the number of batches its size makes — which is the
    setting being obeyed rather than a size the job fixed for itself."""
    paths = scope_of(7)
    environment, _ledger = a_tracker_shown_to_answer_for_any_of(tmp_path, paths)
    a_size_of_three = 3
    under = {SEARCH_LIMIT_SETTING: a_limit_searched_under(len(paths))}

    _answer, in_threes = answer_for(
        tmp_path, environment, paths,
        block={**under, SEARCH_BATCH_SETTING: a_size_of_three})
    _answer, in_ones = answer_for(
        tmp_path, environment, paths, block={**under, SEARCH_BATCH_SETTING: 1})

    assert len(in_threes.made) == math.ceil(len(paths) / a_size_of_three)
    assert max(len(terms_of(one)) for one in in_threes.made) <= a_size_of_three
    assert len(in_ones.made) == len(paths)
    assert len(in_threes.made) != len(in_ones.made)
    assert paths_in(in_threes.made) == paths_in(in_ones.made) == sorted(paths)


def test_the_scope_that_did_not_answer_is_answered_under_the_default_bound(
        tmp_path):
    """The failure this story exists against, driven at the size it happened at.

    Sixty paths were sixty searches and the command was killed at the harness's
    default bound partway through. The bound is not overridden here — the
    question is put through `filed_query.query` exactly as an inspection
    puts it — so an answer at all is an answer inside it, and the search count
    beside it is what makes that a property of the job rather than of this
    machine's speed.
    """
    paths = scope_of(THE_SCOPE_THAT_DID_NOT_ANSWER)
    environment, _ledger = a_tracker_shown_to_answer_for_any_of(tmp_path, paths)
    batches = math.ceil(len(paths) / BATCH)

    answer, searches = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_searched_under(batches)})

    assert answer.answered is True, answer.reason
    assert len(searches.made) == batches
    assert len(searches.made) < len(paths)
    assert paths_in(searches.made) == sorted(paths)


def test_this_repositorys_own_settings_decide_what_a_scope_costs(tmp_path):
    """The settings this repository's tracker block carries are what its own
    runs ask under, so a scope costs the number of batches its own batch
    setting makes — whether the block sets one or leaves it at the default —
    or one reading of every filed brief, where its own page limit makes that
    take fewer requests."""
    paths = scope_of(THE_SCOPE_THAT_DID_NOT_ANSWER)
    environment, _ledger = a_tracker_shown_to_answer_for_any_of(tmp_path, paths)
    batches = math.ceil(
        len(paths) / int(THIS_REPOSITORYS_SETTINGS[SEARCH_BATCH_SETTING]))
    is_read_whole = a_limit_searched_under(batches) \
        > int(THIS_REPOSITORYS_SETTINGS[SEARCH_LIMIT_SETTING])

    answer, searches = answer_for(tmp_path, environment, paths,
                                  block=THIS_REPOSITORYS_BLOCK)

    assert answer.whole, answer.reason
    assert len(answer.items) == 1
    assert len(searches.made) == (1 if is_read_whole else batches)
    assert paths_in(searches.made) == ([] if is_read_whole else sorted(paths))


# ==========================================================================
# What the batched answer says
# ==========================================================================


def test_the_batched_answer_is_the_answer_the_per_path_loop_gave(tmp_path):
    """The same tracker state, asked in batches, with the batch size set to
    one — which is the loop this story replaced — and with that loop costing
    more than one reading of every filed brief, which then answers it.

    They must agree in every item, every key, every title and every path
    attribution, and must differ in what they cost. One of the filed briefs
    carries markers in two different batches on purpose: two searches return
    it, so a union that stopped deduplicating by url would report it twice
    here and nowhere else. The batch size is this case's own, small enough
    that a page limit the adapter takes spares the per-path loop the reading.
    """
    environment, _ledger = stub_tracker(tmp_path)
    batch = 3
    paths = scope_of(batch * 2 + 1)
    spanning = file_against(tmp_path, environment, "k-across-two-batches",
                            [paths[0], paths[batch]])
    inside = file_against(tmp_path, environment, "k-inside-one-batch",
                          [paths[batch + 1]])
    searched = {SEARCH_LIMIT_SETTING: a_limit_searched_under(len(paths))}

    batched, batched_cost = answer_for(
        tmp_path, environment, paths, block={**searched, SEARCH_BATCH_SETTING: batch})
    per_path, per_path_cost = answer_for(
        tmp_path, environment, paths, block={**searched, SEARCH_BATCH_SETTING: 1})
    read, read_cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_searched_under(1), SEARCH_BATCH_SETTING: 1})

    assert batched.answered is per_path.answered is read.answered is True, batched.reason
    assert reported(batched) == reported(per_path) == reported(read)
    assert {item.key for item in batched.items} == {spanning, inside}
    assert len(batched.items) == len({item.key for item in batched.items}) == 2
    # The item whose markers span two batches keeps both of its paths and is
    # reported once, which is the union deduplicating rather than concatenating.
    across = [item for item in batched.items if item.key == spanning][0]
    assert set(across.paths) == {paths[0], paths[batch]}

    # The same answer, at a different price: what changed is the number of
    # searches and nothing the answer says.
    assert len(per_path_cost.made) == len(paths)
    assert len(batched_cost.made) == math.ceil(len(paths) / batch)
    assert len(read_cost.made) == 1


# ==========================================================================
# The two answers a batch's search cannot be trusted for
# ==========================================================================


def test_a_batch_whose_search_failed_is_re_asked_one_path_at_a_time(tmp_path):
    """A tracker that answers a per-path search and refuses a batched one.

    That is the tracker the fallback exists for — one whose limit on how long a
    query may be is tighter than this one's — and against it the whole question
    is still answered, with the item that was filed in it.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH + 2)
    filed = file_against(tmp_path, environment, "k-1", [paths[1]])

    answer, searches = answer_for(tmp_path, environment, paths,
                                  **{FAIL_VARIABLE: BATCHED_SEARCH_CALL})

    assert answer.answered is True, answer.reason
    assert [item.key for item in answer.items] == [filed]
    assert set(answer.items[0].paths) == {paths[1]}
    # Every batch was tried and every batch's paths were then asked about one
    # at a time, which is the fallback rather than a batch quietly skipped.
    # Each batch is asked as many times as a refused read is given attempts,
    # because a search is a read and this tracker refuses every one of them —
    # so the count is per batch rather than per search, and the number of
    # attempts is read out of the adapter's declaration rather than written
    # here.
    assert len(searches.batched) == \
        math.ceil(len(paths) / BATCH) * READ_ATTEMPTS
    assert paths_in(searches.per_path) == sorted(paths)


def test_a_per_path_search_that_fails_after_the_fallback_fails_the_answer(
        tmp_path):
    """What is filed is reported as not known rather than as nothing filed.

    Driven twice over: at the job, where the exit status is non-zero and the
    words name the path that could not be searched for, and through the
    harness, which reads that as knowing nothing.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH + 2)
    broken = {**environment, FAIL_VARIABLE: ISSUE_LIST_CALL}

    result = conftest.run_tracker_job(
        QUERY_JOB, {"paths": list(paths)}, conftest.tracker_settings(),
        broken, cwd=tmp_path)

    assert result.returncode != 0, result.stdout
    assert any(path in result.stderr for path in paths), result.stderr

    answer, _cost = answer_for(tmp_path, environment, paths,
                               **{FAIL_VARIABLE: ISSUE_LIST_CALL})
    assert knows_nothing(answer)

    # The control: the same scope against the same fake, refusing nothing, is
    # answered, so the exit status and the nothing known above are the
    # refusal's and not what any question to this fake gets.
    unbroken = conftest.run_tracker_job(
        QUERY_JOB, {"paths": list(paths)}, conftest.tracker_settings(),
        environment, cwd=tmp_path)
    assert unbroken.returncode == 0, unbroken.stderr


def test_a_batch_whose_page_filled_to_the_limit_is_re_asked_one_path_at_a_time(
        tmp_path):
    """A filled page is a page the tracker may have truncated, and a truncated
    page read as complete is a duplicate filed.

    The two halves are the same scope against the same tracker state, and the
    only thing that differs is the limit one search is capped at. Under the
    default limit the page is complete, one search answers and no per-path
    search is made — which is the control for the absence. Under a limit
    smaller than the number of briefs filed against the batch, the page comes
    back full, the batch is re-asked path by path, and the answer carries the
    brief the truncated page had cut off.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(4)
    filed = [file_against(tmp_path, environment, f"k-{index}", [path])
             for index, path in enumerate(paths)]
    a_limit_the_page_fills = len(paths) - 1
    assert a_limit_the_page_fills < len(filed) <= LIMIT

    complete, unfilled_cost = answer_for(tmp_path, environment, paths)

    assert complete.answered is True, complete.reason
    assert {item.key for item in complete.items} == set(filed)
    assert len(unfilled_cost.made) == 1
    assert unfilled_cost.per_path == []

    truncated, filled_cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_the_page_fills})

    assert truncated.answered is True, truncated.reason
    # The whole answer, including the brief the filled page did not carry: the
    # batched search returned three of the four, so an answer carrying four is
    # the per-path searches having been made and read.
    assert {item.key for item in truncated.items} == set(filed)
    assert len(truncated.items) == len(filed)
    assert len(filled_cost.batched) == 1
    assert paths_in(filled_cost.per_path) == sorted(paths)


# ==========================================================================
# Where the searching reaches
# ==========================================================================


def test_only_the_query_job_searches_for_paths(tmp_path):
    """A filing that carries paths searches for its key and for none of its
    paths, and publishing onto an item searches for nothing.

    The query job on the same paths is the control for the absence: it
    searches for every one of them, so a count of none above is a job that
    did not search for paths rather than a ledger that does not record them.
    """
    paths = scope_of(3)
    environment, ledger = a_tracker_shown_to_answer_for_any_of(tmp_path, paths)

    counted = Searches(ledger)
    url = file_against(tmp_path, environment, "k-carrying-paths", paths)
    filing = counted.close()

    assert filing.made, "a filing searches for its key at least"
    assert paths_in(filing.made) == []

    publishing = Searches(ledger)
    result = conftest.run_tracker_job(
        ITEM_JOB, {"key": url, "story_id": "story-131", "document": "text"},
        conftest.tracker_settings(), environment, cwd=tmp_path)
    publishing.close()
    assert result.returncode == 0, result.stderr
    assert publishing.made == []

    _answer, querying = answer_for(tmp_path, environment, paths)
    assert paths_in(querying.made) == sorted(paths)
