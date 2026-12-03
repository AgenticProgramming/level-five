"""A brief can name what it is blocked by, and is filed only after it.

A brief's `blocked_by` names, per entry, either an item already filed (by its
key, as the tracker gave it) or another brief this harness holds (by its
slug). Filing holds every entry to one check and refuses, naming why, an entry
naming both or neither, a slug naming no held brief or more than one, the
brief itself, or a brief already waiting on it; the inspection drops such a
finding with the same reason. What passes is recorded on the outbox entry as
what each slug resolved to, and the drain then offers an entry to the tracker
only once every brief it waits on has landed, attempting a blocker in the same
drain first. The tracker is handed each blocker's reference: the GitHub
adapter records each one as an issue dependency, and a configured command may
ignore them or say on stderr that it recorded one only weakly, which the
sweep's report names.

Every tracker here is a fake: the shared fake `gh` the GitHub adapter is run
against in this process, a command written in Python and started through the
interpreter running the suite, or a transport this module defines. Every
absence asserted here sits beside the case where the same reader finds what it
looks for.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import brief_filing
import command_transport
import inspection
import outbox
import outbox_sweep
import schema_validator
import story_brief

import test_inspection as producer

REPO_ROOT = Path(brief_filing.__file__).resolve().parents[1]

BLOCKED_BY = story_brief.BLOCKED_BY
BRIEF_SCHEMA = schema_validator.load_schema(brief_filing.BRIEF_SCHEMA)
ENTRY_SCHEMA = schema_validator.load_schema(outbox.ENTRY_SCHEMA)

#: The two ways a blocker is named, read off the brief schema: the slug is the
#: one a brief also carries as its own field, the key the one it does not.
BLOCKER_FIELDS = sorted(BRIEF_SCHEMA["properties"][BLOCKED_BY]["items"]["properties"])
(SLUG_FIELD,) = [name for name in BLOCKER_FIELDS if name in BRIEF_SCHEMA["properties"]]
(KEY_FIELD,) = [name for name in BLOCKER_FIELDS if name not in BRIEF_SCHEMA["properties"]]

#: Where an entry records the held entry a slug resolved to: the field its
#: waits_on records carry beyond the two a brief names a blocker by.
(ENTRY_FIELD,) = [
    name for name in ENTRY_SCHEMA["properties"][outbox.WAITS_ON]["items"]["properties"]
    if name not in BLOCKER_FIELDS]

#: The name the blockers' references are handed to a tracker under, beside the
#: entry. The harness writes it in place and declares no constant for it, so it
#: is named here once.
BLOCKERS = "blockers"

STATES = (outbox.PENDING, outbox.FAILED, outbox.LANDED)

#: A key-form blocker, as a tracker might have given it.
ELSEWHERE = "zzz-an-item-filed-elsewhere#7"


def a_brief(slug: str, waits=None, **overrides) -> dict:
    brief = producer.brief(slug=slug, **overrides)
    if waits is not None:
        brief[BLOCKED_BY] = waits
    return brief


def on_slug(slug: str) -> dict:
    return {SLUG_FIELD: slug}


def on_key(key: str) -> dict:
    return {KEY_FIELD: key}


def key_of(brief: dict) -> str:
    return outbox.identity_key(story_brief.identity(brief))


@pytest.fixture
def harness(tmp_path) -> Path:
    return producer.harness_mirror(tmp_path)


@pytest.fixture
def target(tmp_path) -> Path:
    return producer.target_repository(tmp_path)


def filing(brief: dict, target: Path, harness: Path):
    return brief_filing.file_brief(brief, {}, target, harness)


def filed(brief: dict, target: Path, harness: Path) -> str:
    outcome = filing(brief, target, harness)
    assert outcome.outcome == brief_filing.FILED, outcome
    return outcome.key


def queued(target: Path, key: str) -> dict:
    return json.loads(outbox.entry_path(outbox.queue_dir(target), key)
                      .read_text(encoding="utf-8"))


def receipt(target: Path, key: str) -> dict:
    return json.loads(outbox.entry_path(outbox.receipts_dir(target), key)
                      .read_text(encoding="utf-8"))


def queue_keys(target: Path) -> list[str]:
    return [path.stem for path in outbox.entry_files(outbox.queue_dir(target))]


def queue_bytes(target: Path) -> dict:
    return {path.name: path.read_bytes()
            for path in outbox.entry_files(outbox.queue_dir(target))}


def adapter_sweep(target: Path, environment: dict) -> outbox.Summary:
    """One sweep of `target`'s queue through the GitHub adapter, against the fake."""
    with conftest.tracker_environment(environment):
        return outbox_sweep.sweep(target, conftest.tracker_block(), REPO_ROOT)


