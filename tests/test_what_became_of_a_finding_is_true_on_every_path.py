"""What a run says became of each finding is true on every path it can take.

A run keeps an account of every problem it finds in its own work: fixed within
the run, sent to the backlog, or dropped as not worth anyone's time. That
account decides what is filed as new work, and the completion report reads it
to tell the developer what happened. It was right on the simplest path and
wrong on several others. A fix that was asked for and then never started —
because a failed check, an escalation or the spending limit sent the run
elsewhere — was still reported as made. A decline written by a later check of
the same attempt was ignored, so a finding the last check said could not be
fixed stayed recorded as fixed. A resumed run filed a copy of a defect the
checking stage had raised before the interruption and fixed after it, and a
fix the earlier stretch asked for and the resumed stretch made was still
filed as never started. And a finding lost only because the checking stage
gave it no classification was reported as one somebody judged not worth
filing.

This module drives whole runs under the fake runner down each of those paths,
every case beside a control run that differs from it in the one thing the case
is about, and reads back the accounting the run wrote, what it filed and what
its report says. The subjects:

  * **the latest decline decides** — a returning verification declining a
    routed finding an earlier one acted on leaves it with that reason, files it
    once, names it among those sent to the backlog and says so in the
    accounting event; and the same is true whatever the earlier verification
    did, a passed-over, declined or dropped finding taking the later decline's
    words, its drop included, while a later verification naming nothing keeps
    what was decided. A finding of the checking stage's own declined on the
    returning verification is filed from its classification, and the
    accounting event names it by its key with the decline's cause, as it does
    one already left whose drop a later decline changed;
  * **a fix counts as made only once the run starts it** — a repair a
    clean-clone check took the run away from is not named as repaired; an
    escalated stretch whose last verdict asked for a fix it never started files
    the finding from that stretch on resume, with the ground saying so; a
    pass the run ceiling stops before its stage runs leaves its fix not
    started; a run resumed after that stop re-enters the stage it refused
    with the pass carried into the new entry, because no verification judged
    it, so the start is recorded against the accounting of the entry and
    attempt that asked for it and the finding is named once, among the
    findings repaired, and not filed, while the same run resumed past that
    stage files it as never started; a retry the ceiling stopped before its
    stage is started the same way by the resume that runs its stage, and its
    note survives a resume that stops again before that stage; and the entry
    a carried pass carries is keyed as no finding of the checking stage's
    own, as it is in a run whose ceiling stopped the stage after the one the
    pass entered;
  * **the completion line counts what the accounting event counted**, a fix
    never started in a clause of its own;
  * **a resumed run recognises the checking stage's own finding** by its key,
    whether the later stretch's checking stage raised it again or its
    inspection routed it under that slug, and neither files it nor names it as
    sent on; resumed at the stage of the pass the ceiling stopped, it starts
    that pass's fix and names the finding repaired, while resumed past that
    stage and left alone it files the finding with the not-started ground;
  * **a stop does not change what becomes of such a finding**: the verdict of
    the first attempt after a resume that first deals with it, however many
    said nothing of it before, decides it from where the verdicts before the
    stop left it, so one left with a file of its fix refused or its decision
    rejected is still left, and a decline by name decides one fixed, left or
    never begun before the stop, as the same verdicts do in a run nothing
    stops; what that verdict decided is what a later one goes on from, and a
    later attempt of the resumed stretch is accounted afresh;
  * **the report's clause for a finding left without a classification**, which
    names it as left unfixed with nothing filed and never among the findings a
    verdict judged not worth filing;
  * **an accounting written before this story**, which reads exactly as it
    did;
  * **the entry point that records a started fix** — its one call site a bare
    statement, a second record changing nothing, and a record it cannot read
    costing that record and nothing else;
  * **what the verifier is told**, in both shipped verifier prompts, each as its
    stage is given it, and in the verdict schema, read as the subject they are, with the
    Inspector's slug rule pointed to rather than restated.

Every absence asserted here sits beside the run, the record or the text that
shows the same reading can see the thing it says is absent:

  * "not filed", "not named as repaired" and "no move in the accounting event"
    beside the control run differing in the one thing, where the same readers
    find the filing, the name or the move;
  * "no fix recorded as not started" beside the subject run whose record holds
    one, read by the same readers — for a resumed run, the stopped entry's
    own accounting read before the resume moved it;
  * "nothing filed and no judgement kept" of a finding a retry's verdict
    declines beside the same decline on the first attempt after a resume,
    where the same reading finds both; and the same of one whose refused part
    is made after the resume beside one left with that part still refused,
    where that reading finds both too;
  * "the stage a resume entered past never ran" beside the same stop resumed
    at that stage, whose first invocation is that stage;
  * "no record keys the carried entry's location" beside an artifact keying
    it in every such record, which the same reading reports, and beside the
    keying rule keying that entry by its location where the earlier
    stretch's slugs are not read;
  * "no clause for a fix never started" beside the run whose completion line
    carries one;
  * "no clause for a finding left without a classification" beside the run
    whose report carries one;
  * "a second record writes nothing" beside the first record, which rewrites
    the artifact;
  * "a call site reads nothing it answers" beside planted call sites the same
    scan reports;
  * "no verifier text restates the Inspector's slug rule" beside the same
    reading over the rule's own statement, which finds every clause.

Nothing here reaches a model: the sibling module's guard on
`agent_runner.run_agent` is installed for every test, and every stage runs
through its fake runner. Every stage, category and artifact name is derived
from the workflows the sibling modules build, extended here only by a run
ceiling, a retry ceiling and one retry route this module chooses. What cannot be tested is
whether a real verifier declines, leaves unnamed or names its own slug as it
is told: that judgement is the verifier's, and the reviewer's.
"""
from __future__ import annotations

import ast
import dataclasses
import json
import re
from pathlib import Path

import pytest

import agent_runner
import schema_validator
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    DEFAULT_OPENING,
    REPAIRABLE_PHRASE,
    flowed,
    paragraph_containing,
    shipped_prompt_texts,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)

STORY_ID = inspected.STORY_ID
ARTIFACT = inspected.FINDINGS_ARTIFACT
WRITING, VALIDATING, JUDGING = inspected.STAGE_NAMES

NOT_STARTED = story_inspection.NOT_STARTED
OWN_ACTED_ON = story_inspection.OWN_ACTED_ON
NOT_STARTED_GROUND = story_inspection.NOT_STARTED_GROUND
UNCLASSIFIED = story_inspection.UNCLASSIFIED_OWN_FINDING
#: The words the accounting event names a later decline by, read off the one
#: table the event is worded from rather than written a second time here.
DECLINED_CAUSE = story_inspection._CAUSE_WORDS["declined"]

VERDICT_SCHEMA = schema_validator.load_schema("verification-result")

#: The kinds the readings below look for by name, held against the execution
#: history's own enum in the premise test.
CLEAN_CLONE_FAILED = reported.CLEAN_CLONE_FAILED

# ==========================================================================
# The findings, the entries and the verdicts — the sibling module's
# ==========================================================================

PASS = inspected.PASS
verdict = fixed.verdict
repair_of = fixed.repair_of

FOUND = fixed.FOUND
SLUG = fixed.SLUG
OWN = fixed.OWN
OWN_SLUG = fixed.OWN_SLUG
OWN_CLASSIFICATION = fixed.OWN_CLASSIFICATION
UNCLASSIFIED_OWN = fixed.UNCLASSIFIED_OWN
DECLINE_REASON = fixed.DECLINE_REASON
DROP_WORDS = fixed.DROP_WORDS

#: What a later verification says when it declines a finding an earlier one
#: already dealt with, and when it judges one not worth filing — words of
#: their own, so a reading that finds them found the later verification's.
LATER_REASON = ("MARKER-LATER-DECLINE the fix needs a choice the plan leaves "
                "to its author")
LATER_DROP = ("MARKER-LATER-DROP a stray comma in a comment nobody should "
              "plan a story for")

#: A finding the inspection routes under the slug the checking stage gave a
#: finding of its own: the same defect, read by the other of the two readers.
ROUTED_UNDER_OWN_SLUG = {
    **FOUND,
    "slug": OWN_SLUG,
    "title": "zzz: MARKER-ROUTED-UNDER-OWN-SLUG the helper misses a case",
    "body": "MARKER-ROUTED-UNDER-OWN-SLUG: the helper beside the change "
            "misses the case",
}


def copied(one: dict) -> dict:
    """A verdict no other run shares, so nothing a run does to it reaches the
    next."""
    return json.loads(json.dumps(one))


def declining(*, reason: str, dropped: str = "", slug: str = SLUG) -> dict:
    """A passing verdict declining one finding by name and asking for nothing,
    judging it not worth filing where `dropped` gives the words."""
    entry = {"slug": slug, "reason": reason}
    if dropped:
        entry["not_worth_filing"] = dropped
    return verdict(decline=[entry])


# ==========================================================================
# Runs under a ceiling, a retry ceiling and an inspection that reads anew
# ==========================================================================

#: What one invocation of a stage that reports spending spends, in dollars.
#: The ceilings below are stated in it, so each says how many such
#: invocations a run may make before the stage after them is refused.
SPENT = 1.0


def fresh(tmp_path: Path, name: str, *, ceiling: float | None = None,
          max_retries: int | None = None,
          routes: dict | None = None) -> tuple[Path, Path]:
    """A target and a harness of their own for the sibling module's checking
    workflow, with a run ceiling and a retry ceiling of this module's choosing
    where a case needs one, and `routes` added to the judging stage's retry
    routing where a case needs a retry entering somewhere else, and nothing
    else changed — the templates and the rules are story-219's."""
    workflow = fixed.checking_workflow()
    if ceiling is not None:
        workflow["max_run_cost_usd"] = ceiling
    if routes:
        judging = next(stage for stage in workflow["stages"]
                       if stage["name"] == JUDGING)
        judging["on_failure"]["retry_routing"].update(routes)
    rules = dict(decided.RULES)
    if max_retries is not None:
        rules["max_retries"] = max_retries
    harness = inspected.materialize(workflow, tmp_path / f"{name}-harness",
                                    rules=rules)
    for stage in workflow["stages"]:
        (harness / "prompts" / stage["prompt"]).write_text(
            decided.PROMPTS[stage["name"]], encoding="utf-8")
    target = inspected.build_target(tmp_path / f"{name}-target",
                                    workflow=fixed.WORKFLOW_NAME)
    return target, harness


class Spending(inspected.Runner):
    """The sibling module's fake stage runner, reporting what each stage's
    invocation spent: `costs` maps a stage to dollars, and a stage it does not
    name reports nothing, which is what every fake runner reports."""

    def __init__(self, *args, costs=None, **keywords):
        super().__init__(*args, **keywords)
        self.costs = dict(costs or {})

    def __call__(self, prompt, *, stage, **keywords):
        result = super().__call__(prompt, stage=stage, **keywords)
        return dataclasses.replace(result, cost_usd=self.costs.get(stage))


