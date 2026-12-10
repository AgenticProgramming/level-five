"""Independent validation for the story that makes a story's description and a
brief's body open with paragraphs a developer can read without knowing the
harness, and makes whatever shows either for approval show that opening first.

Written from the acceptance criteria rather than from the implementation. The
rule is stated once, in the shared prose layer, and what this module holds is
that it reaches where it is read:

  * **the layer's own text.** The entry is a fact about what this repository
    ships, so the layer is read as the subject: the entry states each thing
    the story requires, it sits after the conversational entry and before the
    worked pair, it names no agent by role and adds no example block — the
    constraints `tests/test_a_question_to_the_developer_is_about_consequences.py`
    already holds the layer to, re-asked here of the layer with the entry in
    it, through that module's own predicates rather than a second spelling.
  * **the reach.** The planner's prompt is captured off `scripts/l5-plan`
    with a stub `claude` on PATH, the assist prompt off `scripts/l5-assist`
    with `execvp` intercepted, and the Inspector's off the render the
    inspection module builds — each the text an agent actually receives,
    because a placeholder in a template that nothing resolves is not reach.
    The two schema descriptions and the skill are read as the documents a
    reader meets the artifact under.
  * **the form, not a score.** Both fields keep `type` and `description` and
    nothing else, and a one-line description and a one-line body still
    validate: the rule is prose for a writer, and nothing refuses on it.

Every absence asserted here carries a demonstration that it can fail, and
no control here deletes a search term from a text and then searches for it,
because that cannot fail for any document. Each negative case is a text that
lacks the statement for a reason of its own:

  * "the document states each of these things" sits beside the same searches
    over the text the document carried before this story — the planner
    template with its draft step and skeleton restored to their superseded
    wording, the assist template with its body clause and filing paragraph
    restored, the skill with its body section removed and its show step
    restored, each schema description restored to its superseded text —
    which report every statement absent. The superseded wordings are carried
    here as literals, the way the title module carries the ones it
    superseded, because they are a fact about documents a reader of this
    file cannot see. The restored templates are rendered through the real
    launchers against a mirrored harness root, so the search that reports
    them absent is the one that reports the shipped render carrying them;
  * "the rendered prompt carries the entry" sits beside the same searches
    over prompts rendered against a mirrored harness root whose layer lacks
    the entry. What that control asserts absent is exactly the phrases that
    reach each render through the layer and nowhere else — a template's own
    restatement of the rule, and the schema description a render resolves,
    carry some of the layer's phrases in their own words, and those are
    still found once the entry is cut, which is the point of a rule stated
    once and applied in each document's own words. The conversational entry
    beside the cut is still found, so the strip took the entry and nothing
    else;
  * "no document quotes a whole new sentence of either description" sits
    beside the same scan over a copy with one such sentence planted in it;
  * "a one-line description or body still validates" sits beside the same
    validator refusing a value of the wrong type.

The layer's own statements have a control of a different kind: the layer with
the entry cut is shown to lack every one of them and to keep everything
beside them, which is the same cut the reach controls depend on.

story-222 qualified the third of the opening's three things in both the layer
and the story schema's description of story.description: what the work
deliberately leaves alone is something that stays correct as it is, never a
defect it knows of. Each qualification is folded into its document's table,
so every assertion above that the table drives is made of it — the superseded
description and the layer beside the entry, which never carried it, among
them — and each has a second control: the document with that one statement
cut out, where it is reported missing and everything else is still found.

story-239 made that qualification true for a brief as well as a story. The
layer said a known defect is fixed by the work or "set out on its own as a gap
left", and only a story has that list; it now says such a defect is fixed by
the work or becomes a brief of its own, and that a story also records it as a
gap left with its reason. The layer's table is rewritten to that, and the old
words are shown gone beside the sentence that carried them. The brief schema's
description of body, the skill's section on the body and the assist prompt's
account of a brief's opening each gain the rule in their own words; the brief
schema's description of not_in_scope says an entry is never a defect its
writer knows of, and corrects who writes the field and what reads it; and the
assist prompt stops counting the producers of briefs, now that a planning
session files them too. Each new statement has the same two controls: the
text with that statement cut out, and a text that never carried it — the
superseded wording, carried as a literal — except in the description of
not_in_scope, whose known-defect rule has the cut alone. What that description
says reads the field is also asked of the code: the fetch's render is shown
carrying a brief's entries, and the field is shown named by no other module of
the harness's source but the one carrying a brief to its tracker and back,
which story-304 made write the list into a filed issue's text and which is
shown deciding nothing by it.

Nothing here invokes a model and nothing here runs the suite.
"""
from __future__ import annotations

import base64
import dataclasses
import json
import re
from pathlib import Path

import pytest

import conftest

import brief_fetch
import context_assembler
import filed_query
import inspection
import schema_validator
import story_parser
import tracker_jobs

import test_a_brief_is_not_only_a_defect as contract
import test_a_brief_is_titled_for_its_end_state as titled
import test_a_question_to_the_developer_is_about_consequences as conversations
import test_planner_receives_the_standards as standards
import test_the_assist_agent_files_a_brief as filing
from test_stage_tool_grants import _non_docstring_string_constants
from test_the_planning_interview_is_given_the_brief_filing_skill import (
    harness_sources,
)
# The planner prompt as l5-plan hands it to a session, captured whole: the
# fixture the conversational module built for the same reason, made available
# to the tests here by being imported into this module's namespace.
from test_a_question_to_the_developer_is_about_consequences import (  # noqa: F401
    planner_prompt,
)

REPO_ROOT = Path(context_assembler.__file__).resolve().parents[1]
PROMPTS = REPO_ROOT / "prompts"

PROSE_LAYER = context_assembler.PROSE_LAYER
ASSIST_TEMPLATE = conversations.ASSIST_TEMPLATE
PLANNER_TEMPLATE = conversations.PLANNER_TEMPLATE
INSPECTOR_TEMPLATE = inspection.INSPECTOR_PROMPT

STORY_SCHEMA = schema_validator.load_schema("story")
BRIEF_SCHEMA = schema_validator.load_schema(inspection.BRIEF_SCHEMA)
STORY_DESCRIPTION_FIELD = STORY_SCHEMA["properties"]["story"]["properties"]["description"]
BRIEF_BODY_FIELD = BRIEF_SCHEMA["properties"]["body"]

collapsed = conversations.collapsed
prose_layer = conversations.prose_layer

#: Where the entry this story adds begins, in the layer's own words, and where
#: the worked pair it precedes begins. The conversational entry's opening is
#: the neighbouring module's constant, so the ordering below is asked in the
#: vocabulary that module already fixed.
ENTRY_OPENS = "The same altitude governs a story or a brief"
PAIR_OPENS = "As it was given:"
CONVERSATIONAL_OPENS = conversations.CONVERSATIONAL_OPENS
COUNT_ENTRY_OPENS = conversations.COUNT_ENTRY_OPENS


def entry_of(layer: str) -> str:
    """The entry this story added, cut from the layer by its neighbours."""
    start = layer.index(ENTRY_OPENS)
    end = layer.index(PAIR_OPENS, start)
    return layer[start:end]


def without_the_entry(layer: str) -> str:
    """A copy of the layer with the entry taken out and nothing else."""
    entry = entry_of(layer)
    assert entry in layer
    return layer.replace(entry, "", 1)


def missing(text: str, phrases: tuple[str, ...]) -> list[str]:
    """The phrases `text` does not carry, searched across line breaks and
    case. The one check every statement assertion and its control use."""
    said = collapsed(text)
    return [phrase for phrase in phrases if phrase not in said]


def own_words_of(template_name: str) -> str:
    """What a rendered prompt says without the layer: its template unrendered,
    with the schemas the template's own placeholders resolve beside it. The
    template is read raw rather than rendered, so nothing of the layer is in
    it; the schemas are the same texts `schema_context` injects, and only the
    ones this template names, because a schema no placeholder here resolves
    is not in this render."""
    template = (PROMPTS / template_name).read_text(encoding="utf-8")
    schemas = [text for name, text
               in context_assembler.schema_context(REPO_ROOT).items()
               if f"{{{{{name}}}}}" in template]
    return "\n".join([template, *schemas])


def through_the_layer_alone(own_words: str) -> dict[str, tuple[str, ...]]:
    """The layer's phrases a document does not carry in its own words — the
    ones that reach its render through the layer and nowhere else, which are
    the only ones cutting the entry from the layer can be expected to take.
    Requirements every phrase of which the document carries itself are left
    out, so what remains is what a layer-absence control may assert."""
    said = collapsed(own_words)
    only = {requirement: tuple(phrase for phrase in phrases if phrase not in said)
            for requirement, phrases in LAYER_STATES.items()}
    return {requirement: phrases for requirement, phrases in only.items() if phrases}


