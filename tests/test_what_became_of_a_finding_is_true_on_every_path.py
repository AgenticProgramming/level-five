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
filed as never started. Where the resumed stretch turned that fix down, or
the harness put it back, the finding was reported as fixed and filed nowhere,
and so was a finding the stopped stretch had already left, once the resumed
one said nothing of it. And a finding lost only because the checking stage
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
    pass entered. Since story-310 a pass several stages make fixes on records
    each as started by the stage that makes it: stopped between two of them
    and resumed past the second, the run files the second's fix as never
    started rather than reporting it made; and a state file holding the
    single note a run kept before that is read as that note;
  * **a fix with several parts counts as made only once every part its pass
    carries or postpones is started** — since #704 a part is one file and the
    kind of fix asked for in it, and the promise stops at the stage: a part
    counts as made once the stage that makes it starts, which is all the run
    can know of it, and whether the edit that stage made is right is the
    verification's to judge. A finding two stages share, as two
    code fixes or as a code fix beside a wording fix, is filed once as never
    started where a resume enters past either stage, and is started after all
    where a later resume of the same pass runs the stage the earlier one
    passed over; the same holds of a part postponed to a later verification,
    which stays owed once the wording fix beside it is made and is answered in
    a resumed entry by the slug the earlier entry routed it under, its account
    then the one a run never stopped gives; a finding so left and asked for
    again in the resumed entry is fixed there and filed nowhere;
  * **a run that paused at the stage a pass entered** — that stage passed the
    ceiling and then did not run, so its fix is owed again; continued at the
    stage the run makes it, and continued past the stage the finding is filed
    once as never started. A retry's fix is not taken back by a pause;
  * **a finding of the checking stage's own a resume carried** is accounted for
    alike whether the pass carried it as a wording fix or as a code fix:
    declined by name in the resumed entry it is left and filed with that
    decline's reason, and left unnamed it is named once, as repaired;
  * **what a resumed entry decides of a finding an earlier entry routed** is
    recorded where that finding was routed, so the report and the filing are
    those of the same verdicts in a run that was never stopped, driven beside
    it: the carried fix declined by name, its decision rejected, its repair
    put back by the harness, and the fix asked for again and then made,
    declined or left for want of a pass. Asked for again by a pass the run
    paused at the stage of, the fix is owed there once more. The same holds of
    a finding no pass brought into the resumed entry, because a red run held
    its repair back or its pass ended at the resume. A verdict that says
    nothing of such a finding decides nothing of it, so a record that cannot
    be read is then not said to have cost a decision;
  * **a resumed entry goes on from what the stopped one decided** of a finding
    of the checking stage's own, driven beside the same verdicts in a run never
    stopped: left on a rejected decision, or because a part of its fix was
    refused or abandoned, it stays left until a verdict decides otherwise;
    fixed, it can still be declined; and declined, a later decline's words
    replace the earlier one's. A finding the checking stage raised again itself
    after a retry, under a slug only the retried attempt's inspection routed,
    is since #704 that routed finding, in the resumed entry as in a run never
    stopped, because an entry naming any slug an inspection of the run used
    is about that finding. One carried through an entry that reached no
    verdict and found there again by its inspection stands anew, and a later
    decline reaches it. One whose fix never started is decided by the newer
    entry whose inspection routed it. And a defect both entries left, the
    stopped one as its inspection routed it and the resumed one as its
    checking stage raised it, is sent on once, as the resumed one left it;
  * **one rule for a drop** (#704's, replacing #679's and #681's) — a drop
    stands until a later verdict says something else of the finding: found
    again and said nothing of, it stays dropped and nothing is filed; declined
    by name without a drop, or asked for with no pass left to make the fix,
    it is filed once; dropped again, it is named once in the later words, by a
    resumed run and by one never stopped. The latest drop gives the words
    whichever of the two raised the copy it dropped;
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
    stops; what that verdict decided is what a later one goes on from, and
    since #704 a later attempt of the resumed stretch goes on from it too,
    rather than being accounted afresh;
  * **the report's clause for a finding left without a classification**, which
    names it as left unfixed with nothing filed and never among the findings a
    verdict judged not worth filing;
  * **an accounting written before this story**, which reads exactly as it
    did;
  * **the entry points that record a started fix and take one back** — the one
    call site of each a bare statement, a second record changing nothing, a
    start taken back leaving the record as it was before the start, and a
    record either cannot read costing that record and nothing else, as one the
    record of a resumed entry's decisions cannot read does;
  * **what the verifier is told**, in both shipped verifier prompts, each as its
    stage is given it, and in the verdict schema, read as the subject they
    are, with the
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
  * "a shared fix is not named as repaired", after a resume, a pause or a
    postponement left a part of it out, beside the same stop with every part
    made, where the same readers name it;
  * "no send-back for a postponed repair declined by its slug" beside the same
    resumed entry naming nothing, which is sent back once;
  * "a fix asked for again after the resume is not filed" beside the same
    resume asking for nothing, which files it;
  * "a wording fix declined in the resumed entry is not named as repaired"
    beside the same entry leaving it unnamed, where it is, and beside the same
    finding carried as a code fix;
  * "no clause but this one names the finding", in the cases that hold a whole
    account, beside the case whose account names it in another: left on a
    decline, a rejection, a put-back, a refused part or a spent allowance,
    beside the same finding left unnamed, or its fix asked for again and made,
    and repaired, beside that fix then declined;
  * "the stopped entry's copy of a defect the resumed one left too is not
    filed" beside that copy read in the stopped entry's own record, and beside
    a finding the stopped entry's inspection routed and the resumed one left
    alone, whose copy is filed;
  * "a dropped finding found again is not filed" beside the same finding
    declined by name after it, which the same reading finds filed, and beside
    the same finding fixed after the drop, which is named as repaired;
  * "no pass carries into the resumed entry" beside the runs compared with one
    never stopped, whose same reading finds a pass that does;
  * "no line says a decision could not be recorded" beside the same entry
    declining the finding by name, whose log carries that line;
  * "an entry left no accounting" beside the stop before it, whose accounting
    the same reading finds;
  * "the fix stays owed where the state notes none" beside the same state
    holding the single note, whose fix the resumed stage starts;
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
ceiling, a retry ceiling, a repair allowance and one retry route this module
chooses. What cannot be tested is whether a real verifier declines, leaves
unnamed or names its own slug as it is told: that judgement is the verifier's,
and the reviewer's.
"""
from __future__ import annotations

import ast
import dataclasses
import json
import re
from pathlib import Path

import pytest

import agent_runner
import conftest
import schema_validator
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision as own_code
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    DEFAULT_OPENING,
    REPAIRABLE_PHRASE,
    flowed,
    paragraph_containing,
    shipped_prompt_texts,
)
from test_a_run_whose_agent_cannot_log_in_pauses import failed, logged_out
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
#: It names the file the checking stage's copy is about beside the changed
#: one, because since #704 two findings under one slug are one finding only
#: where they share a file: one sharing none is numbered apart.
ROUTED_UNDER_OWN_SLUG = {
    **FOUND,
    "paths": [*FOUND["paths"], OWN["path"]],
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
          max_retries: int | None = None, routes: dict | None = None,
          clean_clone: bool = False,
          repairs: int = fixed.PASSES) -> tuple[Path, Path]:
    """A target and a harness of their own for the sibling module's checking
    workflow, with a run ceiling, a retry ceiling and a repair allowance of
    this module's choosing where a case needs one, `routes` added to the
    judging stage's retry routing where a case needs a retry entering
    somewhere else, the fresh-clone run declared where `clean_clone` asks for
    it, and nothing else changed — the templates and the rules are
    story-219's."""
    workflow = fixed.checking_workflow(checked=clean_clone, repairs=repairs)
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
    name reports nothing, which is what every fake runner reports. `refused`
    maps the place of an invocation in the run, the first being zero, to what
    it returns instead of doing its stage's work: an agent that could not
    start changes nothing and writes nothing."""

    def __init__(self, *args, costs=None, refused=None, **keywords):
        super().__init__(*args, **keywords)
        self.costs = dict(costs or {})
        self.refused = dict(refused or {})

    def __call__(self, prompt, *, stage, **keywords):
        refusal = self.refused.get(len(self.calls))
        if refusal is not None:
            self.calls.append(stage)
            return refusal
        result = super().__call__(prompt, stage=stage, **keywords)
        return dataclasses.replace(result, cost_usd=self.costs.get(stage))


class OverOlderCode(Spending, own_code.StoryRunner):
    """The runner above writing what the own-code module's runner writes: the
    story's own change to a file the base already held on the writing stage's
    first turn of the run, and one of `repairs` on each turn after it.
    `resumed` says the story's change was written in the entry a resume ended,
    so this entry's first writing turn is already a repair."""

    def __init__(self, *args, resumed: bool = False, **keywords):
        super().__init__(*args, **keywords)
        if resumed:
            self.heads.append("the story's own change, in an earlier entry")


def drive(target: Path, harness: Path, tmp_path: Path, *, per_attempt,
          verdicts, costs=None, refused=None, name: str,
          start_stage: str | None = None, runner_type=Spending,
          **runner_keywords) -> inspected.Run:
    """One run whose inspection answers `per_attempt[n]` on its n-th
    invocation — the filed-once module's Inspector — and whose stages report
    what `costs` says they spent and return what `refused` says they were
    refused with, entered at `start_stage` where a resume names one. The
    stages are run by `runner_type`, built with whatever else the caller
    names. Installed in place of the guard the imported autouse fixture put
    there, which restores the original when the test ends."""
    journal = tmp_path / f"{name}.txt"
    inspector = filed_once.Drifting(target, journal, per_attempt)
    agent_runner.run_agent = inspector
    runner = runner_type(target, journal, [copied(one) for one in verdicts],
                         costs=costs, refused=refused, **runner_keywords)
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


def routed_by_an_earlier_entry(run_dir: Path) -> tuple:
    """The slugs the run follows as routed by an inspection of an entry a
    resume closed, read through the one reading of where every finding of the
    run stands — which since #704 is what every reader asks, in place of a
    walk of the earlier entries of its own."""
    return tuple(
        slug for slug, stand in story_inspection.where_findings_stand(
            run_dir, ARTIFACT).items()
        if stand.kind == story_inspection.ROUTED and stand.home is not None
        and stand.home.entry is not None)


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


def account_of(run, filed: list[list[str]]) -> dict:
    """The whole of what a run said became of its findings: each clause of the
    report that names one, with every key it names and the ground it states,
    beside the slugs the run filed. `filed` is what the filing recorder took
    from this run. Held by equality, so a finding named a second time, under
    another key or in another clause, is a difference."""
    report = reported.report_of(run)
    told = {clause: reported.named_in(report, clause)
            for clause in reported.CLAUSES}
    return {"filed": [slug for slugs in filed for slug in slugs],
            **{clause: named for clause, named in told.items() if named}}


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
    check declared on the stage that judges, each pair of its own so one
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
    (note,) = stopped.state["fix_to_start"]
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
    assert again.state["fix_to_start"] == [note]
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
        assert routed_by_an_earlier_entry(run.run_dir) == (SLUG,)
        earlier = accounting_in(earlier_entry(run))
        assert owed(earlier) == []
        assert NOT_STARTED not in earlier
        assert story_inspection.acted_on_slugs(
            earlier_entry(run), ARTIFACT, 1) == (SLUG,)
    else:
        assert routed_by_an_earlier_entry(run.run_dir) == ()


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
    assert routed_by_an_earlier_entry(resumed.run_dir) == (SLUG,)
    assert records_keying(resumed.run_dir, CARRIED_LOCATION) == []
    assert records_keying(earlier_entry(resumed), CARRIED_LOCATION) == []
    account = "\n\n".join(reported.account_body(reported.report_of(resumed)))
    assert account.count(SLUG) == 1, account
    assert fixed.named(resumed, "repaired") == {SLUG: ""}
    assert fixed.named(resumed, "backlog") == {}
    assert fixed.filed_once(filings, SLUG) == 0


# --------------------------------------------------------------------------
# A pass several stages make fixes on
# --------------------------------------------------------------------------

#: The second routed finding of the runs below, and a repair of it in the
#: route this module adds, so the stage after the first makes it.
SECOND_FOUND = fixed.OTHER_FOUND
SECOND_SLUG = SECOND_FOUND["slug"]
REPAIRED_LATER = {**repair_of(SECOND_FOUND), "category": LATER_CATEGORY}

#: Passes the workflow's first stage and the stage after it each make a fix
#: on: the first routed finding's repair beside the second finding's, which is
#: a code fix or a wording fix. The second is the same finding made at the same
#: stage, so the two differ only in the kind of fix it is carried as.
SPANNING_PASSES = {
    "as a code fix": verdict(repair=[repair_of(FOUND), REPAIRED_LATER]),
    "as a wording fix": verdict(repair=[repair_of(FOUND)],
                                correct=[fixed.correction_of(SECOND_FOUND)]),
}
assert inspected.CORRECTION_ENTRY == VALIDATING

#: Only the first stage reports spending, so its turn on the pass brings the
#: run to the ceiling and the stage after it is refused.
SPANNING_COSTS = {WRITING: SPENT}
BETWEEN_THE_STAGES = 2 * SPENT


def stopped_between_its_stages(tmp_path: Path, name: str, routing: dict, *,
                               findings: list[dict]):
    """A stretch whose one verdict routes a pass two stages make fixes on,
    and whose ceiling refuses the second of them: the first stage made its
    part and the second never ran. Answers the target, the harness and the
    stopped run."""
    target, harness = fresh(tmp_path, name, ceiling=BETWEEN_THE_STAGES,
                            routes=LATER_ROUTES)
    stopped = drive(target, harness, tmp_path, per_attempt=[findings],
                    verdicts=[routing], costs=SPANNING_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.runner.calls == [*inspected.STAGE_NAMES, WRITING]
    assert stopped.state["current_stage"] == VALIDATING
    return target, harness, stopped


def resumed_from(target: Path, harness: Path, tmp_path: Path, stopped,
                 name: str, *, past: int):
    """The stop above resumed where it stopped, or `past` stages after it,
    into a stretch whose inspection routes nothing and whose verdict passes."""
    stopped_at = stopped.state["current_stage"]
    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name=f"{name}-resumed",
                    start_stage=stage_after(stopped_at, past) if past else None)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 1
    if past:
        assert stopped_at not in resumed.runner.calls
    else:
        assert resumed.runner.calls[0] == stopped_at
    return resumed


#: Where a resume of a pass stopped before its second stage enters: at that
#: stage, or past it.
SPANNING_RESUMES = {"at the second stage": 0, "past the second stage": 1}


@pytest.mark.parametrize("where", sorted(SPANNING_RESUMES))
@pytest.mark.parametrize("carried", sorted(SPANNING_PASSES))
def test_a_fix_is_started_by_the_stage_that_makes_it_and_by_no_earlier_one(
        tmp_path, filings, carried, where):
    """The pass's first stage runs and makes its own fix, and the ceiling
    refuses the stage that makes the second finding's. The accounting then
    owes the second alone: the first stage's start recorded its own fix and
    not one a later stage still had to make.

    Resumed past the second stage, no stage ever makes that fix, so the
    second finding is filed once with the not-started ground and is not named
    as repaired. Resumed at that stage — the control, differing in where the
    resume enters — the stage passes the ceiling, its fix is started, and the
    finding is named among the findings repaired and filed nowhere. The first
    finding is named as repaired either way."""
    name = f"{carried}-{where}".replace(" ", "-")
    target, harness, stopped = stopped_between_its_stages(
        tmp_path, name, SPANNING_PASSES[carried],
        findings=[FOUND, SECOND_FOUND])
    assert owed(inspected.accounting(stopped)) == [SECOND_SLUG]

    past = SPANNING_RESUMES[where]
    resumed = resumed_from(target, harness, tmp_path, stopped, name, past=past)
    earlier = accounting_in(earlier_entry(resumed))
    assert fixed.filed_once(filings, SLUG) == 0
    if past:
        assert owed(earlier) == [SECOND_SLUG]
        assert fixed.filed_once(filings, SECOND_SLUG) == 1
        assert fixed.named(resumed, "backlog") == {
            SECOND_SLUG: NOT_STARTED_GROUND}
        assert fixed.named(resumed, "repaired") == {SLUG: ""}
    else:
        assert owed(earlier) == []
        assert fixed.filed_once(filings, SECOND_SLUG) == 0
        assert fixed.named(resumed, "backlog") == {}
        assert fixed.named(resumed, "repaired") == {SLUG: "", SECOND_SLUG: ""}


# --------------------------------------------------------------------------
# A fix with several parts is made only once every part of it is started
# --------------------------------------------------------------------------

#: The first routed finding's fix in two parts, each in a file of its own. The
#: workflow's first stage makes the repair, and the stage after it makes the
#: rest, which is a second repair or a wording fix.
BESIDE_A_WORDING_FIX = verdict(repair=[repair_of(FOUND)],
                               correct=[fixed.correction_of(FOUND)])
SHARED_FIXES = {
    "two code fixes": verdict(repair=[
        repair_of(FOUND),
        {**repair_of(FOUND), "path": inspected.CHANGED_TEST,
         "category": LATER_CATEGORY}]),
    "a code fix beside a wording fix": BESIDE_A_WORDING_FIX,
}


def accounted_as_never_started(run, filings, key: str) -> None:
    """The run filed the finding once, with the ground saying the fix was
    never started, and names nothing as repaired."""
    assert fixed.filed_once(filings, key) == 1
    assert fixed.named(run, "backlog") == {key: NOT_STARTED_GROUND}
    assert fixed.named(run, "repaired") == {}


def accounted_as_repaired(run, filings, key: str) -> None:
    """The run names the finding as repaired and filed nothing for it."""
    assert fixed.filed_once(filings, key) == 0
    assert fixed.named(run, "backlog") == {}
    assert fixed.named(run, "repaired") == {key: ""}


@pytest.mark.parametrize("where", sorted(SPANNING_RESUMES))
@pytest.mark.parametrize("shared", sorted(SHARED_FIXES))
def test_a_fix_two_stages_share_is_started_once_the_last_of_them_is(
        tmp_path, filings, shared, where):
    """After the first stage's turn the accounting still owes the finding,
    because half a fix is not the fix. Resumed past the second stage it is
    filed once as never started; resumed at that stage — the control — it is
    named as repaired and filed nowhere."""
    target, harness, stopped = stopped_between_its_stages(
        tmp_path, "shared", SHARED_FIXES[shared], findings=[FOUND])
    assert owed(inspected.accounting(stopped)) == [SLUG]

    past = SPANNING_RESUMES[where]
    resumed = resumed_from(target, harness, tmp_path, stopped, "shared",
                           past=past)
    if past:
        accounted_as_never_started(resumed, filings, SLUG)
    else:
        accounted_as_repaired(resumed, filings, SLUG)


def stopped_before_its_first_stage(tmp_path: Path, name: str, routing: dict,
                                   *, entering: str = WRITING,
                                   findings=(FOUND,), key: str = SLUG):
    """A stretch whose inspection routes the one finding, whose verdict routes
    a pass entering `entering`, the workflow's first stage unless a case says
    otherwise, and whose ceiling refuses that stage: the fix was asked for and
    no part of it started. `findings` is what the inspection routes and `key`
    the key of the finding the pass is for, for a case whose finding is the
    checking stage's own. Answers the target, the harness and the stopped
    run."""
    target, harness = fresh(tmp_path, name,
                            ceiling=CEILINGS["stopped by the ceiling"],
                            routes=LATER_ROUTES)
    stopped = drive(target, harness, tmp_path, per_attempt=[findings],
                    verdicts=[routing], costs=PASS_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.runner.calls == list(inspected.STAGE_NAMES)
    assert stopped.state["current_stage"] == entering
    assert owed(inspected.accounting(stopped)) == [key]
    return target, harness, stopped


#: Where a run whose pass never ran its first stage goes on: at that stage, or
#: past it.
GOING_ON = {"at the first stage": 0, "past the first stage": 1}


@pytest.mark.parametrize("where", sorted(GOING_ON))
@pytest.mark.parametrize("shared", sorted(SHARED_FIXES))
def test_a_shared_fix_whose_first_stage_the_resume_entered_past_is_never_started(
        tmp_path, filings, shared, where):
    """The pass is stopped before the first of the two stages that share the
    fix. Resumed past that stage, the second makes its part and the first
    never runs, so the finding stays owed in the entry that asked for it, is
    filed once as never started and is not named as repaired. Resumed at the
    first stage — the control, differing in where the resume enters — both
    parts are made, and the finding is named as repaired and filed
    nowhere."""
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "shared", SHARED_FIXES[shared])
    past = GOING_ON[where]
    resumed = resumed_from(target, harness, tmp_path, stopped, "shared",
                           past=past)
    assert resumed.runner.calls == list(inspected.STAGE_NAMES[past:])
    earlier = accounting_in(earlier_entry(resumed))
    if past:
        assert owed(earlier) == [SLUG]
        accounted_as_never_started(resumed, filings, SLUG)
    else:
        assert owed(earlier) == []
        accounted_as_repaired(resumed, filings, SLUG)


#: Where a second resume enters after the first entered past the pass's first
#: stage and stopped: at that stage, or where the first resume stopped.
SECOND_RESUMES = {"at the stage passed over": WRITING,
                  "where it stopped": None}


@pytest.mark.parametrize("where", sorted(SECOND_RESUMES))
def test_a_part_one_resume_passed_over_is_started_by_a_later_one_that_runs_its_stage(
        tmp_path, filings, where):
    """The first resume enters past the first of the two stages and is stopped
    by the ceiling once the second has made its part. No verification has
    judged the pass, so it carries again. A second resume at the first stage
    makes the part passed over, so every part is made and the finding is named
    as repaired. A second resume where the first one stopped — the control —
    never runs that stage, and the finding is filed once as never started."""
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "twice", SHARED_FIXES["two code fixes"])
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED once")
    again = drive(target, harness, tmp_path, per_attempt=[[]], verdicts=[],
                  costs={VALIDATING: SPENT}, name="once",
                  start_stage=VALIDATING)
    assert again.code == 2
    assert again.state["stopped_on_cost"] is True
    assert again.runner.calls == [VALIDATING]
    assert again.state["current_stage"] == JUDGING
    assert owed(accounting_in(earlier_entry(again))) == [SLUG]

    filed_once.ready_to_resume(again, "MARKER-RESUMED twice")
    entered = SECOND_RESUMES[where]
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name="again", start_stage=entered)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 2
    if entered is None:
        assert resumed.runner.calls == [JUDGING]
        accounted_as_never_started(resumed, filings, SLUG)
    else:
        assert resumed.runner.calls == list(inspected.STAGE_NAMES)
        accounted_as_repaired(resumed, filings, SLUG)


