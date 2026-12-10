"""story-309 validation: each stage checks its own words, and each look of the
verifier is told what it is for.

A finished story used to go back several times for small things. No stage that
writes a comment or a document was asked to check what it said against the
code, so the verifier found the wrong sentences, and only behind a run of the
whole suite; it reported the one place it had noticed, so the next
verification met the next copy; and nothing said when a sound story stops
going back.

What is held here is what each of those stages is told:

  * **every stage that writes into the tree**, under each shipped workflow, is
    given the rule on checking its own words, once, and one file states it;
  * **the documenter** is told as well to look for the same fact across every
    document it maintains, and, on a pass, to check what the pass has it write
    and to report another place rather than change it;
  * **each verifier** is told that the first verification of an attempt is the
    time to find everything, that a statement the code contradicts is raised
    everywhere it is made, what sends a story back after a pass and what does
    not, and how to name a finding without sending the story back;
  * **no other passage sends such a place to another kind of finding**: the
    passages of the prompt and of the verdict schema that say where a fix
    outside the story's scope, or spanning files, belongs each give a fix to
    the words alone to the same kind.

The rule's reach is read off rendered prompts, through the layer module's
render of every stage; the rest is read off each prompt as its stage is given
it. Which stages write into the tree, which maintains the documents and which
judges are read off what each declares, and the names of the fields an entry
carries are the coordinator's. Every absence sits beside the same reading over
a copy with the violation planted, or over a stage it is not true of.

No test can hold whether an agent does what it is told. Whether a run raises
no more than it should on a later look is the verifier's to judge, and a
reviewer's.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import conftest
import context_assembler
import harness_config
import schema_validator
import story_inspection
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    CORRECTION_BOUNDS_PHRASE,
    DEFAULT_OPENING,
    REPAIRABLE_PHRASE,
    flowed,
    paragraph_containing,
    paragraphs,
    sentences,
    verifier_prompts,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_harness_layer_extraction import (
    SHIPPED_WORKFLOWS,
    assembled_prompts,
    stage_writing,
)
from test_planner_receives_the_standards import question_bullets, unsaid

REPO_ROOT = conftest.HARNESS_ROOT
PROMPT_FILES = sorted((REPO_ROOT / "prompts").glob("*.md"))

# ==========================================================================
# The rule on checking one's own words
# ==========================================================================

#: What finds the rule, and what it must say: which words are checked, against
#: what, what is brought into line with them, what becomes of a statement the
#: story names, and what it costs to leave a wrong one to the verifier.
WORDS_RULE = "Before your turn ends, check the words you wrote"
WORDS_RULE_SAYS = (
    "each sentence you wrote or changed that says how the code behaves",
    "in a comment, a docstring, a description, a document or a report",
    "check it against the code, opened and read for this",
    "against what the same file says of the same thing elsewhere",
    "Bring into line the docstrings, comments and descriptions of what you "
    "changed",
    "Where the story names a statement its work makes untrue, or one to be "
    "made true",
    "in a file you change, make it true",
    "say in your summary or report what became of each",
    "only behind a run of the whole suite",
)


def the_words_rule() -> str:
    """The rule as its one file states it, flowed."""
    return paragraph_containing(
        context_assembler.load_template(REPO_ROOT, context_assembler.HARNESS_LAYER),
        WORDS_RULE)


def test_the_rule_says_which_words_are_checked_and_against_what():
    assert unsaid(the_words_rule(), WORDS_RULE_SAYS) == []


@pytest.mark.parametrize("name", sorted(SHIPPED_WORKFLOWS))
def test_every_stage_that_writes_into_the_tree_is_given_the_rule(
        name, target_root, harness_root):
    """Under each shipped workflow, the prompt of every stage keeping a record
    of the files it changed carries the rule whole, once. The stage that
    judges the run keeps none and is not given it: it checks the same words,
    and the rule tells the others so."""
    workflow = SHIPPED_WORKFLOWS[name]
    prompts = assembled_prompts(workflow, target_root, harness_root)
    writing = [stage["name"] for stage in workflow["stages"]
               if stage.get("changed_files")]
    assert writing and conftest.VERIFYING_STAGE not in writing
    for stage, prompt in prompts.items():
        assert flowed(prompt).count(the_words_rule()) == (stage in writing), stage


def files_stating(rule: str, texts: dict[str, str]) -> dict[str, list[str]]:
    """The sentences of `rule` each text states, for each text stating any."""
    stated = {name: [one for one in sentences(rule) if one in flowed(text)]
              for name, text in texts.items()}
    return {name: found for name, found in stated.items() if found}


def test_one_file_states_the_rule():
    """Every sentence of it is in that file and none is in another, so a
    change to the rule reaches every stage at once. A sentence of it planted
    into a copy of another prompt is reported there."""
    rule = the_words_rule()
    texts = {path.name: path.read_text(encoding="utf-8") for path in PROMPT_FILES}
    home = context_assembler.HARNESS_LAYER
    assert files_stating(rule, texts) == {home: sentences(rule)}

    other = next(name for name in texts if name != home)
    copied = sentences(rule)[-1]
    planted = {**texts, other: f"{texts[other]}\n\n{copied}\n"}
    assert files_stating(rule, planted)[other] == [copied]


# ==========================================================================
# What the documenter is told beside it
# ==========================================================================

REPORT = conftest.DOCUMENTATION_REPORT

#: The search the documenter's check of its words is as well, by the words
#: that find it, and what it must say.
A_SEARCH_AS_WELL = "for a document, a search as well"
A_SEARCH_SAYS = (
    "the names each sentence you wrote or changed uses",
    "search every document listed below for them",
    "Where another passage says otherwise, correct whichever of the two the "
    "code contradicts",
    "whether or not it is the one you wrote",
)
#: What it is told of a pass, and what its report names there.
ON_A_PASS = "On a correction or repair pass, check the words the pass has you write"
ON_A_PASS_SAYS = (
    "change only what the pass names",
    "Where you find another place making the same statement",
    f"name it in {REPORT}",
    "with its file and the passage",
    "rather than changing it",
    "so the verification the pass returns to can raise it",
)
REPORTED_PLACES = ("on a correction or repair pass, names any other place you "
                   "found making the statement the pass corrected")


def documenter_prompts() -> list[str]:
    """The template of the stage maintaining the documents, under every
    shipped workflow: the one writing the documenter's record."""
    return sorted({stage_writing(workflow, conftest.DOCUMENTER_CHANGED_FILES)["prompt"]
                   for workflow in SHIPPED_WORKFLOWS.values()})


