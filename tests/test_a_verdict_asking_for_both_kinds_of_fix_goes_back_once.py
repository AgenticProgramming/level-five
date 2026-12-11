"""A passing verdict asking for both kinds of fix goes back once.

When a story's work passes verification, the verdict can still ask for small
fixes: corrections to wording, and repairs to code or tests. A verdict asking
for both used to send the run back for the wording alone and hold the repairs
for the round after, and every round ends with the whole suite run in a fresh
clone and another verification. Since story-310 everything a passing verdict
asks for goes back in one pass, entered at the earliest stage that owns any of
it, and each stage makes its own fixes as the run comes forward again.

This module drives whole runs under the fake runner and reads back what they
did. The subjects:

  * **the one pass** — where it enters, the stages it runs, the one fresh-clone
    run and the one verification after it, which file each stage was granted
    and for how long, and the wording corrected in the file as the repair
    before it left it;
  * **the two records** it writes, each under its own number and holding where
    the pass entered and both counts, in force together and ended together by
    a later pass of either kind, and every field of them declared by the
    schema both are held to;
  * **the allowances** — one of each is spent, and where one kind's is gone the
    other kind goes back without it;
  * **what still waits** — every repair where a roll-back after the verdict
    moved the tree, and the findings of a fix resting on the story's own code
    where a correction names a file of that fix — each named in the routed
    event with why, and answered by the verification the pass returns to. The
    red fresh-clone run, the other cause every repair waits for, is driven in
    `tests/test_pass_grants_expire_with_the_pass.py`, and how a postponed
    repair is answered in
    `tests/test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it.py`;
  * **what each stage is told** — a stage before the one that makes the wording
    fixes is not shown them, the statements say who makes what, and a pass
    carrying one kind is told what it was told before;
  * **a resume partway through**, which carries both halves of the pass or
    ends both;
  * **the one place a run is sent back from**, and that no saved state names a
    pass whose record is not yet written;
  * **a write the disk refuses while the run is being sent back** — a record of
    the pass, or a write made after both records: an event saying the pass was
    routed, in the log or in the run's history, or the state that counts it.
    The run stops with no part of the pass counted and its saved state naming
    no missing record, and run again it makes the pass and completes, whether
    the disk was freed at once or stayed full through the stop;
  * **what this harness ships** — the prompt of the stage each shipped workflow
    has make corrections, and both verifier prompts — read as the subject
    they are.

What a resumed run's account says of each fix is held in
`tests/test_what_became_of_a_finding_is_true_on_every_path.py`, and what it
records of a spent allowance in
`tests/test_a_completed_run_says_what_became_of_its_findings.py`.

Every absence asserted here sits beside a reading where the same input
produced the opposite:

  * "no grant, no record shown" at a stage sits beside the stage of the same
    run that is granted the file or shown the record;
  * "no grant on the retry after the pass" sits beside the grant at the same
    stage within it, and beside the same stage's later edit being undone;
  * "nothing waits" sits beside the runs where something does, read by the
    same reading of the same event and record;
  * "the returning verification is not sent back" sits beside the module above
    whose returning verification, owing an answer to a postponed repair, is;
  * "neither half carries" sits beside the same stop resumed where both do;
  * "no field the schema does not declare" and "no record a saved state names
    is missing" each sit beside the same reading handed one, which it
    reports; and the runs the disk refused a write sit beside the run whose
    writes all succeed, "no part of the pass is counted" beside the same
    counts read once the resumed run has made it;
  * "one function moves a pass count" sits beside the same scan over a source
    with two;
  * "no clause bounds the stage to one record's fixes" sits beside the same
    reading over the shipped paragraph with its qualification taken out.

Nothing here reaches a model. The runs execute workflows the sibling modules
build, so every stage, category, file and artifact name is read off those
definitions.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

import conftest
import disk_faults
import harness_config
import schema_validator
import story_coordinator

import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision as own_code
import test_inspection_findings_reach_the_story as inspected
from test_a_completed_run_says_what_became_of_its_findings import (
    CORRECTION_RECORDED,
    REPAIR_RECORDED,
    VERIFICATION_PASSED,
)
from test_a_resume_carries_a_pass_only_while_no_verification_has_judged_it import (
    events_text,
    since_the_resume,
)
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    REPAIRABLE_PHRASE,
    paragraph_containing,
    shipped_prompt_texts,
)
from test_coordinator_runs_the_suite import (
    runs_after_the_last_verdict,
    runs_before_each_verification,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)
from test_pass_grants_expire_with_the_pass import (
    CORRECTION_COUNT,
    CORRECTION_SCHEMA,
    DEFERRED,
    REPAIR_COUNT,
    REVERTED_EVENT,
    ROUTED_BY,
    both_kinds,
    confine_the_documenter,
    correction_record_of,
    correction_record_path,
    drive,
    per_invocation,
    probe_harness_named,
    rendered_none,
    resumed,
    stopped_after,
    write_correction_record,
    write_repair_record,
)
from test_repair_pass import (  # noqa: F401 - the fixtures the runs configure
    ARTIFACT as REPAIR_ARTIFACT,
    BEHAVIOUR_CATEGORY,
    BEHAVIOUR_FINDING,
    CHECKS_FINDING,
    CORRECTABLE_FINDING,
    CORRECTION_ARTIFACT,
    CORRECTION_ENTRY,
    CORRECTION_FIELD,
    CORRECTION_GRANT_EVENT,
    CORRECTION_ROUTED,
    DOCUMENTING,
    GRANT_EVENT,
    HISTORY_SCHEMA,
    NOTES,
    NOTES_REPAIRED,
    OTHER_NOTES,
    OTHER_NOTES_AT_HEAD,
    OTHER_NOTES_REWORDED,
    PASS,
    REPAIR_FIELD,
    ROUTED,
    STAGE_NAMES,
    VALIDATING,
    VERIFYING,
    WRITING,
    configured_workflow,
    content,
    correcting,
    entry_shape,
    events_of_kind,
    failing_into,
    governed_target,
    grants_per_invocation,
    history_of,
    read_state,
    record_of,
    record_path,
    repairing,
    run_dir_of,
    shipped_definitions,
    the_named_file,
    the_named_file_again,
    write,
)

REPO_ROOT = conftest.HARNESS_ROOT
COORDINATOR_PATH = Path(story_coordinator.__file__)

#: The key a pass record says where its pass entered under, read off the
#: coordinator's own constant.
ENTERS_AT = story_coordinator.PASS_RECORD_ENTERS_AT

live = story_coordinator.pass_record_is_live

# ==========================================================================
# The fixes, the verdicts and the workflow these runs execute
# ==========================================================================

#: The wording fix, made by the stage the correction declaration names; the
#: code fix, made by the first stage; and the fix to a check, made by the
#: stage between them. Each names a file of its own.
WORDING = {**CORRECTABLE_FINDING, "path": OTHER_NOTES,
           "location": f"{OTHER_NOTES} - the title"}
CODE = BEHAVIOUR_FINDING
CHECK = CHECKS_FINDING
assert CORRECTION_ENTRY == DOCUMENTING
assert len({WORDING["path"], CODE["path"], CHECK["path"]}) == 3

#: The rules these runs execute under: the harness's, with the one retry the
#: run below needs to show a grant is gone on the attempt after the pass.
RULES = {**harness_config.load_rules(conftest.HARNESS_ROOT), "max_retries": 1}

#: What one invocation of a stage that reports spending spends, and the run
#: ceiling the resumed runs execute under.
SPENT = 1.0


def harness_for(tmp_path: Path, target: Path, name: str, *,
                corrections: int = 1, repairs: int = 1,
                corrected_at: str | None = None, **workflow_keys) -> Path:
    """The repair-pass module's definition with the documenting stage
    confined, as the grants module confines it, so a grant to that stage is
    observable: an ungranted edit to the notes is undone. `corrections` and
    `repairs` are the two allowances, `corrected_at` the stage that makes
    corrections where a case needs another, and `workflow_keys` what the case
    declares at the workflow's own level."""
    def mutate(stage: dict) -> None:
        confine_the_documenter(stage)
        if stage["name"] == VERIFYING:
            stage["correction_pass"]["budget"] = corrections
            stage["repair_pass"]["budget"] = repairs
            if corrected_at is not None:
                stage["correction_pass"]["stage"] = corrected_at

    return probe_harness_named(tmp_path, target, name, mutate, rules=RULES,
                               **workflow_keys)


