"""story-309 validation: a finding a verdict raises only to leave is listed or
filed, and never lost.

A verification that comes back from a fix may meet something that is true and
not worth sending the story back for, such as a missing test nobody asked for.
It had nowhere to say so: an entry of `declined_findings` naming a slug nothing
in the run held was recorded nowhere. Such an entry may now carry the finding
itself, in `finding`, with the files it is about in `paths`. With words in
`not_worth_filing` the run lists it; with a `classification` it files it as a
brief; with neither it reports it as one nothing can be filed for.

The subjects:

  * **which run keeps it** — named by an earlier verdict of the same attempt,
    by the verdict of an attempt a retry followed, or in a stretch a resume
    closed, the finding is listed or filed at completion all the same, and
    nothing about the run's route changes;
  * **what outranks it** — a later verdict that fixes it, and a later verdict
    that decides it otherwise; and once a later verdict has asked for its
    fix, what an earlier one said of it does not come back where that fix is
    then lost, or is one the run could not make;
  * **a reason that says nothing** — empty, or only white space, it is a
    reason not given: the entry's other fields decide the finding, on the
    verdict that first raises it and on a later one, and a finding the attempt
    holds is declined by an entry raising it again;
  * **what it does not do** — on a slug the attempt already holds the words it
    carries are used nowhere, and an entry raising nothing on a slug nothing
    holds is still recorded nowhere;
  * **its brief** — its words once, its files, no correction, what the entry
    asked for and could not be read, the workflow the configuration names
    rather than the one the run was under, marked as supplied; and the one
    brief for the tests a run may not remove, which the severity the
    verifiers' prompts ask for carries past the harness's own severity floor;
  * **where the verdict that named those tests is kept** — where the
    verifiers' prompts send it to look, after a retry and after a resume;
  * **the verdict schema**, which accepts each shape and refuses a value of
    the wrong kind.

Every absence asserted here sits beside a case the same reading answers the
other way: a run that names nothing beside the run that names it, a fix beside
the silence that leaves the finding standing, a brief that says something could
not be read beside one that has nothing to say of it, and a finding raised in
an entry of its own, whose brief does carry the correction and the run's own
workflow.

The workflow these runs execute, the target, the findings and the driving are
the sibling modules'. Nothing here reaches a model: their guard on
`agent_runner.run_agent` is installed for every test.
"""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

import pytest

import conftest
import inspection
import schema_validator
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_reviewers_judgement_reaches_the_brief_and_outlives_the_run as judging
import test_inspection_findings_reach_the_story as inspected
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    VERDICT_SCHEMA,
    paragraph_containing,
    verifier_prompts,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)

PASS = inspected.PASS
FOUND, THIRD = judging.FOUND, judging.THIRD
verdict, repair_of = fixed.verdict, fixed.repair_of

#: The fields by which an entry raises the finding it names, the coordinator's
#: own names for them.
RAISED = story_inspection.RAISED_FIELD
PATHS = story_inspection.RAISED_PATHS
CLASSIFICATION = story_inspection.CLASSIFICATION
NOT_WORTH = judging.NOT_WORTH

# ==========================================================================
# The findings a verdict raises only to leave
# ==========================================================================

#: The judgements a brief needs, as the sibling's own finding gives them,
#: without the slug: the entry's own slug is the one the finding is filed by.
JUDGEMENTS = {name: value for name, value in fixed.OWN_CLASSIFICATION.items()
              if name != "slug"}


def raising(slug: str, words: str, *, reason: str, paths=(inspected.CHANGED_TEST,),
            small: str = "", **classified) -> dict:
    """A `declined_findings` entry raising the finding it names: to be listed
    where `small` gives the words, to be filed where `classified` gives a
    title or any other judgement in place of the sibling's, and neither where
    the caller gives neither."""
    entry = {"slug": slug, "reason": reason, RAISED: words, PATHS: list(paths)}
    if small:
        entry[NOT_WORTH] = small
    if classified:
        entry[CLASSIFICATION] = {**JUDGEMENTS, **classified}
    return entry


GAP_SLUG = "zzz-the-empty-list-case-is-checked"
GAP = "MARKER-GAP nothing checks that the helper refuses an empty list"
LISTED_WORDS = "MARKER-LISTED the code is right and nothing asks for the test"
LISTED = raising(GAP_SLUG, GAP, small=LISTED_WORDS,
                 reason="MARKER-GAP-REASON first noticed after the pass")

WORTH_SLUG = "zzz-the-neighbour-refuses-an-empty-list"
WORTH = "MARKER-WORTH the neighbouring helper accepts an empty list"
WORTH_TITLE = "MARKER-WORTH-TITLE The neighbouring helper refuses an empty list"
WORTH_REASON = "MARKER-WORTH-REASON no pass of this run is spent on it"
WORTH_PATHS = (inspected.SIBLING_FILE, inspected.CHANGED_TEST)
FILED = raising(WORTH_SLUG, WORTH, reason=WORTH_REASON, paths=WORTH_PATHS,
                title=WORTH_TITLE)


#: Each reason the verdict schema admits that gives none.
NO_REASON = {"empty": "", "spaces": "  \n"}

#: A drop and a restatement asked for in a form nobody can read.
UNREAD_DROP = {NOT_WORTH: "  \n"}
UNREAD_RESTATEMENT = {judging.RESTATEMENT: {judging.BODY: "  \n"}}

#: What an entry may carry beside the finding it raises, each with the clause
#: of the completion report the finding ends in for it and the judgement the
#: log keeps of the finding.
CARRYING = {
    "dropped": (
        {NOT_WORTH: LISTED_WORDS},
        "discarded", story_inspection.DROPPED_NOT_WORTH),
    "dropped-as-wrong": (
        {judging.WRONG: judging.EVIDENCE},
        "wrong", story_inspection.DROPPED_WRONG),
    "classified": (
        {CLASSIFICATION: JUDGEMENTS},
        "backlog", story_inspection.LEFT_TO_BE_FILED),
    "classified-beside-an-unread-drop": (
        {CLASSIFICATION: JUDGEMENTS, **UNREAD_DROP},
        "backlog", story_inspection.LEFT_TO_BE_FILED),
    "classified-beside-an-unread-restatement": (
        {CLASSIFICATION: JUDGEMENTS, **UNREAD_RESTATEMENT},
        "backlog", story_inspection.LEFT_TO_BE_FILED),
    "neither": (
        {}, "unclassified", story_inspection.LEFT_UNCLASSIFIED),
    "neither-beside-an-unread-drop": (
        UNREAD_DROP, "unclassified", story_inspection.LEFT_UNCLASSIFIED),
}

