"""A finding is reported as fixed exactly when a check in its attempt fixed
it, and what the run cannot fix reaches the backlog.

When a run checks its own work, problems turn up two ways: the inspection
finds some in the change and hands them to the checking stage, and the
checking stage finds some itself. Within one attempt the check can run several
times — once, and again after each fixing pass it asks for. Before this story
the first of those checks settled what became of the inspection's findings,
and a later check could only move one from fixed to the backlog, never back;
the checking stage's own findings were recorded nowhere but in a count. So a
defect fixed by a later check was still sent to the backlog, and a defect the
run could not fix was sometimes lost.

Now the latest check of the attempt that deals with a finding decides what
became of it, by one rule applied to both kinds of finding. This module holds
that rule by driving whole runs under the fake runner, each case beside a
control run that differs from it in the one thing the case is about:

  * **a rejected design choice** — a finding whose decision the returning
    check rejected is fixed only when that check or a later one repairs it
    again under a corrected decision; a repair carrying no decision is the
    restoring a rejection asks for and leaves it for the backlog; a corrected
    decision rejected in turn leaves it on that later rejection; and a
    corrected repair the run has no pass left for is abandoned. The decision
    log holds all of it, in order, and the rejection's own record is what it
    was;
  * **a rejection meeting another cause** — where the verdict that rejects a
    decision also refuses part of the fix or meets a spent allowance, the
    left entry records the rejection whichever cause left the finding, so a
    later repair carrying no decision does not bring it back and one under a
    corrected decision does;
  * **a postponed repair** — the check a words-only correction returns to must
    answer each repair that waited while the correction went back, as one
    does where the suite run the asking check was given was red. Asked for
    again, it is
    repaired, a repair of the verifier's own included where only its
    classification carries its slug; declined by name, it is left on the
    decline's terms; left unanswered, that check runs again in place once,
    spending no retry and told which repair it owes; and unanswered still,
    or with no re-run left, it is declined without a reason;
  * **a finding an earlier check left** — passed over, declined, or judged
    not worth filing — is fixed once a later check of the attempt names it in
    an entry the coordinator accepts;
  * **a part of a fix the run refused** stays owed until a later check makes
    that very part, and since #704 so does each part a decision refused for
    naming no source kept from being made, rather than any later naming
    counting it as fixed;
  * **the checking stage's own findings** — one the run leaves is filed once
    at completion, through the one filing call, as a brief built from the
    classification the checking stage gave it, and named in the report by
    its own slug; one carrying no classification is dropped with that reason
    named, since story-228 under a clause of its own; and a run that leaves
    none accounts, files and reports as a run that never raised one but for
    recording and naming the fix it made;
  * **one of those raised in several files** under one slug, as a wrong
    statement is raised once in every file that makes it, is kept whole and
    filed as one brief about every one of those files, a file a bound refused
    among them, which stays there while nothing has made that part of the fix,
    whichever other file a later check raises the finding in;
  * **the rule itself**, driven as a function: written once and applied alike
    to a routed finding and to one of the checking stage's own, both writers
    of a left entry recording the same fields for the same situation, a
    later check that changes nothing writing nothing, an answer that a
    finding is already fixed which the first asking of a verdict could not
    use still refused where the same verdict is asked about again and used
    by a later check, and every move a later check makes reported in an
    accounting event naming the finding, the direction and the cause;
  * **what this harness ships** — both verifier prompts, each as its stage is
    given it, the verdict, correction-pass and self-route schemas, the two
    shipped workflows' budgets, each with a reason beside it, and the testing
    standard — read as the subject they are, with no configured value held to
    a number.

Every absence asserted here sits beside the run, the copy or the constructed
history that shows the same reading can see the thing it says is absent:

  * "the finding is not filed" and "nothing is left" beside the control run
    that leaves the same finding, read by the same readers;
  * "no send-back" beside the run whose unanswered repair is sent back;
  * "a run leaving none of its own findings carries no record of one left"
    beside the run that leaves one, where the same readers find it;
  * "a later check that changes nothing writes nothing" beside the same call
    with a verdict that moves a finding, which rewrites the artifact and says
    so;
  * "nothing recorded as unreadable" of an already fixed a later check said
    beside the same verdict asked about a second time, where the same
    reading finds the answer recorded as unreadable.

Nothing here reaches a model: the sibling module's guard on
`agent_runner.run_agent` is installed for every test, and every stage runs
through its fake runner. Every stage, category and artifact name is derived
from the workflow this module builds on the sibling modules' builders. What
cannot be tested is whether a real verifier answers a postponed repair or
classifies its own finding well: that judgement is the returning check's, and
the reviewer's.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import inspection
import schema_validator
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_repair_reaches_outside_the_storys_scope_within_bounds as bounds
import test_inspection_findings_reach_the_story as inspected
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    REPAIRABLE_PHRASE,
    flowed,
    paragraph_containing,
    shipped_prompt_texts,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_a_test_copying_a_declared_value_fails_verification import (
    COPY_RULE_OPENING,
    DECLARATIONS,
    DECLARED_VALUE,
    GUIDANCE,
    repository_testing_standard,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)
from test_shipped_workflow_is_valid import REASON_SUFFIX

REPO_ROOT = conftest.HARNESS_ROOT

STORY_ID = inspected.STORY_ID
JUDGING = inspected.JUDGING
CATEGORY = inspected.RETRY_CATEGORY
PASS = inspected.PASS

DECISION = story_coordinator.DECISION
REJECTED = story_coordinator.REJECTED_DECISIONS
UNANSWERED = story_coordinator.UNANSWERED_POSTPONED_REPAIRS
BUDGET_KEY = story_coordinator.SELF_ROUTE_BUDGET_KEY
BOOKKEEPING_KEY = story_coordinator.BOOKKEEPING_SELF_ROUTE_BUDGET_KEY
CLASSIFICATION = story_inspection.CLASSIFICATION
UNCLASSIFIED = story_inspection.UNCLASSIFIED_OWN_FINDING

VERDICT_SCHEMA = schema_validator.load_schema("verification-result")
BRIEF_SCHEMA = schema_validator.load_schema(inspection.BRIEF_SCHEMA)
CORRECTION_SCHEMA = schema_validator.load_schema("correction-pass")
SELF_ROUTE_SCHEMA = schema_validator.load_schema("self-route-result")

#: The run-level events these readings look for by kind, held against the
#: execution history's own enum in the premise test.
SELF_ROUTED = "self-routed"
DECISION_REJECTED = decided.DECISION_REJECTED
REJECTION = decided.REJECTION

# ==========================================================================
# The workflow these runs execute
# ==========================================================================

#: The name the workflow is written under, and which every finding names: an
#: inspection drops a finding naming a workflow the harness does not define.
WORKFLOW_NAME = "a-check-that-fixed-it-workflow"

#: The allowances these runs execute under, this module's own rather than
#: anything this repository deploys. Three passes of each kind is the most any
#: case below takes; one re-run of the judging stage for a send-back is what
#: "sent back once" needs; and one re-run for anything else is declared only
#: so the judging stage splits its budget the way the shipped one does.
PASSES = 3
SEND_BACKS = 1
FAILURE_BUDGET = 1


def checking_workflow(*, repairs: int = PASSES, corrections: int = PASSES,
                      send_backs: int = SEND_BACKS,
                      checked: bool = False) -> dict:
    """story-219's decided-repair workflow — the sibling inspection module's
    definition with a repair pass declared beside its correction pass — with
    both allowances and the judging stage's re-run budgets set here. `checked`
    declares the clean-clone check on the judging stage too, for the runs
    whose first verification is given a red one."""
    workflow = decided.deciding_workflow(repairs)
    if checked:
        workflow = reported.with_a_clean_clone_check(workflow)
    for stage in workflow["stages"]:
        if stage.get("inspection"):
            stage["correction_pass"] = {**stage["correction_pass"],
                                        "budget": corrections}
            stage[BUDGET_KEY] = FAILURE_BUDGET
            stage[BOOKKEEPING_KEY] = send_backs
    workflow["name"] = WORKFLOW_NAME
    return workflow


def fresh(tmp_path: Path, name: str, *, config=None,
          **budgets) -> tuple[Path, Path]:
    """A target and a harness of their own, so one test can hold a run and
    its control side by side: a target that has run a story refuses to run it
    again. The templates are story-219's, which render the repair pass
    record. `config` is whatever configuration the target departs from, as
    the inspection module's target builder takes it."""
    workflow = checking_workflow(**budgets)
    harness = inspected.materialize(workflow, tmp_path / f"{name}-harness",
                                    rules=decided.RULES)
    for stage in workflow["stages"]:
        (harness / "prompts" / stage["prompt"]).write_text(
            decided.PROMPTS[stage["name"]], encoding="utf-8")
    target = inspected.build_target(tmp_path / f"{name}-target",
                                    workflow=WORKFLOW_NAME, **(config or {}))
    return target, harness


def drive(target: Path, harness: Path, tmp_path: Path, verdicts: list[dict],
          *, findings=None, name: str = "journal"):
    return inspected.drive(
        target, harness, tmp_path,
        findings=[FOUND] if findings is None else list(findings),
        verdicts=verdicts, name=name)


