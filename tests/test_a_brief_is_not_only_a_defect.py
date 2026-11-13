"""A brief describes work, not only a defect.

`schemas/story-brief.schema.json` used to open on "one defect the Inspector
found", and its whole shape followed from that premise: the categories were
kinds of defect, severity asked how bad the consequence was if the finding was
left alone, and confidence asked whether the finding was real. That reading is
wrong the first time a human files a brief for work that was never built —
leaving an unbuilt feature alone has no consequence, and a feature somebody has
just asked for cannot be imagined.

What this module holds is the widened contract and the two prompts that restate
it:

  * every kind the vocabulary declares validates, in the vocabulary's order,
    and a kind it does not declare is refused naming the field;
  * the severity scale is integers with the highest last, which is what an
    inspection's cap orders on, and a brief carrying any declared value of
    each classifying field validates, while every required field is still
    required, field by field;
  * what a brief is filed under is untouched, a brief of any declared kind is
    filed under the same members, and one brief written twice with its title
    rewritten and its severity changed still files one entry;
  * no description defines severity by what happens if the finding is left
    alone, none defines confidence solely as whether the finding is real, and
    none calls the brief's subject a defect without also saying that work to be
    done is a brief's subject too;
  * `prompts/assist.md` says a brief may be of a kind that is not a defect, is
    handed every kind the vocabulary declares, and restates severity and
    confidence in the schema's terms;
  * `prompts/inspector.md`, rendered, still lists its own categories, and it
    still carries its two mechanical rules and its slug derivation, and its slug
    sentence is scoped to the briefs the Inspector writes.

Since story-223 the kinds are stated once, in the vocabulary the brief schema's
category refers to, and the prompts are handed them when they are rendered, so
what is said of the kinds here is read from that vocabulary and from rendered
prompts rather than from the raw schema and templates. No kind, scale or field
list is typed out here either: each value is read from where it is declared,
and what is asserted of it is the behaviour it governs, so adding a kind or a
level to the declaration is not a red suite with nothing broken.

The shipped schema and the two shipped prompts are read live, because they
*are* the subject: a fixture schema would say only what this module had just
written into it, and the criteria are about what this repository ships to its
own two producers of briefs. `tests/test_baseline_honesty.py` records that
classification.

Every absence asserted here is shown to be detectable. The pre-story
descriptions are carried as constants and each scan is run over them, so a
silence below is a fact about the text rather than about a search that has
stopped looking; the prompt scans are run over copies of the shipped prompts
with the violation planted in them. Nothing here resolves this repository's
commit graph: the superseded descriptions are recorded as literal values, which
is what they are — a fact about a document a reader of this file cannot see —
and recording them that way keeps these assertions still under a rebase, a
squash or a rename.

Nothing here invokes a model and nothing here runs the suite.
"""
from pathlib import Path
import json
import re

import pytest

import context_assembler
import inspection
import outbox
import schema_validator
from conftest import categories_the_prompt_lists

REPO_ROOT = Path(inspection.__file__).resolve().parents[1]
PROMPTS = REPO_ROOT / "prompts"

#: The brief schema as the file ships, its vocabulary reference unfilled.
SHIPPED_BRIEF_SCHEMA = REPO_ROOT / "schemas" / f"{inspection.BRIEF_SCHEMA}.schema.json"

#: The vocabulary the shipped category refers to, read off the raw file rather
#: than named here, and the kinds it declares.
CATEGORY_VOCABULARY = json.loads(SHIPPED_BRIEF_SCHEMA.read_text(encoding="utf-8"))[
    "properties"]["category"][schema_validator.VOCABULARY_KEYWORD]
KINDS = schema_validator.load_vocabulary(CATEGORY_VOCABULARY)

#: The two shapes as they ship. The brief schema is the subject of nearly
#: everything below; the envelope's is here only so a name the Inspector's
#: prompt states about the file it writes is recognised as declared somewhere
#: rather than mistaken for an invented brief field.
BRIEF_SCHEMA = schema_validator.load_schema(inspection.BRIEF_SCHEMA)
FINDINGS_SCHEMA = schema_validator.load_schema(inspection.FINDINGS_SCHEMA)

PROPERTIES = BRIEF_SCHEMA["properties"]
DECLARED_FIELDS = tuple(PROPERTIES)
REQUIRED_FIELDS = tuple(BRIEF_SCHEMA["required"])

