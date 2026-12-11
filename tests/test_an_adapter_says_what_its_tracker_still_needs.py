"""Each shipped tracker adapter says what its tracker still needs, and l5-init prints it.

Once a tracker was set up, nothing told the developer what it still needed: a
board, the fields a brief's classification is written into, the columns a
story's item moves to spelled as the board spells them, the board automation
that moves a closed brief's card to Done, and the two that push cards around
while a pull request is open. Now each adapter answers a setup job: what its
tracker still needs, each with what goes wrong until it is done and where to
do it, read from its settings and the repository's files and, when asked to
check live, from the tracker itself; and the checks it could not make, which
are never reported as met. l5-init prints the list: from the settings alone on
the run that writes the adapter's block, and checked live on every later run.

The subjects:

  * **from the settings**, for each shipped adapter, each condition it names
    while it holds and does not name once it is put right — the case built
    each way, against the same fake, which is asked nothing;
  * **live**, against the suite's fake `gh` and fake `glab` held in each wrong
    state: GitHub's Status options and classification fields, its board
    automations, the installed workflow's Actions variable and the branch its
    guard names; GitLab's board lists for each configured column's label;
    each read the fake refuses, or a `gh` that cannot be started, reported as
    not checked; and nothing written to the tracker by any of it;
  * **l5-init printing it**, from the settings on the run that writes the
    block, live on a later run with or without a terminal, a line saying the
    harness has no list under command keys, and one line with exit zero where
    the job fails, cannot start, passes its bound or answers what cannot be
    read.

Every absence asserted has its control beside it: a condition not named beside
the same case built so it holds, which names it; nothing asked of the tracker
beside a live run, which asks; nothing written beside a filing through the
same fake, which writes.
"""
from __future__ import annotations

import dataclasses
import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

import command_words
import conftest
import github_tracker
import gitlab_tracker
import harness_config
import launching
import target_init
import tracker
import tracker_jobs
from test_filed_query import declared_values

HARNESS = conftest.HARNESS_ROOT
GITHUB = github_tracker.ADAPTER
GITLAB = gitlab_tracker.ADAPTER
GH_DEFAULTS = GITHUB.defaults()
GL_DEFAULTS = GITLAB.defaults()

#: What this module supplies. Each carries `zzz`, so nothing an adapter would
#: pick for itself can be what an observation shows.
BOARD = "4917"
OWNER = GH_DEFAULTS["project_owner"]
STATUS = GH_DEFAULTS["status_field"]
INBOX = "zzz Inbox"
REVIEW = "zzz Review"
LATER = "zzz Later"
KIND = "zzz-kind"
SCOPE = "zzz-status"
A_BRANCH = "zzz-trunk"

#: The columns a story's item is moved to, at their declared defaults, by
#: their settings' names.
MOMENT_COLUMNS = {setting.name: setting.default for setting in tracker_jobs.MOMENT_SETTINGS}

#: The calls of the fake `gh` that change what it holds.
GH_WRITES = {conftest.ISSUE_CREATE_CALL, conftest.LABEL_ADD_CALL,
             conftest.LABEL_CREATE_CALL, conftest.STATUS_CREATE_CALL,
             conftest.DEPENDENCY_ADD_CALL, conftest.ISSUE_CLOSE_CALL,
             "item-add", "item-edit"}


# ==========================================================================
# Asking a setup job
# ==========================================================================


def answer_of(run: conftest.TrackerRun):
    """The two lists a setup job answered, read by the answer's declared
    reader, each item carrying every part it must."""
    assert run.returncode == 0, run.stderr
    needed, unchecked = tracker_jobs.read_setup_answer(run.stdout)
    for one in needed:
        assert one.what and one.why and one.where, one
    for one in unchecked:
        assert one.what and one.why, one
    return needed, unchecked


def names(text: str, word: str) -> bool:
    """Whether `text` names `word` whole: not as part of a longer name."""
    return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text) is not None


def naming(items, word: str) -> list:
    """The items naming `word` in what they are or where to put them right."""
    return [one for one in items if names(f"{one.what} {one.where}", word)]


def in_full(one) -> str:
    """Every part of an item, as one text."""
    return " ".join(str(part) for part in dataclasses.astuple(one))


def a_repository(directory: Path, files=()) -> Path:
    """A repository's root holding each of `files`, by its path from the root."""
    directory.mkdir(parents=True, exist_ok=True)
    for relative in files:
        path = directory.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# a file this module wrote\n", encoding="utf-8")
    return directory


def ask_github(environment, block: dict, repository: Path, *, live: bool,
               base_branch: str = ""):
    return conftest.run_tracker_job(
        tracker.SETUP, {tracker_jobs.SETUP_LIVE: live,
                        tracker_jobs.SETUP_BASE_BRANCH: base_branch},
        conftest.tracker_settings(**block), environment, cwd=repository)


