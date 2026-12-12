"""Independent validation for story-267 (#510): a findings or held record
with one damaged finding still files the findings beside it, and names only
the damaged one as lost.

When a story's run finishes, it files the problems its checks left as briefs,
reading each problem's text from two records each attempt wrote: the findings
record, holding the problems about the story's own change that were handed to
the checks, and the held record, holding the problems found in files beside
the change. One damaged problem in either record used to make the whole
record unreadable, so every problem beside it went unfiled. Now each problem
is checked on its own against the brief schema, filled from the target's own
list of brief kinds; one that fails is left out and named with the field that
failed, and the problems beside it go everywhere they would have gone without
it. This module damages one problem beside readable ones, in single calls and
in whole runs, each beside the same call or run whose record never held the
damaged one, and holds the story's criteria:

  * **each entry judged on its own** — a finding failing the brief schema in
    any field, and an entry that is not an object, is left out of a record
    that still reads, named by its slug or, lacking a usable one, by its
    position, with what failed; every entry beside it reads as it would
    without it;
  * **the schema as loaded is the only statement** — a schema that gains,
    loses or retypes a field moves what is left out with nothing else
    changed;
  * **area suggestions and refused suggestions** — one the Inspector's own
    judge refuses, or a refused suggestion that is not a string, is left out
    and named and costs only itself;
  * **a whole run** — the findings beside a left-out one are routed,
    accounted, handed to the judging stage, filed, reported and kept exactly
    as in the run whose record never held it, and since story-274 the
    judging stage is handed, on every entry, the coordinator's statement
    naming the entry left out beside them;
  * **the filing's one line** — each entry left out of a record that reads is
    named once, on stderr and in events.log, with what failed and what it
    cost: could not be filed, not filed beside the change, not read, nothing
    decided, a drop kept without its words, or nothing — or, where the
    filing files the same finding from another entry's record, that it was
    filed from there;
  * **an entry whose slug is what failed** — is followed by the slug its
    decisions record names its finding by, so it costs what that record
    says of the finding, at the filing, the count, the report, the judgement
    log and a later verdict alike;
  * **a drop** — whose finding was left out is still a drop, kept in the
    judgement log without its words, on an attempt not filed from too;
  * **counted, reported and kept apart** — a finding the verdict left whose
    entry was left out is counted among what the verdict left and apart
    among the unfiled, named in the report's sentence for those and kept in
    the judgement log; one of an attempt whose decisions record cannot be
    read is said not filed in the line and counted nowhere;
  * **the first verdict** — says when the findings record cannot be read,
    and names each entry it left out, and splits the rest as before; a
    missing record, one recording no inspection ran, and one leaving
    nothing out write what they wrote before;
  * **a later verdict** — since story-271 decides every finding the
    accounting routed by its slug where the record now leaves that finding
    out, acting on, declining and dropping it exactly as it does over the
    record whole, and says nothing of the record;
  * **the hand-over and the routed slugs** — the judging stage is handed the
    record without the entries left out, with the coordinator's statement
    naming each beside the findings; in place of a record that cannot be
    read, the coordinator's statement that it could not be read and why; and
    the record's text as it stands otherwise, as story-274 has it; the slugs
    read before the accounting exists are the kept ones, in an earlier entry
    as in the current one;
  * **the target's own list** — every reader judges against it, and where it
    cannot be loaded none judges against the harness's instead;
  * **an earlier entry of a resumed run** — its entries left out are named in
    the same one line, with what each cost.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "nothing is left out" of a record beside the same record holding the
    damaged entry, which the same reading leaves out;
  * "the control run, call or filing says nothing naming the record" beside
    the damaged one, whose line the same reading finds;
  * "a missing findings record, or one recording that no inspection ran,
    writes nothing at a first verdict" beside the record that ran and left
    an entry out, which writes its note;
  * "an accepted area suggestion is not left out" beside the refused ones;
  * "a later verdict says nothing naming the record" beside a first verdict
    over the same record, whose note the same reading finds naming it; and
    "a later verdict naming nothing writes no line" beside the deciding
    verdict before it, which writes one;
  * "a finding a verdict acted on, or a later entry repaired, is not named as
    one that could not be filed" beside the finding a verdict left, which
    the same clause names so; and "the entries a record kept are not named
    in its clause" beside the entry left out, which the clause names;
  * "no finding as written" in a judgement record beside a drop of the same
    run, or of the readable run, whose record carries one;
  * "nothing is filed for a finding of a list that cannot be loaded" beside
    the same filing under a list that loads, which files it; and "not sent
    to the backlog" beside the same account under that list, which sends
    the finding there;
  * "not said to be not filed, nor nothing decided" of a left-out finding
    another entry's record files, beside the same entry with no other
    entry's record filing it, whose clause says so;
  * "no count of the findings left that could not be filed" for an attempt
    whose decisions record cannot be read, beside the same attempt with a
    decisions record that reads, whose completion line carries that count;
  * "no statement naming an entry left out" in what a record leaving
    nothing out, or the control run, hands the judging stage, beside the
    record or run holding the entry left out, in whose hand-off the same
    parse finds the statement; and "none of the record's text" in what a
    record that cannot be read hands it, beside the same record readable,
    in whose hand-off the same search finds the findings' slugs.

Every stage name and record name is read off the workflows the borrowed
drivers build or produced by the function that writes the name; every damage
to a finding is read off the brief schema as its loader loads it; and every
saying of what a left-out entry cost is read off the module that declares
it. Nothing here reaches a model and nothing here sleeps.
"""
from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import Callable, NamedTuple

import pytest

import conftest
import inspection
import schema_validator
import story_coordinator
import story_inspection

import test_a_decisions_record_is_never_half_written_and_an_unreadable_one_is_said as decisions
import test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision as decided
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_pause_after_a_verdict_loses_none_of_its_decisions as kept
import test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost as costs
import test_a_reviewers_judgement_reaches_the_brief_and_outlives_the_run as judgements
import test_a_target_declares_the_kinds_its_briefs_are_filed_under as kinds
import test_inspection_findings_reach_the_story as inspected
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)


# --------------------------------------------------------------------------
# The names, read off the workflow, the functions that write them and the
# modules that declare them
# --------------------------------------------------------------------------


STORY_ID = inspected.STORY_ID
ARTIFACT = costs.ARTIFACT
JUDGING = inspected.JUDGING
FIRST = costs.FIRST

FINDINGS_RECORD = costs.FINDINGS_RECORD
HELD_RECORD = costs.HELD_RECORD
DECISIONS_RECORD = costs.DECISIONS_RECORD

JUDGEMENT = costs.JUDGEMENT
JUDGEMENT_WORDS = costs.JUDGEMENT_WORDS
FINDING_AS_WRITTEN = costs.FINDING_AS_WRITTEN
LEFT_TO_BE_FILED = costs.LEFT_TO_BE_FILED
UNFILED = costs.UNFILED

PASS = inspected.PASS
verdict = fixed.verdict
correction_of = fixed.correction_of
declining = judgements.declining
copied = judgements.copied

FOUND, OTHER_FOUND = fixed.FOUND, fixed.OTHER_FOUND
SLUG, OTHER_SLUG = fixed.SLUG, fixed.OTHER_SLUG
DECLINE_REASON = fixed.DECLINE_REASON
DROP_WORDS = fixed.DROP_WORDS
HELD = decisions.HELD
SPLITTING = costs.SPLITTING

#: The two kinds of record whose entries are judged one at a time, by their
#: names in the cost module's table, which reads each one's judges off its
#: declaration.
JUDGED = [kind for kind, of in costs.KINDS.items() if of.judges]
FINDINGS_KIND, HELD_KIND = "the findings record", "the held record"
assert set(JUDGED) == {FINDINGS_KIND, HELD_KIND}, JUDGED


def judged_as(kind: str, judge: str) -> str:
    """The one list of a record of `kind` whose entries are judged as
    `judge`, read off the kind's declaration."""
    [inside] = [inside for inside, how in costs.KINDS[kind].judges.items()
                if how == judge]
    return inside


#: The findings record's list of findings, the held record's, and the held
#: record's lists of area suggestions and of refused suggestions.
ROUTED_LIST = judged_as(FINDINGS_KIND, story_inspection.FINDING)
BESIDE_LIST = judged_as(HELD_KIND, story_inspection.FINDING)
SUGGESTIONS_LIST = judged_as(HELD_KIND, story_inspection.AREA_SUGGESTION)
REFUSED_LIST = judged_as(HELD_KIND, story_inspection.REFUSED_AREA_SUGGESTION)

#: What the filing's line says each left-out entry cost, read off the module
#: that declares the sayings.
COST_UNFILED = story_inspection.COST_UNFILED
COST_BESIDE = story_inspection.COST_BESIDE
COST_WORDLESS = story_inspection.COST_WORDLESS
COST_SUGGESTION = story_inspection.COST_SUGGESTION
COST_NOTHING = story_inspection.COST_NOTHING
COST_FILED_ELSEWHERE = story_inspection.COST_FILED_ELSEWHERE
cost_said = costs.cost_said

#: The fields the coordinator writes its own statements in when it hands the
#: judging stage the findings record: beside the findings, naming each entry
#: the reading left out, and in place of a record it cannot read. Read off
#: the module that declares them.
HANDED_LEFT_OUT = story_inspection.HANDED_LEFT_OUT_FIELD
HANDED_UNREADABLE = story_inspection.HANDED_UNREADABLE_FIELD

#: Every way a finding fails the brief schema as loaded, each with one kind
#: of value for each field's type, and the same with every kind; and the
#: first of them leaving the finding's slug as it was.
FINDING_DAMAGES = costs.FINDING_DAMAGES
EVERY_DAMAGE = costs.finding_damages(every_kind=True)
KEEPING_THE_SLUG = costs.KEEPING_THE_SLUG

#: Each way read off the brief schema that a finding fails in its slug, so
#: the entry left out carries no slug to be told by.
SLUG_DAMAGES = [damage for damage in FINDING_DAMAGES if damage.field == "slug"]

#: One damage of each of the three ways, the first of each, for the whole
#: runs, where every damage would cost a run of its own.
ONE_OF_EACH_WAY = {damage.way: damage for damage in reversed(FINDING_DAMAGES)
                   if damage.field != "slug"}

#: A finding planted beside the readable ones to be damaged, about the
#: change; and one about a file beside it.
PLANTED_ROUTED = kept.about_the_change(
    "zzz-damaged-about-the-change",
    "MARKER-DAMAGED-ROUTED a finding planted here to be damaged")
PLANTED_BESIDE = costs.beside_the_change(
    "zzz-damaged-beside-the-change",
    "MARKER-DAMAGED-BESIDE a finding planted here to be damaged")

#: Two area suggestions the Inspector's own writer writes, and a suggestion
#: it refused, written as its writer writes one.
SUGGESTED = inspection.AreaSuggestion(
    "zzz-an-area-named-here", "MARKER-AREA what this area concerns")
ALSO_SUGGESTED = inspection.AreaSuggestion(
    "zzz-another-area-named-here", "MARKER-AREA-TOO what that area concerns")
REFUSED_SUGGESTION = "MARKER-REFUSED a suggestion the inspection refused"


# --------------------------------------------------------------------------
# Writing and damaging records
# --------------------------------------------------------------------------


