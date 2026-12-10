"""story-309 validation: the two verifier prompts state what they share once.

Each shipped workflow has a verifier template of its own, and nearly nine
tenths of the two were the same words, copied. A change to one had to be made
to the other, and a set of tests compared them passage by passage to find
where one had been missed. The shared text is now one file both templates
name, and a template keeps only what is true under its own workflow.

This module is the standing check that keeps it so:

  * **nothing is stated by both templates**, nor by a template and the shared
    text, apart from what every stage prompt this harness ships states;
  * **each passage a template's workflow layer keeps says what its workflow
    declares that makes it true there**, and what it says of a stage whose
    work is validation, or of a census of the suite, is what that workflow's
    definition does declare;
  * **each reference the templates and the shared text make to something above
    or below points the right way**, read off the prompt as the stage is given
    it, since moving a passage between a template and the shared text moves
    what stands either side of it. Every "above" and "below" in those texts is
    one the check knows the place of, or is reported as one it does not.

What is checked is what this harness ships, so the templates, the shared text
and the definitions are read as they ship, through the readers the suite
already has. Each check is shown reporting a violation: a sentence and a list
item planted into both templates, the same planted into a template and the
shared text, a passage planted without its reason, a template's reasons read
against a workflow that declares otherwise, each reference turned the other
way, and a reference planted that the check has no place for.

Where the shared text reaches is held in
`tests/test_harness_layer_extraction.py`, with every other shared text's reach.
A statement reworded on its way into the second template is not the same
sentence, and no scan over words will say it is: that is the verifier's to
see.
"""
from __future__ import annotations

import functools
import itertools
import re

import pytest

import conftest
import context_assembler
import harness_config
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    LAYER_HEADING,
    flowed,
    sentences,
    verifier_prompts,
    with_the_passage_planted,
    workflow_passages,
)

REPO_ROOT = conftest.HARNESS_ROOT
VERIFIER_LAYER = context_assembler.VERIFIER_LAYER

SHIPPED = {name: conftest.shipped_workflow(REPO_ROOT, name)
           for name in harness_config.workflow_names(REPO_ROOT)}


def template(file: str) -> str:
    """One file under prompts/ as it ships, its placeholders unresolved: what
    that file states itself, which is what this module asks about."""
    return context_assembler.load_template(REPO_ROOT, file)


TEMPLATES = {prompt.name: template(prompt.name) for prompt in verifier_prompts()}
assert len(TEMPLATES) == len(SHIPPED) > 1, (sorted(TEMPLATES), sorted(SHIPPED))


# ==========================================================================
# Reading what a text states
# ==========================================================================


def statements(text: str) -> list[str]:
    """Every statement a prompt file makes: the sentences of its paragraphs
    and of its lists' items, each flowed and without the punctuation and the
    "and" or "or" that only say where in a list an item stands. A layer's
    heading and a placeholder standing alone state nothing."""
    found = []
    for paragraph in LAYER_HEADING.sub("\n\n", text).split("\n\n"):
        for item in re.split(r"(?m)^\s*- ", paragraph):
            for one in sentences(flowed(item)):
                one = re.sub(r"(?:,? (?:and|or))?[\s.,:;]*$", "", one)
                if one and not context_assembler.PLACEHOLDER.fullmatch(one):
                    found.append(one)
    return found


@functools.cache
def stated_by_every_stage() -> frozenset[str]:
    """What every stage prompt of every shipped workflow states itself, which
    is something: a reading finding nothing common to them has stopped reading
    statements."""
    everywhere = frozenset.intersection(*(
        frozenset(statements(template(stage["prompt"])))
        for definition in SHIPPED.values() for stage in definition["stages"]))
    assert everywhere, "no statement is made by every stage prompt"
    return everywhere


def statements_of_its_own(text: str) -> list[str]:
    """What a text states beyond what every stage prompt does. Every text
    compared here states something, so "none is stated twice" is a fact about
    two texts and never about a reading that found nothing in one."""
    own = [said for said in statements(text) if said not in stated_by_every_stage()]
    assert own, f"nothing of its own is read in the text opening {text[:80]!r}"
    return own


def stated_twice(one: str, other: str) -> list[str]:
    """Each statement `one` and `other` both make, apart from what every stage
    prompt states."""
    there = set(statements_of_its_own(other))
    return [said for said in statements_of_its_own(one) if said in there]


# ==========================================================================
# Nothing is stated twice
# ==========================================================================

#: Every two of the templates, so a further workflow's is compared with each of
#: these without being added here.
PAIRS = list(itertools.combinations(sorted(TEMPLATES), 2))


