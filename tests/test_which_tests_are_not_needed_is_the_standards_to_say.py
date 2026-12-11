"""story-247 validation: the testing standard says which tests are not needed,
and every stage that writes or judges tests reads it there.

The suite had grown tests that no longer earn their place, and nothing said
so: the standard said only that tests must not be weakened, so nobody could
tell whether removing one was allowed, and the same gap stood between the rule
that a broken copy of a declared value is rewritten to accept any value and
the rule against loosening a test. This story writes the criteria for a test
that is not needed, what stays however it looks, and one account of what is
and is not weakening into this repository's testing standard and into the
starter a new target receives, and points every stage that writes or judges
tests at them rather than giving each a copy.

The subjects, in the order the criteria state them:

  * **this repository's testing standard**, read as its stages receive it —
    through the assembler — states the criteria, what stays, and the account
    of weakening beside the two rules it reconciles, says what holds the
    line on the inconclusive route under a workflow that takes no census,
    bars from removal only a test the suite held before the run, and has the
    run take out a test it wrote itself that is not needed. Since story-309
    the account lets a verification of a run that passed ask for the removal
    of a test the story's own change made so, beside a story's own call, and
    leaves a test of the run's own making where it is when a verification first
    notices it after a pass returned to it;
  * **the starter testing standard**, read from a target initialised here by
    the harness's own installer, states the same, the bar on removal and the
    run's own test included, and names no language, toolchain or directory;
  * **each prompt of a stage that writes or judges tests** — every stage of a
    shipped workflow left free to change a test, the stage whose verdict
    routes each workflow's retries, and the Inspector — points at the
    standards the run injects into it for what makes a test not needed, and
    restates none of the criteria; and no schema and no module of the
    orchestration holds them either;
  * **the tester's prompt** writes no standing guard for removed wording,
    reconciles its bar on deleting tests, and records every removal on every
    entry with the criterion it meets;
  * **the prompt of the stage owning the tests**, under every workflow, has
    it take out a test the run itself wrote that a verification sends back
    as not needed, its bar on removal reaching only a test the suite held
    before this run;
  * **the implementers' and the refactor verifier's prompts** say a broken
    copy rewritten to accept any value is carried across, not weakened;
  * **each verifier prompt** carries the paragraph on a test that is not
    needed, directly after the one on copies, routed to the category owning a
    defect in a test, which the prompt's workflow layer gives to the stage
    owning the tests there, and fails a removal that layer does not accept.
    Since story-309 what is done about such a test turns on what made it one
    and on when it is first noticed, and those the run may not remove go in one
    finding raised only to be filed;
  * **each shipped workflow's statement of the work it applies to**, which
    every proposer chooses a workflow by, turns work removing existing tests
    away where its verifier fails every removal, and claims it where its
    verifier accepts a removal the story called for;
  * **the Inspector's prompt** names a test that is not needed among the
    defects in the validation it reports, and leaves its removal to a story,
    or to the run whose change made the test so.

Story-281 added a sixth criterion, that a test is not needed when it checks
the wording of documentation prose, to both standards, and this module holds
it there as their stages receive it: as one more entry of the same list, so
the reading the restatement checks use refuses a list that loses or merges
it; what documentation prose is, in the sentence directly after the list, and
what it is not; what checking its wording is, and that its truth is the
judging stage's to establish; which checks of it are not checks of its
wording; and, directly after the sentence keeping the only test that would
fail if a behaviour broke, that what documentation prose says is not a
behaviour in that sense. What the writing guidance says of a count no test
may hold is held where that guidance is the subject, in
`tests/test_a_question_to_the_developer_is_about_consequences.py`.

Every absence asserted here sits beside a copy with the violation planted,
put back through the same reading:

  * "no prompt restates the criteria" and "no prompt writing tests restates
    what is not a copy" beside a copy of the prompt with the standard's own
    first item planted into it;
  * "no schema and no orchestration module restates the criteria" beside a
    schema and a module source with the first criterion planted into each;
  * "the added text names no language, toolchain or directory" beside a copy
    of each text with a stack token and a directory of this repository
    planted into it;
  * "a verifier's workflow layer does not give a test that is not needed to
    the other kind of workflow's category" beside a copy with those words
    planted into the passage.

Every stage, prompt, category, field and record name is derived rather than
named: the stages from each shipped workflow's path restrictions and retry
routes, read through the copy-rule module's derivation of them, and which
workflow's statement must claim or turn away work removing tests from the
same derivation rather than from its name; the
Inspector's prompt from the module that renders it; the list of removed tests
and the record carrying it from the coordinator's declaration and the shipped
schema the validating stage's record is held to; the placeholders the
standards arrive under from the assembler. The words checked for are the
texts' own: a text is the subject of each assertion here, and what it states
is what is held. Nothing here reads this repository's history or drives a
run.

What cannot be tested is whether a stage acts on what it is told: whether a
verifier finds a test that is not needed, or whether the stage judging a run
reads every edit to a test for a loosened assertion, as the standard says it
does. Those are judgements, and the verifier's judgement is the safeguard for
them.
"""
from __future__ import annotations

import dataclasses
import functools
import json
import re
from copy import deepcopy
from pathlib import Path

import pytest

import conftest
import context_assembler
import inspection
import schema_validator
import story_coordinator
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    flowed,
    paragraph_containing,
    paragraphs,
    passages_about,
    sentences,
)
from test_a_small_finding_is_repaired_or_dropped_never_filed import (
    sentence_carrying,
)
from test_a_test_copying_a_declared_value_fails_verification import (  # noqa: F401 - starter_standard is a fixture used by name
    COPY_RULE_OPENING,
    OF_A_COPY,
    STARTER_RULE,
    STATEMENT,
    WORKFLOWS,
    Judged,
    a_violation,
    bullet_carrying,
    owner_words,
    planted,
    repository_testing_standard,
    restated,
    shipped_judging,
    stack_and_directory_problems,
    stages_free_to_change_a_test,
    starter_standard,
    what_is_not_a_copy,
)
from test_planner_receives_the_standards import question_bullets, unsaid

REPO_ROOT = conftest.HARNESS_ROOT


# ==========================================================================
# The standards, as their stages receive them
# ==========================================================================

#: The bullets this story writes, each by the words that find it.
#: The rule against weakening, reconciled: it hands what it forbids to the
#: account below rather than stating it a second time.
WEAKENING_RULE = "What that forbids and what it does not is the account of weakening below"
WEAKENING_RULE_CLAIMS = (
    "to get a run through",
    WEAKENING_RULE,
    "which is the one statement of it",
)

#: The account of weakening.
ACCOUNT = "Removing, skipping or loosening a test of behaviour the change keeps"
ACCOUNT_CLAIMS = (
    "which reconciles the two rules above",
    f"{ACCOUNT}, to get a run through, is weakening",
    "Removing a test that meets one of the criteria below for a test that is "
    "not needed is not weakening",
    "where a story the developer planned and approved to remove it calls for "
    "that removal",
    "where the story's own change is what made the test not needed",
    "the stages of the workflow the run is under may carry a removal",
    "a verification of the run that passed asks for it",
    "a run whose verification has passed has nothing left to get through",
    "Removal under those criteria never happens on a stage's own initiative",
    "that meets no criterion, is weakening",
    "Rewriting a copy that a change broke so that it accepts any value is not "
    "weakening",
)
#: The account's sentence telling a rewritten copy apart from a loosened
#: assertion, and what it must say: what the test still checks afterwards.
TELLS_APART = "What tells it apart from loosening an assertion"
TELLS_APART_CLAIMS = (
    "still asserts the behaviour the value governs",
    "still fails where that behaviour breaks",
    "stops checking a behaviour the change keeps",
)