def the_other_notes(tree: Path) -> dict:
    """The wording fix, in the file its finding names."""
    write(tree / OTHER_NOTES, OTHER_NOTES_REWORDED)
    return {"modified": [OTHER_NOTES], "created": [], "deleted": []}


#: A later edit to the same file, so undoing it is observable.
OTHER_NOTES_REWORDED_AGAIN = "# Other notes, reworded again on a retry.\n"


def the_other_notes_again(tree: Path) -> dict:
    write(tree / OTHER_NOTES, OTHER_NOTES_REWORDED_AGAIN)
    return {"modified": [OTHER_NOTES], "created": [], "deleted": []}


def waiting_clause(run_dir: Path) -> str:
    """What the run's one correction-pass-routed event says waits, or the
    empty string where it says nothing does."""
    (routed,) = events_of_kind(run_dir, CORRECTION_ROUTED)
    _, found, clause = routed["message"].partition("; deferring ")
    return clause if found else ""


# ==========================================================================
# The one pass
# ==========================================================================


@pytest.fixture
def one_pass(governed_target, tmp_path):
    """The central run: a passing verdict asking for a wording fix and two
    repairs owned by different stages, each stage making its own on the pass,
    then a verdict asking for nothing."""
    harness = harness_for(tmp_path, governed_target, "one-pass-for-both")
    return drive(governed_target, harness,
                 [both_kinds(WORDING, repairable=(CODE, CHECK)), PASS],
                 edits=[None, the_named_file],
                 documenter_edits=[None, the_other_notes])


def test_everything_a_verdict_asks_for_goes_back_in_one_pass(one_pass):
    """The run goes back once, entering at the earliest stage that owns any of
    it and running every stage from there in order, and one fresh-clone run
    and one verification follow. The pass counts once against each allowance
    and spends nothing a retry spends, and its events say it is one pass."""
    code, runner, run_dir = one_pass
    assert code == 0, runner.calls
    state = read_state(run_dir)
    assert state["status"] == "completed"
    assert runner.calls == entry_shape(WRITING)
    assert state["verification_iterations"] == 2
    assert runs_before_each_verification(history_of(run_dir)) == [1, 1]
    assert runs_after_the_last_verdict(history_of(run_dir)) == 0
    assert (state[CORRECTION_COUNT], state[REPAIR_COUNT]) == (1, 1)
    assert state["retry_count"] == 0
    assert not (run_dir / "attempts").exists()

    (corrected,) = events_of_kind(run_dir, CORRECTION_ROUTED)
    (repaired,) = events_of_kind(run_dir, ROUTED)
    for routed in (corrected, repaired):
        assert routed["stage"] == VERIFYING
        assert routed["retry_stage"] == WRITING
        assert "in one pass with" in routed["message"]
    assert f"{CORRECTION_ENTRY} makes the corrections" in corrected["message"]
    assert waiting_clause(run_dir) == ""
    assert schema_validator.validate(history_of(run_dir), HISTORY_SCHEMA) == []


def test_each_stage_is_granted_its_own_findings_files_and_no_others(one_pass):
    """Read off each stage's grant events, grouped by its invocations: none on
    the first, and on the pass the file of each finding the stage owns — the
    repair's stage its repair's file, the correction stage the wording's — and
    no file of another stage's. What each stage changed in its own file
    stands, and nothing was undone."""
    _, _, run_dir = one_pass
    repaired = {WRITING: CODE["path"], VALIDATING: CHECK["path"]}
    for stage in STAGE_NAMES:
        owned = [repaired[stage]] if stage in repaired else []
        worded = [WORDING["path"]] if stage == CORRECTION_ENTRY else []
        assert grants_per_invocation(run_dir, stage, GRANT_EVENT) == \
            [[], owned], stage
        assert grants_per_invocation(run_dir, stage, CORRECTION_GRANT_EVENT) \
            == [[], worded], stage
        assert per_invocation(run_dir, stage, REVERTED_EVENT) == [[], []], stage
    assert content(run_dir, NOTES) == NOTES_REPAIRED
    assert content(run_dir, OTHER_NOTES) == OTHER_NOTES_REWORDED


def test_the_grants_of_both_kinds_end_with_the_pass(governed_target, tmp_path):
    """The verification the pass returns to fails and routes a retry, on which
    each stage edits the file it was granted again. Neither is granted there:
    each edit is undone, put back to what the pass left. The grants within the
    pass, in the same run, are the control."""
    harness = harness_for(tmp_path, governed_target, "grants-of-both-end")
    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds(WORDING, repairable=(CODE,)),
         failing_into(BEHAVIOUR_CATEGORY), PASS],
        edits=[None, the_named_file, the_named_file_again],
        documenter_edits=[None, the_other_notes, the_other_notes_again])
    assert code == 0, runner.calls
    assert read_state(run_dir)["retry_count"] == 1
    for stage, kind, path, kept in (
            (WRITING, GRANT_EVENT, NOTES, NOTES_REPAIRED),
            (DOCUMENTING, CORRECTION_GRANT_EVENT, OTHER_NOTES,
             OTHER_NOTES_REWORDED)):
        assert grants_per_invocation(run_dir, stage, kind) == [[], [path], []]
        reverted = per_invocation(run_dir, stage, REVERTED_EVENT)
        assert [len(one) for one in reverted] == [0, 0, 1], stage
        assert path in reverted[2][0]
        assert content(run_dir, path) == kept, stage


def reworded(text: str) -> str:
    """The wording fix made to the notes as they are found."""
    return text.replace("The notes say", "These notes say")


def test_the_wording_is_corrected_in_the_file_as_the_repair_left_it(
    governed_target, tmp_path,
):
    """The repair and the wording fix name one file. The correction stage finds
    it already repaired and corrects its words there, so the file ends holding
    both."""
    found: list[str] = []

    def rewording_what_it_finds(tree: Path) -> dict:
        found.append((tree / NOTES).read_text(encoding="utf-8"))
        write(tree / NOTES, reworded(found[-1]))
        return {"modified": [NOTES], "created": [], "deleted": []}

    assert reworded(NOTES_REPAIRED) != NOTES_REPAIRED
    harness = harness_for(tmp_path, governed_target, "both-in-one-file")
    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds({**WORDING, "path": NOTES}, repairable=(CODE,)), PASS],
        edits=[None, the_named_file],
        documenter_edits=[None, rewording_what_it_finds])
    assert code == 0, runner.calls
    assert found == [NOTES_REPAIRED]
    assert content(run_dir, NOTES) == reworded(NOTES_REPAIRED)


#: Where a pass carrying both enters, by which of its owners comes first: the
#: repair asked for, the stage that makes corrections, and the earlier of them.
FIRST_OWNERS = {
    "the repair's stage": (CHECK, DOCUMENTING, VALIDATING),
    "the correction stage": (CHECK, WRITING, WRITING),
}