def ask_gitlab(environment, block: dict, repository: Path, *, live: bool):
    return conftest.run_gitlab_job(
        tracker.SETUP, {tracker_jobs.SETUP_LIVE: live},
        conftest.gitlab_settings(**block), environment, cwd=repository)


# ==========================================================================
# From the settings
# ==========================================================================


@dataclass(frozen=True)
class Condition:
    """One thing an adapter lists from its settings or the repository's files:
    the adapter, the setting or path an item for it names, the block and the
    files under which it holds, and the block under which it is put right."""

    adapter: str
    word: str
    held: dict
    met: dict
    files: tuple = ()


ROUTING_ON = {"deferred_column": LATER}

SETTINGS_CONDITIONS = [
    Condition(GITHUB.name, "project", {}, {"project": BOARD}),
    *(Condition(GITHUB.name, f"{part}_field", {"project": BOARD},
                {"project": BOARD, f"{part}_field": f"zzz {part}"})
      for part in tracker_jobs.CLASSIFICATION),
    *(Condition(GITHUB.name, path, {}, {}, files=(path,))
      for path in github_tracker.COPIED_CLOSE_FILES),
    Condition(GITLAB.name, "status_scope", {}, {"status_scope": SCOPE}),
    *(Condition(GITLAB.name, f"{part}_scope", {}, {f"{part}_scope": f"zzz-{part}"})
      for part in tracker_jobs.CLASSIFICATION),
    *(condition for name in (GITHUB.name, GITLAB.name) for condition in (
        Condition(name, "review_column", {**ROUTING_ON, "deferring_categories": [KIND]},
                  {**ROUTING_ON, "deferring_categories": [KIND], "review_column": REVIEW}),
        Condition(name, "deferring_categories", {**ROUTING_ON, "review_column": REVIEW},
                  {**ROUTING_ON, "review_column": REVIEW,
                   "deferring_categories": [KIND]}),
    )),
]


def from_settings(adapter: str, block: dict, repository: Path, tmp_path: Path):
    """What `adapter` lists from `block` and the repository's files alone,
    against a fake that must be asked nothing."""
    if adapter == GITHUB.name:
        environment, ledger = conftest.fake_tracker(tmp_path / "fake-gh")
        needed, unchecked = answer_of(ask_github(environment, block, repository,
                                                 live=False))
        assert conftest.tracker_attempts(ledger) == []
    else:
        environment, ledger = conftest.fake_glab(tmp_path / "fake-glab")
        needed, unchecked = answer_of(ask_gitlab(environment, block, repository,
                                                 live=False))
        assert conftest.glab_requests(ledger) == []
    assert unchecked == []
    return needed


@pytest.mark.parametrize("condition", SETTINGS_CONDITIONS,
                         ids=lambda one: f"{one.adapter}-{one.word}")
def test_from_its_settings_an_adapter_lists_each_thing_still_needed_while_it_holds(
        condition, tmp_path):
    """Named while it holds, and not named once it is put right; asked of the
    settings alone, neither fake is asked anything."""
    held = from_settings(condition.adapter, condition.held,
                         a_repository(tmp_path / "held", condition.files),
                         tmp_path / "held-fake")
    met = from_settings(condition.adapter, condition.met,
                        a_repository(tmp_path / "met"), tmp_path / "met-fake")
    assert naming(held, condition.word), held
    assert not naming(met, condition.word), met


@pytest.mark.parametrize("adapter", [GITHUB.name, GITLAB.name])
def test_routing_is_not_listed_while_routing_is_off(adapter, tmp_path):
    """With no deferred column, routing is off, and neither its review column
    nor its kinds to defer is listed, empty as both are. The cases above, with
    routing on, name both."""
    needed = from_settings(adapter, {}, a_repository(tmp_path / "off"), tmp_path)
    for word in ("review_column", "deferring_categories"):
        assert not naming(needed, word), needed


@pytest.mark.parametrize("path", github_tracker.COPIED_CLOSE_FILES)
def test_a_copied_close_file_is_named_while_closing_is_off_without_calling_it_a_second_closer(
        path, tmp_path):
    """With closing merged briefs switched off the harness closes no brief, so
    a copied close-brief file is still named, but what it says names the
    setting that switched closing off and names no workflow of the harness as
    doing the file's job. The control for that absence is the same file with
    closing on, whose item does name the installed workflow: the absence is
    then the setting's doing, not an item that names nothing."""
    installed = github_tracker.CLOSE_WORKFLOW.installs_to
    key = tracker_jobs.CLOSE_MERGED_BRIEFS_KEY

    def items_naming_the_file(setting: str, case: str) -> list:
        needed = from_settings(GITHUB.name, {key: setting},
                               a_repository(tmp_path / case, (path,)),
                               tmp_path / f"{case}-fake")
        found = naming(needed, path)
        assert found, needed
        return found

    for one in items_naming_the_file(tracker_jobs.CLOSE_OFF, "off"):
        assert names(one.why, key), one
        assert installed not in in_full(one), one

    for one in items_naming_the_file(tracker_jobs.CLOSE_ON, "on"):
        assert installed in in_full(one), one