#: The criteria for a test that is not needed, one row per criterion, each row
#: the claims that criterion makes; and every claim of them, in order.
CRITERIA = "A test is not needed when"
EACH_CRITERION = (
    ("only guards wording a past story already removed",
     "unless that wording is a rule an agent tends to drift back toward"),
    ("another test asserts the same behaviour at the same point and fails in "
     "every case this one does",),
    ("when it can no longer fail",),
    ("when it tests the behaviour of a test helper",),
    ("when it tests another test",
     "reading its source, running it, or checking what it asserts, names or "
     "holds"),
    ("when it checks the wording of documentation prose",),
)
CRITERIA_CLAIMS = tuple(claim for criterion in EACH_CRITERION
                        for claim in criterion)

#: What the sentences after the criteria say of documentation prose, each
#: sentence by the words that find it and the claims it must make. What the
#: two standards say alike is held here; what each says in its own way — the
#: repository's naming its readme and its docstrings, the starter's worded for
#: any target — is held by the fixture below.
DOCUMENTATION_PROSE = ("Documentation prose is prose that describes the "
                       "system to whoever reads it")
DOCUMENTATION_PROSE_CLAIMS = (
    "and the other documents",
    "a comment",
    "the usage text a command prints",
    "a reason or note a definition or configuration file carries for its "
    "reader",
)
NOT_DOCUMENTATION = "It is not what an agent is handed to act on"
NOT_DOCUMENTATION_CLAIMS = (
    "a prompt, a standard, a skill or a schema",
    "composes from what happened",
    "a message, a log line or a commit",
)
ITS_WORDING = ("To check its wording is to hold which words or sentences it "
               "carries or leaves out")
ITS_WORDING_CLAIMS = (
    "whether what it says is true is for the stage that judges",
    "that such a check is not a copy, under the rule on copies, does not make "
    "it needed",
)
NOT_ITS_WORDING = "is not checking its wording"
NOT_ITS_WORDING_CLAIMS = (
    "Checking that it carries no secret",
    "such as a token, a personal path or an account",
    "that a reference in it resolves",
    "such as a heading a message names, an anchor a link uses or a path a "
    "document names",
    "that a piece of it is present where a convention puts one",
    "nor is a scan that holds source, code and prose alike, to a rule about "
    "what that source may name",
)
#: What the same bullet says of a removal, and of a story removing wording.
REMOVED_ONLY_BY = "removed only where the account of weakening above says it may be"
REMOVAL_CLAIMS = (
    "A test that is not needed is not written",
    REMOVED_ONLY_BY,
    "by a run that records each test it removes with the criterion it meets",
)
NO_STANDING_GUARD = "a story that removes wording gets no standing test that the wording is gone"
NO_STANDING_GUARD_CLAIMS = (
    NO_STANDING_GUARD,
    "unless the wording is a rule an agent tends to drift back toward",
    "establishes the removal from the diff",
)

#: What stays however it looks.
STAYS = "stay however they look"
ONLY_THING_THAT_WOULD_FAIL = (
    "A test that is the only thing that would fail if a behaviour broke "
    "stays, however old it is")
#: The sentence beside it saying what documentation prose says is not a
#: behaviour in its sense, by the words that find it, and what it must say.
NOT_A_BEHAVIOUR = "What documentation prose says is not a behaviour in that sense"
NOT_A_BEHAVIOUR_CLAIMS = (
    NOT_A_BEHAVIOUR,
    "a test is not kept for being the only one that would fail if what that "
    "prose says changed",
)
STAYS_CLAIMS = (
    ONLY_THING_THAT_WOULD_FAIL,
    *NOT_A_BEHAVIOUR_CLAIMS,
    "A scan that enforces a written rule about how tests are written, across "
    "the whole suite, stays with its planted controls, wherever that rule is "
    "written",
    "A planted control stays where its check reads something the repository "
    "ships",
    "rather than only input the test built for itself",
)


@dataclasses.dataclass(frozen=True)
class Standard:
    """One testing standard as its stages receive it, the words finding its
    rule on copies — the copy-rule module's, for each standard — and the kinds
    of documentation prose it names in its own way: this repository's names
    its readme and its docstrings, and the starter, worded for any target,
    names a readme and the documentation written in the code."""

    text: str
    copy_rule: str
    prose_kinds: tuple[str, ...]


@pytest.fixture(params=["repository", "starter"])
def standard(request) -> Standard:
    """This repository's testing standard, rendered by the assembler, and the
    starter a new target receives, installed by the harness's own installer
    and read back through the same assembler."""
    if request.param == "repository":
        return Standard(repository_testing_standard(), COPY_RULE_OPENING,
                        ("the README", "a docstring or a comment"))
    return Standard(request.getfixturevalue("starter_standard"), STARTER_RULE,
                    ("a readme", "a comment or other documentation written in "
                     "the code"))


def bullet_index(text: str, phrase: str) -> int:
    """Where in the standard's bullets the one carrying `phrase` stands."""
    (found,) = [index for index, one in enumerate(question_bullets(text))
                if phrase in one]
    return found


def test_the_standard_states_when_a_test_is_not_needed(standard):
    """The first criterion, and the starter's half of the fifth: a test is not
    needed when it only guards wording a past story already removed — unless
    that wording is a rule an agent tends to drift back toward — when another
    test asserts the same behaviour at the same point and fails in every case
    this one does, when it can no longer fail, when it tests the behaviour of
    a test helper, since story-249 when it tests another test, reading its
    source, running it, or checking what it asserts, names or holds, and,
    since story-281, when it checks the wording of documentation prose. Said
    in one sentence of one bullet."""
    said = sentence_carrying(bullet_carrying(standard.text, CRITERIA), CRITERIA)
    assert said.startswith(CRITERIA), said
    assert unsaid(said, CRITERIA_CLAIMS) == [], said


def test_each_criterion_is_an_entry_of_its_own(standard):
    """Story-281's criterion is one more entry of the same list, in both
    standards, so a removal can be recorded under it in the standard's own
    words: the reading the restatement checks use splits the sentence into
    one entry per criterion, and refuses a list in which a criterion is
    missing, merged into another entry or split across two."""
    items = criteria_items(standard.text)
    assert len(items) == len(EACH_CRITERION), items


def documentation_sentences(standard: Standard) -> list[str]:
    """The sentences of the criteria bullet, from the one stating the
    criteria on."""
    walked = sentences(bullet_carrying(standard.text, CRITERIA))
    (at,) = [index for index, one in enumerate(walked)
             if one.startswith(CRITERIA)]
    return walked[at:]


