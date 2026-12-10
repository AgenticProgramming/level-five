"""The kinds a brief may be filed under are stated once, and every prompt,
schema and document naming them reads that one statement.

The kinds — the defects the Inspector files and the work somebody wants done
that is not a defect — used to be typed out in the brief's shape, twice more in
the verifier's result shape, as a list in the Inspector's prompt and again in
the assist agent's and the filing skill's words, with tests holding the copies
in agreement. The harness's own list now lives in one vocabulary file beside
the schemas, and a repository may name a file of its own in the same form,
which every reader then takes in its place; whether a reader takes a
repository's file is `tests/test_a_target_declares_the_kinds_its_briefs_are_filed_under.py`'s
subject. This module holds the claim about the harness's list from both
sides: that every reader handed no repository's file takes the kinds from the
vocabulary file, and that no shipped text carries a copy of its own.

Every reader is shown following the file rather than keeping a list of its own
by being run against a harness root this module builds, whose vocabulary
declares kinds this repository does not ship — in an order that is not sorted,
with a kind that is not a defect between kinds that are. A reader holding its own
copy would offer, accept or refuse the shipped kinds there, and each assertion
below would go red. The readers are the ones a brief or a verdict actually
passes through:

  * the brief schema and the verifier's result schema, loaded;
  * the Inspector's check of each finding it writes, which drops one the
    loaded shape refuses before anything is filed;
  * brief filing and brief fetch, which validate a brief through the loaded
    shape;
  * the check a finding of the verifier's own passes before it is filed as a
    brief, and the coordinator's check of a stage's artifacts against their
    schemas;
  * the Inspector's, the assist agent's and the verifiers' prompts, each
    rendered by the code that renders it for a run.

What the module also holds:

  * no shipped schema, prompt template or skill lists a kind, uses a kind's
    name as a kind, or restates a kind's definition; prose that happens to use
    an ordinary word that is also a kind's name is not a use of it;
  * the filing skill's account of what is being filed enumerates neither a
    brief's parts nor its kinds, and names the brief's shape and the vocabulary
    as where they are stated;
  * the loader fills each reference with the vocabulary's names in its order,
    a schema whose reference was never filled cannot validate anything, and a
    vocabulary that is missing, unreadable, not valid UTF-8, not JSON, empty,
    holding an entry without a name, a definition or the defect marker,
    repeating a name, or marking no kind as a defect is refused naming the
    file — loudly by the
    loader, the prompts and the coordinator, and as a refusal by brief filing
    and brief fetch, whose contracts are to raise on nothing;
  * the schema inventory covers the vocabulary file.

Every absence asserted here sits beside a control showing the same check
report the thing it is looking for: the scan of the shipped texts over copies
with every kind planted in them, the skill's readings over the paragraph it
replaced and the sentences that used to list kinds, the inventory reading over
copies of the schema directory that break it, and the readers over the invented
vocabulary, where the shipped kinds are the ones that must be refused.

The shipped schemas, prompt templates and skill are read live where they are
the subject — the claim is about what this repository ships — and
`tests/test_baseline_honesty.py` records that classification. Where a reader is
the subject instead, the vocabulary it reads is the fixture's, not the shipped
one. Nothing here invokes a model or resolves this repository's history.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

import conftest
from conftest import categories_the_prompt_lists, kinds_used_by, whole_word

import brief_filing
import context_assembler
import filed_query
import inspection
import schema_validator
import story_coordinator
import story_inspection

from test_brief_fetch import a_brief, fetched, refused, with_a_brief
from test_inspection import (
    MIRROR_WORKFLOW,
    UNDEFINED_WORKFLOW,
    brief as a_finding,
    harness_mirror,
    inspecting,
    writes,
)
from test_the_assist_agent_receives_the_brief_schema_and_the_workflows import (
    ASSIST_TEMPLATE,
    appended,
    launching,
)
from test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it import (
    CLASSIFICATION,
    OWN,
    verdict,
)
from test_a_routed_finding_is_repaired_unless_the_verdict_says_why import (
    verifier_prompts,
)

REPO_ROOT = conftest.HARNESS_ROOT
SHIPPED_SCHEMAS = REPO_ROOT / "schemas"
SHIPPED_PROMPTS = REPO_ROOT / "prompts"
SHIPPED_PLUGIN = REPO_ROOT / "plugin"

#: What one entry of a vocabulary carries, and where the entries sit, read off
#: the loader rather than spelled here.
NAME = schema_validator.ENTRY_NAME
DEFINITION = schema_validator.ENTRY_DEFINITION
DEFECT = schema_validator.ENTRY_DEFECT
ENTRIES = schema_validator.VOCABULARY_ENTRIES
KEYWORD = schema_validator.VOCABULARY_KEYWORD
SUFFIX = schema_validator.VOCABULARY_SUFFIX

#: The placeholders the renderings of the kinds are handed in under: every
#: kind, and the defect kinds alone.
EVERY_KIND_KEY = context_assembler.BRIEF_CATEGORIES_KEY
DEFECT_KIND_KEY = context_assembler.DEFECT_CATEGORIES_KEY


def placeholder(key: str) -> str:
    return "{{" + key + "}}"


# --------------------------------------------------------------------------
# Where the shapes refer to the vocabulary
#
# Read off the raw schema files rather than named, so a schema that comes to
# refer to the vocabulary is covered by every assertion below without this
# module being told about it.
# --------------------------------------------------------------------------


def references(node: object, path: tuple = ()) -> list[tuple[tuple, str]]:
    """Every node of a raw schema that refers to a vocabulary, as the path to
    the node and the vocabulary it names. Walked through properties and items,
    which is everywhere a validated value can be reached."""
    if not isinstance(node, dict):
        return []
    found = []
    if KEYWORD in node:
        found.append((path, node[KEYWORD]))
    for name, child in (node.get("properties") or {}).items():
        found += references(child, path + ("properties", name))
    found += references(node.get("items"), path + ("items",))
    return found


def node_at(schema: dict, path: tuple) -> dict:
    for key in path:
        schema = schema[key]
    return schema


def raw_schema(name: str, root: Path = REPO_ROOT) -> dict:
    """One schema file as it is written, its references unfilled."""
    return json.loads((root / "schemas" / f"{name}.schema.json")
                      .read_text(encoding="utf-8"))


#: Every shipped schema that refers to a vocabulary.
REFERRING = tuple(name for name in schema_validator.shipped_schemas()
                  if references(raw_schema(name)))

#: Where the brief schema refers to one: the field a brief's kind is written
#: in, and the vocabulary it names.
BRIEF_REFERENCES = references(raw_schema(inspection.BRIEF_SCHEMA))
FIELD = BRIEF_REFERENCES[0][0][-1]
VOCABULARY = BRIEF_REFERENCES[0][1]

#: The kinds this repository ships, and their names.
SHIPPED_KINDS = schema_validator.load_vocabulary(VOCABULARY)
SHIPPED_NAMES = [kind[NAME] for kind in SHIPPED_KINDS]


def test_the_brief_and_the_verdict_refer_to_one_vocabulary_the_prompts_render():
    """The premise everything below rests on, asserted rather than assumed:
    the brief schema refers to the vocabulary at one field, at least one other
    shape refers to it too, every reference in every shipped schema names that
    one vocabulary, and the prompts are rendered from the same file a brief is
    held to."""
    assert len(BRIEF_REFERENCES) == 1, BRIEF_REFERENCES
    assert inspection.BRIEF_SCHEMA in REFERRING, REFERRING
    assert len(REFERRING) > 1, REFERRING
    named = {vocabulary for name in REFERRING
             for _, vocabulary in references(raw_schema(name))}
    assert named == {VOCABULARY}, named
    assert context_assembler.BRIEF_CATEGORIES_VOCABULARY == VOCABULARY


# --------------------------------------------------------------------------
# A harness root whose vocabulary is this module's
# --------------------------------------------------------------------------

#: Kinds no vocabulary this repository ships declares. Not in sorted order,
#: and with a kind that is not a defect between kinds that are, so "in the
#: vocabulary's order" and "the defects alone" are each something a reader can
#: get wrong here. Every name is coined, so a whole-word search for one is a
#: search for that kind and nothing else.
INVENTED_KINDS = (
    {NAME: "zzz-an-invented-defect",
     DEFINITION: "the first thing this fixture calls broken, and nothing "
                 "this repository ships calls it.",
     DEFECT: True},
    {NAME: "aaa-invented-work-wanted",
     DEFINITION: "work this fixture wants done that nothing is failing to do.",
     DEFECT: False},
    {NAME: "mmm-another-invented-defect",
     DEFINITION: "the second thing this fixture calls broken, which no "
                 "shipped prompt describes.",
     DEFECT: True},
)
INVENTED_NAMES = [kind[NAME] for kind in INVENTED_KINDS]
INVENTED_DEFECTS = [kind[NAME] for kind in INVENTED_KINDS if kind[DEFECT]]
INVENTED_OTHERS = [kind[NAME] for kind in INVENTED_KINDS if not kind[DEFECT]]

# What every reader assertion here, and in the modules importing this
# vocabulary, rests on: a shipped kind among the invented ones would let a
# reader keeping its own list pass, a sorted list would let a reader that sorts
# pass, and a list without both defects and non-defects would let a reader
# that ignores the marker pass.
assert not set(INVENTED_NAMES) & set(SHIPPED_NAMES), (
    "an invented kind is one this repository ships, so a shipped kind accepted "
    "under the invented vocabulary could be a reader that never read it")
assert INVENTED_NAMES != sorted(INVENTED_NAMES), (
    "the invented kinds are in sorted order, so a reader that sorts them would "
    "look like one keeping the vocabulary's order")
assert INVENTED_DEFECTS and INVENTED_OTHERS, (
    "the invented kinds lack a defect or a non-defect, so a reader ignoring the "
    "defect marker could not be told apart from one reading it")


def vocabulary_path(root: Path) -> Path:
    return root / "schemas" / f"{VOCABULARY}{SUFFIX}"


def harness_declaring(tmp_path: Path, kinds=INVENTED_KINDS, *,
                      name: str = "invented-kinds-harness") -> Path:
    """A harness root carrying this repository's schemas and prompt templates
    and a vocabulary declaring `kinds` in place of the shipped one.

    Built on the mirror `tests/test_inspection.py` provides, which writes the
    rules and the workflow definitions; the schema directory is a copy rather
    than the mirror's link, so the vocabulary in it can be the fixture's, and
    every shipped template is copied in over the mirror's own Inspector prompt,
    because the templates are what is being rendered.
    """
    root = Path(tmp_path) / name
    shutil.copytree(SHIPPED_SCHEMAS, root / "schemas",
                    copy_function=story_coordinator.copy_with_current_access_time)
    harness_mirror(tmp_path, name=name)
    for template in SHIPPED_PROMPTS.glob("*.md"):
        shutil.copyfile(template, root / "prompts" / template.name)
    vocabulary_path(root).write_text(
        json.dumps({ENTRIES: [dict(kind) for kind in kinds]}, indent=2) + "\n",
        encoding="utf-8")
    return root


@pytest.fixture
def invented_root(tmp_path) -> Path:
    return harness_declaring(tmp_path)


# ==========================================================================
# The loader: the fill, and a reference left unfilled
# ==========================================================================


@pytest.mark.parametrize("name", REFERRING)
def test_loading_fills_every_reference_with_the_vocabularys_names_in_order(
        name, invented_root):
    """Each node that referred to the vocabulary is given exactly its names,
    in its order, and carries the reference no longer; every other part of the
    schema is as the file wrote it. Read against the invented vocabulary, so
    names the loader typed out for itself would be visible here."""
    raw = raw_schema(name, invented_root)
    loaded = schema_validator.load_schema(name, invented_root)
    referring = references(raw)
    assert referring, name

    for path, _ in referring:
        node = node_at(loaded, path)
        assert node["enum"] == INVENTED_NAMES, (name, path)
        assert KEYWORD not in node, (name, path)
    assert references(loaded) == []

    # Put each reference back where the enum now stands, and what is left is
    # the file as written: the fill changed those nodes and nothing else.
    for path, named in referring:
        node = node_at(loaded, path)
        del node["enum"]
        node[KEYWORD] = named
    assert loaded == raw


@pytest.mark.parametrize("name", REFERRING)
def test_a_schema_whose_reference_was_never_filled_cannot_validate(name):
    """Read raw, a schema still carrying its reference raises rather than
    validating anything, exactly as a schema carrying any other keyword the
    validator cannot honour does — which is what keeps a reference from ever
    being silently ignored. The control is the same instance against the same
    schema loaded, which validates without raising."""
    raw = raw_schema(name)
    with pytest.raises(ValueError) as unfilled:
        schema_validator.validate({}, raw)
    assert KEYWORD in str(unfilled.value)

    # Any keyword outside what the validator honours is refused the same way,
    # and the reference is refused as one of them.
    unhonoured = {"type": "object", "zzz-a-keyword-nothing-honours": True}
    with pytest.raises(ValueError) as other:
        schema_validator.validate({}, unhonoured)
    assert str(unfilled.value).split(":")[0] == str(other.value).split(":")[0]

    schema_validator.validate({}, schema_validator.load_schema(name))


# ==========================================================================
# A vocabulary that cannot be used is refused, naming the file
# ==========================================================================

#: Stand-ins for a vocabulary that is not a well-formed document at all.
MISSING = object()
UNREADABLE = object()


def without(field: str) -> dict:
    kinds = [dict(kind) for kind in INVENTED_KINDS]
    del kinds[0][field]
    return {ENTRIES: kinds}


def with_first(field: str, value) -> dict:
    kinds = [dict(kind) for kind in INVENTED_KINDS]
    kinds[0][field] = value
    return {ENTRIES: kinds}


def with_a_byte_that_is_not_utf8() -> bytes:
    """The fixture's well-formed vocabulary, written out, with one byte no
    UTF-8 text can hold put inside its first name — so the only thing wrong
    with the file is how it is encoded."""
    written = json.dumps({ENTRIES: [dict(kind) for kind in INVENTED_KINDS]})
    first = json.dumps(INVENTED_NAMES[0]).encode("ascii")
    assert first in written.encode("ascii")
    return written.encode("ascii").replace(first, first[:-1] + b"\xff\"", 1)


#: Every way a vocabulary can fail to be one, each written over the fixture's
#: well-formed vocabulary. Bytes are written as they stand, a string as UTF-8
#: text, and a document as JSON.
MALFORMED = {
    "missing": MISSING,
    "unreadable": UNREADABLE,
    "not valid UTF-8": with_a_byte_that_is_not_utf8(),
    "not JSON": '{"' + ENTRIES + '": [ half written',
    "an empty file": "",
    "not an object": json.dumps([dict(kind) for kind in INVENTED_KINDS]),
    "carrying no kinds": {},
    "an empty list of kinds": {ENTRIES: []},
    "a kind that is not an object": {ENTRIES: [INVENTED_NAMES[0]]},
    "an entry without a name": without(NAME),
    "an entry with an empty name": with_first(NAME, ""),
    "an entry without a definition": without(DEFINITION),
    "an entry with a blank definition": with_first(DEFINITION, "   "),
    "an entry without the defect marker": without(DEFECT),
    "a defect marker that is not true or false": with_first(DEFECT, "yes"),
    "a repeated name": {ENTRIES: [dict(kind) for kind in INVENTED_KINDS] + [
        {**INVENTED_KINDS[-1], DEFINITION: "the same name, said again."}]},
    "no kind marked as a defect": {ENTRIES: [
        {**kind, DEFECT: False} for kind in INVENTED_KINDS]},
}


def harness_with_malformed(tmp_path: Path, case: str) -> tuple[Path, Path]:
    """The invented root with its vocabulary broken the way `case` names."""
    root = harness_declaring(tmp_path, name="malformed-kinds-harness")
    path = vocabulary_path(root)
    broken = MALFORMED[case]
    path.unlink()
    if broken is UNREADABLE:
        path.mkdir()
    elif isinstance(broken, bytes):
        path.write_bytes(broken)
    elif isinstance(broken, str):
        path.write_text(broken, encoding="utf-8")
    elif broken is not MISSING:
        path.write_text(json.dumps(broken), encoding="utf-8")
    return root, path


CASES = pytest.mark.parametrize("case", sorted(MALFORMED))


@CASES
def test_the_loader_refuses_the_vocabulary_naming_its_file(case, tmp_path):
    """The reading every other reader goes through, refusing on its own."""
    root, path = harness_with_malformed(tmp_path, case)
    with pytest.raises(ValueError) as refused_here:
        schema_validator.load_vocabulary(VOCABULARY, root)
    assert str(path) in str(refused_here.value), case


@CASES
def test_no_shape_referring_to_it_loads_and_no_prompt_is_rendered(
        case, tmp_path):
    """The loud failures: every shape that refers to the vocabulary, and the
    context every prompt's kinds come from, raise naming the file rather than
    going on with a partial or an empty list — as they do for a malformed
    schema. The Inspector's render is one of those prompts and fails the same
    way."""
    root, path = harness_with_malformed(tmp_path, case)
    for name in REFERRING:
        with pytest.raises(ValueError) as loading:
            schema_validator.load_schema(name, root)
        assert str(path) in str(loading.value), (case, name)
    with pytest.raises(ValueError) as rendering:
        context_assembler.schema_context(root)
    assert str(path) in str(rendering.value), case
    with pytest.raises(ValueError) as inspecting:
        inspector_prompt(root, tmp_path)
    assert str(path) in str(inspecting.value), case


@CASES
def test_the_coordinators_artifact_check_fails_loudly(case, tmp_path,
                                                      monkeypatch):
    """The coordinator checks a stage's artifacts against the schemas this
    harness ships, resolved beside the validator; pointed at the broken root,
    the check raises naming the file rather than passing a verdict it could
    not hold to anything."""
    root, path = harness_with_malformed(tmp_path, case)
    run_dir, stage = a_stage_that_wrote(tmp_path, a_verdict_classifying(
        INVENTED_NAMES[0]))
    monkeypatch.setattr(schema_validator, "HARNESS_ROOT", root)
    with pytest.raises(ValueError) as checking:
        story_coordinator._schema_violation(run_dir, stage)
    assert str(path) in str(checking.value), case


@CASES
def test_brief_filing_reports_it_as_a_refusal_naming_the_file(case, tmp_path):
    """Filing raises on nothing, so the shape it could not load comes back as
    an outcome of its own naming the file — never as the brief being malformed,
    because nothing about the brief was judged."""
    root, path = harness_with_malformed(tmp_path, case)
    outcome = brief_filing.file_brief(
        a_brief(**{FIELD: INVENTED_NAMES[0]}, workflow=MIRROR_WORKFLOW),
        {}, tmp_path, root)
    assert outcome.outcome == brief_filing.SHAPE_UNREADABLE, outcome
    assert outcome.outcome != brief_filing.MALFORMED
    assert str(path) in outcome.detail, (case, outcome.detail)
    assert not outcome.filed


@CASES
def test_brief_fetch_reports_it_as_a_refusal_naming_the_file(case, tmp_path):
    """Fetch raises on nothing either, and its refusal says the harness's own
    shape could not be loaded rather than that the brief failed it."""
    root, path = harness_with_malformed(tmp_path, case)
    answer = fetched(with_a_brief(tmp_path / "answers", a_brief(
        **{FIELD: INVENTED_NAMES[0]}, workflow=MIRROR_WORKFLOW)), tmp_path, root)
    assert refused(answer), answer
    assert str(path) in answer.reason, (case, answer.reason)


# ==========================================================================
# Every reader takes the kinds from the vocabulary
# ==========================================================================


def own_finding(kind: str) -> dict:
    """One finding of the verifier's own, classified under `kind` — the
    finding the other module builds, with only its kind changed."""
    return {**OWN, CLASSIFICATION: {**OWN[CLASSIFICATION], FIELD: kind}}


def a_verdict_classifying(kind: str) -> dict:
    """A passing verdict carrying that one finding."""
    return verdict(repair=[own_finding(kind)])


#: The shape a verdict is checked against: of the shapes referring to the
#: vocabulary, the one a verdict satisfies, found rather than named and found
#: against this repository's own schemas, before any test points the validator
#: anywhere else.
VERDICT_SHAPES = [name for name in REFERRING if name != inspection.BRIEF_SCHEMA
                  and not schema_validator.validate(
                      verdict(), schema_validator.load_schema(name, REPO_ROOT))]


def a_stage_that_wrote(tmp_path: Path, document: dict) -> tuple[Path, dict]:
    """A run directory holding one artifact, and a stage declaring it against
    the verdict's shape."""
    assert len(VERDICT_SHAPES) == 1, VERDICT_SHAPES
    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    artifact = "zzz-the-verdict-this-test-wrote.json"
    (run_dir / artifact).write_text(json.dumps(document), encoding="utf-8")
    return run_dir, {"schemas": {artifact: VERDICT_SHAPES[0]}}