@pytest.mark.parametrize("first", sorted(FIRST_OWNERS))
def test_the_pass_enters_at_whichever_owner_comes_first(
    governed_target, tmp_path, first,
):
    """The entry is the earliest stage in workflow order among the owners,
    whichever kind of fix that stage makes. Each record names the stage making
    its own fixes and both name where the pass entered. A stage before the
    entry does not run again."""
    repair, corrected_at, entered = FIRST_OWNERS[first]
    harness = harness_for(tmp_path, governed_target, "entered-at-the-first-owner",
                          corrected_at=corrected_at)
    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds(WORDING, repairable=(repair,)), PASS])
    assert code == 0, runner.calls
    assert runner.calls == entry_shape(entered)
    correction, repaired = correction_record_of(run_dir), record_of(run_dir)
    assert correction["stage"] == corrected_at
    assert repaired["stage"] == VALIDATING
    assert correction[ENTERS_AT] == repaired[ENTERS_AT] == entered
    assert grants_per_invocation(
        run_dir, corrected_at, CORRECTION_GRANT_EVENT) == [[], [WORDING["path"]]]


# ==========================================================================
# The two records
# ==========================================================================


def undeclared_fields(record: dict) -> list[str]:
    """Every field of a pass record, and of each finding it carries, that the
    schema both kinds of record are held to does not declare."""
    declared = CORRECTION_SCHEMA["properties"]
    of_a_finding = declared["findings"]["items"]["properties"]
    return sorted({key for key in record if key not in declared}
                  | {key for one in record["findings"] for key in one
                     if key not in of_a_finding})


def test_the_pass_writes_both_records_holding_where_it_entered_and_both_counts(
    one_pass,
):
    """Each record is numbered by its own kind and says which stage makes its
    fixes, both say where the pass entered and hold the two counts as they
    stand once both have moved, and the two are in force together. Each
    validates, carrying nothing the schema does not declare. The control for
    that absence is the same record with a field added to it, and to one of
    its findings, which the same reading reports."""
    _, _, run_dir = one_pass
    state = story_coordinator.load_state(run_dir)
    correction, repair = correction_record_of(run_dir), record_of(run_dir)
    for record in (correction, repair):
        assert record["pass"] == 1
        assert record[ENTERS_AT] == WRITING
        assert (record[CORRECTION_COUNT], record[REPAIR_COUNT]) == (1, 1)
        assert live(record, state, 1)
        assert schema_validator.validate(record, CORRECTION_SCHEMA) == []
        assert undeclared_fields(record) == []
    assert correction["stage"] == CORRECTION_ENTRY
    assert correction["findings"] == [WORDING]
    assert DEFERRED not in correction
    assert repair["stage"] == WRITING
    assert repair["findings"] == [{**CODE, "stage": WRITING},
                                  {**CHECK, "stage": VALIDATING}]

    unknown = "a-field-nobody-declared"
    assert undeclared_fields({**repair, unknown: True}) == [unknown]
    assert undeclared_fields(
        {**repair, "findings": [{**CODE, unknown: True}]}) == [unknown]


#: The verdict the pass returns to, asking for another pass of each make, and
#: the counts the run ends on.
LATER_PASSES = {
    "both kinds": (both_kinds(WORDING, repairable=(CODE,)), (2, 2)),
    "corrections alone": (correcting(WORDING), (2, 1)),
    "repairs alone": (repairing(CODE), (1, 2)),
}


@pytest.mark.parametrize("later", sorted(LATER_PASSES))
def test_a_later_pass_of_either_kind_ends_both_records(
    governed_target, tmp_path, later,
):
    """A pass carrying both, then another pass: whichever kinds the later one
    carries, neither of the first pass's records is in force any longer, and
    the later pass's are, each under the next number of its kind. The records
    the central run ends on, both still in force, are the control."""
    verdict, counts = LATER_PASSES[later]
    harness = harness_for(tmp_path, governed_target, "a-later-pass",
                          corrections=2, repairs=2)
    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds(WORDING, repairable=(CODE,)), verdict, PASS])
    assert code == 0, runner.calls
    state = story_coordinator.load_state(run_dir)
    assert (state.correction_pass_count, state.repair_pass_count) == counts
    for number, read, path_of in (
            (counts[0], correction_record_of, correction_record_path),
            (counts[1], record_of, record_path)):
        assert not live(read(run_dir, 1), state, 1)
        if number == 2:
            record = read(run_dir, 2)
            assert record["pass"] == 2
            assert (record[CORRECTION_COUNT], record[REPAIR_COUNT]) == counts
            assert live(record, state, 1)
        else:
            assert not path_of(run_dir, 2).exists()


# ==========================================================================
# The allowances
# ==========================================================================

#: Each kind whose allowance a first verdict asking for it alone spends: that
#: verdict, the event saying the second verdict met the spent allowance, and
#: the stage the other kind enters at when it goes back without it.
SPENT_ALLOWANCES = {
    "corrections": (correcting(WORDING), CORRECTION_RECORDED, WRITING),
    "repairs": (repairing(CODE), REPAIR_RECORDED, CORRECTION_ENTRY),
}


@pytest.mark.parametrize("spent", sorted(SPENT_ALLOWANCES))
def test_where_one_allowance_is_spent_the_other_kind_goes_back_alone(
    governed_target, tmp_path, spent,
):
    """One pass of each kind is allowed, and the first verdict spends one. The
    second asks for both: the kind with nothing left is recorded as abandoned
    on that verdict, and the other goes back exactly as where it is asked for
    alone — entering where it enters alone, told what it is told alone, with
    one of its own allowance spent and nothing postponed."""
    first, recorded, entered = SPENT_ALLOWANCES[spent]
    harness = harness_for(tmp_path, governed_target, f"spent-on-{spent}")
    code, runner, run_dir = drive(
        governed_target, harness,
        [first, both_kinds(WORDING, repairable=(CODE,)), PASS])
    assert code == 0, runner.calls
    state = read_state(run_dir)
    assert (state[CORRECTION_COUNT], state[REPAIR_COUNT]) == (1, 1)
    assert runner.calls[-len(STAGE_NAMES[STAGE_NAMES.index(entered):]):] == \
        STAGE_NAMES[STAGE_NAMES.index(entered):]

    (abandoned,) = events_of_kind(run_dir, recorded)
    _, second, _ = events_of_kind(run_dir, VERIFICATION_PASSED)
    assert abandoned["sequence"] > second["sequence"]
    assert abandoned["abandoned"] == 1
    if spent == "corrections":
        assert WORDING["location"] in abandoned["message"]
        record = record_of(run_dir)
        assert record["statement"] == story_coordinator.repair_pass_statement(
            WRITING, clean_clone_checked=True)
        assert not correction_record_path(run_dir, 2).exists()
    else:
        assert CODE["location"] in abandoned["message"]
        record = correction_record_of(run_dir)
        assert record["statement"] == \
            story_coordinator.correction_pass_statement(CORRECTION_ENTRY)
        assert DEFERRED not in record
        assert waiting_clause(run_dir) == ""
        assert not record_path(run_dir, 2).exists()
    assert record[ENTERS_AT] == record["stage"] == entered


# ==========================================================================
# What still waits
# ==========================================================================

CHANGED = own_code.CHANGED
DECIDED_FIX = own_code.deciding()
OUTSIDE_THE_FIX = own_code.ON_THE_TEST
SLUG = own_code.SLUG


def correction_naming(path: str) -> dict:
    """The sibling module's correctable finding, about the words of `path`."""
    return {**inspected.CORRECTABLE_FINDING, "path": path,
            "location": f"{path} - the docstring"}


