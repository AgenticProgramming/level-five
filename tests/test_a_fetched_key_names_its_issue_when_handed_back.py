"""A fetched brief is answered a key that names its issue when handed back.

When a story is planned from an issue, the key the fetch answers is the key
the harness later hands back to the same adapter's item job, which publishes
the plan onto the issue and moves it across the board. A bare number always
means an issue of the project, or on GitHub the repository, that a bare number
resolves to. So an issue anywhere else is answered its address, as the service
answers it, and an issue of that project keeps its number. Each case drives an
adapter in this process against the suite's fakes (conftest's `glab` and
`gh`) and reads what happened from the fake's own record, never from the
adapter's account of it.

  * **Handed back.** A brief fetched by the address of an issue elsewhere is
    answered a key that, handed to the item job, publishes the story onto
    that issue and moves it through every moment. On GitLab, elsewhere is
    another project on the same server, or a project on another GitLab that
    carries the same id as the project a bare number names. On GitHub it is
    another repository. The issue carrying the same number where a bare
    number resolves is left exactly as it was, and handing that number back
    instead, as the code before this story answered, does publish onto it.
  * **At home.** An issue where a bare number resolves is answered its
    number, whether asked by its number, by `#` and its number or by its
    address in any form, and that number handed back publishes onto it.
  * **One key elsewhere.** An issue elsewhere is answered the address the
    service answers for it, however its address was typed.
  * **A repository renamed or moved.** On GitHub, where gh names the
    repository a bare number resolves against by a name GitHub has since
    replaced, as it does in a clone made before the rename, an issue there is
    still answered its number, whether its address was typed under the
    current name or the former one, and that number handed back publishes
    onto it and moves it; an issue of another repository is still answered
    its address.
  * **Nothing more asked of a number.** A fetch by a number, or by `#` and a
    number, makes exactly the requests it made before this story. On
    GitHub, a fetch by address whose issue's repository is the one gh names,
    case ignored, makes the reads it made before and no other: GitHub is
    asked for that repository's current address only where the two differ.
  * **Refusing rather than guessing.** Where the read that establishes where
    the issue is gets refused after its retries, or the issue is elsewhere
    and the service answers no address for it, the fetch fails saying so and
    answers no key. On GitHub the same holds where the read of the current
    address of the repository gh names is refused after its retries or
    answers nothing, whether the issue is elsewhere or at home under a
    former name.

Every label answered is `#` and the issue's number. Every absence asserted
here sits beside its control, named where it stands.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import conftest
import github_tracker
import gitlab_tracker
import item_update
import tracker
import tracker_jobs
from test_filed_query import file_through_the_adapter, gh_column_key
from test_filed_query import setting as github_setting
from test_the_github_adapter_keeps_its_jobs_promises_on_every_system import run as on_github
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import (
    A_BRIEF,
    KEY,
    NAMED_PROJECT,
    STORY,
    address_of,
    an_entry,
    requests_since,
)
from test_the_gitlab_adapter_keeps_its_jobs_promises_on_every_system import run as on_gitlab

gitlab_setting = conftest.gitlab_setting

PROJECT = gitlab_setting("project")
HOST = gitlab_setting("host")
STATUS_SCOPE = gitlab_setting("status_scope")
GITLAB_READ_ATTEMPTS = gitlab_setting("read_attempts")
GITHUB_READ_ATTEMPTS = github_setting("read_attempts")

#: What this module supplies. Each carries `xyzzy`, so nothing an adapter
#: would choose for itself can be what an observation shows.
A_PERSONS_TEXT = "xyzzy: written by a person, recording no brief"
DOCUMENT = "xyzzy: the story planned from the brief"
OTHER_PROJECT = "xyzzy-elsewhere/xyzzy-other"
OTHER_SERVER = "gitlab.xyzzy-elsewhere.invalid"
OTHER_REPOSITORY = "https://elsewhere.invalid/xyzzy-owner/xyzzy-other"
A_SCOPE = "xyzzy-stage"
#: Carrying every part `A_BRIEF` does, so a fetch of it names no part as found
#: nowhere and its whole answer can be compared whole.
GITHUB_BRIEF = {**A_BRIEF, "title": "xyzzy: the lexer loses a line",
                "body": "It loses the last one.", "slug": "xyzzy-the-lexer-loses-a-line",
                "paths": ["xyzzy-src/lexer.py"]}

#: A column for every moment a story moves through, by the setting naming it.
COLUMNS = {name: f"xyzzy {status}" for status, name in tracker_jobs.MOMENT_COLUMNS.items()}

#: The moment a story is moved to last, which the item it was moved on holds.
LAST = item_update.STATUSES[-1]


def column_of(status: str) -> str:
    return COLUMNS[tracker_jobs.MOMENT_COLUMNS[status]]


# ===========================================================================
# GitLab
# ===========================================================================

#: Settings under which a GitLab item job moves an issue to each moment.
GITLAB_MOVING = {STATUS_SCOPE: A_SCOPE,
                 **{gitlab_setting(name): column for name, column in COLUMNS.items()}}

SAME_SERVER = "same-server"
ANOTHER_GITLAB = "another-gitlab-same-project-id"


def gitlab_with_a_brief_elsewhere(tmp_path: Path, where: str) -> tuple[dict, Path, str, int]:
    """The fake `glab` holding an issue of the project a bare number names,
    written by a person, and an issue elsewhere carrying the same number,
    which the sync job filed with `A_BRIEF`: the environment, the ledger, the
    address the sync answered, and the number the two issues share.

    Elsewhere is another project on the fake's own server, or for
    `ANOTHER_GITLAB` a project on another GitLab that carries the same id
    as the project a bare number names, so only the server tells them apart.
    """
    servers = {OTHER_PROJECT: OTHER_SERVER} if where == ANOTHER_GITLAB else {}
    environment, ledger = conftest.fake_glab(tmp_path, projects=[OTHER_PROJECT],
                                             servers=servers)
    if where == ANOTHER_GITLAB:
        def same_id(state: dict) -> None:
            state["projects"][OTHER_PROJECT] = state["projects"][conftest.GLAB_REMOTE_PROJECT]
        conftest.rewrite_glab_ledger(ledger, same_id)
    number = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT)
    block = {PROJECT: OTHER_PROJECT, **({HOST: OTHER_SERVER} if servers else {})}
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                                   block=block))
    (filed,) = conftest.glab_issues(ledger, OTHER_PROJECT)
    assert filed["iid"] == number
    return environment, ledger, address, number


def hand_back_to_gitlab(key: str, environment: dict, tmp_path: Path, *,
                        statuses=item_update.STATUSES) -> None:
    """Publish the story onto the issue `key` names, then move it to each of
    `statuses` in turn, each one job of the adapter's item job."""
    published = on_gitlab(tracker.ITEM, {"key": key, "story_id": STORY, "document": DOCUMENT},
                          environment, tmp_path, block=GITLAB_MOVING)
    assert published.returncode == 0, published.stderr
    for status in statuses:
        moved = on_gitlab(tracker.ITEM, {"key": key, "story_id": STORY, "status": status},
                          environment, tmp_path, block=GITLAB_MOVING)
        assert moved.returncode == 0, moved.stderr