@pytest.mark.parametrize("name", REFERRING)
def test_each_shape_accepts_an_invented_kind_and_refuses_a_shipped_one(
        name, invented_root):
    """A refusal carries exactly the message the same node gives with the
    invented kinds written into it as an enum — the field's path, every
    allowed value, and what was found — which is what a kind outside the list
    was told when the list was written into the schema."""
    loaded = schema_validator.load_schema(name, invented_root)
    for path, _ in references(raw_schema(name, invented_root)):
        node = node_at(loaded, path)
        written_in = {**{key: value for key, value in node.items()
                         if key != "enum"}, "enum": list(INVENTED_NAMES)}
        for invented in INVENTED_NAMES:
            assert schema_validator.validate(invented, node) == [], invented
        for shipped in SHIPPED_NAMES:
            problems = schema_validator.validate(shipped, node)
            assert problems, shipped
            assert problems == schema_validator.validate(shipped, written_in)


def test_brief_filing_holds_a_brief_to_the_vocabulary(invented_root, tmp_path):
    """An invented kind passes the shape and goes on to the next check — here
    the workflow, which the brief names undefined so nothing is queued — while
    a shipped kind is refused as malformed, naming the field."""
    accepted = brief_filing.file_brief(
        a_brief(**{FIELD: INVENTED_NAMES[-1]}, workflow=UNDEFINED_WORKFLOW),
        {}, tmp_path, invented_root)
    assert accepted.outcome == brief_filing.UNKNOWN_WORKFLOW, accepted

    for shipped in SHIPPED_NAMES:
        refused_here = brief_filing.file_brief(
            a_brief(**{FIELD: shipped}, workflow=UNDEFINED_WORKFLOW),
            {}, tmp_path, invented_root)
        assert refused_here.outcome == brief_filing.MALFORMED, refused_here
        assert f"$.{FIELD}" in refused_here.detail, refused_here.detail


