"""The GitHub adapter keeps the promises its jobs make, on every system.

Each case drives the adapter in this process against the suite's one fake
`gh` (conftest's fake tracker), and the suite's one fake `ssh` beside it, so
nothing here needs bash, jq, a network or the machine's own SSH settings, and
each runs on Windows, macOS and Linux alike.

  * **No body travels on gh's command line.** A brief longer than the
    command line Windows accepts is filed by the sync job and has a story
    published onto it by the item job; the fake's record of every argv it was
    started with carries no sentence of either, while the issue it holds
    carries both whole.

  * **A read wait or attempt count the adapter cannot use is refused when the
    configuration is read**, naming the setting and the value, and every job
    is then carried out by nothing.

  * **An item's board fields are read whole, by paging.** With the fake
    answering a few values per page and the Status value on the last page, a
    filing leaves that Status where it is; a later page that cannot be read
    is a failure to know, answered as transient, never an empty item.

  * **Issues the deleted script filed are one body with the adapter's.** An
    issue whose body is laid out exactly as the script laid it out is found
    by its key, deduped against, found for its path, fetched whole and
    published onto with every marker kept; and the body the adapter writes is
    laid out exactly as the script wrote one, so a copy of the script would
    find and decode it.

  * **The adapter starts no process but gh**, for any of its jobs, and ssh
    once for a pass whose server comes from a push address git reaches over
    SSH; a pass pushed over HTTPS starts no ssh.

Every setting is named through `test_filed_query.setting`, which resolves it
against the adapter's own declaration, and every value a setting is given
here is this module's own. Every absence asserted here sits beside a control:

  * "no argv carries the body" sits beside the same scan finding the title,
    which does travel on gh's command line, and beside the issue the fake
    holds carrying the body whole;
  * "a refused setting leaves no carrier" sits beside a usable value of the
    same setting, which is refused by nothing and carried out by the adapter;
  * "the Status was not written" sits beside the same item with its Status
    cleared, which the same filing does write;
  * "no second issue was created for the script's key" sits beside a filing
    under a key the script never filed, which does create one;
  * "no start was anything but gh or ssh" sits beside a start of something
    else made under the same recorder, which the same filter reports;
  * "the HTTPS pass started no ssh" sits beside the pass pushed over SSH,
    whose ssh start the same recorder and filter see.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys

import pytest

import command_transport
import conftest
import github_tracker
import item_update
import launching
import test_filed_query
import tracker

setting = test_filed_query.setting
column_key = test_filed_query.gh_column_key

PROJECT = setting("project")
PROJECT_OWNER = setting("project_owner")
STATUS_FIELD = setting("status_field")
NEW_ITEM_COLUMN = setting("new_item_column")
PLANNED_COLUMN = setting("planned_column")
READ_ATTEMPTS = setting("read_attempts")
READ_WAIT = setting("read_retry_seconds")

#: The board this module writes for the fake: its own project, owner, status
#: field and columns, and filler fields standing before the status field so
#: an item's status value arrives on a later page than its first.
A_PROJECT = "7"
AN_OWNER = "an-owner"
A_STATUS_FIELD = "Stage"
INCOMING = "Incoming"
ELSEWHERE = "Elsewhere"
FILLERS = ("First Filler", "Second Filler", "Third Filler", "Fourth Filler")
HELD = "held"
BOARD = f"{AN_OWNER}/{A_PROJECT}"
BOARD_BLOCK = {PROJECT: A_PROJECT, PROJECT_OWNER: AN_OWNER,
               STATUS_FIELD: A_STATUS_FIELD, NEW_ITEM_COLUMN: INCOMING}
NO_BOARD = {PROJECT: ""}

#: gh's own name for the board write; the fake records a project subcommand
#: under the subcommand's name.
ITEM_EDIT_CALL = "item-edit"

#: A page small enough that an item holding every filler and a status is read
#: over several pages.
PAGED = {conftest.TRACKER_PAGE_SIZE_VARIABLE: "2"}

REPOSITORY = f"{AN_OWNER}/a-repository"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
TREE = "89abcdef0123456789abcdef0123456789abcdef"
STORY_ID = "story-900"


def a_board() -> dict:
    fields = [{"id": "PVTF_title", "name": "Title", "type": "TITLE"}]
    fields += [{"id": f"PVTSSF_filler_{index}", "name": name, "type": "SINGLE_SELECT",
                "options": [{"id": f"opt-filler-{index}", "name": HELD}]}
               for index, name in enumerate(FILLERS)]
    fields.append({"id": "PVTSSF_stage", "name": A_STATUS_FIELD, "type": "SINGLE_SELECT",
                   "options": [{"id": "opt-incoming", "name": INCOMING},
                               {"id": "opt-elsewhere", "name": ELSEWHERE}]})
    return {BOARD: {"id": "PVT_a-board", "title": "a board this module wrote",
                    "fields": fields, "items": []}}


def an_entry(key: str, payload: dict) -> dict:
    return {"key": key, "identity": {"kind": "finding"}, "state": "pending",
            "payload": payload}


def run(job: str, question: dict, environment: dict, tmp_path, *,
        block: dict | None = None, extra: dict | None = None) -> conftest.TrackerRun:
    """One job of the adapter against the fake, under settings `block` reads as."""
    return conftest.run_tracker_job(job, question, conftest.tracker_settings(**(block or {})),
                                    {**environment, **(extra or {})}, cwd=tmp_path)


def reference(answer: conftest.TrackerRun) -> str:
    assert answer.returncode == 0, answer.stderr
    return answer.stdout.strip().splitlines()[-1]


def issues(ledger) -> list[dict]:
    return conftest.tracker_ledger(ledger)["issues"]


# ---------------------------------------------------------------------------
# No body travels on gh's command line
# ---------------------------------------------------------------------------

A_BODY_SENTENCE = "This sentence belongs to a brief whose body no command line could carry. "
A_DOCUMENT_SENTENCE = "This sentence belongs to a story published onto that brief's issue. "


def longer_than_any_windows_command_line(sentence: str) -> str:
    return sentence * (launching.WINDOWS_COMMAND_LINE_LIMIT // len(sentence) + 2)


LONG_BODY = longer_than_any_windows_command_line(A_BODY_SENTENCE)
LONG_DOCUMENT = longer_than_any_windows_command_line(A_DOCUMENT_SENTENCE)
A_LONG_BRIEFS_TITLE = "a brief too long for a command line"


def words_carrying(ledger, text: str) -> list[str]:
    """Every argv word the fake was started with that carries `text`."""
    return [word for argv in conftest.tracker_invocations(ledger) for word in argv
            if text in word]


def test_a_brief_longer_than_any_windows_command_line_is_filed_and_published_onto(
        tmp_path):
    assert len(LONG_BODY) > launching.WINDOWS_COMMAND_LINE_LIMIT
    assert len(LONG_DOCUMENT) > launching.WINDOWS_COMMAND_LINE_LIMIT
    environment, ledger = conftest.fake_tracker(tmp_path)

    url = reference(run(tracker.SYNC, an_entry("a-long-brief", {
        "title": A_LONG_BRIEFS_TITLE, "body": LONG_BODY, "paths": ["src/long.py"]}),
        environment, tmp_path))
    published = run(tracker.ITEM, {"key": url, "story_id": STORY_ID,
                                   "document": LONG_DOCUMENT}, environment, tmp_path)
    assert published.returncode == 0, published.stderr

    held = issues(ledger)
    assert len(held) == 1
    # The control: the body and the document did reach the fake, whole.
    assert LONG_BODY in held[0]["body"]
    assert LONG_DOCUMENT in held[0]["body"]
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)
    assert conftest.tracker_attempts(ledger, conftest.LABEL_ADD_CALL)
    # The absence: neither travelled as an argument.
    assert words_carrying(ledger, A_BODY_SENTENCE) == []
    assert words_carrying(ledger, A_DOCUMENT_SENTENCE) == []
    # The control for that scan: the title does travel on gh's command line,
    # and the same scan finds it.
    assert words_carrying(ledger, A_LONG_BRIEFS_TITLE)


# ---------------------------------------------------------------------------
# A read wait or attempt count the adapter cannot use is refused when read
# ---------------------------------------------------------------------------

UNUSABLE = [(READ_ATTEMPTS, "0"), (READ_ATTEMPTS, "-1"), (READ_ATTEMPTS, "x"),
            (READ_WAIT, "-1"), (READ_WAIT, "x"), (READ_WAIT, "inf")]
USABLE = [(READ_ATTEMPTS, "2"), (READ_WAIT, "0.5")]


@pytest.mark.parametrize("name, value", UNUSABLE)
def test_a_read_wait_or_attempt_count_the_adapter_cannot_use_is_refused_when_read(
        name, value):
    config = conftest.tracker_block(**{name: value})
    problems = tracker.problems(config)
    assert any(name in problem and repr(value) in problem for problem in problems), problems
    for job in tracker.JOBS:
        carrier, problem = tracker.carrier(config, job)
        assert carrier is None
        assert name in problem


@pytest.mark.parametrize("name, value", USABLE)
def test_a_usable_read_wait_or_attempt_count_is_carried_out_by_the_adapter(name, value):
    # The control for the refusal above: the same setting at a value the
    # adapter can use is refused by nothing and leaves every job a carrier.
    config = conftest.tracker_block(**{name: value})
    assert tracker.problems(config) == []
    for job in tracker.JOBS:
        carrier, problem = tracker.carrier(config, job)
        assert carrier is not None and problem == ""


# ---------------------------------------------------------------------------
# An item's board fields are read whole, by paging
# ---------------------------------------------------------------------------

A_KEY = "a-brief-on-the-board"
A_PAYLOAD = {"title": "a brief on the board", "body": "It sits on the board.",
             "paths": ["src/board.py"]}


def an_item_holding(tmp_path, stage: str):
    """The fake holding one filed issue and an item for it on the board, every
    filler held and the status field at `stage` (cleared where empty)."""
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    url = reference(run(tracker.SYNC, an_entry(A_KEY, A_PAYLOAD), environment, tmp_path,
                        block=NO_BOARD))

    def seed(state):
        item = {"id": "PVTI_seeded", "url": url,
                **{column_key(name): HELD for name in FILLERS}}
        if stage:
            item[column_key(A_STATUS_FIELD)] = stage
        state["projects"][BOARD]["items"].append(item)

    conftest.rewrite_tracker_ledger(ledger, seed)
    return environment, ledger


def stage_of(ledger) -> str:
    items = conftest.tracker_ledger(ledger)["projects"][BOARD]["items"]
    assert len(items) == 1, items
    return items[0].get(column_key(A_STATUS_FIELD), "")


def file_onto_the_board(environment, tmp_path) -> conftest.TrackerRun:
    return run(tracker.SYNC, an_entry(A_KEY, A_PAYLOAD), environment, tmp_path,
               block=BOARD_BLOCK, extra=PAGED)


def test_a_status_the_board_reports_on_a_later_page_is_left_where_it_is(tmp_path):
    environment, ledger = an_item_holding(tmp_path, ELSEWHERE)
    answer = file_onto_the_board(environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    # The premise: the item's values arrived over more than one page.
    assert len(conftest.tracker_attempts(ledger, conftest.GRAPHQL_CALL)) > 1
    assert stage_of(ledger) == ELSEWHERE
    assert conftest.tracker_attempts(ledger, ITEM_EDIT_CALL) == []


def test_the_same_item_with_its_status_cleared_has_it_written(tmp_path):
    # The control for the case above: the filing that left the status alone
    # writes it where the board reports none.
    environment, ledger = an_item_holding(tmp_path, "")
    answer = file_onto_the_board(environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    assert conftest.tracker_attempts(ledger, ITEM_EDIT_CALL)
    assert stage_of(ledger) == INCOMING


def test_a_later_page_that_cannot_be_read_is_a_failure_to_know_not_an_empty_item(
        tmp_path, monkeypatch):
    environment, ledger = an_item_holding(tmp_path, ELSEWHERE)
    answered = github_tracker.run_gh

    def refusing_every_later_page(args, **given):
        if (args[:2] == ["api", "graphql"]
                and any(word.startswith("item=") for word in args)
                and any(word.startswith("after=") for word in args)):
            return github_tracker.GhResult(1, "", "a later page could not be read")
        return answered(args, **given)

    monkeypatch.setattr(github_tracker, "run_gh", refusing_every_later_page)
    answer = file_onto_the_board(environment, tmp_path)
    assert answer.returncode == command_transport.TRANSIENT_EXIT_CODE, answer
    # Read as empty, the item would have had its status overwritten; the
    # control above shows the same filing writing a status it does not see.
    assert stage_of(ledger) == ELSEWHERE
    assert conftest.tracker_attempts(ledger, ITEM_EDIT_CALL) == []


# ---------------------------------------------------------------------------
# Issues the deleted script filed and issues the adapter files are one body
# ---------------------------------------------------------------------------

COMMENT_OPENS, COMMENT_CLOSES = "<!-- ", " -->"


def marker_line(prefix: str, value: str) -> str:
    return f"{COMMENT_OPENS}{prefix}{value}{COMMENT_CLOSES}"


def as_the_script_laid_it_out(body: str, key: str, paths, encoded: str) -> str:
    """An issue body as the deleted script's sync wrote one: the body, a blank
    line, the key's marker, one path marker per line, a blank line and the
    payload's marker."""
    text = f"{body}\n\n{marker_line(github_tracker.KEY_MARKER_PREFIX, key)}"
    for one in paths:
        text += f"\n{marker_line(github_tracker.PATH_MARKER_PREFIX, one)}"
    return text + f"\n\n{marker_line(github_tracker.PAYLOAD_MARKER_PREFIX, encoded)}"