def invocations_naming(ledger: Path, key: str) -> list[list[str]]:
    """Every call the fake was made whose command line names `key`; the
    adapter's first call for an entry is the search for its key."""
    return [argv for argv in conftest.tracker_invocations(ledger)
            if any(key in word for word in argv)]


def issues_carrying(ledger: Path, key: str) -> list[str]:
    return [issue["url"] for issue in conftest.tracker_ledger(ledger)["issues"]
            if key in issue["body"]]


def dependency_adds(ledger: Path) -> list:
    return [call for call in conftest.tracker_ledger(ledger)["dependency_calls"]
            if call["command"] == conftest.DEPENDENCY_ADD_CALL]


# ==========================================================================
# What filing accepts, refuses and records
# ==========================================================================


def test_a_blocked_by_is_payload_and_the_entry_records_what_each_slug_resolved_to(
        target, harness):
    """A key and a slug are both accepted, and the entry says which held entry
    the slug named. Editing the list changes nothing about the key the brief
    is filed under, so a second filing is the same entry rather than a
    duplicate; an edit of the slug, which is identity, is the control that the
    comparison can tell two keys apart. A list that is not a list is refused by
    the shape, the control that the acceptance is a judgement."""
    blocker = filed(a_brief("zzz-blocker"), target, harness)
    waits = [on_slug("zzz-blocker"), on_key(ELSEWHERE)]
    waiting = a_brief("zzz-waiting", waits)

    assert key_of(waiting) == key_of(a_brief("zzz-waiting"))
    key = filed(waiting, target, harness)

    entry = queued(target, key)
    assert entry[outbox.WAITS_ON] == [
        {SLUG_FIELD: "zzz-blocker", ENTRY_FIELD: blocker}, on_key(ELSEWHERE)]
    assert entry["payload"][BLOCKED_BY] == waits

    again = filing(a_brief("zzz-waiting", [on_key("zzz-another-item")]),
                   target, harness)
    assert again.outcome == brief_filing.ALREADY_QUEUED, again
    assert again.held_under == key
    assert sorted(queue_keys(target)) == sorted([blocker, key])
    assert key_of(a_brief("zzz-waiting-renamed", waits)) != key

    refused = filing(a_brief("zzz-not-a-list", "zzz-not-a-list"), target, harness)
    assert refused.outcome == brief_filing.MALFORMED, refused