def test_brief_fetch_holds_a_brief_to_the_vocabulary(invented_root, tmp_path):
    """The same, through the fetch a plan is made from: a brief of an invented
    kind comes back whole, and one of a shipped kind is refused, naming the
    field."""
    accepted = fetched(with_a_brief(tmp_path / "invented", a_brief(
        **{FIELD: INVENTED_NAMES[-1]}, workflow=MIRROR_WORKFLOW)),
        tmp_path, invented_root)
    assert accepted.fetched is True, accepted.reason

    shipped = fetched(with_a_brief(tmp_path / "shipped", a_brief(
        **{FIELD: SHIPPED_NAMES[0]}, workflow=MIRROR_WORKFLOW)),
        tmp_path, invented_root)
    assert refused(shipped), shipped
    assert FIELD in shipped.reason, shipped.reason


def test_a_finding_of_the_verifiers_own_is_held_to_the_vocabulary(
        invented_root):
    """The check a finding the verifier raised itself passes before it is
    filed as a brief: its kind must be one the vocabulary declares."""
    vocabulary = story_inspection._brief_vocabulary(invented_root)
    assert list(vocabulary[FIELD]) == INVENTED_NAMES

    assert story_inspection.own_classification_problem(
        {"finding": own_finding(INVENTED_NAMES[0])}, vocabulary) == ""
    problem = story_inspection.own_classification_problem(
        {"finding": own_finding(SHIPPED_NAMES[0])}, vocabulary)
    assert FIELD in problem, problem