#: Every description the schema carries, its own included, keyed by what it
#: describes. Read off the document rather than listed, so a field added later
#: is scanned without this module being told about it.
DESCRIPTIONS = {"(the schema itself)": BRIEF_SCHEMA["description"]} | {
    name: prop.get("description", "") for name, prop in PROPERTIES.items()
}

CATEGORIES = PROPERTIES["category"]["enum"]
SEVERITIES = PROPERTIES["severity"]["enum"]
CONFIDENCES = PROPERTIES["confidence"]["enum"]
EFFORTS = PROPERTIES["effort"]["enum"]

#: The kinds the vocabulary marks as defects, which are the ones the Inspector
#: files, and the rest, which are work somebody wants done — both in the
#: vocabulary's order and read off its marker rather than named here.
DEFECT_KINDS = [kind[schema_validator.ENTRY_NAME] for kind in KINDS
                if kind[schema_validator.ENTRY_DEFECT]]
OTHER_KINDS = [kind[schema_validator.ENTRY_NAME] for kind in KINDS
               if not kind[schema_validator.ENTRY_DEFECT]]

#: Every field whose values the loaded schema enumerates, read off the schema
#: rather than listed, with the values each may take.
ENUMERATED = {name: prop["enum"] for name, prop in PROPERTIES.items()
              if "enum" in prop}

# --------------------------------------------------------------------------
# What this story replaced
#
# Literal values rather than a text recovered from this repository's history.
# What is being asserted is that a document a reader of this file cannot see
# said these things, which is the one case the prose rules call a fact rather
# than a restatement — and an answer resolved out of the commit graph would
# move under a rebase, a squash or a rename, none of which is a property of
# the contract.
# --------------------------------------------------------------------------

#: What a brief is filed under, and the order `inspection.identity` returns it
#: in. Widening what a brief may say must not touch this: a brief filed before
#: this story is filed under the same key after it.
IDENTITY_MEMBERS = ("kind", "category", "paths", "slug")

#: The descriptions this story replaced, each carried so the scan that reports
#: it can be shown reporting something. They are controls and nothing else:
#: no assertion below claims the schema still says any of this.
SUPERSEDED_DESCRIPTIONS = {
    "title":
        "What the defect is, in one line, for a human scanning a tracker. "
        "Prose, and deliberately not part of what the brief is filed under: "
        "two inspections of one defect will phrase it differently, and filing "
        "on the phrasing would file it twice.",
    "slug":
        "A short kebab-case name for the defect, derived by the rule "
        "prompts/inspector.md states so that two inspections of the same "
        "defect derive the same one. It is the part of the identity that "
        "distinguishes two findings of the same category against the same "
        "paths, so a brief without one has no stable name to be filed under "
        "and is dropped.",
    "category":
        "What kind of defect this is. Part of the identity, because it is a "
        "classification the Inspector makes from the code rather than a "
        "phrasing it chooses.",
    "severity":
        "How bad the consequence is if this is left alone: 3 is a defect that "
        "produces wrong behaviour or silently disables a check, 2 is one that "
        "costs correctness of understanding or will produce a defect under a "
        "foreseeable change, 1 is one worth fixing when the code is next open. "
        "Defined by consequence and not by effort or by confidence, and a "
        "finding may not be 3 unless its confidence is high. It is payload "
        "rather than identity, because it is a judgement a second inspection "
        "may rate differently about one defect.",
}

#: The confidence description this story replaced. Kept apart from the four
#: above because it is the control for a different scan: it never used the word
#: defect, so the defect-premise scan has nothing to say about it, and what is
#: wrong with it is that it asks only whether the finding is real.
SUPERSEDED_CONFIDENCE = (
    "How sure the Inspector is that this is real, as an axis separate from "
    "severity: a high-consequence guess and a certain triviality are different "
    "things and collapsing them into one number loses both."
)

#: The sentence `prompts/inspector.md` opened its slug section with, stated of
#: every brief rather than of the ones the Inspector writes, hard-wrapped as the
#: file carried it — so the search below is shown finding a sentence across the
#: line break, which is the only form it could ever have appeared in.
SUPERSEDED_SLUG_OPENING_AS_WRAPPED = (
    "Each brief carries a `slug`: a short kebab-case name for the defect\n"
    "itself."
)