@pytest.mark.parametrize("prompt", documenter_prompts())
def test_the_documenter_looks_for_its_fact_across_every_document(prompt):
    """The documents it is told to search are listed in its prompt, after the
    passage telling it to."""
    text = conftest.prompt_as_given(prompt)
    said = paragraph_containing(text, A_SEARCH_AS_WELL)
    assert unsaid(said, A_SEARCH_SAYS) == [], said
    whole = flowed(text)
    assert whole.index(said) < whole.index("{{architecture_doc_paths}}")


@pytest.mark.parametrize("prompt", documenter_prompts())
def test_the_documenter_reports_another_place_on_a_pass_rather_than_change_it(
        prompt):
    """The pass grants it what the pass names, so another place making the
    same statement goes into its report, which its account of that report
    says it names."""
    text = conftest.prompt_as_given(prompt)
    said = paragraph_containing(text, ON_A_PASS)
    assert unsaid(said, ON_A_PASS_SAYS) == [], said
    (report,) = [one for one in paragraphs(text) if one.startswith(f"{REPORT}:")]
    assert REPORTED_PLACES in report, report


# ==========================================================================
# The verifier's first look, and every place a statement is made
# ==========================================================================

EACH_VERIFIER = pytest.mark.parametrize("prompt", verifier_prompts(),
                                        ids=lambda prompt: prompt.name)

WHICH_LOOK = "A verification is the first of its attempt unless"
WHICH_LOOK_SAYS = (
    "a correction pass or a repair pass returned to it",
    "A verification that follows a retry is the first of a new attempt",
)
FIRST_LOOK = "The first verification of an attempt is the time to find everything"
FIRST_LOOK_SAYS = (
    "Judge every acceptance criterion",
    "read everything the run changed",
    "decide every finding routed to this story before you write the verdict",
    "put all of it in that one verdict",
)
WHAT_LATE_COSTS = "A finding left for a later verification costs"
WHAT_LATE_COSTS_SAYS = ("a run of the whole suite", "another verification more")