def carries_the_story(description: str) -> bool:
    return (DOCUMENT in description
            and tracker_jobs.marker_line(tracker_jobs.STORY_BEGIN_PREFIX + STORY) in description)


def in_the_scope(issue: dict) -> list[str]:
    return [one for one in issue["labels"]
            if one.startswith(A_SCOPE + conftest.GITLAB_SCOPE_SEPARATOR)]


@pytest.mark.parametrize("where", [SAME_SERVER, ANOTHER_GITLAB])
def test_on_gitlab_a_key_fetched_for_an_issue_elsewhere_publishes_onto_and_moves_that_issue(
        where, tmp_path):
    environment, ledger, address, number = gitlab_with_a_brief_elsewhere(tmp_path, where)
    here_before = conftest.glab_issue(ledger, number)

    fetched = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path)
    assert fetched.returncode == 0, fetched.stderr
    answer = json.loads(fetched.stdout)
    count = len(conftest.glab_requests(ledger))
    hand_back_to_gitlab(answer["key"], environment, tmp_path)

    there = conftest.glab_issue(ledger, number, OTHER_PROJECT)
    assert carries_the_story(there["description"]), there["description"]
    assert in_the_scope(there) == [conftest.gitlab_scoped(A_SCOPE, column_of(LAST))]
    edits = [one for one in requests_since(ledger, count) if one["method"] != "GET"]
    assert edits
    assert {one["host"] for one in edits} == {urlsplit(address).netloc}
    assert conftest.glab_issue(ledger, number) == here_before
    assert answer == {"key": address, "label": f"#{number}", "brief": A_BRIEF}

    # The control for the issue here being left as it was: its number handed
    # back, as the code before this story answered, does publish onto it, and
    # the same comparison sees that.
    hand_back_to_gitlab(str(number), environment, tmp_path, statuses=())
    assert conftest.glab_issue(ledger, number) != here_before