@pytest.mark.parametrize("one,other", PAIRS)
def test_no_sentence_is_stated_by_both_verifier_templates(one, other):
    assert stated_twice(TEMPLATES[one], TEMPLATES[other]) == []


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_no_template_states_again_what_the_shared_text_states(name):
    """A sentence in a template and in the text that template names would
    reach the verifier twice."""
    assert stated_twice(TEMPLATES[name], template(VERIFIER_LAYER)) == []


#: A statement as a template would carry it, in each shape one takes: a
#: sentence the file wraps, and an item of a list.
PLANTED = {
    "a sentence": "MARKER-PLANTED a verdict is written once and\nnever twice.\n",
    "a list item": ("MARKER-PLANTED:\n- read the diff of every\n  edited test "
                    "first, and\n- write last.\n"),
}


@pytest.mark.parametrize("shape", sorted(PLANTED))
def test_the_check_reports_a_sentence_added_to_both(shape):
    """The violation the check exists for, planted into a copy of each
    template — wrapped otherwise in the second, because where a file breaks a
    line is not part of what it says — and into the shared text beside one."""
    planted = PLANTED[shape]
    rewrapped = "\n- ".join(" ".join(one.split())
                            for one in planted.split("\n- ")) + "\n"
    assert rewrapped != planted
    expected = statements(planted)
    assert expected
    one, other = PAIRS[0]
    first = with_the_passage_planted(TEMPLATES[one], planted)
    second = with_the_passage_planted(TEMPLATES[other], rewrapped)
    shared = f"{template(VERIFIER_LAYER)}\n\n{rewrapped}"
    assert stated_twice(first, second) == expected
    assert stated_twice(first, shared) == expected


# ==========================================================================
# Each passage kept says what makes it true there
# ==========================================================================

#: How a passage of a workflow layer opens: on what its workflow declares.
ITS_REASON = "This workflow declares"


def unexplained(text: str) -> list[str]:
    """The passages of a template's workflow layer that do not open on what
    the workflow declares that makes them true there."""
    return [flowed(one) for one in workflow_passages(text)
            if not flowed(one).startswith(ITS_REASON)]


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_each_passage_a_template_keeps_says_why_it_is_kept(name):
    """Beside it, a passage added without its reason, which the same reading
    reports and reports alone."""
    assert unexplained(TEMPLATES[name]) == []
    unreasoned = "Read the diff of every test before anything else."
    assert unexplained(
        with_the_passage_planted(TEMPLATES[name], f"{unreasoned}\n")) == [unreasoned]


def declares_a_validating_stage(definition: dict) -> bool:
    """Whether a stage of the workflow is confined to the tests directory."""
    tests_dir = conftest.repository_config()["tests_dir"]
    return any(tests_dir in (stage.get("may_only_change") or [])
               for stage in definition["stages"])


def declares_a_census(definition: dict) -> bool:
    return any(stage.get("suite_census") for stage in definition["stages"])


#: What a reason says its workflow declares, in the words it says it, against
#: the reading of a definition that settles whether it does.
DECLARATIONS = {
    "a stage whose work is validation": declares_a_validating_stage,
    "that validating stage": declares_a_validating_stage,
    "no stage that authors validation":
        lambda definition: not declares_a_validating_stage(definition),
    "a census of the suite": declares_a_census,
    "no census of the suite": lambda definition: not declares_a_census(definition),
}

DEFINITION_OF = {stage["prompt"]: definition for definition in SHIPPED.values()
                 for stage in definition["stages"] if stage["prompt"] in TEMPLATES}


def untrue_reasons(text: str, definition: dict) -> list[str]:
    """The reasons a workflow layer gives that its definition does not bear
    out: what each passage's opening sentence says the workflow declares."""
    return [said for passage in workflow_passages(text)
            for said, holds in DECLARATIONS.items()
            if re.search(rf"declares [^.]*?\b{re.escape(said)}",
                         sentences(flowed(passage))[0])
            and not holds(definition)]


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_what_a_passage_says_its_workflow_declares_is_what_it_declares(name):
    """The shipped workflows part on both declarations, so a template's
    reasons are violations under another's definition: read against one that
    declares otherwise, the same template is reported."""
    assert untrue_reasons(TEMPLATES[name], DEFINITION_OF[name]) == []
    assert any(untrue_reasons(TEMPLATES[name], DEFINITION_OF[other])
               for other in TEMPLATES if other != name)
    for declares in (declares_a_validating_stage, declares_a_census):
        assert {declares(definition) for definition in SHIPPED.values()} == {True, False}


# ==========================================================================
# What a prompt says is above it is above it
# ==========================================================================

REPAIRABLE = "Record in repairable_findings"
CORRECTABLE = "Record in correctable_findings"

