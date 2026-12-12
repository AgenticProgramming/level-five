"""Independent validation for story-271 (#518, folding #548): a damaged entry
in a decisions record costs only the finding it was about, which is filed
saying its decision could not be read, and a later verdict records every
decision it makes.

When a story's run finishes, it files the problems its checks left as briefs,
and to know what each check decided about each problem it reads a decisions
file every attempt keeps. One damaged entry in that file used to be read as
though it were not there, and nothing said so: a problem the checks left could
go unfiled, a fix the run never started could count as made, a problem the
checking stage raised itself could be lost, and a brief could say its check
recorded no reason when it had. The file's shape is now stated once, as a
schema, and each entry is checked against it on its own: a damaged entry is
left out and costs only the problems it could have been about, each filed with
a sentence saying what the checks decided about it could not be read. This
module plants damaged entries beside readable ones, in single calls and in a
whole run, each case beside the same record or run without the damage, and
holds the story's criteria:

  * **one shape** — the decisions record's fields, their types and the shape
    of an entry of each of its lists are stated in one schema, loaded here by
    the name the reading loads it by — that the manifest registers every
    shipped schema, and that each uses only what the validator checks, are
    the inventory tests' in tests/test_artifact_schemas.py — and which own
    fields are lists and what an entry must carry move with that schema as it
    is loaded;
  * **every written record conforms** — a record its writer writes, with
    every optional list and field written, satisfies the schema and writes
    no field it does not declare, at any level, and a record written before
    a field existed reads as it is;
  * **each own field and each entry judged on its own** — every damage read
    off the schema is left out of a record that still reads, named by its
    slug or key where that reads and by its list and position otherwise,
    with what failed, and the entries beside it read as written;
  * **what an entry left out costs** — the finding it names, or else the
    findings its list leaves unsettled; nothing for an entry of a derived
    list, a routed entry the other lists place, a left slug whose finding's
    left entry still reads — alone or with that finding's routed slug — or
    one of the record's own counts and labels; and every other finding,
    such a finding among them, is read by every reader as the record whole
    reads it;
  * **what such a finding counts as** — left, on the ground saying what the
    verifications decided about it could not be read, and never repaired,
    dropped, abandoned or a fix not started; filed so at completion,
    reported among the findings sent to the backlog and kept as left to be
    filed, and named as one the filing could not file where its text is not
    at hand;
  * **a finding of the checking stage's own** — filed from its words with
    that ground, under its own key or the key its words derive, and lost
    with its entry, and said to be, where its words do not read;
  * **the one line** — names each such record of every attempt of every
    entry, each entry left out with what failed, and what it cost, and the
    completion line counts the final attempt's costed findings apart;
  * **written over, not set aside** — a later verdict, the record of started
    fixes and the record of undone repairs amend such a record, say so once
    after the write and leave it reading with nothing left out; one that
    writes nothing says nothing, one whose write fails says nothing of it,
    and neither record raises over an entry that is not an object or a count
    holding text;
  * **the slugs read for the coordinator** — carry every slug the decisions
    record routes, so in a whole run a later verdict naming a routed finding
    whose findings-record entry was left out is matched to that finding;
  * **an earlier entry** — its damaged record is named in the one line, and
    an amendment of it is said in the run's own events.log;
  * **a schema that cannot be loaded** — makes every decisions record that is
    there one that cannot be read as a whole, naming the schema's file, and
    stops nothing.

#548's later verdict over a findings record that leaves a routed finding out,
is missing or cannot be read — acting on, declining and dropping it — is held
beside the tests of that verdict this story rewrote, in
tests/test_a_damaged_finding_costs_only_itself.py and
tests/test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost.py.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "nothing is left out" of a record as its writer wrote it beside every
    damage read off the schema, which the same reading leaves out; and "no
    field written that the schema does not declare" beside a copy with one
    planted at each level, which the same walk reports;
  * "the changed schema leaves nothing out" beside the same record under the
    shipped schema, and the other way about;
  * "an entry costs no finding" beside the entries of the same record that
    cost one, read by the same reading; "a costed finding is not acted on,
    dropped, abandoned or a fix not started" beside the record whole and the
    record with its fixes started, whose same readers place findings so;
  * "the readable run says nothing naming the decisions record" and "counts
    nothing apart" beside the damaged run, whose line the same reading finds;
  * "not filed" beside the readable run, whose queue the same reading finds
    holding the finding;
  * "nothing is set aside" beside a later verdict over a record that cannot
    be read as a whole, which the same search finds kept aside; "nothing is
    printed but the note" beside the same write made to fail, whose failure
    the same capture holds; "one that writes nothing says nothing" beside the
    writing call before it;
  * "the slugs read with no decisions record do not carry the finding left
    out" beside the same records with one, which do;
  * "the earlier entry's own events.log gains nothing" beside the run's own,
    which gains the note.

Every stage name and record name is read off the workflow the borrowed drivers
build or produced by the function that writes the name; every damage, and
every field a damage is planted in, is read off the decisions schema as its
loader loads it; and every saying of what an entry cost and every ground is
read off the module that declares it. Nothing here reaches a model and nothing
here sleeps.
"""
from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Callable, NamedTuple

import pytest

import atomic_write
import conftest
import schema_validator
import story_coordinator
import story_inspection

import test_a_damaged_finding_costs_only_itself as damaged_finding
import test_a_decisions_record_is_never_half_written_and_an_unreadable_one_is_said as decisions
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_pause_after_a_verdict_loses_none_of_its_decisions as kept
import test_a_record_the_completion_filing_cannot_read_is_said_with_what_it_cost as costs
import test_a_reviewers_judgement_reaches_the_brief_and_outlives_the_run as judgements
import test_inspection_findings_reach_the_story as inspected
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)


# --------------------------------------------------------------------------
# The names, read off the workflow, the functions that write them and the
# modules and schema that declare them
# --------------------------------------------------------------------------


STORY_ID = inspected.STORY_ID
ARTIFACT = costs.ARTIFACT
FIRST = costs.FIRST

DECISIONS_RECORD = costs.DECISIONS_RECORD
FINDINGS_RECORD = costs.FINDINGS_RECORD

#: The decisions record's shape as its loader loads it, by the name the
#: reading loads it by.
SHAPE = costs.DECISIONS_SHAPE
SCHEMA_NAME = story_inspection.DECISIONS_SCHEMA

DAMAGED_GROUND = story_inspection.DAMAGED_DECISION_GROUND
UNREADABLE_GROUND = story_inspection.UNREADABLE_DECISIONS_GROUND
NOT_STARTED_GROUND = story_inspection.NOT_STARTED_GROUND
NOT_STARTED = story_inspection.NOT_STARTED
OWN_ACTED_ON = story_inspection.OWN_ACTED_ON

COST_FILED_UNDECIDED = story_inspection.COST_FILED_UNDECIDED
COST_LOST = story_inspection.COST_LOST
COST_NO_FINDING = story_inspection.COST_NO_FINDING
COST_NOTHING = story_inspection.COST_NOTHING
COST_UNFILED = story_inspection.COST_UNFILED
COST_FILED_ELSEWHERE = story_inspection.COST_FILED_ELSEWHERE

JUDGEMENT = costs.JUDGEMENT
JUDGEMENT_WORDS = costs.JUDGEMENT_WORDS
LEFT_TO_BE_FILED = costs.LEFT_TO_BE_FILED

PASS = inspected.PASS
verdict = fixed.verdict
correction_of = fixed.correction_of
declining = judgements.declining

DECLINE_REASON = fixed.DECLINE_REASON
DROP_REASON = decisions.DROP_REASON
DROP_WORDS = fixed.DROP_WORDS
GROUND = fixed.GROUND

#: The words a spent pass allowance is recorded with here: input this module
#: supplies.
SPENT = "MARKER-ENTRY-SPENT the correction allowance was already spent"

#: The record's lists by what they hold — the routed slugs, those acted on and
#: those left, the left entries of routed findings and of the checking
#: stage's own, the fixes not started, and the checking stage's own findings
#: acted on — as the record's writer and readers name them. Every other list
#: the schema declares is derived from the left entries, or says only where
#: the verdict that settled a finding stood, and an entry of it costs no
#: finding.
ROUTED_LIST, ACTED_LIST, LEFT_LIST = ("routed_slugs", "acted_on_slugs",
                                      "remainder_slugs")
DECLINED_LIST, OWN_LEFT_LIST = "declined", "own_left"
ROLE_LISTS = (ROUTED_LIST, ACTED_LIST, LEFT_LIST, DECLINED_LIST, OWN_LEFT_LIST,
              NOT_STARTED, OWN_ACTED_ON)
DERIVED_LISTS = tuple(name for name, shape in SHAPE["properties"].items()
                      if shape.get("type") == "array" and name not in ROLE_LISTS)
OWN_SCALARS = tuple(name for name, shape in SHAPE["properties"].items()
                    if shape.get("type") != "array")


def entry_shape(name: str) -> dict:
    """The shape the schema gives an entry of the list `name`."""
    return SHAPE["properties"][name]["items"]


def part_shape(name: str, part: str) -> dict:
    """The shape the schema gives the field `part` of an entry of `name`."""
    return entry_shape(name)["properties"][part]


#: The field an entry is told by — the one an entry of the fixes not started
#: is required to carry — and, of a left entry of the checking stage's own,
#: the finding as written it is required to carry beside it.
[SLUG_PART] = entry_shape(NOT_STARTED)["required"]
[FINDING_PART] = [part for part in entry_shape(OWN_LEFT_LIST)["required"]
                  if part != SLUG_PART]

#: A field a left entry may carry and need not: the first the schema declares.
OPTIONAL_PART = next(part for part in entry_shape(DECLINED_LIST)["properties"]
                     if part not in entry_shape(DECLINED_LIST)["required"])

#: The marker a fix not started carries for a finding of the checking stage's
#: own: the field of its entry, not required, that the schema types as true or
#: false.
OWN_MARKER = next(
    part for part, shape in entry_shape(NOT_STARTED)["properties"].items()
    if part not in entry_shape(NOT_STARTED)["required"]
    and shape.get("type") == "boolean")

#: The first of the record's own fields the schema types as a whole number.
COUNT_FIELD = next(name for name in OWN_SCALARS
                   if SHAPE["properties"][name].get("type") == "integer")


# --------------------------------------------------------------------------
# Every way a field or an entry fails the schema, read off it
# --------------------------------------------------------------------------


#: A value of each kind JSON has, the cost module's.
JSON_VALUES = costs.JSON_VALUES