# ==========================================================================
# What each document has to state
#
# Each document restates the rule in its own words, so each has its own
# phrases; the key names the requirement the phrases serve. What every set
# shares is the opening's shape — one to three paragraphs of plain English;
# what is wrong or wanted, what the work does, what it leaves alone; a
# developer who does not know the harness — and that the names come after.
# ==========================================================================

LAYER_STATES = {
    "whose opening, and what it opens with":
        ("a story's description and a brief's body open with one to three "
         "paragraphs of plain english",),
    "the three things the opening says":
        ("what is wrong or wanted, what the work does about it, and what it "
         "deliberately leaves alone",),
    "who it is written for":
        ("developer who does not know this harness intimately",),
    "the names kept for later":
        ("paths, stage names, check names and field names are kept for the "
         "paragraphs that follow the opening",),
    "what shows it for approval shows the opening first":
        ("shows it in that form first, before anything else",),
}

#: What the layer has said since story-222 about what a piece of work
#: deliberately leaves alone: something that stays correct as it is, never a
#: defect it knows of. Since story-239 such a defect is fixed by the work or
#: becomes a brief of its own, for a story and a brief alike, and a story also
#: records it as a gap left with its reason; story-222 had it set out as a gap
#: left, which only a story has. Folded into LAYER_STATES so every assertion
#: that table drives — the entry, the remainder beside it, each render and
#: each mirror without the entry — is made of it too.
LAYER_LEAVES_ALONE_STATES = {
    "what the work leaves alone stays correct, never a known defect":
        ("what the work deliberately leaves alone is something that stays "
         "correct as it is, never a defect it knows of",),
    "a known defect is fixed by the work or becomes a brief of its own":
        ("a defect it knows of is either fixed by the work or becomes a "
         "brief of its own",),
    "a story also records it as a gap left, with its reason":
        ("a story also records it as a gap left, with the reason it is "
         "left",),
}
LAYER_STATES.update(LAYER_LEAVES_ALONE_STATES)

#: What story-222's qualification said a known defect became, which only a
#: story could do: the words story-239 replaced, and the sentence that
#: carried them as the layer wrote it.
LAYER_SET_OUT_BEFORE = "set out on its own as a gap left"
LAYER_LEAVES_ALONE_BEFORE = (
    "What the work deliberately leaves alone is something that stays\n"
    "correct as it is, never a defect it knows of: a defect it knows of is "
    "either\nfixed by the work or set out on its own as a gap left, with the "
    "reason it is\nleft.")

PLANNER_DRAFT_STEP_STATES = {
    "the draft opens with the plain paragraphs":
        ("opens with the plain-english paragraphs",),
    "before anything else in it":
        ("before anything else",),
    "what is approved is what is read first":
        ("what the developer approves is what they read first",),
    "the names come after":
        ("paths, stages and fields following them",),
}

#: The two placeholders the skeleton's description shows the form by, in the
#: order they have to stand in.
SKELETON_PLAIN_FIRST = (
    "<one to three paragraphs of plain english first: what is wrong or wanted, "
    "what this story does about it, and what it deliberately leaves alone, "
    "readable by a developer who does not know the harness>")
SKELETON_NAMES_AFTER = "<then the paragraphs that name paths, stages and fields>"

ASSIST_STATES = {
    "the body opens with the plain paragraphs":
        ("opening with one to three paragraphs of plain english",),
    "the three things the opening says":
        ("what is wrong or wanted, what the work does about it, and what it "
         "deliberately leaves alone",),
    "who it is written for":
        ("a developer who does not know the harness intimately can follow",),
    "the names come after":
        ("paths, stage names and field names kept for the paragraphs after "
         "them",),
    "shown to the developer in that form before filing":
        ("shown to the developer in that form before it is filed",
         "the plain-english opening first"),
}

SKILL_BODY_STATES = {
    "the body opens with the plain paragraphs":
        ("opens with one to three paragraphs of plain english",),
    "the three things the opening says":
        ("what is wrong or wanted, what the work does about it, and what it "
         "deliberately leaves alone",),
    "who it is written for":
        ("developer who does not know the harness intimately",),
    "the names come after":
        ("keep the paths, the stage names, the check names and the field "
         "names for the paragraphs after the opening",),
}

#: What the skill's section on the body has said since story-239, in its own
#: words: what the body says the work leaves alone is right as it stands, and
#: a defect the brief does not take on is written up as a brief of its own
#: rather than listed. Folded into the table for the reason the layer's is.
SKILL_LEAVES_ALONE_STATES = {
    "what the body leaves alone is right as it stands":
        ("what the body says the work leaves alone must be something that is "
         "right as it stands",),
    "a known defect is not listed among what is left alone":
        ("a defect you know of that this brief does not take on is not "
         "listed among the things to leave alone",),
    "it is written up as a brief of its own, filed on the developer's word":
        ("it is written up as a brief of its own",
         "shown to the developer and filed on their word like this one"),
}
SKILL_BODY_STATES.update(SKILL_LEAVES_ALONE_STATES)

#: What the assist prompt has said since story-239 beside its account of a
#: brief's opening, in its own words. Not folded into ASSIST_STATES, because
#: the superseded template that table's controls build restores the body
#: clause alone and this sentence stands after it.
ASSIST_LEAVES_ALONE_STATES = {
    "what a brief leaves alone stays correct":
        ("whatever a brief leaves alone stays correct as it is",),
    "a known defect is not set aside inside the brief":
        ("a defect you know of that the brief's work does not take on is not "
         "set aside inside it",),
    "it is offered to the developer as a separate brief":
        ("offered to the developer as a separate brief of its own",),
}

#: The passage of the assist template that sentence was added to, as it read
#: before story-239 — literal, for the reason the other superseded texts are.
ASSIST_EVIDENCE_PASSAGE_BEFORE = (
    "Where it names the paths it is about, they are bare repository-relative "
    "paths, because line-level evidence belongs in the body. Everything else "
    "a brief carries, and the shape each of those parts takes, is stated "
    "where it is declared rather than restated here")

#: How the assist prompt says, since story-239, who else produces briefs: the
#: Inspector, and a planning session for each gap its plan leaves.
ASSIST_PRODUCERS_STATES = {
    "the assist agent is one of the producers of briefs":
        ("you are one of the harness's producers of them",),
    "a planning session files them too":
        ("and so does a planning session",),
}

#: A number of producers written out, which the assist prompt stopped doing
#: when a planning session became a producer too, and the sentence that did it
#: before story-239.
COUNTED_PRODUCERS = re.compile(
    r"\b(?:one|two|three|four|five|six|both|\d+)\s+producers\b")
ASSIST_PRODUCERS_BEFORE = (
    "A brief is a pre-planning artifact and you are one of the harness's two\n"
    "producers of them — the Inspector, which reads a scope of the code\n"
    "deliberately, is the other, and both are told the same thing about what "
    "a\nbrief contains.")

SKILL_SHOW_STEP_STATES = {
    "the opening goes first when it is shown":
        ("put the body's plain-english opening first",),
    "the developer reads it before anything else":
        ("reads it before anything else",),
}

#: The sentence the skill's title section carried before this story and has
#: to keep: a defect brief opens by saying what is wrong today.
SKILL_KEPT = ("open the body by saying what is wrong today",)

STORY_DESCRIPTION_STATES = {
    "the description opens with the plain paragraphs":
        ("opens with one to three paragraphs of plain english",),
    "the three things the opening says":
        ("what is wrong or wanted, what the story does about it, and what it "
         "deliberately leaves alone",),
    "who it is written for":
        ("developer who does not know the harness intimately",),
    "the names come after":
        ("paragraphs naming paths, stage names, check names and field names "
         "follow it",),
}

#: What the story schema's description of story.description has said since
#: story-222, in its own words rather than the layer's: what a story leaves
#: alone stays correct as it is, never a defect the plan knows of, and a
#: defect is fixed by the story or recorded as a gap left. Folded into the
#: table for the reason the layer's is.
STORY_DESCRIPTION_LEAVES_ALONE_STATES = {
    "what a story leaves alone stays correct, never a known defect":
        ("what a story deliberately leaves alone is something that stays "
         "correct as it is, never a defect the plan knows of",),
    "a defect in what the story changes is fixed by it, a gap left recorded "
    "apart":
        ("a defect in the part of the system the story changes is fixed by "
         "the story",
         "is recorded there rather than in this text"),
}
STORY_DESCRIPTION_STATES.update(STORY_DESCRIPTION_LEAVES_ALONE_STATES)