def test_the_standard_says_what_documentation_prose_is_and_is_not(standard):
    """Directly after the sentence stating the criteria, the standard says
    what documentation prose is — prose describing the system to whoever
    reads it: the readme and the other documents kept for people to read, a
    comment and the like written in the code, the usage text a command
    prints, and a reason or note a definition or configuration file carries
    for its reader — and, in a sentence after it, what it is not: what an
    agent is handed to act on, and what the program composes from what
    happened."""
    walked = documentation_sentences(standard)
    assert len(walked) > 1 and walked[1].startswith(DOCUMENTATION_PROSE), walked
    assert unsaid(walked[1], DOCUMENTATION_PROSE_CLAIMS) == [], walked[1]
    assert unsaid(walked[1], standard.prose_kinds) == [], walked[1]

    bullet = bullet_carrying(standard.text, CRITERIA)
    not_it = sentence_carrying(bullet, NOT_DOCUMENTATION)
    assert not_it in walked[2:], walked
    assert unsaid(not_it, NOT_DOCUMENTATION_CLAIMS) == [], not_it


def test_the_standard_says_what_checking_its_wording_is(standard):
    """After what documentation prose is, the standard says that checking its
    wording is holding which words or sentences it carries or leaves out,
    that whether what it says is true is for the stage that judges to
    establish, and that such a check not being a copy under the rule on
    copies does not make it needed."""
    walked = documentation_sentences(standard)
    said = sentence_carrying(bullet_carrying(standard.text, CRITERIA),
                             ITS_WORDING)
    assert said in walked[2:], walked
    assert said.startswith(ITS_WORDING), said
    assert unsaid(said, ITS_WORDING_CLAIMS) == [], said


def test_the_standard_says_which_checks_of_it_are_not_checks_of_its_wording(
        standard):
    """After what documentation prose is, the standard says that checking it
    carries no secret, that a reference in it resolves, or that a piece of it
    is present where a convention puts one is not checking its wording, and
    neither is a scan holding source, code and prose alike, to a rule about
    what that source may name."""
    walked = documentation_sentences(standard)
    said = sentence_carrying(bullet_carrying(standard.text, CRITERIA),
                             NOT_ITS_WORDING)
    assert said in walked[2:], walked
    assert unsaid(said, NOT_ITS_WORDING_CLAIMS) == [], said


def test_the_standard_says_how_a_test_that_is_not_needed_is_removed(standard):
    """The same bullet says such a test is not written, and one the suite
    held before the run is removed only where the account of weakening says it
    may be, by a run
    which records each with the criterion it meets — so a story removing
    wording gets no standing test that it is gone, unless the wording is a
    rule agents drift back toward, because the judging stage establishes the
    removal from the diff."""
    bullet = bullet_carrying(standard.text, CRITERIA)
    assert unsaid(bullet, REMOVAL_CLAIMS) == [], bullet
    guard = sentence_carrying(bullet, NO_STANDING_GUARD)
    assert unsaid(guard, NO_STANDING_GUARD_CLAIMS) == [], guard


def test_the_standard_states_what_stays_however_it_looks(standard):
    """The second criterion, and the starter's half of the fifth: the only
    test that would fail if a behaviour broke stays however old it is; a scan
    enforcing a written rule about how tests are written across the whole
    suite stays with its planted controls wherever that rule is written; and a
    planted control stays where its check reads something the repository
    ships rather than only input the test built for itself. Since story-281,
    the sentence directly after the first says what documentation prose says
    is not a behaviour in its sense, so a test is not kept for being the only
    one that would fail if that prose changed."""
    bullet = bullet_carrying(standard.text, STAYS)
    assert unsaid(bullet, STAYS_CLAIMS) == [], bullet

    walked = sentences(bullet)
    (only,) = [index for index, one in enumerate(walked)
               if ONLY_THING_THAT_WOULD_FAIL in one]
    assert only + 1 < len(walked), walked
    assert walked[only + 1].startswith(NOT_A_BEHAVIOUR), walked


def test_the_standard_gives_one_account_of_weakening(standard):
    """The third criterion, and the starter's half of the fifth: removing,
    skipping or loosening a test of kept behaviour to get a run through is
    weakening; removing a test meeting a criterion where a planned, approved
    story calls for it, or where a verification of the run that passed asks for
    one the story's change made so, is not, and never happens on a stage's own
    initiative;
    rewriting a broken copy to accept any value is not, and the account says
    what tells that apart from loosening an assertion — what the test still
    checks afterwards. One bullet carries it, and the rule against weakening
    hands what it forbids to that bullet as the one statement of it."""
    account = bullet_carrying(standard.text, ACCOUNT)
    assert unsaid(account, ACCOUNT_CLAIMS) == [], account
    apart = sentence_carrying(account, TELLS_APART)
    assert unsaid(apart, TELLS_APART_CLAIMS) == [], apart

    rule = bullet_carrying(standard.text, WEAKENING_RULE)
    assert unsaid(rule, WEAKENING_RULE_CLAIMS) == [], rule


def test_the_account_sits_beside_the_two_rules_it_reconciles(standard):
    """The account says it reconciles "the two rules above", and the rule
    against weakening says the account is "below": so the account is the
    bullet directly after the rule on copies, which is directly after the
    rule against weakening — the reconciliation beside the copy rule, as the
    constraint asks, with the copy rule's own bullet left where it was. The
    account's "criteria below" and the stays' "criteria above" put the
    criteria between the account and what stays."""
    text = standard.text
    rule = bullet_index(text, WEAKENING_RULE)
    copy = bullet_index(text, standard.copy_rule)
    account = bullet_index(text, ACCOUNT)
    assert (copy, account) == (rule + 1, rule + 2)
    assert account < bullet_index(text, CRITERIA) < bullet_index(text, STAYS)


#: Whose tests the standard bars from removal: the account's sentence on a
#: removal nothing called for, by the words that find it, and the
#: test that sentence and the criteria bullet's bar each speak of.
UNCALLED = "with neither of those asking for it"
SUITE_HELD = "the suite held before the run"
UNCALLED_CLAIMS = (
    f"so a test {SUITE_HELD} that",
    UNCALLED,
    "that meets no criterion, is weakening",
)

#: The account's sentence on a test the run itself wrote, by the words that
#: find it, and what it must say.
THE_RUNS_OWN = "A test the run itself wrote is not one of those"
THE_RUNS_OWN_CLAIMS = (
    "where the criteria below say it is not needed",
    "the run takes it out",
    "which needs no call from its story",
    "is not weakening",
    "is not recorded as a removal",
)


def test_what_the_standard_bars_from_removal_is_a_test_the_suite_held(standard):
    """The prompts deferring to the standard have the stage owning the tests
    take out a test the run itself wrote that is not needed. So both places
    the standard bars a removal speak of a test the suite held before the run:
    the account's sentence calling a removal neither the story nor a
    verification that passed asked for, or one meeting no criterion, weakening;
    and the criteria bullet's saying a test is removed only where the account
    says it may be."""
    uncalled = sentence_carrying(bullet_carrying(standard.text, ACCOUNT),
                                 UNCALLED)
    assert unsaid(uncalled, UNCALLED_CLAIMS) == [], uncalled
    criteria = bullet_carrying(standard.text, CRITERIA)
    assert f"one {SUITE_HELD} is {REMOVED_ONLY_BY}" in criteria, criteria


def test_the_standard_has_the_run_take_out_a_test_it_wrote_that_is_not_needed(
        standard):
    """The sentence directly after the bar on a removal nothing called for,
    the one its "not one of those" points back to, says what becomes of
    a test the run itself wrote that the criteria say is not needed: the run
    takes it out, which needs no call from its story, is not weakening, and is
    not recorded as a removal."""
    walked = sentences(bullet_carrying(standard.text, ACCOUNT))
    (index,) = [at for at, one in enumerate(walked) if THE_RUNS_OWN in one]
    assert unsaid(walked[index], THE_RUNS_OWN_CLAIMS) == [], walked[index]
    assert index > 0, walked
    assert UNCALLED in walked[index - 1], walked[index - 1]