#: Each reference a verifier's prompt makes to another place in itself, as the
#: words making it with the direction caught, and what marks each place meant:
#: a layer's heading, the slot something is rendered under, or the words a
#: paragraph opens on.
REFERENCES = {
    r"role layer (above|below)": ("[Role Layer]",),
    r"workflow layer (above|below)": ("[Workflow Layer]",),
    r"section-status layer (above|below)": ("[Section Status Layer]",),
    r"routing table(?: injected)? (above|below)": ("{{retry_routes}}",),
    r"categories (above|below) are": ("{{retry_routes}}",),
    r"retry category (above|below)": ("{{retry_routes}}",),
    r"exactly as it appears (above|below)": ("{{retry_routes}}",),
    r"category (above|below) that owns a defect in the tests": ("{{retry_routes}}",),
    r"documenter's changed-files record (above|below)": ("{{documenter_changed_files}}",),
    r"pass record (above|below)": ("{{correction_pass_result}}", "{{repair_pass_result}}"),
    r"repair record (above|below)": ("{{repair_pass_result}}",),
    r"standards' to say(?: as well)?, injected (above|below)": ("{{repository_standards}}",),
    r"attempt produced, injected (above|below)": ("{{inspection_findings}}",),
    r"claim support result (above|below)": ("{{claim_support_result}}",),
    r"revert check record (above|below)": ("{{revert_check_result}}",),
    r"paragraph (above|below) on naming a finding": (
        "A finding is named without sending the story back",),
    r"paragraphs (above|below) on what is corrected and what is repaired": (
        CORRECTABLE, REPAIRABLE),
    r"repairable paragraph (above|below)": (REPAIRABLE,),
    r"correctable and repairable findings (above|below)": (CORRECTABLE, REPAIRABLE),
    r"paragraph (above|below) gives for this run's verdicts": (
        "Every verdict this run has reached is kept",),
    r"every paragraph (above|below) that speaks of that category": (
        "Read every test this run wrote or changed",
        "What makes a test not needed is the repository standards' to say",
        "An existing test this run removed is weakening"),
    r"on the terms given (above|below) for a finding you raise yourself": (
        "Every finding you raise yourself, decided or not",),
    r"injects the current workflow state (above|below)": (
        "{{story}}", "{{retry_state}}"),
}


def references_the_wrong_way(text: str) -> list[str]:
    """Each reference in a prompt, as its stage is given it, whose direction
    is not the one the place it means stands in."""
    whole = flowed(text)
    wrong = []
    for words, places in REFERENCES.items():
        for match in re.finditer(words, whole):
            for place in places:
                assert whole.count(place) == 1, (place, whole.count(place))
                stands = "above" if whole.index(place) < match.start() else "below"
                if match.group(1) != stands:
                    wrong.append(f"{match.group(0)} ({place})")
    return wrong


def references_with_no_place(text: str) -> list[str]:
    """Each "above" and "below" of a text that no entry of `REFERENCES` reads,
    with the words it ends. The check above passes one over, so one it has no
    entry for is a reference nothing holds."""
    whole = flowed(text)
    held = {match.start(1) for words in REFERENCES
            for match in re.finditer(words, whole)}
    return [whole[max(0, match.start() - 40):match.end()]
            for match in re.finditer(r"(?i)\b(?:above|below)\b", whole)
            if match.start() not in held]


def turned(direction: str) -> str:
    return {"above": "below", "below": "above"}[direction]


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_each_reference_in_the_prompt_points_the_right_way(name):
    assert references_the_wrong_way(conftest.prompt_as_given(name)) == []


@pytest.mark.parametrize("name", [*sorted(TEMPLATES), VERIFIER_LAYER])
def test_the_check_has_a_place_for_every_reference_these_texts_make(name):
    """Every "above" and "below" in the verifier templates and in the text
    they share is one the case above holds to its direction. Beside it, one
    planted that no entry reads, which is reported, and alone."""
    text = template(name)
    assert references_with_no_place(text) == []
    (reported,) = references_with_no_place(
        f"{text}\n\nTake the rest from the note above.\n")
    assert reported.endswith("from the note above")


@pytest.mark.parametrize("words", sorted(REFERENCES))
def test_each_reference_turned_the_other_way_is_reported(words):
    """Every kind of reference is one at least one of the prompts makes, and
    the same reference pointing the other way, in a copy of that prompt, is
    reported for every place it means."""
    making = [whole for whole in (flowed(conftest.prompt_as_given(name))
                                  for name in TEMPLATES)
              if re.search(words, whole)]
    assert making, words
    match = re.search(words, making[0])
    at, end = match.span(1)
    reversed_there = making[0][:at] + turned(match.group(1)) + making[0][end:]
    assert len(references_the_wrong_way(reversed_there)) == len(REFERENCES[words])
