"""story-237 validation: a copy of a declared value that a run brings into its
tests fails verification and goes back to the stage that owns the tests.

A test that compares a value declared somewhere else — a configured number,
the names a schema allows, the name a workflow gives an artifact — with a copy
of it typed into the test goes red whenever that value is changed on purpose,
though nothing is broken, and retyping the copy to match protects nothing.
This repository's testing standard forbade such a copy only for
configuration, and nothing in verification looked for one. This story widens
the standard to every declared value, gives the starter standard a new target
receives the same rule, tells the verifier under each workflow that a copy the
run brought in fails the verdict, and names the case in the routing table each
verifier is handed, so the retry reaches the stage that owns the tests.

The subjects, in the order the criteria state them:

  * **this repository's testing standard**, read as its stages receive it —
    through the assembler that renders the standards into their prompts —
    forbids holding any value declared outside a test to a typed copy, names
    every kind of declaration the rule covers, says what is not a copy and
    bounds the exception for a test whose subject is a text, says the word
    the program writes to report what happened is worked out by hand while a
    typed copy of the list of those words is a copy, keeps the guidance the
    rule carried and says a broken copy is rewritten rather than retyped;
  * **the starter testing standard**, read from a target this module
    initialises with the harness's own installer, carries the rule, bounds
    the same exception, says the same of outcome words, and names no
    language, toolchain or directory;
  * **each shipped verifier prompt** carries the statement that a copy the run
    brought in fails the verdict, with each claim the criteria give it, naming
    the category that owns a defect in a test, which a passage of the prompt's
    workflow layer says for its own workflow, taking what counts as a copy from
    the standards rather than restating it, and saying it has nothing to act on
    where the standards define no copy;
  * **each shipped workflow's routing table** names the case in the when of
    the category routing to the stage that owns the tests, and in no other.

Every absence asserted here sits beside a copy with the violation planted,
put back through the same reading:

  * "the added text names no language, toolchain or directory" beside the
    starter's rule and each prompt's statement, each with a stack token and a
    directory of this repository planted into a copy of the whole text, and
    beside the routes with the same planted into the when naming the case;
  * "the passage saying whose a copy is does not name the other kind of
    workflow's category" beside a copy of the prompt with those words planted
    into the passage;
  * "the prompt does not restate what is not a copy" beside a copy of the
    prompt with the standard's own first item planted into the statement;
  * "no other category's when names the case" beside the routes with the case
    planted into another category's when.

Every stage, category and directory is derived rather than named: the stage
owning the tests from each workflow's path restrictions, read through the
coordinator's own derivation of them; the categories from the workflow's
declared retry routes; the tests directory, the directories a text could name
and the directory holding the orchestration's constants from this
repository's configuration; and the language and toolchain tokens from the
harness's own declaration of them. The words checked for are the texts' own:
a text is the subject of each assertion here, and what it states is what is
held. Nothing here reads this repository's history or drives a run.

What cannot be tested is whether a verifier actually finds a copy and fails
the verdict. That is a judgement, the verifier's judgement is the safeguard
for it as for every other judgement about a test, and no test here reads
other tests for copies.
"""
from __future__ import annotations

import dataclasses
import functools
import posixpath
import re
from pathlib import Path

import pytest

import conftest
import context_assembler
import harness_config
import harness_source
import story_coordinator
import target_init
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    flowed,
    paragraph_containing,
    passages_about,
    sentences,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_planner_receives_the_standards import question_bullets, unsaid

REPO_ROOT = conftest.HARNESS_ROOT

#: The placeholder the assembler renders the testing standard under — the
#: text a stage is given as its testing standard.
TESTING_STANDARDS = "testing_standards"

#: The case, in the words the standard's rule and both routing tables use for
#: it, and the rule's opening, which finds the bullet stating it. Declared
#: here once: `test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it`
#: imports the opening, with the declared-value sentence's opening, the
#: declarations and the guidance declared below and the reader of the
#: standard, so it reads the standard as this module does.
CASE = "holds a value declared outside it to a typed copy"
COPY_RULE_OPENING = f"No test {CASE}"