BRIEF_BODY_STATES = {
    "the body opens with the plain paragraphs":
        ("opens with one to three paragraphs of plain english",),
    "the three things the opening says":
        ("what is wrong or wanted, what the work does about it, and what it "
         "deliberately leaves alone",),
    "who it is written for":
        ("developer who does not know the harness intimately",),
    "the names come after":
        ("paragraphs naming paths, stage names, check names and field names "
         "follow that opening",),
    "what it said before about evidence is kept":
        ("cited as file:line", "work that does not exist yet has no line to "
         "cite"),
}

#: What the brief schema's description of body has said since story-239, in
#: its own words rather than the layer's: what a brief leaves alone stays
#: correct as it is, never a defect its writer knows of, and such a defect is
#: written as a brief of its own. Folded into the table for the reason the
#: layer's is.
BRIEF_BODY_LEAVES_ALONE_STATES = {
    "what a brief leaves alone stays correct, never a known defect":
        ("what the brief deliberately leaves alone is something that stays "
         "correct as it is, never a defect its writer knows of",),
    "such a defect is written as a brief of its own":
        ("such a defect is written as a brief of its own, rather than set "
         "aside in this one",),
}
BRIEF_BODY_STATES.update(BRIEF_BODY_LEAVES_ALONE_STATES)

#: The brief schema's not_in_scope field, whose description story-239
#: qualified and corrected, named once here for every reading below.
NOT_IN_SCOPE = "not_in_scope"
NOT_IN_SCOPE_FIELD = BRIEF_SCHEMA["properties"][NOT_IN_SCOPE]

#: What that description says since story-239. The first two statements it
#: made before, and keeps.
NOT_IN_SCOPE_KEPT_STATES = {
    "what a story planned from the brief should leave alone":
        ("what a story planned from this brief should deliberately leave "
         "alone",),
    "optional, advisory, and weighed by the human planning it":
        ("optional, and advisory",
         "the human planning the brief decides what it is worth"),
}
NOT_IN_SCOPE_KNOWN_DEFECT_STATES = {
    "an entry stays correct, never a defect the writer knows of":
        ("an entry is something that stays correct as it is, never a defect "
         "the writer knows of",),
    "such a defect is filed as a brief of its own, not listed here":
        ("is filed as a brief of its own rather than listed here",),
}
NOT_IN_SCOPE_STATES = {
    **NOT_IN_SCOPE_KEPT_STATES,
    **NOT_IN_SCOPE_KNOWN_DEFECT_STATES,
    "entries are in the words of whoever wrote the brief":
        ("in the words of whoever wrote the brief",),
    "no check reads it":
        ("no check reads it",),
    "the planning request renders it":
        ("renders it into the request a planning session is given",),
}

# ==========================================================================
# Readers
# ==========================================================================


def skill_text() -> str:
    return filing.SKILL_PATH.read_text(encoding="utf-8")


def section_named(text: str, name: str) -> str:
    """The one section of `text` whose heading is exactly `name`, resolved the
    way the title module resolves its section and refused when it is not
    exactly one."""
    headings = [
        (match.start(), match.group("bracketed") or match.group("marked"))
        for match in titled.HEADING.finditer(text)
    ]
    naming = [index for index, (_, heading) in enumerate(headings)
              if heading.strip().lower() == name.lower()]
    assert len(naming) == 1, [heading for _, heading in headings]
    index = naming[0]
    start = headings[index][0]
    end = headings[index + 1][0] if index + 1 < len(headings) else len(text)
    return text[start:end]


def show_step_of(skill: str) -> str:
    """The numbered step of "Filing it" that shows the brief to the developer,
    found by its bold lead rather than by its number."""
    steps = re.split(r"^\d+\. ", section_named(skill, "Filing it"),
                     flags=re.MULTILINE)[1:]
    showing = [step for step in steps
               if step.startswith("**Show it to the developer**")]
    assert len(showing) == 1, [step[:40] for step in steps]
    return showing[0]


def draft_step_of(prompt: str) -> str:
    """The planner's process step that presents the draft, resolved through
    the readers the standards module already derives it with."""
    steps = standards.numbered_steps(standards.process_section(prompt))
    return steps[standards.step_index(steps, standards.DRAFT_STEP)]


def assist_prompt(monkeypatch, harness_root: Path | None = None) -> str:
    """What `l5-assist` would have handed the session."""
    _, args = conversations.launched(monkeypatch, [conversations.ASSIST_LAUNCHER],
                                     harness_root=harness_root)
    return conversations.appended(args)


def inspector_prompt(tmp_path: Path, harness_root: Path = REPO_ROOT) -> str:
    """What the inspection module renders for the Inspector, against a bare
    target: the placeholders this story cares about resolve from the harness
    root and need nothing of the target."""
    target = tmp_path / "inspected"
    target.mkdir(exist_ok=True)
    return inspection._render(
        harness_root, target, {},
        inspection.Scope(path="", kind=inspection.SOURCE), (),
        filed_query.Answer(answered=False, reason="no query ran for this test"),
        target / "findings.json",
    )


# ==========================================================================
# The layer: the entry, where it sits, and what it does not do
# ==========================================================================


@pytest.mark.parametrize("requirement", sorted(LAYER_STATES),
                         ids=sorted(LAYER_STATES))
def test_the_layer_states_what_the_rule_requires(requirement):
    assert missing(entry_of(prose_layer()), LAYER_STATES[requirement]) == []


def test_the_same_searches_report_the_layer_beside_the_entry_lacks_every_statement():
    """The control for the searches above: the rest of the layer — the count
    entry, the conversational entry and the worked pair, which is the layer
    as it was before this story — is reported missing every one of them, so
    a search that has stopped seeing anything is told apart from a layer
    that says these things in its entry and nowhere else."""
    remainder = without_the_entry(prose_layer())

    for requirement, phrases in LAYER_STATES.items():
        assert missing(remainder, phrases) == list(phrases), requirement


def cut_as_one_span(text: str, statements: dict[str, tuple[str, ...]]) -> str:
    """`text`, collapsed, with `statements` cut out of it as one span: from the
    first words of the first to the sentence end after the last. Asserted to
    have found the span once, so a rewording the cut no longer finds reddens
    rather than leaving its control asserting nothing."""
    said = [phrase for phrases in statements.values() for phrase in phrases]
    span = re.compile(rf"{re.escape(said[0])}.*?{re.escape(said[-1])}\.\s*")
    cut, count = span.subn("", collapsed(text))
    assert count == 1, "the statement is no longer one span of the text"
    return cut


def test_the_entry_with_story_222s_qualification_cut_lacks_it_and_keeps_the_rest():
    """The control for the qualification in the other direction: the entry
    with that one statement cut out is reported missing every phrase of it,
    while every other statement the entry makes is still found — so the
    qualification is its own sentence of the entry, and the searches above
    find it there rather than in a statement the entry made before."""
    cut = cut_as_one_span(entry_of(prose_layer()), LAYER_LEAVES_ALONE_STATES)

    for requirement, phrases in LAYER_STATES.items():
        expected = list(phrases) if requirement in LAYER_LEAVES_ALONE_STATES \
            else []
        assert missing(cut, phrases) == expected, requirement


def test_the_entry_no_longer_has_a_known_defect_set_out_as_a_gap_left():
    """story-222's qualification had a known defect set out as a gap left,
    which only a story can do; story-239's has it become a brief of its own,
    which a story and a brief can both do. The words it replaced are gone from
    the entry. The control is the sentence as the layer wrote it before, where
    the same search finds those words and what the sentence kept, and finds
    none of what replaced them."""
    assert missing(entry_of(prose_layer()), (LAYER_SET_OUT_BEFORE,)) \
        == [LAYER_SET_OUT_BEFORE]

    assert missing(LAYER_LEAVES_ALONE_BEFORE, (LAYER_SET_OUT_BEFORE,)) == []
    kept, *replacing = LAYER_LEAVES_ALONE_STATES.values()
    assert missing(LAYER_LEAVES_ALONE_BEFORE, kept) == []
    for phrases in replacing:
        assert missing(LAYER_LEAVES_ALONE_BEFORE, phrases) == list(phrases)


