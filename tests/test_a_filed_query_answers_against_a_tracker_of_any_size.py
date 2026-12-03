"""story-160 validation: the dedupe query answers for a change of any size
against a tracker of any size.

Story-131 stopped the number of searches being proportional to the scope, and
`tests/test_a_filed_query_scales_with_its_scope.py` holds that: a scope costs
one search per batch, a batch whose page fills or whose search fails is re-asked
one path at a time. What returned by a different road is the cost of that
fallback on a tracker that has held every brief of a long-running repository:
a batch whose page fills at the old limit of 50 is re-asked once per path, so
the fallback multiplies the batch's cost by its size and a 60-file scope in
which two or three batches fill runs past the harness's bound. And the per-path
search the fallback makes had no page-fill check of its own, so a single path
with more briefs against it than a page holds was answered short and reported
as whole.

This story raised the page limit to a size the fallback is not reached at,
gave the per-path search the page-fill check the batched one had, and declared
an item cap in this repository's configuration the whole answer fits under.
The query job is now the GitHub adapter's, run in this process, and the page
limit is its `search_limit` setting. The subjects, kept apart:

  * **a scope answered without the fallback.** Sixty paths against a fake
    tracker where every batch holds more briefs than the old page of 50 held,
    asked under a page limit above what any batch holds: counted at the
    tracker, it costs one batched search per batch and no per-path search, is
    answered under the harness's default bound, and carries every brief filed
    against the scope with its per-item path attribution. The seeded count is
    asserted against the old page size, so a fake that seeded too few to have
    filled the old page proves nothing and says so. The limit is the test's
    own rather than the declared default, because the default is a decision
    about the deployment and what is proved here is what a limit above every
    batch buys, whatever the default is.

  * **a per-path page that fills is refused.** There is nothing narrower than
    one path to re-ask, so a per-path page holding the limit is a page the
    tracker may have truncated with no way to find out. Driven at the job,
    where the exit is non-zero and the refusal names the path and the limit,
    and through the harness, which reads it as nothing known. Its
    discriminating control is a limit the batched page fills and no per-path
    page does, where the fallback runs and answers whole.

  * **a page limit above what one GitHub search answers is refused.** Since
    story-290 the adapter declares GitHub's per-search cap beside its page
    limit, and a limit above it is refused when the configuration is read, so
    a page GitHub cut at its cap is never read as complete. Read from the
    adapter's declaration rather than written here, and driven through the
    harness, where the refusal is the query's reason and the fake is never
    searched.

  * **the item cap and the bound this repository's configuration declares or
    leaves out.** `.harness/config.yaml` is a shipped artifact and the
    subject: whatever it declares at `filed_query_max_items` and
    `filed_query_timeout_seconds` is what `resolve_settings` reads, and where
    it declares nothing the source default is. What either value is, and
    whether it is declared at all, is a decision about this deployment, so it
    is read rather than restated. A question answered with more items than
    the source default carries them all under a cap a configuration declares,
    and drops the excess under the default, saying so.

Every absence asserted here carries a demonstration that it can fail:

  * "no per-path search was made" against the seeded tracker sits beside the
    same scope under a forced limit its batched pages fill, where the per-path
    searches are made and counted — and where the answer is the same items,
    which is the fallback and the batched search agreeing at this size;
  * "nothing was dropped from the answer" under a declared cap sits beside the
    same answer under the source default, where the excess is dropped and
    named;
  * "the fake was never searched" under a limit above the cap sits beside the
    same question at the cap, where the fake is searched and answers.

Nothing here reaches a network or a model: the adapter is run against the fake
`gh` `tests/conftest.py` writes, and every question through the harness goes
through `filed_query.query` under the harness's own default bound.
"""
from __future__ import annotations

import math
from pathlib import Path

import pytest

import adapters
import conftest
import filed_query
import github_tracker
import harness_config
import tracker

from test_a_filed_query_scales_with_its_scope import (  # noqa: F401
    BATCH,
    LIMIT,
    Searches,
    THE_SCOPE_THAT_DID_NOT_ANSWER,
    answer_for,
    file_against,
    paths_in,
    reported,
    scope_of,
    stubbed,
)
from test_filed_query import (  # noqa: F401 - shared idioms and fixtures
    DEFAULT_MAX_ITEMS,
    DEFAULT_TIMEOUT_SECONDS,
    LEDGER_VARIABLE,
    MAX_ITEMS_KEY,
    QUERY_JOB,
    REPO_ROOT,
    SEARCH_LIMIT_SETTING,
    TIMEOUT_KEY,
    knows_nothing,
    stub_tracker,
)

