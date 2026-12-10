"""A gap a verifier finds in code its own story added is finished in the run,
under a recorded decision, even where no existing source settles the choice.

Since story-219 a run's checking stage may settle a design question the
approved plan left open, but only by naming an existing source that answers
it; a choice nothing written down settles goes to the backlog. That sent the
unfinished edge of a feature the run itself had just written to the backlog
too, to be planned, run and reviewed a second time. Now the verifier may make
such a choice where it is about code the story's own branch added, marking the
decision as resting on that code. The harness does not take its word that the
fix stays there: it commits the tree as a checkpoint before the repair, shows
the stage which lines the story added, compares the repair against the
checkpoint afterwards, keeps a repair that touched only the story's own lines
as a commit of its own, and puts back one that touched older code, sending the
finding to the backlog as before. A decision the next verification rejects is
rolled back the same way. Decisions citing a source, and runs carrying no
decision on the story's own code, are left exactly as they were.

The subjects, in the order the criteria state them:

  * **the verdict schema**, which accepts the mark and every verdict it
    accepted before;
  * **what a line the story added means** — read against the commit the story
    branch was cut from, never the base's tip — and **the comparison** of a
    repair against its checkpoint, both asserted on histories built here;
  * **the refusals before anything is spent**, asserted on the coordinator's
    own refusal and then driven end to end;
  * **the repair that stands** and **the repair that does not**, driven under
    the fake runner against story-219's decided-repair fixture, over a target
    whose base holds older code the story builds beside;
  * **the roll-back of a rejected decision**, after which the verification
    the run is next given — the one a passing verdict returns to, the one
    the correction pass it routes returns to, or the verifier re-running its
    own turn in place — is given a fresh-clone run of the rolled-back tree;
  * **the commits** the coordinator makes partway through, which neither the
    completion nor the escalation recognition takes, one event each, and none
    made twice when the same check or roll-back is asked again;
  * **git refusing** each of those commits, and an undone repair that cannot
    be put back or whose own version cannot be kept;
  * **a fix naming a path no stage wrote**, which is still committed, and
    **git failing a read** the story's lines or a put-back rest on, which is
    taken as a failure and never as an answer;
  * **what people read** — the completion report, the assistant's prompt, both
    verifier prompts and the schemas this harness ships.

Every absence asserted here sits beside a run or a reading where the same
input produced the opposite:

  * the undone repair's "no repair commit, no decision record, the file as the
    checkpoint held it" sits beside the run whose verdict is the same and
    whose repair lands on a line the story added;
  * a line inserted among older lines, put back, sits beside the same line
    inserted beside one the story wrote, which stands;
  * a repair that stands with nothing new to commit, whose event, pass record
    and decision record name no repair commit, sits beside `stood`, where all
    three name the commit holding the repair;
  * a put-back that cannot be made, which stops the run, sits beside the
    undone run whose put-back is made and which completes; and a repair
    version that cannot be kept, said in an event naming its path, sits
    beside the same run keeping it there, whose events never name that path;
  * a roll-back whose commit git refuses, whose reason says its file is back
    as the checkpoint held it and never that the tree would carry the
    rejected change, sits beside the same roll-back whose put-back fails,
    whose reason says the tree would carry it;
  * a read git fails against the cut, whose refusal never says the file
    holds no line the story added, sits beside the same verdict read with git
    answering, accepted, and a file the story never touched, refused saying
    it holds none;
  * a fix whose pass record could not read the story's lines, put back with
    nothing committed or recorded, sits beside `stood`, whose same repair read
    without the failure stands;
  * a put-back git cannot read the checkpoint for, which leaves the file as
    the repair left it, sits beside the same put-back with git answering,
    which restores the checkpoint's version;
  * each refusal before the pass sits beside the same verdict accepted, its
    one difference being the file the decided finding names, the file another
    finding names, or whether the cut point could be established;
  * a marked decision of the verifier's own naming no source, refused with
    the finding sharing its own slug, sits beside the same decision unmarked,
    refused alone with that finding still routed;
  * "a run carrying no such decision makes no commit of its own" sits beside
    the run carrying one, which makes them;
  * a rejected decision citing a source, whose change stays, sits beside the
    same rejection of a decision on the story's own code, which is rolled back;
  * a roll-back whose verdict routes a correction pass, noting no return to a
    verification of its own, sits beside the roll-back whose verdict routes
    none, whose return is noted;
  * "nothing is checked or rolled back twice" sits beside the same call over
    the record as it stood before the first, which does it again;
  * "the mid-run commits are neither a completion nor an escalation" sits
    beside the completion the same recognition takes and an escalation the
    coordinator composes, which its recognizer takes;
  * "a line the base changed after the cut is not the story's" sits beside the
    same reading taken against the base's tip, which counts it;
  * "both prompts read the same" sits beside a copy of one with a sentence
    reworded, which the same reading tells apart.

Nothing here reaches a model: the sibling module's guard on
`agent_runner.run_agent` is installed for every test, and the stages run
through its fake runner. Stage, category and artifact names are derived from
the workflow story-219's module builds, and no commit marker is spelled: each
commit is recognised through `story_coordinator.mid_run_story`. What cannot be
tested is whether a real verifier marks only choices that truly are about the
story's own code; the harness proves where the fix landed, and the reviewer
reads the repair commit for whether the choice was right.
"""
from __future__ import annotations

import difflib
import inspect
import fnmatch
import json
import subprocess
from pathlib import Path

import pytest

import agent_runner
import conftest
import schema_validator
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as accounted
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_inspection_findings_reach_the_story as inspected
import test_the_decisions_a_run_made_are_read_riskiest_first as riskiest
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    DEFAULT_OPENING,
    REPAIRABLE_PHRASE,
    every_shape_accepted_before,
    flowed,
    paragraph_containing,
    sentences,
    shipped_prompt_texts,
    verifier_prompts,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import sentence_carrying
from test_every_story_and_brief_opens_in_plain_english import assist_prompt
from test_execution_history import kind_spellings

STORY_ID = decided.STORY_ID
WRITING, VALIDATING, JUDGING = decided.STAGE_NAMES
CATEGORY = decided.CATEGORY
SLUG = decided.SLUG
PASS = decided.PASS
DECISION = decided.DECISION
LEVELS = decided.LEVELS
repairing = inspected.repairing

#: The file the story changes and the files beside it, as the sibling fixture
#: lays the target out.
CHANGED = inspected.CHANGED_FILE
SIBLING = inspected.SIBLING_FILE
CHANGED_TEST = inspected.CHANGED_TEST
CREATED = inspected.CREATED_FILE

#: The field marking a decision as resting on the story's own code, and the
#: pass record's field carrying the checkpoint and the story's lines — read
#: off the coordinator, which reads both by these names.
MARK = story_coordinator.STORY_CODE_MARK
STORY_CODE = story_coordinator.STORY_CODE

#: The fields a decision resting on the story's own code carries on its
#: record beside the mark: the checkpoint its repair was compared against and
#: the commit holding the repair. They are fields `append_event` takes and both
#: history schemas declare, which a test below holds.
CHECKPOINT = "checkpoint"
REPAIR_COMMIT = "repair_commit"

#: The events this story adds, as the execution-history schema enumerates
#: them. No run-level assertion spells one except through these names.
CHECKPOINTED = "story-code-checkpointed"
REPAIR_COMMITTED = "story-code-repair-committed"
ROLLED_BACK = "story-code-rolled-back"
NEW_KINDS = (CHECKPOINTED, REPAIR_COMMITTED, ROLLED_BACK)

#: The branch the harness resolves as the base in a repository built here,
#: and the branch a story of this module's id is cut onto.
BASE = conftest.BASE_BRANCH_FALLBACK
BRANCH = story_coordinator.story_branch({}, STORY_ID)

# ==========================================================================
# The code the story builds on, and what it adds
# ==========================================================================

#: What the base holds of the changed file before the story branch is cut:
#: the helper the story will extend, and a function the story never touches.
OLDER_TEXT = (
    "def changed():\n"
    "    return 1\n"
    "\n"
    "\n"
    "def older():\n"
    "    first = 1\n"
    "    second = 2\n"
    "    return first + second\n"
)

#: What the story's own writing stage leaves there: the helper's body
#: rewritten over two lines, everything else as the base had it.
STORY_TEXT = OLDER_TEXT.replace("    return 1\n",
                                "    value = 11\n    return value\n")

#: A line the story wrote, a line the base held that the story never touched,
#: the file's first line (which the base held too), and a line a repair adds.
STORY_LINE = "    return value"
OLDER_LINE = "    first = 1"
FIRST_LINE = STORY_TEXT.splitlines()[0]
NEW_LINE = "    # MARKER-INSERTED the edge the story left unfinished"

#: What the base amends the older line to once the story branch has been cut.
BASE_AMENDMENT = "    first = 100"


def added_lines(before: str, after: str) -> tuple[int, ...]:
    """The 1-based numbers of the lines of `after` a line-by-line comparison
    with `before` shows as written or rewritten.

    Computed with difflib rather than through git, so the coordinator's
    reading of what a story added is checked against a second one.
    """
    matcher = difflib.SequenceMatcher(a=before.splitlines(),
                                      b=after.splitlines(), autojunk=False)
    added: list[int] = []
    for tag, _first, _last, start, end in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            added.extend(range(start + 1, end + 1))
    return tuple(added)


def line_number(text: str, line: str) -> int:
    return text.splitlines().index(line) + 1


#: The lines the story added, as the story's text numbers them.
STORY_LINES = added_lines(OLDER_TEXT, STORY_TEXT)
OLDER_LINE_NUMBER = line_number(STORY_TEXT, OLDER_LINE)


def rewritten(line: str, into: str, text: str = STORY_TEXT) -> str:
    assert text.count(f"{line}\n") == 1, line
    return text.replace(f"{line}\n", f"{into}\n")


def deleted(line: str, text: str = STORY_TEXT) -> str:
    assert text.count(f"{line}\n") == 1, line
    return text.replace(f"{line}\n", "")


def inserted_after(line: str, new: str, text: str = STORY_TEXT) -> str:
    assert text.count(f"{line}\n") == 1, line
    return text.replace(f"{line}\n", f"{line}\n{new}\n")


#: The repairs the driven runs make, each to the story's text as the
#: checkpoint holds it. The first pair differs only in which line is
#: rewritten, the second only in where one line is inserted.
ON_A_STORY_LINE = rewritten(STORY_LINE, "    return value + 1")
ON_AN_OLDER_LINE = rewritten(OLDER_LINE, "    first = 10")
BESIDE_A_STORY_LINE = inserted_after(STORY_LINE, NEW_LINE)
AMONG_OLDER_LINES = inserted_after(OLDER_LINE, NEW_LINE)

#: What the writing stage writes into the file beside the change on every
#: repair entry, a file no finding of the fix names — so "the repair commit
#: holds exactly the fix's files" is a claim about a tree holding another
#: change too.
BESIDE_TEXT = "def beside():\n    return 22\n"


# ==========================================================================
# The findings, the decisions and the verdicts
# ==========================================================================

#: A decision resting on the story's own code: story-219's decision with the
#: mark added. Its confidence is not the lowest level, so a record carrying
#: the level the verdict gave is the coordinator recording it as given.
MARKED = {**decided.CHOSEN,
          MARK: "MARKER-MARK the helper's value and its return, which "
                f"{CHANGED} gained on this story's branch"}


def deciding(decision: dict | None = MARKED, *, path: str = CHANGED) -> dict:
    """The routed finding's repair, its location naming the routed slug,
    carrying `decision` — or none, where `decision` is None — and naming
    `path` as the file it changes."""
    finding = decided.deciding(decision)
    if path == finding["path"]:
        return finding
    return {**finding, "path": path, "location": f"{path} ({SLUG})"}


def own_finding(path: str, name: str) -> dict:
    """A repairable finding the verifier raised itself about `path`, tied to
    no routed slug, carrying no decision."""
    return {
        "path": path,
        "location": f"{path} - MARKER-WHERE-{name}",
        "finding": f"MARKER-FINDING-{name} the helper misses a case",
        "correction": f"MARKER-FIX-{name} handle the case",
        "category": CATEGORY,
    }


#: A finding of the verifier's own about the test beside the change, outside
#: every decided fix; and the same finding about the changed file itself.
ON_THE_TEST = own_finding(CHANGED_TEST, "on-the-test")
ON_THE_CHANGE = own_finding(CHANGED, "on-the-change")


def standing_verdict(decision: dict | None = MARKED, *,
                     path: str = CHANGED, beside: dict = ON_THE_TEST) -> dict:
    """The verdict most runs below share: the decided repair and a finding of
    the verifier's own outside its fix. Calls differing in one argument
    differ in nothing else."""
    return repairing(deciding(decision, path=path), beside)


def test_the_findings_are_what_the_cases_rest_on():
    """The decided repair names the routed slug and the changed file; the
    verifier's own findings name no routed slug; every one is in the category
    the fixture routes to the writing stage; and the marked decision is
    story-219's decision with the mark added and nothing else."""
    assert decided.ROUTES[CATEGORY]["stage"] == WRITING
    for finding in (deciding(), ON_THE_TEST, ON_THE_CHANGE):
        assert finding["category"] == CATEGORY
    assert story_inspection.names_a_slug(deciding()["location"], (SLUG,))
    assert story_inspection.names_a_slug(deciding(path=SIBLING)["location"],
                                         (SLUG,))
    for finding in (ON_THE_TEST, ON_THE_CHANGE):
        assert not story_inspection.names_a_slug(finding["location"], (SLUG,))
    assert {key: value for key, value in MARKED.items() if key != MARK} == \
        decided.CHOSEN
    assert MARKED[decided.CONFIDENCE] != LEVELS[0]


# ==========================================================================
# The verdict schema
# ==========================================================================