# ==========================================================================
# Reading what this harness ships
# ==========================================================================


def repository_testing_standard() -> str:
    """This repository's testing standard as its stages receive it: rendered
    by the assembler from the standards directory the configuration names."""
    return context_assembler.standards_context(
        REPO_ROOT, conftest.repository_config())[TESTING_STANDARDS]


@pytest.fixture(scope="module")
def starter_standard(tmp_path_factory) -> str:
    """The testing standard a new target starts with: installed by the
    harness's own installer into a target built here and read back through
    the same assembler, so it is the text a new target's stages receive. It
    is checked to be a different text from this repository's own, so the two
    standards' assertions are about two texts."""
    target = tmp_path_factory.mktemp("initialised")
    assert target_init.initialize(target, harness_root=REPO_ROOT) == 0
    starter = context_assembler.standards_context(
        target, harness_config.load_config(target))[TESTING_STANDARDS]
    assert starter and starter != repository_testing_standard()
    return starter


def bullet_carrying(text: str, phrase: str) -> str:
    """The one dashed item of `text` carrying `phrase`, joined into one line:
    a rule is one bullet of a standard, so every claim about it is read from
    that bullet rather than from wherever else the phrase might turn up."""
    (found,) = [one for one in question_bullets(text) if phrase in one]
    return found


def constants_directory() -> str:
    """The source directory holding the orchestration's constants, as the
    configuration names it: the one the coordinator's own module lives in."""
    home = Path(story_coordinator.__file__).resolve().parent
    (named,) = [one for one in conftest.repository_config()["source_dirs"]
                if (REPO_ROOT / one).resolve() == home]
    return named


def repository_directories() -> list[str]:
    """Every directory of this repository a text could name: each the
    configuration names as a value, and each the harness declares as its own
    source, written as a path ending in a slash — the form that makes a
    directory a path rather than a word, as the harness's own layout rule
    reads one."""
    named = {one.rstrip("/") for one in harness_source.HARNESS_SOURCE_DIRS}
    for value in conftest.repository_config().values():
        for one in value if isinstance(value, list) else [value]:
            if (isinstance(one, str) and one.strip("/.")
                    and (REPO_ROOT / one).is_dir()):
                named.add(one.rstrip("/"))
    return sorted(f"{one}/" for one in named)


#: What may precede a directory for the text to be naming that directory
#: rather than a longer path ending in the same name.
DIRECTORY_BOUNDARY = r"(?<![A-Za-z0-9_./-])"


def stack_and_directory_problems(text: str) -> list[str]:
    """Each language or toolchain token, test-layout path and directory of
    this repository that `text` names. Empty for a text worded for any
    target. The tokens and layout paths are matched by the harness's own
    patterns over its own declaration of them, so this reading and the
    harness's scan cannot disagree about what a stack token is."""
    found = [match.group(0)
             for pattern in (harness_source.STACK_PATTERN,
                             harness_source.LAYOUT_PATTERN)
             for match in pattern.finditer(text)]
    found += [directory for directory in repository_directories()
              if re.search(DIRECTORY_BOUNDARY + re.escape(directory), text)]
    return found


def planted(text: str, phrase: str, addition: str) -> str:
    """A copy of the whole of `text` with `addition` written immediately
    before the one place `phrase` occurs, matched across the line breaks the
    file wraps it at, and everything else byte for byte what it was."""
    wrapped = re.compile(r"\s+".join(re.escape(word) for word in phrase.split()))
    found = list(wrapped.finditer(text))
    assert len(found) == 1, (phrase, len(found))
    at = found[0].start()
    return f"{text[:at]}{addition} {text[at:]}"


def a_violation() -> tuple[str, str]:
    """A stack token and a directory of this repository, each taken from where
    it is declared, for a control to plant."""
    return harness_source.STACK_TOKENS[0], repository_directories()[0]