#: The account's sentences on the existing tests a run leaves in place, each by
#: the words that find it, and what it must say.
THE_RUNS_EDIT = "An existing test that an edit of the run's own made not needed"
THE_RUNS_EDIT_CLAIMS = ("has that edit undone rather than being removed",)
ANY_OTHER = "Any other existing test that meets a criterion"
ANY_OTHER_CLAIMS = (
    "one that already met it before the run among them",
    "stays where it is",
    "the run files one brief naming all it found",
    "so that a story can be planned to remove them",
)


def test_the_standard_says_what_becomes_of_an_existing_test_the_run_may_not_remove(
        standard):
    """story-309: one the run's own edit made not needed has the edit undone,
    and any other — one that already met a criterion before the run among
    them — stays, and the run files one brief naming all it found."""
    account = bullet_carrying(standard.text, ACCOUNT)
    edited = sentence_carrying(account, THE_RUNS_EDIT)
    assert unsaid(edited, THE_RUNS_EDIT_CLAIMS) == [], edited
    other = sentence_carrying(account, ANY_OTHER)
    assert unsaid(other, ANY_OTHER_CLAIMS) == [], other


#: When neither of those is done: the account's sentence on a test of the run's
#: own making that is noticed late, by the words that find it, and what it must
#: say.
NOTICED_LATE = ("Neither is done where a verification first notices the test "
                "after a correction or repair pass returned to it")
NOTICED_LATE_CLAIMS = (
    "a story that has come back from a fix is not sent back again for one "
    "first noticed then",
    "that test, whether the run wrote it or the run's edit made it not needed",
    "stays where it is and goes in the one brief described next",
)


def test_the_standard_leaves_one_first_noticed_after_a_pass_where_it_is(standard):
    """story-309: a test the run wrote, or made not needed by its own edit,
    that a verification first notices after a pass returned to it is neither
    taken out nor has the edit undone: it goes in the one brief. Each of the
    sentence's own references has what it speaks of beside it — "neither", the
    sentences on those two directly before it, and "described next", the one
    on that brief directly after. The verifier's list gives the same answer,
    which the case on that list holds."""
    walked = sentences(bullet_carrying(standard.text, ACCOUNT))
    (at,) = [index for index, one in enumerate(walked)
             if one.startswith(NOTICED_LATE)]
    assert unsaid(walked[at], NOTICED_LATE_CLAIMS) == [], walked[at]
    assert 2 <= at < len(walked) - 1, walked
    assert THE_RUNS_OWN in walked[at - 2], walked[at - 2]
    assert THE_RUNS_EDIT in walked[at - 1], walked[at - 1]
    assert ANY_OTHER in walked[at + 1], walked[at + 1]


#: The repository standard's bullet on the inconclusive route, by the words
#: that find it, and its sentences on what holds the line there.
INCONCLUSIVE_ROUTE = "which side of the question the test stopped on"
UNDER_EVERY_WORKFLOW = "What holds the difference under every workflow"
UNDER_EVERY_WORKFLOW_CLAIMS = (
    "the module named above",
    "the ceiling below",
    "the stage that judges the run",
)
THE_CENSUS = "the census"
UNDER_A_CENSUS = "Under a workflow that takes a census"


def test_what_holds_the_line_is_said_true_under_a_workflow_taking_no_census():
    """The fourth criterion. The bullet on the inconclusive route names what
    holds the line under every workflow — the module that reddens on a skip by
    any other route, the ceiling on how often the helper may report, and the
    stage that judges the run, which every shipped workflow declares — and
    the one sentence of it naming the census says it holds the line only under
    a workflow that takes one."""
    bullet = bullet_carrying(repository_testing_standard(), INCONCLUSIVE_ROUTE)
    everywhere = sentence_carrying(bullet, UNDER_EVERY_WORKFLOW)
    assert unsaid(everywhere, UNDER_EVERY_WORKFLOW_CLAIMS) == [], everywhere
    census = sentence_carrying(bullet, THE_CENSUS)
    assert census.startswith(UNDER_A_CENSUS), census
    assert all(judged.routes for judged in shipped_judging().values())


#: The bullets of the starter this story wrote or reconciled, for the
#: absence below to read.
STARTER_ADDITIONS = (WEAKENING_RULE, ACCOUNT, CRITERIA, STAYS)


@pytest.mark.parametrize("phrase", STARTER_ADDITIONS)
def test_the_starters_rules_name_no_language_toolchain_or_directory(
        starter_standard, phrase):
    """The fifth criterion's last clause, an absence: what the starter says of
    weakening, of a test that is not needed and of what stays — since
    story-281 what it says documentation prose is and is not among it — names
    no language, no toolchain, no test-layout path and no directory of this
    repository. Its control plants a stack token and a directory into a copy
    of the whole installed standard, in the bullet read, and the same reading
    reports both."""
    assert stack_and_directory_problems(
        bullet_carrying(starter_standard, phrase)) == []

    token, directory = a_violation()
    copy = planted(starter_standard, phrase, f"{token} under {directory}")
    reported = stack_and_directory_problems(bullet_carrying(copy, phrase))
    assert token in reported and directory in reported, reported


def criteria_items(standard: str) -> list[str]:
    """The criteria the standard states, each in its own words: the sentence
    stating them, after its opening, split where it separates one from the
    next. Read from the definition so what a text must not restate is not
    written here a second time.

    One item per criterion: each piece carries the claims of exactly one row
    of `EACH_CRITERION`, and each row's claims land in exactly one piece. A
    reading that merged two criteria into one item, split one across two, or
    yielded an item carrying no claim raises here, rather than handing the
    restatement checks pieces that no longer stand for one criterion each."""
    said = sentence_carrying(bullet_carrying(standard, CRITERIA), CRITERIA)
    listed = said[len(CRITERIA):].strip().rstrip(".")
    pieces = [one.strip() for one in listed.split(";")]
    carried = [[row for row, criterion in enumerate(EACH_CRITERION)
                if all(claim in piece for claim in criterion)]
               for piece in pieces]
    assert sorted(rows for found in carried for rows in found) == \
        list(range(len(EACH_CRITERION))) and all(
            len(found) == 1 for found in carried), (pieces, carried)
    return [re.sub(r"^(?:or\s+)?when\s+", "", piece) for piece in pieces]


# ==========================================================================
# The prompts of the stages that write or judge tests
# ==========================================================================


@dataclasses.dataclass(frozen=True)
class Shipped:
    """One shipped workflow as this module reads it: the copy-rule module's
    reading of it, the stages it leaves free to change a test, the one of
    those owning the tests, and its statement of the work it applies to,
    which every proposer chooses a workflow by."""

    judged: Judged
    writers: tuple
    owner: dict
    statement: str

    def prompts(self) -> list[str]:
        """The prompt of every stage writing a test, and of the stage judging
        the run."""
        return [stage["prompt"] for stage in self.writers] + [self.judged.prompt]


@functools.cache
def shipped() -> dict[str, Shipped]:
    """Each shipped workflow, by name, loaded the way a run of this repository
    loads it."""
    found = {}
    for name in WORKFLOWS:
        definition = conftest.shipped_workflow(name=name)
        stages = definition["stages"]
        judged = shipped_judging()[name]
        (owner,) = [stage for stage in stages if stage["name"] == judged.owner]
        found[name] = Shipped(judged, tuple(stages_free_to_change_a_test(stages)),
                              owner, definition["applies_when"])
    return found


