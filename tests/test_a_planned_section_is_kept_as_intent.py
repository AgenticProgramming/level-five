"""A section a document marks planned is kept as intent: what the
section-status partial states, and what each reader of the architecture
documents is told to do with a planned section.

story-278 gave the configured architecture documents a way to hold a design
written down before it is built. `prompts/section-status-layer.md` is the one
statement of the marks a section carries and of the rule a run keeps about a
section marked planned. Each prompt that reads, maintains or judges the
documents carries it through its placeholder and says, in its own words, only
what its own reader does with a planned section. Where the partial reaches is
held in `tests/test_harness_layer_extraction.py`, the one home of where a
shared partial reaches; this module holds what the partial and each reader's
own text say, and that the other texts saying what a documentation defect is
agree with the rule.

The partial, the prompt templates, the shipped workflows and the schemas are
live harness artifacts and are this module's subject, so they are read as
shipped. Every name a check needs is derived rather than typed: the partial's
file through the assembler's constant, each stage's template off the shipped
workflows by the artifact the harness reads from that stage, the
configuration key the documents are listed under off the documenting stage's
confinement, and the marks themselves off the partial. No check holds a
mark's form to a copy typed here.

Statements are read for their substance, phrase by phrase within the one
passage that makes them, so a sentence can be reworded without this module
re-spelling it as long as it still says the same thing.

Every absence asserted here carries a demonstration that it can fail:

  * "the partial names no stage" sits beside the same search over a copy of
    the partial with each role planted in it, which reports the role;
  * "no text but the partial states how a mark is written or where a section
    states its status" sits beside the same scan over the partial, which
    finds both, and over a copy of a reader's template with them planted in
    it, which reports them;
  * "no section of a configured document carries a near miss of a mark" sits
    beside the same reading over copies of a configured document with one of
    its marks rewritten in each form a line meant as a mark takes — respelt
    in the marks' own shape, written with other punctuation or emphasis or
    none, or written out as a status in bold — each of which it reports.
    Beside those, the ordinary prose the reading leaves alone, a sentence
    opening with a mark's bare word and a bold sentence carrying it after its
    first word, is planted in the same place and shown not reported.
"""
from __future__ import annotations

import json
import os
import re

import pytest

import conftest
import context_assembler
import harness_config
import inspection
import schema_validator
import story_coordinator
import story_inspection

# The module that derives the agent roles the shipped prompts name, imported
# whole for that derivation and for the planner template's name, which it
# already holds.
import test_a_question_to_the_developer_is_about_consequences \
    as consequences_module
# The one home of where a shared partial reaches, imported whole for its
# account of which stages of a workflow read, maintain and judge the
# documents, so that account is written once between the two modules.
import test_harness_layer_extraction as reach_module

REPO_ROOT = conftest.HARNESS_ROOT
PROMPTS = REPO_ROOT / "prompts"

#: The partial, named through the assembler's constant.
PARTIAL = context_assembler.SECTION_STATUS_LAYER

#: Every workflow definition this repository ships, read off the directory.
SHIPPED = harness_config.workflow_names(REPO_ROOT)
assert SHIPPED, "this repository ships no workflow definition"


def partial_text() -> str:
    return (PROMPTS / PARTIAL).read_text(encoding="utf-8")


def template(name: str) -> str:
    return context_assembler.load_template(REPO_ROOT, name)


def raw_workflow(name: str) -> dict:
    """A shipped definition as it ships, its workflow tokens unresolved."""
    return json.loads(
        (REPO_ROOT / "workflows" / f"{name}.json").read_text(encoding="utf-8"))


def implementing_stage(definition: dict) -> dict:
    """Each reader stage is the one the partial-reach module finds, so which
    stages read, maintain and judge the documents is said there once."""
    implementing, _documenting, _verifying = \
        reach_module.reading_stages(definition)
    return implementing


def documenting_stage(definition: dict) -> dict:
    _implementing, documenting, _verifying = \
        reach_module.reading_stages(definition)
    return documenting


def verifying_stage(definition: dict) -> dict:
    _implementing, _documenting, verifying = \
        reach_module.reading_stages(definition)
    return verifying