# ==========================================================================
# The workflows, the stage owning the tests and the verifier prompts
# ==========================================================================


def a_path_in_the_tests_directory() -> str:
    """A file under the tests directory this repository configures — where a
    test a run wrote would be."""
    return posixpath.join(conftest.repository_config()["tests_dir"], "a-test")


def stages_free_to_change_a_test(stages: list[dict]) -> list[dict]:
    """Among the stages that write the work — every stage but the one whose
    verdict routes the retry — those the workflow's restrictions leave free to
    change a test, in declared order. Read off the declared restrictions
    through the coordinator's own derivation of them, so no stage is named.
    `tests/test_which_tests_are_not_needed_is_the_standards_to_say.py` reads
    the stages that write tests through this, so the two modules cannot
    disagree about which those are."""
    path = a_path_in_the_tests_directory()
    judging = {route.declared_by
               for route in context_assembler.retry_routes(stages)}
    return [stage for stage in stages
            if stage["name"] not in judging
            and not any(restriction.governs_modifications
                        and restriction.governs(path)
                        for restriction
                        in story_coordinator.restrictions_on(stage))]


def stage_owning_the_tests(stages: list[dict]) -> tuple[str, bool]:
    """The stage a copy in the tests goes back to, and whether its work is
    validation alone.

    Of the stages free to change a test, the one confined to the tests
    directory where the workflow declares one, and otherwise the single stage
    left, which then changes the code and the tests alike.
    """
    path = a_path_in_the_tests_directory()
    writers = stages_free_to_change_a_test(stages)
    confined = [stage for stage in writers
                if any(restriction.sense == story_coordinator.CONFINEMENT
                       and not restriction.governs(path)
                       for restriction
                       in story_coordinator.restrictions_on(stage))]
    (owner,) = confined or writers
    return owner["name"], bool(confined)


@dataclasses.dataclass(frozen=True)
class Judged:
    """One shipped workflow as this module reads it: the prompt of the stage
    whose verdict routes a retry, the retry routes it declares, the stage
    owning its tests, and whether that stage's work is validation alone."""

    prompt: str
    text: str
    routes: tuple
    owner: str
    validating: bool


@functools.cache
def shipped_judging() -> dict[str, Judged]:
    """Each shipped workflow, by name, loaded the way a run of this repository
    loads it."""
    found = {}
    for name in harness_config.workflow_names(REPO_ROOT):
        stages = conftest.shipped_workflow(name=name)["stages"]
        routes = tuple(context_assembler.retry_routes(stages))
        (judge,) = {route.declared_by for route in routes}
        (prompt,) = [stage["prompt"] for stage in stages
                     if stage["name"] == judge]
        owner, validating = stage_owning_the_tests(stages)
        found[name] = Judged(prompt,
                             conftest.prompt_as_given(prompt),
                             routes, owner, validating)
    return found


WORKFLOWS = harness_config.workflow_names(REPO_ROOT)

# The premise every test parametrized over WORKFLOWS rests on, checked here
# because an empty parametrization never calls `shipped_judging`: there is a
# shipped workflow to read, and each one's judging prompt is a text of its own
# rather than one prompt read twice.
assert WORKFLOWS, "this repository ships no workflow, so no prompt is read"
assert set(shipped_judging()) == set(WORKFLOWS), shipped_judging()
assert len({judged.prompt for judged in shipped_judging().values()}) \
    == len(WORKFLOWS), {name: judged.prompt
                        for name, judged in shipped_judging().items()}
assert all(judged.text.strip() for judged in shipped_judging().values())


def category_owning_the_tests(judged: Judged) -> str:
    """The category whose route enters at the stage owning the tests."""
    (category,) = [route.category for route in judged.routes
                   if route.stage == judged.owner]
    return category


def categories_naming_the_case(routes) -> list[str]:
    """The categories whose when names a test holding a declared value to a
    typed copy, in declared order."""
    return [route.category for route in routes if CASE in route.when]