#: One entry of each kind with each of those reasons, by the two.
UNREASONED = {
    (kind, blank): {
        **raising(f"zzz-{kind}-{blank}",
                  f"MARKER-UNREASONED-{kind}-{blank} the helper misreads a list",
                  reason=reason),
        **beside}
    for kind, (beside, _, _) in CARRYING.items()
    for blank, reason in NO_REASON.items()}


def fix_of(entry: dict) -> dict:
    """A repairable entry of a later verdict acting on the finding `entry`
    raised: the sibling's repair of the verifier's own, naming that slug."""
    return {**fixed.UNRELATED,
            "location": f"{fixed.UNRELATED['location']} ({entry['slug']})",
            CLASSIFICATION: {**JUDGEMENTS, "slug": entry["slug"]}}


# ==========================================================================
# The three places a verdict naming one can stand, and what comes after it
# ==========================================================================


def in_the_same_attempt(tmp_path: Path, name: str, entries, later):
    """The first verdict names them beside a repair it asks for, and `later`
    is what the verifications that repair returns to say."""
    return judging.run_of(tmp_path, name, [
        verdict(repair=[repair_of(FOUND)], decline=entries), *later])


def before_a_retry(tmp_path: Path, name: str, entries, later):
    """The first attempt's failing verdict names them, and `later` is the
    second attempt's, whose inspection finds something else."""
    return judging.run_across(
        tmp_path, name, [[FOUND], [THIRD]],
        [judging.failing(decline=entries), *later])


def before_a_resume(tmp_path: Path, name: str, entries, later):
    """The stretch that stopped ended on the verdict naming them, and `later`
    is the resumed stretch's."""
    return judging.stopped_and_resumed(
        tmp_path, name, ([[FOUND]], [judging.failing(decline=entries)]),
        ([[THIRD]], list(later)))


NAMED = {"an earlier verdict of the same attempt": in_the_same_attempt,
         "an attempt a retry followed": before_a_retry,
         "a stretch a resume closed": before_a_resume}


def routing(run) -> tuple:
    """What the run did: how it ended, which stages ran in what order, and
    how many retries, passes and resumes it took."""
    state = run.state
    return (run.code, run.runner.calls, state["status"], state["retry_count"],
            state.get("resume_count"), state.get("correction_pass_count"),
            state.get("repair_pass_count"))


def completion_lines(run) -> str:
    """The filing line the run wrote at completion, empty where it wrote
    none."""
    return " ".join(one["message"] for one in inspected.filed_events(run))


@pytest.mark.parametrize("where", sorted(NAMED))
def test_one_dropped_is_listed_and_one_classified_is_filed_once(
        tmp_path, filings, where):
    """Whichever verdict of the run named them, and whatever the later ones
    did not say. The one it dropped is named in the completion line, in the
    completion report with the finding's own words, and in the judgement log
    with the finding as written, and nothing is filed for it. The one it
    classified is named in the completion line and among the findings sent to
    the backlog, and is filed once.

    The control is the same run naming neither: it takes the same route, so
    naming one sends the story nowhere, and the same readings find neither
    slug anywhere in it."""
    run = NAMED[where](tmp_path, "naming-both", [LISTED, FILED], [PASS])
    beside = NAMED[where](tmp_path, "naming-neither", [], [PASS])
    assert routing(run) == routing(beside)

    line = completion_lines(run)
    assert GAP_SLUG in line and WORTH_SLUG in line, line
    assert f"{inspection.NOT_WORTH_FILING}: 1" in line, line

    listed = judging.named(run, "discarded")[GAP_SLUG]
    assert GAP in listed and LISTED_WORDS in listed, listed
    kept = judging.judged(run)[GAP_SLUG]
    assert kept[judging.JUDGEMENT] == story_inspection.DROPPED_NOT_WORTH
    assert LISTED_WORDS in kept[judging.JUDGEMENT_WORDS]
    assert kept[judging.FINDING_AS_WRITTEN][RAISED] == GAP
    assert GAP_SLUG not in judging.queued(run)
    assert fixed.filed_once(filings, GAP_SLUG) == 0

    assert WORTH_SLUG in judging.named(run, "backlog")
    assert judging.brief(run, WORTH_SLUG)["title"] == WORTH_TITLE
    assert fixed.filed_once(filings, WORTH_SLUG) == 1

    for slug in (GAP_SLUG, WORTH_SLUG):
        assert slug not in completion_lines(beside)
        assert slug not in judging.report_of(beside)
        assert slug not in judging.judged(beside)
        assert slug not in judging.queued(beside)


@pytest.mark.parametrize("where", sorted(NAMED))
def test_a_later_fix_outranks_either(tmp_path, filings, where):
    """A later verdict asks for each to be fixed and the pass runs. Each is
    reported among the findings repaired within the run, and none is listed,
    kept in the judgement log or filed — one whose entry gave no reason as
    much as the two that gave one. The controls are the cases whose later
    verdict asks for no fix: the one above for those two, and the ones below
    for the rest, where the same readings find each there."""
    entries = [LISTED, FILED, *(UNREASONED[kind, blank]
                                for kind in ("dropped", "classified", "neither")
                                for blank in NO_REASON)]
    run = NAMED[where](tmp_path, "fixed-later", entries,
                       [verdict(repair=[fix_of(one) for one in entries]), PASS])
    for slug in (one["slug"] for one in entries):
        assert slug in judging.named(run, "repaired")
        assert slug not in judging.named(run, "discarded")
        assert slug not in judging.named(run, "backlog")
        assert slug not in judging.judged(run)
        assert slug not in judging.queued(run)
        assert slug not in completion_lines(run)
        assert fixed.filed_once(filings, slug) == 0