def prompts_writing_or_judging_tests() -> list[str]:
    """Every prompt of a stage that writes or judges tests: each shipped
    workflow's stages free to change a test and the stage judging its run,
    and the Inspector, whose reading of the tests half judges them."""
    found: list[str] = []
    for one in shipped().values():
        found += [prompt for prompt in one.prompts() if prompt not in found]
    return found + [inspection.INSPECTOR_PROMPT]


PROMPTS = prompts_writing_or_judging_tests()
WRITING = [stage["prompt"] for one in shipped().values() for stage in one.writers]
VALIDATING = [name for name in WORKFLOWS if shipped()[name].judged.validating]
CODE_OWNING = [name for name in WORKFLOWS
               if not shipped()[name].judged.validating]

# The prompt assertions below cover every kind of stage that writes or judges
# tests only if what they are parametrized over holds it: each shipped
# workflow's stage judging its run and stage owning its tests, the Inspector,
# and at least one workflow leaving its tests to a stage confined to them and
# one leaving them to the stage changing the code.
assert VALIDATING and CODE_OWNING, (VALIDATING, CODE_OWNING)
assert all(one.judged.prompt in PROMPTS and one.owner["prompt"] in PROMPTS
           for one in shipped().values()), PROMPTS
assert inspection.INSPECTOR_PROMPT in PROMPTS, PROMPTS


@functools.cache
def template(prompt: str) -> str:
    return conftest.prompt_as_given(prompt)


#: What finds the pointer in a prompt: the one sentence saying what makes a
#: test not needed is the standards' to say.
NOT_NEEDED = "not needed"
STANDARDS_TO_SAY = "standards' to say"


def pointer(text: str) -> str:
    """The one sentence of `text` handing what makes a test not needed to the
    standards. Exactly one: a pointer made twice is the copy this story's
    constraint refuses."""
    found = [one for paragraph in paragraphs(text)
             for one in sentences(paragraph)
             if NOT_NEEDED in one and STANDARDS_TO_SAY in one]
    assert len(found) == 1, found
    return found[0]


def pointer_paragraph(text: str) -> str:
    return paragraph_containing(text, pointer(text))


def standards_placeholders_after(text: str, said: str) -> list[str]:
    """The placeholders after `said` in `text` that the assembler renders the
    target's standards under, in order."""
    whole = flowed(text)
    after = whole[whole.index(said):]
    rendered = context_assembler.standards_context(
        REPO_ROOT, conftest.repository_config())
    return [match.group(1)
            for match in context_assembler.PLACEHOLDER.finditer(after)
            if match.group(1) in rendered]


@pytest.mark.parametrize("prompt", PROMPTS)
def test_each_prompt_points_at_the_standards_it_is_given(prompt):
    """The sixth criterion, first half: each prompt of a stage that writes or
    judges tests says what makes a test not needed is the repository
    standards' to say, and the standards it points at are there to be read —
    a placeholder the assembler renders the standards under follows the
    pointer, and this repository's rendering of it carries the criteria."""
    text = template(prompt)
    said = pointer(text)
    named = standards_placeholders_after(text, said)
    assert named, said
    criteria = sentence_carrying(
        bullet_carrying(repository_testing_standard(), CRITERIA), CRITERIA)
    rendered = context_assembler.standards_context(
        REPO_ROOT, conftest.repository_config())
    for placeholder in named:
        assert criteria in flowed(rendered[placeholder]), placeholder


@pytest.mark.parametrize("prompt", PROMPTS)
def test_no_prompt_restates_the_criteria(prompt):
    """The sixth criterion, second half, an absence: no criterion the standard
    states appears in the prompt. The control plants the standard's own first
    criterion into a copy of the whole prompt, beside the pointer, and the
    same reading reports it."""
    items = criteria_items(repository_testing_standard())
    text = template(prompt)
    assert restated(text, items) == []

    copy = planted(text, pointer(text), items[0])
    assert restated(copy, items) == [items[0]]


@pytest.mark.parametrize("prompt", sorted(set(WRITING)))
def test_no_prompt_writing_tests_restates_what_is_not_a_copy(prompt):
    """The constraint that the prompts point at the standards rather than
    restating the standard's account of what is not a copy, for the prompts
    the copy-rule module does not read — the stages writing tests, which this
    story told about a broken copy. The control plants the standard's own
    first item into a copy of the prompt, and the same reading reports it."""
    items = what_is_not_a_copy(repository_testing_standard())
    text = template(prompt)
    assert restated(text, items) == []

    copy = planted(text, pointer(text), items[0])
    assert restated(copy, items) == [items[0]]


def record_carrying_the_list(stage: dict) -> str:
    """The output of `stage` held to a schema declaring the list of removed
    tests the coordinator reads, by the stage's own declaration of which
    schema holds each output."""
    (record,) = [artifact for artifact, schema in stage["schemas"].items()
                 if story_coordinator.REMOVED_TESTS
                 in schema_validator.load_schema(schema).get("properties", {})]
    return record


def added_paragraphs(prompt: str) -> list[str]:
    """The paragraphs this story added to a prompt: the one carrying its
    pointer, and, in a prompt naming the list of removed tests, the one
    telling the stage to record them."""
    text = template(prompt)
    found = [pointer_paragraph(text)]
    if story_coordinator.REMOVED_TESTS in text:
        found.append(paragraph_containing(text, story_coordinator.REMOVED_TESTS))
    return found


@pytest.mark.parametrize("prompt", PROMPTS)
def test_the_added_paragraphs_name_no_language_toolchain_or_directory(prompt):
    """The constraint that the prompts name no language, toolchain or
    directory, an absence over what this story added to each. Its control
    plants a stack token and a directory into a copy of the whole prompt,
    beside the pointer, and the same reading reports both."""
    for paragraph in added_paragraphs(prompt):
        assert stack_and_directory_problems(paragraph) == [], paragraph

    text = template(prompt)
    token, directory = a_violation()
    copy = planted(text, pointer(text), f"{token} under {directory}")
    reported = stack_and_directory_problems(pointer_paragraph(copy))
    assert token in reported and directory in reported, reported


def test_no_schema_or_orchestration_module_holds_the_criteria():
    """The eleventh criterion's last clause, an absence: no schema this
    harness ships and no module of the orchestration carries any criterion
    the standard states — the criterion a removal names is held as text, and
    the criteria are stated once, in the standards. The controls plant the
    first criterion into a copy of the schema the validating stage's record
    is held to, and into a copy of the coordinator's source, and the same
    reading reports each."""
    items = criteria_items(repository_testing_standard())
    for name in schema_validator.shipped_schemas(REPO_ROOT):
        schema = json.dumps(schema_validator.load_schema(name),
                            ensure_ascii=False)
        assert restated(schema, items) == [], name
    home = Path(story_coordinator.__file__).resolve().parent
    for module in sorted(home.glob("*.py")):
        assert restated(module.read_text(encoding="utf-8"), items) == [], \
            module.name

    (validating, *_) = [shipped()[name] for name in VALIDATING]
    record = record_carrying_the_list(validating.owner)
    schema = deepcopy(
        schema_validator.load_schema(validating.owner["schemas"][record]))
    schema["description"] = f"{schema['description']} {items[0]}"
    assert restated(json.dumps(schema, ensure_ascii=False), items) == [items[0]]
    source = Path(story_coordinator.__file__).read_text(encoding="utf-8")
    assert restated(f"{source}\n# {items[0]}\n", items) == [items[0]]


