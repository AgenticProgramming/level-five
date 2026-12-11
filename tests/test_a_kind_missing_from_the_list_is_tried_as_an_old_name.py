"""A kind the tracker reports that the list of kinds does not account for is
tried as a possible old name for a filing, and named in the filing's report.

Forgetting to record a renamed kind's old name must not refile its work. So
before filing, the harness asks the tracker which kind each item about the
same files was filed under, and a kind the list neither declares nor records
as replaced is tried as an old name: the brief is asked about under the key
that kind would have given it too. This module holds that, from the answer
inward:

  * **the answer carries the kind.** The filed query carries each item's
    reported kind, bounded like every other text field and empty where none
    was reported; the answer's shape declares it as optional; and the
    GitHub adapter's query reports the kind each item recorded — in the
    marker a filing writes it in, or an older issue's encoded copy — and
    leaves the field out for an item recording neither.
  * **recognition on every filing path.** The broad inspection's tracker,
    landed and queued tiers, hand filing's tracker and local checks, the
    post-story inspection, and end-of-run filing — whose queue entries carry
    the key the reported kind gives, which the adapter's sync searches
    before it creates. Each recognition is paired with the same item
    reporting no kind, where the brief is filed, and with a brief whose slug
    differs, which is filed although the kind is tried.
  * **end-of-run filing's ask.** Once, about the paths of what it files; not
    at all when it has nothing to file; and where no query is configured it
    reports nothing about a query bound it can use, which is what a filing
    that asked and heard no unaccounted kind reports. A bound it cannot use
    is reported whether or not a query is configured, naming the key.
  * **the reports.** l5-inspect's output, hand filing's status, and the
    events the post-story inspection and end-of-run filing write each name
    the kind, the items filed under it and how to record it, naming the
    list's file; nothing is held back on its account.
  * **when the tracker cannot be asked.** A brief is asked about under its own
    key and its recorded names alone, and the filing says it could not ask.

The list the broad inspection and hand filing read is the fixture's, built by
`tests/test_the_kinds_a_brief_is_filed_under_are_stated_once.py`, recording
nothing. The post-story and end-of-run fixtures read their roots' linked
schemas. Every key is derived through `outbox.identity_key` over
`story_brief.identity`; the item keys a tracker reports are the opaque names a
tracker gives, which is what the adapter reports.

Every absence asserted here sits beside the reading that reports the thing it
looks for: no kind named in a report beside the same filing with the kind
reported, which names it; no other keys on an entry beside the same entry
written when the kind is reported; no ask made beside the same filing with
something to file, which asks once; no field in an answer about an item
recording no kind beside the items recording one, which carry it.
"""
from __future__ import annotations

import json

import pytest

import conftest
import brief_filing
import filed_query
import harness_config
import inspection
import launching
import outbox
import schema_validator
import story_brief
import story_inspection
import tracker_jobs

from test_a_record_commit_that_fails_is_reported import events_log_lines
from test_a_renamed_kind_keeps_its_filed_briefs import (
    LOCAL_TIERS,
    OLD_NAME,
    RENAMED,
    filed_before_the_rename,
    recording,
)
from test_an_inspection_records_what_it_cost import (  # noqa: F401 - shared
    CHANGED_SOURCE,                                    # fixture
    ROOMY_CAP,
    STORY_ID as POST_STORY_ID,
    WORKFLOW as POST_STORY_WORKFLOW,
    Inspector,
    build_target as build_post_story_target,
    finding as a_post_story_finding,
    harness,
)
from test_brief_fetch import PAYLOAD_MARKER, encoded_copy_line
from test_filed_query import (
    AT_ITS_DEFAULTS,
    ASKED,
    MAX_TEXT_LENGTH,
    QUERY_JOB,
    SEARCH_LIMIT_SETTING,
    STUB_ENVIRONMENT,
    a_filed_brief,
    answering,
    asked,
    asked_the_adapter,
    file_through_the_adapter,
    ledger_state,
    run_the_sync,
    stub_tracker,
)
from test_inspection import (
    ALREADY_FILED,
    answering_query,
    brief as a_finding,
    configuration,
    failing_query,
    fixture_command,
    inspecting,
    planted,
    report_text,
    target_repository,
    writes,
)
from test_inspection_findings_reach_the_story import SIBLING_FINDING
from test_the_assist_agent_files_a_brief import (
    entries,
    filing,
    key_of,
    report_text as status_text,
)
from test_the_kinds_a_brief_is_filed_under_are_stated_once import (
    FIELD,
    INVENTED_KINDS,
    INVENTED_NAMES,
    VOCABULARY,
    harness_declaring,
    vocabulary_path,
)
from test_the_post_story_inspection_reports_its_other_outcomes import (  # noqa: F401
    filing_driven,                                                     # - shared
    history_established,                                               # fixture
    pre_stage_harness,
)

