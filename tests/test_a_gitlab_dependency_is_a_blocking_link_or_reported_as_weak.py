"""A GitLab brief's blockers are recorded as blocking links, or as related
links reported as weak, and never twice.

GitLab records one issue blocking another only on its Premium and Ultimate
tiers, so the adapter offers two ways, chosen by `dependency_link`:

  * **related, the default.** Each blocker becomes a related link and one
    "Blocked by" line naming it in the new issue's description, outside the
    markers; the filing lands, and says on stderr, under the prefix the
    harness reads, that the dependency was recorded only weakly, which the
    sweep's report then names. A later sweep of the same entry adds neither
    the link nor the line twice, and writes the line again where it has gone.
  * **blocking.** Each blocker is linked from its own side as blocking the new
    issue, a link already there is left alone, and a link GitLab refuses
    leaves the entry pending carrying what GitLab said.

And a filing that failed after its issue was created, while recording its
blockers, is finished by the next sweep on that same issue.

The fake `glab` answers as GitLab does where the two designs differ: on its
Free tier it refuses a blocking link, on Premium it accepts one, and it holds
one link between two issues whichever way it was made. What each case holds
is read from the fake's record of the links, the descriptions and the
requests, not from the adapter's report. Every absence sits beside the case
in which the same reading finds what it looks for.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import command_transport
import conftest
import gitlab_tracker
import outbox
import outbox_sweep
import tracker
import tracker_jobs
import test_inspection as producer
from test_a_brief_waits_for_the_briefs_it_is_blocked_by import on_key, queued, receipt

setting = conftest.gitlab_setting

REPO_ROOT = Path(gitlab_tracker.__file__).resolve().parents[1]
DEPENDENCY_LINK = setting("dependency_link")
DEFAULTS = gitlab_tracker.ADAPTER.defaults()

#: The two ways, read from the adapter. Each case names the one it is about
#: rather than resting on which is the default; that each value, the default
#: included, does what it says is
#: `tests/test_each_gitlab_setting_governs_what_the_adapter_does.py`'s to hold.
RELATED = gitlab_tracker.RELATES_TO
BLOCKING = gitlab_tracker.BLOCKS
RELATED_MODE = {DEPENDENCY_LINK: RELATED}
BLOCKING_MODE = {DEPENDENCY_LINK: BLOCKING}
WEAK = command_transport.WEAK_DEPENDENCY_PREFIX

KEY = "xyzzy-waiting-key"
KEY_MARKER = tracker_jobs.marker_line(tracker_jobs.KEY_MARKER_PREFIX + KEY)
ANOTHER_PROJECT = "xyzzy-elsewhere/xyzzy-subgroup/xyzzy-other"
A_PAYLOAD = {"title": "xyzzy: a brief that waits", "body": "It waits on two others."}


def blocked_by_line(address: str) -> str:
    return f"{gitlab_tracker.BLOCKED_BY} {address}"


def a_tracker_with_two_blockers(tmp_path, tier: str = conftest.GITLAB_FREE):
    """The fake holding a blocker in the remote's project, named by `#` and its
    number, and one in another project, named by its address; and the two
    references and the two addresses."""
    environment, ledger = conftest.fake_glab(tmp_path, tier=tier, projects=[ANOTHER_PROJECT])
    here = conftest.seed_glab_issue(ledger, description="a blocker of this project")
    there = conftest.seed_glab_issue(ledger, description="a blocker elsewhere",
                                     project=ANOTHER_PROJECT)
    addresses = [conftest.glab_issue_address(here),
                 conftest.glab_issue_address(there, ANOTHER_PROJECT)]
    references = [f"#{here}", addresses[1]]
    return environment, ledger, references, addresses, [
        [conftest.GLAB_REMOTE_PROJECT, here], [ANOTHER_PROJECT, there]]


def sync(environment, tmp_path, references, *, block=None, extra=None):
    return conftest.run_gitlab_job(
        tracker.SYNC, {"key": KEY, "payload": A_PAYLOAD, "blockers": references},
        conftest.gitlab_settings(**(block or RELATED_MODE)),
        {**environment, **(extra or {})}, cwd=tmp_path)


def the_filing(ledger: Path) -> tuple[list, dict]:
    """The issue the entry was filed as, by its place, and as the fake holds it."""
    (issue,) = [one for one in conftest.glab_issues(ledger)
                if KEY_MARKER in one["description"].split("\n")]
    return [issue["project"], issue["iid"]], issue


def weak_lines(answer: conftest.TrackerRun) -> list[str]:
    return [line for line in answer.stderr.splitlines() if line.startswith(WEAK)]


# ===========================================================================
# Related, the default
# ===========================================================================

def test_under_the_default_each_blocker_is_related_and_named_once_in_a_blocked_by_line(
        tmp_path):
    environment, ledger, references, addresses, blockers = a_tracker_with_two_blockers(
        tmp_path)

    filed = sync(environment, tmp_path, references)

    assert filed.returncode == 0, filed.stderr
    place, issue = the_filing(ledger)
    links = conftest.glab_ledger(ledger)["links"]
    assert sorted((one["source"], one["target"], one["link_type"]) for one in links) == \
        sorted((place, blocker, RELATED) for blocker in blockers)
    lines = issue["description"].split("\n")
    for address in addresses:
        assert lines.count(blocked_by_line(address)) == 1, issue["description"]
    marker = lines.index(KEY_MARKER)
    assert all(lines.index(blocked_by_line(one)) < marker for one in addresses)
    weak = weak_lines(filed)
    assert len(weak) == len(references), filed.stderr
    for reference in references:
        assert any(reference in line for line in weak), (reference, weak)


def test_a_later_sweep_of_the_same_entry_adds_neither_a_link_nor_a_line_twice(tmp_path):
    """The control is the first sweep, which adds both."""
    environment, ledger, references, _addresses, _blockers = a_tracker_with_two_blockers(
        tmp_path)
    first = sync(environment, tmp_path, references)
    assert first.returncode == 0, first.stderr
    assert conftest.glab_requests(ledger, conftest.GLAB_LINK_CREATE)
    before = conftest.glab_ledger(ledger)

    again = sync(environment, tmp_path, references)

    assert again.returncode == 0, again.stderr
    after = conftest.glab_ledger(ledger)
    assert after["links"] == before["links"]
    assert after["issues"] == before["issues"]
    made = [one["call"] for one in after["invocations"][len(before["invocations"]):]
            if one["method"] != "GET"]
    assert made == []


def test_a_blocked_by_line_gone_from_the_description_is_written_again(tmp_path):
    environment, ledger, references, addresses, _blockers = a_tracker_with_two_blockers(
        tmp_path)
    assert sync(environment, tmp_path, references).returncode == 0
    place, issue = the_filing(ledger)
    links = conftest.glab_ledger(ledger)["links"]

    def take_the_first_line_away(state: dict) -> None:
        for one in state["issues"]:
            if [one["project"], one["iid"]] == place:
                one["description"] = one["description"].replace(
                    blocked_by_line(addresses[0]) + "\n", "", 1)
    conftest.rewrite_glab_ledger(ledger, take_the_first_line_away)
    assert blocked_by_line(addresses[0]) not in the_filing(ledger)[1]["description"]

    again = sync(environment, tmp_path, references)

    assert again.returncode == 0, again.stderr
    lines = the_filing(ledger)[1]["description"].split("\n")
    for address in addresses:
        assert lines.count(blocked_by_line(address)) == 1, lines
    assert conftest.glab_ledger(ledger)["links"] == links


def test_the_sweeps_report_names_a_dependency_recorded_weakly(tmp_path):
    """Driven through the harness's own sweep of its outbox: the waiting entry
    lands and the sweep's report names it with the blocker it recorded weakly.
    The control is the same sweep under blocking links on Premium, whose report
    names no such dependency."""
    for mode, tier in ((RELATED, conftest.GITLAB_FREE), (BLOCKING, conftest.GITLAB_PREMIUM)):
        directory = tmp_path / mode
        environment, ledger = conftest.fake_glab(directory, tier=tier)
        blocker = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))
        target = producer.target_repository(directory)
        key = outbox.enqueue(outbox.queue_dir(target), dict(A_PAYLOAD),
                             {"kind": "xyzzy", "subject": "waiting"},
                             waits_on=[on_key(blocker)])

        with conftest.glab_environment(environment):
            summary = outbox_sweep.sweep(target, conftest.gitlab_block(
                **{DEPENDENCY_LINK: mode}), REPO_ROOT)

        assert receipt(target, key)["state"] == outbox.LANDED, (mode, summary)
        named = [note for note in summary.notes if key in note and blocker in note]
        if mode == BLOCKING:
            assert named == [], summary.notes
            continue
        assert len(named) == 1, summary.notes
        assert named[0] in outbox_sweep.render(summary)


# ===========================================================================
# Blocking
# ===========================================================================

def test_under_blocks_each_blocker_is_linked_from_its_own_side_as_blocking_the_issue(
        tmp_path):
    """No "Blocked by" line is written and nothing is reported weak; the
    control for both absences is the related case above, which writes and
    reports them."""
    environment, ledger, references, addresses, blockers = a_tracker_with_two_blockers(
        tmp_path, tier=conftest.GITLAB_PREMIUM)

    filed = sync(environment, tmp_path, references, block=BLOCKING_MODE)

    assert filed.returncode == 0, filed.stderr
    place, issue = the_filing(ledger)
    links = conftest.glab_ledger(ledger)["links"]
    assert sorted((one["source"], one["target"], one["link_type"]) for one in links) == \
        sorted((blocker, place, BLOCKING) for blocker in blockers)
    for address in addresses:
        assert blocked_by_line(address) not in issue["description"]
    assert weak_lines(filed) == []
    asked_from = sorted(one["endpoint"].split("/")[1]
                        for one in conftest.glab_requests(ledger, conftest.GLAB_LINK_CREATE))
    projects = conftest.glab_ledger(ledger)["projects"]
    assert asked_from == sorted(str(projects[blocker[0]]) for blocker in blockers)


def test_under_blocks_a_link_already_there_is_left_alone(tmp_path):
    """The issue is already filed under the key, and one blocker already
    blocks it, linked by somebody else; the sweep links the other alone. The
    one link it makes is the control that an unlinked blocker is linked."""
    environment, ledger, references, _addresses, blockers = a_tracker_with_two_blockers(
        tmp_path, tier=conftest.GITLAB_PREMIUM)
    iid = conftest.seed_glab_issue(ledger, description=KEY_MARKER,
                                   labels=[DEFAULTS[setting("label")]])
    place = [conftest.GLAB_REMOTE_PROJECT, iid]
    conftest.rewrite_glab_ledger(ledger, lambda state: state["links"].append(
        {"id": 1, "source": blockers[0], "target": place, "link_type": BLOCKING}))

    filed = sync(environment, tmp_path, references, block=BLOCKING_MODE)

    assert filed.returncode == 0, filed.stderr
    assert len(conftest.glab_requests(ledger, conftest.GLAB_LINK_CREATE)) == 1
    links = conftest.glab_ledger(ledger)["links"]
    assert sorted((one["source"], one["target"]) for one in links) == \
        sorted((blocker, place) for blocker in blockers)


def test_a_blocking_link_gitlab_refuses_leaves_the_entry_pending_with_its_words(tmp_path):
    """Against the Free tier, which refuses a blocking link; the control is
    the same sweep against Premium, which lands the entry."""
    for tier in (conftest.GITLAB_FREE, conftest.GITLAB_PREMIUM):
        directory = tmp_path / tier
        environment, ledger = conftest.fake_glab(directory, tier=tier)
        blocker = conftest.glab_issue_address(conftest.seed_glab_issue(ledger))
        target = producer.target_repository(directory)
        queue = outbox.queue_dir(target)
        key = outbox.enqueue(queue, dict(A_PAYLOAD), {"kind": "xyzzy", "subject": "waiting"},
                             waits_on=[on_key(blocker)])

        with conftest.glab_environment(environment):
            outbox_sweep.sweep(target, conftest.gitlab_block(**BLOCKING_MODE), REPO_ROOT)

        if tier == conftest.GITLAB_PREMIUM:
            assert receipt(target, key)["state"] == outbox.LANDED
            continue
        entry = queued(target, key)
        assert entry["state"] == outbox.PENDING, entry
        assert conftest.GLAB_FREE_REFUSES_BLOCKING in entry["last_error"], entry
        assert len(conftest.glab_issues(ledger)) == 2


# ===========================================================================
# A filing that failed after its issue was created
# ===========================================================================

@pytest.mark.parametrize("mode, tier", [(RELATED, conftest.GITLAB_FREE),
                                        (BLOCKING, conftest.GITLAB_PREMIUM)])
def test_a_filing_that_failed_recording_its_blockers_is_finished_on_the_same_issue(
        mode, tier, tmp_path):
    environment, ledger, references, _addresses, blockers = a_tracker_with_two_blockers(
        tmp_path, tier=tier)
    block = {DEPENDENCY_LINK: mode}

    failed = sync(environment, tmp_path, references, block=block,
                  extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_LINK_LIST})

    assert failed.returncode == command_transport.TRANSIENT_EXIT_CODE, failed
    place, _issue = the_filing(ledger)
    assert conftest.glab_ledger(ledger)["links"] == []

    finished = sync(environment, tmp_path, references, block=block)

    assert finished.returncode == 0, finished.stderr
    assert the_filing(ledger)[0] == place
    assert len(conftest.glab_requests(ledger, conftest.GLAB_ISSUE_CREATE)) == 1
    assert len(conftest.glab_ledger(ledger)["links"]) == len(blockers)