def run_of(tmp_path: Path, name: str, verdicts: list[dict], *, findings=None,
           config=None, **budgets):
    """One run under a fresh target and harness, which completed."""
    name = name.replace(" ", "-")
    target, harness = fresh(tmp_path, name, config=config, **budgets)
    run = drive(target, harness, tmp_path, verdicts, findings=findings,
                name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


# ==========================================================================
# The findings, the entries and the verdicts
# ==========================================================================

#: The sibling's two routed findings, naming the workflow above.
FOUND = {**inspected.OWN_FINDING, "workflow": WORKFLOW_NAME}
OTHER_FOUND = {**inspected.BOTH_FINDING, "workflow": WORKFLOW_NAME}
SLUG = FOUND["slug"]
OTHER_SLUG = OTHER_FOUND["slug"]


def repair_of(found: dict, decision: dict | None = None) -> dict:
    """A repairable entry naming `found`'s slug, carrying `decision` — a copy,
    so no two verdicts share one — or carrying none."""
    entry = inspected.naming_the_slug(found, inspected.REPAIRABLE_FINDING)
    if decision is None:
        return entry
    return {**entry, DECISION: json.loads(json.dumps(decision))}


def correction_of(found: dict) -> dict:
    return inspected.naming_the_slug(found)


def verdict(*, correct=(), repair=(), reject=None, decline=()) -> dict:
    """A passing verdict carrying exactly what the caller asked for."""
    built = dict(PASS)
    if correct:
        built["correctable_findings"] = [dict(one) for one in correct]
    if repair:
        built["repairable_findings"] = [dict(one) for one in repair]
    if reject:
        built[REJECTED] = [{"slug": slug, "reason": reason}
                           for slug, reason in reject.items()]
    if decline:
        built["declined_findings"] = [dict(one) for one in decline]
    return built


#: The decision story-219's runs make, and a corrected one answering the same
#: question from a different source — so the decision log pairs a rejection
#: with the decision it rejected by finding and question, as it does for any
#: finding decided twice.
CHOSEN = decided.CHOSEN
CORRECTED = {
    **CHOSEN,
    "answer": "MARKER-CORRECTED-ANSWER raise when the case is missing, as "
              "the helper the first source named does",
    "source": f"MARKER-CORRECTED-SOURCE {inspected.SIBLING_FILE}, whose helper "
              f"raises for the missing case",
    "rationale": "MARKER-CORRECTED-RATIONALE the source the first decision "
                 "cited raises rather than returning a default",
}
REJECTION_REASON = decided.REJECTION_REASON
SECOND_REJECTION = ("MARKER-SECOND-REJECTION the corrected source raises for "
                    "another case, so it does not settle this one either")
DECLINE_REASON = "MARKER-DECLINE the fix is a design decision the plan did not make"
DROP_WORDS = "MARKER-DROP a one-word typo nobody should plan a story for"

#: A repair of the verifier's own carrying no classification and naming no
#: slug — story-219's — which routes a pass whatever becomes of the routed
#: finding, so two runs differing in what they say of the routed finding take
#: the same passes.
UNRELATED = decided.UNRELATED

#: A finding of the verifier's own, carrying a slug of its own in its location
#: and the classification a brief needs, in a brief's own vocabulary read off
#: schemas/story-brief.schema.json.
OWN_SLUG = "zzz-the-other-helper-handles-the-missing-case"
OWN_CLASSIFICATION = {
    "slug": OWN_SLUG,
    "title": "MARKER-OWN-TITLE The helper beside the change handles the "
             "missing case",
    "category": BRIEF_SCHEMA["properties"]["category"]["enum"][-1],
    "severity": max(BRIEF_SCHEMA["properties"]["severity"]["enum"]),
    "confidence": BRIEF_SCHEMA["properties"]["confidence"]["enum"][-1],
    "effort": BRIEF_SCHEMA["properties"]["effort"]["enum"][0],
}
OWN = {**UNRELATED, "location": f"{UNRELATED['location']} ({OWN_SLUG})",
       CLASSIFICATION: OWN_CLASSIFICATION}
#: The same finding as the verifier would write it without a classification.
UNCLASSIFIED_OWN = {key: value for key, value in OWN.items()
                    if key != CLASSIFICATION}


# ==========================================================================
# Reading a run back
# ==========================================================================


def accounting(run) -> dict:
    return inspected.accounting(run)


def left_entry(run, slug: str) -> dict:
    return {one["slug"]: one for one in accounting(run)["declined"]}[slug]


def own_left(run) -> dict:
    """The checking stage's own findings the attempt's accounting records as
    left, by key — empty where the artifact carries none."""
    return {one["slug"]: one for one in accounting(run).get("own_left", ())}


def report(run) -> str:
    return reported.report_of(run)


def named(run, clause: str) -> dict:
    """story-213's reading of one clause of the completion report's account:
    slug to the ground the clause states for it."""
    return reported.named_in(report(run), clause)


def clause(run, name: str) -> str:
    """One clause of the account as rendered, whole — for a ground carrying
    the clause's own separator, which the slug-by-slug reading steps over
    only where it stands inside a ground's parentheses."""
    opening = reported.CLAUSES[name]
    return next((one for one in reported.account_body(report(run))
                 if one.startswith(opening)), "")


def later_moves(run) -> list[str]:
    """The accounting events a later verdict of the attempt wrote: every one
    after the first, which is the first verdict's split."""
    return [event["message"] for event in inspected.accounting_events(run)][1:]


def filed_once(filings, slug: str) -> int:
    return inspected.filings_of(filings, {"slug": slug})


def self_routes(run) -> list[dict]:
    """Each self-route record the run left, oldest first."""
    return [json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(run.run_dir.glob(
                story_coordinator.self_route_result_file(JUDGING, "*", "*")))]


def notes_naming(run, phrase: str) -> list[str]:
    return [line for line in run.messages if phrase in line]


def owed_parts(run, key: str) -> list[dict]:
    """The parts of `key`'s fix the attempt's accounting records as owed:
    on its left entry where it was left, and on its entry of fixes not
    started where a verdict acted on it — empty where it records neither."""
    recorded = accounting(run)
    for name in ("declined", "own_left", story_inspection.NOT_STARTED):
        for entry in recorded.get(name, ()):
            if entry.get("slug") == key:
                return story_inspection.owed_parts(entry)
    return []


def refused_repair(path: str) -> dict:
    """One part of a fix: the repair of the code of `path`."""
    return story_inspection.fix_part(path, story_inspection.PART_REPAIR)


def still_to_be_made(parts: list[dict]) -> str:
    """How a brief names the parts of its finding's fix still to be made."""
    return story_inspection.parts_said(parts)


def routed_brief(run, slug: str) -> dict:
    """The brief the run filed for a routed finding."""
    (payload,) = [one["payload"] for one in run.queue
                  if one["payload"]["slug"] == slug]
    return payload


# ==========================================================================
# The fixture is what it claims to be
# ==========================================================================


def test_the_fixture_declares_both_passes_and_a_split_budget_on_the_judge():
    """The premise every run below rests on: the stage carrying the inspection
    declares both passes, both re-run budgets, and a routing table every
    entry below names; the pre-flight accepts all of it; and the send-back
    cause spends the record-keeping budget."""
    stages = checking_workflow()["stages"]
    judging = next(stage for stage in stages if stage.get("inspection"))
    assert judging["name"] == JUDGING
    assert judging["correction_pass"]["budget"] == PASSES
    assert judging["repair_pass"]["budget"] == PASSES
    assert judging[BOOKKEEPING_KEY] == SEND_BACKS
    assert story_coordinator.repair_pass_problems(stages) == []
    assert story_coordinator.correction_pass_problems(stages) == []
    assert story_coordinator.self_route_problems(stages) == []
    assert CATEGORY in judging["on_failure"]["retry_routing"]
    for entry in (repair_of(FOUND), correction_of(OTHER_FOUND), UNRELATED, OWN):
        assert entry["category"] == CATEGORY
    assert UNANSWERED in story_coordinator.SELF_ROUTE_FAILURES
    assert UNANSWERED in story_coordinator.BOOKKEEPING_SELF_ROUTE_FAILURES


def test_the_findings_are_named_as_the_rule_reads_them():
    """The routed repairs name their slugs; the verifier's own finding names
    none of them, carries a slug of its own and is followed by it; and the
    unclassified copy is followed by its location, which is all that can be
    read of it."""
    routed = (SLUG, OTHER_SLUG)
    assert story_inspection.names_a_slug(repair_of(FOUND)["location"], (SLUG,))
    assert not story_inspection.names_a_slug(repair_of(FOUND)["location"],
                                             (OTHER_SLUG,))
    assert not story_inspection.names_a_slug(OWN["location"], routed)
    assert story_inspection.own_finding_key(OWN, routed) == OWN_SLUG
    assert story_inspection.own_finding_key(UNCLASSIFIED_OWN, routed) == \
        UNCLASSIFIED_OWN["location"]
    assert story_inspection.own_finding_key(repair_of(FOUND), routed) == ""


def test_the_kinds_these_readings_look_for_are_kinds_the_history_declares():
    declared = schema_validator.load_schema("execution-history")[
        "items"]["properties"]["event"]["enum"]
    for kind in (SELF_ROUTED, DECISION_REJECTED,
                 story_inspection.ACCOUNTING_EVENT,
                 story_inspection.FILED_EVENT):
        assert kind in declared, kind


# ==========================================================================
# A rejected decision, and the repair that follows it
# ==========================================================================


def rejected_and(repair: dict, *, rejection: str = REJECTION_REASON) -> dict:
    """The verdict a repair pass returns to: it rejects the decision the
    routed finding's repair rested on and carries `repair` beside it."""
    return verdict(repair=[repair], reject={SLUG: rejection})


def test_a_corrected_decision_on_the_rejecting_verification_counts_as_acted_on(
        tmp_path, filings):
    """The verification the repair pass returns to rejects the decision and,
    in the same verdict, repairs the finding again under a corrected decision
    the coordinator accepts. The finding is acted on, nothing is filed, and
    the report names it among the findings repaired within the run.

    Its control is the run below, whose rejecting verdict differs from this
    one only in carrying no decision on its repair."""
    run = run_of(tmp_path, "corrected-at-once", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND, CORRECTED)),
        PASS])
    assert run.state["repair_pass_count"] == 2
    recorded = accounting(run)
    assert recorded["acted_on_slugs"] == [SLUG]
    assert recorded["remainder_slugs"] == []
    assert filed_once(filings, SLUG) == 0
    assert inspected.routed_markers(run) == []
    assert SLUG in named(run, "repaired")
    assert SLUG not in named(run, "backlog")


def test_the_same_rejection_answered_by_restoring_alone_leaves_the_finding(
        tmp_path, filings):
    """The control: the rejecting verdict restores the files with a repair
    carrying no decision. The finding is left with the rejection as its
    ground, recorded as rejected, filed once and named among the findings
    sent to the backlog."""
    run = run_of(tmp_path, "restored", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND)),
        PASS])
    recorded = accounting(run)
    assert recorded["acted_on_slugs"] == []
    assert recorded["remainder_slugs"] == [SLUG]
    entry = left_entry(run, SLUG)
    assert entry["decision_rejected"] is True
    assert REJECTION_REASON in entry["reason"]
    assert filed_once(filings, SLUG) == 1
    assert inspected.routed_markers(run) == [FOUND["body"]]
    assert named(run, "backlog")[SLUG] == entry["reason"]


def test_a_later_verification_repairing_under_a_corrected_decision_brings_it_back(
        tmp_path, filings):
    """The rejecting verdict restores alone, which leaves the finding; the
    verification after that repairs it under a corrected decision, which
    brings it back. Each move is said in an accounting event naming the
    finding, the direction and the cause, and nothing is filed."""
    run = run_of(tmp_path, "corrected-later", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND)),
        verdict(repair=[repair_of(FOUND, CORRECTED)]),
        PASS])
    assert run.state["repair_pass_count"] == 3
    assert accounting(run)["acted_on_slugs"] == [SLUG]
    assert accounting(run)["remainder_slugs"] == []
    out, back = later_moves(run)
    for move in (out, back):
        assert SLUG in move
    assert "moved from acted on to left" in out
    assert "rejected the decision" in out
    assert "moved from left to acted on" in back
    assert "corrected decision" in back
    assert filed_once(filings, SLUG) == 0
    assert SLUG in named(run, "repaired")


def test_the_decision_log_holds_the_decision_its_rejection_and_the_correction(
        tmp_path):
    """In the order they were made: the first decision, its rejection, and
    the corrected decision — paired by finding and question as any finding
    decided twice is."""
    run = run_of(tmp_path, "logged", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND)),
        verdict(repair=[repair_of(FOUND, CORRECTED)]),
        PASS])
    first, rejection, corrected = decided.decision_records(run)
    for record in (first, rejection, corrected):
        assert record["finding"] == repair_of(FOUND)["location"]
        assert record["question"] == CHOSEN["question"]
    assert first["answer"] == CHOSEN["answer"]
    assert REJECTION not in first
    assert rejection[REJECTION] == REJECTION_REASON
    assert corrected["answer"] == CORRECTED["answer"]
    assert corrected["source"] == CORRECTED["source"]
    assert REJECTION not in corrected


def without_the_moment(record: dict) -> dict:
    return {key: value for key, value in record.items()
            if key not in ("timestamp", "sequence")}


def test_the_rejection_is_recorded_as_it_is_when_the_verdict_only_restores(
        tmp_path):
    """The rejection's event and its decision-log record are the same in the
    run whose rejecting verdict repairs under a corrected decision as in the
    run whose rejecting verdict only restores, timestamps aside."""
    corrected = run_of(tmp_path, "rejected-then-corrected", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND, CORRECTED)), PASS])
    restored = run_of(tmp_path, "rejected-then-restored", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND)), PASS])
    (corrected_event,) = inspected.events_of_kind(corrected, DECISION_REJECTED)
    (restored_event,) = inspected.events_of_kind(restored, DECISION_REJECTED)
    assert without_the_moment(corrected_event) == \
        without_the_moment(restored_event)
    corrected_rejection = [one for one in decided.decision_records(corrected)
                           if REJECTION in one]
    restored_rejection = [one for one in decided.decision_records(restored)
                          if REJECTION in one]
    assert len(corrected_rejection) == len(restored_rejection) == 1
    assert without_the_moment(corrected_rejection[0]) == \
        without_the_moment(restored_rejection[0])


def test_a_repair_after_a_rejection_carrying_no_decision_never_brings_it_back(
        tmp_path, filings):
    """The rejecting verdict restores, and the verification after it names
    the finding again in a repair carrying no decision: the finding stays
    left on both, filed once with the rejection as its ground and named
    among the findings sent to the backlog. Its control is the run above
    whose third verdict differs in carrying the corrected decision."""
    run = run_of(tmp_path, "never-corrected", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND)),
        verdict(repair=[repair_of(FOUND)]),
        PASS])
    assert run.state["repair_pass_count"] == 3
    recorded = accounting(run)
    assert recorded["remainder_slugs"] == [SLUG]
    entry = left_entry(run, SLUG)
    assert entry["decision_rejected"] is True
    assert REJECTION_REASON in entry["reason"]
    (out,) = later_moves(run)
    assert "moved from acted on to left" in out
    assert filed_once(filings, SLUG) == 1
    assert named(run, "backlog")[SLUG] == entry["reason"]


