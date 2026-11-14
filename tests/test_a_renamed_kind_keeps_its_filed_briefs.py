"""A brief filed under a kind's old name is still recognised after the kind is
renamed, because the list of kinds records the names a kind replaced.

A kind's name is part of the key a brief is filed under, so renaming a kind
gives every brief already filed under the old name a key a new review no
longer works out. This module holds the record that closes that gap, and
every place that asks whether a brief is already filed asking under it:

  * **the record and its checks.** A kind may carry the names it replaced.
    The one list reader answers which names a list accounts for and which
    kind replaced a name, offers no replaced name wherever a current kind is
    offered, and refuses a malformed record naming the list's file — loudly
    at the loader and at every shape filled from the list, and as a refusal
    at hand filing and at the fetch, whose contracts are to raise on nothing.
  * **the identities.** A brief's own identity first, then the same identity
    once per other name, differing in the kind alone; a name given twice, or
    equal to the brief's own kind, adds nothing.
  * **keys where nothing is recorded.** A brief whose kind records no
    replaced name is asked about under the one key the existing derivation
    gives it, and its queue entry is written with no other keys, whichever
    filing path enqueued it.
  * **every already-filed check under a recorded name.** The inspection's
    tracker, landed and queued tiers, and hand filing's tracker and local
    checks, each recognising the same brief filed under the old name.
  * **the reference script's search.** An entry carrying its other keys lands
    on the item filed under one of them, creates nothing and leaves that item
    exactly as filed, in both copies of the script; a match on the entry's
    own key is still followed by the label and board work it always was, and
    no other key is searched; and the entries both filing paths enqueue reach
    the item they already have, end to end. The key marker both searches look
    for is declared once, and the sync branch spells it nowhere itself.
  * **planning and filing by hand.** A brief fetched under a replaced name is
    read as the kind that replaced it, and under a list that does not account
    for that name is refused naming the field, the name, the record to make
    and the list's file; one filed by hand under a replaced name is refused
    naming that kind.
  * **read afresh.** A name recorded between two filings is used by the
    second.

The list every assertion reads is the fixture's, built by the root
`tests/test_the_kinds_a_brief_is_filed_under_are_stated_once.py` provides:
its invented kinds, once with the first recording a coined old name and once
recording nothing. Every key is derived through `outbox.identity_key` over
`story_brief.identity`, the existing derivation, and none is typed here.

Every recognition is paired with its control: the same brief, under the list
that records nothing and an answer reporting no kind, is filed. Every absence
carries the demonstration beside it that the same reading reports what it is
looking for — no label or board call made beside a filing of the same entry
without its other keys, which makes both; no other key searched beside an
entry whose own key found nothing, which searches it; no hashing tool in a
script beside a rendering of one with a hash planted in it, which the same
scan reports; no literal key marker in the sync branch beside a rendering
with one planted in it, which the same reading reports; no replaced name
offered beside the current kinds the same rendering does offer. Nothing here invokes a model or reaches a network: the
inspection goes through the fake runner `tests/test_inspection.py` provides,
and the reference script runs against the stub tracker
`tests/test_filed_query.py` wrote.
"""
from __future__ import annotations

import json
import re

import pytest

import brief_filing
import context_assembler
import filed_query
import inspection
import outbox
import schema_validator
import story_brief

from test_brief_fetch import (
    a_brief as a_fetched_brief,
    fetched,
    refused,
    with_a_brief,
)
from test_filed_query import (
    AN_ENTRY,
    A_REVIEWED_CATEGORY,
    BOTH_SYNC_COPIES,
    FAIL_VARIABLE,
    INSTALLED_SCRIPT,
    ISSUE_LIST_CALL,
    TEMPLATE_SCRIPT,
    TRANSIENT_EXIT,
    a_filed_brief,
    board_environment_for,
    board_items,
    branch_source,
    declared_values,
    file_through_the_reference_sync,
    ledger_state,
    needs_jq,
    run_the_sync,
    stub_tracker,
    sync_to_the_board,
)
from test_inspection import (
    ALREADY_FILED,
    ALREADY_FILED_LOCALLY,
    ALREADY_QUEUED,
    LANDED,
    MIRROR_WORKFLOW,
    PENDING,
    answering_query,
    brief as a_finding,
    configuration,
    inspecting,
    planted,
    target_repository,
    writes,
)
from test_the_assist_agent_files_a_brief import entries, filing, key_of
from test_the_kinds_a_brief_is_filed_under_are_stated_once import (
    EVERY_KIND_KEY,
    DEFECT_KIND_KEY,
    FIELD,
    INVENTED_KINDS,
    INVENTED_NAMES,
    NAME,
    REFERRING,
    VOCABULARY,
    harness_declaring,
    node_at,
    raw_schema,
    references,
    vocabulary_path,
)