#: What waits of a verdict's repairs, by what its corrections name and what is
#: known of the tree: the repairs, the corrections, why the tree is untested,
#: and the repairs expected to wait. The decided fix spans the changed file and
#: the test beside it; the last repair is in no file of it. Each case holding
#: the fix back sits beside one that differs in the one thing holding it.
FIX_AND_ANOTHER = [*own_code.FIX, own_code.OUTSIDE]
WAITS = {
    "a correction names the decided file": (
        FIX_AND_ANOTHER, [CHANGED], "", list(own_code.FIX)),
    "a correction names the fix's other file": (
        FIX_AND_ANOTHER, [own_code.CHANGED_TEST], "", list(own_code.FIX)),
    "a correction names no file of the fix": (
        FIX_AND_ANOTHER, [own_code.OUTSIDE["path"]], "", []),
    "the decision cites a source instead": (
        [own_code.deciding(decided.CHOSEN), *FIX_AND_ANOTHER[1:]], [CHANGED],
        "", []),
    "the tree is untested": (
        FIX_AND_ANOTHER, [own_code.OUTSIDE["path"]], "MARKER-UNTESTED",
        FIX_AND_ANOTHER),
    "no correction goes back": (FIX_AND_ANOTHER, [], "MARKER-UNTESTED", []),
}


@pytest.mark.parametrize("case", sorted(WAITS))
def test_a_repair_waits_only_where_it_cannot_be_built_in_the_pass(case):
    """The coordinator's one reading of what waits, over each thing that
    decides it. A repair that waits carries why: the tree's reason where no
    suite run has tested it, and the shared file where a correction names
    one."""
    repairs, corrected, untested, expected = WAITS[case]
    waiting = story_coordinator.repairs_that_wait(
        repairs, [correction_naming(path) for path in corrected], (SLUG,),
        untested=untested)
    assert [one.finding for one in waiting] == expected
    for one in waiting:
        assert (untested or corrected[0]) in one.reason


def record_in(run, artifact: str, number: int = 1) -> dict:
    """One pass record a run of the sibling fixture wrote."""
    return json.loads((run.run_dir / story_coordinator.correction_pass_result_file(
        artifact, number)).read_text(encoding="utf-8"))


def test_every_repair_waits_where_a_roll_back_moved_the_tree_after_the_verdict(
    tmp_path,
):
    """The second verdict rejects the decision the first pass's repair rested
    on, and asks for a wording fix and for another repair. The roll-back moves
    the tree the verdict's suite run tested, so the wording fix goes back and
    the repair waits, named with that reason. The verification the pass
    returns to is given a run of the rolled-back tree and asks for the repair
    again, and only then does a repair pass carry it."""
    run = own_code.drive(tmp_path, "rolled-back-beside-both", [
        own_code.standing_verdict(),
        {**own_code.REJECTING_AND_CORRECTING,
         "repairable_findings": [dict(OUTSIDE_THE_FIX)]},
        inspected.repairing(OUTSIDE_THE_FIX), PASS],
        repairs=[own_code.ON_A_STORY_LINE],
        materialize=own_code.materialize_checking)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 2

    (rolled,) = inspected.events_of_kind(run, own_code.ROLLED_BACK)
    (corrected,) = inspected.events_of_kind(run, CORRECTION_ROUTED)
    _, repaired = inspected.events_of_kind(run, ROUTED)
    _, _, returned, _ = inspected.events_of_kind(run, VERIFICATION_PASSED)
    assert rolled["sequence"] < corrected["sequence"] < returned["sequence"] \
        < repaired["sequence"]
    assert corrected["message"].endswith(
        f"{OUTSIDE_THE_FIX['location']}, because "
        f"{story_coordinator.WAITS_FOR_A_RUN_OF_THE_ROLLED_BACK_TREE}")
    correction = record_in(run, inspected.CORRECTION_ARTIFACT)
    assert correction[DEFERRED] == [OUTSIDE_THE_FIX]
    assert undeclared_fields(correction) == []
    later = record_in(run, decided.REPAIR_ARTIFACT, 2)
    assert later["findings"] == [{**OUTSIDE_THE_FIX, "stage": own_code.WRITING}]
    assert later[story_coordinator.CLEAN_CLONE_CHECKED] is True


#: The wording fix the correcting stage of the runs below makes in the changed
#: file: a line of its own at the end, so it stands apart from the repair.
WORDING_LINE = "# MARKER-WORDING what the helper returns, in the words it needs\n"


def worded(text: str) -> str:
    return text + WORDING_LINE


class WordingRunner(own_code.StoryRunner):
    """The sibling's runner, whose correcting stage, on every turn after its
    first, makes the wording fix in the changed file unless the file already
    carries it, and records it beside what it changed before."""

    def __call__(self, prompt, *, stage, cwd=None, **declared):
        result = super().__call__(prompt, stage=stage, cwd=cwd, **declared)
        if stage == inspected.CORRECTION_ENTRY and self.calls.count(stage) > 1:
            path = Path(cwd) / CHANGED
            found = path.read_text(encoding="utf-8")
            if WORDING_LINE not in found:
                path.write_text(worded(found), encoding="utf-8")
            inspected._write(
                self.run_dir / conftest.TESTER_CHANGED_FILES,
                {"modified": [own_code.CHANGED_TEST, CHANGED], "created": [],
                 "deleted": []})
        return result


assert inspected.CORRECTION_ENTRY == own_code.VALIDATING


def standing_beside_a_correction_of(path: str) -> dict:
    """The decided repair resting on the story's own code, a repair outside
    its fix, and a wording fix in `path`. Two calls differ in that file
    alone."""
    return {**own_code.standing_verdict(),
            "correctable_findings": [correction_naming(path)]}


def test_a_fix_on_the_storys_own_code_waits_where_a_wording_fix_shares_its_file(
    tmp_path,
):
    """The wording fix names the file of the decided fix, so that fix waits and
    the repair outside it goes back in the pass. The event names the fix with
    the file it shares and does not name the repair that went. The returning
    verification asks for the fix again and it is made on a checkpoint that
    already holds the wording, so when the verification after that rejects its
    decision, the roll-back takes the repair and leaves the wording."""
    run = own_code.drive(tmp_path, "sharing-a-file", [
        standing_beside_a_correction_of(CHANGED),
        inspected.repairing(own_code.deciding()), decided.rejecting(SLUG), PASS],
        repairs=[own_code.STORY_TEXT, worded(own_code.ON_A_STORY_LINE)],
        materialize=own_code.materialize_checking, runner_class=WordingRunner)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 2

    correction = record_in(run, inspected.CORRECTION_ARTIFACT)
    assert correction[DEFERRED] == [DECIDED_FIX]
    went = record_in(run, decided.REPAIR_ARTIFACT)
    assert went["findings"] == [{**OUTSIDE_THE_FIX, "stage": own_code.WRITING}]
    assert story_coordinator.STORY_CODE not in went
    clause = waiting_clause(run.run_dir)
    assert f"{DECIDED_FIX['location']}, because " in clause
    assert CHANGED in clause.split(", because ", 1)[1]
    assert OUTSIDE_THE_FIX["location"] not in clause

    # The checkpoint is taken for the pass that carries the fix, after the
    # verification that asked for it again.
    (checkpointed,) = inspected.events_of_kind(run, own_code.CHECKPOINTED)
    _, returned, _, _ = inspected.events_of_kind(run, VERIFICATION_PASSED)
    assert checkpointed["sequence"] > returned["sequence"]
    later = record_in(run, decided.REPAIR_ARTIFACT, 2)
    assert undeclared_fields(later) == []

    assert len(inspected.events_of_kind(run, own_code.ROLLED_BACK)) == 1
    assert own_code.in_tree(run) == worded(own_code.STORY_TEXT)


#: The rule that holds such a fix back, taken out: with it gone, the fix goes
#: back in the same pass as the wording fix in its file.
NOTHING_HELD_BACK = (
    "        if shared is None:\n"
    "            continue\n",
    "        continue\n")