#: The page one search was capped at before this story, which is the size the
#: measured batch filled: a batch carrying the coordinator's path matched 106
#: of the tracker's 198 issues on 2026-09-17, and one path alone matched 75.
#: A measurement rather than a value read off the tree, because the tree no
#: longer carries it — it is what the seeded tracker below must exceed to have
#: reproduced the failure.
THE_PAGE_THAT_FILLED = 50


def answer_under(tmp_path: Path, environment: dict, paths, *,
                 config: dict | None = None, block: dict | None = None,
                 **overrides):
    """`answer_for`, with a configuration handed to the query as well.

    The item cap is a configuration key `filed_query.query` reads out of the
    target's config, beside the tracker block rather than inside it — so it
    goes in the config dict handed to the query, while a forced page limit
    goes in the tracker block. The searches are counted on the same ledger
    `answer_for` counts on.
    """
    counted = Searches(Path(environment[LEDGER_VARIABLE]))
    with stubbed(environment, **overrides):
        answer = filed_query.query(
            paths, {**conftest.tracker_block(**(block or {})), **(config or {})},
            target_root=tmp_path)
    return answer, counted.close()


# ==========================================================================
# The seeded tracker: more briefs against every batch than the old page held
# ==========================================================================


def seed_every_batch_past_the_old_page(tmp_path: Path, environment: dict,
                                       paths) -> dict[str, tuple[str, ...]]:
    """Briefs filed so that every batch of `paths` matches more than the old
    page of 50 held. The cases that ask this tracker supply every page limit
    they ask it under, so where the declared default sits decides nothing here.

    Each spanning brief carries one path from every batch, so one filing counts
    against every batch's search at once and a brief's markers spanning every
    batch is exactly what a union that stopped deduplicating would report
    several times. A few briefs are filed against a single path beside them, so
    the per-item attribution asserted on the answer is not the same set of
    paths on every item.

    Returns each filed brief's key mapped to the paths it was filed against.
    """
    batches = math.ceil(len(paths) / BATCH)
    filed: dict[str, tuple[str, ...]] = {}
    for index in range(THE_PAGE_THAT_FILLED + 1):
        # The paths rotate through each batch, so the briefs against one batch
        # are spread across its paths rather than stacked on one of them: no
        # single path holds more than a page, which is the property that keeps
        # the forced-limit control below in the fallback rather than refused.
        carrying = tuple(
            paths[batch * BATCH + (index % BATCH)]
            for batch in range(batches)
            if batch * BATCH + (index % BATCH) < len(paths))
        filed[file_against(tmp_path, environment, f"k-spanning-{index}",
                           carrying)] = carrying
    for batch in range(batches):
        single = (paths[batch * BATCH],)
        filed[file_against(tmp_path, environment, f"k-single-in-{batch}",
                           single)] = single
    return filed


def briefs_against_each_batch(filed: dict[str, tuple[str, ...]],
                              paths) -> list[int]:
    """How many filed briefs each batch's search matches, by batch."""
    return [
        sum(1 for carrying in filed.values()
            if any(path in carrying for path in paths[start:start + BATCH]))
        for start in range(0, len(paths), BATCH)]