#: Where a kind records the names it replaced, and where an entry records its
#: other keys, read off the modules that declare them.
REPLACES = schema_validator.ENTRY_REPLACES
ALIASES = outbox.ALIASES

#: What hand filing says of itself, read off it.
FILED = brief_filing.FILED
MALFORMED = brief_filing.MALFORMED
REPLACED_KIND = brief_filing.REPLACED_KIND
SHAPE_UNREADABLE = brief_filing.SHAPE_UNREADABLE

#: The kind that was renamed, and the coined name it had before. No list this
#: repository ships names either, and no invented kind is called the old name.
RENAMED = INVENTED_NAMES[0]
OLD_NAME = "zzz-the-name-the-first-invented-kind-had"

#: The name it had before that, for a kind renamed twice.
OLDER_NAME = "zzz-the-name-it-had-before-that"


def recording(names, at: int = 0, kinds=INVENTED_KINDS) -> tuple:
    """The invented kinds, with the kind at position `at` recording `names`
    under the record — whatever `names` is, so a malformed record is built
    the same way as a well-formed one."""
    built = [dict(kind) for kind in kinds]
    built[at][REPLACES] = names
    return tuple(built)


@pytest.fixture
def renamed_root(tmp_path):
    """A harness root whose list records the first kind's old name."""
    return harness_declaring(tmp_path, recording([OLD_NAME]),
                             name="records-the-rename")


@pytest.fixture
def unrecorded_root(tmp_path):
    """The same harness root with a list recording nothing."""
    return harness_declaring(tmp_path, INVENTED_KINDS,
                             name="records-nothing")


def filed_before_the_rename(brief: dict, name: str = OLD_NAME) -> dict:
    """The same brief as it was filed while its kind still had `name`."""
    return {**brief, FIELD: name}


def old_key(brief: dict, name: str = OLD_NAME) -> str:
    """The key the same brief was filed under while its kind had `name`."""
    return key_of(filed_before_the_rename(brief, name))


def a_renamed_finding(**overrides) -> dict:
    """A finding of the renamed kind, which the fixture roots both define."""
    return a_finding(**{FIELD: RENAMED, **overrides})


def test_the_two_roots_differ_in_the_record_alone(renamed_root,
                                                  unrecorded_root):
    """What every recognition and control below rests on: both lists declare
    the same kinds in the same order, the one records the old name on the
    renamed kind, the other records nothing, and the old name is no kind."""
    renamed = schema_validator.load_vocabulary(VOCABULARY, renamed_root)
    unrecorded = schema_validator.load_vocabulary(VOCABULARY, unrecorded_root)
    assert [kind[NAME] for kind in renamed] == INVENTED_NAMES
    assert [kind[NAME] for kind in unrecorded] == INVENTED_NAMES
    assert renamed[0][REPLACES] == [OLD_NAME]
    assert not any(REPLACES in kind for kind in unrecorded)
    assert OLD_NAME not in INVENTED_NAMES
    assert old_key(a_renamed_finding()) != key_of(a_renamed_finding())


# ==========================================================================
# The record, and the one reader's answers about it
# ==========================================================================


def test_the_list_says_which_names_it_accounts_for_and_who_replaced_each(
        renamed_root, unrecorded_root):
    """The one answer every filing path asks: the kinds and the names they
    replaced, and which kind replaced a name. The list recording nothing is
    the control, where the old name is accounted for by nothing."""
    assert schema_validator.accounted_names(VOCABULARY, renamed_root) == \
        frozenset(INVENTED_NAMES) | {OLD_NAME}
    assert schema_validator.replacing_kind(
        OLD_NAME, VOCABULARY, renamed_root) == RENAMED
    assert schema_validator.replaced_names(
        RENAMED, VOCABULARY, renamed_root) == (OLD_NAME,)

    assert schema_validator.accounted_names(VOCABULARY, unrecorded_root) == \
        frozenset(INVENTED_NAMES)
    assert schema_validator.replacing_kind(
        OLD_NAME, VOCABULARY, unrecorded_root) == ""
    assert schema_validator.replaced_names(
        RENAMED, VOCABULARY, unrecorded_root) == ()


def test_a_kind_renamed_twice_is_recognised_under_both_names_it_had(tmp_path):
    """A kind renamed again keeps the name it already replaced and adds the
    one it had, and a brief of it is asked about under both."""
    root = harness_declaring(tmp_path, recording([OLDER_NAME, OLD_NAME]),
                             name="renamed-twice")
    kinds = story_brief.kind_list(root)
    finding = a_renamed_finding()

    assert schema_validator.replacing_kind(OLDER_NAME, VOCABULARY, root) == \
        RENAMED
    assert schema_validator.replacing_kind(OLD_NAME, VOCABULARY, root) == \
        RENAMED
    assert inspection.identity_keys(finding, kinds) == {
        key_of(finding), old_key(finding), old_key(finding, OLDER_NAME)}