def collapsed(text: str) -> str:
    """`text` with every run of whitespace reduced to one space.

    A prompt and a schema description are both wrapped for a reader, so a
    sentence in either is not a line: a search for a phrase has to run over the
    prose rather than over the wrapping.
    """
    return " ".join(text.split())


def brief(**overrides) -> dict:
    """One brief this module wrote, valid by construction.

    Every enum-valued field takes a member the schema declares, so the fixture
    carries no value of its own and a member renamed in the schema renames it
    here too.
    """
    written = {
        "title": "A brief a test wrote, phrased one way",
        "slug": "a-brief-a-test-wrote",
        "body": "The case, with its evidence at orchestration/inspection.py:1.",
        "category": CATEGORIES[0],
        "severity": SEVERITIES[0],
        "confidence": CONFIDENCES[0],
        "effort": EFFORTS[0],
        "workflow": "a-workflow-a-definition-carries",
    }
    written.update(overrides)
    return written


def problems(instance: dict) -> list[str]:
    return schema_validator.validate(instance, BRIEF_SCHEMA)


def declared_variants(written: dict) -> list[tuple[str, object, dict]]:
    """`written` carrying, in place of its own, each value a field the loaded
    schema enumerates declares — one variant per value, beside its field and
    its value. Read off the schema, so a value declared there is a variant here
    without this module being told about it."""
    return [(field, value, {**written, field: value})
            for field, values in ENUMERATED.items() for value in values]


def forbidden_departures(written: dict) -> list[tuple[str, dict]]:
    """Every brief departing from `written` in one way the loaded schema
    forbids, beside the field the departure is in: a required field taken
    away, a declared field given a value of a type it does not take, and an
    enumerated field given a value it does not declare. Read off the schema,
    so a field, a requirement or a value added there is a departure here
    without this module being told about it."""
    taken_away = [(missing, {name: value for name, value in written.items()
                             if name != missing})
                  for missing in REQUIRED_FIELDS]
    mistyped = [(field, {**written,
                         field: [] if declared.get("type") == "object" else {}})
                for field, declared in PROPERTIES.items()]
    undeclared = [(field, {**written, field: "zzz-no-enum-declares-this-value"})
                  for field in ENUMERATED]
    return taken_away + mistyped + undeclared


# --------------------------------------------------------------------------
# What the schema accepts
# --------------------------------------------------------------------------


@pytest.mark.parametrize("category", CATEGORIES)
def test_a_brief_carrying_each_declared_category_validates(category):
    """Every kind the vocabulary declares, defects and the rest, one case each.

    Parametrized over the enum the schema is loaded with rather than over a
    list written here, so a kind the vocabulary gains is validated the moment
    it is declared. The control is below: a category outside the enum is
    refused, naming the field.
    """
    assert problems(brief(category=category)) == [], category


def test_a_category_outside_the_enum_is_still_refused_naming_the_field():
    """The control for every acceptance above: this validator does say no."""
    refused = problems(brief(category="zzz-no-enum-carries-this-name"))
    assert refused
    assert any("$.category" in problem for problem in refused), refused


def test_the_schema_allows_the_vocabularys_kinds_in_the_vocabularys_order():
    """What a brief may be filed under is what the vocabulary declares, in its
    order, and nothing the schema states for itself. The order is the
    vocabulary's to decide; what this holds is that loading the schema neither
    drops a kind, nor adds one, nor reorders them — the identity carries a
    kind by name, so a key never depends on where in the list it sits."""
    assert CATEGORIES == [kind[schema_validator.ENTRY_NAME] for kind in KINDS]
    assert DEFECT_KINDS, "the vocabulary marks no kind as a defect"


def test_the_severity_scale_is_integers_ordered_as_the_cap_orders_them():
    """`orchestration/inspection.py` orders on severity when it caps an
    inspection, so what the scale governs is that ordering: integers, which
    order numerically where a string scale would order alphabetically and
    silently, with the highest last. Driven through the cap itself, which,
    handed one finding at every declared level and room for one, keeps the
    finding at the highest."""
    assert all(isinstance(level, int) and not isinstance(level, bool)
               for level in SEVERITIES), SEVERITIES
    assert SEVERITIES == sorted(SEVERITIES), SEVERITIES
    assert len(set(SEVERITIES)) == len(SEVERITIES) > 1, SEVERITIES

    found = [inspection._Found(finding=brief(slug=f"at-severity-{level}",
                                             severity=level), scope=None)
             for level in SEVERITIES]
    kept, excluded = inspection.capped(found, 1)
    assert [one.finding["severity"] for one in kept] == [SEVERITIES[-1]]
    assert sorted(one.finding["severity"] for one in excluded) \
        == SEVERITIES[:-1]