def drive(target: Path, harness: Path, tmp_path: Path, *, per_attempt,
          verdicts, costs=None, name: str,
          start_stage: str | None = None) -> inspected.Run:
    """One run whose inspection answers `per_attempt[n]` on its n-th
    invocation — the filed-once module's Inspector — and whose stages report
    what `costs` says they spent, entered at `start_stage` where a resume
    names one. Installed in place of the guard the imported autouse fixture
    put there, which restores the original when the test ends."""
    journal = tmp_path / f"{name}.txt"
    inspector = filed_once.Drifting(target, journal, per_attempt)
    agent_runner.run_agent = inspector
    runner = Spending(target, journal, [copied(one) for one in verdicts],
                      costs=costs)
    code = story_coordinator.run_story(
        STORY_ID, harness, target, runner, start_stage,
        sleep=lambda _seconds: None)
    return inspected.Run(code, target, journal, inspector, runner)


def run_of(tmp_path: Path, name: str, verdicts: list[dict], **budgets):
    """The sibling module's completed run, every verdict a copy of its own."""
    return fixed.run_of(tmp_path, name, [copied(one) for one in verdicts],
                        **budgets)


# ==========================================================================
# Reading a run back
# ==========================================================================


def accounting_in(directory: Path, attempt: int = 1) -> dict:
    return json.loads((Path(directory) / story_inspection.accounting_artifact_file(
        ARTIFACT, attempt)).read_text(encoding="utf-8"))


def owed(recorded: dict) -> list[str]:
    """The keys an accounting records as fixes a check asked for and the run
    never started — empty where it records none."""
    return [one["slug"] for one in recorded.get(NOT_STARTED, ())]


def own_acted(recorded: dict) -> list[str]:
    """The keys of the checking stage's own findings an accounting records a
    verdict acting on — empty where it records none."""
    return [one["slug"] for one in recorded.get(OWN_ACTED_ON, ())]


def earlier_entry(run) -> Path:
    """The directory the resume moved the interrupted entry's records into,
    named by the coordinator's own function."""
    return story_coordinator.entry_dir(run.run_dir, 1)


def kinds(run) -> list[str]:
    return [one["event"] for one in story_coordinator.load_history(run.run_dir)]


def named_anywhere(run) -> list[str]:
    """Every key the report's account names, clause by clause, so a key named
    under two clauses appears twice. The clause for a finding left without a
    classification is left out, and the cases read that clause whole: its
    ground carries the separator findings are parted at, which the reading
    steps over only where it stands inside a ground's parentheses."""
    report = reported.report_of(run)
    return [key for clause in reported.CLAUSES if clause != "unclassified"
            for key in reported.named_in(report, clause)]


# ==========================================================================
# The fixtures are what they claim to be
# ==========================================================================


def test_the_findings_are_read_as_the_cases_below_need():
    """The routed repair names the routed slug; the checking stage's own
    finding names none, and is followed by the slug its classification
    carries; the finding routed under that slug is the inspection's, and its
    repair names it as a routed finding rather than as the checking stage's
    own."""
    assert story_inspection.names_a_slug(repair_of(FOUND)["location"], (SLUG,))
    assert story_inspection.own_finding_key(OWN, (SLUG,)) == OWN_SLUG
    assert OWN_CLASSIFICATION["slug"] == OWN_SLUG
    assert ROUTED_UNDER_OWN_SLUG["slug"] == OWN_SLUG
    assert story_inspection.names_a_slug(
        repair_of(ROUTED_UNDER_OWN_SLUG)["location"], (OWN_SLUG,))
    assert story_inspection.own_finding_key(
        repair_of(ROUTED_UNDER_OWN_SLUG), (OWN_SLUG,)) == ""
    assert story_inspection.own_finding_key(UNCLASSIFIED_OWN, (SLUG,)) == \
        UNCLASSIFIED_OWN["location"]


def test_the_ceilings_and_the_kinds_are_ones_the_harness_accepts():
    """The run ceiling a case declares passes the pre-flight, the categories
    every entry names route somewhere, and the kinds the readings look for
    are kinds the execution history declares."""
    workflow = fixed.checking_workflow()
    workflow["max_run_cost_usd"] = SPENT
    stages = workflow["stages"]
    assert story_coordinator.repair_pass_problems(stages) == []
    assert story_coordinator.correction_pass_problems(stages) == []
    judging = next(stage for stage in stages if stage.get("inspection"))
    assert judging["name"] == JUDGING
    for entry in (repair_of(FOUND), OWN, UNCLASSIFIED_OWN,
                  repair_of(ROUTED_UNDER_OWN_SLUG)):
        assert entry["category"] in judging["on_failure"]["retry_routing"]
    declared = schema_validator.load_schema("execution-history")[
        "items"]["properties"]["event"]["enum"]
    for kind in (CLEAN_CLONE_FAILED, story_inspection.ACCOUNTING_EVENT,
                 story_inspection.FILED_EVENT):
        assert kind in declared, kind


# ==========================================================================
# The latest decline decides
# ==========================================================================


def test_a_returning_verification_declining_a_repaired_finding_leaves_it(
        tmp_path, filings):
    """The first verdict asks for the routed finding to be repaired and the
    pass runs; the verification it returns to declines the finding by name.
    The finding is left with that verification's reason, filed once, named
    among the findings sent to the backlog and not among the repaired, and
    the accounting event names it, the direction and the cause. The run
    below, whose returning verification names nothing, is the control."""
    run = run_of(tmp_path, "declined-on-return", [
        verdict(repair=[repair_of(FOUND)]),
        declining(reason=DECLINE_REASON)])
    assert run.state["repair_pass_count"] == 1
    recorded = fixed.accounting(run)
    assert recorded["remainder_slugs"] == [SLUG]
    entry = fixed.left_entry(run, SLUG)
    assert entry["reason"] == DECLINE_REASON
    assert entry["reason_given"] is True
    assert entry["dropped"] is False
    (move,) = fixed.later_moves(run)
    assert SLUG in move and "moved from acted on to left" in move
    assert DECLINED_CAUSE in move
    assert DECLINE_REASON in move
    assert fixed.filed_once(filings, SLUG) == 1
    assert fixed.named(run, "backlog") == {SLUG: DECLINE_REASON}
    assert SLUG not in fixed.named(run, "repaired")


def test_the_same_returning_verification_naming_nothing_keeps_it_repaired(
        tmp_path, filings):
    """The control: the returning verification says nothing about the
    finding, so it stays acted on, nothing moves, nothing is filed, and the
    report names it among the findings repaired within the run."""
    run = run_of(tmp_path, "unnamed-on-return", [
        verdict(repair=[repair_of(FOUND)]), PASS])
    recorded = fixed.accounting(run)
    assert recorded["acted_on_slugs"] == [SLUG]
    assert recorded["remainder_slugs"] == []
    assert fixed.later_moves(run) == []
    assert fixed.filed_once(filings, SLUG) == 0
    assert fixed.named(run, "repaired") == {SLUG: ""}
    assert SLUG not in fixed.named(run, "backlog")


#: What the verification the first repair pass returns to makes of a finding
#: the first verdict left: nothing, a decline in words of its own, or a
#: judgement that it is not worth filing.
LATER_LOOKS = {
    "leaves it unnamed": PASS,
    "declines it": declining(reason=LATER_REASON),
    "drops it": declining(reason=LATER_REASON, dropped=LATER_DROP),
}


@pytest.mark.parametrize("later", sorted(LATER_LOOKS))
@pytest.mark.parametrize("first", sorted(fixed.FIRST_LOOKS))
def test_the_latest_decline_decides_a_finding_an_earlier_verification_left(
        tmp_path, filings, first, later):
    """The first verdict passes the routed finding over, declines it or
    judges it not worth filing, beside a repair of the checking stage's own
    that routes a pass. The verification that pass returns to either names
    nothing — the control, which keeps what the first verdict decided, its
    reason and its drop included — or declines the finding by name, whose
    words then decide: its reason replaces the earlier one, and it is dropped
    exactly where that later decline judges it not worth filing. What is
    filed and what the report names follow the record, and the accounting
    event names the finding with the cause wherever its drop changed, and
    says nothing where it did not."""
    name = f"{first}-then-{later}".replace(" ", "-")
    run = run_of(tmp_path, name, [fixed.FIRST_LOOKS[first], LATER_LOOKS[later]])
    assert run.state["repair_pass_count"] == 1

    was_dropped = first == "judged not worth filing"
    if later == "leaves it unnamed":
        dropped = was_dropped
        words = DROP_WORDS if was_dropped else None
        reason = None if first == "passed over" else DECLINE_REASON
    else:
        dropped = later == "drops it"
        words = LATER_DROP if dropped else None
        reason = LATER_REASON

    entry = fixed.left_entry(run, SLUG)
    assert entry["dropped"] is dropped
    assert entry.get("not_worth_filing") == words
    assert entry.get("reason") == reason
    assert entry["reason_given"] is (reason is not None)
    assert fixed.filed_once(filings, SLUG) == (0 if dropped else 1)
    if dropped:
        assert fixed.named(run, "discarded") == {SLUG: words}
        assert SLUG not in fixed.named(run, "backlog")
    else:
        assert SLUG in fixed.named(run, "backlog")
        assert SLUG not in fixed.named(run, "discarded")
        if reason is not None:
            assert fixed.named(run, "backlog")[SLUG] == reason

    moves = fixed.later_moves(run)
    if dropped != was_dropped:
        (move,) = moves
        assert SLUG in move
        assert DECLINED_CAUSE in move
        assert (words or reason) in move
    else:
        assert moves == []


def test_a_finding_of_its_own_declined_on_the_returning_verification_is_filed(
        tmp_path, filings):
    """The first verdict repairs the routed finding and one of the checking
    stage's own, and the pass runs; the verification it returns to declines
    the checking stage's own by the slug its classification carries. That
    finding is left with the decline's reason, filed once from its
    classification with that reason as why the run left it, and named by its
    slug among the findings sent to the backlog — while the routed finding is
    still named among the repaired. The accounting event the returning
    verification writes names the finding by its key, as moved from acted on
    to left, with the decline's cause and its reason, and counts what the
    checking stage's own now stand at. The run below, whose returning
    verification names nothing, is the control."""
    run = run_of(tmp_path, "own-declined-on-return", [
        verdict(repair=[repair_of(FOUND), OWN]),
        declining(reason=DECLINE_REASON, slug=OWN_SLUG)])
    own = fixed.own_left(run)[OWN_SLUG]
    assert own["reason"] == DECLINE_REASON
    assert own["finding"]["location"] == OWN["location"]
    assert own["finding"][story_inspection.CLASSIFICATION] == OWN_CLASSIFICATION
    assert OWN_SLUG not in own_acted(fixed.accounting(run))
    assert fixed.filed_once(filings, OWN_SLUG) == 1
    brief = fixed.own_left_brief_in_the_queue(run)
    assert brief["title"] == OWN_CLASSIFICATION["title"]
    assert DECLINE_REASON in brief["body"]
    assert fixed.named(run, "backlog") == {OWN_SLUG: DECLINE_REASON}
    assert fixed.named(run, "repaired") == {SLUG: ""}

    (move,) = fixed.later_moves(run)
    assert ("1 of the checking stage's own moved from acted on to left for "
            "the run's completion because") in move
    assert f"{DECLINED_CAUSE} — {OWN_SLUG}: {DECLINE_REASON}" in move
    assert "of the checking stage's own 0 acted on and 1 left" in move
    assert moves_naming(run, OWN_SLUG) == [move]