WRITERS = {
    FINDINGS_KIND: lambda directory, found: story_inspection.write_findings(
        directory, ARTIFACT, FIRST, STORY_ID, ran=True, findings=list(found)),
    HELD_KIND: lambda directory, found: story_inspection.write_held(
        directory, ARTIFACT, FIRST, STORY_ID, findings=list(found)),
}


def written(directory: Path, kind: str, found) -> Path:
    """A record of `kind` for the first attempt holding `found`, through the
    record's own writer, answering where it is."""
    directory.mkdir(parents=True, exist_ok=True)
    WRITERS[kind](directory, found)
    path = directory / costs.KINDS[kind].name(FIRST)
    assert path.is_file(), kind
    return path


def with_list(path: Path, inside: str, entries) -> dict:
    """The record at `path` with its list `inside` holding `entries`, written
    in the form its writer writes, answering the record as written."""
    record = json.loads(path.read_text(encoding="utf-8"))
    record[inside] = [copied(one) for one in entries]
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def entry_damaged(slugs, inside: str = ROUTED_LIST,
                  damage: Callable = KEEPING_THE_SLUG.apply):
    """What is done to a record's bytes to damage each entry of `inside`
    whose slug is among `slugs`, by `damage`, keeping its slug — for the cost
    module's helpers that damage a record once a run's last verdict is
    accounted. Every slug must be found, so a case cannot damage nothing."""
    wanted = {slugs} if isinstance(slugs, str) else set(slugs)

    def transform(bytes_there: bytes | None) -> bytes:
        record = json.loads(bytes_there)
        hit = {one.get("slug") for one in record[inside]
               if isinstance(one, dict) and one.get("slug") in wanted}
        assert hit == wanted, (inside, wanted, hit)
        record[inside] = [damage(one) if isinstance(one, dict)
                          and one.get("slug") in wanted else one
                          for one in record[inside]]
        return (json.dumps(record, indent=2) + "\n").encode("utf-8")
    return transform


def damage_in_place(path: Path, inside: str, slug: str,
                    damage: Callable = KEEPING_THE_SLUG.apply) -> None:
    path.write_bytes(entry_damaged(slug, inside, damage)(path.read_bytes()))


def messages(lines) -> list[str]:
    """events.log lines without the moment each was written."""
    return [line.split("] ", 1)[-1] for line in lines]


def said_in(run_dir: Path) -> list[str]:
    return messages(every_path.events_log(run_dir))


def handed(prompt: str) -> str:
    """The findings record the judging stage's prompt renders, up to the
    field the templates render after it."""
    return inspected.rendered_findings(prompt).split(
        f"\n{decided.REPAIR_FIELD}:\n", 1)[0]


def handed_record(prompt: str) -> dict:
    """The findings record the judging stage's prompt renders, parsed, with
    the coordinator's statement naming the entries left out taken out — so a
    run's hand-off is compared with its control's finding for finding, and
    the statement is asserted on its own through `left_out_handed`."""
    record = json.loads(handed(prompt))
    record.pop(HANDED_LEFT_OUT, None)
    return record


def left_out_handed(run) -> list:
    """The coordinator's statement naming the entries left out, as each of
    the run's judging prompts renders it, in order; None for a prompt
    carrying none."""
    return [json.loads(handed(prompt)).get(HANDED_LEFT_OUT)
            for prompt in run.runner.prompts[JUDGING]]


def offered_by(filings, run_dir: Path, place) -> list[str]:
    """Every slug the filing at completion over `run_dir` hands
    `inspection.file_findings`, over every call it makes."""
    before = len(filings)
    costs.file_at_completion(run_dir, place)
    return sorted(slug for call in filings[before:] for slug in call)


# --------------------------------------------------------------------------
# One reading, which judges each entry on its own
# --------------------------------------------------------------------------


#: Every entry a findings or held record's list of findings can hold that
#: the reading cannot use: a finding failing the brief schema each way read
#: off it, with every kind of value each field's type refuses; a finding
#: failing it under a slug that is blank, which is no slug to be named by;
#: and each kind of JSON value that is not an object. Each with the field its
#: problem names, or None for an entry with no field to name.
UNUSABLE = (
    [(damage.label, damage.apply(PLANTED_ROUTED), damage.field)
     for damage in EVERY_DAMAGE]
    + [(f"{KEEPING_THE_SLUG.label}, under a blank slug",
        {**KEEPING_THE_SLUG.apply(PLANTED_ROUTED), "slug": "   "},
        KEEPING_THE_SLUG.field)]
    + [(f"{how}, which is not an object", value, None)
       for how, value in costs.JSON_VALUES.items()
       if not isinstance(value, dict)]
)


@pytest.mark.parametrize("kind", JUDGED)
def test_each_entry_the_reading_cannot_use_is_left_out_and_named_and_the_entries_beside_it_read_as_without_it(
        tmp_path, kind):
    """A record of each kind, written by its own writer holding two
    conforming findings, with an entry put between them that the reading
    cannot use — each way read off the brief schema, a blank slug, and every
    kind of JSON value that is not an object.

    Each time the record reads, and it reads exactly as the record holding
    the two findings alone. The one entry left out is named: by its slug
    where it carries one that is not blank, and otherwise by its position,
    which leads back to it counting from one, as the Inspector names a
    finding it drops. What failed is said, naming the field where the entry
    is an object.

    The control is the record holding the two findings alone, which leaves
    nothing out — the absence the damaged records beside it show the same
    reading reporting.
    """
    of = costs.KINDS[kind]
    [inside] = costs.finding_lists(kind)
    beside = [FOUND, OTHER_FOUND]
    control = of.read(written(tmp_path / "control", kind, beside).parent,
                      ARTIFACT, FIRST)
    assert control.record is not None and control.left_out == ()
    assert control.record[inside] == beside

    for label, entry, field in UNUSABLE:
        path = written(tmp_path / costs.slugged(label), kind, beside)
        as_written = with_list(path, inside, [beside[0], entry, beside[1]])
        reading = of.read(path.parent, ARTIFACT, FIRST)
        assert not reading.unreadable, label
        assert reading.record == control.record, label
        [left] = reading.left_out
        assert left.field == inside, label
        assert as_written[inside][left.position - 1] == entry, label
        slug = entry.get("slug") if isinstance(entry, dict) else None
        if isinstance(slug, str) and slug.strip():
            assert left.slug == slug, label
            assert slug in left.named, label
        else:
            assert left.slug == "", label
            assert re.search(rf"\b{left.position}\b", left.named), label
        if field is None:
            assert left.problem, label
        else:
            assert field in left.problem, label


# --------------------------------------------------------------------------
# What a finding must carry is the brief schema as loaded
# --------------------------------------------------------------------------


#: A field a changed schema adds, coined here.
ADDED_FIELD = "zzz_a_field_this_test_adds"

#: The fields the changed schemas remove and retype, read off the schema: the
#: first it requires other than the slug a finding is named by, and the first
#: it requires as a string with no list of allowed values.
REMOVED_FIELD = next(field for field in costs.BRIEF["required"]
                     if field != "slug")
RETYPED_FIELD = next(
    field for field in costs.BRIEF["required"]
    if field != "slug" and "enum" not in costs.BRIEF["properties"][field]
    and costs.BRIEF["properties"][field].get("type") == "string")
#: What the retyped field becomes, and a value of that type: input this
#: module supplies to the schema it changes.
RETYPED_TO, RETYPED_VALUE = "integer", 7


def adding(raw: dict) -> None:
    raw["properties"][ADDED_FIELD] = {"type": "string"}
    raw["required"].append(ADDED_FIELD)


def removing(raw: dict) -> None:
    raw["required"].remove(REMOVED_FIELD)
    del raw["properties"][REMOVED_FIELD]


def retyping(raw: dict) -> None:
    raw["properties"][RETYPED_FIELD]["type"] = RETYPED_TO


def changed_shape(root: Path, change: Callable[[dict], None]
                  ) -> story_inspection.BriefShape:
    """The brief schema as the reading loads it from a harness root holding
    the shipped brief schema changed by `change`, beside a copy of the
    shipped list of kinds it is filled from."""
    schemas = schema_validator.schemas_dir(root)
    schemas.mkdir(parents=True)
    shipped = schema_validator.schemas_dir() / f"{inspection.BRIEF_SCHEMA}.schema.json"
    raw = json.loads(shipped.read_text(encoding="utf-8"))
    change(raw)
    (schemas / shipped.name).write_text(json.dumps(raw, indent=2) + "\n",
                                        encoding="utf-8")
    vocabulary = schema_validator.BRIEF_CATEGORIES_VOCABULARY
    schema_validator.vocabulary_file(vocabulary, root).write_bytes(
        schema_validator.vocabulary_file(vocabulary).read_bytes())
    shape = story_inspection.brief_shape(harness_root=root)
    assert shape.schema is not None, shape.problem
    return shape


AS_SHIPPED = kept.about_the_change(
    "zzz-shaped-as-the-shipped-schema", "MARKER-SHIPPED-SHAPE a finding")
AS_CHANGED = kept.about_the_change(
    "zzz-shaped-as-the-changed-schema", "MARKER-CHANGED-SHAPE a finding")

#: Each change to the schema: the change, the finding conforming to the
#: changed schema, the field the change is about, and which of the two
#: findings each schema leaves out — the changed one, then the shipped one.
CHANGES = {
    "a required field added": (
        adding, {**AS_CHANGED, ADDED_FIELD: "words"}, ADDED_FIELD,
        [AS_SHIPPED["slug"]], []),
    "a required field removed": (
        removing, costs.without(REMOVED_FIELD)(AS_CHANGED), REMOVED_FIELD,
        [], [AS_CHANGED["slug"]]),
    "a field retyped": (
        retyping, {**AS_CHANGED, RETYPED_FIELD: RETYPED_VALUE}, RETYPED_FIELD,
        [AS_SHIPPED["slug"]], [AS_CHANGED["slug"]]),
}


@pytest.mark.parametrize("change", list(CHANGES))
def test_what_a_finding_must_carry_moves_with_the_brief_schema_as_loaded(
        tmp_path, change):
    """A findings record holding one finding shaped as the shipped brief
    schema says and one shaped as a changed copy of it says — a required
    field added, a required field removed, a field retyped — read against
    the changed schema, loaded from a harness root holding it, and against
    the shipped one.

    Each schema leaves out exactly the finding it refuses, naming the field
    the change is about, and keeps the other: nothing but the schema as
    loaded decides what is left out. Each schema keeping a finding the other
    leaves out is the control for each absence.
    """
    apply, shaped, field, left_by_changed, left_by_shipped = CHANGES[change]
    changed = changed_shape(tmp_path / "harness", apply)
    shipped = story_inspection.brief_shape()
    assert shipped.schema is not None, shipped.problem
    found = [AS_SHIPPED, shaped]
    path = written(tmp_path / "records", FINDINGS_KIND, found)

    for shape, left in ((changed, left_by_changed), (shipped, left_by_shipped)):
        reading = story_inspection.read_findings(path.parent, ARTIFACT, FIRST,
                                                 shape=shape)
        assert not reading.unreadable
        assert [one.slug for one in reading.left_out] == left
        assert reading.record[ROUTED_LIST] == [
            one for one in found if one["slug"] not in left]
        for one in reading.left_out:
            assert field in one.problem, one


# --------------------------------------------------------------------------
# Area suggestions, and the suggestions the inspection refused
# --------------------------------------------------------------------------