#: What finds the statement in a verifier prompt: what the verifier is told
#: to read every test for.
STATEMENT = "for a value copied from where it is declared"


def copy_statement(text: str) -> str:
    """The one paragraph of a verifier prompt stating the rule on copies."""
    return paragraph_containing(text, STATEMENT)


# ==========================================================================
# This repository's testing standard
# ==========================================================================

#: The sentences of the rule each criterion reads, by their opening words, and
#: what each must say.
DECLARED_VALUE = "A declared value is"
ANY_VALUE = "any number, name, key or command, or list of them"
DECLARATIONS = ("a schema", "a workflow definition", "the configuration",
                "a prompt", "a standards document")
A_CONSTANT_IN = "a constant in"
A_COPY = "A copy is"
COMPARED = "compared with the declaration or with output"
NOT_A_COPY = "What is not a copy"
NOT_COPIES = (
    "input a test supplies itself",
    "a result the test works out by hand for that input",
    "a digest held fixed because every key already filed was built the same way",
    "a test whose subject is a text, checking what that text states",
)
GUIDANCE = {
    "reads the value from where it is declared": (
        "supplies its own in a fixture",
        "asserts the behaviour the value governs"),
    "against an older revision of itself": (
        "the revisions of the story that made it",
        "never to the current file"),
    "A copy a change breaks": (
        "rewritten to accept any value",
        "never retyped to the new one"),
}


def copy_rule(standard: str) -> str:
    """The bullet of the testing standard stating the rule on copies."""
    return bullet_carrying(standard, COPY_RULE_OPENING)


def test_the_standard_forbids_a_typed_copy_of_any_declared_value():
    """The first criterion: the rule opens by forbidding a test to hold any
    value declared outside it to a typed copy, says a declared value is any
    number, name, key or command, or list of them, that a schema, a workflow
    definition, the configuration, a prompt, a standards document or a
    constant in the orchestration's directory declares — not configuration
    alone — and says a copy is compared with the declaration or with output
    it governs."""
    rule = copy_rule(repository_testing_standard())
    assert rule.startswith(COPY_RULE_OPENING), rule
    declared = sentence_carrying(rule, DECLARED_VALUE)
    assert ANY_VALUE in declared, declared
    for declaration in DECLARATIONS:
        assert declaration in declared, (declaration, declared)
    assert re.search(re.escape(A_CONSTANT_IN) + r"\W+"
                     + re.escape(constants_directory()), declared), declared
    assert COMPARED in sentence_carrying(rule, A_COPY)


def test_the_standard_says_what_is_not_a_copy():
    """The second criterion: input a test supplies itself, a result it works
    out by hand for that input, a digest held fixed because every key already
    filed was built the same way, and a test whose subject is a text checking
    what that text states are each named as not a copy, in the rule itself."""
    listed = sentence_carrying(copy_rule(repository_testing_standard()),
                               NOT_A_COPY)
    for item in NOT_COPIES:
        assert item in listed, (item, listed)


#: The limit on the last thing the rule says is not a copy — a test whose
#: subject is a text — by the words that find it, and what it must say: a
#: value a declaration holds stays a declared value, and a typed copy of it
#: stays a copy, even where the declaring file is the test's subject.
TEXT_SUBJECT_LIMIT = "even where the file declaring it is the test's subject"
LIMIT_CLAIMS = (
    "That last is about what a text says in words",
    "a number, name, key or command a declaration holds",
    "stays a declared value",
    TEXT_SUBJECT_LIMIT,
    "a test holding it to a typed copy holds a copy",
)


def limit_on_the_text_subject(rule: str, listing: str) -> str:
    """The sentence of `rule` immediately after the one carrying `listing`,
    the list of what is not a copy. "That last" names the list's last item
    only where it follows the list directly, so the limit is read from there
    and from nowhere else in the rule."""
    walked = sentences(rule)
    (at,) = [index for index, one in enumerate(walked) if listing in one]
    assert at + 1 < len(walked), walked
    return walked[at + 1]