def test_the_entry_sits_after_the_conversational_entry_and_before_the_pair():
    """Beside the neighbouring rule about leading with the consequence, and
    ahead of the worked pair that illustrates both; the count entry is still
    ahead of the conversational one, so nothing was interleaved."""
    layer = prose_layer()

    assert layer.index(COUNT_ENTRY_OPENS) < layer.index(CONVERSATIONAL_OPENS)
    assert layer.index(CONVERSATIONAL_OPENS) < layer.index(ENTRY_OPENS)
    assert layer.index(ENTRY_OPENS) < layer.index(PAIR_OPENS)
    assert layer.count(ENTRY_OPENS) == 1


def test_the_entry_is_about_the_act_and_names_no_agent_by_role():
    """Asked with the neighbouring module's own predicate, so the roles
    looked for are the ones the harness ships. Its control — the same
    search reporting a role planted in the layer — is that module's."""
    assert conversations.roles_named_in(entry_of(prose_layer())) == set()
    assert conversations.roles_named_in(prose_layer()) == set()


def test_the_entry_adds_no_example_block_and_the_pair_still_holds():
    """The layer still carries exactly two indented example blocks, and they
    are still the worked pair; the entry itself has no indented line."""
    layer = prose_layer()

    assert not any(line.startswith("    ") and line.strip()
                   for line in entry_of(layer).splitlines())
    assert len(conversations.example_blocks(layer)) == 2
    assert conversations.the_pair_holds(layer)


def test_the_layer_without_the_entry_is_still_the_layer_the_neighbour_holds():
    """Control for the cut above: what `without_the_entry` leaves is a layer
    that still states the conversational entry and still carries the pair,
    so the reach controls below are removing the entry and nothing beside
    it."""
    remainder = without_the_entry(prose_layer())

    assert ENTRY_OPENS not in remainder
    assert COUNT_ENTRY_OPENS in remainder
    for phrases in conversations.ENTRY_STATES.values():
        assert missing(remainder, phrases) == []
    assert conversations.the_pair_holds(remainder)


# ==========================================================================
# The reach: the prompt l5-plan hands the planner
# ==========================================================================


def test_the_planner_prompt_carries_the_entry(planner_prompt):
    for requirement, phrases in LAYER_STATES.items():
        assert missing(planner_prompt, phrases) == [], requirement
    assert context_assembler.PLACEHOLDER.search(planner_prompt) is None


@pytest.mark.parametrize("requirement", sorted(PLANNER_DRAFT_STEP_STATES),
                         ids=sorted(PLANNER_DRAFT_STEP_STATES))
def test_the_planner_presents_the_draft_opening_with_the_plain_paragraphs(
        planner_prompt, requirement):
    """In the step that presents the draft, not somewhere else in the
    prompt: what the developer approves is the text they read first."""
    step = draft_step_of(planner_prompt)

    assert missing(step, PLANNER_DRAFT_STEP_STATES[requirement]) == []


def test_the_planner_skeleton_shows_the_plain_paragraphs_first(planner_prompt):
    """The description placeholder shows the form rather than restating the
    rule: the plain paragraphs, then the paragraphs that name things."""
    said = collapsed(planner_prompt)

    assert SKELETON_PLAIN_FIRST in said
    assert SKELETON_NAMES_AFTER in said
    assert said.index(SKELETON_PLAIN_FIRST) < said.index(SKELETON_NAMES_AFTER)
    # Both inside the skeleton's description, which is the only description
    # the skeleton carries.
    description = said[said.index("description: |"):]
    assert SKELETON_PLAIN_FIRST in description
    assert SKELETON_NAMES_AFTER in description


def test_the_planner_prompt_carries_the_story_schemas_new_description(
        planner_prompt):
    """The schema is what a reader meets the artifact under, and the planner
    receives it whole — so the description the planner writes to is the one
    that declares the opening."""
    assert STORY_DESCRIPTION_FIELD["description"] in planner_prompt


# --------------------------------------------------------------------------
# The controls: the two templates as they read before this story, rendered
# through the same launchers against a mirrored root with the shipped layer
# --------------------------------------------------------------------------

#: What the planner's draft step and the skeleton's description said before
#: this story — literal, because what is asserted is that a template a reader
#: of this file cannot see said these things and no more.
PLANNER_DRAFT_STEP_BEFORE = (
    "Present the draft plan and iterate until the developer approves it.")
SKELETON_DESCRIPTION_BEFORE = "<what this story adds or changes, and why>"

#: The same for the assist template: the body clause of its "A brief carries
#: a title …" sentence, and the filing paragraph's sentence that this story
#: added, which the superseded paragraph did not carry at all.
ASSIST_BODY_CLAUSE_BEFORE = (
    "a body making the case, with its evidence cited as file:line wherever "
    "the brief is about code that exists;")
ASSIST_BODY_CLAUSE_OPENS = "a body making the case"
ASSIST_BODY_CLAUSE_CLOSES = "code that exists;"
ASSIST_FILING_SENTENCE = re.compile(
    r"The brief is shown to the developer in that form before it is\s+filed.*?"
    r"until they say so\.\s*", re.DOTALL)


def planner_template_before() -> str:
    """The shipped planner template with the draft step and the skeleton's
    description restored to their superseded wording, and nothing else
    changed. The step is located by the reader the standards module derives
    it with, so what is restored is the whole step and not a phrase of it."""
    template = (PROMPTS / PLANNER_TEMPLATE).read_text(encoding="utf-8")
    step = draft_step_of(template)
    assert step != PLANNER_DRAFT_STEP_BEFORE
    restored = template.replace(step, PLANNER_DRAFT_STEP_BEFORE, 1)

    start = restored.index("description: |")
    end = restored.index("workflow:", start)
    return (restored[:start]
            + f"description: |\n\t    {SKELETON_DESCRIPTION_BEFORE}\n\t  "
            + restored[end:])


def assist_template_before() -> str:
    """The shipped assist template with the body clause restored to its
    superseded wording and the filing sentence this story added taken out;
    the rest of the template, the placeholder the layer lands in included, is
    as shipped."""
    template = (PROMPTS / ASSIST_TEMPLATE).read_text(encoding="utf-8")
    start = template.index(ASSIST_BODY_CLAUSE_OPENS)
    end = template.index(ASSIST_BODY_CLAUSE_CLOSES, start) \
        + len(ASSIST_BODY_CLAUSE_CLOSES)
    restored = template[:start] + ASSIST_BODY_CLAUSE_BEFORE + template[end:]
    assert ASSIST_FILING_SENTENCE.search(restored) is not None
    return ASSIST_FILING_SENTENCE.sub("", restored, count=1)


@pytest.fixture
def mirrored_with_the_templates_before(tmp_path: Path) -> Path:
    """A harness root carrying the shipped layer beside the two templates as
    they read before this story. A copy, because editing the shipped
    templates is not something a test may do."""
    root = tmp_path / "harness"
    (root / "prompts").mkdir(parents=True)
    (root / "prompts" / PROSE_LAYER).write_text(prose_layer(), encoding="utf-8")
    (root / "prompts" / PLANNER_TEMPLATE).write_text(
        planner_template_before(), encoding="utf-8")
    (root / "prompts" / ASSIST_TEMPLATE).write_text(
        assist_template_before(), encoding="utf-8")
    return root


def test_the_superseded_templates_differ_from_the_shipped_ones_only_where_restored():
    """Anchor for the controls below: each restoration changed the template,
    and the layer's placeholder survived it, so a render against the mirror
    still receives the layer."""
    for name, before in ((PLANNER_TEMPLATE, planner_template_before()),
                         (ASSIST_TEMPLATE, assist_template_before())):
        shipped = (PROMPTS / name).read_text(encoding="utf-8")
        assert before != shipped, name
        assert context_assembler.PLACEHOLDER.search(before) is not None, name
        assert len(before) < len(shipped), name


def test_the_same_searches_report_the_planner_render_of_the_superseded_template(
        monkeypatch, mirrored_with_the_templates_before):
    """The control for the draft-step and skeleton searches above: rendered
    from the template as it read before this story, the same step is found
    and states none of it, and the skeleton shows the superseded placeholder
    rather than the form — while the layer's entry, untouched in the mirror,
    still arrives."""
    prompt = conversations.rendered_pair(
        monkeypatch, mirrored_with_the_templates_before)[PLANNER_TEMPLATE]
    step = draft_step_of(prompt)

    assert step == PLANNER_DRAFT_STEP_BEFORE
    for requirement, phrases in PLANNER_DRAFT_STEP_STATES.items():
        assert missing(step, phrases) == list(phrases), requirement

    said = collapsed(prompt)
    assert SKELETON_PLAIN_FIRST not in said
    assert SKELETON_NAMES_AFTER not in said
    assert SKELETON_DESCRIPTION_BEFORE in said

    for requirement, phrases in LAYER_STATES.items():
        assert missing(prompt, phrases) == [], requirement