REPLACES = schema_validator.ENTRY_REPLACES
ALIASES = outbox.ALIASES
COMMAND_KEY = filed_query.COMMAND_KEY
FILED = brief_filing.FILED

#: A kind no list anywhere names, declares or records as replaced: what a
#: tracker reports for work filed under a kind somebody renamed without
#: recording the old name.
GONE = "zzz-a-kind-the-list-has-never-named"

#: A kind the fixture list declares, which a new brief is filed under.
ON_THE_LIST = INVENTED_NAMES[0]

#: An item's own name as a tracker gives it — opaque, and never a key the
#: harness derived — for the cases where only a local entry holds the key.
A_TRACKERS_KEY = "https://tracker.invalid/issues/1"


@pytest.fixture
def listing_root(tmp_path):
    """A harness root whose list declares its kinds and records nothing."""
    return harness_declaring(tmp_path, INVENTED_KINDS,
                             name="accounts-for-its-kinds-alone")


def under(brief: dict, kind: str = GONE) -> dict:
    """The same brief as it was filed under `kind`."""
    return {**brief, FIELD: kind}


def key_under(brief: dict, kind: str = GONE) -> str:
    """The key the same brief was filed under while it was filed as `kind`."""
    return key_of(under(brief, kind))


def reported_item(brief: dict, *, key: str | None = None,
                  reports_kind: bool = True) -> dict:
    """What a tracker answers for the same brief filed under the kind nobody
    recorded: about the brief's paths, under the key that filing gave it
    unless another is named, and saying which kind it was filed under unless
    told not to — the field named as the brief names its kind."""
    item = {"key": key or key_under(brief),
            "title": "filed under a kind nobody recorded",
            "paths": list(story_brief.bare_paths(brief))}
    if reports_kind:
        item[FIELD] = GONE
    return item


def a_brief_on_the_list(**overrides) -> dict:
    return a_finding(**{FIELD: ON_THE_LIST, **overrides})


# ==========================================================================
# The answer carries each item's kind
# ==========================================================================


def test_the_answer_shape_declares_the_kind_as_an_optional_text_field():
    """The shipped shape is the subject: an item may say which kind it was
    filed under, under the name a brief gives its kind, and may say nothing;
    a kind that is not text is refused."""
    shape = schema_validator.load_schema(filed_query.ITEMS_SCHEMA)
    item_shape = shape["properties"]["items"]["items"]
    assert FIELD in item_shape["properties"]
    assert FIELD not in item_shape["required"]

    item = {"key": "k", "title": "t"}
    assert schema_validator.validate({"items": [item]}, shape) == []
    assert schema_validator.validate(
        {"items": [{**item, FIELD: GONE}]}, shape) == []
    assert schema_validator.validate({"items": [{**item, FIELD: 7}]}, shape)


def test_the_query_carries_each_reported_kind_and_invents_none(tmp_path):
    """The item reporting no kind is carried with none, beside the item that
    reports one, which is carried with exactly what it reported."""
    answer = asked(answering(
        tmp_path / "fake", {"key": "k-1", "title": "reports one", FIELD: GONE},
        {"key": "k-2", "title": "reports none"}), tmp_path)

    assert answer.answered is True, answer.reason
    assert [getattr(item, FIELD) for item in answer.items] == [GONE, ""]


def test_a_reported_kind_past_the_per_field_bound_is_shortened_and_says_so(
        tmp_path):
    """Bounded like every other text field. One at the bound is the control,
    left whole with nothing excluded."""
    past = asked(answering(tmp_path / "past", {
        "key": "k", "title": "t", FIELD: "k" * (MAX_TEXT_LENGTH + 1)}),
        tmp_path)
    assert past.answered is True, past.reason
    assert len(getattr(past.items[0], FIELD)) == MAX_TEXT_LENGTH
    assert str(MAX_TEXT_LENGTH) in " ".join(past.excluded), past.excluded

    at = "k" * MAX_TEXT_LENGTH
    whole = asked(answering(tmp_path / "at", {"key": "k", "title": "t",
                                              FIELD: at}), tmp_path)
    assert getattr(whole.items[0], FIELD) == at
    assert whole.excluded == ()


def without_the_kind_marker(body: str) -> str:
    """`body` with the line recording the kind its brief was filed under
    taken out."""
    return "\n".join(line for line in body.splitlines()
                     if tracker_jobs.CATEGORY_MARKER_PREFIX not in line)