# ==========================================================================
# The stage owning the tests where its work is validation alone
# ==========================================================================

TESTER_NO_GUARD_CLAIMS = (
    "Do not write a test those standards say is not needed",
    "a story that removes wording gets no standing test that the wording is "
    "gone where those standards say so",
    "the verifier establishes the removal from the diff",
    "every absence you write still carries one",
)

#: The tester's bar on deleting tests, by the words that find it, and the
#: reconciliation it must carry.
DELETING_BAR = "delete existing tests"
DELETING_BAR_CLAIMS = (
    "only where the story calls for that removal",
    "or a finding of a repair pass asks for it",
    "criteria for a test that is not needed",
)

RECORDING_CLAIMS = (
    "only where the story calls for that removal",
    "or where a finding of the repair pass below asks for it",
    "because this story's change made the test one that is not needed",
    "never on this stage's own initiative",
    "the criterion it meets in the standards' own words",
    "why it meets it",
    "a retry, a correction or repair pass, a resume",
    "on every entry list every removal this run has made so far",
)


@pytest.mark.parametrize("name", VALIDATING)
def test_the_tester_writes_no_standing_guard_for_removed_wording(name):
    """The seventh criterion, first clause: the stage owning the tests is told
    not to write a test the standards say is not needed, so a story removing
    wording gets no standing test that it is gone where they say so, because
    the verifier establishes the removal from the diff — and is told this is
    no leave to drop the control an absence it does assert needs."""
    said = pointer_paragraph(template(shipped()[name].owner["prompt"]))
    assert unsaid(said, TESTER_NO_GUARD_CLAIMS) == [], said


@pytest.mark.parametrize("name", VALIDATING)
def test_the_testers_bar_on_deleting_tests_is_reconciled(name):
    """The seventh criterion, second clause: the stage's bar on deleting
    existing tests says removing one is its work only where the story calls
    for that removal or a repair pass's finding asks for it, under the criteria
    for a test that is not needed."""
    bar = bullet_carrying(template(shipped()[name].owner["prompt"]),
                          DELETING_BAR)
    assert unsaid(bar, DELETING_BAR_CLAIMS) == [], bar


@pytest.mark.parametrize("name", VALIDATING)
def test_the_tester_records_every_removal_on_every_entry(name):
    """The seventh criterion, last clause: where the story, or a finding of a
    repair pass, calls for removals, the stage records each in the record held to the schema declaring the
    list, under that list, with the criterion it meets in the standards' own
    words and why — and on every entry, whatever brought it back, lists every
    removal the run has made so far."""
    owner = shipped()[name].owner
    record = record_carrying_the_list(owner)
    said = paragraph_containing(template(owner["prompt"]),
                                story_coordinator.REMOVED_TESTS)
    claims = (f"in {record}", f"under {story_coordinator.REMOVED_TESTS}",
              *RECORDING_CLAIMS)
    assert unsaid(said, claims) == [], said


#: What the tester is told of an existing test an edit of the run's own made
#: not needed, by the words that find it, and what it must say.
UNDONE = "An existing test that an edit of this run's own made not needed"
UNDONE_CLAIMS = ("stays, with that edit undone", "where a finding asks for that",
                 "is not listed either")


@pytest.mark.parametrize("name", VALIDATING)
def test_the_tester_undoes_the_runs_edit_rather_than_removing_the_test(name):
    """story-309: such a test is not a removal, so it is not recorded as one;
    the edit that made it so is what goes."""
    said = sentence_carrying(
        paragraph_containing(template(shipped()[name].owner["prompt"]),
                             story_coordinator.REMOVED_TESTS), UNDONE)
    assert unsaid(said, UNDONE_CLAIMS) == [], said


# ==========================================================================
# The stage owning the tests, under every workflow
# ==========================================================================

#: The sentence telling the stage owning the tests what becomes of a test this
#: run itself wrote, by the words that find it, and what it must say.
RUN_WRITTEN = "A test this run itself wrote is not one of those"
TAKEN_OUT_CLAIMS = (
    RUN_WRITTEN,
    "those standards say",
    "is not needed is not written",
    "where a verification sends back one this run wrote, take it out",
)
#: What the bar that sentence answers says of the tests it covers.
HELD_BEFORE = "the suite held before this run"
REMOVING_OR_DELETING = re.compile(r"\b(?:[Rr]emov|[Dd]elet)")


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_stage_owning_the_tests_takes_out_a_test_the_run_wrote_that_is_not_needed(
        name):
    """Each verifier sends a test this run wrote that meets a criterion back
    to the stage owning the tests as a repairable finding, and for several
    criteria taking the test out is the only repair. So that stage's prompt,
    under each workflow, says a test this run itself wrote that the standards
    say is not needed is taken out when a verification sends it back. The bar
    that sentence answers — the sentence directly before it, the one its
    "not one of those" points back to — speaks of removing or deleting a test
    the suite held before this run, so it does not reach the run's own."""
    said = paragraph_containing(template(shipped()[name].owner["prompt"]),
                                RUN_WRITTEN)
    walked = sentences(said)
    (index,) = [at for at, one in enumerate(walked) if RUN_WRITTEN in one]
    assert unsaid(walked[index], TAKEN_OUT_CLAIMS) == [], walked[index]
    assert index > 0, said
    bar = walked[index - 1]
    assert HELD_BEFORE in bar, bar
    assert REMOVING_OR_DELETING.search(bar), bar


# ==========================================================================
# The stages that change the code
# ==========================================================================

IMPLEMENTER_CLAIMS = (
    "rewritten so that it accepts any value, is not weakening",
    "retyped to the new value, it is still a copy",
    "Removing a test stays the work of the stage that owns validation",
    "only where the story calls for that removal or a verification of this run "
    "that passed asks for it",
)


@pytest.mark.parametrize("name", VALIDATING)
def test_the_implementer_is_told_a_rewritten_copy_is_not_weakening(name):
    """The stage changing the code where another owns the tests is told a
    copy its change broke, rewritten to accept any value, is not weakening,
    and retyped is still a copy; and that removing a test stays the work of
    the stage owning validation, only where the story or a verification that
    passed calls for it."""
    one = shipped()[name]
    coding = [stage["prompt"] for stage in one.writers
              if stage is not one.owner]
    assert coding, one.writers
    for prompt in coding:
        said = pointer_paragraph(template(prompt))
        assert unsaid(said, IMPLEMENTER_CLAIMS) == [], (prompt, said)


CARRIED_ACROSS_CLAIMS = (
    "rewritten so that it accepts any value",
    "still asserts the behaviour that value governs",
    "carries the test across rather than weakening it",
    "retyping the copy to the new value is not carrying it across",
)

#: The refactor verifier's paragraph on what the census cannot see, by the
#: words that find it, and what it must say of a rewritten copy.
CENSUS_GAP = "the gap the census leaves"
NARROWING_CLAIMS = (
    "rewritten so that it accepts any value",
    "still asserts the behaviour that value governs",
    "is carried across rather than narrowed",
    "retyped to the new value, it is still a copy",
)