def test_from_its_settings_github_says_the_columns_must_match_the_boards_status_options(
        tmp_path):
    """With a board named and nothing read from it, one item names the
    board's Status field and every column a filing or a story's move sets,
    each as configured. With no board there is nothing to match, and live the
    board itself is read instead (the live cases below), so neither lists it."""
    columns = [INBOX, *MOMENT_COLUMNS.values()]

    def matching(needed):
        return [one for one in needed
                if names(in_full(one), STATUS)
                and all(column in in_full(one) for column in columns)]

    on_a_board = from_settings(GITHUB.name, {"project": BOARD, "new_item_column": INBOX},
                               a_repository(tmp_path / "board"), tmp_path / "a")
    assert len(matching(on_a_board)) == 1, on_a_board
    no_board = from_settings(GITHUB.name, {"new_item_column": INBOX},
                             a_repository(tmp_path / "no-board"), tmp_path / "b")
    assert matching(no_board) == []

    environment, _ = conftest.fake_tracker(tmp_path / "live", projects=a_board(
        [INBOX, *MOMENT_COLUMNS.values()]))
    live, _ = answer_of(ask_github(environment, {"project": BOARD, "new_item_column": INBOX},
                                   a_repository(tmp_path / "live-repo"), live=True))
    assert matching(live) == []


# ==========================================================================
# GitHub, live
# ==========================================================================


def a_board(options, *, fields: dict | None = None, automations: dict | None = None,
            status: str | None = STATUS) -> dict:
    """The board numbered `BOARD` its default owner owns: a Status field
    offering `options` (none where `status` is None), each of `fields`, by its
    name, offering the options it maps that name to, and its automations, each
    on or off."""
    held = [{"id": "PVTF_title", "name": "Title", "type": "TITLE"}]
    if status is not None:
        held.append({"id": "PVTSSF_status", "name": status, "type": "SINGLE_SELECT",
                     "options": [{"id": f"PVTSSO_{index}", "name": name}
                                 for index, name in enumerate(options)]})
    held += [{"id": f"PVTSSF_{index}", "name": name, "type": "SINGLE_SELECT",
              "options": [{"id": f"PVTSSO_{index}_{at}", "name": offered}
                          for at, offered in enumerate(offers)]}
             for index, (name, offers) in enumerate((fields or {}).items())]
    return {f"{OWNER}/{BOARD}": {
        "id": "PVT_zzz", "title": "the board this module wrote", "fields": held,
        "items": [], "workflows": conftest.board_automations(automations or {})}}


#: Every column configured at the defaults, which a live check holds the
#: Status options to.
CONFIGURED = list(MOMENT_COLUMNS.values())


def live_github(tmp_path: Path, projects: dict, *, block: dict | None = None,
                files=(), refused: str = "", base_branch: str = "",
                variables=(), organization_variables=(),
                default_branch: str | None = None):
    """What GitHub's adapter answers live, the fake holding `projects`, the
    repository's own Actions `variables` and its organization's
    `organization_variables` shared with it, the repository holding `files`,
    and the fake's ledger."""
    environment, ledger = conftest.fake_tracker(tmp_path / "fake", projects=projects)
    if refused:
        environment[conftest.TRACKER_FAIL_VARIABLE] = refused

    def held(state):
        state["variables"] = list(variables)
        state["organization_variables"] = list(organization_variables)
        if default_branch is not None:
            state["default_branch"] = default_branch
    conftest.rewrite_tracker_ledger(ledger, held)
    repository = a_repository(tmp_path / "repository", files)
    needed, unchecked = answer_of(ask_github(
        environment, {"project": BOARD} if block is None else block, repository,
        live=True, base_branch=base_branch))
    return SimpleNamespace(needed=needed, unchecked=unchecked, ledger=ledger)


def column_items(needed, column: str) -> list:
    return [one for one in needed if names(one.what, STATUS) and column in one.what]


def test_live_github_names_every_configured_column_the_status_field_has_no_option_for(
        tmp_path):
    """A column the board's Status field lacks is named, with every option the
    board does have; a column it offers spelled any other way, letter case
    included, is lacked as well; and a column it offers exactly is not named."""
    missing, recased, *offered = CONFIGURED
    options = [recased.swapcase(), *offered, "zzz Done"]
    found = live_github(tmp_path, a_board(options))
    for column in (missing, recased):
        (item,) = column_items(found.needed, column)
        for option in options:
            assert option in in_full(item), (option, item)
    for column in offered:
        assert column_items(found.needed, column) == [], column