def test_every_required_field_is_declared_and_a_brief_needs_nothing_else():
    """The field list governs what a brief must carry and what it may: every
    required field is one the schema declares, and a brief carrying the
    required fields and nothing else validates — the half that matters for a
    brief written before an optional field existed, since a field nothing
    requires cannot make one fail. Each required field still being required is
    the parametrized refusal below."""
    assert REQUIRED_FIELDS, "the brief schema requires nothing"
    assert set(REQUIRED_FIELDS) <= set(DECLARED_FIELDS), \
        sorted(set(REQUIRED_FIELDS) - set(DECLARED_FIELDS))
    assert set(DECLARED_FIELDS) - set(REQUIRED_FIELDS), \
        "the brief schema declares no optional field"

    bare = {name: value for name, value in brief().items()
            if name in REQUIRED_FIELDS}
    assert set(bare) == set(REQUIRED_FIELDS)
    assert problems(bare) == []


@pytest.mark.parametrize("field,value", [
    pytest.param(field, value, id=f"{field}-{value}")
    for field, values in ENUMERATED.items() for value in values])
def test_a_brief_carrying_any_declared_value_of_each_field_validates(
        field, value):
    """Any value the schema declares for any field it enumerates, with the two
    optional lists carried, so no declared value is one a brief cannot be
    written with. The control is the refusal of an undeclared category above;
    the same validator refuses an undeclared value of any of these fields."""
    written = brief(paths=["orchestration/inspection.py"],
                    not_in_scope=["the queue, which this brief does not touch"],
                    **{field: value})
    assert problems(written) == [], (field, value)

    outside = brief(**{field: "zzz-no-enum-carries-this-value"})
    assert any(f"$.{field}" in problem for problem in problems(outside)), field


@pytest.mark.parametrize("missing", REQUIRED_FIELDS)
def test_a_brief_missing_a_required_field_is_still_refused(missing):
    """The control for the acceptance above: `required` still bites, field by
    field, so "it validates" is a fact about the brief rather than about a
    schema that had stopped requiring anything."""
    written = brief()
    del written[missing]
    refused = problems(written)
    assert refused
    assert any(missing in problem for problem in refused), refused


# --------------------------------------------------------------------------
# What a brief is filed under
# --------------------------------------------------------------------------


def test_what_a_brief_is_filed_under_is_still_kind_category_paths_and_slug():
    identity = inspection.identity(brief(paths=["orchestration/inspection.py"]))
    assert tuple(identity) == IDENTITY_MEMBERS
    assert identity["category"] == CATEGORIES[0]
    assert identity["slug"] == brief()["slug"]


@pytest.mark.parametrize("category", CATEGORIES)
def test_a_brief_of_any_declared_kind_is_filed_under_the_same_members(
        category):
    """A kind the vocabulary declares widens what the identity's category may
    hold and nothing else, and the identity carries the kind by its name."""
    identity = inspection.identity(brief(category=category))
    assert tuple(identity) == IDENTITY_MEMBERS
    assert identity["category"] == category


def test_one_brief_written_twice_files_one_entry(tmp_path):
    """Rewritten title, changed severity, one entry.

    Both are payload rather than identity, which is what the identity exists
    for: a model rephrases a title and re-rates a severity between runs, and an
    identity carrying either files a duplicate on every inspection. The control
    is the third writing, which differs in a member the identity *does* carry
    and lands as a second entry — so "one entry" is a fact about what changed
    rather than about a queue that files everything under one name.
    """
    queue = tmp_path / "queue"
    first = brief()
    rewritten = brief(title="The same work, phrased another way",
                      severity=SEVERITIES[-1], confidence=CONFIDENCES[-1])

    assert inspection.identity(first) == inspection.identity(rewritten)
    for written in (first, rewritten):
        assert outbox.enqueue(queue, written, inspection.identity(written))
    assert len(outbox.entry_files(queue)) == 1

    elsewhere = brief(slug="other-work-entirely")
    assert outbox.enqueue(queue, elsewhere, inspection.identity(elsewhere))
    assert len(outbox.entry_files(queue)) == 2