# ==========================================================================
# The reach: the prompt l5-assist appends
# ==========================================================================


def test_the_assist_prompt_carries_the_entry(monkeypatch):
    prompt = assist_prompt(monkeypatch)

    for requirement, phrases in LAYER_STATES.items():
        assert missing(prompt, phrases) == [], requirement
    assert context_assembler.PLACEHOLDER.search(prompt) is None


@pytest.mark.parametrize("requirement", sorted(ASSIST_STATES),
                         ids=sorted(ASSIST_STATES))
def test_the_assist_prompt_states_the_bodys_opening_and_shows_it_first(
        monkeypatch, requirement):
    assert missing(assist_prompt(monkeypatch), ASSIST_STATES[requirement]) == []


def test_the_assist_template_itself_states_the_bodys_opening():
    """In the template's own words rather than the layer's, which is what
    the render-level control below has to allow for."""
    template = (PROMPTS / ASSIST_TEMPLATE).read_text(encoding="utf-8")

    for requirement, phrases in ASSIST_STATES.items():
        assert missing(template, phrases) == [], requirement


def test_the_same_searches_report_the_assist_template_as_it_read_before():
    """The control for the statements above at the template's level: the
    template with the body clause and the filing sentence restored to their
    superseded wording states none of them."""
    for requirement, phrases in ASSIST_STATES.items():
        assert missing(assist_template_before(), phrases) == list(phrases), \
            requirement


def test_the_same_searches_report_the_assist_render_of_the_superseded_template(
        monkeypatch, mirrored_with_the_templates_before):
    """The same control at the render's level, where the layer is also in the
    text: rendered through the real launcher from the superseded template,
    every statement the layer does not carry in the same words is reported
    absent, the ones it does carry are still found — because the layer is
    untouched in the mirror — and at least one is reported absent, so the
    restoration is shown to have reached the render."""
    prompt = conversations.rendered_pair(
        monkeypatch, mirrored_with_the_templates_before)[ASSIST_TEMPLATE]
    layer_says = collapsed(prose_layer())

    reported: list[str] = []
    for requirement, phrases in ASSIST_STATES.items():
        expected = [phrase for phrase in phrases if phrase not in layer_says]
        assert missing(prompt, phrases) == expected, requirement
        reported.extend(expected)
    assert reported

    for requirement, phrases in LAYER_STATES.items():
        assert missing(prompt, phrases) == [], requirement


#: Where the assist template's account of a brief's opening hands the rest of
#: what a brief carries to the schema: the sentence the story-239 rule stands
#: before.
ASSIST_HANDS_ON = "everything else a brief carries"


def producers_counted(text: str) -> list[str]:
    """Every place `text` writes out how many producers of briefs there are."""
    return COUNTED_PRODUCERS.findall(collapsed(text))


@pytest.mark.parametrize("requirement", sorted(ASSIST_LEAVES_ALONE_STATES),
                         ids=sorted(ASSIST_LEAVES_ALONE_STATES))
def test_the_assist_prompt_offers_a_known_defect_as_a_brief_of_its_own(
        monkeypatch, requirement):
    assert missing(assist_prompt(monkeypatch),
                   ASSIST_LEAVES_ALONE_STATES[requirement]) == []


def test_the_assist_template_states_that_rule_beside_its_account_of_the_opening():
    """In the template's own words, in the paragraph giving its account of a
    brief's opening: after the body clause, and before the sentence that
    hands the rest of what a brief carries to the schema.

    The controls are the template with the statement cut out, where the same
    search reports all of it missing and still finds every statement of the
    opening's account; and the passage as it read before this story, which
    carried none of it."""
    template = (PROMPTS / ASSIST_TEMPLATE).read_text(encoding="utf-8")
    said = collapsed(template)
    opens = said.index(ASSIST_BODY_CLAUSE_OPENS)
    hands_on = said.index(ASSIST_HANDS_ON)
    for requirement, phrases in ASSIST_LEAVES_ALONE_STATES.items():
        assert missing(template, phrases) == [], requirement
        assert opens < said.index(phrases[0]) < hands_on, requirement

    cut = cut_as_one_span(template, ASSIST_LEAVES_ALONE_STATES)
    for requirement, phrases in {**ASSIST_STATES,
                                 **ASSIST_LEAVES_ALONE_STATES}.items():
        expected = list(phrases) if requirement in ASSIST_LEAVES_ALONE_STATES \
            else []
        assert missing(cut, phrases) == expected, requirement

    for requirement, phrases in ASSIST_LEAVES_ALONE_STATES.items():
        assert missing(ASSIST_EVIDENCE_PASSAGE_BEFORE, phrases) \
            == list(phrases), requirement


def test_the_assist_prompt_counts_no_producers_and_names_a_planning_session():
    """A planning session now files a brief for each gap its plan leaves, so
    the assist prompt no longer says the harness has two producers of briefs:
    it says the assist agent is one of them and names the planning session
    among the others. The control for the absence is the sentence as it read
    before this story, where the same search finds the count."""
    template = (PROMPTS / ASSIST_TEMPLATE).read_text(encoding="utf-8")
    for requirement, phrases in ASSIST_PRODUCERS_STATES.items():
        assert missing(template, phrases) == [], requirement
    assert producers_counted(template) == []

    assert producers_counted(ASSIST_PRODUCERS_BEFORE) == ["two producers"]
    for requirement, phrases in ASSIST_PRODUCERS_STATES.items():
        assert missing(ASSIST_PRODUCERS_BEFORE, phrases) == list(phrases), \
            requirement


# --------------------------------------------------------------------------
# The entry reaches both prompts from the one file: rendered against a
# mirrored harness root whose layer lacks it, neither prompt carries it
# --------------------------------------------------------------------------


@pytest.fixture
def mirrored_without_the_entry(tmp_path: Path) -> Path:
    """A harness root carrying copies of the three prompts, with the entry cut
    from the layer and nothing else changed. A copy, because editing the
    shipped layer is not something a test may do."""
    root = tmp_path / "harness"
    (root / "prompts").mkdir(parents=True)
    for name in (ASSIST_TEMPLATE, PLANNER_TEMPLATE):
        (root / "prompts" / name).write_text(
            (PROMPTS / name).read_text(encoding="utf-8"), encoding="utf-8")
    (root / "prompts" / PROSE_LAYER).write_text(
        without_the_entry(prose_layer()), encoding="utf-8")
    return root


def test_the_split_between_the_layers_words_and_a_documents_own_can_go_either_way():
    """Control for `through_the_layer_alone`: a document that says nothing
    of its own leaves every phrase to the layer, and the entry itself, read
    as a document, leaves none — so the split below is deciding on the
    document's words rather than returning one answer for any input."""
    assert through_the_layer_alone("") == LAYER_STATES
    assert through_the_layer_alone(entry_of(prose_layer())) == {}


def test_prompts_rendered_against_a_layer_without_the_entry_lack_it(
        monkeypatch, mirrored_without_the_entry):
    """The control for the two reach assertions above, needing no history:
    the same searches over prompts rendered from a layer without the entry
    report absent every phrase that reaches the render through the layer
    alone, while the conversational entry beside it is still found — so
    green above is the entry arriving through the layer, and not the
    templates already saying it.

    What each template says in its own words — the assist template's body
    clause restates the three things the opening says, in the same words
    the layer uses — is still there after the cut, and is asserted to be:
    that is each document's own application of the rule, which the story
    asks for and which cutting the layer cannot reach."""
    rendered = conversations.rendered_pair(monkeypatch,
                                           mirrored_without_the_entry)

    for name, prompt in rendered.items():
        only = through_the_layer_alone(own_words_of(name))
        assert only, name
        for requirement, phrases in only.items():
            assert missing(prompt, phrases) == list(phrases), (name, requirement)
        for requirement, phrases in LAYER_STATES.items():
            carried = [phrase for phrase in phrases
                       if phrase not in only.get(requirement, ())]
            assert missing(prompt, tuple(carried)) == [], (name, requirement)
        for phrases in conversations.ENTRY_STATES.values():
            assert missing(prompt, phrases) == [], name
    # The templates' own applications of the rule are still there: they are
    # each document's own words, not the layer's, and the cut did not reach
    # them.
    for requirement, phrases in ASSIST_STATES.items():
        assert missing(rendered[ASSIST_TEMPLATE], phrases) == [], requirement
    assert SKELETON_PLAIN_FIRST in collapsed(rendered[PLANNER_TEMPLATE])