def documents_key() -> str:
    """The configuration key the governed documents are listed under.

    Read off the documenting stage's confinement, which names the documents
    by the workflow token that key resolves through, rather than typed here.
    """
    tokens = set()
    for name in SHIPPED:
        for entry in documenting_stage(raw_workflow(name)).get(
                story_coordinator.CONFINEMENT, []):
            found = context_assembler.PLACEHOLDER.fullmatch(entry)
            if found:
                tokens.add(found.group(1))
    assert len(tokens) == 1, tokens
    return tokens.pop()


def templates_of(stage_of) -> list[str]:
    """The template each shipped workflow gives one of its stages, once each."""
    return sorted({stage_of(raw_workflow(name))["prompt"] for name in SHIPPED})


DOCUMENTING_TEMPLATES = templates_of(documenting_stage)
IMPLEMENTING_TEMPLATES = templates_of(implementing_stage)
VERIFYING_TEMPLATES = templates_of(verifying_stage)
PLANNER_TEMPLATE = consequences_module.PLANNER_TEMPLATE


# --------------------------------------------------------------------------
# Reading a text for what it says
# --------------------------------------------------------------------------


#: A line opening a list item, numbered or dashed: each item is a passage of
#: its own, so a claim is bound to the item making it rather than to the list.
LIST_ITEM = re.compile(r"^\s*(?:\d+\.|-)\s")


def collapsed(text: str) -> str:
    return " ".join(text.split())


def passages(text: str) -> list[str]:
    """A text's paragraphs, each list item split out as a passage of its own,
    with the line breaks of a wrapped paragraph collapsed to spaces."""
    found: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        current: list[str] = []
        for line in paragraph.splitlines():
            if LIST_ITEM.match(line) and current:
                found.append(collapsed(" ".join(current)))
                current = []
            current.append(line)
        if current:
            found.append(collapsed(" ".join(current)))
    return [one for one in found if one]


def unsaid(passage: str, claims: tuple[str, ...]) -> list[str]:
    """The claims a passage does not make, read without regard to case."""
    lowered = passage.lower()
    return [claim for claim in claims if claim.lower() not in lowered]


def says_in_one_passage(text: str, claims: tuple[str, ...]) -> bool:
    return any(unsaid(one, claims) == [] for one in passages(text))


def about_planned(text: str) -> list[str]:
    """The passages of a text that speak of a planned section, which is what
    an assertion's message shows when a claim is missing."""
    return [one for one in passages(text) if "planned" in one.lower()]


def status_passage(text: str) -> str:
    """The one passage of the partial saying where a section states its
    status."""
    (found,) = [one for one in passages(text) if "states its status" in one]
    return found


def partial_marks() -> tuple[str, ...]:
    """The marks the partial defines, read off the passage saying where a
    section states its status, where each is written in code spans."""
    marks = tuple(re.findall(r"`([^`]+)`", status_passage(partial_text())))
    assert marks, "the partial's status passage writes no mark"
    assert all(mark.strip() for mark in marks), marks
    return marks


def mark_naming(word: str) -> str:
    """The partial's mark for one status, by the word it carries."""
    (found,) = [mark for mark in partial_marks() if word in mark.lower()]
    return found


def status_location() -> str:
    """Where the partial says a section states its status: the rest of the
    sentence after the phrase that introduces it, read off the partial."""
    passage = status_passage(partial_text())
    location = passage.split("states its status", 1)[1].split(".", 1)[0]
    assert location.strip(), passage
    return location.strip()


# ==========================================================================
# What the partial states
# ==========================================================================


def test_the_partial_says_it_governs_the_configured_documents_and_no_other():
    key = documents_key()
    assert says_in_one_passage(partial_text(), ("applies", key, "no other")), \
        passages(partial_text())[:3]


#: Each part of the vocabulary and the rule the partial states, by the claims
#: that make it. All the claims of one part are made in one passage.
PARTIAL_STATEMENTS = {
    "what a section is": (
        "a section is a heading", "the next heading of the same or a higher "
        "level"),
    "a section carrying no mark is built": (
        "carries no mark is built",),
    "every section written before the rule is maintained as before": (
        "every section written before this rule carries none",
        "maintained exactly as it was"),
    "a mark covers the subsections carrying none of their own": (
        "a mark covers the subsections", "no mark of their own"),
    "planned is intent and not what the code does": (
        "planned means", "designed to do", "not what the code does"),
    "built is a description of the code": (
        "built means", "a description of the code"),
    "a planned section is touched only where its story builds it or its plan "
    "asks": (
        "adds, changes or deletes a planned section only where its story "
        "builds what that section describes", "its plan asks for that "
        "section"),
    "the story that builds a planned section marks it built": (
        "builds what a planned section describes marks that section built",
        "describe the code as built"),
    "a part built gets a section of its own and the rest stays planned": (
        "builds only part", "a section of its own marked built",
        "leaves the rest planned"),
    "a line meant as a mark but neither mark is not a mark, and is reported": (
        "seems meant as a mark", "is not a mark", "left as it is",
        "reported"),
}