def kinds_refused(shape: dict) -> list[tuple[str, object]]:
    """Each kind of JSON value the type of `shape` refuses, with a value of
    it — the validator's own reading of a type, so no rule of one is restated
    here."""
    if "type" not in shape:
        return []
    typed = {"type": shape["type"]}
    return [(how, value) for how, value in JSON_VALUES.items()
            if schema_validator.validate(value, typed)]


def refused_value(shape: dict):
    """The first of those values."""
    return kinds_refused(shape)[0][1]


class Damage(NamedTuple):
    """One way an own field, or an entry of one of a decisions record's
    lists, fails the decisions schema as loaded: what it is, the own field it
    is in, the entry's position in that list counting from one — 0 for an own
    field — the field of the entry it is in, "" for a whole entry or an own
    field, and what it does to a record."""

    label: str
    field: str
    position: int
    part: str
    apply: Callable[[dict], None]


def putting(name: str, index: int | None, part: str | None, value):
    def apply(record: dict) -> None:
        planted = json.loads(json.dumps(value))
        if index is None:
            record[name] = planted
        elif part is None:
            record[name][index] = planted
        else:
            record[name][index][part] = planted
    return apply


def removing(name: str, index: int, part: str):
    def apply(record: dict) -> None:
        del record[name][index][part]
    return apply


def damages_of(record: dict) -> list[Damage]:
    """Every way each own field and each entry of `record` can fail the
    decisions schema as loaded, read off it: each own field it declares
    other than a list given each kind of value that field's type refuses;
    each entry of each list given each kind of value the entry's type
    refuses; and, of an entry shaped as an object, each field the shape
    requires left out, each field it declares given each kind of value that
    field's type refuses, and each field declared inside one of those given
    likewise. Only what `record` holds is damaged, so the record decides which
    entries there are and the schema how each fails; a field the schema
    gains, loses or retypes moves these with no edit here."""
    found: list[Damage] = []
    for name, declared in SHAPE["properties"].items():
        if name not in record:
            continue
        if declared.get("type") != "array":
            for how, value in kinds_refused(declared):
                found.append(Damage(f"its {name} holding {how}", name, 0, "",
                                    putting(name, None, None, value)))
            continue
        items = declared.get("items")
        if not isinstance(items, dict):
            continue
        for index, _entry in enumerate(record[name]):
            at = f"{name}[{index}]"
            for how, value in kinds_refused(items):
                found.append(Damage(f"{at} replaced by {how}", name, index + 1,
                                    "", putting(name, index, None, value)))
            for part in items.get("required") or ():
                found.append(Damage(f"{at} lacking its {part}", name,
                                    index + 1, part,
                                    removing(name, index, part)))
            for part, shape in (items.get("properties") or {}).items():
                for how, value in kinds_refused(shape):
                    found.append(Damage(
                        f"{at} with its {part} holding {how}", name,
                        index + 1, part, putting(name, index, part, value)))
                for inner, inner_shape in (shape.get("properties") or {}).items():
                    for how, value in kinds_refused(inner_shape):
                        found.append(Damage(
                            f"{at} with its {part}'s {inner} holding {how}",
                            name, index + 1, part,
                            putting(name, index, part, {inner: value})))
    return found


# --------------------------------------------------------------------------
# The records this module writes and damages
# --------------------------------------------------------------------------


#: The routed findings these records hold, one for each thing a verdict
#: decides about one: acted on, declined with a reason, dropped as not worth
#: filing, and abandoned by a spent pass allowance.
ACTED = kept.about_the_change(
    "zzz-entry-acted-on", "MARKER-ENTRY-ACTED the helper misses a case")
DECLINED = kept.about_the_change(
    "zzz-entry-declined", "MARKER-ENTRY-DECLINED the fix needs a choice")
DROPPED = kept.about_the_change(
    "zzz-entry-dropped", "MARKER-ENTRY-DROPPED a stray comma in a comment")
ABANDONED = kept.about_the_change(
    "zzz-entry-abandoned", "MARKER-ENTRY-ABANDONED its pass was never run")
ROUTED = [ACTED, DECLINED, DROPPED, ABANDONED]
LEFT = [DECLINED, DROPPED, ABANDONED]

#: The findings of the checking stage's own these records hold, each
#: carrying the classification a brief is filed from: the fixed-finding
#: module's, which the run leaves, and one a verdict acted on. Each is keyed
#: by the key its words derive, which is the key the run follows it by.
OWN_LEFT = fixed.OWN
OWN_ACTED_SLUG = "zzz-entry-the-guard-beside-the-change-is-reversed"
OWN_ACTED = {
    **fixed.OWN,
    "location": f"{fixed.UNRELATED['location']} ({OWN_ACTED_SLUG})",
    story_inspection.CLASSIFICATION: {
        **fixed.OWN_CLASSIFICATION, "slug": OWN_ACTED_SLUG,
        "title": "MARKER-OWN-ACTED-TITLE The guard beside the change is "
                 "reversed"},
}
OWN_LEFT_KEY = story_inspection.own_finding_key(OWN_LEFT)
OWN_ACTED_KEY = story_inspection.own_finding_key(OWN_ACTED)


def slugs(*found: dict) -> list[str]:
    return sorted(one["slug"] for one in found)


def recorded(directory: Path, *, attempt: int = FIRST,
             started: bool = True) -> Path:
    """An attempt's findings record routing `ROUTED` and its decisions
    record, each written by its own writer as a run's verdicts leave them:
    one routed finding acted on, one declined with a reason, one dropped as
    not worth filing and one abandoned; of the checking stage's own, one left
    with a reason and one acted on. Where `started` is false the run started
    neither fix the verdict asked for, so both acted-on findings are named
    among the fixes not started. Answers the decisions record's path, read
    back with nothing left out."""
    directory.mkdir(parents=True, exist_ok=True)
    story_inspection.write_findings(directory, ARTIFACT, attempt, STORY_ID,
                                    ran=True, findings=ROUTED)
    story_inspection.write_accounting(
        directory, ARTIFACT, attempt, STORY_ID,
        routed=ROUTED, acted_on=[ACTED], remainder=LEFT,
        declined=story_inspection.declined_accounting(
            LEFT, {DECLINED["slug"]: DECLINE_REASON,
                   DROPPED["slug"]: DROP_REASON},
            dropped={DROPPED["slug"]: DROP_WORDS},
            abandoned={ABANDONED["slug"]: SPENT}),
        own_left=[{**story_inspection._left_entry(OWN_LEFT_KEY,
                                                  reason=DECLINE_REASON),
                   FINDING_PART: OWN_LEFT}],
        not_started=[] if started else [
            {SLUG_PART: ACTED["slug"]},
            {SLUG_PART: OWN_ACTED_KEY, OWN_MARKER: True,
             FINDING_PART: OWN_ACTED}],
        own_acted_on=[{SLUG_PART: OWN_ACTED_KEY, FINDING_PART: OWN_ACTED}])
    path = directory / story_inspection.accounting_artifact_file(ARTIFACT,
                                                                 attempt)
    assert story_inspection.read_decisions(directory, ARTIFACT,
                                           attempt).left_out == ()
    return path


def rewritten(path: Path, *changes: Callable[[dict], None]) -> dict:
    """The record at `path` changed in place by each of `changes`, answering
    the record as it stood before."""
    before = json.loads(path.read_text(encoding="utf-8"))
    after = json.loads(json.dumps(before))
    for change in changes:
        change(after)
    path.write_text(json.dumps(after, indent=2) + "\n", encoding="utf-8")
    return before


def index_of(record: dict, name: str, key: str) -> int:
    """Where the entry of `name` about `key` stands: the slug itself, or the
    entry carrying it."""
    [index] = [place for place, one in enumerate(record[name])
               if (one.get(SLUG_PART) if isinstance(one, dict) else one) == key]
    return index


def entry_replaced(name: str, key: str):
    """The entry of `name` about `key` replaced by a value the entry's type
    refuses."""
    def change(record: dict) -> None:
        record[name][index_of(record, name, key)] = refused_value(
            {"type": entry_shape(name)["type"]})
    return change


def part_holding(name: str, key: str, part: str):
    """The field `part` of the entry of `name` about `key` given a value its
    type refuses."""
    def change(record: dict) -> None:
        record[name][index_of(record, name, key)][part] = refused_value(
            part_shape(name, part))
    return change


def part_lacking(name: str, key: str, part: str):
    def change(record: dict) -> None:
        del record[name][index_of(record, name, key)][part]
    return change


def own_field_holding(name: str):
    """One of the record's own fields given a value its type refuses."""
    def change(record: dict) -> None:
        record[name] = refused_value(SHAPE["properties"][name])
    return change


def entry_appended(name: str):
    """An entry the list's entry type refuses, put at the end of `name` —
    which holds only it where the writer wrote the list nowhere."""
    def change(record: dict) -> None:
        record.setdefault(name, []).append(
            refused_value({"type": entry_shape(name)["type"]}))
    return change


def read(directory: Path, attempt: int = FIRST) -> story_inspection.RecordReading:
    return story_inspection.read_decisions(directory, ARTIFACT, attempt)


def printed(capsys) -> list[str]:
    return capsys.readouterr().err.splitlines()


# --------------------------------------------------------------------------
# One shape, stated once
# --------------------------------------------------------------------------