def test_the_adapters_query_reports_the_kind_each_item_recorded(tmp_path):
    """Read from the marker a filing records the kind its brief was filed
    under in, and, for an issue filed before that marker was written, from
    the encoded copy of its brief it carries, through the decoding the fetch
    answer uses. The older issue's copy carries a kind unlike the one filed,
    so what is reported for it is the copy's. An item recording neither is
    reported without the field at all — read off the job's own stdout, where
    an absent field and an empty one differ — beside the items recording
    one, which carry the kind each was filed under. The harness's own query
    then carries what the adapter reported."""
    environment, ledger = stub_tracker(tmp_path)
    recorded = file_through_the_adapter(
        tmp_path, environment, key="zzz-records-its-kind",
        payload={**a_filed_brief(), "paths": [ASKED[0]]})
    older = file_through_the_adapter(
        tmp_path, environment, key="zzz-records-an-encoded-copy",
        payload={**a_filed_brief(), "paths": [ASKED[0]]})
    stripped = file_through_the_adapter(
        tmp_path, environment, key="zzz-will-record-no-kind",
        payload={**a_filed_brief(), "paths": [ASKED[1]]})
    assert GONE != a_filed_brief()[FIELD]

    def as_older_and_stripped(state: dict) -> None:
        for issue in state["issues"]:
            if issue["url"] == older:
                issue["body"] = (f"{without_the_kind_marker(issue['body'])}\n"
                                 f"{encoded_copy_line({**a_filed_brief(), FIELD: GONE})}")
            elif issue["url"] == stripped:
                issue["body"] = without_the_kind_marker(issue["body"])

    conftest.rewrite_tracker_ledger(ledger, as_older_and_stripped)
    bodies = {issue["url"]: issue["body"] for issue in ledger_state(ledger)["issues"]}
    assert tracker_jobs.CATEGORY_MARKER_PREFIX in bodies[recorded]
    assert PAYLOAD_MARKER not in bodies[recorded]
    assert tracker_jobs.CATEGORY_MARKER_PREFIX not in bodies[stripped]
    assert PAYLOAD_MARKER not in bodies[stripped]

    answered = conftest.run_tracker_job(
        QUERY_JOB, {"paths": list(ASKED)}, conftest.tracker_settings(),
        environment, cwd=tmp_path)
    assert answered.returncode == 0, answered.stderr
    items = {item["key"]: item for item in json.loads(answered.stdout)["items"]}
    assert items[recorded][FIELD] == a_filed_brief()[FIELD]
    assert items[older][FIELD] == GONE
    assert FIELD not in items[stripped], items[stripped]

    answer = asked_the_adapter(tmp_path, environment)
    assert answer.answered is True, answer.reason
    carried = {item.key: getattr(item, FIELD) for item in answer.items}
    assert carried == {recorded: a_filed_brief()[FIELD], older: GONE, stripped: ""}


# ==========================================================================
# The broad inspection
# ==========================================================================


def inspected_answering(tmp_path, root, *findings, items=(), name: str,
                        target=None):
    """One broad inspection whose query answers with `items`."""
    return inspecting(
        tmp_path, act=writes(*findings), harness=root, target=target,
        name=name, config=configuration(**{
            COMMAND_KEY: answering_query(tmp_path, *items,
                                         name=f"{name}.sh")}))


def test_the_inspection_drops_a_finding_filed_under_a_reported_kind(
        tmp_path, listing_root):
    """The tracker tier, recognising the finding under the key the reported
    kind gives it. The same item reporting no kind is the control where the
    finding is filed; a finding about the same file under another slug is
    filed although the kind is tried, and its entry carries the key that kind
    gives it — so what recognised the first is the whole key, not the file."""
    finding = a_brief_on_the_list()
    found = inspected_answering(tmp_path, listing_root, finding,
                                items=[reported_item(finding)],
                                name="reports-the-kind")
    assert found.filed_slugs == [], found.report.filed
    assert finding["slug"] in found.detail(ALREADY_FILED)

    unreported = inspected_answering(
        tmp_path, listing_root, finding,
        items=[reported_item(finding, reports_kind=False)],
        name="reports-no-kind")
    assert unreported.filed_slugs == [finding["slug"]], \
        unreported.report.dropped
    assert [ALIASES in entry for entry in unreported.entries] == [False]

    other = a_brief_on_the_list(slug="zzz-other-work-about-the-same-file")
    tried = inspected_answering(tmp_path, listing_root, other,
                                items=[reported_item(finding)],
                                name="reports-the-kind-for-other-work")
    assert tried.filed_slugs == [other["slug"]], tried.report.dropped
    assert [entry[ALIASES] for entry in tried.entries] == [[key_under(other)]]


@pytest.mark.parametrize("state, dropped_as, _outcome", LOCAL_TIERS)
def test_the_inspection_drops_what_this_machine_holds_under_a_reported_kind(
        state, dropped_as, _outcome, tmp_path, listing_root):
    """The landed and queued tiers, where the tracker reports the item under
    its own name and only this machine holds the key the kind gives. The same
    answer reporting no kind is the control, where the finding is filed."""
    finding = a_brief_on_the_list()
    holding = target_repository(tmp_path, name="holds-it-under-the-kind")
    planted(holding, under(finding), state)
    found = inspected_answering(
        tmp_path, listing_root, finding, target=holding, name="names-it",
        items=[reported_item(finding, key=A_TRACKERS_KEY)])
    assert found.filed_slugs == [], found.report.filed
    assert finding["slug"] in found.detail(dropped_as)

    control_target = target_repository(tmp_path, name="holds-it-too")
    planted(control_target, under(finding), state)
    control = inspected_answering(
        tmp_path, listing_root, finding, target=control_target,
        name="names-no-kind",
        items=[reported_item(finding, key=A_TRACKERS_KEY, reports_kind=False)])
    assert control.filed_slugs == [finding["slug"]], control.report.dropped


