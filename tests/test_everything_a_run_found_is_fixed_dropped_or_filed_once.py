"""Everything a run found is fixed in full, dropped for a stated reason or
filed once, however often the run was retried, paused or resumed.

When a run finishes it says what became of every problem it found: fixed,
dropped for a reason, or filed as a brief for later work. That account used to
be wrong on several paths. A run could file a problem it had fixed, because a
problem about a file the story did not change was filed whatever the run did
about it. After a retry it lost what the attempt before had found, because
only the final attempt's findings were filed. And it could call a problem
repaired when only part of its fix had been made. Since #704 the harness
follows each problem from the moment it is found until the run ends, the
verifier is handed every problem the run still holds and can say that one is
already fixed or the same as another, and a fix counts as made only once every
part of it has been started.

This module drives whole runs under the fake runner, each beside a control
run that differs from it in the one thing the case is about, and reads back
what the run filed, what its completion report and judgement log say, and
what each verification was handed. The subjects:

  * **whose a finding is** — one naming a file only an earlier attempt
    changed is routed to the story, beside one naming a file no attempt
    changed, which is held; and one naming a file only a person changed, in a
    commit between a stop and a resume, is routed, beside the same resume
    where the person changed another file;
  * **a held finding the run repaired** is not filed and is named among the
    repaired, beside one it did not repair, which is filed;
  * **what an earlier attempt left** and the next inspection does not report
    is answered by the later verdict each way the verifier can answer it —
    fixed, declined, dropped, said to be already fixed — and filed once,
    closing with why it was last left, where that verdict says nothing; it is
    so where the next inspection could not be made as well;
  * **one problem under two slugs** — reported by the next inspection under
    another slug, category and files — is filed once where the verdict says
    the two are the same, and twice where it says nothing;
  * **a finding found again under its own slug** goes on from what was
    decided of it — left, dropped, or owing a part of its fix that was half
    made — and stands anew after it was repaired;
  * **a slug used for another problem**, by a later report or within one
    report, is numbered apart where the two share no file, and each is
    followed by its own name; where they share a file they are one finding;
    and a numbered finding a third report gives the slug again is followed by
    its number rather than numbered anew, left or dropped as was decided;
  * **every part of a fix** — a part whose stage a retry or a resume entered
    past, and a repair the harness put back, is still owed after the later
    verdict asked for another part alone, beside the run asking for both; a
    code fix refused for naming no source is still owed once its wording is
    asked for again; a repair that waited is answered only by asking for
    that repair, so asking for the wording again sends the verification back
    once; a half-made fix later declined by name, left by a spent allowance,
    or whose waiting repair is left unanswered with no send-back left is
    filed once, its brief naming each part still to be made, beside the run
    in which every part asked for before was started; and what a finding
    said to be the same as another still owes is owed of that other, and
    named in its brief where it is left;
  * **a finding of a kind only the target declares**, found again under its
    slug in the same file, is one finding filed once, as one of a kind the
    harness declares is;
  * **the further faults the description names** — a finding the verifier
    raised itself and left is filed after a retry; one a run stopped before
    any verdict found is filed once after the resume; one declined and then
    fixed in passing can be said to be already fixed; and one found before
    and after a resume, under another category and with a file more, is
    filed once;
  * **each answer the run cannot use** — already fixed on an attempt's first
    verdict about what that attempt's inspection just made, and the same as
    itself, a circle, a slug the run does not know, or a finding repaired
    before this one was found — leaves the finding filed, its answer recorded
    as one that could not be read; already fixed said on the verification a
    repair pass returns to is used, whether or not that attempt's first
    verdict left it a decisions record or had the same answer refused; and
    the same as a finding found earlier but repaired after this one was
    found is used, and files nothing;
  * **what each verification is handed** — every finding the run would send
    on, but the attempt's own undecided ones, each with who found it, whether
    the story changed a file it is about, why it was left and what is still
    owed; and what was decided before of one found again;
  * **a run resumed from records written before #704** reads a fix not
    started written without its parts as owed whole, a left entry's refused
    files as a repair owed in each, a note of fixes to start naming no kind
    as settling whatever is owed in the file it names, and a held finding
    recorded among the fixes of the checking stage's own as repaired.

Every absence asserted here sits beside the run that shows the same reading
can see what it says is absent:

  * "not filed" beside the control run whose same filing recorder finds the
    finding filed;
  * "not routed" beside the routed finding the same findings record holds;
  * "not handed" beside the finding the same rendering of the prompt hands;
  * "not named among the repaired" beside the run whose same account names
    it there;
  * "no part named as still to be made" beside the run whose brief, read the
    same way, names it;
  * "no slug numbered", and "nothing under the next number", beside the
    numbering case, whose same readings find the numbered slug.

Nothing here reaches a model: the inspection module's guard on
`agent_runner.run_agent` is installed for every test, and every stage runs
through the fake runner of `tests/test_what_became_of_a_finding_is_true_on_every_path.py`.
Every stage, category and artifact name is derived from the workflow the
sibling modules build. The judging stage's template is that workflow's own,
with the slot this story adds appended, so what a verification is handed is
read from what it was given.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import story_coordinator
import story_inspection

import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision as own_code
import test_a_reviewers_judgement_reaches_the_brief_and_outlives_the_run as judging
import test_a_routed_finding_is_repaired_unless_the_verdict_says_why as routed
import test_a_target_declares_the_kinds_its_briefs_are_filed_under as kinds
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)

WRITING, VALIDATING, JUDGING = inspected.STAGE_NAMES
ARTIFACT = inspected.FINDINGS_ARTIFACT
PASS = inspected.PASS
CATEGORY = fixed.CATEGORY
STAGES = fixed.checking_workflow()["stages"]

verdict = fixed.verdict
repair_of = fixed.repair_of
correction_of = fixed.correction_of

#: The field the list of what the run still holds is handed under, which is
#: also the slot the judging stage's template renders it in.
HOLDS = story_inspection.HOLDS_FIELD
ALREADY_FIXED = story_inspection.ALREADY_FIXED_FIELD
SAME_AS = story_inspection.SAME_AS_FIELD
NOT_STARTED_GROUND = story_inspection.NOT_STARTED_GROUND
NO_VERDICT_GROUND = story_inspection.NO_VERDICT_GROUND

# ==========================================================================
# The findings
# ==========================================================================


def found(slug: str, paths: list[str], marker: str, **beside) -> dict:
    """One conforming finding naming the paths the caller chose and the
    workflow the runs here execute, with whatever else the caller changes."""
    return {**inspected.finding(slug, list(paths), marker),
            "workflow": fixed.WORKFLOW_NAME, **beside}


#: A file the writing stage creates on the run's first turn and changes on no
#: later one, so only the first attempt's record names it.
FIRST_ONLY_FILE = f"{inspected.SOURCE_DIR}first_only.py"

ABOUT_THE_CHANGE = fixed.FOUND
SLUG = ABOUT_THE_CHANGE["slug"]
FIRST_ONLY = found("zzz-in-a-file-the-first-attempt-changed",
                   [FIRST_ONLY_FILE], "MARKER-FIRST-ONLY the first turn's file")
BESIDE = found("zzz-in-a-file-no-attempt-changed", [inspected.SIBLING_FILE],
               "MARKER-BESIDE the neighbour is wrong")
ALSO_BESIDE = found("zzz-in-another-file-no-attempt-changed",
                    ["docs/OTHER.md"], "MARKER-ALSO-BESIDE the note is wrong")

#: The same defect as `ABOUT_THE_CHANGE`, read again under another slug, in
#: another category and about one more file.
REPHRASED = found("zzz-the-change-still-disagrees",
                  [inspected.CHANGED_FILE, inspected.CHANGED_TEST],
                  "MARKER-REPHRASED the change still disagrees with its test",
                  category=filed_once.CATEGORIES[-1])
#: The same defect under its own slug, in another category and with a file
#: more: one finding, since the two share a file.
AGAIN_WITH_A_FILE_MORE = {
    **ABOUT_THE_CHANGE,
    "category": filed_once.CATEGORIES[-1],
    "paths": [*ABOUT_THE_CHANGE["paths"], inspected.CHANGED_TEST],
    "body": "MARKER-AGAIN the change is wrong, and so is its test",
}
#: A different defect under the same slug, about a file the first shares none
#: with: two findings.
SAME_SLUG_ELSEWHERE = {
    **found(SLUG, [inspected.CHANGED_TEST], "MARKER-ELSEWHERE the test is wrong")}

REASON = "MARKER-REASON the fix needs a choice the plan leaves to its author"
LATER_REASON = "MARKER-LATER-REASON looked at again and still left"
DROP_WORDS = "MARKER-DROP a stray comma nobody should plan a story for"
FIXED_WORDS = "MARKER-ALREADY-FIXED the line the finding quotes is gone"


def declining(slug: str, reason: str = REASON, **answer) -> dict:
    """A declined entry naming `slug`, carrying whatever answer is given."""
    return {"slug": slug, "reason": reason, **answer}


def failing(*, decline=(), target: str = CATEGORY, **lists) -> dict:
    """A failing verdict sending the run to a retry in `target`'s category,
    declining what the caller gives and carrying any other lists."""
    built = {**inspected.failing_into(target), **lists}
    if decline:
        built["declined_findings"] = [dict(one) for one in decline]
    return built


# ==========================================================================
# The harness, the runner and the runs
# ==========================================================================


def fresh(tmp_path: Path, name: str, **budgets) -> tuple[Path, Path]:
    """The every-path module's target and harness, with the slot this story
    adds appended to the judging stage's template, so what each verification
    is handed is rendered into the prompt it is given."""
    target, harness = every_path.fresh(tmp_path, name, **budgets)
    judge = next(stage for stage in STAGES if stage["name"] == JUDGING)
    prompt = harness / "prompts" / judge["prompt"]
    prompt.write_text(prompt.read_text(encoding="utf-8")
                      + f"{HOLDS}:\n{{{{{HOLDS}}}}}\n", encoding="utf-8")
    return target, harness


class ChangingAFileOnlyAtFirst(every_path.Spending):
    """The every-path runner, whose writing stage creates `first_only` on its
    first turn and records it as created, and records no such file on any
    turn after it — as a first attempt that changed a file the retry then
    left alone."""

    def __init__(self, *args, first_only=(), **keywords):
        super().__init__(*args, **keywords)
        self.first_only = tuple(first_only)
        self.writing_turns = 0

    def __call__(self, prompt, *, stage, **keywords):
        if stage == WRITING:
            self.creates = self.first_only if not self.writing_turns else ()
            self.writing_turns += 1
        return super().__call__(prompt, stage=stage, **keywords)


def drive(target: Path, harness: Path, tmp_path: Path, *, per_attempt,
          verdicts, name: str, **keywords) -> inspected.Run:
    return every_path.drive(
        target, harness, tmp_path,
        per_attempt=[[dict(one) for one in found_] for found_ in per_attempt],
        verdicts=verdicts, name=name, **keywords)


def completed(tmp_path: Path, name: str, per_attempt, verdicts,
              **budgets) -> inspected.Run:
    """One run under a target and a harness of its own, which completed."""
    target, harness = fresh(tmp_path, name, **budgets)
    run = drive(target, harness, tmp_path, per_attempt=per_attempt,
                verdicts=verdicts, name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


def escalated(tmp_path: Path, name: str, per_attempt, verdicts, **budgets):
    """A run that escalated on its verdicts, with its target and harness."""
    target, harness = fresh(tmp_path, name, max_retries=len(verdicts) - 1,
                            **budgets)
    run = drive(target, harness, tmp_path, per_attempt=per_attempt,
                verdicts=verdicts, name=name)
    assert run.code == 2, run.messages
    assert run.state["status"] == "escalated"
    return target, harness, run


def resumed(target: Path, harness: Path, tmp_path: Path, stopped, *,
            per_attempt, verdicts, name: str, changing=None) -> inspected.Run:
    """The stopped run resumed, after a change a person committed in its tree
    to `changing` — the changed file unless a case names another."""
    path = changing or inspected.CHANGED_FILE
    (stopped.tree / path).write_text(f"# MARKER-PERSON {name}\n",
                                     encoding="utf-8")
    filed_once.git(stopped.tree, "add", "-A")
    filed_once.git(stopped.tree, "commit", "-q", "-m", f"a person: {name}")
    run = drive(target, harness, tmp_path, per_attempt=per_attempt,
                verdicts=verdicts, name=f"{name}-resumed")
    assert run.code == 0, run.messages
    assert run.state["resume_count"] >= 1
    return run


# ==========================================================================
# Reading a run back
# ==========================================================================


def account(run):
    return story_inspection.account_for_the_report(run.run_dir, STAGES)


def ended(run) -> dict:
    """Slug to how the run's account says each finding ended: the
    disposition, and the ground or the finding it is the same as."""
    told = account(run)
    assert told.problem == "", told.problem
    out: dict = {}
    for disposition in ("repaired", "to_the_backlog", "discarded", "wrong",
                        "abandoned", "unclassified", "merged"):
        for one in getattr(told, disposition):
            assert one.slug not in out, (one.slug, out)
            out[one.slug] = (disposition,
                             one.same_as if disposition == "merged" else one.ground)
    return out


def ended_as(run, slug: str, expected: tuple) -> None:
    """The finding ended as `expected` says: in that disposition, with that
    ground — and, for one the verifier said is already fixed, with a ground
    carrying the verifier's words, which the account gives beside a note of
    its own."""
    disposition, ground = ended(run)[slug]
    assert disposition == expected[0], (slug, disposition, ground)
    if expected[1] == FIXED_WORDS:
        assert FIXED_WORDS in ground, ground
    else:
        assert ground == expected[1], (slug, ground)


def filed(filings, slug: str) -> int:
    return fixed.filed_once(filings, slug)


def findings_routed(run, attempt: int = 1) -> list[str]:
    return [one["slug"] for one in run.findings_record(attempt)["findings"]]


def findings_held(run, attempt: int = 1) -> list[str]:
    return [one["slug"] for one in inspected.held_record(run, attempt)["findings"]]


def handed(prompt: str):
    """What the judging stage's template rendered in the slot this story
    adds: the list's items by slug, or None where the run handed none."""
    label = f"\n{HOLDS}:\n"
    text = prompt[prompt.index(label) + len(label):].strip()
    if text == "None":
        return None
    return {one["slug"]: one for one in json.loads(text)[HOLDS]}