def test_a_fix_never_started_and_asked_for_again_after_the_resume_is_not_filed(
        tmp_path, filings):
    """The resume enters past the pass's stage, so the pass carries and the
    earlier entry goes on owing the fix. The resumed entry's verification asks
    for it again by the finding's slug, and the pass that routes makes it. The
    finding is followed in the accounting of the entry that routed it, so the
    start is recorded there: that record then owes nothing and reads as the
    fix made. The report names the finding once, by its slug, among the
    repaired.

    `test_a_run_resumed_past_the_stage_of_the_pass_the_ceiling_stopped_files_it_as_never_started`
    is the control: the same stop and the same resume, whose verification
    asks for nothing, leave that record owing the fix and file the finding."""
    asking = verdict(repair=[repair_of(FOUND)])
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "asked-again", asking)
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED asked-again")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[asking, PASS], name="asked-again-resumed",
                    start_stage=VALIDATING)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.runner.calls == [VALIDATING, JUDGING, *inspected.STAGE_NAMES]
    earlier = earlier_entry(resumed)
    assert owed(accounting_in(earlier)) == []
    assert story_inspection.acted_on_slugs(earlier, ARTIFACT, 1) == (SLUG,)
    accounted_as_repaired(resumed, filings, SLUG)


# --------------------------------------------------------------------------
# A run that paused at the stage its pass entered
# --------------------------------------------------------------------------