MARK_SHAPE = decided.DECISION_SHAPE["properties"][MARK]


def test_a_decision_may_carry_the_mark_and_nothing_accepted_before_is_refused():
    """Optional on the decision; a verdict carrying it as words validates,
    and one carrying it in the wrong shape is refused as malformed, beside the
    same verdict carrying it as words. Every verdict shape accepted before is
    accepted still."""
    assert MARK not in decided.DECISION_SHAPE["required"]
    assert schema_validator.validate(standing_verdict(),
                                     decided.VERDICT_SCHEMA) == []
    wrong = standing_verdict({**MARKED, MARK: ["not", "words"]})
    assert schema_validator.validate(wrong, decided.VERDICT_SCHEMA)
    for verdict in every_shape_accepted_before():
        assert schema_validator.validate(verdict, decided.VERDICT_SCHEMA) == []


# ==========================================================================
# What a line the story added means, on histories built here
# ==========================================================================


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return inspected._git(root, *args)


def head(root: Path, revision: str = "HEAD") -> str:
    return git(root, "rev-parse", revision).stdout.strip()


def cut_history(root: Path, files: dict[str, str]) -> str:
    """A repository whose base holds `files`, with the story branch cut from
    it and checked out. Answers the commit the branch was cut from."""
    root.mkdir(parents=True)
    for relative, text in files.items():
        write(root, relative, text)
    conftest.init_repository(root, "the base the story branch is cut from")
    git(root, "checkout", "-q", "-b", BRANCH)
    return head(root)


def test_a_line_the_base_changed_after_the_cut_is_never_the_storys(tmp_path):
    """The story changes its helper and commits; the base then rewrites the
    older line on the base alone. The cut point is the commit the branch left,
    not the base's tip, and against it the story's lines are exactly the ones
    it wrote. The control is the reading the cut replaces — the same file read
    against the base's tip — which counts the base's line as the story's."""
    root = tmp_path / "moved-base"
    left_from = cut_history(root, {CHANGED: OLDER_TEXT})
    write(root, CHANGED, STORY_TEXT)
    conftest.commit_setup(root, "the story's own change")
    git(root, "checkout", "-q", BASE)
    write(root, CHANGED, rewritten(OLDER_LINE, BASE_AMENDMENT, OLDER_TEXT))
    conftest.commit_setup(root, "the base moves on after the cut")
    git(root, "checkout", "-q", BRANCH)

    cut = story_coordinator.story_cut_point(root, BASE, BRANCH)
    assert cut.commit == left_from
    assert cut.reason == ""
    assert cut.commit != head(root, BASE)
    read = story_coordinator.story_lines(root, cut.commit, CHANGED)
    assert read.exists and not read.whole
    assert sorted(read.lines) == list(STORY_LINES)
    assert not read.is_storys(OLDER_LINE_NUMBER)

    against_the_tip = story_coordinator.story_lines(root, head(root, BASE),
                                                    CHANGED)
    assert against_the_tip.is_storys(OLDER_LINE_NUMBER)


def test_a_file_absent_at_the_cut_is_the_storys_throughout(tmp_path):
    """Every line of a file the story created is the story's; a file the base
    held, read the same way, is not."""
    root = tmp_path / "created"
    cut = cut_history(root, {CHANGED: OLDER_TEXT})
    write(root, CREATED, STORY_TEXT)
    write(root, CHANGED, STORY_TEXT)
    created = story_coordinator.story_lines(root, cut, CREATED)
    assert created.exists and created.whole
    assert all(created.is_storys(line)
               for line in range(1, len(STORY_TEXT.splitlines()) + 1))
    held = story_coordinator.story_lines(root, cut, CHANGED)
    assert not held.whole
    assert not held.is_storys(OLDER_LINE_NUMBER)


def test_a_cut_point_that_cannot_be_established_says_why(tmp_path):
    """A base that does not resolve, and a branch sharing no history with the
    base, each answer no commit and a reason naming what was missing. The
    control is the same repository asked about the branch cut from its base."""
    root = tmp_path / "no-cut"
    left_from = cut_history(root, {CHANGED: OLDER_TEXT})
    assert story_coordinator.story_cut_point(root, BASE, BRANCH).commit == \
        left_from

    unresolved = story_coordinator.story_cut_point(root, "no-such-base", BRANCH)
    assert unresolved.commit == ""
    assert "no-such-base" in unresolved.reason

    unrelated = "a-history-of-its-own"
    git(root, "checkout", "-q", "--orphan", unrelated)
    conftest.commit_setup(root, "a root commit of its own")
    disjoint = story_coordinator.story_cut_point(root, BASE, unrelated)
    assert disjoint.commit == ""
    assert disjoint.reason.strip()


# ==========================================================================
# The comparison of a repair against its checkpoint, on histories built here
# ==========================================================================


def checkpointed(root: Path, repaired: str, *,
                 created: str | None = None) -> tuple[str, dict]:
    """A history whose base holds the older code, a story branch carrying the
    story's change committed as the checkpoint, and `repaired` written over
    the changed file in the working tree — the state the check reads. With
    `created`, the story also created that file, and the repair writes
    `repaired` there too. Answers the checkpoint and, per file, what the story
    added as the checkpoint holds it."""
    cut_history(root, {CHANGED: OLDER_TEXT})
    write(root, CHANGED, STORY_TEXT)
    paths = [CHANGED]
    if created is not None:
        write(root, created, STORY_TEXT)
        paths.append(created)
    conftest.commit_setup(root, "the story's work so far")
    checkpoint = head(root)
    cut = story_coordinator.story_cut_point(root, BASE, BRANCH).commit
    story = {path: story_coordinator.story_lines(root, cut, path,
                                                 revision=checkpoint)
             for path in paths}
    for path in paths:
        write(root, path, repaired)
    return checkpoint, story


#: Each repair the comparison is asked about, and the older line it touches —
#: None for one that stands. Each repair touching older code sits beside the
#: same kind of edit landing on or beside a line the story wrote.
COMPARED = {
    "a line the story wrote, rewritten": (ON_A_STORY_LINE, None),
    "a line the story wrote, deleted": (deleted(STORY_LINE), None),
    "a line inserted beside one the story wrote": (BESIDE_A_STORY_LINE, None),
    "an older line, rewritten": (ON_AN_OLDER_LINE, OLDER_LINE),
    "an older line, deleted": (deleted(OLDER_LINE), OLDER_LINE),
    "a line inserted between two older lines": (AMONG_OLDER_LINES, OLDER_LINE),
    "a line inserted above an older first line": (f"{NEW_LINE}\n{STORY_TEXT}",
                                                   FIRST_LINE),
}


@pytest.mark.parametrize("case", sorted(COMPARED))
def test_the_repair_is_compared_against_the_checkpoint(case, tmp_path):
    """A repair stands where every line it rewrote or deleted is one the story
    added and every line it inserted sits directly beside one; otherwise the
    check names the file and the older line it touched."""
    repaired, older = COMPARED[case]
    root = tmp_path / "compared"
    checkpoint, story = checkpointed(root, repaired)
    touched = story_coordinator.older_line_touched(root, checkpoint, CHANGED,
                                                   story[CHANGED])
    if older is None:
        assert touched == ""
        return
    assert CHANGED in touched
    assert f"line {line_number(STORY_TEXT, older)}" in touched


def test_a_repair_in_a_file_absent_at_the_cut_stands_wherever_it_lands(tmp_path):
    """The same edit — an older-looking first line rewritten — made to a file
    the story created and to a file the base held: the first stands, because
    every line of it is the story's, and the second names the line."""
    root = tmp_path / "created-and-held"
    repaired = rewritten(FIRST_LINE, "def changed_again():")
    checkpoint, story = checkpointed(root, repaired, created=CREATED)
    assert story[CREATED].whole
    assert story_coordinator.older_line_touched(
        root, checkpoint, CREATED, story[CREATED]) == ""
    touched = story_coordinator.older_line_touched(root, checkpoint, CHANGED,
                                                   story[CHANGED])
    assert CHANGED in touched
    assert f"line {line_number(STORY_TEXT, FIRST_LINE)}" in touched


# ==========================================================================
# The refusals before anything is spent, as the coordinator decides them
# ==========================================================================


#: What a file holds of the story's work, as the verdict-time refusal is told
#: it: lines the story added, or none.
TOUCHED = story_coordinator.StoryLines(exists=True, whole=False,
                                       lines=frozenset(STORY_LINES))
UNTOUCHED = story_coordinator.StoryLines(exists=True, whole=False)

#: A cut point the refusal is told was established. Never resolved: the
#: refusal reads whether one was established, and the lines it is handed.
ESTABLISHED = "a commit the story branch was cut from"
NO_CUT = "MARKER-NO-CUT the base and the branch share no history here"


def story_code(findings, *, untouched=(), cut: str = ESTABLISHED,
               reason: str = "") -> story_coordinator.StoryCode:
    """What the coordinator established about the story's own code for one
    verdict: every file holds lines the story added unless named in
    `untouched`."""
    return story_coordinator.StoryCode(
        cut=cut, reason=reason,
        lines=lambda path: UNTOUCHED if path in untouched else TOUCHED,
        findings=tuple(findings))


def checked(findings, code) -> story_coordinator.ScopeExtensionCheck:
    """The refusal asked over findings no extension bound refused, through
    the fixture's own table — the shape the coordinator hands it."""
    return story_coordinator.decision_check(
        story_coordinator.ScopeExtensionCheck(accepted=list(findings),
                                              refused=[]),
        decided.ROUTES, (SLUG,), story_code=code)


#: The decided repair and the second file of the same fix, which names the
#: same routed slug and the test beside the change; and a repair of the
#: verifier's own outside the fix, naming the file beside the change, which
#: no file of the fix is.
FIX = (deciding(), decided.SIBLING_HALF)
OUTSIDE = decided.UNRELATED


def grounds():
    """Each verdict-time ground, as the findings it is asked over and what
    the coordinator established — and, beside it, the same findings with the
    one difference that ground turns on taken away."""
    plain = [*FIX, OUTSIDE]
    naming = [*FIX, ON_THE_CHANGE]
    return {
        "the cut point cannot be established": (
            (plain, story_code(plain, cut="", reason=NO_CUT), NO_CUT),
            (plain, story_code(plain))),
        "nothing was established": (
            (plain, None, None),
            (plain, story_code(plain))),
        "a file of the fix holds no line the story added": (
            (plain, story_code(plain, untouched={CHANGED}), CHANGED),
            (plain, story_code(plain))),
        "another finding names a file of the fix": (
            (naming, story_code(naming), ON_THE_CHANGE["location"]),
            (plain, story_code(plain))),
    }


@pytest.mark.parametrize("ground", sorted(grounds()))
def test_a_marked_decision_is_refused_with_every_finding_of_its_fix(ground):
    """The decided finding and the second file of its fix are refused, each
    against the decided finding and naming the ground; the finding outside the
    fix is accepted. The control is the same findings with the ground taken
    away, all of them accepted."""
    (findings, code, named), (kept, kept_code) = grounds()[ground]
    refusing = checked(findings, code)
    assert [one.finding for one in refusing.refused] == list(FIX)
    assert refusing.accepted == [findings[-1]]
    for refused in refusing.refused:
        assert isinstance(refused, story_coordinator.RefusedDecision)
        assert refused.decided is FIX[0]
        assert refused.stage == WRITING
        assert refused.ground.strip()
        if named is not None:
            assert named in refused.ground
            assert named in story_coordinator.refusal_reason(refused)

    accepting = checked(kept, kept_code)
    assert accepting.accepted == list(kept)
    assert accepting.refused == []


def test_each_refusal_says_which_ground_it_was():
    """No two grounds give the same reason, each in the one wording the
    refusal composes."""
    reasons = set()
    for (findings, code, _named), _control in grounds().values():
        refused = checked(findings, code).refused[0]
        reasons.add(story_coordinator.refusal_reason(refused))
    assert len(reasons) == len(grounds())


def test_a_marked_decision_naming_no_source_is_refused_as_any_sourceless_one():
    """The sourceless refusal stays true of every decision: a marked decision
    whose source records no words is refused on that ground, in the words the
    same decision without the mark is refused in. The control is the marked
    decision with its source, accepted."""
    sourceless = {key: value for key, value in MARKED.items()
                  if key != decided.SOURCE}
    unmarked = {key: value for key, value in sourceless.items() if key != MARK}
    marked_findings = [deciding(sourceless), decided.SIBLING_HALF, OUTSIDE]
    unmarked_findings = [deciding(unmarked), decided.SIBLING_HALF, OUTSIDE]
    marked = checked(marked_findings, story_code(marked_findings))
    plain = checked(unmarked_findings, None)
    assert [one.finding for one in marked.refused] == marked_findings[:2]
    for refused in marked.refused:
        assert refused.ground == ""
    assert [story_coordinator.refusal_reason(one) for one in marked.refused] \
        == [story_coordinator.refusal_reason(one) for one in plain.refused]

    sourced = [deciding(), decided.SIBLING_HALF, OUTSIDE]
    assert checked(sourced, story_code(sourced)).refused == []


#: The slug a fix of the verifier's own carries in its classification, shared
#: by every file of that fix, and named by no routed finding.
OWN_SLUG = "own-edge-the-story-left-unfinished"


def own_slugged(path: str, name: str, decision: dict | None = None) -> dict:
    """A repairable finding the verifier raised itself about `path`, carrying
    `OWN_SLUG` as its classification's slug and in its location, and
    carrying `decision` — or none, where `decision` is None."""
    finding = {**own_finding(path, name),
               "location": f"{path} ({OWN_SLUG}) - MARKER-WHERE-{name}",
               story_inspection.CLASSIFICATION: {"slug": OWN_SLUG}}
    if decision is not None:
        finding[DECISION] = dict(decision)
    return finding