def handed_on(run, verification: int) -> dict:
    """What the `verification`-th verification of the run was handed, by
    slug, empty where it was handed nothing."""
    return handed(run.runner.prompts[JUDGING][verification]) or {}


def judged(run) -> dict:
    return judging.judged(run)


def brief_body(run, slug: str) -> str:
    return judging.brief(run, slug)["body"]


def completion_line(run) -> str:
    (filing,) = inspected.filed_events(run)
    return filing["message"]


# ==========================================================================
# Whose a finding is
# ==========================================================================


def test_a_file_only_an_earlier_attempt_changed_is_the_storys_own(tmp_path):
    """The first attempt's writing turn changes a file the retry's does not,
    and the retry's inspection finds a problem in it and one in a file no
    attempt changed. The first is routed to the story, because a stage of the
    run recorded changing its file in an earlier attempt; the second, the
    control, is held for the run's completion."""
    target, harness = fresh(tmp_path, "first-only")
    run = drive(target, harness, tmp_path, name="first-only",
                per_attempt=[[], [FIRST_ONLY, BESIDE]],
                verdicts=[failing(), PASS],
                runner_type=ChangingAFileOnlyAtFirst,
                first_only=[FIRST_ONLY_FILE])
    assert run.code == 0, run.messages
    assert run.state["retry_count"] == 1
    assert findings_routed(run, 2) == [FIRST_ONLY["slug"]]
    assert findings_held(run, 2) == [BESIDE["slug"]]


@pytest.mark.parametrize("changing", [inspected.SIBLING_FILE,
                                      inspected.CHANGED_FILE],
                         ids=["the file the finding is about", "another file"])
def test_a_file_only_a_person_changed_between_a_stop_and_a_resume_is_the_storys_own(
        tmp_path, changing):
    """The run escalates, a person commits a change to a file no stage of the
    run recorded changing, and the resumed entry's inspection finds a problem
    in that file: it is routed to the story, because the story's branch has
    changed the file since it was cut. The control is the same resume where
    the person changed the story's own file instead, and the finding about
    the untouched file is held."""
    name = f"person-{Path(changing).stem}"
    target, harness, stopped = escalated(tmp_path, name, [[]], [failing()])
    run = resumed(target, harness, tmp_path, stopped, per_attempt=[[BESIDE]],
                  verdicts=[PASS], name=name, changing=changing)
    if changing == inspected.SIBLING_FILE:
        assert findings_routed(run) == [BESIDE["slug"]]
        assert findings_held(run) == []
    else:
        assert findings_routed(run) == []
        assert findings_held(run) == [BESIDE["slug"]]


# ==========================================================================
# A held finding the run repaired
# ==========================================================================


def test_a_held_finding_the_run_repaired_is_not_filed(tmp_path, filings):
    """The inspection holds two findings about files the story did not
    change; the verdict asks for one's repair by its slug and the run makes
    it. That one is named among the repaired and filed nowhere; the other,
    the control, is filed once."""
    run = completed(tmp_path, "held-repaired", [[BESIDE, ALSO_BESIDE]],
                    [verdict(repair=[repair_of(BESIDE)]), PASS])
    assert findings_held(run) == [BESIDE["slug"], ALSO_BESIDE["slug"]]
    assert ended(run)[BESIDE["slug"]] == ("repaired", "")
    assert filed(filings, BESIDE["slug"]) == 0
    assert ended(run)[ALSO_BESIDE["slug"]][0] == "to_the_backlog"
    assert filed(filings, ALSO_BESIDE["slug"]) == 1


# ==========================================================================
# What an earlier attempt left
# ==========================================================================

#: What the retried attempt's verdict says of the finding the first attempt
#: left, which its own inspection does not report: the verdicts from there
#: on, and how the run's account then says it ended.
LATER_ANSWERS = {
    "fixed": ([verdict(repair=[repair_of(ABOUT_THE_CHANGE)]), PASS],
              ("repaired", "")),
    "declined": ([verdict(decline=[declining(SLUG, LATER_REASON)])],
                 ("to_the_backlog", LATER_REASON)),
    "dropped": ([verdict(decline=[declining(
        SLUG, not_worth_filing=DROP_WORDS)])], ("discarded", DROP_WORDS)),
    "said to be already fixed": (
        [verdict(decline=[declining(SLUG, **{ALREADY_FIXED: FIXED_WORDS})])],
        ("repaired", FIXED_WORDS)),
    "not answered": ([PASS], ("to_the_backlog", REASON)),
}


@pytest.mark.parametrize("answer", sorted(LATER_ANSWERS))
def test_what_an_earlier_attempt_left_is_decided_by_a_later_verdict(
        tmp_path, filings, answer):
    """The first attempt's inspection routes the finding and its failing
    verdict declines it. The retried attempt's inspection reports nothing,
    and that attempt's verification is handed the finding with why it was
    left. Whatever that verdict says of it decides it — fixed and named among
    the repaired, declined and filed with the later reason, dropped, or said
    to be already fixed and named among the repaired with those words — and
    where it says nothing the finding is filed once, closing with why it was
    last left. Before #704 only the final attempt's findings were filed, so
    the finding was lost unless the later verdict happened to name it."""
    later, expected = LATER_ANSWERS[answer]
    run = completed(tmp_path, f"later-{answer}".replace(" ", "-"),
                    [[ABOUT_THE_CHANGE], []],
                    [failing(decline=[declining(SLUG)]), *later])
    assert run.state["retry_count"] == 1
    item = handed_on(run, 1)[SLUG]
    assert item[story_inspection.HOLDS_WHY_FIELD] == REASON
    assert item[story_inspection.HOLDS_OWNED_FIELD] is True
    ended_as(run, SLUG, expected)
    assert filed(filings, SLUG) == int(expected[0] == "to_the_backlog")
    if answer == "said to be already fixed":
        record = judged(run)[SLUG]
        assert record[judging.JUDGEMENT] == story_inspection.SAID_ALREADY_FIXED
        assert FIXED_WORDS in record[judging.JUDGEMENT_WORDS]
        assert SLUG in completion_line(run)