@pytest.mark.parametrize("part", list(PARTIAL_STATEMENTS))
def test_the_partial_states_each_part_of_the_rule(part):
    claims = PARTIAL_STATEMENTS[part]
    assert says_in_one_passage(partial_text(), claims), (
        part, [unsaid(one, claims) for one in passages(partial_text())])


def test_the_partial_says_where_a_section_states_its_status_and_with_which_marks():
    """Beneath the section's heading, with a mark for planned and one for
    built, each written out in the passage that says so — which is where every
    check needing a mark's form reads it from."""
    passage = status_passage(partial_text())
    assert "beneath its heading" in passage, passage
    assert mark_naming("planned") != mark_naming("built")


#: The ways the partial says a run breaks the rule, each stated as an item of
#: the list that follows its saying so.
BREACHES = {
    "a planned section added, changed or deleted otherwise": (
        "adds, changes or deletes a planned section other than where",),
    "a section marked built or stripped of its mark that the code does not "
    "carry out": (
        "marks a section built", "strips a section of its mark",
        "does not carry out"),
    "a section left planned that the story built": (
        "leaves a section planned although its story built",),
}


@pytest.mark.parametrize("breach", list(BREACHES))
def test_the_partial_lists_each_way_a_run_breaks_the_rule(breach):
    walked = passages(partial_text())
    (opens,) = [index for index, one in enumerate(walked)
                if "breaks this rule" in one]
    listed = walked[opens + 1:]
    claims = BREACHES[breach]
    assert any(unsaid(one, claims) == [] for one in listed), (breach, listed)


def test_the_partial_names_no_stage():
    """It is the one statement every reader shares, so it says what a section
    and a run are and leaves what each reader does to that reader's own
    template."""
    assert consequences_module.roles_named_in(partial_text()) == set()

    # Control: the same search over a copy of the partial with each role
    # planted in it reports that role, so the empty result above is the
    # partial's silence and not a search that has stopped seeing names.
    roles = consequences_module.role_words()
    assert roles
    for role in roles:
        planted = partial_text() + f"\nThe {role} keeps this rule.\n"
        assert role in consequences_module.roles_named_in(planted), role


# ==========================================================================
# The partial is the one statement of the marks
# ==========================================================================


def statements_of_the_marks(text: str) -> list[str]:
    """What of the partial's own statement of the marks a text repeats: any
    mark, written as the partial writes it, and where the partial says a
    section states its status — looked for in the text with its line breaks
    collapsed, since a wrapped sentence breaks wherever its width falls."""
    said = collapsed(text)
    return [one for one in (*partial_marks(), status_location())
            if one in said]


def texts_that_are_not_the_partial() -> dict[str, str]:
    """Every prompt template but the partial, and every other text this
    repository renders into a prompt to say what a documentation defect is:
    the Inspector's document framing, each shipped workflow's routes, the
    kinds a brief is filed under, and the description of the documents' key.
    """
    texts = {path.name: path.read_text(encoding="utf-8")
             for path in sorted(PROMPTS.glob("*.md")) if path.name != PARTIAL}
    texts["DOCUMENT_FRAMING"] = story_inspection.DOCUMENT_FRAMING
    for name in SHIPPED:
        routes = verifying_stage(raw_workflow(name))["on_failure"][
            "retry_routing"]
        for category, route in routes.items():
            texts[f"{name}: the {category} route"] = route["when"]
    for kind in kinds_a_brief_is_filed_under():
        texts[f"the {kind['name']} kind"] = kind["definition"]
    texts["the documents key's description"] = documents_key_description()
    return texts