def test_a_scope_whose_every_batch_outgrew_the_old_page_answers_without_the_fallback(
        tmp_path):
    """The criterion the story turns on, counted at the tracker.

    Sixty paths, every batch holding more briefs than the old page of 50 held:
    at the old limit every batched page filled and every batch was re-asked
    once per path, which is where the bound went. Under a limit above what any
    batch holds no page fills, the scope costs one search per batch and no
    per-path search, and the answer is whole. The limit is supplied here
    rather than left to the declared default: whether the default is such a
    limit for a given tracker is the deployment's choice, and what this case
    proves is what such a limit buys. The bound is deliberately not overridden
    — the question is put through `filed_query.query` exactly as an inspection
    puts it — so an answer at all is an answer inside it, and the search count
    is what makes that a property of the job rather than of this machine.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(THE_SCOPE_THAT_DID_NOT_ANSWER)
    filed = seed_every_batch_past_the_old_page(tmp_path, environment, paths)

    # The precondition the test exists on: every batch outgrew the old page.
    # Asserted rather than assumed, so a seeding that fell short would fail
    # here rather than pass the assertions below on a tracker that never
    # reproduced the failure.
    per_batch = briefs_against_each_batch(filed, paths)
    assert len(per_batch) == math.ceil(len(paths) / BATCH)
    assert all(THE_PAGE_THAT_FILLED < count for count in per_batch), per_batch
    a_limit_no_batch_fills = max(per_batch) + 1

    answer, searches = answer_under(
        tmp_path, environment, paths, config={MAX_ITEMS_KEY: len(filed)},
        block={SEARCH_LIMIT_SETTING: a_limit_no_batch_fills})

    assert answer.answered is True, answer.reason
    assert len(searches.made) == math.ceil(len(paths) / BATCH)
    assert searches.per_path == []
    assert paths_in(searches.batched) == sorted(paths)

    # Every brief, once, with the paths it was filed against — the spanning
    # briefs came back from every batch's search and are reported once each.
    assert {item.key: tuple(sorted(item.paths)) for item in answer.items} == \
        {key: tuple(sorted(carrying)) for key, carrying in filed.items()}
    assert len(answer.items) == len(filed)
    assert answer.excluded == ()


def test_the_same_scope_under_a_limit_its_pages_fill_is_re_asked_and_agrees(
        tmp_path):
    """The control for the absence above, and story-131's property at this
    size: under a limit the batched pages fill, every batch is re-asked one
    path at a time, the per-path searches are made and counted, and the
    fallback's answer is the same items as the batched one.

    The forced limit is above what any single path holds, so it is the batched
    page alone that fills; the per-path refusal is the next section's subject.
    The answer it is compared with is asked under the limit the case above
    supplies, so the two halves differ in the limit and in nothing else.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(THE_SCOPE_THAT_DID_NOT_ANSWER)
    filed = seed_every_batch_past_the_old_page(tmp_path, environment, paths)
    per_batch = briefs_against_each_batch(filed, paths)
    most_against_one_path = max(
        sum(1 for carrying in filed.values() if path in carrying)
        for path in paths)
    a_limit_the_batched_pages_fill = most_against_one_path + 1
    assert a_limit_the_batched_pages_fill < min(per_batch)
    a_limit_no_batch_fills = max(per_batch) + 1

    whole, unfilled_cost = answer_under(
        tmp_path, environment, paths, config={MAX_ITEMS_KEY: len(filed)},
        block={SEARCH_LIMIT_SETTING: a_limit_no_batch_fills})
    fallen_back, filled_cost = answer_under(
        tmp_path, environment, paths,
        config={MAX_ITEMS_KEY: len(filed)},
        block={SEARCH_LIMIT_SETTING: a_limit_the_batched_pages_fill})

    assert whole.answered is fallen_back.answered is True, fallen_back.reason
    assert unfilled_cost.per_path == []
    assert len(filled_cost.batched) == math.ceil(len(paths) / BATCH)
    assert paths_in(filled_cost.per_path) == sorted(paths)
    assert sorted(reported(fallen_back)) == sorted(reported(whole))
    assert len(fallen_back.items) == len(filed)


# ==========================================================================
# A per-path page that fills is refused rather than answered short
# ==========================================================================


def a_path_holding_more_than_a_page(tmp_path: Path, environment: dict,
                                    paths, *, briefs: int) -> tuple[str, list]:
    """One path with `briefs` filed against it, inside a scope of `paths`."""
    hot = paths[1]
    filed = [file_against(tmp_path, environment, f"k-hot-{index}", [hot])
             for index in range(briefs)]
    return hot, filed


