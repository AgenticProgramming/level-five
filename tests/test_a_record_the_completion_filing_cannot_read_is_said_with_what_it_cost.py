"""Independent validation for story-254 (#493): the filing at a run's
completion names every record it could not read and what that cost, and no
damaged record can stop it.

When a story's run finishes, it files the problems its checks left unfixed as
briefs for later work. To decide what to file it reads the records each
attempt left: the decisions record, saying what each check decided about each
problem; the findings record, holding the full text of each problem handed to
the checks; and the held record, holding the problems found in files beside
the change. A damaged findings or held record used to be read as though it
were empty, so what it held was never filed and nothing said so; and a record
that still parsed, with one of its lists replaced by a number, crashed the
filing, the completion report's account and the judgement log together. This
module damages each record every way a record can be damaged, in whole runs
and in single calls, each beside the same run or call with the record
readable, and holds the story's criteria:

  * **one reading** — each kind of record is read one way, which tells a
    missing record from one that cannot be read and from one that can, and
    says which way an unreadable one is damaged: its text cannot be read, it
    does not parse, it holds a JSON value that is not a record, or one of the
    record's own fields read as a list holds something else — and the fields
    each kind reads as lists, its own and its entries', are the ones its
    writer writes as lists: the findings and held records' declared beside
    their writers and in the brief schema, and, since story-271, the
    decisions record's read off its own schema as loaded;
  * **a list inside an entry holding a number** — stops neither the
    accounting after a later verdict, nor the filing at completion, nor the
    completion report's account, nor the judgement records, whichever record
    it is in; inside a finding of a findings or held record, since story-267,
    and inside an entry of a decisions record, since story-271, it leaves
    that entry out of a record that still reads and names it;
  * **a finding failing the brief schema in any field** — since story-267
    is left out of its findings or held record, which still reads, and named
    by its slug, or its position where the slug is what failed, with the
    field that failed; it costs only itself: the filing files everything
    beside it, says once what it cost, counts a declined finding apart,
    names it in the completion report and keeps it in the judgement log, and
    every damage is read off the brief schema as loaded;
  * **a held record the filing cannot read** — said once, on stderr and in
    events.log, with what was wrong and what it cost, everything else filed
    as before; a missing one is said nothing of;
  * **a findings record the filing cannot read, or that is missing while
    findings are left** — said once, naming each left finding it could not
    file and no finding a verdict dropped; counted apart on the completion
    line, which still counts what the verdict left; named in a sentence of
    the completion report's own and kept in the judgement log, a finding a
    spent pass allowance abandoned judged as the readable run judges it;
    and, where no left finding can be named, saying so rather than naming
    any;
  * **a drop whose findings record cannot be read or is missing** — still a
    drop and named as one, kept in the judgement log without the finding's
    own words, which the filing says, on an earlier attempt of the run;
  * **a decisions record one of whose lists is not a list** — handled as one
    that does not parse: by a verdict, by the records of started fixes and of
    undone repairs, and by the filing at completion, with the report's
    account and the judgement records derived over it;
  * **a decisions record the filing cannot read** — what it says of the same
    attempt's findings record says whether that record is missing or what was
    wrong with it;
  * **a later verdict over a findings record that is missing or cannot be
    read** — since story-271 decides every finding the accounting records as
    routed by its slug, acting on, declining and dropping one exactly as it
    does over the record readable, and writes exactly what that verdict
    writes;
  * **an earlier entry of a resumed run** — its records read from its own
    directory, and every record of every entry the filing could not read
    named in the one line it says; and a finding both entries left, filed
    from one entry's record where the other's cannot be read, said to be
    filed from there and never to have been dropped or repaired;
  * **a findings record whose bytes are not text** — since story-274 handed
    to the stage that judges the attempt as the coordinator's statement that
    the record could not be read, carrying the reading's own words for why
    and nothing of the record's text, and the run ends as the readable run
    ends.

That a run whose records all read files and says exactly what it did before is
held by the modules whose runs read readable records — the drivers this module
borrows, the completion report's and the judgement log's — whose assertions
this story leaves as they were.

Every absence asserted here sits beside a demonstration that the same check
reports what it exists to catch:

  * "the readable run says nothing naming the record" beside the damaged runs
    of the same test, whose line the same reading finds;
  * "a missing held record is said nothing of" beside the damaged held
    records of the same test, which are said;
  * "a missing findings record where nothing is left to file is said nothing
    of" beside the missing record whose decisions record names a finding
    left, which is said and names it;
  * "no slug is named" and "a dropped finding, or one a later entry repaired,
    is not named as unfiled" beside the same clause naming the finding that
    was left, read by the same reading;
  * "a drop is kept without the finding's own words" beside the readable run,
    whose record of the same drop carries them;
  * "the readable run renders no sentence for unfiled findings and counts
    none apart" beside the damaged runs, which render and count them;
  * "nothing is kept aside" and "the record is left as it was" beside the
    readable call, which writes the record anew;
  * "a later verdict naming nothing writes no line" beside the deciding
    verdict before it, which writes one;
  * "a later verdict's lines do not name the findings record" beside a first
    verdict over the same record, whose line the same reading finds naming
    it;
  * "a line names no other case's state" beside the same line naming its own;
  * "nothing says a step could not run" and "the account carries no problem"
    beside the same steps with the body each guard guards made to raise,
    where the same checks find the guard's line and the problem;
  * "no field is written as a list that its kind does not declare" beside
    the same selection holding every declared field and not every field;
  * "nothing is left out" of a record whose finding, or whose decisions
    entry, holds a list where its schema declares one beside the same entry
    holding anything else, which the same reading leaves out; and "nothing
    is counted apart and
    nothing is named unfiled" of a readable split attempt beside the same
    attempt with its declined finding failing the brief schema, whose
    completion line and account the same readings find counting and naming
    it;
  * "a finding filed from another entry's record is not said to have been
    dropped or repaired" beside the same run with the newer entry dropping
    it, whose clause the same reading finds saying so; "and nothing is named
    as unfiled" beside the same run with the other entry leaving another
    finding, whose clause names the cut-off entry's; and "nothing is named as
    filed from another entry's record" beside the run where both left it;
  * "an abandoned finding the filing could not file is neither sent to the
    backlog nor abandoned with the rest, and nothing is filed" beside the
    readable run, whose report and queue the same readings find naming and
    holding both;
  * "nothing of the record's text reaches the judging stage" of a findings
    record whose bytes are not text beside the readable run, in whose
    judging prompt the same search finds the same finding's slug.

Every stage name and record name is read off the workflows the borrowed
drivers build or produced by the function that writes the name. Each kind of
record's list fields, its own and its entries', and how each list of a
findings or held record has its entries judged, are read off its declaration
— the decisions record's off its schema as its loader loads it; what a
finding must carry, and so every way a finding is damaged here, is read off
the brief schema as its loader loads it. What a damaged decisions entry costs
is held by
tests/test_a_damaged_decisions_entry_costs_only_the_finding_it_was_about.py.
Nothing here reaches a model and nothing here sleeps.
"""
from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import Callable, NamedTuple

import pytest

import harness_config
import inspection
import outbox
import schema_validator
import story_coordinator
import story_inspection

import test_a_completed_run_says_what_became_of_its_findings as reported
import test_a_decisions_record_is_never_half_written_and_an_unreadable_one_is_said as decisions
import test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it as fixed
import test_a_pause_after_a_verdict_loses_none_of_its_decisions as kept
import test_a_reviewers_judgement_reaches_the_brief_and_outlives_the_run as judgements
import test_inspection_findings_reach_the_story as inspected
import test_one_defect_found_on_several_attempts_is_filed_once as filed_once
import test_what_became_of_a_finding_is_true_on_every_path as every_path
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixtures used by name
    filings,
    no_model,
)


# --------------------------------------------------------------------------
# The names, read off the workflow and the functions that write them
# --------------------------------------------------------------------------


STORY_ID = inspected.STORY_ID
ARTIFACT = inspected.FINDINGS_ARTIFACT
JUDGING = inspected.JUDGING

#: The attempt a run that is never retried names its records for.
FIRST = 1

DECISIONS_RECORD = story_inspection.accounting_artifact_file(ARTIFACT, FIRST)
FINDINGS_RECORD = story_inspection.findings_artifact_file(ARTIFACT, FIRST)
HELD_RECORD = story_inspection.held_artifact_file(ARTIFACT, FIRST)

#: The decisions record's shape as its loader loads it, by the name the one
#: reading loads it by: since story-271 the one statement of which of the
#: record's own fields are lists and of what an entry of each list carries.
DECISIONS_SHAPE = schema_validator.load_schema(story_inspection.DECISIONS_SCHEMA)

#: The decisions record's own fields its schema declares as lists.
ACCOUNTING_LIST_FIELDS = tuple(
    name for name, shape in DECISIONS_SHAPE["properties"].items()
    if shape.get("type") == "array")
FINDINGS_LIST_FIELDS = story_inspection.FINDINGS_LIST_FIELDS
HELD_LIST_FIELDS = story_inspection.HELD_LIST_FIELDS

UNREADABLE_GROUND = story_inspection.UNREADABLE_DECISIONS_GROUND
LEFT_TO_BE_FILED = story_inspection.LEFT_TO_BE_FILED

JUDGEMENT = judgements.JUDGEMENT
JUDGEMENT_WORDS = judgements.JUDGEMENT_WORDS
FINDING_AS_WRITTEN = judgements.FINDING_AS_WRITTEN

#: The completion report's sentence for a finding the filing could not file
#: for want of its text, by its name in the report module's table.
UNFILED = "unfiled"

PASS = inspected.PASS
verdict = fixed.verdict
correction_of = fixed.correction_of
declining = judgements.declining

FOUND, OTHER_FOUND = fixed.FOUND, fixed.OTHER_FOUND
SLUG, OTHER_SLUG = fixed.SLUG, fixed.OTHER_SLUG
DECLINE_REASON = fixed.DECLINE_REASON
DROP_WORDS = fixed.DROP_WORDS

#: The decisions module's whole run: its first verdict corrects one routed
#: finding, declines a second with a reason and drops a third as not worth
#: filing, and the verification the correction pass returns to names nothing;
#: its inspection also holds a finding about a file beside the change.
CORRECTED, DECLINED, DROPPED = decisions.SETTLED
HELD = decisions.HELD
SETTLING = decisions.SETTLING
READING = [*decisions.SETTLED, HELD]

#: What the run's lines say, in the words they say it. Each is a check of what
#: a text states: the clause of the filing's line naming the findings it could
#: not file opens its list of slugs after the first, and its clause naming a
#: drop kept without the finding's words opens and closes on the next two.
UNFILED_LEAD = "because their text could not be read: "
WORDLESS_LEAD = "the judgement log keeps the drop of "
WITHOUT_WORDS = " without the finding's own words"
NONE_CAN_BE_NAMED = "none can be named"
BESIDE_THE_CHANGE = "beside the change"
AREA_SUGGESTIONS = "area suggestions"
NOTHING_OF_THAT_ATTEMPT = "nothing of that attempt can be filed"
FILED_WITH_A_NOTE = decisions.FILED_WITH_A_NOTE
NOT_CARRIED = decisions.NOT_CARRIED
COULD_NOT_BE_READ = decisions.COULD_NOT_BE_READ
#: The completion line's clause counting the findings left that could not be
#: filed, read back as written.
UNFILED_COUNT = re.compile(r"; (\d+) of the findings left could not be filed")


# --------------------------------------------------------------------------
# The three kinds of record, and every way a record can be damaged
# --------------------------------------------------------------------------


#: The brief schema as its loader loads it, the harness's own list of kinds
#: filled in: what every finding a findings or held record holds is judged
#: against. Read here, so every damage to a finding below follows the schema
#: rather than a list of fields typed into this module.
BRIEF = schema_validator.load_schema(inspection.BRIEF_SCHEMA)

#: The fields of a finding the brief schema declares as lists.
BRIEF_LIST_FIELDS = tuple(name for name, shape in BRIEF["properties"].items()
                          if shape.get("type") == "array")


class Kind(NamedTuple):
    """One kind of an attempt's records: its name for an attempt, the one
    reading of it, the fields of its own it reads as lists, the fields of an
    entry of those lists it reads as lists, keyed by the list holding the
    entry, and a write of a readable one for the first attempt — the
    decisions module's, through the record's own writer. Each is read off the
    kind's declaration: the decisions record's off its schema as loaded. And,
    for the kinds whose entries are held to the brief schema, how each of
    their lists' entries is judged, read off the kind's declaration."""

    name: Callable[[int], str]
    read: Callable
    list_fields: tuple
    write: Callable[[Path], object]
    entry_list_fields: dict
    judges: dict = {}


def written_by(record: str) -> Callable[[Path], object]:
    return lambda directory: decisions.RECORDS[record].write(
        directory, decisions.FIRST)


def finding_list_fields(judges: dict) -> dict:
    """The fields read as lists inside an entry of each list `judges` holds
    to the brief schema: the fields that schema declares as lists. A field of
    a finding is not declared beside the record's writer; the brief schema
    states it, and a finding failing it is left out of its record rather than
    making the record unreadable."""
    return {inside: BRIEF_LIST_FIELDS for inside, judge in judges.items()
            if judge == story_inspection.FINDING}


def entry_list_fields_of(schema: dict) -> dict:
    """The fields an entry of each of a schema's lists is declared to hold as
    lists, keyed by the list, for every list whose entry declares any — read
    off the schema, so a field it gains, loses or retypes moves these with no
    edit here."""
    found: dict = {}
    for inside, shape in schema["properties"].items():
        items = shape.get("items") if isinstance(shape.get("items"), dict) else {}
        fields = tuple(name for name, field in (items.get("properties") or {}).items()
                       if field.get("type") == "array")
        if fields:
            found[inside] = fields
    return found