def every_field_written(directory: Path) -> dict:
    """A decisions record written by its own writer with every list it writes
    holding an entry, and every field an entry of each list can carry written
    on one entry or another: a left entry with a reason, both drops, an
    abandonment, a file a bound refused, a rejected decision, a restatement
    with a title, the fields of a decline that could not be read, and the
    mark saying which ground a finding was left on when what was decided
    about it could not be read — one of the values the module declares for
    it — under both lists of left entries, beside fixes not started of both
    kinds and a finding of the checking stage's own acted on, each carrying
    its words, and where a verdict that settled the acted-on finding
    stood."""
    directory.mkdir(parents=True, exist_ok=True)

    def everything(key: str) -> dict:
        return story_inspection._left_entry(
            key, reason=DECLINE_REASON, not_worth_filing=DROP_WORDS,
            abandoned_because=SPENT, refused_files=["docs/refused.md"],
            owed=OWED, decision_rejected=True,
            wrong_on_the_evidence="MARKER-ENTRY-WRONG the file says otherwise",
            restatement={"title": "MARKER-ENTRY-RESTATED-TITLE a title",
                         "body": "MARKER-ENTRY-RESTATED-BODY a body"},
            unreadable=(*story_inspection.DROP_FIELDS,
                        story_inspection.RESTATEMENT_FIELD,
                        *story_inspection.ANSWER_FIELDS),
            decision_unread=next(iter(story_inspection.UNREAD_DECISION_GROUNDS)),
            already_fixed="MARKER-ENTRY-ALREADY-FIXED the file no longer says it",
            same_as="zzz-entry-the-other-finding")

    story_inspection.write_accounting(
        directory, ARTIFACT, FIRST, STORY_ID,
        routed=ROUTED, acted_on=[ACTED], remainder=LEFT,
        declined=[everything(DECLINED["slug"])]
        + story_inspection.declined_accounting(LEFT[1:], {}),
        filed=0, dropped=0, reason="MARKER-ENTRY-REASON a label",
        own_left=[{**everything(OWN_LEFT_KEY), FINDING_PART: OWN_LEFT}],
        not_started=[{SLUG_PART: ACTED["slug"], story_inspection.OWED_FIELD: OWED},
                     {SLUG_PART: OWN_ACTED_KEY, OWN_MARKER: True,
                      FINDING_PART: OWN_ACTED,
                      story_inspection.OWED_FIELD: OWED}],
        own_acted_on=[{SLUG_PART: OWN_ACTED_KEY, FINDING_PART: OWN_ACTED}],
        held=[HELD_KEY],
        settled_at=[{SLUG_PART: ACTED["slug"],
                     story_inspection.SETTLED_ENTRY_FIELD: 0,
                     story_inspection.SETTLED_ATTEMPT_FIELD: FIRST + 1}])
    return json.loads((directory / DECISIONS_RECORD).read_text(encoding="utf-8"))


#: The part of a fix the entries above owe, and a finding held for being
#: about another file that a verdict said something of.
OWED = [story_inspection.fix_part("docs/owed.md", story_inspection.PART_REPAIR)]
HELD_KEY = "zzz-entry-held-beside-the-change"

#: The fields the decisions schema declares only so a record written before
#: #704 still reads, and which its writer therefore never writes: a left
#: entry's `refused_files`, read now as repairs owed in those files.
READ_ONLY_FROM_OLDER_RECORDS = {"$.declined[].refused_files",
                                "$.own_left[].refused_files"}


def fields_against(value, shape: dict, where: str = "$") -> tuple[set, set]:
    """Every field `value` holds, and every field `shape` declares, at every
    level the shape declares fields at: each as its path from the record,
    with an entry of a list standing for every entry of it. A field declared
    as an object with no fields of its own — the finding as the checking
    stage wrote it — is the checking stage's to shape and is not walked."""
    written: set = set()
    declared: set = set()
    if isinstance(value, list) and isinstance(shape.get("items"), dict):
        for entry in value:
            inner = fields_against(entry, shape["items"], f"{where}[]")
            written |= inner[0]
            declared |= inner[1]
        return written, declared
    properties = shape.get("properties")
    if not isinstance(value, dict) or not isinstance(properties, dict):
        return written, declared
    declared |= {f"{where}.{name}" for name in properties}
    for name, held in value.items():
        written.add(f"{where}.{name}")
        if isinstance(properties.get(name), dict):
            inner = fields_against(held, properties[name], f"{where}.{name}")
            written |= inner[0]
            declared |= inner[1]
    return written, declared


def test_every_record_its_writer_writes_satisfies_the_schema_and_every_field_it_writes_is_declared(
        tmp_path):
    """A decisions record written by its own writer with every optional list
    and every optional field of an entry written satisfies the decisions
    schema as loaded, and every field it writes, at every level — the
    record's own, an entry's, and a field declared inside an entry's — is one
    the schema declares, under both lists of left entries alike. The premise
    that every optional field was written is the other half of the same
    comparison: every field the schema declares is written somewhere, but the
    ones it declares only so a record written before #704 still reads.

    The control for "no field written that the schema does not declare" is a
    copy with a field the schema does not declare planted at each level,
    which the same walk reports.
    """
    record = every_field_written(tmp_path / "records")
    assert schema_validator.validate(record, SHAPE) == []
    written, declared = fields_against(record, SHAPE)
    assert written - declared == set()
    assert declared - written == READ_ONLY_FROM_OLDER_RECORDS
    assert READ_ONLY_FROM_OLDER_RECORDS <= declared

    planted = json.loads(json.dumps(record))
    coined = "zzz_a_field_no_schema_declares"
    planted[coined] = True
    planted[DECLINED_LIST][0][coined] = True
    planted[OWN_LEFT_LIST][0][coined] = True
    planted[DECLINED_LIST][0]["restatement"][coined] = True
    reported, _ = fields_against(planted, SHAPE)
    assert reported - declared == {
        f"$.{coined}", f"$.{DECLINED_LIST}[].{coined}",
        f"$.{OWN_LEFT_LIST}[].{coined}",
        f"$.{DECLINED_LIST}[].restatement.{coined}"}


def test_a_record_written_before_a_field_existed_reads_exactly_as_written(tmp_path):
    """A decisions record as an earlier writer left it: the lists of routed,
    acted-on and left slugs alone, each left entry carrying only the fields
    the schema requires of it and whether a reason was given. It reads with
    nothing left out, exactly as written, and its left entries are the
    grounds the readers read.

    The control is the same record with one left entry lacking a field the
    schema requires, which the same reading leaves out.
    """
    directory = tmp_path / "records"
    path = recorded(directory)
    record = json.loads(path.read_text(encoding="utf-8"))
    required = entry_shape(DECLINED_LIST)["required"]
    old = {name: record[name] for name in (ROUTED_LIST, ACTED_LIST, LEFT_LIST)}
    old[DECLINED_LIST] = [
        {part: entry[part] for part in (*required, OPTIONAL_PART)}
        for entry in record[DECLINED_LIST]]
    path.write_text(json.dumps(old), encoding="utf-8")

    reading = read(directory)
    assert reading.left_out == ()
    assert reading.record == old
    grounds = story_inspection.declined_grounds(directory, ARTIFACT, FIRST)
    assert [grounds[one[SLUG_PART]] for one in old[DECLINED_LIST]] == \
        old[DECLINED_LIST]

    del old[DECLINED_LIST][0][required[0]]
    path.write_text(json.dumps(old), encoding="utf-8")
    [left] = read(directory).left_out
    assert (left.field, left.position) == (DECLINED_LIST, 1)


# --------------------------------------------------------------------------
# What the reading leaves out moves with the schema as loaded
# --------------------------------------------------------------------------


@contextlib.contextmanager
def decisions_shape_from(monkeypatch, root: Path):
    """The decisions schema loaded, through the validator's own loader, from
    the harness root `root` rather than from the schemas the harness ships;
    every other schema loaded as it always is."""
    real = schema_validator.load_schema

    def loading(name, harness_root=None, kinds_file=None):
        if name == SCHEMA_NAME:
            return real(name, root, kinds_file)
        return real(name, harness_root, kinds_file)

    with monkeypatch.context() as patched:
        patched.setattr(schema_validator, "load_schema", loading)
        yield


def shape_changed_by(change: Callable[[dict], None]) -> dict:
    """A copy of the decisions schema as loaded, changed by `change`."""
    raw = json.loads(json.dumps(SHAPE))
    change(raw)
    return raw


def changed_root(root: Path, change: Callable[[dict], None]) -> Path:
    """A harness root holding the decisions schema as loaded, changed by
    `change`."""
    schemas = schema_validator.schemas_dir(root)
    schemas.mkdir(parents=True)
    (schemas / f"{SCHEMA_NAME}.schema.json").write_text(
        json.dumps(shape_changed_by(change), indent=2) + "\n", encoding="utf-8")
    return root


#: A field a changed schema requires of a left entry, coined here.
ADDED_PART = "zzz_a_field_this_test_adds"

#: The first own field the schema declares as a list of text.
TEXT_LIST = next(name for name, shape in SHAPE["properties"].items()
                 if shape.get("type") == "array"
                 and (shape.get("items") or {}).get("type") == "string")


def adding_a_required_field(raw: dict) -> None:
    items = raw["properties"][DECLINED_LIST]["items"]
    items["properties"][ADDED_PART] = {"type": "string"}
    items["required"].append(ADDED_PART)


def removing_a_declared_field(raw: dict) -> None:
    del raw["properties"][DECLINED_LIST]["items"]["properties"][OPTIONAL_PART]


def retyping_a_list_as_a_number(raw: dict) -> None:
    raw["properties"][TEXT_LIST] = {"type": "integer"}


def retyping_a_count_as_a_list(raw: dict) -> None:
    raw["properties"][COUNT_FIELD] = {"type": "array",
                                      "items": {"type": "integer"}}


def test_what_the_reading_refuses_and_leaves_out_moves_with_the_decisions_schema_as_loaded(
        tmp_path, monkeypatch):
    """The same decisions records read against the shipped schema and
    against a copy of it changed four ways, loaded from a harness root
    holding it.

    A field the changed schema requires of a left entry leaves every left
    entry the writer wrote out, naming it, where the shipped schema leaves
    nothing out. A declared field the changed schema removes no longer leaves
    out an entry holding it mistyped, which the shipped schema leaves out.
    An own list the changed schema retypes as a number is no longer read as
    a list: a record holding a number there reads, which the shipped schema
    refuses as a whole, and one holding the list leaves that field out. And
    an own count the changed schema retypes as a list makes the record as
    written one that cannot be read as a whole, naming the field.

    Each schema keeping what the other leaves out or refuses is the control
    for each absence.
    """
    def readings(root: Path, name: str, *changes: Callable[[dict], None]):
        directory = root / name
        rewritten(recorded(directory), *changes)
        shipped = read(directory)
        with decisions_shape_from(monkeypatch, root):
            changed = read(directory)
        return shipped, changed

    root = changed_root(tmp_path / "added", adding_a_required_field)
    shipped, changed = readings(root, "as-written")
    assert shipped.left_out == ()
    assert [one.field for one in changed.left_out] == [DECLINED_LIST] * len(LEFT)
    assert all(ADDED_PART in one.problem for one in changed.left_out)

    root = changed_root(tmp_path / "removed", removing_a_declared_field)
    shipped, changed = readings(
        root, "mistyped",
        part_holding(DECLINED_LIST, DECLINED["slug"], OPTIONAL_PART))
    assert [(one.field, one.slug) for one in shipped.left_out] == \
        [(DECLINED_LIST, DECLINED["slug"])]
    assert changed.left_out == ()

    root = changed_root(tmp_path / "retyped-list", retyping_a_list_as_a_number)
    retyped = shape_changed_by(retyping_a_list_as_a_number)["properties"][TEXT_LIST]
    number = next(value for value in JSON_VALUES.values()
                  if schema_validator.validate(value, SHAPE["properties"][TEXT_LIST])
                  and not schema_validator.validate(value, retyped))
    shipped, changed = readings(root, "a-number-there",
                                putting(TEXT_LIST, None, None, number))
    assert shipped.unreadable and TEXT_LIST in shipped.problem
    assert not changed.unreadable and changed.left_out == ()
    shipped, changed = readings(root, "a-list-there")
    assert shipped.left_out == ()
    assert [(one.field, one.position) for one in changed.left_out] == \
        [(TEXT_LIST, 0)]

    root = changed_root(tmp_path / "retyped-count", retyping_a_count_as_a_list)
    shipped, changed = readings(root, "as-written")
    assert not shipped.unreadable and shipped.left_out == ()
    assert changed.unreadable and COUNT_FIELD in changed.problem