GITLAB_FORMS = {
    "number": lambda address, number: str(number),
    "hash-and-number": lambda address, number: f"#{number}",
    "address": lambda address, number: address,
    "address-without-the-dash": lambda address, number: address.replace("/-/issues/",
                                                                        "/issues/"),
    "address-as-a-work-item": lambda address, number: address.replace("/-/issues/",
                                                                      "/-/work_items/"),
    "address-with-a-note-anchor": lambda address, number: f"{address}#note_17",
    "address-with-a-trailing-slash": lambda address, number: f"{address}/",
}

#: The project a bare number names, configured or as glab resolves it from
#: the target's remote.
HOMES = {"configured": NAMED_PROJECT, "from-the-remote": {}}


@pytest.mark.parametrize("home", list(HOMES))
@pytest.mark.parametrize("form", list(GITLAB_FORMS))
def test_on_gitlab_an_issue_where_a_bare_number_resolves_is_answered_its_number_in_every_form(
        form, home, tmp_path):
    """Another project holds an issue of the same number, which handing the
    number back must not reach."""
    environment, ledger = conftest.fake_glab(tmp_path, projects=[OTHER_PROJECT])
    elsewhere = conftest.seed_glab_issue(ledger, description=A_PERSONS_TEXT,
                                         project=OTHER_PROJECT)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                                   block=HOMES[home]))
    number = conftest.glab_issues(ledger, conftest.GLAB_REMOTE_PROJECT)[-1]["iid"]
    assert number == elsewhere
    elsewhere_before = conftest.glab_issue(ledger, number, OTHER_PROJECT)

    fetched = on_gitlab(tracker.QUERY, {"key": GITLAB_FORMS[form](address, number)},
                        environment, tmp_path, block=HOMES[home])

    assert fetched.returncode == 0, fetched.stderr
    answer = json.loads(fetched.stdout)
    assert answer == {"key": str(number), "label": f"#{number}", "brief": A_BRIEF}
    hand_back_to_gitlab(answer["key"], environment, tmp_path, statuses=())
    assert carries_the_story(conftest.glab_issue(ledger, number)["description"])
    assert conftest.glab_issue(ledger, number, OTHER_PROJECT) == elsewhere_before


GITLAB_ADDRESS_FORMS = {
    "as-gitlab-answers-it": lambda address: address,
    "without-the-dash": lambda address: address.replace("/-/issues/", "/issues/"),
    "as-a-work-item": lambda address: address.replace("/-/issues/", "/-/work_items/"),
    "with-a-trailing-slash": lambda address: f"{address}/",
    "with-a-note-anchor": lambda address: f"{address}#note_17",
    "with-a-query": lambda address: f"{address}?xyzzy=1",
}


@pytest.mark.parametrize("form", list(GITLAB_ADDRESS_FORMS))
def test_on_gitlab_an_issue_elsewhere_is_answered_one_key_however_its_address_was_written(
        form, tmp_path):
    environment, ledger, address, number = gitlab_with_a_brief_elsewhere(tmp_path, SAME_SERVER)
    typed = GITLAB_ADDRESS_FORMS[form](address)

    fetched = on_gitlab(tracker.QUERY, {"key": typed}, environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout) == {"key": address, "label": f"#{number}",
                                          "brief": A_BRIEF}


#: What a fetch by a number asks of GitLab, before this story and after it:
#: the issue alone where the project is configured, and the project glab
#: resolves from the remote first where it is not.
GITLAB_NUMBER_REQUESTS = {
    "configured": [conftest.GLAB_ISSUE_READ],
    "from-the-remote": [conftest.GLAB_PROJECT_READ, conftest.GLAB_ISSUE_READ],
}