def test_no_text_but_the_partial_states_how_a_mark_is_written():
    """Each reader's template says what its reader does with a planned
    section in the partial's terms, and none restates the marks or where a
    section carries one, so the partial stays their one statement."""
    texts = texts_that_are_not_the_partial()
    assert texts
    restating = {name: statements_of_the_marks(text)
                 for name, text in texts.items()
                 if statements_of_the_marks(text)}
    assert restating == {}

    # Control: the same scan over the partial finds every mark and the place
    # a section carries one, and over a copy of a reader's template with them
    # planted in a paragraph reports each — so the empty result above is the
    # other texts' silence and not a scan that has stopped seeing anything.
    stated = (*partial_marks(), status_location())
    assert statements_of_the_marks(partial_text()) == list(stated)
    reader = template(DOCUMENTING_TEMPLATES[0])
    planted = reader + "\n\nA section states its status " + \
        status_location() + ", with " + " or ".join(partial_marks()) + ".\n"
    assert statements_of_the_marks(planted) == list(stated)


# ==========================================================================
# The marks are the ones the configured documents already carry
# ==========================================================================


def sections(text: str) -> list[tuple[str, str]]:
    """Each heading outside a fenced block, with the first line beneath it
    that is not blank — the line a section states its status on — read
    through `conftest.document_sections`, the suite's one reading of a
    configured document's sections."""
    return [(section.heading, section.status)
            for section in conftest.document_sections(text)]


def configured_documents() -> dict[str, str]:
    """The documents this repository lists under the documents key, by path,
    each that exists read whole."""
    listed = conftest.repository_config().get(documents_key()) or []
    assert listed, "this repository configures no architecture document"
    return {relative: (REPO_ROOT / relative).read_text(encoding="utf-8")
            for relative in listed if (REPO_ROOT / relative).is_file()}


def marked(text: str, marks: tuple[str, ...]) -> list[str]:
    """The headings of the sections whose status line opens with a mark."""
    return [heading for heading, status in sections(text)
            if any(status.startswith(mark) for mark in marks)]


def letters_of(text: str) -> str:
    """A text with every character that is not a letter removed, folded so
    that two are compared without regard to case."""
    return "".join(character for character in text
                   if character.isalpha()).casefold()


def mark_words(marks: tuple[str, ...]) -> set[str]:
    """Each mark's word: the mark with every character that is not a letter
    removed, read off the marks rather than typed."""
    words = {letters_of(mark) for mark in marks}
    assert all(words), marks
    return words


#: An emphasis delimiter opening a line: two asterisks or two underscores,
#: or one of either.
EMPHASIS = re.compile(r"\*\*|__|\*|_")


def opening_emphasis_words(status: str) -> list[str] | None:
    """The words of the emphasised span a status line opens with — from its
    opening delimiter up to that same delimiter closing it, counting only its
    letters and spaces — or None where the line opens with no such span."""
    delimiter = EMPHASIS.match(status)
    if not delimiter:
        return None
    closes = status.find(delimiter.group(), delimiter.end())
    if closes < 0:
        return None
    span = status[delimiter.end():closes]
    return "".join(character for character in span
                   if character.isalpha() or character.isspace()).split()


def near_misses(text: str, marks: tuple[str, ...]) -> list[str]:
    """The headings of the sections whose status line seems meant as a mark
    but does not open with one.

    Every shape is read off the marks themselves. A status line not opening
    with a mark is reported where:

      * its first token is in the marks' own shape — their shared opening and
        closing — and is none of them: a misspelling, or another word;
      * its first token, with every character that is not a letter removed,
        is a mark's word, and the token carries a character that is not a
        letter: a mark written with other punctuation, other emphasis, or
        none;
      * it opens with an emphasised span of one or two words, the last of
        them a mark's word: a status written out in emphasis, such as one
        naming itself a status before the word.

    A line whose first word is a mark's word standing alone — nothing
    attached to it, not even a comma — followed by more prose is an ordinary
    sentence and is not reported. So is a line opening with an emphasised
    span of more than two words whose first word is not a mark's word, so a
    bold sentence a document opens a paragraph with is left alone where a
    mark's word comes later in it. A line whose first word is a mark's word
    with emphasis or punctuation attached is reported all the same, whatever
    follows it, because its first token is then that word with something
    attached, which the second rule above reports.
    """
    opening = os.path.commonprefix(list(marks))
    closing = os.path.commonprefix([mark[::-1] for mark in marks])[::-1]
    assert opening or closing, marks
    words = mark_words(marks)
    found = []
    for heading, status in sections(text):
        if any(status.startswith(mark) for mark in marks):
            continue
        token = (status.split() or [""])[0]
        in_the_marks_shape = (
            len(token) > len(opening) + len(closing)
            and token.startswith(opening) and token.endswith(closing))
        a_word_dressed_otherwise = (
            letters_of(token) in words
            and any(not character.isalpha() for character in token))
        span = opening_emphasis_words(status)
        a_status_in_emphasis = (
            span is not None and 1 <= len(span) <= 2
            and span[-1].casefold() in words)
        if in_the_marks_shape or a_word_dressed_otherwise \
                or a_status_in_emphasis:
            found.append(heading)
    return found