# --------------------------------------------------------------------------
# Each own field and each entry judged on its own
# --------------------------------------------------------------------------


def test_every_damage_read_off_the_schema_is_left_out_and_named_and_the_record_still_reads(
        tmp_path):
    """A decisions record as its writer writes it, holding an entry in every
    list it writes — the fixes not started among them — damaged, one way at a
    time, every way read off the decisions schema as loaded: each own field
    given each kind of value its type refuses, each entry given each kind of
    value its type refuses, and each field of an entry left out where it is
    required and given each kind of value its type refuses, a left entry's
    lists among them.

    Each time the record still reads, and reads as a record its writer could
    have written. That one field or entry alone is left out, named by the
    slug it carries where that reads — and by its list and position, or by
    the field, otherwise — with a problem naming what failed. Every entry
    beside it in the same list reads as written, but one the left-out entry
    cost. Whole-record refusals are the cost module's, unchanged.

    The control is the record as written, which reads with nothing left out,
    exactly as written: the absence every damage beside it shows the same
    reading reporting.
    """
    directory = tmp_path / "records"
    path = recorded(directory, started=False)
    record = json.loads(path.read_text(encoding="utf-8"))
    control = read(directory)
    assert control.left_out == () and control.record == record

    damages = damages_of(record)
    holding = {name for name, value in record.items()
               if not isinstance(value, list) or value}
    assert {damage.field for damage in damages} == holding, \
        holding - {damage.field for damage in damages}
    for damage in damages:
        rewritten(path, damage.apply)
        damaged = json.loads(path.read_text(encoding="utf-8"))
        reading = read(directory)
        assert not reading.unreadable and reading.record is not None, \
            damage.label
        assert schema_validator.validate(reading.record, SHAPE) == [], \
            damage.label
        [left] = reading.left_out
        assert (left.field, left.position) == (damage.field, damage.position), \
            damage.label
        entry = (damaged[damage.field][damage.position - 1]
                 if damage.position else None)
        carried = entry.get(SLUG_PART) if isinstance(entry, dict) else None
        if isinstance(carried, str) and carried.strip():
            assert left.slug == carried, damage.label
            assert carried in left.named, damage.label
        else:
            assert left.slug == "", damage.label
            assert (str(damage.position) if damage.position
                    else damage.field) in left.named, damage.label
        assert (damage.part or damage.field) in left.problem, damage.label

        cost = set(left.costs) | set(left.own_costs) | set(left.lost)
        beside = [one for place, one in enumerate(record[damage.field])
                  if place != damage.position - 1] if damage.position else []
        for one in beside:
            key = one.get(SLUG_PART) if isinstance(one, dict) else one
            if key not in cost:
                assert one in reading.record[damage.field], (damage.label, key)
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# What an entry left out costs, and how every reader reads what it cost
# --------------------------------------------------------------------------


def readers_say(directory: Path) -> dict:
    """What the harness reads of the first attempt's decisions record, by
    finding: where each finding stands, as the one reading every reader of
    the run's findings takes it from answers it — the filing at completion,
    the completion report, the judgement log, the accounting after a verdict
    and what the verifier is handed (#704) — beside the routed slugs the
    coordinator reads to word its events and the remainder and grounds the
    completion line counts."""
    stands = story_inspection.where_findings_stand(directory, ARTIFACT)

    def standing(*states, own: bool = False) -> set:
        return {slug for slug, stand in stands.items()
                if (stand.kind == story_inspection.OWN) is own
                and stand.state in states}

    return {
        "routed": set(story_inspection.routed_slugs(directory, ARTIFACT, FIRST)),
        "acted on": standing(story_inspection.REPAIRED),
        "own acted on": standing(story_inspection.REPAIRED, own=True),
        "dropped": standing(story_inspection.DROPPED),
        "abandoned": {slug for slug, stand in stands.items()
                      if stand.state == story_inspection.LEFT
                      and isinstance(stand.entry, dict)
                      and stand.entry.get("abandoned")},
        "never started": (standing(story_inspection.ASKED)
                          | standing(story_inspection.ASKED, own=True)),
        "left": {one["slug"] for one in story_inspection.remainder_findings(
            directory, ARTIFACT, FIRST)},
        "grounds": story_inspection.declined_grounds(directory, ARTIFACT, FIRST),
        "own left": {one[SLUG_PART]: one for one in
                     conftest.own_left_findings(directory, ARTIFACT)},
    }


def apart_from(said: dict, keys: set) -> dict:
    """What the readers say of every finding but `keys`."""
    return {reader: ({key: value for key, value in answer.items()
                      if key not in keys} if isinstance(answer, dict)
                     else {key for key in answer if key not in keys})
            for reader, answer in said.items()}


#: Each entry left out of the record `recorded` writes with its fixes not
#: started, and what the criteria say it costs, worked out by hand for that
#: record: the routed findings, the checking stage's own findings whose
#: words read, and those whose words do not.
COSTS = {
    "a left entry damaged in a field beside its slug": (
        part_holding(DECLINED_LIST, DROPPED["slug"], OPTIONAL_PART),
        (DROPPED["slug"],), (), ()),
    "a left entry whose slug is what failed": (
        part_lacking(DECLINED_LIST, DROPPED["slug"], SLUG_PART),
        (DROPPED["slug"],), (), ()),
    "a left entry that is not an object": (
        entry_replaced(DECLINED_LIST, ABANDONED["slug"]),
        (ABANDONED["slug"],), (), ()),
    "an acted-on slug that is not text": (
        entry_replaced(ACTED_LIST, ACTED["slug"]), (ACTED["slug"],), (), ()),
    "a left slug that is not text": (
        entry_replaced(LEFT_LIST, DECLINED["slug"]), (), (), ()),
    "a left slug that is not text, of a dropped finding": (
        entry_replaced(LEFT_LIST, DROPPED["slug"]), (), (), ()),
    "a left slug that is not text, of an abandoned finding": (
        entry_replaced(LEFT_LIST, ABANDONED["slug"]), (), (), ()),
    "a routed slug whose finding the other lists place": (
        entry_replaced(ROUTED_LIST, DECLINED["slug"]), (), (), ()),
    "a fix not started damaged in a field beside its slug": (
        part_holding(NOT_STARTED, ACTED["slug"], OWN_MARKER),
        (ACTED["slug"],), (), ()),
    "a fix not started whose slug is what failed": (
        part_lacking(NOT_STARTED, ACTED["slug"], SLUG_PART),
        (ACTED["slug"],), (OWN_ACTED_KEY,), ()),
    "a fix not started of the checking stage's own": (
        part_holding(NOT_STARTED, OWN_ACTED_KEY, OWN_MARKER),
        (), (OWN_ACTED_KEY,), ()),
    "a left entry of its own damaged in a field beside its key": (
        part_holding(OWN_LEFT_LIST, OWN_LEFT_KEY, OPTIONAL_PART),
        (), (OWN_LEFT_KEY,), ()),
    "a left entry of its own whose key is what failed": (
        part_lacking(OWN_LEFT_LIST, OWN_LEFT_KEY, SLUG_PART),
        (), (OWN_LEFT_KEY,), ()),
    "a left entry of its own whose words do not read": (
        part_holding(OWN_LEFT_LIST, OWN_LEFT_KEY, FINDING_PART),
        (), (), (OWN_LEFT_KEY,)),
    "an acted-on finding of its own whose words read only in its fix not started": (
        part_holding(OWN_ACTED_ON, OWN_ACTED_KEY, FINDING_PART),
        (), (OWN_ACTED_KEY,), ()),
    **{f"an entry of the derived list {name}": (entry_appended(name), (), (), ())
       for name in DERIVED_LISTS},
    **{f"the record's own {name}": (own_field_holding(name), (), (), ())
       for name in OWN_SCALARS},
}