def test_what_an_earlier_attempt_left_survives_an_inspection_that_could_not_be_made(
        tmp_path, filings, monkeypatch):
    """The retried attempt's inspection raises before it reads anything, so
    nothing reports the finding the first attempt left either way. The later
    verification is still handed it, and its decline by name decides it: it
    is filed once with the later reason. The list does not depend on the
    next inspection."""
    original = story_inspection._inspect_before_stage
    calls: list = []

    def raising_on_the_second(*args, **keywords):
        calls.append(None)
        if len(calls) == 2:
            raise RuntimeError("MARKER-RAISED the inspection could not read")
        return original(*args, **keywords)

    monkeypatch.setattr(story_inspection, "_inspect_before_stage",
                        raising_on_the_second)
    run = completed(tmp_path, "not-made", [[ABOUT_THE_CHANGE], []],
                    [failing(), verdict(decline=[declining(SLUG, LATER_REASON)])])
    assert len(calls) == 2
    assert SLUG in handed_on(run, 1)
    assert ended(run)[SLUG] == ("to_the_backlog", LATER_REASON)
    assert filed(filings, SLUG) == 1


# ==========================================================================
# One problem under two slugs, and one slug for two problems
# ==========================================================================


@pytest.mark.parametrize("said", [True, False], ids=["said", "not said"])
def test_a_problem_reported_again_under_another_slug_is_filed_once_where_said_the_same(
        tmp_path, filings, said):
    """The retried attempt's inspection reports the first attempt's problem
    under another slug, in another category and about another file set. Its
    verdict, handed the earlier one beside its own, says they are the same:
    one brief, in the newer words, and the earlier named beside it. The
    control is the same verdict saying nothing, where both are filed — a
    duplicate a person closes, rather than a problem nobody hears of."""
    assert REPHRASED["category"] != ABOUT_THE_CHANGE["category"]
    assert REPHRASED["slug"] != SLUG
    last = (filed_once.saying_same(PASS, (ABOUT_THE_CHANGE, REPHRASED))
            if said else PASS)
    run = completed(tmp_path, f"rephrased-{said}", [[ABOUT_THE_CHANGE], [REPHRASED]],
                    [failing(), last])
    assert SLUG in handed_on(run, 1)
    assert filed(filings, REPHRASED["slug"]) == 1
    if said:
        assert ended(run)[SLUG] == ("merged", REPHRASED["slug"])
        assert filed(filings, SLUG) == 0
        record = judged(run)[SLUG]
        assert record[judging.JUDGEMENT] == \
            story_inspection.SAID_SAME_AS_ANOTHER
    else:
        assert ended(run)[SLUG][0] == "to_the_backlog"
        assert filed(filings, SLUG) == 1


@pytest.mark.parametrize("where", ["a later report", "the same report"])
def test_a_slug_used_for_a_problem_in_other_files_is_numbered_and_followed_apart(
        tmp_path, filings, where):
    """An inspection uses a slug the run already follows for a problem in
    files the first shares none of — in a later report, or in the same one.
    The run numbers the new one's slug and says so, and each is followed and
    filed by its own name. The control is the same slug for the same problem
    with a file more, below, which is one finding."""
    assert SAME_SLUG_ELSEWHERE["slug"] == SLUG
    assert not (story_inspection.finding_files(ABOUT_THE_CHANGE)
                & story_inspection.finding_files(SAME_SLUG_ELSEWHERE))
    per_attempt = ([[ABOUT_THE_CHANGE], [SAME_SLUG_ELSEWHERE]]
                   if where == "a later report"
                   else [[ABOUT_THE_CHANGE, SAME_SLUG_ELSEWHERE], []])
    run = completed(tmp_path, f"reused-{where}".replace(" ", "-"), per_attempt,
                    [failing(), PASS])
    numbered = f"{SLUG}-2"
    told = ended(run)
    assert told[SLUG][0] == "to_the_backlog"
    assert told[numbered][0] == "to_the_backlog"
    assert filed(filings, SLUG) == 1
    assert filed(filings, numbered) == 1
    assert judging.brief(run, numbered)["paths"] == SAME_SLUG_ELSEWHERE["paths"]
    assert any(SLUG in line and numbered in line for line in run.messages)


def test_the_same_slug_for_the_same_problem_with_a_file_more_is_one_finding(
        tmp_path, filings):
    """The control for the numbering above: the retried attempt reports the
    first attempt's problem under its own slug, in another category and with
    a file more. Sharing a file, the two are one finding, filed once in the
    newer words, and no slug is numbered."""
    assert AGAIN_WITH_A_FILE_MORE["slug"] == SLUG
    assert AGAIN_WITH_A_FILE_MORE["category"] != ABOUT_THE_CHANGE["category"]
    assert story_inspection.finding_files(ABOUT_THE_CHANGE) & \
        story_inspection.finding_files(AGAIN_WITH_A_FILE_MORE)
    run = completed(tmp_path, "file-more", [[ABOUT_THE_CHANGE],
                                            [AGAIN_WITH_A_FILE_MORE]],
                    [failing(), PASS])
    assert filed(filings, SLUG) == 1
    assert f"{SLUG}-2" not in ended(run)
    assert judging.brief(run, SLUG)["body"].startswith(
        AGAIN_WITH_A_FILE_MORE["body"])


@pytest.mark.parametrize("dropped", [False, True], ids=["left", "dropped"])
def test_a_numbered_finding_reported_again_is_followed_by_its_number(
        tmp_path, filings, dropped):
    """Three attempts' inspections report one slug: the first about the
    story's file, the second and the third about its test, which the first
    shares no file with. The second's finding is numbered, and the third's,
    sharing a file with it, is followed under that same numbered name, which
    the note of the renaming names. Where the second attempt's verdict left
    the numbered finding it is filed once under that name; where that verdict
    dropped it, nothing is filed for it, and the third attempt's verification
    is told of the drop. Nothing is filed or named under the next number. The
    numbering case above is the control for that absence: its same readings
    find the numbered slug. Before this case the third report was numbered
    again, so one problem was followed under two names, filed twice, and a
    drop of the first name did not reach the second."""
    numbered, next_number = f"{SLUG}-2", f"{SLUG}-3"
    assert not (story_inspection.finding_files(ABOUT_THE_CHANGE)
                & story_inspection.finding_files(SAME_SLUG_ELSEWHERE))
    second = (failing(decline=[declining(numbered, not_worth_filing=DROP_WORDS)])
              if dropped else failing())
    run = completed(tmp_path, f"numbered-again-{dropped}",
                    [[ABOUT_THE_CHANGE], [SAME_SLUG_ELSEWHERE],
                     [SAME_SLUG_ELSEWHERE]],
                    [failing(), second, PASS])
    assert run.state["retry_count"] == 2
    assert findings_routed(run, 2) == [numbered]
    assert findings_routed(run, 3) == [numbered]
    assert sum(f"{SLUG} is followed as {numbered}" in line
               for line in run.messages) == 2
    told = ended(run)
    assert next_number not in told
    assert filed(filings, next_number) == 0
    assert not any(next_number in line for line in run.messages)
    assert told[SLUG][0] == "to_the_backlog"
    assert filed(filings, SLUG) == 1
    if dropped:
        assert told[numbered] == ("discarded", DROP_WORDS)
        assert filed(filings, numbered) == 0
        decided = handed_on(run, 2)[numbered][
            story_inspection.HOLDS_DECIDED_BEFORE_FIELD]
        assert decided[story_inspection.HOLDS_STOOD_FIELD] == \
            story_inspection.DROPPED
    else:
        assert told[numbered][0] == "to_the_backlog"
        assert filed(filings, numbered) == 1
        assert judging.brief(run, numbered)["paths"] == \
            SAME_SLUG_ELSEWHERE["paths"]


# ==========================================================================
# A finding found again under its own slug
# ==========================================================================

#: What the first attempt's failing verdict did to the finding, and how the
#: account says it ended once the retried attempt's inspection found it again
#: and that attempt's verdict said nothing of it.
FOUND_AGAIN = {
    "left": ([declining(SLUG)], {}, ("to_the_backlog", REASON)),
    "dropped": ([declining(SLUG, not_worth_filing=DROP_WORDS)], {},
                ("discarded", DROP_WORDS)),
    "repaired": ([], {"blocking_issues": [
        inspected.failing_naming(ABOUT_THE_CHANGE)["blocking_issues"][0]]},
        ("to_the_backlog", "")),
}


@pytest.mark.parametrize("before", sorted(FOUND_AGAIN))
def test_a_finding_found_again_goes_on_from_what_was_decided_unless_it_was_repaired(
        tmp_path, filings, before):
    """The retried attempt's inspection finds the first attempt's finding
    again under its own slug, and that attempt's verdict says nothing of it.
    Left before, it goes on left and is filed with the earlier reason;
    dropped before, it stays dropped and nothing is filed. Repaired before —
    the retry made the fix its blocking issue asked for — it stands anew,
    because the new inspection read the repaired tree and found it there, so
    it is filed. The retried attempt's verification is told what was decided
    of it before."""
    decline, lists, expected = FOUND_AGAIN[before]
    run = completed(tmp_path, f"again-{before}",
                    [[ABOUT_THE_CHANGE], [ABOUT_THE_CHANGE]],
                    [failing(decline=decline, **lists), PASS])
    told = ended(run)[SLUG]
    assert told[0] == expected[0]
    if expected[1]:
        assert told[1] == expected[1]
    assert filed(filings, SLUG) == int(expected[0] == "to_the_backlog")
    decided = handed_on(run, 1)[SLUG][story_inspection.HOLDS_DECIDED_BEFORE_FIELD]
    assert decided[story_inspection.HOLDS_STOOD_FIELD] == {"left": story_inspection.LEFT,
                                "dropped": story_inspection.DROPPED,
                                "repaired": story_inspection.REPAIRED}[before]


# ==========================================================================
# Every part of a fix
# ==========================================================================