@EACH_VERIFIER
def test_the_first_look_is_the_time_to_find_everything(prompt: Path):
    """Which verification is a first look is said as well, because a retry
    starts an attempt and a pass does not; and what a finding left for a later
    one costs, which is why."""
    text = conftest.prompt_as_given(prompt)
    assert unsaid(paragraph_containing(text, WHICH_LOOK), WHICH_LOOK_SAYS) == []
    said = paragraph_containing(text, FIRST_LOOK)
    assert unsaid(said, FIRST_LOOK_SAYS) == [], said
    cost = sentence_carrying(said, WHAT_LATE_COSTS)
    assert unsaid(cost, WHAT_LATE_COSTS_SAYS) == [], cost


EVERY_PLACE = "A sentence the code contradicts is seldom wrong in one place alone"
EVERY_PLACE_SAYS = (
    "search the repository for the names the sentence uses",
    "find every other place that makes the same statement",
    "raise them all in that verdict",
    "one finding per file, each naming the same slug in `location`",
    "Each is a correctable finding wherever changing the words alone makes it "
    "true, whatever file it is in",
    "Leave out a file under a path blocked for every stage",
    "what those paths hold records what was true when it was written",
)


@EACH_VERIFIER
def test_a_false_statement_is_raised_everywhere_it_is_made(prompt: Path):
    text = conftest.prompt_as_given(prompt)
    said = paragraph_containing(text, EVERY_PLACE)
    assert unsaid(said, EVERY_PLACE_SAYS) == [], said


@pytest.mark.parametrize("name", sorted(SHIPPED_WORKFLOWS))
def test_the_verifier_is_given_the_paths_it_leaves_out_of_that_search(
        name, target_root, harness_root):
    """Told to leave out files under the paths blocked for every stage, it is
    given the paths: each the execution rules name follows the passage in its
    rendered prompt."""
    prompt = assembled_prompts(SHIPPED_WORKFLOWS[name], target_root,
                               harness_root)[conftest.VERIFYING_STAGE]
    after = flowed(prompt).split(EVERY_PLACE, 1)[1]
    blocked = harness_config.load_rules(harness_root)["blocked_paths"]
    assert blocked
    listed = after.split(WHICH_IS_LATER, 1)[0]
    assert [path for path in blocked if f"- {path}" not in listed] == []


# ==========================================================================
# What a verification a pass returned to sends back
# ==========================================================================

WHICH_IS_LATER = "On a verification a correction or repair pass returned to"
ONLY_FOR = f"{WHICH_IS_LATER}, the story goes back again only for one of these"
#: What sends a story back there, each by the words one item of the list says
#: it in.
SENT_BACK_FOR = (
    "behaviour that is wrong",
    "a statement that is false",
    "something the pass broke",
    "a fix an earlier verdict of this run asked for that the tree does not hold",
)
POSTPONED_OR_MISSED = "whether the pass that was to carry it postponed it or missed it"


def sent_back_for_something_else(text: str) -> list[str]:
    """The items of the list of what sends a story back there that are none
    of the ones above."""
    (passage,) = [one for one in text.split("\n\n") if ONLY_FOR in flowed(one)]
    items = question_bullets(passage)
    assert items, passage
    return [item for item in items
            if not any(reason in item for reason in SENT_BACK_FOR)]


@EACH_VERIFIER
def test_only_four_things_send_a_story_back_after_a_pass(prompt: Path):
    """Each is an item of the list, the fix asked for and not made whether the
    pass postponed it or missed it, and nothing else is: an item added to a
    copy of the list is reported."""
    text = conftest.prompt_as_given(prompt)
    said = paragraph_containing(text, ONLY_FOR)
    assert unsaid(said, (*SENT_BACK_FOR, POSTPONED_OR_MISSED)) == [], said
    assert sent_back_for_something_else(text) == []

    item = f"- {SENT_BACK_FOR[0]},\n"
    assert text.count(item) == 1
    widened = text.replace(item, f"{item}- a test that would be good to have,\n", 1)
    assert sent_back_for_something_else(widened) == [
        "a test that would be good to have,"]


STILL_FAILS = "What fails a verdict fails it there as on any other verification"
STILL_FAILS_SAYS = (
    "that list bounds what a passing verdict sends back, and never what makes "
    "a verdict fail",
)
A_GAP_IN_THE_TESTS = "A gap in the tests you first notice there"
A_GAP_SAYS = (
    "where the code is right and no acceptance criterion asks for the test",
    "neither fails the verdict nor sends the story back",
    "name it to be listed",
)
ANYTHING_ELSE = "Anything else you first notice there is named to be listed"
ANYTHING_ELSE_SAYS = ("or to be filed where it is worth a story of its own",)