@pytest.mark.parametrize("case", list(COSTS))
def test_an_entry_left_out_costs_the_findings_it_could_have_been_about_and_every_reader_reads_them_as_left(
        tmp_path, case):
    """The record `recorded` writes, its fixes not started recorded, with
    one entry or own field damaged.

    The entry left out costs exactly what the criteria say: an entry naming
    its finding that finding alone; one naming none the findings its list
    leaves unsettled — for a fix not started, every finding the record
    records as acted on, of both kinds; a finding of the checking stage's own
    by its key, or the key its words derive where its key failed, and lost
    where its words read nowhere; and nothing for a routed slug the other
    lists place, a left slug whose finding's left entry still reads, an entry
    of a derived list, or one of the record's own counts and labels. A
    finding whose left slug was damaged and whose left entry reads is read as
    the record whole reads it — declined with its reason, dropped, or
    abandoned, as that entry says.

    Every reader then reads each finding the entry cost as left — on the
    ground saying what the verifications decided about it could not be read,
    with its words where it is of the checking stage's own — and never as
    acted on, dropped, abandoned or a fix not started; a finding lost with
    its entry is read as nothing at all. Every finding the entry did not
    cost is read by every reader exactly as it is read off the record whole.

    The controls are the record whole and the same record with its fixes
    started, whose same readers are shown placing findings as acted on,
    dropped, abandoned and named for a fix not started — routed and of the
    checking stage's own alike — so each reader the damaged record's costed
    findings are shown absent from is one that reports what it holds.
    """
    change, routed, own, lost = COSTS[case]
    whole_dir = tmp_path / "whole"
    recorded(whole_dir, started=False)
    whole = readers_say(whole_dir)
    assert DROPPED["slug"] in whole["dropped"]
    assert ABANDONED["slug"] in whole["abandoned"]
    assert {ACTED["slug"], OWN_ACTED_KEY} <= whole["never started"]
    assert OWN_LEFT_KEY in whole["own left"]
    started = readers_say(recorded(tmp_path / "started").parent)
    assert ACTED["slug"] in started["acted on"]
    assert OWN_ACTED_KEY in started["own acted on"]

    directory = tmp_path / "damaged"
    rewritten(recorded(directory, started=False), change)
    [left] = read(directory).left_out
    assert (left.costs, left.own_costs, left.lost) == (routed, own, lost)
    if left.field == OWN_LEFT_LIST and not left.slug:
        assert left.derived_key == OWN_LEFT_KEY

    said = readers_say(directory)
    cost = set(routed) | set(own) | set(lost)
    assert apart_from(said, cost) == apart_from(whole, cost)
    for key in routed:
        assert key in said["left"] and key in said["routed"], key
        assert said["grounds"][key]["reason"] == DAMAGED_GROUND, key
        assert not said["grounds"][key]["dropped"], key
        assert not said["grounds"][key]["abandoned"], key
        for reader in ("acted on", "dropped", "abandoned", "never started"):
            assert key not in said[reader], (key, reader)
    for key in own:
        assert said["own left"][key]["reason"] == DAMAGED_GROUND, key
        assert isinstance(said["own left"][key][FINDING_PART], dict), key
        assert key not in said["own acted on"], key
        assert key not in said["never started"], key
    for key in lost:
        assert key not in said["own left"] and key not in said["own acted on"]
    for key in cost:
        assert whole["grounds"].get(key, {}).get("reason") != DAMAGED_GROUND
        assert whole["own left"].get(key, {}).get("reason") != DAMAGED_GROUND


#: The reader the record whole names each left finding in beyond the left
#: findings and their grounds: the dropped and the abandoned findings each
#: in theirs, and the one declined with a reason in neither.
PLACED_BY = {DROPPED["slug"]: "dropped", ABANDONED["slug"]: "abandoned"}


@pytest.mark.parametrize("finding", LEFT, ids=lambda one: one["slug"])
def test_a_left_finding_whose_routed_and_left_slugs_were_damaged_is_read_by_its_left_entry_and_costs_nothing(
        tmp_path, finding):
    """The record `recorded` writes, with one left finding's slug damaged
    both in the routed list and in the list of left findings, its left entry
    reading as written.

    The reading leaves out exactly those two entries, each costing no
    finding, and every reader reads the damaged record exactly as it reads
    the record whole: the finding is left, with the reason, the drop or the
    abandonment its left entry records — neither placed nowhere and filed for
    by nothing, nor filed as though the verifications decided nothing about
    it.

    The control for the comparison is the record whole's own readers, shown
    placing the finding among the routed and the left findings with a ground,
    and among the dropped or the abandoned for those two, so the damaged
    record is held to readers that say something of it. The control for
    "each costs no finding" is the same record with the finding's left entry
    damaged beside its slug as well, where the same reading reports that
    entry costing the finding.
    """
    slug = finding["slug"]
    whole_dir = tmp_path / "whole"
    whole_record = json.loads(recorded(whole_dir).read_text(encoding="utf-8"))
    whole = readers_say(whole_dir)
    assert slug in whole["routed"] and slug in whole["left"]
    assert slug in whole["grounds"]
    if slug in PLACED_BY:
        assert slug in whole[PLACED_BY[slug]]

    both_slugs = (entry_replaced(ROUTED_LIST, slug),
                  entry_replaced(LEFT_LIST, slug))
    expected = sorted((name, index_of(whole_record, name, slug) + 1)
                      for name in (ROUTED_LIST, LEFT_LIST))

    directory = tmp_path / "damaged"
    rewritten(recorded(directory), *both_slugs)
    left_out = read(directory).left_out
    assert sorted((one.field, one.position) for one in left_out) == expected
    for one in left_out:
        assert (one.costs, one.own_costs, one.lost) == ((), (), ()), one.field
    assert readers_say(directory) == whole

    control = tmp_path / "left-entry-damaged-too"
    rewritten(recorded(control), *both_slugs,
              part_holding(DECLINED_LIST, slug, OPTIONAL_PART))
    assert {one.field: one.costs for one in read(control).left_out} == {
        ROUTED_LIST: (), LEFT_LIST: (), DECLINED_LIST: (slug,)}


# --------------------------------------------------------------------------
# What such a finding counts as at completion
# --------------------------------------------------------------------------


def account_of(run_dir: Path):
    account = story_inspection.account_for_the_report(run_dir, costs.STAGES)
    assert account.problem == ""
    return account


def judged(run_dir: Path) -> dict:
    return {one["slug"]: one for one in story_inspection.judgement_records(
        story_inspection._assemble(run_dir, ARTIFACT), {})}


def closings(target: Path) -> dict:
    """The last paragraph of each brief the target's queue holds, by slug —
    where a brief says what was made of its finding."""
    return {slug: costs.closing(brief["body"])
            for slug, brief in costs.briefs_in(target).items()}


#: The entries the completion cases damage, one about each routed finding a
#: verdict decided, so each is filed only because its decision cannot be
#: read: the acted-on slug, and a field beside the slug of each left entry.
EVERY_DECISION_DAMAGED = (
    entry_replaced(ACTED_LIST, ACTED["slug"]),
    *(part_holding(DECLINED_LIST, one["slug"], OPTIONAL_PART) for one in LEFT),
)


def test_at_completion_each_finding_whose_decision_cannot_be_read_is_filed_reported_and_kept_on_that_ground(
        tmp_path, capsys):
    """The record `recorded` writes — one routed finding repaired, one
    declined with a reason, one dropped and one abandoned — with the entry
    holding each of those decisions damaged.

    The filing at completion files all four, each brief closing with the
    ground saying what the verifications decided about it could not be read.
    The completion report names each among the findings sent to the backlog
    with that ground, and none among those repaired, discarded or abandoned.
    The judgement log keeps each as left to be filed, in those words.

    The control is the record whole: its filing files the declined and the
    abandoned findings alone, closing with what was recorded of them, and its
    report names the repaired, discarded and abandoned findings so.
    """
    whole = tmp_path / "whole"
    recorded(whole)
    whole_place = costs.completion_place(tmp_path, "whole-filing")
    costs.file_at_completion(whole, whole_place)
    filed_whole = closings(whole_place.target)
    assert set(filed_whole) >= set(slugs(DECLINED, ABANDONED))
    assert not set(filed_whole) & set(slugs(ACTED, DROPPED))
    assert DECLINE_REASON in filed_whole[DECLINED["slug"]]
    account = account_of(whole)
    assert ACTED["slug"] in {one.slug for one in account.repaired}
    assert DROPPED["slug"] in {one.slug for one in account.discarded}
    assert ABANDONED["slug"] in {one.slug for one in account.abandoned}

    damaged = tmp_path / "damaged"
    rewritten(recorded(damaged), *EVERY_DECISION_DAMAGED)
    place = costs.completion_place(tmp_path, "damaged-filing")
    costs.file_at_completion(damaged, place)
    filed = closings(place.target)
    account = account_of(damaged)
    backlog = {one.slug: one.ground for one in account.to_the_backlog}
    records = judged(damaged)
    for one in ROUTED:
        slug = one["slug"]
        assert DAMAGED_GROUND in filed[slug], slug
        assert backlog[slug] == DAMAGED_GROUND, slug
        for clause in (account.repaired, account.discarded, account.abandoned):
            assert slug not in {found.slug for found in clause}, slug
        assert records[slug][JUDGEMENT] == LEFT_TO_BE_FILED, slug
        assert records[slug][JUDGEMENT_WORDS] == DAMAGED_GROUND, slug
    capsys.readouterr()


def test_a_finding_of_the_checking_stages_own_whose_entry_was_left_out_is_filed_from_its_words_or_lost_and_said(
        tmp_path, capsys):
    """The checking stage's own findings in the record `recorded` writes —
    one the run left, one a verdict acted on — with their entries damaged.

    Where the acted-on one's entry lost its key and the left one's is damaged
    beside its key, both are filed from their words, each brief closing with
    the ground saying what the verifications decided about it could not be
    read, the first under the key its words derive. Where the acted-on one
    is named for a fix not started and that entry lost its key, it is filed
    from its words so too. Where the left one's words do not read, it is not
    filed, and the filing's line names it, by its key, as lost with its
    entry.

    The controls are the records whole: the acted-on finding is not filed,
    and the left one is filed closing with the verdict's reason — or, with
    its fix not started, closing with that ground — and the filing says
    nothing naming the decisions record.
    """
    def filed_from(directory: Path, name: str) -> tuple[dict, list[str]]:
        place = costs.completion_place(tmp_path, name)
        capsys.readouterr()
        costs.file_at_completion(directory, place)
        return closings(place.target), costs.lines_naming(
            printed(capsys) + every_path.events_log(directory), DECISIONS_RECORD)

    whole = tmp_path / "whole"
    recorded(whole)
    filed, said = filed_from(whole, "whole-filing")
    assert OWN_ACTED_SLUG not in filed
    assert DECLINE_REASON in filed[OWN_LEFT_KEY]
    assert said == []

    words_read = tmp_path / "words-read"
    rewritten(recorded(words_read),
              part_lacking(OWN_ACTED_ON, OWN_ACTED_KEY, SLUG_PART),
              part_holding(OWN_LEFT_LIST, OWN_LEFT_KEY, OPTIONAL_PART))
    filed, _ = filed_from(words_read, "words-read-filing")
    for key in (OWN_ACTED_KEY, OWN_LEFT_KEY):
        assert DAMAGED_GROUND in filed[key], key

    unstarted_whole = tmp_path / "unstarted-whole"
    recorded(unstarted_whole, started=False)
    filed, _ = filed_from(unstarted_whole, "unstarted-whole-filing")
    assert NOT_STARTED_GROUND in filed[OWN_ACTED_KEY]
    unstarted = tmp_path / "unstarted"
    rewritten(recorded(unstarted, started=False),
              part_lacking(NOT_STARTED, ACTED["slug"], SLUG_PART))
    filed, _ = filed_from(unstarted, "unstarted-filing")
    assert DAMAGED_GROUND in filed[OWN_ACTED_KEY]
    assert DAMAGED_GROUND in filed[ACTED["slug"]]

    lost = tmp_path / "lost"
    rewritten(recorded(lost),
              part_holding(OWN_LEFT_LIST, OWN_LEFT_KEY, FINDING_PART))
    [left] = read(lost).left_out
    filed, said = filed_from(lost, "lost-filing")
    assert OWN_LEFT_KEY not in filed
    assert len(said) == 2
    for line in said:
        told = damaged_finding.told_from(line, DECISIONS_RECORD)
        assert f"{left.said}, which cost {OWN_LEFT_KEY}, which {COST_LOST}" \
            in told