#: Each way a later attempt loses the fix of a finding it repaired, with where
#: the finding then ends: the clause of the completion report naming it, the
#: words that clause gives where a verdict wrote them, and the judgement the
#: log keeps.
FIX_LOST = {
    "rejected": ("backlog", "MARKER-FIX-REJECTED the source does not say so",
                 story_inspection.LEFT_TO_BE_FILED),
    "asked-for-again": ("abandoned", "",
                        story_inspection.ABANDONED_AND_LEFT_TO_BE_FILED),
    "declined": ("backlog", "MARKER-FIX-DECLINED the fix does not hold",
                 story_inspection.LEFT_TO_BE_FILED),
    "dropped": ("discarded", "MARKER-FIX-DROPPED not worth a story after all",
                story_inspection.DROPPED_NOT_WORTH),
}

#: One finding for each of those ways, as the first attempt names it only to be
#: listed.
LISTED_FIRST = {
    way: raising(f"zzz-fixed-then-{way}",
                 f"MARKER-LISTED-FIRST-{way} the helper misreads a list",
                 small=LISTED_WORDS, reason="MARKER-LISTED-FIRST-REASON")
    for way in FIX_LOST}


def losing_each_fix() -> list[dict]:
    """The later attempt's verdicts. The first repairs all of them, the one to
    be rejected under a decision. The next loses the fix of each: it rejects
    that decision and names the finding again to have the files restored,
    declines one by name, declines and drops another, and asks for the last
    again — as does every verdict after it until no repair pass is left."""
    fixes = {way: fix_of(entry) for way, entry in LISTED_FIRST.items()}
    slugs = {way: entry["slug"] for way, entry in LISTED_FIRST.items()}
    words = {way: said for way, (_, said, _) in FIX_LOST.items()}
    again = fixes["asked-for-again"]
    repairing_all = verdict(repair=[
        {**fix, fixed.DECISION: judging.copied(fixed.CHOSEN)}
        if way == "rejected" else fix for way, fix in fixes.items()])
    losing = verdict(
        repair=[fixes["rejected"], again],
        reject={slugs["rejected"]: words["rejected"]},
        decline=[{"slug": slugs["declined"], "reason": words["declined"]},
                 {"slug": slugs["dropped"], "reason": "MARKER-FIX-READ-AGAIN",
                  NOT_WORTH: words["dropped"]}])
    # The two above take a pass each, so the last of these meets none left.
    return [repairing_all, losing,
            *[verdict(repair=[again])] * (fixed.PASSES - 1)]


def what_became_of(run, slug: str) -> dict:
    """Everything the run says of one finding: where the report names it and
    on what ground, how the latest accounting and the judgement log keep it,
    the brief filed for it, and each later accounting event that names it."""
    return {
        "report": {name: judging.named(run, name).get(slug)
                   for name in clauses_naming(run, slug)},
        "left": recorded_as_left(run).get(slug),
        "judgement": judging.judged_aside_from_when(run).get(slug),
        "brief": judging.queued(run).get(slug, {}).get("payload"),
        "moves": [line for line in fixed.later_moves(run) if slug in line],
    }


@pytest.mark.parametrize("where", sorted(
    one for one in NAMED if NAMED[one] is not in_the_same_attempt))
def test_a_listing_does_not_come_back_over_a_fix_that_did_not_stand(
        tmp_path, filings, where):
    """The first attempt names each only to be listed, and the attempt after a
    retry, or the stretch after a resume, repairs each and then loses the fix.
    What the first attempt said of it no longer decides it. The one whose
    decision is rejected is filed once with the rejection as its ground; the
    one asked for again with no repair pass left is filed once as abandoned;
    and the two declined by name are said in the run's events to have moved
    from acted on to left, one of them filed once and the other dropped in the
    later words.

    The control is the same run whose first attempt names nothing: each ends
    the same way there, word for word, in every place the run says what became
    of it. That the first attempt's listing does decide a finding no later
    verdict deals with is the first case of this module."""
    run = NAMED[where](tmp_path, "listed-first", list(LISTED_FIRST.values()),
                       losing_each_fix())
    assert run.state["repair_pass_count"] == fixed.PASSES
    became = {way: what_became_of(run, entry["slug"])
              for way, entry in LISTED_FIRST.items()}
    for way, (clause, words, judgement) in FIX_LOST.items():
        one, slug = became[way], LISTED_FIRST[way]["slug"]
        assert list(one["report"]) == [clause], (way, one)
        assert words in one["report"][clause], (way, one)
        assert one["judgement"][judging.JUDGEMENT] == judgement, (way, one)
        filed = clause != "discarded"
        assert (one["brief"] is not None) == filed, (way, one)
        assert fixed.filed_once(filings, slug) == int(filed), way
        if filed:
            assert words in judging.closing(one["brief"]["body"]), (way, one)
    # One event says both, counting the findings it says it of.
    (said,), (said_of_the_other,) = (
        became[way]["moves"] for way in ("declined", "dropped"))
    assert said == said_of_the_other
    assert "2 of the checking stage's own moved from acted on to left" in said

    beside = NAMED[where](tmp_path, "never-listed", [], losing_each_fix())
    assert became == {way: what_became_of(beside, entry["slug"])
                      for way, entry in LISTED_FIRST.items()}


#: Each way the run can be unable to make a fix a verdict asks for, with the
#: clause of the completion report naming the finding and the judgement the log
#: keeps: a bound refuses the file, or no pass is left to make it in.
COULD_NOT_MAKE = {
    "refused": ("backlog", story_inspection.LEFT_TO_BE_FILED),
    "no-pass-left": ("abandoned",
                     story_inspection.ABANDONED_AND_LEFT_TO_BE_FILED),
}

#: One finding for each, as an earlier verdict names it only to be listed.
LISTED_THEN_ASKED_FOR = {
    way: raising(f"zzz-asked-for-then-{way}",
                 f"MARKER-LISTED-THEN-ASKED-{way} the helper misreads a list",
                 small=LISTED_WORDS, reason="MARKER-LISTED-FIRST-REASON")
    for way in COULD_NOT_MAKE}