#: What a pass entering the workflow's first stage carries: the verdict that
#: asks for it, what the inspection routed, and the key the finding is
#: accounted under. Each is one finding's fix, so the runs differ in how many
#: stages share it and in which reader raised it.
PAUSED_PASSES = {
    "one stage's fix": (verdict(repair=[repair_of(FOUND)]), [FOUND], SLUG),
    "a fix of the checking stage's own finding": (
        verdict(repair=[OWN]), [], OWN_SLUG),
    **{shared: (routing, [FOUND], SLUG)
       for shared, routing in SHARED_FIXES.items()},
}


def paused_at_the_first_stage(tmp_path: Path, routing: dict, *,
                              findings: list[dict]):
    """A stretch whose one verdict sends the run back to the workflow's first
    stage, where the stage's agent cannot log in, so the run pauses with that
    stage let through by the ceiling check and never run. Answers the target,
    the harness and the paused run."""
    target, harness = fresh(tmp_path, "paused", routes=LATER_ROUTES)
    paused = drive(target, harness, tmp_path, per_attempt=[findings],
                   verdicts=[routing], name="paused",
                   refused={len(inspected.STAGE_NAMES): logged_out()})
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused.state["status"] == "paused"
    assert paused.state["current_stage"] == WRITING
    assert paused.runner.calls == [*inspected.STAGE_NAMES, WRITING]
    return target, harness, paused


def continued_from(target: Path, harness: Path, tmp_path: Path, *, past: int,
                   per_attempt=()):
    """The paused run continued at the stage it paused at, or `past` stages
    after it with --stage, to a verdict asking for nothing. It opens no new
    entry."""
    continued = drive(target, harness, tmp_path, per_attempt=per_attempt,
                      verdicts=[PASS], name="continued",
                      start_stage=stage_after(WRITING, past) if past else None)
    assert continued.code == 0
    assert continued.state["status"] == "completed"
    assert continued.state["resume_count"] == 0
    assert continued.runner.calls == list(inspected.STAGE_NAMES[past:])
    return continued


@pytest.mark.parametrize("where", sorted(GOING_ON))
@pytest.mark.parametrize("carried", sorted(PAUSED_PASSES))
def test_a_fix_whose_stage_a_paused_run_continued_past_is_never_started(
        tmp_path, filings, carried, where):
    """The pass's stage passes the ceiling check and its agent is then refused,
    so it made nothing, and the accounting owes the fix as it did before.
    Continued past that stage, nobody makes that part of the fix: the finding
    is filed once as never started and is not named as repaired, whether the
    stage after it makes a part of its own or not. Continued at that stage —
    the control, differing in where the run goes on — the fix is made, and the
    finding is named as repaired and filed nowhere."""
    routing, findings, key = PAUSED_PASSES[carried]
    target, harness, paused = paused_at_the_first_stage(
        tmp_path, routing, findings=findings)
    assert owed(inspected.accounting(paused)) == [key]

    past = GOING_ON[where]
    continued = continued_from(target, harness, tmp_path, past=past)
    if past:
        assert owed(inspected.accounting(continued)) == [key]
        accounted_as_never_started(continued, filings, key)
    else:
        assert owed(inspected.accounting(continued)) == []
        accounted_as_repaired(continued, filings, key)


@pytest.mark.parametrize("where", sorted(GOING_ON))
def test_a_pause_at_a_retrys_stage_leaves_its_fix_started(
        tmp_path, filings, where):
    """A retry's fix is not put back by the pause that puts a pass's back, in
    the case above, which is the control. The verification the retried attempt
    runs to must answer every entry of the guidance that directed it, whichever
    stage the run was continued at, and the attempt's findings are accounted
    afresh. So the finding is accounted for exactly once on either path, and is
    not filed as never started by the attempt it was found on."""
    target, harness, paused = paused_at_the_first_stage(
        tmp_path, inspected.failing_naming(FOUND), findings=[FOUND])
    assert paused.state["retry_count"] == 1
    assert owed(inspected.accounting(paused)) == []

    continued = continued_from(target, harness, tmp_path, per_attempt=[[]],
                               past=GOING_ON[where])
    assert owed(inspected.accounting(continued)) == []
    assert fixed.filed_once(filings, SLUG) == 0
    assert named_anywhere(continued).count(SLUG) == 1


# --------------------------------------------------------------------------
# A part postponed to the verification the pass returns to
# --------------------------------------------------------------------------


def stopped_after_the_wording_fix(tmp_path: Path, monkeypatch, *, red: bool):
    """A stretch whose one verdict asks for a repair and a wording fix of the
    same finding, stopped by the ceiling once the stage that makes the wording
    fix has run. `red` is whether the fresh-clone run the verdict was given
    failed: over a red one the wording fix goes back alone and the repair
    waits, and over a passing one both go back. Answers the target, the harness
    and the stopped run."""
    if red:
        reported.failing_the_check_on(monkeypatch, 1)
    target, harness = fresh(tmp_path, "postponed", ceiling=2 * SPENT,
                            clean_clone=True)
    stopped = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                    verdicts=[BESIDE_A_WORDING_FIX], costs={VALIDATING: SPENT},
                    name="postponed")
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.state["current_stage"] == JUDGING
    assert stopped.runner.calls == [
        *inspected.STAGE_NAMES, *([] if red else [WRITING]), VALIDATING]
    return target, harness, stopped


@pytest.mark.parametrize("red", [True, False], ids=["postponed", "carried"])
def test_a_finding_with_a_part_postponed_is_not_started_by_its_wording_fix(
        tmp_path, filings, monkeypatch, red):
    """The stage that makes the wording fix has run, and the repair of the
    same finding is still waiting, so the accounting goes on owing the
    finding. Resumed before the stage the pass entered at, the pass ends and
    nothing puts the repair to a verification again: the finding is filed once
    as never started rather than named as repaired for the half that was made.

    The control is the same verdict over a passing fresh-clone run, where the
    repair goes back in the pass with the wording fix. Nothing is left owing at
    the same stop, and the same resume names the finding as repaired."""
    target, harness, stopped = stopped_after_the_wording_fix(
        tmp_path, monkeypatch, red=red)
    assert owed(inspected.accounting(stopped)) == ([SLUG] if red else [])

    filed_once.ready_to_resume(stopped, "MARKER-RESUMED postponed")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[PASS], name="postponed-resumed",
                    start_stage=WRITING)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert [one["carries"] for one in resumed.state["pass_carry"]] == (
        [False] if red else [True, True])
    if red:
        accounted_as_never_started(resumed, filings, SLUG)
    else:
        accounted_as_repaired(resumed, filings, SLUG)


#: The accounts the cases below expect of a run, each the whole of one: every
#: finding named once as repaired, one filed on the ground it was left on, one
#: dropped with the words that judged it not worth filing, and one filed
#: because the allowance for the pass it needed was spent.
def made(*keys: str) -> dict:
    return {"filed": [], "repaired": {key: "" for key in keys}}


def filed_on(key: str, ground: str) -> dict:
    return {"filed": [key], "backlog": {key: ground}}


def dropped_with(key: str, words: str) -> dict:
    return {"filed": [], "discarded": {key: words}}


def abandoned_on(key: str, ground: str) -> dict:
    return {"filed": [key], "abandoned": {key: ground}}


REPAIRED_ONCE = made(SLUG)
FILED_ON_THE_DECLINE = filed_on(SLUG, DECLINE_REASON)
DROPPED_ON_THE_DECLINE = dropped_with(SLUG, DROP_WORDS)

#: What the report states for a finding left with no reason given.
NO_REASON = "the verdict recorded no ground"

#: What the verifications after the postponing one say of the postponed
#: repair: the verdicts, how often the first of them is sent back for leaving
#: it unanswered, and the account the run gives in the end.
POSTPONED_ANSWERS = {
    "declined by its slug": (
        [declining(reason=DECLINE_REASON)], 0, FILED_ON_THE_DECLINE),
    "judged not worth filing": (
        [declining(reason=DECLINE_REASON, dropped=DROP_WORDS)], 0,
        DROPPED_ON_THE_DECLINE),
    "left unanswered": (
        [PASS, PASS], 1, {"filed": [SLUG], "backlog": {SLUG: NO_REASON}}),
    "asked for again": (
        [verdict(repair=[repair_of(FOUND)]), PASS], 0, REPAIRED_ONCE),
}


@pytest.mark.parametrize("answer", sorted(POSTPONED_ANSWERS))
def test_a_postponed_repair_a_resume_carried_is_answered_by_the_slug_it_was_routed_under(
        tmp_path, filings, monkeypatch, answer):
    """The pass carries into the resumed entry, whose verification owes an
    answer to a repair of a finding only the earlier entry's inspection routed.
    Declined by that finding's slug, it is answered: the verification is not
    sent back, and the finding is filed once with that decline's reason, or
    filed nowhere and named among the discarded where the decline judges it not
    worth filing. Left unanswered — the control for the send-back — the
    verification is sent back once and the finding is then filed once, with no
    reason given. Asked for again, it is made and filed nowhere, which is the
    control for the filing.

    Each is run beside the same verdicts in a run that was never stopped, whose
    send-backs and whose whole account are the same."""
    verdicts, sent_back, expected = POSTPONED_ANSWERS[answer]
    target, harness, stopped = stopped_after_the_wording_fix(
        tmp_path, monkeypatch, red=True)
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED answered")
    before = len(filings)
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=verdicts, name="answered")
    assert resumed.runner.calls[0] == JUDGING
    (decision,) = resumed.state["pass_carry"]
    assert decision["carries"] is True
    told = {"resumed": account_of(resumed, filings[before:])}

    reported.failing_the_check_on(monkeypatch, 1)
    before = len(filings)
    straight = drive(*fresh(tmp_path, "straight", clean_clone=True), tmp_path,
                     per_attempt=[[FOUND]], name="straight",
                     verdicts=[BESIDE_A_WORDING_FIX, *verdicts])
    told["never stopped"] = account_of(straight, filings[before:])

    for run in (resumed, straight):
        assert run.code == 0
        assert run.state["status"] == "completed"
        assert [one["failure"] for one in fixed.self_routes(run)] == \
            [fixed.UNANSWERED] * sent_back
    assert told == {"resumed": expected, "never stopped": expected}


# --------------------------------------------------------------------------
# What a resumed entry decides of a finding an earlier entry routed
# --------------------------------------------------------------------------


def account_either_way(tmp_path: Path, filings, verdicts: list[dict], *,
                       findings=(FOUND,), allowance: int = fixed.PASSES,
                       stops_after: int = 1, read_again=(), makes=()):
    """The account one set of verdicts leads to whether or not the run is
    stopped in between, as the run a resume carried and that account.

    `stops_after` is how many of the verdicts come before the stop, and the
    last of those routes a pass. In one run the ceiling refuses the stage that
    pass enters, and the rest of the verdicts are a resumed entry's, entered
    at that stage with the pass carried. The other run takes the same verdicts
    without stopping. Each run's inspection routes `findings` on the first
    attempt, and nothing on the attempt a failed verdict opens. The resumed
    entry's first attempt is inspected too, and routes `read_again`. The two
    accounts are asserted to be one, so each case states only what that
    account is.

    `allowance` is the repair passes a run may take. `makes`, where given, is
    what each turn of the writing stage after the story's own leaves in the
    changed file, in a target whose base already held that file and whose
    story added lines to it. Every verdict but the last must then send the run
    back through that stage."""
    until, after = verdicts[:stops_after], verdicts[stops_after:]

    def built(name: str, **budgets):
        target, harness = fresh(tmp_path, name, repairs=allowance, **budgets)
        if makes:
            own_code.write(target, inspected.CHANGED_FILE, own_code.OLDER_TEXT)
            conftest.commit_setup(target, own_code.OLDER_CODE_SUBJECT)
        return target, harness

    def writing(left, **entry) -> dict:
        return ({"runner_type": OverOlderCode, "repairs": list(left), **entry}
                if makes else {})

    def inspecting(first, taken: list[dict]) -> list[list]:
        return [list(first),
                *([] for one in taken if one["status"] == "failed")]

    target, harness = built("carried", ceiling=stops_after * SPENT)
    stopped = drive(target, harness, tmp_path, verdicts=until,
                    per_attempt=inspecting(findings, until), costs=PASS_COSTS,
                    name="stopped", **writing(makes[:stops_after - 1]))
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert stopped.runner.calls.count(JUDGING) == stops_after
    assert stopped.runner.calls[-1] == JUDGING
    entered = stopped.state["current_stage"]
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED carried")
    before = len(filings)
    carried = drive(target, harness, tmp_path, verdicts=after,
                    per_attempt=inspecting(read_again, after), name="carried",
                    **writing(makes[stops_after - 1:], resumed=True))
    assert carried.state["resume_count"] == 1
    assert carried.runner.calls[0] == entered
    assert any(one["carries"] for one in carried.state["pass_carry"])
    account = account_of(carried, filings[before:])

    before = len(filings)
    straight = drive(*built("straight"), tmp_path, verdicts=verdicts,
                     per_attempt=inspecting(findings, verdicts),
                     name="straight", **writing(makes))
    for run in (carried, straight):
        assert run.code == 0
        assert run.state["status"] == "completed"
    assert account == account_of(straight, filings[before:])
    return carried, account