def test_without_that_rule_a_rejected_decision_takes_the_wording_fix_with_it(
    tmp_path,
):
    """The control for the wording surviving above, and why the fix waits. The
    same first verdict under a coordinator that holds nothing back makes the
    fix and the wording in one pass, over a checkpoint taken before either. The
    verification it returns to rejects the decision, and putting the whole file
    back to that checkpoint leaves neither."""
    module = conftest.load_mutant(COORDINATOR_PATH, [NOTHING_HELD_BACK],
                                  name="mutant_nothing_held_back",
                                  tmp_path=tmp_path)
    run = own_code.drive(tmp_path, "holding-nothing-back", [
        standing_beside_a_correction_of(CHANGED), decided.rejecting(SLUG), PASS],
        repairs=[own_code.ON_A_STORY_LINE],
        materialize=own_code.materialize_checking, runner_class=WordingRunner,
        module=module)
    assert run.code == 0, run.messages
    went = record_in(run, decided.REPAIR_ARTIFACT)
    assert [one["location"] for one in went["findings"]] == [
        DECIDED_FIX["location"], OUTSIDE_THE_FIX["location"]]
    assert len(inspected.events_of_kind(run, own_code.ROLLED_BACK)) == 1
    assert own_code.in_tree(run) == own_code.STORY_TEXT


def test_the_same_fix_goes_back_beside_a_wording_fix_in_another_file(tmp_path):
    """The control for the fix that waits: the same verdict with the wording
    fix in a file no finding of the fix names. Everything goes back in the one
    pass, the checkpoint taken before it is routed, and nothing waits; the
    repair stands and its decision is recorded."""
    run = own_code.drive(tmp_path, "sharing-no-file", [
        standing_beside_a_correction_of(own_code.SIBLING), PASS],
        repairs=[own_code.ON_A_STORY_LINE],
        materialize=own_code.materialize_checking)
    assert run.code == 0, run.messages
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 1
    assert waiting_clause(run.run_dir) == ""
    assert DEFERRED not in record_in(run, inspected.CORRECTION_ARTIFACT)
    went = record_in(run, decided.REPAIR_ARTIFACT)
    assert [one["location"] for one in went["findings"]] == [
        DECIDED_FIX["location"], OUTSIDE_THE_FIX["location"]]
    assert undeclared_fields(went) == []
    (checkpointed,) = inspected.events_of_kind(run, own_code.CHECKPOINTED)
    (routed,) = inspected.events_of_kind(run, CORRECTION_ROUTED)
    assert checkpointed["sequence"] < routed["sequence"]
    assert own_code.in_tree(run) == own_code.ON_A_STORY_LINE
    assert len(decided.decision_records(run)) == 1


def test_a_repair_refused_as_the_pass_is_decided_leaves_the_corrections_to_go_alone(
    tmp_path, monkeypatch,
):
    """Git refuses the checkpoint the only repair of the verdict needs, so the
    repair is refused as the pass is being decided and nothing is left to send
    back but the wording fix. The pass is then one of corrections alone: it
    enters where the corrections are made, spends their allowance and not the
    repairs', writes one record and is told what such a pass is told. The run
    above, whose checkpoint git made, is the control: there the repair goes
    back and both allowances move."""
    own_code.git_refuses(monkeypatch, own_code.CHECKPOINT_COMMIT)
    run = own_code.drive(tmp_path, "no-checkpoint-beside-a-correction", [
        {**inspected.repairing(own_code.deciding()),
         "correctable_findings": [correction_naming(own_code.SIBLING)]}, PASS])
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    (refusal,) = inspected.events_of_kind(run, decided.DECISION_REFUSED)
    assert own_code.FAULT in refusal["message"]

    stages = inspected.STAGE_NAMES
    entry = inspected.CORRECTION_ENTRY
    assert run.runner.calls == [*stages, *stages[stages.index(entry):]]
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 0
    assert inspected.events_of_kind(run, ROUTED) == []
    assert not (run.run_dir / story_coordinator.repair_pass_result_file(
        decided.REPAIR_ARTIFACT, 1)).exists()
    correction = record_in(run, inspected.CORRECTION_ARTIFACT)
    assert correction[ENTERS_AT] == correction["stage"] == entry
    assert (correction[CORRECTION_COUNT], correction[REPAIR_COUNT]) == (1, 0)
    assert DEFERRED not in correction
    assert correction["statement"] == \
        story_coordinator.correction_pass_statement(entry)


def test_a_returning_verification_naming_no_fix_the_pass_made_is_not_sent_back(
    tmp_path, filings,
):
    """Both fixes went back, and the returning verification asks for nothing
    and declines nothing. Only a postponed repair has to be answered by name,
    so it is not sent back, though the judging stage declares a re-run to send
    it with, and the run completes with both findings repaired. This workflow
    declares no fresh-clone run, so the repair went back on the verdict
    alone. The sibling module's runs whose repair did wait are the control:
    the same readings find the send-back there."""
    run = fixed.run_of(tmp_path, "nothing-owed", [fixed.BOTH_KINDS, PASS],
                       findings=fixed.BOTH_ROUTED)
    assert run.state["correction_pass_count"] == 1
    assert run.state["repair_pass_count"] == 1
    assert fixed.self_routes(run) == []
    assert inspected.events_of_kind(run, fixed.SELF_ROUTED) == []
    assert run.runner.calls.count(fixed.JUDGING) == 2
    assert sorted(fixed.accounting(run)["acted_on_slugs"]) == \
        sorted([fixed.SLUG, fixed.OTHER_SLUG])
    assert record_in(run, decided.REPAIR_ARTIFACT)[
        story_coordinator.CLEAN_CLONE_CHECKED] is False
    assert filings == []


# ==========================================================================
# What each stage is told
# ==========================================================================


def test_only_the_stage_making_the_wording_fixes_and_those_after_it_are_shown_them(
    one_pass,
):
    """Every stage of the pass is shown the repair record. The correction
    record is shown from the stage that makes the corrections on, the
    verification the pass returns to included, and a stage before it is shown
    none. Before the pass no stage was shown either."""
    _, runner, run_dir = one_pass
    correction = correction_record_path(run_dir).read_text(encoding="utf-8")
    repair = record_path(run_dir).read_text(encoding="utf-8")
    for stage in STAGE_NAMES:
        before, within = runner.prompts[stage]
        assert rendered_none(CORRECTION_FIELD, before), stage
        assert rendered_none(REPAIR_FIELD, before), stage
        assert repair in within, stage
        shown = STAGE_NAMES.index(stage) >= STAGE_NAMES.index(CORRECTION_ENTRY)
        assert (correction in within) is shown, stage
        assert rendered_none(CORRECTION_FIELD, within) is not shown, stage


#: What the two statements say of a pass carrying both kinds, as phrases of
#: the text each stage is handed.
CORRECTING_BESIDE_REPAIRS = (
    f"This one pass carries both kinds, and entered the workflow at {WRITING}",
    f"which {CORRECTION_ENTRY} makes",
    "in the files as the stages before it left them",
    f"Make the repairs the repair record gives {CORRECTION_ENTRY} as well",
)
REPAIRING_BESIDE_CORRECTIONS = (
    "This one pass carries wording fixes too",
    f"{CORRECTION_ENTRY} alone makes them",
    "in the files as the stages before it left them",
    "makes its own repairs as well",
)


def test_the_statements_say_the_pass_carries_both_and_which_stage_makes_what(
    one_pass,
):
    """The correction record's statement says the pass carries both kinds, that
    the correction stage makes the wording fixes in the files as the stages
    before it left them, and that it makes its own repairs too. The repair
    record's says the same of the stage that makes the wording fixes. A pass
    carrying one kind, below, is told none of it."""
    _, _, run_dir = one_pass
    for phrase in CORRECTING_BESIDE_REPAIRS:
        assert phrase in correction_record_of(run_dir)["statement"], phrase
    for phrase in REPAIRING_BESIDE_CORRECTIONS:
        assert phrase in record_of(run_dir)["statement"], phrase