def test_l5_inspect_names_the_kind_its_items_and_how_to_record_it(
        tmp_path, listing_root):
    """Beside its dedupe lines: the kind, the item filed under it, the
    record to make and the list's file. Nothing is held back on its account —
    the finding about other work is filed in the same inspection. The same
    inspection with the item reporting no kind is the control, whose report
    names none of it."""
    finding = a_brief_on_the_list()
    other = a_brief_on_the_list(slug="zzz-other-work-about-the-same-file")
    item = reported_item(finding)

    found = inspected_answering(tmp_path, listing_root, finding, other,
                                items=[item], name="reports-the-kind")
    printed = report_text(found)
    assert GONE in printed, printed
    assert item["key"] in printed, printed
    assert REPLACES in printed, printed
    assert str(vocabulary_path(listing_root)) in printed, printed
    assert found.filed_slugs == [other["slug"]], found.report.dropped

    control = inspected_answering(
        tmp_path, listing_root, finding, other,
        items=[reported_item(finding, reports_kind=False)],
        name="reports-no-kind")
    said = report_text(control)
    assert GONE not in said, said
    assert str(vocabulary_path(listing_root)) not in said, said


def test_an_inspection_that_could_not_ask_tries_only_the_recorded_names(
        tmp_path):
    """With no answer there is no kind to try: a finding is asked about under
    its own key and the names its kind records, so an entry under a recorded
    name still suppresses and an entry under any other kind does not."""
    root = harness_declaring(tmp_path, recording([OLD_NAME]),
                             name="records-one-name")
    finding = a_finding(**{FIELD: RENAMED})

    recorded = target_repository(tmp_path, name="holds-it-under-the-record")
    planted(recorded, filed_before_the_rename(finding), outbox.PENDING)
    kept = inspecting(tmp_path, target=recorded, act=writes(finding),
                      harness=root, config=configuration(**{
                          COMMAND_KEY: failing_query(tmp_path)}))
    assert kept.report.dedupe_ran is False
    assert kept.filed_slugs == [], kept.report.filed

    unrecorded = target_repository(tmp_path, name="holds-it-under-the-kind")
    planted(unrecorded, under(finding), outbox.PENDING)
    filed = inspecting(tmp_path, target=unrecorded, act=writes(finding),
                       harness=root, config=configuration(**{
                           COMMAND_KEY: failing_query(tmp_path / "again")}))
    assert filed.report.dedupe_ran is False
    assert filed.filed_slugs == [finding["slug"]], filed.report.dropped


# ==========================================================================
# Hand filing
# ==========================================================================


def test_hand_filing_refuses_a_brief_filed_under_a_reported_kind(
        tmp_path, listing_root):
    """The tracker check, with the same two controls the inspection has."""
    brief = a_brief_on_the_list()

    target = target_repository(tmp_path, name="reports-the-kind")
    refused_here = filing(brief, target, listing_root, command=answering_query(
        tmp_path, reported_item(brief), name="reports-the-kind.sh"))
    assert refused_here.outcome == brief_filing.ALREADY_FILED, refused_here
    assert entries(target) == []

    unreported = target_repository(tmp_path, name="reports-no-kind")
    control = filing(brief, unreported, listing_root, command=answering_query(
        tmp_path, reported_item(brief, reports_kind=False),
        name="reports-no-kind.sh"))
    assert control.outcome == FILED, control
    assert [ALIASES in entry for entry in entries(unreported)] == [False]

    other = a_brief_on_the_list(slug="zzz-other-work-about-the-same-file")
    tried_target = target_repository(tmp_path, name="other-work")
    tried = filing(other, tried_target, listing_root, command=answering_query(
        tmp_path, reported_item(brief), name="reports-it-for-other-work.sh"))
    assert tried.outcome == FILED, tried
    assert [entry[ALIASES] for entry in entries(tried_target)] == \
        [[key_under(other)]]


@pytest.mark.parametrize("state, _dropped_as, outcome_name", LOCAL_TIERS)
def test_hand_filing_refuses_what_this_machine_holds_under_a_reported_kind(
        state, _dropped_as, outcome_name, tmp_path, listing_root):
    brief = a_brief_on_the_list()

    holding = target_repository(tmp_path, name="holds-it-under-the-kind")
    planted(holding, under(brief), state)
    outcome = filing(brief, holding, listing_root, command=answering_query(
        tmp_path, reported_item(brief, key=A_TRACKERS_KEY), name="names-it.sh"))
    assert outcome.outcome == outcome_name, outcome

    control_target = target_repository(tmp_path, name="holds-it-too")
    planted(control_target, under(brief), state)
    control = filing(brief, control_target, listing_root,
                     command=answering_query(
                         tmp_path, reported_item(brief, key=A_TRACKERS_KEY,
                                                 reports_kind=False),
                         name="names-no-kind.sh"))
    assert control.outcome == FILED, control