def encoded_as_the_script_encoded(payload: dict) -> str:
    """The payload as jq's `tojson | @base64` wrote it: compact JSON, base64."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def payload_markers(body: str) -> list[str]:
    opens = f"{COMMENT_OPENS}{github_tracker.PAYLOAD_MARKER_PREFIX}"
    return [line[len(opens):-len(COMMENT_CLOSES)] for line in body.split("\n")
            if line.startswith(opens) and line.endswith(COMMENT_CLOSES)]


def payload_as_the_script_read_it(body: str):
    """The last payload marker's line, base64-decoded and parsed, as the
    script's shared jq definition read it."""
    found = payload_markers(body)
    return json.loads(base64.b64decode(found[-1]).decode("utf-8")) if found else None


SCRIPTS_KEY = "a-key-the-script-filed-under"
SCRIPTS_PAYLOAD = {"title": "a brief the script filed",
                   "body": "The script filed this brief before the adapter existed.",
                   "paths": ["src/old.py", "docs/old.md"], "slug": "an-old-brief"}
SCRIPTS_NUMBER = 41
SCRIPTS_URL = f"https://github.invalid/{REPOSITORY}/issues/{SCRIPTS_NUMBER}"
SCRIPTS_BODY = as_the_script_laid_it_out(
    SCRIPTS_PAYLOAD["body"], SCRIPTS_KEY, SCRIPTS_PAYLOAD["paths"],
    encoded_as_the_script_encoded(SCRIPTS_PAYLOAD))