#: A file under a path the sibling's execution rules let no stage change.
BARRED_FILE = f"{decided.RULES['blocked_paths'][-1]}zzz-no-stage-may-change-this.md"


@pytest.fixture
def no_correction_pass(monkeypatch):
    """Every run the test drives is of the sibling's checking workflow with no
    correction pass allowed, so a correction meets a spent allowance in
    whichever attempt or stretch a verdict asks for it."""
    monkeypatch.setattr(fixed, "checking_workflow", functools.partial(
        fixed.checking_workflow, corrections=0))


def asking_for_what_cannot_be_made() -> dict:
    """The later verdict: a repair of one reaching the barred file, and a
    correction of the other."""
    fixes = {way: fix_of(entry) for way, entry in LISTED_THEN_ASKED_FOR.items()}
    return verdict(repair=[{**fixes["refused"], "path": BARRED_FILE}],
                   correct=[fixes["no-pass-left"]])


@pytest.mark.parametrize("where", sorted(NAMED))
def test_a_listing_does_not_come_back_over_a_fix_the_run_could_not_make(
        tmp_path, filings, no_correction_pass, where):
    """An earlier verdict names each only to be listed, and a later one asks
    for each to be fixed: one in a file a bound refuses, and one as a
    correction with no correction pass left. Nothing fixed either, and the
    listing no longer decides them: each is filed once, on the ground the
    coordinator left it on and in the words the later verdict raised it in,
    and neither the report nor the judgement log says it was not worth filing.

    The control is the same run whose earlier verdict names neither: each ends
    the same way there, word for word. That a listing nothing later deals with
    does drop its finding is the first case of this module."""
    run = NAMED[where](tmp_path, "listed-first",
                       list(LISTED_THEN_ASKED_FOR.values()),
                       [asking_for_what_cannot_be_made()])
    became = {way: what_became_of(run, entry["slug"])
              for way, entry in LISTED_THEN_ASKED_FOR.items()}
    (refusal,) = inspected.events_of_kind(run, fixed.bounds.EXTENSION_REFUSED)
    grounds = {"refused": refusal["message"],
               "no-pass-left": became["no-pass-left"]["left"]["abandoned_because"]}
    for way, (clause, judgement) in COULD_NOT_MAKE.items():
        one, slug = became[way], LISTED_THEN_ASKED_FOR[way]["slug"]
        assert list(one["report"]) == [clause], (way, one)
        assert one["judgement"][judging.JUDGEMENT] == judgement, (way, one)
        assert one["judgement"][judging.JUDGEMENT_WORDS] == grounds[way], (way, one)
        assert fixed.filed_once(filings, slug) == 1, way
        body = one["brief"]["body"]
        assert fixed.UNRELATED["finding"] in body, (way, body)
        assert grounds[way] in judging.closing(body), (way, body)

    beside = NAMED[where](tmp_path, "never-listed", [],
                          [asking_for_what_cannot_be_made()])
    assert became == {way: what_became_of(beside, entry["slug"])
                      for way, entry in LISTED_THEN_ASKED_FOR.items()}


#: What a later verdict says when it decides the two the other way about: the
#: one to be filed is declined by name and dropped, and the one that was listed
#: is raised again with a classification.
LATER_DROP = "MARKER-LATER-DROP the neighbour is being replaced"
GAP_AGAIN = "MARKER-GAP-AGAIN nothing checks an empty list or a missing one"
OTHERWISE = [
    {"slug": WORTH_SLUG, "reason": "MARKER-LATER read again", NOT_WORTH: LATER_DROP},
    raising(GAP_SLUG, GAP_AGAIN, reason="MARKER-LATER-GAP worth a story after all",
            title="MARKER-GAP-TITLE Each unusable list is checked"),
]


@pytest.mark.parametrize("where", sorted(NAMED))
def test_a_later_verdict_decides_either_otherwise(tmp_path, filings, where):
    """The latest word decides each, in the words it was given: the one the
    first verdict classified is dropped and nothing is filed for it, and the
    one it dropped is filed once, from the words it was raised in again."""
    run = NAMED[where](tmp_path, "decided-otherwise", [LISTED, FILED],
                       [verdict(decline=OTHERWISE)])
    dropped = judging.named(run, "discarded")
    assert LATER_DROP in dropped[WORTH_SLUG]
    assert GAP_SLUG not in dropped
    assert WORTH_SLUG not in judging.queued(run)
    assert fixed.filed_once(filings, WORTH_SLUG) == 0

    body = judging.brief(run, GAP_SLUG)["body"]
    assert GAP_AGAIN in body and GAP not in body, body
    assert fixed.filed_once(filings, GAP_SLUG) == 1


def test_one_slug_met_both_ways_across_a_resume_is_decided_by_the_latest_word(
        tmp_path, filings):
    """The inspection may route a finding in one stretch of a run under the
    slug a verdict of the other names only to list, about the file the routed
    finding is about, so the two are one finding. Since #704 one rule decides
    a drop: it stands until a later verdict says something else of the
    finding, and finding it again does not undo it. So the finding is listed
    and nothing is filed for it, whichever order the two came in: where the
    naming is the later word, though the stretch that stopped left it to be
    filed; and where the routing is, because the later verdict says nothing
    of it. The control is the routing stretch's verdict declining it by name
    without a drop, which has it filed once and not listed."""
    slug = judging.SLUG
    named = raising(slug, GAP, reason="MARKER-BOTH-WAYS", small=LISTED_WORDS,
                    paths=FOUND["paths"])
    declined = {"slug": slug, "reason": "MARKER-DECLINED-AFTER-ALL"}
    listed_last = judging.stopped_and_resumed(
        tmp_path, "routed-then-named", ([[FOUND]], [judging.failing()]),
        ([[THIRD]], [verdict(decline=[named])]))
    routed_last = judging.stopped_and_resumed(
        tmp_path, "named-then-routed",
        ([[THIRD]], [judging.failing(decline=[named])]), ([[FOUND]], [PASS]))
    declined_last = judging.stopped_and_resumed(
        tmp_path, "named-then-declined",
        ([[THIRD]], [judging.failing(decline=[named])]),
        ([[FOUND]], [verdict(decline=[declined])]))

    for run in (listed_last, routed_last):
        assert slug in judging.named(run, "discarded")
        assert slug not in judging.named(run, "backlog")
        assert slug not in judging.queued(run)
    assert slug in judging.named(declined_last, "backlog")
    assert slug not in judging.named(declined_last, "discarded")
    assert slug in judging.queued(declined_last)
    assert fixed.filed_once(filings, slug) == 1