def mark_parts(mark: str) -> tuple[str, str, str]:
    """A mark taken apart as the partial writes it: the emphasis around it,
    its word, and the stop inside the emphasis after the word — each read off
    the mark, so the forms built from them below are the partial's mark
    rewritten and not a copy of it typed here."""
    letters = [index for index, character in enumerate(mark)
               if character.isalpha()]
    assert letters, mark
    emphasis = mark[:letters[0]]
    word = mark[letters[0]:letters[-1] + 1]
    after = mark[letters[-1] + 1:]
    assert emphasis and after.endswith(emphasis), (
        "the partial no longer writes a mark as a word with its stop inside "
        "emphasis, so the forms below are not rewritings of it", mark)
    stop = after[:len(after) - len(emphasis)]
    assert stop, mark
    return emphasis, word, stop


def planted_in_place(text: str, heading: str, mark: str,
                     replacement: str) -> str:
    """A copy of a document with the mark beneath one heading replaced."""
    at = text.index(mark, text.index(heading))
    return text[:at] + replacement + text[at + len(mark):]


def test_a_configured_document_carries_the_marks_the_partial_defines():
    """The marks were taken from the design document's own section marks, so
    a section it marked before the partial was written reads as marked under
    it: some section of a configured document opens with one of the partial's
    marks, and none opens with a near miss of one, which would read as
    unmarked — that is, as built — and be maintained as a description of the
    code."""
    marks = partial_marks()
    documents = configured_documents()
    assert any(marked(text, marks) for text in documents.values()), \
        sorted(documents)
    misses = {relative: near_misses(text, marks)
              for relative, text in documents.items()
              if near_misses(text, marks)}
    assert misses == {}

    # Control: a copy of a document carrying a mark, with that mark respelt
    # in the marks' own shape, is reported by the same reading — so the empty
    # result above is the documents' and not a reading that sees no line.
    relative, text = next((relative, text) for relative, text
                          in documents.items() if marked(text, marks))
    (heading, status) = next((heading, status)
                             for heading, status in sections(text)
                             if any(status.startswith(mark)
                                    for mark in marks))
    mark = next(mark for mark in marks if status.startswith(mark))
    opening = os.path.commonprefix(list(marks))
    closing = os.path.commonprefix([one[::-1] for one in marks])[::-1]
    inner = mark[len(opening):len(mark) - len(closing)]
    respelt = opening + inner.swapcase() + closing
    assert respelt not in marks
    copy = planted_in_place(text, heading, mark, respelt)
    assert heading in near_misses(copy, marks), relative

    # Control: the same mark beneath the same heading of the same copy,
    # respelt with the last letter of its word removed, is reported — and by
    # the marks'-shape rule alone, since its letters are no mark's word, so
    # neither the rule for a mark's word written another way nor the rule for
    # a status written out in emphasis can report it. The swapcase control
    # above does not show this rule at work: the rule for a mark's word
    # written another way compares letters without regard to case, so it
    # reports that respelling too.
    shortened = opening + inner[:-1] + closing
    assert shortened not in marks, shortened
    assert letters_of(shortened) not in mark_words(marks), shortened
    copy = planted_in_place(text, heading, mark, shortened)
    assert heading in near_misses(copy, marks), (relative, shortened)

    # Control, for each mark a configured document carries: the same mark
    # rewritten in each other form a line meant as a mark takes, planted in
    # its place, is reported — so the empty result above also holds against
    # a mark written with the wrong punctuation or emphasis, which reads as
    # unmarked, that is as built.
    carried = [mark for mark in marks
               if any(status.startswith(mark)
                      for text in documents.values()
                      for _heading, status in sections(text))]
    assert carried, sorted(documents)
    for mark in carried:
        relative, text = next(
            (relative, text) for relative, text in documents.items()
            if any(status.startswith(mark) for _h, status in sections(text)))
        heading = next(heading for heading, status in sections(text)
                       if status.startswith(mark))
        emphasis, word, stop = mark_parts(mark)
        bold = emphasis * 2
        underscores = "_" * len(emphasis)
        meant_as_a_mark = {
            "the full stop removed from inside the italics":
                emphasis + word + emphasis,
            "the full stop moved outside the italics":
                emphasis + word + emphasis + stop,
            "the italics doubled to bold": bold + word + stop + bold,
            "the asterisks replaced by underscores":
                underscores + word + stop + underscores,
            "a colon in place of the full stop":
                emphasis + word + ":" + emphasis,
            "the italics removed": word + stop,
            "a status written out in emphasis":
                bold + "Status: " + word.lower() + stop + bold,
        }
        for form, rewritten in meant_as_a_mark.items():
            assert rewritten not in marks, (form, rewritten)
            copy = planted_in_place(text, heading, mark, rewritten)
            assert heading in near_misses(copy, marks), (relative, form,
                                                         rewritten)

        # Ordinary prose carrying the mark's word, planted in the same place,
        # is not reported: a sentence opening with the bare word, and a bold
        # sentence of more than two words. What makes these absences mean
        # something is the forms just above, planted at the same heading of
        # the same copy and each reported by the same reading.
        ordinary_prose = {
            "the bare word opening more prose":
                word + " on the runner the coordinator already starts",
            "a bold sentence of more than two words carrying the word":
                bold + "story-300, " + word.lower() + " from brief #600, "
                "adds a pane" + stop + bold + " The rest of the paragraph.",
        }
        for form, sentence in ordinary_prose.items():
            copy = planted_in_place(text, heading, mark, sentence)
            assert heading not in near_misses(copy, marks), (relative, form,
                                                             sentence)