def test_a_corrected_decision_rejected_in_turn_leaves_it_on_the_later_rejection(
        tmp_path, filings):
    """The verification after the corrected repair rejects the corrected
    decision too: the finding is left with that later rejection as its
    ground, not the first. Its control is the run whose verification after
    the corrected repair rejected nothing, where the finding is acted on."""
    run = run_of(tmp_path, "rejected-twice", [
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        rejected_and(repair_of(FOUND, CORRECTED)),
        rejected_and(repair_of(FOUND), rejection=SECOND_REJECTION),
        PASS])
    entry = left_entry(run, SLUG)
    assert entry["decision_rejected"] is True
    assert SECOND_REJECTION in entry["reason"]
    assert REJECTION_REASON not in entry["reason"]
    assert filed_once(filings, SLUG) == 1
    assert named(run, "backlog")[SLUG] == entry["reason"]


@pytest.mark.parametrize("passes", [1, 2], ids=["no pass left", "a pass left"])
def test_a_corrected_repair_the_run_has_no_pass_for_is_abandoned(
        tmp_path, filings, passes):
    """The rejecting verdict repairs under a corrected decision, and the run
    has no repair pass left to run it: the finding is left as abandoned,
    with the spent allowance as its ground, like any finding a spent
    allowance abandons. The same verdicts with one pass more are the
    control, where the corrected repair runs and the finding is acted on."""
    verdicts = [verdict(repair=[repair_of(FOUND, CHOSEN)]),
                rejected_and(repair_of(FOUND, CORRECTED))]
    if passes > 1:
        verdicts.append(PASS)
    run = run_of(tmp_path, f"corrected-with-{passes}", verdicts,
                 repairs=passes)
    recorded = accounting(run)
    if passes == 1:
        assert recorded["abandoned_slugs"] == [SLUG]
        entry = left_entry(run, SLUG)
        assert entry["abandoned"] is True
        assert str(passes) in entry["abandoned_because"]
        assert filed_once(filings, SLUG) == 1
        assert named(run, "abandoned") == {SLUG: entry["abandoned_because"]}
    else:
        assert recorded["acted_on_slugs"] == [SLUG]
        assert recorded["abandoned_slugs"] == []
        assert filed_once(filings, SLUG) == 0


# ==========================================================================
# A repair a correction pass postponed
# ==========================================================================

#: The verdict that postpones where it passes over a red fresh-clone run: a
#: correction of one routed finding beside a repair of the other, so the
#: correction goes back and the repair waits for the verification it returns
#: to. Passed over a green run, both go back in one pass.
BOTH_KINDS = verdict(correct=[correction_of(OTHER_FOUND)],
                     repair=[repair_of(FOUND)])
BOTH_ROUTED = [FOUND, OTHER_FOUND]


def postponing_run(tmp_path: Path, monkeypatch, name: str,
                   verdicts: list[dict], *, slug: str, **budgets):
    """One completed run whose first verification is given a red fresh-clone
    run, so its verdict's corrections go back and its repairs wait. `slug` is
    the finding whose repair waits: the correction record carries it and no
    repair pass went back with it, which is the premise every case here
    rests on."""
    checks = reported.failing_the_check_on(monkeypatch, 1)
    run = run_of(tmp_path, name, verdicts, checked=True, **budgets)
    # The suite the real check ran was green every time, so what postponed
    # the repair is the substituted exit code.
    assert checks and all(one.exit_code == 0 for one in checks)
    record = json.loads((
        run.run_dir / story_coordinator.correction_pass_result_file(
            inspected.CORRECTION_ARTIFACT, 1)).read_text(encoding="utf-8"))
    (waited,) = record[story_coordinator.DEFERRED_REPAIRABLE_FINDINGS]
    assert story_inspection.entry_names_key(waited, slug)
    assert record["repair_pass_count"] == 0
    return run


def test_a_postponed_repair_asked_for_again_is_repaired(
        tmp_path, filings, monkeypatch):
    """The verification the correction pass returns to names the postponed
    repair again: the repair pass routes, the finding is acted on and
    nothing is sent back. The runs below, whose returning verification does
    not ask for it again, are the control."""
    run = postponing_run(tmp_path, monkeypatch, "asked-again", [
        BOTH_KINDS, verdict(repair=[repair_of(FOUND)]), PASS],
        slug=SLUG, findings=BOTH_ROUTED)
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 1
    assert run.state["retry_count"] == 0
    assert self_routes(run) == []
    assert inspected.events_of_kind(run, SELF_ROUTED) == []
    assert sorted(accounting(run)["acted_on_slugs"]) == sorted([SLUG, OTHER_SLUG])
    assert filed_once(filings, SLUG) == 0


def test_a_postponed_repair_declined_by_name_is_left_on_the_declines_terms(
        tmp_path, filings, monkeypatch):
    """The returning verification declines the postponed repair by name with
    its reason: the finding is left with that reason, filed once and named
    among the findings sent to the backlog, and nothing is sent back."""
    run = postponing_run(tmp_path, monkeypatch, "declined-by-name", [
        BOTH_KINDS,
        verdict(decline=[{"slug": SLUG, "reason": DECLINE_REASON}])],
        slug=SLUG, findings=BOTH_ROUTED)
    assert self_routes(run) == []
    assert accounting(run)["acted_on_slugs"] == [OTHER_SLUG]
    entry = left_entry(run, SLUG)
    assert entry["reason_given"] is True
    assert entry["reason"] == DECLINE_REASON
    assert entry["abandoned"] is False
    (move,) = later_moves(run)
    assert SLUG in move and "moved from acted on to left" in move
    assert "postponed" in move
    assert filed_once(filings, SLUG) == 1
    assert named(run, "backlog") == {SLUG: DECLINE_REASON}


def test_a_postponed_repair_declined_as_not_worth_filing_is_dropped(
        tmp_path, filings, monkeypatch):
    """A decline carrying not_worth_filing is a drop on any verdict, the one
    a correction pass returns to included: nothing is filed for it and the
    report names it among the discarded."""
    run = postponing_run(tmp_path, monkeypatch, "declined-as-a-drop", [
        BOTH_KINDS,
        verdict(decline=[{"slug": SLUG, "reason": DECLINE_REASON,
                          "not_worth_filing": DROP_WORDS}])],
        slug=SLUG, findings=BOTH_ROUTED)
    entry = left_entry(run, SLUG)
    assert entry["dropped"] is True
    assert entry["not_worth_filing"] == DROP_WORDS
    assert filed_once(filings, SLUG) == 0
    assert named(run, "discarded") == {SLUG: DROP_WORDS}


def test_an_unanswered_postponed_repair_sends_the_verification_back_once(
        tmp_path, filings, monkeypatch):
    """The returning verification answers nothing. It runs again in place,
    once, spending the record-keeping budget and no retry, under the new
    cause and with a statement naming the unanswered repair, which the re-run
    verification is shown. That one asks for the repair, the repair pass
    routes and the finding is acted on."""
    run = postponing_run(tmp_path, monkeypatch, "sent-back", [
        BOTH_KINDS, PASS, verdict(repair=[repair_of(FOUND)]), PASS],
        slug=SLUG, findings=BOTH_ROUTED)
    assert run.state["retry_count"] == 0
    (record,) = self_routes(run)
    assert record["failure"] == UNANSWERED
    assert record["stage"] == JUDGING
    assert SLUG in record["statement"]
    assert repair_of(FOUND)["location"] in record["statement"]
    assert schema_validator.validate(record, SELF_ROUTE_SCHEMA) == []
    (event,) = inspected.events_of_kind(run, SELF_ROUTED)
    assert event["stage"] == JUDGING
    assert BOOKKEEPING_KEY in event["message"]

    record_text = (run.run_dir / story_coordinator.self_route_result_file(
        JUDGING, 1, 1)).read_text(encoding="utf-8")
    prompts = run.runner.prompts[JUDGING]
    assert record_text not in prompts[1]
    assert record_text in prompts[2]

    assert run.state["repair_pass_count"] == 1
    assert sorted(accounting(run)["acted_on_slugs"]) == sorted([SLUG, OTHER_SLUG])
    assert later_moves(run) == []
    assert filed_once(filings, SLUG) == 0


def test_a_repair_still_unanswered_after_the_send_back_is_declined_without_a_reason(
        tmp_path, filings, monkeypatch):
    """The re-run verification answers nothing either. It is not sent back a
    second time and the run does not escalate: the repair is declined
    without a reason, said in the run's events, and the finding is left,
    filed once and named among the findings sent to the backlog. The run
    above, whose re-run verification asks for it, is the control."""
    run = postponing_run(tmp_path, monkeypatch, "still-unanswered",
                         [BOTH_KINDS, PASS, PASS],
                         slug=SLUG, findings=BOTH_ROUTED)
    assert run.state["retry_count"] == 0
    assert [one["failure"] for one in self_routes(run)] == [UNANSWERED]
    assert run.runner.calls.count(JUDGING) == 3
    assert any(SLUG in line for line in
               notes_naming(run, "treated as declined without a reason"))
    entry = left_entry(run, SLUG)
    assert entry["reason_given"] is False
    assert entry["abandoned"] is False
    (move,) = later_moves(run)
    assert SLUG in move and "moved from acted on to left" in move
    assert filed_once(filings, SLUG) == 1
    assert SLUG in named(run, "backlog")


def test_with_no_re_run_left_an_unanswered_repair_is_declined_at_once(
        tmp_path, filings, monkeypatch):
    """The same returning verdict under a judging stage declaring no re-run
    for record-keeping: nothing is sent back, nothing escalates, and the
    repair is declined without a reason on that verdict. The send-back run
    above, differing in the budget, is the control."""
    run = postponing_run(tmp_path, monkeypatch, "no-re-run-left",
                         [BOTH_KINDS, PASS],
                         slug=SLUG, findings=BOTH_ROUTED, send_backs=0)
    assert self_routes(run) == []
    assert run.runner.calls.count(JUDGING) == 2
    assert any(SLUG in line for line in
               notes_naming(run, "treated as declined without a reason"))
    assert left_entry(run, SLUG)["reason_given"] is False
    assert filed_once(filings, SLUG) == 1


#: A repair of the verifier's own whose classification carries its slug and
#: whose location does not — the slug given once rather than in both places
#: the prompts ask for it — and the verdict that, passed over a red run,
#: postpones it behind a correction of the routed finding.
UNSPELLED_OWN = {**UNRELATED, CLASSIFICATION: OWN_CLASSIFICATION}
POSTPONING_OWN = verdict(correct=[correction_of(FOUND)], repair=[UNSPELLED_OWN])


def test_the_unspelled_repair_is_followed_by_the_slug_its_classification_carries():
    """The premise of the two runs below: the location does not spell the
    slug, so only the classification can tie the entry to the finding it is
    about, and the one reading of naming does."""
    assert not story_inspection.names_key(UNSPELLED_OWN["location"], OWN_SLUG)
    assert story_inspection.own_finding_key(UNSPELLED_OWN, (SLUG,)) == OWN_SLUG
    assert story_inspection.entry_names_key(UNSPELLED_OWN, OWN_SLUG)


def test_a_postponed_repair_of_its_own_asked_for_again_by_its_slug_is_repaired(
        tmp_path, filings, monkeypatch):
    """A correction pass postpones the verifier's own repair, and the
    verification it returns to asks for it again in the identical entry,
    whose location does not spell the slug its classification carries. That
    answers it: nothing is sent back, no retry is spent, the repair pass
    routes, and the run leaves nothing of the verifier's own to account or
    file. The run below, whose returning verification names nothing, is the
    control, where the same readers find the send-back, the left finding and
    its brief."""
    run = postponing_run(tmp_path, monkeypatch, "own-asked-again", [
        POSTPONING_OWN, verdict(repair=[UNSPELLED_OWN]), PASS], slug=OWN_SLUG)
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 1
    assert run.state["retry_count"] == 0
    assert self_routes(run) == []
    assert inspected.events_of_kind(run, SELF_ROUTED) == []
    assert run.runner.calls.count(JUDGING) == 3
    assert own_left(run) == {}
    assert filed_once(filings, OWN_SLUG) == 0