def test_the_inspectors_check_of_each_finding_holds_it_to_the_vocabulary(
        invented_root, tmp_path):
    """The check every finding the Inspector writes passes before it is
    filed, driven through a whole inspection against the invented root: a
    finding of an invented kind is filed, and beside it a finding of each
    kind this repository ships is dropped as malformed, named by its slug and
    by the field it failed."""
    invented = a_finding(slug="of-an-invented-kind",
                         **{FIELD: INVENTED_DEFECTS[0]})
    shipped = [a_finding(slug=f"of-the-shipped-kind-{name}", **{FIELD: name})
               for name in SHIPPED_NAMES]

    found = inspecting(tmp_path, act=writes(invented, *shipped),
                       harness=invented_root)

    assert found.filed_slugs == [invented["slug"]], found.report.dropped
    dropped = found.dropped(inspection.MALFORMED)
    assert len(dropped) == len(shipped), found.report.dropped
    for finding, drop in zip(shipped, dropped):
        assert drop.detail.startswith(f"{finding['slug']}:"), drop.detail
        assert f"$.{FIELD}" in drop.detail, drop.detail


def test_the_coordinators_artifact_check_holds_a_verdict_to_the_vocabulary(
        invented_root, tmp_path, monkeypatch):
    """A verdict classifying its own finding under an invented kind passes
    the coordinator's check against the root's shapes; the same verdict under
    a shipped kind is reported, naming the field."""
    monkeypatch.setattr(schema_validator, "HARNESS_ROOT", invented_root)

    run_dir, stage = a_stage_that_wrote(tmp_path / "invented",
                                        a_verdict_classifying(INVENTED_NAMES[1]))
    assert story_coordinator._schema_violation(run_dir, stage) is None

    run_dir, stage = a_stage_that_wrote(tmp_path / "shipped",
                                        a_verdict_classifying(SHIPPED_NAMES[-1]))
    violation = story_coordinator._schema_violation(run_dir, stage)
    assert violation and f".{FIELD}" in violation, violation