# --------------------------------------------------------------------------
# The one line, and what it says each entry cost
# --------------------------------------------------------------------------


def recorded_twice(tmp_path: Path, name: str) -> Path:
    """A retried entry: two attempts' records, each as `recorded` writes
    them. The second attempt's inspection found every finding again, so its
    record holds the latest word on each."""
    run_dir = tmp_path / name
    recorded(run_dir, attempt=FIRST)
    recorded(run_dir, attempt=FIRST + 1)
    return run_dir


def with_text_lost(tmp_path: Path, name: str) -> Path:
    """The record `recorded` writes, with the findings record's entry for the
    acted-on finding damaged, so that finding's text is not at hand."""
    run_dir = tmp_path / name
    recorded(run_dir)
    damaged_finding.damage_in_place(run_dir / FINDINGS_RECORD,
                                    damaged_finding.ROUTED_LIST, ACTED["slug"])
    return run_dir


def repaired_by_the_later_entry(tmp_path: Path, name: str) -> Path:
    """A resumed run whose earlier entry's records are `recorded`'s, and
    whose current entry routed the declined finding again and corrected it,
    the run having started that fix."""
    run_dir = fixed.accounting_dir(tmp_path, name, DECLINED)
    correcting = verdict(correct=[correction_of(DECLINED)])
    fixed.account(run_dir, correcting)
    costs.started(run_dir, correcting)
    recorded(story_coordinator.entry_dir(run_dir, 1))
    return run_dir


def left_by_both_entries(tmp_path: Path, name: str) -> Path:
    """The same resumed run with its current entry declining the declined
    finding again, so the filing files it from the current entry's
    record."""
    run_dir = fixed.accounting_dir(tmp_path, name, DECLINED)
    fixed.account(run_dir, verdict(decline=[declining(
        DECLINED["slug"], reason=DECLINE_REASON)]))
    recorded(story_coordinator.entry_dir(run_dir, 1))
    return run_dir


def dropped_by_the_earlier_entry(tmp_path: Path, name: str,
                                 slug: str = DECLINED["slug"]) -> Path:
    """A resumed run whose current entry's records are `recorded`'s, and
    whose earlier entry routed the declined finding and dropped it as not
    worth filing, under its own slug or the one given."""
    run_dir = tmp_path / name
    recorded(run_dir)
    earlier = story_coordinator.entry_dir(run_dir, 1)
    earlier.mkdir(parents=True)
    story_inspection.write_findings(earlier, ARTIFACT, FIRST, STORY_ID,
                                    ran=True,
                                    findings=[{**DECLINED, "slug": slug}])
    fixed.account(earlier, verdict(decline=[declining(
        slug, reason=DROP_REASON, small=DROP_WORDS)]))
    return run_dir


#: A finding a verdict named only to leave, with a classification a brief is
#: filed from, under a slug nothing else in these records holds.
NAMED_ONLY_SLUG = "zzz-entry-named-only-to-be-left"
NAMED_ONLY = {
    SLUG_PART: NAMED_ONLY_SLUG, "reason": DECLINE_REASON,
    story_inspection.RAISED_FIELD:
        "MARKER-ENTRY-NAMED-ONLY nothing checks the helper's empty case",
    story_inspection.RAISED_PATHS: [inspected.CHANGED_TEST],
    story_inspection.CLASSIFICATION: {
        part: value for part, value in fixed.OWN_CLASSIFICATION.items()
        if part != SLUG_PART},
}


def named_only_on_the_first_attempt(tmp_path: Path, name: str) -> Path:
    """A retried entry whose first attempt's verdict named a finding only to
    leave it, its second attempt's records as `recorded` writes them."""
    run_dir = fixed.accounting_dir(tmp_path, name, DECLINED)
    fixed.account(run_dir, verdict(decline=[NAMED_ONLY]))
    recorded(run_dir, attempt=FIRST + 1)
    return run_dir


def at_the_root(name: str) -> Callable[[Path], Path]:
    return lambda run_dir: run_dir / name


def in_the_earlier_entry(name: str) -> Callable[[Path], Path]:
    return lambda run_dir: story_coordinator.entry_dir(run_dir, 1) / name


#: How the readable run directory is checked: the finding filed, closing
#: with the ground the reading recorded or the one named here, or not filed.
NOT_FILED = None


class Situation(NamedTuple):
    """One run directory the filing at completion meets a damaged decisions
    entry in: how it is built, readable; where the record damaged is, from
    the run directory; what is done to it; the finding the entry cost, or ""
    for one costing none; what the line must say of it; of that finding, the
    ground its brief closes with, or `NOT_FILED`; and the attempt the record
    damaged is for."""

    build: Callable[[Path, str], Path]
    locate: Callable[[Path], Path]
    change: Callable[[dict], None]
    key: str
    cost: str
    closes_with: str | None
    attempt: int = FIRST


SITUATIONS = {
    "a finding the filing files": Situation(
        lambda tmp_path, name: recorded(tmp_path / name).parent,
        at_the_root(DECISIONS_RECORD),
        entry_replaced(ACTED_LIST, ACTED["slug"]), ACTED["slug"],
        COST_FILED_UNDECIDED, DAMAGED_GROUND),
    "an entry that costs no finding": Situation(
        lambda tmp_path, name: recorded(tmp_path / name).parent,
        at_the_root(DECISIONS_RECORD), own_field_holding(COUNT_FIELD), "",
        COST_NO_FINDING, NOT_FILED),
    "a finding of its own whose words do not read": Situation(
        lambda tmp_path, name: recorded(tmp_path / name).parent,
        at_the_root(DECISIONS_RECORD),
        part_holding(OWN_LEFT_LIST, OWN_LEFT_KEY, FINDING_PART), OWN_LEFT_KEY,
        COST_LOST, NOT_FILED),
    "a finding whose text is not at hand": Situation(
        with_text_lost, at_the_root(DECISIONS_RECORD),
        entry_replaced(ACTED_LIST, ACTED["slug"]), ACTED["slug"],
        COST_UNFILED, NOT_FILED),
    # Since #704 the filing reads every attempt, so an earlier attempt's
    # damaged entry about a finding a later attempt found again costs it
    # nothing: the later record holds the word it is filed on.
    "a finding a later attempt's record decides": Situation(
        recorded_twice,
        at_the_root(story_inspection.accounting_artifact_file(ARTIFACT, FIRST)),
        part_holding(DECLINED_LIST, DECLINED["slug"], OPTIONAL_PART),
        DECLINED["slug"], COST_FILED_ELSEWHERE, DECLINE_REASON, FIRST),
    # Since story-309 a finding a verdict named only to be left is filed
    # whichever attempt named it, so of the same attempt its entry costs the
    # finding what an entry of the last attempt's does.
    "a finding named only to be left on an attempt before the last": Situation(
        named_only_on_the_first_attempt,
        at_the_root(story_inspection.accounting_artifact_file(ARTIFACT, FIRST)),
        part_holding(OWN_LEFT_LIST, NAMED_ONLY_SLUG, OPTIONAL_PART),
        NAMED_ONLY_SLUG, COST_FILED_UNDECIDED, DAMAGED_GROUND, FIRST),
    "a finding a later entry repaired": Situation(
        repaired_by_the_later_entry, in_the_earlier_entry(DECISIONS_RECORD),
        part_holding(DECLINED_LIST, DECLINED["slug"], OPTIONAL_PART),
        DECLINED["slug"], COST_NOTHING, NOT_FILED),
    "a finding filed from another entry's record": Situation(
        left_by_both_entries, in_the_earlier_entry(DECISIONS_RECORD),
        part_holding(DECLINED_LIST, DECLINED["slug"], OPTIONAL_PART),
        DECLINED["slug"], COST_FILED_ELSEWHERE, DECLINE_REASON),
    # Since #704 a drop stands only until a later verdict says something else
    # of the finding, so a later decline by name, its entry damaged, is the
    # latest word and one that cannot be read: the earlier drop no longer
    # covers it, and it is filed as though nothing were decided.
    "a finding an earlier record dropped and a later one declined": Situation(
        dropped_by_the_earlier_entry, at_the_root(DECISIONS_RECORD),
        part_holding(DECLINED_LIST, DECLINED["slug"], OPTIONAL_PART),
        DECLINED["slug"], COST_FILED_UNDECIDED, DAMAGED_GROUND),
    "a finding of its own an earlier record dropped and a later one declined":
        Situation(
            lambda tmp_path, name: dropped_by_the_earlier_entry(
                tmp_path, name, OWN_LEFT_KEY),
            at_the_root(DECISIONS_RECORD),
            part_holding(OWN_LEFT_LIST, OWN_LEFT_KEY, OPTIONAL_PART),
            OWN_LEFT_KEY, COST_FILED_UNDECIDED, DAMAGED_GROUND),
}


#: What the filing at completion files from each situation's directory
#: whole: of each finding named, the ground its brief closes with, or
#: `NOT_FILED`. Each names a finding the whole directory files, so a filing
#: that could not run at all fails there; where the situation's finding is
#: one the whole directory files, it is that finding, and where an entry
#: costs no finding, the finding beside it the record leaves with a reason.
FILED_WHOLE = {
    "a finding the filing files": {
        ACTED["slug"]: NOT_FILED, DECLINED["slug"]: DECLINE_REASON},
    "an entry that costs no finding": {DECLINED["slug"]: DECLINE_REASON},
    "a finding of its own whose words do not read": {
        OWN_LEFT_KEY: DECLINE_REASON},
    "a finding whose text is not at hand": {
        ACTED["slug"]: NOT_FILED, DECLINED["slug"]: DECLINE_REASON},
    "a finding a later attempt's record decides": {
        DECLINED["slug"]: DECLINE_REASON},
    "a finding named only to be left on an attempt before the last": {
        NAMED_ONLY_SLUG: DECLINE_REASON},
    "a finding a later entry repaired": {
        DECLINED["slug"]: NOT_FILED, OWN_LEFT_KEY: DECLINE_REASON},
    "a finding filed from another entry's record": {
        DECLINED["slug"]: DECLINE_REASON},
    "a finding an earlier record dropped and a later one declined": {
        DECLINED["slug"]: DECLINE_REASON},
    "a finding of its own an earlier record dropped and a later one declined": {
        OWN_LEFT_KEY: DECLINE_REASON, DECLINED["slug"]: DECLINE_REASON},
}