# ==========================================================================
# The skill
# ==========================================================================


@pytest.mark.parametrize("requirement", sorted(SKILL_BODY_STATES),
                         ids=sorted(SKILL_BODY_STATES))
def test_the_skill_states_the_bodys_opening_form(requirement):
    """In a section of its own about the body, so a reader of the skill who
    wants the rule for the body finds it under that heading."""
    body = section_named(skill_text(), "The body")

    assert missing(body, SKILL_BODY_STATES[requirement]) == []


@pytest.mark.parametrize("requirement", sorted(SKILL_SHOW_STEP_STATES),
                         ids=sorted(SKILL_SHOW_STEP_STATES))
def test_the_skills_show_step_puts_the_opening_first(requirement):
    step = show_step_of(skill_text())

    assert missing(step, SKILL_SHOW_STEP_STATES[requirement]) == []


def test_the_skill_keeps_that_a_defect_brief_opens_with_what_is_wrong_today():
    """The existing sentence under "The title", kept where it was: the new
    section says how the body opens and does not replace what the title
    section says a defect's body opens with."""
    assert missing(titled.section_about_the_title(skill_text()), SKILL_KEPT) == []


#: The sentences this story added to the skill's show step, which the step
#: did not carry before; taken out whole, the step reads as it did.
SHOW_STEP_ADDED = re.compile(
    r"Put\s+the body's plain-English opening first.*?not in the code\.\s*",
    re.DOTALL)


def skill_without_the_body_section() -> str:
    """The shipped skill with the whole body section removed — the skill as
    it read before this story added that section."""
    skill = skill_text()
    return skill.replace(section_named(skill, "The body"), "", 1)


def skill_with_the_show_step_before() -> str:
    """The shipped skill with the sentences this story added to the show step
    taken out, so the step reads as it did before."""
    skill = skill_text()
    assert SHOW_STEP_ADDED.search(skill) is not None
    return SHOW_STEP_ADDED.sub("", skill, count=1)


def test_the_same_searches_report_the_skill_without_its_body_section():
    """The control for the body statements above: with the section removed,
    the resolver refuses to find it, and the whole of what remains — the
    title section's own sentence about a defect's body included — states
    none of the body's form."""
    without = skill_without_the_body_section()

    with pytest.raises(AssertionError):
        section_named(without, "The body")
    for requirement, phrases in SKILL_BODY_STATES.items():
        assert missing(without, phrases) == list(phrases), requirement
    # Nothing beside the section went with it.
    assert missing(titled.section_about_the_title(without), SKILL_KEPT) == []
    assert show_step_of(without) == show_step_of(skill_text())


def test_the_same_searches_report_the_show_step_as_it_read_before():
    """The control for the show-step statements above: the same step, still
    found by its bold lead, states none of them once the sentences this
    story added are taken out."""
    before = skill_with_the_show_step_before()
    step = show_step_of(before)

    for requirement, phrases in SKILL_SHOW_STEP_STATES.items():
        assert missing(step, phrases) == list(phrases), requirement
    # The body section was not touched by it.
    for requirement, phrases in SKILL_BODY_STATES.items():
        assert missing(section_named(before, "The body"), phrases) == [], \
            requirement


def test_the_kept_sentence_is_the_title_sections_and_not_the_body_sections():
    """The control for the kept sentence: the same search over the section
    this story added reports it absent, so finding it under "The title" is
    finding it where it was rather than anywhere in the skill."""
    assert missing(section_named(skill_text(), "The body"), SKILL_KEPT) \
        == list(SKILL_KEPT)


def test_the_body_section_is_one_section_and_the_title_section_is_still_one():
    """The new heading does not carry the word the title module resolves its
    section by, so that module still finds exactly one; and this module finds
    exactly one body section. Both resolvers refuse otherwise, so this is a
    statement that neither did."""
    skill = skill_text()

    assert "title" not in section_named(skill, "The body").splitlines()[0].lower()
    assert titled.section_about_the_title(skill)
    assert skill.index("### The title") < skill.index("### The body")


def test_the_body_section_with_story_239s_rule_cut_keeps_the_rest():
    """The control for the rule story-239 added to the body section, in the
    other direction from the section's removal above: cut that one statement
    out of the section, and every phrase of it is reported missing while every
    other statement the section makes about the opening is still found — so
    the rule is a statement of its own beside the opening's form rather than a
    rewording of it."""
    cut = cut_as_one_span(section_named(skill_text(), "The body"),
                          SKILL_LEAVES_ALONE_STATES)

    for requirement, phrases in SKILL_BODY_STATES.items():
        expected = list(phrases) if requirement in SKILL_LEAVES_ALONE_STATES \
            else []
        assert missing(cut, phrases) == expected, requirement


# ==========================================================================
# The two schemas: the description declares the opening, and nothing more
# ==========================================================================


@pytest.mark.parametrize("requirement", sorted(STORY_DESCRIPTION_STATES),
                         ids=sorted(STORY_DESCRIPTION_STATES))
def test_the_story_schemas_description_declares_the_opening(requirement):
    assert missing(STORY_DESCRIPTION_FIELD["description"],
                   STORY_DESCRIPTION_STATES[requirement]) == []


@pytest.mark.parametrize("requirement", sorted(BRIEF_BODY_STATES),
                         ids=sorted(BRIEF_BODY_STATES))
def test_the_brief_schemas_body_declares_the_opening_and_keeps_its_evidence_rule(
        requirement):
    assert missing(BRIEF_BODY_FIELD["description"],
                   BRIEF_BODY_STATES[requirement]) == []


def test_the_same_searches_report_each_description_as_it_read_before():
    """The control for the two descriptions above: each restored to its
    superseded text — carried below as a literal — states none of what this
    story added, while the brief body's superseded text still carries the
    evidence statements the story kept, which is what "kept" means."""
    for requirement, phrases in STORY_DESCRIPTION_STATES.items():
        assert missing(STORY_DESCRIPTION_BEFORE, phrases) == list(phrases), \
            requirement

    kept = "what it said before about evidence is kept"
    for requirement, phrases in BRIEF_BODY_STATES.items():
        expected = [] if requirement == kept else list(phrases)
        assert missing(BRIEF_BODY_BEFORE, phrases) == expected, requirement
    # The kept statements are the brief body's and not a phrase any
    # description happens to carry: the story description never had them.
    assert missing(STORY_DESCRIPTION_BEFORE, BRIEF_BODY_STATES[kept]) \
        == list(BRIEF_BODY_STATES[kept])


def test_the_story_description_with_story_222s_qualification_cut_keeps_the_rest():
    """The same control for the description: cut that one statement out of
    it, and every phrase of the statement is reported missing while every
    other statement the description makes about the opening is still found
    — so the description says it in a sentence of its own, beside the
    opening's three things rather than in place of one of them."""
    cut = cut_as_one_span(STORY_DESCRIPTION_FIELD["description"],
                          STORY_DESCRIPTION_LEAVES_ALONE_STATES)

    for requirement, phrases in STORY_DESCRIPTION_STATES.items():
        expected = list(phrases) \
            if requirement in STORY_DESCRIPTION_LEAVES_ALONE_STATES else []
        assert missing(cut, phrases) == expected, requirement


def test_the_brief_body_with_story_239s_qualification_cut_keeps_the_rest():
    """The same control for the brief's body: cut the statement story-239
    added, and every phrase of it is reported missing while every other
    statement the description makes — its evidence rule among them — is
    still found."""
    cut = cut_as_one_span(BRIEF_BODY_FIELD["description"],
                          BRIEF_BODY_LEAVES_ALONE_STATES)

    for requirement, phrases in BRIEF_BODY_STATES.items():
        expected = list(phrases) \
            if requirement in BRIEF_BODY_LEAVES_ALONE_STATES else []
        assert missing(cut, phrases) == expected, requirement


# --------------------------------------------------------------------------
# What a brief's not_in_scope holds, who writes it and what reads it
# --------------------------------------------------------------------------


@pytest.mark.parametrize("requirement", sorted(NOT_IN_SCOPE_STATES),
                         ids=sorted(NOT_IN_SCOPE_STATES))