#: A verdict carrying one kind: what it asks for, the stage it enters, how its
#: record is read, the event saying it was routed, and the count it spends.
ONE_KIND = {
    "corrections": (correcting(WORDING), CORRECTION_ENTRY, correction_record_of,
                    CORRECTION_ROUTED, (1, 0)),
    "repairs": (repairing(CODE), WRITING, record_of, ROUTED, (0, 1)),
}


@pytest.mark.parametrize("kind", sorted(ONE_KIND))
def test_a_pass_carrying_one_kind_is_said_and_told_nothing_of_the_other(
    governed_target, tmp_path, kind,
):
    """A verdict carrying one kind enters at that kind's own stage and spends
    that kind's allowance alone, and neither its routed event nor what its
    stages are told mentions the other kind. The pass carrying both, above, is
    the control for each phrase looked for."""
    verdict, entered, read, event, counts = ONE_KIND[kind]
    harness = harness_for(tmp_path, governed_target, f"one-kind-{kind}")
    code, runner, run_dir = drive(governed_target, harness, [verdict, PASS])
    assert code == 0, runner.calls
    assert runner.calls == entry_shape(entered)
    state = read_state(run_dir)
    assert (state[CORRECTION_COUNT], state[REPAIR_COUNT]) == counts
    record = read(run_dir)
    assert record[ENTERS_AT] == record["stage"] == entered
    for phrase in (*CORRECTING_BESIDE_REPAIRS, *REPAIRING_BESIDE_CORRECTIONS):
        assert phrase not in record["statement"], phrase
    (routed,) = events_of_kind(run_dir, event)
    assert "in one pass with" not in routed["message"]
    assert routed["retry_stage"] == entered


# ==========================================================================
# A resume partway through the pass
# ==========================================================================


def test_a_resume_between_the_code_fix_and_the_wording_makes_the_wording_fix(
    governed_target, tmp_path,
):
    """The pass's code fix is made and the run ceiling stops the run before the
    stage after it. The resume enters there — after the repair and before the
    stage that makes the corrections — and both halves of the pass carry: the
    correction stage is granted the wording's file and its edit stands, beside
    the repair the stopped entry made. Every stage the resume runs is shown
    the repair record, and the correction record from the correction stage on.

    The re-entry records that each half carries, saying the pass entered at
    the repair's stage. Decided by the correction record's own stage, the
    record of that half would say it ends here, because the resume enters
    before that stage. Both records are the first of their kind in this run,
    so what ending one half alone does to its record's force is asked below,
    of records numbered differently. The resume entering before the pass,
    below, is the control for the edit that stands here, which is undone
    there."""
    harness = harness_for(tmp_path, governed_target, "resumed-between",
                          max_run_cost_usd=SPENT)
    code, runner, run_dir = drive(
        governed_target, harness, [both_kinds(WORDING, repairable=(CODE,))],
        edits=[None, the_named_file], costs={WRITING: SPENT / 2})
    assert code == 2, runner.calls
    assert runner.calls == [*STAGE_NAMES, WRITING]
    stopped = read_state(run_dir)
    assert stopped["stopped_on_cost"] is True
    between = stopped["current_stage"]
    assert STAGE_NAMES.index(WRITING) < STAGE_NAMES.index(between) \
        < STAGE_NAMES.index(CORRECTION_ENTRY)

    code, runner, run_dir = drive(governed_target, harness, [PASS],
                                  documenter_edits=[the_other_notes])
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES[STAGE_NAMES.index(between):]
    (grant,) = since_the_resume(run_dir, CORRECTION_GRANT_EVENT, DOCUMENTING)
    assert OTHER_NOTES in grant
    assert since_the_resume(run_dir, REVERTED_EVENT, DOCUMENTING) == []
    assert content(run_dir, OTHER_NOTES) == OTHER_NOTES_REWORDED
    assert content(run_dir, NOTES) == NOTES_REPAIRED

    correction = correction_record_path(run_dir).read_text(encoding="utf-8")
    repair = record_path(run_dir).read_text(encoding="utf-8")
    for stage in runner.calls:
        (prompt,) = runner.prompts[stage]
        shown = STAGE_NAMES.index(stage) >= STAGE_NAMES.index(CORRECTION_ENTRY)
        assert repair in prompt, stage
        assert (correction in prompt) is shown, stage

    decisions = read_state(run_dir)["pass_carry"]
    assert sorted(one["kind"] for one in decisions) == ["correction", "repair"]
    for decision in decisions:
        assert decision["carries"] is True
        assert decision[ENTERS_AT] == WRITING
        assert events_text(run_dir).count(
            story_coordinator.pass_carry_line(decision)) == 1


#: Where a resume of a pass stopped at its own entry enters, and whether the
#: pass carries into it.
RESUMES = {"where the pass entered": (None, True),
           "before the pass": (WRITING, False)}


@pytest.mark.parametrize("where", sorted(RESUMES))
def test_a_resume_at_the_pass_entry_carries_both_halves_and_one_before_it_neither(
    governed_target, tmp_path, where,
):
    """The pass enters at the second stage and the ceiling stops it there.
    Resumed there, both halves apply: the check's file is granted to its stage,
    the wording's to the correction stage, whose edit stands, and the records
    are shown. Resumed at the stage before, neither does: no grant, the same
    edit undone, and no stage shown either record. The two runs differ in the
    entry alone, and each is the other's control."""
    start_stage, carried = RESUMES[where]
    harness = harness_for(tmp_path, governed_target, "resumed-at-the-entry",
                          max_run_cost_usd=SPENT)
    code, runner, run_dir = drive(
        governed_target, harness, [both_kinds(WORDING, repairable=(CHECK,))],
        costs={VERIFYING: SPENT})
    assert code == 2, runner.calls
    assert runner.calls == STAGE_NAMES
    assert read_state(run_dir)["current_stage"] == VALIDATING

    code, runner, run_dir = drive(governed_target, harness, [PASS],
                                  documenter_edits=[the_other_notes],
                                  start_stage=start_stage)
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES[
        STAGE_NAMES.index(start_stage or VALIDATING):]
    grants = (since_the_resume(run_dir, GRANT_EVENT, VALIDATING),
              since_the_resume(run_dir, CORRECTION_GRANT_EVENT, DOCUMENTING))
    assert [len(one) for one in grants] == ([1, 1] if carried else [0, 0])
    undone = since_the_resume(run_dir, REVERTED_EVENT, DOCUMENTING)
    assert len(undone) == (0 if carried else 1)
    assert content(run_dir, OTHER_NOTES) == (
        OTHER_NOTES_REWORDED if carried else OTHER_NOTES_AT_HEAD)
    (prompt,) = runner.prompts[VERIFYING]
    assert rendered_none(CORRECTION_FIELD, prompt) is not carried
    assert rendered_none(REPAIR_FIELD, prompt) is not carried
    assert [one["carries"] for one in read_state(run_dir)["pass_carry"]] == \
        [carried, carried]


@pytest.mark.parametrize("judged", [False, True],
                         ids=["no verification judged it",
                              "a verification judged it"])