# --------------------------------------------------------------------------
# What the schema's own prose says
#
# Three scans, each written so it can report as well as stay silent, and each
# run over the descriptions this story replaced. A scan that has stopped seeing
# anything passes a schema that says nothing; a scan shown reporting the text
# it was written against does not.
# --------------------------------------------------------------------------

#: The words that say a description has work to be done in view and not only a
#: defect. Deliberately more than the names of the kinds the vocabulary does not
#: mark as defects, read off its marker: a description may say "work" without
#: naming any kind, which is what every one of them does since story-223.
WORK_WORDS = ("work",) + tuple(OTHER_KINDS)

#: The clause that defined severity by the consequence of inaction. Unquotable
#: as a fact about work somebody wants: nothing happens if a feature nobody
#: built is left alone.
CONSEQUENCE_OF_INACTION = "left alone"


def defect_only_descriptions(descriptions: dict[str, str]) -> list[str]:
    """Every description that calls the brief's subject a defect and stops there.

    Naming a defect is not the fault — the Inspector's briefs are defects and
    the schema has to say so. The fault is a description in which a defect is
    the *only* thing a brief can be about, which is what a description saying
    "defect" and never saying that work to be done is also a brief's subject
    says to the reader deciding whether their feature belongs here.
    """
    return sorted(
        name for name, text in descriptions.items()
        if "defect" in text.lower()
        and not any(word in text.lower() for word in WORK_WORDS)
    )


def severity_levels_missing_a_reading(description: str,
                                      levels: list) -> list[str]:
    """Every severity level the description does not give both readings for.

    A level's reading is the run of text from where the description says
    "<level> is" up to where it says so of the *next level it states*, or to
    the end. Ordered by where each level is stated rather than by its value,
    because a description is free to state them highest-first, which is what
    this one does. Both readings are required in the run: what the level means
    for a defect, and what it means for work that is wanted. A level the
    description never states at all is reported too, since a level with no
    reading at all has neither.
    """
    marked = [(level, re.search(rf"\b{level} is\b", description))
              for level in levels]
    found = sorted(((level, match) for level, match in marked if match),
                   key=lambda pair: pair[1].start())
    missing = [str(level) for level, match in marked if not match]
    for index, (level, match) in enumerate(found):
        end = (found[index + 1][1].start() if index + 1 < len(found)
               else len(description))
        reading = description[match.start():end].lower()
        if "defect" not in reading or not any(word in reading
                                              for word in WORK_WORDS):
            missing.append(str(level))
    return sorted(missing)


def test_no_description_calls_the_briefs_subject_a_defect_and_stops_there():
    """The absence, with the same scan shown reporting the four descriptions
    this story replaced — each of which named a defect and nothing else."""
    assert defect_only_descriptions(DESCRIPTIONS) == []
    assert defect_only_descriptions(SUPERSEDED_DESCRIPTIONS) \
        == sorted(SUPERSEDED_DESCRIPTIONS)


def test_the_schemas_own_description_opens_on_work_rather_than_on_a_defect():
    """It names no kind since story-223, so what it opens on is work and the
    vocabulary the kinds are stated in, and that vocabulary declares kinds
    that are not defects."""
    described = collapsed(BRIEF_SCHEMA["description"]).lower()
    assert "work" in described
    assert (f"schemas/{CATEGORY_VOCABULARY}{schema_validator.VOCABULARY_SUFFIX}"
            in described)
    assert [kind for kind in KINDS if not kind[schema_validator.ENTRY_DEFECT]]


def test_severity_is_no_longer_defined_by_what_happens_if_this_is_left_alone():
    """The absence, controlled by the clause it replaced."""
    assert CONSEQUENCE_OF_INACTION not in collapsed(DESCRIPTIONS["severity"])
    assert CONSEQUENCE_OF_INACTION in collapsed(
        SUPERSEDED_DESCRIPTIONS["severity"])