def test_a_marked_sourceless_decision_of_the_verifiers_own_takes_its_fix_with_it():
    """A decision of the verifier's own carrying the mark and naming no source
    is refused with the finding in another file sharing its own slug — each
    a refusal against the decided finding, so the run writes one
    decision-refused event for each — while the finding outside that fix
    still routes. The control is the same findings with the mark taken off
    the decision, which is refused alone, as an unmarked decision of the
    verifier's own always was, its sibling accepted; and the marked decision
    with its source, which refuses nothing."""
    assert not story_inspection.entry_names_key(OUTSIDE, OWN_SLUG)
    for one in (own_slugged(CHANGED, "decided"),
                own_slugged(CHANGED_TEST, "sibling")):
        assert story_inspection.entry_names_key(one, OWN_SLUG)
        assert story_inspection.own_finding_key(one, (SLUG,)) == OWN_SLUG
        assert not story_inspection.names_a_slug(one["location"], (SLUG,))

    sourceless = {key: value for key, value in MARKED.items()
                  if key != decided.SOURCE}
    unmarked = {key: value for key, value in sourceless.items() if key != MARK}

    marked_findings = [own_slugged(CHANGED, "decided", sourceless),
                       own_slugged(CHANGED_TEST, "sibling"), OUTSIDE]
    marked = checked(marked_findings, story_code(marked_findings))
    assert [one.finding for one in marked.refused] == marked_findings[:2]
    assert marked.accepted == [OUTSIDE]
    for refused in marked.refused:
        assert isinstance(refused, story_coordinator.RefusedDecision)
        assert refused.decided is marked_findings[0]
        assert refused.ground == ""
        assert refused.finding["location"] in \
            story_coordinator.refusal_reason(refused)

    unmarked_findings = [own_slugged(CHANGED, "decided", unmarked),
                         own_slugged(CHANGED_TEST, "sibling"), OUTSIDE]
    plain = checked(unmarked_findings, story_code(unmarked_findings))
    assert [one.finding for one in plain.refused] == unmarked_findings[:1]
    assert plain.accepted == unmarked_findings[1:]

    sourced = [own_slugged(CHANGED, "decided", MARKED),
               own_slugged(CHANGED_TEST, "sibling"), OUTSIDE]
    assert checked(sourced, story_code(sourced)).refused == []


def test_a_decision_without_the_mark_is_decided_exactly_as_before():
    """A decision citing a source is accepted whatever was established about
    the story's own code — nothing at all, or a cut point that could not be
    established — and the answer is the one the refusal gives without being
    told anything about it. The marked decision over the same findings is the
    control: refused where nothing was established."""
    findings = [deciding(decided.CHOSEN), decided.SIBLING_HALF, OUTSIDE]
    unaware = story_coordinator.decision_check(
        story_coordinator.ScopeExtensionCheck(accepted=list(findings),
                                              refused=[]),
        decided.ROUTES, (SLUG,))
    assert unaware.accepted == findings
    for code in (None, story_code(findings, cut="", reason=NO_CUT)):
        told = checked(findings, code)
        assert told.accepted == unaware.accepted
        assert told.refused == unaware.refused

    marked = [deciding(), decided.SIBLING_HALF, OUTSIDE]
    assert checked(marked, None).refused


# ==========================================================================
# Driving a run over older code the story builds beside
# ==========================================================================


#: The subject of the commit putting the older code on the base, so a
#: history read off the run tree can tell it from the story's own commits.
OLDER_CODE_SUBJECT = "the older code the story builds beside"


class StoryRunner(inspected.Runner):
    """The sibling's fake runner, writing the story's own change on the
    writing stage's first entry and, on each entry after it, the next repair
    `repairs` holds — or putting the file back as the entry found it where
    none is left. On every repair entry it also writes the file beside the
    change, and records both. It records the branch tip at every entry of the
    writing stage, and `on_first_entry` is called with the invoked tree on the
    first, after the story branch has been cut."""

    def __init__(self, target_root: Path, journal: Path, verdicts, *,
                 repairs=(), on_first_entry=None):
        super().__init__(target_root, journal, list(verdicts))
        self.repairs = list(repairs)
        self.on_first_entry = on_first_entry
        self.heads: list[str] = []

    def __call__(self, prompt, *, stage, cwd=None, **declared):
        tree = Path(cwd) if cwd else self.target_root
        if stage != WRITING:
            return super().__call__(prompt, stage=stage, cwd=cwd, **declared)
        self.heads.append(head(tree))
        found = (tree / CHANGED).read_text(encoding="utf-8")
        result = super().__call__(prompt, stage=stage, cwd=cwd, **declared)
        first = len(self.heads) == 1
        if first:
            text = STORY_TEXT
            if self.on_first_entry is not None:
                self.on_first_entry(self.target_root)
        else:
            text = self.repairs.pop(0) if self.repairs else found
        (tree / CHANGED).write_text(text, encoding="utf-8")
        if not first:
            (tree / SIBLING).write_text(BESIDE_TEXT, encoding="utf-8")
            inspected._write(self.run_dir / conftest.CHANGED_FILES,
                             {"modified": [CHANGED, SIBLING], "created": [],
                              "deleted": []})
        return result


def materialize_checking(root: Path, *, self_routes: int = 0) -> Path:
    """story-219's decided-repair workflow with a clean-clone check declared
    on the judging stage, written where a run finds it with the templates that
    render the repair pass record. `self_routes`, where given, is the
    self-route budget the judging stage declares."""
    workflow = decided.deciding_workflow()
    for stage in workflow["stages"]:
        if stage.get("inspection"):
            stage["clean_clone"] = {"result": conftest.CLEAN_CLONE_RESULT}
            if self_routes:
                stage["max_self_routes"] = self_routes
    built = inspected.materialize(workflow, root, rules=decided.RULES)
    for stage in workflow["stages"]:
        (built / "prompts" / stage["prompt"]).write_text(
            decided.PROMPTS[stage["name"]], encoding="utf-8")
    return built


def drive(tmp_path: Path, name: str, verdicts, *, repairs=(),
          findings=None, on_first_entry=None,
          materialize=decided.materialize, runner_class=None,
          module=story_coordinator) -> inspected.Run:
    """One run of story-219's decided-repair fixture over a target whose base
    holds the older code. The inspection routes the one finding unless the
    caller says otherwise; the runner is `StoryRunner` and the coordinator the
    working tree's unless the caller names others."""
    target = inspected.build_target(tmp_path / f"{name}-target",
                                    workflow=decided.WORKFLOW_NAME)
    write(target, CHANGED, OLDER_TEXT)
    conftest.commit_setup(target, OLDER_CODE_SUBJECT)
    harness = materialize(tmp_path / f"{name}-harness")
    journal = tmp_path / f"{name}.txt"
    inspector = inspected.Inspector(
        target, journal,
        findings=[decided.ROUTED_FINDING] if findings is None else list(findings))
    agent_runner.run_agent = inspector
    runner = (runner_class or StoryRunner)(
        target, journal, verdicts, repairs=repairs, on_first_entry=on_first_entry)
    code = module.run_story(STORY_ID, harness, target, runner,
                            sleep=lambda _seconds: None)
    return inspected.Run(code, target, journal, inspector, runner)


def events(run, kind: str) -> list[dict]:
    return inspected.events_of_kind(run, kind)


def mid_run_commits(run) -> list[tuple[str, str]]:
    """Each commit the coordinator made partway through the run, oldest
    first, as its sha and subject — recognised by the coordinator's own
    recognizer, never by a marker spelled here."""
    log = git(run.tree, "log", "--reverse", "--format=%H %s").stdout
    pairs = [line.split(" ", 1) for line in log.splitlines() if " " in line]
    return [(sha, subject) for sha, subject in pairs
            if story_coordinator.mid_run_story(subject) == STORY_ID]


def files_in(run, commit: str) -> list[str]:
    return git(run.tree, "show", "--name-only", "--format=", commit).stdout.split()


def text_at(run, commit: str, path: str = CHANGED) -> str:
    return git(run.tree, "show", f"{commit}:{path}").stdout


def in_tree(run, path: str = CHANGED) -> str:
    return (run.tree / path).read_text(encoding="utf-8")


def the_fix(run) -> dict:
    """The one decided fix the run's repair pass record carries."""
    (fix,) = decided.pass_record(run)[STORY_CODE]["fixes"]
    return fix


def record_shown(prompt: str) -> dict:
    """The repair pass record a stage was shown, read off the prompt it was
    given: the templates render it verbatim after its label, and it is read
    up to where the record ends."""
    rendered = prompt.rsplit(f"{decided.REPAIR_FIELD}:\n", 1)[1]
    record, _end = json.JSONDecoder().raw_decode(rendered.lstrip())
    return record


def completion_commit(run) -> str:
    """The one commit that finished the run, as the recognition the
    finished-branch pre-flight uses finds it, resolved to its full sha."""
    (line,) = story_coordinator.completion_commits(run.tree, "HEAD", STORY_ID)
    return head(run.tree, line.split(" ", 1)[0])


# ==========================================================================
# The repair that stands
# ==========================================================================


@pytest.fixture
def stood(tmp_path):
    """The central run: the decided repair resting on the story's own code
    beside a finding of the verifier's own, the repair landing on a line the
    story wrote, then a clean verdict."""
    run = drive(tmp_path, "stood", [standing_verdict(), PASS],
                repairs=[ON_A_STORY_LINE])
    assert run.code == 0
    assert run.state["status"] == "completed"
    assert run.state["repair_pass_count"] == 1
    return run


def test_the_checkpoint_is_committed_before_the_pass_and_named_in_its_record(
        stood):
    """The branch holds a commit of the tree as it stood when the pass was
    routed, before any stage of it was entered — the tip the writing stage
    found on its repair entry — carrying the story's change. The pass record
    names it and the cut point, and gives the changed file's lines the story
    added as that commit holds them. One event says so, before the pass is
    routed."""
    run = stood
    (checkpoint, _), (repair, _) = mid_run_commits(run)
    assert run.runner.heads[1] == checkpoint
    assert run.runner.heads[0] != checkpoint
    assert text_at(run, checkpoint) == STORY_TEXT

    story = decided.pass_record(run)[STORY_CODE]
    assert story[CHECKPOINT] == checkpoint
    left_from = git(run.tree, "log", "-1", "--format=%H",
                    f"--grep={OLDER_CODE_SUBJECT}").stdout.strip()
    assert story["cut"] == left_from
    fix = the_fix(run)
    assert fix["finding"] == deciding()["location"]
    assert list(fix["files"]) == [CHANGED]
    assert fix["files"][CHANGED]["lines"] == list(STORY_LINES)

    (event,) = events(run, CHECKPOINTED)
    (routed,) = events(run, decided.ROUTED)
    assert event[CHECKPOINT] == checkpoint
    assert event["finding"] == deciding()["location"]
    assert event["sequence"] < routed["sequence"]


def test_the_stage_making_the_fix_is_told_to_keep_to_the_storys_lines(stood):
    """The writing stage's repair entry was shown the record before the
    check: the checkpoint, the lines the story added per file, and the
    statement carrying the sentence a pass with such a decision adds. The
    statement is the coordinator's own for such a pass, and keeps every
    sentence of the statement a pass carrying only a decision citing a source
    is given."""
    run = stood
    shown = record_shown(run.runner.prompts[WRITING][1])
    (checkpoint, _), _ = mid_run_commits(run)
    assert shown[STORY_CODE][CHECKPOINT] == checkpoint
    (fix,) = shown[STORY_CODE]["fixes"]
    assert fix["files"][CHANGED]["lines"] == list(STORY_LINES)
    assert set(fix) < set(the_fix(run)), "shown before the check wrote to it"

    checked_clone = shown[story_coordinator.CLEAN_CLONE_CHECKED]
    told = story_coordinator.repair_pass_statement(
        WRITING, clean_clone_checked=checked_clone, decided=True,
        story_code=True)
    assert shown["statement"] == told
    citing = story_coordinator.repair_pass_statement(
        WRITING, clean_clone_checked=checked_clone, decided=True)
    assert set(sentences(citing)) < set(sentences(told))


def test_a_repair_that_stands_is_a_commit_of_its_own_holding_the_fixs_files(
        stood):
    """The repair is committed on top of the checkpoint holding the changed
    file alone, as the repair left it, while the file beside it — changed in
    the same entry and named by no finding of the fix — waits for the
    completion commit. The run's tree ends holding the repair."""
    run = stood
    (checkpoint, _), (repair, _) = mid_run_commits(run)
    assert head(run.tree, f"{repair}~1") == checkpoint
    assert files_in(run, repair) == [CHANGED]
    assert text_at(run, repair) == ON_A_STORY_LINE
    assert text_at(run, repair, SIBLING) != BESIDE_TEXT
    assert text_at(run, completion_commit(run), SIBLING) == BESIDE_TEXT
    assert in_tree(run) == ON_A_STORY_LINE

    (event,) = events(run, REPAIR_COMMITTED)
    assert event[CHECKPOINT] == checkpoint
    assert event[REPAIR_COMMIT] == repair
    assert the_fix(run)[REPAIR_COMMIT] == repair