@pytest.mark.parametrize("name", CODE_OWNING)
def test_the_refactor_stages_carry_a_rewritten_copy_across(name):
    """The tenth criterion: under a workflow whose code-changing stage owns
    the tests, that stage's account of weakening says a copy its change
    broke, rewritten to accept any value and still asserting what the value
    governs, carries the test across rather than weakening it, and retyping
    it does not; and the verifier's paragraph on what the census cannot see
    says the same rewrite is carried across rather than narrowed."""
    one = shipped()[name]
    said = pointer_paragraph(template(one.owner["prompt"]))
    assert unsaid(said, CARRIED_ACROSS_CLAIMS) == [], said
    gap = paragraph_containing(one.judged.text, CENSUS_GAP)
    assert unsaid(gap, NARROWING_CLAIMS) == [], gap


# ==========================================================================
# The verifier prompts
# ==========================================================================

#: What finds the verifier's paragraph on a test that is not needed.
VERIFIER_PARAGRAPH = "What makes a test not needed is the repository standards' to say"

NOTHING_TO_ACT_ON = "where they say nothing about a test that is not needed"
REPAIRABLE_CLAIMS = (
    "none of these is a reason to fail the verdict",
    "A test this run wrote is taken out: a repairable finding naming the "
    "category that owns a defect in a test",
)
#: What finds, in a prompt's workflow layer, the passage saying which category
#: owns such a test there, and the one saying which removals are accepted.
OF_ONE_NOT_NEEDED = "that is not needed"
OF_A_REMOVAL = "the removal of an existing test"

#: The verifier's paragraph on an existing test the run removed, by the words
#: that find it.
REMOVAL_PARAGRAPH = "An existing test this run removed is weakening"
FROM_THE_DIFF_CLAIMS = (
    "Where the story asked for wording to be removed, establish the removal "
    "from the diff",
    "rather than asking for a standing test that the wording is gone",
)
EVERY_VERIFICATION_CLAIMS = (
    "Both hold on every verification of this run",
    "as the paragraph on copied values does",
    "one a correction or repair pass returned to",
    "one following a retry",
)
REMOVAL_FAILS_CLAIMS = (
    "An existing test this run removed is weakening, and fails the verdict",
    "a retry recommended",
    "retry_target naming the category that owns a defect in a test",
    "unless the workflow layer above accepts the removal",
)
ACCEPTED_REMOVAL_CLAIMS = (
    "A removal is accepted where the story called for it",
    "or where a verification of this run that passed asked for it",
    "with a criterion it meets",
    "One that neither asked for",
    "that meets no criterion",
    "is not accepted",
    "The verification that asked may be one a resume has since closed off",
    "before you say that none asked, look in each place the paragraph below "
    "gives for this run's verdicts",
)


def verifier_paragraph(judged: Judged) -> str:
    return paragraph_containing(judged.text, VERIFIER_PARAGRAPH)


def removal_paragraph(judged: Judged) -> str:
    return paragraph_containing(judged.text, REMOVAL_PARAGRAPH)


def removal_passage(judged: Judged) -> str:
    """The passage of the prompt's workflow layer saying which removals of an
    existing test are accepted under its workflow."""
    (passage,) = passages_about(judged.text, OF_A_REMOVAL)
    return passage


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_paragraph_follows_the_rule_on_copies(name):
    """Each verifier's paragraph says the question is the standards' "as
    well": so it is the paragraph immediately after the one stating the rule on
    copies, which says the same of a copy."""
    walked = paragraphs(shipped()[name].judged.text)
    (copies,) = [index for index, one in enumerate(walked) if STATEMENT in one]
    assert VERIFIER_PARAGRAPH in walked[copies + 1], walked[copies + 1]


@pytest.mark.parametrize("name", WORKFLOWS)
def test_where_the_standards_say_nothing_the_paragraph_has_nothing_to_act_on(
        name):
    """The eighth criterion: where the standards say nothing about a test that
    is not needed, the paragraph has nothing to act on — said in the sentence
    handing the question to the standards."""
    said = sentence_carrying(verifier_paragraph(shipped()[name].judged),
                             NOTHING_TO_ACT_ON)
    assert VERIFIER_PARAGRAPH in said, said
    assert "have nothing to act on" in said, said


@pytest.mark.parametrize("name", WORKFLOWS)
def test_a_test_the_run_wrote_that_is_not_needed_is_a_repairable_finding(name):
    """The eighth criterion: a test the run wrote that meets a criterion is a
    repairable finding naming the category owning a defect in a test, which the
    prompt's workflow layer gives, of a test that is not needed among others,
    to the stage owning the tests there — the category owning a defect in the
    tests themselves where a stage is confined to them, the one owning the code
    where none is — and not the other. The absence has its control: the other
    words planted into a copy of the whole prompt, in that passage, are found
    by the same reading."""
    judged = shipped()[name].judged
    said = verifier_paragraph(judged)
    assert unsaid(said, REPAIRABLE_CLAIMS) == [], said
    own, other = owner_words(judged)
    (passage,) = passages_about(judged.text, OF_ONE_NOT_NEEDED)
    assert own in passage, passage
    assert other not in passage, passage

    copy = planted(judged.text, OF_A_COPY, other)
    assert other in passages_about(copy, OF_ONE_NOT_NEEDED)[0]


#: What made a test not needed, as the verifier's list tells the kinds apart:
#: each by the words its item opens on, with what that item must say is done.
#: The first is what the case above holds.
MADE_SO_BY = {
    "A test this run wrote": (),
    "An existing test this run's own edit made so": (
        "has that edit undone",
        "a repairable finding naming the same category",
        "asking for the test as the run found it",
    ),
    "An existing test the story's change made so": (
        "is removed, where the workflow layer above says this workflow's "
        "stages may carry a removal",
        "in its words the test, the criterion it meets and what in the change "
        "made it so",
        "Ask for it only in a verdict that passes",
        "a failed one leaves it to the verification after the retry",
    ),
    "Any other is one this run may not remove": (
        "a test that met a criterion before this run",
        "an existing one the story's change made so under a workflow whose "
        "stages may carry no removal",
        "any of these kinds you first notice on a verification a pass "
        "returned to, one this run wrote and one its own edit made so included",
        "Put all of those in one finding raised only to be filed",
        "so the run files one brief for them",
        "name in it each test, the criterion it meets and why",
        "name their files in `paths`",
        "draw its slug from what those tests check",
        "already named such a finding, raise it again under the same slug",
        "A test a routed finding is already about is left out of it",
    ),
}


def ways_of_dealing_with_one(text: str) -> list[str]:
    """The items of the verifier's list of what is done about a test that is
    not needed, each flowed."""
    (passage,) = [one for one in text.split("\n\n")
                  if VERIFIER_PARAGRAPH in flowed(one)]
    return question_bullets(passage)


@pytest.mark.parametrize("name", WORKFLOWS)
def test_what_is_done_about_a_test_turns_on_what_made_it_not_needed(name):
    """story-309: the verifier's list gives each kind one item and holds no
    item of any other kind, and each item says what is done about it: the
    run's edit undone, a removal asked for by a verdict that passes where the
    workflow's stages may carry one, and everything else put in one finding
    raised only to be filed."""
    items = ways_of_dealing_with_one(shipped()[name].judged.text)
    assert len(items) == len(MADE_SO_BY), items
    for item, (made_by, says) in zip(items, MADE_SO_BY.items()):
        assert item.startswith(made_by), item
        assert unsaid(item, says) == [], item