def test_no_replaced_name_is_offered_where_a_current_kind_is(renamed_root):
    """Every shape filled from the list, and the rendering every prompt is
    told the kinds through, offers the current kinds and never a name one of
    them replaced. The current kinds the same readings do offer are the
    control: each reading is shown finding names, just not the old one."""
    assert schema_validator.vocabulary_names(VOCABULARY, renamed_root) == \
        tuple(INVENTED_NAMES)

    for name in REFERRING:
        loaded = schema_validator.load_schema(name, renamed_root)
        for path, _ in references(raw_schema(name, renamed_root)):
            node = node_at(loaded, path)
            assert node["enum"] == INVENTED_NAMES, (name, path)
            assert schema_validator.validate(OLD_NAME, node), (name, path)
            assert schema_validator.validate(RENAMED, node) == [], (name, path)

    rendered = context_assembler.schema_context(renamed_root)
    told = rendered[EVERY_KIND_KEY] + rendered[DEFECT_KIND_KEY]
    assert RENAMED in told
    assert OLD_NAME not in told, told


def test_the_entry_shape_declares_its_other_keys_as_an_optional_list():
    """The queue's own shape, as it ships, is the subject: an entry may carry
    its other keys as a list of keys and may carry none, and a record of them
    that is not a list of keys is poisoned."""
    shape = schema_validator.load_schema(outbox.ENTRY_SCHEMA)
    entry = {"key": "zzz-an-entry", "identity": {}, "state": PENDING,
             "attempts": 0, "created_at": "then", "updated_at": "then"}

    assert ALIASES not in shape["required"]
    assert schema_validator.validate(entry, shape) == []
    assert schema_validator.validate(
        {**entry, ALIASES: ["zzz-another-key"]}, shape) == []
    assert schema_validator.validate({**entry, ALIASES: "zzz-a-key"}, shape)
    assert schema_validator.validate({**entry, ALIASES: [7]}, shape)


#: Every way a record can be malformed, each written over the invented kinds.
MALFORMED_RECORDS = {
    "a record that is not a list": recording(OLD_NAME),
    "a replaced name that is empty": recording([""]),
    "a replaced name that is blank": recording(["   "]),
    "a replaced name that is not text": recording([7]),
    "a replaced name that is another kind on the list":
        recording([INVENTED_NAMES[1]]),
    "a replaced name that is the kind's own name":
        recording([INVENTED_NAMES[0]]),
    "a replaced name recorded twice by one kind":
        recording([OLD_NAME, OLD_NAME]),
    "a replaced name recorded by two kinds":
        recording([OLD_NAME], at=2, kinds=recording([OLD_NAME])),
}
MALFORMED_CASES = pytest.mark.parametrize("case", sorted(MALFORMED_RECORDS))


@MALFORMED_CASES
def test_a_malformed_record_refuses_the_whole_list_naming_its_file(
        case, tmp_path):
    """Loudly where every other malformed list is refused loudly: the loader,
    and every shape filled from the list. The well-formed record the roots
    above carry is the control, loading and filling every one of them."""
    root = harness_declaring(tmp_path, MALFORMED_RECORDS[case],
                             name="malformed-record")
    path = vocabulary_path(root)

    with pytest.raises(ValueError) as refused_here:
        schema_validator.load_vocabulary(VOCABULARY, root)
    assert str(path) in str(refused_here.value), case

    for name in REFERRING:
        with pytest.raises(ValueError) as loading:
            schema_validator.load_schema(name, root)
        assert str(path) in str(loading.value), (case, name)


@MALFORMED_CASES
def test_hand_filing_and_the_fetch_refuse_a_malformed_record_naming_its_file(
        case, tmp_path):
    """And as a refusal where a contract is to raise on nothing: the shape
    could not be loaded, which is never the brief being malformed."""
    root = harness_declaring(tmp_path, MALFORMED_RECORDS[case],
                             name="malformed-record")
    path = vocabulary_path(root)
    a_kind_on_the_list = INVENTED_NAMES[-1]

    outcome = brief_filing.file_brief(
        a_finding(**{FIELD: a_kind_on_the_list}), {}, tmp_path, root)
    assert outcome.outcome == SHAPE_UNREADABLE, outcome
    assert str(path) in outcome.detail, (case, outcome.detail)
    assert not outcome.filed

    answer = fetched(with_a_brief(tmp_path / "answers", a_fetched_brief(
        **{FIELD: a_kind_on_the_list}, workflow=MIRROR_WORKFLOW)),
        tmp_path, root)
    assert refused(answer), answer
    assert str(path) in answer.reason, (case, answer.reason)