def test_filing_refuses_a_blocked_by_it_cannot_file_and_says_why(target, harness):
    """Each refusal names the slug it is about and a reason of its own, and
    files nothing; a list naming held briefs nothing waits back through is the
    control, and is filed."""
    filed(a_brief("zzz-first"), target, harness)
    twins = [filed(a_brief("zzz-twin", paths=[path]), target, harness)
             for path in (producer.SOURCE_FILE, producer.OTHER_SOURCE_FILE)]
    filed(a_brief("zzz-middle", [on_slug("zzz-first")]), target, harness)
    filed(a_brief("zzz-last", [on_slug("zzz-middle")]), target, harness)
    before = queue_bytes(target)

    naming = {
        "zzz-nobody-filed-this": a_brief("zzz-new", [on_slug("zzz-nobody-filed-this")]),
        "zzz-twin": a_brief("zzz-new", [on_slug("zzz-twin")]),
        "zzz-first": a_brief("zzz-first", [on_slug("zzz-first")]),
        "zzz-middle": a_brief("zzz-first", [on_slug("zzz-middle")]),
        "zzz-last": a_brief("zzz-first", [on_slug("zzz-last")]),
    }
    shapes = {
        "both": a_brief("zzz-new", [{KEY_FIELD: ELSEWHERE, SLUG_FIELD: "zzz-first"}]),
        "neither": a_brief("zzz-new", [{}]),
    }
    reasons = []
    for slug, brief in naming.items():
        outcome = filing(brief, target, harness)
        assert outcome.outcome == brief_filing.BLOCKERS_REFUSED, (slug, outcome)
        assert slug in outcome.detail, outcome.detail
        reasons.append(outcome.detail)
    for brief in shapes.values():
        outcome = filing(brief, target, harness)
        assert outcome.outcome == brief_filing.BLOCKERS_REFUSED, outcome
        assert KEY_FIELD in outcome.detail and SLUG_FIELD in outcome.detail
        reasons.append(outcome.detail)
    twin_reason = reasons[list(naming).index("zzz-twin")]
    assert all(twin in twin_reason for twin in twins), twin_reason
    # The reasons differ by the case, which the two refusals that wait back on
    # this brief share least with: one directly, one through another brief.
    assert len(set(reasons)) == len(reasons), reasons
    assert queue_bytes(target) == before

    accepted = filing(a_brief("zzz-new", [on_slug("zzz-last"), on_key(ELSEWHERE)]),
                      target, harness)
    assert accepted.outcome == brief_filing.FILED, accepted
    assert len(queue_bytes(target)) == len(before) + 1


def test_the_inspection_drops_a_finding_whose_blocked_by_cannot_be_filed(tmp_path):
    """Dropped as malformed with the slug named, as any malformed finding is,
    while the finding beside it naming an item by key is filed and records it."""
    kept = a_brief("zzz-kept", [on_key(ELSEWHERE)])
    dropped = a_brief("zzz-dropped", [on_slug("zzz-nobody-filed-this")])

    found = producer.inspecting(tmp_path, act=producer.writes(kept, dropped))

    assert found.filed_slugs == ["zzz-kept"]
    detail = found.detail(inspection.MALFORMED)
    assert "zzz-dropped" in detail and "zzz-nobody-filed-this" in detail, detail
    (entry,) = found.entries
    assert entry[outbox.WAITS_ON] == [on_key(ELSEWHERE)]


# ==========================================================================
# The drain
# ==========================================================================


class Recording:
    """A transport that records every entry offered to it and files each."""

    def __init__(self):
        self.offered: list[dict] = []

    def file(self, entry):
        self.offered.append(entry)
        return outbox.filed(f"zzz-ref-{entry['key']}")


def test_a_blocker_is_filed_before_the_entry_waiting_on_it_whatever_the_queue_order(
        target, harness):
    """The roles are chosen so the queue lists the waiting entry first, which
    is asserted, so the order the drain offers them in is its own."""
    blocker, waiting = sorted((a_brief("zzz-one"), a_brief("zzz-other")),
                              key=key_of, reverse=True)
    blocker_key = filed(blocker, target, harness)
    waiting_key = filed(a_brief(waiting["slug"], [on_slug(blocker["slug"])]),
                        target, harness)
    assert queue_keys(target) == [waiting_key, blocker_key]

    transport = Recording()
    summary = outbox.sync(outbox.queue_dir(target), transport, harness)

    assert [entry["key"] for entry in transport.offered] == [blocker_key, waiting_key]
    assert transport.offered[1][BLOCKERS] == [f"zzz-ref-{blocker_key}"]
    assert BLOCKERS not in transport.offered[0]
    assert set(summary.landed_keys) == {blocker_key, waiting_key}


def blocker_refused_at_create(target, key, monkeypatch):
    monkeypatch.setenv(conftest.TRACKER_FAIL_VARIABLE, conftest.ISSUE_CREATE_CALL)


def blocker_failed(target, key, monkeypatch):
    entry = queued(target, key)
    entry.update(state=outbox.FAILED, attempts=1,
                 last_error="zzz-refused on the tracker's own terms")
    outbox.write_entry(outbox.queue_dir(target), entry)