#: The retry route this module adds: a category whose retry enters the
#: workflow's second stage, past the first, which makes repairs.
PAST_THE_FIRST = "zzz-past-the-first-stage"
ROUTES = {PAST_THE_FIRST: {"stage": VALIDATING,
                           "when": "the validation the story asked for is missing"}}

#: What the retried attempt's verdict asks for of the finding whose repair the
#: first attempt's retry entered past, and whether the run then counts it
#: repaired.
ASKED_AFTER = {
    "another part alone": (verdict(correct=[correction_of(ABOUT_THE_CHANGE)]),
                           False),
    "both parts": (verdict(correct=[correction_of(ABOUT_THE_CHANGE)],
                           repair=[repair_of(ABOUT_THE_CHANGE)]), True),
}


@pytest.mark.parametrize("asked", sorted(ASKED_AFTER))
def test_a_part_whose_stage_a_retry_entered_past_stays_owed(
        tmp_path, filings, asked):
    """The first attempt's failing verdict asks for the finding's repair, and
    its retry enters the stage after the one that makes repairs, so the
    repair is never started. The retried attempt's verdict asks for the
    wording of the same file alone, which is made: the repair is still owed,
    so the finding is filed once as never started, its brief naming the
    repair, and it is not named among the repaired. The control asks for both
    parts, and the run makes both and names it as repaired."""
    later, made = ASKED_AFTER[asked]
    run = completed(
        tmp_path, f"entered-past-{asked}".replace(" ", "-"),
        [[ABOUT_THE_CHANGE], []],
        [failing(target=PAST_THE_FIRST,
                 repairable_findings=[repair_of(ABOUT_THE_CHANGE)]), later, PASS],
        routes=ROUTES)
    assert run.state["retry_count"] == 1
    if made:
        assert ended(run)[SLUG] == ("repaired", "")
        assert filed(filings, SLUG) == 0
        return
    assert ended(run)[SLUG] == ("to_the_backlog", NOT_STARTED_GROUND)
    assert filed(filings, SLUG) == 1
    repair = [story_inspection.fix_part(repair_of(ABOUT_THE_CHANGE)["path"],
                                        story_inspection.PART_REPAIR)]
    assert story_inspection.parts_said(repair) in brief_body(run, SLUG)


@pytest.mark.parametrize("returning", ["its wording again", "its repair"])
def test_a_repair_that_waited_is_answered_only_for_its_own_file(
        tmp_path, filings, monkeypatch, returning):
    """The first verdict asks for a finding's code and its wording to be
    fixed over a red fresh-clone run, so the wording goes back and the repair
    waits for the verification it returns to. That verification asks for the
    wording again and not the repair: asking for another part of the fix does
    not answer a repair that waited, so it is sent back once and told the
    repair it left, and the re-run asks for the repair, which the run makes.
    The control asks for the repair at once, and is not sent back. Either
    way the finding ends repaired, every part made."""
    both = verdict(correct=[correction_of(ABOUT_THE_CHANGE)],
                   repair=[repair_of(ABOUT_THE_CHANGE)])
    repair = verdict(repair=[repair_of(ABOUT_THE_CHANGE)])
    later = ([verdict(correct=[correction_of(ABOUT_THE_CHANGE)]), repair, PASS]
             if returning == "its wording again" else [repair, PASS])
    run = fixed.postponing_run(tmp_path, monkeypatch,
                               f"waited-{returning}".replace(" ", "-"),
                               [both, *later], slug=SLUG)
    routes = fixed.self_routes(run)
    if returning == "its wording again":
        (record,) = routes
        assert record["failure"] == fixed.UNANSWERED
        assert repair_of(ABOUT_THE_CHANGE)["location"] in record["statement"]
    else:
        assert routes == []
    assert ended(run)[SLUG] == ("repaired", "")
    assert filed(filings, SLUG) == 0


def test_a_half_made_fix_found_again_still_owes_its_other_part(
        tmp_path, filings):
    """The first attempt's failing verdict names the finding in a blocking
    issue, which the stage its retry enters makes, and asks for its repair,
    which the retry enters past. The retried attempt's inspection finds the
    finding again and its verdict says nothing: it goes on owing the repair,
    so it is filed once as never started, naming the repair, rather than
    standing anew as one repaired would. Its verification was told what was
    still to be made."""
    blocking = inspected.failing_naming(ABOUT_THE_CHANGE)["blocking_issues"]
    run = completed(
        tmp_path, "half-made-again", [[ABOUT_THE_CHANGE], [ABOUT_THE_CHANGE]],
        [failing(target=PAST_THE_FIRST, blocking_issues=blocking,
                 repairable_findings=[repair_of(ABOUT_THE_CHANGE)]), PASS],
        routes=ROUTES)
    repair = [story_inspection.fix_part(repair_of(ABOUT_THE_CHANGE)["path"],
                                        story_inspection.PART_REPAIR)]
    assert handed_on(run, 1)[SLUG][story_inspection.HOLDS_STILL_OWED_FIELD] == repair
    assert ended(run)[SLUG] == ("to_the_backlog", NOT_STARTED_GROUND)
    assert filed(filings, SLUG) == 1
    assert story_inspection.parts_said(repair) in brief_body(run, SLUG)


#: What the retried attempt's verdict asks for of the finding it says the
#: first one is the same as, and whether every part owed is then made.
OF_THE_OTHER = {
    "its wording alone": (verdict(correct=[correction_of(REPHRASED)]), False),
    "its wording and its code": (
        verdict(correct=[correction_of(REPHRASED)], repair=[repair_of(REPHRASED)]),
        True),
}


@pytest.mark.parametrize("asked", sorted(OF_THE_OTHER))
def test_what_a_finding_said_to_be_the_same_still_owes_is_owed_of_the_other(
        tmp_path, filings, asked):
    """The first attempt's retry enters past the stage that makes the repair
    its verdict asked for, so the repair is owed. The retried attempt's
    inspection reports the problem under another slug, and its verdict says
    the first is the same as the second and asks for the second's wording
    alone: the repair the first still owed is owed of the second, which is
    filed once as never started and is not named as repaired, while nothing
    is filed for the first. Asking for the second's code as well — the
    control — makes the part owed, and nothing is filed."""
    ask, made = OF_THE_OTHER[asked]
    run = completed(
        tmp_path, f"owed-passed-{asked}".replace(" ", "-"),
        [[ABOUT_THE_CHANGE], [REPHRASED]],
        [failing(target=PAST_THE_FIRST,
                 repairable_findings=[repair_of(ABOUT_THE_CHANGE)]),
         {**ask, "declined_findings": [
             declining(SLUG, **{SAME_AS: REPHRASED["slug"]})]}, PASS],
        routes=ROUTES)
    assert ended(run)[SLUG] == ("merged", REPHRASED["slug"])
    assert filed(filings, SLUG) == 0
    if made:
        assert ended(run)[REPHRASED["slug"]] == ("repaired", "")
        assert filed(filings, REPHRASED["slug"]) == 0
    else:
        assert ended(run)[REPHRASED["slug"]] == (
            "to_the_backlog", NOT_STARTED_GROUND)
        assert filed(filings, REPHRASED["slug"]) == 1


@pytest.mark.parametrize("asked", ["its wording", "its code and its wording"])
def test_a_code_fix_refused_for_naming_no_source_is_owed_once_its_wording_is_asked(
        tmp_path, filings, asked):
    """A repair whose decision names no source is refused, so its file's
    code fix is owed. The later verdict asks for the wording of the same file
    alone, which is made: a change to the code and a change to the wording
    of one file are separate parts, so the code fix is still owed and the
    finding is filed once, not named as repaired. The control asks for both
    the code and the wording, and the finding is named as repaired."""
    decided_repair = {**repair_of(ABOUT_THE_CHANGE),
                      fixed.DECISION: dict(every_path.decided.SOURCELESS["absent"])}
    later = (verdict(correct=[correction_of(ABOUT_THE_CHANGE)])
             if asked == "its wording" else
             verdict(correct=[correction_of(ABOUT_THE_CHANGE)],
                     repair=[repair_of(ABOUT_THE_CHANGE)]))
    run = completed(tmp_path, f"sourceless-{asked}".replace(" ", "-"),
                    [[ABOUT_THE_CHANGE]],
                    [verdict(repair=[decided_repair, fixed.UNRELATED]), later,
                     PASS])
    assert inspected.events_of_kind(run, fixed.decided.DECISION_REFUSED)
    if asked == "its wording":
        assert ended(run)[SLUG][0] == "to_the_backlog"
        assert filed(filings, SLUG) == 1
    else:
        assert ended(run)[SLUG] == ("repaired", "")
        assert filed(filings, SLUG) == 0


#: The two parts of the finding's fix the cases below ask for, each in the
#: file the verdict entry asking for it names.
REPAIR_PART = story_inspection.fix_part(repair_of(ABOUT_THE_CHANGE)["path"],
                                        story_inspection.PART_REPAIR)
CORRECTION_PART = story_inspection.fix_part(
    correction_of(ABOUT_THE_CHANGE)["path"], story_inspection.PART_CORRECTION)


def names_still_to_be_made(body: str, *parts: dict) -> bool:
    """Whether a brief's body names each of `parts` as still to be made, in
    the words the program composes for a brief."""
    return all(story_inspection.parts_said([one]) in body for one in parts)


#: Where the first attempt's retry enters: past the stage that makes the
#: repair its failing verdict asked for, so that part is never made, or at
#: that stage — the control — where every part asked for is started.
ENTERED = {"past the stage that makes it": PAST_THE_FIRST,
           "at the stage that makes it": CATEGORY}


def half_made(entered: str) -> dict:
    """The first attempt's failing verdict: it asks for the finding's repair
    and sends the run to a retry entering where `entered` says."""
    return failing(target=ENTERED[entered],
                   repairable_findings=[repair_of(ABOUT_THE_CHANGE)])