def test_live_github_names_a_classification_field_the_board_lacks(tmp_path):
    """A configured field the board has no field for is named; one it has,
    matched with spaces and letter case ignored as a filing matches it, is
    not, offering an option for every severity a brief may carry, as it must
    to be lacking nothing."""
    lacked, held = "zzz Category", "zzz Severity"
    found = live_github(
        tmp_path, a_board(CONFIGURED, fields={
            held.upper().replace(" ", ""): declared_values("severity")}),
        block={"project": BOARD, "category_field": lacked, "severity_field": held})
    assert [one for one in found.needed if lacked in one.what], found.needed
    assert not [one for one in found.needed if held in one.what], found.needed


def automation_items(needed, name: str) -> list:
    return [one for one in needed if name in one.what]


def test_live_github_names_item_closed_off_saying_where_and_that_its_status_must_be_done(
        tmp_path):
    """With Item closed off, an item names it, says where to turn it on, that
    its Status must be Done, and that the adapter cannot change it. With it
    on, nothing names it."""
    off = live_github(tmp_path / "off", a_board(
        CONFIGURED, automations={github_tracker.ITEM_CLOSED: False}))
    (item,) = automation_items(off.needed, github_tracker.ITEM_CLOSED)
    for said in (github_tracker.WORKFLOWS_WHERE, "Done",
                 github_tracker.CANNOT_CHANGE_AUTOMATIONS):
        assert said in in_full(item), (said, item)

    on = live_github(tmp_path / "on", a_board(
        CONFIGURED, automations={github_tracker.ITEM_CLOSED: True}))
    assert automation_items(on.needed, github_tracker.ITEM_CLOSED) == []
    assert not [one for one in on.unchecked if github_tracker.ITEM_CLOSED in one.what]


@pytest.mark.parametrize("name", github_tracker.LINKED_PULL_REQUEST_WORKFLOWS)
def test_live_github_names_an_automation_driven_by_a_linked_pull_request_while_it_is_on(
        name, tmp_path):
    """On, it is named, saying the adapter cannot change it; off, it is not."""
    on = live_github(tmp_path / "on", a_board(
        CONFIGURED, automations={github_tracker.ITEM_CLOSED: True, name: True}))
    (item,) = automation_items(on.needed, name)
    assert github_tracker.CANNOT_CHANGE_AUTOMATIONS in in_full(item)
    off = live_github(tmp_path / "off", a_board(
        CONFIGURED, automations={github_tracker.ITEM_CLOSED: True, name: False}))
    assert automation_items(off.needed, name) == []


def test_a_board_listing_no_item_closed_automation_is_reported_as_not_checked(tmp_path):
    found = live_github(tmp_path, a_board(CONFIGURED, automations={}))
    assert [one for one in found.unchecked if github_tracker.ITEM_CLOSED in one.what]
    assert automation_items(found.needed, github_tracker.ITEM_CLOSED) == []


#: Reads a live check makes, each refused by the fake, and what is then not
#: checked: words of the item reporting it, and the items that must not be
#: listed as needed in its place.
REFUSED_READS = {
    "the-board": ("view", BOARD),
    "the-automations": (conftest.WORKFLOWS_READ_CALL, "automations"),
}


@pytest.mark.parametrize("case", sorted(REFUSED_READS))
def test_a_read_the_fake_refuses_is_reported_as_not_checked_and_never_as_met(case, tmp_path):
    """The board with Item closed off and a column lacking, read with one read
    refused: what that read would have shown is reported as not checked, and
    nothing it would have shown is listed as needed or treated as met. The
    same board read whole lists both, which is the control."""
    board = a_board(CONFIGURED[1:], automations={github_tracker.ITEM_CLOSED: False})
    call, word = REFUSED_READS[case]

    whole = live_github(tmp_path / "whole", board)
    assert automation_items(whole.needed, github_tracker.ITEM_CLOSED)
    assert column_items(whole.needed, CONFIGURED[0])

    refused = live_github(tmp_path / "refused", board, refused=call)
    assert [one for one in refused.unchecked if word in in_full(one)], refused.unchecked
    assert automation_items(refused.needed, github_tracker.ITEM_CLOSED) == []
    if case == "the-board":
        assert column_items(refused.needed, CONFIGURED[0]) == []


def test_a_board_without_the_status_field_names_the_field_as_needed_and_no_column(tmp_path):
    """The board was read and holds no Status field, so the field is named as
    needed, once, rather than its columns being reported as not checked. No
    column is named beside it, since no option can be added to a field the
    board does not hold. The control is the same board holding the field with
    no option, which names every column and not the field as missing."""
    found = live_github(tmp_path / "without", a_board([], status=None))
    (item,) = [one for one in found.needed if names(one.what, STATUS)]
    assert not any(column in in_full(item) for column in CONFIGURED), item
    assert not [one for one in found.unchecked if STATUS in in_full(one)], found.unchecked

    empty = live_github(tmp_path / "empty", a_board([]))
    for column in CONFIGURED:
        assert column_items(empty.needed, column), (column, empty.needed)
    assert item.what not in [one.what for one in empty.needed], empty.needed