def test_the_same_postponed_repair_of_its_own_left_unanswered_is_sent_back(
        tmp_path, filings, monkeypatch):
    """The control: the returning verification, and the one it is sent back
    to, name nothing. It is sent back once under the new cause with a
    statement naming the repair by the slug its classification carries; the
    repair is then declined without a reason, and the finding is left under
    that slug and filed once from its classification."""
    run = postponing_run(tmp_path, monkeypatch, "own-unanswered",
                         [POSTPONING_OWN, PASS, PASS], slug=OWN_SLUG)
    (record,) = self_routes(run)
    assert record["failure"] == UNANSWERED
    assert OWN_SLUG in record["statement"]
    assert run.state["retry_count"] == 0
    assert run.state["repair_pass_count"] == 0
    assert run.runner.calls.count(JUDGING) == 3
    own = own_left(run)[OWN_SLUG]
    assert own["reason_given"] is False
    assert filed_once(filings, OWN_SLUG) == 1
    assert own_left_brief_in_the_queue(run)["title"] == \
        OWN_CLASSIFICATION["title"]


# ==========================================================================
# A later verification names a finding an earlier one left
# ==========================================================================

#: The three ways the first verdict of an attempt leaves a routed finding it
#: repairs nothing of: saying nothing about it, declining it, and judging it
#: not worth filing. Each also repairs the verifier's own unrelated finding,
#: so a pass routes and there is a later verification to name it.
FIRST_LOOKS = {
    "passed over": verdict(repair=[UNRELATED]),
    "declined": verdict(repair=[UNRELATED],
                        decline=[{"slug": SLUG, "reason": DECLINE_REASON}]),
    "judged not worth filing": verdict(
        repair=[UNRELATED],
        decline=[{"slug": SLUG, "reason": DECLINE_REASON,
                  "not_worth_filing": DROP_WORDS}]),
}


@pytest.mark.parametrize("first", sorted(FIRST_LOOKS))
def test_a_finding_the_first_verification_left_is_fixed_by_a_later_one(
        tmp_path, filings, first):
    """The verification the first repair pass returns to names the finding
    in a repair the coordinator accepts: it is acted on, not filed, named
    among the findings repaired within the run, and the move is said."""
    run = run_of(tmp_path, f"later-{first}", [
        FIRST_LOOKS[first], verdict(repair=[repair_of(FOUND)]), PASS])
    recorded = accounting(run)
    assert recorded["acted_on_slugs"] == [SLUG]
    assert recorded["remainder_slugs"] == []
    (back,) = later_moves(run)
    assert SLUG in back and "moved from left to acted on" in back
    assert filed_once(filings, SLUG) == 0
    assert inspected.routed_markers(run) == []
    assert SLUG in named(run, "repaired")
    assert SLUG not in named(run, "discarded")


@pytest.mark.parametrize("first", sorted(FIRST_LOOKS))
def test_the_same_finding_a_later_verification_does_not_name_stays_as_left(
        tmp_path, filings, first):
    """The control: the later verification repairs the verifier's own
    finding again and names nothing of the routed one, so it keeps what the
    first verdict decided — its reason and its drop included — and is filed
    unless that verdict judged it not worth filing."""
    run = run_of(tmp_path, f"unnamed-{first}", [
        FIRST_LOOKS[first], verdict(repair=[UNRELATED]), PASS])
    assert run.state["repair_pass_count"] == 2
    entry = left_entry(run, SLUG)
    assert later_moves(run) == []
    dropped = first == "judged not worth filing"
    assert entry["dropped"] is dropped
    assert entry["reason_given"] is (first != "passed over")
    assert filed_once(filings, SLUG) == (0 if dropped else 1)
    assert SLUG in named(run, "discarded" if dropped else "backlog")


# ==========================================================================
# A part of the fix the run refused
# ==========================================================================


def narrow_the_scope(target: Path) -> None:
    """Give a target story-183's narrowed story, which names a directory in
    scope.do_not_modify with a reason — so an extension into it is refused
    until a verdict judges the reason to speak to another concern."""
    path = target / ".harness" / "stories" / f"{STORY_ID}.yaml"
    path.write_text(bounds.DECLARED_STORY, encoding="utf-8")
    conftest.commit_setup(target, "narrow the story's scope for this run")


@pytest.fixture
def frozen_target(tmp_path):
    """A target whose story is the narrowed one."""
    def make(name: str) -> tuple[Path, Path]:
        target, harness = fresh(tmp_path, name)
        narrow_the_scope(target)
        return target, harness
    return make


def reaching(path: str, marker: str) -> dict:
    """A repair of the routed finding reaching `path` with an extension."""
    return inspected.naming_the_slug(
        FOUND, bounds.extending(path, CATEGORY, marker))


#: The fix spans a file no bound applies to and a file under the reasoned
#: entry; the second is refused until a verdict lifts the bound.
REACHABLE = reaching("docs/NOTES.md", "REACHABLE")
FROZEN = reaching(bounds.FROZEN_FILE, "FROZEN")
LIFTED = bounds.judging(FROZEN, bounds.SPEAKS_ELSEWHERE)

#: What the returning verification makes of the fix, by the part each makes.
SECOND_LOOKS = {
    "makes the refused part": verdict(repair=[LIFTED]),
    "makes only the other part": verdict(repair=[REACHABLE]),
    "has the refused part refused again": verdict(repair=[FROZEN]),
}


@pytest.mark.parametrize("second", sorted(SECOND_LOOKS))
def test_a_refused_part_stays_owed_until_a_later_verification_makes_it(
        frozen_target, tmp_path, filings, second):
    """The first verdict's fix spans two files and a bound refuses one of
    them, which leaves the finding with that file owed. Only the run whose
    later verification makes that very file in an accepted entry counts it
    repaired; naming the finding for the other file again, or for the
    refused file in an entry refused again, leaves that file still owed, and
    the finding is filed once, its brief naming the repair still to be made.

    Since #704 naming it for the other file is a verdict asking for another
    part of its fix, so it moves the finding back to acted on, its move
    saying the refused part stays owed, and that part is still owed when the
    run completes. The entry refused again leaves the finding where the first
    refusal left it, on that refusal's reason, and moves nothing."""
    name = f"refused-{second}".replace(" ", "-")
    target, harness = frozen_target(name)
    run = drive(target, harness, tmp_path,
                [verdict(repair=[REACHABLE, FROZEN]), SECOND_LOOKS[second],
                 PASS], name=name)
    assert run.code == 0
    assert run.state["status"] == "completed"
    refusals = inspected.events_of_kind(run, bounds.EXTENSION_REFUSED)
    assert refusals
    if second == "makes the refused part":
        assert accounting(run)["acted_on_slugs"] == [SLUG]
        (back,) = later_moves(run)
        assert "moved from left to acted on" in back
        assert bounds.FROZEN_FILE in back
        assert filed_once(filings, SLUG) == 0
        assert SLUG in named(run, "repaired")
        return
    if second == "makes only the other part":
        (back,) = later_moves(run)
        assert SLUG in back and "moved from left to acted on" in back
        assert bounds.FROZEN_FILE in back
    else:
        entry = left_entry(run, SLUG)
        assert entry["reason"] in {one["message"] for one in refusals}
        assert later_moves(run) == []
    # Since #704 what is owed is recorded as parts, each a file and the kind
    # of fix asked for in it, and the brief names the part.
    assert owed_parts(run, SLUG) == [refused_repair(bounds.FROZEN_FILE)]
    assert filed_once(filings, SLUG) == 1
    assert SLUG in named(run, "backlog")
    assert SLUG not in named(run, "repaired")
    assert still_to_be_made([refused_repair(bounds.FROZEN_FILE)]) in \
        routed_brief(run, SLUG)["body"]


#: What the verification after a decision refused for naming no source asks
#: for of the finding: nothing, the repair of one of the two files the
#: refusal took out of the pass, or the repair of both.
AFTER_A_SOURCELESS_DECISION = {
    "nothing": [],
    "one of its parts": [verdict(repair=[repair_of(FOUND)])],
    "every part": [verdict(repair=[repair_of(FOUND), decided.SIBLING_HALF])],
}


@pytest.mark.parametrize("later", sorted(AFTER_A_SOURCELESS_DECISION))
def test_a_decision_refused_for_naming_no_source_owes_every_part_it_kept_from_being_made(
        tmp_path, filings, later):
    """A decision naming no source is refused and takes every file of its
    fix out of the pass. Since #704 each of those parts is owed, as a part a
    bound refuses is, rather than any later naming counting it as fixed: the
    finding is left owing the repair of each file. Asked for again in one
    file only and made there, it is still owed the other, so it is filed
    once, not named as repaired, and its brief names the part still to be
    made. Asked for again in both and made — the control — it is named as
    repaired and nothing is filed, its move back to acted on said; asked for
    in neither, it is filed owing both, its left entry recording that the
    refusal gave a reason."""
    verdicts = [decided.the_verdict(decided.SOURCELESS["absent"]),
                *AFTER_A_SOURCELESS_DECISION[later], PASS]
    run = run_of(tmp_path, f"sourceless-{later}".replace(" ", "-"), verdicts)
    assert inspected.events_of_kind(run, decided.DECISION_REFUSED)
    both = sorted([refused_repair(repair_of(FOUND)["path"]),
                   refused_repair(decided.SIBLING_HALF["path"])],
                  key=lambda one: one["path"])
    if later == "every part":
        assert accounting(run)["acted_on_slugs"] == [SLUG]
        (back,) = later_moves(run)
        assert SLUG in back and "moved from left to acted on" in back
        assert owed_parts(run, SLUG) == []
        assert filed_once(filings, SLUG) == 0
        assert SLUG in named(run, "repaired")
        return
    if later == "nothing":
        assert left_entry(run, SLUG)["reason_given"] is True
    still = (both if later == "nothing"
             else [refused_repair(decided.SIBLING_HALF["path"])])
    assert owed_parts(run, SLUG) == still
    assert filed_once(filings, SLUG) == 1
    assert SLUG not in named(run, "repaired")
    assert still_to_be_made(still) in routed_brief(run, SLUG)["body"]


# ==========================================================================
# A rejection meeting a refusal or a spent allowance on one verdict
# ==========================================================================

#: What the verification after the rejecting one makes of the finding: a
#: repair carrying no decision, which is the restoring a rejection asks for,
#: or the identical repair under a corrected decision the coordinator accepts.
LATER_DECISIONS = {"without a decision": None,
                   "under a corrected decision": CORRECTED}


def with_decision(entry: dict, decision: dict | None) -> dict:
    """`entry` carrying a copy of `decision`, or as it is where that is
    None."""
    if decision is None:
        return dict(entry)
    return {**entry, DECISION: json.loads(json.dumps(decision))}


