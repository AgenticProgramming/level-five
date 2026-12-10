"""story-214 validation: a verdict repairs a finding whose fix needs new
standing validation rather than declining it.

A run that reviews its own work can fix what it finds in place or write it up
and send it to the backlog, and fixing costs a few minutes where filing costs a
planning conversation, a whole second run, a review and a merge. Twice in one
run the reviewing stage filed rather than fixed, and the reason it gave was
that fixing would mean writing a new test to hold the fix and that a run cannot
write a test alongside a fix. That reason is wrong under this workflow: a fix
sent back into the run re-enters at the stage that owns the file and runs
forward through the stages after it, and one of those stages does nothing but
write tests. This story closes that reason off in the text the reviewing stage
is actually given, and states beside it the fact that makes it wrong.

The subjects, in the order the criteria state them:

  * **the verifier prompt of the workflow that declares a stage whose work is
    validation** — found through that declaration rather than named — states
    in a passage of its workflow layer that a fix needing new standing
    validation is no reason to decline a routed finding, and says beside it
    that a repair pass reaches the validating stage, so the assertion a fix
    needs is written by a stage other than the one whose change it validates.
    Every ground the paragraph on declining named before is still named, and
    the rule that size is a reason to fix is untouched.

  * **the other shipped verifier prompt** states neither, and still says what
    this story's passage is written against: that its workflow declares no
    stage that authors validation, so it declares no category for a defect in
    the tests as such.

Every absence asserted here is demonstrated to be able to fail, and every
demonstration mutates a copy of the *whole* shipped prompt and puts it back
through the same reading the shipped assertion makes — mutating an extracted
string would prove only that `str.replace` works:

  * "the passage closes this ground" sits beside two copies of the whole
    prompt, one with the passage cut out of it and one with the ground offered
    again in its place, both of which the same reading reports;
  * "the other prompt states neither thing" sits beside a copy of that whole
    prompt with the passage planted where the first prompt carries it, which
    the same readings do find.

Nothing here is written down twice. The prompts, the phrase naming the
statement and the readings, cuts and plantings of a passage one workflow's
prompt keeps for itself all come from the module that declares them; the
grounds this story leaves alone come from the module whose story named them,
in the words they are stated in today — story-219 split the design-decision
ground in two, and that module's list carries the split. Nothing here reads
this repository's history or drives a run: the claims are about the text two
shipped prompts carry, so the shipped prompts are the subject and are read as
their stages are given them.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import conftest

from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    NEW_VALIDATION_PHRASE,
    flowed,
    passages_about,
    shipped_prompt_texts,
    the_carrying_prompt,
    the_other_prompt,
    verifier_prompts,
    verifier_prompts_declaring_validation,
    with_the_passage_cut,
    with_the_passage_planted,
    workflow_passages,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    GROUNDS,
    GROUNDS_PHRASE,
    SIZE_PHRASE,
    sentence_carrying,
    triage_paragraph,
)

#: What the statement closing the ground must say. Each of these is a claim
#: the statement makes rather than a way of spelling it: that the ground is
#: closed, and that the assertion is this run's work. A rewording that keeps
#: both is the same statement; one that drops either is the ground reopening.
CLOSING_WORDS = (
    "is not a reason to decline one",
    "written within this run",
)

#: What the passage must say of the route that makes it true: that a repair
#: pass runs forward through the stages after the one it enters at, and what
#: that buys — an assertion written by a stage other than the one whose change
#: it validates, which is the sentence the whole story exists to put in front
#: of a verifier.
ROUTE_WORDS = (
    "a repair pass entering at the stage that owns a fix",
    "runs forward from there through every stage after it",
    "a stage other than the one whose change it validates",
)

#: What the other workflow's prompt already said and this story's passage is
#: written against, opening on what that workflow declares.
THE_MIRROR = ("This workflow declares no stage that authors validation, so it "
              "declares no category for a defect in the tests as such")


# ==========================================================================
# Reading the two prompts
# ==========================================================================


def closed_ground_problems(text: str) -> list[str]:
    """Everything wrong with the way `text` closes the ground: empty when its
    workflow layer carries exactly one passage about a fix needing new standing
    validation and that passage makes every claim `CLOSING_WORDS` names.

    A function rather than a test body so the controls can put mutated copies
    of the whole prompt through the same reading the shipped assertion makes.
    It reports rather than asserts, because one of the ways the statement can
    go wrong is to vanish, and a reading that raised on that could not be shown
    to report it.
    """
    carrying = passages_about(text, NEW_VALIDATION_PHRASE)
    if len(carrying) != 1:
        return [f"the workflow layer carries {len(carrying)} passages about a "
                f"fix that {NEW_VALIDATION_PHRASE}"]
    (passage,) = carrying
    return [f"the passage does not say {words!r}"
            for words in CLOSING_WORDS if words not in passage]


def routes_problems(text: str) -> list[str]:
    """Everything the workflow layer of `text` does not say about the route a
    repair pass takes. Empty for the prompt of a workflow that declares a
    validating stage; every entry for one that does not."""
    passages = [flowed(one) for one in workflow_passages(text)]
    return [words for words in ROUTE_WORDS
            if not any(words in one for one in passages)]


#: The ground reopened, as the control puts it back: the clause that closes
#: it, replaced by one that offers it.
CLOSED_CLAUSE = "is not a reason to decline one"
OFFERED_AGAIN = "is a further reason to decline one"


def with_the_ground_offered_again(text: str) -> str:
    """A copy of the whole prompt in which the passage offers the ground it
    closes. Planted on the one line the clause occupies whole, so nothing
    straddles a line break."""
    assert text.count(CLOSED_CLAUSE) == 1, CLOSED_CLAUSE
    reopened = text.replace(CLOSED_CLAUSE, OFFERED_AGAIN, 1)
    assert reopened != text
    return reopened


# ==========================================================================
# The prompt of the workflow that declares a validating stage
# ==========================================================================


def test_the_two_prompts_are_told_apart_by_a_declaration_and_not_by_a_name():
    """The premise everything below rests on: which prompt carries the new
    statements is read off the workflows, where one declares a stage confined
    to the tests directory and the other declares none. Both prompts exist and
    are different files, so "one of them and not the other" is a claim about
    two texts rather than about one text compared with itself."""
    carrying = verifier_prompts_declaring_validation()
    assert len(carrying) == 1, carrying
    assert set(carrying) < set(verifier_prompts()), carrying
    for prompt in verifier_prompts():
        assert prompt.is_file(), prompt
    assert the_carrying_prompt() != the_other_prompt()


def test_the_passage_closes_the_ground_of_needing_new_validation():
    """The first criterion: the prompt says that a fix needing new standing
    validation is no reason to decline a routed finding, because the assertion
    is written inside this run."""
    text = shipped_prompt_texts()[the_carrying_prompt()]
    assert closed_ground_problems(text) == []


def test_the_reading_reports_the_passage_cut_out_of_the_whole_prompt():
    """Control for the assertion above. The passage is cut out of a copy of
    the whole shipped prompt and the same reading is run again over that copy,
    which reports it — so a clean result is a fact about the prompt rather than
    about a reading that has stopped finding the workflow layer or a search
    that matches nothing."""
    text = shipped_prompt_texts()[the_carrying_prompt()]
    cut = with_the_passage_cut(text, NEW_VALIDATION_PHRASE)
    reported = closed_ground_problems(cut)
    assert reported, cut
    # And the cut took the passage and nothing else: the grounds the paragraph
    # on declining names are still there to be read.
    for ground in GROUNDS:
        assert ground in triage_paragraph(cut), ground


def test_the_reading_reports_the_ground_offered_again():
    """Control for the same assertion from the other direction, and the shape
    the defect would really take: the passage is still there and still about a
    fix needing new standing validation, but it offers the ground instead of
    closing it. The same reading reports the claim it stopped making."""
    text = shipped_prompt_texts()[the_carrying_prompt()]
    reported = closed_ground_problems(with_the_ground_offered_again(text))
    assert any(CLOSED_CLAUSE in problem for problem in reported), reported


def test_the_passage_says_the_assertion_is_written_by_another_stage():
    """The second criterion: the prompt says a repair pass runs forward from
    the stage it enters at through every stage after it, and that the assertion
    the fix needs is therefore written by a stage other than the one whose
    change it validates."""
    text = shipped_prompt_texts()[the_carrying_prompt()]
    assert routes_problems(text) == []


# ==========================================================================
# The grounds this story leaves exactly as they were
# ==========================================================================


@pytest.mark.parametrize("prompt", verifier_prompts(), ids=lambda p: p.name)
def test_every_ground_the_paragraph_already_named_is_still_named(prompt: Path):
    """The third criterion, and the constraint under it: closing one ground
    left the others alone. The sentence naming what may still be declined still
    names the design decision, the protected file and the finding that is
    wrong, and still says those grounds are not size. Asserted over both
    shipped prompts, because the story closes the ground in one of them and
    promises to have disturbed neither.

    The grounds are read in the words they are stated in today: story-219
    narrowed the design decision to one no existing source settles and named
    a fix the plan's own words bar beside it, and `GROUNDS` carries both, so
    this still holds every ground the paragraph names rather than the ones it
    named when this story ran."""
    grounds = sentence_carrying(triage_paragraph(conftest.prompt_as_given(prompt)), GROUNDS_PHRASE)
    assert "not size" in grounds, grounds
    for ground in GROUNDS:
        assert ground in grounds, (ground, grounds)


@pytest.mark.parametrize("prompt", verifier_prompts(), ids=lambda p: p.name)
def test_size_is_still_a_reason_to_fix_rather_than_a_reason_to_decline(
        prompt: Path):
    """The rest of that constraint: the rule story-202 put in this paragraph is
    untouched in both prompts, and the sentence mentioning size is still the
    sentence naming the two cheap routes."""
    sized = sentence_carrying(triage_paragraph(conftest.prompt_as_given(prompt)), SIZE_PHRASE)
    assert "reason to fix" in sized, sized
    assert "correctable" in sized, sized
    assert "repairable" in sized, sized


# ==========================================================================
# The other shipped verifier prompt
# ==========================================================================


def test_the_other_prompt_states_neither_of_the_two_statements():
    """The fourth criterion: the workflow that declares no validating stage is
    told none of this. Nothing in its prompt is about a fix needing new
    standing validation, and its workflow layer says none of what the other
    one's says of the route. The control below shows both readings find each
    statement when the passage is planted there."""
    texts = shipped_prompt_texts()
    other = texts[the_other_prompt()]
    assert NEW_VALIDATION_PHRASE not in flowed(other)
    assert routes_problems(other) == list(ROUTE_WORDS), other


def test_both_statements_are_found_when_the_passage_is_planted_in_the_other_prompt():
    """Control for the absences above: the passage the one prompt carries,
    planted into a copy of the *whole* other prompt where that one carries it,
    is found there by the same two readings — so their finding nothing is a
    fact about the shipped prompt rather than about a search matching nothing."""
    texts = shipped_prompt_texts()
    (passage,) = passages_about(texts[the_carrying_prompt()],
                                NEW_VALIDATION_PHRASE)
    planted = with_the_passage_planted(texts[the_other_prompt()], passage)
    assert closed_ground_problems(planted) == [], planted
    assert routes_problems(planted) == [], planted


def test_the_other_prompt_still_says_its_workflow_authors_no_validation():
    """The rest of the fourth criterion: the sentence this story's passage is
    written against is still in that prompt's workflow layer, and the prompt
    that carries the passage does not acquire it."""
    texts = shipped_prompt_texts()
    assert len(passages_about(texts[the_other_prompt()], THE_MIRROR)) == 1
    assert THE_MIRROR not in flowed(texts[the_carrying_prompt()])