def suggestions_offered(usable: dict) -> list:
    """Area-suggestion entries built from `usable`, as its writer wrote it:
    each of its fields left out, made blank, and given every kind of value
    that is not a string; every kind of JSON value that is not an object;
    and the suggestion carrying a field more."""
    found: list = [{**usable, "zzz_a_field_more": "words"}]
    for key in usable:
        found.append({name: value for name, value in usable.items()
                      if name != key})
        found.append({**usable, key: "   "})
        found.extend({**usable, key: value}
                     for value in costs.JSON_VALUES.values()
                     if not isinstance(value, str))
    found.extend(value for value in costs.JSON_VALUES.values()
                 if not isinstance(value, dict))
    return found


def held_with_suggestions(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    story_inspection.write_held(
        directory, ARTIFACT, FIRST, STORY_ID, findings=[HELD],
        area_suggestions=[SUGGESTED],
        refused_area_suggestions=[REFUSED_SUGGESTION])
    return directory / HELD_RECORD


def held_reads(directory: Path) -> tuple:
    """What each reader of a held record answers of the one in `directory`."""
    return (story_inspection.held_findings(directory, ARTIFACT, FIRST),
            story_inspection.held_area_suggestions(directory, ARTIFACT, FIRST),
            story_inspection.held_refused_area_suggestions(
                directory, ARTIFACT, FIRST))


def test_an_area_suggestion_its_judge_refuses_or_a_refused_one_that_is_not_text_is_left_out_and_costs_only_itself(
        tmp_path):
    """A held record holding a finding beside the change, an area suggestion
    and a refused suggestion, each as its writer writes it, with a second
    area suggestion put beside the first — every variation of a usable one
    the Inspector's own judge of one suggestion is asked about — or a second
    refused suggestion that is every kind of JSON value but text.

    Each the judge refuses is left out of a record that otherwise reads as
    the record without it, named by its slug where it carries one that is
    not blank and by its position otherwise, with what failed; and every
    reader of the held record answers what it answers of the record without
    it. Each refused suggestion that is not text is left out and named the
    same way.

    The control is each variation the judge accepts, which the reading keeps
    and leaves nothing out for — the absence the refused ones show the same
    reading reporting; there is at least one of each.
    """
    control_path = held_with_suggestions(tmp_path / "control")
    control = story_inspection.read_held(control_path.parent, ARTIFACT, FIRST)
    assert control.left_out == ()
    [usable] = control.record[SUGGESTIONS_LIST]
    [refused_text] = control.record[REFUSED_LIST]
    answered = held_reads(control_path.parent)

    offered = suggestions_offered(usable)
    refused = [one for one in offered if inspection._suggestion_problem(one)]
    accepted = [one for one in offered
                if not inspection._suggestion_problem(one)]
    assert refused and accepted

    cases = [(SUGGESTIONS_LIST, usable, one, True) for one in refused]
    cases += [(SUGGESTIONS_LIST, usable, one, False) for one in accepted]
    cases += [(REFUSED_LIST, refused_text, value, True)
              for value in costs.JSON_VALUES.values()
              if not isinstance(value, str)]
    for place, (inside, first, second, refusing) in enumerate(cases):
        path = held_with_suggestions(tmp_path / f"case-{place}")
        as_written = with_list(path, inside, [first, second])
        reading = story_inspection.read_held(path.parent, ARTIFACT, FIRST)
        assert not reading.unreadable, (inside, second)
        if not refusing:
            assert reading.left_out == (), second
            assert reading.record == as_written, second
            continue
        assert reading.record == control.record, (inside, second)
        [left] = reading.left_out
        assert left.field == inside, second
        assert as_written[inside][left.position - 1] == second, second
        slug = second.get("slug") if isinstance(second, dict) else None
        if isinstance(slug, str) and slug.strip():
            assert left.slug == slug, second
        else:
            assert left.slug == "", second
            assert re.search(rf"\b{left.position}\b", left.named), second
        assert left.problem, second
        assert held_reads(path.parent) == answered, (inside, second)


# --------------------------------------------------------------------------
# The filing at completion, called alone: what each entry left out cost
# --------------------------------------------------------------------------


#: A verdict correcting the routed finding and dropping the other as not
#: worth filing.
DROPPING = verdict(correct=[correction_of(FOUND)],
                   decline=[declining(OTHER_SLUG, reason=decisions.DROP_REASON,
                                      small=DROP_WORDS)])
CORRECTING_OTHER = verdict(correct=[correction_of(OTHER_FOUND)])


def routed_and_settled(tmp_path: Path, name: str, verdict_=SPLITTING) -> Path:
    """A run directory whose first attempt routed two findings, accounted by
    `verdict_`, the run having started the fix it asked for."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    fixed.account(run_dir, verdict_)
    costs.started(run_dir, verdict_)
    return run_dir


def undecided(tmp_path: Path, name: str) -> Path:
    run_dir = routed_and_settled(tmp_path, name)
    record = run_dir / DECISIONS_RECORD
    record.write_bytes(costs.cut_off(record.read_bytes(),
                                     costs.ACCOUNTING_LIST_FIELDS))
    assert story_inspection.read_decisions(run_dir, ARTIFACT, FIRST).unreadable
    return run_dir


def never_accounted(tmp_path: Path, name: str) -> Path:
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    story_inspection.write_held(run_dir, ARTIFACT, FIRST, STORY_ID)
    assert not (run_dir / DECISIONS_RECORD).exists()
    return run_dir


def holding_beside(tmp_path: Path, name: str) -> Path:
    run_dir = tmp_path / name
    run_dir.mkdir()
    story_inspection.write_held(run_dir, ARTIFACT, FIRST, STORY_ID,
                                findings=[HELD, PLANTED_BESIDE])
    return run_dir


def suggesting(tmp_path: Path, name: str) -> Path:
    run_dir = tmp_path / name
    run_dir.mkdir()
    story_inspection.write_held(run_dir, ARTIFACT, FIRST, STORY_ID,
                                findings=[HELD],
                                area_suggestions=[SUGGESTED, ALSO_SUGGESTED])
    return run_dir


def repaired_later(tmp_path: Path, name: str) -> Path:
    """A resumed run whose earlier entry left both its routed findings, and
    whose current entry routed one of them again and corrected it, the run
    having started that fix."""
    run_dir = costs.two_entries(
        tmp_path, name, ([FOUND, OTHER_FOUND], costs.DECLINING_OTHER),
        ([OTHER_FOUND], CORRECTING_OTHER))
    costs.started(run_dir, CORRECTING_OTHER)
    return run_dir


def unusable_suggestion(entry: dict) -> dict:
    """A suggestion keeping its slug and holding nothing usable beside it."""
    return {key: (value if key == "slug" else None)
            for key, value in entry.items()}


def suggestion_as_written(directory: Path, suggestion) -> dict:
    """`suggestion` as the held record's writer writes it."""
    directory.mkdir(parents=True, exist_ok=True)
    story_inspection.write_held(directory, ARTIFACT, FIRST, STORY_ID,
                                area_suggestions=[suggestion])
    [entry] = json.loads((directory / HELD_RECORD).read_text(
        encoding="utf-8"))[SUGGESTIONS_LIST]
    return entry


class Situation(NamedTuple):
    """One run directory the filing at completion is handed: how it is
    built, readable; which kind of record holds the entry damaged, located
    from the run directory; the list and the slug of that entry; what the
    damage is; and what the filing's line must say the entry cost."""

    build: Callable[[Path, str], Path]
    kind: str
    locate: Callable[[Path], Path]
    inside: str
    slug: str
    cost: str
    damage: Callable = KEEPING_THE_SLUG.apply


SITUATIONS = {
    "a finding its verdict left": Situation(
        routed_and_settled, FINDINGS_KIND, costs.at(FINDINGS_RECORD),
        ROUTED_LIST, OTHER_SLUG, COST_UNFILED),
    "a finding its verdict acted on": Situation(
        routed_and_settled, FINDINGS_KIND, costs.at(FINDINGS_RECORD),
        ROUTED_LIST, SLUG, COST_NOTHING),
    "a finding its verdict dropped": Situation(
        lambda tmp_path, name: routed_and_settled(tmp_path, name, DROPPING),
        FINDINGS_KIND, costs.at(FINDINGS_RECORD), ROUTED_LIST, OTHER_SLUG,
        COST_WORDLESS),
    "a finding of an attempt whose decisions record cannot be read": Situation(
        undecided, FINDINGS_KIND, costs.at(FINDINGS_RECORD), ROUTED_LIST,
        OTHER_SLUG, COST_UNFILED),
    "a finding no verdict accounted": Situation(
        never_accounted, FINDINGS_KIND, costs.at(FINDINGS_RECORD),
        ROUTED_LIST, OTHER_SLUG, COST_UNFILED),
    "a finding beside the change": Situation(
        holding_beside, HELD_KIND, costs.at(HELD_RECORD), BESIDE_LIST,
        PLANTED_BESIDE["slug"], COST_BESIDE),
    "an area suggestion": Situation(
        suggesting, HELD_KIND, costs.at(HELD_RECORD), SUGGESTIONS_LIST,
        ALSO_SUGGESTED.slug, COST_SUGGESTION, unusable_suggestion),
    "a finding a later entry repaired": Situation(
        repaired_later, FINDINGS_KIND,
        costs.in_the_earlier_entry(FINDINGS_RECORD), ROUTED_LIST, OTHER_SLUG,
        COST_NOTHING),
}

#: The costs that take the entry's finding out of what is filed. Since #704 a
#: routed finding no verdict accounted is sent on, so one whose entry is left
#: out could not be filed, as one a verdict left could not.
NOT_FILED = (COST_UNFILED, COST_BESIDE)


@pytest.mark.parametrize("situation", list(SITUATIONS))
def test_the_filing_names_once_each_entry_left_out_of_a_record_that_reads_with_what_it_cost(
        tmp_path, capsys, filings, situation):
    """A run directory built for each situation the filing at completion
    meets an entry left out of a record that reads, beside the same
    directory with the entry whole.

    The filing says once on stderr and once in events.log, in a line naming
    the record and the entry's problem, what the entry cost: a finding its
    verdict left, or one of an attempt whose decisions record cannot be
    read, could not be filed; a finding its verdict acted on, or a later
    entry repaired, cost nothing; a finding its verdict dropped is a drop
    the judgement log keeps without its words; one no verdict accounted is
    one nothing was decided about; a finding beside the change is not filed;
    and an area suggestion is not read. The entries that record kept are not
    named in that clause. Everything is filed as the whole directory files
    it, but a finding that could not be filed or a finding beside the
    change, and the completion report's account carries no problem.

    The control is the whole directory, which the filing says nothing naming
    the record of — the absence the damaged one shows the same reading
    finding. That the kept entries are not named in the clause has the
    entry left out beside it, which the same clause is found naming.
    """
    case = SITUATIONS[situation]
    of = costs.KINDS[case.kind]

    whole = case.build(tmp_path, "whole")
    record = case.locate(whole).relative_to(whole).as_posix()
    capsys.readouterr()
    whole_offered = offered_by(filings, whole,
                               costs.completion_place(tmp_path, "whole-filing"))
    assert costs.lines_naming(costs.printed(capsys) + said_in(whole),
                              record) == []

    damaged = case.build(tmp_path, "damaged")
    path = case.locate(damaged)
    damage_in_place(path, case.inside, case.slug, case.damage)
    reading = of.read(path.parent, ARTIFACT, FIRST)
    assert reading.record is not None, situation
    [left] = reading.left_out
    assert (left.field, left.slug) == (case.inside, case.slug), situation
    kept_slugs = [one["slug"] for one in reading.record[case.inside]]
    assert kept_slugs, situation

    capsys.readouterr()
    offered = offered_by(filings, damaged,
                         costs.completion_place(tmp_path, "damaged-filing"))
    for lines in (costs.printed(capsys), said_in(damaged)):
        [line] = costs.lines_naming(lines, record, left.problem)
        clause = costs.clause_naming(line, record)
        assert cost_said(clause, left.named) == case.cost, situation
        for slug in kept_slugs:
            assert slug not in clause, (situation, slug)
    lost = {case.slug} if case.cost in NOT_FILED else set()
    assert offered == sorted(set(whole_offered) - lost), situation
    assert story_inspection.account_for_the_report(
        damaged, costs.STAGES).problem == "", situation


def told_from(line: str, record: str) -> str:
    """`line` from where it names `record` as a name of its own to its end.
    An entry left out without its slug is said with a parenthesis that
    itself holds a semicolon, so its saying runs past the clause the line's
    semicolons would cut, and is read here whole."""
    found = re.search(rf"(?<![\w/.-]){re.escape(record)}", line)
    assert found, (record, line)
    return line[found.start():]


#: The situations above in which the attempt's decisions record reads and
#: names the finding whose entry is damaged, so an entry that fails in its
#: slug can still be told by the slug that record names its finding by.
NAMED_BY_THE_DECISIONS = ["a finding its verdict left",
                          "a finding its verdict acted on",
                          "a finding its verdict dropped",
                          "a finding a later entry repaired"]


@pytest.mark.parametrize("damage", SLUG_DAMAGES,
                         ids=lambda damage: costs.slugged(damage.label))
@pytest.mark.parametrize("situation", NAMED_BY_THE_DECISIONS)
def test_an_entry_whose_slug_is_what_failed_costs_what_its_decisions_record_says_of_its_finding(
        tmp_path, capsys, filings, situation, damage):
    """The situations above whose decisions record names the damaged
    entry's finding — left by its verdict, acted on, dropped, or left and
    then repaired by a later entry — with that entry failing the brief
    schema in its slug, each way the schema refuses one, beside the same
    directory with the entry whole.

    The entry is left out without a slug and named by its position. The
    filing's line, once on stderr and once in events.log, names it with
    what failed and with the slug its decisions record names its finding
    by, and says what the situation's finding costs exactly as it says it of
    an entry that kept its slug: a finding its verdict left could not be
    filed, one acted on or repaired costs nothing, and a dropped one is a
    drop the judgement log keeps without its words — never that nothing was
    decided about it. Everything is filed as the whole directory files it,
    but a finding that could not be filed; the completion line counts that
    one apart, the report's account names it alone among those not filed,
    and the judgement log keeps every finding the whole directory's keeps.

    The control is the whole directory, said nothing of. The kept findings
    not named after the record have the slug the line names the entry by
    beside them, found by the same reading.
    """
    case = SITUATIONS[situation]
    of = costs.KINDS[case.kind]

    whole = case.build(tmp_path, "whole")
    record = case.locate(whole).relative_to(whole).as_posix()
    capsys.readouterr()
    whole_offered = offered_by(filings, whole,
                               costs.completion_place(tmp_path, "whole-filing"))
    assert costs.lines_naming(costs.printed(capsys) + said_in(whole),
                              record) == []
    judged_whole = costs.judged_slugs(whole)

    damaged = case.build(tmp_path, "damaged")
    path = case.locate(damaged)
    damage_in_place(path, case.inside, case.slug, damage.apply)
    reading = of.read(path.parent, ARTIFACT, FIRST)
    assert reading.record is not None, situation
    [left] = reading.left_out
    assert (left.field, left.slug) == (case.inside, ""), situation
    assert damage.field in left.problem, situation
    kept_slugs = [one["slug"] for one in reading.record[case.inside]]
    assert kept_slugs and case.slug not in kept_slugs, situation

    capsys.readouterr()
    offered = offered_by(filings, damaged,
                         costs.completion_place(tmp_path, "damaged-filing"))
    for lines in (costs.printed(capsys), said_in(damaged)):
        [line] = costs.lines_naming(lines, record, left.problem)
        told = told_from(line, record)
        cost = cost_said(told, left.named)
        assert cost == case.cost, situation
        assert case.slug in told.split(left.named, 1)[1].split(cost, 1)[0], \
            situation
        for slug in kept_slugs:
            assert slug not in told, (situation, slug)
    lost = {case.slug} if case.cost in NOT_FILED else set()
    assert offered == sorted(set(whole_offered) - lost), situation
    assert costs.unfiled_counted(said_in(damaged)) == \
        ([len(lost)] if lost else []), situation
    account = story_inspection.account_for_the_report(damaged, costs.STAGES)
    assert account.problem == "", situation
    assert [one.slug for one in account.unfiled] == sorted(lost), situation
    assert costs.judged_slugs(damaged) == judged_whole, situation


# --------------------------------------------------------------------------
# A left-out finding the filing files from another entry's record
# --------------------------------------------------------------------------


#: Which entry's held record holds the copy left out, located from the run
#: directory, and how that copy's findings and the other entry's are
#: ordered as the earlier entry's and the current one's.
COPY_IN = {
    "the earlier entry's": (costs.in_the_earlier_entry(HELD_RECORD),
                            lambda left, other: (left, other)),
    "the current entry's": (costs.at(HELD_RECORD),
                            lambda left, other: (other, left)),
}


def entries_holding(tmp_path: Path, name: str, earlier, current) -> Path:
    """A resumed run whose two entries each routed one finding to one
    attempt and declined it, and whose held records hold `earlier` and
    `current`, through the held record's own writer."""
    run_dir = costs.two_entries(tmp_path, name,
                                ([FOUND], costs.DECLINING_FOUND),
                                ([FOUND], costs.DECLINING_FOUND))
    for directory, held in ((story_coordinator.entry_dir(run_dir, 1), earlier),
                            (run_dir, current)):
        story_inspection.write_held(directory, ARTIFACT, FIRST, STORY_ID,
                                    findings=list(held))
    return run_dir


def filed_and_said(tmp_path: Path, capsys, filings, run_dir: Path,
                   record: str, name: str) -> tuple[list[str], list[str]]:
    """What the filing at completion over `run_dir` hands
    `inspection.file_findings`, every call it makes, and the lines naming
    `record` it prints and writes to events.log."""
    capsys.readouterr()
    before = len(filings)
    costs.file_at_completion(run_dir, costs.completion_place(tmp_path, name))
    offered = [slug for call in filings[before:] for slug in call]
    lines = costs.lines_naming(costs.printed(capsys) + said_in(run_dir), record)
    return offered, lines


@pytest.mark.parametrize("where", list(COPY_IN))
def test_a_held_finding_left_out_of_one_entrys_record_and_filed_from_anothers_is_said_to_be_filed_from_there(
        tmp_path, capsys, filings, where):
    """A resumed run whose earlier and current entries' held records each
    hold the same finding beside the change, with one copy — the earlier
    entry's, or the current one's — damaged in a field other than its slug.

    The filing files that finding once, as the readable run does, from the
    other entry's record. Its line names the record holding the copy left
    out, once on stderr and once in events.log, and says of that copy that
    it was filed from another entry's record — and not that it is not filed.

    The controls: the readable run, which files the finding once and names
    the record in no line; and the same run with the other entry holding
    another finding, where nothing files the copy left out and the same
    clause says it is not filed.
    """
    locate, arrange = COPY_IN[where]
    beside = PLANTED_BESIDE["slug"]

    readable = entries_holding(tmp_path, "readable",
                               *arrange([PLANTED_BESIDE], [PLANTED_BESIDE]))
    record = locate(readable).relative_to(readable).as_posix()
    offered, lines = filed_and_said(tmp_path, capsys, filings, readable,
                                    record, "readable-filing")
    assert offered.count(beside) == 1
    assert lines == []

    said: dict = {}
    for situation, other in (("filed from the other", [PLANTED_BESIDE]),
                             ("held by it alone", [HELD])):
        run_dir = entries_holding(tmp_path, costs.slugged(situation),
                                  *arrange([PLANTED_BESIDE], other))
        damage_in_place(locate(run_dir), BESIDE_LIST, beside)
        [left] = story_inspection.read_held(locate(run_dir).parent, ARTIFACT,
                                            FIRST).left_out
        assert left.slug == beside
        offered, lines = filed_and_said(tmp_path, capsys, filings, run_dir,
                                        record, f"{costs.slugged(situation)}-f")
        said[situation] = offered.count(beside), [
            costs.clause_naming(line, record) for line in lines]
        assert len(said[situation][1]) == 2, situation
        for clause in said[situation][1]:
            assert left.named in clause and left.problem in clause, situation

    filed, clauses = said["filed from the other"]
    assert filed == 1
    for clause in clauses:
        assert cost_said(clause, beside) == COST_FILED_ELSEWHERE
        assert COST_BESIDE not in clause
    filed, clauses = said["held by it alone"]
    assert filed == 0
    for clause in clauses:
        assert cost_said(clause, beside) == COST_BESIDE


def unaccounted_beside_an_earlier_entry(tmp_path: Path, name: str,
                                        earlier) -> Path:
    """A resumed run whose earlier entry routed `earlier`'s findings to one
    attempt, accounted by its verdict, and whose current entry's inspection
    routed both findings to an attempt no verdict has accounted."""
    run_dir = tmp_path / name
    directory = story_coordinator.entry_dir(run_dir, 1)
    directory.mkdir(parents=True)
    routed, verdict_ = earlier
    story_inspection.write_findings(directory, ARTIFACT, FIRST, STORY_ID,
                                    ran=True, findings=list(routed))
    fixed.account(directory, verdict_)
    story_inspection.write_findings(run_dir, ARTIFACT, FIRST, STORY_ID,
                                    ran=True, findings=[FOUND, OTHER_FOUND])
    story_inspection.write_held(run_dir, ARTIFACT, FIRST, STORY_ID)
    assert not (run_dir / DECISIONS_RECORD).exists()
    return run_dir


def test_a_finding_nothing_was_decided_about_left_out_and_filed_from_another_entrys_record_is_said_to_be_filed_from_there(
        tmp_path, capsys, filings):
    """A resumed run whose current entry's findings record no verdict
    accounted holds two findings, the entry of one damaged in a field other
    than its slug, and whose earlier entry's verdict left that same finding.

    The filing files that finding once, from the earlier entry's record, as
    the readable run does. Its line names the current entry's findings
    record, once on stderr and once in events.log, and says of the entry
    left out that it was filed from another entry's record — and not that it
    could not be filed.

    The controls: the readable run, which files the finding once and names
    the record in no line; and the same run whose earlier entry left the
    other finding, where nothing files the entry left out and the same
    clause says it could not be filed, since no verdict reached it and its
    text is not at hand (#704).
    """
    filing = ([OTHER_FOUND], costs.DECLINING_OTHER)
    readable = unaccounted_beside_an_earlier_entry(tmp_path, "readable",
                                                   filing)
    offered, lines = filed_and_said(tmp_path, capsys, filings, readable,
                                    FINDINGS_RECORD, "readable-filing")
    assert offered.count(OTHER_SLUG) == 1
    assert lines == []

    said: dict = {}
    for situation, earlier in (
            ("filed from the earlier entry", filing),
            ("left by no entry", ([FOUND], costs.DECLINING_FOUND))):
        run_dir = unaccounted_beside_an_earlier_entry(
            tmp_path, costs.slugged(situation), earlier)
        damage_in_place(run_dir / FINDINGS_RECORD, ROUTED_LIST, OTHER_SLUG)
        [left] = story_inspection.read_findings(run_dir, ARTIFACT,
                                                FIRST).left_out
        assert left.slug == OTHER_SLUG
        offered, lines = filed_and_said(tmp_path, capsys, filings, run_dir,
                                        FINDINGS_RECORD,
                                        f"{costs.slugged(situation)}-f")
        said[situation] = offered.count(OTHER_SLUG), [
            costs.clause_naming(line, FINDINGS_RECORD) for line in lines]
        assert len(said[situation][1]) == 2, situation
        for clause in said[situation][1]:
            assert left.problem in clause, situation

    filed, clauses = said["filed from the earlier entry"]
    assert filed == 1
    for clause in clauses:
        assert cost_said(clause, OTHER_SLUG) == COST_FILED_ELSEWHERE
        assert COST_UNFILED not in clause
    filed, clauses = said["left by no entry"]
    assert filed == 0
    for clause in clauses:
        assert cost_said(clause, OTHER_SLUG) == COST_UNFILED


# --------------------------------------------------------------------------
# A left-out finding of an attempt whose decisions record cannot be read
# --------------------------------------------------------------------------


def test_a_left_out_finding_of_an_attempt_whose_decisions_record_cannot_be_read_is_said_unfiled_and_not_counted_as_left(
        tmp_path, capsys, filings):
    """A split attempt's findings record with the entry of the finding its
    verdict left damaged in a field other than its slug, its decisions
    record cut off; beside the same attempt whose decisions record reads.

    The filing's line, once on stderr and once in events.log, still says
    the finding left out could not be filed. The completion line counts no
    finding of that attempt as left by the verdict, and has no clause
    counting that finding among the findings left that could not be filed;
    the report's account names it among none not filed.

    The control is the attempt whose decisions record reads, where the same
    entry left out is said the same way, the completion line counts the
    finding as left by the verdict and, apart, as one of the findings left
    that could not be filed, and the report's account names it among those
    not filed — so the readings find the clause where it belongs.
    """
    counted: dict = {}
    for situation, build in (("decided", routed_and_settled),
                             ("undecided", undecided)):
        run_dir = build(tmp_path, situation)
        damage_in_place(run_dir / FINDINGS_RECORD, ROUTED_LIST, OTHER_SLUG)
        [left] = story_inspection.read_findings(run_dir, ARTIFACT,
                                                FIRST).left_out
        assert left.slug == OTHER_SLUG
        capsys.readouterr()
        offered_by(filings, run_dir,
                   costs.completion_place(tmp_path, f"{situation}-filing"))
        for lines in (costs.printed(capsys), said_in(run_dir)):
            [line] = costs.lines_naming(lines, FINDINGS_RECORD, left.problem)
            assert cost_said(costs.clause_naming(line, FINDINGS_RECORD),
                             left.named) == COST_UNFILED, situation
        [completion] = [line for line in said_in(run_dir)
                        if every_path.COMPLETION.search(line)]
        left_by_the_verdict = int(every_path.COMPLETION.search(completion)[2])
        account = story_inspection.account_for_the_report(run_dir,
                                                          costs.STAGES)
        assert account.problem == "", situation
        counted[situation] = (left_by_the_verdict,
                              costs.unfiled_counted([completion]),
                              [one.slug for one in account.unfiled])

    assert counted["decided"] == (1, [1], [OTHER_SLUG])
    assert counted["undecided"] == (0, [], [])


# --------------------------------------------------------------------------
# A drop whose finding was left out, on an attempt not filed from
# --------------------------------------------------------------------------


def test_a_drop_whose_entry_was_left_out_of_an_attempt_not_filed_from_is_still_a_drop_kept_without_its_words(
        tmp_path, monkeypatch, capsys):
    """The cost module's retried run — the first attempt drops a routed
    finding as not worth filing and fails into a retry; the second declines
    another — with the dropped finding's entry in the first attempt's
    findings record damaged once the last verdict is accounted: keeping its
    slug, and failing the brief schema in the slug itself. That record holds
    nothing left to be filed, so it is read only for the drop's words.

    The drop is still a drop: the completion report names it among the
    findings discarded as not worth filing as the readable run does, the
    filing counts it dropped as the readable run does, and the run files
    what the readable run files. Its judgement record keeps the drop's
    judgement and words, without the finding as written. The filing's line
    names that record once on stderr and once in events.log, with the
    entry, its problem, and that it is a drop the judgement log keeps
    without its words — an entry that lost its slug named by its position
    and by the slug its decisions record dropped the finding under.

    The control is the readable run, whose judgement record of the drop
    carries the finding as written and which says nothing naming the record.
    """
    readable = judgements.run_across(tmp_path, "drop-readable",
                                     costs.RETRIED_READINGS,
                                     costs.RETRIED_VERDICTS)
    readable_printed = costs.printed(capsys)
    dropped = costs.DROPPED_FIRST["slug"]
    record = costs.FIRST_FINDINGS_RECORD
    judged_readable = judgements.judged(readable)[dropped]
    assert judged_readable[FINDING_AS_WRITTEN] == costs.DROPPED_FIRST
    discarded = decisions.account_of(readable)["discarded"]
    assert dropped in discarded
    [readable_filing] = inspected.filed_events(readable)
    for lines in (readable.messages, readable_printed):
        assert costs.lines_naming(lines, record) == []

    assert SLUG_DAMAGES
    for damage in (KEEPING_THE_SLUG, SLUG_DAMAGES[0]):
        with costs.damaged_after_the_last_verdict(
                monkeypatch, len(costs.RETRIED_VERDICTS),
                (costs.at(record), entry_damaged(dropped,
                                                 damage=damage.apply))) as made:
            run = judgements.run_across(
                tmp_path, f"drop-left-out-{costs.slugged(damage.label)}",
                costs.RETRIED_READINGS, costs.RETRIED_VERDICTS)
        run_printed = costs.printed(capsys)
        assert len(made) == len(costs.RETRIED_VERDICTS), damage.label
        reading = story_inspection.read_findings(run.run_dir, ARTIFACT, 1)
        [left] = reading.left_out
        assert left.slug == (dropped if damage is KEEPING_THE_SLUG else ""), \
            damage.label

        assert kept.filed(run) == kept.filed(readable), damage.label
        assert decisions.account_of(run)["discarded"] == discarded, damage.label
        [filing] = inspected.filed_events(run)
        assert filing["dropped"] == readable_filing["dropped"], damage.label
        judged = judgements.judged(run)[dropped]
        assert judged[JUDGEMENT] == judged_readable[JUDGEMENT], damage.label
        assert judged[JUDGEMENT_WORDS] == judged_readable[JUDGEMENT_WORDS], \
            damage.label
        assert FINDING_AS_WRITTEN not in judged, damage.label
        for lines in (run.messages, run_printed):
            [line] = costs.lines_naming(lines, record, left.problem)
            told = told_from(line, record)
            assert cost_said(told, left.named) == COST_WORDLESS, damage.label
            if not left.slug:
                # Named by its position, and by the slug its decisions
                # record dropped the finding under, before what it cost.
                assert dropped in told.split(left.named, 1)[1].split(
                    COST_WORDLESS, 1)[0], damage.label


# --------------------------------------------------------------------------
# A finding the verdict left whose entry was left out, at the end of a run
# --------------------------------------------------------------------------


def test_a_finding_the_verdict_left_whose_entry_was_left_out_is_counted_reported_and_kept_apart(
        tmp_path, monkeypatch, capsys):
    """The decisions module's whole run — one routed finding corrected, one
    declined with a reason, one dropped as not worth filing, and one held
    beside the change — with the declined finding's entry in the findings
    record damaged once the last verdict is accounted.

    The completion line counts, as left by the verdict, what that verdict's
    accounting event counted, and counts the declined finding apart as one
    the filing could not file. The filing's line names the record once on
    stderr and once in events.log, the declined finding in it as one that
    could not be filed. The completion report names that finding in its
    sentence for findings not filed, with the verification's reason, and not
    among the findings sent to the backlog; the dropped finding is still
    discarded and kept with its words, the corrected one is not named in the
    clause, and everything else is filed as the readable run files it. The
    judgement log keeps the declined finding, judged left to be filed in the
    verification's words and with no finding as written.

    The control is the readable run: it files the declined finding, says
    nothing naming the record, counts nothing apart, names nothing in that
    sentence and keeps the declined finding's record as the run decided it.
    """
    declined = decisions.DECLINED["slug"]
    readable = costs.whole_run(tmp_path, "left-readable")
    readable_printed = costs.printed(capsys)
    for lines in (readable.messages, readable_printed):
        assert costs.lines_naming(lines, FINDINGS_RECORD) == []
    line, attempt, left_count = every_path.completion_line(readable)
    assert left_count == every_path.left_by_each_verdict(readable)[attempt]
    assert costs.UNFILED_COUNT.findall(line) == []
    readable_account = decisions.account_of(readable)
    assert readable_account[UNFILED] == {}
    assert readable_account["backlog"][declined] == DECLINE_REASON
    assert declined in kept.filed(readable)
    judged_readable = judgements.judged(readable)
    assert judged_readable[declined][JUDGEMENT] == LEFT_TO_BE_FILED

    with costs.damaged_after_the_last_verdict(
            monkeypatch, len(costs.SETTLING),
            (costs.at(FINDINGS_RECORD), entry_damaged(declined))) as made:
        run = costs.whole_run(tmp_path, "left-left-out")
    run_printed = costs.printed(capsys)
    assert len(made) == len(costs.SETTLING)
    [left] = story_inspection.read_findings(run.run_dir, ARTIFACT,
                                            FIRST).left_out
    assert left.slug == declined

    assert kept.filed(run) == sorted(set(kept.filed(readable)) - {declined})
    for lines in (run.messages, run_printed):
        [said] = costs.lines_naming(lines, FINDINGS_RECORD, left.problem)
        clause = costs.clause_naming(said, FINDINGS_RECORD)
        assert cost_said(clause, left.named) == COST_UNFILED
        assert costs.CORRECTED["slug"] not in clause

    line, attempt_now, left_now = every_path.completion_line(run)
    assert (attempt_now, left_now) == (attempt, left_count)
    assert left_now == every_path.left_by_each_verdict(run)[attempt_now]
    assert [int(count) for count in costs.UNFILED_COUNT.findall(line)] == [1]

    account = decisions.account_of(run)
    assert account[UNFILED] == {declined: DECLINE_REASON}
    assert declined not in account["backlog"]
    assert account["discarded"] == readable_account["discarded"]

    judged = judgements.judged(run)
    assert judged[declined][JUDGEMENT] == LEFT_TO_BE_FILED
    assert judged[declined][JUDGEMENT_WORDS] == DECLINE_REASON
    assert FINDING_AS_WRITTEN not in judged[declined]
    dropped = costs.DROPPED["slug"]
    assert judged_readable[dropped][FINDING_AS_WRITTEN] == costs.DROPPED
    assert judgements.judged_aside_from_when(run)[dropped] == \
        judgements.judged_aside_from_when(readable)[dropped]


# --------------------------------------------------------------------------
# The first verdict, and a later one
# --------------------------------------------------------------------------


def test_a_first_verdict_says_what_it_could_not_read_or_left_out_and_splits_the_rest_as_before(
        tmp_path):
    """The first verdict of an attempt that routed two findings — correcting
    one and declining the other — over its findings record as the writer
    wrote it; with two unusable entries between the findings, one carrying
    its slug and one carrying none; damaged each way a record can be; taken
    away; and recording that the inspection did not run, while holding an
    unusable entry.

    With entries left out, events.log gains one line beside exactly the
    lines the readable verdict writes, naming the record and each entry left
    out with what failed; and the decisions record is byte for byte the
    readable verdict's. With the record unable to be read, events.log holds
    one line naming the record and what was wrong with it, and nothing is
    accounted as routed: no decisions record is written.

    The controls: the readable verdict, whose lines name no record; the
    missing record and the record of an inspection that did not run, which
    write nothing at all — each absence beside the record that ran and left
    entries out, whose line the same reading finds.
    """
    readable = fixed.accounting_dir(tmp_path, "readable", FOUND, OTHER_FOUND)
    fixed.account(readable, SPLITTING)
    readable_said = said_in(readable)
    assert readable_said
    assert costs.lines_naming(readable_said, FINDINGS_RECORD) == []

    left_out = fixed.accounting_dir(tmp_path, "left-out", FOUND, OTHER_FOUND)
    with_list(left_out / FINDINGS_RECORD, ROUTED_LIST,
              [FOUND, KEEPING_THE_SLUG.apply(PLANTED_ROUTED), OTHER_FOUND,
               costs.without("slug")(PLANTED_ROUTED)])
    reading = story_inspection.read_findings(left_out, ARTIFACT, FIRST)
    assert [bool(one.slug) for one in reading.left_out] == [True, False]
    fixed.account(left_out, SPLITTING)
    said = said_in(left_out)
    [note] = costs.lines_naming(said, FINDINGS_RECORD)
    for one in reading.left_out:
        assert one.named in note and one.problem in note, one
    assert [line for line in said if line != note] == readable_said
    assert fixed.artifact_bytes(left_out) == fixed.artifact_bytes(readable)

    for how in costs.DAMAGES:
        run_dir = fixed.accounting_dir(tmp_path, costs.slugged(how),
                                       FOUND, OTHER_FOUND)
        record = run_dir / FINDINGS_RECORD
        costs.leave(record, costs.done_to(how, costs.FINDINGS_LIST_FIELDS)(
            record.read_bytes()))
        unreadable = story_inspection.read_findings(run_dir, ARTIFACT, FIRST)
        assert unreadable.unreadable, how
        fixed.account(run_dir, SPLITTING)
        [line] = said_in(run_dir)
        assert costs.names_record(line, FINDINGS_RECORD), how
        assert unreadable.problem in line, how
        assert not (run_dir / DECISIONS_RECORD).exists(), how

    missing = fixed.accounting_dir(tmp_path, "missing", FOUND, OTHER_FOUND)
    (missing / FINDINGS_RECORD).unlink()
    fixed.account(missing, SPLITTING)
    assert said_in(missing) == []

    not_run = tmp_path / "not-run"
    not_run.mkdir()
    story_inspection.write_findings(
        not_run, ARTIFACT, FIRST, STORY_ID, ran=False,
        reason="MARKER-NOT-RUN the inspection was switched off",
        findings=[KEEPING_THE_SLUG.apply(PLANTED_ROUTED)])
    assert story_inspection.read_findings(not_run, ARTIFACT, FIRST).left_out
    fixed.account(not_run, SPLITTING)
    assert said_in(not_run) == []


@pytest.mark.parametrize("decision", list(costs.LATER_DECISIONS))
def test_a_later_verdict_decides_every_routed_finding_by_its_slug_where_the_record_now_leaves_it_out(
        tmp_path, decision):
    """The first verdict corrects one of two routed findings and leaves the
    other; the entry of one of them — the one the later verdict decides, or
    the other — is then damaged, keeping its slug or failing the brief schema
    in the slug itself, each way the schema refuses one; and a later verdict
    declines the corrected finding by name, drops it as not worth filing, or
    corrects the one left — the cases brief 548 names.

    Since story-271 a later verdict decides every finding the accounting
    records as routed by its slug, whatever the findings record now leaves
    out: the finding moves where the verdict puts it, the accounting is byte
    for byte what the same verdicts write over the readable record, and the
    lines the later verdict writes are word for word that verdict's, none of
    them naming the record. A later verdict naming nothing then writes no
    line and leaves the accounting as it is: the deciding verdict before it,
    which writes one, is its control.

    The controls: the same verdicts over the readable record, which move the
    finding as the damaged cases do; and a first verdict over the same record
    damaged, whose note the same reading finds naming the record. Each entry
    losing its slug sits beside the same entry keeping it.
    """
    later, slug, before, after = costs.LATER_DECISIONS[decision]
    readable = costs.split_then(tmp_path, "readable", slug, before)
    readable_said = costs.decided(readable, later)
    assert costs.placed(readable, slug) == after
    assert readable_said
    assert costs.lines_naming(readable_said, FINDINGS_RECORD) == []

    assert SLUG_DAMAGES
    for whose in (SLUG, OTHER_SLUG):
        for damage in (KEEPING_THE_SLUG, *SLUG_DAMAGES):
            case = (whose, damage.label)
            run_dir = costs.split_then(
                tmp_path, costs.slugged(f"left-out-{whose}-{damage.label}"),
                slug, before, entry_damaged(whose, ROUTED_LIST, damage.apply))
            [left] = story_inspection.read_findings(run_dir, ARTIFACT,
                                                    FIRST).left_out
            assert damage.field in left.problem, case
            assert left.slug == (whose if damage is KEEPING_THE_SLUG else ""), \
                case

            said = costs.decided(run_dir, later)
            assert costs.placed(run_dir, slug) == after, case
            assert fixed.artifact_bytes(run_dir) == \
                fixed.artifact_bytes(readable), case
            assert said == readable_said, case

            amended = fixed.artifact_bytes(run_dir)
            assert costs.decided(run_dir, PASS) == [], case
            assert fixed.artifact_bytes(run_dir) == amended, case

    first_over = fixed.accounting_dir(tmp_path, "first-over-left-out", FOUND,
                                      OTHER_FOUND)
    damage_in_place(first_over / FINDINGS_RECORD, ROUTED_LIST, slug)
    assert costs.lines_naming(costs.decided(first_over, costs.FIRST_SPLIT),
                              FINDINGS_RECORD)


# --------------------------------------------------------------------------
# What the judging stage is handed, and the slugs read before the accounting
# --------------------------------------------------------------------------


def test_the_judging_stage_is_handed_what_was_left_out_and_what_could_not_be_read_and_the_record_as_it_stands_otherwise(
        tmp_path):
    """The findings record as the judging stage is handed it. Holding an
    entry the reading leaves out, it is the record its writer writes holding
    the findings beside it alone, with the coordinator's statement beside
    them naming the entry left out and what failed — and not the record's
    own text. Leaving nothing out, it is the record's text exactly, even in
    a form its writer does not write, with no statement beside it. Unable to
    be read, each way, it is the coordinator's statement that the record
    could not be read, carrying the reading's own words for why and none of
    the record's text. Missing, it is nothing.

    The controls: for "not the record's own text", the record leaving
    nothing out, handed as its text stands, and the other way about; for "no
    statement", the record holding the entry left out, in whose hand-off the
    same parse finds one; for "none of the record's text", the record
    leaving nothing out, in whose hand-off the same search finds the
    findings' slugs and the story id its writer wrote. The story id is
    searched for beside the slugs because one damage, a number in place of
    the findings list, leaves no slug in the record, and every damage leaves
    the story id — so for each damage there is text the record still carries
    for the search to miss.
    """
    control = written(tmp_path / "control", FINDINGS_KIND,
                      [FOUND, OTHER_FOUND])
    damaged = written(tmp_path / "damaged", FINDINGS_KIND,
                      [FOUND, OTHER_FOUND])
    with_list(damaged, ROUTED_LIST,
              [FOUND, KEEPING_THE_SLUG.apply(PLANTED_ROUTED), OTHER_FOUND])
    [left] = story_inspection.read_findings(damaged.parent, ARTIFACT,
                                            FIRST).left_out
    handed_over = story_inspection.findings_handed_over(
        damaged.parent, ARTIFACT, FIRST)
    assert handed_over != damaged.read_text(encoding="utf-8")
    as_handed = json.loads(handed_over)
    assert HANDED_LEFT_OUT in as_handed
    [named] = as_handed.pop(HANDED_LEFT_OUT)
    assert left.named in named and left.problem in named
    assert as_handed == json.loads(control.read_text(encoding="utf-8"))

    compact = tmp_path / "compact" / FINDINGS_RECORD
    compact.parent.mkdir()
    compact.write_text(json.dumps(json.loads(control.read_text(
        encoding="utf-8"))), encoding="utf-8")
    assert story_inspection.read_findings(compact.parent, ARTIFACT,
                                          FIRST).left_out == ()
    as_it_stands = story_inspection.findings_handed_over(
        compact.parent, ARTIFACT, FIRST)
    assert as_it_stands == compact.read_text(encoding="utf-8")
    assert HANDED_LEFT_OUT not in json.loads(as_it_stands)
    # Text a record of these findings carries: the findings' slugs, and the
    # story id its writer writes beside them.
    record_texts = (SLUG, OTHER_SLUG, STORY_ID)
    for text in record_texts:
        assert text in as_it_stands, text

    for how in costs.DAMAGES:
        path = written(tmp_path / costs.slugged(how), FINDINGS_KIND,
                       [FOUND, OTHER_FOUND])
        costs.leave(path, costs.done_to(how, costs.FINDINGS_LIST_FIELDS)(
            path.read_bytes()))
        reading = story_inspection.read_findings(path.parent, ARTIFACT, FIRST)
        assert reading.unreadable, how
        # What the damage leaves of that text: the slugs where it leaves
        # them, and the story id, which no damage takes away.
        carried = [text for text in record_texts
                   if text.encode("utf-8") in path.read_bytes()]
        assert carried, how
        handed_over = story_inspection.findings_handed_over(
            path.parent, ARTIFACT, FIRST)
        assert json.loads(handed_over) == {HANDED_UNREADABLE: reading.problem}, \
            how
        for text in carried:
            assert text not in handed_over, (how, text)

    (tmp_path / "missing").mkdir()
    assert story_inspection.findings_handed_over(
        tmp_path / "missing", ARTIFACT, FIRST) is None


def routed_by_earlier_entries(run_dir: Path) -> tuple:
    """The slugs routed by an inspection of an entry a resume closed, as the
    one reading of where every finding of the run stands follows them."""
    earlier = [one for one in story_inspection.run_inspections(run_dir, ARTIFACT)
               if one.entry is not None]
    return tuple(
        slug for slug, stand in story_inspection.where_findings_stand(
            run_dir, ARTIFACT, inspections=earlier).items()
        if stand.kind == story_inspection.ROUTED)


def test_the_slugs_read_before_the_accounting_are_those_the_reading_kept_in_every_entry(
        tmp_path):
    """A run directory whose current entry's findings record, and whose
    earlier entry's, hold two findings and an entry between them that the
    reading leaves out though it carries a slug. The slugs read off the
    current entry, and the slugs the one reading of where every finding of
    the run stands follows as routed by an earlier entry of a resumed run,
    are those of the two findings, in their order. The control is the same
    records with that entry whole, whose slug both readings then answer
    among the rest."""
    planted = {"left out": KEEPING_THE_SLUG.apply(PLANTED_ROUTED),
               "whole": PLANTED_ROUTED}
    answered: dict = {}
    for how, entry in planted.items():
        run_dir = tmp_path / costs.slugged(how)
        earlier = story_coordinator.entry_dir(run_dir, 1)
        for directory in (run_dir, earlier):
            path = written(directory, FINDINGS_KIND, [FOUND, OTHER_FOUND])
            with_list(path, ROUTED_LIST, [FOUND, entry, OTHER_FOUND])
        story_inspection.write_held(earlier, ARTIFACT, FIRST, STORY_ID)
        answered[how] = (
            story_inspection.findings_slugs(run_dir, ARTIFACT, FIRST),
            routed_by_earlier_entries(run_dir))

    assert answered["left out"] == ((SLUG, OTHER_SLUG),) * 2
    assert answered["whole"] == ((SLUG, PLANTED_ROUTED["slug"], OTHER_SLUG),) * 2


# --------------------------------------------------------------------------
# A whole run, its records holding a damaged entry from the moment they were
# written
# --------------------------------------------------------------------------


@contextlib.contextmanager
def planted_as_inspected(monkeypatch, *plants):
    """Each of `plants` — the function composing a record's name, one of its
    lists, and an entry — put into that list of the record as each
    inspection writes it, between its first entry and the rest, before
    anything reads it. Answers the records planted into."""
    real = story_inspection.inspect_before_stage
    planted: list = []

    def then_planted(run_dir, *args, artifact, attempt, **keywords):
        real(run_dir, *args, artifact=artifact, attempt=attempt, **keywords)
        for compose, inside, entry in plants:
            path = Path(run_dir) / compose(artifact, attempt)
            record = json.loads(path.read_text(encoding="utf-8"))
            record[inside] = (record[inside][:1] + [copied(entry)]
                              + record[inside][1:])
            path.write_text(json.dumps(record, indent=2) + "\n",
                            encoding="utf-8")
            planted.append(path)

    with monkeypatch.context() as patched:
        patched.setattr(story_inspection, "inspect_before_stage", then_planted)
        yield planted


#: What the completion line adds where one finding the run would send on
#: could not be filed for want of its text.
UNFILED_FOR_WANT_OF_TEXT = (
    "; 1 of the findings left could not be filed, because their findings "
    "record could not be read or left their entry out")


def what_the_run_did(run) -> dict:
    """Everything a run did with the findings beside a left-out one, by
    where it went: what the judging stage was handed on each entry, but for
    the coordinator's statement naming an entry left out, the decisions
    record, the accounting's lines, what was filed, the completion line, the
    completion report's account and the judgement log."""
    return {
        "status": (run.code, run.state["status"]),
        "handed": [handed_record(prompt)
                   for prompt in run.runner.prompts[JUDGING]],
        "decided": json.loads((run.run_dir / DECISIONS_RECORD).read_text(
            encoding="utf-8")),
        "accounted": [one["message"] for one in inspected.accounting_events(run)],
        "filed": kept.filed(run),
        "completion": [one["message"] for one in inspected.filed_events(run)],
        "reported": decisions.account_of(run),
        "kept": judgements.judged_aside_from_when(run),
    }


def test_across_a_whole_run_the_findings_beside_a_left_out_one_go_exactly_where_they_would_without_it(
        tmp_path, monkeypatch, capsys):
    """The decisions module's whole run, beside the same run with a damaged
    entry put into the findings record and the held record as each
    inspection writes them — one damage of each way read off the brief
    schema, and an entry that is not an object — and with an unusable area
    suggestion and a refused suggestion that is not text in the held record.

    Every finding beside the left-out entries is handed to the judging
    stage, accounted, filed, counted on the completion line, reported and
    kept exactly as in the run whose records never held them — the
    completion line saying beside those counts, since #704, that one finding
    could not be filed for want of its text, the left-out routed one, which
    the run would send on: the judging
    stage is handed the very record that run was handed, finding for
    finding. Beside those findings, on every entry of the judging stage —
    the first, and the verification the correction pass returns to — it is
    handed the coordinator's statement naming the entry left out and what
    failed. The first verdict names the findings record and its left-out
    entry in events.log, and the filing's line names the entry left out of
    each record with what it cost — the routed one, which no verdict reached,
    could not be filed, the one beside the change not filed, and each
    suggestion not read.

    The control is the run whose records never held the damaged entries,
    which names neither record in any line and is handed no statement on
    any entry — the absences the damaged runs show the same readings
    finding.
    """
    control = costs.whole_run(tmp_path, "whole-control")
    capsys.readouterr()
    did = what_the_run_did(control)
    for record in (FINDINGS_RECORD, HELD_RECORD):
        assert costs.lines_naming(control.messages, record) == []
    assert did["handed"]
    assert left_out_handed(control) == [None] * len(did["handed"])

    unusable = unusable_suggestion(
        suggestion_as_written(tmp_path / "suggested", SUGGESTED))
    assert inspection._suggestion_problem(unusable)
    damages = {damage.label: damage.apply for damage in ONE_OF_EACH_WAY.values()}
    damages["a number in place of a finding"] = lambda found: costs.NOT_A_LIST
    for label, damage in damages.items():
        with planted_as_inspected(
                monkeypatch,
                (story_inspection.findings_artifact_file, ROUTED_LIST,
                 damage(PLANTED_ROUTED)),
                (story_inspection.held_artifact_file, BESIDE_LIST,
                 damage(PLANTED_BESIDE)),
                (story_inspection.held_artifact_file, SUGGESTIONS_LIST,
                 unusable),
                (story_inspection.held_artifact_file, REFUSED_LIST,
                 costs.NOT_A_LIST)) as planted:
            run = costs.whole_run(tmp_path, f"whole-{costs.slugged(label)}")
        capsys.readouterr()
        assert planted, label
        done = what_the_run_did(run)
        # Since #704 the left-out routed finding, which no verdict reached, is
        # one the run would send on: where it keeps its slug, the report and
        # the judgement log name it as one that could not be filed, on the
        # ground no verdict reached it, and the completion line counts it.
        # Everything else is the control's, exactly.
        planted = PLANTED_ROUTED["slug"]
        kept_planted = done["kept"].pop(planted, None)
        reported_planted = [section for section, named in done["reported"].items()
                            if isinstance(named, dict)
                            and named.pop(planted, None) is not None]
        completion = done.pop("completion")
        assert done == {name: value for name, value in did.items()
                        if name != "completion"}, label
        assert [line.replace(UNFILED_FOR_WANT_OF_TEXT, "")
                for line in completion] == did["completion"], label
        assert all(UNFILED_FOR_WANT_OF_TEXT in line for line in completion) \
            is (kept_planted is not None), label
        if kept_planted is not None:
            assert kept_planted[judgements.JUDGEMENT] == \
                story_inspection.LEFT_TO_BE_FILED, label
            assert kept_planted[judgements.JUDGEMENT_WORDS] == \
                story_inspection.NO_VERDICT_GROUND, label
            assert reported_planted, label

        findings = story_inspection.read_findings(run.run_dir, ARTIFACT, FIRST)
        held = story_inspection.read_held(run.run_dir, ARTIFACT, FIRST)
        [routed_left] = findings.left_out
        statements = left_out_handed(run)
        assert len(statements) == len(did["handed"]), label
        for statement in statements:
            assert statement, label
            [named] = statement
            assert routed_left.named in named, label
            assert routed_left.problem in named, label
        assert len(held.left_out) == 3, label
        [note, line] = costs.lines_naming(run.messages, FINDINGS_RECORD)
        assert routed_left.named in note and routed_left.problem in note, label
        assert costs.names_record(line, HELD_RECORD), label
        assert cost_said(costs.clause_naming(line, FINDINGS_RECORD),
                         routed_left.named) == COST_UNFILED, label
        held_clause = costs.clause_naming(line, HELD_RECORD)
        for one in held.left_out:
            assert cost_said(held_clause, one.named) == (
                COST_BESIDE if one.field == BESIDE_LIST else COST_SUGGESTION), \
                (label, one)


# --------------------------------------------------------------------------
# The target's own list of kinds
# --------------------------------------------------------------------------


#: The field of a finding naming its kind: the one the brief schema, as
#: loaded, fills with the harness's list of kinds.
KIND_FIELD = next(
    field for field, shape in costs.BRIEF["properties"].items()
    if shape.get("enum") == list(schema_validator.vocabulary_names(
        schema_validator.BRIEF_CATEGORIES_VOCABULARY)))


def listed_run(tmp_path: Path, monkeypatch, listing) -> inspected.Run:
    """The decisions module's whole run under a target holding the kinds
    module's own list, naming it or not, whose findings are all of the kind
    that listing accepts; with a finding of the kind it refuses put into the
    findings record as each inspection writes it, so the reading has a
    finding of another list's kind to leave out."""
    name = f"listed-{costs.slugged(listing.label)}"
    kinds_file = tmp_path / f"{name}-target" / kinds.KINDS_REL
    kinds_file.parent.mkdir(parents=True, exist_ok=True)
    kinds_file.write_text(kinds.kinds_text(), encoding="utf-8")
    target, harness = fixed.fresh(tmp_path, name, config=listing.settings())
    of_its_kind = [{**one, KIND_FIELD: listing.accepted[kinds.NAME]}
                   for one in costs.READING]
    refused = {**PLANTED_ROUTED, KIND_FIELD: listing.refused[kinds.NAME]}
    with planted_as_inspected(
            monkeypatch,
            (story_inspection.findings_artifact_file, ROUTED_LIST, refused)):
        run = inspected.drive(target, harness, tmp_path,
                              findings=of_its_kind,
                              verdicts=[copied(one) for one in costs.SETTLING],
                              name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


def without_kinds(value):
    """`value` with every finding's kind taken out, wherever it is held."""
    if isinstance(value, dict):
        return {key: without_kinds(one) for key, one in value.items()
                if key != KIND_FIELD}
    if isinstance(value, list):
        return [without_kinds(one) for one in value]
    return value


def test_every_reader_judges_against_the_list_of_kinds_the_target_names(
        tmp_path, monkeypatch, capsys):
    """The decisions module's whole run under a target naming a list of its
    own, its findings of a kind that list declares and the harness's does
    not, beside the same run under a target naming none, its findings of a
    harness kind that list leaves out.

    Each finding is handed to the judging stage, accounted, filed, counted,
    reported and kept exactly as the other run's finding is, but for the
    kind it carries: no reader leaves it out by judging it against the
    harness's own list.

    The control, in each run, is a finding of the kind the other list
    declares, put into the findings record as each inspection writes it: the
    first verdict names it as left out, and the judging stage is handed the
    coordinator's statement naming it, each with a problem naming its kind,
    so the readers judge against a list and not against nothing. That
    statement is compared nowhere between the runs, because its problem
    quotes the run's own list.
    """
    runs = {listing.label: listed_run(tmp_path, monkeypatch, listing)
            for listing in kinds.LISTINGS}
    capsys.readouterr()
    did = {label: what_the_run_did(run) for label, run in runs.items()}
    named, unnamed = (did[listing.label] for listing in kinds.LISTINGS)
    for one in did.values():
        record = one["handed"][0]
        assert sorted(found["slug"] for found in record[ROUTED_LIST]) == \
            costs.slugs(*decisions.SETTLED)
    assert without_kinds(named) == without_kinds(unnamed)

    for label, run in runs.items():
        said = costs.lines_naming(run.messages, FINDINGS_RECORD,
                                  PLANTED_ROUTED["slug"])
        assert said, label
        for line in said:
            assert KIND_FIELD in line, (label, line)
        statements = left_out_handed(run)
        assert statements, label
        for statement in statements:
            assert statement, label
            [named_there] = statement
            assert PLANTED_ROUTED["slug"] in named_there, (label, named_there)
            assert KIND_FIELD in named_there, (label, named_there)


def test_where_the_targets_list_cannot_be_loaded_no_reader_judges_against_the_harnesss_list_instead(
        tmp_path, capsys, filings):
    """A target naming a list of kinds that is not JSON, beside a target
    naming none, and records holding findings of a harness kind.

    Handed the brief schema filled from the target's list, a findings record
    and a held record holding a finding to judge each read as unable to be
    read, the problem naming the file; records holding none read as they
    read under a list that loads. The slugs read before the accounting are
    none, and the judging stage is handed, in place of the record's text,
    the coordinator's statement that it could not be read, carrying the
    reading's own words, which name the file, and neither finding's slug; a
    record holding no finding is handed as its text. The first verdict, handed that target, says the findings record cannot
    be read, naming the file, and accounts nothing as routed; the filing at
    completion says the same in its line and files nothing from it; the
    completion report's account names the finding its verdict left among
    those not filed, and not among the findings sent to the backlog; and the
    judgement log raises nothing. None of these entry points raises.

    The control is the target naming no list, under which the same records
    read with every finding kept, the judging stage is handed the record's
    text, both slugs in it, the first verdict accounts both findings as
    routed, the filing files the one its verdict left, and the report's
    account sends that finding to the backlog and names none not filed.
    """
    named, unnamed = kinds.LISTINGS
    broken, broken_config = kinds.kinds_target(tmp_path, named, name="broken")
    loading, loading_config = kinds.kinds_target(tmp_path, unnamed,
                                                 name="loading")
    the_file = str(broken / kinds.KINDS_REL)
    kinds.write_case(broken / kinds.KINDS_REL, "not JSON")
    for target in (broken, loading):
        conftest.init_repository(target)
    shapes = {
        "broken": story_inspection.brief_shape(broken, broken_config,
                                               conftest.HARNESS_ROOT),
        "loading": story_inspection.brief_shape(loading, loading_config,
                                                conftest.HARNESS_ROOT),
    }
    assert shapes["broken"].schema is None
    assert the_file in shapes["broken"].problem
    assert shapes["loading"].schema is not None

    holding = tmp_path / "holding"
    written(holding, FINDINGS_KIND, [FOUND, OTHER_FOUND])
    story_inspection.write_held(holding, ARTIFACT, FIRST, STORY_ID,
                                findings=[HELD], area_suggestions=[SUGGESTED])
    empty = tmp_path / "empty"
    written(empty, FINDINGS_KIND, [])
    story_inspection.write_held(empty, ARTIFACT, FIRST, STORY_ID,
                                area_suggestions=[SUGGESTED])
    for read in (story_inspection.read_findings, story_inspection.read_held):
        under_loading = read(holding, ARTIFACT, FIRST, shape=shapes["loading"])
        assert under_loading.record is not None
        assert under_loading.left_out == ()
        refused = read(holding, ARTIFACT, FIRST, shape=shapes["broken"])
        assert refused.unreadable and the_file in refused.problem
        nothing_to_judge = read(empty, ARTIFACT, FIRST, shape=shapes["broken"])
        assert not nothing_to_judge.unreadable
        assert nothing_to_judge.record == read(
            empty, ARTIFACT, FIRST, shape=shapes["loading"]).record
    assert story_inspection.findings_slugs(
        holding, ARTIFACT, FIRST, shape=shapes["broken"]) == ()
    assert story_inspection.findings_slugs(
        holding, ARTIFACT, FIRST, shape=shapes["loading"]) == (SLUG, OTHER_SLUG)
    refused_findings = story_inspection.read_findings(
        holding, ARTIFACT, FIRST, shape=shapes["broken"])
    assert refused_findings.unreadable
    assert the_file in refused_findings.problem
    refused_handed = story_inspection.findings_handed_over(
        holding, ARTIFACT, FIRST, shape=shapes["broken"])
    assert json.loads(refused_handed) == {
        HANDED_UNREADABLE: refused_findings.problem}
    as_it_stands = (holding / FINDINGS_RECORD).read_text(encoding="utf-8")
    assert story_inspection.findings_handed_over(
        holding, ARTIFACT, FIRST, shape=shapes["loading"]) == as_it_stands
    for slug in (SLUG, OTHER_SLUG):
        assert slug in as_it_stands, slug
        assert slug not in refused_handed, slug
    assert story_inspection.findings_handed_over(
        empty, ARTIFACT, FIRST, shape=shapes["broken"]) == \
        (empty / FINDINGS_RECORD).read_text(encoding="utf-8")

    accounted: dict = {}
    for label, target, config in (("broken", broken, broken_config),
                                  ("loading", loading, loading_config)):
        run_dir = target / ".harness" / "runs" / STORY_ID
        written(run_dir, FINDINGS_KIND, [FOUND, OTHER_FOUND])
        assert story_inspection.account_after_verdict(
            run_dir, target, config, conftest.HARNESS_ROOT, STORY_ID,
            artifact=ARTIFACT, attempt=FIRST, verdict=SPLITTING) is None
        accounted[label] = run_dir
    [note] = said_in(accounted["broken"])
    assert costs.names_record(note, FINDINGS_RECORD) and the_file in note
    assert not (accounted["broken"] / DECISIONS_RECORD).exists()
    assert sorted(story_inspection.routed_slugs(
        accounted["loading"], ARTIFACT, FIRST)) == sorted([SLUG, OTHER_SLUG])

    filed: dict = {}
    reported: dict = {}
    for label, target, config in (("broken", broken, broken_config),
                                  ("loading", loading, loading_config)):
        run_dir = target / ".harness" / "runs" / f"{STORY_ID}-filed"
        fixed.accounting_dir(run_dir.parent, run_dir.name, FOUND, OTHER_FOUND)
        fixed.account(run_dir, SPLITTING)
        costs.started(run_dir, SPLITTING)
        before = len(filings)
        assert story_inspection.file_at_completion(
            run_dir, target, config, conftest.HARNESS_ROOT, STORY_ID,
            costs.STAGES) is None
        filed[label] = sorted(slug for call in filings[before:] for slug in call)
        account = story_inspection.account_for_the_report(
            run_dir, costs.STAGES, target_root=target, config=config)
        assert account.problem == "", label
        reported[label] = ([one.slug for one in account.to_the_backlog],
                           [one.slug for one in account.unfiled])
        assert story_inspection.keep_judgements(
            run_dir, costs.STAGES, target_root=target, config=config) is None
        if label == "broken":
            [line] = costs.lines_naming(said_in(run_dir), FINDINGS_RECORD,
                                        the_file)
    capsys.readouterr()
    assert OTHER_SLUG in filed["loading"]
    assert OTHER_SLUG not in filed["broken"]
    backlog, unfiled = reported["loading"]
    assert OTHER_SLUG in backlog and unfiled == []
    backlog, unfiled = reported["broken"]
    assert OTHER_SLUG not in backlog and unfiled == [OTHER_SLUG]


# --------------------------------------------------------------------------
# An earlier entry of a resumed run
# --------------------------------------------------------------------------


def test_an_earlier_entrys_left_out_entries_are_named_with_every_other_in_the_one_line(
        tmp_path, monkeypatch, capsys):
    """The cost module's run that escalated and was resumed, beside the same
    run with entries left out of three records once its last verdict is
    accounted: of the earlier entry's findings record, the finding that
    entry left, the one the later entry repaired and the one that entry
    dropped; of the earlier entry's held record, its finding beside the
    change; and of the current entry's held record, its own.

    One line on stderr and one in events.log name all three records, the
    earlier entry's by their path from the run directory, and each entry
    left out with what it cost: the finding the earlier entry left could not
    be filed, the one the later entry repaired cost nothing, the dropped one
    is a drop kept without its words, and each finding beside the change is
    not filed. Only the later entry's own finding is filed. The report names
    the earlier finding left in its sentence for findings not filed, the
    repaired one as repaired and the dropped one as discarded; the judgement
    log keeps the earlier finding left, and the drop, without the finding as
    written.

    The control is the readable run, which files what each entry left,
    names none of the records in one line, and keeps the drop with the
    finding as written.
    """
    readable = costs.stopped_and_resumed(tmp_path, monkeypatch,
                                         "resumed-readable")
    readable_printed = costs.printed(capsys)
    earlier_left = costs.EARLIER_LEFT["slug"]
    repaired = costs.EARLIER_REPAIRED["slug"]
    dropped = costs.EARLIER_DROPPED["slug"]
    beside_then = costs.EARLIER_BESIDE["slug"]
    beside_now = costs.LATER_BESIDE["slug"]
    records = [costs.earlier_name(readable, FINDINGS_RECORD),
               costs.earlier_name(readable, HELD_RECORD), HELD_RECORD]

    def naming_every_record(lines) -> list[str]:
        """The lines naming all three records. The resume's own line, which
        every resumed run says, lists the names of the records it archived
        and is not among them: it names the earlier entry's by their names
        alone and not by their path from the run directory."""
        return [one for one in lines
                if all(costs.names_record(one, record) for record in records)]

    for lines in (readable.messages, readable_printed):
        assert naming_every_record(lines) == []
    assert {earlier_left, beside_then, beside_now} <= set(kept.filed(readable))
    assert judgements.judged(readable)[dropped][FINDING_AS_WRITTEN] == \
        costs.EARLIER_DROPPED

    run = costs.stopped_and_resumed(
        tmp_path, monkeypatch, "resumed-left-out",
        (costs.in_the_earlier_entry(FINDINGS_RECORD),
         entry_damaged({earlier_left, repaired, dropped})),
        (costs.in_the_earlier_entry(HELD_RECORD),
         entry_damaged(beside_then, BESIDE_LIST)),
        (costs.at(HELD_RECORD), entry_damaged(beside_now, BESIDE_LIST)))
    run_printed = costs.printed(capsys)
    expected = {
        records[0]: {earlier_left: COST_UNFILED, repaired: COST_NOTHING,
                     dropped: COST_WORDLESS},
        records[1]: {beside_then: COST_BESIDE},
        records[2]: {beside_now: COST_BESIDE},
    }

    assert kept.filed(run) == sorted(
        set(kept.filed(readable)) - {earlier_left, beside_then, beside_now})
    assert kept.filed(run) == costs.slugs(costs.LATER_LEFT)
    for lines in (run.messages, run_printed):
        [line] = naming_every_record(lines)
        for record, entries in expected.items():
            clause = costs.clause_naming(line, record)
            for slug, cost in entries.items():
                assert cost_said(clause, slug) == cost, (record, slug)
    account = decisions.account_of(run)
    assert list(account[UNFILED]) == [earlier_left]
    assert repaired in account["repaired"]
    assert list(account["discarded"]) == [dropped]
    judged = judgements.judged(run)
    assert judged[earlier_left][JUDGEMENT] == LEFT_TO_BE_FILED
    for slug in (earlier_left, dropped):
        assert FINDING_AS_WRITTEN not in judged[slug], slug