def test_the_well_formed_record_loads_everywhere_the_malformed_ones_do_not(
        renamed_root, tmp_path):
    """The control for both refusals above, through the same readers: the
    list loads, every shape fills, a brief of a current kind goes on past the
    shape, and the fetch answers."""
    schema_validator.load_vocabulary(VOCABULARY, renamed_root)
    for name in REFERRING:
        schema_validator.load_schema(name, renamed_root)

    target = target_repository(tmp_path, name="files-past-the-shape")
    assert filing(a_renamed_finding(), target, renamed_root).outcome == FILED
    answer = fetched(with_a_brief(tmp_path / "answers", a_fetched_brief(
        **{FIELD: RENAMED}, workflow=MIRROR_WORKFLOW)), tmp_path, renamed_root)
    assert answer.fetched is True, answer.reason


# ==========================================================================
# The identities a brief may already be filed under
# ==========================================================================


def kind_member(brief: dict) -> str:
    """Which member of an identity carries the brief's kind, found by value
    rather than named, so the comparison below is about what differs."""
    own = story_brief.identity(brief)
    (member,) = [name for name, value in own.items() if value == brief[FIELD]]
    return member


def test_a_brief_given_no_other_name_has_its_own_identity_alone():
    finding = a_renamed_finding()
    assert story_brief.identities(finding) == (story_brief.identity(finding),)
    assert story_brief.identities(finding, ()) == \
        (story_brief.identity(finding),)


def test_each_other_name_adds_one_identity_differing_in_the_kind_alone():
    """Its own first, then one per name in the order given, each the brief's
    own identity with only the kind changed — so what an identity is made of
    is unchanged."""
    finding = a_renamed_finding()
    own = story_brief.identity(finding)
    member = kind_member(finding)

    found = story_brief.identities(finding, (OLD_NAME, OLDER_NAME))

    assert found[0] == own
    assert [one[member] for one in found] == [RENAMED, OLD_NAME, OLDER_NAME]
    for one in found[1:]:
        assert {name: value for name, value in one.items() if name != member} \
            == {name: value for name, value in own.items() if name != member}


def test_a_name_given_twice_or_equal_to_the_briefs_own_kind_adds_nothing():
    """The control is the call beside it with the name once: the extra
    mentions add no identity, and the one name still adds one."""
    finding = a_renamed_finding()
    once = story_brief.identities(finding, (OLD_NAME,))
    assert len(once) == 2
    assert story_brief.identities(
        finding, (OLD_NAME, OLD_NAME, RENAMED)) == once


# ==========================================================================
# A brief whose kind records no replaced name is filed exactly as before
# ==========================================================================


def test_a_brief_of_a_kind_recording_nothing_is_asked_about_under_its_own_key(
        renamed_root):
    """Compared with the existing derivation, not with typed values: every
    kind but the renamed one records nothing, and a brief of each is asked
    about under the one key `identity_key` gives its identity. The renamed
    kind beside them is the control, asked about under two."""
    kinds = story_brief.kind_list(renamed_root)
    for name in INVENTED_NAMES[1:]:
        finding = a_finding(**{FIELD: name})
        assert inspection.identity_keys(finding, kinds) == {key_of(finding)}
        assert inspection.alias_keys(finding, kinds) == ()

    renamed = a_renamed_finding()
    assert inspection.identity_keys(renamed, kinds) == {
        key_of(renamed), old_key(renamed)}
    assert inspection.alias_keys(renamed, kinds) == (old_key(renamed),)


def enqueued_by_hand(tmp_path, root, *briefs) -> list[dict]:
    """The entries hand filing writes for `briefs`, filed one after another."""
    target = target_repository(tmp_path, name="filed-by-hand")
    for one in briefs:
        outcome = filing(one, target, root)
        assert outcome.outcome == FILED, outcome
    return entries(target)


def enqueued_by_an_inspection(tmp_path, root, *briefs) -> list[dict]:
    """The entries one inspection writes for `briefs`, written by its fake."""
    found = inspecting(tmp_path, act=writes(*briefs), harness=root,
                       name="filed-by-an-inspection")
    assert sorted(found.filed_slugs) == sorted(one["slug"] for one in briefs), \
        found.report.dropped
    return found.entries


#: The two ways a brief reaches the queue: hand filing's enqueue, and the one
#: filing call the broad inspection, the post-story inspection and end-of-run
#: filing all file through.
ENQUEUERS = [
    pytest.param(enqueued_by_hand, id="hand-filing"),
    pytest.param(enqueued_by_an_inspection, id="inspection"),
]


@pytest.mark.parametrize("enqueued_by", ENQUEUERS)
def test_an_entry_of_a_kind_recording_nothing_carries_no_other_keys(
        enqueued_by, tmp_path, renamed_root):
    """Written exactly as an entry was before the field existed: under the
    key the existing derivation gives and carrying no other keys at all. The
    renamed kind's entry beside it, written by the same call, is the control:
    it carries the key its old name gave."""
    plain = a_finding(**{FIELD: INVENTED_NAMES[1]},
                      slug="zzz-of-a-kind-never-renamed")
    renamed = a_renamed_finding(slug="zzz-of-the-renamed-kind")

    written = {entry["key"]: entry
               for entry in enqueued_by(tmp_path, renamed_root, plain, renamed)}

    assert set(written) == {key_of(plain), key_of(renamed)}
    assert ALIASES not in written[key_of(plain)], written[key_of(plain)]
    assert written[key_of(renamed)][ALIASES] == [old_key(renamed)]