@pytest.mark.parametrize("home", list(HOMES))
@pytest.mark.parametrize("form", ["number", "hash-and-number"])
def test_on_gitlab_a_fetch_by_a_number_makes_only_the_requests_it_made_before(
        form, home, tmp_path):
    environment, ledger = conftest.fake_glab(tmp_path)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path,
                                   block=HOMES[home]))
    number = conftest.glab_issues(ledger)[-1]["iid"]
    count = len(conftest.glab_requests(ledger))

    fetched = on_gitlab(tracker.QUERY, {"key": GITLAB_FORMS[form](address, number)},
                        environment, tmp_path, block=HOMES[home])

    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout)["key"] == str(number)
    assert [one["call"] for one in requests_since(ledger, count)] == \
        GITLAB_NUMBER_REQUESTS[home]

    # The control for "nothing more": the same issue fetched by its address
    # makes the reads a number is spared, and the same record shows them.
    count = len(conftest.glab_requests(ledger))
    by_address = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path,
                           block=HOMES[home])
    assert by_address.returncode == 0, by_address.stderr
    calls = [one["call"] for one in requests_since(ledger, count)]
    assert conftest.GLAB_USER_READ in calls
    assert conftest.GLAB_PROJECT_READ in calls


def test_on_gitlab_a_fetch_whose_issue_cannot_be_placed_fails_and_answers_no_key(tmp_path):
    """The read of the project a bare number names is refused every time it
    is asked, so whether the issue is in it cannot be established."""
    environment, ledger = conftest.fake_glab(tmp_path)
    address = address_of(on_gitlab(tracker.SYNC, an_entry(KEY), environment, tmp_path))
    number = conftest.glab_issues(ledger)[-1]["iid"]
    count = len(conftest.glab_requests(ledger))

    refused = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path,
                        extra={conftest.GLAB_FAIL_VARIABLE: conftest.GLAB_PROJECT_READ})

    assert refused.returncode not in (0, None), refused
    assert refused.stdout.strip() == ""
    assert gitlab_tracker.HOME in refused.stderr, refused.stderr
    assert address in refused.stderr, refused.stderr
    assert conftest.GLAB_TOLD_TO_REFUSE in refused.stderr, refused.stderr
    attempts = int(conftest.gitlab_settings()[GITLAB_READ_ATTEMPTS])
    assert len(requests_since(ledger, count, conftest.GLAB_PROJECT_READ)) == attempts

    # The control for "no key": the same fetch, that read answered, answers one.
    answered = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["key"] == str(number)