def blocker_gone(target, key, monkeypatch):
    outbox.entry_path(outbox.queue_dir(target), key).unlink()


@pytest.mark.parametrize("standing, said", [
    (blocker_refused_at_create, outbox.PENDING),
    (blocker_failed, outbox.FAILED),
    (blocker_gone, None),
])
def test_an_entry_whose_blocker_has_not_landed_waits_without_reaching_the_tracker(
        standing, said, tmp_path, target, harness, monkeypatch):
    """Pending, its attempt counted, and its last error naming the slug and
    the blocker's state, where the blocker has one; one found nowhere is named
    in no state, which the other two cases are the control for. An entry
    waiting on nothing, queued beside it, reaching the fake is the control for
    the waiting one never reaching it."""
    blocker = filed(a_brief("zzz-blocker"), target, harness)
    waiting = filed(a_brief("zzz-waiting", [on_slug("zzz-blocker")]), target, harness)
    free = filed(a_brief("zzz-free"), target, harness)
    environment, ledger = conftest.fake_tracker(tmp_path)
    standing(target, blocker, monkeypatch)

    adapter_sweep(target, environment)

    entry = queued(target, waiting)
    assert entry["state"] == outbox.PENDING
    assert entry["attempts"] == 1
    assert "zzz-blocker" in entry["last_error"], entry["last_error"]
    named = [state for state in STATES if state in entry["last_error"]]
    assert named == ([said] if said else []), entry["last_error"]
    assert invocations_naming(ledger, waiting) == []
    assert invocations_naming(ledger, free)