@pytest.mark.parametrize("entered", STAGE_NAMES)
def test_both_records_of_one_pass_are_in_force_or_neither_is(
    tmp_path, entered, judged,
):
    """Asked of the coordinator's own decision for every stage a resume can
    enter: the pass entered at the second stage, and its two records are both
    in force on the resumed entry's first attempt, or neither is. They are
    where the resume enters at that stage or a later one and no verification
    has judged the pass, though the correction record's own stage is later
    than its entry. The cases where they are and are not are each other's
    controls.

    The run took a repair pass before this one, so the pass carrying both is
    its second repair pass and its first correction pass. A resume's decision
    is matched to a record by that number, so with the two numbered alike the
    decision made for the repair record would stand for the correction record
    whatever was decided about it."""
    of_the_pass = {CORRECTION_COUNT: 1, REPAIR_COUNT: 2, ENTERS_AT: VALIDATING}
    repair = write_repair_record(tmp_path, stage=VALIDATING, **{"pass": 2},
                                 **of_the_pass)
    correction = write_correction_record(tmp_path, **of_the_pass)
    assert correction["pass"] != repair["pass"]
    assert STAGE_NAMES.index(correction["stage"]) > STAGE_NAMES.index(VALIDATING)
    state = resumed(tmp_path, stopped_after(
        repair, verifications=repair[ROUTED_BY] + (1 if judged else 0)), entered)
    carried = not judged and (
        STAGE_NAMES.index(entered) >= STAGE_NAMES.index(VALIDATING))
    assert [live(one, state, 1) for one in (correction, repair)] == \
        [carried, carried]


# ==========================================================================
# One place sends a run back, and no state names a record not yet written
# ==========================================================================

#: Each kind of pass's count on the run's state and the artifact its records
#: are named for in the fixture's definition.
COUNTED = ((CORRECTION_COUNT, CORRECTION_ARTIFACT), (REPAIR_COUNT, REPAIR_ARTIFACT))


def records_not_there(run_dir: Path, state) -> list[str]:
    """Every pass record a state names by its counts that the run directory
    does not hold."""
    names = [story_coordinator.correction_pass_result_file(artifact, number)
             for field, artifact in COUNTED
             for number in range(1, getattr(state, field) + 1)]
    return [name for name in names if not (run_dir / name).is_file()]


def test_no_saved_state_names_a_pass_whose_record_is_not_written(
    governed_target, tmp_path, monkeypatch,
):
    """Asked at every save of a run whose pass carries both: each record the
    saved counts name is already in the run directory, so a run stopped at any
    of them resumes on records it can read. The two counts move together, with
    no save between them. The control is the same reading of the finished run
    under counts one pass ahead of its records, which names the missing
    ones."""
    saved: list[tuple[int, int]] = []
    missing: list[str] = []
    real = story_coordinator.save_state

    def watching(run_dir: Path, state) -> None:
        real(run_dir, state)
        saved.append((state.correction_pass_count, state.repair_pass_count))
        missing.extend(records_not_there(Path(run_dir), state))

    monkeypatch.setattr(story_coordinator, "save_state", watching)
    harness = harness_for(tmp_path, governed_target, "saved-states")
    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds(WORDING, repairable=(CODE,)), PASS])
    assert code == 0, runner.calls
    assert set(saved) == {(0, 0), (1, 1)}
    assert missing == []

    ahead = story_coordinator.load_state(run_dir)
    ahead.correction_pass_count += 1
    ahead.repair_pass_count += 1
    assert len(records_not_there(run_dir, ahead)) == 2


#: Each record of a pass carrying both, by where the pass writes it.
REFUSED_RECORDS = {"the correction record": correction_record_path,
                   "the repair record": record_path}


@pytest.mark.parametrize("refused", sorted(REFUSED_RECORDS))
def test_a_run_that_could_not_write_a_pass_record_resumes_and_makes_the_pass(
    governed_target, tmp_path, monkeypatch, refused,
):
    """The disk refuses one record of the pass, once. The run stops recorded
    as one that could not write, at the verification that asked for the pass,
    and the state it saved names no record that is not there. Run again with
    nothing changed, the story is not refused: it enters at that verification,
    whose verdict asks for the same fixes, and the pass goes back. It spends
    one of each allowance, both fixes stand and the run completes.

    Where the repair record is the one refused, the correction record is
    already on the disk, under a number the saved state does not reach. The
    verification the resume enters at is shown neither record, while the one
    the pass returns to is shown both. The pass writes over the record left
    behind: both records on the disk at the end are the resumed entry's.

    The test above is the control: the same verdict in a run whose writes all
    succeed. The stopped state, read as though it had counted the pass, names
    the refused record as missing."""
    harness = harness_for(tmp_path, governed_target, "record-refused")
    path = REFUSED_RECORDS[refused](run_dir_of(governed_target))
    disk = disk_faults.Disk(disk_faults.on(path))
    with disk.installed(monkeypatch):
        code, runner, run_dir = drive(
            governed_target, harness,
            [both_kinds(WORDING, repairable=(CODE,))])
    # The fault the case is about is the one the run met.
    assert [one.path for one in disk.refused] == [disk_faults.absolute(path)]
    assert code == 2, runner.calls
    assert runner.calls == STAGE_NAMES
    stopped = story_coordinator.load_state(run_dir)
    assert stopped.status == "escalated"
    assert stopped.stopped_on_failed_write is True
    assert stopped.current_stage == VERIFYING
    assert records_not_there(run_dir, stopped) == []
    if refused == "the repair record":
        assert correction_record_path(run_dir).is_file()

    counted = story_coordinator.load_state(run_dir)
    counted.correction_pass_count += 1
    counted.repair_pass_count += 1
    assert path.name in records_not_there(run_dir, counted)

    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds(WORDING, repairable=(CODE,)), PASS],
        edits=[the_named_file], documenter_edits=[the_other_notes])
    assert code == 0, runner.calls
    assert runner.calls == [
        VERIFYING, *STAGE_NAMES[STAGE_NAMES.index(WRITING):]]
    entered, returned_to = runner.prompts[VERIFYING]
    for shown in (CORRECTION_FIELD, REPAIR_FIELD):
        assert rendered_none(shown, entered)
        assert not rendered_none(shown, returned_to)
    state = read_state(run_dir)
    assert state["status"] == "completed"
    assert state["resume_count"] == 1
    assert (state[CORRECTION_COUNT], state[REPAIR_COUNT]) == (1, 1)
    for record in (correction_record_of(run_dir), record_of(run_dir)):
        assert record[story_coordinator.PASS_RECORD_ENTRY] == 1
    assert content(run_dir, NOTES) == NOTES_REPAIRED
    assert content(run_dir, OTHER_NOTES) == OTHER_NOTES_REWORDED


#: Each write refused once both records are on the disk: the file it is made
#: on, and which write of that file it is from then on. The run's history takes
#: each routed event in a write of its own, the correction pass's first.
AFTER_THE_RECORDS = {
    "the first routed event": ("events.log", 1),
    "the run's history, adding the second routed event": (
        "execution-history.json", 2),
    "the state that counts the pass": ("state.json", 1),
}


@pytest.mark.parametrize("stays_full", [False, True],
                         ids=["the disk freed", "the disk full from then on"])