@pytest.mark.parametrize("entered", sorted(ENTERED))
def test_a_half_made_fix_declined_by_name_is_filed_naming_the_part_still_owed(
        tmp_path, filings, entered):
    """The first attempt's retry enters past the stage that makes the repair
    its verdict asked for, so the repair is owed, and the retried attempt's
    verdict declines the finding by name with a reason. It is filed once,
    closing with that reason, and its brief names the repair as still to be
    made: a decline settles nothing of what is owed. In the control the retry
    entered the stage that makes the repair, which was started, and the same
    decline files it with that reason and no part still to be made. Before
    this case the decline dropped what was owed, and the brief named
    nothing."""
    run = completed(tmp_path, f"half-declined-{entered}".replace(" ", "-"),
                    [[ABOUT_THE_CHANGE], []],
                    [half_made(entered),
                     verdict(decline=[declining(SLUG, LATER_REASON)])],
                    routes=ROUTES)
    assert run.state["retry_count"] == 1
    assert ended(run)[SLUG][0] == "to_the_backlog"
    assert filed(filings, SLUG) == 1
    body = brief_body(run, SLUG)
    assert LATER_REASON in body
    assert names_still_to_be_made(body, REPAIR_PART) is (
        ENTERED[entered] == PAST_THE_FIRST)


@pytest.mark.parametrize("entered", sorted(ENTERED))
def test_a_half_made_fix_a_spent_allowance_leaves_is_filed_naming_every_part_still_owed(
        tmp_path, filings, entered):
    """The run may take one correction pass. The first attempt's retry
    enters past the stage that makes the repair its verdict asked for, so the
    repair is owed; the retried attempt's first verdict asks for the
    finding's wording, which its pass makes, and the next asks for the
    wording again with the allowance spent. The finding is left as abandoned
    and filed once, its brief naming as still to be made both the wording
    the spent allowance kept from being made and the repair owed before it.
    In the control every part asked for before was started, and the brief
    names the wording alone. Before this case the spent allowance kept only
    the parts its own verdict asked for, and the repair was lost."""
    run = completed(tmp_path, f"half-spent-{entered}".replace(" ", "-"),
                    [[ABOUT_THE_CHANGE], []],
                    [half_made(entered),
                     verdict(correct=[correction_of(ABOUT_THE_CHANGE)]),
                     verdict(correct=[correction_of(ABOUT_THE_CHANGE)])],
                    routes=ROUTES, corrections=1)
    assert run.state["retry_count"] == 1
    assert run.state["correction_pass_count"] == 1
    assert ended(run)[SLUG][0] == "abandoned"
    assert filed(filings, SLUG) == 1
    body = brief_body(run, SLUG)
    assert names_still_to_be_made(body, CORRECTION_PART)
    assert names_still_to_be_made(body, REPAIR_PART) is (
        ENTERED[entered] == PAST_THE_FIRST)


#: What the verification a red fresh-clone run's correction pass returns to
#: is followed by, once it has been sent back for leaving the waiting repair
#: unanswered: a re-run leaving it unanswered again, with no send-back left,
#: or — the control — one asking for the repair, which the run makes.
AFTER_THE_SEND_BACK = {
    "left unanswered again": [PASS],
    "asked for": [verdict(repair=[repair_of(ABOUT_THE_CHANGE)]), PASS],
}


@pytest.mark.parametrize("after", sorted(AFTER_THE_SEND_BACK))
def test_a_waiting_repair_left_unanswered_with_no_send_back_left_is_filed_naming_it(
        tmp_path, filings, monkeypatch, after):
    """The first verdict asks for the finding's wording and its code to be
    fixed over a red fresh-clone run, so the wording goes back and the repair
    waits. The verification the pass returns to leaves the repair unanswered
    and is sent back once; the re-run leaves it unanswered again, and no
    send-back is left. The finding is filed once, its brief naming the repair
    as still to be made — the wording that was made settles nothing of it.
    In the control the re-run asks for the repair, every part is started, and
    the finding is named as repaired. Before this case what the repair owed
    was dropped when the finding was left, and the brief named nothing."""
    both = verdict(correct=[correction_of(ABOUT_THE_CHANGE)],
                   repair=[repair_of(ABOUT_THE_CHANGE)])
    run = fixed.postponing_run(
        tmp_path, monkeypatch, f"unanswered-{after}".replace(" ", "-"),
        [both, PASS, *AFTER_THE_SEND_BACK[after]], slug=SLUG)
    (sent_back,) = fixed.self_routes(run)
    assert sent_back["failure"] == fixed.UNANSWERED
    if after == "asked for":
        assert ended(run)[SLUG] == ("repaired", "")
        assert filed(filings, SLUG) == 0
        return
    assert ended(run)[SLUG][0] == "to_the_backlog"
    assert filed(filings, SLUG) == 1
    assert names_still_to_be_made(brief_body(run, SLUG), REPAIR_PART)


#: What the verification after a repair the harness put back asks for of its
#: finding, and whether every part of the fix is then made: the wording of
#: the same file alone, or the repair again, under no decision.
AFTER_A_PUT_BACK = {
    "its wording alone": (verdict(correct=[correction_of(ABOUT_THE_CHANGE)]),
                          False),
    "its repair again": (verdict(repair=[repair_of(ABOUT_THE_CHANGE)]), True),
}


@pytest.mark.parametrize("asked", sorted(AFTER_A_PUT_BACK))
def test_a_repair_the_harness_put_back_stays_owed_until_it_is_asked_for_again(
        tmp_path, filings, asked):
    """The finding's repair rests on a decision about the story's own code
    and touches a line older than the story, so the harness puts the file
    back and refuses the decision. The next verdict asks for the wording of
    the same file alone, which is made: the repair put back is still owed, so
    the finding is filed once as never started, its brief naming the repair.
    The control asks for the repair again, which the run starts, and the
    finding is named as repaired. Before this case the put-back owed nothing,
    and the wording alone counted the finding repaired."""
    later, made = AFTER_A_PUT_BACK[asked]
    name = f"put-back-{asked}".replace(" ", "-")
    target, harness = fresh(tmp_path, name)
    own_code.write(target, inspected.CHANGED_FILE, own_code.OLDER_TEXT)
    conftest.commit_setup(target, own_code.OLDER_CODE_SUBJECT)
    run = drive(target, harness, tmp_path, name=name,
                per_attempt=[[ABOUT_THE_CHANGE]],
                verdicts=[every_path.ASKING_ON_THE_STORYS_CODE, later, PASS],
                runner_type=every_path.OverOlderCode,
                repairs=[own_code.ON_AN_OLDER_LINE])
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert inspected.events_of_kind(run, fixed.decided.DECISION_REFUSED)
    if made:
        assert ended(run)[SLUG] == ("repaired", "")
        assert filed(filings, SLUG) == 0
        return
    assert ended(run)[SLUG] == ("to_the_backlog", NOT_STARTED_GROUND)
    assert filed(filings, SLUG) == 1
    assert names_still_to_be_made(brief_body(run, SLUG), REPAIR_PART)


#: What the resumed entry's verdict asks for of the finding whose repair the
#: resume entered past, and whether every part of its fix is then made.
ASKED_AFTER_THE_RESUME = {
    "another part alone": (verdict(correct=[correction_of(ABOUT_THE_CHANGE)]),
                           False),
    "both parts": (verdict(correct=[correction_of(ABOUT_THE_CHANGE)],
                           repair=[repair_of(ABOUT_THE_CHANGE)]), True),
}


@pytest.mark.parametrize("asked", sorted(ASKED_AFTER_THE_RESUME))
def test_a_part_whose_stage_a_resume_entered_past_stays_owed(
        tmp_path, filings, asked):
    """The run ceiling stops the run before the stage that makes the repair
    its verdict asked for, and the resume enters past that stage, so the
    repair is never started. The resumed entry's verdict asks for the
    wording of the same file alone, which is made: the repair is still owed,
    so the finding is filed once as never started, its brief naming the
    repair, and it is not named as repaired. The control asks for both parts,
    and the run makes both and names it as repaired."""
    later, made = ASKED_AFTER_THE_RESUME[asked]
    name = f"resumed-past-{asked}".replace(" ", "-")
    target, harness, stopped = every_path.stopped_before_its_first_stage(
        tmp_path, name, verdict(repair=[repair_of(ABOUT_THE_CHANGE)]))
    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    run = drive(target, harness, tmp_path, per_attempt=[[]],
                verdicts=[later, PASS], name=f"{name}-resumed",
                start_stage=VALIDATING)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["resume_count"] == 1
    assert run.runner.calls[:2] == [VALIDATING, JUDGING]
    if made:
        every_path.accounted_as_repaired(run, filings, SLUG)
        return
    every_path.accounted_as_never_started(run, filings, SLUG)
    assert names_still_to_be_made(brief_body(run, SLUG), REPAIR_PART)


@pytest.mark.parametrize("entered", sorted(ENTERED))
def test_what_a_merged_finding_owes_is_named_in_the_brief_of_the_one_it_is_the_same_as(
        tmp_path, filings, entered):
    """The first attempt's retry enters past the stage that makes the repair
    its verdict asked for, so the repair is owed. The retried attempt's
    inspection reports the problem under another slug, and its verdict says
    the first is the same as the second and declines the second by name.
    Nothing is filed for the first; the second is filed once, closing with
    the decline's reason, and its brief names the repair the first still
    owed, which is owed of it now. In the control every part asked for was
    started, and the second's brief names no part. Before this case what the
    first owed reached the second only where the second stood acted on."""
    run = completed(
        tmp_path, f"merged-left-{entered}".replace(" ", "-"),
        [[ABOUT_THE_CHANGE], [REPHRASED]],
        [half_made(entered),
         verdict(decline=[declining(SLUG, **{SAME_AS: REPHRASED["slug"]}),
                          declining(REPHRASED["slug"], LATER_REASON)])],
        routes=ROUTES)
    assert run.state["retry_count"] == 1
    assert ended(run)[SLUG] == ("merged", REPHRASED["slug"])
    assert filed(filings, SLUG) == 0
    assert ended(run)[REPHRASED["slug"]][0] == "to_the_backlog"
    assert filed(filings, REPHRASED["slug"]) == 1
    body = brief_body(run, REPHRASED["slug"])
    assert LATER_REASON in body
    assert names_still_to_be_made(body, REPAIR_PART) is (
        ENTERED[entered] == PAST_THE_FIRST)


# ==========================================================================
# A finding of a kind only the target declares
# ==========================================================================