def test_the_same_finding_of_its_own_left_unnamed_is_named_among_the_repaired(
        tmp_path, filings):
    """The control: the returning verification names nothing, so the
    checking stage's own finding stays fixed. The accounting records it among
    the findings acted on by its key and leaves none of its own, nothing is
    filed for it, and the report names it beside the routed finding among the
    findings repaired within the run. Nothing moved, so the returning
    verification writes no accounting event and no event names the key — the
    run above, where the same reading finds the event, being the control for
    that absence."""
    run = run_of(tmp_path, "own-unnamed-on-return", [
        verdict(repair=[repair_of(FOUND), OWN]), PASS])
    assert fixed.own_left(run) == {}
    assert own_acted(fixed.accounting(run)) == [OWN_SLUG]
    assert fixed.filed_once(filings, OWN_SLUG) == 0
    assert fixed.named(run, "repaired") == {SLUG: "", OWN_SLUG: ""}
    assert fixed.named(run, "backlog") == {}
    assert fixed.later_moves(run) == []
    assert moves_naming(run, OWN_SLUG) == []


def moves_naming(run, key: str) -> list[str]:
    """Every accounting event of the run that names `key` together with the
    words the event names a later decline by."""
    return [one["message"] for one in inspected.accounting_events(run)
            if key in one["message"] and DECLINED_CAUSE in one["message"]]


#: A finding of the checking stage's own carrying a decision, which the
#: verification its pass returns to rejects by the finding's key while asking
#: for the routed finding to be repaired again — so the finding is left for
#: a cause other than a decline, and another pass returns to a third
#: verification.
DECIDED_OWN = {**OWN, fixed.DECISION: dict(fixed.CHOSEN)}
REJECTING_OWN = verdict(repair=[repair_of(FOUND)],
                        reject={OWN_SLUG: fixed.REJECTION_REASON})

#: What that third verification makes of the left finding: a decline judging
#: it not worth filing, or — the control — nothing.
ON_A_REJECTED_OWN = {
    "drops it": declining(reason=LATER_REASON, dropped=LATER_DROP,
                          slug=OWN_SLUG),
    "names nothing": PASS,
}


@pytest.mark.parametrize("later", sorted(ON_A_REJECTED_OWN))
def test_a_later_decline_changing_the_drop_of_a_left_finding_of_its_own_is_said(
        tmp_path, filings, later):
    """The checking stage's own decided finding is repaired, and the
    verification its pass returns to rejects the decision, leaving it; a
    third verification then declines it by its key, judging it not worth
    filing. The decline's words replace the rejection's, the rejected
    decision carries over, and the finding is dropped: nothing is filed for
    it, the report names it among the discarded with the decline's words, and
    the accounting event names it by its key as left with its drop changed,
    with the decline's cause and words. The control's third verification names
    nothing: the finding stays left on the rejection, is filed once from its
    classification and named among the findings sent to the backlog, and no
    accounting event names its key with a decline's cause."""
    run = run_of(tmp_path, f"rejected-own-then-{later}".replace(" ", "-"), [
        verdict(repair=[repair_of(FOUND), DECIDED_OWN]), REJECTING_OWN,
        ON_A_REJECTED_OWN[later]])
    assert run.state["repair_pass_count"] == 2
    own = fixed.own_left(run)[OWN_SLUG]
    assert own["decision_rejected"] is True
    assert OWN_SLUG not in own_acted(fixed.accounting(run))
    assert fixed.named(run, "repaired") == {SLUG: ""}
    if later == "drops it":
        assert own["dropped"] is True
        assert own["not_worth_filing"] == LATER_DROP
        assert own["reason"] == LATER_REASON
        assert fixed.filed_once(filings, OWN_SLUG) == 0
        assert fixed.named(run, "discarded") == {OWN_SLUG: LATER_DROP}
        assert OWN_SLUG not in fixed.named(run, "backlog")
        (move,) = moves_naming(run, OWN_SLUG)
        assert ("1 of the checking stage's own left for the run's completion "
                f"with the drop changed because {DECLINED_CAUSE}") in move
        assert (f"{OWN_SLUG}: now judged not worth filing, so nothing is "
                f"filed for it: {LATER_DROP}") in move
        assert "of the checking stage's own 0 acted on and 1 left" in move
        assert fixed.later_moves(run) == [move]
    else:
        assert own["dropped"] is False
        assert fixed.REJECTION_REASON in own["reason"]
        assert fixed.filed_once(filings, OWN_SLUG) == 1
        assert fixed.named(run, "backlog") == {OWN_SLUG: own["reason"]}
        assert fixed.named(run, "discarded") == {}
        assert moves_naming(run, OWN_SLUG) == []


# ==========================================================================
# A fix counts as made only once the run starts it
# ==========================================================================


@pytest.fixture
def checked(tmp_path):
    """A target and a harness for story-213's definition with the clean-clone
    check declared between the two pass blocks, each pair of its own so one
    test can hold a run beside its control."""
    def make(name: str) -> tuple[Path, Path]:
        harness = inspected.materialize(
            reported.CHECKED_WORKFLOW, tmp_path / f"{name}-harness",
            rules=filed_once.RULES)
        target = inspected.build_target(
            tmp_path / f"{name}-target",
            workflow=reported.CHECKED_WORKFLOW["name"])
        return target, harness
    return make


#: The routed finding the repair is asked for, and what the next attempt's
#: inspection reads: nothing, so the finding is not raised again.
FOR_REPAIR = reported.FOR_REPAIR
REPAIR_THEN_PASS = [reported.asking_for_a_repair(), PASS]
RAISED_ONCE = [[FOR_REPAIR], []]


def test_a_repair_a_red_run_held_back_is_not_repaired(
        checked, tmp_path, filings, monkeypatch):
    """The fresh-clone run before the verification is red, and the verdict
    passes over it asking for the routed finding to be repaired. A repair
    pass is routed only from a verification given a passing run, so it is
    held back, and the run is refused at its end with the failure still
    outstanding. The accounting still says the verdict named the finding, and
    records its fix as never started, so the readers do not count it acted on
    and nothing names it as repaired or files it. The run below, identical but
    for the run passing, is the control."""
    checks = reported.failing_the_check_on(monkeypatch, 1)
    run = drive(*checked("check-failed"), tmp_path, per_attempt=RAISED_ONCE,
                verdicts=REPAIR_THEN_PASS, name="check-failed")
    assert run.code == 2
    assert run.state["status"] == "escalated"
    assert run.state["retry_count"] == 0
    assert run.state["repair_pass_count"] == 0
    assert run.state["unshadowed_suite_failure"]
    # The premise: the suite the real check ran was green, so what held the
    # repair back is the substituted exit code.
    assert [one.exit_code for one in checks] == [0]
    assert CLEAN_CLONE_FAILED in kinds(run)

    recorded = inspected.accounting(run, 1)
    assert recorded["acted_on_slugs"] == [FOR_REPAIR["slug"]]
    assert owed(recorded) == [FOR_REPAIR["slug"]]
    assert story_inspection.acted_on_slugs(run.run_dir, ARTIFACT, 1) == ()
    # A refused run writes no completion report, so nothing names the finding
    # as repaired; the control below completes and writes one that does.
    assert not (run.run_dir / reported.COMPLETION_REPORT).exists()
    assert filings == []


def test_the_same_repair_with_the_check_passing_is_named_as_repaired(
        checked, tmp_path, filings):
    """The control: nothing is substituted, the check passes, the repair pass
    is routed and its stage entered, so no fix is recorded as not started,
    the readers count the finding acted on, and the report names it among the
    findings repaired within the run."""
    run = drive(*checked("check-passed"), tmp_path, per_attempt=RAISED_ONCE,
                verdicts=REPAIR_THEN_PASS, name="check-passed")
    assert run.code == 0
    assert run.state["retry_count"] == 0
    assert run.state["repair_pass_count"] == 1
    assert CLEAN_CLONE_FAILED not in kinds(run)
    recorded = inspected.accounting(run, 1)
    assert owed(recorded) == []
    assert NOT_STARTED not in recorded
    assert story_inspection.acted_on_slugs(run.run_dir, ARTIFACT, 1) == \
        (FOR_REPAIR["slug"],)
    assert reported.named_in(reported.report_of(run), "repaired") == \
        {FOR_REPAIR["slug"]: ""}
    assert filings == []


#: The escalated stretch: the writing and judging stages each report one
#: invocation's spending, and the ceiling is three of them — the first attempt
#: spends two, so a retry routed to the writing stage is let through and the
#: stage after it is refused. The stretch that names the finding with no
#: retry left escalates at the verdict instead, before the ceiling is reached.
STRETCH_COSTS = {WRITING: SPENT, JUDGING: SPENT}
STRETCH_CEILING = 3 * SPENT