# ==========================================================================
# Every already-filed check asks under a recorded name
# ==========================================================================


def test_the_inspection_drops_what_the_tracker_holds_under_the_old_name(
        tmp_path, renamed_root, unrecorded_root):
    """The tracker tier: the answer reports the item under the key the old
    name gave, and reports no kind for it, so what recognises it is the record
    alone. Under the list recording nothing the same finding is filed."""
    finding = a_renamed_finding()
    item = {"key": old_key(finding),
            "title": "filed before the kind was renamed"}

    found = inspecting(
        tmp_path, act=writes(finding), harness=renamed_root,
        name="renamed-target", config=configuration(**{
            filed_query.COMMAND_KEY: answering_query(
                tmp_path, item, name="holds-it-under-the-old-name.sh")}))

    assert found.filed_slugs == [], found.report.filed
    assert finding["slug"] in found.detail(ALREADY_FILED)
    assert found.entries == []

    control = inspecting(
        tmp_path, act=writes(finding), harness=unrecorded_root,
        name="unrecorded-target", config=configuration(**{
            filed_query.COMMAND_KEY: answering_query(
                tmp_path, item, name="the-same-answer.sh")}))

    assert control.filed_slugs == [finding["slug"]], control.report.dropped
    assert control.detail(ALREADY_FILED) == ""


#: The two local tiers, each with the state its entry is planted in and the
#: drop the inspection and the outcome hand filing report for it.
LOCAL_TIERS = [
    pytest.param(LANDED, ALREADY_FILED_LOCALLY,
                 brief_filing.ALREADY_FILED_LOCALLY, id="landed"),
    pytest.param(PENDING, ALREADY_QUEUED, brief_filing.ALREADY_QUEUED,
                 id="queued"),
]


@pytest.mark.parametrize("state, dropped_as, _outcome", LOCAL_TIERS)
def test_the_inspection_drops_what_this_machine_holds_under_the_old_name(
        state, dropped_as, _outcome, tmp_path, renamed_root, unrecorded_root):
    """The landed and queued tiers, with no query configured: an entry this
    machine wrote under the key the old name gave is recognised through the
    record, and under the list recording nothing the same finding is filed."""
    finding = a_renamed_finding()
    holding = target_repository(tmp_path, name="holds-the-old-entry")
    planted(holding, filed_before_the_rename(finding), state)

    found = inspecting(tmp_path, target=holding, act=writes(finding),
                       harness=renamed_root)
    assert found.filed_slugs == [], found.report.filed
    assert finding["slug"] in found.detail(dropped_as)

    control_target = target_repository(tmp_path, name="holds-it-too")
    planted(control_target, filed_before_the_rename(finding), state)
    control = inspecting(tmp_path, target=control_target,
                         act=writes(finding), harness=unrecorded_root)
    assert control.filed_slugs == [finding["slug"]], control.report.dropped
    assert control.detail(dropped_as) == ""


def test_hand_filing_refuses_what_the_tracker_holds_under_the_old_name(
        tmp_path, renamed_root, unrecorded_root):
    """Hand filing's tracker check, on the same terms as the inspection's."""
    brief = a_renamed_finding()
    item = {"key": old_key(brief), "title": "filed before the kind was renamed"}
    target = target_repository(tmp_path, name="renamed-target")

    outcome = filing(brief, target, renamed_root, command=answering_query(
        tmp_path, item, name="holds-it-under-the-old-name.sh"))
    assert outcome.outcome == brief_filing.ALREADY_FILED, outcome
    assert entries(target) == []

    control_target = target_repository(tmp_path, name="unrecorded-target")
    control = filing(brief, control_target, unrecorded_root,
                     command=answering_query(tmp_path, item,
                                             name="the-same-answer.sh"))
    assert control.outcome == FILED, control
    assert [entry["key"] for entry in entries(control_target)] == [key_of(brief)]


@pytest.mark.parametrize("state, _dropped_as, outcome_name", LOCAL_TIERS)
def test_hand_filing_refuses_what_this_machine_holds_under_the_old_name(
        state, _dropped_as, outcome_name, tmp_path, renamed_root,
        unrecorded_root):
    """Hand filing's local checks, with no query configured."""
    brief = a_renamed_finding()
    holding = target_repository(tmp_path, name="holds-the-old-entry")
    planted(holding, filed_before_the_rename(brief), state)

    outcome = filing(brief, holding, renamed_root)
    assert outcome.outcome == outcome_name, outcome
    assert key_of(brief) not in [entry["key"] for entry in entries(holding)]

    control_target = target_repository(tmp_path, name="holds-it-too")
    planted(control_target, filed_before_the_rename(brief), state)
    control = filing(brief, control_target, unrecorded_root)
    assert control.outcome == FILED, control
    assert key_of(brief) in [entry["key"] for entry in entries(control_target)]