def spent_ground(directory: Path, kept_under: str) -> str:
    """The ground one record gives for the one finding it leaves on a spent
    allowance. `kept_under` is the record's list of what it leaves of the
    reader that raised the finding."""
    (left,) = accounting_in(directory)[kept_under]
    assert left["abandoned"] is True
    return left["abandoned_because"]


#: A verdict asking for the fix of each reader's finding: the one an
#: inspection routed, and the checking stage's own.
ASKING = verdict(repair=[repair_of(FOUND)])
ASKING_OWN = verdict(repair=[OWN])

#: The verdicts of a stretch whose first attempt was retried without naming
#: the finding its inspection routed, and whose second attempt's checking
#: stage raised that defect again itself, under the same slug.
RETRIED_THEN_ASKED = [inspected.failing_into(inspected.RETRY_CATEGORY),
                      ASKING_OWN]


#: The one finding its inspection routed, carried by the pass as each kind of
#: fix.
CARRIED_AS = {
    "as a code fix": verdict(repair=[repair_of(FOUND)]),
    "as a wording fix": verdict(correct=[fixed.correction_of(FOUND)]),
}

#: The returning verification's decline of it by name, and the account each
#: leads to.
DECLINED_BY_NAME = {
    "declined": (declining(reason=DECLINE_REASON), FILED_ON_THE_DECLINE),
    "judged not worth filing": (
        declining(reason=DECLINE_REASON, dropped=DROP_WORDS),
        DROPPED_ON_THE_DECLINE),
}


@pytest.mark.parametrize("answer", sorted(DECLINED_BY_NAME))
@pytest.mark.parametrize("carried_as", sorted(CARRIED_AS))
def test_a_decline_after_a_resume_is_recorded_where_the_finding_was_routed(
        tmp_path, filings, carried_as, answer):
    """The stopped entry's inspection routed the finding, the resumed entry
    makes its fix on the carried pass, and that entry's verification declines
    it by name. The finding is filed once with the decline's reason, or, judged
    not worth filing, filed nowhere and named among the discarded. It is named
    in no other clause, so not as repaired, exactly as in a run never stopped.

    The decline is kept in the record of the entry that routed the finding,
    which is the one holding the words a brief is filed from, and the event
    saying so names that entry and the later verification.

    `test_a_run_resumed_after_the_ceiling_stopped_its_pass_names_the_finding_once`
    is the control: the same carried fix, left unnamed, is named as
    repaired."""
    answering, expected = DECLINED_BY_NAME[answer]
    carried, account = account_either_way(
        tmp_path, filings, [CARRIED_AS[carried_as], answering])
    assert account == expected

    earlier = accounting_in(earlier_entry(carried))
    assert earlier["acted_on_slugs"] == []
    assert earlier["remainder_slugs"] == [SLUG]
    (move,) = fixed.later_moves(carried)
    assert f"{STORY_ID} in entry 0 of the run" in move
    assert SLUG in move and "moved from acted on to left" in move
    assert story_inspection.LATER_IN_THE_RUN in move


#: A finding whose carried repair rests on a decision, by the reader that
#: raised it: the repair, what the inspection routes, and the key the finding
#: is accounted under.
DECIDED_REPAIRS = {
    "the inspection's": (repair_of(FOUND, fixed.CHOSEN), [FOUND], SLUG),
    "the checking stage's own": (DECIDED_OWN, [], OWN_SLUG),
}


@pytest.mark.parametrize("reader", sorted(DECIDED_REPAIRS))
def test_a_decision_rejected_after_a_resume_leaves_its_finding_on_the_rejection(
        tmp_path, filings, reader):
    """The carried repair rests on a decision the resumed entry's verification
    rejects. Whichever reader raised the finding, it is filed once with the
    rejection as its ground and named in no other clause. The case below whose
    rejecting verdict repairs the finding under a corrected decision is the
    control, where the same readers name it as repaired."""
    repair, findings, key = DECIDED_REPAIRS[reader]
    _, account = account_either_way(
        tmp_path, filings,
        [verdict(repair=[repair]), verdict(reject={key: fixed.REJECTION_REASON})],
        findings=findings)
    ground = story_coordinator.decision_rejection_reason(
        repair, fixed.REJECTION_REASON)
    assert account == filed_on(key, ground)


#: A repair of each reader's finding resting on the story's own code. The
#: checking stage's own is its other finding moved onto the file the story
#: changed, because such a decision stands only on lines the story added.
ASKING_ON_THE_STORYS_CODE = verdict(repair=[repair_of(FOUND, own_code.MARKED)])
ASKING_OWN_ON_THE_STORYS_CODE = verdict(repair=[{
    **OWN, "path": inspected.CHANGED_FILE,
    "location": f"{inspected.CHANGED_FILE} - the helper ({OWN_SLUG})",
    fixed.DECISION: own_code.MARKED}])

#: The finding whose repair the harness puts back in the resumed entry, by who
#: raised it and when its repair was asked for: the verdicts up to the one
#: asking for that repair, how many of them come before the stop, what the
#: inspection routes, and the key the finding is accounted under.
PUT_BACK = {
    "the inspection's": ([ASKING_ON_THE_STORYS_CODE], 1, [FOUND], SLUG),
    "the inspection's, asked for again after the resume": (
        [ASKING, ASKING_ON_THE_STORYS_CODE], 1, [FOUND], SLUG),
    "the checking stage's own": (
        [ASKING_OWN_ON_THE_STORYS_CODE], 1, [], OWN_SLUG),
    "the checking stage's own, under a slug a retried attempt routed": (
        [RETRIED_THEN_ASKED[0], ASKING_OWN_ON_THE_STORYS_CODE], 2,
        [ROUTED_UNDER_OWN_SLUG], OWN_SLUG),
}


@pytest.mark.parametrize("dropped", ["", DROP_WORDS],
                         ids=["left unnamed", "judged not worth filing"])
@pytest.mark.parametrize("finding", sorted(PUT_BACK))
def test_a_repair_put_back_after_a_resume_leaves_its_finding_on_that_ground(
        tmp_path, filings, finding, dropped):
    """The repair touches a line older than the story, so the harness puts the
    file back in the resumed entry and refuses the decision. Whichever reader
    raised the finding, and whichever entry's verdict asked for the repair, a
    verification that says nothing about it leaves it on the refusal: filed
    once with the refusal as its ground and named in no other clause.

    Judged not worth filing by that verification, it is filed nowhere and named
    among the discarded, so the verdict's own words outrank the put-back's. That
    is also the control for the filing."""
    asked, stops_after, findings, key = PUT_BACK[finding]
    answering = (declining(reason=DECLINE_REASON, dropped=dropped, slug=key)
                 if dropped else PASS)
    # Every turn before that repair leaves the story's own text as it was.
    makes = [*[own_code.STORY_TEXT] * (len(asked) - 1),
             own_code.ON_AN_OLDER_LINE]
    carried, account = account_either_way(
        tmp_path, filings, [*asked, answering], findings=findings,
        stops_after=stops_after, makes=makes)
    (refusal,) = inspected.events_of_kind(carried, decided.DECISION_REFUSED)
    assert account == (dropped_with(key, dropped) if dropped
                       else filed_on(key, refusal["message"]))


#: The resumed entry's verdicts where the first of them asks for the carried
#: finding's fix again, after the verdict that first asked for it: all the
#: verdicts, and the account.
ASKED_AGAIN = {
    "and made": ([ASKING, ASKING, PASS], REPAIRED_ONCE),
    "and made, then declined": (
        [ASKING, ASKING, declining(reason=DECLINE_REASON)],
        FILED_ON_THE_DECLINE),
    "under a corrected decision": (
        [verdict(repair=[repair_of(FOUND, fixed.CHOSEN)]),
         fixed.rejected_and(repair_of(FOUND, fixed.CORRECTED)), PASS],
        REPAIRED_ONCE),
    "by a failed verdict whose retry makes it": (
        [ASKING, inspected.failing_naming(FOUND), PASS], REPAIRED_ONCE),
}


@pytest.mark.parametrize("asked", sorted(ASKED_AGAIN))
def test_a_carried_fix_asked_for_again_is_followed_by_the_slug_it_was_routed_under(
        tmp_path, filings, asked):
    """The resumed entry's verification asks again for the fix the carried pass
    made, by a pass, under a corrected decision or by a retry. Made, the
    finding is named once as repaired and filed nowhere. Declined by name by
    the verification after that, it is filed once with that decline's reason,
    which is the control for the filing. No clause names it by its location as
    well, which is what a reading that took it for one of the checking stage's
    own would add."""
    verdicts, expected = ASKED_AGAIN[asked]
    carried, account = account_either_way(tmp_path, filings, verdicts)
    assert account == expected
    assert owed(accounting_in(earlier_entry(carried))) == []


def test_a_carried_fix_asked_for_again_with_no_pass_left_is_left_on_the_spent_allowance(
        tmp_path, filings):
    """The carried pass spent the only repair pass the run may take, and the
    resumed entry's verification asks for the fix again. The finding is filed
    once and named in the clause for a spent allowance alone, so nothing says
    it cannot be filed for want of a classification, which an inspection's
    finding never has. The case above with a pass left is the control, where
    the same verdict is followed by the fix."""
    carried, account = account_either_way(
        tmp_path, filings, [ASKING, ASKING], allowance=1)
    assert account == abandoned_on(
        SLUG, spent_ground(earlier_entry(carried), "declined"))


def held_back_by_a_red_run(tmp_path: Path, monkeypatch):
    """A stretch whose one verdict asks for the routed finding's repair over a
    red fresh-clone run, so no pass goes back for it and the run is refused at
    its end. Answers the target, the harness, the stopped run and the stage a
    resume names, which is none."""
    reported.failing_the_check_on(monkeypatch, 1)
    target, harness = fresh(tmp_path, "unbrought", clean_clone=True)
    stopped = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                    verdicts=[ASKING], name="unbrought")
    assert stopped.code == 2
    assert stopped.state["unshadowed_suite_failure"]
    assert stopped.state["repair_pass_count"] == 0
    assert owed(inspected.accounting(stopped)) == [SLUG]
    return target, harness, stopped, None


def ended_by_the_resume(tmp_path: Path, _monkeypatch):
    """A stretch stopped before the stage that makes its pass's wording fix of
    the routed finding, and resumed before that stage, so the pass ends there.
    Answers what the function above answers."""
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "unbrought", verdict(correct=[fixed.correction_of(FOUND)]),
        entering=VALIDATING)
    return target, harness, stopped, WRITING


#: Why no pass brings the routed finding into the resumed entry.
NOT_BROUGHT = {"a red run held its repair back": held_back_by_a_red_run,
               "its pass ended at the resume": ended_by_the_resume}