def test_on_gitlab_an_issue_elsewhere_gitlab_answers_no_address_for_fails_the_fetch(tmp_path):
    environment, ledger, address, number = gitlab_with_a_brief_elsewhere(tmp_path, SAME_SERVER)

    # The control for "no key": with its address answered, the issue is
    # answered that address.
    answered = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["key"] == address

    def unaddressed(state: dict) -> None:
        for one in state["issues"]:
            if one["project"] == OTHER_PROJECT:
                one["web_url"] = None
    conftest.rewrite_glab_ledger(ledger, unaddressed)

    refused = on_gitlab(tracker.QUERY, {"key": address}, environment, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert refused.stdout.strip() == ""
    assert gitlab_tracker.HOME in refused.stderr, refused.stderr
    assert address in refused.stderr, refused.stderr


# ===========================================================================
# GitHub
# ===========================================================================

A_PROJECT = "11"
AN_OWNER = "xyzzy-owner"
A_STATUS_FIELD = "xyzzy Stage"
BOARD = f"{AN_OWNER}/{A_PROJECT}"

#: Settings under which a GitHub item job moves an item to each moment on
#: the board below.
GITHUB_MOVING = {github_setting("project"): A_PROJECT,
                 github_setting("project_owner"): AN_OWNER,
                 github_setting("status_field"): A_STATUS_FIELD,
                 **{github_setting(name): column for name, column in COLUMNS.items()}}


def a_board() -> dict:
    """The board this module writes for the fake `gh`: a Title field, and a
    status field offering a column for every moment."""
    options = [{"id": f"opt-xyzzy-{index}", "name": column}
               for index, column in enumerate(COLUMNS.values())]
    return {BOARD: {"id": "PVT_xyzzy-board", "title": "a board this module wrote",
                    "fields": [{"id": "PVTF_title", "name": "Title", "type": "TITLE"},
                               {"id": "PVTSSF_stage", "name": A_STATUS_FIELD,
                                "type": "SINGLE_SELECT", "options": options}],
                    "items": []}}


def board_items(ledger: Path) -> list[dict]:
    return conftest.tracker_ledger(ledger)["projects"][BOARD]["items"]


def issues_here(ledger: Path) -> list[dict]:
    return conftest.tracker_ledger(ledger)["issues"]


def github_with_a_brief(tmp_path: Path) -> tuple[dict, Path, str, int]:
    """The fake `gh` holding one issue of its own repository, filed by the
    sync job with `GITHUB_BRIEF`: the environment, the ledger, the address the
    sync answered and the issue's number."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = file_through_the_adapter(tmp_path, environment, key=KEY, payload=GITHUB_BRIEF)
    (issue,) = issues_here(ledger)
    return environment, ledger, url, issue["number"]


def github_with_a_brief_elsewhere(tmp_path: Path) -> tuple[dict, Path, str, int]:
    """The fake `gh` holding an issue of its own repository, written by a
    person, and an issue of another repository carrying the same number and
    the brief the sync job filed: the environment, the ledger, the other
    issue's address and the number the two share.

    The other issue carries the filed issue's title as well as its body,
    since a brief's title is held as its issue's own title (story-304)."""
    environment, ledger, _url, number = github_with_a_brief(tmp_path)
    (filed,) = issues_here(ledger)
    address = conftest.seed_tracker_issue_elsewhere(ledger, OTHER_REPOSITORY, number,
                                                    body=filed["body"])

    def by_a_person(state: dict) -> None:
        state["issues"][0]["body"] = A_PERSONS_TEXT
        (there,) = [one for one in state["issues_elsewhere"] if one["url"] == address]
        there["title"] = filed["title"]
    conftest.rewrite_tracker_ledger(ledger, by_a_person)
    return environment, ledger, address, number


def hand_back_to_github(key: str, environment: dict, tmp_path: Path, *,
                        statuses=item_update.STATUSES) -> None:
    """Publish the story onto the issue `key` names, then move it to each of
    `statuses` in turn on the board, each one job of the adapter's item job."""
    published = on_github(tracker.ITEM, {"key": key, "story_id": STORY, "document": DOCUMENT},
                          environment, tmp_path, block=GITHUB_MOVING)
    assert published.returncode == 0, published.stderr
    for status in statuses:
        moved = on_github(tracker.ITEM, {"key": key, "story_id": STORY, "status": status},
                          environment, tmp_path, block=GITHUB_MOVING)
        assert moved.returncode == 0, moved.stderr


def test_on_github_a_key_fetched_for_an_issue_in_another_repository_publishes_onto_and_moves_it(
        tmp_path):
    environment, ledger, address, number = github_with_a_brief_elsewhere(tmp_path)
    (here_before,) = issues_here(ledger)

    fetched = on_github(tracker.QUERY, {"key": address}, environment, tmp_path)
    assert fetched.returncode == 0, fetched.stderr
    answer = json.loads(fetched.stdout)
    hand_back_to_github(answer["key"], environment, tmp_path)

    there = conftest.tracker_issue_elsewhere(ledger, address)
    assert carries_the_story(there["body"]), there["body"]
    (item,) = board_items(ledger)
    assert item["url"] == address
    assert item[gh_column_key(A_STATUS_FIELD)] == column_of(LAST)
    assert issues_here(ledger) == [here_before]
    assert answer == {"key": address, "label": f"#{number}", "brief": GITHUB_BRIEF}

    # The control for the issue here being left as it was: its number handed
    # back, as the code before this story answered, does publish onto it, and
    # the same comparison sees that.
    hand_back_to_github(str(number), environment, tmp_path, statuses=())
    assert issues_here(ledger) != [here_before]


GITHUB_FORMS = {
    "number": lambda url, number: str(number),
    "hash-and-number": lambda url, number: f"#{number}",
    "address": lambda url, number: url,
    "address-with-a-comment-anchor": lambda url, number: f"{url}#issuecomment-17",
    "address-with-a-trailing-slash": lambda url, number: f"{url}/",
}


@pytest.mark.parametrize("form", list(GITHUB_FORMS))
def test_on_github_an_issue_of_the_repository_a_number_resolves_against_is_answered_its_number(
        form, tmp_path):
    """Another repository holds an issue of the same number, which handing
    the number back must not reach."""
    environment, ledger, url, number = github_with_a_brief(tmp_path)
    elsewhere = conftest.seed_tracker_issue_elsewhere(ledger, OTHER_REPOSITORY, number,
                                                      body=A_PERSONS_TEXT)
    elsewhere_before = conftest.tracker_issue_elsewhere(ledger, elsewhere)

    fetched = on_github(tracker.QUERY, {"key": GITHUB_FORMS[form](url, number)},
                        environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    answer = json.loads(fetched.stdout)
    assert answer == {"key": str(number), "label": f"#{number}", "brief": GITHUB_BRIEF}
    hand_back_to_github(answer["key"], environment, tmp_path, statuses=())
    assert carries_the_story(issues_here(ledger)[0]["body"])
    assert conftest.tracker_issue_elsewhere(ledger, elsewhere) == elsewhere_before


GITHUB_ADDRESS_FORMS = {
    "as-gh-answers-it": lambda url: url,
    "with-the-repository-in-capitals": lambda url: url.replace(
        urlsplit(OTHER_REPOSITORY).path, urlsplit(OTHER_REPOSITORY).path.upper()),
    "with-a-trailing-slash": lambda url: f"{url}/",
    "with-a-comment-anchor": lambda url: f"{url}#issuecomment-17",
    "with-a-query": lambda url: f"{url}?xyzzy=1",
}


@pytest.mark.parametrize("form", list(GITHUB_ADDRESS_FORMS))
def test_on_github_an_issue_elsewhere_is_answered_one_key_however_its_address_was_written(
        form, tmp_path):
    environment, ledger, address, number = github_with_a_brief_elsewhere(tmp_path)
    typed = GITHUB_ADDRESS_FORMS[form](address)

    fetched = on_github(tracker.QUERY, {"key": typed}, environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout) == {"key": address, "label": f"#{number}",
                                          "brief": GITHUB_BRIEF}


@pytest.mark.parametrize("form", ["number", "hash-and-number"])
def test_on_github_a_fetch_by_a_number_makes_only_the_request_it_made_before(form, tmp_path):
    environment, ledger, url, number = github_with_a_brief(tmp_path)
    before = len(conftest.tracker_attempts(ledger))

    fetched = on_github(tracker.QUERY, {"key": GITHUB_FORMS[form](url, number)},
                        environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout)["key"] == str(number)
    assert conftest.tracker_attempts(ledger)[before:] == [conftest.ISSUE_VIEW_CALL]

    # The control for "nothing more": the same issue fetched by its address
    # makes the read a number is spared, and the same record shows it.
    before = len(conftest.tracker_attempts(ledger))
    by_address = on_github(tracker.QUERY, {"key": url}, environment, tmp_path)
    assert by_address.returncode == 0, by_address.stderr
    assert conftest.REPOSITORY_READ_CALL in conftest.tracker_attempts(ledger)[before:]


def test_on_github_a_fetch_whose_issue_cannot_be_placed_fails_and_answers_no_key(tmp_path):
    """The read of the repository gh resolves a bare number against is
    refused every time it is asked, so whether the issue is in it cannot be
    established."""
    environment, ledger, url, number = github_with_a_brief(tmp_path)
    before = len(conftest.tracker_attempts(ledger))

    refused = on_github(tracker.QUERY, {"key": url}, environment, tmp_path,
                        extra={conftest.TRACKER_FAIL_VARIABLE: conftest.REPOSITORY_READ_CALL})

    assert refused.returncode not in (0, None), refused
    assert refused.stdout.strip() == ""
    assert github_tracker.HOME in refused.stderr, refused.stderr
    assert url in refused.stderr, refused.stderr
    attempts = int(conftest.tracker_settings()[GITHUB_READ_ATTEMPTS])
    assert conftest.tracker_attempts(ledger)[before:].count(
        conftest.REPOSITORY_READ_CALL) == attempts

    # The control for "no key": the same fetch, that read answered, answers one.
    answered = on_github(tracker.QUERY, {"key": url}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["key"] == str(number)


def test_on_github_an_issue_elsewhere_gh_answers_no_address_for_fails_the_fetch(tmp_path):
    environment, ledger, address, number = github_with_a_brief_elsewhere(tmp_path)

    # The control for "no key": with its address answered, the issue is
    # answered that address.
    answered = on_github(tracker.QUERY, {"key": address}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["key"] == address

    def unaddressed(state: dict) -> None:
        for one in state["issues_elsewhere"]:
            one["url"] = None
    conftest.rewrite_tracker_ledger(ledger, unaddressed)

    refused = on_github(tracker.QUERY, {"key": address}, environment, tmp_path)

    assert refused.returncode not in (0, None), refused
    assert refused.stdout.strip() == ""
    assert github_tracker.HOME in refused.stderr, refused.stderr
    assert address in refused.stderr, refused.stderr


# ---------------------------------------------------------------------------
# GitHub: a repository renamed or moved since the clone was made
# ---------------------------------------------------------------------------

#: The address the repository a bare number resolves against had before
#: GitHub renamed or moved it, which the clone's remote still names. It shares
#: no leading part with the current address beyond the scheme, so a
#: comparison that took one for the beginning of the other sees no match.
FORMER_ADDRESS = "https://xyzzy-former.invalid/xyzzy-former-owner/xyzzy-former-name"

#: How a fetch is handed the address of an issue of that repository: as gh
#: answers it, under the current name, or under the name GitHub replaced.
UNDER_EITHER_NAME = {
    "under-the-current-name": lambda url: url,
    "under-the-former-name": lambda url: url.replace(conftest.TRACKER_REPOSITORY,
                                                     FORMER_ADDRESS, 1),
}


@pytest.mark.parametrize("form", list(UNDER_EITHER_NAME))
def test_on_github_an_issue_of_a_renamed_repository_a_number_resolves_against_keeps_its_number(
        form, tmp_path):
    """gh names the repository a bare number resolves against by a name
    GitHub has since replaced, as it does in a clone made before the rename,
    and answers the issue's address under the current one. Another repository
    holds an issue of the same number, which handing the number back must
    not reach."""
    environment, ledger, url, number = github_with_a_brief(tmp_path)
    conftest.rename_tracker_repository(ledger, FORMER_ADDRESS)
    elsewhere = conftest.seed_tracker_issue_elsewhere(ledger, OTHER_REPOSITORY, number,
                                                      body=A_PERSONS_TEXT)
    elsewhere_before = conftest.tracker_issue_elsewhere(ledger, elsewhere)
    typed = UNDER_EITHER_NAME[form](url)

    fetched = on_github(tracker.QUERY, {"key": typed}, environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    answer = json.loads(fetched.stdout)
    assert answer == {"key": str(number), "label": f"#{number}", "brief": GITHUB_BRIEF}
    hand_back_to_github(answer["key"], environment, tmp_path)
    (here,) = issues_here(ledger)
    assert carries_the_story(here["body"]), here["body"]
    (item,) = board_items(ledger)
    assert item["url"] == url
    assert item[gh_column_key(A_STATUS_FIELD)] == column_of(LAST)
    assert conftest.tracker_issue_elsewhere(ledger, elsewhere) == elsewhere_before

    # The control for the number being answered because the issue is where a
    # bare number resolves: an issue of another repository, fetched while gh
    # names that repository by the same former name, is answered its address,
    # as GitHub answers it.
    there = on_github(tracker.QUERY, {"key": elsewhere}, environment, tmp_path)
    assert there.returncode == 0, there.stderr
    assert json.loads(there.stdout) == {"key": elsewhere, "label": f"#{number}"}

    # The control for the issue elsewhere being left as it was: its own
    # address handed back does publish onto it, and the same comparison sees
    # that.
    hand_back_to_github(elsewhere, environment, tmp_path, statuses=())
    assert conftest.tracker_issue_elsewhere(ledger, elsewhere) != elsewhere_before


#: Each way a repository's current address can go unanswered: the read
#: refused every time it is asked, and the read answering nothing.
UNREAD_CURRENT_NAME = {
    "refused": {conftest.TRACKER_FAIL_VARIABLE: conftest.REPOSITORY_ADDRESS_READ_CALL},
    "answering-nothing": {conftest.TRACKER_EMPTY_VARIABLE:
                          conftest.REPOSITORY_ADDRESS_READ_CALL},
}

#: Where the fetched issue is, each a case where gh's name for the repository
#: a bare number resolves against differs from the issue's repository: in
#: another repository, or where a bare number resolves while gh names that
#: repository by a former name.
DIFFERING_NAMES = ["elsewhere", "at-home-under-a-former-name"]


@pytest.mark.parametrize("where", DIFFERING_NAMES)
@pytest.mark.parametrize("how", list(UNREAD_CURRENT_NAME))
def test_on_github_a_fetch_whose_repositorys_current_name_cannot_be_read_answers_no_key(
        how, where, tmp_path):
    if where == "elsewhere":
        environment, ledger, address, _number = github_with_a_brief_elsewhere(tmp_path)
    else:
        environment, ledger, address, _number = github_with_a_brief(tmp_path)
        conftest.rename_tracker_repository(ledger, FORMER_ADDRESS)
    before = len(conftest.tracker_attempts(ledger))

    refused = on_github(tracker.QUERY, {"key": address}, environment, tmp_path,
                        extra=UNREAD_CURRENT_NAME[how])

    assert refused.returncode not in (0, None), refused
    assert refused.stdout.strip() == ""
    assert github_tracker.HOME in refused.stderr, refused.stderr
    assert address in refused.stderr, refused.stderr
    if how == "refused":
        attempts = int(conftest.tracker_settings()[GITHUB_READ_ATTEMPTS])
        assert conftest.tracker_attempts(ledger)[before:].count(
            conftest.REPOSITORY_ADDRESS_READ_CALL) == attempts

    # The control for "no key": the same fetch, that read answered, answers one.
    answered = on_github(tracker.QUERY, {"key": address}, environment, tmp_path)
    assert answered.returncode == 0, answered.stderr
    assert json.loads(answered.stdout)["key"]


#: What gh can print for the repository a bare number resolves against when
#: its name and the issue's repository agree, case ignored: its current
#: address, and the address of a rename that changed only its capitals.
NAMED_ALIKE = {
    "as-gh-answers-the-issue": None,
    "in-other-capitals": conftest.TRACKER_REPOSITORY.swapcase(),
}


@pytest.mark.parametrize("printed", list(NAMED_ALIKE))
def test_on_github_a_fetch_naming_the_repository_as_gh_names_it_makes_no_read_beyond_its_own(
        printed, tmp_path):
    environment, ledger, url, number = github_with_a_brief(tmp_path)
    if NAMED_ALIKE[printed] is not None:
        assert NAMED_ALIKE[printed] != conftest.TRACKER_REPOSITORY
        conftest.rename_tracker_repository(ledger, NAMED_ALIKE[printed])
    before = len(conftest.tracker_attempts(ledger))

    fetched = on_github(tracker.QUERY, {"key": url}, environment, tmp_path)

    assert fetched.returncode == 0, fetched.stderr
    assert json.loads(fetched.stdout)["key"] == str(number)
    assert conftest.tracker_attempts(ledger)[before:] == [conftest.ISSUE_VIEW_CALL,
                                                          conftest.REPOSITORY_READ_CALL]

    # The control for "no read beyond": the same fetch, gh naming that
    # repository by a former name that differs by more than its capitals,
    # asks GitHub for the repository's current address, and the same record
    # shows that read.
    conftest.rename_tracker_repository(ledger, FORMER_ADDRESS)
    before = len(conftest.tracker_attempts(ledger))
    renamed = on_github(tracker.QUERY, {"key": url}, environment, tmp_path)
    assert renamed.returncode == 0, renamed.stderr
    assert conftest.REPOSITORY_ADDRESS_READ_CALL in conftest.tracker_attempts(ledger)[before:]