def test_the_standard_limits_the_text_subject_exception_to_what_a_text_says():
    """The exception for a test whose subject is a text is bounded: the list
    of what is not a copy ends with that item, and the sentence after it says
    the exception is about what a text says in words — a number, name, key or
    command a declaration holds stays a declared value even where the file
    declaring it is the test's subject, and a typed copy of it is a copy.
    Without that sentence a test holding a schema's allowed names to a typed
    list could call the schema its subject; a rule without it follows the
    list with the sentence on a broken copy, which makes none of these
    claims."""
    rule = copy_rule(repository_testing_standard())
    assert what_is_not_a_copy(repository_testing_standard())[-1] \
        == NOT_COPIES[-1]
    limit = limit_on_the_text_subject(rule, NOT_A_COPY)
    assert unsaid(limit, LIMIT_CLAIMS) == [], limit


def test_the_standard_keeps_its_guidance_and_says_a_broken_copy_is_rewritten():
    """The third criterion: the rule still says to read the value where it is
    declared or supply one's own in a fixture and assert the behaviour it
    governs, still holds a comparison against an older revision to the story
    that made the change and never to the current file, and says a copy a
    change breaks is rewritten to accept any value, never retyped."""
    rule = copy_rule(repository_testing_standard())
    for opening, claims in GUIDANCE.items():
        stated = sentence_carrying(rule, opening)
        for claim in claims:
            assert claim in stated, (claim, stated)


#: The sentence on outcome words, by the words that find it in either
#: standard, and what it must say there: the word the program writes to report
#: what happened, named by a test for its own input, is a result worked out by
#: hand even where a declaration lists the words that field may hold, while a
#: test holding that list itself to a typed copy holds a copy. The two
#: standards word the rest of the sentence each in its own register, so the
#: claims are the words both carry.
OUTCOME_WORDS = "writes to report what happened"
OUTCOME_CLAIMS = (
    OUTCOME_WORDS,
    "out by hand",
    "the one its own input produces",
    "lists the words that field may hold",
    "a test holding that list itself to a typed copy holds a copy",
)


def test_the_standard_says_an_outcome_word_is_worked_out_by_hand():
    """The rule on copies says the word the program writes to report what
    happened is a result the test works out by hand when it names the one its
    own input produces, even where a schema lists the words that field may
    hold, and that a test holding that list itself to a typed copy holds a
    copy."""
    stated = sentence_carrying(copy_rule(repository_testing_standard()),
                               OUTCOME_WORDS)
    assert unsaid(stated, OUTCOME_CLAIMS) == [], stated


# ==========================================================================
# The starter testing standard a new target receives
# ==========================================================================

#: The starter's rule, by the words that find it, and what it must say beside
#: them: that a test reads the value rather than holding it to a typed copy.
STARTER_RULE = "reads a value from where it is declared"
STARTER_CLAIMS = ("rather than holding it to", "copy", "typed")


def starter_rule(starter: str) -> str:
    """The bullet of the starter standard stating the rule on copies."""
    return bullet_carrying(starter, STARTER_RULE)


def test_the_starter_standard_carries_the_rule(starter_standard):
    """The fourth criterion, first half: the standard a new target is given
    says a test reads a value from where it is declared rather than holding it
    to a typed copy."""
    stated = sentence_carrying(starter_rule(starter_standard), STARTER_RULE)
    for claim in STARTER_CLAIMS:
        assert claim in stated, (claim, stated)


#: The sentence of the starter's rule listing what is not a copy, by the words
#: closing it, and the item that list ends with — the one the limit bounds.
STARTER_NOT_COPIES = "are not copies"
STARTER_TEXT_SUBJECT = "a test whose subject is a text checking what that text states"