def test_every_severity_level_is_given_a_defect_reading_and_a_work_reading():
    """Both readings at every level, so no existing defect brief changes
    meaning and no brief for work that is wanted has to guess.

    The control is the description this replaced, in which the same scan reports
    all three: it gave each level a defect reading and no other.
    """
    assert severity_levels_missing_a_reading(DESCRIPTIONS["severity"],
                                             SEVERITIES) == []
    assert severity_levels_missing_a_reading(
        SUPERSEDED_DESCRIPTIONS["severity"], SEVERITIES) \
        == sorted(str(level) for level in SEVERITIES)


def test_severity_still_says_it_is_payload_and_is_neither_effort_nor_confidence():
    """The two sentences the widening had to keep: what the field is not, and
    why it is outside the identity."""
    described = collapsed(DESCRIPTIONS["severity"]).lower()
    assert "neither effort nor confidence" in described
    assert "payload rather than identity" in described
    assert f"may not be {max(SEVERITIES)} unless its confidence is high" \
        in described


def test_confidence_asks_about_the_judgement_the_brief_makes():
    """No longer only whether the finding is real, and still a separate axis.

    The control is the description this replaced, which fails both halves of
    the first assertion: it named no judgement and no work.
    """
    described = collapsed(DESCRIPTIONS["confidence"]).lower()
    assert "judgement" in described
    assert any(word in described for word in WORK_WORDS)
    assert "separate from severity" in described

    superseded = collapsed(SUPERSEDED_CONFIDENCE).lower()
    assert "judgement" not in superseded
    assert not any(word in superseded for word in WORK_WORDS)


def test_the_category_description_points_at_where_each_kind_is_defined():
    """Where it is said: the description names the vocabulary its category
    refers to, and that vocabulary gives every kind that is not a defect a
    definition of its own, as it does every kind."""
    described = collapsed(DESCRIPTIONS["category"])
    assert "kind of work" in described.lower()
    assert (f"schemas/{CATEGORY_VOCABULARY}{schema_validator.VOCABULARY_SUFFIX}"
            in described)
    others = [kind for kind in KINDS if not kind[schema_validator.ENTRY_DEFECT]]
    assert others
    for kind in others:
        assert kind[schema_validator.ENTRY_DEFINITION].strip(), kind
    assert "identity" in described


def test_the_two_mechanical_paragraphs_are_preserved_in_substance():
    """Neither depends on the premise this story widened: paths are bare because
    the query searches for the marker of a bare path, and the identity is what
    it is because a title drifts."""
    described = collapsed(BRIEF_SCHEMA["description"]).lower()
    assert "bare repository-relative paths" in described
    assert "marker" in described
    assert "line number" in described
    assert "filed under" in described
    for member in IDENTITY_MEMBERS:
        assert member in described, member


# --------------------------------------------------------------------------
# The two shipped prompts
# --------------------------------------------------------------------------