def test_a_name_recorded_between_two_filings_is_used_by_the_second(tmp_path):
    """The list is read at every filing and held across none: the same root
    files the brief while the list records nothing, and refuses it once the
    name is recorded in the same file — so no answer read earlier stood in
    for the list as it now is."""
    root = harness_declaring(tmp_path, INVENTED_KINDS, name="recorded-later")
    brief = a_renamed_finding()

    before = target_repository(tmp_path, name="before-the-record")
    planted(before, filed_before_the_rename(brief), PENDING)
    assert filing(brief, before, root).outcome == FILED

    vocabulary_path(root).write_text(
        json.dumps({schema_validator.VOCABULARY_ENTRIES:
                    list(recording([OLD_NAME]))}, indent=2) + "\n",
        encoding="utf-8")

    after = target_repository(tmp_path, name="after-the-record")
    planted(after, filed_before_the_rename(brief), PENDING)
    assert filing(brief, after, root).outcome == brief_filing.ALREADY_QUEUED


# ==========================================================================
# The reference script searches the other keys after its own finds nothing
# ==========================================================================

#: Keys the harness would have handed over. None is a prefix of another, so
#: the stub's search for one cannot find an item filed under another.
OWN_KEY = "zzz-the-entrys-own-key"
OTHER_KEY = "zzz-the-key-the-old-name-gave"
NOWHERE_KEY = "zzz-a-key-nothing-was-ever-filed-under"
SECOND_ENTRY_KEY = "zzz-a-second-entry-never-filed"
HANDED_KEYS = (OWN_KEY, OTHER_KEY, NOWHERE_KEY, SECOND_ENTRY_KEY)


def keys_searched(ledger, since: int) -> list[str]:
    """Which of the handed keys each search after the first `since` asked
    for, in the order they were made."""
    return [next((key for key in HANDED_KEYS if key in search), search)
            for search in ledger_state(ledger)["searches"][since:]]


def classified_otherwise() -> dict:
    """The filed brief under another declared kind, so a label or a board
    field written from it would be one the filed item does not carry."""
    other = next(one for one in declared_values(FIELD)
                 if one != A_REVIEWED_CATEGORY)
    return {**a_filed_brief(), FIELD: other}


@needs_jq
@pytest.mark.parametrize("script", BOTH_SYNC_COPIES)
def test_an_entry_whose_other_key_names_a_filed_item_lands_on_it_unchanged(
        script, tmp_path):
    """The item found under an other key is the item: its reference is the
    answer, nothing is created, and no label, board item or board field is
    touched — only searches are made, the entry's own key first and then each
    other key in turn until one finds the item. The same entry without its
    other keys is the control beside it: it creates an issue and makes the
    label and board calls the alias path made none of."""
    environment, ledger = stub_tracker(tmp_path)
    filed = sync_to_the_board(script, tmp_path, environment, key=OTHER_KEY,
                              payload=a_filed_brief())
    assert filed.returncode == 0, filed.stderr
    url = filed.stdout.strip().splitlines()[-1]
    before = ledger_state(ledger)

    landed = run_the_sync(
        script, tmp_path, environment, key=OWN_KEY,
        payload=classified_otherwise(), extra=board_environment_for(script),
        fields={ALIASES: [NOWHERE_KEY, OTHER_KEY]})

    assert landed.returncode == 0, landed.stderr
    assert landed.stdout.strip().splitlines()[-1] == url
    after = ledger_state(ledger)
    for part in ("issues", "labels", "projects", "calls", "issue_calls"):
        assert after[part] == before[part], part
    made = after["attempts"][len(before["attempts"]):]
    assert made and set(made) == {ISSUE_LIST_CALL}, made
    assert keys_searched(ledger, len(before["searches"])) == \
        [OWN_KEY, NOWHERE_KEY, OTHER_KEY]

    searches = len(after["searches"])
    on_the_board = len(board_items(ledger))
    created = run_the_sync(
        script, tmp_path, environment, key=OWN_KEY,
        payload=classified_otherwise(), extra=board_environment_for(script))

    assert created.returncode == 0, created.stderr
    assert created.stdout.strip().splitlines()[-1] != url
    control = ledger_state(ledger)
    assert len(control["issues"]) == len(after["issues"]) + 1
    assert len(control["issue_calls"]) > len(after["issue_calls"])
    assert len(control["calls"]) > len(after["calls"])
    assert len(board_items(ledger)) == on_the_board + 1
    assert keys_searched(ledger, searches) == [OWN_KEY]