# ==========================================================================
# What each reader of the documents is told
# ==========================================================================


#: The documenter keeps the rule on every turn, a correction or repair pass
#: included; leaves a planned section alone unless its story builds it or its
#: plan asks; and, where the story builds it, marks it built and makes it
#: describe the code, giving a part built a section of its own.
DOCUMENTER_STATEMENTS = {
    "on every turn, a correction or repair pass included": (
        "planned section", "every turn", "a correction or repair pass"),
    "a planned section is left alone unless the story builds it or its plan "
    "asks": (
        "leave a planned section", "unless this story builds what it "
        "describes", "its plan asks for that section"),
    "the section the story builds is marked built and describes the code": (
        "mark the section built", "describe the code as built"),
    "a part built gets a section of its own": (
        "builds only part", "a section of its own marked built",
        "leave the rest planned"),
}


@pytest.mark.parametrize("name", DOCUMENTING_TEMPLATES)
@pytest.mark.parametrize("statement", list(DOCUMENTER_STATEMENTS))
def test_the_documenter_keeps_a_planned_section_until_its_story_builds_it(
        name, statement):
    claims = DOCUMENTER_STATEMENTS[statement]
    text = template(name)
    assert says_in_one_passage(text, claims), (statement, about_planned(text))


#: What the documenter's report names about the planned sections.
REPORT_CLAIMS = ("planned section you marked built", "split",
                 "says there was none")


@pytest.mark.parametrize("workflow", SHIPPED)
def test_the_documentation_report_names_each_planned_section_built_or_split(
        workflow):
    """Said where the template describes the report, found as the passage
    opening with an output the documenting stage declares."""
    stage = documenting_stage(raw_workflow(workflow))
    text = template(stage["prompt"])
    describing = [one for one in passages(text)
                  if any(one.startswith(output)
                         for output in stage["outputs"])]
    assert describing, stage["outputs"]
    assert any(unsaid(one, REPORT_CLAIMS) == [] for one in describing), \
        describing


#: A run that broke the rule fails the verdict, on every verification of the
#: run; and no fix, routed or the verifier's own, changes a planned section
#: the story neither builds nor was asked to change.
VERIFIER_STATEMENTS = {
    "a run that broke the rule fails the verdict, with a retry": (
        "planned section", "whose run broke", "fails the verdict",
        "status failed", "a retry recommended", "retry_target",
        "the routing table"),
    "on every verification of the run": (
        "planned section", "on every verification of this run",
        "a correction or repair pass", "following a retry"),
    "no fix changes a planned section the story neither builds nor was "
    "asked to change": (
        "a fix that would change a planned section",
        "neither builds nor was asked to change", "is not made", "yourself",
        "routed"),
}