def test_a_gh_that_cannot_be_started_leaves_every_live_condition_not_checked(tmp_path):
    """Every read fails to start, so the job still answers, listing what its
    settings say, and every live condition is not checked rather than met."""
    environment, _ = conftest.fake_tracker(tmp_path / "fake")
    environment[launching.GH_COMMAND_VARIABLE] = command_words.join(
        [str(tmp_path / "no-such-gh")])
    repository = a_repository(tmp_path / "repository",
                              [github_tracker.CLOSE_WORKFLOW.installs_to])
    needed, unchecked = answer_of(ask_github(environment, {"project": BOARD}, repository,
                                             live=True, base_branch=A_BRANCH))
    assert unchecked
    assert naming(needed, "category_field")
    for column in CONFIGURED:
        assert column_items(needed, column) == []
    assert automation_items(needed, github_tracker.ITEM_CLOSED) == []
    assert not naming(needed, github_tracker.HARNESS_REPOSITORY_VARIABLE)


INSTALLED = github_tracker.CLOSE_WORKFLOW.installs_to
VARIABLE = github_tracker.HARNESS_REPOSITORY_VARIABLE


def test_an_installed_workflow_needs_its_harness_variable_unless_the_repository_is_the_harness(
        tmp_path):
    """Where the workflow is installed and neither the repository's own
    Actions variables nor its organization's shared with it hold the variable,
    an item names it, both having been read; set on the repository, nothing
    names it; in a repository that holds the harness's entry point, it is not
    even read. With closing switched off, or with no workflow installed, it is
    not read either."""
    unset = live_github(tmp_path / "unset", {}, block={}, files=[INSTALLED])
    assert naming(unset.needed, VARIABLE), unset.needed
    assert conftest.tracker_attempts(unset.ledger, conftest.VARIABLE_LIST_CALL)
    assert conftest.tracker_attempts(unset.ledger, conftest.ORGANIZATION_VARIABLES_CALL)

    set_ = live_github(tmp_path / "set", {}, block={}, files=[INSTALLED],
                       variables=[VARIABLE])
    assert not naming(set_.needed, VARIABLE), set_.needed
    assert not [one for one in set_.unchecked if VARIABLE in one.what], set_.unchecked

    for case, block, files in (
            ("harness", {}, [INSTALLED, github_tracker.HARNESS_ENTRY_POINT]),
            ("switched-off", {tracker_jobs.CLOSE_MERGED_BRIEFS_KEY: tracker_jobs.CLOSE_OFF},
             [INSTALLED]),
            ("not-installed", {}, [])):
        found = live_github(tmp_path / case, {}, block=block, files=files)
        assert not naming(found.needed, VARIABLE), (case, found.needed)
        assert conftest.tracker_attempts(found.ledger, conftest.VARIABLE_LIST_CALL) == [], case


def test_variables_that_cannot_be_read_are_reported_as_not_checked(tmp_path):
    found = live_github(tmp_path, {}, block={}, files=[INSTALLED],
                        refused=conftest.VARIABLE_LIST_CALL)
    assert [one for one in found.unchecked if VARIABLE in one.what], found.unchecked
    assert not naming(found.needed, VARIABLE)


def a_page_of_organization_variables() -> int:
    """How many organization variables one page of the adapter's read holds,
    as the endpoint it reads asks for them."""
    query = urllib.parse.urlsplit(github_tracker.ORGANIZATION_VARIABLES_ENDPOINT).query
    (size,) = urllib.parse.parse_qs(query)["per_page"]
    return int(size)


#: The organization's Actions variables shared with the repository, each
#: holding the variable the workflow reads: on the first page of the read, and
#: on a later page behind a full first page of others.
SHARED = {
    "on-the-first-page": lambda: ["ZZZ_OTHER", VARIABLE],
    "on-a-later-page": lambda: [f"ZZZ_OTHER_{index}"
                                for index in range(a_page_of_organization_variables())]
                               + [VARIABLE],
}


@pytest.mark.parametrize("case", sorted(SHARED))
def test_a_variable_the_organization_shares_with_the_repository_is_set_for_the_workflow(
        case, tmp_path):
    """The workflow's vars context reads an organization variable shared with
    the repository as it reads the repository's own, so the variable held only
    there is neither named as needed nor listed as not checked, wherever it
    falls in the organization's pages. The same repository with the
    organization holding only others names it, which is the control."""
    shared = SHARED[case]()
    found = live_github(tmp_path / "shared", {}, block={}, files=[INSTALLED],
                        organization_variables=shared)
    assert conftest.tracker_attempts(found.ledger, conftest.ORGANIZATION_VARIABLES_CALL)
    assert not naming(found.needed, VARIABLE), found.needed
    assert not [one for one in found.unchecked if VARIABLE in one.what], found.unchecked

    others = live_github(tmp_path / "others", {}, block={}, files=[INSTALLED],
                         organization_variables=[one for one in shared if one != VARIABLE])
    assert naming(others.needed, VARIABLE), others.needed