#: What the resumed entry makes of that finding, and the account it leads to.
UNBROUGHT_ANSWERS = {
    "left alone": ([PASS], filed_on(SLUG, NOT_STARTED_GROUND)),
    "made": ([ASKING, PASS], REPAIRED_ONCE),
    "made, then declined": (
        [ASKING, declining(reason=DECLINE_REASON)], FILED_ON_THE_DECLINE),
    "made, then judged not worth filing": (
        [ASKING, declining(reason=DECLINE_REASON, dropped=DROP_WORDS)],
        DROPPED_ON_THE_DECLINE),
    "declined at once": (
        [declining(reason=DECLINE_REASON)], FILED_ON_THE_DECLINE),
    "declined at once, in an entry giving it in full": (
        [verdict(decline=[{
            "slug": SLUG, "reason": DECLINE_REASON,
            story_inspection.RAISED_FIELD: "MARKER-IN-FULL the same defect",
            story_inspection.RAISED_PATHS: [FOUND["paths"][0]]}])],
        FILED_ON_THE_DECLINE),
}

#: The pairs after which the stopped entry's own part of the fix is still
#: owed: the pass that ended at the resume asked for a wording fix, and the
#: resumed entry asks only for a repair of the same file. Since #704 those
#: are two parts of one fix, so making the repair leaves the wording fix
#: owed, and the finding is filed as never started. The red run's stopped
#: verdict asked for the repair itself, which the same answer then makes.
PART_LEFT_OWED = {("its pass ended at the resume", "made")}


@pytest.mark.parametrize("answer", sorted(UNBROUGHT_ANSWERS))
@pytest.mark.parametrize("why", sorted(NOT_BROUGHT))
def test_a_finding_no_pass_brought_into_the_resumed_entry_is_followed_by_its_slug(
        tmp_path, filings, monkeypatch, why, answer):
    """The stopped entry's inspection routed the finding and its fix was never
    started. Nothing carries the fix into the resumed entry, whose own verdict
    names the finding by its slug. It is followed in the record of the entry
    that routed it, as one a carried pass brought in is: asked for and made,
    it is named once as repaired, by its slug, and that record owes nothing —
    where the part made is the part the stopped entry asked for. Where it is
    another part of the same fix, the stopped entry's part is still owed, and
    the finding is filed once as never started. Declined by name after that,
    it is filed once with that reason, or, judged not worth filing, filed
    nowhere and named among the discarded. Declined by name at once, it is
    filed with that reason rather than as never started, and so it is where
    the declining entry gives the finding in full: the entry declines it in
    that record and raises no second finding in this one.

    Left alone — the control — that record goes on owing the fix, and the
    finding is filed once as never started."""
    target, harness, stopped, entered = NOT_BROUGHT[why](tmp_path, monkeypatch)
    verdicts, expected = UNBROUGHT_ANSWERS[answer]
    still_owed = answer == "left alone" or (why, answer) in PART_LEFT_OWED
    if (why, answer) in PART_LEFT_OWED:
        expected = filed_on(SLUG, NOT_STARTED_GROUND)
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED unbrought")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=verdicts, name="unbrought-resumed",
                    start_stage=entered)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 1
    # No pass record carries. `account_either_way` reads the same decisions
    # off runs whose pass does, and finds one there.
    assert not any(one["carries"] for one in resumed.state["pass_carry"])
    assert account_of(resumed, filings) == expected
    assert owed(accounting_in(earlier_entry(resumed))) == (
        [SLUG] if still_owed else [])


@pytest.mark.parametrize("declined", [False, True],
                         ids=["left unnamed", "declined"])
def test_a_record_it_cannot_read_is_said_only_of_a_finding_the_verdict_decided(
        tmp_path, filings, declined):
    """The stopped entry's accounting does not parse, and the resume enters
    past its pass's stage. A verdict that says nothing about the finding has
    decided nothing that record should hold, so no line says a decision could
    not be recorded. A verdict declining it by name is the control: one line
    names the finding it could not record the decision about. The finding is
    filed once either way, on the ground that what was decided of it could not
    be read."""
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "unread", ASKING)
    inspected.accounting_path(stopped).write_text("{not json", encoding="utf-8")
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED unread")
    resumed = drive(
        target, harness, tmp_path, per_attempt=[[]], name="unread-resumed",
        verdicts=[declining(reason=DECLINE_REASON) if declined else PASS],
        start_stage=VALIDATING)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    said = [line for line in resumed.messages
            if SLUG in line and "could not be amended" in line]
    assert len(said) == (1 if declined else 0)
    assert account_of(resumed, filings) == filed_on(
        SLUG, story_inspection.UNREADABLE_DECISIONS_GROUND)


@pytest.mark.parametrize("where", sorted(GOING_ON))
def test_a_carried_fix_asked_for_again_is_owed_again_where_the_run_pauses_at_its_stage(
        tmp_path, filings, where):
    """The resumed entry makes the carried fix, its verification asks for it
    again, and the stage that pass enters passes the ceiling check with its
    agent then refused. The record of the entry that routed the finding owes
    the fix once more. Continued past that stage, nobody makes it and the
    finding is filed once as never started. Continued at that stage — the
    control — it is named as repaired and filed nowhere."""
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "paused-later", ASKING)
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED paused-later")
    paused = drive(target, harness, tmp_path, per_attempt=[[]],
                   verdicts=[ASKING], name="paused-later-resumed",
                   refused={len(inspected.STAGE_NAMES): logged_out()})
    assert paused.code == story_coordinator.PAUSE_EXIT_CODE
    assert paused.runner.calls == [*inspected.STAGE_NAMES, WRITING]
    assert owed(accounting_in(earlier_entry(paused))) == [SLUG]

    past = GOING_ON[where]
    continued = drive(
        target, harness, tmp_path, per_attempt=(), verdicts=[PASS],
        name="paused-later-continued",
        start_stage=stage_after(WRITING, past) if past else None)
    assert continued.code == 0
    assert continued.state["status"] == "completed"
    assert continued.state["resume_count"] == 1
    assert continued.runner.calls == list(inspected.STAGE_NAMES[past:])
    if past:
        accounted_as_never_started(continued, filings, SLUG)
    else:
        accounted_as_repaired(continued, filings, SLUG)


# --------------------------------------------------------------------------
# A state file written when a run kept a single note
# --------------------------------------------------------------------------

#: What a state file written before a run kept one note for each stage holds
#: of the fix its pass was to start: that one note by itself, or — the
#: control — the empty value it held where no fix was waiting.
NOTED_BEFORE = {"the single note": lambda note: note,
                "no note": lambda _note: {}}


@pytest.mark.parametrize("held", sorted(NOTED_BEFORE))
def test_a_run_stopped_with_the_single_note_starts_the_fix_it_names(
        tmp_path, filings, held):
    """A run the ceiling stopped before its pass's stage, with what it left
    rewritten as the harness before story-310 wrote it: the state holds the
    note by itself rather than in a list, and the pass record does not say
    where its pass entered. Resumed, the pass carries, its stage passes the
    ceiling and the note is read, so the fix is started and the finding is
    named as repaired. The control's state notes nothing: the same stage runs
    and nothing records the start, so the finding is filed as never
    started."""
    name = held.replace(" ", "-")
    target, harness = fresh(tmp_path, name,
                            ceiling=CEILINGS["stopped by the ceiling"])
    stopped = drive(target, harness, tmp_path, per_attempt=[[FOUND]],
                    verdicts=[verdict(repair=[repair_of(FOUND)])],
                    costs=PASS_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True

    state = stopped.state
    (note,) = state["fix_to_start"]
    state["fix_to_start"] = NOTED_BEFORE[held](note)
    inspected._write(stopped.run_dir / "state.json", state)
    record_path = stopped.run_dir / story_coordinator.repair_pass_result_file(
        decided.REPAIR_ARTIFACT, 1)
    record = json.loads(record_path.read_text(encoding="utf-8"))
    del record[story_coordinator.PASS_RECORD_ENTERS_AT]
    inspected._write(record_path, record)

    resumed = resumed_from(target, harness, tmp_path, stopped, name, past=0)
    (decision,) = resumed.state["pass_carry"]
    assert decision["carries"] is True
    if held == "the single note":
        assert owed(accounting_in(earlier_entry(resumed))) == []
        assert fixed.filed_once(filings, SLUG) == 0
        assert fixed.named(resumed, "repaired") == {SLUG: ""}
    else:
        assert owed(accounting_in(earlier_entry(resumed))) == [SLUG]
        assert fixed.filed_once(filings, SLUG) == 1
        assert SLUG not in fixed.named(resumed, "repaired")


# --------------------------------------------------------------------------
# A finding of the checking stage's own a resume carried
# --------------------------------------------------------------------------

#: The checking stage's own finding carried by the pass as each kind of fix.
#: The same entry both times, so the runs differ only in the kind.
OWN_CARRIED = {
    "as a code fix": verdict(repair=[OWN]),
    "as a wording fix": verdict(correct=[OWN]),
}

#: What the resumed entry's verification makes of it.
OWN_ANSWERED = {
    "declined": declining(reason=DECLINE_REASON, slug=OWN_SLUG),
    "left unnamed": PASS,
}


@pytest.mark.parametrize("answer", sorted(OWN_ANSWERED))
@pytest.mark.parametrize("carried", sorted(OWN_CARRIED))
def test_a_finding_of_its_own_a_resume_carried_is_accounted_for_whichever_fix_it_is(
        tmp_path, filings, carried, answer):
    """The checking stage asks for a fix of a finding it raised itself, the
    ceiling stops the run before the stage that makes it, and the resumed
    entry makes it on the carried pass. Declined by name by that entry's
    verification, the finding is left with that decline's reason, filed once
    from its classification, named among those sent to the backlog and not
    among the repaired. Left unnamed — the control — it is named once, as
    repaired, and filed nowhere.

    The same two outcomes hold whether the pass carried it as a wording fix or
    as a code fix. The code fix is the control for the wording fix: it was
    accounted for this way before the wording fix was."""
    name = f"own-{carried}-{answer}".replace(" ", "-")
    target, harness = fresh(tmp_path, name,
                            ceiling=CEILINGS["stopped by the ceiling"])
    stopped = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[OWN_CARRIED[carried]], costs=PASS_COSTS, name=name)
    assert stopped.code == 2
    assert stopped.state["stopped_on_cost"] is True
    assert owed(inspected.accounting(stopped)) == [OWN_SLUG]
    stopped_at = stopped.state["current_stage"]

    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[OWN_ANSWERED[answer]], name=f"{name}-resumed")
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.runner.calls[0] == stopped_at
    assert owed(accounting_in(earlier_entry(resumed))) == []

    assert named_anywhere(resumed).count(OWN_SLUG) == 1
    if answer == "declined":
        assert fixed.filed_once(filings, OWN_SLUG) == 1
        brief = fixed.own_left_brief_in_the_queue(resumed)
        assert brief["title"] == OWN_CLASSIFICATION["title"]
        assert DECLINE_REASON in brief["body"]
        assert fixed.named(resumed, "backlog") == {OWN_SLUG: DECLINE_REASON}
        assert OWN_SLUG not in fixed.named(resumed, "repaired")
    else:
        assert fixed.filed_once(filings, OWN_SLUG) == 0
        assert fixed.named(resumed, "repaired") == {OWN_SLUG: ""}
        assert fixed.named(resumed, "backlog") == {}


def test_the_keying_reads_a_carried_entry_by_what_every_stretch_routed():
    """The coordinator's keying of the checking stage's own findings, asked
    about the repair entry the resumed stretches above meet. `routed_before` is
    the slugs the run follows — since #704 read off the one reading of where
    every finding of the run stands, rather than off a walk of the earlier
    stretches. Carried by a live pass record and read beside them, the entry
    names one and is keyed by nothing; the control, the same entry read
    without them, is keyed by its location — which is the misreading the
    absences above say did not happen.

    A verdict's own entry is read against the first argument alone, so the same
    entry from a verdict is keyed by its location where the followed slugs are
    given only as `routed_before`. A run gives every slug an inspection of it
    used in both, and the cases whose verdict names a finding no pass brought
    hold that."""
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


# --------------------------------------------------------------------------
# What a resumed entry goes on from of the checking stage's own findings
# --------------------------------------------------------------------------

#: The decided fix of the checking stage's own finding asked for, its decision
#: then rejected with the pass that undoes the change, and the ground that
#: leaves the finding on.
DECIDING_OWN = verdict(repair=[DECIDED_OWN])
UNDOING_OWN = verdict(repair=[OWN], reject={OWN_SLUG: fixed.REJECTION_REASON})
CORRECTING_OWN = verdict(repair=[
    {**OWN, fixed.DECISION: dict(fixed.CORRECTED)}])