@pytest.mark.parametrize("name", VERIFYING_TEMPLATES)
@pytest.mark.parametrize("statement", list(VERIFIER_STATEMENTS))
def test_each_verifier_fails_a_run_that_broke_the_rule(name, statement):
    claims = VERIFIER_STATEMENTS[statement]
    text = conftest.prompt_as_given(name)
    assert says_in_one_passage(text, claims), (statement, about_planned(text))


#: What the Inspector is told about a planned section, and what stays a
#: finding about a document, in its prompt and in the framing a story-mode
#: inspection carries alike: a planned section is not a finding for
#: describing behaviour the code does not have, while a claim the document
#: contradicts elsewhere in itself, a fact it states more than once, and a
#: section not marked planned that the code contradicts remain findings.
INSPECTOR_CLAIMS = (
    "marks planned", "behaviour the code does not have", "not a finding",
    "contradicts elsewhere in itself", "more than once", "not mark",
    "code contradicts",
)


def test_the_inspector_does_not_report_a_planned_section_as_drift():
    text = template(inspection.INSPECTOR_PROMPT)
    assert says_in_one_passage(text, INSPECTOR_CLAIMS), about_planned(text)


def test_the_document_framing_says_the_same():
    """That it stays one line is held where both framings carrying it are
    asserted to render as one, in `tests/test_a_completed_story_is_inspected.py`,
    which fails on a line break in it as a check here would."""
    framing = story_inspection.DOCUMENT_FRAMING
    assert unsaid(framing, INSPECTOR_CLAIMS) == [], framing


#: A planned section states intent rather than what the code does.
READS_AS_INTENT = ("planned section", "intent rather than",
                   "what the code does")


@pytest.mark.parametrize("name", IMPLEMENTING_TEMPLATES)
def test_each_implementer_reads_a_planned_section_as_intent(name):
    text = template(name)
    assert says_in_one_passage(text, READS_AS_INTENT), about_planned(text)


def test_the_planner_reads_a_planned_section_as_intent_and_names_one_it_builds():
    text = template(PLANNER_TEMPLATE)
    assert says_in_one_passage(text, READS_AS_INTENT), about_planned(text)
    assert says_in_one_passage(
        text, ("planned section", "builds or revises", "names that section")), \
        about_planned(text)


# ==========================================================================
# The other texts saying what a documentation defect is agree with the rule
# ==========================================================================


def kinds_a_brief_is_filed_under() -> tuple[dict, ...]:
    """The harness's own list of the kinds, through the one reading of it."""
    return schema_validator.load_vocabulary(
        schema_validator.BRIEF_CATEGORIES_VOCABULARY, REPO_ROOT)


def documents_key_description() -> str:
    schema = schema_validator.load_schema(harness_config.CONFIG_SCHEMA_NAME,
                                          REPO_ROOT)
    return schema["properties"][documents_key()]["description"]


def test_the_kind_for_a_drifted_document_excepts_a_planned_section():
    """Found as the one kind whose definition speaks of a document."""
    (kind,) = [kind for kind in kinds_a_brief_is_filed_under()
               if "document" in kind["definition"].lower()]
    assert unsaid(kind["definition"], ("marks planned", "not drift")) == [], \
        kind


#: What the documentation route says: in a section not marked planned, a
#: description of behaviour the code lacks is a defect, in a planned one it is
#: not; a breach of the rule is a documentation defect; and a document that
#: accurately describes wrong behaviour is still an implementation defect.
ROUTE_CLAIMS = (
    "does not mark planned", "describes behaviour the code does not have",
    "breaks the rule", "marks planned", "not a defect",
    "accurately describes wrong behaviour",
)


@pytest.mark.parametrize("workflow", SHIPPED)
def test_the_documentation_route_excepts_a_planned_section_and_names_a_breach(
        workflow):
    """The route is the one whose stage is the documenting stage."""
    definition = raw_workflow(workflow)
    documenting = documenting_stage(definition)["name"]
    routes = [route["when"] for route in
              verifying_stage(definition)["on_failure"][
                  "retry_routing"].values()
              if route["stage"] == documenting]
    assert routes, workflow
    for when in routes:
        assert unsaid(when, ROUTE_CLAIMS) == [], when


def test_the_documents_key_description_agrees_with_the_document_framing():
    """It says what the Inspector is told about a planned section in the
    framing's terms, and points to the partial for the marks."""
    description = documents_key_description()
    assert unsaid(description, INSPECTOR_CLAIMS) == [], description
    assert PARTIAL in description