@pytest.mark.parametrize("later", sorted(LATER_DECISIONS))
def test_a_rejection_beside_a_refused_part_is_answered_only_under_a_decision(
        frozen_target, tmp_path, filings, later):
    """The verification a decided repair returns to rejects the decision,
    and on that same verdict a bound refuses the part of the fix reaching a
    frozen file, which leaves the finding by the refusal. The verification
    after it makes that very part. Made with no decision, the finding stays
    left — the refused part is made, but only a decision answers the
    rejection — and is filed once and named among the findings sent to the
    backlog. The control is the identical repair under a corrected decision:
    the finding is acted on, its move back says it was repaired under a
    corrected decision and made the refused file, and nothing is filed."""
    name = f"rejected-and-refused-{later}".replace(" ", "-")
    target, harness = frozen_target(name)
    run = drive(target, harness, tmp_path, [
        verdict(repair=[with_decision(REACHABLE, CHOSEN)]),
        verdict(repair=[REACHABLE, FROZEN], reject={SLUG: REJECTION_REASON}),
        verdict(repair=[with_decision(LIFTED, LATER_DECISIONS[later])]),
        PASS], name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["repair_pass_count"] == 3
    assert inspected.events_of_kind(run, bounds.EXTENSION_REFUSED)
    assert len(inspected.events_of_kind(run, DECISION_REJECTED)) == 1
    out, *back = later_moves(run)
    assert SLUG in out and "moved from acted on to left" in out
    if LATER_DECISIONS[later] is None:
        entry = left_entry(run, SLUG)
        assert entry["decision_rejected"] is True
        assert back == []
        assert accounting(run)["remainder_slugs"] == [SLUG]
        assert filed_once(filings, SLUG) == 1
        assert SLUG in named(run, "backlog")
    else:
        (back,) = back
        assert SLUG in back and "moved from left to acted on" in back
        assert "corrected decision" in back
        assert bounds.FROZEN_FILE in back
        assert accounting(run)["acted_on_slugs"] == [SLUG]
        assert filed_once(filings, SLUG) == 0
        assert SLUG in named(run, "repaired")


@pytest.mark.parametrize("later", sorted(LATER_DECISIONS))
def test_a_rejection_beside_a_spent_allowance_is_answered_only_under_a_decision(
        tmp_path, filings, later):
    """The verification a decided repair returns to rejects the decision,
    and on that same verdict asks for a correction of the finding that the
    spent correction allowance abandons — beside a repair of its own, which
    routes a pass so there is a later verification. That one repairs the
    finding again. With no decision the finding stays left as abandoned, is
    filed once and named among the findings abandoned. Under a corrected
    decision — the control — the rejection is answered and the finding is
    acted on again; but since #704 the correction the spent allowance kept
    from being made is still owed, because asking for the repair is asking
    for another part of the fix, so the finding is filed once as never
    started, not named as repaired, and its brief names the correction."""
    run = run_of(tmp_path, f"rejected-and-abandoned-{later}", [
        verdict(correct=[correction_of(FOUND)]),
        verdict(repair=[repair_of(FOUND, CHOSEN)]),
        verdict(correct=[correction_of(FOUND)], repair=[UNRELATED],
                reject={SLUG: REJECTION_REASON}),
        verdict(repair=[repair_of(FOUND, LATER_DECISIONS[later])]),
        PASS], corrections=1)
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 3
    assert len(inspected.events_of_kind(run, DECISION_REJECTED)) == 1
    out, *back = later_moves(run)
    assert SLUG in out and "moved from acted on to left" in out
    if LATER_DECISIONS[later] is None:
        entry = left_entry(run, SLUG)
        assert entry["abandoned"] is True
        assert entry["decision_rejected"] is True
        assert back == []
        assert filed_once(filings, SLUG) == 1
        assert SLUG in named(run, "abandoned")
    else:
        (back,) = back
        assert SLUG in back and "corrected decision" in back
        assert accounting(run)["acted_on_slugs"] == [SLUG]
        assert accounting(run)["abandoned_slugs"] == []
        correction = [story_inspection.fix_part(
            correction_of(FOUND)["path"], story_inspection.PART_CORRECTION)]
        assert owed_parts(run, SLUG) == correction
        assert filed_once(filings, SLUG) == 1
        assert named(run, "backlog") == {
            SLUG: story_inspection.NOT_STARTED_GROUND}
        assert SLUG not in named(run, "repaired")
        assert still_to_be_made(correction) in routed_brief(run, SLUG)["body"]


# ==========================================================================
# A finding the checking stage raised itself
# ==========================================================================


def own_left_brief_in_the_queue(run) -> dict:
    (entry,) = [one["payload"] for one in run.queue
                if one["payload"].get("slug") == OWN_SLUG]
    return entry


def test_an_abandoned_finding_of_its_own_is_filed_from_its_classification(
        tmp_path, filings):
    """The verifier asks for a repair of its own finding with no pass left:
    the run leaves it, files it once through the one filing call as a brief
    built from the classification the verifier gave it — its title, its
    slug, its category, severity, confidence and effort — the finding and
    the correction it describes, its path, why the run left it and the
    run's workflow, and names it by its own slug among the findings
    abandoned."""
    run = run_of(tmp_path, "own-abandoned", [
        verdict(repair=[repair_of(FOUND)]), verdict(repair=[OWN])], repairs=1)
    (own,) = own_left(run).values()
    assert own["slug"] == OWN_SLUG
    assert own["abandoned"] is True
    assert own["finding"] == OWN
    assert accounting(run)["acted_on_slugs"] == [SLUG]
    assert accounting(run)["abandoned_slugs"] == []

    assert filed_once(filings, OWN_SLUG) == 1
    brief = own_left_brief_in_the_queue(run)
    for field in ("title", "slug", "category", "severity", "confidence",
                  "effort"):
        assert brief[field] == OWN_CLASSIFICATION[field], field
    assert brief["paths"] == [OWN["path"]]
    assert brief["workflow"] == WORKFLOW_NAME
    for words in (OWN["finding"], OWN["correction"], own["abandoned_because"]):
        assert words in brief["body"], words

    assert named(run, "abandoned") == {OWN_SLUG: own["abandoned_because"]}
    (filed,) = inspected.filed_events(run)
    assert filed["filed"] == 1
    assert UNCLASSIFIED not in filed["message"]


def raised_in(*paths: str) -> list[dict]:
    """The verifier's own finding raised once in each of `paths` under its one
    slug, each entry in words and at a place of its own."""
    return [{**OWN, "path": path,
             "location": f"{path} - its opening line ({OWN_SLUG})",
             "finding": f"MARKER-RAISED-{number} the count it gives is wrong",
             "correction": f"MARKER-RAISED-FIX-{number} give the count the "
                           f"code gives"}
            for number, path in enumerate(paths)]


SEVERAL_FILES = (inspected.SIBLING_FILE, inspected.CHANGED_FILE,
                 inspected.CHANGED_TEST)
DECLINING_OWN = verdict(decline=[{"slug": OWN_SLUG, "reason": DECLINE_REASON}])

#: Each way a run leaves a finding it raised: the verdicts that raise the
#: entries handed over and leave them, and the passes the run is allowed.
LEAVING_OWN = {
    "corrected, then declined": (
        lambda raised: [verdict(correct=raised), DECLINING_OWN], {}),
    "corrections spent": (
        lambda raised: [verdict(correct=[correction_of(FOUND)]),
                        verdict(correct=raised)], {"corrections": 1}),
    "repaired, then declined": (
        lambda raised: [verdict(repair=raised), DECLINING_OWN], {}),
    "repairs spent": (
        lambda raised: [verdict(repair=[repair_of(FOUND)]),
                        verdict(repair=raised)], {"repairs": 1}),
    "postponed behind a correction, then declined": (
        lambda raised: [verdict(correct=[correction_of(FOUND)], repair=raised),
                        DECLINING_OWN], {}),
    "raised both ways with both spent": (
        lambda raised: [verdict(correct=[correction_of(FOUND)]),
                        verdict(repair=[repair_of(FOUND)]),
                        verdict(repair=raised[:1], correct=raised[1:])],
        {"corrections": 1, "repairs": 1}),
}


def as_raised(finding: dict) -> list[dict]:
    """The entries a finding the accounting keeps was raised in, as the run
    reads them back: one that held another inside it would differ from the
    entry its verdict wrote."""
    return list(story_inspection.entries_raising(finding))


@pytest.mark.parametrize("left", sorted(LEAVING_OWN))
def test_one_raised_in_several_files_is_filed_as_one_brief_about_all_of_them(
        tmp_path, filings, left):
    """A verdict raises one finding in three files, one entry to each under
    one slug, and the run leaves it. The accounting keeps every entry as the
    verdict wrote it, and one brief is filed: its paths are the files of every
    entry, and it gives each entry's finding and correction once, each finding
    beside the file it is about, and every place it was raised at.

    The control is the same run raising it in the first file alone. Its record
    is that entry and nothing more, and its brief is about that file, opening
    on the finding's words with no file set before them."""
    leaving, allowed = LEAVING_OWN[left]
    raised = raised_in(*SEVERAL_FILES)
    run = run_of(tmp_path, "in-several-files", leaving(raised), **allowed)
    (own,) = own_left(run).values()
    assert own["slug"] == OWN_SLUG
    assert as_raised(own["finding"]) == raised
    assert filed_once(filings, OWN_SLUG) == 1
    brief = own_left_brief_in_the_queue(run)
    assert sorted(brief["paths"]) == sorted(SEVERAL_FILES)
    for one in raised:
        (said,) = [part for part in brief["body"].split("\n\n")
                   if one["finding"] in part]
        assert one["path"] in said, said
        for field in ("finding", "correction", "location"):
            assert brief["body"].count(one[field]) == 1, (field, brief["body"])

    (alone, *_) = raised
    beside = run_of(tmp_path, "in-one-file", leaving([alone]), **allowed)
    (own,) = own_left(beside).values()
    assert own["finding"] == alone
    assert filed_once(filings, OWN_SLUG) == 2
    brief = own_left_brief_in_the_queue(beside)
    assert brief["paths"] == [alone["path"]]
    opening, correcting, *_ = brief["body"].split("\n\n")
    assert opening == alone["finding"]
    assert correcting.endswith(alone["correction"])


def test_a_restatement_of_one_raised_in_several_files_still_names_every_file(
        tmp_path):
    """The verdict that declines it restates it. The restatement replaces the
    title and the words of every entry, and the brief still names every file
    and every place it was raised at. The case above whose repair is declined
    with no restatement is the control for the words that are gone: its brief
    carries them all."""
    raised = raised_in(*SEVERAL_FILES)
    restated = {"title": "MARKER-RESTATED-TITLE Every count is the code's",
                "body": "MARKER-RESTATED-BODY each file gives a count of its own"}
    run = run_of(tmp_path, "restated-in-several-files", [
        verdict(repair=raised),
        verdict(decline=[{"slug": OWN_SLUG, "reason": DECLINE_REASON,
                          "restatement": restated}])])
    brief = own_left_brief_in_the_queue(run)
    assert brief["title"] == restated["title"]
    assert brief["body"].count(restated["body"]) == 1, brief["body"]
    assert sorted(brief["paths"]) == sorted(SEVERAL_FILES)
    for one in raised:
        assert one["location"] in brief["body"], brief["body"]
        for field in ("finding", "correction"):
            assert one[field] not in brief["body"], (field, brief["body"])


#: The two entries of a finding of the verifier's own whose fix reaches a file
#: no bound applies to and one under the story's reasoned entry, which is
#: refused, and what the verification the pass returns to then says of it.
OWN_REACHABLE, OWN_FROZEN = (
    {**bounds.extending(path, CATEGORY, marker),
     "location": f"{path} ({OWN_SLUG})", CLASSIFICATION: OWN_CLASSIFICATION}
    for path, marker in (("docs/NOTES.md", "OWN-REACHABLE"),
                         (bounds.FROZEN_FILE, "OWN-FROZEN")))
AFTER_A_REFUSED_FILE = {
    "says nothing of it": PASS,
    "declines it by name": DECLINING_OWN,
    "asks for the refused file again": verdict(repair=[OWN_FROZEN]),
}


@pytest.mark.parametrize("second", sorted(AFTER_A_REFUSED_FILE))
def test_the_brief_of_one_with_a_refused_file_is_about_that_file(
        frozen_target, tmp_path, filings, second):
    """The verdict raises one finding in two files and a bound refuses the
    second, so the repair pass carries the first alone. Whatever the
    verification that pass returns to says of it, the refused file is the one
    still to be fixed: the one brief filed names it and carries what is wrong
    in it and the correction."""
    name = f"own-refused-{second}".replace(" ", "-")
    target, harness = frozen_target(name)
    run = drive(target, harness, tmp_path,
                [verdict(repair=[OWN_REACHABLE, OWN_FROZEN]),
                 AFTER_A_REFUSED_FILE[second]], name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["repair_pass_count"] == 1
    assert inspected.events_of_kind(run, bounds.EXTENSION_REFUSED)
    assert owed_parts(run, OWN_SLUG) == [refused_repair(bounds.FROZEN_FILE)]
    assert filed_once(filings, OWN_SLUG) == 1
    brief = own_left_brief_in_the_queue(run)
    assert bounds.FROZEN_FILE in brief["paths"]
    for field in ("finding", "correction"):
        assert brief["body"].count(OWN_FROZEN[field]) == 1, brief["body"]


#: The same finding raised again: for the file its pass was let change, in
#: other words, and for a file no earlier verdict raised it in.
OWN_REACHED_AGAIN = {
    **OWN_REACHABLE,
    "finding": "MARKER-OWN-REACHED-AGAIN the rule is still stated the old way",
    "correction": "MARKER-OWN-REACHED-AGAIN-FIX state it as the story left it"}
OWN_THIRD = {**bounds.extending("docs/OTHER.md", CATEGORY, "OWN-THIRD"),
             "location": f"docs/OTHER.md ({OWN_SLUG})",
             CLASSIFICATION: OWN_CLASSIFICATION}

#: Each way a verdict raises the finding for another file while the refused one
#: is owed: the verdict before it, whose refused entry leads in one case and
#: follows in the rest, the verdict itself, and the entries then kept.
RAISED_FOR_ANOTHER_FILE = {
    "the repaired file again": (
        verdict(repair=[OWN_FROZEN, OWN_REACHABLE]),
        verdict(repair=[OWN_REACHED_AGAIN]), [OWN_REACHED_AGAIN, OWN_FROZEN]),
    "a third file": (
        verdict(repair=[OWN_REACHABLE, OWN_FROZEN]),
        verdict(repair=[OWN_THIRD]), [OWN_THIRD, OWN_FROZEN]),
    "the words of the repaired file": (
        verdict(repair=[OWN_REACHABLE, OWN_FROZEN]),
        verdict(correct=[bounds.without_the_field(OWN_REACHED_AGAIN)]),
        [bounds.without_the_field(OWN_REACHED_AGAIN), OWN_FROZEN]),
    "the repair a correction postponed": (
        verdict(correct=[correction_of(FOUND)],
                repair=[OWN_REACHABLE, OWN_FROZEN]),
        verdict(repair=[OWN_REACHABLE]), [OWN_REACHABLE, OWN_FROZEN]),
}


@pytest.mark.parametrize("again", sorted(RAISED_FOR_ANOTHER_FILE))
def test_a_refused_file_stays_in_the_brief_where_another_is_raised_after_it(
        frozen_target, tmp_path, filings, again):
    """The first verdict raises the finding in two files and a bound refuses
    one. The second raises it again for another file, as a verification has
    to where the first verdict also carried a correction, which postponed the
    repair the run could make. The third says nothing.

    The refused file is still the one nobody fixed: since #704 its repair
    is a part of the fix still owed, whatever part the second verdict asked
    for. The run keeps the second verdict's entry and the refused file's,
    each as its verdict wrote it, and the one brief filed names both files
    and gives, once, what is wrong in each and its correction."""
    first, second, kept = RAISED_FOR_ANOTHER_FILE[again]
    name = f"own-raised-for-{again}".replace(" ", "-")
    target, harness = frozen_target(name)
    run = drive(target, harness, tmp_path, [first, second, PASS], name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert inspected.events_of_kind(run, bounds.EXTENSION_REFUSED)
    assert owed_parts(run, OWN_SLUG) == [refused_repair(bounds.FROZEN_FILE)]
    standing = story_inspection.where_findings_stand(
        run.run_dir, inspected.FINDINGS_ARTIFACT)[OWN_SLUG]
    assert as_raised(standing.finding) == kept
    assert filed_once(filings, OWN_SLUG) == 1
    brief = own_left_brief_in_the_queue(run)
    assert sorted(brief["paths"]) == sorted(one["path"] for one in kept)
    for one in kept:
        for field in ("finding", "correction"):
            assert brief["body"].count(one[field]) == 1, (field, brief["body"])


def test_a_blocking_issue_naming_one_with_a_refused_file_replaces_none_of_its_words(
        frozen_target, tmp_path):
    """The verification the pass returns to fails, and its blocking issue
    names the finding by its slug. No entry of that verdict raises it, and the
    pass it returned from carried only the file it was let change, so the
    attempt keeps both entries the first verdict wrote, with the refused file
    owed. The case above, whose second verdict does raise it, is where the
    kept entries change."""
    name = "own-refused-then-blocking"
    target, harness = frozen_target(name)
    run = drive(target, harness, tmp_path,
                [verdict(repair=[OWN_REACHABLE, OWN_FROZEN]),
                 inspected.failing_naming({"slug": OWN_SLUG}), PASS], name=name)
    assert run.code == 0, run.messages
    assert run.state["retry_count"] == 1
    assert owed_parts(run, OWN_SLUG) == [refused_repair(bounds.FROZEN_FILE)]
    standing = story_inspection.where_findings_stand(
        run.run_dir, inspected.FINDINGS_ARTIFACT)[OWN_SLUG]
    assert as_raised(standing.finding) == [OWN_REACHABLE, OWN_FROZEN]


def test_the_same_finding_without_a_classification_is_dropped_with_that_reason(
        tmp_path, filings):
    """The control: identical but for the classification. Nothing is filed
    for it and nothing made up stands in for it: the run's completion line
    counts the drop under that reason, and the report names the finding by
    the key it was followed by — since story-228 under the clause of its own
    for a finding left without a classification rather than among the
    discarded — with what is wrong with its classification and why the run
    left it."""
    run = run_of(tmp_path, "own-unclassified", [
        verdict(repair=[repair_of(FOUND)]), verdict(repair=[UNCLASSIFIED_OWN])],
        repairs=1)
    key = story_inspection.own_finding_key(UNCLASSIFIED_OWN, (SLUG,))
    (own,) = own_left(run).values()
    assert own["slug"] == key
    assert filed_once(filings, OWN_SLUG) == 0
    assert filed_once(filings, key) == 0
    assert [one for one in run.queue
            if one["payload"].get("paths") == [OWN["path"]]] == []
    (filed,) = inspected.filed_events(run)
    assert filed["filed"] == 0
    assert filed["dropped"] == 1
    assert UNCLASSIFIED in filed["message"]
    unclassified = clause(run, "unclassified")
    problem = story_inspection.own_classification_problem(own, {})
    assert problem
    assert f"{key} ({problem}" in unclassified
    assert own["abandoned_because"] in unclassified
    assert named(run, "discarded") == {}
    assert named(run, "abandoned") == {}


def test_a_rejected_decision_on_a_finding_of_its_own_is_filed_like_a_routed_one(
        tmp_path, filings):
    """The verifier's own decided repair, rejected by the verification its
    pass returns to by the slug of its own, is left with the rejection as
    its ground and filed from its classification; the report names it by
    that slug among the findings sent to the backlog. The run whose
    rejection names the finding by its path, matching nothing, is the
    control: nothing of the verifier's own is left or filed there."""
    decided_own = {**OWN, DECISION: dict(CHOSEN)}
    run = run_of(tmp_path, "own-rejected", [
        verdict(repair=[repair_of(FOUND), decided_own]),
        verdict(reject={OWN_SLUG: REJECTION_REASON})])
    own = own_left(run)[OWN_SLUG]
    assert own["decision_rejected"] is True
    assert REJECTION_REASON in own["reason"]
    assert filed_once(filings, OWN_SLUG) == 1
    assert own["reason"] in own_left_brief_in_the_queue(run)["body"]
    assert named(run, "backlog") == {OWN_SLUG: own["reason"]}

    unmatched = run_of(tmp_path, "own-rejected-by-path", [
        verdict(repair=[repair_of(FOUND), decided_own]),
        verdict(reject={OWN["path"]: REJECTION_REASON})])
    assert own_left(unmatched) == {}
    assert filed_once(filings, OWN_SLUG) == 1
    assert inspected.filed_events(unmatched) == []


def test_a_run_that_leaves_none_of_its_own_differs_from_one_that_raised_none_only_by_its_fix(
        tmp_path, filings):
    """The verifier's own finding is repaired within the run. Its events, its
    filing and every routed field of its accounting are then exactly those of
    a run whose second verdict raised no finding of its own at all — no
    record of the checking stage's own findings left, no completion line.
    Since story-228 the fix itself is not silent: the accounting records the
    finding's key among the checking stage's own findings a verdict acted on,
    so a resumed run can tell what a later stretch fixed, and the report
    names that key among the findings repaired within the run and nowhere
    else, leaving every other paragraph of its account as it was. The
    abandoned run above, where the same readers find a left finding, a
    completion line and a brief, is the control."""
    own_fixed = run_of(tmp_path, "own-fixed", [
        verdict(repair=[repair_of(FOUND)]), verdict(repair=[OWN]), PASS],
        repairs=2)
    none_raised = run_of(tmp_path, "none-raised", [
        verdict(repair=[repair_of(FOUND)]), verdict(repair=[repair_of(FOUND)]),
        PASS], repairs=2)
    acted_on_own = story_inspection.OWN_ACTED_ON
    assert "own_left" not in accounting(own_fixed)
    assert acted_on_own not in accounting(none_raised)
    assert set(accounting(own_fixed)) == \
        set(accounting(none_raised)) | {acted_on_own}
    for key, value in accounting(none_raised).items():
        assert accounting(own_fixed)[key] == value, key
    assert [one["slug"] for one in accounting(own_fixed)[acted_on_own]] == \
        [OWN_SLUG]
    assert [one["message"] for one in inspected.accounting_events(own_fixed)] \
        == [one["message"] for one in inspected.accounting_events(none_raised)]
    assert inspected.filed_events(own_fixed) == \
        inspected.filed_events(none_raised) == []

    assert named(own_fixed, "repaired") == \
        {**named(none_raised, "repaired"), OWN_SLUG: ""}

    def beside_the_repaired(run) -> list[str]:
        return [one for one in reported.account_body(report(run))
                if not one.startswith(reported.CLAUSES["repaired"])]

    assert beside_the_repaired(own_fixed) == beside_the_repaired(none_raised)
    assert [one for one in beside_the_repaired(own_fixed) if OWN_SLUG in one] \
        == []
    assert filed_once(filings, OWN_SLUG) == 0


# ==========================================================================
# The rule, driven as a function
# ==========================================================================


#: The file a bound refuses below, and the ground a cause leaves a finding on.
REFUSED_FILE = "docs/refused.md"
GROUND = "MARKER-GROUND what the coordinator recorded about it"


def accounting_dir(tmp_path: Path, name: str, *routed: dict) -> Path:
    """A run directory holding the findings record the accounting reads,
    routing `routed`."""
    run_dir = tmp_path / name
    run_dir.mkdir()
    story_inspection.write_findings(run_dir, inspected.FINDINGS_ARTIFACT, 1,
                                    STORY_ID, ran=True, findings=list(routed))
    return run_dir


def account(run_dir: Path, verdict_: dict, **facts) -> None:
    story_inspection.account_after_verdict(
        run_dir, run_dir / "target", {}, run_dir / "harness", STORY_ID,
        artifact=inspected.FINDINGS_ARTIFACT, attempt=1, verdict=verdict_,
        **facts)


def artifact_of(run_dir: Path) -> dict:
    return json.loads((run_dir / story_inspection.accounting_artifact_file(
        inspected.FINDINGS_ARTIFACT, 1)).read_text(encoding="utf-8"))


def artifact_bytes(run_dir: Path) -> bytes:
    return (run_dir / story_inspection.accounting_artifact_file(
        inspected.FINDINGS_ARTIFACT, 1)).read_bytes()


def accounting_lines(run_dir: Path) -> list[str]:
    """The accounting's lines in the run's events.log, in order, told apart
    by the label every one of them opens with."""
    return [line for line in (run_dir / "events.log").read_text(
        encoding="utf-8").splitlines() if "accounting for the findings" in line]


def test_a_later_verdict_that_changes_nothing_writes_nothing(tmp_path):
    """The first verdict leaves the routed finding; a later one saying
    nothing about it leaves the artifact byte for byte and appends no event.
    The control is the same call with a verdict naming it, which rewrites the
    artifact and appends one event naming the finding, the direction and the
    cause."""
    run_dir = accounting_dir(tmp_path, "nothing-changes", FOUND)
    account(run_dir, PASS)
    before = artifact_bytes(run_dir)
    lines = accounting_lines(run_dir)
    assert artifact_of(run_dir)["remainder_slugs"] == [SLUG]

    account(run_dir, verdict(correct=[correction_of(OTHER_FOUND)]))
    account(run_dir, PASS)
    assert artifact_bytes(run_dir) == before
    assert accounting_lines(run_dir) == lines

    account(run_dir, verdict(repair=[repair_of(FOUND)]))
    assert artifact_bytes(run_dir) != before
    assert artifact_of(run_dir)["acted_on_slugs"] == [SLUG]
    (moved,) = accounting_lines(run_dir)[len(lines):]
    assert SLUG in moved
    assert "moved from left to acted on" in moved
    assert "named in an entry the coordinator accepted" in moved


#: What the verifier says to show the routed finding is no longer there.
ALREADY_FIXED_WORDS = "MARKER-ALREADY-FIXED the line the finding quotes is gone"


def said_already_fixed() -> dict:
    """A verdict declining the routed finding with the verifier's answer that
    it is already fixed."""
    return verdict(decline=[{
        "slug": SLUG, "reason": DECLINE_REASON,
        story_inspection.ALREADY_FIXED_FIELD: ALREADY_FIXED_WORDS}])


def inspection_dir(tmp_path: Path, name: str) -> Path:
    """A run directory whose attempt's inspection routed the finding, with
    the held record every inspection that was made writes beside its findings
    record, empty here — so the run knows the inspection, and that the
    finding is that attempt's own, before any verdict has been accounted."""
    run_dir = accounting_dir(tmp_path, name, FOUND)
    story_inspection.write_held(run_dir, inspected.FINDINGS_ARTIFACT, 1,
                                STORY_ID)
    return run_dir


def where_it_stands(run_dir: Path):
    """Where the routed finding stands, through the run's one reading."""
    return story_inspection.where_findings_stand(
        run_dir, inspected.FINDINGS_ARTIFACT)[SLUG]


def test_an_already_fixed_the_first_asking_refused_stays_refused_only_on_the_same_verdict(
        tmp_path):
    """The attempt's first verdict says the finding its inspection has just
    routed is already fixed, and the accounting refuses the answer: the
    finding stands left, its entry recording the answer as one that could
    not be read. The coordinator's word on which verdict is the first is not
    given, so the accounting tells the first from the decisions record's
    absence.

    Asked about the same verdict a second time, as the coordinator asks on
    meeting a spent allowance, and again without that word, the accounting
    still refuses it, though the record the first asking wrote is now there.
    Its control is the same verdict accounted again as a later verdict of
    the attempt, one a pass returned to, which judges a tree a stage has
    changed since the inspection read it: the answer is used and the finding
    stands already fixed, with the verifier's words and nothing recorded as
    unreadable. Before the refusal was confined to the second asking, that
    later verdict was refused too, because the first asking's entry already
    recorded the answer as unreadable. The whole-run case
    test_already_fixed_refused_on_the_first_verdict_is_used_when_a_later_verdict_says_it,
    in tests/test_everything_a_run_found_is_fixed_dropped_or_filed_once.py,
    drives the same order through a run."""
    unusable = story_inspection.ALREADY_FIXED_FIELD

    asked_again = inspection_dir(tmp_path, "asked-again")
    assert where_it_stands(asked_again).state == story_inspection.FOUND
    account(asked_again, said_already_fixed())
    refused = where_it_stands(asked_again)
    assert refused.state == story_inspection.LEFT, refused
    assert unusable in refused.entry["unreadable"], refused.entry
    account(asked_again, said_already_fixed(), again=True)
    still = where_it_stands(asked_again)
    assert still.state == story_inspection.LEFT, still
    assert unusable in still.entry["unreadable"], still.entry

    later = inspection_dir(tmp_path, "a-later-verdict")
    account(later, said_already_fixed())
    assert unusable in where_it_stands(later).entry["unreadable"]
    account(later, said_already_fixed(), first_of_attempt=False)
    used = where_it_stands(later)
    assert used.state == story_inspection.ALREADY_FIXED, used
    assert used.entry[unusable] == ALREADY_FIXED_WORDS
    assert unusable not in (used.entry.get("unreadable") or ()), used.entry


#: Each cause a verdict can leave a finding on, as the facts the coordinator
#: hands the accounting and the verdict it hands them beside.
CAUSES = {
    "refused for a bound": (
        verdict(decline=[{"slug": SLUG, "reason": GROUND}]),
        {"refused_slugs": (SLUG,), "refused_files": {SLUG: [REFUSED_FILE]}}),
    "a spent allowance": (
        verdict(repair=[repair_of(FOUND)]), {"abandoned": {SLUG: GROUND}}),
    "a rejected decision": (
        verdict(reject={SLUG: GROUND}), {"rejected": {SLUG: GROUND}}),
    "a declined postponed repair": (
        verdict(decline=[{"slug": SLUG, "reason": GROUND}]),
        {"postponed": (SLUG,)}),
}


@pytest.mark.parametrize("cause", sorted(CAUSES))
def test_both_writers_record_a_left_finding_alike(tmp_path, cause):
    """A finding left on the first verdict of an attempt and the same finding
    left by the same cause on a later verdict, after the first acted on it,
    carry the same entry field for field — whether a decision was rejected
    included, explicitly on both — but for what is owed of the fix: the later
    one owes, beside every part the first owes, each part the verdict that
    acted on it asked for and no stage started, which leaving it does not
    settle (#704). The later path's move is said in an event naming the
    cause."""
    leaving, facts = CAUSES[cause]
    first = accounting_dir(tmp_path, "left-first", FOUND)
    account(first, leaving, **facts)
    later = accounting_dir(tmp_path, "left-later", FOUND)
    account(later, verdict(repair=[repair_of(FOUND)]))
    assert artifact_of(later)["acted_on_slugs"] == [SLUG]
    (unstarted,) = artifact_of(later)[story_inspection.NOT_STARTED]
    asked = unstarted[story_inspection.OWED_FIELD]
    assert asked
    account(later, leaving, **facts)

    (written_first,) = artifact_of(first)["declined"]
    (written_later,) = artifact_of(later)["declined"]

    def apart_from_owed(entry: dict) -> dict:
        return {name: value for name, value in entry.items()
                if name != story_inspection.OWED_FIELD}

    assert apart_from_owed(written_first) == apart_from_owed(written_later)
    assert written_later[story_inspection.OWED_FIELD] == \
        story_inspection.sorted_parts(
            [*written_first[story_inspection.OWED_FIELD], *asked])
    # What is owed is #704's, in place of story-221's `refused_files`: every
    # part of the fix nobody made, each a file and the kind of fix asked for
    # in it.
    for field in (story_inspection.OWED_FIELD, "decision_rejected"):
        assert field in written_first, field
    (moved,) = accounting_lines(later)[1:]
    assert SLUG in moved and "moved from acted on to left" in moved


def entry_of(run_dir: Path, key: str) -> dict | None:
    """What the accounting records of one finding, routed or the checking
    stage's own: its left entry, or None where it stands acted on."""
    recorded = artifact_of(run_dir)
    for entry in list(recorded["declined"]) + list(recorded.get("own_left", ())):
        if entry["slug"] == key:
            return {name: value for name, value in entry.items()
                    if name not in ("slug", "finding")}
    return None


def test_one_rule_decides_a_routed_finding_and_one_of_the_checking_stages_own(
        tmp_path):
    """The same verdicts, naming a routed finding and a finding of the
    checking stage's own side by side and handing the accounting the same
    facts about each, leave and bring back both at the same steps with the
    same entries: acted on under a decision, left by its rejection, still
    left by a repair carrying no decision, back under a corrected decision,
    left again with a file a bound refused owed, and back once that file is
    made. Each owes the parts its own entries asked for and no stage started
    (#704), so the routed finding's file and the checking stage's own stand
    for each other where the two entries are compared."""
    run_dir = accounting_dir(tmp_path, "both-kinds", FOUND)
    own_key = OWN_SLUG
    owns = {"own_findings": {own_key: OWN}}
    routed_file, own_file = repair_of(FOUND)["path"], OWN["path"]
    assert routed_file != own_file

    def as_routed(entry):
        """The checking stage's own entry with its file read as the routed
        finding's, so the two entries compare part for part."""
        if entry is None:
            return None
        owed = [{**part, "path": routed_file if part["path"] == own_file
                 else part["path"]}
                for part in entry[story_inspection.OWED_FIELD]]
        return {**entry,
                story_inspection.OWED_FIELD: story_inspection.sorted_parts(owed)}

    def both(decision=None, path=None):
        routed, own = repair_of(FOUND, decision), dict(OWN)
        own.pop(DECISION, None)
        if decision is not None:
            own[DECISION] = json.loads(json.dumps(decision))
        if path is not None:
            routed, own = {**routed, "path": path}, {**own, "path": path}
        return verdict(repair=[routed, own])

    keys = (SLUG, own_key)
    steps = [
        (both(CHOSEN), {"decided": keys}, None),
        (verdict(reject={SLUG: GROUND, own_key: GROUND}),
         {"rejected": {SLUG: GROUND, own_key: GROUND}}, True),
        (both(), {}, True),
        (both(CORRECTED), {"decided": keys}, None),
        (verdict(), {"refused_slugs": keys,
                     "refused_files": {key: [REFUSED_FILE] for key in keys}},
         True),
        (both(path=REFUSED_FILE), {}, None),
    ]
    for number, (step, facts, left) in enumerate(steps, start=1):
        account(run_dir, step, **owns, **facts)
        routed, own = entry_of(run_dir, SLUG), entry_of(run_dir, own_key)
        assert routed == as_routed(own), (number, routed, own)
        assert (routed is not None) is bool(left), (number, routed)


#: Each cause that can leave a finding on the very verdict that rejects its
#: decision: the verdict as the coordinator hands it over, the facts beside
#: the rejection, and the file a later repair must make where a bound refused
#: one.
BESIDE_A_REJECTION = {
    "a part refused for a bound": (
        verdict(decline=[{"slug": SLUG, "reason": GROUND}],
                reject={SLUG: GROUND}),
        {"refused_slugs": (SLUG,), "refused_files": {SLUG: [REFUSED_FILE]}},
        REFUSED_FILE),
    "a decision refused for naming no source": (
        verdict(decline=[{"slug": SLUG, "reason": GROUND}],
                reject={SLUG: GROUND}),
        {"refused_slugs": (SLUG,)}, None),
    "a spent allowance": (
        verdict(repair=[repair_of(FOUND)], reject={SLUG: GROUND}),
        {"abandoned": {SLUG: GROUND}}, None),
}


@pytest.mark.parametrize("later", sorted(LATER_DECISIONS))
@pytest.mark.parametrize("cause", sorted(BESIDE_A_REJECTION))
def test_the_left_entry_records_a_rejection_whichever_cause_left_it(
        tmp_path, cause, later):
    """A decided repair is acted on, and the next verdict rejects its
    decision while a refusal or a spent allowance leaves it too. Whichever
    cause the rule reads first, the entry records the rejection. The verdict
    after that names the finding in an accepted repair, making any refused
    file as well. With no decision it changes nothing and writes nothing;
    the control, the same repair under an accepted decision, brings it back
    and says so."""
    rejecting_verdict, facts, owed = BESIDE_A_REJECTION[cause]
    run_dir = accounting_dir(tmp_path, "beside-a-rejection", FOUND)
    account(run_dir, verdict(repair=[repair_of(FOUND, CHOSEN)]),
            decided=(SLUG,))
    assert entry_of(run_dir, SLUG) is None
    account(run_dir, rejecting_verdict, rejected={SLUG: GROUND}, **facts)
    assert entry_of(run_dir, SLUG)["decision_rejected"] is True

    decision = LATER_DECISIONS[later]
    repair = repair_of(FOUND, decision)
    if owed:
        repair = {**repair, "path": owed}
    before, lines = artifact_bytes(run_dir), accounting_lines(run_dir)
    account(run_dir, verdict(repair=[repair]),
            decided=(SLUG,) if decision else ())
    if decision is None:
        assert artifact_bytes(run_dir) == before
        assert accounting_lines(run_dir) == lines
        assert entry_of(run_dir, SLUG)["decision_rejected"] is True
    else:
        assert entry_of(run_dir, SLUG) is None
        (back,) = accounting_lines(run_dir)[len(lines):]
        assert SLUG in back and "moved from left to acted on" in back


# ==========================================================================
# The verifier prompts this harness ships
# ==========================================================================


def repair_slot(text: str) -> str:
    return decided.repair_slot_paragraph(text)


def repairable_passage(text: str) -> str:
    return paragraph_containing(text, REPAIRABLE_PHRASE)


#: The passage the inspection's findings are rendered beneath, found by the
#: sentence this story wrote into it.
LATER_NAMING = "On a returning verification, naming a finding"


def inspection_passage(text: str) -> str:
    return paragraph_containing(text, LATER_NAMING)


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_says_what_each_response_to_a_rejection_does(name):
    """Restoring alone leaves the finding for the backlog; repairing it again
    under a corrected decision counts it as acted on; a repair naming it with
    no decision is the restoring and not a fresh repair."""
    slot = repair_slot(shipped_prompt_texts()[name])
    leaves = sentence_carrying(slot, "leaves the finding, routed or")
    assert "with the rejection as its ground" in leaves
    responses = sentence_carrying(slot, "Restoring alone leaves the finding")
    assert "filed as a brief" in responses
    assert "corrected choice" in responses
    assert f"`{DECISION}`" in responses
    assert "counts it as acted on" in responses
    assert "with no decision is read as the restoring" in responses


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_says_every_postponed_repair_must_be_answered(name):
    """The returning verification answers each postponed repair by asking
    for it again or declining it by name, and one left unanswered sends it
    back once, after which it is declined without a reason and filed."""
    passage = repairable_passage(shipped_prompt_texts()[name])
    answer = sentence_carrying(passage, "must answer each of them")
    assert "deferred_repairable_findings" in answer
    assert "ask for it again" in answer
    assert "decline it by name in declined_findings" in answer
    unanswered = sentence_carrying(passage, "sent back once")
    assert "leaves one unanswered" in unanswered
    assert "treated as declined without a reason" in unanswered
    assert "deferred rather than lost" not in passage


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_asks_every_finding_of_its_own_for_a_slug_and_a_classification(
        name):
    """Every finding the verifier raises itself, decided or not, names a slug
    of its own and carries the classification a brief needs, and the prompt
    says why: one the run leaves is filed from those words, and one left
    without them is dropped. Since story-228 the slug and the classification
    are two sentences, with the rule the slug is derived by between them, so
    each is read by its own words."""
    passage = repairable_passage(shipped_prompt_texts()[name])
    own = sentence_carrying(passage, "Every finding you raise yourself")
    assert "decided or not" in own
    assert "a slug of your own" in own
    classified = sentence_carrying(passage, f"`{CLASSIFICATION}`")
    for judgement in ("title", "category", "severity", "confidence", "effort"):
        assert judgement in classified, judgement
    assert "filed as a brief from those words" in classified
    assert "dropped rather than filed" in classified


@pytest.mark.parametrize("name", sorted(shipped_prompt_texts()))
def test_each_prompt_says_a_later_naming_counts(name):
    """On a returning verification, naming a finding counts even where an
    earlier verdict left it; since #704 every part of its fix an earlier
    verdict asked for and nobody made — a refused one among them — stays owed
    until that very part is asked for again and started; a finding left
    unnamed keeps what was decided."""
    passage = inspection_passage(shipped_prompt_texts()[name])
    later = sentence_carrying(passage, LATER_NAMING)
    assert "counts even where an earlier verdict left it" in later
    assert "every part of its fix an earlier verdict asked" in later
    assert "stays owed until an entry asks for that very part again" in later
    assert "keeps what was decided before" in later
    filed = sentence_carrying(passage, "after your verdict")
    assert "the latest verification of this attempt to deal with it left" in filed


# ==========================================================================
# The schemas this harness ships
# ==========================================================================

#: The judgements a classification carries in a brief's own vocabulary: those
#: the coordinator holds a classification to before filing it, read off the
#: coordinator rather than listed here.
VOCABULARY = story_inspection._CLASSIFIED_BY_VOCABULARY


def finding_items() -> dict:
    """The entries of a verdict a finding may be raised in, by field: the two
    kinds acted on, and, since story-309, the declined entry that raises one
    only to leave it."""
    properties = VERDICT_SCHEMA["properties"]
    return {field: properties[field]["items"]
            for field in ("correctable_findings", "repairable_findings",
                          "declined_findings")}


def vocabulary_differences(classification: dict, brief: dict) -> list[str]:
    """Each judgement whose declared values the classification and the brief
    schema do not agree on."""
    assert VOCABULARY, "the coordinator holds a classification to no judgement"
    return [name for name in VOCABULARY
            if classification["properties"][name].get("enum")
            != brief["properties"][name].get("enum")
            or classification["properties"][name].get("type")
            != brief["properties"][name].get("type")]


@pytest.mark.parametrize("field", sorted(finding_items()))
def test_a_finding_may_carry_a_classification_in_a_briefs_vocabulary(field):
    """Optional on the finding, which requires what it required, and no
    property of it required either: an incomplete one costs the brief, never
    the verdict. Its slug and title, which are filed as the brief's, are
    typed as a brief types them, and each judgement the coordinator holds to a
    brief's vocabulary is declared exactly as a brief declares it."""
    item = finding_items()[field]
    classification = item["properties"][CLASSIFICATION]
    assert CLASSIFICATION not in item.get("required", [])
    assert not classification.get("required")
    for name in ("slug", "title"):
        assert classification["properties"][name]["type"] == \
            BRIEF_SCHEMA["properties"][name]["type"], name
    assert vocabulary_differences(classification, BRIEF_SCHEMA) == []


def test_the_vocabulary_comparison_reports_a_value_the_brief_does_not_declare():
    """Control for the equality above: the same comparison against a copy of
    the brief schema with one category added reports the category."""
    classification = finding_items()["repairable_findings"]["properties"][
        CLASSIFICATION]
    widened = json.loads(json.dumps(BRIEF_SCHEMA))
    widened["properties"]["category"]["enum"].append("a-category-of-no-brief")
    assert vocabulary_differences(classification, widened) == ["category"]


def test_a_verdict_carrying_a_classification_validates_with_or_without_one():
    """Every verdict built above, and the same verdict with an incomplete
    classification, validates — while one carrying a judgement outside the
    vocabulary is refused as malformed."""
    for built in (verdict(repair=[OWN]), verdict(repair=[UNCLASSIFIED_OWN]),
                  verdict(correct=[OWN]), BOTH_KINDS,
                  verdict(repair=[{**OWN, CLASSIFICATION: {"slug": OWN_SLUG}}])):
        assert schema_validator.validate(built, VERDICT_SCHEMA) == []
    outside = {**OWN, CLASSIFICATION: {**OWN_CLASSIFICATION,
                                       "severity": "the highest"}}
    assert schema_validator.validate(verdict(repair=[outside]), VERDICT_SCHEMA)


def description(*path: str, schema: dict = VERDICT_SCHEMA) -> str:
    node = schema
    for key in path:
        node = node[key]
    return flowed(node["description"])


def test_the_verdict_schema_states_the_rule_where_each_field_is_described():
    """The rejection says a finding comes back only under a decision and a
    repair with none is the restoring; the decision and its source say a
    refused decision's finding is left and filed at the run's completion;
    the declined findings say the latest verification decides, a later naming
    counts, every part of a fix stays owed until the stage that makes it
    starts, and a postponed repair is declined by naming it there or sent
    back once. Since #704 a refused decision's parts are owed like any other,
    so no later naming alone decides it, and what the declined findings say
    of a naming is said of the run rather than of the attempt."""
    properties = VERDICT_SCHEMA["properties"]
    rejected = description("properties", REJECTED)
    assert "comes back only under a decision" in rejected
    assert "read as the restoring" in rejected
    assert "routed to this story or raised by you" in rejected
    reason = flowed(properties[REJECTED]["items"]["properties"]["reason"][
        "description"])
    assert "unless a later repair in the same attempt names it" in reason
    item = properties["repairable_findings"]["items"]["properties"]
    for said in (flowed(item[DECISION]["description"]),
                 flowed(item[DECISION]["properties"]["source"]["description"])):
        assert "refused by the coordinator" in said
        assert "filed at the run's completion" in said
    declined = description("properties", "declined_findings")
    # Since story-228 the latest verification to decline a finding decides
    # it, as the latest to name it in an accepted entry does, so the rule is
    # stated of the decline.
    assert "the latest verification to decline a finding by name" in declined
    assert "decides what became of it" in declined
    assert "even where an earlier verdict of the run left it" in declined
    assert "every part of its fix any verdict asked for" in declined
    assert "stays owed until the stage that makes that part starts" in declined
    assert "sends that verification back once" in declined


def test_the_correction_record_says_each_postponed_repair_must_be_answered():
    deferred = flowed(CORRECTION_SCHEMA["properties"][
        story_coordinator.DEFERRED_REPAIRABLE_FINDINGS]["description"])
    assert "must answer every repair it carries" in deferred
    assert "sent back once" in deferred
    assert "treated as declined without a reason, never escalated" in deferred


def test_the_self_route_record_declares_the_new_cause_and_what_it_is():
    failure = SELF_ROUTE_SCHEMA["properties"]["failure"]
    assert UNANSWERED in failure["enum"]
    said = flowed(failure["description"])
    assert UNANSWERED in said
    assert "sent back once and never escalates" in said


def shipped_texts() -> dict[str, str]:
    """Every prompt template and every schema this repository ships, by
    path, flowed — the texts a stage, a schema's reader or a developer meets
    the rule in."""
    found = sorted((REPO_ROOT / "prompts").glob("*.md")) \
        + sorted((REPO_ROOT / "schemas").glob("*.json"))
    return {path.relative_to(REPO_ROOT).as_posix():
            flowed(path.read_text(encoding="utf-8")) for path in found}


# ==========================================================================
# The workflows and the standard this harness ships
# ==========================================================================


def shipped_checking_stages() -> dict[str, dict]:
    """The stage declaring an inspection in each workflow this repository
    ships, by workflow — the stage the passes and the send-back belong to.
    Found through the declarations rather than named."""
    found = {}
    for path in sorted((REPO_ROOT / "workflows").glob("*.json")):
        stages = json.loads(path.read_text(encoding="utf-8"))["stages"]
        (stage,) = [one for one in stages if one.get("inspection")]
        found[path.stem] = stage
    return found


@pytest.mark.parametrize("name", sorted(shipped_checking_stages()))
def test_each_pass_declares_a_budget_with_a_reason_beside_it(name):
    """Both passes are declared, each with a budget and a reason beside it.
    No number is held here: the budgets are configured values. What the
    reason says is not read: since story-281 no test holds its wording."""
    stage = shipped_checking_stages()[name]
    for kind in ("correction_pass", "repair_pass"):
        declaration = stage[kind]
        assert "budget" in declaration, (name, kind)
        reason = declaration.get("budget" + REASON_SUFFIX, "")
        assert str(reason).strip(), (name, kind)


@pytest.mark.parametrize("name", sorted(shipped_checking_stages()))
def test_the_checking_stage_declares_a_send_back_budget_of_its_own(name):
    """The checking stage splits its re-run budget, so a send-back spends the
    record-keeping half and never the re-run kept for a crashed invocation,
    and a reason sits beside the send-back budget."""
    stage = shipped_checking_stages()[name]
    assert BOOKKEEPING_KEY in stage
    assert BUDGET_KEY in stage
    reason = stage.get(BOOKKEEPING_KEY + REASON_SUFFIX, "")
    assert str(reason).strip(), name


def test_the_testing_standard_says_no_test_pins_a_configurable_value():
    """The rule covers every value declared outside a test and not
    configuration alone — a configurable value is one declared value among
    the rest — and keeps the guidance it carried before story-237 widened it,
    with the sentence that widening added: read the value where it is
    declared or supply one's own in a fixture and assert the behaviour it
    governs, hold a comparison against an older revision to the story that
    made the change rather than to the current file, and rewrite a copy a
    change breaks to accept any value rather than retyping it. The standard is
    read as the stages receive it, from the directory the configuration names,
    and the guidance is the guidance the module stating story-237's criteria
    declares, so rewording it is one edit. The rule as it stood before opened
    "No test pins a configurable value" and named configuration alone, so a
    standard reading that way has no sentence carrying the widened opening and
    no sentence saying what a declared value is."""
    standard = flowed(repository_testing_standard())
    rule = sentence_carrying(standard, COPY_RULE_OPENING)
    assert rule
    declared = sentence_carrying(standard, DECLARED_VALUE)
    for declaration in DECLARATIONS:
        assert declaration in declared, (declaration, declared)
    for opening, claims in GUIDANCE.items():
        carrying = sentence_carrying(standard, opening)
        for claim in claims:
            assert claim in carrying, (opening, claim, carrying)