ON_THE_REJECTION = filed_on(OWN_SLUG, story_coordinator.decision_rejection_reason(
    DECIDED_OWN, fixed.REJECTION_REASON))

#: The stopped entry's second verdict leaves that finding on a decline, beside
#: the repair of the inspection's that routes the pass the stop is in.
DECLINING_OWN = verdict(
    repair=[repair_of(FOUND)],
    decline=[{"slug": OWN_SLUG, "reason": DECLINE_REASON}])

#: What the account says of the inspection's finding where that pass is for it.
BESIDE_IT = {"repaired": {SLUG: ""}}

#: What the stopped entry made of the checking stage's own finding over its
#: two verdicts, and what the resumed entry's then say of it: all the verdicts,
#: what `account_either_way` is told beside them, and the account.
STOPPED_WITH_IT_DECIDED = {
    "rejected, then left unnamed": (
        [DECIDING_OWN, UNDOING_OWN, PASS], {"findings": ()}, ON_THE_REJECTION),
    "rejected, then asked for without a decision": (
        [DECIDING_OWN, UNDOING_OWN, ASKING_OWN, PASS], {"findings": ()},
        ON_THE_REJECTION),
    "rejected, then asked for under a corrected decision": (
        [DECIDING_OWN, UNDOING_OWN, CORRECTING_OWN, PASS], {"findings": ()},
        made(OWN_SLUG)),
    "rejected beside another finding's pass, then asked for without a "
    "decision": (
        [DECIDING_OWN, REJECTING_OWN, ASKING_OWN, PASS], {},
        {**ON_THE_REJECTION, **BESIDE_IT}),
    "rejected beside another finding's pass, then asked for without a "
    "decision on the second verification": (
        [DECIDING_OWN, REJECTING_OWN, ASKING, ASKING_OWN, PASS],
        {"allowance": fixed.PASSES + 1}, {**ON_THE_REJECTION, **BESIDE_IT}),
    "made, then declined": (
        [ASKING_OWN, ASKING, declining(reason=DECLINE_REASON, slug=OWN_SLUG)],
        {}, {**filed_on(OWN_SLUG, DECLINE_REASON), **BESIDE_IT}),
    "made, then judged not worth filing": (
        [ASKING_OWN, ASKING, declining(
            reason=DECLINE_REASON, dropped=DROP_WORDS, slug=OWN_SLUG)],
        {}, {**dropped_with(OWN_SLUG, DROP_WORDS), **BESIDE_IT}),
    "made, then left unnamed": (
        [ASKING_OWN, ASKING, PASS], {}, made(SLUG, OWN_SLUG)),
    "declined, then declined for another reason": (
        [ASKING_OWN, DECLINING_OWN,
         declining(reason=LATER_REASON, slug=OWN_SLUG)],
        {}, {**filed_on(OWN_SLUG, LATER_REASON), **BESIDE_IT}),
}


@pytest.mark.parametrize("decided_as", sorted(STOPPED_WITH_IT_DECIDED))
def test_a_resumed_entry_goes_on_from_what_the_stopped_one_decided_of_a_finding_of_its_own(
        tmp_path, filings, decided_as):
    """The stopped entry's two verdicts had already decided a finding the
    checking stage raised itself, whether or not the pass the stop is in is
    about it. The resumed entry starts from that decision, so the account is
    the one the same verdicts give in a run never stopped.

    Its decision rejected, the finding is left: it is filed once on the
    rejection where the resumed entry says nothing of it, and where it asks
    for the fix again without a decision, on its first verification or its
    second. Only a corrected decision brings it back, and that case, named once
    as repaired, is the control for the filing.

    Its fix made, it can still be declined: filed once with that reason, or,
    judged not worth filing, filed nowhere and named among the discarded. Left
    unnamed it stays repaired, which is the control for "not named as
    repaired". And left on one decline, it is filed on the words of a later
    one."""
    verdicts, told, expected = STOPPED_WITH_IT_DECIDED[decided_as]
    _, account = account_either_way(
        tmp_path, filings, verdicts, stops_after=2, **told)
    assert account == expected


#: A fix of the checking stage's own finding in a code part and a wording
#: part, as a verdict asks for both: the code part resting on a decision that
#: names no source, which is refused, or on nothing the run refuses.
BOTH_PARTS = verdict(repair=[OWN], correct=[OWN])
ONE_PART_SOURCELESS = verdict(
    repair=[{**OWN, fixed.DECISION: decided.SOURCELESS["absent"]}],
    correct=[OWN])

#: What became of the code part before the stop: the verdicts up to the one
#: asking for both parts, and what `account_either_way` is told beside them.
CODE_PARTS = {
    "goes back too": ([BOTH_PARTS], {"findings": ()}),
    "refused for naming no source": ([ONE_PART_SOURCELESS], {"findings": ()}),
    "abandoned on a spent allowance": ([ASKING, BOTH_PARTS], {"allowance": 1}),
}


@pytest.mark.parametrize("code_part", sorted(CODE_PARTS))
def test_a_finding_of_its_own_is_left_where_only_its_wording_part_went_back(
        tmp_path, filings, code_part):
    """The stopped entry's verdict asks for a code fix and a wording fix of one
    finding the checking stage raised itself, and the pass is stopped before
    it makes anything. Resumed, the wording part is made and the verification
    says nothing of the finding, which half a fix does not settle. Its code
    part refused, it is filed once with the refusal as its ground. Its code
    part abandoned, it is filed once and named in the clause for a spent
    allowance.

    With both parts in the pass — the control — the same silence leaves the
    finding named once as repaired and filed nowhere."""
    asked, told = CODE_PARTS[code_part]
    carried, account = account_either_way(
        tmp_path, filings, [*asked, PASS], stops_after=len(asked), **told)
    if code_part == "goes back too":
        assert account == made(OWN_SLUG)
    elif code_part == "refused for naming no source":
        (refusal,) = inspected.events_of_kind(carried, decided.DECISION_REFUSED)
        assert account == filed_on(OWN_SLUG, refusal["message"])
    else:
        ground = spent_ground(earlier_entry(carried), "own_left")
        assert account == {**abandoned_on(OWN_SLUG, ground), **BESIDE_IT}


def test_a_finding_one_pass_carried_as_both_kinds_is_filed_with_both_its_files(
        tmp_path, filings):
    """One verdict asks for a repair of the checking stage's own finding in one
    file and a wording fix of it in another, and one pass carries both. The
    verification it returns to declines the finding by name, and the brief
    filed for it names both files. A verdict asking for the repair alone is
    the control: its brief names that file and not the other."""
    wording = {**OWN, "path": inspected.CHANGED_TEST}
    for name, corrected in (("both", [wording]), ("one", [])):
        target, harness = fresh(tmp_path, name)
        run = drive(target, harness, tmp_path, per_attempt=[[]], name=name,
                    verdicts=[verdict(repair=[OWN], correct=corrected),
                              declining(reason=DECLINE_REASON, slug=OWN_SLUG)])
        assert run.code == 0, run.messages
        assert run.state["repair_pass_count"] == 1
        assert run.state["correction_pass_count"] == len(corrected)
        (brief,) = [one["payload"] for one in run.queue
                    if one["payload"]["slug"] == OWN_SLUG]
        assert set(brief["paths"]) == {
            one["path"] for one in (OWN, *corrected)}


#: The defect an inspection routed on an attempt the run then retried, raised
#: again by the checking stage itself under the same slug, with the retry
#: before the stop or in the resumed entry: all the verdicts, what
#: `account_either_way` is told beside them, and the account. In the second,
#: the resumed entry's own first inspection routed the slug as well.
BEFORE_THE_STOP = {"stops_after": len(RETRIED_THEN_ASKED)}
ROUTED_AGAIN_THEN_ASKED = [
    verdict(repair=[repair_of(ROUTED_UNDER_OWN_SLUG)]),
    inspected.failing_naming(ROUTED_UNDER_OWN_SLUG), ASKING_OWN]
AFTER_THE_RESUME = {"read_again": [ROUTED_UNDER_OWN_SLUG]}
OWN_DECLINED = declining(reason=DECLINE_REASON, slug=OWN_SLUG)
RAISED_AGAIN = {
    "before the stop, then declined": (
        [*RETRIED_THEN_ASKED, OWN_DECLINED], BEFORE_THE_STOP,
        filed_on(OWN_SLUG, DECLINE_REASON)),
    "before the stop, then judged not worth filing": (
        [*RETRIED_THEN_ASKED, declining(
            reason=DECLINE_REASON, dropped=DROP_WORDS, slug=OWN_SLUG)],
        BEFORE_THE_STOP, dropped_with(OWN_SLUG, DROP_WORDS)),
    "before the stop, then asked for again and declined": (
        [*RETRIED_THEN_ASKED, ASKING_OWN, OWN_DECLINED], BEFORE_THE_STOP,
        filed_on(OWN_SLUG, DECLINE_REASON)),
    "before the stop, then left unnamed": (
        [*RETRIED_THEN_ASKED, PASS], BEFORE_THE_STOP, made(OWN_SLUG)),
    "after the resume, then declined": (
        [*ROUTED_AGAIN_THEN_ASKED, OWN_DECLINED], AFTER_THE_RESUME,
        filed_on(OWN_SLUG, DECLINE_REASON)),
    "after the resume, then left unnamed": (
        [*ROUTED_AGAIN_THEN_ASKED, PASS], AFTER_THE_RESUME, made(OWN_SLUG)),
}


@pytest.mark.parametrize("raised", sorted(RAISED_AGAIN))
def test_a_finding_raised_under_a_slug_a_retried_attempt_routed_is_that_finding(
        tmp_path, filings, raised):
    """The inspection routed the defect on an attempt the run then retried, and
    read nothing on the next, where the checking stage raised it again itself
    under the slug its rule gives it. Since #704 an entry naming any slug an
    inspection of the run used is about that finding, so the checking stage's
    entry is about the routed finding, and is decided in the record of the
    inspection that routed it, as in a run never stopped: declined by name it
    is filed once with that reason, asked for again and made first or not,
    and judged not worth filing it is filed nowhere and named among the
    discarded.

    Left unnamed — the control — it is named once as repaired. The same holds
    whether the retry was the stopped entry's or the resumed one's."""
    verdicts, told, expected = RAISED_AGAIN[raised]
    _, account = account_either_way(
        tmp_path, filings, verdicts, findings=[ROUTED_UNDER_OWN_SLUG], **told)
    assert account == expected


def test_such_a_finding_asked_for_again_with_no_pass_left_is_left_on_the_spent_allowance(
        tmp_path, filings):
    """The same finding, raised again before the stop, asked for again by the
    resumed entry with the only repair pass the run may take already spent. It
    is filed once and named in the clause for a spent allowance alone, which
    the record of the inspection that routed it holds. The case above asking
    for it again with a pass left is the control, where the run makes the fix
    and the next verdict decides it."""
    carried, account = account_either_way(
        tmp_path, filings, [*RETRIED_THEN_ASKED, ASKING_OWN],
        findings=[ROUTED_UNDER_OWN_SLUG], allowance=1, **BEFORE_THE_STOP)
    assert account == abandoned_on(
        OWN_SLUG, spent_ground(earlier_entry(carried), "declined"))


#: The defect `DECLINING_OWN` leaves in the stopped entry, where that entry's
#: inspection routed it under the checking stage's slug. The resumed entry's
#: inspection routes it again, its first attempt is retried, and the checking
#: stage then raises it again itself. Here is what that entry's last verdict
#: says of it, and the account.
LEFT_BY_BOTH = {
    "declined": (
        declining(reason=LATER_REASON, slug=OWN_SLUG),
        {**filed_on(OWN_SLUG, LATER_REASON), **BESIDE_IT}),
    "judged not worth filing": (
        declining(reason=LATER_REASON, dropped=DROP_WORDS, slug=OWN_SLUG),
        {**dropped_with(OWN_SLUG, DROP_WORDS), **BESIDE_IT}),
    "left unnamed": (PASS, made(SLUG, OWN_SLUG)),
}