@needs_jq
@pytest.mark.parametrize("script", BOTH_SYNC_COPIES)
def test_a_match_on_the_entrys_own_key_is_followed_as_it_always_was(
        script, tmp_path):
    """The own key is searched first and a match there is a filing whose
    response was lost: the label and board work follows, as it always did,
    and no other key is searched. A second entry carrying the same other key,
    whose own key finds nothing, is the control: the same script searches the
    other key for it and lands it on the item filed there."""
    environment, ledger = stub_tracker(tmp_path)
    other = sync_to_the_board(script, tmp_path, environment, key=OTHER_KEY,
                              payload=classified_otherwise())
    assert other.returncode == 0, other.stderr
    other_url = other.stdout.strip().splitlines()[-1]

    failed = sync_to_the_board(script, tmp_path, environment, key=OWN_KEY,
                               breaking={FAIL_VARIABLE: "item-add"})
    assert failed.returncode == TRANSIENT_EXIT, failed.stderr
    (own_url,) = [issue["url"] for issue in ledger_state(ledger)["issues"]
                  if OWN_KEY in issue["body"]]
    assert own_url not in [item["url"] for item in board_items(ledger)]
    searches = len(ledger_state(ledger)["searches"])

    retried = run_the_sync(script, tmp_path, environment, key=OWN_KEY,
                           payload=AN_ENTRY, extra=board_environment_for(script),
                           fields={ALIASES: [OTHER_KEY]})

    assert retried.returncode == 0, retried.stderr
    assert retried.stdout.strip().splitlines()[-1] == own_url
    assert len(ledger_state(ledger)["issues"]) == 2
    assert own_url in [item["url"] for item in board_items(ledger)]
    assert keys_searched(ledger, searches) == [OWN_KEY]

    searches = len(ledger_state(ledger)["searches"])
    second = run_the_sync(script, tmp_path, environment, key=SECOND_ENTRY_KEY,
                          payload=AN_ENTRY, extra=board_environment_for(script),
                          fields={ALIASES: [OTHER_KEY]})
    assert second.returncode == 0, second.stderr
    assert second.stdout.strip().splitlines()[-1] == other_url
    assert keys_searched(ledger, searches) == [SECOND_ENTRY_KEY, OTHER_KEY]


@needs_jq
@pytest.mark.parametrize("enqueued_by", ENQUEUERS)
def test_the_entry_either_path_enqueued_reaches_the_item_filed_under_the_old_name(
        enqueued_by, tmp_path, renamed_root):
    """End to end: the entry the filing path wrote, handed to the reference
    script as the sweep hands it, lands on the issue the same brief was filed
    as under its old name, and the repository gains no label for the new
    name. Handed over without its other keys, the same entry creates a second
    issue, which is the label the alias path did not add."""
    renamed = a_renamed_finding()
    (entry,) = enqueued_by(tmp_path, renamed_root, renamed)
    assert entry[ALIASES] == [old_key(renamed)]

    environment, ledger = stub_tracker(tmp_path)
    url = file_through_the_reference_sync(
        tmp_path, environment, key=old_key(renamed),
        payload=story_brief.payload(filed_before_the_rename(renamed)))
    before = ledger_state(ledger)

    landed = run_the_sync(TEMPLATE_SCRIPT, tmp_path, environment,
                          key=entry["key"], payload=entry["payload"],
                          fields={ALIASES: entry[ALIASES]})
    assert landed.returncode == 0, landed.stderr
    assert landed.stdout.strip().splitlines()[-1] == url
    assert ledger_state(ledger)["issues"] == before["issues"]
    assert ledger_state(ledger)["labels"] == before["labels"]

    created = run_the_sync(TEMPLATE_SCRIPT, tmp_path, environment,
                           key=entry["key"], payload=entry["payload"])
    assert created.returncode == 0, created.stderr
    assert len(ledger_state(ledger)["issues"]) == len(before["issues"]) + 1
    assert ledger_state(ledger)["labels"] != before["labels"]


#: Tools a shell script would compute a digest with. Named here because the
#: claim is that no copy of the script names any of them.
HASHING_TOOLS = ("sha256sum", "sha1sum", "sha512sum", "shasum", "md5sum",
                 "md5", "b2sum", "openssl")


def hashing_invocations(text: str) -> list[str]:
    """Every hashing tool a script's code names, comments set aside."""
    code = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    return [tool for tool in HASHING_TOOLS
            if re.search(rf"(?<![\w-]){re.escape(tool)}(?![\w-])", code)]


@pytest.mark.parametrize("script", [TEMPLATE_SCRIPT, INSTALLED_SCRIPT],
                         ids=["template", "installed"])