#: How the verifier's list is opened: which of its items a test belongs to by
#: when it is first noticed, by the words that find each sentence, and what it
#: must say.
TURNS_ON = "What is done about a test that meets one of their criteria turns on"
TURNS_ON_CLAIMS = ("what made it so and on when you first notice it",)
LATE_GOES_LAST = ("A test of any kind that you first notice on a verification a "
                  "pass returned to belongs to the last item")
LATE_GOES_LAST_CLAIMS = (
    "whatever made it so",
    "each item before that one is for a test first noticed on the first "
    "verification of an attempt",
)


@pytest.mark.parametrize("name", WORKFLOWS)
def test_a_test_first_noticed_after_a_pass_is_one_the_run_may_not_remove(name):
    """story-309: whatever made it so, a test first noticed on a verification
    a pass returned to belongs to the list's last item, the one whose tests go
    in the one brief, as the standards' account of weakening has it. Said
    before the list, so no item of it reads as covering such a test; and said
    of that item, which is the one the case above holds to naming the run's
    own tests among them."""
    judged = shipped()[name].judged
    said = verifier_paragraph(judged)
    turns_on = sentence_carrying(said, TURNS_ON)
    assert unsaid(turns_on, TURNS_ON_CLAIMS) == [], turns_on
    late = sentence_carrying(said, LATE_GOES_LAST)
    assert unsaid(late, LATE_GOES_LAST_CLAIMS) == [], late

    items = ways_of_dealing_with_one(judged.text)
    assert said.index(LATE_GOES_LAST) < said.index(items[0]), said
    assert items[-1].startswith(list(MADE_SO_BY)[-1]), items[-1]


@pytest.mark.parametrize("name", WORKFLOWS)
def test_a_removal_of_wording_is_established_from_the_diff(name):
    """The eighth criterion: where the story asked for wording to be removed,
    the verifier establishes the removal from the diff rather than asking for
    a standing test that the wording is gone."""
    said = removal_paragraph(shipped()[name].judged)
    assert unsaid(said, FROM_THE_DIFF_CLAIMS) == [], said


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_paragraph_holds_on_every_verification(name):
    """The eighth criterion: a removal fails the verdict, and one of wording is
    established from the diff, on every verification of the run — the first,
    one a correction or repair pass returned to, and one following a retry — as
    the rule on copies does."""
    said = removal_paragraph(shipped()[name].judged)
    assert unsaid(said, EVERY_VERIFICATION_CLAIMS) == [], said


@pytest.mark.parametrize("name", WORKFLOWS)
def test_an_existing_test_the_run_removed_fails_the_verdict(name):
    """An existing test the run removed is weakening, and fails the verdict
    with a retry naming the category owning a defect in a test, unless the
    workflow layer accepts the removal."""
    said = removal_paragraph(shipped()[name].judged)
    assert unsaid(said, REMOVAL_FAILS_CLAIMS) == [], said


@pytest.mark.parametrize("name", VALIDATING)
def test_the_story_verifier_accepts_only_a_removal_something_called_for(name):
    """The ninth criterion: under a workflow whose tests are owned by a stage
    confined to them, a removal is accepted only where the story called for it
    or a verification of the run that passed asked for it, where the record
    carrying the list lists it, and where it meets a criterion. The verifier
    looks for that verification where the prompt says this run's verdicts are,
    because a resume moves the ones before it: that place is held against a
    resumed run in
    `tests/test_a_finding_raised_only_to_be_left_is_listed_or_filed.py`."""
    one = shipped()[name]
    said = removal_passage(one.judged)
    record = record_carrying_the_list(one.owner)
    claims = (*ACCEPTED_REMOVAL_CLAIMS, f"{record} lists it")
    assert unsaid(said, claims) == [], said


# ==========================================================================
# The statements every proposer chooses a workflow by
# ==========================================================================

#: What finds, in each shipped workflow's statement of the work it applies
#: to, the one sentence on work removing existing tests.
REMOVAL_WORK = ("whose job is removing existing tests the testing standards "
                "say are not needed")

#: What that sentence says where the workflow's verifier fails every removal
#: of an existing test, and what the verifier's paragraph says to match it.
TURNED_AWAY_CLAIMS = (
    "is not this workflow's work",
    "its verifier fails any removal of an existing test",
)
FAILED_WHATEVER_WAS_ASKED = (
    "no removal is accepted, whether or not the story or a verification asked "
    "for it")

#: What that sentence says where the workflow's verifier accepts a removal
#: the story called for, which ACCEPTED_REMOVAL_CLAIMS holds the passage of its
#: workflow layer to.
CLAIMED = "Choose it too for work"
CLAIMED_CLAIMS = (
    "takes no census",
    "its verifier accepts a removal the plan called for",
)


@pytest.mark.parametrize("name", CODE_OWNING)
def test_a_statement_whose_verifier_fails_every_removal_turns_removal_work_away(
        name):
    """The Inspector, the workflow selector and the planner choose a workflow
    from these statements alone, and the Inspector is now told to file a
    brief for a test that is not needed. Under a workflow whose code-changing
    stage owns the tests, the verifier fails any removal of an existing test
    whether or not the story asked for it; so that workflow's statement says
    work removing existing tests is not its work, naming that verdict as the
    reason — and the verifier's workflow layer says the same."""
    one = shipped()[name]
    said = sentence_carrying(one.statement, REMOVAL_WORK)
    assert unsaid(said, TURNED_AWAY_CLAIMS) == [], said
    assert FAILED_WHATEVER_WAS_ASKED in removal_passage(one.judged)


@pytest.mark.parametrize("name", VALIDATING)
def test_a_statement_whose_verifier_accepts_a_called_for_removal_claims_removal_work(
        name):
    """From the other side: under a workflow whose tests are owned by a stage
    confined to them, the verifier accepts a removal the story called for, so
    that workflow's statement claims work removing
    existing tests — a sentence of its own choosing it too for that work,
    because it takes no census and its verifier accepts a removal the plan
    called for."""
    one = shipped()[name]
    said = sentence_carrying(one.statement, REMOVAL_WORK)
    assert said.startswith(CLAIMED), said
    assert unsaid(said, CLAIMED_CLAIMS) == [], said
    assert ACCEPTED_REMOVAL_CLAIMS[0] in removal_passage(one.judged)


# ==========================================================================
# The Inspector
# ==========================================================================

#: The Inspector's guidance for reading the tests half, by the words that
#: find it, and what it must say of a test that is not needed.
TESTS_HALF = "If you are reading the tests half"
INSPECTOR_CLAIMS = (
    "the defects that matter are defects in the validation itself",
    "a test the repository standards below say is not needed",
    "where they say nothing about it, there is no such finding to report",
    "where the change you are reading did, it belongs to the run that made "
    "that change",
    "it belongs to a story planned for it",
)


def test_the_inspector_reports_a_test_that_is_not_needed_and_leaves_its_removal():
    """The Inspector's guidance for the tests half names a test the standards
    say is not needed among the defects in the validation it reports, has no
    such finding where they say nothing, and leaves the test's removal to the
    run whose change made it so, or to a story planned for it."""
    said = paragraph_containing(template(inspection.INSPECTOR_PROMPT),
                                TESTS_HALF)
    assert unsaid(said, INSPECTOR_CLAIMS) == [], said