#: The situations whose finding one slug names for both readers: the words
#: its brief is filed in are the inspection's, never the checking stage's.
IN_THE_INSPECTIONS_WORDS = {
    "a finding of its own an earlier record dropped and a later one declined":
        DECLINED["body"],
}


@pytest.mark.parametrize("situation", list(SITUATIONS))
def test_the_filing_names_once_each_damaged_decisions_entry_with_what_it_cost(
        tmp_path, capsys, situation):
    """A run directory built for each situation the filing at completion
    meets a damaged decisions entry in, beside the same directory whole.

    The filing says once on stderr and once in events.log, in the one line it
    writes about what it could not read, the decisions record — the earlier
    entry's by its path from the run directory — and the entry left out with
    what failed, and what that entry cost: the finding it cost filed as
    though the verifications decided nothing about it, a later decline among
    them where an earlier record dropped it; nothing, where a later entry
    repaired the finding; filed from another entry's or another attempt's
    record; one that could not be filed, its text not at hand; a
    finding of the checking stage's own lost with its entry; or no finding at
    all. The finding is filed, closing with what the situation says, or not
    filed, as the cost says.

    One slug is one finding of the run whichever reader raised the copy an
    entry is about — one an inspection routed, or one the checking stage
    raised itself under the slug an earlier entry's inspection routed — so a
    later decline by name of a finding an earlier record dropped has it
    filed once, in the inspection's words, closing with that decline's
    reason, or with the damaged-decision ground where that decline's entry is
    the damaged one (#704).

    The control is the whole directory, which the filing says nothing naming
    the decisions record of, and from which it files each finding as
    `FILED_WHOLE` says — so the absence of a line is the absence of damage
    and not of a filing that could not run.
    """
    case = SITUATIONS[situation]

    whole = case.build(tmp_path, "whole")
    record = case.locate(whole).relative_to(whole).as_posix()
    capsys.readouterr()
    whole_place = costs.completion_place(tmp_path, "whole-filing")
    costs.file_at_completion(whole, whole_place)
    assert costs.lines_naming(printed(capsys) + every_path.events_log(whole),
                              record) == []
    filed_whole = closings(whole_place.target)
    expected = FILED_WHOLE[situation]
    assert any(ground is not NOT_FILED for ground in expected.values())
    for key, ground in expected.items():
        if ground is NOT_FILED:
            assert key not in filed_whole, (key, filed_whole)
        else:
            assert ground in filed_whole[key], (key, filed_whole)
    if situation in IN_THE_INSPECTIONS_WORDS:
        body = costs.briefs_in(whole_place.target)[case.key]["body"]
        assert body.startswith(IN_THE_INSPECTIONS_WORDS[situation]), body

    damaged = case.build(tmp_path, "damaged")
    path = case.locate(damaged)
    rewritten(path, case.change)
    [left] = read(path.parent, case.attempt).left_out
    place = costs.completion_place(tmp_path, "damaged-filing")
    capsys.readouterr()
    costs.file_at_completion(damaged, place)
    for lines in (printed(capsys), every_path.events_log(damaged)):
        [line] = costs.lines_naming(lines, record, left.said)
        told = damaged_finding.told_from(line, record).split(left.said, 1)[1]
        if case.key:
            assert told.startswith(f", which cost {case.key}, which {case.cost}"), told
        else:
            assert told.startswith(f", which {case.cost}"), told

    filed = closings(place.target)
    if case.key and case.closes_with is NOT_FILED:
        assert case.key not in filed
    elif case.key:
        assert case.closes_with in filed[case.key]
    if case.cost == COST_UNFILED:
        account = account_of(damaged)
        assert {one.slug: one.ground for one in account.unfiled} == \
            {case.key: DAMAGED_GROUND}
        assert judged(damaged)[case.key][JUDGEMENT_WORDS] == DAMAGED_GROUND


#: The completion line's clause counting the routed findings whose recorded
#: decision could not be read, read back as written: a check of what a text
#: states.
DAMAGED_COUNT_LEAD = " routed findings whose recorded decision could not be read"


def completion_counts(run_dir: Path) -> tuple[int, list[int]]:
    """What the completion line in the run directory's events.log says the
    verdict left, and what it counts apart as routed findings whose recorded
    decision could not be read — a list, empty where it counts none."""
    [line] = [one for one in every_path.events_log(run_dir)
              if every_path.COMPLETION.search(one)]
    left = int(every_path.COMPLETION.search(line)[2])
    apart = [int(clause.split(DAMAGED_COUNT_LEAD, 1)[0].rsplit(" ", 1)[-1])
             for clause in line.split(";") if DAMAGED_COUNT_LEAD in clause]
    return left, apart


@pytest.mark.parametrize("findings_record", ["readable", "unreadable"])
def test_the_completion_line_counts_the_final_attempts_findings_whose_decision_cannot_be_read_apart(
        tmp_path, capsys, findings_record):
    """The record `recorded` writes, with the acted-on finding's entry and the
    declined finding's left entry damaged, and its findings record readable or
    not.

    The completion line counts those two apart, in a clause of its own, and
    does not count them among the findings the verdict left: it counts the
    other two the verdict left.

    The control is the record whole, whose line counts the three left
    findings as the verdict's and nothing apart.
    """
    def counted(name: str, *changes) -> tuple[int, list[int]]:
        run_dir = tmp_path / name
        rewritten(recorded(run_dir), *changes)
        if findings_record == "unreadable":
            (run_dir / FINDINGS_RECORD).write_text("{ cut off", encoding="utf-8")
        costs.file_at_completion(run_dir, costs.completion_place(
            tmp_path, f"{name}-filing"))
        return completion_counts(run_dir)

    assert counted("whole") == (len(LEFT), [])
    assert counted("damaged", entry_replaced(ACTED_LIST, ACTED["slug"]),
                   part_holding(DECLINED_LIST, DECLINED["slug"],
                                OPTIONAL_PART)) == (len(LEFT) - 1, [2])
    capsys.readouterr()


# --------------------------------------------------------------------------
# Written over, not set aside
# --------------------------------------------------------------------------


FOUND, OTHER_FOUND = fixed.FOUND, fixed.OTHER_FOUND
SLUG, OTHER_SLUG = fixed.SLUG, fixed.OTHER_SLUG
SPLITTING = costs.SPLITTING
MOVING = costs.MOVING


def split_and_started(run_dir: Path) -> None:
    fixed.account(run_dir, SPLITTING)
    costs.started(run_dir, SPLITTING)


class Amendment(NamedTuple):
    """One of the three that write over a decisions record outside the first
    split: what puts the record where it is amended, the call that writes over
    it, the same writer making a call that changes nothing, and what the
    record then says of the finding the call moves."""

    prepare: Callable[[Path], None]
    write: Callable[[Path], None]
    idle: Callable[[Path], None]
    moved: Callable[[dict], bool]


AMENDMENTS = {
    "a later verdict's accounting": Amendment(
        split_and_started,
        lambda run_dir: fixed.account(run_dir, MOVING),
        lambda run_dir: fixed.account(run_dir, PASS),
        lambda record: SLUG in record[LEFT_LIST]),
    "the record of started fixes": Amendment(
        lambda run_dir: fixed.account(run_dir, SPLITTING),
        lambda run_dir: costs.started(run_dir, SPLITTING),
        lambda run_dir: story_inspection.record_started_fixes(
            run_dir, artifact=ARTIFACT, attempt=FIRST,
            findings=[correction_of(OTHER_FOUND)]),
        lambda record: not record.get(NOT_STARTED)),
    "the record of undone repairs": Amendment(
        split_and_started,
        lambda run_dir: story_inspection.record_undone_repairs(
            run_dir, artifact=ARTIFACT, attempt=FIRST, undone={SLUG: GROUND}),
        lambda run_dir: story_inspection.record_undone_repairs(
            run_dir, artifact=ARTIFACT, attempt=FIRST,
            undone={OTHER_SLUG: GROUND}),
        lambda record: SLUG in record[LEFT_LIST]),
}