def declaring_its_own_kinds(target: Path) -> None:
    """Give a target the kinds module's list of brief kinds — the harness's,
    less one kind and plus one of its own — named in its configuration."""
    (target / kinds.KINDS_REL).write_text(kinds.kinds_text(), encoding="utf-8")
    config = target / ".harness" / "config.yaml"
    config.write_text(config.read_text(encoding="utf-8")
                      + f"{kinds.KEY}: {kinds.KINDS_REL}\n", encoding="utf-8")
    conftest.commit_setup(target, "the target declares its kinds of brief")


#: The kind each run's finding is filed under: the one the target's list
#: adds, or — the control — a kind of the harness's the target's list keeps.
TARGETS_KINDS = {
    "a kind only the target declares": kinds.ADDED[kinds.NAME],
    "a kind the harness declares": next(
        name for name in kinds.REPOSITORY_NAMES
        if name != kinds.ADDED[kinds.NAME]),
}


@pytest.mark.parametrize("kind", sorted(TARGETS_KINDS))
def test_a_finding_of_a_kind_the_target_declares_found_again_is_one_finding(
        tmp_path, filings, kind):
    """On a target declaring a kind of brief of its own, the retried
    attempt's inspection finds the first attempt's finding again under its
    slug, in the same file and of that kind. It is one finding, followed
    under its one name and filed once; no slug is numbered. The control is
    the same run with the finding of a kind the harness declares too. Before
    this case the run read what it already followed against the harness's
    list of kinds, so the earlier finding of the target's kind could not be
    read, the later one was taken for a different defect under a used name,
    numbered, and filed twice. The numbering case above is the control for
    the absence of a numbered slug: the same readings find one there."""
    category = TARGETS_KINDS[kind]
    assert category in kinds.REPOSITORY_NAMES
    one = {**ABOUT_THE_CHANGE, "category": category}
    name = f"kind-{kind}".replace(" ", "-")
    target, harness = fresh(tmp_path, name)
    declaring_its_own_kinds(target)
    run = drive(target, harness, tmp_path, name=name, per_attempt=[[one], [one]],
                verdicts=[failing(), PASS])
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert run.state["retry_count"] == 1
    assert filed(filings, SLUG) == 1
    assert judging.brief(run, SLUG)["category"] == category
    numbered = f"{SLUG}-2"
    assert filed(filings, numbered) == 0
    assert not any(numbered in line for line in run.messages)


# ==========================================================================
# The further faults the description names
# ==========================================================================

OWN = fixed.OWN
OWN_SLUG = fixed.OWN_SLUG


@pytest.mark.parametrize("retried", [True, False], ids=["retried", "not retried"])
def test_a_finding_the_verifier_raised_itself_and_left_is_filed_after_a_retry(
        tmp_path, filings, retried):
    """The verifier raises a finding of its own and asks for its wording to
    be fixed; the verification the pass returns to declines it by name, and,
    failing, sends the run to a retry. It is filed once with that reason —
    as it is where the same verification passes and nothing is retried,
    the control. Before #704 the retry's final attempt alone was filed, and
    the finding was lost."""
    returning = (failing(decline=[declining(OWN_SLUG)]) if retried
                 else verdict(decline=[declining(OWN_SLUG)]))
    later = [PASS] if retried else []
    run = completed(tmp_path, f"own-left-{retried}", [[], []] if retried else [[]],
                    [verdict(correct=[OWN]), returning, *later])
    assert run.state["retry_count"] == int(retried)
    assert ended(run)[OWN_SLUG] == ("to_the_backlog", REASON)
    assert filed(filings, OWN_SLUG) == 1


@pytest.mark.parametrize("declined", [True, False], ids=["declined", "said nothing"])
def test_what_a_run_stopped_before_any_verdict_found_is_filed_after_the_resume(
        tmp_path, filings, declined):
    """The verifier's every try fails, so the run escalates having reached
    no verdict on what its inspection routed. The resumed entry's inspection
    reports nothing; its verification is handed the finding, and where it
    declines it by name the finding is filed with that reason, and where it
    says nothing it is filed once, saying no verification reached a verdict
    on it. Before #704 the stopped entry's finding was lost."""
    name = f"no-verdict-{declined}"
    target, harness = fresh(tmp_path, name)
    turns = range(inspected.STAGE_NAMES.index(JUDGING),
                  len(inspected.STAGE_NAMES) + fixed.FAILURE_BUDGET)
    stopped = drive(target, harness, tmp_path, per_attempt=[[ABOUT_THE_CHANGE]],
                    verdicts=[], name=name,
                    refused={turn: every_path.failed() for turn in turns})
    assert stopped.state["status"] == "escalated"
    assert inspected.accounting_files(stopped) == []
    run = resumed(target, harness, tmp_path, stopped, per_attempt=[[]],
                  verdicts=[verdict(decline=[declining(SLUG, LATER_REASON)])
                            if declined else PASS], name=name)
    assert SLUG in handed_on(run, 0)
    assert ended(run)[SLUG] == (
        "to_the_backlog", LATER_REASON if declined else NO_VERDICT_GROUND)
    assert filed(filings, SLUG) == 1


@pytest.mark.parametrize("said", [True, False], ids=["said", "not said"])
def test_a_finding_declined_and_then_fixed_in_passing_can_be_said_to_be_fixed(
        tmp_path, filings, said):
    """The first verdict declines the routed finding and asks for an
    unrelated repair; the verification that repair returns to sees the
    problem gone and says it is already fixed. Nothing is filed, and the
    finding is named among the repaired with those words. The control says
    nothing, and the finding is filed with the first reason. Before #704 the
    verifier had no way to say so."""
    returning = (verdict(decline=[declining(SLUG, **{ALREADY_FIXED: FIXED_WORDS})])
                 if said else PASS)
    run = completed(tmp_path, f"in-passing-{said}", [[ABOUT_THE_CHANGE]],
                    [verdict(repair=[fixed.UNRELATED], decline=[declining(SLUG)]),
                     returning])
    if said:
        ended_as(run, SLUG, ("repaired", FIXED_WORDS))
        assert filed(filings, SLUG) == 0
    else:
        assert ended(run)[SLUG] == ("to_the_backlog", REASON)
        assert filed(filings, SLUG) == 1


@pytest.mark.parametrize("again", ["a file more", "another slug"])
def test_one_problem_found_before_and_after_a_resume_is_filed_once(
        tmp_path, filings, again):
    """The stopped entry's inspection routes the finding; the resumed one's
    reports it again under its own slug, in another category and with a file
    more, and the two are one finding, filed once in the newer words. The
    control reports a different problem's words under another slug, and both
    are filed. Before #704 the first case filed it twice."""
    assert AGAIN_WITH_A_FILE_MORE["category"] != ABOUT_THE_CHANGE["category"]
    assert story_inspection.finding_files(ABOUT_THE_CHANGE) & \
        story_inspection.finding_files(AGAIN_WITH_A_FILE_MORE)
    name = f"across-{again}".replace(" ", "-")
    target, harness, stopped = escalated(tmp_path, name, [[ABOUT_THE_CHANGE]],
                                         [failing()])
    later = AGAIN_WITH_A_FILE_MORE if again == "a file more" else REPHRASED
    run = resumed(target, harness, tmp_path, stopped, per_attempt=[[later]],
                  verdicts=[PASS], name=name)
    assert filed(filings, later["slug"]) == 1
    if again == "a file more":
        assert sum(slugs.count(SLUG) for slugs in filings) == 1
        assert judging.brief(run, SLUG)["body"].startswith(later["body"])
    else:
        assert filed(filings, SLUG) == 1


# ==========================================================================
# An answer the run cannot use
# ==========================================================================

#: A finding the first attempt routes beside the one each answer is about.
OTHER = fixed.OTHER_FOUND
OTHER_SLUG = OTHER["slug"]

#: Each answer the run cannot use: the inspections, the verdicts, and the
#: field of the answer that could not be read.
UNUSABLE = {
    "already fixed, of what the attempt's own inspection just made": (
        [[ABOUT_THE_CHANGE]],
        [verdict(decline=[declining(SLUG, **{ALREADY_FIXED: FIXED_WORDS})])],
        ALREADY_FIXED),
    "the same as itself": (
        [[ABOUT_THE_CHANGE]],
        [verdict(decline=[declining(SLUG, **{SAME_AS: SLUG})])], SAME_AS),
    "the same as a slug the run does not know": (
        [[ABOUT_THE_CHANGE]],
        [verdict(decline=[declining(SLUG, **{SAME_AS: "zzz-no-such-finding"})])],
        SAME_AS),
    "a circle": (
        [[ABOUT_THE_CHANGE, OTHER]],
        [verdict(decline=[declining(SLUG, **{SAME_AS: OTHER_SLUG}),
                          declining(OTHER_SLUG, **{SAME_AS: SLUG})])],
        SAME_AS),
    "the same as one repaired before it was found": (
        [[OTHER], [ABOUT_THE_CHANGE]],
        [failing(blocking_issues=inspected.failing_naming(OTHER)["blocking_issues"]),
         verdict(decline=[declining(SLUG, **{SAME_AS: OTHER_SLUG})])],
        SAME_AS),
}


@pytest.mark.parametrize("answer", sorted(UNUSABLE))
def test_an_answer_the_run_cannot_use_leaves_the_finding_filed_and_said(
        tmp_path, filings, answer):
    """Each answer the run cannot use leaves the finding to be filed, its
    decline recording the answer's field as one that could not be read, and
    the brief saying an answer the run could not use was given. The usable
    answers above, which file nothing, are the control, and so is the next
    case, whose already fixed is said where the run can use it."""
    per_attempt, verdicts, field = UNUSABLE[answer]
    run = completed(tmp_path, f"unusable-{answer[:24]}".replace(" ", "-"),
                    per_attempt, verdicts)
    assert filed(filings, SLUG) == 1
    assert ended(run)[SLUG][0] == "to_the_backlog"
    standing = story_inspection.where_findings_stand(run.run_dir, ARTIFACT)[SLUG]
    assert field in standing.entry["unreadable"], standing.entry
    assert UNUSABLE_SAID in brief_body(run, SLUG)