# --------------------------------------------------------------------------
# The prompts
# --------------------------------------------------------------------------

#: Every text under prompts/, by file name, as it ships.
PROMPT_FILES = {path.name: path.read_text(encoding="utf-8")
                for path in sorted(SHIPPED_PROMPTS.glob("*.md"))}

#: Every shipped template an agent's prompt is rendered from, by name, as the
#: agent is given it: each shared text the template names put in its place. A
#: shared text is no agent's prompt, so none is here by itself; what one says
#: is asked of every template naming it.
TEMPLATES = {name: conftest.prompt_as_given(name) for name in PROMPT_FILES
             if name not in context_assembler.SHARED_TEXTS.values()}

#: The placeholder each shape referring to the vocabulary is handed in under,
#: derived the way `schema_context` derives it from the file name.
REFERRING_PLACEHOLDERS = [placeholder(name.replace("-", "_") + "_schema")
                          for name in REFERRING]
KIND_PLACEHOLDERS = (placeholder(EVERY_KIND_KEY), placeholder(DEFECT_KIND_KEY))


def untold(templates: dict[str, str]) -> list[str]:
    """Every template handed a shape whose category refers to the vocabulary
    and handed neither rendering of the kinds — a prompt asked to write such a
    category while told none of the values it may take."""
    return sorted(
        name for name, text in templates.items()
        if any(shape in text for shape in REFERRING_PLACEHOLDERS)
        and not any(kinds in text for kinds in KIND_PLACEHOLDERS))


#: The templates told the kinds, each rendered by its own reader below.
TOLD = sorted(name for name, text in TEMPLATES.items()
              if any(kinds in text for kinds in KIND_PLACEHOLDERS))