def test_hand_filings_status_names_the_kind_and_how_to_record_it(
        tmp_path, listing_root):
    """The brief about other work is filed, and its status names the kind,
    the item filed under it, the record to make and the list's file. The same
    filing with the item reporting no kind is the control."""
    brief = a_brief_on_the_list()
    other = a_brief_on_the_list(slug="zzz-other-work-about-the-same-file")
    item = reported_item(brief)

    outcome = filing(other, target_repository(tmp_path, name="names-it"),
                     listing_root, command=answering_query(
                         tmp_path, item, name="reports-the-kind.sh"))
    assert outcome.outcome == FILED, outcome
    said = status_text(outcome)
    assert GONE in said, said
    assert item["key"] in said, said
    assert REPLACES in said, said
    assert str(vocabulary_path(listing_root)) in said, said

    control = filing(other, target_repository(tmp_path, name="names-none"),
                     listing_root, command=answering_query(
                         tmp_path, reported_item(brief, reports_kind=False),
                         name="reports-no-kind.sh"))
    assert control.outcome == FILED, control
    assert GONE not in status_text(control)


def test_hand_filing_that_could_not_ask_tries_only_the_recorded_names(
        tmp_path):
    """And says the tracker could not be asked, as it already did."""
    root = harness_declaring(tmp_path, recording([OLD_NAME]),
                             name="records-one-name")
    brief = a_finding(**{FIELD: RENAMED})

    recorded = target_repository(tmp_path, name="holds-it-under-the-record")
    planted(recorded, filed_before_the_rename(brief), outbox.PENDING)
    kept = filing(brief, recorded, root, command=failing_query(tmp_path))
    assert kept.outcome == brief_filing.ALREADY_QUEUED, kept
    assert not kept.dedupe_ran

    unrecorded = target_repository(tmp_path, name="holds-it-under-the-kind")
    planted(unrecorded, under(brief), outbox.PENDING)
    filed = filing(brief, unrecorded, root,
                   command=failing_query(tmp_path / "again"))
    assert filed.outcome == FILED, filed
    assert "dedupe did not run" in status_text(filed).lower()


def filed_under_the_unrecorded_kind(tmp_path, monkeypatch, *briefs: dict):
    """The fake tracker holding an issue for each of `briefs`, in order, as the
    adapter filed it under the kind nobody recorded, named in this process's
    environment, and the issues' addresses."""
    environment, ledger = stub_tracker(tmp_path)
    urls = [file_through_the_adapter(
        tmp_path, environment, key=key_under(one),
        payload=story_brief.payload(under(one))) for one in briefs]
    for name in STUB_ENVIRONMENT:
        monkeypatch.setenv(name, environment[name])
    return environment, ledger, urls


def test_a_brief_filed_under_an_unrecorded_kind_is_recognised_before_it_is_filed_again(
        tmp_path, listing_root, monkeypatch):
    """End to end through the adapter, as another machine would meet it: the
    issue was filed under a kind this list never named, and the adapter's
    query reports that kind for it and the key it is filed under. Hand filing
    tries the key that kind gives the brief, finds it on the item, and files
    nothing, naming the issue and the kind in its status. The brief about
    other work is the control, which is filed although the kind is tried."""
    brief = a_brief_on_the_list()
    _environment, _ledger, (url,) = filed_under_the_unrecorded_kind(
        tmp_path, monkeypatch, brief)

    target = target_repository(tmp_path, name="finds-it-again")
    outcome = brief_filing.file_brief(brief, conftest.tracker_block(), target,
                                      listing_root)
    assert outcome.dedupe_ran, outcome.dedupe_reason
    assert outcome.outcome == brief_filing.ALREADY_FILED, outcome
    assert outcome.tracker_key == url
    assert GONE in status_text(outcome)
    assert entries(target) == []

    other = a_brief_on_the_list(slug="zzz-other-work-about-the-same-file")
    control = brief_filing.file_brief(
        other, conftest.tracker_block(),
        target_repository(tmp_path, name="files-other-work"), listing_root)
    assert control.outcome == FILED, control