def test_its_decision_is_recorded_once_after_the_repair_is_committed(stood):
    """Not where the pass is routed: once, after the repair was committed,
    carrying the decision's own words, its confidence as the verdict gave it,
    the mark, and the checkpoint and repair commits — and the decision log
    holds exactly that record. The finding is acted on, and the report names
    it among the findings repaired within the run."""
    run = stood
    (checkpoint, _), (repair, _) = mid_run_commits(run)
    (routed,) = events(run, decided.ROUTED)
    (committed,) = events(run, REPAIR_COMMITTED)
    (recorded,) = events(run, decided.DECISION_RECORDED)
    assert routed["sequence"] < committed["sequence"] < recorded["sequence"]
    assert recorded["stage"] == JUDGING
    assert recorded["finding"] == deciding()["location"]
    for field, value in MARKED.items():
        assert recorded[field] == value, field
    assert recorded[CHECKPOINT] == checkpoint
    assert recorded[REPAIR_COMMIT] == repair

    (record,) = decided.decision_records(run)
    assert record == decided.projected(recorded)
    assert record[decided.CONFIDENCE] == MARKED[decided.CONFIDENCE]
    assert record[MARK] == MARKED[MARK]

    assert inspected.accounting(run)["acted_on_slugs"] == [SLUG]
    report = accounted.report_of(run)
    assert SLUG in accounted.named_in(report, "repaired")


def test_a_repair_that_stands_with_nothing_new_to_commit_names_no_repair_commit(
        tmp_path, stood):
    """The writing stage's repair entry leaves the fix's file as the
    checkpoint holds it, so the repair stands with nothing in its files to
    commit. No commit is made after the checkpoint, and the event, the pass
    record and the decision record agree that there is no repair commit: the
    event carries none and says no commit was needed, rather than naming the
    branch tip — the checkpoint — as one. `stood`, the same verdict whose
    repair changes a line the story wrote, is the control: there each of the
    three names the commit holding the repair."""
    run = drive(tmp_path, "nothing-new", [standing_verdict(), PASS])
    assert run.code == 0
    assert run.state["status"] == "completed"
    ((checkpoint, _),) = mid_run_commits(run)
    assert in_tree(run) == text_at(run, checkpoint) == STORY_TEXT

    fix = the_fix(run)
    assert fix["outcome"] == the_fix(stood)["outcome"]
    assert not fix.get(REPAIR_COMMIT)
    (event,) = events(run, REPAIR_COMMITTED)
    assert REPAIR_COMMIT not in event
    assert event[CHECKPOINT] == checkpoint
    assert "no commit" in event["message"]
    (recorded,) = events(run, decided.DECISION_RECORDED)
    assert REPAIR_COMMIT not in recorded
    assert recorded[CHECKPOINT] == checkpoint
    (record,) = decided.decision_records(run)
    assert REPAIR_COMMIT not in record
    assert record[MARK] == MARKED[MARK]

    (_, (repair, _)) = mid_run_commits(stood)
    (stood_event,) = events(stood, REPAIR_COMMITTED)
    assert stood_event[REPAIR_COMMIT] == repair
    assert repair in stood_event["message"]
    assert "no commit" not in stood_event["message"]
    assert the_fix(stood)[REPAIR_COMMIT] == repair
    (stood_record,) = decided.decision_records(stood)
    assert stood_record[REPAIR_COMMIT] == repair


# ==========================================================================
# The repair that does not stand — beside the one that does
# ==========================================================================


@pytest.fixture
def undone(tmp_path):
    """The same verdicts as `stood`, the repair landing on an older line."""
    run = drive(tmp_path, "undone", [standing_verdict(), PASS],
                repairs=[ON_AN_OLDER_LINE])
    assert run.code == 0
    assert run.state["status"] == "completed"
    return run


def kept_versions(run) -> list[Path]:
    """Every repair version the run directory keeps of the changed file."""
    return [path for path in
            (run.run_dir / story_coordinator.STORY_CODE_UNDONE_DIR).rglob(
                Path(CHANGED).name) if path.is_file()]


def test_a_repair_touching_an_older_line_is_put_back_and_its_decision_refused(
        undone, stood):
    """The changed file is back as the checkpoint held it, the repair's own
    version is kept in the run directory, no repair commit is made and nothing
    reaches the decision log; the decision is refused, naming the file and the
    older line, and the run goes on to complete. `stood`, whose verdict is the
    same and whose repair lands on a line the story wrote, is the control for
    every one of those absences, read by the same readers."""
    run = undone
    ((checkpoint, _),) = mid_run_commits(run)
    assert text_at(run, checkpoint) == STORY_TEXT
    assert in_tree(run) == STORY_TEXT
    assert text_at(run, completion_commit(run)) == STORY_TEXT
    assert [path.read_text(encoding="utf-8") for path in kept_versions(run)] \
        == [ON_AN_OLDER_LINE]

    assert events(run, REPAIR_COMMITTED) == []
    assert events(run, decided.DECISION_RECORDED) == []
    assert decided.decision_records(run) == []
    (refusal,) = events(run, decided.DECISION_REFUSED)
    assert CHANGED in refusal["message"]
    assert f"line {OLDER_LINE_NUMBER}" in refusal["message"]
    assert decided.CHOSEN["question"] in refusal["message"]

    assert len(mid_run_commits(stood)) == 2
    assert in_tree(stood) == ON_A_STORY_LINE
    assert len(events(stood, decided.DECISION_RECORDED)) == 1
    assert len(decided.decision_records(stood)) == 1
    assert events(stood, decided.DECISION_REFUSED) == []


def test_the_finding_of_an_undone_repair_is_left_and_never_reported_repaired(
        filings, undone, stood):
    """The accounting moves the routed finding from acted on to left, with
    the refusal as its ground; it is filed at completion and the report sends
    it to the backlog rather than naming it repaired — where `stood` names it
    repaired and files nothing for it. The filing is recorded across both
    runs, which is why it is asked for first."""
    run = undone
    (refusal,) = events(run, decided.DECISION_REFUSED)
    recorded = inspected.accounting(run)
    assert recorded["acted_on_slugs"] == []
    assert recorded["remainder_slugs"] == [SLUG]
    entry = decided.declined_entry(recorded, SLUG)
    assert entry["reason_given"] is True
    assert entry["reason"] == refusal["message"]
    assert inspected.filings_of(filings, decided.ROUTED_FINDING) == 1
    report = accounted.report_of(run)
    assert SLUG in accounted.named_in(report, "backlog")
    assert SLUG not in accounted.named_in(report, "repaired")

    assert SLUG in accounted.named_in(accounted.report_of(stood), "repaired")
    assert inspected.accounting(stood)["remainder_slugs"] == []


def test_the_verification_the_pass_returns_to_is_shown_why_it_was_undone(
        undone, stood):
    """The returning verification's prompt carries the pass record as the
    check left it: the fix's outcome and the reason, naming the file and the
    older line. `stood`'s returning verification was shown a different
    outcome, carrying the repair commit."""
    shown = record_shown(undone.prompt(JUDGING))
    (fix,) = shown[STORY_CODE]["fixes"]
    assert fix == the_fix(undone)
    assert CHANGED in fix["reason"]
    assert f"line {OLDER_LINE_NUMBER}" in fix["reason"]
    assert REPAIR_COMMIT not in fix or not fix[REPAIR_COMMIT]

    (stood_fix,) = record_shown(stood.prompt(JUDGING))[STORY_CODE]["fixes"]
    assert stood_fix["outcome"] != fix["outcome"]
    assert stood_fix[REPAIR_COMMIT]


def test_a_line_inserted_among_older_lines_is_put_back_and_one_beside_the_storys_stands(
        tmp_path):
    """Two runs whose repairs insert the same line, one directly beside a
    line the story wrote and one between two older lines: the first is
    committed and recorded, the second put back and refused, naming the older
    line it was slipped beside."""
    beside = drive(tmp_path, "beside", [standing_verdict(), PASS],
                   repairs=[BESIDE_A_STORY_LINE])
    among = drive(tmp_path, "among", [standing_verdict(), PASS],
                  repairs=[AMONG_OLDER_LINES])
    assert beside.code == among.code == 0

    (_, (repair, _)) = mid_run_commits(beside)
    assert text_at(beside, repair) == BESIDE_A_STORY_LINE
    assert len(decided.decision_records(beside)) == 1

    assert len(mid_run_commits(among)) == 1
    assert in_tree(among) == STORY_TEXT
    assert decided.decision_records(among) == []
    (refusal,) = events(among, decided.DECISION_REFUSED)
    assert f"line {OLDER_LINE_NUMBER}" in refusal["message"]


def test_a_line_the_base_changed_after_the_cut_is_older_code_to_the_repair(
        tmp_path):
    """The base rewrites the older line while the run is under way, after the
    story branch was cut. The pass record's lines for the changed file are
    still exactly the story's — read from the cut, which is the commit the
    branch left rather than the base's tip — so a repair of that line is put
    back. The control is the same file at the checkpoint read against the
    base's tip, which counts the line as the story's."""
    def the_base_moves_on(invoked: Path) -> None:
        write(invoked, CHANGED, rewritten(OLDER_LINE, BASE_AMENDMENT,
                                          OLDER_TEXT))
        conftest.commit_setup(invoked, "the base moves on after the cut")

    run = drive(tmp_path, "moved-base", [standing_verdict(), PASS],
                repairs=[ON_AN_OLDER_LINE], on_first_entry=the_base_moves_on)
    assert run.code == 0
    story = decided.pass_record(run)[STORY_CODE]
    tip = head(run.tree, BASE)
    assert story["cut"] != tip
    assert story["cut"] == head(run.tree, f"{tip}~1")
    assert the_fix(run)["files"][CHANGED]["lines"] == list(STORY_LINES)
    assert in_tree(run) == STORY_TEXT
    (refusal,) = events(run, decided.DECISION_REFUSED)
    assert f"line {OLDER_LINE_NUMBER}" in refusal["message"]

    against_the_tip = story_coordinator.story_lines(
        run.tree, tip, CHANGED, revision=story[CHECKPOINT])
    assert against_the_tip.is_storys(OLDER_LINE_NUMBER)


# ==========================================================================
# The refusals before anything is spent, driven — beside `stood`
# ==========================================================================


def refused_before_the_pass(run, kept: dict, filings) -> dict:
    """What every verdict-time refusal leaves, read off one run: no
    checkpoint, no commit of the coordinator's own, nothing recorded; the
    finding outside the fix routed alone; the decided finding refused in one
    event at the judging stage, declined with that refusal as its ground and
    filed at completion. Answers the refusal."""
    assert run.code == 0
    assert run.state["status"] == "completed"
    assert events(run, CHECKPOINTED) == []
    assert mid_run_commits(run) == []
    assert events(run, decided.DECISION_RECORDED) == []
    assert decided.decision_records(run) == []
    record = decided.pass_record(run)
    assert STORY_CODE not in record
    assert record["findings"] == [{**kept, "stage": WRITING}]
    (refusal,) = events(run, decided.DECISION_REFUSED)
    assert refusal["stage"] == JUDGING
    entry = decided.declined_entry(inspected.accounting(run), SLUG)
    assert entry["reason"] == refusal["message"]
    assert inspected.filings_of(filings, decided.ROUTED_FINDING) == 1
    return refusal


def test_a_decision_whose_fix_file_holds_no_story_line_is_refused_before_the_pass(
        tmp_path, stood, filings):
    """The decided finding names the file beside the change, which the story
    never touched. `stood`, whose verdict differs only in naming the changed
    file, is checkpointed, committed and recorded."""
    run = drive(tmp_path, "untouched-file",
                [standing_verdict(path=SIBLING), PASS],
                repairs=[ON_A_STORY_LINE])
    refusal = refused_before_the_pass(run, ON_THE_TEST, filings)
    assert SIBLING in refusal["message"]

    assert len(events(stood, CHECKPOINTED)) == 1
    assert len(mid_run_commits(stood)) == 2
    assert len(decided.decision_records(stood)) == 1


def test_a_decision_whose_fix_file_another_finding_names_is_refused_before_the_pass(
        tmp_path, stood, filings):
    """A finding of the verifier's own outside the fix names the changed file
    too, so the repair could not be told apart from it. `stood`, whose verdict
    differs only in that finding naming the test beside the change, is
    accepted."""
    run = drive(tmp_path, "named-twice",
                [standing_verdict(beside=ON_THE_CHANGE), PASS],
                repairs=[ON_A_STORY_LINE])
    refusal = refused_before_the_pass(run, ON_THE_CHANGE, filings)
    assert ON_THE_CHANGE["location"] in refusal["message"]

    assert events(stood, decided.DECISION_REFUSED) == []


def test_a_decision_is_refused_before_the_pass_where_no_cut_point_is_established(
        tmp_path, stood, filings, monkeypatch):
    """The commit the story branch was cut from cannot be established — put
    in place of the coordinator's one reading of it, which answers why rather
    than raising — and the refusal says so in that reading's words. `stood`,
    the same verdict with the cut point established, is accepted."""
    def no_cut_point(*_args, **_keywords):
        return story_coordinator.CutPoint(reason=NO_CUT)

    monkeypatch.setattr(story_coordinator, "story_cut_point", no_cut_point)
    run = drive(tmp_path, "no-cut", [standing_verdict(), PASS],
                repairs=[ON_A_STORY_LINE])
    refusal = refused_before_the_pass(run, ON_THE_TEST, filings)
    assert NO_CUT in refusal["message"]

    assert len(decided.decision_records(stood)) == 1


# ==========================================================================
# A run carrying no decision on the story's own code
# ==========================================================================


def test_a_run_carrying_no_such_decision_makes_no_commit_of_its_own(
        tmp_path, stood):
    """The same verdict with the decision citing its source: no checkpoint,
    no commit of the coordinator's own — the writing stage finds on its repair
    entry the tip it found on its first — no event of this story's, no
    `story_code` in the record, and the statement a pass carrying a decision
    citing a source was given before. `stood` makes the commits."""
    run = drive(tmp_path, "citing", [standing_verdict(decided.CHOSEN), PASS],
                repairs=[ON_A_STORY_LINE])
    assert run.code == 0
    assert mid_run_commits(run) == []
    assert run.runner.heads[1] == run.runner.heads[0]
    for kind in NEW_KINDS:
        assert events(run, kind) == [], kind
    record = decided.pass_record(run)
    assert STORY_CODE not in record
    assert record["statement"] == story_coordinator.repair_pass_statement(
        WRITING, clean_clone_checked=record[story_coordinator.CLEAN_CLONE_CHECKED],
        decided=True)
    assert len(decided.decision_records(run)) == 1

    assert len(mid_run_commits(stood)) == 2
    assert stood.runner.heads[1] != stood.runner.heads[0]
    assert STORY_CODE in decided.pass_record(stood)