def test_neither_copy_of_the_script_derives_a_key(script):
    """The keys the script searches are the ones it is handed, which the
    searches above show verbatim; this holds that it has no way to make one.
    The control is the same scan over a rendering with a digest planted in
    the sync branch, which it reports."""
    text = script.read_text(encoding="utf-8")
    assert hashing_invocations(text) == []

    planted_text = text.replace(
        "do_sync() {\n",
        'do_sync() {\n  printf \'%s\' "$1" | sha256sum\n', 1)
    assert planted_text != text
    assert hashing_invocations(planted_text) == ["sha256sum"]


#: How the key marker is stated in the reference script: one assignment on one
#: line, read the way `test_filed_query` reads the path marker's.
KEY_MARKER_NAME = "KEY_MARKER_PREFIX"
KEY_MARKER_ASSIGNMENT = re.compile(
    rf'^{KEY_MARKER_NAME}="(?P<marker>.*)"$', re.MULTILINE)


def sync_lines_spelling_the_key_marker(text: str) -> list[str]:
    """Every line of the sync branch spelling the declared key marker itself
    rather than naming the constant that declares it."""
    marker = KEY_MARKER_ASSIGNMENT.search(text).group("marker")
    assert marker, "the script declares an empty key marker"
    return [line for line in branch_source(text, "do_sync").splitlines()
            if marker in line]


@pytest.mark.parametrize("script", [TEMPLATE_SCRIPT, INSTALLED_SCRIPT],
                         ids=["template", "installed"])
def test_the_sync_writes_and_searches_every_key_under_the_one_key_marker(script):
    """Declared once, beside the other markers, so the search for the entry's
    own key and the search for each of its other keys look for what the
    branch writes, and a target that changes the marker changes all three.
    The control is the same reading over a rendering with the declared value
    planted back into the other keys' search as a literal, which it reports."""
    text = script.read_text(encoding="utf-8")
    assert len(KEY_MARKER_ASSIGNMENT.findall(text)) == 1, \
        "the key marker is not stated exactly once"
    assert KEY_MARKER_NAME in branch_source(text, "do_sync")
    assert sync_lines_spelling_the_key_marker(text) == []

    marker = KEY_MARKER_ASSIGNMENT.search(text).group("marker")
    named = f"${{{KEY_MARKER_NAME}}}${{alias}}"
    planted_text = text.replace(named, f"{marker}${{alias}}", 1)
    assert planted_text != text, "the other keys' search names no key marker"
    assert len(sync_lines_spelling_the_key_marker(planted_text)) == 1


# ==========================================================================
# Planning from, and filing by hand under, a replaced name
# ==========================================================================


def test_a_brief_filed_under_a_replaced_name_is_fetched_as_its_replacement(
        tmp_path, renamed_root, unrecorded_root):
    """Read as the kind that replaced it, so it validates and can be planned,
    with every other field exactly as the tracker answered. Under the list
    recording nothing the same brief is refused, naming the field, the kind
    the list does not account for, the record that would account for it and
    the list's file."""
    filed = a_fetched_brief(**{FIELD: OLD_NAME}, workflow=MIRROR_WORKFLOW)

    answer = fetched(with_a_brief(tmp_path / "renamed", filed), tmp_path,
                     renamed_root)
    assert answer.fetched is True, answer.reason
    assert answer.brief[FIELD] == RENAMED
    assert {name: value for name, value in answer.brief.items()
            if name != FIELD} == \
        {name: value for name, value in filed.items() if name != FIELD}

    control = fetched(with_a_brief(tmp_path / "unrecorded", filed), tmp_path,
                      unrecorded_root)
    assert refused(control), control
    assert f"$.{FIELD}" in control.reason, control.reason
    assert OLD_NAME in control.reason, control.reason
    assert REPLACES in control.reason, control.reason
    assert str(vocabulary_path(unrecorded_root)) in control.reason, \
        control.reason


def test_a_brief_filed_by_hand_under_a_replaced_name_is_refused_naming_its_kind(
        tmp_path, renamed_root, unrecorded_root):
    """A new brief names a current kind, and is told which one: the refusal
    names the kind that replaced the name, and nothing is queued. The same
    brief naming that kind is filed by the same root, and under the list
    recording nothing the old name is only a kind the shape refuses."""
    target = target_repository(tmp_path, name="refuses-the-old-name")

    outcome = filing(a_renamed_finding(**{FIELD: OLD_NAME}), target,
                     renamed_root)
    assert outcome.outcome == REPLACED_KIND, outcome
    assert not outcome.filed
    assert RENAMED in outcome.detail, outcome.detail
    assert entries(target) == []

    named = filing(a_renamed_finding(), target, renamed_root)
    assert named.outcome == FILED, named

    unrecorded = filing(a_renamed_finding(**{FIELD: OLD_NAME}),
                        target_repository(tmp_path, name="knows-no-old-name"),
                        unrecorded_root)
    assert unrecorded.outcome == MALFORMED, unrecorded