def test_a_brief_the_check_could_not_find_lands_on_the_issue_filed_under_the_unrecorded_kind(
        tmp_path, listing_root, monkeypatch):
    """What is left where the check could not be made in full: the page the
    search for the brief's path may read holds other work filed under the
    same kind, and not the brief's own issue after it. Hand filing is told
    the path was not checked and enqueues the brief carrying the key that kind
    gives it, and the adapter's sync, which searches for that key, lands the
    entry on the issue it already has rather than creating a third."""
    brief = a_brief_on_the_list()
    other = a_brief_on_the_list(slug="zzz-other-work-about-the-same-file")
    environment, ledger, (_others, url) = filed_under_the_unrecorded_kind(
        tmp_path, monkeypatch, other, brief)

    target = target_repository(tmp_path, name="finds-it-again")
    outcome = brief_filing.file_brief(
        brief, conftest.tracker_block(**{SEARCH_LIMIT_SETTING: "1"}), target,
        listing_root)
    assert outcome.dedupe_answered and not outcome.dedupe_ran, outcome
    assert outcome.outcome == FILED, outcome
    assert GONE in status_text(outcome)
    (entry,) = entries(target)
    assert entry[ALIASES] == [key_under(brief)]

    landed = run_the_sync(AT_ITS_DEFAULTS, tmp_path, environment,
                          key=entry["key"], payload=entry["payload"],
                          fields={ALIASES: entry[ALIASES]})
    assert landed.returncode == 0, landed.stderr
    assert landed.stdout.strip().splitlines()[-1] == url
    assert len(ledger_state(ledger)["issues"]) == 2


# ==========================================================================
# The post-story inspection
# ==========================================================================


def post_story_inspection(tmp_path, harness_root, name: str, *findings,
                          items=()):
    """One post-story inspection over a change to one source file, whose
    query answers with `items`. Returns the target and the run directory."""
    command = answering_query(tmp_path, *items, name=f"{name}.sh")
    target = build_post_story_target(
        tmp_path / name, **{story_inspection.MAX_FILES_KEY: ROOMY_CAP,
                            COMMAND_KEY: command})
    run_dir = tmp_path / f"{name}-runs" / POST_STORY_ID
    run_dir.mkdir(parents=True)
    for stage in POST_STORY_WORKFLOW["stages"]:
        if stage.get("changed_files"):
            (run_dir / stage["changed_files"]).write_text(json.dumps(
                {"modified": [CHANGED_SOURCE], "created": [], "deleted": []}),
                encoding="utf-8")
    config = harness_config.load_config(target)
    inspector = Inspector(target, config, findings=findings)
    with history_established(target):
        story_inspection.inspect_after_story(
            run_dir, target, config, harness_root, POST_STORY_ID,
            POST_STORY_WORKFLOW["stages"], runner=inspector)
    assert inspector.invocations, "the inspection was never made"
    return target, run_dir


def test_the_post_story_inspection_recognises_and_reports_a_reported_kind(
        tmp_path, harness):
    """The finding filed under the reported kind is not filed again; the one
    about other work is filed carrying the key that kind gives it; and the
    events name the kind, its item, the record to make and the list's file.
    The same inspection with the item reporting no kind is the control: both
    are filed, neither carries another key, and no event names the kind."""
    assert GONE not in schema_validator.accounted_names(VOCABULARY, harness)
    same = a_post_story_finding(1)
    other = a_post_story_finding(2)
    item = reported_item(same)

    target, run_dir = post_story_inspection(tmp_path, harness, "reports-it",
                                            same, other, items=[item])
    written = entries(target)
    assert [entry["payload"]["slug"] for entry in written] == [other["slug"]]
    assert written[0][ALIASES] == [key_under(other)]
    naming = [line for line in events_log_lines(run_dir) if GONE in line]
    assert naming, events_log_lines(run_dir)
    assert any(item["key"] in line and REPLACES in line
               and str(vocabulary_path(harness)) in line for line in naming), \
        naming

    control_target, control_dir = post_story_inspection(
        tmp_path, harness, "reports-no-kind", same, other,
        items=[reported_item(same, reports_kind=False)])
    control = entries(control_target)
    assert sorted(entry["payload"]["slug"] for entry in control) == \
        sorted([same["slug"], other["slug"]])
    assert not any(ALIASES in entry for entry in control), control
    assert not any(GONE in line for line in events_log_lines(control_dir))


# ==========================================================================
# End-of-run filing
# ==========================================================================


def counting_query(tmp_path, transcript, *items, name: str) -> str:
    """A command that appends each question it is asked to `transcript`, one
    per line, and answers with `items` — so how many times it was asked is
    read off what it recorded rather than inferred."""
    document = tmp_path / "fake-commands" / f"{name}.document"
    document.parent.mkdir(parents=True, exist_ok=True)
    document.write_text(json.dumps({"items": list(items)}), encoding="utf-8")
    return conftest.fake_command(fixture_command(
        tmp_path, name,
        f'cat >> "{launching.posix_path(transcript)}"\n'
        f'printf "\\n" >> "{launching.posix_path(transcript)}"\n'
        f'cat "{launching.posix_path(document)}"\n'))