# ==========================================================================
# A rejected decision is rolled back, and the run returns to a verification
# of the rolled-back tree
# ==========================================================================


def clean_clone_snapshots(monkeypatch, module=story_coordinator
                          ) -> list[tuple[str, str]]:
    """What the changed file held in the run's tree each time a clone was
    built from it, with the name of the record that run was written under —
    the clone is the branch tip with the uncommitted work applied, so the tree
    at that moment is what the clone holds. Watched in `module`, the
    coordinator the run is driven through."""
    seen: list[tuple[str, str]] = []
    real = module.run_clean_clone

    def watching(target_root, *args, **keywords):
        output = keywords.get("output_path")
        seen.append((Path(output).name if output else "",
                     (Path(target_root) / CHANGED).read_text(encoding="utf-8")))
        return real(target_root, *args, **keywords)

    monkeypatch.setattr(module, "run_clean_clone", watching)
    return seen


def checked_on_each_verdict(seen) -> list[str]:
    """What the changed file held at each fresh-clone run made before a
    verification, in order: the runs whose output is kept under the judging
    stage's retained record, named by the coordinator's own functions with the
    attempt and the verification wildcarded."""
    pattern = story_coordinator.suite_output_file(
        story_coordinator.retained_suite_result_file(
            conftest.CLEAN_CLONE_RESULT, conftest.VERIFYING_STAGE, "*", "*"))
    return [text for written, text in seen if fnmatch.fnmatch(written, pattern)]


@pytest.fixture
def rolled_back(tmp_path, monkeypatch):
    """The central run, under the workflow declaring a clean-clone check on
    the judging stage, with the verification the pass returns to rejecting
    the decision. That verdict passes, so the roll-back after it returns the
    run to a verification of the rolled-back tree, which passes in turn.
    Answers the run and what the changed file held at each fresh-clone run."""
    seen = clean_clone_snapshots(monkeypatch)
    run = drive(tmp_path, "rolled-back",
                [standing_verdict(), decided.rejecting(SLUG), PASS],
                repairs=[ON_A_STORY_LINE], materialize=materialize_checking)
    assert run.code == 0
    assert run.state["status"] == "completed"
    return run, checked_on_each_verdict(seen)


def test_a_rejected_decision_on_the_storys_own_code_returns_the_run_to_a_verification(
        rolled_back, tmp_path, monkeypatch):
    """Each verification is given a fresh-clone run of the tree it judges: the
    story's text, the repaired text the rejecting verification judged, and —
    after the roll-back that verdict caused — the story's text again, in a
    verification the run returned to rather than completing from the verdict
    that rejected the decision. The same rejection of a decision citing a
    source leaves the repair in place, rolls nothing back and returns to no
    verification: two runs, the last holding the repair."""
    run, checked_texts = rolled_back
    assert checked_texts == [STORY_TEXT, ON_A_STORY_LINE, STORY_TEXT]
    assert in_tree(run) == STORY_TEXT
    returned = [entry for entry in events(run, "note")
                if "returning to a verification" in entry["message"]]
    assert len(returned) == 1

    seen = clean_clone_snapshots(monkeypatch)
    citing = drive(tmp_path, "citing-rejected",
                   [standing_verdict(decided.CHOSEN), decided.rejecting(SLUG)],
                   repairs=[ON_A_STORY_LINE], materialize=materialize_checking)
    assert citing.code == 0
    assert checked_on_each_verdict(seen) == [STORY_TEXT, ON_A_STORY_LINE]
    assert [entry for entry in events(citing, "note")
            if "returning to a verification" in entry["message"]] == []
    assert in_tree(citing) == ON_A_STORY_LINE
    assert mid_run_commits(citing) == []
    assert events(citing, ROLLED_BACK) == []
    assert len(events(citing, decided.DECISION_REJECTED)) == 1


#: The rejecting verdict of `rolled_back`, also carrying a correctable
#: finding, so the verdict that causes the roll-back routes a correction pass.
REJECTING_AND_CORRECTING = decided.rejecting(
    SLUG, {**PASS, "correctable_findings": [dict(inspected.CORRECTABLE_FINDING)]})


def test_a_roll_back_on_a_verdict_routing_a_correction_pass_returns_through_the_pass(
        tmp_path, monkeypatch):
    """The rejecting verdict carries a correctable finding too. The roll-back
    is made, then the correction pass that verdict routes, and the
    verification the pass returns to is given a fresh-clone run of the
    rolled-back tree before its turn: the pass is the run's way back to a
    verification, so no return of its own is noted, no second repair pass is
    routed, and the run completes only from the verification after the pass,
    on a passing run of the tree as it stands. The control for "no return
    noted" is `rolled_back`, whose rejecting verdict routes no pass and whose
    return the same reading finds noted once."""
    seen = clean_clone_snapshots(monkeypatch)
    run = drive(tmp_path, "rolled-back-through-a-correction",
                [standing_verdict(), REJECTING_AND_CORRECTING, PASS],
                repairs=[ON_A_STORY_LINE], materialize=materialize_checking)
    assert run.code == 0
    assert run.state["status"] == "completed"
    assert checked_on_each_verdict(seen) == [STORY_TEXT, ON_A_STORY_LINE,
                                             STORY_TEXT]
    assert in_tree(run) == STORY_TEXT

    (rolled,) = events(run, ROLLED_BACK)
    (corrected,) = events(run, decided.CORRECTION_ROUTED)
    starts = [entry for entry in events(run, "stage-started")
              if entry["stage"] == JUDGING]
    runs = [entry for entry in events(run, "suite-rerun-started")
            if entry["stage"] == JUDGING]
    assert len(starts) == len(runs) == 3
    # The roll-back, the correction pass, then the returning verification's
    # own run, before its turn.
    assert starts[1]["sequence"] < rolled["sequence"] < corrected["sequence"] \
        < runs[2]["sequence"] < starts[2]["sequence"]
    assert [entry for entry in events(run, "note")
            if "returning to a verification" in entry["message"]] == []
    assert run.state["repair_pass_count"] == 1
    assert run.state["verification_run"]["passed"] is True
    assert run.state["verification_run"]["verification"] == \
        run.state["verification_iterations"]


class MeetingRunner(StoryRunner):
    """`StoryRunner`, whose judging stage, on a turn its verdict list holds a
    callable for, writes the verdict that callable builds from the guidance in
    force, after the sibling runner has written its own. The sibling answers
    every entry in force unmet; this lets a verdict report them met."""

    def __call__(self, prompt, *, stage, cwd=None, **declared):
        build = None
        if stage == JUDGING and self.verdicts and callable(self.verdicts[0]):
            build = self.verdicts[0]
            self.verdicts[0] = build([])
        result = super().__call__(prompt, stage=stage, cwd=cwd, **declared)
        if build is not None:
            inspected._write(self.run_dir / conftest.VERIFICATION_RESULT,
                             build(conftest.guidance_in_force(self.run_dir)))
        return result


def failing_on_met_guidance(entries: list[str]) -> dict:
    """A failed verdict rejecting the decision, reporting every entry of the
    guidance in force met and placing its blocking issue under one of them:
    the verdict the verifier re-runs its own turn in place for."""
    failed = {**inspected.failing_into(CATEGORY),
              "guidance_outcomes": conftest.echo_guidance(entries, unmet=None)}
    return conftest.placing_issues_under(decided.rejecting(SLUG, failed), entries)


#: The clearing of the guidance in force a pass makes as it routes, taken out.
#: Through the shipped routing no verification that a live pass returns to has
#: guidance in force, because the pass clears it, so a failed verdict there
#: never re-runs the verifier in place on defective guidance; with the clearing
#: gone, the guidance a retry wrote is still in force when that verification
#: fails. This is how the in-place re-run after a roll-back is reached, and the
#: one change made to reach it. Anchored with the line after it, in the one
#: place a passing verdict's findings send a run back from.
REPAIR_KEEPS_THE_GUIDANCE = (
    "    state.guidance_in_force = []\n"
    "    state.routed_category, state.routed_stage = \"\", \"\"\n",
    "    state.routed_category, state.routed_stage = \"\", \"\"\n")

#: The roll-back's ending of the run its verification was given, taken out:
#: with it gone, the verifier re-running its turn in place after a roll-back
#: enters still holding the run of the tree before it, which the in-place
#: entry's fingerprint comparison then sets aside unless that is taken out
#: too.
ROLL_BACK_KEEPS_THE_RUN = (
    "                state.verification_run = {}\n"
    "                save_state(run_dir, state)\n"
    "            routed_slugs: tuple = ()\n",
    "                pass\n"
    "            routed_slugs: tuple = ()\n")

#: The in-place entry's comparison of the tree's fingerprint with the kept
#: run's, taken out: with it gone, a verifier re-running its turn in place
#: keeps the run its verification was given whatever tree it now judges. The
#: roll-back's ending of that run and this comparison each keep the re-run
#: after a roll-back from judging by the run of the tree before it, so the
#: control takes out both.
IN_PLACE_KEEPS_THE_RUN = (
    "            keeps_run = bool(current) and (\n"
    "                current == state.verification_run.get(\"fingerprint\")\n"
    "            )\n",
    "            keeps_run = True\n")