def test_the_adapter_records_each_dependency_once_and_a_failed_record_is_retried(
        tmp_path, target, harness, monkeypatch):
    """Both blockers land first; the waiting brief names one by slug and one
    by the key it landed under. Recording the dependency fails, so the entry
    stays pending with its issue created; one dependency is then recorded on
    GitHub by other means, and the next sweep finds the issue rather than
    filing it again, leaves that dependency alone and adds the other — the
    one add call it makes being the control that an unrecorded one is added."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    first = filed(a_brief("zzz-first"), target, harness)
    second = filed(a_brief("zzz-second"), target, harness)
    adapter_sweep(target, environment)
    first_ref, second_ref = (receipt(target, key)["reference"] for key in (first, second))
    waiting = filed(a_brief("zzz-waiting", [on_slug("zzz-first"), on_key(second_ref)]),
                    target, harness)

    monkeypatch.setenv(conftest.TRACKER_FAIL_VARIABLE, conftest.DEPENDENCY_ADD_CALL)
    adapter_sweep(target, environment)
    assert queued(target, waiting)["state"] == outbox.PENDING
    (url,) = issues_carrying(ledger, waiting)

    conftest.rewrite_tracker_ledger(
        ledger, lambda state: state["dependencies"].__setitem__(url, [first_ref]))
    adds_before = len(dependency_adds(ledger))
    monkeypatch.delenv(conftest.TRACKER_FAIL_VARIABLE)
    adapter_sweep(target, environment)

    assert receipt(target, waiting)["reference"] == url
    assert issues_carrying(ledger, waiting) == [url]
    assert conftest.tracker_ledger(ledger)["dependencies"][url] == [first_ref, second_ref]
    assert len(dependency_adds(ledger)) == adds_before + 1


def test_an_entry_landing_on_an_item_filed_under_another_key_changes_nothing_on_it(
        tmp_path, target):
    """The fake is unchanged by the landing, dependencies included; the same
    entry with no alias, which is filed and has its dependency recorded, is
    the control that the comparison sees a change."""
    environment, ledger = conftest.fake_tracker(tmp_path)
    queue = outbox.queue_dir(target)
    payload = {"title": "zzz something to file", "body": "zzz what it says"}
    earlier = outbox.enqueue(queue, payload, {"kind": "zzz", "subject": "earlier"})
    blocking = outbox.enqueue(queue, payload, {"kind": "zzz", "subject": "blocking"})
    adapter_sweep(target, environment)
    earlier_url = receipt(target, earlier)["reference"]
    blocking_ref = receipt(target, blocking)["reference"]
    before = conftest.tracker_ledger(ledger)

    renamed = outbox.enqueue(queue, payload, {"kind": "zzz", "subject": "renamed"},
                             aliases=(earlier,), waits_on=[on_key(blocking_ref)])
    adapter_sweep(target, environment)

    assert receipt(target, renamed)["reference"] == earlier_url
    after = conftest.tracker_ledger(ledger)
    for held in ("issues", "dependencies", "dependency_calls", "issue_calls"):
        assert after[held] == before[held], held

    fresh = outbox.enqueue(queue, payload, {"kind": "zzz", "subject": "fresh"},
                           waits_on=[on_key(blocking_ref)])
    adapter_sweep(target, environment)
    fresh_url = receipt(target, fresh)["reference"]
    assert conftest.tracker_ledger(ledger)["dependencies"][fresh_url] == [blocking_ref]


# ==========================================================================
# A configured command
# ==========================================================================


RECORDING_COMMAND = '''
import json, sys

journal, prefix, mode = sys.argv[1:4]
document = json.loads(sys.stdin.read())
with open(journal, "a", encoding="utf-8") as handle:
    handle.write(json.dumps(document) + "\\n")
if mode == "weak" and document.get(@BLOCKERS@):
    sys.stderr.write(prefix + " zzz-recorded-only-as-a-mention\\n")
print("zzz-ref-" + document["key"])
'''


def recording_command(tmp_path: Path, journal: Path, mode: str) -> str:
    """A sync command recording each document it is handed, which ignores the
    blockers and lands every entry; in `weak` mode it says, under the prefix
    the harness declares, that it recorded a dependency only weakly."""
    script = tmp_path / "file-and-record.py"
    script.write_text(RECORDING_COMMAND.replace("@BLOCKERS@", repr(BLOCKERS)),
                      encoding="utf-8")
    return conftest.interpreter_command(
        script, str(journal), command_transport.WEAK_DEPENDENCY_PREFIX, mode)


@pytest.mark.parametrize("mode", ["weak", "quiet"])
def test_a_configured_command_is_handed_the_blockers_and_a_weak_dependency_is_named(
        mode, tmp_path, target, harness, capsys):
    """The waiting entry's document carries each blocker's reference — the
    slug's landed reference and the key as written — and the list as written
    in its payload; the blocker's, waiting on nothing, carries no list, and
    the entry written down after landing carries none either. A command that
    said a dependency was recorded weakly lands the entry, and the sweep's
    report and l5-sync's both name what it said; the quiet command is the
    control for that note being absent."""
    blocker = filed(a_brief("zzz-blocker"), target, harness)
    waits = [on_slug("zzz-blocker"), on_key(ELSEWHERE)]
    waiting = filed(a_brief("zzz-waiting", waits), target, harness)
    journal = tmp_path / "handed.jsonl"
    config = {outbox_sweep.COMMAND_KEY: recording_command(tmp_path, journal, mode)}

    summary = outbox_sweep.sweep(target, config, REPO_ROOT)

    handed = {document["key"]: document for document in
              map(json.loads, journal.read_text(encoding="utf-8").splitlines())}
    assert handed[waiting][BLOCKERS] == [receipt(target, blocker)["reference"], ELSEWHERE]
    assert handed[waiting]["payload"][BLOCKED_BY] == waits
    assert BLOCKERS not in handed[blocker]
    landed = receipt(target, waiting)
    assert landed["state"] == outbox.LANDED
    assert BLOCKERS not in landed
    assert landed[outbox.WAITS_ON][0][ENTRY_FIELD] == blocker

    weak = [note for note in summary.notes if "zzz-recorded-only-as-a-mention" in note]
    if mode == "quiet":
        assert weak == []
        return
    assert len(weak) == 1 and waiting in weak[0], summary.notes
    assert weak[0] in outbox_sweep.render(summary)
    conftest.load_script("l5-sync").report(summary, outbox.queue_dir(target))
    assert weak[0] in capsys.readouterr().out