@EACH_VERIFIER
def test_what_is_first_noticed_after_a_pass_is_listed_or_filed(prompt: Path):
    """What fails a verdict still fails it there. A gap in the tests first
    noticed there goes nowhere but the list, and so does anything else not
    worth a story of its own."""
    said = paragraph_containing(conftest.prompt_as_given(prompt), STILL_FAILS)
    assert unsaid(sentence_carrying(said, STILL_FAILS), STILL_FAILS_SAYS) == [], said
    assert unsaid(sentence_carrying(said, A_GAP_IN_THE_TESTS), A_GAP_SAYS) == [], said
    assert unsaid(sentence_carrying(said, ANYTHING_ELSE), ANYTHING_ELSE_SAYS) == [], said


NAMED_WITHOUT = "A finding is named without sending the story back by an entry of"


@EACH_VERIFIER
def test_the_verifier_is_told_how_to_name_a_finding_to_be_left(prompt: Path):
    """The entry that does it is named with each field the accounting reads
    off it, and what each way of writing it comes to: listed where it drops
    the finding, filed where it classifies it, and neither where it does
    neither. The fields are the coordinator's own names for them."""
    said = paragraph_containing(conftest.prompt_as_given(prompt), NAMED_WITHOUT)
    assert unsaid(said, (
        "declined_findings",
        f"the finding in full in `{story_inspection.RAISED_FIELD}`",
        f"the files it is about in `{story_inspection.RAISED_PATHS}`",
        "With words in not_worth_filing the finding is listed",
        "nothing is filed for it",
        f"With a `{story_inspection.CLASSIFICATION}` in place of that",
        "it is filed as a brief at the run's completion",
        "the report names it as one nothing can be filed for",
    )) == [], said


# ==========================================================================
# Nothing sends a false statement to another kind of finding
# ==========================================================================

VERDICT_SCHEMA = schema_validator.load_schema("verification-result")


def described(*path: str) -> str:
    node = VERDICT_SCHEMA
    for key in path:
        node = node[key]
    return flowed(node["description"])


@EACH_VERIFIER
def test_each_passage_on_where_a_fix_belongs_keeps_a_fix_to_the_words_correctable(
        prompt: Path):
    """The passages a verifier might follow instead of the one above: the one
    on a fix spanning files, the one on a routed finding outside the story's
    scope, and the one on a repairable finding that reaches outside it. Each
    gives a fix to the words alone to a correctable finding, whatever file it
    is in, and a fix that is not to the other kind."""
    text = conftest.prompt_as_given(prompt)
    bounds = paragraph_containing(text, CORRECTION_BOUNDS_PHRASE)
    assert unsaid(sentence_carrying(bounds, "The file does not decide it"), (
        "a fix to the words alone that spans files is recorded here",
        "one finding per file, each naming the same slug in `location`",
    )) == [], bounds
    assert "A fix that is not to the words alone and spans files is recorded " \
        "as repairable findings" in bounds, bounds

    default = paragraph_containing(text, DEFAULT_OPENING)
    assert unsaid(sentence_carrying(default, "out of scope is not a reason"), (
        "a routed finding whose fix is to the words alone is correctable "
        "whatever file it is in",
        "one whose fix is not and lives in a file the story did not declare "
        "is extended",
    )) == [], default

    outside = sentence_carrying(paragraph_containing(text, REPAIRABLE_PHRASE),
                                "may lie outside the story's declared scope")
    assert "changing its words alone would not put it right" in outside, outside


def test_the_verdict_schema_keeps_a_fix_to_the_words_correctable():
    """The same, in each description of the schema that says where such a fix
    belongs, which is injected into the same prompt."""
    raised = described("properties", "correctable_findings")
    assert unsaid(sentence_carrying(raised, "A statement the code contradicts"), (
        "is raised here in every file that makes it",
        "whatever file that is and whether or not the story declared it",
        "one finding per file, each naming the same slug in location",
    )) == [], raised

    repairable = ("properties", "repairable_findings", "items", "properties")
    assert "a file whose words alone are wrong needs none, being a correctable " \
        "finding" in described(*repairable, "path")
    assert "changing its words alone would not put it right" in described(
        *repairable, "scope_extension")

    reason = described("properties", "declined_findings", "items", "properties",
                       "reason")
    assert unsaid(sentence_carrying(reason, "only out of the story's declared scope"), (
        "correctable where changing the words alone makes it, whatever file "
        "they are in",
        "repairable with scope_extension where it does not",
    )) == [], reason