def test_organization_variables_that_cannot_be_read_are_reported_as_not_checked(tmp_path):
    """Where the repository's own variables lack it and the organization's
    cannot be read, the variable is listed as not checked and never named as
    needed. Where the repository's own hold it, the refused read leaves
    nothing about it listed either way, since the repository's own settle it."""
    lacked = live_github(tmp_path / "lacked", {}, block={}, files=[INSTALLED],
                         refused=conftest.ORGANIZATION_VARIABLES_CALL)
    assert [one for one in lacked.unchecked if VARIABLE in one.what], lacked.unchecked
    assert not naming(lacked.needed, VARIABLE), lacked.needed

    held = live_github(tmp_path / "held", {}, block={}, files=[INSTALLED],
                       variables=[VARIABLE], refused=conftest.ORGANIZATION_VARIABLES_CALL)
    assert not naming(held.needed, VARIABLE), held.needed
    assert not [one for one in held.unchecked if VARIABLE in one.what], held.unchecked


def test_a_base_branch_that_is_not_the_default_branch_is_named_with_the_guard_to_edit(
        tmp_path):
    """Where the workflow is installed, a configured base branch other than
    the repository's default branch is named with both branches and the
    installed workflow whose guard to edit; the default branch itself is not
    named, and a default branch that cannot be read is not checked."""
    default = "zzz-main"
    other = live_github(tmp_path / "other", {}, block={}, files=[INSTALLED],
                        base_branch=A_BRANCH, default_branch=default)
    (item,) = [one for one in other.needed if A_BRANCH in in_full(one)]
    assert default in in_full(item) and INSTALLED in item.where, item

    same = live_github(tmp_path / "same", {}, block={}, files=[INSTALLED],
                       base_branch=default, default_branch=default)
    assert not [one for one in same.needed if default in one.what], same.needed

    unread = live_github(tmp_path / "unread", {}, block={}, files=[INSTALLED],
                         base_branch=A_BRANCH, refused=conftest.REPOSITORY_VIEW_CALL)
    assert unread.unchecked
    assert not [one for one in unread.needed if A_BRANCH in in_full(one)]


def test_a_live_github_check_writes_nothing_to_the_tracker(tmp_path):
    """Read with every live check in play — a board, its automations, an
    installed workflow and a base branch — the fake holds exactly what it held
    and was asked no call that changes anything. A filing through the same
    fake makes such a call, which is the control."""
    environment, ledger = conftest.fake_tracker(tmp_path / "fake", projects=a_board(
        CONFIGURED[1:], fields={"zzz Category": []},
        automations={github_tracker.ITEM_CLOSED: False,
                     github_tracker.LINKED_PULL_REQUEST_WORKFLOWS[0]: True}))
    repository = a_repository(tmp_path / "repository", [INSTALLED])
    before = {key: value for key, value in conftest.tracker_ledger(ledger).items()
              if key in ("issues", "projects", "labels", "statuses", "dependencies")}

    answer_of(ask_github(environment, {"project": BOARD, "category_field": "zzz Category"},
                         repository, live=True, base_branch=A_BRANCH))

    after = conftest.tracker_ledger(ledger)
    assert {key: after[key] for key in before} == before
    asked = set(conftest.tracker_attempts(ledger))
    assert {conftest.WORKFLOWS_READ_CALL, conftest.VARIABLE_LIST_CALL,
            conftest.ORGANIZATION_VARIABLES_CALL, conftest.REPOSITORY_VIEW_CALL} <= asked
    assert asked.isdisjoint(GH_WRITES), asked

    filed = conftest.run_tracker_job(tracker.SYNC, {"key": "zzz-key",
                                                    "payload": {"title": "zzz"}},
                                     conftest.tracker_settings(), environment)
    assert filed.returncode == 0, filed.stderr
    assert not set(conftest.tracker_attempts(ledger)).isdisjoint(GH_WRITES)


# ==========================================================================
# GitLab, live
# ==========================================================================


def scoped(column: str) -> str:
    return conftest.gitlab_scoped(SCOPE, column)


def test_live_gitlab_names_every_configured_column_whose_label_has_a_list_on_no_board(
        tmp_path):
    """Across every board of the project: a column with a list on any board is
    not named, and one with a list on none is named by its scoped label."""
    first, second, *missing = CONFIGURED
    environment, ledger = conftest.fake_glab(tmp_path / "fake")
    conftest.seed_glab_board(ledger, [scoped(first)])
    conftest.seed_glab_board(ledger, [scoped(second), "zzz-unrelated"])

    needed, _ = answer_of(ask_gitlab(environment, {"status_scope": SCOPE},
                                     a_repository(tmp_path / "repository"), live=True))

    for column in missing:
        assert [one for one in needed if scoped(column) in one.what], (column, needed)
    for column in (first, second):
        assert not [one for one in needed if scoped(column) in one.what], column
    assert conftest.glab_requests(ledger, conftest.GLAB_BOARD_LIST)


