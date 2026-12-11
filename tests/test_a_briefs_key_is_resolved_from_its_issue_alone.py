"""Validation for #691: a brief's key is resolved from its issue alone.

Naming a story by its brief, as in `l5-run 673`, asks the tracker which issue
that names and nothing else about it. A built-in adapter therefore answers
from the issue, with the reads that tell whether an address names an issue at
home or elsewhere, and reads nothing of the brief the issue holds: no board,
and nothing a fetch would refuse the brief for.

This module drives both adapters against their fakes through the harness's
own resolution and fetch, and holds:

  * **what a resolution asks for.** For a key written as a number, as `#` and
    a number, and as the address of an issue at home and elsewhere, the
    requests the fake recorded are the read of the issue and what placing it
    takes, worked out by hand, and the key and label are the ones a fetch of
    the same issue answers. The control is that fetch, whose own requests on
    GitHub, where the brief's parts are on a board, read the board.

  * **an issue whose brief a fetch refuses.** Two labels each naming a kind,
    two labels in one GitLab scope, an encoded copy that cannot be decoded and
    a GitHub board that cannot be read each stop a fetch of the issue and not
    the resolving of its key. The control in each case is the same fetch
    before the issue was changed, which answers the brief.

  * **an issue that cannot be read** is the one failure a resolution has: the
    key is answered as typed, with what the tracker's own tool said.

  * **a repository's own command** is handed the same document, byte for byte,
    to resolve a key and to fetch a brief, and its answer is read for a
    resolution whether or not it carries a brief.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

import pytest

import brief_fetch
import conftest
import tracker
import tracker_jobs
from test_a_filed_brief_is_held_once_where_its_tracker_keeps_it import (
    A_REQUIRED_PART,
    KIND,
    ON_EACH_TRACKER,
    Held,
    a_brief,
    a_tracker,
    corrected_value,
    filed_value,
    held,
    marker,
    scoped,
)
from test_brief_fetch import (  # noqa: F401 - the fixture harness root and its idioms
    COMMAND_KEY,
    ONE_KEY,
    answering,
    harness,
    read_one_document,
    recording,
)
from test_brief_fetch import a_brief as a_commands_brief

# ===========================================================================
# What a resolution asks for
# ===========================================================================

#: Another repository, and another project, holding the issue elsewhere.
ANOTHER_REPOSITORY = "https://elsewhere.invalid/xyzzy-owner/xyzzy-other"
ANOTHER_PROJECT = "xyzzy-elsewhere/xyzzy-other"


def copied_elsewhere_on_github(held: Held) -> str:
    """The first issue's text on an issue of another repository, answered by
    that issue's address."""
    return conftest.seed_tracker_issue_elsewhere(held.ledger, ANOTHER_REPOSITORY, 17,
                                                 body=held.body())


def copied_elsewhere_on_gitlab(held: Held) -> str:
    """The first issue's description and labels on an issue of another
    project, answered by that issue's address."""
    conftest.rewrite_glab_ledger(
        held.ledger, lambda state: state["projects"].update(
            {ANOTHER_PROJECT: max(state["projects"].values()) + 1}))
    number = conftest.seed_glab_issue(held.ledger, description=held.body(),
                                      labels=held.labels(), project=ANOTHER_PROJECT)
    return conftest.glab_issue_address(number, ANOTHER_PROJECT)


#: What each tracker is asked to resolve a key, by how the key is written: the
#: read of the issue, and what finding and placing it takes. On GitHub a number
#: takes the issue alone, an address the repository a bare number resolves to
#: as well, and an address elsewhere that repository's current address too. On
#: GitLab a number takes the project glab resolves it in, since these settings
#: name none, and an address takes where that GitLab's pages start and the
#: same project.
ASKED_FOR = {
    "github": {
        "a-number": [conftest.ISSUE_VIEW_CALL],
        "a-hash-and-number": [conftest.ISSUE_VIEW_CALL],
        "an-address-at-home": [conftest.ISSUE_VIEW_CALL, conftest.REPOSITORY_READ_CALL],
        "an-address-elsewhere": [conftest.ISSUE_VIEW_CALL, conftest.REPOSITORY_READ_CALL,
                                 conftest.REPOSITORY_ADDRESS_READ_CALL]},
    "gitlab": {
        "a-number": [conftest.GLAB_PROJECT_READ, conftest.GLAB_ISSUE_READ],
        "a-hash-and-number": [conftest.GLAB_PROJECT_READ, conftest.GLAB_ISSUE_READ],
        "an-address-at-home": [conftest.GLAB_USER_READ, conftest.GLAB_ISSUE_READ,
                               conftest.GLAB_PROJECT_READ],
        "an-address-elsewhere": [conftest.GLAB_USER_READ, conftest.GLAB_ISSUE_READ,
                                 conftest.GLAB_PROJECT_READ]}}