def a_tracker_holding_what_the_script_filed(tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    conftest.rewrite_tracker_ledger(ledger, lambda state: state["issues"].append({
        "number": SCRIPTS_NUMBER, "title": SCRIPTS_PAYLOAD["title"], "body": SCRIPTS_BODY,
        "labels": [], "url": SCRIPTS_URL, "state": "OPEN", "stateReason": None}))
    return environment, ledger


def found_for(path: str, environment, tmp_path) -> list[dict]:
    answer = run(tracker.QUERY, {"paths": [path]}, environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    return [item for item in json.loads(answer.stdout)["items"] if item["key"] == SCRIPTS_URL]


def fetched(environment, tmp_path):
    answer = run(tracker.QUERY, {"key": str(SCRIPTS_NUMBER)}, environment, tmp_path)
    assert answer.returncode == 0, answer.stderr
    return json.loads(answer.stdout).get("brief")


def test_an_issue_the_script_filed_is_found_deduped_fetched_and_published_onto(tmp_path):
    environment, ledger = a_tracker_holding_what_the_script_filed(tmp_path)
    path = SCRIPTS_PAYLOAD["paths"][0]

    landed = reference(run(tracker.SYNC, an_entry(SCRIPTS_KEY, SCRIPTS_PAYLOAD),
                           environment, tmp_path))
    assert landed == SCRIPTS_URL
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL) == []
    assert len(issues(ledger)) == 1

    assert [item["paths"] for item in found_for(path, environment, tmp_path)] == [[path]]
    assert fetched(environment, tmp_path) == SCRIPTS_PAYLOAD

    a_document = "A story planned against the brief the script filed."
    published = run(tracker.ITEM, {"key": SCRIPTS_URL, "story_id": STORY_ID,
                                   "document": a_document}, environment, tmp_path)
    assert published.returncode == 0, published.stderr
    body = issues(ledger)[0]["body"]
    assert a_document in body
    lines = body.split("\n")
    assert [line for line in SCRIPTS_BODY.split("\n") if line not in lines] == []
    # Published onto, it is still found and fetched by the markers it kept.
    assert fetched(environment, tmp_path) == SCRIPTS_PAYLOAD
    assert found_for(path, environment, tmp_path)


def test_a_key_the_script_never_filed_under_files_an_issue_of_its_own(tmp_path):
    # The control for the dedupe above: no create there is the script's key
    # found, not a fake that never creates.
    environment, ledger = a_tracker_holding_what_the_script_filed(tmp_path)
    landed = reference(run(tracker.SYNC, an_entry("a-key-nobody-filed", SCRIPTS_PAYLOAD),
                           environment, tmp_path))
    assert landed != SCRIPTS_URL
    assert conftest.tracker_attempts(ledger, conftest.ISSUE_CREATE_CALL)
    assert len(issues(ledger)) == 2


def test_the_body_the_adapter_writes_is_laid_out_as_the_script_wrote_and_read_one(
        tmp_path):
    environment, ledger = conftest.fake_tracker(tmp_path)
    key, payload = "a-key-the-adapter-files-under", {
        "title": "a brief the adapter filed", "body": "The adapter filed this brief.",
        "paths": ["src/new.py", "docs/new.md"], "slug": "a-new-brief"}
    reference(run(tracker.SYNC, an_entry(key, payload), environment, tmp_path))
    body = issues(ledger)[0]["body"]

    encoded = payload_markers(body)
    assert len(encoded) == 1, body
    assert body == as_the_script_laid_it_out(payload["body"], key, payload["paths"],
                                             encoded[0])
    assert payload_as_the_script_read_it(body) == payload
    # The script searched for each marker as a quoted phrase.
    for phrase in [f"{github_tracker.KEY_MARKER_PREFIX}{key}",
                   *(f"{github_tracker.PATH_MARKER_PREFIX}{one}" for one in payload["paths"])]:
        assert phrase in body


# ---------------------------------------------------------------------------
# The adapter starts no process but gh, and ssh for a pass pushed over SSH
# ---------------------------------------------------------------------------

def test_the_adapter_starts_no_process_but_gh_for_any_job_and_ssh_for_an_ssh_push(
        tmp_path, monkeypatch):
    environment, ledger = conftest.fake_tracker(tmp_path, projects=a_board())
    started: list[list[str]] = []
    starting = subprocess.Popen

    class Recording(starting):
        def __init__(self, args, *rest, **given):
            started.append([str(word) for word in
                            ([args] if isinstance(args, (str, bytes)) else args)])
            super().__init__(args, *rest, **given)

    monkeypatch.setattr(subprocess, "Popen", Recording)
    gh_words = launching.gh_command(environ=environment)
    ssh_words = launching.ssh_command(environ=environment)

    def ssh_starts(starts):
        return [argv for argv in starts if argv[:len(ssh_words)] == ssh_words]

    def neither(starts):
        return [argv for argv in starts if argv[:len(gh_words)] != gh_words
                and argv[:len(ssh_words)] != ssh_words]

    board = {**BOARD_BLOCK, PLANNED_COLUMN: ELSEWHERE}
    url = reference(run(tracker.SYNC, an_entry(A_KEY, A_PAYLOAD), environment, tmp_path,
                        block=board))
    assert ssh_starts(started) == []
    trusted = {conftest.TRACKER_POSTS_AS_VARIABLE: AN_OWNER}
    server = "github.com"
    ssh_started_by: list[tuple[str, int]] = []
    for name, job, question, extra in [
            ("dedupe", tracker.QUERY, {"paths": A_PAYLOAD["paths"]}, None),
            ("fetch", tracker.QUERY, {"key": url}, None),
            ("item", tracker.ITEM, {"key": url, "story_id": STORY_ID,
                                    "document": "a document",
                                    "status": item_update.PLANNED}, None),
            ("pass", tracker.PASS, {"commit": COMMIT, "tree": TREE, "repo": REPOSITORY},
             trusted),
            ("pass-pushed-over-ssh", tracker.PASS,
             {"commit": COMMIT, "tree": TREE,
              "remote_url": f"git@{server}:{REPOSITORY}.git"}, trusted),
            ("pass-pushed-over-https", tracker.PASS,
             {"commit": COMMIT, "tree": TREE,
              "remote_url": f"https://{server}/{REPOSITORY}.git"}, trusted),
            ("lookup", tracker.LOOKUP, {"tree": TREE, "repo": REPOSITORY,
                                        "commits": [COMMIT]}, None)]:
        before = len(started)
        answer = run(job, question, environment, tmp_path, block=board, extra=extra)
        assert answer.returncode == 0, (name, answer.stderr)
        ssh_started_by.append((name, len(ssh_starts(started[before:]))))

    assert ssh_started_by == [(name, 1 if name == "pass-pushed-over-ssh" else 0)
                              for name, _ in ssh_started_by]
    assert started
    assert neither(started) == []
    assert len(started) - len(ssh_starts(started)) == len(conftest.tracker_invocations(ledger))
    assert conftest.ssh_hosts_asked(environment) == [server]
    # The control: a start of something else, made under the same recorder,
    # is reported by the same filter.
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert neither(started) == [[sys.executable, "-c", "pass"]]