def test_the_starter_standard_limits_the_text_subject_exception_too(
        starter_standard):
    """The starter's rule bounds the same exception in the same terms: its
    list of what is not a copy ends with a test whose subject is a text, and
    the sentence after it says a value a declaration holds stays a declared
    value, and a typed copy of it a copy, even where the declaring file is the
    test's subject. A starter rule without the limit follows the list with
    the sentence on a broken copy, which makes none of these claims."""
    rule = starter_rule(starter_standard)
    listing = sentence_carrying(rule, STARTER_NOT_COPIES)
    assert f"and {STARTER_TEXT_SUBJECT} {STARTER_NOT_COPIES}" in listing, \
        listing
    limit = limit_on_the_text_subject(rule, STARTER_NOT_COPIES)
    assert unsaid(limit, LIMIT_CLAIMS) == [], limit


def test_the_starter_standard_says_an_outcome_word_is_worked_out_by_hand(
        starter_standard):
    """The starter's rule says the same of outcome words: the word the code
    under test writes to report what happened is a result worked out by hand
    when the test names the one its own input produces, even where a
    declaration lists the words that field may hold, and a test holding that
    list itself to a typed copy holds a copy."""
    stated = sentence_carrying(starter_rule(starter_standard), OUTCOME_WORDS)
    assert unsaid(stated, OUTCOME_CLAIMS) == [], stated


def test_the_starter_rule_names_no_language_toolchain_or_directory(
        starter_standard):
    """The fourth criterion, second half, an absence: the starter's rule names
    no language, no toolchain, no test-layout path and no directory of this
    repository. Its control plants a stack token and a directory into a copy
    of the whole installed standard and puts it back through the same
    reading, which reports both."""
    assert stack_and_directory_problems(starter_rule(starter_standard)) == []

    token, directory = a_violation()
    copy = planted(starter_standard, STARTER_RULE, f"{token} under {directory}")
    reported = stack_and_directory_problems(starter_rule(copy))
    assert token in reported, reported
    assert directory in reported, reported


# ==========================================================================
# The verifier prompts
# ==========================================================================

#: What the statement must say, one tuple per criterion. Each entry is a
#: claim the statement makes rather than a way of spelling it.
READS_AND_FAILS = (
    "Read every test this run wrote or changed",
    STATEMENT,
    "is the repository standards' to say",
    "rather than from anything here",
    "A copy the run's change brought in",
    "a new one, or an existing one the change edited",
    "fails the verdict",
    "a retry recommended",
    "naming the category that",
)
WHOEVER_FOUND_IT = (
    "whether you found the copy yourself or the pre-stage inspection routed it",
    "Only evidence that the value is not a copy keeps the verdict from failing",
    "not declined on any other ground",
    "not dropped as not worth filing",
    "not passed with a finding recorded",
)
LEFT_ALONE = (
    "neither added nor edited",
    "is not this rule's to act on",
)
EVERY_VERIFICATION = (
    "whichever attempt or pass",
    "on every verification of this run",
    "one a correction or repair pass returned to",
    "one following a retry",
)

#: How the statement names the category a copy goes to. Under a workflow
#: declaring a stage confined to the tests directory, it is the category owning
#: a defect in the tests themselves; under one declaring none, the category
#: owning the code, because there the stage that changes the code changes the
#: tests.
OWNS_THE_TESTS = "that owns a defect in the tests themselves"
OWNS_THE_CODE = "that owns the code"


#: How the statement itself names that category, whichever workflow the
#: prompt is of, and what finds, in a prompt's workflow layer, the passage
#: saying which category that is there.
A_DEFECT_IN_A_TEST = "retry_target naming the category that owns a defect in a test"
OF_A_COPY = "a copied value"