def escalated_stretch(tmp_path: Path, name: str, *, max_retries: int):
    """A stretch whose one verdict fails naming the routed finding, under a
    retry ceiling of `max_retries`, and its resume: a developer's change, and
    a later stretch whose inspection routes nothing and whose verdict passes.
    Answers the state the stretch escalated with — read before the resume,
    which rewrites it — the stages it invoked, and the resumed run."""
    target, harness = fresh(tmp_path, name, ceiling=STRETCH_CEILING,
                            max_retries=max_retries)
    escalated = drive(target, harness, tmp_path, per_attempt=[[FOUND], []],
                      verdicts=[inspected.failing_naming(FOUND)],
                      costs=STRETCH_COSTS, name=f"{name}-escalated")
    assert escalated.code == 2
    stopped = escalated.state
    assert stopped["status"] == "escalated"
    filed_once.ready_to_resume(escalated, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed")
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 1
    return stopped, escalated.runner.calls, resumed


def test_an_escalated_stretch_files_a_fix_it_never_started_on_resume(
        tmp_path, filings):
    """The stretch's one verdict names the routed finding in a blocking issue
    with no retry left, so the run escalates there and the retry carrying the
    fix is never routed. The accounting records the fix as never started.
    Resumed, the later stretch's inspection does not route the finding, so
    the filing recovers it from the earlier stretch: filed once, and named
    among the findings sent to the backlog with the ground saying the fix a
    check asked for was never started. The pair below, whose naming verdict's
    retry was routed, is the control."""
    stopped, calls, resumed = escalated_stretch(
        tmp_path, "retry-never-routed", max_retries=0)
    assert stopped["retry_count"] == 0
    assert stopped["stopped_on_cost"] is False
    assert calls == list(inspected.STAGE_NAMES)
    assert owed(accounting_in(earlier_entry(resumed))) == [SLUG]
    assert fixed.filed_once(filings, SLUG) == 1
    assert fixed.named(resumed, "backlog") == {SLUG: NOT_STARTED_GROUND}
    assert SLUG not in fixed.named(resumed, "repaired")


def test_the_same_stretch_whose_retry_was_routed_is_not_filed(
        tmp_path, filings):
    """The control: one more retry allowed, so the verdict naming the finding
    routes its retry, the writing stage it enters passes the run ceiling and
    the fix is started; the stage after it is refused by the ceiling, so the
    stretch still ends on the attempt that named the finding. Resumed exactly
    as above, the finding is not filed and is named among the findings
    repaired within the run."""
    stopped, calls, resumed = escalated_stretch(
        tmp_path, "retry-routed", max_retries=1)
    assert stopped["retry_count"] == 1
    assert stopped["stopped_on_cost"] is True
    assert calls == [*inspected.STAGE_NAMES, WRITING]
    recorded = accounting_in(earlier_entry(resumed))
    assert recorded["acted_on_slugs"] == [SLUG]
    assert owed(recorded) == []
    assert fixed.filed_once(filings, SLUG) == 0
    assert SLUG in fixed.named(resumed, "repaired")
    assert SLUG not in fixed.named(resumed, "backlog")


#: The ceiling that stops the stage a retry enters: the first attempt spends
#: two invocations' worth, so the retry its verdict routes is refused at its
#: stage before the fix it carries is started.
BEFORE_THE_RETRY = 2 * SPENT

#: Where a resume of that stop enters, by the stage the retry was noted for:
#: that stage, where no --stage is given, or the stage after it.
RETRY_RESUMES = {"at the retry's stage": 0, "past the retry's stage": 1}


def stopped_before_the_retry(tmp_path: Path, name: str, failing: dict, *,
                             routes: dict | None = None):
    """A stretch whose one verdict fails naming the routed finding and routes
    its retry, and whose ceiling refuses the stage that retry enters, so the
    stretch stops with the fix asked for and never started. Answers the
    target, the harness and the stopped run."""
    target, harness = fresh(tmp_path, name, ceiling=BEFORE_THE_RETRY,
                            routes=routes)
    stopped = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                    verdicts=[failing], costs=STRETCH_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.state["retry_count"] == 1
    assert stopped.runner.calls == list(inspected.STAGE_NAMES)
    assert owed(inspected.accounting(stopped)) == [SLUG]
    return target, harness, stopped


def stage_after(stage: str, steps: int) -> str:
    return inspected.STAGE_NAMES[inspected.STAGE_NAMES.index(stage) + steps]


@pytest.mark.parametrize("where", sorted(RETRY_RESUMES))
def test_a_retry_the_ceiling_stopped_before_its_stage_is_started_by_the_resume_that_runs_it(
        tmp_path, filings, where):
    """The stretch's failed verdict names the routed finding and its retry is
    routed, but the ceiling refuses the stage the retry enters, so the fix is
    noted and never started there. Resumed at that stage, the stage passes
    the ceiling in the new entry and the start is recorded against the
    accounting of the entry and attempt whose verdict asked for it — which
    the resume moved into the earlier entry's directory — so the finding is
    not filed and is named among the findings repaired within the run.
    Resumed past that stage — the control, differing in where the resume
    enters — the stage is never run again, the fix is never started, and the
    finding is filed once with the not-started ground."""
    name = where.replace(" ", "-").replace("'", "")
    target, harness, stopped = stopped_before_the_retry(
        tmp_path, name, inspected.failing_naming(FOUND))
    stopped_at = stopped.state["current_stage"]
    past = RETRY_RESUMES[where]
    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed",
                    start_stage=stage_after(stopped_at, past) if past else None)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 1
    earlier = accounting_in(earlier_entry(resumed))
    if past:
        assert stopped_at not in resumed.runner.calls
        assert owed(earlier) == [SLUG]
        assert fixed.filed_once(filings, SLUG) == 1
        assert fixed.named(resumed, "backlog") == {SLUG: NOT_STARTED_GROUND}
        assert SLUG not in fixed.named(resumed, "repaired")
    else:
        assert resumed.runner.calls[0] == stopped_at
        assert owed(earlier) == []
        assert story_inspection.acted_on_slugs(
            earlier_entry(resumed), ARTIFACT, 1) == (SLUG,)
        assert fixed.filed_once(filings, SLUG) == 0
        assert SLUG in fixed.named(resumed, "repaired")
        assert SLUG not in fixed.named(resumed, "backlog")


#: A route this module adds to the judging stage's table, entering the stage
#: after the first, so a retry can be noted for a stage a resume can enter
#: before.
LATER_CATEGORY = "zzz-the-validation"
LATER_ROUTES = {LATER_CATEGORY: {
    "stage": VALIDATING,
    "when": "the validation the story asked for is missing"}}


@pytest.mark.parametrize("where", sorted(RETRY_RESUMES))
def test_a_noted_fix_survives_a_resume_that_stops_again_before_its_stage(
        tmp_path, filings, where):
    """The stretch's failed verdict routes its retry to the stage after the
    first, and the ceiling refuses that stage, so the fix is noted and never
    started. The first resume enters before the noted stage with --stage,
    and that entry's first stage spends the whole allowance, so the ceiling
    refuses the noted stage again: the note is still on the state, naming
    the stage and the entry whose verdict asked for it, and that entry's
    accounting still records the fix as never started. The second resume
    enters at the noted stage, which passes the ceiling, so the start is
    recorded against the first entry's accounting and the finding is not
    filed. The control enters the second resume past the noted stage, so the
    fix is never started and the finding is filed with the not-started
    ground."""
    name = where.replace(" ", "-").replace("'", "")
    failing = {**inspected.failing_naming(FOUND), "retry_target": LATER_CATEGORY}
    target, harness, stopped = stopped_before_the_retry(
        tmp_path, name, failing, routes=LATER_ROUTES)
    noted_stage = stopped.state["current_stage"]
    assert noted_stage == VALIDATING
    first_entry = stopped.state["resume_count"]
    note = stopped.state["fix_to_start"]
    assert note[story_coordinator.FIX_STAGE] == noted_stage
    assert note[story_coordinator.FIX_ENTRY] == first_entry

    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name} once")
    again = drive(target, harness, tmp_path, per_attempt=[], verdicts=[],
                  costs={WRITING: BEFORE_THE_RETRY}, name=f"{name}-once",
                  start_stage=WRITING)
    assert again.code == 2
    assert again.state["stopped_on_cost"] is True
    assert again.state["resume_count"] == first_entry + 1
    assert again.runner.calls == [WRITING]
    assert again.state["current_stage"] == noted_stage
    assert again.state["fix_to_start"] == note
    assert owed(accounting_in(earlier_entry(again))) == [SLUG]

    past = RETRY_RESUMES[where]
    filed_once.ready_to_resume(again, f"MARKER-RESUMED {name} twice")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-twice",
                    start_stage=stage_after(noted_stage, past) if past else None)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == first_entry + 2
    earlier = accounting_in(earlier_entry(resumed))
    if past:
        assert noted_stage not in resumed.runner.calls
        assert owed(earlier) == [SLUG]
        assert fixed.filed_once(filings, SLUG) == 1
        assert fixed.named(resumed, "backlog") == {SLUG: NOT_STARTED_GROUND}
    else:
        assert resumed.runner.calls[0] == noted_stage
        assert owed(earlier) == []
        assert fixed.filed_once(filings, SLUG) == 0
        assert SLUG in fixed.named(resumed, "repaired")
        assert SLUG not in fixed.named(resumed, "backlog")


#: The pass the ceiling stops: only the judging stage reports spending, so the
#: first verdict brings the run to one invocation's worth. A ceiling of one
#: refuses the stage the pass would enter; a ceiling of two lets it through.
PASS_COSTS = {JUDGING: SPENT}
CEILINGS = {"stopped by the ceiling": SPENT, "let through": 2 * SPENT}


@pytest.mark.parametrize("ceiling", sorted(CEILINGS))
def test_a_pass_the_run_ceiling_stops_before_its_stage_leaves_its_fix_not_started(
        tmp_path, filings, ceiling):
    """The first verdict asks for the routed finding to be repaired and the
    repair pass is routed. Under the lower ceiling the stage it would enter is
    refused, the run stops, and the accounting records the fix as never
    started: the readers count it left, read it back as part of the remainder
    and give it the not-started ground. Under the higher ceiling — the
    control, differing in the ceiling alone — the stage is entered, the fix is
    started, nothing is recorded as owed, and the completed run's report names
    the finding among the findings repaired within the run."""
    name = ceiling.replace(" ", "-")
    target, harness = fresh(tmp_path, name, ceiling=CEILINGS[ceiling])
    run = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                verdicts=[verdict(repair=[repair_of(FOUND)]), PASS],
                costs=PASS_COSTS, name=name)
    assert run.state["repair_pass_count"] == 1
    recorded = inspected.accounting(run)
    assert recorded["acted_on_slugs"] == [SLUG]
    readers = (story_inspection.acted_on_slugs(run.run_dir, ARTIFACT, 1),
               story_inspection.remainder_findings(run.run_dir, ARTIFACT, 1),
               story_inspection.declined_grounds(run.run_dir, ARTIFACT, 1))
    if ceiling == "stopped by the ceiling":
        assert run.code == 2
        assert run.state["stopped_on_cost"] is True
        assert run.runner.calls == list(inspected.STAGE_NAMES)
        assert owed(recorded) == [SLUG]
        acted, remainder, grounds = readers
        assert acted == ()
        assert remainder == [FOUND]
        assert grounds[SLUG]["reason"] == NOT_STARTED_GROUND
    else:
        assert run.code == 0
        assert run.state["status"] == "completed"
        assert NOT_STARTED not in recorded
        assert readers == ((SLUG,), [], {})
        assert fixed.named(run, "repaired") == {SLUG: ""}
        assert fixed.filed_once(filings, SLUG) == 0


#: The location the routed repair entry names the finding by — the key a
#: reading that took the entry for a finding of the checking stage's own would
#: record it under.
CARRIED_LOCATION = repair_of(FOUND)["location"]

#: The accounting's records that key a finding of the checking stage's own, or
#: a fix not started, by the key the checking stage gave it.
OWN_RECORDS = ("own_left", OWN_ACTED_ON, NOT_STARTED)


def records_keying(directory: Path, key: str, attempt: int = 1) -> list[str]:
    """Which of `OWN_RECORDS` one attempt's accounting artifact carries an
    entry keyed by `key` in — read off the artifact as written, and empty
    where the attempt wrote none."""
    path = Path(directory) / story_inspection.accounting_artifact_file(
        ARTIFACT, attempt)
    recorded = (json.loads(path.read_text(encoding="utf-8"))
                if path.is_file() else {})
    return [name for name in OWN_RECORDS
            if key in {one.get("slug") for one in recorded.get(name, ())}]