def test_live_gitlab_reads_no_board_with_no_status_scope(tmp_path):
    """With no scope there are no column labels to look for. The case above,
    with a scope, reads the boards."""
    environment, ledger = conftest.fake_glab(tmp_path / "fake")
    answer_of(ask_gitlab(environment, {}, a_repository(tmp_path / "repository"), live=True))
    assert conftest.glab_requests(ledger, conftest.GLAB_BOARD_LIST) == []


def test_boards_gitlab_cannot_read_are_reported_as_not_checked(tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path / "fake")
    environment[conftest.GLAB_FAIL_VARIABLE] = conftest.GLAB_BOARD_LIST
    needed, unchecked = answer_of(ask_gitlab(environment, {"status_scope": SCOPE},
                                             a_repository(tmp_path / "repository"),
                                             live=True))
    assert unchecked
    for column in CONFIGURED:
        assert not [one for one in needed if scoped(column) in one.what], column


def test_a_live_gitlab_check_writes_nothing_to_the_tracker(tmp_path):
    """Every request it made only read. A filing through the same fake posts,
    which is the control."""
    environment, ledger = conftest.fake_glab(tmp_path / "fake")
    conftest.seed_glab_board(ledger, [scoped(CONFIGURED[0])])
    answer_of(ask_gitlab(environment, {"status_scope": SCOPE},
                         a_repository(tmp_path / "repository"), live=True))
    methods = {one["method"] for one in conftest.glab_requests(ledger)}
    assert methods == {"GET"}, methods

    filed = conftest.run_gitlab_job(tracker.SYNC, {"key": "zzz-key",
                                                   "payload": {"title": "zzz"}},
                                    conftest.gitlab_settings(), environment)
    assert filed.returncode == 0, filed.stderr
    assert {one["method"] for one in conftest.glab_requests(ledger)} != {"GET"}


# ==========================================================================
# l5-init prints it
# ==========================================================================


@pytest.fixture
def fakes(tmp_path):
    """The fake `gh` and the fake `glab`, both named in one environment."""
    environment, gh = conftest.fake_tracker(tmp_path / "fakes")
    environment, glab = conftest.fake_glab(tmp_path / "fakes", environ=environment)
    return SimpleNamespace(environment=environment, gh=gh, glab=glab)


def adapters_answer(fakes, target: Path, *, live: bool):
    """What the adapter the repository's configuration names answers a setup
    job about it, asked in this process as l5-init asks it."""
    config = harness_config.load_config(target)
    chosen = tracker.choose(config).chosen
    asked = {tracker_jobs.SETUP_LIVE: live, tracker_jobs.SETUP_BASE_BRANCH: ""}
    return answer_of(conftest.run_adapter_job(
        {GITHUB.name: github_tracker, GITLAB.name: gitlab_tracker}[chosen.adapter.name],
        tracker.SETUP, asked, chosen.settings, fakes.environment, cwd=target))


@pytest.mark.parametrize("name", list(tracker.shipped()))
def test_the_run_that_writes_the_block_prints_the_adapters_list_from_its_settings(
        name, tmp_path, fakes):
    """Each item the adapter lists from its settings is printed, and the
    tracker is asked nothing. The next run of l5-init in the same repository
    asks the tracker, which is the control."""
    target = tmp_path / "target"
    done = conftest.initialise(target, "--tracker", name, env=fakes.environment)
    assert done.returncode == 0, done.stderr
    assert conftest.tracker_attempts(fakes.gh) == []
    assert conftest.glab_requests(fakes.glab) == []

    needed, _ = adapters_answer(fakes, target, live=False)
    assert needed
    for one in needed:
        assert one.what in done.stdout, (one.what, done.stdout)

    if name == GITHUB.name:
        again = conftest.initialise(target, env=fakes.environment)
        assert again.returncode == 0, again.stderr
        assert conftest.tracker_attempts(fakes.gh)


def a_repository_on_the_fake_board(fakes, target: Path) -> None:
    """A repository set up with no tracker, then given a GitHub block naming
    the fake's board, whose Item closed automation is off."""
    done = conftest.initialise(target, "--tracker", target_init.NO_TRACKER,
                               env=fakes.environment)
    assert done.returncode == 0, done.stderr
    config = target / target_init.CONFIG_PATH
    config.write_bytes(config.read_bytes() + conftest.tracker_block_text(
        project=BOARD).encode("utf-8"))
    conftest.rewrite_tracker_ledger(fakes.gh, lambda state: state["projects"].update(
        a_board(CONFIGURED, automations={github_tracker.ITEM_CLOSED: False})))