@pytest.mark.parametrize("refused", sorted(AFTER_THE_RECORDS))
def test_a_run_that_could_not_write_after_its_pass_records_resumes_and_makes_the_pass(
    governed_target, tmp_path, monkeypatch, refused, stays_full,
):
    """Both records of the pass are on the disk, and a write made after them,
    before the run has gone back, is refused. The run stops at the
    verification that asked for the pass with no part of it counted. The
    allowance is one pass of each kind, so a pass counted there would leave
    none: the story run again would record both fixes as abandoned and
    complete without them. Instead it enters at that verification, whose
    verdict asks for the same fixes, and the pass goes back. It spends one of
    each allowance, both fixes stand and the run completes.

    The disk is freed after the one refusal, or every later write beneath the
    tree the run works in is refused as well. Freed, the stop is recorded as
    one that could not write, and the story is run again with nothing
    changed. Full, the stop can save nothing, so the state file goes on saying
    what it said when the write was refused: the cases that refuse an event
    fail there if the new counts were saved ahead of it. That file still says
    the run is running, so what the run left is committed before the story is
    run again, which the clean-tree check asks of such a run.

    The records stay where the stop left them, and the pass the resumed entry
    makes is written over them. The control is the same verdict in a run whose
    writes all succeed, in
    `test_no_saved_state_names_a_pass_whose_record_is_not_written`."""
    harness = harness_for(tmp_path, governed_target, "refused-after-the-records")
    run_dir = run_dir_of(governed_target)
    tree = conftest.run_root_for(governed_target)
    name, turn = AFTER_THE_RECORDS[refused]
    disk = disk_faults.Disk(
        disk_faults.after(
            disk_faults.on(record_path(run_dir)),
            disk_faults.nth(turn, disk_faults.on(run_dir / name))),
        then_beneath=tree if stays_full else None)
    with disk.installed(monkeypatch):
        code, runner, run_dir = drive(
            governed_target, harness,
            [both_kinds(WORDING, repairable=(CODE,))])
    # The fault the case is about is the one the run met, after both records.
    first, *later = disk.refused
    assert first.path == disk_faults.absolute(run_dir / name)
    assert bool(later) is stays_full
    for record in (correction_record_of(run_dir), record_of(run_dir)):
        assert record[story_coordinator.PASS_RECORD_ENTRY] == 0

    assert code == 2, runner.calls
    assert runner.calls == STAGE_NAMES
    stopped = story_coordinator.load_state(run_dir)
    assert (stopped.correction_pass_count, stopped.repair_pass_count) == (0, 0)
    assert stopped.current_stage == VERIFYING
    assert stopped.status == ("running" if stays_full else "escalated")
    assert stopped.stopped_on_failed_write is not stays_full
    if stays_full:
        conftest.commit_setup(tree, "what the stopped run left")

    code, runner, run_dir = drive(
        governed_target, harness,
        [both_kinds(WORDING, repairable=(CODE,)), PASS],
        edits=[the_named_file], documenter_edits=[the_other_notes])
    assert code == 0, runner.calls
    assert runner.calls == [
        VERIFYING, *STAGE_NAMES[STAGE_NAMES.index(WRITING):]]
    state = read_state(run_dir)
    assert state["status"] == "completed"
    assert (state[CORRECTION_COUNT], state[REPAIR_COUNT]) == (1, 1)
    for record in (correction_record_of(run_dir), record_of(run_dir)):
        assert record[story_coordinator.PASS_RECORD_ENTRY] == 1
    assert content(run_dir, NOTES) == NOTES_REPAIRED
    assert content(run_dir, OTHER_NOTES) == OTHER_NOTES_REWORDED


def functions_moving_a_pass_count(source: str) -> list[str]:
    """Every function of a source that adds to either kind's pass count, which
    is what sending a run back does and nothing else in the coordinator
    does."""
    counts = {field for field, _artifact in COUNTED}
    return sorted({
        function.name for function in ast.walk(ast.parse(source))
        if isinstance(function, ast.FunctionDef)
        for node in ast.walk(function)
        if isinstance(node, ast.AugAssign)
        and isinstance(node.target, ast.Attribute)
        and node.target.attr in counts})


def test_one_place_sends_a_run_back_whichever_kinds_the_pass_carries():
    """One function moves either count, so a pass of one kind and a pass
    carrying both are sent back by the same code. The control is the same scan
    over a source where two do, which names both."""
    assert functions_moving_a_pass_count(
        COORDINATOR_PATH.read_text(encoding="utf-8")) == \
        [story_coordinator.send_back.__name__]
    assert functions_moving_a_pass_count(
        f"def corrects(state):\n    state.{CORRECTION_COUNT} += 1\n"
        f"def repairs(state):\n    state.{REPAIR_COUNT} += 1\n") == \
        ["corrects", "repairs"]


# ==========================================================================
# What this harness ships
# ==========================================================================


def correcting_prompts() -> dict[str, str]:
    """The prompt of the stage each shipped workflow has make corrections, by
    workflow — found through the declaration rather than named."""
    found = {}
    for name, definition in shipped_definitions().items():
        (declared,) = [stage["correction_pass"] for stage in definition["stages"]
                       if stage.get("correction_pass")]
        (stage,) = [stage for stage in definition["stages"]
                    if stage["name"] == declared["stage"]]
        found[name] = (REPO_ROOT / "prompts" / stage["prompt"]).read_text(
            encoding="utf-8")
    assert found
    return found


def clauses_bounding_to_one_record(paragraph: str) -> list[str]:
    """Each clause telling a stage to make a record's fixes and nothing else
    that does not go on to allow for the other record's."""
    return re.findall(r"and nothing else(?!, beside )", paragraph)


#: How the two slot paragraphs open in every shipped prompt, the correction
#: record's and the repair record's.
SLOTS = {CORRECTION_FIELD: "Correction pass — present only",
         REPAIR_FIELD: "Repair pass — present only"}


@pytest.mark.parametrize("workflow", sorted(correcting_prompts()))
def test_the_correcting_stage_is_told_to_make_both_kinds_where_both_are_present(
    workflow,
):
    """The one stage that can be shown both records is told, before either,
    that one pass may carry both, to make all of it, and to correct the words
    where the repairs left them. Neither record's paragraph bounds it to that
    record's fixes alone. The control is each paragraph with its allowance for
    the other record taken out, which the same reading reports."""
    text = correcting_prompts()[workflow]
    both = paragraph_containing(text, "One pass may carry both")
    assert "Where both are present, make all of it on this turn" in both
    assert "make the wording fixes in the files as they now stand" in both
    assert text.index("The two records below") < text.index(
        f"{{{{{CORRECTION_FIELD}}}}}")
    for field, opening in SLOTS.items():
        paragraph = paragraph_containing(text, opening)
        assert f"{{{{{field}}}}}" in paragraph
        assert "and nothing else, beside " in paragraph, opening
        assert clauses_bounding_to_one_record(paragraph) == [], opening
        assert clauses_bounding_to_one_record(
            paragraph.replace("and nothing else, beside ", "and nothing else "))


#: What each shipped verifier prompt says becomes of a verdict asking for both
#: kinds, what waits and why, and what the returning verification does about
#: each fix. The two prompts carry the passage in the same words, which the
#: grants module's comparison of the two sections holds.
BOTH_GO_BACK = (
    "Everything a passing verdict asks for goes back in one pass",
    "enters at the earliest stage in workflow order that owns any of them",
    "the fixes are made in workflow order",
    "write a correction for the words as the repairs you ask for beside it "
    "will leave them",
)
WHAT_WAITS = (
    "clean-clone check this verification was given did not pass on the tree "
    "as it stands",
    "rejecting a decision here has the coordinator roll its change back",
    "is built on a verified tree",
    "the findings of a fix whose decision rests on the story's own code wait "
    "where a correctable finding of the same verdict names a file of that fix",
    "would be undone with it",
)
ON_RETURNING = (
    "checks each fix the pass's records name, in the correction record and the "
    "repair record alike, against the tree as it now stands",
    "Ask again, in an entry naming it, for one that was not made, or decline "
    "it by name in declined_findings with your reason",
)


@pytest.mark.parametrize("prompt", sorted(shipped_prompt_texts()))
def test_each_verifier_is_told_both_kinds_go_back_once_and_what_waits(prompt):
    section = paragraph_containing(shipped_prompt_texts()[prompt],
                                   REPAIRABLE_PHRASE)
    for phrase in (*BOTH_GO_BACK, *WHAT_WAITS, *ON_RETURNING):
        assert phrase in section, phrase


def test_both_verifiers_are_shown_the_correction_record_in_the_same_words():
    """The paragraph each verifier meets the correction record under says one
    pass may have carried the repair record too, and that the fixes of each are
    checked, in the same words in both prompts."""
    paragraphs = {paragraph_containing(text, SLOTS[CORRECTION_FIELD])
                  for text in shipped_prompt_texts().values()}
    assert len(shipped_prompt_texts()) > 1
    (paragraph,) = paragraphs
    assert "one pass carried both, and you check the fixes of each" in paragraph