def owner_words(judged: Judged) -> tuple[str, str]:
    """The words naming the category this workflow routes a copy to, and the
    words the other kind of workflow uses, which this one's must not."""
    if judged.validating:
        return OWNS_THE_TESTS, OWNS_THE_CODE
    return OWNS_THE_CODE, OWNS_THE_TESTS


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_statement_reads_every_test_and_fails_a_copy_the_run_brought_in(
        name):
    """The fifth criterion: the verifier reads every test the run wrote or
    changed for a value copied from where it is declared, takes what counts as
    a copy from the repository standards, and fails the verdict on a copy the
    run's change brought in — a new one or an existing one the change edited —
    with a retry naming the category that owns it."""
    statement = copy_statement(shipped_judging()[name].text)
    assert unsaid(statement, READS_AND_FAILS) == [], statement


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_statement_holds_whoever_found_the_copy_and_only_evidence_keeps_it(
        name):
    """The sixth criterion: a copy fails the verdict whether the verifier found
    it or the pre-stage inspection routed it, and only evidence that it is not
    a copy keeps the verdict from failing — it is not declined on another
    ground, dropped as not worth filing, or passed with a finding recorded."""
    statement = copy_statement(shipped_judging()[name].text)
    assert unsaid(statement, WHOEVER_FOUND_IT) == [], statement


@pytest.mark.parametrize("name", WORKFLOWS)
def test_a_copy_the_change_neither_added_nor_edited_is_left_alone(name):
    """The seventh criterion: a copy the run's change neither added nor edited
    is not this rule's to act on."""
    statement = copy_statement(shipped_judging()[name].text)
    assert unsaid(statement, LEFT_ALONE) == [], statement


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_statement_holds_on_every_verification_and_every_pass(name):
    """The eighth criterion: the statement holds for tests written or changed
    in any attempt or pass, and on every verification of the run — including
    one a correction or repair pass returned to and one following a retry."""
    statement = copy_statement(shipped_judging()[name].text)
    assert unsaid(statement, EVERY_VERIFICATION) == [], statement


#: The sentence of the statement for a target whose standards define no copy,
#: by the words that find it, and what it must say; and the words closing the
#: sentence it follows, which hands the definition to the standards.
NO_DEFINITION = "or none are injected"
NOTHING_TO_ACT_ON = (
    "Where those standards say nothing about such a copy",
    NO_DEFINITION,
    "nothing is a copy under this paragraph",
    "it has nothing to act on",
)
FROM_THE_STANDARDS = "rather than from anything here"


@pytest.mark.parametrize("name", WORKFLOWS)
def test_where_the_standards_define_no_copy_the_statement_has_nothing_to_act_on(
        name):
    """Since the statement takes what counts as a copy from the standards, it
    says what holds where they give it nothing: where the standards say
    nothing about such a copy, or none are injected, nothing is a copy under
    the statement and it has nothing to act on. Said in the sentence directly
    after the one handing the definition to the standards, which is what
    "those standards" refers back to. A statement without it — this story's
    first attempt — has no sentence carrying these words."""
    walked = sentences(copy_statement(shipped_judging()[name].text))
    (at,) = [index for index, one in enumerate(walked) if NO_DEFINITION in one]
    assert unsaid(walked[at], NOTHING_TO_ACT_ON) == [], walked[at]
    assert at > 0 and FROM_THE_STANDARDS in walked[at - 1], walked[at - 1]


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_statement_names_the_category_its_own_workflow_routes_a_copy_to(
        name):
    """The fifth criterion's last clause: the statement sends a copy to the
    category owning a defect in a test, and the workflow layer says which that
    is, of a copied value among others — the one owning a defect in the tests
    themselves under a workflow declaring a stage confined to the tests
    directory, and the one owning the code under one declaring none — and not
    the other. The absence has its control: the other words planted into a copy
    of the whole prompt are found by the same reading."""
    judged = shipped_judging()[name]
    assert A_DEFECT_IN_A_TEST in copy_statement(judged.text)
    own, other = owner_words(judged)
    (passage,) = passages_about(judged.text, OF_A_COPY)
    assert own in passage, passage
    assert other not in passage, passage

    copy = planted(judged.text, OF_A_COPY, other)
    assert other in passages_about(copy, OF_A_COPY)[0]


def what_is_not_a_copy(standard: str) -> list[str]:
    """The items the standard's rule lists as not a copy, each in the
    standard's own words — so what a prompt must not restate is read from
    the definition rather than written here a second time."""
    listed = sentence_carrying(copy_rule(standard), NOT_A_COPY)
    items = listed.split(":", 1)[1].strip().rstrip(".").split(";")
    return [re.sub(r"^and\s+", "", item.strip()) for item in items]