@pytest.mark.parametrize("reply", [None, ""], ids=["no-terminal", "at-a-terminal"])
def test_a_later_run_prints_the_list_checked_against_the_live_tracker(
        reply, tmp_path, fakes):
    """Where a usable adapter is already set up, with or without a terminal,
    l5-init reads the board — the fake records the read of its automations —
    and prints what only a live check can find: Item closed off."""
    target = tmp_path / "target"
    a_repository_on_the_fake_board(fakes, target)

    done = conftest.initialise(target, reply=reply, env=fakes.environment)

    assert done.returncode == 0, done.stderr
    assert conftest.tracker_attempts(fakes.gh, conftest.WORKFLOWS_READ_CALL)
    needed, _ = adapters_answer(fakes, target, live=True)
    (item,) = automation_items(needed, github_tracker.ITEM_CLOSED)
    assert item.what in done.stdout, done.stdout


def test_under_command_keys_l5_init_says_the_harness_has_no_list_and_asks_no_tracker(
        tmp_path, fakes):
    target = tmp_path / "target"
    done = conftest.initialise(target, "--tracker", target_init.NO_TRACKER,
                               env=fakes.environment)
    assert done.returncode == 0, done.stderr
    config = target / target_init.CONFIG_PATH
    config.write_bytes(config.read_bytes()
                       + f"{tracker.COMMAND_KEYS[tracker.SYNC]}: zzz-our-sync\n".encode())

    again = conftest.initialise(target, env=fakes.environment)

    assert again.returncode == 0, again.stderr
    said = target_init.setup_report(target, harness_config.load_config(target), live=True)
    assert said
    assert not any(names(said, name) for name in tracker.shipped())
    assert said in again.stdout
    assert conftest.tracker_attempts(fakes.gh) == []


def outcome_raising(*args, **kwargs):
    raise RuntimeError("zzz the setup job raised this")


#: Each way a setup job may give l5-init no list, as the runner standing in
#: for the adapter's answers, and words the one line saying so carries.
NO_LIST = {
    "fails": (lambda: tracker.Outcome(3, stderr=b"zzz the setup job said this"),
              "zzz the setup job said this"),
    "cannot-start": (lambda: tracker.Outcome(
        None, launch_problem="zzz the setup job could not be started"),
                     "zzz the setup job could not be started"),
    "passes-its-bound": (lambda: tracker.Outcome(None, timed_out=True),
                         f"{tracker.SETUP_TIMEOUT_SECONDS:g}"),
    "answers-what-cannot-be-read": (lambda: tracker.Outcome(0, stdout=b"zzz not json"),
                                    None),
    "raises": (None, "zzz the setup job raised this"),
}


@pytest.mark.parametrize("case", sorted(NO_LIST))
def test_a_setup_job_that_gives_no_list_is_one_line_and_l5_init_still_exits_zero(
        case, tmp_path, capsys, monkeypatch, fakes):
    """The GitHub adapter as it ships, its runner replaced by one answering
    each way: l5-init exits zero, and what it prints differs from what it
    prints when the job answers an empty list in exactly one line — which
    carries what the job said, or the bound it passed, where there is
    something to carry. The job was held to the bound declared beside it."""
    target = tmp_path / "target"
    done = conftest.initialise(target, "--tracker", GITHUB.name, env=fakes.environment)
    assert done.returncode == 0, done.stderr
    make, words = NO_LIST[case]
    asked: list = []

    def runner_answering(answer):
        def runner(job, question, settings, *, timeout, cwd=None, env=None,
                   stdout_limit=None, stderr_limit=None, declared=None):
            asked.append((job, timeout))
            return answer()
        return runner

    def printed_with(answer) -> list[str]:
        replaced = dataclasses.replace(GITHUB, runner=runner_answering(answer))
        monkeypatch.setattr(tracker, "shipped", lambda: {
            **{name: make_one for name, make_one in SHIPPED_BEFORE.items()},
            GITHUB.name: lambda: replaced})
        with conftest.tracker_environment(fakes.environment):
            assert target_init.initialize(target, harness_root=HARNESS,
                                          stdin=NotATerminal()) == 0
        return capsys.readouterr().out.splitlines()

    listed = printed_with(lambda: tracker.Outcome(
        0, stdout=tracker_jobs.setup_answer([], []).encode()))
    unlisted = printed_with(outcome_raising if make is None else make)

    assert len(unlisted) == len(listed), (listed, unlisted)
    differing = [(one, other) for one, other in zip(listed, unlisted) if one != other]
    assert len(differing) == 1, differing
    if words is not None:
        assert words in differing[0][1], differing
    assert asked == [(tracker.SETUP, tracker.SETUP_TIMEOUT_SECONDS)] * 2, asked


#: What the harness ships, kept before any case stands something in for it.
SHIPPED_BEFORE = tracker.shipped()


class NotATerminal:
    """Standard input that is no terminal, for l5-init run in this process."""

    def isatty(self) -> bool:
        return False

    def readline(self) -> str:
        raise AssertionError("l5-init read a stream that is no terminal")