def rerun_after_a_roll_back(tmp_path: Path, monkeypatch, name: str,
                            replacements) -> tuple:
    """A retry whose guidance stays in force, a passing verdict routing the
    decided repair, then a failed verdict rejecting the decision on guidance
    it reports met — so the roll-back is made and the verifier re-runs its
    turn in place — and a pass. Answers the run and what the changed file
    held at each fresh-clone run, by the output each run wrote."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    module = conftest.load_mutant(
        Path(story_coordinator.__file__), replacements,
        name=f"mutant_roll_back_{name.replace('-', '_')}", tmp_path=tmp_path)
    seen = clean_clone_snapshots(monkeypatch, module)
    run = drive(tmp_path, name,
                [inspected.failing_into(CATEGORY), standing_verdict(),
                 failing_on_met_guidance, PASS],
                repairs=[STORY_TEXT, ON_A_STORY_LINE],
                materialize=lambda root: materialize_checking(root, self_routes=1),
                runner_class=MeetingRunner, module=module)
    return run, seen


def answers_since(run, sequence: int, until: int) -> list[str]:
    """The fresh-clone answers made under the judging stage between two
    points of the run's history: a run's announcement, or a reuse note."""
    reuse = story_coordinator.reused_fresh_clone_note("")
    return [entry["event"] for entry in story_coordinator.load_history(run.run_dir)
            if sequence < entry["sequence"] < until
            and entry.get("stage") == JUDGING
            and (entry["event"] == "suite-rerun-started"
                 or (entry["event"] == "note"
                     and entry["message"].startswith(reuse)))]


def test_a_verifier_re_running_in_place_after_a_roll_back_is_given_a_run_of_the_rolled_back_tree(
        tmp_path, monkeypatch):
    """The failed verdict's roll-back moves the branch, and the verifier
    re-runs its turn in place on the defective guidance. That re-run judges
    the rolled-back tree, so it is given a fresh-clone run or a reuse of that
    tree, made after the roll-back and before its start: the run it is given
    is not the run of the tree before the roll-back, whose retained record is
    left as that run wrote it.

    The control is the same run under a coordinator with both of the
    safeguards that keep the re-run off the stale run taken out: the
    roll-back's ending of the run its verification was given, and the in-place
    entry's comparison of the tree's fingerprint with that run's, so the entry
    keeps its run whatever the tree's fingerprint. Under it nothing is made
    between the roll-back and the re-run, which is given the run of the tree
    before the roll-back."""
    run, seen = rerun_after_a_roll_back(
        tmp_path / "ends", monkeypatch, "re-run-after-a-roll-back",
        [REPAIR_KEEPS_THE_GUIDANCE])
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    assert in_tree(run) == STORY_TEXT
    (rolled,) = events(run, ROLLED_BACK)
    (rerouted,) = [entry for entry in events(run, "self-routed")
                   if entry["stage"] == JUDGING]
    re_run_start = [entry for entry in events(run, "stage-started")
                    if entry["stage"] == JUDGING][-1]
    assert rolled["sequence"] < rerouted["sequence"] < re_run_start["sequence"]
    assert len(answers_since(run, rolled["sequence"],
                             re_run_start["sequence"])) == 1

    # What each passing run tested, by the output it wrote; the run made over
    # the repair the verdict rejected is the one before the roll-back.
    tested = {Path(written).name: text for written, text in seen}
    passing = run.state["passing_runs"]
    before = [entry for entry in passing
              if tested.get(Path(entry["output_path"]).name) == ON_A_STORY_LINE]
    assert len(before) == 1
    kept = run.state["verification_run"]
    assert kept["passed"] is True
    assert kept["fingerprint"] != before[0]["fingerprint"]
    assert kept["fingerprint"] in [
        entry["fingerprint"] for entry in passing
        if tested.get(Path(entry["output_path"]).name) == STORY_TEXT]
    assert kept["result_path"] != before[0]["result_path"]
    assert json.loads((run.run_dir / before[0]["result_path"]).read_text(
        encoding="utf-8"))["fingerprint"] == before[0]["fingerprint"]

    kept_run, kept_seen = rerun_after_a_roll_back(
        tmp_path / "keeps", monkeypatch, "re-run-keeping-the-run",
        [REPAIR_KEEPS_THE_GUIDANCE, ROLL_BACK_KEEPS_THE_RUN,
         IN_PLACE_KEEPS_THE_RUN])
    (rolled,) = events(kept_run, ROLLED_BACK)
    re_run_start = [entry for entry in events(kept_run, "stage-started")
                    if entry["stage"] == JUDGING][-1]
    assert answers_since(kept_run, rolled["sequence"],
                         re_run_start["sequence"]) == []
    kept_tested = {Path(written).name: text for written, text in kept_seen}
    assert kept_tested[Path(kept_run.state["verification_run"][
        "output_path"]).name] == ON_A_STORY_LINE


def test_the_roll_back_is_a_commit_of_its_own_and_the_rejection_is_recorded(
        filings, rolled_back):
    """The history reads checkpoint, repair, roll-back; the roll-back holds
    the fix's file alone, as the checkpoint held it. The rejection is a record
    of its own beside the decision's, and the finding is left with the
    rejection as its ground and filed at completion."""
    run, _ = rolled_back
    (checkpoint, _), (repair, _), (back, _) = mid_run_commits(run)
    assert head(run.tree, f"{repair}~1") == checkpoint
    assert head(run.tree, f"{back}~1") == repair
    assert files_in(run, back) == [CHANGED]
    assert text_at(run, back) == text_at(run, checkpoint) == STORY_TEXT
    assert text_at(run, repair) == ON_A_STORY_LINE

    (event,) = events(run, ROLLED_BACK)
    assert event[CHECKPOINT] == checkpoint
    assert event[REPAIR_COMMIT] == repair
    assert back in event["message"]
    (rejected,) = events(run, decided.DECISION_REJECTED)
    assert rejected[decided.REJECTION] == decided.REJECTION_REASON
    decision, rejection = decided.decision_records(run)
    assert decision[REPAIR_COMMIT] == repair
    assert rejection[decided.REJECTION] == decided.REJECTION_REASON

    recorded = inspected.accounting(run)
    assert recorded["remainder_slugs"] == [SLUG]
    assert decided.REJECTION_REASON in \
        decided.declined_entry(recorded, SLUG)["reason"]
    assert inspected.filings_of(filings, decided.ROUTED_FINDING) == 1


# ==========================================================================
# The coordinator's mid-run commits, as the rest of the harness reads them
# ==========================================================================


def test_the_mid_run_commits_are_neither_a_completion_nor_an_escalation(
        rolled_back):
    """The run that made every kind completes, and is recognised as
    finished by its one completion commit — none of the mid-run commits is
    taken for it, and none is taken for an escalation. Only the completion's
    subject begins with the story's id, so a log searched for subjects
    beginning with it still lists one commit for the story. The controls are
    the completion the same recognition takes, and an escalation the
    coordinator composes, which its recognizer takes and the mid-run one
    does not."""
    run, _ = rolled_back
    commits = mid_run_commits(run)
    assert len(commits) == 3
    finished = completion_commit(run)
    for sha, subject in commits:
        assert sha != finished
        assert story_coordinator.escalated_story(subject) is None
        assert not subject.startswith(STORY_ID)
    assert [one for one in run.subjects if one.startswith(STORY_ID)] == \
        [git(run.tree, "log", "-1", "--format=%s", finished).stdout.strip()]

    escalation = conftest._escalation_message(STORY_ID, JUDGING).splitlines()[0]
    assert story_coordinator.escalated_story(escalation) == STORY_ID
    assert story_coordinator.mid_run_story(escalation) is None


def test_each_checkpoint_repair_and_roll_back_is_one_event_naming_its_commit(
        rolled_back):
    """One event per commit of each kind, each naming the commit it records,
    and each kind declared in the execution history."""
    run, _ = rolled_back
    (checkpoint, _), (repair, _), (back, _) = mid_run_commits(run)
    (taken,) = events(run, CHECKPOINTED)
    (committed,) = events(run, REPAIR_COMMITTED)
    (undone_event,) = events(run, ROLLED_BACK)
    assert taken[CHECKPOINT] == checkpoint
    assert committed[REPAIR_COMMIT] == repair
    assert back in undone_event["message"]
    assert schema_validator.validate(
        story_coordinator.load_history(run.run_dir), decided.HISTORY_SCHEMA) == []


# ==========================================================================
# Nothing done twice
# ==========================================================================


STAGES = decided.deciding_workflow()["stages"]
INSPECTION_ARTIFACT = story_coordinator.inspection_declaration(STAGES)["result"]


def attempt_of(run) -> int:
    return run.state["retry_count"] + 1


def check_again(run) -> None:
    """The check the stage loop makes after the writing stage, asked again of
    the finished run as a resume re-entering that stage would ask it."""
    attempt = attempt_of(run)
    story_coordinator.check_story_code_repairs(
        run.run_dir, run.tree, STAGES, story_coordinator.load_state(run.run_dir),
        attempt, WRITING, INSPECTION_ARTIFACT,
        story_inspection.findings_slugs(run.run_dir, INSPECTION_ARTIFACT,
                                        attempt))


def put_back_as_shown(run, shown_to: str, entry: int) -> None:
    """Rewrite the run's pass record so each fix carries only what the stage
    named was shown — the record as it stood before the step that followed."""
    shown = record_shown(run.runner.prompts[shown_to][entry])
    record = decided.pass_record(run)
    for fix, before in zip(record[STORY_CODE]["fixes"],
                           shown[STORY_CODE]["fixes"]):
        for key in set(fix) - set(before):
            del fix[key]
    (run.run_dir / story_coordinator.repair_pass_result_file(
        decided.REPAIR_ARTIFACT, run.state["repair_pass_count"])).write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8")


def done_so_far(run) -> tuple:
    return (mid_run_commits(run),
            [len(events(run, kind)) for kind in
             (*NEW_KINDS, decided.DECISION_RECORDED)],
            decided.decision_records(run))


def test_a_repair_already_checked_is_not_checked_committed_or_recorded_again(
        stood):
    """Asked again, the check finds the fix already decided and does nothing:
    no commit, no event, no second record. The control is the same call over
    the record as the writing stage was shown it, before the check wrote its
    outcome, which checks and records the repair again."""
    before = done_so_far(stood)
    check_again(stood)
    assert done_so_far(stood) == before

    put_back_as_shown(stood, WRITING, 1)
    check_again(stood)
    assert len(events(stood, REPAIR_COMMITTED)) == 2
    assert len(events(stood, decided.DECISION_RECORDED)) == 2


def test_a_repair_already_rolled_back_is_not_rolled_back_again(rolled_back):
    """Asked again with the same rejection, the roll-back finds the fix
    already rolled back and does nothing. The control is the same call over
    the record as the returning verification was shown it, which rolls it
    back again — finding nothing left to commit, and saying so."""
    run, _ = rolled_back
    verdict = decided.rejecting(SLUG)

    def roll_back_again() -> str:
        return story_coordinator.roll_back_rejected_story_code(
            run.run_dir, run.tree, STAGES,
            story_coordinator.load_state(run.run_dir), attempt_of(run),
            JUDGING, verdict)

    before = done_so_far(run)
    assert roll_back_again() == ""
    assert done_so_far(run) == before

    put_back_as_shown(run, JUDGING, 1)
    assert roll_back_again() == ""
    assert len(events(run, ROLLED_BACK)) == 2
    assert len(mid_run_commits(run)) == 3


def test_a_checkpoint_of_a_tree_with_nothing_uncommitted_is_the_branch_tip(
        tmp_path):
    """With nothing uncommitted the tip is the checkpoint and no commit is
    made, so asking for one again makes none. The control is the same call
    over a tree carrying the story's change, which commits it, as a commit
    the coordinator's recognizer takes for this story's."""
    root = tmp_path / "checkpointed"
    cut_history(root, {CHANGED: OLDER_TEXT})
    tip = head(root)
    clean = story_coordinator.make_checkpoint(root, STORY_ID, 1)
    assert clean.commit == tip
    assert not clean.made and not clean.problem
    assert head(root) == tip

    write(root, CHANGED, STORY_TEXT)
    dirty = story_coordinator.make_checkpoint(root, STORY_ID, 1)
    assert dirty.made and not dirty.problem
    assert dirty.commit == head(root) != tip
    subject = git(root, "log", "-1", "--format=%s").stdout.strip()
    assert story_coordinator.mid_run_story(subject) == STORY_ID
    assert git(root, "show", f"{dirty.commit}:{CHANGED}").stdout == STORY_TEXT


# ==========================================================================
# When git itself refuses — beside the same runs where it does not
# ==========================================================================


FAULT = "MARKER-GIT-FAULT git would not write this commit"

#: The commits the coordinator makes partway through a run carrying such a
#: decision, in the order it makes them.
CHECKPOINT_COMMIT, REPAIR_COMMIT_MADE, ROLL_BACK_COMMIT = 1, 2, 3


def git_refuses(monkeypatch, which: int) -> None:
    """Make git refuse the `which`-th commit the coordinator makes partway
    through the run — recognised by the coordinator's own recognizer — and
    nothing else."""
    real = story_coordinator._git
    seen: list[str] = []

    def refusing(target_root, *args):
        if args[:1] == ("commit",) and "-m" in args:
            subject = args[args.index("-m") + 1].splitlines()[0]
            if story_coordinator.mid_run_story(subject) is not None:
                seen.append(subject)
                if len(seen) == which:
                    return subprocess.CompletedProcess(
                        args=list(args), returncode=1, stdout="", stderr=FAULT)
        return real(target_root, *args)

    monkeypatch.setattr(story_coordinator, "_git", refusing)


def test_a_checkpoint_git_cannot_make_refuses_the_decision_and_the_rest_routes(
        tmp_path, monkeypatch, stood, filings):
    """The decision is refused saying why, its finding is declined and filed,
    and the finding outside its fix is routed alone. `stood` is the same
    verdict with git willing."""
    git_refuses(monkeypatch, CHECKPOINT_COMMIT)
    run = drive(tmp_path, "no-checkpoint", [standing_verdict(), PASS],
                repairs=[ON_A_STORY_LINE])
    refusal = refused_before_the_pass(run, ON_THE_TEST, filings)
    assert FAULT in refusal["message"]

    assert len(events(stood, CHECKPOINTED)) == 1


def test_a_repair_commit_git_cannot_make_is_said_and_the_repair_lands_next(
        tmp_path, monkeypatch, stood):
    """The repair still stands and its decision is recorded with its
    checkpoint and no repair commit; the event says the commit could not be
    made, and the repair is in the next commit the run makes. `stood` is the
    same run with git willing, whose repair is a commit of its own."""
    git_refuses(monkeypatch, REPAIR_COMMIT_MADE)
    run = drive(tmp_path, "no-repair-commit", [standing_verdict(), PASS],
                repairs=[ON_A_STORY_LINE])
    assert run.code == 0
    assert run.state["status"] == "completed"
    ((checkpoint, _),) = mid_run_commits(run)
    (event,) = events(run, REPAIR_COMMITTED)
    assert FAULT in event["message"]
    assert REPAIR_COMMIT not in event
    (record,) = decided.decision_records(run)
    assert record[CHECKPOINT] == checkpoint
    assert REPAIR_COMMIT not in record
    assert text_at(run, completion_commit(run)) == ON_A_STORY_LINE

    assert len(mid_run_commits(stood)) == 2
    assert REPAIR_COMMIT in decided.decision_records(stood)[0]


#: A path a fix names that neither the working tree nor the index holds — a
#: file a finding named that no stage wrote — and a path staged as a new file
#: and then removed from the working tree, which staging drops from the index
#: and the branch tip never held.
NEVER_WRITTEN = "never/written_by_any_stage.py"
STAGED_THEN_REMOVED = "staged/then_removed.py"

#: What the base holds of the file beside the change in the histories below.
BESIDE_BEFORE = "def beside():\n    return 2\n"


def story_change_in_tree(root: Path) -> str:
    """A cut history whose base holds the changed file and the file beside
    it, with the story's change to the changed file in the working tree.
    Answers the commit the branch was cut from, which is its tip."""
    cut = cut_history(root, {CHANGED: OLDER_TEXT, SIBLING: BESIDE_BEFORE})
    write(root, CHANGED, STORY_TEXT)
    return cut


def stage_then_remove(root: Path, path: str) -> None:
    write(root, path, STORY_TEXT)
    git(root, "add", "--", path)
    (root / path).unlink()


def committed_files(root: Path, commit: str) -> list[str]:
    return git(root, "show", "--name-only", "--format=", commit).stdout.split()


def commit_of(root: Path, paths) -> story_coordinator.MidRunCommit:
    """The coordinator's commit of `paths`, under a subject its recognizer
    takes for this story's."""
    return story_coordinator._commit_paths(
        root, list(paths),
        story_coordinator.mid_run_commit_subject(STORY_ID, "a repair"))


def test_git_refuses_a_whole_set_of_paths_where_one_matches_nothing(tmp_path):
    """The premise of the cases below, asked of git itself on the history they
    use: handed the changed file beside a path nothing holds, `add` refuses
    the set; handed it beside a path staging dropped from the index that the
    tip never held, `commit` refuses the set. Handed the changed file alone,
    git commits it."""
    root = tmp_path / "whole-set"
    story_change_in_tree(root)
    plain = story_coordinator._git
    assert plain(root, "add", "-A", "--", CHANGED, NEVER_WRITTEN).returncode != 0
    stage_then_remove(root, STAGED_THEN_REMOVED)
    assert plain(root, "add", "-A", "--", CHANGED,
                 STAGED_THEN_REMOVED).returncode == 0
    assert plain(root, "commit", "-m", "the set", "--", CHANGED,
                 STAGED_THEN_REMOVED).returncode != 0
    assert plain(root, "commit", "-m", "the file alone", "--",
                 CHANGED).returncode == 0