KINDS = {
    "the decisions record": Kind(
        name=lambda attempt: story_inspection.accounting_artifact_file(
            ARTIFACT, attempt),
        read=story_inspection.read_decisions,
        list_fields=ACCOUNTING_LIST_FIELDS,
        write=written_by("the decisions record"),
        entry_list_fields=entry_list_fields_of(DECISIONS_SHAPE)),
    "the findings record": Kind(
        name=lambda attempt: story_inspection.findings_artifact_file(
            ARTIFACT, attempt),
        read=story_inspection.read_findings,
        list_fields=FINDINGS_LIST_FIELDS,
        write=written_by("the findings record"),
        entry_list_fields=finding_list_fields(
            story_inspection.FINDINGS_ENTRY_JUDGES),
        judges=story_inspection.FINDINGS_ENTRY_JUDGES),
    "the held record": Kind(
        name=lambda attempt: story_inspection.held_artifact_file(
            ARTIFACT, attempt),
        read=story_inspection.read_held,
        list_fields=HELD_LIST_FIELDS,
        write=written_by("the held record"),
        entry_list_fields=finding_list_fields(
            story_inspection.HELD_ENTRY_JUDGES),
        judges=story_inspection.HELD_ENTRY_JUDGES),
}

#: A number, put where a record holds a list.
NOT_A_LIST = 7


def not_text(written: bytes, list_fields) -> bytes:
    """The record behind a byte that begins no character in UTF-8, so its
    text cannot be read."""
    return b"\xff" + written


