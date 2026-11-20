"""story-238 validation: a reviewer's judgement on a finding it leaves reaches
the filed brief and outlives the run.

When the verification at the end of a run decides not to fix a problem the
run's own inspection found in the change, it says why. Until this story that
reasoning stayed in the run's working folder, which is deleted when the story
is cleaned up, and the problem reached the backlog in the words of the agent
that first reported it — so a developer triaging the backlog could not tell a
report nobody examined from one a reviewer confirmed, corrected or disagreed
with, and a reviewer who found a report simply wrong had no honest way to keep
it out of the backlog.

What this module holds is the change. A brief filed for a problem a
verification looked at closes with what that verification made of it, and
carries the verification's restatement where it gave one, under the key the
problem always had. A verification can drop a report it found wrong on the
evidence: nothing is filed, and the drop is named wherever a run reports its
drops. A drop asked for in empty words drops nothing and is said to have been
asked for. And at completion every judgement is appended to a log the story
commits, so it is still there after the run's folder is gone. What it leaves
alone is held too: a problem about a file beside the change is filed exactly
as the Inspector wrote it, and nothing about which stage runs, how often, or
how the run ends depends on what a verification says here.

The subjects, in the order the criteria state them:

  * **the closing passage** — a routed finding left by a verification is filed
    with that verification's reason, or with the record that it gave none, or
    with the coordinator's ground for leaving it, and the latest declining
    verdict is the one whose words it carries;
  * **a finding beside the change** is filed with the Inspector's body;
  * **a restatement** replaces the Inspector's title and body and keeps the
    sentence saying the harness supplied the workflow where it did, and the
    key each brief is filed under — derived here from both payloads — is one
    key;
  * **the drop as wrong**, of a routed finding and of one of the checking
    stage's own, files nothing and is named on its own ground, apart from the
    drop as not worth filing;
  * **a drop field or a restatement that cannot be read** drops and restates
    nothing, and is said in the accounting, its line, the report and the brief;
  * **the judgement log** holds one record per finding the verifications left,
    with the finding as written wherever nothing else will hold it, is carried
    by the completion commit and outlives the run directory, holds nothing for
    a finding beside the change, and is not written by a run that left nothing;
  * **the completion report** speaks of the judgement log only for a run that
    appends to it, as records appended as the run completes;
  * **a log that cannot be written** costs the records and nothing else;
  * **a record is the verification's decision**: a finding the filing's brief
    cap drops after the completion commit keeps the judgement of one it files;
  * **the judgement values** each history declaration lists are the values
    the inspection module states once, as they read and in their order;
  * **the latest verdict decides** the new fields as it decides a reason, and
    the amendment event names a move into, out of or between the two drops,
    and a drop a later decline asks for without words;
  * **a drop on an attempt before the last** keeps the finding as the
    Inspector wrote it, and where two attempts drop one finding the latest
    drop is the one counted, named and kept;
  * **a drop a later attempt's fix outranks** — since story-251, a finding
    one attempt's verdict dropped and the next attempt's fixed, routed or of
    the checking stage's own, is named among the repaired, keeps no drop
    record and is counted as no drop, and so is a routed finding one stretch
    of a resumed run dropped and the stretch after the resume fixed, while a
    drop made after every fix of a finding still stands;
  * **one derivation of the dropped set**, read alike by the accounting
    artifact, the inspection-accounted line and the filing;
  * **one classification of every left finding**: the filing line, the
    completion report and the judgement log agree on each of the checking
    stage's own findings, and the report groups the left findings as the log
    does;
  * **a resumed run** files nothing an earlier entry dropped as wrong, and an
    accounting written before this story reads as carrying none of its fields;
  * **a verdict carrying none of the new fields** is accounted, filed and
    reported as before apart from the passage, and nothing routes on them;
  * **the shipped texts**: both verifier prompts, in the same words; the
    verdict schema; the assistant's prompt; the history declaration.

Every absence asserted here carries a demonstration that it can fail:

  * "a finding beside the change carries no passage" sits beside the routed
    finding of the same run, filed by the same call, which carries one;
  * "a dropped finding is in no queue and no filing call" sits beside a
    finding of the same run the verdict left, which is in both;
  * "nothing could not be read" in a worded drop's run is the control for the
    runs whose drop field was blank, where the same readings find it, and the
    other way round;
  * "no record for a finding beside the change", and "no record at all for a
    run that left nothing", sit beside a record the same reading finds for a
    left finding;
  * "a judgement log that could not be written changed nothing" compares the
    run with one whose log was written;
  * "a run under a roomy cap names no drop past it" is the control for the
    capped run's line naming one;
  * "no history declaration's list of judgement values has drifted" sits
    beside lists drifted each way, which the same reading reports;
  * "a dropped finding is in no queue and no filing call", on an earlier
    attempt or twice over, sits beside the finding the last attempt left,
    which each of those runs files;
  * "the later drop's record carries none of the earlier drop's words" sits
    beside the run whose earlier drop is the only one, where those words are
    the record's;
  * "a finding dropped and then fixed is named as no drop, keeps no record
    and is filed nowhere", across two attempts or across a resume, sits
    beside the same finding fixed and then dropped, which the same readings
    find dropped, recorded and still filed nowhere, and beside the third
    finding each run files;
  * "a later decline saying the same again writes nothing" sits beside later
    declines that move the drop, or newly ask for one without words, which
    each write a line;
  * "a worded drop's amendment says nothing could not be read" sits beside
    the same amendment without the words, which says it;
  * "a restated brief whose finding named its workflow carries no sentence
    saying the workflow was supplied" sits beside the restated brief whose
    workflow was supplied, which carries it;
  * "the report of a run that appends no judgement does not speak of the
    judgement log" sits beside the report of the run that declines the same
    finding, which does;
  * "the readings of the dropped set agree" is run over a set of entries the
    readings before this story disagreed about, and the disagreement is
    shown;
  * "an older accounting carries none of the new fields" sits beside the same
    artifact carrying them, which the same readers read;
  * "no shipped text says not_worth_filing is the only drop" plants each
    superseded wording back and the same reading reports it.

The runs go through the drivers and verdict builders the sibling finding
modules share — `test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it`'s
fresh target and harness per run, its checking workflow and verdicts,
`test_what_became_of_a_finding_is_true_on_every_path`'s driver for a run whose
inspection reads differently on each attempt, and the inspection module's
fake Inspector and stage runner — so every stage,
artifact, category and workflow name is read off those fixtures. The prompts,
the schemas and the assistant's prompt are what this harness ships and are
read here as the subject, through the readers the sibling modules already
share rather than through a path joined here — so the live-artifact scan in
`tests/test_baseline_honesty.py`, which reports a module joining such a path
itself, does not report this one, and the declaration held equal to that scan
does not list it, as it does not list the sibling modules whose readers these
are. Nothing here reads this repository's history. The judgement log is
located through the history declaration and never by a filename. Nothing here
reaches a model: the inspection module's guard on `agent_runner.run_agent` is
installed for every test.
"""

from __future__ import annotations

import inspect
import json
import shutil
from pathlib import Path

import pytest

import harness_config
import inspection
import outbox
import schema_validator
import story_brief
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    DECLINED,
    DEFAULT_OPENING,
    PERMITTED_DIVERGENCE_PHRASES,
    REASON,
    VERDICT_SCHEMA,
    flowed,
    paragraph_containing,
    sentences,
    slot_paragraph,
    verifier_prompts,
    what_was_filed,
)
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    SLUG as SLUG_FIELD,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_every_story_and_brief_opens_in_plain_english import assist_prompt
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)

STORY_ID = inspected.STORY_ID
ARTIFACT = inspected.FINDINGS_ARTIFACT
PASS = inspected.PASS

verdict = fixed.verdict
repair_of = fixed.repair_of

# ==========================================================================
# The fields, the words, the findings
# ==========================================================================

#: The fields a declined entry may carry beside its slug and reason: the drop
#: story-202 added, and the drop and the restatement this story adds. Spelled
#: here once; every assertion below derives from these, and the first case
#: holds each to the verdict schema's own declaration.
NOT_WORTH = "not_worth_filing"
WRONG = "wrong_on_the_evidence"
RESTATEMENT = "restatement"
DROP_FIELDS = (NOT_WORTH, WRONG)

#: The parts of a restatement, as the verdict schema declares them.
BODY = "body"
TITLE = "title"

#: What the accounting artifact records about the drops and what could not be
#: read, and what each left entry records. Named once, read by every case.
DROPPED_SLUGS = "dropped_slugs"
DROPPED_COUNT = "dropped_by_verdict"
DROPPED_AS_WRONG_SLUGS = "dropped_as_wrong_slugs"
DROPPED_AS_WRONG_COUNT = "dropped_as_wrong_by_verdict"
UNREADABLE_DROP_SLUGS = "unreadable_drop_slugs"
UNREADABLE_DROP_COUNT = "declined_with_unreadable_drop"
UNREADABLE_RESTATEMENT_SLUGS = "unreadable_restatement_slugs"
DROPPED = "dropped"
DROPPED_AS_WRONG = "dropped_as_wrong"
RESTATED = "restated"
UNREADABLE = "unreadable"

#: The fields of a judgement record a case below reads by name.
JUDGEMENT = "judgement"
JUDGEMENT_WORDS = "judgement_words"
FINDING_AS_WRITTEN = "finding_as_written"

#: What a verification says. Each is distinctive, so a search of a brief, a
#: line or a record is looking for *these* words, and each opens on the same
#: marker, so a reading can tell a passage carrying a verification's words from
#: one carrying none.
MARKER = "MARKER-"
REASON_A = (f"{MARKER}REASON-A the fix collides with the do_not_modify entry "
            f"protecting the file")
REASON_B = f"{MARKER}REASON-B the fix is a design decision the plan did not make"
EVIDENCE = (f"{MARKER}EVIDENCE the helper the finding names already refuses an "
            f"empty list")
SMALL = f"{MARKER}SMALL a one-word typo nobody should plan a story for"
RESTATED_BODY = (f"{MARKER}RESTATED-BODY The helper accepts an empty list it "
                 f"should refuse, and its caller meets a default where it "
                 f"expects an error")
RESTATED_TITLE = f"{MARKER}RESTATED-TITLE The helper refuses an empty list"
OTHER_RESTATED_BODY = (f"{MARKER}OTHER-RESTATED-BODY The caller relies on the "
                       f"default the helper returns")

#: The two shapes a restatement takes: a body with the title the framing is
#: in, and a body alone.
RESTATEMENTS = {
    "body and title": {BODY: RESTATED_BODY, TITLE: RESTATED_TITLE},
    "body alone": {BODY: RESTATED_BODY},
}

#: The sibling's routed findings and the checking stage's own, naming the
#: workflow its runs execute, and two more routed findings and one about the
#: file beside the change, so one run can leave a finding every way at once.
FOUND, OTHER_FOUND = fixed.FOUND, fixed.OTHER_FOUND
SLUG, OTHER_SLUG = fixed.SLUG, fixed.OTHER_SLUG
OWN, OWN_SLUG = fixed.OWN, fixed.OWN_SLUG
UNCLASSIFIED_OWN = fixed.UNCLASSIFIED_OWN
UNRELATED = fixed.UNRELATED


def routed(slug: str, marker: str) -> dict:
    return {**inspected.finding(slug, [inspected.CHANGED_FILE], marker),
            "workflow": fixed.WORKFLOW_NAME}


THIRD = routed("zzz-judged-third", f"{MARKER}THIRD the change misnames its helper")
FOURTH = routed("zzz-judged-fourth", f"{MARKER}FOURTH the change drops a log line")
BESIDE = {**inspected.SIBLING_FINDING, "workflow": fixed.WORKFLOW_NAME}

#: Stands for a field an entry does not carry, so a blank value can be passed
#: and told apart from no value at all.
ABSENT = object()


def declining(slug: str, *, reason: str = REASON_A, wrong=ABSENT, small=ABSENT,
              restatement=ABSENT) -> dict:
    """A `declined_findings` entry for `slug` with `reason`, carrying each of
    the optional fields the caller gives a value — a blank one included."""
    entry = {SLUG_FIELD: slug, REASON: reason}
    for field, value in ((WRONG, wrong), (NOT_WORTH, small),
                         (RESTATEMENT, restatement)):
        if value is not ABSENT:
            entry[field] = value
    return entry


def copied(one):
    """A copy no other run shares, so nothing a run does to it reaches the
    next."""
    return json.loads(json.dumps(one))


def run_of(tmp_path: Path, name: str, verdicts: list[dict], *,
           findings=(FOUND,), **budgets):
    """One completed run of the sibling's checking workflow, under a target
    and a harness of its own, so a case can hold a run beside its control."""
    return fixed.run_of(tmp_path, name, [copied(one) for one in verdicts],
                        findings=[copied(one) for one in findings], **budgets)


def failing(*, decline=()) -> dict:
    """A failing verdict sending the attempt to a retry, declining what the
    caller gives — the inspection module's failing verdict, in the category
    the sibling's checking workflow retries."""
    built = inspected.failing_into(fixed.CATEGORY)
    if decline:
        built[DECLINED] = [copied(one) for one in decline]
    return built