def test_a_fix_the_run_never_started_decides_nothing(tmp_path, filings):
    """The returning verification asks for the finding to be fixed and the run
    has no repair pass left to take, so nothing fixed it: it is still filed,
    once, and is not among the findings repaired. The control gives the run the
    pass, and the same verdicts repair it."""
    verdicts = [verdict(repair=[repair_of(FOUND)], decline=[FILED]),
                verdict(repair=[fix_of(FILED)])]
    run = judging.run_of(tmp_path, "no-pass-left", verdicts, repairs=1)
    assert run.state["repair_pass_count"] == 1
    assert WORTH_SLUG not in judging.named(run, "repaired")
    assert fixed.filed_once(filings, WORTH_SLUG) == 1
    assert WORTH_SLUG in judging.queued(run)

    given = judging.run_of(tmp_path, "a-pass-left", [*verdicts, PASS], repairs=2)
    assert given.state["repair_pass_count"] == 2
    assert WORTH_SLUG in judging.named(given, "repaired")
    assert WORTH_SLUG not in judging.queued(given)


def test_one_neither_dropped_nor_classified_is_reported_and_not_filed(
        tmp_path, filings):
    """Nothing can be filed for it, and the report says so in the clause it
    has for a finding of the checking stage's own left without a
    classification; the judgement log keeps it as written."""
    slug = "zzz-left-without-either"
    run = judging.run_of(tmp_path, "neither", [verdict(decline=[
        raising(slug, "MARKER-NEITHER the helper's name is misleading",
                reason="MARKER-NEITHER-REASON")])])
    assert slug in fixed.clause(run, "unclassified")
    assert slug in completion_lines(run)
    kept = judging.judged(run)[slug]
    assert "MARKER-NEITHER" in kept[judging.FINDING_AS_WRITTEN][RAISED]
    assert slug not in judging.queued(run)
    assert fixed.filed_once(filings, slug) == 0


# ==========================================================================
# Where the entry's reason says nothing
# ==========================================================================


def recorded_as_left(run) -> dict:
    """The checking stage's own findings the run's latest accounting records
    as left, by key, whichever attempt that accounting is of."""
    latest = run.run_dir / inspected.accounting_files(run)[-1]
    recorded = json.loads(latest.read_text(encoding="utf-8"))
    return {one["slug"]: one for one in recorded.get("own_left", ())}


def clauses_naming(run, slug: str) -> list[str]:
    """Every clause of the completion report's account that names `slug`, the
    one listing what the run repaired among them."""
    return [name for name in reported.CLAUSES if slug in fixed.clause(run, name)]


def is_decided_by_what_it_carries(run, filings) -> None:
    """Every one of `UNREASONED` ended where what its entry carries beside the
    finding sends it, and nowhere else.

    Dropped it is listed, classified it is filed once, with neither it is
    reported as one nothing can be filed for, and no clause names it among the
    findings repaired. The accounting and the judgement log keep it as left
    with no reason given. Its brief, or the clause naming it where nothing
    could be filed, says what was asked for and could not be read — and the
    ones that asked for nothing unreadable are the control for that, in the
    same run."""
    left, kept, queue = recorded_as_left(run), judging.judged(run), judging.queued(run)
    for (kind, _), entry in UNREASONED.items():
        slug, (beside, clause, judgement) = entry["slug"], CARRYING[kind]
        unread_drop = UNREAD_DROP.items() <= beside.items()
        unread_restatement = UNREAD_RESTATEMENT.items() <= beside.items()

        assert clauses_naming(run, slug) == [clause], slug
        assert left[slug]["reason_given"] is False, left[slug]
        assert "reason" not in left[slug], left[slug]
        assert kept[slug][judging.JUDGEMENT] == judgement, kept[slug]

        filed = clause == "backlog"
        assert (slug in queue) == filed, slug
        assert fixed.filed_once(filings, slug) == int(filed), slug
        if filed:
            body = judging.brief(run, slug)["body"]
            assert body.count(entry[RAISED]) == 1, body
            said = judging.closing(body)
            assert "no reason" in said, said
            assert ("drop that could not be read" in said) == unread_drop, said
            assert ("restatement that could not be read" in said) \
                == unread_restatement, said
        else:
            assert kept[slug][judging.FINDING_AS_WRITTEN][RAISED] == entry[RAISED]
            said = judging.named(run, clause)[slug]
            assert ("could not be read" in said) == unread_drop, said


def test_a_blank_reason_leaves_the_finding_to_what_the_entry_carries_beside_it(
        tmp_path, filings):
    """On the verdict that first raises each: a reason that is empty, or only
    white space, is a reason not given. It neither loses the finding nor
    counts it as repaired."""
    run = judging.run_of(tmp_path, "unreasoned",
                         [verdict(decline=list(UNREASONED.values()))])
    is_decided_by_what_it_carries(run, filings)


EARLIER = "MARKER-EARLIER"


def named_otherwise(entry: dict) -> dict:
    """The finding `entry` raises as an earlier verdict named it: in other
    words, with a reason, and decided the other way — to be filed where
    `entry` drops it, and dropped where it does not."""
    drops = any(str(entry.get(field, "")).strip() for field in judging.DROP_FIELDS)
    return raising(entry["slug"], f"{EARLIER} the words it was first named in",
                   reason=f"{EARLIER} the reason first given",
                   small="" if drops else f"{EARLIER} not worth a story",
                   **({"title": f"{EARLIER} as first titled"} if drops else {}))


