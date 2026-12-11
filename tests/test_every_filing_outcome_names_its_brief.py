"""story-311 validation: filing a brief by hand names that brief in every
outcome, by the tracker's own key wherever one is known and otherwise by the
queue's key, said to be the queue's.

A session that filed a brief, or found it filed, has to be able to say which
brief that is: a plan records which brief carries a gap, and a developer looks
it up. So each case here drives one outcome of `brief_filing.file_brief` for
real, over a target and a harness root this module builds, and reads the
report the entry point prints for it.

A brief the tracker is known to hold is named by the tracker's key and its
title, and one still waiting in the queue is named by its key there as well,
said to be the queue's. One this machine alone holds is named by the queue's
key, and the report says whose key that is, since no tracker answers to it.
One that was refused or lost is held nowhere and is named by its title. Each
of those is what the others are told apart from, so no case stands on its own
silence.

The last section is what the planner and the file-a-brief skill are told to do
with that name. Nothing here reaches a tracker.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import brief_filing
import conftest
import filed_query
import outbox
from test_a_filing_reader_answers_when_its_shape_cannot_be_loaded import (
    ENTRY_SHAPE,
    broken,
)
from test_a_renamed_kind_keeps_its_filed_briefs import (
    OLD_NAME,
    RENAMED,
    filed_before_the_rename,
    recording,
)
from test_inspection import REPO_ROOT, brief, flattened, planted, target_repository
from test_the_assist_agent_files_a_brief import SKILL_TEXT, entries, key_of, report_text
from test_the_kinds_a_brief_is_filed_under_are_stated_once import (
    FIELD,
    harness_declaring,
)

#: The brief every case files, its title worded so that nothing else says it.
THE_BRIEF = brief(**{FIELD: RENAMED}, title="zzz-the-brief a developer asked to file",
                  slug="zzz-the-brief")
KEY = key_of(THE_BRIEF)
TITLE = THE_BRIEF["title"]

#: What the tracker calls the item it already holds, and that item's key.
ON_THE_TRACKER = {"key": "https://tracker.invalid/issues/17",
                  "title": "zzz-what-the-tracker calls the same work",
                  "paths": THE_BRIEF["paths"], "filed_under": [KEY]}

#: What says a key is the queue's rather than a tracker's.
THE_QUEUES = "local queue's"


@pytest.fixture
def root(tmp_path) -> Path:
    """A harness root whose list of kinds records one kind's former name, its
    schemas a copy a case may break."""
    return harness_declaring(tmp_path, recording([OLD_NAME]), name="files-briefs")


@pytest.fixture
def target(tmp_path) -> Path:
    return target_repository(tmp_path)


def filed(one: dict, target: Path, root: Path, **config):
    """`one` filed by hand, and what the report says of it."""
    outcome = brief_filing.file_brief(one, config, target, root)
    return outcome, report_text(outcome)


def naming(said: str, key: str) -> str:
    """The one line of a report that names `key`."""
    lines = [line for line in said.splitlines() if key in line]
    assert len(lines) == 1, said
    return lines[0]


# ==========================================================================
# A brief a tracker is known to hold
# ==========================================================================


def reported_by_the_tracker(target: Path, tmp_path: Path) -> tuple[str, str, dict]:
    command, _ = conftest.fake_filed_query(tmp_path / "query", [ON_THE_TRACKER])
    return (ON_THE_TRACKER["key"], ON_THE_TRACKER["title"],
            {filed_query.COMMAND_KEY: command})


def landed_by_this_harness(target: Path, tmp_path: Path) -> tuple[str, str, dict]:
    planted(target, THE_BRIEF, outbox.LANDED)
    reference, problem = outbox.landed_reference(target, KEY)
    assert reference, problem
    return reference, TITLE, {}


def landed_under_its_kinds_former_name(target: Path, tmp_path: Path) -> tuple[str, str, dict]:
    former = filed_before_the_rename(THE_BRIEF)
    planted(target, former, outbox.LANDED)
    reference, problem = outbox.landed_reference(target, key_of(former))
    assert reference, problem
    return reference, TITLE, {}


AN_ITEM_ALREADY_MADE = "https://tracker.invalid/issues/23"


def waiting_with_an_item_already_made(target: Path, tmp_path: Path) -> tuple[str, str, dict]:
    """An earlier attempt made the issue and failed before it was finished."""
    planted(target, THE_BRIEF, outbox.PENDING)
    path = outbox.entry_path(outbox.queue_dir(target), KEY)
    entry = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**entry, "attempts": 1,
                                "reference": AN_ITEM_ALREADY_MADE}), encoding="utf-8")
    return AN_ITEM_ALREADY_MADE, TITLE, {}


#: Each way the tracker is known to hold the brief, and the outcome it ends in.
KNOWN_TO_THE_TRACKER = {
    "reported-by-the-tracker": (reported_by_the_tracker, brief_filing.ALREADY_FILED),
    "landed-by-this-harness": (landed_by_this_harness,
                               brief_filing.ALREADY_FILED_LOCALLY),
    "landed-under-its-kinds-former-name": (landed_under_its_kinds_former_name,
                                           brief_filing.ALREADY_FILED_LOCALLY),
    "waiting-with-an-item-already-made": (waiting_with_an_item_already_made,
                                          brief_filing.ALREADY_QUEUED),
}


@pytest.mark.parametrize("way", sorted(KNOWN_TO_THE_TRACKER))
def test_a_brief_the_tracker_holds_is_named_by_the_trackers_own_key_and_its_title(
        way, target, root, tmp_path):
    prepares, ends_in = KNOWN_TO_THE_TRACKER[way]
    tracker_key, title, config = prepares(target, tmp_path)

    outcome, said = filed(THE_BRIEF, target, root, **config)

    assert outcome.outcome == ends_in, outcome
    assert outcome.tracker_key == tracker_key
    assert title in naming(said, tracker_key), said


# ==========================================================================
# A brief only this machine holds
# ==========================================================================


def test_a_brief_newly_filed_is_named_by_its_title_and_the_queues_key(target, root):
    """And told that the key is the queue's and the tracker gives its own."""
    outcome, said = filed(THE_BRIEF, target, root)

    assert outcome.outcome == brief_filing.FILED, outcome
    assert outcome.key == KEY and outcome.tracker_key == ""
    assert KEY in said and TITLE in said, said
    assert THE_QUEUES in said and brief_filing.KEY_STILL_TO_COME in said, said