def test_the_not_in_scope_description_says_what_an_entry_is_and_what_reads_it(
        requirement):
    assert missing(NOT_IN_SCOPE_FIELD["description"],
                   NOT_IN_SCOPE_STATES[requirement]) == []


def test_the_not_in_scope_description_with_its_known_defect_rule_cut_keeps_the_rest():
    """Cut the statement that an entry is never a known defect, and every
    phrase of it is reported missing while every other statement the
    description makes is still found — so it is a statement of its own, and
    the searches above find it there."""
    cut = cut_as_one_span(NOT_IN_SCOPE_FIELD["description"],
                          NOT_IN_SCOPE_KNOWN_DEFECT_STATES)

    for requirement, phrases in NOT_IN_SCOPE_STATES.items():
        expected = list(phrases) \
            if requirement in NOT_IN_SCOPE_KNOWN_DEFECT_STATES else []
        assert missing(cut, phrases) == expected, requirement


def test_the_not_in_scope_field_is_still_optional_and_a_list_of_strings():
    """Only the description changed. The field is still outside the required
    list — beside body, which is in it, the control that the list read is the
    one that decides — and still a list of strings, so a brief validates with
    entries and without them, is refused naming the field when it carries
    something other than a list, and is refused naming the field when one of
    its entries is not of the type the field's items declare."""
    field = NOT_IN_SCOPE
    assert field not in BRIEF_SCHEMA["required"]
    assert "body" in BRIEF_SCHEMA["required"]

    assert contract.problems(contract.brief()) == []
    assert contract.problems(
        contract.brief(**{field: ["a text that stays correct as it is"]})) == []
    refused = contract.problems(contract.brief(**{field: "a sentence"}))
    assert any(f"$.{field}" in problem for problem in refused), refused

    # An entry of a type the items do not take, picked the way the departures
    # pick a mistyped value: an object where the items are not objects.
    item_type = NOT_IN_SCOPE_FIELD["items"]["type"]
    mistyped_entry = [] if item_type == "object" else {}
    refused_entry = contract.problems(
        contract.brief(**{field: [mistyped_entry]}))
    assert any(f"$.{field}" in problem for problem in refused_entry), \
        (item_type, refused_entry)


def names_the_field(source: str, field: str) -> bool:
    """Whether a module of the harness's source writes the field's name as a
    value, which is how any code reading a brief's field reaches it. Prose
    about the field, in a docstring or a comment, reads nothing and is not
    counted."""
    return field in _non_docstring_string_constants(source)


def source_path(module) -> str:
    """A module of the harness's source, by its path from the repository root."""
    return Path(module.__file__).resolve().relative_to(REPO_ROOT).as_posix()


def a_sync_entry(payload: dict) -> bytes:
    """An entry as the outbox hands one to a sync, carrying `payload`."""
    return json.dumps({"key": "zzz-1", "identity": {"kind": "finding"},
                       "state": "pending", "payload": payload}).encode("utf-8")


def an_older_issue_body(brief: dict) -> str:
    """An issue's body as a filing wrote one before story-304: the brief's
    body, then the whole brief encoded under the payload marker."""
    encoded = base64.b64encode(json.dumps(brief).encode("utf-8")).decode("ascii")
    return f"{brief['body']}\n\n" + tracker_jobs.marker_line(
        tracker_jobs.PAYLOAD_MARKER_PREFIX + encoded)


def test_what_the_not_in_scope_description_says_reads_the_field_is_true():
    """The description says no check reads the field, and that the fetch
    l5-plan makes for a brief renders it into the request a planning session
    is given. Both are asked of the code.

    The render carries a brief's entries, and the same brief carrying none is
    rendered with none of them — the control that the entries reached the
    render from the field. Across the harness's source the field is named by
    the module that renders it, by the module that carries a brief to its
    tracker and back, and by no other; the control for that absence is the
    same reading over another module's source with a read of the field
    planted in it, which is reported.

    Since story-304 the filing writes the list into a filed issue's visible
    text under its heading, and a fetch of an issue filed before that hands
    back the copy of the list the issue carries, so `tracker_jobs` names the
    field. What it does with it is asked too, since a name alone would let a
    check hide there: a filing of a brief with entries differs from the same
    filing without them in its body alone, which carries each entry, and a
    fetch of an older issue whose copy carries them differs from one whose
    copy does not in that field alone. A check deciding anything by the field
    — refusing the entry, routing it, writing a marker — would differ
    elsewhere and be reported."""
    field = NOT_IN_SCOPE
    entries = ["the queue's layout, which stays correct as it is"]
    carried = brief_fetch.render(contract.brief(**{field: entries}), "zzz-1")
    bare = brief_fetch.render(contract.brief(), "zzz-1")
    for entry in entries:
        assert entry in carried
        assert entry not in bare

    sources = harness_sources()
    carriers = sorted(source_path(module) for module in (brief_fetch, tracker_jobs))
    assert sorted(path for path, text in sources.items()
                  if names_the_field(text, field)) == carriers

    job = tracker_jobs.Job(conftest.tracker_settings(), 60.0, None, {})
    filed_with, filed_without = (
        tracker_jobs.read_entry(job, a_sync_entry(brief))
        for brief in (contract.brief(**{field: entries}), contract.brief()))
    for entry in entries:
        assert entry in filed_with.body
        assert entry not in filed_without.body
    assert dataclasses.replace(filed_with, body=filed_without.body,
                               document=filed_without.document) == filed_without

    fetched_with, fetched_without = (
        json.loads(tracker_jobs.fetched(job, "7", "7", an_older_issue_body(brief),
                                        address="", is_home=lambda: True, home="zzz"))
        for brief in (contract.brief(**{field: entries}), contract.brief()))
    assert fetched_with["brief"].pop(field) == entries
    assert fetched_with == fetched_without

    other = source_path(inspection)
    assert not names_the_field(sources[other], field)
    assert names_the_field(
        sources[other] + f"\n\nleft_alone = brief.get({field!r})\n", field)


def test_a_brief_whose_body_is_one_terse_line_still_validates():
    """Nothing scores the body. The control is the same validator refusing a
    body of the wrong type, naming the field, so "it validates" is a fact
    about the brief rather than about a validator that has stopped
    deciding."""
    assert contract.problems(contract.brief(body="It is broken.")) == []

    refused = contract.problems(contract.brief(body=[]))
    assert refused
    assert any("$.body" in problem for problem in refused), refused


def test_a_story_whose_description_is_one_line_still_validates():
    """The same for a story: the sample story every coordinator test runs
    against has a one-line description, and it is refused for nothing. The
    control is the same validator refusing a description of the wrong
    type."""
    parsed = story_parser.parse(conftest.STORY, STORY_SCHEMA)
    assert schema_validator.validate(parsed, STORY_SCHEMA) == []

    parsed["story"]["description"] = []
    refused = schema_validator.validate(parsed, STORY_SCHEMA)
    assert refused
    assert any("description" in problem for problem in refused), refused


#: A body written the way this story asks — plain paragraphs first, the
#: citation after them — for the brief the rest of the shape is exercised on.
PLAIN_FIRST_BODY = (
    "Two readers of the queue disagree about when an entry is still waiting, "
    "so a developer sees one count on the board and another in the report.\n\n"
    "The work makes both read one definition. It leaves the queue's layout "
    "alone, which stays correct as it is.\n\n"
    "The two readings are at orchestration/outbox.py:1 and "
    "orchestration/filed_query.py:1."
)


def test_a_brief_whose_body_opens_in_plain_english_is_held_to_the_rest_of_its_shape():
    """The story changed what the body's description asks of a writer, and
    nothing it changed may have reached what the shape decides. That is
    asserted as what the shape does to one brief whose body opens in plain
    paragraphs:

      * the brief validates, and so does the brief carrying any value an
        enumerated field declares in place of its own;
      * the brief missing any one required field — its body among them — is
        refused naming that field;
      * any declared field given a value of a type it does not take, and any
        enumerated field given a value it does not declare, is refused naming
        the field.

    Every field, requirement and value is read from the brief schema as it
    loads, through the variants and departures the not-only-a-defect module
    builds from it, rather than held to a copy typed out beside it — so a
    field or a level legitimately added changes what is iterated over and not
    whether this passes. The refusals are the control for the acceptances.
    """
    written = contract.brief(body=PLAIN_FIRST_BODY)
    assert contract.problems(written) == []

    enumerated = {field for field, declared in BRIEF_SCHEMA["properties"].items()
                  if "enum" in declared}
    assert enumerated, "the brief schema enumerates no field"
    variants = contract.declared_variants(written)
    assert {field for field, _, _ in variants} == enumerated
    for field, value, variant in variants:
        assert contract.problems(variant) == [], (field, value)

    assert "body" in BRIEF_SCHEMA["required"], BRIEF_SCHEMA["required"]
    departures = contract.forbidden_departures(written)
    assert {field for field, _ in departures} == set(BRIEF_SCHEMA["properties"])
    for field, departed in departures:
        refused = contract.problems(departed)
        assert any(f"$.{field}" in problem for problem in refused), \
            (field, departed.get(field), refused)