@pytest.mark.parametrize("answer", sorted(LEFT_BY_BOTH))
def test_a_finding_both_entries_left_is_sent_on_once_as_the_resumed_one_left_it(
        tmp_path, filings, answer):
    """The stopped entry's inspection routed the defect and its verdict
    declined it. In the resumed entry the checking stage raised it again
    itself, and that entry's last verdict left it too, so each entry's record
    holds a copy. It is sent on once, as the resumed entry left it: filed once
    with the later reason, or, judged not worth filing, filed nowhere and
    named among the discarded. The stopped entry's copy is not filed beside it
    in either, and the account is the one the same verdicts give in a run never
    stopped. The other finding, whose repair the run was stopped in the pass
    of, is named as repaired throughout.

    Left unnamed by that last verdict — the control — the defect was fixed,
    and is named once as repaired. The control for the stopped entry's copy is
    the finding left alone in
    `test_a_finding_no_pass_brought_into_the_resumed_entry_is_followed_by_its_slug`:
    with no later copy beside it, such a copy is filed."""
    answering, expected = LEFT_BY_BOTH[answer]
    carried, account = account_either_way(
        tmp_path, filings, [DECLINING_OWN, *RETRIED_THEN_ASKED, answering],
        findings=[FOUND, ROUTED_UNDER_OWN_SLUG], **AFTER_THE_RESUME)
    # The stopped entry's own copy is still there to be sent on.
    assert accounting_in(
        earlier_entry(carried))["remainder_slugs"] == [OWN_SLUG]
    assert account == expected


#: The stopped entry's verdict where it drops that defect instead of declining
#: it: judged not worth filing, beside the repair of the inspection's other
#: finding.
DROPPING_OWN = verdict(
    repair=[repair_of(FOUND)],
    decline=[{"slug": OWN_SLUG, "reason": DECLINE_REASON,
              "not_worth_filing": DROP_WORDS}])

#: What the run makes of the defect once the checking stage names it again and
#: asks for its fix: the verdicts after the one asking, what
#: `account_either_way` is told beside them, and the account — None where the
#: account names a ground the run's own record words, read off it below.
DROPPED_THEN_RAISED = {
    "declined": (
        [declining(reason=LATER_REASON, slug=OWN_SLUG)], {},
        {**filed_on(OWN_SLUG, LATER_REASON), **BESIDE_IT}),
    "judged not worth filing again": (
        [declining(reason=LATER_REASON, dropped=LATER_DROP, slug=OWN_SLUG)], {},
        {**dropped_with(OWN_SLUG, LATER_DROP), **BESIDE_IT}),
    "no pass left to make its fix": ([], {"allowance": 1}, None),
    "left unnamed": ([PASS], {}, made(SLUG, OWN_SLUG)),
}


@pytest.mark.parametrize("answer", sorted(DROPPED_THEN_RAISED))
def test_a_dropped_finding_a_later_verdict_says_something_else_of_is_decided_by_it(
        tmp_path, filings, answer):
    """A verdict dropped the defect the inspection routed. The resumed entry's
    inspection finds it again, which does not undo the drop, and a later
    verdict of that entry names it under its slug and asks for its fix. Since
    #704 one rule decides a drop: it stands until a later verdict says
    something else of the finding. So the latest word decides: declined by
    name without a drop, the defect is filed once with that reason; dropped
    again, it is named once as dropped in the later words and nothing is
    filed; asked for with no pass left to make the fix, it is filed once on
    the spent allowance. The completion line counts what the account names,
    which the account alone would not show: it reads a clause by slug, so a
    slug named twice there reads as one.

    Left unnamed by the last verdict — the control for the decline — the fix
    was made after the drop, and the defect is named once as repaired.
    `test_a_drop_a_later_verdict_says_nothing_of_stands`, below, is the
    control for the drop: there no later verdict names it."""
    answering, told, expected = DROPPED_THEN_RAISED[answer]
    carried, account = account_either_way(
        tmp_path, filings, [DROPPING_OWN, *RETRIED_THEN_ASKED, *answering],
        findings=[FOUND, ROUTED_UNDER_OWN_SLUG], **AFTER_THE_RESUME, **told)
    if expected is None:
        # The decision is recorded with the inspection that last found the
        # defect: the resumed entry's first.
        expected = {**abandoned_on(
            OWN_SLUG, spent_ground(carried.run_dir, "declined")), **BESIDE_IT}
    assert account == expected
    if answer != "left unnamed":
        (filed,) = inspected.filed_events(carried)
        dropped = answer == "judged not worth filing again"
        assert (filed["filed"], filed["dropped"]) == (
            (0, 1) if dropped else (1, 0)), filed["message"]


def test_a_drop_a_later_verdict_says_nothing_of_stands(tmp_path, filings):
    """The control for the case above: the resumed entry's inspection finds
    the dropped defect again and no verdict of that entry names it, so the
    drop stands — finding it again does not undo it, and neither does a
    verdict that says nothing of it — and it is named once, as dropped, in the
    words of the drop, with nothing filed."""
    carried, account = account_either_way(
        tmp_path, filings,
        [DROPPING_OWN, inspected.failing_into(inspected.RETRY_CATEGORY), PASS],
        findings=[FOUND, ROUTED_UNDER_OWN_SLUG], **AFTER_THE_RESUME)
    assert account == {**dropped_with(OWN_SLUG, DROP_WORDS), **BESIDE_IT}
    (filed,) = inspected.filed_events(carried)
    assert (filed["filed"], filed["dropped"]) == (0, 1), filed["message"]


def test_an_older_drop_of_the_checking_stages_own_copy_gives_way_to_a_newer_verdicts_words(
        tmp_path, filings):
    """The checking stage raised the defect itself, and the stopped entry's
    second verdict dropped it. The resumed entry's inspection routes the same
    defect under the same slug, and that entry's verdict drops it again in
    words of its own. The defect is named once, as dropped, in the later
    verdict's words, nothing is filed for it, and the other finding, whose
    repair the run was stopped in the pass of, is named as repaired.

    The case above judged not worth filing again is the control: there the
    checking stage's copy is the one dropped later, and its words are the ones
    given. So what decides is which drop is later, and not which of the two
    raised the copy."""
    carried, account = account_either_way(
        tmp_path, filings,
        [verdict(repair=[OWN, repair_of(FOUND)]), DROPPING_OWN,
         declining(reason=LATER_REASON, dropped=LATER_DROP, slug=OWN_SLUG)],
        stops_after=2, **AFTER_THE_RESUME)
    # Each entry recorded a drop of its own: the stopped one among the checking
    # stage's findings, the resumed one among those its inspection routed.
    (older,) = accounting_in(earlier_entry(carried))["own_left"]
    (newer,) = accounting_in(carried.run_dir)["declined"]
    assert [(one["slug"], one["not_worth_filing"]) for one in (older, newer)] \
        == [(OWN_SLUG, DROP_WORDS), (OWN_SLUG, LATER_DROP)]
    assert account == {**dropped_with(OWN_SLUG, LATER_DROP), **BESIDE_IT}
    (filed,) = inspected.filed_events(carried)
    assert (filed["filed"], filed["dropped"]) == (0, 1), filed["message"]


#: What the resumed entry's verdict makes of a finding of the checking stage's
#: own it declines: the words it gives, and the account.
OWN_DECLINED_AS = {
    "declined": (OWN_DECLINED, filed_on(OWN_SLUG, DECLINE_REASON)),
    "judged not worth filing": (
        declining(reason=DECLINE_REASON, dropped=DROP_WORDS, slug=OWN_SLUG),
        dropped_with(OWN_SLUG, DROP_WORDS)),
}


@pytest.mark.parametrize("answer", sorted(OWN_DECLINED_AS))
def test_a_fix_never_started_and_then_routed_by_the_next_inspection_is_decided_there(
        tmp_path, filings, answer):
    """The checking stage asked for the fix of a finding it raised itself, and
    the resume enters past the stage that was to make it, so the stopped entry
    goes on owing it. The resumed entry's inspection routes the same defect
    under the same slug, and its verdict declines it. The newer decision is the
    one that counts: the finding is filed once with that reason, or, judged
    not worth filing, filed nowhere and named among the discarded, and the
    older copy is not filed beside it as never started.

    `test_a_resumed_run_files_its_own_leftover_only_where_no_later_stretch_fixed_it`
    is the control for that copy: left alone by a later stretch, it is filed
    with that ground."""
    answering, expected = OWN_DECLINED_AS[answer]
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "owed", ASKING_OWN, findings=(), key=OWN_SLUG)
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED owed")
    resumed = drive(target, harness, tmp_path,
                    per_attempt=[[ROUTED_UNDER_OWN_SLUG]], verdicts=[answering],
                    name="owed-resumed", start_stage=VALIDATING)
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert owed(accounting_in(earlier_entry(resumed))) == [OWN_SLUG]
    assert account_of(resumed, filings) == expected


@pytest.mark.parametrize("declined", [True, False],
                         ids=["declined", "left unnamed"])