#: Each way a path of a fix can match nothing git would stage or commit, as
#: what is done to the history before the commit is asked for.
MATCHING_NOTHING = {
    "neither the tree nor the index holds it": (NEVER_WRITTEN, None),
    "staging drops it from the index": (STAGED_THEN_REMOVED, stage_then_remove),
}


@pytest.mark.parametrize("how", sorted(MATCHING_NOTHING))
def test_a_fix_naming_a_path_that_matches_nothing_is_still_committed(
        how, tmp_path):
    """Handed the changed file beside a path git would refuse the whole set
    for, the coordinator still makes the commit, on top of the tip, holding
    the changed file alone as the tree has it — not the file beside it, which
    the tree changes too and no path handed over names."""
    path, prepare = MATCHING_NOTHING[how]
    root = tmp_path / "matching-nothing"
    tip = story_change_in_tree(root)
    write(root, SIBLING, BESIDE_TEXT)
    if prepare is not None:
        prepare(root, path)
    made = commit_of(root, [CHANGED, path])
    assert made.made, made
    assert made.problem == ""
    assert made.commit == head(root) != tip
    assert head(root, f"{made.commit}~1") == tip
    assert committed_files(root, made.commit) == [CHANGED]
    assert git(root, "show", f"{made.commit}:{CHANGED}").stdout == STORY_TEXT


def test_a_fix_naming_only_paths_that_match_nothing_makes_no_commit(tmp_path):
    """Handed a path neither the tree nor the index holds, nothing is left to
    stage; handed one staging drops from the index as well, nothing staged
    shows a change. Either way no commit is made and nothing is wrong: the
    answer is the branch tip, made false, with no problem. The case above,
    whose set also holds the changed file, is the control: there the commit is
    made."""
    root = tmp_path / "only-nothing"
    tip = story_change_in_tree(root)
    stage_then_remove(root, STAGED_THEN_REMOVED)
    for paths in ([NEVER_WRITTEN], [NEVER_WRITTEN, STAGED_THEN_REMOVED]):
        made = commit_of(root, paths)
        assert not made.made, (paths, made)
        assert made.problem == "", (paths, made)
        assert made.commit == tip == head(root), paths


#: What the reason for a roll-back whose put-back failed says, and what the
#: reason for one whose files were put back must not: that the tree would
#: carry the change the verification rejected.
WOULD_CARRY = "would carry a change the verification rejected"
ESCALATED = "escalated"

PUT_BACK_FAULT = "MARKER-PUT-BACK-FAULT the file could not be written back"


def put_back_fails(monkeypatch) -> list[list[str]]:
    """Put a put-back answering why it failed in place of the coordinator's
    one, for every caller of it. Answers the paths each call was asked to put
    back."""
    asked: list[list[str]] = []

    def cannot_put_back(_target_root, _checkpoint, paths):
        asked.append(list(paths))
        return PUT_BACK_FAULT

    monkeypatch.setattr(story_coordinator, "_restore_paths", cannot_put_back)
    return asked


def escalation_reason(run) -> str:
    """Why the run stopped, as its one escalation event says it."""
    (event,) = events(run, ESCALATED)
    return event["message"]


def test_a_roll_back_git_cannot_make_escalates_the_run_naming_the_file(
        tmp_path, monkeypatch, rolled_back):
    """The verification rejects the decision, the fix's file is put back to
    the checkpoint, and git refuses only the roll-back's commit. The run
    stops, naming the file, the checkpoint and git's fault, and its reason
    says the file is back as the checkpoint held it, uncommitted, with only
    the commit missing — never that the tree would carry the rejected change,
    which here it does not. The run below, whose put-back fails, is the
    control for that absence: its reason says it. `rolled_back` is the same
    run with git willing, which completes."""
    git_refuses(monkeypatch, ROLL_BACK_COMMIT)
    run = drive(tmp_path, "no-roll-back",
                [standing_verdict(), decided.rejecting(SLUG)],
                repairs=[ON_A_STORY_LINE])
    assert run.code != 0
    assert run.state["status"] == "escalated"
    assert any(CHANGED in one and FAULT in one for one in run.messages), \
        run.messages
    assert events(run, ROLLED_BACK) == []
    (checkpoint, _), (repair, _) = mid_run_commits(run)
    assert text_at(run, repair) == ON_A_STORY_LINE
    assert in_tree(run) == text_at(run, checkpoint) == STORY_TEXT
    reason = escalation_reason(run)
    for said in (CHANGED, FAULT, checkpoint, "uncommitted",
                 "commit could not be made"):
        assert said in reason, (said, reason)
    assert WOULD_CARRY not in reason

    assert rolled_back[0].state["status"] == "completed"


def test_a_roll_back_whose_put_back_fails_says_the_tree_would_carry_the_change(
        tmp_path, monkeypatch):
    """The same rejection, with putting the fix's file back to the checkpoint
    failing. The file stays as the repair made it, no roll-back commit is
    made, and the run stops with a reason naming the file, the checkpoint and
    the fault and saying the tree would carry the change the verification
    rejected — the words the run above, whose file was put back, never says —
    and not that the file is back, uncommitted."""
    asked = put_back_fails(monkeypatch)
    run = drive(tmp_path, "roll-back-not-put-back",
                [standing_verdict(), decided.rejecting(SLUG)],
                repairs=[ON_A_STORY_LINE])
    assert run.code != 0
    assert run.state["status"] == "escalated"
    assert asked == [[CHANGED]]
    (checkpoint, _), (repair, _) = mid_run_commits(run)
    assert in_tree(run) == text_at(run, repair) == ON_A_STORY_LINE
    assert events(run, ROLLED_BACK) == []
    reason = escalation_reason(run)
    for said in (CHANGED, PUT_BACK_FAULT, checkpoint, WOULD_CARRY):
        assert said in reason, (said, reason)
    assert "uncommitted" not in reason


def test_a_put_back_that_cannot_be_made_escalates_the_run_naming_the_files(
        tmp_path, monkeypatch, undone):
    """The repair touched an older line, and putting the fix's files back to
    the checkpoint fails — the coordinator's one put-back answering why, in
    place of the real one. The tree would otherwise carry a change to older
    code the check refused, so the run stops, naming each file of the fix and
    why. Everything the check owes before it stops is still written: the pass
    record says the repair was undone and that the put-back failed, the
    decision is refused, and nothing reaches the decision log. `undone`, the
    same run whose put-back succeeds, is the control: it completes, its tree
    as the checkpoint held it."""
    asked = put_back_fails(monkeypatch)
    run = drive(tmp_path, "not-put-back", [standing_verdict(), PASS],
                repairs=[ON_AN_OLDER_LINE])
    assert run.code != 0
    assert run.state["status"] == "escalated"
    fix = the_fix(run)
    files = list(fix["files"])
    assert asked == [files]
    assert any(PUT_BACK_FAULT in one and all(path in one for path in files)
               for one in run.messages), run.messages
    assert in_tree(run) == ON_AN_OLDER_LINE

    assert fix["outcome"] == the_fix(undone)["outcome"]
    assert PUT_BACK_FAULT in fix["reason"]
    assert PUT_BACK_FAULT not in the_fix(undone)["reason"]
    (refusal,) = events(run, decided.DECISION_REFUSED)
    assert f"line {OLDER_LINE_NUMBER}" in refusal["message"]
    assert events(run, REPAIR_COMMITTED) == []
    assert decided.decision_records(run) == []

    assert undone.state["status"] == "completed"
    assert in_tree(undone) == STORY_TEXT
    assert not any(PUT_BACK_FAULT in one for one in undone.messages)


def test_a_repair_version_that_cannot_be_kept_is_said_and_the_put_back_goes_ahead(
        tmp_path, undone):
    """Before the run reaches the repair, a file is put where the run
    directory keeps the versions of a repair the coordinator undid, so the
    copy cannot make its directory. An event names the path the version
    would have been kept at — the path `undone` kept it at — and the put-back
    goes ahead, so the run completes with the file as the checkpoint held it.
    `undone`, the same run with nothing in the way, is the control: it keeps
    the version there and no event of it names that path."""
    (kept,) = kept_versions(undone)
    where = kept.relative_to(undone.run_dir).as_posix()
    assert not any(where in one for one in undone.messages)

    def nowhere_to_keep_it(target: Path) -> None:
        blocking = (conftest.run_dir_for(target, STORY_ID)
                    / story_coordinator.STORY_CODE_UNDONE_DIR)
        blocking.write_text("MARKER-IN-THE-WAY not a directory\n",
                            encoding="utf-8")

    run = drive(tmp_path, "nowhere-to-keep", [standing_verdict(), PASS],
                repairs=[ON_AN_OLDER_LINE], on_first_entry=nowhere_to_keep_it)
    assert run.code == 0
    assert run.state["status"] == "completed"
    assert kept_versions(run) == []
    assert any(where in one for one in run.messages), run.messages
    assert in_tree(run) == STORY_TEXT
    (refusal,) = events(run, decided.DECISION_REFUSED)
    assert f"line {OLDER_LINE_NUMBER}" in refusal["message"]


# ==========================================================================
# When git cannot read what the story added — beside the same reads where
# it can
# ==========================================================================


READ_FAULT = "MARKER-GIT-READ-FAULT git could not read the object store"

#: The pass record's field carrying git's error on a file's entry, read off
#: the coordinator, which writes and reads it by this name.
READ_PROBLEM = story_coordinator.READ_PROBLEM

#: What a refusal says of a file of a fix the story never touched, and what
#: a refusal of a file git could not read must not say.
NO_STORY_LINE = "holds no line the story added"


def git_fails(monkeypatch, refused) -> list[tuple]:
    """Make the coordinator's git fail every call `refused` answers true for,
    exiting non-zero with READ_FAULT as its error, and pass every other call
    through. Answers the calls it failed, so a case can show that the read it
    is about was reached."""
    real = story_coordinator._git
    failed: list[tuple] = []

    def failing(target_root, *args):
        if refused(args):
            failed.append(args)
            return subprocess.CompletedProcess(
                args=["git", *args], returncode=128, stdout="",
                stderr=READ_FAULT)
        return real(target_root, *args)

    monkeypatch.setattr(story_coordinator, "_git", failing)
    return failed


def revisions_of(args) -> list[str]:
    """The revisions a git call names before its `--`: every argument after
    the subcommand that is not an option."""
    if "--" not in args:
        return []
    return [one for one in args[1:args.index("--")] if not one.startswith("-")]


def reads(subcommand: str, path: str, *revisions: str):
    """The predicate taking a call of `subcommand` about `path` that names
    exactly `revisions`, and no other call."""
    def matches(args) -> bool:
        return (args[:1] == (subcommand,) and args[-1:] == (path,)
                and revisions_of(args) == list(revisions))
    return matches


def established(root: Path, findings) -> story_coordinator.StoryCode:
    """What the coordinator establishes about the story's own code for a
    verdict carrying `findings`, built as the verifier branch builds it: the
    cut point, and its reading of each path as the working tree holds it."""
    cut = story_coordinator.story_cut_point(root, BASE, BRANCH)
    return story_coordinator.StoryCode(
        cut=cut.commit, reason=cut.reason,
        lines=lambda path: story_coordinator.story_lines(root, cut.commit, path),
        findings=tuple(findings))


#: The decided fix and a finding outside it; and a fix whose decided finding
#: names the file beside the change, which the story never touched.
PLAIN = [*FIX, OUTSIDE]
NEVER_TOUCHED = [deciding(path=SIBLING), decided.SIBLING_HALF]

#: Each read of the changed file against the cut a verdict-time refusal rests
#: on, as the predicate taking it given the cut.
READ_AT_THE_CUT = {
    "whether the cut holds the file": lambda cut: reads("ls-tree", CHANGED, cut),
    "the comparison of the file against the cut":
        lambda cut: reads("diff", CHANGED, cut),
}


@pytest.mark.parametrize("read", sorted(READ_AT_THE_CUT))
def test_a_read_git_fails_against_the_cut_refuses_the_decision_naming_the_error(
        read, tmp_path, monkeypatch):
    """With git failing that one read of the changed file, the marked decision
    and the second file of its fix are refused, each against the decided
    finding, the refusal naming the file and git's error and never saying the
    file holds no line the story added; the finding outside the fix routes.
    The controls are the same verdict over the same history with git
    answering, accepted whole, and a fix naming the file the story never
    touched, whose refusal does say it holds no line the story added."""
    answering = tmp_path / "answering"
    story_change_in_tree(answering)
    answered = checked(PLAIN, established(answering, PLAIN))
    assert answered.accepted == PLAIN
    assert answered.refused == []
    said = checked(NEVER_TOUCHED, established(answering, NEVER_TOUCHED)).refused
    assert said
    assert NO_STORY_LINE in story_coordinator.refusal_reason(said[0])

    failing = tmp_path / "failing"
    cut = story_change_in_tree(failing)
    failed = git_fails(monkeypatch, READ_AT_THE_CUT[read](cut))
    refusing = checked(PLAIN, established(failing, PLAIN))
    assert failed, "the read this case is about was reached"
    assert [one.finding for one in refusing.refused] == list(FIX)
    assert refusing.accepted == [OUTSIDE]
    for refused in refusing.refused:
        assert refused.decided is FIX[0]
        reason = story_coordinator.refusal_reason(refused)
        assert CHANGED in reason, reason
        assert READ_FAULT in reason, reason
        assert NO_STORY_LINE not in reason, reason


def a_comparison_for_the_record(args) -> bool:
    """The comparison only the pass record's reading makes: the changed file
    at the checkpoint against the cut, a call naming two revisions."""
    return (args[:1] == ("diff",) and args[-1:] == (CHANGED,)
            and len(revisions_of(args)) == 2)