@pytest.mark.parametrize("ceiling", sorted(CEILINGS))
def test_a_run_resumed_after_the_ceiling_stopped_its_pass_names_the_finding_once(
        tmp_path, filings, ceiling):
    """The run of the case above, resumed: the later stretch's inspection
    routes nothing and its verdict passes. A run the ceiling stopped re-enters
    the stage it refused, and the pass routed there carries into the resumed
    entry, because no verification judged its work before the stop; so the
    stage passes the ceiling with the pass live and the repair entry naming
    the finding is in front of the later stretch's verdict. The run the
    ceiling let through, resumed by nothing, is the control: the same reading
    finds the finding named once there too.

    What the account decides is that the pass the resume carried made the
    fix the earlier stretch asked for: the start is recorded against the
    accounting of the entry and attempt whose verdict asked for it, which the
    resume moved into the earlier entry's directory, so the fix that
    accounting recorded as owed before the resume is owed no longer there.
    The finding is named once, among the findings repaired within the run,
    and is not filed. The control for "not filed" is the run resumed past the
    pass's stage, in the test below, where the same readers find it
    filed with the not-started ground. The repair entry the resumed stretch's
    verdict meets names a slug the earlier stretch routed, so it is keyed as
    no finding of the checking stage's own: no record of the resumed
    stretch's accounting carries its location. A finding is named among those
    sent to the backlog exactly when it is filed, in both runs. The controls
    for the absent records are the keying rule keying this entry by its
    location where the earlier stretch's slugs are not read, and the record
    reading seeing a location keyed in each record, both below."""
    name = ceiling.replace(" ", "-")
    target, harness = fresh(tmp_path, name, ceiling=CEILINGS[ceiling])
    run = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                verdicts=[verdict(repair=[repair_of(FOUND)]), PASS],
                costs=PASS_COSTS, name=name)
    if ceiling == "stopped by the ceiling":
        assert run.code == 2
        # The premise, read by the reader the resumed entry is read by below:
        # the stretch the ceiling stopped never started the fix.
        assert owed(inspected.accounting(run)) == [SLUG]
        stopped_at = run.state["current_stage"]
        filed_once.ready_to_resume(run, f"MARKER-RESUMED {name}")
        run = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed")
        assert run.state["resume_count"] == 1
        # The resumed entry ran the stage the ceiling refused, which the run
        # resumed past it, below, never runs.
        assert run.runner.calls[0] == stopped_at
    assert run.code == 0
    assert run.state["status"] == "completed"
    account = "\n\n".join(reported.account_body(reported.report_of(run)))
    assert account.count(SLUG) == 1, account

    filed = fixed.filed_once(filings, SLUG)
    assert (SLUG in fixed.named(run, "backlog")) is (filed == 1)
    assert records_keying(run.run_dir, CARRIED_LOCATION) == []
    assert filed == 0
    assert fixed.named(run, "repaired") == {SLUG: ""}
    assert fixed.named(run, "backlog") == {}
    if ceiling == "stopped by the ceiling":
        assert story_inspection.slugs_routed_before(run.run_dir, ARTIFACT) == \
            (SLUG,)
        earlier = accounting_in(earlier_entry(run))
        assert owed(earlier) == []
        assert NOT_STARTED not in earlier
        assert story_inspection.acted_on_slugs(
            earlier_entry(run), ARTIFACT, 1) == (SLUG,)
    else:
        assert story_inspection.slugs_routed_before(run.run_dir, ARTIFACT) == ()


def test_a_run_resumed_past_the_stage_of_the_pass_the_ceiling_stopped_files_it_as_never_started(
        tmp_path, filings):
    """The run the ceiling stopped before its pass's stage, resumed with
    --stage at the stage after that one: the pass's stage is never run again,
    so the fix the earlier stretch asked for is never started, and the
    finding is filed once from that stretch with the not-started ground and
    named among the findings sent to the backlog and never among the
    repaired. This is the control for "not filed" in the case above, which
    differs from it only in where the resume enters."""
    name = "resumed-past-the-pass"
    target, harness = fresh(tmp_path, name, ceiling=CEILINGS["stopped by the ceiling"])
    stopped = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                    verdicts=[verdict(repair=[repair_of(FOUND)]), PASS],
                    costs=PASS_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    entered = stopped.state["current_stage"]
    past = inspected.STAGE_NAMES[inspected.STAGE_NAMES.index(entered) + 1]

    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed", start_stage=past)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert entered not in resumed.runner.calls
    assert owed(accounting_in(earlier_entry(resumed))) == [SLUG]
    assert fixed.filed_once(filings, SLUG) == 1
    assert fixed.named(resumed, "backlog") == {SLUG: NOT_STARTED_GROUND}
    assert SLUG not in fixed.named(resumed, "repaired")


def test_a_run_resumed_after_the_ceiling_stopped_a_later_stage_of_its_pass_names_the_finding_once(
        tmp_path, filings):
    """The other shape a resume meets a live pass in: the stage the repair
    pass enters clears the run ceiling, so the fix is started, and the ceiling
    refuses the stage after it. Resumed at that stage, the later stretch's
    inspection routes nothing and its verdict passes, with the pass record
    live again. The entry it carries names the slug the earlier stretch
    routed, so no record of either stretch's accounting keys its location,
    the earlier stretch's fix counts as made, nothing is filed, and the report
    names the finding once — among the findings repaired within the run. The
    run the ceiling stops before the pass's stage, in the case above, is the
    control for the filing: there the same reading finds it filed."""
    name = "later-stage-stopped"
    target, harness = fresh(tmp_path, name, ceiling=STRETCH_CEILING)
    stopped = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                    verdicts=[verdict(repair=[repair_of(FOUND)]), PASS],
                    costs=STRETCH_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.state["repair_pass_count"] == 1
    assert stopped.runner.calls == [*inspected.STAGE_NAMES, WRITING]
    assert owed(inspected.accounting(stopped)) == []

    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed")
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 1
    assert story_inspection.slugs_routed_before(resumed.run_dir, ARTIFACT) == \
        (SLUG,)
    assert records_keying(resumed.run_dir, CARRIED_LOCATION) == []
    assert records_keying(earlier_entry(resumed), CARRIED_LOCATION) == []
    account = "\n\n".join(reported.account_body(reported.report_of(resumed)))
    assert account.count(SLUG) == 1, account
    assert fixed.named(resumed, "repaired") == {SLUG: ""}
    assert fixed.named(resumed, "backlog") == {}
    assert fixed.filed_once(filings, SLUG) == 0


def test_the_keying_reads_a_carried_entry_by_what_every_stretch_routed():
    """The coordinator's keying of the checking stage's own findings, asked
    about the repair entry the resumed stretches above meet. Carried by a live
    pass record and read beside the slugs an earlier stretch routed, it names
    one of them and is keyed by nothing; the control, the same entry read
    against the resumed stretch's own routed slugs alone, is keyed by its
    location — which is the misreading the absences above say did not
    happen. The verdict's own entries are read against the current stretch's
    slugs alone, so a finding the checking stage raises under a slug only an
    earlier stretch routed is still its own."""
    carried = repair_of(FOUND)
    assert story_coordinator.own_findings_of(
        (), carried=([carried],), routed_before=(SLUG,)) == {}
    assert story_coordinator.own_findings_of(
        (), carried=([carried],)) == {CARRIED_LOCATION: carried}
    assert story_coordinator.own_findings_of(
        (), [carried], routed_before=(SLUG,)) == {CARRIED_LOCATION: carried}


def test_the_record_reading_sees_a_location_keyed_in_each_record(tmp_path):
    """Control for the absences above: an accounting written through the one
    writer with the carried entry's location keyed in every record of the
    checking stage's own, and in the record of fixes not started, is reported
    in each by the same reading; the same artifact written without them is
    reported in none."""
    keyed = written_as_before(
        tmp_path, "location-keyed",
        own_left=[{**story_inspection._left_entry(
            CARRIED_LOCATION, reason=DECLINE_REASON),
            "finding": repair_of(FOUND)}],
        own_acted_on=[{"slug": CARRIED_LOCATION, "finding": repair_of(FOUND)}],
        not_started=[{"slug": CARRIED_LOCATION, "own": True,
                      "finding": repair_of(FOUND)}])
    assert records_keying(keyed, CARRIED_LOCATION) == list(OWN_RECORDS)
    plain = written_as_before(tmp_path, "location-unkeyed")
    assert records_keying(plain, CARRIED_LOCATION) == []


# ==========================================================================
# The completion line counts what the accounting event counted
# ==========================================================================

#: The clause the completion line counts a fix never started in, and the
#: openings the two lines count an attempt's verdict by — the prose a
#: developer reads, read back as written.
NEVER_STARTED_CLAUSE = "named for a fix the run never started"
SPLIT = re.compile(r"routed on attempt (\d+); (\d+) acted on by the verdict, "
                   r"(\d+) left by it")
COMPLETION = re.compile(r"(\d+) held and (\d+) left by the verdict on "
                        r"attempt (\d+)")


def left_by_each_verdict(run) -> dict[int, int]:
    """What each attempt's first accounting event says its verdict left, by
    attempt."""
    said: dict[int, int] = {}
    for event in inspected.accounting_events(run):
        found = SPLIT.search(event["message"])
        if found:
            said.setdefault(int(found[1]), int(found[3]))
    return said


def completion_line(run) -> tuple[str, int, int]:
    """The run's completion line, with the attempt it names and the number it
    says that attempt's verdict left."""
    (filed,) = inspected.filed_events(run)
    found = COMPLETION.search(filed["message"])
    assert found, filed["message"]
    return filed["message"], int(found[3]), int(found[2])