@pytest.mark.parametrize("where", sorted(NAMED))
def test_a_later_verdict_decides_each_though_its_reason_is_blank(
        tmp_path, filings, where):
    """Each was named before with a reason and decided the other way about, a
    drop among them. The later entry decides it, in its own words, wherever
    the earlier verdict stands: the report, the judgement log and the briefs
    carry those words and none of the earlier ones."""
    entries = list(UNREASONED.values())
    run = NAMED[where](tmp_path, "unreasoned-later",
                       [named_otherwise(one) for one in entries],
                       [verdict(decline=entries)])
    is_decided_by_what_it_carries(run, filings)
    kept = everything_recorded(run)
    said = json.dumps([kept[one] for one in ("report", "judgements", "briefs")])
    for entry in entries:
        assert entry["slug"] in said and entry[RAISED] in said, entry["slug"]
    assert EARLIER not in said


def test_the_line_saying_a_later_verdict_moved_one_says_what_becomes_of_it(
        tmp_path):
    """A verdict of the same attempt that takes back an earlier drop is
    written to the run's events. One it classifies is said to go to the
    backlog, and one it does not is said to be one nothing can be filed for,
    whether or not it asked for a drop that could not be read, which the line
    says of those that did: each wording is the others' control, in one
    line."""
    taken_back = {(kind, blank): entry for (kind, blank), entry in UNREASONED.items()
                  if CARRYING[kind][1] in ("backlog", "unclassified")}
    entries = list(taken_back.values())
    run = in_the_same_attempt(tmp_path, "taken-back",
                              [named_otherwise(one) for one in entries],
                              [verdict(decline=entries)])
    (line,) = fixed.later_moves(run)
    for (kind, _), entry in taken_back.items():
        beside, ends_in, _ = CARRYING[kind]
        filed, unread = ends_in == "backlog", UNREAD_DROP.items() <= beside.items()
        (clause,) = judging.clauses_saying(line, entry["slug"])
        assert ("sent to the backlog" in clause) == filed, clause
        assert ("nothing can be filed" in clause) == (not filed), clause
        assert ("could not be read" in clause) == unread, clause
        assert ("so it is filed" in clause) == (filed and unread), clause


def test_one_the_attempt_fixed_and_a_later_entry_raises_again_is_left(
        tmp_path, filings):
    """A routed finding and one the verdict raised in an entry are repaired,
    and the verification that repair returns to raises each again by its slug
    with a blank reason. The entry declines the finding the attempt holds, so
    each is filed once, in the words it was first found in and with no reason
    given, and neither is among the findings repaired.

    The control is the same run whose entries carry no finding: a blank
    reason alone declines nothing, and the same readings find both repaired
    and neither filed."""
    asked = verdict(repair=[repair_of(FOUND), judging.OWN])
    held = {judging.SLUG: FOUND["body"], judging.OWN_SLUG: judging.OWN["finding"]}
    again = [raising(slug, "MARKER-AGAIN words nobody files", reason="  ",
                     title="MARKER-AGAIN-TITLE") for slug in held]
    silent = judging.run_of(tmp_path, "blank-alone", [
        asked, verdict(decline=[{key: one[key] for key in ("slug", "reason")}
                                for one in again])])
    for slug in held:
        assert clauses_naming(silent, slug) == ["repaired"], slug
        assert slug not in judging.queued(silent)
        assert fixed.filed_once(filings, slug) == 0

    run = judging.run_of(tmp_path, "raised-again", [asked, verdict(decline=again)])
    for slug, words in held.items():
        assert clauses_naming(run, slug) == ["backlog"], slug
        assert fixed.filed_once(filings, slug) == 1, slug
        body = judging.brief(run, slug)["body"]
        assert words in body and "MARKER-AGAIN" not in body, body
        assert "no reason" in judging.closing(body), body


# ==========================================================================
# Where an entry raises nothing
# ==========================================================================


def everything_recorded(run) -> dict:
    """What the run recorded and filed of its findings: the accounting, the
    report's account, the judgement log and the queued briefs, less the
    moments they were written at."""
    return {
        "accounting": judging.accounting(run),
        "report": reported.account_section(judging.report_of(run)),
        "judgements": judging.judged_aside_from_when(run),
        "briefs": {slug: entry["payload"]
                   for slug, entry in judging.queued(run).items()},
    }


#: A slug the attempt already holds, as each kind of finding it may be, with
#: the verdicts up to the one that declines it by name.
HELD = {
    "a routed finding": (judging.SLUG, []),
    "one a verdict raised in an entry": (
        judging.OWN_SLUG, [verdict(repair=[repair_of(FOUND), judging.OWN])]),
}


@pytest.mark.parametrize("held", sorted(HELD))
def test_on_a_slug_the_attempt_holds_the_finding_it_carries_changes_nothing(
        tmp_path, held):
    """The entry declines that finding as it always did. The same run whose
    entry carries no finding is accounted, reported, kept and filed alike; the
    words the entry carried are in none of it."""
    slug, before = HELD[held]
    plain = {"slug": slug, "reason": "MARKER-HELD the plan would have to change"}
    carrying = raising(slug, "MARKER-CARRIED words nobody asked for",
                       reason=plain["reason"], title="MARKER-CARRIED-TITLE")
    one = everything_recorded(judging.run_of(
        tmp_path, "declining", [*before, verdict(decline=[plain])]))
    other = everything_recorded(judging.run_of(
        tmp_path, "declining-and-carrying", [*before, verdict(decline=[carrying])]))
    assert slug in one["briefs"], one
    assert other == one


@pytest.mark.parametrize("said", [{}, {RAISED: "  \n"}], ids=["none", "blank"])
def test_an_entry_raising_nothing_on_a_slug_nothing_holds_is_recorded_nowhere(
        tmp_path, said):
    """As before: the run is the run whose verdict declines nothing. The
    control gives the same entry the finding's words, and is recorded."""
    slug = "zzz-nothing-holds-this"
    entry = {"slug": slug, "reason": "MARKER-UNHELD", **said,
             CLASSIFICATION: {**JUDGEMENTS}}
    silent = everything_recorded(judging.run_of(tmp_path, "silent", [PASS]))
    unheld = everything_recorded(judging.run_of(
        tmp_path, "unheld", [verdict(decline=[entry])]))
    assert unheld == silent

    raised = everything_recorded(judging.run_of(
        tmp_path, "raised", [verdict(decline=[{**entry, RAISED: WORTH}])]))
    assert raised != silent
    assert slug in raised["briefs"]