def test_every_prompt_handed_such_a_shape_is_told_the_kinds():
    """The shapes no longer list the kinds, so a prompt handed one is told
    them beside it. The control strips the kinds from each such template in
    turn and shows the same reading report it. The prompts told them include
    the Inspector's, the assist agent's and every shipped workflow's
    verifier's, so the cases below cannot lose one of those unnoticed."""
    assert untold(TEMPLATES) == []
    handed = [name for name, text in TEMPLATES.items()
              if any(shape in text for shape in REFERRING_PLACEHOLDERS)]
    assert handed, "no shipped template is handed a shape referring to it"
    for name in handed:
        stripped = dict(TEMPLATES)
        for kinds in KIND_PLACEHOLDERS:
            stripped[name] = stripped[name].replace(kinds, "")
        assert untold(stripped) == [name], name
    assert {inspection.INSPECTOR_PROMPT, ASSIST_TEMPLATE,
            *(prompt.name for prompt in verifier_prompts())} <= set(TOLD), TOLD


def inspector_prompt(root: Path, tmp_path: Path) -> str:
    """The Inspector's prompt as an inspection renders it from `root`."""
    return inspection._render(
        root, tmp_path, {}, inspection.Scope(path="", kind=inspection.SOURCE),
        (), filed_query.Answer(answered=False, reason="no query ran here"),
        tmp_path / "findings.json")


def stage_prompt(root: Path, tmp_path: Path, template: str) -> str:
    """A stage's prompt as the coordinator renders one: the context
    `build_context` assembles from `root`, rendered into the template a built
    stage declares."""
    workflow = conftest.build_workflow(conftest.workflow_stage(
        name=conftest.VERIFYING_STAGE, prompt=template))
    context = context_assembler.build_context(
        story_text="", story={}, run_dir=tmp_path / "run",
        target_root=tmp_path / "target", harness_root=root, config={},
        rules={"blocked_paths": []}, workflow=workflow, retry_count=0)
    return context_assembler.render(
        context_assembler.load_template(root, template), context)


def rendered_by_its_reader(template: str, root: Path, tmp_path: Path,
                           monkeypatch) -> str:
    """`template` rendered by the code that renders it for a run: the
    inspection for the Inspector's, the launcher for the assist agent's, and
    the coordinator's stage render for every other."""
    if template == inspection.INSPECTOR_PROMPT:
        return inspector_prompt(root, tmp_path)
    if template == ASSIST_TEMPLATE:
        return appended(launching(monkeypatch, harness_root=root))
    return stage_prompt(root, tmp_path, template)


def line_naming(text: str, name: str) -> str:
    lines = [line for line in text.splitlines()
             if re.search(whole_word(name), line)]
    assert len(lines) == 1, (name, lines)
    return lines[0]


@pytest.mark.parametrize("template", TOLD)
def test_each_prompt_told_the_kinds_is_told_the_vocabularys(
        template, invented_root, tmp_path, monkeypatch):
    """Rendered against the invented vocabulary, each prompt offers exactly
    what that vocabulary declares and none of the kinds this repository ships:
    a prompt handed the defect kinds lists exactly those, each with its
    definition, in the vocabulary's order, and no other kind; a prompt handed
    every kind carries every one, in order, each with its definition and the
    rendering that says whether it is a defect."""
    text = TEMPLATES[template]
    rendered = rendered_by_its_reader(template, invented_root, tmp_path,
                                      monkeypatch)

    if placeholder(DEFECT_KIND_KEY) in text:
        assert categories_the_prompt_lists(rendered) == INVENTED_DEFECTS
        for kind in INVENTED_KINDS:
            if kind[DEFECT]:
                assert kind[DEFINITION] in line_naming(rendered, kind[NAME])
    if placeholder(EVERY_KIND_KEY) in text:
        every = context_assembler.brief_category_context(invented_root)[
            EVERY_KIND_KEY]
        assert every in rendered
        at = [rendered.find(kind[NAME]) for kind in INVENTED_KINDS]
        assert -1 not in at and at == sorted(at), at
        for kind in INVENTED_KINDS:
            assert kind[DEFINITION] in line_naming(rendered, kind[NAME])
    else:
        for name in INVENTED_OTHERS:
            assert re.search(whole_word(name), rendered) is None, name

    assert kinds_used_by(rendered, SHIPPED_NAMES) == []


def test_the_rendering_of_every_kind_says_whether_each_is_a_defect(tmp_path):
    """Said without this module spelling how: each kind's line, with its name
    and its definition taken out, leaves what the rendering says of its
    marker, and that remainder is one thing for every defect and another for
    every kind that is not. Flipping every marker flips every remainder and
    leaves the names and definitions where they were."""
    def remainders(kinds, name: str) -> list[str]:
        root = harness_declaring(tmp_path, kinds, name=name)
        lines = context_assembler.brief_category_context(root)[
            EVERY_KIND_KEY].splitlines()
        assert len(lines) == len(kinds), lines
        left = []
        for line, kind in zip(lines, kinds):
            assert kind[NAME] in line and kind[DEFINITION] in line, line
            left.append(line.replace(kind[NAME], "").replace(
                kind[DEFINITION], ""))
        return left

    left = remainders(INVENTED_KINDS, "as-declared")
    by_marker = {marker: {one for one, kind in zip(left, INVENTED_KINDS)
                          if kind[DEFECT] == marker} for marker in (True, False)}
    assert len(by_marker[True]) == 1 and len(by_marker[False]) == 1, by_marker
    assert by_marker[True] != by_marker[False]

    flipped = [{**kind, DEFECT: not kind[DEFECT]} for kind in INVENTED_KINDS]
    for before, after, kind in zip(left, remainders(flipped, "flipped"),
                                   INVENTED_KINDS):
        assert before != after, kind[NAME]


# ==========================================================================
# No shipped schema, prompt template or skill carries a copy
# ==========================================================================