ELSEWHERE = {"github": copied_elsewhere_on_github, "gitlab": copied_elsewhere_on_gitlab}


def written_as(form: str, name: str, held: Held) -> tuple[str, str]:
    """A key naming an issue holding a brief, written as `form` says, and the
    key it resolves to: the issue's number at home, its address elsewhere."""
    address = held.file(a_brief())
    if form == "an-address-elsewhere":
        elsewhere = ELSEWHERE[name](held)
        return elsewhere, elsewhere
    number = address.rsplit("/", 1)[1]
    return {"a-number": number, "a-hash-and-number": f"#{number}",
            "an-address-at-home": address}[form], number


@pytest.mark.parametrize("form", list(ASKED_FOR["github"]))
@pytest.mark.parametrize("columns", [True], ids=["every-column"])
@ON_EACH_TRACKER
def test_a_key_is_resolved_from_its_issue_and_what_placing_it_takes(
        name, columns, form, held):
    """The requests are the fake's own record of them, held to the whole list
    worked out above, so a read of the board or of anything else would show.

    The fetch beside it is of the same key under the same settings. On GitHub
    it reads the board, where the brief's parts are held, which is the control
    for the resolution reading none; on GitLab those parts are labels on the
    issue, so a fetch asks nothing more there either."""
    key, named = written_as(form, name, held)
    before = len(held.calls())

    resolved = held.resolve(key)

    asked = held.calls()[before:]
    assert sorted(asked) == sorted(ASKED_FOR[name][form])
    answer = held.job(tracker.QUERY, {"key": key})
    assert answer.returncode == 0, answer.stderr
    fetched = json.loads(answer.stdout)
    assert resolved == brief_fetch.Resolved(fetched["key"], fetched["label"])
    assert resolved.key == named
    assert "brief" in fetched
    if name == "github":
        assert conftest.BOARD_FILTER_CALL in held.calls()[before + len(asked):]


# ===========================================================================
# An issue whose brief a fetch refuses
# ===========================================================================

def two_kinds(held: Held) -> None:
    held.set_labels([*held.own_labels(), held.kind_label(filed_value(KIND)),
                     held.kind_label(corrected_value(KIND))])


def two_labels_in_one_scope(held: Held) -> None:
    held.set_labels([*held.labels(), scoped(A_REQUIRED_PART, corrected_value(A_REQUIRED_PART))])


def a_copy_nothing_can_decode(held: Held) -> None:
    held.set_body("\n".join([held.body(), marker(tracker_jobs.PAYLOAD_MARKER_PREFIX,
                                                 "xyzzy: no encoded copy")]))


def a_board_that_cannot_be_read(held: Held) -> None:
    held.environment[conftest.TRACKER_FAIL_VARIABLE] = conftest.BOARD_FILTER_CALL


@dataclass(frozen=True)
class Refusing:
    """One way a fetch of a filed brief is refused: the tracker, whether its
    parts are held in columns, and what is changed after it was filed."""

    name: str
    columns: bool
    change: Callable[[Held], None]