def inspected_run(tmp_path: Path, name: str, verdicts: list[dict]):
    """A run of the inspection module's own workflow, which declares no
    repair pass, inspecting the routed finding on every attempt."""
    harness = inspected.materialize(inspected.WORKFLOW,
                                    tmp_path / f"{name}-harness")
    target = inspected.build_target(tmp_path / f"{name}-target")
    run = inspected.drive(target, harness, tmp_path,
                          findings=[inspected.OWN_FINDING],
                          verdicts=verdicts, name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


def test_the_completion_line_counts_a_fix_never_started_apart_from_what_the_verdict_left(
        tmp_path):
    """The run the inspection module drives for a repairable finding naming
    the slug: the verdict names the routed finding in a repairable entry
    under a workflow declaring no repair pass, so the fix
    is never started and the finding is filed. The accounting event counts it
    acted on and none left; the completion line says the verdict left none
    on that attempt, the event's number, and counts the fix never started in
    a clause of its own.

    The control is a run that started every fix it was asked for: the failed
    verdict naming the finding routes its retry, the next attempt's
    inspection finds the finding again and its verdict leaves it. The line
    says the number that attempt's event says, and carries no such clause."""
    found = inspected.OWN_FINDING
    unstarted = inspected_run(tmp_path, "never-started", [
        inspected.repairing(inspected.naming_the_slug(
            found, inspected.REPAIRABLE_FINDING))])
    line, attempt, left = completion_line(unstarted)
    assert (attempt, left) == (1, 0)
    assert left_by_each_verdict(unstarted) == {1: left}
    assert f"; 1 {NEVER_STARTED_CLAUSE}" in line
    assert owed(inspected.accounting(unstarted)) == [found["slug"]]

    started = inspected_run(tmp_path, "every-fix-started", [
        inspected.failing_naming(found), PASS])
    assert started.state["retry_count"] == 1
    line, attempt, left = completion_line(started)
    assert (attempt, left) == (2, 1)
    assert left_by_each_verdict(started)[attempt] == left
    assert NEVER_STARTED_CLAUSE not in line
    assert owed(inspected.accounting(started, 1)) == []


# ==========================================================================
# A resumed run recognises the checking stage's own finding by its key
# ==========================================================================


#: What the stretch after the resume makes of the defect the checking stage
#: raised before it: its checking stage raises it again under its key and
#: repairs it, its inspection routes it under that slug and the verdict
#: repairs it, or — the control — it is left alone. Each is the inspection's
#: findings and the verdicts of that stretch.
LATER_STRETCHES = {
    "raised again by its checking stage": ([[]], [verdict(repair=[OWN]), PASS]),
    "routed by its inspection under that slug": (
        [[ROUTED_UNDER_OWN_SLUG]],
        [verdict(repair=[repair_of(ROUTED_UNDER_OWN_SLUG)]), PASS]),
    "left alone": ([[]], [PASS]),
}

#: The first stretch: its first attempt fails naming nothing and is retried,
#: and the second attempt's verdict repairs the checking stage's own finding.
#: Only the judging stage reports spending, so the second verdict brings the
#: run to two invocations' worth and a ceiling of two refuses the stage the
#: pass would enter, so the leftover is recorded under the entry's second
#: attempt. The resume below enters past the stage the pass would have
#: entered, so the resumed stretch never runs that stage and never starts the
#: pass's fix: what the later stretch does with the defect is then its own.
STOPPED_ON_A_LATER_ATTEMPT = {
    "per_attempt": [[], []],
    "verdicts": [inspected.failing_into(inspected.RETRY_CATEGORY),
                 verdict(repair=[OWN])],
    "costs": PASS_COSTS,
}
STOPPED_ATTEMPT = 2


@pytest.mark.parametrize("later", sorted(LATER_STRETCHES))
def test_a_resumed_run_files_its_own_leftover_only_where_no_later_stretch_fixed_it(
        tmp_path, filings, later):
    """The first stretch's last verdict repairs a finding of the checking
    stage's own and the run ceiling refuses the stage the pass would enter,
    so the stretch stops with that finding left and its fix never started.
    Resumed past that stage, so the fix is never started in the later
    stretch either, the later stretch either fixes the same defect under the same
    key — its checking stage raising it again, or its inspection routing it
    under that slug — and the earlier stretch's copy is neither filed nor
    named as sent on, while the report names the key among the findings
    repaired within the run; or it leaves the defect alone, the control, and
    the copy is filed once from its classification and named among the
    findings sent to the backlog with the not-started ground. Every
    stretch's own record of the earlier leftover is the same, so what differs
    is what the later stretch did. The test after this one resumes the same
    stop at the pass's stage instead, where the fix is started and nothing is
    filed."""
    name = later.replace(" ", "-")
    target, harness = fresh(tmp_path, name, ceiling=2 * SPENT)
    stopped = drive(target, harness, tmp_path, name=f"{name}-stopped",
                    **STOPPED_ON_A_LATER_ATTEMPT)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.state["retry_count"] == STOPPED_ATTEMPT - 1
    recorded = inspected.accounting(stopped, STOPPED_ATTEMPT)
    assert owed(recorded) == [OWN_SLUG]
    (leftover,) = story_inspection.own_left_entries(
        stopped.run_dir, ARTIFACT, STOPPED_ATTEMPT)
    assert leftover["slug"] == OWN_SLUG
    assert leftover["reason"] == NOT_STARTED_GROUND
    assert leftover["finding"]["location"] == OWN["location"]
    assert leftover["finding"][story_inspection.CLASSIFICATION] == \
        OWN_CLASSIFICATION

    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    per_attempt, verdicts = LATER_STRETCHES[later]
    resumed = drive(target, harness, tmp_path, per_attempt=per_attempt,
                    verdicts=verdicts, name=f"{name}-resumed",
                    start_stage=stage_after(stopped.state["current_stage"], 1))
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert [one["slug"] for one in story_inspection.own_left_entries(
        earlier_entry(resumed), ARTIFACT, STOPPED_ATTEMPT)] == [OWN_SLUG]

    if later == "left alone":
        # The pass the resume carried never ran its stage in either entry, so
        # nothing started its fix: the account names it as repaired only if
        # the entry the carried pass carries is taken for a fix this stretch
        # made.
        assert fixed.filed_once(filings, OWN_SLUG) == 1, \
            fixed.named(resumed, "repaired")
        assert fixed.own_left_brief_in_the_queue(resumed)["title"] == \
            OWN_CLASSIFICATION["title"]
        assert fixed.named(resumed, "backlog") == {OWN_SLUG: NOT_STARTED_GROUND}
        assert OWN_SLUG not in fixed.named(resumed, "repaired")
    else:
        assert fixed.filed_once(filings, OWN_SLUG) == 0
        assert OWN_SLUG in fixed.named(resumed, "repaired")
        assert OWN_SLUG not in fixed.named(resumed, "backlog")
        assert named_anywhere(resumed).count(OWN_SLUG) == 1


def test_a_resumed_run_that_starts_the_fix_its_carried_pass_asked_for_reports_it_repaired(
        tmp_path, filings):
    """The first stretch of the case above, resumed where it stopped — at the
    stage its repair pass enters — rather than past it, and left alone after
    that, as the control case above leaves it. No verification judged the pass
    before the stop, so it carries; its stage passes the run ceiling in the
    resumed entry, so the fix of the checking stage's own finding is started,
    and the start is recorded against the earlier entry's second attempt,
    which then owes nothing and leaves nothing of the checking stage's own.
    The finding is named once, among the findings repaired within the run,
    and is not filed. The "left alone" case above differs from this only in
    where the resume enters, and is the control: there the same readers find
    it filed once with the not-started ground."""
    name = "own-carried-and-started"
    target, harness = fresh(tmp_path, name, ceiling=2 * SPENT)
    stopped = drive(target, harness, tmp_path, name=f"{name}-stopped",
                    **STOPPED_ON_A_LATER_ATTEMPT)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.state["retry_count"] == STOPPED_ATTEMPT - 1
    # The premise, read by the readers the earlier entry is read by below:
    # the stretch the ceiling stopped left the finding with its fix unstarted.
    assert owed(inspected.accounting(stopped, STOPPED_ATTEMPT)) == [OWN_SLUG]
    assert [one["slug"] for one in story_inspection.own_left_entries(
        stopped.run_dir, ARTIFACT, STOPPED_ATTEMPT)] == [OWN_SLUG]
    stopped_at = stopped.state["current_stage"]

    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed")
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.runner.calls[0] == stopped_at
    earlier = accounting_in(earlier_entry(resumed), STOPPED_ATTEMPT)
    assert owed(earlier) == []
    assert story_inspection.own_left_entries(
        earlier_entry(resumed), ARTIFACT, STOPPED_ATTEMPT) == []
    assert fixed.filed_once(filings, OWN_SLUG) == 0
    assert OWN_SLUG in fixed.named(resumed, "repaired")
    assert OWN_SLUG not in fixed.named(resumed, "backlog")
    assert named_anywhere(resumed).count(OWN_SLUG) == 1


# ==========================================================================
# A stop does not change what becomes of the checking stage's own finding
# ==========================================================================


def stopping(*verdicts: dict, costs: dict | None = None) -> dict:
    """One stretch of a run the ceiling stops: at the stage the pass its last
    verdict routes enters, each verdict having spent an equal part of the
    ceiling, unless `costs` says what spends it."""
    return {"verdicts": list(verdicts),
            "costs": costs or {JUDGING: SPENT / len(verdicts)}}


def finishing(*verdicts: dict, start_stage: str | None = None) -> dict:
    """The stretch of a run that completes it, spending nothing."""
    return {"verdicts": list(verdicts), "start_stage": start_stage}


def without_a_stop(stretches: list[dict]) -> list[dict]:
    """The same verdicts in the one stretch of a run nothing stops."""
    return [finishing(*(one for stretch in stretches
                        for one in stretch["verdicts"]))]


def run_in(tmp_path: Path, name: str, stretches: list[dict]) -> inspected.Run:
    """One completed run in these stretches, every one after the first a
    resume of the stop before it, under a story whose scope holds one
    directory back and a ceiling of one invocation's spending. The inspection
    routes nothing on any attempt, so what the run accounts for is what its
    checking stage raised."""
    target, harness = fresh(tmp_path, name, ceiling=SPENT)
    fixed.narrow_the_scope(target)
    run = None
    for number, stretch in enumerate(stretches):
        if run is not None:
            assert run.code == 2, run.messages
            assert run.state["stopped_on_cost"] is True
            filed_once.ready_to_resume(run, f"MARKER-RESUMED {name} {number}")
        run = drive(target, harness, tmp_path, per_attempt=[[], []],
                    name=f"{name}-{number}", **stretch)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["resume_count"] == len(stretches) - 1
    return run


#: What a run keeps of the judgement on a finding it left, by the names its
#: history and the judgement log both give them.
JUDGEMENT = "judgement"
JUDGEMENT_WORDS = "judgement_words"
FINDING_AS_WRITTEN = "finding_as_written"


def ending_of(run, key: str) -> dict:
    """Where a run says a finding ended: each clause of the report naming it
    with the ground that clause states, every brief queued for it, and every
    judgement kept of it."""
    return {
        "report": {clause: fixed.named(run, clause).get(key)
                   for clause in reported.CLAUSES
                   if key in fixed.clause(run, clause)},
        "briefs": [one["payload"] for one in run.queue
                   if one["payload"]["slug"] == key],
        "judgements": [
            {name: one.get(name)
             for name in (JUDGEMENT, JUDGEMENT_WORDS, FINDING_AS_WRITTEN)}
            for one in inspected.events_of_kind(
                run, story_inspection.JUDGEMENT_EVENT)
            if one["slug"] == key],
    }


DROPPING_OWN = declining(reason=LATER_REASON, dropped=LATER_DROP, slug=OWN_SLUG)
DECLINING_OWN = declining(reason=LATER_REASON, slug=OWN_SLUG)
#: The drop again, in an entry giving the finding in words of its own, as one
#: raising a finding only to leave it does.
NAMING_OWN_AGAIN = verdict(decline=[{
    **DROPPING_OWN["declined_findings"][0],
    story_inspection.RAISED_FIELD: "MARKER-NAMED-AGAIN the helper misses a case",
    story_inspection.RAISED_PATHS: [OWN["path"]]}])
ONE_FILE_REFUSED = verdict(repair=[fixed.OWN_REACHABLE, fixed.OWN_FROZEN])
#: The one file the fix reaches is refused, beside a repair that routes a pass.
ALL_REFUSED = verdict(repair=[fixed.OWN_FROZEN, fixed.UNRELATED])
#: The refused part of that fix, asked for again by a verdict that judges the
#: entry refusing it to be about something else.
MADE_AFTER_ALL = verdict(repair=[fixed.bounds.judging(
    fixed.OWN_FROZEN, fixed.bounds.SPEAKS_ELSEWHERE)])
#: Nothing said of the finding, and a repair asked for that has nothing to do
#: with it, so a pass is routed and another verdict follows.
ELSEWHERE = verdict(repair=[fixed.UNRELATED])

#: The clause of the report naming a finding, and the judgements kept of it.
FILED = ("backlog", [story_inspection.LEFT_TO_BE_FILED])
DROPPED = ("discarded", [story_inspection.DROPPED_NOT_WORTH])
REPAIRED = ("repaired", [])

#: What the verdicts of a run do with a finding the checking stage raised, as
#: the stretches of the run that is stopped among them, with the clause naming
#: it at the end and the judgements kept of it.
ACROSS_A_STOP = {
    "one file refused, then nothing said": (
        [stopping(ONE_FILE_REFUSED), finishing(PASS)], *FILED),
    "stopped twice before the next verdict": (
        [stopping(ONE_FILE_REFUSED), stopping(costs={WRITING: SPENT}),
         finishing(PASS)], *FILED),
    "its decision rejected and its files being restored": (
        [stopping(verdict(repair=[DECIDED_OWN]),
                  verdict(repair=[OWN], reject={OWN_SLUG: fixed.REJECTION_REASON})),
         finishing(PASS)], *FILED),
    "corrected, then declined": (
        [stopping(verdict(correct=[OWN])), finishing(DECLINING_OWN)], *FILED),
    "corrected, then dropped": (
        [stopping(verdict(correct=[OWN])), finishing(DROPPING_OWN)], *DROPPED),
    "corrected, then raised again only to be left": (
        [stopping(verdict(correct=[OWN])), finishing(NAMING_OWN_AGAIN)],
        *DROPPED),
    "refused, then dropped": (
        [stopping(ALL_REFUSED), finishing(DROPPING_OWN)], *DROPPED),
    "refused, then dropped two stretches later": (
        [stopping(ALL_REFUSED), stopping(ELSEWHERE),
         finishing(DROPPING_OWN)], *DROPPED),
    "never started, then dropped": (
        [stopping(verdict(repair=[OWN])),
         finishing(DROPPING_OWN, start_stage=VALIDATING)], *DROPPED),
    "corrected, then declined after an unrelated repair": (
        [stopping(verdict(correct=[OWN])),
         finishing(ELSEWHERE, DECLINING_OWN)], *FILED),
    "corrected, then dropped after an unrelated repair": (
        [stopping(verdict(correct=[OWN])),
         finishing(ELSEWHERE, DROPPING_OWN)], *DROPPED),
    "refused, then dropped after an unrelated repair": (
        [stopping(ALL_REFUSED), finishing(ELSEWHERE, DROPPING_OWN)], *DROPPED),
    "refused, then raised for another file after an unrelated repair": (
        [stopping(ALL_REFUSED),
         finishing(ELSEWHERE, verdict(repair=[fixed.OWN_THIRD]), PASS)], *FILED),
    "refused, then made, then nothing said": (
        [stopping(ALL_REFUSED), finishing(MADE_AFTER_ALL, PASS)], *REPAIRED),
}


@pytest.mark.parametrize("what", sorted(ACROSS_A_STOP))
def test_a_stop_does_not_change_what_becomes_of_a_finding_the_run_had_dealt_with(
        tmp_path, filings, what):
    """The run is stopped by its ceiling at the stage a pass enters and
    resumed, and the verdict that first deals with the finding after the
    resume decides it from where the verdicts before the stop left it. That
    may be the first verdict after the resume, or one that follows a verdict
    saying nothing of the finding and asking for an unrelated repair. One left
    with a file of its fix refused, or with its decision rejected, is filed
    though the pass the resume carried names it and the verdict does not. One
    the run had fixed, had left or had not begun to fix is left by a decline
    naming it, and dropped where the decline drops it. A decline that gives
    the finding again in other words is one of those, and the words kept are
    the ones it was first raised in. A brief filed while a file of the fix is
    refused names that file, though a verdict after the resume raised the
    finding for another.

    Once a verdict after the resume has dealt with the finding, where the stop
    left it does not come back: one whose refused part is then made stays
    repaired where the verdict after that says nothing of it.

    The control is the same verdicts in a run nothing stops: the report, the
    queue and the judgements kept all say the finding ended the same way
    there. Where the resume enters past the stage that would have begun the
    fix, that run makes it, and the decline decides the finding there too."""
    stretches, clause, judgements = ACROSS_A_STOP[what]
    ended = ending_of(run_in(tmp_path, "whole", without_a_stop(stretches)),
                      OWN_SLUG)
    filed = clause == "backlog"
    assert list(ended["report"]) == [clause], ended
    assert [one[JUDGEMENT] for one in ended["judgements"]] == judgements, ended
    assert len(ended["briefs"]) == int(filed), ended
    refused = {one["path"] for stretch in stretches
               for said in stretch["verdicts"]
               for one in said.get("repairable_findings", ())
               if one == fixed.OWN_FROZEN}
    for brief in ended["briefs"]:
        assert refused <= set(brief["paths"]), brief

    stopped = run_in(tmp_path, "stopped", stretches)
    assert ending_of(stopped, OWN_SLUG) == ended
    assert fixed.filed_once(filings, OWN_SLUG) == 2 * int(filed)


def test_only_the_first_attempt_after_a_resume_looks_at_the_stretch_before(
        tmp_path, filings):
    """A stretch leaves the finding with its file refused. The resumed stretch
    makes that part of the fix, its verification then fails, and the retry's
    verdict declines the finding by name. A retry is accounted afresh, so the
    decline names a finding its attempt does not hold and decides nothing: the
    finding stays repaired, as it does in the same run without the stop.

    The cases above in which the same decline comes on the first attempt after
    the resume, whether on its first verdict or a later one, are the control:
    there it leaves the finding, and the same reading finds the brief and the
    judgement."""
    stretches = [stopping(ALL_REFUSED), finishing(
        MADE_AFTER_ALL, inspected.failing_into(inspected.RETRY_CATEGORY),
        DECLINING_OWN)]
    for name, these in (("whole", without_a_stop(stretches)),
                        ("stopped", stretches)):
        run = run_in(tmp_path, name, these)
        assert run.state["retry_count"] == 1
        assert ending_of(run, OWN_SLUG) == {
            "report": {"repaired": ""}, "briefs": [], "judgements": []}, name
    assert fixed.filed_once(filings, OWN_SLUG) == 0


# ==========================================================================
# A finding of its own left without a classification
# ==========================================================================


#: The verdict the repair pass returns to with no pass left: a repair of the
#: checking stage's own without a classification, the same with one, or no
#: finding of its own at all.
OWN_LOOKS = {
    "unclassified": verdict(repair=[UNCLASSIFIED_OWN]),
    "classified": verdict(repair=[OWN]),
    "none raised": PASS,
}


@pytest.mark.parametrize("look", sorted(OWN_LOOKS))
def test_an_unclassified_finding_of_its_own_is_named_in_a_clause_of_its_own(
        tmp_path, filings, look):
    """With no repair pass left, the returning verification asks for a repair
    of the checking stage's own, which the run leaves. Carrying no
    classification, it is named under a clause of its own saying it was left
    unfixed and not sent to the backlog because nothing can be filed for it,
    with what is wrong with the classification and why the run left it — and
    never among the findings a verdict judged not worth filing, which this run
    names none of. The completion line still counts the drop under the reason
    it always did, and every finding the account names is named once. The
    control runs carry no such clause: the same finding classified is named
    among the abandoned and filed, and a run raising none of its own names
    only the routed finding, repaired."""
    run = run_of(tmp_path, f"own-{look}".replace(" ", "-"), [
        verdict(repair=[repair_of(FOUND)]), OWN_LOOKS[look]], repairs=1)
    named = named_anywhere(run)
    assert sorted(named) == sorted(set(named))
    unclassified = fixed.clause(run, "unclassified")
    if look == "unclassified":
        key = story_inspection.own_finding_key(UNCLASSIFIED_OWN, (SLUG,))
        (own,) = fixed.own_left(run).values()
        assert own["slug"] == key
        problem = story_inspection.own_classification_problem(own, {})
        assert problem
        assert unclassified
        for words in ("left unfixed", "not sent to the backlog",
                      "nothing can be filed for it"):
            assert words in unclassified, words
        assert (f"{key} ({problem}; the run left it because "
                f"{own['abandoned_because']})") in unclassified
        # Named once, in that clause, and under no other.
        account = "\n\n".join(reported.account_body(reported.report_of(run)))
        assert account.count(key) == 1
        assert key not in named
        assert fixed.named(run, "discarded") == {}
        assert fixed.filed_once(filings, key) == 0
        (filed,) = inspected.filed_events(run)
        assert UNCLASSIFIED in filed["message"]
        assert filed["dropped"] == 1
    else:
        assert unclassified == ""
        assert reported.CLAUSES["unclassified"] not in reported.report_of(run)
        if look == "classified":
            assert OWN_SLUG in fixed.named(run, "abandoned")
            assert fixed.filed_once(filings, OWN_SLUG) == 1
        else:
            assert named == [SLUG]
            assert fixed.named(run, "repaired") == {SLUG: ""}


# ==========================================================================
# An accounting written before this story
# ==========================================================================


OTHER_FOUND = fixed.OTHER_FOUND
OTHER_SLUG = fixed.OTHER_SLUG


def written_as_before(tmp_path: Path, name: str, **new_records) -> Path:
    """An attempt's findings record routing two findings, and an accounting
    of it whose verdict acted on the first and left the second, written
    through the one writer — with whatever this story's records the caller
    adds, and with none of them otherwise, which is the artifact every run
    before this story wrote."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    story_inspection.write_accounting(
        run_dir, ARTIFACT, 1, STORY_ID, routed=[FOUND, OTHER_FOUND],
        acted_on=[FOUND], remainder=[OTHER_FOUND], **new_records)
    return run_dir


def readings(run_dir: Path) -> tuple:
    """What every reader of the accounting makes of one attempt."""
    return (story_inspection.acted_on_slugs(run_dir, ARTIFACT, 1),
            story_inspection.remainder_findings(run_dir, ARTIFACT, 1),
            sorted(story_inspection.declined_grounds(run_dir, ARTIFACT, 1)),
            story_inspection.own_left_entries(run_dir, ARTIFACT, 1),
            story_inspection.own_acted_on_keys(run_dir, ARTIFACT, 1))


def test_an_accounting_carrying_none_of_the_new_records_reads_as_before(tmp_path):
    """The artifact carries neither record, and every reader reads it as it
    is written: the acted-on finding is acted on, the left one is the
    remainder with its entry, and there is nothing of the checking stage's
    own. The control is the same artifact with the first finding's fix
    recorded as never started, which the same readers read as left with the
    not-started ground — so the agreement here is the record's absence
    deciding rather than readers that never look for it."""
    old = written_as_before(tmp_path, "written-before")
    recorded = fixed.artifact_of(old)
    assert NOT_STARTED not in recorded
    assert OWN_ACTED_ON not in recorded
    assert readings(old) == ((SLUG,), [OTHER_FOUND], [OTHER_SLUG], [], ())

    owing = written_as_before(tmp_path, "owing-a-fix",
                              not_started=[{"slug": SLUG}])
    assert owed(fixed.artifact_of(owing)) == [SLUG]
    acted, remainder, grounds, own, own_keys = readings(owing)
    assert acted == ()
    assert remainder == [FOUND, OTHER_FOUND]
    assert grounds == sorted([SLUG, OTHER_SLUG])
    assert story_inspection.declined_grounds(
        owing, ARTIFACT, 1)[SLUG]["reason"] == NOT_STARTED_GROUND
    assert (own, own_keys) == ([], ())


# ==========================================================================
# The entry point that records a started fix
# ==========================================================================


def owing_a_fix(tmp_path: Path, name: str) -> Path:
    """A run directory whose attempt's only verdict asked for the routed
    finding to be repaired, through the accounting a run makes — so its fix
    is recorded as not started."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND)
    fixed.account(run_dir, verdict(repair=[repair_of(FOUND)]))
    assert owed(fixed.artifact_of(run_dir)) == [SLUG]
    return run_dir


def start(run_dir: Path, *carried: dict):
    return story_inspection.record_started_fixes(
        run_dir, artifact=ARTIFACT, attempt=1, findings=list(carried))


def events_log(run_dir: Path) -> list[str]:
    path = run_dir / "events.log"
    if not path.is_file():
        return []
    return path.read_text(encoding="utf-8").splitlines()


def test_a_started_fix_recorded_a_second_time_changes_nothing(tmp_path, capsys):
    """Recording that the pass carrying the fix started removes it from the
    record, so the readers count the finding acted on, answering nothing.
    Recorded again, the artifact is byte for byte what the first record left
    and nothing is said; the first record, which rewrote the artifact, is the
    control for that equality."""
    run_dir = owing_a_fix(tmp_path, "started-twice")
    capsys.readouterr()
    before = fixed.artifact_bytes(run_dir)
    assert start(run_dir, repair_of(FOUND)) is None
    once = fixed.artifact_bytes(run_dir)
    lines = events_log(run_dir)
    assert once != before
    assert owed(fixed.artifact_of(run_dir)) == []
    assert story_inspection.acted_on_slugs(run_dir, ARTIFACT, 1) == (SLUG,)

    assert start(run_dir, repair_of(FOUND)) is None
    assert fixed.artifact_bytes(run_dir) == once
    assert events_log(run_dir) == lines
    assert capsys.readouterr().err == ""


def test_a_start_carrying_another_finding_writes_nothing(tmp_path):
    """A pass whose findings name none of the fixes recorded as not started
    starts none of them, and the artifact is left byte for byte. The same
    call carrying the finding the record owes is the control, which rewrites
    it."""
    run_dir = owing_a_fix(tmp_path, "another-finding")
    before = fixed.artifact_bytes(run_dir)
    start(run_dir, repair_of(OTHER_FOUND))
    assert fixed.artifact_bytes(run_dir) == before
    assert owed(fixed.artifact_of(run_dir)) == [SLUG]
    start(run_dir, repair_of(FOUND))
    assert fixed.artifact_bytes(run_dir) != before


def test_an_attempt_with_no_accounting_has_nothing_to_start(tmp_path, capsys):
    """No accounting artifact: the call writes none, says nothing and raises
    nothing. The directory beside it that holds one is the control, where the
    same call rewrites what is there."""
    empty = tmp_path / "nothing-accounted"
    empty.mkdir()
    assert start(empty, repair_of(FOUND)) is None
    assert sorted(path.name for path in empty.iterdir()) == []
    assert capsys.readouterr().err == ""

    owing = owing_a_fix(tmp_path, "accounted")
    before = fixed.artifact_bytes(owing)
    start(owing, repair_of(FOUND))
    assert fixed.artifact_bytes(owing) != before


def test_a_record_it_cannot_read_costs_that_record_and_is_said(tmp_path, capsys):
    """An accounting artifact that does not parse: the call answers nothing
    and raises nothing, leaves the artifact as it was, prints why on stderr
    and says so in events.log. The readable artifact beside it is the
    control, where the same call prints nothing and the record moves."""
    damaged = owing_a_fix(tmp_path, "damaged")
    capsys.readouterr()
    path = damaged / story_inspection.accounting_artifact_file(ARTIFACT, 1)
    path.write_text("{not json", encoding="utf-8")
    lines = events_log(damaged)
    assert start(damaged, repair_of(FOUND)) is None
    assert path.read_text(encoding="utf-8") == "{not json"
    assert capsys.readouterr().err.strip()
    assert len(events_log(damaged)) == len(lines) + 1

    readable = owing_a_fix(tmp_path, "readable")
    start(readable, repair_of(FOUND))
    assert capsys.readouterr().err == ""
    assert owed(fixed.artifact_of(readable)) == []


def started_fix_calls(source: str) -> list:
    """Every call to the entry point in a source, as the statement enclosing
    it — the sibling module's call-site scan, asked about this entry point."""
    return inspected.pre_stage_calls_in(source,
                                        story_inspection.record_started_fixes)


def test_the_coordinator_records_a_started_fix_in_one_bare_statement():
    """One call site, because the start is recorded where it happens rather
    than corrected at each place the run can leave; and a bare statement,
    because nothing it answers may become a decision."""
    calls = started_fix_calls(inspected.COORDINATOR_SOURCE)
    assert len(calls) == 1
    assert [node for node in calls if not isinstance(node, ast.Expr)] == []


@pytest.mark.parametrize("planted", [
    "    started = story_inspection.record_started_fixes(run_dir)\n",
    "    if story_inspection.record_started_fixes(run_dir):\n"
    "        return 1\n",
    "    return story_inspection.record_started_fixes(run_dir)\n",
])
def test_the_scan_reports_a_call_site_that_reads_what_it_answered(planted):
    """Control for the bare statement above: each planted call site reading
    the answer is found, and found not to be a bare statement."""
    found = started_fix_calls(f"def a_function(run_dir):\n{planted}")
    assert len(found) == 1
    assert [node for node in found if not isinstance(node, ast.Expr)] != []


# ==========================================================================
# What the verifier is told
# ==========================================================================


def triage(text: str) -> str:
    return paragraph_containing(text, DEFAULT_OPENING)


def repairable(text: str) -> str:
    return paragraph_containing(text, REPAIRABLE_PHRASE)


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_says_the_latest_decline_decides_and_a_seen_fix_is_left_unnamed(
        name):
    """A decline on any verification decides the finding, a returning one
    included, so one an earlier verification acted on goes to the backlog or
    is dropped; naming still beats declining in one verdict; and a finding
    seen fixed is left unnamed rather than declined, keeping what was
    decided."""
    text = shipped_prompt_texts()[name]
    decides = sentence_carrying(
        triage(text), "A decline on any verification decides the finding")
    for words in ("a returning one included", "an earlier verification acted on",
                  "goes to the backlog", "not_worth_filing",
                  "still beats declining it"):
        assert words in decides, words
    seen = sentence_carrying(triage(text), "seen fixed")
    assert "left unnamed rather than declined" in seen
    returning = sentence_carrying(
        fixed.inspection_passage(text),
        "Declining one by name on a returning verification")
    assert "an earlier verdict acted on" in returning
    assert "seen fixed unnamed rather than declined" in returning


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_says_a_fix_the_run_never_starts_is_left(name):
    """A finding named for a fix the run never starts is left and filed
    rather than counted as repaired, in the triage paragraph and where the
    inspection's findings are rendered; and the array routes nothing but the
    one exception the schema names, the postponed repair."""
    text = shipped_prompt_texts()[name]
    never = sentence_carrying(triage(text), "never starts")
    assert "is left" in never
    assert "routed and started" in never
    assert "filed as a brief" in never
    returning = sentence_carrying(
        fixed.inspection_passage(text),
        "Declining one by name on a returning verification")
    assert "never starts is left" in returning
    routes = sentence_carrying(triage(text), "Nothing routes on that array")
    assert "postponed" in routes


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_points_its_own_slugs_at_the_inspectors_rule(name):
    """A finding the verifier raises itself takes a slug derived by the rule
    the Inspector's slugs follow, stated by its core clause — the defect, and
    neither the fix nor the file — so a later stretch recognises it, and it
    may be declined by that slug on a later verification."""
    derive = sentence_carrying(repairable(shipped_prompt_texts()[name]),
                               "the rule the Inspector's slugs follow")
    assert "names the defect, and neither the fix nor the file" in derive
    assert "resumed run" in derive
    assert "decline the finding by that slug on a later verification" in derive


def schema_description(*path: str) -> str:
    node = VERDICT_SCHEMA
    for key in path:
        node = node[key]
    return flowed(node["description"])


#: Where the verdict schema describes a finding the verifier raised itself:
#: the classification each kind of finding may carry.
CLASSIFIED_FIELDS = ("correctable_findings", "repairable_findings")


def test_the_verdict_schema_says_the_latest_decline_decides():
    """The declined findings say a decline on any verification decides, a
    returning one included, and its words replace an earlier verification's;
    that a finding seen fixed is left unnamed; and that a finding named for a
    fix the run never starts is left. The slug a decline names may be the
    verifier's own."""
    declined = schema_description("properties", "declined_findings")
    for words in ("decides the finding on any verification of the attempt, a "
                  "returning one included",
                  "the latest verification to decline a finding by name",
                  "this entry's words replace what an earlier verification "
                  "recorded",
                  "A finding seen fixed is left unnamed rather than declined",
                  "A finding named for a fix the run never starts is left"):
        assert words in declined, words
    slug = schema_description("properties", "declined_findings", "items",
                              "properties", "slug")
    assert "a later verification may decline it by" in slug


@pytest.mark.parametrize("field", CLASSIFIED_FIELDS)
def test_the_verdict_schema_says_how_a_finding_of_its_own_is_left_and_named(
        field):
    """The classification lists the ways a finding is left as some among
    others — a later decline and a fix never started among them — and says a
    finding left without one is named under a clause of its own. Its slug is
    derived by the Inspector's rule, which it points to by name and states by
    its core clause, and is followed across the stretches of a resumed run."""
    classification = schema_description(
        "properties", field, "items", "properties", "classification")
    for words in ("among the ways it can", "a later verification declines it "
                  "by name", "the fix asked for is never started",
                  "under a clause of its own"):
        assert words in classification, words
    slug = schema_description("properties", field, "items", "properties",
                              "classification", "properties", "slug")
    for words in ("derived by the rule the Inspector's slugs follow",
                  "prompts/inspector.md",
                  "it names the defect, and neither the fix nor the file",
                  "across the stretches of a resumed run",
                  "a later verification may decline it by"):
        assert words in slug, words


#: The clauses of the Inspector's slug rule beyond its core one. The verifier
#: is pointed at the rule and told its core clause; a verifier text carrying
#: these would be a second statement of the rule.
RULE_BEYOND_ITS_CORE = ("Three to six words",
                        "most general terms that are still true")


def restated(text: str) -> list[str]:
    return [clause for clause in RULE_BEYOND_ITS_CORE if clause in flowed(text)]


def test_no_verifier_text_restates_the_inspectors_slug_rule():
    """Each verifier prompt and both classification slug descriptions carry
    the rule's core clause and none of the rest of it. The control is the
    same reading over the rule's own statement, which finds every clause —
    so the absence here is the rule being pointed to rather than a reading
    that matches nothing."""
    for name, text in shipped_prompt_texts().items():
        assert restated(text) == [], name
    for field in CLASSIFIED_FIELDS:
        assert restated(schema_description(
            "properties", field, "items", "properties", "classification",
            "properties", "slug")) == [], field
    assert restated(fixed.shipped_texts()["prompts/inspector.md"]) == \
        list(RULE_BEYOND_ITS_CORE)