def test_a_fix_whose_story_lines_could_not_be_read_for_its_record_does_not_stand(
        tmp_path, monkeypatch, stood):
    """Git fails the comparison the pass record's reading makes and nothing
    else, so the verdict is accepted, the checkpoint taken, and the record
    carries git's error on the changed file's entry. At the check the fix
    does not stand: the file is put back to the checkpoint, no repair commit
    is made, nothing reaches the decision log, the decision is refused naming
    the file and git's error, and the verification the pass returns to is
    shown why. `stood` — the same verdicts and the same repair, read without
    the failure — is the control for each: its entry carries no error, and
    its repair stands, committed and recorded."""
    failed = git_fails(monkeypatch, a_comparison_for_the_record)
    run = drive(tmp_path, "unread", [standing_verdict(), PASS],
                repairs=[ON_A_STORY_LINE])
    assert run.code == 0
    assert run.state["status"] == "completed"
    assert failed, "the read this case is about was reached"
    ((checkpoint, _),) = mid_run_commits(run)
    assert len(events(run, CHECKPOINTED)) == 1

    fix = the_fix(run)
    assert READ_FAULT in fix["files"][CHANGED][READ_PROBLEM]
    assert fix["outcome"] != the_fix(stood)["outcome"]
    for said in (CHANGED, READ_FAULT):
        assert said in fix["reason"], (said, fix["reason"])
    assert in_tree(run) == text_at(run, checkpoint) == STORY_TEXT
    assert events(run, REPAIR_COMMITTED) == []
    assert events(run, decided.DECISION_RECORDED) == []
    assert decided.decision_records(run) == []
    (refusal,) = events(run, decided.DECISION_REFUSED)
    for said in (CHANGED, READ_FAULT):
        assert said in refusal["message"], (said, refusal["message"])
    (shown,) = record_shown(run.prompt(JUDGING))[STORY_CODE]["fixes"]
    assert shown == fix

    assert READ_PROBLEM not in the_fix(stood)["files"][CHANGED]
    assert in_tree(stood) == ON_A_STORY_LINE
    assert len(events(stood, REPAIR_COMMITTED)) == 1
    assert len(decided.decision_records(stood)) == 1


def test_a_put_back_git_cannot_read_the_checkpoint_for_leaves_the_file(
        tmp_path, monkeypatch):
    """Git fails to read whether the checkpoint holds the changed file. The
    put-back answers why, naming the file and git's error, and leaves the
    file as the repair left it rather than removing it; a file git answers
    the checkpoint does not hold, put back in the same call before it, is
    still removed. The control is the same put-back over the same history
    with git answering, which restores the checkpoint's version."""
    answering = tmp_path / "answering"
    checkpoint, _ = checkpointed(answering, ON_AN_OLDER_LINE)
    write(answering, CREATED, STORY_TEXT)
    assert (answering / CREATED).exists()
    assert story_coordinator._restore_paths(answering, checkpoint,
                                            [CREATED, CHANGED]) == ""
    assert (answering / CHANGED).read_text(encoding="utf-8") == STORY_TEXT
    assert not (answering / CREATED).exists()

    failing = tmp_path / "failing"
    checkpoint, _ = checkpointed(failing, ON_AN_OLDER_LINE)
    write(failing, CREATED, STORY_TEXT)
    assert (failing / CREATED).exists()
    failed = git_fails(monkeypatch, reads("ls-tree", CHANGED, checkpoint))
    problem = story_coordinator._restore_paths(failing, checkpoint,
                                               [CREATED, CHANGED])
    assert failed, "the read this case is about was reached"
    assert CHANGED in problem, problem
    assert READ_FAULT in problem, problem
    assert (failing / CHANGED).read_text(encoding="utf-8") == ON_AN_OLDER_LINE
    assert not (failing / CREATED).exists()


# ==========================================================================
# What people read: the completion report and the assistant
# ==========================================================================


#: A decision on the story's own code and one citing a source, made in that
#: verdict's order cited first — the cited one is recorded where the pass is
#: routed, the other once its repair stood — and ranked the other way by
#: their levels.
OWN_CODE = {**riskiest.decided_by("own-code", blast=LEVELS[-1],
                                  confidence=LEVELS[0]),
            MARK: "MARKER-MARK-own-code the helper's value and its return, "
                  "which this story's branch added"}
CITED = {**own_finding(SIBLING, "cited"),
         DECISION: riskiest.decided_by("cited", blast=LEVELS[0],
                                       confidence=LEVELS[-1])}


@pytest.fixture
def both_kinds(tmp_path):
    run = drive(tmp_path, "both-kinds",
                [repairing(deciding(OWN_CODE), CITED), PASS],
                repairs=[ON_A_STORY_LINE])
    assert run.code == 0
    return run


def test_the_report_tells_a_decision_on_the_storys_own_code_apart(
        both_kinds, tmp_path):
    """Riskiest first, though it was recorded second: the decision on the
    story's own code names the code it rests on, its repair commit and its
    checkpoint, and the decision citing a source names none of them. The
    cited decision's entry reads exactly as it reads in a run carrying it
    alone, which is the control for its rendering being unchanged."""
    run = both_kinds
    own_record = next(one for one in decided.decision_records(run)
                      if MARK in one)
    assert [one[riskiest.ANSWER] for one in decided.decision_records(run)] == \
        [CITED[DECISION][riskiest.ANSWER], OWN_CODE[riskiest.ANSWER]]

    findings = [deciding(OWN_CODE), CITED]
    entries = riskiest.entries_in(
        riskiest.decisions_part(accounted.report_of(run)),
        [riskiest.as_recorded(one) for one in findings])
    assert [one[riskiest.ANSWER] for one, _ in entries] == \
        [OWN_CODE[riskiest.ANSWER], CITED[DECISION][riskiest.ANSWER]]
    (_, own_entry), (_, cited_entry) = entries
    for said in (OWN_CODE[MARK], own_record[REPAIR_COMMIT],
                 own_record[CHECKPOINT]):
        assert said in own_entry, said
        assert said not in cited_entry, said

    alone = drive(tmp_path, "cited-alone", [repairing(CITED), PASS],
                  findings=())
    assert alone.code == 0
    ((_, alone_entry),) = riskiest.entries_in(
        riskiest.decisions_part(accounted.report_of(alone)),
        [riskiest.as_recorded(CITED)])
    assert cited_entry == alone_entry


def test_the_fields_such_a_record_adds_are_declared_and_written_by_append_event(
        both_kinds):
    """What the record of a decision on the story's own code carries beyond
    one citing a source: the mark and the two commits, each a field the
    decision log and the execution history declare and `append_event`
    takes."""
    records = decided.decision_records(both_kinds)
    own_record = next(one for one in records if MARK in one)
    cited_record = next(one for one in records if MARK not in one)
    added = set(own_record) - set(cited_record)
    assert added == {MARK, CHECKPOINT, REPAIR_COMMIT}
    accepted = set(inspect.signature(story_coordinator.append_event).parameters)
    declared = decided.DECLARATIONS[decided.DECISION_LOG]["properties"]
    history = decided.HISTORY_SCHEMA["items"]["properties"]
    for field in added:
        assert field in accepted, field
        assert field in declared, field
        assert field in history, field


def test_the_assistant_is_told_how_such_a_record_says_so(both_kinds,
                                                         monkeypatch):
    """The assistant's duty, as l5-assist hands it to a session, names in one
    sentence every field the record of a decision on the story's own code
    carries beyond one citing a source — read off a driven run's decision
    log — and tells it, in one sentence, to report such a decision as resting
    on the story's own code and to point to its repair commit."""
    duty = riskiest.decisions_passage(assist_prompt(monkeypatch))
    records = decided.decision_records(both_kinds)
    own_record = next(one for one in records if MARK in one)
    cited_record = next(one for one in records if MARK not in one)
    naming = sentence_carrying(duty, MARK)
    for field in set(own_record) - set(cited_record):
        assert field in naming, (field, naming)
    reporting = sentence_carrying(duty, "repair commit")
    assert "story's own code" in reporting


# ==========================================================================
# What this harness ships: the event kinds, the prompts and the schema
# ==========================================================================


def test_each_new_kind_is_declared_and_spelled_in_exactly_one_function():
    """Each is in the execution-history enum and spelled at one emitter of
    the coordinator. The control plants a second emitter of one of them into
    a copy of the source, which the same scan reports."""
    allowed = decided.HISTORY_SCHEMA["items"]["properties"][decided.EVENT]["enum"]
    spellings = kind_spellings(decided.COORDINATOR_SOURCE)
    for kind in NEW_KINDS:
        assert kind in allowed, kind
        assert len(spellings.get(kind, ())) == 1, (kind, spellings.get(kind))
    doubled = decided.COORDINATOR_SOURCE + (
        f"\n\ndef _a_second_writer(run_dir):\n"
        f"    append_event(run_dir, 'again', kind={CHECKPOINTED!r})\n")
    assert len(kind_spellings(doubled)[CHECKPOINTED]) == 2


#: The passages the exception is stated in, each by the reading that finds
#: it, and the words that find its sentences within them.
PASSAGES = {
    "default": lambda text: paragraph_containing(text, DEFAULT_OPENING),
    "repairable": lambda text: paragraph_containing(text, REPAIRABLE_PHRASE),
    "repair-pass slot": decided.repair_slot_paragraph,
}
NEEDLES = (
    "predates the story",
    f"`{MARK}`",
    "story's own code",
    "checkpoint",
    "rolls it back",
)


def exception_sentences(text: str) -> tuple:
    """Every sentence of the passages carrying one of the needles, passage by
    passage — the reading the parity assertion compares."""
    return tuple(
        (key, tuple(one for one in sentences(read(text))
                    if any(needle in one for needle in NEEDLES)))
        for key, read in PASSAGES.items())


def test_both_verifier_prompts_state_the_exception_in_the_same_words():
    """Each shipped verifier prompt states the exception in every passage the
    rule is stated in, and the sentences read the same in both. Each passage
    is asserted to carry some, so equality is between found sentences rather
    than between two empty readings."""
    texts = shipped_prompt_texts()
    assert len(texts) > 1, texts
    found = {name: exception_sentences(text) for name, text in texts.items()}
    for name, passages in found.items():
        for key, carried in passages:
            assert carried, (name, key)
    assert len(set(found.values())) == 1, found


def test_the_comparison_tells_a_prompt_whose_exception_drifted_apart():
    """Control for the equality above: a copy of one shipped prompt with one
    of the exception's sentences reworded, put back through the same reading
    beside the other prompt, reads differently."""
    texts = shipped_prompt_texts()
    name = sorted(texts)[0]
    drifted = texts[name].replace("need not predict which lines",
                                  "need not foresee which lines", 1)
    assert drifted != texts[name]
    found = {exception_sentences(text)
             for text in {**texts, name: drifted}.values()}
    assert len(found) == 2


@pytest.mark.parametrize("prompt", verifier_prompts(), ids=lambda p: p.name)
def test_each_prompt_says_how_a_decision_rests_on_the_storys_own_code(
        prompt: Path):
    """The repairable paragraph names the mark once, in the sentence asking
    for the lowest confidence; says when the coordinator refuses such a
    decision before anything is spent, and what it does with one it accepts;
    and keeps a choice about code that predates the story to a source. The
    grounds sentence narrows its first ground to such a choice."""
    text = prompt.read_text(encoding="utf-8")
    repairable = paragraph_containing(text, REPAIRABLE_PHRASE)
    marking = sentence_carrying(repairable, f"`{MARK}`")
    assert f"{LEVELS[0]} confidence" in marking
    refusing = sentence_carrying(repairable, "cut from cannot be established")
    assert "holds no line the story added" in refusing
    assert "another repairable finding" in refusing
    doing = sentence_carrying(repairable, "compares the repair against the checkpoint")
    for part in ("commit of its own", "put back to the checkpoint", "backlog"):
        assert part in doing, part
    older = sentence_carrying(repairable, "predates the story")
    assert "source" in older
    default = paragraph_containing(text, DEFAULT_OPENING)
    grounds = sentence_carrying(default, "the grounds that remain")
    assert "for code that predates the story" in grounds


@pytest.mark.parametrize("prompt", verifier_prompts(), ids=lambda p: p.name)
def test_each_prompt_tells_the_returning_verification_that_rejecting_rolls_back(
        prompt: Path):
    """The paragraph introducing the repair pass record says, once, how to
    judge a decision carrying the mark — against what the record says of its
    repair — and that rejecting one rolls it back to the checkpoint as a
    commit of its own before the clean-clone check."""
    slot = decided.repair_slot_paragraph(prompt.read_text(encoding="utf-8"))
    judging = sentence_carrying(slot, f"`{MARK}`")
    assert "judge" in judging
    assert f"`{STORY_CODE}`" in judging
    rolling = sentence_carrying(slot, "rolls it back")
    for part in ("checkpoint", "commit of its own", "clean-clone"):
        assert part in rolling, part


def test_the_verdict_schema_states_the_exception_once_in_the_decision():
    """The decision's own description states the exception in one sentence
    naming the mark, with the lowest confidence; the mark's description says
    its presence is the signal; and every other description the rule touches
    narrows to it by naming the mark rather than restating it."""
    schema = decided.VERDICT_SCHEMA
    described = flowed(decided.DECISION_SHAPE["description"])
    (stated,) = [one for one in sentences(described) if MARK in one]
    assert f"{LEVELS[0]} confidence" in stated
    assert "presence" in flowed(MARK_SHAPE["description"]).lower()
    fields = decided.DECISION_SHAPE["properties"]
    rejected = schema["properties"][decided.REJECTED]
    narrowed = {
        "source": fields[decided.SOURCE]["description"],
        "confidence": fields[decided.CONFIDENCE]["description"],
        "rejected_decisions": rejected["description"],
        "rejected_decisions.reason":
            rejected["items"]["properties"]["reason"]["description"],
        "declined_findings.reason": decided.REASON_DESCRIPTION,
    }
    for name, description in narrowed.items():
        assert MARK in description, name