def questions_in(transcript) -> list[dict]:
    if not transcript.exists():
        return []
    return [json.loads(line)
            for line in transcript.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def test_end_of_run_filing_asks_once_and_only_when_it_has_something_to_file(
        tmp_path, pre_stage_harness):
    """Once, about the bare paths of what it is about to file. The same
    filing with nothing to file is the control where nothing is asked."""
    asking = tmp_path / "asked-with-something-to-file"
    filing_driven(tmp_path, pre_stage_harness, "files-one", **{
        COMMAND_KEY: counting_query(tmp_path, asking, name="counts.sh")})
    assert questions_in(asking) == [
        {"paths": list(story_brief.bare_paths(SIBLING_FINDING))}]

    idle = tmp_path / "asked-with-nothing-to-file"
    filing_driven(tmp_path, pre_stage_harness, "files-none", findings=(), **{
        COMMAND_KEY: counting_query(tmp_path, idle, name="counts-again.sh")})
    assert questions_in(idle) == []


def normalised_events(run_dir, target) -> list[str]:
    """The run's events with the target's own location taken out, so two
    filings into two targets compare on what they said."""
    return [line.replace(str(target), "<target>")
            for line in events_log_lines(run_dir)]


def entries_untimed(target) -> list[dict]:
    """The target's queue entries with the times they were written taken out,
    so two filings into two targets compare on what they queued."""
    return [{name: value for name, value in entry.items()
             if name not in ("created_at", "updated_at")}
            for entry in entries(target)]


def recording_the_query(monkeypatch) -> list:
    """Every call made to the filed query from here on, each still answered
    by the query itself."""
    calls = []
    original = filed_query.query

    def recorded(*args, **keywords):
        calls.append(args)
        return original(*args, **keywords)

    monkeypatch.setattr(filed_query, "query", recorded)
    return calls


def test_end_of_run_filing_with_no_query_command_asks_nothing_and_says_no_more(
        tmp_path, pre_stage_harness, monkeypatch):
    """No question is put to the query at all, and the events and the entry
    are exactly what a filing that asked and heard of no unaccounted kind
    writes. The filing that asked is the control for the count: the same
    recording sees it ask once."""
    calls = recording_the_query(monkeypatch)

    silent_target, silent_dir = filing_driven(tmp_path, pre_stage_harness,
                                              "configures-no-query")
    assert calls == []
    assert inspection.ask_what_is_filed(
        ["anything"], harness_config.load_config(silent_target),
        silent_target) is None

    asking_target, asking_dir = filing_driven(
        tmp_path, pre_stage_harness, "configures-one", **{
            COMMAND_KEY: answering_query(tmp_path, name="answers-nothing.sh")})
    assert len(calls) == 1

    assert normalised_events(silent_dir, silent_target) == \
        normalised_events(asking_dir, asking_target)
    assert entries_untimed(silent_target) == entries_untimed(asking_target)


#: A query bound the harness refuses: a timeout that is not a number of
#: seconds at all, so the settings resolution reports it whether or not a
#: command is configured beside it.
REFUSED_BOUND = {filed_query.TIMEOUT_KEY: "not-a-number-of-seconds"}


#: A query bound the harness can use, declared with no query configured.
A_USABLE_BOUND = {filed_query.TIMEOUT_KEY: "60"}


def test_end_of_run_filing_with_no_query_command_reports_a_bound_it_cannot_use_and_nothing_else(
        tmp_path, pre_stage_harness, monkeypatch):
    """A target that configures no query command is told nothing about the
    query where the bound it declares is one the harness can use: its events
    and its entry are the plain no-command filing's, and nothing is asked. A
    bound the harness refuses is judged before anything is asked whether a
    query answers, so it is reported whether or not a query is configured:
    the events carry exactly one line more than the plain filing's, naming
    the refused key, and the entry is the plain one's. The same refused bound
    beside a command configured is the control: it says the same thing, so
    the line is the bound's rather than something a missing command says."""
    calls = recording_the_query(monkeypatch)
    plain_target, plain_dir = filing_driven(tmp_path, pre_stage_harness,
                                            "configures-nothing")
    plain_events = normalised_events(plain_dir, plain_target)

    usable_target, usable_dir = filing_driven(
        tmp_path, pre_stage_harness, "declares-a-usable-bound", **A_USABLE_BOUND)
    usable_config = harness_config.load_config(usable_target)
    assert filed_query.resolve_settings(usable_config) == (None, "")
    assert not usable_config.get(COMMAND_KEY), usable_config

    assert calls == []
    assert inspection.ask_what_is_filed(["anything"], usable_config,
                                        usable_target) is None
    assert normalised_events(usable_dir, usable_target) == plain_events
    assert entries_untimed(usable_target) == entries_untimed(plain_target)

    bound_target, bound_dir = filing_driven(
        tmp_path, pre_stage_harness, "declares-a-refused-bound", **REFUSED_BOUND)
    bound_config = harness_config.load_config(bound_target)
    settings, problem = filed_query.resolve_settings(bound_config)
    assert settings is None and problem, (settings, problem)
    assert not bound_config.get(COMMAND_KEY), bound_config

    reported = inspection.ask_what_is_filed(["anything"], bound_config,
                                            bound_target)
    assert reported is not None
    assert reported.answered is False
    assert filed_query.TIMEOUT_KEY in reported.reason, reported.reason
    assert len(calls) == 2

    said_alone = normalised_events(bound_dir, bound_target)
    extra_alone = [line for line in said_alone if line not in plain_events]
    assert len(said_alone) == len(plain_events) + 1, (said_alone, plain_events)
    assert len(extra_alone) == 1, extra_alone
    assert filed_query.TIMEOUT_KEY in extra_alone[0], extra_alone
    assert entries_untimed(bound_target) == entries_untimed(plain_target)

    commanded_target, commanded_dir = filing_driven(
        tmp_path, pre_stage_harness, "declares-it-beside-a-command", **{
            **REFUSED_BOUND,
            COMMAND_KEY: answering_query(tmp_path, name="never-runs.sh")})
    assert len(calls) == 3

    said = normalised_events(commanded_dir, commanded_target)
    extra = [line for line in said if line not in plain_events]
    assert len(said) == len(plain_events) + 1, (said, plain_events)
    assert len(extra) == 1, extra
    assert filed_query.TIMEOUT_KEY in extra[0], extra


def test_end_of_run_filing_carries_and_reports_a_reported_kind(
        tmp_path, pre_stage_harness):
    """The brief it files carries the key the reported kind gives, its events
    name the kind, the item, the record to make and the list's file, and the
    brief is filed rather than held back. Reporting no kind is the control:
    no other key, no such line."""
    assert GONE not in schema_validator.accounted_names(VOCABULARY,
                                                        pre_stage_harness)
    item = reported_item(SIBLING_FINDING, key=A_TRACKERS_KEY)

    target, run_dir = filing_driven(tmp_path, pre_stage_harness, "reports-it", **{
        COMMAND_KEY: answering_query(tmp_path, item, name="reports-it.sh")})
    (entry,) = entries(target)
    assert entry[ALIASES] == [key_under(SIBLING_FINDING)]
    naming = [line for line in events_log_lines(run_dir) if GONE in line]
    assert any(A_TRACKERS_KEY in line and REPLACES in line
               and str(vocabulary_path(pre_stage_harness)) in line
               for line in naming), events_log_lines(run_dir)

    control_target, control_dir = filing_driven(
        tmp_path, pre_stage_harness, "reports-none", **{
            COMMAND_KEY: answering_query(
                tmp_path, reported_item(SIBLING_FINDING, key=A_TRACKERS_KEY,
                                        reports_kind=False),
                name="reports-none.sh")})
    (control,) = entries(control_target)
    assert ALIASES not in control, control
    assert not any(GONE in line for line in events_log_lines(control_dir))


def test_end_of_run_filings_entry_lands_on_the_issue_filed_under_the_kind(
        tmp_path, pre_stage_harness):
    """What its entry is for: the adapter's sync, handed it as a sweep hands
    it, lands it on the issue the same brief was filed as under the kind the
    list never named, and creates nothing."""
    item = reported_item(SIBLING_FINDING, key=A_TRACKERS_KEY)
    target, _ = filing_driven(tmp_path, pre_stage_harness, "reports-it", **{
        COMMAND_KEY: answering_query(tmp_path, item, name="reports-it.sh")})
    (entry,) = entries(target)

    environment, ledger = stub_tracker(tmp_path)
    url = file_through_the_adapter(
        tmp_path, environment, key=key_under(SIBLING_FINDING),
        payload=story_brief.payload(under(SIBLING_FINDING)))

    landed = run_the_sync(AT_ITS_DEFAULTS, tmp_path, environment,
                          key=entry["key"], payload=entry["payload"],
                          fields={ALIASES: entry[ALIASES]})
    assert landed.returncode == 0, landed.stderr
    assert landed.stdout.strip().splitlines()[-1] == url
    assert len(ledger_state(ledger)["issues"]) == 1


def test_end_of_run_filing_that_could_not_ask_says_so_and_files_anyway(
        tmp_path, pre_stage_harness):
    """One line more than a filing whose query answered, carrying the query's
    own words, and the brief is filed as before with no other key."""
    failing = tmp_path / "failing"
    failing.mkdir()
    target, run_dir = filing_driven(tmp_path, pre_stage_harness, "cannot-ask", **{
        COMMAND_KEY: failing_query(failing)})
    answering_target, answering_dir = filing_driven(
        tmp_path, pre_stage_harness, "can-ask", **{
            COMMAND_KEY: answering_query(tmp_path, name="answers.sh")})

    said = normalised_events(run_dir, target)
    heard = normalised_events(answering_dir, answering_target)
    extra = [line for line in said if line not in heard]
    assert len(said) == len(heard) + 1, (said, heard)
    assert len(extra) == 1, extra
    assert "the tracker refused the search" in extra[0], extra

    (entry,) = entries(target)
    assert entry["payload"]["slug"] == SIBLING_FINDING["slug"]
    assert ALIASES not in entry