# ==========================================================================
# The brief it is filed as
# ==========================================================================

#: The workflow the target's configuration names in the runs below, which is
#: not the one they execute.
CONFIGURED = "zzz-the-configured-workflow"
CORRECTION_LINE = "The correction it describes"


def run_under_another_workflow(tmp_path: Path, name: str, verdicts: list[dict],
                               **config):
    """One completed run of the sibling's checking workflow, which its story
    names, under a target whose configuration names another the harness also
    defines."""
    workflow = fixed.checking_workflow()
    harness = inspected.materialize(workflow, tmp_path / f"{name}-harness",
                                    rules=decided.RULES)
    for stage in workflow["stages"]:
        (harness / "prompts" / stage["prompt"]).write_text(
            decided.PROMPTS[stage["name"]], encoding="utf-8")
    (harness / "workflows" / f"{CONFIGURED}.json").write_text(
        json.dumps({**workflow, "name": CONFIGURED}), encoding="utf-8")

    target = inspected.build_target(tmp_path / f"{name}-target",
                                    workflow=CONFIGURED, **config)
    story = target / ".harness" / "stories" / f"{inspected.STORY_ID}.yaml"
    text = story.read_text(encoding="utf-8")
    naming = text.replace("  title:", f"  workflow: {workflow['name']}\n  title:", 1)
    assert naming != text
    story.write_text(naming, encoding="utf-8")
    conftest.commit_setup(target)

    run = inspected.drive(target, harness, tmp_path, findings=[FOUND],
                          verdicts=[judging.copied(one) for one in verdicts],
                          name=name)
    assert run.code == 0, run.messages
    return run


def test_its_brief_is_its_own_words_under_the_configured_workflow(tmp_path):
    """The brief carries the finding's words once and the reason it was left,
    its files, its title and its judgements; it describes no correction; and
    its workflow is the one the configuration names, marked as supplied, with
    the sentence saying so.

    The control is in the same run: a finding the verdict raised in an entry
    of its own and left is filed under the workflow the run executed, not
    marked, and does carry the correction its entry describes."""
    run = run_under_another_workflow(tmp_path, "configured", [
        verdict(repair=[repair_of(FOUND), judging.OWN], decline=[FILED]),
        verdict(decline=[judging.declining(judging.OWN_SLUG)])])
    briefs = {slug: entry["payload"] for slug, entry in judging.queued(run).items()}

    one = briefs[WORTH_SLUG]
    assert one["body"].count(WORTH) == 1, one["body"]
    assert one["body"].count(WORTH_REASON) == 1, one["body"]
    assert one["title"] == WORTH_TITLE
    assert sorted(one["paths"]) == sorted(WORTH_PATHS)
    assert {name: one[name] for name in JUDGEMENTS if name != "title"} == \
        {name: value for name, value in JUDGEMENTS.items() if name != "title"}
    assert CORRECTION_LINE not in one["body"]
    assert one["workflow"] == CONFIGURED
    assert one[inspection.WORKFLOW_SUPPLIED] is True
    assert inspection.SUPPLIED_WORKFLOW_SENTENCE.format(workflow=CONFIGURED) \
        in one["body"]

    own = briefs[judging.OWN_SLUG]
    assert CORRECTION_LINE in own["body"]
    assert own["workflow"] == fixed.WORKFLOW_NAME
    assert not own.get(inspection.WORKFLOW_SUPPLIED)


#: What an entry whose reason is the finding's own words again may carry beside
#: its classification, by the words its brief then says could not be read.
ECHOING = {
    "": {},
    "drop that could not be read": UNREAD_DROP,
    "restatement that could not be read": UNREAD_RESTATEMENT,
}


def test_a_brief_whose_reason_is_the_finding_again_says_it_once(tmp_path):
    """The brief does not repeat the finding as its reason, nor says that none
    was given. What the entry asked for and could not be read it says all the
    same: each of these briefs is the control for what another does not say."""
    words = "MARKER-ECHO the helper has two names"
    slugs = {unread: f"zzz-says-it-once-{number}"
             for number, unread in enumerate(ECHOING)}
    run = judging.run_of(tmp_path, "echoed", [verdict(decline=[
        {**raising(slugs[unread], words, reason=words,
                   title="MARKER-ECHO-TITLE The helper has one name"), **beside}
        for unread, beside in ECHOING.items()])])
    for unread, slug in slugs.items():
        body = judging.brief(run, slug)["body"]
        assert body.count(words) == 1, body
        assert "no reason" not in body, body
        assert [said for said in ECHOING if said and said in body] \
            == [said for said in (unread,) if said], body


# ==========================================================================
# The one brief for the tests a run may not remove
# ==========================================================================

#: What finds, in a verifier's prompt, the passage asking for that finding, and
#: the severity it asks for there.
ONE_BRIEF = "in one finding raised only to be filed"
SEVERITY_ASKED = re.compile(r"give its classification severity (\d+)")


def severity_asked_for(prompt: Path) -> int:
    """The severity the prompt, as its stage is given it, tells the verifier
    to give the finding naming those tests."""
    passage = paragraph_containing(conftest.prompt_as_given(prompt), ONE_BRIEF)
    (asked,) = SEVERITY_ASKED.findall(passage)
    return int(asked)


TESTS_SLUG = "zzz-what-the-empty-list-tests-hold"
FIRST_TEST = "MARKER-FIRST-TEST tests/t_changed.py::the_empty_list, which can no longer fail"
SECOND_TEST = "MARKER-SECOND-TEST tests/t_beside.py::the_same_list, which repeats it"


def naming_tests(*tests: str, severity: int, paths=(inspected.CHANGED_TEST,)) -> dict:
    return raising(TESTS_SLUG, "\n".join(tests), paths=paths,
                   reason="MARKER-TESTS this run may not remove them",
                   title="MARKER-TESTS-TITLE Each empty-list test can fail",
                   severity=severity)