#: Every shipped text the criterion names, as it ships: each schema the
#: inventory declares, each prompt template, and each skill.
SHIPPED_TEXTS = {
    **{f"schemas/{name}.schema.json":
       (SHIPPED_SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8")
       for name in schema_validator.shipped_schemas()},
    **{f"prompts/{name}": text for name, text in PROMPT_FILES.items()},
    **{str(path.relative_to(REPO_ROOT)): path.read_text(encoding="utf-8")
       for path in sorted(SHIPPED_PLUGIN.glob("skills/*/SKILL.md"))},
}


def flat(text: str) -> str:
    return " ".join(text.split()).lower()


def copies_in(text: str, kinds=SHIPPED_KINDS) -> list[str]:
    """Every kind `text` carries a copy of: its name used as a kind, by the
    reading the suite shares, or its definition restated whole."""
    named = kinds_used_by(text, [kind[NAME] for kind in kinds])
    restated = [kind[NAME] for kind in kinds
                if flat(kind[DEFINITION]).rstrip(".") in flat(text)]
    return sorted(set(named) | set(restated))


def enumerated_in(schema: object) -> set:
    """Every value any enum anywhere in a parsed schema allows."""
    found: set = set()
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "enum" and isinstance(value, list):
                found |= {one for one in value if isinstance(one, str)}
            else:
                found |= enumerated_in(value)
    elif isinstance(schema, list):
        for value in schema:
            found |= enumerated_in(value)
    return found


def test_the_scan_reads_every_kind_of_shipped_text():
    """What the absence below is an absence over: schemas, prompt templates
    and at least one skill, and the vocabulary itself is none of them."""
    assert any(rel.startswith("schemas/") for rel in SHIPPED_TEXTS)
    assert any(rel.startswith("prompts/") for rel in SHIPPED_TEXTS)
    assert any(rel.endswith("SKILL.md") for rel in SHIPPED_TEXTS)
    assert not any(rel.endswith(SUFFIX) for rel in SHIPPED_TEXTS)
    assert SHIPPED_KINDS


@pytest.mark.parametrize("rel", sorted(SHIPPED_TEXTS))
def test_no_shipped_text_carries_a_copy_of_the_kinds(rel):
    """The absence, and its control: the same text with every kind planted
    in it, as the Inspector's prompt used to carry them — each name at the
    head of a bullet followed by its definition — is reported for every one."""
    assert copies_in(SHIPPED_TEXTS[rel]) == [], rel

    planted = SHIPPED_TEXTS[rel] + "\n" + "".join(
        f"- {kind[NAME]} — {kind[DEFINITION]}\n" for kind in SHIPPED_KINDS)
    assert copies_in(planted) == sorted(SHIPPED_NAMES), rel


@pytest.mark.parametrize("rel", sorted(SHIPPED_TEXTS))
def test_an_ordinary_use_of_a_word_that_is_a_kind_is_not_a_copy(rel):
    """Most kinds are ordinary words, and prose using one for the thing it
    ordinarily means has copied nothing. Each such word planted in ordinary
    use is passed over; the same word planted as a label is reported."""
    ordinary = [kind for kind in SHIPPED_KINDS
                if not conftest.coined_name(kind[NAME])]
    assert ordinary, "the vocabulary holds no kind that is an ordinary word"
    for kind in ordinary:
        used = SHIPPED_TEXTS[rel] + (
            f"\nNothing here trades {kind[NAME]} for speed, and the "
            f"{kind[NAME]} of the change is its own.\n")
        assert copies_in(used) == [], (rel, kind[NAME])
        labelled = used + f"\nIs this a {kind[NAME]} problem?\n"
        assert copies_in(labelled) == [kind[NAME]], (rel, kind[NAME])


@pytest.mark.parametrize("name", schema_validator.shipped_schemas())
def test_no_shipped_schema_enumerates_a_kind(name):
    """A list of the kinds written back into any schema as allowed values,
    whatever the words around it, is a second copy. The control writes the
    kinds into a copy of the schema as an enum and shows them reported."""
    raw = raw_schema(name)
    assert enumerated_in(raw) & set(SHIPPED_NAMES) == set(), name

    planted = {**raw, "properties": {**raw.get("properties", {}),
                                     "zzz-planted": {"enum": SHIPPED_NAMES}}}
    assert enumerated_in(planted) & set(SHIPPED_NAMES) == set(SHIPPED_NAMES)


# ==========================================================================
# The filing skill names where a brief's parts and kinds are stated
# ==========================================================================

#: The section of the skill that says what is being filed, by its heading.
WHAT_YOU_ARE_FILING = "What you are filing"

#: The filing skill: the one skill that names the brief's shape.
BRIEF_SHAPE_PATH = f"schemas/{inspection.BRIEF_SCHEMA}.schema.json"
VOCABULARY_FILE_PATH = f"schemas/{VOCABULARY}{SUFFIX}"
FILING_SKILLS = [rel for rel, text in SHIPPED_TEXTS.items()
                 if rel.endswith("SKILL.md") and BRIEF_SHAPE_PATH in text]

#: The section as it stood before this story, carried as a literal because it
#: is a fact about a text a reader of this file cannot see, and run through
#: every reading below as its control: it listed a brief's parts and named no
#: vocabulary.
SECTION_BEFORE = """\
`schemas/story-brief.schema.json` in the harness checkout is the shape, and it
says why each part of it is where it is. Read it rather than working from
memory. Its required parts are a title, a slug, a body, a category, a
severity, a confidence, an effort and the workflow the work should be planned
under; it may also carry the paths the work is about, the area of the system it
concerns, and what a story planned from it should deliberately leave alone.
"""

#: The places the skill listed kinds before this story, carried for the same
#: reason: its description and its opening sentence.
KIND_LISTS_BEFORE = (
    "Use when the developer wants a harness improvement, defect, feature or "
    "refactor written up and filed so it can later be planned into a story.",
    "It may state a defect, a feature the harness does not have and should, "
    "or a refactor that changes the structure and not the behaviour.",
)

#: The brief's parts, as the shape declares them, and the one whose values the
#: vocabulary supplies: naming that one is how a text says what the kinds are
#: for, so it is the one part the section may name.
BRIEF_SHAPE = schema_validator.load_schema(inspection.BRIEF_SCHEMA)
PARTS = tuple(BRIEF_SHAPE["properties"])
KINDS_ARE_FOR = [path[-1] for path, _ in references(
    raw_schema(inspection.BRIEF_SCHEMA))]


def section_of(text: str, heading: str) -> str:
    """The text under `heading`, up to the next heading of any level."""
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines)
              if re.fullmatch(rf"#+\s+{re.escape(heading)}\s*", line)]
    assert len(starts) == 1, (heading, starts)
    body = []
    for line in lines[starts[0] + 1:]:
        if re.match(r"#+\s", line):
            break
        body.append(line)
    return "\n".join(body)