def prompt_text(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def inspector_prompt() -> str:
    return prompt_text(inspection.INSPECTOR_PROMPT)


def assist_prompt() -> str:
    return prompt_text("assist.md")


def rendered(template: str) -> str:
    """`template` with the placeholders `schema_context` supplies filled in,
    which is where every prompt that is told the kinds takes them from. The
    kinds are not in a template's own text, so a list of them is read here."""
    return context_assembler.render(
        template, context_assembler.schema_context(REPO_ROOT))


def test_the_inspector_prompt_lists_the_defect_kinds_as_the_vocabulary_spells_them():
    """Order and spelling both, because the prompt's list is what the Inspector
    chooses from and the schema's enum is what the choice is validated against:
    exactly the kinds the vocabulary marks as defects, in its order.

    The control is below: the same extraction over a copy of the prompt
    carrying a bullet for a category the schema does not accept reports it.
    """
    assert categories_the_prompt_lists(rendered(inspector_prompt())) \
        == DEFECT_KINDS


def test_the_inspector_prompt_lists_no_category_the_schema_does_not_accept():
    listed = categories_the_prompt_lists(rendered(inspector_prompt()))
    assert listed, "the rendered Inspector prompt lists no kind at all"
    assert set(listed) <= set(CATEGORIES), sorted(set(listed) - set(CATEGORIES))

    invented = "zzz-no-enum-carries-this-name"
    planted = rendered(inspector_prompt()).replace(
        f"- {listed[0]} — ",
        f"- {invented} — a kind of finding nothing declares.\n"
        f"- {listed[0]} — ", 1)
    reported = categories_the_prompt_lists(planted)
    assert invented in reported
    assert not set(reported) <= set(CATEGORIES)


def test_the_inspector_prompt_lists_no_kind_the_vocabulary_does_not_mark_a_defect():
    """Not an omission: the Inspector reads code and reports what is wrong with
    it, and neither a feature nobody built nor a rearrangement of what works is
    something it can find. The story leaves its behaviour alone.

    The control is the extraction above, shown reporting a bullet that is
    present; here the same extraction is silent about every kind the
    vocabulary does not mark as a defect, and the same kinds are shown
    reported once a bullet for each is planted.
    """
    text = rendered(inspector_prompt())
    listed = categories_the_prompt_lists(text)
    for category in OTHER_KINDS:
        assert category not in listed, category

    planted = text + "".join(f"\n- {category} — planted here.\n"
                             for category in OTHER_KINDS)
    assert set(OTHER_KINDS) <= set(categories_the_prompt_lists(planted))


def test_the_inspector_prompt_keeps_its_two_mechanical_rules():
    described = collapsed(inspector_prompt()).lower()
    assert "file:line" in described
    assert f"may not be severity {max(SEVERITIES)} unless its confidence is high" \
        in described


def test_the_inspector_prompt_keeps_its_slug_derivation_rule():
    described = collapsed(inspector_prompt())
    assert "kebab-case" in described
    assert "Name the defect, not the fix and not the file" in described
    assert "hyphen-separated" in described
    assert "filed under" in described


def test_the_slug_sentence_is_scoped_to_the_briefs_the_inspector_writes():
    """One sentence, and the only change this story makes to that prompt.

    It read as a claim about every brief while the Inspector was the only
    producer of them. The control is the shipped prompt with the unscoped
    sentence restored in the hard-wrapped form the file actually carried it in,
    so what is shown is that this comparison finds the sentence as it was
    written, line break and all — the silence above is then a fact about the
    text rather than about a search looking for something it could never match.
    """
    text = inspector_prompt()
    assert "Each brief you write carries a `slug`" in collapsed(text)
    assert collapsed(SUPERSEDED_SLUG_OPENING_AS_WRAPPED) not in collapsed(text)

    restored = text.replace(
        "Each brief you write carries a `slug`: a short kebab-case name for the\n"
        "defect itself.", SUPERSEDED_SLUG_OPENING_AS_WRAPPED, 1)
    assert restored != text
    assert collapsed(SUPERSEDED_SLUG_OPENING_AS_WRAPPED) in collapsed(restored)


def test_the_assist_prompt_says_a_brief_may_be_of_a_kind_that_is_not_a_defect():
    """One sentence saying that a brief is filed under one of the kinds and
    that only some of them are defects, rather than words scattered through
    the document: a prompt that mentions work in one paragraph and defects in
    another has not told its reader that a brief may be either. Since
    story-223 the sentence names no kind, and the kinds themselves, defects
    and the rest alike, reach the rendered prompt from the vocabulary, each
    with what it means."""
    sentences = collapsed(assist_prompt()).split(". ")
    saying_both = [sentence for sentence in sentences
                   if "defect" in sentence and "kinds" in sentence]
    assert saying_both, sentences

    handed = collapsed(rendered(assist_prompt()))
    for kind in KINDS:
        assert kind[schema_validator.ENTRY_NAME] in handed, kind
        assert collapsed(kind[schema_validator.ENTRY_DEFINITION]) in handed, kind


def test_the_assist_prompt_restates_severity_and_confidence_as_the_schema_does():
    """Agreement rather than similarity: each phrase asserted of the prompt is
    asserted of the schema description beside it, so the two cannot drift apart
    without one of the pairs going red."""
    stated = collapsed(assist_prompt()).lower()
    severity = collapsed(DESCRIPTIONS["severity"]).lower()
    confidence = collapsed(DESCRIPTIONS["confidence"]).lower()

    assert "how much the work matters" in stated
    assert "how much this work matters" in severity

    assert "how sure you are of the judgement" in stated
    assert "how sure the writer is of the judgement" in confidence

    assert CONSEQUENCE_OF_INACTION not in stated


def test_the_assist_prompt_still_names_the_schema_and_the_evidentiary_standard():
    stated = collapsed(assist_prompt())
    assert f"schemas/{inspection.BRIEF_SCHEMA}.schema.json" in stated
    assert "file:line" in stated
    assert "mandate" in stated


# --------------------------------------------------------------------------
# What the prompts may not say
#
# Two absences, each over a vocabulary of things a prompt could have drifted
# into and the schema does not declare. The limit is stated rather than implied:
# a name nobody thought of is not caught, which is why the field scan is run
# beside the declared-field membership check above rather than instead of it.
# --------------------------------------------------------------------------

#: Names a brief might plausibly have carried and does not. Each is searched
#: for the way a prompt names a *field* — backticked, or introduced by an
#: article — so a prompt telling the Inspector not to score a priority is not
#: mistaken for one declaring a priority field.
FIELDS_THE_SCHEMA_DOES_NOT_DECLARE = (
    "priority", "impact", "urgency", "owner", "assignee", "estimate",
    "status", "labels", "reporter", "component",
)

#: Values for the schema's three enum-valued fields that it does not accept.
#: Searched as bare words, since a prompt states an enum member as one.
VALUES_THE_SCHEMA_DOES_NOT_ACCEPT = (
    "critical", "blocker", "major", "minor", "trivial", "urgent",
    "unsure", "XS", "XL",
)


def fields_named(text: str, vocabulary) -> list[str]:
    """Every name in `vocabulary` the text names the way it names a field."""
    stated = collapsed(text).lower()
    return sorted(
        name for name in vocabulary
        if re.search(rf"`{re.escape(name.lower())}`"
                     rf"|\b(?:a|an|the|its)\s+{re.escape(name.lower())}\b",
                     stated)
    )


def values_named(text: str, vocabulary) -> list[str]:
    stated = collapsed(text).lower()
    return sorted(value for value in vocabulary
                  if re.search(rf"\b{re.escape(value.lower())}\b", stated))


PROMPT_NAMES = pytest.mark.parametrize(
    "prompt", [pytest.param(inspector_prompt, id=inspection.INSPECTOR_PROMPT),
               pytest.param(assist_prompt, id="assist.md")])


@PROMPT_NAMES
def test_neither_prompt_names_a_brief_field_the_schema_does_not_declare(prompt):
    """The absence, with the same scan shown reporting every one of them when
    they are planted in a copy of this prompt — so a silence here is a fact
    about what the prompt says rather than about a search over a vocabulary
    this text could never have matched."""
    assert fields_named(prompt(), FIELDS_THE_SCHEMA_DOES_NOT_DECLARE) == []

    planted = prompt() + "\n\nA brief also carries " + ", ".join(
        f"a {name}" for name in FIELDS_THE_SCHEMA_DOES_NOT_DECLARE) + ".\n"
    assert fields_named(planted, FIELDS_THE_SCHEMA_DOES_NOT_DECLARE) \
        == sorted(FIELDS_THE_SCHEMA_DOES_NOT_DECLARE)


@PROMPT_NAMES
def test_neither_prompt_states_an_enum_value_the_schema_does_not_accept(prompt):
    assert values_named(prompt(), VALUES_THE_SCHEMA_DOES_NOT_ACCEPT) == []

    planted = prompt() + "\n\nRate it " + ", ".join(
        VALUES_THE_SCHEMA_DOES_NOT_ACCEPT) + ".\n"
    assert values_named(planted, VALUES_THE_SCHEMA_DOES_NOT_ACCEPT) \
        == sorted(VALUES_THE_SCHEMA_DOES_NOT_ACCEPT)


def test_the_shipped_schema_is_the_one_these_assertions_read():
    """The subject named once, so a reader can see that nothing above validated
    a brief against a shape this module wrote for itself."""
    assert SHIPPED_BRIEF_SCHEMA.is_file()
    # The shipped file with its one vocabulary reference filled from the
    # shipped vocabulary is exactly what these assertions loaded.
    shipped = json.loads(SHIPPED_BRIEF_SCHEMA.read_text(encoding="utf-8"))
    category = shipped["properties"]["category"]
    del category[schema_validator.VOCABULARY_KEYWORD]
    category["enum"] = [kind[schema_validator.ENTRY_NAME] for kind in KINDS]
    assert shipped == BRIEF_SCHEMA
    assert inspection.BRIEF_SCHEMA in schema_validator.shipped_schemas()