def restated(text: str, items: list[str]) -> list[str]:
    """The items of the standard's definition `text` carries."""
    whole = flowed(text).lower()
    return [item for item in items if item.lower() in whole]


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_prompt_takes_what_counts_as_a_copy_from_the_standards(name):
    """The constraint that the prompts point at the standards for what counts
    as a copy rather than defining it a second time: no item of the
    standard's list of what is not a copy appears in the prompt. The control
    plants the standard's own first item into a copy of the whole prompt's
    statement, and the same reading reports it."""
    items = what_is_not_a_copy(repository_testing_standard())
    assert len(items) > 1, items
    text = shipped_judging()[name].text
    assert restated(text, items) == []

    copy = planted(text, LEFT_ALONE[0], items[0])
    assert restated(copy, items) == [items[0]]


#: What the refactor verifier's passage says of a defect in a test: a test
#: that no longer checks what it checked, and one holding a copied value, are
#: each a defect in the change that edited or wrote it.
NO_LONGER_CHECKS = "no longer checks what it checked before"
TESTS_AS_SUCH = "each a defect in the change that edited or wrote it"


def test_where_the_code_changing_stage_owns_the_tests_a_copy_is_a_defect_in_the_change():
    """Under a workflow declaring no stage confined to the tests directory, the
    passage saying whose a copy is says why: such a test is a defect in the
    change that edited or wrote it, as one that no longer checks what it
    checked is."""
    found = [judged for judged in shipped_judging().values()
             if not judged.validating]
    assert found, "no shipped workflow leaves its tests to the stage changing the code"
    for judged in found:
        (passage,) = passages_about(judged.text, OF_A_COPY)
        assert NO_LONGER_CHECKS in passage, passage
        assert TESTS_AS_SUCH in passage, passage


# ==========================================================================
# The routing tables
# ==========================================================================


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_routing_table_names_the_case_where_the_prompt_routes_a_copy(name):
    """The ninth criterion: the when of the category routing to the stage that
    owns the tests — the category the prompt's words above name — names a test
    that holds a value declared outside it to a typed copy, and no other
    category's when does. The absence has its control: the case planted into
    another category's when is reported by the same reading."""
    judged = shipped_judging()[name]
    expected = category_owning_the_tests(judged)
    assert categories_naming_the_case(judged.routes) == [expected]

    (other, *_) = [route for route in judged.routes
                   if route.category != expected]
    widened = [dataclasses.replace(route, when=f"{route.when}, or a test that "
                                               f"{CASE}")
               if route is other else route
               for route in judged.routes]
    assert categories_naming_the_case(widened) != [expected]
    assert other.category in categories_naming_the_case(widened)


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_added_text_names_no_language_toolchain_or_directory(name):
    """The constraint on what was added to the shipped prompts and workflows,
    an absence: the statement and the when naming the case name no language,
    no toolchain, no test-layout path and no directory of this repository.
    Each has its control — a stack token and a directory planted into a copy
    of the whole prompt, and into the when, are reported by the same
    readings."""
    judged = shipped_judging()[name]
    assert stack_and_directory_problems(copy_statement(judged.text)) == []
    naming = [route for route in judged.routes if CASE in route.when]
    assert naming, judged.routes
    for route in naming:
        assert stack_and_directory_problems(route.when) == [], route

    token, directory = a_violation()
    copy = planted(judged.text, LEFT_ALONE[0], f"{token} under {directory}")
    reported = stack_and_directory_problems(copy_statement(copy))
    assert token in reported and directory in reported, reported

    widened = [dataclasses.replace(route, when=f"{route.when} {token} under "
                                               f"{directory}")
               for route in naming]
    for route in widened:
        reported = stack_and_directory_problems(route.when)
        assert token in reported and directory in reported, reported