#: What a brief filed after an answer the run could not use says of it: the
#: words the program composes, read back as written.
UNUSABLE_SAID = "in an answer the run could not use"


def test_already_fixed_said_on_a_later_verdict_is_used(tmp_path, filings):
    """The control for the first unusable answer: the same words said on the
    verification a repair pass returns to, after the inspection's tree has
    changed, settle the finding and nothing is filed."""
    run = completed(tmp_path, "already-fixed-later", [[ABOUT_THE_CHANGE]],
                    [verdict(repair=[fixed.UNRELATED]),
                     verdict(decline=[declining(SLUG, **{ALREADY_FIXED: FIXED_WORDS})])])
    ended_as(run, SLUG, ("repaired", FIXED_WORDS))
    assert filed(filings, SLUG) == 0


def test_already_fixed_refused_on_the_first_verdict_is_used_when_a_later_verdict_says_it(
        tmp_path, filings):
    """The attempt's first verdict asks for a repair of its own and says the
    finding the attempt's inspection routed is already fixed, which the run
    refuses, because that inspection has just read the tree the verdict
    judges. The verification the repair pass returns to says it again, after
    the pass changed the tree, and the answer is used there: the finding is
    named among the repaired with those words, the judgement log keeps it as
    said to be already fixed, and nothing is filed for it. A refusal one
    verdict of the attempt met does not carry over to a later one; only the
    same verdict asked about a second time keeps it, which the case driving
    the accounting as a function in
    tests/test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it.py
    holds.

    The run's events say the answer could not be used once, of the first
    verdict, which is the premise. The control is the case above, the same
    run without the first verdict's answer, which ends the same; the already
    fixed case of the unusable answers above is where the same readings find
    the answer refused and the finding filed. Before the refusal was confined
    to the same verdict asked about again, the run refused the answer on every
    later verdict of the attempt too, and filed a brief for the finding."""
    answer = declining(SLUG, **{ALREADY_FIXED: FIXED_WORDS})
    run = completed(tmp_path, "already-fixed-refused-then-said-again",
                    [[ABOUT_THE_CHANGE]],
                    [verdict(repair=[fixed.UNRELATED], decline=[answer]),
                     verdict(decline=[answer])])
    refused = [line for line in run.messages
               if f"{SLUG} ({ALREADY_FIXED})" in line]
    assert len(refused) == 1, run.messages
    ended_as(run, SLUG, ("repaired", FIXED_WORDS))
    assert filed(filings, SLUG) == 0
    record = judged(run)[SLUG]
    assert record[judging.JUDGEMENT] == story_inspection.SAID_ALREADY_FIXED
    assert FIXED_WORDS in record[judging.JUDGEMENT_WORDS]


@pytest.mark.parametrize("routes", [False, True],
                         ids=["routing nothing", "routing a finding"])
def test_already_fixed_said_after_a_first_verdict_that_wrote_no_record_is_used(
        tmp_path, filings, routes):
    """The first attempt's inspection routes a finding and its failing verdict
    declines it. The retried attempt's inspection holds one about a file the
    story did not change and, unless the case says otherwise, routes nothing,
    so that attempt's first verdict, which asks only for the earlier
    finding's repair, has nothing of its own attempt to record and leaves
    that attempt no decisions record. The verification the repair pass
    returns to says the held finding is already fixed. That is not the
    attempt's first verdict, whatever record the attempt has, so the answer
    is used: the held finding is named among the repaired with those words,
    the judgement log and the completion line keep it, nothing is filed for
    it, and the earlier finding, whose repair the pass made, ends repaired.

    The second parameter is the control, where the retried attempt's
    inspection also routes a finding, so its first verdict leaves that
    attempt a decisions record, and the run ends the same way. The already
    fixed case of the unusable answers above, said on an attempt's first
    verdict, is where the same readings find the answer refused and the
    finding filed. Before the coordinator told the accounting which verdict
    was its attempt's first, the run read a first verdict off the missing
    record, refused this answer and filed a brief for the held finding."""
    held = BESIDE["slug"]
    second = [REPHRASED, BESIDE] if routes else [BESIDE]
    run = completed(tmp_path, f"already-fixed-after-{routes}",
                    [[ABOUT_THE_CHANGE], second],
                    [failing(decline=[declining(SLUG)]),
                     verdict(repair=[repair_of(ABOUT_THE_CHANGE)]),
                     verdict(decline=[declining(held, **{ALREADY_FIXED: FIXED_WORDS})])])
    assert run.state["retry_count"] == 1
    assert findings_held(run, 2) == [held]
    assert findings_routed(run, 2) == ([REPHRASED["slug"]] if routes else [])
    ended_as(run, held, ("repaired", FIXED_WORDS))
    assert filed(filings, held) == 0
    record = judged(run)[held]
    assert record[judging.JUDGEMENT] == story_inspection.SAID_ALREADY_FIXED
    assert FIXED_WORDS in record[judging.JUDGEMENT_WORDS]
    assert held in completion_line(run)
    assert ended(run)[SLUG] == ("repaired", "")
    assert filed(filings, SLUG) == 0


def test_the_same_as_a_finding_repaired_after_this_one_was_found_is_used(
        tmp_path, filings):
    """The first attempt's inspection routes a finding and its failing
    verdict leaves it. The retried attempt's inspection reports the same
    problem under another slug; that attempt's first verdict asks for the
    earlier finding's repair, which its pass makes, and the verification the
    pass returns to says the newer finding is the same as the earlier one.
    The earlier finding was found first but repaired after the newer was
    found, so the inspection that found the newer read a tree the repair had
    not yet touched, and the answer is used: nothing is filed for the newer,
    the completion report names it beside the earlier, which is named among
    the repaired, and the judgement log and the completion line keep it. The
    control is the case above whose named finding was repaired before the
    newer was found, where the same readings find the newer filed. Before
    this case the run read the order from where each finding was found rather
    than from when the verdict asking for the repair stood, and refused the
    answer."""
    newer = REPHRASED["slug"]
    run = completed(tmp_path, "same-as-repaired-later",
                    [[ABOUT_THE_CHANGE], [REPHRASED]],
                    [failing(decline=[declining(SLUG)]),
                     verdict(repair=[repair_of(ABOUT_THE_CHANGE)]),
                     verdict(decline=[declining(newer, **{SAME_AS: SLUG})])])
    assert run.state["retry_count"] == 1
    assert ended(run)[SLUG] == ("repaired", "")
    assert filed(filings, SLUG) == 0
    assert ended(run)[newer] == ("merged", SLUG)
    assert filed(filings, newer) == 0
    assert judged(run)[newer][judging.JUDGEMENT] == \
        story_inspection.SAID_SAME_AS_ANOTHER
    assert newer in completion_line(run)


# ==========================================================================
# What each verification is handed
# ==========================================================================


def test_each_verification_is_handed_what_the_run_still_holds(tmp_path):
    """The first attempt routes one finding and holds one about another
    file; its failing verdict declines the routed one. Its verification was
    handed the held one alone — the routed one its own findings record hands
    it, undecided. The retried attempt's verification, whose inspection
    reports nothing, is handed both: each with who found it, whether the
    story changed a file it is about, and why it was left."""
    run = completed(tmp_path, "handed", [[ABOUT_THE_CHANGE, BESIDE], []],
                    [failing(decline=[declining(SLUG)]), PASS])
    first, second = handed_on(run, 0), handed_on(run, 1)
    assert list(first) == [BESIDE["slug"]]
    assert first[BESIDE["slug"]][story_inspection.HOLDS_OWNED_FIELD] is False
    assert sorted(second) == sorted([SLUG, BESIDE["slug"]])
    routed = second[SLUG]
    assert routed[story_inspection.HOLDS_OWNED_FIELD] is True
    assert routed[story_inspection.HOLDS_WHY_FIELD] == REASON
    assert routed["finding"] == ABOUT_THE_CHANGE
    assert routed[story_inspection.HOLDS_FOUND_BY_FIELD] and second[BESIDE["slug"]][story_inspection.HOLDS_FOUND_BY_FIELD]


def test_a_dropped_finding_is_not_handed_on_unless_found_again(tmp_path):
    """A finding the first attempt's verdict dropped is not handed to the
    retried attempt's verification where that attempt's inspection does not
    find it; where it does, it is handed with what was decided before — the
    drop and its words. The held finding beside it, handed both times, is the
    control."""
    for again, name in ((False, "dropped-not-found"), (True, "dropped-found")):
        run = completed(
            tmp_path, name, [[ABOUT_THE_CHANGE, BESIDE],
                             [ABOUT_THE_CHANGE] if again else []],
            [failing(decline=[declining(SLUG, not_worth_filing=DROP_WORDS)]),
             PASS])
        second = handed_on(run, 1)
        assert BESIDE["slug"] in second
        if again:
            decided = second[SLUG][story_inspection.HOLDS_DECIDED_BEFORE_FIELD]
            assert decided[story_inspection.HOLDS_STOOD_FIELD] == story_inspection.DROPPED
            assert decided[story_inspection.NOT_WORTH_FIELD] == DROP_WORDS
        else:
            assert SLUG not in second


def test_a_part_still_owed_is_handed_as_still_to_be_made(tmp_path):
    """The first attempt's retry entered past the stage that makes the
    repair it asked for, so the retried attempt's verification is handed the
    finding with that repair still to be made. The control is the same run
    whose retry entered the stage that makes it, where nothing is owed."""
    for past, name in ((True, "owed-handed"), (False, "made-handed")):
        target = PAST_THE_FIRST if past else CATEGORY
        run = completed(
            tmp_path, name, [[ABOUT_THE_CHANGE], []],
            [failing(target=target,
                     repairable_findings=[repair_of(ABOUT_THE_CHANGE)]), PASS],
            routes=ROUTES)
        second = handed_on(run, 1)
        if past:
            assert second[SLUG][story_inspection.HOLDS_STILL_OWED_FIELD] == [
                story_inspection.fix_part(repair_of(ABOUT_THE_CHANGE)["path"],
                                          story_inspection.PART_REPAIR)]
        else:
            assert story_inspection.HOLDS_STILL_OWED_FIELD not in second.get(SLUG, {})


# ==========================================================================
# What both shipped verifier prompts say of it
# ==========================================================================