def test_a_per_path_page_that_fills_fails_the_whole_answer_at_the_job(
        tmp_path):
    """Driven at the job: the exit status is non-zero and the refusal, which is
    the last thing it says, names the path whose page filled and the limit it
    filled — and not a path whose page did not.

    The control is the same question under a limit no page fills, which the
    job answers with a zero exit, so the non-zero exit above is the filled
    page's and not what any question to this tracker gets.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH + 2)
    hot, filed = a_path_holding_more_than_a_page(tmp_path, environment, paths,
                                                 briefs=3)
    a_limit_one_path_fills = len(filed) - 1
    a_limit_no_page_fills = len(filed) + 1

    result = conftest.run_tracker_job(
        QUERY_JOB, {"paths": list(paths)},
        conftest.tracker_settings(
            **{SEARCH_LIMIT_SETTING: a_limit_one_path_fills}),
        environment, cwd=tmp_path)

    assert result.returncode != 0, result.stdout
    refusal = result.stderr.strip().splitlines()[-1]
    assert hot in refusal, result.stderr
    assert str(a_limit_one_path_fills) in refusal, result.stderr
    assert paths[0] not in refusal, result.stderr

    unfilled = conftest.run_tracker_job(
        QUERY_JOB, {"paths": list(paths)},
        conftest.tracker_settings(
            **{SEARCH_LIMIT_SETTING: a_limit_no_page_fills}),
        environment, cwd=tmp_path)
    assert unfilled.returncode == 0, unfilled.stderr


def test_a_per_path_page_that_fills_is_read_as_nothing_known(tmp_path):
    """Driven through the harness: with the limit forced below the number of
    briefs against one path, a scope containing that path is answered as
    nothing known rather than as an answer carrying the truncated page; the
    same scope under a limit no page fills is answered with every brief."""
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH + 2)
    hot, filed = a_path_holding_more_than_a_page(tmp_path, environment, paths,
                                                 briefs=3)
    a_limit_one_path_fills = len(filed) - 1
    a_limit_no_page_fills = len(filed) + 1

    refused, refused_cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_one_path_fills})

    assert knows_nothing(refused)
    assert hot in refused.reason, refused.reason
    # The batched page filled first and the fallback ran: the refusal came
    # from a per-path search, not from the batched one being read short.
    assert len(refused_cost.batched) >= 1
    assert hot in paths_in(refused_cost.per_path)

    whole, whole_cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_no_page_fills})

    assert whole.answered is True, whole.reason
    assert {item.key for item in whole.items} == set(filed)
    assert all(tuple(item.paths) == (hot,) for item in whole.items)
    assert whole_cost.per_path == []


def test_a_limit_only_the_batched_page_fills_still_falls_back_and_answers(
        tmp_path):
    """The discriminating control: the refusal is for a per-path page that
    fills, not for a batched page that fills.

    Several briefs on one path and one each on two others in the same batch: a
    limit one short of their total, and above what the hot path holds, fills
    the batched page and no per-path page, so the batch is re-asked one path
    at a time and answered whole — the fallback story-131 added, still running
    beneath the refusal this story added.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH)
    hot, on_hot = a_path_holding_more_than_a_page(tmp_path, environment, paths,
                                                  briefs=3)
    beside = [file_against(tmp_path, environment, f"k-beside-{index}", [path])
              for index, path in enumerate((paths[2], paths[3]))]
    filed = set(on_hot) | set(beside)
    a_limit_only_the_batch_fills = len(filed) - 1
    assert len(on_hot) < a_limit_only_the_batch_fills < len(filed)

    answer, cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_only_the_batch_fills})

    assert answer.answered is True, answer.reason
    assert {item.key for item in answer.items} == filed
    assert len(cost.batched) == 1
    assert paths_in(cost.per_path) == sorted(paths)


# ==========================================================================
# A page limit above what one GitHub search answers is refused
#
# A page is read as filled when it holds the limit. GitHub answers at most a
# fixed number of results to one search however many are asked for, so under a
# limit above that number a page cut at GitHub's cap holds fewer than the limit
# and would read as complete. story-290 refuses such a limit when the
# configuration is read. The cap is read from the adapter, which declares it
# once, beside the setting it bounds.
# ==========================================================================


def search_limit_declaration() -> adapters.Setting:
    """The adapter's declaration of its page limit."""
    return next(one for one in github_tracker.SETTINGS
                if one.name == SEARCH_LIMIT_SETTING)


#: The most results one GitHub search answers, as the adapter declares it.
SEARCH_CAP = github_tracker.SEARCH_RESULT_CAP


def test_the_page_limit_is_bounded_by_the_cap_the_adapter_declares():
    """The setting's declared maximum is the cap, and its default sits within it,
    so "adapter: github" alone is never refused for it."""
    declared = search_limit_declaration()
    assert declared.maximum == SEARCH_CAP
    assert declared.default <= SEARCH_CAP


def test_a_page_limit_above_the_cap_is_refused_when_the_configuration_is_read():
    """One problem, naming the setting, the value given and the cap.

    The control is the same configuration at the cap, which carries no
    problem, so the refusal is the value being above the cap rather than a
    page limit refused whatever it is.
    """
    above = str(SEARCH_CAP + 1)

    found = tracker.problems(conftest.tracker_block(**{SEARCH_LIMIT_SETTING: above}))

    assert len(found) == 1, found
    assert SEARCH_LIMIT_SETTING in found[0], found[0]
    assert above in found[0], found[0]
    assert str(SEARCH_CAP) in found[0].replace(above, ""), found[0]

    assert tracker.problems(
        conftest.tracker_block(**{SEARCH_LIMIT_SETTING: str(SEARCH_CAP)})) == []