def test_a_brief_waiting_in_the_queue_is_named_by_its_key_there(target, root):
    """The control is the case above in which an earlier attempt already made
    its item, where the tracker's key names it."""
    planted(target, THE_BRIEF, outbox.PENDING)

    outcome, said = filed(THE_BRIEF, target, root)

    assert outcome.outcome == brief_filing.ALREADY_QUEUED, outcome
    assert outcome.tracker_key == ""
    assert TITLE in said, said
    named = naming(said, KEY)
    assert THE_QUEUES in named and brief_filing.KEY_STILL_TO_COME in named, said


def test_a_brief_whose_entry_cannot_be_judged_is_named_by_its_key_in_the_queue(
        target, root):
    planted(target, THE_BRIEF, outbox.PENDING)
    broken(root, ENTRY_SHAPE, "missing")

    outcome, said = filed(THE_BRIEF, target, root)

    assert outcome.outcome == brief_filing.QUEUE_UNJUDGED, outcome
    assert TITLE in said, said
    assert THE_QUEUES in naming(said, KEY), said


# ==========================================================================
# A brief nothing holds
# ==========================================================================

#: Each way a brief is refused before anything is asked, as what the document
#: departs in and the outcome it ends in.
REFUSED = {
    "malformed": ({"severity": "zzz-not-a-severity"}, brief_filing.MALFORMED),
    "a-kind-since-replaced": ({FIELD: OLD_NAME}, brief_filing.REPLACED_KIND),
    "a-workflow-nothing-defines": ({"workflow": "zzz-no-such-workflow"},
                                   brief_filing.UNKNOWN_WORKFLOW),
    "a-blocker-nothing-answers-to": ({"blocked_by": [{"slug": "zzz-no-such-brief"}]},
                                     brief_filing.BLOCKERS_REFUSED),
}


@pytest.mark.parametrize("way", sorted(REFUSED))
def test_a_refused_brief_is_named_by_its_title(way, target, root):
    departing, ends_in = REFUSED[way]

    outcome, said = filed({**THE_BRIEF, **departing}, target, root)

    assert outcome.outcome == ends_in, outcome
    assert TITLE in said, said
    assert entries(target) == []


def test_a_brief_whose_shape_could_not_be_read_is_named_by_its_title(target, root):
    broken(root, brief_filing.BRIEF_SCHEMA, "missing")

    outcome, said = filed(THE_BRIEF, target, root)

    assert outcome.outcome == brief_filing.SHAPE_UNREADABLE, outcome
    assert TITLE in said, said


def test_a_brief_the_queue_lost_is_named_by_its_title_and_by_no_key(
        target, root, monkeypatch):
    """Nothing holds it, so a key would name nothing. The case of a brief
    newly filed is the control, whose report carries the same key."""
    monkeypatch.setattr(outbox, "enqueue", lambda *asked, **keywords: "")

    outcome, said = filed(THE_BRIEF, target, root)

    assert outcome.outcome == brief_filing.LOST_BY_THE_QUEUE, outcome
    assert TITLE in said and KEY not in said, said


# ==========================================================================
# What the planner and the skill are told to do with the name
# ==========================================================================


@pytest.mark.parametrize("told, states", [
    ("prompts/planner.md",
     ("by the brief's title and the key the filing reported for it",
      "the tracker's own key where the report gives one",
      "otherwise the queue's, said to be the queue's")),
    ("the-file-a-brief-skill",
     ("its title and the key the report gives for it",
      "the tracker's own where there is one",
      "otherwise the queue's, said to be the queue's")),
])
def test_a_gaps_brief_is_to_be_named_by_its_title_and_the_key_reported_for_it(
        told, states):
    """Each is handed to an agent that acts on it: the entry a plan carries
    for a gap names the brief a later reader has to find."""
    text = flattened(SKILL_TEXT if told == "the-file-a-brief-skill"
                     else (REPO_ROOT / told).read_text(encoding="utf-8"))
    for one in states:
        assert one in text, one