def test_an_entry_that_reached_no_verdict_leaves_what_its_inspection_found_to_a_later_verdict(
        tmp_path, filings, declined):
    """The pass that fixes the checking stage's own finding carries into an
    entry whose stage makes the fix, whose inspection then finds the same
    defect again under the same slug, and whose checking stage fails at every
    try, so that entry decides nothing of anything. Since #704 a finding found
    again after it was repaired stands anew, because the new inspection read
    the tree and found it there. The entry after it declines the finding by
    name, and the decline reaches it: it is filed once with that reason. Left
    unnamed — the control — no verdict says anything of it, and it is filed
    once on the ground that no verification reached a verdict on it, rather
    than named as repaired."""
    target, harness, stopped = stopped_before_its_first_stage(
        tmp_path, "through", ASKING_OWN, findings=(), key=OWN_SLUG)
    assert inspected.accounting_files(stopped) != []
    filed_once.ready_to_resume(stopped, "MARKER-RESUMED through once")
    # The checking stage's first turn of the entry, and every re-run in place
    # its budget allows after it.
    turns = range(inspected.STAGE_NAMES.index(JUDGING),
                  len(inspected.STAGE_NAMES) + fixed.FAILURE_BUDGET)
    undecided = drive(target, harness, tmp_path,
                      per_attempt=[[ROUTED_UNDER_OWN_SLUG]], verdicts=[],
                      refused={turn: failed() for turn in turns},
                      name="through-once")
    assert undecided.code == 2
    assert undecided.state["status"] == "escalated"
    assert undecided.runner.calls == [
        WRITING, VALIDATING, *[JUDGING] * len(turns)]
    # No verdict of this entry was accounted, as the one before the stop was.
    assert inspected.accounting_files(undecided) == []

    filed_once.ready_to_resume(undecided, "MARKER-RESUMED through twice")
    resumed = drive(target, harness, tmp_path, per_attempt=[[]],
                    verdicts=[OWN_DECLINED if declined else PASS],
                    name="through-twice")
    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 2
    assert resumed.runner.calls == [JUDGING]
    assert account_of(resumed, filings) == filed_on(
        OWN_SLUG, DECLINE_REASON if declined
        else story_inspection.NO_VERDICT_GROUND)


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
#: Since #704 a part of a fix is one file and the kind of fix asked for in it,
#: so the routed copy's repair is asked for in the file the leftover owes, as
#: the checking stage's own copy asks for it: a repair of another file would
#: be another part, and leave this one owed.
LATER_STRETCHES = {
    "raised again by its checking stage": ([[]], [verdict(repair=[OWN]), PASS]),
    "routed by its inspection under that slug": (
        [[ROUTED_UNDER_OWN_SLUG]],
        [verdict(repair=[{**repair_of(ROUTED_UNDER_OWN_SLUG),
                          "path": OWN["path"]}]), PASS]),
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


DROPPING_OWN_LATER = declining(reason=LATER_REASON, dropped=LATER_DROP, slug=OWN_SLUG)
DECLINING_OWN_LATER = declining(reason=LATER_REASON, slug=OWN_SLUG)
#: The drop again, in an entry giving the finding in words of its own, as one
#: raising a finding only to leave it does.
NAMING_OWN_AGAIN = verdict(decline=[{
    **DROPPING_OWN_LATER["declined_findings"][0],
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
        [stopping(verdict(correct=[OWN])), finishing(DECLINING_OWN_LATER)], *FILED),
    "corrected, then dropped": (
        [stopping(verdict(correct=[OWN])), finishing(DROPPING_OWN_LATER)], *DROPPED),
    "corrected, then raised again only to be left": (
        [stopping(verdict(correct=[OWN])), finishing(NAMING_OWN_AGAIN)],
        *DROPPED),
    "refused, then dropped": (
        [stopping(ALL_REFUSED), finishing(DROPPING_OWN_LATER)], *DROPPED),
    "refused, then dropped two stretches later": (
        [stopping(ALL_REFUSED), stopping(ELSEWHERE),
         finishing(DROPPING_OWN_LATER)], *DROPPED),
    "never started, then dropped": (
        [stopping(verdict(repair=[OWN])),
         finishing(DROPPING_OWN_LATER, start_stage=VALIDATING)], *DROPPED),
    "corrected, then declined after an unrelated repair": (
        [stopping(verdict(correct=[OWN])),
         finishing(ELSEWHERE, DECLINING_OWN_LATER)], *FILED),
    "corrected, then dropped after an unrelated repair": (
        [stopping(verdict(correct=[OWN])),
         finishing(ELSEWHERE, DROPPING_OWN_LATER)], *DROPPED),
    "refused, then dropped after an unrelated repair": (
        [stopping(ALL_REFUSED), finishing(ELSEWHERE, DROPPING_OWN_LATER)], *DROPPED),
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


def test_a_later_attempt_after_a_resume_still_decides_what_the_stretch_before_left(
        tmp_path, filings):
    """A stretch leaves the finding with its file refused. The resumed stretch
    makes that part of the fix, its verification then fails, and the retry's
    verdict declines the finding by name. Since #704 a retry is not accounted
    afresh: every verdict is read over where every finding then stands, so
    the decline is the latest word on the finding, which is left and filed
    once with that reason, as it is in the same run without the stop.

    The case above whose refused part is made and then nothing said, which
    stays repaired, is the control: the same reading finds no brief and no
    judgement there."""
    stretches = [stopping(ALL_REFUSED), finishing(
        MADE_AFTER_ALL, inspected.failing_into(inspected.RETRY_CATEGORY),
        DECLINING_OWN_LATER)]
    endings = []
    for name, these in (("whole", without_a_stop(stretches)),
                        ("stopped", stretches)):
        run = run_in(tmp_path, name, these)
        assert run.state["retry_count"] == 1
        ended = ending_of(run, OWN_SLUG)
        assert ended["report"] == {"backlog": LATER_REASON}, (name, ended)
        assert [one[JUDGEMENT] for one in ended["judgements"]] == \
            [story_inspection.LEFT_TO_BE_FILED], (name, ended)
        assert len(ended["briefs"]) == 1, (name, ended)
        endings.append(ended)
    assert endings[0] == endings[1]
    assert fixed.filed_once(filings, OWN_SLUG) == 2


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
# The entry points that record a started fix and take one back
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
    """Record the start of the repairs `carried`, each marked as the repair
    it asks for, as the coordinator marks an entry when it leaves the verdict
    since #704."""
    return story_inspection.record_started_fixes(
        run_dir, artifact=ARTIFACT, attempt=1,
        findings=story_inspection.with_kind(carried, story_inspection.PART_REPAIR))


def take_back(run_dir: Path, *refused: dict):
    """Take back the start of the repairs `refused`, marked as `start`
    marks them."""
    return story_inspection.record_fixes_taken_back(
        run_dir, artifact=ARTIFACT, attempt=1,
        findings=story_inspection.with_kind(refused, story_inspection.PART_REPAIR))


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


def test_a_start_taken_back_leaves_the_record_as_it_was_before_the_start(
        tmp_path, capsys):
    """A routed finding and one of the checking stage's own are both recorded
    as started. Taking one back owes that one alone, and taking back the other
    leaves the record as it was before either was started, the checking stage's
    own finding still carrying the words a brief is built from. Taken back
    again, or for a finding the record does not hold, the artifact is byte for
    byte what it was and nothing is said; the two calls before, which each
    rewrote it, are the control for that equality."""
    run_dir = fixed.accounting_dir(tmp_path, "taken-back", FOUND)
    fixed.account(run_dir, verdict(repair=[repair_of(FOUND), OWN]),
                  own_findings={OWN_SLUG: OWN})
    asked = fixed.artifact_of(run_dir)
    assert owed(asked) == [SLUG, OWN_SLUG]
    start(run_dir, repair_of(FOUND), OWN)
    assert owed(fixed.artifact_of(run_dir)) == []
    capsys.readouterr()

    assert take_back(run_dir, repair_of(FOUND)) is None
    assert owed(fixed.artifact_of(run_dir)) == [SLUG]
    assert take_back(run_dir, OWN) is None
    assert fixed.artifact_of(run_dir) == asked
    (own,) = story_inspection.own_left_entries(run_dir, ARTIFACT, 1)
    assert own["finding"][story_inspection.CLASSIFICATION] == OWN_CLASSIFICATION

    settled, lines = fixed.artifact_bytes(run_dir), events_log(run_dir)
    take_back(run_dir, repair_of(FOUND), OWN)
    take_back(run_dir, repair_of(OTHER_FOUND))
    assert fixed.artifact_bytes(run_dir) == settled
    assert events_log(run_dir) == lines
    assert capsys.readouterr().err == ""


#: Each entry point, and what it leaves owed of a record it can read.
ENTRY_POINTS = {
    "recording a start": (start, []),
    "taking one back": (take_back, [SLUG]),
}


@pytest.mark.parametrize("recorded", sorted(ENTRY_POINTS))
def test_a_record_it_cannot_read_costs_that_record_and_is_said(
        tmp_path, capsys, recorded):
    """An accounting artifact that does not parse: the call answers nothing
    and raises nothing, leaves the artifact as it was, prints why on stderr
    and says so in events.log. The readable artifact beside it is the
    control, where the same call prints nothing and the record moves."""
    call, leaves = ENTRY_POINTS[recorded]
    damaged = owing_a_fix(tmp_path, "damaged")
    capsys.readouterr()
    path = damaged / story_inspection.accounting_artifact_file(ARTIFACT, 1)
    path.write_text("{not json", encoding="utf-8")
    lines = events_log(damaged)
    assert call(damaged, repair_of(FOUND)) is None
    assert path.read_text(encoding="utf-8") == "{not json"
    assert capsys.readouterr().err.strip()
    assert len(events_log(damaged)) == len(lines) + 1

    readable = owing_a_fix(tmp_path, "readable")
    if call is take_back:
        start(readable, repair_of(FOUND))
    before = fixed.artifact_bytes(readable)
    call(readable, repair_of(FOUND))
    assert capsys.readouterr().err == ""
    assert fixed.artifact_bytes(readable) != before
    assert owed(fixed.artifact_of(readable)) == leaves


def as_an_earlier_entrys(records: Path) -> Path:
    """A run directory whose first entry a resume has ended, holding `records`
    where the resume moved that entry's own."""
    run_dir = records.with_name(f"{records.name}-run")
    moved = story_coordinator.entry_dir(run_dir, 1)
    moved.parent.mkdir(parents=True)
    records.rename(moved)
    return run_dir


def test_an_earlier_entrys_record_a_verdict_cannot_read_is_left_as_it_is_and_said(
        tmp_path, capsys):
    """A resumed entry's decision about a finding the earlier entry routed,
    where that entry's accounting does not parse. Since #704 the accounting
    after the verdict records it there, in the record of the inspection that
    last found the finding, through the one call every verdict is accounted
    through: it answers nothing and raises nothing, leaves the record as it
    was, prints why on stderr and says in the run's own events.log which
    finding it cost. The readable record beside it is the control, where the
    same call prints nothing and leaves the finding on the decline."""
    def decide(run_dir: Path):
        return story_inspection.account_after_verdict(
            run_dir, run_dir / "target", {}, run_dir / "harness", STORY_ID,
            artifact=ARTIFACT, attempt=1,
            verdict=declining(reason=DECLINE_REASON))

    damaged = as_an_earlier_entrys(owing_a_fix(tmp_path, "damaged"))
    path = (story_coordinator.entry_dir(damaged, 1)
            / story_inspection.accounting_artifact_file(ARTIFACT, 1))
    path.write_text("{not json", encoding="utf-8")
    capsys.readouterr()
    assert decide(damaged) is None
    assert path.read_text(encoding="utf-8") == "{not json"
    assert capsys.readouterr().err.strip()
    said = [line for line in events_log(damaged)
            if story_inspection.accounting_artifact_file(ARTIFACT, 1) in line]
    assert said and any(SLUG in line for line in said), events_log(damaged)

    readable = as_an_earlier_entrys(owing_a_fix(tmp_path, "readable"))
    capsys.readouterr()
    assert decide(readable) is None
    assert capsys.readouterr().err == ""
    (left,) = accounting_in(story_coordinator.entry_dir(readable, 1))["declined"]
    assert (left["slug"], left["reason"]) == (SLUG, DECLINE_REASON)


def started_fix_calls(source: str,
                      entry_point=story_inspection.record_started_fixes) -> list:
    """Every call to an entry point in a source, as the statement enclosing
    it — the sibling module's call-site scan, asked about this entry point."""
    return inspected.pre_stage_calls_in(source, entry_point)


@pytest.mark.parametrize("entry_point", [
    story_inspection.record_started_fixes,
    story_inspection.record_fixes_taken_back,
], ids=lambda one: one.__name__)
def test_the_coordinator_records_a_started_fix_in_one_bare_statement(entry_point):
    """One call site each: a start is recorded where it happens rather than
    corrected at each place the run can leave, and taken back where a stage
    let through the ceiling is refused. Each is a bare statement, because
    nothing it answers may become a decision."""
    calls = started_fix_calls(inspected.COORDINATOR_SOURCE, entry_point)
    assert len(calls) == 1
    assert [node for node in calls if not isinstance(node, ast.Expr)] == []


def test_the_coordinator_reads_nothing_from_what_a_verdict_decided():
    """Every call that records a verdict's decisions — since #704 in the
    record of whichever inspection last found each finding, an earlier
    entry's among them, through the one accounting after a verdict — is a
    bare statement, for the reason the case above gives."""
    calls = started_fix_calls(inspected.COORDINATOR_SOURCE,
                              story_inspection.account_after_verdict)
    assert calls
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
def test_each_prompt_says_the_latest_decline_decides_and_how_a_seen_fix_is_said(
        name):
    """A decline on any verification decides the finding, a returning one
    included, so one an earlier verification acted on goes to the backlog or
    is dropped; naming still beats declining in one verdict; and, since #704,
    a finding seen fixed is left unnamed only where the run already counts it
    as repaired, and is otherwise said to be already fixed, which files
    nothing — where before the verifier had no way to say so, and a finding
    declined and then fixed in passing was filed."""
    text = shipped_prompt_texts()[name]
    decides = sentence_carrying(
        triage(text), "A decline on any verification decides the finding")
    for words in ("a returning one included", "an earlier verification acted on",
                  "goes to the backlog", "not_worth_filing",
                  "still beats declining it"):
        assert words in decides, words
    seen = sentence_carrying(triage(text), "seen fixed")
    assert "left unnamed only where the run already counts it as repaired" in seen
    assert "already_fixed" in seen
    returning = sentence_carrying(
        fixed.inspection_passage(text),
        "Declining one by name on a returning verification")
    assert "an earlier verdict acted on" in returning
    assert "left unnamed only where the run already counts it as repaired" \
        in returning
    assert "otherwise said to be already fixed" in returning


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
    that a finding seen fixed is left unnamed only where the run already
    counts it as repaired, and is otherwise said to be already fixed (#704);
    and that a finding named for a fix the run never starts is left. The slug
    a decline names may be the verifier's own."""
    declined = schema_description("properties", "declined_findings")
    for words in ("decides the finding on any verification of the attempt, a "
                  "returning one included",
                  "the latest verification to decline a finding by name",
                  "this entry's words replace what an earlier verification "
                  "recorded",
                  "A finding seen fixed is left unnamed only where the run "
                  "already counts it as repaired",
                  "otherwise said to be already fixed through already_fixed",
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