def parts_named_by(text: str) -> list[str]:
    """Every part of a brief the text names, other than the one the kinds are
    for — a field named with its underscores read as spaces."""
    return [part for part in PARTS if part not in KINDS_ARE_FOR
            and re.search(whole_word(part.replace("_", " ")), text,
                          re.IGNORECASE)]


def kinds_named_by(text: str) -> list[str]:
    """Every kind the text names at all, as a whole word."""
    return [name for name in SHIPPED_NAMES
            if re.search(whole_word(name), text, re.IGNORECASE)]


def kind_lists_in(text: str) -> list[str]:
    """Every sentence of the text naming two kinds or more, which is a list
    of kinds whatever else the sentence says."""
    return [sentence for sentence in re.split(r"(?<=[.!?])\s+", flat(text))
            if len(kinds_named_by(sentence)) > 1]


def points_at_both(text: str) -> bool:
    return BRIEF_SHAPE_PATH in flat(text) and VOCABULARY_FILE_PATH in flat(text)


def filing_skill_section() -> str:
    assert len(FILING_SKILLS) == 1, FILING_SKILLS
    return section_of(SHIPPED_TEXTS[FILING_SKILLS[0]], WHAT_YOU_ARE_FILING)


def test_the_skill_enumerates_no_part_of_a_brief_and_names_where_they_are():
    """What is being filed is told by pointing at the shape and the
    vocabulary, and by listing neither. The control is the section this story
    replaced, which listed every part and named no vocabulary."""
    section = filing_skill_section()
    assert section.strip(), "the section is empty"
    assert parts_named_by(section) == []
    assert points_at_both(section)

    listed = parts_named_by(SECTION_BEFORE)
    assert set(BRIEF_SHAPE["required"]) - set(KINDS_ARE_FOR) <= set(listed), \
        listed
    assert not points_at_both(SECTION_BEFORE)


def test_the_skill_enumerates_no_kind_anywhere():
    """Not in the section, which names no kind at all, and not anywhere else
    in the skill, where no sentence names more than one. The controls are the
    sentences this story reworded, each reported as a list, and the section
    with one of them put back."""
    assert len(FILING_SKILLS) == 1, FILING_SKILLS
    section = filing_skill_section()
    assert kinds_named_by(section) == []
    assert kind_lists_in(SHIPPED_TEXTS[FILING_SKILLS[0]]) == []

    for before in KIND_LISTS_BEFORE:
        assert len(kind_lists_in(before)) == 1, before
    assert kinds_named_by(section + "\n" + KIND_LISTS_BEFORE[-1])


# ==========================================================================
# The inventory covers the vocabulary
# ==========================================================================


def inventory_problems(root: Path) -> list[str]:
    """Where the inventory and the vocabularies disagree: a vocabulary file on
    disk that the manifest does not declare, one declared that is not on
    disk, and a schema referring to a vocabulary the manifest does not
    declare."""
    declared = set(schema_validator.shipped_vocabularies(root))
    on_disk = {path.name[: -len(SUFFIX)]
               for path in (root / "schemas").glob(f"*{SUFFIX}")}
    problems = [f"{name} is on disk and not declared"
                for name in sorted(on_disk - declared)]
    problems += [f"{name} is declared and not on disk"
                 for name in sorted(declared - on_disk)]
    for schema in schema_validator.shipped_schemas(root):
        for _, named in references(raw_schema(schema, root)):
            if named not in declared:
                problems.append(f"{schema} refers to {named}, not declared")
    return problems


def test_the_inventory_declares_the_vocabulary_and_nothing_else_on_disk():
    assert inventory_problems(REPO_ROOT) == []
    assert VOCABULARY in schema_validator.shipped_vocabularies()
    assert VOCABULARY not in schema_validator.shipped_schemas()


def test_the_inventory_reading_reports_each_way_it_can_drift(tmp_path):
    """The control: copies of the schema directory with an undeclared
    vocabulary beside the declared one, and with the declaration naming a
    vocabulary that is not there, each reported."""
    extra = tmp_path / "extra"
    shutil.copytree(SHIPPED_SCHEMAS, extra / "schemas",
                    copy_function=story_coordinator.copy_with_current_access_time)
    stray = "zzz-an-undeclared-vocabulary"
    shutil.copyfile(vocabulary_path(REPO_ROOT),
                    extra / "schemas" / f"{stray}{SUFFIX}")
    assert inventory_problems(extra) == [f"{stray} is on disk and not declared"]

    renamed = tmp_path / "renamed"
    shutil.copytree(SHIPPED_SCHEMAS, renamed / "schemas",
                    copy_function=story_coordinator.copy_with_current_access_time)
    manifest_path = renamed / "schemas" / schema_validator.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest[schema_validator.VOCABULARY_MANIFEST_KEY] = [stray]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    reported = inventory_problems(renamed)
    assert f"{VOCABULARY} is on disk and not declared" in reported
    assert f"{stray} is declared and not on disk" in reported
    assert any(f"refers to {VOCABULARY}, not declared" in one
               for one in reported), reported