def cut_off(written: bytes, list_fields) -> bytes:
    """The first half of the record, as a write cut off partway leaves one."""
    return written[: len(written) // 2]


def not_a_record(written: bytes, list_fields) -> bytes:
    """The record inside a JSON array, which parses and is not a record."""
    return json.dumps([json.loads(written)]).encode("utf-8")


def a_list_replaced(written: bytes, list_fields) -> bytes:
    """The record with a number in place of the first of its kind's list
    fields it holds, or of the first its kind declares where it holds none —
    a record that still parses."""
    record = json.loads(written)
    field = next((name for name in list_fields if name in record),
                 list_fields[0])
    return json.dumps({**record, field: NOT_A_LIST}).encode("utf-8")


#: Every way a record that is there can be one the run cannot read, as the
#: first criterion names them.
DAMAGES = {
    "text that cannot be read": not_text,
    "text that does not parse": cut_off,
    "a JSON value that is not a record": not_a_record,
    "a list field holding a number": a_list_replaced,
}

#: A record taken away, beside the damages.
MISSING = "no record at all"


def a_number_for(field: str):
    """A damage putting a number where the record holds, or would hold, the
    list `field`."""
    def damage(written: bytes, list_fields) -> bytes:
        return json.dumps({**json.loads(written), field: NOT_A_LIST}).encode(
            "utf-8")
    return damage


#: What this story adds to what a decisions record may hold that cannot be
#: read: each of its own fields its schema declares as a list holding a
#: number — so every list today's readers iterate is among them — and text
#: that cannot be read.
#: Text that does not parse and a JSON value that is not a record are
#: story-252's, held in its module.
DECISIONS_DAMAGES = {
    **{f"its {field} field holding a number": a_number_for(field)
       for field in ACCOUNTING_LIST_FIELDS},
    "text that cannot be read": not_text,
}


def done_to(how: str, list_fields) -> Callable[[bytes | None], bytes | None]:
    """What `how` leaves at a record's name, given the bytes there: None
    where it takes the record away."""
    if how == MISSING:
        return lambda written: None
    damage = DAMAGES.get(how) or DECISIONS_DAMAGES[how]
    return lambda written: damage(written, list_fields)


def leave(path: Path, left: bytes | None) -> None:
    if left is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(left)


def slugged(how: str) -> str:
    """A name for a run or a directory built for `how`."""
    return re.sub(r"[^a-z0-9]+", "-", how.lower()).strip("-")


def at(name: str) -> Callable[[Path], Path]:
    """A record of the run's current entry, located from the run directory."""
    return lambda run_dir: run_dir / name


def in_the_earlier_entry(name: str) -> Callable[[Path], Path]:
    """A record of the entry a resume moved aside, located from the run
    directory through the coordinator's own function."""
    return lambda run_dir: story_coordinator.entry_dir(run_dir, 1) / name


def earlier_name(run, name: str) -> str:
    """How a record of the earlier entry is named in what the run says: its
    path from the run directory, written with forward slashes on every system
    as the harness writes every run-relative path."""
    return in_the_earlier_entry(name)(run.run_dir).relative_to(run.run_dir).as_posix()


@contextlib.contextmanager
def damaged_after_the_last_verdict(monkeypatch, verdicts: int, *damage):
    """Each of `damage` — a function locating a record from the run
    directory, and what is done to the bytes there — applied once the run's
    last verdict is accounted: after every verdict has read the records, and
    before the completion report, the judgement log and the filing at
    completion read them. The decisions module's helper, extended to a
    record's bytes, to a record taken away and to an earlier entry's record.
    Answers the accountings made, so a case can tell the damage came after
    the last."""
    real = story_inspection.account_after_verdict
    made: list = []

    def then_damaged(run_dir, *args, **keywords):
        real(run_dir, *args, **keywords)
        made.append(keywords.get("attempt"))
        if len(made) != verdicts:
            return
        for locate, transform in damage:
            path = locate(Path(run_dir))
            leave(path, transform(path.read_bytes() if path.is_file() else None))

    with monkeypatch.context() as patched:
        patched.setattr(story_inspection, "account_after_verdict", then_damaged)
        yield made


# --------------------------------------------------------------------------
# Reading back what a run says
# --------------------------------------------------------------------------


def names_record(line: str, record: str) -> bool:
    """Whether `line` names `record` as a name of its own. The held and
    decisions records' names end in the findings record's, and an earlier
    entry's record is named by a path ending in the current entry's name, so
    a name only counts where nothing of a longer name runs into it."""
    return re.search(rf"(?<![\w/.-]){re.escape(record)}", line) is not None


def lines_naming(lines, record: str, *words: str) -> list[str]:
    """The lines naming `record` and carrying every one of `words`."""
    return [line for line in lines
            if names_record(line, record) and all(word in line for word in words)]


def clause_naming(line: str, record: str) -> str:
    """The one clause of the filing's line — which it joins with semicolons —
    that names `record`."""
    [clause] = [one for one in line.split("; ") if names_record(one, record)]
    return clause


def listed_after(clause: str, lead: str, end: str) -> list[str]:
    """The slugs `clause` lists after `lead`, up to `end` or its own end."""
    if lead not in clause:
        return []
    listed = clause.split(lead, 1)[1].split(end, 1)[0]
    return [one for one in listed.split(", ") if one]


def unfiled_named(clause: str) -> list[str]:
    """The findings a findings record's clause names as left and not filed,
    because their text could not be read; none where it names none."""
    return listed_after(clause, UNFILED_LEAD, ", and ")


def wordless_named(clause: str) -> list[str]:
    """The drops a findings record's clause says the judgement log keeps
    without the finding's own words; none where it names none."""
    return listed_after(clause, WORDLESS_LEAD, WITHOUT_WORDS)


def printed(capsys) -> list[str]:
    return capsys.readouterr().err.splitlines()


def slugs(*found: dict) -> list[str]:
    return decisions.slugs(*found)


def whole_run(tmp_path: Path, name: str, findings=READING, verdicts=SETTLING,
              **keywords):
    return decisions.whole_run(tmp_path, name, findings, verdicts, **keywords)


def closing(body: str) -> str:
    """The last paragraph of a brief's body, where it says why its finding
    was left."""
    return body.rsplit("\n\n", 1)[-1]


# --------------------------------------------------------------------------
# One reading, which tells missing from unreadable from readable
# --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(KINDS))
def test_each_record_is_read_one_way_that_tells_missing_from_unreadable_from_readable(
        tmp_path, kind):
    """A record of each kind, written by its own writer, read through its one
    reading. As written it reads, holding what was written and saying
    nothing is wrong. Damaged each way a record can be, it is unreadable —
    nothing is read from it — and what is said of it names the damage, each
    way differently. Taken away, it is missing, which is said differently
    from every damage and carries no problem.

    The readable record saying nothing is wrong has the damaged ones beside
    it, whose problems the same reading reports; the missing record's empty
    problem has them too.
    """
    of = KINDS[kind]
    directory = tmp_path / "records"
    directory.mkdir()
    of.write(directory)
    path = directory / of.name(FIRST)
    written = path.read_bytes()

    readable = of.read(directory, ARTIFACT, FIRST)
    assert readable.record == json.loads(written)
    assert not readable.absent and not readable.unreadable
    assert (readable.problem, readable.state) == ("", "")

    problems: dict = {}
    states: dict = {}
    for how, damage in DAMAGES.items():
        path.write_bytes(damage(written, of.list_fields))
        damaged = of.read(directory, ARTIFACT, FIRST)
        assert damaged.unreadable and not damaged.absent, how
        assert damaged.record is None and damaged.fields == {}, how
        assert damaged.problem, how
        assert damaged.problem in damaged.state, how
        problems[how] = damaged.problem
        states[how] = damaged.state
    assert len(set(problems.values())) == len(DAMAGES), problems

    path.unlink()
    missing = of.read(directory, ARTIFACT, FIRST)
    assert missing.absent and not missing.unreadable
    assert missing.record is None and missing.fields == {}
    assert missing.problem == ""
    assert missing.state
    assert missing.state not in states.values()


#: What a field read as a list may hold instead, in JSON's own terms.
NOT_LISTS = {"a number": NOT_A_LIST, "a string": "words",
             "an object": {"slug": "words"}, "true": True}

LIST_FIELDS = [(kind, field) for kind, of in KINDS.items()
               for field in of.list_fields]


@pytest.mark.parametrize("kind, field", LIST_FIELDS,
                         ids=[f"{kind}: {field}" for kind, field in LIST_FIELDS])
def test_a_field_read_as_a_list_holding_anything_else_makes_the_record_unreadable_and_is_named(
        tmp_path, kind, field):
    """Each field a kind of record declares it reads as a list, given each
    JSON value that is not one: the record is unreadable, and what is said of
    it names the field. The control is the same record with the field
    holding a list, which reads."""
    of = KINDS[kind]
    directory = tmp_path / "records"
    directory.mkdir()
    of.write(directory)
    path = directory / of.name(FIRST)
    record = json.loads(path.read_bytes())

    for name, value in NOT_LISTS.items():
        path.write_text(json.dumps({**record, field: value}), encoding="utf-8")
        reading = of.read(directory, ARTIFACT, FIRST)
        assert reading.unreadable, name
        assert field in reading.problem, name

    path.write_text(json.dumps({**record, field: []}), encoding="utf-8")
    assert of.read(directory, ARTIFACT, FIRST).record == {**record, field: []}


#: A key the decisions record keeps a finding of the checking stage's own
#: under, as the fixed-finding module keys the one it leaves, and another for
#: one a verdict acted on.
OWN_KEY = fixed.OWN_SLUG
OWN_ACTED_ON_KEY = "zzz-cost-own-acted-on"


def fully_written(directory: Path) -> dict[str, Path]:
    """Each kind of record written for the first attempt by its own writer,
    with every optional list the writer takes holding an entry, and with the
    left finding carrying a restatement that could not be read — which is
    what has the decisions record's writer write its list of such slugs, the
    one list it writes only where what it derives holds one. Every left
    entry is built by the builders the run builds one with,
    `declined_accounting` and `_left_entry`. Answers where each kind was
    written, by its name in `KINDS`."""
    directory.mkdir(parents=True, exist_ok=True)
    story_inspection.write_accounting(
        directory, ARTIFACT, FIRST, STORY_ID,
        routed=[FOUND, OTHER_FOUND], acted_on=[FOUND], remainder=[OTHER_FOUND],
        declined=story_inspection.declined_accounting(
            [OTHER_FOUND], {OTHER_SLUG: DECLINE_REASON},
            unreadable={OTHER_SLUG: (story_inspection.RESTATEMENT_FIELD,)}),
        own_left=[{**story_inspection._left_entry(OWN_KEY, reason=DECLINE_REASON),
                   "finding": fixed.OWN}],
        not_started=[{"slug": SLUG, story_inspection.OWED_FIELD: [
            story_inspection.fix_part(FOUND["paths"][0],
                                      story_inspection.PART_REPAIR)]}],
        own_acted_on=[{"slug": OWN_ACTED_ON_KEY}],
        held=[HELD["slug"]],
        settled_at=[{"slug": SLUG, story_inspection.SETTLED_ENTRY_FIELD: 0,
                     story_inspection.SETTLED_ATTEMPT_FIELD: FIRST + 1}])
    story_inspection.write_findings(directory, ARTIFACT, FIRST, STORY_ID,
                                    ran=True, findings=[FOUND, OTHER_FOUND])
    story_inspection.write_held(
        directory, ARTIFACT, FIRST, STORY_ID, findings=[HELD],
        area_suggestions=[inspection.AreaSuggestion(
            HELD["slug"], "an area this test names")],
        refused_area_suggestions=["a suggestion this test says was refused"])
    written = {kind: directory / of.name(FIRST) for kind, of in KINDS.items()}
    for kind, path in written.items():
        assert path.is_file(), kind
    return written


def lists_in(record: dict) -> set[str]:
    """The fields of `record` holding a list."""
    return {name for name, value in record.items() if isinstance(value, list)}


def test_each_kind_of_record_declares_as_lists_exactly_the_fields_its_writer_writes_as_lists(
        tmp_path):
    """Each kind of record written by its own writer with every list it can
    write holding an entry. The fields the record holds as lists are exactly
    the fields its kind declares it reads as lists: none declared that the
    writer does not write as one, and none the writer writes as one that the
    one reading does not check. For the decisions record that declaration is
    its schema as loaded. Its left entries, built the way the run builds
    them, are held the same way to the fields that schema declares as lists
    for an entry of the list holding them — under both lists that hold left
    entries, so the two statements of a left entry's shape the schema carries
    are each held to the writer.

    The control for "none written as a list that is not declared" is what
    the same selection picks out: every field declared, so it is reading
    what the writer wrote, and not every field the record holds, so it is a
    selection and not the whole record.
    """
    written = fully_written(tmp_path / "records")
    for kind, path in written.items():
        record = json.loads(path.read_text(encoding="utf-8"))
        assert lists_in(record) == set(KINDS[kind].list_fields), kind
        assert set(record) - lists_in(record), kind

    record = json.loads(written["the decisions record"].read_text(encoding="utf-8"))
    entry_lists = KINDS["the decisions record"].entry_list_fields
    assert entry_lists
    for inside, fields in entry_lists.items():
        entries = [one for one in record[inside] if isinstance(one, dict)]
        assert entries, inside
        for entry in entries:
            assert lists_in(entry) == set(fields) - READ_FROM_OLDER_RECORDS, \
                (inside, entry["slug"])
            assert set(entry) - lists_in(entry), (inside, entry["slug"])


#: The list a left entry's schema declares only so a record written before
#: #704 still reads, which the writer therefore never writes: the files a
#: bound refused, read now as repairs owed in those files.
READ_FROM_OLDER_RECORDS = {"refused_files"}


#: The fields read as lists inside an entry, of the decisions record — its
#: entries' list fields, as its schema declares them — and of the kinds whose
#: entries are held to the brief schema: a finding's list fields, as that
#: schema declares them.
ENTRY_LIST_FIELDS = [(kind, inside, field) for kind, of in KINDS.items()
                     if not of.judges
                     for inside, fields in of.entry_list_fields.items()
                     for field in fields]
FINDING_LIST_FIELDS = [(kind, inside, field) for kind, of in KINDS.items()
                       if of.judges
                       for inside, fields in of.entry_list_fields.items()
                       for field in fields]

#: The ground a finding is left on where the decisions entry that was part of
#: its decision was left out, read off the module that declares it.
DAMAGED_GROUND = story_inspection.DAMAGED_DECISION_GROUND


@pytest.mark.parametrize(
    "kind, inside, field", ENTRY_LIST_FIELDS,
    ids=[f"{kind}: {inside}: {field}" for kind, inside, field in ENTRY_LIST_FIELDS])
def test_a_field_inside_a_decisions_entry_read_as_a_list_holding_anything_else_leaves_that_entry_out_and_names_it(
        tmp_path, kind, inside, field):
    """Each field the decisions schema declares as a list inside an entry of
    one of the record's lists, in the first entry of that list as the
    record's own writer wrote it, given each JSON value that is not a list.
    Since story-271 that is the entry's damage alone, as a finding's list
    field holding something else is since story-267, which the test below
    holds: the record still reads, that entry is left out of it and named by
    its slug, with the list it stood in and a problem naming the field, and
    the finding it was about is read as left on the ground saying what the
    verifications decided about it could not be read — among the left
    entries of its reader, which for a fix not started of a routed finding is
    the record's `declined`. Every other field of the record is read as
    written, the held findings a verdict decided among them, so the damage
    costs that finding alone.

    The control is the same entry with the field holding a list: the record
    reads holding what was written, and nothing is left out of it — the
    absence the damaged cases above it show the same reading reporting.
    """
    of = KINDS[kind]
    path = fully_written(tmp_path / "records")[kind]
    record = json.loads(path.read_text(encoding="utf-8"))
    entry = record[inside][0]
    assert isinstance(entry, dict) and entry["slug"], (inside, entry)
    left_in = "declined" if inside == story_inspection.NOT_STARTED else inside
    assert record[story_inspection.HELD_SLUGS]

    for name, value in NOT_LISTS.items():
        damaged = json.loads(json.dumps(record))
        damaged[inside][0][field] = value
        path.write_text(json.dumps(damaged), encoding="utf-8")
        reading = of.read(path.parent, ARTIFACT, FIRST)
        assert not reading.unreadable and reading.record is not None, name
        [left] = reading.left_out
        assert (left.field, left.position, left.slug) == \
            (inside, 1, entry["slug"]), name
        assert field in left.problem, name
        assert entry["slug"] in left.costs + left.own_costs, name
        answered = {one["slug"]: one for one in reading.record[left_in]}
        assert answered[entry["slug"]]["reason"] == DAMAGED_GROUND, name
        assert reading.record.get(story_inspection.HELD_SLUGS) == \
            record[story_inspection.HELD_SLUGS], name

    controlled = json.loads(json.dumps(record))
    controlled[inside][0][field] = []
    path.write_text(json.dumps(controlled), encoding="utf-8")
    reading = of.read(path.parent, ARTIFACT, FIRST)
    assert reading.record == controlled
    assert reading.left_out == ()


@pytest.mark.parametrize(
    "kind, inside, field", FINDING_LIST_FIELDS,
    ids=[f"{kind}: {inside}: {field}" for kind, inside, field in FINDING_LIST_FIELDS])
def test_a_list_field_inside_a_finding_holding_anything_else_leaves_that_finding_out_and_names_it(
        tmp_path, kind, inside, field):
    """Each field the brief schema declares as a list, in the first finding
    of each list of a findings or held record that is held to that schema,
    as the record's own writer wrote it, given each JSON value that is not a
    list. The record still reads. That finding is left out of it and named
    by its slug, with the list it stood in and a problem naming the field,
    and every entry beside it reads as the writer wrote it.

    The control is the same finding with the field holding a list: the
    record reads holding what was written, and nothing is left out of it —
    the absence the damaged cases above it show the same reading reporting.
    """
    of = KINDS[kind]
    path = fully_written(tmp_path / "records")[kind]
    record = json.loads(path.read_text(encoding="utf-8"))
    entry = record[inside][0]
    assert isinstance(entry, dict) and entry["slug"], (inside, entry)

    for name, value in NOT_LISTS.items():
        damaged = json.loads(json.dumps(record))
        damaged[inside][0][field] = value
        path.write_text(json.dumps(damaged), encoding="utf-8")
        reading = of.read(path.parent, ARTIFACT, FIRST)
        assert not reading.unreadable and reading.record is not None, name
        assert reading.record == {**record, inside: record[inside][1:]}, name
        [left] = reading.left_out
        assert (left.field, left.slug) == (inside, entry["slug"]), name
        assert field in left.problem, name

    controlled = json.loads(json.dumps(record))
    controlled[inside][0][field] = []
    path.write_text(json.dumps(controlled), encoding="utf-8")
    reading = of.read(path.parent, ARTIFACT, FIRST)
    assert reading.record == controlled
    assert reading.left_out == ()


# --------------------------------------------------------------------------
# A later verdict over a findings record that is missing or cannot be read
# --------------------------------------------------------------------------


#: The first verdict of the cases below, and of the damaged-finding module's:
#: it corrects one of two routed findings and says nothing of the other,
#: which it leaves.
FIRST_SPLIT = verdict(correct=[correction_of(FOUND)])

#: Where a decisions record places a routed finding, as `placed` reads it off
#: the record's own lists.
PLACED_ACTED_ON, PLACED_LEFT, PLACED_DROPPED = "acted on", "left", "dropped"

#: Each way a later verdict decides a routed finding after that split, as
#: brief 548 names them: the verdict, the finding it decides, and where the
#: decisions record places that finding before the verdict and after it.
LATER_DECISIONS = {
    "declines the finding acted on": (
        verdict(decline=[declining(SLUG, reason=DECLINE_REASON)]),
        SLUG, PLACED_ACTED_ON, PLACED_LEFT),
    "drops the finding acted on": (
        verdict(decline=[declining(SLUG, reason=DECLINE_REASON,
                                   small=DROP_WORDS)]),
        SLUG, PLACED_ACTED_ON, PLACED_DROPPED),
    "acts on the finding left": (
        verdict(correct=[correction_of(OTHER_FOUND)]),
        OTHER_SLUG, PLACED_LEFT, PLACED_ACTED_ON),
}


def placed(run_dir: Path, slug: str) -> str:
    """Where the first attempt's decisions record places `slug`: acted on,
    left and dropped, left, or "" where it places it nowhere."""
    record = fixed.artifact_of(run_dir)
    if slug in record["acted_on_slugs"]:
        return PLACED_ACTED_ON
    if slug in record["dropped_slugs"]:
        return PLACED_DROPPED
    if slug in record["remainder_slugs"]:
        return PLACED_LEFT
    return ""


def without_moments(lines) -> list[str]:
    """events.log lines without the moment each was written, so the lines of
    two run directories can be compared."""
    return [line.split("] ", 1)[-1] for line in lines]


def split_then(tmp_path: Path, name: str, slug: str, before: str,
               damage=None) -> Path:
    """A run directory routing two findings, split by the first verdict —
    which places `slug` as `before`, read back here — and then given
    `damage`, what is done to the findings record's bytes, or left readable
    where it is None."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    fixed.account(run_dir, FIRST_SPLIT)
    assert placed(run_dir, slug) == before, name
    if damage is not None:
        record = run_dir / FINDINGS_RECORD
        leave(record, damage(record.read_bytes()))
    return run_dir


def accounting_said(run_dir: Path) -> list[str]:
    """The accounting's lines in the run's events.log, read by the
    fixed-finding module's reader — none where nothing has written the log
    yet."""
    return fixed.accounting_lines(run_dir) if every_path.events_log(run_dir) else []


def decided(run_dir: Path, later: dict) -> list[str]:
    """Account `later` over `run_dir`, answering the accounting lines it
    wrote, without their moments."""
    logged = len(accounting_said(run_dir))
    fixed.account(run_dir, later)
    return without_moments(accounting_said(run_dir)[logged:])


@pytest.mark.parametrize("decision", list(LATER_DECISIONS))
def test_a_later_verdict_over_a_findings_record_missing_or_unreadable_decides_every_routed_finding_by_its_slug(
        tmp_path, decision):
    """The first verdict corrects one of two routed findings and leaves the
    other; the attempt's findings record is then taken away, or damaged each
    way a record can be; and a later verdict declines the corrected finding
    by name, drops it as not worth filing, or corrects the one left.

    Since story-271 a later verdict decides every finding the decisions
    record records as routed by its slug, whatever the findings record holds:
    the finding moves where the verdict puts it, the decisions record is byte
    for byte what the same verdicts write over the readable record, and the
    lines the later verdict writes are word for word that verdict's — none
    of them naming the findings record. A later verdict naming nothing then
    writes no line and leaves the record as it is: the deciding verdict
    before it, which writes one, is its control.

    The controls: the same verdicts over the readable record, which move the
    finding as the damaged cases do; and a first verdict over the same record
    damaged, whose line the same reading finds naming it.
    """
    later, slug, before, after = LATER_DECISIONS[decision]
    readable = split_then(tmp_path, "readable", slug, before)
    readable_said = decided(readable, later)
    assert placed(readable, slug) == after
    assert readable_said
    assert [line for line in readable_said
            if names_record(line, FINDINGS_RECORD)] == []

    for how in [MISSING, *DAMAGES]:
        run_dir = split_then(tmp_path, slugged(how), slug, before,
                             done_to(how, FINDINGS_LIST_FIELDS))
        said = decided(run_dir, later)
        assert placed(run_dir, slug) == after, how
        assert fixed.artifact_bytes(run_dir) == fixed.artifact_bytes(readable), how
        assert said == readable_said, how

        amended = fixed.artifact_bytes(run_dir)
        assert decided(run_dir, PASS) == [], how
        assert fixed.artifact_bytes(run_dir) == amended, how

    first_over = fixed.accounting_dir(tmp_path, "first-over-damaged", FOUND,
                                      OTHER_FOUND)
    record = first_over / FINDINGS_RECORD
    leave(record, done_to(next(iter(DAMAGES)), FINDINGS_LIST_FIELDS)(
        record.read_bytes()))
    assert [line for line in decided(first_over, FIRST_SPLIT)
            if names_record(line, FINDINGS_RECORD)]


# --------------------------------------------------------------------------
# A decisions record one of whose lists is not a list
# --------------------------------------------------------------------------


def damage_decisions(run_dir: Path, damage: str) -> bytes:
    """Damage the first attempt's decisions record by `damage`, answering
    the bytes left there."""
    record = run_dir / DECISIONS_RECORD
    planted = DECISIONS_DAMAGES[damage](record.read_bytes(), ACCOUNTING_LIST_FIELDS)
    record.write_bytes(planted)
    return planted


def decisions_problem(directory: Path) -> str:
    problem = story_inspection.read_decisions(directory, ARTIFACT, FIRST).problem
    assert problem
    return problem


@pytest.mark.parametrize("damage", list(DECISIONS_DAMAGES))
def test_a_verdict_meeting_such_a_decisions_record_keeps_it_aside_and_accounts_as_the_first(
        tmp_path, capsys, damage):
    """The first verdict corrects one of two routed findings, and its
    decisions record is then damaged — one of its lists replaced by a number,
    or its text made unreadable — before a later verdict corrects the other.
    The first set-aside directory already holds a record, as a paused resume
    leaves one.

    The later verdict says so once on stderr and once in events.log, naming
    the record, what was wrong with it and where it was kept, and that the
    attempt's earlier decisions are not carried forward. The record is kept,
    byte for byte, in the next unused set-aside directory, the earlier one
    holding what it held. The verdict is accounted as the attempt's first:
    the finding it corrects acted on, and the one the lost record had
    corrected left on the ground saying that record could not be read.

    The control is the same verdicts over the readable record: nothing is
    kept aside or said, and both findings are acted on.
    """
    readable = fixed.accounting_dir(tmp_path, "readable", FOUND, OTHER_FOUND)
    fixed.account(readable, verdict(correct=[correction_of(FOUND)]))
    capsys.readouterr()
    fixed.account(readable, verdict(correct=[correction_of(OTHER_FOUND)]))
    readable_printed = printed(capsys)
    assert sorted(fixed.artifact_of(readable)["acted_on_slugs"]) == \
        sorted([SLUG, OTHER_SLUG])
    assert decisions.files_set_aside(readable) == []
    for lines in (readable_printed, every_path.events_log(readable)):
        assert decisions.naming(lines, NOT_CARRIED) == []

    damaged = fixed.accounting_dir(tmp_path, "damaged", FOUND, OTHER_FOUND)
    fixed.account(damaged, verdict(correct=[correction_of(FOUND)]))
    earlier = story_coordinator.set_aside_dir(damaged, 1)
    earlier.mkdir(parents=True)
    held_before = json.dumps({"findings": []})
    (earlier / FINDINGS_RECORD).write_text(held_before, encoding="utf-8")
    planted = damage_decisions(damaged, damage)
    problem = decisions_problem(damaged)
    capsys.readouterr()
    fixed.account(damaged, verdict(correct=[correction_of(OTHER_FOUND)]))
    damaged_printed = printed(capsys)

    kept_file = decisions.kept_aside(damaged, 2)
    assert kept_file.read_bytes() == planted
    assert decisions.files_set_aside(damaged) == sorted(
        [earlier / FINDINGS_RECORD, kept_file])
    assert (earlier / FINDINGS_RECORD).read_text(encoding="utf-8") == held_before
    where = kept_file.relative_to(damaged).as_posix()
    for lines in (damaged_printed, every_path.events_log(damaged)):
        [line] = decisions.naming(lines, where)
        assert DECISIONS_RECORD in line
        assert problem in line
        assert NOT_CARRIED in line
    recorded = fixed.artifact_of(damaged)
    assert recorded["acted_on_slugs"] == [OTHER_SLUG]
    assert recorded["remainder_slugs"] == [SLUG]
    assert decisions.left_reason(recorded, FOUND) == UNREADABLE_GROUND


#: The two records that amend a decisions record outside a verdict, each as
#: the decisions module drives it.
AMENDING = ("the record of started fixes", "the record of undone repairs")


@pytest.mark.parametrize("damage", list(DECISIONS_DAMAGES))
@pytest.mark.parametrize("writer", AMENDING)
def test_the_records_of_started_fixes_and_undone_repairs_say_they_cannot_read_such_a_record_and_leave_it(
        tmp_path, capsys, writer, damage):
    """The decisions record each would amend, damaged — one of its lists
    replaced by a number, or its text made unreadable. The call raises
    nothing and leaves the record byte for byte as it was, and stderr and
    events.log each say the record cannot be read, naming it and what was
    wrong with it.

    The control is the same call over the readable record, which writes it
    anew and names no such problem.
    """
    prepare, write, _ = decisions.WRITES[writer]

    readable = fixed.accounting_dir(tmp_path, "readable", FOUND)
    prepare(readable)
    before = fixed.artifact_bytes(readable)
    capsys.readouterr()
    assert write(readable) is None
    assert fixed.artifact_bytes(readable) != before
    assert decisions.naming(printed(capsys), DECISIONS_RECORD) == []

    damaged = fixed.accounting_dir(tmp_path, "damaged", FOUND)
    prepare(damaged)
    planted = damage_decisions(damaged, damage)
    problem = decisions_problem(damaged)
    logged = len(every_path.events_log(damaged))
    capsys.readouterr()
    assert write(damaged) is None
    damaged_printed = printed(capsys)

    assert (damaged / DECISIONS_RECORD).read_bytes() == planted
    assert decisions.naming(damaged_printed, DECISIONS_RECORD, problem)
    assert decisions.naming(every_path.events_log(damaged)[logged:],
                            DECISIONS_RECORD, problem)


# --------------------------------------------------------------------------
# The filing at completion, called alone
# --------------------------------------------------------------------------


#: The stages the filing at completion is handed, and the target, harness and
#: configuration it files into — the fixed-finding module's, whose workflow
#: every finding here names.
STAGES = fixed.checking_workflow()["stages"]


class Place(NamedTuple):
    target: Path
    harness: Path
    config: dict


def completion_place(tmp_path: Path, name: str) -> Place:
    target, harness = fixed.fresh(tmp_path, name)
    return Place(target, harness, harness_config.load_config(target))


def file_at_completion(run_dir: Path, place: Place) -> None:
    assert story_inspection.file_at_completion(
        run_dir, place.target, place.config, place.harness, STORY_ID,
        STAGES) is None


def briefs_in(target: Path) -> dict:
    """Each brief the target's queue holds, by the slug it is filed under."""
    entries = [json.loads(path.read_text(encoding="utf-8"))
               for path in outbox.entry_files(outbox.queue_dir(target))]
    return {entry["payload"]["slug"]: entry["payload"] for entry in entries}


def settled_dir(tmp_path: Path, name: str) -> Path:
    """A run directory holding the first attempt's findings record, routing
    the decisions module's three findings, and its decisions record, written
    by the accounting of its settling verdict and then by the record of
    started fixes, as a run that starts the correction pass that verdict
    routes records it — so the corrected finding is acted on and no fix
    stands unstarted, as in the whole run the decisions module drives."""
    run_dir = fixed.accounting_dir(tmp_path, name, *decisions.SETTLED)
    fixed.account(run_dir, SETTLING[0])
    started(run_dir, SETTLING[0])
    return run_dir


def started(run_dir: Path, verdict_: dict) -> None:
    """The record of started fixes, written for the first attempt as the run
    writes it when it starts the correction pass `verdict_` routes."""
    story_inspection.record_started_fixes(
        run_dir, artifact=ARTIFACT, attempt=FIRST,
        findings=verdict_["correctable_findings"])


def left_to_be_filed(run_dir: Path) -> list[str]:
    """The slugs the first attempt's decisions record names as left to be
    filed: those its verdicts left and did not drop, and those whose fix the
    run never started — read off the record, so a case's expectation follows
    from what its fixture recorded."""
    record = story_inspection.read_decisions(run_dir, ARTIFACT, FIRST).record
    left = set(record["remainder_slugs"]) - set(record["dropped_slugs"])
    unstarted = {one["slug"] for one in record.get(story_inspection.NOT_STARTED)
                 or ()}
    return sorted(left | unstarted)


@pytest.mark.parametrize("damage", list(DECISIONS_DAMAGES))
def test_the_filing_at_completion_files_every_routed_finding_of_an_attempt_whose_decisions_record_it_cannot_read_this_way(
        tmp_path, capsys, filings, damage):
    """The attempt's verdict corrected one routed finding, declined a second
    and dropped a third, and its decisions record is then damaged — one of
    its lists replaced by a number, or its text made unreadable.

    The filing at completion is offered every routed finding of the attempt,
    each brief closing with the ground saying the record of what the
    verifications decided could not be read, and says once, on stderr and in
    events.log, naming the record and what was wrong with it; the record is
    left as it was. The completion report's account and the judgement records
    are derived over the same record: every routed finding is sent to the
    backlog on that ground, and each has a record left to be filed.

    The control is the same filing over the readable record, into a target
    of its own — the damaged case's target already queues every routed
    finding, and the filing offers nothing already queued: it is offered
    what the readable record names as left to be filed, the declined finding
    alone, says nothing naming the record, and the account sends that finding
    alone to the backlog.
    """
    place = completion_place(tmp_path, "filing")
    routed = slugs(*decisions.SETTLED)

    damaged = settled_dir(tmp_path, "damaged")
    planted = damage_decisions(damaged, damage)
    problem = decisions_problem(damaged)
    capsys.readouterr()
    file_at_completion(damaged, place)
    damaged_printed = printed(capsys)

    assert sorted(filings[-1]) == routed
    briefs = briefs_in(place.target)
    for slug in routed:
        assert UNREADABLE_GROUND in closing(briefs[slug]["body"]), slug
    for lines in (damaged_printed, every_path.events_log(damaged)):
        [line] = lines_naming(lines, DECISIONS_RECORD, problem)
    assert (damaged / DECISIONS_RECORD).read_bytes() == planted
    account = story_inspection.account_for_the_report(damaged, STAGES)
    assert {one.slug: one.ground for one in account.to_the_backlog} == \
        {slug: UNREADABLE_GROUND for slug in routed}
    judged = {one["slug"]: one for one in story_inspection.judgement_records(
        story_inspection._assemble(damaged, ARTIFACT), {})}
    assert sorted(judged) == routed
    assert {one[JUDGEMENT] for one in judged.values()} == {LEFT_TO_BE_FILED}

    readable = settled_dir(tmp_path, "readable")
    left = left_to_be_filed(readable)
    assert left == [DECLINED["slug"]]
    readable_place = completion_place(tmp_path, "readable-filing")
    assert briefs_in(readable_place.target) == {}
    capsys.readouterr()
    file_at_completion(readable, readable_place)
    readable_printed = printed(capsys)
    assert filings[-1] == left
    assert sorted(briefs_in(readable_place.target)) == left
    for lines in (readable_printed, every_path.events_log(readable)):
        assert lines_naming(lines, DECISIONS_RECORD) == []
    account = story_inspection.account_for_the_report(readable, STAGES)
    assert [one.slug for one in account.to_the_backlog] == left


@pytest.mark.parametrize("damage", list(DAMAGES))
def test_what_the_filing_says_of_an_unreadable_decisions_records_findings_record_says_whether_it_is_missing_or_what_was_wrong(
        tmp_path, capsys, damage):
    """The attempt's decisions record damaged, and its findings record
    readable, taken away, or damaged each way a record can be.

    Where the findings record cannot be used, the clause of the filing's line
    saying nothing of that attempt can be filed names the decisions record
    and says whether the findings record is missing or what was wrong with
    it — each case its own words and none another case's — and says nothing
    of filing the attempt's findings with a note. The control is the readable
    findings record, where the line says those findings are filed with a note
    and has no clause saying nothing can be filed.
    """
    place = completion_place(tmp_path, "filing")
    readable = "a readable findings record"
    cases = [MISSING, *DAMAGES]
    said: dict = {}
    states: dict = {}
    for how in (*cases, readable):
        run_dir = settled_dir(tmp_path, slugged(how))
        damage_decisions_by(run_dir, damage)
        if how != readable:
            record = run_dir / FINDINGS_RECORD
            leave(record, done_to(how, FINDINGS_LIST_FIELDS)(record.read_bytes()))
        states[how] = story_inspection.read_findings(
            run_dir, ARTIFACT, FIRST).state
        file_at_completion(run_dir, place)
        [said[how]] = lines_naming(every_path.events_log(run_dir),
                                   DECISIONS_RECORD, COULD_NOT_BE_READ)
    capsys.readouterr()

    for how in cases:
        [clause] = decisions.clauses_saying(said[how], NOTHING_OF_THAT_ATTEMPT)
        assert names_record(clause, DECISIONS_RECORD), how
        assert states[how] and states[how] in clause, how
        for other in cases:
            if other != how:
                assert states[other] not in clause, (how, other)
        assert decisions.clauses_saying(said[how], FILED_WITH_A_NOTE) == [], how

    assert decisions.clauses_saying(said[readable], NOTHING_OF_THAT_ATTEMPT) == []
    assert decisions.clauses_saying(said[readable], FILED_WITH_A_NOTE)


def damage_decisions_by(run_dir: Path, how: str) -> None:
    """Damage the first attempt's decisions record by one of `DAMAGES`."""
    record = run_dir / DECISIONS_RECORD
    record.write_bytes(DAMAGES[how](record.read_bytes(), ACCOUNTING_LIST_FIELDS))
    assert story_inspection.read_decisions(run_dir, ARTIFACT, FIRST).unreadable


def test_where_no_left_finding_can_be_named_the_filing_says_so_rather_than_naming_any(
        tmp_path, capsys):
    """An attempt routing one finding, whose decisions record names it left,
    names no finding left, or is not there at all.

    With the findings record present and unable to be read, the filing's
    line names the record and what was wrong with it each time. Where the
    decisions record names the finding left, the line names it as one that
    could not be filed and does not say none can be named. Where it names
    none, or there is none, the line says none can be named and names no
    slug — the first, which names it, is the control for both.

    With the findings record missing, the attempt whose decisions record
    names the finding left is said, naming the finding, and the others read
    as holding nothing and are said nothing of — the first being the control
    for that.

    Each attempt holds the held record its inspection writes whenever it
    runs, holding nothing here, as the inspection writes it beside the
    findings record: a held record or a decisions record is what marks an
    attempt the filing files from, so the attempt with no decisions record is
    one the filing reads. The record that names none left is one whose
    verdict corrected the finding and whose run started that fix, so nothing
    stands unstarted either; that premise is read back off the record, beside
    the record that names it left, which the same reading finds naming it.
    """
    place = completion_place(tmp_path, "filing")

    def inspected_dir(name: str) -> Path:
        run_dir = fixed.accounting_dir(tmp_path, name, FOUND)
        story_inspection.write_held(run_dir, ARTIFACT, FIRST, STORY_ID)
        assert story_inspection.read_held(run_dir, ARTIFACT, FIRST).record
        return run_dir

    def naming_it_left(name: str) -> Path:
        run_dir = inspected_dir(name)
        fixed.account(run_dir, verdict(decline=[
            declining(SLUG, reason=DECLINE_REASON)]))
        assert left_to_be_filed(run_dir) == [SLUG]
        return run_dir

    def naming_none_left(name: str) -> Path:
        run_dir = inspected_dir(name)
        correcting = verdict(correct=[correction_of(FOUND)])
        fixed.account(run_dir, correcting)
        started(run_dir, correcting)
        record = story_inspection.read_decisions(run_dir, ARTIFACT, FIRST).record
        assert record["remainder_slugs"] == []
        assert not record.get(story_inspection.NOT_STARTED)
        assert left_to_be_filed(run_dir) == []
        return run_dir

    def deciding_nothing(name: str) -> Path:
        run_dir = inspected_dir(name)
        assert not (run_dir / DECISIONS_RECORD).exists()
        return run_dir

    built = {"names it left": naming_it_left, "names none left": naming_none_left,
             "has no decisions record": deciding_nothing}

    for situation, build in built.items():
        run_dir = build(f"{slugged(situation)}-unreadable")
        record = run_dir / FINDINGS_RECORD
        leave(record, not_a_record(record.read_bytes(), FINDINGS_LIST_FIELDS))
        state = story_inspection.read_findings(run_dir, ARTIFACT, FIRST).state
        file_at_completion(run_dir, place)
        [line] = lines_naming(every_path.events_log(run_dir), FINDINGS_RECORD,
                              state)
        clause = clause_naming(line, FINDINGS_RECORD)
        if situation == "names it left":
            assert unfiled_named(clause) == [SLUG]
            assert NONE_CAN_BE_NAMED not in clause
        else:
            assert unfiled_named(clause) == [], situation
            assert NONE_CAN_BE_NAMED in clause, situation
            assert SLUG not in clause, situation

    for situation, build in built.items():
        run_dir = build(f"{slugged(situation)}-missing")
        (run_dir / FINDINGS_RECORD).unlink()
        state = story_inspection.read_findings(run_dir, ARTIFACT, FIRST).state
        file_at_completion(run_dir, place)
        lines = every_path.events_log(run_dir)
        if situation == "names it left":
            [line] = lines_naming(lines, FINDINGS_RECORD, state)
            assert unfiled_named(clause_naming(line, FINDINGS_RECORD)) == [SLUG]
        else:
            assert lines_naming(lines, FINDINGS_RECORD) == [], situation
    capsys.readouterr()


# --------------------------------------------------------------------------
# A list inside an entry of a record, holding a number
# --------------------------------------------------------------------------


#: What the guard around the accounting after a verdict, and the one around
#: the filing at completion, each say when the step it guards raised, in the
#: words both say it. A check of what a text states.
COULD_NOT_RUN = "could not run"

#: The first verdict of the cases below corrects one of two routed findings
#: and declines the other with a reason; a later one declines by name the
#: finding the first corrected, which would move it to the findings left, so
#: the accounting after it has something to say.
SPLITTING = verdict(correct=[correction_of(FOUND)],
                    decline=[declining(OTHER_SLUG, reason=DECLINE_REASON)])
MOVING = verdict(decline=[declining(SLUG, reason=DECLINE_REASON)])


def could_not_run(lines) -> list[str]:
    """The lines saying a step could not run."""
    return [line for line in lines if COULD_NOT_RUN in line]


def split_beside_the_change(tmp_path: Path, name: str) -> Path:
    """A run directory whose first attempt's inspection routed two findings
    and held one about a file beside the change, and whose verdict split
    them, the run having started the fix that verdict asked for."""
    run_dir = fixed.accounting_dir(tmp_path, name, FOUND, OTHER_FOUND)
    fixed.account(run_dir, SPLITTING)
    started(run_dir, SPLITTING)
    story_inspection.write_held(run_dir, ARTIFACT, FIRST, STORY_ID,
                                findings=[HELD])
    return run_dir


def a_number_inside(run_dir: Path, kind: str, inside: str, field: str) -> str:
    """Put a number at `field` of the first entry of `inside` that is a
    record, in the first attempt's record of `kind`, answering what the one
    reading then says was wrong of that entry, which it leaves out of a
    record that still reads — a finding of a findings or held record since
    story-267, and an entry of a decisions record since story-271."""
    of = KINDS[kind]
    path = run_dir / of.name(FIRST)
    record = json.loads(path.read_text(encoding="utf-8"))
    entry = next(one for one in record[inside] if isinstance(one, dict))
    entry[field] = NOT_A_LIST
    path.write_text(json.dumps(record), encoding="utf-8")
    reading = of.read(run_dir, ARTIFACT, FIRST)
    assert reading.record is not None and not reading.unreadable
    [left] = reading.left_out
    assert (left.field, left.slug) == (inside, entry["slug"])
    return left.problem


def failing(*args, **keywords):
    raise RuntimeError("planted, so a guard has a failure to report")


def the_filing_guard_says_it_could_not_run(tmp_path: Path, monkeypatch,
                                           capsys) -> Path:
    """The control for "nothing says the filing could not run" and "the
    account carries no problem": a split attempt, with the body the filing's
    guard guards made to raise — the assembly, which the account reads
    through too — where the same checks find the guard saying it could not
    run, on stderr and in events.log, and the account carrying a problem.
    Answers the run directory, so a caller can put a later verdict's guard
    to the same test."""
    faulted = split_beside_the_change(tmp_path, "faulted")
    with monkeypatch.context() as patched:
        patched.setattr(story_inspection, "_assemble", failing)
        capsys.readouterr()
        file_at_completion(faulted, completion_place(tmp_path, "faulted-filing"))
        assert could_not_run(printed(capsys))
        assert could_not_run(every_path.events_log(faulted))
        assert story_inspection.account_for_the_report(faulted, STAGES).problem
    return faulted


@pytest.mark.parametrize("kind", list(KINDS))
def test_a_number_inside_an_entry_stops_neither_the_accounting_nor_the_filing_nor_the_report_nor_the_judgement_log(
        tmp_path, monkeypatch, capsys, kind):
    """A split attempt's record of each kind, with a number put at each
    field read as a list inside an entry, wherever the record holds such an
    entry: each list field the decisions schema declares in a declined
    entry, which since story-271 leaves that entry out of a record that
    still reads; and each list field the brief schema declares, in a finding
    of the findings record and of the held record, which since story-267
    leaves that finding out of a record that still reads.

    The filing at completion says which entry it left out of the record,
    naming the record and what was wrong, and nothing says it could not run;
    the completion report's account carries no problem; the judgement
    records are derived, holding one for the declined finding; and a later
    verdict's accounting writes its lines, none of which says it could not
    run.

    The controls: the readable record, which the filing says nothing naming
    and over which the same steps complete; and the same steps over it with
    the body each guard guards made to raise, where the same checks find the
    guard saying it could not run and the account carrying a problem — what
    each absence above exists to catch.
    """
    of = KINDS[kind]
    name = of.name(FIRST)

    readable = split_beside_the_change(tmp_path, "readable")
    record = json.loads((readable / name).read_text(encoding="utf-8"))
    planted = [(inside, field) for inside, fields in of.entry_list_fields.items()
               for field in fields
               if any(isinstance(one, dict) for one in record.get(inside) or ())]
    assert planted
    capsys.readouterr()
    file_at_completion(readable, completion_place(tmp_path, "readable-filing"))
    said = printed(capsys) + every_path.events_log(readable)
    assert lines_naming(said, name) == []
    assert could_not_run(said) == []
    assert story_inspection.account_for_the_report(readable, STAGES).problem == ""
    assert OTHER_SLUG in {one["slug"] for one in story_inspection.judgement_records(
        story_inspection._assemble(readable, ARTIFACT), {})}

    for inside, field in planted:
        case = slugged(f"{inside} {field}")
        damaged = split_beside_the_change(tmp_path, case)
        problem = a_number_inside(damaged, kind, inside, field)
        capsys.readouterr()
        file_at_completion(damaged, completion_place(tmp_path, f"{case}-filing"))
        for lines in (printed(capsys), every_path.events_log(damaged)):
            assert lines_naming(lines, name, problem), (inside, field)
            assert could_not_run(lines) == [], (inside, field)
        account = story_inspection.account_for_the_report(damaged, STAGES)
        assert account.problem == "", (inside, field)
        judged = story_inspection.judgement_records(
            story_inspection._assemble(damaged, ARTIFACT), {})
        assert OTHER_SLUG in {one["slug"] for one in judged}, (inside, field)

        later = split_beside_the_change(tmp_path, f"{case}-later")
        a_number_inside(later, kind, inside, field)
        logged = len(fixed.accounting_lines(later))
        capsys.readouterr()
        fixed.account(later, MOVING)
        written = fixed.accounting_lines(later)[logged:]
        assert written, (inside, field)
        assert could_not_run(written + printed(capsys)) == [], (inside, field)

    faulted = the_filing_guard_says_it_could_not_run(tmp_path, monkeypatch,
                                                     capsys)
    with monkeypatch.context() as patched:
        patched.setattr(story_inspection, "_account_after_verdict", failing)
        logged = len(fixed.accounting_lines(faulted))
        fixed.account(faulted, MOVING)
        assert could_not_run(fixed.accounting_lines(faulted)[logged:])
    capsys.readouterr()


# --------------------------------------------------------------------------
# A finding failing the brief schema in any field
# --------------------------------------------------------------------------


#: A value of each kind JSON has. A finding's field is given, in turn, a
#: value of a kind the schema's type for that field refuses.
JSON_VALUES = {"a string": "words", "a number": NOT_A_LIST,
               "a fraction": 0.5, "true": True, "null": None,
               "an array": ["words"], "an object": {"slug": "words"}}


#: The three ways a finding fails the brief schema below: a field it
#: requires left out, a field given a value of a kind its type refuses, and a
#: field given a value outside its list of allowed values.
FIELD_LEFT_OUT = "a required field left out"
FIELD_OF_ANOTHER_KIND = "a field holding another kind of value"
FIELD_OUTSIDE_ITS_LIST = "a field holding a value outside its list"


class Damage(NamedTuple):
    """One way a finding fails the brief schema as loaded: what the damage
    is, the field it fails in, the finding it makes of a conforming one, and
    which of the three ways above it is."""

    label: str
    field: str
    apply: Callable[[dict], dict]
    way: str


def without(field: str) -> Callable[[dict], dict]:
    return lambda found: {key: value for key, value in found.items()
                          if key != field}


def holding(field: str, value) -> Callable[[dict], dict]:
    return lambda found: {**found, field: json.loads(json.dumps(value))}


def refused_by(value, shape: dict) -> bool:
    """Whether the schema validator refuses `value` against `shape` — the
    validator's own reading of a type or a list of allowed values, so no
    rule of either is restated here."""
    return bool(schema_validator.validate(value, shape))


def outside(shape: dict):
    """A value of the type a field's allowed values share that is none of
    them: a word built from every one of them, or a number past the largest,
    whichever the field's own type admits."""
    enum = shape["enum"]
    numbers = [one for one in enum
               if isinstance(one, int) and not isinstance(one, bool)]
    candidates = ["zzz-outside-" + "-".join(str(one) for one in enum)]
    candidates += [max(numbers) + 1] if numbers else []
    typed = {"type": shape["type"]} if "type" in shape else {}
    return next(one for one in candidates
                if refused_by(one, {"enum": enum})
                and not refused_by(one, typed))


def finding_damages(*, every_kind: bool = False) -> list[Damage]:
    """Every way a finding can fail the brief schema as loaded, read off it:
    each field it requires left out; each field it declares given a value of
    a kind that field's type refuses — the first such kind, or every one;
    and each field holding a list of allowed values given a value of its own
    type outside that list. A field the schema gains, loses or retypes moves
    these with no edit here."""
    found = [Damage(f"lacking its {field}", field, without(field),
                    FIELD_LEFT_OUT)
             for field in BRIEF["required"]]
    for field, shape in BRIEF["properties"].items():
        if "type" in shape:
            kinds = [(how, value) for how, value in JSON_VALUES.items()
                     if refused_by(value, {"type": shape["type"]})]
            for how, value in (kinds if every_kind else kinds[:1]):
                found.append(Damage(f"its {field} holding {how}", field,
                                    holding(field, value),
                                    FIELD_OF_ANOTHER_KIND))
        if "enum" in shape:
            found.append(Damage(f"its {field} outside its list", field,
                                holding(field, outside(shape)),
                                FIELD_OUTSIDE_ITS_LIST))
    return found


#: Each such way, with one kind of value for each field's type.
FINDING_DAMAGES = finding_damages()

#: The first of them that leaves the finding's slug as it was, so the
#: finding it leaves out is still named by its slug.
KEEPING_THE_SLUG = next(damage for damage in FINDING_DAMAGES
                        if damage.field != "slug")


def finding_lists(kind: str) -> list[str]:
    """The lists of a record of `kind` whose entries are held to the brief
    schema, read off the kind's declaration."""
    return [inside for inside, judge in KINDS[kind].judges.items()
            if judge == story_inspection.FINDING]


#: Every saying of what an entry left out of a record that reads cost, read
#: off the module that declares them.
COSTS = tuple(value for name, value in vars(story_inspection).items()
              if name.startswith("COST_") and isinstance(value, str))


def cost_said(clause: str, named: str) -> str:
    """What `clause` says the entry it names as `named` cost: the first
    saying of a cost after that name, or "" where it names the entry with
    none after it, or does not name it."""
    if named not in clause:
        return ""
    at = clause.index(named) + len(named)
    said = [(clause.find(cost, at), cost) for cost in COSTS
            if clause.find(cost, at) >= 0]
    return min(said)[1] if said else ""


def unfiled_counted(lines) -> list[int]:
    """What each completion line among `lines` counts apart as findings left
    that could not be filed."""
    return [int(count) for line in lines
            for count in UNFILED_COUNT.findall(line)]


#: The finding each record of the split attempt holds that the filing files
#: from it, and what the filing's line says that finding cost where it is
#: left out of a record that reads: the routed finding its verdict declined
#: could not be filed, and the finding about a file beside the change is not
#: filed.
FILED_FROM = {
    "the findings record": (OTHER_SLUG, story_inspection.COST_UNFILED),
    "the held record": (HELD["slug"], story_inspection.COST_BESIDE),
}


def filed_by(filings, run_dir: Path, place: Place) -> list[str]:
    """The slugs the filing at completion over `run_dir` hands
    `inspection.file_findings`, in the one call it makes."""
    before = len(filings)
    file_at_completion(run_dir, place)
    [offered] = filings[before:]
    return offered


def judged_slugs(run_dir: Path) -> set[str]:
    """The slugs the judgement records derived over the run directory's
    assembly keep a record of."""
    return {one["slug"] for one in story_inspection.judgement_records(
        story_inspection._assemble(run_dir, ARTIFACT), {})}


def entry_replaced(run_dir: Path, kind: str, inside: str, index: int,
                   entry) -> story_inspection.LeftOut:
    """Put `entry` in place of the entry at `index` of `inside`, in the first
    attempt's record of `kind`, answering the one entry the one reading then
    leaves out — of a record that still reads, holding every other entry of
    that list as it was written."""
    of = KINDS[kind]
    path = run_dir / of.name(FIRST)
    record = json.loads(path.read_text(encoding="utf-8"))
    beside = [one for place, one in enumerate(record[inside]) if place != index]
    record[inside][index] = entry
    path.write_text(json.dumps(record), encoding="utf-8")
    reading = of.read(run_dir, ARTIFACT, FIRST)
    assert reading.record is not None and not reading.unreadable
    assert reading.record[inside] == beside
    [left] = reading.left_out
    assert left.field == inside
    return left


@pytest.mark.parametrize("kind", [kind for kind, of in KINDS.items()
                                  if of.judges])
def test_a_finding_lacking_or_mistyping_a_field_is_left_out_of_its_record_and_costs_only_itself(
        tmp_path, monkeypatch, capsys, filings, kind):
    """A split attempt's findings record and held record, the finding the
    filing files from each — the declined routed finding, and the finding
    about a file beside the change — failing the brief schema as loaded each
    way it can in a field other than its slug: each field the schema
    requires left out, each field it declares given a value of a kind that
    field's type refuses, and each field with a list of allowed values given
    one outside it. The slug's own failures are the next test's.

    Each time the record still reads, and that finding alone is left out of
    it, named by its slug, with a problem naming the field. The filing at
    completion files everything else the readable run files. It says once,
    on stderr and in events.log, in a line naming the record and that
    problem, what the finding cost: the declined finding could not be filed,
    and the finding beside the change is not filed. Nothing says the filing
    could not run. Of the findings record, the completion line counts the
    declined finding apart as one the filing could not file, and the
    completion report's account names it among those. The account carries no
    problem, and the judgement records keep the findings the readable run's
    keep.

    The controls: the readable record, which the filing files the finding
    from and says nothing naming, whose completion line counts nothing apart
    and whose account names nothing unfiled; and the same split attempt with
    the assembly made to raise, where the same checks find the guard saying
    it could not run and the account carrying a problem.
    """
    damages = [damage for damage in FINDING_DAMAGES if damage.field != "slug"]
    assert damages
    each_damage_costs_only_itself(tmp_path, capsys, filings, kind, damages)
    the_filing_guard_says_it_could_not_run(tmp_path, monkeypatch, capsys)
    capsys.readouterr()


@pytest.mark.parametrize("kind", [kind for kind, of in KINDS.items()
                                  if of.judges])
def test_a_finding_whose_slug_is_what_failed_is_named_by_its_position_and_still_costs_only_itself(
        tmp_path, monkeypatch, capsys, filings, kind):
    """The same split attempt's findings record and held record, the same
    finding of each failing the brief schema in its slug: the slug left out,
    and given a value of a kind the slug's type refuses.

    The record still reads, and that finding alone is left out of it, named
    by its position, with a problem naming the slug. Everything else is
    filed as the readable run files it, and the filing's line names the
    record and that problem once on stderr and once in events.log. Of the
    held record, the line says the finding beside the change is not filed.
    Of the findings record, the finding its verdict declined is still one
    whose entry was left out and whose decisions record names it left: the
    line names it by the slug that record holds; the completion line counts
    it apart as one the filing could not file; the completion report's
    account names it among those; and the judgement log keeps it, as it keeps
    every finding the readable run's keeps.

    The controls are the test above's: the readable record, said nothing of,
    counting and naming nothing unfiled; and the assembly made to raise.
    """
    damages = [damage for damage in FINDING_DAMAGES if damage.field == "slug"]
    assert damages
    each_damage_costs_only_itself(tmp_path, capsys, filings, kind, damages)
    the_filing_guard_says_it_could_not_run(tmp_path, monkeypatch, capsys)
    capsys.readouterr()


def each_damage_costs_only_itself(tmp_path: Path, capsys, filings, kind: str,
                                  damages) -> None:
    """The readable split attempt, filed and said nothing of, and beside it
    the same attempt with the finding `FILED_FROM` names for `kind` damaged
    each of `damages`' ways, each filed as the two tests above say."""
    of = KINDS[kind]
    name = of.name(FIRST)
    slug, cost = FILED_FROM[kind]
    unfiled = [slug] if cost == story_inspection.COST_UNFILED else []

    readable = split_beside_the_change(tmp_path, "readable")
    assert of.read(readable, ARTIFACT, FIRST).left_out == ()
    capsys.readouterr()
    offered = filed_by(filings, readable,
                       completion_place(tmp_path, "readable-filing"))
    assert slug in offered
    said = printed(capsys) + every_path.events_log(readable)
    assert lines_naming(said, name) == []
    assert could_not_run(said) == []
    assert unfiled_counted(every_path.events_log(readable)) == []
    account = story_inspection.account_for_the_report(readable, STAGES)
    assert account.problem == ""
    assert [one.slug for one in account.unfiled] == []
    judged_readable = judged_slugs(readable)
    assert judged_readable
    record = json.loads((readable / name).read_text(encoding="utf-8"))

    cases = 0
    for inside in finding_lists(kind):
        [index] = [place for place, one in enumerate(record[inside])
                   if isinstance(one, dict) and one.get("slug") == slug]
        entry = record[inside][index]
        for damage in damages:
            damaged_entry = damage.apply(entry)
            case = slugged(f"{inside} {damage.label}")
            damaged = split_beside_the_change(tmp_path, case)
            left = entry_replaced(damaged, kind, inside, index, damaged_entry)
            assert damage.field in left.problem, damage.label
            still = damaged_entry.get("slug")
            if isinstance(still, str) and still.strip():
                assert left.slug == still == slug, damage.label
            else:
                assert left.slug == "", damage.label
                assert re.search(rf"\b{left.position}\b", left.named), \
                    damage.label

            capsys.readouterr()
            now = filed_by(filings, damaged,
                           completion_place(tmp_path, f"{case}-filing"))
            assert sorted(now) == sorted(one for one in offered
                                         if one != slug), damage.label
            for lines in (printed(capsys), every_path.events_log(damaged)):
                [line] = lines_naming(lines, name, left.problem)
                if left.slug or not unfiled:
                    assert cost_said(clause_naming(line, name),
                                     left.named) == cost, damage.label
                else:
                    # The entry can no longer be told by its slug, but its
                    # decisions record still names the finding left, whose
                    # text is not at hand: the line names it all the same.
                    assert slug in line, damage.label
                assert could_not_run(lines) == [], damage.label
            assert unfiled_counted(every_path.events_log(damaged)) == \
                ([len(unfiled)] if unfiled else []), damage.label
            account = story_inspection.account_for_the_report(damaged, STAGES)
            assert account.problem == "", damage.label
            assert [one.slug for one in account.unfiled] == unfiled, \
                damage.label
            assert judged_slugs(damaged) == judged_readable, damage.label
            cases += 1
    assert cases


# --------------------------------------------------------------------------
# The filing at completion, at the end of a whole run
# --------------------------------------------------------------------------


def test_the_filing_says_once_what_a_held_record_it_cannot_read_cost_and_nothing_of_a_missing_one(
        tmp_path, monkeypatch, capsys):
    """The decisions module's whole run, whose inspection held a finding about
    a file beside the change, with the held record damaged each way a record
    can be, or taken away, once the last verdict is accounted.

    Damaged, the run says so once on stderr and once in events.log, in a line
    naming the record and what was wrong with it, whose clause says what it
    held about files beside the change is not filed and the area suggestions
    it carried are not read. Damaged or missing, everything else the run left
    is filed as the readable run files it, the completion report's account
    sends the same findings to the backlog but for the held one, and the
    judgement log keeps the same records. Missing, nothing names the record.

    The control is the readable run, which files the held finding and says
    nothing naming the record; every record of that run reads.
    """
    readable = whole_run(tmp_path, "held-readable")
    readable_printed = printed(capsys)
    beside = HELD["slug"]
    assert beside in kept.filed(readable)
    for lines in (readable.messages, readable_printed):
        assert lines_naming(lines, HELD_RECORD) == []
    for of in KINDS.values():
        assert of.read(readable.run_dir, ARTIFACT, FIRST).record is not None
    filed_but_beside = sorted(set(kept.filed(readable)) - {beside})
    backlog_but_beside = {slug: ground for slug, ground in decisions.account_of(
        readable)["backlog"].items() if slug != beside}
    judged_readable = judgements.judged_aside_from_when(readable)
    assert backlog_but_beside and judged_readable

    for how in (*DAMAGES, MISSING):
        with damaged_after_the_last_verdict(
                monkeypatch, len(SETTLING),
                (at(HELD_RECORD), done_to(how, HELD_LIST_FIELDS))) as made:
            run = whole_run(tmp_path, f"held-{slugged(how)}")
        run_printed = printed(capsys)
        assert len(made) == len(SETTLING), how

        assert kept.filed(run) == filed_but_beside, how
        assert decisions.account_of(run)["backlog"] == backlog_but_beside, how
        assert judgements.judged_aside_from_when(run) == judged_readable, how
        assert inspected.filed_events(run), how

        reading = story_inspection.read_held(run.run_dir, ARTIFACT, FIRST)
        if how == MISSING:
            assert reading.absent
            for lines in (run.messages, run_printed):
                assert lines_naming(lines, HELD_RECORD) == []
            continue
        assert reading.unreadable, how
        for lines in (run.messages, run_printed):
            [line] = lines_naming(lines, HELD_RECORD, reading.problem)
            clause = clause_naming(line, HELD_RECORD)
            assert BESIDE_THE_CHANGE in clause, how
            assert AREA_SUGGESTIONS in clause, how


def test_the_filing_names_each_left_finding_a_findings_record_it_cannot_read_cost_and_counts_reports_and_keeps_it_apart(
        tmp_path, monkeypatch, capsys):
    """The decisions module's whole run — one routed finding corrected, one
    declined with a reason, one dropped as not worth filing — with the
    findings record damaged each way a record can be, or taken away, once
    the last verdict is accounted.

    The run says so once on stderr and once in events.log, in a line naming
    the record and saying whether it is missing or what was wrong with it,
    whose clause names the declined finding as one its verifications left
    that could not be filed because its text could not be read, and names
    neither the dropped finding nor the corrected one so; it names the
    dropped finding as a drop the judgement log keeps without the finding's
    own words. Everything else is filed as the readable run files it. The
    completion line counts, as left by the verdict, what that verdict's
    accounting event counted, and counts apart the findings it names as
    unable to be filed. The completion report names that finding in a sentence of
    its own, with the verification's reason, and not among the findings sent
    to the backlog; the dropped finding is still named as discarded, and the
    filing still counts it dropped. The judgement log keeps a record of the
    unfiled finding, judged left to be filed with the verification's words
    and no finding as written, and keeps the drop without its words.

    The control is the readable run: it files the declined finding, says
    nothing naming the record, carries no count of findings it could not
    file, renders no sentence for them, names the declined finding among the
    findings sent to the backlog, and keeps the drop with the finding as
    written.
    """
    readable = whole_run(tmp_path, "findings-readable")
    readable_printed = printed(capsys)
    for lines in (readable.messages, readable_printed):
        assert lines_naming(lines, FINDINGS_RECORD) == []
    line, attempt, left = every_path.completion_line(readable)
    assert left == every_path.left_by_each_verdict(readable)[attempt]
    assert left > 0
    assert UNFILED_COUNT.findall(line) == []
    account = decisions.account_of(readable)
    assert account[UNFILED] == {}
    assert account["backlog"][DECLINED["slug"]] == DECLINE_REASON
    judged_readable = judgements.judged(readable)
    assert judged_readable[DROPPED["slug"]][FINDING_AS_WRITTEN] == DROPPED
    [readable_filing] = inspected.filed_events(readable)
    assert DECLINED["slug"] in kept.filed(readable)
    filed_but_declined = sorted(set(kept.filed(readable)) - {DECLINED["slug"]})

    for how in (*DAMAGES, MISSING):
        with damaged_after_the_last_verdict(
                monkeypatch, len(SETTLING),
                (at(FINDINGS_RECORD), done_to(how, FINDINGS_LIST_FIELDS))) as made:
            run = whole_run(tmp_path, f"findings-{slugged(how)}")
        run_printed = printed(capsys)
        assert len(made) == len(SETTLING), how
        state = story_inspection.read_findings(run.run_dir, ARTIFACT, FIRST).state
        assert state, how

        assert kept.filed(run) == filed_but_declined, how
        for lines in (run.messages, run_printed):
            [said] = lines_naming(lines, FINDINGS_RECORD, state)
            clause = clause_naming(said, FINDINGS_RECORD)
            unfiled_slugs = unfiled_named(clause)
            assert unfiled_slugs == [DECLINED["slug"]], how
            assert wordless_named(clause) == [DROPPED["slug"]], how
            assert CORRECTED["slug"] not in clause, how

        line, attempt_now, left_now = every_path.completion_line(run)
        assert (attempt_now, left_now) == (attempt, left), how
        assert left_now == every_path.left_by_each_verdict(run)[attempt_now], how
        assert [int(count) for count in UNFILED_COUNT.findall(line)] == \
            [len(unfiled_slugs)], how
        [filing] = inspected.filed_events(run)
        assert filing["dropped"] == readable_filing["dropped"], how

        account = decisions.account_of(run)
        assert account[UNFILED] == {DECLINED["slug"]: DECLINE_REASON}, how
        assert DECLINED["slug"] not in account["backlog"], how
        assert account["discarded"] == {DROPPED["slug"]: DROP_WORDS}, how

        judged = judgements.judged(run)
        unfiled = judged[DECLINED["slug"]]
        assert unfiled[JUDGEMENT] == LEFT_TO_BE_FILED, how
        assert unfiled[JUDGEMENT_WORDS] == DECLINE_REASON, how
        assert FINDING_AS_WRITTEN not in unfiled, how
        drop = judged[DROPPED["slug"]]
        assert drop[JUDGEMENT] == judged_readable[DROPPED["slug"]][JUDGEMENT], how
        assert drop[JUDGEMENT_WORDS] == \
            judged_readable[DROPPED["slug"]][JUDGEMENT_WORDS], how
        assert FINDING_AS_WRITTEN not in drop, how


#: The report module's run that spends both its pass allowances: the first
#: verdict asks for one routed finding to be corrected; the verdict that pass
#: returns to asks for it again and for another to be repaired, so the spent
#: correction allowance abandons the first while the repair goes back without
#: it; and the verdict the repair returns to asks for the repair again, so the
#: spent repair allowance abandons the second.
ABANDONED_FOUND = [reported.FOR_CORRECTION, reported.FOR_REPAIR]
ASKING_FOR_BOTH = reported.passing(
    correctable=[reported.correcting(reported.FOR_CORRECTION)],
    repairable=[reported.repairing_entry(reported.FOR_REPAIR)])
ABANDONING = [reported.passing(
                  correctable=[reported.correcting(reported.FOR_CORRECTION)]),
              ASKING_FOR_BOTH,
              reported.passing(
                  repairable=[reported.repairing_entry(reported.FOR_REPAIR)])]


def both_abandoned(tmp_path: Path, name: str) -> inspected.Run:
    """The report module's run above, under a target and harness of its own
    built from that module's workflow, which completed."""
    harness = inspected.materialize(reported.WORKFLOW, tmp_path / f"{name}-harness",
                                    rules=filed_once.RULES)
    target = inspected.build_target(tmp_path / f"{name}-target",
                                    workflow=reported.WORKFLOW["name"])
    run = inspected.drive(
        target, harness, tmp_path,
        findings=[decisions.copied(one) for one in ABANDONED_FOUND],
        verdicts=[decisions.copied(one) for one in ABANDONING], name=name)
    assert run.code == 0, run.messages
    assert run.state["status"] == "completed"
    return run


@contextlib.contextmanager
def accountings_counted(monkeypatch):
    """The accountings a run makes, counted and left as they are, so a
    damaged twin of the run can be damaged once it has made as many."""
    with damaged_after_the_last_verdict(monkeypatch, 0) as made:
        yield made


def test_an_abandoned_finding_the_filing_cannot_file_keeps_its_judgement_and_is_named_apart(
        tmp_path, monkeypatch, capsys):
    """The run whose spent pass allowances abandon both of its routed
    findings, with its findings record damaged, or taken away, once its last
    accounting is made.

    Each abandoned finding's judgement record carries the judgement and the
    words the readable run's record of it carries — abandoned and left to be
    filed, in the words recorded for the allowance that ran out. The
    completion report names each in the sentence for the findings the
    filing could not file, with those same words as its ground, and neither
    among the findings sent to the backlog nor among those abandoned and
    sent with them; and nothing is filed.

    The control is the readable run: the same reading of its report finds
    both named among the abandoned, with those words, and the same reading of
    its queue finds both filed. Its report renders no sentence for findings
    the filing could not file, and the damaged runs, whose report the same
    reading finds rendering one, are the control for that.
    """
    with accountings_counted(monkeypatch) as made:
        readable = both_abandoned(tmp_path, "abandoned-readable")
    capsys.readouterr()
    abandoned = slugs(*ABANDONED_FOUND)
    recorded = story_inspection.read_decisions(readable.run_dir, ARTIFACT, FIRST)
    assert sorted(recorded.record["abandoned_slugs"]) == abandoned
    judged_readable = judgements.judged(readable)
    for slug in abandoned:
        assert judged_readable[slug][JUDGEMENT] == \
            story_inspection.ABANDONED_AND_LEFT_TO_BE_FILED, slug
    readable_account = decisions.account_of(readable)
    assert sorted(readable_account["abandoned"]) == abandoned
    assert readable_account[UNFILED] == {}
    assert reported.CLAUSES[UNFILED] not in reported.report_of(readable)
    assert kept.filed(readable) == abandoned

    for how in ("text that does not parse", MISSING):
        with damaged_after_the_last_verdict(
                monkeypatch, len(made),
                (at(FINDINGS_RECORD), done_to(how, FINDINGS_LIST_FIELDS))) as now:
            run = both_abandoned(tmp_path, f"abandoned-{slugged(how)}")
        capsys.readouterr()
        assert len(now) == len(made), how
        assert story_inspection.read_findings(run.run_dir, ARTIFACT, FIRST).state, how

        judged = judgements.judged(run)
        for slug in abandoned:
            for key in (JUDGEMENT, JUDGEMENT_WORDS):
                assert judged[slug][key] == judged_readable[slug][key], (how, slug, key)
        account = decisions.account_of(run)
        assert account[UNFILED] == readable_account["abandoned"], how
        for clause in ("backlog", "abandoned"):
            for slug in abandoned:
                assert slug not in account[clause], (how, clause, slug)
        assert kept.filed(run) == [], how


#: A retried run's two attempts: the first drops a routed finding as not worth
#: filing and fails into a retry; the second routes another and declines it
#: with a reason. The filing reads every attempt, and the first attempt's
#: findings record holds nothing left to be filed: only the drop's finding as
#: written.
DROPPED_FIRST = kept.about_the_change(
    "zzz-cost-dropped-on-the-first-attempt",
    "MARKER-COST-FIRST-DROP a stray comma in a comment")
LEFT_LAST = kept.about_the_change(
    "zzz-cost-left-on-the-last-attempt",
    "MARKER-COST-LAST-LEFT the fix needs a choice the plan leaves open")
RETRIED_READINGS = [[DROPPED_FIRST], [LEFT_LAST]]
RETRIED_VERDICTS = [
    judgements.failing(decline=[declining(DROPPED_FIRST["slug"],
                                          reason=decisions.DROP_REASON,
                                          small=DROP_WORDS)]),
    verdict(decline=[declining(LEFT_LAST["slug"], reason=DECLINE_REASON)]),
]
FIRST_FINDINGS_RECORD = story_inspection.findings_artifact_file(ARTIFACT, 1)


def test_a_drop_whose_findings_record_cannot_be_read_is_still_a_drop_and_the_filing_says_its_record_has_no_words(
        tmp_path, monkeypatch, capsys):
    """The retried run, with the first attempt's findings record — an
    attempt whose one routed finding a verdict dropped — damaged or taken
    away once the last verdict is accounted.

    The drop is still a drop: the completion report names it among the
    findings discarded as not worth filing as the readable run does, the
    filing counts it dropped as the readable run does, and the run files
    what the readable run files. Its judgement record keeps the drop's
    judgement and words, without the finding as written; and the filing's
    line names the record, saying whether it is missing or what was wrong
    with it, and that the judgement log keeps that drop without the
    finding's own words — and names no finding it could not file, since
    nothing that attempt's verifications left is to be filed.

    The control is the readable run, whose judgement record of the same drop
    carries the finding as written, and which says nothing naming the
    record.
    """
    readable = judgements.run_across(tmp_path, "drop-readable", RETRIED_READINGS,
                                     RETRIED_VERDICTS)
    readable_printed = printed(capsys)
    assert readable.state["retry_count"] == len(RETRIED_VERDICTS) - 1
    dropped = DROPPED_FIRST["slug"]
    judged_readable = judgements.judged(readable)[dropped]
    assert judged_readable[FINDING_AS_WRITTEN] == DROPPED_FIRST
    discarded = decisions.account_of(readable)["discarded"]
    assert dropped in discarded
    [readable_filing] = inspected.filed_events(readable)
    for lines in (readable.messages, readable_printed):
        assert lines_naming(lines, FIRST_FINDINGS_RECORD) == []

    for how in ("text that does not parse", MISSING):
        with damaged_after_the_last_verdict(
                monkeypatch, len(RETRIED_VERDICTS),
                (at(FIRST_FINDINGS_RECORD),
                 done_to(how, FINDINGS_LIST_FIELDS))) as made:
            run = judgements.run_across(tmp_path, f"drop-{slugged(how)}",
                                        RETRIED_READINGS, RETRIED_VERDICTS)
        run_printed = printed(capsys)
        assert len(made) == len(RETRIED_VERDICTS), how
        state = story_inspection.read_findings(run.run_dir, ARTIFACT, 1).state
        assert state, how

        assert kept.filed(run) == kept.filed(readable), how
        assert decisions.account_of(run)["discarded"] == discarded, how
        [filing] = inspected.filed_events(run)
        assert filing["dropped"] == readable_filing["dropped"], how
        record = judgements.judged(run)[dropped]
        assert record[JUDGEMENT] == judged_readable[JUDGEMENT], how
        assert record[JUDGEMENT_WORDS] == judged_readable[JUDGEMENT_WORDS], how
        assert FINDING_AS_WRITTEN not in record, how
        for lines in (run.messages, run_printed):
            [said] = lines_naming(lines, FIRST_FINDINGS_RECORD, state)
            clause = clause_naming(said, FIRST_FINDINGS_RECORD)
            assert wordless_named(clause) == [dropped], how
            assert unfiled_named(clause) == [], how


# --------------------------------------------------------------------------
# An earlier entry of a resumed run
# --------------------------------------------------------------------------


def beside_the_change(slug: str, marker: str) -> dict:
    return {**inspected.finding(slug, [inspected.SIBLING_FILE], marker),
            "workflow": fixed.WORKFLOW_NAME}


#: The stretch that escalates: its inspection routes three findings and holds
#: one about a file beside the change, and its one verdict drops one routed
#: finding as not worth filing and fails with no retry left, leaving the other
#: two. The stretch after the resume routes one of those two again, with one
#: of its own, and holds one more; its first verdict corrects the earlier
#: stretch's finding and declines its own with a reason.
EARLIER_LEFT = kept.about_the_change(
    "zzz-cost-earlier-left", "MARKER-COST-EARLIER-LEFT the helper misses a case")
EARLIER_REPAIRED = kept.about_the_change(
    "zzz-cost-earlier-repaired-later",
    "MARKER-COST-EARLIER-REPAIRED the docstring is stale")
EARLIER_DROPPED = kept.about_the_change(
    "zzz-cost-earlier-dropped", "MARKER-COST-EARLIER-DROPPED a stray comma")
EARLIER_BESIDE = beside_the_change(
    "zzz-cost-earlier-beside", "MARKER-COST-EARLIER-BESIDE the neighbour")
LATER_LEFT = kept.about_the_change(
    "zzz-cost-later-left", "MARKER-COST-LATER-LEFT the fix needs a choice")
LATER_BESIDE = beside_the_change(
    "zzz-cost-later-beside", "MARKER-COST-LATER-BESIDE the other neighbour")

STOPPED_READING = [EARLIER_LEFT, EARLIER_REPAIRED, EARLIER_DROPPED, EARLIER_BESIDE]
STOPPED_VERDICTS = [judgements.failing(decline=[declining(
    EARLIER_DROPPED["slug"], reason=decisions.DROP_REASON, small=DROP_WORDS)])]
RESUMED_READING = [EARLIER_REPAIRED, LATER_LEFT, LATER_BESIDE]
RESUMED_VERDICTS = [
    verdict(correct=[correction_of(EARLIER_REPAIRED)],
            decline=[declining(LATER_LEFT["slug"], reason=DECLINE_REASON)]),
    PASS,
]


def stopped_and_resumed(tmp_path: Path, monkeypatch, name: str, *damage):
    """The stretch that escalates and the stretch that completes after its
    resume — the every-path module's target, harness and driver under a
    retry ceiling of none — with `damage` applied once the resumed stretch's
    last verdict is accounted."""
    target, harness = every_path.fresh(tmp_path, name, max_retries=0)
    stopped = every_path.drive(target, harness, tmp_path,
                               per_attempt=[STOPPED_READING],
                               verdicts=STOPPED_VERDICTS, name=f"{name}-stopped")
    assert stopped.state["status"] == "escalated", stopped.messages
    filed_once.ready_to_resume(stopped, f"MARKER-RESUMED {name}")
    with damaged_after_the_last_verdict(monkeypatch, len(RESUMED_VERDICTS),
                                        *damage) as made:
        resumed = every_path.drive(target, harness, tmp_path,
                                   per_attempt=[RESUMED_READING],
                                   verdicts=RESUMED_VERDICTS,
                                   name=f"{name}-resumed")
    assert len(made) == len(RESUMED_VERDICTS)
    assert resumed.code == 0, resumed.messages
    assert resumed.state["status"] == "completed"
    assert resumed.state["resume_count"] == 1
    return resumed


def test_an_earlier_entrys_records_are_read_from_its_own_directory_and_every_record_is_named_in_one_line(
        tmp_path, monkeypatch, capsys):
    """A run that escalated and was resumed, driven with every record
    readable; with the earlier entry's findings and held records damaged and
    the current entry's held record damaged too; and with the earlier entry's
    decisions record holding a number in place of a list.

    With the records lost, one line on stderr and one in events.log name
    every record the filing could not read, the earlier entry's by their
    path from the run directory, each with what was wrong with it. Of the
    earlier findings record it names the finding that entry left as one that
    could not be filed — and not the one the later entry repaired, nor the
    one that entry dropped, which it names as a drop kept without the
    finding's own words; of each held record, that what it held about files
    beside the change is not filed. Only the later entry's own finding is
    filed. The report names the unfiled finding in its own sentence, the
    repaired one as repaired and the dropped one as discarded, and the
    judgement log keeps the unfiled finding and the drop without the finding
    as written.

    With the earlier decisions record unreadable, the earlier entry's routed
    findings are filed with the ground saying why — but not the one the
    later entry repaired — and one line names that record and what was wrong
    with it.

    The control is the readable run: it files what each entry left, names
    the repaired finding as repaired, keeps the drop with the finding as
    written, and says of none of the records that it cannot be read. The
    resume's own line, which lists the names of the records it archived,
    is said by every resumed run and says nothing of whether they read.
    """
    readable = stopped_and_resumed(tmp_path, monkeypatch, "resumed-readable")
    readable_printed = printed(capsys)
    lost = stopped_and_resumed(
        tmp_path, monkeypatch, "resumed-records-lost",
        (in_the_earlier_entry(FINDINGS_RECORD),
         done_to("text that does not parse", FINDINGS_LIST_FIELDS)),
        (in_the_earlier_entry(HELD_RECORD),
         done_to("a JSON value that is not a record", HELD_LIST_FIELDS)),
        (at(HELD_RECORD), done_to("a list field holding a number",
                                  HELD_LIST_FIELDS)))
    lost_printed = printed(capsys)
    undecided = stopped_and_resumed(
        tmp_path, monkeypatch, "resumed-undecided",
        (in_the_earlier_entry(DECISIONS_RECORD),
         done_to("a list field holding a number", ACCOUNTING_LIST_FIELDS)))
    undecided_printed = printed(capsys)

    earlier_dir = in_the_earlier_entry("")(lost.run_dir)
    earlier_findings = earlier_name(lost, FINDINGS_RECORD)
    readings = {
        earlier_findings: story_inspection.read_findings(earlier_dir, ARTIFACT, 1),
        earlier_name(lost, HELD_RECORD): story_inspection.read_held(
            earlier_dir, ARTIFACT, 1),
        HELD_RECORD: story_inspection.read_held(lost.run_dir, ARTIFACT, FIRST),
    }
    for record, reading in readings.items():
        assert reading.unreadable, record
    # How what is said of a record that cannot be read opens, read off the
    # readings rather than written here: what a reading says of it, less
    # what was wrong with it.
    [opening] = {reading.state.removesuffix(reading.problem)
                 for reading in readings.values()}
    assert opening

    assert kept.filed(readable) == slugs(EARLIER_LEFT, EARLIER_BESIDE,
                                         LATER_LEFT, LATER_BESIDE)
    every_record = [earlier_name(readable, name) for name in
                    (FINDINGS_RECORD, HELD_RECORD, DECISIONS_RECORD)] + [HELD_RECORD]
    for lines in (readable.messages, readable_printed):
        for record in every_record:
            assert lines_naming(lines, record, opening) == [], record
    assert EARLIER_REPAIRED["slug"] in decisions.account_of(readable)["repaired"]
    assert judgements.judged(readable)[EARLIER_DROPPED["slug"]][
        FINDING_AS_WRITTEN] == EARLIER_DROPPED

    assert kept.filed(lost) == slugs(LATER_LEFT)
    for lines in (lost.messages, lost_printed):
        [line] = [one for one in lines if opening in one and any(
            names_record(one, record) for record in readings)]
        for record, reading in readings.items():
            assert reading.problem in clause_naming(line, record), record
        clause = clause_naming(line, earlier_findings)
        assert unfiled_named(clause) == [EARLIER_LEFT["slug"]]
        assert wordless_named(clause) == [EARLIER_DROPPED["slug"]]
        assert EARLIER_REPAIRED["slug"] not in clause
        for record in (earlier_name(lost, HELD_RECORD), HELD_RECORD):
            assert BESIDE_THE_CHANGE in clause_naming(line, record), record
    account = decisions.account_of(lost)
    assert list(account[UNFILED]) == [EARLIER_LEFT["slug"]]
    assert EARLIER_LEFT["slug"] not in account["backlog"]
    assert EARLIER_REPAIRED["slug"] in account["repaired"]
    assert list(account["discarded"]) == [EARLIER_DROPPED["slug"]]
    judged = judgements.judged(lost)
    assert judged[EARLIER_LEFT["slug"]][JUDGEMENT] == LEFT_TO_BE_FILED
    assert FINDING_AS_WRITTEN not in judged[EARLIER_LEFT["slug"]]
    assert FINDING_AS_WRITTEN not in judged[EARLIER_DROPPED["slug"]]

    reading = story_inspection.read_decisions(
        in_the_earlier_entry("")(undecided.run_dir), ARTIFACT, 1)
    assert reading.unreadable
    assert kept.filed(undecided) == slugs(
        EARLIER_LEFT, EARLIER_DROPPED, EARLIER_BESIDE, LATER_LEFT, LATER_BESIDE)
    for found in (EARLIER_LEFT, EARLIER_DROPPED):
        assert UNREADABLE_GROUND in decisions.closing(undecided, found)
    for lines in (undecided.messages, undecided_printed):
        [line] = lines_naming(lines, earlier_name(undecided, DECISIONS_RECORD),
                              reading.problem)


#: What the filing's line says of a findings record it could not read whose
#: left findings were filed from another entry's record instead, opening the
#: list of their slugs; and what it says where a verdict's drop or a later
#: entry's repair accounts for every finding the record's attempt left.
#: Checks of what a text states.
FILED_ELSEWHERE_LEAD = "were filed from another entry's record: "
DROPPED_OR_REPAIRED = "since a verdict dropped or a later entry repaired each"


def filed_elsewhere_named(clause: str) -> list[str]:
    """The findings a findings record's clause names as left and filed from
    another entry's record; none where it names none."""
    return listed_after(clause, FILED_ELSEWHERE_LEAD, ", and ")


#: What one entry's one verdict makes of the finding routed to it: the
#: routed finding declined with a reason, or dropped as not worth filing, or
#: the other routed finding declined.
DECLINING_OTHER = verdict(decline=[declining(OTHER_SLUG, reason=DECLINE_REASON)])
DROPPING_OTHER = verdict(decline=[declining(
    OTHER_SLUG, reason=decisions.DROP_REASON, small=DROP_WORDS)])
DECLINING_FOUND = verdict(decline=[declining(SLUG, reason=DECLINE_REASON)])


def two_entries(tmp_path: Path, name: str, earlier, later) -> Path:
    """A run directory holding the entry a resume moved aside, located
    through the coordinator's own function, and the current entry after it.
    Each of `earlier` and `later` is the findings that entry's one attempt's
    inspection routed and the one verdict accounted over them."""
    run_dir = tmp_path / name
    for directory, (routed, verdict_) in (
            (story_coordinator.entry_dir(run_dir, 1), earlier),
            (run_dir, later)):
        directory.mkdir(parents=True, exist_ok=True)
        story_inspection.write_findings(directory, ARTIFACT, FIRST, STORY_ID,
                                        ran=True, findings=list(routed))
        fixed.account(directory, verdict_)
    return run_dir


#: Which entry's findings record is cut off, located from the run directory,
#: and how the cut-off entry and the other are ordered as earlier and later.
CUT = {
    "the earlier entry's": (in_the_earlier_entry(FINDINGS_RECORD),
                            lambda cut, other: (cut, other)),
    "the current entry's": (at(FINDINGS_RECORD),
                            lambda cut, other: (other, cut)),
}


@pytest.mark.parametrize("whose", list(CUT))
def test_a_left_finding_another_entrys_record_files_is_said_to_be_filed_from_there_and_not_dropped_or_repaired(
        tmp_path, capsys, filings, whose):
    """A resumed run whose two entries each routed a finding to one attempt,
    with one entry's findings record — the earlier entry's, or the current
    one's — cut off once both verdicts are accounted.

    Where both entries' verdicts declined the same finding, the filing files
    it once, from the other entry's record; and the clause of its line naming
    the cut-off record names that finding as filed from another entry's
    record, names no finding it could not file, and does not say a verdict
    dropped or a later entry repaired what the attempt left — neither
    happened.

    The controls, each read by the same readings: the same run with the
    newer entry's verdict dropping the finding, which is not filed and whose
    clause gives the drop as the reason and names nothing filed from another
    entry's record; and the same run with the other entry declining another
    finding, whose clause names the cut-off entry's finding as one the filing
    could not file and names nothing filed from another entry's record.
    """
    locate, arrange = CUT[whose]
    left = ([OTHER_FOUND], DECLINING_OTHER)
    situations = {
        "both entries left it": (left, left),
        "the newer entry dropped it": (left, ([OTHER_FOUND], DROPPING_OTHER)),
        "the cut-off entry alone left it": arrange(left,
                                                   ([FOUND], DECLINING_FOUND)),
    }
    said: dict = {}
    offered: dict = {}
    accounts: dict = {}
    for situation, (earlier, later) in situations.items():
        case = slugged(situation)
        run_dir = two_entries(tmp_path, case, earlier, later)
        path = locate(run_dir)
        path.write_bytes(cut_off(path.read_bytes(), FINDINGS_LIST_FIELDS))
        record = path.relative_to(run_dir).as_posix()
        state = story_inspection.read_findings(path.parent, ARTIFACT, FIRST).state
        assert state, situation
        capsys.readouterr()
        before = len(filings)
        file_at_completion(run_dir, completion_place(tmp_path, f"{case}-filing"))
        offered[situation] = [slug for call in filings[before:] for slug in call]
        # The clause naming the record, once on stderr and once in events.log.
        said[situation] = []
        for lines in (printed(capsys), every_path.events_log(run_dir)):
            [line] = lines_naming(lines, record, state)
            said[situation].append(clause_naming(line, record))
        accounts[situation] = story_inspection.account_for_the_report(
            run_dir, STAGES)

    assert offered["both entries left it"].count(OTHER_SLUG) == 1
    for both in said["both entries left it"]:
        assert filed_elsewhere_named(both) == [OTHER_SLUG]
        assert unfiled_named(both) == []
        assert DROPPED_OR_REPAIRED not in both
    account = accounts["both entries left it"]
    assert OTHER_SLUG in [one.slug for one in account.to_the_backlog]
    assert [one.slug for one in account.unfiled] == []

    assert OTHER_SLUG not in offered["the newer entry dropped it"]
    for dropped in said["the newer entry dropped it"]:
        assert DROPPED_OR_REPAIRED in dropped
        assert filed_elsewhere_named(dropped) == []
        assert unfiled_named(dropped) == []

    assert OTHER_SLUG not in offered["the cut-off entry alone left it"]
    assert SLUG in offered["the cut-off entry alone left it"]
    for alone in said["the cut-off entry alone left it"]:
        assert unfiled_named(alone) == [OTHER_SLUG]
        assert filed_elsewhere_named(alone) == []
        assert DROPPED_OR_REPAIRED not in alone
    assert [one.slug for one in accounts[
        "the cut-off entry alone left it"].unfiled] == [OTHER_SLUG]


# --------------------------------------------------------------------------
# A findings record whose bytes are not text, handed to the judging stage
# --------------------------------------------------------------------------


def test_a_findings_record_whose_bytes_are_not_text_reaches_the_judging_stage_as_the_coordinators_statement_and_stops_nothing(
        tmp_path, monkeypatch):
    """The decisions module's amending run, with a byte that begins no
    character in UTF-8 written into the findings record as each inspection
    writes it, before the stage that judges the attempt is handed it.

    The run is not stopped: it makes the calls the readable run makes, and
    ends with its status, retry count, passes and exit code. On every entry
    of the judging stage — the first, and the verification the correction
    pass returns to — the stage is handed, in place of the record, the
    coordinator's statement that it could not be read, carrying the
    reading's own words for why and nothing of the record's text: not the
    finding the byte stands before. The premise is that the record the run
    kept is one whose text cannot be read; the readable run, handed the same
    finding, is the control for that absence.
    """
    findings = [decisions.CORRECTED, decisions.DECLINED, HELD]
    readable = whole_run(tmp_path, "bytes-readable", findings, decisions.AMENDING)
    slug = decisions.CORRECTED["slug"]
    mark = slug.encode("utf-8")

    real = story_inspection.inspect_before_stage
    marked: list = []

    def then_not_text(run_dir, *args, artifact, attempt, **keywords):
        real(run_dir, *args, artifact=artifact, attempt=attempt, **keywords)
        path = Path(run_dir) / story_inspection.findings_artifact_file(
            artifact, attempt)
        written = path.read_bytes()
        marked.append(mark in written)
        path.write_bytes(written.replace(mark, b"\xff" + mark, 1))

    with monkeypatch.context() as patched:
        patched.setattr(story_inspection, "inspect_before_stage", then_not_text)
        damaged = whole_run(tmp_path, "bytes-damaged", findings,
                            decisions.AMENDING)

    assert marked and all(marked)
    reading = story_inspection.read_findings(damaged.run_dir, ARTIFACT, FIRST)
    assert reading.unreadable
    assert damaged.code == readable.code
    assert damaged.runner.calls == readable.runner.calls
    for key in ("status", "retry_count", "correction_pass_count",
                "repair_pass_count"):
        assert damaged.state[key] == readable.state[key], key

    def handed(prompt: str) -> str:
        """The findings record the judging prompt renders, up to the field
        the templates render after it."""
        return inspected.rendered_findings(prompt).split(
            f"\n{fixed.decided.REPAIR_FIELD}:\n", 1)[0]

    prompts = damaged.runner.prompts[JUDGING]
    assert prompts
    for prompt in prompts:
        statement = handed(prompt)
        assert json.loads(statement) == {
            story_inspection.HANDED_UNREADABLE_FIELD: reading.problem}
        assert slug not in statement
    assert slug in handed(readable.runner.prompts[JUDGING][0])