def test_a_query_under_a_page_limit_above_the_cap_asks_github_nothing(tmp_path):
    """Through the harness, which never refuses a query: the refusal is the
    answer's reason, the answer is nothing known, and the fake was never
    searched — so no page cut at GitHub's cap is ever read as complete.

    The control for "never searched" is the same question to the same fake at
    the cap, which is searched and answers with the brief filed against the
    scope.
    """
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH)
    filed = file_against(tmp_path, environment, "k-under-the-cap", [paths[0]])

    refused, refused_cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: str(SEARCH_CAP + 1)})

    assert knows_nothing(refused)
    assert SEARCH_LIMIT_SETTING in refused.reason, refused.reason
    assert refused_cost.made == []

    at_the_cap, at_the_cap_cost = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: str(SEARCH_CAP)})

    assert at_the_cap.answered is True, at_the_cap.reason
    assert [item.key for item in at_the_cap.items] == [filed]
    assert at_the_cap_cost.made, "the question at the cap made no search"


# ==========================================================================
# The item cap and the bound this repository declares or leaves out
# ==========================================================================


def this_repositorys_config() -> dict:
    return harness_config.load_config(REPO_ROOT)


#: Each configured value a query's settings carry: its key, the source default
#: it takes where a configuration leaves it out, how resolution reads what a
#: configuration declares, and the field of the settings it lands in.
SETTINGS_VALUES = {
    MAX_ITEMS_KEY: (DEFAULT_MAX_ITEMS, int, "max_items"),
    TIMEOUT_KEY: (DEFAULT_TIMEOUT_SECONDS, float, "timeout"),
}


@pytest.mark.parametrize("key", sorted(SETTINGS_VALUES))
def test_what_this_repository_declares_or_leaves_out_is_what_the_settings_read(
        key: str):
    """A shipped artifact and the subject: whatever `.harness/config.yaml`
    declares at each of the query's keys is what the harness's own resolution
    reads, and where it declares nothing the source default is. Which of the
    two this repository does, and at what value, is a decision about this
    deployment, so the expected value is read from the file and the source
    rather than written here."""
    default, read_as, field = SETTINGS_VALUES[key]
    config = this_repositorys_config()

    settings, problem = filed_query.resolve_settings(config)

    assert problem == ""
    assert settings is not None
    expected = read_as(config[key]) if key in config else default
    assert getattr(settings, field) == expected, (key, config.get(key))


def test_the_configured_cap_is_what_the_query_obeys_rather_than_the_default(
        tmp_path):
    """A question answered with more items than the source default: under a
    cap a configuration declares above that many, every item is carried and
    nothing is dropped; under the default the excess is dropped and the drop
    is named — which is the control for the empty `excluded` above, and the
    item the inspector never dedupes against. The cap is this case's own, so
    what this repository happens to declare does not decide it, and so is the
    page limit both halves are asked under, so where the declared default sits
    does not decide whether a page fills."""
    environment, _ledger = stub_tracker(tmp_path)
    paths = scope_of(BATCH)
    filed = {file_against(tmp_path, environment, f"k-{index}",
                          [paths[index % len(paths)]])
             for index in range(DEFAULT_MAX_ITEMS + 1)}
    a_cap_every_item_fits_under = len(filed)
    a_limit_no_page_fills = len(filed) + 1

    under_the_configured_cap, _ = answer_under(
        tmp_path, environment, paths,
        config={MAX_ITEMS_KEY: a_cap_every_item_fits_under},
        block={SEARCH_LIMIT_SETTING: a_limit_no_page_fills})
    under_the_default, _ = answer_for(
        tmp_path, environment, paths,
        block={SEARCH_LIMIT_SETTING: a_limit_no_page_fills})

    assert under_the_configured_cap.answered is True, \
        under_the_configured_cap.reason
    assert {item.key for item in under_the_configured_cap.items} == filed
    assert under_the_configured_cap.excluded == ()

    assert under_the_default.answered is True, under_the_default.reason
    assert len(under_the_default.items) == DEFAULT_MAX_ITEMS
    assert {item.key for item in under_the_default.items} < filed
    stated = " ".join(under_the_default.excluded)
    assert MAX_ITEMS_KEY in stated, stated
    assert str(len(filed) - DEFAULT_MAX_ITEMS) in stated, stated