# --------------------------------------------------------------------------
# The prompts and the skill restate the schemas rather than quoting them
# --------------------------------------------------------------------------

#: What each description said before this story — literal, as the title
#: module carries its superseded text, because what is asserted is that a
#: document a reader of this file cannot see said these things.
STORY_DESCRIPTION_BEFORE = "What the story changes and why."
BRIEF_BODY_BEFORE = (
    "The case for the work: what is wrong or what is wanted, why it matters, "
    "and what would resolve it. Where the brief is about code that exists, the "
    "evidence for it is cited as file:line, and this is where that line-level "
    "evidence lives, because the paths above may not carry it. Work that does "
    "not exist yet has no line to cite, and a citation invented for it would "
    "be evidence of nothing; the case is then made from what the system does "
    "instead."
)


def sentences_of(text: str) -> list[str]:
    return [sentence for sentence in re.split(r"(?<=[.]) ", collapsed(text))
            if len(titled.tokens(sentence)) >= 8]


def new_schema_sentences() -> list[str]:
    """The long sentences this story added to either description: the ones
    it carries now that the superseded text did not."""
    before = set(sentences_of(STORY_DESCRIPTION_BEFORE)
                 + sentences_of(BRIEF_BODY_BEFORE))
    return [sentence for sentence
            in sentences_of(STORY_DESCRIPTION_FIELD["description"])
            + sentences_of(BRIEF_BODY_FIELD["description"])
            if sentence not in before]


def quoted_in(text: str) -> list[str]:
    return [sentence for sentence in new_schema_sentences()
            if titled.contains_run(text, sentence)]


#: The documents that restate the rule in their own words. The templates
#: rather than their renders, because a render carries the schema by
#: construction; the Inspector's is left out for the same reason the title
#: module leaves the schema out of its scan.
RESTATING = {
    f"prompts/{ASSIST_TEMPLATE}": lambda: (PROMPTS / ASSIST_TEMPLATE).read_text(
        encoding="utf-8"),
    f"prompts/{PLANNER_TEMPLATE}": lambda: (PROMPTS / PLANNER_TEMPLATE).read_text(
        encoding="utf-8"),
    f"prompts/{PROSE_LAYER}": prose_layer,
    filing.SKILL_REL: skill_text,
}


def test_this_story_added_sentences_for_the_scan_to_look_for():
    """Anchor for the absence below: an empty scan over an empty list would
    prove nothing."""
    added = new_schema_sentences()

    assert added
    for sentence in added:
        assert sentence not in sentences_of(BRIEF_BODY_BEFORE)
        assert sentence not in sentences_of(STORY_DESCRIPTION_BEFORE)


@pytest.mark.parametrize("document", sorted(RESTATING), ids=sorted(RESTATING))
def test_no_document_quotes_a_whole_new_sentence_of_either_description(document):
    assert quoted_in(RESTATING[document]()) == []


def test_the_quotation_scan_reports_a_document_with_a_sentence_planted():
    """Control: the same scan over a copy of the assist prompt with one of the
    new sentences written into it reports that sentence."""
    planted_sentence = new_schema_sentences()[0]
    planted = RESTATING[f"prompts/{ASSIST_TEMPLATE}"]() + "\n" + planted_sentence

    assert quoted_in(planted) == [planted_sentence]


def rule_sentences() -> list[str]:
    """The long sentences of the two other descriptions story-239 rewrote to
    carry the rule: the brief schema's not_in_scope and the story schema's
    gaps_left. Every one of them rather than only the ones it added, because
    what is asserted is that the documents restating the rule quote none."""
    return (sentences_of(NOT_IN_SCOPE_FIELD["description"])
            + sentences_of(STORY_SCHEMA["properties"][standards.GAPS_LEFT][
                "description"]))


def rule_sentences_quoted_in(text: str) -> list[str]:
    return [sentence for sentence in rule_sentences()
            if titled.contains_run(text, sentence)]


@pytest.mark.parametrize("document", sorted(RESTATING), ids=sorted(RESTATING))
def test_no_document_quotes_a_whole_sentence_of_not_in_scope_or_gaps_left(
        document):
    """Each document states the rule in its own words. An empty list of
    sentences would make this pass for nothing, so it is asserted to hold
    some; the control is the test below."""
    assert rule_sentences()
    assert rule_sentences_quoted_in(RESTATING[document]()) == []


def test_that_scan_reports_a_document_with_a_rule_sentence_planted():
    """Control: the same scan over a copy of the skill with one of those
    sentences written into it reports that sentence."""
    planted_sentence = rule_sentences()[0]
    planted = RESTATING[filing.SKILL_REL]() + "\n" + planted_sentence

    assert rule_sentences_quoted_in(planted) == [planted_sentence]


# ==========================================================================
# The Inspector: its render carrying the new text
# ==========================================================================


def test_the_rendered_inspector_prompt_carries_the_entry_and_the_new_body_description(
        tmp_path):
    """Through the placeholders it already resolves, so the form reaches the
    Inspector without a fifth statement of the rule."""
    rendered = inspector_prompt(tmp_path)

    for requirement, phrases in LAYER_STATES.items():
        assert missing(rendered, phrases) == [], requirement
    assert BRIEF_BODY_FIELD["description"] in rendered
    assert context_assembler.PLACEHOLDER.search(rendered) is None


def test_the_inspector_render_against_a_layer_without_the_entry_lacks_it(
        tmp_path):
    """Control: the same render against a mirrored harness root whose layer
    lacks the entry reports it absent, while the body description — which
    comes from the schema, not the layer — still arrives."""
    root = tmp_path / "harness"
    (root / "prompts").mkdir(parents=True)
    (root / "schemas").mkdir()
    for path in PROMPTS.glob("*.md"):
        (root / "prompts" / path.name).write_text(
            path.read_text(encoding="utf-8"), encoding="utf-8")
    (root / "prompts" / PROSE_LAYER).write_text(
        without_the_entry(prose_layer()), encoding="utf-8")
    # Every file schemas/ holds, the vocabularies the schemas refer to among
    # them, since the render reads the kinds from the mirror too.
    for path in (REPO_ROOT / "schemas").iterdir():
        (root / "schemas" / path.name).write_text(
            path.read_text(encoding="utf-8"), encoding="utf-8")

    rendered = inspector_prompt(tmp_path, harness_root=root)

    # Only what reaches the Inspector through the layer alone: the body
    # description it resolves from the brief schema restates the three things
    # the opening says in the layer's own words, and the cut cannot take
    # those — so they are asserted still found, and the rest asserted gone.
    only = through_the_layer_alone(own_words_of(INSPECTOR_TEMPLATE))
    assert only
    for requirement, phrases in only.items():
        assert missing(rendered, phrases) == list(phrases), requirement
    for requirement, phrases in LAYER_STATES.items():
        carried = [phrase for phrase in phrases
                   if phrase not in only.get(requirement, ())]
        assert missing(rendered, tuple(carried)) == [], requirement
    assert BRIEF_BODY_FIELD["description"] in rendered
    # The mirrored schema is the shipped one, loaded back whole from the
    # mirror: the render carried it from the mirror rather than from this
    # repository.
    assert schema_validator.load_schema(inspection.BRIEF_SCHEMA, root) == BRIEF_SCHEMA


def test_the_shipped_documents_are_the_ones_these_assertions_read():
    """The subject named once, so a reader can see nothing above was decided
    against a document this module wrote for itself."""
    assert (PROMPTS / PROSE_LAYER).is_file()
    assert (PROMPTS / ASSIST_TEMPLATE).is_file()
    assert (PROMPTS / PLANNER_TEMPLATE).is_file()
    assert (PROMPTS / INSPECTOR_TEMPLATE).is_file()
    assert filing.SKILL_PATH.is_file()
    assert (REPO_ROOT / "schemas" / "story.schema.json").is_file()
    assert (REPO_ROOT / "schemas" / f"{inspection.BRIEF_SCHEMA}.schema.json").is_file()