def damaged_split(tmp_path: Path, name: str, amendment: Amendment):
    """A run directory prepared for `amendment`, its decisions record then
    holding a left entry that is not an object and every own count holding a
    value its type refuses — text among them. Answers the directory, the
    record's bytes and its reading."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    amendment.prepare(run_dir)
    counts = [name for name in OWN_SCALARS
              if SHAPE["properties"][name].get("type") == "integer"]
    assert counts
    rewritten(run_dir / DECISIONS_RECORD,
              entry_replaced(DECLINED_LIST, OTHER_SLUG),
              *(own_field_holding(count) for count in counts))
    reading = read(run_dir)
    assert len(reading.left_out) == 1 + len(counts)
    return run_dir, (run_dir / DECISIONS_RECORD).read_bytes(), reading


@pytest.mark.parametrize("which", list(AMENDMENTS))
def test_each_amendment_writes_over_a_record_holding_damaged_entries_says_so_once_and_sets_nothing_aside(
        tmp_path, monkeypatch, capsys, which):
    """The run directory each of a later verdict's accounting, the record of
    started fixes and the record of undone repairs amends, its decisions
    record holding a left entry that is not an object and every count holding
    a value of another kind.

    The call amends the record as it amends one that leaves nothing out,
    raising nothing, and prints exactly one line, on stderr, which
    events.log holds once too: the record, each entry left out with what
    failed, and the finding it now records as left because what the
    verifications decided about it could not be read. The record then reads
    with nothing left out, the costed finding left on that ground. Nothing is
    set aside. A call of the same writer changing nothing writes nothing and
    says nothing. And the same call whose write fails leaves the record byte
    for byte as it was and says nothing of writing over it, its failure said
    as a failed write is.

    The controls: a later verdict over a record that cannot be read as a
    whole, which the same search finds kept aside; the writing call, which
    the idle one is held beside; and the failed write, whose failure the same
    capture that holds only the note holds.
    """
    amendment = AMENDMENTS[which]
    run_dir, planted, reading = damaged_split(tmp_path, "written-over",
                                              amendment)
    logged = len(every_path.events_log(run_dir))
    capsys.readouterr()
    assert amendment.write(run_dir) is None
    [note] = printed(capsys)
    assert costs.names_record(note, DECISIONS_RECORD)
    for one in reading.left_out:
        assert one.said in note, one.said
    assert OTHER_SLUG in note
    assert [line for line in costs.without_moments(
        every_path.events_log(run_dir)[logged:]) if line == note] == [note]
    after = read(run_dir)
    assert after.left_out == ()
    assert amendment.moved(after.record)
    assert story_inspection.declined_grounds(run_dir, ARTIFACT, FIRST)[
        OTHER_SLUG]["reason"] == DAMAGED_GROUND
    assert decisions.files_set_aside(run_dir) == []

    idle, untouched, _ = damaged_split(tmp_path, "idle", amendment)
    logged = len(every_path.events_log(idle))
    capsys.readouterr()
    assert amendment.idle(idle) is None
    assert printed(capsys) == []
    assert (idle / DECISIONS_RECORD).read_bytes() == untouched
    assert costs.lines_naming(every_path.events_log(idle)[logged:],
                              DECISIONS_RECORD) == []

    failing, as_it_was, failing_reading = damaged_split(tmp_path, "failing",
                                                        amendment)
    capsys.readouterr()
    with monkeypatch.context() as patched:
        patched.setattr(atomic_write, "write_json",
                        decisions.full_disk_for(DECISIONS_RECORD))
        assert amendment.write(failing) is None
    failed = printed(capsys)
    assert (failing / DECISIONS_RECORD).read_bytes() == as_it_was
    assert decisions.naming(failed, decisions.FULL)
    for one in failing_reading.left_out:
        assert decisions.naming(failed, one.said) == [], one.said

    whole_aside = fixed.accounting_dir(tmp_path, "unreadable-whole", FOUND,
                                       OTHER_FOUND)
    split_and_started(whole_aside)
    (whole_aside / DECISIONS_RECORD).write_text(
        decisions.UNREADABLE["text that does not parse"], encoding="utf-8")
    fixed.account(whole_aside, MOVING)
    assert decisions.files_set_aside(whole_aside) == [
        decisions.kept_aside(whole_aside)]
    capsys.readouterr()


def test_an_amendment_of_an_earlier_entrys_damaged_record_is_said_in_the_runs_own_events_log(
        tmp_path, capsys):
    """A resumed run whose earlier entry's verdict asked for a fix that entry
    never started, its decisions record then holding a damaged left entry;
    the record of started fixes is made for that entry from the current one.

    The earlier entry's record is written over, reading afterwards with
    nothing left out and the fix started, and the run's own events.log says
    so, naming the record and the entry left out; the earlier entry's own
    events.log gains nothing.

    The control for "gains nothing" is the run's own events.log, which the
    same count finds gaining the note.
    """
    run_dir = costs.two_entries(
        tmp_path, "resumed", ([FOUND, OTHER_FOUND], SPLITTING),
        ([OTHER_FOUND], costs.DECLINING_OTHER))
    earlier = story_coordinator.entry_dir(run_dir, 1)
    rewritten(earlier / DECISIONS_RECORD,
              part_holding(DECLINED_LIST, OTHER_SLUG, OPTIONAL_PART))
    [left] = read(earlier).left_out
    assert read(earlier).record.get(NOT_STARTED)
    own_logged = len(every_path.events_log(run_dir))
    earlier_logged = len(every_path.events_log(earlier))

    story_inspection.record_started_fixes(
        run_dir, artifact=ARTIFACT, attempt=FIRST,
        findings=SPLITTING["correctable_findings"], entry=0, current_entry=1)
    after = read(earlier)
    assert after.left_out == () and not after.record.get(NOT_STARTED)
    [note] = costs.lines_naming(every_path.events_log(run_dir)[own_logged:],
                                DECISIONS_RECORD, left.said)
    assert len(every_path.events_log(earlier)) == earlier_logged
    capsys.readouterr()


# --------------------------------------------------------------------------
# The slugs read off an attempt for the coordinator
# --------------------------------------------------------------------------


@pytest.mark.parametrize("findings_record", ["leaving the finding out",
                                             "missing", "unreadable"])
def test_the_slugs_read_off_an_attempt_carry_every_slug_its_decisions_record_routes(
        tmp_path, findings_record):
    """An attempt that routed two findings and whose verdict split them, its
    findings record then leaving the second out, missing or unreadable — in
    the current entry and in an earlier entry of a resumed run.

    The slugs read off it for the coordinator are the slugs the findings
    record's reading kept and, after them, each slug the decisions record
    records as routed, each once — both findings in every case.

    The control is the same findings record with no decisions record beside
    it, whose slugs do not carry the finding the findings record lost.
    """
    def damage(directory: Path) -> None:
        path = directory / FINDINGS_RECORD
        if findings_record == "missing":
            path.unlink()
        elif findings_record == "unreadable":
            path.write_text("{ cut off", encoding="utf-8")
        else:
            damaged_finding.damage_in_place(path, damaged_finding.ROUTED_LIST,
                                            OTHER_SLUG)

    run_dir = tmp_path / "decided"
    earlier = story_coordinator.entry_dir(run_dir, 1)
    for directory in (earlier, run_dir):
        directory.mkdir(parents=True, exist_ok=True)
        story_inspection.write_findings(directory, ARTIFACT, FIRST, STORY_ID,
                                        ran=True, findings=[FOUND, OTHER_FOUND])
        fixed.account(directory, SPLITTING)
        damage(directory)
    assert story_inspection.findings_slugs(run_dir, ARTIFACT, FIRST) == \
        (SLUG, OTHER_SLUG)
    earlier_inspections = [
        one for one in story_inspection.run_inspections(run_dir, ARTIFACT)
        if one.entry is not None]
    assert tuple(story_inspection.where_findings_stand(
        run_dir, ARTIFACT, inspections=earlier_inspections)) == \
        (SLUG, OTHER_SLUG)

    undecided = tmp_path / "undecided"
    undecided.mkdir()
    story_inspection.write_findings(undecided, ARTIFACT, FIRST, STORY_ID,
                                    ran=True, findings=[FOUND, OTHER_FOUND])
    damage(undecided)
    assert OTHER_SLUG not in story_inspection.findings_slugs(
        undecided, ARTIFACT, FIRST)


def test_a_later_verdict_naming_a_routed_finding_whose_findings_record_entry_was_left_out_is_matched_to_it_in_a_whole_run(
        tmp_path, monkeypatch, capsys):
    """A whole run whose first verdict corrects one of two routed findings
    and says nothing of the other, whose findings record then leaves the
    other's entry out, and whose later verdict corrects that other finding.

    The coordinator matches the later verdict's entry to the routed finding
    rather than taking it for one the checking stage raised itself: the
    decisions record records both routed findings acted on and none of the
    checking stage's own, exactly as the same run with its findings record
    whole records them.

    The control is that whole run, beside which the damaged run is shown to
    have left the entry out to the end.
    """
    findings = [decisions.CORRECTED, decisions.DECLINED]
    later = decisions.DECLINED
    verdicts = [verdict(correct=[correction_of(decisions.CORRECTED)]),
                verdict(correct=[correction_of(later)]), PASS]
    whole = decisions.whole_run(tmp_path, "matched-whole", findings, verdicts)
    with costs.damaged_after_the_last_verdict(
            monkeypatch, 1, (costs.at(FINDINGS_RECORD),
                             damaged_finding.entry_damaged(later["slug"]))) as made:
        left_out = decisions.whole_run(tmp_path, "matched-left-out", findings,
                                       verdicts)
    assert len(made) > 1
    assert [one.slug for one in story_inspection.read_findings(
        left_out.run_dir, ARTIFACT, FIRST).left_out] == [later["slug"]]

    recorded_whole = inspected.accounting(whole)
    assert sorted(recorded_whole[ACTED_LIST]) == slugs(*findings)
    assert OWN_ACTED_ON not in recorded_whole
    assert inspected.accounting(left_out) == recorded_whole
    capsys.readouterr()


# --------------------------------------------------------------------------
# A decisions schema that cannot be loaded
# --------------------------------------------------------------------------


UNLOADABLE = {
    "missing": None,
    "malformed": "{ this schema was cut off",
}


@pytest.mark.parametrize("how", list(UNLOADABLE))
def test_where_the_decisions_schema_cannot_be_loaded_every_record_reads_as_one_that_cannot_be_read(
        tmp_path, monkeypatch, capsys, how):
    """The decisions schema loaded from a harness root where it is missing,
    or does not parse.

    A decisions record that is there reads as one that cannot be read as a
    whole, its problem naming the schema's file, and a record that is not
    there is still missing. Every reader handles it as such a record: the
    filing at completion files every routed finding of the attempt on the
    ground saying the record of what the verifications decided could not be
    read, and says so, naming the record and that problem; a later verdict
    keeps it aside; and the record of started fixes says it cannot read it
    and leaves it as it was. None of them raises.

    The control is the same record with the schema loading, which reads.
    """
    root = tmp_path / "broken-harness"
    schemas = schema_validator.schemas_dir(root)
    schemas.mkdir(parents=True)
    file_name = f"{SCHEMA_NAME}.schema.json"
    if UNLOADABLE[how] is not None:
        (schemas / file_name).write_text(UNLOADABLE[how], encoding="utf-8")

    def built(name: str) -> Path:
        directory = tmp_path / name
        recorded(directory, started=False)
        return directory

    assert not read(built("control")).unreadable

    with decisions_shape_from(monkeypatch, root):
        directory = built("filed")
        reading = read(directory)
        assert reading.unreadable and file_name in reading.problem
        assert read(tmp_path / "nothing-there").absent

        place = costs.completion_place(tmp_path, "filing")
        capsys.readouterr()
        costs.file_at_completion(directory, place)
        filed = closings(place.target)
        for one in ROUTED:
            assert UNREADABLE_GROUND in filed[one["slug"]], one["slug"]
        for lines in (printed(capsys), every_path.events_log(directory)):
            assert costs.lines_naming(lines, DECISIONS_RECORD, reading.problem)

        aside = built("aside")
        assert fixed.account(aside, PASS) is None
        assert decisions.files_set_aside(aside) == [decisions.kept_aside(aside)]

        refused = built("refused")
        planted = (refused / DECISIONS_RECORD).read_bytes()
        capsys.readouterr()
        assert story_inspection.record_started_fixes(
            refused, artifact=ARTIFACT, attempt=FIRST,
            findings=[correction_of(ACTED)]) is None
        assert decisions.naming(printed(capsys), DECISIONS_RECORD, file_name)
        assert (refused / DECISIONS_RECORD).read_bytes() == planted