#: The phrase that opens the passage the list is rendered beneath.
HOLDS_PASSAGE = "The findings this run still holds"


@pytest.mark.parametrize("name", sorted(routed.shipped_prompt_texts()))
def test_each_verifier_prompt_says_what_the_run_still_holds_and_how_to_answer_it(
        name):
    """Each shipped verifier prompt, read as its stage is given it, carries
    the slot the list is rendered in and says beside it: that each finding
    there is to be answered, how to say one is already fixed or the same as
    another, what is still to be made and what was decided before, that a
    repair that waited is answered for its own file and asking for another
    part does not answer it, that the list widens nothing a verification a
    pass returned to may send the story back for, and what a statement in
    its place means. The triage paragraph says asking for one part of a fix
    leaves the others owed, and the passage on findings of the verifier's
    own says their slug differs from every slug the run holds. Both prompts
    take it from the one shared text, so they say it in the same words."""
    texts = routed.shipped_prompt_texts()
    passage = routed.paragraph_containing(texts[name], HOLDS_PASSAGE)
    assert f"{{{{{HOLDS}}}}}" in passage
    for words in ("Answer each one", "already fixed or the same as another",
                  f"`{story_inspection.HOLDS_STILL_OWED_FIELD}`",
                  f"`{story_inspection.HOLDS_DECIDED_BEFORE_FIELD}`",
                  "answered by an entry asking for a repair of its own file",
                  "asking for another part of the fix does not answer it",
                  "this list widens nothing that verification may send the "
                  "story back for",
                  f"`{story_inspection.HOLDS_UNCOMPOSED_FIELD}`"):
        assert words in passage, words
    for other in texts.values():
        assert routed.paragraph_containing(other, HOLDS_PASSAGE) == passage
    parts = sentence_carrying(
        routed.paragraph_containing(texts[name], routed.DEFAULT_OPENING),
        "One part is one file and the kind of fix asked for in it")
    assert "leaves every other part an earlier verdict asked for still owed" \
        in parts
    own = sentence_carrying(
        routed.paragraph_containing(texts[name], routed.REPAIRABLE_PHRASE),
        "Every finding you raise yourself")
    assert "distinct from every slug the run holds" in own


# ==========================================================================
# A run resumed from records written before #704
# ==========================================================================


@pytest.mark.parametrize("past", [0, 1], ids=["at the stage", "past the stage"])
def test_a_fix_not_started_written_without_its_parts_is_owed_whole(
        tmp_path, filings, past):
    """A run stopped before the stage that makes the fix its verdict asked
    for, its record of fixes not started rewritten as the harness wrote it
    before #704, with no parts. Resumed at that stage, the stage starts the
    fix whole and the finding is named as repaired; resumed past it, the fix
    is owed whole and the finding is filed once as never started."""
    target, harness, stopped = every_path.stopped_before_its_first_stage(
        tmp_path, f"older-{past}", verdict(repair=[repair_of(ABOUT_THE_CHANGE)]))
    path = stopped.run_dir / story_inspection.accounting_artifact_file(ARTIFACT, 1)
    record = json.loads(path.read_text(encoding="utf-8"))
    record[story_inspection.NOT_STARTED] = [
        {key: value for key, value in one.items()
         if key != story_inspection.OWED_FIELD}
        for one in record[story_inspection.NOT_STARTED]]
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    run = every_path.resumed_from(target, harness, tmp_path, stopped,
                                  f"older-{past}", past=past)
    if past:
        assert ended(run)[SLUG] == ("to_the_backlog", NOT_STARTED_GROUND)
        assert filed(filings, SLUG) == 1
    else:
        assert ended(run)[SLUG] == ("repaired", "")
        assert filed(filings, SLUG) == 0


def decisions_path(run) -> Path:
    """The first attempt's decisions record of a stopped run, where the
    resume will find it."""
    return run.run_dir / story_inspection.accounting_artifact_file(ARTIFACT, 1)


def rewrite(path: Path, change) -> None:
    """The record at `path` rewritten as `change` returns it."""
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(change(record), indent=2) + "\n",
                    encoding="utf-8")


#: What the resumed entry's verdicts say of a finding the stopped entry left
#: with a file refused: nothing, or — the control — ask for its repair again.
REFUSED_THEN = {
    "says nothing of it": [PASS],
    "asks for its repair": [verdict(repair=[repair_of(ABOUT_THE_CHANGE)]), PASS],
}


@pytest.mark.parametrize("then", sorted(REFUSED_THEN))
def test_a_left_entry_written_with_refused_files_owes_a_repair_in_each(
        tmp_path, filings, then):
    """A run stopped with the finding left, its left entry rewritten as the
    harness wrote it before #704: no parts owed, and the file a bound refused
    under `refused_files`. Resumed, a verdict saying nothing of it leaves it
    owing the repair of that file, so it is filed once, closing with the
    reason it was left, and its brief names that repair as still to be made.
    The control asks for the repair again, which the run starts, and the
    finding is named as repaired."""
    name = f"older-refused-{then}".replace(" ", "-")
    target, harness, stopped = escalated(
        tmp_path, name, [[ABOUT_THE_CHANGE]],
        [failing(decline=[declining(SLUG)])])
    refused = REPAIR_PART["path"]

    def written_before(record: dict) -> dict:
        assert SLUG in {one["slug"] for one in record["declined"]}
        return {**record, "declined": [
            {**{key: value for key, value in one.items()
                if key != story_inspection.OWED_FIELD},
             "refused_files": [refused]} if one["slug"] == SLUG else one
            for one in record["declined"]]}

    rewrite(decisions_path(stopped), written_before)
    run = resumed(target, harness, tmp_path, stopped, per_attempt=[[]],
                  verdicts=REFUSED_THEN[then], name=name)
    if then == "asks for its repair":
        assert ended(run)[SLUG] == ("repaired", "")
        assert filed(filings, SLUG) == 0
        return
    assert ended(run)[SLUG] == ("to_the_backlog", REASON)
    assert filed(filings, SLUG) == 1
    assert names_still_to_be_made(brief_body(run, SLUG), REPAIR_PART)


@pytest.mark.parametrize("noted", ["with their kinds", "without their kinds"])
def test_a_note_naming_no_kind_settles_whatever_is_owed_in_its_file(
        tmp_path, filings, noted):
    """A run stopped before the stage its pass entered at, the pass asking
    for the finding's code and its wording in one file. Resumed past the
    stage that makes the repair, the stage after it starts the wording. With
    its notes of fixes to start as this harness writes them, each entry
    naming the kind of fix it asks for — the control — the repair is still
    owed and the finding is filed once as never started. With them rewritten
    as the harness wrote them before #704, no entry naming a kind, the start
    of the wording settles whatever is owed in its file, as such a start
    always did, and the finding is named as repaired."""
    name = f"older-notes-{noted}".replace(" ", "-")
    target, harness, stopped = every_path.stopped_before_its_first_stage(
        tmp_path, name, every_path.BESIDE_A_WORDING_FIX)
    assert CORRECTION_PART["path"] == REPAIR_PART["path"]
    if noted == "without their kinds":
        state = stopped.state
        findings = story_coordinator.FIX_FINDINGS
        assert any(story_inspection.FIX_KIND in one
                   for note in state["fix_to_start"] for one in note[findings])
        state["fix_to_start"] = [
            {**note, findings: [
                {key: value for key, value in one.items()
                 if key != story_inspection.FIX_KIND}
                for one in note[findings]]}
            for note in state["fix_to_start"]]
        inspected._write(stopped.run_dir / "state.json", state)
    run = every_path.resumed_from(target, harness, tmp_path, stopped, name,
                                  past=1)
    if noted == "without their kinds":
        every_path.accounted_as_repaired(run, filings, SLUG)
    else:
        every_path.accounted_as_never_started(run, filings, SLUG)


@pytest.mark.parametrize("recorded", [True, False],
                         ids=["recorded as fixed", "recorded as nothing"])
def test_a_held_finding_an_older_record_counts_among_the_fixes_is_named_repaired(
        tmp_path, filings, recorded):
    """A run whose verdict asked for the repair of a finding its inspection
    held, which the run made, and which then escalated. Its decisions record
    is rewritten as the harness wrote it before #704, which followed no held
    finding: the slug is in none of its routed lists and is recorded among
    the fixes of the checking stage's own the run made. Resumed, the held
    finding is named as repaired and not filed. The control is the same
    record holding no word of it at all, where the held finding is filed
    once, as the Inspector wrote it."""
    name = "older-held-fixed" if recorded else "older-held-nothing"
    held = BESIDE["slug"]
    target, harness = fresh(tmp_path, name, max_retries=0)
    stopped = drive(target, harness, tmp_path, name=name,
                    per_attempt=[[BESIDE]],
                    verdicts=[verdict(repair=[repair_of(BESIDE)]), failing()])
    assert stopped.code == 2, stopped.messages
    assert stopped.state["status"] == "escalated"
    assert findings_held(stopped) == [held]

    def written_before(record: dict) -> dict:
        assert held in record[story_inspection.HELD_SLUGS]
        assert held in record["acted_on_slugs"]
        older = {key: value for key, value in record.items()
                 if key != story_inspection.HELD_SLUGS}
        for listed in ("routed_slugs", "acted_on_slugs", "remainder_slugs"):
            older[listed] = [one for one in record.get(listed) or ()
                             if one != held]
        for entries in ("declined", story_inspection.NOT_STARTED):
            older[entries] = [one for one in record.get(entries) or ()
                              if one.get("slug") != held]
        own = [one for one in record.get(story_inspection.OWN_ACTED_ON) or ()]
        if recorded:
            own.append({"slug": held, "finding": repair_of(BESIDE)})
        older[story_inspection.OWN_ACTED_ON] = own
        return older

    rewrite(decisions_path(stopped), written_before)
    run = resumed(target, harness, tmp_path, stopped, per_attempt=[[]],
                  verdicts=[PASS], name=name)
    if recorded:
        assert ended(run)[held] == ("repaired", "")
        assert filed(filings, held) == 0
    else:
        assert ended(run)[held][0] == "to_the_backlog"
        assert filed(filings, held) == 1