def run_across(tmp_path: Path, name: str, per_attempt, verdicts: list[dict]):
    """One completed run of the sibling's checking workflow whose inspection
    reads `per_attempt[n]` on its n-th attempt — the every-path module's
    target, harness and driver, so a drop can be put on an attempt that is
    not the run's last."""
    target, harness = every_path.fresh(tmp_path, name)
    run = every_path.drive(
        target, harness, tmp_path,
        per_attempt=[[copied(one) for one in found] for found in per_attempt],
        verdicts=verdicts, name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


# ==========================================================================
# Reading a run back
# ==========================================================================


def queued(run) -> dict:
    """Each entry the run's queue holds, by the slug its brief is filed under
    — exactly one per slug."""
    by_slug: dict = {}
    for entry in run.queue:
        slug = entry["payload"]["slug"]
        assert slug not in by_slug, slug
        by_slug[slug] = entry
    return by_slug


def brief(run, slug: str) -> dict:
    return queued(run)[slug]["payload"]


def closing(body: str) -> str:
    """The last paragraph of a brief's body — where the passage saying what
    the verification made of the finding closes it."""
    return body.rsplit("\n\n", 1)[-1]


def key_of(payload: dict) -> str:
    """The key a brief is filed under, derived from its payload by the one
    identity and the one key derivation the queue itself uses."""
    return outbox.identity_key(story_brief.identity(payload))


def accounting(run) -> dict:
    return inspected.accounting(run)


def left_entry(run, slug: str) -> dict:
    return fixed.left_entry(run, slug)


def accounting_line(run) -> str:
    """The first verdict's inspection-accounted line."""
    return inspected.accounting_events(run)[0]["message"]


def clauses_saying(line: str, phrase: str) -> list[str]:
    """The clauses of a line — parted where the line parts them — that carry
    `phrase`."""
    return [one for one in line.split("; ") if phrase in one]


def report_of(run) -> str:
    return reported.report_of(run)


def named(run, clause: str) -> dict:
    """One clause of the completion report's account: slug to the ground it
    states."""
    return reported.named_in(report_of(run), clause)


def entry_in(run_dir: Path, slug: str) -> dict:
    """The left entry a run directory's accounting records for `slug`."""
    return {one[SLUG_FIELD]: one
            for one in fixed.artifact_of(run_dir)["declined"]}[slug]


# --------------------------------------------------------------------------
# The judgement log, located through the declaration
# --------------------------------------------------------------------------

CROSS_RUN_SCHEMA = schema_validator.load_schema(
    story_coordinator.CROSS_RUN_HISTORY_SCHEMA)
HISTORY_SCHEMA = schema_validator.load_schema("execution-history")
DECLARATIONS = {name: log["items"]
                for name, log in CROSS_RUN_SCHEMA["properties"].items()}
EVENT = story_coordinator.HISTORY_EVENT_PROPERTY

#: The event kind the writer appends each judgement under, and the log the
#: declaration routes it to — found by the kind rather than by a filename.
JUDGED = story_inspection.JUDGEMENT_EVENT
JUDGEMENT_LOG = next(name for name, shape in DECLARATIONS.items()
                     if JUDGED in shape["properties"][EVENT]["enum"])
JUDGED_KINDS = set(DECLARATIONS[JUDGEMENT_LOG]["properties"][EVENT]["enum"])
DECISION_LOG = story_coordinator.decision_log_name(DECLARATIONS)


def judgement_log_path(run) -> Path:
    """Where this story's judgement log is, through the writer-side resolver
    the run itself resolves its segment through."""
    config = harness_config.load_config(run.tree)
    return harness_config.history_segment(
        harness_config.history_dir(run.tree, config), STORY_ID) / JUDGEMENT_LOG


def judgement_records(run) -> list[dict]:
    path = judgement_log_path(run)
    if not path.is_file():
        return []
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def judged(run) -> dict:
    """The run's judgement records by slug — exactly one per slug."""
    records = judgement_records(run)
    by_slug = {one["slug"]: one for one in records}
    assert len(by_slug) == len(records), records
    return by_slug


def judged_aside_from_when(run) -> dict:
    """The run's judgement records by slug, each without the moment it was
    appended — so two runs' records can be compared whole."""
    return {slug: fixed.without_the_moment(one)
            for slug, one in judged(run).items()}


def judged_entries(run) -> list[dict]:
    """The run's own history entries of the kinds the judgement log records."""
    return [one for one in story_coordinator.load_history(run.run_dir)
            if one["event"] in JUDGED_KINDS]


def prose_name(log: str) -> str:
    """How a description names a declared log: its file's name without the
    suffix, in words — `decision log` for the decision log's file."""
    return log.rsplit(".", 1)[0].replace("-", " ")


# ==========================================================================
# The premises
# ==========================================================================


DECLINED_ITEM = VERDICT_SCHEMA["properties"][DECLINED]["items"]


def test_the_verdict_schema_offers_the_drop_as_wrong_and_the_restatement():
    """A declined entry still requires exactly a slug and a reason; beside
    them the drop story-202 added and the drop this story adds are optional
    strings, and the restatement an optional object whose body and title are
    strings. A verdict carrying each validates."""
    assert set(DECLINED_ITEM["required"]) == {SLUG_FIELD, REASON}
    fields = DECLINED_ITEM["properties"]
    for field in DROP_FIELDS:
        assert fields[field]["type"] == "string", field
    assert fields[RESTATEMENT]["type"] == "object"
    for part in (BODY, TITLE):
        assert fields[RESTATEMENT]["properties"][part]["type"] == "string"
    carrying = verdict(decline=[
        declining(SLUG, wrong=EVIDENCE),
        declining(OTHER_SLUG, restatement=RESTATEMENTS["body and title"]),
        declining(THIRD["slug"], small=SMALL,
                  restatement=RESTATEMENTS["body alone"])])
    assert schema_validator.validate(carrying, VERDICT_SCHEMA) == []


@pytest.mark.parametrize("field, value", [
    (WRONG, 7), (WRONG, ["words"]), (RESTATEMENT, "words"),
    (RESTATEMENT, {BODY: 7}), (RESTATEMENT, {BODY: RESTATED_BODY, TITLE: 7}),
], ids=["wrong as a number", "wrong as a list", "restatement as text",
        "restated body as a number", "restated title as a number"])
def test_a_new_field_of_the_wrong_shape_is_refused(field, value):
    """Control for the acceptance above: the new fields are typed, so the
    accepting case says the shapes were checked rather than that nothing
    was."""
    entry = {**declining(SLUG), field: value}
    assert schema_validator.validate(verdict(decline=[entry]), VERDICT_SCHEMA)


def test_the_judgement_log_is_declared_and_routed_by_a_kind_no_other_log_names():
    """The kind the writer appends under is one the run's own history
    declares, the judgement log is the one log naming it, it is not the
    decision log, and every field its records carry is derived by the
    projection or taken by append_event and declared by the history."""
    assert JUDGED in HISTORY_SCHEMA["items"]["properties"][EVENT]["enum"]
    for name, shape in DECLARATIONS.items():
        assert (JUDGED in shape["properties"][EVENT]["enum"]) == \
            (name == JUDGEMENT_LOG), name
    assert DECISION_LOG and JUDGEMENT_LOG != DECISION_LOG
    accepted = set(inspect.signature(story_coordinator.append_event).parameters)
    declared = set(HISTORY_SCHEMA["items"]["properties"])
    carried = set(DECLARATIONS[JUDGEMENT_LOG]["properties"]) - {EVENT}
    derived = {"story_id", "timestamp"}
    assert derived <= carried
    for field in carried - derived:
        assert field in accepted, field
        assert field in declared, field


def test_the_drop_as_wrong_is_a_drop_reason_of_its_own():
    """The filing names a drop under its reason, so the drop as wrong is a
    reason distinct from every reason the filing already names."""
    reason = inspection.WRONG_ON_THE_EVIDENCE
    assert isinstance(reason, str) and reason
    others = [inspection.NOT_WORTH_FILING, inspection.BENEATH_THE_FLOOR,
              inspection.PAST_THE_CAP, inspection.LOST_BY_THE_QUEUE]
    assert reason not in others, reason


# ==========================================================================
# What the verification made of a finding closes its brief
# ==========================================================================


def test_a_left_finding_is_filed_with_what_its_verification_made_of_it(
        tmp_path, filings):
    """The first criterion. Runs differing in one thing — the verdict
    declines the routed finding with one reason, with another, or names it
    nowhere. Each files it once, opening on the Inspector's words; each
    brief closes with what the verification made of it: the reason it gave,
    and not the other run's, or — where it gave none — that it was given
    the finding and recorded no reason. Every one of them lands on one
    key."""
    runs = {
        "reason a": run_of(tmp_path, "reason-a",
                           [verdict(decline=[declining(SLUG, reason=REASON_A)])]),
        "reason b": run_of(tmp_path, "reason-b",
                           [verdict(decline=[declining(SLUG, reason=REASON_B)])]),
        "silent": run_of(tmp_path, "silent", [PASS]),
    }
    filed = {name: brief(run, SLUG) for name, run in runs.items()}
    assert inspected.filings_of(filings, FOUND) == len(runs)
    for name, payload in filed.items():
        assert payload["title"] == FOUND["title"], name
        assert payload["body"].startswith(FOUND["body"]), name
        assert closing(payload["body"]) != FOUND["body"], name

    assert REASON_A in closing(filed["reason a"]["body"])
    assert REASON_B not in filed["reason a"]["body"]
    assert REASON_B in closing(filed["reason b"]["body"])
    assert REASON_A not in filed["reason b"]["body"]
    silent = closing(filed["silent"]["body"])
    assert MARKER not in silent, silent
    assert "given" in silent and "no reason" in silent, silent
    # Nothing was asked for that could not be read, in any of them.
    for payload in filed.values():
        assert "could not be read" not in payload["body"]

    assert len({key_of(payload) for payload in filed.values()}) == 1


def test_the_latest_declining_verdict_is_the_one_whose_words_the_brief_carries(
        tmp_path, filings):
    """The first verdict declines the routed finding beside a repair that
    routes a pass; the verification that pass returns to declines it again in
    words of its own, and the brief carries those and not the first. The
    control's returning verification names nothing, so the first decline's
    words are the ones the brief carries."""
    first = verdict(repair=[UNRELATED], decline=[declining(SLUG, reason=REASON_A)])
    again = run_of(tmp_path, "declined-again",
                   [first, verdict(decline=[declining(SLUG, reason=REASON_B)])])
    once = run_of(tmp_path, "declined-once", [first, PASS])

    later = brief(again, SLUG)["body"]
    assert REASON_B in closing(later)
    assert REASON_A not in later
    kept = brief(once, SLUG)["body"]
    assert REASON_A in closing(kept)
    assert REASON_B not in kept


#: The coordinator's own causes for leaving a routed finding a run drives:
#: the verdicts, the allowances, and the left entry's field its ground is
#: recorded under. Neither run's verdicts carry a declined entry, so the
#: ground a brief carries is the coordinator's.
COORDINATOR_CAUSES = {
    "abandoned": (
        [verdict(repair=[repair_of(FOUND, fixed.CHOSEN)]),
         fixed.rejected_and(repair_of(FOUND, fixed.CORRECTED))],
        {"repairs": 1}, "abandoned_because"),
    "decision rejected": (
        [verdict(repair=[repair_of(FOUND, fixed.CHOSEN)]),
         fixed.rejected_and(repair_of(FOUND)), PASS],
        {}, REASON),
}


@pytest.mark.parametrize("cause", sorted(COORDINATOR_CAUSES))
def test_a_finding_the_coordinator_left_is_filed_with_the_coordinators_ground(
        tmp_path, filings, cause):
    """The first criterion's coordinator grounds: a finding a spent allowance
    abandoned, and one whose decision was rejected, each close with the
    ground the coordinator recorded. Beside it the routed finding no verdict
    named closes with the record that none was given, which says the ground
    is the coordinator's for that finding rather than the run's for all."""
    verdicts, budgets, field = COORDINATOR_CAUSES[cause]
    assert all(DECLINED not in one for one in verdicts)
    run = run_of(tmp_path, cause, verdicts, findings=[FOUND, OTHER_FOUND],
                 **budgets)
    ground = left_entry(run, SLUG)[field]
    assert ground
    assert ground in closing(brief(run, SLUG)["body"])
    other = closing(brief(run, OTHER_SLUG)["body"])
    assert ground not in other
    assert "no reason" in other, other


def test_a_finding_whose_fix_was_never_started_is_filed_with_that_ground(
        tmp_path):
    """A verdict asked for the routed finding to be repaired and the run
    never started the fix: the filing assembles it with the ground the
    accounting gives a fix never started closing its body. The control is
    the same accounting with the fix started, from which nothing is
    assembled."""
    never = fixed.accounting_dir(tmp_path, "never-started", FOUND)
    story_inspection.write_accounting(
        never, ARTIFACT, 1, STORY_ID, routed=[FOUND], acted_on=[FOUND],
        remainder=[], not_started=[{SLUG_FIELD: SLUG}])
    (filed,) = story_inspection._assemble(never, ARTIFACT).assembled
    assert filed["slug"] == SLUG
    assert filed["body"].startswith(FOUND["body"])
    assert story_inspection.NOT_STARTED_GROUND in closing(filed["body"])

    started = fixed.accounting_dir(tmp_path, "started", FOUND)
    story_inspection.write_accounting(
        started, ARTIFACT, 1, STORY_ID, routed=[FOUND], acted_on=[FOUND],
        remainder=[])
    assert not story_inspection._assemble(started, ARTIFACT).assembled


# ==========================================================================
# A finding beside the change
# ==========================================================================


def test_a_finding_beside_the_change_is_filed_in_the_inspectors_words(
        tmp_path, filings):
    """The second criterion. The finding the inspection made about the file
    beside the change was put to no verification, and its brief's title and
    body are the Inspector's, unchanged. The routed finding of the same run,
    filed by the same call, is the control: its body opens on the Inspector's
    words and closes with the verdict's reason."""
    run = run_of(tmp_path, "beside", [verdict(decline=[declining(SLUG)])],
                 findings=[FOUND, BESIDE])
    beside = brief(run, BESIDE["slug"])
    assert beside["body"] == BESIDE["body"]
    assert beside["title"] == BESIDE["title"]

    routed_brief = brief(run, SLUG)
    assert routed_brief["body"] != FOUND["body"]
    assert routed_brief["body"].startswith(FOUND["body"])
    assert REASON_A in closing(routed_brief["body"])


# ==========================================================================
# A restatement
# ==========================================================================


@pytest.mark.parametrize("shape", sorted(RESTATEMENTS))
def test_a_restated_finding_is_filed_in_the_restated_words_under_its_own_key(
        tmp_path, filings, shape):
    """The third criterion. A run beside its control, differing in one
    thing: the decline restates the routed finding, or it does not. The restated brief carries
    the restated body, and the restated title where one was given, in place
    of the Inspector's, and still closes with the reason; its slug, category
    and paths are the finding's. The key each brief is filed under, derived
    here from each payload, is one key and the one the queue recorded — and
    the same derivation gives the run's other finding a key of its own, so
    the equality is the identity holding rather than a key that ignores what
    it is given."""
    restatement = RESTATEMENTS[shape]
    name = shape.replace(" ", "-")
    restated = run_of(tmp_path, f"restated-{name}",
                      [verdict(decline=[declining(SLUG, restatement=restatement)])],
                      findings=[FOUND, OTHER_FOUND])
    plain = run_of(tmp_path, f"plain-{name}",
                   [verdict(decline=[declining(SLUG)])],
                   findings=[FOUND, OTHER_FOUND])
    said, unsaid = brief(restated, SLUG), brief(plain, SLUG)

    assert said["body"].startswith(RESTATED_BODY)
    assert FOUND["body"] not in said["body"]
    assert said["title"] == restatement.get(TITLE, FOUND["title"])
    assert REASON_A in closing(said["body"])
    assert unsaid["body"].startswith(FOUND["body"])
    assert RESTATED_BODY not in unsaid["body"]
    assert unsaid["title"] == FOUND["title"]
    for field in ("slug", "category", "paths"):
        assert said[field] == unsaid[field], field

    assert key_of(said) == key_of(unsaid)
    assert queued(restated)[SLUG]["key"] == key_of(said)
    assert queued(plain)[SLUG]["key"] == key_of(unsaid)
    assert key_of(brief(restated, OTHER_SLUG)) != key_of(said)
    assert inspected.filings_of(filings, FOUND) == 2

    # A usable restatement records nothing that could not be read.
    assert UNREADABLE_RESTATEMENT_SLUGS not in accounting(restated)
    assert left_entry(restated, SLUG)[RESTATED] is True
    assert "could not be read" not in said["body"]


#: The routed finding as the Inspector would write it naming no workflow, so
#: the inspection supplies the one the target configures and says so in the
#: body.
UNNAMED = {key: value for key, value in FOUND.items() if key != "workflow"}


def test_a_restated_finding_whose_workflow_was_supplied_keeps_the_sentence_saying_so(
        tmp_path, filings):
    """A restatement replaces the Inspector's words and nothing the harness
    added to them. Three runs, each differing from the next in one thing:

      * the finding named no workflow and the decline restates it — its brief
        carries the restated body, then the sentence saying the harness
        supplied the workflow, worded with the workflow the target configures,
        then the passage saying what the verification made of it;
      * the same finding, the decline restating nothing — its brief carries the
        Inspector's body and, after it, exactly what the restated brief carries
        after the restated body, so the restated one keeps the unrestated one's
        order;
      * the finding named its workflow and the decline restates it — its brief
        carries no such sentence, which says the restated run's sentence is
        the supply's doing and not something every restated brief is given.

    The filed brief of each supplied run is marked supplied, as the restated
    body now says, and the named run's is not. Each lands on one key, with the
    finding's slug, category and paths; and the same derivation gives another
    slug another key, so the equality is the identity holding."""
    restatement = RESTATEMENTS["body and title"]
    restating = [verdict(decline=[declining(SLUG, restatement=restatement)])]
    supplied_restated = run_of(tmp_path, "supplied-restated", restating,
                               findings=[UNNAMED])
    supplied_plain = run_of(tmp_path, "supplied-plain",
                            [verdict(decline=[declining(SLUG)])],
                            findings=[UNNAMED])
    named_restated = run_of(tmp_path, "named-restated", restating,
                            findings=[FOUND])

    configured = harness_config.configured_workflow(
        harness_config.load_config(supplied_restated.tree))
    sentence = inspection.SUPPLIED_WORKFLOW_SENTENCE.format(workflow=configured)
    said, unsaid = brief(supplied_restated, SLUG), brief(supplied_plain, SLUG)
    named_said = brief(named_restated, SLUG)

    restated_parts = said["body"].split("\n\n")
    plain_parts = unsaid["body"].split("\n\n")
    assert restated_parts[0] == RESTATED_BODY, restated_parts
    assert restated_parts[1] == sentence, restated_parts
    assert REASON_A in restated_parts[-1], restated_parts
    assert plain_parts[0] == FOUND["body"], plain_parts
    assert restated_parts[1:] == plain_parts[1:]
    assert said["title"] == RESTATED_TITLE
    assert said["workflow"] == unsaid["workflow"] == configured

    assert named_said["body"].startswith(RESTATED_BODY)
    assert sentence not in named_said["body"]
    assert REASON_A in closing(named_said["body"])

    for payload in (said, unsaid):
        assert payload.get(inspection.WORKFLOW_SUPPLIED) is True, payload
    assert inspection.WORKFLOW_SUPPLIED not in named_said

    for field in ("slug", "category", "paths"):
        assert said[field] == unsaid[field] == named_said[field], field
    assert key_of(said) == key_of(unsaid) == key_of(named_said)
    assert queued(supplied_restated)[SLUG]["key"] == key_of(said)
    assert key_of({**said, "slug": OTHER_SLUG}) != key_of(said)


# ==========================================================================
# The drop as wrong on the evidence
# ==========================================================================


def test_a_finding_dropped_as_wrong_is_filed_nowhere_and_named_on_that_ground(
        tmp_path, filings):
    """The fourth criterion for a routed finding. One verdict drops one
    finding as wrong on the evidence, drops another as not worth filing, and
    leaves a third. Neither drop reaches a filing call or the queue, while the
    third, filed by the same run, does.

    Each place a run reports its drops names the drop as wrong on its own
    ground and apart from the drop as not worth filing: the accounting
    artifact, with the evidence on the finding's entry; the
    inspection-accounted line, naming the finding in a clause of its own; the
    filing line, counting it under its own drop reason beside the other's;
    and the completion report, naming it with the evidence in a sentence of
    its own. The two lines name it on that ground as they name a finding
    dropped as not worth filing — the accounting line by its slug, the filing
    line by its reason and count — and the evidence itself is carried by the
    artifact, the report and the judgement log.

    Nothing here was asked for that could not be read, so nothing says so:
    the runs whose drop field is blank are where the same readings find it."""
    run = run_of(tmp_path, "dropped-as-wrong", [verdict(decline=[
        declining(SLUG, wrong=EVIDENCE),
        declining(OTHER_SLUG, reason=REASON_B, small=SMALL)])],
        findings=[FOUND, OTHER_FOUND, THIRD])

    assert inspected.filings_of(filings, FOUND) == 0
    assert inspected.filings_of(filings, OTHER_FOUND) == 0
    assert inspected.filings_of(filings, THIRD) == 1
    assert set(queued(run)) == {THIRD["slug"]}
    queue = json.dumps(run.queue)
    for words in (FOUND["body"], EVIDENCE, OTHER_FOUND["body"], SMALL):
        assert words not in queue, words

    recorded = accounting(run)
    assert sorted(recorded[DROPPED_SLUGS]) == sorted([SLUG, OTHER_SLUG])
    assert recorded[DROPPED_AS_WRONG_SLUGS] == [SLUG]
    assert recorded[DROPPED_AS_WRONG_COUNT] == 1
    wrong = left_entry(run, SLUG)
    assert wrong[DROPPED] is True and wrong[DROPPED_AS_WRONG] is True
    assert wrong[WRONG] == EVIDENCE
    small = left_entry(run, OTHER_SLUG)
    assert small[DROPPED] is True and small[DROPPED_AS_WRONG] is False
    assert WRONG not in small
    assert recorded[UNREADABLE_DROP_SLUGS] == []
    assert recorded[UNREADABLE_DROP_COUNT] == 0

    line = accounting_line(run)
    (as_wrong,) = clauses_saying(line, "wrong on the evidence")
    assert SLUG in as_wrong
    assert OTHER_SLUG not in as_wrong and THIRD["slug"] not in as_wrong
    assert clauses_saying(line, "not worth filing"), line
    assert clauses_saying(line, "could not be read") == []

    (filed,) = inspected.filed_events(run)
    assert f"{inspection.WRONG_ON_THE_EVIDENCE}: 1" in filed["message"]
    assert f"{inspection.NOT_WORTH_FILING}: 1" in filed["message"]
    assert (filed["filed"], filed["dropped"]) == (1, 2)

    assert named(run, "wrong") == {SLUG: EVIDENCE}
    assert named(run, "discarded") == {OTHER_SLUG: SMALL}
    assert SLUG not in named(run, "backlog")
    assert "could not be read" not in report_of(run)
    # The report is written before the judgement log is appended to, so the
    # sentence naming the drop says the record is appended as the run
    # completes rather than that the log already keeps it.
    (naming,) = [one for one in sentences(
        flowed(reported.account_section(report_of(run)))) if SLUG in one]
    for words in ("appended", "completes"):
        assert words in naming, (words, naming)


def test_a_finding_of_its_own_dropped_as_wrong_is_filed_nowhere_and_named_on_that_ground(
        tmp_path, filings):
    """The fourth criterion for one of the checking stage's own findings. Its
    first verdict repairs it beside the routed finding and the pass runs; the
    verification the pass returns to drops it as wrong on the evidence by the
    slug its classification carries. Nothing is filed for it, the filing line
    counts it under the drop's own reason, the report names it with the
    evidence, and the judgement log keeps it as the checking stage wrote it.

    The control's returning verification declines it with the same reason and
    no drop: it is filed from its classification, its brief closing with that
    reason, and the report names no drop as wrong."""
    first = verdict(repair=[repair_of(FOUND), OWN])
    dropped = run_of(tmp_path, "own-dropped-as-wrong",
                     [first, verdict(decline=[declining(OWN_SLUG, wrong=EVIDENCE)])])
    declined = run_of(tmp_path, "own-declined",
                      [first, verdict(decline=[declining(OWN_SLUG)])])

    own = fixed.own_left(dropped)[OWN_SLUG]
    assert own[DROPPED] is True and own[DROPPED_AS_WRONG] is True
    assert own[WRONG] == EVIDENCE
    assert OWN_SLUG not in queued(dropped)
    (filed,) = inspected.filed_events(dropped)
    assert f"{inspection.WRONG_ON_THE_EVIDENCE}: 1" in filed["message"]
    assert named(dropped, "wrong") == {OWN_SLUG: EVIDENCE}
    record = judged(dropped)[OWN_SLUG]
    assert record[FINDING_AS_WRITTEN] == OWN
    assert EVIDENCE in record[JUDGEMENT_WORDS]

    assert fixed.own_left(declined)[OWN_SLUG][DROPPED] is False
    own_brief = brief(declined, OWN_SLUG)
    assert own_brief["title"] == fixed.OWN_CLASSIFICATION["title"]
    assert REASON_A in closing(own_brief["body"])
    assert "could not be read" not in own_brief["body"]
    assert inspected.filings_of(filings, {"slug": OWN_SLUG}) == 1
    assert named(declined, "wrong") == {}


# ==========================================================================
# A drop field or a restatement that cannot be read
# ==========================================================================


#: The blanks a run's verdict can carry and still validate: the schema types
#: each drop field as a string and asks nothing more of it.
BLANKS = {"empty": "", "whitespace": "  \n\t "}


@pytest.mark.parametrize("blank", sorted(BLANKS))
@pytest.mark.parametrize("field", DROP_FIELDS)
def test_a_drop_asked_for_without_words_drops_nothing_and_is_said(
        tmp_path, filings, field, blank):
    """The fifth criterion, driven. The decline carries a drop field, either
    one, present but blank: nothing is dropped and the finding is filed as a
    declined finding, its brief opening on the Inspector's words. The
    accounting artifact records and counts the drop asked for and not read
    and names the field on the entry; the inspection-accounted line says it
    of this finding; the completion report names the finding among those sent
    on with its reason and that a drop could not be read; and the brief's
    closing passage carries the reason and says the same.

    The worded drop's run above is the control: the same readings find
    nothing unreadable there."""
    entry = {**declining(SLUG), field: BLANKS[blank]}
    run = run_of(tmp_path, f"{field}-{blank}", [verdict(decline=[entry])])

    assert inspected.filings_of(filings, FOUND) == 1
    payload = brief(run, SLUG)
    assert payload["body"].startswith(FOUND["body"])

    recorded = accounting(run)
    assert recorded[DROPPED_SLUGS] == []
    assert recorded[UNREADABLE_DROP_SLUGS] == [SLUG]
    assert recorded[UNREADABLE_DROP_COUNT] == 1
    left = left_entry(run, SLUG)
    assert left[DROPPED] is False
    assert field in left[UNREADABLE]

    (unread,) = clauses_saying(accounting_line(run), "could not be read")
    assert SLUG in unread and "drop" in unread, unread

    ground = named(run, "backlog")[SLUG]
    assert REASON_A in ground and "could not be read" in ground, ground
    passage = closing(payload["body"])
    assert REASON_A in passage
    assert "drop" in passage and "could not be read" in passage, passage


def test_a_drop_without_words_on_a_finding_of_its_own_files_it_and_says_so(
        tmp_path, filings):
    """The same criterion for one of the checking stage's own findings: its
    blank drop as wrong drops nothing, it is filed from its classification,
    and its brief and the report say a drop was asked for and could not be
    read. The declined run of the case above, whose brief says nothing of the
    kind, is its control."""
    run = run_of(tmp_path, "own-blank-drop", [
        verdict(repair=[repair_of(FOUND), OWN]),
        verdict(decline=[{**declining(OWN_SLUG), WRONG: " "}])])
    own = fixed.own_left(run)[OWN_SLUG]
    assert own[DROPPED] is False
    assert WRONG in own[UNREADABLE]
    passage = closing(brief(run, OWN_SLUG)["body"])
    assert REASON_A in passage and "could not be read" in passage, passage
    assert "could not be read" in named(run, "backlog")[OWN_SLUG]


#: Values a drop field can carry that are not text. The schema refuses each,
#: so they reach the accounting only from a verdict handed to it directly.
NOT_TEXT = {"a number": 7, "a list": ["words"], "a mapping": {"text": "words"},
            "null": None}


@pytest.mark.parametrize("value", sorted(NOT_TEXT))
@pytest.mark.parametrize("field", DROP_FIELDS)
def test_a_drop_field_that_is_not_text_drops_nothing(tmp_path, field, value):
    """The accounting handed a verdict whose drop field is present and not
    text records the drop as asked for and not read and drops nothing: the
    filing assembles the finding, closing on a passage saying so. The control
    is the same call with the field worded, which drops it and assembles
    nothing."""
    name = f"{field}-{value}".replace(" ", "-")
    unread = fixed.accounting_dir(tmp_path, f"not-text-{name}", FOUND)
    fixed.account(unread, verdict(decline=[{**declining(SLUG),
                                            field: NOT_TEXT[value]}]))
    recorded = fixed.artifact_of(unread)
    assert recorded[DROPPED_SLUGS] == []
    assert recorded[UNREADABLE_DROP_SLUGS] == [SLUG]
    read = story_inspection._assemble(unread, ARTIFACT)
    assert read.dropped_why == {}
    (filed,) = read.assembled
    assert filed["slug"] == SLUG
    assert "could not be read" in closing(filed["body"])

    worded = fixed.accounting_dir(tmp_path, f"worded-{name}", FOUND)
    fixed.account(worded, verdict(decline=[{**declining(SLUG), field: EVIDENCE}]))
    assert fixed.artifact_of(worded)[DROPPED_SLUGS] == [SLUG]
    assert not story_inspection._assemble(worded, ARTIFACT).assembled


def test_an_unusable_restatement_leaves_the_inspectors_words_filed_and_is_said(
        tmp_path, filings):
    """The fifth criterion's second half, driven. The decline restates the
    finding with a body carrying no words: the brief is filed in the
    Inspector's title and body, the accounting records the restatement as
    given and not read, and the brief's closing passage says so. The
    restated runs above, whose restatement was used and where nothing says
    it could not be read, are the control."""
    run = run_of(tmp_path, "unusable-restatement", [verdict(decline=[
        declining(SLUG, restatement={BODY: "   ", TITLE: RESTATED_TITLE})])])
    payload = brief(run, SLUG)
    assert payload["body"].startswith(FOUND["body"])
    assert payload["title"] == FOUND["title"]
    assert RESTATED_TITLE not in json.dumps(payload)

    recorded = accounting(run)
    assert recorded[UNREADABLE_RESTATEMENT_SLUGS] == [SLUG]
    entry = left_entry(run, SLUG)
    assert entry[RESTATED] is False
    assert RESTATEMENT in entry[UNREADABLE]
    passage = closing(payload["body"])
    assert REASON_A in passage
    assert "restatement" in passage and "could not be read" in passage, passage


#: Restatements a verdict handed to the accounting directly can carry that no
#: brief can be filed in: not a mapping, no body, or a body that is not text
#: or carries no words.
UNUSABLE = {"text": "words", "a number": 7, "empty": {},
            "a title alone": {TITLE: RESTATED_TITLE}, "a body not text": {BODY: 7},
            "a blank body": {BODY: " "}}


@pytest.mark.parametrize("shape", sorted(UNUSABLE))
def test_a_restatement_that_cannot_be_used_is_recorded_as_unreadable(
        tmp_path, shape):
    """Each unusable shape is recorded as a restatement given and not read,
    and the filing assembles the finding in the Inspector's title and body.
    The control is the same call with a usable restatement, which is used
    and recorded as nothing unreadable."""
    name = shape.replace(" ", "-")
    unusable = fixed.accounting_dir(tmp_path, f"unusable-{name}", FOUND)
    fixed.account(unusable, verdict(decline=[
        declining(SLUG, restatement=UNUSABLE[shape])]))
    assert fixed.artifact_of(unusable)[UNREADABLE_RESTATEMENT_SLUGS] == [SLUG]
    (filed,) = story_inspection._assemble(unusable, ARTIFACT).assembled
    assert filed["title"] == FOUND["title"]
    assert filed["body"].startswith(FOUND["body"])

    usable = fixed.accounting_dir(tmp_path, f"usable-{name}", FOUND)
    fixed.account(usable, verdict(decline=[
        declining(SLUG, restatement=RESTATEMENTS["body and title"])]))
    assert UNREADABLE_RESTATEMENT_SLUGS not in fixed.artifact_of(usable)
    (restated,) = story_inspection._assemble(usable, ARTIFACT).assembled
    assert restated["title"] == RESTATED_TITLE
    assert restated["body"].startswith(RESTATED_BODY)


# ==========================================================================
# The judgement log
# ==========================================================================


def test_every_finding_the_verifications_left_is_kept_with_what_was_made_of_it(
        tmp_path, filings):
    """The sixth criterion. One verdict restates one routed finding, drops one
    as wrong, drops one as not worth filing and leaves one silently, and the
    inspection made another finding about the file beside the change. The
    judgement log holds one record for each finding the verification left and
    none for the one beside the change, which the same run filed. Each record
    carries the declared fields: the slug, which way it went, the
    verification's words or — for the silent one — words saying none were
    given, and the restatement where one was given. The finding as written is
    on each record whose finding nothing else holds — both drops, and the
    restated one, whose brief carries other words — and on no other: the
    silent finding's brief carries its own words.

    Which way each went is told apart rather than read off a vocabulary: the
    two findings sent on went the same way, and each drop went its own way.

    The completion commit carries the records exactly as the log holds them,
    one per entry the run's history records under the kind the log names, and
    deleting the run directory leaves them as they were."""
    run = run_of(tmp_path, "every-judgement", [verdict(decline=[
        declining(SLUG, restatement=RESTATEMENTS["body and title"]),
        declining(OTHER_SLUG, reason=REASON_B, wrong=EVIDENCE),
        declining(THIRD["slug"], reason=REASON_B, small=SMALL)])],
        findings=[FOUND, OTHER_FOUND, THIRD, FOURTH, BESIDE])

    kept = judged(run)
    assert set(kept) == {SLUG, OTHER_SLUG, THIRD["slug"], FOURTH["slug"]}
    assert BESIDE["slug"] not in kept
    assert BESIDE["slug"] in queued(run)

    shape = DECLARATIONS[JUDGEMENT_LOG]
    for slug, record in kept.items():
        assert set(shape["required"]) <= set(record), slug
        assert set(record) <= set(shape["properties"]) - {EVENT}, slug
        assert record["story_id"] == STORY_ID
        assert record[JUDGEMENT_WORDS].strip(), slug

    restated = kept[SLUG]
    assert REASON_A in restated[JUDGEMENT_WORDS]
    assert restated[RESTATEMENT] == RESTATEMENTS["body and title"]
    assert restated[FINDING_AS_WRITTEN] == FOUND
    wrong = kept[OTHER_SLUG]
    assert EVIDENCE in wrong[JUDGEMENT_WORDS]
    assert wrong[FINDING_AS_WRITTEN] == OTHER_FOUND
    assert RESTATEMENT not in wrong
    small = kept[THIRD["slug"]]
    assert SMALL in small[JUDGEMENT_WORDS]
    assert small[FINDING_AS_WRITTEN] == THIRD
    silent = kept[FOURTH["slug"]]
    assert MARKER not in silent[JUDGEMENT_WORDS]
    assert FINDING_AS_WRITTEN not in silent and RESTATEMENT not in silent

    assert restated[JUDGEMENT] == silent[JUDGEMENT]
    assert len({restated[JUDGEMENT], wrong[JUDGEMENT], small[JUDGEMENT]}) == 3

    records = judgement_records(run)
    assert len(records) == len(judged_entries(run))
    path = judgement_log_path(run)
    completions = story_coordinator.completion_commits(run.tree, "HEAD", STORY_ID)
    assert len(completions) == 1, completions
    completion = completions[0].split(" ", 1)[0]
    committed = inspected._git(
        run.tree, "show", f"{completion}:{path.relative_to(run.tree).as_posix()}"
    ).stdout
    assert [json.loads(line) for line in committed.splitlines()
            if line.strip()] == records

    shutil.rmtree(run.run_dir)
    assert not run.run_dir.exists()
    assert judgement_records(run) == records


def test_a_finding_of_its_own_left_without_a_classification_is_kept_as_written(
        tmp_path, filings):
    """The sixth criterion for a finding of the checking stage's own the run
    left without a classification a brief can be filed from: nothing is filed
    for it, so its record carries the finding as the checking stage wrote it.
    The control is the same run whose finding carries its classification: it
    is filed, its brief holds its words, and its record carries no finding as
    written and went another way. In both the routed finding was repaired,
    and neither keeps a record for it."""
    first = verdict(repair=[repair_of(FOUND)])
    unclassified = run_of(tmp_path, "own-unclassified-kept",
                          [first, verdict(repair=[UNCLASSIFIED_OWN])], repairs=1)
    classified = run_of(tmp_path, "own-classified-kept",
                        [first, verdict(repair=[OWN])], repairs=1)

    key = story_inspection.own_finding_key(UNCLASSIFIED_OWN, (SLUG,))
    kept = judged(unclassified)
    assert set(kept) == {key}
    assert kept[key][FINDING_AS_WRITTEN] == UNCLASSIFIED_OWN
    assert kept[key][JUDGEMENT_WORDS].strip()

    filed = judged(classified)
    assert set(filed) == {OWN_SLUG}
    assert OWN_SLUG in queued(classified)
    assert FINDING_AS_WRITTEN not in filed[OWN_SLUG]
    assert filed[OWN_SLUG][JUDGEMENT] != kept[key][JUDGEMENT]


def test_a_run_whose_verifications_left_nothing_keeps_no_judgement(
        tmp_path, filings):
    """The sixth criterion's last half. The verdict repairs the routed finding
    and the pass runs, and the finding about the file beside the change is
    filed: the verifications left nothing, so no judgement log is written, the
    run's history holds no entry of the kind the log records, and nothing in
    events.log speaks of a judgement. The control is the same run whose
    verdict names the routed finding nowhere, leaving it: the same readings
    find its record, its entry and its line."""
    nothing = run_of(tmp_path, "left-nothing",
                     [verdict(repair=[repair_of(FOUND)]), PASS],
                     findings=[FOUND, BESIDE])
    one = run_of(tmp_path, "left-one", [PASS], findings=[FOUND, BESIDE])

    assert accounting(nothing)["remainder_slugs"] == []
    assert BESIDE["slug"] in queued(nothing)
    assert not judgement_log_path(nothing).exists()
    assert judged_entries(nothing) == []
    assert not any("judgement" in message for message in nothing.messages)

    assert set(judged(one)) == {SLUG}
    assert len(judged_entries(one)) == 1
    assert any("judgement" in message for message in one.messages)


def test_the_report_speaks_of_the_judgement_log_only_where_the_run_appends_to_it(
        tmp_path, filings):
    """The completion report names the judgement log only for a run that
    leaves a finding the log gets a record for. A run beside its control,
    differing in one thing: the verification repairs the routed finding, or
    declines it. In both the inspection also found a finding about the file
    beside the change, so each report names findings.

    The repairing run's report names the routed finding as repaired and the
    one beside the change as sent on, its judgement log holds nothing, and
    its findings section does not speak of the log. The declining run's log
    holds the routed finding's record and its section speaks of the log, in a
    sentence saying the records are appended as the run completes and that
    events.log says so where they could not be written — written before the
    append, so it is true of a run whose append was refused.

    Two more runs leave nothing for the log either: one whose verification
    repairs its only routed finding, and one whose inspection found only the
    finding beside the change. Each of the three runs that names findings
    and appends no record still closes on the sentence saying where the
    filing's outcome is recorded, and none says its inspection found nothing
    to route. The control for that absence is a run whose inspection found
    nothing, where the same reading finds the sentence."""
    log = prose_name(JUDGEMENT_LOG)
    repaired = run_of(tmp_path, "report-repaired",
                      [verdict(repair=[repair_of(FOUND)]), PASS],
                      findings=[FOUND, BESIDE])
    repaired_only = run_of(tmp_path, "report-repaired-only",
                           [verdict(repair=[repair_of(FOUND)]), PASS],
                           findings=[FOUND])
    beside_only = run_of(tmp_path, "report-beside-only", [PASS],
                         findings=[BESIDE])
    nothing = run_of(tmp_path, "report-nothing", [PASS], findings=[])
    declined = run_of(tmp_path, "report-declined",
                      [verdict(decline=[declining(SLUG)])],
                      findings=[FOUND, BESIDE])

    assert SLUG in named(repaired, "repaired")
    assert BESIDE["slug"] in named(repaired, "backlog")
    assert set(named(repaired_only, "repaired")) == {SLUG}
    assert named(repaired_only, "backlog") == {}
    assert set(named(beside_only, "backlog")) == {BESIDE["slug"]}
    assert named(beside_only, "repaired") == {}
    for run in (repaired, repaired_only, beside_only):
        assert judged(run) == {}
        section = reported.account_section(report_of(run))
        assert log not in flowed(section), section
        assert reported.NOT_KNOWN_YET in flowed(section), section
        assert reported.NOTHING_TO_ROUTE not in flowed(section), section

    assert reported.NOTHING_TO_ROUTE in flowed(
        reported.account_section(report_of(nothing)))

    assert set(named(declined, "backlog")) == {SLUG, BESIDE["slug"]}
    assert set(judged(declined)) == {SLUG}
    section = flowed(reported.account_section(report_of(declined)))
    speaking = [one for one in sentences(section) if log in one]
    assert speaking, section
    (appended,) = [one for one in speaking if "appended" in one]
    for words in ("completes", "events.log", "could not be written"):
        assert words in appended, (words, appended)
    # The sentence about the filing's outcome still closes what the section
    # says about the findings, after the one about the log.
    assert reported.NOT_KNOWN_YET in section
    assert section.index(appended) < section.index(reported.NOT_KNOWN_YET)


#: What the history directory says when it refuses the append. Distinctive,
#: so a search of events.log or of stderr is looking for *this* refusal.
UNWRITABLE = f"{MARKER}UNWRITABLE the history directory refused the append"


def test_a_judgement_log_that_cannot_be_written_leaves_the_completion_as_it_was(
        tmp_path, filings, monkeypatch, capsys):
    """The seventh criterion. A run beside its control, differing in one
    thing: in the run, the append to the log the judgement records are routed
    to is refused.
    That run completes exactly as its control — the same exit code, status,
    stages, commits, findings section and queue — and events.log and stderr
    each say the records were not kept and why, while the log holds nothing.
    The control, whose records were kept, holds them and says nothing of a
    refusal."""
    verdicts = [verdict(decline=[declining(OTHER_SLUG, wrong=EVIDENCE)])]
    findings = [FOUND, OTHER_FOUND]
    kept = run_of(tmp_path, "records-kept", verdicts, findings=findings)
    capsys.readouterr()

    original = story_coordinator.append_history_records

    def refusing(history_directory, entry, story_id, history):
        if entry.get(EVENT) in JUDGED_KINDS:
            raise OSError(UNWRITABLE)
        return original(history_directory, entry, story_id, history)

    monkeypatch.setattr(story_coordinator, "append_history_records", refusing)
    refused = run_of(tmp_path, "records-refused", verdicts, findings=findings)
    said = capsys.readouterr().err

    assert refused.code == kept.code == 0
    assert refused.state["status"] == kept.state["status"]
    assert refused.runner.calls == kept.runner.calls
    assert refused.subjects == kept.subjects
    assert reported.account_section(report_of(refused)) == \
        reported.account_section(report_of(kept))
    assert what_was_filed(refused.queue) == what_was_filed(kept.queue)

    assert UNWRITABLE in said
    assert any(UNWRITABLE in message for message in refused.messages)
    assert judgement_records(refused) == []

    assert judgement_records(kept)
    assert not any(UNWRITABLE in message for message in kept.messages)


def test_a_finding_the_filing_bound_drops_keeps_the_judgement_of_one_it_files(
        tmp_path, filings):
    """A judgement record states what the verification decided, never what the
    filing after the completion commit did with it. The verdict declines both
    routed findings, each with a reason of its own, under a brief cap of one:
    both are handed to the filing, one reaches the queue and the other is
    dropped past the cap, which the filing line names. The dropped one's
    record carries the same judgement as the filed one's.

    The control is the same run under a cap with room for both: both are
    filed, the line names no drop past the cap — so the capped line's naming
    it is the cap's doing — and every record the judgement log holds is the
    capped run's record, whole, but for the moment it was appended."""
    pair = [FOUND, OTHER_FOUND]
    declines = [declining(SLUG, reason=REASON_A),
                declining(OTHER_SLUG, reason=REASON_B)]
    capped = run_of(tmp_path, "capped", [verdict(decline=declines)],
                    findings=pair, config={inspection.MAX_FINDINGS_KEY: 1})
    roomy = run_of(tmp_path, "roomy", [verdict(decline=declines)],
                   findings=pair, config={inspection.MAX_FINDINGS_KEY: len(pair)})

    assert inspected.filings_of(filings, FOUND) == 2
    assert inspected.filings_of(filings, OTHER_FOUND) == 2
    (filed_slug,) = queued(capped)
    (dropped_slug,) = {SLUG, OTHER_SLUG} - {filed_slug}
    (line,) = inspected.filed_events(capped)
    assert (line["filed"], line["dropped"]) == (1, 1)
    assert f"{inspection.PAST_THE_CAP}: 1" in line["message"], line["message"]
    kept = judged(capped)
    assert kept[dropped_slug][JUDGEMENT] == kept[filed_slug][JUDGEMENT]

    assert set(queued(roomy)) == {SLUG, OTHER_SLUG}
    (roomy_line,) = inspected.filed_events(roomy)
    assert inspection.PAST_THE_CAP not in roomy_line["message"]
    assert judged_aside_from_when(capped) == judged_aside_from_when(roomy)


# --------------------------------------------------------------------------
# The judgement values, as the history declarations list them
# --------------------------------------------------------------------------

#: The history declarations a finding's judgement is described in: the
#: cross-run declaration, whose judgement log keeps it, and the run's own
#: history, whose entry it is projected from.
HISTORY_DECLARATIONS = {"cross-run history": CROSS_RUN_SCHEMA,
                        "execution history": HISTORY_SCHEMA}


def spaced(value: str) -> str:
    """A judgement value as prose names it: its words parted by spaces."""
    return value.replace("_", " ")


def described(node, where=()):
    """Each description a schema carries, with where in the schema it sits."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "description" and isinstance(value, str):
                yield where, value
            else:
                yield from described(value, (*where, key))
    elif isinstance(node, list):
        for position, value in enumerate(node):
            yield from described(value, (*where, position))


def judgement_listings(declarations: dict, values) -> dict:
    """Each description in `declarations` naming more than one of `values` as
    prose names them — the prose that lists the judgement values — by the
    declaration and where in it the description sits."""
    return {(name, where): text
            for name, schema in declarations.items()
            for where, text in described(schema)
            if sum(spaced(one) in text for one in values) > 1}


def lists_them(text: str, values) -> bool:
    """Whether `text` names every one of `values`, as prose names it and in the
    order the values are stated, as one list — a comma before its last item or
    none."""
    words = [spaced(one) for one in values]
    head = ", ".join(words[:-1])
    return any(f"{head}{joint}{words[-1]}" in flowed(text)
               for joint in (", or ", " or "))


def test_every_list_of_judgement_values_in_the_history_declarations_is_the_constants():
    """The judgement values are stated once, in the inspection module's
    constants, and each description in either history declaration that lists
    them lists exactly those, each as its value reads with its words parted
    by spaces and in the order the constants state them — so a value added,
    removed or renamed there reddens every description that has gone stale.
    The descriptions found include the judgement log's own and the judgement
    field's in each declaration, so the reading is looking where the values
    are listed."""
    values = story_inspection.JUDGEMENTS
    listings = judgement_listings(HISTORY_DECLARATIONS, values)
    for found in [("cross-run history", ("properties", JUDGEMENT_LOG)),
                  ("cross-run history", ("properties", JUDGEMENT_LOG, "items",
                                         "properties", JUDGEMENT)),
                  ("execution history", ("items", "properties", JUDGEMENT))]:
        assert found in listings, (found, list(listings))
    stale = [where for where, text in listings.items()
             if not lists_them(text, values)]
    expected = ", ".join(spaced(one) for one in values)
    assert stale == [], (f"each should list the judgement values as "
                         f"{expected!r}", stale)


def test_the_same_reading_reports_a_list_that_has_drifted_from_the_constants():
    """Control for the equality above. A description listing the constants
    is read as listing them; the same description is reported once a value
    is added to the constants, once its list loses a value, and once a value
    in it is reworded. And the selection is of descriptions naming more than
    one value: one naming a single value is not taken for a list, so the
    equality is not asked of a sentence that merely mentions one."""
    values = story_inspection.JUDGEMENTS
    words = [spaced(one) for one in values]
    whole = f"Which way it went: {', '.join(words[:-1])}, or {words[-1]}."
    assert lists_them(whole, values)
    assert not lists_them(whole, (*values, "a_value_planted_here"))
    shorter = f"Which way it went: {', '.join(words[:-2])}, or {words[-2]}."
    assert not lists_them(shorter, values)
    assert not lists_them(whole.replace(words[-1], "something else"), values)

    planted = {"planted": {"properties": {
        "listing": {"description": whole},
        "mention": {"description": f"Only {words[0]} is named here."}}}}
    assert set(judgement_listings(planted, values)) == {
        ("planted", ("properties", "listing"))}


# ==========================================================================
# The latest verdict decides
# ==========================================================================


def look(kind: str, reason: str) -> dict:
    """A decline of the routed finding with `reason`: leaving it to be filed,
    dropping it as not worth filing, or dropping it as wrong."""
    return {"declined": declining(SLUG, reason=reason),
            "too small": declining(SLUG, reason=reason, small=SMALL),
            "wrong": declining(SLUG, reason=reason, wrong=EVIDENCE)}[kind]


#: The words a later decline of each kind carries that the amendment event
#: names it with.
LATER_WORDS = {"declined": REASON_B, "too small": SMALL, "wrong": EVIDENCE}

#: Each move a later decline can make a left finding take, as the first
#: decline and the later one.
MOVES = {
    "into the drop as wrong": ("declined", "wrong"),
    "out of the drop as wrong": ("wrong", "declined"),
    "from too small to wrong": ("too small", "wrong"),
    "from wrong to too small": ("wrong", "too small"),
}


@pytest.mark.parametrize("move", sorted(MOVES))
def test_a_later_decline_moving_a_finding_into_out_of_or_between_the_drops_is_said(
        tmp_path, move):
    """The eighth criterion's event. The first verdict declines the routed
    finding one way and a later verdict of the attempt another: the later
    one's words decide the entry, and the amendment event names the finding
    with those words — a move between the two drops included, which a
    comparison of whether a finding is dropped at all would not notice."""
    first, later = MOVES[move]
    run_dir = fixed.accounting_dir(tmp_path, move.replace(" ", "-"), FOUND)
    fixed.account(run_dir, verdict(decline=[look(first, REASON_A)]))
    assert len(fixed.accounting_lines(run_dir)) == 1
    fixed.account(run_dir, verdict(decline=[look(later, REASON_B)]))

    lines = fixed.accounting_lines(run_dir)
    assert len(lines) == 2, lines
    assert SLUG in lines[1]
    assert LATER_WORDS[later] in lines[1], lines[1]
    entry = entry_in(run_dir, SLUG)
    assert entry[REASON] == REASON_B
    assert entry[DROPPED] is (later != "declined")
    assert entry[DROPPED_AS_WRONG] is (later == "wrong")


@pytest.mark.parametrize("kind", ["declined", "too small", "wrong"])
def test_a_later_decline_saying_the_same_again_writes_nothing(tmp_path, kind):
    """Control for the event above: a later verdict declining the finding
    exactly as the first did changes nothing, so the artifact is left byte for
    byte and no line is written."""
    run_dir = fixed.accounting_dir(tmp_path, f"again-{kind}".replace(" ", "-"),
                                   FOUND)
    fixed.account(run_dir, verdict(decline=[look(kind, REASON_A)]))
    before = fixed.artifact_bytes(run_dir)
    fixed.account(run_dir, verdict(decline=[look(kind, REASON_A)]))
    assert fixed.artifact_bytes(run_dir) == before
    assert len(fixed.accounting_lines(run_dir)) == 1


def asking_to_drop(key: str, words: str) -> dict:
    """A decline of `key` in the first decline's reason, asking for the drop
    as wrong in `words` — blank ones included."""
    return {**declining(key), WRONG: words}


#: The findings a later verification can decline asking for a drop it gives
#: no words for, each as the first verdict that leaves it where the later one
#: finds it and the key the later one names it by: a routed finding the first
#: verdict acted on, one of the checking stage's own it acted on, and a routed
#: finding it already declined in the reason the later decline repeats.
ASKED_LATER = {
    "a routed finding acted on": (verdict(repair=[repair_of(FOUND)]), SLUG),
    "one of its own acted on": (verdict(repair=[repair_of(FOUND), OWN]),
                                OWN_SLUG),
    "a routed finding already left": (
        verdict(repair=[UNRELATED], decline=[declining(SLUG)]), SLUG),
}


@pytest.mark.parametrize("case", sorted(ASKED_LATER))
def test_a_later_decline_asking_for_a_drop_without_words_is_said_in_the_amendment(
        tmp_path, filings, case):
    """The eighth criterion's event, for a drop asked for and not read. A run
    beside its control, differing in one thing: the later verification's
    decline asks for the drop as wrong without words, or with them. Each
    writes one amendment event naming the finding.

    Where the words are missing, the clause naming the finding carries the
    verification's reason and says a drop was asked for and could not be read
    — for a finding moved from acted on to left, routed or of the checking
    stage's own, and for a routed finding already left, which a comparison of
    which drop it has would not notice, since it has none before or after.
    Where they are given, the clause names the drop with them and says nothing
    could not be read."""
    first, key = ASKED_LATER[case]
    name = case.replace(" ", "-")
    unworded = run_of(tmp_path, f"unworded-{name}",
                      [first, verdict(decline=[asking_to_drop(key, "")])])
    worded = run_of(tmp_path, f"worded-{name}",
                    [first, verdict(decline=[asking_to_drop(key, EVIDENCE)])])

    (moved,) = fixed.later_moves(unworded)
    (said,) = clauses_saying(moved, key)
    assert REASON_A in said, said
    assert "drop" in said and "could not be read" in said, said

    (moved,) = fixed.later_moves(worded)
    (said,) = clauses_saying(moved, key)
    assert EVIDENCE in said, said
    assert "could not be read" not in moved, moved


@pytest.mark.parametrize("blank", sorted(BLANKS))
@pytest.mark.parametrize("field", DROP_FIELDS)
def test_a_later_decline_newly_asking_for_a_drop_without_words_moves_a_left_finding(
        tmp_path, field, blank):
    """The same move for either drop field, made by the accounting a later
    verdict of the attempt is handed. The first verdict declines the routed
    finding in a reason; a later one declines it in the same reason, asking
    for a drop without words. The artifact is rewritten to record what could
    not be read and one line is written naming the finding with its reason
    and that a drop was asked for and could not be read — while the finding
    is still to be filed, as it was.

    The control is the same later decline without the drop field, saying
    what was said before: the artifact is left byte for byte and no line is
    written, so the line is the field's doing."""
    asked = fixed.accounting_dir(tmp_path, f"asked-{field}-{blank}", FOUND)
    fixed.account(asked, verdict(decline=[declining(SLUG)]))
    before = fixed.artifact_bytes(asked)
    fixed.account(asked, verdict(decline=[{**declining(SLUG),
                                           field: BLANKS[blank]}]))
    assert fixed.artifact_bytes(asked) != before
    entry = entry_in(asked, SLUG)
    assert entry[DROPPED] is False
    assert field in entry[UNREADABLE]
    lines = fixed.accounting_lines(asked)
    assert len(lines) == 2, lines
    (said,) = clauses_saying(lines[1], SLUG)
    assert REASON_A in said, said
    assert "drop" in said and "could not be read" in said, said

    again = fixed.accounting_dir(tmp_path, f"again-{field}-{blank}", FOUND)
    fixed.account(again, verdict(decline=[declining(SLUG)]))
    before = fixed.artifact_bytes(again)
    fixed.account(again, verdict(decline=[declining(SLUG)]))
    assert fixed.artifact_bytes(again) == before
    assert len(fixed.accounting_lines(again)) == 1


#: What a later decline says of a finding the first declined, dropped as
#: wrong and restated: a plain reason of its own, or a restatement of its own.
LATER_DECLINES = {
    "a plain decline": declining(SLUG, reason=REASON_B),
    "another restatement": declining(SLUG, reason=REASON_B,
                                     restatement={BODY: OTHER_RESTATED_BODY}),
}


@pytest.mark.parametrize("later", sorted(LATER_DECLINES))
def test_a_later_decline_replaces_an_earlier_drop_and_restatement(tmp_path, later):
    """The eighth criterion's first half: a later decline replaces the earlier
    one's words whole — its reason, its drop and its restatement. The control
    is the same first verdict followed by one naming nothing, which keeps the
    earlier drop and restatement."""
    earlier = verdict(decline=[declining(
        SLUG, wrong=EVIDENCE, restatement=RESTATEMENTS["body and title"])])
    name = later.replace(" ", "-")
    replaced = fixed.accounting_dir(tmp_path, f"replaced-{name}", FOUND)
    fixed.account(replaced, earlier)
    fixed.account(replaced, verdict(decline=[LATER_DECLINES[later]]))
    entry = entry_in(replaced, SLUG)
    assert entry[REASON] == REASON_B
    assert entry[DROPPED] is False and entry[DROPPED_AS_WRONG] is False
    assert WRONG not in entry
    if RESTATEMENT in LATER_DECLINES[later]:
        assert entry[RESTATEMENT] == {BODY: OTHER_RESTATED_BODY}
    else:
        assert entry[RESTATED] is False
        assert RESTATEMENT not in entry

    kept = fixed.accounting_dir(tmp_path, f"kept-{name}", FOUND)
    fixed.account(kept, earlier)
    fixed.account(kept, PASS)
    entry = entry_in(kept, SLUG)
    assert entry[REASON] == REASON_A
    assert entry[DROPPED_AS_WRONG] is True and entry[WRONG] == EVIDENCE
    assert entry[RESTATEMENT] == RESTATEMENTS["body and title"]


#: What the first verdict does with the routed finding before a later one
#: names it in an accepted entry.
EARLIER_JUDGEMENTS = {
    "dropped as wrong": declining(SLUG, wrong=EVIDENCE),
    "restated": declining(SLUG, restatement=RESTATEMENTS["body and title"]),
}


@pytest.mark.parametrize("earlier", sorted(EARLIER_JUDGEMENTS))
def test_a_later_verification_naming_the_finding_acts_on_it_whatever_was_said_before(
        tmp_path, filings, earlier):
    """The eighth criterion's second half. The first verdict drops the routed
    finding as wrong, or restates it, beside a repair that routes a pass; the
    verification that pass returns to names it in a repair the coordinator
    accepts. It is acted on: not filed, kept in no judgement record, named
    among the findings repaired within the run, and the move is said. The
    control's returning verification names nothing, so what the first verdict
    decided stands and is kept."""
    first = verdict(repair=[UNRELATED], decline=[EARLIER_JUDGEMENTS[earlier]])
    name = earlier.replace(" ", "-")
    acted = run_of(tmp_path, f"acted-after-{name}",
                   [first, verdict(repair=[repair_of(FOUND)]), PASS])
    kept = run_of(tmp_path, f"kept-after-{name}", [first, PASS])

    recorded = accounting(acted)
    assert recorded["acted_on_slugs"] == [SLUG]
    assert recorded["remainder_slugs"] == []
    assert SLUG not in queued(acted)
    assert SLUG not in judged(acted)
    assert SLUG in named(acted, "repaired")
    (back,) = fixed.later_moves(acted)
    assert SLUG in back

    entry = left_entry(kept, SLUG)
    assert entry[DROPPED_AS_WRONG] is (earlier == "dropped as wrong")
    assert entry[RESTATED] is (earlier == "restated")
    assert SLUG in judged(kept)


# ==========================================================================
# A drop on an attempt before the last
# ==========================================================================


#: Declines dropping both routed findings, one each way.
BOTH_DROPS = [declining(SLUG, wrong=EVIDENCE),
              declining(OTHER_SLUG, reason=REASON_B, small=SMALL)]

#: Two runs of two attempts each, differing in the attempt the drops are on:
#: the first, whose verdict fails into a retry, with the last attempt's
#: inspection not finding either finding again; or the last. Each last
#: attempt finds a third finding and leaves it, so each run files something.
DROPPED_ON = {
    "an earlier attempt": ([[FOUND, OTHER_FOUND], [THIRD]],
                           [failing(decline=BOTH_DROPS), PASS]),
    "the last attempt": ([[], [FOUND, OTHER_FOUND, THIRD]],
                         [failing(), verdict(decline=BOTH_DROPS)]),
}


def test_a_drop_on_an_attempt_before_the_last_keeps_the_finding_as_written(
        tmp_path, filings):
    """The first verdict of the run drops one routed finding as wrong on the
    evidence and one as not worth filing and fails into a retry, and the
    retried attempt's inspection finds neither again. Each finding's judgement
    record is its drop, with its words and the finding as the Inspector wrote
    it — read from the attempt that dropped it, since no later attempt holds
    it. The control drops the same findings on the run's last attempt, and
    its judgement log is the first run's, record for record, but for the
    moment each was appended.

    Neither dropped finding reaches a filing call or the queue in either run,
    and each run's filing line counts both drops, each under its own reason;
    the finding the last attempt found and left is filed by each, so the queue
    being read is one that holds what the run filed."""
    runs = {when: run_across(tmp_path, f"dropped-on-{when}".replace(" ", "-"),
                             per_attempt, verdicts)
            for when, (per_attempt, verdicts) in DROPPED_ON.items()}
    earlier, last = runs["an earlier attempt"], runs["the last attempt"]

    for run in runs.values():
        assert run.state["retry_count"] == 1
    first = inspected.accounting(earlier, 1)
    assert first[DROPPED_AS_WRONG_SLUGS] == [SLUG]
    assert sorted(first[DROPPED_SLUGS]) == sorted([SLUG, OTHER_SLUG])
    assert inspected.accounting(earlier, 2)["routed_slugs"] == [THIRD["slug"]]
    assert inspected.accounting(last, 2)[DROPPED_AS_WRONG_SLUGS] == [SLUG]

    for when, run in runs.items():
        kept = judged(run)
        wrong, small = kept[SLUG], kept[OTHER_SLUG]
        assert wrong[FINDING_AS_WRITTEN] == FOUND, when
        assert wrong[JUDGEMENT] == story_inspection.DROPPED_WRONG, when
        assert EVIDENCE in wrong[JUDGEMENT_WORDS], when
        assert small[FINDING_AS_WRITTEN] == OTHER_FOUND, when
        assert small[JUDGEMENT] == story_inspection.DROPPED_NOT_WORTH, when
        assert SMALL in small[JUDGEMENT_WORDS], when

        assert SLUG not in queued(run) and OTHER_SLUG not in queued(run), when
        assert THIRD["slug"] in queued(run), when
        (line,) = inspected.filed_events(run)
        assert f"{inspection.WRONG_ON_THE_EVIDENCE}: 1" in line["message"], when
        assert f"{inspection.NOT_WORTH_FILING}: 1" in line["message"], when

    assert judged_aside_from_when(earlier) == judged_aside_from_when(last)
    assert inspected.filings_of(filings, FOUND) == 0
    assert inspected.filings_of(filings, OTHER_FOUND) == 0
    assert inspected.filings_of(filings, THIRD) == len(runs)


def test_where_two_attempts_drop_one_finding_the_latest_drop_is_counted_named_and_kept(
        tmp_path, filings):
    """The run's first verdict drops the routed finding as not worth filing
    and fails into a retry; the retried attempt's inspection finds it again,
    and its verdict drops it as wrong on the evidence, with a reason of its
    own. The later drop is the one the run reports everywhere it reports one:
    the filing line counts it under the drop as wrong and under no other, the
    completion report names it among the findings dropped as wrong with the
    later attempt's evidence and not among those discarded, and its judgement
    record is the drop as wrong in the later attempt's words alone.

    The control's later verdict names the finding nowhere, so only the earlier
    attempt drops it: the same readings find the drop as not worth filing, in
    the earlier attempt's words. In both the finding reaches no filing call
    and no queue, while the third finding the later attempt left is filed by
    each."""
    found_twice = [[FOUND], [FOUND, THIRD]]
    first = failing(decline=[declining(SLUG, reason=REASON_A, small=SMALL)])
    again = run_across(tmp_path, "dropped-again-as-wrong", found_twice, [
        first, verdict(decline=[declining(SLUG, reason=REASON_B, wrong=EVIDENCE)])])
    once = run_across(tmp_path, "dropped-once-as-too-small", found_twice,
                      [first, PASS])

    for run in (again, once):
        assert run.state["retry_count"] == 1
        recorded = inspected.accounting(run, 1)
        assert (recorded[DROPPED_SLUGS], recorded[DROPPED_AS_WRONG_SLUGS]) == \
            ([SLUG], [])
        assert SLUG in inspected.accounting(run, 2)["routed_slugs"]
    assert inspected.accounting(again, 2)[DROPPED_AS_WRONG_SLUGS] == [SLUG]
    assert inspected.accounting(once, 2)[DROPPED_SLUGS] == []

    (line,) = inspected.filed_events(again)
    assert f"{inspection.WRONG_ON_THE_EVIDENCE}: 1" in line["message"]
    assert f"{inspection.NOT_WORTH_FILING}:" not in line["message"]
    assert named(again, "wrong") == {SLUG: EVIDENCE}
    assert SLUG not in named(again, "discarded")
    record = judged(again)[SLUG]
    assert record[JUDGEMENT] == story_inspection.DROPPED_WRONG
    assert EVIDENCE in record[JUDGEMENT_WORDS]
    assert REASON_B in record[JUDGEMENT_WORDS]
    assert SMALL not in record[JUDGEMENT_WORDS]
    assert REASON_A not in record[JUDGEMENT_WORDS]
    assert record[FINDING_AS_WRITTEN] == FOUND

    (line,) = inspected.filed_events(once)
    assert f"{inspection.NOT_WORTH_FILING}: 1" in line["message"]
    assert f"{inspection.WRONG_ON_THE_EVIDENCE}:" not in line["message"]
    assert named(once, "discarded") == {SLUG: SMALL}
    assert SLUG not in named(once, "wrong")
    record = judged(once)[SLUG]
    assert record[JUDGEMENT] == story_inspection.DROPPED_NOT_WORTH
    assert SMALL in record[JUDGEMENT_WORDS]
    assert EVIDENCE not in record[JUDGEMENT_WORDS]
    assert record[FINDING_AS_WRITTEN] == FOUND

    for run in (again, once):
        assert SLUG not in queued(run)
        assert THIRD["slug"] in queued(run)
    assert inspected.filings_of(filings, FOUND) == 0
    assert inspected.filings_of(filings, THIRD) == 2


#: Two runs of two attempts for each kind of finding, the routed one and one
#: of the checking stage's own: in the first, an attempt's verdict judges the
#: finding not worth filing and fails into a retry, and the next attempt's
#: verdict repairs it and the pass runs; in the second — the control — the
#: same two the other way round. The second attempt's inspection finds the
#: routed finding again and a third finding it leaves, so each run files
#: something. Each entry is the key the finding is accounted under and the
#: two runs' inspections and verdicts.
DROP_AND_FIX = {
    "routed": (SLUG, {
        "dropped then fixed": ([[FOUND], [FOUND, THIRD]], [
            failing(decline=[declining(SLUG, small=SMALL)]),
            verdict(repair=[repair_of(FOUND)]), PASS]),
        "fixed then dropped": ([[FOUND], [FOUND, THIRD]], [
            verdict(repair=[repair_of(FOUND)]), failing(),
            verdict(decline=[declining(SLUG, small=SMALL)])]),
    }),
    "of its own": (OWN_SLUG, {
        "dropped then fixed": ([[FOUND], [FOUND, THIRD]], [
            verdict(repair=[repair_of(FOUND), OWN]),
            failing(decline=[declining(OWN_SLUG, small=SMALL)]),
            verdict(repair=[repair_of(FOUND), OWN]), PASS]),
        "fixed then dropped": ([[FOUND], [FOUND, THIRD]], [
            verdict(repair=[repair_of(FOUND), OWN]), failing(),
            verdict(repair=[repair_of(FOUND), OWN]),
            verdict(decline=[declining(OWN_SLUG, small=SMALL)])]),
    }),
}


def dropped_in(recorded: dict, key: str) -> bool:
    """Whether an accounting records the finding under `key` as dropped —
    among the routed findings' drops or its own findings' left."""
    return key in recorded[DROPPED_SLUGS] or any(
        one.get("slug") == key and one.get(DROPPED)
        for one in recorded.get("own_left", ()))


def fixed_in(recorded: dict, key: str) -> bool:
    """Whether an accounting records a verdict acting on the finding under
    `key` — a routed slug or a key of its own."""
    return key in recorded["acted_on_slugs"] or \
        key in every_path.own_acted(recorded)


def dropped_on(run, attempt: int, key: str) -> bool:
    return dropped_in(inspected.accounting(run, attempt), key)


def fixed_on(run, attempt: int, key: str) -> bool:
    return fixed_in(inspected.accounting(run, attempt), key)


@pytest.mark.parametrize("kind", sorted(DROP_AND_FIX))
def test_a_finding_dropped_on_one_attempt_and_fixed_on_the_next_is_reported_fixed(
        tmp_path, filings, kind):
    """The run fixed it, so it was not dropped: the completion report names
    it among the findings repaired within the run and not among those
    discarded, the judgement log keeps no record of a drop for it, and the
    filing line counts no drop for it — and it reaches no queue, being fixed.
    For a routed finding this is what story-251 changed; for one of the
    checking stage's own it was already so, and is held beside the routed one
    so the two kinds cannot part.

    The control runs the same attempts the other way round, so the drop is
    made after every fix of the finding: it stands, and the same readings
    find it discarded in its words, recorded as a drop, counted once on the
    filing line, and still filed nowhere. Each run files the third finding
    its last attempt left, so the queue being read is one that holds what
    the run filed."""
    key, runs = DROP_AND_FIX[kind]
    name = kind.replace(" ", "-")
    fixed_last = run_across(tmp_path, f"{name}-dropped-then-fixed",
                            *runs["dropped then fixed"])
    dropped_last = run_across(tmp_path, f"{name}-fixed-then-dropped",
                              *runs["fixed then dropped"])

    for run in (fixed_last, dropped_last):
        assert run.state["retry_count"] == 1
    assert dropped_on(fixed_last, 1, key) and fixed_on(fixed_last, 2, key)
    assert fixed_on(dropped_last, 1, key) and dropped_on(dropped_last, 2, key)

    assert key in named(fixed_last, "repaired")
    assert key not in named(fixed_last, "discarded")
    assert key not in judged(fixed_last)
    (line,) = inspected.filed_events(fixed_last)
    assert f"{inspection.NOT_WORTH_FILING}:" not in line["message"], line
    assert line["dropped"] == 0, line

    assert named(dropped_last, "discarded") == {key: SMALL}
    assert key not in named(dropped_last, "repaired")
    assert judged(dropped_last)[key][JUDGEMENT] == \
        story_inspection.DROPPED_NOT_WORTH
    (line,) = inspected.filed_events(dropped_last)
    assert f"{inspection.NOT_WORTH_FILING}: 1" in line["message"], line
    assert line["dropped"] == 1, line

    for run in (fixed_last, dropped_last):
        assert key not in queued(run)
        assert THIRD["slug"] in queued(run)
    assert fixed.filed_once(filings, key) == 0
    assert fixed.filed_once(filings, THIRD["slug"]) == 2


#: Two runs of the routed finding, each stopped and resumed, differing in the
#: order of its drop and its fix across the run's two stretches. In the
#: first, the stretch that stops has one verdict, which judges the finding
#: not worth filing and fails with no retry left; the resumed stretch's
#: inspection routes the same finding again under the same slug, and its
#: verdict repairs it and the pass runs. In the second — the control — the
#: stretch that stops repairs it, its pass runs and the verification the pass
#: returns to fails with no retry left; the resumed stretch's verdict drops
#: it. Each resumed stretch's inspection also finds the third finding and
#: leaves it, so each run files something. Each entry is the stopped
#: stretch's inspections and verdicts, then the resumed stretch's.
ACROSS_A_RESUME = {
    "dropped then fixed": (
        ([[FOUND]], [failing(decline=[declining(SLUG, small=SMALL)])]),
        ([[FOUND, THIRD]], [verdict(repair=[repair_of(FOUND)]), PASS])),
    "fixed then dropped": (
        ([[FOUND]], [verdict(repair=[repair_of(FOUND)]), failing()]),
        ([[FOUND, THIRD]], [verdict(decline=[declining(SLUG, small=SMALL)])])),
}


def stopped_and_resumed(tmp_path: Path, name: str, stopped, resumed):
    """One run of the sibling's checking workflow allowed no retry, so the
    first failing verdict escalates it, then resumed after a developer's
    change and completed — the every-path module's target, harness and
    driver, and the filed-once module's resume. Each of `stopped` and
    `resumed` is that stretch's inspections and verdicts. Answers the
    resumed run."""
    target, harness = every_path.fresh(tmp_path, name, max_retries=0)

    def stretch(which: str, per_attempt, verdicts):
        return every_path.drive(
            target, harness, tmp_path,
            per_attempt=[[copied(one) for one in found] for found in per_attempt],
            verdicts=verdicts, name=f"{name}-{which}")

    escalated = stretch("stopped", *stopped)
    assert escalated.state["status"] == "escalated", escalated.messages
    filed_once.ready_to_resume(escalated, f"{MARKER}RESUMED {name}")
    run = stretch("resumed", *resumed)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["resume_count"] == 1
    return run


def test_a_finding_dropped_in_one_stretch_and_fixed_in_a_later_one_is_reported_fixed(
        tmp_path, filings):
    """The case above, across the stretches of a resumed run rather than the
    attempts of one: the stretch that stopped dropped the routed finding as
    not worth filing, and the stretch after the resume fixed it, so it was
    not dropped. The completion report names it among the findings repaired
    within the run and not among those discarded, the judgement log keeps no
    record of a drop for it, and the filing line counts no drop for it — and
    it reaches no queue, being fixed.

    The control fixes the finding in the stretch that stopped and drops it in
    the stretch after the resume, so the drop is made after every fix of the
    finding: it stands, and the same readings find it discarded in its words,
    recorded as a drop, counted once on the filing line, and still filed
    nowhere. Each run files the third finding its resumed stretch left, so
    the queue being read is one that holds what the run filed."""
    fixed_last = stopped_and_resumed(
        tmp_path, "dropped-then-fixed-across-a-resume",
        *ACROSS_A_RESUME["dropped then fixed"])
    dropped_last = stopped_and_resumed(
        tmp_path, "fixed-then-dropped-across-a-resume",
        *ACROSS_A_RESUME["fixed then dropped"])

    def earlier(run) -> dict:
        return every_path.accounting_in(every_path.earlier_entry(run))

    assert dropped_in(earlier(fixed_last), SLUG)
    assert fixed_in(inspected.accounting(fixed_last), SLUG)
    assert fixed_in(earlier(dropped_last), SLUG)
    assert dropped_in(inspected.accounting(dropped_last), SLUG)

    assert SLUG in named(fixed_last, "repaired")
    assert SLUG not in named(fixed_last, "discarded")
    assert SLUG not in judged(fixed_last)
    (line,) = inspected.filed_events(fixed_last)
    assert f"{inspection.NOT_WORTH_FILING}:" not in line["message"], line
    assert line["dropped"] == 0, line

    assert named(dropped_last, "discarded") == {SLUG: SMALL}
    assert SLUG not in named(dropped_last, "repaired")
    assert judged(dropped_last)[SLUG][JUDGEMENT] == \
        story_inspection.DROPPED_NOT_WORTH
    (line,) = inspected.filed_events(dropped_last)
    assert f"{inspection.NOT_WORTH_FILING}: 1" in line["message"], line
    assert line["dropped"] == 1, line

    for run in (fixed_last, dropped_last):
        assert SLUG not in queued(run)
        assert THIRD["slug"] in queued(run)
    assert fixed.filed_once(filings, SLUG) == 0
    assert fixed.filed_once(filings, THIRD["slug"]) == 2


# ==========================================================================
# One derivation of what was dropped
# ==========================================================================


def left(slug, **fields) -> dict:
    """One left entry in the shape the accounting's one writer gives it, with
    `fields` laid over it — an entry any writer could have recorded, one
    carrying a slug nothing can name included."""
    (entry,) = story_inspection.declined_accounting([FOUND], {})
    return {**entry, SLUG_FIELD: slug, **fields}


def too_small(slug) -> dict:
    return left(slug, **{DROPPED: True, NOT_WORTH: SMALL})


def found_wrong(slug) -> dict:
    return left(slug, **{DROPPED: True, DROPPED_AS_WRONG: True, WRONG: EVIDENCE})


#: Sets of declined entries, each with the dropped slugs and the slugs dropped
#: as wrong that every reading must find — or None where the criterion asks
#: only that the readings agree.
DERIVATION_SETS = {
    "nothing dropped": ([left(SLUG), left(OTHER_SLUG, reason_given=True,
                                          reason=REASON_A)], [], []),
    "one too small": ([too_small(SLUG), left(OTHER_SLUG)], [SLUG], []),
    "one wrong": ([found_wrong(SLUG), left(OTHER_SLUG)], [SLUG], [SLUG]),
    "one of each": ([found_wrong(SLUG), too_small(OTHER_SLUG)],
                    [SLUG, OTHER_SLUG], [SLUG]),
    "a drop with no usable slug": (
        [too_small(""), found_wrong(None), too_small(7), too_small(SLUG)],
        None, None),
    "a slug recorded twice": (
        [found_wrong(SLUG), too_small(SLUG), left(OTHER_SLUG)], None, None),
}


def counted_in(line: str, phrase: str) -> int:
    """The count the clause of `line` carrying `phrase` opens on, or zero
    where the line carries no such clause."""
    found = clauses_saying(line, phrase)
    assert len(found) <= 1, line
    return int(found[0].split()[0]) if found else 0


def named_in_line(line: str, phrase: str) -> list[str]:
    """The slugs the clause of `line` carrying `phrase` names after its colon,
    or none where the line carries no such clause."""
    found = clauses_saying(line, phrase)
    assert len(found) <= 1, line
    if not found:
        return []
    return found[0].rsplit(": ", 1)[1].split(", ")


def readings_of_the_drops(run_dir: Path, declined: list) -> tuple:
    """The accounting artifact written over `declined`, the first verdict's
    line written over the same entries, and the drops the filing at
    completion gathers from that artifact."""
    run_dir.mkdir()
    pair = [FOUND, OTHER_FOUND]
    story_inspection.write_accounting(
        run_dir, ARTIFACT, 1, STORY_ID, routed=pair, acted_on=[],
        remainder=pair, declined=declined)
    recorded = json.loads((run_dir / story_inspection.accounting_artifact_file(
        ARTIFACT, 1)).read_text(encoding="utf-8"))
    story_inspection._say_split(run_dir, "the accounting under test", 1, pair,
                                [], pair, declined)
    line = (run_dir / "events.log").read_text(encoding="utf-8").splitlines()[-1]
    gathered: dict = {}
    story_inspection._gather_drops(gathered, run_dir, ARTIFACT, 1)
    return recorded, line, gathered


@pytest.mark.parametrize("name", sorted(DERIVATION_SETS))
def test_the_artifact_the_line_and_the_filing_agree_about_what_was_dropped(
        tmp_path, name):
    """The ninth criterion. Over each set of declined entries, the accounting
    artifact's lists and counts of what was dropped and dropped as wrong, the
    counts and names on the inspection-accounted line, and the drops the
    filing at completion gathers are the same findings on the same grounds —
    an entry recording a drop with no usable slug included. Where the set
    leaves no doubt which findings were dropped, those are the ones."""
    declined, dropped, wrong = DERIVATION_SETS[name]
    recorded, line, gathered = readings_of_the_drops(tmp_path / "derived",
                                                     declined)

    in_artifact = recorded[DROPPED_SLUGS]
    wrong_in_artifact = recorded[DROPPED_AS_WRONG_SLUGS]
    assert len(set(in_artifact)) == len(in_artifact)
    assert recorded[DROPPED_COUNT] == len(in_artifact)
    assert recorded[DROPPED_AS_WRONG_COUNT] == len(wrong_in_artifact)

    assert list(gathered) == in_artifact
    assert [slug for slug, one in gathered.items()
            if one.kind == inspection.WRONG_ON_THE_EVIDENCE] == wrong_in_artifact
    for one in gathered.values():
        assert one.kind in (inspection.WRONG_ON_THE_EVIDENCE,
                            inspection.NOT_WORTH_FILING), one

    assert counted_in(line, "not worth filing") == \
        len(in_artifact) - len(wrong_in_artifact)
    assert counted_in(line, "wrong on the evidence") == len(wrong_in_artifact)
    assert named_in_line(line, "wrong on the evidence") == wrong_in_artifact

    if dropped is not None:
        assert in_artifact == dropped
        assert wrong_in_artifact == wrong


def test_the_set_with_an_unnamed_drop_is_one_separate_rules_read_differently():
    """Control for the agreement above: the set carrying drops no slug can
    name is one the rules before this story read differently — the line
    counted every entry carrying a drop, the artifact every entry carrying a
    drop and a truthy slug, and the filing only the text slugs of the
    artifact's list — so agreement over it is the one derivation's doing
    rather than a set no rule could disagree about."""
    declined = DERIVATION_SETS["a drop with no usable slug"][0]
    line_rule = sum(1 for one in declined if one.get(DROPPED))
    artifact_rule = [one[SLUG_FIELD] for one in declined
                     if one.get(DROPPED) and one.get(SLUG_FIELD)]
    filing_rule = [slug for slug in artifact_rule if isinstance(slug, str)]
    assert len({line_rule, len(artifact_rule), len(filing_rule)}) > 1


# ==========================================================================
# One classification of every left finding
# ==========================================================================


def own_of(slug: str, marker: str) -> dict:
    """A finding of the checking stage's own, built as the sibling's is — its
    slug in its location and a classification in a brief's vocabulary — under
    a slug and words of its own."""
    return {**fixed.UNRELATED,
            "location": f"{fixed.UNRELATED['location']} ({slug})",
            "finding": f"{MARKER}{marker} the other helper misses another case",
            fixed.CLASSIFICATION: {
                **fixed.OWN_CLASSIFICATION, "slug": slug,
                "title": f"{MARKER}{marker}-TITLE The other helper misses "
                         f"another case"}}


OWN_TOO_SMALL = own_of("zzz-own-judged-too-small", "OWN-TOO-SMALL")
OWN_SENT_ON = own_of("zzz-own-left-for-the-backlog", "OWN-SENT-ON")
TOO_SMALL_SLUG = OWN_TOO_SMALL[fixed.CLASSIFICATION]["slug"]
SENT_ON_SLUG = OWN_SENT_ON[fixed.CLASSIFICATION]["slug"]


def grouped(assigned: dict) -> set:
    """The slugs of `assigned` grouped by what each is assigned to, as a set of
    groups — so two assignments under different names can be compared."""
    groups: dict = {}
    for slug, group in assigned.items():
        groups.setdefault(group, set()).add(slug)
    return {frozenset(one) for one in groups.values()}


def test_the_line_the_report_and_the_log_agree_on_each_finding_of_its_own(
        tmp_path, filings):
    """The first verdict repairs the routed finding and three findings of the
    checking stage's own, and leaves the second routed finding; the
    verification the pass returns to drops one of its own as wrong on the
    evidence, drops one as not worth filing and declines the third, which is
    sent on. Every left finding is classified once, so the three places a run
    says what became of one cannot disagree about it.

    The judgement log keeps each with its judgement, read off the constants,
    and with the finding as its verdict wrote it wherever nothing else holds
    it. The completion report names every left finding exactly once, and the
    findings it names together under one disposition are exactly those the
    log gives one judgement — the drop as wrong with its evidence, the drop
    as not worth filing with its words, and the two sent on. And the filing
    line counts each drop under its own reason as often as the report names
    it, files what the report sends on, and the queue holds exactly that,
    while neither dropped finding reaches a filing call."""
    first = verdict(repair=[repair_of(FOUND), OWN, OWN_TOO_SMALL, OWN_SENT_ON])
    run = run_of(tmp_path, "own-agreement", [first, verdict(decline=[
        declining(OWN_SLUG, wrong=EVIDENCE),
        declining(TOO_SMALL_SLUG, reason=REASON_B, small=SMALL),
        declining(SENT_ON_SLUG)])], findings=[FOUND, OTHER_FOUND])

    assert set(fixed.own_left(run)) == {OWN_SLUG, TOO_SMALL_SLUG, SENT_ON_SLUG}
    left = {OWN_SLUG, TOO_SMALL_SLUG, SENT_ON_SLUG, OTHER_SLUG}
    kept = judged(run)
    assert set(kept) == left

    assert kept[OWN_SLUG][JUDGEMENT] == story_inspection.DROPPED_WRONG
    assert EVIDENCE in kept[OWN_SLUG][JUDGEMENT_WORDS]
    assert kept[OWN_SLUG][FINDING_AS_WRITTEN] == OWN
    assert kept[TOO_SMALL_SLUG][JUDGEMENT] == story_inspection.DROPPED_NOT_WORTH
    assert SMALL in kept[TOO_SMALL_SLUG][JUDGEMENT_WORDS]
    assert kept[TOO_SMALL_SLUG][FINDING_AS_WRITTEN] == OWN_TOO_SMALL
    for slug in (SENT_ON_SLUG, OTHER_SLUG):
        assert kept[slug][JUDGEMENT] == story_inspection.LEFT_TO_BE_FILED, slug
    assert FINDING_AS_WRITTEN not in kept[SENT_ON_SLUG]

    clauses = {name: named(run, name) for name in reported.CLAUSES}
    where = {slug: [name for name, found in clauses.items() if slug in found]
             for slug in left}
    assert all(len(names) == 1 for names in where.values()), where
    assert grouped({slug: names[0] for slug, names in where.items()}) == \
        grouped({slug: record[JUDGEMENT] for slug, record in kept.items()})
    assert clauses["wrong"] == {OWN_SLUG: EVIDENCE}
    assert clauses["discarded"] == {TOO_SMALL_SLUG: SMALL}
    assert set(clauses["backlog"]) == {SENT_ON_SLUG, OTHER_SLUG}

    (line,) = inspected.filed_events(run)
    assert f"{inspection.WRONG_ON_THE_EVIDENCE}: {len(clauses['wrong'])}" \
        in line["message"], line["message"]
    assert f"{inspection.NOT_WORTH_FILING}: {len(clauses['discarded'])}" \
        in line["message"], line["message"]
    assert line["filed"] == len(clauses["backlog"])
    assert line["dropped"] == len(clauses["wrong"]) + len(clauses["discarded"])
    assert set(queued(run)) == set(clauses["backlog"])
    assert inspected.filings_of(filings, {"slug": OWN_SLUG}) == 0
    assert inspected.filings_of(filings, {"slug": TOO_SMALL_SLUG}) == 0
    assert inspected.filings_of(filings, {"slug": SENT_ON_SLUG}) == 1


# ==========================================================================
# A resumed run, and an accounting written before this story
# ==========================================================================


@pytest.fixture
def ceiling_harness(tmp_path) -> Path:
    """The inspection module's workflow under the retry ceiling the dedupe
    module owns, so a run reaches the attempt that escalates."""
    return inspected.materialize(inspected.WORKFLOW, tmp_path / "wrong-once-harness",
                                 rules=filed_once.RULES)


def test_a_finding_an_entry_dropped_as_wrong_reaches_no_queue_after_a_resume(
        ceiling_harness, tmp_path, filings):
    """The tenth criterion's first half. A run escalates on its last attempt,
    whose verdict drops the finding routed to it as wrong on the evidence; the
    run is resumed and completes. What the resume recovers from the closed
    entry is that entry's held finding — the control, which says the entry
    contributed to the filing — and the finding its verdict dropped reaches
    neither the queue nor a filing call. The filing line counts the drop under
    its own reason, and the judgement log the completed run commits keeps the
    finding as written with the evidence."""
    target = inspected.build_target(tmp_path / "wrong-once-target")
    third, beside_third = filed_once.THIRD, filed_once.BESIDE_THIRD
    verdicts = list(filed_once.TO_THE_CEILING)
    verdicts[-1] = {**verdicts[-1],
                    DECLINED: [declining(third["slug"], wrong=EVIDENCE)]}

    escalated = filed_once.drive(
        target, ceiling_harness, tmp_path,
        per_attempt=[[filed_once.FIRST, filed_once.BESIDE_FIRST],
                     [filed_once.SECOND, filed_once.BESIDE_SECOND],
                     [third, beside_third]],
        verdicts=verdicts, name="escalated-wrong")
    assert escalated.state["status"] == "escalated"
    assert inspected.accounting(escalated, len(verdicts))[
        DROPPED_AS_WRONG_SLUGS] == [third["slug"]]
    assert escalated.queue == []

    fourth = filed_once.drifting(4, [inspected.CHANGED_FILE],
                                 f"{MARKER}FOURTH-ENTRY the change is wrong")
    beside_fourth = filed_once.beside(
        4, f"{MARKER}BESIDE-FOURTH-ENTRY the neighbour is wrong")
    filed_once.ready_to_resume(escalated, "the developer's change")
    resumed = filed_once.drive(target, ceiling_harness, tmp_path,
                               per_attempt=[[fourth, beside_fourth]],
                               verdicts=[PASS], name="resumed-wrong")

    assert resumed.code == 0
    assert resumed.state["status"] == "completed"
    entries = [json.dumps(one) for one in resumed.queue]
    assert any(beside_third["body"] in one for one in entries)
    assert not any(third["body"] in one for one in entries)
    assert not any(EVIDENCE in one for one in entries)
    assert inspected.filings_of(filings, third) == 0
    (filed,) = inspected.filed_events(resumed)
    assert f"{inspection.WRONG_ON_THE_EVIDENCE}: 1" in filed["message"]
    record = judged(resumed)[third["slug"]]
    assert EVIDENCE in record[JUDGEMENT_WORDS]
    assert record[FINDING_AS_WRITTEN] == third


def written_before(tmp_path: Path, name: str, *, kept_extra=None,
                   dropped_extra=None) -> Path:
    """A run directory holding an attempt's findings record and an
    accounting in the shape every writer gave one before this story: one
    routed finding declined with a reason, and one dropped as not worth
    filing — with whatever this story's fields the caller lays over each
    entry, and with none of them otherwise."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    shared = {"abandoned": False, "refused_files": [], "decision_rejected": False}
    kept = {SLUG_FIELD: SLUG, "reason_given": True, REASON: REASON_A,
            DROPPED: False, **shared, **(kept_extra or {})}
    dropped = {SLUG_FIELD: OTHER_SLUG, "reason_given": True, REASON: REASON_B,
               DROPPED: True, NOT_WORTH: SMALL, **shared, **(dropped_extra or {})}
    record = {
        "story_id": STORY_ID, "attempt": 1, "routed": 2,
        "routed_slugs": [SLUG, OTHER_SLUG], "acted_on": 0, "acted_on_slugs": [],
        "remainder": 2, "remainder_slugs": [SLUG, OTHER_SLUG],
        "declined": [kept, dropped], "declined_with_reason": 2,
        "declined_without_reason": 0, DROPPED_SLUGS: [OTHER_SLUG],
        DROPPED_COUNT: 1, "abandoned_slugs": [],
        "abandoned_by_spent_allowance": 0, "filed": 0, "dropped": 0,
    }
    (run_dir / story_inspection.accounting_artifact_file(ARTIFACT, 1)).write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return run_dir


def test_an_accounting_written_before_this_story_reads_as_carrying_none_of_its_fields(
        tmp_path):
    """The tenth criterion's second half. The filing reads the older artifact
    as carrying no drop as wrong, no restatement and nothing unreadable: the
    declined finding is assembled in the Inspector's title and body, closing
    with its reason and saying nothing could not be read, and the dropped one
    is a drop as not worth filing. The control is the same artifact with this
    story's fields laid over the entries, which the same reading reads: the
    restatement is used, the unreadable drop is said, and the drop is a drop
    as wrong."""
    old = story_inspection._assemble(written_before(tmp_path, "written-before"),
                                     ARTIFACT)
    (filed,) = old.assembled
    assert filed["slug"] == SLUG
    assert filed["title"] == FOUND["title"]
    assert filed["body"].startswith(FOUND["body"])
    assert REASON_A in closing(filed["body"])
    assert "could not be read" not in filed["body"]
    assert {slug: one.kind for slug, one in old.dropped_why.items()} == \
        {OTHER_SLUG: inspection.NOT_WORTH_FILING}

    new = story_inspection._assemble(written_before(
        tmp_path, "written-since",
        kept_extra={RESTATED: True, RESTATEMENT: RESTATEMENTS["body and title"],
                    UNREADABLE: [NOT_WORTH]},
        dropped_extra={DROPPED_AS_WRONG: True, WRONG: EVIDENCE}), ARTIFACT)
    (filed,) = new.assembled
    assert filed["title"] == RESTATED_TITLE
    assert filed["body"].startswith(RESTATED_BODY)
    assert "could not be read" in closing(filed["body"])
    assert {slug: one.kind for slug, one in new.dropped_why.items()} == \
        {OTHER_SLUG: inspection.WRONG_ON_THE_EVIDENCE}


# ==========================================================================
# A verdict carrying none of the new fields, and what nothing routes on
# ==========================================================================


def test_a_verdict_carrying_none_of_the_new_fields_reads_as_before_but_for_the_passage(
        tmp_path, filings):
    """The eleventh criterion's first half. A verdict declining one routed
    finding with a reason and dropping one as not worth filing, carrying none
    of this story's fields: the accounting records no drop as wrong, nothing
    unreadable and no restatement, and its line, the filing line and the
    report say nothing of either; every brief filed is the Inspector's title
    and body with one paragraph closing it. The runs above carrying the drop
    as wrong, a blank drop field and an unusable restatement are where the
    same readings find each."""
    run = run_of(tmp_path, "none-of-the-new-fields", [verdict(decline=[
        declining(SLUG), declining(OTHER_SLUG, reason=REASON_B, small=SMALL)])],
        findings=[FOUND, OTHER_FOUND, THIRD])

    recorded = accounting(run)
    assert recorded[DROPPED_SLUGS] == [OTHER_SLUG]
    assert (recorded[DROPPED_AS_WRONG_SLUGS], recorded[DROPPED_AS_WRONG_COUNT]) \
        == ([], 0)
    assert (recorded[UNREADABLE_DROP_SLUGS], recorded[UNREADABLE_DROP_COUNT]) \
        == ([], 0)
    assert UNREADABLE_RESTATEMENT_SLUGS not in recorded
    for entry in recorded["declined"]:
        assert entry[DROPPED_AS_WRONG] is False, entry
        assert entry[RESTATED] is False, entry
        assert entry[UNREADABLE] == [], entry
        assert WRONG not in entry and RESTATEMENT not in entry, entry

    line = accounting_line(run)
    assert clauses_saying(line, "wrong on the evidence") == []
    assert clauses_saying(line, "could not be read") == []
    (filed,) = inspected.filed_events(run)
    assert inspection.WRONG_ON_THE_EVIDENCE not in filed["message"]
    assert named(run, "wrong") == {}
    assert "could not be read" not in report_of(run)

    for found in (FOUND, THIRD):
        payload = brief(run, found["slug"])
        assert payload["title"] == found["title"]
        opening = found["body"] + "\n\n"
        assert payload["body"].startswith(opening)
        assert "\n\n" not in payload["body"][len(opening):]


def test_nothing_routes_on_the_new_fields(tmp_path, filings):
    """The eleventh criterion's second half. A run beside its control, each
    first verdict asking for a correction and declining a routed finding,
    differing in one thing — the decline carries a drop as wrong and a
    restatement, or it does not. They run the same stages, take the same passes and retries, and end
    with the same status and exit code; what differs is what is filed, which
    is the fields' whole effect."""
    def first(entry: dict) -> dict:
        return verdict(correct=[fixed.correction_of(OTHER_FOUND)], decline=[entry])

    plain = run_of(tmp_path, "routed-plain", [first(declining(SLUG)), PASS],
                   findings=[FOUND, OTHER_FOUND])
    carrying = run_of(tmp_path, "routed-carrying", [first(declining(
        SLUG, wrong=EVIDENCE, restatement=RESTATEMENTS["body and title"])), PASS],
        findings=[FOUND, OTHER_FOUND])

    def routing(run) -> tuple:
        state = run.state
        return (run.code, run.runner.calls, state["status"], state["retry_count"],
                state.get("correction_pass_count"), state.get("repair_pass_count"))

    assert routing(plain) == routing(carrying)
    assert SLUG in queued(plain)
    assert SLUG not in queued(carrying)


# ==========================================================================
# The verifier prompts
# ==========================================================================


#: What each verifier prompt's triage paragraph now says a decline does, each
#: found by the words of the one sentence saying it and held to the words that
#: sentence must also carry — what the instruction says rather than a whole
#: sentence.
NEW_STATEMENTS = {
    "the reason reaches the brief":
        ("reaches the brief the developer triages",
         ("confirmed", "corrected", "collide")),
    "a finding may be restated":
        (f"that entry's {RESTATEMENT}",
         ("without changing which finding it is", "where it is filed")),
    "a finding wrong on the evidence is dropped and kept":
        (f"that entry's {WRONG}", ("evidence", "nothing is filed", "overrule")),
    "a drop field without words drops nothing":
        ("without words", ("drops nothing",)),
}


def triage(text: str) -> str:
    return paragraph_containing(text, DEFAULT_OPENING)


@pytest.mark.parametrize("statement", sorted(NEW_STATEMENTS))
@pytest.mark.parametrize("prompt", verifier_prompts(), ids=lambda p: p.name)
def test_each_verifier_prompt_says_what_a_decline_now_does(prompt, statement):
    """The twelfth criterion, one statement at a time, in each shipped
    verifier prompt's triage paragraph."""
    opening, carried = NEW_STATEMENTS[statement]
    sentence = sentence_carrying(triage(prompt.read_text(encoding="utf-8")),
                                 opening)
    for words in carried:
        assert words in sentence, (words, sentence)


@pytest.mark.parametrize("prompt", verifier_prompts(), ids=lambda p: p.name)
def test_each_inspection_slot_says_the_brief_closes_with_the_judgement(prompt):
    """The paragraph introducing the routed findings says every brief filed
    for one closes with what the verification made of it, names both drop
    fields, says a drop as wrong is kept for the developer to overrule, and
    says a drop field without words drops nothing."""
    slot = slot_paragraph(prompt.read_text(encoding="utf-8"))
    for words in ("closes with what your verification made of it", NOT_WORTH,
                  WRONG, "overrule", "drops nothing"):
        assert words in slot, (words, slot)


def test_the_new_statements_read_the_same_in_both_prompts():
    """Each new statement is the same sentence in each shipped verifier
    prompt, and the slot paragraph is the same paragraph; none of them is a
    sentence the parity walk sets aside, so the walk holds them too."""
    texts = {prompt.name: prompt.read_text(encoding="utf-8")
             for prompt in verifier_prompts()}
    assert len(texts) > 1, texts
    for statement, (opening, _) in NEW_STATEMENTS.items():
        found = {name: sentence_carrying(triage(text), opening)
                 for name, text in texts.items()}
        assert len(set(found.values())) == 1, (statement, found)
        for phrase in PERMITTED_DIVERGENCE_PHRASES:
            assert phrase not in next(iter(found.values())), (statement, phrase)
    assert len({slot_paragraph(text) for text in texts.values()}) == 1


def test_the_same_comparison_tells_a_reworded_statement_apart():
    """Control for the equality above: one word of a new statement changed
    in a copy of one prompt gives a sentence the other prompt does not carry,
    and the statement's own reading reports the word gone."""
    first, second = verifier_prompts()[:2]
    text = first.read_text(encoding="utf-8")
    opening, carried = NEW_STATEMENTS["a finding wrong on the evidence is dropped and kept"]
    reworded = text.replace("for the developer to overrule",
                            "for the developer to reverse", 1)
    assert reworded != text
    changed = sentence_carrying(triage(reworded), opening)
    assert changed != sentence_carrying(
        triage(second.read_text(encoding="utf-8")), opening)
    assert "overrule" not in changed


#: The wordings this story superseded, each of which said or implied that
#: not_worth_filing is the only drop or that its presence alone drops a
#: finding — carried here as literals, so the absence below is a claim about
#: these words rather than about a phrase nobody wrote.
SUPERSEDED = (
    "One left finding is not filed",
    "or is dropped through not_worth_filing, and naming",
    "is the one exception, and it is a drop rather than a decline",
    "Its presence is the signal that the harness should drop it",
    "only this field drops a finding",
)


def says_one_drop(text: str) -> list[str]:
    """The superseded wordings `text` still carries, read over its flowed
    form so a wording that straddles a line break is found."""
    whole = flowed(text)
    return [one for one in SUPERSEDED if one in whole]


def shipped_drop_texts() -> dict[str, str]:
    """Each shipped text that says what drops a finding: both verifier
    prompts, and the verdict schema's descriptions of the declined findings,
    their reason and both drop fields."""
    texts = {prompt.name: prompt.read_text(encoding="utf-8")
             for prompt in verifier_prompts()}
    texts[DECLINED] = VERDICT_SCHEMA["properties"][DECLINED]["description"]
    for field in (REASON, *DROP_FIELDS):
        texts[field] = DECLINED_ITEM["properties"][field]["description"]
    return texts


def test_no_shipped_text_says_not_worth_filing_is_the_only_drop():
    """The twelfth criterion's absence: no prompt and no description of the
    verdict schema carries a superseded wording, and each names the drop as
    wrong; the declined findings' description and each drop field's say a
    drop field present without words drops nothing."""
    texts = shipped_drop_texts()
    for name, text in texts.items():
        assert says_one_drop(text) == [], name
        assert WRONG in flowed(text) or name == WRONG, name
    for name in (DECLINED, *DROP_FIELDS):
        assert "without words" in texts[name], name
        assert "drops nothing" in texts[name], name


@pytest.mark.parametrize("planted", SUPERSEDED)
def test_the_same_reading_reports_a_superseded_wording_planted_back(planted):
    """Control for the absence above: each superseded wording, planted into a
    copy of a shipped prompt across a line break, is reported by the same
    reading."""
    text = verifier_prompts()[0].read_text(encoding="utf-8")
    head, _, tail = planted.partition(" ")
    planted_text = f"{text}\n\n{head}\n{tail}.\n"
    assert says_one_drop(planted_text) == [planted]


# ==========================================================================
# The assistant's prompt
# ==========================================================================


#: What the assistant is told about a reviewed run's drops, each found by the
#: words of the one sentence saying it and held to the words that sentence
#: must also carry.
ASSIST_DUTIES = {
    "reports the drops of a run it reviews":
        ("verification dropped", ("review", "report")),
    "says where the log is kept":
        (JUDGEMENT_LOG, ("history directory", "committed", "branch")),
    "reports each drop with the words and the finding":
        ("Report each drop", ("verification's words", "finding as written")),
    "files an overruled drop as a brief":
        ("overrules", ("filed as a brief",)),
    "says so where there are none":
        ("say so", ("no drop",)),
}


@pytest.mark.parametrize("duty", sorted(ASSIST_DUTIES))
def test_the_assistant_is_told_to_report_a_reviewed_runs_drops(monkeypatch, duty):
    """The thirteenth criterion, one statement at a time, read off the prompt
    the launcher hands to a session, in the paragraph naming the judgement
    log by the file its declaration names."""
    paragraph = paragraph_containing(assist_prompt(monkeypatch), JUDGEMENT_LOG)
    opening, carried = ASSIST_DUTIES[duty]
    sentence = sentence_carrying(paragraph, opening)
    for words in carried:
        assert words in sentence, (words, sentence)


# ==========================================================================
# The history declaration
# ==========================================================================


#: The sentence the declaration used to name the decision log in, as the one
#: log keeping words.
DECISION_LOG_ALONE = "The decision log is the one exception"

#: The inspection log's superseded statement of where which finding went
#: which way is kept.
WHICH_WAY_ELSEWHERE = ("which finding went which way is in the run's own "
                       "events.log and in the outbox entries the inspection "
                       "wrote")


def test_the_history_declaration_names_the_judgement_log_as_keeping_words():
    """The fourteenth criterion. The declaration says logs keep words, with
    the reason — the run directory is deleted and nothing else holds them —
    names the judgement log and the decision log, and no longer says the
    decision log is the one exception. The judgement log's own description
    says it keeps words beside the decision log and why, and that nothing
    routes on it; the inspection log's says which way each finding went is in
    the judgement log rather than only in what is deleted."""
    whole = flowed(CROSS_RUN_SCHEMA["description"])
    said = sentences(whole)
    keeping = [one for one in said if "keep words" in one]
    assert keeping, whole
    assert any("run directory" in one for one in keeping), keeping
    judgement, decision = prose_name(JUDGEMENT_LOG), prose_name(DECISION_LOG)
    naming = [one for one in said if judgement in one]
    assert naming, whole
    assert any("run directory" in one for one in naming), naming
    assert any(decision in one for one in said), whole
    assert DECISION_LOG_ALONE not in whole

    log = flowed(CROSS_RUN_SCHEMA["properties"][JUDGEMENT_LOG]["description"])
    for words in ("keeps words", decision, "run directory", "Nothing routes"):
        assert words in log, (words, log)

    inspection_log = flowed(
        CROSS_RUN_SCHEMA["properties"][inspected.INSPECTION_LOG]["description"])
    assert JUDGEMENT_LOG in inspection_log
    assert WHICH_WAY_ELSEWHERE not in inspection_log


@pytest.mark.parametrize("superseded, where", [
    (DECISION_LOG_ALONE, "description"),
    (WHICH_WAY_ELSEWHERE, "inspection log"),
])
def test_the_same_reading_reports_a_superseded_declaration_planted_back(
        superseded, where):
    """Control for the two absences above: each superseded statement planted
    into a copy of the text it was removed from is found by the same
    search."""
    text = (CROSS_RUN_SCHEMA["description"] if where == "description" else
            CROSS_RUN_SCHEMA["properties"][inspected.INSPECTION_LOG]["description"])
    planted = flowed(f"{text} {superseded}.")
    assert superseded not in flowed(text)
    assert superseded in planted