def test_the_tests_a_run_may_not_remove_are_filed_in_one_brief_past_the_floor(
        tmp_path, filings):
    """Named on two attempts of a run under one slug, the second naming the
    first's tests beside its own, they are one brief, in the latest words and
    with the files of both, under the workflow the configuration names. The
    brief carries the lowest severity any verifier's prompt asks for, and the
    run is held to the severity floor the harness applies where a target names
    none. The control is the same run whose brief sits beneath its floor, the
    bottom of the scale under the top of it, which files nothing for them."""
    asked = min(severity_asked_for(prompt) for prompt in verifier_prompts())
    both = (inspected.CHANGED_TEST, inspected.SIBLING_FILE)

    def named_twice(name: str, severity: int, floor: int):
        return run_under_another_workflow(tmp_path, name, [
            judging.failing(decline=[naming_tests(FIRST_TEST, severity=severity)]),
            verdict(decline=[naming_tests(FIRST_TEST, SECOND_TEST, paths=both,
                                          severity=severity)]),
        ], **{inspection.MIN_SEVERITY_KEY: floor})

    run = named_twice("at-the-severity-asked-for", asked,
                      inspection.DEFAULT_MIN_SEVERITY)
    one = judging.brief(run, TESTS_SLUG)
    assert FIRST_TEST in one["body"] and SECOND_TEST in one["body"], one["body"]
    assert sorted(one["paths"]) == sorted(both)
    assert one["workflow"] == CONFIGURED
    assert fixed.filed_once(filings, TESTS_SLUG) == 1

    beneath = named_twice("beneath-the-floor", *inspection.MIN_SEVERITY_RANGE)
    assert TESTS_SLUG not in judging.queued(beneath)


# ==========================================================================
# Where the verdict that named them is kept
# ==========================================================================

#: What finds, in a verifier's prompt, the passage saying where the run's
#: verdicts are, and the letter it gives the number of a resume by.
WHERE_VERDICTS_ARE = "Every verdict this run has reached is kept in the run directory"
A_RESUMES_NUMBER = re.compile(r"\bK\b")


def directories_named(passage: str) -> list[str]:
    """The directories a passage names, as it spells each: the paths in it
    that end in a slash."""
    return list(dict.fromkeys(re.findall(r"(?:[\w-]+/)+", passage)))


def verdicts_in(run, directories: list[str]) -> list[dict]:
    """The records kept directly in each of those directories of a run
    resumed once, or never."""
    return [json.loads(path.read_text(encoding="utf-8"))
            for directory in directories
            for path in sorted((run.run_dir / A_RESUMES_NUMBER.sub("1", directory))
                               .glob("*.json"))]


def test_an_earlier_verdict_is_where_the_prompt_says_it_is(tmp_path):
    """Asked to name again the tests an earlier verdict named, the verifier
    looks where its prompt says this run's verdicts are: in the passage that
    says it for every use, and in the item asking for this one. Under each
    shipped workflow, the directories either names hold the first verdict of a
    run beside its last, whether a retry followed it or a resume closed its
    stretch; and the one holding it after a resume is under the directory the
    coordinator moves that stretch's records to.

    The control is the same reading with the resumed run's directory left out
    of what the prompt names, as the prompt was first written: it still finds
    the verdict a retry followed, and no longer the one a resume moved."""
    earlier = judging.failing(decline=[
        naming_tests(FIRST_TEST, severity=JUDGEMENTS["severity"])])
    retried = judging.run_across(tmp_path, "retried", [[FOUND], [THIRD]],
                                 [earlier, PASS])
    resumed = judging.stopped_and_resumed(
        tmp_path, "resumed", ([[FOUND]], [earlier]), ([[THIRD]], [PASS]))
    moved_to = story_coordinator.entry_dir(resumed.run_dir, 1)

    for prompt in verifier_prompts():
        text = conftest.prompt_as_given(prompt)
        for opening in (WHERE_VERDICTS_ARE, ONE_BRIEF):
            named = directories_named(paragraph_containing(text, opening))
            for run in (retried, resumed):
                found = verdicts_in(run, named)
                assert earlier in found and PASS in found, (prompt.name, named)

            (moved,) = [one for one in named if A_RESUMES_NUMBER.search(one)]
            assert moved_to in (
                resumed.run_dir / A_RESUMES_NUMBER.sub("1", moved)).parents, moved
            without = [one for one in named if one != moved]
            assert earlier in verdicts_in(retried, without), without
            assert earlier not in verdicts_in(resumed, without), without


# ==========================================================================
# The verdict schema
# ==========================================================================

DECLINED_ITEM = VERDICT_SCHEMA["properties"]["declined_findings"]["items"]


def test_the_schema_accepts_an_entry_raising_a_finding_each_way():
    """Dropped, classified or neither, and an entry raising none beside them:
    each validates, and the fields that raise one are required of none. One
    whose reason is blank validates too, which is what makes the runs above
    that carry one runs a verdict can ask for."""
    entries = [LISTED, FILED, raising("zzz-neither", GAP, reason="MARKER"),
               {"slug": "zzz-plain", "reason": "MARKER"}, *UNREASONED.values()]
    assert schema_validator.validate(verdict(decline=entries), VERDICT_SCHEMA) == []
    assert not {RAISED, PATHS, CLASSIFICATION} & set(DECLINED_ITEM["required"])


@pytest.mark.parametrize("field,value", [
    (RAISED, ["words"]), (PATHS, inspected.CHANGED_TEST), (PATHS, [7]),
    (CLASSIFICATION, "worth a story"),
    (CLASSIFICATION, {**JUDGEMENTS, "severity": "high"}),
], ids=["finding", "paths", "a-path", "classification", "a-judgement"])
def test_the_schema_refuses_a_field_of_the_wrong_kind(field, value):
    """Each is reported naming the field, where the same entry with the value
    it should hold validates."""
    assert schema_validator.validate(verdict(decline=[FILED]), VERDICT_SCHEMA) == []
    problems = schema_validator.validate(
        verdict(decline=[{**FILED, field: value}]), VERDICT_SCHEMA)
    assert problems and all(field in problem for problem in problems), problems