REFUSED = {
    "two-kinds-on-github": Refusing("github", False, two_kinds),
    "two-kinds-on-gitlab": Refusing("gitlab", False, two_kinds),
    "two-labels-in-one-gitlab-scope": Refusing("gitlab", True, two_labels_in_one_scope),
    "an-undecodable-copy-on-github": Refusing("github", False, a_copy_nothing_can_decode),
    "an-undecodable-copy-on-gitlab": Refusing("gitlab", False, a_copy_nothing_can_decode),
    "a-github-board-that-cannot-be-read": Refusing("github", True, a_board_that_cannot_be_read),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_a_key_is_resolved_where_a_fetch_of_its_brief_is_refused(case, tmp_path, harness):
    refusing = REFUSED[case]
    one = a_tracker(refusing.name, tmp_path, harness, refusing.columns)
    address = one.file(a_brief())
    number = address.rsplit("/", 1)[1]
    # The control: the brief is fetched as it was filed, so the refusal below
    # is the change's.
    whole = one.fetch(address)
    assert whole.fetched, whole.reason

    refusing.change(one)

    assert not one.fetch(address).fetched
    for key in (address, number):
        assert one.resolve(key) == brief_fetch.Resolved(number, f"#{number}"), key


#: The read of an issue each tracker refuses, and the words the fake's refusal
#: carries.
ISSUE_READS = {
    "github": (conftest.TRACKER_FAIL_VARIABLE, conftest.ISSUE_VIEW_CALL,
               "the stub was told to fail at issue view"),
    "gitlab": (conftest.GLAB_FAIL_VARIABLE, conftest.GLAB_ISSUE_READ,
               conftest.GLAB_TOLD_TO_REFUSE)}


@pytest.mark.parametrize("columns", [False], ids=["no-column"])
@ON_EACH_TRACKER
def test_a_key_whose_issue_cannot_be_read_is_answered_as_typed_with_what_was_said(
        name, columns, held):
    address = held.file(a_brief())
    variable, call, said = ISSUE_READS[name]
    held.environment[variable] = call

    unresolved = held.resolve(address)

    assert (unresolved.key, unresolved.label) == (address, "")
    assert said in unresolved.reason, unresolved.reason
    # The control: the same key, that read answered, resolves and says nothing.
    del held.environment[variable]
    assert held.resolve(address).reason == ""


# ===========================================================================
# A repository's own command
# ===========================================================================

def test_a_configured_command_is_handed_the_same_document_to_resolve_a_key_as_to_fetch_it(
        tmp_path, harness):
    """Each question is what a command recorded reading on stdin, so a word
    added to one of them for a resolution would tell the two apart."""
    questions = {}
    for asking in ("resolve", "fetch"):
        transcript = tmp_path / f"{asking}-question"
        command = recording(tmp_path / asking, transcript, a_commands_brief())
        config = {COMMAND_KEY: conftest.fake_command(command)}
        getattr(brief_fetch, asking)(ONE_KEY, config, tmp_path, harness)
        assert read_one_document(transcript) == {"key": ONE_KEY}
        questions[asking] = transcript.read_bytes()

    assert questions["resolve"] == questions["fetch"]


#: Answers a command may give today, and the key and label each resolves to.
COMMAND_ANSWERS = {
    "a-brief-a-key-and-a-label": ({"brief": a_commands_brief(), "key": "item-17",
                                   "label": "#17"}, "item-17", "#17"),
    "a-key-and-a-label-and-no-brief": ({"key": "item-17", "label": "#17"}, "item-17", "#17"),
    "a-key-alone": ({"key": "item-17"}, "item-17", ""),
    "a-brief-and-no-key": ({"brief": a_commands_brief()}, ONE_KEY, ""),
}


@pytest.mark.parametrize("case", sorted(COMMAND_ANSWERS))
def test_a_configured_commands_answer_is_read_for_the_key_whatever_else_it_carries(
        case, tmp_path, harness):
    """An answer naming no key leaves the key as typed and says why; every
    other one resolves and says nothing, so each is the other's control."""
    document, key, label = COMMAND_ANSWERS[case]
    command = answering(tmp_path / "fake", document)

    resolved = brief_fetch.resolve(ONE_KEY, {COMMAND_KEY: conftest.fake_command(command)},
                                   tmp_path, harness)

    assert (resolved.key, resolved.label) == (key, label)
    assert bool(resolved.reason) is ("key" not in document)
